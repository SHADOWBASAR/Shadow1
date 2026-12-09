"""
================================================================================
SHADOW ASI-ARCH — Anti-False-Positive Validation Engine & Truth Hierarchy Gate
Project: project-6edb9a2f-24f9-4dec-a8c | Dataset: shadow_asi_arch | Location: europe-west3
Author: Shadow Defensive AI Swarm

Strict Truth Hierarchy:
  1. VENDOR_ADVISORY (weight = 1.00) — Canonical truth for versions & patches
  2. FORMAL_PROVER_AND_ONCHAIN_TX (weight = 0.99) — Prover counterexample & on-chain state
  3. CISA_KEV (weight = 0.95) — Confirmed active exploitation in the wild
  4. GTI_MANDIANT_SECOPS (weight = 0.90) — High-assurance threat intelligence
  5. SUI_AUDIT_AND_HACKENPROOF_BOUNTY (weight = 0.85) — Peer-reviewed audit reports
  6. FIRST_EPSS (weight = 0.60) — Probabilistic signal only (never standalone truth!)
  7. PUBLIC_POC_UNVERIFIED (weight = 0.30) — Strictly Read-Only / Sandbox quarantined
================================================================================
"""

from __future__ import annotations

import enum
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger("anti_false_positive_validator")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(asctime)s][%(levelname)s] %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


class TruthSourceType(str, enum.Enum):
    VENDOR_ADVISORY = "VENDOR_ADVISORY"
    FORMAL_PROVER_AND_ONCHAIN_TX = "FORMAL_PROVER_AND_ONCHAIN_TX"
    CISA_KEV = "CISA_KEV"
    GTI_MANDIANT_SECOPS = "GTI_MANDIANT_SECOPS"
    SUI_AUDIT_AND_HACKENPROOF_BOUNTY = "SUI_AUDIT_AND_HACKENPROOF_BOUNTY"
    FIRST_EPSS = "FIRST_EPSS"
    PUBLIC_POC_UNVERIFIED = "PUBLIC_POC_UNVERIFIED"
    LLM_HYPOTHESIS_UNGROUNDED = "LLM_HYPOTHESIS_UNGROUNDED"


TRUTH_WEIGHT_HIERARCHY: Dict[TruthSourceType, float] = {
    TruthSourceType.VENDOR_ADVISORY: 1.00,
    TruthSourceType.FORMAL_PROVER_AND_ONCHAIN_TX: 0.99,
    TruthSourceType.CISA_KEV: 0.95,
    TruthSourceType.GTI_MANDIANT_SECOPS: 0.90,
    TruthSourceType.SUI_AUDIT_AND_HACKENPROOF_BOUNTY: 0.85,
    TruthSourceType.FIRST_EPSS: 0.60,
    TruthSourceType.PUBLIC_POC_UNVERIFIED: 0.30,
    TruthSourceType.LLM_HYPOTHESIS_UNGROUNDED: 0.10,
}


class ValidationVerdict(str, enum.Enum):
    TRUE_POSITIVE_VERIFIED = "TRUE_POSITIVE_VERIFIED"
    FALSE_POSITIVE_OR_UNVERIFIED = "FALSE_POSITIVE_OR_UNVERIFIED"
    PROBABILISTIC_PRIORITY_ONLY = "PROBABILISTIC_PRIORITY_ONLY"
    QUARANTINE_SANDBOX_REQUIRED = "QUARANTINE_SANDBOX_REQUIRED"


class PolicyGateAction(str, enum.Enum):
    PERMIT_PRODUCTION_PIPELINE = "PERMIT_PRODUCTION_PIPELINE"
    BLOCK_PRODUCTION_WRITE = "BLOCK_PRODUCTION_WRITE"
    RESTRICT_TO_READONLY_SANDBOX = "RESTRICT_TO_READONLY_SANDBOX"


@dataclass(frozen=True)
class EvidenceEvidenceItem:
    source_type: TruthSourceType
    identifier: str
    description: str
    verified_at: str
    confidence: float
    raw_reference_url: Optional[str] = None


@dataclass
class FindingCandidate:
    candidate_id: str
    target_protocol: str
    target_module: str
    target_function: str
    hypothesis_summary: str
    evidence_items: List[EvidenceEvidenceItem] = field(default_factory=list)
    has_prover_counterexample: bool = False
    is_cisa_kev_listed: bool = False
    is_vendor_confirmed: bool = False
    epss_score: float = 0.0


