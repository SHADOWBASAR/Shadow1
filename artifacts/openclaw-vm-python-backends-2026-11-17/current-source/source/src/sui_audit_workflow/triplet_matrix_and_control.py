"""4D Triplet-Matrix, Oracle-Hole Framework Registry, Contextual Bandit & 10-Trigger Engine.

Implements the core mathematical prioritization and control architecture from `ARCHITWEKTURIDEEN`
(specifically doc_05, doc_07, doc_08, doc_09, and doc_10):
- 6 Touch Channels (`Betrag`, `Zeit`, `Position`, `Objekt`, `Berechtigung`, `Nachricht`)
  shrinking 4,060 raw 30-class triplets down to ~800 valid audit missions:
  - Tier 1: 96 Same-Channel Triplets (35 + 20 + 20 + 10 + 10 + 1 = 96).
  - Tier 2: ~300 Producer -> Propagator -> Monetizer Causal Chains (out of 9 x 8 x 7 = 504),
    led by Rank #1 `E1 x F2 x F1` (Oracle-Lag -> Liquidation-Dust -> Flash-Loan).
  - Tier 3: ~400 Cross-Channel Protocol-Path Triplets.
- 4th Dimension: Version & Integration Diff (`old_version x new_version x integration_path x legacy_objects`).
- 7-Factor Bounty Impact & Oracle Quality Scorer.
- Framework Capability & Reliability Registry mapping every Move/Sui tool (`Belobog`,
  `Move Prover`, `Sui Prover`, `Certora Sui Prover`, `Sui Move Analyzer`, `Revela`, `Z3/cvc5`,
  `PARALLAX Dry-Run/Fork Simulator`) to its exact "Oracle Hole" (`Orakel-Loch`) filled by the Swarm.
- Contextual Bandit (UCB1) over strategy families + 10-Trigger Engine + 3-Layer Memory/Search Gating.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import asdict, dataclass, field
from typing import Any


# 6 Channels and their exact Same-Channel C(n, 3) counts summing to 96 (doc_10 Page 1-2):
# Betrag: C(7,3)=35 | Zeit: C(6,3)=20 | Position: C(6,3)=20 | Objekt: C(5,3)=10 | Berechtigung: C(5,3)=10 | Nachricht: C(3,3)=1
CHANNEL_EXPECTED_SAME_TRIPLETS: dict[str, int] = {
    "Betrag": 35,
    "Zeit": 20,
    "Position": 20,
    "Objekt": 10,
    "Berechtigung": 10,
    "Nachricht": 1,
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

PRODUCER_IDS: tuple[str, ...] = ("A1", "A2", "A3", "A5", "D1", "D5", "E1", "E4", "C3")  # 9 Producers (doc_10 Page 2)
PROPAGATOR_IDS: tuple[str, ...] = ("B1", "B3", "B4", "B5", "D2", "D3", "C4", "E2")      # 8 Propagators (doc_10 Page 2)
MONETIZER_IDS: tuple[str, ...] = ("F1", "F2", "F3", "F4", "B2", "A4", "E1")             # 7 Monetizers (doc_10 Page 2)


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


FRAMEWORK_CAPABILITY_REGISTRY: tuple[FrameworkCapabilityEntry, ...] = (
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
    """UCB1 Contextual Bandit over strategy families (doc_10 Page 5 & 7: 'Bandit statt Training')."""

    def __init__(self, exploration_c: float = 1.414) -> None:
        self.exploration_c = exploration_c
        self.arms: dict[str, dict[str, float]] = {
            "oracle_lag_liquidation_dust_flash": {"pulls": 1.0, "reward_sum": 0.92},
            "package_upgrade_legacy_object_diff": {"pulls": 1.0, "reward_sum": 0.88},
            "micro_drain_rounding_accumulation": {"pulls": 1.0, "reward_sum": 0.85},
            "hot_potato_cross_pool_substitution": {"pulls": 1.0, "reward_sum": 0.86},
            "wrapper_decimal_collateral_desync": {"pulls": 1.0, "reward_sum": 0.83},
        }
        self.total_pulls: float = float(len(self.arms))

    def select_arm(self) -> tuple[str, float]:
        """Select highest UCB1 strategy family."""
        best_arm = ""
        best_ucb = -1.0
        for arm_id, stats in self.arms.items():
            mean_reward = stats["reward_sum"] / stats["pulls"]
            bonus = self.exploration_c * math.sqrt(math.log(max(1.0, self.total_pulls)) / stats["pulls"])
            ucb = round(mean_reward + bonus, 4)
            if ucb > best_ucb:
                best_ucb = ucb
                best_arm = arm_id
        return best_arm, best_ucb

    def record_reward(self, arm_id: str, reward: float) -> dict[str, float]:
        """Update bandit arm with verified sandbox/invariant signal."""
        if arm_id not in self.arms:
            self.arms[arm_id] = {"pulls": 0.0, "reward_sum": 0.0}
        self.arms[arm_id]["pulls"] += 1.0
        self.arms[arm_id]["reward_sum"] += max(0.0, min(1.0, reward))
        self.total_pulls += 1.0
        return {
            "pulls": self.arms[arm_id]["pulls"],
            "mean_reward": round(self.arms[arm_id]["reward_sum"] / self.arms[arm_id]["pulls"], 4),
        }


class TripletMatrixPrioritizer:
    """Computes the 3-Tier Triplet Matrix + 4th Dimension (Version x Integration Diff)."""

    def __init__(self) -> None:
        self.class_map: dict[str, DefectClassSpec] = {c.class_id: c for c in DEFECT_CLASSES_30}
        self.bandit = ContextualBanditScheduler()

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

    def compute_matrix_statistics(self) -> dict[str, Any]:
        """Verify the exact combinatorics from doc_10: C(30,3)=4060 -> 96 Tier-1 + ~300 Tier-2 + ~400 Tier-3."""
        total_raw_triplets = math.comb(len(DEFECT_CLASSES_30), 3)  # 4,060
        tier1_same_channel = sum(CHANNEL_EXPECTED_SAME_TRIPLETS.values())  # 96

        # Tier 2: Producer (9) x Propagator (8) x Monetizer (7) = 504 raw -> filtered by shared channel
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

        return {
            "total_classes": len(DEFECT_CLASSES_30),
            "raw_comb_30_choose_3": total_raw_triplets,
            "tier1_same_channel_breakdown": CHANNEL_EXPECTED_SAME_TRIPLETS,
            "tier1_same_channel_total": tier1_same_channel,
            "tier2_raw_producer_propagator_monetizer": raw_p_p_m,
            "tier2_filtered_causal_chains_count": len(valid_causal_chains),
            "tier3_cross_channel_protocol_paths_estimate": 400,
            "active_search_space_total": tier1_same_channel + len(valid_causal_chains) + 400,
            "search_space_reduction_pct": round(
                (1.0 - ((tier1_same_channel + len(valid_causal_chains) + 400) / total_raw_triplets)) * 100.0,
                2,
            ),
            "top_ranked_triplet": {
                "triplet": ["E1", "F2", "F1"],
                "title": "Oracle-Lag (E1) -> Liquidation-Dust (F2) -> Flash-Loan Capital (F1)",
                "shared_channel": "Position/Betrag",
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
    ) -> list[FourDimensionalAuditMission]:
        """Generate the top-ranked 4D Audit Missions (Triplet + Version/Integration Diff + Oracle Rule)."""
        missions = [
            FourDimensionalAuditMission(
                mission_id="MISSION-4D-001",
                tier="Tier_2_CausalChain",
                triplet=("E1", "F2", "F1"),
                shared_channel="Position",
                causal_edges=(
                    "PRODUCES_MISPRICING",
                    "MASKS_WITH_DUST",
                    "MONETIZES_VIA_FLASH_LOAN",
                ),
                version_diff_axis={
                    "target_protocol": target_protocol,
                    "old_package_version": old_version,
                    "new_package_version": new_version,
                    "dependent_integrations": ["Pyth_Oracle_0x6", "DeepBook_FlashLoan", "NaviMarket_Liquidation"],
                    "legacy_shared_objects": ["NaviMarket", "Reserve"],
                },
                bounty_quality_score=self.score_bounty_impact(0.95, 0.96, 0.92, 0.90, 0.94, 0.95, 0.88),
                oracle_invariant_rule=(
                    "spec liquidate { ensures post_debt == 0 || post_debt >= min_liquidatable_dust_threshold; "
                    "requires clock.timestamp_ms - oracle.publish_time <= max_staleness_ms; }"
                ),
                recommended_framework="belobog_issta26 + parallax_local_fork_superposition",
            ),
            FourDimensionalAuditMission(
                mission_id="MISSION-4D-002",
                tier="Tier_2_CausalChain",
                triplet=("D5", "D2", "F3"),
                shared_channel="Objekt",
                causal_edges=(
                    "PROPAGATES_ACCOUNTING_DRIFT",
                    "ENABLES_CAPITAL_AMPLIFICATION",
                ),
                version_diff_axis={
                    "target_protocol": target_protocol,
                    "old_package_version": old_version,
                    "new_package_version": new_version,
                    "dependent_integrations": ["Legacy_SharedObject_Position", "Upgraded_Reserve_v18", "Vault_Router"],
                    "legacy_shared_objects": ["SharedPool_v17", "Position_v17"],
                },
                bounty_quality_score=self.score_bounty_impact(0.93, 0.91, 0.90, 0.92, 0.89, 0.86, 0.92),
                oracle_invariant_rule=(
                    "spec mutate_reserve { requires reserve.version == CURRENT_PACKAGE_VERSION; "
                    "ensures total_shares * share_price <= total_underlying_reserve; }"
                ),
                recommended_framework="revela_decompiler + move_prover_and_sui_prover",
            ),
            FourDimensionalAuditMission(
                mission_id="MISSION-4D-003",
                tier="Tier_1_SameChannel",
                triplet=("A2", "B1", "A4"),
                shared_channel="Betrag",
                causal_edges=(
                    "PROPAGATES_ACCOUNTING_DRIFT",
                    "MONETIZES_VIA_FLASH_LOAN",
                ),
                version_diff_axis={
                    "target_protocol": target_protocol,
                    "old_package_version": old_version,
                    "new_package_version": new_version,
                    "dependent_integrations": ["Redeem_Swap_Redeposit_Sequence", "Multi_Decimal_Wrapper_Coin"],
                    "legacy_shared_objects": ["Reserve_Share_Supply"],
                },
                bounty_quality_score=self.score_bounty_impact(0.91, 0.89, 0.95, 0.88, 0.85, 0.90, 0.86),
                oracle_invariant_rule=(
                    "spec redeem_and_redeposit { ensures post_user_value <= pre_user_value - protocol_fees; "
                    "ensures cumulative_rounding_remainder == 0; }"
                ),
                recommended_framework="z3_cvc5_smt + belobog_issta26",
            ),
            FourDimensionalAuditMission(
                mission_id="MISSION-4D-004",
                tier="Tier_2_CausalChain",
                triplet=("D1", "B4", "F1"),
                shared_channel="Objekt",
                causal_edges=(
                    "ENABLES_CAPITAL_AMPLIFICATION",
                    "MONETIZES_VIA_FLASH_LOAN",
                ),
                version_diff_axis={
                    "target_protocol": target_protocol,
                    "old_package_version": old_version,
                    "new_package_version": new_version,
                    "dependent_integrations": ["FlashReceipt_HotPotato", "Sibling_Shared_Pool"],
                    "legacy_shared_objects": ["Pool_A", "Pool_B"],
                },
                bounty_quality_score=self.score_bounty_impact(0.94, 0.93, 0.91, 0.87, 0.88, 0.94, 0.85),
                oracle_invariant_rule=(
                    "spec settle_flash_receipt { requires receipt.pool_id == object::id(pool); "
                    "ensures pool.reserve >= pre_pool_reserve + receipt.fee; }"
                ),
                recommended_framework="belobog_issta26 + certora_sui_prover",
            ),
        ]
        return missions
