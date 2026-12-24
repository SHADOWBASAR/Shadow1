"""PKG-148 CR3 live feedback writer regression: STRICT SQLite WAL bus contract.

Covers the productive live writer in research/quality_atlas/release_learning.py
and scripts/ops/shadow_multi_graph_feedback_daemon.py against the SHARED
PKG-148 CR3 STRICT-SQLite-WAL contract for ipc/shadow_ipc_bus.sqlite3
(leontief_ucb1_generation / leontief_ucb1_assignment / leontief_ucb1_receipt):

- STRICT schema: exact column order, PK(generation_id, rank) /
  PK(generation_id, reader_id), UNIQUE(write_seq), CHECK(status IN
  ('SUCCESS','ERROR','SKIPPED_LIVE_INPUTS_MISSING')), CHECK(receipts_verified
  IN (0,1)), CHECK(effect_sequences_differ IN (0,1)), CHECK(is_exploration IN
  (0,1)), CHECK(channel IN ('head','exploitation')), CHECK(verified IN
  (0,1)), FK ON DELETE CASCADE, WAL journal mode.
- Writer: BEGIN IMMEDIATE with WAL/foreign_keys; schema init and
  generation+assignments+receipts in ONE transaction (a mid-transaction
  failure rolls back the whole generation); write_seq strictly monotonic.
- Reader contract parity
  (load_verified_leontief_ucb1_next_assignments_from_bus): READ_ONLY /
  query_only / trusted_schema=OFF / foreign_keys=ON, exact generation join on
  the NEWEST write_seq, status SUCCESS, reward_policy zero,
  receipts_verified 1, gamma 0.95 / reserve 0.15, residuum <= 1e-9, consumer
  priority order from assignment.rank (capped at 24 candidates).
- Fail-closed matrix (an old SUCCESS is NEVER consumable): planner
  exceptions INCLUDING bus write errors, rejected live-mode arguments,
  missing live inputs (SKIPPED_LIVE_INPUTS_MISSING) and release_learning
  import failures each publish their own error-class generation with
  receipts_verified=0 and empty assignments under a NEW monotonic write_seq;
  the daemon additionally catches ALL planner exceptions fail-closed
  (supplemental ERROR generation only when the bus is missing or still
  consumable - no duplicates in the normal path).
- No JSON control artifact: leontief_ucb1_next_assignments.json is never
  written in the control path any more, and a legacy pre-CR3 file is removed
  on every bus generation write.
- Canonical export provenance fix (CR3 task 2): explicitly calibrated input
  rows are filtered BEFORE _normalize_canonical_prior_rows (the frozen Arrow
  schema cannot preserve provenance bindingly); unmarked rows stay allowed.
- Unique execution_target_key (CR3 task 3): an already-qualified
  target/module key is never prefixed again with doc_package_key (shared
  helper leontief_execution_target_key in Queue and
  build_cascade_protocol_boosts).
- Row-level provenance quarantine (PKG-148 CR/CR2, unchanged semantics):
  prior rows carrying their own calibration-only provenance token
  (provenance / spec_provenance) are quarantined fail-closed even with NO
  external provenance map; scenario_only rows are never blanket quarantined.

CONTRACT MIGRATION NOTE (keine Abschwächung): this file replaces the former
JSON-artifact regression (leontief_ucb1_next_assignments.json) with the
STRICT SQLite WAL bus regression. Every scenario of the previous file is
preserved (live loader, contagion guards + outdegree fallback, planner
SUCCESS, planner fail-closed, argument rejections, daemon skip / import
failure / feedback cycle, bootstrap unit, provenance quarantine, real
snapshot evidence) and now additionally asserts the bus contract: schema,
WAL, STRICT, single-transaction atomicity, monotonic write_seq, rank
ordering, receipts, source provenance hashes and reader-gate consumption -
documented stronger coverage than the JSON artifact checks.

PKG-148 CR4 additions (Python writer, stale + bytes):
- Bytes fix: the priors file is read ONCE as bytes; parsing and the
  source_priors_sha256 provenance hash use the SAME bytes (live AND static
  bus publication), with no re-read after planning.
- Stale fix: SQLITE_BUSY on the fail-closed ERROR publish can no longer
  keep an old SUCCESS consumable forever - the Python reader gates the
  newest generation on an independent updated_at freshness/TTL check
  (default max 240s, configurable via max_age_seconds or
  SHADOW_PKG148_BUS_MAX_AGE_SECONDS; expired generations are rejected
  fail-closed), proven with a competing write transaction and an expired
  timestamp.
- Daemon: import/initialization failures of every supported class (also
  OSError/RuntimeError) and planner exceptions generally reach the
  independent inline DDL mirror ERROR writer.
- No schema break: generation_id stays the generation key, snapshot_sha256
  and source_priors_sha256 stay provenance-only columns.

PKG-148 CR4 CONTRACT CLOSURE (this change, mirrors the Rust CR4 reader):
- Point 1: SUCCESS generations write generation_id EXACTLY as the envelope
  snapshot_sha256 (64 hex), never a synthetic pkg148-cp<cp>-ws<seq> id;
  source_priors_sha256 stays the separate source export FILE hash. The
  writer enforces this fail-closed; ERROR/SKIPPED keep synthetic
  non-attributable ids and block older SUCCESS. generation_id is the PRIMARY
  KEY, so a same-generation re-plan REPLACES the previous row under a fresh
  monotonic write_seq.
- Point 2: issue_reader_receipt gains the optional consumed_end_step (Rust
  parity); BOTH production planner calls pass their captured receipt_end, so
  a delayed receipt for batch A is mapped onto A's own end step even after
  batch B was already selected.
- Point 3: the Python reader mirrors the Rust CR4 gate matrix exactly -
  globally newest write_seq FIRST; a newest ERROR/SKIPPED without 64-hex
  attribution blocks every older SUCCESS; a newest row of a different
  attributable generation neither steers nor blocks (fallback to the newest
  row of the expected generation_id + checkpoint); the 240s TTL stays. No
  schema break.

PKG-148 CR5 future-stamp tolerance (V7 follow-up, the Python reader
mirrors the Rust LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS gate):
an updated_at further than 30s ahead of the reader clock is expired
fail-closed (never silently treated as age 0); current and
slightly-ahead stamps stay consumable and the 240s TTL stays.

The real read-only snapshot is used from $PKG148_LIVE_SNAPSHOT_DIR or
%TEMP%/pkg148/live_primary when present; otherwise the real-format synthetic
fixtures below keep the interface tests deterministic (synthetic data only,
no production DB/VM access).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

import research.quality_atlas.release_learning as rl
import scripts.ops.shadow_multi_graph_feedback_daemon as daemon_mod
from research.quality_atlas.release_learning import (
    PKG148_RESIDUUM_TOLERANCE,
    DiscountedUcb1AuditQueue,
    InputError,
    build_cascade_protocol_boosts,
    is_calibration_only_provenance,
    leontief_execution_target_key,
    load_live_dual_graph_state,
    plan_next_audit_assignments,
    row_level_provenance_token,
    solve_live_dual_graph_leontief_contagion,
    write_leontief_ucb1_fail_closed_generation,
    write_leontief_ucb1_generation_bus,
)

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP_SH = ROOT / "scripts" / "ops" / "bootstrap_azure_vm_observability_and_openclaw_node.sh"

BUS_FILENAME = "shadow_ipc_bus.sqlite3"
LEGACY_JSON = "leontief_ucb1_next_assignments.json"

GENERATION_COLUMNS = (
    "generation_id",
    "write_seq",
    "checkpoint_seq",
    "status",
    "reward_policy",
    "gamma",
    "exploration_reserve_ratio",
    "primal_rel_l1",
    "primal_rel_linf",
    "adjoint_rel_l1",
    "adjoint_rel_linf",
    "receipts_verified",
    "effect_sequences_differ",
    "effect_improved_boosted_targets",
    "effect_boosted_target_count",
    "effect_mean_boosted_rank_delta",
    "effect_exploitation_selections",
    "effect_distinct_exploitation_targets",
    "source_priors_sha256",
    "source_edges_sha256",
    "updated_at",
    "schema_version",
)
ASSIGNMENT_COLUMNS = ("generation_id", "rank", "step", "target_key", "is_exploration", "channel")
RECEIPT_COLUMNS = ("generation_id", "reader_id", "total_steps", "exploration_pulls", "verified")


def _resolve_live_snapshot_dir() -> Path:
    """First candidate directory that carries both real live snapshot files."""
    candidates: list[Path] = []
    env_override = os.environ.get("PKG148_LIVE_SNAPSHOT_DIR")
    if env_override:
        candidates.append(Path(env_override))
    for env_key in ("TEMP", "TMP"):
        value = os.environ.get(env_key)
        if value:
            candidates.append(Path(value) / "pkg148" / "live_primary")
    candidates.append(Path.home() / "AppData" / "Local" / "Temp" / "pkg148" / "live_primary")
    candidates.append(ROOT / "Temp" / "pkg148" / "live_primary")
    for candidate in candidates:
        if (candidate / "leontief_atlas_priors.json").is_file() and (
            candidate / "dual_graph_state.json"
        ).is_file():
            return candidate
    return candidates[0]


LIVE_SNAPSHOT_DIR = _resolve_live_snapshot_dir()
LIVE_PRIORS_JSON = LIVE_SNAPSHOT_DIR / "leontief_atlas_priors.json"
LIVE_DUAL_GRAPH_JSON = LIVE_SNAPSHOT_DIR / "dual_graph_state.json"
LIVE_SNAPSHOT_AVAILABLE = LIVE_PRIORS_JSON.is_file() and LIVE_DUAL_GRAPH_JSON.is_file()

real_snapshot = pytest.mark.skipif(
    not LIVE_SNAPSHOT_AVAILABLE,
    reason=f"live read-only snapshot not present: {LIVE_SNAPSHOT_DIR}",
)

SYNTH_CHECKPOINT = 341905794
SYNTH_SNAPSHOT_SHA = "ab" * 32


# ---------------------------------------------------------------------------
# Real-format synthetic fixtures (unchanged from the previous regression)
# ---------------------------------------------------------------------------


def _write_synthetic_live_priors(target: Path) -> Path:
    """Write a minimal valid live Leontief Atlas priors envelope (synthetic)."""
    protocols = ("scallop", "navi-prime", "suilend")
    rows = []
    for index in range(9):
        proto = protocols[index % len(protocols)]
        prior = 0.05 + 0.01 * (index % 10)
        rows.append(
            {
                "doc_package_key": proto,
                "move_package_digest": "0x" + f"{index + 1:064x}",
                "module_fn": f"pool::swap_{index}",
                "stage_effort_x": 1.0 + 0.1 * index,
                "adjoint_y": 2.0 + 0.05 * index,
                "bounded_e1_prior": prior,
                "e1_prior_bonus": prior,
                "spectral_radius_hat": 0.5,
                "kappa_cond": 2.0,
                "condition_number": 2.0,
                "checkpoint_seq": SYNTH_CHECKPOINT,
                "truncated": False,
                "describes_code_at_cp": SYNTH_CHECKPOINT,
                "protocol_slug": proto,
                "target_key": f"{proto}::pool::swap_{index}",
            }
        )
    envelope = {
        "schema_version": 1,
        "snapshot_sha256": SYNTH_SNAPSHOT_SHA,
        "checkpoint_seq": SYNTH_CHECKPOINT,
        "priors": rows,
    }
    target.write_text(json.dumps(envelope), encoding="utf-8")
    return target


def _write_synthetic_dual_graph_state(target: Path) -> Path:
    """Write a small DualGraph state snapshot in the REAL live format (synthetic)."""
    state = {
        "protocol_nodes": {
            "Scallop::pool::swap": {
                "id": "Scallop::pool::swap",
                "label": "FunctionNode",
                "graph_plane": "PROTOCOL_GRAPH",
                "assertion_status": "Extracted",
                "source_ref": "kuzu_l2_shm_v2",
                "properties": {"module": "pool", "function": "swap", "protocol": "Scallop"},
            }
        },
        "execution_nodes": {
            "EXEC::Revela_Decompiler::Scallop::pool::swap": {
                "id": "EXEC::Revela_Decompiler::Scallop::pool::swap",
                "label": "FrameworkExecutionNode",
                "graph_plane": "EXECUTION_GRAPH",
                "assertion_status": "Tested",
                "source_ref": "Revela_Decompiler",
                "properties": {
                    "arm": "Revela_Decompiler",
                    "module": "pool",
                    "function": "swap",
                    "protocol": "Scallop",
                },
            }
        },
        "protocol_edges": [
            {
                "id": "edge_entry_1",
                "source_id": "Scallop::pool",
                "target_id": "Scallop::pool::swap",
                "relation": "HAS_ENTRYPOINT",
                "assertion_status": "Extracted",
                "created_at": 0,
            },
            {
                "id": "edge_w_1",
                "source_id": "Scallop::pool::swap",
                "target_id": "W1_UNCHECKED_SHARED_OBJECT:W1",
                "relation": "KUZU_W_SIGNAL",
                "assertion_status": "Extracted",
                "created_at": 0,
            },
            {
                "id": "edge_w_2",
                "source_id": "Scallop::math::round",
                "target_id": "W7_PRECISION_ARITHMETIC:W7",
                "relation": "KUZU_W_SIGNAL",
                "assertion_status": "Extracted",
                "created_at": 0,
            },
            {
                "id": "edge_calls_1",
                "source_id": "Scallop::pool::swap",
                "target_id": "accrue_interest,TARGETS->Scallop",
                "relation": "KUZU_CALLS",
                "assertion_status": "Extracted",
                "created_at": 0,
            },
            {
                "id": "edge_compound_1",
                "source_id": "Scallop::pool::swap",
                "target_id": "CHECKS_SENDER,GUARDS,WRITES_SHARED",
                "relation": "KUZU_CHECKS_SENDER,GUARDS,WRITES_SHARED",
                "assertion_status": "Extracted",
                "created_at": 0,
            },
        ],
        "execution_edges": [
            {
                "id": "exec_cov_1",
                "source_id": "EXEC::Revela_Decompiler::Scallop::pool::swap",
                "target_id": "Scallop::pool::swap",
                "relation": "COVERAGE_FRONTIER_EXTENDED_ON",
                "assertion_status": "Tested",
                "created_at": 1797289151,
            },
            {
                "id": "steer_1",
                "source_id": "Scallop::pool::swap",
                "target_id": "NAVI_Prime",
                "relation": "COUPLED_PARTNER_STEER",
                "assertion_status": "Tested",
                "created_at": 1797293077,
            },
            {
                "id": "steer_2",
                "source_id": "Scallop::pool::swap",
                "target_id": "Scallop",
                "relation": "COUPLED_PARTNER_STEER",
                "assertion_status": "Tested",
                "created_at": 1797293077,
            },
        ],
    }
    target.write_text(json.dumps(state), encoding="utf-8")
    return target


def _write_dense_complete_dual_graph_state(target: Path, node_count: int = 15) -> Path:
    """Complete directed graph of FunctionNodes: uniform 0.1 violates Guard 1."""
    node_ids = [f"ProtoA::mod::fn_{index:02d}" for index in range(node_count)]
    nodes = {}
    for node_id in node_ids:
        nodes[node_id] = {
            "id": node_id,
            "label": "FunctionNode",
            "graph_plane": "PROTOCOL_GRAPH",
            "assertion_status": "Extracted",
            "source_ref": "kuzu_l2_shm_v2",
            "properties": {
                "module": "mod",
                "function": node_id.split("::")[-1],
                "protocol": "ProtoA",
            },
        }
    edges = []
    edge_index = 0
    for source in node_ids:
        for sink in node_ids:
            if source == sink:
                continue
            edge_index += 1
            edges.append(
                {
                    "id": f"edge_dense_{edge_index}",
                    "source_id": source,
                    "target_id": sink,
                    "relation": "KUZU_CALLS",
                    "assertion_status": "Extracted",
                    "created_at": 0,
                }
            )
    exec_id = "EXEC::Revela_Decompiler::ProtoA::mod::fn_00"
    state = {
        "protocol_nodes": nodes,
        "execution_nodes": {
            exec_id: {
                "id": exec_id,
                "label": "FrameworkExecutionNode",
                "graph_plane": "EXECUTION_GRAPH",
                "assertion_status": "Tested",
                "source_ref": "Revela_Decompiler",
                "properties": {"arm": "Revela_Decompiler", "protocol": "ProtoA"},
            }
        },
        "protocol_edges": edges,
        "execution_edges": [
            {
                "id": "exec_cov_dense",
                "source_id": exec_id,
                "target_id": node_ids[0],
                "relation": "COVERAGE_FRONTIER_EXTENDED_ON",
                "assertion_status": "Tested",
                "created_at": 1797289151,
            }
        ],
    }
    target.write_text(json.dumps(state), encoding="utf-8")
    return target


def _valid_prior_row(
    doc_key: str, module_fn: str, *, prior: float = 0.10, digest: str = "0x" + "11" * 32
) -> dict:
    """Minimal prior row that passes every queue guard (synthetic)."""
    return {
        "doc_package_key": doc_key,
        "module_fn": module_fn,
        "move_package_digest": digest,
        "bounded_e1_prior": prior,
        "e1_prior_bonus": prior,
        "stage_effort_x": 1.0,
        "adjoint_y": 1.0,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "condition_number": 2.0,
        "checkpoint_seq": SYNTH_CHECKPOINT,
        "describes_code_at_cp": SYNTH_CHECKPOINT,
        "truncated": False,
        "protocol_slug": doc_key,
        "target_key": f"{doc_key}::{module_fn}",
    }


def _synth_generation() -> dict:
    return {"snapshot_sha256": SYNTH_SNAPSHOT_SHA, "checkpoint_seq": SYNTH_CHECKPOINT}


# ---------------------------------------------------------------------------
# STRICT SQLite WAL bus helpers (shared PKG-148 CR3 contract)
# ---------------------------------------------------------------------------


def _bus(ipc_dir: Path) -> Path:
    return Path(ipc_dir) / BUS_FILENAME


def _open_bus_ro(bus_path: Path) -> sqlite3.Connection:
    """Read-only contract connection: mode=ro, query_only, trusted_schema=OFF, foreign_keys=ON."""
    uri = Path(bus_path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=10.0)
    con.execute("PRAGMA query_only=ON")
    con.execute("PRAGMA trusted_schema=OFF")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _bus_rows(bus_path: Path, sql: str, params: tuple = ()) -> list:
    con = _open_bus_ro(bus_path)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def _bus_one(bus_path: Path, sql: str, params: tuple = ()):
    return _bus_rows(bus_path, sql, params)[0][0]


def _open_bus_rw(bus_path: Path) -> sqlite3.Connection:
    # autocommit (isolation_level=None): statement-level failures leave no
    # open transaction and successful statements persist immediately.
    con = sqlite3.connect(str(bus_path), timeout=10.0, isolation_level=None)
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _generation_kwargs(**overrides) -> dict:
    kwargs = dict(
        status="SUCCESS",
        # PKG-148 CR4: SUCCESS generations bind generation_id EXACTLY as the
        # envelope snapshot_sha256 (64 hex); the writer rejects synthetic ids.
        generation_id=SYNTH_SNAPSHOT_SHA,
        reward_policy="zero",
        gamma=0.95,
        exploration_reserve_ratio=0.15,
        checkpoint_seq=SYNTH_CHECKPOINT,
        primal_rel_l1=1e-12,
        primal_rel_linf=1e-12,
        adjoint_rel_l1=1e-12,
        adjoint_rel_linf=1e-12,
        receipts_verified=1,
        effect_sequences_differ=1,
        effect_improved_boosted_targets=1,
        effect_boosted_target_count=1,
        effect_mean_boosted_rank_delta=1.0,
        effect_exploitation_selections=1,
        effect_distinct_exploitation_targets=1,
        source_priors_sha256="ab" * 32,
        source_edges_sha256="cd" * 32,
        assignments=[
            {
                "rank": 1,
                "step": 1,
                "target_key": "scallop::pool::swap",
                "is_exploration": 1,
                "channel": "head",
            },
            {
                "rank": 2,
                "step": 2,
                "target_key": "navi-prime::lending::deposit",
                "is_exploration": 0,
                "channel": "exploitation",
            },
        ],
        receipts=[
            {
                "reader_id": "pkg148-test-reader",
                "total_steps": 2,
                "exploration_pulls": 1,
                "verified": 1,
            }
        ],
    )
    kwargs.update(overrides)
    return kwargs


def _write_generation(bus: Path, **overrides) -> dict:
    return write_leontief_ucb1_generation_bus(bus, **_generation_kwargs(**overrides))


def _expected_consumer_keys(report: dict) -> list:
    """Independent reimplementation of the bounded consumer window (<= 24 keys)."""
    seen: set[str] = set()
    keys: list[str] = []
    for window in (
        report["assignments_head"][:12],
        report["assignments_exploitation_head"][:12],
    ):
        for assignment in window:
            key = str(assignment["target_key"]).strip()
            if not key or key.lower() in seen:
                continue
            seen.add(key.lower())
            keys.append(key)
            if len(keys) >= rl.LEONTIEF_UCB1_MAX_LIVE_CANDIDATES:
                return keys
    return keys


def _assert_bus_schema_contract(bus: Path) -> None:
    """Assert the shared STRICT-SQLite-WAL schema contract on a written bus."""
    con = _open_bus_ro(bus)
    try:
        assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        sqls = {
            row[0]: row[1]
            for row in con.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='table'"
                " AND name LIKE 'leontief_ucb1_%'"
            )
        }
    finally:
        con.close()
    assert set(sqls) == {
        "leontief_ucb1_generation",
        "leontief_ucb1_assignment",
        "leontief_ucb1_receipt",
    }
    for name, sql in sqls.items():
        assert sql is not None, f"{name} must exist"
        assert sql.rstrip().endswith("STRICT"), f"{name} must be STRICT"
    generation_sql = sqls["leontief_ucb1_generation"]
    assert "UNIQUE(write_seq)" in generation_sql
    assert "CHECK(status IN ('SUCCESS','ERROR','SKIPPED_LIVE_INPUTS_MISSING'))" in generation_sql
    assert "CHECK(receipts_verified IN (0,1))" in generation_sql
    assert "CHECK(effect_sequences_differ IN (0,1))" in generation_sql
    assert "ON DELETE CASCADE" in sqls["leontief_ucb1_assignment"]
    assert "CHECK(is_exploration IN (0,1))" in sqls["leontief_ucb1_assignment"]
    assert "CHECK(channel IN ('head','exploitation'))" in sqls["leontief_ucb1_assignment"]
    assert "ON DELETE CASCADE" in sqls["leontief_ucb1_receipt"]
    assert "CHECK(verified IN (0,1))" in sqls["leontief_ucb1_receipt"]
    for table, columns in (
        ("leontief_ucb1_generation", GENERATION_COLUMNS),
        ("leontief_ucb1_assignment", ASSIGNMENT_COLUMNS),
        ("leontief_ucb1_receipt", RECEIPT_COLUMNS),
    ):
        info = _bus_rows(bus, f"PRAGMA table_info({table})")
        assert [row[1] for row in info] == list(columns), f"{table} column order contract"
    assignment_pk = [
        row[1] for row in _bus_rows(bus, "PRAGMA table_info(leontief_ucb1_assignment)") if row[5] > 0
    ]
    receipt_pk = [
        row[1] for row in _bus_rows(bus, "PRAGMA table_info(leontief_ucb1_receipt)") if row[5] > 0
    ]
    assert assignment_pk == ["generation_id", "rank"]
    assert receipt_pk == ["generation_id", "reader_id"]


def _assert_bus_reader_consumes(bus: Path) -> dict:
    """Simulate the shared-contract reader gates on the bus (positive path)."""
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus)
    assert live is not None, "the newest generation must be consumable per the shared contract"
    assert live["target_keys"], "consumer requires at least one ranked target_key"
    assert len(live["target_keys"]) <= rl.LEONTIEF_UCB1_MAX_LIVE_CANDIDATES
    assert [a["rank"] for a in live["assignments"]] == list(
        range(1, len(live["assignments"]) + 1)
    )
    assert live["receipts"]
    assert all(receipt["verified"] == 1 for receipt in live["receipts"])
    for value in live["residua"].values():
        assert value <= PKG148_RESIDUUM_TOLERANCE
    return live


def _assert_bus_reader_rejects(bus: Path) -> dict:
    """Newest generation must be a non-consumable error-class generation."""
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest is not None, "a fail-closed generation must exist in the bus"
    assert latest["status"] != "SUCCESS"
    assert int(latest["receipts_verified"]) == 0
    assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None
    assignment_count = _bus_one(
        bus,
        "SELECT COUNT(*) FROM leontief_ucb1_assignment WHERE generation_id = ?",
        (latest["generation_id"],),
    )
    assert assignment_count == 0, "error-class generations must carry no assignments"
    receipt_count = _bus_one(
        bus,
        "SELECT COUNT(*) FROM leontief_ucb1_receipt WHERE generation_id = ?",
        (latest["generation_id"],),
    )
    assert receipt_count == 0, "error-class generations must carry no receipts"
    return latest


# ---------------------------------------------------------------------------
# Live loader + contagion (unchanged scenarios from the previous regression)
# ---------------------------------------------------------------------------


def test_live_loader_parses_synthetic_real_format_and_classifies_endpoints(tmp_path):
    state_path = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    state = load_live_dual_graph_state(state_path)
    assert state["protocol_nodes_count"] == 1
    assert state["execution_nodes_count"] == 1
    assert state["protocol_edges_count"] == 5
    assert state["execution_edges_count"] == 3
    assert state["implicit_endpoint_count"] == 8
    assert len(state["nodes"]) == 2 + 8
    assert len(state["edges"]) == 8
    assert len(state["sha256"]) == 64
    assert state["bytes"] == state_path.stat().st_size

    nodes = state["nodes"]
    assert nodes["Scallop::pool::swap"]["label"] == "FunctionNode"
    assert nodes["Scallop::pool::swap"]["protocol"] == "Scallop"
    assert nodes["Scallop::pool::swap"]["implicit"] is False
    assert nodes["EXEC::Revela_Decompiler::Scallop::pool::swap"]["label"] == "FrameworkExecutionNode"
    assert nodes["Scallop::pool"]["label"] == "ModuleNode"
    assert nodes["Scallop::pool"]["implicit"] is True
    assert nodes["Scallop::math::round"]["label"] == "FunctionNode"
    assert nodes["Scallop::math::round"]["implicit"] is True
    assert nodes["W1_UNCHECKED_SHARED_OBJECT:W1"]["label"] == "WSignalNode"
    assert nodes["W7_PRECISION_ARITHMETIC:W7"]["label"] == "WSignalNode"
    assert nodes["W7_PRECISION_ARITHMETIC:W7"]["implicit"] is True
    assert nodes["accrue_interest,TARGETS->Scallop"]["label"] == "SinkNode"
    assert nodes["CHECKS_SENDER,GUARDS,WRITES_SHARED"]["label"] == "SinkNode"
    assert nodes["NAVI_Prime"]["label"] == "ProtocolNode"
    assert nodes["NAVI_Prime"]["protocol"] == "NAVI_Prime"
    assert nodes["Scallop"]["label"] == "ProtocolNode"
    assert nodes["Scallop"]["protocol"] == "Scallop"

    relations = state["relation_counts"]
    assert relations["KUZU_W_SIGNAL"] == 2
    assert relations["HAS_ENTRYPOINT"] == 1
    assert relations["KUZU_CALLS"] == 1
    assert relations["COVERAGE_FRONTIER_EXTENDED_ON"] == 1
    assert relations["COUPLED_PARTNER_STEER"] == 2
    assert "KUZU_CHECKS_SENDER,GUARDS,WRITES_SHARED" in relations
    assert sum(relations.values()) == 8


def test_live_loader_fail_closed(tmp_path):
    with pytest.raises(InputError, match="missing"):
        load_live_dual_graph_state(tmp_path / "no_such_snapshot.json")

    not_json = tmp_path / "not_json.json"
    not_json.write_text("[]", encoding="utf-8")
    with pytest.raises(InputError, match="JSON object"):
        load_live_dual_graph_state(not_json)

    empty_state = {
        "protocol_nodes": {},
        "execution_nodes": {},
        "protocol_edges": [],
        "execution_edges": [],
    }
    empty_path = tmp_path / "empty_state.json"
    empty_path.write_text(json.dumps(empty_state), encoding="utf-8")
    with pytest.raises(InputError, match="non-empty node map"):
        load_live_dual_graph_state(empty_path)

    good_nodes = {
        "protocol_nodes": {
            "a::b::c": {"label": "FunctionNode", "properties": {"protocol": "Scallop"}}
        },
        "execution_nodes": {
            "EXEC::F::Scallop::b::c": {"label": "FrameworkExecutionNode", "properties": {"protocol": "Scallop"}}
        },
    }
    empty_edges = dict(good_nodes, protocol_edges=[], execution_edges=[])
    empty_edges_path = tmp_path / "empty_edges.json"
    empty_edges_path.write_text(json.dumps(empty_edges), encoding="utf-8")
    with pytest.raises(InputError, match="non-empty edge list"):
        load_live_dual_graph_state(empty_edges_path)

    bad_edge = dict(
        good_nodes,
        protocol_edges=[{"source_id": "a::b::c", "target_id": "EXEC::F::Scallop::b::c"}],
        execution_edges=[],
    )
    bad_edge_path = tmp_path / "bad_edge.json"
    bad_edge_path.write_text(json.dumps(bad_edge), encoding="utf-8")
    with pytest.raises(InputError, match="relation"):
        load_live_dual_graph_state(bad_edge_path)


def test_live_contagion_guards_residuum_and_cascade_on_synthetic_state(tmp_path):
    state_path = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    state = load_live_dual_graph_state(state_path)
    contagion = solve_live_dual_graph_leontief_contagion(state)
    assert contagion["nodes"] == 10
    assert contagion["edges"] == 8
    assert contagion["spectral_radius"] < 1.0 - 1e-10
    assert contagion["condition_bound"] <= 1e12
    assert min(contagion["total_effort"].values()) >= -1e-9
    assert min(contagion["adjoint"].values()) >= -1e-9
    for field in ("primal_rel_l1", "primal_rel_linf", "adjoint_rel_l1", "adjoint_rel_linf"):
        assert contagion[field] <= PKG148_RESIDUUM_TOLERANCE
    assert contagion["positive_cascade_gains"] > 0
    efforts = [entry["total_effort"] for entry in contagion["top_k_cascade"]]
    assert efforts == sorted(efforts, reverse=True)
    assert contagion["direct_effort_rule"] == rl.LIVE_DIRECT_EFFORT_RULE
    assert contagion["adjoint_weight_rule"] == rl.LIVE_ADJOINT_WEIGHT_RULE
    assert contagion["edge_weighting"]["mode"] in ("uniform", "outdegree_normalized")
    top_protocols = {entry["protocol"] for entry in contagion["top_k_cascade"]}
    assert "Scallop" in top_protocols
    best_gain = max(contagion["cascade_gains"], key=lambda gain: gain["gain"])
    assert best_gain["after_cascade"] > best_gain["direct"]


def test_uniform_guard_violation_falls_back_to_outdegree_normalization(tmp_path):
    dense_path = _write_dense_complete_dual_graph_state(tmp_path / "dual_graph_state.json")
    state = load_live_dual_graph_state(dense_path)
    contagion = solve_live_dual_graph_leontief_contagion(state)
    weighting = contagion["edge_weighting"]
    assert weighting["mode"] == "outdegree_normalized"
    assert weighting["outdegree_normalization_applied"] is True
    assert "Guard 1" in weighting["uniform_guard_error"]
    assert "column-stochastic" in weighting["rationale"]
    assert "Perron" in weighting["rationale"]
    assert contagion["spectral_radius"] < 1.0 - 1e-10
    assert abs(contagion["spectral_radius"] - 0.85) <= 1e-3
    assert contagion["condition_bound"] <= 1e12
    for field in ("primal_rel_l1", "primal_rel_linf", "adjoint_rel_l1", "adjoint_rel_linf"):
        assert contagion[field] <= PKG148_RESIDUUM_TOLERANCE
    assert min(contagion["total_effort"].values()) >= -1e-9
    assert contagion["positive_cascade_gains"] > 0


# ---------------------------------------------------------------------------
# PKG-148 CR3: STRICT SQLite WAL bus contract (schema / atomicity / sequence)
# ---------------------------------------------------------------------------


def test_bus_schema_strict_wal_contract(tmp_path):
    bus = _bus(tmp_path / "ipc")
    written = _write_generation(bus)
    assert written["status"] == "SUCCESS"
    assert written["journal_mode"] == "wal"
    _assert_bus_schema_contract(bus)

    con = _open_bus_rw(bus)
    try:
        # STRICT typing: a TEXT value in the INTEGER write_seq column is rejected.
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_generation ("
                + ",".join(GENERATION_COLUMNS)
                + ") VALUES ("
                + ",".join("?" * len(GENERATION_COLUMNS))
                + ")",
                _direct_generation_values(write_seq="not-an-int"),
            )
        # CHECK(status IN (...)): an unknown status is rejected.
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_generation ("
                + ",".join(GENERATION_COLUMNS)
                + ") VALUES ("
                + ",".join("?" * len(GENERATION_COLUMNS))
                + ")",
                _direct_generation_values(status="BOGUS"),
            )
        # CHECK(receipts_verified IN (0,1))
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_generation ("
                + ",".join(GENERATION_COLUMNS)
                + ") VALUES ("
                + ",".join("?" * len(GENERATION_COLUMNS))
                + ")",
                _direct_generation_values(receipts_verified=2),
            )
        # CHECK(effect_sequences_differ IN (0,1))
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_generation ("
                + ",".join(GENERATION_COLUMNS)
                + ") VALUES ("
                + ",".join("?" * len(GENERATION_COLUMNS))
                + ")",
                _direct_generation_values(effect_sequences_differ=2),
            )
        # CHECK(channel IN ('head','exploitation'))
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_assignment"
                " (generation_id, rank, step, target_key, is_exploration, channel)"
                " VALUES (?,?,?,?,?,?)",
                (written["generation_id"], 3, 3, "a::b", 0, "other"),
            )
        # CHECK(is_exploration IN (0,1))
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_assignment"
                " (generation_id, rank, step, target_key, is_exploration, channel)"
                " VALUES (?,?,?,?,?,?)",
                (written["generation_id"], 3, 3, "a::b", 2, "head"),
            )
        # CHECK(verified IN (0,1))
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_receipt"
                " (generation_id, reader_id, total_steps, exploration_pulls, verified)"
                " VALUES (?,?,?,?,?)",
                (written["generation_id"], "bad-receipt", 1, 0, 2),
            )
        # UNIQUE(write_seq)
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_generation ("
                + ",".join(GENERATION_COLUMNS)
                + ") VALUES ("
                + ",".join("?" * len(GENERATION_COLUMNS))
                + ")",
                _direct_generation_values(write_seq=written["write_seq"]),
            )
        # PK(generation_id, rank)
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_assignment"
                " (generation_id, rank, step, target_key, is_exploration, channel)"
                " VALUES (?,?,?,?,?,?)",
                (written["generation_id"], 1, 1, "dup::rank", 0, "head"),
            )
        # PK(generation_id, reader_id)
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_receipt"
                " (generation_id, reader_id, total_steps, exploration_pulls, verified)"
                " VALUES (?,?,?,?,?)",
                (written["generation_id"], "pkg148-test-reader", 2, 1, 1),
            )
        # FK(generation_id) REFERENCES leontief_ucb1_generation
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO leontief_ucb1_assignment"
                " (generation_id, rank, step, target_key, is_exploration, channel)"
                " VALUES (?,?,?,?,?,?)",
                ("unknown-generation", 1, 1, "orphan::target", 0, "head"),
            )
        # ON DELETE CASCADE: deleting the generation removes its assignments
        # and receipts (foreign_keys=ON on this connection).
        con.execute(
            "DELETE FROM leontief_ucb1_generation WHERE generation_id = ?",
            (written["generation_id"],),
        )
    finally:
        con.close()
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_assignment") == 0
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_receipt") == 0
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_generation") == 0


def _direct_generation_values(**overrides) -> tuple:
    values = {
        "generation_id": "direct-gen",
        "write_seq": 900001,
        "checkpoint_seq": 1,
        "status": "SUCCESS",
        "reward_policy": "zero",
        "gamma": 0.95,
        "exploration_reserve_ratio": 0.15,
        "primal_rel_l1": 1e-12,
        "primal_rel_linf": 1e-12,
        "adjoint_rel_l1": 1e-12,
        "adjoint_rel_linf": 1e-12,
        "receipts_verified": 1,
        "effect_sequences_differ": 1,
        "effect_improved_boosted_targets": 1,
        "effect_boosted_target_count": 1,
        "effect_mean_boosted_rank_delta": 1.0,
        "effect_exploitation_selections": 1,
        "effect_distinct_exploitation_targets": 1,
        "source_priors_sha256": "ab" * 32,
        "source_edges_sha256": "cd" * 32,
        "updated_at": "2026-12-24T00:00:00+00:00",
        "schema_version": 1,
    }
    values.update(overrides)
    return tuple(values[column] for column in GENERATION_COLUMNS)


def test_writer_single_transaction_rollback_leaves_no_partial_generation(tmp_path):
    """Schema init + generation + assignments + receipts are ONE transaction.

    A receipt PK violation mid-transaction (duplicate reader_id, detected by
    the DB itself after the generation and assignment inserts) must roll
    back the WHOLE generation: no partial state, and the next committed
    write reuses the rolled-back write_seq (monotonic without gaps).
    """
    bus = _bus(tmp_path / "ipc")
    first = _write_generation(bus)
    assert first["write_seq"] == 1

    with pytest.raises(sqlite3.IntegrityError):
        _write_generation(
            bus,
            receipts=[
                {"reader_id": "dup-reader", "total_steps": 1, "exploration_pulls": 1, "verified": 1},
                {"reader_id": "dup-reader", "total_steps": 2, "exploration_pulls": 1, "verified": 1},
            ],
        )

    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_generation") == 1
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_assignment") == 2
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_receipt") == 1
    assert _bus_one(bus, "SELECT MAX(write_seq) FROM leontief_ucb1_generation") == 1

    second = _write_generation(
        # CR4 migration: a second SUCCESS needs its own 64-hex generation
        # identity (the writer rejects synthetic ids fail-closed).
        bus, assignments=_generation_kwargs()["assignments"], generation_id="cd" * 32
    )
    assert second["write_seq"] == 2
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_generation") == 2


def test_write_seq_monotonic_newest_supersedes_old_success(tmp_path):
    """write_seq is strictly monotonic; only the NEWEST generation is consumed."""
    bus = _bus(tmp_path / "ipc")
    first = _write_generation(bus)
    second = _write_generation(bus, generation_id="ef" * 32)
    assert second["write_seq"] == first["write_seq"] + 1
    seqs = [row[0] for row in _bus_rows(bus, "SELECT write_seq FROM leontief_ucb1_generation ORDER BY write_seq")]
    assert seqs == sorted(set(seqs)) and len(seqs) == 2

    live = _assert_bus_reader_consumes(bus)
    assert live["write_seq"] == second["write_seq"]
    assert live["generation_id"] == second["generation_id"]

    error_gen = write_leontief_ucb1_fail_closed_generation(bus, error="planner failed")
    assert error_gen["write_seq"] == second["write_seq"] + 1
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"

    skipped = write_leontief_ucb1_fail_closed_generation(
        bus, error="live inputs missing", status="SKIPPED_LIVE_INPUTS_MISSING"
    )
    assert skipped["write_seq"] == error_gen["write_seq"] + 1
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    assert rl.read_leontief_ucb1_bus_latest_generation(bus)["write_seq"] == skipped["write_seq"]


def test_reader_contract_gates(tmp_path):
    """Every shared-contract reader gate rejects a violating newest generation."""
    bus = _bus(tmp_path / "ipc")
    _write_generation(bus)
    _assert_bus_reader_consumes(bus)

    violations = [
        dict(status="ERROR", receipts_verified=0, assignments=[], receipts=[]),
        dict(reward_policy="demo_top_cascade"),
        dict(gamma=0.90),
        dict(exploration_reserve_ratio=0.20),
        dict(primal_rel_l1=1e-6),
        dict(adjoint_rel_linf=1e-6),
    ]
    for overrides in violations:
        _write_generation(bus, **overrides)
        assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None, (
            f"reader must reject the newest generation for {overrides}"
        )

    # recovery: a fresh valid generation is consumable again
    _write_generation(bus)
    _assert_bus_reader_consumes(bus)


# ---------------------------------------------------------------------------
# PKG-148 CR4 contract closure: generation_id == envelope snapshot_sha256,
# pinned receipt end steps, and the Rust-mirrored CR4 reader gate matrix
# ---------------------------------------------------------------------------


def test_success_generation_binds_envelope_snapshot_sha_not_synthetic_id(tmp_path):
    """CR4 point 1: the live planner's SUCCESS generation carries
    generation_id EXACTLY as the envelope snapshot_sha256 (64 hex), never a
    synthetic pkg148-cp<cp>-ws<seq> id; source_priors_sha256 stays the
    SEPARATE source export FILE hash, and the expected-generation-bound
    reader (the rust_controller consumer view) consumes the plan."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    bus = _bus(tmp_path / "ipc")

    report = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert report["status"] == "SUCCESS"

    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS"
    assert latest["generation_id"] == SYNTH_SNAPSHOT_SHA
    assert len(latest["generation_id"]) == 64
    assert not latest["generation_id"].startswith("pkg148-cp")
    # source_priors_sha256 remains the separate FILE hash (never the identity)
    assert latest["source_priors_sha256"] == hashlib.sha256(priors.read_bytes()).hexdigest()
    assert latest["source_priors_sha256"] != latest["generation_id"]

    # the previously confirmed gap: the Rust CR4 reader binds via
    # generation_id == snapshot_sha256 - the bound Python mirror consumes it
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=_synth_generation()
    )
    assert live is not None
    assert live["generation_id"] == SYNTH_SNAPSHOT_SHA
    assert live["target_keys"] == _expected_consumer_keys(report)


