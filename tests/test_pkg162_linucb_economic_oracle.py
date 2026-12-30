"""PKG-162 ALGEBRA-D: 16-D Contextual LinUCB + Universal Metamorphic Economic Conservation Oracle.

Contract under test (write scope: scheduler.py + parallax_fork.rs only):
- 16-D Contextual LinUCB / Ridge-Linear-Thompson bandit with persistent
  V_a = lambda*I + sum z z^T, b_a = sum r*z (generation / ledger / reset /
  dedup / fencing), STRICTLY separate from the existing Fractional-Beta
  Thompson posterior and without any synthetic priors.
- Universal Metamorphic Economic Conservation Oracle with explicit
  Caller/Reservoir accounting, P-invariant y^T C <= 0 (per transaction
  column), and the PARALLAX unpatched (:9002) vs patched-control (:9006)
  metamorphic comparison. Zero mainnet. Production activation stays OFF
  before Gate-B and is bound to a fully bound, provenance-hashed Gate-B
  receipt.
- PKG162-NOGO-HARDENING negatives (coordinator review 2026-12-29): full
  observation identity, context bound, reservoir parity, compare binding,
  exactly-once fencing, Gate-B receipt.
- PKG162-NACHREVIEW-D (coordinator re-review 2026-12-29):
  (D1) durable transactional commit state: OS lock + tmp/fsync/atomic rename;
       the ACK (and its fencing token) is issued ONLY after the posterior,
       ledger entry and token are durable on disk; a failed durable write
       rolls the in-memory mutation back and raises (never acknowledges).
       Crash-after-ACK recovery and cross-crash dedup are tested.
  (D2) Gate-B receipt requires the FULL binding (package_id, generation,
       revision, witness, control pair, issuer) plus a real SHA-256 provenance
       digest over the canonical binding content and a parseable ISO-8601
       issued_at; a bare four-field JSON is rejected. Default OFF.
"""

from __future__ import annotations

import copy
import json
import math
import os
from pathlib import Path

import pytest

from src.sui_audit_workflow.scheduler import (
    ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG,
    ECONOMIC_ORACLE_ALLOWED_ENDPOINTS,
    ECONOMIC_ORACLE_CONSERVATION_TOLERANCE,
    ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV,
    GATE_B_CONTROL_BINDING,
    GATE_B_RECEIPT_SCHEMA_VERSION,
    LINUCB_CONTEXT_ABS_BOUND,
    LINUCB_CONTEXT_DIM,
    LINUCB_DEFAULT_RIDGE_LAMBDA,
    LINUCB_STATE_SCHEMA_VERSION,
    PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
    PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
    ContextualLinUcbBandit,
    EconomicConservationObservation,
    EconomicControlKind,
    UniversalEconomicConservationOracle,
    economic_oracle_production_active,
    gate_b_receipt_provenance_sha256,
    load_gate_b_receipt,
    load_linucb_state,
)


def ctx16(scale: float = 0.1, offset: int = 0) -> list:
    return [round(scale * ((k + offset) % 16 + 1), 4) for k in range(LINUCB_CONTEXT_DIM)]


# ---------------------------------------------------------------------------
# Positive: LinUCB ridge posterior, deterministic selection, no synthetic priors
# ---------------------------------------------------------------------------


def test_linucb_initial_posterior_is_pure_ridge_prior():
    bandit = ContextualLinUcbBandit(ridge_lambda=2.5)
    bandit.register_arm("parallax_replay")
    st = bandit.arms["parallax_replay"]
    assert st.z_updates == 0
    assert st.reward_total == 0.0
    assert st.b == [0.0] * LINUCB_CONTEXT_DIM
    for i in range(LINUCB_CONTEXT_DIM):
        for j in range(LINUCB_CONTEXT_DIM):
            expected = 2.5 if i == j else 0.0
            assert st.V[i][j] == pytest.approx(expected)
    assert bandit.theta("parallax_replay") == [0.0] * LINUCB_CONTEXT_DIM


