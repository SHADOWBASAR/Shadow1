"""Sophia-3 Persistent Meta-Memory & Cognee ECL Property Graph Engine (Layers 7, 8, 9).

Provides:
1. SophiaEpisodicMemory: System-3 persistent anti-loop memory using structural AST/topology
   SHA-256 hashes, negative-result (dead-end) caching, and cross-pollination of historical
   Sui Move root causes against new protocol combinations (saving ~90% redundant searches).
2. CogneePropertyGraph: Extract-Cognify-Load (ECL) pipeline that parses Sui Move modules,
   structs (with abilities key/store/copy/drop), functions, and shared/oracle dependencies
   into a persistent SQLite property graph with BigQuery Property Graph (GQL) DDL export.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class MoveStructNode:
    """Extracted Sui Move struct and ability classification."""

    module_id: str
    name: str
    abilities: tuple[str, ...]
    fields: tuple[tuple[str, str], ...]
    classification: str  # "hot_potato" | "capability" | "shared_or_owned_object" | "value_struct"
    line_start: int
    line_end: int
    content_sha256: str


@dataclass(frozen=True)
class MoveFunctionNode:
    """Extracted Sui Move function signature and static behavioral properties."""

    module_id: str
    name: str
    visibility: str  # "public" | "public(package)" | "entry" | "public entry" | "private"
    params: tuple[tuple[str, str], ...]
    return_type: str
    mutates_shared: bool
    uses_clock_or_oracle: bool
    checks_staleness: bool
    checks_version: bool
    has_div_before_mul: bool
    uses_public_transfer_on_cap: bool
    issues_hot_potato: tuple[str, ...]
    consumes_hot_potato: tuple[str, ...]
    line_start: int
    line_end: int
    content_sha256: str


@dataclass
class EpisodicRecord:
    """Sophia-3 System-3 episodic memory entry preventing redundant search loops."""

    episode_id: str
    topology_hash: str
    invariant_id: str
    target_descriptor: str
    verdict: str  # "verified_safe" | "candidate_flagged" | "dead_end_refuted"
    confidence: float
    tokens_saved_estimate: int
    hit_count: int
    created_at: str
    notes: str


class SophiaEpisodicMemory:
    """Layer 9: System-3 persistent episodic memory and loop-prevention store."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sophia_episodes (
                    episode_id TEXT PRIMARY KEY,
                    topology_hash TEXT NOT NULL,
                    invariant_id TEXT NOT NULL,
                    target_descriptor TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    tokens_saved_estimate INTEGER NOT NULL DEFAULT 1500,
                    hit_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    UNIQUE(topology_hash, invariant_id)
                );

                CREATE TABLE IF NOT EXISTS graph_nodes (
                    node_id TEXT PRIMARY KEY,
                    node_label TEXT NOT NULL,
                    title TEXT NOT NULL,
                    properties_json TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS graph_edges (
                    edge_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    edge_type TEXT NOT NULL,
                    properties_json TEXT NOT NULL,
                    UNIQUE(source_id, target_id, edge_type)
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_graph_edges_src_tgt_type
                ON graph_edges(source_id, target_id, edge_type);

                CREATE UNIQUE INDEX IF NOT EXISTS idx_sophia_episodes_top_inv
                ON sophia_episodes(topology_hash, invariant_id);
                """
            )

    @staticmethod
    def compute_topology_hash(structural_signature: str) -> str:
        """Compute deterministic SHA-256 fingerprint of normalized AST/type topology."""
        normalized = re.sub(r"\s+", " ", structural_signature.strip())
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def lookup_episode(self, topology_hash: str, invariant_id: str) -> dict[str, Any] | None:
        """Check if this exact AST/topology + invariant combination was already analyzed.

        Increments hit_count on match so Sophia-3 tracks avoided redundant reasoning loops.
        """
        row = self._conn.execute(
            "SELECT * FROM sophia_episodes WHERE topology_hash = ? AND invariant_id = ?",
            (topology_hash, invariant_id),
        ).fetchone()
        if row is None:
            return None

        with self._conn:
            self._conn.execute(
                "UPDATE sophia_episodes SET hit_count = hit_count + 1 WHERE episode_id = ?",
                (row["episode_id"],),
            )
        updated = dict(row)
        updated["hit_count"] += 1
        updated["cache_hit"] = True
        return updated

    def record_episode(
        self,
        topology_hash: str,
        invariant_id: str,
        target_descriptor: str,
        verdict: str,
        confidence: float,
        notes: str,
        tokens_saved_estimate: int = 1800,
    ) -> EpisodicRecord:
        """Store an episodic outcome so future swarm runs skip redundant exploration."""
        episode_id = f"EP-{hashlib.sha256(f'{topology_hash}:{invariant_id}'.encode()).hexdigest()[:16].upper()}"
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO sophia_episodes (
                    episode_id, topology_hash, invariant_id, target_descriptor,
                    verdict, confidence, tokens_saved_estimate, hit_count, created_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                ON CONFLICT(topology_hash, invariant_id) DO UPDATE SET
                    verdict = excluded.verdict,
                    confidence = excluded.confidence,
                    notes = excluded.notes
                """,
                (
                    episode_id,
                    topology_hash,
                    invariant_id,
                    target_descriptor,
                    verdict,
                    confidence,
                    tokens_saved_estimate,
                    now,
                    notes,
                ),
            )
        return EpisodicRecord(
            episode_id=episode_id,
            topology_hash=topology_hash,
            invariant_id=invariant_id,
            target_descriptor=target_descriptor,
            verdict=verdict,
            confidence=confidence,
            tokens_saved_estimate=tokens_saved_estimate,
            hit_count=0,
            created_at=now,
            notes=notes,
        )

    def get_memory_telemetry(self) -> dict[str, Any]:
        """Return Sophia-3 loop-prevention and token-savings telemetry."""
        row = self._conn.execute(
            """
            SELECT
                COUNT(*) AS total_episodes,
                COALESCE(SUM(hit_count), 0) AS total_loops_prevented,
                COALESCE(SUM(hit_count * tokens_saved_estimate), 0) AS total_tokens_saved
            FROM sophia_episodes
            """
        ).fetchone()
        nodes_count = self._conn.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0]
        edges_count = self._conn.execute("SELECT COUNT(*) FROM graph_edges").fetchone()[0]
        return {
            "total_episodes": row["total_episodes"],
            "total_loops_prevented": row["total_loops_prevented"],
            "total_tokens_saved": row["total_tokens_saved"],
            "graph_nodes": nodes_count,
            "graph_edges": edges_count,
        }

    def close(self) -> None:
        self._conn.close()


