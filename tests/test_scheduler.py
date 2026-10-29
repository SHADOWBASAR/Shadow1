import unittest
from src.sui_audit_workflow.scheduler import (
    ToolArm,
    KnowledgeStoreClass,
    Ucb1Bandit,
    AntiLoopCircuitBreaker,
    CircuitBreakerStatus,
    resolve_knowledge_store,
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
        status1 = breaker.record_step(ToolArm.BELOBOG_CONCOLIC, current_drift=100.0)
        self.assertEqual(status1, CircuitBreakerStatus.NORMAL)

        # Step 2: Stagnant (identical drift) -> WARNING
        status2 = breaker.record_step(ToolArm.BELOBOG_CONCOLIC, current_drift=100.0)
        self.assertEqual(status2, CircuitBreakerStatus.WARNING)
        self.assertTrue(breaker.can_proceed())

        # Step 3: Stagnant (within epsilon) -> WARNING (step 2)
        status3 = breaker.record_step(ToolArm.BELOBOG_CONCOLIC, current_drift=100.000001)
        self.assertEqual(status3, CircuitBreakerStatus.WARNING)
        self.assertTrue(breaker.can_proceed())

        # Step 4: Stagnant again -> 3rd stagnant step -> TRIPPED!
        status4 = breaker.record_step(ToolArm.BELOBOG_CONCOLIC, current_drift=100.0)
        self.assertEqual(status4, CircuitBreakerStatus.TRIPPED)
        self.assertFalse(breaker.can_proceed())

    def test_circuit_breaker_reset_for_new_target(self):
        breaker = AntiLoopCircuitBreaker(max_stagnant_iterations=2)
        breaker.record_step(ToolArm.BELOBOG_CONCOLIC, 50.0)
        breaker.record_step(ToolArm.BELOBOG_CONCOLIC, 50.0)
        breaker.record_step(ToolArm.BELOBOG_CONCOLIC, 50.0)
        self.assertFalse(breaker.can_proceed())

        breaker.reset_for_new_target()
        self.assertTrue(breaker.can_proceed())
        self.assertEqual(breaker.status, CircuitBreakerStatus.RESET)

    def test_knowledge_store_routing(self):
        self.assertEqual(resolve_knowledge_store(ToolArm.REVELA_DECOMPILER), KnowledgeStoreClass.CODEWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.BELOBOG_CONCOLIC), KnowledgeStoreClass.LAUFZEITWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.PARALLAX_FORK_REPLAY), KnowledgeStoreClass.LAUFZEITWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.SUI_MOVE_PROVER), KnowledgeStoreClass.VERIFIKATIONSWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.Z3_CVC5_SMT), KnowledgeStoreClass.VERIFIKATIONSWISSEN)
        self.assertEqual(resolve_knowledge_store(ToolArm.SUI_EDSS_SENSOR), KnowledgeStoreClass.GRAPHWISSEN)


if __name__ == "__main__":
    unittest.main()