def test_static_success_generation_also_binds_envelope_snapshot_sha(tmp_path):
    """CR4 point 1 on the static (test-default) planner: the same 64-hex
    envelope snapshot_sha256 identity is published and consumable bound."""
    bus = _bus(tmp_path / "ipc")
    report = plan_next_audit_assignments(ROOT, bus_path=bus)
    assert report["status"] == "SUCCESS"

    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    snapshot = report["inputs"]["generation"]["snapshot_sha256"]
    assert len(snapshot) == 64
    assert latest["generation_id"] == snapshot
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=report["inputs"]["generation"]
    )
    assert live is not None
    assert live["target_keys"] == _expected_consumer_keys(report)


def test_writer_generation_id_contract_success_vs_error_class(tmp_path):
    """CR4 point 1 writer contract: SUCCESS REQUIRES the explicit 64-hex
    envelope snapshot_sha256 as generation_id (fail-closed otherwise, before
    any bus state is created); ERROR/SKIPPED keep the synthetic
    non-attributable pkg148-cp<cp>-ws<seq> ids and block an older SUCCESS
    through the globally-newest-write_seq gate - bound AND unbound."""
    bus = _bus(tmp_path / "ipc")

    with pytest.raises(InputError, match="snapshot_sha256"):
        write_leontief_ucb1_generation_bus(bus, **_generation_kwargs(generation_id=None))
    with pytest.raises(InputError, match="64-hex"):
        write_leontief_ucb1_generation_bus(
            bus, **_generation_kwargs(generation_id="pkg148-cp1-ws00000001")
        )
    assert not bus.exists()  # rejected fail-closed before any write

    ok = _write_generation(bus)
    assert ok["generation_id"] == SYNTH_SNAPSHOT_SHA
    _assert_bus_reader_consumes(bus)

    for status in ("ERROR", "SKIPPED_LIVE_INPUTS_MISSING"):
        blocked = write_leontief_ucb1_fail_closed_generation(
            bus, error=f"{status} proof", status=status
        )
        # synthetic non-attributable id is explicitly allowed to stay
        assert re.fullmatch(r"pkg148-cp\d+-ws\d{8}", blocked["generation_id"])
        latest = _assert_bus_reader_rejects(bus)
        assert latest["status"] == status
        assert latest["generation_id"] == blocked["generation_id"]
        # CR4-1: without 64-hex attribution the newest error-class row blocks
        # the older SUCCESS even when the reader binds the expected generation
        assert (
            rl.load_verified_leontief_ucb1_next_assignments_from_bus(
                bus, expected_generation=_synth_generation()
            )
            is None
        )
        # recovery: the same generation re-publishes under a fresh write_seq
        ok = _write_generation(bus)
        assert ok["generation_id"] == SYNTH_SNAPSHOT_SHA
        _assert_bus_reader_consumes(bus)


