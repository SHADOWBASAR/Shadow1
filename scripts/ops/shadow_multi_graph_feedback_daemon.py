#!/usr/bin/env python3
"""Real Multi-Graph Feedback Daemon (SHADOW v26.0 / PKG-132).

Replaces dummy `shadow-leontief-ucb-loop.service` scripts on VM1 and VM2 with
real, non-destructive (F-28) writers across:
  1. HelixDB SQLite Graph+Vector+HDC (`helix_graph_vector.sqlite3`)
  2. DuckDB + DuckPGQ CSR (`shadow_pgq.duckdb` + `shadow_pgq_csr.sqlite3`)
  3. Graphnosis `.gai` Dual-Graph Engram (`graphnosis.gai`)
  4. PUMA MeTTa Symbolic Move Rules (`move_rules.metta`)
  5. Apache Arrow IPC v2 streams (`kuzu_l2_w1_w10.arrow`,
     `leontief_atlas_priors.arrow`) with Jetson CUDA 13.2 prior blending
  6. 4-Maps Cartography + Non-Linear Leontief / Sparse-Adjoint engine
     (`src/sui_audit_workflow/nonlinear_graph_engine.py`,
      `src/sui_audit_workflow/cartography_and_4maps.py`)

Binary format invariant:
  - NEVER write JSON into any `.arrow` path. Every `.arrow` file is written to
    a temp file via `pyarrow.ipc.new_file` / `new_stream`, verified with
    `pyarrow.ipc.open_file` / `open_stream`, and atomically replaced with
    `os.replace()`.
  - JSON telemetry goes exclusively to `<ipc_dir>/multi_graph_feedback_status.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

try:
    import fcntl  # type: ignore
except ImportError:  # Windows local test environment
    fcntl = None  # type: ignore

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "edge_memory"), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


DEFAULT_MEMORY_DIR = "/srv/shadow/prod/data/memory"
DEFAULT_IPC_DIR = "/srv/shadow/prod/ipc"
DEFAULT_JETSON_PRIORS = "jetson/leontief_atlas_priors.arrow"
DEFAULT_CATALOG_REL = Path("data") / "knowledge" / "advanced_domain_catalog.json"
DEFAULT_METTA_REL = Path("edge_memory") / "move_rules.metta"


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
    d = np.array([1.0, 1.0, 1.0, 1.0, 1.0], dtype=np.float64)
    c = np.array([1.0, 1.1, 1.2, 1.3, 1.0], dtype=np.float64)
    leontief_res = solve_sparse_leontief_and_adjoint(a_csr, d, c, alpha=1.0, max_iters=200, tol=1e-9)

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

    x_vec = leontief_res.get("primal_x") if leontief_res.get("primal_x") is not None else leontief_res.get("x")
    y_vec = leontief_res.get("adjoint_y") if leontief_res.get("adjoint_y") is not None else leontief_res.get("y")
    return {
        "labels": labels,
        "spectral_radius_hat": float(leontief_res.get("spectral_radius_hat", leontief_res.get("spectral_radius", 0.0))),
        "condition_number": float(leontief_res.get("kappa_inf", leontief_res.get("condition_number", leontief_res.get("cond_inf", 0.0)))),
        "primal_effort_sum": round(float(np.sum(x_vec)) if x_vec is not None else 0.0, 6),
        "adjoint_leverage_sum": round(float(np.sum(y_vec)) if y_vec is not None else 0.0, 6),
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
                adjoint_leverage_sum REAL NOT NULL
            ) STRICT
            """
        )
        con.execute(
            "INSERT INTO pgq_feedback_cycles VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                _utc_now_iso(),
                int(live_signals.get("solver_witnesses_count", 0)),
                int(live_signals.get("movy_static_findings", 0)),
                int(live_signals.get("verified_findings_lines", 0)),
                float(math_summary.get("spectral_radius_hat", 0.0)),
                float(math_summary.get("primal_effort_sum", 0.0)),
                float(math_summary.get("adjoint_leverage_sum", 0.0)),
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
        "duckdb_readonly": ro_info,
    }


