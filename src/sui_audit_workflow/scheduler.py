"""UCB1 Contextual Multi-Armed Bandit & Anti-Loop Circuit Breaker in Python.

Implements:
- Model 4: UCB1 Multi-Armed Bandit for dynamic tool arm allocation.
- Anti-Loop Circuit Breaker monitoring invariant drift (I_drift) and error signatures.
- Unified Knowledge Store routing across the 5 stores:
  Dokuwissen, Codewissen, Laufzeitwissen, Verifikationswissen, Graphwissen.
"""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


class ToolArm(str, enum.Enum):
    BELOBOG_CONCOLIC = "Belobog_Concolic"
    MOVY_FUZZER = "Movy_Fuzzer"
    SUI_MOVE_PROVER = "Sui_Move_Prover"
    Z3_CVC5_SMT = "Z3_cvc5_SMT"
    PARALLAX_FORK_REPLAY = "PARALLAX_Fork_Replay"
    CERTORA_CVLM = "Certora_cvlm"
    REVELA_DECOMPILER = "Revela_Decompiler"
    SKRY_TREESITTER_CPG = "Skry_TreeSitter_CPG"
    SUI_EDSS_SENSOR = "Sui_EDSS_Sensor"


class KnowledgeStoreClass(str, enum.Enum):
    DOKUWISSEN = "dokuwissen"
    CODEWISSEN = "codewissen"
    LAUFZEITWISSEN = "laufzeitwissen"
    VERIFIKATIONSWISSEN = "verifikationswissen"
    GRAPHWISSEN = "graphwissen"


@dataclass
class ArmStats:
    pulls: int = 0
    total_reward: float = 0.0
    empirical_mean: float = 0.0
    last_selected_step: int = 0


class Ucb1Bandit:
    """UCB1 Multi-Armed Bandit Scheduler for framework budget allocation.

    a_t = argmax_{a in A} ( hat{mu}_a + c * sqrt(ln(t) / N_a(t)) )
    """

    def __init__(self, exploration_c: float = 1.41421356) -> None:
        self.exploration_c = exploration_c
        self.total_steps: int = 0
        self.arms: Dict[ToolArm, ArmStats] = {arm: ArmStats() for arm in ToolArm}

    def select_arm(self) -> ToolArm:
        """Selects optimal tool arm. Unpulled arms get infinite priority."""
        for arm in ToolArm:
            if self.arms[arm].pulls == 0:
                return arm

        ln_t = math.log(self.total_steps)
        best_arm = ToolArm.BELOBOG_CONCOLIC
        highest_score = float("-inf")

        for arm, stats in self.arms.items():
            exploration_term = self.exploration_c * math.sqrt(ln_t / stats.pulls)
            score = stats.empirical_mean + exploration_term
            if score > highest_score:
                highest_score = score
                best_arm = arm

        return best_arm

    def update_reward(self, arm: ToolArm, reward: float) -> None:
        self.total_steps += 1
        stats = self.arms[arm]
        stats.pulls += 1
        stats.total_reward += reward
        stats.empirical_mean = stats.total_reward / stats.pulls
        stats.last_selected_step = self.total_steps

    def penalize_arm(self, arm: ToolArm, penalty: float = 1.0) -> None:
        self.update_reward(arm, -abs(penalty))


class CircuitBreakerStatus(str, enum.Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    TRIPPED = "TRIPPED"
    RESET = "RESET"


class AntiLoopCircuitBreaker:
    """Monitors invariant drift and error signatures to prevent reasoning loops."""

    def __init__(self, max_stagnant_iterations: int = 3, drift_epsilon: float = 1e-5) -> None:
        self.max_stagnant_iterations = max_stagnant_iterations
        self.drift_epsilon = drift_epsilon
        self.consecutive_stagnant_steps: int = 0
        self.last_drift_metric: float = 0.0
        self.last_error_signature: Optional[str] = None
        self.status: CircuitBreakerStatus = CircuitBreakerStatus.NORMAL
        self.active_tool: Optional[ToolArm] = None

    def record_step(
        self,
        tool: ToolArm,
        current_drift: float,
        error_signature: Optional[str] = None,
    ) -> CircuitBreakerStatus:
        self.active_tool = tool
        delta_drift = abs(current_drift - self.last_drift_metric)
        same_error = bool(self.last_error_signature and self.last_error_signature == error_signature)

        if delta_drift < self.drift_epsilon or same_error:
            self.consecutive_stagnant_steps += 1
        else:
            self.consecutive_stagnant_steps = 0
            self.status = CircuitBreakerStatus.NORMAL

        self.last_drift_metric = current_drift
        self.last_error_signature = error_signature

        if self.consecutive_stagnant_steps >= self.max_stagnant_iterations:
            self.status = CircuitBreakerStatus.TRIPPED
        elif self.consecutive_stagnant_steps > 0:
            self.status = CircuitBreakerStatus.WARNING

        return self.status

    def can_proceed(self) -> bool:
        return self.status != CircuitBreakerStatus.TRIPPED

    def reset_for_new_target(self) -> None:
        self.consecutive_stagnant_steps = 0
        self.last_drift_metric = 0.0
        self.last_error_signature = None
        self.status = CircuitBreakerStatus.RESET
        self.active_tool = None


def resolve_knowledge_store(tool: ToolArm) -> KnowledgeStoreClass:
    """Direct mapping from tool arm to designated knowledge store."""
    if tool in (ToolArm.REVELA_DECOMPILER, ToolArm.SKRY_TREESITTER_CPG):
        return KnowledgeStoreClass.CODEWISSEN
    if tool in (ToolArm.BELOBOG_CONCOLIC, ToolArm.MOVY_FUZZER, ToolArm.PARALLAX_FORK_REPLAY):
        return KnowledgeStoreClass.LAUFZEITWISSEN
    if tool in (ToolArm.SUI_MOVE_PROVER, ToolArm.Z3_CVC5_SMT, ToolArm.CERTORA_CVLM):
        return KnowledgeStoreClass.VERIFIKATIONSWISSEN
    return KnowledgeStoreClass.GRAPHWISSEN