def test_same_generation_replan_replaces_previous_row_under_fresh_write_seq(tmp_path):
    """generation_id is the PRIMARY KEY: a same-generation re-plan REPLACES
    the previous row (and, via ON DELETE CASCADE, its assignments/receipts)
    under a fresh monotonic write_seq - exactly the Rust CR4 contract. An
    attributable ERROR re-plan of the expected generation closes the reader;
    the SUCCESS re-publish is the consumable newest row again."""
    bus = _bus(tmp_path / "ipc")
    first = _write_generation(bus)
    assert first["write_seq"] == 1

    second = _write_generation(bus)  # same generation identity re-publish
    assert second["write_seq"] == 2
    assert second["generation_id"] == first["generation_id"] == SYNTH_SNAPSHOT_SHA
    rows = _bus_rows(bus, "SELECT write_seq, status FROM leontief_ucb1_generation")
    assert rows == [(2, "SUCCESS")]  # the ws=1 row was replaced, not duplicated
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_assignment") == 2
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_receipt") == 1
    live = _assert_bus_reader_consumes(bus)
    assert live["write_seq"] == 2

    # an attributable ERROR re-plan of the EXACT expected generation replaces
    # the SUCCESS row and closes the reader (mirrors the Rust CR4 test)
    replan = _write_generation(
        bus, status="ERROR", receipts_verified=0, assignments=[], receipts=[]
    )
    assert replan["generation_id"] == SYNTH_SNAPSHOT_SHA
    assert replan["write_seq"] == 3
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus, expected_generation=_synth_generation()
        )
        is None
    )
    # the SUCCESS re-publish of the same generation is consumable again
    final = _write_generation(bus)
    assert final["write_seq"] == 4
    live = _assert_bus_reader_consumes(bus)
    assert live["write_seq"] == 4
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus, expected_generation=_synth_generation()
        )
        is not None
    )


def test_issue_reader_receipt_pins_delayed_batch_to_its_own_end_step():
    """CR4 point 2 (mirrors the Rust queue contract): a DELAYED receipt for
    batch A - issued only after batch B has already been selected - maps onto
    exactly A's end step when it pins consumed_end_step; without the pin
    (None, backward compatible) it carries the CURRENT total_steps, is
    mis-mapped onto B's selections and fails verification fail-closed."""
    rows = [_valid_prior_row("scallop", f"pool::swap_{index}") for index in range(4)]
    queue = DiscountedUcb1AuditQueue(rows, generation=_synth_generation())

    half = 3
    while queue.total_steps < half:
        queue.select_next_with_reason()
    batch_a = list(queue.consumed_order)
    exploration_a = sum(queue.exploration_history)
    end_a = queue.total_steps

    while queue.total_steps < 2 * half:
        queue.select_next_with_reason()
    batch_b = queue.consumed_order[half:]
    exploration_b = sum(queue.exploration_history[half:])
    end_b = queue.total_steps

    # delayed receipt A (B is already selected): the pin maps A onto its OWN
    # end step, so verification passes exactly like in Rust
    receipt_a = queue.issue_reader_receipt(
        "reader-a", batch_a, exploration_a, consumed_end_step=end_a
    )
    assert receipt_a["total_steps"] == end_a
    receipt_b = queue.issue_reader_receipt(
        "reader-b", batch_b, exploration_b, consumed_end_step=end_b
    )
    assert receipt_b["total_steps"] == end_b
    queue.verify_reader_receipts([receipt_b, receipt_a])  # order-independent

    # without the pin the delayed receipt A carries the CURRENT total_steps
    # (end_b) and is mis-mapped onto B's selection steps: fail-closed
    unpinned_a = queue.issue_reader_receipt("reader-a2", batch_a, exploration_a)
    assert unpinned_a["total_steps"] == end_b
    with pytest.raises(InputError, match="missing_receipt_coverage"):
        queue.verify_reader_receipts([unpinned_a])

    # fail-closed: the captured end step cannot cover the consumed batch ...
    with pytest.raises(InputError, match="cannot cover"):
        queue.issue_reader_receipt("reader-x", batch_a, exploration_a, consumed_end_step=2)
    # ... or lies beyond the queue's completed steps
    with pytest.raises(InputError, match="exceeds completed queue steps"):
        queue.issue_reader_receipt(
            "reader-x", batch_a, exploration_a, consumed_end_step=end_b + 1
        )


