"""Revision-bound, local-only Codewissen readback -> static selection.

Selection is a search hint, not an invariant, a finding, or runtime evidence.
The caller supplies independently trusted JSONL hashes and the exact revision;
this module never opens a production graph/database or upgrades evidence tiers.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from scripts.indexing.codewissen_static_map import InvalidCodewissen


_SOURCE_FILES = frozenset({
    "canonical_module_nodes_bulk.jsonl", "canonical_function_nodes_bulk.jsonl",
})


def select_static_functions(
    database: Path, *, source_revision: str, source_sha256: dict[str, str],
    package_id: str, module_name: str,
) -> tuple[str, ...]:
    """Select exact functions from one persisted Codewissen import, failing closed.

    The projection writer stores an import_id = SHA256(revision + ':' +
    SHA256(sorted JSON hashes)); we reconstruct it only from trusted caller
    inputs. Exact row counts, foreign relationships and payloads are checked
    before making a selection. No partial results are returned on corruption.
    """
    import hashlib

    if (not isinstance(source_revision, str) or not source_revision.strip()
            or not isinstance(package_id, str) or not package_id.strip()
            or not isinstance(module_name, str) or not module_name.strip()
            or not isinstance(source_sha256, dict)
            or set(source_sha256) != _SOURCE_FILES
            or any(not isinstance(v, str) or len(v) != 64
                   or any(c not in "0123456789abcdef" for c in v)
                   for v in source_sha256.values())):
        raise InvalidCodewissen("invalid selection identity")
    revision = source_revision.strip()
    hashes_json = json.dumps(source_sha256, sort_keys=True)
    digest = hashlib.sha256(hashes_json.encode("utf-8")).hexdigest()
    import_id = hashlib.sha256(f"{revision}:{digest}".encode("utf-8")).hexdigest()
    if database.is_symlink() or not database.is_file():
        raise InvalidCodewissen("unsafe or missing projection database")

    # Immutable RO means no shared writer locks, schema creation or sidecar writes.
    from urllib.parse import quote

    uri = f"file:{quote(str(database.resolve()).replace('\\', '/'), safe='/:')}?mode=ro&immutable=1"
    try:
        with sqlite3.connect(uri, uri=True) as db:
            db.execute("PRAGMA query_only=ON")
            metadata = db.execute(
                "SELECT source_revision,source_sha256_json,node_count,edge_count "
                "FROM cw_imports WHERE import_id=?", (import_id,),
            ).fetchone()
            if metadata is None or metadata[0] != revision or metadata[1] != hashes_json:
                raise InvalidCodewissen("projection identity not found")
            nodes = db.execute(
                "SELECT node_id,node_kind,payload_json,source_revision,source_sha256 "
                "FROM cw_nodes WHERE import_id=?", (import_id,),
            ).fetchall()
            edges = db.execute(
                "SELECT source_id,target_id,relation,source_revision,source_sha256 "
                "FROM cw_edges WHERE import_id=?", (import_id,),
            ).fetchall()
    except sqlite3.Error as error:
        raise InvalidCodewissen("projection read failed") from error

    if (len(nodes), len(edges)) != (metadata[2], metadata[3]):
        raise InvalidCodewissen("projection readback count mismatch")
    by_id: dict[str, tuple[str, dict]] = {}
    try:
        for node_id, kind, raw, row_revision, row_digest in nodes:
            payload = json.loads(raw)
            if (kind not in ("module", "function") or not isinstance(payload, dict)
                    or payload.get("node_id") != node_id
                    or row_revision != revision or row_digest != digest):
                raise InvalidCodewissen("invalid projected node")
            by_id[node_id] = (kind, payload)
    except (TypeError, ValueError) as error:
        raise InvalidCodewissen("invalid projected node payload") from error

    linked: set[str] = set()
    for source, target, relation, row_revision, row_digest in edges:
        if (relation != "module_contains_function" or source not in by_id
                or target not in by_id or by_id[source][0] != "module"
                or by_id[target][0] != "function"
                or by_id[target][1].get("module_id") != source
                or row_revision != revision or row_digest != digest):
            raise InvalidCodewissen("invalid projected edge")
        linked.add(target)
    if any(kind == "function" and node_id not in linked
           for node_id, (kind, _) in by_id.items()):
        raise InvalidCodewissen("orphan projected function")

    modules = {node_id for node_id, (kind, payload) in by_id.items()
               if kind == "module" and payload.get("package_id") == package_id
               and payload.get("module_name") == module_name}
    return tuple(sorted(node_id for node_id in linked
                        if by_id[node_id][1]["module_id"] in modules))
