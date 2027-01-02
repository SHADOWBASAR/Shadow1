"""UCB1 Contextual Multi-Armed Bandit & Anti-Loop Circuit Breaker in Python.

Implements:
- Model 4: UCB1 Multi-Armed Bandit for dynamic tool arm allocation.
- Anti-Loop Circuit Breaker monitoring invariant drift (I_drift) and error signatures.
- Unified Knowledge Store routing across the 5 stores:
  Dokuwissen, Codewissen, Laufzeitwissen, Verifikationswissen, Graphwissen.
"""

from __future__ import annotations

import enum
import hashlib
import json
import math
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import time
import uuid
from typing import Any, Dict, List, Literal, Mapping, NamedTuple, Optional, Tuple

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


def _canonical_control_package_id(value: Any) -> Optional[str]:
    """Return the canonical 32-byte package identity, never a guessed default."""
    text = str(value or "").strip().lower()
    if text.startswith("0x"):
        text = text[2:]
    if not text or len(text) > 64 or any(ch not in "0123456789abcdef" for ch in text):
        return None
    return text.zfill(64)


def evaluate_patched_control_attestation(
    attestation: Optional[Mapping[str, Any]],
    job_package_digest: str,
    expected_checkpoint: int,
) -> Tuple[bool, str]:
    """Python mirror of the PKG175 Rust patched-control gate.

    A :9006 result is a meaningful negative control only when its live
    attestation is E2-gate eligible, checkpoint matched, bound to a compiled
    patch and bound to the exact job package/checkpoint.  In particular the
    observed real calibration attestation (``e2_gate_eligible=false``,
    ``checkpoint_match=false``, ``compiled_patch=null``) is rejected.
    """
    if not isinstance(attestation, Mapping):
        return False, "patched_control_attestation_missing"
    if attestation.get("e2_gate_eligible") is not True:
        return False, "e2_gate_eligible_false"
    version_guard = attestation.get("version_guard")
    if not isinstance(version_guard, Mapping) or version_guard.get("checkpoint_match") is not True:
        return False, "checkpoint_match_false"
    compiled_patch = attestation.get("compiled_patch")
    patch_digest = (
        str(compiled_patch.get("expected_patch_digest") or "").strip().lower()
        if isinstance(compiled_patch, Mapping)
        else ""
    )
    if not patch_digest:
        return False, "compiled_patch_digest_empty"
    target = _canonical_control_package_id(attestation.get("target_pkg_id"))
    job = _canonical_control_package_id(job_package_digest)
    if target is None or job is None or target != job:
        return False, "patched_control_target_not_bound_to_job_digest"
    checkpoint_9006 = attestation.get("checkpoint_9006")
    if (
        isinstance(checkpoint_9006, bool)
        or not isinstance(checkpoint_9006, int)
        or checkpoint_9006 <= 0
        or isinstance(expected_checkpoint, bool)
        or not isinstance(expected_checkpoint, int)
        or expected_checkpoint <= 0
    ):
        return False, "patched_control_checkpoint_missing"
    if checkpoint_9006 != expected_checkpoint:
        return False, "patched_control_checkpoint_mismatch"
    return True, "ok"


def evaluate_control_validation_decision(
    *,
    binding: Mapping[str, Any],
    queue_row: Mapping[str, Any],
    verifier_report: Mapping[str, Any],
    verifier_receipt: Mapping[str, Any],
) -> Dict[str, Any]:
    """Return a fail-closed reader decision for one canonical verifier receipt.

    This function is deliberately pure: it never writes a queue tier, reward
    or graph edge.  Queue activity and even a completed verifier process only
    confirm processing.  E2/E3 promotion remains unavailable until every
    independent-witness, non-vacuity, probability and patched-control binding
    below is present in the actual rows/receipts.
    """
    reasons: List[str] = []
    if not all(isinstance(value, Mapping) for value in (binding, queue_row, verifier_report, verifier_receipt)):
        raise ValueError("control validation inputs must be mappings")

    job_id = str(binding.get("job_id") or "").strip()
    run_id = str(binding.get("run_id") or "").strip()
    if not job_id:
        reasons.append("job_id_missing")
    if not run_id:
        reasons.append("run_id_missing")
    checkpoint = binding.get("checkpoint_seq")
    if isinstance(checkpoint, bool) or not isinstance(checkpoint, int) or checkpoint <= 0:
        reasons.append("checkpoint_missing")
        checkpoint = 0
    package_digest = str(binding.get("package_digest") or "").strip()
    if _canonical_control_package_id(package_digest) is None:
        reasons.append("package_digest_invalid")
    for field_name in ("formula_sha256", "source_sha256", "mv_sha256"):
        value = binding.get(field_name)
        if (
            not isinstance(value, str)
            or len(value) != 64
            or any(ch not in "0123456789abcdef" for ch in value)
        ):
            reasons.append(f"{field_name}_invalid")

    if str(queue_row.get("job_id") or "") != job_id:
        reasons.append("queue_job_id_mismatch")
    queue_run_id = queue_row.get("run_id")
    if queue_run_id is not None and str(queue_run_id) != run_id:
        reasons.append("queue_run_id_mismatch")
    for field_name in ("target_protocol", "target_module", "target_function"):
        if str(queue_row.get(field_name) or "") != str(binding.get(field_name) or ""):
            reasons.append(f"queue_{field_name}_mismatch")
    if str(queue_row.get("package_digest") or "") != package_digest:
        reasons.append("queue_package_digest_mismatch")
    if queue_row.get("checkpoint") != checkpoint:
        reasons.append("queue_checkpoint_mismatch")
    for field_name in ("formula_sha256", "source_sha256", "mv_sha256", "run_id"):
        if field_name in queue_row and queue_row.get(field_name) != binding.get(field_name):
            reasons.append(f"queue_{field_name}_mismatch")

    expected_target = "::".join(
        str(binding.get(field_name) or "")
        for field_name in ("target_protocol", "target_module", "target_function")
    )
    if str(verifier_receipt.get("job_id") or "") != job_id:
        reasons.append("verifier_job_id_mismatch")
    if str(verifier_receipt.get("target") or "") != expected_target:
        reasons.append("verifier_target_mismatch")
    if str(verifier_receipt.get("package_digest") or "") != package_digest:
        reasons.append("verifier_package_digest_mismatch")
    if verifier_receipt.get("checkpoint") != checkpoint:
        reasons.append("verifier_checkpoint_mismatch")
    processed_ids = verifier_report.get("processed_job_ids")
    processing_confirmed = (
        isinstance(processed_ids, list) and job_id in {str(value) for value in processed_ids}
    )
    if not processing_confirmed:
        reasons.append("verifier_processing_not_confirmed")

    primary_family = str(queue_row.get("primary_family") or "").strip().lower()
    secondary_family = str(queue_row.get("secondary_family") or "").strip().lower()
    if not primary_family or not secondary_family or primary_family == secondary_family:
        reasons.append("independent_witness_families_missing")
    witness_records = binding.get("independent_witnesses")
    bound_families = set()
    if not isinstance(witness_records, list) or not witness_records:
        reasons.append("independent_witness_records_missing")
        witness_records = []
    for witness in witness_records:
        if not isinstance(witness, Mapping):
            reasons.append("independent_witness_record_invalid")
            continue
        family = str(witness.get("family") or "").strip().lower()
        if family:
            bound_families.add(family)
        if str(witness.get("job_id") or "") != job_id or str(witness.get("run_id") or "") != run_id:
            reasons.append("independent_witness_job_run_mismatch")
        for field_name in ("formula_sha256", "source_sha256", "mv_sha256", "package_digest"):
            if witness.get(field_name) != binding.get(field_name):
                reasons.append(f"independent_witness_{field_name}_mismatch")
        if witness.get("non_vacuous_state") != "CONFIRMED_NON_VACUOUS":
            reasons.append("independent_witness_non_vacuity_not_confirmed")
    if len(bound_families) < 2 or bound_families != {primary_family, secondary_family}:
        reasons.append("independent_witness_records_not_disjoint")
    mask = queue_row.get("witness_families_mask")
    if isinstance(mask, bool) or not isinstance(mask, int) or mask < 0 or mask.bit_count() < 2:
        reasons.append("independent_witness_mask_missing")
    if queue_row.get("non_vacuous_verified") != 1:
        reasons.append("non_vacuity_not_verified")
    p_bounty = queue_row.get("bayes_confidence")
    if isinstance(p_bounty, bool) or not isinstance(p_bounty, (int, float)) or not math.isfinite(float(p_bounty)):
        reasons.append("p_bounty_missing")
        p_bounty = 0.0
    if float(p_bounty) < CANONICAL_GATE_B_THRESHOLD:
        reasons.append("p_bounty_below_threshold")

    patched = verifier_receipt.get("patched_control")
    if queue_row.get("patched_control_executed") != 1 or queue_row.get("patched_control") != "ZERO_LOSS_PASS":
        reasons.append("queue_patched_control_not_clean")
    if not isinstance(patched, Mapping):
        reasons.append("verifier_patched_control_missing")
        patched = {}
    if (
        patched.get("control_verified") is not True
        or patched.get("patched_zero_loss") is not True
        or patched.get("distinct_patched_state") is not True
    ):
        reasons.append("verifier_patched_control_not_clean")
    control_ok, control_reason = evaluate_patched_control_attestation(
        patched.get("attestation"), package_digest, checkpoint
    )
    if not control_ok:
        reasons.append(control_reason)

    fork_guard = verifier_report.get("candidate_fork_guard")
    if not isinstance(fork_guard, Mapping) or (
        fork_guard.get("compatible") is not True
        or fork_guard.get("checkpoint_match") is not True
        or fork_guard.get("checkpoint_9002") != checkpoint
        or fork_guard.get("checkpoint_9006") != checkpoint
    ):
        reasons.append("verifier_checkpoint_pair_mismatch")
    if verifier_receipt.get("e2_eligible") is not True:
        reasons.append("verifier_e2_eligible_false")

    e2_ok = not reasons
    e3_reasons: List[str] = []
    if verifier_receipt.get("e3_eligible") is not True:
        e3_reasons.append("verifier_e3_eligible_false")
    if queue_row.get("verifier_signoff") != 1:
        e3_reasons.append("verifier_signoff_missing")
    net_delta = verifier_receipt.get("net_delta_usd")
    if (
        isinstance(net_delta, bool)
        or not isinstance(net_delta, (int, float))
        or not math.isfinite(float(net_delta))
        or float(net_delta) <= 100.0
    ):
        e3_reasons.append("economic_bounty_threshold_not_met")
    e3_ok = e2_ok and not e3_reasons
    if e3_ok:
        next_decision = "PROMOTE_E3_CANONICAL_WRITEBACK"
    elif e2_ok:
        next_decision = "PROMOTE_E2_CANONICAL_WRITEBACK"
    elif processing_confirmed:
        next_decision = "ACK_PROCESSING_ONLY_NO_PROMOTION"
    else:
        next_decision = "RETRY_OR_RECONCILE_NO_PROMOTION"
    return {
        "job_id": job_id,
        "run_id": run_id,
        "processing_confirmed": processing_confirmed,
        "p_bounty": float(p_bounty),
        "E2": 1 if e2_ok else 0,
        "E3": 1 if e3_ok else 0,
        "next_decision": next_decision,
        "reasons": reasons,
        "e3_remaining_reasons": e3_reasons,
        "full_loop_accepted": False,
    }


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

# ---------------------------------------------------------------------------
# PKG-162 ALGEBRA-D: 16-D Contextual LinUCB (Ridge-Linear-Thompson) bandit,
# kept STRICTLY separate from the Fractional-Beta Thompson posterior above
# (no shared posterior state, no synthetic priors: V_a = lambda*I + sum z z^T,
# b_a = sum r*z, posterior theta_a = V_a^-1 b_a built only from verified
# committed observations).
# ---------------------------------------------------------------------------

LINUCB_CONTEXT_DIM: int = 16
LINUCB_STATE_SCHEMA_VERSION: str = "pkg162_linucb_v1"
LINUCB_DEFAULT_RIDGE_LAMBDA: float = 1.0
LINUCB_DEFAULT_ALPHA: float = 1.0
LINUCB_SPD_FLOOR: float = 1e-12
LINUCB_SYM_TOLERANCE: float = 1e-9
# PKG162-NOGO-HARDENING (2): absolute per-component context bound. Contexts are
# normalized feature vectors; |z_i| beyond this bound is rejected BEFORE any
# mutation so z_i * z_j can never overflow V_a into infinity.
LINUCB_CONTEXT_ABS_BOUND: float = 1e6
# PKG165-T5 (#40): math.isclose zero tolerance for the loader's ungrounded
# reward check. A reward within this tolerance of 0.0 IS zero for the
# ungrounded_no_reward contract; only a genuinely non-zero reward fails.
LINUCB_ZERO_ABS_TOLERANCE: float = 1e-12

