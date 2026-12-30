"""PKG-157: real Arrow-IPC -> Ladybug -> Leontief/UCB -> next framework combination loop.

One complete, non-destructive, locally verifiable feedback cycle:

1.  Real inputs (read-only, fail-closed loaders): the versioned Leontief Atlas
    prior export (data/memory/leontief_atlas_priors.json, PKG-148 oracle) and
    the real exported DualGraph relationships
    (data/cloud_results_backup/neo4j/rel_DUAL_GRAPH_EDGE.json).
2.  Real Arrow-IPC: the unmodified rich L2 generator
    (scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py) publishes the
    canonical lbug_l2_w1_w10.arrow / kuzu_l2_w1_w10.arrow stream plus index
    and summary into the IPC directory.
3.  Ladybug (isolated subprocess): LadybugDB refuses to open in a process
    that already loaded the kuzu pybind11 module, so the graph stage runs in
    its own child process (same pattern as the production daemon's reaped
    native writers).  The Arrow stream and index are migrated additively and
    idempotently into LadybugDB (L2WTargetNode, dedup on the canonical
    (w_predicate, target, module) finding key, Writer->Reader->Effect
    migration receipt); the real DualGraph export is materialized as
    DualGraphNode/DualGraphEdge rows and its SecurityProperty records as
    SecurityProperty rows with their real move defect classes; the loop
    decision is recorded as an idempotent ExecutionRunNode plus TESTS_PROPERTY
    links to the protocol's real SecurityProperty rows; a fresh read-only
    connection re-verifies every count and the migration receipt.
4.  Leontief/UCB (parent process): the sparse Primal/Adjoint contagion system
    is solved on the real DualGraph edges (unmodified PKG-148 oracle, Guards
    1..5), the real cascade boosts the Discounted-UCB1 audit queue
    (gamma=0.95, 15% exploration reserve, reward_policy=zero - no fabricated
    rewards) and the provable priority change versus the no-boost baseline is
    measured.
5.  Next framework combination: the rank-1 queue assignment is joined to its
    real prior row and the CAP34 Op1 steering law derives the concrete next
    check combination (adjoint leverage -> Formal-Triple privilege arm;
    primal sink risk -> Oracle-PTB include/PARALLAX arm), cross-checked
    against the real L2 W-predicate evidence read from Ladybug.
6.  Results flow back: the planning observation is projected into the STRICT
    WAL ipc_framework_observations bus + observation Arrow (reward_class
    UNPROVEN, observed_delta 0.0 - honest non-evidence; immutable per
    deterministic run_id, so a re-run re-verifies instead of duplicating),
    and the generation-bound Leontief-UCB1 assignments are published into
    ipc/shadow_ipc_bus.sqlite3 (shared PKG-148 CR3/CR4 contract) and re-read
    through the fail-closed verified reader that the rust_controller
    consumer mirrors.

Evidence discipline: E1 only, e2=0, e3=0, full_loop_accepted=false, zero
mainnet transactions, no production DB/VM access, no DB/graph resets, and no
change to the fail-closed _blend_jetson_priors_arrow contract (this module
never calls or modifies it).  All counts in the report are measured on the
real stores, never invented.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Heavy kuzu-loading modules (research.quality_atlas.release_learning,
# edge_memory.sync_unified_multi_graph) are imported LAZILY inside the
# functions that need them: this module must stay importable in the isolated
# Ladybug child process, which must never load kuzu alongside ladybug.
from edge_memory.ladybug_graph_engine import (  # noqa: E402
    CANONICAL_W1_TO_W10_KEYS,
    L2_TARGET_KEY_FIELDS,
    LadybugGraphEngine,
)
from scripts.ops.generate_rich_kuzu_l2_arrow_and_index import (  # noqa: E402
    atomic_write_json,
    build_rich_l2_dataset,
    write_arrow_ipc_stream,
)

TASK_ID = "PKG157-GRAPH-FEEDBACK"
BUS_FILENAME = "shadow_ipc_bus.sqlite3"
REPORT_FILENAME = "shadow_graph_feedback_status.json"
L2_MIGRATION_RECEIPT_FILENAME = "lbug_l2_migration_receipt.json"
LADYBUG_STAGE_REQUEST = "ladybug_stage_request.json"
LADYBUG_STAGE_RESULT = "ladybug_stage_result.json"
LADYBUG_STAGE_TIMEOUT_SECONDS = 900

SUPER_ARM_FORMAL_TRIPLE = "Formal-Triple"
SUPER_ARM_ORACLE_PTB = "Oracle-PTB"
STEERING_LAW = (
    "CAP34 Op1: adjoint_y >= stage_effort_x -> upstream leverage root "
    "(movy --privilege-functions + sui-prover --functions, Formal-Triple); "
    "stage_effort_x > adjoint_y -> downstream sink risk "
    "(movy --include-functions + PARALLAX PTB replay, Oracle-PTB)"
)

TRACKED_COUNT_KEYS = (
    "node:L2WTargetNode",
    "node:DualGraphNode",
    "rel:DualGraphEdge",
    "node:SecurityProperty",
    "node:ExecutionRunNode",
    "node:MigrationReceiptNode",
)


def _release_learning():
    """Lazily import the PKG-148 oracle module (loads kuzu; parent process only)."""
    import research.quality_atlas.release_learning as rl

    return rl


def _utc_now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _atomic_write_json(target: Path, payload: Mapping[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.tmp.{os.getpid()}")
    try:
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink()


def _count_totals(summary: Mapping[str, int]) -> Dict[str, int]:
    nodes = sum(value for key, value in summary.items() if key.startswith("node:") and value >= 0)
    rels = sum(value for key, value in summary.items() if key.startswith("rel:") and value >= 0)
    return {"nodes": nodes, "relations": rels}


def _tracked_counts(summary: Mapping[str, int]) -> Dict[str, int]:
    return {key: int(summary.get(key, -1)) for key in TRACKED_COUNT_KEYS}


def _dual_graph_node_payload(props: Mapping[str, Any]) -> Dict[str, str]:
    return {
        "node_id": str(props.get("node_id") or "").strip(),
        "graph_plane": str(props.get("graph_plane") or "").strip(),
        "map_layer": str(props.get("map_layer") or "").strip(),
        "node_label": str(props.get("node_label") or "").strip(),
        "protocol_name": str(props.get("protocol_name") or "").strip(),
        "package_version": str(props.get("package_version") or "").strip(),
        "channel": str(props.get("channel") or "").strip(),
        "title": str(props.get("title") or "").strip(),
        "properties_json": str(props.get("properties_json") or "").strip(),
        "content_sha256": str(props.get("content_sha256") or "").strip(),
    }


def _load_dual_graph_records_from_json(path: Path | str) -> List[Dict[str, Any]]:
    """Child-side read of the real DualGraph relationship export (no kuzu import).

    The parent already validated the exact same file bytes through the
    fail-closed PKG-148 loader; the isolated Ladybug child only needs the
    raw records and must not load kuzu alongside ladybug.
    """
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise RuntimeError(f"DualGraph relationship export is empty or malformed: {path}")
    return raw


def _ingest_dual_graph_into_ladybug(
    engine: LadybugGraphEngine,
    edge_records: Sequence[Mapping[str, Any]],
    *,
    imported_at: str,
) -> Dict[str, Any]:
    """Materialize the real DualGraph export as DualGraphNode/DualGraphEdge rows.

    Nodes are merged idempotently on node_id (fill-empty on match, never
    overwriting non-empty values); edges are merged on a deterministic
    edge_id derived from the real endpoints; SecurityProperty records keep
    their real move defect class and are joined to their real Function
    target via the public upsert_security_property API.  Endpoints missing a
    node_id are counted, never invented.
    """
    nodes: Dict[str, Dict[str, str]] = {}
    edges: List[Dict[str, str]] = []
    security_properties: List[Tuple[Dict[str, str], Dict[str, str]]] = []
    endpoint_refs = 0
    skipped_missing_endpoint = 0
    for record in edge_records:
        src = _dual_graph_node_payload(record.get("source_props") or {})
        dst = _dual_graph_node_payload(record.get("target_props") or {})
        endpoint_refs += 2
        for payload in (src, dst):
            if payload["node_id"]:
                nodes.setdefault(payload["node_id"], payload)
        if not src["node_id"] or not dst["node_id"]:
            skipped_missing_endpoint += 1
            continue
        if str(record.get("rel_type") or "").strip() != "DUAL_GRAPH_EDGE":
            continue
        rel_props = record.get("rel_props")
        if not isinstance(rel_props, dict):
            rel_props = {}
        channel = str(rel_props.get("channel") or src["channel"] or dst["channel"] or "").strip()
        edges.append(
            {
                "edge_id": f"DGE:{src['node_id']}>{dst['node_id']}",
                "edge_type": "DUAL_GRAPH_EDGE",
                "channel": channel,
                "properties_json": json.dumps(rel_props, sort_keys=True, separators=(",", ":"), default=str),
                "src": src["node_id"],
                "dst": dst["node_id"],
            }
        )
        if src["node_label"] == "SecurityProperty" and dst["node_label"] == "Function":
            security_properties.append((src, dst))

    node_rows = list(nodes.values())
    if node_rows:
        fill_fields = (
            "graph_plane",
            "map_layer",
            "node_label",
            "protocol_name",
            "package_version",
            "channel",
            "title",
            "properties_json",
            "content_sha256",
        )
        on_create = ", ".join(f"d.{field} = row.{field}" for field in fill_fields)
        on_match = ", ".join(
            f"d.{field} = CASE WHEN d.{field} IS NULL OR d.{field} = '' THEN row.{field} ELSE d.{field} END"
            for field in fill_fields
        )
        engine._exec(
            "UNWIND $rows AS row "
            "MERGE (d:DualGraphNode {node_id: row.node_id}) "
            f"ON CREATE SET {on_create} "
            f"ON MATCH SET {on_match}",
            {"rows": node_rows},
        )
    if edges:
        engine._exec(
            "UNWIND $rows AS row "
            "MATCH (a:DualGraphNode {node_id: row.src}) "
            "MATCH (b:DualGraphNode {node_id: row.dst}) "
            "MERGE (a)-[r:DualGraphEdge {edge_id: row.edge_id}]->(b) "
            "SET r.edge_type = row.edge_type, r.channel = row.channel, "
            "r.properties_json = row.properties_json",
            {"rows": edges},
        )
    # PKG161-CODERABBIT-TRIAGE (identity parity): count how many of the
    # identities THIS run imported are actually present in the store.  The
    # caller verifies these per-run identity counts instead of comparing
    # whole-store totals, which falsely failed on any store that also holds
    # rows from other sources/runs.
    nodes_present = 0
    if node_rows:
        rows = engine._exec(
            "UNWIND $ids AS id MATCH (d:DualGraphNode {node_id: id}) RETURN count(d)",
            {"ids": [str(r["node_id"]) for r in node_rows]},
        ) or [[0]]
        nodes_present = int(rows[0][0])
    edges_present = 0
    if edges:
        rows = engine._exec(
            "UNWIND $ids AS id MATCH ()-[r:DualGraphEdge {edge_id: id}]->() RETURN count(r)",
            {"ids": [str(e["edge_id"]) for e in edges]},
        ) or [[0]]
        edges_present = int(rows[0][0])
    security_written = 0
    for src, dst in security_properties:
        try:
            parsed = json.loads(src["properties_json"]) if src["properties_json"] else {}
        except (ValueError, TypeError):
            parsed = {}
        if not isinstance(parsed, dict):
            parsed = {}
        engine.upsert_security_property(
            {
                "prop_id": src["node_id"],
                "class_id": str(parsed.get("move_defect_class") or "").strip(),
                "protocol": src["protocol_name"],
                "content_digest": src["content_sha256"],
                "target_cpg_id": dst["node_id"],
                "imported_at": imported_at,
            }
        )
        security_written += 1
    return {
        "endpoint_references": endpoint_refs,
        "distinct_endpoint_nodes": len(node_rows),
        "dual_nodes_merged": len(node_rows),
        "dual_edges_merged": len(edges),
        "identities_present_nodes": nodes_present,
        "identities_present_edges": edges_present,
        "edges_skipped_missing_endpoint": skipped_missing_endpoint,
        "security_properties_written": security_written,
    }


def _query_l2_w_evidence(
    engine: LadybugGraphEngine,
    *,
    module_fn: str,
    target_key: str,
) -> Dict[str, Any]:
    """Query the real canonical L2 W-predicate evidence rows for one audit target."""
    module_leaf = module_fn.split("::")[0] if "::" in module_fn else module_fn
    rows = engine._exec(
        "MATCH (n:L2WTargetNode) "
        "WHERE (n.target = $module_fn OR n.target = $target_key "
        "OR n.target CONTAINS $module_fn OR n.module = $module_leaf) "
        "AND n.w_predicate IN $canonical_keys "
        "RETURN n.w_predicate AS w_predicate, n.defect_class AS defect_class, "
        "count(n) AS row_count "
        "ORDER BY row_count DESC, w_predicate",
        {
            "module_fn": module_fn,
            "target_key": target_key,
            "module_leaf": module_leaf,
            "canonical_keys": list(CANONICAL_W1_TO_W10_KEYS),
        },
    )
    evidence_rows = [
        {"w_predicate": str(row[0]), "defect_class": str(row[1]), "rows": int(row[2])}
        for row in rows
    ]
    total_rows = sum(item["rows"] for item in evidence_rows)
    w_predicates = sorted({item["w_predicate"] for item in evidence_rows if item["w_predicate"]})
    unknown = [w for w in w_predicates if w and w not in CANONICAL_W1_TO_W10_KEYS]
    return {
        "matched_rows": total_rows,
        "distinct_w_predicates": w_predicates,
        "rows_by_predicate": evidence_rows[:12],
        "unknown_w_predicates": unknown,
    }


def _majority_security_defect_class(
    engine: LadybugGraphEngine, *, protocol: str
) -> Tuple[str, int]:
    rows = engine._exec(
        "MATCH (s:SecurityProperty {protocol: $protocol}) "
        "RETURN s.class_id AS class_id, count(s) AS row_count "
        "ORDER BY row_count DESC, class_id",
        {"protocol": protocol},
    )
    if not rows or not str(rows[0][0] or "").strip():
        return "UNCLASSIFIED", 0
    return str(rows[0][0]).strip(), int(rows[0][1])


def _record_next_combination_in_ladybug(
    engine: LadybugGraphEngine,
    *,
    run_id: str,
    combination: Mapping[str, Any],
    protocol: str,
    executed_at: str,
) -> Dict[str, Any]:
    """Persist the loop decision idempotently (ExecutionRunNode + TESTS_PROPERTY).

    The run is a planning/observation record, honestly labelled: verdict
    UNPROVEN, evidence grade E1 - no execution claim is made.  run_id is
    deterministic from (generation, rank-1 target, super arm), so a re-run of
    the same real inputs merges onto the same node instead of duplicating it.
    """
    target_digest = hashlib.sha256(
        f"{combination.get('target_key')}|{combination.get('generation_sha256')}".encode("utf-8")
    ).hexdigest()
    engine._exec(
        "MERGE (r:ExecutionRunNode {run_id: $run_id}) "
        "ON CREATE SET r.tool_name = $tool_name, r.evidence_grade = $evidence_grade, "
        "r.verdict = $verdict, r.target_digest = $target_digest, r.executed_at = $executed_at "
        "ON MATCH SET r.tool_name = $tool_name, r.evidence_grade = $evidence_grade, "
        "r.verdict = $verdict, r.target_digest = $target_digest, r.executed_at = $executed_at",
        {
            "run_id": run_id,
            "tool_name": str(combination.get("framework_id")),
            "evidence_grade": "E1",
            "verdict": "UNPROVEN",
            "target_digest": target_digest,
            "executed_at": executed_at,
        },
    )
    prop_rows = engine._exec(
        "MATCH (s:SecurityProperty {protocol: $protocol}) RETURN s.prop_id ORDER BY s.prop_id",
        {"protocol": protocol},
    )
    linked = 0
    for row in prop_rows:
        engine._exec(
            "MATCH (r:ExecutionRunNode {run_id: $run_id}), (s:SecurityProperty {prop_id: $prop_id}) "
            "MERGE (r)-[t:TESTS_PROPERTY]->(s) "
            "SET t.outcome = $outcome, t.is_stale = false",
            {"run_id": run_id, "prop_id": str(row[0]), "outcome": "UNPROVEN"},
        )
        linked += 1
    tests_property_total = int(engine._exec("MATCH ()-[t:TESTS_PROPERTY]->() RETURN count(t)")[0][0])
    execution_runs_total = int(engine._exec("MATCH (r:ExecutionRunNode) RETURN count(r)")[0][0])
    return {
        "run_id": run_id,
        "tool_name": str(combination.get("framework_id")),
        "verdict": "UNPROVEN",
        "evidence_grade": "E1",
        "target_digest": target_digest,
        "tests_property_links": linked,
        "tests_property_total": tests_property_total,
        "execution_run_nodes_total": execution_runs_total,
    }


def _run_ladybug_stage(stage_args: Mapping[str, Any]) -> Dict[str, Any]:
    """Isolated Ladybug child stage (never imports kuzu; parent process only passes paths)."""
    db_path = Path(stage_args["db_path"])
    l2_arrow = Path(stage_args["l2_arrow_path"])
    l2_index = Path(stage_args["l2_index_path"])
    edges_path = Path(stage_args["dual_graph_edges_path"])
    receipt_path = Path(stage_args["receipt_path"])
    buffer_pool_mb = int(stage_args.get("buffer_pool_mb") or 128)
    imported_at = str(stage_args["imported_at"])
    module_fn = str(stage_args["module_fn"])
    target_key = str(stage_args["target_key"])
    protocol = str(stage_args["protocol"])
    run_id = str(stage_args["run_id"])
    framework_id = str(stage_args["framework_id"])
    generation_sha256 = str(stage_args["generation_sha256"])
    source_revision = str(stage_args.get("source_revision") or "pkg157-graph-feedback-loop")

    edge_records = _load_dual_graph_records_from_json(edges_path)
    engine = LadybugGraphEngine(db_path, buffer_pool_mb=buffer_pool_mb, ensure_schema=True)
    try:
        before_summary = engine.count_summary()
        migration_receipt = engine.migrate_kuzu_l2_w1_w10_snapshot(
            l2_arrow_path=l2_arrow,
            index_json_path=l2_index,
            source_revision=source_revision,
            receipt_path=receipt_path,
        )
        dual_stats = _ingest_dual_graph_into_ladybug(engine, edge_records, imported_at=imported_at)
        w_evidence = _query_l2_w_evidence(engine, module_fn=module_fn, target_key=target_key)
        defect_class, defect_class_rows = _majority_security_defect_class(
            engine, protocol=protocol
        )
        writeback = _record_next_combination_in_ladybug(
            engine,
            run_id=run_id,
            combination={
                "framework_id": framework_id,
                "target_key": target_key,
                "generation_sha256": generation_sha256,
            },
            protocol=protocol,
            executed_at=imported_at,
        )
        # Finalize the receipt only after DualGraph and execution writes;
        # the initial L2 migration receipt must not describe a partial store.
        migration_receipt = engine.migrate_kuzu_l2_w1_w10_snapshot(
            l2_arrow_path=l2_arrow,
            index_json_path=l2_index,
            source_revision=source_revision,
            receipt_path=receipt_path,
        )
        after_summary = engine.count_summary()
    finally:
        engine.close()

    ro_engine = LadybugGraphEngine(db_path, read_only=True, ensure_schema=False, buffer_pool_mb=64)
    try:
        ro_after = ro_engine.count_summary()
        if dict(ro_after) != dict(after_summary):
            mismatching = {
                key: (after_summary.get(key), ro_after.get(key))
                for key in set(after_summary) | set(ro_after)
                if after_summary.get(key) != ro_after.get(key)
            }
            raise RuntimeError(f"read-only count parity failed: {mismatching}")
        ro_receipt = ro_engine.read_migration_receipt()
        ro_w_evidence = _query_l2_w_evidence(
            ro_engine, module_fn=module_fn, target_key=target_key
        )
        if ro_w_evidence["matched_rows"] != w_evidence["matched_rows"]:
            raise RuntimeError("read-only L2 W-evidence parity failed")
    finally:
        ro_engine.close()

    # PKG161-CODERABBIT-TRIAGE (identity parity): the DualGraph
    # Writer->Reader check verifies the identities imported by THIS cycle
    # (per-run presence counts), not whole-store totals -- a store that also
    # holds rows from other runs or writers no longer fails the parity gate.
    edges_present = int(dual_stats.get("identities_present_edges", -1))
    nodes_present = int(dual_stats.get("identities_present_nodes", -1))
    if edges_present != dual_stats["dual_edges_merged"] or nodes_present != dual_stats["distinct_endpoint_nodes"]:
        raise RuntimeError(
            "DualGraph Writer->Reader parity failed (imported identities): "
            f"edges {edges_present} != {dual_stats['dual_edges_merged']}, "
            f"nodes {nodes_present} != {dual_stats['distinct_endpoint_nodes']}"
        )
    return {
        "before_summary": dict(before_summary),
        "after_summary": dict(after_summary),
        "migration_receipt": migration_receipt,
        "dual_graph_ingest": dual_stats,
        "w_evidence": w_evidence,
        "defect_class": defect_class,
        "defect_class_rows": defect_class_rows,
        "execution_run": writeback,
        "read_only_verification": {
            "count_parity": True,
            "migration_receipt_status": "OK" if ro_receipt.get("verified") else ro_receipt.get("mode"),
            "migration_receipt_seq": ro_receipt.get("receipt_seq"),
            "l2_w_evidence_rows_readonly": ro_w_evidence["matched_rows"],
        },
    }


def _spawn_ladybug_stage(stage_args: Mapping[str, Any]) -> Dict[str, Any]:
    """Run the Ladybug stage in an isolated child process (kuzu-free process image)."""
    ipc = Path(stage_args["ipc_dir"])
    # PKG161-CODERABBIT-TRIAGE (per-cycle stage files): the request/result
    # handshake uses UNIQUE per-cycle filenames instead of the fixed shared
    # names, so two concurrent cycles (or the observation trigger) in the
    # same IPC dir can never read or clobber each other's stage files.
    # Both files are removed after the result is read.
    stage_token = f"{os.getpid():d}-{uuid.uuid4().hex[:12]}"
    in_path = ipc / f"ladybug_stage_request_{stage_token}.json"
    out_path = ipc / f"ladybug_stage_result_{stage_token}.json"
    _atomic_write_json(in_path, stage_args)
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.ops.shadow_graph_feedback_loop",
                "--ladybug-stage",
                str(in_path),
                str(out_path),
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=LADYBUG_STAGE_TIMEOUT_SECONDS,
        )
        if proc.returncode != 0 or not out_path.is_file():
            tail = ((proc.stderr or "") + (proc.stdout or ""))[-2000:]
            raise RuntimeError(
                f"isolated Ladybug stage failed (rc={proc.returncode}): {tail}"
            )
        return json.loads(out_path.read_text(encoding="utf-8"))
    finally:
        for path in (in_path, out_path):
            try:
                path.unlink()
            except OSError:
                pass


def _project_observation_idempotent(
    ipc: Path,
    observation: Mapping[str, Any],
    *,
    source_path: Path,
) -> Dict[str, Any]:
    """Project the planning observation once per deterministic run_id.

    The ipc_framework_observations bus is immutable per run_id (PKG-99
    contract).  A re-run of the same real decision therefore re-verifies the
    persisted identity instead of re-inserting: identical immutable content
    is reported as ALREADY_PROJECTED_IDENTICAL (with a fresh read-only
    readback), any real conflict fails closed.
    """
    bus = Path(ipc) / BUS_FILENAME
    identity_fields = (
        "framework_id",
        "target_slug",
        "module_fn",
        "defect_class",
        "reward_class",
        "observed_delta",
        "source_sha256",
    )
    if bus.is_file():
        con = sqlite3.connect(f"file:{bus.as_posix()}?mode=ro", uri=True)
        try:
            con.execute("PRAGMA query_only=ON")
            try:
                row = con.execute(
                    "SELECT framework_id, target_slug, module_fn, defect_class, "
                    "reward_class, observed_delta, source_sha256 "
                    "FROM ipc_framework_observations WHERE run_id = ?",
                    (str(observation["run_id"]),),
                ).fetchone()
                total = con.execute(
                    "SELECT COUNT(*) FROM ipc_framework_observations"
                ).fetchone()[0]
            except sqlite3.OperationalError:
                row = None
                total = 0
        finally:
            con.close()
        if row is not None:
            expected = tuple(observation.get(field) for field in identity_fields)
            if tuple(row) != expected:
                raise ValueError(
                    "Conflicting immutable framework observation identity for "
                    f"run_id {observation['run_id']}: persisted {tuple(row)} != {expected}"
                )
            # PKG161-CODERABBIT-TRIAGE (resume arrow verification): the
            # resume path must VERIFY the Arrow projection instead of
            # reporting the SQLite row count as arrow_rows.  A missing or
            # truncated projection (crash between bus insert and Arrow
            # rewrite) fails closed here instead of being claimed as present.
            arrow_path = Path(ipc) / "framework_observations_pkg99.arrow"
            arrow_rows_total = 0
            arrow_rows_this_run = 0
            if arrow_path.is_file():
                import pyarrow.ipc as pa_ipc

                # The observation projection is written as an Arrow IPC FILE
                # (ARROW1 magic), not a stream -- open it accordingly.
                with pa_ipc.open_file(arrow_path) as arrow_reader:
                    arrow_table = arrow_reader.read_all()
                arrow_rows_total = int(arrow_table.num_rows)
                if "run_id" in arrow_table.schema.names:
                    arrow_rows_this_run = int(
                        sum(1 for v in arrow_table["run_id"].to_pylist() if v == str(observation["run_id"]))
                    )
            if arrow_rows_this_run < 1:
                raise RuntimeError(
                    "Arrow projection missing for immutable framework observation "
                    f"run_id {observation['run_id']}: {arrow_path} holds "
                    f"{arrow_rows_this_run} matching rows of {arrow_rows_total}; "
                    "fail closed instead of claiming ALREADY_PROJECTED_IDENTICAL"
                )
            return {
                "status": "ALREADY_PROJECTED_IDENTICAL",
                "run_id": str(observation["run_id"]),
                "sqlite_rows": int(total),
                "arrow_rows": arrow_rows_total,
                "arrow_rows_this_run": arrow_rows_this_run,
                "readback": dict(zip(identity_fields, row)),
                "bus_path": str(bus),
                "arrow_path": str(arrow_path),
                "evidence_tier": "E1_OBSERVATION_ONLY",
            }
    from edge_memory.sync_unified_multi_graph import (  # lazy: loads kuzu (parent only)
        project_framework_observation_arrow_wal,
    )

    return project_framework_observation_arrow_wal(
        Path(ipc), dict(observation), source_path=source_path
    )


def _steering_profile(prior_row: Mapping[str, Any]) -> Dict[str, Any]:
    """CAP34 Op1 steering profile from the target's own real prior numbers."""
    adjoint_y = float(prior_row.get("adjoint_y"))
    stage_effort_x = float(prior_row.get("stage_effort_x"))
    if not math.isfinite(adjoint_y) or not math.isfinite(stage_effort_x):
        raise ValueError(f"non-finite Leontief profile for {prior_row.get('target_key')!r}")
    if adjoint_y >= stage_effort_x:
        return {
            "steering": "adjoint_upstream_leverage",
            "super_arm": SUPER_ARM_FORMAL_TRIPLE,
            "frameworks": ["Movy v0.0.4", "sui-prover", "cvc5", "Z3", "Bitwuzla", "QF_BV 256"],
            "movy_flags": ["--privilege-functions"],
            "action": "movy --privilege-functions + sui-prover --functions (upstream leverage root y_j)",
            "adjoint_y": adjoint_y,
            "stage_effort_x": stage_effort_x,
        }
    return {
        "steering": "primal_downstream_sink",
        "super_arm": SUPER_ARM_ORACLE_PTB,
        "frameworks": ["Movy v0.0.4", "PARALLAX PTB-Synthesizer", "Patched-Control :9002/:9006"],
        "movy_flags": ["--include-functions"],
        "action": "movy --include-functions + PARALLAX PTB replay (downstream sink risk x_i)",
        "adjoint_y": adjoint_y,
        "stage_effort_x": stage_effort_x,
    }


