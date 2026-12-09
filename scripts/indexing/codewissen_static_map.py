"""Read-only, fail-closed static projection of Codewissen module/function JSONL.

This is an input map, not a Kuzu writer or evidence of native execution. Only
explicit module_id -> node_id relationships are mapped; no inferred shared
object, oracle, upgrade, verification, or finding edges are generated.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any


class InvalidCodewissen(ValueError):
    """Malformed or ambiguous static knowledge input."""


class CodewissenSqliteProjectionStore:
    """Idempotent, provenance-carrying test/local SQLite projection writer.

    This is a scratch/local adapter, not a production Sophia/Kuzu/Neo4j writer.
    Provenance hashes and the projection are caller-asserted inputs; callers
    must pass map_codewissen() output with trusted hashes.
    """

    def __init__(self, database: Path):
        if database.exists() and database.is_symlink():
            raise InvalidCodewissen("unsafe projection database path")
        database.parent.mkdir(parents=True, exist_ok=True)
        self.database = database
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.commit()
        return connection

    def _initialize(self) -> None:
        db = self._connect()
        try:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS cw_nodes (
                    import_id TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    node_kind TEXT NOT NULL CHECK(node_kind IN ('module','function')),
                    payload_json TEXT NOT NULL,
                    source_revision TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    PRIMARY KEY(import_id,node_id)
                );
                CREATE TABLE IF NOT EXISTS cw_edges (
                    import_id TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relation TEXT NOT NULL CHECK(relation='module_contains_function'),
                    source_revision TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    PRIMARY KEY(import_id,source_id,target_id,relation)
                );
                CREATE TABLE IF NOT EXISTS cw_imports (
                    import_id TEXT PRIMARY KEY,
                    source_revision TEXT NOT NULL,
                    source_sha256_json TEXT NOT NULL,
                    node_count INTEGER NOT NULL,
                    edge_count INTEGER NOT NULL
                );
                """
            )
            db.execute(
                "CREATE TRIGGER IF NOT EXISTS cw_edges_nodes_exist_insert BEFORE INSERT ON cw_edges "
                "WHEN NOT EXISTS (SELECT 1 FROM cw_nodes WHERE import_id=NEW.import_id AND node_id=NEW.source_id) "
                "OR NOT EXISTS (SELECT 1 FROM cw_nodes WHERE import_id=NEW.import_id AND node_id=NEW.target_id) "
                "BEGIN SELECT RAISE(ABORT, 'edge endpoint missing from import'); END"
            )
        finally:
            db.close()

    def ingest(self, projection: dict[str, Any], *, source_revision: str) -> dict[str, int]:
        """Atomically upsert caller-supplied projection labels; exact retries are idempotent."""
        if not isinstance(source_revision, str) or not source_revision.strip():
            raise InvalidCodewissen("invalid source_revision")
        hashes = projection.get("source_sha256")
        modules, functions, edges = (projection.get(k) for k in ("modules", "functions", "edges"))
        if (not isinstance(hashes, dict) or set(hashes) != {
            "canonical_module_nodes_bulk.jsonl", "canonical_function_nodes_bulk.jsonl"
        } or not all(isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v) for v in hashes.values())
                or not all(isinstance(x, list) for x in (modules, functions, edges))):
            raise InvalidCodewissen("invalid projection payload/provenance")
        revision = source_revision.strip()
        source_hash = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode("utf-8")).hexdigest()
        import_id = hashlib.sha256(f"{revision}:{source_hash}".encode("utf-8")).hexdigest()
        nodes: list[tuple[str, str, str, str, str, str]] = []
        for kind, rows in (("module", modules), ("function", functions)):
            for row in rows:
                if not isinstance(row, dict):
                    raise InvalidCodewissen("invalid node row")
                node_id = _required(row, "node_id", kind)
                payload = json.dumps(row, sort_keys=True, separators=(",", ":"))
                nodes.append((import_id, node_id, kind, payload, revision, source_hash))
        if len({row[1] for row in nodes}) != len(nodes):
            raise InvalidCodewissen("duplicate projected node ID")
        node_ids = {row[1] for row in nodes}
        edge_rows: list[tuple[str, str, str, str, str, str]] = []
        for edge in edges:
            if not isinstance(edge, dict) or edge.get("relation") != "module_contains_function":
                raise InvalidCodewissen("unsupported projected edge")
            source_id = _required(edge, "module_id", "edge")
            target_id = _required(edge, "function_id", "edge")
            if source_id not in node_ids or target_id not in node_ids:
                raise InvalidCodewissen("dangling projected edge")
            edge_rows.append((import_id, source_id, target_id, edge["relation"], revision, source_hash))
        db = self._connect()
        try:
            db.executemany(
                "INSERT INTO cw_nodes VALUES (?,?,?,?,?,?) ON CONFLICT(import_id,node_id) DO UPDATE SET "
                "node_kind=excluded.node_kind,payload_json=excluded.payload_json,source_revision=excluded.source_revision,source_sha256=excluded.source_sha256",
                nodes,
            )
            # Replace only this import's prior edges; other source revisions remain readable.
            db.execute("DELETE FROM cw_edges WHERE import_id=?", (import_id,))
            db.executemany("INSERT INTO cw_edges VALUES (?,?,?,?,?,?)", edge_rows)
            db.execute(
                "INSERT INTO cw_imports VALUES (?,?,?,?,?) ON CONFLICT(import_id) DO UPDATE SET "
                "source_sha256_json=excluded.source_sha256_json,node_count=excluded.node_count,edge_count=excluded.edge_count",
                (import_id, revision, json.dumps(hashes, sort_keys=True), len(nodes), len(edge_rows)),
            )
            node_count = db.execute("SELECT count(*) FROM cw_nodes WHERE import_id=?", (import_id,)).fetchone()[0]
            edge_count = db.execute("SELECT count(*) FROM cw_edges WHERE import_id=?", (import_id,)).fetchone()[0]
            db.commit()
            return {"nodes": node_count, "edges": edge_count}
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def readback(self, *, source_revision: str, source_sha256: dict[str, str]) -> dict[str, Any]:
        if not isinstance(source_revision, str) or not source_revision.strip():
            raise InvalidCodewissen("invalid source_revision")
        source_revision = source_revision.strip()
        source_hash = hashlib.sha256(json.dumps(source_sha256, sort_keys=True).encode("utf-8")).hexdigest()
        import_id = hashlib.sha256(f"{source_revision}:{source_hash}".encode("utf-8")).hexdigest()
        db = self._connect()
        try:
            nodes = db.execute(
                "SELECT node_id,node_kind,payload_json FROM cw_nodes WHERE import_id=? ORDER BY node_id",
                (import_id,),
            ).fetchall()
            edges = db.execute(
                "SELECT source_id,target_id,relation FROM cw_edges WHERE import_id=? ORDER BY source_id,target_id",
                (import_id,),
            ).fetchall()
            imports = db.execute(
                "SELECT node_count,edge_count FROM cw_imports WHERE import_id=?",
                (import_id,),
            ).fetchone()
        finally:
            db.close()
        if imports is None or (len(nodes), len(edges)) != (imports[0], imports[1]):
            raise InvalidCodewissen("projection readback count mismatch")
        return {"nodes": [{"node_id": n, "kind": k, "payload": json.loads(p)} for n,k,p in nodes],
                "edges": [{"module_id": s,"function_id":t,"relation":r} for s,t,r in edges],
                "source_revision": source_revision, "source_sha256": source_sha256}