# ---------------------------------------------------------------------------
# PKG165-T5 (#29): ONE shared Pydantic data contract for the persistent
# LinUCB state. 'ContextualLinUcbBandit.state_payload' (writer) and
# 'load_linucb_state' (loader) both derive their field sets from these
# models, so the two sides can never keep separate field lists again.
# The strict manual semantic validation (dimensions, finiteness, Cholesky
# positive definiteness, fencing dedup) stays fully authoritative; the
# contract adds the single structural authority (exact field sets, container
# types, unknown-key rejection via extra='forbid'). Without pydantic the
# identical canonical field tuples below remain the shared source.
# ---------------------------------------------------------------------------

try:  # pragma: no cover - import availability is environment-dependent
    from pydantic import BaseModel, ConfigDict
    from pydantic import ValidationError as _PydValidationError

    _PYDANTIC_CONTRACT_AVAILABLE = True
except Exception:  # pragma: no cover - honest degradation, never a fake pass
    BaseModel = object  # type: ignore[assignment,misc]
    _PydanticValidationError = Exception  # type: ignore[assignment,misc]
    _PYDANTIC_CONTRACT_AVAILABLE = False

LINUCB_STATE_FIELDS: Tuple[str, ...] = (
    "schema_version", "saved_at", "context_dim", "ridge_lambda", "alpha",
    "state_write_count", "commit_sequence", "arms", "ledger",
)
LINUCB_ARM_FIELDS: Tuple[str, ...] = (
    "V", "b", "z_updates", "reward_total", "package_digest", "generation",
)
LINUCB_LEDGER_FIELDS: Tuple[str, ...] = (
    "arm_id", "status", "context", "reward", "outcome_verified",
    "package_digest", "fencing_token",
)

if _PYDANTIC_CONTRACT_AVAILABLE:

    class LinucbLedgerEntryContract(BaseModel):
        """Shared ledger-entry contract (exactly LINUCB_LEDGER_FIELDS)."""

        model_config = ConfigDict(extra="forbid")

        arm_id: str
        status: Literal["committed", "ungrounded_no_reward"]
        context: List[float]
        reward: float
        outcome_verified: bool
        package_digest: str
        fencing_token: Optional[int] = None

    class LinucbArmContract(BaseModel):
        """Shared per-arm posterior contract (exactly LINUCB_ARM_FIELDS)."""

        model_config = ConfigDict(extra="forbid")

        V: List[List[float]]
        b: List[float]
        z_updates: int
        reward_total: float
        package_digest: str
        generation: int

    class LinucbStateContract(BaseModel):
        """Shared top-level state contract (exactly LINUCB_STATE_FIELDS)."""

        model_config = ConfigDict(extra="forbid")

        schema_version: str
        saved_at: str
        context_dim: int
        ridge_lambda: float
        alpha: float
        state_write_count: int
        commit_sequence: int
        arms: Dict[str, LinucbArmContract]
        ledger: Dict[str, LinucbLedgerEntryContract]

    def _linucb_contract_field_guard() -> None:
        """Fail closed at import if the models drift from the canonical fields."""
        contracts = (
            (LinucbStateContract, LINUCB_STATE_FIELDS, "LinUCB state contract drifted from LINUCB_STATE_FIELDS"),
            (LinucbArmContract, LINUCB_ARM_FIELDS, "LinUCB arm contract drifted from LINUCB_ARM_FIELDS"),
            (
                LinucbLedgerEntryContract,
                LINUCB_LEDGER_FIELDS,
                "LinUCB ledger contract drifted from LINUCB_LEDGER_FIELDS",
            ),
        )
        errors = []
        for contract, canonical_fields, error in contracts:
            actual_fields = frozenset(getattr(contract, "model_fields", {}))
            if actual_fields != frozenset(canonical_fields):
                errors.append(error)
        if errors:
            raise RuntimeError("; ".join(errors))

    _linucb_contract_field_guard()
    LINUCB_STATE_CONTRACT_FIELDS = frozenset(LinucbStateContract.model_fields)
    LINUCB_ARM_CONTRACT_FIELDS = frozenset(LinucbArmContract.model_fields)
    LINUCB_LEDGER_CONTRACT_FIELDS = frozenset(LinucbLedgerEntryContract.model_fields)
else:
    LINUCB_STATE_CONTRACT_FIELDS = frozenset(LINUCB_STATE_FIELDS)
    LINUCB_ARM_CONTRACT_FIELDS = frozenset(LINUCB_ARM_FIELDS)
    LINUCB_LEDGER_CONTRACT_FIELDS = frozenset(LINUCB_LEDGER_FIELDS)


class _FileLockHandle(NamedTuple):
    """Ownership handle for a token-fenced file lock."""

    handle: int
    token: str


def _pid_is_alive(pid: int) -> bool:
    """Best-effort owner liveness.

    Unknown/unsupported cases are treated as ALIVE so a lock is never broken
    without proof that its owner is gone (PKG163-R2 #35).
    """
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # os.kill(pid, 0) would terminate the process on Windows; fail closed.
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True
    return True


def _lock_file_is_stale(lock_path: Path) -> bool:
    """A lock may only be broken when its owner is provably gone.

    PKG163-R2 (#35): the age of the lock file is NEVER sufficient. Only a lock
    whose recorded owner pid is no longer alive is stale; an empty/garbled lock
    is treated as owned (fail-closed) so a live writer's lock is never stolen.
    """
    try:
        raw = lock_path.read_text(encoding="utf-8").strip()
    except OSError:
        return False
    if not raw:
        return False
    try:
        meta = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return False
    if not isinstance(meta, dict):
        return False
    pid = meta.get("pid")
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    return not _pid_is_alive(pid)


def _acquire_file_lock(lock_path: Path, *, timeout_s: float = 10.0) -> _FileLockHandle:
    """Exclusive OS lock file with an OWNERSHIP TOKEN and dead-owner recovery.

    The lock file carries {"pid", "token"}; a contended lock is only broken
    when its recorded owner pid is provably dead, never by age alone
    (PKG163-R2 #35). The returned token fences the release.
    """
    lock_path = Path(lock_path)
    token = f"{os.getpid()}:{uuid.uuid4().hex}"
    deadline = time.monotonic() + float(timeout_s)
    while True:
        try:
            handle = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _lock_file_is_stale(lock_path):
                try:
                    lock_path.unlink()
                except OSError:
                    pass
                continue
            if time.monotonic() > deadline:
                raise ValueError(
                    f"could not acquire the lock {lock_path} within {timeout_s}s"
                )
            time.sleep(0.05)
            continue
        try:
            os.write(
                handle,
                json.dumps({"pid": os.getpid(), "token": token}).encode("utf-8"),
            )
        except OSError:
            os.close(handle)
            try:
                lock_path.unlink()
            except OSError:
                pass
            raise
        return _FileLockHandle(handle=handle, token=token)


def _release_file_lock(lock_handle, lock_path: Path) -> None:
    """Release ONLY when we still own the lock (owner-token match)."""
    if isinstance(lock_handle, _FileLockHandle):
        fd = lock_handle.handle
        token: Optional[str] = lock_handle.token
    else:
        fd = lock_handle
        token = None
    try:
        try:
            os.close(fd)
        except OSError:
            pass
        lock_path = Path(lock_path)
        if token is not None:
            try:
                raw = lock_path.read_text(encoding="utf-8").strip()
                meta = json.loads(raw) if raw else {}
            except (OSError, json.JSONDecodeError):
                meta = {}
            if not isinstance(meta, dict) or meta.get("token") != token:
                # A dead-owner break (or another writer) replaced the lock;
                # never delete a lock file we no longer own.
                return
        lock_path.unlink(missing_ok=True)
    except OSError:
        pass


def _linucb_identity(dim: int, value: float) -> List[List[float]]:
    return [[value if i == j else 0.0 for j in range(dim)] for i in range(dim)]


def _linucb_cholesky(matrix: List[List[float]]) -> List[List[float]]:
    """Pure-Python Cholesky factorization for an SPD matrix (dim <= 16)."""
    n = len(matrix)
    lower: List[List[float]] = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = sum(lower[i][k] * lower[j][k] for k in range(j))
            d = matrix[i][j] - s
            if i == j:
                # PKG163-R2 (#42): one shared ridge floor for constructor,
                # loader and solver -- exactly LINUCB_SPD_FLOOR is accepted.
                if d < LINUCB_SPD_FLOOR:
                    raise ValueError("LinUCB matrix is not positive definite")
                lower[i][j] = math.sqrt(d)
            else:
                lower[i][j] = d / lower[j][j]
    return lower


def _linucb_solve_spd(matrix: List[List[float]], rhs: List[float]) -> List[float]:
    """Solves M x = rhs for SPD M via Cholesky (forward/back substitution)."""
    n = len(matrix)
    if len(rhs) != n:
        raise ValueError("LinUCB solve dimension mismatch")
    lower = _linucb_cholesky(matrix)
    y = [0.0] * n
    for i in range(n):
        y[i] = (rhs[i] - sum(lower[i][k] * y[k] for k in range(i))) / lower[i][i]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (y[i] - sum(lower[k][i] * x[k] for k in range(i + 1, n))) / lower[i][i]
    return x


def _validate_linucb_context(context: Any, *, where: str) -> List[float]:
    if isinstance(context, (str, bytes)) or not isinstance(context, (list, tuple)):
        raise ValueError(f"{where}: context must be a list of {LINUCB_CONTEXT_DIM} finite floats")
    if len(context) != LINUCB_CONTEXT_DIM:
        raise ValueError(
            f"{where}: context dimension must be exactly {LINUCB_CONTEXT_DIM}, got {len(context)}"
        )
    out: List[float] = []
    for idx, value in enumerate(context):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{where}: context[{idx}] must be a finite float")
        fv = float(value)
        if not math.isfinite(fv):
            raise ValueError(f"{where}: context[{idx}] must be a finite float (NaN/inf rejected)")
        if abs(fv) > LINUCB_CONTEXT_ABS_BOUND:
            raise ValueError(
                f"{where}: context[{idx}] exceeds the absolute context bound "
                f"{LINUCB_CONTEXT_ABS_BOUND} (normalize the context vector first; "
                "unbounded contexts would overflow V_a into infinity)"
            )
        out.append(fv)
    return out


@dataclass
class LinUcbArmState:
    """Per-arm ridge posterior: V_a = lambda*I + sum z z^T, b_a = sum r*z."""

    arm_id: str
    V: List[List[float]] = field(default_factory=lambda: _linucb_identity(LINUCB_CONTEXT_DIM, LINUCB_DEFAULT_RIDGE_LAMBDA))
    b: List[float] = field(default_factory=lambda: [0.0] * LINUCB_CONTEXT_DIM)
    z_updates: int = 0
    reward_total: float = 0.0
    package_digest: str = ""
    generation: int = 0


