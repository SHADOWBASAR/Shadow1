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

# Canonical UCB1 / Reward / Gate-B Bayes constants harmonized 1:1 with `rust_controller/src/scheduler.rs` (`PKG-22B`)
CANONICAL_UCB_GAMMA: float = 0.95
REWARD_WEIGHT_COVERAGE: float = 0.35
REWARD_WEIGHT_SMT_IG: float = 0.25
REWARD_WEIGHT_ORTHOGONAL_WITNESS: float = 0.30
REWARD_WEIGHT_DURATION_PENALTY: float = 0.10
CANONICAL_REWARD_WEIGHTS: Tuple[float, float, float, float] = (
    REWARD_WEIGHT_COVERAGE,
    REWARD_WEIGHT_SMT_IG,
    REWARD_WEIGHT_ORTHOGONAL_WITNESS,
    -REWARD_WEIGHT_DURATION_PENALTY,
)
CANONICAL_BAYES_PRIOR: float = 0.15
CANONICAL_BAYES_SENSITIVITY: float = 0.90
CANONICAL_BAYES_FPR: float = 0.10
CANONICAL_GATE_B_THRESHOLD: float = 0.9346


def compute_measured_reward(
    coverage_delta_bps: int,
    smt_ig_bits: float,
    has_orthogonal_witness: bool,
    duration_ms: int,
    budget_ms: int,
    fp_penalty: float = 0.0,
) -> float:
    """Zero-mock measured reward computation matching `rust_controller/src/scheduler.rs::compute_measured_reward`."""
    cov = REWARD_WEIGHT_COVERAGE * min(1.0, max(0, int(coverage_delta_bps)) / 10_000.0)
    smt_val = float(smt_ig_bits)
    if not math.isfinite(smt_val) or smt_val < 0.0:
        smt_val = 0.0
    smt = REWARD_WEIGHT_SMT_IG * min(1.0, smt_val / 64.0)
    wit = REWARD_WEIGHT_ORTHOGONAL_WITNESS if has_orthogonal_witness else 0.0
    dur = REWARD_WEIGHT_DURATION_PENALTY * min(1.0, max(0, int(duration_ms)) / max(1, int(budget_ms)))
    pen_val = float(fp_penalty)
    pen = max(0.0, pen_val) if math.isfinite(pen_val) else 0.0
    return max(0.0, min(1.0, cov + smt + wit - dur - pen))


def compute_grounded_execution_reward(
    execution_status: str,
    exit_code: int,
    formal_verdict: str,
    spec_provenance: str,
    witness_present: bool,
    coverage_delta_bps: int,
    smt_ig_bits: float,
    duration_ms: int,
    budget_ms: int,
    fp_penalty: float = 0.0,
) -> float:
    """Grounded execution reward matching `rust_controller/src/scheduler.rs::compute_grounded_execution_reward`."""
    formal_prover_counterexample_exit = (
        int(exit_code) == 1
        and formal_verdict.lower() == "counterexamplefound"
        and spec_provenance.lower()
        in (
            "target_bound_companion_spec",
            "model_spec_bound_to_target_digest",
            "formal_prover_spec",
            "certora_cvlm_spec",
        )
    )
    if (
        execution_status.lower() != "completed"
        or (int(exit_code) != 0 and not formal_prover_counterexample_exit)
        or formal_verdict.lower() in ("notapplicable", "toolerror")
        or spec_provenance.lower() == "model_template_ungrounded"
        or not witness_present
    ):
        return 0.0
    return compute_measured_reward(
        coverage_delta_bps=coverage_delta_bps,
        smt_ig_bits=smt_ig_bits,
        has_orthogonal_witness=True,
        duration_ms=duration_ms,
        budget_ms=budget_ms,
        fp_penalty=fp_penalty,
    )


