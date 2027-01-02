#!/usr/bin/env python3
"""Bind a real COGNITIVE receipt to the canonical Movy IPC control path.

The native Leontief/UCB document remains the source of selectors, package,
checkpoint, Pyth telemetry and source timestamp. This focused exporter adds
only a verifiable cognitive overlay, publishes that one document through the
existing Python SQLite single writer, and reads it back with the deployed Rust
binding. It never creates rewards/priors, promotes evidence, or runs Rust.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
from typing import Any, Mapping, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import shadow_control_channel_bridge as bridge  # noqa: E402

ARTIFACT_SCHEMA = "shadow.cognitive-ipc-control.v1"
EFFECT_SCHEMA = "shadow.cognitive-ipc-reader-effect.v1"
COGNITIVE_PREFIX = "cognitive-bridge-"
RECEIPT_PATTERN = re.compile(r"COGNITIVE-[0-9a-f]{24}\Z")
TARGET_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
HEX64_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
EXIT_CONTRACT = 2
EXIT_IO = 1

# Additive Python-owned provenance only.  The Rust-shared ipc_movy_control /
# ipc_framework_observations DDL remains byte-for-byte unchanged.  Rows are
# insert-only and content-addressed; old generations stay inert history.
COGNITIVE_RECEIPT_DDL = """CREATE TABLE IF NOT EXISTS ipc_cognitive_control_receipts (
    target_name TEXT NOT NULL,
    receipt_id TEXT NOT NULL,
    source_generation TEXT NOT NULL,
    source_revision TEXT NOT NULL CHECK (length(source_revision) = 64),
    scope TEXT NOT NULL,
    receipt_digest TEXT NOT NULL CHECK (length(receipt_digest) = 64),
    source_content_sha256 TEXT NOT NULL CHECK (length(source_content_sha256) = 64),
    control_content_sha256 TEXT NOT NULL CHECK (length(control_content_sha256) = 64),
    canonical_generation_id TEXT NOT NULL,
    canonical_snapshot_sha256 TEXT NOT NULL CHECK (length(canonical_snapshot_sha256) = 64),
    canonical_export_sha256 TEXT NOT NULL CHECK (length(canonical_export_sha256) = 64),
    package_digest TEXT NOT NULL,
    checkpoint INTEGER NOT NULL CHECK (checkpoint > 0),
    native_updated_at_ms INTEGER NOT NULL CHECK (native_updated_at_ms > 0),
    PRIMARY KEY (target_name, receipt_id, control_content_sha256)
) STRICT"""
COGNITIVE_RECEIPT_COLUMNS = (
    "target_name", "receipt_id", "source_generation", "source_revision", "scope",
    "receipt_digest", "source_content_sha256", "control_content_sha256",
    "canonical_generation_id", "canonical_snapshot_sha256", "canonical_export_sha256",
    "package_digest", "checkpoint", "native_updated_at_ms",
)


class CognitiveBindingError(ValueError):
    """A source, generation, receipt, artifact or reader binding is invalid."""


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _content_sha256(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _text(value: object, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise CognitiveBindingError(f"{field} is required")
    return text


def _hex64(value: object, field: str) -> str:
    text = _text(value, field).lower()
    if not HEX64_PATTERN.fullmatch(text):
        raise CognitiveBindingError(f"{field} must be 64 lowercase hex characters")
    return text


def _integer(value: object, field: str, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CognitiveBindingError(f"{field} must be an integer")
    result = int(value)
    if result < 0 or (positive and result == 0):
        raise CognitiveBindingError(f"{field} must be {'positive' if positive else 'non-negative'}")
    return result


def _regular_file(path: Path, field: str) -> Path:
    candidate = Path(path).expanduser()
    if candidate.is_symlink() or not candidate.is_file():
        raise CognitiveBindingError(f"{field} must be a regular non-symlink file: {candidate}")
    return candidate.resolve()


def _json_object(path: Path, field: str) -> dict[str, Any]:
    source = _regular_file(path, field)

    def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise CognitiveBindingError(f"{field} contains duplicate key: {key}")
            result[key] = value
        return result

    try:
        value = json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CognitiveBindingError(f"{field} is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise CognitiveBindingError(f"{field} must contain a JSON object")
    return value


def _atomic_write_bytes(path: Path, payload: bytes) -> None:
    if path.is_symlink():
        raise CognitiveBindingError(f"refusing symlink output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _atomic_write_json(path: Path, value: Mapping[str, Any]) -> None:
    payload = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    _atomic_write_bytes(path, payload)


def _target_name(value: object) -> str:
    target = _text(value, "target_name")
    if not TARGET_PATTERN.fullmatch(target):
        raise CognitiveBindingError("target_name is not a safe canonical control name")
    return target


def _load_cognitive_state(
    *,
    cognitive_state: Optional[Path],
    ladybug_db: Optional[Path],
    source_generation: str,
    source_revision: str,
    scope: str,
) -> dict[str, Any]:
    if (cognitive_state is None) == (ladybug_db is None):
        raise CognitiveBindingError("exactly one cognitive state JSON or Ladybug DB is required")
    if cognitive_state is not None:
        return _json_object(cognitive_state, "cognitive state")
    database = Path(ladybug_db).expanduser()
    if database.is_symlink() or not database.exists():
        raise CognitiveBindingError(f"Ladybug DB must exist and be non-symlink: {database}")
    database = database.resolve()
    from edge_memory.ladybug_graph_engine import LadybugGraphEngine

    engine = LadybugGraphEngine(str(database), read_only=True, max_num_threads=1)
    try:
        if not hasattr(engine, "read_cognitive_bridge_state"):
            raise CognitiveBindingError("deployed Ladybug read_cognitive_bridge_state is unavailable")
        state = engine.read_cognitive_bridge_state(
            source_generation=source_generation,
            source_revision=source_revision,
            scope=scope,
        )
    finally:
        engine.close()
    if not isinstance(state, dict):
        raise CognitiveBindingError("Ladybug cognitive reader returned a non-object")
    return state


def _cognitive_projection(
    state: Mapping[str, Any],
    *,
    source_generation: str,
    source_revision: str,
    scope: str,
    receipt_id: str,
) -> dict[str, Any]:
    generation = _text(source_generation, "source_generation")
    if not generation.startswith(COGNITIVE_PREFIX):
        raise CognitiveBindingError("source_generation is not a COGNITIVE bridge generation")
    revision = _hex64(source_revision, "source_revision")
    if generation != COGNITIVE_PREFIX + revision[:24]:
        raise CognitiveBindingError("source_generation does not bind source_revision[:24]")
    selected_scope = _text(scope, "scope")
    expected_receipt = _text(receipt_id, "receipt_id")
    if not RECEIPT_PATTERN.fullmatch(expected_receipt):
        raise CognitiveBindingError("receipt_id is not a canonical COGNITIVE receipt")
    if not isinstance(state, Mapping):
        raise CognitiveBindingError("cognitive state must be an object")

    raw_counts = state.get("generation_counts")
    if not isinstance(raw_counts, Mapping) or not raw_counts:
        raise CognitiveBindingError("generation_counts are required")
    counts = {
        str(key): _integer(value, f"generation_counts.{key}")
        for key, value in sorted(raw_counts.items())
    }
    if counts.get("domain_patterns", 0) <= 0:
        raise CognitiveBindingError("the bound generation has no domain-pattern reader effect")
    raw_mismatches = state.get("revision_mismatches")
    if not isinstance(raw_mismatches, Mapping):
        raise CognitiveBindingError("revision_mismatches are required")
    mismatches = {
        str(key): _integer(value, f"revision_mismatches.{key}")
        for key, value in sorted(raw_mismatches.items())
    }
    if any(mismatches.values()):
        raise CognitiveBindingError("cognitive source revision mismatch")

    raw_receipts = state.get("receipts")
    if not isinstance(raw_receipts, list) or len(raw_receipts) != 1:
        raise CognitiveBindingError("exactly one generation-bound COGNITIVE receipt is required")
    receipt = raw_receipts[0]
    if not isinstance(receipt, Mapping):
        raise CognitiveBindingError("COGNITIVE receipt must be an object")
    normalized_receipt = {
        "receipt_id": _text(receipt.get("receipt_id"), "receipt.receipt_id"),
        "receipt_table": _text(receipt.get("receipt_table"), "receipt.receipt_table"),
        "source_generation": _text(receipt.get("source_generation"), "receipt.source_generation"),
        "source_revision": _hex64(receipt.get("source_revision"), "receipt.source_revision"),
        "scope": _text(receipt.get("scope"), "receipt.scope"),
        "facts_written": _integer(receipt.get("facts_written"), "receipt.facts_written", positive=True),
        "facts_rejected": _integer(receipt.get("facts_rejected"), "receipt.facts_rejected"),
        "digest": _hex64(receipt.get("digest"), "receipt.digest"),
    }
    if (
        normalized_receipt["receipt_id"] != expected_receipt
        or normalized_receipt["receipt_table"] != "StoreProvenanceNode"
        or normalized_receipt["source_generation"] != generation
        or normalized_receipt["source_revision"] != revision
        or normalized_receipt["scope"] != selected_scope
    ):
        raise CognitiveBindingError("canonical COGNITIVE receipt identity mismatch")
    if normalized_receipt["facts_written"] != sum(counts.values()):
        raise CognitiveBindingError("COGNITIVE facts_written does not match generation_counts")

    effect = state.get("effect")
    if not isinstance(effect, Mapping):
        raise CognitiveBindingError("cognitive reader effect is required")
    normalized_effect = {
        "status": _text(effect.get("status"), "effect.status"),
        "decision": _text(effect.get("decision"), "effect.decision"),
        "target_id": _text(effect.get("target_id"), "effect.target_id"),
        "source_digest": _text(effect.get("source_digest"), "effect.source_digest"),
        "reader": _text(effect.get("reader"), "effect.reader"),
        "evidence_grade": _text(effect.get("evidence_grade"), "effect.evidence_grade"),
        "reason": _text(effect.get("reason"), "effect.reason"),
    }
    if (
        normalized_effect["status"] != "DECIDED"
        or normalized_effect["decision"] != "REVIEW_DOMAIN_PATTERN"
        or normalized_effect["source_digest"] != generation
        or normalized_effect["reader"] != "LadybugGraphEngine"
        or normalized_effect["evidence_grade"] != "E1"
        or effect.get("e3") != 0
        or effect.get("full_loop_accepted") is not False
    ):
        raise CognitiveBindingError("cognitive reader effect is stale, unbound or promoted")
    return {
        "source_generation": generation,
        "source_revision": revision,
        "scope": selected_scope,
        "generation_counts": counts,
        "revision_mismatches": mismatches,
        "receipt": normalized_receipt,
        "effect": normalized_effect,
    }


def _read_canonical_arrow(
    path: Path, *, package_digest: str, checkpoint: int
) -> dict[str, Any]:
    source = _regular_file(path, "canonical export")
    before = _file_sha256(source)
    try:
        from scripts.ops.run_jetson_cuda_leontief_worker import (
            read_canonical_leontief_generation,
        )

        generation = read_canonical_leontief_generation(source)
        import pyarrow.ipc as pa_ipc

        with source.open("rb") as stream:
            rows = pa_ipc.open_file(stream).read_all().to_pylist()
    except CognitiveBindingError:
        raise
    except Exception as exc:
        raise CognitiveBindingError(f"canonical Arrow read failed: {type(exc).__name__}: {exc}") from exc
    after = _file_sha256(source)
    if before != after or generation.get("canonical_export_sha256") != before:
        raise CognitiveBindingError("canonical export changed during generation/row read")
    if int(generation["checkpoint_seq"]) != int(checkpoint):
        raise CognitiveBindingError("canonical Arrow/checkpoint mismatch")
    matching_rows = [
        row for row in rows
        if isinstance(row, Mapping)
        and str(row.get("move_package_digest") or "").strip() == package_digest
    ]
    if not matching_rows:
        raise CognitiveBindingError("canonical Arrow/package_digest mismatch")
    return {
        "generation_id": str(generation["generation_id"]),
        "snapshot_sha256": str(generation["snapshot_sha256"]),
        "checkpoint_seq": int(generation["checkpoint_seq"]),
        "canonical_export_sha256": before,
        "matched_package_digest": package_digest,
        "matched_package_rows": len(matching_rows),
    }


def _load_base_control(ipc_dir: Path, target_name: str) -> tuple[Path, dict[str, Any], dict[str, Any], bytes]:
    path = _regular_file(ipc_dir / f"movy_control_{target_name}.json", "base control")
    raw_bytes = path.read_bytes()
    document = _json_object(path, "base control")
    try:
        parsed = bridge.control_from_document(path, document)
    except (ValueError, TypeError) as exc:
        raise CognitiveBindingError(f"base control is invalid: {exc}") from exc
    return path, document, parsed, raw_bytes


def _cognitive_overlay(
    projection: Mapping[str, Any], source_content_sha256: str, arrow: Mapping[str, Any]
) -> dict[str, Any]:
    return {
        "schema_version": ARTIFACT_SCHEMA,
        **copy.deepcopy(dict(projection)),
        "source_content_sha256": source_content_sha256,
        "canonical_export": copy.deepcopy(dict(arrow)),
        "content_hash_scope": "canonical JSON without top-level content_sha256",
    }


def _build_artifact(
    base: Mapping[str, Any], overlay: Mapping[str, Any]
) -> dict[str, Any]:
    document = copy.deepcopy(dict(base))
    for key in bridge.COGNITIVE_OVERLAY_FIELDS:
        document.pop(key, None)
    document["cognitive_bridge"] = copy.deepcopy(dict(overlay))
    document["cognitive_receipt_id"] = overlay["receipt"]["receipt_id"]
    document["cognitive_source_generation"] = overlay["source_generation"]
    document["cognitive_content_sha256"] = overlay["source_content_sha256"]
    document["content_sha256"] = _content_sha256(document)
    return document


def _same_native_generation(parsed: Mapping[str, Any], row: Mapping[str, Any]) -> bool:
    scalar_pairs = (
        ("checkpoint", "checkpoint"),
        ("package_digest", "package_digest"),
        ("pyth_status", "pyth_status"),
        ("pyth_freshness_ms", "pyth_freshness_ms"),
        ("pyth_feed_count", "pyth_feed_count"),
        ("updated_at_ms", "updated_at_ms"),
    )
    if any(parsed[left] != row[right] for left, right in scalar_pairs):
        return False
    if int(parsed["pyth_vaa_verified"]) != int(row["pyth_vaa_verified"]):
        return False
    if parsed["mutation_policy_bcs"] != row["mutation_policy_bcs"]:
        return False
    return all(
        sorted(parsed[key]) == sorted(row[key])
        for key in ("privilege_functions", "include_modules", "include_functions")
    )


def _cognitive_receipt_binding(
    artifact: Mapping[str, Any], parsed: Mapping[str, Any]
) -> dict[str, Any]:
    overlay = artifact["cognitive_bridge"]
    receipt = overlay["receipt"]
    arrow = overlay["canonical_export"]
    return {
        "target_name": parsed["target_name"],
        "receipt_id": receipt["receipt_id"],
        "source_generation": overlay["source_generation"],
        "source_revision": overlay["source_revision"],
        "scope": overlay["scope"],
        "receipt_digest": receipt["digest"],
        "source_content_sha256": overlay["source_content_sha256"],
        "control_content_sha256": artifact["content_sha256"],
        "canonical_generation_id": arrow["generation_id"],
        "canonical_snapshot_sha256": arrow["snapshot_sha256"],
        "canonical_export_sha256": arrow["canonical_export_sha256"],
        "package_digest": parsed["package_digest"],
        "checkpoint": int(parsed["checkpoint"]),
        "native_updated_at_ms": int(parsed["updated_at_ms"]),
    }


def _write_cognitive_receipt_binding(
    con: sqlite3.Connection, artifact: Mapping[str, Any], parsed: Mapping[str, Any]
) -> int:
    expected = _cognitive_receipt_binding(artifact, parsed)
    con.execute(COGNITIVE_RECEIPT_DDL)
    before = con.total_changes
    con.execute("BEGIN IMMEDIATE")
    try:
        con.execute(
            "INSERT OR IGNORE INTO ipc_cognitive_control_receipts ("
            + ",".join(COGNITIVE_RECEIPT_COLUMNS)
            + ") VALUES ("
            + ",".join("?" for _ in COGNITIVE_RECEIPT_COLUMNS)
            + ")",
            tuple(expected[column] for column in COGNITIVE_RECEIPT_COLUMNS),
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    actual = _read_cognitive_receipt_binding(
        Path(con.execute("PRAGMA database_list").fetchone()[2]),
        target_name=str(expected["target_name"]),
        receipt_id=str(expected["receipt_id"]),
        control_content_sha256=str(expected["control_content_sha256"]),
    )
    if actual != expected:
        raise CognitiveBindingError("SQLite COGNITIVE receipt binding readback mismatch")
    return con.total_changes - before


def _read_cognitive_receipt_binding(
    bus_path: Path, *, target_name: str, receipt_id: str, control_content_sha256: str
) -> Optional[dict[str, Any]]:
    if not bus_path.is_file():
        return None
    con = sqlite3.connect(bus_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA query_only=ON")
        con.row_factory = sqlite3.Row
        tables = {
            str(row[0])
            for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "ipc_cognitive_control_receipts" not in tables:
            return None
        row = con.execute(
            "SELECT " + ",".join(COGNITIVE_RECEIPT_COLUMNS)
            + " FROM ipc_cognitive_control_receipts"
              " WHERE target_name=? AND receipt_id=? AND control_content_sha256=?",
            (target_name, receipt_id, control_content_sha256),
        ).fetchone()
        return dict(row) if row is not None else None
    finally:
        con.close()


NATIVE_CONTROL_COLUMNS = (
    "target_name", "checkpoint", "package_digest", "privilege_fns_csv",
    "include_modules_csv", "include_functions_csv", "pyth_status",
    "pyth_freshness_ms", "pyth_vaa_verified", "pyth_feed_count",
    "mutation_policy_bcs", "updated_at_ms",
)


class CognitiveAtomicityError(RuntimeError):
    """A publish/effect failure could not restore every original state."""


@contextlib.contextmanager
def _target_writer_locks(
    ipc_dir: Path, target_name: str, bridge_lock_path: Optional[Path]
) -> Any:
    """Serialize native scheduler + cognitive writer across the whole effect.

    Lock order is identical to scheduler.publish_persistent_reward_control_assignment:
    native per-target JSON publish lock first, bridge SQLite writer lock second.
    """
    from src.sui_audit_workflow.scheduler import _acquire_file_lock, _release_file_lock

    native_path = ipc_dir / ("." + target_name + ".publish.lock")
    native_lock = _acquire_file_lock(native_path, timeout_s=30.0)
    try:
        selected_bridge_lock = bridge_lock_path or ipc_dir / bridge.LOCK_FILENAME
        with bridge._writer_lock(selected_bridge_lock):
            yield
    finally:
        _release_file_lock(native_lock, native_path)


def _publication_snapshot(
    con: sqlite3.Connection, *, control_path: Path, bus_path: Path,
    target_name: str, original_document_bytes: bytes,
) -> dict[str, Any]:
    native_row = con.execute(
        "SELECT " + ",".join(NATIVE_CONTROL_COLUMNS)
        + " FROM ipc_movy_control WHERE target_name=?",
        (target_name,),
    ).fetchone()
    con.execute(COGNITIVE_RECEIPT_DDL)
    cognitive_rows = con.execute(
        "SELECT " + ",".join(COGNITIVE_RECEIPT_COLUMNS)
        + " FROM ipc_cognitive_control_receipts WHERE target_name=?",
        (target_name,),
    ).fetchall()
    return {
        "control_path": control_path,
        "bus_path": bus_path,
        "target_name": target_name,
        "original_document_bytes": original_document_bytes,
        "native_row": native_row,
        "cognitive_rows": cognitive_rows,
        "snapshot_taken": True,
    }


def _restore_publication(snapshot: Mapping[str, Any]) -> None:
    """Restore only this target's JSON/native/receipt state after a failure."""
    errors: list[str] = []
    try:
        _atomic_write_bytes(
            Path(snapshot["control_path"]), bytes(snapshot["original_document_bytes"])
        )
    except Exception as exc:  # noqa: BLE001 - collect every rollback failure
        errors.append(f"JSON restore: {type(exc).__name__}: {exc}")
    con = None
    try:
        con = sqlite3.connect(str(snapshot["bus_path"]), timeout=5.0, isolation_level=None)
        bridge._configure_rw(con)
        bridge._ensure_schema(con)
        con.execute(COGNITIVE_RECEIPT_DDL)
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "DELETE FROM ipc_cognitive_control_receipts WHERE target_name=?",
            (snapshot["target_name"],),
        )
        con.execute(
            "DELETE FROM ipc_movy_control WHERE target_name=?",
            (snapshot["target_name"],),
        )
        if snapshot["native_row"] is not None:
            con.execute(
                "INSERT INTO ipc_movy_control (" + ",".join(NATIVE_CONTROL_COLUMNS)
                + ") VALUES (" + ",".join("?" for _ in NATIVE_CONTROL_COLUMNS) + ")",
                tuple(snapshot["native_row"]),
            )
        if snapshot["cognitive_rows"]:
            con.executemany(
                "INSERT INTO ipc_cognitive_control_receipts ("
                + ",".join(COGNITIVE_RECEIPT_COLUMNS) + ") VALUES ("
                + ",".join("?" for _ in COGNITIVE_RECEIPT_COLUMNS) + ")",
                tuple(tuple(row) for row in snapshot["cognitive_rows"]),
            )
        con.commit()
    except Exception as exc:  # noqa: BLE001 - report rollback failure explicitly
        if con is not None:
            with contextlib.suppress(Exception):
                con.rollback()
        errors.append(f"SQLite restore: {type(exc).__name__}: {exc}")
    finally:
        if con is not None:
            con.close()
    if errors:
        raise CognitiveAtomicityError("; ".join(errors))


