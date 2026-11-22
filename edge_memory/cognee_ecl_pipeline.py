"""Cognee ECL Pipeline: 4D + Cognitive Extract-Cognify-Load-Search Cycle.

Extends the edge cognitive memory architecture for Project SHADOW:
- Extract: Ingests raw Sui-DeFi execution telemetry, formal prover results, and fuzzer crashes.
- Cognify: Classifies root cause failure patterns (e.g., Admin pause cap, Oracle staleness, precision loss, loop artifact).
- Load: Updates UCB1 contextual bandit penalties and persists feedback to local JSON/SQLite stores.
- Search: Fast indexed search over cognified insights, failure categories, and harness repair directives.
"""

from __future__ import annotations

import json
import math
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from edge_memory.cognee_ecl_feedback import (
    CognifiedFeedbackInsight,
    CogneeEclFeedbackEngine,
    NormalizedExecutionResult,
)


@dataclass
class SearchResult:
    insight: CognifiedFeedbackInsight
    relevance_score: float
    matched_terms: List[str]


@dataclass(frozen=True)
class KnowledgeNodeRecord:
    """Provenance-bound node staged from a knowledge-store JSONL source.

    This is a normalized record only; it deliberately performs no Cognee,
    graph, or database writes.
    """

    node_id: str
    node_type: str
    properties: Dict[str, Any]
    source_path: str
    source_digest: str
    source_revision: str


class KnowledgeJsonlAdapter:
    """Validate and stage JSONL knowledge nodes without inventing relations."""

    @staticmethod
    def normalize_jsonl(
        text: str,
        *,
        source_path: str,
        source_digest: str,
        source_revision: str,
        node_type: str,
    ) -> List[KnowledgeNodeRecord]:
        """Normalize records from one already-identified JSONL source.

        Malformed rows, missing source identity/provenance, and rows declaring
        an unknown edge/relationship type are rejected. Exact duplicate node
        IDs with identical normalized contents are folded idempotently;
        conflicting duplicates are rejected.
        """
        if not all(isinstance(value, str) and value.strip() for value in
                   (source_path, source_digest, source_revision)):
            raise ValueError("source_path, source_digest and source_revision must be non-empty strings")
        if not isinstance(node_type, str) or not node_type.strip() or node_type.strip().lower() in {
            "unknown", "edge", "relationship"
        }:
            raise ValueError("node_type must be a known node label")
        node_type = node_type.strip()

        records: Dict[str, KnowledgeNodeRecord] = {}
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"malformed JSONL record at line {line_number}") from exc
            if not isinstance(raw, dict):
                raise ValueError(f"JSONL record at line {line_number} must be an object")

            declared_type = raw.get("node_type")
            if declared_type is not None:
                if not isinstance(declared_type, str) or declared_type.strip().lower() in {
                    "unknown", "edge", "relationship"
                }:
                    raise ValueError(f"unknown node type at line {line_number}")
            # `type` is also a common domain property (e.g. a Move value type).
            # Only use it as a node label when it declares an edge-like value;
            # arbitrary type properties are retained below.
            elif isinstance(raw.get("type"), str) and raw["type"].strip().lower() in {
                "unknown", "edge", "relationship"
            }:
                raise ValueError(f"unknown node/edge type at line {line_number}")
            node_id = raw.get("node_id") or raw.get("id")
            if not isinstance(node_id, str) or not node_id.strip():
                raise ValueError(f"missing source node id at line {line_number}")
            node_id = node_id.strip()

            record = KnowledgeNodeRecord(
                node_id=node_id,
                node_type=node_type,
                properties={key: value for key, value in raw.items()
                            if key not in {"node_id", "id", "node_type"}},
                source_path=source_path,
                source_digest=source_digest,
                source_revision=source_revision,
            )
            previous = records.get(node_id)
            if previous is not None and previous != record:
                raise ValueError(f"conflicting duplicate node id at line {line_number}: {node_id}")
            records[node_id] = record
        return list(records.values())


