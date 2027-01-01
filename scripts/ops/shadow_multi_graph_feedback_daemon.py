#!/usr/bin/env python3
"""Real Multi-Graph Feedback Daemon (SHADOW v26.0 / PKG-132).

Replaces dummy `shadow-leontief-ucb-loop.service` scripts on VM1 and VM2 with
real, non-destructive (F-28) writers across:
  1. HelixDB SQLite Graph+Vector+HDC (`helix_graph_vector.sqlite3`)
  2. DuckDB + DuckPGQ CSR (`shadow_pgq.duckdb` + `shadow_pgq_csr.sqlite3`)
  3. Graphnosis `.gai` Dual-Graph Engram (`graphnosis.gai`)
  4. PUMA MeTTa Symbolic Move Rules (`move_rules.metta`)
  5. Apache Arrow IPC v2 streams (`lbug_l2_w1_w10.arrow` primary,
     `kuzu_l2_w1_w10.arrow` read-only fallback, `leontief_atlas_priors.arrow`)
     with Jetson CUDA 13.2 prior blending
  6. 4-Maps Cartography + Non-Linear Leontief / Sparse-Adjoint engine
     (`src/sui_audit_workflow/nonlinear_graph_engine.py`,
      `src/sui_audit_workflow/cartography_and_4maps.py`)
  7. PKG-148 live Leontief-UCB1 next-audit-assignment writer
     (`ipc/shadow_ipc_bus.sqlite3`, STRICT SQLite WAL tables
      `leontief_ucb1_generation/assignment/receipt`, generation-bound,
      fail-closed, reward_policy=zero; consumed read-only by the
      rust_controller bus reader - shared PKG-148 CR3 contract, no JSON
      control artifact any more).
      PKG-148 CR3: a missing live input, a release_learning import failure,
      a planner exception or a bus write error publishes its own fail-closed
      error-class generation (status ERROR / SKIPPED_LIVE_INPUTS_MISSING,
      receipts_verified=0, empty assignments, monotonic write_seq) so the
      consumer can never accept stale assignments (no DB reset involved); a
      legacy pre-CR3 JSON artifact is removed on every generation write.
      PKG-148 CR4 contract closure: SUCCESS generations bind generation_id
      EXACTLY as the loaded envelope's snapshot_sha256 (64 hex) - the
      identity the rust_controller CR4 reader binds via (never
      source_priors_sha256, which stays the separate source export file
      hash), and a same-generation re-plan replaces the previous row under a
      fresh monotonic write_seq. ERROR/SKIPPED generations keep synthetic
      non-attributable ids (pkg148-cp<cp>-ws<seq>) and block every older
      SUCCESS through the reader's globally-newest-write_seq gate.
      PKG-148 CR5: run_feedback_cycle also catches errors BEFORE the live
      writer step (e.g. a _record_duckdb_feedback_cycle SQLite failure)
      fail-closed - the cycle invalidates the bus with an ERROR generation
      and publishes no fresh SUCCESS plan after the failure; the shared
      reader reads generations + assignments + receipts in ONE explicit
      read transaction (WAL snapshot) and honors the fallback error lock
      (a non-attributable ERROR/SKIPPED row blocks every expected
      generation row with a lower write_seq, even behind another
      generation's SUCCESS).

Binary format invariant:
  - NEVER write JSON into any `.arrow` path. Every `.arrow` file is written to
    a temp file via `pyarrow.ipc.new_file` / `new_stream`, verified with
    `pyarrow.ipc.open_file` / `open_stream`, and atomically replaced with
    `os.replace()`.
  - Daemon telemetry goes to `<ipc_dir>/multi_graph_feedback_status.json`;
    canonical PTB receipts go to `<ipc_dir>/receipts/ptb_verifier/`.
    Neither is ever written to an `.arrow` path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

try:
    import fcntl  # type: ignore
except ImportError:  # Windows local test environment
    fcntl = None  # type: ignore

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "edge_memory"), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.sui_audit_workflow.memory_graph import graph_sources_to_json, resolve_ladybug_first_sources
from src.sui_audit_workflow.unified_math_prob_core import run_unified_math_prob_cycle


DEFAULT_MEMORY_DIR = "/srv/shadow/prod/data/memory"
DEFAULT_IPC_DIR = "/srv/shadow/prod/ipc"
DEFAULT_JETSON_PRIORS = "jetson/leontief_atlas_priors.arrow"
DEFAULT_JETSON_CANONICAL_EXPORT = "jetson/canonical_vm_leontief_atlas_priors.arrow"
DEFAULT_CATALOG_REL = Path("data") / "knowledge" / "advanced_domain_catalog.json"
DEFAULT_METTA_REL = Path("edge_memory") / "move_rules.metta"
PTB_VERIFIER_SCRIPT = REPO_ROOT / "scripts" / "ops" / "verify_e2_ptb_on_parallax_9005.py"
PTB_VERIFIER_REPORT_SCHEMA = "pkg64.parallax_e2_abi_verification.v3"
PTB_RETRY_BASE_SECS = 1.0
PTB_RETRY_MAX_SECS = 60.0

# Exact producer aliases accepted for queue-triggered orthogonal PTB checks.
# Activity alone never changes evidence tier; only the canonical verifier's
# own NormalizedExecutionResult/Gate-B/Gate-C writeback may do so.
_PTB_TRIGGER_TOOL_ALIASES = {
    "skry": "Skry",
    "skrydatalog": "Skry",
    "skrydatalogcpg": "Skry",
    "skrytreesitter": "Skry",
    "movescanner": "MoveScanner",
    "movescannertemplates": "MoveScanner",
    "revela": "Revela",
    "reveladecompile": "Revela",
    "reveladecompiler": "Revela",
    "revelasui": "Revela",
    "revelasuidecompiler": "Revela",
    "triplesmt": "Triple-SMT",
    "z3cvc5": "Triple-SMT",
    "z3cvc5smt": "Triple-SMT",
    "cvc5z3": "Triple-SMT",
    "cvc5z3smt": "Triple-SMT",
    "suiprover": "sui-prover",
    "suimoveprover": "sui-prover",
    "asymptoticsuiprover": "sui-prover",
    "movy": "Movy",
    "movyfuzzer": "Movy",
    "movyconcolic": "Movy",
    "movycrash": "Movy",
    "movystaticanalysis": "Movy",
}


def _canonical_ptb_trigger_tool(raw_tool: object) -> Optional[str]:
    token = "".join(ch for ch in str(raw_tool or "").lower() if ch.isalnum())
    return _PTB_TRIGGER_TOOL_ALIASES.get(token)


def _resolve_private_lock_path(ipc_dir: Optional[Path] = None) -> str:
    """Resolve private `0o700` lockfile inside SHADOW_IPC_ROOT/ipc_dir (Sonar S5443 compliant; never `/tmp`)."""
    base = ipc_dir or Path(
        os.environ.get("SHADOW_IPC_ROOT")
        or os.environ.get("SHADOW_IPC_DIR")
        or DEFAULT_IPC_DIR
    )
    lock_dir = base / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(lock_dir, 0o700)
        except OSError:
            pass
    return str(lock_dir / "shadow_multi_graph_feedback.lock")


LOCK_FILE_PATH = str(Path(DEFAULT_IPC_DIR) / ".locks" / "shadow_multi_graph_feedback.lock")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(target: Path, payload: Dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".{target.name}.tmp.{os.getpid()}"
    raw = json.dumps(payload, indent=2, sort_keys=False)
    tmp.write_text(raw, encoding="utf-8")
    os.replace(tmp, target)


def _finalize_pkg150_telemetry_identity(results: Dict[str, Any]) -> None:
    """Keep generation, run and mathematical-content identities strictly separate."""
    writer = results.get("leontief_ucb1_writer") or {}
    bus = writer.get("bus") or {}
    generation_id = bus.get("generation_id")
    if generation_id:
        results["generation_id"] = str(generation_id)
    content = {
        "schema_version": "pkg150_multi_graph_feedback_math_v1",
        "math_4maps": results.get("math_4maps"),
        "unified_math_prob": results.get("unified_math_prob"),
        "pre_writer_error": results.get("pre_writer_error"),
    }
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), default=str)
    results["content_digest"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if generation_id and len({
        str(generation_id), str(results.get("run_id")), str(results["content_digest"])
    }) != 3:
        raise ValueError("generation_id, run_id and content_digest must be distinct")


def _atomic_copy_bytes(target: Path, raw: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".{target.name}.tmp.{os.getpid()}"
    tmp.write_bytes(raw)
    os.replace(tmp, target)


@contextmanager
def acquire_nonblocking_flock(lock_path: str = LOCK_FILE_PATH) -> Iterator[bool]:
    """Acquire a non-blocking exclusive flock; yields False if already held."""
    if fcntl is None:
        yield True
        return
    Path(lock_path).parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+", encoding="utf-8")
    acquired = False
    try:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
        except BlockingIOError:
            acquired = False
        yield acquired
    finally:
        if acquired:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def _read_arrow_any(path: Path) -> Tuple[Optional[Any], str]:
    """Read an Apache Arrow IPC file or stream. Returns (Table|None, kind)."""
    import pyarrow.ipc as pa_ipc

    if not path.is_file() or path.stat().st_size == 0:
        return None, "missing"
    try:
        with open(path, "rb") as fh:
            tbl = pa_ipc.open_file(fh).read_all()
        return tbl, "file"
    except Exception:
        pass
    try:
        with open(path, "rb") as fh:
            tbl = pa_ipc.open_stream(fh).read_all()
        return tbl, "stream"
    except Exception as exc:
        return None, f"invalid:{exc}"


def _atomic_write_arrow_file(target: Path, table: Any) -> Dict[str, Any]:
    """Write a PyArrow Table as Arrow IPC v2 file, verify before os.replace()."""
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".{target.name}.tmp.{os.getpid()}"
    try:
        with pa.OSFile(str(tmp), "wb") as out_fh:
            with pa_ipc.new_file(out_fh, table.schema) as writer:
                writer.write_table(table)
        # Verify readability before replacing live artifact
        with open(tmp, "rb") as fh:
            reader = pa_ipc.open_file(fh)
            verified = reader.read_all()
            n_rows = int(verified.num_rows)
            n_cols = int(verified.num_columns)
            del reader
            del verified
        if n_rows != int(table.num_rows) or n_cols != int(table.num_columns):
            raise ValueError(
                f"Arrow IPC verify mismatch: wrote ({table.num_rows}, {table.num_columns}), "
                f"read ({n_rows}, {n_cols})"
            )
        os.replace(tmp, target)
        return {
            "path": str(target),
            "format": "arrow_ipc_file_v2",
            "rows": n_rows,
            "cols": n_cols,
            "size_bytes": int(target.stat().st_size),
        }
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _read_json_safe(path: Path) -> Optional[Any]:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def _load_unified_math_measured_config(ipc_dir: Path) -> Dict[str, Any]:
    """Load explicit measured operator inputs; never synthesize missing data.

    PKG163-DAEMON-REALIGNMENT-FIX (r2 #24): the artifact is read EXACTLY ONCE
    and BOTH the parsed JSON and the provenance digest are derived from the
    SAME bytes.  Two independent reads (json first, then read_bytes for the
    digest) could straddle an atomic writer replace, so the recorded
    measurement_sha256 would not describe the configuration actually used.
    """
    path = Path(
        os.environ.get("SHADOW_UNIFIED_MATH_INPUTS", "").strip()
        or str(Path(ipc_dir) / "unified_math_prob_inputs.json")
    )
    try:
        raw_bytes = path.read_bytes()
    except OSError:
        raise ValueError(f"missing_measured_input_file:{path}")
    try:
        payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    except ValueError:
        raise ValueError(f"missing_measured_input_file:{path}")
    if not isinstance(payload, dict):
        raise ValueError(f"missing_measured_input_file:{path}")
    config = dict(payload)
    config["input_mode"] = "daemon_measured_input_artifact"
    config["measurement_input_path"] = str(path)
    config["measurement_sha256"] = hashlib.sha256(raw_bytes).hexdigest()
    return config


def _run_petri_closure_queue_step(
    ipc_dir: Path,
    signature_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run digest-bound Algebra-A inputs into the existing IPC queue.

    No signature artifact means MISSING_INPUT, never a synthetic Petri net.
    Invalid artifacts and solver/queue failures propagate to the caller's
    fail-closed cycle handling.
    """
    candidate = signature_path or Path(
        os.environ.get("SHADOW_PETRI_CLOSURE_SIGNATURES", "").strip()
        or str(Path(ipc_dir) / "petri_closure_signatures.json")
    )
    if not candidate.is_file():
        return {
            "status": "MISSING_INPUT",
            "input_path": str(candidate),
            "enqueued": 0,
            "evidence_tier": "E1",
            "productive_activation": False,
            "mainnet_tx_count": 0,
        }
    bus_path = Path(ipc_dir) / "shadow_ipc_bus.sqlite3"
    if not bus_path.is_file():
        return {
            "status": "MISSING_BUS",
            "input_path": str(candidate),
            "bus_path": str(bus_path),
            "enqueued": 0,
            "evidence_tier": "E1",
            "productive_activation": False,
            "mainnet_tx_count": 0,
        }
    from src.sui_audit_workflow.petri_closure_engine import (
        load_petri_closure_document,
        publish_petri_closure_document,
    )

    published = publish_petri_closure_document(
        load_petri_closure_document(candidate), bus_path, source="multi_graph_feedback_daemon"
    )
    published["input_path"] = str(candidate)
    published["bus_path"] = str(bus_path)
    return published


def _count_jsonl_lines(path: Path) -> int:
    if not path.is_file():
        return 0
    count = 0
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.strip():
                    count += 1
    except OSError:
        return 0
    return count


def _collect_live_vm_signals(memory_dir: Path, ipc_dir: Path) -> Dict[str, Any]:
    """Gather real witness / static-analysis / ledger signals from local VM files."""
    witness_obj = _read_json_safe(ipc_dir / "solver_witnesses.json")
    witness_count = 0
    if isinstance(witness_obj, dict):
        wlist = witness_obj.get("witnesses") or witness_obj.get("records") or witness_obj.get("items")
        witness_count = len(wlist) if isinstance(wlist, list) else len(witness_obj)
    elif isinstance(witness_obj, list):
        witness_count = len(witness_obj)

    static_obj = _read_json_safe(ipc_dir / "movy_static_analysis_latest.json")
    static_findings = 0
    if isinstance(static_obj, dict):
        flist = static_obj.get("findings") or static_obj.get("alerts") or static_obj.get("results")
        static_findings = len(flist) if isinstance(flist, list) else len(static_obj)
    elif isinstance(static_obj, list):
        static_findings = len(static_obj)

    verified_count = _count_jsonl_lines(memory_dir / "verified_findings_ledger.jsonl")
    ucb_rows = _count_jsonl_lines(memory_dir / "ucb1_bi_telemetry.jsonl")
    movy_controls = 0
    if ipc_dir.is_dir():
        try:
            movy_controls = sum(
                1 for fn in os.listdir(ipc_dir) if fn.startswith("movy_control") and fn.endswith(".json")
            )
        except OSError:
            movy_controls = 0

    return {
        "solver_witnesses_count": witness_count,
        "movy_static_findings": static_findings,
        "verified_findings_lines": verified_count,
        "ucb1_telemetry_lines": ucb_rows,
        "movy_control_files": movy_controls,
    }


def _resolve_catalog_path(explicit: Optional[Path]) -> Path:
    if explicit is not None and explicit.is_file():
        return explicit.resolve()
    for base in (REPO_ROOT, Path("/opt/shadow/current"), Path.cwd()):
        cand = base / DEFAULT_CATALOG_REL
        if cand.is_file():
            return cand.resolve()
    return (REPO_ROOT / DEFAULT_CATALOG_REL).resolve()


def _resolve_metta_source() -> Optional[Path]:
    for base in (REPO_ROOT, Path("/opt/shadow/current"), Path.cwd()):
        cand = base / DEFAULT_METTA_REL
        if cand.is_file():
            return cand.resolve()
    return None


def _run_nonlinear_and_4maps(live_signals: Dict[str, Any]) -> Dict[str, Any]:
    """Invoke real `nonlinear_graph_engine` & `cartography_and_4maps` computations."""
    import numpy as np
    from sui_audit_workflow.cartography_and_4maps import (
        AccumulationSequenceMetrics,
        validate_atlas_identity_separation,
    )
    from sui_audit_workflow.nonlinear_graph_engine import (
        SparseCsrMatrix,
        solve_sparse_leontief_and_adjoint,
        structural_path_analysis,
    )

    # 5-protocol canonical cross-contagion matrix A[target, source] (sub-spectral)
    labels = ["Cetus", "Scallop", "Suilend", "NAVI_Prime", "DeepBook_v3"]
    w_boost = min(0.05, 0.0005 * float(live_signals.get("solver_witnesses_count", 0)))
    rows = [1, 2, 3, 4, 0, 3, 2]
    cols = [0, 1, 2, 3, 4, 0, 4]
    vals = [
        0.18 + w_boost,
        0.16 + w_boost * 0.5,
        0.15 + w_boost * 0.5,
        0.12,
        0.10,
        0.14,
        0.11,
    ]
    a_csr = SparseCsrMatrix.from_coo((5, 5), rows, cols, vals)
    a_dense = np.zeros((5, 5), dtype=np.float64)
    a_dense[rows, cols] = vals
    d = np.array([1.0, 1.0, 1.0, 1.0, 1.0], dtype=np.float64)
    c = np.array([1.0, 1.1, 1.2, 1.3, 1.0], dtype=np.float64)
    leontief_res = solve_sparse_leontief_and_adjoint(a_csr, d, c, alpha=1.0, max_iters=200, tol=1e-9)
    spa_res = structural_path_analysis(
        a_csr,
        alpha=1.0,
        max_hops=12,
        max_paths=50_000,
        top_k_paths=16,
    )

    digest_navi = "d899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca"
    id_check = validate_atlas_identity_separation(
        "navi-prime",
        digest_navi,
        documents_edges=[
            {
                "edge_type": "DOCUMENTS",
                "doc_package_key": "navi-prime",
                "move_package_digest": digest_navi,
            }
        ],
        require_documents_edge=True,
    )

    acc = AccumulationSequenceMetrics(
        sequence_family="live_multi_graph_feedback",
        temporal_window="short_checkpoint",
        runs=max(1, int(live_signals.get("movy_control_files", 0)) + int(live_signals.get("solver_witnesses_count", 0))),
        state_versions=("v2",),
        cumulative_value_delta=0.0,
        cumulative_reserve_delta=0.0,
        cumulative_share_drift=0.0,
        cumulative_debt_drift=0.0,
        oracle_age_and_deviation=0.0,
        rounding_remainder_sum=0,
        unique_state_transitions=int(live_signals.get("movy_static_findings", 0)),
        version_mix=("v2",),
        cross_protocol_path_count=len(rows),
        reproducibility_score=0.0,
    )

    x_vec = leontief_res.get("total_effort")
    if x_vec is None:
        x_vec = leontief_res.get("primal_x") if leontief_res.get("primal_x") is not None else leontief_res.get("x")
    y_vec = leontief_res.get("adjoint_sensitivity")
    if y_vec is None:
        y_vec = leontief_res.get("adjoint_y") if leontief_res.get("adjoint_y") is not None else leontief_res.get("y")
    if x_vec is None or y_vec is None:
        raise ValueError("Sparse-Leontief solver returned no primal/adjoint vector")

    sparse_adjoint_sensitivities = [
        {
            "protocol": label,
            "index": index,
            "adjoint_sensitivity": float(y_vec[index]),
        }
        for index, label in enumerate(labels)
    ]
    spa_top_path_ranks: List[Dict[str, Any]] = []
    for fallback_rank, path_row in enumerate(spa_res.get("top_paths", []), start=1):
        path_indices = [int(v) for v in path_row.get("path", [])]
        if not path_indices or any(v < 0 or v >= len(labels) for v in path_indices):
            raise ValueError(f"SPA returned an out-of-range path: {path_indices!r}")
        spa_top_path_ranks.append({
            "rank": int(path_row.get("rank", fallback_rank)),
            "source": labels[path_indices[0]],
            "target": labels[path_indices[-1]],
            "path": [labels[v] for v in path_indices],
            "path_indices": path_indices,
            "hops": int(path_row["hops"]),
            "weight": float(path_row["weight"]),
        })
    math_feedback_identity = {
        "orientation": "A[target, source]",
        "spa_top_path_ranks": spa_top_path_ranks,
        "sparse_adjoint_sensitivities": sparse_adjoint_sensitivities,
        "spa_truncated": bool(spa_res.get("truncated", False)),
    }
    math_feedback_id = hashlib.sha256(
        json.dumps(math_feedback_identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "labels": labels,
        "orientation": "A[target, source]",
        "a_target_source": a_dense.tolist(),
        "direct_weights": d.tolist(),
        "cost_vector": c.tolist(),
        "spectral_radius_hat": float(leontief_res.get("spectral_radius_hat", leontief_res.get("spectral_radius", 0.0))),
        "condition_number": float(leontief_res.get("kappa_inf", leontief_res.get("condition_number", leontief_res.get("cond_inf", 0.0)))),
        "primal_effort_sum": round(float(np.sum(x_vec)) if x_vec is not None else 0.0, 6),
        "adjoint_leverage_sum": round(float(np.sum(y_vec)) if y_vec is not None else 0.0, 6),
        "sparse_adjoint_sensitivities": sparse_adjoint_sensitivities,
        "spa_top_path_ranks": spa_top_path_ranks,
        "spa_truncated": bool(spa_res.get("truncated", False)),
        "spa_paths_explored": int(spa_res.get("paths_explored", 0)),
        "spa_mass_residual": float(spa_res.get("mass_residual", 0.0)),
        "spa_tail_bound": float(spa_res.get("tail_bound", 0.0)),
        "math_feedback_id": math_feedback_id,
        "identity_separation_ok": bool(id_check.get("documents_edge_verified")),
        "accumulation_net_anomalous": float(acc.net_anomalous_extraction),
        "should_escalate": bool(acc.should_escalate_to_argon()),
    }


def _sync_graphnosis(
    memory_dir: Path,
    dg_nodes: List[Dict[str, Any]],
    dg_edges: List[Dict[str, Any]],
    calibrations_16: List[Dict[str, Any]],
    live_signals: Dict[str, Any],
) -> Dict[str, Any]:
    """Non-destructively update `graphnosis.gai` with canonical & live telemetry nodes."""
    from edge_memory.graphnosis_engine import AssertionRecord, AssertionStatus, GraphnosisEngine

    gai_path = memory_dir / "graphnosis.gai"
    gai = GraphnosisEngine(file_path=str(gai_path))
    for n in dg_nodes:
        nid = str(n.get("node_id") or "")
        if not nid:
            continue
        if nid not in gai.nodes:
            gai.add_node(
                node_id=nid,
                kind=str(n.get("node_label") or "Node"),
                label=str(n.get("title") or nid),
                properties={
                    "graph_plane": n.get("graph_plane"),
                    "map_layer": n.get("map_layer"),
                    "protocol_name": n.get("protocol_name"),
                    "channel": n.get("channel"),
                    "content_sha256": n.get("content_sha256"),
                },
                package_version=n.get("package_version"),
            )
    for e in dg_edges:
        src = str(e.get("source_id") or "")
        dst = str(e.get("target_id") or "")
        rel = str(e.get("edge_type") or "COUPLES")
        if src and dst:
            gai.add_edge(
                source_id=src,
                target_id=dst,
                relation=rel,
                properties={"edge_id": e.get("edge_id"), "channel": e.get("channel")},
            )
    for cal in calibrations_16:
        aid = f"ASSERT-{cal['calibration_id']}"
        if aid not in gai.assertions:
            gai.assertions[aid] = AssertionRecord(
                assertion_id=aid,
                subject_node_id=f"DG_PROP_{cal['pattern_code']}",
                invariant_rule=str(cal["title"]),
                status=AssertionStatus.HYPOTHESIZED,
                provenance=f"CALIBRATION_SEED:{cal['verification_backends']}",
                confidence=0.5,
            )

    # Record live feedback heartbeat assertion (bounded idempotent key)
    gai.assertions["ASSERT-LIVE-FEEDBACK-HEARTBEAT"] = AssertionRecord(
        assertion_id="ASSERT-LIVE-FEEDBACK-HEARTBEAT",
        subject_node_id="DG_PROP_NAVI_PRIME_VALUEFLOW",
        invariant_rule=(
            f"multi_graph_feedback witnesses={live_signals.get('solver_witnesses_count', 0)} "
            f"static={live_signals.get('movy_static_findings', 0)}"
        ),
        status=AssertionStatus.TESTED,
        provenance="SHADOW_MULTI_GRAPH_FEEDBACK_DAEMON",
        confidence=0.6,
        updated_at=time.time(),
    )
    ok = gai.save_engram(str(gai_path))
    return {
        "status": "GRAPHNOSIS_SYNCED" if ok else "GRAPHNOSIS_SAVE_FAILED",
        "path": str(gai_path),
        "nodes": len(gai.nodes),
        "edges": len(gai.edges),
        "assertions": len(gai.assertions),
    }


def _sync_puma_metta(memory_dir: Path) -> Dict[str, Any]:
    """Refresh `move_rules.metta` atomically and verify hot-potato linearity."""
    from edge_memory.puma_symbolic_engine import PtbCommand, PumaSymbolicEngine, StructDef

    metta_dst = memory_dir / "move_rules.metta"
    metta_src = _resolve_metta_source()
    if metta_src is not None and metta_src.is_file():
        raw = metta_src.read_bytes()
        _atomic_copy_bytes(metta_dst, raw)
    elif metta_dst.is_file():
        # Preserve existing rules and touch atomically via rewrite
        _atomic_copy_bytes(metta_dst, metta_dst.read_bytes())

    puma = PumaSymbolicEngine(metta_file_path=str(metta_dst))
    hp_res = puma.check_hot_potato_linearity(
        StructDef(name="FlashReceipt", abilities=set()),
        [
            PtbCommand(0, "MoveCall", "navi_prime", "borrow_flash", ["1000"], ["FlashReceipt"]),
            PtbCommand(1, "MoveCall", "navi_prime", "repay_flash", ["FlashReceipt", "1005"], []),
        ],
    )
    return {
        "status": "PUMA_METTA_SYNCED",
        "path": str(metta_dst),
        "loaded_rules_count": len(puma.metta_rules),
        "hot_potato_check": hp_res.verdict,
    }


def _query_duckdb_pgq_readonly(memory_dir: Path) -> Dict[str, Any]:
    """Strictly READ-ONLY DuckPGQ inspection (`read_only=True`; Rule 30 — zero mutations to prevent rowid CSR crash)."""
    duck_path = memory_dir / "shadow_pgq.duckdb"
    if not duck_path.is_file():
        return {
            "status": "DUCKDB_MISSING",
            "mode": "read_only",
            "path": str(duck_path),
            "table_count": None,
            "pgq_sink_distances": None,
        }
    try:
        import duckdb  # type: ignore
    except Exception as exc:
        return {
            "status": "DUCKDB_UNAVAILABLE",
            "mode": "read_only",
            "path": str(duck_path),
            "table_count": None,
            "pgq_sink_distances": None,
            "error": str(exc),
        }
    try:
        con = duckdb.connect(str(duck_path), read_only=True)
        try:
            tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
            sink_cnt: Optional[int] = None
            if "pgq_sink_distances" in tables:
                sink_cnt = int(con.execute("SELECT COUNT(*) FROM pgq_sink_distances").fetchone()[0])
            return {
                "status": "DUCKDB_READONLY_OK",
                "mode": "read_only",
                "path": str(duck_path),
                "table_count": len(tables),
                "pgq_sink_distances": sink_cnt,
            }
        finally:
            con.close()
    except Exception as exc:
        return {
            "status": "DUCKDB_READONLY_ERROR",
            "mode": "read_only",
            "path": str(duck_path),
            "table_count": None,
            "pgq_sink_distances": None,
            "error": str(exc),
        }


def _record_duckdb_feedback_cycle(
    memory_dir: Path,
    live_signals: Dict[str, Any],
    math_summary: Dict[str, Any],
) -> Dict[str, Any]:
    """Record cycle telemetry into SQLite WAL (`shadow_pgq_csr.sqlite3`) while keeping `shadow_pgq.duckdb` strictly READ-ONLY (Rule 30)."""
    ro_info = _query_duckdb_pgq_readonly(memory_dir)
    sqlite_path = memory_dir / "shadow_pgq_csr.sqlite3"
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(sqlite_path), timeout=5.0)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA busy_timeout=3000")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS pgq_feedback_cycles (
                ts_utc TEXT NOT NULL,
                solver_witnesses INTEGER NOT NULL,
                movy_static_findings INTEGER NOT NULL,
                verified_findings_lines INTEGER NOT NULL,
                spectral_radius_hat REAL NOT NULL,
                primal_effort_sum REAL NOT NULL,
                adjoint_leverage_sum REAL NOT NULL,
                top_spa_paths_json TEXT NOT NULL DEFAULT '[]',
                sparse_adjoint_sensitivities_json TEXT NOT NULL DEFAULT '[]',
                spa_truncated INTEGER NOT NULL DEFAULT 0 CHECK(spa_truncated IN (0,1)),
                math_feedback_id TEXT NOT NULL DEFAULT ''
            ) STRICT
            """
        )
        # Additive migration for existing WAL feedback stores; no rows are
        # rewritten and the original seven-column contract remains intact.
        feedback_columns = {
            str(row[1]) for row in con.execute("PRAGMA table_info(pgq_feedback_cycles)").fetchall()
        }
        for column_name, column_ddl in (
            ("top_spa_paths_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("sparse_adjoint_sensitivities_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("spa_truncated", "INTEGER NOT NULL DEFAULT 0 CHECK(spa_truncated IN (0,1))"),
            ("math_feedback_id", "TEXT NOT NULL DEFAULT ''"),
        ):
            if column_name not in feedback_columns:
                con.execute(f"ALTER TABLE pgq_feedback_cycles ADD COLUMN {column_name} {column_ddl}")
        top_spa_paths = list(math_summary.get("spa_top_path_ranks") or [])
        adjoint_sensitivities = list(math_summary.get("sparse_adjoint_sensitivities") or [])
        con.execute(
            "INSERT INTO pgq_feedback_cycles ("
            "ts_utc, solver_witnesses, movy_static_findings, verified_findings_lines,"
            " spectral_radius_hat, primal_effort_sum, adjoint_leverage_sum,"
            " top_spa_paths_json, sparse_adjoint_sensitivities_json, spa_truncated, math_feedback_id"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                _utc_now_iso(),
                int(live_signals.get("solver_witnesses_count", 0)),
                int(live_signals.get("movy_static_findings", 0)),
                int(live_signals.get("verified_findings_lines", 0)),
                float(math_summary.get("spectral_radius_hat", 0.0)),
                float(math_summary.get("primal_effort_sum", 0.0)),
                float(math_summary.get("adjoint_leverage_sum", 0.0)),
                json.dumps(top_spa_paths, sort_keys=True, separators=(",", ":")),
                json.dumps(adjoint_sensitivities, sort_keys=True, separators=(",", ":")),
                1 if bool(math_summary.get("spa_truncated", False)) else 0,
                str(math_summary.get("math_feedback_id", "")),
            ),
        )
        con.commit()
        row_cnt = int(con.execute("SELECT COUNT(*) FROM pgq_feedback_cycles").fetchone()[0])
    finally:
        con.close()
    return {
        "status": "SQLITE_FEEDBACK_WRITTEN_DUCKPGQ_READONLY",
        "sqlite_path": str(sqlite_path),
        "feedback_rows": row_cnt,
        "top_spa_path_count": len(top_spa_paths),
        "sparse_adjoint_sensitivity_count": len(adjoint_sensitivities),
        "spa_truncated": bool(math_summary.get("spa_truncated", False)),
        "math_feedback_id": str(math_summary.get("math_feedback_id", "")),
        "duckdb_readonly": ro_info,
    }


def _attach_leontief_math_feedback_arrow(
    memory_dir: Path,
    ipc_dir: Path,
    math_summary: Dict[str, Any],
    recompute_summary: Dict[str, Any],
) -> Dict[str, Any]:
    """Serialize generation readback, validation and replacement with all prior writers."""
    from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock
    from research.quality_atlas.release_learning import leontief_prior_writer_lock_path

    with acquire_edge_writer_lock(leontief_prior_writer_lock_path(), timeout_seconds=30.0):
        return _attach_leontief_math_feedback_arrow_unlocked(
            memory_dir, ipc_dir, math_summary, recompute_summary
        )


def _attach_leontief_math_feedback_arrow_unlocked(
    memory_dir: Path,
    ipc_dir: Path,
    math_summary: Dict[str, Any],
    recompute_summary: Dict[str, Any],
) -> Dict[str, Any]:
    """Attach SPA/adjoint telemetry without changing the frozen prior columns.

    The canonical Rust consumer relies on the existing column order and the
    snapshot/checkpoint generation identity.  PKG-154 therefore stores the
    derived path ranks and sparse adjoint vector in Arrow schema metadata,
    leaving every prior value, column offset and generation field untouched.
    """
    if str(recompute_summary.get("status")) != "PRIORS_UPDATED":
        return {
            "status": "RECOMPUTE_NOT_PUBLISHED_SKIPPED",
            "base_arrow_unchanged": True,
        }
    expected_snapshot = str(recompute_summary.get("snapshot_sha256", "")).strip().lower()
    if len(expected_snapshot) != 64 or any(ch not in "0123456789abcdef" for ch in expected_snapshot):
        return {"status": "GENERATION_IDENTITY_MISSING", "base_arrow_unchanged": True}

    ipc_path = ipc_dir / "leontief_atlas_priors.arrow"
    mem_path = memory_dir / "leontief_atlas_priors.arrow"
    base_tbl = None
    base_kind = "missing"
    for candidate in (ipc_path, mem_path):
        candidate_tbl, candidate_kind = _read_arrow_any(candidate)
        if candidate_tbl is not None:
            base_tbl, base_kind = candidate_tbl, candidate_kind
            break
    if base_tbl is None:
        return {"status": "BASE_ARROW_MISSING_OR_INVALID", "kind": base_kind, "base_arrow_unchanged": True}

    # Never mix math feedback into an older/different prior generation.
    for candidate in (ipc_path, mem_path):
        candidate_tbl, _ = _read_arrow_any(candidate)
        if candidate_tbl is None:
            continue
        metadata = candidate_tbl.schema.metadata or {}
        raw_snapshot = metadata.get(b"snapshot_sha256", b"")
        try:
            candidate_snapshot = raw_snapshot.decode("ascii").strip().lower()
        except UnicodeDecodeError:
            candidate_snapshot = ""
        if candidate_snapshot != expected_snapshot:
            return {
                "status": "GENERATION_MISMATCH_SKIPPED",
                "expected_snapshot_sha256": expected_snapshot,
                "actual_snapshot_sha256": candidate_snapshot,
                "base_arrow_unchanged": True,
            }

    feedback_payload = {
        "orientation": "A[target, source]",
        "spa_top_path_ranks": list(math_summary.get("spa_top_path_ranks") or []),
        "sparse_adjoint_sensitivities": list(math_summary.get("sparse_adjoint_sensitivities") or []),
        "spa_truncated": bool(math_summary.get("spa_truncated", False)),
    }
    canonical_feedback = json.dumps(feedback_payload, sort_keys=True, separators=(",", ":"))
    feedback_id = hashlib.sha256(canonical_feedback.encode("utf-8")).hexdigest()
    if feedback_id != str(math_summary.get("math_feedback_id", "")):
        raise ValueError("math_feedback_id does not match the SPA/adjoint payload")

    metadata = dict(base_tbl.schema.metadata or {})
    metadata.update({
        b"math_feedback_schema_version": b"pkg154_t8_v1",
        b"math_feedback_id": feedback_id.encode("ascii"),
        b"math_feedback_generation_sha256": expected_snapshot.encode("ascii"),
        b"math_feedback_orientation": b"A[target, source]",
        b"spa_top_path_ranks_json": json.dumps(
            feedback_payload["spa_top_path_ranks"], sort_keys=True, separators=(",", ":")
        ).encode("utf-8"),
        b"sparse_adjoint_sensitivities_json": json.dumps(
            feedback_payload["sparse_adjoint_sensitivities"], sort_keys=True, separators=(",", ":")
        ).encode("utf-8"),
        b"spa_truncated": str(feedback_payload["spa_truncated"]).lower().encode("ascii"),
    })
    out_tbl = base_tbl.replace_schema_metadata(metadata)
    ipc_info = _atomic_write_arrow_file(ipc_path, out_tbl)
    mem_info = _atomic_write_arrow_file(mem_path, out_tbl) if mem_path.resolve() != ipc_path.resolve() else ipc_info
    for candidate in (ipc_path, mem_path):
        verified_tbl, _ = _read_arrow_any(candidate)
        verified_metadata = verified_tbl.schema.metadata if verified_tbl is not None else None
        if not verified_metadata or verified_metadata.get(b"math_feedback_id") != feedback_id.encode("ascii"):
            raise ValueError(f"Arrow math-feedback readback failed for {candidate}")
    return {
        "status": "ARROW_MATH_FEEDBACK_ATTACHED",
        "format": "arrow_ipc_file_v2_schema_metadata",
        "source_kind": base_kind,
        "math_feedback_id": feedback_id,
        "generation_sha256": expected_snapshot,
        "top_spa_path_count": len(feedback_payload["spa_top_path_ranks"]),
        "sparse_adjoint_sensitivity_count": len(feedback_payload["sparse_adjoint_sensitivities"]),
        "spa_truncated": feedback_payload["spa_truncated"],
        "ipc_arrow": ipc_info,
        "mem_arrow": mem_info,
        "prior_columns_unchanged": True,
    }


_JETSON_WINDOW_SCHEMA = b"pkg157_generation_window_v1"
_JETSON_WINDOW_BLEND_GENERATION = b"jetson_blended_generation_id"
_JETSON_WINDOW_EXPORT_SHA256 = b"jetson_blend_canonical_export_sha256"
_JETSON_WINDOW_RECEIPT_SHA256 = b"jetson_blend_delivery_receipt_sha256"


def _arrow_generation_identity(table: Any) -> Optional[Tuple[str, int, Optional[str]]]:
    """Return the validated Arrow generation envelope, or ``None`` if invalid."""
    if table is None:
        return None
    from research.quality_atlas.release_learning import compute_leontief_generation_id

    metadata = table.schema.metadata or {}
    try:
        snapshot = metadata[b"snapshot_sha256"].decode("ascii").strip().lower()
        checkpoint = int(metadata[b"checkpoint_seq"].decode("ascii").strip())
        raw_generation_id = metadata.get(b"generation_id")
        generation_id = (
            raw_generation_id.decode("ascii").strip()
            if raw_generation_id is not None
            else None
        )
    except (KeyError, UnicodeDecodeError, ValueError, TypeError):
        return None
    if (
        len(snapshot) != 64
        or any(ch not in "0123456789abcdef" for ch in snapshot)
        or checkpoint <= 0
    ):
        return None
    if (
        generation_id is not None
        and generation_id != compute_leontief_generation_id(snapshot, checkpoint)
    ):
        return None
    return snapshot, checkpoint, generation_id


def _jetson_generation_window_state(
    memory_dir: Path,
    ipc_dir: Path,
    canonical_export_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Describe the one-generation Jetson handoff window without mutating files.

    A canonical base that has not yet completed a verified Jetson blend is held
    stable.  The blend writer stamps ``_JETSON_WINDOW_BLEND_GENERATION`` only
    after exact Arrow/receipt/canonical-export agreement; that stamp releases
    precisely one subsequent recompute.  Legacy Jetson inputs without a bound
    handoff do not activate the window.
    """
    jetson_path = ipc_dir / DEFAULT_JETSON_PRIORS
    receipt_path = jetson_path.parent / "jetson_delivery_receipt.json"
    receipt = None
    handoff_present = False
    if receipt_path.is_file():
        try:
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError):
            receipt = None
        handoff_present = bool(
            isinstance(receipt, dict)
            and receipt.get("canonical_generation_bound") is True
        )
    if not handoff_present and jetson_path.is_file():
        jetson_tbl, _ = _read_arrow_any(jetson_path)
        jetson_metadata = jetson_tbl.schema.metadata if jetson_tbl is not None else {}
        handoff_present = (
            (jetson_metadata or {}).get(b"canonical_generation_bound", b"").lower()
            == b"true"
        )
    if not handoff_present:
        return {"status": "INACTIVE_LEGACY_OR_ABSENT", "hold_base": False}

    base_path = ipc_dir / "leontief_atlas_priors.arrow"
    if not base_path.is_file():
        mem_base = memory_dir / "leontief_atlas_priors.arrow"
        if mem_base.is_file():
            base_path = mem_base
    base_tbl, _ = _read_arrow_any(base_path)
    base_generation = _arrow_generation_identity(base_tbl)
    if base_generation is None or base_generation[2] is None:
        return {
            "status": "CANONICAL_BASE_RECOMPUTE_REQUIRED",
            "hold_base": False,
            "delivery_receipt_present": receipt_path.is_file(),
        }

    jetson_tbl, _ = _read_arrow_any(jetson_path)
    jetson_generation = _arrow_generation_identity(jetson_tbl)
    canonical_generation_id = (
        jetson_generation[2]
        if jetson_generation is not None and jetson_generation[2] is not None
        else base_generation[2]
    )
    divergent_base = (
        jetson_generation is not None and jetson_generation != base_generation
    )
    metadata = base_tbl.schema.metadata or {}
    completed_generation = metadata.get(_JETSON_WINDOW_BLEND_GENERATION)
    if (
        metadata.get(b"jetson_generation_window_schema") == _JETSON_WINDOW_SCHEMA
        and completed_generation is not None
        and completed_generation.decode("ascii", "ignore").strip() == canonical_generation_id
    ):
        return {
            "status": "BLEND_COMPLETE_RECOMPUTE_ALLOWED",
            "hold_base": False,
            "base_generation_id": base_generation[2],
            "base_snapshot_sha256": base_generation[0],
            "jetson_generation_id": canonical_generation_id,
            "divergent_base": divergent_base,
            "delivery_receipt_present": receipt_path.is_file(),
        }
    return {
        "status": "WAITING_FOR_EXACT_JETSON_GENERATION",
        "hold_base": True,
        "base_generation_id": base_generation[2],
        "base_snapshot_sha256": base_generation[0],
        "jetson_generation_id": canonical_generation_id,
        "divergent_base": divergent_base,
        "canonical_handoff_present": canonical_export_path is not None,
        "delivery_receipt_present": receipt_path.is_file(),
    }


