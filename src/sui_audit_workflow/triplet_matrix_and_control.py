"""4D Triplet-Matrix, Oracle-Hole Framework Registry, Contextual Bandit & 10-Trigger Engine.

Implements the core mathematical prioritization and control architecture from `ARCHITWEKTURIDEEN`
(specifically doc_03 §4.2-5.3, doc_05, doc_07, doc_08, doc_09, and doc_10):
- 6 Touch Channels (`Betrag`, `Zeit`, `Position`, `Objekt`, `Berechtigung`, `Nachricht`)
  reducing C(30, 3) = 4,060 raw 30-class triplets via 3 Priority Tiers:
  - Tier 1: 96 Same-Channel Triplets. Two explicit channel-assignment rules exist in sources
    and are both preserved transparently without silent rewriting:
    1. Primary-channel partition on `DEFECT_CLASSES_30`:
       C(8,3) + 4*C(5,3) + C(2,3) = 56 + 10 + 10 + 10 + 10 + 0 = 96.
    2. Historical balanced membership groups (doc_10 / BigQuery sync):
       C(7,3) + C(6,3) + C(6,3) + C(5,3) + C(5,3) + C(3,3) = 35 + 20 + 20 + 10 + 10 + 1 = 96.
  - Tier 2: ~300 Producer -> Propagator -> Monetizer Causal Chains (out of 9 x 8 x 7 = 504
    diagram subset or 13 x 10 x 7 = 910 full table), led by Rank #1 `E1 -> F2 -> F1`
    (Oracle-Lag -> Liquidation-Dust -> Flash-Loan, where `F2` acts phase-dependently as
    Propagator while retaining static table role `monetizer`).
  - Tier 3: ~400 Cross-Channel Protocol-Path Triplets (deduplicated against Tier 1 & Tier 2;
    the doc ~796 figure is an approximate budget sum 96 + ~300 + ~400, not a fixed law).
- 4th Dimension: Composite Version & Integration Diff Context
  (`old_version x new_version x integration_path x legacy_objects`).
- 7-Factor Bounty Impact & Oracle Quality Scorer.
- Framework Capability & Reliability Registry mapping Move/Sui tools separately from the
  5 UCB1 Contextual Bandit strategy-family arms.
"""

from __future__ import annotations

import contextlib
import hashlib
import itertools
import json
import math
import os
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from .scheduler import (
        CANONICAL_GATE_B_THRESHOLD as _SCHED_GATE_B_THRESHOLD,
        CANONICAL_REWARD_WEIGHTS as _SCHED_REWARD_WEIGHTS,
        CANONICAL_UCB_GAMMA as _SCHED_UCB_GAMMA,
        compute_two_witness_posterior as _sched_compute_two_witness_posterior,
    )
except ImportError:
    _SCHED_UCB_GAMMA = 0.95
    _SCHED_REWARD_WEIGHTS = (0.35, 0.25, 0.30, -0.10)
    _SCHED_GATE_B_THRESHOLD = 0.9346
    _sched_compute_two_witness_posterior = None


CANONICAL_CHANNELS: tuple[str, ...] = (
    "Betrag",
    "Zeit",
    "Position",
    "Objekt",
    "Berechtigung",
    "Nachricht",
)

# Primary-channel C(n, 3) counts directly from DEFECT_CLASSES_30:
# Betrag: C(8,3)=56 | Zeit: C(5,3)=10 | Position: C(5,3)=10 | Objekt: C(5,3)=10 | Berechtigung: C(5,3)=10 | Nachricht: C(2,3)=0
PRIMARY_CHANNEL_EXPECTED_TRIPLETS: dict[str, int] = {
    "Betrag": 56,
    "Zeit": 10,
    "Position": 10,
    "Objekt": 10,
    "Berechtigung": 10,
    "Nachricht": 0,
}

# Historical balanced Same-Channel C(n, 3) counts summing to 96 (doc_10 Page 1-2 & BQ sync):
# Betrag: C(7,3)=35 | Zeit: C(6,3)=20 | Position: C(6,3)=20 | Objekt: C(5,3)=10 | Berechtigung: C(5,3)=10 | Nachricht: C(3,3)=1
CHANNEL_EXPECTED_SAME_TRIPLETS: dict[str, int] = {
    "Betrag": 35,
    "Zeit": 20,
    "Position": 20,
    "Objekt": 10,
    "Berechtigung": 10,
    "Nachricht": 1,
}

# Explicit historical membership buckets matching CHANNEL_EXPECTED_SAME_TRIPLETS (35+20+20+10+10+1 = 96).
# Note: `A1` is placed in `Berechtigung` in the historical doc_10/BQ grouping even though
# `DEFECT_CLASSES_30["A1"]` lists primary="Betrag", secondary=("Position",).
HISTORICAL_SAME_CHANNEL_MEMBERSHIPS: dict[str, tuple[str, ...]] = {
    "Betrag": ("A1", "A2", "A3", "A4", "A5", "B1", "B2"),
    "Zeit": ("E1", "E2", "E3", "E4", "E5", "B5"),
    "Position": ("B3", "B4", "F1", "F2", "F3", "D5"),
    "Objekt": ("D1", "D2", "D3", "D4", "C2"),
    "Berechtigung": ("C1", "C3", "C4", "C5", "A1"),
    "Nachricht": ("F4", "F5", "E3"),
}


@dataclass(frozen=True)
class DefectClassSpec:
    """One of the 30 canonical Sui Move defect classes (A1..F5) from doc_10."""

    class_id: str
    name: str
    primary_channel: str
    secondary_channels: tuple[str, ...]
    causal_role: str  # "producer" | "propagator" | "monetizer" | "hybrid"
    description: str


DEFECT_CLASSES_30: tuple[DefectClassSpec, ...] = (
    # Group A: Betrag / Arithmetik & Skalierung (A1..A5)
    DefectClassSpec("A1", "U256/U128 Shift & Overflow Boundary", "Betrag", ("Position",), "producer", "Bit-shift or integer boundary truncation in Q64.64/u256 math (Cetus-class)."),
    DefectClassSpec("A2", "Division-Before-Multiplication Truncation", "Betrag", ("Position",), "producer", "Precision loss via integer division prior to multiplication."),
    DefectClassSpec("A3", "Decimal Normalization Drift", "Betrag", ("Position", "Objekt"), "producer", "Mismatched Coin<T> decimals (e.g. 6 vs 8 vs 9) across reserves/pools."),
    DefectClassSpec("A4", "Micro-Drain Rounding Asymmetry", "Betrag", ("Position",), "monetizer", "Directional rounding favors caller on mint/redeem or swap/withdraw loops."),
    DefectClassSpec("A5", "Zero-Share / First-Depositor Inflation", "Betrag", ("Position",), "producer", "Empty pool or reserve share ratio manipulation via direct donation or dust."),
    # Group B: Accounting, Shares & Reserve State (B1..B5)
    DefectClassSpec("B1", "Share-to-Asset Exchange Rate Drift", "Betrag", ("Position", "Zeit"), "propagator", "Exchange rate diverges between deposit receipt shares and underlying reserve."),
    DefectClassSpec("B2", "Unaccounted Fee / Rebate Extraction", "Betrag", ("Position",), "monetizer", "Fee accumulator or rebate claim bypasses reserve solvency check."),
    DefectClassSpec("B3", "Debt Index & Interest Accrual Desync", "Position", ("Betrag", "Zeit"), "propagator", "Borrow index updates out of order relative to collateral valuation."),
    DefectClassSpec("B4", "Cross-Reserve Collateral Double Counting", "Position", ("Betrag", "Objekt"), "propagator", "Same underlying collateral or wrapper credited across isolated/prime markets."),
    DefectClassSpec("B5", "Virtual Reserve / Cached Balance Stale Read", "Position", ("Betrag", "Zeit"), "propagator", "Cached balance read before write commit across composed PTB calls."),
    # Group C: Berechtigung, Capabilities & Visibility (C1..C5)
    DefectClassSpec("C1", "Missing Admin/Market Capability Guard", "Berechtigung", ("Objekt",), "producer", "Public/entry function mutates privileged configuration without Cap reference."),
    DefectClassSpec("C2", "Capability Leak via public_transfer", "Berechtigung", ("Objekt",), "producer", "Privileged capability struct has `store` ability allowing unguarded transfer."),
    DefectClassSpec("C3", "Public(package) / Friend Boundary Bypass", "Berechtigung", ("Objekt", "Nachricht"), "producer", "Exposed helper function callable outside intended router module."),
    DefectClassSpec("C4", "Delegated Authority / Witness Spoofing", "Berechtigung", ("Objekt", "Position"), "propagator", "Generic type witness or adapter authority not bound to canonical package."),
    DefectClassSpec("C5", "Emergency Pause / Circuit Breaker Asymmetry", "Berechtigung", ("Zeit", "Position"), "propagator", "Pause blocks repayment/liquidation while allowing debt or price drift."),
    # Group D: Objekt, Dynamic Fields & Package Upgrades (D1..D5)
    DefectClassSpec("D1", "Unbound Hot-Potato Receipt Substitution", "Objekt", ("Betrag", "Berechtigung"), "producer", "Flash-loan or swap receipt lacks originating pool/market ObjectID check."),
    DefectClassSpec("D2", "Package Upgrade Version Guard Omission", "Objekt", ("Berechtigung", "Zeit"), "propagator", "Legacy v1 entry function mutates SharedObject after v2 migration."),
    DefectClassSpec("D3", "Dynamic Field Key Collision / Orphan State", "Objekt", ("Position", "Berechtigung"), "propagator", "Dynamic field key unisolated across user positions or package upgrades."),
    DefectClassSpec("D4", "Shared-Object Lock / Congestion Starvation", "Objekt", ("Zeit", "Nachricht"), "propagator", "High-contention shared object ordering delays critical keeper/liquidation PTB."),
    DefectClassSpec("D5", "Historical Object Schema Desync Post-Upgrade", "Objekt", ("Position", "Zeit"), "producer", "Old user Position object interacts with upgraded Reserve logic under stale invariants."),
    # Group E: Zeit, Oracle & Epochen (E1..E5)
    DefectClassSpec("E1", "Oracle Staleness & Cross-Feed Lag", "Zeit", ("Position", "Betrag"), "producer", "Primary/secondary oracle price timestamp or epoch lags Clock (0x6)."),
    DefectClassSpec("E2", "Pyth Confidence Interval / EMA Widening", "Zeit", ("Position", "Betrag"), "propagator", "Wide confidence interval accepted as spot point price during volatility."),
    DefectClassSpec("E3", "Checkpoint / Epoch Boundary Arbitrage", "Zeit", ("Betrag", "Nachricht"), "producer", "State transition straddles Sui epoch boundary or staking reward distribution."),
    DefectClassSpec("E4", "TWAP / Window Priming Across Checkpoints", "Zeit", ("Betrag", "Position"), "producer", "Multi-checkpoint state priming shifts windowed oracle or rate model."),
    DefectClassSpec("E5", "Timestamp Monotonicity Assumption Breach", "Zeit", ("Objekt",), "producer", "Strict inequality vs >= timestamp check causes abort or zero-delta bypass."),
    # Group F: Ökonomie, Liquidation, Flash-Kapital & Bridge (F1..F5)
    DefectClassSpec("F1", "Zero-Principal Flash-Loan Capital Amplification", "Betrag", ("Position", "Objekt"), "monetizer", "Same-PTB flash loan amplifies state delta without prefunded capital."),
    DefectClassSpec("F2", "Liquidation Close-Factor & Bad-Debt Dust Bypass", "Position", ("Betrag", "Zeit"), "monetizer", "Partial liquidation leaves sub-threshold dust position with unbacked debt."),
    DefectClassSpec("F3", "Cross-Protocol Vault/DEX/Lending Re-Entrant Composition", "Position", ("Betrag", "Objekt", "Nachricht"), "monetizer", "PTB chains DEX swap -> Oracle/Vault valuation -> Lending borrow/redeem."),
    DefectClassSpec("F4", "Wrapper / Bridged Coin Semantic Mismatch", "Nachricht", ("Betrag", "Objekt", "Berechtigung"), "monetizer", "Bridged/wrapped asset breaks canonical issuer or fee-on-transfer invariant."),
    DefectClassSpec("F5", "Cross-Chain Message / Replay Digest Forgery", "Nachricht", ("Berechtigung", "Zeit"), "monetizer", "Bridge message payload or emitter chain ID lacks replay/domain separation."),
)