@dataclass
class ValidationReport:
    candidate_id: str
    verdict: ValidationVerdict
    truth_confidence: float
    policy_action: PolicyGateAction
    dominant_truth_source: str
    rejection_reasons: List[str]
    is_actionable_by_swarm: bool
    timestamp: str


class AntiFalsePositiveValidator:
    """Strict Truth Hierarchy & Policy Gate ensuring zero unverified hallucinations."""

    def __init__(self, min_truth_threshold: float = 0.85):
        self.min_truth_threshold = min_truth_threshold

    def evaluate_finding(self, finding: FindingCandidate) -> ValidationReport:
        now_str = datetime.now(timezone.utc).isoformat()
        rejection_reasons = []

        if not finding.evidence_items:
            return ValidationReport(
                candidate_id=finding.candidate_id,
                verdict=ValidationVerdict.FALSE_POSITIVE_OR_UNVERIFIED,
                truth_confidence=0.0,
                policy_action=PolicyGateAction.BLOCK_PRODUCTION_WRITE,
                dominant_truth_source="NONE",
                rejection_reasons=["Finding lacks any corroborating evidence items."],
                is_actionable_by_swarm=False,
                timestamp=now_str
            )

        # Calculate max truth weight and composite corroborated confidence
        max_source_weight = max(TRUTH_WEIGHT_HIERARCHY.get(e.source_type, 0.10) for e in finding.evidence_items)
        best_evidence = max(finding.evidence_items, key=lambda e: TRUTH_WEIGHT_HIERARCHY.get(e.source_type, 0.10))

        # Check for Formal Prover, Vendor Advisory, or CISA KEV
        is_hard_truth = (
            finding.has_prover_counterexample or
            finding.is_vendor_confirmed or
            finding.is_cisa_kev_listed or
            best_evidence.source_type in [
                TruthSourceType.VENDOR_ADVISORY,
                TruthSourceType.FORMAL_PROVER_AND_ONCHAIN_TX,
                TruthSourceType.CISA_KEV
            ]
        )

        # RULE 1: Unverified LLM Hypothesis or Unverified Public PoC
        if best_evidence.source_type in [TruthSourceType.LLM_HYPOTHESIS_UNGROUNDED, TruthSourceType.PUBLIC_POC_UNVERIFIED]:
            rejection_reasons.append(
                f"Source '{best_evidence.source_type.value}' is low-trust (weight={max_source_weight:.2f}) and lacks formal prover or on-chain verification."
            )
            return ValidationReport(
                candidate_id=finding.candidate_id,
                verdict=ValidationVerdict.FALSE_POSITIVE_OR_UNVERIFIED,
                truth_confidence=max_source_weight,
                policy_action=PolicyGateAction.RESTRICT_TO_READONLY_SANDBOX,
                dominant_truth_source=best_evidence.source_type.value,
                rejection_reasons=rejection_reasons,
                is_actionable_by_swarm=False,
                timestamp=now_str
            )

        # RULE 2: EPSS Alone is Never Standalone Truth
        if best_evidence.source_type == TruthSourceType.FIRST_EPSS and not is_hard_truth:
            rejection_reasons.append(
                "FIRST EPSS is a probabilistic prioritization score, not an empirical truth. Cannot approve without formal proof, KEV, or vendor advisory."
            )
            return ValidationReport(
                candidate_id=finding.candidate_id,
                verdict=ValidationVerdict.PROBABILISTIC_PRIORITY_ONLY,
                truth_confidence=TRUTH_WEIGHT_HIERARCHY[TruthSourceType.FIRST_EPSS],
                policy_action=PolicyGateAction.BLOCK_PRODUCTION_WRITE,
                dominant_truth_source=TruthSourceType.FIRST_EPSS.value,
                rejection_reasons=rejection_reasons,
                is_actionable_by_swarm=False,
                timestamp=now_str
            )

        # RULE 3: Hard Truth / High-Assurance Peer-Reviewed Audit
        if is_hard_truth or max_source_weight >= self.min_truth_threshold:
            effective_confidence = max(max_source_weight, 0.95 if is_hard_truth else max_source_weight)
            return ValidationReport(
                candidate_id=finding.candidate_id,
                verdict=ValidationVerdict.TRUE_POSITIVE_VERIFIED,
                truth_confidence=effective_confidence,
                policy_action=PolicyGateAction.PERMIT_PRODUCTION_PIPELINE,
                dominant_truth_source=best_evidence.source_type.value,
                rejection_reasons=[],
                is_actionable_by_swarm=True,
                timestamp=now_str
            )

        return ValidationReport(
            candidate_id=finding.candidate_id,
            verdict=ValidationVerdict.FALSE_POSITIVE_OR_UNVERIFIED,
            truth_confidence=max_source_weight,
            policy_action=PolicyGateAction.BLOCK_PRODUCTION_WRITE,
            dominant_truth_source=best_evidence.source_type.value,
            rejection_reasons=[f"Truth score {max_source_weight:.2f} is below minimum required threshold {self.min_truth_threshold:.2f}."],
            is_actionable_by_swarm=False,
            timestamp=now_str
        )


