"""Offline ledger checks; no tool selection, dispatch, or runtime parity claim."""

from dataclasses import asdict
from pathlib import Path
import re

import pytest

from src.sui_audit_workflow import scheduler


def test_default_discount_applies_to_old_observations_only():
    bandit = scheduler.Ucb1Bandit()
    assert bandit.gamma == 0.95
    arm = next(iter(bandit.arms))
    bandit.update_reward(arm, 1.0)
    bandit.update_reward(arm, 0.0)
    stats = bandit.arms[arm]
    assert stats.discounted_reward == pytest.approx(0.95)
    assert stats.discounted_pulls == pytest.approx(1.95)
    assert stats.pulls == bandit.total_steps == 2


def test_penalty_is_not_an_observation():
    bandit = scheduler.Ucb1Bandit()
    arm = next(iter(bandit.arms))
    bandit.update_reward(arm, 0.5)
    before = {key: asdict(stats) for key, stats in bandit.arms.items()}
    totals = bandit.total_steps, bandit.total_discounted_pulls
    bandit.penalize_arm(arm, 0.15)
    before[arm]['penalty_offset'] = -0.15
    assert {key: asdict(stats) for key, stats in bandit.arms.items()} == before
    assert (bandit.total_steps, bandit.total_discounted_pulls) == totals


def test_rust_declared_gamma_and_signed_weights_match_python():
    rust = Path(__file__).resolve().parents[1] / 'rust_controller/src/scheduler.rs'
    declared = dict(re.findall(
        r'^pub const (CANONICAL_\w+): f64 = (-?\d+\.\d+);$',
        rust.read_text(encoding='utf-8'), re.MULTILINE,
    ))
    assert float(declared['CANONICAL_UCB_GAMMA']) == scheduler.CANONICAL_UCB_GAMMA
    names = ('COVERAGE', 'NOVELTY', 'WITNESS', 'COST_PENALTY')
    weights = tuple(float(declared[f'CANONICAL_REWARD_WEIGHT_{name}']) for name in names)
    assert weights == scheduler.CANONICAL_REWARD_WEIGHTS