def _blend_jetson_priors_arrow(
    memory_dir: Path,
    ipc_dir: Path,
    blend_weight: float = 0.25,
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

    base_tbl, base_kind = _read_arrow_any(base_path)
    if base_tbl is None:
        return {"status": "base_arrow_missing_or_invalid", "kind": base_kind, "path": str(base_path)}

    jetson_path = ipc_dir / DEFAULT_JETSON_PRIORS
    jetson_tbl, jetson_kind = _read_arrow_any(jetson_path)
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

    ipc_out = ipc_dir / "leontief_atlas_priors.arrow"
    mem_out = memory_dir / "leontief_atlas_priors.arrow"
    ipc_info = _atomic_write_arrow_file(ipc_out, out_tbl)
    mem_info = _atomic_write_arrow_file(mem_out, out_tbl) if mem_out.resolve() != ipc_out.resolve() else ipc_info
    return {
        "status": "BLENDED_ARROW_IPC_V2" if blended_rows > 0 else "VERIFIED_ARROW_IPC_V2",
        "jetson_source_kind": jetson_kind,
        "blended_rows": blended_rows,
        "ipc_arrow": ipc_info,
        "mem_arrow": mem_info,
    }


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
    pid = str(row.get("pattern_id") or row.get("fact_id") or row.get("id") or "").strip()
    if pid:
        return pid
    return f"{row.get('target', '')}|{row.get('defect_class', '')}|{row.get('w_predicate', '')}"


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
    """Single-writer merge of `static_kuzu_facts.jsonl` + `peer/static_kuzu_facts.*.jsonl`
    into `kuzu_l2_w1_w10.arrow` as a verified Arrow IPC v2 stream (never JSON)."""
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
    mem_p = memory_dir / "kuzu_l2_w1_w10.arrow"
    ipc_p = ipc_dir / "kuzu_l2_w1_w10.arrow"
    mem_tbl, mem_kind = _read_arrow_any(mem_p)
    ipc_tbl, ipc_kind = _read_arrow_any(ipc_p)

    # Pick richest existing stream as base so we never regress rows
    base_tbl = None
    if ipc_tbl is not None and mem_tbl is not None:
        base_tbl = ipc_tbl if ipc_tbl.num_rows >= mem_tbl.num_rows else mem_tbl
    elif ipc_tbl is not None:
        base_tbl = ipc_tbl
    elif mem_tbl is not None:
        base_tbl = mem_tbl

    def _meta_int(tbl: Optional[Any], key: bytes) -> int:
        if tbl is None or not tbl.schema.metadata or key not in tbl.schema.metadata:
            return 0
        try:
            return int(tbl.schema.metadata[key].decode("utf-8"))
        except Exception:
            return 0

    prev_skry = max(_meta_int(ipc_tbl, b"skry_edges_count"), _meta_int(mem_tbl, b"skry_edges_count"))
    prev_static = max(_meta_int(ipc_tbl, b"static_facts_count"), _meta_int(mem_tbl, b"static_facts_count"))

    facts, fact_sources = _load_static_kuzu_facts_jsonl(ipc_dir)
    if base_tbl is None and not facts:
        return {"status": "MISSING_OR_INVALID", "mem_kind": mem_kind, "ipc_kind": ipc_kind}

    base_rows: List[Dict[str, str]] = []
    if base_tbl is not None:
        b_cols = set(base_tbl.schema.names)
        if all(c in b_cols for c in cols):
            for rec in base_tbl.select(cols).to_pylist():
                base_rows.append({c: str(rec.get(c) or "") for c in cols})
        else:
            # Preserve all existing rows using stringified values for matching cols
            for rec in base_tbl.to_pylist():
                base_rows.append({c: str(rec.get(c) or "") for c in cols})

    seen_keys = set()
    for r in base_rows:
        seen_keys.add(_fact_dedup_key(r))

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

    schema = pa.schema([(c, pa.string()) for c in cols], metadata=merged_meta)
    col_data = {c: [r[c] for r in base_rows] for c in cols}
    out_tbl = pa.table(col_data, schema=schema)

    ipc_info = _atomic_write_arrow_stream(ipc_p, out_tbl)
    mem_info = _atomic_write_arrow_stream(mem_p, out_tbl) if mem_p.resolve() != ipc_p.resolve() else ipc_info
    lbug_ipc_p = ipc_dir / "lbug_l2_w1_w10.arrow"
    lbug_mem_p = memory_dir / "lbug_l2_w1_w10.arrow"
    lbug_ipc_info = _atomic_write_arrow_stream(lbug_ipc_p, out_tbl)
    lbug_mem_info = (
        _atomic_write_arrow_stream(lbug_mem_p, out_tbl)
        if lbug_mem_p.resolve() != lbug_ipc_p.resolve()
        else lbug_ipc_info
    )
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
        "ipc_stream": ipc_info,
        "mem_stream": mem_info,
        "lbug_ipc_stream": lbug_ipc_info,
        "lbug_mem_stream": lbug_mem_info,
    }


