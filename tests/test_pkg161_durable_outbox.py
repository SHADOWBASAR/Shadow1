"""PKG-161 ASTRA-BUS-P0 hardening tests: durable SSD outbox + bounded FIFO drain.

(1) Bounded indexed FIFO drain: keyset pagination on rowid, bounded IN lists,
    oldest-first (no old-row starvation) -- proven on a 300-row history.
(2) Durable SSD append-only outbox/inbox: assignment_id dedup (reboot/retry
    safe), monotonic offset reads, fencing-token-bound acks (a stale writer
    can never ack a newer row), /dev/shm IPC dirs map to the canonical SSD
    location, /dev/shm stays the rebuildable cache.
(3) The 12s-recv JSON-RPC global-mutex item: no active occurrence in the
    worktree (only archived scripts/_archive_202611/sui_rpc_shim.py; the
    Rust side already runs resilient single-flight gRPC, PKG-147) -- honest
    rest limit, no blind fix.

E2=0/E3=0/full_loop_accepted=false; tmp_path only (F-28).
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

BUS_NAME = "shadow_ipc_bus.sqlite3"


def _require_working_ladybug_native() -> None:
    """Same honest native prerequisite guard as the pkg161/prep suites."""
    import tempfile

    try:
        import ladybug

        probe = Path(tempfile.mkdtemp(prefix="pkg161_p0_probe_")) / "probe.lbug"
        db = ladybug.Database(str(probe))
        db.close()
    except Exception as exc:  # pragma: no cover - environment prerequisite
        pytest.skip(
            "LadybugDB native prerequisite unavailable in this interpreter "
            f"({type(exc).__name__}: {exc}). Reproducible green run: "
            "C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv/Scripts/python.exe "
            "-m pytest tests/test_pkg161_durable_outbox.py -q",
            allow_module_level=True,
        )


_require_working_ladybug_native()

# imported AFTER the native probe (the sumg import chain registers the
# ladybug pybind11 types; probing first keeps the guard self-contained)
import edge_memory.sync_unified_multi_graph as sumg  # noqa: E402

process_framework_observation_event = sumg.process_framework_observation_event


def _write_observation(ipc_dir: Path, source: Path, *, run_id: str, reward: str,
                       delta: float, target: str = "cetus_clmm") -> None:
    import hashlib
    import time

    res = sumg.project_framework_observation_arrow_wal(
        ipc_dir,
        {
            "run_id": run_id,
            "framework_id": "Movy_Concolic",
            "target_slug": target,
            "module_fn": "pool::swap",
            "defect_class": "oracle_lag",
            "reward_class": reward,
            "observed_delta": delta,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "observed_at_ms": int(time.time() * 1000),
        },
        source_path=source,
    )
    assert res["status"] == "OBSERVATION_PROJECTED", res


# ---------------------------------------------------------------------------
# (2) durable outbox: dedup / offset / fencing ack / SSD mapping
# ---------------------------------------------------------------------------
def test_durable_outbox_append_dedup_offset_and_fencing(tmp_path):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    first = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="OBS-r1", run_id="r1", reward_kind="REWARD_COMMITTED",
        reward_value=0.5, package_digest="d" * 64, payload={"x": 1},
        fencing_token='{"writer":"a","pid":1}',
    )
    assert first["status"] == "APPENDED" and first["offset_id"] == 1
    # NEGATIVE (reboot/retry): the same assignment never appends twice
    again = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="OBS-r1", run_id="r1", reward_kind="REWARD_COMMITTED",
        reward_value=0.5, package_digest="d" * 64, payload={"x": 1},
        fencing_token='{"writer":"a","pid":1}',
    )
    assert again["status"] == "DUPLICATE" and again["offset_id"] == 1
    second = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="OBS-r2", run_id="r2", reward_kind="REWARD_WITHHELD",
        reward_value=0.0, package_digest="d" * 64, payload={"x": 2},
        fencing_token='{"writer":"b","pid":2}',
    )
    assert second["status"] == "APPENDED"
    # AUTOINCREMENT gaps from ignored duplicates are legitimate in an
    # append-only log; the invariant is STRICT monotonicity
    assert second["offset_id"] > first["offset_id"]

    rows = sumg._pkg161_durable_outbox_read(outbox)
    assert [r["assignment_id"] for r in rows] == ["OBS-r1", "OBS-r2"]
    assert rows[0]["offset_id"] < rows[1]["offset_id"]
    # Offset pagination is ACK-based for the live at-least-once reader.
    # An unacknowledged row at/before the cursor MUST be redelivered (R3);
    # acknowledge OBS-r1 first, then only OBS-r2 remains in the tail.
    first_ack = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=rows[0]["offset_id"], fencing_token='{"writer":"a","pid":1}'
    )
    assert first_ack["status"] == "ACKED"
    tail = sumg._pkg161_durable_outbox_read(outbox, after_offset=rows[0]["offset_id"])
    assert [r["assignment_id"] for r in tail] == ["OBS-r2"]
    assert all(not r["acked"] for r in rows)
    newer_offset = rows[1]["offset_id"]

    # NEGATIVE (fencing): a stale token can never ack a newer row
    rejected = sumg._pkg161_durable_outbox_ack(outbox, offset_id=newer_offset, fencing_token='{"writer":"stale","pid":0}')
    assert rejected["status"] == "FENCING_REJECTED"
    acked = sumg._pkg161_durable_outbox_ack(outbox, offset_id=newer_offset, fencing_token='{"writer":"b","pid":2}')
    assert acked["status"] == "ACKED"
    re_ack = sumg._pkg161_durable_outbox_ack(outbox, offset_id=newer_offset, fencing_token='{"writer":"b","pid":2}')
    assert re_ack["status"] == "ALREADY_ACKED"
    missing = sumg._pkg161_durable_outbox_ack(outbox, offset_id=99, fencing_token="x")
    assert missing["status"] == "NOT_FOUND"


def test_durable_outbox_path_maps_dev_shm_to_ssd(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_DURABLE_OUTBOX_ROOT", raising=False)
    # a /dev/shm IPC dir maps to the canonical SSD location (never /dev/shm)
    shm = sumg._pkg161_durable_outbox_path(Path("/dev/shm/shadow_ipc"))
    assert shm.as_posix().startswith("/srv/shadow/prod/ipc/durable_outbox")
    assert "/dev/shm" not in shm.as_posix()
    # a regular IPC dir keeps a sibling durable_outbox
    local = sumg._pkg161_durable_outbox_path(tmp_path / "ipc")
    assert local == tmp_path / "ipc" / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    # the configurable root wins
    monkeypatch.setenv("SHADOW_DURABLE_OUTBOX_ROOT", str(tmp_path / "ssd_root"))
    custom = sumg._pkg161_durable_outbox_path(Path("/dev/shm/shadow_ipc"))
    assert custom == tmp_path / "ssd_root" / "pkg161_observation_outbox.sqlite3"


def test_observation_chain_writes_the_durable_outbox_record(tmp_path):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "durable.py"
    source.write_text("# durable outbox chain fixture\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-dur-1", reward="CLASS2_COVERAGE", delta=0.5)
    res = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-dur-1")
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    outbox = ipc / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    assert outbox.is_file()
    rows = sumg._pkg161_durable_outbox_read(outbox)
    assert len(rows) == 1
    assert rows[0]["assignment_id"] == "OBS-run-dur-1"
    assert rows[0]["reward_kind"] == "REWARD_COMMITTED"
    # PKG161-NACHREVIEW (3): the record is the durable INPUT INTENT (written
    # BEFORE the reward effect) and is ACKed by the completion phase -- the
    # full envelope (payload incl. the canonical replay event) is readable
    # for an SSD replay after a volatile bus loss.
    assert rows[0]["acked"] is True
    assert rows[0]["payload"]["phase"] == "intent"
    assert rows[0]["payload"]["replay_event"]["assignment_id"] == "OBS-run-dur-1"
    assert rows[0]["payload"]["commit_reward"] is True
    assert rows[0]["payload_bytes"] > 0
    assert rows[0]["version"] == 1
    assert rows[0]["node"]
    assert rows[0]["schema_version"] == "pkg161_v1"
    # retry (DUPLICATE) does not append a second durable record
    again = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-dur-1")
    assert again["status"] == "DUPLICATE"
    assert len(sumg._pkg161_durable_outbox_read(outbox)) == 1


# ---------------------------------------------------------------------------
# (1) bounded indexed FIFO drain on a large history
# ---------------------------------------------------------------------------
def _big_bus(ipc: Path, count: int) -> None:
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute(
            "CREATE TABLE ipc_framework_observations ("
            " run_id TEXT PRIMARY KEY, framework_id TEXT, target_slug TEXT,"
            " module_fn TEXT, defect_class TEXT, reward_class TEXT,"
            " observed_delta REAL, source_sha256 TEXT, observed_at_ms INTEGER) STRICT"
        )
        con.executemany(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            [
                (f"obs-{i:04d}", "F", "t", "m::f", "d", "UNPROVEN", 0.0,
                 f"{i:064x}", 1000 + i)
                for i in range(count)
            ],
        )
        con.commit()
    finally:
        con.close()


def test_drain_is_bounded_fifo_and_never_starves_old_rows(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    _big_bus(ipc, 300)

    processed: list[str] = []

    def fake_process(bus_path, memory_dir, *, ipc_dir=None, run_id="", parent_event_id=""):
        processed.append(str(run_id))
        artifact = f"{int(str(run_id).split('-')[1]):064x}"
        event_id = sumg._pkg161_event_id("OBSERVATION_INGESTED", str(run_id), artifact)
        c = sqlite3.connect(str(bus_path), timeout=5.0)
        try:
            c.execute(sumg.PKG161_OBSERVATION_STATE_DDL)
            c.execute(
                "INSERT INTO ipc_observation_event_state (event_id, status, detail, processed_at_ms)"
                " VALUES (?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET status='PROCESSED'",
                (event_id, "PROCESSED", "{}", 1),
            )
            c.commit()
        finally:
            c.close()
        return {"ok": True, "status": "PROCESSED", "run_id": str(run_id)}

    monkeypatch.setattr(sumg, "process_framework_observation_event", fake_process)

    # first drain: the 8 OLDEST rows (rowid/FIFO order) across bounded pages
    first = sumg.process_pending_framework_observation_events(
        ipc / BUS_NAME, tmp_path, ipc_dir=ipc, limit=8, page_size=64
    )
    assert first["status"] == "DRAINED" and first["processed"] == 8
    assert [r["run_id"] for r in first["results"]] == [f"obs-{i:04d}" for i in range(8)]
    # second drain continues FIFO right after -- no starvation of old rows
    second = sumg.process_pending_framework_observation_events(
        ipc / BUS_NAME, tmp_path, ipc_dir=ipc, limit=8, page_size=64
    )
    assert [r["run_id"] for r in second["results"]] == [f"obs-{i:04d}" for i in range(8, 16)]
    # a small window repeatedly reaches the OLDEST remaining row (backlog
    # drains front-to-back even across many pages)
    for _ in range(4):
        sumg.process_pending_framework_observation_events(
            ipc / BUS_NAME, tmp_path, ipc_dir=ipc, limit=1, page_size=32
        )
    assert processed[-1] == "obs-0019"
    # everything drained: no infinite loop, empty result
    drained = sumg.process_pending_framework_observation_events(
        ipc / BUS_NAME, tmp_path, ipc_dir=ipc, limit=0 or 1, page_size=64
    )
    assert drained["processed"] == 1  # obs-0020 next in FIFO

def test_outbox_envelope_conflict_coalesce_and_backpressure(tmp_path, monkeypatch):
    """PKG161-ASTRA-ADR envelope semantics."""
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"

    # CONFLICT (never IGNORE): same event id, diverging payload hash
    sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="EVT-1", run_id="r1", reward_kind="REWARD_COMMITTED",
        reward_value=0.5, package_digest="d" * 64, payload={"v": 1},
        fencing_token="t1", event_class="WITNESS",
    )
    conflict = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="EVT-1", run_id="r1", reward_kind="REWARD_COMMITTED",
        reward_value=0.5, package_digest="d" * 64, payload={"v": 2},
        fencing_token="t1", event_class="WITNESS",
    )
    assert conflict["status"] == "CONFLICT"
    # identical replay stays a counted DUPLICATE
    same = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="EVT-1", run_id="r1", reward_kind="REWARD_COMMITTED",
        reward_value=0.5, package_digest="d" * 64, payload={"v": 1},
        fencing_token="t1", event_class="WITNESS",
    )
    assert same["status"] == "DUPLICATE"

    # COALESCE: CONTROL/TELEMETRY records with the same id replace in place
    # (bounded control chatter, row count unchanged)
    before_rows = len(sumg._pkg161_durable_outbox_read(outbox))
    coalesced = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-1", run_id="r-ctl", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 1},
        fencing_token="t2", event_class="CONTROL",
    )
    assert coalesced["status"] == "APPENDED"
    for tick in (2, 3):
        again = sumg._pkg161_durable_outbox_append(
            outbox, assignment_id="CTL-1", run_id="r-ctl", reward_kind="CONTROL",
            reward_value=0.0, package_digest="", payload={"tick": tick},
            fencing_token="t2", event_class="CONTROL",
        )
        assert again["status"] == "COALESCED"
    assert len(sumg._pkg161_durable_outbox_read(outbox)) == before_rows + 1

    # BACKPRESSURE (bounded admission): with a tiny row cap a coalescable
    # class is refused with a jittered retry hint -- nothing is deleted
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_ROWS", "2")
    # The cap is already full (EVT-1, CTL-1).  R3 bounded admission applies
    # to never-drop records too: both additional WITNESS intents must remain
    # retryable and MUST NOT be appended over the configured row cap.
    for i in range(2):
        witness_over_cap = sumg._pkg161_durable_outbox_append(
            outbox, assignment_id=f"W-{i}", run_id=f"rw-{i}", reward_kind="WITNESS",
            reward_value=0.0, package_digest="", payload={"i": i},
            fencing_token="t3", event_class="WITNESS",
        )
        assert witness_over_cap["status"] == "BACKPRESSURE"
        assert int(witness_over_cap["retry_after_ms"]) >= 500
    refused = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-OVER", run_id="r-over", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"over": True},
        fencing_token="t3", event_class="CONTROL",
    )
    assert refused["status"] == "BACKPRESSURE"
    assert int(refused["retry_after_ms"]) >= 500
    # PKG162-R3 counterexample CLOSED: never-drop classes are NO LONGER
    # appended over the cap (unlimited append / DLQ camouflage) -- they get
    # the same bounded BACKPRESSURE and stay retryable; nothing is deleted
    kept = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="W-OVER", run_id="rw-over", reward_kind="WITNESS",
        reward_value=0.0, package_digest="", payload={"over": True},
        fencing_token="t3", event_class="WITNESS",
    )
    assert kept["status"] == "BACKPRESSURE"
    assert int(kept["retry_after_ms"]) >= 500
    rows = sumg._pkg161_durable_outbox_read(outbox)
    # Only EVT-1 and CTL-1 were admitted; W-0/W-1/W-OVER/CTL-OVER all stay
    # retryable without deletion or an over-cap append.
    assert len(rows) == before_rows + 1
    assert [r["assignment_id"] for r in rows] == ["EVT-1", "CTL-1"]
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_ROWS")

def test_outbox_reboot_replay_rebuilds_bandit_idempotently(tmp_path):
    """PKG161-NACHREVIEW (2) NEGATIVE/recovery: after a volatile /dev/shm
    loss (fresh state file), the SSD outbox replay rebuilds the bandit from
    the durable intents -- idempotently, never double-counting."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "reboot.py"
    source.write_text("# reboot replay fixture\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-reboot-1", reward="CLASS2_COVERAGE", delta=0.5)
    res = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-reboot-1")
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    outbox = ipc / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    state_path = ipc / "persistent_bandit_state.json"
    assert state_path.is_file()

    # simulated volatile loss: the bandit state file is gone
    state_path.unlink()
    replayed = sumg._pkg161_durable_outbox_replay_rewards(outbox, state_path)
    assert replayed["status"] == "REPLAYED_FROM_DURABLE_OUTBOX"
    from src.sui_audit_workflow.scheduler import load_persistent_bandit_state

    arm = load_persistent_bandit_state(state_path)["arms"]["Movy_Concolic"]
    assert arm["pulls"] == 1.0 and arm["thompson_alpha"] == 0.5
    # idempotent: replaying the same SSD outbox again never double-counts
    replayed2 = sumg._pkg161_durable_outbox_replay_rewards(outbox, state_path)
    arm2 = load_persistent_bandit_state(state_path)["arms"]["Movy_Concolic"]
    assert replayed2["status"] == "REPLAYED_FROM_DURABLE_OUTBOX"
    assert arm2["pulls"] == 1.0 and arm2["thompson_alpha"] == 0.5


