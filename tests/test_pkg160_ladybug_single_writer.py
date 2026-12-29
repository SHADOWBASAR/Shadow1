"""PKG-160 P1-A: fair Ladybug single-writer lock and record_cpg_verification_links writer contract.

Every store lives strictly under pytest tmp_path (F-28: 0 production DB
mutations, 0 resets).  Competing writers run as REAL subprocesses with REAL
exit codes; concurrency is never monkeypatched away.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

from edge_memory.ladybug_graph_engine import (
    LADYBUG_WRITE_OWNER_FILE_NAME,
    LADYBUG_WRITE_QUEUE_DIR_NAME,
    LadybugWriterLockError,
    ladybug_fair_writer_lock,
    read_ladybug_writer_state,
)
from edge_memory.sync_unified_multi_graph import drain_ipc_kuzu_writeback_edges_to_kuzu


WRITER_SCRIPT = r'''
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[4])
from edge_memory.ladybug_graph_engine import (
    LadybugWriterLockError,
    ladybug_fair_writer_lock,
    read_ladybug_writer_state,
)

def log(path, obj):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj) + "\n")

cmd = sys.argv[1]
lock_root = Path(sys.argv[2])
log_path = Path(sys.argv[3])
name = sys.argv[5] if len(sys.argv) > 5 else "w"
if cmd == "hold":
    hold_secs = float(sys.argv[6])
    commits = int(sys.argv[7]) if len(sys.argv) > 7 else 0
    max_wait = float(sys.argv[8]) if len(sys.argv) > 8 and sys.argv[8] != "-" else None
    try:
        cm = ladybug_fair_writer_lock(lock_root, max_wait_secs=max_wait)
        with cm as lease:
            assert lease.acquired
            log(log_path, {"event": "acquire", "name": name, "pid": os.getpid(), "t": time.time()})
            for _ in range(commits):
                lease.record_commit()
            state = read_ladybug_writer_state(lock_root)
            assert state["owner"] is not None and state["owner"]["ticket"] == lease.ticket, state
            end = time.monotonic() + hold_secs
            while time.monotonic() < end:
                time.sleep(min(0.25, max(0.05, end - time.monotonic())))
            log(log_path, {"event": "release", "name": name, "pid": os.getpid(), "t": time.time(), "commits": lease.commits})
        sys.exit(0)
    except LadybugWriterLockError as exc:
        log(log_path, {"event": "lock_error", "name": name, "kind": exc.kind, "pid": os.getpid(), "t": time.time()})
        sys.exit(4)
sys.exit(64)
'''

EDGE_LOCK_HOLDER_SCRIPT = r'''
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock
with acquire_edge_writer_lock(Path(sys.argv[2]), timeout_seconds=10.0):
    sys.stdout.write("HELD\n")
    sys.stdout.flush()
    time.sleep(float(sys.argv[3]))
'''


def _spawn_writer(lock_root, log_path, name, hold_secs, commits=0, max_wait=None):
    argv = [
        sys.executable, "-c", WRITER_SCRIPT, "hold", str(lock_root), str(log_path),
        str(REPO_ROOT), name, str(hold_secs), str(commits),
        str(max_wait) if max_wait is not None else "-",
    ]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.Popen(argv, env=env, cwd=str(REPO_ROOT),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _read_log(log_path: Path):
    events = []
    if log_path.is_file():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# 1. exactly one active writer across two competing real processes
# ---------------------------------------------------------------------------
def test_two_competing_writer_processes_max_one_active(tmp_path):
    lock_root = tmp_path / "locks"
    log_path = tmp_path / "events.jsonl"
    store = tmp_path / "ladybug_cpg_v27.lbug"
    store.write_bytes(b"STORE-BYTES-PKG160")
    before = _sha256(store)
    procs = [_spawn_writer(lock_root, log_path, "w%d" % i, 1.5) for i in range(2)]
    codes = [p.wait(timeout=180) for p in procs]
    assert codes == [0, 0], "writer failed: %s" % [
        p.stderr.read().decode(errors="replace")[-1500:] for p, c in zip(procs, codes) if c != 0
    ]
    events = _read_log(log_path)
    acquires = [e for e in events if e["event"] == "acquire"]
    releases = [e for e in events if e["event"] == "release"]
    assert len(acquires) == 2 and len(releases) == 2
    timeline = sorted([(e["t"], 1) for e in acquires] + [(e["t"], -1) for e in releases])
    active = 0
    for _, delta in timeline:
        active += delta
        assert active <= 1  # max one active writer at any instant
    assert _sha256(store) == before  # store bytes untouched (F-28)
    state = read_ladybug_writer_state(lock_root)
    assert state["owner"] is None and state["queue_depth"] == 0


# ---------------------------------------------------------------------------
# 2. fair FIFO ordering (no queue jumping)
# ---------------------------------------------------------------------------
def test_fair_fifo_order_holder_then_three_waiters(tmp_path):
    lock_root = tmp_path / "locks"
    log_path = tmp_path / "events.jsonl"
    holder = _spawn_writer(lock_root, log_path, "holder", 1.2)
    time.sleep(0.5)  # holder takes the lock first
    waiters = []
    for i in range(3):
        waiters.append(_spawn_writer(lock_root, log_path, "n%d" % i, 0.3))
        time.sleep(0.25)  # deterministic ticket order
    codes = [holder.wait(timeout=180)] + [p.wait(timeout=180) for p in waiters]
    assert codes == [0, 0, 0, 0]
    order = [e["name"] for e in _read_log(log_path) if e["event"] == "acquire"]
    assert order == ["holder", "n0", "n1", "n2"]


# ---------------------------------------------------------------------------
# 3. long legitimate write work > 30s must NOT hit a blanket timeout
# ---------------------------------------------------------------------------
def test_long_write_work_over_30s_no_timeout(tmp_path):
    lock_root = tmp_path / "locks"
    log_path = tmp_path / "events.jsonl"
    holder = _spawn_writer(lock_root, log_path, "long", 31.0)
    deadline = time.monotonic() + 20
    state = None
    while time.monotonic() < deadline:
        state = read_ladybug_writer_state(lock_root)
        if state["owner"] is not None:
            break
        time.sleep(0.1)
    assert state is not None and state["owner"] is not None
    hb_before = state["owner"]["heartbeat_epoch"]
    waiter = _spawn_writer(lock_root, log_path, "queued", 0.5, commits=1)
    refreshed = False
    while time.monotonic() < deadline + 20 and holder.poll() is None:
        current = read_ladybug_writer_state(lock_root)
        owner = current.get("owner") or {}
        if owner.get("heartbeat_epoch", 0) > hb_before + 5.0:
            refreshed = True
        time.sleep(1.0)
    assert refreshed, "owner heartbeat did not advance during long write work"
    assert holder.wait(timeout=120) == 0
    assert waiter.wait(timeout=180) == 0  # queued > 30s without a timeout kill
    events = _read_log(log_path)
    acq = {e["name"]: e["t"] for e in events if e["event"] == "acquire"}
    rel = {e["name"]: e["t"] for e in events if e["event"] == "release"}
    assert rel["long"] - acq["long"] >= 30.0
    assert acq["queued"] >= rel["long"] - 0.5  # queued writer ran after, fairly
    final = read_ladybug_writer_state(lock_root)
    assert final["committed_generation"] == 1  # queued writer committed once


# ---------------------------------------------------------------------------
# 4. stale owner + dead waiter: metadata-only recovery, store untouched
# ---------------------------------------------------------------------------
def test_stale_owner_recovered_without_db_reset(tmp_path):
    lock_root = tmp_path / "locks"
    lock_root.mkdir(parents=True)
    store = tmp_path / "ladybug_cpg_v27.lbug"
    store.write_bytes(b"PROD-LIKE-STORE-BYTES")
    before = _sha256(store)
    dead_pid = 4194303  # effectively never allocated on Windows/Linux
    stale_owner = {
        "owner_pid": dead_pid,
        "ticket": "000000000001.deadbeef.ticket",
        "heartbeat_epoch": time.time() - 9999.0,
        "generation": 7,
        "commits": 3,
    }
    (lock_root / LADYBUG_WRITE_OWNER_FILE_NAME).write_text(
        json.dumps(stale_owner), encoding="utf-8"
    )
    queue_dir = lock_root / LADYBUG_WRITE_QUEUE_DIR_NAME
    queue_dir.mkdir(parents=True)
    (queue_dir / "000000000000.deadwaiter.ticket").write_text(
        json.dumps({"pid": dead_pid, "seq": 0, "created_epoch": time.time()}),
        encoding="utf-8",
    )
    log_path = tmp_path / "events.jsonl"
    proc = _spawn_writer(lock_root, log_path, "recovery", 0.5)
    assert proc.wait(timeout=60) == 0  # real exit code: recovered and wrote
    assert store.is_file() and _sha256(store) == before  # no DB reset
    state = read_ladybug_writer_state(lock_root)
    assert state["owner"] is None and state["queue_depth"] == 0  # metadata cleaned


# ---------------------------------------------------------------------------
# 5. bounded timeout: fail-closed, store + foreign owner untouched
# ---------------------------------------------------------------------------
def test_lock_timeout_fail_closed_store_untouched(tmp_path):
    lock_root = tmp_path / "locks"
    lock_root.mkdir(parents=True)
    store = tmp_path / "ladybug_cpg_v27.lbug"
    store.write_bytes(b"STORE-UNTOUCHED")
    before = _sha256(store)
    live_foreign_owner = {
        "owner_pid": os.getpid(),
        "ticket": "000000000009.foreign.ticket",
        "heartbeat_epoch": time.time(),
        "generation": 1,
        "commits": 0,
    }
    (lock_root / LADYBUG_WRITE_OWNER_FILE_NAME).write_text(
        json.dumps(live_foreign_owner), encoding="utf-8"
    )
    log_path = tmp_path / "events.jsonl"
    proc = _spawn_writer(lock_root, log_path, "timeout", 0.1, max_wait=1.0)
    assert proc.wait(timeout=60) == 4  # real exit code: fail-closed lock timeout
    events = _read_log(log_path)
    assert events and events[-1]["event"] == "lock_error" and events[-1]["kind"] == "timeout"
    assert _sha256(store) == before  # no DB mutation on timeout
    state = read_ladybug_writer_state(lock_root)
    assert state["owner"]["ticket"] == "000000000009.foreign.ticket"  # foreign owner intact
    assert state["queue_depth"] == 0  # own ticket cleaned up


# ---------------------------------------------------------------------------
# 6. reader receives the committed generation (Writer -> Reader contract)
# ---------------------------------------------------------------------------
def test_reader_receives_committed_generation(tmp_path):
    lock_root = tmp_path / "locks"
    log_path = tmp_path / "events.jsonl"
    assert read_ladybug_writer_state(lock_root)["committed_generation"] == 0
    proc = _spawn_writer(lock_root, log_path, "gen", 0.4, commits=2)
    deadline = time.monotonic() + 15
    seen_owner = None
    while time.monotonic() < deadline:
        state = read_ladybug_writer_state(lock_root)
        if state["owner"] is not None:
            seen_owner = state
            break
        time.sleep(0.05)
    assert seen_owner is not None and seen_owner["owner_alive"]
    rc = proc.wait(timeout=60)
    assert rc == 0, "writer failed rc=%s stderr=%s log=%s" % (
        rc, proc.stderr.read().decode(errors="replace")[-2000:], _read_log(log_path))
    final = read_ladybug_writer_state(lock_root)
    assert final["committed_generation"] == 2
    assert final["owner"] is None


# ---------------------------------------------------------------------------
# 7. record_cpg_verification_links: only via the ONE active single writer
# ---------------------------------------------------------------------------
def _make_bus(tmp_path: Path, rows):
    ipc = tmp_path / "ipc"
    ipc.mkdir(parents=True, exist_ok=True)
    bus = ipc / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(str(bus))
    con.execute(
        """CREATE TABLE ipc_kuzu_writeback_edges (
               edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
               job_id TEXT, edge_type TEXT, src_node_id TEXT, dst_node_id TEXT,
               package_digest TEXT, disposition TEXT,
               consumed_by_kuzu INTEGER DEFAULT 0)"""
    )
    con.executemany(
        "INSERT INTO ipc_kuzu_writeback_edges (job_id, edge_type, src_node_id, dst_node_id,"
        " package_digest, disposition, consumed_by_kuzu) VALUES (?, ?, ?, ?, ?, ?, 0)",
        rows,
    )
    con.commit()
    con.close()
    return bus


def _pending_flags(bus: Path):
    con = sqlite3.connect(str(bus))
    try:
        return [r[0] for r in con.execute("SELECT consumed_by_kuzu FROM ipc_kuzu_writeback_edges ORDER BY edge_id")]
    finally:
        con.close()


def test_drain_fails_closed_when_kuzu_unavailable_in_process(tmp_path, monkeypatch):
    bus = _make_bus(tmp_path, [("job-1", "TESTS_PROPERTY", "cetus_clmm::pool::swap", "PROP-1", "digest-1", "UNPROVEN")])
    monkeypatch.setattr("edge_memory.kuzu_cpg_engine.kuzu", None)
    res = drain_ipc_kuzu_writeback_edges_to_kuzu(
        memory_dir=tmp_path, ipc_dir=bus.parent, kuzu_cpg_db_path=tmp_path / "kuzu_cpg.db"
    )
    assert res["ok"] is False
    assert res["status"] == "KUZU_UNAVAILABLE_IN_PROCESS"
    assert res["drained_count"] == 0
    assert "single writer" in res["error"]
    assert _pending_flags(bus) == [0]  # nothing consumed, no fake counts


def test_drain_honest_timeout_when_foreign_writer_holds_edge_lock(tmp_path, monkeypatch):
    pytest.importorskip("kuzu")
    bus = _make_bus(tmp_path, [("job-2", "TESTS_PROPERTY", "navi_prime::pool::deposit", "PROP-2", "digest-2", "UNPROVEN")])
    cpg = tmp_path / "kuzu_cpg.db"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    holder = subprocess.Popen(
        [sys.executable, "-c", EDGE_LOCK_HOLDER_SCRIPT, str(REPO_ROOT),
         str(cpg.parent / "edge_recovery.writer.lock"), "15"],
        env=env, cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        assert holder.stdout.readline().decode().strip() == "HELD"
        monkeypatch.setenv("SHADOW_KUZU_CPG_DRAIN_MAX_WAIT_SECS", "2.0")
        res = drain_ipc_kuzu_writeback_edges_to_kuzu(
            memory_dir=tmp_path, ipc_dir=bus.parent, kuzu_cpg_db_path=cpg
        )
    finally:
        holder.wait(timeout=60)
    assert res["ok"] is False
    assert res["status"] == "WRITE_LOCK_TIMEOUT"
    assert res["drained_count"] == 0
    assert _pending_flags(bus) == [0]  # rows survive for the next cycle
    assert not cpg.exists()  # fail-closed: no engine opened, no DB created


def test_drain_via_single_active_writer_then_readback(tmp_path):
    kuzu = pytest.importorskip("kuzu")
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

    bus = _make_bus(tmp_path, [
        ("job-3", "SUPPORTS", "deepbook::pool::swap", "cpg-deepbook-swap", "digest-3", "E2_WITNESS"),
        ("job-3", "TESTS_PROPERTY", "deepbook::pool::swap", "PROP-3", "digest-3", "UNPROVEN"),
    ])
    cpg = tmp_path / "kuzu_cpg.db"
    res = drain_ipc_kuzu_writeback_edges_to_kuzu(
        memory_dir=tmp_path, ipc_dir=bus.parent, kuzu_cpg_db_path=cpg
    )
    assert res["ok"] is True, res
    assert res["status"] == "WRITEBACK_DRAINED"
    assert res["drained_count"] == 2
    assert _pending_flags(bus) == [1, 1]
    kuzu_stats = res["kuzu_links"]
    assert kuzu_stats["processed"] == 2
    assert sum(kuzu_stats["edges_written"].values()) > 0
    # Reader (read-only connection) sees the committed writer state:
    with KuzuCpgEngine(db_path=str(cpg), reset_existing=False, read_only=True) as ro:
        cur = ro.conn.execute("MATCH ()-[r:TESTS_PROPERTY]->() RETURN count(r)")
        try:
            tests_property = int(cur.get_next()[0])
        finally:
            cur.close()
    assert tests_property >= 1
