#!/usr/bin/env python3
"""PKG163-DAEMON-STATE-FIX: durable daemon state regression tests.

Negative/restart proofs for the coupled daemon defects fixed on
2026-12-29 in scripts/ops/shadow_multi_graph_feedback_daemon.py:

* DDL initialization runs ONE statement per execute() and enables WAL
  (verified via readback on a second connection).
* The durable cursor is bound to a bus epoch -- a rebuilt bus can never
  be suppressed by a stale cursor (restart AND mid-run realignment).
* The completed cursor is persisted only together with a confirmed ACK
  (at-least-once: a crash between report and ACK re-reports the batch;
  no unprocessed row is ever lost below the durable cursor).
* Only ACTUALLY CONFIRMED work is ACKed: a fail-closed ERROR cycle acks
  nothing, PTB ids are acked only via the canonical verifier receipt
  (confirmed_job_ids) -- never all new_job_ids.
* PTB retry state (attempt counts, backoff, blocked-for-reconciliation)
  is durable across restarts.
* A fully-acked page schedules the next query immediately (new jobs
  behind an acked page are reported without another bus commit).

All stores are isolated tmp_path fixtures; no project database, service
or productive activation is touched.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

import pytest

import scripts.ops.shadow_multi_graph_feedback_daemon as daemon

QUEUE_DDL = """
CREATE TABLE ipc_validation_queue (
    queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL UNIQUE,
    property_id TEXT NOT NULL,
    target_protocol TEXT NOT NULL,
    target_module TEXT NOT NULL,
    target_function TEXT NOT NULL,
    package_digest TEXT NOT NULL,
    checkpoint INTEGER NOT NULL,
    primary_tool TEXT NOT NULL,
    primary_family TEXT NOT NULL,
    secondary_tool TEXT,
    secondary_family TEXT,
    status TEXT NOT NULL,
    evidence_tier TEXT NOT NULL,
    bayes_confidence REAL NOT NULL,
    created_at_ms INTEGER NOT NULL,
    updated_at_ms INTEGER NOT NULL
) STRICT;
"""


def _bus(path: Path) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript("PRAGMA journal_mode=WAL;" + QUEUE_DDL)
        con.commit()
    finally:
        con.close()


def _rebuild(bus: Path) -> None:
    """Delete the bus INCLUDING WAL sidecars and recreate it (simulates a
    lost and rebuilt /dev/shm bus with a fresh rowid sequence)."""
    for suffix in ("", "-wal", "-shm"):
        Path(str(bus) + suffix).unlink(missing_ok=True)
    _bus(bus)


def _insert(db_path: Path, job_id: str, primary_tool: str) -> None:
    con = sqlite3.connect(str(db_path), timeout=2.0)
    try:
        con.execute(
            "INSERT INTO ipc_validation_queue (job_id, property_id, target_protocol,"
            " target_module, target_function, package_digest, checkpoint, primary_tool,"
            " primary_family, status, evidence_tier, bayes_confidence, created_at_ms,"
            " updated_at_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                job_id,
                "prop-1",
                "fixture-vault",
                "vault",
                "withdraw",
                "0x" + "2" * 64,
                341905794,
                primary_tool,
                "fixture-family",
                "PENDING",
                "E1",
                0.5,
                1,
                1,
            ),
        )
        con.commit()
    finally:
        con.close()


def _state_db(bus: Path) -> Path:
    return daemon._daemon_durable_state_path(Path(bus).parent)


def _read_state(bus: Path, sql: str, params: Any = ()) -> Any:
    con = sqlite3.connect(str(_state_db(bus)), timeout=2.0)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def _acked_ids(bus: Path) -> set:
    return {str(r[0]) for r in _read_state(bus, "SELECT job_id FROM daemon_inbox_ack")}


def _durable_cursor(bus: Path) -> tuple:
    rows = _read_state(
        bus,
        "SELECT cursor_rowid, bus_epoch FROM daemon_validation_queue_cursor"
        " WHERE scope = ?",
        (daemon.DAEMON_CURSOR_SCOPE,),
    )
    assert len(rows) == 1
    return int(rows[0][0]), str(rows[0][1] or "")


def _wait(bus: Path, state: dict, **kwargs: Any) -> dict:
    kwargs.setdefault("timeout_secs", 0.0)
    kwargs.setdefault("poll_interval_secs", 0.05)
    return daemon._wait_for_validation_queue_change(bus, state, **kwargs)


def _restart_wait(bus: Path) -> dict:
    """Simulate a daemon restart: a fresh RAM cursor state re-initializes
    from the durable state (first call) and then polls (second call) --
    both instant via timeout_secs=0."""
    state: dict = {}
    first = _wait(bus, state)
    assert first["reason"] == "baseline"
    return _wait(bus, state)


def test_ddl_split_single_statements_and_wal_readback(tmp_path: Path) -> None:
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    _insert(bus, "ddl-j1", "Knowdit")

    statements = daemon.DAEMON_DURABLE_STATE_DDL_STATEMENTS
    # three SEPARATE single-statement DDL strings (no bundled statements)
    assert len(statements) >= 3
    for statement in statements:
        assert statement.count(";") == 1
        assert statement.strip().upper().startswith("CREATE TABLE")
        probe = sqlite3.connect(":memory:")
        try:
            probe.execute(statement)  # single statement: must not raise
        finally:
            probe.close()

    # negative proof on this interpreter (>= 3.12 rejects multi-statement
    # execute): the previously bundled form cannot run through execute()
    if sys.version_info >= (3, 12):
        joined = "\n".join(statements)
        con = sqlite3.connect(":memory:")
        try:
            with pytest.raises(sqlite3.ProgrammingError):
                con.execute(joined)
        finally:
            con.close()

    # the fixed initialization persists the cursor AND flips the state DB
    # into WAL mode (readback via a NEW connection)
    daemon._daemon_cursor_save(bus, 0)
    assert _state_db(bus).is_file()
    mode_con = sqlite3.connect(str(_state_db(bus)))
    try:
        mode = str(mode_con.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        tables = {
            str(r[0])
            for r in mode_con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    finally:
        mode_con.close()
    assert mode == "wal"
    assert {
        "daemon_validation_queue_cursor",
        "daemon_inbox_ack",
        "daemon_ptb_retry_state",
    } <= tables
    cursor_rowid, epoch = _durable_cursor(bus)
    assert cursor_rowid == 0
    assert epoch == daemon._bus_epoch(bus)
    assert epoch

    # ACK marking uses the same fixed initialization path
    marked = daemon._daemon_inbox_ack_mark(bus, ["ddl-j1"])
    assert marked["status"] == "ACKED"
    assert marked["cursor_advanced_to"] == 0
    assert _acked_ids(bus) == {"ddl-j1"}

    # pre-PKG163 legacy state DB (no bus_epoch column, no retry table) is
    # migrated in place and never suppresses (empty epoch -> realign)
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    legacy_bus = legacy / "shadow_ipc_bus.sqlite3"
    _bus(legacy_bus)
    legacy_db = daemon._daemon_durable_state_path(legacy)
    legacy_db.parent.mkdir(parents=True, exist_ok=True)
    lcon = sqlite3.connect(str(legacy_db))
    try:
        lcon.executescript(
            "CREATE TABLE daemon_validation_queue_cursor (scope TEXT PRIMARY KEY,"
            " cursor_rowid INTEGER NOT NULL, updated_at_ms INTEGER NOT NULL) STRICT;"
            "CREATE TABLE daemon_inbox_ack (job_id TEXT PRIMARY KEY,"
            " acked_at_ms INTEGER NOT NULL) STRICT;"
        )
        lcon.execute(
            "INSERT INTO daemon_validation_queue_cursor VALUES"
            " ('ipc_validation_queue', 5, 1)"
        )
        lcon.commit()
    finally:
        lcon.close()
    legacy_loaded = daemon._daemon_cursor_load(legacy_bus)
    assert legacy_loaded == {"cursor_rowid": 5, "bus_epoch": ""}
    assert daemon._daemon_ptb_retry_load(legacy_bus) == {}  # table missing: degrade
    daemon._daemon_cursor_save(legacy_bus, 7)
    assert _durable_cursor(legacy_bus) == (7, daemon._bus_epoch(legacy_bus))


def test_cursor_persists_only_with_confirmed_ack_at_least_once(tmp_path: Path) -> None:
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    state: dict = {}
    baseline = _wait(bus, state)
    assert baseline["reason"] == "baseline"
    assert _durable_cursor(bus)[0] == 0

    _insert(bus, "job-a", "Knowdit")
    _insert(bus, "job-b", "Knowdit")
    _insert(bus, "job-ptb", "Triple-SMT")
    report = _wait(bus, state)
    assert report["reason"] == "new_validation_queue_entries"
    assert report["new_job_ids"] == ["job-a", "job-b", "job-ptb"]
    assert report["cursor_rowid"] == 3  # RAM cursor advanced past the batch
    # CRITICAL (no lost unprocessed rows): the durable cursor must NOT
    # advance before processing/ACK -- a crash right here has to re-report.
    assert _durable_cursor(bus)[0] == 0

    # --- restart simulation (fresh RAM state, same durable state) ---
    after_crash = _restart_wait(bus)
    assert after_crash["reason"] == "new_validation_queue_entries"
    assert after_crash["new_job_ids"] == ["job-a", "job-b", "job-ptb"]

    # partial confirmation: only job-a/job-b confirmed, job-ptb is not
    daemon._daemon_inbox_ack_mark(bus, ["job-a", "job-b"])
    assert _acked_ids(bus) == {"job-a", "job-b"}
    assert _durable_cursor(bus)[0] == 0  # incomplete batch: no cursor advance

    reprocessed = _restart_wait(bus)
    assert reprocessed["new_job_ids"] == ["job-ptb"]  # acked ids filtered

    # full confirmation now: ACK + cursor advance in ONE commit
    marked = daemon._daemon_inbox_ack_mark(
        bus, ["job-ptb"], advance_cursor_rowid=3
    )
    assert marked["status"] == "ACKED"
    assert marked["cursor_advanced_to"] == 3
    assert _durable_cursor(bus)[0] == 3

    drained = _restart_wait(bus)
    assert drained["new_job_ids"] == []
    assert drained["reason"] == "interval"


def test_all_acked_page_schedules_next_query_immediately(tmp_path: Path) -> None:
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    state: dict = {}
    _wait(bus, state)  # baseline at MAX(rowid) = 0

    # a reported batch that is later fully ACKed WITHOUT a complete-batch
    # cursor advance (partial path) stalls the durable cursor below its
    # rows; one NEW row follows behind that acked page
    _insert(bus, "acked-a", "Knowdit")
    _insert(bus, "acked-b", "Knowdit")
    _insert(bus, "acked-ptb", "Triple-SMT")
    report = _wait(bus, state)
    assert report["new_job_ids"] == ["acked-a", "acked-b", "acked-ptb"]
    daemon._daemon_inbox_ack_mark(bus, ["acked-a", "acked-b", "acked-ptb"])
    assert _durable_cursor(bus)[0] == 0
    _insert(bus, "fresh-after-acked", "Knowdit")

    # restart with bounded pages (max_new_ids=3): page 1 (rows 1-3) is
    # fully acked -> the daemon must advance AND immediately query the
    # next page, reporting the fresh row WITHOUT waiting for another bus
    # commit.  (Pre-fix, needs_query stayed False and the loop slept until
    # the deadline without ever reporting the fresh row.)
    restart: dict = {}
    started = time.monotonic()
    observed = _wait(bus, restart, timeout_secs=2.0, max_new_ids=3)
    elapsed = time.monotonic() - started
    assert observed["reason"] == "new_validation_queue_entries"
    assert observed["new_job_ids"] == ["fresh-after-acked"]
    assert observed["cursor_rowid"] == 4
    assert elapsed < 1.5  # immediate next-page query, no full-timeout sleep
    assert _durable_cursor(bus)[0] == 3  # advanced past the acked page only


def test_rebuilt_bus_epoch_realignment_never_suppresses(tmp_path: Path) -> None:
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    state: dict = {}
    _wait(bus, state)  # baseline cursor 0
    _insert(bus, "old-1", "Knowdit")
    _insert(bus, "old-2", "Knowdit")
    report = _wait(bus, state)
    assert report["new_job_ids"] == ["old-1", "old-2"]
    daemon._daemon_inbox_ack_mark(
        bus, ["old-1", "old-2"], advance_cursor_rowid=2
    )
    assert _durable_cursor(bus)[0] == 2

    # --- the /dev/shm bus is lost and rebuilt: rowids restart at 1 ---
    _rebuild(bus)
    _insert(bus, "new-1", "Knowdit")
    _insert(bus, "new-2", "Triple-SMT")

    observed = _restart_wait(bus)
    # stale-cursor suppression is impossible: epoch mismatch realigns to 0
    assert observed["reason"] == "new_validation_queue_entries"
    assert observed["new_job_ids"] == ["new-1", "new-2"]
    assert _durable_cursor(bus)[0] == 0  # realigned under the new epoch

    # already-acked job ids still prevent duplicates on a rebuilt bus
    _rebuild(bus)
    _insert(bus, "old-1", "Knowdit")  # replayed, already confirmed
    _insert(bus, "new-3", "Knowdit")
    deduped = _restart_wait(bus)
    assert deduped["new_job_ids"] == ["new-3"]

    # --- mid-run realignment: the SAME cursor dict sees the bus replaced ---
    _rebuild(bus)
    midrun: dict = {}
    _wait(bus, midrun)  # baseline under epoch A
    _insert(bus, "midrun-1", "Knowdit")
    first = _wait(bus, midrun)
    assert first["new_job_ids"] == ["midrun-1"]
    _rebuild(bus)  # replaced while the daemon state lives on (epoch B)
    _insert(bus, "midrun-2", "Knowdit")
    realigned = _wait(bus, midrun)
    assert realigned["reason"] == "new_validation_queue_entries"
    assert realigned["new_job_ids"] == ["midrun-2"]
    assert realigned["cursor_rowid"] == 1


def test_no_wrong_ack_error_cycle_and_unconfirmed_ptb(tmp_path: Path) -> None:
    # --- decision layer: only actually confirmed ids may be acked ---
    select = daemon._daemon_select_confirmed_ack_ids
    # a completed cycle confirms the non-PTB ids of the batch
    assert select(
        ["a", "b"], [], cycle_status="OK", ptb_confirmed_job_ids=[]
    ) == ["a", "b"]
    # a fail-closed ERROR cycle acks nothing
    assert select(
        ["a", "b"], [], cycle_status="ERROR", ptb_confirmed_job_ids=[]
    ) == []
    # PTB ids are NEVER acked via the cycle status...
    assert select(
        ["a", "p1"], ["p1"], cycle_status="OK", ptb_confirmed_job_ids=[]
    ) == ["a"]
    # ...only via the canonical verifier confirmation
    assert select(
        ["a", "p1"], ["p1"], cycle_status="OK", ptb_confirmed_job_ids=["p1"]
    ) == ["a", "p1"]
    # the two confirmations are independent: a confirmed PTB retry id is
    # acked even when the current cycle failed
    assert select(
        ["a", "p1"], ["p1"], cycle_status="ERROR", ptb_confirmed_job_ids=["p1"]
    ) == ["p1"]
    # a verifier-confirmed retry id from an EARLIER batch is acked too
    assert select(
        [], [], cycle_status="ERROR", ptb_confirmed_job_ids=["retry-p"]
    ) == ["retry-p"]
    # dedup + reported order preserved
    assert select(
        ["a", "a", "b"], [], cycle_status="OK", ptb_confirmed_job_ids=["b"]
    ) == ["a", "b"]


def test_no_wrong_ack_unconfirmed_ptb_durable_restart_behavior(tmp_path: Path) -> None:
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    bus = ipc / daemon.PKG148_BUS_SQLITE_FILENAME
    _bus(bus)
    state: dict = {}
    _wait(bus, state)
    _insert(bus, "plain-job", "Knowdit")
    _insert(bus, "ptb-job", "Triple-SMT")
    report = _wait(bus, state)
    assert report["new_job_ids"] == ["plain-job", "ptb-job"]
    assert report["ptb_candidate_job_ids"] == ["ptb-job"]

    candidates: dict = {}
    trigger = daemon._prepare_ptb_verifier_trigger(report, candidates)
    assert trigger["ptb_candidate_job_ids"] == ["ptb-job"]

    # real verifier dispatch with a MISSING script -> TOOL_UNAVAILABLE,
    # nothing confirmed
    feedback = daemon._run_ptb_verifier_feedback(
        ipc, trigger, timeout_secs=5.0,
        verifier_script=tmp_path / "missing_verifier.py",
    )
    assert feedback["status"] == "TOOL_UNAVAILABLE"
    assert feedback["confirmed_job_ids"] == []

    daemon._record_ptb_verifier_outcome(
        candidates, trigger, feedback, base_backoff_secs=30.0
    )
    daemon._daemon_ptb_retry_save(bus, candidates)
    assert candidates["ptb-job"]["attempt_count"] == 1

    # completed feedback cycle (main-loop input) + the REAL ack selection
    # used by main: the unconfirmed PTB id must NOT be acked
    res = {"status": "OK"}
    ack_ids = daemon._daemon_select_confirmed_ack_ids(
        list(report["new_job_ids"]),
        list(report["ptb_candidate_job_ids"]),
        cycle_status=str(res["status"]),
        ptb_confirmed_job_ids=list(feedback["confirmed_job_ids"]),
    )
    assert ack_ids == ["plain-job"]
    marked = daemon._daemon_inbox_ack_mark(bus, ack_ids)  # incomplete: no advance
    assert marked["cursor_advanced_to"] == 0
    assert _acked_ids(bus) == {"plain-job"}  # NO wrong ACK for ptb-job
    assert _durable_cursor(bus)[0] == 0

    # --- restart: durable retry state preserves attempts and backoff ---
    reloaded = daemon._daemon_ptb_retry_load(bus)
    assert set(reloaded) == {"ptb-job"}
    assert reloaded["ptb-job"]["attempt_count"] == 1
    assert reloaded["ptb-job"]["retry_blocked"] is False
    assert reloaded["ptb-job"]["next_retry_monotonic"] is not None
    reprocess = _restart_wait(bus)
    assert reprocess["new_job_ids"] == ["ptb-job"]  # plain-job acked+filtered
    merged = daemon._prepare_ptb_verifier_trigger(reprocess, dict(reloaded))
    assert merged["ptb_candidate_job_ids"] == []  # backoff respected

    # a TIMEOUT without a valid report blocks the id for reconciliation;
    # that blocked flag must survive the restart (durable retry state)
    reloaded["ptb-job"]["next_retry_monotonic"] = time.monotonic() - 1.0
    due_trigger = daemon._prepare_ptb_verifier_trigger(reprocess, dict(reloaded))
    assert due_trigger["ptb_candidate_job_ids"] == ["ptb-job"]
    timeout_feedback = {
        "status": "TIMEOUT",
        "retry_safe": False,
        "confirmed_job_ids": [],
    }
    daemon._record_ptb_verifier_outcome(
        reloaded, due_trigger, timeout_feedback, base_backoff_secs=30.0
    )
    assert reloaded["ptb-job"]["retry_blocked"] is True
    daemon._daemon_ptb_retry_save(bus, reloaded)
    after_restart = daemon._daemon_ptb_retry_load(bus)
    assert after_restart["ptb-job"]["retry_blocked"] is True
    assert after_restart["ptb-job"]["next_retry_monotonic"] is None
    # a fresh re-report (another restart) must NOT re-run the blocked id
    again = _restart_wait(bus)
    assert again["new_job_ids"] == ["ptb-job"]
    never_due = daemon._prepare_ptb_verifier_trigger(again, dict(after_restart))
    assert never_due["ptb_candidate_job_ids"] == []


def test_main_once_error_cycle_never_acks_and_writes_wal_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mem = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    mem.mkdir()
    ipc.mkdir()
    bus = ipc / daemon.PKG148_BUS_SQLITE_FILENAME
    _bus(bus)
    _insert(bus, "backlog-job", "Knowdit")  # startup backlog: never reported

    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(mem))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))

    rc = daemon.main(
        [
            "--memory-dir", str(mem),
            "--ipc-dir", str(ipc),
            "--once",
            "--interval-secs", "10",
        ]
    )
    # bare tmp dirs carry no measured math inputs: the REAL cycle takes the
    # documented fail-closed pre-writer ERROR path (probe-verified 2026-12-29)
    assert rc == 1
    status = json.loads(
        (ipc / "multi_graph_feedback_status.json").read_text(encoding="utf-8")
    )
    assert status["status"] == "ERROR"

    state_db = _state_db(bus)
    assert state_db.is_file()
    con = sqlite3.connect(str(state_db))
    try:
        mode = str(con.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        acked = {
            str(r[0])
            for r in con.execute("SELECT job_id FROM daemon_inbox_ack")
        }
        retry_rows = con.execute(
            "SELECT COUNT(*) FROM daemon_ptb_retry_state"
        ).fetchone()[0]
    finally:
        con.close()
    assert mode == "wal"
    # NO wrong ACK: the ERROR cycle confirmed nothing (and the backlog row
    # was never reported -- MAX(rowid) baseline)
    assert acked == set()
    assert retry_rows == 0
    cursor_rowid, epoch = _durable_cursor(bus)
    assert cursor_rowid == 1  # baseline at MAX(rowid), never advanced
    assert epoch == daemon._bus_epoch(bus)
