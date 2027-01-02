#!/usr/bin/env python3
"""PKG-157 single-writer SQLite control channel.

Ownership is deliberately split by table:
* this Python bridge is the only row writer for ipc_movy_control;
* the Rust controller is the only row writer for ipc_framework_observations;
* the focused cognitive exporter owns additive ipc_cognitive_control_receipts rows.

The bridge publishes real movy_control_<target>.json documents, reads Rust
observations through a separate read-only connection, and applies their measured
coverage/refutation signal by deterministically reordering existing Movy
selectors. A separate production mode translates only imported, generation- and
package-bound VM2 Leontief assignments into fresh selector rows with additive
provenance. It never creates evidence, rewards or priors, executes transactions,
resets a database, or writes the source control documents.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any, Iterator, Mapping, Optional, Sequence

BUS_FILENAME = "shadow_ipc_bus.sqlite3"
LOCK_FILENAME = ".shadow_control_channel_bridge.writer.lock"
# Additive cognitive metadata is outside the Rust-shared SQLite schema. The
# native scheduler and cognitive exporter use this same field set when they
# distinguish native retry identity from the preserved overlay.
COGNITIVE_OVERLAY_FIELDS = (
    "cognitive_bridge",
    "cognitive_receipt_id",
    "cognitive_source_generation",
    "cognitive_content_sha256",
    "content_sha256",
)
VALID_REWARD_CLASSES = {
    "CLASS2_COVERAGE",
    "CLASS3_REFUTED",
    "TIMEOUT",
    "ERROR",
    "UNPROVEN",
    "CALIBRATION_ONLY",
}
# ERSIN5-CONTROL-MATH-R2 (2): the fixed Rust reader bound for every
# per-target selector list (ipc_movy_control CSV columns).  The bridge
# enforces it on every input, merged and per-target construction path.
SELECTOR_LIMIT = 128
# ERSIN5-CONTROL-MATH-R2 (1): explicit tolerances for the feedback score
# zero test.  Measured observed deltas are >= 1e-2 in practice while float
# cancellation residue (e.g. 0.3 - 0.1 - 0.2) stays ~1e-16, so an absolute
# tolerance of 1e-12 separates them safely; math.isclose replaces the exact
# ``score != 0.0`` comparison.
FEEDBACK_SCORE_REL_TOL = 0.0
FEEDBACK_SCORE_ABS_TOL = 1e-12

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
CONTROL_ASSIGNMENT_PROVENANCE_DDL = """CREATE TABLE IF NOT EXISTS ipc_movy_control_assignment_provenance (
    target_name TEXT NOT NULL,
    generation_id TEXT NOT NULL,
    snapshot_sha256 TEXT NOT NULL,
    checkpoint_seq INTEGER NOT NULL,
    package_digest TEXT NOT NULL,
    evidence_package_digest TEXT NOT NULL,
    assignment_digest TEXT NOT NULL,
    assignment_ids_json TEXT NOT NULL,
    control_sha256 TEXT NOT NULL,
    selector_before_sha256 TEXT NOT NULL,
    selector_after_sha256 TEXT NOT NULL,
    updated_at_ms INTEGER NOT NULL,
    source_updated_at_ms INTEGER NOT NULL,
    PRIMARY KEY(target_name, generation_id, assignment_digest)
) STRICT"""
# Python-only receipt for a legitimate observation-feedback transition. The
# before/after full-control hashes and selector states let assignment replay
# distinguish this transition from selector, non-selector or timestamp tamper.
CONTROL_FEEDBACK_PROVENANCE_DDL = """CREATE TABLE IF NOT EXISTS ipc_movy_control_feedback_provenance (
    target_name TEXT NOT NULL,
    feedback_id TEXT NOT NULL,
    assignment_digest TEXT NOT NULL DEFAULT '',
    before_control_sha256 TEXT NOT NULL,
    after_control_sha256 TEXT NOT NULL,
    before_selectors_json TEXT NOT NULL,
    after_selectors_json TEXT NOT NULL,
    observation_sha256 TEXT NOT NULL,
    observed_at_ms INTEGER NOT NULL,
    source_updated_at_ms INTEGER NOT NULL,
    PRIMARY KEY(target_name, feedback_id)
) STRICT"""
# CR-CONTROL-SOURCE-R3: verifiable receipt for the one legitimate bus change
# run_once itself performs -- publishing a strictly newer source generation
# (S1 -> S2) over the current row.  The before/after full-row control hashes,
# selector CSVs and source timestamps let a later re-application of the SAME
# plan prove that the current bus row grew out of the saved assignment state
# through this bridge's own source publish; every unexplained row state
# (selector, non-selector or timestamp tamper) stays a fail-closed
# REPLAY_CONFLICT.
CONTROL_SOURCE_TRANSITION_PROVENANCE_DDL = """CREATE TABLE IF NOT EXISTS ipc_movy_control_source_transition_provenance (
    target_name TEXT NOT NULL,
    transition_id TEXT NOT NULL,
    from_control_sha256 TEXT NOT NULL,
    to_control_sha256 TEXT NOT NULL,
    from_selectors_json TEXT NOT NULL,
    to_selectors_json TEXT NOT NULL,
    from_updated_at_ms INTEGER NOT NULL,
    to_updated_at_ms INTEGER NOT NULL,
    PRIMARY KEY(target_name, transition_id)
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
        # The SQLite/Rust contract stores selectors as CSV.  Older JSON
        # documents sometimes grouped several Move functions in one string;
        # normalize that legacy representation before hashing/writing so the
        # readback has exactly the same selector list (and no false replay
        # conflict from a one-element vs. multi-element interpretation).
        for part in raw.split(","):
            item = part.strip()
            if not item or len(item) > 512 or any(c.isspace() for c in item):
                raise ValueError(f"{field} contains an invalid selector")
            if item not in result:
                result.append(item)
            if len(result) > SELECTOR_LIMIT:
                raise ValueError(f"{field} exceeds {SELECTOR_LIMIT} selectors")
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
        # Real VM1 documents (e.g. movy_control_suilend.json) report absent
        # Hermes telemetry as PYTH_TELEMETRY_MISSING with zero feeds and no
        # VAA. Map it only to the already contract-allowed UNAVAILABLE row
        # status, never to a verified state; unknown statuses stay fail-closed.
        "PYTH_TELEMETRY_MISSING": "UNAVAILABLE",
    }.get(raw_status, raw_status)
    onchain = raw_status in {"ONCHAIN_PYTH_PRICE_INFO", "ONCHAIN_CHECKPOINT_341905794"}
    if not onchain and status not in {
        "VERIFIED_149B",
        "STALE",
        "AUTH_REQUIRED_401",
        "UNAVAILABLE",
    }:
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
    if onchain:
        # Mirror the Rust on-chain guards: only a fully evidenced on-chain
        # price document may publish as VERIFIED_149B. Every guard below must
        # hold; any missing or unsatisfied guard downgrades the row to
        # UNAVAILABLE, never to a verified state, while unknown statuses stay
        # fail-closed in the check above.
        object_ids = (
            doc.get("onchain_object_id", telemetry.get("onchain_object_id")),
            doc.get("price_info_object_id", telemetry.get("price_info_object_id")),
        )
        price = doc.get("observed_price_usd", telemetry.get("observed_price_usd"))
        hermes_ready_only = doc.get(
            "hermes_ready_only", telemetry.get("hermes_ready_only")
        )
        guards_ok = (
            checkpoint >= 341905794
            and len(feed_ids) > 0
            and freshness > 0
            and any(isinstance(value, str) and value.strip() for value in object_ids)
            and isinstance(price, (int, float))
            and not isinstance(price, bool)
            and math.isfinite(price)
            and price > 0
            and hermes_ready_only in (False, 0)
        )
        status = "VERIFIED_149B" if guards_ok else "UNAVAILABLE"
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


