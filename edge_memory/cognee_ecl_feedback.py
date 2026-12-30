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
import sqlite3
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


def _default_cognee_feedback_path() -> str:
    env_path = os.environ.get("SHADOW_COGNEE_FEEDBACK_PATH", "").strip()
    if env_path:
        return env_path
    return str(Path(__file__).resolve().parents[1] / "data" / "memory" / "cognee_feedback.json")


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
    job_id: Optional[str] = None


@dataclass
class CognifiedFeedbackInsight:
    insight_id: str
    run_id: str
    strategy_arm: str
    failure_category: str  # "ADMIN_PAUSE_CAP_FP", "ORACLE_CONFIDENCE_LAG_FP", "MISSING_HARNESS_HELPER", "OVERCONSTRAINED_SPEC", "VERIFIED_SUCCESS", "NON_CONTRADICTED"
    root_cause_explanation: str
    ucb1_penalty_delta: float
    harness_repair_rule: Optional[str]
    consecutive_contradictions: int
    timestamp: float = field(default_factory=time.time)
    tool_name: Optional[str] = None
    job_id: Optional[str] = None
    is_contradicted: bool = False


class CogneeEclFeedbackEngine:
    """Feedback engine implementing the Extract-Cognify-Load pattern."""

    def __init__(self, storage_path: Optional[str] = None) -> None:
        self.storage_path = str(storage_path) if storage_path else _default_cognee_feedback_path()
        self.insights: List[CognifiedFeedbackInsight] = []
        self.strategy_penalties: Dict[str, float] = {}
        self.consecutive_contradiction_counts: Dict[str, int] = {}
        self.harness_repair_rules: List[str] = []
        self.processed_event_ids: Set[str] = set()
        self.load_feedback()

    @staticmethod
    def _event_id_key(run_id: Optional[str], job_id: Optional[str], strategy_arm: str) -> str:
        raw_id = str(job_id or run_id or "").strip()
        if not raw_id:
            return ""
        return f"{raw_id}::{strategy_arm}"

    def extract(self, raw_result: Dict[str, Any]) -> NormalizedExecutionResult:
        """Step 1: Extract normalized execution result from raw tool or Anti-FP gate output."""
        return NormalizedExecutionResult(
            run_id=str(raw_result.get("run_id") or f"RUN-{int(time.time()*1000)}"),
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
            job_id=raw_result.get("job_id"),
        )

    def cognify(
        self,
        exec_result: NormalizedExecutionResult,
        strategy_arm: str = "default_arm",
    ) -> CognifiedFeedbackInsight:
        """Step 2: Cognify failure patterns into root causes and penalties.

        Enforces AGENTS.md §4.4:
        - Non-contradicted / VERIFIED runs receive 0.0 penalty (never clamped to -0.15).
        - Duplicate run_id / job_id redeliveries are idempotent (never double-penalized).
        - Penalty clamping [-0.40, -0.15] applies strictly when `is_contradicted == True`.
        """
        event_key = self._event_id_key(exec_result.run_id, exec_result.job_id, strategy_arm)
        if event_key and event_key in self.processed_event_ids:
            curr_count = self.consecutive_contradiction_counts.get(strategy_arm, 0)
            insight_id = f"COG-DUP-{int(time.time()*1000)}-{len(self.insights):03d}"
            return CognifiedFeedbackInsight(
                insight_id=insight_id,
                run_id=exec_result.run_id,
                strategy_arm=strategy_arm,
                failure_category="DUPLICATE_EVENT_IGNORED",
                root_cause_explanation=f"Duplicate event '{event_key}' ignored idempotently.",
                ucb1_penalty_delta=0.0,
                harness_repair_rule=None,
                consecutive_contradictions=curr_count,
                tool_name=exec_result.tool_name,
                job_id=exec_result.job_id,
                is_contradicted=False,
            )

        is_contradicted = (
            exec_result.property_status in ("CONTRADICTED", "FALSIFIED_FALSE_POSITIVE")
            or "contradiction" in str(exec_result.error_message or "").lower()
        )

        curr_count = self.consecutive_contradiction_counts.get(strategy_arm, 0)
        if is_contradicted:
            curr_count += 1
        else:
            curr_count = max(0, curr_count - 1)
        self.consecutive_contradiction_counts[strategy_arm] = curr_count

        if not is_contradicted:
            prop_upper = str(exec_result.property_status or "UNKNOWN").upper()
            category = (
                "VERIFIED_SUCCESS"
                if prop_upper in ("VERIFIED", "PROVED_UNDER_ASSUMPTIONS", "NO_VIOLATION_OBSERVED")
                else f"NON_CONTRADICTED_{prop_upper}"
            )
            explanation = (
                f"Run completed without contradiction (property_status={prop_upper}); "
                "zero UCB1 penalty applied."
            )
            harness_rule = None
            calculated_penalty = 0.0
        else:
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
            penalty_multiplier = 2.5 if curr_count >= 3 else 1.0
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
            tool_name=exec_result.tool_name,
            job_id=exec_result.job_id,
            is_contradicted=is_contradicted,
        )

    def load(self, insight: CognifiedFeedbackInsight) -> Dict[str, Any]:
        """Step 3: Load feedback idempotently with gamma=0.95 decay; clamp [-0.40, -0.15] ONLY on contradictions."""
        event_key = self._event_id_key(insight.run_id, insight.job_id, insight.strategy_arm)
        if event_key and event_key in self.processed_event_ids:
            return {
                "insight_id": insight.insight_id,
                "strategy_arm": insight.strategy_arm,
                "updated_cumulative_penalty": self.strategy_penalties.get(insight.strategy_arm, 0.0),
                "consecutive_contradictions": self.consecutive_contradiction_counts.get(insight.strategy_arm, 0),
                "harness_rule_stored": False,
                "duplicate_ignored": True,
                "ready_for_sync": False,
            }

        if event_key:
            self.processed_event_ids.add(event_key)
        self.insights.append(insight)

        prev_penalty = self.strategy_penalties.get(insight.strategy_arm, 0.0)
        if insight.is_contradicted or insight.ucb1_penalty_delta < 0.0:
            # Update cumulative strategy penalty with temporal decay (gamma = 0.95) to prevent arm starvation
            decayed_prev = prev_penalty * 0.95
            cumulative = round(decayed_prev + insight.ucb1_penalty_delta, 4)
            clamped_cumulative = max(-0.40, min(-0.15, cumulative))
            self.strategy_penalties[insight.strategy_arm] = clamped_cumulative
        else:
            # Non-contradicted / VERIFIED run: never apply -0.15 penalty; gently decay any prior penalty toward 0.0
            if prev_penalty < 0.0:
                decayed = round(prev_penalty * 0.95, 4)
                self.strategy_penalties[insight.strategy_arm] = 0.0 if abs(decayed) < 1e-4 else decayed
            else:
                self.strategy_penalties[insight.strategy_arm] = 0.0

        if insight.harness_repair_rule and insight.harness_repair_rule not in self.harness_repair_rules:
            self.harness_repair_rules.append(insight.harness_repair_rule)

        self.save_feedback()

        return {
            "insight_id": insight.insight_id,
            "strategy_arm": insight.strategy_arm,
            "updated_cumulative_penalty": self.strategy_penalties[insight.strategy_arm],
            "consecutive_contradictions": insight.consecutive_contradictions,
            "harness_rule_stored": insight.harness_repair_rule is not None,
            "duplicate_ignored": False,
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

    @staticmethod
    def is_synthetic_or_test_arm(strategy_arm: str) -> bool:
        """Return True for synthetic/test/mock arm keys that must never leak into live UCB1."""
        arm_l = str(strategy_arm or "").strip().lower()
        if not arm_l:
            return True
        if arm_l.startswith(("test_", "mock_", "dummy_", "fixture_")):
            return True
        return any(tok in arm_l for tok in ("_test", "_mock", "_dummy", "tests::", "fixture"))

    def get_production_penalties(self) -> Dict[str, float]:
        """Return bounded [-0.40, 0.0] penalties excluding synthetic/test arm keys."""
        out: Dict[str, float] = {}
        for arm, val in self.strategy_penalties.items():
            if self.is_synthetic_or_test_arm(arm):
                continue
            try:
                fval = float(val)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(fval):
                continue
            out[arm] = round(max(-0.40, min(0.0, fval)), 4) if fval < 0.0 else 0.0
        return out

    def sync_with_sqlite(
        self,
        db_path: str | Path,
        *,
        write_back_to_sqlite: bool = False,
    ) -> Dict[str, Any]:
        """Reconcile production penalties between `cognee_feedback.json` and SQLite `cognee_fp_penalties`.

        Filters out synthetic/test keys (`test_*`, `mock_*`, `dummy_*`), enforces bounded `[-0.40, 0.0]`
        penalties, and never resets or deletes existing rows.
        """
        target_db = Path(db_path)
        imported_arms: List[str] = []
        ignored_test_arms: List[str] = []
        exported_arms: List[str] = []

        if not target_db.exists() and not write_back_to_sqlite:
            return {
                "db_path": str(target_db),
                "imported_arms": imported_arms,
                "ignored_test_arms": ignored_test_arms,
                "exported_arms": exported_arms,
                "production_penalties": self.get_production_penalties(),
            }

        def _sync_body(conn: sqlite3.Connection) -> None:
            if write_back_to_sqlite:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS cognee_fp_penalties (
                        strategy_arm TEXT PRIMARY KEY,
                        cumulative_penalty REAL,
                        consecutive_contradictions INTEGER,
                        updated_at REAL
                    );
                    """
                )
            tbl = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognee_fp_penalties';"
            ).fetchone()
            if tbl is not None:
                cols = {
                    row[1]
                    for row in conn.execute("PRAGMA table_info(cognee_fp_penalties);").fetchall()
                }
                if "strategy_arm" in cols and "cumulative_penalty" in cols:
                    cc_expr = (
                        "COALESCE(consecutive_contradictions, 0)"
                        if "consecutive_contradictions" in cols
                        else "0"
                    )
                    rows = conn.execute(
                        f"SELECT strategy_arm, cumulative_penalty, {cc_expr} FROM cognee_fp_penalties;"
                    ).fetchall()
                    for arm_raw, pen_raw, cc_raw in rows:
                        arm = str(arm_raw or "").strip()
                        if self.is_synthetic_or_test_arm(arm):
                            if arm:
                                ignored_test_arms.append(arm)
                            continue
                        try:
                            fpen = float(pen_raw)
                        except (TypeError, ValueError):
                            continue
                        if not math.isfinite(fpen):
                            continue
                        bounded = round(max(-0.40, min(0.0, fpen)), 4) if fpen < 0.0 else 0.0
                        prev = self.strategy_penalties.get(arm, 0.0)
                        if bounded < prev or arm not in self.strategy_penalties:
                            self.strategy_penalties[arm] = bounded
                            imported_arms.append(arm)
                        cc_int = max(0, int(cc_raw or 0))
                        if cc_int > self.consecutive_contradiction_counts.get(arm, 0):
                            self.consecutive_contradiction_counts[arm] = cc_int

            if write_back_to_sqlite:
                now_ts = time.time()
                for arm, pen in self.get_production_penalties().items():
                    cc_val = int(self.consecutive_contradiction_counts.get(arm, 0))
                    conn.execute(
                        """
                        INSERT INTO cognee_fp_penalties (
                            strategy_arm, cumulative_penalty, consecutive_contradictions, updated_at
                        ) VALUES (?, ?, ?, ?)
                        ON CONFLICT(strategy_arm) DO UPDATE SET
                            cumulative_penalty = excluded.cumulative_penalty,
                            consecutive_contradictions = excluded.consecutive_contradictions,
                            updated_at = excluded.updated_at;
                        """,
                        (arm, pen, cc_val, now_ts),
                    )
                    exported_arms.append(arm)
                conn.commit()

        if write_back_to_sqlite:
            target_db.parent.mkdir(parents=True, exist_ok=True)
            lock_path = target_db.parent / "sophia_sqlite.writer.lock"
            with acquire_edge_writer_lock(lock_path):
                conn = sqlite3.connect(str(target_db), timeout=10.0, check_same_thread=False)
                try:
                    _sync_body(conn)
                finally:
                    conn.close()
        else:
            conn = sqlite3.connect(f"file:{target_db}?mode=ro", uri=True)
            try:
                _sync_body(conn)
            finally:
                conn.close()

        if imported_arms:
            self.save_feedback()

        return {
            "db_path": str(target_db),
            "imported_arms": sorted(set(imported_arms)),
            "ignored_test_arms": sorted(set(ignored_test_arms)),
            "exported_arms": sorted(set(exported_arms)),
            "production_penalties": self.get_production_penalties(),
        }

    def export_state_snapshot(self) -> Dict[str, Any]:
        """Return a JSON-safe snapshot of this explicit ECL store only."""
        return {
            "format": "Cognee-ECL-v1",
            "timestamp": time.time(),
            "strategy_penalties": dict(self.strategy_penalties),
            "consecutive_contradictions": dict(self.consecutive_contradiction_counts),
            "harness_repair_rules": list(self.harness_repair_rules),
            "processed_event_ids": sorted(self.processed_event_ids)[-500:],
            "total_insights_count": len(self.insights),
            "insights": [asdict(i) for i in self.insights[-50:]],
        }

    @staticmethod
    def state_digest(snapshot: Dict[str, Any]) -> str:
        """Digest semantic state, excluding the snapshot wall-clock timestamp."""
        import hashlib

        semantic = {key: value for key, value in snapshot.items() if key != "timestamp"}
        return hashlib.sha256(
            json.dumps(semantic, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()

    def restore_state_snapshot(
        self, snapshot: Dict[str, Any], *, persist: bool = True
    ) -> Dict[str, Any]:
        """Restore a previously exported isolated ECL snapshot atomically."""
        if not isinstance(snapshot, dict) or snapshot.get("format") != "Cognee-ECL-v1":
            raise ValueError("invalid Cognee ECL snapshot")
        allowed = set(CognifiedFeedbackInsight.__dataclass_fields__.keys())
        insights = [
            CognifiedFeedbackInsight(**{k: v for k, v in item.items() if k in allowed})
            for item in snapshot.get("insights", [])
            if isinstance(item, dict)
        ]
        self.strategy_penalties = {
            str(key): float(value) for key, value in snapshot.get("strategy_penalties", {}).items()
        }
        self.consecutive_contradiction_counts = {
            str(key): int(value)
            for key, value in snapshot.get("consecutive_contradictions", {}).items()
        }
        self.harness_repair_rules = [str(v) for v in snapshot.get("harness_repair_rules", [])]
        self.processed_event_ids = {
            str(v) for v in snapshot.get("processed_event_ids", []) if str(v).strip()
        }
        self.insights = insights
        if persist and not self.save_feedback():
            raise RuntimeError("Cognee ECL snapshot restore could not be persisted")
        restored = self.export_state_snapshot()
        return {
            "status": "RESTORED",
            "state_digest": self.state_digest(restored),
            "insights": len(self.insights),
            "arms": len(self.strategy_penalties),
        }

    def save_feedback(self) -> bool:
        """Persist feedback state atomically to disk under dedicated writer lock."""
        lock_path = Path(self.storage_path).parent / "cognee_feedback.writer.lock"
        Path(self.storage_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            with acquire_edge_writer_lock(lock_path):
                data = self.export_state_snapshot()
                tmp_path = f"{self.storage_path}.{os.getpid()}.tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                os.replace(tmp_path, self.storage_path)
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
            self.processed_event_ids = set(
                str(eid) for eid in data.get("processed_event_ids", []) if isinstance(eid, str) and eid.strip()
            )
            allowed = set(CognifiedFeedbackInsight.__dataclass_fields__.keys())
            self.insights = [
                CognifiedFeedbackInsight(**{k: v for k, v in item.items() if k in allowed})
                for item in data.get("insights", [])
                if isinstance(item, dict)
            ]
            # Backfill idempotency set from persisted insights if older JSON lacked processed_event_ids
            for ins in self.insights:
                ek = self._event_id_key(ins.run_id, ins.job_id, ins.strategy_arm)
                if ek:
                    self.processed_event_ids.add(ek)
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