# Diagram-24 core subset roles (9 Producers / 8 Propagators / 7 Monetizers in doc_03 §4.2 Mermaid):
# Harmonized (`PKG-05` / `F-14`): `MONETIZER_IDS` includes `"F5"` instead of `"E1"` in sync with `DIAGRAM_MONETIZER_IDS_7`.
PRODUCER_IDS: tuple[str, ...] = ("A1", "A2", "A3", "A5", "D1", "D5", "E1", "E4", "C3")  # 9 Producers (doc_10 Page 2)
PROPAGATOR_IDS: tuple[str, ...] = ("B1", "B3", "B4", "B5", "D2", "D3", "C4", "E2")      # 8 Propagators (doc_10 Page 2)
MONETIZER_IDS: tuple[str, ...] = ("F1", "F2", "F3", "F4", "B2", "A4", "F5")             # 7 Monetizers (harmonized with DIAGRAM_MONETIZER_IDS_7)
DIAGRAM_MONETIZER_IDS_7: tuple[str, ...] = ("F1", "F2", "F3", "F4", "B2", "A4", "F5")   # 7 Monetizers (doc_03 §4.2 diagram)
DIAGRAM_OMITTED_CLASSES: tuple[str, ...] = ("C1", "C2", "C5", "D4", "E3", "E5")

# Full 30-class table role partitions (13 Producers / 10 Propagators / 7 Monetizers):
TABLE_PRODUCER_IDS_13: tuple[str, ...] = tuple(
    c.class_id for c in DEFECT_CLASSES_30 if c.causal_role == "producer"
)
TABLE_PROPAGATOR_IDS_10: tuple[str, ...] = tuple(
    c.class_id for c in DEFECT_CLASSES_30 if c.causal_role == "propagator"
)
TABLE_MONETIZER_IDS_7: tuple[str, ...] = tuple(
    c.class_id for c in DEFECT_CLASSES_30 if c.causal_role == "monetizer"
)

# Phase-dependent causal chain bindings (without silently rewriting DEFECT_CLASSES_30 static roles):
PHASE_DEPENDENT_CAUSAL_OVERRIDES: dict[tuple[str, str, str], dict[str, Any]] = {
    ("E1", "F2", "F1"): {
        "rank": 1,
        "title": "Oracle-Lag (E1) -> Liquidation-Dust (F2) -> Flash-Loan Capital (F1)",
        "shared_channel": "Position",
        "static_table_roles": ("producer", "monetizer", "monetizer"),
        "phase_dependent_roles": ("producer", "propagator", "monetizer"),
        "phase_binding_note": (
            "In Rank #1 E1->F2->F1, F2 keeps static table role 'monetizer' while acting "
            "phase-dependently as Propagator (MASKS_WITH_DUST) enabling F1 flash-loan monetization."
        ),
        "causal_edges": (
            "PRODUCES_MISPRICING",
            "MASKS_WITH_DUST",
            "MONETIZES_VIA_FLASH_LOAN",
        ),
    }
}

# Canonical 5 UCB1 strategy-family arms (doc_03 §5.3). Strategy arms are distinct from
# framework/tool arms (`scheduler.py::ToolArm` and `FRAMEWORK_CAPABILITY_REGISTRY`).
STRATEGY_ARM_SPECS: dict[str, dict[str, Any]] = {
    "oracle_lag_liquidation_dust_flash": {
        "arm_id": "oracle_lag_liquidation_dust_flash",
        "triplet": ("E1", "F2", "F1"),
        "tier": "Tier_2_CausalChain",
        "shared_channel": "Position",
        "channels": ("Zeit", "Position", "Betrag"),
        "prior_pulls": 1.0,
        "prior_reward_sum": 0.92,
        "recommended_frameworks": ("parallax_local_fork_superposition", "z3_cvc5_smt", "move_prover_and_sui_prover"),
        "focus_categories": ("oracle_integrity", "accounting_invariant", "solvency_dust"),
        "z3_theorem_hint": "e1_f2_f1_oracle_lag_and_dust",
    },
    "package_upgrade_legacy_object_diff": {
        "arm_id": "package_upgrade_legacy_object_diff",
        "triplet": ("D2", "D5", "C3"),
        "tier": "Tier_2_CausalChain",
        "shared_channel": "Objekt",
        "channels": ("Objekt", "Berechtigung", "Zeit"),
        "prior_pulls": 1.0,
        "prior_reward_sum": 0.88,
        "recommended_frameworks": ("revela_decompiler", "move_prover_and_sui_prover", "sui_move_analyzer_and_skry"),
        "focus_categories": ("upgrade_safety", "upgrade_compatibility", "access_control", "legacy_object_diff"),
        "z3_theorem_hint": "d2_d5_c3_upgrade_version_guard",
    },
    "micro_drain_rounding_accumulation": {
        "arm_id": "micro_drain_rounding_accumulation",
        "triplet": ("A1", "A2", "A4"),
        "tier": "Tier_1_SameChannel",
        "shared_channel": "Betrag",
        "channels": ("Betrag", "Position"),
        "prior_pulls": 1.0,
        "prior_reward_sum": 0.85,
        "recommended_frameworks": ("z3_cvc5_smt", "move_prover_and_sui_prover", "parallax_local_fork_superposition"),
        "focus_categories": ("accounting_arithmetic", "rounding_accumulation"),
        "z3_theorem_hint": "a1_a2_a4_rounding_and_shift",
    },
    "hot_potato_cross_pool_substitution": {
        "arm_id": "hot_potato_cross_pool_substitution",
        "triplet": ("D1", "B1", "F1"),
        "tier": "Tier_2_CausalChain",
        "shared_channel": "Betrag",
        "channels": ("Objekt", "Betrag", "Position"),
        "prior_pulls": 1.0,
        "prior_reward_sum": 0.86,
        "recommended_frameworks": ("move_prover_and_sui_prover", "certora_sui_prover", "z3_cvc5_smt"),
        "focus_categories": ("shared_state_ordering", "hot_potato_binding"),
        "z3_theorem_hint": "d1_b1_f1_hot_potato_pool_binding",
    },
    "wrapper_decimal_collateral_desync": {
        "arm_id": "wrapper_decimal_collateral_desync",
        "triplet": ("A3", "B4", "F4"),
        "tier": "Tier_3_CrossChannel",
        "shared_channel": "Betrag",
        "channels": ("Betrag", "Position", "Nachricht"),
        "prior_pulls": 1.0,
        "prior_reward_sum": 0.83,
        "recommended_frameworks": ("certora_sui_prover", "z3_cvc5_smt", "parallax_local_fork_superposition"),
        "focus_categories": ("decimal_normalization", "wrapper_collateral_desync"),
        "z3_theorem_hint": "a3_b4_f4_wrapper_decimal_parity",
    },
}


def get_taxonomy_reconciliation() -> dict[str, Any]:
    """Return explicit reconciliation of 30 classes, 24-node diagram, roles, E1/F2/F1, and 96 counts."""
    class_map = {c.class_id: c for c in DEFECT_CLASSES_30}
    primary_counts = {
        ch: sum(1 for c in DEFECT_CLASSES_30 if c.primary_channel == ch)
        for ch in CANONICAL_CHANNELS
    }
    primary_triplets_sum = sum(math.comb(n, 3) for n in primary_counts.values())
    historical_counts = {
        ch: len(HISTORICAL_SAME_CHANNEL_MEMBERSHIPS[ch])
        for ch in CANONICAL_CHANNELS
    }
    historical_mismatches: dict[str, list[str]] = {}
    for ch, members in HISTORICAL_SAME_CHANNEL_MEMBERSHIPS.items():
        mismatched = [
            cid
            for cid in members
            if ch not in (class_map[cid].primary_channel, *class_map[cid].secondary_channels)
        ]
        if mismatched:
            historical_mismatches[ch] = mismatched

    diagram_union = set(PRODUCER_IDS) | set(PROPAGATOR_IDS) | set(DIAGRAM_MONETIZER_IDS_7)
    return {
        "unique_class_count": len(class_map),
        "all_classes_present": sorted(class_map.keys())
        == [f"{grp}{idx}" for grp in "ABCDEF" for idx in range(1, 6)],
        "table_30_roles": {
            "Producer": len(TABLE_PRODUCER_IDS_13),
            "Propagator": len(TABLE_PROPAGATOR_IDS_10),
            "Monetizer": len(TABLE_MONETIZER_IDS_7),
            "ids_by_role": {
                "producer": list(TABLE_PRODUCER_IDS_13),
                "propagator": list(TABLE_PROPAGATOR_IDS_10),
                "monetizer": list(TABLE_MONETIZER_IDS_7),
            },
        },
        "diagram_24_roles": {
            "Producer": len(PRODUCER_IDS),
            "Propagator": len(PROPAGATOR_IDS),
            "Monetizer": len(DIAGRAM_MONETIZER_IDS_7),
            "unique_diagram_classes": len(diagram_union),
            "omitted_from_diagram": list(DIAGRAM_OMITTED_CLASSES),
            "legacy_code_monetizer_ids": list(MONETIZER_IDS),
            "legacy_code_overlap_with_producers": sorted(set(PRODUCER_IDS) & set(MONETIZER_IDS)),
            "note": (
                "doc_03 §4.2 table has 30 classes (13/10/7); §4.2 Mermaid diagram shows 24 core classes "
                "(9/8/7 with F5, omitting C1/C2/C5/D4/E3/E5). Legacy MONETIZER_IDS in Python had E1 "
                "instead of F5 (yielding 389 shared-channel chains); preserved for backwards compatibility."
            ),
        },
        "rank1_e1_f2_f1_role_reconciliation": PHASE_DEPENDENT_CAUSAL_OVERRIDES[("E1", "F2", "F1")],
        "channel_96_reconciliation": {
            "primary_only_member_counts": primary_counts,
            "primary_only_comb3_breakdown": {
                ch: math.comb(n, 3) for ch, n in primary_counts.items()
            },
            "primary_only_total": primary_triplets_sum,
            "primary_only_formula": "C(8,3) + 4*C(5,3) + C(2,3) = 56 + 10 + 10 + 10 + 10 + 0 = 96",
            "historical_member_counts": historical_counts,
            "historical_comb3_breakdown": CHANNEL_EXPECTED_SAME_TRIPLETS,
            "historical_total": sum(CHANNEL_EXPECTED_SAME_TRIPLETS.values()),
            "historical_formula": "C(7,3) + C(6,3) + C(6,3) + C(5,3) + C(5,3) + C(3,3) = 35 + 20 + 20 + 10 + 10 + 1 = 96",
            "historical_memberships": {
                ch: list(ids) for ch, ids in HISTORICAL_SAME_CHANNEL_MEMBERSHIPS.items()
            },
            "historical_secondary_channel_mismatches": historical_mismatches,
        },
    }