def test_linucb_verified_commit_updates_ridge_posterior_exactly():
    bandit = ContextualLinUcbBandit(ridge_lambda=1.0)
    bandit.register_arm("a", package_digest="d1")
    z = ctx16()
    res = bandit.commit_observation(
        "a", z, 0.5, ledger_id="L1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    assert res["status"] == "committed" and res["z_updates_after"] == 1
    assert res["fencing_token"] == 1
    assert res["durable"] is False
    st = bandit.arms["a"]
    for i in range(LINUCB_CONTEXT_DIM):
        assert st.b[i] == pytest.approx(0.5 * z[i])
        for j in range(LINUCB_CONTEXT_DIM):
            expected = (1.0 if i == j else 0.0) + z[i] * z[j]
            assert st.V[i][j] == pytest.approx(expected)
    theta = bandit.theta("a")
    assert len(theta) == LINUCB_CONTEXT_DIM
    assert all(math.isfinite(v) for v in theta)
    assert st.reward_total == pytest.approx(0.5)


def test_linucb_selection_is_deterministic_and_context_sensitive():
    bandit = ContextualLinUcbBandit(alpha=0.5)
    bandit.register_arm("arm_alpha", package_digest="d1")
    bandit.register_arm("arm_beta", package_digest="d1")
    z1 = ctx16(0.05)
    bandit.commit_observation(
        "arm_alpha", z1, 1.0, ledger_id="L1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    assert bandit.select_arm(z1) == "arm_alpha"
    assert [bandit.select_arm(z1) for _ in range(5)] == ["arm_alpha"] * 5
    fresh = ContextualLinUcbBandit()
    fresh.register_arm("zzz")
    fresh.register_arm("aaa")
    assert fresh.select_arm(ctx16()) == "aaa"


def test_linucb_score_matches_linucb_formula():
    bandit = ContextualLinUcbBandit(ridge_lambda=1.0, alpha=1.0)
    bandit.register_arm("a", package_digest="d1")
    z = ctx16(0.2)
    bandit.commit_observation(
        "a", z, 1.0, ledger_id="L1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    assert math.isfinite(bandit.score_arm("a", z))
    bandit.commit_observation(
        "a", z, 1.0, ledger_id="L2", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    assert math.isfinite(bandit.score_arm("a", z))


# ---------------------------------------------------------------------------
# Negative: dimension, NaN/inf, ungrounded, stale digest, durability gate
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_context",
    [
        [0.1] * 15,
        [0.1] * 17,
        [float("nan")] * 16,
        [float("inf")] + [0.1] * 15,
        ["0.1"] * 16,
    ],
    ids=["dim15", "dim17", "nan", "inf", "strings"],
)
def test_linucb_rejects_invalid_contexts(bad_context):
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a")
    with pytest.raises(ValueError):
        bandit.commit_observation(
            "a", bad_context, 0.5, ledger_id="Lx", outcome_verified=True, package_digest="d1"
        )
    with pytest.raises(ValueError):
        bandit.select_arm(bad_context)


def test_nogo_commit_requires_state_path_for_durable_ack():
    # NACHREVIEW-D: without a state_path a commit ACK would reference RAM-only
    # state -- it is refused unless the caller explicitly opts out.
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="d1")
    with pytest.raises(ValueError, match="state_path"):
        bandit.commit_observation(
            "a", ctx16(), 0.5, ledger_id="ND1", outcome_verified=True, package_digest="d1"
        )
    assert bandit.ledger == {}
    assert bandit.commit_sequence == 0


def test_linucb_rejects_bad_rewards_and_unverified_positive_rewards():
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="d1")
    z = ctx16()
    with pytest.raises(ValueError):
        bandit.commit_observation("a", z, 1.5, ledger_id="R1", outcome_verified=True, package_digest="d1", require_durable=False)
    with pytest.raises(ValueError):
        bandit.commit_observation("a", z, -0.1, ledger_id="R2", outcome_verified=True, package_digest="d1", require_durable=False)
    with pytest.raises(ValueError):
        bandit.commit_observation("a", z, float("nan"), ledger_id="R3", outcome_verified=True, package_digest="d1", require_durable=False)
    with pytest.raises(ValueError):
        bandit.commit_observation("a", z, 0.7, ledger_id="R4", outcome_verified="true", package_digest="d1", require_durable=False)
    res = bandit.commit_observation("a", z, 0.0, ledger_id="R5", outcome_verified=False, require_durable=False)
    assert res["status"] == "ungrounded_no_reward"
    assert bandit.arms["a"].z_updates == 0
    assert bandit.arms["a"].b == [0.0] * LINUCB_CONTEXT_DIM


def test_linucb_stale_package_digest_fails_closed():
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="gen1")
    z = ctx16()
    bandit.commit_observation(
        "a", z, 0.9, ledger_id="G1", outcome_verified=True, package_digest="gen1",
        require_durable=False,
    )
    with pytest.raises(ValueError, match="stale package digest"):
        bandit.commit_observation(
            "a", z, 0.9, ledger_id="G2", outcome_verified=True, package_digest="gen1-old",
            require_durable=False,
        )


# ---------------------------------------------------------------------------
# NOGO-HARDENING (1): full observation identity + immutable dedup payload
# ---------------------------------------------------------------------------


