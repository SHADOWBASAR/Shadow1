"""PKG-162 Item 2/3: Observation->Ranker chain contract (framework-engineer).
Coordinator-confirmed 2026-12-29. Isolated tests, no productive activation.
E2=0/E3=0/full_loop_accepted=false."""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(REPO, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from sui_audit_workflow.framework_observation_ranker import (  # noqa: E402
    FRAMEWORK_ID_TO_TOOL_ARM,
    KNOWN_NO_POOL_ARM_FRAMEWORKS,
    RankerApplyStatus,
    apply_observation_reward,
    reward_key,
)
from sui_audit_workflow.scheduler import ToolArm, Ucb1Bandit  # noqa: E402


def _obs(**overrides):
    base = {
        "run_id": "r1",
        "framework_id": "skry",
        "target_slug": "cetus_clmm::pool",
        "reward_class": "CLASS2_COVERAGE",
        "observed_delta": 16.0,
        "source_sha256": "a" * 64,
    }
    base.update(overrides)
    return base


def test_pkg162_ranker_skry_observation_reaches_real_bandit_arm():
    bandit = Ucb1Bandit()
    before = bandit.arms[ToolArm.SKRY_TREESITTER_CPG].pulls
    result = apply_observation_reward(bandit, _obs())
    assert result.status == RankerApplyStatus.APPLIED
    assert result.arm == ToolArm.SKRY_TREESITTER_CPG
    assert result.reward == 0.1375  # 0.10 + 0.15 * (16.0 / 64.0)
    assert bandit.arms[ToolArm.SKRY_TREESITTER_CPG].pulls == before + 1


def test_pkg162_ranker_chain_changes_visible_selection_not_only_movy_concolic():
    # Deterministic chain proof under the greedy configuration (exploration_c=0.0,
    # gamma=1.0): with every arm pulled once at 0.0 the selection is the first arm
    # (Movy_Concolic tie-break); ONE rewarded skry observation must then visibly
    # flip the bandit selection to the skry arm. With the default exploration_c a
    # single reward deliberately does NOT flip selection immediately (UCB1
    # exploration dominance) — the statistics change is covered by test 1.
    bandit = Ucb1Bandit(exploration_c=0.0, gamma=1.0)
    for arm in ToolArm:
        bandit.update_reward(arm, 0.0)
    assert bandit.select_arm() != ToolArm.SKRY_TREESITTER_CPG
    result = apply_observation_reward(bandit, _obs(observed_delta=64.0))
    assert result.status == RankerApplyStatus.APPLIED
    assert result.arm == ToolArm.SKRY_TREESITTER_CPG
    assert bandit.select_arm() == ToolArm.SKRY_TREESITTER_CPG
    assert bandit.arms[ToolArm.SKRY_TREESITTER_CPG].empirical_mean > 0.0


def test_pkg162_ranker_sui_prover_maps_and_rewards():
    bandit = Ucb1Bandit()
    result = apply_observation_reward(bandit, _obs(framework_id="sui-prover"))
    assert result.status == RankerApplyStatus.APPLIED
    assert result.arm == ToolArm.SUI_MOVE_PROVER


def test_pkg162_ranker_movy_without_provenance_is_unresolved():
    bandit = Ucb1Bandit()
    before = sum(s.pulls for s in bandit.arms.values())
    result = apply_observation_reward(bandit, _obs(framework_id="movy"))
    assert result.status == RankerApplyStatus.UNRESOLVED_MOVY_SUBTOOL
    assert sum(s.pulls for s in bandit.arms.values()) == before


def test_pkg162_ranker_movy_subtool_provenance_resolves():
    bandit = Ucb1Bandit()
    fuzz = apply_observation_reward(bandit, _obs(framework_id="movy"), movy_subtool="fuzz")
    concolic = apply_observation_reward(bandit, _obs(framework_id="movy"), movy_subtool="replay-seed")
    assert fuzz.arm == ToolArm.MOVY_FUZZER and concolic.arm == ToolArm.MOVY_CONCOLIC
    assert fuzz.status == concolic.status == RankerApplyStatus.APPLIED


def test_pkg162_ranker_unknown_framework_fails_closed():
    bandit = Ucb1Bandit()
    result = apply_observation_reward(bandit, _obs(framework_id="some-new-tool"))
    assert result.status == RankerApplyStatus.UNKNOWN_FRAMEWORK_ID


def test_pkg162_ranker_known_frameworks_without_pool_arm_are_explicit():
    bandit = Ucb1Bandit()
    for fid in sorted(KNOWN_NO_POOL_ARM_FRAMEWORKS):
        result = apply_observation_reward(bandit, _obs(framework_id=fid))
        assert result.status == RankerApplyStatus.NO_POOL_ARM, fid


def test_pkg162_ranker_pool_assignment_is_enforced():
    # The reward arm must run in the live orchestrator pool — here the pool
    # runs only Movy arms, so a skry reward is refused.
    bandit = Ucb1Bandit()
    pool = [ToolArm.MOVY_FUZZER, ToolArm.MOVY_CONCOLIC]
    result = apply_observation_reward(bandit, _obs(), pool_arms=pool)
    assert result.status == RankerApplyStatus.NO_POOL_ARM
    assert bandit.arms[ToolArm.SKRY_TREESITTER_CPG].pulls == 0
    # With skry actually in the pool, the same observation applies.
    ok = apply_observation_reward(bandit, _obs(), pool_arms=pool + [ToolArm.SKRY_TREESITTER_CPG])
    assert ok.status == RankerApplyStatus.APPLIED


def test_pkg162_ranker_late_v1_generation_never_rewards_v2():
    bandit = Ucb1Bandit()
    obs = _obs(generation=1, package_digest="b" * 64)
    result = apply_observation_reward(
        bandit, obs, current_generation=2, current_package_digest="c" * 64
    )
    assert result.status == RankerApplyStatus.LATE_GENERATION_IGNORED
    assert sum(s.pulls for s in bandit.arms.values()) == 0
    # Stale digest with the SAME generation is also ignored (identity separation).
    stale = apply_observation_reward(
        bandit,
        _obs(package_digest="b" * 64),
        current_package_digest="c" * 64,
    )
    assert stale.status == RankerApplyStatus.LATE_GENERATION_IGNORED


def test_pkg162_ranker_calibration_never_rewards_or_pollutes():
    bandit = Ucb1Bandit()
    result = apply_observation_reward(bandit, _obs(reward_class="CALIBRATION_ONLY"))
    assert result.status == RankerApplyStatus.CALIBRATION_ONLY_NO_REWARD
    assert sum(s.pulls for s in bandit.arms.values()) == 0


def test_pkg162_ranker_timeout_error_unproven_record_zero_reward_pull():
    bandit = Ucb1Bandit()
    for cls in ("TIMEOUT", "ERROR", "UNPROVEN"):
        result = apply_observation_reward(bandit, _obs(reward_class=cls))
        assert result.status == RankerApplyStatus.APPLIED
        assert result.reward == 0.0
    assert bandit.arms[ToolArm.SKRY_TREESITTER_CPG].pulls == 3
    assert bandit.arms[ToolArm.SKRY_TREESITTER_CPG].total_reward == 0.0


def test_pkg162_ranker_class3_refuted_idempotent_per_key():
    bandit = Ucb1Bandit()
    seen = set()
    obs = _obs(reward_class="CLASS3_REFUTED", generation=7, package_digest="d" * 64)
    first = apply_observation_reward(bandit, obs, seen_keys=seen)
    second = apply_observation_reward(bandit, dict(obs), seen_keys=seen)
    assert first.status == RankerApplyStatus.APPLIED and first.reward == 0.30
    assert second.status == RankerApplyStatus.DUPLICATE_IGNORED
    assert bandit.arms[ToolArm.SKRY_TREESITTER_CPG].pulls == 1


def test_pkg162_ranker_invalid_observations_fail_closed():
    bandit = Ucb1Bandit()
    for bad in (
        _obs(framework_id=""),
        _obs(reward_class="SOMETHING_ELSE"),
        _obs(observed_delta=-1.0),
        _obs(observed_delta="many"),
    ):
        result = apply_observation_reward(bandit, bad)
        assert result.status == RankerApplyStatus.INVALID_OBSERVATION
    assert sum(s.pulls for s in bandit.arms.values()) == 0


def test_pkg162_ranker_mapping_table_is_canonical_and_complete_for_pool_arms():
    # Every mapped arm must be a real ToolArm; aliases resolve consistently.
    assert set(FRAMEWORK_ID_TO_TOOL_ARM.values()) <= set(ToolArm)
    assert reward_key("skry", "t", "d" * 64, 3) == ("skry", "t", "d" * 64, 3)
    assert "movy" not in FRAMEWORK_ID_TO_TOOL_ARM