def _rollback_after_failure(snapshot: Mapping[str, Any], original: Exception) -> None:
    if not snapshot.get("snapshot_taken") or not snapshot.get("mutation_started"):
        return
    try:
        _restore_publication(snapshot)
    except CognitiveAtomicityError as rollback:
        raise CognitiveAtomicityError(
            f"original={type(original).__name__}: {original}; rollback={rollback}"
        ) from original


def _restore_effect_file(path: Path, original_bytes: Optional[bytes]) -> None:
    if original_bytes is None:
        if path.exists():
            path.unlink()
    else:
        _atomic_write_bytes(path, original_bytes)


def _publish_artifact(
    *,
    ipc_dir: Path,
    target_name: str,
    expected_base_bytes: bytes,
    artifact: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Publish under the caller's combined locks and return a rollback snapshot."""
    control_path = ipc_dir / f"movy_control_{target_name}.json"
    bus_path = ipc_dir / bridge.BUS_FILENAME
    _path, _current_base, parsed, current_bytes = _load_base_control(ipc_dir, target_name)
    if current_bytes != expected_base_bytes:
        raise CognitiveBindingError("base control changed before the writer lock")
    snapshot: dict[str, Any] = {"snapshot_taken": False}
    con = None
    try:
        con = sqlite3.connect(str(bus_path), timeout=5.0, isolation_level=None)
        bridge._configure_rw(con)
        bridge._ensure_schema(con)
        snapshot = _publication_snapshot(
            con, control_path=control_path, bus_path=bus_path,
            target_name=target_name, original_document_bytes=current_bytes,
        )
        snapshot["mutation_started"] = False
        existing = bridge.read_rust_compatible_control(bus_path, target_name)
        if existing is not None:
            if int(parsed["updated_at_ms"]) < int(existing["updated_at_ms"]):
                raise CognitiveBindingError("stale native control generation rejected")
            if (
                int(parsed["updated_at_ms"]) == int(existing["updated_at_ms"])
                and not _same_native_generation(parsed, existing)
            ):
                raise CognitiveBindingError("same-timestamp native control conflict")
        snapshot["mutation_started"] = True
        _atomic_write_json(control_path, artifact)
        written = bridge.publish_control_documents(con, [parsed])
        row = bridge.read_rust_compatible_control(
            bus_path,
            target_name,
            str(parsed["package_digest"]),
            int(parsed["checkpoint"]),
        )
        if row is None or not _same_native_generation(parsed, row):
            raise CognitiveBindingError("SQLite writer/readback native generation mismatch")
        cognitive_rows_written = _write_cognitive_receipt_binding(con, artifact, parsed)
        con.close()
        con = None
    except Exception as exc:
        if con is not None:
            with contextlib.suppress(Exception):
                con.close()
        _rollback_after_failure(snapshot, exc)
        raise
    finally:
        if con is not None:
            with contextlib.suppress(Exception):
                con.close()
    return {
        "bus_path": str(bus_path),
        "control_rows_written": int(written),
        "cognitive_receipt_rows_written": int(cognitive_rows_written),
        "control_row_readback": True,
        "native_source_updated_at_ms": int(parsed["updated_at_ms"]),
    }, snapshot


def _rust_adapter_document(document: Mapping[str, Any], row: Mapping[str, Any]) -> dict[str, Any]:
    """Mirror IpcMovyControlRow::merge_into_legacy_control_json exactly."""
    merged = copy.deepcopy(dict(document))
    merged.update({
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": row["target_name"],
        "checkpoint": int(row["checkpoint"]),
        "package_digest": row["package_digest"],
        "privilege_functions": list(row["privilege_functions"]),
        "priority_functions": list(row["privilege_functions"]),
        "include_modules": list(row["include_modules"]),
        "include_functions": list(row["include_functions"]),
        "pyth_feed_status": row["pyth_status"],
        "pyth_freshness_epoch_ms": int(row["pyth_freshness_ms"]),
        "pyth_vaa_verified": bool(row["pyth_vaa_verified"]),
        "pyth_feed_telemetry": {
            "status": row["pyth_status"],
            "freshness_epoch_ms": int(row["pyth_freshness_ms"]),
            "vaa_verified": bool(row["pyth_vaa_verified"]),
        },
        "mutation_policy_bcs_hex": (
            bytes(row["mutation_policy_bcs"]).hex()
            if row["mutation_policy_bcs"] is not None else None
        ),
        "updated_at_ms": int(row["updated_at_ms"]),
        "control_channel": "ipc_movy_control",
    })
    return merged


def read_cognitive_ipc_effect(
    *,
    ipc_dir: Path,
    target_name: str,
    canonical_export: Path,
    cognitive_state: Optional[Path],
    ladybug_db: Optional[Path],
    source_generation: str,
    source_revision: str,
    scope: str,
    receipt_id: str,
    expected_content_sha256: str,
    effect_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Fail-closed Python/Leontief readback and Rust-compatible adapter effect."""
    ipc_root = Path(ipc_dir).expanduser().resolve()
    target = _target_name(target_name)
    state = _load_cognitive_state(
        cognitive_state=cognitive_state, ladybug_db=ladybug_db,
        source_generation=source_generation, source_revision=source_revision, scope=scope,
    )
    projection = _cognitive_projection(
        state, source_generation=source_generation, source_revision=source_revision,
        scope=scope, receipt_id=receipt_id,
    )
    source_sha = _content_sha256(projection)
    control_path, document, parsed, _raw = _load_base_control(ipc_root, target)
    arrow = _read_canonical_arrow(
        canonical_export,
        package_digest=str(parsed["package_digest"]), checkpoint=int(parsed["checkpoint"]),
    )
    expected_overlay = _cognitive_overlay(projection, source_sha, arrow)
    expected_artifact = _build_artifact(document, expected_overlay)
    expected_sha = _hex64(expected_content_sha256, "expected_content_sha256")
    if document.get("content_sha256") != expected_sha or expected_artifact["content_sha256"] != expected_sha:
        raise CognitiveBindingError("cognitive control content_sha256 mismatch")
    if (
        document.get("cognitive_bridge") != expected_overlay
        or document.get("cognitive_receipt_id") != receipt_id
        or document.get("cognitive_source_generation") != projection["source_generation"]
        or document.get("cognitive_content_sha256") != source_sha
    ):
        raise CognitiveBindingError("cognitive control generation/receipt/content binding mismatch")

    row = bridge.read_rust_compatible_control(
        ipc_root / bridge.BUS_FILENAME, target,
        str(parsed["package_digest"]), int(parsed["checkpoint"]),
    )
    if row is None:
        raise CognitiveBindingError("canonical SQLite control row is missing")
    if not _same_native_generation(parsed, row):
        raise CognitiveBindingError("stale or mismatched SQLite/native control generation")
    sqlite_receipt = _read_cognitive_receipt_binding(
        ipc_root / bridge.BUS_FILENAME,
        target_name=target, receipt_id=receipt_id, control_content_sha256=expected_sha,
    )
    if sqlite_receipt != _cognitive_receipt_binding(document, parsed):
        raise CognitiveBindingError("SQLite COGNITIVE generation/receipt binding mismatch")
    adapter = _rust_adapter_document(document, row)
    selected_effect = projection["effect"]
    effect = {
        "schema_version": EFFECT_SCHEMA,
        "status": "READER_EFFECT_OK",
        "decision": selected_effect["decision"],
        "target_id": selected_effect["target_id"],
        "control_target": target,
        "receipt_id": receipt_id,
        "receipt_table": "StoreProvenanceNode",
        "receipt_digest": projection["receipt"]["digest"],
        "source_generation": projection["source_generation"],
        "source_revision": projection["source_revision"],
        "scope": projection["scope"],
        "source_content_sha256": source_sha,
        "control_content_sha256": expected_sha,
        "canonical_export": dict(arrow),
        "package_digest": row["package_digest"],
        "checkpoint": int(row["checkpoint"]),
        "python_reader": "cognitive_ipc_control_exporter.read_cognitive_ipc_effect",
        "leontief_entrypoint": "scripts/leontief_ucb_loop.py:SHADOW_COGNITIVE_IPC_EFFECT_ONCE",
        "rust_reader_interface": "rust_controller/src/main.rs::read_ipc_movy_control",
        "rust_staging_interface": "rust_controller/src/main.rs::stage_ipc_movy_control_json",
        "rust_execution": "NOT_EXECUTED",
        "sqlite_receipt_table": "ipc_cognitive_control_receipts",
        "sqlite_receipt_binding": sqlite_receipt,
        "rust_adapter_content_sha256": _content_sha256(adapter),
        "rust_adapter_document": adapter,
        "native_selector_order": list(row["include_functions"]),
        "native_selector_sets_preserved": True,
        "reward_or_prior_mutation": False,
        "synthetic_rewards": 0,
        "synthetic_priors": 0,
        "evidence_grade": "E1",
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
        "production_claim": False,
    }
    destination = effect_path or ipc_root / f"cognitive_reader_effect_{target}.json"
    _atomic_write_json(destination, effect)
    effect["effect_path"] = str(destination)
    return effect


def run_cognitive_ipc_once(
    *,
    ipc_dir: Path,
    target_name: str,
    canonical_export: Path,
    cognitive_state: Optional[Path] = None,
    ladybug_db: Optional[Path] = None,
    source_generation: str,
    source_revision: str,
    scope: str,
    receipt_id: str,
    expected_content_sha256: Optional[str] = None,
    lock_path: Optional[Path] = None,
    effect_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Real COGNITIVE/Arrow -> JSON/SQLite writer -> reader -> effect cycle."""
    ipc_root = Path(ipc_dir).expanduser().resolve()
    if not ipc_root.is_dir():
        raise CognitiveBindingError("ipc_dir must be an existing directory")
    target = _target_name(target_name)
    state = _load_cognitive_state(
        cognitive_state=cognitive_state, ladybug_db=ladybug_db,
        source_generation=source_generation, source_revision=source_revision, scope=scope,
    )
    projection = _cognitive_projection(
        state, source_generation=source_generation, source_revision=source_revision,
        scope=scope, receipt_id=receipt_id,
    )
    source_sha = _content_sha256(projection)
    control_path, base, parsed, base_bytes = _load_base_control(ipc_root, target)
    arrow = _read_canonical_arrow(
        canonical_export,
        package_digest=str(parsed["package_digest"]), checkpoint=int(parsed["checkpoint"]),
    )
    artifact = _build_artifact(base, _cognitive_overlay(projection, source_sha, arrow))
    artifact_sha = str(artifact["content_sha256"])
    if expected_content_sha256 is not None and artifact_sha != _hex64(
        expected_content_sha256, "expected_content_sha256"
    ):
        raise CognitiveBindingError("expected cognitive control content_sha256 mismatch")
    destination = effect_path or ipc_root / f"cognitive_reader_effect_{target}.json"
    if destination.is_symlink():
        raise CognitiveBindingError(f"refusing symlink effect output: {destination}")
    with _target_writer_locks(ipc_root, target, lock_path):
        # The effect snapshot is valid only after BOTH writer locks are held.
        # All rollback work stays in this same critical section.  Before our
        # own publication mutation there is deliberately no effect restore:
        # a stale-base/lock failure must never delete another writer's effect.
        original_effect_bytes = destination.read_bytes() if destination.exists() else None
        snapshot: Optional[dict[str, Any]] = None
        try:
            published, snapshot = _publish_artifact(
                ipc_dir=ipc_root, target_name=target,
                expected_base_bytes=base_bytes, artifact=artifact,
            )
            effect = read_cognitive_ipc_effect(
                ipc_dir=ipc_root, target_name=target, canonical_export=canonical_export,
                cognitive_state=cognitive_state, ladybug_db=ladybug_db,
                source_generation=source_generation, source_revision=source_revision,
                scope=scope, receipt_id=receipt_id, expected_content_sha256=artifact_sha,
                effect_path=destination,
            )
        except Exception as exc:
            rollback_errors: list[str] = []
            if snapshot is not None and snapshot.get("mutation_started"):
                try:
                    _restore_publication(snapshot)
                except CognitiveAtomicityError as rollback:
                    rollback_errors.append(str(rollback))
                try:
                    _restore_effect_file(destination, original_effect_bytes)
                except Exception as rollback:  # noqa: BLE001 - preserve atomicity detail
                    rollback_errors.append(f"effect restore: {type(rollback).__name__}: {rollback}")
            if rollback_errors:
                raise CognitiveAtomicityError(
                    f"original={type(exc).__name__}: {exc}; " + "; ".join(rollback_errors)
                ) from exc
            raise
    return {
        "schema_version": ARTIFACT_SCHEMA,
        "status": "READER_EFFECT_OK",
        "artifact_path": str(control_path),
        "artifact_content_sha256": artifact_sha,
        "source_content_sha256": source_sha,
        "receipt_id": receipt_id,
        "source_generation": projection["source_generation"],
        "package_digest": parsed["package_digest"],
        "checkpoint": int(parsed["checkpoint"]),
        **published,
        "reader_effect": effect,
        "source_control_native_fields_changed": False,
        "database_resets": 0,
        "synthetic_rewards": 0,
        "synthetic_priors": 0,
        "evidence_grade": "E1",
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
        "exit_code": 0,
    }


def _error_result(status: str, exc: Exception, exit_code: int) -> dict[str, Any]:
    return {
        "schema_version": ARTIFACT_SCHEMA,
        "status": status,
        "error_type": type(exc).__name__,
        "error": str(exc),
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
        "exit_code": exit_code,
    }


def _emit(result: Mapping[str, Any]) -> int:
    print(json.dumps(result, sort_keys=True, default=str), flush=True)
    return int(result.get("exit_code", EXIT_IO))


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="export, publish and read back one generation")
    mode.add_argument("--read-only", action="store_true", help="read an existing artifact; write only its effect receipt")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--cognitive-state", type=Path, default=None)
    source.add_argument("--ladybug-db", type=Path, default=None)
    parser.add_argument("--ipc-dir", type=Path, required=True)
    parser.add_argument("--target-name", required=True)
    parser.add_argument("--canonical-export", type=Path, required=True)
    parser.add_argument("--source-generation", required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--receipt-id", required=True)
    parser.add_argument("--expected-content-sha256", default=None)
    parser.add_argument("--lock-path", type=Path, default=None)
    parser.add_argument("--effect-path", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.read_only and not args.expected_content_sha256:
        parser.error("--read-only requires --expected-content-sha256")
    kwargs = {
        "ipc_dir": args.ipc_dir,
        "target_name": args.target_name,
        "canonical_export": args.canonical_export,
        "cognitive_state": args.cognitive_state,
        "ladybug_db": args.ladybug_db,
        "source_generation": args.source_generation,
        "source_revision": args.source_revision,
        "scope": args.scope,
        "receipt_id": args.receipt_id,
        "effect_path": args.effect_path,
    }
    try:
        if args.once:
            result = run_cognitive_ipc_once(
                **kwargs, expected_content_sha256=args.expected_content_sha256,
                lock_path=args.lock_path,
            )
        else:
            result = read_cognitive_ipc_effect(
                **kwargs, expected_content_sha256=args.expected_content_sha256,
            )
            result["exit_code"] = 0
    except CognitiveAtomicityError as exc:
        return _emit(_error_result("ROLLBACK_FAILED", exc, EXIT_IO))
    except bridge.WriterLockBusy as exc:
        return _emit(_error_result("WRITER_LOCK_BUSY", exc, 75))
    except (CognitiveBindingError, ValueError, TypeError) as exc:
        return _emit(_error_result("COGNITIVE_BINDING_REJECTED", exc, EXIT_CONTRACT))
    except (OSError, sqlite3.Error) as exc:
        return _emit(_error_result("IO_ERROR", exc, EXIT_IO))
    return _emit(result)


def main_from_environment() -> int:
    """Bounded Leontief caller; every production path is explicitly configured."""
    mapping = (
        ("--ipc-dir", "SHADOW_COGNITIVE_IPC_DIR"),
        ("--target-name", "SHADOW_COGNITIVE_TARGET"),
        ("--canonical-export", "SHADOW_COGNITIVE_CANONICAL_EXPORT"),
        ("--source-generation", "SHADOW_COGNITIVE_SOURCE_GENERATION"),
        ("--source-revision", "SHADOW_COGNITIVE_SOURCE_REVISION"),
        ("--scope", "SHADOW_COGNITIVE_SCOPE"),
        ("--receipt-id", "SHADOW_COGNITIVE_RECEIPT_ID"),
    )
    argv = ["--once"]
    missing = []
    for flag, name in mapping:
        value = os.environ.get(name, "").strip()
        if not value:
            missing.append(name)
        else:
            argv.extend((flag, value))
    state = os.environ.get("SHADOW_COGNITIVE_STATE_JSON", "").strip()
    database = os.environ.get("SHADOW_COGNITIVE_LADYBUG_DB", "").strip()
    if bool(state) == bool(database):
        missing.append("exactly one SHADOW_COGNITIVE_STATE_JSON or SHADOW_COGNITIVE_LADYBUG_DB")
    elif state:
        argv.extend(("--cognitive-state", state))
    else:
        argv.extend(("--ladybug-db", database))
    optional = (
        ("--expected-content-sha256", "SHADOW_COGNITIVE_CONTENT_SHA256"),
        ("--lock-path", "SHADOW_COGNITIVE_LOCK_PATH"),
        ("--effect-path", "SHADOW_COGNITIVE_EFFECT_PATH"),
    )
    for flag, name in optional:
        value = os.environ.get(name, "").strip()
        if value:
            argv.extend((flag, value))
    if missing:
        exc = CognitiveBindingError("missing/ambiguous environment: " + ", ".join(missing))
        return _emit(_error_result("COGNITIVE_BINDING_REJECTED", exc, EXIT_CONTRACT))
    return main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