def test_both_production_planners_pin_their_captured_receipt_end_steps(
    tmp_path, monkeypatch
):
    """CR4 point 2: BOTH production calls in the planner pass the captured
    receipt_end (consumed_end_step) explicitly - proven via a recording
    wrapper - and the published bus receipts carry exactly those pinned end
    steps."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")

    real_issue = DiscountedUcb1AuditQueue.issue_reader_receipt
    recorded: list[dict] = []

    def recording_issue(self, reader_id, consumed, exploration, consumed_end_step=None):
        recorded.append({"reader_id": reader_id, "consumed_end_step": consumed_end_step})
        return real_issue(self, reader_id, consumed, exploration, consumed_end_step)

    monkeypatch.setattr(DiscountedUcb1AuditQueue, "issue_reader_receipt", recording_issue)

    # production call 1: the LIVE planner (the daemon's production path)
    report = plan_next_audit_assignments(
        repo_root=ROOT,
        priors_path=priors,
        dual_graph_state_path=dg,
        bus_path=_bus(tmp_path / "ipc_live"),
    )
    assert report["status"] == "SUCCESS"
    total = report["queue"]["total_steps"]
    assert recorded == [
        {"reader_id": "pkg148-live-planner-a", "consumed_end_step": total // 2},
        {"reader_id": "pkg148-live-planner-b", "consumed_end_step": total},
    ]

    # production call 2: the STATIC planner (test-default export path)
    recorded.clear()
    static_report = plan_next_audit_assignments(ROOT, bus_path=_bus(tmp_path / "ipc_static"))
    assert static_report["status"] == "SUCCESS"
    static_total = static_report["queue"]["total_steps"]
    assert recorded == [
        {"reader_id": "pkg148-planner-a", "consumed_end_step": static_total // 2},
        {"reader_id": "pkg148-planner-b", "consumed_end_step": static_total},
    ]

    # the published bus receipts carry exactly the pinned end steps
    live_map = {
        row[0]: row[1]
        for row in _bus_rows(
            _bus(tmp_path / "ipc_live"), "SELECT reader_id, total_steps FROM leontief_ucb1_receipt"
        )
    }
    assert live_map == {
        "pkg148-live-planner-a": total // 2,
        "pkg148-live-planner-b": total,
    }
    static_map = {
        row[0]: row[1]
        for row in _bus_rows(
            _bus(tmp_path / "ipc_static"),
            "SELECT reader_id, total_steps FROM leontief_ucb1_receipt",
        )
    }
    assert static_map == {
        "pkg148-planner-a": static_total // 2,
        "pkg148-planner-b": static_total,
    }


def test_reader_cr4_gate_matrix_mirrors_rust(tmp_path):
    """CR4 point 3 (exact Rust mirror): the reader queries the GLOBALLY
    newest write_seq FIRST; a newest ERROR/SKIPPED without 64-hex attribution
    blocks every older SUCCESS; a newest row of a DIFFERENT attributable
    generation neither steers nor blocks (fallback to the newest row of the
    expected generation_id + checkpoint, never via source_priors_sha256);
    the 240s TTL stays."""
    bus = _bus(tmp_path / "ipc")
    expected = _synth_generation()
    other_sha = "cd" * 32

    ok = _write_generation(bus)  # generation_id == SYNTH_SNAPSHOT_SHA, ws 1
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert live is not None and live["generation_id"] == SYNTH_SNAPSHOT_SHA

    # (1) a newest SUCCESS of a DIFFERENT attributable generation neither
    # steers nor blocks: the expected generation's own plan stays consumable
    other = _write_generation(bus, generation_id=other_sha)
    assert other["write_seq"] == 2
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert live is not None
    assert live["generation_id"] == SYNTH_SNAPSHOT_SHA
    assert live["write_seq"] == ok["write_seq"]
    assert live["target_keys"]

    # (2) a newest attributable ERROR/SKIPPED of a DIFFERENT generation does
    # not block either (positive attribution to another generation)
    for status in ("ERROR", "SKIPPED_LIVE_INPUTS_MISSING"):
        _write_generation(
            bus,
            generation_id=other_sha,
            status=status,
            receipts_verified=0,
            assignments=[],
            receipts=[],
        )
        live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus, expected_generation=expected
        )
        assert live is not None, f"an attributable {status} of another generation must not block"
        assert live["generation_id"] == SYNTH_SNAPSHOT_SHA
        assert live["write_seq"] == ok["write_seq"]

    # (3) a newest ERROR/SKIPPED WITHOUT 64-hex attribution (the fail-closed
    # writers' synthetic ids) blocks every older SUCCESS - it may be a re-plan
    # of the EXACT expected generation whose identity was lost
    for status in ("ERROR", "SKIPPED_LIVE_INPUTS_MISSING"):
        synthetic = write_leontief_ucb1_fail_closed_generation(
            bus, error=f"synthetic {status}", status=status
        )
        assert re.fullmatch(r"pkg148-cp\d+-ws\d{8}", synthetic["generation_id"])
        assert (
            rl.load_verified_leontief_ucb1_next_assignments_from_bus(
                bus, expected_generation=expected
            )
            is None
        ), f"a newest synthetic {status} must block the older SUCCESS"

    # recovery: the expected generation re-publishes and is consumable again
    fresh = _write_generation(bus)
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert live is not None and live["write_seq"] == fresh["write_seq"]

    # (4) the fallback binds via generation_id, NEVER via
    # source_priors_sha256: a foreign row whose source_priors_sha256 EQUALS
    # the expected snapshot stays foreign
    bus2 = _bus(tmp_path / "ipc2")
    _write_generation(bus2, generation_id=other_sha, source_priors_sha256=SYNTH_SNAPSHOT_SHA)
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus2, expected_generation=expected
        )
        is None
    )

    # (5) a different checkpoint only (same 64-hex generation_id) is stale
    bus3 = _bus(tmp_path / "ipc3")
    _write_generation(bus3, checkpoint_seq=SYNTH_CHECKPOINT + 1)
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus3, expected_generation=expected
        )
        is None
    )

    # (6) the 240s TTL stays in bound mode: an expired expected SUCCESS is
    # rejected fail-closed, a larger explicit window re-enables it
    bus4 = _bus(tmp_path / "ipc4")
    written = _write_generation(bus4)
    expired_at = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
    con = _open_bus_rw(bus4)
    try:
        con.execute(
            "UPDATE leontief_ucb1_generation SET updated_at = ? WHERE write_seq = ?",
            (expired_at, written["write_seq"]),
        )
    finally:
        con.close()
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus4, expected_generation=expected
        )
        is None
    )
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus4, expected_generation=expected, max_age_seconds=3600.0
        )
        is not None
    )


# ---------------------------------------------------------------------------
# PKG-148 CR5: reader WAL snapshot + fallback error lock (Fehlersperre)
# ---------------------------------------------------------------------------


class _InterleavedDemoReplanReaderCon:
    """Read-contract proxy: commits a demo re-plan BETWEEN the reader's
    generation queries and its assignment query (through its own independent
    writer connection, exactly like a concurrent planner would), then
    forwards every query to the real read-only connection."""

    def __init__(self, real_con, replan):
        self._con = real_con
        self._replan = replan
        self._fired = False
        self.in_transaction_at_assignment_query = None

    def execute(self, sql, params=()):
        if not self._fired and "FROM leontief_ucb1_assignment" in sql:
            self._fired = True
            self.in_transaction_at_assignment_query = bool(self._con.in_transaction)
            self._replan()
        return self._con.execute(sql, params)

    def close(self):
        self._con.close()


def test_reader_reads_one_wal_snapshot_demo_replan_between_queries(tmp_path, monkeypatch):
    """PKG-148 CR5 task 1: generations, assignments and receipts are read
    through ONE read-only connection inside ONE explicit read transaction
    (WAL snapshot). A demo re-plan committing BETWEEN the reader's queries
    can never mix rows of different bus states: the reader returns the
    consistent PRE-replan generation (its own write_seq with its own
    assignments), never the re-planned rows."""
    bus = _bus(tmp_path / "ipc")
    expected = _synth_generation()
    original_keys = ["scallop::pool::swap", "navi-prime::lending::deposit"]
    replan_keys = ["suilend::market::deposit", "deepbook-v3::pool::swap"]
    first = _write_generation(bus)
    assert first["write_seq"] == 1

    connections_opened = []
    proxies = []
    replan_write_seqs = []
    real_connect = rl._pkg148_bus_reader_connect

    def demo_replan():
        # the DEMO RE-PLAN: the SAME expected generation identity re-plans
        # (replace semantics) under a fresh monotonic write_seq with
        # DIFFERENT assignments, committed by an independent writer
        # connection while the reader's read transaction is open.
        replan = _write_generation(
            bus,
            assignments=[
                {
                    "rank": 1,
                    "step": 1,
                    "target_key": replan_keys[0],
                    "is_exploration": 1,
                    "channel": "head",
                },
                {
                    "rank": 2,
                    "step": 2,
                    "target_key": replan_keys[1],
                    "is_exploration": 0,
                    "channel": "exploitation",
                },
            ],
        )
        replan_write_seqs.append(replan["write_seq"])

    def counting_connect(path):
        connections_opened.append(path)
        proxy = _InterleavedDemoReplanReaderCon(real_connect(path), demo_replan)
        proxies.append(proxy)
        return proxy

    monkeypatch.setattr(rl, "_pkg148_bus_reader_connect", counting_connect)

    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    # generations + assignments + receipts came through ONE connection
    assert len(connections_opened) == 1
    assert live is not None
    # the consistent PRE-replan snapshot: the original write_seq with the
    # original assignments - never a mix with the re-planned rows
    assert live["write_seq"] == first["write_seq"]
    assert live["target_keys"] == original_keys
    assert live["target_keys"] != replan_keys
    # the ONE explicit read transaction was open across the queries (the
    # WAL snapshot was held while the re-plan committed in between)
    assert proxies[0].in_transaction_at_assignment_query is True
    # the demo re-plan REALLY committed in between (the interleaving was
    # live, not vacuous): the bus now carries the re-planned row ...
    assert replan_write_seqs == [2]
    assert _bus_one(bus, "SELECT MAX(write_seq) FROM leontief_ucb1_generation") == 2
    current_keys = [
        row[0]
        for row in _bus_rows(
            bus,
            "SELECT target_key FROM leontief_ucb1_assignment WHERE generation_id = ?"
            " ORDER BY rank",
            (SYNTH_SNAPSHOT_SHA,),
        )
    ]
    assert current_keys == replan_keys
    # ... and a FRESH reader call (new snapshot, no interleaving) returns
    # the re-planned row consistently
    monkeypatch.setattr(rl, "_pkg148_bus_reader_connect", real_connect)
    fresh = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert fresh is not None
    assert fresh["write_seq"] == 2
    assert fresh["target_keys"] == replan_keys


def test_reader_fallback_error_lock_blocks_expected_generation_behind_other_success(
    tmp_path,
):
    """PKG-148 CR5 task 2 (Fehlersperre beim Fallback): a NON-attributable
    ERROR generation (synthetic pkg148-cp<cp>-ws<seq> id) with write_seq S
    blocks every expected generation row with write_seq < S, even when
    ANOTHER generation publishes a SUCCESS afterwards - only a NEW
    successful plan of the SAME expected generation lifts the lock."""
    bus = _bus(tmp_path / "ipc")
    expected = _synth_generation()
    other_b = "ef" * 32
    other_b2 = "fe" * 32

    ok = _write_generation(bus)  # expected SUCCESS, ws 1
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert live is not None and live["write_seq"] == ok["write_seq"]

    # another generation B publishes a SUCCESS: neither steers nor blocks
    # (CR4-2 fallback keeps the expected plan consumable)
    other = _write_generation(bus, generation_id=other_b, checkpoint_seq=SYNTH_CHECKPOINT + 1)
    assert other["write_seq"] == 2
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert live is not None and live["write_seq"] == ok["write_seq"]

    # the NON-attributable fail-closed ERROR lands at write_seq S = 3
    lock = write_leontief_ucb1_fail_closed_generation(
        bus, error=RuntimeError("demo fail-closed re-plan")
    )
    assert lock["write_seq"] == 3
    assert re.fullmatch(r"pkg148-cp\d+-ws\d{8}", lock["generation_id"])

    # ANOTHER generation B2 publishes a SUCCESS AFTER the error lock: the
    # globally newest row is a SUCCESS again, but the buried non-attributable
    # ERROR keeps blocking the expected generation's older SUCCESS
    # (write_seq 1 < S): the fallback must NOT resurrect it
    other2 = _write_generation(
        bus, generation_id=other_b2, checkpoint_seq=SYNTH_CHECKPOINT + 2
    )
    assert other2["write_seq"] == 4
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS" and latest["generation_id"] == other_b2
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus, expected_generation=expected
        )
        is None
    ), "a non-attributable ERROR below a foreign SUCCESS must keep blocking"

    # only a NEW successful plan of the SAME expected generation (a fresh
    # row with write_seq > S, replace semantics) lifts the lock
    fresh = _write_generation(bus)
    assert fresh["write_seq"] == 5
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert live is not None
    assert live["write_seq"] == fresh["write_seq"]
    assert live["generation_id"] == SYNTH_SNAPSHOT_SHA

    # the lifted state persists through another foreign SUCCESS: the
    # fallback keeps consuming the fresh expected row (no error above it)
    later = _write_generation(
        bus, generation_id=other_b, checkpoint_seq=SYNTH_CHECKPOINT + 3
    )
    assert later["write_seq"] == 6
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert live is not None and live["write_seq"] == fresh["write_seq"]


def test_reader_fallback_error_lock_also_applies_to_skipped_status(tmp_path):
    """PKG-148 CR5 task 2: the fallback error lock applies to BOTH
    non-attributable error-class statuses (ERROR and
    SKIPPED_LIVE_INPUTS_MISSING) and is lifted by the same expected
    generation's fresh SUCCESS plan."""
    bus = _bus(tmp_path / "ipc")
    expected = _synth_generation()
    _write_generation(bus)  # expected SUCCESS, ws 1

    lock = write_leontief_ucb1_fail_closed_generation(
        bus, error="live inputs missing", status="SKIPPED_LIVE_INPUTS_MISSING"
    )
    assert lock["write_seq"] == 2
    other = _write_generation(bus, generation_id="ef" * 32, checkpoint_seq=SYNTH_CHECKPOINT + 1)
    assert other["write_seq"] == 3
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS"  # a foreign SUCCESS is newest again
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus, expected_generation=expected
        )
        is None
    ), "a non-attributable SKIPPED below a foreign SUCCESS must keep blocking"

    fresh = _write_generation(bus)
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=expected
    )
    assert live is not None and live["write_seq"] == fresh["write_seq"]


def test_reader_expected_generation_configuration_is_fail_closed(tmp_path):
    """An invalid expected_generation binding is invalid reader configuration
    (InputError), never a silently unbound reader."""
    bus = _bus(tmp_path / "ipc")
    _write_generation(bus)
    for bad in (
        {},
        {"snapshot_sha256": "not-a-sha", "checkpoint_seq": SYNTH_CHECKPOINT},
        {"snapshot_sha256": "ab" * 31, "checkpoint_seq": SYNTH_CHECKPOINT},
        {"snapshot_sha256": SYNTH_SNAPSHOT_SHA},
        {"snapshot_sha256": SYNTH_SNAPSHOT_SHA, "checkpoint_seq": 0},
        {"snapshot_sha256": SYNTH_SNAPSHOT_SHA, "checkpoint_seq": True},
        {"snapshot_sha256": SYNTH_SNAPSHOT_SHA, "checkpoint_seq": str(SYNTH_CHECKPOINT)},
    ):
        with pytest.raises(InputError):
            rl.load_verified_leontief_ucb1_next_assignments_from_bus(
                bus, expected_generation=bad
            )
    # the valid binding still consumes
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus, expected_generation=_synth_generation()
        )
        is not None
    )


def test_reader_ttl_gate_expires_stale_success_under_competing_write_transaction(
    tmp_path,
):
    """PKG-148 CR4 stale fix: SQLITE_BUSY on the fail-closed ERROR publish
    must not leave an old SUCCESS consumable forever. While a COMPETING
    write transaction holds the bus write lock (the ERROR publish would
    block with SQLITE_BUSY), the reader's INDEPENDENT updated_at TTL check
    (default max 240s) refuses the expired SUCCESS generation fail-closed."""
    bus = _bus(tmp_path / "ipc")
    written = _write_generation(bus)
    assert written["status"] == "SUCCESS"
    _assert_bus_reader_consumes(bus)  # fresh SUCCESS is consumable

    # age the SUCCESS generation past the default 240s TTL (test-only direct
    # update of the committed row; the writer itself always stamps now)
    expired_at = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
    con = _open_bus_rw(bus)
    try:
        con.execute(
            "UPDATE leontief_ucb1_generation SET updated_at = ? WHERE write_seq = ?",
            (expired_at, written["write_seq"]),
        )
    finally:
        con.close()

    # a competing write transaction holds the bus write lock; WAL keeps the
    # read-only contract reader fully functional alongside it
    competing = sqlite3.connect(str(bus), isolation_level=None, timeout=10.0)
    try:
        competing.execute("BEGIN IMMEDIATE")

        # the fail-closed ERROR publish is exactly what SQLITE_BUSY blocks:
        # a short-busy-timeout second writer cannot take the write lock
        blocked = sqlite3.connect(str(bus), isolation_level=None, timeout=0.2)
        try:
            with pytest.raises(sqlite3.OperationalError) as busy:
                blocked.execute("BEGIN IMMEDIATE")
            assert "lock" in str(busy.value).lower() or "busy" in str(busy.value).lower()
        finally:
            blocked.close()

        # THE CR4 GATE: newest generation is still the verified SUCCESS, but
        # its expired updated_at makes it non-consumable - independently of
        # any writer interaction (fail-closed, no live effect)
        assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None
        latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
        assert latest["status"] == "SUCCESS"  # the raw row is untouched

        # configurable TTL: a larger max age re-enables the same generation
        live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus, max_age_seconds=3600.0
        )
        assert live is not None
        assert live["write_seq"] == written["write_seq"]
        assert live["generation_id"] == written["generation_id"]
    finally:
        competing.execute("ROLLBACK")
        competing.close()

    # recovery: a fresh timestamp re-enables consumption under the default TTL
    con = _open_bus_rw(bus)
    try:
        con.execute(
            "UPDATE leontief_ucb1_generation SET updated_at = ? WHERE write_seq = ?",
            (datetime.now(timezone.utc).isoformat(), written["write_seq"]),
        )
    finally:
        con.close()
    _assert_bus_reader_consumes(bus)


def test_reader_ttl_configuration_contract(tmp_path, monkeypatch):
    """PKG-148 CR4: the freshness TTL defaults to 240 seconds, is
    configurable via the max_age_seconds argument (which wins over the
    environment) and via SHADOW_PKG148_BUS_MAX_AGE_SECONDS; invalid
    configuration and an unparseable updated_at are rejected fail-closed."""
    bus = _bus(tmp_path / "ipc")
    written = _write_generation(bus)
    assert rl.PKG148_BUS_GENERATION_MAX_AGE_SECONDS == 240.0
    assert rl.PKG148_BUS_MAX_AGE_ENV_VAR == "SHADOW_PKG148_BUS_MAX_AGE_SECONDS"
    monkeypatch.delenv(rl.PKG148_BUS_MAX_AGE_ENV_VAR, raising=False)
    _assert_bus_reader_consumes(bus)  # fresh generation under the default TTL

    # deterministically aged row (300s old): expired under the default 240s
    aged_at = (datetime.now(timezone.utc) - timedelta(seconds=300)).isoformat()
    con = _open_bus_rw(bus)
    try:
        con.execute(
            "UPDATE leontief_ucb1_generation SET updated_at = ? WHERE write_seq = ?",
            (aged_at, written["write_seq"]),
        )
    finally:
        con.close()
    assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None

    # the explicit argument configures the window (wins over the environment)
    monkeypatch.setenv(rl.PKG148_BUS_MAX_AGE_ENV_VAR, "1")
    aged = rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus, max_age_seconds=3600.0)
    assert aged is not None and aged["write_seq"] == written["write_seq"]
    # the environment configures the window as well
    monkeypatch.setenv(rl.PKG148_BUS_MAX_AGE_ENV_VAR, "3600")
    assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is not None
    monkeypatch.setenv(rl.PKG148_BUS_MAX_AGE_ENV_VAR, "60")
    assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None
    # max age 0 expires everything older than the stamp itself
    monkeypatch.setenv(rl.PKG148_BUS_MAX_AGE_ENV_VAR, "0")
    assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None

    # invalid configuration is fail-closed InputError, never a widened window
    for bad in ("not-a-number", "-1", "nan", "inf"):
        monkeypatch.setenv(rl.PKG148_BUS_MAX_AGE_ENV_VAR, bad)
        with pytest.raises(InputError):
            rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus)
    monkeypatch.delenv(rl.PKG148_BUS_MAX_AGE_ENV_VAR, raising=False)
    with pytest.raises(InputError):
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus, max_age_seconds=-1.0)
    with pytest.raises(InputError):
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(
            bus, max_age_seconds=float("inf")
        )

    # an unparseable updated_at can never prove freshness - expired even
    # under a huge TTL (the raw accessor stays raw and keeps returning it)
    con = _open_bus_rw(bus)
    try:
        con.execute(
            "UPDATE leontief_ucb1_generation SET updated_at = ? WHERE write_seq = ?",
            ("not-a-timestamp", written["write_seq"]),
        )
    finally:
        con.close()
    assert (
        rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus, max_age_seconds=10**9)
        is None
    )
    assert rl.read_leontief_ucb1_bus_latest_generation(bus) is not None