def derive_next_framework_combination(
    prior_row: Mapping[str, Any],
    *,
    steering_profile: Mapping[str, Any],
    w_evidence: Mapping[str, Any],
    leontief_cascade_boost: float,
    defect_class: str,
    defect_class_rows: int,
) -> Dict[str, Any]:
    """Assemble the concrete next check combination from real numbers only."""
    rl = _release_learning()
    module_fn = str(prior_row.get("module_fn") or "").strip()
    protocol = str(prior_row.get("doc_package_key") or "").strip()
    # PKG161-CODERABBIT-TRIAGE (execution key identity): the combination
    # carries the SAME complete execution target key
    # (protocol::module::function) that the UCB queue selected and the
    # steering bus publishes; the prior row's own target_key field is only a
    # fallback when the execution identity cannot be composed.
    target_key = (
        rl.leontief_execution_target_key(protocol, module_fn)
        if protocol or module_fn
        else ""
    ) or str(prior_row.get("target_key") or "").strip()
    super_arm = str(steering_profile["super_arm"])
    framework_id = f"shadow_graph_feedback_loop:{super_arm}:{'+'.join(steering_profile['movy_flags'])}"
    return {
        "super_arm": super_arm,
        "framework_id": framework_id,
        "steering": str(steering_profile["steering"]),
        "steering_rule": STEERING_LAW,
        "frameworks": list(steering_profile["frameworks"]),
        "movy_flags": list(steering_profile["movy_flags"]),
        "action": str(steering_profile["action"]),
        "target_key": target_key,
        "protocol": protocol,
        "module_fn": module_fn,
        "adjoint_y": float(steering_profile["adjoint_y"]),
        "stage_effort_x": float(steering_profile["stage_effort_x"]),
        "bounded_e1_prior": float(prior_row.get("bounded_e1_prior")),
        "leontief_cascade_boost": float(leontief_cascade_boost),
        "l2_w_evidence_rows": int(w_evidence.get("matched_rows") or 0),
        "l2_w_predicates": list(w_evidence.get("distinct_w_predicates") or []),
        "defect_class": str(defect_class),
        "defect_class_evidence_rows": int(defect_class_rows),
        "planning_observation_only": True,
    }