def _rows(path: Path, kind: str, max_bytes: int) -> tuple[list[dict[str, Any]], str]:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > max_bytes:
        raise InvalidCodewissen(f"{kind}: unsafe, absent, or oversized input")
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError as exc:
        raise InvalidCodewissen(f"{kind}: invalid UTF-8") from exc
    rows: list[dict[str, Any]] = []
    for line, raw in enumerate(text.splitlines(), 1):
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise InvalidCodewissen(f"{kind}: invalid JSON at line {line}") from exc
        if not isinstance(row, dict):
            raise InvalidCodewissen(f"{kind}: non-object at line {line}")
        rows.append(row)
    return rows, hashlib.sha256(data).hexdigest()


def _store_child(store: Path, name: str) -> Path:
    """Resolve a JSONL child while refusing symlinks and parent escapes."""
    path = store / name
    if path.is_symlink():
        raise InvalidCodewissen(f"unsafe {name}")
    resolved_store = store.resolve(strict=True)
    resolved_path = path.resolve(strict=True)
    if not resolved_path.is_relative_to(resolved_store):
        raise InvalidCodewissen(f"unsafe {name}")
    return resolved_path


def _required(row: dict[str, Any], field: str, kind: str) -> str:
    value = row.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        raise InvalidCodewissen(f"{kind}: invalid {field}")
    return value.strip()


def map_codewissen(
    store: Path, *, max_input_bytes: int = 8 * 1024 * 1024,
    expected_sha256: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Validate both files completely before returning a deterministic map.

    Caller must bind expected hashes from a separately trusted snapshot when
    identity matters. Embedded store manifests are not authoritative hashes.
    """
    modules_file = "canonical_module_nodes_bulk.jsonl"
    functions_file = "canonical_function_nodes_bulk.jsonl"
    if store.is_symlink() or not store.is_dir():
        raise InvalidCodewissen("unsafe or absent store")
    modules, module_hash = _rows(_store_child(store, modules_file), "module", max_input_bytes)
    functions, function_hash = _rows(_store_child(store, functions_file), "function", max_input_bytes)
    hashes = {modules_file: module_hash, functions_file: function_hash}
    if expected_sha256 is not None and hashes != expected_sha256:
        raise InvalidCodewissen("source digest mismatch")
    by_id: dict[str, dict[str, Any]] = {}
    for row in modules:
        node_id = _required(row, "node_id", "module")
        if node_id in by_id:
            raise InvalidCodewissen("duplicate module ID")
        by_id[node_id] = row
        _required(row, "package_id", "module")
        _required(row, "module_name", "module")
    seen: set[str] = set()
    edges: list[dict[str, str]] = []
    for row in functions:
        node_id = _required(row, "node_id", "function")
        module_id = _required(row, "module_id", "function")
        _required(row, "function_name", "function")
        if node_id in seen:
            raise InvalidCodewissen("duplicate function ID")
        seen.add(node_id)
        if module_id not in by_id:
            raise InvalidCodewissen("dangling function.module_id")
        edges.append({"module_id": module_id, "function_id": node_id, "relation": "module_contains_function"})
    return {
        "schema_version": 1,
        "source_sha256": hashes,
        "modules": sorted(({"node_id": mid, "package_id": row["package_id"],
                             "module_name": row["module_name"]} for mid, row in by_id.items()), key=lambda row: row["node_id"]),
        "functions": sorted(({"node_id": _required(row, "node_id", "function"),
                               "module_id": _required(row, "module_id", "function"),
                               "function_name": _required(row, "function_name", "function")}
                              for row in functions), key=lambda row: row["node_id"]),
        "edges": sorted(edges, key=lambda edge: (edge["module_id"], edge["function_id"])),
        "limitations": ["Static source only", "No bytecode or package digest verification",
                        "No graph database write or runtime caller", "No inferred evidence or structural relations"],
    }