def compute_two_witness_posterior(
    prior: float = CANONICAL_BAYES_PRIOR,
    sens1: float = CANONICAL_BAYES_SENSITIVITY,
    fpr1: float = CANONICAL_BAYES_FPR,
    sens2: float = CANONICAL_BAYES_SENSITIVITY,
    fpr2: float = CANONICAL_BAYES_FPR,
) -> float:
    """Two-witness Bayesian posterior `P(V | E1 and E2)` matching Rust Gate-B (`(0.15, 0.90, 0.10) -> 0.934615 >= 0.9346`)."""
    p_v = max(0.0, min(1.0, float(prior)))
    p_not_v = 1.0 - p_v
    num = p_v * float(sens1) * float(sens2)
    den = num + p_not_v * float(fpr1) * float(fpr2)
    return num / den if den > 0.0 else 0.0


class ToolArm(str, enum.Enum):
    MOVY_CONCOLIC = "Movy_Concolic"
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
    discounted_pulls: float = 0.0
    discounted_reward: float = 0.0
    penalty_offset: float = 0.0


class Ucb1Bandit:
    """UCB1 Multi-Armed Bandit Scheduler for framework budget allocation.

    a_t = argmax_{a in A} ( hat{mu}_a(gamma) + c * sqrt(ln(N(gamma)) / n_a(gamma)) + penalty_offset_a )
    """

    DEFAULT_GAMMA: float = CANONICAL_UCB_GAMMA

    def __init__(self, exploration_c: float = 1.41421356, gamma: float = CANONICAL_UCB_GAMMA) -> None:
        self.exploration_c = exploration_c
        self.gamma: float = float(gamma)
        self.total_steps: int = 0
        self.total_discounted_pulls: float = 0.0
        self.arms: Dict[ToolArm, ArmStats] = {arm: ArmStats() for arm in ToolArm}

    def get_arm_ucb_score(self, arm: ToolArm) -> float:
        """Compute discounted UCB1 score including separate Cognee penalty_offset in [-0.40, 0.0]."""
        stats = self.arms[arm]
        if stats.pulls == 0:
            return float("inf")
        n_tot = max(
            1.0,
            self.total_discounted_pulls if self.total_discounted_pulls > 0.0 else float(self.total_steps),
        )
        eff_pulls = stats.discounted_pulls if stats.discounted_pulls > 1e-12 else float(stats.pulls)
        ln_t = math.log(n_tot)
        exploration_term = self.exploration_c * math.sqrt(ln_t / eff_pulls)
        return stats.empirical_mean + exploration_term + stats.penalty_offset

    def select_arm(self) -> ToolArm:
        """Selects optimal tool arm. Unpulled arms get infinite priority."""
        for arm in ToolArm:
            if self.arms[arm].pulls == 0:
                return arm

        best_arm = ToolArm.MOVY_FUZZER
        highest_score = float("-inf")

        for arm in self.arms:
            score = self.get_arm_ucb_score(arm)
            if score > highest_score:
                highest_score = score
                best_arm = arm

        return best_arm

    def update_reward(self, arm: ToolArm, reward: float) -> None:
        self.total_steps += 1
        for st in self.arms.values():
            st.discounted_pulls *= self.gamma
            st.discounted_reward *= self.gamma
        stats = self.arms[arm]
        stats.pulls += 1
        stats.total_reward += reward
        stats.discounted_pulls += 1.0
        stats.discounted_reward += reward
        stats.empirical_mean = (
            stats.discounted_reward / stats.discounted_pulls
            if stats.discounted_pulls > 1e-12
            else (stats.total_reward / stats.pulls if stats.pulls > 0 else 0.0)
        )
        stats.last_selected_step = self.total_steps
        self.total_discounted_pulls = sum(st.discounted_pulls for st in self.arms.values())

    def penalize_arm(self, arm: ToolArm, penalty: float = 0.15) -> float:
        """Adjust separate penalty_offset clamped to [-0.40, 0.0] without incrementing pulls or total_steps."""
        stats = self.arms[arm]
        delta = -abs(float(penalty))
        stats.penalty_offset = round(max(-0.40, min(0.0, stats.penalty_offset + delta)), 4)
        return stats.penalty_offset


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
    if tool in (ToolArm.MOVY_CONCOLIC, ToolArm.MOVY_FUZZER, ToolArm.PARALLAX_FORK_REPLAY):
        return KnowledgeStoreClass.LAUFZEITWISSEN
    if tool in (ToolArm.SUI_MOVE_PROVER, ToolArm.Z3_CVC5_SMT, ToolArm.CERTORA_CVLM):
        return KnowledgeStoreClass.VERIFIKATIONSWISSEN
    return KnowledgeStoreClass.GRAPHWISSEN


