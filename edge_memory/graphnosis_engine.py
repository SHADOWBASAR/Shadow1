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

try:
    from .kuzu_cpg_engine import acquire_edge_writer_lock
except (ImportError, ValueError):
    try:
        from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock
    except (ImportError, ValueError):
        from kuzu_cpg_engine import acquire_edge_writer_lock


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
        outgoing = self.outgoing_edges.setdefault(source_id, [])
        if edge_id not in outgoing:
            outgoing.append(edge_id)
        incoming = self.incoming_edges.setdefault(target_id, [])
        if edge_id not in incoming:
            incoming.append(edge_id)
        if not is_directed:
            reverse_outgoing = self.outgoing_edges.setdefault(target_id, [])
            if edge_id not in reverse_outgoing:
                reverse_outgoing.append(edge_id)
            reverse_incoming = self.incoming_edges.setdefault(source_id, [])
            if edge_id not in reverse_incoming:
                reverse_incoming.append(edge_id)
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

    def reconcile_verdict(
        self,
        assertion_id: str,
        target_status: AssertionStatus,
        reason: str = "runtime_verdict",
        counterexample: Optional[Dict[str, Any]] = None,
        confidence: Optional[float] = None,
    ) -> bool:
        """Advance an assertion safely along `VALID_TRANSITIONS` to `target_status`."""
        rec = self.assertions.get(assertion_id)
        if not rec:
            return False
        if rec.status == target_status:
            if counterexample is not None:
                rec.counterexample = counterexample
            if confidence is not None:
                rec.confidence = confidence
            rec.updated_at = time.time()
            return True

        # Shortest legal path in VALID_TRANSITIONS (BFS)
        queue: List[Tuple[AssertionStatus, List[AssertionStatus]]] = [(rec.status, [])]
        visited: Set[AssertionStatus] = {rec.status}
        found_path: Optional[List[AssertionStatus]] = None
        while queue:
            curr, path = queue.pop(0)
            for nxt in sorted(VALID_TRANSITIONS.get(curr, set()), key=lambda s: s.value):
                if nxt in visited:
                    continue
                next_path = path + [nxt]
                if nxt == target_status:
                    found_path = next_path
                    break
                visited.add(nxt)
                queue.append((nxt, next_path))
            if found_path is not None:
                break

        if not found_path:
            return False

        for idx, step_status in enumerate(found_path):
            is_last = idx == len(found_path) - 1
            if not self.transition_status(
                assertion_id,
                step_status,
                reason=reason if is_last else f"{reason} (intermediate->{step_status.value})",
                counterexample=counterexample if is_last else None,
                confidence=confidence if is_last else None,
            ):
                return False
        return True

    def export_feedback_priorities(self, *, max_items: int = 32) -> Dict[str, Any]:
        """Export prioritized non-stale subject targets and status breakdown for downstream planners."""
        status_weights = {
            AssertionStatus.CONFIRMED: 1.0,
            AssertionStatus.TESTED: 0.85,
            AssertionStatus.INFERRED: 0.70,
            AssertionStatus.HYPOTHESIZED: 0.55,
            AssertionStatus.EXTRACTED: 0.45,
        }
        ranked: List[Tuple[float, str, str, str]] = []
        stale_ids: List[str] = []
        contradicted_ids: List[str] = []
        status_breakdown: Dict[str, int] = {}

        for aid, rec in self.assertions.items():
            s_val = rec.status.value
            status_breakdown[s_val] = status_breakdown.get(s_val, 0) + 1
            if rec.status == AssertionStatus.STALE:
                stale_ids.append(aid)
                continue
            if rec.status == AssertionStatus.CONTRADICTED:
                contradicted_ids.append(aid)
                continue
            weight = status_weights.get(rec.status, 0.3) * float(rec.confidence)
            ranked.append((weight, rec.subject_node_id, aid, s_val))

        ranked.sort(key=lambda item: (-item[0], item[2]))
        priorities: List[Dict[str, Any]] = []
        seen_subjects: Set[str] = set()
        for score, subject_id, aid, st in ranked:
            if subject_id in seen_subjects:
                continue
            seen_subjects.add(subject_id)
            priorities.append({
                "assertion_id": aid,
                "subject_node_id": subject_id,
                "status": st,
                "priority_score": round(score, 4),
            })
            if len(priorities) >= max(1, int(max_items)):
                break

        return {
            "priorities": priorities,
            "priority_subjects": [p["subject_node_id"] for p in priorities],
            "stale_assertion_ids": sorted(stale_ids),
            "contradicted_assertion_ids": sorted(contradicted_ids),
            "status_breakdown": status_breakdown,
        }

    def save_engram(self, path: Optional[str] = None) -> bool:
        """Persist engram atomically to .gai file under dedicated writer lock."""
        target_path = str(path or self.file_path)
        p = Path(target_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        lock_path = p.parent / "graphnosis.writer.lock"
        tmp_path = f"{target_path}.{os.getpid()}.tmp"
        try:
            with acquire_edge_writer_lock(lock_path):
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(self.to_dict(), f, indent=2)
                os.replace(tmp_path, target_path)
            return True
        except Exception as e:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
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
                outgoing = self.outgoing_edges.setdefault(e.source_id, [])
                if eid not in outgoing:
                    outgoing.append(eid)
                incoming = self.incoming_edges.setdefault(e.target_id, [])
                if eid not in incoming:
                    incoming.append(eid)
            return True
        except Exception as e:
            print(f"[Graphnosis Load Error]: {e}")
            return False


if __name__ == "__main__":
    engine = GraphnosisEngine()
    print("Graphnosis Engine ready:", engine.get_summary())