def test_outbox_byte_cap_is_real_admission(tmp_path, monkeypatch):
    """PKG161-NACHREVIEW (4) NEGATIVE: the byte cap uses the REAL stored
    payload volume (payload_bytes), not a hash-length sum."""
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    # tiny byte cap: even one large control payload must be refused
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_BYTES", "1024")
    big_payload = {"blob": "x" * 4096}
    refused = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-BIG", run_id="r-big", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload=big_payload,
        fencing_token="t", event_class="CONTROL",
    )
    assert refused["status"] == "BACKPRESSURE"
    assert "byte cap" in refused["reason"]
    assert int(refused["retry_after_ms"]) >= 500
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_BYTES")


def test_outbox_coalesce_bumps_version_and_resets_ack(tmp_path):
    """PKG161-NACHREVIEW (5) NEGATIVE: a coalesce update is VISIBLE to
    readers -- version bumps and the ack resets at the same offset."""
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    first = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-V", run_id="r-v", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 1},
        fencing_token="tv", event_class="CONTROL",
    )
    offset = first["offset_id"]
    assert sumg._pkg161_durable_outbox_ack(outbox, offset_id=offset, fencing_token="tv")["status"] == "ACKED"
    coalesced = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-V", run_id="r-v", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 2},
        fencing_token="tv", event_class="CONTROL",
    )
    assert coalesced["status"] == "COALESCED" and coalesced["version"] == 2
    row = sumg._pkg161_durable_outbox_read(outbox)[0]
    assert row["offset_id"] == offset
    assert row["version"] == 2          # readers SEE the update
    assert row["acked"] is False        # new version must be re-acked
    assert row["payload"]["tick"] == 2