class CogneeEclPipeline:
    """End-to-End 4D Cognitive ECL (Extract -> Cognify -> Load -> Search) Pipeline."""

    def __init__(self, storage_path: Optional[str] = None) -> None:
        if storage_path is None:
            # Default to local scratch or data directory
            default_path = Path(__file__).resolve().parent.parent / "data" / "memory" / "cognee_feedback.json"
            storage_path = str(default_path)
        self.storage_path = storage_path
        self.engine = CogneeEclFeedbackEngine(storage_path=self.storage_path)

    # 1. EXTRACT
    def extract(self, raw_telemetry: Dict[str, Any]) -> NormalizedExecutionResult:
        """Extract and normalize execution telemetry from Sui DeFi testing."""
        return self.engine.extract(raw_telemetry)

    # 2. COGNIFY
    def cognify(
        self,
        exec_result: NormalizedExecutionResult,
        strategy_arm: str = "default_arm",
    ) -> CognifiedFeedbackInsight:
        """Cognify normalized result into root-cause categories and UCB1 bandit penalties."""
        return self.engine.cognify(exec_result, strategy_arm=strategy_arm)

    # 3. LOAD
    def load(self, insight: CognifiedFeedbackInsight) -> Dict[str, Any]:
        """Load insight into active memory, update bandit penalty map, and persist to JSON."""
        if self.engine.is_synthetic_or_test_arm(insight.strategy_arm):
            return {"status": "SYNTHETIC_ARM_IGNORED", "strategy_arm": insight.strategy_arm,
                    "ready_for_sync": False, "duplicate_ignored": False}
        return self.engine.load(insight)

    # Full Cycle Convenience
    def execute_ecl_cycle(
        self,
        raw_telemetry: Dict[str, Any],
        strategy_arm: str = "default_arm",
    ) -> Tuple[NormalizedExecutionResult, CognifiedFeedbackInsight, Dict[str, Any]]:
        """Run the complete Extract -> Cognify -> Load loop."""
        extracted = self.extract(raw_telemetry)
        cognified = self.cognify(extracted, strategy_arm=strategy_arm)
        load_summary = self.load(cognified)
        return extracted, cognified, load_summary

    # 4. SEARCH
    def search(
        self,
        query: Optional[str] = None,
        failure_category: Optional[str] = None,
        strategy_arm: Optional[str] = None,
        min_consecutive_contradictions: int = 0,
    ) -> List[SearchResult]:
        """Search across stored feedback insights in memory with multi-attribute filtering."""
        results: List[SearchResult] = []
        q_terms = [t.lower() for t in query.split()] if query else []

        for ins in self.engine.insights:
            if failure_category and ins.failure_category != failure_category:
                continue
            if strategy_arm and ins.strategy_arm != strategy_arm:
                continue
            if ins.consecutive_contradictions < min_consecutive_contradictions:
                continue

            matched_terms = []
            score = 1.0

            if q_terms:
                haystack = f"{ins.failure_category} {ins.root_cause_explanation} {ins.harness_repair_rule or ''} {ins.strategy_arm}".lower()
                matches = [t for t in q_terms if t in haystack]
                if not matches:
                    continue
                matched_terms = matches
                score = len(matches) / len(q_terms)

            results.append(SearchResult(insight=ins, relevance_score=score, matched_terms=matched_terms))

        results.sort(key=lambda r: r.relevance_score, reverse=True)
        return results

    def get_strategy_penalty(self, strategy_arm: str) -> float:
        """Return cumulative bandit penalty for a strategy arm."""
        if self.engine.is_synthetic_or_test_arm(strategy_arm):
            return 0.0
        return self.engine.get_penalty_for_arm(strategy_arm)

    def export_ucb_penalty_snapshot(self) -> Dict[str, float]:
        """Read-only, finite production-arm offsets for the next UCB1 decision."""
        return {arm: value for arm, value in self.engine.get_production_penalties().items()
                if math.isfinite(value)}

    def verify_persistence(self) -> bool:
        """Verify that cognee_feedback.json is correctly persisted on disk and non-empty."""
        p = Path(self.storage_path)
        if not p.exists() or p.stat().st_size == 0:
            return False
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            return "strategy_penalties" in data and "insights" in data
        except Exception:
            return False