@dataclass(frozen=True)
class FourthDimensionContext:
    """4th Dimension composite context axis: Version & Integration Diff (doc_03 §5.2)."""

    old_version: str = "pkg:v17"
    new_version: str = "pkg:v18"
    integration_path: tuple[str, ...] = ("Pyth_Oracle_0x6", "DeepBook_FlashLoan", "NaviMarket_Liquidation")
    legacy_objects: tuple[str, ...] = ("NaviMarket", "Reserve")
    target_protocol: str = "NAVI_Prime_Composed_Cluster"

    @classmethod
    def coerce(
        cls,
        context: FourthDimensionContext | dict[str, Any] | str | None = None,
        *,
        old_version: str = "pkg:v17",
        new_version: str = "pkg:v18",
        integration_path: tuple[str, ...] | list[str] | str | None = None,
        legacy_objects: tuple[str, ...] | list[str] | str | None = None,
        target_protocol: str = "NAVI_Prime_Composed_Cluster",
    ) -> FourthDimensionContext:
        if isinstance(context, cls):
            return context
        if isinstance(context, str):
            return cls(
                old_version=old_version,
                new_version=new_version,
                integration_path=(context,),
                legacy_objects=tuple(legacy_objects) if isinstance(legacy_objects, (list, tuple)) else ("NaviMarket", "Reserve"),
                target_protocol=target_protocol,
            )
        raw = dict(context or {})
        ov = str(raw.get("old_version") or raw.get("old_package_version") or old_version)
        nv = str(raw.get("new_version") or raw.get("new_package_version") or new_version)
        tp = str(raw.get("target_protocol") or target_protocol)
        raw_path = raw.get("integration_path", raw.get("dependent_integrations", integration_path))
        if raw_path is None:
            norm_path = ("Pyth_Oracle_0x6", "DeepBook_FlashLoan", "NaviMarket_Liquidation")
        elif isinstance(raw_path, str):
            norm_path = tuple(p.strip() for p in raw_path.split("->") if p.strip()) or (raw_path.strip(),)
        else:
            norm_path = tuple(str(p).strip() for p in raw_path if str(p).strip())
        raw_legacy = raw.get("legacy_objects", raw.get("legacy_shared_objects", legacy_objects))
        if raw_legacy is None:
            norm_legacy = ("NaviMarket", "Reserve")
        elif isinstance(raw_legacy, str):
            norm_legacy = tuple(o.strip() for o in raw_legacy.split(",") if o.strip()) or (raw_legacy.strip(),)
        else:
            norm_legacy = tuple(str(o).strip() for o in raw_legacy if str(o).strip())
        return cls(
            old_version=ov,
            new_version=nv,
            integration_path=norm_path,
            legacy_objects=norm_legacy,
            target_protocol=tp,
        )

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "target_protocol": self.target_protocol,
            "old_version": self.old_version,
            "new_version": self.new_version,
            "integration_path": list(self.integration_path),
            "legacy_objects": sorted(self.legacy_objects),
        }

    def invalidation_key(self) -> str:
        encoded = json.dumps(self.canonical_payload(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:24]

    def context_digest(self, triplet: tuple[str, str, str] | None = None) -> str:
        payload = self.canonical_payload()
        if triplet is not None:
            payload["triplet"] = list(triplet)
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def mission_key(self, mission_id: str, triplet: tuple[str, str, str]) -> str:
        return f"{mission_id}::{self.context_digest(triplet)[:16]}"


def derive_4d_oracle_invariant(
    mission_id: str,
    triplet: tuple[str, str, str],
    strategy_arm: str,
    ctx: FourthDimensionContext,
) -> str:
    """Derive context-sensitive formal Move invariant from triplet, strategy arm, and 4D axis."""
    path_expr = " -> ".join(ctx.integration_path) if ctx.integration_path else "direct_call"
    legacy_expr = ", ".join(ctx.legacy_objects) if ctx.legacy_objects else "none"
    legacy_guard = " && ".join(
        f"obj_{idx}.version == {ctx.new_version!r}"
        for idx, _ in enumerate(ctx.legacy_objects[:3], 1)
    ) or "true"
    header = (
        f"/* 4D_CTX old={ctx.old_version} new={ctx.new_version} "
        f"path=[{path_expr}] legacy=[{legacy_expr}] arm={strategy_arm} */"
    )
    if mission_id == "MISSION-4D-001" or strategy_arm == "oracle_lag_liquidation_dust_flash":
        return (
            f"spec liquidate {{ {header} "
            f"ensures post_debt == 0 || post_debt >= min_liquidatable_dust_threshold; "
            f"requires clock.timestamp_ms - oracle.publish_time <= max_staleness_ms; "
            f"requires ({legacy_guard}); }}"
        )
    if mission_id == "MISSION-4D-002" or strategy_arm == "package_upgrade_legacy_object_diff":
        return (
            f"spec mutate_reserve {{ {header} "
            f"requires reserve.version == {ctx.new_version!r} && old_schema != {ctx.old_version!r}_unmigrated; "
            f"requires ({legacy_guard}); "
            f"ensures total_shares * share_price <= total_underlying_reserve; }}"
        )
    if mission_id == "MISSION-4D-003" or strategy_arm == "micro_drain_rounding_accumulation":
        return (
            f"spec redeem_and_redeposit {{ {header} "
            f"requires ({legacy_guard}); "
            f"ensures post_user_value <= pre_user_value - protocol_fees; "
            f"ensures cumulative_rounding_remainder == 0; }}"
        )
    if mission_id == "MISSION-4D-004" or strategy_arm == "hot_potato_cross_pool_substitution":
        return (
            f"spec settle_flash_receipt {{ {header} "
            f"requires receipt.pool_id == object::id(pool); "
            f"requires ({legacy_guard}); "
            f"ensures pool.reserve >= pre_pool_reserve + receipt.fee; }}"
        )
    return (
        f"spec verify_wrapper_collateral {{ {header} "
        f"requires ({legacy_guard}); "
        f"ensures normalized_collateral_usd(wrapper) == canonical_underlying_usd; }}"
    )


@dataclass(frozen=True)
class FourDimensionalAuditMission:
    """A prioritized Triplet + 4th-Dimension (Version x Integration Diff) audit mission."""

    mission_id: str
    tier: str  # "Tier_1_SameChannel" | "Tier_2_CausalChain" | "Tier_3_CrossChannel"
    triplet: tuple[str, str, str]
    shared_channel: str
    causal_edges: tuple[str, ...]
    version_diff_axis: dict[str, Any]
    bounty_quality_score: float
    oracle_invariant_rule: str
    recommended_framework: str
    mission_key: str = ""
    context_digest: str = ""
    invalidation_key: str = ""
    strategy_arm: str = ""
    phase_role_bindings: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class StrategyDispatchPlan:
    """Concrete runner dispatch plan separated from UCB1 strategy-family selection."""

    strategy_arm: str
    strategy_triplet: tuple[str, str, str]
    ucb_score: float
    selection_mode: str
    context_key: str
    mission_id: str
    mission_key: str
    invalidation_key: str
    target_channels: tuple[str, ...]
    derived_invariants: tuple[str, ...]
    framework_plan: tuple[dict[str, Any], ...]
    excluded_frameworks: tuple[dict[str, str], ...]
    runner_parameters: dict[str, Any]


@dataclass(frozen=True)
class FrameworkCapabilityEntry:
    """Orakel-Loch & Reliability card for each Move/Sui framework (doc_10 Page 3-4, 8)."""

    framework_id: str
    category: str
    native_move_sui: bool
    provides: str
    oracle_hole: str
    swarm_contribution: str
    served_classes: tuple[str, ...]
    reliability_score: float
    false_positive_rate: float


# Historical reference only. Never merge into FRAMEWORK_CAPABILITY_REGISTRY or dispatch.
HISTORICAL_EXCLUDED_FRAMEWORKS: tuple[FrameworkCapabilityEntry, ...] = (
    FrameworkCapabilityEntry(
        framework_id="belobog_issta26",
        category="Type-Guided Concolic Move Fuzzer",
        native_move_sui=True,
        provides="Type-valid PTB sequences, ability-aware state mutations, invariant breaches",
        oracle_hole="Knows only type validity, not economic invariants or cross-protocol rules",
        swarm_contribution="Synthesizes economic invariants and cross-protocol state oracles; abstracts breaches to defect classes",
        served_classes=("A3", "A4", "B1", "D1", "F1", "F3", "F4"),
        reliability_score=0.92,
        false_positive_rate=0.06,
    ),
)

FRAMEWORK_CAPABILITY_REGISTRY: tuple[FrameworkCapabilityEntry, ...] = (
    FrameworkCapabilityEntry(
        framework_id="move_prover_and_sui_prover",
        category="Formal Verification (Boogie / Z3)",
        native_move_sui=True,
        provides="Mathematical proof counterexamples and spec verification across all inputs",
        oracle_hole="Knows how to prove, but does not know which spec/invariant to write",
        swarm_contribution="Generates `#[mode(spec)]` / `spec` postconditions and interprets counterexamples",
        served_classes=("A1", "A2", "B1", "B3", "B5", "D2"),
        reliability_score=0.95,
        false_positive_rate=0.03,
    ),
    FrameworkCapabilityEntry(
        framework_id="certora_sui_prover",
        category="Rule-Based Formal Verification (CVL)",
        native_move_sui=True,
        provides="Cross-function conservation and rule verification",
        oracle_hole="Requires formal CVL rules derived from protocol economics",
        swarm_contribution="Compiles causal graph edges and triplet invariants into formal conservation rules",
        served_classes=("B1", "B4", "C1", "D2", "E1"),
        reliability_score=0.94,
        false_positive_rate=0.04,
    ),
    FrameworkCapabilityEntry(
        framework_id="sui_move_analyzer_and_skry",
        category="Static AST & Interprocedural Taint Slicer",
        native_move_sui=True,
        provides="Static warnings, capability flow, read/write taint slices",
        oracle_hole="High false-positive noise and no economic chaining",
        swarm_contribution="Triages, deduplicates via Sophia-3, and chains static warnings into Tier-2 causal triplets",
        served_classes=("C1", "C2", "C3", "C4", "C5", "D1", "D2", "D3"),
        reliability_score=0.86,
        false_positive_rate=0.18,
    ),
    FrameworkCapabilityEntry(
        framework_id="revela_decompiler",
        category="Move Bytecode Decompiler (Verichains)",
        native_move_sui=True,
        provides="Decompiled Move source from on-chain bytecode for upgraded/closed packages",
        oracle_hole="Translates bytecode without understanding semantic or version diff impact",
        swarm_contribution="Maps decompiled modules into the 4-Map Cartographer and diffs old vs. new package versions",
        served_classes=("D2", "D5", "C3"),
        reliability_score=0.91,
        false_positive_rate=0.05,
    ),
    FrameworkCapabilityEntry(
        framework_id="z3_cvc5_smt",
        category="SMT & Exact U256 Constraint Solver",
        native_move_sui=True,
        provides="Exact boundary inputs for rounding, shift, and liquidation thresholds",
        oracle_hole="Needs algebraic constraints extracted from Move arithmetic expressions",
        swarm_contribution="Extracts Q64.64 / u256 arithmetic formulas and solves for non-zero rounding drift",
        served_classes=("A1", "A2", "A3", "A4", "A5", "F2"),
        reliability_score=0.97,
        false_positive_rate=0.01,
    ),
    FrameworkCapabilityEntry(
        framework_id="parallax_local_fork_superposition",
        category="Parallel Dry-Run & Local Sui Fork-Farm Simulator",
        native_move_sui=True,
        provides="Parallel SimulateTransaction dry-runs + multi-step stateful fork verification",
        oracle_hole="Requires candidate PTB sequences and economic delta thresholds",
        swarm_contribution="Schedules top-ranked 4D Triplet missions and scores net anomalous extraction",
        served_classes=("E1", "E4", "F1", "F2", "F3", "F4"),
        reliability_score=0.96,
        false_positive_rate=0.02,
    ),
)


class ContextualBanditScheduler:
    """UCB1 Contextual Bandit over strategy families (doc_03 §5.3: 'Bandit statt Training').

    Initial values under `use_priors=True` (`pulls=1.0`, `reward_sum=0.83..0.92`) are explicitly
    tagged as prior seeds (`prior_pulls` / `prior_reward_sum`, `is_prior_only=True`), never as
    empirical verification findings (`empirical_pulls`, `empirical_reward_sum`).

    Authoritative SQLite store uses `state_id="python_strategy_bandit"` with ISO-8601 UTC
    `updated_at` (cleanly separated from Rust `"rust_ucb1_bandit"`). Default JSON mirror path
    is `data/memory/python_strategy_bandit.json` (never polluting `cognee_feedback.json`).
    """

    STATE_ID: str = "python_strategy_bandit"
    DEFAULT_JSON_MIRROR_FILENAME: str = "python_strategy_bandit.json"
    DEFAULT_FEEDBACK_JSON_PATH: Path = Path("data/memory/python_strategy_bandit.json")
    DEFAULT_GAMMA: float = float(_SCHED_UCB_GAMMA)
    CANONICAL_REWARD_WEIGHTS: tuple[float, float, float, float] = tuple(_SCHED_REWARD_WEIGHTS)
    CANONICAL_GATE_B_THRESHOLD: float = float(_SCHED_GATE_B_THRESHOLD)

    @staticmethod
    def evaluate_two_witness_posterior(
        prior: float = 0.15,
        sens1: float = 0.90,
        fpr1: float = 0.10,
        sens2: float = 0.90,
        fpr2: float = 0.10,
    ) -> dict[str, Any]:
        """Compute two-witness Bayesian posterior via `scheduler.compute_two_witness_posterior`
        and check Gate-B confirmation (`CANONICAL_GATE_B_THRESHOLD = 0.9346`)."""
        if _sched_compute_two_witness_posterior is not None:
            posterior = float(_sched_compute_two_witness_posterior(prior, sens1, fpr1, sens2, fpr2))
        else:
            p_v = max(0.0, min(1.0, float(prior)))
            p_not_v = 1.0 - p_v
            num = p_v * float(sens1) * float(sens2)
            den = num + p_not_v * float(fpr1) * float(fpr2)
            posterior = num / den if den > 0.0 else 0.0
        return {
            "posterior": posterior,
            "gate_b_threshold": float(_SCHED_GATE_B_THRESHOLD),
            "gate_b_confirmed": posterior >= float(_SCHED_GATE_B_THRESHOLD),
        }

    def __init__(
        self,
        exploration_c: float = 1.414,
        use_priors: bool = True,
        db_path: Path | str | None = None,
        feedback_json_path: Path | str | None = None,
        sqlite_conn: sqlite3.Connection | None = None,
        gamma: float = DEFAULT_GAMMA,
    ) -> None:
        self.exploration_c = float(exploration_c)
        self.gamma: float = float(gamma)
        self.use_priors = bool(use_priors)
        self.db_path = str(db_path) if db_path is not None else None
        self.default_json_path: Path = (
            Path(self.db_path).parent / self.DEFAULT_JSON_MIRROR_FILENAME
            if self.db_path and self.db_path != ":memory:"
            else self.DEFAULT_FEEDBACK_JSON_PATH
        )
        # Honor explicit caller-supplied feedback_json_path; otherwise keep JSON mirror on
        # python_strategy_bandit.json (only materialized when persistence is configured).
        self.feedback_json_path = Path(feedback_json_path) if feedback_json_path is not None else None
        self._sqlite_conn = sqlite_conn

        self.arms: dict[str, dict[str, float]] = self._new_arm_bucket()
        self.total_pulls: float = sum(s["pulls"] for s in self.arms.values())
        self.context_arms: dict[str, dict[str, dict[str, float]]] = {}
        self.context_total_pulls: dict[str, float] = {}
        self.invalidated_contexts: list[str] = []
        self.history: list[dict[str, Any]] = []

        if self._has_persistence():
            self._init_sqlite_schema()
            self.load_state()

    def _new_arm_bucket(self) -> dict[str, dict[str, float]]:
        bucket: dict[str, dict[str, float]] = {}
        for arm_id, spec in STRATEGY_ARM_SPECS.items():
            p_pulls = float(spec["prior_pulls"]) if self.use_priors else 0.0
            p_reward = float(spec["prior_reward_sum"]) if self.use_priors else 0.0
            bucket[arm_id] = {
                "pulls": p_pulls,
                "reward_sum": p_reward,
                "discounted_pulls": p_pulls,
                "discounted_reward_sum": p_reward,
                "prior_pulls": p_pulls,
                "prior_reward_sum": p_reward,
                "empirical_pulls": 0.0,
                "empirical_reward_sum": 0.0,
            }
        return bucket

    def _has_persistence(self) -> bool:
        return bool(
            self._sqlite_conn is not None
            or (self.db_path and self.db_path != ":memory:")
            or self.feedback_json_path is not None
        )

    @staticmethod
    def _coerce_context_key(context: FourthDimensionContext | dict[str, Any] | str | None) -> str | None:
        if context is None:
            return None
        if isinstance(context, FourthDimensionContext):
            return context.invalidation_key()
        if isinstance(context, dict):
            return FourthDimensionContext.coerce(context).invalidation_key()
        text = str(context).strip()
        return text or None

    def _resolve_bucket(
        self, context_key: str | None, *, create: bool = False
    ) -> tuple[dict[str, dict[str, float]], float]:
        if context_key is None:
            return self.arms, self.total_pulls
        if context_key not in self.context_arms:
            if not create:
                fresh = self._new_arm_bucket()
                return fresh, sum(s["pulls"] for s in fresh.values())
            fresh = self._new_arm_bucket()
            self.context_arms[context_key] = fresh
            self.context_total_pulls[context_key] = sum(s["pulls"] for s in fresh.values())
        return self.context_arms[context_key], self.context_total_pulls[context_key]

    @contextlib.contextmanager
    def _db_connection(self):
        if self._sqlite_conn is not None:
            yield self._sqlite_conn
            return
        if not self.db_path or self.db_path == ":memory:":
            yield None
            return
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
        finally:
            conn.close()

    def _init_sqlite_schema(self) -> None:
        with self._db_connection() as conn:
            if conn is None:
                return
            with conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS strategy_bandit_state (
                        state_id TEXT PRIMARY KEY,
                        state_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS strategy_bandit_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        arm_id TEXT NOT NULL,
                        raw_reward REAL NOT NULL,
                        clipped_reward REAL NOT NULL,
                        context_key TEXT NOT NULL,
                        mission_key TEXT NOT NULL,
                        provenance TEXT NOT NULL,
                        created_at REAL NOT NULL
                    );
                    """
                )

    def to_dict(self) -> dict[str, Any]:
        """Serialize complete scheduler state including prior vs empirical provenance."""
        return {
            "version": 1,
            "exploration_c": self.exploration_c,
            "gamma": self.gamma,
            "use_priors": self.use_priors,
            "total_pulls": self.total_pulls,
            "arms": {k: dict(v) for k, v in self.arms.items()},
            "context_arms": {
                ck: {ak: dict(av) for ak, av in bucket.items()}
                for ck, bucket in self.context_arms.items()
            },
            "context_total_pulls": dict(self.context_total_pulls),
            "invalidated_contexts": list(self.invalidated_contexts),
            "history": list(self.history[-200:]),
            "arm_provenance": {
                arm_id: {
                    "is_prior_only": abs(stats["empirical_pulls"]) <= 1e-12,
                    "prior_pulls": stats["prior_pulls"],
                    "empirical_pulls": stats["empirical_pulls"],
                    "empirical_mean_reward": (
                        round(stats["empirical_reward_sum"] / stats["empirical_pulls"], 4)
                        if stats["empirical_pulls"] > 0.0
                        else None
                    ),
                }
                for arm_id, stats in self.arms.items()
            },
        }

    def apply_state_dict(self, payload: dict[str, Any]) -> None:
        """Hydrate scheduler state from a serialized dictionary."""
        if not isinstance(payload, dict) or "arms" not in payload:
            return
        if "gamma" in payload:
            self.gamma = float(payload["gamma"])
        if "use_priors" in payload:
            self.use_priors = bool(payload["use_priors"])
        loaded_arms = payload.get("arms") or {}
        if isinstance(loaded_arms, dict) and loaded_arms:
            merged = self._new_arm_bucket()
            for arm_id, raw_stats in loaded_arms.items():
                if not isinstance(raw_stats, dict):
                    continue
                prior_p = float(raw_stats.get("prior_pulls", merged.get(arm_id, {}).get("prior_pulls", 0.0)))
                prior_r = float(raw_stats.get("prior_reward_sum", merged.get(arm_id, {}).get("prior_reward_sum", 0.0)))
                pulls = float(raw_stats.get("pulls", prior_p))
                rsum = float(raw_stats.get("reward_sum", prior_r))
                disc_p = float(raw_stats.get("discounted_pulls", pulls))
                disc_r = float(raw_stats.get("discounted_reward_sum", rsum))
                emp_p = float(raw_stats.get("empirical_pulls", max(0.0, pulls - prior_p)))
                emp_r = float(raw_stats.get("empirical_reward_sum", max(0.0, rsum - prior_r)))
                merged[arm_id] = {
                    "pulls": pulls,
                    "reward_sum": rsum,
                    "discounted_pulls": disc_p,
                    "discounted_reward_sum": disc_r,
                    "prior_pulls": prior_p,
                    "prior_reward_sum": prior_r,
                    "empirical_pulls": emp_p,
                    "empirical_reward_sum": emp_r,
                }
            self.arms = merged
            self.total_pulls = float(payload.get("total_pulls", sum(s["pulls"] for s in self.arms.values())))

        ctx_arms = payload.get("context_arms") or {}
        if isinstance(ctx_arms, dict):
            self.context_arms = {
                str(ck): {str(ak): {k: float(v) for k, v in av.items()} for ak, av in bucket.items()}
                for ck, bucket in ctx_arms.items()
                if isinstance(bucket, dict)
            }
        ctx_totals = payload.get("context_total_pulls") or {}
        if isinstance(ctx_totals, dict):
            self.context_total_pulls = {str(k): float(v) for k, v in ctx_totals.items()}
        inv = payload.get("invalidated_contexts") or []
        if isinstance(inv, list):
            self.invalidated_contexts = [str(x) for x in inv]
        hist = payload.get("history") or []
        if isinstance(hist, list):
            self.history = [dict(h) for h in hist if isinstance(h, dict)]

    def save_state(self) -> dict[str, Any]:
        """Persist scheduler state atomically to SQLite and/or JSON mirror if configured."""
        snapshot = self.to_dict()
        sqlite_saved = False
        json_saved = False
        now_iso = datetime.now(timezone.utc).isoformat()

        with self._db_connection() as conn:
            if conn is not None:
                self._init_sqlite_schema()
                with conn:
                    conn.execute(
                        """
                        INSERT INTO strategy_bandit_state (state_id, state_json, updated_at)
                        VALUES (?, ?, ?)
                        ON CONFLICT(state_id) DO UPDATE SET
                            state_json = excluded.state_json,
                            updated_at = excluded.updated_at
                        """,
                        (self.STATE_ID, json.dumps(snapshot, sort_keys=True), now_iso),
                    )
                sqlite_saved = True

        target_json_path: Path | None = self.feedback_json_path
        if target_json_path is None and self.db_path and self.db_path != ":memory:":
            target_json_path = self.default_json_path

        if target_json_path is not None:
            target_json_path.parent.mkdir(parents=True, exist_ok=True)
            store_data: dict[str, Any] = {}
            if target_json_path.exists():
                try:
                    loaded = json.loads(target_json_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        store_data = loaded
                except Exception:
                    store_data = {}
            store_data.setdefault("format", "Cognee-ECL-v1")
            store_data["timestamp"] = now_iso
            store_data["strategy_bandit"] = snapshot
            tmp_path = target_json_path.with_name(
                f"{target_json_path.name}.tmp.{os.getpid()}"
            )
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(store_data, fh, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, target_json_path)
            json_saved = True

        return {"sqlite_saved": sqlite_saved, "json_saved": json_saved}

    def load_state(self) -> bool:
        """Reload persisted scheduler state from SQLite (`python_strategy_bandit`, legacy fallback `default`) or JSON mirror."""
        loaded_from_sqlite = False
        with self._db_connection() as conn:
            if conn is not None:
                try:
                    row = conn.execute(
                        "SELECT state_json FROM strategy_bandit_state WHERE state_id = ?",
                        (self.STATE_ID,),
                    ).fetchone()
                    if row is None:
                        row = conn.execute(
                            "SELECT state_json FROM strategy_bandit_state WHERE state_id = ?",
                            ("default",),
                        ).fetchone()
                    if row is not None:
                        raw_json = row["state_json"] if isinstance(row, sqlite3.Row) else row[0]
                        self.apply_state_dict(json.loads(raw_json))
                        loaded_from_sqlite = True
                except sqlite3.Error:
                    pass
        if loaded_from_sqlite:
            return True

        read_json_path = self.feedback_json_path or (
            self.default_json_path if self.db_path and self.db_path != ":memory:" else None
        )
        if read_json_path is not None and read_json_path.exists():
            try:
                store_data = json.loads(read_json_path.read_text(encoding="utf-8"))
                if isinstance(store_data, dict) and isinstance(store_data.get("strategy_bandit"), dict):
                    self.apply_state_dict(store_data["strategy_bandit"])
                    return True
            except Exception:
                return False
        return False

    def select_arm_with_details(
        self, context: FourthDimensionContext | dict[str, Any] | str | None = None
    ) -> dict[str, Any]:
        """Select highest UCB1 strategy arm with full score, exploration & prior provenance details."""
        context_key = self._coerce_context_key(context)
        bucket, bucket_total = self._resolve_bucket(context_key, create=False)

        zero_pull_arms = [arm_id for arm_id, stats in bucket.items() if stats["pulls"] <= 0.0]
        disc_total = sum(float(s.get("discounted_pulls", s["pulls"])) for s in bucket.values())
        all_ucb: dict[str, dict[str, Any]] = {}
        for arm_id, stats in bucket.items():
            if stats["pulls"] <= 0.0:
                all_ucb[arm_id] = {
                    "ucb_score": float("inf"),
                    "mean_reward": 0.0,
                    "exploration_bonus": float("inf"),
                    "pulls": 0.0,
                    "empirical_pulls": stats["empirical_pulls"],
                    "prior_pulls": stats["prior_pulls"],
                    "is_prior_only": False,
                }
            else:
                eff_pulls = float(stats.get("discounted_pulls", stats["pulls"]))
                eff_reward = float(stats.get("discounted_reward_sum", stats["reward_sum"]))
                if eff_pulls <= 1e-12:
                    eff_pulls = stats["pulls"]
                    eff_reward = stats["reward_sum"]
                mean_reward = eff_reward / eff_pulls
                bonus = self.exploration_c * math.sqrt(
                    math.log(max(1.0, disc_total if disc_total > 0.0 else bucket_total)) / eff_pulls
                )
                ucb = round(mean_reward + bonus, 4)
                all_ucb[arm_id] = {
                    "ucb_score": ucb,
                    "mean_reward": round(mean_reward, 4),
                    "exploration_bonus": round(bonus, 4),
                    "pulls": stats["pulls"],
                    "empirical_pulls": stats["empirical_pulls"],
                    "prior_pulls": stats["prior_pulls"],
                    "is_prior_only": math.isclose(stats["empirical_pulls"], 0.0, abs_tol=1e-12),
                }

        if zero_pull_arms:
            chosen_arm = zero_pull_arms[0]
            mode = "zero_pull_exploration"
        else:
            chosen_arm = max(bucket.keys(), key=lambda a: all_ucb[a]["ucb_score"])
            chosen_stats = bucket[chosen_arm]
            mode = (
                "ucb1_with_priors"
                if math.isclose(chosen_stats["empirical_pulls"], 0.0, abs_tol=1e-12)
                else "ucb1_empirical"
            )

        chosen_entry = all_ucb[chosen_arm]
        return {
            "arm_id": chosen_arm,
            "ucb_score": chosen_entry["ucb_score"],
            "mean_reward": chosen_entry["mean_reward"],
            "exploration_bonus": chosen_entry["exploration_bonus"],
            "pulls": chosen_entry["pulls"],
            "empirical_pulls": chosen_entry["empirical_pulls"],
            "prior_pulls": chosen_entry["prior_pulls"],
            "is_prior_only": chosen_entry["is_prior_only"],
            "selection_mode": mode,
            "context_key": context_key or "global",
            "total_pulls": bucket_total,
            "all_arms_ucb": all_ucb,
        }

    def select_arm(
        self, context: FourthDimensionContext | dict[str, Any] | str | None = None
    ) -> tuple[str, float]:
        """Select highest UCB1 strategy family."""
        details = self.select_arm_with_details(context=context)
        return str(details["arm_id"]), float(details["ucb_score"])

    def record_reward(
        self,
        arm_id: str,
        reward: float,
        context: FourthDimensionContext | dict[str, Any] | str | None = None,
        mission_key: str = "",
        provenance: str = "empirical_execution",
    ) -> dict[str, Any]:
        """Update bandit arm with `[0, 1]`-clipped empirical outcome and persist state."""
        clipped = max(0.0, min(1.0, float(reward)))
        if arm_id not in self.arms:
            self.arms[arm_id] = {
                "pulls": 0.0,
                "reward_sum": 0.0,
                "discounted_pulls": 0.0,
                "discounted_reward_sum": 0.0,
                "prior_pulls": 0.0,
                "prior_reward_sum": 0.0,
                "empirical_pulls": 0.0,
                "empirical_reward_sum": 0.0,
            }
        for st in self.arms.values():
            st["discounted_pulls"] = float(st.get("discounted_pulls", st["pulls"])) * self.gamma
            st["discounted_reward_sum"] = float(st.get("discounted_reward_sum", st["reward_sum"])) * self.gamma
        self.arms[arm_id]["pulls"] += 1.0
        self.arms[arm_id]["reward_sum"] += clipped
        self.arms[arm_id]["discounted_pulls"] += 1.0
        self.arms[arm_id]["discounted_reward_sum"] += clipped
        self.arms[arm_id]["empirical_pulls"] += 1.0
        self.arms[arm_id]["empirical_reward_sum"] += clipped
        self.total_pulls += 1.0

        context_key = self._coerce_context_key(context)
        active_stats = self.arms[arm_id]
        if context_key is not None:
            bucket, _ = self._resolve_bucket(context_key, create=True)
            if arm_id not in bucket:
                bucket[arm_id] = {
                    "pulls": 0.0,
                    "reward_sum": 0.0,
                    "discounted_pulls": 0.0,
                    "discounted_reward_sum": 0.0,
                    "prior_pulls": 0.0,
                    "prior_reward_sum": 0.0,
                    "empirical_pulls": 0.0,
                    "empirical_reward_sum": 0.0,
                }
            for st in bucket.values():
                st["discounted_pulls"] = float(st.get("discounted_pulls", st["pulls"])) * self.gamma
                st["discounted_reward_sum"] = float(st.get("discounted_reward_sum", st["reward_sum"])) * self.gamma
            bucket[arm_id]["pulls"] += 1.0
            bucket[arm_id]["reward_sum"] += clipped
            bucket[arm_id]["discounted_pulls"] += 1.0
            bucket[arm_id]["discounted_reward_sum"] += clipped
            bucket[arm_id]["empirical_pulls"] += 1.0
            bucket[arm_id]["empirical_reward_sum"] += clipped
            self.context_total_pulls[context_key] = self.context_total_pulls.get(context_key, 0.0) + 1.0
            active_stats = bucket[arm_id]

        event = {
            "arm_id": arm_id,
            "raw_reward": float(reward),
            "clipped_reward": clipped,
            "context_key": context_key or "global",
            "mission_key": mission_key,
            "provenance": provenance,
            "created_at": time.time(),
        }
        self.history.append(event)
        if len(self.history) > 200:
            self.history = self.history[-200:]

        with self._db_connection() as conn:
            if conn is not None:
                self._init_sqlite_schema()
                with conn:
                    conn.execute(
                        """
                        INSERT INTO strategy_bandit_history
                        (arm_id, raw_reward, clipped_reward, context_key, mission_key, provenance, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            arm_id,
                            float(reward),
                            clipped,
                            event["context_key"],
                            mission_key,
                            provenance,
                            event["created_at"],
                        ),
                    )
        persistence = self.save_state() if self._has_persistence() else {"sqlite_saved": False, "json_saved": False}

        return {
            "arm_id": arm_id,
            "pulls": active_stats["pulls"],
            "mean_reward": round(active_stats["reward_sum"] / active_stats["pulls"], 4),
            "clipped_reward": clipped,
            "empirical_pulls": active_stats["empirical_pulls"],
            "prior_pulls": active_stats["prior_pulls"],
            "is_prior_only": False,
            "context_key": context_key or "global",
            "persistence": persistence,
        }

    def invalidate_context(
        self, context: FourthDimensionContext | dict[str, Any] | str
    ) -> dict[str, Any]:
        """Invalidate cached bandit state for a changed version/integration/legacy context."""
        context_key = self._coerce_context_key(context)
        removed = False
        if context_key and context_key in self.context_arms:
            del self.context_arms[context_key]
            self.context_total_pulls.pop(context_key, None)
            removed = True
        if context_key and context_key not in self.invalidated_contexts:
            self.invalidated_contexts.append(context_key)
        if self._has_persistence():
            self.save_state()
        return {"context_key": context_key, "invalidated": removed or bool(context_key)}


