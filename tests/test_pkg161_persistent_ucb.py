"""PKG-161 Stage C: persistent Event-Reset UCB & verified-outcome Thompson.

Contract under test (write scope: scheduler.py, unified_math_prob_core.py,
release_learning.py):
- Versioned persistent reward/bandit state: real pulls/rewards > 0 survive
  across planning runs (never zero per run).
- package_digest Event-Reset across runs, 15% exploration reserve,
  idempotent RewardCommitted linkage keyed on assignment_id.
- Thompson alpha/beta ONLY from verified outcomes; the
  SHADOW_ENABLE_THOMPSON_WORKERS=1 gate stays honestly fail-closed/UCB-prior
  until a valid persistent state with verified posteriors exists.
- No synthetic rewards anywhere; ungrounded executions (timeout, error,
  unavailable, NotApplicable, mock) yield no pull, no reward, no posterior.
- defect_cluster_flag_profile CLI discipline: --object-mapping only on
  `movy test`, 4-step Pyth only on PARALLAX PTB, no invalid flags, and
  argparse exit-2 on unsupported clusters.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib

import pytest

from research.quality_atlas.release_learning import replay_reward_committed_events
from src.sui_audit_workflow.scheduler import (
    PERSISTENT_BANDIT_STATE_SCHEMA_VERSION,
    EventResetUcbBandit,
    load_persistent_bandit_state,
    persistent_bandit_state_summary,
)
from src.sui_audit_workflow.unified_math_prob_core import (
    defect_cluster_flag_profile,
    resolve_thompson_worker_mode,
    select_persistent_worker_arms,
)


def _register(bandit: EventResetUcbBandit, arms) -> None:
    for arm_id, digest, leverage in arms:
        bandit.register_arm(arm_id, package_digest=digest, adjoint_leverage=leverage)


def _events(*items):
    return [
        {
            "event": "RewardCommitted",
            "arm_id": arm_id,
            "assignment_id": assignment_id,
            "reward": reward,
            "outcome_verified": verified,
            "package_digest": digest,
        }
        for arm_id, assignment_id, reward, verified, digest in items
    ]


def test_two_planning_runs_with_persisted_history(tmp_path: pathlib.Path):
    state = tmp_path / "pkg161_state.json"

    # --- Run 1: real verified rewards, persisted ---
    # Priors are deliberately chosen AGAINST the reward ordering: the fresh
    # (zero-history) plan must lead with the highest-prior arm while the
    # persisted plan leads with the highest-reward arm.
    run1 = EventResetUcbBandit(exploration_c=1.0, state_path=state)
    _register(
        run1,
        [
            ("pyth_oracle", "dig_a", 0.01),
            ("navi_lending", "dig_b", 0.19),
            ("cetus_dex", "dig_c", 0.10),
        ],
    )
    summary_1 = replay_reward_committed_events(
        state,
        _events(
            ("pyth_oracle", "asg-r1-a1", 0.9, True, "dig_a"),
            ("pyth_oracle", "asg-r1-a2", 0.9, True, "dig_a"),
            ("navi_lending", "asg-r1-b1", 0.2, True, "dig_b"),
            ("cetus_dex", "asg-r1-c1", 0.5, True, "dig_c"),
        ),
    )
    assert summary_1["tallies"]["committed"] == 4
    assert summary_1["save"]["schema_version"] == PERSISTENT_BANDIT_STATE_SCHEMA_VERSION

    # --- Run 2: a NEW bandit instance on the SAME state file ---
    run2 = EventResetUcbBandit(exploration_c=1.0, state_path=state)
    assert run2.arms["pyth_oracle"].raw_pulls == 2
    assert run2.arms["pyth_oracle"].pulls == pytest.approx(2.0)
    assert run2.arms["pyth_oracle"].total_reward == pytest.approx(1.8)
    assert run2.arms["navi_lending"].raw_pulls == 1
    assert run2.committed_assignments["asg-r1-a1"]["status"] == "committed"

    # A fresh (state-less) bandit still starts at zero - persistence is the
    # only source of cross-run history.
    fresh = EventResetUcbBandit(exploration_c=1.0)
    _register(
        fresh,
        [
            ("pyth_oracle", "dig_a", 0.01),
            ("navi_lending", "dig_b", 0.19),
            ("cetus_dex", "dig_c", 0.10),
        ],
    )
    assert all(st.raw_pulls == 0 for st in fresh.arms.values())
    assert all(st.pulls == 0.0 for st in fresh.arms.values())

    # Persisted history must change the deterministic planning order vs the
    # zero-history fresh bandit (all-zero arms rank purely by prior).
    plan_persisted = run2.plan_assignments(3)
    plan_fresh = fresh.plan_assignments(3)
    assert [a["arm_id"] for a in plan_persisted] != [a["arm_id"] for a in plan_fresh]
    # Highest empirical mean leads the exploit block of the persisted plan.
    assert plan_persisted[0]["arm_id"] == "pyth_oracle"
    assert plan_persisted[0]["mode"] == "exploit"
    # Fresh plan leads with the highest bounded Leontief prior arm instead.
    assert plan_fresh[0]["arm_id"] == "cetus_dex"
    # Persisted explore slot: least-pulled arms are navi_lending and
    # cetus_dex (1 raw pull each, both without a stored prior); the
    # lexicographic tie-break picks cetus_dex.
    assert [a for a in plan_persisted if a["mode"] == "explore"][0]["arm_id"] == "cetus_dex"
    # Fresh explore slot: highest prior among the unpulled arms.
    assert [a for a in plan_fresh if a["mode"] == "explore"][0]["arm_id"] == "navi_lending"


def test_changed_assignment_order_from_different_rewards(tmp_path: pathlib.Path):
    def build(reward_high: float, reward_low: float):
        state = tmp_path / ("order_" + str(reward_high).replace(".", "_") + ".json")
        bandit = EventResetUcbBandit(exploration_c=1.0, state_path=state)
        _register(
            bandit,
            [("arm_high", "dh", 0.20), ("arm_low", "dl", 0.20), ("arm_aux", "dx", 0.20)],
        )
        events = [
            # arm_aux gets one verified low-reward pull so it is the least
            # pulled arm and takes the mandatory exploration reserve slot.
            _event("arm_aux", "aux-0", 0.1, "dx"),
        ]
        for i in range(10):
            events.append(_event("arm_high", f"hi-{i}", reward_high, "dh"))
            events.append(_event("arm_low", f"lo-{i}", reward_low, "dl"))
        replay_reward_committed_events(state, events)
        return EventResetUcbBandit(exploration_c=1.0, state_path=state)

    def _event(arm_id, assignment_id, reward, digest):
        return {
            "event": "RewardCommitted",
            "arm_id": arm_id,
            "assignment_id": assignment_id,
            "reward": reward,
            "outcome_verified": True,
            "package_digest": digest,
        }

    high_first = build(0.9, 0.05)
    low_first = build(0.05, 0.9)
    # batch=3 with the 15% reserve: 1 explore slot (the unpulled arm_aux),
    # 2 exploit slots ranked by the REAL reward history.
    plan_a = high_first.plan_assignments(3)
    plan_b = low_first.plan_assignments(3)
    exploits_a = [a["arm_id"] for a in plan_a if a["mode"] == "exploit"]
    exploits_b = [a["arm_id"] for a in plan_b if a["mode"] == "exploit"]
    assert exploits_a[0] == "arm_high"
    assert exploits_b[0] == "arm_low"
    assert exploits_a != exploits_b


def test_event_reset_only_on_package_digest_change(tmp_path: pathlib.Path):
    state = tmp_path / "reset_state.json"
    events = _events(
        ("navi_borrow", "asg-e1", 0.8, True, "dig_v1"),
        ("navi_borrow", "asg-e2", 0.8, True, "dig_v1"),
        ("navi_borrow", "asg-e3", 0.8, True, "dig_v1"),
        ("navi_borrow", "asg-e4", 0.8, True, "dig_v1"),
    )
    replay_reward_committed_events(state, events)
    loaded = EventResetUcbBandit(state_path=state)
    assert loaded.arms["navi_borrow"].raw_pulls == 4
    assert loaded.arms["navi_borrow"].pulls == pytest.approx(4.0)
    assert loaded.arms["navi_borrow"].reset_count == 0

    # Same digest: no reset.
    receipt_same = loaded.commit_execution_reward(
        "navi_borrow", 0.8, "asg-e5", outcome_verified=True, package_digest="dig_v1"
    )
    assert receipt_same["status"] == "committed"
    assert loaded.arms["navi_borrow"].reset_count == 0
    assert loaded.arms["navi_borrow"].pulls == pytest.approx(5.0)

    # A package upgrade moves the generation EXCLUSIVELY via register_arm
    # (retention-scaled UCB soft reset + generation-safe Thompson reset).
    loaded.register_arm("navi_borrow", package_digest="dig_v2")
    assert loaded.arms["navi_borrow"].reset_count == 1
    assert loaded.arms["navi_borrow"].pulls == pytest.approx(5.0 * 0.8)
    receipt_upgrade = loaded.commit_execution_reward(
        "navi_borrow", 0.8, "asg-e6", outcome_verified=True, package_digest="dig_v2"
    )
    assert receipt_upgrade["status"] == "committed"
    assert loaded.arms["navi_borrow"].package_digest == "dig_v2"
    assert loaded.arms["navi_borrow"].pulls == pytest.approx(5.0 * 0.8 + 1.0)
    # A LATE result from the superseded dig_v1 generation is rejected
    # fail-closed: it must never roll the arm back to the old generation.
    with pytest.raises(ValueError, match="stale package digest"):
        loaded.commit_execution_reward(
            "navi_borrow", 0.8, "asg-e7-late", outcome_verified=True, package_digest="dig_v1"
        )
    assert loaded.arms["navi_borrow"].package_digest == "dig_v2"
    assert loaded.arms["navi_borrow"].reset_count == 1

    loaded.save_state(state)
    reloaded = EventResetUcbBandit(state_path=state)
    assert reloaded.arms["navi_borrow"].reset_count == 1
    assert reloaded.arms["navi_borrow"].package_digest == "dig_v2"


def test_replay_is_idempotent_without_double_counting(tmp_path: pathlib.Path):
    state = tmp_path / "replay_state.json"
    events = _events(
        ("pyth_oracle", "asg-p1", 0.9, True, "dig_a"),
        ("cetus_dex", "asg-p2", 0.4, True, "dig_c"),
        # Ungrounded executions: timeout / error / unavailable / NotApplicable / mock.
        ("pyth_oracle", "asg-p3", 0.0, False, "dig_a"),
        ("cetus_dex", "asg-p4", 0.0, False, "dig_c"),
        ("pyth_oracle", "asg-p5", 0.0, False, "dig_a"),
        ("cetus_dex", "asg-p6", 0.0, False, "dig_c"),
        ("pyth_oracle", "asg-p7", 0.0, False, "dig_a"),
    )
    first = replay_reward_committed_events(state, events)
    assert first["tallies"]["committed"] == 2
    assert first["tallies"]["ungrounded_no_reward"] == 5
    snapshot = {
        arm: (st["raw_pulls"], st["pulls"], st["total_reward"], st["thompson_alpha"], st["thompson_beta"])
        for arm, st in first["arms"].items()
    }
    assert snapshot["pyth_oracle"][0] == 1  # ungrounded runs add NO pull
    assert snapshot["cetus_dex"][2] == pytest.approx(0.4)

    # Full replay of the same stream: duplicates only, nothing double counted.
    second = replay_reward_committed_events(state, events)
    assert second["tallies"]["duplicate_no_double_count"] == 7
    assert second["tallies"]["committed"] == 0
    assert second["tallies"]["ungrounded_no_reward"] == 0
    snapshot_2 = {
        arm: (st["raw_pulls"], st["pulls"], st["total_reward"], st["thompson_alpha"], st["thompson_beta"])
        for arm, st in second["arms"].items()
    }
    assert snapshot_2 == snapshot

    # A positive reward on an unverified outcome fails closed, hard.
    with pytest.raises(ValueError, match="verified"):
        replay_reward_committed_events(
            tmp_path / "never_state.json",
            _events(("pyth_oracle", "asg-bad", 0.7, False, "dig_a")),
        )


def test_state_file_validation_is_fail_closed(tmp_path: pathlib.Path):
    state = tmp_path / "bad_state.json"
    state.write_text(json.dumps({"schema_version": "pkg160_v0", "arms": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="schema_version"):
        EventResetUcbBandit(state_path=state)
    with pytest.raises(ValueError, match="schema_version"):
        load_persistent_bandit_state(state)

    tampered = {
        "schema_version": PERSISTENT_BANDIT_STATE_SCHEMA_VERSION,
        "arms": {
            "a": {
                "package_digest": "",
                "raw_pulls": -1,
                "pulls": 0.0,
                "total_reward": 0.0,
                "e1_leontief_prior": 0.0,
                "reset_count": 0,
                "thompson_alpha": 0.0,
                "thompson_beta": 0.0,
                "verified_pulls": 0,
            }
        },
        "committed_assignments": {},
    }
    state.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="raw_pulls"):
        load_persistent_bandit_state(state)

    # Non-finite reward payload also fails closed on commit.
    bandit = EventResetUcbBandit()
    with pytest.raises(ValueError, match="finite"):
        bandit.commit_execution_reward(
            "a", float("nan"), "asg-nan", outcome_verified=True
        )


def test_thompson_gate_is_honest_fail_closed_until_valid_state(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    # 1) Flag not set: default UCB-prior mode, no activation claimed.
    monkeypatch.delenv("SHADOW_ENABLE_THOMPSON_WORKERS", raising=False)
    gate = resolve_thompson_worker_mode(tmp_path / "irrelevant.json")
    assert gate["mode"] == "ucb_prior_default"
    assert gate["thompson_workers_enabled"] is False

    # 2) Flag set but NO valid state: honest fail-closed, no synthetic priors.
    monkeypatch.setenv("SHADOW_ENABLE_THOMPSON_WORKERS", "1")
    gate = resolve_thompson_worker_mode(tmp_path / "missing_state.json")
    assert gate["mode"] == "fail_closed_ucb_prior"
    assert gate["thompson_workers_enabled"] is False
    assert "invalid_persistent_bandit_state" in gate["reason"]

    # 3) Flag set, state exists, but only UNGROUNDED outcomes: still closed.
    ungrounded_state = tmp_path / "ungrounded_state.json"
    replay_reward_committed_events(
        ungrounded_state,
        _events(("pyth_oracle", "asg-u1", 0.0, False, "dig_a")),
    )
    gate = resolve_thompson_worker_mode(ungrounded_state)
    assert gate["mode"] == "fail_closed_ucb_prior"
    assert gate["thompson_workers_enabled"] is False
    assert gate["reason"] == "no_verified_thompson_posterior_in_state"

    # 4) Fail-closed selection falls back deterministically to UCB ranking.
    bandit = EventResetUcbBandit(state_path=ungrounded_state)
    bandit.register_arm("pyth_oracle", package_digest="dig_a", adjoint_leverage=0.2)
    bandit.register_arm("math_helper", adjoint_leverage=0.05)
    closed = select_persistent_worker_arms(
        bandit, 2, rng_seed=42, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    )
    assert closed["gate"]["thompson_workers_enabled"] is False
    assert all(row["mode"] == "ucb_prior_fail_closed" for row in closed["selection"])
    assert all(row["sampled_score"] is None for row in closed["selection"])

    # 5) Valid verified state: gate opens and sampling uses ONLY real posteriors.
    valid_state = tmp_path / "valid_state.json"
    replay_reward_committed_events(
        valid_state,
        _events(
            ("pyth_oracle", "asg-v1", 0.9, True, "dig_a"),
            ("pyth_oracle", "asg-v2", 0.9, True, "dig_a"),
            ("cetus_dex", "asg-v3", 0.3, True, "dig_c"),
        ),
    )
    gate = resolve_thompson_worker_mode(valid_state)
    assert gate["mode"] == "thompson_workers_enabled"
    assert gate["thompson_workers_enabled"] is True
    summary = persistent_bandit_state_summary(load_persistent_bandit_state(valid_state))
    assert summary["verified_pulls_total"] == 3

    enabled_bandit = EventResetUcbBandit(state_path=valid_state)
    first = select_persistent_worker_arms(
        enabled_bandit, 2, rng_seed=42, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    )
    second = select_persistent_worker_arms(
        enabled_bandit, 2, rng_seed=42, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    )
    assert first["gate"]["thompson_workers_enabled"] is True
    assert first["selection"][0]["mode"] == "event_reset_ucb"
    assert first["selection"][0]["arm_id"] == "pyth_oracle"
    assert first["selection"][1]["mode"] == "thompson_posterior_sample"
    assert first["selection"][1]["sampled_score"] is not None
    assert [row["arm_id"] for row in first["selection"]] == [
        row["arm_id"] for row in second["selection"]
    ]
    # Arms without any verified outcome are never posterior-sampled.
    enabled_bandit.register_arm("never_run_helper", adjoint_leverage=0.1)
    mixed = select_persistent_worker_arms(
        enabled_bandit, 3, rng_seed=7, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    )
    sampled_ids = {row["arm_id"] for row in mixed["selection"] if row["mode"] == "thompson_posterior_sample"}
    assert "never_run_helper" not in sampled_ids


def test_exploration_reserve_is_fifteen_percent():
    bandit = EventResetUcbBandit(exploration_c=1.0)
    _register(
        bandit,
        [(f"arm_{i}", f"d{i}", 0.01 * (i + 1)) for i in range(10)],
    )
    for i in range(10):
        bandit.commit_execution_reward(
            f"arm_{i}", 0.1 * ((i % 3) + 1), f"asg-x-{i}", outcome_verified=True
        )
    # batch=20 over 10 arms: the plan saturates at one assignment per arm,
    # with floor(20 * 0.15) = 3 reserved exploration slots.
    plan = bandit.plan_assignments(20)
    explore = [a for a in plan if a["mode"] == "explore"]
    exploit = [a for a in plan if a["mode"] == "exploit"]
    assert len(plan) == 10
    assert len(explore) == 3  # floor(20 * 0.15)
    assert len(exploit) == 7
    assert all(a["exploration_reserve_ratio"] == pytest.approx(0.15) for a in plan)
    # Reserve goes to the least-pulled arms.
    pulls = {a: bandit.arms[a].raw_pulls for a in bandit.arms}
    min_pulls = min(pulls.values())
    assert any(pulls[a["arm_id"]] == min_pulls for a in explore)
    # Assignment ids are unique and deterministic per plan sequence.
    ids = [a["assignment_id"] for a in plan]
    assert len(set(ids)) == len(ids)
    assert all(i.startswith("pkg161-plan-1-") for i in ids)


# --- defect_cluster_flag_profile CLI discipline -----------------------------

MOVY_FUZZ_FLAG_WHITELIST = {
    "--include-functions",
    "--privilege-functions",
    "--onchains",
    "--objects",
    "--histories",
    "--typed-bug-abort",
    "--include-modules",
    "--include-packages",
}
MOVY_TEST_FLAG_WHITELIST = {"--only-init", "--object-mapping", "--machine-output"}
PARALLAX_PTB_WHITELIST = {"pyth_hermes_4step_prefix", "flash_loan_sandwich"}
SUI_PROVER_FLAG_WHITELIST = {
    "--functions",
    "--no-bv-int-encoding",
    "--split-paths",
    "--explain",
    "--use_array_theory",
}
ALL_CLUSTERS = [c for c in "ABCDEF"] + [f"W{i}" for i in range(1, 12)]


@pytest.mark.parametrize("cluster", ALL_CLUSTERS + ["some/path/W3", "cases/B.md"])
def test_defect_cluster_flag_matrix_cli_discipline(cluster: str):
    profile = defect_cluster_flag_profile(cluster)
    key = profile["cluster"]
    assert key in ALL_CLUSTERS

    # --object-mapping belongs ONLY to `movy test` (when the cluster uses
    # it at all); it must never leak onto another CLI surface.
    if "--object-mapping" in (
        profile["movy_flags"]
        + profile["parallax_ptb_synthesizer_flags"]
        + profile["sui_prover_flags"]
    ):
        pytest.fail("--object-mapping leaked outside the movy test surface")
    assert set(profile["movy_test_flags"]) <= ({"--object-mapping"} | MOVY_TEST_FLAG_WHITELIST)
    assert "--object-mapping" not in profile["parallax_ptb_synthesizer_flags"]
    assert "--object-mapping" not in profile["sui_prover_flags"]

    # 4-step Pyth Hermes prefix belongs ONLY to the PARALLAX PTB synthesizer.
    if "pyth_hermes_4step_prefix" in (
        profile["movy_flags"] + profile["movy_test_flags"] + profile["sui_prover_flags"]
    ):
        pytest.fail("pyth_hermes_4step_prefix leaked outside the PARALLAX PTB surface")
    assert set(profile["parallax_ptb_synthesizer_flags"]) <= PARALLAX_PTB_WHITELIST
    assert profile["parallax_ptb_synthesizer_status"] == "DECLARATIVE_ONLY_NO_EXECUTION_CONTRACT"

    # No invalid flags on any surface (no exit-2 style CLI misuse).
    assert set(profile["movy_flags"]) <= MOVY_FUZZ_FLAG_WHITELIST
    assert set(profile["movy_test_flags"]) <= MOVY_TEST_FLAG_WHITELIST
    assert set(profile["sui_prover_flags"]) <= SUI_PROVER_FLAG_WHITELIST


@pytest.mark.parametrize(
    "bad", ["not-a-cluster", "", "X9", "W12", "w", "cluster/README"]
)
def test_defect_cluster_flag_profile_rejects_invalid_clusters(bad: str):
    with pytest.raises(ValueError, match="unsupported defect cluster"):
        defect_cluster_flag_profile(bad)


def test_defect_cluster_cli_argparse_exit_code_is_2():
    parser = argparse.ArgumentParser(prog="pkg161-flag-matrix")
    parser.add_argument("--cluster", required=True, type=defect_cluster_flag_profile)
    with pytest.raises(SystemExit) as excinfo:
        parser.parse_args(["--cluster", "not-a-cluster"])
    assert excinfo.value.code == 2


# --- PKG161-REVIEW-UCB-VALIDATION hardening ---------------------------------


def test_event_reset_generation_resets_thompson_posterior(tmp_path: pathlib.Path):
    state = tmp_path / "gen_state.json"
    # Verified rewards under digest dig_v1: a posterior exists, gate opens.
    replay_reward_committed_events(
        state,
        _events(
            ("pyth_oracle", "gen-1", 0.9, True, "dig_v1"),
            ("pyth_oracle", "gen-2", 0.7, True, "dig_v1"),
        ),
    )
    gate = resolve_thompson_worker_mode(
        state, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    )
    assert gate["thompson_workers_enabled"] is True
    bandit = EventResetUcbBandit(state_path=state)
    assert bandit.arms["pyth_oracle"].thompson_alpha == pytest.approx(1.6)
    assert bandit.arms["pyth_oracle"].verified_pulls == 2

    # Package upgrade: UCB history stays retention-conform (80%), while the
    # old-digest Thompson posterior is generation-safely reset to zero.
    bandit.register_arm("pyth_oracle", package_digest="dig_v2")
    st = bandit.arms["pyth_oracle"]
    assert st.pulls == pytest.approx(2.0 * 0.8)
    assert st.total_reward == pytest.approx(1.6 * 0.8)
    assert st.thompson_alpha == 0.0
    assert st.thompson_beta == 0.0
    assert st.verified_pulls == 0
    bandit.save_state(state)

    # The pre-upgrade rewards can no longer open the Thompson gate.
    gate = resolve_thompson_worker_mode(
        state, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    )
    assert gate["mode"] == "fail_closed_ucb_prior"
    assert gate["reason"] == "no_verified_thompson_posterior_in_state"

    # A NEW verified reward under the new digest rebuilds the posterior from
    # zero: only new-generation rewards ever enter alpha/beta.
    bandit.commit_execution_reward(
        "pyth_oracle", 0.5, "gen-3", outcome_verified=True, package_digest="dig_v2"
    )
    assert bandit.arms["pyth_oracle"].thompson_alpha == pytest.approx(0.5)
    assert bandit.arms["pyth_oracle"].pulls == pytest.approx(2.0 * 0.8 + 1.0)


def test_outcome_verified_requires_strict_bool_true(tmp_path: pathlib.Path):
    bandit = EventResetUcbBandit()
    for truthy_text in ("false", "yes", "true", "1", "verified"):
        receipt = bandit.commit_execution_reward(
            "arm", 0.0, f"asg-text-{truthy_text}", outcome_verified=truthy_text
        )
        assert receipt["status"] == "ungrounded_no_reward"
    for truthy_value in (1, 1.0, [True]):
        receipt = bandit.commit_execution_reward(
            "arm", 0.0, f"asg-num-{truthy_value!r}", outcome_verified=truthy_value
        )
        assert receipt["status"] == "ungrounded_no_reward"
    # No arm, no pull, no reward, no posterior was ever created.
    assert "arm" not in bandit.arms

    # The replay adapter forwards the RAW flag, so the same laundering hole
    # ("false" as truthy text) is closed end-to-end.
    state = tmp_path / "strict_bool.json"
    summary = replay_reward_committed_events(
        state,
        [
            {
                "event": "RewardCommitted",
                "arm_id": "arm",
                "assignment_id": "rb-1",
                "reward": 0.0,
                "outcome_verified": "false",
                "package_digest": "d",
            },
            {
                "event": "RewardCommitted",
                "arm_id": "arm",
                "assignment_id": "rb-2",
                "reward": 0.0,
                "outcome_verified": "yes",
                "package_digest": "d",
            },
        ],
    )
    assert summary["tallies"]["ungrounded_no_reward"] == 2
    # Ungrounded events never even create the arm entry.
    assert "arm" not in summary["arms"]
    assert not any(st["raw_pulls"] or st["total_reward"] for st in summary["arms"].values())
    # A positive reward combined with truthy text fails closed, hard (never a
    # silent zero-reward pull).
    with pytest.raises(ValueError, match="verified"):
        replay_reward_committed_events(
            tmp_path / "strict_bad.json",
            [
                {
                    "event": "RewardCommitted",
                    "arm_id": "arm",
                    "assignment_id": "rb-3",
                    "reward": 0.5,
                    "outcome_verified": "true",
                    "package_digest": "d",
                }
            ],
        )


def test_out_of_range_rewards_are_rejected_not_clamped():
    bandit = EventResetUcbBandit()
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        bandit.commit_execution_reward("arm", -0.1, "asg-neg", outcome_verified=True)
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        bandit.commit_execution_reward("arm", 1.5, "asg-over", outcome_verified=True)
    assert bandit.arms == {}


def test_duplicate_assignment_divergence_fails_closed(tmp_path: pathlib.Path):
    state = tmp_path / "dup_state.json"
    replay_reward_committed_events(
        state, _events(("pyth_oracle", "dup-1", 0.9, True, "dig_a"))
    )
    bandit = EventResetUcbBandit(state_path=state)

    # Byte-identical duplicate: idempotent no-op, no double counting.
    receipt = bandit.commit_execution_reward(
        "pyth_oracle", 0.9, "dup-1", outcome_verified=True, package_digest="dig_a"
    )
    assert receipt["status"] == "duplicate_no_double_count"
    assert bandit.arms["pyth_oracle"].raw_pulls == 1

    # Diverging arm / reward / outcome on the same assignment_id: fail closed.
    with pytest.raises(ValueError, match="diverging"):
        bandit.commit_execution_reward(
            "cetus_dex", 0.9, "dup-1", outcome_verified=True, package_digest="dig_a"
        )
    with pytest.raises(ValueError, match="diverging"):
        bandit.commit_execution_reward(
            "pyth_oracle", 0.5, "dup-1", outcome_verified=True, package_digest="dig_a"
        )
    with pytest.raises(ValueError, match="diverging"):
        bandit.commit_execution_reward(
            "pyth_oracle", 0.0, "dup-1", outcome_verified=False, package_digest="dig_a"
        )
    # Diverging package digest on the same assignment_id.
    with pytest.raises(ValueError, match="diverging"):
        bandit.commit_execution_reward(
            "pyth_oracle", 0.9, "dup-1", outcome_verified=True, package_digest="dig_other"
        )
    assert bandit.arms["pyth_oracle"].raw_pulls == 1
    assert bandit.arms["pyth_oracle"].total_reward == pytest.approx(0.9)
    assert "cetus_dex" not in bandit.arms


def _valid_state_arm(arm_id: str = "a") -> dict:
    return {
        "package_digest": "d",
        "raw_pulls": 1,
        "pulls": 1.0,
        "total_reward": 0.5,
        "e1_leontief_prior": 0.1,
        "reset_count": 0,
        "thompson_alpha": 0.5,
        "thompson_beta": 0.5,
        "verified_pulls": 1,
    }


def test_state_validation_rejects_fake_priors_and_bad_records(
    tmp_path: pathlib.Path,
):
    def write_state(arms: dict, committed: dict) -> pathlib.Path:
        path = tmp_path / ("strict_" + str(len(list(tmp_path.iterdir()))) + ".json")
        path.write_text(
            json.dumps(
                {
                    "schema_version": PERSISTENT_BANDIT_STATE_SCHEMA_VERSION,
                    "arms": arms,
                    "committed_assignments": committed,
                }
            ),
            encoding="utf-8",
        )
        return path

    # Fake prior above the bounded E1 cap 0.20 is rejected on load.
    fake_prior = write_state(
        {"a": {**_valid_state_arm(), "e1_leontief_prior": 0.9}}, {}
    )
    with pytest.raises(ValueError, match="bounded E1 cap"):
        load_persistent_bandit_state(fake_prior)

    # Committed record with an out-of-range reward is rejected.
    bad_reward = write_state(
        {"a": _valid_state_arm()},
        {
            "asg-1": {
                "arm_id": "a",
                "status": "committed",
                "reward": 1.5,
                "outcome_verified": True,
            }
        },
    )
    with pytest.raises(ValueError, match="reward must be in"):
        load_persistent_bandit_state(bad_reward)

    # Committed status without a verified outcome is rejected (no fake priors,
    # no laundered commitments).
    laundered = write_state(
        {"a": _valid_state_arm()},
        {
            "asg-2": {
                "arm_id": "a",
                "status": "committed",
                "reward": 0.9,
                "outcome_verified": "true",
            }
        },
    )
    with pytest.raises(ValueError, match="outcome_verified must be a bool"):
        load_persistent_bandit_state(laundered)

    # Ungrounded record carrying a reward is rejected.
    ghost_reward = write_state(
        {"a": _valid_state_arm()},
        {
            "asg-3": {
                "arm_id": "a",
                "status": "ungrounded_no_reward",
                "reward": 0.4,
                "outcome_verified": False,
            }
        },
    )
    with pytest.raises(ValueError, match="ungrounded record"):
        load_persistent_bandit_state(ghost_reward)


# --- PKG161-CODERABBIT-TRIAGE-UCB focused regression tests ------------------


def test_worker0_uses_bandit_score_arm_zero_pull_priority(tmp_path: pathlib.Path):
    """Worker 0 keeps the REAL Event-Reset UCB evaluation (zero-pull priority,
    configured exploration factor, bounded E1 prior) in the enabled Thompson
    path; a substitute formula must not starve unvisited arms."""
    state = tmp_path / "worker0_state.json"
    replay_reward_committed_events(
        state,
        _events(
            ("proven_arm", "w0-1", 0.9, True, "dp"),
            ("proven_arm", "w0-2", 0.9, True, "dp"),
            ("proven_arm", "w0-3", 0.9, True, "dp"),
        ),
    )
    bandit = EventResetUcbBandit(state_path=state)
    bandit.register_arm("fresh_unvisited", adjoint_leverage=0.20)
    result = select_persistent_worker_arms(
        bandit, 1, rng_seed=42, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    )
    assert result["gate"]["thompson_workers_enabled"] is True
    assert len(result["selection"]) == 1
    # Zero-pull priority: the unvisited arm (score > 1e6) leads worker 0.
    assert result["selection"][0]["arm_id"] == "fresh_unvisited"
    assert result["selection"][0]["mode"] == "event_reset_ucb"
    assert result["selection"][0]["ucb_score"] > 1_000_000.0


def test_degenerate_thompson_posterior_falls_back_deterministically(
    tmp_path: pathlib.Path,
):
    """(alpha, beta) = (0, 1) / (1, 0) from a first verified reward of exactly
    0 or 1 must never reach betavariate (both parameters must be > 0); such
    arms fall back deterministically to UCB without synthetic counters."""
    state = tmp_path / "degenerate_state.json"
    replay_reward_committed_events(
        state,
        _events(
            ("mid_arm", "dg-1", 0.5, True, "dm"),
            ("zero_reward_arm", "dg-2", 0.0, True, "dz"),
        ),
    )
    gate = resolve_thompson_worker_mode(state, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"})
    assert gate["thompson_workers_enabled"] is True  # verified pulls exist
    bandit = EventResetUcbBandit(state_path=state)
    assert bandit.arms["zero_reward_arm"].thompson_alpha == 0.0
    assert bandit.arms["zero_reward_arm"].thompson_beta == pytest.approx(1.0)
    result = select_persistent_worker_arms(
        bandit, 2, rng_seed=42, env={"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    )
    assert result["gate"]["thompson_workers_enabled"] is True
    modes = {row["arm_id"]: row["mode"] for row in result["selection"]}
    assert modes["zero_reward_arm"] == "ucb_prior_degenerate_posterior"
    zero_row = next(r for r in result["selection"] if r["arm_id"] == "zero_reward_arm")
    assert zero_row["sampled_score"] is None


def test_replay_requires_explicit_reward_field(tmp_path: pathlib.Path):
    state = tmp_path / "missing_reward.json"
    with pytest.raises(ValueError, match="explicit 'reward' field"):
        replay_reward_committed_events(
            state,
            [
                {
                    "event": "RewardCommitted",
                    "arm_id": "arm",
                    "assignment_id": "mr-1",
                    "outcome_verified": True,
                    "package_digest": "d",
                }
            ],
        )
    # Nothing was written (the state cycle fails before the save).
    assert not state.exists()
    # An explicitly recorded 0.0 reward stays a valid explicit zero reward.
    summary = replay_reward_committed_events(
        state,
        [
            {
                "event": "RewardCommitted",
                "arm_id": "arm",
                "assignment_id": "mr-2",
                "reward": 0.0,
                "outcome_verified": True,
                "package_digest": "d",
            }
        ],
    )
    assert summary["tallies"]["committed"] == 1


def test_parallel_replay_preserves_both_writers(tmp_path: pathlib.Path):
    """Two concurrent replays on the same state_path must both survive: the
    load-commit-save cycle is serialized by a cross-process state lock."""
    from concurrent.futures import ThreadPoolExecutor

    state = tmp_path / "parallel_state.json"

    def _run(tag: str):
        return replay_reward_committed_events(
            state, _events((f"arm_{tag}", f"par-{tag}", 0.7, True, f"dig_{tag}"))
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(_run, "a")
        second = executor.submit(_run, "b")
        first.result()
        second.result()

    loaded = EventResetUcbBandit(state_path=state)
    assert loaded.arms["arm_a"].raw_pulls == 1
    assert loaded.arms["arm_b"].raw_pulls == 1
    assert loaded.arms["arm_a"].total_reward == pytest.approx(0.7)
    assert loaded.arms["arm_b"].total_reward == pytest.approx(0.7)
    assert "par-a" in loaded.committed_assignments
    assert "par-b" in loaded.committed_assignments


# --- PKG161-FINAL-RACE-1: kernel-mutex state lock ---------------------------


def test_kernel_lock_long_lived_owner_is_never_stolen(tmp_path: pathlib.Path):
    """A live owner holding the lock for far longer than any stale threshold
    (> 300 s equivalent) is NEVER stolen: claimants time out, the lock file
    stays, and only the owner's own release (unlock) frees the mutex."""
    from research.quality_atlas.release_learning import (
        InputError,
        _persistent_bandit_state_lock,
    )

    state = tmp_path / "owner_state.json"
    lock_file = tmp_path / "owner_state.json.lock"
    with _persistent_bandit_state_lock(state, timeout_seconds=30.0):
        # Claimant with a short bounded-retry budget must time out.
        with pytest.raises(InputError, match="kernel"):
            with _persistent_bandit_state_lock(state, timeout_seconds=0.3):
                pass
        # No time-based stale unlink: the persistent lock file survives.
        assert lock_file.is_file()
        # The owner STILL holds the lock (not stolen, not released).
        with pytest.raises(InputError, match="kernel"):
            with _persistent_bandit_state_lock(state, timeout_seconds=0.3):
                pass
    # Owner released cleanly: a fresh claimant acquires immediately.
    with _persistent_bandit_state_lock(state, timeout_seconds=30.0):
        pass
    # The lock file is persistent by contract and is never deleted.
    assert lock_file.is_file()


