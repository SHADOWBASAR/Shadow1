import unittest
from research.quality_atlas.effort_leontief import AtlasError

from src.sui_audit_workflow.scheduler import (
    ToolArm,
    KnowledgeStoreClass,
    Ucb1Bandit,
    AntiLoopCircuitBreaker,
    CircuitBreakerStatus,
    resolve_knowledge_store,
    EventResetUcbBandit,
    compute_defensive_leontief_prior,
    rank_targets_with_leontief_and_event_reset_ucb,
)


class TestSchedulerAndCircuitBreaker(unittest.TestCase):
    def test_bandit_initial_exploration(self):
        bandit = Ucb1Bandit()
        # All 9 arms must be pulled first in round-robin fashion
        pulled_arms = set()
        for _ in range(len(ToolArm)):
            arm = bandit.select_arm()
            bandit.update_reward(arm, reward=0.5)
            pulled_arms.add(arm)

        self.assertEqual(len(pulled_arms), len(ToolArm))
        self.assertEqual(bandit.total_steps, len(ToolArm))

    def test_bandit_converges_to_high_reward_arm(self):
        bandit = Ucb1Bandit(exploration_c=0.1)  # Low exploration to test exploitation
        # Initialize all arms with a small base pull
        for arm in ToolArm:
            bandit.update_reward(arm, reward=0.1)

        # Give Z3_CVC5_SMT high rewards repeatedly
        for _ in range(20):
            bandit.update_reward(ToolArm.Z3_CVC5_SMT, reward=1.0)

        # The bandit should strongly prefer Z3_CVC5_SMT
        selected = bandit.select_arm()
        self.assertEqual(selected, ToolArm.Z3_CVC5_SMT)

    def test_circuit_breaker_trips_after_3_stagnant_steps(self):
        breaker = AntiLoopCircuitBreaker(max_stagnant_iterations=3, drift_epsilon=1e-5)
        self.assertTrue(breaker.can_proceed())

        # Step 1: Normal with initial drift
        status1 = breaker.record_step(ToolArm.MOVY_CONCOLIC, current_drift=100.0)
        self.assertEqual(status1, CircuitBreakerStatus.NORMAL)

        # Step 2: Stagnant (identical drift) -> WARNING
        status2 = breaker.record_step(ToolArm.MOVY_CONCOLIC, current_drift=100.0)
        self.assertEqual(status2, CircuitBreakerStatus.WARNING)
        self.assertTrue(breaker.can_proceed())

        # Step 3: Stagnant (within epsilon) -> WARNING (step 2)
        status3 = breaker.record_step(ToolArm.MOVY_CONCOLIC, current_drift=100.000001)
        self.assertEqual(status3, CircuitBreakerStatus.WARNING)
        self.assertTrue(breaker.can_proceed())

        # Step 4: Stagnant again -> 3rd stagnant step -> TRIPPED!
        status4 = breaker.record_step(ToolArm.MOVY_CONCOLIC, current_drift=100.0)
        self.assertEqual(status4, CircuitBreakerStatus.TRIPPED)
        self.assertFalse(breaker.can_proceed())

    def test_circuit_breaker_reset_for_new_target(self):
        breaker = AntiLoopCircuitBreaker(max_stagnant_iterations=2)
        breaker.record_step(ToolArm.MOVY_CONCOLIC, 50.0)
        breaker.record_step(ToolArm.MOVY_CONCOLIC, 50.0)
        breaker.record_step(ToolArm.MOVY_CONCOLIC, 50.0)
        self.assertFalse(breaker.can_proceed())

        breaker.reset_for_new_target()
        self.assertTrue(breaker.can_proceed())
        self.assertEqual(breaker.status, CircuitBreakerStatus.RESET)

    def test_knowledge_store_routing(self):
        self.assertEqual(resolve_knowledge_store(ToolArm.REVELA_DECOMPILER), KnowledgeStoreClass.CODEWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.MOVY_CONCOLIC), KnowledgeStoreClass.LAUFZEITWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.PARALLAX_FORK_REPLAY), KnowledgeStoreClass.LAUFZEITWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.SUI_MOVE_PROVER), KnowledgeStoreClass.VERIFIKATIONSWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.Z3_CVC5_SMT), KnowledgeStoreClass.VERIFIKATIONSWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.SUI_EDSS_SENSOR), KnowledgeStoreClass.GRAPHWISSEN)


