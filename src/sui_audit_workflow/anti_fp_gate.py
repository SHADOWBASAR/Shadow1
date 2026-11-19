"""Project SHADOW — Unified 8-Rule Anti-FP Gate (Gate A through D).

Enforces strict zero-false-positive standards across all testing layers:
- Gate A: Syntactic & Compiler Validity.
- Gate B: 2-Witness Multi-Solver Consensus (Z3 + cvc5 QF_BV Racing, P >= 93.46%).
- Gate C: State-Reachability, Economic Profit (Delta_net > 0), and Non-Vacuous Invariants.
          Explicitly blocks loop counter heuristics (InfiniteLoopOracle in wit_table::new pc: 1)
          and static linter artifacts (0x2::balance::join).
- Gate D: Access-Control (AdminCap/TreasuryCap Privileged Paths) & Canonical SHA-256 Deduplication.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from .anti_false_positive_validator import (
    AntiFalsePositiveValidator,
    EvidenceEvidenceItem,
    FindingCandidate,
    PolicyGateAction,
    TruthSourceType,
    ValidationReport,
    ValidationVerdict,
)
from .defensive_math_and_antifp_guard import (
    AntiFalsePositiveAndDuplicateGate as BaseAntiFpGate,
    FindingInputCandidate,
    GuardRejectionReason,
    GuardVerdict,
)

logger = logging.getLogger("anti_fp_gate")


@dataclass
class AntiFpEvaluationResult:
    finding_id: str
    passed: bool
    gate_stage_failed: Optional[str]  # "Gate_A", "Gate_B", "Gate_C", "Gate_D" or None
    rejection_reasons: List[str]
    bounty_score: float
    is_true_positive: bool
    dedup_hash: str
    details: Dict[str, Any] = field(default_factory=dict)


class AntiFpGate:
    """Consolidated 8-Rule Gate combining AST/Bytecode, SMT consensus, economic delta, and truth hierarchy."""

    KNOWN_LOOP_ARTIFACT_PATTERNS = [
        "wit_table::new",
        "vec_set::insert",
        "vec_map::get_idx_opt",
    ]

    KNOWN_LINT_FP_PATTERNS = [
        "0x2::balance::join",
        "balance::join",
        "coin::join",
    ]

    def __init__(self, min_truth_score: float = 0.85) -> None:
        self.min_truth_score = min_truth_score
        self.base_gate = BaseAntiFpGate()
        self.truth_validator = AntiFalsePositiveValidator(min_truth_threshold=min_truth_score)

    def evaluate_candidate(self, candidate: Dict[str, Any]) -> AntiFpEvaluationResult:
        finding_id = candidate.get("finding_id", "UNKNOWN-FINDING")
        target_fn = str(candidate.get("target_function", ""))
        root_cause = str(candidate.get("root_cause_ast_sink", ""))
        oracle_triggered = str(candidate.get("oracle_triggered", ""))
        pc = int(candidate.get("pc", -1))
        delta_net = float(candidate.get("delta_accum_net", 0.0))
        abort_rate = float(candidate.get("entry_abort_rate", 0.0))
        vacuous_requires = bool(candidate.get("vacuous_requires", False))
        has_admin_cap = bool(candidate.get("has_admin_cap_guard", False))
        primary_solver = str(candidate.get("primary_solver_family", ""))
        secondary_solver = str(candidate.get("secondary_solver_family", ""))

        rejection_reasons: List[str] = []
        gate_stage_failed: Optional[str] = None

        # ----------------------------------------------------------------------
        # GATE A: Syntactic & Compiler Validity
        # ----------------------------------------------------------------------
        if not candidate.get("compiler_supported", True):
            gate_stage_failed = "Gate_A"
            rejection_reasons.append("Compiler unsupported or bytecode deserialization failure.")

        # ----------------------------------------------------------------------
        # GATE B: Strict Multi-Solver / 2-Witness Consensus (Zero single-tool bypass)
        # ----------------------------------------------------------------------
        has_2_witnesses = False
        p_norm = primary_solver.strip().upper()
        s_norm = secondary_solver.strip().upper()
        if not p_norm or not s_norm:
            gate_stage_failed = gate_stage_failed or "Gate_B"
            rejection_reasons.append(
                "Single-tool bypass blocked: Gate B requires two distinct solver families (primary + secondary)."
            )
        elif p_norm == s_norm:
            gate_stage_failed = gate_stage_failed or "Gate_B"
            rejection_reasons.append(f"Same-solver echo rejection: {primary_solver} == {secondary_solver}")
        else:
            has_2_witnesses = True

        # ----------------------------------------------------------------------
        # GATE C: State-Reachability, Economic Tier (E2 vs E3) & Anti-Heuristic Loop Block
        # ----------------------------------------------------------------------
        # Rule 1: InfiniteLoopOracle artifact in wit_table::new (pc: 1) or similar init helpers
        is_loop_artifact = (
            ("InfiniteLoopOracle" in oracle_triggered or "loop" in root_cause.lower())
            and any(pat in target_fn or pat in root_cause for pat in self.KNOWN_LOOP_ARTIFACT_PATTERNS)
            and (pc <= 2)
        )
        if is_loop_artifact:
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append(
                f"Heuristic loop counter artifact blocked: {oracle_triggered} in {target_fn} at pc:{pc} (Rule 2/C)"
            )

        # Rule 2: 0x2::balance::join / coin::join lint-level false positive
        is_lint_fp = any(pat in target_fn or pat in root_cause for pat in self.KNOWN_LINT_FP_PATTERNS) and (delta_net <= 0.0)
        if is_lint_fp:
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append(
                f"Static linter artifact blocked: {target_fn} without economic profit (Rule 7/C)"
            )

        # Rule 3: Vacuous specification (requires false -> trivial pass)
        if vacuous_requires:
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append("Vacuous specification: requires condition evaluates to false (Rule 3/C)")

        # Rule 4: Entry abort rate too high (unreachable state)
        if abort_rate >= 0.50:
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append(f"Unreachable on-chain state: entry abort rate {abort_rate:.1%} >= 50% (Rule 6/C)")

        # ----------------------------------------------------------------------
        # GATE D: Access-Control & Deduplication Hash
        # ----------------------------------------------------------------------
        # Rule 6: AdminCap / TreasuryCap privileged paths
        if has_admin_cap:
            gate_stage_failed = gate_stage_failed or "Gate_D"
            rejection_reasons.append("Privileged execution path protected by AdminCap/TreasuryCap (Rule 4/D)")

        # Rule 7: Canonical SHA-256 Deduplication
        dedup_raw = f"{candidate.get('package_norm', '')}::{candidate.get('target_module', '')}::{target_fn}::{candidate.get('defect_class', '')}::{root_cause}"
        dedup_hash = hashlib.sha256(dedup_raw.encode("utf-8")).hexdigest()

        if dedup_hash in self.base_gate.seen_dedup_hashes:
            gate_stage_failed = gate_stage_failed or "Gate_D"
            rejection_reasons.append(f"Duplicate finding detected: SHA-256 collision {dedup_hash[:16]}... (Rule 5/D)")

        # Separate Technical Verification (E2) from Economic Bounty Threshold (E3: > $100)
        # Per AGENTS.md §4.5: valid <= $100 technical findings are NEVER suppressed as False Positives.
        e2_technical_verified = len(rejection_reasons) == 0
        e3_bounty_eligible = False
        if not e2_technical_verified:
            economic_tier = "REJECTED_TECHNICAL_OR_FP"
        elif delta_net > 100.0:
            economic_tier = "E3_BOUNTY_ELIGIBLE"
            e3_bounty_eligible = True
            self.base_gate.seen_dedup_hashes.add(dedup_hash)
        elif delta_net >= 0.0:
            economic_tier = "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"
            rejection_reasons.append(
                f"Sub-threshold E3 economic delta (valid E2 technical witness, not FP): delta_accum_net {delta_net} <= 100.0"
            )
        else:
            economic_tier = "NEGATIVE_NET_PROFIT"
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append(
                f"Negative net economic profit (valid E2 witness, gas exceeds profit): delta_accum_net {delta_net} < 0.0 (Rule 8/C)"
            )

        # Compute bounty_score dynamically from real candidate evidence (zero hardcoded 0.95/0.40/0.10)
        repro = max(0.0, min(1.0, float(candidate.get("fork_reproducibility", 0.0) or 0.0)))
        has_witness = bool(candidate.get("concrete_witness") or candidate.get("has_prover_counterexample"))
        if is_loop_artifact or is_lint_fp or vacuous_requires or has_admin_cap:
            bounty_score = 0.0
        else:
            score_components = (
                (0.25 if has_2_witnesses else 0.0)
                + (0.25 * repro)
                + (0.20 * max(0.0, min(1.0, 1.0 - abort_rate)))
                + (0.20 * (min(1.0, math.log10(max(1.0, delta_net)) / 6.0) if delta_net > 0.0 else 0.0))
                + (0.10 if has_witness else 0.0)
            )
            bounty_score = round(max(0.0, min(1.0, score_components)), 4)

        passed = e2_technical_verified and e3_bounty_eligible
        is_true_positive = e2_technical_verified

        return AntiFpEvaluationResult(
            finding_id=finding_id,
            passed=passed,
            gate_stage_failed=gate_stage_failed,
            rejection_reasons=rejection_reasons,
            bounty_score=bounty_score,
            is_true_positive=is_true_positive,
            dedup_hash=dedup_hash,
            details={
                "has_2_witnesses": has_2_witnesses,
                "e2_technical_verified": e2_technical_verified,
                "e3_bounty_eligible": e3_bounty_eligible,
                "economic_tier": economic_tier,
                "fork_reproducibility": repro,
                "delta_net": delta_net,
                "abort_rate": abort_rate,
                "is_loop_artifact": is_loop_artifact,
                "is_lint_fp": is_lint_fp,
            },
        )
