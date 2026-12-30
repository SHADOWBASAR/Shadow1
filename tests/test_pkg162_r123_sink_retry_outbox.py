"""PKG-162 R1-R3 counterexample closure: sink tier authority, drain cursor
gap, outbox pagination/version/ack/caps/durability.

Counterexamples (all previously REAL, now closed and pinned here):
- R1: a feed-claimed E2/E3 tier promoted itself at the common sink; now the
  tier needs an authoritative readback from the existing trusted gate reader
  (strict ipc_validation_queue), otherwise E1 + preserved raw claim.
- R2: row1 GRAPH_COMMIT_FAILED, row2 PROCESSED advanced the drain cursor past
  row1 -- the next drain returned empty and row1 was LOST; now the cursor
  only advances over a gapless consumed prefix.
- R3: replay read only the first 4096 records (the 4097th was never read);
  a reader cursor 'offset_id > last' missed a coalesced version 2 at an old
  offset; an old ACK confirmed a new version; coalesce bypassed the byte
  cap; never-drop classes were appended over the caps (Cap 1/1024B ->
  2/2017B APPENDED); synchronous=NORMAL was implicitly claimed as
  power-loss-ACK-safe.

E2=0/E3=0/full_loop_accepted=false; tmp_path only (F-28); no production
store is touched.
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import edge_memory.sync_unified_multi_graph as sumg  # noqa: E402


# ---------------------------------------------------------------------------
# R1: unauthorized tier never promotes at the common sink
# ---------------------------------------------------------------------------
def _finding(tier: str, **identity) -> dict:
    base = {
        "protocol": "cetus_clmm", "module": "pool", "function": "swap",
        "detector": "invariant_check", "evidence_tier": tier,
        "frameworks": ["Movy_Concolic"], "net_extraction_usd": 0.0,
        "summary": "r1 fixture", "canonical_finding_key": "r1-" + tier,
    }
    base.update(identity)
    return base


def _gate_bus(ipc: Path, *, job_id: str, package_digest: str, checkpoint: int,
              status: str, evidence: dict | None = None, target: str = "cetus_clmm") -> None:
    """A REAL-shaped strict validation-queue row with full identity and the
    actual witness/patched-control evidence fields (no schema-CHECK
    presumption -- the fields are read and verified by the readback)."""
    ev = {
        "non_vacuous_verified": 1, "patched_control_executed": 1,
        "patched_control": "ZERO_LOSS_PASS", "witness_families_mask": 3,
        "bayes_confidence": 0.95, "secondary_tool": "cvc5",
        "verifier_signoff": 0, "net_delta_usd": 0.0,
    }
    ev.update(evidence or {})
    ipc.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
    try:
        con.execute(
            "CREATE TABLE ipc_validation_queue (job_id TEXT PRIMARY KEY,"
            " target_protocol TEXT, target_module TEXT, target_function TEXT,"
            " package_digest TEXT, checkpoint INTEGER, status TEXT,"
            " evidence_tier TEXT, updated_at_ms INTEGER,"
            " non_vacuous_verified INTEGER, patched_control_executed INTEGER,"
            " patched_control TEXT, witness_families_mask INTEGER,"
            " bayes_confidence REAL, secondary_tool TEXT, verifier_signoff INTEGER,"
            " net_delta_usd REAL) STRICT"
        )
        con.execute(
            "INSERT INTO ipc_validation_queue VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (job_id, target, "pool", "swap", package_digest, checkpoint, status,
             "E2" if status == "VERIFIED_E2" else "E3", 1,
             ev["non_vacuous_verified"], ev["patched_control_executed"],
             ev["patched_control"], ev["witness_families_mask"],
             ev["bayes_confidence"], ev["secondary_tool"], ev["verifier_signoff"],
             ev["net_delta_usd"]),
        )
        con.commit()
    finally:
        con.close()


def test_r1_claimed_e3_without_gate_reader_stays_e1(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_IPC_DIR", raising=False)
    # NEGATIVE: no trusted gate reader wired (no bus at all) -> the claimed
    # E3 tier MUST NOT promote; the record stays E1 with an explicit reason
    # and the raw claimed tier is preserved separately (no data destruction)
    res = sumg.ingest_verified_finding_and_recompute_priors(tmp_path, _finding("E3_VERIFIED"))
    ledger = json.loads(
        (tmp_path / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert ledger["evidence_tier"] == "E1_UNVERIFIED_CLAIM"
    assert ledger["claimed_evidence_tier_unverified"] == "E3_VERIFIED"
    assert ledger["tier_authority"]["authority"] == "NO_AUTHORITATIVE_READER"
    assert ledger["tier_authority"]["authorized_tier"] is None
    # environment-independent core contract: no authoritative reader -> E1
    # kept with an explicit honest reason (the exact reason text depends on
    # which candidate bus path happens to exist on the host)
    assert "E1 kept" in ledger["tier_authority"]["reason"]


def test_r1_claimed_e2_with_fully_bound_gate_row_is_authorized(tmp_path, monkeypatch):
    # POSITIVE (full contract fixture): the gate row binds to the finding's
    # OWN identity (job_id + package digest + checkpoint) AND carries the
    # complete dual-family witness / ZERO_LOSS_PASS patched-control evidence
    ipc = tmp_path / "shadow_ipc"
    _gate_bus(
        ipc, job_id="run-new-42", package_digest="f" * 64, checkpoint=341905794,
        status="VERIFIED_E2",
    )
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.setattr(sumg, "_parity_stores_enabled", lambda: False)
    sumg.ingest_verified_finding_and_recompute_priors(
        tmp_path,
        _finding("E2_TECHNICAL", run_id="run-new-42", package_digest="f" * 64,
                 checkpoint=341905794),
    )
    ledger = json.loads(
        (tmp_path / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert ledger["evidence_tier"] == "E2_TECHNICAL"
    assert ledger["tier_authority"]["authority"] == "GATE_READER_VERIFIED"
    assert set(ledger["tier_authority"]["identity_binds"]) == {"job_id", "package_digest", "checkpoint"}


def test_r1_unrelated_old_gate_row_for_same_target_is_not_authority(tmp_path, monkeypatch):
    # NEGATIVE (coordinator probe): an OLD, UNRELATED VERIFIED_E2 job for the
    # same target triple (no identity binding to the new finding) must NOT
    # authorize the claim -- the old target-only readback did exactly that.
    ipc = tmp_path / "shadow_ipc"
    _gate_bus(
        ipc, job_id="unrelated-old-job", package_digest="0" * 64, checkpoint=1,
        status="VERIFIED_E2",
    )
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.setattr(sumg, "_parity_stores_enabled", lambda: False)
    sumg.ingest_verified_finding_and_recompute_priors(
        tmp_path,
        _finding("E2_TECHNICAL", run_id="new-unrelated-job", package_digest="f" * 64,
                 checkpoint=999),
    )
    ledger = json.loads(
        (tmp_path / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    # NEGATIVE: the old target-only matching promoted this to E2 -- now E1
    assert ledger["evidence_tier"] == "E1_UNVERIFIED_CLAIM"
    assert ledger["claimed_evidence_tier_unverified"] == "E2_TECHNICAL"
    assert "no gate row bound to this finding identity" in ledger["tier_authority"]["reason"]


def test_r1_bound_gate_row_with_weak_evidence_is_not_authority(tmp_path, monkeypatch):
    # NEGATIVE: the gate row binds to the finding identity but lacks the real
    # witness/patched-control evidence (single family, no patched control)
    ipc = tmp_path / "shadow_ipc"
    _gate_bus(
        ipc, job_id="run-weak-1", package_digest="f" * 64, checkpoint=341905794,
        status="VERIFIED_E2",
        evidence={"witness_families_mask": 1, "patched_control_executed": 0,
                  "patched_control": "NOT_RUN"},
    )
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.setattr(sumg, "_parity_stores_enabled", lambda: False)
    sumg.ingest_verified_finding_and_recompute_priors(
        tmp_path,
        _finding("E2_TECHNICAL", run_id="run-weak-1", package_digest="f" * 64,
                 checkpoint=341905794),
    )
    ledger = json.loads(
        (tmp_path / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert ledger["evidence_tier"] == "E1_UNVERIFIED_CLAIM"
    reason = ledger["tier_authority"]["reason"]
    assert "witness_families_mask not dual-family" in reason
    assert "patched_control!=ZERO_LOSS_PASS" in reason


def test_r1_claimed_e3_with_only_e2_gate_row_stays_e1(tmp_path, monkeypatch):
    # NEGATIVE: the bound gate authorizes only E2 -- a claimed E3 stays E1
    ipc = tmp_path / "shadow_ipc"
    _gate_bus(
        ipc, job_id="run-e3-1", package_digest="f" * 64, checkpoint=341905794,
        status="VERIFIED_E2",
    )
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.setattr(sumg, "_parity_stores_enabled", lambda: False)
    sumg.ingest_verified_finding_and_recompute_priors(
        tmp_path,
        _finding("E3_VERIFIED", run_id="run-e3-1", package_digest="f" * 64,
                 checkpoint=341905794),
    )
    ledger = json.loads(
        (tmp_path / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert ledger["evidence_tier"] == "E1_UNVERIFIED_CLAIM"
    assert ledger["claimed_evidence_tier_unverified"] == "E3_VERIFIED"


def test_r1_fully_bound_e3_gate_row_with_signoff_is_authorized(tmp_path, monkeypatch):
    # POSITIVE: a fully bound VERIFIED_E3 row WITH signoff and >100 USD delta
    ipc = tmp_path / "shadow_ipc"
    _gate_bus(
        ipc, job_id="run-e3-ok", package_digest="f" * 64, checkpoint=341905794,
        status="VERIFIED_E3",
        evidence={"verifier_signoff": 1, "net_delta_usd": 250.0},
    )
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.setattr(sumg, "_parity_stores_enabled", lambda: False)
    sumg.ingest_verified_finding_and_recompute_priors(
        tmp_path,
        _finding("E3_VERIFIED", run_id="run-e3-ok", package_digest="f" * 64,
                 checkpoint=341905794),
    )
    ledger = json.loads(
        (tmp_path / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert ledger["evidence_tier"] == "E3_VERIFIED"
    assert ledger["tier_authority"]["authority"] == "GATE_READER_VERIFIED"


# ---------------------------------------------------------------------------
# R2: drain cursor gap -- a failed row must never be lost
# ---------------------------------------------------------------------------
def _r2_bus(ipc: Path, count: int) -> None:
    con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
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
                (f"r2-{i:04d}", "F", "t", "m::f", "d", "UNPROVEN", 0.0,
                 f"{i:064x}", 1000 + i)
                for i in range(count)
            ],
        )
        con.commit()
    finally:
        con.close()


def test_r2_row_fail_gap_does_not_lose_the_failed_row(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    _r2_bus(ipc, 4)
    failed = {"r2-0000"}

    def fake_process(bus_path, memory_dir, *, ipc_dir=None, run_id="", parent_event_id=""):
        if str(run_id) in failed:
            return {"ok": False, "status": "GRAPH_COMMIT_FAILED", "run_id": str(run_id)}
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

    first = sumg.process_pending_framework_observation_events(
        ipc / "shadow_ipc_bus.sqlite3", tmp_path, ipc_dir=ipc, limit=8, page_size=64
    )
    # NEGATIVE (the old bug): row1 failed while row2 PROCESSED and the cursor
    # advanced past row1 -> the next drain was empty and row1 was lost.
    # R3/CodeRabbit: later rows MUST still be processed, but the durable cursor
    # stays BEFORE the failed row so it is retried, never silently dropped.
    assert first["results"][0]["status"] == "GRAPH_COMMIT_FAILED"
    assert first["results"][1]["status"] == "PROCESSED"
    assert first["processed"] == 3
    cursor_after_first = first["drain_cursor_rowid"]
    assert cursor_after_first == 0  # no contiguous processed prefix: cursor does not move

    # The failed row stays retryable: healing it lets the next drain consume
    # only that remaining row; already processed later rows are not duplicated.
    failed.clear()
    second = sumg.process_pending_framework_observation_events(
        ipc / "shadow_ipc_bus.sqlite3", tmp_path, ipc_dir=ipc, limit=8, page_size=64
    )
    assert second["processed"] == 1
    assert all(r["status"] == "PROCESSED" for r in second["results"])
    assert second["drain_cursor_rowid"] > cursor_after_first


# ---------------------------------------------------------------------------
# R3: pagination, versioned read/ack, caps incl. coalesce, durability
# ---------------------------------------------------------------------------
def test_r3_replay_reads_record_4097_and_beyond(tmp_path):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    total = 4097 + 64
    for i in range(total):
        sumg._pkg161_durable_outbox_append(
            outbox, assignment_id=f"OBS-pg-{i:05d}", run_id=f"pg-{i}",
            reward_kind="REWARD_COMMITTED", reward_value=0.0, package_digest="",
            payload={"replay_event": None, "commit_reward": False, "i": i},
            fencing_token="tp", event_class="OBSERVATION",
        )
    # NEGATIVE (the old bug): a single 4096-record read NEVER saw record
    # 4097.  The replay now paginates the WHOLE log.
    state_path = tmp_path / "persistent_bandit_state.json"
    res = sumg._pkg161_durable_outbox_replay_rewards(outbox, state_path)
    assert res["status"] == "NOTHING_TO_REPLAY"  # no committed rewards inside
    assert res["records"] == total  # every record scanned incl. 4097th


def test_r3_reader_cursor_sees_coalesced_version_at_old_offset(tmp_path):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-A", run_id="ra", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 1},
        fencing_token="tv", event_class="CONTROL",
    )
    sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="OBS-B", run_id="rb", reward_kind="REWARD_COMMITTED",
        reward_value=0.0, package_digest="", payload={"x": 1},
        fencing_token="tv", event_class="OBSERVATION",
    )
    rows = sumg._pkg161_durable_outbox_read(outbox)
    offset_a, offset_b = rows[0]["offset_id"], rows[1]["offset_id"]
    # the consumer has read AND consumed (acked, version 1) both records;
    # its offset cursor now sits at/after OBS-B
    for row in rows:
        assert sumg._pkg161_durable_outbox_ack(
            outbox, offset_id=row["offset_id"], fencing_token="tv", version=1
        )["status"] == "ACKED"
    # coalesce updates CTL-A IN PLACE (version 2, ack reset) at the OLD offset
    coalesced = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-A", run_id="ra", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 2},
        fencing_token="tv", event_class="CONTROL",
    )
    assert coalesced["status"] == "COALESCED" and coalesced["version"] == 2
    # NEGATIVE (the old bug): 'offset_id > cursor' missed this update.
    # The at-least-once reader re-delivers the un-acked NEW VERSION at the
    # old offset; the already-acked OBS-B (still version 1) is NOT
    # re-delivered.
    seen = sumg._pkg161_durable_outbox_read(outbox, after_offset=offset_b)
    assert [r["assignment_id"] for r in seen] == ["CTL-A"]
    assert seen[0]["version"] == 2 and seen[0]["payload"]["tick"] == 2
    # and a plain offset-only reader (old semantics) would have seen NOTHING
    # -- pinned by the same query without the un-acked clause:
    con = sqlite3.connect(str(outbox))
    try:
        missed = con.execute(
            "SELECT COUNT(*) FROM pkg161_observation_outbox WHERE offset_id > ?",
            (offset_b,),
        ).fetchone()[0]
    finally:
        con.close()
    assert missed == 0


def test_r3_old_ack_cannot_confirm_new_version(tmp_path):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    first = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-ACK", run_id="rack", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 1},
        fencing_token="ta", event_class="CONTROL",
    )
    offset, version1 = first["offset_id"], first["version"]
    assert sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=offset, fencing_token="ta", version=version1
    )["status"] == "ACKED"
    # coalesce moves the row to version 2 and RESETS the ack
    sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-ACK", run_id="rack", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 2},
        fencing_token="ta", event_class="CONTROL",
    )
    row = sumg._pkg161_durable_outbox_read(outbox)[0]
    assert row["version"] == 2 and row["acked"] is False
    # NEGATIVE: the OLD (version-1) ACK must NOT confirm the new version 2
    # (the coalesce reset the ack, so the moved row rejects the stale version
    # -- same contract, precise status for the un-acked moved row)
    stale = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=offset, fencing_token="ta", version=version1
    )
    assert stale["status"] == "VERSION_MISMATCH_ACK_REJECTED"
    row = sumg._pkg161_durable_outbox_read(outbox)[0]
    assert row["acked"] is False  # still un-acked: the new version needs its own ack
    fresh = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=offset, fencing_token="ta", version=2
    )
    assert fresh["status"] == "ACKED"
    row = sumg._pkg161_durable_outbox_read(outbox)[0]
    assert row["acked"] is True


def test_r3_coalesce_cannot_bypass_byte_cap(tmp_path, monkeypatch):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_BYTES", "1024")
    sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-CAP", run_id="rcap", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 1},
        fencing_token="tc", event_class="CONTROL",
    )
    # NEGATIVE (the old bug): the coalesce UPDATE bypassed the byte cap and
    # could store an arbitrarily large payload at a fixed row count.  Now the
    # oversized coalesce is refused with bounded backpressure (retryable).
    refused = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-CAP", run_id="rcap", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"blob": "x" * 4096},
        fencing_token="tc", event_class="CONTROL",
    )
    assert refused["status"] == "BACKPRESSURE"
    assert "coalesce payload would exceed" in refused["reason"]
    assert int(refused["retry_after_ms"]) >= 500
    # the stale (small) record is still there, unchanged and retryable
    row = sumg._pkg161_durable_outbox_read(outbox)[0]
    assert row["version"] == 1 and row["payload"]["tick"] == 1
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_BYTES")


def test_r3_never_drop_over_caps_is_backpressure_not_append(tmp_path, monkeypatch):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    # counterexample from the review: cap 1 row / 1024 bytes, a 2017-byte
    # WITNESS record was APPENDED anyway.  Now: bounded BACKPRESSURE.
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_ROWS", "1")
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_BYTES", "1024")
    first = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="W-FIRST", run_id="rw1", reward_kind="WITNESS",
        reward_value=0.0, package_digest="", payload={"i": 1},
        fencing_token="tw", event_class="WITNESS",
    )
    assert first["status"] == "APPENDED"
    second = sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="W-SECOND", run_id="rw2", reward_kind="WITNESS",
        reward_value=0.0, package_digest="", payload={"blob": "y" * 2017},
        fencing_token="tw", event_class="WITNESS",
    )
    assert second["status"] == "BACKPRESSURE"
    assert "row cap" in second["reason"] or "byte cap" in second["reason"]
    assert int(second["retry_after_ms"]) >= 500
    rows = sumg._pkg161_durable_outbox_read(outbox)
    assert len(rows) == 1  # nothing admitted beyond the caps, nothing deleted
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_ROWS")
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_BYTES")


def test_r3_outbox_commits_with_synchronous_full(tmp_path):
    """Durability honesty: the durable intent anchor commits with
    synchronous=FULL (power-loss durable commit BEFORE the effect/ACK); the
    volatile /dev/shm bus keeps NORMAL as the rebuildable cache.  Verified
    via the connection pragma observable during an append."""
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    observed = {}
    real_connect = sqlite3.connect

    class _ConWrapper:
        def __init__(self, inner):
            self._inner = inner

        def execute(self, sql, *a, **k):
            if isinstance(sql, str) and sql.strip().upper().startswith("PRAGMA SYNCHRONOUS"):
                observed.setdefault("sync_pragmas", []).append(sql.strip().upper())
            return self._inner.execute(sql, *a, **k)

        def __getattr__(self, name):
            return getattr(self._inner, name)

    def wrapped_connect(*a, **k):
        return _ConWrapper(real_connect(*a, **k))

    import builtins

    orig_sqlite3 = sumg.sqlite3
    class _Sqlite3Proxy:
        connect = staticmethod(wrapped_connect)
        Error = orig_sqlite3.Error
        OperationalError = orig_sqlite3.OperationalError
    sumg.sqlite3 = _Sqlite3Proxy
    try:
        res = sumg._pkg161_durable_outbox_append(
            outbox, assignment_id="OBS-FULL", run_id="rfull",
            reward_kind="REWARD_COMMITTED", reward_value=0.0, package_digest="",
            payload={"commit_reward": False}, fencing_token="tf",
            event_class="OBSERVATION",
        )
        assert res["status"] == "APPENDED"
    finally:
        sumg.sqlite3 = orig_sqlite3
    assert any("FULL" in p for p in observed.get("sync_pragmas", [])), observed

def test_r3_replay_pagination_never_repeats_a_page(tmp_path):
    """PKG162-R3 regression (coordinator probe): looping the at-least-once
    live-read condition re-delivered the SAME 512-row page forever (cursor
    never advanced -> hang/OOM).  The replay now uses the STRICT offset
    keyset scan; this test detects any repetition IMMEDIATELY (bounded call
    count + strict progress assertion) instead of hanging."""
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    total = 513 + 64  # more than one 512 page
    for i in range(total):
        sumg._pkg161_durable_outbox_append(
            outbox, assignment_id=f"OBS-pgr-{i:05d}", run_id=f"pgr-{i}",
            reward_kind="REWARD_COMMITTED", reward_value=0.0, package_digest="",
            payload={"replay_event": None, "commit_reward": False, "i": i},
            fencing_token="tp", event_class="OBSERVATION",
        )
    calls = {"n": 0, "last_end": 0}

    real_scan = sumg._pkg161_durable_outbox_scan

    def counting_scan(outbox_db, **kwargs):
        calls["n"] += 1
        if calls["n"] > 16:  # bounded abort: a repetition bug would hang, not OOM
            raise AssertionError(
                f"replay pagination exceeded 16 scan calls (repetition suspected)"
            )
        page = real_scan(outbox_db, **kwargs)
        if page:
            end = int(page[-1]["offset_id"])
            if end <= calls["last_end"]:
                raise AssertionError(
                    f"replay pagination repeated a page (end {end} <= cursor"
                    f" {calls['last_end']})"
                )
            calls["last_end"] = end
        return page

    sumg._pkg161_durable_outbox_scan = counting_scan
    try:
        res = sumg._pkg161_durable_outbox_replay_rewards(
            outbox, tmp_path / "persistent_bandit_state.json"
        )
    finally:
        sumg._pkg161_durable_outbox_scan = real_scan
    assert res["records"] == total  # every record incl. beyond the first page
    assert calls["n"] <= (total // 512) + 2  # bounded calls, strict progress each


def test_r3_unversioned_ack_cannot_confirm_coalesced_row(tmp_path):
    """PKG162-R3: an ack WITHOUT a version must not blindly confirm a row
    that was coalesced to a newer version (the ack must bind to the version
    the consumer actually read)."""
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-NV", run_id="rnv", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 1},
        fencing_token="tn", event_class="CONTROL",
    )
    offset = sumg._pkg161_durable_outbox_read(outbox)[0]["offset_id"]
    # coalesce to version 2 (ack reset)
    sumg._pkg161_durable_outbox_append(
        outbox, assignment_id="CTL-NV", run_id="rnv", reward_kind="CONTROL",
        reward_value=0.0, package_digest="", payload={"tick": 2},
        fencing_token="tn", event_class="CONTROL",
    )
    # NEGATIVE: an un-versioned ack on the moved row is refused
    unversioned = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=offset, fencing_token="tn"
    )
    assert unversioned["status"] == "STALE_VERSION_ACK_REJECTED"
    row = sumg._pkg161_durable_outbox_read(outbox)[0]
    assert row["acked"] is False
    # the version-bound ack of the actually-read version 2 confirms it
    bound = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=offset, fencing_token="tn", version=2
    )
    assert bound["status"] == "ACKED"

