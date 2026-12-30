"""Cognee ECL Pipeline: 4D + Cognitive Extract-Cognify-Load-Search Cycle.

Extends the edge cognitive memory architecture for Project SHADOW:
- Extract: Ingests raw Sui-DeFi execution telemetry, formal prover results, and fuzzer crashes.
- Cognify: Classifies root cause failure patterns (e.g., Admin pause cap, Oracle staleness, precision loss, loop artifact).
- Load: Updates UCB1 contextual bandit penalties and persists feedback to local JSON/SQLite stores.
- Search: Fast indexed search over cognified insights, failure categories, and harness repair directives.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import tempfile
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
        self.staged_knowledge_nodes: List[KnowledgeNodeRecord] = []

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
        exclude_synthetic: bool = True,
    ) -> List[SearchResult]:
        """Search across stored feedback insights in memory with multi-attribute filtering."""
        results: List[SearchResult] = []
        q_terms = [t.lower() for t in query.split()] if query else []

        for ins in self.engine.insights:
            if exclude_synthetic and self.engine.is_synthetic_or_test_arm(ins.strategy_arm):
                continue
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

    def export_ucb_penalty_snapshot(
        self,
        *,
        arrow_path: Optional[Path | str] = None,
        sqlite_db_path: Optional[Path | str] = None,
        bus_db_path: Optional[Path | str] = None,
    ) -> Dict[str, float]:
        """Return finite production-arm offsets and optionally publish Arrow IPC + SQLite WAL (`PKG-31`).

        With no optional paths provided, performs 0 disk writes (strictly read-only snapshot).
        """
        if sqlite_db_path is not None:
            self.engine.sync_with_sqlite(str(sqlite_db_path), write_back_to_sqlite=True)

        snapshot = {
            arm: round(max(-0.40, min(0.0, float(value))), 4) if float(value) < 0.0 else 0.0
            for arm, value in self.engine.get_production_penalties().items()
            if isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value))
            and not self.engine.is_synthetic_or_test_arm(arm)
        }

        if arrow_path is not None:
            import pyarrow as pa
            import pyarrow.ipc as pa_ipc

            a_path = Path(arrow_path)
            a_path.parent.mkdir(parents=True, exist_ok=True)
            published_at_ns = time.time_ns()
            arms_sorted = sorted(snapshot.keys())
            penalties_col = [float(snapshot[a]) for a in arms_sorted]
            contradictions_col = [int(self.engine.consecutive_contradiction_counts.get(a, 0)) for a in arms_sorted]
            updated_col = [published_at_ns for _ in arms_sorted]

            schema = pa.schema(
                [
                    pa.field("strategy_arm", pa.string(), nullable=False),
                    pa.field("cumulative_penalty", pa.float64(), nullable=False),
                    pa.field("consecutive_contradictions", pa.int32(), nullable=False),
                    pa.field("updated_at_ns", pa.int64(), nullable=False),
                ],
                metadata={
                    b"schema_version": b"1",
                    b"published_at_ns": str(published_at_ns).encode("utf-8"),
                    b"writer_pid": str(os.getpid()).encode("utf-8"),
                    b"complete": b"1",
                },
            )
            batch = pa.RecordBatch.from_arrays(
                [
                    pa.array(arms_sorted, type=pa.string()),
                    pa.array(penalties_col, type=pa.float64()),
                    pa.array(contradictions_col, type=pa.int32()),
                    pa.array(updated_col, type=pa.int64()),
                ],
                schema=schema,
            )
            fd, tmp_name = tempfile.mkstemp(prefix=a_path.name + ".", suffix=".tmp", dir=str(a_path.parent))
            try:
                with os.fdopen(fd, "wb") as stream:
                    with pa_ipc.new_file(stream, schema) as writer:
                        writer.write_batch(batch)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp_name, a_path)
            finally:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)

            if bus_db_path is not None:
                from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock

                bus_p = Path(bus_db_path)
                bus_p.parent.mkdir(parents=True, exist_ok=True)
                file_sha256 = hashlib.sha256(a_path.read_bytes()).hexdigest()
                with acquire_edge_writer_lock(bus_p.parent / "shadow_ipc_bus.writer.lock"):
                    conn = sqlite3.connect(str(bus_p), timeout=5.0, check_same_thread=False)
                    try:
                        conn.execute("PRAGMA journal_mode = WAL;")
                        conn.execute("PRAGMA synchronous = NORMAL;")
                        conn.execute("PRAGMA busy_timeout = 5000;")
                        conn.execute(
                            """
                            CREATE TABLE IF NOT EXISTS ipc_arrow_catalog (
                                artifact_name TEXT PRIMARY KEY,
                                file_path TEXT NOT NULL,
                                sha256 TEXT NOT NULL,
                                row_count INTEGER NOT NULL,
                                corpus_sha256 TEXT NOT NULL,
                                complete INTEGER NOT NULL CHECK (complete IN (0, 1)),
                                updated_at_ns INTEGER NOT NULL
                            );
                            """
                        )
                        conn.execute(
                            """
                            INSERT INTO ipc_arrow_catalog (
                                artifact_name, file_path, sha256, row_count, corpus_sha256, complete, updated_at_ns
                            ) VALUES (?, ?, ?, ?, '', 1, ?)
                            ON CONFLICT(artifact_name) DO UPDATE SET
                                file_path = excluded.file_path,
                                sha256 = excluded.sha256,
                                row_count = excluded.row_count,
                                complete = excluded.complete,
                                updated_at_ns = excluded.updated_at_ns;
                            """,
                            (a_path.name, str(a_path.resolve()), file_sha256, len(arms_sorted), published_at_ns),
                        )
                        conn.commit()
                    finally:
                        conn.close()

        return snapshot

    def ingest_knowledge_jsonl(
        self,
        jsonl_path: Path | str,
        *,
        source_digest: str,
        source_revision: str,
        node_type: str,
        sqlite_db_path: Optional[Path | str] = None,
        arrow_path: Optional[Path | str] = None,
    ) -> Dict[str, Any]:
        """Validate a knowledge-store JSONL file once at the boundary and convert to typed SQLite WAL / Arrow (`PKG-31`)."""
        path = Path(jsonl_path)
        if not path.is_file():
            raise FileNotFoundError(f"knowledge JSONL file not found: {path}")
        raw_text = path.read_text(encoding="utf-8")
        records = KnowledgeJsonlAdapter.normalize_jsonl(
            raw_text,
            source_path=str(path),
            source_digest=source_digest,
            source_revision=source_revision,
            node_type=node_type,
        )
        self.staged_knowledge_nodes = list(records)
        now_ts = time.time()
        now_ns = time.time_ns()
        sqlite_persisted = False

        if sqlite_db_path is not None:
            from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock

            db_p = Path(sqlite_db_path)
            db_p.parent.mkdir(parents=True, exist_ok=True)
            with acquire_edge_writer_lock(db_p.parent / "sophia_sqlite.writer.lock"):
                conn = sqlite3.connect(str(db_p), timeout=5.0, check_same_thread=False)
                try:
                    conn.execute("PRAGMA journal_mode = WAL;")
                    conn.execute("PRAGMA synchronous = NORMAL;")
                    conn.execute("PRAGMA busy_timeout = 5000;")
                    existing_pk = [
                        r[1]
                        for r in sorted(
                            (row for row in conn.execute("PRAGMA table_info(cognee_knowledge_nodes);").fetchall() if row[5] > 0),
                            key=lambda row: row[5],
                        )
                    ]
                    if existing_pk == ["node_id"]:
                        # Migrate legacy single-column PK without data loss so distinct sources never overwrite each other.
                        conn.execute("DROP TABLE IF EXISTS cognee_knowledge_nodes_v2;")
                        conn.execute(
                            """
                            CREATE TABLE cognee_knowledge_nodes_v2 (
                                node_id TEXT NOT NULL,
                                node_type TEXT NOT NULL,
                                properties_json TEXT NOT NULL,
                                source_path TEXT NOT NULL,
                                source_digest TEXT NOT NULL,
                                source_revision TEXT NOT NULL,
                                ingested_at REAL NOT NULL,
                                PRIMARY KEY (source_path, source_digest, source_revision, node_id)
                            );
                            """
                        )
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO cognee_knowledge_nodes_v2 (
                                node_id, node_type, properties_json, source_path,
                                source_digest, source_revision, ingested_at
                            )
                            SELECT node_id, node_type, properties_json, source_path,
                                   source_digest, source_revision, ingested_at
                            FROM cognee_knowledge_nodes;
                            """
                        )
                        conn.execute("DROP TABLE cognee_knowledge_nodes;")
                        conn.execute("ALTER TABLE cognee_knowledge_nodes_v2 RENAME TO cognee_knowledge_nodes;")
                    elif not existing_pk:
                        conn.execute(
                            """
                            CREATE TABLE IF NOT EXISTS cognee_knowledge_nodes (
                                node_id TEXT NOT NULL,
                                node_type TEXT NOT NULL,
                                properties_json TEXT NOT NULL,
                                source_path TEXT NOT NULL,
                                source_digest TEXT NOT NULL,
                                source_revision TEXT NOT NULL,
                                ingested_at REAL NOT NULL,
                                PRIMARY KEY (source_path, source_digest, source_revision, node_id)
                            );
                            """
                        )
                    for rec in records:
                        conn.execute(
                            """
                            INSERT INTO cognee_knowledge_nodes (
                                node_id, node_type, properties_json, source_path,
                                source_digest, source_revision, ingested_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(source_path, source_digest, source_revision, node_id) DO UPDATE SET
                                node_type = excluded.node_type,
                                properties_json = excluded.properties_json,
                                ingested_at = excluded.ingested_at;
                            """,
                            (
                                rec.node_id,
                                rec.node_type,
                                json.dumps(rec.properties, sort_keys=True, default=str),
                                rec.source_path,
                                rec.source_digest,
                                rec.source_revision,
                                now_ts,
                            ),
                        )
                    conn.commit()
                finally:
                    conn.close()
            sqlite_persisted = True

        arrow_written: Optional[str] = None
        if arrow_path is not None:
            import pyarrow as pa
            import pyarrow.ipc as pa_ipc

            a_path = Path(arrow_path)
            a_path.parent.mkdir(parents=True, exist_ok=True)
            schema = pa.schema(
                [
                    pa.field("node_id", pa.string(), nullable=False),
                    pa.field("node_type", pa.string(), nullable=False),
                    pa.field("properties_json", pa.string(), nullable=False),
                    pa.field("source_path", pa.string(), nullable=False),
                    pa.field("source_digest", pa.string(), nullable=False),
                    pa.field("source_revision", pa.string(), nullable=False),
                    pa.field("ingested_at_ns", pa.int64(), nullable=False),
                ],
                metadata={
                    b"schema_version": b"1",
                    b"source_digest": source_digest.encode("utf-8"),
                    b"source_revision": source_revision.encode("utf-8"),
                    b"complete": b"1",
                },
            )
            batch = pa.RecordBatch.from_arrays(
                [
                    pa.array([r.node_id for r in records], type=pa.string()),
                    pa.array([r.node_type for r in records], type=pa.string()),
                    pa.array([json.dumps(r.properties, sort_keys=True, default=str) for r in records], type=pa.string()),
                    pa.array([r.source_path for r in records], type=pa.string()),
                    pa.array([r.source_digest for r in records], type=pa.string()),
                    pa.array([r.source_revision for r in records], type=pa.string()),
                    pa.array([now_ns for _ in records], type=pa.int64()),
                ],
                schema=schema,
            )
            fd, tmp_name = tempfile.mkstemp(prefix=a_path.name + ".", suffix=".tmp", dir=str(a_path.parent))
            try:
                with os.fdopen(fd, "wb") as stream:
                    with pa_ipc.new_file(stream, schema) as writer:
                        writer.write_batch(batch)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp_name, a_path)
            finally:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
            arrow_written = str(a_path)

        return {
            "records_ingested": len(records),
            "node_type": node_type,
            "source_path": str(path),
            "source_digest": source_digest,
            "source_revision": source_revision,
            "sqlite_persisted": sqlite_persisted,
            "arrow_path": arrow_written,
            "records": records,
        }

    def get_harness_repair_directives(
        self,
        *,
        target_package: Optional[str] = None,
        failure_category: Optional[str] = None,
        exclude_synthetic: bool = True,
        sqlite_db_path: Optional[Path | str] = None,
        bus_db_path: Optional[Path | str] = None,
    ) -> List[Dict[str, Any]]:
        """Return deduplicated harness repair directives, excluding synthetic arms by default (`PKG-31`).

        Optionally reads additive SQLite ``cognee_repair_directives`` (RO) and publishes
        active directives to ``shadow_ipc_bus.sqlite3::ipc_harness_repair_directives``.
        """
        directives: List[Dict[str, Any]] = []
        seen: set[Tuple[str, str, str]] = set()
        target_lower = target_package.strip().lower() if isinstance(target_package, str) and target_package.strip() else None

        for ins in self.engine.insights:
            if exclude_synthetic and self.engine.is_synthetic_or_test_arm(ins.strategy_arm):
                continue
            rule = str(ins.harness_repair_rule or "").strip()
            if not rule:
                continue
            if failure_category and ins.failure_category != failure_category:
                continue
            haystack = f"{ins.strategy_arm} {ins.root_cause_explanation} {rule}".lower()
            if target_lower and target_lower not in haystack:
                continue
            dedup_key = (ins.strategy_arm, ins.failure_category, rule)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            directives.append(
                {
                    "strategy_arm": ins.strategy_arm,
                    "failure_category": ins.failure_category,
                    "harness_repair_rule": rule,
                    "root_cause_explanation": ins.root_cause_explanation,
                    "consecutive_contradictions": int(ins.consecutive_contradictions),
                    "penalty_delta": float(getattr(ins, "ucb1_penalty_delta", 0.0)),
                    "source": "cognee_memory",
                }
            )

        # Optional read-only merge from additive SQLite cognee_repair_directives table
        if sqlite_db_path is not None and Path(sqlite_db_path).is_file():
            from urllib.parse import quote

            db_p = Path(sqlite_db_path).resolve()
            uri = f"file:{quote(str(db_p).replace(chr(92), '/'), safe='/:')}?mode=ro"
            conn = sqlite3.connect(uri, uri=True)
            try:
                has_tbl = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognee_repair_directives';"
                ).fetchone()
                if has_tbl:
                    rows = conn.execute(
                        "SELECT strategy_arm, failure_category, harness_repair_rule, "
                        "COALESCE(root_cause_explanation, ''), COALESCE(consecutive_contradictions, 0) "
                        "FROM cognee_repair_directives;"
                    ).fetchall()
                    for arm, fcat, rule, root_cause, cc in rows:
                        arm_s = str(arm or "").strip()
                        fcat_s = str(fcat or "").strip()
                        rule_s = str(rule or "").strip()
                        if not rule_s:
                            continue
                        if exclude_synthetic and self.engine.is_synthetic_or_test_arm(arm_s):
                            continue
                        if failure_category and fcat_s != failure_category:
                            continue
                        if target_lower and target_lower not in f"{arm_s} {root_cause} {rule_s}".lower():
                            continue
                        dedup_key = (arm_s, fcat_s, rule_s)
                        if dedup_key in seen:
                            continue
                        seen.add(dedup_key)
                        directives.append(
                            {
                                "strategy_arm": arm_s,
                                "failure_category": fcat_s,
                                "harness_repair_rule": rule_s,
                                "root_cause_explanation": str(root_cause or ""),
                                "consecutive_contradictions": int(cc or 0),
                                "penalty_delta": float(self.get_strategy_penalty(arm_s)),
                                "source": "sqlite_cognee_repair_directives",
                            }
                        )
            finally:
                conn.close()

        directives.sort(key=lambda d: (-int(d["consecutive_contradictions"]), d["strategy_arm"], d["harness_repair_rule"]))

        # Optional typed publish to shadow_ipc_bus.sqlite3 for Rust invariant_synthesizer / Movy harnesses
        if bus_db_path is not None:
            from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock

            bus_p = Path(bus_db_path)
            bus_p.parent.mkdir(parents=True, exist_ok=True)
            now_ns = time.time_ns()
            with acquire_edge_writer_lock(bus_p.parent / "shadow_ipc_bus.writer.lock"):
                conn = sqlite3.connect(str(bus_p), timeout=5.0, check_same_thread=False)
                try:
                    conn.execute("PRAGMA journal_mode = WAL;")
                    conn.execute("PRAGMA synchronous = NORMAL;")
                    conn.execute("PRAGMA busy_timeout = 5000;")
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS ipc_harness_repair_directives (
                            directive_id TEXT PRIMARY KEY,
                            strategy_arm TEXT NOT NULL,
                            failure_category TEXT NOT NULL,
                            harness_repair_rule TEXT NOT NULL,
                            consecutive_contradictions INTEGER NOT NULL,
                            updated_at_ns INTEGER NOT NULL
                        );
                        """
                    )
                    for item in directives:
                        did = hashlib.sha256(
                            f"{item['strategy_arm']}|{item['failure_category']}|{item['harness_repair_rule']}".encode("utf-8")
                        ).hexdigest()[:24]
                        conn.execute(
                            """
                            INSERT INTO ipc_harness_repair_directives (
                                directive_id, strategy_arm, failure_category,
                                harness_repair_rule, consecutive_contradictions, updated_at_ns
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            ON CONFLICT(directive_id) DO UPDATE SET
                                consecutive_contradictions = excluded.consecutive_contradictions,
                                updated_at_ns = excluded.updated_at_ns;
                            """,
                            (
                                did,
                                item["strategy_arm"],
                                item["failure_category"],
                                item["harness_repair_rule"],
                                int(item["consecutive_contradictions"]),
                                now_ns,
                            ),
                        )
                    conn.commit()
                finally:
                    conn.close()

        return directives

    def prove_isolated_roundtrip_rollback(self, work_dir: Path | str) -> Dict[str, Any]:
        """Prove ECL persistence and rollback in a fresh isolated directory.

        The probe never uses the default/native OpenClaw memory path and never
        exports its synthetic roundtrip arm into a production UCB snapshot.
        """
        base = Path(work_dir)
        base.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="cognee-ecl-proof-", dir=str(base)) as tmp:
            storage = Path(tmp) / "cognee_feedback.json"
            probe = CogneeEclPipeline(storage_path=str(storage))
            if not probe.engine.save_feedback():
                raise RuntimeError("could not initialize isolated Cognee baseline")
            baseline = probe.engine.export_state_snapshot()
            baseline_digest = probe.engine.state_digest(baseline)
            raw = {
                "run_id": "ROUNDTRIP-ROLLBACK-PROBE",
                "target_package": "isolated_package",
                "target_module": "isolated_module",
                "target_function": "isolated_function",
                "tool_name": "sui_prover",
                "execution_status": "SUCCESS",
                "property_status": "CONTRADICTED",
                "error_message": "oracle staleness boundary contradiction",
            }
            _, insight, load_summary = probe.execute_ecl_cycle(
                raw, strategy_arm="isolated_roundtrip_probe"
            )
            reloaded = CogneeEclPipeline(storage_path=str(storage))
            roundtrip_snapshot = reloaded.engine.export_state_snapshot()
            roundtrip_ok = (
                len(reloaded.engine.insights) == 1
                and reloaded.engine.insights[0].insight_id == insight.insight_id
                and reloaded.get_strategy_penalty("isolated_roundtrip_probe")
                == load_summary["updated_cumulative_penalty"]
            )
            roundtrip_digest = reloaded.engine.state_digest(roundtrip_snapshot)
            reloaded.engine.restore_state_snapshot(baseline, persist=True)
            verified = CogneeEclPipeline(storage_path=str(storage))
            rollback_snapshot = verified.engine.export_state_snapshot()
            rollback_digest = verified.engine.state_digest(rollback_snapshot)
            rollback_ok = (
                rollback_digest == baseline_digest
                and not verified.engine.insights
                and not verified.engine.strategy_penalties
            )
            return {
                "status": "ROUNDTRIP_ROLLBACK_VERIFIED" if roundtrip_ok and rollback_ok else "ROUNDTRIP_ROLLBACK_FAILED",
                "roundtrip_ok": roundtrip_ok,
                "rollback_ok": rollback_ok,
                "baseline_digest": baseline_digest,
                "roundtrip_digest": roundtrip_digest,
                "rollback_digest": rollback_digest,
                "content_digest": hashlib.sha256(
                    json.dumps(asdict(insight), sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest(),
                "run_id": raw["run_id"],
                "load_summary": load_summary,
                "native_openclaw_memory_touched": False,
                "production_ucb_exported": False,
                "evidence_grade": "E1",
                "e3": 0,
                "full_loop_accepted": False,
            }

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