def test_reader_ttl_future_stamp_beyond_tolerance_fails_closed(tmp_path, monkeypatch):
    """PKG-148 CR5 V7 follow-up (Rust parity): an updated_at further than
    the 30s clock-skew tolerance (PKG148_BUS_GENERATION_FUTURE_TOLERANCE_SECONDS,
    mirroring LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS) ahead of the
    reader clock is expired fail-closed - the previous arithmetic silently
    mapped ANY future stamp to a negative age (never > TTL) and kept it
    consumable. Current and slightly-ahead stamps stay fresh and the 240s
    TTL window itself stays untouched."""
    bus = _bus(tmp_path / "ipc")
    written = _write_generation(bus)
    assert written["status"] == "SUCCESS"
    assert rl.PKG148_BUS_GENERATION_MAX_AGE_SECONDS == 240.0
    assert rl.PKG148_BUS_GENERATION_FUTURE_TOLERANCE_SECONDS == 30.0
    monkeypatch.delenv(rl.PKG148_BUS_MAX_AGE_ENV_VAR, raising=False)

    def _restamp(offset_seconds: float) -> None:
        # test-only direct update of the committed row; the writer itself
        # always stamps now
        stamped = (
            datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
        ).isoformat()
        con = _open_bus_rw(bus)
        try:
            con.execute(
                "UPDATE leontief_ucb1_generation SET updated_at = ?"
                " WHERE write_seq = ?",
                (stamped, written["write_seq"]),
            )
        finally:
            con.close()

    # Gegenprobe: the current stamp and slightly-ahead stamps within the
    # 30s skew tolerance (5s, 29s and exactly 30s ahead) stay consumable
    _assert_bus_reader_consumes(bus)
    for ahead in (5.0, 29.0, 30.0):
        _restamp(ahead)
        _assert_bus_reader_consumes(bus)

    # Zukunft: 31s and 600s ahead of the reader clock are expired
    # fail-closed - and not even a huge TTL can make a future stamp fresh
    # (the raw accessor keeps returning the untouched row)
    for ahead in (31.0, 600.0):
        _restamp(ahead)
        assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None
        assert (
            rl.load_verified_leontief_ucb1_next_assignments_from_bus(
                bus, max_age_seconds=3600.0
            )
            is None
        )
        latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
        assert latest is not None
        assert latest["status"] == "SUCCESS"

    # pinned-clock boundary verdicts (deterministic, independent of test
    # timing; positive seconds = ahead of the reader clock, negative = age):
    # at most 240.0s old or at most 30.0s ahead stays fresh; older than the
    # TTL or further ahead than the tolerance is expired
    pinned = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)

    def _stamp(seconds: float) -> str:
        return (pinned + timedelta(seconds=seconds)).isoformat()

    for seconds in (0.0, 5.0, 30.0, -239.5, -240.0):
        assert (
            rl._pkg148_bus_generation_expired(_stamp(seconds), 240.0, now=pinned)
            is False
        )
    for seconds in (30.5, 31.0, 600.0, 3600.0, -240.5, -300.0, -600.0):
        assert (
            rl._pkg148_bus_generation_expired(_stamp(seconds), 240.0, now=pinned)
            is True
        )

    # TTL240 stays the default window: recovery via a fresh stamp
    _restamp(0.0)
    _assert_bus_reader_consumes(bus)


def test_reader_returns_none_for_missing_or_uninitialized_bus(tmp_path):
    assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(tmp_path / "nope.sqlite3") is None
    assert rl.read_leontief_ucb1_bus_latest_generation(tmp_path / "nope.sqlite3") is None

    bus = tmp_path / "uninitialized.sqlite3"
    con = sqlite3.connect(str(bus))
    try:
        for ddl in rl.LEONTIEF_UCB1_BUS_DDL:
            con.execute(ddl)
        con.commit()
    finally:
        con.close()
    assert rl.read_leontief_ucb1_bus_latest_generation(bus) is None
    assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None


def test_default_bus_path_resolves_ipc_env_and_repo_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_IPC_DIR", raising=False)
    monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
    assert rl.default_leontief_ucb1_bus_path(tmp_path) == tmp_path / "ipc" / BUS_FILENAME
    monkeypatch.setenv("SHADOW_IPC_DIR", str(tmp_path / "shm_ipc"))
    assert rl.default_leontief_ucb1_bus_path(tmp_path) == tmp_path / "shm_ipc" / BUS_FILENAME
    monkeypatch.delenv("SHADOW_IPC_DIR", raising=False)
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "root_ipc"))
    assert rl.default_leontief_ucb1_bus_path(tmp_path) == tmp_path / "root_ipc" / BUS_FILENAME


# ---------------------------------------------------------------------------
# PKG-148 CR3: live planner publishes the bus contract
# ---------------------------------------------------------------------------


def test_plan_live_synthetic_writes_generation_bound_bus_generation(tmp_path):
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    ipc_dir = tmp_path / "ipc"
    bus = _bus(ipc_dir)

    report = plan_next_audit_assignments(
        repo_root=ROOT,
        priors_path=priors,
        dual_graph_state_path=dg,
        bus_path=bus,
    )
    assert report["status"] == "SUCCESS"
    assert report["task_id"] == "PKG-148-LEONTIEF-UCB-LIVE"
    assert report["inputs"]["generation"] == {
        "snapshot_sha256": SYNTH_SNAPSHOT_SHA,
        "checkpoint_seq": SYNTH_CHECKPOINT,
    }
    assert report["inputs"]["dual_graph_counts"]["implicit_endpoint_nodes"] == 8
    assert report["leontief_effect"]["reward_policy"] == "zero"
    queue = report["queue"]
    assert queue["gamma"] == 0.95
    assert queue["exploration_reserve_ratio"] == 0.15
    assert queue["entry_count"] == 9
    assert queue["quarantined_count"] == 0
    assert queue["entry_count"] + queue["quarantined_count"] + queue["deduped_count"] == 9
    assert queue["exploration_ratio"] >= 0.15 - 1.0 / queue["total_steps"]
    assert queue["gamma_decay_active"] is True
    assert report["receipts"]["verified"] is True
    assert report["assignments_head"]
    assert report["assignments_exploitation_head"]
    effect = report["leontief_effect"]
    assert effect["sequences_differ"] is True
    assert effect["boosted_target_count"] >= 3
    assert effect["improved_boosted_targets"] >= 1
    assert effect["mean_boosted_rank_delta"] > 0
    assert report["boost"]["matched_prior_rows"] >= 3

    # --- STRICT SQLite WAL bus contract (stronger than the former JSON gates) ---
    assert bus.is_file()
    _assert_bus_schema_contract(bus)
    assert report["bus"]["status"] == "SUCCESS"
    assert report["bus"]["write_seq"] == 1
    assert report["bus"]["schema_version"] == 1
    assert report["bus"]["generation_bound"] is True
    assert report["bus"]["atomic"] is True

    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS"
    # CR4 closure: the SUCCESS identity binds the envelope snapshot_sha256
    assert latest["generation_id"] == SYNTH_SNAPSHOT_SHA
    assert latest["reward_policy"] == "zero"
    assert latest["receipts_verified"] == 1
    assert latest["checkpoint_seq"] == SYNTH_CHECKPOINT
    assert latest["schema_version"] == 1
    assert abs(latest["gamma"] - 0.95) <= 1e-12
    assert abs(latest["exploration_reserve_ratio"] - 0.15) <= 1e-12
    for field in ("primal_rel_l1", "primal_rel_linf", "adjoint_rel_l1", "adjoint_rel_linf"):
        assert latest[field] <= PKG148_RESIDUUM_TOLERANCE
    assert latest["source_priors_sha256"] == hashlib.sha256(priors.read_bytes()).hexdigest()
    assert latest["source_edges_sha256"] == hashlib.sha256(dg.read_bytes()).hexdigest()
    assert latest["effect_sequences_differ"] == 1
    assert latest["effect_improved_boosted_targets"] == effect["improved_boosted_targets"]
    assert latest["effect_boosted_target_count"] == effect["boosted_target_count"]
    assert abs(latest["effect_mean_boosted_rank_delta"] - effect["mean_boosted_rank_delta"]) <= 1e-12
    assert latest["effect_exploitation_selections"] == effect["exploitation_selections"]
    assert latest["effect_distinct_exploitation_targets"] == effect["distinct_exploitation_targets"]

    expected_keys = _expected_consumer_keys(report)
    assert expected_keys
    assignment_rows = _bus_rows(
        bus,
        "SELECT rank, step, target_key, is_exploration, channel FROM leontief_ucb1_assignment"
        " WHERE generation_id = ? ORDER BY rank",
        (latest["generation_id"],),
    )
    assert [row[0] for row in assignment_rows] == list(range(1, len(assignment_rows) + 1))
    assert [row[2] for row in assignment_rows] == expected_keys
    assert all(row[1] >= 1 for row in assignment_rows)
    assert all(row[4] in ("head", "exploitation") for row in assignment_rows)
    assert all(row[3] in (0, 1) for row in assignment_rows)
    head_keys = {a["target_key"] for a in report["assignments_head"][:12]}
    for row in assignment_rows:
        if row[4] == "head":
            assert row[2] in head_keys

    receipt_rows = _bus_rows(
        bus,
        "SELECT reader_id, total_steps, exploration_pulls, verified FROM leontief_ucb1_receipt"
        " WHERE generation_id = ? ORDER BY reader_id",
        (latest["generation_id"],),
    )
    assert [row[0] for row in receipt_rows] == sorted(report["receipts"]["reader_ids"])
    assert all(row[3] == 1 for row in receipt_rows)
    assert receipt_rows[-1][1] == queue["total_steps"]

    live = _assert_bus_reader_consumes(bus)
    assert live["target_keys"] == expected_keys
    assert live["generation_id"] == latest["generation_id"]

    # No JSON control artifact in the control path any more.
    assert not (ipc_dir / LEGACY_JSON).exists()


def test_plan_live_fail_closed_writes_error_generations(tmp_path):
    """Planner failures publish own ERROR generations; a previously valid
    SQLite SUCCESS never stays consumable (contract: old SUCCESS superseded)."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    ipc_dir = tmp_path / "ipc"
    bus = _bus(ipc_dir)

    ok = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert ok["status"] == "SUCCESS"
    _assert_bus_reader_consumes(bus)  # previously valid SQLite SUCCESS
    success_seq = ok["bus"]["write_seq"]

    # missing priors input
    with pytest.raises(InputError, match="missing"):
        plan_next_audit_assignments(
            repo_root=ROOT,
            priors_path=tmp_path / "missing_priors.json",
            dual_graph_state_path=dg,
            bus_path=bus,
        )
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert latest["write_seq"] == success_seq + 1
    assert latest["checkpoint_seq"] == 0  # priors unreadable: fail-closed sentinel
    assert latest["source_priors_sha256"] == ""
    assert latest["source_edges_sha256"] == hashlib.sha256(dg.read_bytes()).hexdigest()

    # malformed live DualGraph state (missing relation)
    bad_state = json.loads(dg.read_text(encoding="utf-8"))
    bad_state["protocol_edges"][0].pop("relation")
    bad_dg = tmp_path / "bad_dual_graph_state.json"
    bad_dg.write_text(json.dumps(bad_state), encoding="utf-8")
    with pytest.raises(InputError, match="relation"):
        plan_next_audit_assignments(
            repo_root=ROOT,
            priors_path=priors,
            dual_graph_state_path=bad_dg,
            bus_path=bus,
        )
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert latest["write_seq"] == success_seq + 2
    assert latest["checkpoint_seq"] == SYNTH_CHECKPOINT
    assert latest["source_priors_sha256"] == hashlib.sha256(priors.read_bytes()).hexdigest()

    # recovery: a fresh valid pass is consumable again
    report = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert report["status"] == "SUCCESS"
    _assert_bus_reader_consumes(bus)
    assert not (ipc_dir / LEGACY_JSON).exists()


def test_plan_live_mode_rejects_incomplete_inputs_and_demo_rewards(tmp_path):
    """Live-mode argument rejections raise InputError AND publish a fail-closed
    ERROR generation at the resolved bus path so a possibly stale SUCCESS
    generation never stays consumable."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    bus = _bus(tmp_path / "ipc")

    ok = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert ok["status"] == "SUCCESS"
    _assert_bus_reader_consumes(bus)

    # only priors passed (no dual graph state)
    with pytest.raises(InputError, match="live inputs incomplete"):
        plan_next_audit_assignments(repo_root=ROOT, priors_path=priors, bus_path=bus)
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"

    # only the dual graph state passed
    with pytest.raises(InputError, match="live inputs incomplete"):
        plan_next_audit_assignments(repo_root=ROOT, dual_graph_state_path=dg, bus_path=bus)
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"

    # disallowed live reward_policy (demo rewards)
    with pytest.raises(InputError, match="reward_policy"):
        plan_next_audit_assignments(
            repo_root=ROOT,
            priors_path=priors,
            dual_graph_state_path=dg,
            bus_path=bus,
            reward_policy="demo_top_cascade",
        )
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"

    # entirely unsupported reward_policy in live mode takes the same path
    with pytest.raises(InputError, match="unsupported reward_policy"):
        plan_next_audit_assignments(
            repo_root=ROOT,
            priors_path=priors,
            dual_graph_state_path=dg,
            bus_path=bus,
            reward_policy="fabricated_execution_rewards",
        )
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"


