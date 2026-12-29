"""UCB1 Contextual Multi-Armed Bandit & Anti-Loop Circuit Breaker in Python.

Implements:
- Model 4: UCB1 Multi-Armed Bandit for dynamic tool arm allocation.
- Anti-Loop Circuit Breaker monitoring invariant drift (I_drift) and error signatures.
- Unified Knowledge Store routing across the 5 stores:
  Dokuwissen, Codewissen, Laufzeitwissen, Verifikationswissen, Graphwissen.
"""

from __future__ import annotations

import enum
import json
import math
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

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
    # PKG-161 Stage C: Thompson posterior counters are fed exclusively by
    # VERIFIED execution outcomes (never by timeouts, errors, unavailability,
    # NotApplicable, mock or otherwise ungrounded runs).
    thompson_alpha: float = 0.0
    thompson_beta: float = 0.0
    verified_pulls: int = 0


class EventResetUcbBandit:
    """Non-discounted Event-Reset UCB paired with fail-closed Sparse-Leontief adjoint priors.

    Harmonized 1:1 with ``crates/scheduler/src/lib.rs::EventResetUcbArmState``:
    - Retains grounded evidence without continuous per-step gamma decay during stable epochs.
    - Applies an 80% soft reset strictly when a real package-digest / upgrade trigger fires.
    - Ranks unvisited arms deterministically by bounded Leontief adjoint leverage (<= 0.20 / (1+v))
      without fabricating synthetic pulls or rewards.
    """

    def __init__(
        self,
        exploration_c: float = 1.41421356,
        default_retention: float = 0.80,
        *,
        state_path: Optional[os.PathLike] = None,
    ) -> None:
        self.exploration_c = float(exploration_c)
        self.default_retention = max(0.10, min(0.95, float(default_retention)))
        self.arms: Dict[str, EventResetArmStats] = {}
        # PKG-161 Stage C: versioned persistent reward/bandit state so real
        # execution pulls/rewards survive across planning runs (never reset to
        # zero per run). Persistence is strictly opt-in via state_path.
        self.state_path: Optional[Path] = Path(state_path) if state_path is not None else None
        self.committed_assignments: Dict[str, Dict[str, Any]] = {}
        self.plan_sequence: int = 0
        self.state_write_count: int = 0
        # PKG162 (Coordinator-confirmed 2026-12-29): restart-safe ranker state.
        # seen_keys: idempotency set for one-time reward classes (identity-
        # separated keys, persisted with every bandit snapshot).  The UCB1
        # scheduler snapshot carries the observation-ranker bandit state so a
        # restart continues with the exact pulls/rewards.  Both default empty
        # and are OPTIONAL in the state file (old pkg161_v1 states migrate
        # additively -- nothing is lost or rewritten).
        self.seen_keys: set = set()
        self.ucb1_scheduler_snapshot: Dict[str, Any] = {}
        if self.state_path is not None and self.state_path.exists():
            self._load_state_file(self.state_path)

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
        # PKG161-REVIEW (1): a package upgrade starts a NEW Thompson
        # generation. The UCB exploitation history keeps the retention-scaled
        # pulls/rewards, but the old-digest posterior (alpha/beta and its
        # verified pull count) is generation-safely reset to zero so stale
        # rewards can never serve as the current posterior and the Thompson
        # gate cannot open on an old digest.
        st.thompson_alpha = 0.0
        st.thompson_beta = 0.0
        st.verified_pulls = 0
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


# ---------------------------------------------------------------------------
# PKG-161 Stage C: persistent Event-Reset UCB + verified-outcome Thompson
# ---------------------------------------------------------------------------
# Versioned on-disk reward/bandit state. Pulls and rewards from REAL grounded
# executions persist across planning runs (never zero per run). The file is
# the only source of cross-run history; nothing is fabricated on load and a
# missing file simply starts an empty (all-zero) state.
PERSISTENT_BANDIT_STATE_SCHEMA_VERSION: str = "pkg161_v1"
THOMPSON_WORKERS_ENV_FLAG: str = "SHADOW_ENABLE_THOMPSON_WORKERS"
DEFAULT_EXPLORATION_RESERVE_RATIO: float = 0.15