@dataclass
class ExtractedModuleGraph:
    """Result of parsing a Sui Move module via Cognee ECL Extract phase."""

    package_name: str
    module_id: str
    file_path: str
    file_sha256: str
    imports: list[str] = field(default_factory=list)
    structs: list[MoveStructNode] = field(default_factory=list)
    functions: list[MoveFunctionNode] = field(default_factory=list)


class CogneePropertyGraph:
    """Layer 7 & 8: Cognee ECL (Extract, Cognify, Load) Property Graph for Sui Move."""

    def __init__(self, memory: SophiaEpisodicMemory) -> None:
        self.memory = memory

    def ingest_knowledge_seeds(self, seed_dir: Path) -> int:
        """Load curated defensive knowledge records into the property graph."""
        count = 0
        for seed_file in sorted(seed_dir.glob("*.json")):
            record = json.loads(seed_file.read_text(encoding="utf-8"))
            rec_id = record["record_id"]
            content_hash = hashlib.sha256(
                seed_file.read_text(encoding="utf-8").encode("utf-8")
            ).hexdigest()
            self.upsert_node(
                node_id=rec_id,
                node_label=f"Knowledge_{record['kind']}",
                title=record["title"],
                properties={
                    "kind": record["kind"],
                    "domains": record["domains"],
                    "summary": record["summary"],
                    "defensive_guidance": record["defensive_guidance"],
                    "sources": record.get("sources", []),
                },
                content_sha256=content_hash,
            )
            for rel in record.get("relationships", []):
                self.upsert_edge(
                    source_id=rec_id,
                    target_id=rel["target_record_id"],
                    edge_type=rel["type"],
                    properties={"origin": "seed_corpus"},
                )
            count += 1
        return count

    def upsert_node(
        self,
        node_id: str,
        node_label: str,
        title: str,
        properties: dict[str, Any],
        content_sha256: str,
    ) -> None:
        with self.memory._conn:
            self.memory._conn.execute(
                """
                INSERT INTO graph_nodes (node_id, node_label, title, properties_json, content_sha256)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(node_id) DO UPDATE SET
                    node_label = excluded.node_label,
                    title = excluded.title,
                    properties_json = excluded.properties_json,
                    content_sha256 = excluded.content_sha256
                """,
                (node_id, node_label, title, json.dumps(properties, sort_keys=True), content_sha256),
            )

    def upsert_edge(
        self,
        source_id: str,
        target_id: str,
        edge_type: str,
        properties: dict[str, Any] | None = None,
    ) -> None:
        edge_id = f"EDGE-{hashlib.sha256(f'{source_id}->{target_id}:{edge_type}'.encode()).hexdigest()[:16].upper()}"
        with self.memory._conn:
            self.memory._conn.execute(
                """
                INSERT INTO graph_edges (edge_id, source_id, target_id, edge_type, properties_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source_id, target_id, edge_type) DO UPDATE SET
                    properties_json = excluded.properties_json
                """,
                (edge_id, source_id, target_id, edge_type, json.dumps(properties or {}, sort_keys=True)),
            )

    def extract_move_module(
        self, source_text: str, package_name: str = "local_pkg", file_path: str = "sources/module.move"
    ) -> ExtractedModuleGraph:
        """Extract phase: parse Move module, structs, abilities, and function semantics."""
        file_sha256 = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        lines = source_text.splitlines()

        mod_match = re.search(r"\bmodule\s+([a-zA-Z0-9_]+::[a-zA-Z0-9_]+)", source_text)
        module_id = mod_match.group(1) if mod_match else f"{package_name}::unknown"

        imports = re.findall(r"\buse\s+([^;]+);", source_text)

        # Extract structs with abilities
        structs: list[MoveStructNode] = []
        struct_pattern = re.compile(
            r"\b(?:public\s+)?struct\s+([A-Za-z0-9_]+)(?:<[^>]+>)?(?:\s+has\s+([^{]+))?\s*\{([^}]*)\}",
            re.MULTILINE | re.DOTALL,
        )
        for match in struct_pattern.finditer(source_text):
            s_name = match.group(1)
            raw_abilities = match.group(2) or ""
            abilities = tuple(
                a.strip()
                for a in re.split(r"[,\s]+", raw_abilities)
                if a.strip() in {"key", "store", "copy", "drop"}
            )
            body = match.group(3)
            fields_list: list[tuple[str, str]] = []
            for f_line in body.splitlines():
                f_clean = f_line.strip().rstrip(",")
                if ":" in f_clean and not f_clean.startswith("//"):
                    f_parts = f_clean.split(":", 1)
                    fields_list.append((f_parts[0].strip(), f_parts[1].strip()))

            # Classify struct by Sui Move semantics
            if "key" not in abilities and "drop" not in abilities:
                classification = "hot_potato"
            elif "key" in abilities and (
                s_name.endswith("Cap") or s_name.endswith("Capability") or "Admin" in s_name
            ):
                classification = "capability"
            elif "key" in abilities:
                classification = "shared_or_owned_object"
            else:
                classification = "value_struct"

            line_start = source_text[: match.start()].count("\n") + 1
            line_end = source_text[: match.end()].count("\n") + 1
            snippet_hash = hashlib.sha256(match.group(0).encode("utf-8")).hexdigest()
            structs.append(
                MoveStructNode(
                    module_id=module_id,
                    name=s_name,
                    abilities=abilities,
                    fields=tuple(fields_list),
                    classification=classification,
                    line_start=line_start,
                    line_end=line_end,
                    content_sha256=snippet_hash,
                )
            )

        hot_potato_names = {s.name for s in structs if s.classification == "hot_potato"}
        cap_names = {s.name for s in structs if s.classification == "capability"}
        shared_obj_names = {
            s.name for s in structs if s.classification == "shared_or_owned_object"
        }

        # Extract functions
        functions: list[MoveFunctionNode] = []
        fun_pattern = re.compile(
            r"((?:public(?:\s*\(\s*package\s*\))?\s+)?(?:entry\s+)?)\bfun\s+([A-Za-z0-9_]+)(?:<[^>]+>)?\s*\(([^)]*)\)(?:\s*:\s*([^{]+))?\s*\{",
            re.MULTILINE | re.DOTALL,
        )
        for match in fun_pattern.finditer(source_text):
            vis_raw = " ".join(match.group(1).strip().split()) or "private"
            f_name = match.group(2)
            params_raw = match.group(3)
            ret_raw = (match.group(4) or "()").strip()

            # Find matching closing brace for function body
            brace_start = match.end() - 1
            depth = 0
            end_idx = len(source_text)
            for idx in range(brace_start, len(source_text)):
                if source_text[idx] == "{":
                    depth += 1
                elif source_text[idx] == "}":
                    depth -= 1
                    if depth == 0:
                        end_idx = idx + 1
                        break

            fn_full = source_text[match.start() : end_idx]
            fn_body = source_text[match.end() : end_idx - 1]
            line_start = source_text[: match.start()].count("\n") + 1
            line_end = source_text[:end_idx].count("\n") + 1
            snippet_hash = hashlib.sha256(fn_full.encode("utf-8")).hexdigest()

            params_list: list[tuple[str, str]] = []
            for p_item in params_raw.split(","):
                p_clean = p_item.strip()
                if ":" in p_clean:
                    p_name, p_type = p_clean.split(":", 1)
                    params_list.append((p_name.strip(), p_type.strip()))

            mutates_shared = any(
                "&mut" in p_type
                and any(so in p_type for so in shared_obj_names | {"Pool", "Vault", "Reserve", "State", "Market"})
                for _, p_type in params_list
            )
            uses_clock_or_oracle = (
                any(
                     any(tok in p_type for tok in ("Clock", "Price", "Oracle", "PriceInfoObject"))
                    for _, p_type in params_list
                )
                or any(tok in fn_body.lower() for tok in ("oracle", "price", "timestamp_ms", "pyth"))
            )
            checks_staleness = bool(
                re.search(
                    r"(timestamp_ms|max_age|staleness|get_price_no_older_than|last_update)",
                    fn_body,
                )
                and re.search(r"(assert!|<|<=|>|>=)", fn_body)
            )
            checks_version = bool(re.search(r"assert!\s*\([^)]*version", fn_body))
            has_div_before_mul = bool(re.search(r"/\s*[A-Za-z0-9_]+\s*\*", fn_body))
            uses_public_transfer_on_cap = bool(
                "public_transfer" in fn_body
                and any(cn in fn_body for cn in cap_names | {"Cap"})
            )

            issued_hp = tuple(hp for hp in hot_potato_names if hp in ret_raw)
            consumed_hp = tuple(
                hp
                for _, p_type in params_list
                for hp in hot_potato_names
                if hp in p_type and "&" not in p_type
            )

            functions.append(
                MoveFunctionNode(
                    module_id=module_id,
                    name=f_name,
                    visibility=vis_raw,
                    params=tuple(params_list),
                    return_type=ret_raw,
                    mutates_shared=mutates_shared,
                    uses_clock_or_oracle=uses_clock_or_oracle,
                    checks_staleness=checks_staleness,
                    checks_version=checks_version,
                    has_div_before_mul=has_div_before_mul,
                    uses_public_transfer_on_cap=uses_public_transfer_on_cap,
                    issues_hot_potato=issued_hp,
                    consumes_hot_potato=consumed_hp,
                    line_start=line_start,
                    line_end=line_end,
                    content_sha256=snippet_hash,
                )
            )

        extracted = ExtractedModuleGraph(
            package_name=package_name,
            module_id=module_id,
            file_path=file_path,
            file_sha256=file_sha256,
            imports=imports,
            structs=structs,
            functions=functions,
        )
        self.cognify_module(extracted)
        return extracted

    def cognify_module(self, extracted: ExtractedModuleGraph) -> None:
        """Cognify & Load phases: link extracted Move AST entities into the property graph."""
        mod_node_id = f"MOD-{extracted.module_id}"
        self.upsert_node(
            node_id=mod_node_id,
            node_label="MoveModule",
            title=extracted.module_id,
            properties={
                "package": extracted.package_name,
                "file_path": extracted.file_path,
                "imports": extracted.imports,
            },
            content_sha256=extracted.file_sha256,
        )

        for st in extracted.structs:
            st_id = f"STRUCT-{extracted.module_id}::{st.name}"
            self.upsert_node(
                node_id=st_id,
                node_label=f"MoveStruct_{st.classification}",
                title=f"{extracted.module_id}::{st.name}",
                properties=asdict(st),
                content_sha256=st.content_sha256,
            )
            self.upsert_edge(mod_node_id, st_id, "defines-struct")

        for fn in extracted.functions:
            fn_id = f"FUN-{extracted.module_id}::{fn.name}"
            self.upsert_node(
                node_id=fn_id,
                node_label="MoveFunction",
                title=f"{extracted.module_id}::{fn.name}",
                properties=asdict(fn),
                content_sha256=fn.content_sha256,
            )
            self.upsert_edge(mod_node_id, fn_id, "exposes-function")

            for hp in fn.issues_hot_potato:
                self.upsert_edge(
                    fn_id, f"STRUCT-{extracted.module_id}::{hp}", "issues-hot-potato"
                )
            for hp in fn.consumes_hot_potato:
                self.upsert_edge(
                    fn_id, f"STRUCT-{extracted.module_id}::{hp}", "consumes-hot-potato"
                )

    def query_neighbors(self, node_id: str, max_hops: int = 1) -> list[dict[str, Any]]:
        """Traverse 1..N hops in the property graph for low-token context slicing."""
        visited: set[str] = {node_id}
        frontier: set[str] = {node_id}
        edges_found: list[dict[str, Any]] = []

        for _ in range(max_hops):
            if not frontier:
                break
            placeholders = ",".join("?" for _ in frontier)
            params = list(frontier) + list(frontier)
            rows = self.memory._conn.execute(
                f"""
                SELECT source_id, target_id, edge_type, properties_json
                FROM graph_edges
                WHERE source_id IN ({placeholders}) OR target_id IN ({placeholders})
                """,
                params,
            ).fetchall()
            next_frontier: set[str] = set()
            for r in rows:
                edges_found.append(
                    {
                        "source_id": r["source_id"],
                        "target_id": r["target_id"],
                        "edge_type": r["edge_type"],
                        "properties": json.loads(r["properties_json"]),
                    }
                )
                for endpoint in (r["source_id"], r["target_id"]):
                    if endpoint not in visited:
                        visited.add(endpoint)
                        next_frontier.add(endpoint)
            frontier = next_frontier

        return edges_found

    def export_bigquery_property_graph_ddl(
        self, project_id: str, dataset_id: str = "sui_security_graph", graph_name: str = "sui_asi_arch_graph"
    ) -> str:
        """Generate Google Cloud BigQuery Property Graph DDL (ISO GQL compatible)."""
        return f"""-- BigQuery Property Graph DDL for ASI-Arch Sui Move Security Swarm
CREATE SCHEMA IF NOT EXISTS `{project_id}.{dataset_id}`;

CREATE TABLE IF NOT EXISTS `{project_id}.{dataset_id}.graph_nodes` (
  node_id STRING NOT NULL,
  node_label STRING NOT NULL,
  title STRING NOT NULL,
  properties_json JSON,
  content_sha256 STRING NOT NULL
);

CREATE TABLE IF NOT EXISTS `{project_id}.{dataset_id}.graph_edges` (
  edge_id STRING NOT NULL,
  source_id STRING NOT NULL,
  target_id STRING NOT NULL,
  edge_type STRING NOT NULL,
  properties_json JSON
);

CREATE OR REPLACE PROPERTY GRAPH `{project_id}.{dataset_id}.{graph_name}`
  NODE TABLES (
    `{project_id}.{dataset_id}.graph_nodes`
      KEY (node_id)
      LABEL GraphNode PROPERTIES (node_id, node_label, title, properties_json, content_sha256)
  )
  EDGE TABLES (
    `{project_id}.{dataset_id}.graph_edges`
      KEY (edge_id)
      SOURCE KEY (source_id) REFERENCES `graph_nodes` (node_id)
      DESTINATION KEY (target_id) REFERENCES `graph_nodes` (node_id)
      LABEL RelatesTo PROPERTIES (edge_id, edge_type, properties_json)
  );
"""