class TestEventResetUcbBandit(unittest.TestCase):
    """PKG-148D-T3: Event-Reset Contextual UCB contract (spec 2026-12-21 section 4)."""

    def test_zero_synthetic_pulls_and_bounded_prior_ranking(self):
        bandit = EventResetUcbBandit()
        oracle = bandit.register_arm("pyth_oracle_read", adjoint_leverage=1.5796)
        helper = bandit.register_arm("math_helper", adjoint_leverage=0.05)
        for st in (oracle, helper):
            self.assertEqual(st.raw_pulls, 0)
            self.assertEqual(st.pulls, 0.0)
            self.assertEqual(st.total_reward, 0.0)
        self.assertAlmostEqual(oracle.e1_leontief_prior, 0.20, places=12)
        self.assertLessEqual(oracle.e1_leontief_prior, 0.20 / (1 + oracle.raw_pulls) + 1e-12)
        self.assertLessEqual(helper.e1_leontief_prior, 0.05 + 1e-12)
        self.assertGreater(bandit.score_arm("pyth_oracle_read"), bandit.score_arm("math_helper"))
        self.assertEqual(bandit.select_arm(), "pyth_oracle_read")

    def test_e1_prior_cap_decays_with_visits_and_rejects_invalid(self):
        self.assertEqual(compute_defensive_leontief_prior(1.5, visits=0), 0.20)
        self.assertAlmostEqual(compute_defensive_leontief_prior(1.5, visits=4), 0.20 / 5, places=12)
        self.assertAlmostEqual(compute_defensive_leontief_prior(0.07, visits=99), 0.20 / 100, places=12)
        self.assertEqual(compute_defensive_leontief_prior(float("nan"), visits=0), 0.0)
        self.assertEqual(compute_defensive_leontief_prior(-0.5, visits=0), 0.0)
        self.assertEqual(compute_defensive_leontief_prior("not-a-number", visits=0), 0.0)

    def test_no_continuous_gamma_decay_during_stable_epoch(self):
        bandit = EventResetUcbBandit()
        bandit.register_arm("navi_borrow", package_digest="dig_v1", adjoint_leverage=0.20)
        for _ in range(6):
            bandit.record_grounded_step("navi_borrow", 0.8)
        st = bandit.arms["navi_borrow"]
        self.assertEqual(st.raw_pulls, 6)
        self.assertAlmostEqual(st.pulls, 6.0, places=12)  # no per-step gamma=0.95 decay
        self.assertAlmostEqual(st.total_reward, 4.8, places=12)

    def test_soft_reset_strictly_on_package_digest_change(self):
        bandit = EventResetUcbBandit()
        bandit.register_arm("navi_borrow", package_digest="dig_v1", adjoint_leverage=0.20)
        for _ in range(4):
            bandit.record_grounded_step("navi_borrow", 0.8)
        # Same digest: registering again must NOT reset (stable epoch).
        bandit.register_arm("navi_borrow", package_digest="dig_v1")
        st = bandit.arms["navi_borrow"]
        self.assertEqual(st.reset_count, 0)
        self.assertAlmostEqual(st.pulls, 4.0, places=12)
        # Real UPGRADED_FROM digest transition: exactly one 80% soft reset.
        bandit.register_arm("navi_borrow", package_digest="dig_v2")
        st = bandit.arms["navi_borrow"]
        self.assertEqual(st.reset_count, 1)
        self.assertEqual(st.package_digest, "dig_v2")
        self.assertAlmostEqual(st.pulls, 3.2, places=12)
        self.assertAlmostEqual(st.total_reward, 2.56, places=12)
        # Explicit retention is clamped into [0.10, 0.95].
        self.assertTrue(bandit.apply_event_soft_reset(
            "navi_borrow", old_digest="dig_v2", new_digest="dig_v3", retention_gamma=0.05
        ))
        self.assertAlmostEqual(bandit.arms["navi_borrow"].pulls, 0.32, places=12)  # 0.10 clamp

    def test_rank_targets_guards_and_bounded_priors(self):
        matrix = [[0.0, 0.5], [0.25, 0.0]]  # A[target, source]
        result = rank_targets_with_leontief_and_event_reset_ucb(matrix, [1.0, 0.5], ["t0", "t1"])
        guards = result["guards"]
        self.assertLess(guards["radius_bound"], 1.0 - 1e-10)
        self.assertLessEqual(guards["residual_l1"], 1e-9)
        self.assertLessEqual(guards["adjoint_residual_l1"], 1e-9)
        self.assertLessEqual(guards["adjoint_residual_linf"], 1e-9)
        self.assertEqual(len(result["ranked"]), 2)
        for entry in result["ranked"]:
            self.assertGreaterEqual(entry["adjoint_leverage"], -1e-9)
            self.assertLessEqual(entry["e1_prior_clamped"], 0.20 + 1e-12)
            self.assertGreaterEqual(entry["raw_pulls"], 0)

    def test_rank_targets_fail_closed_on_unstable_system(self):
        with self.assertRaises(AtlasError):
            rank_targets_with_leontief_and_event_reset_ucb(
                [[0.9, 0.9], [0.9, 0.9]], [1.0, 1.0], ["t0", "t1"]
            )


if __name__ == "__main__":
    unittest.main()

