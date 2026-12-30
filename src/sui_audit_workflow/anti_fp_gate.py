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
    NonVacuityStatus,
    compute_artifact_digest_sha256,
    compute_canonical_finding_key_sha256,
    normalize_sha256_package_digest,
    verify_dual_solver_formula_sha256,
)
from .scheduler import CANONICAL_GATE_B_THRESHOLD, compute_two_witness_posterior

try:
    from research.quality_atlas.release_learning import CANONICAL_FRAMEWORK_PAIRINGS
except ImportError:
    CANONICAL_FRAMEWORK_PAIRINGS = {}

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
    canonical_finding_key: str = ""
    reward: float = 0.0
    should_record_pull: bool = False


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

    PRECISION_UTILITY_NAMES = (
        "string_tools",
        "ymd_from_unix_ms",
        "u64_to_string",
        "address_to_hexstring",
        "u64_to_hexstring",
        "_to_string",
        "_to_hexstring",
        "get_type_string",
        "get_position_key",
    )

    def __init__(self, min_truth_score: float = 0.85) -> None:
        self.min_truth_score = min_truth_score
        self.base_gate = BaseAntiFpGate()
        self.truth_validator = AntiFalsePositiveValidator(min_truth_threshold=min_truth_score)

    @staticmethod
    def check_not_vacuous(requires_spec_smt: Optional[str]) -> NonVacuityStatus:
        """Delegate tri-state non-vacuity check (CONFIRMED_NON_VACUOUS | VACUOUS | UNCHECKED)."""
        return BaseAntiFpGate.check_not_vacuous(requires_spec_smt)

    @staticmethod
    def compute_canonical_finding_key_sha256(
        defect_class: str,
        package_digest: str,
        property_id: str,
        target_function: str,
        target_module: str,
    ) -> str:
        """Compute cross-language RFC-8785 canonical finding key SHA-256 (Rust/Python parity)."""
        return compute_canonical_finding_key_sha256(
            defect_class=defect_class,
            package_digest=package_digest,
            property_id=property_id,
            target_function=target_function,
            target_module=target_module,
        )

    def evaluate_candidate(self, candidate: Dict[str, Any]) -> AntiFpEvaluationResult:
        finding_id = candidate.get("finding_id", "UNKNOWN-FINDING")
        target_fn = str(candidate.get("target_function", ""))
        root_cause = str(candidate.get("root_cause_ast_sink", ""))
        oracle_triggered = str(candidate.get("oracle_triggered", ""))
        pc = int(candidate.get("pc", -1))
        try:
            delta_net = float(candidate.get("delta_accum_net", 0.0))
            if not math.isfinite(delta_net):
                delta_net = float("-inf")
        except (TypeError, ValueError):
            delta_net = float("-inf")
        abort_rate = float(candidate.get("entry_abort_rate", 0.0))
        vacuous_requires = bool(candidate.get("vacuous_requires", False))
        has_admin_cap = bool(candidate.get("has_admin_cap_guard", False))
        primary_solver = str(candidate.get("primary_solver_family") or "")
        secondary_solver = str(candidate.get("secondary_solver_family") or "")

        rejection_reasons: List[str] = []
        gate_stage_failed: Optional[str] = None

        if not math.isfinite(delta_net):
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append("Non-finite economic delta (NaN or Inf): fails closed (Rule 8/C)")

        # Fail-closed solver timeout check (0.0 reward, no pull recorded, no negative cache poisoning)
        is_timeout = bool(
            candidate.get("is_timeout")
            or candidate.get("solver_timeout")
            or str(candidate.get("status", "")).upper() == "TIMEOUT"
            or str(candidate.get("primary_solver_status", "")).upper() == "TIMEOUT"
            or str(candidate.get("secondary_solver_status", "")).upper() == "TIMEOUT"
        )
        if is_timeout:
            gate_stage_failed = gate_stage_failed or "Gate_B"
            rejection_reasons.append("Solver timeout: fail-closed with 0.0 reward, no pull recorded, no negative cache poisoning")

        # Fail-closed execution error or ungrounded mock run check
        is_error = bool(
            candidate.get("is_error")
            or candidate.get("ungrounded")
            or str(candidate.get("status", "")).upper() in {"ERROR", "UNAVAILABLE", "NOT_APPLICABLE", "MOCK"}
        )
        if is_error:
            gate_stage_failed = gate_stage_failed or "Gate_B"
            rejection_reasons.append("Execution error or ungrounded mock: fail-closed with 0.0 reward and no pull recorded")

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
        sha_ok, sha_reason = verify_dual_solver_formula_sha256(
            primary_solver,
            secondary_solver,
            candidate.get("primary_formula_sha256"),
            candidate.get("secondary_formula_sha256"),
            candidate.get("formula_sha256"),
            require_when_both_smt=bool(
                candidate.get("require_formula_sha256")
                or ("requires_spec_smt" in candidate and candidate.get("requires_spec_smt") is not None)
            ),
        )
        if not p_norm or not s_norm:
            gate_stage_failed = gate_stage_failed or "Gate_B"
            rejection_reasons.append(
                "Single-tool bypass blocked: Gate B requires two distinct solver families (primary + secondary)."
            )
        elif p_norm == s_norm:
            gate_stage_failed = gate_stage_failed or "Gate_B"
            rejection_reasons.append(f"Same-solver echo rejection: {primary_solver} == {secondary_solver}")
        elif not sha_ok:
            gate_stage_failed = gate_stage_failed or "Gate_B"
            rejection_reasons.append(f"Dual-solver formula_sha256 check failed: {sha_reason}")
        else:
            has_2_witnesses = True
        posterior = compute_two_witness_posterior() if has_2_witnesses else 0.0
        if posterior < CANONICAL_GATE_B_THRESHOLD:
            gate_stage_failed = gate_stage_failed or "Gate_B"
            rejection_reasons.append("Bayesian two-witness posterior below Gate B threshold 0.9346")

        # Stdlib & string/hex formatting utilities do not establish protocol precision loss.
        utility_target = target_fn.lower()
        oracle_low = oracle_triggered.lower()
        if ("precisionloss" in oracle_low or "precision_loss" in oracle_low) and (
            utility_target.startswith(("0x1::", "0x2::"))
            or any(name in utility_target or name in root_cause.lower()
                   for name in self.PRECISION_UTILITY_NAMES)
        ):
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append("PrecisionLossOracle stdlib/utility false positive blocked")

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

        # Rule 3: Tri-state Non-Vacuity specification check (never passes when UNCHECKED or VACUOUS)
        nv_status = NonVacuityStatus.VACUOUS if vacuous_requires else NonVacuityStatus.UNCHECKED
        nv_rejected = False
        if vacuous_requires:
            nv_rejected = True
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append("Vacuous specification: requires condition evaluates to false (Rule 3/C)")
        elif "non_vacuous_state" in candidate and candidate.get("non_vacuous_state") is not None:
            raw_nv = str(candidate.get("non_vacuous_state")).strip().upper()
            if raw_nv == NonVacuityStatus.VACUOUS.value:
                nv_status = NonVacuityStatus.VACUOUS
                nv_rejected = True
                gate_stage_failed = gate_stage_failed or "Gate_C"
                rejection_reasons.append("Vacuous specification: non_vacuous_state=VACUOUS (Rule 3/C)")
            elif raw_nv != NonVacuityStatus.CONFIRMED_NON_VACUOUS.value:
                nv_status = NonVacuityStatus.UNCHECKED
                nv_rejected = True
                gate_stage_failed = gate_stage_failed or "Gate_C"
                rejection_reasons.append(
                    f"SMT Non-Vacuity guard failed ({nv_status.value}): requires {NonVacuityStatus.CONFIRMED_NON_VACUOUS.value} (Rule 3/C)"
                )
            else:
                nv_status = NonVacuityStatus.CONFIRMED_NON_VACUOUS
                if "requires_spec_smt" in candidate or candidate.get("require_non_vacuous_smt"):
                    nv_status = self.check_not_vacuous(candidate.get("requires_spec_smt"))
                    if nv_status != NonVacuityStatus.CONFIRMED_NON_VACUOUS:
                        nv_rejected = True
                        gate_stage_failed = gate_stage_failed or "Gate_C"
                        rejection_reasons.append(
                            f"SMT Non-Vacuity guard failed ({nv_status.value}): requires {NonVacuityStatus.CONFIRMED_NON_VACUOUS.value} (Rule 3/C)"
                        )
        elif "requires_spec_smt" in candidate or candidate.get("require_non_vacuous_smt"):
            nv_status = self.check_not_vacuous(candidate.get("requires_spec_smt"))
            if nv_status != NonVacuityStatus.CONFIRMED_NON_VACUOUS:
                nv_rejected = True
                gate_stage_failed = gate_stage_failed or "Gate_C"
                rejection_reasons.append(
                    f"SMT Non-Vacuity guard failed ({nv_status.value}): requires {NonVacuityStatus.CONFIRMED_NON_VACUOUS.value} (Rule 3/C)"
                )

        if not nv_rejected and nv_status != NonVacuityStatus.CONFIRMED_NON_VACUOUS:
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append(
                f"SMT Non-Vacuity guard failed ({nv_status.value}): missing non-vacuity evidence; "
                f"requires {NonVacuityStatus.CONFIRMED_NON_VACUOUS.value} (Rule 3/C)"
            )

        # Rule 4: Entry abort rate too high (unreachable state), unless it's a targeted defect abort
        is_targeted_defect_abort = bool(
            candidate.get("targeted_defect_abort")
            or candidate.get("is_targeted_defect_abort")
            or candidate.get("defect_abort_confirmed")
        )
        if abort_rate >= 0.50 and not is_targeted_defect_abort:
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append(f"Unreachable on-chain state: entry abort rate {abort_rate:.1%} >= 50% (Rule 6/C)")

        # Rule 5: Coupled Patched-Negative-Control guard (Gate C/D)
        patched_fp_count = int(
            candidate.get("patched_ground_truth_fp_count", candidate.get("patched_gt_false_positives", 0)) or 0
        )
        patched_ctrl_passed = candidate.get("patched_control_passed")
        patched_ctrl_status = str(candidate.get("patched_control", "")).strip().upper()
        patched_ctrl_failed = (
            patched_fp_count > 0
            or patched_ctrl_passed is False
            or patched_ctrl_status in {"REPRODUCED_FP", "FAILED", "ERROR"}
        )
        patched_ctrl_verified = (
            not patched_ctrl_failed
            and (
                patched_ctrl_passed is True
                or patched_ctrl_status in {"ZERO_LOSS_PASS", "UNSAT"}
            )
        )
        if patched_ctrl_failed:
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append(
                f"Coupled Patched-Negative-Control failed: fp_count={patched_fp_count}, "
                f"patched_control_passed={patched_ctrl_passed}, status={patched_ctrl_status or 'N/A'} (Rule 5/C)"
            )
        elif candidate.get("require_patched_control") and not patched_ctrl_verified:
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append(
                "Coupled Patched-Negative-Control required but not verified (missing ZERO_LOSS_PASS/UNSAT) (Rule 5/C)"
            )

        # ----------------------------------------------------------------------
        # GATE D: Access-Control & Deduplication Hash
        # ----------------------------------------------------------------------
        # Rule 6: AdminCap / TreasuryCap privileged paths
        if has_admin_cap:
            gate_stage_failed = gate_stage_failed or "Gate_D"
            rejection_reasons.append("Privileged execution path protected by AdminCap/TreasuryCap (Rule 4/D)")

        # Rule 7: Canonical SHA-256 Deduplication & Cross-Language RFC-8785 Finding Key
        dedup_raw = f"{candidate.get('package_norm', '')}::{candidate.get('target_module', '')}::{target_fn}::{candidate.get('defect_class', '')}::{root_cause}"
        dedup_hash = hashlib.sha256(dedup_raw.encode("utf-8")).hexdigest()
        canonical_finding_key = compute_canonical_finding_key_sha256(
            defect_class=str(candidate.get("defect_class", "")),
            package_digest=normalize_sha256_package_digest(candidate.get("package_digest")),
            property_id=str(candidate.get("property_id") or finding_id or ""),
            target_function=target_fn,
            target_module=str(candidate.get("target_module", "")),
        )

        if dedup_hash in self.base_gate.seen_dedup_hashes:
            gate_stage_failed = gate_stage_failed or "Gate_D"
            rejection_reasons.append(f"Duplicate finding detected: SHA-256 collision {dedup_hash[:16]}... (Rule 5/D)")

        # Separate Technical Verification (E2) from Economic Bounty Threshold (E3: > $100)
        # Per AGENTS.md §4.5: valid <= $100 technical findings are NEVER suppressed as False Positives.
        is_non_monetary_tech = bool(
            candidate.get("is_non_monetary")
            or candidate.get("non_monetary")
            or candidate.get("non_monetary_move_abort")
            or candidate.get("is_technical_defect")
            or candidate.get("technical_defect")
            or candidate.get("is_e2_technical_witness")
            or candidate.get("e2_technical_verified")
            or candidate.get("e2_technical")
            or candidate.get("has_invariant_violation")
            or candidate.get("invariant_violation")
            or is_targeted_defect_abort
            or any(pat in str(candidate.get("defect_class", "")).lower() for pat in (
                "abort", "dos", "freeze", "invariant", "liveness", "assertion", "panic", "halt", "lockup"
            ))
            or any(pat in str(candidate.get("oracle_triggered", "")).lower() for pat in (
                "abort", "dos", "freeze", "invariant", "liveness", "assertion", "panic", "halt"
            ))
        )

        if not math.isfinite(delta_net):
            gate_stage_failed = gate_stage_failed or "Gate_C"
            rejection_reasons.append("Non-finite economic delta (NaN/Inf): fails closed (Rule 8/C)")
            e2_technical_verified = False
            economic_tier = "REJECTED_TECHNICAL_OR_FP"
            e3_bounty_eligible = False
        else:
            e2_technical_verified = (len(rejection_reasons) == 0) and (gate_stage_failed is None)
            e3_bounty_eligible = False
            if not e2_technical_verified:
                economic_tier = "REJECTED_TECHNICAL_OR_FP"
            elif delta_net > 100.0:
                economic_tier = "E3_BOUNTY_ELIGIBLE"
                e3_bounty_eligible = True
                self.base_gate.seen_dedup_hashes.add(dedup_hash)
            elif delta_net >= 0.0:
                economic_tier = "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"
                self.base_gate.seen_dedup_hashes.add(dedup_hash)
                rejection_reasons.append(
                    f"Sub-threshold E3 economic delta (valid E2 technical witness, not FP): delta_accum_net {delta_net} <= 100.0"
                )
            elif is_non_monetary_tech:
                economic_tier = "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"
                self.base_gate.seen_dedup_hashes.add(dedup_hash)
                rejection_reasons.append(
                    f"Sub-threshold E3 economic delta (valid E2 technical witness, non-monetary pure gas cost {delta_net} < 0.0, not FP)"
                )
            else:
                economic_tier = "NEGATIVE_NET_PROFIT"
                gate_stage_failed = gate_stage_failed or "Gate_C"
                rejection_reasons.append(
                    f"Negative net economic profit (valid E2 witness, gas exceeds profit): delta_accum_net {delta_net} < 0.0 (Rule 8/C)"
                )
                e2_technical_verified = False

        # Compute bounty_score dynamically from real candidate evidence (zero hardcoded 0.95/0.40/0.10)
        repro = max(0.0, min(1.0, float(candidate.get("fork_reproducibility", 0.0) or 0.0)))
        has_witness = bool(candidate.get("concrete_witness") or candidate.get("has_prover_counterexample"))
        if is_loop_artifact or is_lint_fp or vacuous_requires or has_admin_cap or not e2_technical_verified or is_timeout or is_error or not math.isfinite(delta_net):
            bounty_score = 0.0
        else:
            tech_defect_verified = has_witness or is_targeted_defect_abort or is_non_monetary_tech or bool(candidate.get("has_prover_counterexample"))
            econ_component = 0.20 * (min(1.0, math.log10(max(1.0, delta_net)) / 6.0) if delta_net > 0.0 else 0.0)
            impact_component = max(econ_component, 0.15 if tech_defect_verified else 0.0)
            # For confirmed targeted defect aborts, do not penalize the abort rate that proves the defect
            eff_abort = 0.0 if (is_targeted_defect_abort or is_non_monetary_tech) else abort_rate
            score_components = (
                (0.25 if has_2_witnesses else 0.0)
                + (0.25 * repro)
                + (0.20 * max(0.0, min(1.0, 1.0 - eff_abort)))
                + impact_component
                + (0.10 if has_witness else 0.0)
            )
            bounty_score = round(max(0.0, min(1.0, score_components)), 4)

        # Decouple passed = e2_technical_verified (technical zero-days pass verification regardless of cash bounty)
        passed = e2_technical_verified
        is_true_positive = e2_technical_verified

        # Compute fail-closed bandit reward: Error / Ungrounded / Timeout check ordering FIRST!
        if is_timeout:
            reward = 0.0
            should_record_pull = False
        elif is_error:
            reward = 0.0
            should_record_pull = False
        elif not e2_technical_verified or not math.isfinite(delta_net):
            reward = 0.0
            should_record_pull = True
        else:
            should_record_pull = True
            # Full positive UCB1 reward (0.85+) for all verified E2 technical defects.
            # No $100 gate blocks verification or reward; net_extraction_usd is purely informational economic impact.
            reward = max(0.85, bounty_score)

        # Extract canonical defect class & framework pair
        defect_class = candidate.get("defect_class") or candidate.get("taxonomy_class") or candidate.get("shadow_defect_class")
        framework_pair = candidate.get("framework_pair") or candidate.get("primary_framework_pair")
        if not framework_pair and defect_class:
            framework_pair = CANONICAL_FRAMEWORK_PAIRINGS.get(str(defect_class))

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
                "bayes_posterior": posterior,
                "bayes_threshold": CANONICAL_GATE_B_THRESHOLD,
                "e2_technical_verified": e2_technical_verified,
                "e3_bounty_eligible": e3_bounty_eligible,
                "defect_class": defect_class,
                "framework_pair": framework_pair,
                "economic_tier": economic_tier,
                "fork_reproducibility": repro,
                "delta_net": delta_net,
                "net_extraction_usd": delta_net,
                "abort_rate": abort_rate,
                "is_loop_artifact": is_loop_artifact,
                "is_lint_fp": is_lint_fp,
                "is_non_monetary": is_non_monetary_tech,
                "non_vacuity_status": nv_status.value,
                "patched_control_verified": patched_ctrl_verified,
                "patched_control_failed": patched_ctrl_failed,
                "formula_sha256_check": sha_reason,
                "canonical_finding_key": canonical_finding_key,
                "reward": reward,
                "should_record_pull": should_record_pull,
                "is_timeout": is_timeout,
                "is_error": is_error,
                "is_finite_delta": math.isfinite(delta_net),
                "poison_negative_cache": False if (is_timeout or is_error) else (not e2_technical_verified),
            },
            canonical_finding_key=canonical_finding_key,
            reward=reward,
            should_record_pull=should_record_pull,
        )

    def evaluate_batch(self, candidates: List[Dict[str, Any]]) -> List[AntiFpEvaluationResult]:
        """Apply the same stateful dedup gate in input order; no synthetic success."""
        return [self.evaluate_candidate(candidate) for candidate in candidates]

    @staticmethod
    def summarize_gate_metrics(results: List[AntiFpEvaluationResult]) -> Dict[str, Any]:
        """Separate E2 technical witnesses from E3 bounty eligibility."""
        return {"total": len(results),
                "e2_technical_verified": sum(r.is_true_positive for r in results),
                "e3_bounty_eligible": sum(bool(r.details.get("e3_bounty_eligible")) for r in results),
                "rejected": sum(not r.is_true_positive for r in results),
                "gate_failures": {gate: sum(r.gate_stage_failed == gate for r in results)
                                  for gate in ("Gate_A", "Gate_B", "Gate_C", "Gate_D")}}