class TripletMatrixPrioritizer:
    """Computes the 3-Tier Triplet Matrix + 4th Dimension (Version x Integration Diff)."""

    def __init__(
        self,
        *,
        db_path: Path | str | None = None,
        feedback_json_path: Path | str | None = None,
        sqlite_conn: sqlite3.Connection | None = None,
        use_priors: bool = True,
        exploration_c: float = 1.414,
    ) -> None:
        self.class_map: dict[str, DefectClassSpec] = {c.class_id: c for c in DEFECT_CLASSES_30}
        self.bandit = ContextualBanditScheduler(
            exploration_c=exploration_c,
            use_priors=use_priors,
            db_path=db_path,
            feedback_json_path=feedback_json_path,
            sqlite_conn=sqlite_conn,
        )

    @staticmethod
    def get_taxonomy_reconciliation() -> dict[str, Any]:
        """Expose explicit reconciliation of 30 classes, 24 diagram nodes, roles, and 96 counts."""
        return get_taxonomy_reconciliation()

    @staticmethod
    def score_bounty_impact(
        technical_validity: float,
        economic_relevance: float,
        reproducibility: float,
        mainnet_proximity: float,
        integration_reach: float,
        capital_amplification: float,
        patch_resistance: float,
    ) -> float:
        """Compute the 7-Factor Bounty Impact & Oracle Quality Score (doc_10 Page 8)."""
        weights = (0.22, 0.20, 0.18, 0.12, 0.10, 0.10, 0.08)
        factors = (
            technical_validity,
            economic_relevance,
            reproducibility,
            mainnet_proximity,
            integration_reach,
            capital_amplification,
            patch_resistance,
        )
        return round(sum(w * max(0.0, min(1.0, f)) for w, f in zip(weights, factors)), 4)

    def _collect_tier1_triplets(self, tier1_mode: str = "primary_channel") -> list[dict[str, Any]]:
        """Generate all 96 actual Tier-1 Same-Channel triplets with explicit memberships."""
        entries: list[dict[str, Any]] = []
        if tier1_mode == "primary_channel":
            memberships = {
                ch: tuple(c.class_id for c in DEFECT_CLASSES_30 if c.primary_channel == ch)
                for ch in CANONICAL_CHANNELS
            }
            rule = "primary_channel_only"
        elif tier1_mode == "historical_35_20_20_10_10_1":
            memberships = HISTORICAL_SAME_CHANNEL_MEMBERSHIPS
            rule = "historical_balanced_35_20_20_10_10_1"
        else:
            raise ValueError(f"Unsupported tier1_mode: {tier1_mode}")

        for ch in CANONICAL_CHANNELS:
            members = memberships[ch]
            for c1, c2, c3 in itertools.combinations(members, 3):
                canonical_key = tuple(sorted((c1, c2, c3)))
                entries.append(
                    {
                        "canonical_key": canonical_key,
                        "triplet": (c1, c2, c3),
                        "tier": "Tier_1_SameChannel",
                        "channel": ch,
                        "channel_members": list(members),
                        "membership_rule": rule,
                        "member_primary_channels": [self.class_map[cid].primary_channel for cid in (c1, c2, c3)],
                        "member_static_roles": [self.class_map[cid].causal_role for cid in (c1, c2, c3)],
                    }
                )
        return entries

    def _collect_tier2_candidates(
        self,
        tier2_source: str = "legacy_code",
        include_phase_overrides: bool = True,
    ) -> list[dict[str, Any]]:
        """Generate Producer -> Propagator -> Monetizer chains sharing >=1 channel."""
        if tier2_source == "legacy_code":
            prods, props, mons = PRODUCER_IDS, PROPAGATOR_IDS, MONETIZER_IDS
        elif tier2_source == "diagram_24":
            prods, props, mons = PRODUCER_IDS, PROPAGATOR_IDS, DIAGRAM_MONETIZER_IDS_7
        elif tier2_source == "table_30":
            prods, props, mons = TABLE_PRODUCER_IDS_13, TABLE_PROPAGATOR_IDS_10, TABLE_MONETIZER_IDS_7
        else:
            raise ValueError(f"Unsupported tier2_source: {tier2_source}")

        candidates: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str, str]] = set()

        if include_phase_overrides:
            for triplet, meta in PHASE_DEPENDENT_CAUSAL_OVERRIDES.items():
                canonical_key = tuple(sorted(triplet))
                seen_keys.add(canonical_key)
                candidates.append(
                    {
                        "canonical_key": canonical_key,
                        "triplet": triplet,
                        "tier": "Tier_2_CausalChain",
                        "channel": meta["shared_channel"],
                        "phase_roles": list(meta["phase_dependent_roles"]),
                        "static_table_roles": list(meta["static_table_roles"]),
                        "phase_role_override": True,
                        "causal_edges": list(meta["causal_edges"]),
                        "rank_score": 1000,
                    }
                )

        for prod_id, prop_id, mon_id in itertools.product(prods, props, mons):
            if len({prod_id, prop_id, mon_id}) < 3:
                continue
            c_prod, c_prop, c_mon = (
                self.class_map[prod_id],
                self.class_map[prop_id],
                self.class_map[mon_id],
            )
            ch_prod = {c_prod.primary_channel, *c_prod.secondary_channels}
            ch_prop = {c_prop.primary_channel, *c_prop.secondary_channels}
            ch_mon = {c_mon.primary_channel, *c_mon.secondary_channels}
            shared = ch_prod & ch_prop & ch_mon
            if not shared:
                continue
            canonical_key = tuple(sorted((prod_id, prop_id, mon_id)))
            if canonical_key in seen_keys:
                continue
            seen_keys.add(canonical_key)
            shared_sorted = sorted(shared)
            score = len(shared) * 10
            if prod_id in ("E1", "A1", "D1", "D5"):
                score += 5
            if mon_id in ("F1", "F2", "F3"):
                score += 5
            candidates.append(
                {
                    "canonical_key": canonical_key,
                    "triplet": (prod_id, prop_id, mon_id),
                    "tier": "Tier_2_CausalChain",
                    "channel": shared_sorted[0],
                    "shared_channels": shared_sorted,
                    "phase_roles": ["producer", "propagator", "monetizer"],
                    "static_table_roles": [c_prod.causal_role, c_prop.causal_role, c_mon.causal_role],
                    "phase_role_override": False,
                    "causal_edges": ["PRODUCES_FAULT", "PROPAGATES_STATE_DRIFT", "MONETIZES_IMPACT"],
                    "rank_score": score,
                }
            )

        candidates.sort(key=lambda item: (-item["rank_score"], item["triplet"]))
        return candidates

    def generate_tier_catalog(
        self,
        *,
        tier1_mode: str = "primary_channel",
        tier2_source: str = "legacy_code",
        tier2_limit: int | None = None,
        tier3_limit: int | None = 400,
        include_phase_overrides: bool = True,
    ) -> dict[str, Any]:
        """Generate real, deduplicated Tier 1 / Tier 2 / Tier 3 triplets from C(30, 3) = 4,060."""
        all_ids = sorted(self.class_map.keys())
        all_4060 = list(itertools.combinations(all_ids, 3))

        tier1_entries = self._collect_tier1_triplets(tier1_mode=tier1_mode)
        tier1_keys = {entry["canonical_key"] for entry in tier1_entries}

        tier2_raw = self._collect_tier2_candidates(
            tier2_source=tier2_source,
            include_phase_overrides=include_phase_overrides,
        )
        tier2_dedup = [entry for entry in tier2_raw if entry["canonical_key"] not in tier1_keys]
        tier2_overlap_count = len(tier2_raw) - len(tier2_dedup)
        tier2_selected = tier2_dedup[:tier2_limit] if tier2_limit is not None else tier2_dedup
        tier2_keys = {entry["canonical_key"] for entry in tier2_selected}

        occupied_keys = tier1_keys | tier2_keys
        pure_cross_entries: list[dict[str, Any]] = []
        multi_channel_entries: list[dict[str, Any]] = []
        for comb in all_4060:
            if comb in occupied_keys:
                continue
            specs = [self.class_map[cid] for cid in comb]
            ch_sets = [{s.primary_channel, *s.secondary_channels} for s in specs]
            primary_set = {s.primary_channel for s in specs}
            shared_all = ch_sets[0] & ch_sets[1] & ch_sets[2]
            score = len(primary_set) * 20 + len({s.causal_role for s in specs}) * 10
            if not shared_all:
                score += 30
            if any(s.class_id in ("F1", "F2", "F3", "F4", "F5") for s in specs):
                score += 5
            entry = {
                "canonical_key": comb,
                "triplet": comb,
                "tier": "Tier_3_CrossChannel",
                "channel": " / ".join(sorted(primary_set)),
                "distinct_primary_channels": len(primary_set),
                "has_zero_common_channel": not bool(shared_all),
                "member_static_roles": [s.causal_role for s in specs],
                "rank_score": score,
            }
            if not shared_all:
                pure_cross_entries.append(entry)
            else:
                multi_channel_entries.append(entry)

        pure_cross_entries.sort(key=lambda item: (-item["rank_score"], item["triplet"]))
        multi_channel_entries.sort(key=lambda item: (-item["rank_score"], item["triplet"]))
        tier3_pool = pure_cross_entries + multi_channel_entries
        tier3_selected = tier3_pool[:tier3_limit] if tier3_limit is not None else tier3_pool

        all_generated_keys = (
            [e["canonical_key"] for e in tier1_entries]
            + [e["canonical_key"] for e in tier2_selected]
            + [e["canonical_key"] for e in tier3_selected]
        )
        return {
            "raw_comb_30_choose_3": len(all_4060),
            "tier1_mode": tier1_mode,
            "tier2_source": tier2_source,
            "tier1": tier1_entries,
            "tier2": tier2_selected,
            "tier3": tier3_selected,
            "counts": {
                "tier1_count": len(tier1_entries),
                "tier1_unique_count": len(tier1_keys),
                "tier2_raw_candidates_count": len(tier2_raw),
                "tier2_overlap_with_tier1_count": tier2_overlap_count,
                "tier2_deduplicated_available_count": len(tier2_dedup),
                "tier2_selected_count": len(tier2_selected),
                "tier3_pure_cross_channel_available_count": len(pure_cross_entries),
                "tier3_remaining_pool_count": len(tier3_pool),
                "tier3_selected_count": len(tier3_selected),
                "total_selected_unique_count": len(set(all_generated_keys)),
                "duplicate_count_across_tiers": len(all_generated_keys) - len(set(all_generated_keys)),
                "doc_approx_targets": {"tier1_exact": 96, "tier2_approx": 300, "tier3_approx": 400},
                "unverified_fixed_796_claimed": False,
            },
        }

    def compute_matrix_statistics(self) -> dict[str, Any]:
        """Verify combinatorics from doc_03/doc_10 with real tier generation and deduplication."""
        total_raw_triplets = math.comb(len(DEFECT_CLASSES_30), 3)  # 4,060
        tier1_same_channel = sum(CHANNEL_EXPECTED_SAME_TRIPLETS.values())  # 96

        # Tier 2: legacy Producer (9) x Propagator (8) x Monetizer (7) = 504 raw -> 389 shared-channel
        raw_p_p_m = len(PRODUCER_IDS) * len(PROPAGATOR_IDS) * len(MONETIZER_IDS)  # 504
        valid_causal_chains: list[tuple[str, str, str, str]] = []
        for prod_id, prop_id, mon_id in itertools.product(PRODUCER_IDS, PROPAGATOR_IDS, MONETIZER_IDS):
            if len({prod_id, prop_id, mon_id}) < 3:
                continue
            c_prod = self.class_map[prod_id]
            c_prop = self.class_map[prop_id]
            c_mon = self.class_map[mon_id]
            channels_prod = {c_prod.primary_channel, *c_prod.secondary_channels}
            channels_prop = {c_prop.primary_channel, *c_prop.secondary_channels}
            channels_mon = {c_mon.primary_channel, *c_mon.secondary_channels}
            shared = channels_prod & channels_prop & channels_mon
            if shared:
                valid_causal_chains.append((prod_id, prop_id, mon_id, sorted(shared)[0]))

        primary_catalog = self.generate_tier_catalog(
            tier1_mode="primary_channel",
            tier2_source="legacy_code",
            tier2_limit=None,
            tier3_limit=None,
        )
        diagram_catalog = self.generate_tier_catalog(
            tier1_mode="primary_channel",
            tier2_source="diagram_24",
            tier2_limit=None,
            tier3_limit=0,
        )
        table_catalog = self.generate_tier_catalog(
            tier1_mode="primary_channel",
            tier2_source="table_30",
            tier2_limit=None,
            tier3_limit=0,
        )
        historical_catalog = self.generate_tier_catalog(
            tier1_mode="historical_35_20_20_10_10_1",
            tier2_source="legacy_code",
            tier2_limit=None,
            tier3_limit=0,
        )

        return {
            "total_classes": len(DEFECT_CLASSES_30),
            "raw_comb_30_choose_3": total_raw_triplets,
            "tier1_same_channel_breakdown": CHANNEL_EXPECTED_SAME_TRIPLETS,
            "tier1_primary_channel_breakdown": PRIMARY_CHANNEL_EXPECTED_TRIPLETS,
            "tier1_same_channel_total": tier1_same_channel,
            "tier2_raw_producer_propagator_monetizer": raw_p_p_m,
            "tier2_filtered_causal_chains_count": len(valid_causal_chains),
            "tier3_cross_channel_protocol_paths_estimate": 400,
            "active_search_space_total": tier1_same_channel + len(valid_causal_chains) + 400,
            "search_space_reduction_pct": round(
                (1.0 - ((tier1_same_channel + len(valid_causal_chains) + 400) / total_raw_triplets)) * 100.0,
                2,
            ),
            "deduplication_verification": {
                "primary_tier1_generated_count": primary_catalog["counts"]["tier1_count"],
                "historical_tier1_generated_count": historical_catalog["counts"]["tier1_count"],
                "legacy_tier2_overlap_with_primary_tier1": primary_catalog["counts"]["tier2_overlap_with_tier1_count"],
                "legacy_tier2_deduplicated_count": primary_catalog["counts"]["tier2_deduplicated_available_count"],
                "historical_tier2_overlap_with_tier1": historical_catalog["counts"]["tier2_overlap_with_tier1_count"],
                "historical_tier2_deduplicated_count": historical_catalog["counts"]["tier2_deduplicated_available_count"],
                "diagram24_tier2_raw_count": diagram_catalog["counts"]["tier2_raw_candidates_count"],
                "diagram24_tier2_deduplicated_count": diagram_catalog["counts"]["tier2_deduplicated_available_count"],
                "table30_tier2_raw_count": table_catalog["counts"]["tier2_raw_candidates_count"],
                "table30_tier2_deduplicated_count": table_catalog["counts"]["tier2_deduplicated_available_count"],
                "tier3_pure_cross_channel_deduplicated_count": primary_catalog["counts"]["tier3_pure_cross_channel_available_count"],
                "deduplicated_tier1_plus_tier2_total": (
                    primary_catalog["counts"]["tier1_count"]
                    + primary_catalog["counts"]["tier2_deduplicated_available_count"]
                ),
                "duplicate_count_across_tiers": primary_catalog["counts"]["duplicate_count_across_tiers"],
                "unverified_fixed_796_claimed": False,
            },
            "taxonomy_reconciliation": get_taxonomy_reconciliation(),
            "top_ranked_triplet": {
                "triplet": ["E1", "F2", "F1"],
                "title": "Oracle-Lag (E1) -> Liquidation-Dust (F2) -> Flash-Loan Capital (F1)",
                "shared_channel": "Position/Betrag",
                "phase_dependent_roles": ["producer", "propagator", "monetizer"],
                "static_table_roles": ["producer", "monetizer", "monetizer"],
                "causal_edges": [
                    "PRODUCES_MISPRICING",
                    "MASKS_WITH_DUST",
                    "MONETIZES_VIA_FLASH_LOAN",
                ],
            },
        }

    def generate_top_4d_missions(
        self,
        old_version: str = "pkg:v17",
        new_version: str = "pkg:v18",
        target_protocol: str = "NAVI_Prime_Composed_Cluster",
        integration_path: tuple[str, ...] | list[str] | str | None = None,
        legacy_objects: tuple[str, ...] | list[str] | str | None = None,
        strategy_arm: str | None = None,
    ) -> list[FourDimensionalAuditMission]:
        """Generate top-ranked 4D Audit Missions bound to the composite 4th-dimension context."""
        def _build_mission(
            mission_id: str,
            tier: str,
            triplet: tuple[str, str, str],
            shared_channel: str,
            causal_edges: tuple[str, ...],
            default_integrations: tuple[str, ...],
            default_legacy: tuple[str, ...],
            score: float,
            rec_framework: str,
            arm_name: str,
            phase_roles: dict[str, str],
        ) -> FourDimensionalAuditMission:
            ctx = FourthDimensionContext.coerce(
                old_version=old_version,
                new_version=new_version,
                target_protocol=target_protocol,
                integration_path=integration_path if integration_path is not None else default_integrations,
                legacy_objects=legacy_objects if legacy_objects is not None else default_legacy,
            )
            inv_key = ctx.invalidation_key()
            ctx_digest = ctx.context_digest(triplet=triplet)
            m_key = ctx.mission_key(mission_id, triplet)
            return FourDimensionalAuditMission(
                mission_id=mission_id,
                tier=tier,
                triplet=triplet,
                shared_channel=shared_channel,
                causal_edges=causal_edges,
                version_diff_axis={
                    "target_protocol": ctx.target_protocol,
                    "old_version": ctx.old_version,
                    "new_version": ctx.new_version,
                    "old_package_version": ctx.old_version,
                    "new_package_version": ctx.new_version,
                    "integration_path": list(ctx.integration_path),
                    "legacy_objects": list(ctx.legacy_objects),
                    "dependent_integrations": list(ctx.integration_path),
                    "legacy_shared_objects": list(ctx.legacy_objects),
                    "context_digest": ctx_digest,
                    "invalidation_key": inv_key,
                },
                bounty_quality_score=score,
                oracle_invariant_rule=derive_4d_oracle_invariant(mission_id, triplet, arm_name, ctx),
                recommended_framework=rec_framework,
                mission_key=m_key,
                context_digest=ctx_digest,
                invalidation_key=inv_key,
                strategy_arm=arm_name,
                phase_role_bindings=phase_roles,
            )

        missions = [
            _build_mission(
                mission_id="MISSION-4D-001",
                tier="Tier_2_CausalChain",
                triplet=("E1", "F2", "F1"),
                shared_channel="Position",
                causal_edges=(
                    "PRODUCES_MISPRICING",
                    "MASKS_WITH_DUST",
                    "MONETIZES_VIA_FLASH_LOAN",
                ),
                default_integrations=("Pyth_Oracle_0x6", "DeepBook_FlashLoan", "NaviMarket_Liquidation"),
                default_legacy=("NaviMarket", "Reserve"),
                score=self.score_bounty_impact(0.95, 0.96, 0.92, 0.90, 0.94, 0.95, 0.88),
                rec_framework="parallax_local_fork_superposition + z3_cvc5_smt",
                arm_name="oracle_lag_liquidation_dust_flash",
                phase_roles={"E1": "producer", "F2": "propagator(static:monetizer)", "F1": "monetizer"},
            ),
            _build_mission(
                mission_id="MISSION-4D-002",
                tier="Tier_2_CausalChain",
                triplet=("D2", "D5", "C3"),
                shared_channel="Objekt",
                causal_edges=(
                    "PROPAGATES_ACCOUNTING_DRIFT",
                    "ENABLES_CAPITAL_AMPLIFICATION",
                ),
                default_integrations=("Legacy_SharedObject_Position", "Upgraded_Reserve_v18", "Vault_Router"),
                default_legacy=("SharedPool_v17", "Position_v17"),
                score=self.score_bounty_impact(0.93, 0.91, 0.90, 0.92, 0.89, 0.86, 0.92),
                rec_framework="revela_decompiler + move_prover_and_sui_prover",
                arm_name="package_upgrade_legacy_object_diff",
                phase_roles={"D2": "propagator", "D5": "producer", "C3": "producer(boundary_bypass)"},
            ),
            _build_mission(
                mission_id="MISSION-4D-003",
                tier="Tier_1_SameChannel",
                triplet=("A1", "A2", "A4"),
                shared_channel="Betrag",
                causal_edges=(
                    "PROPAGATES_ACCOUNTING_DRIFT",
                    "MONETIZES_VIA_FLASH_LOAN",
                ),
                default_integrations=("Redeem_Swap_Redeposit_Sequence", "Multi_Decimal_Wrapper_Coin"),
                default_legacy=("Reserve_Share_Supply",),
                score=self.score_bounty_impact(0.91, 0.89, 0.95, 0.88, 0.85, 0.90, 0.86),
                rec_framework="z3_cvc5_smt + move_prover_and_sui_prover",
                arm_name="micro_drain_rounding_accumulation",
                phase_roles={"A1": "producer", "A2": "producer", "A4": "monetizer"},
            ),
            _build_mission(
                mission_id="MISSION-4D-004",
                tier="Tier_2_CausalChain",
                triplet=("D1", "B1", "F1"),
                shared_channel="Betrag",
                causal_edges=(
                    "ENABLES_CAPITAL_AMPLIFICATION",
                    "MONETIZES_VIA_FLASH_LOAN",
                ),
                default_integrations=("FlashReceipt_HotPotato", "Sibling_Shared_Pool"),
                default_legacy=("Pool_A", "Pool_B"),
                score=self.score_bounty_impact(0.94, 0.93, 0.91, 0.87, 0.88, 0.94, 0.85),
                rec_framework="move_prover_and_sui_prover + certora_sui_prover",
                arm_name="hot_potato_cross_pool_substitution",
                phase_roles={"D1": "producer", "B1": "propagator", "F1": "monetizer"},
            ),
        ]

        if strategy_arm == "wrapper_decimal_collateral_desync":
            missions.insert(
                0,
                _build_mission(
                    mission_id="MISSION-4D-005",
                    tier="Tier_3_CrossChannel",
                    triplet=("A3", "B4", "F4"),
                    shared_channel="Betrag",
                    causal_edges=(
                        "PRODUCES_DECIMAL_DRIFT",
                        "PROPAGATES_DOUBLE_COUNTING",
                        "MONETIZES_WRAPPER_DESYNC",
                    ),
                    default_integrations=("Bridged_Coin_Wrapper", "Cross_Reserve_Collateral", "Lending_Pool"),
                    default_legacy=("WrappedVault", "CollateralRegistry"),
                    score=self.score_bounty_impact(0.92, 0.90, 0.91, 0.88, 0.90, 0.89, 0.87),
                    rec_framework="certora_sui_prover + z3_cvc5_smt",
                    arm_name="wrapper_decimal_collateral_desync",
                    phase_roles={"A3": "producer", "B4": "propagator", "F4": "monetizer"},
                ),
            )
            missions = missions[:4]
        elif strategy_arm in STRATEGY_ARM_SPECS:
            missions.sort(key=lambda m: (0 if m.strategy_arm == strategy_arm else 1, m.mission_id))

        return missions

    @staticmethod
    def is_mission_valid_for_context(
        mission: FourDimensionalAuditMission,
        current_context: FourthDimensionContext | dict[str, Any],
    ) -> dict[str, Any]:
        """Verify whether a cached 4D mission remains valid under the current 4D context."""
        ctx = FourthDimensionContext.coerce(current_context)
        axis = mission.version_diff_axis
        changed_axes: list[str] = []
        if str(axis.get("old_version") or axis.get("old_package_version", "")) != ctx.old_version:
            changed_axes.append("old_version")
        if str(axis.get("new_version") or axis.get("new_package_version", "")) != ctx.new_version:
            changed_axes.append("new_version")
        if list(axis.get("integration_path") or axis.get("dependent_integrations") or []) != list(ctx.integration_path):
            changed_axes.append("integration_path")
        if sorted(str(x) for x in (axis.get("legacy_objects") or axis.get("legacy_shared_objects") or [])) != sorted(ctx.legacy_objects):
            changed_axes.append("legacy_objects")
        if str(axis.get("target_protocol", "")) != ctx.target_protocol:
            changed_axes.append("target_protocol")

        expected_key = ctx.invalidation_key()
        mission_key = mission.invalidation_key or str(axis.get("invalidation_key", ""))
        valid = (not changed_axes) and (mission_key == expected_key)
        return {
            "valid": valid,
            "reason": "context_match" if valid else f"invalidated_due_to:{','.join(changed_axes) or 'digest_mismatch'}",
            "changed_axes": changed_axes,
            "mission_invalidation_key": mission_key,
            "expected_invalidation_key": expected_key,
        }

    def build_strategy_dispatch_plan(
        self,
        context_4d: FourthDimensionContext | dict[str, Any] | None = None,
        *,
        strategy_arm: str | None = None,
        available_frameworks: set[str] | tuple[str, ...] | list[str] | None = None,
        exclude_belobog: bool = True,
    ) -> StrategyDispatchPlan:
        """Select UCB1 strategy arm and map it cleanly to separate framework/runner parameters."""
        ctx = FourthDimensionContext.coerce(context_4d)
        if strategy_arm is not None:
            if strategy_arm not in STRATEGY_ARM_SPECS:
                raise ValueError(f"Unknown strategy_arm: {strategy_arm}")
            details = self.bandit.select_arm_with_details(context=ctx)
            chosen_arm = strategy_arm
            arm_info = details["all_arms_ucb"][chosen_arm]
            ucb_score = float(arm_info["ucb_score"])
            selection_mode = "explicit_strategy_override"
        else:
            details = self.bandit.select_arm_with_details(context=ctx)
            chosen_arm = str(details["arm_id"])
            ucb_score = float(details["ucb_score"])
            selection_mode = str(details["selection_mode"])

        spec = STRATEGY_ARM_SPECS[chosen_arm]
        triplet = tuple(spec["triplet"])
        missions = self.generate_top_4d_missions(
            old_version=ctx.old_version,
            new_version=ctx.new_version,
            target_protocol=ctx.target_protocol,
            integration_path=ctx.integration_path,
            legacy_objects=ctx.legacy_objects,
            strategy_arm=chosen_arm,
        )
        matched_mission = next((m for m in missions if m.strategy_arm == chosen_arm), missions[0])

        registry_map = {entry.framework_id: entry for entry in FRAMEWORK_CAPABILITY_REGISTRY}
        allowed_set = set(available_frameworks) if available_frameworks is not None else None
        framework_plan: list[dict[str, Any]] = []
        excluded_frameworks: list[dict[str, str]] = []

        candidate_fw_ids = list(spec["recommended_frameworks"])
        if ctx.old_version != ctx.new_version and "revela_decompiler" not in candidate_fw_ids:
            candidate_fw_ids.append("revela_decompiler")

        for fw_id in candidate_fw_ids:
            entry = registry_map.get(fw_id)
            if entry is None:
                continue
            if exclude_belobog and fw_id == "belobog_issta26":
                excluded_frameworks.append(
                    {"framework_id": fw_id, "reason": "excluded_under_zero_belobog_active_execution_policy"}
                )
                continue
            if allowed_set is not None and fw_id not in allowed_set:
                excluded_frameworks.append(
                    {"framework_id": fw_id, "reason": "not_in_available_frameworks_filter"}
                )
                continue
            overlap_classes = sorted(set(triplet) & set(entry.served_classes))
            framework_plan.append(
                {
                    "framework_id": entry.framework_id,
                    "category": entry.category,
                    "served_strategy_classes": overlap_classes,
                    "oracle_hole_filled": entry.swarm_contribution,
                    "reliability_score": entry.reliability_score,
                    "justification": (
                        f"Selected for strategy '{chosen_arm}' ({'/'.join(triplet)}) "
                        f"covering classes {overlap_classes or list(triplet)} under 4D diff "
                        f"{ctx.old_version}->{ctx.new_version}."
                    ),
                }
            )

        derived_invariants = (
            matched_mission.oracle_invariant_rule,
            f"invariant_4d_version_bound: {ctx.old_version} -> {ctx.new_version} on [{', '.join(ctx.legacy_objects)}]",
        )
        runner_parameters: dict[str, Any] = {
            "strategy_arm": chosen_arm,
            "target_classes": list(triplet),
            "target_channels": list(spec["channels"]),
            "focus_categories": list(spec["focus_categories"]),
            "z3_theorem_hint": spec["z3_theorem_hint"],
            "old_version": ctx.old_version,
            "new_version": ctx.new_version,
            "integration_path": list(ctx.integration_path),
            "legacy_objects": list(ctx.legacy_objects),
            "target_protocol": ctx.target_protocol,
            "max_staleness_ms": 15_000,
            "min_dust_threshold_mist": 100_000,
            "derived_invariants": list(derived_invariants),
        }

        return StrategyDispatchPlan(
            strategy_arm=chosen_arm,
            strategy_triplet=triplet,
            ucb_score=ucb_score,
            selection_mode=selection_mode,
            context_key=ctx.invalidation_key(),
            mission_id=matched_mission.mission_id,
            mission_key=matched_mission.mission_key,
            invalidation_key=matched_mission.invalidation_key,
            target_channels=tuple(spec["channels"]),
            derived_invariants=derived_invariants,
            framework_plan=tuple(framework_plan),
            excluded_frameworks=tuple(excluded_frameworks),
            runner_parameters=runner_parameters,
        )

    def normalize_and_attribute_outcome(
        self,
        dispatch_plan: StrategyDispatchPlan,
        raw_outcome: dict[str, Any],
        *,
        provenance: str = "empirical_isolated_execution",
        record_reward: bool = True,
    ) -> dict[str, Any]:
        """Normalize raw execution output and attribute `[0, 1]` reward strictly to the chosen arm."""
        matched_findings = int(raw_outcome.get("matched_findings_count", 0) or 0)
        z3_sat = bool(raw_outcome.get("z3_counterexample_found", False))
        z3_witness = raw_outcome.get("z3_witness")
        reproduced_fork = bool(raw_outcome.get("reproduced_on_fork", False))
        anomalous_usd = float(raw_outcome.get("anomalous_extraction_usd", 0.0) or 0.0)
        false_positive = bool(raw_outcome.get("false_positive", False))
        execution_error = bool(raw_outcome.get("execution_error", False))
        vacuous = bool(raw_outcome.get("vacuous_requires_check", False))
        ungrounded = bool(raw_outcome.get("ungrounded_template", False))
        exec_status = str(raw_outcome.get("execution_status", "") or "").strip()
        non_actionable_status = exec_status in {
            "NotApplicable",
            "ToolUnavailable",
            "Timeout",
            "MODEL_TEMPLATE_UNGROUNDED",
        }
        explicit_reward = raw_outcome.get("explicit_reward")

        # Grounded non-vacuous witness check (AGENTS.md §4.4): bare `z3_sat` alone without
        # fork replay or a concrete grounded witness + matched AST/Move candidate earns 0.0.
        has_grounded_non_vacuous_witness = (
            z3_sat
            and not vacuous
            and not ungrounded
            and not non_actionable_status
            and (reproduced_fork or (bool(z3_witness) and matched_findings > 0))
        )

        if explicit_reward is not None:
            raw_reward = float(explicit_reward)
        elif execution_error or false_positive or vacuous or ungrounded or non_actionable_status:
            raw_reward = 0.0
        else:
            raw_reward = 0.0
            if reproduced_fork or anomalous_usd > 0.0:
                raw_reward += 0.50
            if has_grounded_non_vacuous_witness:
                raw_reward += 0.35
            if matched_findings > 0:
                raw_reward += min(0.25, 0.15 + 0.05 * (matched_findings - 1))

        clipped_reward = round(max(0.0, min(1.0, raw_reward)), 4)
        bandit_update = None
        if record_reward:
            bandit_update = self.bandit.record_reward(
                arm_id=dispatch_plan.strategy_arm,
                reward=clipped_reward,
                context=dispatch_plan.context_key,
                mission_key=dispatch_plan.mission_key,
                provenance=provenance,
            )

        return {
            "strategy_arm": dispatch_plan.strategy_arm,
            "mission_id": dispatch_plan.mission_id,
            "mission_key": dispatch_plan.mission_key,
            "context_key": dispatch_plan.context_key,
            "matched_findings_count": matched_findings,
            "z3_counterexample_found": z3_sat,
            "reproduced_on_fork": reproduced_fork,
            "anomalous_extraction_usd": anomalous_usd,
            "false_positive": false_positive,
            "execution_error": execution_error,
            "raw_reward": raw_reward,
            "normalized_reward": clipped_reward,
            "provenance": provenance,
            "bandit_update": bandit_update,
        }