def run_unit_tests():
    print("=" * 90)
    print("RUNNING ANTI-FALSE-POSITIVE VALIDATION ENGINE TEST SUITE")
    print("=" * 90)

    validator = AntiFalsePositiveValidator(min_truth_threshold=0.85)
    now = datetime.now(timezone.utc).isoformat()

    # Test 1: Ungrounded LLM Hypothesis
    f1 = FindingCandidate(
        candidate_id="TEST-01-LLM-HALLUCINATION",
        target_protocol="SuiSystem",
        target_module="validator_set",
        target_function="request_add_stake",
        hypothesis_summary="LLM predicts that staking rewards can be stolen by sending 0 gas coins.",
        evidence_items=[
            EvidenceEvidenceItem(
                source_type=TruthSourceType.LLM_HYPOTHESIS_UNGROUNDED,
                identifier="PROMPT-REASONING-4412",
                description="Model thought zero gas coin would crash epoch settlement",
                verified_at=now,
                confidence=0.10
            )
        ]
    )
    r1 = validator.evaluate_finding(f1)
    print(f"\n[TEST 1] {f1.candidate_id}")
    print(f"         Verdict: {r1.verdict.value} | Policy: {r1.policy_action.value}")
    assert r1.verdict == ValidationVerdict.FALSE_POSITIVE_OR_UNVERIFIED
    assert r1.policy_action == PolicyGateAction.RESTRICT_TO_READONLY_SANDBOX
    assert not r1.is_actionable_by_swarm
    print("         --> PASSED (Correctly Blocked & Quarantined)")

    # Test 2: Raw Public GitHub PoC without Verification
    f2 = FindingCandidate(
        candidate_id="TEST-02-UNVERIFIED-GITHUB-POC",
        target_protocol="Scallop",
        target_module="spool",
        target_function="claim_reward",
        hypothesis_summary="Anonymous GitHub repo claims reentrancy in claim_reward.",
        evidence_items=[
            EvidenceEvidenceItem(
                source_type=TruthSourceType.PUBLIC_POC_UNVERIFIED,
                identifier="GITHUB-ISSUE-992",
                description="User script submitted on forum without on-chain tx or prover proof",
                verified_at=now,
                confidence=0.30
            )
        ]
    )
    r2 = validator.evaluate_finding(f2)
    print(f"\n[TEST 2] {f2.candidate_id}")
    print(f"         Verdict: {r2.verdict.value} | Policy: {r2.policy_action.value}")
    assert r2.verdict == ValidationVerdict.FALSE_POSITIVE_OR_UNVERIFIED
    assert r2.policy_action == PolicyGateAction.RESTRICT_TO_READONLY_SANDBOX
    print("         --> PASSED (Correctly Quarantined to Sandbox)")

    # Test 3: Cetus $223M Exploit backed by Formal Prover & On-Chain State
    f3 = FindingCandidate(
        candidate_id="TEST-03-CETUS-SHLW-PROVER-BACKED",
        target_protocol="Cetus",
        target_module="integer_mate",
        target_function="checked_shlw",
        hypothesis_summary="checked_shlw bitmask overflow at ticks [300000, 300200].",
        evidence_items=[
            EvidenceEvidenceItem(
                source_type=TruthSourceType.FORMAL_PROVER_AND_ONCHAIN_TX,
                identifier="PROOF-CETUS-SHLW-001",
                description="Move Prover Z3 generated concrete counterexample at tick=300100",
                verified_at=now,
                confidence=0.99,
                raw_reference_url="https://github.com/abortfuzz/belobog"
            )
        ],
        has_prover_counterexample=True
    )
    r3 = validator.evaluate_finding(f3)
    print(f"\n[TEST 3] {f3.candidate_id}")
    print(f"         Verdict: {r3.verdict.value} | Policy: {r3.policy_action.value}")
    assert r3.verdict == ValidationVerdict.TRUE_POSITIVE_VERIFIED
    assert r3.policy_action == PolicyGateAction.PERMIT_PRODUCTION_PIPELINE
    assert r3.is_actionable_by_swarm
    print("         --> PASSED (Formally Verified as TRUE_POSITIVE)")

    # Test 4: CISA KEV Confirmed Exploit
    f4 = FindingCandidate(
        candidate_id="TEST-04-CISA-KEV-EXPLOITED",
        target_protocol="OpenSSL",
        target_module="crypto",
        target_function="EVP_PKEY_verify",
        hypothesis_summary="Actively exploited buffer overflow in SSL library.",
        evidence_items=[
            EvidenceEvidenceItem(
                source_type=TruthSourceType.CISA_KEV,
                identifier="CVE-2022-3602",
                description="Listed in CISA KEV Catalog with confirmed ransomware weaponization",
                verified_at=now,
                confidence=0.95
            )
        ],
        is_cisa_kev_listed=True
    )
    r4 = validator.evaluate_finding(f4)
    print(f"\n[TEST 4] {f4.candidate_id}")
    print(f"         Verdict: {r4.verdict.value} | Policy: {r4.policy_action.value}")
    assert r4.verdict == ValidationVerdict.TRUE_POSITIVE_VERIFIED
    assert r4.policy_action == PolicyGateAction.PERMIT_PRODUCTION_PIPELINE
    print("         --> PASSED (Correctly Approved via CISA KEV)")

    # Test 5: High EPSS Score Alone (No Prover / No KEV)
    f5 = FindingCandidate(
        candidate_id="TEST-05-EPSS-HIGH-PROBABILITY-ONLY",
        target_protocol="Infrastructure",
        target_module="network",
        target_function="handle_rpc_payload",
        hypothesis_summary="High probability of exploitation in next 30 days based on EPSS machine learning.",
        evidence_items=[
            EvidenceEvidenceItem(
                source_type=TruthSourceType.FIRST_EPSS,
                identifier="EPSS-0.962",
                description="FIRST EPSS score is 0.962 (99th percentile)",
                verified_at=now,
                confidence=0.60
            )
        ],
        epss_score=0.962
    )
    r5 = validator.evaluate_finding(f5)
    print(f"\n[TEST 5] {f5.candidate_id}")
    print(f"         Verdict: {r5.verdict.value} | Policy: {r5.policy_action.value}")
    assert r5.verdict == ValidationVerdict.PROBABILISTIC_PRIORITY_ONLY
    assert r5.policy_action == PolicyGateAction.BLOCK_PRODUCTION_WRITE
    assert not r5.is_actionable_by_swarm
    print("         --> PASSED (Correctly Classified as Probabilistic Signal, Never Standalone Truth)")

    # Test 6: Vendor Patch Advisory from Mysten Labs / Sui Foundation
    f6 = FindingCandidate(
        candidate_id="TEST-06-VENDOR-ADVISORY-CONFIRMED",
        target_protocol="Sui_Bridge",
        target_module="bridge_committee",
        target_function="execute_message",
        hypothesis_summary="Epoch sequence replay vulnerability patched in Sui v1.28.0.",
        evidence_items=[
            EvidenceEvidenceItem(
                source_type=TruthSourceType.VENDOR_ADVISORY,
                identifier="MYSTEN-SA-2024-001",
                description="Official Mysten Labs security advisory and release notes",
                verified_at=now,
                confidence=1.00
            )
        ],
        is_vendor_confirmed=True
    )
    r6 = validator.evaluate_finding(f6)
    print(f"\n[TEST 6] {f6.candidate_id}")
    print(f"         Verdict: {r6.verdict.value} | Policy: {r6.policy_action.value}")
    assert r6.verdict == ValidationVerdict.TRUE_POSITIVE_VERIFIED
    assert r6.policy_action == PolicyGateAction.PERMIT_PRODUCTION_PIPELINE
    print("         --> PASSED (Canonical Truth via Vendor Advisory)")

    print("\n" + "=" * 90)
    print("ALL 6 ANTI-FALSE-POSITIVE TRUTH HIERARCHY TESTS PASSED (100% SOUNDNESS)")
    print("=" * 90)


if __name__ == "__main__":
    run_unit_tests()
