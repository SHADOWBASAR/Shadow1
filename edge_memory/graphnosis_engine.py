"""Graphnosis: Zero-Embedding Dual-Graph Engram Engine (.gai format) for Jetson Orin Nano.

Manages deterministic graph assertions and conflict adjudication between:
- Protocol Graph (Canonical static architecture, AST, public types, permissions)
- Execution Graph (Runtime transactions, PTBs, dynamic fields, balances)

Features:
- Directed and undirected engram edges.
- Strict AssertionStatus state machine:
  EXTRACTED -> INFERRED -> HYPOTHESIZED -> TESTED -> CONFIRMED / CONTRADICTED / STALE
- UPGRADES_TO Stale-Cascade: Package upgrades transitively invalidate dependent assertions to STALE.
- Zero-Embedding: 100% deterministic, no vector approximation noise, minimal RAM footprint (< 120 MB).
"""

from __future__ import annotations

import enum
import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


class AssertionStatus(str, enum.Enum):
    EXTRACTED = "EXTRACTED"          # Extracted directly from AST / Move source
    INFERRED = "INFERRED"            # Inferred via static dataflow / taint analysis
    HYPOTHESIZED = "HYPOTHESIZED"    # Suggested candidate by AI / heuristic
    TESTED = "TESTED"                # Under evaluation by Prover / Fuzzer / Replayer
    CONFIRMED = "CONFIRMED"          # Formally proven or verified via exploit replay
    CONTRADICTED = "CONTRADICTED"    # Refuted by counterexample / invariant check
    STALE = "STALE"                  # Invalidated by upstream package upgrade


VALID_TRANSITIONS: Dict[AssertionStatus, Set[AssertionStatus]] = {
    AssertionStatus.EXTRACTED: {AssertionStatus.INFERRED, AssertionStatus.HYPOTHESIZED, AssertionStatus.STALE},
    AssertionStatus.INFERRED: {AssertionStatus.HYPOTHESIZED, AssertionStatus.TESTED, AssertionStatus.STALE},
    AssertionStatus.HYPOTHESIZED: {AssertionStatus.TESTED, AssertionStatus.CONTRADICTED, AssertionStatus.STALE},
    AssertionStatus.TESTED: {AssertionStatus.CONFIRMED, AssertionStatus.CONTRADICTED, AssertionStatus.STALE},
    AssertionStatus.CONFIRMED: {AssertionStatus.STALE},
    AssertionStatus.CONTRADICTED: {AssertionStatus.STALE, AssertionStatus.HYPOTHESIZED},
    AssertionStatus.STALE: {AssertionStatus.EXTRACTED, AssertionStatus.HYPOTHESIZED},
}


@dataclass
class GraphNode:
    node_id: str
    kind: str  # "Package", "Module", "Function", "SharedObject", "Invariant", "Assertion"
    label: str
    properties: Dict[str, Any] = field(default_factory=dict)
    package_version: Optional[str] = None
    created_at: float = field(default_factory=time.time)


@dataclass
class GraphEdge:
    edge_id: str
    source_id: str
    target_id: str
    relation: str  # "CALLS", "MUTATES", "DEPENDS_ON", "UPGRADES_TO", "VERIFIED_BY", "CO_OCCURS"
    is_directed: bool = True
    weight: float = 1.0
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AssertionRecord:
    assertion_id: str
    subject_node_id: str
    invariant_rule: str
    status: AssertionStatus
    provenance: str  # "AST_PARSER", "MOVY_FUZZ", "MOVY_CONCOLIC", "SUI_PROVER", "PARALLAX_REPLAY", "ARGON_SWARM"
    confidence: float = 1.0
    counterexample: Optional[Dict[str, Any]] = None
    history: List[Dict[str, Any]] = field(default_factory=list)
    updated_at: float = field(default_factory=time.time)


