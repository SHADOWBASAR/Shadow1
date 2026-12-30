#!/usr/bin/env python3
"""PKG163-DAEMON-REALIGNMENT-FIX: rebuilt-bus realignment + r2 #24 regression.

Two coupled daemon defects fixed on 2026-12-29 in
scripts/ops/shadow_multi_graph_feedback_daemon.py:

* The durable cursor realignment relied on _bus_epoch = ino:{dev}:{ino} as a
  bus identity.  On ext4/tmpfs the inode number is REUSED after
  unlink+recreate, so a rebuilt bus keeps an IDENTICAL epoch and a stale
  cursor silently suppressed the fresh rows (observed on VM2 ext4 /tmp:
  inode 535184 reused -> reason "interval" instead of
  "new_validation_queue_entries").  The wait loop now ALSO verifies the bus
  CONTENT (the row at the cursor rowid must still carry the anchor job id /
  be the acked row) so a rebuild is detected even with a reused inode.
  The first test pins the epoch to a constant to reproduce that condition
  deterministically on every platform.

* r2 #24: _load_unified_math_measured_config read the artifact twice
  (json, then read_bytes for the digest), so an atomic writer replace between
  the two reads could make measurement_sha256 describe different bytes than
  the configuration actually used.  It now reads the bytes ONCE and derives
  both JSON and digest from the same bytes.

All stores are isolated tmp_path fixtures; no project database, service or
productive activation is touched.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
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
    state: dict = {}
    first = _wait(bus, state)
    assert first["reason"] == "baseline"
    return _wait(bus, state)


def test_rebuilt_bus_realigns_when_epoch_is_not_a_reliable_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Focused negative regression for the ext4 inode-reuse failure.

    On ext4/tmpfs a lost bus is unlinked and recreated with the SAME inode, so
    _bus_epoch (ino:{dev}:{ino}) is unchanged and the epoch guard stays
    silent (observed on VM2: reason "interval").  Pin _bus_epoch to a constant
    to reproduce that condition on every platform and assert the CONTENT-based
    realignment still reports the rebuilt rows -- on restart AND mid-run.
    """
    monkeypatch.setattr(daemon, "_bus_epoch", lambda _p: "ino:fixed:0")
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    state: dict = {}
    _wait(bus, state)
    _insert(bus, "old-1", "Knowdit")
    _insert(bus, "old-2", "Knowdit")
    report = _wait(bus, state)
    assert report["new_job_ids"] == ["old-1", "old-2"]
    daemon._daemon_inbox_ack_mark(bus, ["old-1", "old-2"], advance_cursor_rowid=2)
    assert _durable_cursor(bus)[0] == 2

    # rebuilt bus with an IDENTICAL epoch (inode reuse): restart realigns
    _rebuild(bus)
    _insert(bus, "new-1", "Knowdit")
    _insert(bus, "new-2", "Triple-SMT")
    observed = _restart_wait(bus)
    assert observed["reason"] == "new_validation_queue_entries"
    assert observed["new_job_ids"] == ["new-1", "new-2"]
    assert _durable_cursor(bus)[0] == 0

    # already-acked ids are still deduplicated on a rebuilt bus
    _rebuild(bus)
    _insert(bus, "old-1", "Knowdit")
    _insert(bus, "new-3", "Knowdit")
    deduped = _restart_wait(bus)
    assert deduped["new_job_ids"] == ["new-3"]

    # mid-run realignment through the SAME RAM state dict
    _rebuild(bus)
    midrun: dict = {}
    _wait(bus, midrun)
    _insert(bus, "midrun-1", "Knowdit")
    first = _wait(bus, midrun)
    assert first["new_job_ids"] == ["midrun-1"]
    _rebuild(bus)
    _insert(bus, "midrun-2", "Knowdit")
    realigned = _wait(bus, midrun)
    assert realigned["reason"] == "new_validation_queue_entries"
    assert realigned["new_job_ids"] == ["midrun-2"]
    assert realigned["cursor_rowid"] == 1


def test_restart_does_not_trust_a_durable_cursor_without_its_ack(
    tmp_path: Path,
) -> None:
    """A durable cursor that points at a row which is NOT acked is not trusted.

    The durable cursor is only ever advanced together with a confirmed ACK, so
    a cursor whose row is not acked means the bus underneath changed; it must
    realign instead of suppressing the rows below it."""
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    _insert(bus, "j1", "Knowdit")
    _insert(bus, "j2", "Knowdit")
    daemon._daemon_cursor_save(bus, 2)  # cursor without a matching ACK
    assert _durable_cursor(bus)[0] == 2

    observed = _restart_wait(bus)
    assert observed["reason"] == "new_validation_queue_entries"
    assert observed["new_job_ids"] == ["j1", "j2"]
    assert _durable_cursor(bus)[0] == 0


def test_measured_config_digest_matches_the_parsed_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """r2 #24: JSON and provenance digest come from ONE bytes read."""
    monkeypatch.delenv("SHADOW_UNIFIED_MATH_INPUTS", raising=False)
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    path = ipc / "unified_math_prob_inputs.json"
    original = json.dumps({"markov": {"transition_matrix": [[0.9, 0.1]]}}).encode("utf-8")
    path.write_bytes(original)

    config = daemon._load_unified_math_measured_config(ipc)
    assert config["input_mode"] == "daemon_measured_input_artifact"
    assert config["measurement_sha256"] == hashlib.sha256(original).hexdigest()

    # NEGATIVE: an atomic writer replace that lands right after the single
    # bytes read must NOT drift the digest away from the parsed content.
    replacement = json.dumps({"markov": {"transition_matrix": [[0.1, 0.9]]}}).encode("utf-8")
    real_loads = json.loads

    def load_and_replace(raw: Any, *args: Any, **kwargs: Any) -> Any:
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(replacement)
        os.replace(tmp, path)
        return real_loads(raw, *args, **kwargs)

    monkeypatch.setattr(daemon.json, "loads", load_and_replace)
    config2 = daemon._load_unified_math_measured_config(ipc)
    # both describe the SAME bytes (the original), never the replaced file
    assert config2["measurement_sha256"] == hashlib.sha256(original).hexdigest()
    assert config2["markov"]["transition_matrix"] == [[0.9, 0.1]]
    assert path.read_bytes() == replacement  # the hook really replaced the file


def test_measured_config_fails_closed_on_missing_or_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SHADOW_UNIFIED_MATH_INPUTS", raising=False)
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    with pytest.raises(ValueError):
        daemon._load_unified_math_measured_config(ipc)  # missing file
    target = ipc / "unified_math_prob_inputs.json"
    target.write_bytes(b"{not json")
    with pytest.raises(ValueError):
        daemon._load_unified_math_measured_config(ipc)  # invalid JSON
    target.write_bytes(b"[1, 2, 3]")
    with pytest.raises(ValueError):
        daemon._load_unified_math_measured_config(ipc)  # not an object
