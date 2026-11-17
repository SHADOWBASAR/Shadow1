"""Cognee ECL Pipeline: 4D + Cognitive Extract-Cognify-Load-Search Cycle.

Extends the edge cognitive memory architecture for Project SHADOW:
- Extract: Ingests raw Sui-DeFi execution telemetry, formal prover results, and fuzzer crashes.
- Cognify: Classifies root cause failure patterns (e.g., Admin pause cap, Oracle staleness, precision loss, loop artifact).
- Load: Updates UCB1 contextual bandit penalties and persists feedback to local JSON/SQLite stores.
- Search: Fast indexed search over cognified insights, failure categories, and harness repair directives.
"""

from __future__ import annotations

import json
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
        return self.engine.get_penalty_for_arm(strategy_arm)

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
