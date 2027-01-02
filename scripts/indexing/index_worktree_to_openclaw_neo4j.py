#!/usr/bin/env python3
"""PKG162-AST-NEO4J-IMPORTER: Import docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json
into the OpenClaw project graph on the LAN-PC (bolt://192.168.178.61:17687).

Contract:
- Additive, idempotent MERGE only. No DELETE / DETACH DELETE / REMOVE / RESET.
- Node/Edge IDs include git_commit + path + symbol + kind.
- Provenance on every node/edge: git_commit, content_sha256, indexed_at.
- Dry-run is the default; writes require --apply.
- --dry-run-read uses execute_read only (no write transaction) and returns
  readiness parity without applying a plan.
- Apply/read-only parity covers counts, complete ID sets, homogeneous
  labels/relations, endpoints and all non-volatile row properties. indexed_at
  remains provenance but is excluded so later dry-run reads are repeatable.
- Fail-closed on stale index (index commit not an ancestor of checkout HEAD)
  and on rollback imports (older commit than last imported ImportRun).
- Fail-closed on unvalidated input paths and git arguments (Sonar
  pythonsecurity:S8705/S8707): --repo must be an existing git worktree,
  --index must resolve inside it (or an explicitly allowed
  SHADOW_INDEX_ALLOWED_ROOTS root), index/DB commit ids must be 40-char hex
  SHAs, and the git argument vector is exact-allowlisted before any subprocess.
- Password only from env OPENCLAW_MEMORY_NEO4J_PASSWORD; never logged.
- Default target is the LAN-PC ff (192.168.178.61): Neo4j bolt://192.168.178.61:17687;
  local Laptop-Docker (127.0.0.1) is decommissioned and NOT a default anymore.
- No Cognee ingestion, no ACL/Gateway changes.

Exit codes (reported to coordinator):
  0 = success (dry-run plan or applied import with parity readback)
  2 = fail-closed validation (stale index, commit mismatch, missing password)
  3 = Neo4j connection error
  4 = readback parity mismatch after apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

DEFAULT_URI = "bolt://192.168.178.61:17687"  # LAN-PC ff; local Docker decommissioned
DEFAULT_USER = "neo4j"
DEFAULT_INDEX = "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json"
DEFAULT_BATCH = 500

EXIT_OK = 0
EXIT_VALIDATION = 2
EXIT_CONNECTION = 3
EXIT_PARITY = 4

# Labels used in this import are plain identifiers; dynamic label syntax
# (SET n:Label) is safe without backtick quoting for these names.
ALLOWED_LABELS = {"Crate", "Module", "Function", "DataflowChannel", "BlastRadius", "File", "ImportRun"}
ALLOWED_RELS = {"DEFINED_IN", "CALLS"}

# --- Input validation (Sonar pythonsecurity:S8705/S8707 remediation) ---------

COMMIT_SHA_RE = re.compile(r"[0-9a-f]{40}")


def _extra_allowed_roots() -> List[Path]:
    """Additional canonical read roots from SHADOW_INDEX_ALLOWED_ROOTS."""
    roots: List[Path] = []
    for item in os.environ.get("SHADOW_INDEX_ALLOWED_ROOTS", "").split(os.pathsep):
        text = item.strip()
        if text:
            roots.append(Path(text).expanduser().resolve())
    return roots


def _contained_in_roots(path: Path, roots: Iterable[Path]) -> bool:
    return any(path == root or path.is_relative_to(root) for root in roots)


def resolve_repo_root(raw: str) -> Path:
    """Canonical allowed --repo root: an existing git worktree/checkout (S8707).

    Symlinks are resolved and option-like/null-byte values are rejected before
    any git subprocess or index read happens.
    """
    text = str(raw or "").strip()
    if not text or "\x00" in text:
        raise ValueError("repo path must be non-empty and free of null bytes")
    if text.startswith("-"):
        raise ValueError("repo path must not look like a CLI option: " + text[:64])
    resolved = Path(text).expanduser().resolve()
    if not resolved.is_dir():
        raise ValueError("repo path is not an existing directory: " + str(resolved))
    if not (resolved / ".git").exists():
        raise ValueError("repo path is not a git worktree/checkout (missing .git): " + str(resolved))
    return resolved


def resolve_index_file(repo: Path, raw: str) -> Path:
    """Resolve --index inside canonical allowed roots (S8707).

    Rejects traversal (".."), absolute escapes and symlink escapes before the
    file is opened; only the resolved repo root (plus explicit
    SHADOW_INDEX_ALLOWED_ROOTS entries) is a canonical allowed root.
    """
    text = str(raw or "").strip()
    if not text or "\x00" in text:
        raise ValueError("index path must be non-empty and free of null bytes")
    if text.startswith("-"):
        raise ValueError("index path must not look like a CLI option: " + text[:64])
    candidate = Path(text)
    resolved = (candidate if candidate.is_absolute() else repo / candidate).expanduser().resolve()
    roots = [repo] + _extra_allowed_roots()
    if not _contained_in_roots(resolved, roots):
        raise ValueError("index path outside allowed roots rejected: " + str(resolved))
    if not resolved.is_file():
        raise ValueError("index not found: " + str(resolved))
    return resolved


def _default_read_roots() -> List[Path]:
    """Fallback roots for direct content_sha256_of callers (cwd/temp + env)."""
    return [Path.cwd().resolve(), Path(tempfile.gettempdir()).resolve()] + _extra_allowed_roots()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def content_sha256_of(path: str, allowed_roots: Optional[Iterable[Path]] = None) -> str:
    """Hash the index artifact with containment enforced before open (S8707)."""
    resolved = Path(str(path)).expanduser().resolve()
    roots = list(allowed_roots) if allowed_roots is not None else _default_read_roots()
    if not _contained_in_roots(resolved, roots):
        raise ValueError("read path outside allowed roots rejected: " + str(resolved))
    h = hashlib.sha256()
    with open(resolved, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def node_id(commit: str, path: str, symbol: str, kind: str) -> str:
    return commit + ":" + path + ":" + symbol + ":" + kind


def symbol_node_id(commit: str, path: str, sym: str, kind: str, line: int) -> str:
    """Line-qualified (revisionsgebundene Quellposition) symbol id: same-name
    methods in one file (e.g. accumulation_engine.rs default/new) stay unique."""
    return node_id(commit, path, sym, kind) + ":" + str(line)


def _is_commit_sha_or_head(value: object) -> bool:
    return isinstance(value, str) and (value == "HEAD" or COMMIT_SHA_RE.fullmatch(value) is not None)


def _validate_git_repo_arg(repo: str) -> str:
    text = str(repo or "")
    if not text or "\x00" in text:
        raise ValueError("git repo argument must be non-empty and free of null bytes")
    if text.startswith("-"):
        raise ValueError("git repo argument must not look like a git option: " + text[:64])
    return text


def _validate_git_args(args: Iterable[str]) -> List[str]:
    """Exact git argument-vector allowlist (Sonar pythonsecurity:S8705).

    Only the two shapes this importer needs are permitted; commit positions
    must be 40-char hex SHAs or the literal HEAD so index/DB-sourced values can
    never flip into git option position. Flat character classes, linear time.
    """
    argv = [str(a) for a in args]
    if any("\x00" in a for a in argv):
        raise ValueError("git arguments must be free of null bytes")
    if argv == ["rev-parse", "HEAD"]:
        return argv
    if (
        len(argv) == 4
        and argv[0] == "merge-base"
        and argv[1] == "--is-ancestor"
        and _is_commit_sha_or_head(argv[2])
        and _is_commit_sha_or_head(argv[3])
    ):
        return argv
    raise ValueError("unsafe git argument vector rejected: " + " ".join(argv)[:120])


def _git(repo: str, *args: str) -> subprocess.CompletedProcess:
    safe_repo = _validate_git_repo_arg(repo)
    safe_argv = _validate_git_args(args)
    return subprocess.run(
        ["git", "-C", safe_repo, *safe_argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def check_index_freshness(repo: str, index: Dict[str, Any]) -> Dict[str, Any]:
    """Fail-closed: index source_revision.commit must be HEAD or an ancestor of HEAD."""
    index_commit = index.get("source_revision", {}).get("commit")
    if not isinstance(index_commit, str) or COMMIT_SHA_RE.fullmatch(index_commit) is None:
        raise ValueError("index has no valid source_revision.commit")
    head = _git(repo, "rev-parse", "HEAD")
    if head.returncode != 0:
        raise ValueError("cannot resolve git HEAD: " + head.stderr.strip())
    head_commit = head.stdout.strip()
    anc = _git(repo, "merge-base", "--is-ancestor", index_commit, "HEAD")
    if anc.returncode != 0:
        raise ValueError(
            "fail-closed: index commit is NOT an ancestor of checkout HEAD "
            "(index=" + index_commit[:10] + ", head=" + head_commit[:10] + "); rebuild the index first"
        )
    return {"index_commit": index_commit, "head_commit": head_commit}


def build_plan(index: Dict[str, Any], commit: str, sha: str, indexed_at: str) -> Dict[str, Any]:
    """Pure transform: index JSON -> batches of node/edge rows. No I/O, no secrets."""
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []

    def prov(extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        d = {"git_commit": commit, "content_sha256": sha, "indexed_at": indexed_at}
        if extra:
            d.update(extra)
        return d

    # Crates
    for table, layer in (
        ("bound_local_crates", "local"),
        ("movy_crates", "movy"),
        ("sui_prover_crates", "sui_prover"),
    ):
        for entry in index.get(table, []):
            nodes.append({
                "id": node_id(commit, entry["manifest"], entry["crate_name"], "crate"),
                "label": "Crate",
                "props": prov({
                    "name": entry["crate_name"], "layer": layer,
                    "manifest": entry["manifest"], "entry_lines": entry.get("entry_lines", 0),
                    "pub_fn_count": entry.get("pub_fn_count", 0),
                    "all_fn_count": entry.get("all_fn_count", 0),
                    "status": entry.get("status", ""),
                }),
            })

    # Modules (rust modules, python modules, active scripts)
    for table, layer in (
        ("rust_controller_modules", "rust_controller"),
        ("python_core_workflow", "python_core_workflow"),
        ("python_edge_memory", "python_edge_memory"),
        ("python_quality_atlas", "python_quality_atlas"),
        ("active_scripts", "active_script"),
    ):
        for entry in index.get(table, []):
            nodes.append({
                "id": node_id(commit, entry["path"], entry["path"], "module"),
                "label": "Module",
                "props": prov({
                    "path": entry["path"], "layer": layer,
                    "lines": entry.get("lines", 0), "status": entry.get("status", ""),
                }),
            })

    # Symbols catalog -> Function nodes + DEFINED_IN edges.
    # IDs are line-qualified so same-name/same-kind symbols cannot collide.
    for entry in index.get("symbols_catalog", []):
        path = entry.get("path", "")
        sym = entry.get("sym", "")
        kind = entry.get("kind", "")
        line = entry.get("line", 0)
        fid = symbol_node_id(commit, path, sym, kind, line)
        nodes.append({
            "id": fid,
            "label": "Function",
            "props": prov({
                "name": sym, "kind": kind, "layer": entry.get("layer", ""),
                "crate_or_pkg": entry.get("crate_or_pkg", ""), "path": path,
                "line": line, "status": entry.get("status", ""),
            }),
        })
        if path:
            edges.append({
                "id": fid + ":defined_in",
                "rel": "DEFINED_IN",
                "src_id": fid,
                "dst_id": node_id(commit, path, path, "module"),
                "src_path": path,
                "dst_path": path,
                "props": prov(),
            })

    # Call edges (module-level wiring)
    for entry in index.get("call_edges", []):
        caller = entry.get("caller", "")
        callee = entry.get("callee", "")
        edge_type = entry.get("edge_type", "")
        edges.append({
            "id": commit + ":" + caller + "->" + callee + ":" + edge_type + ":call",
            "rel": "CALLS",
            "src_id": node_id(commit, caller, caller, "module"),
            "dst_id": node_id(commit, callee, callee, "module"),
            "src_path": caller,
            "dst_path": callee,
            "props": prov({
                "edge_id_src": entry.get("id", ""), "edge_type": edge_type,
                "mechanism": entry.get("mechanism", ""), "notes": entry.get("notes", ""),
                "status": entry.get("status", ""),
            }),
        })

    # Dataflow channels
    for entry in index.get("dataflow_and_schemas", []):
        nodes.append({
            "id": node_id(commit, entry["channel_id"], entry["channel_id"], "dataflow_channel"),
            "label": "DataflowChannel",
            "props": prov({
                "channel_id": entry["channel_id"], "kind": entry.get("kind", ""),
                "path_or_endpoint": entry.get("path_or_endpoint", ""),
                "writer": entry.get("writer", ""), "status": entry.get("status", ""),
            }),
        })

    # Blast radius targets
    for entry in index.get("blast_radius_view", []):
        nodes.append({
            "id": node_id(commit, entry["target"], entry["target"], "blast_radius"),
            "label": "BlastRadius",
            "props": prov({
                "target": entry["target"], "layer": entry.get("layer", ""),
                "status": entry.get("status", ""),
            }),
        })

    # Schemas & configs as File nodes
    for table in ("schemas", "configs"):
        for entry in index.get(table, []):
            nodes.append({
                "id": node_id(commit, entry["path"], entry["name"], "file"),
                "label": "File",
                "props": prov({
                    "name": entry["name"], "path": entry["path"],
                    "bytes": entry.get("bytes", 0),
                }),
            })

    # Ensure every edge endpoint exists as a planned Module node so that
    # plan parity against the readback holds (MATCH endpoints never dangle).
    seen_ids = {n["id"] for n in nodes}
    for e in edges:
        for side, pkey in (("src_id", "src_path"), ("dst_id", "dst_path")):
            if e[side] not in seen_ids:
                seen_ids.add(e[side])
                nodes.append({
                    "id": e[side],
                    "label": "Module",
                    "props": prov({
                        "path": e[pkey], "layer": "wiring_endpoint",
                        "auto_from": e["rel"],
                    }),
                })

    # ImportRun node
    nodes.append({
        "id": commit + ":worktree_ast_index:import_run",
        "label": "ImportRun",
        "props": prov({
            "index_schema_version": index.get("schema_version", ""),
        }),
    })

    # Fail-closed uniqueness: identical node/edge ids are a plan defect.
    node_id_counts: Dict[str, int] = {}
    for n in nodes:
        node_id_counts[n["id"]] = node_id_counts.get(n["id"], 0) + 1
    dup_nodes = [i for i, c in node_id_counts.items() if c > 1]
    if dup_nodes:
        raise ValueError("duplicate planned node ids (first: " + dup_nodes[0] + ")")
    edge_id_counts: Dict[str, int] = {}
    for e in edges:
        edge_id_counts[e["id"]] = edge_id_counts.get(e["id"], 0) + 1
    dup_edges = [i for i, c in edge_id_counts.items() if c > 1]
    if dup_edges:
        raise ValueError("duplicate planned edge ids (first: " + dup_edges[0] + ")")

    # Homogeneous batches: group strictly by label / relation BEFORE batching.
    # Row payloads carry no type information; the type lives only in the group
    # and therefore in the Cypher statement per batch.
    node_groups: Dict[str, List[Dict[str, Any]]] = {}
    for n in nodes:
        node_groups.setdefault(n["label"], []).append(
            {"id": n["id"], "props": n["props"]}
        )
    edge_groups: Dict[str, List[Dict[str, Any]]] = {}
    for e in edges:
        edge_groups.setdefault(e["rel"], []).append(
            {"id": e["id"], "src_id": e["src_id"], "dst_id": e["dst_id"],
             "props": e["props"]}
        )

    def batch_groups(groups: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for key in sorted(groups):
            rows = groups[key]
            for i in range(0, len(rows), DEFAULT_BATCH):
                out.append({"type": key, "rows": rows[i:i + DEFAULT_BATCH]})
        return out

    return {
        "commit": commit,
        "content_sha256": sha,
        "indexed_at": indexed_at,
        "node_batches": batch_groups(node_groups),   # each: {"type": label, "rows": [...]}
        "edge_batches": batch_groups(edge_groups),   # each: {"type": rel, "rows": [...]}
        "total_nodes": len(nodes),
        "total_edges": len(edges),
    }


# --- Cypher (additive MERGE only; no DELETE/DETACH/REMOVE) -------------------

NODE_QUERY_TPL = (
    "UNWIND $rows AS row "
    "MERGE (n:GraphEntity {id: row.id}) "
    "ON CREATE SET n += row.props "
    # same commit + changed index hash: payload update is allowed (additive,
    # MERGE-only; stale payloads are overwritten, never deleted)
    "ON MATCH SET n += row.props "
    "SET n:" + "%s"
)

EDGE_QUERY_TPL = (
    "UNWIND $rows AS row "
    "MATCH (a:GraphEntity {id: row.src_id}) "
    "MATCH (b:GraphEntity {id: row.dst_id}) "
    "MERGE (a)-[r:__REL__ {id: row.id}]->(b) "
    "ON CREATE SET r += row.props "
    "ON MATCH SET r += row.props "
)


def node_cypher(label: str) -> str:
    if label not in ALLOWED_LABELS:
        raise ValueError("unsafe label: " + label)
    return NODE_QUERY_TPL % label


def edge_cypher(rel: str) -> str:
    if rel not in ALLOWED_RELS:
        raise ValueError("unsafe rel: " + rel)
    return EDGE_QUERY_TPL.replace("__REL__", rel)


def check_no_rollback(tx: Any, commit: str, repo: Optional[str]) -> None:
    """Refuse importing an index older than the last imported ImportRun.

    The caller must pass the resolved --repo (NOT cwd). Git errors are
    fail-closed; only a clean rc==0 (commit is ancestor of last -> rollback)
    blocks, rc==1 (not an ancestor -> newer/divergent) is allowed.
    """
    result = tx.run(
        "MATCH (r:ImportRun) WHERE r.git_commit IS NOT NULL "
        "RETURN r.git_commit AS c ORDER BY r.indexed_at DESC LIMIT 1"
    )
    recs = list(result)
    if recs:
        last = recs[0]["c"]
        if last != commit:
            if not _is_commit_sha_or_head(last):
                raise ValueError(
                    "fail-closed: last imported ImportRun commit is not a valid "
                    "40-char hex sha: " + repr(last)[:60]
                )
            if not repo:
                raise ValueError(
                    "fail-closed: no repo passed to the rollback check "
                    "(refusing to fall back to cwd)"
                )
            anc = _git(repo, "merge-base", "--is-ancestor", commit, last)
            if anc.returncode == 0:
                raise ValueError(
                    "fail-closed: index commit " + commit[:10] + " is older than last "
                    "imported ImportRun commit " + last[:10] + " (no rollback imports)"
                )
            if anc.returncode != 1:
                raise ValueError(
                    "fail-closed: git error during rollback check (rc="
                    + str(anc.returncode) + "): " + anc.stderr.strip()[:200]
                )


def apply_plan(tx: Any, plan: Dict[str, Any]) -> None:
    check_no_rollback(tx, plan["commit"], plan.get("repo"))
    for group in plan["node_batches"]:
        tx.run(node_cypher(group["type"]), rows=group["rows"])
    for group in plan["edge_batches"]:
        tx.run(edge_cypher(group["type"]), rows=group["rows"])


def _digest(ids: List[str]) -> str:
    h = hashlib.sha256()
    for i in sorted(ids):
        h.update(i.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def plan_id_digests(plan: Dict[str, Any]) -> Dict[str, str]:
    node_ids = [r["id"] for g in plan["node_batches"] for r in g["rows"]]
    edge_ids = [r["id"] for g in plan["edge_batches"] for r in g["rows"]]
    return {"node_id_digest": _digest(node_ids), "edge_id_digest": _digest(edge_ids)}


def _canonical_json(value: Any) -> str:
    """Stable JSON for plan/readback content parity (no map-order effects)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _content_digest(rows: List[Dict[str, Any]]) -> str:
    h = hashlib.sha256()
    for row in sorted(rows, key=lambda item: item["id"]):
        h.update(_canonical_json(row).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def _stable_props(props: Dict[str, Any]) -> Dict[str, Any]:
    """Exclude volatile import-run provenance from repeatable dry-run parity."""
    return {k: v for k, v in props.items() if k != "indexed_at"}


def plan_content_digests(plan: Dict[str, Any]) -> Dict[str, str]:
    """Digest the complete planned payload, not only IDs/provenance.

    Node labels, edge relation types/endpoints and every non-volatile property
    are covered (`indexed_at` is intentionally excluded).
    A same-count/same-ID payload mutation therefore cannot pass parity.
    """
    node_rows = [
        {"id": row["id"], "label": group["type"], "props": _stable_props(row["props"])}
        for group in plan["node_batches"] for row in group["rows"]
    ]
    edge_rows = [
        {
            "id": row["id"], "rel": group["type"],
            "src_id": row["src_id"], "dst_id": row["dst_id"],
            "props": _stable_props(row["props"]),
        }
        for group in plan["edge_batches"] for row in group["rows"]
    ]
    return {
        "node_content_digest": _content_digest(node_rows),
        "edge_content_digest": _content_digest(edge_rows),
    }


def readback(
    session: Any,
    plan: Dict[str, Any],
    sample_size: int = 5,
    include_content: bool = False,
) -> Dict[str, Any]:
    def _read(tx: Any) -> Dict[str, Any]:
        counts = tx.run(
            "MATCH (n:GraphEntity {git_commit: $c}) "
            "RETURN labels(n) AS labels, count(*) AS cnt ORDER BY cnt DESC", c=plan["commit"]
        )
        by_label = {tuple(r["labels"]): r["cnt"] for r in counts}
        rels = tx.run(
            "MATCH ()-[r {git_commit: $c}]->() RETURN count(r) AS cnt", c=plan["commit"]
        )
        rel_count = rels.single()["cnt"]
        sample = tx.run(
            "MATCH (n:GraphEntity {git_commit: $c}) RETURN n.id AS id LIMIT $l",
            c=plan["commit"], l=sample_size,
        )
        # full planned ID-set parity: all ids, not just counts
        all_node_ids = [r["id"] for r in tx.run(
            "MATCH (n:GraphEntity {git_commit: $c}) RETURN n.id AS id",
            c=plan["commit"],
        )]
        all_edge_ids = [r["id"] for r in tx.run(
            "MATCH ()-[r {git_commit: $c}]->() RETURN r.id AS id",
            c=plan["commit"],
        )]
        node_shas = tx.run(
            "MATCH (n:GraphEntity {git_commit: $c}) "
            "RETURN collect(DISTINCT n.content_sha256) AS shas",
            c=plan["commit"],
        ).single()["shas"]
        edge_shas = tx.run(
            "MATCH ()-[r {git_commit: $c}]->() "
            "RETURN collect(DISTINCT r.content_sha256) AS shas",
            c=plan["commit"],
        ).single()["shas"]
        out = {
            "nodes_by_label": {"|".join(k): v for k, v in by_label.items()},
            "node_total": len(all_node_ids),
            "edge_total": len(all_edge_ids),
            "sample_ids": [r["id"] for r in sample],
            "node_id_digest": _digest(all_node_ids),
            "edge_id_digest": _digest(all_edge_ids),
            "node_shas": list(node_shas or []),
            "edge_shas": list(edge_shas or []),
        }
        if include_content:
            node_rows = []
            for record in tx.run(
                "MATCH (n:GraphEntity {git_commit: $c}) "
                "RETURN n.id AS id, labels(n) AS labels, properties(n) AS props",
                c=plan["commit"],
            ):
                # GraphEntity is the common marker label. Exactly one typed
                # label must remain; zero/multiple labels fail content parity.
                typed = sorted(x for x in record["labels"] if x != "GraphEntity")
                node_rows.append({
                    "id": record["id"],
                    "label": typed[0] if len(typed) == 1 else "|".join(typed),
                    "props": _stable_props(record["props"]),
                })
            edge_rows = [
                {
                    "id": record["id"], "rel": record["rel"],
                    "src_id": record["src_id"], "dst_id": record["dst_id"],
                    "props": _stable_props(record["props"]),
                }
                for record in tx.run(
                    "MATCH ()-[r {git_commit: $c}]->() "
                    "RETURN r.id AS id, type(r) AS rel, "
                    "startNode(r).id AS src_id, endNode(r).id AS dst_id, "
                    "properties(r) AS props",
                    c=plan["commit"],
                )
            ]
            out.update({
                "node_content_digest": _content_digest(node_rows),
                "edge_content_digest": _content_digest(edge_rows),
            })
        return out

    return session.execute_read(_read)


def parity_check(
    plan: Dict[str, Any],
    rb: Dict[str, Any],
    require_content: bool = False,
) -> List[str]:
    problems = []
    if rb["node_total"] != plan["total_nodes"]:
        problems.append("node parity: plan=" + str(plan["total_nodes"]) + " readback=" + str(rb["node_total"]))
    if rb["edge_total"] != plan["total_edges"]:
        problems.append("edge parity: plan=" + str(plan["total_edges"]) + " readback=" + str(rb["edge_total"]))
    want = plan_id_digests(plan)
    if rb["node_id_digest"] != want["node_id_digest"]:
        problems.append("node id-set digest mismatch (readback=" + rb["node_id_digest"][:12] + ")")
    if rb["edge_id_digest"] != want["edge_id_digest"]:
        problems.append("edge id-set digest mismatch (readback=" + rb["edge_id_digest"][:12] + ")")
    if set(rb["node_shas"]) != {plan["content_sha256"]}:
        problems.append("node provenance digest mismatch: shas=" + str(rb["node_shas"]))
    if set(rb["edge_shas"]) != {plan["content_sha256"]}:
        problems.append("edge provenance digest mismatch: shas=" + str(rb["edge_shas"]))
    if not rb["sample_ids"]:
        problems.append("readback sample empty")
    if require_content:
        want_content = plan_content_digests(plan)
        if rb.get("node_content_digest") != want_content["node_content_digest"]:
            problems.append("node content digest mismatch (labels/properties)")
        if rb.get("edge_content_digest") != want_content["edge_content_digest"]:
            problems.append("edge content digest mismatch (relation/endpoints/properties)")
    return problems


def connect(uri: str, user: str, password: str):
    from neo4j import GraphDatabase
    return GraphDatabase.driver(uri, auth=(user, password))


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=os.getcwd())
    ap.add_argument("--index", default=DEFAULT_INDEX)
    ap.add_argument("--uri", default=DEFAULT_URI)
    ap.add_argument("--user", default=DEFAULT_USER)
    ap.add_argument(
        "--dry-run-read", "--read", dest="dry_run_read", action="store_true",
        help="read-only readiness/parity reader; opens no write transaction",
    )
    ap.add_argument("--apply", action="store_true",
                    help="required for writes; default is dry-run")
    args = ap.parse_args(argv)

    try:
        repo_path = resolve_repo_root(args.repo)
        index_path = resolve_index_file(repo_path, args.index)
    except ValueError as exc:
        print("FAIL " + str(exc), file=sys.stderr)
        return EXIT_VALIDATION
    repo = str(repo_path)
    with open(index_path, encoding="utf-8") as fh:
        index = json.load(fh)
    sha = content_sha256_of(str(index_path), allowed_roots=[repo_path] + _extra_allowed_roots())

    try:
        freshness = check_index_freshness(repo, index)
    except ValueError as exc:
        print("FAIL " + str(exc), file=sys.stderr)
        return EXIT_VALIDATION

    commit = freshness["index_commit"]
    plan = build_plan(index, commit, sha, utc_now_iso())
    plan["repo"] = repo  # rollback check uses the resolved --repo, never cwd
    content_digests = plan_content_digests(plan)
    print(json.dumps({
        "mode": "apply" if args.apply else ("dry-run-read" if args.dry_run_read else "dry-run"),
        "index_commit": commit,
        "head_commit": freshness["head_commit"],
        "content_sha256": sha,
        "planned_nodes": plan["total_nodes"],
        "planned_edges": plan["total_edges"],
        "node_batches": len(plan["node_batches"]),
        "edge_batches": len(plan["edge_batches"]),
        **content_digests,
    }, ensure_ascii=False))

    if args.apply and args.dry_run_read:
        print("FAIL --apply and --dry-run-read are mutually exclusive", file=sys.stderr)
        return EXIT_VALIDATION
    if not args.apply and not args.dry_run_read:
        print("DRY-RUN: no connection opened, nothing written")
        return EXIT_OK

    password = os.environ.get("OPENCLAW_MEMORY_NEO4J_PASSWORD")
    if not password:
        print("FAIL OPENCLAW_MEMORY_NEO4J_PASSWORD is not set in the environment; "
              "refusing to read or log any secret", file=sys.stderr)
        return EXIT_VALIDATION

    try:
        driver = connect(args.uri, args.user, password)
        with driver.session() as session:
            try:
                if args.dry_run_read:
                    # Readiness path: execute_read only. No apply_plan, no
                    # rollback write, no schema mutation, no ImportRun MERGE.
                    rb = readback(session, plan, include_content=True)
                else:
                    session.execute_write(apply_plan, plan)
                    rb = readback(session, plan, include_content=True)
            finally:
                driver.close()
    except ValueError as exc:
        print("FAIL " + str(exc), file=sys.stderr)
        return EXIT_VALIDATION
    except Exception as exc:  # connection/auth errors; no secret content logged
        print("FAIL neo4j connection/apply error: " + type(exc).__name__, file=sys.stderr)
        return EXIT_CONNECTION

    print(json.dumps({"readback": rb}, ensure_ascii=False))
    problems = parity_check(plan, rb, require_content=True)
    if problems:
        for p in problems:
            print("PARITY-FAIL " + p, file=sys.stderr)
        return EXIT_PARITY
    action = "dry-run-read parity" if args.dry_run_read else "applied"
    print("OK " + action + " commit=" + commit[:10] + " nodes=" + str(rb["node_total"])
          + " edges=" + str(rb["edge_total"]))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