def compute_defensive_leontief_prior(adjoint_leverage: float, visits: int = 0) -> float:
    """Bounded E1 prior weight (`<= 0.20 / (1 + visits)`, zero synthetic pulls/rewards)."""
    try:
        val = float(adjoint_leverage)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(val) or val <= 0.0:
        return 0.0
    cap = 0.20 / (1.0 + max(0, int(visits)))
    return min(0.20, val, cap)


@dataclass
class EventResetArmStats:
    arm_id: str
    package_digest: str = ""
    raw_pulls: int = 0
    pulls: float = 0.0
    total_reward: float = 0.0
    e1_leontief_prior: float = 0.0
    reset_count: int = 0


class EventResetUcbBandit:
    """Non-discounted Event-Reset UCB paired with fail-closed Sparse-Leontief adjoint priors.

    Harmonized 1:1 with ``crates/scheduler/src/lib.rs::EventResetUcbArmState``:
    - Retains grounded evidence without continuous per-step gamma decay during stable epochs.
    - Applies an 80% soft reset strictly when a real package-digest / upgrade trigger fires.
    - Ranks unvisited arms deterministically by bounded Leontief adjoint leverage (<= 0.20 / (1+v))
      without fabricating synthetic pulls or rewards.
    """

    def __init__(self, exploration_c: float = 1.41421356, default_retention: float = 0.80) -> None:
        self.exploration_c = float(exploration_c)
        self.default_retention = max(0.10, min(0.95, float(default_retention)))
        self.arms: Dict[str, EventResetArmStats] = {}

    def register_arm(self, arm_id: str, *, package_digest: str = "", adjoint_leverage: float = 0.0) -> EventResetArmStats:
        st = self.arms.get(arm_id)
        if st is None:
            st = EventResetArmStats(arm_id=arm_id, package_digest=package_digest)
            self.arms[arm_id] = st
        elif package_digest and st.package_digest != package_digest:
            self.apply_event_soft_reset(arm_id, old_digest=st.package_digest, new_digest=package_digest)
        st.e1_leontief_prior = compute_defensive_leontief_prior(adjoint_leverage, st.raw_pulls)
        return st

    def record_grounded_step(self, arm_id: str, reward: float) -> None:
        st = self.arms.setdefault(arm_id, EventResetArmStats(arm_id=arm_id))
        safe_r = float(reward) if math.isfinite(float(reward)) else 0.0
        safe_r = max(0.0, min(1.0, safe_r))
        st.raw_pulls += 1
        st.pulls += 1.0
        st.total_reward += safe_r
        st.e1_leontief_prior = compute_defensive_leontief_prior(st.e1_leontief_prior, st.raw_pulls)

    def apply_event_soft_reset(
        self,
        arm_id: str,
        *,
        old_digest: str,
        new_digest: str,
        retention_gamma: Optional[float] = None,
    ) -> bool:
        if old_digest == new_digest or arm_id not in self.arms:
            return False
        st = self.arms[arm_id]
        retention = self.default_retention if retention_gamma is None else max(0.10, min(0.95, float(retention_gamma)))
        st.pulls *= retention
        st.total_reward *= retention
        st.package_digest = new_digest
        st.reset_count += 1
        return True

    def score_arm(self, arm_id: str) -> float:
        st = self.arms[arm_id]
        bounded_prior = compute_defensive_leontief_prior(st.e1_leontief_prior, st.raw_pulls)
        if st.raw_pulls == 0 or st.pulls <= 1e-6:
            return 1_000_000.0 + bounded_prior
        total_pulls = max(1.0, sum(a.pulls for a in self.arms.values()))
        mean = st.total_reward / st.pulls
        pad = self.exploration_c * math.sqrt(math.log(total_pulls) / st.pulls)
        return mean + pad + bounded_prior

    def select_arm(self) -> str:
        if not self.arms:
            raise ValueError("No arms registered in EventResetUcbBandit")
        return max(self.arms.keys(), key=lambda aid: (self.score_arm(aid), aid))