def test_plan_live_argument_errors_invalidate_previously_valid_generation(tmp_path):
    """PKG-148 CR3: a previously valid SUCCESS generation must not survive a
    live-mode argument rejection: the same fail-closed handler publishes a
    newer ERROR generation and the original exception is re-raised."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    bus = _bus(tmp_path / "ipc")

    report = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert report["status"] == "SUCCESS"
    success_seq = report["bus"]["write_seq"]
    _assert_bus_reader_consumes(bus)

    # only one live path (priors without the dual graph state snapshot)
    with pytest.raises(InputError, match="live inputs incomplete"):
        plan_next_audit_assignments(repo_root=ROOT, priors_path=priors, bus_path=bus)
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert latest["write_seq"] > success_seq

    # restore a valid generation, then reject via a disallowed live reward_policy
    report = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert report["status"] == "SUCCESS"
    restored_seq = report["bus"]["write_seq"]
    _assert_bus_reader_consumes(bus)
    with pytest.raises(InputError, match="reward_policy"):
        plan_next_audit_assignments(
            repo_root=ROOT,
            priors_path=priors,
            dual_graph_state_path=dg,
            bus_path=bus,
            reward_policy="demo_top_cascade",
        )
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert latest["write_seq"] > restored_seq

    # an entirely unsupported reward_policy in live mode is also routed through
    # the same fail-closed handler (no stale SUCCESS survival)
    report = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert report["status"] == "SUCCESS"
    with pytest.raises(InputError, match="unsupported reward_policy"):
        plan_next_audit_assignments(
            repo_root=ROOT,
            priors_path=priors,
            dual_graph_state_path=dg,
            bus_path=bus,
            reward_policy="fabricated_execution_rewards",
        )
    _assert_bus_reader_rejects(bus)


def test_plan_live_write_error_publishes_error_generation(tmp_path, monkeypatch):
    """CR3 task 4: a bus write error during the SUCCESS publish must still
    publish the ERROR generation (the fail-closed handler writes it in a NEW
    transaction after the rolled-back SUCCESS transaction)."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    bus = _bus(tmp_path / "ipc")

    ok = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert ok["status"] == "SUCCESS"
    success_seq = ok["bus"]["write_seq"]
    _assert_bus_reader_consumes(bus)

    real_writer = rl.write_leontief_ucb1_generation_bus
    calls = {"count": 0}

    def flaky_bus_writer(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise OSError("simulated SUCCESS bus write failure")
        return real_writer(*args, **kwargs)

    monkeypatch.setattr(rl, "write_leontief_ucb1_generation_bus", flaky_bus_writer)
    with pytest.raises(OSError, match="simulated SUCCESS bus write failure"):
        plan_next_audit_assignments(
            repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
        )
    assert calls["count"] == 2

    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert latest["write_seq"] == success_seq + 1
    # the failed SUCCESS transaction left no partial state behind
    assert _bus_one(bus, "SELECT COUNT(*) FROM leontief_ucb1_generation") == 2


def test_plan_live_double_write_failure_surfaces_original_error(tmp_path, monkeypatch):
    """When even the ERROR-generation write fails (bus fundamentally
    unwritable), the original exception stays authoritative, the secondary
    failure is attached to it, and the bus is left unchanged - documented
    residual risk that the daemon catch surfaces as ERROR."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    bus = _bus(tmp_path / "ipc")

    ok = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert ok["status"] == "SUCCESS"

    def broken_bus_writer(*args, **kwargs):
        raise OSError("simulated unwritable bus")

    monkeypatch.setattr(rl, "write_leontief_ucb1_generation_bus", broken_bus_writer)
    with pytest.raises(OSError, match="simulated unwritable bus") as excinfo:
        plan_next_audit_assignments(
            repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
        )
    notes = getattr(excinfo.value, "__notes__", [])
    assert any("ERROR-generation bus write failed" in note for note in notes)
    # the bus still carries the previously committed SUCCESS as newest: an
    # unwritable bus cannot invalidate itself (fail-closed surfaced upstream);
    # PKG-148 CR4 bounds this documented residual risk - the reader's
    # independent updated_at TTL check expires the stale SUCCESS (max 240s)
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS"


def test_static_plan_writes_bus_generation_when_bus_path_given(tmp_path):
    """The static (test-default) planning pass publishes the same bus contract
    when a bus_path is given, and never writes a JSON control artifact."""
    bus = _bus(tmp_path / "ipc")
    report = plan_next_audit_assignments(ROOT, bus_path=bus)
    assert report["status"] == "SUCCESS"
    assert report["bus"]["status"] == "SUCCESS"
    assert report["bus"]["write_seq"] == 1

    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS"
    assert latest["reward_policy"] == "zero"
    assert latest["receipts_verified"] == 1
    assert latest["checkpoint_seq"] == report["inputs"]["generation"]["checkpoint_seq"]
    assert latest["source_priors_sha256"] == hashlib.sha256(
        (ROOT / rl.REAL_LEONTIEF_PRIORS_REL_PATH).read_bytes()
    ).hexdigest()
    assert latest["source_edges_sha256"] == hashlib.sha256(
        (ROOT / rl.REAL_DUAL_GRAPH_RELS_REL_PATH).read_bytes()
    ).hexdigest()
    _assert_bus_schema_contract(bus)
    live = _assert_bus_reader_consumes(bus)
    assert live["target_keys"] == _expected_consumer_keys(report)
    assert not (tmp_path / "ipc" / LEGACY_JSON).exists()

    # without bus_path the static pass stays write-free (unchanged default)
    bus2 = _bus(tmp_path / "ipc2")
    report2 = plan_next_audit_assignments(ROOT)
    assert "bus" not in report2
    assert not bus2.exists()


# ---------------------------------------------------------------------------
# PKG-148 CR4: priors bytes fix (same bytes for parsing + provenance)
# ---------------------------------------------------------------------------


def test_live_priors_read_once_same_bytes_for_parsing_and_provenance(tmp_path, monkeypatch):
    """PKG-148 CR4 bytes fix: the priors file is read ONCE as bytes; parsing
    and the published source_priors_sha256 use the SAME bytes. A priors file
    change DURING planning must neither change the parsed rows nor the
    published provenance hash, and the file is never re-read after planning."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    bus = _bus(tmp_path / "ipc")
    parsed_bytes = priors.read_bytes()
    parsed_rows = json.loads(parsed_bytes.decode("utf-8"))["priors"]

    # any path-based re-read of the priors file after planning violates the
    # contract (the publish must reuse the loader's same-bytes hash)
    def forbidden_reread(path, *args, **kwargs):
        raise AssertionError(f"priors file must not be re-read after planning: {path}")

    monkeypatch.setattr(rl, "_pkg148_sha256_file", forbidden_reread)

    # swap the priors file on disk MID-PLANNING (after loading, before the
    # bus publication): the planner must continue with the already parsed rows
    original_solve = rl.solve_live_dual_graph_leontief_contagion

    def swapping_solve(state, **kwargs):
        priors.write_text(json.dumps({"swapped": True}), encoding="utf-8")
        return original_solve(state, **kwargs)

    monkeypatch.setattr(rl, "solve_live_dual_graph_leontief_contagion", swapping_solve)

    report = plan_next_audit_assignments(
        repo_root=ROOT, priors_path=priors, dual_graph_state_path=dg, bus_path=bus
    )
    assert report["status"] == "SUCCESS"
    # the parsed rows come from the ORIGINAL bytes, not the swapped file
    assert report["inputs"]["priors_count"] == len(parsed_rows)
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["source_priors_sha256"] == hashlib.sha256(parsed_bytes).hexdigest()
    # ... and definitively NOT the hash of the swapped file on disk now
    assert latest["source_priors_sha256"] != hashlib.sha256(priors.read_bytes()).hexdigest()
    # no schema break / unchanged key derivation: provenance stays provenance
    # and the SUCCESS identity binds EXACTLY the envelope snapshot_sha256
    # (64 hex, CR4 closure) - never a synthetic write_seq id and never the
    # separate source_priors_sha256 file hash.
    assert latest["generation_id"] == SYNTH_SNAPSHOT_SHA
    assert latest["generation_id"] != latest["source_priors_sha256"]
    _assert_bus_schema_contract(bus)
    _assert_bus_reader_consumes(bus)


def test_static_bus_publication_reuses_loader_priors_sha_without_reread(
    tmp_path, monkeypatch
):
    """PKG-148 CR4/CR5: the STATIC bus publication uses the SAME bytes the
    loaders parsed for BOTH provenance hashes; neither the priors file nor
    the static edges export is re-read for a path hash after planning."""
    bus = _bus(tmp_path / "ipc")
    hashed_paths: list[Path] = []
    real_sha = rl._pkg148_sha256_file

    def recording_sha(path, *args, **kwargs):
        hashed_paths.append(Path(path))
        return real_sha(path, *args, **kwargs)

    monkeypatch.setattr(rl, "_pkg148_sha256_file", recording_sha)

    report = plan_next_audit_assignments(ROOT, bus_path=bus)
    assert report["status"] == "SUCCESS"
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    static_priors = ROOT / rl.REAL_LEONTIEF_PRIORS_REL_PATH
    static_edges = ROOT / rl.REAL_DUAL_GRAPH_RELS_REL_PATH
    assert latest["source_priors_sha256"] == hashlib.sha256(
        static_priors.read_bytes()
    ).hexdigest()
    assert latest["source_edges_sha256"] == hashlib.sha256(
        static_edges.read_bytes()
    ).hexdigest()
    # PKG-148 CR5: neither input file is re-read via a path hash after
    # planning - the edges sha comes from the SAME bytes the loader parsed
    # (load_real_dual_graph_edges_with_provenance), exactly like the priors.
    assert static_priors not in hashed_paths
    assert static_edges not in hashed_paths
    _assert_bus_reader_consumes(bus)


def test_static_edges_read_once_same_bytes_for_parsing_and_provenance(
    tmp_path, monkeypatch
):
    """PKG-148 CR5 task 3: the static DualGraph edges export is read ONCE as
    bytes; parsing and the published source_edges_sha256 use the SAME bytes.
    An edges-file change DURING planning must neither change the parsed
    records nor the published provenance hash, and the export is never
    re-read from its path after planning (test runs on a copied mini-root so
    the repo's real static exports stay untouched)."""
    mini_root = tmp_path / "miniroot"
    priors_dst = mini_root / rl.REAL_LEONTIEF_PRIORS_REL_PATH
    edges_dst = mini_root / rl.REAL_DUAL_GRAPH_RELS_REL_PATH
    priors_dst.parent.mkdir(parents=True, exist_ok=True)
    edges_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / rl.REAL_LEONTIEF_PRIORS_REL_PATH, priors_dst)
    shutil.copy2(ROOT / rl.REAL_DUAL_GRAPH_RELS_REL_PATH, edges_dst)
    original_edges_bytes = edges_dst.read_bytes()
    bus = _bus(tmp_path / "ipc")

    hashed_paths: list[Path] = []
    real_sha = rl._pkg148_sha256_file

    def recording_sha(path, *args, **kwargs):
        hashed_paths.append(Path(path))
        return real_sha(path, *args, **kwargs)

    monkeypatch.setattr(rl, "_pkg148_sha256_file", recording_sha)

    # swap the edges export on disk MID-PLANNING (after loading, before the
    # bus publication): the planner must continue with the already parsed
    # records and publish the hash of the ORIGINAL bytes
    original_solve = rl.solve_real_edge_leontief_contagion

    def swapping_solve(edge_records, **kwargs):
        edges_dst.write_text(json.dumps({"swapped": True}), encoding="utf-8")
        return original_solve(edge_records, **kwargs)

    monkeypatch.setattr(rl, "solve_real_edge_leontief_contagion", swapping_solve)

    report = plan_next_audit_assignments(mini_root, bus_path=bus)
    assert report["status"] == "SUCCESS"
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["source_edges_sha256"] == hashlib.sha256(original_edges_bytes).hexdigest()
    # ... and definitively NOT the hash of the swapped file on disk now
    assert latest["source_edges_sha256"] != hashlib.sha256(edges_dst.read_bytes()).hexdigest()
    # no path-based re-read of the edges export for the provenance hash
    assert edges_dst not in hashed_paths
    _assert_bus_schema_contract(bus)
    _assert_bus_reader_consumes(bus)


# ---------------------------------------------------------------------------
# PKG-148 CR3 task 3: unique execution_target_key helper
# ---------------------------------------------------------------------------


def test_execution_target_key_helper_contract():
    assert leontief_execution_target_key("scallop", "pool::swap") == "scallop::pool::swap"
    # already-qualified module/target keys are never prefixed again
    assert leontief_execution_target_key("scallop", "scallop::pool::swap") == "scallop::pool::swap"
    assert leontief_execution_target_key("Scallop", "scallop::pool::swap") == "scallop::pool::swap"
    assert leontief_execution_target_key("SCALLOP", "Scallop::pool::swap") == "Scallop::pool::swap"
    assert leontief_execution_target_key("scallop", "scallop") == "scallop"
    # empty components degrade to the non-empty one
    assert leontief_execution_target_key("", "pool::swap") == "pool::swap"
    assert leontief_execution_target_key("scallop", "") == "scallop"
    assert leontief_execution_target_key(None, None) == ""
    # a similar-but-different prefix is NOT double-qualification (no collapse)
    assert (
        leontief_execution_target_key("cetus-clmm", "cetus_clmm::core")
        == "cetus-clmm::cetus_clmm::core"
    )


def test_execution_target_key_dedups_bare_and_qualified_rows_in_queue():
    """The same execution target expressed bare and qualified composes to ONE
    key: the queue dedups it instead of splitting it into two phantom targets."""
    rows = [
        _valid_prior_row("scallop", "pool::swap", prior=0.10, digest="0x" + "11" * 32),
        _valid_prior_row("scallop", "scallop::pool::swap", prior=0.12, digest="0x" + "22" * 32),
    ]
    queue = DiscountedUcb1AuditQueue(rows, generation=_synth_generation())
    assert len(queue.entries) == 1
    assert queue.deduped_count == 1
    assert queue.entries[0]["target_key"] == "scallop::pool::swap"
    assert queue.entries[0]["bounded_e1_prior"] == 0.12  # best row wins

    # the cascade boost join composes the SAME key (no divergence)
    contagion = {
        "top_k_cascade": [{"node": "n1"}],
        "node_protocols": {"n1": "scallop"},
    }
    boost_info = build_cascade_protocol_boosts(contagion, rows)
    assert boost_info["boosts"].get("scallop::pool::swap") == 1.0
    boosted = DiscountedUcb1AuditQueue(
        rows, generation=_synth_generation(), cascade_boosts=boost_info["boosts"]
    )
    assert len(boosted.entries) == 1
    assert boosted.entries[0]["leontief_cascade_boost"] == 1.0

    # sophia/provenance maps keyed on the unique key still join
    verdicts = {"scallop::pool::swap": "dead_end_refuted"}
    quarantined = DiscountedUcb1AuditQueue(
        rows, generation=_synth_generation(), sophia_verdicts=verdicts
    )
    assert quarantined.entries == []
    assert quarantined.quarantined[0]["reason"] == "sophia_dead_end_refuted"


# ---------------------------------------------------------------------------
# PKG-148 CR3 task 2: canonical export filters calibrated rows
# ---------------------------------------------------------------------------


def test_canonical_export_filters_explicitly_calibrated_rows(tmp_path):
    rows = [
        _valid_prior_row("scallop", "pool::swap", prior=0.10, digest="0x" + "11" * 32),
        _valid_prior_row("navi-prime", "lending::deposit", prior=0.12, digest="0x" + "22" * 32),
        _valid_prior_row("suilend", "market::swap", prior=0.14, digest="0x" + "33" * 32),
        dict(
            _valid_prior_row("mockproto", "core::execute", prior=0.20, digest="0x" + "44" * 32),
            provenance="CALIBRATION_ONLY",
        ),
        dict(
            _valid_prior_row("synthproto", "core::run", prior=0.18, digest="0x" + "55" * 32),
            spec_provenance="MOCK",
        ),
        dict(
            _valid_prior_row("cetus", "tick::math", prior=0.16, digest="0x" + "66" * 32),
            provenance="BYTECODE_GROUNDED_SMT2",
        ),
    ]
    arrow_path = tmp_path / "leontief_atlas_priors.arrow"
    json_path = tmp_path / "leontief_atlas_priors.json"

    res = rl.write_canonical_leontief_sbf_and_arrow(
        rows,
        arrow_path=arrow_path,
        sbf_path=tmp_path / "leontief_atlas_priors.sbf",
        json_compat_path=json_path,
        checkpoint_seq=SYNTH_CHECKPOINT,
    )
    assert res["row_count"] == 4
    assert res["calibration_filtered_count"] == 2
    kept_keys = {row["target_key"] for row in res["priors"]}
    assert "mockproto::core::execute" not in kept_keys
    assert "synthproto::core::run" not in kept_keys
    assert {"scallop::pool::swap", "cetus::tick::math"} <= kept_keys
    assert res["calibration_filtered_targets"] == [
        "mockproto::core::execute",
        "synthproto::core::run",
    ]

    envelope = json.loads(json_path.read_text(encoding="utf-8"))
    assert len(envelope["priors"]) == 4
    assert envelope["calibration_filtered_count"] == 2

    with pa.memory_map(str(arrow_path), "r") as source:
        table = ipc.open_file(source).read_all()
    assert table.num_rows == 4
    arrow_keys = set(table["target_key"].to_pylist())
    assert "mockproto::core::execute" not in arrow_keys
    assert "scallop::pool::swap" in arrow_keys

    # unmarked-only input: nothing is dropped (unmarkierte Zeilen bleiben erlaubt)
    res_unmarked = rl.write_canonical_leontief_sbf_and_arrow(
        rows[:3],
        arrow_path=tmp_path / "unmarked.arrow",
        sbf_path=tmp_path / "unmarked.sbf",
        checkpoint_seq=SYNTH_CHECKPOINT,
    )
    assert res_unmarked["row_count"] == 3
    assert res_unmarked["calibration_filtered_count"] == 0

    # export_live_leontief_atlas_priors delegates the same filter
    res_live = rl.export_live_leontief_atlas_priors(
        rows, arrow_path=tmp_path / "live.arrow"
    )
    assert res_live["row_count"] == 4
    assert res_live["calibration_filtered_count"] == 2


# ---------------------------------------------------------------------------
# PKG-148 CR3: daemon live-writer step (STRICT SQLite WAL bus)
# ---------------------------------------------------------------------------


def test_daemon_bus_ddl_mirror_is_byte_identical_with_canonical_contract():
    """The daemon's inline DDL mirror (used when release_learning is not
    importable) is byte-identical with the canonical shared contract DDL."""
    assert tuple(daemon_mod._PKG148_BUS_DDL_MIRROR) == tuple(rl.LEONTIEF_UCB1_BUS_DDL)
    assert daemon_mod.PKG148_BUS_SQLITE_FILENAME == rl.SHADOW_IPC_BUS_FILENAME