def run_feedback_cycle(
    memory_dir: Path,
    ipc_dir: Path,
    catalog_path: Optional[Path] = None,
    *,
    skip_recompute_if_locked: bool = False,
) -> Dict[str, Any]:
    """Execute one complete, non-destructive multi-graph feedback cycle."""
    t0 = time.perf_counter()
    memory_dir.mkdir(parents=True, exist_ok=True)
    ipc_dir.mkdir(parents=True, exist_ok=True)

    # Ensure sync_unified_multi_graph's local-dir sanitizer accepts our target paths
    os.environ.setdefault("SHADOW_MEMORY_DIR", str(memory_dir))
    os.environ.setdefault("SHADOW_IPC_DIR", str(ipc_dir))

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

    results: Dict[str, Any] = {
        "ts_utc": _utc_now_iso(),
        "memory_dir": str(memory_dir),
        "ipc_dir": str(ipc_dir),
        "node_role": os.environ.get("SHADOW_NODE_ROLE", os.uname().nodename if hasattr(os, "uname") else "local"),
        "live_signals": live_signals,
        "dual_graph_merge": {"nodes": len(dg_nodes), "edges": len(dg_edges), "stats": merge_stats},
        "math_4maps": math_summary,
    }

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

    # 6. 7-Solver Leontief recompute -> valid Arrow IPC v2 (Rule 30: strictly DuckPGQ Read-Only)
    try:
        results["leontief_recompute"] = sumg.recompute_leontief_priors_from_graph(
            memory_dir, dg_nodes, dg_edges, ipc_dir=ipc_dir, duckpgq_readonly=True
        )
    except Exception as exc:
        results["leontief_recompute"] = {"status": "WARN", "error": str(exc)}

    # 7. Blend fresh Jetson CUDA 13.2 priors & verify valid Arrow IPC v2 before atomic replace
    try:
        results["leontief_arrow_blend"] = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    except Exception as exc:
        results["leontief_arrow_blend"] = {"status": "ERROR", "error": str(exc)}

    results["elapsed_secs"] = round(time.perf_counter() - t0, 3)
    results["status"] = "OK"

    # Write JSON telemetry ONLY to .json path (never to .arrow!)
    status_path = ipc_dir / "multi_graph_feedback_status.json"
    _atomic_write_json(status_path, results)
    return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SHADOW Real Multi-Graph Feedback Daemon")
    parser.add_argument("--memory-dir", default=os.environ.get("SHADOW_MEMORY_DIR", DEFAULT_MEMORY_DIR))
    parser.add_argument("--ipc-dir", default=os.environ.get("SHADOW_IPC_DIR", DEFAULT_IPC_DIR))
    parser.add_argument("--catalog-path", default=None)
    parser.add_argument("--interval-secs", type=int, default=int(os.environ.get("SHADOW_FEEDBACK_INTERVAL_SECS", "120")))
    parser.add_argument("--lock-path", default=os.environ.get("SHADOW_FEEDBACK_LOCK_PATH", ""))
    parser.add_argument("--once", action="store_true", help="Run a single feedback cycle and exit.")
    args = parser.parse_args(argv)
    if not args.lock_path:
        args.lock_path = _resolve_private_lock_path(Path(args.ipc_dir))

    memory_dir = Path(args.memory_dir)
    ipc_dir = Path(args.ipc_dir)
    cat_path = Path(args.catalog_path) if args.catalog_path else None

    cycle = 0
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
                try:
                    res = run_feedback_cycle(memory_dir, ipc_dir, catalog_path=cat_path)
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
                                "kuzu_l2_rows": (res.get("kuzu_l2_arrow") or {}).get("rows"),
                                "kuzu_l2_appended": (res.get("kuzu_l2_arrow") or {}).get("appended_facts"),
                                "skry_edges_count": (res.get("kuzu_l2_arrow") or {}).get("skry_edges_count"),
                                "static_facts_count": (res.get("kuzu_l2_arrow") or {}).get("static_facts_count"),
                                "spectral_radius_hat": (res.get("math_4maps") or {}).get("spectral_radius_hat"),
                            }
                        ),
                        flush=True,
                    )
                except Exception as exc:
                    print(f"[MULTI-GRAPH-FEEDBACK] ERROR cycle={cycle}: {exc}", file=sys.stderr, flush=True)
                    traceback.print_exc()
                    if args.once:
                        return 1
        if args.once:
            return 0
        time.sleep(max(10, int(args.interval_secs)))


if __name__ == "__main__":
    raise SystemExit(main())
