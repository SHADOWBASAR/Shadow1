"""PKG163-R2 scheduler state-review fixes (SDOA DeepSeek, bounded final round).

Focused negative tests for the exact r2 defects in src/sui_audit_workflow/scheduler.py:
- #31 directory-fsync failure must never be acknowledged durable; a duplicate
      must not become durable merely because a state_path is configured.
- #34 the generation reset is part of the locked load-reset-save transaction
      and is not discarded by the next durable commit's reload.
- #35 the state lock carries an ownership token and is never stolen by age
      alone; release only removes the owner's own token.
- #37 save_state builds/checks the payload under the lock and rejects a stale
      expected_state_write_count before os.replace.
- #44 the Gate-B receipt is bound to the observation generation+revision, not
      only its package_id.
- #28 the reward generation must exactly match the live target package digest.
- #43 two concurrent publishers are serialized per target and an older
      timestamp can never overwrite the newer document or SQLite row.
- #33/#42 a loaded V must be Cholesky positive definite and constructor,
      loader and solver share one ridge floor (exactly 1e-12).

All stores are isolated under tmp_path. Rewards are explicit TEST FIXTURES
committed through the real API; production code never invents them. No VM,
network, project DB/graph or productive activation is touched.
E2=0, E3=0, full_loop_accepted=false.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pytest

from research.quality_atlas.release_learning import (
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from src.sui_audit_workflow import scheduler as scheduler_mod
from src.sui_audit_workflow.scheduler import (
    GATE_B_CONTROL_BINDING,
    GATE_B_RECEIPT_SCHEMA_VERSION,
    LINUCB_CONTEXT_DIM,
    LINUCB_SPD_FLOOR,
    ContextualLinUcbBandit,
    EconomicConservationObservation,
    EventResetUcbBandit,
    _linucb_identity,
    _linucb_solve_spd,
    build_persistent_reward_control_assignment,
    gate_b_receipt_provenance_sha256,
    load_linucb_state,
    validate_gate_b_receipt_observation_scope,
)

ARM = "Movy_Concolic"
PACKAGE_A = "a" * 64
PACKAGE_B = "b" * 64
CHECKPOINT = 341_905_794
SNAPSHOT = hashlib.sha256(b"pkg163-scheduler-state-review-fixes").hexdigest()


def _ctx() -> list[float]:
    return [0.1] * LINUCB_CONTEXT_DIM


# ---------------------------------------------------------------------------
# #31 directory fsync + duplicate durability
# ---------------------------------------------------------------------------


def test_r2_31_dir_fsync_failure_is_never_acknowledged_durable(tmp_path, monkeypatch):
    state = tmp_path / "linucb_dir_fsync.json"
    bandit = ContextualLinUcbBandit(state_path=state)
    bandit.register_arm("a", package_digest="d1")

    real_fsync = os.fsync
    calls = {"n": 0}

    def flaky_fsync(fd):
        calls["n"] += 1
        if calls["n"] >= 2:  # call 1 = tmp file fsync, call 2 = directory fsync
            raise OSError("directory fsync failed")
        return real_fsync(fd)

    monkeypatch.setattr(os, "fsync", flaky_fsync)
    with pytest.raises(OSError, match="directory fsync failed"):
        bandit.commit_observation(
            "a", _ctx(), 0.5, ledger_id="DF1", outcome_verified=True, package_digest="d1"
        )
    # No ACK: the in-memory mutation and the ledger entry were rolled back.
    assert bandit.ledger == {}
    assert bandit.commit_sequence == 0
    assert bandit.arms["a"].z_updates == 0
    assert bandit.arms["a"].b == [0.0] * LINUCB_CONTEXT_DIM


def test_r2_31_duplicate_durability_requires_persisted_ledger(tmp_path):
    state = tmp_path / "linucb_dup.json"
    bandit = ContextualLinUcbBandit(state_path=state)
    bandit.register_arm("a", package_digest="d1")
    # A ledger entry that was never persisted: durability must not be inferred
    # from the mere presence of a state_path.
    bandit.ledger["ghost"] = {
        "arm_id": "a",
        "status": "committed",
        "context": list(_ctx()),
        "reward": 0.5,
        "outcome_verified": True,
        "package_digest": "d1",
        "fencing_token": 1,
    }
    bandit.commit_sequence = 1
    ghost_replay = bandit.commit_observation(
        "a", _ctx(), 0.5, ledger_id="ghost", outcome_verified=True, package_digest="d1"
    )
    assert ghost_replay["status"] == "duplicate_no_double_count"
    assert ghost_replay["durable"] is False
    assert not state.exists()

    # A real durable commit IS durable, and its replay is durable too.
    committed = bandit.commit_observation(
        "a", _ctx(), 0.5, ledger_id="real", outcome_verified=True, package_digest="d1"
    )
    assert committed["durable"] is True
    assert state.exists()
    replay = bandit.commit_observation(
        "a", _ctx(), 0.5, ledger_id="real", outcome_verified=True, package_digest="d1"
    )
    assert replay["status"] == "duplicate_no_double_count"
    assert replay["durable"] is True


# ---------------------------------------------------------------------------
# #34 generation reset inside the locked transaction
# ---------------------------------------------------------------------------


def test_r2_34_generation_reset_is_persisted_in_locked_transaction(tmp_path):
    state = tmp_path / "linucb_gen.json"
    bandit = ContextualLinUcbBandit(state_path=state)
    bandit.register_arm("a", package_digest="digest_v1")
    bandit.commit_observation(
        "a", _ctx(), 0.5, ledger_id="P1", outcome_verified=True, package_digest="digest_v1"
    )
    assert bandit.apply_generation_reset("a", "digest_v2") is True

    reloaded = ContextualLinUcbBandit(state_path=state)
    assert reloaded.arms["a"].generation == 1
    assert reloaded.arms["a"].package_digest == "digest_v2"
    assert reloaded.arms["a"].z_updates == 0
    # The reset survived the durable state and is not discarded by a reload.
    with pytest.raises(ValueError, match="stale package digest"):
        reloaded.commit_observation(
            "a", _ctx(), 0.5, ledger_id="P2", outcome_verified=True, package_digest="digest_v1"
        )
    assert reloaded.apply_generation_reset("a", "digest_v2") is False
    ok = reloaded.commit_observation(
        "a", _ctx(), 0.4, ledger_id="P3", outcome_verified=True, package_digest="digest_v2"
    )
    assert ok["status"] == "committed"
    assert ok["durable"] is True
    persisted = load_linucb_state(state)
    assert persisted["arms"]["a"]["generation"] == 1
    assert persisted["arms"]["a"]["package_digest"] == "digest_v2"


# ---------------------------------------------------------------------------
# #35 ownership-token lock, no age-based stealing, owner-token release
# ---------------------------------------------------------------------------


def test_r2_35_lock_not_stolen_solely_by_age(tmp_path):
    lock_path = tmp_path / "owner.lock"
    lock_path.write_text(
        json.dumps({"pid": os.getpid(), "token": "live-owner"}), encoding="utf-8"
    )
    old = 1_000_000.0  # far in the past
    os.utime(lock_path, (old, old))
    with pytest.raises(ValueError, match="could not acquire"):
        ContextualLinUcbBandit._acquire_state_lock(lock_path, timeout_s=0.3, stale_s=0.0)
    # A live owner's lock is never removed by age.
    assert lock_path.exists()
    assert json.loads(lock_path.read_text(encoding="utf-8"))["token"] == "live-owner"


def test_r2_35_lock_breaks_only_when_owner_is_dead(tmp_path, monkeypatch):
    lock_path = tmp_path / "dead.lock"
    lock_path.write_text(
        json.dumps({"pid": 999_999, "token": "dead-owner"}), encoding="utf-8"
    )
    monkeypatch.setattr(scheduler_mod, "_pid_is_alive", lambda pid: False)
    handle = ContextualLinUcbBandit._acquire_state_lock(lock_path, timeout_s=1.0)
    assert lock_path.exists()
    meta = json.loads(lock_path.read_text(encoding="utf-8"))
    assert meta["token"] == handle.token
    ContextualLinUcbBandit._release_state_lock(handle, lock_path)
    assert not lock_path.exists()


def test_r2_35_release_only_removes_the_owner_token(tmp_path):
    lock_path = tmp_path / "release.lock"
    handle = ContextualLinUcbBandit._acquire_state_lock(lock_path, timeout_s=1.0)
    assert lock_path.exists()
    # Another writer replaced the lock; our release must not delete it.
    lock_path.write_text(
        json.dumps({"pid": os.getpid(), "token": "someone-else"}), encoding="utf-8"
    )
    ContextualLinUcbBandit._release_state_lock(handle, lock_path)
    assert lock_path.exists()
    lock_path.unlink()


# ---------------------------------------------------------------------------
# #37 stale expected version rejected before replace
# ---------------------------------------------------------------------------


def test_r2_37_save_state_rejects_stale_expected_version(tmp_path):
    state = tmp_path / "linucb_stale.json"
    writer = ContextualLinUcbBandit(state_path=state)
    writer.register_arm("a", package_digest="d1")
    writer.commit_observation(
        "a", _ctx(), 0.5, ledger_id="L1", outcome_verified=True, package_digest="d1"
    )
    stale = ContextualLinUcbBandit(state_path=state)  # loaded generation = 1

    advanced = ContextualLinUcbBandit(state_path=state)
    advanced.commit_observation(
        "a", _ctx(), 0.5, ledger_id="L2", outcome_verified=True, package_digest="d1"
    )
    on_disk_before = state.read_bytes()
    with pytest.raises(ValueError, match="stale LinUCB snapshot"):
        stale.save_state(expected_state_write_count=1)
    assert state.read_bytes() == on_disk_before  # nothing was replaced

    fresh = ContextualLinUcbBandit(state_path=state)
    result = fresh.save_state(expected_state_write_count=2)
    assert result["state_write_count"] == 3


# ---------------------------------------------------------------------------
# #44 Gate-B receipt bound to observation generation + revision
# ---------------------------------------------------------------------------


def _receipt(package_id: str, generation: str, revision: str) -> dict:
    receipt = {
        "schema_version": GATE_B_RECEIPT_SCHEMA_VERSION,
        "gate": "B",
        "passed": True,
        "issued_at": "2026-12-29T00:00:00+00:00",
        "package_id": package_id,
        "generation": generation,
        "revision": revision,
        "witness": "w" * 32,
        "control": GATE_B_CONTROL_BINDING,
        "issuer": "shadow-gate-b-issuer",
    }
    receipt["provenance_sha256"] = gate_b_receipt_provenance_sha256(receipt)
    return receipt


def _observation(package_id: str, generation: str, revision: str) -> EconomicConservationObservation:
    return EconomicConservationObservation(
        observation_id="OBS-R2",
        caller_id="caller-r2",
        reservoir_balances_before={"reservoir": 100.0},
        reservoir_balances_after={"reservoir": 90.0},
        price_vector=[1.0],
        flow_matrix=[[-10.0]],
        extracted_usd=10.0,
        package_id=package_id,
        checkpoint_seq=CHECKPOINT,
        ptb_input_digest="a" * 64,
        patch_control_digest="b" * 64,
        generation=generation,
        revision=revision,
    )


def test_r2_44_gate_b_receipt_binds_generation_and_revision():
    receipt = _receipt("pkg-a", "gen-1", "rev-1")
    # Exact package+generation+revision match passes.
    validate_gate_b_receipt_observation_scope(
        receipt, _observation("pkg-a", "gen-1", "rev-1")
    )
    # Same package but a different generation must fail closed.
    with pytest.raises(ValueError, match="generation"):
        validate_gate_b_receipt_observation_scope(
            receipt, _observation("pkg-a", "gen-2", "rev-1")
        )
    # Same package+generation but a different revision must fail closed.
    with pytest.raises(ValueError, match="revision"):
        validate_gate_b_receipt_observation_scope(
            receipt, _observation("pkg-a", "gen-1", "rev-2")
        )
    # A different package still fails on the package binding.
    with pytest.raises(ValueError, match="package_id"):
        validate_gate_b_receipt_observation_scope(
            receipt, _observation("pkg-b", "gen-1", "rev-1")
        )


# ---------------------------------------------------------------------------
# #33 Cholesky positive definiteness on loaded V
# ---------------------------------------------------------------------------


def test_r2_33_loaded_v_must_be_cholesky_positive_definite(tmp_path):
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="d1")
    bandit.commit_observation(
        "a", _ctx(), 0.5, ledger_id="L1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    payload = bandit.state_payload()

    good = tmp_path / "good.json"
    good.write_text(json.dumps(payload), encoding="utf-8")
    assert load_linucb_state(good)["arms"]["a"]["z_updates"] == 1

    # Symmetric, finite, positive diagonal -- but indefinite (eigenvalues 3, -1).
    indefinite = json.loads(json.dumps(payload))
    v = indefinite["arms"]["a"]["V"]
    v[0][0], v[0][1], v[1][0], v[1][1] = 1.0, 2.0, 2.0, 1.0
    bad = tmp_path / "indefinite.json"
    bad.write_text(json.dumps(indefinite), encoding="utf-8")
    with pytest.raises(ValueError, match="positive definite"):
        load_linucb_state(bad)


# ---------------------------------------------------------------------------
# #42 one consistent ridge floor (constructor / loader / solver, exact 1e-12)
# ---------------------------------------------------------------------------


def test_r2_42_ridge_floor_is_consistent(tmp_path):
    assert LINUCB_SPD_FLOOR == 1e-12

    # Constructor: >= floor accepted, below floor rejected.
    ContextualLinUcbBandit(ridge_lambda=1e-12)
    with pytest.raises(ValueError, match="ridge_lambda"):
        ContextualLinUcbBandit(ridge_lambda=1e-13)
    with pytest.raises(ValueError, match="ridge_lambda"):
        ContextualLinUcbBandit(ridge_lambda=0.0)

    # Loader: exactly the floor loads, below it fails closed.
    bandit = ContextualLinUcbBandit(ridge_lambda=1e-12)
    bandit.register_arm("a", package_digest="d1")
    bandit.commit_observation(
        "a", _ctx(), 0.0, ledger_id="L1", outcome_verified=False, require_durable=False
    )
    payload = bandit.state_payload()
    assert payload["ridge_lambda"] == 1e-12
    ok = tmp_path / "ridge_ok.json"
    ok.write_text(json.dumps(payload), encoding="utf-8")
    load_linucb_state(ok)
    below = dict(payload, ridge_lambda=1e-13)
    below_path = tmp_path / "ridge_below.json"
    below_path.write_text(json.dumps(below), encoding="utf-8")
    with pytest.raises(ValueError, match="ridge_lambda"):
        load_linucb_state(below_path)

    # Solver: pivot exactly at the floor solves, below it raises.
    assert all(
        math_is_finite(v)
        for v in _linucb_solve_spd(_linucb_identity(LINUCB_CONTEXT_DIM, 1e-12), [0.0] * LINUCB_CONTEXT_DIM)
    )
    with pytest.raises(ValueError, match="positive definite"):
        _linucb_solve_spd(_linucb_identity(LINUCB_CONTEXT_DIM, 1e-13), [0.0] * LINUCB_CONTEXT_DIM)


def math_is_finite(value: float) -> bool:
    return value == value and value not in (float("inf"), float("-inf"))


# ---------------------------------------------------------------------------
# #28 reward bound to the live target package (A/B negative + positive match)
# ---------------------------------------------------------------------------


def _anchor(tmp_path: Path, package_digest_hex: str) -> dict[str, Path]:
    generation = compute_leontief_generation_id(SNAPSHOT, CHECKPOINT)
    row = {
        "target_key": "navi-prime::pool::swap",
        "doc_package_key": "navi-prime",
        "move_package_digest": "0x" + package_digest_hex,
        "module_fn": "pool::swap",
        "primal_effort": 1.0,
        "adjoint_leverage": 2.0,
        "e1_prior_raw": 0.1,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "checkpoint_seq": CHECKPOINT,
        "generation_id": generation,
        "imported_at": "2026-12-29T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    canonical_dir = tmp_path / "canonical"
    canonical_arrow = canonical_dir / "leontief_atlas_priors.arrow"
    write_canonical_leontief_sbf_and_arrow(
        [row],
        arrow_path=canonical_arrow,
        sbf_path=canonical_dir / "leontief_atlas_priors.sbf",
        json_compat_path=canonical_dir / "leontief_atlas_priors.json",
        checkpoint_seq=CHECKPOINT,
        snapshot_sha256=SNAPSHOT,
        generation_id=generation,
        imported_at="2026-12-29T00:00:00+00:00",
    )
    canonical_sha = hashlib.sha256(canonical_arrow.read_bytes()).hexdigest()
    with pa_ipc.open_file(str(canonical_arrow)) as stream:
        table = stream.read_all()
    metadata = dict(table.schema.metadata or {})
    metadata[b"canonical_generation_bound"] = b"true"
    metadata[b"canonical_export_sha256"] = canonical_sha.encode("ascii")
    jetson_dir = tmp_path / "jetson"
    jetson_dir.mkdir()
    jetson_arrow = jetson_dir / "leontief_atlas_priors.arrow"
    with pa_ipc.new_file(str(jetson_arrow), table.schema.with_metadata(metadata)) as writer:
        writer.write_table(table.replace_schema_metadata(metadata))
    receipt = {
        "schema_version": "pkg157-jetson-delivery-receipt-v2",
        "canonical_generation_bound": True,
        "canonical_export_sha256": canonical_sha,
        "snapshot_sha256": SNAPSHOT,
        "checkpoint_seq": CHECKPOINT,
        "generation_id": generation,
        "arrow_sha256": hashlib.sha256(jetson_arrow.read_bytes()).hexdigest(),
    }
    receipt_path = jetson_dir / "jetson_delivery_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return {
        "canonical_export": canonical_arrow,
        "jetson_arrow": jetson_arrow,
        "delivery_receipt": receipt_path,
    }


def _state(dir_path: Path, package_digest: str) -> Path:
    dir_path.mkdir(parents=True, exist_ok=True)
    path = dir_path / "persistent_bandit_state.json"
    bandit = EventResetUcbBandit(state_path=path)
    bandit.register_arm(ARM, package_digest=package_digest)
    bandit.commit_execution_reward(
        ARM, 0.5, "OBS-fixture-0", outcome_verified=True, package_digest=package_digest
    )
    bandit.save_state(path)
    return path


def _target(package_digest_hex: str, updated_at_ms: int = 1_000) -> dict:
    return {
        "arm_id": ARM,
        "target_name": "navi_prime",
        "checkpoint": CHECKPOINT,
        "package_digest": "0x" + package_digest_hex,
        "privilege_functions": ["pool::swap"],
        "include_modules": ["pool"],
        "include_functions": ["pool::swap"],
        "updated_at_ms": updated_at_ms,
    }


def _build(state: Path, target: dict, anchor: dict) -> dict:
    return build_persistent_reward_control_assignment(
        state,
        target,
        canonical_export=anchor["canonical_export"],
        jetson_arrow=anchor["jetson_arrow"],
        delivery_receipt=anchor["delivery_receipt"],
    )


def test_r2_28_reward_generation_must_match_live_target_package(tmp_path):
    anchor = _anchor(tmp_path, PACKAGE_B)

    # Verified reward committed under digest A while the live target/Jetson is B.
    mismatched_state = _state(tmp_path / "ab_mismatch", "0x" + PACKAGE_A)
    with pytest.raises(ValueError, match="not bound to the live target package"):
        _build(mismatched_state, _target(PACKAGE_B), anchor)
    assert not (tmp_path / "ab_mismatch" / "ipc").exists()

    # Matching reward generation == live target package digest succeeds.
    matched_state = _state(tmp_path / "ab_match", "0x" + PACKAGE_B)
    doc = _build(matched_state, _target(PACKAGE_B), anchor)
    assert doc["package_digest"] == PACKAGE_B
    assert doc["reward_assignment"]["current_generation_pulls"] == 1


def test_r2_43_concurrent_publishers_never_overwrite_newer_state(tmp_path, monkeypatch):
    from scripts.ops import shadow_control_channel_bridge as bridge

    anchor = _anchor(tmp_path, PACKAGE_B)
    state = _state(tmp_path / "publisher-state", "0x" + PACKAGE_B)
    ipc = tmp_path / "publisher-ipc"
    barrier = threading.Barrier(2)
    counter_lock = threading.Lock()
    active = 0
    max_active = 0
    original_acquire = scheduler_mod._acquire_file_lock
    original_release = scheduler_mod._release_file_lock
    original_run_once = bridge.run_once

    def counted_acquire(lock_path, timeout_s):
        nonlocal active, max_active
        handle = original_acquire(lock_path, timeout_s=timeout_s)
        with counter_lock:
            active += 1
            max_active = max(max_active, active)
        return handle

    def counted_release(handle, lock_path):
        nonlocal active
        try:
            return original_release(handle, lock_path)
        finally:
            with counter_lock:
                active -= 1

    def slow_bridge(root):
        # Widen the race window without changing the real bridge writer.
        time.sleep(0.05)
        return original_run_once(root)

    monkeypatch.setattr(scheduler_mod, "_acquire_file_lock", counted_acquire)
    monkeypatch.setattr(scheduler_mod, "_release_file_lock", counted_release)
    monkeypatch.setattr(bridge, "run_once", slow_bridge)

    def publish(updated_at_ms):
        barrier.wait()
        try:
            result = scheduler_mod.publish_persistent_reward_control_assignment(
                state,
                ipc,
                _target(PACKAGE_B, updated_at_ms),
                canonical_export=anchor["canonical_export"],
                jetson_arrow=anchor["jetson_arrow"],
                delivery_receipt=anchor["delivery_receipt"],
            )
            return "ok", result
        except ValueError as exc:
            return "stale", str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(publish, (1_000, 2_000)))

    assert results[1][0] == "ok"  # the newer publisher always succeeds
    if results[0][0] == "stale":
        assert "stale control assignment" in results[0][1]
    assert max_active == 1  # no concurrent read/version-check/publish section
    assert active == 0

    target_path = ipc / "movy_control_navi_prime.json"
    assert json.loads(target_path.read_text(encoding="utf-8"))["updated_at_ms"] == 2_000
    con = sqlite3.connect(str(ipc / bridge.BUS_FILENAME))
    try:
        row = con.execute(
            "SELECT updated_at_ms FROM ipc_movy_control WHERE target_name = ?",
            ("navi_prime",),
        ).fetchone()
    finally:
        con.close()
    assert row == (2_000,)
    assert not (ipc / ".navi_prime.publish.lock").exists()