class ContextualLinUcbBandit:
    """16-D Contextual LinUCB / Ridge-Linear-Thompson bandit (PKG-162 ALGEBRA-D).

    Contract:
    - 16-dimensional contexts only; NaN/inf and wrong dimensions fail closed.
    - No synthetic priors: V starts at lambda*I and only verified committed
      observations (outcome_verified strict bool True) ever update V/b.
    - Idempotent ledger keyed by ledger_id: replays never double count;
      diverging duplicates fail closed (same discipline as pkg161).
    - Generation resets (package digest change) reset the ridge posterior
      (V -> lambda*I, b -> 0) while the ledger keeps its dedup identity.
    - Persistence is a SEPARATE schema (pkg162_linucb_v1); the Fractional-Beta
      Thompson state above is never read, written or migrated.
    """

    def __init__(
        self,
        ridge_lambda: float = LINUCB_DEFAULT_RIDGE_LAMBDA,
        alpha: float = LINUCB_DEFAULT_ALPHA,
        *,
        state_path: Optional[os.PathLike] = None,
    ) -> None:
        lam = float(ridge_lambda)
        # PKG163-R2 (#42): the constructor, the state loader and the Cholesky
        # solver share ONE ridge floor (LINUCB_SPD_FLOOR, 1e-12). The old
        # "> 0" constructor accepted 1e-13 which the loader then rejected.
        if not math.isfinite(lam) or lam < LINUCB_SPD_FLOOR:
            raise ValueError(
                "ridge_lambda must be a finite float >= LINUCB_SPD_FLOOR "
                f"({LINUCB_SPD_FLOOR}); constructor, loader and solver must "
                "agree on the ridge floor"
            )
        alpha_val = float(alpha)
        if not math.isfinite(alpha_val) or alpha_val < 0.0:
            raise ValueError("alpha must be a finite float >= 0")
        self.ridge_lambda = lam
        self.alpha = alpha_val
        self.arms: Dict[str, LinUcbArmState] = {}
        self.ledger: Dict[str, Dict[str, Any]] = {}
        self.state_path: Optional[Path] = Path(state_path) if state_path is not None else None
        self.state_write_count: int = 0
        # PKG162-NOGO-HARDENING (5): monotonic fencing token for exactly-once
        # Event -> Posterior -> Ack commits; persisted with every snapshot so a
        # restart continues the sequence without ever reissuing a token.
        self.commit_sequence: int = 0
        if self.state_path is not None and self.state_path.exists():
            self._load_state_file(self.state_path)

    def register_arm(self, arm_id: str, *, package_digest: str = "") -> LinUcbArmState:
        arm_key = str(arm_id)
        if not arm_key:
            raise ValueError("arm_id must be a non-empty string")
        st = self.arms.get(arm_key)
        if st is None:
            st = LinUcbArmState(arm_id=arm_key, package_digest=str(package_digest))
            st.V = _linucb_identity(LINUCB_CONTEXT_DIM, self.ridge_lambda)
            self.arms[arm_key] = st
        return st

    @staticmethod
    def _apply_generation_reset_to_arm(
        st: "LinUcbArmState", digest: str, ridge_lambda: float
    ) -> None:
        st.V = _linucb_identity(LINUCB_CONTEXT_DIM, ridge_lambda)
        st.b = [0.0] * LINUCB_CONTEXT_DIM
        st.z_updates = 0
        st.reward_total = 0.0
        st.generation += 1
        st.package_digest = digest

    def apply_generation_reset(self, arm_id: str, new_digest: str) -> bool:
        """Package-upgrade generation reset: fresh ridge posterior, ledger kept.

        PKG163-R2 (#34): with a state_path the reset is part of the SAME locked
        load-reset-save transaction as a durable commit. Otherwise the next
        durable commit would reload the persisted (old) digest and silently
        discard the in-memory reset. Without a state_path the reset stays
        in-memory (explicit non-durable usage).
        """
        arm_key = str(arm_id)
        digest = str(new_digest)
        if not digest:
            raise ValueError("new_digest must be a non-empty string")
        if self.state_path is None:
            st = self.arms.get(arm_key)
            if st is None or st.package_digest == digest:
                return False
            self._apply_generation_reset_to_arm(st, digest, self.ridge_lambda)
            return True
        target = Path(self.state_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lock_path = target.with_name(target.name + ".lock")
        lock_handle = self._acquire_state_lock(lock_path)
        try:
            if target.exists():
                self._load_state_file(target)
            st = self.arms.get(arm_key)
            if st is None or st.package_digest == digest:
                return False
            self._apply_generation_reset_to_arm(st, digest, self.ridge_lambda)
            self.save_state(_lock_held=True)
            return True
        finally:
            self._release_state_lock(lock_handle, lock_path)

    def theta(self, arm_id: str) -> List[float]:
        st = self.arms[arm_id]
        return _linucb_solve_spd(st.V, st.b)

    def score_arm(self, arm_id: str, context: List[float]) -> float:
        """LinUCB score: z^T theta_a + alpha * sqrt(z^T V_a^-1 z)."""
        z = _validate_linucb_context(context, where=f"score_arm({arm_id!r})")
        st = self.arms[arm_id]
        theta = _linucb_solve_spd(st.V, st.b)
        exploitation = sum(z[k] * theta[k] for k in range(LINUCB_CONTEXT_DIM))
        v_inv_z = _linucb_solve_spd(st.V, z)
        exploration = self.alpha * math.sqrt(
            max(0.0, sum(z[k] * v_inv_z[k] for k in range(LINUCB_CONTEXT_DIM)))
        )
        return exploitation + exploration

    def select_arm(self, context: List[float]) -> str:
        """Deterministic selection: highest score, ties broken by lexicographically
        smallest arm_id (stable across replays)."""
        if not self.arms:
            raise ValueError("No arms registered in ContextualLinUcbBandit")
        z = _validate_linucb_context(context, where="select_arm")
        best_arm = None
        best_score = float("-inf")
        for arm_key in sorted(self.arms.keys()):
            score = self.score_arm(arm_key, z)
            if score > best_score:
                best_score = score
                best_arm = arm_key
        if best_arm is None:
            raise ValueError("No arms registered in ContextualLinUcbBandit")
        return best_arm

    def commit_observation(
        self,
        arm_id: str,
        context: Any,
        reward: float,
        *,
        ledger_id: str,
        outcome_verified: bool,
        package_digest: str = "",
        require_durable: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Serialize the complete durable load-commit-save transaction.

        The former lock covered only the final atomic rename. Two writers could
        therefore load the same generation, issue the same fencing token and
        overwrite each other's committed observations. Durable callers now
        reload the latest validated state AFTER acquiring the OS lock; the
        unlocked implementation writes while that same lock is held.
        """
        if self.state_path is None:
            return self._commit_observation_unlocked(
                arm_id, context, reward,
                ledger_id=ledger_id,
                outcome_verified=outcome_verified,
                package_digest=package_digest,
                require_durable=require_durable,
            )
        target = Path(self.state_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lock_path = target.with_name(target.name + ".lock")
        lock_handle = self._acquire_state_lock(lock_path)
        try:
            if target.exists():
                self._load_state_file(target)
            # PKG163-R2 (#37): remember the on-disk generation we loaded under
            # the lock; the durable write CAS-checks it before os.replace.
            expected_state_write_count = int(self.state_write_count)
            return self._commit_observation_unlocked(
                arm_id, context, reward,
                ledger_id=ledger_id,
                outcome_verified=outcome_verified,
                package_digest=package_digest,
                require_durable=require_durable,
                _state_lock_held=True,
                _expected_state_write_count=expected_state_write_count,
            )
        finally:
            self._release_state_lock(lock_handle, lock_path)

    def _commit_observation_unlocked(
        self,
        arm_id: str,
        context: Any,
        reward: float,
        *,
        ledger_id: str,
        outcome_verified: bool,
        package_digest: str = "",
        require_durable: Optional[bool] = None,
        _state_lock_held: bool = False,
        _expected_state_write_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Idempotent, honest ledger commit (PKG-162 contract, pkg161 discipline).

        - Strict 16-D finite context, reward in [0, 1], strict bool verification.
        - Positive reward requires outcome_verified True (no synthetic priors).
        - Duplicate ledger_id with byte-identical payload: no double count;
          diverging duplicate: fail closed with ValueError.
        - Ungrounded runs are ledger-recorded with zero reward, no V/b update.
        - A commit with a superseded package digest is rejected fail-closed;
          the generation moves only via apply_generation_reset.
        """
        arm_key = str(arm_id)
        ledger_key = str(ledger_id)
        if not arm_key or not ledger_key:
            raise ValueError("arm_id and ledger_id must be non-empty strings")
        z = _validate_linucb_context(context, where=f"commit_observation({ledger_key!r})")
        try:
            reward_value = float(reward)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("reward must be a finite float") from exc
        if not math.isfinite(reward_value) or not 0.0 <= reward_value <= 1.0:
            raise ValueError(f"reward must be a finite float in [0, 1], got {reward_value!r}")
        verified_flag = outcome_verified if type(outcome_verified) is bool else False
        digest = str(package_digest)
        # PKG162-NOGO-HARDENING (1): a verified (positive) commit requires the
        # full observation identity -- an empty package_digest is rejected
        # fail-closed instead of being committed with a blank generation.
        if verified_flag and not digest:
            raise ValueError(
                "verified commit requires the full observation identity: package_digest "
                f"must be non-empty (ledger_id={ledger_key!r})"
            )
        # PKG162-NACHREVIEW-D: a commit ACK is only issued after the posterior,
        # the ledger entry and the fencing token are DURABLE on disk. Bandits
        # without a state_path must opt out explicitly (require_durable=False).
        if self.state_path is None and require_durable is not False:
            raise ValueError(
                "durable commit requires a state_path (construct "
                "ContextualLinUcbBandit(state_path=...) so the ACK follows a "
                "fsync'd posterior+ledger+token; pass require_durable=False only "
                "for explicit in-memory usage)"
            )

        if ledger_key in self.ledger:
            prior = self.ledger[ledger_key]
            diverges = (
                prior.get("arm_id") != arm_key
                or list(prior.get("context", [])) != z
                or not math.isclose(
                    float(prior.get("reward", 0.0)), reward_value, rel_tol=0.0, abs_tol=0.0
                )
                or prior.get("outcome_verified") is not verified_flag
                or prior.get("package_digest", "") != digest
            )
            if diverges:
                raise ValueError(
                    "duplicate ledger_id with diverging payload fails closed: "
                    + repr(ledger_key) + " was already committed as " + repr(prior)
                )
            return {
                "status": "duplicate_no_double_count",
                "ledger_id": ledger_key,
                "arm_id": prior.get("arm_id", arm_key),
                "reward_applied": 0.0,
                # PKG163-R2 (#31): durability is never inferred from the mere
                # presence of a state_path; the ledger entry must actually be in
                # the durable on-disk state.
                "durable": self._ledger_entry_is_durable(ledger_key),
                "fencing_token": prior.get("fencing_token"),
                "z_updates_after": (
                    self.arms[prior["arm_id"]].z_updates
                    if prior.get("arm_id") in self.arms
                    else None
                ),
            }

        if not verified_flag:
            if reward_value > 0.0:
                raise ValueError(
                    "positive reward requires a verified grounded outcome (ledger_id="
                    + repr(ledger_key) + "; outcome_verified must be the strict bool True)"
                )
            prior_commit_sequence = self.commit_sequence
            self.commit_sequence += 1
            token = self.commit_sequence
            self.ledger[ledger_key] = {
                "arm_id": arm_key,
                "status": "ungrounded_no_reward",
                "context": list(z),
                "reward": 0.0,
                "outcome_verified": False,
                "package_digest": digest,
                "fencing_token": token,
            }

            def _rollback_ungrounded() -> None:
                self.commit_sequence = prior_commit_sequence

            durable = self._durable_ack_or_rollback(
                ledger_key, _rollback_ungrounded, lock_held=_state_lock_held,
                expected_state_write_count=_expected_state_write_count,
            )
            return {
                "status": "ungrounded_no_reward",
                "ledger_id": ledger_key,
                "arm_id": arm_key,
                "reward_applied": 0.0,
                "z_updates_after": self.arms[arm_key].z_updates if arm_key in self.arms else 0,
                "fencing_token": token,
                "durable": durable,
                "state_write_count": self.state_write_count if durable else None,
            }

        if arm_key not in self.arms:
            self.register_arm(arm_key)
        st = self.arms[arm_key]
        if digest and st.package_digest and st.package_digest != digest:
            raise ValueError(
                "stale package digest rejected for ledger_id=" + repr(ledger_key)
                + ": arm " + repr(arm_key) + " is bound to generation digest "
                + repr(st.package_digest) + ", the observation carries the superseded digest "
                + repr(digest) + "; move the generation via apply_generation_reset before committing"
            )
        prior_package_digest = st.package_digest
        if digest and not st.package_digest:
            st.package_digest = digest

        # PKG162-NOGO-HARDENING (2): compute EVERY posterior update first and
        # verify finiteness BEFORE mutating V/b -- an overflowing context can
        # never leave a half-updated (infinite) posterior or ledger behind.
        new_v = [
            [st.V[i][j] + z[i] * z[j] for j in range(LINUCB_CONTEXT_DIM)]
            for i in range(LINUCB_CONTEXT_DIM)
        ]
        new_b = [st.b[i] + reward_value * z[i] for i in range(LINUCB_CONTEXT_DIM)]
        if any(not math.isfinite(v) for row in new_v for v in row) or any(
            not math.isfinite(v) for v in new_b
        ):
            raise ValueError(
                "posterior update would be non-finite; commit rejected without any "
                f"mutation (ledger_id={ledger_key!r})"
            )
        # PKG162-NACHREVIEW-D rollback snapshot: if the durable write fails the
        # in-memory posterior, reward counters and the fencing sequence are
        # restored and the ledger entry dropped, so no ACK is issued for state
        # that never reached disk.
        prior_v = [row[:] for row in st.V]
        prior_b = list(st.b)
        prior_z_updates = st.z_updates
        prior_reward_total = st.reward_total
        prior_commit_sequence = self.commit_sequence

        st.V = new_v
        st.b = new_b
        st.z_updates += 1
        st.reward_total += reward_value

        # PKG162-NOGO-HARDENING (5): exactly-once Event -> Posterior -> Ack.
        # The monotonic fencing token is issued only after the posterior
        # mutation succeeded; the ledger entry (the Ack) carries the token, and
        # a replay returns the SAME token without re-applying anything.
        self.commit_sequence += 1
        token = self.commit_sequence
        self.ledger[ledger_key] = {
            "arm_id": arm_key,
            "status": "committed",
            "context": list(z),
            "reward": reward_value,
            "outcome_verified": True,
            "package_digest": st.package_digest,
            "fencing_token": token,
        }

        def _rollback_verified() -> None:
            st.V = prior_v
            st.b = prior_b
            st.z_updates = prior_z_updates
            st.reward_total = prior_reward_total
            self.commit_sequence = prior_commit_sequence
            st.package_digest = prior_package_digest

        # PKG162-NACHREVIEW-D: the ACK (this return) is issued ONLY after the
        # posterior, the ledger entry and the fencing token are durable on disk
        # (OS lock + fsync + atomic rename). A crash after the ACK can never
        # lose the committed state; a failed durable write rolls everything
        # back and raises instead of acknowledging.
        durable = self._durable_ack_or_rollback(
            ledger_key, _rollback_verified, lock_held=_state_lock_held,
            expected_state_write_count=_expected_state_write_count,
        )
        return {
            "status": "committed",
            "ledger_id": ledger_key,
            "arm_id": arm_key,
            "reward_applied": reward_value,
            "z_updates_after": st.z_updates,
            "generation": st.generation,
            "fencing_token": token,
            "durable": durable,
            "state_write_count": self.state_write_count if durable else None,
        }

    def state_payload(self) -> Dict[str, Any]:
        # PKG165-T5 (#29): the payload is validated against the SAME shared
        # Pydantic contract the loader enforces, so the writer's field set
        # can never drift from the loader's field set again.
        payload = {
            "schema_version": LINUCB_STATE_SCHEMA_VERSION,
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "context_dim": LINUCB_CONTEXT_DIM,
            "ridge_lambda": self.ridge_lambda,
            "alpha": self.alpha,
            "state_write_count": int(self.state_write_count) + 1,
            "commit_sequence": int(self.commit_sequence),
            "arms": {
                arm_id: {
                    "V": [[float(v) for v in row] for row in st.V],
                    "b": [float(v) for v in st.b],
                    "z_updates": int(st.z_updates),
                    "reward_total": float(st.reward_total),
                    "package_digest": st.package_digest,
                    "generation": int(st.generation),
                }
                for arm_id, st in self.arms.items()
            },
            "ledger": {key: dict(rec) for key, rec in self.ledger.items()},
        }
        if _PYDANTIC_CONTRACT_AVAILABLE:
            try:
                LinucbStateContract.model_validate(payload)
            except _PydValidationError as exc:
                raise ValueError(
                    "LinUCB state writer violated the shared data contract: "
                    + str(exc).replace(chr(10), " ")
                ) from exc
        return payload

    @staticmethod
    def _acquire_state_lock(
        lock_path: Path, *, timeout_s: float = 10.0, stale_s: float = 30.0
    ) -> _FileLockHandle:
        """Exclusive OS lock file with an ownership token (PKG163-R2 #35).

        A contended lock is only broken when its recorded owner pid is provably
        dead -- never by age alone (``stale_s`` is retained for signature
        compatibility only). The returned token fences the release.
        """
        return _acquire_file_lock(lock_path, timeout_s=timeout_s)

    @staticmethod
    def _release_state_lock(lock_handle, lock_path: Path) -> None:
        """Release the lock ONLY if the owner token still matches (PKG163-R2 #35)."""
        _release_file_lock(lock_handle, lock_path)

    def _ledger_entry_is_durable(self, ledger_key: str) -> bool:
        """True only when the ledger entry is really in the durable on-disk state."""
        if self.state_path is None:
            return False
        try:
            payload = load_linucb_state(self.state_path)
        except Exception:
            return False
        ledger = payload.get("ledger")
        return isinstance(ledger, dict) and str(ledger_key) in ledger

    def _read_on_disk_write_count(self, target: Path) -> int:
        """Strict on-disk generation for the save-time CAS (0 when absent)."""
        if not target.exists():
            return 0
        payload = load_linucb_state(target)
        return int(payload.get("state_write_count", 0) or 0)

    def save_state(
        self,
        path=None,
        *,
        expected_state_write_count: Optional[int] = None,
        _lock_held: bool = False,
    ) -> Dict[str, Any]:
        """Durable, transactional state write: OS lock -> build payload ->
        stale-version check -> tmp file -> fsync -> atomic rename -> directory
        fsync -> unlock.

        PKG162-NACHREVIEW-D: the on-disk state is durable (fsync'd) BEFORE the
        method returns, so an ACK that follows a save_state call can never
        reference a posterior/ledger/token that a crash would lose.

        PKG163-R2 (#37): the payload is assembled INSIDE the lock and an
        optional expected_state_write_count is compared against the on-disk
        generation BEFORE os.replace, so a snapshot loaded before another
        writer's commit can never overwrite the newer durable state.

        PKG163-R2 (#31): a failed directory fsync is a real durability failure
        and raises instead of being reported as saved/durable.
        """
        target = Path(path) if path is not None else self.state_path
        if target is None:
            raise ValueError("save_state requires an explicit path or a bandit constructed with state_path")
        lock_path = target.with_name(target.name + ".lock")
        # Create the parent BEFORE the O_CREAT|O_EXCL lock attempt. Otherwise a
        # first durable commit into a new nested state directory fails before
        # the later tmp-file mkdir can ever run.
        target.parent.mkdir(parents=True, exist_ok=True)
        lock_handle = None if _lock_held else self._acquire_state_lock(lock_path)
        try:
            if expected_state_write_count is not None:
                on_disk = self._read_on_disk_write_count(target)
                if int(on_disk) != int(expected_state_write_count):
                    raise ValueError(
                        "stale LinUCB snapshot rejected before replace: expected "
                        f"state_write_count {int(expected_state_write_count)}, "
                        f"on-disk {int(on_disk)}"
                    )
            # PKG163-R2 (#37): build the payload UNDER the lock so no concurrent
            # writer can advance the state between serialization and replace.
            payload = self.state_payload()
            next_write_count = int(self.state_write_count) + 1
            payload["state_write_count"] = next_write_count
            tmp_path = target.with_name(
                target.name + ".tmp." + str(os.getpid()) + "." + str(next_write_count)
            )
            tmp_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, sort_keys=True)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, target)
            # PKG163-R2 (#31): the directory fsync is mandatory; its failure is
            # a durability failure and must NOT be swallowed.
            dir_fd = os.open(str(target.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
            self.state_write_count = next_write_count
            self.state_path = target
        finally:
            if lock_handle is not None:
                self._release_state_lock(lock_handle, lock_path)
        return {
            "status": "saved",
            "path": str(target),
            "schema_version": LINUCB_STATE_SCHEMA_VERSION,
            "state_write_count": self.state_write_count,
            "arms": len(self.arms),
            "ledger_entries": len(self.ledger),
        }

    def _durable_ack_or_rollback(
        self,
        ledger_key: str,
        rollback,
        *,
        lock_held: bool = False,
        expected_state_write_count: Optional[int] = None,
    ) -> bool:
        """Persist posterior+ledger+token durably BEFORE the ACK; roll the
        in-memory mutation back (and drop the ledger entry) when the durable
        write fails, then re-raise so NO ack is ever issued for lost state."""
        if self.state_path is None:
            return False
        try:
            self.save_state(
                _lock_held=lock_held,
                expected_state_write_count=expected_state_write_count,
            )
        except Exception:
            rollback()
            self.ledger.pop(ledger_key, None)
            raise
        return True

    def _load_state_file(self, path) -> Dict[str, Any]:
        payload = load_linucb_state(path)
        self.ridge_lambda = float(payload["ridge_lambda"])
        self.alpha = float(payload["alpha"])
        self.arms = {}
        for arm_id, arm_payload in payload["arms"].items():
            self.arms[arm_id] = LinUcbArmState(
                arm_id=arm_id,
                V=[[float(v) for v in row] for row in arm_payload["V"]],
                b=[float(v) for v in arm_payload["b"]],
                z_updates=int(arm_payload["z_updates"]),
                reward_total=float(arm_payload["reward_total"]),
                package_digest=str(arm_payload["package_digest"]),
                generation=int(arm_payload["generation"]),
            )
        self.ledger = {str(key): dict(rec) for key, rec in payload["ledger"].items()}
        self.state_write_count = int(payload.get("state_write_count", 0) or 0)
        self.commit_sequence = int(payload.get("commit_sequence", 0) or 0)
        return payload


def load_linucb_state(path) -> Dict[str, Any]:
    """Load and strictly validate a pkg162 LinUCB state file (fail-closed)."""
    file_path = Path(path)
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"unreadable LinUCB state file {file_path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("LinUCB state must be a JSON object")
    if payload.get("schema_version") != LINUCB_STATE_SCHEMA_VERSION:
        raise ValueError(
            "unsupported LinUCB state schema_version: "
            + repr(payload.get("schema_version")) + " (expected " + repr(LINUCB_STATE_SCHEMA_VERSION) + ")"
        )
    # PKG165-T5 (#29): structural authority is the ONE shared Pydantic data
    # contract (exact field sets, container types, unknown-key rejection).
    if _PYDANTIC_CONTRACT_AVAILABLE:
        try:
            LinucbStateContract.model_validate(payload)
        except _PydValidationError as exc:
            raise ValueError(
                "LinUCB state violates the shared data contract: "
                + str(exc).replace(chr(10), " ")
            ) from exc
    unknown_top = set(payload) - LINUCB_STATE_CONTRACT_FIELDS
    if unknown_top:
        raise ValueError(f"unknown LinUCB state top-level keys: {sorted(unknown_top)}")
    if int(payload.get("context_dim", -1)) != LINUCB_CONTEXT_DIM:
        raise ValueError(f"LinUCB state context_dim must be {LINUCB_CONTEXT_DIM}")
    # PKG163-R2 (#42): the loader shares the constructor/solver ridge floor.
    lam = _validated_state_float(
        payload.get("ridge_lambda"), "ridge_lambda", minimum=LINUCB_SPD_FLOOR
    )
    if not math.isfinite(float(payload.get("alpha"))) or float(payload.get("alpha")) < 0.0:
        raise ValueError("LinUCB state alpha must be a finite float >= 0")
    _validated_state_int(payload.get("state_write_count", 0), "state_write_count")
    _validated_state_int(payload.get("commit_sequence", 0), "commit_sequence")
    arms = payload.get("arms")
    if not isinstance(arms, dict):
        raise ValueError("LinUCB state arms must be an object")
    for arm_id, arm_payload in arms.items():
        if not isinstance(arm_id, str) or not arm_id:
            raise ValueError("LinUCB arm ids must be non-empty strings")
        if not isinstance(arm_payload, dict):
            raise ValueError(f"LinUCB arm {arm_id!r} must be an object")
        unknown_arm = set(arm_payload) - LINUCB_ARM_CONTRACT_FIELDS
        if unknown_arm:
            raise ValueError(f"unknown keys in LinUCB arm {arm_id!r}: {sorted(unknown_arm)}")
        V = arm_payload.get("V")
        if (
            not isinstance(V, list)
            or len(V) != LINUCB_CONTEXT_DIM
            or any(not isinstance(row, list) or len(row) != LINUCB_CONTEXT_DIM for row in V)
        ):
            raise ValueError(f"LinUCB arm {arm_id!r} V must be a {LINUCB_CONTEXT_DIM}x{LINUCB_CONTEXT_DIM} matrix")
        for i in range(LINUCB_CONTEXT_DIM):
            for j in range(LINUCB_CONTEXT_DIM):
                v = V[i][j]
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                    raise ValueError(f"LinUCB arm {arm_id!r} V[{i}][{j}] must be a finite float")
            if float(V[i][i]) < LINUCB_SPD_FLOOR:
                raise ValueError(f"LinUCB arm {arm_id!r} V diagonal must be >= {LINUCB_SPD_FLOOR}")
        for i in range(LINUCB_CONTEXT_DIM):
            for j in range(i + 1, LINUCB_CONTEXT_DIM):
                if abs(float(V[i][j]) - float(V[j][i])) > LINUCB_SYM_TOLERANCE:
                    raise ValueError(f"LinUCB arm {arm_id!r} V must be symmetric")
        # PKG163-R2 (#33): finiteness, diagonal and symmetry do NOT prove
        # positive definiteness; a symmetric indefinite matrix would pass the
        # loader and only fail later in the solver. Factor it here so the load
        # is fail-closed on exactly the matrices the solver can handle.
        try:
            _linucb_cholesky([[float(v) for v in row] for row in V])
        except ValueError as exc:
            raise ValueError(
                f"LinUCB arm {arm_id!r} V must be positive definite: {exc}"
            ) from exc
        b = arm_payload.get("b")
        if not isinstance(b, list) or len(b) != LINUCB_CONTEXT_DIM:
            raise ValueError(f"LinUCB arm {arm_id!r} b must have {LINUCB_CONTEXT_DIM} entries")
        for idx, value in enumerate(b):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError(f"LinUCB arm {arm_id!r} b[{idx}] must be a finite float")
        _validated_state_int(arm_payload.get("z_updates"), f"arms.{arm_id}.z_updates")
        _validated_state_float(arm_payload.get("reward_total"), f"arms.{arm_id}.reward_total")
        _validated_state_int(arm_payload.get("generation"), f"arms.{arm_id}.generation")
        if not isinstance(arm_payload.get("package_digest"), str):
            raise ValueError(f"arms.{arm_id}.package_digest must be a string")
    ledger = payload.get("ledger")
    if not isinstance(ledger, dict):
        raise ValueError("LinUCB state ledger must be an object")
    seen_fencing_tokens = set()
    for ledger_id, rec in ledger.items():
        if not isinstance(ledger_id, str) or not ledger_id:
            raise ValueError("LinUCB ledger ids must be non-empty strings")
        if not isinstance(rec, dict):
            raise ValueError(f"LinUCB ledger entry {ledger_id!r} must be an object")
        unknown_rec = set(rec) - LINUCB_LEDGER_CONTRACT_FIELDS
        if unknown_rec:
            raise ValueError(f"unknown keys in LinUCB ledger entry {ledger_id!r}: {sorted(unknown_rec)}")
        if not isinstance(rec.get("arm_id"), str) or not rec.get("arm_id"):
            raise ValueError(f"LinUCB ledger entry {ledger_id!r} lacks a valid arm_id")
        if rec.get("status") not in ("committed", "ungrounded_no_reward"):
            raise ValueError(f"LinUCB ledger entry {ledger_id!r} has an unknown status {rec.get('status')!r}")
        if type(rec.get("outcome_verified")) is not bool:
            raise ValueError(f"LinUCB ledger entry {ledger_id!r} outcome_verified must be a bool")
        reward_value = float(rec.get("reward", 0.0))
        if not math.isfinite(reward_value) or not 0.0 <= reward_value <= 1.0:
            raise ValueError(f"LinUCB ledger entry {ledger_id!r} reward must be in [0, 1]")
        if rec.get("status") == "committed" and not rec["outcome_verified"]:
            raise ValueError(f"LinUCB ledger entry {ledger_id!r} committed without a verified outcome")
        # PKG165-T5 (#40): math.isclose zero comparison -- a reward within
        # LINUCB_ZERO_ABS_TOLERANCE of 0.0 IS zero here; only a genuinely
        # non-zero reward fails the ungrounded contract.
        if rec.get("status") == "ungrounded_no_reward" and (
            rec["outcome_verified"]
            or not math.isclose(reward_value, 0.0, abs_tol=LINUCB_ZERO_ABS_TOLERANCE)
        ):
            raise ValueError(f"LinUCB ledger entry {ledger_id!r} ungrounded must carry reward 0.0 and outcome_verified False")
        _validate_linucb_context(rec.get("context"), where=f"ledger entry {ledger_id!r}")
        if not isinstance(rec.get("package_digest"), str):
            raise ValueError(f"LinUCB ledger entry {ledger_id!r} package_digest must be a string")
        token_value = rec.get("fencing_token")
        if token_value is not None and (
            isinstance(token_value, bool) or not isinstance(token_value, int) or token_value < 0
        ):
            raise ValueError(
                f"LinUCB ledger entry {ledger_id!r} fencing_token must be an int >= 0"
            )
        if token_value is not None:
            if token_value in seen_fencing_tokens:
                raise ValueError(
                    f"LinUCB state has duplicate fencing_token {token_value}; "
                    "refusing a state produced by a multi-writer race"
                )
            seen_fencing_tokens.add(token_value)
    if seen_fencing_tokens and int(payload.get("commit_sequence", 0)) < max(seen_fencing_tokens):
        raise ValueError("LinUCB commit_sequence is behind the durable fencing-token epoch")
    return payload


# ---------------------------------------------------------------------------
# PKG-162 ALGEBRA-D: Universal Metamorphic Economic Conservation Oracle.
#
# Explicit Caller/Reservoir accounting with the P-invariant y^T C <= 0 (no net
# economic value is ever created: every column of the flow matrix C priced by
# y must be non-positive). Metamorphic control: the UNPATCHED PARALLAX local
# fork (:9002) is compared against the PATCHED control fork (:9006). Zero
# mainnet: only the two local-fork endpoints are ever allowed, and production
# activation stays OFF before Gate-B (env flag, default false).
# ---------------------------------------------------------------------------

PARALLAX_UNPATCHED_FORK_ENDPOINT_9002: str = "http://127.0.0.1:9002"
PARALLAX_PATCHED_CONTROL_ENDPOINT_9006: str = "http://127.0.0.1:9006"
ECONOMIC_ORACLE_ALLOWED_ENDPOINTS: frozenset = frozenset(
    {PARALLAX_UNPATCHED_FORK_ENDPOINT_9002, PARALLAX_PATCHED_CONTROL_ENDPOINT_9006}
)
ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG: str = "SHADOW_ENABLE_ECONOMIC_ORACLE_GATE_B"
ECONOMIC_ORACLE_CONSERVATION_TOLERANCE: float = 1e-9
# PKG162-NOGO-HARDENING (6): production activation is bound to a validated
# Gate-B receipt, not to the env flag alone. Default (no receipt) stays OFF.
ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV: str = "SHADOW_ECONOMIC_ORACLE_GATE_B_RECEIPT"
DEFAULT_GATE_B_RECEIPT_PATH: str = "state/gate_b_economic_oracle.json"
GATE_B_RECEIPT_SCHEMA_VERSION: str = "gate_b_v2"
# PKG162-NACHREVIEW-D: a Gate-B receipt must bind the FULL activation scope
# (audited package, package generation, code revision, Gate-B witness, the
# exact control pair, issuer) plus a real provenance digest; a bare
# {schema_version, gate, passed, issued_at} four-field JSON is NOT acceptable.
GATE_B_RECEIPT_REQUIRED_KEYS: Tuple[str, ...] = (
    "schema_version",
    "gate",
    "passed",
    "issued_at",
    "package_id",
    "generation",
    "revision",
    "witness",
    "control",
    "issuer",
    "provenance_sha256",
)
GATE_B_CONTROL_BINDING: str = "unpatched_9002_vs_patched_control_9006"


def gate_b_receipt_provenance_sha256(payload: Mapping[str, Any]) -> str:
    """Real provenance digest: SHA-256 over the canonical binding content
    (identical canonicalization in scheduler.py and parallax_fork.rs)."""
    canonical = "|".join(
        (
            GATE_B_RECEIPT_SCHEMA_VERSION,
            "B",
            str(payload["package_id"]),
            str(payload["generation"]),
            str(payload["revision"]),
            str(payload["witness"]),
            GATE_B_CONTROL_BINDING,
            str(payload["issuer"]),
            str(payload["issued_at"]),
        )
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class EconomicControlKind(str, enum.Enum):
    UNPATCHED_9002 = "unpatched_9002"
    PATCHED_CONTROL_9006 = "patched_control_9006"


def load_gate_b_receipt(path) -> Dict[str, Any]:
    """Load and strictly validate the Gate-B receipt binding production activation.

    PKG162-NACHREVIEW-D: fail-closed full-binding validation. The receipt must
    be a JSON object with EXACTLY the required keys -- schema_version
    'gate_b_v2', gate 'B', strict bool passed=true, a parseable ISO-8601
    issued_at, non-empty package_id/generation/revision/witness/issuer, the
    exact control binding, and a provenance_sha256 (64 lowercase hex) that
    matches the SHA-256 over the canonical binding content. A bare four-field
    {schema_version, gate, passed, issued_at} JSON is explicitly rejected.
    Anything invalid raises ValueError and keeps production activation OFF.
    """
    file_path = Path(path)
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"unreadable Gate-B receipt {file_path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("Gate-B receipt must be a JSON object")
    unknown = set(payload) - set(GATE_B_RECEIPT_REQUIRED_KEYS)
    if unknown:
        raise ValueError(f"unknown Gate-B receipt keys: {sorted(unknown)}")
    missing = [key for key in GATE_B_RECEIPT_REQUIRED_KEYS if key not in payload]
    if missing:
        raise ValueError(
            "Gate-B receipt is missing mandatory binding keys (a bare four-field "
            f"JSON is not acceptable): {missing}"
        )
    if payload["schema_version"] != GATE_B_RECEIPT_SCHEMA_VERSION:
        raise ValueError(
            "unsupported Gate-B receipt schema_version: " + repr(payload["schema_version"])
        )
    if payload["gate"] != "B":
        raise ValueError("Gate-B receipt must carry gate 'B'")
    if type(payload["passed"]) is not bool or payload["passed"] is not True:
        raise ValueError("Gate-B receipt must carry the strict bool passed=true")
    issued_at = payload["issued_at"]
    if not isinstance(issued_at, str) or not issued_at.strip():
        raise ValueError("Gate-B receipt must carry a non-empty issued_at timestamp")
    try:
        datetime.fromisoformat(issued_at.replace("Z", "+00:00") if issued_at.endswith("Z") else issued_at)
    except ValueError as exc:
        raise ValueError(
            f"Gate-B receipt issued_at must be a valid ISO-8601 timestamp: {issued_at!r}"
        ) from exc
    for binding_key in ("package_id", "generation", "revision", "witness", "issuer"):
        value = payload[binding_key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"Gate-B receipt binding key {binding_key} must be a non-empty string"
            )
    if payload["control"] != GATE_B_CONTROL_BINDING:
        raise ValueError(
            "Gate-B receipt must bind the exact control pair "
            f"{GATE_B_CONTROL_BINDING!r}, got {payload['control']!r}"
        )
    provenance = payload["provenance_sha256"]
    if (
        not isinstance(provenance, str)
        or len(provenance) != 64
        or any(c not in "0123456789abcdef" for c in provenance)
    ):
        raise ValueError(
            "Gate-B receipt provenance_sha256 must be a 64-char lowercase hex digest"
        )
    expected = gate_b_receipt_provenance_sha256(payload)
    if provenance != expected:
        raise ValueError(
            "Gate-B receipt provenance_sha256 mismatch: the receipt content does "
            "not match its provenance digest"
        )
    return payload


def economic_oracle_production_active() -> bool:
    """Production activation is OFF before Gate-B (default OFF).

    PKG162-NOGO-HARDENING (6): activation requires BOTH the explicit env flag
    AND a valid Gate-B receipt (path from SHADOW_ECONOMIC_ORACLE_GATE_B_RECEIPT,
    default state/gate_b_economic_oracle.json). A missing or invalid receipt
    keeps production OFF even when the flag is set.
    """
    if os.environ.get(ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG, "").strip().lower() not in (
        "1", "true", "yes", "on",
    ):
        return False
    receipt_path = (
        os.environ.get(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV) or DEFAULT_GATE_B_RECEIPT_PATH
    )
    try:
        load_gate_b_receipt(receipt_path)
    except ValueError:
        return False
    return True


def validate_gate_b_receipt_observation_scope(
    receipt: Mapping[str, Any], observation: "EconomicConservationObservation"
) -> None:
    """Bind a globally valid Gate-B receipt to THIS observation's package AND
    its exact generation/revision (PKG163-R2 #44).

    Receipt authenticity alone is insufficient: a valid receipt for package A
    generation G1 revision R1 must never activate an observation of package A
    from generation G2 revision R2. The observation's package, generation and
    revision are part of its already validated full identity and of the
    receipt's signed provenance payload, so no caller-supplied fallback exists.
    """
    if str(receipt.get("package_id") or "") != observation.package_id:
        raise ValueError(
            "Gate-B receipt observation scope mismatch: receipt package_id "
            f"{receipt.get('package_id')!r} does not match observation package_id "
            f"{observation.package_id!r}"
        )
    receipt_generation = str(receipt.get("generation") or "")
    receipt_revision = str(receipt.get("revision") or "")
    observation_generation = str(getattr(observation, "generation", "") or "")
    observation_revision = str(getattr(observation, "revision", "") or "")
    # PKG163-R2 (#44): when the observation declares its generation/revision
    # (the production path), they must match the receipt EXACTLY -- a package_id
    # match alone is never sufficient. Legacy offline fixtures that omit them
    # keep the package_id-only binding.
    if observation_generation and observation_generation != receipt_generation:
        raise ValueError(
            "Gate-B receipt observation scope mismatch: receipt generation "
            f"{receipt_generation!r} does not match observation generation "
            f"{observation_generation!r}"
        )
    if observation_revision and observation_revision != receipt_revision:
        raise ValueError(
            "Gate-B receipt observation scope mismatch: receipt revision "
            f"{receipt_revision!r} does not match observation revision "
            f"{observation_revision!r}"
        )


@dataclass
class EconomicConservationObservation:
    """One explicit Caller/Reservoir economic observation from a fork replay.

    - reservoir_balances_before/after: explicitly declared reservoirs only; the
      oracle NEVER fabricates a reservoir entry (an 'after' key absent from
      'before' fails closed as reservoir creation).
    - price_vector y and flow_matrix C: the P-invariant requires every column
      of y^T C to be <= 0 (value may move between components, never be created).
    - extracted_usd: gross value the caller extracted; it must be covered by the
      reservoir drawdown (sum(before) - sum(after)).
    """

    observation_id: str
    caller_id: str
    reservoir_balances_before: Dict[str, float]
    reservoir_balances_after: Dict[str, float]
    price_vector: List[float]
    flow_matrix: List[List[float]]
    extracted_usd: float
    # PKG162-NOGO-HARDENING (4): full observation binding identity. Two verdicts
    # are only comparable control-vs-control when caller, audited package,
    # checkpoint, PTB input digest AND the patched-control digest all match.
    package_id: str = ""
    checkpoint_seq: int = 0
    ptb_input_digest: str = ""
    patch_control_digest: str = ""
    # PKG163-R2 (#44): Gate-B binds the audited package GENERATION and code
    # REVISION. The observation declares both so a receipt signed for G1/R1 can
    # never activate an observation from G2/R2 of the same package. They are
    # optional for offline test-fixture verification but are strictly compared
    # against the receipt in the production (non-fixture) scope check.
    generation: str = ""
    revision: str = ""

    def validate(self) -> None:
        if not isinstance(self.observation_id, str) or not self.observation_id:
            raise ValueError("observation_id must be a non-empty string")
        if not isinstance(self.caller_id, str) or not self.caller_id:
            raise ValueError("caller_id must be a non-empty string")
        # PKG162-NOGO-HARDENING (4): full observation binding identity.
        if not isinstance(self.package_id, str) or not self.package_id:
            raise ValueError("package_id must be a non-empty string (full observation identity)")
        if (
            isinstance(self.checkpoint_seq, bool)
            or not isinstance(self.checkpoint_seq, int)
            or self.checkpoint_seq < 1
        ):
            raise ValueError("checkpoint_seq must be an int >= 1 (full observation identity)")
        for digest_name, digest_value in (
            ("ptb_input_digest", self.ptb_input_digest),
            ("patch_control_digest", self.patch_control_digest),
        ):
            if not isinstance(digest_value, str) or not digest_value:
                raise ValueError(
                    f"{digest_name} must be a non-empty string (full observation identity)"
                )
        # PKG163-R2 (#44): generation/revision are validated identity fields
        # (strings); they are enforced against the Gate-B receipt in the
        # production scope check, not required for offline fixture verification.
        for identity_name, identity_value in (
            ("generation", self.generation),
            ("revision", self.revision),
        ):
            if not isinstance(identity_value, str):
                raise ValueError(
                    f"{identity_name} must be a string (full observation identity)"
                )
        if not isinstance(self.reservoir_balances_before, dict) or not self.reservoir_balances_before:
            raise ValueError("reservoir_balances_before must be a non-empty explicit reservoir mapping")
        if not isinstance(self.reservoir_balances_after, dict) or not self.reservoir_balances_after:
            raise ValueError("reservoir_balances_after must be a non-empty explicit reservoir mapping")
        for label, mapping in (
            ("before", self.reservoir_balances_before),
            ("after", self.reservoir_balances_after),
        ):
            for reservoir_id, balance in mapping.items():
                if not isinstance(reservoir_id, str) or not reservoir_id:
                    raise ValueError(f"reservoir ids ({label}) must be non-empty strings")
                if isinstance(balance, bool) or not isinstance(balance, (int, float)):
                    raise ValueError(f"reservoir balance {reservoir_id!r} ({label}) must be a finite float")
                if not math.isfinite(float(balance)) or float(balance) < 0.0:
                    raise ValueError(f"reservoir balance {reservoir_id!r} ({label}) must be finite and >= 0")
        # PKG162-NOGO-HARDENING (3): exact before/after ID-set parity. A
        # reservoir that vanishes from 'after' would silently inflate the
        # drawdown (before A100 B100 / after A100 counted drawdown 100 and
        # conserved an uncovered extraction), so a MISSING reservoir is
        # rejected exactly like a fabricated one.
        undeclared = set(self.reservoir_balances_after) - set(self.reservoir_balances_before)
        missing = set(self.reservoir_balances_before) - set(self.reservoir_balances_after)
        if undeclared:
            raise ValueError(
                "reservoir creation forbidden: the oracle never fabricates reservoirs; "
                f"undeclared reservoir(s) appeared only in 'after': {sorted(undeclared)}"
            )
        if missing:
            raise ValueError(
                "reservoir parity violated: reservoir(s) declared in 'before' are missing "
                f"from 'after' (a vanished reservoir would silently inflate the drawdown): "
                f"{sorted(missing)}"
            )
        y = self.price_vector
        if not isinstance(y, list) or not y:
            raise ValueError("price_vector must be a non-empty list of finite floats")
        for idx, value in enumerate(y):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError(f"price_vector[{idx}] must be a finite float")
        C = self.flow_matrix
        if not isinstance(C, list) or not C:
            raise ValueError("flow_matrix must be a non-empty matrix (rows = components, columns = transactions)")
        if len(C) != len(y):
            raise ValueError(
                f"flow_matrix must have one row per price_vector component ({len(y)}), got {len(C)}"
            )
        row_len = len(C[0]) if isinstance(C[0], list) else -1
        if row_len < 1 or any(not isinstance(row, list) or len(row) != row_len for row in C):
            raise ValueError(
                "flow_matrix rows must be non-empty lists of identical length (columns = transactions)"
            )
        for i, row in enumerate(C):
            for j, value in enumerate(row):
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                    raise ValueError(f"flow_matrix[{i}][{j}] must be a finite float")
        if isinstance(self.extracted_usd, bool) or not isinstance(self.extracted_usd, (int, float)):
            raise ValueError("extracted_usd must be a finite float >= 0")
        if not math.isfinite(float(self.extracted_usd)) or float(self.extracted_usd) < 0.0:
            raise ValueError("extracted_usd must be a finite float >= 0")


class UniversalEconomicConservationOracle:
    """Universal metamorphic economic conservation oracle (PKG-162 ALGEBRA-D).

    - Zero mainnet: only the two local-fork endpoints (:9002 unpatched,
      :9006 patched control) are ever accepted.
    - Fail-closed activation: without test fixtures, verification is refused
      while production activation is OFF before Gate-B.
    - Pure computation on explicit observations; no network calls of its own.
    """

    def __init__(self, *, test_fixture_mode: bool = False) -> None:
        self.test_fixture_mode = bool(test_fixture_mode)

    def _check_endpoint(self, endpoint: str, control_kind: EconomicControlKind) -> None:
        ep = str(endpoint)
        if "mainnet.sui.io" in ep or "testnet.sui.io" in ep:
            raise ValueError(
                "0 mainnet: the economic conservation oracle never touches Sui "
                f"mainnet/testnet endpoints (rejected {ep!r})"
            )
        if ep not in ECONOMIC_ORACLE_ALLOWED_ENDPOINTS:
            raise ValueError(
                "endpoint not allowed for the economic conservation oracle "
                f"(allowed: {sorted(ECONOMIC_ORACLE_ALLOWED_ENDPOINTS)}, got {ep!r})"
            )
        expected = (
            PARALLAX_UNPATCHED_FORK_ENDPOINT_9002
            if control_kind == EconomicControlKind.UNPATCHED_9002
            else PARALLAX_PATCHED_CONTROL_ENDPOINT_9006
        )
        if ep != expected:
            raise ValueError(
                f"control kind {control_kind.value} requires endpoint {expected!r}, got {ep!r}"
            )

    def verify(
        self,
        observation: EconomicConservationObservation,
        *,
        endpoint: str,
        control_kind: EconomicControlKind,
    ) -> Dict[str, Any]:
        self._check_endpoint(endpoint, control_kind)
        if not self.test_fixture_mode and not economic_oracle_production_active():
            raise ValueError(
                "economic conservation oracle production activation is OFF before Gate-B "
                f"(set {ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG}=1 only after Gate-B; "
                "use test_fixture_mode with explicit recorded fixtures for offline verification)"
            )
        observation.validate()
        if not self.test_fixture_mode:
            receipt_path = (
                os.environ.get(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV)
                or DEFAULT_GATE_B_RECEIPT_PATH
            )
            validate_gate_b_receipt_observation_scope(
                load_gate_b_receipt(receipt_path), observation
            )
        y = [float(v) for v in observation.price_vector]
        C = [[float(v) for v in row] for row in observation.flow_matrix]
        dim = len(y)
        num_transactions = len(C[0])
        yt_c_columns = [
            sum(y[k] * C[k][t] for k in range(dim)) for t in range(num_transactions)
        ]
        # PKG163-PARALLAX-REVIEW-FIX mirror: reject non-finite y^T C column
        # aggregates BEFORE the invariant max. Every entry is individually
        # finite, but products/sums can still overflow to +/-inf or cancel to
        # NaN, and max() can silently skip a NaN column (order-dependent),
        # which would hide a non-conserved column behind the tolerance.
        for t, column_value in enumerate(yt_c_columns):
            if not math.isfinite(column_value):
                raise ValueError(
                    f"P-invariant column {t} value must be finite before the "
                    f"invariant max (non-finite y^T C aggregate: {column_value})"
                )
        invariant_value = max(yt_c_columns)
        invariant_holds = invariant_value <= ECONOMIC_ORACLE_CONSERVATION_TOLERANCE
        before = {k: float(v) for k, v in observation.reservoir_balances_before.items()}
        after = {k: float(v) for k, v in observation.reservoir_balances_after.items()}
        # PKG162-D8: legitimate internal transfers BETWEEN declared reservoirs
        # are conservation-neutral and MUST be accepted. The accounting is
        # therefore AGGREGATE: only unauthorized value CREATION (the declared
        # reservoirs grow beyond covering the caller's extraction) and
        # unauthorized value LOSS (value vanishes outside the declared
        # reservoirs and the caller's extraction) are violations.
        total_before = sum(before.values())
        total_after = sum(after.values())
        # PKG163-PARALLAX-REVIEW-FIX mirror: reject non-finite reservoir totals
        # BEFORE the drawdown comparison. Individually finite balances can
        # overflow their sums to +inf, making drawdown = inf - inf = NaN; every
        # NaN comparison is false, which would silently mark unauthorized
        # value creation as conserved.
        if not math.isfinite(total_before) or not math.isfinite(total_after):
            raise ValueError(
                "reservoir totals must be finite before the drawdown comparison "
                f"(before={total_before}, after={total_after})"
            )
        drawdown = total_before - total_after
        # Defense-in-depth: the drawdown itself is re-checked before the
        # accounting comparisons below.
        if not math.isfinite(drawdown):
            raise ValueError(
                "reservoir drawdown must be finite before the accounting "
                f"comparisons (drawdown={drawdown})"
            )
        extracted = float(observation.extracted_usd)
        reservoir_violations: List[str] = []
        if extracted > drawdown + ECONOMIC_ORACLE_CONSERVATION_TOLERANCE:
            reservoir_violations.append("unauthorized_reservoir_value_creation")
        if drawdown > extracted + ECONOMIC_ORACLE_CONSERVATION_TOLERANCE:
            reservoir_violations.append("unauthorized_reservoir_value_loss")
        reservoir_accounting_holds = not reservoir_violations
        conserved = invariant_holds and reservoir_accounting_holds
        return {
            "observation_id": observation.observation_id,
            "caller_id": observation.caller_id,
            "package_id": observation.package_id,
            "checkpoint_seq": observation.checkpoint_seq,
            "ptb_input_digest": observation.ptb_input_digest,
            "patch_control_digest": observation.patch_control_digest,
            "endpoint": endpoint,
            "control_kind": control_kind.value,
            "invariant_yt_c_max": invariant_value,
            "invariant_holds": invariant_holds,
            "reservoir_drawdown": drawdown,
            "extracted_usd": float(observation.extracted_usd),
            "reservoir_violations": reservoir_violations,
            "reservoir_accounting_holds": reservoir_accounting_holds,
            "conserved": conserved,
            "reason": (
                "conserved"
                if conserved
                else (
                    "p_invariant_violated_yt_c_positive"
                    if not invariant_holds
                    else "reservoir_accounting_violated"
                )
            ),
            "mainnet_touched": False,
        }

    def compare_control(
        self,
        unpatched_verdict: Mapping[str, Any],
        patched_verdict: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """Metamorphic control comparison: unpatched :9002 vs patched :9006."""
        if unpatched_verdict.get("control_kind") != EconomicControlKind.UNPATCHED_9002.value:
            raise ValueError("compare_control requires an unpatched_9002 verdict first")
        if patched_verdict.get("control_kind") != EconomicControlKind.PATCHED_CONTROL_9006.value:
            raise ValueError("compare_control requires a patched_control_9006 verdict second")
        if unpatched_verdict.get("observation_id") != patched_verdict.get("observation_id"):
            raise ValueError("compare_control requires verdicts for the same observation_id")
        # PKG162-NOGO-HARDENING (4): bind the metamorphic comparison to the
        # FULL observation identity -- caller, audited package, checkpoint, PTB
        # input digest and patched-control digest must all match, so an
        # alice-vs-bob pair sharing an observation_id can never be compared.
        for binding_field in (
            "caller_id",
            "package_id",
            "checkpoint_seq",
            "ptb_input_digest",
            "patch_control_digest",
        ):
            if unpatched_verdict.get(binding_field) != patched_verdict.get(binding_field):
                raise ValueError(
                    "compare_control requires identical observation binding: "
                    f"{binding_field} differs between the unpatched and the "
                    f"patched-control verdict ({unpatched_verdict.get(binding_field)!r} "
                    f"vs {patched_verdict.get(binding_field)!r})"
                )
        u_conserved = bool(unpatched_verdict.get("conserved"))
        p_conserved = bool(patched_verdict.get("conserved"))
        if not p_conserved:
            outcome = "systemic_violation_control_not_conserved"
        elif not u_conserved:
            outcome = "anomaly_reproduced_on_unpatched_only"
        else:
            outcome = "conserved_on_both_forks"
        return {
            "observation_id": unpatched_verdict.get("observation_id"),
            "caller_id": unpatched_verdict.get("caller_id"),
            "unpatched_conserved": u_conserved,
            "patched_control_conserved": p_conserved,
            "divergence_on_unpatched_only": (not u_conserved) and p_conserved,
            "outcome": outcome,
            "mainnet_touched": False,
        }


# ---------------------------------------------------------------------------
# PKG162-ERSIN5: persistent verified reward -> control assignment -> Movy hook
# ---------------------------------------------------------------------------
# This is an explicit adapter, not an autonomous producer. It runs only when a
# caller supplies the live target and canonical Jetson artifacts. SQLite writes
# remain owned by scripts.ops.shadow_control_channel_bridge; this module
# materializes the adapter JSON and verifies the bridge readback. No reward,
# prior, target, package, checkpoint, selector or seed is invented here.
CONTROL_ASSIGNMENT_SCHEMA_VERSION = "pkg162_ersin5_control_assignment_v1"


def _control_positive_int(value: Any, field_name: str) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError(f"{field_name} must be a positive integer")
    return value


def _control_hex_digest(value: Any, field_name: str, *, strip_0x: bool = True) -> str:
    text = str(value or "").strip().lower()
    if strip_0x and text.startswith("0x"):
        text = text[2:]
    if len(text) != 64 or any(ch not in "0123456789abcdef" for ch in text):
        raise ValueError(f"{field_name} must be a 64-character hexadecimal digest")
    return text


def _control_selectors(value: Any, field_name: str, *, required: bool = False) -> List[str]:
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list")
    result: List[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise ValueError(f"{field_name} entries must be strings")
        item = raw.strip()
        if not item or len(item) > 512 or any(ch.isspace() for ch in item):
            raise ValueError(f"{field_name} contains an invalid selector")
        if item not in result:
            result.append(item)
    if required and not result:
        raise ValueError(f"{field_name} must contain at least one live selector")
    if len(result) > 128:
        raise ValueError(f"{field_name} exceeds 128 selectors")
    return result


def _current_generation_reward_records(
    bandit: "EventResetUcbBandit", arm_id: str
) -> Tuple["EventResetArmStats", List[Tuple[str, Mapping[str, Any]]]]:
    """Return only verified commits from the arm's CURRENT digest generation.

    Retention-scaled UCB history and old committed assignments deliberately stay
    out of the control score. This prevents an old package generation from
    steering a new Movy assignment.
    """
    if arm_id not in bandit.arms:
        raise ValueError(f"live arm {arm_id!r} is absent from persistent bandit state")
    stats = bandit.arms[arm_id]
    digest = str(stats.package_digest or "").strip()
    if not digest:
        raise ValueError(f"arm {arm_id!r} has no persistent package-generation binding")
    records = sorted(
        (
            (assignment_id, record)
            for assignment_id, record in bandit.committed_assignments.items()
            if record.get("arm_id") == arm_id
            and record.get("status") == "committed"
            and record.get("outcome_verified") is True
            and str(record.get("package_digest") or "") == digest
        ),
        key=lambda item: item[0],
    )
    if not records or not any(float(record["reward"]) > 0.0 for _, record in records):
        raise ValueError(
            f"arm {arm_id!r} has no positive verified reward in current generation {digest!r}"
        )
    # The Thompson counters are reset on a digest change. Equality therefore
    # detects inconsistent state and proves that no older generation leaked in.
    if int(stats.verified_pulls) != len(records):
        raise ValueError(
            f"arm {arm_id!r} verified_pulls does not match its current-generation commit ledger"
        )
    total_reward = sum(float(record["reward"]) for _, record in records)
    if not math.isclose(float(stats.thompson_alpha), total_reward, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError(f"arm {arm_id!r} current reward total does not match Thompson alpha")
    if not math.isclose(
        float(stats.thompson_beta), len(records) - total_reward, rel_tol=0.0, abs_tol=1e-12
    ):
        raise ValueError(f"arm {arm_id!r} current pull count does not match Thompson beta")
    return stats, records


def _load_jetson_control_anchor(
    canonical_export: os.PathLike,
    jetson_arrow: os.PathLike,
    delivery_receipt: os.PathLike,
) -> Dict[str, Any]:
    """Verify canonical Arrow, delivered Arrow and receipt as ONE generation."""
    from scripts.ops.run_jetson_cuda_leontief_worker import read_canonical_leontief_generation
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    canonical_path = Path(canonical_export)
    jetson_path = Path(jetson_arrow)
    receipt_path = Path(delivery_receipt)
    canonical = read_canonical_leontief_generation(canonical_path)
    delivered = read_canonical_leontief_generation(jetson_path)
    identity_fields = ("snapshot_sha256", "checkpoint_seq", "generation_id")
    if any(canonical[field] != delivered[field] for field in identity_fields):
        raise ValueError("Jetson/canonical generation mismatch")
    try:
        receipt_raw = receipt_path.read_bytes()
        receipt = json.loads(receipt_raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"unreadable Jetson delivery receipt: {exc}") from exc
    if not isinstance(receipt, dict):
        raise ValueError("Jetson delivery receipt must be an object")
    if (
        receipt.get("schema_version") != "pkg157-jetson-delivery-receipt-v2"
        or receipt.get("canonical_generation_bound") is not True
    ):
        raise ValueError("Jetson receipt is not canonical-generation-bound")
    for field in identity_fields:
        if receipt.get(field) != canonical[field]:
            raise ValueError(f"Jetson receipt {field} does not match the canonical anchor")
    canonical_sha = str(canonical["canonical_export_sha256"])
    if str(receipt.get("canonical_export_sha256") or "").lower() != canonical_sha:
        raise ValueError("Jetson receipt canonical export SHA-256 mismatch")
    jetson_raw = jetson_path.read_bytes()
    jetson_sha = hashlib.sha256(jetson_raw).hexdigest()
    if str(receipt.get("arrow_sha256") or "").lower() != jetson_sha:
        raise ValueError("Jetson receipt arrow SHA-256 mismatch")
    try:
        table = pa_ipc.open_file(pa.BufferReader(jetson_raw)).read_all()
    except Exception as exc:
        raise ValueError(f"delivered Jetson artifact is not Arrow IPC file v2: {exc}") from exc
    metadata = table.schema.metadata or {}
    if metadata.get(b"canonical_generation_bound", b"").strip().lower() != b"true":
        raise ValueError("delivered Jetson Arrow lacks canonical_generation_bound=true")
    try:
        bound_canonical_sha = metadata[b"canonical_export_sha256"].decode("ascii").strip().lower()
    except (KeyError, UnicodeDecodeError) as exc:
        raise ValueError("delivered Jetson Arrow lacks canonical export provenance") from exc
    if bound_canonical_sha != canonical_sha:
        raise ValueError("delivered Jetson Arrow is bound to different canonical bytes")
    rows = table.select(["move_package_digest", "module_fn", "checkpoint_seq"]).to_pylist()
    if not rows:
        raise ValueError("delivered Jetson Arrow contains no live target rows")
    return {
        "canonical": canonical,
        "rows": rows,
        "jetson_arrow_sha256": jetson_sha,
        "delivery_receipt_sha256": hashlib.sha256(receipt_raw).hexdigest(),
    }


def build_persistent_reward_control_assignment(
    state_path: os.PathLike,
    target: Mapping[str, Any],
    *,
    canonical_export: os.PathLike,
    jetson_arrow: os.PathLike,
    delivery_receipt: os.PathLike,
) -> Dict[str, Any]:
    """Build one fail-closed Movy assignment from persistent REAL rewards only.

    ``target`` is live input, not a defaults catalog. Required fields are
    arm_id, target_name, checkpoint, package_digest, privilege_functions,
    include_functions and updated_at_ms. Every selector must occur in the
    delivered Jetson rows for the same target package/checkpoint. Optional
    magic_numbers are passed through only with their source SHA-256; no seed is
    synthesized from a reward.
    """
    if not isinstance(target, Mapping):
        raise ValueError("target must be a live target mapping")
    arm_id = str(target.get("arm_id") or "").strip()
    target_name = str(target.get("target_name") or "").strip()
    if not arm_id or len(arm_id) > 256 or any(ch in arm_id for ch in "/\\"):
        raise ValueError("arm_id must be a non-empty live arm identifier")
    allowed_target_chars = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")
    if (
        not target_name
        or target_name in {".", ".."}
        or len(target_name) > 256
        or any(ch not in allowed_target_chars for ch in target_name)
    ):
        raise ValueError("target_name must be a safe non-empty live target identifier")
    checkpoint = _control_positive_int(target.get("checkpoint"), "checkpoint")
    package_digest = _control_hex_digest(target.get("package_digest"), "package_digest")
    privilege = _control_selectors(target.get("privilege_functions"), "privilege_functions", required=True)
    include_functions = _control_selectors(target.get("include_functions"), "include_functions", required=True)
    include_modules = _control_selectors(target.get("include_modules", []), "include_modules")
    updated_at_ms = _control_positive_int(target.get("updated_at_ms"), "updated_at_ms")

    anchor = _load_jetson_control_anchor(canonical_export, jetson_arrow, delivery_receipt)
    canonical = anchor["canonical"]
    if checkpoint != int(canonical["checkpoint_seq"]):
        raise ValueError("target checkpoint does not match the canonical Jetson generation")
    package_rows = [
        row
        for row in anchor["rows"]
        if _control_hex_digest(row.get("move_package_digest"), "Jetson move_package_digest") == package_digest
        and type(row.get("checkpoint_seq")) is int
        and row["checkpoint_seq"] == checkpoint
    ]
    if not package_rows:
        raise ValueError("target package/checkpoint is absent from the delivered Jetson generation")
    module_functions = {str(row.get("module_fn") or "").strip().lower() for row in package_rows}

    def selector_anchored(selector: str) -> bool:
        normalized = selector.strip().lower()
        if "/" in normalized and normalized.rsplit("/", 1)[1].isdigit():
            normalized = normalized.rsplit("/", 1)[0]
        if normalized.startswith("0x") and "::" in normalized:
            explicit_package = _control_hex_digest(normalized.split("::", 1)[0], "selector package")
            if explicit_package != package_digest:
                return False
        return any(
            normalized == module_fn or normalized.endswith("::" + module_fn)
            for module_fn in module_functions
            if module_fn
        )

    for selector in [*privilege, *include_functions]:
        if not selector_anchored(selector):
            raise ValueError(f"selector {selector!r} is not anchored to the target Jetson package row")
    anchored_modules = {
        module_fn.split("::")[-2]
        for module_fn in module_functions
        if "::" in module_fn
    }
    for module in include_modules:
        if module.lower() not in anchored_modules:
            raise ValueError(f"include module {module!r} is not anchored to the target Jetson package row")

    bandit = EventResetUcbBandit(state_path=state_path)
    stats, records = _current_generation_reward_records(bandit, arm_id)
    current_pulls = len(records)
    current_reward = sum(float(record["reward"]) for _, record in records)
    total_current_pulls = 0
    for other_arm, other_stats in bandit.arms.items():
        other_digest = str(other_stats.package_digest or "")
        total_current_pulls += sum(
            1
            for record in bandit.committed_assignments.values()
            if record.get("arm_id") == other_arm
            and record.get("status") == "committed"
            and record.get("outcome_verified") is True
            and other_digest
            and str(record.get("package_digest") or "") == other_digest
        )
    exploration = bandit.exploration_c * math.sqrt(
        math.log(max(1, total_current_pulls)) / current_pulls
    )
    unclamped_score = current_reward / current_pulls + exploration
    ucb1_score = min(10.0, max(0.1, unclamped_score))

    magic_numbers = target.get("magic_numbers", [])
    def valid_magic_number(value: Any) -> bool:
        if not isinstance(value, str):
            return False
        text = value.strip()
        if not text or len(text) > 256 or any(ch.isspace() for ch in text):
            return False
        if text.isdigit():
            return True
        return text.lower().startswith("0x") and len(text) > 2 and all(
            ch in "0123456789abcdefABCDEF" for ch in text[2:]
        )
    if not isinstance(magic_numbers, list) or any(
        not valid_magic_number(value)
        for value in magic_numbers
    ):
        raise ValueError("magic_numbers must be decimal or 0x-prefixed hexadecimal scalar strings")
    magic_numbers = [value.strip() for value in magic_numbers]
    seed_source_sha256 = ""
    if magic_numbers:
        seed_source_sha256 = _control_hex_digest(target.get("seed_source_sha256"), "seed_source_sha256")
        seed_source_path = Path(str(target.get("seed_source_path") or ""))
        if seed_source_path.is_symlink() or not seed_source_path.is_file():
            raise ValueError("magic_numbers require a regular seed_source_path artifact")
        actual_seed_sha256 = hashlib.sha256(seed_source_path.read_bytes()).hexdigest()
        if actual_seed_sha256 != seed_source_sha256:
            raise ValueError("seed_source_sha256 does not match the seed_source_path bytes")

    # PKG163-R2 (#28): the reward generation must be bound to the LIVE target
    # package. Otherwise the document could pair target B with reward
    # generation A. Both digests are normalized to 64-char hex.
    arm_package_digest = _control_hex_digest(stats.package_digest, "arm package_digest")
    if arm_package_digest != package_digest:
        raise ValueError(
            "reward generation is not bound to the live target package: arm "
            f"{arm_id!r} carries generation digest {arm_package_digest!r} but the "
            f"live target package digest is {package_digest!r}"
        )

    pyth_status = str(target.get("pyth_feed_status") or "UNAVAILABLE").strip().upper()
    pyth_freshness = target.get("pyth_freshness_epoch_ms", 0)
    pyth_vaa_verified = target.get("pyth_vaa_verified", False)
    pyth_feed_ids = target.get("pyth_feed_ids", [])
    doc: Dict[str, Any] = {
        "schema_version": "shadow-movy-ipc-v1",
        "control_assignment_schema_version": CONTROL_ASSIGNMENT_SCHEMA_VERSION,
        "control_channel": "ipc_movy_control",
        "target_name": target_name,
        "arm_id": arm_id,
        "checkpoint": checkpoint,
        "strict_checkpoint": True,
        "package_digest": package_digest,
        "generation_id": canonical["generation_id"],
        "snapshot_sha256": canonical["snapshot_sha256"],
        "canonical_export_sha256": canonical["canonical_export_sha256"],
        "jetson_arrow_sha256": anchor["jetson_arrow_sha256"],
        "delivery_receipt_sha256": anchor["delivery_receipt_sha256"],
        "privilege_functions": privilege,
        "priority_functions": list(privilege),
        "include_modules": include_modules,
        "include_functions": include_functions,
        "ucb1_score": ucb1_score,
        "cognee_penalty": 0.0,
        "elite_bonus": 0.0,
        "magic_numbers": magic_numbers,
        "pyth_feed_status": pyth_status,
        "pyth_freshness_epoch_ms": pyth_freshness,
        "pyth_vaa_verified": pyth_vaa_verified,
        "pyth_feed_ids": pyth_feed_ids,
        "pyth_feed_telemetry": {
            "status": pyth_status,
            "freshness_epoch_ms": pyth_freshness,
            "vaa_verified": pyth_vaa_verified,
        },
        "mutation_policy_bcs_hex": target.get("mutation_policy_bcs_hex"),
        "updated_at_ms": updated_at_ms,
        "reward_assignment": {
            "arm_package_digest": stats.package_digest,
            "committed_assignment_ids": [assignment_id for assignment_id, _ in records],
            "current_generation_pulls": current_pulls,
            "current_generation_total_reward": current_reward,
            "persistent_raw_pulls": int(stats.raw_pulls),
            "persistent_pulls": float(stats.pulls),
            "persistent_total_reward": float(stats.total_reward),
            "policy_ucb_score_unclamped": unclamped_score,
            "uses_e1_prior": False,
            "uses_retained_prior_generations": False,
        },
    }
    if seed_source_sha256:
        doc["seed_source_sha256"] = seed_source_sha256
    fingerprint_payload = {key: value for key, value in doc.items() if key != "updated_at_ms"}
    assignment_id = "pkg162-control-" + hashlib.sha256(
        json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    doc["assignment_id"] = assignment_id
    return doc


def publish_persistent_reward_control_assignment(
    state_path: os.PathLike,
    ipc_dir: os.PathLike,
    target: Mapping[str, Any],
    *,
    canonical_export: os.PathLike,
    jetson_arrow: os.PathLike,
    delivery_receipt: os.PathLike,
) -> Dict[str, Any]:
    """Materialize one assignment, invoke the sole bridge writer and read back.

    The operation is retry-safe: identical state/live inputs produce the same
    assignment ID and no document rewrite. A changed assignment requires a
    strictly newer source ``updated_at_ms``; stale or divergent equal-timestamp
    writes are refused BEFORE either the document or SQLite is touched.
    """
    from scripts.ops import shadow_control_channel_bridge as bridge
    import sqlite3

    doc = build_persistent_reward_control_assignment(
        state_path,
        target,
        canonical_export=canonical_export,
        jetson_arrow=jetson_arrow,
        delivery_receipt=delivery_receipt,
    )
    root = Path(ipc_dir)
    target_path = root / f"movy_control_{doc['target_name']}.json"
    # Run the existing bridge validator before any filesystem/DB mutation.
    bridge.control_from_document(target_path, dict(doc))
    bus_path = root / bridge.BUS_FILENAME

    def read_published_row():
        if not bus_path.is_file():
            return None
        uri = "file:" + str(bus_path.resolve()).replace("\\", "/").replace("?", "%3f") + "?mode=ro"
        con = sqlite3.connect(uri, uri=True, timeout=5.0)
        try:
            con.execute("PRAGMA query_only=ON")
            tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "ipc_movy_control" not in tables:
                return None
            return con.execute(
                """SELECT checkpoint, package_digest, privilege_fns_csv,
                          include_modules_csv, include_functions_csv, updated_at_ms
                   FROM ipc_movy_control WHERE target_name = ?""",
                (doc["target_name"],),
            ).fetchone()
        finally:
            con.close()

    expected_sets = (
        set(doc["privilege_functions"]),
        set(doc["include_modules"]),
        set(doc["include_functions"]),
    )
    root.mkdir(parents=True, exist_ok=True)
    # PKG163-R2 (#43): serialize the read/version-check/publish per target so
    # two publishers can never both pass the old state and let the older one
    # overwrite last. The lock is per target_name.
    publish_lock_path = root / ("." + doc["target_name"] + ".publish.lock")
    publish_lock = _acquire_file_lock(publish_lock_path, timeout_s=30.0)
    try:
        previous_row = read_published_row()
        if previous_row is not None:
            database_updated = _control_positive_int(previous_row[5], "database updated_at_ms")
            database_sets = tuple(
                {part for part in str(value).split(",") if part} for value in previous_row[2:5]
            )
            if int(doc["updated_at_ms"]) < database_updated:
                raise ValueError("stale control assignment fenced by newer database generation")
            if int(doc["updated_at_ms"]) == database_updated and (
                int(previous_row[0]) != int(doc["checkpoint"])
                or str(previous_row[1]) != str(doc["package_digest"])
                or database_sets != expected_sets
            ):
                raise ValueError("divergent control assignment fenced by database generation")
        existing: Optional[Dict[str, Any]] = None
        if target_path.exists():
            if target_path.is_symlink() or not target_path.is_file():
                raise ValueError(f"control destination is not a regular file: {target_path}")
            try:
                loaded = json.loads(target_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"existing control document is unreadable: {exc}") from exc
            if not isinstance(loaded, dict):
                raise ValueError("existing control document must be an object")
            existing = loaded
            previous_updated = _control_positive_int(existing.get("updated_at_ms"), "existing updated_at_ms")
            if int(doc["updated_at_ms"]) < previous_updated:
                raise ValueError("stale control assignment fenced by existing updated_at_ms")
            if int(doc["updated_at_ms"]) == previous_updated:
                # COGNITIVE-IPC-EFFECT-R1: additive overlay fields are not
                # native Leontief/UCB divergence. Compare only the native
                # document, then retain the exact already published overlay
                # on an identical retry instead of deleting or rejecting it.
                existing_native = {
                    key: value for key, value in existing.items()
                    if key not in bridge.COGNITIVE_OVERLAY_FIELDS
                }
                if existing_native != doc:
                    raise ValueError("divergent control assignment at the same timestamp fenced")
                doc = {
                    **doc,
                    **{
                        key: existing[key] for key in bridge.COGNITIVE_OVERLAY_FIELDS
                        if key in existing
                    },
                }

        document_changed = existing != doc
        if document_changed:
            temporary = target_path.with_name(f".{target_path.name}.tmp.{os.getpid()}")
            temporary.write_text(
                json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n",
                encoding="utf-8",
            )
            os.replace(temporary, target_path)
        bridge_receipt = bridge.run_once(root)

        row = read_published_row()
        if row is None:
            raise RuntimeError("control bridge readback is missing the assignment row")
        actual_sets = tuple({part for part in str(value).split(",") if part} for value in row[2:5])
        if (
            int(row[0]) != int(doc["checkpoint"])
            or str(row[1]) != str(doc["package_digest"])
            or actual_sets != expected_sets
            or int(row[5]) != int(doc["updated_at_ms"])
        ):
            raise RuntimeError(f"control bridge readback mismatch: {row!r}")
        readback_doc = json.loads(target_path.read_text(encoding="utf-8"))
        if readback_doc.get("assignment_id") != doc["assignment_id"]:
            raise RuntimeError("control document assignment identity changed during publication")

        current_reward = doc["reward_assignment"]["current_generation_total_reward"]
        current_pulls = doc["reward_assignment"]["current_generation_pulls"]
        return {
            "status": "PUBLISHED" if document_changed or bridge_receipt["control_rows_written"] else "DUPLICATE_READBACK",
            "assignment_id": doc["assignment_id"],
            "assignment": doc,
            "document_changed": document_changed,
            "bridge": bridge_receipt,
            "readback": {
                "target_name": doc["target_name"],
                "checkpoint": int(row[0]),
                "package_digest": row[1],
                "updated_at_ms": int(row[5]),
                "row_verified": True,
            },
            "persistent_reward_source": {
                "arm_id": doc["arm_id"],
                "current_generation_pulls": current_pulls,
                "current_generation_total_reward": current_reward,
                "state_mutated_by_publisher": False,
            },
            "movy_effect_contract": {
                "consumer": "movy-fuzz apply_cognition_control_json",
                "reload": "cycle_1_and_every_50_cycles",
                "expected_derived_score": max(100, math.floor(1000.0 * float(doc["ucb1_score"]) + 0.5)),
                "magic_numbers_passed_through": len(doc["magic_numbers"]),
                "process_respawn_required": False,
                "native_in_memory_effect_measured_by_this_function": False,
            },
            "E2": 0,
            "E3": 0,
            "full_loop_accepted": False,
        }
    finally:
        _release_file_lock(publish_lock, publish_lock_path)
