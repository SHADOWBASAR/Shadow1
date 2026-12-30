#!/usr/bin/env python3
"""PKG-137: Zero-overwrite monotonic SQLite bus union-merge & additive LadybugDB delta sync.

Guarantees single-writer-per-DB and F-28 non-destructive synchronization across
VM1 (20.91.202.61), VM2 (shadow-vm2-replacement 20.83.33.78), Jetson Orin, and LAN-PC:
  1. Never rsync-overwrites live SQLite, LadybugDB, Kuzu, DuckDB, or HelixDB files.
  2. Performs row-level union merge (`INSERT OR IGNORE`) AND strictly monotonic
     status promotion (`PENDING=0 < CLAIMED=1 < UNPROVEN=2 < VERIFIED_E2=3`) so
     verified E2 evidence propagates bidirectionally without ever downgrading.
  3. Merges additive LadybugDB delta JSONL files (`peer/ladybug_delta.<peer>.jsonl`)
     into local `ladybug_cpg_v27.lbug` under a private `0o700` `.locks/` mutex.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

try:
    import fcntl  # type: ignore
except ImportError:  # Windows local tests
    fcntl = None  # type: ignore

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "edge_memory"), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.sui_audit_workflow.memory_graph import resolve_ladybug_db_path

# Canonical zero-overwrite rsync exclude list (shared by bridge scripts & tests)
PROTECTED_DB_RSYNC_EXCLUDES: tuple[str, ...] = (
    "*.bak*",
    "*.json_bak",
    "shadow_ipc_bus.sqlite3",
    "shadow_ipc_bus.sqlite3*",
    "kuzu_l2_w1_w10.arrow",
    "kuzu_l2_w1_w10.arrow*",
    "lbug_l2_w1_w10.arrow",
    "lbug_l2_w1_w10.arrow*",
    "lbug_cpg_projection.arrow",
    "lbug_cpg_projection.arrow*",
    "kuzu_cpg_projection.arrow",
    "kuzu_cpg_projection.arrow*",
    "multi_graph_feedback_status.json",
    "multi_graph_feedback_status.json*",
    "*.lbug",
    "*.lbug*",
    "kuzu_cpg.db",
    "kuzu_cpg.db*",
    "kuzu_db",
    "kuzu_db*",
    "*.duckdb",
    "*.duckdb*",
    "shadow_pgq.duckdb*",
    "helix_graph_vector.sqlite3",
    "helix_graph_vector.sqlite3*",
    "asi_arch_memory.db",
    "asi_arch_memory.db*",
    "static_kuzu_facts.jsonl",
    "static_kuzu_facts.jsonl*",
    "peer/",
    ".locks/",
)

STATUS_RANK: Dict[str, int] = {
    "PENDING": 0,
    "CLAIMED": 1,
    "UNPROVEN": 2,
    "VERIFIED_E2": 3,
}

PROMOTION_COLUMNS: tuple[str, ...] = (
    "status",
    "secondary_tool",
    "secondary_family",
    "witness_families_mask",
    "non_vacuous_verified",
    "patched_control",
    "patched_control_executed",
    "evidence_tier",
    "net_delta_usd",
    "patched_profit_usd",
    "bayes_confidence",
    "verifier_signoff",
    "updated_at_ms",
)


@contextlib.contextmanager
def private_flock(ipc_dir: Path, lock_name: str, *, blocking: bool = True) -> Iterator[bool]:
    """Acquire a Sonar-S5443 compliant exclusive flock inside `<ipc_dir>/.locks/` (mode 0o700)."""
    lock_dir = Path(ipc_dir) / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        with contextlib.suppress(OSError):
            os.chmod(lock_dir, 0o700)
    if fcntl is None:
        yield True
        return
    lock_path = lock_dir / lock_name
    with lock_path.open("a+", encoding="utf-8") as fh:
        flags = fcntl.LOCK_EX if blocking else (fcntl.LOCK_EX | fcntl.LOCK_NB)
        acquired = False
        try:
            fcntl.flock(fh.fileno(), flags)
            acquired = True
        except BlockingIOError:
            acquired = False
        try:
            yield acquired
        finally:
            if acquired:
                with contextlib.suppress(OSError):
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def merge_sqlite_bus_monotonic(target_db: Path | str, peer_db: Path | str, label: str = "peer") -> Dict[str, Any]:
    """Non-destructively union-merge peer SQLite bus and monotonically promote higher-evidence rows."""
    target_path = Path(target_db)
    peer_path = Path(peer_db)
    if not target_path.is_file() or not peer_path.is_file():
        return {"status": "SKIPPED_MISSING", "label": label, "inserted": {}, "promoted": 0}

    tables: Dict[str, set[str]] = {
        "ipc_validation_queue": {"queue_id"},
        "ipc_smt_witnesses": set(),
    }
    inserted: Dict[str, int] = {}
    totals: Dict[str, int] = {}
    promoted = 0

    con = sqlite3.connect(str(target_path), timeout=30.0)
    try:
        con.execute("PRAGMA busy_timeout=15000;")
        con.execute("ATTACH DATABASE ? AS peer", (str(peer_path),))
        for tbl, exclude_cols in tables.items():
            main_cols = [r[1] for r in con.execute(f"PRAGMA main.table_info({tbl})").fetchall()]
            peer_cols = [r[1] for r in con.execute(f"PRAGMA peer.table_info({tbl})").fetchall()]
            if not main_cols or not peer_cols:
                continue
            shared = [c for c in main_cols if c in peer_cols and c not in exclude_cols]
            if not shared:
                continue
            cols_sql = ", ".join(f'"{c}"' for c in shared)
            before = int(con.execute(f"SELECT count(*) FROM main.{tbl}").fetchone()[0])
            con.execute(f"INSERT OR IGNORE INTO main.{tbl} ({cols_sql}) SELECT {cols_sql} FROM peer.{tbl}")
            after = int(con.execute(f"SELECT count(*) FROM main.{tbl}").fetchone()[0])
            inserted[tbl] = after - before
            totals[tbl] = after

        # Strictly monotonic promotion on ipc_validation_queue by UNIQUE business key job_id
        q_main_cols = {r[1] for r in con.execute("PRAGMA main.table_info(ipc_validation_queue)").fetchall()}
        q_peer_cols = {r[1] for r in con.execute("PRAGMA peer.table_info(ipc_validation_queue)").fetchall()}
        if "job_id" in q_main_cols and "status" in q_main_cols and "job_id" in q_peer_cols and "status" in q_peer_cols:
            avail_promo = [c for c in PROMOTION_COLUMNS if c in q_main_cols and c in q_peer_cols]
            sel_cols = ", ".join(f'"{c}"' for c in ["job_id", *avail_promo])
            peer_rows = con.execute(f"SELECT {sel_cols} FROM peer.ipc_validation_queue").fetchall()
            local_status_map: Dict[str, str] = {
                str(r[0]): str(r[1] or "")
                for r in con.execute("SELECT job_id, status FROM main.ipc_validation_queue").fetchall()
            }
            updates: List[Tuple[Any, ...]] = []
            for row in peer_rows:
                job_id = str(row[0])
                local_st = local_status_map.get(job_id)
                if local_st is None:
                    continue
                vals = dict(zip(avail_promo, row[1:]))
                peer_st = str(vals.get("status") or "")
                if STATUS_RANK.get(peer_st, -1) > STATUS_RANK.get(local_st, -1):
                    updates.append(tuple(vals[c] for c in avail_promo) + (job_id,))
                    local_status_map[job_id] = peer_st
            if updates:
                set_clause = ", ".join(f'"{c}" = ?' for c in avail_promo)
                con.executemany(
                    f"UPDATE main.ipc_validation_queue SET {set_clause} WHERE job_id = ?",
                    updates,
                )
                promoted = len(updates)

        con.commit()
        con.execute("DETACH DATABASE peer")
    finally:
        con.close()

    return {
        "status": "MERGED_MONOTONIC_OK",
        "label": label,
        "inserted": inserted,
        "totals": totals,
        "promoted": promoted,
    }


def merge_ladybug_delta_jsonl(
    lbug_path: Path | str | None,
    delta_jsonl_path: Path | str,
    ipc_dir: Path | str,
) -> Dict[str, Any]:
    """Additively MERGE peer delta JSONL records into primary LadybugDB under writer lock."""
    lbug_path = Path(lbug_path) if lbug_path is not None else resolve_ladybug_db_path()
    delta_file = Path(delta_jsonl_path)
    if not delta_file.is_file():
        return {"status": "SKIPPED_NO_DELTA", "merged_program": 0, "merged_cpg": 0}
    if "kuzu" in sys.modules:
        return {"status": "DEFERRED_KUZU_IN_PROCESS", "merged_program": 0, "merged_cpg": 0}

    records: List[Dict[str, Any]] = []
    for line in delta_file.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = line.strip()
        if not raw:
            continue
        with contextlib.suppress(json.JSONDecodeError):
            obj = json.loads(raw)
            if isinstance(obj, dict):
                records.append(obj)
    if not records:
        return {"status": "SKIPPED_EMPTY_DELTA", "merged_program": 0, "merged_cpg": 0}

    merged_prog = 0
    merged_cpg = 0
    with private_flock(Path(ipc_dir), "ladybug_writer.lock", blocking=True):
        from edge_memory.ladybug_graph_engine import LadybugGraphEngine

        with LadybugGraphEngine(lbug_path, buffer_pool_mb=128, max_num_threads=2) as eng:
            for rec in records:
                kind = str(rec.get("kind") or "")
                if kind == "program_node" and rec.get("node_id"):
                    eng.upsert_program_node(rec)
                    merged_prog += 1
                elif kind == "cpg_node" and rec.get("cpg_id"):
                    eng.upsert_cpg_node(rec)
                    merged_cpg += 1
                elif kind == "state_object" and rec.get("object_id"):
                    eng.upsert_state_object_node(rec)
                elif kind == "economic_node" and rec.get("econ_id"):
                    eng.upsert_economic_node(rec)

    return {
        "status": "MERGED_LBUG_DELTA_OK",
        "delta_file": str(delta_file),
        "merged_program": merged_prog,
        "merged_cpg": merged_cpg,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="PKG-137 monotonic SQLite & additive LadybugDB sync helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sql = sub.add_parser("merge-bus")
    p_sql.add_argument("--target", type=Path, required=True)
    p_sql.add_argument("--peer", type=Path, required=True)
    p_sql.add_argument("--label", type=str, default="peer")

    p_lb = sub.add_parser("merge-lbug-delta")
    p_lb.add_argument("--lbug", type=Path, default=None, help="Primary LadybugDB path (default: SHADOW_LADYBUG_DB_PATH or data/memory/ladybug_cpg_v27.lbug)")
    p_lb.add_argument("--delta", type=Path, required=True)
    p_lb.add_argument("--ipc-dir", type=Path, required=True)

    args = parser.parse_args()
    if args.cmd == "merge-bus":
        res = merge_sqlite_bus_monotonic(args.target, args.peer, label=args.label)
        print(json.dumps(res))
        return 0
    if args.cmd == "merge-lbug-delta":
        res = merge_ladybug_delta_jsonl(args.lbug, args.delta, args.ipc_dir)
        print(json.dumps(res))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