def _ensure_assignment_provenance_schema(con: sqlite3.Connection) -> None:
    """Add the assignment source clock without rewriting legacy receipts.

    CREATE TABLE IF NOT EXISTS does not evolve an existing table.  The
    additive migration therefore runs explicitly before the replay write
    transaction, so a later REPLAY_CONFLICT cannot roll back the schema
    upgrade.  Legacy rows receive the unproven sentinel 0; in particular,
    applied_at_ms is never copied into the source clock.  New writers always
    supply the positively validated document source timestamp explicitly.
    """
    con.execute(CONTROL_ASSIGNMENT_PROVENANCE_DDL)
    columns = {
        str(row[1])
        for row in con.execute(
            "PRAGMA table_info(ipc_movy_control_assignment_provenance)"
        )
    }
    if "source_updated_at_ms" not in columns:
        con.execute(
            "ALTER TABLE ipc_movy_control_assignment_provenance"
            " ADD COLUMN source_updated_at_ms INTEGER NOT NULL DEFAULT 0"
        )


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


def _record_source_transition_receipt(
    con: sqlite3.Connection, *, existing: Sequence[Any], after: Sequence[Any],
) -> int:
    """Persist the receipt for one legitimate newer-source-generation publish.

    CR-CONTROL-SOURCE-R3: both receipt states are read back from the actual
    BUS rows inside the same write transaction (never from the input
    document), so the receipt is verifiable end to end: from_control_sha256
    pins the exact material the row had before the publish (the state an
    assignment or feedback receipt explains), to_control_sha256 pins the
    exact published source row, and transition_id is the sha256 of the full
    receipt material, so re-publishing the identical transition can never
    mint a second receipt row.
    """
    target = str(after[0])
    from_sha = _control_sha256(_control_material_from_row(existing))
    to_sha = _control_sha256(_control_material_from_row(after))
    from_selectors = [str(existing[3]), str(existing[4]), str(existing[5])]
    to_selectors = [str(after[3]), str(after[4]), str(after[5])]
    material = {
        "target": target,
        "from_control_sha256": from_sha,
        "to_control_sha256": to_sha,
        "from_selectors": from_selectors,
        "to_selectors": to_selectors,
        "from_updated_at_ms": int(existing[11]),
        "to_updated_at_ms": int(after[11]),
    }
    transition_id = hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    con.execute(CONTROL_SOURCE_TRANSITION_PROVENANCE_DDL)
    receipt = con.execute(
        """INSERT INTO ipc_movy_control_source_transition_provenance (
            target_name, transition_id, from_control_sha256, to_control_sha256,
            from_selectors_json, to_selectors_json, from_updated_at_ms, to_updated_at_ms
        ) VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(target_name, transition_id) DO NOTHING""",
        (
            target, transition_id, from_sha, to_sha,
            json.dumps(from_selectors, separators=(",", ":")),
            json.dumps(to_selectors, separators=(",", ":")),
            int(existing[11]), int(after[11]),
        ),
    )
    return max(0, int(receipt.rowcount))


def publish_control_documents(
    con: sqlite3.Connection, documents: Sequence[dict[str, Any]]
) -> int:
    """Upsert only newer source generations in one IMMEDIATE transaction.

    CR-CONTROL-SOURCE-R3: overwriting an existing row with a strictly newer
    source generation now also records an additive source-transition receipt
    (see _record_source_transition_receipt).  The count of written
    ipc_movy_control rows is accumulated per statement so the receipt writes
    never inflate it.
    """
    published = 0
    con.execute("BEGIN IMMEDIATE")
    try:
        _ensure_schema(con)
        for doc in documents:
            target = str(doc["target_name"])
            existing = con.execute(
                """SELECT target_name, checkpoint, package_digest, privilege_fns_csv,
                          include_modules_csv, include_functions_csv, pyth_status,
                          pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                          mutation_policy_bcs, updated_at_ms
                   FROM ipc_movy_control WHERE target_name=?""",
                (target,),
            ).fetchone()
            changes_before = con.total_changes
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
            if con.total_changes > changes_before:
                published += 1
                if existing is not None:
                    after = con.execute(
                        """SELECT target_name, checkpoint, package_digest, privilege_fns_csv,
                                  include_modules_csv, include_functions_csv, pyth_status,
                                  pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                                  mutation_policy_bcs, updated_at_ms
                           FROM ipc_movy_control WHERE target_name=?""",
                        (target,),
                    ).fetchone()
                    _record_source_transition_receipt(
                        con, existing=existing, after=after
                    )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return published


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


def _parse_rust_control_csv(raw: object) -> list[str]:
    """Apply main.rs::parse_ipc_control_csv without changing selector order."""
    values: list[str] = []
    candidates = 0
    for value in str(raw or "").split(","):
        item = value.strip()
        if not item:
            continue
        candidates += 1
        if candidates > 128:
            break
        if len(item) <= 512 and not any(char.isspace() for char in item) and item not in values:
            values.append(item)
    return values