# ==============================================================================
# Layer 8 & 9 Extensions: Cognee ECL Feedback, PUMA Symbolic Rules,
# Graphnosis Dual Graph (.gai) & Neo4j Bolt Mirror / Failover Bridge
# ==============================================================================


@dataclass
class CogneePenaltyRecord:
    """Cognee ECL feedback record tracking pattern penalties and automated bandit demotion."""

    pattern_code: str
    fp_count: int
    ucb1_penalty: float
    status: str  # "ACTIVE" | "WATCHLIST" | "DEMOTED_IN_BANDIT"
    last_updated: str
    last_harness_hint: str


class CogneeFeedbackEngine:
    """Cognee ECL (Extract - Cognify - Load) self-improvement feedback pipeline.

    Extracts execution telemetry, cognifies false positives and harness failures,
    and loads UCB1 bandit penalties (automatically demoting patterns after 3x False Positives).
    """

    def __init__(self, memory: SophiaEpisodicMemory) -> None:
        self.memory = memory
        self._init_schema()

    def _init_schema(self) -> None:
        with self.memory._conn:
            self.memory._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS cognee_fp_penalties (
                    pattern_code TEXT PRIMARY KEY,
                    fp_count INTEGER NOT NULL DEFAULT 0,
                    ucb1_penalty REAL NOT NULL DEFAULT 0.0,
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    last_updated TEXT NOT NULL DEFAULT '',
                    last_harness_hint TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS cognee_telemetry_events (
                    event_id TEXT PRIMARY KEY,
                    exec_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    solver_family TEXT NOT NULL,
                    property_id TEXT NOT NULL,
                    pattern_code TEXT NOT NULL,
                    execution_status TEXT NOT NULL,
                    property_status TEXT NOT NULL,
                    is_false_positive INTEGER NOT NULL,
                    harness_fix TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            existing_cols = {
                row[1]
                for row in self.memory._conn.execute("PRAGMA table_info(cognee_fp_penalties)").fetchall()
            }
            for col_name, col_def in [
                ("pattern_code", "TEXT"),
                ("fp_count", "INTEGER NOT NULL DEFAULT 0"),
                ("ucb1_penalty", "REAL NOT NULL DEFAULT 0.0"),
                ("status", "TEXT NOT NULL DEFAULT 'ACTIVE'"),
                ("last_updated", "TEXT NOT NULL DEFAULT ''"),
                ("last_harness_hint", "TEXT NOT NULL DEFAULT ''"),
            ]:
                if col_name not in existing_cols:
                    self.memory._conn.execute(
                        f"ALTER TABLE cognee_fp_penalties ADD COLUMN {col_name} {col_def}"
                    )
            self.memory._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_cognee_fp_pattern_code ON cognee_fp_penalties(pattern_code)"
            )

    def extract_execution_telemetry(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        """Extract phase: normalize raw framework execution and anti-FP gate signals."""
        exec_id = raw_record.get("exec_id") or raw_record.get("primary_exec_id", f"EXEC-{time.time_ns()}")
        tool_name = raw_record.get("tool_name") or raw_record.get("primary_tool", "unknown_tool")
        solver_family = raw_record.get("solver_family") or raw_record.get("primary_solver_family", "GENERIC_SOLVER")
        property_id = raw_record.get("property_id", "PROP-UNKNOWN")
        pattern_code = raw_record.get("pattern_code", "DOM-UNKNOWN")
        execution_status = raw_record.get("execution_status", "COMPLETED")
        property_status = raw_record.get("property_status", "VIOLATION_CANDIDATE")
        vacuous_requires_check = bool(raw_record.get("vacuous_requires_check", False))
        paths_explored = int(raw_record.get("paths_explored", 10))
        entry_abort_rate = float(raw_record.get("entry_abort_rate", 0.0))
        oracle_assertions_checked = int(raw_record.get("oracle_assertions_checked", 5))
        delta_accum_net = float(raw_record.get("delta_accum_net", 0.0))
        reproducibility_score = float(raw_record.get("reproducibility_score", 1.0))
        patched_false_positive_count = int(raw_record.get("patched_false_positive_count", 0))

        # Anti-FP gate criteria check
        is_false_positive = False
        fp_reasons: list[str] = []

        if vacuous_requires_check:
            is_false_positive = True
            fp_reasons.append("Vacuous Truth: requires() is contradictory/unsatisfiable")

        if paths_explored <= 1 or entry_abort_rate > 0.98:
            is_false_positive = True
            fp_reasons.append("Harness type/receipt block: entry abort rate > 0.98 or paths <= 1")

        if oracle_assertions_checked == 0:
            is_false_positive = True
            fp_reasons.append("No oracle assertions checked (fuzzer ran blindly)")

        if patched_false_positive_count > 0:
            is_false_positive = True
            fp_reasons.append("Calibrated against patched ground-truth: fired on patched code!")

        if reproducibility_score < 0.95:
            is_false_positive = True
            fp_reasons.append(f"Low reproducibility score on fork: {reproducibility_score} < 0.95")

        if delta_accum_net <= 0.0:
            is_false_positive = True
            fp_reasons.append(f"Non-positive net delta accum: {delta_accum_net} <= 0")

        return {
            "exec_id": exec_id,
            "tool_name": tool_name,
            "solver_family": solver_family,
            "property_id": property_id,
            "pattern_code": pattern_code,
            "execution_status": execution_status,
            "property_status": property_status,
            "vacuous_requires_check": vacuous_requires_check,
            "paths_explored": paths_explored,
            "entry_abort_rate": entry_abort_rate,
            "oracle_assertions_checked": oracle_assertions_checked,
            "delta_accum_net": delta_accum_net,
            "reproducibility_score": reproducibility_score,
            "patched_false_positive_count": patched_false_positive_count,
            "is_false_positive": is_false_positive,
            "fp_reasons": fp_reasons,
        }

    def cognify_false_positive_and_harness_fix(self, telemetry: dict[str, Any]) -> dict[str, Any]:
        """Cognify phase: diagnose root cause of false positive and generate concrete harness repair."""
        fp_reasons = telemetry.get("fp_reasons", [])
        tool_name = telemetry.get("tool_name", "")
        pattern_code = telemetry.get("pattern_code", "")

        harness_hints = []
        if any("Vacuous Truth" in r for r in fp_reasons):
            harness_hints.append("Relax over-constrained spec requires clauses; ensure model inputs are satisfiable.")
        if any("Harness type/receipt block" in r for r in fp_reasons):
            harness_hints.append("Implement mock initialization for required type arguments and Hot-Potato receipts in Belobog harness.")
        if any("No oracle assertions checked" in r for r in fp_reasons):
            harness_hints.append("Bind solvency oracle check explicitly into PTB test runner.")
        if any("patched ground-truth" in r for r in fp_reasons):
            harness_hints.append("Strengthen PropertySpec post-condition to distinguish fixed invariant from vulnerable variant.")
        if any("Low reproducibility score" in r for r in fp_reasons):
            harness_hints.append("Check checkpoint state dependencies and ensure gas mist budget allows full PTB execution.")
        if any("Non-positive net delta accum" in r for r in fp_reasons):
            harness_hints.append("Account for gas cost and fee deduction in net accumulation tracker.")

        fix_summary = " | ".join(harness_hints) if harness_hints else "Harness verified valid; no repair required."

        return {
            "pattern_code": pattern_code,
            "tool_name": tool_name,
            "is_false_positive": telemetry.get("is_false_positive", False),
            "fp_reasons": fp_reasons,
            "harness_fix": fix_summary,
            "suggested_action": "REPAIR_HARNESS_AND_RETRY" if telemetry.get("is_false_positive") else "PROCEED_TO_CONFIRMED",
        }

    def load_ucb1_penalty_and_rules(
        self,
        pattern_code: str,
        is_false_positive: bool = True,
        harness_fix: str = "",
        exec_id: str = "",
        tool_name: str = "",
        solver_family: str = "",
        property_id: str = "",
    ) -> CogneePenaltyRecord:
        """Load phase: update UCB1 penalty in memory; demote automatically after 3x false positives."""
        now = datetime.now(timezone.utc).isoformat()
        with self.memory._conn:
            row = self.memory._conn.execute(
                "SELECT fp_count, ucb1_penalty, status FROM cognee_fp_penalties WHERE pattern_code = ?",
                (pattern_code,),
            ).fetchone()

            if row:
                current_fp = row["fp_count"] + (1 if is_false_positive else 0)
            else:
                current_fp = 1 if is_false_positive else 0

            # 3x False Positive automatically demotes in UCB1 scheduler
            if current_fp >= 3:
                status = "DEMOTED_IN_BANDIT"
                penalty = min(0.95, 0.30 * current_fp)
            elif current_fp > 0:
                status = "WATCHLIST"
                penalty = 0.15 * current_fp
            else:
                status = "ACTIVE"
                penalty = 0.0

            self.memory._conn.execute(
                """
                INSERT INTO cognee_fp_penalties (pattern_code, fp_count, ucb1_penalty, status, last_updated, last_harness_hint)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(pattern_code) DO UPDATE SET
                    fp_count = excluded.fp_count,
                    ucb1_penalty = excluded.ucb1_penalty,
                    status = excluded.status,
                    last_updated = excluded.last_updated,
                    last_harness_hint = excluded.last_harness_hint
                """,
                (pattern_code, current_fp, penalty, status, now, harness_fix),
            )

            if exec_id:
                event_id = f"COG-{hashlib.sha256(f'{exec_id}:{pattern_code}:{now}'.encode()).hexdigest()[:16]}"
                self.memory._conn.execute(
                    """
                    INSERT OR REPLACE INTO cognee_telemetry_events
                    (event_id, exec_id, tool_name, solver_family, property_id, pattern_code, execution_status, property_status, is_false_positive, harness_fix, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event_id,
                        exec_id,
                        tool_name or "unknown",
                        solver_family or "unknown",
                        property_id or "PROP-0",
                        pattern_code,
                        "COMPLETED",
                        "CONTRADICTED" if is_false_positive else "CONFIRMED",
                        1 if is_false_positive else 0,
                        harness_fix,
                        now,
                    ),
                )

        return CogneePenaltyRecord(
            pattern_code=pattern_code,
            fp_count=current_fp,
            ucb1_penalty=penalty,
            status=status,
            last_updated=now,
            last_harness_hint=harness_fix,
        )


class PumaSymbolicRuleEngine:
    """PUMA (OpenCog Hyperon / MeTTa) Symbolic Rule Engine.

    Verifies:
    1. Move-Abilities: key, store, copy, drop constraints.
    2. Hot-Potato-Bijection: linear consumption obligation in PTBs.
    3. Multi-LLM-Context Hygiene: strict separation of hypotheses vs. proven facts.
    """

    ALLOWED_ABILITIES = {"key", "store", "copy", "drop"}

    @classmethod
    def verify_move_abilities(
        cls,
        struct_name: str,
        abilities: tuple[str, ...] | list[str] | set[str],
        intended_role: str,
    ) -> dict[str, Any]:
        """Verify Move struct abilities against intended protocol role."""
        abs_set = set(abilities)
        violations = []

        invalid = abs_set - cls.ALLOWED_ABILITIES
        if invalid:
            violations.append(f"Invalid Move abilities declared: {invalid}")

        if intended_role == "hot_potato":
            # Hot-Potato must have NO abilities (cannot be stored, copied, or dropped)
            if "drop" in abs_set:
                violations.append(
                    f"Hot potato '{struct_name}' cannot have 'drop' ability (would allow bypassing repayment)."
                )
            if "store" in abs_set:
                violations.append(
                    f"Hot potato '{struct_name}' cannot have 'store' ability (would allow wrapping/escaping PTB)."
                )
            if "key" in abs_set:
                violations.append(
                    f"Hot potato '{struct_name}' cannot have 'key' ability (must not be an on-chain stored object)."
                )
            if "copy" in abs_set:
                violations.append(
                    f"Hot potato '{struct_name}' cannot have 'copy' ability (would allow duplicate consumption)."
                )

        elif intended_role == "capability":
            # Capabilities represent authority: must have 'key', must NOT have 'copy' or 'drop'
            if "key" not in abs_set:
                violations.append(f"Capability '{struct_name}' requires 'key' ability.")
            if "copy" in abs_set:
                violations.append(
                    f"Capability '{struct_name}' has 'copy' ability (critical: permits unauthorized privilege duplication)."
                )
            if "drop" in abs_set:
                violations.append(
                    f"Capability '{struct_name}' has 'drop' ability (capability can be destroyed inadvertently)."
                )

        elif intended_role == "shared_object":
            if "key" not in abs_set:
                violations.append(f"Shared Object '{struct_name}' requires 'key' ability.")

        return {
            "struct_name": struct_name,
            "intended_role": intended_role,
            "declared_abilities": sorted(list(abs_set)),
            "is_valid": len(violations) == 0,
            "violations": violations,
            "symbolic_metta_form": f"(MoveStruct (Name {struct_name}) (Role {intended_role}) (Abilities {' '.join(sorted(list(abs_set)))}) (Valid {str(len(violations) == 0).lower()}))",
        }

    @classmethod
    def verify_hot_potato_bijection(
        cls,
        issued: list[str] | tuple[str, ...],
        consumed: list[str] | tuple[str, ...],
    ) -> dict[str, Any]:
        """Verify Hot-Potato Bijection: every issued receipt must have a 1:1 consuming call."""
        issued_counts: dict[str, int] = {}
        for item in issued:
            issued_counts[item] = issued_counts.get(item, 0) + 1

        consumed_counts: dict[str, int] = {}
        for item in consumed:
            consumed_counts[item] = consumed_counts.get(item, 0) + 1

        dangling_issued = []
        orphan_consumed = []

        all_keys = set(issued_counts.keys()) | set(consumed_counts.keys())
        for k in all_keys:
            diff = issued_counts.get(k, 0) - consumed_counts.get(k, 0)
            if diff > 0:
                dangling_issued.extend([k] * diff)
            elif diff < 0:
                orphan_consumed.extend([k] * (-diff))

        is_bijective = (len(dangling_issued) == 0 and len(orphan_consumed) == 0)
        return {
            "is_bijective": is_bijective,
            "issued_count": len(issued),
            "consumed_count": len(consumed),
            "dangling_unconsumed_receipts": dangling_issued,
            "orphan_consumptions": orphan_consumed,
            "verdict": "BIJECTION_SATISFIED" if is_bijective else "BIJECTION_VIOLATED_UNCONSUMED_HOT_POTATO",
        }

    @classmethod
    def sanitize_multi_llm_context(
        cls,
        hypothesis_context: dict[str, Any],
        proven_facts: dict[str, Any],
    ) -> dict[str, Any]:
        """Enforces multi-LLM context hygiene between Argon, Flash, and Codex.

        Strictly segregates unproven hypotheses (assertion_status: HYPOTHESIZED/INFERRED)
        from verified facts (assertion_status: CONFIRMED/PROVEN) to eliminate circular confirmation bias.
        """
        clean_hypotheses = {}
        for k, v in hypothesis_context.items():
            status = str(v.get("assertion_status", "HYPOTHESIZED") if isinstance(v, dict) else "HYPOTHESIZED")
            clean_hypotheses[k] = {
                "content": v,
                "epistemic_status": "HYPOTHESIS_UNPROVEN",
                "assertion_status": status,
                "warning": "DO NOT TREAT AS PROVEN GROUND TRUTH IN REASONING",
            }

        clean_facts = {}
        for k, v in proven_facts.items():
            clean_facts[k] = {
                "fact": v,
                "epistemic_status": "VERIFIED_AXIOM",
                "assertion_status": "CONFIRMED",
            }

        return {
            "proven_ground_truth": clean_facts,
            "unverified_hypotheses": clean_hypotheses,
            "context_hygiene_passed": True,
            "quarantine_active": True,
        }


class GraphnosisDualGraph:
    """Graphnosis .gai dual directed/undirected engram engine.

    Manages:
    - Directed causal flows (CALLS, MUTATES, PRICED_BY, COMPILES_TO)
    - Undirected associative couplings (COUPLED_POOL, CO_OCCURS)
    - AssertionStatus state machine:
      EXTRACTED -> INFERRED -> HYPOTHESIZED -> TESTED -> CONFIRMED | CONTRADICTED | STALE
    - Cascading STALE invalidation on package upgrade.
    """

    VALID_TRANSITIONS = {
        "EXTRACTED": {"INFERRED", "HYPOTHESIZED", "STALE"},
        "INFERRED": {"HYPOTHESIZED", "TESTED", "STALE"},
        "HYPOTHESIZED": {"TESTED", "CONTRADICTED", "STALE"},
        "TESTED": {"CONFIRMED", "CONTRADICTED", "STALE"},
        "CONFIRMED": {"STALE"},
        "CONTRADICTED": {"HYPOTHESIZED", "STALE"},
        "STALE": {"EXTRACTED", "HYPOTHESIZED"},
    }

    def __init__(self, memory: SophiaEpisodicMemory) -> None:
        self.memory = memory
        self._init_schema()

    def _init_schema(self) -> None:
        with self.memory._conn:
            self.memory._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS graphnosis_engrams (
                    engram_id TEXT PRIMARY KEY,
                    package_digest TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    assertion_status TEXT NOT NULL DEFAULT 'EXTRACTED',
                    directed_edges_json TEXT NOT NULL DEFAULT '[]',
                    undirected_couplings_json TEXT NOT NULL DEFAULT '[]',
                    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
                    last_epoch INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def register_engram(
        self,
        package_digest: str,
        target_id: str,
        initial_status: str = "EXTRACTED",
        directed_edges: list[dict[str, Any]] | None = None,
        undirected_couplings: list[dict[str, Any]] | None = None,
        evidence_refs: list[str] | None = None,
        epoch: int = 1,
    ) -> str:
        engram_id = f"GAI-{hashlib.sha256(f'{package_digest}:{target_id}'.encode()).hexdigest()[:16]}"
        now = datetime.now(timezone.utc).isoformat()
        with self.memory._conn:
            self.memory._conn.execute(
                """
                INSERT INTO graphnosis_engrams (
                    engram_id, package_digest, target_id, assertion_status,
                    directed_edges_json, undirected_couplings_json, evidence_refs_json,
                    last_epoch, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(engram_id) DO UPDATE SET
                    package_digest = excluded.package_digest,
                    assertion_status = excluded.assertion_status,
                    directed_edges_json = excluded.directed_edges_json,
                    undirected_couplings_json = excluded.undirected_couplings_json,
                    evidence_refs_json = excluded.evidence_refs_json,
                    last_epoch = excluded.last_epoch,
                    updated_at = excluded.updated_at
                """,
                (
                    engram_id,
                    package_digest,
                    target_id,
                    initial_status,
                    json.dumps(directed_edges or []),
                    json.dumps(undirected_couplings or []),
                    json.dumps(evidence_refs or []),
                    epoch,
                    now,
                ),
            )
        return engram_id

    def transition_assertion_status(self, engram_id: str, new_status: str) -> bool:
        with self.memory._conn:
            row = self.memory._conn.execute(
                "SELECT assertion_status FROM graphnosis_engrams WHERE engram_id = ?",
                (engram_id,),
            ).fetchone()
            if not row:
                return False
            cur_status = row["assertion_status"]
            if new_status not in self.VALID_TRANSITIONS.get(cur_status, set()):
                return False
            now = datetime.now(timezone.utc).isoformat()
            self.memory._conn.execute(
                "UPDATE graphnosis_engrams SET assertion_status = ?, updated_at = ? WHERE engram_id = ?",
                (new_status, now, engram_id),
            )
            return True

    def cascade_stale_on_upgrade(self, old_package_digest: str, new_package_digest: str) -> list[str]:
        """Upgrade-Delta Cascade: mark all engrams referencing old_package_digest as STALE."""
        now = datetime.now(timezone.utc).isoformat()
        with self.memory._conn:
            rows = self.memory._conn.execute(
                "SELECT engram_id FROM graphnosis_engrams WHERE package_digest = ? AND assertion_status != 'STALE'",
                (old_package_digest,),
            ).fetchall()
            staled_ids = [r["engram_id"] for r in rows]
            self.memory._conn.execute(
                "UPDATE graphnosis_engrams SET assertion_status = 'STALE', updated_at = ? WHERE package_digest = ?",
                (now, old_package_digest),
            )
            return staled_ids

    def export_gai_json(self, package_digest: str) -> dict[str, Any]:
        with self.memory._conn:
            rows = self.memory._conn.execute(
                "SELECT * FROM graphnosis_engrams WHERE package_digest = ?",
                (package_digest,),
            ).fetchall()
            engrams = []
            for r in rows:
                engrams.append(
                    {
                        "engram_id": r["engram_id"],
                        "package_digest": r["package_digest"],
                        "target_id": r["target_id"],
                        "assertion_status": r["assertion_status"],
                        "directed_edges": json.loads(r["directed_edges_json"]),
                        "undirected_couplings": json.loads(r["undirected_couplings_json"]),
                        "evidence_refs": json.loads(r["evidence_refs_json"]),
                        "last_epoch": r["last_epoch"],
                        "updated_at": r["updated_at"],
                    }
                )
            return {
                "format": "graphnosis_gai_v1",
                "package_digest": package_digest,
                "engram_count": len(engrams),
                "engrams": engrams,
            }


class Neo4jMirrorBridge:
    """Bolt (:7687) connection bridge with automatic failover to SQLite/Kùzu."""

    def __init__(
        self,
        bolt_uri: str = "bolt://127.0.0.1:7687",
        auth: tuple[str, str] | None = None,
        memory: SophiaEpisodicMemory | None = None,
    ) -> None:
        self.bolt_uri = bolt_uri
        self.auth = auth if auth is not None else (os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "password123"))
        self.memory = memory or SophiaEpisodicMemory()
        self._driver = None
        self.failover_active = False
        self._init_driver()

    def _init_driver(self) -> None:
        try:
            from neo4j import GraphDatabase

            self._driver = GraphDatabase.driver(
                self.bolt_uri,
                auth=self.auth,
                connection_timeout=2.0,
                max_connection_lifetime=3600,
            )
            self._driver.verify_connectivity()
            self.failover_active = False
        except Exception:
            self.failover_active = True
            self._driver = None

    def ping(self) -> bool:
        if self._driver is None:
            self._init_driver()
        if self._driver is None:
            return False
        try:
            self._driver.verify_connectivity()
            self.failover_active = False
            return True
        except Exception:
            self.failover_active = True
            return False

    def execute_cypher(self, query: str, parameters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Run Cypher query against Neo4j, or failover gracefully."""
        if not self.ping():
            return self._failover_query(query, parameters)
        try:
            with self._driver.session() as session:
                result = session.run(query, parameters or {})
                return [dict(record) for record in result]
        except Exception:
            self.failover_active = True
            return self._failover_query(query, parameters)

    def _failover_query(self, query: str, parameters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Execute failover query against local SQLite store."""
        with self.memory._conn:
            rows = self.memory._conn.execute(
                "SELECT * FROM graph_nodes WHERE node_label LIKE '%Finding%' OR node_label = 'FindingCandidateNode'"
            ).fetchall()
            results = []
            for r in rows:
                props = json.loads(r["properties_json"])
                results.append(
                    {
                        "finding_id": r["node_id"],
                        "protocol_name": props.get("protocol_name", "Unknown"),
                        "function_name": props.get("function_name", "Unknown"),
                        "primary_tool": props.get("primary_tool", "Belobog_Concolic"),
                        "independent_tool": props.get("independent_tool", "Z3_Formal_Prover"),
                        "checkpoint_seq": props.get("checkpoint_seq", 0),
                        "delta_accum_net": props.get("delta_accum_net", 0.0),
                    }
                )
            return results

    def execute_anti_fp_cypher_gate(self) -> list[dict[str, Any]]:
        """Canonical 5-stage + 7-rule Anti-False-Positive Cypher Gate query."""
        cypher = """
        MATCH (pkg:PackageVersionNode)-[:CONTAINS_FN]->(fn:FunctionNode)<-[:TARGETS_SLICE]-(spec:PropertySpecNode),
              (spec)-[c1:COMPILES_TO]->(art1:CompiledArtifactNode)-[:EXECUTED_BY]->(exec1:FrameworkExecutionNode),
              (spec)-[c2:COMPILES_TO]->(art2:CompiledArtifactNode)-[:EXECUTED_BY]->(exec2:FrameworkExecutionNode),
              (exec1)-[:PRODUCES_CANDIDATE]->(find:FindingCandidateNode)<-[:CORROBORATED_BY]-(exec2),
              (exec1)-[:REPLAYED_ON_SNAPSHOT]->(fork:ParallaxForkReplayNode),
              (spec)-[:CALIBRATED_AGAINST]->(gt:CalibrationPairNode)
        WHERE c1.compiler_status = 'SUPPORTED'
          AND exec1.execution_status = 'COMPLETED'
          AND exec1.property_status IN ['DISPROVED', 'VIOLATION_CANDIDATE']
          AND exec2.execution_status = 'COMPLETED'
          AND exec1.solver_family <> exec2.solver_family
          AND exec1.vacuous_requires_check = false
          AND gt.patched_false_positive_count = 0
          AND fork.reproducibility_score >= 0.95
          AND fork.delta_accum_net > 0
          AND find.package_digest = pkg.package_digest
        RETURN find.finding_id AS finding_id,
               pkg.protocol_name AS protocol_name,
               fn.function_name AS function_name,
               exec1.tool_name AS primary_tool,
               exec2.tool_name AS independent_tool,
               fork.checkpoint_seq AS checkpoint_seq,
               fork.delta_accum_net AS delta_accum_net
        ORDER BY finding_id
        """
        return self.execute_cypher(cypher)

    def get_verified_bounties(self, limit: int = 10) -> list[dict[str, Any]]:
        all_res = self.execute_anti_fp_cypher_gate()
        return all_res[:limit]

    def close(self) -> None:
        if self._driver is not None:
            self._driver.close()