def test_daemon_live_writer_step_skips_without_live_inputs(tmp_path):
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    result = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert result["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    assert result["receipts"]["verified"] is False
    # the skip itself is recorded as its own non-consumable generation
    bus = _bus(ipc_dir)
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    assert result["bus"]["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    assert not (ipc_dir / LEGACY_JSON).exists()


def test_daemon_skip_supersedes_previously_valid_generation_and_removes_legacy_json(tmp_path):
    """A previously valid SUCCESS generation must not survive a skip caused by
    missing live inputs: the skip publishes its own
    SKIPPED_LIVE_INPUTS_MISSING generation, and a legacy pre-CR3 JSON
    artifact is removed so no legacy consumer can keep consuming it."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    bus = _bus(ipc_dir)

    first = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert first["status"] == "SUCCESS"
    assert first["receipts"]["verified"] is True
    success_seq = first["bus"]["write_seq"]
    _assert_bus_reader_consumes(bus)

    legacy = ipc_dir / LEGACY_JSON
    legacy.write_text(
        json.dumps({"status": "SUCCESS", "receipts": {"verified": True}}), encoding="utf-8"
    )

    # live DualGraph state snapshot goes missing -> skip must supersede
    (mem_dir / "dual_graph_state.json").unlink()
    skipped = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert skipped["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    assert skipped["receipts"]["verified"] is False
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    assert latest["write_seq"] > success_seq
    assert skipped["bus"]["legacy_artifact_removed"] is True
    assert not legacy.exists()

    # priors going missing (dual graph restored) skips and supersedes again
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    (mem_dir / "leontief_atlas_priors.json").unlink()
    skipped_priors = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert skipped_priors["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    assert latest["write_seq"] > success_seq + 1


def test_daemon_import_error_writes_error_generation_via_inline_mirror(tmp_path, monkeypatch):
    """A release_learning import failure must surface as ERROR and publish a
    contract-conformant ERROR generation via the daemon's INLINE DDL mirror
    (the canonical module is unavailable in exactly this case)."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    bus = _bus(ipc_dir)

    first = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert first["status"] == "SUCCESS"
    success_seq = first["bus"]["write_seq"]
    _assert_bus_reader_consumes(bus)

    # simulate a broken planner import (halted module in sys.modules)
    monkeypatch.setitem(sys.modules, "research.quality_atlas.release_learning", None)
    failed = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert failed["status"] == "ERROR"
    assert "release_learning import failed" in failed["error"]
    assert failed["receipts"]["verified"] is False

    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert latest["write_seq"] > success_seq
    # the inline mirror publishes the FULL shared contract schema
    _assert_bus_schema_contract(bus)
    assert latest["schema_version"] == 1
    assert failed["bus"]["writer"].endswith("(inline mirror)")
    assert not (ipc_dir / LEGACY_JSON).exists()


def test_daemon_catches_all_planner_exceptions_fail_closed(tmp_path, monkeypatch):
    """CR3 task 4: the daemon catches ALL planner exceptions fail-closed.

    (a) a planner crash that published nothing (simulated planner bug) gets a
        supplemental ERROR generation because the newest generation is still
        a consumable SUCCESS;
    (b) a planner crash AFTER its own ERROR generation (normal CR3 behavior)
        must NOT duplicate generations - the backstop detects the newest
        non-consumable generation and skips.
    """
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    bus = _bus(ipc_dir)

    ok = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert ok["status"] == "SUCCESS"
    _assert_bus_reader_consumes(bus)

    # (a) planner raises before any error generation of its own
    def broken_planner(*args, **kwargs):
        raise RuntimeError("simulated planner crash before its own error write")

    monkeypatch.setattr(rl, "plan_next_audit_assignments", broken_planner)
    failed = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert failed["status"] == "ERROR"
    assert "simulated planner crash" in failed["error"]
    assert failed["receipts"]["verified"] is False
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert failed["bus"]["status"] == "ERROR"

    # (b) planner publishes its own ERROR generation and then raises
    seq_before = rl.read_leontief_ucb1_bus_latest_generation(bus)["write_seq"]

    def planner_with_own_error_write(*args, **kwargs):
        write_leontief_ucb1_fail_closed_generation(
            kwargs["bus_path"], error="planner failed late", status="ERROR"
        )
        raise RuntimeError("simulated planner crash after its own error write")

    monkeypatch.setattr(rl, "plan_next_audit_assignments", planner_with_own_error_write)
    failed2 = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert failed2["status"] == "ERROR"
    assert "simulated planner crash" in failed2["error"]
    latest2 = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest2["status"] == "ERROR"
    assert latest2["write_seq"] == seq_before + 1  # exactly one new generation
    assert failed2["bus"] is None  # backstop correctly did not duplicate
    _assert_bus_reader_rejects(bus)


def test_daemon_import_initialization_errors_reach_inline_mirror_error_writer(
    tmp_path, monkeypatch
):
    """PKG-148 CR4: import/initialization failures of EVERY supported class -
    not only ImportError but also OSError and RuntimeError - must reach the
    independent inline DDL mirror ERROR writer so a previously valid SUCCESS
    generation never stays consumable."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    bus = _bus(ipc_dir)

    ok = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert ok["status"] == "SUCCESS"
    success_seq = ok["bus"]["write_seq"]
    _assert_bus_reader_consumes(bus)

    class _BrokenReleaseLearning:
        """Module stand-in whose import/attribute initialization fails."""

        def __init__(self, exc):
            self._exc = exc

        def __getattr__(self, name):
            raise self._exc

    for exc in (
        OSError("simulated release_learning initialization failure (OSError)"),
        RuntimeError("simulated release_learning initialization failure (RuntimeError)"),
    ):
        monkeypatch.setitem(
            sys.modules,
            "research.quality_atlas.release_learning",
            _BrokenReleaseLearning(exc),
        )
        failed = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
        assert failed["status"] == "ERROR"
        assert "release_learning import failed" in failed["error"]
        assert failed["receipts"]["verified"] is False
        latest = _assert_bus_reader_rejects(bus)
        assert latest["status"] == "ERROR"
        assert latest["write_seq"] > success_seq
        # the ERROR generation was written by the INDEPENDENT inline mirror
        # (the canonical module is unavailable in exactly this case)
        assert failed["bus"]["writer"].endswith("(inline mirror)")
        assert failed["bus"]["status"] == "ERROR"
        assert "canonical_writer_unavailable" in failed["bus"]
        _assert_bus_schema_contract(bus)
        success_seq = latest["write_seq"]


def test_daemon_planner_exception_reaches_mirror_when_canonical_writer_unavailable(
    tmp_path, monkeypatch
):
    """PKG-148 CR4: a planner exception must reach an ERROR generation
    generally - even when the canonical fail-closed writer import fails with
    a NON-ImportError class (OSError): the independent inline mirror
    publishes the supplemental ERROR generation instead of leaving the
    previously valid SUCCESS consumable."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    bus = _bus(ipc_dir)

    ok = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert ok["status"] == "SUCCESS"
    _assert_bus_reader_consumes(bus)

    real_module = sys.modules["research.quality_atlas.release_learning"]

    class _HalfBrokenReleaseLearning:
        """Delegates the planner import but fails the canonical fail-closed
        writer import with OSError (a supported non-ImportError class)."""

        def __init__(self, real):
            self._real = real

        def __getattr__(self, name):
            if name == "write_leontief_ucb1_fail_closed_generation":
                raise OSError("simulated canonical fail-closed writer import failure")
            return getattr(self._real, name)

    monkeypatch.setitem(
        sys.modules,
        "research.quality_atlas.release_learning",
        _HalfBrokenReleaseLearning(real_module),
    )

    def broken_planner(*args, **kwargs):
        raise RuntimeError("simulated planner crash with canonical writer unavailable")

    monkeypatch.setattr(real_module, "plan_next_audit_assignments", broken_planner)

    failed = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert failed["status"] == "ERROR"
    assert "simulated planner crash" in failed["error"]
    assert failed["receipts"]["verified"] is False
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    # the supplemental ERROR generation came from the independent mirror
    assert failed["bus"]["status"] == "ERROR"
    assert failed["bus"]["writer"].endswith("(inline mirror)")
    assert "canonical_writer_unavailable" in failed["bus"]


def test_daemon_feedback_cycle_runs_live_writer_step(tmp_path, monkeypatch):
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(mem_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")

    res = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)
    assert res["status"] == "OK"
    writer = res["leontief_ucb1_writer"]
    assert writer["status"] == "SUCCESS"
    assert writer["receipts"]["verified"] is True
    assert writer["bus"]["write_seq"] >= 1

    bus = _bus(ipc_dir)
    live = _assert_bus_reader_consumes(bus)
    priors_now = ipc_dir / "leontief_atlas_priors.json"
    if not priors_now.is_file():
        priors_now = mem_dir / "leontief_atlas_priors.json"
    envelope = json.loads(priors_now.read_text(encoding="utf-8"))
    assert live["checkpoint_seq"] == envelope["checkpoint_seq"]
    generation = writer.get("generation") or {}
    assert generation.get("snapshot_sha256", "").lower() == envelope["snapshot_sha256"].lower()
    assert not (ipc_dir / LEGACY_JSON).exists()


def test_daemon_live_writer_step_real_run_closes_cr4_contract(tmp_path):
    """Realer Live-Lauf through the daemon's production writer step (real
    production chain, real-format synthetic live inputs): the canonical
    planner publishes the SUCCESS generation bound as generation_id ==
    envelope snapshot_sha256, pins both planner receipts to their captured
    end steps, a second pass re-publishes the SAME generation under a fresh
    write_seq (replace semantics, exactly one row per identity), and the
    CR4-bound reader consumes the plan exactly like the rust_controller
    consumer."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    priors = _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    bus = _bus(ipc_dir)

    result = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert result["status"] == "SUCCESS"
    assert result["receipts"]["verified"] is True
    assert result["bus"]["generation_id"] == SYNTH_SNAPSHOT_SHA

    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS"
    assert latest["generation_id"] == SYNTH_SNAPSHOT_SHA
    assert latest["source_priors_sha256"] == hashlib.sha256(priors.read_bytes()).hexdigest()

    # a second production pass re-publishes the SAME generation identity:
    # replace semantics keep exactly ONE row per identity under a fresh
    # monotonic write_seq (the daemon republishes on every cycle - no PK
    # violation, no stale duplicate rows)
    second = daemon_mod._run_pkg148_live_writer_step(mem_dir, ipc_dir)
    assert second["status"] == "SUCCESS"
    assert second["bus"]["generation_id"] == SYNTH_SNAPSHOT_SHA
    assert second["bus"]["write_seq"] > result["bus"]["write_seq"]
    assert (
        _bus_one(
            bus,
            "SELECT COUNT(*) FROM leontief_ucb1_generation WHERE generation_id = ?",
            (SYNTH_SNAPSHOT_SHA,),
        )
        == 1
    )

    # the rust_controller consumer view: bind the loaded generation identity
    envelope = json.loads(priors.read_text(encoding="utf-8"))
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus,
        expected_generation={
            "snapshot_sha256": envelope["snapshot_sha256"],
            "checkpoint_seq": envelope["checkpoint_seq"],
        },
    )
    assert live is not None
    assert live["generation_id"] == envelope["snapshot_sha256"]
    assert live["target_keys"]
    # receipts are pinned to their captured batch end steps
    total = result["queue"]["total_steps"]
    receipt_map = {
        row[0]: row[1]
        for row in _bus_rows(bus, "SELECT reader_id, total_steps FROM leontief_ucb1_receipt")
    }
    assert receipt_map == {
        "pkg148-live-planner-a": total // 2,
        "pkg148-live-planner-b": total,
    }
    assert not (ipc_dir / LEGACY_JSON).exists()


def test_daemon_feedback_cycle_invalidates_generation_when_live_inputs_missing(
    tmp_path, monkeypatch
):
    """After a successful cycle published a valid generation, a later cycle
    whose live DualGraph snapshot is missing must skip the writer step AND
    supersede the stale SUCCESS with a SKIPPED_LIVE_INPUTS_MISSING generation
    so the consumer can never accept the old assignments."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(mem_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    bus = _bus(ipc_dir)

    res = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)
    assert res["status"] == "OK"
    assert res["leontief_ucb1_writer"]["status"] == "SUCCESS"
    _assert_bus_reader_consumes(bus)

    (mem_dir / "dual_graph_state.json").unlink()
    res2 = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)
    assert res2["status"] == "OK"
    writer2 = res2["leontief_ucb1_writer"]
    assert writer2["status"] == "SKIPPED_LIVE_INPUTS_MISSING"
    assert writer2["receipts"]["verified"] is False
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "SKIPPED_LIVE_INPUTS_MISSING"


def test_daemon_feedback_cycle_import_error_invalidates_generation(tmp_path, monkeypatch):
    """A release_learning import failure during a cycle must surface the
    writer step as ERROR with receipts.verified=false and supersede the
    previously valid generation fail-closed (inline mirror DDL)."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(mem_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    bus = _bus(ipc_dir)

    res = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)
    assert res["leontief_ucb1_writer"]["status"] == "SUCCESS"
    _assert_bus_reader_consumes(bus)

    monkeypatch.setitem(sys.modules, "research.quality_atlas.release_learning", None)
    res2 = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)
    writer2 = res2["leontief_ucb1_writer"]
    assert writer2["status"] == "ERROR"
    assert "release_learning import failed" in writer2["error"]
    assert writer2["receipts"]["verified"] is False
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"


def test_daemon_feedback_cycle_pre_writer_error_invalidates_generation(
    tmp_path, monkeypatch
):
    """PKG-148 CR5 task 4: an error BEFORE the live writer step (here a
    _record_duckdb_feedback_cycle SQLite failure) is caught inside
    run_feedback_cycle, invalidates the previously published SUCCESS with a
    fail-closed ERROR generation and publishes NO fresh SUCCESS plan after
    the failure (the writer step is skipped); the cycle returns structured
    ERROR telemetry instead of raising."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(mem_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    bus = _bus(ipc_dir)

    res = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)
    assert res["status"] == "OK"
    assert res["leontief_ucb1_writer"]["status"] == "SUCCESS"
    success_seq = res["leontief_ucb1_writer"]["bus"]["write_seq"]
    success_generation_id = res["leontief_ucb1_writer"]["bus"]["generation_id"]
    _assert_bus_reader_consumes(bus)

    def failing_record_duckdb_feedback_cycle(*args, **kwargs):
        raise sqlite3.OperationalError("simulated shadow_pgq_csr.sqlite3 write failure")

    monkeypatch.setattr(
        daemon_mod, "_record_duckdb_feedback_cycle", failing_record_duckdb_feedback_cycle
    )
    res2 = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)  # must NOT raise
    assert res2["status"] == "ERROR"
    assert res2["pre_writer_error"]["error_type"] == "OperationalError"
    assert "simulated shadow_pgq_csr" in res2["pre_writer_error"]["error"]
    writer2 = res2["leontief_ucb1_writer"]
    assert writer2["status"] == "ERROR"
    assert writer2["receipts"]["verified"] is False
    assert writer2["bus"]["write_seq"] == success_seq + 1
    assert re.fullmatch(r"pkg148-cp\d+-ws\d{8}", writer2["bus"]["generation_id"])
    latest = _assert_bus_reader_rejects(bus)
    assert latest["status"] == "ERROR"
    assert latest["write_seq"] > success_seq
    # no fresh SUCCESS plan followed the failed cycle: the generation the
    # first cycle published still carries exactly its original row
    assert (
        _bus_one(
            bus,
            "SELECT COUNT(*) FROM leontief_ucb1_generation WHERE generation_id = ?",
            (success_generation_id,),
        )
        == 1
    )
    # the fail-closed cycle still wrote its JSON telemetry (never .arrow)
    telemetry = json.loads((ipc_dir / "multi_graph_feedback_status.json").read_text("utf-8"))
    assert telemetry["status"] == "ERROR"
    assert telemetry["pre_writer_error"]["error_type"] == "OperationalError"


def test_daemon_pre_writer_error_with_failed_invalidation_keeps_ttl_bound(
    tmp_path, monkeypatch
):
    """PKG-148 CR5 task 4 residual case: when even the fail-closed ERROR
    publish cannot take the bus write lock (simulated bus_write_error), the
    old SUCCESS stays newest - and the reader's INDEPENDENT updated_at TTL
    (default 240s) remains the additional safeguard that bounds it."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(mem_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    _write_synthetic_dual_graph_state(mem_dir / "dual_graph_state.json")
    _write_synthetic_live_priors(mem_dir / "leontief_atlas_priors.json")
    bus = _bus(ipc_dir)

    res = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)
    assert res["status"] == "OK"
    success_seq = res["leontief_ucb1_writer"]["bus"]["write_seq"]
    _assert_bus_reader_consumes(bus)

    def failing_record_duckdb_feedback_cycle(*args, **kwargs):
        raise sqlite3.OperationalError("simulated shadow_pgq_csr.sqlite3 write failure")

    monkeypatch.setattr(
        daemon_mod, "_record_duckdb_feedback_cycle", failing_record_duckdb_feedback_cycle
    )
    monkeypatch.setattr(
        daemon_mod,
        "_ensure_pkg148_bus_fail_closed_generation",
        lambda *args, **kwargs: {"bus_write_error": "simulated SQLITE_BUSY"},
    )
    res2 = daemon_mod.run_feedback_cycle(mem_dir, ipc_dir)  # must NOT raise
    assert res2["status"] == "ERROR"
    assert res2["leontief_ucb1_writer"]["status"] == "ERROR"
    assert res2["leontief_ucb1_writer"]["bus"] == {"bus_write_error": "simulated SQLITE_BUSY"}
    # the invalidation could not be written: the old SUCCESS stays newest
    # (residual risk) and stays consumable ONLY within the TTL window
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS" and latest["write_seq"] == success_seq
    _assert_bus_reader_consumes(bus)
    # ... while the INDEPENDENT reader TTL still refuses it once expired
    expired_at = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
    con = _open_bus_rw(bus)
    try:
        con.execute(
            "UPDATE leontief_ucb1_generation SET updated_at = ? WHERE write_seq = ?",
            (expired_at, success_seq),
        )
    finally:
        con.close()
    assert rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus) is None


def test_daemon_main_once_exit_code_reflects_fail_closed_cycle(tmp_path, monkeypatch):
    """PKG-148 CR5 task 4: main surfaces a fail-closed cycle result (status
    ERROR, bus invalidated) with the SAME non-zero exit code an unhandled
    cycle exception had before; a healthy cycle still exits 0."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    argv = ["--memory-dir", str(mem_dir), "--ipc-dir", str(ipc_dir), "--once"]

    monkeypatch.setattr(
        daemon_mod,
        "run_feedback_cycle",
        lambda *args, **kwargs: {
            "status": "ERROR",
            "ts_utc": "test",
            "leontief_ucb1_writer": {
                "status": "ERROR",
                "receipts": {"verified": False},
            },
        },
    )
    assert daemon_mod.main(argv) == 1

    monkeypatch.setattr(
        daemon_mod,
        "run_feedback_cycle",
        lambda *args, **kwargs: {
            "status": "OK",
            "ts_utc": "test",
            "leontief_ucb1_writer": {
                "status": "SUCCESS",
                "receipts": {"verified": True},
            },
        },
    )
    assert daemon_mod.main(argv) == 0


def test_bootstrap_unit_uses_canonical_leontief_ucb_loop():
    text = BOOTSTRAP_SH.read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]
    exec_lines = [line for line in lines if line.startswith("ExecStart=")]
    assert any("scripts/leontief_ucb_loop.py" in line for line in exec_lines), (
        "the leontief-ucb-loop unit must run the canonical loop script"
    )
    assert not any("orchestrator_active" in line for line in lines)
    assert not any("refresh_in_vm_leontief_priors" in line for line in lines)
    assert any(
        line.startswith("Environment=SHADOW_FEEDBACK_INTERVAL_SECS=") for line in lines
    )


def test_live_production_path_never_reads_static_exports(tmp_path, monkeypatch):
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")

    original_loader = rl.load_real_leontief_atlas_priors

    def guarded_loader(repo_root=None, *, priors_path=None):
        assert priors_path is not None, "live mode must pass an explicit priors_path"
        return original_loader(priors_path=priors_path)

    monkeypatch.setattr(rl, "load_real_leontief_atlas_priors", guarded_loader)

    def forbidden_static_edges(*args, **kwargs):
        raise AssertionError("static dual graph export must not be read in live mode")

    monkeypatch.setattr(rl, "load_real_dual_graph_edges", forbidden_static_edges)

    report = plan_next_audit_assignments(
        repo_root=ROOT,
        priors_path=priors,
        dual_graph_state_path=dg,
        bus_path=_bus(tmp_path / "ipc"),
    )
    assert report["status"] == "SUCCESS"
    inputs_json = json.dumps(report["inputs"])
    assert "data/memory" not in inputs_json
    assert "data/cloud_results_backup" not in inputs_json
    assert report["inputs"]["priors_path"] == str(priors)
    assert report["inputs"]["dual_graph_state_path"] == str(dg)


# ---------------------------------------------------------------------------
# Real read-only live snapshot evidence (skipped when the snapshot is absent)
# ---------------------------------------------------------------------------


@real_snapshot
def test_real_live_snapshot_loader_contract():
    state = load_live_dual_graph_state(LIVE_DUAL_GRAPH_JSON)
    assert state["protocol_nodes_count"] == 93
    assert state["execution_nodes_count"] == 179
    assert state["protocol_edges_count"] == 2388
    assert state["execution_edges_count"] == 522
    assert state["implicit_endpoint_count"] == 985
    assert len(state["nodes"]) == 93 + 179 + 985
    assert len(state["edges"]) == 2910
    assert len(state["sha256"]) == 64
    relations = state["relation_counts"]
    for relation, expected in (
        ("KUZU_W_SIGNAL", 2025),
        ("COUPLED_PARTNER_STEER", 343),
        ("COVERAGE_FRONTIER_EXTENDED_ON", 179),
        ("HAS_ENTRYPOINT", 136),
        ("KUZU_CALLS", 102),
    ):
        assert relations[relation] == expected
    assert any("," in relation for relation in relations)
    assert sum(relations.values()) == 2910
    scallop_function = next(
        (
            node
            for node in state["nodes"].values()
            if node["label"] == "FunctionNode" and node["protocol"] == "Scallop"
        ),
        None,
    )
    assert scallop_function is not None
    assert state["nodes"]["Aftermath"]["label"] == "ProtocolNode"
    assert state["nodes"]["Aftermath"]["implicit"] is True
    assert state["nodes"]["Aftermath"]["protocol"] == "Aftermath"