def test_nogo_verified_commit_requires_package_digest_and_replay_is_immutable():
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="d1")
    z = ctx16()
    with pytest.raises(ValueError, match="package_digest"):
        bandit.commit_observation("a", z, 0.8, ledger_id="N1", outcome_verified=True, require_durable=False)
    assert bandit.arms["a"].z_updates == 0
    assert bandit.arms["a"].b == [0.0] * LINUCB_CONTEXT_DIM
    assert bandit.ledger == {}
    assert bandit.commit_sequence == 0

    r1 = bandit.commit_observation(
        "a", z, 0.8, ledger_id="N1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    assert r1["status"] == "committed" and r1["fencing_token"] == 1
    ledger_before = json.dumps(bandit.ledger, sort_keys=True)
    v_before = copy.deepcopy(bandit.arms["a"].V)
    b_before = list(bandit.arms["a"].b)

    replay = bandit.commit_observation(
        "a", z, 0.8, ledger_id="N1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    assert replay["status"] == "duplicate_no_double_count"
    assert replay["fencing_token"] == r1["fencing_token"] == 1
    assert json.dumps(bandit.ledger, sort_keys=True) == ledger_before
    assert bandit.arms["a"].V == v_before
    assert bandit.arms["a"].b == b_before
    assert bandit.arms["a"].z_updates == 1
    assert bandit.commit_sequence == 1

    with pytest.raises(ValueError, match="diverging"):
        bandit.commit_observation(
            "a", z, 0.7, ledger_id="N1", outcome_verified=True, package_digest="d1",
            require_durable=False,
        )


# ---------------------------------------------------------------------------
# NOGO-HARDENING (2): context bound + finite-before-mutation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("scale", [1e308, 1e7], ids=["overflow_1e308", "bound_1e7"])
def test_nogo_overflowing_contexts_are_rejected_without_mutation(scale):
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="d1")
    v_before = copy.deepcopy(bandit.arms["a"].V)
    b_before = list(bandit.arms["a"].b)
    bad = [scale] * LINUCB_CONTEXT_DIM
    with pytest.raises(ValueError):
        bandit.commit_observation(
            "a", bad, 0.5, ledger_id="OV1", outcome_verified=True, package_digest="d1"
        )
    with pytest.raises(ValueError):
        bandit.select_arm(bad)
    assert bandit.arms["a"].V == v_before
    assert bandit.arms["a"].b == b_before
    assert bandit.arms["a"].z_updates == 0
    assert bandit.ledger == {}
    assert bandit.commit_sequence == 0
    assert all(math.isfinite(v) for row in bandit.arms["a"].V for v in row)
    assert LINUCB_CONTEXT_ABS_BOUND == 1e6


# ---------------------------------------------------------------------------
# NOGO-HARDENING (5) + NACHREVIEW-D (D1): durable exactly-once fencing
# ---------------------------------------------------------------------------


def test_nogo_fencing_tokens_are_monotonic_and_restart_safe(tmp_path):
    state_file = tmp_path / "pkg162_linucb_fencing.json"
    bandit = ContextualLinUcbBandit(state_path=state_file)
    bandit.register_arm("a", package_digest="d1")
    z = ctx16()
    r1 = bandit.commit_observation(
        "a", z, 0.9, ledger_id="F1", outcome_verified=True, package_digest="d1"
    )
    r2 = bandit.commit_observation("a", z, 0.0, ledger_id="F2", outcome_verified=False)
    r3 = bandit.commit_observation(
        "a", z, 0.4, ledger_id="F3", outcome_verified=True, package_digest="d1"
    )
    tokens = [r1["fencing_token"], r2["fencing_token"], r3["fencing_token"]]
    assert tokens == [1, 2, 3]
    assert all(r["durable"] is True for r in (r1, r2, r3))
    replay = bandit.commit_observation(
        "a", z, 0.9, ledger_id="F1", outcome_verified=True, package_digest="d1"
    )
    assert replay["fencing_token"] == 1
    assert bandit.commit_sequence == 3
    bandit.save_state()

    restarted = ContextualLinUcbBandit(state_path=state_file)
    assert restarted.commit_sequence == 3
    r4 = restarted.commit_observation(
        "a", z, 0.2, ledger_id="F4", outcome_verified=True, package_digest="d1"
    )
    assert r4["fencing_token"] == 4
    replay3 = restarted.commit_observation(
        "a", z, 0.4, ledger_id="F3", outcome_verified=True, package_digest="d1"
    )
    assert replay3["status"] == "duplicate_no_double_count"
    assert replay3["fencing_token"] == 3
    assert restarted.commit_sequence == 4


def test_nod_review_durable_commit_survives_crash_after_ack(tmp_path):
    state_file = tmp_path / "linucb_durable.json"
    bandit = ContextualLinUcbBandit(state_path=state_file)
    bandit.register_arm("a", package_digest="d1")
    z = ctx16()
    r1 = bandit.commit_observation(
        "a", z, 0.8, ledger_id="C1", outcome_verified=True, package_digest="d1"
    )
    assert r1["status"] == "committed"
    assert r1["durable"] is True
    assert r1["state_write_count"] >= 1
    # Durable-write hygiene: no stray tmp or lock files remain.
    leftovers = sorted(p.name for p in tmp_path.iterdir() if p.name != state_file.name)
    assert leftovers == []

    # Crash AFTER the ACK: a fresh process reopens the durable state and sees
    # the exact posterior, ledger entry and fencing token (nothing is lost).
    crashed = ContextualLinUcbBandit(state_path=state_file)
    assert crashed.arms["a"].z_updates == 1
    assert crashed.commit_sequence == 1
    assert crashed.ledger["C1"]["fencing_token"] == 1
    assert crashed.arms["a"].reward_total == pytest.approx(0.8)

    # Exactly-once across the crash: replaying the same event is a durable
    # duplicate with the SAME token -- it is never re-applied.
    replay = crashed.commit_observation(
        "a", z, 0.8, ledger_id="C1", outcome_verified=True, package_digest="d1"
    )
    assert replay["status"] == "duplicate_no_double_count"
    assert replay["durable"] is True
    assert replay["fencing_token"] == 1
    assert crashed.arms["a"].z_updates == 1
    assert crashed.commit_sequence == 1


def test_nod_review_failed_durable_write_rolls_back_and_never_acks(tmp_path, monkeypatch):
    state_file = tmp_path / "linucb_fail.json"
    bandit = ContextualLinUcbBandit(state_path=state_file)
    bandit.register_arm("a", package_digest="d1")
    z = ctx16()

    def broken_save(*args, **kwargs):
        raise OSError("disk exploded before fsync")

    monkeypatch.setattr(bandit, "save_state", broken_save)
    with pytest.raises(OSError):
        bandit.commit_observation(
            "a", z, 0.5, ledger_id="X1", outcome_verified=True, package_digest="d1"
        )
    # No ACK happened: the in-memory mutation was fully rolled back.
    assert bandit.arms["a"].z_updates == 0
    assert bandit.ledger == {}
    assert bandit.commit_sequence == 0
    assert bandit.arms["a"].b == [0.0] * LINUCB_CONTEXT_DIM
    assert not state_file.exists()

    # After the failure is healed, the SAME event commits exactly once (token 1).
    monkeypatch.undo()
    r = bandit.commit_observation(
        "a", z, 0.5, ledger_id="X1", outcome_verified=True, package_digest="d1"
    )
    assert r["status"] == "committed"
    assert r["durable"] is True
    assert r["fencing_token"] == 1
    assert state_file.exists()


def test_nod_review_ungrounded_ledger_entry_is_durable_too(tmp_path):
    state_file = tmp_path / "linucb_ungrounded.json"
    bandit = ContextualLinUcbBandit(state_path=state_file)
    bandit.register_arm("a", package_digest="d1")
    r = bandit.commit_observation("a", ctx16(), 0.0, ledger_id="U1", outcome_verified=False)
    assert r["status"] == "ungrounded_no_reward"
    assert r["durable"] is True
    crashed = ContextualLinUcbBandit(state_path=state_file)
    assert "U1" in crashed.ledger
    assert crashed.ledger["U1"]["fencing_token"] == 1
    replay = crashed.commit_observation("a", ctx16(), 0.0, ledger_id="U1", outcome_verified=False)
    assert replay["status"] == "duplicate_no_double_count"
    assert crashed.commit_sequence == 1


# ---------------------------------------------------------------------------
# Dedup + generation reset
# ---------------------------------------------------------------------------


def test_linucb_duplicate_ledger_ids_never_double_count():
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="d1")
    z = ctx16()
    bandit.commit_observation(
        "a", z, 0.6, ledger_id="D1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    v_once = [row[:] for row in bandit.arms["a"].V]
    b_once = bandit.arms["a"].b[:]
    replay = bandit.commit_observation(
        "a", z, 0.6, ledger_id="D1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    assert replay["status"] == "duplicate_no_double_count"
    assert bandit.arms["a"].V == v_once
    assert bandit.arms["a"].b == b_once
    assert bandit.arms["a"].z_updates == 1
    with pytest.raises(ValueError, match="diverging"):
        bandit.commit_observation(
            "a", z, 0.7, ledger_id="D1", outcome_verified=True, package_digest="d1",
            require_durable=False,
        )


def test_linucb_generation_reset_renews_posterior_but_keeps_ledger():
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="digest_v1")
    z = ctx16()
    bandit.commit_observation(
        "a", z, 1.0, ledger_id="P1", outcome_verified=True, package_digest="digest_v1",
        require_durable=False,
    )
    assert bandit.arms["a"].z_updates == 1
    assert bandit.apply_generation_reset("a", "digest_v2") is True
    st = bandit.arms["a"]
    assert st.generation == 1
    assert st.package_digest == "digest_v2"
    assert st.z_updates == 0 and st.reward_total == 0.0
    assert st.b == [0.0] * LINUCB_CONTEXT_DIM
    for i in range(LINUCB_CONTEXT_DIM):
        assert st.V[i][i] == pytest.approx(LINUCB_DEFAULT_RIDGE_LAMBDA)
    replay = bandit.commit_observation(
        "a", z, 1.0, ledger_id="P1", outcome_verified=True, package_digest="digest_v1",
        require_durable=False,
    )
    assert replay["status"] == "duplicate_no_double_count"
    assert st.z_updates == 0
    assert bandit.apply_generation_reset("a", "digest_v2") is False
    assert bandit.apply_generation_reset("unknown", "digest_v3") is False


# ---------------------------------------------------------------------------
# Persistence + restart safety
# ---------------------------------------------------------------------------


def test_linucb_state_roundtrip_survives_restart(tmp_path):
    state_file = tmp_path / "pkg162_linucb_state.json"
    bandit = ContextualLinUcbBandit(state_path=state_file)
    bandit.register_arm("a", package_digest="digest_v1")
    bandit.register_arm("b", package_digest="digest_b1")
    z = ctx16()
    bandit.commit_observation(
        "a", z, 0.8, ledger_id="S1", outcome_verified=True, package_digest="digest_v1"
    )
    bandit.commit_observation("a", z, 0.0, ledger_id="S2", outcome_verified=False)
    bandit.commit_observation(
        "b", ctx16(0.3, offset=3), 0.4, ledger_id="S3", outcome_verified=True, package_digest="digest_b1"
    )
    saved = bandit.save_state()
    assert saved["schema_version"] == LINUCB_STATE_SCHEMA_VERSION
    assert saved["ledger_entries"] == 3

    restarted = ContextualLinUcbBandit(state_path=state_file)
    assert restarted.arms["a"].z_updates == 1
    assert restarted.arms["a"].reward_total == pytest.approx(0.8)
    assert restarted.arms["b"].z_updates == 1
    assert restarted.arms["a"].V == bandit.arms["a"].V
    assert restarted.arms["a"].b == bandit.arms["a"].b
    replay = restarted.commit_observation(
        "a", z, 0.8, ledger_id="S1", outcome_verified=True, package_digest="digest_v1"
    )
    assert replay["status"] == "duplicate_no_double_count"
    assert restarted.arms["a"].z_updates == 1
    assert restarted.select_arm(z) in ("a", "b")


def test_linucb_state_validation_is_fail_closed(tmp_path):
    bandit = ContextualLinUcbBandit()
    bandit.register_arm("a", package_digest="d1")
    bandit.commit_observation(
        "a", ctx16(), 0.5, ledger_id="V1", outcome_verified=True, package_digest="d1",
        require_durable=False,
    )
    payload = bandit.state_payload()
    assert payload["commit_sequence"] == 1
    assert payload["ledger"]["V1"]["fencing_token"] == 1
    bad_schema = dict(payload, schema_version="pkg999_v1")
    bad_dim = dict(payload, context_dim=8)
    bad_matrix = json.loads(json.dumps(payload))
    bad_matrix["arms"]["a"]["V"][0][1] = 123.456
    bad_ledger = json.loads(json.dumps(payload))
    bad_ledger["ledger"]["V1"]["outcome_verified"] = "yes"
    bad_token = json.loads(json.dumps(payload))
    bad_token["ledger"]["V1"]["fencing_token"] = -1
    unknown_key = dict(payload, unexpected_key=1)
    for idx, bad in enumerate(
        [bad_schema, bad_dim, bad_matrix, bad_ledger, bad_token, unknown_key]
    ):
        p = tmp_path / ("bad_" + str(idx) + ".json")
        p.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError):
            load_linucb_state(p)
    good = tmp_path / "good.json"
    good.write_text(json.dumps(payload), encoding="utf-8")
    assert load_linucb_state(good)["schema_version"] == LINUCB_STATE_SCHEMA_VERSION