def rank_targets_with_leontief_and_event_reset_ucb(
    matrix: List[List[float]],
    direct_weights: List[float],
    node_ids: List[str],
    bandit: Optional[EventResetUcbBandit] = None,
) -> Dict[str, Any]:
    """Compute fail-closed Sparse-Leontief adjoint leverage and rank targets via Event-Reset UCB.

    Reuses the exact 5 fail-closed numerical guards from ``research/quality_atlas/effort_leontief.py``.
    """
    from research.quality_atlas.effort_leontief import _verify_five_leontief_guards

    n = len(node_ids)
    if n == 0 or len(direct_weights) != n or len(matrix) != n:
        raise ValueError("matrix, direct_weights, and node_ids must have matching non-zero length")

    # Fixed-point Neumann iteration for (I - A) x = d (primal) and (I - A)^T y = d (adjoint)
    x = list(direct_weights)
    y = list(direct_weights)
    for _ in range(256):
        nx = [direct_weights[i] + sum(matrix[i][j] * x[j] for j in range(n)) for i in range(n)]
        ny = [direct_weights[j] + sum(matrix[i][j] * y[i] for i in range(n)) for j in range(n)]
        dx = max(abs(nx[i] - x[i]) for i in range(n))
        dy = max(abs(ny[i] - y[i]) for i in range(n))
        x, y = nx, ny
        if max(dx, dy) <= 1e-12:
            break

    radius_bound, res_linf, res_l1, cond_bound = _verify_five_leontief_guards(matrix, direct_weights, x)

    # Guards 3/4 for the adjoint system (I - A^T) y = d: the adjoint leverage seeds
    # bounded E1 priors, so a negative or inconsistent adjoint must fail closed too.
    adjoint_resid = [
        y[j] - sum(matrix[i][j] * y[i] for i in range(n)) - direct_weights[j]
        for j in range(n)
    ]
    adjoint_res_linf = max((abs(v) for v in adjoint_resid), default=0.0)
    adjoint_res_l1 = sum(abs(v) for v in adjoint_resid)
    adjoint_ref_linf = max((abs(v) for v in direct_weights), default=0.0)
    adjoint_ref_l1 = max(sum(direct_weights), 1.0)
    if any(v < -1e-9 for v in y):
        raise ValueError("negative adjoint leverage solution")
    if adjoint_res_linf > 1e-9 * max(adjoint_ref_linf, 1.0) or adjoint_res_l1 > 1e-9 * adjoint_ref_l1:
        raise ValueError(
            f"adjoint residual linf={adjoint_res_linf} l1={adjoint_res_l1} exceeds tolerance 1e-9"
        )

    b = bandit if bandit is not None else EventResetUcbBandit()
    for i, nid in enumerate(node_ids):
        b.register_arm(nid, adjoint_leverage=y[i])
    ranked = sorted(
        (
            {
                "node_id": nid,
                "primal": round(x[i], 6),
                "adjoint_leverage": round(y[i], 6),
                "e1_prior_clamped": round(b.arms[nid].e1_leontief_prior, 6),
                "raw_pulls": b.arms[nid].raw_pulls,
                "total_reward": round(b.arms[nid].total_reward, 6),
                "ucb_score": round(b.score_arm(nid), 6),
            }
            for i, nid in enumerate(node_ids)
        ),
        key=lambda item: item["ucb_score"],
        reverse=True,
    )
    return {
        "guards": {
            "radius_bound": radius_bound,
            "residual_linf": res_linf,
            "residual_l1": res_l1,
            "cond_bound": cond_bound,
            "adjoint_residual_linf": adjoint_res_linf,
            "adjoint_residual_l1": adjoint_res_l1,
        },
        "ranked": ranked,
    }