_ALLOWED_STATE_TOP_LEVEL_KEYS = frozenset(
    {
        "schema_version",
        "saved_at",
        "exploration_c",
        "default_retention",
        "plan_sequence",
        "state_write_count",
        "arms",
        "committed_assignments",
        # PKG162 (Coordinator-confirmed 2026-12-29): restart-safe ranker state.
        # Both keys are OPTIONAL on load (old pkg161_v1 states simply lack
        # them and keep every existing field -- additive migration, nothing
        # is lost or rewritten).
        "seen_keys",
        "ucb1_scheduler_snapshot",
    }
)
_ALLOWED_STATE_ARM_KEYS = frozenset(
    {
        "package_digest",
        "raw_pulls",
        "pulls",
        "total_reward",
        "e1_leontief_prior",
        "reset_count",
        "thompson_alpha",
        "thompson_beta",
        "verified_pulls",
    }
)


def _validated_state_float(value: Any, name: str, *, minimum: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"bandit state field {name} must be a finite float") from exc
    if not math.isfinite(result) or result < minimum:
        raise ValueError(f"bandit state field {name} must be finite and >= {minimum}")
    return result


def _validated_state_int(value: Any, name: str, *, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"bandit state field {name} must be an int >= {minimum}")
    return value


def load_persistent_bandit_state(path: os.PathLike) -> Dict[str, Any]:
    """Load and strictly validate a versioned persistent bandit state file.

    Fail-closed: any schema mismatch, unknown key, non-finite or negative
    numeric value raises ValueError instead of being silently repaired.
    """
    file_path = Path(path)
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"unreadable bandit state file {file_path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("bandit state must be a JSON object")
    if payload.get("schema_version") != PERSISTENT_BANDIT_STATE_SCHEMA_VERSION:
        raise ValueError(
            "unsupported bandit state schema_version: "
            f"{payload.get('schema_version')!r} (expected {PERSISTENT_BANDIT_STATE_SCHEMA_VERSION!r})"
        )
    unknown_top = set(payload) - _ALLOWED_STATE_TOP_LEVEL_KEYS
    if unknown_top:
        raise ValueError(f"unknown bandit state top-level keys: {sorted(unknown_top)}")
    arms = payload.get("arms")
    if not isinstance(arms, dict):
        raise ValueError("bandit state arms must be an object")
    for arm_id, arm_payload in arms.items():
        if not isinstance(arm_id, str) or not arm_id:
            raise ValueError("bandit state arm ids must be non-empty strings")
        if not isinstance(arm_payload, dict):
            raise ValueError(f"bandit state arm {arm_id!r} must be an object")
        unknown_arm = set(arm_payload) - _ALLOWED_STATE_ARM_KEYS
        if unknown_arm:
            raise ValueError(f"unknown keys in bandit state arm {arm_id!r}: {sorted(unknown_arm)}")
        _validated_state_int(arm_payload.get("raw_pulls"), f"arms.{arm_id}.raw_pulls")
        _validated_state_float(arm_payload.get("pulls"), f"arms.{arm_id}.pulls")
        _validated_state_float(arm_payload.get("total_reward"), f"arms.{arm_id}.total_reward")
        prior_value = _validated_state_float(
            arm_payload.get("e1_leontief_prior"), f"arms.{arm_id}.e1_leontief_prior"
        )
        # PKG161-REVIEW (3): no fake priors - the bounded E1 cap (<= 0.20)
        # from compute_defensive_leontief_prior is enforced on load too.
        if prior_value > 0.20 + 1e-12:
            raise ValueError(
                f"arms.{arm_id}.e1_leontief_prior exceeds the bounded E1 cap 0.20"
            )
        _validated_state_int(arm_payload.get("reset_count"), f"arms.{arm_id}.reset_count")
        _validated_state_float(arm_payload.get("thompson_alpha"), f"arms.{arm_id}.thompson_alpha")
        _validated_state_float(arm_payload.get("thompson_beta"), f"arms.{arm_id}.thompson_beta")
        _validated_state_int(arm_payload.get("verified_pulls"), f"arms.{arm_id}.verified_pulls")
        if not isinstance(arm_payload.get("package_digest"), str):
            raise ValueError(f"arms.{arm_id}.package_digest must be a string")
    committed = payload.get("committed_assignments")
    if not isinstance(committed, dict):
        raise ValueError("bandit state committed_assignments must be an object")
    for assignment_id, record in committed.items():
        if not isinstance(assignment_id, str) or not assignment_id:
            raise ValueError("committed assignment ids must be non-empty strings")
        if not isinstance(record, dict):
            raise ValueError(f"committed assignment {assignment_id!r} record is malformed")
        status = record.get("status")
        if status not in ("committed", "ungrounded_no_reward"):
            raise ValueError(
                f"committed assignment {assignment_id!r} has an unknown status {status!r}"
            )
        if not isinstance(record.get("arm_id"), str) or not record.get("arm_id"):
            raise ValueError(f"committed assignment {assignment_id!r} lacks a valid arm_id")
        # Strict replay-replay contract: the stored payload must round-trip
        # exactly, so a duplicate can be compared byte-identically.
        if type(record.get("outcome_verified")) is not bool:
            raise ValueError(
                f"committed assignment {assignment_id!r} outcome_verified must be a bool"
            )
        reward_record = record.get("reward")
        try:
            reward_value = float(reward_record)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(
                f"committed assignment {assignment_id!r} reward must be a finite float"
            ) from exc
        if not math.isfinite(reward_value) or not 0.0 <= reward_value <= 1.0:
            raise ValueError(
                f"committed assignment {assignment_id!r} reward must be in [0, 1]"
            )
        if status == "committed" and not record["outcome_verified"]:
            raise ValueError(
                f"committed assignment {assignment_id!r} claims committed status "
                "without a verified outcome"
            )
        if status == "ungrounded_no_reward" and (
            record["outcome_verified"]
            or not math.isclose(reward_value, 0.0, rel_tol=0.0, abs_tol=0.0)
        ):
            raise ValueError(
                f"committed assignment {assignment_id!r} ungrounded record must carry "
                "reward 0.0 and outcome_verified False"
            )
        if "package_digest" in record and not isinstance(record["package_digest"], str):
            raise ValueError(
                f"committed assignment {assignment_id!r} package_digest must be a string"
            )
    _validated_state_int(payload.get("plan_sequence", 0), "plan_sequence")
    _validated_state_int(payload.get("state_write_count", 0), "state_write_count")
    # PKG162: optional restart-safe ranker state (missing on old pkg161_v1
    # states -> honest defaults; present values are strictly validated).
    seen_keys_payload = payload.get("seen_keys", [])
    if not isinstance(seen_keys_payload, list):
        raise ValueError("bandit state seen_keys must be a list")
    for entry in seen_keys_payload:
        if (
            not isinstance(entry, list)
            or len(entry) != 4
            or not all(isinstance(part, str) for part in entry[:3])
            or isinstance(entry[3], bool)
            or not isinstance(entry[3], int)
        ):
            raise ValueError(
                f"bandit state seen_keys entry must be [str, str, str, int], got {entry!r}"
            )
    snapshot_payload = payload.get("ucb1_scheduler_snapshot")
    if snapshot_payload is None:
        snapshot_payload = {}
    if not isinstance(snapshot_payload, dict):
        raise ValueError("bandit state ucb1_scheduler_snapshot must be an object")
    unknown_snapshot = set(snapshot_payload) - {"total_steps", "applied_run_ids", "arms"}
    if unknown_snapshot:
        raise ValueError(
            f"unknown ucb1_scheduler_snapshot keys: {sorted(unknown_snapshot)}"
        )
    _validated_state_int(snapshot_payload.get("total_steps", 0), "ucb1_scheduler_snapshot.total_steps")
    applied_ids = snapshot_payload.get("applied_run_ids", [])
    if not isinstance(applied_ids, list) or not all(
        isinstance(rid, str) and rid for rid in applied_ids
    ):
        raise ValueError("ucb1_scheduler_snapshot.applied_run_ids must be a list of non-empty strings")
    snapshot_arms = snapshot_payload.get("arms", {})
    if not isinstance(snapshot_arms, dict):
        raise ValueError("ucb1_scheduler_snapshot.arms must be an object")
    for arm_id, arm_stats in snapshot_arms.items():
        if not isinstance(arm_id, str) or not isinstance(arm_stats, dict):
            raise ValueError(f"ucb1_scheduler_snapshot.arms.{arm_id!r} is malformed")
        for field in ("pulls", "total_reward", "discounted_pulls", "discounted_reward", "empirical_mean"):
            value = arm_stats.get(field, 0.0)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) < 0.0:
                raise ValueError(
                    f"ucb1_scheduler_snapshot.arms.{arm_id!r}.{field} must be a finite non-negative number"
                )
    return payload