def _run_leontief_ucb_queue(
    prior_rows: Sequence[Mapping[str, Any]],
    edge_records: Sequence[Mapping[str, Any]],
    *,
    generation: Mapping[str, Any],
    steps: Optional[int],
    alpha: float,
    top_k: int,
) -> Dict[str, Any]:
    """Solve the real contagion system and run the boosted + baseline UCB queues."""
    rl = _release_learning()
    contagion = rl.solve_real_edge_leontief_contagion(edge_records, alpha=alpha, top_k=top_k)
    boost_info = rl.build_cascade_protocol_boosts(contagion, prior_rows, top_k=top_k)
    queue = rl.DiscountedUcb1AuditQueue(
        prior_rows, generation=generation, cascade_boosts=boost_info["boosts"]
    )
    baseline = rl.DiscountedUcb1AuditQueue(prior_rows, generation=generation)
    if not queue.entries:
        raise RuntimeError("queue_empty_after_quarantine: no auditable targets remain")
    if steps is None:
        steps = 2 * len(queue.entries) + 40
    if steps <= 0:
        raise ValueError(f"steps must be positive, got {steps}")

    assignments: List[Dict[str, Any]] = []
    receipts: List[Dict[str, Any]] = []
    receipt_start = 0
    half = steps // 2
    for _ in range(steps):
        target_key, is_exploration = queue.select_next_with_reason()
        assignments.append(
            {"step": queue.total_steps, "target_key": target_key, "is_exploration": is_exploration}
        )
        if queue.total_steps == half or queue.total_steps == steps:
            receipt_end = queue.total_steps
            receipts.append(
                queue.issue_reader_receipt(
                    f"pkg157-graph-feedback-{'a' if not receipts else 'b'}",
                    queue.consumed_order[receipt_start:receipt_end],
                    sum(queue.exploration_history[receipt_start:receipt_end]),
                    consumed_end_step=receipt_end,
                )
            )
            receipt_start = receipt_end
    baseline_keys = [baseline.select_next_with_reason()[0] for _ in range(steps)]

    with_keys = [item["target_key"] for item in assignments]
    exploitation = [item for item in assignments if not item["is_exploration"]]
    sequences_differ = with_keys != baseline_keys

    def first_occurrence_ranks(sequence: Sequence[str]) -> Dict[str, int]:
        ranks: Dict[str, int] = {}
        for index, key in enumerate(sequence):
            ranks.setdefault(key, index)
        return ranks

    rank_with = first_occurrence_ranks(with_keys)
    rank_without = first_occurrence_ranks(baseline_keys)
    boosted_keys = [
        str(entry["target_key"])
        for entry in queue.entries
        if float(entry.get("leontief_cascade_boost") or 0.0) > 0.0
    ]
    rank_deltas = {
        key: rank_without.get(key, len(baseline_keys)) - rank_with.get(key, len(with_keys))
        for key in boosted_keys
    }
    improved_boosted = sum(1 for delta in rank_deltas.values() if delta > 0)
    mean_rank_delta = sum(rank_deltas.values()) / len(rank_deltas) if rank_deltas else 0.0
    distinct_exploitation = len({item["target_key"] for item in exploitation})
    exploitation_counts: Dict[str, int] = {}
    for item in exploitation:
        exploitation_counts[item["target_key"]] = exploitation_counts.get(item["target_key"], 0) + 1

    # Fail-closed receipt verification BEFORE any bus publication.
    queue.verify_reader_receipts(receipts)

    sum_raw = sum(entry["raw_pulls"] for entry in queue.entries)
    sum_discounted = math.fsum(entry["discounted_pulls"] for entry in queue.entries)
    bus_rows = rl._pkg148_bus_assignment_rows(assignments, exploitation)
    # PKG161-CODERABBIT-TRIAGE (execution keys): the published bus rows keep
    # the FULL execution target keys (protocol::module::function).  The
    # previous rewrite to the bare doc_package_key collapsed every function
    # of a package onto one key and broke the Rust live-steering contract,
    # which full-string matches the complete protocol::module::function
    # identity (mission_filter::LeontiefUcb1LiveRankedCandidate) -- package
    # level keys selected the wrong function or never matched at all.
    if not bus_rows:
        raise RuntimeError("bounded consumer window is empty - no next check combination")

    return {
        "contagion": contagion,
        "boost_info": boost_info,
        "queue": queue,
        "assignments": assignments,
        "receipts": receipts,
        "bus_rows": bus_rows,
        "effect": {
            "sequences_differ": sequences_differ,
            "boosted_target_count": len(boosted_keys),
            "improved_boosted_targets": improved_boosted,
            "mean_boosted_rank_delta": mean_rank_delta,
            "exploitation_selections": len(exploitation),
            "distinct_exploitation_targets": distinct_exploitation,
            "exploitation_modal_target": (
                max(exploitation_counts.items(), key=lambda kv: (kv[1], kv[0]))[0]
                if exploitation_counts
                else ""
            ),
            "baseline_rank1": baseline_keys[0] if baseline_keys else "",
            "boosted_rank1": with_keys[0] if with_keys else "",
        },
        "queue_summary": {
            "gamma": float(queue.gamma),
            "exploration_reserve_ratio": float(queue.exploration_reserve_ratio),
            "entry_count": len(queue.entries),
            "quarantined_count": len(queue.quarantined),
            "total_steps": int(queue.total_steps),
            "reserve_pulls": int(queue.reserve_pulls),
            "exploration_ratio": float(queue.exploration_ratio()),
            "gamma_decay_active": sum_discounted < sum_raw,
            "distinct_consumed_targets": len(set(queue.consumed_order)),
        },
    }