@real_snapshot
def test_real_live_contagion_guards_residuum_and_topology():
    state = load_live_dual_graph_state(LIVE_DUAL_GRAPH_JSON)
    contagion = solve_live_dual_graph_leontief_contagion(state)
    assert contagion["nodes"] == 1257
    assert contagion["edges"] == 2910
    assert contagion["protocol_nodes_count"] == 93
    assert contagion["execution_nodes_count"] == 179
    assert contagion["implicit_endpoint_nodes"] == 985
    assert contagion["spectral_radius"] < 1.0 - 1e-10
    assert contagion["condition_bound"] <= 1e12
    assert min(contagion["total_effort"].values()) >= -1e-9
    assert min(contagion["adjoint"].values()) >= -1e-9
    for field in ("primal_rel_l1", "primal_rel_linf", "adjoint_rel_l1", "adjoint_rel_linf"):
        assert contagion[field] <= PKG148_RESIDUUM_TOLERANCE
    assert contagion["positive_cascade_gains"] == 2910
    efforts = [entry["total_effort"] for entry in contagion["top_k_cascade"]]
    assert efforts == sorted(efforts, reverse=True)
    top_labels = {entry["label"] for entry in contagion["top_k_cascade"]}
    assert "ProtocolNode" in top_labels
    assert contagion["edge_weighting"]["mode"] in ("uniform", "outdegree_normalized")
    assert contagion["edge_weighting"]["rationale"]
    best_gain = max(contagion["cascade_gains"], key=lambda gain: gain["gain"])
    assert best_gain["after_cascade"] > best_gain["direct"]


@real_snapshot
def test_real_live_plan_writes_generation_bound_bus_generation(tmp_path):
    """Real live planning run (realer Live-Planungslauf) on the read-only
    snapshot: the STRICT SQLite WAL bus generation is published and consumable
    per the shared contract."""
    ipc_dir = tmp_path / "ipc"
    bus = _bus(ipc_dir)
    report = plan_next_audit_assignments(
        repo_root=ROOT,
        priors_path=LIVE_PRIORS_JSON,
        dual_graph_state_path=LIVE_DUAL_GRAPH_JSON,
        bus_path=bus,
    )
    assert report["status"] == "SUCCESS"
    envelope = json.loads(LIVE_PRIORS_JSON.read_text(encoding="utf-8"))
    assert report["inputs"]["generation"] == {
        "snapshot_sha256": envelope["snapshot_sha256"],
        "checkpoint_seq": envelope["checkpoint_seq"],
    }
    assert report["inputs"]["priors_count"] == len(envelope["priors"]) == 777
    queue = report["queue"]
    assert queue["gamma"] == 0.95
    assert queue["exploration_reserve_ratio"] == 0.15
    assert queue["entry_count"] == 773
    assert queue["quarantined_count"] == 4
    assert queue["deduped_count"] == 0
    assert queue["entry_count"] + queue["quarantined_count"] + queue["deduped_count"] == 777
    assert any(
        item["reason"] == "guard_validation_failed" for item in queue["quarantined_head"]
    )
    assert queue["exploration_ratio"] >= 0.15 - 1.0 / queue["total_steps"]
    assert queue["gamma_decay_active"] is True
    effect = report["leontief_effect"]
    assert effect["reward_policy"] == "zero"
    assert effect["sequences_differ"] is True
    assert effect["boosted_target_count"] > 0
    assert effect["improved_boosted_targets"] >= 1
    assert effect["mean_boosted_rank_delta"] > 0
    assert effect["exploitation_selections"] > 0
    assert report["receipts"]["verified"] is True
    assert report["assignments_head"]
    assert report["assignments_exploitation_head"]

    assert bus.is_file()
    _assert_bus_schema_contract(bus)
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    assert latest["status"] == "SUCCESS"
    # CR4 closure on the real snapshot: the SUCCESS identity binds the real
    # envelope snapshot_sha256 (64 hex)
    assert latest["generation_id"] == envelope["snapshot_sha256"]
    assert latest["checkpoint_seq"] == envelope["checkpoint_seq"]
    assert latest["source_priors_sha256"] == hashlib.sha256(
        LIVE_PRIORS_JSON.read_bytes()
    ).hexdigest()
    assert latest["source_edges_sha256"] == hashlib.sha256(
        LIVE_DUAL_GRAPH_JSON.read_bytes()
    ).hexdigest()
    live = _assert_bus_reader_consumes(bus)
    assert live["target_keys"] == _expected_consumer_keys(report)
    assert len(live["target_keys"]) <= rl.LEONTIEF_UCB1_MAX_LIVE_CANDIDATES
    # the rust_controller consumer view on the real snapshot: the bound CR4
    # reader consumes the same plan as the unbound legacy view
    bound = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus, expected_generation=report["inputs"]["generation"]
    )
    assert bound is not None
    assert bound["target_keys"] == live["target_keys"]
    assert not (ipc_dir / LEGACY_JSON).exists()


@real_snapshot
def test_real_live_plan_prints_collector_evidence(tmp_path):
    """Real planning output on the live snapshot (evidence for the collector)."""
    bus = _bus(tmp_path / "ipc")
    report = plan_next_audit_assignments(
        repo_root=ROOT,
        priors_path=LIVE_PRIORS_JSON,
        dual_graph_state_path=LIVE_DUAL_GRAPH_JSON,
        bus_path=bus,
    )
    contagion = report["contagion"]
    queue = report["queue"]
    effect = report["leontief_effect"]
    latest = rl.read_leontief_ucb1_bus_latest_generation(bus)
    live = rl.load_verified_leontief_ucb1_next_assignments_from_bus(bus)
    print(
        json.dumps(
            {
                "bus_path": str(bus),
                "generation_id": latest["generation_id"],
                "write_seq": latest["write_seq"],
                "status": latest["status"],
                "receipts_verified": latest["receipts_verified"],
                "nodes": contagion["nodes"],
                "edges": contagion["edges"],
                "residuum": {
                    "primal_rel_l1": contagion["primal_rel_l1"],
                    "adjoint_rel_l1": contagion["adjoint_rel_l1"],
                },
                "top_k_cascade_head": contagion["top_k_cascade"][:3],
                "queue": {
                    "entry_count": queue["entry_count"],
                    "quarantined_count": queue["quarantined_count"],
                    "total_steps": queue["total_steps"],
                    "exploration_ratio": queue["exploration_ratio"],
                },
                "effect": {
                    "sequences_differ": effect["sequences_differ"],
                    "improved_boosted_targets": effect["improved_boosted_targets"],
                    "boosted_target_count": effect["boosted_target_count"],
                    "mean_boosted_rank_delta": effect["mean_boosted_rank_delta"],
                },
                "receipts_verified_report": report["receipts"]["verified"],
                "reader_target_keys_head": (live or {}).get("target_keys", [])[:6],
            },
            indent=2,
        )
    )


# ---------------------------------------------------------------------------
# PKG-148 CR provenance fix: row-level provenance quarantine regression
# (unchanged semantics; the live-planner case is migrated to the bus contract)
# ---------------------------------------------------------------------------


def test_row_level_provenance_token_contract():
    assert row_level_provenance_token({}) is None
    assert row_level_provenance_token({"provenance": None}) is None
    assert row_level_provenance_token({"provenance": "   "}) is None
    assert row_level_provenance_token({"provenance": True}) is None
    assert row_level_provenance_token({"scenario_only": True}) is None, (
        "scenario_only is a modeling flag and must never act as a provenance token"
    )
    assert (
        row_level_provenance_token({"provenance": "BYTECODE_GROUNDED_SMT2"})
        == "BYTECODE_GROUNDED_SMT2"
    )
    assert (
        row_level_provenance_token({"spec_provenance": "model_template_ungrounded"})
        == "model_template_ungrounded"
    )
    # PKG-148 CR2 all-fields fix: a calibration-related token in ANY
    # PKG148_ROW_LEVEL_PROVENANCE_FIELDS is returned with priority even when
    # the other field carries a harmless token, so the fail-closed quarantine
    # can never be masked by a harmless leading field.
    assert row_level_provenance_token({"provenance": "keep", "spec_provenance": "MOCK"}) == "MOCK"
    assert (
        row_level_provenance_token({"provenance": "live_primary", "spec_provenance": "CALIB-07"})
        == "CALIB-07"
    )
    assert (
        row_level_provenance_token({"spec_provenance": "keep", "provenance": "SYNTHETIC"})
        == "SYNTHETIC"
    )
    # no field carries a calibration-only token: first non-empty token wins
    assert (
        row_level_provenance_token({"provenance": "BYTECODE_GROUNDED_SMT2", "spec_provenance": "live"})
        == "BYTECODE_GROUNDED_SMT2"
    )
    assert is_calibration_only_provenance("MODEL_TEMPLATE_UNGROUNDED")
    assert is_calibration_only_provenance("synthetic")
    assert not is_calibration_only_provenance("BYTECODE_GROUNDED_SMT2")


def test_row_level_provenance_quarantined_without_external_map(tmp_path):
    """CodeRabbit finding regression: the standard planner without a provenance
    map must never prioritize rows that carry their own
    CALIBRATION_ONLY/MOCK/SYNTHETIC provenance token."""
    priors_path = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    rows = json.loads(priors_path.read_text(encoding="utf-8"))["priors"]
    by_target = {row["target_key"]: row for row in rows}
    highest_row = max(rows, key=lambda row: row["bounded_e1_prior"])
    highest = highest_row["target_key"]
    mock_target = sorted(by_target)[0]
    synthetic_target = sorted(by_target)[1]
    highest_row["provenance"] = "CALIBRATION_ONLY"
    by_target[mock_target]["spec_provenance"] = "MOCK"
    by_target[synthetic_target]["provenance"] = "synthetic"  # case-insensitive token

    queue = DiscountedUcb1AuditQueue(rows, generation=_synth_generation())
    quarantined = {item["target_key"]: item for item in queue.quarantined}
    assert set(quarantined) == {highest, mock_target, synthetic_target}
    for target_key in (highest, mock_target, synthetic_target):
        assert quarantined[target_key]["reason"] == "calibration_only_provenance"
        assert quarantined[target_key]["detail"].startswith("row:")
    assert quarantined[highest]["detail"] == "row:CALIBRATION_ONLY"
    assert quarantined[mock_target]["detail"] == "row:MOCK"
    assert quarantined[synthetic_target]["detail"] == "row:synthetic"

    entry_keys = {entry["target_key"] for entry in queue.entries}
    assert {highest, mock_target, synthetic_target}.isdisjoint(entry_keys)
    assert len(queue.entries) == len(rows) - 3

    # Without the row-level tokens the very same rows would prioritize the
    # calibration row FIRST (highest bounded_e1_prior): the fix must change
    # the standard planner's prioritization, not only the quarantine counts.
    clean_rows = [dict(row) for row in rows]
    for row in clean_rows:
        row.pop("provenance", None)
        row.pop("spec_provenance", None)
    reference = DiscountedUcb1AuditQueue(clean_rows, generation=_synth_generation())
    assert reference.quarantined == []
    assert reference.entries[0]["target_key"] == highest

    for _ in range(2 * len(queue.entries) + 40):
        selected, _is_exploration = queue.select_next_with_reason()
        assert selected not in {highest, mock_target, synthetic_target}


def test_row_level_calibration_token_in_any_provenance_field_quarantines(tmp_path):
    """PKG-148 CR2: ALL PKG148_ROW_LEVEL_PROVENANCE_FIELDS are judged. A
    calibration-related token in spec_provenance quarantines the row even
    when the provenance field carries a harmless token (no external map);
    rows whose fields are all harmless stay prioritizable; scenario_only
    remains allowed and is never read as a token."""
    priors_path = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    rows = json.loads(priors_path.read_text(encoding="utf-8"))["priors"]
    by_target = {row["target_key"]: row for row in rows}
    targets = sorted(by_target)
    masked_a, masked_b, harmless = targets[0], targets[1], targets[2]
    # harmless leading provenance must NOT mask the calibration token behind it
    by_target[masked_a]["provenance"] = "live_primary"
    by_target[masked_a]["spec_provenance"] = "CALIBRATION_HARNESS"
    # reversed field order: harmless spec_provenance, calibration provenance
    by_target[masked_b]["spec_provenance"] = "keep"
    by_target[masked_b]["provenance"] = "model_template_ungrounded"
    # both fields harmless (plus the modeling flag): stays prioritizable
    by_target[harmless]["provenance"] = "BYTECODE_GROUNDED_SMT2"
    by_target[harmless]["spec_provenance"] = "live"
    for row in rows:
        row["scenario_only"] = True

    queue = DiscountedUcb1AuditQueue(rows, generation=_synth_generation())
    quarantined = {item["target_key"]: item for item in queue.quarantined}
    assert set(quarantined) == {masked_a, masked_b}
    for target_key in (masked_a, masked_b):
        assert quarantined[target_key]["reason"] == "calibration_only_provenance"
    assert quarantined[masked_a]["detail"] == "row:CALIBRATION_HARNESS"
    assert quarantined[masked_b]["detail"] == "row:model_template_ungrounded"
    entry_keys = {entry["target_key"] for entry in queue.entries}
    assert {masked_a, masked_b}.isdisjoint(entry_keys)
    assert harmless in entry_keys
    assert len(queue.entries) == len(rows) - 2


def test_row_level_provenance_quarantine_in_live_planner_without_map(tmp_path):
    """The daemon live-writer call path (no provenance map passed) must
    quarantine a row-level calibration-only prior and still publish the
    generation-bound bus generation with verified receipts."""
    priors = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    dg = _write_synthetic_dual_graph_state(tmp_path / "dual_graph_state.json")
    envelope = json.loads(priors.read_text(encoding="utf-8"))
    rows = envelope["priors"]
    highest = max(rows, key=lambda row: row["bounded_e1_prior"])
    highest["provenance"] = "CALIBRATION_ONLY"
    priors.write_text(json.dumps(envelope), encoding="utf-8")

    ipc_dir = tmp_path / "ipc"
    bus = _bus(ipc_dir)
    report = plan_next_audit_assignments(
        repo_root=ROOT,
        priors_path=priors,
        dual_graph_state_path=dg,
        bus_path=bus,
    )
    assert report["status"] == "SUCCESS"
    queue = report["queue"]
    assert queue["quarantined_count"] == 1
    quarantined = queue["quarantined_head"][0]
    assert quarantined["target_key"] == highest["target_key"]
    assert quarantined["reason"] == "calibration_only_provenance"
    assert quarantined["detail"] == "row:CALIBRATION_ONLY"
    assert queue["entry_count"] == len(rows) - 1
    assert queue["entry_count"] + queue["quarantined_count"] + queue["deduped_count"] == len(rows)
    assert report["leontief_effect"]["reward_policy"] == "zero"
    assert report["receipts"]["verified"] is True
    # The bus consumer window covers every prioritizable target exactly once
    # and must never contain the quarantined calibration row.
    live = _assert_bus_reader_consumes(bus)
    head_keys = [assignment["target_key"] for assignment in report["assignments_head"]]
    assert len(set(head_keys[: queue["entry_count"]])) == queue["entry_count"]
    assert highest["target_key"] not in head_keys
    assert highest["target_key"] not in live["target_keys"]
    assert not (ipc_dir / LEGACY_JSON).exists()


def test_scenario_only_rows_are_not_blanket_quarantined(tmp_path):
    """scenario_only is a modeling flag on every row of both current real
    exports, not provenance evidence: without an explicit calibration-only
    provenance token no row may be discarded (no unevidenced blanket drop)."""
    priors_path = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    rows = json.loads(priors_path.read_text(encoding="utf-8"))["priors"]
    for row in rows:
        row["scenario_only"] = True
        assert row_level_provenance_token(row) is None
    grounded = rows[0]
    grounded["provenance"] = "BYTECODE_GROUNDED_SMT2"  # grounded token: no quarantine

    queue = DiscountedUcb1AuditQueue(rows, generation=_synth_generation())
    assert queue.quarantined == []
    assert len(queue.entries) == len(rows)
    entry_keys = {entry["target_key"] for entry in queue.entries}
    assert grounded["target_key"] in entry_keys


def test_external_provenance_map_stays_and_cannot_launder_row_calibration(tmp_path):
    """The external provenance map keeps its semantics (map token quarantines,
    detail unchanged); a map entry can never launder a row that declares its
    own calibration-only provenance (fail-closed union of both channels)."""
    priors_path = _write_synthetic_live_priors(tmp_path / "leontief_atlas_priors.json")
    rows = json.loads(priors_path.read_text(encoding="utf-8"))["priors"]
    by_target = {row["target_key"]: row for row in rows}
    targets = sorted(by_target)
    map_only, laundered, both = targets[2], targets[3], targets[4]
    by_target[laundered]["provenance"] = "MOCK"
    by_target[both]["provenance"] = "CALIBRATION_HARNESS"

    provenance_map = {
        map_only: "CALIBRATION_ONLY",
        laundered: "BYTECODE_GROUNDED_SMT2",
        both: "CALIBRATION_HARNESS",
    }
    queue = DiscountedUcb1AuditQueue(
        rows, generation=_synth_generation(), provenance=provenance_map
    )
    quarantined = {item["target_key"]: item for item in queue.quarantined}
    assert set(quarantined) == set(provenance_map)
    assert all(item["reason"] == "calibration_only_provenance" for item in queue.quarantined)
    assert quarantined[map_only]["detail"] == "CALIBRATION_ONLY"
    assert quarantined[laundered]["detail"] == "BYTECODE_GROUNDED_SMT2; row:MOCK"
    assert quarantined[both]["detail"] == "CALIBRATION_HARNESS; row:CALIBRATION_HARNESS"
    entry_keys = {entry["target_key"] for entry in queue.entries}
    assert set(provenance_map).isdisjoint(entry_keys)
    assert len(queue.entries) == len(rows) - 3


@real_snapshot
def test_real_live_export_rows_carry_no_provenance_and_scenario_only_is_not_a_token():
    """Producer finding locked against the real live export: every row is
    scenario_only=True and carries no row-level provenance token, so the
    row-level quarantine is a proven no-op on the current real inputs (the
    4 quarantined rows are pre-existing guard failures, not provenance)."""
    envelope = json.loads(LIVE_PRIORS_JSON.read_text(encoding="utf-8"))
    rows = envelope["priors"]
    assert len(rows) == 777
    for row in rows:
        assert row.get("scenario_only") is True
        assert row_level_provenance_token(row) is None
    queue = DiscountedUcb1AuditQueue(
        rows,
        generation={
            "snapshot_sha256": envelope["snapshot_sha256"],
            "checkpoint_seq": envelope["checkpoint_seq"],
        },
    )
    assert len(queue.entries) == 773
    assert len(queue.quarantined) == 4
    assert {item["reason"] for item in queue.quarantined} == {"guard_validation_failed"}