class GraphnosisEngine:
    """Zero-Embedding Dual-Graph Engram Manager storing data in .gai format."""

    def __init__(self, file_path: str = "/home/or/shadow1/data/memory/graphnosis.gai") -> None:
        self.file_path = file_path
        self.nodes: Dict[str, GraphNode] = {}
        self.edges: Dict[str, GraphEdge] = {}
        self.assertions: Dict[str, AssertionRecord] = {}
        self.outgoing_edges: Dict[str, List[str]] = {}
        self.incoming_edges: Dict[str, List[str]] = {}
        self.load_engram()

    def add_node(
        self,
        node_id: str,
        kind: str,
        label: str,
        properties: Optional[Dict[str, Any]] = None,
        package_version: Optional[str] = None,
    ) -> GraphNode:
        """Register or update a graph node."""
        node = GraphNode(
            node_id=node_id,
            kind=kind,
            label=label,
            properties=properties or {},
            package_version=package_version,
        )
        self.nodes[node_id] = node
        return node

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        relation: str,
        is_directed: bool = True,
        weight: float = 1.0,
        properties: Optional[Dict[str, Any]] = None,
    ) -> GraphEdge:
        """Add a directed or undirected edge between nodes."""
        edge_id = f"EDGE:{source_id}->{relation}->{target_id}"
        edge = GraphEdge(
            edge_id=edge_id,
            source_id=source_id,
            target_id=target_id,
            relation=relation,
            is_directed=is_directed,
            weight=weight,
            properties=properties or {},
        )
        self.edges[edge_id] = edge
        self.outgoing_edges.setdefault(source_id, []).append(edge_id)
        self.incoming_edges.setdefault(target_id, []).append(edge_id)
        if not is_directed:
            self.outgoing_edges.setdefault(target_id, []).append(edge_id)
            self.incoming_edges.setdefault(source_id, []).append(edge_id)
        return edge

    def create_assertion(
        self,
        assertion_id: str,
        subject_node_id: str,
        invariant_rule: str,
        initial_status: AssertionStatus = AssertionStatus.EXTRACTED,
        provenance: str = "AST_PARSER",
        confidence: float = 1.0,
    ) -> AssertionRecord:
        """Register a new invariant assertion."""
        record = AssertionRecord(
            assertion_id=assertion_id,
            subject_node_id=subject_node_id,
            invariant_rule=invariant_rule,
            status=initial_status,
            provenance=provenance,
            confidence=confidence,
            history=[{
                "status": initial_status.value,
                "timestamp": time.time(),
                "reason": "Initial assertion creation",
            }],
        )
        self.assertions[assertion_id] = record
        self.add_node(
            node_id=f"ASSERTION:{assertion_id}",
            kind="Assertion",
            label=invariant_rule[:40],
            properties={"rule": invariant_rule, "status": initial_status.value},
        )
        self.add_edge(
            source_id=f"ASSERTION:{assertion_id}",
            target_id=subject_node_id,
            relation="ASSERTS_ON",
            is_directed=True,
        )
        return record

    def transition_status(
        self,
        assertion_id: str,
        new_status: AssertionStatus,
        reason: str,
        counterexample: Optional[Dict[str, Any]] = None,
        confidence: Optional[float] = None,
    ) -> bool:
        """Deterministischer Zustandsübergang gemäß validem Graphen-Lebenszyklus."""
        rec = self.assertions.get(assertion_id)
        if not rec:
            return False

        current = rec.status
        allowed = VALID_TRANSITIONS.get(current, set())
        if new_status not in allowed:
            print(f"[Graphnosis Warning] Invalid transition from {current} to {new_status} for {assertion_id}")
            return False

        rec.status = new_status
        rec.updated_at = time.time()
        if counterexample:
            rec.counterexample = counterexample
        if confidence is not None:
            rec.confidence = confidence

        rec.history.append({
            "from_status": current.value,
            "to_status": new_status.value,
            "timestamp": rec.updated_at,
            "reason": reason,
        })
        return True

    def trigger_upgrade_cascade(self, old_package_id: str, new_package_id: str) -> int:
        """UPGRADES_TO Stale-Kaskade: Alle Assertions am alten Package sowie transitiv abhängige Knoten werden STALE."""
        upgrade_edge = self.add_edge(
            source_id=old_package_id,
            target_id=new_package_id,
            relation="UPGRADES_TO",
            is_directed=True,
        )

        # Transitive closure of affected nodes starting at old_package_id and its member nodes
        affected_nodes: Set[str] = {old_package_id}
        for nid, node in self.nodes.items():
            if node.properties.get("package_id") == old_package_id and nid != new_package_id:
                affected_nodes.add(nid)

        cascade_relations = {"DEPENDS_ON", "CALLS", "UPGRADES_TO"}
        queue: List[str] = list(affected_nodes)
        while queue:
            curr = queue.pop(0)
            for edge in self.edges.values():
                if edge.edge_id == upgrade_edge.edge_id or edge.relation not in cascade_relations:
                    continue
                if edge.target_id == curr and edge.source_id != new_package_id:
                    if edge.source_id not in affected_nodes:
                        affected_nodes.add(edge.source_id)
                        queue.append(edge.source_id)
                elif not edge.is_directed and edge.source_id == curr and edge.target_id != new_package_id:
                    if edge.target_id not in affected_nodes:
                        affected_nodes.add(edge.target_id)
                        queue.append(edge.target_id)

            for nid, node in self.nodes.items():
                if node.properties.get("package_id") == curr and nid != new_package_id:
                    if nid not in affected_nodes:
                        affected_nodes.add(nid)
                        queue.append(nid)

        stale_count = 0
        for rec in self.assertions.values():
            if rec.subject_node_id in affected_nodes:
                if rec.status != AssertionStatus.STALE:
                    if self.transition_status(
                        rec.assertion_id,
                        AssertionStatus.STALE,
                        reason=f"Package upgrade cascade: {old_package_id} -> {new_package_id}",
                    ):
                        stale_count += 1
        return stale_count

    def get_summary(self) -> Dict[str, Any]:
        """Return engram statistics."""
        status_counts = {}
        for a in self.assertions.values():
            s = a.status.value
            status_counts[s] = status_counts.get(s, 0) + 1

        return {
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
            "total_assertions": len(self.assertions),
            "status_breakdown": status_counts,
            "memory_footprint_kb": round(len(json.dumps(self.to_dict())) / 1024.0, 2),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "format": "Graphnosis-GAI-v1",
            "timestamp": time.time(),
            "nodes": {k: asdict(v) for k, v in self.nodes.items()},
            "edges": {k: asdict(v) for k, v in self.edges.items()},
            "assertions": {
                k: {
                    **asdict(v),
                    "status": v.status.value,
                }
                for k, v in self.assertions.items()
            },
        }

    def save_engram(self, path: Optional[str] = None) -> bool:
        """Persist engram to .gai file."""
        target_path = path or self.file_path
        Path(target_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(target_path, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, indent=2)
            return True
        except Exception as e:
            print(f"[Graphnosis Save Error]: {e}")
            return False

    def load_engram(self, path: Optional[str] = None) -> bool:
        """Load engram from .gai file."""
        target_path = path or self.file_path
        if not os.path.exists(target_path):
            return False
        try:
            with open(target_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.nodes = {k: GraphNode(**v) for k, v in data.get("nodes", {}).items()}
            self.edges = {k: GraphEdge(**v) for k, v in data.get("edges", {}).items()}
            self.assertions = {}
            for k, v in data.get("assertions", {}).items():
                v_copy = dict(v)
                v_copy["status"] = AssertionStatus(v_copy["status"])
                self.assertions[k] = AssertionRecord(**v_copy)
            # Rebuild adjacency
            self.outgoing_edges.clear()
            self.incoming_edges.clear()
            for eid, e in self.edges.items():
                self.outgoing_edges.setdefault(e.source_id, []).append(eid)
                self.incoming_edges.setdefault(e.target_id, []).append(eid)
            return True
        except Exception as e:
            print(f"[Graphnosis Load Error]: {e}")
            return False


if __name__ == "__main__":
    engine = GraphnosisEngine()
    print("Graphnosis Engine ready:", engine.get_summary())
