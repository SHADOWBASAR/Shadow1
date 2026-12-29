"""PKG-162 Item 2/3 (Coordinator-confirmed 2026-12-29): Observation -> Ranker bridge.

Closes the missing link between `ipc_framework_observations` rows (framework_id,
written by Rust, strictly validated by shadow_control_channel_bridge.
read_framework_observations) and the UCB1 bandit arms in sui_audit_workflow.
scheduler. Fail-closed everywhere: unknown framework ids, missing movy subtool
provenance, arms absent from the live orchestrator pool, and observations from an
older package generation/digest NEVER earn a reward or reset anything.

Design/test handoff only — the productive integration hunks belong to the active
writers of scheduler.py / sync_unified_multi_graph.py (Coordinator decision
2026-12-29). No productive ranker activation before review.
E2=0/E3=0/full_loop_accepted=false."""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Optional, Set, Tuple

from .scheduler import ToolArm, Ucb1Bandit


class RankerApplyStatus(str, enum.Enum):
    APPLIED = "APPLIED"
    DUPLICATE_IGNORED = "DUPLICATE_IGNORED"
    UNRESOLVED_MOVY_SUBTOOL = "UNRESOLVED_MOVY_SUBTOOL"
    UNKNOWN_FRAMEWORK_ID = "UNKNOWN_FRAMEWORK_ID"
    NO_POOL_ARM = "NO_POOL_ARM"
    LATE_GENERATION_IGNORED = "LATE_GENERATION_IGNORED"
    CALIBRATION_ONLY_NO_REWARD = "CALIBRATION_ONLY_NO_REWARD"
    INVALID_OBSERVATION = "INVALID_OBSERVATION"


@dataclass
class RankerApplyResult:
    status: RankerApplyStatus
    arm: Optional[ToolArm]
    reward: float
    key: Tuple[str, str, str, int]
    reason: str = ""


# Canonical framework_id -> ToolArm mapping (Coordinator-confirmed contract).
# "movy" is deliberately absent: it needs real subtool provenance (fuzz vs
# concolic) — never guess.
FRAMEWORK_ID_TO_TOOL_ARM: Dict[str, ToolArm] = {
    "sui-prover": ToolArm.SUI_MOVE_PROVER,
    "sui_prover": ToolArm.SUI_MOVE_PROVER,
    "suiprover": ToolArm.SUI_MOVE_PROVER,
    "z3": ToolArm.Z3_CVC5_SMT,
    "cvc5": ToolArm.Z3_CVC5_SMT,
    "bitwuzla": ToolArm.Z3_CVC5_SMT,
    "revela": ToolArm.REVELA_DECOMPILER,
    "skry": ToolArm.SKRY_TREESITTER_CPG,
    "parallax": ToolArm.PARALLAX_FORK_REPLAY,
    "certora": ToolArm.CERTORA_CVLM,
    "cvlm": ToolArm.CERTORA_CVLM,
    "sui-edss": ToolArm.SUI_EDSS_SENSOR,
    "edss": ToolArm.SUI_EDSS_SENSOR,
}

# Known frameworks that have NO arm in the Python bandit pool (honest explicit
# verdict instead of a silent drop or a dishonest alias).
KNOWN_NO_POOL_ARM_FRAMEWORKS: frozenset = frozenset(
    {"knowdit", "movescanner", "belobog", "boogie"}
)

# Movy subtool provenance -> arm (only from REAL observation/subcommand
# provenance supplied by the caller; absent provenance stays unresolved).
MOVY_SUBTOOL_TO_ARM: Dict[str, ToolArm] = {
    "fuzz": ToolArm.MOVY_FUZZER,
    "fuzz-one": ToolArm.MOVY_FUZZER,
    "concolic": ToolArm.MOVY_CONCOLIC,
    "replay-seed": ToolArm.MOVY_CONCOLIC,
    "trace-tx": ToolArm.MOVY_CONCOLIC,
}

VALID_OBSERVATION_REWARD_CLASSES: frozenset = frozenset(
    {
        "CLASS2_COVERAGE",
        "CLASS3_REFUTED",
        "TIMEOUT",
        "ERROR",
        "UNPROVEN",
        "CALIBRATION_ONLY",
    }
)


def reward_key(
    framework_id: str,
    target_slug: str,
    package_digest: Optional[str] = None,
    generation: Optional[int] = None,
) -> Tuple[str, str, str, int]:
    """Identity-separated reward key (Item 3): framework + target + digest + generation."""
    return (
        str(framework_id),
        str(target_slug),
        str(package_digest or ""),
        int(generation or 0),
    )


def _class2_coverage_reward(observed_delta: float) -> float:
    """Rust Class-2 policy mirror: [0.10, 0.25] strictly by net-new coverage delta."""
    delta = max(0.0, float(observed_delta))
    return round(0.10 + 0.15 * min(1.0, delta / 64.0), 6)


