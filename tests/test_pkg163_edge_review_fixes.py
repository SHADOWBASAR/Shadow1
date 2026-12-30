"""PKG163-EDGE-REVIEW-FIX focused regression tests (2026-12-29).

Covers the five CONFIRMED fresh CodeRabbit edge-review findings:

1. verified findings ledger: the latest-per-key read, the tier rank
   comparison and the append form ONE serialized decision under
   '_verified_findings_ledger_lock' (a parallel lower-tier append can no
   longer land after a promotion and silently roll the recorded tier back).
2. bounded drain selection: retry-exhausted (capped) rows no longer consume
   the whole selection budget (fresh rows behind a poison prefix stay
   selectable and are processed; capped rows remain unprocessed and
   unacknowledged and are still reported per pass as RETRY_CAP_REACHED).
3. durable outbox append: the dedup read, the admission capacity check and
   the append run in ONE 'BEGIN IMMEDIATE' write transaction (parallel
   writers can no longer both pass the caps check, and same-assignment
   writers no longer race onto the UNIQUE constraint).
4. the CONFIGURED durable outbox directory is validated before any write
   (a SHADOW_DURABLE_OUTBOX_ROOT pointing at a file fails closed with an
   actionable error instead of an opaque mkdir crash).
5. 'compare_jetson_sheaf_readback' handles EMPTY reference vectors before
   the max calculations (0-row Laplacian artifacts embed an empty CPU
   reference; the vacuous comparison matches like the verify path).

Honest scope notes:
- The E2_TECHNICAL tier inside the ledger race tests is produced by a
  MONKEYPATCHED authoritative-readback seam purely to exercise the
  serialization logic; no real gate authority, E2 or E3 acceptance is
  claimed anywhere in this file (E1 observation scope only).
- All stores are isolated tmp_path fixtures; no production service,
  deployment, Mainnet transaction, database reset or graph store is opened.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import edge_memory.sync_unified_multi_graph as sumg  # noqa: E402
import edge_memory.live_graph_analytics_and_sheaf_mutator as sheaf  # noqa: E402


@pytest.fixture(autouse=True)
def _bounded_outbox_test_env(monkeypatch):
    """Isolated, bounded outbox caps for every test in this module."""
    monkeypatch.setenv("SHADOW_OUTBOX_DISK_RESERVE_BYTES", "1048576")
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_ROWS", raising=False)
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_BYTES", raising=False)
    monkeypatch.delenv("SHADOW_DURABLE_OUTBOX_ROOT", raising=False)
    monkeypatch.delenv("SHADOW_DRAIN_MAX_RETRY_ATTEMPTS", raising=False)


def _append(outbox: Path, assignment_id: str, **overrides):
    kwargs = {
        "assignment_id": assignment_id,
        "run_id": "run-" + assignment_id,
        "reward_kind": "REWARD_WITHHELD",
        "reward_value": 0.0,
        "package_digest": "d" * 64,
        "payload": {"phase": "intent", "commit_reward": False, "replay_event": None},
        "fencing_token": "fence-" + assignment_id,
        "event_class": "OBSERVATION",
    }
    kwargs.update(overrides)
    return sumg._pkg161_durable_outbox_append(outbox, **kwargs)


def _unacked_count(outbox: Path) -> int:
    con = sqlite3.connect(str(outbox), timeout=5.0)
    try:
        con.execute("PRAGMA busy_timeout=5000")
        return int(con.execute(
            "SELECT COUNT(*) FROM pkg161_observation_outbox WHERE acked = 0"
        ).fetchone()[0])
    finally:
        con.close()


# ---------------------------------------------------------------------------
# (1) verified findings ledger: serialized rank comparison + append
# ---------------------------------------------------------------------------
def test_ledger_lock_mutually_excludes_and_serializes_visibility(tmp_path):
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    lock_path = tmp_path / "verified_findings_ledger.jsonl.append.lock"
    appended = threading.Event()
    release = threading.Event()

    def holder():
        with sumg._verified_findings_ledger_lock(ledger):
            with open(ledger, "a", encoding="utf-8") as lf:
                lf.write(json.dumps({"canonical_finding_key": "A"}) + "\n")
            appended.set()
            release.wait(3.0)

    t = threading.Thread(target=holder)
    t.start()
    assert appended.wait(2.0), "holder must append inside the lock"

    # The second acquisition must WAIT for the holder (mutual exclusion) and
    # must then see the holder's already-committed append (serialized
    # read-compare-append visibility).
    t0 = time.monotonic()
    with sumg._verified_findings_ledger_lock(ledger):
        waited = time.monotonic() - t0
        lines = [
            json.loads(x)
            for x in ledger.read_text(encoding="utf-8").splitlines()
            if x.strip()
        ]
        assert any(rec.get("canonical_finding_key") == "A" for rec in lines)
    release.set()
    t.join(5.0)
    assert not t.is_alive()
    assert waited >= 0.5, "second acquisition must block while the lock is held"
    assert not lock_path.exists(), "lock file must be removed after release"


def test_ledger_lock_breaks_stale_and_times_out_fail_closed(tmp_path, monkeypatch):
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    lock_path = tmp_path / "verified_findings_ledger.jsonl.append.lock"

    # A stale lock (older than the 300s window) is broken and reclaimed.
    lock_path.write_text("0", encoding="utf-8")
    stale = time.time() - 3600.0
    os.utime(str(lock_path), (stale, stale))
    with sumg._verified_findings_ledger_lock(ledger):
        assert lock_path.exists()
    assert not lock_path.exists()

    # A genuinely HELD lock times out fail-closed: the append decision is
    # never silently skipped.
    monkeypatch.setattr(sumg, "PKG163_LEDGER_LOCK_TIMEOUT_SECONDS", 0.3)
    held = threading.Event()

    def holder():
        with sumg._verified_findings_ledger_lock(ledger):
            held.set()
            time.sleep(1.2)

    t = threading.Thread(target=holder)
    t.start()
    assert held.wait(2.0)
    with pytest.raises(RuntimeError, match="ledger append lock"):
        with sumg._verified_findings_ledger_lock(ledger):
            raise AssertionError("must never acquire a held lock")
    t.join(5.0)
    assert not t.is_alive()
    assert not lock_path.exists()


def _ledger_finding(tier: str, detector: str) -> dict:
    return {
        "protocol": "Sui",
        "module": "cetus_clmm",
        "function": "pool::swap",
        "detector": detector,
        "evidence_tier": tier,
        "net_extraction_usd": 0.0,
        "summary": "pkg163 edge review race probe",
        "frameworks": [],
    }


@pytest.fixture
def _ingest_seams(monkeypatch):
    """Focus the ledger race tests on the read/compare/append decision.

    The authoritative readback is a TEST SEAM (no real gate authority is
    claimed); the graph merge/recompute stages are stubbed because they are
    not under test here.
    """
    monkeypatch.setattr(
        sumg,
        "_authoritative_evidence_tier_readback",
        lambda memory_dir, finding: (
            {"authorized_tier": "E2_TECHNICAL", "authoritative_net_delta_usd": None}
            if str(finding.get("evidence_tier", "")).upper().startswith("E2")
            else {"authorized_tier": None}
        ),
    )
    monkeypatch.setattr(sumg, "_parity_stores_enabled", lambda: False)
    monkeypatch.setattr(
        sumg,
        "load_and_merge_persisted_dual_graph",
        lambda memory_dir, patterns=None, calibrations=None: ([], [], {
            "graph_load_state": "pkg163_edge_review_test_stub",
        }),
    )
    monkeypatch.setattr(
        sumg,
        "recompute_leontief_priors_from_graph",
        lambda memory_dir, dg_nodes, dg_edges, **kwargs: {"status": "ok", "stub": True},
    )


def test_ingest_promotion_dedup_and_downgrade_refusal(tmp_path, _ingest_seams):
    memory_dir = tmp_path / "ledger-mem"
    ledger = memory_dir / "verified_findings_ledger.jsonl"

    first = sumg.ingest_verified_finding_and_recompute_priors(
        memory_dir, _ledger_finding("E1_UNVERIFIED_CLAIM", "oracle_lag")
    )
    assert first["appended_to_ledger"] is True
    assert first["effective_tier"] == "E1_UNVERIFIED_CLAIM"

    promoted = sumg.ingest_verified_finding_and_recompute_priors(
        memory_dir, _ledger_finding("E2_TECHNICAL", "oracle_lag")
    )
    assert promoted["appended_to_ledger"] is True
    assert promoted["effective_tier"] == "E2_TECHNICAL"
    assert promoted["promoted_from_evidence_tier"] == "E1_UNVERIFIED_CLAIM"

    # same-tier re-ingest is a dedup, and a lower tier can never roll the
    # recorded tier back (no append, latest stays E2)
    dup = sumg.ingest_verified_finding_and_recompute_priors(
        memory_dir, _ledger_finding("E2_TECHNICAL", "oracle_lag")
    )
    assert dup["appended_to_ledger"] is False
    downgrade = sumg.ingest_verified_finding_and_recompute_priors(
        memory_dir, _ledger_finding("E1_UNVERIFIED_CLAIM", "oracle_lag")
    )
    assert downgrade["appended_to_ledger"] is False
    assert downgrade["effective_tier"] == "E2_TECHNICAL"

    lines = [x for x in ledger.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(lines) == 2, "only the fresh record and the promotion are appended"
    latest = sumg._read_latest_verified_finding_records(ledger)
    key = next(iter(latest))
    assert latest[key]["evidence_tier"] == "E2_TECHNICAL"


def test_parallel_ingest_never_rolls_back_a_promotion(tmp_path, _ingest_seams):
    memory_dir = tmp_path / "ledger-race"
    memory_dir.mkdir(parents=True)
    ledger = memory_dir / "verified_findings_ledger.jsonl"

    for round_idx in range(5):
        detector = "oracle_lag_r" + str(round_idx)
        barrier = threading.Barrier(2)
        errors: list = []

        def _ingest(tier: str) -> None:
            try:
                barrier.wait(timeout=5.0)
                sumg.ingest_verified_finding_and_recompute_priors(
                    memory_dir, _ledger_finding(tier, detector)
                )
            except Exception as exc:  # pragma: no cover - reported below
                errors.append(exc)

        t_e2 = threading.Thread(target=_ingest, args=("E2_TECHNICAL",))
        t_e1 = threading.Thread(target=_ingest, args=("E1_UNVERIFIED_CLAIM",))
        t_e2.start()
        t_e1.start()
        t_e2.join(15.0)
        t_e1.join(15.0)
        assert not t_e1.is_alive() and not t_e2.is_alive()
        assert errors == [], "round " + str(round_idx) + " ingest errors: " + repr(errors)

        latest = sumg._read_latest_verified_finding_records(ledger)
        matching = [
            rec for rec in latest.values()
            if rec.get("detector") == detector
        ]
        assert len(matching) == 1
        # Under ANY interleaving the serialized decision guarantees: once the
        # E2 promotion is appended, a parallel E1 ingest can no longer append
        # after it (the old unserialized window could leave E1 as the LAST
        # line, silently rolling the recorded tier back).
        assert matching[0]["evidence_tier"] == "E2_TECHNICAL", (
            "round " + str(round_idx) + " downgraded to "
            + str(matching[0]["evidence_tier"])
        )


# ---------------------------------------------------------------------------
# (2) bounded drain selection: capped rows must not eat the budget
# ---------------------------------------------------------------------------
def _make_bus(tmp_path: Path) -> Path:
    ipc = tmp_path / "shm_ipc"
    ipc.mkdir(exist_ok=True)
    bus = ipc / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS ipc_framework_observations"
            " (run_id TEXT NOT NULL, source_sha256 TEXT NOT NULL)"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS ipc_observation_event_state"
            " (event_id TEXT PRIMARY KEY, status TEXT NOT NULL)"
        )
        for idx in (1, 2, 3):
            con.execute(
                "INSERT INTO ipc_framework_observations (run_id, source_sha256)"
                " VALUES (?, ?)",
                ("run-" + str(idx), "s" * 64),
            )
        con.commit()
    finally:
        con.close()
    return bus


def test_drain_selection_skips_retry_capped_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_DRAIN_MAX_RETRY_ATTEMPTS", "2")
    bus = _make_bus(tmp_path)
    memory_dir = tmp_path / "mem"
    identity = sumg._pkg161_bus_identity(bus)
    bus_uuid = str(identity["bus_uuid"])

    # rowid 1 hits the retry cap through the PRODUCTION retry recorder
    for _ in range(2):
        receipt = sumg._pkg161_drain_retry_record(
            bus, bus_uuid, 1, "run-1", "GRAPH_COMMIT_FAILED", success=False
        )
    assert receipt["capped"] is True

    capped = sumg._pkg161_drain_retry_capped_rowids(bus, bus_uuid)
    assert capped == {1}

    calls: list = []

    def _fake_process(bus_path, mem_dir, *, ipc_dir=None, run_id="", parent_event_id=""):
        calls.append(str(run_id))
        return {"ok": True, "status": "PROCESSED", "run_id": str(run_id)}

    monkeypatch.setattr(sumg, "process_framework_observation_event", _fake_process)

    # limit=1: the capped row must NOT consume the budget -- the FIRST
    # actionable row (run-2) is selected AND processed (the old selection
    # starved forever behind a capped poison prefix: run-2 was never
    # reached).  The capped row is still REPORTED as RETRY_CAP_REACHED
    # (bounded stub), never processed and never acked.
    res = sumg.process_pending_framework_observation_events(bus, memory_dir, limit=1)
    assert res["status"] == "DRAINED"
    assert res["retry_capped_skipped"] >= 1
    statuses = {r["run_id"]: r["status"] for r in res["results"]}
    assert statuses.get("run-1") == "RETRY_CAP_REACHED"
    assert statuses.get("run-2") == "PROCESSED"
    assert res["processed"] == 1
    assert calls == ["run-2"], "the capped row must never reach the processor"

    # the capped row is never acked/dropped: its retry bookkeeping persists
    # and the attempts stay capped (no further retry writes for the stub)
    lookup = sumg._pkg161_drain_retry_lookup(bus, bus_uuid, 1)
    assert int(lookup["attempts"]) == 2


def test_drain_selection_fifo_order_without_capped_rows(tmp_path, monkeypatch):
    bus = _make_bus(tmp_path)
    memory_dir = tmp_path / "mem"

    def _fake_process(bus_path, mem_dir, *, ipc_dir=None, run_id="", parent_event_id=""):
        return {"ok": True, "status": "PROCESSED", "run_id": str(run_id)}

    monkeypatch.setattr(sumg, "process_framework_observation_event", _fake_process)
    res = sumg.process_pending_framework_observation_events(bus, memory_dir, limit=2)
    assert res["status"] == "DRAINED"
    assert res["retry_capped_skipped"] == 0
    assert [r["run_id"] for r in res["results"]] == ["run-1", "run-2"]
    assert res["processed"] == 2


# ---------------------------------------------------------------------------
# (3) outbox append: capacity check + append in ONE write transaction
# ---------------------------------------------------------------------------
def test_outbox_parallel_appends_respect_row_cap(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_ROWS", "4")
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    results: list = []
    errors: list = []
    lock = threading.Lock()

    def _worker(idx: int) -> None:
        try:
            res = _append(outbox, "OBS-par-" + str(idx))
            with lock:
                results.append(res["status"])
        except Exception as exc:  # pragma: no cover - reported below
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30.0)
    assert not any(t.is_alive() for t in threads)
    assert errors == [], "parallel append errors: " + repr(errors)

    # ONE write transaction per admission decision: exactly max_rows records
    # are admitted, every further writer honestly sees the cap and gets
    # BACKPRESSURE (the old check-then-act window could admit beyond cap).
    assert sorted(results) == ["APPENDED"] * 4 + ["BACKPRESSURE"] * 6, results
    assert _unacked_count(outbox) <= 4


def test_outbox_parallel_same_assignment_never_races_unique(tmp_path):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    results: list = []
    errors: list = []
    lock = threading.Lock()

    def _worker(_: int) -> None:
        try:
            res = _append(outbox, "OBS-same")
            with lock:
                results.append(res["status"])
        except Exception as exc:  # pragma: no cover - reported below
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30.0)
    assert not any(t.is_alive() for t in threads)
    assert errors == [], "same-assignment race errors: " + repr(errors)

    # The dedup read is inside the SAME write transaction: exactly one row is
    # appended and every parallel replay resolves to a clean DUPLICATE (the
    # old window could race two INSERTs onto the UNIQUE constraint).
    assert sorted(results) == ["APPENDED"] + ["DUPLICATE"] * 5, results
    assert _unacked_count(outbox) == 1


def test_outbox_sequential_backpressure_semantics_preserved(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_ROWS", "1")
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    first = _append(outbox, "OBS-seq-1")
    assert first["status"] == "APPENDED"
    second = _append(outbox, "OBS-seq-2")
    assert second["status"] == "BACKPRESSURE"
    assert "retry_after_ms" in second and int(second["retry_after_ms"]) >= 0
    assert _unacked_count(outbox) == 1
    # an identical replay of the ADMITTED record is still a DUPLICATE, never
    # a second row
    replay = _append(outbox, "OBS-seq-1")
    assert replay["status"] == "DUPLICATE"
    assert _unacked_count(outbox) == 1


# ---------------------------------------------------------------------------
# (4) configured outbox directory validated before writing
# ---------------------------------------------------------------------------
def test_outbox_rejects_file_as_configured_root(tmp_path, monkeypatch):
    root_file = tmp_path / "misconfigured_root"
    root_file.write_text("i am a file, not a directory", encoding="utf-8")
    monkeypatch.setenv("SHADOW_DURABLE_OUTBOX_ROOT", str(root_file))

    outbox = sumg._pkg161_durable_outbox_path(tmp_path / "ipc")
    assert outbox.parent == root_file
    with pytest.raises(ValueError, match="not a directory"):
        _append(outbox, "OBS-bad-root")
    # the retry recorder validates the SAME configured directory
    bus = tmp_path / "shm_ipc" / "shadow_ipc_bus.sqlite3"
    with pytest.raises(ValueError, match="not a directory"):
        sumg._pkg161_drain_retry_record(bus, "uuid", 1, "run-1", "X", success=False)
    # nothing was written or created by the failed attempts
    assert root_file.read_text(encoding="utf-8") == "i am a file, not a directory"
    assert not (tmp_path / "shm_ipc").exists()


def test_outbox_accepts_valid_configured_root(tmp_path, monkeypatch):
    root_dir = tmp_path / "ok_root"
    monkeypatch.setenv("SHADOW_DURABLE_OUTBOX_ROOT", str(root_dir))
    outbox = sumg._pkg161_durable_outbox_path(tmp_path / "ipc")
    assert outbox.parent == root_dir
    res = _append(outbox, "OBS-ok-root")
    assert res["status"] == "APPENDED"
    assert (root_dir / "pkg161_observation_outbox.sqlite3").is_file()


# ---------------------------------------------------------------------------
# (5) empty reference vectors before max calculations (Jetson readback)
# ---------------------------------------------------------------------------
def test_compare_readback_empty_reference_vector():
    # a 0-row Laplacian legitimately embeds an EMPTY CPU reference
    lap = sp.csr_matrix((0, 3))
    artifact = sheaf.build_jetson_cusparse_sheaf_artifact(
        {"laplacian_operator": lap},
        "gen-empty-reference",
        "synthetic",
        sample_rhs=np.array([0.1, 0.2, 0.3]),
    )
    blob = artifact["serialized"]

    # the verify path already treats the empty reference as a vacuous match;
    # compare must do the SAME instead of raising on np.max(zero-size)
    verified = sheaf.verify_jetson_cusparse_sheaf_artifact(blob, artifact["digest"])
    assert verified["valid"] is True

    readback = sheaf.compare_jetson_sheaf_readback(blob, np.zeros(0))
    assert readback["matches"] is True
    assert readback["max_abs_diff"] == 0.0
    assert readback["expected_len"] == 0
    assert readback["observed_len"] == 0
    assert readback["jetson_readback"] == "pass"
    assert readback["productive_activation"] is False


def test_compare_readback_nonempty_controls_unchanged():
    dense = np.array([[1.0, -1.0], [-1.0, 1.0]])
    lap = sp.csr_matrix(dense)
    rhs = np.array([0.3, -0.7])
    artifact = sheaf.build_jetson_cusparse_sheaf_artifact(
        {"laplacian_operator": lap},
        "gen-2x2-control",
        "synthetic",
        sample_rhs=rhs,
    )
    blob = artifact["serialized"]

    cpu = np.asarray(lap @ rhs, dtype=np.float64)
    ok = sheaf.compare_jetson_sheaf_readback(blob, cpu)
    assert ok["matches"] is True
    assert ok["max_abs_diff"] <= 1e-10
    assert ok["jetson_readback"] == "pass"

    tampered = cpu.copy()
    tampered[0] += 1.0
    bad = sheaf.compare_jetson_sheaf_readback(blob, tampered)
    assert bad["matches"] is False
    assert bad["max_abs_diff"] >= 1.0
    assert bad["jetson_readback"] == "fail"

    # shape mismatch stays an honest fail with max_abs_diff None
    mismatch = sheaf.compare_jetson_sheaf_readback(blob, np.zeros(3))
    assert mismatch["matches"] is False
    assert mismatch["max_abs_diff"] is None