def persistent_bandit_state_summary(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Honest summary for the Thompson worker gate: valid only with real pulls."""
    arms = payload.get("arms") or {}
    verified_total = sum(int(a.get("verified_pulls", 0) or 0) for a in arms.values())
    posterior_mass = sum(
        float(a.get("thompson_alpha", 0.0) or 0.0) + float(a.get("thompson_beta", 0.0) or 0.0)
        for a in arms.values()
    )
    pulls_total = sum(float(a.get("pulls", 0.0) or 0.0) for a in arms.values())
    rewards_total = sum(float(a.get("total_reward", 0.0) or 0.0) for a in arms.values())
    valid = bool(arms) and verified_total > 0 and posterior_mass > 0.0 and pulls_total > 0.0
    return {
        "valid": valid,
        "reason": (
            "valid_verified_thompson_state"
            if valid
            else "no_verified_thompson_posterior_in_state"
        ),
        "arms": len(arms),
        "verified_pulls_total": verified_total,
        "thompson_posterior_mass": posterior_mass,
        "pulls_total": pulls_total,
        "rewards_total": rewards_total,
    }


# --- Persistent state helpers reused by the EventResetUcbBandit methods ---

def _bandit_state_payload(self: "EventResetUcbBandit") -> Dict[str, Any]:
    return {
        "schema_version": PERSISTENT_BANDIT_STATE_SCHEMA_VERSION,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "exploration_c": self.exploration_c,
        "default_retention": self.default_retention,
        "plan_sequence": int(self.plan_sequence),
        "state_write_count": int(self.state_write_count),
        "arms": {
            arm_id: {
                "package_digest": st.package_digest,
                "raw_pulls": int(st.raw_pulls),
                "pulls": float(st.pulls),
                "total_reward": float(st.total_reward),
                "e1_leontief_prior": float(st.e1_leontief_prior),
                "reset_count": int(st.reset_count),
                "thompson_alpha": float(st.thompson_alpha),
                "thompson_beta": float(st.thompson_beta),
                "verified_pulls": int(st.verified_pulls),
            }
            for arm_id, st in self.arms.items()
        },
        "committed_assignments": {
            assignment_id: dict(record)
            for assignment_id, record in self.committed_assignments.items()
        },
        # PKG162: restart-safe ranker state travels with every snapshot.
        "seen_keys": sorted(
            [list(key) for key in self.seen_keys],
        ),
        "ucb1_scheduler_snapshot": dict(self.ucb1_scheduler_snapshot),
    }


def _bandit_save_state(
    self: "EventResetUcbBandit", path: Optional[os.PathLike] = None
) -> Dict[str, Any]:
    """Atomically persist the versioned bandit state (tmp file + os.replace)."""
    target = Path(path) if path is not None else self.state_path
    if target is None:
        raise ValueError("save_state requires an explicit path or a bandit constructed with state_path")
    payload = _bandit_state_payload(self)
    # PKG161-CODERABBIT-TRIAGE: persist the NEXT write counter so the saved
    # payload matches the post-increment instance state, and use a per-writer
    # unique tmp name so overlapping writers cannot corrupt each other.
    next_write_count = int(self.state_write_count) + 1
    payload["state_write_count"] = next_write_count
    tmp_path = target.with_name(f"{target.name}.tmp.{os.getpid()}")
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp_path, target)
    self.state_write_count = next_write_count
    self.state_path = target
    return {
        "status": "saved",
        "path": str(target),
        "schema_version": PERSISTENT_BANDIT_STATE_SCHEMA_VERSION,
        "state_write_count": self.state_write_count,
        "arms": len(self.arms),
        "committed_assignments": len(self.committed_assignments),
    }


def _bandit_load_state_file(self: "EventResetUcbBandit", path: os.PathLike) -> Dict[str, Any]:
    """Restore pulls/rewards/alpha/beta from a validated persistent state."""
    payload = load_persistent_bandit_state(path)
    for arm_id, arm_payload in payload["arms"].items():
        self.arms[arm_id] = EventResetArmStats(
            arm_id=arm_id,
            package_digest=str(arm_payload["package_digest"]),
            raw_pulls=int(arm_payload["raw_pulls"]),
            pulls=float(arm_payload["pulls"]),
            total_reward=float(arm_payload["total_reward"]),
            e1_leontief_prior=float(arm_payload["e1_leontief_prior"]),
            reset_count=int(arm_payload["reset_count"]),
            thompson_alpha=float(arm_payload["thompson_alpha"]),
            thompson_beta=float(arm_payload["thompson_beta"]),
            verified_pulls=int(arm_payload["verified_pulls"]),
        )
    self.seen_keys = {
        (str(entry[0]), str(entry[1]), str(entry[2]), int(entry[3]))
        for entry in payload.get("seen_keys", [])
    }
    self.ucb1_scheduler_snapshot = dict(payload.get("ucb1_scheduler_snapshot") or {})
    self.committed_assignments = {
        str(assignment_id): dict(record)
        for assignment_id, record in payload["committed_assignments"].items()
    }
    self.plan_sequence = int(payload.get("plan_sequence", 0) or 0)
    self.state_write_count = int(payload.get("state_write_count", 0) or 0)
    return payload


def _bandit_commit_execution_reward(
    self: "EventResetUcbBandit",
    arm_id: str,
    reward: float,
    assignment_id: str,
    *,
    outcome_verified: bool,
    package_digest: str = "",
) -> Dict[str, Any]:
    """Idempotent, honest RewardCommitted linkage keyed by assignment_id.

    Contract (PKG-161 Stage C, hardened per PKG161-REVIEW-UCB-VALIDATION):
    - Replay of an already-seen assignment_id NEVER double counts, but ONLY
      for a byte-identical payload (same arm, same reward, same outcome); a
      diverging duplicate fails closed with ValueError instead of being
      silently accepted.
    - outcome_verified must be the strict bool True. Truthy text such as
      "false", "yes" or 1/1.0 is NEVER verified and produces no pull, no
      reward and no Thompson update.
    - Rewards must lie in [0, 1]; out-of-range values are rejected hard
      (ValueError) instead of being clamped.
    - A positive reward requires the strict verified outcome; otherwise the
      commit fails closed with ValueError (no synthetic/ungrounded rewards).
    - Ungrounded executions (timeout/error/unavailable/NotApplicable/mock)
      are recorded as seen with status "ungrounded_no_reward": no pull, no
      reward, no alpha/beta update.
    - The package generation moves ONLY via register_arm (which performs
      the retention-scaled UCB soft reset plus the generation-safe Thompson
      reset); a result commit with a superseded package_digest is rejected
      fail-closed and never rolls the arm back to an old generation.
    - Only verified outcomes update thompson_alpha/thompson_beta.
    """
    arm_key = str(arm_id)
    assignment_key = str(assignment_id)
    if not arm_key or not assignment_key:
        raise ValueError("arm_id and assignment_id must be non-empty strings")
    try:
        reward_value = float(reward)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("reward must be a finite float") from exc
    if not math.isfinite(reward_value) or not 0.0 <= reward_value <= 1.0:
        raise ValueError(
            f"reward must be a finite float in [0, 1], got {reward_value!r}"
        )

    # Strict bool discipline: only the real boolean True counts as verified.
    verified_flag = outcome_verified if type(outcome_verified) is bool else False
    digest = str(package_digest)

    if assignment_key in self.committed_assignments:
        prior = self.committed_assignments[assignment_key]
        diverges = (
            prior.get("arm_id") != arm_key
            or not math.isclose(
                float(prior.get("reward", 0.0)), reward_value, rel_tol=0.0, abs_tol=0.0
            )
            or prior.get("outcome_verified") is not verified_flag
            or prior.get("package_digest", "") != digest
        )
        if diverges:
            raise ValueError(
                "duplicate assignment_id with diverging payload fails closed: "
                f"{assignment_key!r} was already committed as {prior!r}"
            )
        return {
            "status": "duplicate_no_double_count",
            "assignment_id": assignment_key,
            "arm_id": prior.get("arm_id", arm_key),
            "prior_status": prior.get("status"),
            "outcome_verified": verified_flag,
            "reward_applied": 0.0,
            "pulls_after": (
                self.arms[prior["arm_id"]].pulls
                if prior.get("arm_id") in self.arms
                else None
            ),
        }

    if not verified_flag:
        if reward_value > 0.0:
            raise ValueError(
                "positive reward requires a verified grounded outcome "
                f"(assignment_id={assignment_key!r}; outcome_verified must be "
                "the strict bool True, truthy text is never verified)"
            )
        self.committed_assignments[assignment_key] = {
            "arm_id": arm_key,
            "status": "ungrounded_no_reward",
            "reward": 0.0,
            "outcome_verified": False,
            "package_digest": digest,
        }
        return {
            "status": "ungrounded_no_reward",
            "assignment_id": assignment_key,
            "arm_id": arm_key,
            "reward_applied": 0.0,
            "pulls_after": self.arms[arm_key].pulls if arm_key in self.arms else 0.0,
        }

    if arm_key not in self.arms:
        self.arms[arm_key] = EventResetArmStats(arm_id=arm_key)
    st = self.arms[arm_key]
    # PKG161-CODERABBIT-TRIAGE (stale digest rollback): a result commit may
    # NEVER move the arm's package generation on its own. After an upgrade
    # (register_arm with the new digest, which performs the retention-scaled
    # UCB soft reset plus the generation-safe Thompson reset), a late result
    # from the superseded digest is rejected fail-closed instead of rolling
    # the arm back to the old generation and laundering the old posterior.
    if digest and st.package_digest and st.package_digest != digest:
        raise ValueError(
            "stale package digest rejected for "
            f"assignment_id={assignment_key!r}: arm {arm_key!r} is bound to the "
            f"current generation {st.package_digest!r}, the result carries the "
            f"superseded digest {digest!r}; re-register the arm via register_arm "
            "to move the generation, late results from a superseded generation "
            "are never counted into the current Thompson posterior"
        )
    if digest and not st.package_digest:
        st.package_digest = digest

    st.raw_pulls += 1
    st.pulls += 1.0
    st.total_reward += reward_value
    st.verified_pulls += 1
    # Verified outcome only: fractional Beta-Bernoulli counts.
    st.thompson_alpha += reward_value
    st.thompson_beta += 1.0 - reward_value
    st.e1_leontief_prior = compute_defensive_leontief_prior(st.e1_leontief_prior, st.raw_pulls)

    self.committed_assignments[assignment_key] = {
        "arm_id": arm_key,
        "status": "committed",
        "reward": reward_value,
        "outcome_verified": True,
        "package_digest": st.package_digest,
    }
    return {
        "status": "committed",
        "assignment_id": assignment_key,
        "arm_id": arm_key,
        "reward_applied": reward_value,
        "pulls_after": st.pulls,
        "total_reward_after": st.total_reward,
        "thompson_alpha_after": st.thompson_alpha,
        "thompson_beta_after": st.thompson_beta,
    }


def _bandit_export_thompson_candidates(self: "EventResetUcbBandit") -> List[Dict[str, Any]]:
    """Export arm stats with alpha/beta taken ONLY from verified outcomes."""
    return [
        {
            "arm_id": st.arm_id,
            "pulls": st.raw_pulls,
            "mean": (st.total_reward / st.pulls) if st.pulls > 1e-12 else 0.0,
            "alpha": st.thompson_alpha,
            "beta": st.thompson_beta,
            "verified_pulls": st.verified_pulls,
        }
        for st in self.arms.values()
    ]


def _bandit_plan_assignments(
    self: "EventResetUcbBandit",
    batch_size: int,
    *,
    exploration_reserve_ratio: float = DEFAULT_EXPLORATION_RESERVE_RATIO,
) -> List[Dict[str, Any]]:
    """Deterministic planning pass with a mandatory 15% exploration reserve.

    85% (rounded) of the batch exploits the current Event-Reset UCB ranking;
    the reserved slots go to the least-pulled arms (ties: higher bounded
    Leontief prior first, then lexicographic arm_id). Assignment ids are
    deterministic and stable across replays of the same plan sequence, which
    is what the idempotent RewardCommitted linkage keys on.
    """
    if not self.arms:
        raise ValueError("No arms registered in EventResetUcbBandit")
    batch = int(batch_size)
    if batch <= 0:
        raise ValueError("batch_size must be a positive int")
    ratio = float(exploration_reserve_ratio)
    if not math.isfinite(ratio) or not 0.0 <= ratio <= 1.0:
        raise ValueError("exploration_reserve_ratio must be in [0, 1]")
    reserve_slots = int(math.floor(batch * ratio + 1e-9))
    if ratio > 0.0 and batch >= 2 and reserve_slots == 0:
        reserve_slots = 1
    reserve_slots = min(reserve_slots, max(0, len(self.arms) - 1))

    explore_ranked = sorted(
        self.arms,
        key=lambda aid: (
            self.arms[aid].raw_pulls,
            -self.arms[aid].e1_leontief_prior,
            aid,
        ),
    )
    explore_arms = explore_ranked[:reserve_slots]
    exploit_pool = [aid for aid in self.arms if aid not in set(explore_arms)]
    exploit_ranked = sorted(
        exploit_pool,
        key=lambda aid: (-self.score_arm(aid), aid),
    )
    exploit_arms = exploit_ranked[: batch - reserve_slots]

    self.plan_sequence += 1
    assignments: List[Dict[str, Any]] = []
    for slot, arm_key in enumerate(exploit_arms):
        assignments.append(
            {
                "assignment_id": f"pkg161-plan-{self.plan_sequence}-{slot}",
                "step": slot,
                "arm_id": arm_key,
                "mode": "exploit",
                "exploration_reserve_ratio": ratio,
                "ucb_score": round(self.score_arm(arm_key), 6),
            }
        )
    for slot, arm_key in enumerate(explore_arms, start=len(exploit_arms)):
        assignments.append(
            {
                "assignment_id": f"pkg161-plan-{self.plan_sequence}-{slot}",
                "step": slot,
                "arm_id": arm_key,
                "mode": "explore",
                "exploration_reserve_ratio": ratio,
                "ucb_score": round(self.score_arm(arm_key), 6),
            }
        )
    return assignments


# Bind the persistent-state contract onto the bandit class once at import
# time (single definition site; no per-instance patching).
EventResetUcbBandit.state_payload = _bandit_state_payload
EventResetUcbBandit.save_state = _bandit_save_state
EventResetUcbBandit._load_state_file = _bandit_load_state_file
EventResetUcbBandit.commit_execution_reward = _bandit_commit_execution_reward
EventResetUcbBandit.export_thompson_candidates = _bandit_export_thompson_candidates
EventResetUcbBandit.plan_assignments = _bandit_plan_assignments