def test_kernel_lock_two_recovery_claimants_delete_no_fresh_lock(
    tmp_path: pathlib.Path,
):
    """Two concurrent recovery claimants racing against a live owner never
    delete the (fresh) lock file; both time out and the owner stays intact."""
    from concurrent.futures import ThreadPoolExecutor

    from research.quality_atlas.release_learning import (
        InputError,
        _persistent_bandit_state_lock,
    )

    state = tmp_path / "race_state.json"
    lock_file = tmp_path / "race_state.json.lock"

    def _claim() -> None:
        with pytest.raises(InputError, match="kernel"):
            with _persistent_bandit_state_lock(state, timeout_seconds=0.3):
                pass

    with _persistent_bandit_state_lock(state, timeout_seconds=30.0):
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(_claim)
            second = executor.submit(_claim)
            first.result()
            second.result()
        assert lock_file.is_file()
        # The owner is unaffected and can still prove ownership by timing
        # out a third claimant.
        with pytest.raises(InputError, match="kernel"):
            with _persistent_bandit_state_lock(state, timeout_seconds=0.3):
                pass


def test_kernel_lock_failed_claimant_never_unlocks_foreign_lock(
    tmp_path: pathlib.Path,
):
    """A claimant that fails to acquire raises before yielding; its cleanup
    path never unlocks a foreign (owner's) lock - the owner keeps the mutex
    and can release it normally afterwards."""
    from research.quality_atlas.release_learning import (
        InputError,
        _persistent_bandit_state_lock,
    )

    state = tmp_path / "foreign_state.json"
    with _persistent_bandit_state_lock(state, timeout_seconds=30.0):
        with pytest.raises(InputError, match="kernel"):
            with _persistent_bandit_state_lock(state, timeout_seconds=0.3):
                pass
        # The failed claimant did NOT unlock the owner's byte range: another
        # acquisition attempt still fails.
        with pytest.raises(InputError, match="kernel"):
            with _persistent_bandit_state_lock(state, timeout_seconds=0.3):
                pass
    # Owner's release works and is the ONLY way the mutex becomes free.
    with _persistent_bandit_state_lock(state, timeout_seconds=5.0):
        pass