def _run_leontief_recompute_with_jetson_window(
    memory_dir: Path,
    ipc_dir: Path,
    recompute: Callable[[], Dict[str, Any]],
    canonical_export_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Hold an unblended base stable, then release one fresh VM generation."""
    window = _jetson_generation_window_state(
        memory_dir, ipc_dir, canonical_export_path=canonical_export_path
    )
    if window.get("hold_base") is True:
        return {
            "status": "JETSON_GENERATION_WINDOW_HELD",
            "base_arrow_unchanged": True,
            "jetson_generation_window": window,
        }
    result = dict(recompute())
    if result.get("status") == "PRIORS_UPDATED":
        result["jetson_generation_window"] = {
            "status": "OPEN_FOR_EXACT_JETSON_DELIVERY",
            "hold_base": False,
            "base_generation_id": result.get("generation_id"),
            "base_snapshot_sha256": result.get("snapshot_sha256"),
        }
    else:
        result["jetson_generation_window"] = window
    return result


def _blend_jetson_priors_arrow(
    memory_dir: Path,
    ipc_dir: Path,
    blend_weight: float = 0.25,
    canonical_export_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Blend fresh Jetson CUDA 13.2 priors into `leontief_atlas_priors.arrow` safely.

    Enforces strict Apache Arrow IPC v2 binary format verification before `os.replace()`.
    """
    import pyarrow as pa

    base_path = ipc_dir / "leontief_atlas_priors.arrow"
    if not base_path.is_file():
        mem_base = memory_dir / "leontief_atlas_priors.arrow"
        if mem_base.is_file():
            base_path = mem_base

    base_sha_before = (
        hashlib.sha256(base_path.read_bytes()).hexdigest() if base_path.is_file() else None
    )
    base_tbl, base_kind = _read_arrow_any(base_path)
    base_sha_after = (
        hashlib.sha256(base_path.read_bytes()).hexdigest() if base_path.is_file() else None
    )
    if base_tbl is None:
        return {"status": "base_arrow_missing_or_invalid", "kind": base_kind, "path": str(base_path)}

    from research.quality_atlas.release_learning import compute_leontief_generation_id

    base_generation = _arrow_generation_identity(base_tbl)
    jetson_path = ipc_dir / DEFAULT_JETSON_PRIORS
    jetson_sha_before = (
        hashlib.sha256(jetson_path.read_bytes()).hexdigest() if jetson_path.is_file() else None
    )
    jetson_tbl, jetson_kind = _read_arrow_any(jetson_path)
    jetson_sha_after = (
        hashlib.sha256(jetson_path.read_bytes()).hexdigest() if jetson_path.is_file() else None
    )
    jetson_generation = _arrow_generation_identity(jetson_tbl) if jetson_tbl is not None else None
    delivery_generation: Optional[Tuple[str, int, str]] = None
    delivery_arrow_sha256: Optional[str] = None
    delivery_receipt_sha256: Optional[str] = None
    canonical_export_sha256: Optional[str] = None
    delivery_receipt_path = jetson_path.parent / "jetson_delivery_receipt.json"
    try:
        delivery_receipt_raw = delivery_receipt_path.read_bytes()
        delivery_receipt_sha256 = hashlib.sha256(delivery_receipt_raw).hexdigest()
        receipt = json.loads(delivery_receipt_raw.decode("utf-8"))
        if (
            receipt.get("schema_version") != "pkg157-jetson-delivery-receipt-v2"
            or receipt.get("canonical_generation_bound") is not True
        ):
            raise ValueError("not a canonical-generation-bound Jetson receipt")
        delivery_snapshot = str(receipt.get("snapshot_sha256") or "").strip().lower()
        raw_delivery_checkpoint = receipt.get("checkpoint_seq")
        if isinstance(raw_delivery_checkpoint, bool):
            raise ValueError("boolean checkpoint")
        delivery_checkpoint = int(raw_delivery_checkpoint)
        delivery_generation_id = str(receipt.get("generation_id") or "").strip()
        if delivery_generation_id != compute_leontief_generation_id(
            delivery_snapshot, delivery_checkpoint
        ):
            raise ValueError("receipt generation identity mismatch")
        canonical_export_sha256 = str(receipt.get("canonical_export_sha256") or "").strip().lower()
        if len(canonical_export_sha256) != 64 or any(
            ch not in "0123456789abcdef" for ch in canonical_export_sha256
        ):
            raise ValueError("canonical export provenance missing")
        delivery_generation = (delivery_snapshot, delivery_checkpoint, delivery_generation_id)
        delivery_arrow_sha256 = str(receipt.get("arrow_sha256") or "").strip().lower()
    except (OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError):
        delivery_generation = None
        delivery_arrow_sha256 = None
        delivery_receipt_sha256 = None
        canonical_export_sha256 = None
    jetson_metadata = jetson_tbl.schema.metadata if jetson_tbl is not None else {}
    jetson_bound = bool(
        (jetson_metadata or {}).get(b"canonical_generation_bound", b"").strip().lower()
        == b"true"
    )
    jetson_canonical_export_sha256 = (
        (jetson_metadata or {}).get(b"canonical_export_sha256", b"")
        .decode("ascii", "ignore")
        .strip()
        .lower()
    )

    # A live VM base may advance after the immutable export was taken.  Such a
    # divergent base is eligible only through an explicit, independently read
    # canonical anchor.  Without that anchor the historical exact-generation
    # guard remains unchanged (including all legacy and negative-test paths).
    canonical_anchor_generation: Optional[Tuple[str, int, str]] = None
    canonical_anchor_sha256: Optional[str] = None
    canonical_anchor_error: Optional[str] = None
    if canonical_export_path is not None:
        try:
            from scripts.ops.run_jetson_cuda_leontief_worker import (
                read_canonical_leontief_generation,
            )

            anchor = read_canonical_leontief_generation(canonical_export_path)
            canonical_anchor_generation = (
                str(anchor["snapshot_sha256"]),
                int(anchor["checkpoint_seq"]),
                str(anchor["generation_id"]),
            )
            canonical_anchor_sha256 = str(anchor["canonical_export_sha256"])
        except (OSError, UnicodeError, ValueError, TypeError, KeyError) as exc:
            canonical_anchor_error = str(exc)

    canonical_generation_required = bool(
        (base_generation is not None and base_generation[2] is not None)
        or (jetson_generation is not None and jetson_generation[2] is not None)
    )
    divergent_handoff = bool(
        canonical_generation_required
        and base_generation is not None
        and jetson_generation is not None
        and delivery_generation is not None
        and canonical_export_path is not None
        and canonical_anchor_generation == delivery_generation
        and canonical_anchor_sha256 == canonical_export_sha256
        and jetson_generation == delivery_generation
        # PKG161-ASTRA-P0 (divergent handoff): the FULL generation identity
        # must match -- snapshot_sha256 AND checkpoint_seq.  The previous
        # checkpoint-only comparison (base_generation[1] == jetson_generation[1])
        # allowed a DIVERGENT snapshot digest under the same checkpoint to
        # continue the base generation label.  Fail-closed: a digest
        # divergence at the same checkpoint is NOT a handoff -- it requires
        # an exact-snapshot re-solve or an unambiguous NEW derived
        # generation, never a base-label continuation.
        and base_generation[0] == jetson_generation[0]
        and base_generation[1] == jetson_generation[1]
        and jetson_bound
        and jetson_canonical_export_sha256 == canonical_export_sha256
    )
    base_generation_mismatch = bool(
        base_generation is None
        or jetson_generation is None
        or base_generation[1] != jetson_generation[1]
        or (
            base_generation == jetson_generation
            and canonical_export_sha256 != base_sha_after
        )
        or (
            base_generation != jetson_generation
            and not divergent_handoff
        )
    )
    delivery_mismatch = canonical_generation_required and (
        delivery_generation != jetson_generation
        or base_generation_mismatch
        or delivery_arrow_sha256 is None
        or delivery_receipt_sha256 is None
        or jetson_sha_before is None
        or jetson_sha_before != jetson_sha_after
        or delivery_arrow_sha256 != jetson_sha_after
        or base_sha_before is None
        or base_sha_before != base_sha_after
    )
    generation_mismatch = bool(
        base_generation is None
        or jetson_generation is None
        or (
            jetson_generation[:2] != base_generation[:2]
            and not divergent_handoff
        )
        or delivery_mismatch
    )
    if jetson_tbl is not None and jetson_tbl.num_rows > 0 and generation_mismatch:
        # Never blend an auxiliary generation into the local Arrow while
        # retaining the local snapshot label. Leave both existing files
        # untouched; the Rust controller applies the same source-selection
        # rule before any prior merge.
        return {
            "status": "GENERATION_MISMATCH_SKIPPED",
            "base_generation": base_generation[:2] if base_generation is not None else None,
            "jetson_generation": jetson_generation[:2] if jetson_generation is not None else None,
            "delivery_generation": delivery_generation[:2] if delivery_generation is not None else None,
            "base_generation_id": base_generation[2] if base_generation is not None else None,
            "jetson_generation_id": jetson_generation[2] if jetson_generation is not None else None,
            "delivery_receipt_verified": False,
            "receipt_canonical_export_sha256": canonical_export_sha256,
            "base_canonical_export_sha256": base_sha_after,
            "jetson_source_kind": jetson_kind,
            "divergent_base": (
                base_generation is not None
                and jetson_generation is not None
                and base_generation != jetson_generation
            ),
            "canonical_handoff_verified": divergent_handoff,
            "canonical_handoff_error": canonical_anchor_error,
            "blended_rows": 0,
            "base_arrow_unchanged": True,
        }
    if (
        jetson_tbl is not None
        and jetson_tbl.num_rows > 0
        and base_generation is not None
        and jetson_generation is not None
        and base_generation != jetson_generation
    ):
        # PKG-162 (Astra-P0, Coordinator 2026-12-29): a Base label must NEVER
        # silently continue with divergent Base/Jetson snapshot_sha256 values at
        # the same checkpoint. Blending foreign rows into the base-labeled Arrow
        # requires an explicit NEW derived generation (or an exact-snapshot
        # re-solve). Fail closed: leave both files untouched and demand the
        # derived generation.
        return {
            "status": "DERIVED_GENERATION_REQUIRED",
            "base_generation": base_generation[:2],
            "jetson_generation": jetson_generation[:2],
            "delivery_generation": (
                delivery_generation[:2] if delivery_generation is not None else None
            ),
            "base_generation_id": base_generation[2],
            "jetson_generation_id": jetson_generation[2],
            "delivery_receipt_verified": False,
            "receipt_canonical_export_sha256": canonical_export_sha256,
            "base_canonical_export_sha256": base_sha_after,
            "jetson_source_kind": jetson_kind,
            "divergent_base": True,
            "canonical_handoff_verified": False,
            "canonical_handoff_error": (
                "divergent base/jetson snapshot_sha256 requires a new derived generation"
                " (base-label continuation forbidden)"
            ),
            "blended_rows": 0,
            "base_arrow_unchanged": True,
        }
    blended_rows = 0
    if jetson_tbl is not None and jetson_tbl.num_rows > 0:
        # Build lookup from Jetson rows keyed by lowercase protocol_slug
        j_dict = jetson_tbl.to_pydict()
        j_by_proto: Dict[str, Tuple[float, float, float]] = {}
        j_slugs = j_dict.get("protocol_slug") or []
        j_x = j_dict.get("stage_effort_x") or []
        j_y = j_dict.get("adjoint_y") or []
        j_p = j_dict.get("bounded_e1_prior") or []
        for idx, slug in enumerate(j_slugs):
            key = str(slug or "").strip().lower().replace("_", "-")
            if not key:
                continue
            try:
                xv = float(j_x[idx]) if idx < len(j_x) and j_x[idx] is not None else 0.0
                yv = float(j_y[idx]) if idx < len(j_y) and j_y[idx] is not None else 0.0
                pv = float(j_p[idx]) if idx < len(j_p) and j_p[idx] is not None else 0.0
                if all(math.isfinite(v) for v in (xv, yv, pv)):
                    j_by_proto[key] = (xv, yv, pv)
            except (TypeError, ValueError):
                continue

        if j_by_proto:
            b_dict = base_tbl.to_pydict()
            b_slugs = b_dict.get("protocol_slug") or []
            alpha = max(0.0, min(0.5, float(blend_weight)))
            for col in ("stage_effort_x", "primal_effort", "leontief_total_effort", "adjoint_y", "adjoint_leverage", "adjoint_sensitivity", "bounded_e1_prior", "e1_prior_bonus"):
                if col not in b_dict:
                    continue
                vals = list(b_dict[col])
                for i, slug in enumerate(b_slugs):
                    key = str(slug or "").strip().lower().replace("_", "-")
                    if key not in j_by_proto:
                        continue
                    jx, jy, jp = j_by_proto[key]
                    jv = jx if col in ("stage_effort_x", "primal_effort", "leontief_total_effort") else (jy if "adjoint" in col else jp)
                    cur = vals[i]
                    if cur is None:
                        continue
                    try:
                        cf = float(cur)
                        if math.isfinite(cf):
                            vals[i] = round((1.0 - alpha) * cf + alpha * jv, 6)
                            if col == "bounded_e1_prior":
                                blended_rows += 1
                    except (TypeError, ValueError):
                        pass
                b_dict[col] = vals
            if "imported_at" in b_dict:
                now_iso = _utc_now_iso()
                b_dict["imported_at"] = [now_iso] * len(b_slugs)
            if "imported_at_unix" in b_dict:
                now_u = int(time.time())
                b_dict["imported_at_unix"] = [now_u] * len(b_slugs)
            out_tbl = pa.table(b_dict, schema=base_tbl.schema)
        else:
            out_tbl = base_tbl
    else:
        out_tbl = base_tbl

    window_completed = bool(
        canonical_generation_required
        and not generation_mismatch
        and base_generation is not None
        and base_generation[2] is not None
        and jetson_generation is not None
        and jetson_generation[2] is not None
        and jetson_tbl is not None
        and jetson_tbl.num_rows > 0
    )
    if window_completed:
        # Detect a concurrent VM-base, Jetson-Arrow or receipt replacement
        # between validation and the atomic publish.  Never blend across it.
        current_base_sha = (
            hashlib.sha256(base_path.read_bytes()).hexdigest() if base_path.is_file() else None
        )
        current_jetson_sha = (
            hashlib.sha256(jetson_path.read_bytes()).hexdigest() if jetson_path.is_file() else None
        )
        try:
            current_receipt_sha = hashlib.sha256(delivery_receipt_path.read_bytes()).hexdigest()
        except OSError:
            current_receipt_sha = None
        current_canonical_sha = (
            hashlib.sha256(canonical_export_path.read_bytes()).hexdigest()
            if canonical_export_path is not None and canonical_export_path.is_file()
            else None
        )
        if (
            current_base_sha != base_sha_after
            or current_jetson_sha != jetson_sha_after
            or current_receipt_sha != delivery_receipt_sha256
            or (
                canonical_export_path is not None
                and current_canonical_sha != canonical_anchor_sha256
            )
        ):
            return {
                "status": "GENERATION_MISMATCH_SKIPPED",
                "reason": "generation_window_inputs_changed_during_blend",
                "blended_rows": 0,
                "delivery_receipt_verified": False,
                "base_arrow_unchanged": True,
            }
        metadata = dict(out_tbl.schema.metadata or {})
        metadata.update({
            b"jetson_generation_window_schema": _JETSON_WINDOW_SCHEMA,
            _JETSON_WINDOW_BLEND_GENERATION: str(jetson_generation[2]).encode("ascii"),
            _JETSON_WINDOW_EXPORT_SHA256: str(canonical_export_sha256).encode("ascii"),
            _JETSON_WINDOW_RECEIPT_SHA256: str(delivery_receipt_sha256).encode("ascii"),
            b"jetson_blend_base_generation_id": str(base_generation[2]).encode("ascii"),
        })
        out_tbl = out_tbl.replace_schema_metadata(metadata)

    ipc_out = ipc_dir / "leontief_atlas_priors.arrow"
    mem_out = memory_dir / "leontief_atlas_priors.arrow"
    ipc_info = _atomic_write_arrow_file(ipc_out, out_tbl)
    mem_info = _atomic_write_arrow_file(mem_out, out_tbl) if mem_out.resolve() != ipc_out.resolve() else ipc_info
    return {
        "status": "BLENDED_ARROW_IPC_V2" if blended_rows > 0 else "VERIFIED_ARROW_IPC_V2",
        "jetson_source_kind": jetson_kind,
        "blended_rows": blended_rows,
        "generation_id": base_generation[2] if base_generation is not None else None,
        "base_generation_id": base_generation[2] if base_generation is not None else None,
        "jetson_generation_id": jetson_generation[2] if jetson_generation is not None else None,
        "divergent_base": (
            base_generation is not None
            and jetson_generation is not None
            and base_generation != jetson_generation
        ),
        "canonical_handoff_verified": divergent_handoff,
        "delivery_receipt_verified": window_completed,
        "generation_window_completed": window_completed,
        "canonical_export_sha256": canonical_export_sha256 if window_completed else None,
        "ipc_arrow": ipc_info,
        "mem_arrow": mem_info,
    }


def _blend_jetson_priors_arrow_with_writer_lock(
    memory_dir: Path,
    ipc_dir: Path,
    *,
    canonical_export_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Serialize the complete validate/blend/publish transaction with prior writers."""
    from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock
    from research.quality_atlas.release_learning import leontief_prior_writer_lock_path

    with acquire_edge_writer_lock(leontief_prior_writer_lock_path(), timeout_seconds=30.0):
        return _blend_jetson_priors_arrow(
            memory_dir, ipc_dir, canonical_export_path=canonical_export_path
        )


def _atomic_write_arrow_stream(target: Path, table: Any) -> Dict[str, Any]:
    """Write a PyArrow Table as Arrow IPC v2 stream, verify with open_stream before os.replace()."""
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".{target.name}.tmp.{os.getpid()}"
    try:
        with pa.OSFile(str(tmp), "wb") as out_fh:
            with pa_ipc.new_stream(out_fh, table.schema) as writer:
                writer.write_table(table)
        with open(tmp, "rb") as fh:
            reader = pa_ipc.open_stream(fh)
            verified = reader.read_all()
            n_rows = int(verified.num_rows)
            n_cols = int(verified.num_columns)
            del reader
            del verified
        if n_rows != int(table.num_rows) or n_cols != int(table.num_columns):
            raise ValueError(
                f"Arrow IPC stream verify mismatch: wrote ({table.num_rows}, {table.num_columns}), "
                f"read ({n_rows}, {n_cols})"
            )
        os.replace(tmp, target)
        return {
            "path": str(target),
            "format": "arrow_ipc_stream_v2",
            "rows": n_rows,
            "cols": n_cols,
            "size_bytes": int(target.stat().st_size),
        }
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _is_skry_row(row: Dict[str, Any]) -> bool:
    pid = str(row.get("pattern_id") or "")
    dc = str(row.get("defect_class") or "")
    src = str(row.get("source_tool") or "")
    cat = str(row.get("category") or "")
    return (
        pid.startswith("PAT_SKRY_")
        or dc.startswith("SKRY_")
        or src.lower() == "skry"
        or cat.startswith("STATIC_SKRY_")
    )


def _is_static_fact_row(row: Dict[str, Any]) -> bool:
    pid = str(row.get("pattern_id") or "")
    wp = str(row.get("w_predicate") or "")
    cat = str(row.get("category") or "")
    return (
        _is_skry_row(row)
        or pid.startswith("PAT_MSGRAPH_")
        or wp == "W8_STATIC_INVARIANT"
        or cat.startswith("STATIC_")
    )


def _fact_dedup_key(row: Dict[str, Any]) -> str:
    def field(*names: str) -> str:
        # Aliases are fallbacks for empty fields only; a non-empty canonical
        # value always wins and no single id may collapse distinct W-facts.
        for name in names:
            raw = row.get(name)
            value = "" if raw is None else str(raw).strip()
            if value:
                return value
        return ""

    values = (
        field("target").lower(),
        field("module").lower(),
        field("protocol").lower(),
        field("w_predicate"),
        field("defect_class"),
        field("pattern_id", "fact_id", "id"),
    )
    return "|".join(values) if any(values) else ""


def _load_static_kuzu_facts_jsonl(ipc_dir: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    """Read local `static_kuzu_facts.jsonl` + any `peer/static_kuzu_facts.*.jsonl`."""
    candidates: List[Path] = []
    local_facts = ipc_dir / "static_kuzu_facts.jsonl"
    if local_facts.is_file():
        candidates.append(local_facts)
    peer_dir = ipc_dir / "peer"
    if peer_dir.is_dir():
        candidates.extend(sorted(peer_dir.glob("static_kuzu_facts.*.jsonl")))

    facts: List[Dict[str, str]] = []
    sources: List[str] = []
    cols = (
        "target",
        "module",
        "protocol",
        "defect_class",
        "w_predicate",
        "pattern_id",
        "category",
        "title",
        "relation_hint",
    )
    for fp in candidates:
        sources.append(str(fp))
        try:
            with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        obj = json.loads(s)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    norm = {c: str(obj.get(c) or "") for c in cols}
                    if not norm["pattern_id"]:
                        norm["pattern_id"] = str(obj.get("fact_id") or obj.get("id") or "")
                    facts.append(norm)
        except OSError:
            continue
    return facts, sources


def _verify_kuzu_l2_arrow(memory_dir: Path, ipc_dir: Path) -> Dict[str, Any]:
    """Merge static facts into Ladybug-first Arrow IPC, preserving every legacy row read-only."""
    import pyarrow as pa

    cols = [
        "target",
        "module",
        "protocol",
        "defect_class",
        "w_predicate",
        "pattern_id",
        "category",
        "title",
        "relation_hint",
    ]
    lbug_ipc_p = ipc_dir / "lbug_l2_w1_w10.arrow"
    lbug_mem_p = memory_dir / "lbug_l2_w1_w10.arrow"
    ipc_p = ipc_dir / "kuzu_l2_w1_w10.arrow"
    mem_p = memory_dir / "kuzu_l2_w1_w10.arrow"
    source_tables = [
        ("ladybug", lbug_ipc_p, *_read_arrow_any(lbug_ipc_p)),
        ("ladybug", lbug_mem_p, *_read_arrow_any(lbug_mem_p)),
        ("kuzu_legacy_fallback", ipc_p, *_read_arrow_any(ipc_p)),
        ("kuzu_legacy_fallback", mem_p, *_read_arrow_any(mem_p)),
    ]
    # Older single-writer deployments left optional legacy siblings beside
    # the canonical files. Read every such sibling additively, but never
    # delete/rename it or treat it as a replacement for the primary union.
    seen_source_paths = {entry[1].resolve() for entry in source_tables}
    for backend, primary in (
        ("ladybug", lbug_ipc_p),
        ("ladybug", lbug_mem_p),
        ("kuzu_legacy_fallback", ipc_p),
        ("kuzu_legacy_fallback", mem_p),
    ):
        if not primary.parent.is_dir():
            continue
        siblings = {
            candidate
            for pattern in (f"{primary.stem}*legacy*", f"legacy*{primary.name}")
            for candidate in primary.parent.glob(pattern)
            if candidate.is_file() and ".tmp." not in candidate.name
        }
        for sibling in sorted(siblings):
            resolved = sibling.resolve()
            if resolved in seen_source_paths:
                continue
            seen_source_paths.add(resolved)
            source_tables.append((backend, sibling, *_read_arrow_any(sibling)))
    valid_tables = [entry for entry in source_tables if entry[2] is not None]
    source_backend = (
        "ladybug"
        if any(entry[0] == "ladybug" for entry in valid_tables)
        else ("kuzu_legacy_fallback" if valid_tables else "missing")
    )
    # Preserve metadata from the first primary source, falling back only when Ladybug is absent.
    base_tbl = valid_tables[0][2] if valid_tables else None

    def _meta_int(tbl: Optional[Any], key: bytes) -> int:
        if tbl is None or not tbl.schema.metadata or key not in tbl.schema.metadata:
            return 0
        try:
            return int(tbl.schema.metadata[key].decode("utf-8"))
        except Exception:
            return 0

    prev_skry = max((_meta_int(entry[2], b"skry_edges_count") for entry in valid_tables), default=0)
    prev_static = max((_meta_int(entry[2], b"static_facts_count") for entry in valid_tables), default=0)

    facts, fact_sources = _load_static_kuzu_facts_jsonl(ipc_dir)
    if base_tbl is None and not facts:
        return {
            "status": "MISSING_OR_INVALID",
            "source_backend": source_backend,
            "source_kinds": {str(entry[1]): entry[3] for entry in source_tables},
        }

    base_rows: List[Dict[str, str]] = []
    seen_keys = set()
    for _backend, _path, table, _kind in valid_tables:
        b_cols = set(table.schema.names)
        if all(c in b_cols for c in cols):
            records = table.select(cols).to_pylist()
        else:
            # Preserve all existing rows using stringified values for matching cols
            records = table.to_pylist()
        for rec in records:
            normalized = {c: str(rec.get(c) or "") for c in cols}
            key = _fact_dedup_key(normalized)
            if key and key not in seen_keys:
                seen_keys.add(key)
                base_rows.append(normalized)

    appended = 0
    for f_row in facts:
        k = _fact_dedup_key(f_row)
        if not k or k in seen_keys:
            continue
        seen_keys.add(k)
        base_rows.append(f_row)
        appended += 1

    # Compute exact counts & never regress metadata
    skry_count = sum(1 for r in base_rows if _is_skry_row(r))
    static_count = sum(1 for r in base_rows if _is_static_fact_row(r))
    final_skry = max(prev_skry, skry_count)
    final_static = max(prev_static, static_count)
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Preserve non-managed metadata keys from base table
    merged_meta: Dict[bytes, bytes] = {}
    if base_tbl is not None and base_tbl.schema.metadata:
        for mk, mv in base_tbl.schema.metadata.items():
            merged_meta[mk] = mv
    merged_meta[b"skry_edges_count"] = str(final_skry).encode("utf-8")
    merged_meta[b"static_facts_count"] = str(final_static).encode("utf-8")
    merged_meta[b"updated_at"] = updated_at.encode("utf-8")
    merged_meta[b"source_backend"] = b"ladybug"
    merged_meta[b"input_source_backend"] = source_backend.encode("utf-8")

    schema = pa.schema([(c, pa.string()) for c in cols], metadata=merged_meta)
    col_data = {c: [r[c] for r in base_rows] for c in cols}
    out_tbl = pa.table(col_data, schema=schema)

    lbug_ipc_info = _atomic_write_arrow_stream(lbug_ipc_p, out_tbl)
    lbug_mem_info = (
        _atomic_write_arrow_stream(lbug_mem_p, out_tbl)
        if lbug_mem_p.resolve() != lbug_ipc_p.resolve()
        else lbug_ipc_info
    )
    ipc_info = _atomic_write_arrow_stream(ipc_p, out_tbl)
    mem_info = _atomic_write_arrow_stream(mem_p, out_tbl) if mem_p.resolve() != ipc_p.resolve() else ipc_info
    return {
        "status": "MERGED_VALID_STREAM" if appended > 0 else "VALID_STREAM",
        "kind": "stream",
        "rows": int(out_tbl.num_rows),
        "cols": int(out_tbl.num_columns),
        "appended_facts": appended,
        "fact_sources": fact_sources,
        "skry_edges_count": final_skry,
        "static_facts_count": final_static,
        "updated_at": updated_at,
        "source_backend": "ladybug",
        "input_source_backend": source_backend,
        "graph_hint_policy": "ladybug_first_legacy_kuzu_alias",
        "ipc_stream": ipc_info,
        "mem_stream": mem_info,
        "lbug_ipc_stream": lbug_ipc_info,
        "lbug_mem_stream": lbug_mem_info,
    }


PKG148_BUS_SQLITE_FILENAME = "shadow_ipc_bus.sqlite3"
LEGACY_LEONTIEF_UCB1_ASSIGNMENTS_FILE = "leontief_ucb1_next_assignments.json"
PKG148_BUS_ERROR_STATUSES = ("ERROR", "SKIPPED_LIVE_INPUTS_MISSING")

# Inline mirror of the shared STRICT-SQLite-WAL contract DDL. Kept
# byte-identical with research.quality_atlas.release_learning.LEONTIEF_UCB1_BUS_DDL
# (the identity is asserted by tests/test_pkg148_live_feedback.py). Used ONLY
# when the canonical release_learning module is not importable - the exact
# failure mode this mirror guards - so the shared contract still holds.
_PKG148_BUS_DDL_MIRROR: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS leontief_ucb1_generation (
    generation_id TEXT PRIMARY KEY,
    write_seq INTEGER NOT NULL,
    checkpoint_seq INTEGER NOT NULL,
    status TEXT NOT NULL,
    reward_policy TEXT NOT NULL,
    gamma REAL NOT NULL,
    exploration_reserve_ratio REAL NOT NULL,
    primal_rel_l1 REAL NOT NULL,
    primal_rel_linf REAL NOT NULL,
    adjoint_rel_l1 REAL NOT NULL,
    adjoint_rel_linf REAL NOT NULL,
    receipts_verified INTEGER NOT NULL,
    effect_sequences_differ INTEGER NOT NULL,
    effect_improved_boosted_targets INTEGER NOT NULL,
    effect_boosted_target_count INTEGER NOT NULL,
    effect_mean_boosted_rank_delta REAL NOT NULL,
    effect_exploitation_selections INTEGER NOT NULL,
    effect_distinct_exploitation_targets INTEGER NOT NULL,
    source_priors_sha256 TEXT NOT NULL,
    source_edges_sha256 TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    schema_version INTEGER NOT NULL DEFAULT 1,
    UNIQUE(write_seq),
    CHECK(status IN ('SUCCESS','ERROR','SKIPPED_LIVE_INPUTS_MISSING')),
    CHECK(receipts_verified IN (0,1)),
    CHECK(effect_sequences_differ IN (0,1))
) STRICT""",
    """CREATE TABLE IF NOT EXISTS leontief_ucb1_assignment (
    generation_id TEXT NOT NULL,
    rank INTEGER NOT NULL,
    step INTEGER NOT NULL,
    target_key TEXT NOT NULL,
    is_exploration INTEGER NOT NULL,
    channel TEXT NOT NULL,
    PRIMARY KEY(generation_id,rank),
    FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation(generation_id) ON DELETE CASCADE,
    CHECK(is_exploration IN (0,1)),
    CHECK(channel IN ('head','exploitation'))
) STRICT""",
    """CREATE TABLE IF NOT EXISTS leontief_ucb1_receipt (
    generation_id TEXT NOT NULL,
    reader_id TEXT NOT NULL,
    total_steps INTEGER NOT NULL,
    exploration_pulls INTEGER NOT NULL,
    verified INTEGER NOT NULL,
    PRIMARY KEY(generation_id,reader_id),
    FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation(generation_id) ON DELETE CASCADE,
    CHECK(verified IN (0,1))
) STRICT""",
)


def _remove_legacy_pkg148_ucb1_artifact(ipc_dir: Path) -> bool:
    """Remove a legacy pre-CR3 JSON control artifact (best effort, reported).

    PKG-148 CR3: no JSON control artifact exists in the control path any
    more; a leftover pre-CR3 `leontief_ucb1_next_assignments.json` is
    removed on every bus generation write so a not-yet-migrated legacy
    consumer can never keep consuming a stale SUCCESS.
    """
    legacy = Path(ipc_dir) / LEGACY_LEONTIEF_UCB1_ASSIGNMENTS_FILE
    try:
        if legacy.is_file():
            legacy.unlink()
            return True
    except OSError:
        return False
    return False


def _sha256_file_best_effort(path: Optional[Path]) -> str:
    """SHA-256 of a file's bytes; empty string when missing/unreadable."""
    if path is None:
        return ""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def _read_pkg148_bus_latest_generation(bus_path: Path) -> Optional[Dict[str, Any]]:
    """Newest leontief_ucb1_generation row (write_seq/status/receipts_verified) or None.

    Read-only (`?mode=ro`). A missing bus file or not-yet-initialized tables
    are the idle state (None); any other read error propagates fail-closed.

    PKG-148 CR4: this mirrors the shared reader's FIRST query - the GLOBALLY
    newest write_seq row without any generation filter. A supplemental
    error-class generation written behind it carries a synthetic
    non-attributable id (pkg148-cp<cp>-ws<seq>) and therefore blocks every
    older SUCCESS through the CR4-1 reader gate (fail-closed).
    """
    if not bus_path.is_file():
        return None
    uri = bus_path.resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=10.0)
    try:
        try:
            row = con.execute(
                "SELECT generation_id, write_seq, status, receipts_verified"
                " FROM leontief_ucb1_generation ORDER BY write_seq DESC LIMIT 1"
            ).fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                return None
            raise
        if row is None:
            return None
        return {
            "generation_id": str(row[0]),
            "write_seq": int(row[1]),
            "status": str(row[2]),
            "receipts_verified": int(row[3]),
        }
    finally:
        con.close()