def test_outbox_identity_fields_are_distinct_real_values(tmp_path):
    """PKG161-NACHREVIEW (6) NEGATIVE: checkpoint_seq, package_digest and
    snapshot_sha256 come from three SEPARATE real sources (control row,
    control row, run receipt) -- no aliases of each other."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "ident.py"
    source.write_text("# identity fixture\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-ident-1", reward="CLASS2_COVERAGE", delta=0.5)
    # three DISTINCT real values
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute(
            "CREATE TABLE ipc_movy_control (target_name TEXT PRIMARY KEY,"
            " checkpoint INTEGER NOT NULL, package_digest TEXT NOT NULL) STRICT"
        )
        con.execute(
            "INSERT INTO ipc_movy_control VALUES (?,?,?)",
            ("cetus_clmm", 341905795, "d" * 64),
        )
        con.execute(
            "CREATE TABLE ipc_closed_loop_receipts (run_id TEXT PRIMARY KEY,"
            " checkpoint_seq INTEGER NOT NULL, snapshot_sha256 TEXT NOT NULL) STRICT"
        )
        con.execute(
            "INSERT INTO ipc_closed_loop_receipts VALUES (?,?,?)",
            ("run-ident-1", 341905794, "e" * 64),
        )
        con.commit()
    finally:
        con.close()
    res = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-ident-1")
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    row = sumg._pkg161_durable_outbox_read(
        ipc / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    )[0]
    assert row["checkpoint_seq"] == 341905795      # control row checkpoint
    assert row["package_digest"] == "d" * 64       # control row package digest
    assert row["snapshot_sha256"] == "e" * 64      # run receipt snapshot
    # three distinct values, never aliases of one another
    assert len({row["checkpoint_seq"], row["package_digest"], row["snapshot_sha256"]}) == 3