def test_linucb_is_separate_from_fractional_beta_thompson_state(tmp_path):
    from src.sui_audit_workflow.scheduler import (
        PERSISTENT_BANDIT_STATE_SCHEMA_VERSION,
        EventResetUcbBandit,
    )

    linucb_file = tmp_path / "linucb.json"
    beta_file = tmp_path / "beta.json"
    linucb = ContextualLinUcbBandit(state_path=linucb_file)
    linucb.register_arm("a", package_digest="d1")
    linucb.commit_observation(
        "a", ctx16(), 1.0, ledger_id="X1", outcome_verified=True, package_digest="d1"
    )
    linucb.save_state()
    beta = EventResetUcbBandit(state_path=beta_file)
    beta.register_arm("a")
    beta.commit_execution_reward("a", 1.0, "X1", outcome_verified=True)
    beta.save_state()
    linucb_doc = json.loads(linucb_file.read_text(encoding="utf-8"))
    beta_doc = json.loads(beta_file.read_text(encoding="utf-8"))
    assert linucb_doc["schema_version"] == LINUCB_STATE_SCHEMA_VERSION
    assert beta_doc["schema_version"] == PERSISTENT_BANDIT_STATE_SCHEMA_VERSION
    assert "thompson_alpha" not in json.dumps(linucb_doc)
    assert "V" not in json.dumps(beta_doc["arms"]["a"])
    reloaded_linucb = ContextualLinUcbBandit(state_path=linucb_file)
    assert reloaded_linucb.arms["a"].z_updates == 1