def _write_pkg148_bus_fail_closed_generation_mirror(
    bus_path: Path,
    *,
    status: str,
    error_type: str,
    error: str,
    priors_path: Optional[Path] = None,
    dual_graph_state_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Inline mirror of the canonical fail-closed generation writer.

    Publishes ONE error-class generation (schema init + generation row in a
    single BEGIN IMMEDIATE transaction, WAL, foreign_keys=ON, monotonic
    write_seq, receipts_verified=0, no assignments, residuum sentinels 1.0 -
    explicitly above the 1e-9 reader tolerance) using the byte-identical
    `_PKG148_BUS_DDL_MIRROR`. Provenance (checkpoint and source hashes) is
    recovered best-effort exactly like the canonical writer. Bus write
    failures propagate so the caller can surface ERROR instead of silently
    keeping a consumable SUCCESS.
    """
    status_value = str(status).strip()
    if status_value not in PKG148_BUS_ERROR_STATUSES:
        raise ValueError(f"invalid fail-closed bus status: {status_value!r}")
    source_priors_sha256 = _sha256_file_best_effort(priors_path)
    source_edges_sha256 = _sha256_file_best_effort(dual_graph_state_path)
    checkpoint_seq = 0
    if priors_path is not None:
        try:
            envelope = json.loads(Path(priors_path).read_text(encoding="utf-8"))
            raw_checkpoint = (
                envelope.get("checkpoint_seq") if isinstance(envelope, dict) else None
            )
            if (
                isinstance(raw_checkpoint, int)
                and not isinstance(raw_checkpoint, bool)
                and raw_checkpoint > 0
            ):
                checkpoint_seq = int(raw_checkpoint)
        except (OSError, UnicodeError, ValueError):
            checkpoint_seq = 0

    con = sqlite3.connect(str(bus_path), timeout=30.0, isolation_level=None)
    committed = False
    generation_id = ""
    write_seq = 0
    updated_at = _utc_now_iso()
    try:
        con.execute("PRAGMA busy_timeout=30000")
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE")
        for ddl in _PKG148_BUS_DDL_MIRROR:
            con.execute(ddl)
        write_seq = int(
            con.execute(
                "SELECT COALESCE(MAX(write_seq), 0) FROM leontief_ucb1_generation"
            ).fetchone()[0]
        ) + 1
        generation_id = f"pkg148-cp{checkpoint_seq}-ws{write_seq:08d}"
        con.execute(
            "INSERT INTO leontief_ucb1_generation ("
            "generation_id, write_seq, checkpoint_seq, status, reward_policy, gamma,"
            " exploration_reserve_ratio, primal_rel_l1, primal_rel_linf, adjoint_rel_l1,"
            " adjoint_rel_linf, receipts_verified, effect_sequences_differ,"
            " effect_improved_boosted_targets, effect_boosted_target_count,"
            " effect_mean_boosted_rank_delta, effect_exploitation_selections,"
            " effect_distinct_exploitation_targets, source_priors_sha256,"
            " source_edges_sha256, updated_at, schema_version"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                generation_id,
                write_seq,
                int(checkpoint_seq),
                status_value,
                "zero",
                0.95,
                0.15,
                1.0,
                1.0,
                1.0,
                1.0,
                0,
                0,
                0,
                0,
                0.0,
                0,
                0,
                source_priors_sha256,
                source_edges_sha256,
                updated_at,
                1,
            ),
        )
        con.execute("COMMIT")
        committed = True
        try:
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        except sqlite3.Error:
            pass
    except BaseException:
        if not committed:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
        raise
    finally:
        con.close()
    legacy_removed = _remove_legacy_pkg148_ucb1_artifact(bus_path.parent)
    return {
        "bus_path": str(bus_path),
        "generation_id": generation_id,
        "write_seq": write_seq,
        "status": status_value,
        "schema_version": 1,
        "assignment_count": 0,
        "receipt_count": 0,
        "updated_at": updated_at,
        "legacy_artifact_removed": legacy_removed,
        "journal_mode": "wal",
        "atomic": True,
        "generation_bound": True,
        "writer": "scripts.ops.shadow_multi_graph_feedback_daemon (inline mirror)",
        "error_type": error_type,
        "error": error,
    }


def _write_pkg148_bus_fail_closed_generation(
    ipc_dir: Path,
    *,
    status: str,
    error_type: str,
    error: str,
    priors_path: Optional[Path] = None,
    dual_graph_state_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Fail-closed ERROR/SKIPPED generation into the STRICT SQLite WAL bus.

    Prefers the canonical writer from research.quality_atlas.release_learning
    (identical shared contract); when that module is not importable - the
    exact failure this path guards - the inline `_PKG148_BUS_DDL_MIRROR`
    keeps the contract byte-identical. The daemon-local error_type is
    recorded in the returned telemetry (the bus schema carries no error
    column by contract). Bus write failures propagate so the caller surfaces
    ERROR instead of silently keeping a consumable SUCCESS.

    PKG-148 CR4: "not importable" covers import/initialization failures of
    EVERY supported exception class - not only ImportError, but also OSError,
    RuntimeError or any other module initialization failure - each of which
    must reach the independent inline mirror ERROR writer (a planner
    exception takes the same road via the backstop when the canonical writer
    is unavailable).
    """
    bus_path = Path(ipc_dir) / PKG148_BUS_SQLITE_FILENAME
    try:
        from research.quality_atlas.release_learning import (
            write_leontief_ucb1_fail_closed_generation as _canonical_fail_closed_writer,
        )
    except Exception as import_exc:
        # PKG-148 CR4: every supported import/initialization failure class
        # (ImportError, OSError, RuntimeError, ...) reaches the independent
        # inline mirror writer so the fail-closed ERROR generation is still
        # published when the canonical module is broken or uninitialized.
        result = _write_pkg148_bus_fail_closed_generation_mirror(
            bus_path,
            status=status,
            error_type=error_type,
            error=error,
            priors_path=priors_path,
            dual_graph_state_path=dual_graph_state_path,
        )
        result["canonical_writer_unavailable"] = f"{type(import_exc).__name__}: {import_exc}"
        return result
    result = _canonical_fail_closed_writer(
        bus_path,
        error=f"{error_type}: {error}",
        status=status,
        priors_path=priors_path,
        dual_graph_state_path=dual_graph_state_path,
    )
    result["error_type"] = error_type
    result["error"] = error
    return result


def _resolve_pkg148_live_inputs(
    memory_dir: Path,
    ipc_dir: Path,
    *,
    expected_generation: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[Path], Path]:
    """Resolve the current planner inputs without reviving an IPC compatibility copy.

    PKG-155 writes the single JSON compatibility envelope to persistent memory
    when ``mirror_json_compat_to_ipc=False``.  An older IPC envelope is retained
    as evidence, but must not shadow that current memory generation.  When the
    recompute result is available, bind the selection to its exact snapshot and
    checkpoint; no match is a missing live input and therefore follows the
    established fail-closed SKIPPED path.
    """
    memory_priors = memory_dir / "leontief_atlas_priors.json"
    ipc_priors = ipc_dir / "leontief_atlas_priors.json"

    def read_generation(path: Path) -> Optional[Dict[str, Any]]:
        envelope = _read_json_safe(path)
        if not isinstance(envelope, dict):
            return None
        snapshot = str(envelope.get("snapshot_sha256") or "").strip().lower()
        checkpoint = envelope.get("checkpoint_seq")
        if (
            len(snapshot) != 64
            or any(ch not in "0123456789abcdef" for ch in snapshot)
            or not isinstance(checkpoint, int)
            or isinstance(checkpoint, bool)
        ):
            return None
        return envelope

    # A held Jetson window means "no local recompute is allowed", not
    # "the canonical memory priors disappeared".  Use that memory envelope
    # only when it is exactly the held base identity; a missing/divergent
    # envelope remains fail-closed and can never fall back to retained IPC.
    if (
        expected_generation is not None
        and str(expected_generation.get("status")) == "JETSON_GENERATION_WINDOW_HELD"
    ):
        held_window = expected_generation.get("jetson_generation_window") or {}
        if not isinstance(held_window, dict):
            held_window = {}
        held_snapshot = str(
            expected_generation.get("base_snapshot_sha256")
            or held_window.get("base_snapshot_sha256")
            or ""
        ).strip().lower()
        held_checkpoint = expected_generation.get(
            "base_checkpoint_seq", held_window.get("base_checkpoint_seq")
        )
        held_generation_id = str(
            expected_generation.get("base_generation_id")
            or held_window.get("base_generation_id")
            or ""
        ).strip()
        memory_envelope = read_generation(memory_priors)
        if (
            memory_envelope is not None
            and str(memory_envelope.get("snapshot_sha256") or "").strip().lower() == held_snapshot
            and (held_checkpoint is None or memory_envelope.get("checkpoint_seq") == held_checkpoint)
            and (not held_generation_id or memory_envelope.get("generation_id") == held_generation_id)
        ):
            return memory_priors, memory_dir / "dual_graph_state.json"
        return None, memory_dir / "dual_graph_state.json"

    # A present memory envelope is the canonical compatibility input.  Never
    # fall through to a retained IPC envelope when memory is unreadable or
    # fails the expected-generation check: that would revive IPC generation A
    # after memory generation B.  With no recompute result, a newer numerical
    # IPC checkpoint is likewise ambiguous and therefore fails closed.
    if expected_generation is None:
        if memory_priors.exists():
            memory_envelope = read_generation(memory_priors)
            if memory_envelope is None:
                priors_path = None
            else:
                ipc_envelope = read_generation(ipc_priors) if ipc_priors.is_file() else None
                if (
                    ipc_envelope is not None
                    and int(ipc_envelope["checkpoint_seq"])
                    > int(memory_envelope["checkpoint_seq"])
                ):
                    priors_path = None
                else:
                    priors_path = memory_priors
        else:
            # Legacy installations may have only the IPC compatibility copy.
            # It remains usable only when its own generation is well formed.
            priors_path = ipc_priors if read_generation(ipc_priors) is not None else None
        dual_graph_path = memory_dir / "dual_graph_state.json"
        return priors_path, dual_graph_path

    priors_path: Optional[Path] = None
    if str(expected_generation.get("status")) == "PRIORS_UPDATED":
        expected_snapshot = str(
            expected_generation.get("snapshot_sha256") or ""
        ).strip().lower()
        expected_checkpoint = expected_generation.get("checkpoint_seq")
        expected_generation_id = str(expected_generation.get("generation_id") or "").strip()
        if (
            len(expected_snapshot) == 64
            and all(ch in "0123456789abcdef" for ch in expected_snapshot)
            and isinstance(expected_checkpoint, int)
            and not isinstance(expected_checkpoint, bool)
        ):
            if expected_generation.get("ipc_json_compat_written") is False:
                declared = expected_generation.get("json_compat_path")
                declared_path = Path(str(declared)) if declared else memory_priors
                try:
                    declared_is_memory = declared_path.resolve() == memory_priors.resolve()
                except OSError:
                    declared_is_memory = False
                candidates = [memory_priors] if declared_is_memory else []
            elif memory_priors.exists():
                candidates = [memory_priors]
            else:
                candidates = [memory_priors, ipc_priors]
            for candidate in candidates:
                envelope = read_generation(candidate)
                if envelope is None:
                    continue
                candidate_snapshot = str(
                    envelope.get("snapshot_sha256") or ""
                ).strip().lower()
                candidate_generation_id = str(envelope.get("generation_id") or "").strip()
                if (
                    candidate_snapshot == expected_snapshot
                    and envelope.get("checkpoint_seq") == expected_checkpoint
                    and (
                        not expected_generation_id
                        or candidate_generation_id == expected_generation_id
                    )
                ):
                    priors_path = candidate
                    break
    dual_graph_path = memory_dir / "dual_graph_state.json"
    return priors_path, dual_graph_path


def _ensure_pkg148_bus_fail_closed_generation(
    memory_dir: Path,
    ipc_dir: Path,
    *,
    status: str,
    error_type: str,
    error: str,
) -> Optional[Dict[str, Any]]:
    """Ensure the newest bus generation is non-consumable; write one only if needed.

    PKG-148 CR3 task 4 (additional daemon catch): after a planner exception
    the planner itself normally already published the ERROR generation
    (including bus write errors, published in its own fail-closed handler).
    This helper reads the newest generation and writes a supplemental
    error-class generation ONLY when the bus is missing or its newest
    generation is still a consumable SUCCESS - so the normal path never
    duplicates generations while a lost ERROR write is still backstopped.
    The supplemental generation's synthetic non-attributable id blocks every
    older SUCCESS per the CR4-1 reader gate (globally newest write_seq
    first). Returns the writer result, or None when nothing was needed. Bus
    failures are surfaced as {"bus_write_error": ...} instead of raising
    here.
    """
    bus_path = Path(ipc_dir) / PKG148_BUS_SQLITE_FILENAME
    try:
        latest = _read_pkg148_bus_latest_generation(bus_path)
        if latest is not None and latest["status"] != "SUCCESS":
            return None
        priors_path, dual_graph_path = _resolve_pkg148_live_inputs(memory_dir, ipc_dir)
        return _write_pkg148_bus_fail_closed_generation(
            ipc_dir,
            status=status,
            error_type=error_type,
            error=error,
            priors_path=priors_path,
            dual_graph_state_path=dual_graph_path,
        )
    except Exception as ensure_exc:  # noqa: BLE001 - surfaced here, never raised
        return {"bus_write_error": f"{type(ensure_exc).__name__}: {ensure_exc}"}


def _run_pkg148_live_writer_step(
    memory_dir: Path,
    ipc_dir: Path,
    *,
    expected_generation: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """PKG-148 live Leontief-UCB1 next-audit-assignment writer step (fail-closed).

    Resolution mirrors the established consumer chain: the live priors JSON
    is read from ipc_dir first, then the persistent memory dir; the live
    DualGraph state snapshot is read from the memory dir. Inputs are
    strictly read-only; the only write is the generation-bound STRICT SQLite
    WAL bus contract (leontief_ucb1_generation/assignment/receipt) inside
    ipc/shadow_ipc_bus.sqlite3 - no JSON control artifact any more.

    PKG-148 CR3 fail-closed matrix (an old SUCCESS generation is never
    consumable):
    - missing live inputs -> own SKIPPED_LIVE_INPUTS_MISSING generation
      (receipts_verified=0, empty assignments, monotonic write_seq); the step
      result stays SKIPPED (never an error).
    - release_learning import failure -> own ERROR generation via the inline
      DDL mirror (the canonical module is unavailable in exactly this case);
      the step result is ERROR.
    - ANY planner exception (including bus write errors; the planner itself
      already published an ERROR generation inside its own handler) -> the
      daemon additionally catches it fail-closed and backstops a supplemental
      ERROR generation when the bus is missing or still consumable; the step
      result is ERROR with receipts.verified=false.
    """
    bus_path = Path(ipc_dir) / PKG148_BUS_SQLITE_FILENAME
    priors_path, dual_graph_path = _resolve_pkg148_live_inputs(
        memory_dir,
        ipc_dir,
        expected_generation=expected_generation,
    )

    try:
        from research.quality_atlas.release_learning import plan_next_audit_assignments
    except Exception as import_exc:
        # Fail-closed: the planner module is unavailable, so no new verified
        # assignments can be produced; a previously published SUCCESS
        # generation must not survive consumable (inline mirror DDL).
        try:
            written = _write_pkg148_bus_fail_closed_generation(
                ipc_dir,
                status="ERROR",
                error_type=type(import_exc).__name__,
                error=f"release_learning import failed: {import_exc}",
                priors_path=priors_path,
                dual_graph_state_path=dual_graph_path,
            )
        except Exception as bus_exc:  # noqa: BLE001 - surfaced, never raises the step
            written = {"bus_write_error": f"{type(bus_exc).__name__}: {bus_exc}"}
        return {
            "status": "ERROR",
            "error": f"release_learning import failed: {import_exc}",
            "bus_path": str(bus_path),
            "bus": written,
            "receipts": {"count": 0, "reader_ids": [], "verified": False},
        }

    if priors_path is None or not dual_graph_path.is_file():
        # Fail-closed: the skip is still reported as SKIPPED (never an
        # error), but a previously valid SUCCESS generation is superseded by
        # its own SKIPPED_LIVE_INPUTS_MISSING generation so the consumer can
        # never accept stale assignments while the live inputs are missing.
        try:
            written = _write_pkg148_bus_fail_closed_generation(
                ipc_dir,
                status="SKIPPED_LIVE_INPUTS_MISSING",
                error_type="LiveInputsMissing",
                error=(
                    "live inputs incomplete: no leontief_atlas_priors.json under"
                    " ipc/memory and/or no dual_graph_state.json under memory"
                ),
                priors_path=priors_path,
                dual_graph_state_path=dual_graph_path,
            )
        except Exception as bus_exc:  # noqa: BLE001 - surfaced, never raises the step
            written = {"bus_write_error": f"{type(bus_exc).__name__}: {bus_exc}"}
        return {
            "status": "SKIPPED_LIVE_INPUTS_MISSING",
            "priors_path": str(priors_path or (ipc_dir / "leontief_atlas_priors.json")),
            "dual_graph_state_path": str(dual_graph_path),
            "bus_path": str(bus_path),
            "bus": written,
            "receipts": {"count": 0, "reader_ids": [], "verified": False},
        }

    try:
        report = plan_next_audit_assignments(
            repo_root=REPO_ROOT,
            priors_path=priors_path,
            dual_graph_state_path=dual_graph_path,
            bus_path=bus_path,
        )
    except Exception as planner_exc:
        # PKG-148 CR3 task 4: the daemon catches ALL planner exceptions
        # fail-closed. The planner's own handler normally already published
        # the ERROR generation (including bus write errors); the backstop
        # writes a supplemental ERROR generation only when the bus is missing
        # or its newest generation is still a consumable SUCCESS.
        ensured = _ensure_pkg148_bus_fail_closed_generation(
            memory_dir,
            ipc_dir,
            status="ERROR",
            error_type=type(planner_exc).__name__,
            error=str(planner_exc),
        )
        return {
            "status": "ERROR",
            "error": f"{type(planner_exc).__name__}: {planner_exc}",
            "bus_path": str(bus_path),
            "bus": ensured,
            "receipts": {"count": 0, "reader_ids": [], "verified": False},
        }

    queue_summary = report.get("queue") or {}
    contagion_summary = report.get("contagion") or {}
    return {
        "status": report.get("status"),
        "bus_path": str(bus_path),
        "bus": report.get("bus"),
        "generation": (report.get("inputs") or {}).get("generation"),
        "priors_count": (report.get("inputs") or {}).get("priors_count"),
        "queue": {
            key: queue_summary.get(key)
            for key in (
                "entry_count",
                "quarantined_count",
                "total_steps",
                "exploration_ratio",
                "gamma_decay_active",
            )
        },
        "contagion": {
            key: contagion_summary.get(key)
            for key in ("nodes", "edges", "spectral_radius", "primal_rel_l1", "adjoint_rel_l1")
        },
        "receipts": report.get("receipts"),
    }


def _run_feedback_cycle_pre_writer_steps(
    memory_dir: Path,
    ipc_dir: Path,
    catalog_path: Optional[Path],
    results: Dict[str, Any],
) -> None:
    """Steps 0..7 of one feedback cycle (everything BEFORE the PKG-148 live
    writer step), filling `results` in place.

    PKG-148 CR5 task 4: the first UNHANDLED step failure propagates so
    run_feedback_cycle can publish the fail-closed ERROR generation (a fresh
    SUCCESS plan must never follow a failed cycle). Per-step soft failures
    keep their established per-step ERROR/WARN result entries exactly as
    before.
    """
    from edge_memory import sync_unified_multi_graph as sumg

    cat_path = _resolve_catalog_path(catalog_path)
    patterns_101 = sumg.load_canonical_101_patterns(cat_path if cat_path.is_file() else None, memory_dir=memory_dir)
    calibrations_16 = sumg.build_16_calibration_pairs()
    dg_nodes, dg_edges = sumg.build_174_dual_graph_nodes_and_99_edges(patterns_101[:75], calibrations_16)

    # Non-destructive merge of persisted live dual-graph state (lock-safe, F-28)
    try:
        merged_nodes, merged_edges, merge_stats = sumg.load_and_merge_persisted_dual_graph(
            memory_dir, patterns_101[:75], calibrations_16
        )
        if merged_nodes:
            dg_nodes = merged_nodes
        if merged_edges:
            dg_edges = merged_edges
    except Exception as exc:
        merge_stats = {"status": "fallback_canonical", "error": str(exc)}

    live_signals = _collect_live_vm_signals(memory_dir, ipc_dir)
    math_summary = _run_nonlinear_and_4maps(live_signals)

    results["live_signals"] = live_signals
    results["dual_graph_merge"] = {"nodes": len(dg_nodes), "edges": len(dg_edges), "stats": merge_stats}
    results["math_4maps"] = math_summary
    # PKG163 Algebra-A: real digest/checkpoint-bound signatures only. The
    # existing queue reader routes Triple-SMT E1 candidates to the canonical
    # PTB verifier; this producer itself never executes a PTB or promotes E2.
    results["petri_closure"] = _run_petri_closure_queue_step(ipc_dir)
    # PKG-150 Track 2B: this call remains inside the pre-writer catch. Any
    # numerical/guard failure therefore publishes ERROR and skips the writer.
    unified_math_config = _load_unified_math_measured_config(ipc_dir)
    unified_math_config.setdefault("package_digest", str(live_signals.get("package_digest", "")))
    if "rewards" not in unified_math_config and live_signals.get("grounded_rewards") is not None:
        unified_math_config["rewards"] = live_signals.get("grounded_rewards")
    results["unified_math_prob"] = run_unified_math_prob_cycle(unified_math_config)

    # 1. HelixDB SQLite Graph+Vector+HDC
    try:
        results["helixdb"] = sumg.sync_helixdb_store(memory_dir, dg_nodes, dg_edges, patterns_101)
    except Exception as exc:
        results["helixdb"] = {"status": "ERROR", "error": str(exc)}

    # 2. DuckPGQ strictly READ-ONLY (Rule 30: zero DuckDB mutations) + SQLite WAL cycle log
    results["duckpgq_sync"] = _query_duckdb_pgq_readonly(memory_dir)
    results["duckpgq_feedback"] = _record_duckdb_feedback_cycle(memory_dir, live_signals, math_summary)

    # 3. Graphnosis (.gai)
    try:
        results["graphnosis"] = _sync_graphnosis(memory_dir, dg_nodes, dg_edges, calibrations_16, live_signals)
    except Exception as exc:
        results["graphnosis"] = {"status": "ERROR", "error": str(exc)}

    # 4. PUMA MeTTa (move_rules.metta)
    try:
        results["puma_metta"] = _sync_puma_metta(memory_dir)
    except Exception as exc:
        results["puma_metta"] = {"status": "ERROR", "error": str(exc)}

    # 5. Arrow IPC streams (kuzu_l2_w1_w10.arrow preserved if richer)
    try:
        results["arrow_streams"] = sumg.publish_arrow_ipc_streams_and_telemetry(
            memory_dir, dg_nodes, dg_edges, patterns_101, ipc_dir=ipc_dir, force_rebuild=False
        )
    except Exception as exc:
        results["arrow_streams"] = {"status": "WARN", "error": str(exc)}
    results["kuzu_l2_arrow"] = _verify_kuzu_l2_arrow(memory_dir, ipc_dir)

    # 5b. Materialize the canonical 30-class economic hypotheses in the same
    # Ladybug CPG store.  The writer owns a short advisory lock, closes its
    # native handle and reopens read-only; no execution/E2/E3 claim is made.
    try:
        results["ladybug_economic_flows"] = sumg.materialize_ladybug_economic_defect_flows(
            memory_dir
        )
    except Exception as exc:
        results["ladybug_economic_flows"] = {"status": "ERROR", "error": str(exc)}

    # 6. 7-Solver Leontief recompute -> valid Arrow IPC v2 (Rule 30: strictly DuckPGQ Read-Only).
    # PKG-157 A1b: once a canonical Jetson handoff exists, an unblended VM base
    # remains byte-stable until the exact same export generation is blended.
    # A successful blend stamps its generation and releases the next recompute.
    canonical_handoff = ipc_dir / DEFAULT_JETSON_CANONICAL_EXPORT
    canonical_kwargs = (
        {"canonical_export_path": canonical_handoff}
        if canonical_handoff.is_file()
        else {}
    )
    try:
        results["leontief_recompute"] = _run_leontief_recompute_with_jetson_window(
            memory_dir,
            ipc_dir,
            lambda: sumg.recompute_leontief_priors_from_graph(
                memory_dir,
                dg_nodes,
                dg_edges,
                ipc_dir=ipc_dir,
                duckpgq_readonly=True,
                mirror_json_compat_to_ipc=False,
            ),
            **canonical_kwargs,
        )
        results["jetson_generation_window"] = results["leontief_recompute"].get(
            "jetson_generation_window"
        )
    except Exception as exc:
        results["leontief_recompute"] = {"status": "WARN", "error": str(exc)}
    try:
        results["leontief_math_feedback_arrow"] = _attach_leontief_math_feedback_arrow(
            memory_dir,
            ipc_dir,
            math_summary,
            results["leontief_recompute"],
        )
    except Exception as exc:
        results["leontief_math_feedback_arrow"] = {"status": "ERROR", "error": str(exc)}

    # 7. Blend fresh Jetson CUDA 13.2 priors & verify valid Arrow IPC v2 before atomic replace
    try:
        results["leontief_arrow_blend"] = _blend_jetson_priors_arrow_with_writer_lock(
            memory_dir, ipc_dir, **canonical_kwargs
        )
    except Exception as exc:
        results["leontief_arrow_blend"] = {"status": "ERROR", "error": str(exc)}


def _wal_inotify_wakeup(bus_path: Path, poll_secs: float, remaining: float) -> None:
    """PKG-162-P1-7 (Coordinator-Triage 29.12.): best-effort inotify wake-up hint.

    When a watchdog inotify backend is importable, this sleeps until a filesystem
    event touches the SQLite bus directory (WAL sidecar writes included) or until
    ``min(poll_secs * 8, remaining)`` elapses - whichever comes first. The wake-up
    is a HINT only: only a committed, newly inserted ``ipc_validation_queue`` rowid
    ever produces an event (the authoritative row check in the caller is unchanged;
    a wake-up without new rows must not create an event or double-count anything).
    Without the backend (e.g. Windows or missing ``watchdog``) this degrades to the
    exact previous interval sleep so latency and semantics stay unchanged."""
    wait_secs = min(poll_secs * 8.0, max(0.0, remaining))
    try:
        from watchdog.observers import Observer
        from watchdog.events import FileSystemEventHandler
    except Exception:
        time.sleep(min(poll_secs, max(0.0, remaining)))
        return
    import threading

    class _BusDirTouched(FileSystemEventHandler):
        def __init__(self) -> None:
            self.touched = threading.Event()

        def on_any_event(self, event) -> None:
            self.touched.set()

    handler = _BusDirTouched()
    observer = None
    try:
        observer = Observer(timeout=poll_secs)
        observer.schedule(handler, str(bus_path.parent), recursive=False)
        observer.start()
        handler.touched.wait(wait_secs)
    except Exception:
        pass
    finally:
        if observer is not None:
            try:
                observer.stop()
                observer.join(timeout=max(1.0, poll_secs * 4))
            except Exception:
                pass



# ---------------------------------------------------------------------------
# PKG161-ASTRA-ADR: durable validation-queue cursor + inbox ACK.
# The wait cursor was RAM-only (a restart re-based on MAX(rowid) and could
# misreport the backlog as fresh / lose the wake window).  The cursor and the
# consumed-job ACKs now live in a small STRICT WAL state DB on the durable
# SSD location (same mapping rule as the pkg161 outbox: /dev/shm IPC dirs
# map to /srv/shadow/prod; configurable via SHADOW_DURABLE_OUTBOX_ROOT).
# Semantics: at-least-once (a crash between report and ACK re-reports the
# ids after restart); inotify stays a wakeup HINT only -- the read-only WAL
# poll with the persisted cursor is authoritative.  No network
# exactly-once is claimed anywhere.
# ---------------------------------------------------------------------------
# PKG163-DAEMON-STATE-FIX: sqlite3.Connection.execute accepts exactly ONE
# statement.  The previous single two-statement DAEMON_DURABLE_STATE_DDL
# string raised ProgrammingError on every initialization attempt, so
# _daemon_cursor_save silently persisted nothing while
# _daemon_inbox_ack_mark escaped to the outer error handler: neither the
# cursor nor any ACK was ever durable.  Each statement now runs separately
# (see _daemon_durable_state_init) and that initialization also enables
# the promised WAL journal mode on the writer connections.  The cursor row
# is additionally bound to a bus epoch (_bus_epoch) and the PTB retry
# state (including the blocked-for-reconciliation flag) is durable.
DAEMON_DURABLE_STATE_DDL_STATEMENTS: Tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS daemon_validation_queue_cursor (
        scope TEXT PRIMARY KEY,
        cursor_rowid INTEGER NOT NULL,
        bus_epoch TEXT NOT NULL DEFAULT '',
        updated_at_ms INTEGER NOT NULL
    ) STRICT;
    """,
    """
    CREATE TABLE IF NOT EXISTS daemon_inbox_ack (
        job_id TEXT PRIMARY KEY,
        acked_at_ms INTEGER NOT NULL
    ) STRICT;
    """,
    """
    CREATE TABLE IF NOT EXISTS daemon_ptb_retry_state (
        job_id TEXT PRIMARY KEY,
        primary_tool TEXT NOT NULL DEFAULT '',
        attempt_count INTEGER NOT NULL DEFAULT 0,
        next_retry_wall_ms INTEGER,
        retry_blocked INTEGER NOT NULL DEFAULT 0,
        last_status TEXT NOT NULL DEFAULT '',
        last_report_path TEXT NOT NULL DEFAULT '',
        updated_at_ms INTEGER NOT NULL
    ) STRICT;
    """,
)

DAEMON_CURSOR_SCOPE = "ipc_validation_queue"


def _bus_epoch(bus_path: Path) -> str:
    """Best-effort stable identity of the bus DATABASE FILE (not content).

    PKG163-DAEMON-STATE-FIX: the durable cursor must be bound to the
    lifetime of the bus database.  A lost and rebuilt /dev/shm bus restarts
    the rowid sequence at 1, so a stale persisted cursor would suppress
    exactly the freshly rebuilt rows.  (st_dev, st_ino) identifies the
    same file object across arbitrary writes and changes when the file is
    deleted/recreated or atomically replaced.  On filesystems without a
    usable inode id this degrades to a near-constant value; the wait loop
    then still guards with the persisted-cursor > MAX(rowid) sanity check.
    Unstatable paths return '' (alignment is then left unchanged)."""
    try:
        st = os.stat(bus_path)
    except OSError:
        return ""
    return f"ino:{st.st_dev}:{st.st_ino}"


def _daemon_durable_state_init(con: sqlite3.Connection) -> None:
    """Create/upgrade the durable state schema and enable WAL.

    One DDL statement per execute (idempotent); pre-PKG163 state DBs are
    migrated in place by adding the bus_epoch column."""
    con.execute("PRAGMA busy_timeout=5000")
    con.execute("PRAGMA journal_mode=WAL")
    for statement in DAEMON_DURABLE_STATE_DDL_STATEMENTS:
        con.execute(statement)
    try:
        con.execute(
            "ALTER TABLE daemon_validation_queue_cursor ADD COLUMN"
            " bus_epoch TEXT NOT NULL DEFAULT ''"
        )
    except sqlite3.OperationalError:
        pass  # column already present (fresh schema or already migrated)


def _daemon_durable_state_path(ipc_dir: Path) -> Path:
    root = str(os.environ.get("SHADOW_DURABLE_OUTBOX_ROOT", "")).strip()
    if root:
        return Path(root).expanduser() / "daemon_validation_queue_state.sqlite3"
    ipc = Path(ipc_dir)
    if "/dev/shm" in str(ipc).replace(chr(92), "/"):
        return Path("/srv/shadow/prod/ipc/durable_outbox/daemon_validation_queue_state.sqlite3")
    return ipc / "durable_outbox" / "daemon_validation_queue_state.sqlite3"


def _daemon_cursor_load(bus_path: Path) -> Optional[Dict[str, Any]]:
    """Load the durable cursor row TOGETHER with the bus epoch it was
    written for (None when no durable state exists)."""
    state_db = _daemon_durable_state_path(Path(bus_path).parent)
    if not state_db.is_file():
        return None
    try:
        con = sqlite3.connect(str(state_db), timeout=5.0)
        try:
            con.execute("PRAGMA busy_timeout=5000")
            con.execute("PRAGMA query_only=ON")
            try:
                row = con.execute(
                    "SELECT cursor_rowid, bus_epoch FROM daemon_validation_queue_cursor"
                    " WHERE scope = ?",
                    (DAEMON_CURSOR_SCOPE,),
                ).fetchone()
            except sqlite3.OperationalError:
                # pre-PKG163 state DB without the bus_epoch column: read
                # the legacy row; the empty epoch then forces a realign
                # reset instead of suppressing a rebuilt bus.
                row = con.execute(
                    "SELECT cursor_rowid FROM daemon_validation_queue_cursor"
                    " WHERE scope = ?",
                    (DAEMON_CURSOR_SCOPE,),
                ).fetchone()
                if row is not None:
                    row = (row[0], "")
            if row is None:
                return None
            return {"cursor_rowid": int(row[0]), "bus_epoch": str(row[1] or "")}
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return None


def _daemon_cursor_save(
    bus_path: Path, cursor_rowid: int, *, bus_epoch: Optional[str] = None
) -> None:
    state_db = _daemon_durable_state_path(Path(bus_path).parent)
    try:
        state_db.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(state_db), timeout=5.0)
        try:
            _daemon_durable_state_init(con)
            epoch = _bus_epoch(bus_path) if bus_epoch is None else str(bus_epoch)
            con.execute(
                "INSERT INTO daemon_validation_queue_cursor"
                " (scope, cursor_rowid, bus_epoch, updated_at_ms)"
                " VALUES (?,?,?,?) ON CONFLICT(scope) DO UPDATE SET"
                " cursor_rowid=excluded.cursor_rowid, bus_epoch=excluded.bus_epoch,"
                " updated_at_ms=excluded.updated_at_ms",
                (DAEMON_CURSOR_SCOPE, int(cursor_rowid), epoch, int(time.time() * 1000)),
            )
            con.commit()
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        # the durable cursor is a RECONCILIATION aid, never a hard gate: on
        # state-DB errors the RAM cursor keeps working (honest degradation)
        pass


def _daemon_inbox_ack_filter(bus_path: Path, job_ids: List[str]) -> List[str]:
    """Drop already-acked job ids from a reported batch (bounded IN list)."""
    if not job_ids:
        return job_ids
    state_db = _daemon_durable_state_path(Path(bus_path).parent)
    if not state_db.is_file():
        return job_ids
    try:
        con = sqlite3.connect(str(state_db), timeout=5.0)
        try:
            con.execute("PRAGMA busy_timeout=5000")
            con.execute("PRAGMA query_only=ON")
            placeholders = ",".join("?" for _ in job_ids)
            acked = {
                str(r[0]) for r in con.execute(
                    f"SELECT job_id FROM daemon_inbox_ack WHERE job_id IN ({placeholders})",
                    job_ids,
                )
            }
            return [j for j in job_ids if j not in acked]
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return job_ids


def _daemon_inbox_ack_mark(
    bus_path: Path,
    job_ids: List[str],
    *,
    advance_cursor_rowid: Optional[int] = None,
    bus_epoch: Optional[str] = None,
) -> Dict[str, Any]:
    """Durably ACK consumed validation-queue job ids (never a drop: the ack
    only prevents duplicate re-reporting; rows stay untouched).

    PKG163-DAEMON-STATE-FIX: callers pass only ACTUALLY CONFIRMED ids
    (see _daemon_select_confirmed_ack_ids).  When the whole reported batch
    is confirmed, advance_cursor_rowid moves the durable cursor forward in
    the SAME commit as the ACK -- a crash between processing and this
    commit re-reports the batch after restart (at-least-once)."""
    job_ids = [str(j) for j in job_ids if str(j)]
    if not job_ids and advance_cursor_rowid is None:
        return {"status": "NOTHING_TO_ACK", "acked": 0}
    state_db = _daemon_durable_state_path(Path(bus_path).parent)
    state_db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(state_db), timeout=5.0)
    try:
        _daemon_durable_state_init(con)
        now_ms = int(time.time() * 1000)
        if job_ids:
            con.executemany(
                "INSERT OR IGNORE INTO daemon_inbox_ack (job_id, acked_at_ms) VALUES (?,?)",
                [(j, now_ms) for j in job_ids],
            )
        advanced_to = 0
        if advance_cursor_rowid is not None:
            epoch = _bus_epoch(bus_path) if bus_epoch is None else str(bus_epoch)
            con.execute(
                "INSERT INTO daemon_validation_queue_cursor"
                " (scope, cursor_rowid, bus_epoch, updated_at_ms)"
                " VALUES (?,?,?,?) ON CONFLICT(scope) DO UPDATE SET"
                " cursor_rowid=excluded.cursor_rowid, bus_epoch=excluded.bus_epoch,"
                " updated_at_ms=excluded.updated_at_ms",
                (DAEMON_CURSOR_SCOPE, int(advance_cursor_rowid), epoch, now_ms),
            )
            advanced_to = int(advance_cursor_rowid)
        con.commit()
        return {
            "status": "ACKED",
            "acked": len(job_ids),
            "cursor_advanced_to": advanced_to,
        }
    finally:
        con.close()


def _daemon_select_confirmed_ack_ids(
    reported_job_ids: List[str],
    batch_ptb_job_ids: List[str],
    *,
    cycle_status: str,
    ptb_confirmed_job_ids: List[str],
) -> List[str]:
    """Return the job ids that may be durably ACKed for one reported batch.

    PKG163-DAEMON-STATE-FIX: the feedback-cycle confirmation and the PTB
    confirmation are deliberately SEPARATE:

    * a non-PTB queue id is confirmed only by a COMPLETED feedback cycle
      (cycle_status == "OK") -- a fail-closed ERROR cycle never acks;
    * a PTB id is confirmed only by the canonical verifier receipt
      (ptb_confirmed_job_ids) -- TOOL_UNAVAILABLE, INVALID_REPORT, TIMEOUT
      or partially-missing ids stay un-acked and keep retrying.

    Verifier-confirmed ids are acked even when they are retry candidates
    from an earlier batch (their confirmation is independent of the
    current cycle status)."""
    batch_ptb = set(_ordered_ptb_job_ids(batch_ptb_job_ids))
    confirmed_ptb = _ordered_ptb_job_ids(ptb_confirmed_job_ids)
    cycle_completed = str(cycle_status) == "OK"
    acked: List[str] = []
    seen = set()
    for raw in reported_job_ids:
        job_id = str(raw)
        if not job_id or job_id in batch_ptb or job_id in seen:
            continue
        if cycle_completed:
            acked.append(job_id)
            seen.add(job_id)
    for job_id in confirmed_ptb:
        if job_id and job_id not in seen:
            acked.append(job_id)
            seen.add(job_id)
    return acked


def _daemon_ptb_retry_load(bus_path: Path) -> Dict[str, Dict[str, Any]]:
    """Load the durable PTB retry map (empty when no state exists; honest
    degradation on state-DB errors -- the stalled durable cursor then
    still re-reports the un-acked ids after a restart)."""
    state_db = _daemon_durable_state_path(Path(bus_path).parent)
    if not state_db.is_file():
        return {}
    try:
        con = sqlite3.connect(str(state_db), timeout=5.0)
        try:
            con.execute("PRAGMA busy_timeout=5000")
            con.execute("PRAGMA query_only=ON")
            now_wall_ms = time.time() * 1000.0
            now_monotonic = time.monotonic()
            candidates: Dict[str, Dict[str, Any]] = {}
            for row in con.execute(
                "SELECT job_id, primary_tool, attempt_count, next_retry_wall_ms,"
                " retry_blocked, last_status, last_report_path"
                " FROM daemon_ptb_retry_state"
            ):
                job_id = str(row[0])
                state: Dict[str, Any] = {
                    "job_id": job_id,
                    "primary_tool": str(row[1] or ""),
                    "attempt_count": int(row[2] or 0),
                    "retry_blocked": bool(row[4]),
                    "last_status": str(row[5] or ""),
                    "last_report_path": str(row[6] or ""),
                }
                if row[3] is None:
                    state["next_retry_monotonic"] = None
                else:
                    state["next_retry_monotonic"] = now_monotonic + max(
                        0.0, (float(row[3]) - now_wall_ms) / 1000.0
                    )
                candidates[job_id] = state
            return candidates
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return {}


def _daemon_ptb_retry_save(
    bus_path: Path, retry_candidates: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    """Atomically replace the durable PTB retry map (DELETE + INSERT in one
    commit; confirmed ids removed from the map are removed from the state
    DB too).

    Errors PROPAGATE: silently losing the blocked-for-reconciliation flag
    would let a restart blindly re-run potentially committed verifier
    effects."""
    state_db = _daemon_durable_state_path(Path(bus_path).parent)
    state_db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(state_db), timeout=5.0)
    try:
        _daemon_durable_state_init(con)
        now_wall_ms = time.time() * 1000.0
        now_monotonic = time.monotonic()
        now_ms = int(now_wall_ms)
        rows = []
        for raw_id, state in retry_candidates.items():
            job_id = str(raw_id)
            if not job_id or not isinstance(state, dict):
                continue
            next_monotonic = state.get("next_retry_monotonic")
            if next_monotonic is None:
                next_retry_wall_ms = None
            else:
                next_retry_wall_ms = int(
                    now_wall_ms
                    + max(0.0, float(next_monotonic) - now_monotonic) * 1000.0
                )
            rows.append((
                job_id,
                str(state.get("primary_tool") or ""),
                int(state.get("attempt_count", 0) or 0),
                next_retry_wall_ms,
                1 if bool(state.get("retry_blocked")) else 0,
                str(state.get("last_status") or ""),
                str(state.get("last_report_path") or ""),
                now_ms,
            ))
        con.execute("DELETE FROM daemon_ptb_retry_state")
        con.executemany(
            "INSERT INTO daemon_ptb_retry_state"
            " (job_id, primary_tool, attempt_count, next_retry_wall_ms,"
            " retry_blocked, last_status, last_report_path, updated_at_ms)"
            " VALUES (?,?,?,?,?,?,?,?)",
            rows,
        )
        con.commit()
        return {"status": "SAVED", "pending_ptb_count": len(rows)}
    finally:
        con.close()


def _validation_queue_job_id_at_rowid(
    con: sqlite3.Connection, id_column: str, rowid: int
) -> Optional[str]:
    """Return the exact job id stored at ``rowid``, or None when absent.

    PKG163-DAEMON-REALIGNMENT-FIX: verifies that a cursor still points at the
    row it was advanced for.  This is a pure read of the existing queue row
    (no mutation, no lease) and detects a rebuilt bus even when the OS reuses
    the same inode (which keeps ``_bus_epoch`` identical on ext4/tmpfs).
    ``id_column`` is a name from a fixed whitelist, never caller input."""
    row = con.execute(
        f"SELECT {id_column} FROM ipc_validation_queue WHERE rowid = ?",
        (int(rowid),),
    ).fetchone()
    return None if row is None else str(row[0])


def _wait_for_validation_queue_change(
    bus_path: Path,
    cursor_state: Dict[str, Any],
    *,
    timeout_secs: float,
    poll_interval_secs: float = 0.25,
    max_new_ids: int = 256,
) -> Dict[str, Any]:
    """Wait for newly inserted queue rowids using a read-only WAL poll.

    The first observation of an existing table establishes a high-watermark,
    so startup backlog is not misreported as a fresh generation.  Later polls
    use ``PRAGMA data_version`` and return the exact newly inserted job ids.
    No queue row, status, claim, backlog or lease is ever written.
    """
    started = time.monotonic()
    timeout = max(0.0, float(timeout_secs))
    deadline = started + timeout
    poll_secs = min(2.0, max(0.05, float(poll_interval_secs)))
    id_limit = min(1024, max(1, int(max_new_ids)))
    cursor_state.setdefault("cursor_rowid", 0)
    cursor_state.setdefault("cursor_job_id", "")
    cursor_state.setdefault("trigger_generation", 0)
    cursor_state.setdefault("initialized", False)
    con: Optional[sqlite3.Connection] = None
    data_version: Optional[int] = None
    needs_query = True
    journal_mode = "missing"
    reason = "interval"
    new_job_ids: List[str] = []
    new_entries: List[Dict[str, Any]] = []
    ptb_candidate_job_ids: List[str] = []
    ptb_trigger_tools: List[str] = []
    truncated = False
    last_error: Optional[str] = None

    def close_connection() -> None:
        nonlocal con
        if con is not None:
            try:
                con.close()
            except sqlite3.Error:
                pass
            con = None

    try:
        while True:
            remaining = deadline - time.monotonic()
            if con is None:
                if not bus_path.is_file():
                    # A table created after this empty baseline is genuinely
                    # new to this daemon and may therefore wake the loop.
                    cursor_state["initialized"] = True
                    cursor_state["cursor_rowid"] = 0
                    if remaining <= 0.0:
                        break
                    time.sleep(min(poll_secs, remaining))
                    continue
                try:
                    uri = bus_path.resolve().as_uri() + "?mode=ro"
                    con = sqlite3.connect(uri, uri=True, timeout=0.20)
                    con.execute("PRAGMA query_only=ON")
                    con.execute("PRAGMA busy_timeout=200")
                    needs_query = True
                    data_version = None
                except (sqlite3.Error, OSError) as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                    close_connection()
                    if remaining <= 0.0:
                        break
                    time.sleep(min(poll_secs, remaining))
                    continue

            try:
                columns = {
                    str(row[1])
                    for row in con.execute("PRAGMA table_info(ipc_validation_queue)").fetchall()
                }
                if not columns:
                    cursor_state["initialized"] = True
                    cursor_state["cursor_rowid"] = 0
                    close_connection()
                    if remaining <= 0.0:
                        break
                    time.sleep(min(poll_secs, remaining))
                    continue
                id_column = next((name for name in ("job_id", "queue_id", "id") if name in columns), None)
                if id_column is None:
                    raise ValueError("ipc_validation_queue has no supported exact id column")
                tool_column = next(
                    (name for name in ("primary_tool", "tool", "analyzer") if name in columns),
                    None,
                )
                journal_mode = str(con.execute("PRAGMA journal_mode").fetchone()[0]).lower()
                current_epoch = _bus_epoch(bus_path)
                if (
                    current_epoch
                    and bool(cursor_state.get("initialized"))
                    and str(cursor_state.get("bus_epoch", "")) != current_epoch
                ):
                    # PKG163-DAEMON-STATE-FIX: the bus file was replaced
                    # (rebuilt bus, new rowid sequence).  Re-align the
                    # cursor to 0 instead of letting a stale cursor
                    # suppress the rebuilt rows; already-acked job ids keep
                    # preventing duplicate re-processing.
                    cursor_state["bus_epoch"] = current_epoch
                    cursor_state["cursor_rowid"] = 0
                    cursor_state["cursor_job_id"] = ""
                    _daemon_cursor_save(bus_path, 0, bus_epoch=current_epoch)
                    data_version = None
                    needs_query = True
                if (
                    bool(cursor_state.get("initialized"))
                    and int(cursor_state.get("cursor_rowid", 0) or 0) > 0
                ):
                    # PKG163-DAEMON-REALIGNMENT-FIX: (st_dev, st_ino) is NOT
                    # a reliable bus identity -- ext4/tmpfs reuse the inode
                    # number after unlink+recreate, so a rebuilt bus keeps an
                    # IDENTICAL epoch and the epoch check above stays silent.
                    # Verify the CONTENT instead: the row at the RAM cursor
                    # must still carry the anchor job id we last consumed.  A
                    # missing or different job id means the bus was replaced;
                    # realign to 0 (already-acked ids are still dropped by
                    # the durable ACK filter, so no duplicate re-processing).
                    anchor_job_id = str(cursor_state.get("cursor_job_id", ""))
                    current_job_id = _validation_queue_job_id_at_rowid(
                        con, id_column, int(cursor_state.get("cursor_rowid", 0) or 0)
                    )
                    if current_job_id is None or (
                        anchor_job_id and current_job_id != anchor_job_id
                    ):
                        cursor_state["bus_epoch"] = current_epoch
                        cursor_state["cursor_rowid"] = 0
                        cursor_state["cursor_job_id"] = ""
                        _daemon_cursor_save(bus_path, 0, bus_epoch=current_epoch)
                        data_version = None
                        needs_query = True
                if not bool(cursor_state.get("initialized")):
                    # PKG161-ASTRA-ADR: resume from the DURABLE cursor first
                    # (a restart keeps the exact wake window; rows inserted
                    # while the daemon was down are still reported).  Only a
                    # daemon without any persisted state bases on MAX(rowid)
                    # -- and persists that baseline immediately.
                    cursor_state["bus_epoch"] = current_epoch
                    max_rowid = int(con.execute(
                        "SELECT COALESCE(MAX(rowid), 0) FROM ipc_validation_queue"
                    ).fetchone()[0])
                    persisted = _daemon_cursor_load(bus_path)
                    if persisted is not None:
                        persisted_rowid = int(persisted.get("cursor_rowid", 0) or 0)
                        persisted_epoch = str(persisted.get("bus_epoch", ""))
                        restart_realign = False
                        if current_epoch and persisted_epoch != current_epoch:
                            # PKG163-DAEMON-STATE-FIX: epoch mismatch -- the
                            # persisted cursor belongs to a PREVIOUS bus
                            # database (a lost/rebuilt /dev/shm bus restarts
                            # the rowid sequence at 1; legacy pre-PKG163
                            # rows carry no epoch at all).  NEVER let a
                            # stale cursor suppress the rebuilt bus:
                            # realign to rowid 0 -- the durable ACK filter
                            # still drops already-confirmed job ids.
                            restart_realign = True
                        elif persisted_rowid > max_rowid:
                            # same epoch but the table no longer reaches the
                            # persisted cursor (e.g. inode-id reuse after a
                            # rebuild): realign to 0 as well.
                            restart_realign = True
                        elif persisted_rowid > 0:
                            # PKG163-DAEMON-REALIGNMENT-FIX: the epoch is NOT
                            # a reliable bus identity (ext4/tmpfs inode reuse
                            # keeps it identical after unlink+recreate).  The
                            # durable cursor ONLY ever points at an
                            # already-ACKed row, so trust it only when the row
                            # at that rowid still exists AND is acked;
                            # otherwise the bus was rebuilt and the stale
                            # cursor would suppress the fresh rows below it.
                            anchor_job_id = _validation_queue_job_id_at_rowid(
                                con, id_column, persisted_rowid
                            )
                            if not anchor_job_id or _daemon_inbox_ack_filter(
                                bus_path, [anchor_job_id]
                            ):
                                restart_realign = True
                        if restart_realign:
                            cursor_state["cursor_rowid"] = 0
                            cursor_state["cursor_job_id"] = ""
                            _daemon_cursor_save(bus_path, 0, bus_epoch=current_epoch)
                        else:
                            cursor_state["cursor_rowid"] = persisted_rowid
                            cursor_state["cursor_job_id"] = (
                                _validation_queue_job_id_at_rowid(
                                    con, id_column, persisted_rowid
                                ) or ""
                                if persisted_rowid > 0
                                else ""
                            )
                        cursor_state["initialized"] = True
                    else:
                        cursor_state["cursor_rowid"] = max_rowid
                        cursor_state["cursor_job_id"] = (
                            _validation_queue_job_id_at_rowid(con, id_column, max_rowid) or ""
                            if max_rowid > 0
                            else ""
                        )
                        cursor_state["initialized"] = True
                        _daemon_cursor_save(bus_path, max_rowid, bus_epoch=current_epoch)
                    data_version = int(con.execute("PRAGMA data_version").fetchone()[0])
                    # Re-read rowid > high-watermark immediately: an insert
                    # may commit between MAX(rowid) and data_version.
                    needs_query = True
                    if timeout == 0.0:
                        reason = "baseline"
                        break

                current_version = int(con.execute("PRAGMA data_version").fetchone()[0])
                if needs_query or data_version is None or current_version != data_version:
                    tool_select = f", {tool_column}" if tool_column is not None else ""
                    rows = con.execute(
                        f"SELECT rowid, {id_column}{tool_select} FROM ipc_validation_queue "
                        "WHERE rowid > ? ORDER BY rowid LIMIT ?",
                        (int(cursor_state.get("cursor_rowid", 0)), id_limit + 1),
                    ).fetchall()
                    data_version = current_version
                    needs_query = False
                    if rows:
                        batch = rows[:id_limit]
                        truncated = len(rows) > id_limit
                        new_job_ids = [str(row[1]) for row in batch]
                        # PKG161-ASTRA-ADR: reconciliation -- already-acked
                        # (consumed) job ids are filtered out of the report
                        # so a restart never re-triggers a completed cycle
                        new_job_ids = _daemon_inbox_ack_filter(bus_path, new_job_ids)
                        if not new_job_ids:
                            # everything in this batch is already consumed:
                            # advance the cursor and keep polling (no wake)
                            cursor_state["cursor_rowid"] = int(batch[-1][0])
                            cursor_state["cursor_job_id"] = str(batch[-1][1])
                            _daemon_cursor_save(
                                bus_path,
                                int(batch[-1][0]),
                                bus_epoch=str(cursor_state.get("bus_epoch", "")),
                            )
                            # PKG163-DAEMON-STATE-FIX: a fully-acked page
                            # must schedule the NEXT query immediately
                            # (needs_query=True, no wakeup sleep first) --
                            # previously needs_query stayed False, so new
                            # jobs behind an acked page stayed unreported
                            # until the next bus commit changed data_version.
                            needs_query = True
                            remaining = deadline - time.monotonic()
                            if remaining <= 0.0:
                                reason = "all_acked"
                                break
                            continue
                        new_entries = []
                        ptb_candidate_job_ids = []
                        canonical_tools = set()
                        reported = set(new_job_ids)
                        for row in batch:
                            if str(row[1]) not in reported:
                                continue  # already-acked job: not re-reported
                            raw_tool = str(row[2] or "") if tool_column is not None else ""
                            canonical_tool = _canonical_ptb_trigger_tool(raw_tool)
                            job_id = str(row[1])
                            new_entries.append({
                                "job_id": job_id,
                                "primary_tool": raw_tool,
                                "ptb_trigger": canonical_tool is not None,
                            })
                            if canonical_tool is not None:
                                ptb_candidate_job_ids.append(job_id)
                                canonical_tools.add(canonical_tool)
                        ptb_trigger_tools = sorted(canonical_tools)
                        # PKG163-DAEMON-STATE-FIX (at-least-once): advance
                        # only the RAM cursor here.  The durable cursor must
                        # NOT be persisted before the batch is processed and
                        # confirmed -- a crash between this report and the
                        # confirmed ACK has to re-report these rows after a
                        # restart, and the SQL query only reads rows ABOVE
                        # the persisted cursor.  The durable cursor advances
                        # together with the confirmed ACK in the main loop.
                        cursor_state["cursor_rowid"] = int(batch[-1][0])
                        cursor_state["cursor_job_id"] = str(batch[-1][1])
                        cursor_state["trigger_generation"] = int(
                            cursor_state.get("trigger_generation", 0)
                        ) + 1
                        reason = "new_validation_queue_entries"
                        break
            except (sqlite3.Error, OSError, ValueError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                close_connection()
                needs_query = True

            remaining = deadline - time.monotonic()
            if remaining <= 0.0:
                break
            _wal_inotify_wakeup(bus_path, poll_secs, remaining)
    finally:
        close_connection()

    cursor_state["journal_mode"] = journal_mode
    result: Dict[str, Any] = {
        "reason": reason,
        "bus_path": str(bus_path),
        "new_job_ids": new_job_ids,
        "new_entries": new_entries,
        "enqueue_count": len(new_job_ids),
        "ptb_candidate_job_ids": ptb_candidate_job_ids,
        "ptb_enqueue_count": len(ptb_candidate_job_ids),
        "ptb_trigger_tools": ptb_trigger_tools,
        "trigger_generation": int(cursor_state.get("trigger_generation", 0)),
        "cursor_rowid": int(cursor_state.get("cursor_rowid", 0)),
        "bus_epoch": str(cursor_state.get("bus_epoch", "")),
        "truncated": bool(truncated),
        "journal_mode": journal_mode,
        "read_only": True,
        "queue_mutations": 0,
        "poll_interval_secs": poll_secs,
        "elapsed_secs": round(time.monotonic() - started, 6),
    }
    if last_error:
        result["last_poll_error"] = last_error
    return result


def _ordered_ptb_job_ids(values: object) -> List[str]:
    """Return non-empty unique job ids in their triggering order."""
    if values is None or isinstance(values, (str, bytes)):
        return []
    try:
        iterator = iter(values)  # type: ignore[arg-type]
    except TypeError:
        return []
    ordered: List[str] = []
    seen = set()
    for raw in iterator:
        if raw is None:
            continue
        job_id = str(raw).strip()
        if job_id and job_id not in seen:
            ordered.append(job_id)
            seen.add(job_id)
    return ordered


def _prepare_ptb_verifier_trigger(
    observation: Dict[str, Any],
    retry_candidates: Dict[str, Dict[str, Any]],
    *,
    now_monotonic: Optional[float] = None,
) -> Dict[str, Any]:
    """Merge fresh candidates and due retries without touching the WAL cursor.

    ``retry_candidates`` is deliberately independent of the observation
    cursor state.  A candidate stays in this map across arbitrary newer WAL
    observations until a valid verifier report confirms its job id.
    """
    now = time.monotonic() if now_monotonic is None else float(now_monotonic)
    entries = {
        str(entry.get("job_id") or "").strip(): entry
        for entry in (observation.get("new_entries") or [])
        if isinstance(entry, dict)
    }
    for job_id in _ordered_ptb_job_ids(observation.get("ptb_candidate_job_ids")):
        entry = entries.get(job_id) or {}
        if job_id not in retry_candidates:
            retry_candidates[job_id] = {
                "job_id": job_id,
                "primary_tool": str(entry.get("primary_tool") or ""),
                "attempt_count": 0,
                "next_retry_monotonic": now,
                "retry_blocked": False,
            }
        elif entry.get("primary_tool"):
            retry_candidates[job_id]["primary_tool"] = str(entry["primary_tool"])

    due_job_ids = [
        job_id
        for job_id, state in retry_candidates.items()
        if not bool(state.get("retry_blocked"))
        and float(state.get("next_retry_monotonic", now)) <= now
    ]
    trigger = dict(observation)
    trigger["ptb_candidate_job_ids"] = due_job_ids
    trigger["ptb_enqueue_count"] = len(due_job_ids)
    trigger["ptb_trigger_tools"] = sorted({
        canonical
        for job_id in due_job_ids
        for canonical in [_canonical_ptb_trigger_tool(
            (retry_candidates.get(job_id) or {}).get("primary_tool")
        )]
        if canonical is not None
    })
    trigger["retry_job_ids"] = [
        job_id for job_id in due_job_ids
        if int((retry_candidates.get(job_id) or {}).get("attempt_count", 0) or 0) > 0
    ]
    trigger["retry_attempts"] = {
        job_id: int((retry_candidates.get(job_id) or {}).get("attempt_count", 0) or 0) + 1
        for job_id in due_job_ids
    }
    trigger["pending_ptb_job_ids"] = list(retry_candidates)
    trigger["pending_ptb_count"] = len(retry_candidates)
    return trigger


def _record_ptb_verifier_outcome(
    retry_candidates: Dict[str, Dict[str, Any]],
    trigger: Dict[str, Any],
    result: Dict[str, Any],
    *,
    now_monotonic: Optional[float] = None,
    base_backoff_secs: float = PTB_RETRY_BASE_SECS,
    max_backoff_secs: float = PTB_RETRY_MAX_SECS,
) -> Dict[str, Any]:
    """Remove only confirmed ids and schedule all other retry-safe ids.

    Backoff is capped, but attempts are not: an unprocessed candidate is
    never silently discarded.  A timeout without a valid report is blocked
    for reconciliation instead of blindly repeating potentially committed
    effects.  A valid partial timeout report makes only its missing ids
    retry-safe; ids explicitly reported as processed are removed first.
    """
    now = time.monotonic() if now_monotonic is None else float(now_monotonic)
    base = max(0.05, float(base_backoff_secs))
    cap = max(base, float(max_backoff_secs))
    requested = _ordered_ptb_job_ids(trigger.get("ptb_candidate_job_ids"))
    confirmed_set = set(_ordered_ptb_job_ids(result.get("confirmed_job_ids")))
    confirmed = [job_id for job_id in requested if job_id in confirmed_set]
    for job_id in confirmed:
        retry_candidates.pop(job_id, None)

    retry_job_ids: List[str] = []
    blocked_job_ids: List[str] = []
    retry_delays: Dict[str, float] = {}
    for job_id in requested:
        if job_id in confirmed_set:
            continue
        state = retry_candidates.setdefault(job_id, {
            "job_id": job_id,
            "primary_tool": "",
            "attempt_count": 0,
        })
        attempt_count = int(state.get("attempt_count", 0) or 0) + 1
        state["attempt_count"] = attempt_count
        state["last_status"] = str(result.get("status") or "ERROR")
        state["last_report_path"] = str(result.get("report_path") or "")
        if str(result.get("status")) == "TIMEOUT" and not bool(result.get("retry_safe")):
            state["retry_blocked"] = True
            state["next_retry_monotonic"] = None
            blocked_job_ids.append(job_id)
            continue
        delay = min(cap, base * (2 ** min(20, max(0, attempt_count - 1))))
        state["retry_blocked"] = False
        state["next_retry_monotonic"] = now + delay
        retry_job_ids.append(job_id)
        retry_delays[job_id] = delay

    tracking = {
        "confirmed_job_ids": confirmed,
        "retry_job_ids": retry_job_ids,
        "blocked_job_ids": blocked_job_ids,
        "retry_delays_secs": retry_delays,
        "pending_ptb_job_ids": list(retry_candidates),
        "pending_ptb_count": len(retry_candidates),
    }
    result["retry_tracking"] = tracking
    return tracking


def _run_ptb_verifier_feedback(
    ipc_dir: Path,
    trigger: Dict[str, Any],
    *,
    timeout_secs: float = 900.0,
    verifier_script: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run the canonical local-fork PTB verifier for one WAL queue event.

    The verifier is a child process, never a service launcher.  Its own CLI
    defaults select the distinct local PARALLAX forks and its existing
    Gate-B/Gate-C writeback remains the only path that may change queue
    evidence.  This adapter merely reports the real process exit code and a
    validated JSON receipt; queue activity itself promotes nothing.
    """
    started = time.perf_counter()
    bus_path = ipc_dir / PKG148_BUS_SQLITE_FILENAME
    job_ids = _ordered_ptb_job_ids(trigger.get("ptb_candidate_job_ids"))
    generation = int(trigger.get("trigger_generation", 0) or 0)
    cursor_rowid = int(trigger.get("cursor_rowid", 0) or 0)
    report_path = (
        ipc_dir / "receipts" / "ptb_verifier"
        / f"wal_trigger_{generation:06d}_{cursor_rowid:012d}_{time.time_ns()}.json"
    )
    result: Dict[str, Any] = {
        "status": "NOT_TRIGGERED",
        "execution_status": "Unknown",
        "ok": True,
        "exit_code": None,
        "trigger_generation": generation,
        "cursor_rowid": cursor_rowid,
        "job_ids": job_ids,
        "processed_job_ids": [],
        "confirmed_job_ids": [],
        "missing_job_ids": list(job_ids),
        "processing_confirmed": False,
        "retry_required": bool(job_ids),
        "retry_safe": True,
        "producer_tools": list(trigger.get("ptb_trigger_tools") or []),
        "db_path": str(bus_path),
        "report_path": str(report_path),
        "activity_evidence_promotion": False,
        "atlas_promotion": False,
        "evidence_writeback": "canonical_ptb_verifier_only",
        "full_loop_accepted": False,
    }
    if not job_ids:
        result["elapsed_secs"] = round(time.perf_counter() - started, 6)
        return result

    script = Path(verifier_script) if verifier_script is not None else Path(PTB_VERIFIER_SCRIPT)
    result["verifier_script"] = str(script)
    if not script.is_file():
        result.update({
            "status": "TOOL_UNAVAILABLE",
            "execution_status": "Unsupported",
            "ok": False,
            "exit_code": 127,
            "error": f"PTB verifier script missing: {script}",
            "elapsed_secs": round(time.perf_counter() - started, 6),
        })
        return result

    command = [
        sys.executable,
        str(script),
        "--db-path", str(bus_path),
        "--ipc-dir", str(ipc_dir),
        "--json-out", str(report_path),
        "--job-ids", ",".join(job_ids),
    ]
    timeout = min(86400.0, max(0.05, float(timeout_secs)))
    result["timeout_secs"] = timeout

    def tail(value: object, limit: int = 4000) -> str:
        if value is None:
            return ""
        raw = value.decode("utf-8", errors="replace") if isinstance(value, bytes) else str(value)
        return raw[-limit:]

    try:
        completed = subprocess.run(
            command,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        result["exit_code"] = int(completed.returncode)
        if tail(completed.stdout):
            result["stdout_tail"] = tail(completed.stdout)
        if tail(completed.stderr):
            result["stderr_tail"] = tail(completed.stderr)
    except subprocess.TimeoutExpired as exc:
        result.update({
            "status": "TIMEOUT",
            "execution_status": "Timeout",
            "ok": False,
            "exit_code": 124,
            "retry_safe": False,
            "error": f"PTB verifier exceeded {timeout:.3f}s",
        })
        if tail(exc.stdout):
            result["stdout_tail"] = tail(exc.stdout)
        if tail(exc.stderr):
            result["stderr_tail"] = tail(exc.stderr)
    except OSError as exc:
        unavailable = isinstance(exc, FileNotFoundError)
        result.update({
            "status": "TOOL_UNAVAILABLE" if unavailable else "ERROR",
            "execution_status": "Unsupported" if unavailable else "Failed",
            "ok": False,
            "exit_code": 127 if unavailable else 1,
            "error": f"{type(exc).__name__}: {exc}",
        })

    report_valid = False
    if result.get("exit_code") == 0 or report_path.is_file():
        try:
            payload = json.loads(report_path.read_text(encoding="utf-8"))
            summary = payload.get("summary") if isinstance(payload, dict) else None
            receipts = payload.get("receipts") if isinstance(payload, dict) else None
            raw_processed_job_ids = (
                payload.get("processed_job_ids") if isinstance(payload, dict) else None
            )
            if (
                not isinstance(payload, dict)
                or payload.get("schema_version") != PTB_VERIFIER_REPORT_SCHEMA
                or not isinstance(summary, dict)
                or not isinstance(receipts, list)
                or not isinstance(raw_processed_job_ids, list)
                or any(
                    not isinstance(value, str) or not value.strip()
                    for value in raw_processed_job_ids
                )
            ):
                raise ValueError("unexpected PTB verifier receipt schema")
            processed_job_ids = _ordered_ptb_job_ids(raw_processed_job_ids)
            if len(processed_job_ids) != len(raw_processed_job_ids):
                raise ValueError("duplicate processed_job_ids in PTB verifier receipt")
            unexpected_job_ids = [
                job_id for job_id in processed_job_ids if job_id not in set(job_ids)
            ]
            if unexpected_job_ids:
                raise ValueError(
                    "unexpected processed_job_ids in PTB verifier receipt: "
                    + ",".join(unexpected_job_ids)
                )
            receipt_summary = {
                key: int(summary.get(key, 0) or 0)
                for key in (
                    "total_simulated",
                    "skipped_preflight_count",
                    "execution_success_count",
                    "distinct_patched_state_count",
                    "e2_eligible_count",
                    "e3_eligible_count",
                )
            }
            verifier_readonly = bool(payload.get("readonly", True))
            db_rows_updated = int(payload.get("db_rows_updated", 0) or 0)
            synthetic_fixture = bool(payload.get("synthetic_fixture", False))
            processed_set = set(processed_job_ids)
            confirmed_job_ids = [job_id for job_id in job_ids if job_id in processed_set]
            missing_job_ids = [job_id for job_id in job_ids if job_id not in processed_set]
            result["processed_job_ids"] = processed_job_ids
            result["confirmed_job_ids"] = confirmed_job_ids
            result["missing_job_ids"] = missing_job_ids
            result["processing_confirmed"] = bool(job_ids) and not missing_job_ids
            result["retry_required"] = bool(missing_job_ids)
            result["receipt_summary"] = receipt_summary
            result["verifier_readonly"] = verifier_readonly
            result["db_rows_updated"] = db_rows_updated
            result["synthetic_fixture"] = synthetic_fixture
            if int(result.get("exit_code", 1) or 0) == 124:
                # Only the valid report makes missing timeout ids safe to
                # retry.  Confirmed ids are never run a second time.
                result["retry_safe"] = True
            # A receipt is valid only after EVERY adapter conversion succeeded.
            # In particular, a ValueError from summary.total_simulated or
            # db_rows_updated must remain INVALID_REPORT/ok=False.
            report_valid = True
        except (OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError) as exc:
            report_error = f"invalid PTB verifier receipt: {type(exc).__name__}: {exc}"
            result["report_error"] = report_error
            if result.get("exit_code") == 0:
                result["error"] = report_error

    exit_code = int(result.get("exit_code", 1) or 0)
    if exit_code == 0 and report_valid and not result.get("missing_job_ids"):
        result.update({"status": "COMPLETED", "execution_status": "Completed", "ok": True})
    elif exit_code == 0:
        # The child really exited zero; an invalid receipt is an adapter
        # failure, not a fabricated property verdict or a different process
        # execution status.
        if report_valid and result.get("missing_job_ids"):
            result["error"] = (
                "invalid PTB verifier receipt: missing processed_job_ids: "
                + ",".join(result["missing_job_ids"])
            )
        result.update({"status": "INVALID_REPORT", "execution_status": "Completed", "ok": False})
    elif exit_code == 124:
        result.update({"status": "TIMEOUT", "execution_status": "Timeout", "ok": False})
    elif exit_code == 127:
        result.update({"status": "TOOL_UNAVAILABLE", "execution_status": "Unsupported", "ok": False})
    else:
        result.update({"status": "ERROR", "execution_status": "Failed", "ok": False})
    result["elapsed_secs"] = round(time.perf_counter() - started, 6)
    return result


def run_feedback_cycle(
    memory_dir: Path,
    ipc_dir: Path,
    catalog_path: Optional[Path] = None,
    *,
    skip_recompute_if_locked: bool = False,
    validation_queue_trigger: Optional[Dict[str, Any]] = None,
    ptb_verifier_feedback: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Execute one complete, non-destructive multi-graph feedback cycle."""
    t0 = time.perf_counter()
    memory_dir.mkdir(parents=True, exist_ok=True)
    ipc_dir.mkdir(parents=True, exist_ok=True)

    # Ensure sync_unified_multi_graph's local-dir sanitizer accepts our target paths
    os.environ.setdefault("SHADOW_MEMORY_DIR", str(memory_dir))
    os.environ.setdefault("SHADOW_IPC_DIR", str(ipc_dir))

    results: Dict[str, Any] = {
        "ts_utc": _utc_now_iso(),
        "run_id": f"pkg150-run-{time.time_ns()}-{os.getpid()}",
        "memory_dir": str(memory_dir),
        "ipc_dir": str(ipc_dir),
        "node_role": os.environ.get("SHADOW_NODE_ROLE", os.uname().nodename if hasattr(os, "uname") else "local"),
        "validation_queue_trigger": dict(validation_queue_trigger or {
            "reason": "manual",
            "new_job_ids": [],
            "trigger_generation": 0,
        }),
    }
    if ptb_verifier_feedback is not None:
        results["ptb_verifier"] = dict(ptb_verifier_feedback)
    graph_sources = resolve_ladybug_first_sources(memory_dir, ipc_dir)
    results["graph_sources"] = graph_sources_to_json(graph_sources)
    results["source_backend"] = graph_sources["source_backend"]
    results["graph_hint_policy"] = graph_sources["graph_hint_policy"]
    # PKG-148 CR5 task 4: errors BEFORE the live writer step (e.g. a
    # _record_duckdb_feedback_cycle SQLite failure) previously escaped
    # run_feedback_cycle WITHOUT invalidating the bus, leaving a previously
    # published SUCCESS generation consumable (bounded only by the reader
    # TTL). Every pre-writer step now runs inside this catch: on failure the
    # cycle publishes a fail-closed ERROR generation (no fresh SUCCESS plan
    # may follow a failed cycle, so the writer step is skipped), records the
    # error and returns the partial telemetry instead of raising. The reader
    # TTL stays the INDEPENDENT additional safeguard for the residual case
    # where even this ERROR publish cannot take the bus write lock
    # (SQLITE_BUSY).
    try:
        _run_feedback_cycle_pre_writer_steps(memory_dir, ipc_dir, catalog_path, results)
    except Exception as exc:  # noqa: BLE001 - fail-closed pre-writer catch
        results["pre_writer_error"] = {
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        # Fail-closed invalidation: the failed cycle must not leave a
        # consumable SUCCESS behind, and no fresh SUCCESS plan may be
        # published after the failure (the writer step is skipped).
        ensured = _ensure_pkg148_bus_fail_closed_generation(
            memory_dir,
            ipc_dir,
            status="ERROR",
            error_type=type(exc).__name__,
            error=str(exc),
        )
        results["leontief_ucb1_writer"] = {
            "status": "ERROR",
            "error": f"{type(exc).__name__}: {exc}",
            "bus": ensured,
            "receipts": {"count": 0, "reader_ids": [], "verified": False},
        }
        results["elapsed_secs"] = round(time.perf_counter() - t0, 3)
        results["status"] = "ERROR"
        _finalize_pkg150_telemetry_identity(results)
        _atomic_write_json(ipc_dir / "multi_graph_feedback_status.json", results)
        return results

    # Refresh source provenance after the Ladybug-first Arrow publication step.
    graph_sources = resolve_ladybug_first_sources(memory_dir, ipc_dir)
    results["graph_sources"] = graph_sources_to_json(graph_sources)
    results["source_backend"] = graph_sources["source_backend"]
    results["graph_hint_policy"] = graph_sources["graph_hint_policy"]

    # 8. PKG-148 live Leontief-UCB1 next-audit-assignment writer (STRICT SQLite
    #    WAL bus contract, generation-bound, fail-closed, reward_policy=zero;
    #    consumed read-only by the rust_controller bus reader; PKG-148 CR3:
    #    skip/import failure/planner exception/bus write error publishes its
    #    own fail-closed error-class generation so a stale SUCCESS generation
    #    is never consumable)
    try:
        results["leontief_ucb1_writer"] = _run_pkg148_live_writer_step(
            memory_dir,
            ipc_dir,
            expected_generation=results.get("leontief_recompute"),
        )
    except Exception as exc:
        # Additional fail-closed catch (PKG-148 CR3 task 4): even an
        # unexpected step failure must not leave a consumable SUCCESS behind.
        ensured = _ensure_pkg148_bus_fail_closed_generation(
            memory_dir,
            ipc_dir,
            status="ERROR",
            error_type=type(exc).__name__,
            error=str(exc),
        )
        results["leontief_ucb1_writer"] = {
            "status": "ERROR",
            "error": str(exc),
            "bus": ensured,
            "receipts": {"count": 0, "reader_ids": [], "verified": False},
        }

    results["elapsed_secs"] = round(time.perf_counter() - t0, 3)
    results["status"] = "OK"

    # Write JSON telemetry ONLY to .json path (never to .arrow!)
    status_path = ipc_dir / "multi_graph_feedback_status.json"
    _finalize_pkg150_telemetry_identity(results)
    _atomic_write_json(status_path, results)
    return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SHADOW Real Multi-Graph Feedback Daemon")
    parser.add_argument("--memory-dir", default=os.environ.get("SHADOW_MEMORY_DIR", DEFAULT_MEMORY_DIR))
    parser.add_argument("--ipc-dir", default=os.environ.get("SHADOW_IPC_DIR", DEFAULT_IPC_DIR))
    parser.add_argument("--catalog-path", default=None)
    parser.add_argument("--interval-secs", type=int, default=int(os.environ.get("SHADOW_FEEDBACK_INTERVAL_SECS", "120")))
    parser.add_argument(
        "--queue-poll-secs",
        type=float,
        default=float(os.environ.get("SHADOW_VALIDATION_QUEUE_POLL_SECS", "0.25")),
        help="Bounded read-only SQLite WAL poll interval (clamped to 0.05..2.0 seconds).",
    )
    parser.add_argument(
        "--ptb-verifier-timeout-secs",
        type=float,
        default=float(os.environ.get("SHADOW_PTB_VERIFIER_TIMEOUT_SECS", "900")),
        help="Bounded runtime of the canonical local-fork PTB verifier child process.",
    )
    parser.add_argument(
        "--ptb-retry-base-secs",
        type=float,
        default=float(os.environ.get("SHADOW_PTB_RETRY_BASE_SECS", str(PTB_RETRY_BASE_SECS))),
        help="Initial retry delay for unconfirmed PTB job ids (exponential, capped).",
    )
    parser.add_argument(
        "--ptb-retry-max-secs",
        type=float,
        default=float(os.environ.get("SHADOW_PTB_RETRY_MAX_SECS", str(PTB_RETRY_MAX_SECS))),
        help="Maximum PTB retry delay; candidates are retained until processing is confirmed.",
    )
    parser.add_argument("--lock-path", default=os.environ.get("SHADOW_FEEDBACK_LOCK_PATH", ""))
    parser.add_argument("--once", action="store_true", help="Run a single feedback cycle and exit.")
    args = parser.parse_args(argv)
    if not args.lock_path:
        args.lock_path = _resolve_private_lock_path(Path(args.ipc_dir))

    memory_dir = Path(args.memory_dir)
    ipc_dir = Path(args.ipc_dir)
    cat_path = Path(args.catalog_path) if args.catalog_path else None

    cycle = 0
    validation_trigger_state: Dict[str, Any] = {}
    # PKG163-DAEMON-STATE-FIX: PTB retry state is durable -- after a restart
    # the RAM map is gone, and a blocked-for-reconciliation id must NOT be
    # blindly re-run just because the realigned cursor re-reports it.
    ptb_retry_candidates: Dict[str, Dict[str, Any]] = _daemon_ptb_retry_load(
        ipc_dir / PKG148_BUS_SQLITE_FILENAME
    )
    pending_trigger = _wait_for_validation_queue_change(
        ipc_dir / PKG148_BUS_SQLITE_FILENAME,
        validation_trigger_state,
        timeout_secs=0.0,
        poll_interval_secs=args.queue_poll_secs,
    )
    while True:
        cycle += 1
        with acquire_nonblocking_flock(args.lock_path) as got_lock:
            if not got_lock:
                print(
                    f"[MULTI-GRAPH-FEEDBACK] lock busy ({args.lock_path}), skipping cycle {cycle}",
                    flush=True,
                )
                if args.once:
                    return 0
            else:
                ptb_feedback: Optional[Dict[str, Any]] = None
                try:
                    verifier_trigger = _prepare_ptb_verifier_trigger(
                        pending_trigger,
                        ptb_retry_candidates,
                    )
                    if int(verifier_trigger.get("ptb_enqueue_count", 0) or 0) > 0:
                        try:
                            ptb_feedback = _run_ptb_verifier_feedback(
                                ipc_dir,
                                verifier_trigger,
                                timeout_secs=args.ptb_verifier_timeout_secs,
                            )
                        except Exception as verifier_exc:  # noqa: BLE001 - retain and retry
                            ptb_feedback = {
                                "status": "ERROR",
                                "execution_status": "Failed",
                                "ok": False,
                                "exit_code": 1,
                                "job_ids": list(verifier_trigger.get("ptb_candidate_job_ids") or []),
                                "confirmed_job_ids": [],
                                "error": f"{type(verifier_exc).__name__}: {verifier_exc}",
                                "retry_safe": True,
                            }
                        _record_ptb_verifier_outcome(
                            ptb_retry_candidates,
                            verifier_trigger,
                            ptb_feedback,
                            base_backoff_secs=args.ptb_retry_base_secs,
                            max_backoff_secs=args.ptb_retry_max_secs,
                        )
                        # PKG163-DAEMON-STATE-FIX: persist the retry map
                        # right after the outcome update (confirmed ids are
                        # removed; retries/backoff/blocked flags survive a
                        # restart).  Errors propagate: silently losing the
                        # blocked flag could re-run committed effects.
                        _daemon_ptb_retry_save(
                            ipc_dir / PKG148_BUS_SQLITE_FILENAME,
                            ptb_retry_candidates,
                        )
                        print(json.dumps({
                            "event": "ptb_verifier_feedback",
                            "status": ptb_feedback.get("status"),
                            "exit_code": ptb_feedback.get("exit_code"),
                            "job_ids": list(ptb_feedback.get("job_ids") or []),
                            "producer_tools": list(ptb_feedback.get("producer_tools") or []),
                            "report_path": ptb_feedback.get("report_path"),
                            "retry_tracking": ptb_feedback.get("retry_tracking"),
                            "activity_evidence_promotion": False,
                        }), flush=True)
                    res = run_feedback_cycle(
                        memory_dir,
                        ipc_dir,
                        catalog_path=cat_path,
                        validation_queue_trigger=verifier_trigger,
                        ptb_verifier_feedback=ptb_feedback,
                    )
                    print(
                        json.dumps(
                            {
                                "event": "multi_graph_feedback_cycle",
                                "cycle": cycle,
                                "ts_utc": res.get("ts_utc"),
                                "elapsed_secs": res.get("elapsed_secs"),
                                "helixdb_nodes": (res.get("helixdb") or {}).get("helix_nodes"),
                                "duckpgq_status": (res.get("duckpgq_feedback") or {}).get("status"),
                                "graphnosis_nodes": (res.get("graphnosis") or {}).get("nodes"),
                                "puma_rules": (res.get("puma_metta") or {}).get("loaded_rules_count"),
                                "arrow_blend": (res.get("leontief_arrow_blend") or {}).get("status"),
                                "blended_rows": (res.get("leontief_arrow_blend") or {}).get("blended_rows"),
                                "leontief_ucb1_writer": (res.get("leontief_ucb1_writer") or {}).get("status"),
                                "leontief_ucb1_generation": (
                                    (res.get("leontief_ucb1_writer") or {}).get("bus") or {}
                                ).get("generation_id"),
                                "validation_queue_trigger_generation": pending_trigger.get("trigger_generation", 0),
                                "validation_queue_new_job_ids": list(pending_trigger.get("new_job_ids") or []),
                                "ptb_verifier_status": (ptb_feedback or {}).get("status"),
                                "ptb_verifier_exit_code": (ptb_feedback or {}).get("exit_code"),
                                "leontief_ucb1_receipts_verified": (
                                    (res.get("leontief_ucb1_writer") or {}).get("receipts") or {}
                                ).get("verified"),
                                "kuzu_l2_rows": (res.get("kuzu_l2_arrow") or {}).get("rows"),
                                "kuzu_l2_appended": (res.get("kuzu_l2_arrow") or {}).get("appended_facts"),
                                "skry_edges_count": (res.get("kuzu_l2_arrow") or {}).get("skry_edges_count"),
                                "static_facts_count": (res.get("kuzu_l2_arrow") or {}).get("static_facts_count"),
                                "spectral_radius_hat": (res.get("math_4maps") or {}).get("spectral_radius_hat"),
                            }
                        ),
                        flush=True,
                    )
                    # PKG163-DAEMON-STATE-FIX: durable inbox ACK of ONLY
                    # actually confirmed work.  Non-PTB queue ids are
                    # confirmed by a completed feedback cycle (status OK);
                    # PTB ids ONLY by the canonical verifier receipt
                    # (confirmed_job_ids) -- never all new_job_ids.  An
                    # ERROR cycle or a TOOL_UNAVAILABLE/invalid/timeout
                    # verifier run leaves its ids un-acked, so a restart
                    # re-reports them (at-least-once) while the durable PTB
                    # retry state keeps retrying them.  The durable cursor
                    # advances only when the whole reported batch is
                    # confirmed -- in the SAME commit as the ACK.
                    reported_job_ids = [
                        str(job_id)
                        for job_id in (pending_trigger.get("new_job_ids") or [])
                        if str(job_id)
                    ]
                    ack_job_ids = _daemon_select_confirmed_ack_ids(
                        reported_job_ids,
                        list(pending_trigger.get("ptb_candidate_job_ids") or []),
                        cycle_status=str(res.get("status") or ""),
                        ptb_confirmed_job_ids=list(
                            (ptb_feedback or {}).get("confirmed_job_ids") or []
                        ),
                    )
                    if ack_job_ids:
                        batch_complete = bool(reported_job_ids) and set(
                            reported_job_ids
                        ) <= set(ack_job_ids)
                        _daemon_inbox_ack_mark(
                            ipc_dir / PKG148_BUS_SQLITE_FILENAME,
                            ack_job_ids,
                            advance_cursor_rowid=(
                                int(pending_trigger.get("cursor_rowid", 0) or 0)
                                if batch_complete
                                else None
                            ),
                            bus_epoch=str(pending_trigger.get("bus_epoch") or "") or None,
                        )
                    if args.once:
                        # PKG-148 CR5 task 4: a fail-closed cycle result
                        # (pre-writer error caught + bus invalidated with an
                        # ERROR generation) keeps the non-zero exit code an
                        # unhandled cycle exception had before.
                        cycle_failed = str(res.get("status")) == "ERROR"
                        verifier_failed = ptb_feedback is not None and not bool(ptb_feedback.get("ok"))
                        return 1 if cycle_failed or verifier_failed else 0
                except Exception as exc:
                    print(f"[MULTI-GRAPH-FEEDBACK] ERROR cycle={cycle}: {exc}", file=sys.stderr, flush=True)
                    traceback.print_exc()
                    if args.once:
                        return 1
        if args.once:
            return 0
        wait_timeout = float(max(10, int(args.interval_secs)))
        retry_deadlines = [
            float(state["next_retry_monotonic"])
            for state in ptb_retry_candidates.values()
            if not bool(state.get("retry_blocked"))
            and state.get("next_retry_monotonic") is not None
        ]
        if retry_deadlines:
            wait_timeout = min(
                wait_timeout,
                max(0.0, min(retry_deadlines) - time.monotonic()),
            )
        pending_trigger = _wait_for_validation_queue_change(
            ipc_dir / PKG148_BUS_SQLITE_FILENAME,
            validation_trigger_state,
            timeout_secs=wait_timeout,
            poll_interval_secs=args.queue_poll_secs,
        )
        if pending_trigger.get("reason") == "new_validation_queue_entries":
            print(json.dumps({"event": "validation_queue_wakeup", **pending_trigger}), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
