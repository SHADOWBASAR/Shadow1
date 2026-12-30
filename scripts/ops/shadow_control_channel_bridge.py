#!/usr/bin/env python3
"""PKG-157 single-writer SQLite control channel.

Ownership is deliberately split by table:
* this Python bridge is the only row writer for ipc_movy_control;
* the Rust controller is the only row writer for ipc_framework_observations.

The bridge publishes real movy_control_<target>.json documents, reads Rust
observations through a separate read-only connection, and applies their measured
coverage/refutation signal by deterministically reordering existing Movy
selectors. It never creates evidence, executes transactions, resets a database,
or writes the source control documents.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence

BUS_FILENAME = "shadow_ipc_bus.sqlite3"
LOCK_FILENAME = ".shadow_control_channel_bridge.writer.lock"
VALID_REWARD_CLASSES = {
    "CLASS2_COVERAGE",
    "CLASS3_REFUTED",
    "TIMEOUT",
    "ERROR",
    "UNPROVEN",
    "CALIBRATION_ONLY",
}

# Keep these two statements column-for-column compatible with
# rust_controller/src/storage_router/sqlite_bus.rs. CREATE IF NOT EXISTS is
# additive initialization only; no DROP, DELETE, checkpoint or reset is used.
CONTROL_DDL = """CREATE TABLE IF NOT EXISTS ipc_movy_control (
    target_name           TEXT PRIMARY KEY,
    checkpoint            INTEGER NOT NULL,
    package_digest        TEXT NOT NULL,
    privilege_fns_csv     TEXT NOT NULL DEFAULT '',
    include_modules_csv   TEXT NOT NULL DEFAULT '',
    include_functions_csv TEXT NOT NULL DEFAULT '',
    pyth_status           TEXT NOT NULL CHECK (pyth_status IN ('VERIFIED_149B','STALE','AUTH_REQUIRED_401','UNAVAILABLE')),
    pyth_freshness_ms     INTEGER NOT NULL DEFAULT 0,
    pyth_vaa_verified     INTEGER NOT NULL DEFAULT 0 CHECK (pyth_vaa_verified IN (0,1)),
    pyth_feed_count       INTEGER NOT NULL DEFAULT 0,
    mutation_policy_bcs   BLOB,
    updated_at_ms         INTEGER NOT NULL
) STRICT"""
OBSERVATION_DDL = """CREATE TABLE IF NOT EXISTS ipc_framework_observations (
    run_id                TEXT PRIMARY KEY,
    framework_id          TEXT NOT NULL,
    target_slug           TEXT NOT NULL,
    module_fn             TEXT NOT NULL,
    defect_class          TEXT NOT NULL,
    reward_class          TEXT NOT NULL CHECK (reward_class IN ('CLASS2_COVERAGE', 'CLASS3_REFUTED', 'TIMEOUT', 'ERROR', 'UNPROVEN', 'CALIBRATION_ONLY')),
    observed_delta        REAL NOT NULL CHECK (observed_delta >= 0.0),
    source_sha256         TEXT NOT NULL CHECK (length(source_sha256) = 64),
    observed_at_ms        INTEGER NOT NULL CHECK (observed_at_ms > 0)
) STRICT"""

RUST_SQLITE_BUS_SOURCE = "rust_controller/src/storage_router/sqlite_bus.rs"
RUST_SCHEMA_CONST_START = 'SHADOW_IPC_BUS_SCHEMA_SQL: &str = r#"'
RUST_SCHEMA_CONST_END = '"#;'
CONTRACT_TABLES: tuple[tuple[str, str], ...] = (
    ("ipc_movy_control", CONTROL_DDL),
    ("ipc_framework_observations", OBSERVATION_DDL),
)
FORBIDDEN_SCHEMA_OPERATIONS = (("drop", "table"), ("drop", "index"), ("delete", "from"), ("alter", "table"))


class WriterLockBusy(RuntimeError):
    """A second Python control writer tried to enter the owned transaction."""


def _positive_int(value: object, field: str, *, allow_zero: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer")
    result = int(value)
    if result < 0 or (result == 0 and not allow_zero):
        raise ValueError(f"{field} must be {'non-negative' if allow_zero else 'positive'}")
    return result


def _selectors(value: object, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list")
    result: list[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise ValueError(f"{field} entries must be strings")
        item = raw.strip()
        if not item or len(item) > 512 or any(c.isspace() for c in item):
            raise ValueError(f"{field} contains an invalid selector")
        if item not in result:
            result.append(item)
        if len(result) > 128:
            raise ValueError(f"{field} exceeds 128 selectors")
    return result


def _first_selector_list(doc: dict[str, Any], keys: Sequence[str], field: str) -> list[str]:
    for key in keys:
        if key in doc:
            return _selectors(doc.get(key), f"{field}.{key}")
    return []


def _mutation_policy_bytes(doc: dict[str, Any]) -> Optional[bytes]:
    value = doc.get("mutation_policy_bcs", doc.get("mutation_policy_bcs_hex"))
    if value is None:
        return None
    if isinstance(value, str):
        raw = value.strip()
        if len(raw) % 2 or any(c not in "0123456789abcdefABCDEF" for c in raw):
            raise ValueError("mutation_policy_bcs must be hexadecimal")
        return bytes.fromhex(raw)
    if isinstance(value, list):
        if any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 255 for v in value):
            raise ValueError("mutation_policy_bcs byte list is invalid")
        return bytes(value)
    raise ValueError("mutation_policy_bcs must be hex or a byte list")


def control_from_document(path: Path, doc: dict[str, Any]) -> dict[str, Any]:
    """Validate one real legacy control document without inventing identity."""
    expected_target = path.name[len("movy_control_") : -len(".json")]
    target = str(doc.get("target_name") or expected_target).strip()
    if not target or target != expected_target:
        raise ValueError(f"target_name does not match {path.name}")
    package_digest = str(doc.get("package_digest") or "").strip()
    if not package_digest:
        raise ValueError("package_digest is required")
    checkpoint = _positive_int(doc.get("checkpoint"), "checkpoint")
    updated_at_ms = _positive_int(doc.get("updated_at_ms"), "updated_at_ms")
    telemetry = doc.get("pyth_feed_telemetry")
    telemetry = telemetry if isinstance(telemetry, dict) else {}
    raw_status = str(
        doc.get("pyth_feed_status") or telemetry.get("status") or "UNAVAILABLE"
    ).strip().upper()
    status = {
        "HERMES_VERIFIED_VAA": "VERIFIED_149B",
        "HERMES_STALE": "STALE",
        "HERMES_AUTH_REQUIRED_401": "AUTH_REQUIRED_401",
        "HERMES_UNAVAILABLE": "UNAVAILABLE",
    }.get(raw_status, raw_status)
    if status not in {"VERIFIED_149B", "STALE", "AUTH_REQUIRED_401", "UNAVAILABLE"}:
        raise ValueError("invalid pyth status")
    freshness = _positive_int(
        doc.get("pyth_freshness_epoch_ms", telemetry.get("freshness_epoch_ms", 0)),
        "pyth freshness",
        allow_zero=True,
    )
    feed_ids = doc.get("pyth_feed_ids", telemetry.get("feed_ids", []))
    if isinstance(feed_ids, dict):
        feed_ids = list(feed_ids.keys())
    if not isinstance(feed_ids, list):
        raise ValueError("pyth_feed_ids must be a list")
    vaa_verified = doc.get("pyth_vaa_verified", telemetry.get("vaa_verified", False))
    if not isinstance(vaa_verified, (bool, int)) or int(vaa_verified) not in (0, 1):
        raise ValueError("pyth_vaa_verified must be boolean")
    return {
        "target_name": target,
        "checkpoint": checkpoint,
        "package_digest": package_digest,
        "privilege_functions": _first_selector_list(
            doc, ("privilege_functions", "priority_functions"), "privilege_functions"
        ),
        "include_modules": _selectors(doc.get("include_modules"), "include_modules"),
        "include_functions": _first_selector_list(
            doc,
            ("include_functions", "leontief_include_functions", "top_functions"),
            "include_functions",
        ),
        "pyth_status": status,
        "pyth_freshness_ms": freshness,
        "pyth_vaa_verified": int(vaa_verified),
        "pyth_feed_count": len(feed_ids),
        "mutation_policy_bcs": _mutation_policy_bytes(doc),
        "updated_at_ms": updated_at_ms,
        "source_path": str(path),
    }


def load_control_documents(ipc_dir: Path) -> list[dict[str, Any]]:
    root = ipc_dir.resolve()
    documents: list[dict[str, Any]] = []
    for path in sorted(root.glob("movy_control_*.json")):
        if not path.is_file() or path.is_symlink():
            continue
        resolved = path.resolve()
        if resolved.parent != root:
            raise ValueError(f"control path escapes IPC root: {path}")
        raw = json.loads(resolved.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"control document is not an object: {resolved}")
        documents.append(control_from_document(resolved, raw))
    return documents


def _configure_rw(con: sqlite3.Connection) -> None:
    con.execute("PRAGMA busy_timeout=5000")
    if str(con.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower() != "wal":
        raise RuntimeError("SQLite WAL mode was not enabled")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA temp_store=MEMORY")


def _ensure_schema(con: sqlite3.Connection) -> None:
    con.execute(CONTROL_DDL)
    con.execute(OBSERVATION_DDL)


@contextlib.contextmanager
def _writer_lock(lock_path: Path) -> Iterator[None]:
    """Cross-platform non-blocking lock for the sole Python control writer."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+b")
    locked = False
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise WriterLockBusy(str(lock_path)) from exc
        else:
            import fcntl

            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise WriterLockBusy(str(lock_path)) from exc
        locked = True
        yield
    finally:
        try:
            if locked:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def publish_control_documents(
    con: sqlite3.Connection, documents: Sequence[dict[str, Any]]
) -> int:
    """Upsert only newer source generations in one IMMEDIATE transaction."""
    before = con.total_changes
    con.execute("BEGIN IMMEDIATE")
    try:
        _ensure_schema(con)
        for doc in documents:
            con.execute(
                """INSERT INTO ipc_movy_control (
                    target_name, checkpoint, package_digest, privilege_fns_csv,
                    include_modules_csv, include_functions_csv, pyth_status,
                    pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                    mutation_policy_bcs, updated_at_ms
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(target_name) DO UPDATE SET
                    checkpoint=excluded.checkpoint,
                    package_digest=excluded.package_digest,
                    privilege_fns_csv=excluded.privilege_fns_csv,
                    include_modules_csv=excluded.include_modules_csv,
                    include_functions_csv=excluded.include_functions_csv,
                    pyth_status=excluded.pyth_status,
                    pyth_freshness_ms=excluded.pyth_freshness_ms,
                    pyth_vaa_verified=excluded.pyth_vaa_verified,
                    pyth_feed_count=excluded.pyth_feed_count,
                    mutation_policy_bcs=excluded.mutation_policy_bcs,
                    updated_at_ms=excluded.updated_at_ms
                WHERE excluded.updated_at_ms > ipc_movy_control.updated_at_ms""",
                (
                    doc["target_name"], doc["checkpoint"], doc["package_digest"],
                    ",".join(doc["privilege_functions"]),
                    ",".join(doc["include_modules"]),
                    ",".join(doc["include_functions"]),
                    doc["pyth_status"], doc["pyth_freshness_ms"],
                    doc["pyth_vaa_verified"], doc["pyth_feed_count"],
                    doc["mutation_policy_bcs"], doc["updated_at_ms"],
                ),
            )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return con.total_changes - before


