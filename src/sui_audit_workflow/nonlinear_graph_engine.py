"""Project SHADOW — Non-Linear Graph Engine & Multi-Protocol Insolvency Propagation.

Models non-linear causal feedback loops and systemic insolvency cascading across:
- Cetus CLMM
- Scallop Money Market
- Suilend Lending Market
- NAVI Prime Lending
- DeepBook v3 CLOB Margin
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class CausalEdge:
    source_protocol: str
    target_protocol: str
    edge_type: str  # "ORACLE_COUPLING", "FLASH_LOAN", "COLLATERAL_DEBT", "LIQUIDATION_SINK"
    propagation_weight: float
    amplification_factor: float


@dataclass
class InsolvencyCascadeReport:
    initial_shock_protocol: str
    shock_magnitude_usd: float
    participating_cycles_count: int
    max_amplification_product: float
    protocols_insolvent: List[str]
    systemic_bad_debt_accumulated: float
    trace_paths: List[str]
    is_catastrophic: bool


class NonlinearGraphEngine:
    """Computes feedback cycles and non-linear risk cascades across Sui DeFi protocols."""

    CANONICAL_PROTOCOLS = [
        "Cetus", "Scallop", "Suilend", "NAVI_Prime", "DeepBook_v3",
        "Haedal", "Kriya", "Nemo", "Typus", "Wormhole_Bridge",
        "Pyth_Oracle", "Aftermath", "Bucket", "Turbos",
    ]
    TARGET_ALIASES = {
        "cetus_clmm": "Cetus", "scallop_protocol": "Scallop", "navi_prime": "NAVI_Prime",
        "deepbook": "DeepBook_v3", "haedal": "Haedal", "kriya": "Kriya",
        "nemo": "Nemo", "typus": "Typus", "wormhole_bridge": "Wormhole_Bridge",
        "pyth_oracle": "Pyth_Oracle", "aftermath": "Aftermath", "bucket": "Bucket",
        "turbos": "Turbos",
    }

    def __init__(self) -> None:
        self.protocols: Set[str] = set(self.CANONICAL_PROTOCOLS)
        self.edges: List[CausalEdge] = []
        self._build_canonical_defi_causal_mesh()
        self.leontief_exposure_scale = 0.5  # explicit scenario damping; raw simulation edges unchanged

    def _build_canonical_defi_causal_mesh(self) -> None:
        """Construct the canonical 5-protocol cross-coupling graph."""
        # 1. Cetus -> NAVI (Price manipulation impacts NAVI oracle collateral valuation)
        self.edges.append(CausalEdge("Cetus", "NAVI_Prime", "ORACLE_COUPLING", 0.85, 2.50))
        # 2. NAVI -> Scallop (Flash loan borrow from NAVI drains Scallop liquidity via arbitrage)
        self.edges.append(CausalEdge("NAVI_Prime", "Scallop", "FLASH_LOAN", 0.90, 1.80))
        # 3. Scallop -> Suilend (Collateral redemption desync triggers Suilend liquidation rush)
        self.edges.append(CausalEdge("Scallop", "Suilend", "COLLATERAL_DEBT", 0.75, 1.60))
        # 4. Suilend -> DeepBook_v3 (Suilend liquidations dump collateral on DeepBook orderbook)
        self.edges.append(CausalEdge("Suilend", "DeepBook_v3", "LIQUIDATION_SINK", 0.80, 2.20))
        # 5. DeepBook_v3 -> Cetus (DeepBook price crash rebounds back into Cetus pool tick range)
        self.edges.append(CausalEdge("DeepBook_v3", "Cetus", "ORACLE_COUPLING", 0.95, 3.10))

        # Additional cross-links: Cetus <-> Scallop flash-swap coupling
        self.edges.append(CausalEdge("Cetus", "Scallop", "FLASH_LOAN", 0.70, 1.50))
        self.edges.append(CausalEdge("Scallop", "Cetus", "LIQUIDATION_SINK", 0.65, 1.40))

        # Explicit bounded cross-venue/oracle dependencies. These are scenario assumptions,
        # not evidence of a vulnerability or observed mainnet contagion.
        for source, target, kind in (
            ("Pyth_Oracle", "Suilend", "ORACLE_COUPLING"),
            ("Pyth_Oracle", "NAVI_Prime", "ORACLE_COUPLING"),
            ("Pyth_Oracle", "Typus", "ORACLE_COUPLING"),
            ("Wormhole_Bridge", "Pyth_Oracle", "ORACLE_COUPLING"),
            ("Cetus", "Kriya", "LIQUIDATION_SINK"),
            ("Kriya", "Turbos", "LIQUIDATION_SINK"),
            ("Turbos", "Aftermath", "LIQUIDATION_SINK"),
            ("Aftermath", "Bucket", "LIQUIDATION_SINK"),
            ("Bucket", "Nemo", "COLLATERAL_DEBT"),
            ("Nemo", "Haedal", "COLLATERAL_DEBT"),
            ("Haedal", "Scallop", "COLLATERAL_DEBT"),
            ("Typus", "DeepBook_v3", "LIQUIDATION_SINK"),
        ):
            self.edges.append(CausalEdge(source, target, kind, 0.20, 1.0))

    def compute_leontief_contagion(self) -> Dict[str, Any]:
        """Return L=(I-A)^-1 for A[target, source]=bounded propagation weight.

        No inverse is reported for an unstable or singular system. An isolated node
        has identity impact, never a manufactured cross-protocol amplification.
        """
        import numpy as np

        protocols = sorted(self.protocols)
        positions = {name: i for i, name in enumerate(protocols)}
        a = np.zeros((len(protocols), len(protocols)), dtype=float)
        for edge in self.edges:
            # Leontief A models bounded direct loss transfer, not the separate
            # nonlinear amplification_factor used by the insolvency simulator.
            weight = float(edge.propagation_weight) * self.leontief_exposure_scale
            if not math.isfinite(weight) or weight < 0:
                raise ValueError("Non-finite or negative contagion weight")
            a[positions[edge.target_protocol], positions[edge.source_protocol]] += weight
        radius = float(max(abs(np.linalg.eigvals(a)), default=0.0))
        if not math.isfinite(radius) or radius >= 1.0 - 1e-10:
            raise ValueError(f"Unstable or singular contagion matrix (spectral radius={radius})")
        identity_minus_a = np.eye(len(protocols)) - a
        if np.linalg.cond(identity_minus_a) > 1e12:
            raise ValueError("Ill-conditioned contagion matrix")
        leontief = np.linalg.solve(identity_minus_a, np.eye(len(protocols)))
        if not np.all(np.isfinite(leontief)):
            raise ValueError("Non-finite contagion inverse")
        return {"protocols": protocols, "adjacency_matrix": a.tolist(),
                "leontief_matrix": leontief.tolist(), "spectral_radius": radius}

    def export_nonlinear_metrics_for_target(self, target: str) -> Dict[str, Any]:
        """JSON-compatible, fail-closed scenario metrics for a known target."""
        protocol = self.TARGET_ALIASES.get(target.lower(), target)
        if protocol not in self.protocols:
            raise ValueError(f"Unknown nonlinear target: {target}")
        try:
            result = self.compute_leontief_contagion()
        except ValueError as exc:
            return {"target": target, "protocol": protocol, "status": "unstable",
                    "reason": str(exc), "leontief_impact": None}
        index = result["protocols"].index(protocol)
        return {"target": target, "protocol": protocol, "status": "scenario_only",
                "spectral_radius": result["spectral_radius"],
                "leontief_impact": {name: result["leontief_matrix"][i][index]
                                    for i, name in enumerate(result["protocols"])},
                "cycle_centrality": self.compute_loop_amplification_centrality()[protocol]}

    def add_causal_edge(self, edge: CausalEdge) -> None:
        self.protocols.add(edge.source_protocol)
        self.protocols.add(edge.target_protocol)
        self.edges.append(edge)

    def find_all_cycles(self, max_hops: int = 5) -> List[List[CausalEdge]]:
        """Identify all directed closed cycles up to max_hops length."""
        adj: Dict[str, List[CausalEdge]] = {p: [] for p in self.protocols}
        for e in self.edges:
            adj[e.source_protocol].append(e)

        cycles: List[List[CausalEdge]] = []

        def dfs(start: str, current: str, path: List[CausalEdge], visited: Set[str]):
            if len(path) > max_hops:
                return
            for edge in adj.get(current, []):
                next_proto = edge.target_protocol
                if next_proto == start and len(path) >= 2:
                    cycles.append(path + [edge])
                elif next_proto not in visited and len(path) < max_hops:
                    visited.add(next_proto)
                    dfs(start, next_proto, path + [edge], visited)
                    visited.remove(next_proto)

        for p in self.protocols:
            dfs(p, p, [], {p})

        return cycles

    def compute_loop_amplification_centrality(self) -> Dict[str, Dict[str, float]]:
        """Compute C_loop(v) = Sum_{c in Cycles(v)} Product_{e in c} (w_e * alpha_e)."""
        cycles = self.find_all_cycles(max_hops=5)
        centrality: Dict[str, Dict[str, float]] = {
            p: {"cycle_count": 0, "amplification_product_sum": 0.0, "max_amplification": 0.0}
            for p in self.protocols
        }

        for c in cycles:
            root = c[0].source_protocol
            w_prod = 1.0
            a_prod = 1.0
            for edge in c:
                w_prod *= edge.propagation_weight
                a_prod *= edge.amplification_factor

            c_val = w_prod * a_prod
            centrality[root]["cycle_count"] += 1
            centrality[root]["amplification_product_sum"] = round(centrality[root]["amplification_product_sum"] + c_val, 4)
            centrality[root]["max_amplification"] = round(max(centrality[root]["max_amplification"], a_prod), 2)

        return centrality

    def simulate_insolvency_propagation(
        self,
        shock_protocol: str = "Cetus",
        shock_magnitude_usd: float = 10_000_000.0,
        solvency_reserves: Optional[Dict[str, float]] = None,
    ) -> InsolvencyCascadeReport:
        """Simulate non-linear insolvency propagation cascading from shock_protocol."""
        if solvency_reserves is None:
            # Conservative initial reserves in USD
            solvency_reserves = {
                "Cetus": 25_000_000.0,
                "Scallop": 15_000_000.0,
                "Suilend": 12_000_000.0,
                "NAVI_Prime": 30_000_000.0,
                "DeepBook_v3": 8_000_000.0,
            }

        reserves = dict(solvency_reserves)
        insolvent_set: Set[str] = set()
        trace_paths: List[str] = []

        # Queue of (current_protocol, incoming_loss_usd, path_str)
        queue: List[Tuple[str, float, str]] = [(shock_protocol, shock_magnitude_usd, shock_protocol)]
        total_bad_debt = 0.0

        cycles = self.find_all_cycles(max_hops=5)
        max_amp = max(
            (math.prod(e.amplification_factor for e in c) for c in cycles),
            default=1.0,
        )

        steps = 0
        while queue and steps < 20:
            curr_proto, loss, path = queue.pop(0)
            steps += 1

            reserves[curr_proto] -= loss
            if reserves[curr_proto] < 0:
                insolvent_set.add(curr_proto)
                bad_debt = abs(reserves[curr_proto])
                total_bad_debt += bad_debt
                trace_paths.append(f"{path} [INSOLVENT: -${bad_debt:,.0f}]")

                # Propagate out-edges
                for edge in self.edges:
                    if edge.source_protocol == curr_proto:
                        propagated_loss = bad_debt * edge.propagation_weight * edge.amplification_factor
                        if propagated_loss > 50_000:
                            queue.append((edge.target_protocol, propagated_loss, f"{path} -> {edge.target_protocol}"))

        return InsolvencyCascadeReport(
            initial_shock_protocol=shock_protocol,
            shock_magnitude_usd=shock_magnitude_usd,
            participating_cycles_count=len(cycles),
            max_amplification_product=round(max_amp, 2),
            protocols_insolvent=sorted(list(insolvent_set)),
            systemic_bad_debt_accumulated=round(total_bad_debt, 2),
            trace_paths=trace_paths,
            is_catastrophic=len(insolvent_set) >= 2,
        )