def test_state_write_count_persists_across_reload(tmp_path: pathlib.Path):
    state = tmp_path / "write_count.json"
    bandit = EventResetUcbBandit(state_path=state)
    bandit.register_arm("a")
    bandit.commit_execution_reward("a", 0.5, "wc-1", outcome_verified=True)
    receipt = bandit.save_state(state)
    assert receipt["state_write_count"] == 1
    payload = load_persistent_bandit_state(state)
    assert payload["state_write_count"] == 1
    reloaded = EventResetUcbBandit(state_path=state)
    assert reloaded.state_write_count == 1
    reloaded.save_state(state)
    assert load_persistent_bandit_state(state)["state_write_count"] == 2


def test_supra_spectral_bound_check_above_64_nodes():
    """For n > 64 the shared solver reports the max column-sum BOUND; the
    unified cycle must compare like with like instead of rejecting valid
    systems such as 0.1 * eye(65)."""
    import numpy as np

    from src.sui_audit_workflow.unified_math_prob_core import run_unified_math_prob_cycle
    from tests.test_pkg163_algebra_ac_live_wiring import _explicit_math_fixture

    n = 65
    measured = _explicit_math_fixture()
    a_matrix = 0.1 * np.eye(n)
    direct = np.ones(n)
    costs = np.ones(n)
    measured.update({
        "a_matrix": a_matrix,
        "direct_weights": direct,
        "cost_vector": costs,
        "node_ids": [f"node_{i}" for i in range(n)],
    })
    measured["supra_diim"].update({
        "a_liq": a_matrix,
        "a_orc": 0.8 * a_matrix,
        "a_obj": 0.6 * a_matrix,
        "shock_u": np.concatenate([direct, 0.5 * direct, 0.25 * direct]),
    })
    measured["woodbury"].update({
        "u_col": np.full(n, 0.01),
        "v_row": np.full(n, 0.02),
    })
    measured["sink_barrier"].update({
        "sink_distances": np.arange(n, dtype=np.float64),
        "structural_targets_mask": np.zeros(n, dtype=bool),
    })
    result = run_unified_math_prob_cycle(measured)
    # The cycle must not raise (the bound-vs-exact mismatch previously
    # rejected this valid system); the reported effective spectral radius is
    # the exact per-node block eigenvalue
    # (block = [[0.1, w, w], [w, 0.08, w], [w, w, 0.06]] with w = 0.18).
    supra = result["supra_diim"]
    block = np.array(
        [[0.1, 0.18, 0.18], [0.18, 0.08, 0.18], [0.18, 0.18, 0.06]]
    )
    expected_rho = float(np.max(np.abs(np.linalg.eigvals(block))))
    assert supra["rho_supra_effective"] == pytest.approx(expected_rho, abs=1e-9)