def read_framework_observations(bus_path: Path, *, limit: int = 512) -> list[dict[str, Any]]:
    """Read Rust rows through an independent RO/query_only SQLite connection."""
    if not bus_path.is_file():
        return []
    uri = bus_path.resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA query_only=ON")
        con.row_factory = sqlite3.Row
        rows = con.execute(
            """SELECT run_id, framework_id, target_slug, module_fn, defect_class,
                      reward_class, observed_delta, source_sha256, observed_at_ms
               FROM ipc_framework_observations
               ORDER BY observed_at_ms DESC, run_id DESC LIMIT ?""",
            (max(1, min(int(limit), 5000)),),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            delta = item["observed_delta"]
            if (
                item["reward_class"] not in VALID_REWARD_CLASSES
                or isinstance(delta, bool)
                or not isinstance(delta, (int, float))
                or not math.isfinite(float(delta))
                or float(delta) < 0.0
                or len(str(item["source_sha256"])) != 64
                or any(c not in "0123456789abcdefABCDEF" for c in str(item["source_sha256"]))
            ):
                raise ValueError(f"invalid framework observation: {item.get('run_id')}")
            item["observed_delta"] = float(delta)
            result.append(item)
        return result
    finally:
        con.close()


def _active_sql_mask(sql_text: str, *, line_comment: str = "--") -> str:
    """Mask comments and quoted content while preserving SQL character offsets."""
    chars = list(sql_text)
    index = 0
    length = len(sql_text)
    while index < length:
        char = sql_text[index]
        if line_comment and sql_text.startswith(line_comment, index):
            end = sql_text.find("\n", index + 2)
            end = length if end < 0 else end
            for position in range(index, end):
                chars[position] = " "
            index = end
            continue
        if sql_text.startswith("/*", index):
            closing = sql_text.find("*/", index + 2)
            end = length if closing < 0 else closing + 2
            for position in range(index, end):
                if chars[position] != "\n":
                    chars[position] = " "
            index = end
            continue
        if char in {"'", '"', chr(96)}:
            quote = char
            chars[index] = " "
            index += 1
            while index < length:
                if sql_text[index] == quote:
                    if index + 1 < length and sql_text[index + 1] == quote:
                        chars[index] = chars[index + 1] = " "
                        index += 2
                        continue
                    chars[index] = " "
                    index += 1
                    break
                if chars[index] != "\n":
                    chars[index] = " "
                index += 1
            continue
        index += 1
    return "".join(chars)


def _extract_create_table(sql_text: str, table: str) -> Optional[str]:
    """Return the active CREATE TABLE statement, ignoring comments/literals."""
    active_sql = _active_sql_mask(sql_text)
    marker = re.compile(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+" + re.escape(table) + r"\s*\(",
        re.IGNORECASE,
    )
    match = marker.search(active_sql)
    if match is None:
        return None
    start = match.start()
    depth = 0
    for index in range(active_sql.find("(", start), len(active_sql)):
        char = active_sql[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                end = index + 1
                semicolon = active_sql.find(";", end)
                return sql_text[start : semicolon if semicolon >= 0 else len(sql_text)].strip()
    return None


def _ddl_entries(create_stmt: str) -> list[str]:
    body = create_stmt[create_stmt.index("(") + 1 : create_stmt.rindex(")")]
    entries: list[str] = []
    start = 0
    depth = 0
    for index, char in enumerate(body):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            entries.append(body[start:index])
            start = index + 1
    entries.append(body[start:])
    return entries


def _normalized_table_constraints(create_stmt: str) -> list[str]:
    constraints: list[str] = []
    for raw_line in _ddl_entries(create_stmt):
        entry = " ".join(raw_line.strip().rstrip(",").split())
        if not entry:
            continue
        head = entry.split("(", 1)[0].split()[0].upper()
        if head in {"PRIMARY", "UNIQUE", "CHECK", "FOREIGN", "CONSTRAINT"}:
            constraints.append(entry.upper())
    return constraints


def _normalized_table_options(create_stmt: str) -> str:
    tail = create_stmt[create_stmt.rindex(")") + 1 :].strip().rstrip(";")
    return " ".join(tail.split()).upper()


def _sql_tokens(sql_text: str) -> list[str]:
    """Tokenize SQL while ignoring comments and quoted literals/identifiers."""
    tokens: list[str] = []
    index = 0
    length = len(sql_text)
    while index < length:
        char = sql_text[index]
        if char.isspace():
            index += 1
            continue
        if sql_text.startswith("--", index):
            newline = sql_text.find("\n", index + 2)
            index = length if newline < 0 else newline + 1
            continue
        if sql_text.startswith("/*", index):
            closing = sql_text.find("*/", index + 2)
            index = length if closing < 0 else closing + 2
            continue
        if char in {"'", '"', chr(96)}:
            quote = char
            index += 1
            while index < length:
                if sql_text[index] == quote:
                    if index + 1 < length and sql_text[index + 1] == quote:
                        index += 2
                        continue
                    index += 1
                    break
                index += 1
            continue
        if char.isalnum() or char == "_":
            start = index
            index += 1
            while index < length and (sql_text[index].isalnum() or sql_text[index] == "_"):
                index += 1
            tokens.append(sql_text[start:index].lower())
            continue
        tokens.append(char)
        index += 1
    return tokens


def _forbidden_schema_operations(sql_text: str) -> list[str]:
    tokens = _sql_tokens(sql_text)
    forbidden = set(FORBIDDEN_SCHEMA_OPERATIONS)
    return [
        f"{tokens[index].upper()} {tokens[index + 1].upper()}"
        for index in range(len(tokens) - 1)
        if tuple(tokens[index : index + 2]) in forbidden
    ]


def _normalized_column_definitions(create_stmt: str) -> list[str]:
    """Collapse one CREATE TABLE statement into comparable column definitions."""
    columns: list[str] = []
    for raw_line in _ddl_entries(create_stmt):
        entry = " ".join(raw_line.strip().rstrip(",").split())
        if not entry:
            continue
        head = entry.split("(", 1)[0].split()[0].upper()
        if head in {"PRIMARY", "UNIQUE", "CHECK", "FOREIGN", "CONSTRAINT"}:
            continue
        columns.append(entry)
    return columns


def _find_active_rust_schema_start(rust_text: str) -> int:
    """Find the active Rust schema declaration, ignoring commented copies."""
    masked = _active_sql_mask(rust_text, line_comment="//")
    match = re.search(r"SHADOW_IPC_BUS_SCHEMA_SQL\s*:\s*&str\s*=\s*r#", masked)
    return match.start() if match else -1


def verify_rust_control_contract(
    rust_source: str | Path | None = None, *, repo_root: str | Path | None = None
) -> dict[str, Any]:
    """Verify the shared bus tables column-for-column against the Rust source.

    This is the read-only parity check of the PKG-157/158 control contract:
    this bridge is the sole row writer of ipc_movy_control and a read-only
    consumer of ipc_framework_observations, while the Rust controller owns
    the reverse roles in rust_controller/src/storage_router/sqlite_bus.rs.
    The check only parses that schema constant; it never opens a database,
    executes a binary, resets state, or promotes acceptance.
    """
    root = (
        Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[2]
    )
    source_path = (
        Path(rust_source) if rust_source is not None else root / RUST_SQLITE_BUS_SOURCE
    )
    report: dict[str, Any] = {
        "schema_version": "pkg158.rust-control-contract-parity.v1",
        "rust_source": str(source_path),
        "tables": {},
        "ok": False,
        "database_resets": 0,
        "e3_count": 0,
        "full_loop_accepted": False,
    }
    try:
        rust_text = source_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        report["errors"] = [f"rust sqlite_bus source unreadable: {exc}"]
        return report
    schema_start = _find_active_rust_schema_start(rust_text)
    if schema_start < 0:
        report["errors"] = ["SHADOW_IPC_BUS_SCHEMA_SQL constant not found"]
        return report
    schema_sql_start = rust_text.find("r#\"", schema_start)
    if schema_sql_start < 0:
        report["errors"] = ["active Rust raw SQL string not found"]
        return report
    schema_end = rust_text.find(RUST_SCHEMA_CONST_END, schema_sql_start + 3)
    schema_sql = (
        rust_text[schema_sql_start + 3 : schema_end]
        if schema_end > 0
        else rust_text[schema_sql_start + 3 :]
    )
    errors: list[str] = []
    for table, python_ddl in CONTRACT_TABLES:
        rust_stmt = _extract_create_table(schema_sql, table)
        python_stmt = _extract_create_table(python_ddl, table)
        if rust_stmt is None or python_stmt is None:
            errors.append(f"{table}: CREATE TABLE IF NOT EXISTS statement missing")
            report["tables"][table] = {
                "columns_match": False,
                "column_count": 0,
                "python_columns": None,
                "rust_columns": None,
            }
            continue
        python_columns = _normalized_column_definitions(python_stmt)
        rust_columns = _normalized_column_definitions(rust_stmt)
        python_constraints = _normalized_table_constraints(python_stmt)
        rust_constraints = _normalized_table_constraints(rust_stmt)
        python_options = _normalized_table_options(python_stmt)
        rust_options = _normalized_table_options(rust_stmt)
        if python_columns != rust_columns:
            errors.append(f"{table}: Rust/Python DDL column drift")
        if python_constraints != rust_constraints:
            errors.append(f"{table}: Rust/Python table constraint drift")
        if python_options != rust_options:
            errors.append(f"{table}: Rust/Python table option drift")
        report["tables"][table] = {
            "columns_match": python_columns == rust_columns,
            "constraints_match": python_constraints == rust_constraints,
            "options_match": python_options == rust_options,
            "column_count": len(python_columns),
            "python_columns": python_columns,
            "rust_columns": rust_columns,
            "python_constraints": python_constraints,
            "rust_constraints": rust_constraints,
            "python_options": python_options,
            "rust_options": rust_options,
        }
    for operation in _forbidden_schema_operations(schema_sql):
        errors.append(f"rust bus schema contains forbidden operation: {operation}")
    report["errors"] = errors
    report["ok"] = not errors
    return report


def _selector_module_fn(selector: str) -> str:
    base = selector.strip()
    head, separator, suffix = base.rpartition("/")
    if separator and suffix.isdigit():
        base = head
    return base


def _matches_module_fn(selector: str, module_fn: str) -> bool:
    base = _selector_module_fn(selector)
    if base == module_fn or base.endswith("::" + module_fn):
        return True
    if "::" not in base and "::" in module_fn:
        return base == module_fn.rsplit("::", 1)[1]
    return False


def apply_observation_feedback(
    con: sqlite3.Connection, observations: Sequence[dict[str, Any]]
) -> dict[str, int]:
    """Use measured classes to reorder existing selectors, never to mint evidence."""
    scores: dict[tuple[str, str], float] = {}
    latest_observation_ms: dict[str, int] = {}
    for obs in observations:
        reward_class = str(obs["reward_class"])
        delta = float(obs["observed_delta"])
        if delta <= 0.0 or reward_class not in {"CLASS2_COVERAGE", "CLASS3_REFUTED"}:
            continue
        target = str(obs["target_slug"])
        module_fn = str(obs["module_fn"])
        key = (target, module_fn)
        signed = delta if reward_class == "CLASS2_COVERAGE" else -delta
        scores[key] = scores.get(key, 0.0) + signed
        latest_observation_ms[target] = max(
            latest_observation_ms.get(target, 0), int(obs["observed_at_ms"])
        )

    rows = con.execute(
        "SELECT target_name, privilege_fns_csv, include_functions_csv, updated_at_ms "
        "FROM ipc_movy_control ORDER BY target_name"
    ).fetchall()
    controls_reordered = 0
    observations_applied = 0
    con.execute("BEGIN IMMEDIATE")
    try:
        for target, privilege_csv, include_csv, updated_at_ms in rows:
            target_scores = {
                module_fn: score
                for (score_target, module_fn), score in scores.items()
                if score_target == target and math.isfinite(score) and score != 0.0
            }
            if not target_scores:
                continue
            changed = False
            new_columns: list[str] = []
            for csv_value in (str(privilege_csv), str(include_csv)):
                selectors = [part.strip() for part in csv_value.split(",") if part.strip()]
                matched = {
                    module_fn
                    for module_fn in target_scores
                    if any(_matches_module_fn(selector, module_fn) for selector in selectors)
                }
                observations_applied += len(matched)

                def rank(selector: str) -> float:
                    return sum(
                        score
                        for module_fn, score in target_scores.items()
                        if _matches_module_fn(selector, module_fn)
                    )

                reordered = sorted(selectors, key=rank, reverse=True)
                if reordered != selectors:
                    changed = True
                new_columns.append(",".join(reordered))
            if changed:
                # PKG161-CODERABBIT-TRIAGE (source generation): the feedback
                # reorder persists ONLY the selector columns.  updated_at_ms
                # is the SOURCE generation timestamp guarded by the upsert
                # (excluded.updated_at_ms > existing); bumping it to the
                # observation time made a later, genuinely newer source
                # generation with a smaller timestamp fail the guard and be
                # silently rejected.  The source generation stays untouched;
                # the reordering itself is visible in the CSV columns.
                con.execute(
                    """UPDATE ipc_movy_control
                       SET privilege_fns_csv=?, include_functions_csv=?
                       WHERE target_name=?""",
                    (
                        new_columns[0], new_columns[1],
                        target,
                    ),
                )
                controls_reordered += 1
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {
        "controls_reordered": controls_reordered,
        "observations_applied": observations_applied,
    }


def run_once(ipc_dir: Path, *, lock_path: Optional[Path] = None) -> dict[str, Any]:
    started = time.perf_counter()
    ipc_dir = ipc_dir.resolve()
    ipc_dir.mkdir(parents=True, exist_ok=True)
    bus_path = ipc_dir / BUS_FILENAME
    lock_path = lock_path or ipc_dir / LOCK_FILENAME
    with _writer_lock(lock_path):
        documents = load_control_documents(ipc_dir)
        con = sqlite3.connect(str(bus_path), timeout=5.0, isolation_level=None)
        try:
            _configure_rw(con)
            _ensure_schema(con)
            published = publish_control_documents(con, documents)
            observations = read_framework_observations(bus_path)
            effect = apply_observation_feedback(con, observations)
            control_count = int(
                con.execute("SELECT COUNT(*) FROM ipc_movy_control").fetchone()[0]
            )
        finally:
            con.close()
    status = (
        "EFFECT_APPLIED" if effect["controls_reordered"] > 0
        else "PUBLISHED" if published > 0
        else "READBACK" if control_count or observations
        else "IDLE"
    )
    return {
        "schema_version": "pkg157.control_channel_bridge.v1",
        "status": status,
        "bus_path": str(bus_path),
        "control_documents_read": len(documents),
        "control_rows_written": published,
        "control_rows_total": control_count,
        "observations_read": len(observations),
        **effect,
        "writer": {"ipc_movy_control": "python_bridge"},
        "reader": {"ipc_framework_observations": "python_bridge_read_only"},
        "rust_observation_writer_unchanged": True,
        "source_documents_mutated": 0,
        "database_resets": 0,
        "e2_evidence": "UNCHECKED",
        "e3_count": 0,
        "full_loop_accepted": False,
        "elapsed_secs": round(time.perf_counter() - started, 6),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ipc-dir", type=Path, default=None)
    parser.add_argument("--lock-path", type=Path, default=None)
    parser.add_argument(
        "--once", action="store_true",
        help="Execute exactly one bounded writer/reader/effect cycle (the only run mode).",
    )
    parser.add_argument(
        "--verify-rust-contract", action="store_true",
        help="Only verify Rust/Python bus schema parity; no database is opened.",
    )
    parser.add_argument(
        "--outbox-replay", action="store_true",
        help="PKG161: rebuild the persistent Event-Reset bandit state from the"
             " durable SSD outbox (recovery after a volatile /dev/shm bus loss;"
             " idempotent per assignment_id)",
    )
    parser.add_argument(
        "--process-observation-run-id", action="append", default=None,
        help="PKG-161: trigger the observation event chain for one framework run_id"
             " (repeatable). Explicit event trigger, no timer loop.",
    )
    parser.add_argument(
        "--observation-memory-dir", type=Path, default=None,
        help="Memory dir for the PKG-161 observation event graph stores.",
    )
    args = parser.parse_args(argv)
    if args.outbox_replay:
        if args.ipc_dir is None:
            parser.error("--ipc-dir is required with --outbox-replay")
        from edge_memory.sync_unified_multi_graph import (
            _pkg161_durable_outbox_path,
            _pkg161_durable_outbox_replay_rewards,
        )

        replay = _pkg161_durable_outbox_replay_rewards(
            _pkg161_durable_outbox_path(Path(args.ipc_dir)),
            Path(args.ipc_dir) / "persistent_bandit_state.json",
        )
        print(json.dumps({"status": "OUTBOX_REPLAY", **replay}, sort_keys=True, default=str),
              flush=True)
        return 0
    if args.process_observation_run_id:
        # PKG161-CODERABBIT-TRIAGE (ipc-dir guard): validate --ipc-dir BEFORE
        # the observation branch uses it; the generic requirement check below
        # ran only after this branch and a missing --ipc-dir crashed with a
        # raw TypeError (Path(None)) instead of the contract error message.
        if args.ipc_dir is None:
            parser.error("--ipc-dir is required with --process-observation-run-id")
        if args.observation_memory_dir is None:
            parser.error("--observation-memory-dir is required with --process-observation-run-id")
        from edge_memory.sync_unified_multi_graph import process_framework_observation_event

        bus = Path(args.ipc_dir) / BUS_FILENAME
        results = []
        ok = True
        for run_id in args.process_observation_run_id:
            res = process_framework_observation_event(
                bus, args.observation_memory_dir, ipc_dir=args.ipc_dir, run_id=run_id
            )
            ok = ok and bool(res.get("ok"))
            results.append(res)
        print(json.dumps({"status": "OBSERVATION_EVENTS_TRIGGERED", "ok": ok,
                          "results": results}, sort_keys=True, default=str), flush=True)
        return 0 if ok else 1
    if args.verify_rust_contract:
        parity = verify_rust_control_contract()
        print(json.dumps(parity, sort_keys=True), flush=True)
        return 0 if parity["ok"] else 3
    if args.ipc_dir is None:
        parser.error("--ipc-dir is required without --verify-rust-contract")
    try:
        result = run_once(args.ipc_dir, lock_path=args.lock_path)
    except WriterLockBusy as exc:
        print(json.dumps({
            "status": "WRITER_LOCK_BUSY", "error": str(exc),
            "e3_count": 0, "full_loop_accepted": False,
        }), flush=True)
        return 75
    except (OSError, sqlite3.Error, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({
            "status": "ERROR", "error_type": type(exc).__name__, "error": str(exc),
            "e3_count": 0, "full_loop_accepted": False,
        }), flush=True)
        return 1
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
