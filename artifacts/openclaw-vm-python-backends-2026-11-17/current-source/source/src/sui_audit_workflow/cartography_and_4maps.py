"""4-Map Mathematical Cartography, NAVI Prime Graph & Multi-Window Accumulation Tracker.

Synthesizes the architectural specifications from `ARCHITWEKTURIDEEN` (doc_01 - doc_10):
1. Map 1 — Program Map: Packages, PackageVersion, Modules, EntryFunctions, Abilities,
   Capabilities, Read/Write sets, and Decompiler/AST hooks (tree-sitter-move / Revela).
2. Map 2 — State Map: Sui SharedObject vs. OwnedObject, Object Versions, Dynamic Fields,
   and Upgrade Compatibility (`OldObjectState x NewPackageLogic`).
3. Map 3 — Economic Map: NAVI Prime & Multi-Protocol DeFi topology (`NaviMarket`, `Reserve`,
   `CollateralAsset`, `DebtAsset`, `OracleFeed`, `PriceEpoch`, `Pool`, `Vault`, `Router`)
   with explicit conservation, solvency, share-accounting, and rounding invariants.
4. Map 4 — Causal & Accumulation Map:
   - Multi-step causal chains (`Action changes X -> X influences Y -> Y enables Z`).
   - 6 formal causal edge types (`PRODUCES_MISPRICING`, `PROPAGATES_ACCOUNTING_DRIFT`,
     `ENABLES_CAPITAL_AMPLIFICATION`, `MONETIZES_VIA_LIQUIDATION`,
     `MONETIZES_VIA_FLASH_LOAN`, `MASKS_WITH_DUST`).
   - Multi-Window Accumulation Tracker (`intra_ptb`, `short_checkpoint`, `medium_drift`,
     `cross_version`, `cross_integration`) for detecting Micro-drain, State priming,
     Split execution, Cross-protocol feedback, and Upgrade regression (doc_07).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

from .memory_graph import CogneePropertyGraph, ExtractedModuleGraph, SophiaEpisodicMemory


CAUSAL_EDGE_TYPES: tuple[str, ...] = (
    "PRODUCES_MISPRICING",
    "PROPAGATES_ACCOUNTING_DRIFT",
    "ENABLES_CAPITAL_AMPLIFICATION",
    "MONETIZES_VIA_LIQUIDATION",
    "MONETIZES_VIA_FLASH_LOAN",
    "MASKS_WITH_DUST",
)

NAVI_PRIME_NODE_LABELS: tuple[str, ...] = (
    "Protocol",
    "PackageVersion",
    "Module",
    "EntryFunction",
    "SharedObject",
    "Capability",
    "Asset",
    "CollateralAsset",
    "DebtAsset",
    "Reserve",
    "NaviMarket",
    "OracleFeed",
    "PriceEpoch",
    "Pool",
    "Vault",
    "Router",
    "Invariant",
    "Integration",
    "ScallopSpool",
    "BucketBottle",
    "SuilendObligation",
    "CetusClmmPool",
    "DeepBookOrderBook",
    "BucketTank",
)

NAVI_PRIME_EDGE_TYPES: tuple[str, ...] = (
    "ACCEPTS_COLLATERAL",
    "ISSUES_DEBT",
    "PRICED_BY",
    "READS",
    "WRITES",
    "USES",
    "UPGRADES_TO",
    "PINS",
    "DEPENDS_ON",
    "HAS_DECIMALS",
    "HAS_WRAPPING",
    "HAS_RISK_PROFILE",
)

TEMPORAL_WINDOWS: tuple[str, ...] = (
    "intra_ptb",
    "short_checkpoint",
    "medium_drift",
    "cross_version",
    "cross_integration",
)


@dataclass(frozen=True)
class AccumulationSequenceMetrics:
    """10 local sequence-family accumulation metrics from doc_07."""

    sequence_family: str
    temporal_window: str
    runs: int
    state_versions: tuple[str, ...]
    cumulative_value_delta: float
    cumulative_reserve_delta: float
    cumulative_share_drift: float
    cumulative_debt_drift: float
    oracle_age_and_deviation: float
    rounding_remainder_sum: int
    unique_state_transitions: int
    version_mix: tuple[str, ...]
    cross_protocol_path_count: int
    reproducibility_score: float
    legitimate_fees: float = 0.0
    market_movement_baseline: float = 0.0
    gas_costs: float = 0.0
    relevant_changes: tuple[str, ...] = ()

    @property
    def net_anomalous_extraction(self) -> float:
        """Compute net unexplained extraction above fees, baseline, and gas (doc_07)."""
        return round(
            self.cumulative_value_delta
            - self.legitimate_fees
            - self.market_movement_baseline
            - self.gas_costs,
            6,
        )

    def should_escalate_to_argon(self, threshold: float = 1e-6) -> bool:
        """Escalate to deep causal analysis only when anomalous drift or invariant drift occurs."""
        return (
            abs(self.net_anomalous_extraction) > threshold
            or abs(self.cumulative_share_drift) > threshold
            or abs(self.cumulative_debt_drift) > threshold
            or self.rounding_remainder_sum > 0
        ) and self.reproducibility_score >= 0.7

    def to_argon_evidence_packet(self, trigger: str, reproduced_on_fork: bool = True) -> dict[str, Any]:
        """Produce the compressed Argon evidence packet specified in doc_07 Page 3."""
        return {
            "sequence_family": self.sequence_family,
            "temporal_window": self.temporal_window,
            "runs": self.runs,
            "state_versions": list(self.state_versions),
            "per_run_expected_delta": 0,
            "observed_cumulative_delta": (
                "nonzero" if self.should_escalate_to_argon() else "baseline_within_bounds"
            ),
            "net_anomalous_extraction": self.net_anomalous_extraction,
            "cumulative_share_drift": self.cumulative_share_drift,
            "cumulative_debt_drift": self.cumulative_debt_drift,
            "rounding_remainder_sum": self.rounding_remainder_sum,
            "trigger": trigger,
            "reproduced_on_fork": reproduced_on_fork,
            "relevant_changes": list(self.relevant_changes),
        }


@dataclass(frozen=True)
class FourMapSnapshot:
    """Synchronized 4-Map Mathematical Cartography snapshot (doc_01, doc_03, doc_06)."""

    program_map: dict[str, Any]
    state_map: dict[str, Any]
    economic_map: dict[str, Any]
    causal_map: dict[str, Any]
    snapshot_sha256: str


class MathematicalCartographer:
    """Builds the 4 Synchronized Maps + Dual Graph (Protocol Graph + Execution Graph)."""

    def __init__(self, memory: SophiaEpisodicMemory, graph: CogneePropertyGraph) -> None:
        self.memory = memory
        self.graph = graph

    def build_four_maps(
        self,
        modules: list[ExtractedModuleGraph],
        package_versions: list[str] | None = None,
    ) -> FourMapSnapshot:
        """Extract Program, State, Economic (NAVI Prime + DeFi), and Causal maps from Move modules."""
        pkg_versions = package_versions or ["pkg:v1", "pkg:v2"]

        # 1. Program Map: Modules, Functions, Capabilities, Read/Write Sets
        program_functions: list[dict[str, Any]] = []
        capabilities: list[str] = []
        hot_potatoes: list[str] = []

        # 2. State Map: Shared Objects, Version Guards, Upgrade Compatibility
        shared_objects: list[dict[str, Any]] = []
        unversioned_shared_mutations: list[str] = []

        # 3. Economic Map: Reserves, Pools, Oracles, Rounding & Share Accounting
        oracle_consumers: list[dict[str, Any]] = []
        rounding_paths: list[dict[str, Any]] = []
        economic_entities: list[dict[str, Any]] = []

        # 4. Causal Map: State-variable touch edges & multi-step causal transitions
        causal_edges: list[dict[str, str]] = []

        for mod in modules:
            for st in mod.structs:
                fq_struct = f"{mod.module_id}::{st.name}"
                if st.classification == "capability":
                    capabilities.append(fq_struct)
                elif st.classification == "hot_potato":
                    hot_potatoes.append(fq_struct)
                elif st.classification == "shared_or_owned_object":
                    has_ver = any(fname == "version" for fname, _ in st.fields)
                    shared_objects.append(
                        {
                            "struct_id": fq_struct,
                            "fields": [f[0] for f in st.fields],
                            "has_version_field": has_ver,
                            "abilities": list(st.abilities),
                        }
                    )
                    # Classify economic entity (NAVI Prime Reserve / Market / Pool / Vault)
                    lower_name = st.name.lower()
                    for entity_kind, label in (
                        ("reserve", "Reserve"),
                        ("market", "NaviMarket"),
                        ("pool", "Pool"),
                        ("vault", "Vault"),
                        ("oracle", "OracleFeed"),
                        ("spool", "ScallopSpool"),
                        ("bottle", "BucketBottle"),
                        ("obligation", "SuilendObligation"),
                        ("clmm", "CetusClmmPool"),
                        ("orderbook", "DeepBookOrderBook"),
                        ("tank", "BucketTank"),
                    ):
                        if entity_kind in lower_name:
                            economic_entities.append(
                                {
                                    "node_id": fq_struct,
                                    "label": label,
                                    "has_version_field": has_ver,
                                    "fields": [f[0] for f in st.fields],
                                }
                            )

            for fn in mod.functions:
                fq_fn = f"{mod.module_id}::{fn.name}"
                program_functions.append(
                    {
                        "function_id": fq_fn,
                        "visibility": fn.visibility,
                        "mutates_shared": fn.mutates_shared,
                        "issues_hot_potato": list(fn.issues_hot_potato),
                        "consumes_hot_potato": list(fn.consumes_hot_potato),
                    }
                )
                if fn.mutates_shared and not fn.checks_version:
                    unversioned_shared_mutations.append(fq_fn)

                if fn.uses_clock_or_oracle:
                    oracle_consumers.append(
                        {
                            "function_id": fq_fn,
                            "checks_staleness": fn.checks_staleness,
                        }
                    )
                    if not fn.checks_staleness:
                        causal_edges.append(
                            {
                                "source": fq_fn,
                                "edge_type": "PRODUCES_MISPRICING",
                                "target": f"{mod.module_id}::valuation_state",
                                "channel": "Zeit",
                            }
                        )

                if fn.has_div_before_mul:
                    rounding_paths.append(
                        {
                            "function_id": fq_fn,
                            "defect": "division_before_multiplication_truncation",
                        }
                    )
                    causal_edges.append(
                        {
                            "source": fq_fn,
                            "edge_type": "PROPAGATES_ACCOUNTING_DRIFT",
                            "target": f"{mod.module_id}::share_or_reserve_accounting",
                            "channel": "Betrag",
                        }
                    )

                if fn.issues_hot_potato:
                    for hp in fn.issues_hot_potato:
                        causal_edges.append(
                            {
                                "source": fq_fn,
                                "edge_type": "ENABLES_CAPITAL_AMPLIFICATION",
                                "target": hp,
                                "channel": "Objekt",
                            }
                        )
                if fn.consumes_hot_potato:
                    for hp in fn.consumes_hot_potato:
                        causal_edges.append(
                            {
                                "source": hp,
                                "edge_type": "MONETIZES_VIA_FLASH_LOAN",
                                "target": fq_fn,
                                "channel": "Objekt",
                            }
                        )

        program_map = {
            "package_versions": pkg_versions,
            "module_count": len(modules),
            "entry_and_public_functions": program_functions,
            "capabilities": capabilities,
            "hot_potato_receipts": hot_potatoes,
        }
        state_map = {
            "shared_and_owned_objects": shared_objects,
            "unversioned_shared_mutations": unversioned_shared_mutations,
            "upgrade_compatibility_risk_count": len(unversioned_shared_mutations),
        }
        economic_map = {
            "navi_and_defi_entities": economic_entities,
            "oracle_consumers": oracle_consumers,
            "rounding_drift_paths": rounding_paths,
            "supported_node_labels": list(NAVI_PRIME_NODE_LABELS),
            "supported_edge_types": list(NAVI_PRIME_EDGE_TYPES),
        }
        causal_map = {
            "causal_edges": causal_edges,
            "supported_causal_edge_types": list(CAUSAL_EDGE_TYPES),
            "supported_temporal_windows": list(TEMPORAL_WINDOWS),
        }

        payload = json.dumps(
            {
                "program_map": program_map,
                "state_map": state_map,
                "economic_map": economic_map,
                "causal_map": causal_map,
            },
            sort_keys=True,
        )
        snap_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return FourMapSnapshot(
            program_map=program_map,
            state_map=state_map,
            economic_map=economic_map,
            causal_map=causal_map,
            snapshot_sha256=snap_hash,
        )