def read_rust_compatible_control(
    bus_path: Path,
    target_name: str,
    expected_package_digest: Optional[str] = None,
    expected_checkpoint: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    """Read ``ipc_movy_control`` with the deployed Rust reader's binding.

    The optional unbound form is reserved for writer preflight; downstream
    consumers must supply both package digest and checkpoint.
    """
    path = Path(bus_path)
    if not path.is_file():
        return None
    unbound = expected_package_digest is None and expected_checkpoint is None
    if not target_name.strip() or (
        not unbound
        and (
            not expected_package_digest
            or not expected_package_digest.strip()
            or expected_checkpoint is None
            or expected_checkpoint <= 0
        )
    ):
        raise ValueError("control target binding requires target, package and checkpoint")
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA query_only=ON")
        con.row_factory = sqlite3.Row
        tables = {str(row[0]) for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "ipc_movy_control" not in tables:
            return None
        raw = con.execute(
            """SELECT target_name, checkpoint, package_digest, privilege_fns_csv,
                      include_modules_csv, include_functions_csv, pyth_status,
                      pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                      mutation_policy_bcs, updated_at_ms
               FROM ipc_movy_control WHERE target_name=? LIMIT 1""",
            (target_name,),
        ).fetchone()
        if raw is None:
            return None
        row = dict(raw)
        if (
            row["target_name"] != target_name
            or int(row["updated_at_ms"]) <= 0
            or (
                not unbound
                and (
                    str(row["package_digest"]).strip() != expected_package_digest.strip()
                    or int(row["checkpoint"]) != int(expected_checkpoint)
                )
            )
        ):
            raise ValueError("reject cross-target/stale control binding")
        row["privilege_functions"] = _parse_rust_control_csv(row.pop("privilege_fns_csv"))
        row["include_modules"] = _parse_rust_control_csv(row.pop("include_modules_csv"))
        row["include_functions"] = _parse_rust_control_csv(row.pop("include_functions_csv"))
        return row
    finally:
        con.close()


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


def _feedback_observation_digest(observations: Sequence[Mapping[str, Any]]) -> str:
    material = [dict(observation) for observation in observations]
    material.sort(key=lambda row: json.dumps(row, sort_keys=True, default=str))
    return hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()


def apply_observation_feedback(
    con: sqlite3.Connection, observations: Sequence[dict[str, Any]]
) -> dict[str, int]:
    """Use measured classes to reorder existing selectors, never to mint evidence."""
    scores: dict[tuple[str, str], float] = {}
    latest_observation_ms: dict[str, int] = {}
    target_observations: dict[str, list[Mapping[str, Any]]] = {}
    for obs in observations:
        target_observations.setdefault(str(obs["target_slug"]), []).append(obs)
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

    controls_reordered = 0
    observations_applied = 0
    feedback_receipts = 0
    con.execute("BEGIN IMMEDIATE")
    try:
        con.execute(CONTROL_FEEDBACK_PROVENANCE_DDL)
        assignment_provenance_exists = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ipc_movy_control_assignment_provenance'"
        ).fetchone() is not None
        rows = con.execute(
            """SELECT target_name, checkpoint, package_digest, privilege_fns_csv,
                      include_modules_csv, include_functions_csv, pyth_status,
                      pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                      mutation_policy_bcs, updated_at_ms
               FROM ipc_movy_control ORDER BY target_name"""
        ).fetchall()
        for row in rows:
            target, privilege_csv, include_csv, updated_at_ms = (
                row[0], row[3], row[5], row[11],
            )
            target_scores = {
                module_fn: score
                for (score_target, module_fn), score in scores.items()
                if score_target == target
                and math.isfinite(score)
                # ERSIN5-CONTROL-MATH-R2 (1): exact float equality against
                # 0.0 would mis-read cancellation residue as a real signal
                # and mint a spurious reorder; math.isclose with the explicit
                # module tolerances keeps only genuine signal.
                and not math.isclose(
                    score,
                    0.0,
                    rel_tol=FEEDBACK_SCORE_REL_TOL,
                    abs_tol=FEEDBACK_SCORE_ABS_TOL,
                )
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
                before_material = _control_material_from_row(row)
                after_material = dict(before_material)
                after_material["privilege_functions"] = _parse_rust_control_csv(new_columns[0])
                after_material["include_functions"] = _parse_rust_control_csv(new_columns[1])
                before_sha = _control_sha256(before_material)
                after_sha = _control_sha256(after_material)
                before_selectors = [str(privilege_csv), str(row[4]), str(include_csv)]
                after_selectors = [new_columns[0], str(row[4]), new_columns[1]]
                observation_sha = _feedback_observation_digest(target_observations.get(target, []))
                assignment_digest = ""
                if assignment_provenance_exists:
                    assignment = con.execute(
                        """SELECT assignment_digest
                           FROM ipc_movy_control_assignment_provenance
                           WHERE target_name=? AND control_sha256=?
                           ORDER BY updated_at_ms DESC LIMIT 1""",
                        (target, before_sha),
                    ).fetchone()
                    if assignment is not None:
                        assignment_digest = str(assignment[0])
                if not assignment_digest:
                    # A later feedback transition starts at the previous
                    # receipt's after-hash, not at the assignment hash. Carry
                    # the same assignment link only through an exact selector
                    # and source-timestamp match.
                    previous = con.execute(
                        """SELECT assignment_digest
                           FROM ipc_movy_control_feedback_provenance
                           WHERE target_name=? AND after_control_sha256=?
                             AND after_selectors_json=? AND source_updated_at_ms=?
                           ORDER BY observed_at_ms DESC LIMIT 1""",
                        (
                            target, before_sha,
                            json.dumps(before_selectors, separators=(",", ":")),
                            int(updated_at_ms),
                        ),
                    ).fetchone()
                    if previous is not None:
                        assignment_digest = str(previous[0])
                observed_at_ms = int(latest_observation_ms.get(target, 0))
                feedback_id = hashlib.sha256(
                    json.dumps({
                        "target": target, "before": before_sha, "after": after_sha,
                        "assignment_digest": assignment_digest,
                        "source_updated_at_ms": int(updated_at_ms),
                        "observations": observation_sha, "observed_at_ms": observed_at_ms,
                    }, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                con.execute(
                    """UPDATE ipc_movy_control
                       SET privilege_fns_csv=?, include_functions_csv=?
                       WHERE target_name=?""",
                    (
                        new_columns[0], new_columns[1],
                        target,
                    ),
                )
                receipt = con.execute(
                    """INSERT INTO ipc_movy_control_feedback_provenance (
                        target_name,feedback_id,assignment_digest,before_control_sha256,
                        after_control_sha256,before_selectors_json,after_selectors_json,
                        observation_sha256,observed_at_ms,source_updated_at_ms
                    ) VALUES (?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(target_name,feedback_id) DO NOTHING""",
                    (
                        target, feedback_id, assignment_digest, before_sha, after_sha,
                        json.dumps(before_selectors, separators=(",", ":")),
                        json.dumps(after_selectors, separators=(",", ":")),
                        observation_sha, observed_at_ms, int(updated_at_ms),
                    ),
                )
                feedback_receipts += max(0, int(receipt.rowcount))
                controls_reordered += 1
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {
        "controls_reordered": controls_reordered,
        "observations_applied": observations_applied,
        "feedback_receipts": feedback_receipts,
    }


def _parse_rust_control_csv(raw: object) -> list[str]:
    result: list[str] = []
    for value in str(raw or "").split(","):
        item = value.strip()
        if not item or len(item) > 512 or any(ch.isspace() for ch in item):
            continue
        if item not in result:
            result.append(item)
        if len(result) >= 128:
            break
    return result


def read_rust_compatible_control(
    bus_path: Path, target_name: str, expected_package_digest: Optional[str] = None,
    expected_checkpoint: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    """Python readback of main.rs::read_ipc_movy_control, including fail-closed binding."""
    path = Path(bus_path)
    if not path.is_file():
        return None
    unbound_readback = expected_package_digest is None and expected_checkpoint is None
    if not target_name.strip() or (
        not unbound_readback and (
            not expected_package_digest or not expected_package_digest.strip()
            or expected_checkpoint is None or expected_checkpoint <= 0
        )
    ):
        raise ValueError("control target binding requires target, package and checkpoint")
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA query_only=ON")
        con.row_factory = sqlite3.Row
        tables = {str(row[0]) for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "ipc_movy_control" not in tables:
            return None
        raw = con.execute(
            """SELECT target_name, checkpoint, package_digest, privilege_fns_csv,
                      include_modules_csv, include_functions_csv, pyth_status,
                      pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                      mutation_policy_bcs, updated_at_ms
               FROM ipc_movy_control WHERE target_name=? LIMIT 1""",
            (target_name,),
        ).fetchone()
        if raw is None:
            return None
        row = dict(raw)
        if (
            row["target_name"] != target_name
            or int(row["updated_at_ms"]) <= 0
            or (
                not unbound_readback and (
                    str(row["package_digest"]).strip() != expected_package_digest.strip()
                    or int(row["checkpoint"]) != int(expected_checkpoint)
                )
            )
        ):
            raise ValueError("reject cross-target/stale control binding")
        row["privilege_functions"] = _parse_rust_control_csv(row.pop("privilege_fns_csv"))
        row["include_modules"] = _parse_rust_control_csv(row.pop("include_modules_csv"))
        row["include_functions"] = _parse_rust_control_csv(row.pop("include_functions_csv"))
        return row
    finally:
        con.close()


def _normalized_control_target(value: object) -> str:
    return str(value or "").strip().lower().replace("-", "_")


def _normalized_assignment_target_key(value: object) -> str:
    """Normalize only the protocol alias; Move module/function stay exact."""
    parts = str(value or "").strip().split("::")
    if len(parts) < 3 or not all(parts):
        return ""
    return "::".join((_normalized_control_target(parts[0]), *parts[1:]))


def _control_sha256(document: Mapping[str, Any]) -> str:
    material = {
        key: value for key, value in document.items()
        if key not in {"source_path", "_assignment_control", "updated_at_ms"}
    }
    if isinstance(material.get("mutation_policy_bcs"), bytes):
        material["mutation_policy_bcs"] = material["mutation_policy_bcs"].hex()
    return hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()


def _control_material_from_row(row: Sequence[Any]) -> dict[str, Any]:
    """Convert the common ipc_movy_control projection to hash material.

    Keep exactly the same source-clock exclusion as _control_sha256().  The
    source timestamp is authenticated separately by source_updated_at_ms and
    the receipt chain; including it here makes every stable replay look like
    a different control row and causes a false REPLAY_CONFLICT.
    """
    return {
        "target_name": row[0],
        "checkpoint": int(row[1]),
        "package_digest": row[2],
        "privilege_functions": _parse_rust_control_csv(row[3]),
        "include_modules": _parse_rust_control_csv(row[4]),
        "include_functions": _parse_rust_control_csv(row[5]),
        "pyth_status": row[6],
        "pyth_freshness_ms": int(row[7]),
        "pyth_vaa_verified": int(row[8]),
        "pyth_feed_count": int(row[9]),
        "mutation_policy_bcs": row[10],
    }


def _control_row_matches_document(
    existing: Sequence[Any], document: Mapping[str, Any],
    desired_selectors: Sequence[str], source_updated_at_ms: int,
) -> bool:
    """Compare every BUS field, not only the three selector columns."""
    actual = (
        int(existing[1]), str(existing[2]), *list(existing[3:6]), existing[6],
        int(existing[7]), int(existing[8]), int(existing[9]), existing[10], int(existing[11]),
    )
    expected = (
        int(document["checkpoint"]), str(document["package_digest"]), *list(desired_selectors),
        document["pyth_status"], int(document["pyth_freshness_ms"]),
        int(document["pyth_vaa_verified"]), int(document["pyth_feed_count"]),
        document["mutation_policy_bcs"], int(source_updated_at_ms),
    )
    return actual == expected


def _matching_feedback_receipt(
    con: sqlite3.Connection, *, target: str, assignment_digest: str,
    assignment_control_sha: str, desired_selectors: Sequence[str],
    existing: Sequence[Any], current_control_sha: str,
) -> Optional[Sequence[Any]]:
    """Return a receipt chain proving assignment -> this exact feedback row."""
    if con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ipc_movy_control_feedback_provenance'"
    ).fetchone() is None:
        return None
    rows = con.execute(
        """SELECT before_control_sha256,after_control_sha256,
                  before_selectors_json,after_selectors_json
           FROM ipc_movy_control_feedback_provenance
           WHERE target_name=? AND assignment_digest=? AND source_updated_at_ms=?""",
        (target, assignment_digest, int(existing[11])),
    ).fetchall()
    current_selectors = list(existing[3:6])
    pending: list[tuple[str, list[str]]] = [(assignment_control_sha, list(desired_selectors))]
    visited: set[tuple[str, str]] = set()
    while pending:
        state_sha, state_selectors = pending.pop(0)
        state_key = (state_sha, json.dumps(state_selectors, separators=(",", ":")))
        if state_key in visited:
            continue
        visited.add(state_key)
        for row in rows:
            if str(row[0]) != state_sha:
                continue
            try:
                before = json.loads(row[2])
                after = json.loads(row[3])
            except (TypeError, json.JSONDecodeError):
                continue
            if before != state_selectors:
                continue
            if str(row[1]) == current_control_sha and after == current_selectors:
                return row
            pending.append((str(row[1]), after))
    return None


def _matching_source_transition_receipt(
    con: sqlite3.Connection, *, target: str, assignment_control_sha: str,
    assignment_source_updated_at_ms: int,
    existing: Sequence[Any], current_control_sha: str,
) -> Optional[Sequence[Any]]:
    """Return the receipt chain proving assignment -> this exact BUS row.

    CR-CONTROL-SOURCE-R3: the current row must BE the to-state of a recorded
    source-transition receipt (this bridge's own newer-source publish, with
    the exact selector CSVs and source timestamp); that receipt's from-state
    must trace back to the saved assignment control hash through zero or
    more recorded feedback receipts and further source-transition receipts.
    The walk visits only writer-recorded receipt edges, so any unexplained
    row state (selector, non-selector or timestamp tamper) finds no anchor
    and stays a strict REPLAY_CONFLICT.
    """
    if con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND"
        " name='ipc_movy_control_source_transition_provenance'"
    ).fetchone() is None:
        return None
    feedback_table = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND"
        " name='ipc_movy_control_feedback_provenance'"
    ).fetchone() is not None
    current_selectors_json = json.dumps(
        [str(existing[3]), str(existing[4]), str(existing[5])],
        separators=(",", ":"),
    )
    anchors = con.execute(
        """SELECT transition_id, from_control_sha256, from_selectors_json,
                  from_updated_at_ms
           FROM ipc_movy_control_source_transition_provenance
           WHERE target_name=? AND to_control_sha256=?
             AND to_selectors_json=? AND to_updated_at_ms=?""",
        (target, str(current_control_sha), current_selectors_json, int(existing[11])),
    ).fetchall()
    for anchor in anchors:
        pending: list[tuple[str, str, int]] = [
            (str(anchor[1]), str(anchor[2]), int(anchor[3]))
        ]
        visited: set[tuple[str, str, int]] = set()
        while pending:
            if len(visited) > 512:
                break
            state_sha, state_selectors_json, state_ts = pending.pop()
            # The control hash alone does not authenticate the separate
            # receipt timestamp column.  Return the assignment anchor only
            # when BOTH values match.  A matching hash at another recorded
            # source time is not terminal: it may still have an exact recorded
            # predecessor chain back to H@assignment_source_updated_at_ms.
            if (
                state_sha == assignment_control_sha
                and state_ts == int(assignment_source_updated_at_ms)
            ):
                return anchor
            state = (state_sha, state_selectors_json, state_ts)
            if state in visited:
                continue
            visited.add(state)
            for row in con.execute(
                """SELECT from_control_sha256, from_selectors_json, from_updated_at_ms
                   FROM ipc_movy_control_source_transition_provenance
                   WHERE target_name=? AND to_control_sha256=?
                     AND to_selectors_json=? AND to_updated_at_ms=?""",
                (target, state_sha, state_selectors_json, state_ts),
            ).fetchall():
                pending.append((str(row[0]), str(row[1]), int(row[2])))
            if feedback_table:
                for row in con.execute(
                    """SELECT before_control_sha256, before_selectors_json,
                              source_updated_at_ms
                       FROM ipc_movy_control_feedback_provenance
                       WHERE target_name=? AND after_control_sha256=?
                         AND after_selectors_json=? AND source_updated_at_ms=?""",
                    (target, state_sha, state_selectors_json, state_ts),
                ).fetchall():
                    pending.append((str(row[0]), str(row[1]), int(row[2])))
    return None


def build_assignment_control_documents(
    ipc_dir: Path, assignments: Sequence[Mapping[str, Any]],
    canonical_rows: Sequence[Mapping[str, Any]], generation: Mapping[str, Any],
    evidence_package_digest: str, *, now_ms: int,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Translate only canonical, rank-ordered VM2 assignments into selector changes."""
    if isinstance(now_ms, bool) or not isinstance(now_ms, int) or now_ms <= 0:
        raise ValueError("assignment control timestamp must be positive")
    checkpoint = int(generation["checkpoint_seq"])
    canonical_by_key: dict[str, list[Mapping[str, Any]]] = {}
    for row in canonical_rows:
        target_key = _normalized_assignment_target_key(row.get("target_key"))
        if target_key:
            canonical_by_key.setdefault(target_key, []).append(row)
    canonical_packages = {
        str(row.get("move_package_digest") or "").strip() for row in canonical_rows
    }
    documents: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    ordered_assignments = sorted(assignments, key=lambda row: (int(row["rank"]), str(row["target_key"])))
    for base in load_control_documents(Path(ipc_dir)):
        target = str(base["target_name"])
        if int(base["checkpoint"]) != checkpoint or str(base["package_digest"]) not in canonical_packages:
            skipped.append({"target_name": target, "status": "PACKAGE_OR_CHECKPOINT_MISMATCH"})
            continue
        applied: list[Mapping[str, Any]] = []
        selectors: list[str] = []
        for assignment in ordered_assignments:
            raw_target_key = str(assignment.get("target_key") or "")
            alias_candidates = [
                row for row in canonical_by_key.get(
                    _normalized_assignment_target_key(assignment.get("target_key")), []
                )
                if int(row["checkpoint_seq"]) == checkpoint
                and str(row["move_package_digest"]).strip() == str(base["package_digest"])
                and _normalized_control_target(
                    row.get("doc_package_key") or row.get("protocol_slug")
                ) == _normalized_control_target(target)
            ]
            # Prefer the old exact-key match. An alias-only collision with
            # different Move functions remains ambiguous and fail-closed.
            exact_candidates = [
                row for row in alias_candidates
                if str(row.get("target_key") or "") == raw_target_key
            ]
            candidates = exact_candidates or alias_candidates
            module_functions = {str(row.get("module_fn") or "").strip() for row in candidates}
            if len(module_functions) != 1:
                continue
            selector = _selectors([module_functions.pop()], "assignment module_fn")[0]
            if selector not in selectors:
                # ERSIN5-CONTROL-MATH-R2 (2): bound the per-target selector
                # list construction.  The plan's own distinct selectors may
                # never exceed the fixed Rust read bound, so an oversized
                # plan fails closed HERE instead of accumulating an
                # unbounded per-target list that only the merged-list
                # validation below would reject (same fail-closed contract,
                # bounded construction).
                if len(selectors) >= SELECTOR_LIMIT:
                    raise ValueError(
                        f"assignment selectors for target {target} exceeds"
                        f" {SELECTOR_LIMIT} selectors"
                    )
                selectors.append(selector)
                applied.append(assignment)
        if not applied:
            skipped.append({"target_name": target, "status": "NO_CANONICAL_ASSIGNMENT"})
            continue

        def ordered(existing: Sequence[str]) -> list[str]:
            return selectors + [item for item in existing if item not in selectors]

        # Validate the merged lists, not just each input list. Rust reads at
        # most 128 selectors; silently storing a larger merged list would make
        # the bus and its replay readback disagree.
        privilege = _selectors(
            ordered(base["privilege_functions"]), "assignment privilege_functions"
        )
        include = _selectors(
            ordered(base["include_functions"]), "assignment include_functions"
        )
        # Do not skip against legacy JSON here. The BUS may be absent or may
        # contain a different order; publish_assignment_controls performs the
        # only selector-effect/no-op decision against that current BUS row.
        assignment_digest = hashlib.sha256(
            json.dumps(applied, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()
        document = dict(base)
        document["privilege_functions"] = privilege
        document["include_functions"] = include
        # ipc_movy_control.updated_at_ms is the SOURCE generation timestamp.
        # Assignment application time belongs only to Python provenance; using
        # it as the bus timestamp would reject a later source generation whose
        # source timestamp is still smaller than the assignment wall clock.
        document["updated_at_ms"] = int(base["updated_at_ms"])
        document["_assignment_control"] = {
            "generation_id": str(generation["generation_id"]),
            "snapshot_sha256": str(generation["snapshot_sha256"]),
            "checkpoint_seq": checkpoint,
            "evidence_package_digest": str(evidence_package_digest),
            "assignment_digest": assignment_digest,
            "assignment_ids": sorted(str(row["assignment_id"]) for row in applied),
            "applied_at_ms": now_ms,
            "selector_before_sha256": hashlib.sha256(
                json.dumps({
                    "privilege": base["privilege_functions"],
                    "include": base["include_functions"],
                }, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
        }
        documents.append(document)
    return documents, skipped


def publish_assignment_controls(
    con: sqlite3.Connection, documents: Sequence[Mapping[str, Any]],
    *, plan_bindings: Optional[Sequence[Mapping[str, Any]]] = None,
) -> dict[str, Any]:
    """Insert/update fresh controls; identical replay and conflicts never overwrite."""
    inserted = updated = duplicates = selector_changes = 0
    stale_applications = feedback_reapplications = 0
    source_transition_reapplications = 0
    written_targets: list[str] = []
    skipped_targets: list[str] = []
    _ensure_assignment_provenance_schema(con)
    con.execute("BEGIN IMMEDIATE")
    try:
        _ensure_schema(con)
        if plan_bindings is not None and not _assignment_plan_is_current(con, plan_bindings):
            con.rollback()
            return {
                "status": "STALE_PLAN", "stale_plan": True,
                "control_rows_inserted": 0, "control_rows_updated": 0,
                "control_rows_written": 0, "duplicates": 0, "selector_changes": 0,
                "written_targets": [],
                "skipped_targets": [str(document["target_name"]) for document in documents],
                "stale_applications": 0, "feedback_reapplications": 0,
                "source_transition_reapplications": 0,
            }
        for document in documents:
            target = str(document["target_name"])
            provenance = document["_assignment_control"]
            source_updated_at_ms = _positive_int(document["updated_at_ms"], "updated_at_ms")
            applied_at_ms = _positive_int(
                provenance.get("applied_at_ms", document["updated_at_ms"]),
                "assignment applied_at_ms",
            )
            # Enforce the Rust bound again at the write boundary. This also
            # protects callers that construct assignment documents directly.
            document = dict(document)
            document["privilege_functions"] = _selectors(
                document["privilege_functions"], "assignment privilege_functions"
            )
            document["include_modules"] = _selectors(
                document["include_modules"], "assignment include_modules"
            )
            document["include_functions"] = _selectors(
                document["include_functions"], "assignment include_functions"
            )
            desired_selectors = [
                ",".join(document["privilege_functions"]),
                ",".join(document["include_modules"]),
                ",".join(document["include_functions"]),
            ]
            control_sha = _control_sha256(document)
            after_sha = hashlib.sha256(
                json.dumps({
                    "privilege": document["privilege_functions"],
                    "include": document["include_functions"],
                }, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            existing = con.execute(
                """SELECT target_name, checkpoint, package_digest, privilege_fns_csv,
                          include_modules_csv, include_functions_csv, pyth_status,
                          pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                          mutation_policy_bcs, updated_at_ms
                   FROM ipc_movy_control WHERE target_name=?""",
                (target,),
            ).fetchone()
            selectors_match = existing is not None and list(existing[3:6]) == desired_selectors
            row_match = existing is not None and _control_row_matches_document(
                existing, document, desired_selectors, source_updated_at_ms,
            )
            before_sha = (
                hashlib.sha256(
                    str((existing[3], existing[5])).encode("utf-8")
                ).hexdigest()
                if existing is not None else str(provenance["selector_before_sha256"])
            )
            provenance_values = (
                target, provenance["generation_id"], provenance["snapshot_sha256"],
                int(provenance["checkpoint_seq"]), str(document["package_digest"]),
                provenance["evidence_package_digest"], provenance["assignment_digest"],
                json.dumps(provenance["assignment_ids"], sort_keys=True, separators=(",", ":")),
                control_sha, before_sha, after_sha, applied_at_ms, source_updated_at_ms,
            )
            saved = con.execute(
                """SELECT target_name,generation_id,snapshot_sha256,checkpoint_seq,
                          package_digest,evidence_package_digest,assignment_digest,
                          assignment_ids_json,control_sha256,selector_before_sha256,
                          selector_after_sha256,updated_at_ms,source_updated_at_ms
                   FROM ipc_movy_control_assignment_provenance
                   WHERE target_name=? AND generation_id=? AND assignment_digest=?""",
                (target, provenance["generation_id"], provenance["assignment_digest"]),
            ).fetchone()
            feedback_reapply = False
            source_transition_reapply = False
            if saved is not None:
                current_sha = (
                    _control_sha256(_control_material_from_row(existing))
                    if existing is not None else None
                )
                expected_source_ms = (
                    source_updated_at_ms
                    if "applied_at_ms" in provenance else int(saved[11])
                )
                saved_source_ms = int(saved[12])
                source_time_unproven = saved_source_ms <= 0
                timestamp_matches = (
                    existing is not None and int(existing[11]) == expected_source_ms
                )
                stable_replay = (
                    list(saved)[:9] == list(provenance_values)[:9]
                    and saved[10] == provenance_values[10]
                )
                # A migrated row with source time 0 has no authenticated
                # assignment source clock.  It must not become a duplicate or
                # receipt-based replay merely because its other columns match.
                # Below, only a strictly newer source document over the exact
                # saved assignment row can perform a fresh, repairing apply.
                if (
                    not source_time_unproven and stable_replay
                    and existing is not None and selectors_match
                    and current_sha == saved[8] and timestamp_matches
                    and saved_source_ms == expected_source_ms
                ):
                    duplicates += 1
                    continue
                # A changed selector row is accepted only when an additive
                # feedback receipt proves the exact assignment -> feedback
                # transition, including all non-selector fields and the
                # source timestamp. Every other mismatch remains tamper.
                feedback_receipt = (
                    _matching_feedback_receipt(
                        con, target=target, assignment_digest=str(saved[6]),
                        assignment_control_sha=str(saved[8]),
                        desired_selectors=desired_selectors,
                        existing=existing, current_control_sha=str(current_sha),
                    )
                    if (
                        not source_time_unproven and stable_replay
                        and timestamp_matches and existing is not None
                    )
                    else None
                )
                if feedback_receipt is None:
                    # ERSIN5-CONTROL-MATH-R2 (3): a strictly NEWER source
                    # document with the SAME plan (identical assignment
                    # identity incl. assignment_ids) is a legitimate
                    # re-application on a new source generation, never
                    # tamper: the source material (telemetry, mutation
                    # policy, source selector order, source timestamp) may
                    # change while the plan stays the same.  The current bus
                    # state must still be explainable -- either exactly the
                    # saved assignment state or an additive feedback receipt
                    # chain -- so a tampered bus row (e.g. a rewritten source
                    # timestamp without a receipt) stays a fail-closed
                    # REPLAY_CONFLICT, and so does every same/older source
                    # timestamp with divergent material -- except the one
                    # legitimate S1 -> S2 source switch proven by the
                    # CR-CONTROL-SOURCE-R3 receipt handled right below.
                    newer_source_generation = (
                        existing is not None
                        and int(existing[11]) < source_updated_at_ms
                        and list(saved)[:8] == list(provenance_values)[:8]
                        and (
                            current_sha == str(saved[8])
                            or (
                                not source_time_unproven
                                and _matching_feedback_receipt(
                                    con,
                                    target=target,
                                    assignment_digest=str(saved[6]),
                                    assignment_control_sha=str(saved[8]),
                                    desired_selectors=desired_selectors,
                                    existing=existing,
                                    current_control_sha=str(current_sha),
                                )
                                is not None
                            )
                        )
                    )
                    if not newer_source_generation:
                        # CR-CONTROL-SOURCE-R3: run_once may legitimately
                        # publish a newer source generation (S1 -> S2) over
                        # the row this assignment produced while the
                        # assignment provenance still records the S1 control
                        # hash.  Re-applying the SAME plan is accepted only
                        # on exactly that published source generation and
                        # only when a recorded source-transition receipt
                        # proves the current BUS row is the receipt's
                        # to-state and its from-state traces back to the
                        # saved assignment state through recorded receipts
                        # (feedback may precede the publish).  Every other
                        # state -- selector, non-selector or timestamp
                        # tamper, a different plan, or a source the bus
                        # never published -- stays the strict
                        # REPLAY_CONFLICT.
                        source_transition_receipt = (
                            _matching_source_transition_receipt(
                                con,
                                target=target,
                                assignment_control_sha=str(saved[8]),
                                assignment_source_updated_at_ms=int(saved[12]),
                                existing=existing,
                                current_control_sha=str(current_sha),
                            )
                            if (
                                not source_time_unproven
                                and existing is not None
                                and list(saved)[:8] == list(provenance_values)[:8]
                                and int(existing[11]) == source_updated_at_ms
                            )
                            else None
                        )
                        if source_transition_receipt is None:
                            raise ValueError(
                                f"REPLAY_CONFLICT: assignment control replay for {target}"
                            )
                        source_transition_reapply = True
                if applied_at_ms <= int(saved[11]):
                    # A late worker clock must not undo legitimate feedback;
                    # skip only this stale application, not the whole batch.
                    stale_applications += 1
                    skipped_targets.append(target)
                    continue
                feedback_reapply = True
            if existing is not None:
                existing_source_ms = int(existing[11])
                if "applied_at_ms" not in provenance and existing_source_ms >= source_updated_at_ms:
                    # Legacy assignment documents used updated_at_ms as their
                    # application clock; retain their equal/stale fence.
                    stale_applications += 1
                    skipped_targets.append(target)
                    continue
                if existing_source_ms > source_updated_at_ms:
                    stale_applications += 1
                    skipped_targets.append(target)
                    continue
                if existing_source_ms == source_updated_at_ms:
                    # The bus timestamp no longer records assignment wall
                    # time. Fence an older/equal application against the
                    # latest provenance row instead of weakening replay
                    # timestamp hardening.
                    latest_application = con.execute(
                        """SELECT updated_at_ms
                           FROM ipc_movy_control_assignment_provenance
                           WHERE target_name=? ORDER BY updated_at_ms DESC LIMIT 1""",
                        (target,),
                    ).fetchone()
                    if (
                        latest_application is not None
                        and applied_at_ms <= int(latest_application[0])
                    ):
                        stale_applications += 1
                        skipped_targets.append(target)
                        continue
            if row_match:
                # Only a byte-identical full BUS row is a no-op. Equal
                # selectors with a new checkpoint/package/source timestamp or
                # telemetry/mutation policy still require the SQL update.
                skipped_targets.append(target)
                continue
            con.execute(
                """INSERT INTO ipc_movy_control (
                    target_name, checkpoint, package_digest, privilege_fns_csv,
                    include_modules_csv, include_functions_csv, pyth_status,
                    pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                    mutation_policy_bcs, updated_at_ms
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(target_name) DO UPDATE SET
                    checkpoint=excluded.checkpoint, package_digest=excluded.package_digest,
                    privilege_fns_csv=excluded.privilege_fns_csv,
                    include_modules_csv=excluded.include_modules_csv,
                    include_functions_csv=excluded.include_functions_csv,
                    pyth_status=excluded.pyth_status,
                    pyth_freshness_ms=excluded.pyth_freshness_ms,
                    pyth_vaa_verified=excluded.pyth_vaa_verified,
                    pyth_feed_count=excluded.pyth_feed_count,
                    mutation_policy_bcs=excluded.mutation_policy_bcs,
                    updated_at_ms=excluded.updated_at_ms
                WHERE excluded.updated_at_ms >= ipc_movy_control.updated_at_ms""",
                (
                    target, int(document["checkpoint"]), str(document["package_digest"]),
                    ",".join(document["privilege_functions"]),
                    ",".join(document["include_modules"]),
                    ",".join(document["include_functions"]),
                    document["pyth_status"], int(document["pyth_freshness_ms"]),
                    int(document["pyth_vaa_verified"]), int(document["pyth_feed_count"]),
                    document["mutation_policy_bcs"], int(document["updated_at_ms"]),
                ),
            )
            readback = con.execute(
                "SELECT privilege_fns_csv,include_functions_csv,updated_at_ms FROM ipc_movy_control WHERE target_name=?",
                (target,),
            ).fetchone()
            expected_readback = (
                ",".join(document["privilege_functions"]),
                ",".join(document["include_functions"]), int(document["updated_at_ms"]),
            )
            if readback != expected_readback:
                raise ValueError(f"assignment control readback mismatch for {target}")
            if feedback_reapply:
                con.execute(
                    """UPDATE ipc_movy_control_assignment_provenance
                       SET control_sha256=?, selector_before_sha256=?,
                           selector_after_sha256=?, updated_at_ms=?,
                           source_updated_at_ms=?
                       WHERE target_name=? AND generation_id=? AND assignment_digest=?""",
                    (
                        control_sha, before_sha, after_sha, applied_at_ms,
                        source_updated_at_ms,
                        target, provenance["generation_id"], provenance["assignment_digest"],
                    ),
                )
                if source_transition_reapply:
                    # CR-CONTROL-SOURCE-R3: this re-application was accepted
                    # through the source-transition receipt, not a feedback
                    # receipt; report it under its own honest counter.
                    source_transition_reapplications += 1
                else:
                    feedback_reapplications += 1
            else:
                con.execute(
                    """INSERT INTO ipc_movy_control_assignment_provenance (
                        target_name,generation_id,snapshot_sha256,checkpoint_seq,package_digest,
                        evidence_package_digest,assignment_digest,assignment_ids_json,control_sha256,
                        selector_before_sha256,selector_after_sha256,updated_at_ms,
                        source_updated_at_ms
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    provenance_values,
                )
            inserted += int(existing is None)
            updated += int(existing is not None)
            # Provenance or source-time maintenance is not a reader-visible
            # selector effect when the existing BUS row already has these
            # selectors, regardless of what the legacy JSON says.
            selector_changes += int(not selectors_match)
            written_targets.append(target)
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {
        "control_rows_inserted": inserted, "control_rows_updated": updated,
        "control_rows_written": inserted + updated, "duplicates": duplicates,
        "selector_changes": selector_changes, "written_targets": written_targets,
        "skipped_targets": skipped_targets,
        "stale_plan": False,
        "stale_applications": stale_applications,
        "feedback_reapplications": feedback_reapplications,
        "source_transition_reapplications": source_transition_reapplications,
    }


def _assignment_plan_snapshot(bus_path: Path) -> dict[str, dict[str, Any]]:
    """Read only assignment IDs and plan versions in one RO snapshot."""
    path = Path(bus_path)
    if not path.is_file():
        return {}
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN DEFERRED")
        tables = {str(row[0]) for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "cross_node_leontief_assignments" not in tables:
            return {}
        grouped: dict[str, list[str]] = {}
        for assignment_id, source_generation in con.execute(
            "SELECT assignment_id,source_generation_id FROM cross_node_leontief_assignments"
        ):
            grouped.setdefault(str(source_generation), []).append(str(assignment_id))
        states: dict[str, int] = {}
        if "cross_node_assignment_plan_state" in tables:
            states = {
                str(row[0]): int(row[1])
                for row in con.execute(
                    "SELECT source_generation_id,source_write_seq FROM cross_node_assignment_plan_state"
                )
            }
        return {
            generation: {
                "source_generation_id": generation,
                "assignment_ids": sorted(ids),
                "source_write_seq": states.get(generation),
                "plan_state_present": generation in states,
            }
            for generation, ids in grouped.items()
        }
    finally:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        con.close()


def _assignment_plan_bindings(
    snapshot: Mapping[str, Mapping[str, Any]], assignments: Sequence[Mapping[str, Any]],
) -> Optional[list[dict[str, Any]]]:
    actual: dict[str, list[Mapping[str, Any]]] = {}
    for row in assignments:
        actual.setdefault(str(row.get("source_generation_id") or ""), []).append(row)
    if not actual or any(not generation for generation in actual):
        return None
    bindings: list[dict[str, Any]] = []
    for generation, rows in actual.items():
        expected = snapshot.get(generation)
        if expected is None:
            return None
        actual_ids = sorted(str(row["assignment_id"]) for row in rows)
        if actual_ids != list(expected["assignment_ids"]):
            return None
        row_seqs = {
            int(row["source_write_seq"]) for row in rows
            if row.get("source_write_seq") is not None
        }
        expected_seq = expected.get("source_write_seq")
        if row_seqs and (expected_seq is None or row_seqs != {int(expected_seq)}):
            return None
        bindings.append(dict(expected))
    return bindings


def _assignment_plan_is_current(
    con: sqlite3.Connection, bindings: Sequence[Mapping[str, Any]],
) -> bool:
    """Recheck the pre-lock plan identity inside the write transaction."""
    tables = {str(row[0]) for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "cross_node_leontief_assignments" not in tables:
        return False
    for binding in bindings:
        generation = str(binding["source_generation_id"])
        current_ids = sorted(
            str(row[0]) for row in con.execute(
                "SELECT assignment_id FROM cross_node_leontief_assignments WHERE source_generation_id=?",
                (generation,),
            )
        )
        if current_ids != list(binding["assignment_ids"]):
            return False
        state = None
        if "cross_node_assignment_plan_state" in tables:
            state = con.execute(
                "SELECT source_write_seq FROM cross_node_assignment_plan_state WHERE source_generation_id=?",
                (generation,),
            ).fetchone()
        if bool(binding.get("plan_state_present")) != (state is not None):
            return False
        expected_seq = binding.get("source_write_seq")
        if state is not None and (expected_seq is None or int(state[0]) != int(expected_seq)):
            return False
    return True


def _read_assignment_lane_legacy(
    bus_path: Path, *, generation: Mapping[str, Any], package_digest: str,
    max_age_seconds: float | None = None,
) -> dict[str, Any]:
    """Assignment-only RO compatibility for readers predating lane_allowlist."""
    from scripts.ops import sync_jetson_leontief_cross_node as sync

    path = Path(bus_path)
    if not path.is_file():
        return {
            "status": "MISSING_BUS", "bus_path": str(path), "observations": [],
            "effect_receipts": [], "assignments": [],
        }
    expected = sync._generation_identity(generation)
    package = sync._package_binding(package_digest)
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN DEFERRED")
        con.row_factory = sqlite3.Row
        tables = {str(row[0]) for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        provenance: dict[str, dict[str, Any]] = {}
        if "cross_node_evidence_provenance" in tables:
            for row in con.execute(
                """SELECT run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest
                   FROM cross_node_evidence_provenance WHERE lane='assignments'"""
            ):
                provenance[str(row[0])] = {
                    "generation_id": row[1], "snapshot_sha256": row[2],
                    "checkpoint_seq": row[3], "package_digest": row[4],
                }
        result: dict[str, Any] = {
            "status": "OK", "bus_path": str(path), "observations": [],
            "effect_receipts": [], "assignments": [], "provenance_rows": len(provenance),
        }
        # Keep the compatibility reader on the same generation contract as
        # read_cross_node_bus: an exact generation/package revocation always
        # wins, and an expiry request requires a confirmed, fresh heartbeat.
        state = sync._generation_state_row(con, expected, package)
        if state is not None and state.get("revoked_at_ms") is not None:
            result.update({
                "status": "GENERATION_REVOKED", "generation": dict(expected),
                "revoked_at_ms": state["revoked_at_ms"],
                "revoke_reason": state.get("revoke_reason"),
                "observation_count": 0, "receipt_count": 0,
                "assignment_count": 0, "reader_effect": False,
            })
            return result
        if max_age_seconds is not None:
            if (
                isinstance(max_age_seconds, bool)
                or not isinstance(max_age_seconds, (int, float))
                or not math.isfinite(float(max_age_seconds))
                or float(max_age_seconds) < 0.0
            ):
                raise ValueError("max_age_seconds must be a finite non-negative number")
            if state is None or sync._cross_node_generation_expired(
                state.get("last_confirmed_at_ms"), float(max_age_seconds)
            ):
                result.update({
                    "status": "GENERATION_EXPIRED", "generation": dict(expected),
                    "last_confirmed_at_ms": (state or {}).get("last_confirmed_at_ms"),
                    "observation_count": 0, "receipt_count": 0,
                    "assignment_count": 0, "reader_effect": False,
                })
                return result
        if state is not None:
            result["generation_state"] = {
                "first_seen_at_ms": state["first_seen_at_ms"],
                "last_confirmed_at_ms": state["last_confirmed_at_ms"],
                "revoked": False,
            }
        if "cross_node_leontief_assignments" not in tables:
            result["missing_tables"] = ["cross_node_leontief_assignments"]
        else:
            for raw in con.execute(
                """SELECT assignment_id,source_generation_id,rank,step,target_key,is_exploration,channel
                   FROM cross_node_leontief_assignments ORDER BY rank,assignment_id"""
            ):
                row = dict(raw)
                bound = provenance.get(str(row["assignment_id"]))
                if bound is None:
                    continue
                for key in ("generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"):
                    row[key] = bound[key]
                if sync._row_binding_status(row, "assignments", expected, package) is not None:
                    continue
                if str(row.get("package_digest") or "").strip() != package:
                    continue
                try:
                    sync._validate_assignment_row(row)
                except sync._LaneValidationError:
                    continue
                result["assignments"].append(row)
        result["observation_count"] = 0
        result["receipt_count"] = 0
        result["assignment_count"] = len(result["assignments"])
        result["reader_effect"] = bool(result["assignment_count"])
        return result
    finally:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        con.close()


def _read_assignment_lane(
    reader: Any, bus_path: Path, *, generation: Mapping[str, Any], package_digest: str,
) -> dict[str, Any]:
    try:
        return reader(
            bus_path, generation=generation, package_digest=package_digest,
            lane_allowlist=("assignments",),
        )
    except TypeError as exc:
        if "lane_allowlist" not in str(exc):
            raise
    return _read_assignment_lane_legacy(
        bus_path, generation=generation, package_digest=package_digest,
    )


def _resolve_assignment_inputs(ipc_dir: Path, canonical_export: Path) -> tuple[Path, Path]:
    """Resolve caller paths before any Arrow/SQLite read.

    The export stays below the explicit IPC staging parent. This accepts the
    production sibling layout (prod/ipc + prod/data) and isolated test roots.
    """
    raw_ipc = Path(ipc_dir)
    raw_export = Path(canonical_export)
    if any("\x00" in str(value) for value in (raw_ipc, raw_export)):
        raise ValueError("assignment paths must be NUL-free")
    if ".." in raw_ipc.parts or ".." in raw_export.parts:
        raise ValueError("Path traversal blocked in assignment inputs")
    if raw_ipc.is_symlink() or raw_export.is_symlink():
        raise ValueError("assignment inputs must not be symlinks")
    root = raw_ipc.expanduser().resolve()
    export_path = raw_export.expanduser().resolve()
    if not root.is_dir():
        raise ValueError("assignment IPC directory does not exist")
    if not export_path.is_file():
        raise ValueError("canonical export is not a regular file")
    allowed_roots = [root.parent, Path(tempfile.gettempdir()).resolve()]
    if not any(export_path == allowed or export_path.is_relative_to(allowed) for allowed in allowed_roots):
        raise ValueError("canonical export is outside the assignment staging root")
    return root, export_path


def run_assignment_control_once(
    ipc_dir: Path, *, canonical_export: Path, lock_path: Optional[Path] = None,
    now_ms: Optional[int] = None,
) -> dict[str, Any]:
    """VM2 assignment -> one Python control write -> Rust-compatible t+1 readback."""
    from scripts.ops.sync_jetson_leontief_cross_node import (
        canonical_leontief_rows, canonical_package_binding, read_cross_node_bus,
    )
    from scripts.ops.run_jetson_cuda_leontief_worker import read_canonical_leontief_generation

    root, export_path = _resolve_assignment_inputs(ipc_dir, canonical_export)
    bus_path = root / BUS_FILENAME
    # All three derived views must come from one export generation. Bind the
    # reads with a before/after digest so a replaced Arrow file cannot mix an
    # old envelope with new package/rows (or vice versa).
    export_sha256 = hashlib.sha256(export_path.read_bytes()).hexdigest()
    generation = read_canonical_leontief_generation(export_path)
    if generation.get("canonical_export_sha256") != export_sha256:
        raise ValueError("canonical export changed during generation read")
    evidence_package = canonical_package_binding(export_path)
    canonical_rows = canonical_leontief_rows(export_path)
    if hashlib.sha256(export_path.read_bytes()).hexdigest() != export_sha256:
        raise ValueError("canonical export changed during assignment read")
    base = {
        "schema_version": "ersin5.assignment_control_bridge.v1",
        "bus_path": str(bus_path), "generation": generation,
        "evidence_package_digest": evidence_package,
        "control_rows_inserted": 0, "control_rows_updated": 0,
        "control_rows_written": 0, "selector_changes": 0,
        "stale_applications": 0, "feedback_reapplications": 0,
        "source_transition_reapplications": 0,
        "stale_plan": False, "skipped_targets": [],
        "reader_effect": False, "E2": 0, "E3": 0,
        "e2_evidence": "UNCHECKED", "e3_count": 0,
        "full_loop_accepted": False, "database_resets": 0,
        "source_documents_mutated": 0,
    }
    if not bus_path.is_file() or bus_path.is_symlink():
        return {**base, "status": "MISSING_BUS"}
    plan_snapshot = _assignment_plan_snapshot(bus_path)
    reader = _read_assignment_lane(
        read_cross_node_bus, bus_path, generation=generation, package_digest=evidence_package,
    )
    assignments = reader.get("assignments") or []
    if not assignments:
        return {**base, "status": "NO_ASSIGNMENTS", "assignments_read": 0}
    plan_bindings = _assignment_plan_bindings(plan_snapshot, assignments)
    if plan_bindings is None:
        return {
            **base, "status": "STALE_PLAN", "stale_plan": True,
            "assignments_read": len(assignments), "reader": reader,
        }
    documents, skipped = build_assignment_control_documents(
        root, assignments, canonical_rows,
        generation, evidence_package,
        now_ms=now_ms if now_ms is not None else time.time_ns() // 1_000_000,
    )
    if not documents:
        status = "NO_CONTROL_DOCUMENT" if not load_control_documents(root) else "NO_SELECTOR_EFFECT"
        return {
            **base, "status": status, "assignments_read": len(assignments),
            "skipped": skipped, "reader": reader,
        }
    with _writer_lock(lock_path or root / LOCK_FILENAME):
        con = sqlite3.connect(str(bus_path), timeout=5.0, isolation_level=None)
        try:
            _configure_rw(con)
            published = publish_assignment_controls(con, documents, plan_bindings=plan_bindings)
            control_count = int(con.execute("SELECT COUNT(*) FROM ipc_movy_control").fetchone()[0])
        finally:
            con.close()
    skipped_targets = set(published.get("skipped_targets", []))
    readback: dict[str, Optional[dict[str, Any]]] = {}
    for document in documents:
        target = str(document["target_name"])
        if target in skipped_targets:
            # A stale/skipped document may carry an old package/checkpoint;
            # inspect the current BUS row without that obsolete expectation.
            readback[target] = read_rust_compatible_control(bus_path, target)
        else:
            readback[target] = read_rust_compatible_control(
                bus_path, target, str(document["package_digest"]),
                int(document["checkpoint"]),
            )
    if any(
        readback[str(document["target_name"])] is None
        and str(document["target_name"]) not in skipped_targets
        for document in documents
    ):
        raise RuntimeError("assignment control Rust-compatible readback is missing")
    effect = published["selector_changes"] > 0 and published["control_rows_written"] > 0
    status = (
        "STALE_PLAN" if published.get("status") == "STALE_PLAN"
        else "EFFECT_APPLIED" if effect
        else "REPLAYED" if published["duplicates"]
        else "STALE_APPLICATION" if published["stale_applications"]
        else "NO_SELECTOR_EFFECT"
    )
    return {
        **base, "status": status,
        **published, "assignments_read": len(assignments), "skipped": skipped,
        "control_rows_total": control_count, "readback": readback,
        "reader_effect": effect, "reader": reader,
        "provenance_table": "ipc_movy_control_assignment_provenance",
        "writer": {"ipc_movy_control": "python_bridge"},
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
        "--assignment-control", action="store_true",
        help="Publish selector changes only from imported, generation/package-bound VM2 assignments.",
    )
    parser.add_argument("--canonical-export", type=Path, default=None)
    parser.add_argument(
        "--require-production-role", choices=("vm1",), default=None,
        help="Require Azure IMDS proof of shadow-vm1 and the exact productive layout.",
    )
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
    parser.add_argument(
        "--drain-observation-events", action="store_true",
        help="Drain at most 32 new observations through the existing graph/Leontief event chain.",
    )
    args = parser.parse_args(argv)
    if args.assignment_control:
        if args.ipc_dir is None or args.canonical_export is None:
            parser.error("--assignment-control requires --ipc-dir and --canonical-export")
        try:
            if args.require_production_role:
                from scripts.ops.sync_jetson_leontief_cross_node import (
                    PROD_CANONICAL_EXPORT, PROD_EVIDENCE_ROOT, PROD_IPC_DIR,
                    validate_production_evidence_layout, verify_production_host_role,
                )

                verify_production_host_role(args.require_production_role)
                validate_production_evidence_layout(
                    PROD_IPC_DIR, PROD_CANONICAL_EXPORT, PROD_EVIDENCE_ROOT,
                )
                if (
                    Path(args.ipc_dir).resolve() != PROD_IPC_DIR
                    or Path(args.canonical_export).resolve() != PROD_CANONICAL_EXPORT
                ):
                    raise ValueError("assignment control requires exact productive IPC/canonical paths")
            result = run_assignment_control_once(
                args.ipc_dir, canonical_export=args.canonical_export,
                lock_path=args.lock_path,
            )
        except WriterLockBusy as exc:
            print(json.dumps({
                "status": "WRITER_LOCK_BUSY", "error": str(exc),
                "e3_count": 0, "full_loop_accepted": False,
            }), flush=True)
            return 75
        except (OSError, sqlite3.Error, ValueError, TypeError, RuntimeError, json.JSONDecodeError) as exc:
            print(json.dumps({
                "status": "ERROR", "error_type": type(exc).__name__, "error": str(exc),
                "e3_count": 0, "full_loop_accepted": False,
            }), flush=True)
            return 1
        print(json.dumps(result, sort_keys=True, default=str), flush=True)
        return 0
    if args.drain_observation_events:
        if args.ipc_dir is None or args.observation_memory_dir is None:
            parser.error("--drain-observation-events requires --ipc-dir and --observation-memory-dir")
        from edge_memory.sync_unified_multi_graph import process_pending_framework_observation_events

        result = process_pending_framework_observation_events(
            Path(args.ipc_dir) / BUS_FILENAME, Path(args.observation_memory_dir),
            ipc_dir=Path(args.ipc_dir), limit=32,
        )
        print(json.dumps({
            "status": "OBSERVATION_EVENTS_DRAINED", "ok": bool(result.get("ok")),
            "drain": result, "e3_count": 0, "full_loop_accepted": False,
        }, sort_keys=True, default=str), flush=True)
        return 0 if result.get("ok") else 1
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