def apply_observation_reward(
    bandit: Ucb1Bandit,
    observation: Dict[str, Any],
    *,
    pool_arms: Optional[Iterable[Any]] = None,
    current_generation: Optional[int] = None,
    current_package_digest: Optional[str] = None,
    seen_keys: Optional[Set[Tuple[str, str, str, int]]] = None,
    movy_subtool: Optional[str] = None,
) -> RankerApplyResult:
    """Apply one validated framework observation to the UCB1 bandit, fail-closed.

    Contract (Coordinator-confirmed 2026-12-29):
    - Unknown framework ids and movy without real subtool provenance NEVER reward
      (explicit verdicts, no guessing, no silent drop).
    - Arms must exist in the live orchestrator pool (`pool_arms`) — a reward for an
      arm the pool does not run is refused (NO_POOL_ARM).
    - Observations from an older generation or a stale package digest are ignored
      (LATE_GENERATION_IGNORED): late V1 never rewards or resets V2 state.
    - CALIBRATION_ONLY never rewards and never records a production pull.
    - CLASS3_REFUTED is idempotent per reward key (seen_keys).
    - TIMEOUT/ERROR/UNPROVEN record an honest 0.0-reward pull (process cost),
      never an unauthorized positive reward.
    """
    if not isinstance(observation, dict):
        return RankerApplyResult(RankerApplyStatus.INVALID_OBSERVATION, None, 0.0, ("", "", "", 0), "observation_not_dict")
    framework_id = str(observation.get("framework_id") or "").strip().lower()
    target_slug = str(observation.get("target_slug") or "").strip()
    reward_class = str(observation.get("reward_class") or "").strip()
    delta = observation.get("observed_delta")
    if (
        not framework_id
        or not target_slug
        or reward_class not in VALID_OBSERVATION_REWARD_CLASSES
        or isinstance(delta, bool)
        or not isinstance(delta, (int, float))
        or not math.isfinite(float(delta))
        or float(delta) < 0.0
    ):
        return RankerApplyResult(
            RankerApplyStatus.INVALID_OBSERVATION,
            None,
            0.0,
            ("", "", "", 0),
            f"invalid_fields id={framework_id!r} class={reward_class!r}",
        )

    obs_generation = observation.get("generation")
    obs_digest = str(observation.get("package_digest") or "")
    key = reward_key(
        framework_id,
        target_slug,
        obs_digest or None,
        obs_generation if isinstance(obs_generation, int) and not isinstance(obs_generation, bool) else None,
    )

    # Item 3: identity/generation separation — late V1 never rewards V2.
    if (
        isinstance(current_generation, int)
        and isinstance(obs_generation, int)
        and not isinstance(obs_generation, bool)
        and obs_generation < current_generation
    ):
        return RankerApplyResult(
            RankerApplyStatus.LATE_GENERATION_IGNORED, None, 0.0, key,
            f"obs_generation={obs_generation} < current={current_generation}",
        )
    if (
        current_package_digest
        and obs_digest
        and str(current_package_digest) != obs_digest
    ):
        return RankerApplyResult(
            RankerApplyStatus.LATE_GENERATION_IGNORED, None, 0.0, key,
            f"obs_digest != current_package_digest",
        )

    if reward_class == "CALIBRATION_ONLY":
        return RankerApplyResult(
            RankerApplyStatus.CALIBRATION_ONLY_NO_REWARD, None, 0.0, key,
            "calibration must never reward or pollute production arms",
        )

    # Resolve the arm, fail-closed.
    arm: Optional[ToolArm]
    if framework_id == "movy":
        subtool = str(movy_subtool or "").strip().lower()
        arm = MOVY_SUBTOOL_TO_ARM.get(subtool)
        if arm is None:
            return RankerApplyResult(
                RankerApplyStatus.UNRESOLVED_MOVY_SUBTOOL, None, 0.0, key,
                f"movy needs real subtool provenance, got {subtool!r}",
            )
    elif framework_id in FRAMEWORK_ID_TO_TOOL_ARM:
        arm = FRAMEWORK_ID_TO_TOOL_ARM[framework_id]
    elif framework_id in KNOWN_NO_POOL_ARM_FRAMEWORKS:
        return RankerApplyResult(
            RankerApplyStatus.NO_POOL_ARM, None, 0.0, key,
            f"framework {framework_id!r} has no arm in the bandit pool",
        )
    else:
        return RankerApplyResult(
            RankerApplyStatus.UNKNOWN_FRAMEWORK_ID, None, 0.0, key,
            f"unmapped framework_id {framework_id!r}",
        )

    # The reward arm must actually run in the orchestrator pool.
    if pool_arms is not None:
        pool = {str(getattr(a, "value", a)) for a in pool_arms}
        if str(arm.value) not in pool:
            return RankerApplyResult(
                RankerApplyStatus.NO_POOL_ARM, arm, 0.0, key,
                f"arm {arm.value!r} is not in the live orchestrator pool",
            )

    # Idempotency for one-time reward classes.
    if reward_class == "CLASS3_REFUTED" and seen_keys is not None:
        if key in seen_keys:
            return RankerApplyResult(
                RankerApplyStatus.DUPLICATE_IGNORED, arm, 0.0, key,
                "CLASS3_REFUTED already rewarded for this key",
            )

    if reward_class == "CLASS2_COVERAGE":
        reward = _class2_coverage_reward(float(delta))
    elif reward_class == "CLASS3_REFUTED":
        reward = 0.30
    else:  # TIMEOUT / ERROR / UNPROVEN
        reward = 0.0

    bandit.update_reward(arm, reward)
    if reward_class == "CLASS3_REFUTED" and seen_keys is not None:
        seen_keys.add(key)
    return RankerApplyResult(RankerApplyStatus.APPLIED, arm, reward, key)