def test_strict_prior_writer_rejects_mismatched_row_checkpoint(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    """A row whose normalized checkpoint (via describes_code_at_cp) diverges
    from the envelope checkpoint must fail closed in strict mode instead of
    publishing a row/ header checkpoint mismatch."""
    import hashlib

    from research.quality_atlas.release_learning import (
        InputError,
        compute_leontief_generation_id,
        write_canonical_leontief_sbf_and_arrow,
    )

    monkeypatch.setenv("SHADOW_LEONTIEF_WRITER_LOCK_ROOT", str(tmp_path / ".locks"))
    checkpoint = 341_905_794
    snapshot = hashlib.sha256(b"pkg161-coderabbit-checkpoint-fixture").hexdigest()
    generation_id = compute_leontief_generation_id(snapshot, checkpoint)

    def _row(describes_code_at_cp: int) -> dict:
        return {
            "target_key": "fixture::mod::fn",
            "doc_package_key": "fixture",
            "move_package_digest": "0x" + "2" * 64,
            "module_fn": "mod::fn",
            "primal_effort": 1.0,
            "adjoint_leverage": 2.0,
            "e1_prior_raw": 0.2,
            "spectral_radius_hat": 0.5,
            "kappa_cond": 2.0,
            "generation_id": generation_id,
            "describes_code_at_cp": describes_code_at_cp,
            "imported_at": "2026-12-28T00:00:00+00:00",
            "imported_at_unix": 1_800_000_000,
        }

    common = dict(
        arrow_path=tmp_path / "priors.arrow",
        sbf_path=tmp_path / "priors.sbf",
        json_compat_path=tmp_path / "priors.json",
        checkpoint_seq=checkpoint,
        snapshot_sha256=snapshot,
        generation_id=generation_id,
        imported_at="2026-12-28T00:00:00+00:00",
    )

    # Diverging row checkpoint (only describes_code_at_cp, no checkpoint_seq):
    # must fail closed now that the normalized value is compared.
    with pytest.raises(InputError, match="row checkpoint"):
        write_canonical_leontief_sbf_and_arrow([_row(checkpoint - 1)], **common)

    # Matching row checkpoint publishes normally.
    write_canonical_leontief_sbf_and_arrow([_row(checkpoint)], **common)
    assert (tmp_path / "priors.arrow").is_file()
