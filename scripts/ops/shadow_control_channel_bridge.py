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
                con.execute(
                    """UPDATE ipc_movy_control
                       SET privilege_fns_csv=?, include_functions_csv=?,
                           updated_at_ms=?
                       WHERE target_name=?""",
                    (
                        new_columns[0], new_columns[1],
                        max(int(updated_at_ms), latest_observation_ms.get(target, 0)),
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
    parser.add_argument("--ipc-dir", type=Path, required=True)
    parser.add_argument("--lock-path", type=Path, default=None)
    parser.add_argument(
        "--once", action="store_true",
        help="Execute exactly one bounded writer/reader/effect cycle (the only mode).",
    )
    args = parser.parse_args(argv)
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
