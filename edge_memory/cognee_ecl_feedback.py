"""Cognee ECL: Extract-Cognify-Load Feedback Memory Engine for Jetson Orin Nano.

Transforms failed formal proofs, rejected candidates, and contradiction counterexamples
into actionable learning signals without burning LLM tokens:
- Extract: Parses NormalizedExecutionResult and Anti-FP gate rejections (3x CONTRADICTED).
- Cognify: Identifies root-cause failure categories (e.g. Admin pause cap, missing harness helper).
- Load:
  * Computes UCB1 penalty adjustments (reducing exploration of unproductive strategy arms).
  * Synthesizes harness repair directives (e.g. injecting setup functions into Move mocks).
  * Persists feedback to local JSON/SQLite and prepares synchronization to Neo4j / BigQuery.
"""

from __future__ import annotations

import json
import math
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from .kuzu_cpg_engine import acquire_edge_writer_lock
except (ImportError, ValueError):
    try:
        from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock
    except (ImportError, ValueError):
        from kuzu_cpg_engine import acquire_edge_writer_lock


@dataclass
class NormalizedExecutionResult:
    run_id: str
    target_package: str
    target_module: str
    target_function: str
    tool_name: str  # "movy_fuzz", "movy_concolic", "sui_prover", "certora_cvlm", "z3_cvc5", "revela_diff", "move_scanner", "skry_datalog"
    execution_status: str  # "SUCCESS", "TIMEOUT", "CRASH", "REVERT"
    property_status: str  # "VERIFIED", "FALSIFIED", "CONTRADICTED", "UNKNOWN"
    counterexample: Optional[Dict[str, Any]] = None
    gas_consumed: int = 0
    duration_ms: float = 0.0
    error_message: Optional[str] = None


@dataclass
class CognifiedFeedbackInsight:
    insight_id: str
    run_id: str
    strategy_arm: str
    failure_category: str  # "ADMIN_PAUSE_CAP_FP", "ORACLE_CONFIDENCE_LAG_FP", "MISSING_HARNESS_HELPER", "OVERCONSTRAINED_SPEC"
    root_cause_explanation: str
    ucb1_penalty_delta: float
    harness_repair_rule: Optional[str]
    consecutive_contradictions: int
    timestamp: float = field(default_factory=time.time)
    tool_name: Optional[str] = None


