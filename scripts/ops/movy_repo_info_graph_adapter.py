"""Read-only RepoDatabase 0.6.0 -> Python Movy graph-reader facts.

The exporter already writes the five graph-reader tables natively. This module
validates and reads them; it never migrates, publishes, or hooks the orchestrator.
Source: external_frameworks/movy/Cargo.lock (knowdit-repo-model 0.6.0),
registry src/db/{contract,function,function_call,contract_functions,move/move_struct}.rs,
src/repo.rs::write_repo_info; reader: scripts/movy_dual_solver_sync_orchestrator.py
::sync_movy_graphs_to_neo4j_and_kuzu. No live graph store is opened here.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "knowdit-repo-model-0.6.0"
I32_MAX = 2_147_483_647
# Complete non-optional entity fields, not merely the graph reader projection.
# Optional description/content fields may exist too and are deliberately ignored.
SCHEMA_COLUMNS = {
    "contract": {"id": "INTEGER", "name": "TEXT", "relative_file_path": "TEXT",
                 "start_line": "INTEGER", "start_column": "INTEGER",
                 "end_line": "INTEGER", "end_column": "INTEGER", "content": "TEXT"},
    "function": {"id": "INTEGER", "name": "TEXT", "args": "TEXT",
                 "relative_file_path": "TEXT", "start_line": "INTEGER",
                 "start_column": "INTEGER", "end_line": "INTEGER", "end_column": "INTEGER"},
    "function_call": {"id": "INTEGER", "lhs_id": "INTEGER", "rhs_id": "INTEGER"},
    "move_struct": {"id": "INTEGER", "contract_id": "INTEGER", "name": "TEXT",
                    "generic_params": "TEXT", "fields": "TEXT"},
    "contract_functions": {"id": "INTEGER", "contract_id": "INTEGER",
                           "function_id": "INTEGER"},
}
FOREIGN_KEYS = {
    "function_call": {("lhs_id", "function", "id"), ("rhs_id", "function", "id")},
    "move_struct": {("contract_id", "contract", "id")},
    "contract_functions": {("contract_id", "contract", "id"),
                           ("function_id", "function", "id")},
}
INDEXED_COLUMNS = {
    "function_call": {"lhs_id", "rhs_id"},
    "move_struct": {"contract_id"},
    "contract_functions": {"contract_id", "function_id"},
}
SELECT_COLUMNS = {
    "contract": ("id", "name", "relative_file_path"),
    "function": ("id", "name", "args", "relative_file_path"),
    "function_call": ("id", "lhs_id", "rhs_id"),
    "move_struct": ("id", "contract_id", "name", "generic_params", "fields"),
    "contract_functions": ("id", "contract_id", "function_id"),
}
FIELDS = {"contract": ("id", "name", "relative_file_path"),
          "function": ("id", "name", "args", "relative_file_path"),
          "function_call": ("lhs_id", "rhs_id"),
          "move_struct": ("id", "contract_id", "name", "generic_params", "fields"),
          "contract_functions": ("contract_id", "function_id")}


class RepoInfoSchemaError(ValueError):
    """Incomplete, incompatible, or inconsistent exporter snapshot."""


def graph_facts_to_ladybug_movy_projection(facts: "GraphFacts", *, package_id: str = "") -> dict[str, Any]:
    """Project verified repo-info facts into the Ladybug MovyFunctionNode writer input.

    PKG-160 P1-A2: purely derived from the read-only snapshot rows (contract /
    function / function_call / contract_functions); no invented names or edges.
    Every function keeps its stable exporter repo id so MovyFunctionNode ids and
    MovyCallsEdge endpoints stay deterministic and idempotent across re-runs.
    """
    contract_rows = facts.rows.get("contract", ())
    function_rows = facts.rows.get("function", ())
    call_rows = facts.rows.get("function_call", ())
    contract_functions_rows = facts.rows.get("contract_functions", ())

    name_by_contract = {int(row[0]): str(row[1] or "") for row in contract_rows}
    name_by_function = {int(row[0]): str(row[1] or "") for row in function_rows}
    # contract_functions rows are positional (contract_id, function_id) per
    # SELECT_COLUMNS (the exporter id is not part of the reader projection).
    module_by_function = {
        int(row[1]): name_by_contract.get(int(row[0]), "")
        for row in contract_functions_rows
    }

    functions: list[dict[str, Any]] = []
    for row in function_rows:
        repo_id = int(row[0])
        function_name = name_by_function.get(repo_id, "")
        module_id = module_by_function.get(repo_id, "")
        if not function_name or not module_id:
            continue
        functions.append({
            "repo_id": str(repo_id),
            "node_id": f"MOVYFN-{module_id}::{function_name}#{repo_id}",
            "module_id": module_id,
            "package_id": str(package_id or ""),
            "function_name": function_name,
            "visibility": "",
            "is_entry": False,
            "takes_mut_state": False,
        })

    calls: list[dict[str, Any]] = []
    # function_call rows are positional (lhs_id, rhs_id) per SELECT_COLUMNS.
    for call_id, row in enumerate(call_rows, start=1):
        lhs_id, rhs_id = int(row[0]), int(row[1])
        calls.append({
            "call_id": str(call_id),
            "caller_repo_id": str(lhs_id),
            "callee_repo_id": str(rhs_id),
            "call_site": f"repo-info:function_call#{lhs_id}->{rhs_id}",
        })

    return {
        "functions": functions,
        "calls": calls,
        "source_generation": facts.source_generation,
        "source_sha256": facts.source_sha256,
        "source_schema": facts.source_schema,
        "provenance": f"movy-repo-info:{facts.source_schema}",
        "counts": dict(facts.counts),
    }


@dataclass(frozen=True)
class GraphFacts:
    source_path: str
    source_generation: str
    source_sha256: str
    source_schema: str
    counts: dict[str, int]
    rows: dict[str, tuple[tuple[Any, ...], ...]]
    unsupported: tuple[str, ...]

    def reader_rows(self) -> dict[str, list[tuple[Any, ...]]]:
        """Exact positional tuples used in the five graph-reader SELECTs."""
        return {name: list(values) for name, values in self.rows.items()}


def _positive_id(value: Any, label: str) -> int:
    if type(value) is not int or not 1 <= value <= I32_MAX:
        raise RepoInfoSchemaError(f"{label}: expected ID in 1..={I32_MAX}")
    return value


def _text(value: Any, label: str, *, empty_ok: bool = False) -> str:
    if not isinstance(value, str) or (not empty_ok and not value.strip()):
        raise RepoInfoSchemaError(f"{label}: expected nonempty text")
    return value


def _fetchall(conn: sqlite3.Connection, sql: str) -> list[tuple[Any, ...]]:
    """Execute a bounded read and deterministically finalize its cursor."""
    with closing(conn.execute(sql)) as cursor:
        return cursor.fetchall()


def _execute(conn: sqlite3.Connection, sql: str) -> None:
    """Execute a pragma/transaction statement and finalize its cursor."""
    with closing(conn.execute(sql)):
        pass


def read_repo_info_graph_facts(source: str | Path) -> GraphFacts:
    """Read exactly one snapshot via SQLite URI mode=ro, fail closed on partial exports.

    The digest covers canonical selected rows inside a read transaction,
    rather than the database file alone (WAL pages can hold committed data).
    URI mode=ro plus query_only prevents DDL/DML and main-database writes by
    this adapter. SQLite may update an existing WAL shared-memory sidecar while
    serving committed WAL pages; callers must not treat sidecar metadata as an
    immutability receipt.
    """
    supplied = Path(source).absolute()
    if supplied.is_symlink():
        raise RepoInfoSchemaError("source must be a regular SQLite file, not a symlink")
    path = supplied.resolve(strict=True)
    if not path.is_file():
        raise RepoInfoSchemaError("source must be a regular SQLite file, not a symlink")
    try:
        # sqlite3.Connection.__exit__ controls transactions but does not close;
        # closing() is required for deterministic Windows handle release.
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as conn:
            _execute(conn, "PRAGMA query_only=ON")
            _execute(conn, "BEGIN")
            try:
                tables = {row[0] for row in _fetchall(
                    conn, "SELECT name FROM sqlite_master WHERE type='table'")}
                missing = set(SCHEMA_COLUMNS) - tables
                if missing:
                    raise RepoInfoSchemaError(f"missing RepoDatabase tables: {sorted(missing)}")
                for table, required in SCHEMA_COLUMNS.items():
                    info = _fetchall(conn, f"PRAGMA table_info({table})")
                    existing = {row[1]: row for row in info}
                    absent = set(required) - existing.keys()
                    if absent:
                        raise RepoInfoSchemaError(f"{table}: missing columns {sorted(absent)}")
                    for col, kind in required.items():
                        declared = existing[col][2].upper()
                        if declared != kind:
                            raise RepoInfoSchemaError(f"{table}.{col}: expected {kind}, got {declared}")
                        # SQLite reports INTEGER PRIMARY KEY as semantically
                        # non-null even when PRAGMA's notnull flag is zero.
                        if not existing[col][3] and not (col == "id" and existing[col][5] == 1):
                            raise RepoInfoSchemaError(f"{table}.{col}: expected NOT NULL")
                    if existing["id"][5] != 1:
                        raise RepoInfoSchemaError(f"{table}.id: expected sole primary key")
                    if sum(1 for row in info if row[5]) != 1:
                        raise RepoInfoSchemaError(f"{table}: expected one-column primary key")
                    actual_fks = {(row[3], row[2], row[4]) for row in _fetchall(
                        conn, f"PRAGMA foreign_key_list({table})")}
                    if actual_fks != FOREIGN_KEYS.get(table, set()):
                        raise RepoInfoSchemaError(f"{table}: foreign keys do not match RepoDatabase 0.6.0")
                    indexed = set()
                    for index_row in _fetchall(conn, f"PRAGMA index_list({table})"):
                        index_name = index_row[1].replace("'", "''")
                        cols = [row[2] for row in _fetchall(
                            conn, f"PRAGMA index_info('{index_name}')")]
                        if len(cols) == 1:
                            indexed.add(cols[0])
                    absent_indexes = INDEXED_COLUMNS.get(table, set()) - indexed
                    if absent_indexes:
                        raise RepoInfoSchemaError(
                            f"{table}: missing indexed columns {sorted(absent_indexes)}")
                # Stable ID order even if the physical insertion order changes.
                raw = {table: _fetchall(conn,
                    f"SELECT {', '.join(cols)} FROM {table} ORDER BY id")
                    for table, cols in SELECT_COLUMNS.items()}
                # The Rust writer uses separate transactions for call graph and
                # structure: a half-finished export must never pass as complete.
                if not raw["contract"] or not raw["function"]:
                    raise RepoInfoSchemaError("empty call graph: no contract or function rows")
                ids = {}
                for table, records in raw.items():
                    values = [_positive_id(row[0], f"{table}.id") for row in records]
                    if len(values) != len(set(values)):
                        raise RepoInfoSchemaError(f"{table}: duplicate IDs")
                    ids[table] = set(values)
                for table in ("contract", "function"):
                    for row in raw[table]:
                        for col, value in zip(SELECT_COLUMNS[table][1:], row[1:]):
                            _text(value, f"{table}.{col}", empty_ok=(col == "args"))
                links = set()
                for _, cid, fid in raw["contract_functions"]:
                    _positive_id(cid, "contract_functions.contract_id")
                    _positive_id(fid, "contract_functions.function_id")
                    if cid not in ids["contract"] or fid not in ids["function"]:
                        raise RepoInfoSchemaError("contract_functions: orphaned reference")
                    if (cid, fid) in links:
                        raise RepoInfoSchemaError("contract_functions: duplicate link")
                    links.add((cid, fid))
                if {row[0] for row in raw["function"]} != {fid for _, fid in links}:
                    raise RepoInfoSchemaError("function without contract_functions link")
                for _, lhs, rhs in raw["function_call"]:
                    _positive_id(lhs, "function_call.lhs_id")
                    _positive_id(rhs, "function_call.rhs_id")
                    if lhs not in ids["function"] or rhs not in ids["function"]:
                        raise RepoInfoSchemaError("function_call: orphaned endpoint")
                for _, cid, name, generics, fields in raw["move_struct"]:
                    _positive_id(cid, "move_struct.contract_id")
                    if cid not in ids["contract"]:
                        raise RepoInfoSchemaError("move_struct: orphaned contract")
                    _text(name, "move_struct.name")
                    for label, value in (("generic_params", generics), ("fields", fields)):
                        try:
                            parsed = json.loads(_text(value, f"move_struct.{label}"))
                        except (ValueError, TypeError) as exc:
                            raise RepoInfoSchemaError(f"move_struct.{label}: invalid JSON") from exc
                        if not isinstance(parsed, list):
                            raise RepoInfoSchemaError(f"move_struct.{label}: expected JSON array")
                # Canonical generation binds actual selected rows and schema;
                # hashing the SQLite file alone would omit uncheckpointed WAL.
                selected = {table: [list(row) for row in records] for table, records in raw.items()}
                canonical = json.dumps({"schema": SCHEMA_VERSION, "rows": selected},
                                       sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                digest = hashlib.sha256(canonical).hexdigest()
                result = GraphFacts(
                    source_path=str(path), source_generation=f"{SCHEMA_VERSION}:{digest}",
                    source_sha256=digest, source_schema=SCHEMA_VERSION,
                    counts={table: len(records) for table, records in raw.items()},
                    rows={table: tuple(tuple(row[SELECT_COLUMNS[table].index(col)] for col in FIELDS[table])
                                       for row in records) for table, records in raw.items()},
                    unsupported=("no live graph publication or reader/UCB effect",
                                 "no package source revision/checkpoint in these five tables",
                                 "no independent anti-FP verdict or finding evidence",
                                 "Move-specific abilities/visibility and interface links not mapped"),
                )
                return result
            finally:
                conn.rollback()
    except sqlite3.Error as exc:
        raise RepoInfoSchemaError(f"SQLite read-only snapshot failed: {exc}") from exc