def run_graph_feedback_cycle(
    repo_root: Path | str | None = None,
    *,
    ipc_dir: Path | str,
    ladybug_db_path: Path | str | None = None,
    priors_path: Path | str | None = None,
    steps: int | None = None,
    alpha: float = 0.85,
    top_k: int = 8,
    buffer_pool_mb: int = 128,
    source_revision: str = "pkg157-graph-feedback-loop",
) -> Dict[str, Any]:
    """Execute one full real Arrow-IPC -> Ladybug -> Leontief/UCB -> combination cycle."""
    t0 = time.perf_counter()
    rl = _release_learning()
    # PKG161-CODERABBIT-TRIAGE (absolute paths): resolve every caller path
    # BEFORE the process switch.  The Ladybug child runs with cwd=REPO_ROOT;
    # a relative ipc_dir/db_path passed by the parent would silently point
    # to a different location in the child than in this process.
    root = (Path(repo_root) if repo_root is not None else REPO_ROOT).resolve()
    ipc = Path(ipc_dir).resolve()
    ipc.mkdir(parents=True, exist_ok=True)
    db_path = (
        Path(ladybug_db_path).resolve()
        if ladybug_db_path is not None
        else ipc / "ladybug_graph_feedback.lbug"
    )
    bus_path = ipc / BUS_FILENAME

    # ---- Stage 1: real inputs (read-only, fail-closed loaders) ----
    envelope = rl.load_real_leontief_atlas_priors(root, priors_path=priors_path)
    prior_rows = envelope["priors"]
    generation = {
        "snapshot_sha256": envelope["snapshot_sha256"],
        "checkpoint_seq": envelope["checkpoint_seq"],
    }
    source_priors_sha256 = str(envelope["source_priors_sha256"])
    priors_file = Path(priors_path) if priors_path is not None else root / rl.REAL_LEONTIEF_PRIORS_REL_PATH
    edge_records, source_edges_sha256 = rl.load_real_dual_graph_edges_with_provenance(root)
    dual_edges = [r for r in edge_records if r["rel_type"] == "DUAL_GRAPH_EDGE"]
    if not dual_edges:
        raise RuntimeError("real DualGraph export contains no DUAL_GRAPH_EDGE relationships")
    imported_at = _utc_now_iso()

    # ---- Stage 2: real Arrow-IPC L2 publication (unmodified generator) ----
    arrow_rows, index_payload, summary_payload = build_rich_l2_dataset(None)
    if summary_payload.get("graph_read_fallback") == "failed_closed_concurrent_writer":
        raise RuntimeError(
            "L2 publication blocked: concurrent Ladybug writer (generator fail-closed)"
        )
    l2_arrow = ipc / "lbug_l2_w1_w10.arrow"
    l2_arrow_alias = ipc / "kuzu_l2_w1_w10.arrow"
    l2_index = ipc / "kuzu_l2_w1_w10_index.json"
    l2_summary = ipc / "kuzu_l2_summary.json"
    arrow_bytes = write_arrow_ipc_stream(arrow_rows, l2_arrow)
    write_arrow_ipc_stream(arrow_rows, l2_arrow_alias)
    atomic_write_json(index_payload, l2_index)
    atomic_write_json(summary_payload, l2_summary)

    # ---- Stage 3: Leontief/UCB on the real exports ----
    leontief = _run_leontief_ucb_queue(
        prior_rows,
        edge_records,
        generation=generation,
        steps=steps,
        alpha=alpha,
        top_k=top_k,
    )
    rank1 = leontief["bus_rows"][0]
    rank1_key = str(rank1["target_key"])

    prior_by_key: Dict[str, Mapping[str, Any]] = {}
    for row in prior_rows:
        key = str(row.get("target_key") or "").strip()
        if key:
            prior_by_key.setdefault(key, row)
    rank1_prior = prior_by_key.get(rank1_key)
    if rank1_prior is None:
        for row in prior_rows:
            if rl.leontief_execution_target_key(row.get("doc_package_key"), row.get("module_fn")) == rank1_key:
                rank1_prior = row
                break
    if rank1_prior is None:
        raise RuntimeError(f"rank-1 assignment {rank1_key} has no real prior row")

    entry_by_key = {str(entry["target_key"]): entry for entry in leontief["queue"].entries}
    rank1_execution_key = rl.leontief_execution_target_key(
        rank1_prior.get("doc_package_key"), rank1_prior.get("module_fn")
    )
    rank1_boost = float(entry_by_key.get(rank1_execution_key, {}).get("leontief_cascade_boost") or 0.0)
    steering_profile = _steering_profile(rank1_prior)
    deterministic_run_id = "pkg157-gfb-" + hashlib.sha256(
        f"{generation['snapshot_sha256']}|{generation['checkpoint_seq']}|{rank1_key}|{steering_profile['super_arm']}".encode("utf-8")
    ).hexdigest()[:16]
    framework_id = (
        f"shadow_graph_feedback_loop:{steering_profile['super_arm']}:"
        f"{'+'.join(steering_profile['movy_flags'])}"
    )

    # ---- Stage 4: Ladybug ingest + decision write-back (isolated subprocess) ----
    stage_args = {
        "ipc_dir": str(ipc),
        "db_path": str(db_path),
        "l2_arrow_path": str(l2_arrow),
        "l2_index_path": str(l2_index),
        "dual_graph_edges_path": str(root / rl.REAL_DUAL_GRAPH_RELS_REL_PATH),
        "receipt_path": str(ipc / L2_MIGRATION_RECEIPT_FILENAME),
        "buffer_pool_mb": int(buffer_pool_mb),
        "imported_at": imported_at,
        "module_fn": str(rank1_prior.get("module_fn")),
        "target_key": rank1_key,
        "protocol": str(rank1_prior.get("doc_package_key")),
        "run_id": deterministic_run_id,
        "framework_id": framework_id,
        "generation_sha256": generation["snapshot_sha256"],
        "source_revision": source_revision,
    }
    ladybug_stage = _spawn_ladybug_stage(stage_args)

    combination = derive_next_framework_combination(
        rank1_prior,
        steering_profile=steering_profile,
        w_evidence=ladybug_stage["w_evidence"],
        leontief_cascade_boost=rank1_boost,
        defect_class=str(ladybug_stage["defect_class"]),
        defect_class_rows=int(ladybug_stage["defect_class_rows"]),
    )
    combination["generation_sha256"] = generation["snapshot_sha256"]
    combination["checkpoint_seq"] = generation["checkpoint_seq"]

    # ---- Stage 5: results flow back into the observation bus + Arrow ----
    observation = {
        "run_id": deterministic_run_id,
        "framework_id": framework_id,
        "target_slug": combination["protocol"],
        "module_fn": combination["module_fn"],
        "defect_class": combination["defect_class"],
        "reward_class": "UNPROVEN",
        "observed_delta": 0.0,
        "source_sha256": source_priors_sha256,
        "observed_at_ms": int(time.time() * 1000),
    }
    observation_result = _project_observation_idempotent(
        ipc, observation, source_path=priors_file
    )

    # ---- Stage 6: publish + verify the UCB1 steering bus generation ----
    effect = leontief["effect"]
    contagion = leontief["contagion"]
    receipt_rows = [
        {
            "reader_id": str(receipt["reader_id"]),
            "total_steps": int(receipt["total_steps"]),
            "exploration_pulls": int(receipt["exploration_pulls"]),
            "verified": 1,
        }
        for receipt in leontief["receipts"]
    ]
    bus_write = rl.write_leontief_ucb1_generation_bus(
        bus_path,
        status="SUCCESS",
        reward_policy="zero",
        gamma=float(leontief["queue"].gamma),
        exploration_reserve_ratio=float(leontief["queue"].exploration_reserve_ratio),
        checkpoint_seq=int(generation["checkpoint_seq"]),
        primal_rel_l1=float(contagion["primal_rel_l1"]),
        primal_rel_linf=float(contagion["primal_rel_linf"]),
        adjoint_rel_l1=float(contagion["adjoint_rel_l1"]),
        adjoint_rel_linf=float(contagion["adjoint_rel_linf"]),
        receipts_verified=1,
        effect_sequences_differ=1 if effect["sequences_differ"] else 0,
        effect_improved_boosted_targets=int(effect["improved_boosted_targets"]),
        effect_boosted_target_count=int(effect["boosted_target_count"]),
        effect_mean_boosted_rank_delta=float(effect["mean_boosted_rank_delta"]),
        effect_exploitation_selections=int(effect["exploitation_selections"]),
        effect_distinct_exploitation_targets=int(effect["distinct_exploitation_targets"]),
        source_priors_sha256=source_priors_sha256,
        source_edges_sha256=source_edges_sha256,
        assignments=leontief["bus_rows"],
        receipts=receipt_rows,
        generation_id=generation["snapshot_sha256"],
    )
    readback = rl.load_verified_leontief_ucb1_next_assignments_from_bus(
        bus_path, expected_generation=generation
    )
    if readback is None:
        raise RuntimeError(
            "fail-closed: published UCB1 generation is not consumable by the verified reader"
        )
    readback_assignments = list(readback.get("assignments") or [])
    if not readback_assignments or str(readback_assignments[0].get("target_key")) != rank1_key:
        raise RuntimeError("verified reader rank-1 does not steer the planned next combination")

    # ---- Stage 7: measured evidence report ----
    before_summary = ladybug_stage["before_summary"]
    after_summary = ladybug_stage["after_summary"]
    before_tracked = _tracked_counts(before_summary)
    after_tracked = _tracked_counts(after_summary)
    report: Dict[str, Any] = {
        "task_id": TASK_ID,
        "status": "OK",
        "ts_utc": imported_at,
        "run_id": deterministic_run_id,
        "elapsed_secs": round(time.perf_counter() - t0, 3),
        "evidence_grade": "E1",
        "e2": 0,
        "e3": 0,
        "full_loop_accepted": False,
        "mainnet_transaction_count": 0,
        "inputs": {
            "input_mode": "static_real_exports",
            "priors_path": str(priors_file),
            "priors_count": len(prior_rows),
            "source_priors_sha256": source_priors_sha256,
            "dual_graph_edges_path": str(root / rl.REAL_DUAL_GRAPH_RELS_REL_PATH),
            "dual_graph_edge_records": len(edge_records),
            "dual_graph_edges": len(dual_edges),
            "source_edges_sha256": source_edges_sha256,
            "generation": dict(generation),
        },
        "arrow_ipc": {
            "generator": "scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py (unmodified)",
            "l2_arrow_path": str(l2_arrow),
            "l2_arrow_alias_path": str(l2_arrow_alias),
            "l2_index_path": str(l2_index),
            "l2_summary_path": str(l2_summary),
            "arrow_rows": len(arrow_rows),
            "arrow_bytes": arrow_bytes,
            "index_targets": len(index_payload.get("by_target") or {}),
            "corpus_sha256": index_payload.get("corpus_sha256"),
        },
        "ladybug": {
            "db_path": str(db_path),
            "isolated_subprocess": True,
            "before_totals": _count_totals(before_summary),
            "after_totals": _count_totals(after_summary),
            "before_tracked_counts": before_tracked,
            "after_tracked_counts": after_tracked,
            "tracked_count_delta": {
                key: after_tracked[key] - before_tracked[key] for key in TRACKED_COUNT_KEYS
            },
            "l2_migration_receipt": ladybug_stage["migration_receipt"],
            "dual_graph_ingest": ladybug_stage["dual_graph_ingest"],
            "read_only_verification": ladybug_stage["read_only_verification"],
        },
        "leontief_ucb": {
            "reward_policy": "zero",
            "contagion": {
                "nodes": contagion["nodes"],
                "edges": contagion["edges"],
                "cross_protocol_edges": contagion["cross_protocol_edges"],
                "spectral_radius": contagion["spectral_radius"],
                "condition_bound": contagion["condition_bound"],
                "primal_rel_l1": contagion["primal_rel_l1"],
                "primal_rel_linf": contagion["primal_rel_linf"],
                "adjoint_rel_l1": contagion["adjoint_rel_l1"],
                "adjoint_rel_linf": contagion["adjoint_rel_linf"],
                "positive_cascade_gains": sum(
                    1
                    for gain in contagion.get("cascade_gains", [])
                    if float(gain.get("gain", 0.0)) > 1e-12
                ),
                "top_k_cascade_head": contagion["top_k_cascade"][:3],
                "top_k_adjoint_head": contagion["top_k_adjoint"][:3],
            },
            "queue": leontief["queue_summary"],
            "effect": effect,
            "matched_prior_rows": leontief["boost_info"]["matched_prior_rows"],
        },
        "next_framework_combination": combination,
        "feedback": {
            "ladybug_execution_run": ladybug_stage["execution_run"],
            "observation": observation_result,
            "ucb1_bus_write": bus_write,
            "ucb1_verified_readback": {
                "generation_id": readback.get("generation_id"),
                "write_seq": readback.get("write_seq"),
                "checkpoint_seq": readback.get("checkpoint_seq"),
                "gamma": readback.get("gamma"),
                "exploration_reserve_ratio": readback.get("exploration_reserve_ratio"),
                "assignment_count": len(readback_assignments),
                "rank1_target_key": rank1_key,
                "rank1_is_exploration": bool(rank1.get("is_exploration")),
                "rank1_channel": rank1.get("channel"),
                "target_keys_head": list(readback.get("target_keys") or [])[:8],
                "receipts_verified": sum(
                    1 for item in (readback.get("receipts") or []) if int(item.get("verified") or 0) == 1
                ),
                "effect": readback.get("effect"),
            },
        },
    }
    _atomic_write_json(ipc / REPORT_FILENAME, report)
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "SHADOW PKG-157 real graph feedback loop: Arrow-IPC -> Ladybug -> "
            "Leontief/UCB -> next framework combination (E1 evidence only)"
        )
    )
    parser.add_argument("--ladybug-stage", nargs=2, metavar=("REQUEST_JSON", "RESULT_JSON"), default=None, help=argparse.SUPPRESS)
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    parser.add_argument(
        "--ipc-dir",
        default=os.environ.get("SHADOW_IPC_DIR") or str(Path(REPO_ROOT) / "ipc"),
    )
    parser.add_argument("--ladybug-db", default=None)
    parser.add_argument("--priors-path", default=None, help="optional live prior export (defaults to the real static export)")
    parser.add_argument("--steps", type=int, default=None)
    parser.add_argument("--alpha", type=float, default=0.85)
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--buffer-pool-mb", type=int, default=128)
    parser.add_argument(
        "--observation-drain", type=int, default=0,
        help="PKG-161: explicitly drain up to N pending framework-observation events"
             " (event trigger after the cycle; no timer loop).",
    )
    parser.add_argument("--observation-memory-dir", default=None,
                        help="Memory dir for the PKG-161 observation event stores.")
    args = parser.parse_args(argv)

    if args.ladybug_stage:
        request_path, result_path = args.ladybug_stage
        stage_args = json.loads(Path(request_path).read_text(encoding="utf-8"))
        result = _run_ladybug_stage(stage_args)
        _atomic_write_json(Path(result_path), result)
        return 0

    report = run_graph_feedback_cycle(
        args.repo_root,
        ipc_dir=args.ipc_dir,
        ladybug_db_path=args.ladybug_db,
        priors_path=args.priors_path,
        steps=args.steps,
        alpha=args.alpha,
        top_k=args.top_k,
        buffer_pool_mb=args.buffer_pool_mb,
    )
    if args.observation_drain and args.observation_memory_dir:
        # PKG-161: explicit event trigger after the cycle (never a timer loop).
        from edge_memory.sync_unified_multi_graph import process_pending_framework_observation_events

        drain = process_pending_framework_observation_events(
            Path(args.ipc_dir) / "shadow_ipc_bus.sqlite3",
            Path(args.observation_memory_dir),
            ipc_dir=args.ipc_dir,
            limit=args.observation_drain,
        )
        report["observation_events"] = drain
    elif args.observation_drain:
        report["observation_events"] = {
            "ok": False, "status": "SKIPPED_MISSING_MEMORY_DIR",
            "reason": "--observation-drain requires --observation-memory-dir",
        }
    combination = report["next_framework_combination"]
    print(f"[{TASK_ID}] status={report['status']} elapsed={report['elapsed_secs']}s")
    print(
        "  inputs: priors={priors_count} dual_edges={dual_graph_edges} "
        "arrow_rows={arrow_rows}".format(**report["inputs"], **report["arrow_ipc"])
    )
    lady = report["ladybug"]
    print(
        "  ladybug: nodes {0}->{1} relations {2}->{3} (L2WTarget {4}, DualGraph {5}/{6} edges)".format(
            lady["before_totals"]["nodes"],
            lady["after_totals"]["nodes"],
            lady["before_totals"]["relations"],
            lady["after_totals"]["relations"],
            lady["after_tracked_counts"]["node:L2WTargetNode"],
            lady["after_tracked_counts"]["node:DualGraphNode"],
            lady["after_tracked_counts"]["rel:DualGraphEdge"],
        )
    )
    effect = report["leontief_ucb"]["effect"]
    print(
        "  queue: sequences_differ={0} improved_boosted={1}/{2} mean_rank_delta={3:.3f}".format(
            effect["sequences_differ"],
            effect["improved_boosted_targets"],
            effect["boosted_target_count"],
            effect["mean_boosted_rank_delta"],
        )
    )
    print(
        "  next combination: {0} ({1}) target={2} module_fn={3} flags={4}".format(
            combination["super_arm"],
            combination["steering"],
            combination["target_key"],
            combination["module_fn"],
            "+".join(combination["movy_flags"]),
        )
    )
    print(
        "  steering bus: write_seq={0} verified_assignments={1} rank1={2}".format(
            report["feedback"]["ucb1_verified_readback"]["write_seq"],
            report["feedback"]["ucb1_verified_readback"]["assignment_count"],
            report["feedback"]["ucb1_verified_readback"]["rank1_target_key"],
        )
    )
    print(f"  report: {Path(args.ipc_dir) / REPORT_FILENAME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