class CogneeEclFeedbackEngine:
    """Feedback engine implementing the Extract-Cognify-Load pattern."""

    def __init__(self, storage_path: str = "/home/or/shadow1/data/memory/cognee_feedback.json") -> None:
        self.storage_path = storage_path
        self.insights: List[CognifiedFeedbackInsight] = []
        self.strategy_penalties: Dict[str, float] = {}
        self.consecutive_contradiction_counts: Dict[str, int] = {}
        self.harness_repair_rules: List[str] = []
        self.load_feedback()

    def extract(self, raw_result: Dict[str, Any]) -> NormalizedExecutionResult:
        """Step 1: Extract normalized execution result from raw tool or Anti-FP gate output."""
        return NormalizedExecutionResult(
            run_id=raw_result.get("run_id", f"RUN-{int(time.time()*1000)}"),
            target_package=raw_result.get("target_package", "unknown_pkg"),
            target_module=raw_result.get("target_module", "unknown_mod"),
            target_function=raw_result.get("target_function", "unknown_fn"),
            tool_name=raw_result.get("tool_name", "prover"),
            execution_status=raw_result.get("execution_status", "SUCCESS"),
            property_status=raw_result.get("property_status", "UNKNOWN"),
            counterexample=raw_result.get("counterexample"),
            gas_consumed=int(raw_result.get("gas_consumed", 0)),
            duration_ms=float(raw_result.get("duration_ms", 0.0)),
            error_message=raw_result.get("error_message"),
        )

    def cognify(
        self,
        exec_result: NormalizedExecutionResult,
        strategy_arm: str = "default_arm",
    ) -> CognifiedFeedbackInsight:
        """Step 2: Cognify failure patterns into root causes and penalties."""
        is_contradicted = (
            exec_result.property_status in ("CONTRADICTED", "FALSIFIED_FALSE_POSITIVE")
            or "contradiction" in str(exec_result.error_message).lower()
        )

        curr_count = self.consecutive_contradiction_counts.get(strategy_arm, 0)
        if is_contradicted:
            curr_count += 1
        else:
            curr_count = max(0, curr_count - 1)
        self.consecutive_contradiction_counts[strategy_arm] = curr_count

        err_text = str(exec_result.error_message or "").lower()
        ce_text = json.dumps(exec_result.counterexample or {}).lower()

        # Deterministic categorization without calling LLMs
        if "pause" in err_text or "emergency" in err_text or "paused" in ce_text:
            category = "ADMIN_PAUSE_CAP_FP"
            explanation = "Invariant violated under admin emergency pause state; should be guarded by !is_paused."
            harness_rule = "add_precondition: requires !package::state::is_emergency_paused(shared_state);"
            base_penalty = -0.10
        elif "oracle" in err_text or "staleness" in err_text or "timestamp" in ce_text:
            category = "ORACLE_CONFIDENCE_LAG_FP"
            explanation = "Oracle price deviation allowed by legitimate confidence interval / staleness threshold."
            harness_rule = "tighten_staleness_guard: requires clock.timestamp_ms - oracle.publish_time <= max_allowed_lag;"
            base_penalty = -0.12
        elif "missing function" in err_text or "unresolved" in err_text or "init_market" in err_text:
            category = "MISSING_HARNESS_HELPER"
            explanation = "Fuzzer harness requires test initialization helper function (e.g. init_market_for_testing)."
            harness_rule = "inject_helper_function: fun init_market_for_testing(ctx: &mut TxContext);"
            base_penalty = -0.05
        else:
            category = "OVERCONSTRAINED_SPEC"
            explanation = f"Solver refuted property under edge boundary conditions: {exec_result.property_status}"
            harness_rule = "relax_postcondition_or_verify_revert_semantics"
            base_penalty = -0.08

        # 3x CONTRADICTED amplifies penalty, bounded to canonical [-0.40, -0.15] window
        penalty_multiplier = 1.0
        if curr_count >= 3:
            penalty_multiplier = 2.5  # Guided UCB1 penalty for stagnant strategy arm

        raw_penalty = round(base_penalty * penalty_multiplier, 4)
        calculated_penalty = max(-0.40, min(-0.15, raw_penalty))

        insight_id = f"COG-{int(time.time()*1000)}-{len(self.insights):03d}-{abs(hash(strategy_arm)) % 10000:04d}"
        return CognifiedFeedbackInsight(
            insight_id=insight_id,
            run_id=exec_result.run_id,
            strategy_arm=strategy_arm,
            failure_category=category,
            root_cause_explanation=explanation,
            ucb1_penalty_delta=calculated_penalty,
            harness_repair_rule=harness_rule,
            consecutive_contradictions=curr_count,
        )

    def load(self, insight: CognifiedFeedbackInsight) -> Dict[str, Any]:
        """Step 3: Load feedback into penalty map with gamma=0.95 temporal decay and [-0.40, -0.15] clamp."""
        self.insights.append(insight)

        # Update cumulative strategy penalty with temporal decay (gamma = 0.95) to prevent arm starvation
        prev_penalty = self.strategy_penalties.get(insight.strategy_arm, 0.0)
        decayed_prev = prev_penalty * 0.95
        cumulative = round(decayed_prev + insight.ucb1_penalty_delta, 4)
        clamped_cumulative = max(-0.40, min(-0.15, cumulative))
        self.strategy_penalties[insight.strategy_arm] = clamped_cumulative

        if insight.harness_repair_rule and insight.harness_repair_rule not in self.harness_repair_rules:
            self.harness_repair_rules.append(insight.harness_repair_rule)

        self.save_feedback()

        return {
            "insight_id": insight.insight_id,
            "strategy_arm": insight.strategy_arm,
            "updated_cumulative_penalty": self.strategy_penalties[insight.strategy_arm],
            "consecutive_contradictions": insight.consecutive_contradictions,
            "harness_rule_stored": insight.harness_repair_rule is not None,
            "ready_for_sync": True,
        }

    def process_result(self, raw_result: Dict[str, Any], strategy_arm: str = "default_arm") -> Dict[str, Any]:
        """Convenience end-to-end ECL loop."""
        extracted = self.extract(raw_result)
        cognified = self.cognify(extracted, strategy_arm)
        return self.load(cognified)

    def get_penalty_for_arm(self, strategy_arm: str) -> float:
        """Return the cumulative UCB1 penalty offset for an arm."""
        return self.strategy_penalties.get(strategy_arm, 0.0)

    def save_feedback(self) -> bool:
        """Persist feedback state to disk under writer lock."""
        lock_path = Path(self.storage_path).parent / "edge_recovery.writer.lock"
        Path(self.storage_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            with acquire_edge_writer_lock(lock_path):
                data = {
                    "format": "Cognee-ECL-v1",
                    "timestamp": time.time(),
                    "strategy_penalties": self.strategy_penalties,
                    "consecutive_contradictions": self.consecutive_contradiction_counts,
                    "harness_repair_rules": self.harness_repair_rules,
                    "total_insights_count": len(self.insights),
                    "insights": [asdict(i) for i in self.insights[-50:]],  # Keep last 50
                }
                with open(self.storage_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
            return True
        except Exception as e:
            print(f"[Cognee ECL Save Error]: {e}")
            return False

    def load_feedback(self) -> bool:
        """Load feedback state from disk if present."""
        if not os.path.exists(self.storage_path):
            return False
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.strategy_penalties = data.get("strategy_penalties", {})
            self.consecutive_contradiction_counts = data.get("consecutive_contradictions", {})
            self.harness_repair_rules = data.get("harness_repair_rules", [])
            allowed = set(CognifiedFeedbackInsight.__dataclass_fields__.keys())
            self.insights = [
                CognifiedFeedbackInsight(**{k: v for k, v in item.items() if k in allowed})
                for item in data.get("insights", [])
                if isinstance(item, dict)
            ]
            return True
        except Exception as e:
            print(f"[Cognee ECL Load Error]: {e}")
            return False


if __name__ == "__main__":
    engine = CogneeEclFeedbackEngine()
    test_run = {
        "run_id": "TEST-RUN-001",
        "tool_name": "movy_fuzz",
        "execution_status": "SUCCESS",
        "property_status": "CONTRADICTED",
        "error_message": "Counterexample found: admin emergency pause flag was set.",
    }
    res = engine.process_result(test_run, strategy_arm="oracle_lag_liquidation_dust_flash")
    print("Cognee ECL Result:", res)