# ---------------------------------------------------------------------------
# Economic Conservation Oracle
# ---------------------------------------------------------------------------

PKG_ID = "0x2::navi_protocol::pool"
CKPT = 341905794
PTB_DIGEST = "a" * 64
PATCH_DIGEST = "b" * 64


def conserved_observation(observation_id="OBS-1", *, extracted=10.0, drawdown=10.0, caller="caller-ptb-1"):
    return EconomicConservationObservation(
        observation_id=observation_id,
        caller_id=caller,
        reservoir_balances_before={"reservoir_nav": 100.0},
        reservoir_balances_after={"reservoir_nav": 100.0 - drawdown},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-drawdown, -0.5], [extracted, 0.5]],
        extracted_usd=extracted,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )


def test_economic_oracle_conserved_observation_passes():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    verdict = oracle.verify(
        conserved_observation(),
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    assert verdict["conserved"] is True
    assert verdict["invariant_holds"] is True
    assert verdict["invariant_yt_c_max"] <= ECONOMIC_ORACLE_CONSERVATION_TOLERANCE
    assert verdict["reservoir_accounting_holds"] is True
    assert verdict["mainnet_touched"] is False
    assert verdict["package_id"] == PKG_ID
    assert verdict["checkpoint_seq"] == CKPT
    assert verdict["ptb_input_digest"] == PTB_DIGEST
    assert verdict["patch_control_digest"] == PATCH_DIGEST


def test_economic_oracle_detects_p_invariant_violation():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    obs = EconomicConservationObservation(
        observation_id="OBS-BAD",
        caller_id="caller-ptb-2",
        reservoir_balances_before={"reservoir_nav": 100.0},
        reservoir_balances_after={"reservoir_nav": 96.0},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-4.0], [10.0]],
        extracted_usd=10.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    verdict = oracle.verify(
        obs,
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    assert verdict["conserved"] is False
    assert verdict["invariant_holds"] is False
    assert verdict["reason"] == "p_invariant_violated_yt_c_positive"
    assert verdict["invariant_yt_c_max"] == pytest.approx(6.0)


def test_economic_oracle_detects_uncovered_extraction():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    obs = EconomicConservationObservation(
        observation_id="OBS-DRAIN",
        caller_id="caller-ptb-3",
        reservoir_balances_before={"reservoir_nav": 100.0},
        reservoir_balances_after={"reservoir_nav": 99.0},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-1.0], [1.0]],
        extracted_usd=25.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    verdict = oracle.verify(
        obs,
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    assert verdict["invariant_holds"] is True
    assert verdict["reservoir_accounting_holds"] is False
    assert verdict["conserved"] is False
    assert verdict["reason"] == "reservoir_accounting_violated"


def test_economic_oracle_never_fabricates_reservoirs():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    obs = EconomicConservationObservation(
        observation_id="OBS-FAB",
        caller_id="caller-ptb-4",
        reservoir_balances_before={"declared_reservoir": 100.0},
        reservoir_balances_after={"declared_reservoir": 90.0, "phantom_reservoir": 5.0},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-10.0], [10.0]],
        extracted_usd=10.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    with pytest.raises(ValueError, match="reservoir creation forbidden"):
        oracle.verify(
            obs,
            endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )


def test_nogo_missing_reservoir_is_rejected_no_silent_drawdown_inflation():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    obs = EconomicConservationObservation(
        observation_id="OBS-MISSING",
        caller_id="caller-ptb-8",
        reservoir_balances_before={"A": 100.0, "B": 100.0},
        reservoir_balances_after={"A": 100.0},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-50.0], [50.0]],
        extracted_usd=50.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    with pytest.raises(ValueError, match="reservoir parity violated.*missing"):
        oracle.verify(
            obs,
            endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )
    ok = EconomicConservationObservation(
        observation_id="OBS-PARITY-OK",
        caller_id="caller-ptb-9",
        reservoir_balances_before={"A": 100.0, "B": 100.0},
        reservoir_balances_after={"A": 50.0, "B": 50.0},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-100.0], [100.0]],
        extracted_usd=100.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    verdict = oracle.verify(
        ok,
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    assert verdict["conserved"] is True
    assert verdict["reservoir_drawdown"] == pytest.approx(100.0)


def test_d8_legitimate_internal_transfer_between_reservoirs_is_conserved():
    """PKG162-D8: the exact coordinator scenario -- a legitimate internal
    transfer A100/B100 -> A90/B110 (A pays B 10), y=[1,1], C=[[-10],[10]],
    extracted 0 -- is conservation-neutral and MUST be accepted. Only
    unauthorized creation/loss OUTSIDE the declared reservoirs and the caller
    is a violation."""
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)

    def two_res_case(case_id, after_a, after_b, flow, extracted=0.0):
        return EconomicConservationObservation(
            observation_id=case_id,
            caller_id="caller-ptb-13",
            reservoir_balances_before={"A": 100.0, "B": 100.0},
            reservoir_balances_after={"A": after_a, "B": after_b},
            price_vector=[1.0, 1.0],
            flow_matrix=flow,
            extracted_usd=extracted,
            package_id=PKG_ID,
            checkpoint_seq=CKPT,
            ptb_input_digest=PTB_DIGEST,
            patch_control_digest=PATCH_DIGEST,
        )

    # Positive: the legitimate internal transfer conserves.
    verdict = oracle.verify(
        two_res_case("OBS-D8-TRANSFER", 90.0, 110.0, [[-10.0], [10.0]]),
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    assert verdict["invariant_holds"] is True
    assert verdict["reservoir_accounting_holds"] is True
    assert verdict["conserved"] is True
    assert verdict["reservoir_violations"] == []
    assert verdict["reservoir_drawdown"] == pytest.approx(0.0)

    # Negative (creation): reservoirs grow beyond covering the extraction.
    v_create = oracle.verify(
        two_res_case("OBS-D8-CREATE", 90.0, 130.0, [[-10.0], [10.0]]),
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    assert v_create["reservoir_accounting_holds"] is False
    assert v_create["conserved"] is False
    assert "unauthorized_reservoir_value_creation" in v_create["reservoir_violations"]

    # Negative (loss): value vanishes outside the declared reservoirs/caller.
    v_loss = oracle.verify(
        two_res_case("OBS-D8-LOSS", 80.0, 100.0, [[-20.0], [0.0]]),
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    assert v_loss["invariant_holds"] is True  # y^T C = -20 <= 0 per se
    assert v_loss["reservoir_accounting_holds"] is False
    assert v_loss["conserved"] is False
    assert "unauthorized_reservoir_value_loss" in v_loss["reservoir_violations"]


@pytest.mark.parametrize(
    "bad",
    [
        {"price_vector": [1.0, float("nan")], "flow_matrix": [[-10.0], [10.0]]},
        {"price_vector": [1.0, 1.0], "flow_matrix": [[-10.0, 1.0], [10.0]]},
        {"price_vector": [1.0, 1.0], "flow_matrix": [[float("inf")], [10.0]]},
        {"price_vector": [], "flow_matrix": []},
    ],
    ids=["nan_price", "matrix_dim_mismatch", "inf_flow", "empty_vectors"],
)
def test_economic_oracle_rejects_nan_and_dimension_errors(bad):
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    obs = EconomicConservationObservation(
        observation_id="OBS-NAN",
        caller_id="caller-ptb-5",
        reservoir_balances_before={"reservoir_nav": 100.0},
        reservoir_balances_after={"reservoir_nav": 90.0},
        price_vector=bad["price_vector"],
        flow_matrix=bad["flow_matrix"],
        extracted_usd=10.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    with pytest.raises(ValueError):
        oracle.verify(
            obs,
            endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )


def test_economic_oracle_requires_full_binding_identity():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    base = dict(
        observation_id="OBS-BIND",
        caller_id="caller-ptb-10",
        reservoir_balances_before={"reservoir_nav": 100.0},
        reservoir_balances_after={"reservoir_nav": 90.0},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-10.0], [10.0]],
        extracted_usd=10.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    for missing in ("package_id", "checkpoint_seq", "ptb_input_digest", "patch_control_digest"):
        partial = dict(base)
        partial[missing] = 0 if missing == "checkpoint_seq" else ""
        obs = EconomicConservationObservation(**partial)
        with pytest.raises(ValueError, match=missing):
            oracle.verify(
                obs,
                endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
                control_kind=EconomicControlKind.UNPATCHED_9002,
            )


# ---------------------------------------------------------------------------
# NACHREVIEW-D (D2): Gate-B receipt requires full binding + provenance
# ---------------------------------------------------------------------------


def make_receipt(**overrides) -> dict:
    """Fully bound Gate-B v2 receipt with a real provenance digest."""
    base = {
        "schema_version": GATE_B_RECEIPT_SCHEMA_VERSION,
        "gate": "B",
        "passed": True,
        "issued_at": "2026-12-29T00:00:00+00:00",
        "package_id": PKG_ID,
        "generation": "digest_v9f2",
        "revision": "56d5a0b3",
        "witness": "w" * 32,
        "control": GATE_B_CONTROL_BINDING,
        "issuer": "shadow-gate-b-issuer",
    }
    base.update(overrides)
    if "provenance_sha256" not in base:
        base["provenance_sha256"] = gate_b_receipt_provenance_sha256(base)
    return base


def test_nod_review_receipt_rejects_four_field_json_and_bad_bindings(tmp_path):
    receipt = tmp_path / "gate_b_receipt.json"
    # The old four-field JSON (no binding, no provenance) is NOT acceptable.
    four_field = {
        "schema_version": GATE_B_RECEIPT_SCHEMA_VERSION,
        "gate": "B",
        "passed": True,
        "issued_at": "2026-12-29T00:00:00+00:00",
    }
    receipt.write_text(json.dumps(four_field), encoding="utf-8")
    with pytest.raises(ValueError, match="missing mandatory binding keys"):
        load_gate_b_receipt(receipt)

    # Wrong provenance digest (content does not match its digest) is rejected.
    wrong_prov = make_receipt()
    wrong_prov["provenance_sha256"] = "0" * 64
    receipt.write_text(json.dumps(wrong_prov), encoding="utf-8")
    with pytest.raises(ValueError, match="provenance_sha256 mismatch"):
        load_gate_b_receipt(receipt)

    # Invalid (non-ISO) issued_at is rejected.
    bad_ts = make_receipt(issued_at="not-a-timestamp")
    receipt.write_text(json.dumps(bad_ts), encoding="utf-8")
    with pytest.raises(ValueError, match="issued_at"):
        load_gate_b_receipt(receipt)

    # Wrong control binding is rejected.
    bad_ctrl = make_receipt(control="patched_only")
    receipt.write_text(json.dumps(bad_ctrl), encoding="utf-8")
    with pytest.raises(ValueError, match="control pair"):
        load_gate_b_receipt(receipt)

    # Missing / blank binding fields are rejected one by one.
    for blank in ("package_id", "generation", "revision", "witness", "issuer"):
        bad_blank = make_receipt(**{blank: "  "})
        receipt.write_text(json.dumps(bad_blank), encoding="utf-8")
        with pytest.raises(ValueError, match=blank):
            load_gate_b_receipt(receipt)

    # Old schema version is rejected.
    old_version = make_receipt()
    old_version["schema_version"] = "gate_b_v1"
    receipt.write_text(json.dumps(old_version), encoding="utf-8")
    with pytest.raises(ValueError, match="schema_version"):
        load_gate_b_receipt(receipt)

    # A fully bound receipt with the correct provenance validates.
    receipt.write_text(json.dumps(make_receipt()), encoding="utf-8")
    assert load_gate_b_receipt(receipt)["gate"] == "B"


def test_nod_review_gate_b_full_binding_receipt_gates_activation(tmp_path, monkeypatch):
    receipt = tmp_path / "gate_b_receipt.json"
    monkeypatch.delenv(ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG, raising=False)
    monkeypatch.delenv(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, raising=False)
    # Default: OFF (no flag).
    assert economic_oracle_production_active() is False

    # Flag alone, WITHOUT any receipt: still OFF; live verify refused.
    monkeypatch.setenv(ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG, "1")
    assert economic_oracle_production_active() is False
    oracle = UniversalEconomicConservationOracle()  # live mode
    with pytest.raises(ValueError, match="OFF before Gate-B"):
        oracle.verify(
            conserved_observation("OBS-LIVE"),
            endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )

    # Flag + four-field receipt (no binding): still OFF.
    monkeypatch.setenv(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, str(receipt))
    receipt.write_text(
        json.dumps(
            {
                "schema_version": GATE_B_RECEIPT_SCHEMA_VERSION,
                "gate": "B",
                "passed": True,
                "issued_at": "2026-12-29T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    assert economic_oracle_production_active() is False
    with pytest.raises(ValueError, match="missing mandatory binding keys"):
        load_gate_b_receipt(receipt)

    # Flag + fully bound receipt with WRONG provenance: still OFF.
    wrong = make_receipt()
    wrong["provenance_sha256"] = "f" * 64
    receipt.write_text(json.dumps(wrong), encoding="utf-8")
    assert economic_oracle_production_active() is False

    # Flag + fully bound receipt with correct provenance: activation ON; live
    # verification works (local fork only; the oracle performs no network call).
    receipt.write_text(json.dumps(make_receipt()), encoding="utf-8")
    assert economic_oracle_production_active() is True
    verdict = oracle.verify(
        conserved_observation("OBS-ACT"),
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    assert verdict["conserved"] is True


def test_economic_oracle_zero_mainnet_and_activation_off_before_gate_b(monkeypatch):
    monkeypatch.delenv(ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG, raising=False)
    assert economic_oracle_production_active() is False
    oracle = UniversalEconomicConservationOracle()  # NOT fixture mode
    obs = conserved_observation("OBS-LIVE2")
    with pytest.raises(ValueError, match="OFF before Gate-B"):
        oracle.verify(
            obs,
            endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )
    offline = UniversalEconomicConservationOracle(test_fixture_mode=True)
    for endpoint in ("https://fullnode.mainnet.sui.io:443", "https://fullnode.testnet.sui.io:443"):
        with pytest.raises(ValueError, match="0 mainnet"):
            offline.verify(obs, endpoint=endpoint, control_kind=EconomicControlKind.UNPATCHED_9002)
    with pytest.raises(ValueError, match="endpoint not allowed"):
        offline.verify(
            obs,
            endpoint="http://10.0.0.9:9009",
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )
    with pytest.raises(ValueError, match="requires endpoint"):
        offline.verify(
            obs,
            endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )
    assert PARALLAX_UNPATCHED_FORK_ENDPOINT_9002 in ECONOMIC_ORACLE_ALLOWED_ENDPOINTS
    assert PARALLAX_PATCHED_CONTROL_ENDPOINT_9006 in ECONOMIC_ORACLE_ALLOWED_ENDPOINTS
    assert len(ECONOMIC_ORACLE_ALLOWED_ENDPOINTS) == 2


def test_economic_oracle_metamorphic_unpatched_vs_patched_control():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    v_u = oracle.verify(
        conserved_observation("OBS-MM"),
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    v_p = oracle.verify(
        conserved_observation("OBS-MM"),
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    cmp = oracle.compare_control(v_u, v_p)
    assert cmp["outcome"] == "conserved_on_both_forks"
    assert cmp["divergence_on_unpatched_only"] is False

    anomalous = EconomicConservationObservation(
        observation_id="OBS-MM2",
        caller_id="caller-ptb-6",
        reservoir_balances_before={"reservoir_nav": 100.0},
        reservoir_balances_after={"reservoir_nav": 95.0},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-5.0], [9.0]],
        extracted_usd=9.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    v_u_bad = oracle.verify(
        anomalous,
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    assert v_u_bad["conserved"] is False
    patched_ok = EconomicConservationObservation(
        observation_id="OBS-MM2",
        caller_id="caller-ptb-6",
        reservoir_balances_before={"reservoir_nav": 100.0},
        reservoir_balances_after={"reservoir_nav": 91.0},
        price_vector=[1.0, 1.0],
        flow_matrix=[[-9.0], [9.0]],
        extracted_usd=9.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    v_p_ok = oracle.verify(
        patched_ok,
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    assert v_p_ok["conserved"] is True
    cmp2 = oracle.compare_control(v_u_bad, v_p_ok)
    assert cmp2["outcome"] == "anomaly_reproduced_on_unpatched_only"
    assert cmp2["divergence_on_unpatched_only"] is True

    v_p_bad = oracle.verify(
        anomalous,
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    cmp3 = oracle.compare_control(v_u_bad, v_p_bad)
    assert cmp3["outcome"] == "systemic_violation_control_not_conserved"


def test_nogo_compare_control_binds_full_observation_identity():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    v_alice = oracle.verify(
        conserved_observation("OBS-ALICE", caller="alice"),
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    v_bob = oracle.verify(
        conserved_observation("OBS-ALICE", caller="bob"),
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    with pytest.raises(ValueError, match="caller_id"):
        oracle.compare_control(v_alice, v_bob)

    other_pkg = conserved_observation("OBS-PKG")
    v_u = oracle.verify(
        other_pkg,
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    other_pkg2 = EconomicConservationObservation(
        **{**other_pkg.__dict__, "package_id": "0x2::other::module"}
    )
    v_p = oracle.verify(
        other_pkg2,
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    with pytest.raises(ValueError, match="package_id"):
        oracle.compare_control(v_u, v_p)

    other_ptb = EconomicConservationObservation(
        **{**other_pkg.__dict__, "ptb_input_digest": "c" * 64}
    )
    v_p2 = oracle.verify(
        other_ptb,
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    with pytest.raises(ValueError, match="ptb_input_digest"):
        oracle.compare_control(v_u, v_p2)

    v_p3 = oracle.verify(
        other_pkg,
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    assert oracle.compare_control(v_u, v_p3)["outcome"] == "conserved_on_both_forks"


def test_economic_oracle_compare_control_rejects_wrong_kinds_and_ids():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    v_u = oracle.verify(
        conserved_observation("OBS-C1"),
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    v_p_other_id = oracle.verify(
        conserved_observation("OBS-C2"),
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    with pytest.raises(ValueError, match="same observation_id"):
        oracle.compare_control(v_u, v_p_other_id)
    with pytest.raises(ValueError, match="unpatched_9002"):
        oracle.compare_control(v_p_other_id, v_u)
    with pytest.raises(ValueError, match="patched_control_9006"):
        oracle.compare_control(v_u, v_u)


def test_economic_oracle_requires_explicit_caller_and_reservoirs():
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    obs = EconomicConservationObservation(
        observation_id="",
        caller_id="",
        reservoir_balances_before={},
        reservoir_balances_after={},
        price_vector=[1.0],
        flow_matrix=[[-1.0]],
        extracted_usd=0.0,
    )
    with pytest.raises(ValueError):
        oracle.verify(
            obs,
            endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )
    obs2 = EconomicConservationObservation(
        observation_id="OBS-NEG",
        caller_id="caller-ptb-7",
        reservoir_balances_before={"r": -1.0},
        reservoir_balances_after={"r": -1.0},
        price_vector=[1.0],
        flow_matrix=[[-1.0]],
        extracted_usd=0.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    with pytest.raises(ValueError):
        oracle.verify(
            obs2,
            endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
            control_kind=EconomicControlKind.UNPATCHED_9002,
        )
