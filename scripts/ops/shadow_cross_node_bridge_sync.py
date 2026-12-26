#!/usr/bin/env python3
"""Fail-closed, bidirectional VM1 <-> VM2 IPC/Movy bridge synchronization.

Only the two SQLite business tables are merged row-by-row. Database files are
never blindly copied over a live peer database. All network operations are
explicit subprocess calls; --dry-run performs local reads only.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterator, Mapping, Sequence

_RECEIPT_THREAD_LOCK = threading.Lock()

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _fallback_movy_runs_dir(repo_root: Path) -> str:
    """Keep remote stdin scans self-contained while matching azure_paths.py."""
    explicit = os.environ.get("SHADOW_MOVY_RUNS_DIR", "").strip()
    if explicit:
        return explicit
    data_root = (
        os.environ.get("SHADOW_DATA_ROOT")
        or os.environ.get("SHADOW_BASE_DIR")
        or ""
    ).strip()
    if data_root and os.path.isdir(data_root):
        return os.path.join(data_root, "movy_runs")
    if os.path.isdir("/srv/shadow/prod"):
        return DEFAULT_MOVY_RUNS_DIR
    return str(repo_root / "data" / "movy_runs")


try:
    from src.sui_audit_workflow.azure_paths import (
        resolve_movy_runs_dir as _resolve_shared_movy_runs_dir,
    )
except ImportError:  # Remote `python3 -` has no checkout on sys.path.
    _resolve_shared_movy_runs_dir = _fallback_movy_runs_dir

DEFAULT_HOSTS = {"VM1": "172.191.172.47", "VM2": "20.121.136.17"}
DEFAULT_IPC_DIR = "/srv/shadow/prod/ipc"
DEFAULT_MOVY_RUNS_DIR = "/srv/shadow/prod/movy_runs"
BUS_FILENAME = "shadow_ipc_bus.sqlite3"
RECEIPT_FILENAME = "grpc_hydration_receipt.json"
STATIC_FACTS_FILENAME = "static_kuzu_facts.jsonl"
STATUS_FILENAME = "cross_node_bridge_last.json"
BUSY_TIMEOUT_MS = 30_000
RECEIPT_PATTERNS = (
    "*/output_latest/grpc_hydration_receipt.json",
    "*/grpc_hydration_receipt.json",
)


class BridgeError(RuntimeError):
    """A bridge operation failed and must be visible in the status receipt."""


class ReceiptValidationError(BridgeError):
    """A hydration receipt is missing, malformed, or cryptographically invalid."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sqlite_read_only_uri(path: Path) -> str:
    return path.resolve().as_uri() + "?mode=ro"


def _open_read_only(path: Path, timeout_s: float = 30.0) -> sqlite3.Connection:
    con = sqlite3.connect(
        _sqlite_read_only_uri(path), uri=True, timeout=timeout_s
    )
    con.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    con.execute("PRAGMA query_only=ON")
    return con


def backup_sqlite(
    source_path: str | Path,
    destination_path: str | Path,
    timeout_s: float = BUSY_TIMEOUT_MS / 1000,
) -> dict[str, Any]:
    """Create an atomic snapshot through sqlite3.Connection.backup.

    The source uses mode=ro and query_only=ON. SQLite's online backup API reads
    committed WAL content without checkpointing or mutating the source database.
    """
    source = Path(source_path)
    destination = Path(destination_path)
    timeout_s = float(timeout_s)
    if not math.isfinite(timeout_s) or timeout_s <= 0:
        raise BridgeError(f"sqlite_backup_invalid_timeout:{timeout_s}")
    deadline = time.monotonic() + timeout_s
    if not source.is_file():
        raise BridgeError(f"sqlite_source_missing:{source}")
    if source.resolve() == destination.resolve():
        raise BridgeError("sqlite_backup_source_equals_destination")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(
        f".{destination.name}.{uuid.uuid4().hex}.tmp"
    )
    src: sqlite3.Connection | None = None
    dst: sqlite3.Connection | None = None
    progress: dict[str, int] = {"remaining": 0, "total": 0}

    def on_progress(_status: int, remaining: int, total: int) -> None:
        progress["remaining"] = remaining
        progress["total"] = total
        if time.monotonic() >= deadline:
            raise BridgeError(
                "sqlite_backup_total_deadline_exceeded:"
                f"{source}:timeout_s={timeout_s},remaining={remaining},total={total}"
            )

    try:
        src = _open_read_only(source)
        journal_mode = str(src.execute("PRAGMA journal_mode").fetchone()[0])
        dst = sqlite3.connect(str(temporary), timeout=30.0)
        dst.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        src.backup(dst, pages=128, progress=on_progress, sleep=0.05)
        dst.commit()
        dst.close()
        dst = None
        src.close()
        src = None
        os.replace(temporary, destination)
    except Exception:
        if dst is not None:
            dst.close()
        if src is not None:
            src.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                Path(str(temporary) + suffix).unlink(missing_ok=True)
            except OSError:
                pass
        raise
    return {
        "source": str(source),
        "snapshot": str(destination),
        "source_open_mode": "read_only",
        "source_journal_mode": journal_mode,
        "backup_pages_total": progress["total"],
        "busy_timeout_ms": BUSY_TIMEOUT_MS,
        "backup_timeout_s": timeout_s,
    }


def _columns(con: sqlite3.Connection, schema: str, table: str) -> list[str]:
    return [
        str(row[1])
        for row in con.execute(f"PRAGMA {schema}.table_info({table})").fetchall()
    ]


def _quote_columns(columns: Sequence[str]) -> str:
    return ", ".join('"' + column.replace('"', '""') + '"' for column in columns)


def merge_sqlite_bus(
    target_path: str | Path, peer_path: str | Path, label: str = "peer->target"
) -> dict[str, Any]:
    """Union-merge a peer snapshot into target without status regression.

    New queue jobs and witnesses use INSERT OR IGNORE. A PENDING queue row is
    promoted only when the same peer job is VERIFIED_E2. No UPDATE exists in the
    opposite direction, so VERIFIED_E2 can never regress to PENDING.
    """
    target = Path(target_path)
    peer = Path(peer_path)
    if not target.is_file():
        raise BridgeError(f"sqlite_target_missing:{target}")
    if not peer.is_file():
        raise BridgeError(f"sqlite_peer_snapshot_missing:{peer}")
    con = sqlite3.connect(str(target), timeout=30.0, uri=True)
    attached = False
    result: dict[str, Any] = {
        "label": label,
        "queue_rows_inserted": 0,
        "queue_rows_promoted_verified_e2": 0,
        "witness_rows_inserted": 0,
    }
    try:
        con.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        journal_mode = str(con.execute("PRAGMA journal_mode=WAL").fetchone()[0])
        con.execute("ATTACH DATABASE ? AS peer", (_sqlite_read_only_uri(peer),))
        attached = True
        con.execute("BEGIN IMMEDIATE")
        # queue_id is a node-local numeric key, never the business identity.
        # Omitting it forces SQLite to allocate a collision-free target id;
        # job_id remains shared so INSERT OR IGNORE and promotion match jobs.
        for table, excluded in (
            ("ipc_validation_queue", {"queue_id"}),
            ("ipc_smt_witnesses", set()),
        ):
            main_columns = _columns(con, "main", table)
            peer_columns = _columns(con, "peer", table)
            if not main_columns or not peer_columns:
                raise BridgeError(f"required_sqlite_table_missing:{table}")
            shared = [
                column
                for column in main_columns
                if column in peer_columns and column not in excluded
            ]
            if not shared:
                raise BridgeError(f"no_shared_sqlite_columns:{table}")
            columns_sql = _quote_columns(shared)
            cursor = con.execute(
                f"INSERT OR IGNORE INTO main.{table} ({columns_sql}) "
                f"SELECT {columns_sql} FROM peer.{table}"
            )
            inserted = max(0, cursor.rowcount)
            if table == "ipc_validation_queue":
                result["queue_rows_inserted"] += inserted
                if "job_id" not in shared or "status" not in shared:
                    raise BridgeError("validation_queue_requires_job_id_and_status")
                update_columns = [
                    column
                    for column in shared
                    if column not in {"queue_id", "job_id", "created_at_ms"}
                ]
                assignments = []
                for column in update_columns:
                    quoted = '"' + column.replace('"', '""') + '"'
                    assignments.append(
                        f"{quoted}=(SELECT p.{quoted} "
                        "FROM peer.ipc_validation_queue AS p "
                        "WHERE p.job_id=target.job_id AND p.status='VERIFIED_E2')"
                    )
                promoted = con.execute(
                    "UPDATE main.ipc_validation_queue AS target SET "
                    + ", ".join(assignments)
                    + " WHERE target.status='PENDING' AND EXISTS "
                    "(SELECT 1 FROM peer.ipc_validation_queue AS p "
                    "WHERE p.job_id=target.job_id AND p.status='VERIFIED_E2')"
                ).rowcount
                result["queue_rows_promoted_verified_e2"] += max(0, promoted)
            else:
                result["witness_rows_inserted"] += inserted
        con.commit()
        con.execute("DETACH DATABASE peer")
        attached = False
        result["target_journal_mode"] = journal_mode
        result["busy_timeout_ms"] = BUSY_TIMEOUT_MS
        return result
    except Exception:
        con.rollback()
        raise
    finally:
        if attached:
            try:
                con.execute("DETACH DATABASE peer")
            except sqlite3.Error:
                pass
        con.close()


def merge_bidirectional(
    vm1_db: str | Path, vm2_db: str | Path, work_dir: str | Path
) -> dict[str, Any]:
    """Merge immutable pre-merge snapshots in both directions."""
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    snap1 = work / "vm1.premerge.sqlite3"
    snap2 = work / "vm2.premerge.sqlite3"
    backups = {
        "VM1": backup_sqlite(vm1_db, snap1),
        "VM2": backup_sqlite(vm2_db, snap2),
    }
    merges = {
        "VM2->VM1": merge_sqlite_bus(vm1_db, snap2, "VM2->VM1"),
        "VM1->VM2": merge_sqlite_bus(vm2_db, snap1, "VM1->VM2"),
    }
    return {"backups": backups, "merges": merges}


def verify_hydration_receipt(
    receipt_path: str | Path, expected_checkpoint: int | None = None
) -> dict[str, Any]:
    """Verify Movy's canonical hydration digest, failing closed on bad input."""
    path = Path(receipt_path)
    out: dict[str, Any] = {
        "receipt_path": str(path),
        "present": path.is_file(),
        "valid": False,
        "digest_valid": False,
        "checkpoint_matched": expected_checkpoint is None,
        "checkpoint": None,
        "hydrated_count": 0,
        "reason": "receipt_missing",
    }
    if not path.is_file():
        return out
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        out["reason"] = f"receipt_corrupt_json:{type(exc).__name__}"
        return out
    if not isinstance(data, dict):
        out["reason"] = "receipt_not_object"
        return out
    try:
        checkpoint = int(data.get("checkpoint"))
    except (TypeError, ValueError):
        out["reason"] = "invalid_checkpoint"
        return out
    out["checkpoint"] = checkpoint
    if expected_checkpoint is not None and checkpoint != int(expected_checkpoint):
        out["reason"] = (
            f"checkpoint_mismatch:expected={expected_checkpoint},got={checkpoint}"
        )
        return out
    out["checkpoint_matched"] = True
    rpc_url = str(data.get("rpc_url") or "").strip()
    objects = data.get("hydrated_objects")
    expected_digest = str(data.get("hydration_digest_sha256") or "").strip().lower()
    if not rpc_url:
        out["reason"] = "missing_rpc_url"
        return out
    if not isinstance(objects, list) or not objects:
        out["reason"] = "empty_hydrated_objects"
        return out
    entries: list[tuple[str, int, str]] = []
    for entry in objects:
        if not isinstance(entry, dict):
            out["reason"] = "malformed_hydrated_object_entry"
            return out
        object_id = str(entry.get("object_id") or "").strip()
        digest = str(entry.get("digest") or "").strip()
        try:
            version = int(entry.get("version"))
        except (TypeError, ValueError):
            out["reason"] = "invalid_hydrated_object_version"
            return out
        if not object_id or not digest or version < 0:
            out["reason"] = "incomplete_hydrated_object_entry"
            return out
        entries.append((object_id, version, digest))
    entries.sort()
    source_mode = data.get("source_mode")
    if source_mode is not None and str(source_mode).strip() != "LOCAL_GRPC_HYDRATED":
        out["reason"] = "invalid_hydration_source_mode"
        return out
    if "hydrated_count" in data:
        try:
            reported_hydrated = int(data.get("hydrated_count"))
            requested_count = int(data.get("requested_count"))
        except (TypeError, ValueError):
            out["reason"] = "invalid_hydration_counts"
            return out
        if (
            reported_hydrated <= 0
            or reported_hydrated > len(entries)
            or requested_count < reported_hydrated
        ):
            out["reason"] = "invalid_hydration_counts"
            return out
    hasher = hashlib.sha256()
    hasher.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode("utf-8"))
    for object_id, version, digest in entries:
        hasher.update(f"{object_id}|{version}|{digest}\n".encode("utf-8"))
    computed = hasher.hexdigest()
    out["hydrated_count"] = len(entries)
    out["computed_digest_sha256"] = computed
    out["expected_digest_sha256"] = expected_digest
    if expected_digest != computed:
        out["reason"] = "hydration_digest_mismatch"
        return out
    out["digest_valid"] = True
    out["valid"] = True
    out["reason"] = "verified"
    return out


def validate_hydration_receipt(
    receipt_path: str | Path, expected_checkpoint: int | None = None
) -> dict[str, Any]:
    result = verify_hydration_receipt(receipt_path, expected_checkpoint)
    if not result["valid"]:
        raise ReceiptValidationError(
            f"{result['reason']}:{Path(receipt_path)}"
        )
    return result


def _movy_root_activity(root: Path) -> int:
    """Count receipt/snapshot evidence without opening any project store."""
    if not root.is_dir():
        return 0
    activity = 0
    for pattern in (
        *RECEIPT_PATTERNS,
        "*/output_latest/env.bin",
        "*/output_latest/fuzz_meta.json",
    ):
        try:
            activity += sum(1 for path in root.glob(pattern) if path.is_file())
        except OSError:
            return 0
    return activity


def resolve_movy_runs_root(root_path: str | Path) -> Path:
    """Resolve the active root when the legacy wrapper supplies an empty default.

    Explicit non-default roots remain authoritative.  The deployed PKG-155
    wrapper pins both peers to `/srv/shadow/prod/movy_runs`, while the actual
    orchestrators use `SHADOW_DATA_ROOT=/srv/shadow/prod/data` or the equivalent
    `SHADOW_MOVY_RUNS_DIR`.  Only receipt/env evidence permits that one legacy
    default to fall back to its sibling `data/movy_runs`; empty directory trees
    and guesses are not evidence.
    """
    configured = Path(root_path)
    if configured != Path(DEFAULT_MOVY_RUNS_DIR) or _movy_root_activity(configured):
        return configured
    candidates = [configured.parent / "data" / "movy_runs"]
    shared = Path(_resolve_shared_movy_runs_dir(_REPO_ROOT))
    if shared not in candidates:
        candidates.append(shared)
    for candidate in candidates:
        if candidate != configured and _movy_root_activity(candidate):
            return candidate
    return configured


def scan_movy_root(
    root_path: str | Path, expected_checkpoint: int | None = None
) -> dict[str, Any]:
    requested_root = Path(root_path)
    root = resolve_movy_runs_root(requested_root)
    result: dict[str, Any] = {
        "requested_root": str(requested_root),
        "root": str(root),
        "valid_receipts": [],
        "errors": [],
    }
    if not root.is_dir():
        result["errors"].append(
            {"stage": "movy_runs_root", "error": f"root_missing:{root}"}
        )
        return result
    resolved_root = root.resolve()
    paths: set[Path] = set()
    for pattern in RECEIPT_PATTERNS:
        paths.update(root.glob(pattern))
    for path in sorted(paths):
        try:
            # Preserve the logical peer destination for safe internal symlinks.
            logical_relative = path.relative_to(root).as_posix()
            _safe_receipt_relative(logical_relative)
            resolved = path.resolve()
            resolved.relative_to(resolved_root)
            validation = validate_hydration_receipt(resolved, expected_checkpoint)
            result["valid_receipts"].append(
                {
                    "relative": logical_relative,
                    "sha256": hashlib.sha256(resolved.read_bytes()).hexdigest(),
                    "checkpoint": validation["checkpoint"],
                    "hydrated_count": validation["hydrated_count"],
                }
            )
        except Exception as exc:
            result["errors"].append(
                {
                    "stage": "receipt_validation",
                    "path": str(path),
                    "error": str(exc),
                }
            )
    return result


def _safe_receipt_relative(relative: str) -> PurePosixPath:
    path = PurePosixPath(relative)
    parts = path.parts
    valid_shape = (
        len(parts) == 3
        and parts[1] == "output_latest"
        and parts[2] == RECEIPT_FILENAME
    ) or (len(parts) == 2 and parts[1] == RECEIPT_FILENAME)
    if path.is_absolute() or ".." in parts or not valid_shape:
        raise ReceiptValidationError(f"unsafe_receipt_relative_path:{relative}")
    return path


def _lexical_absolute(path: str | Path) -> Path:
    return Path(os.path.abspath(os.fspath(path)))


def _validate_receipt_destination(
    destination_path: str | Path, root_path: str | Path
) -> tuple[Path, Path]:
    """Validate the logical target and every resolved component before writes."""
    root = _lexical_absolute(root_path)
    destination = _lexical_absolute(destination_path)
    try:
        resolved_root = root.resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise ReceiptValidationError(
            f"receipt_destination_root_unresolvable:{root}"
        ) from exc
    if not resolved_root.is_dir():
        raise ReceiptValidationError(f"receipt_destination_root_not_directory:{root}")
    try:
        logical_relative = destination.relative_to(root)
    except ValueError as exc:
        raise ReceiptValidationError(
            f"receipt_destination_outside_root:{destination}"
        ) from exc
    _safe_receipt_relative(logical_relative.as_posix())
    try:
        resolved_destination = destination.resolve(strict=False)
        resolved_destination.relative_to(resolved_root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise ReceiptValidationError(
            f"receipt_destination_symlink_outside_root:{destination}"
        ) from exc
    current = root
    for part in logical_relative.parts[:-1]:
        current = current / part
        if current.is_symlink():
            try:
                current.resolve(strict=True).relative_to(resolved_root)
            except (OSError, RuntimeError, ValueError) as exc:
                raise ReceiptValidationError(
                    f"receipt_destination_symlink_outside_root:{current}"
                ) from exc
        if current.exists() and not current.is_dir():
            raise ReceiptValidationError(
                f"receipt_destination_parent_not_directory:{current}"
            )
    if destination.is_symlink():
        raise ReceiptValidationError(f"receipt_destination_is_symlink:{destination}")
    if destination.exists() and not destination.is_file():
        raise ReceiptValidationError(
            f"receipt_destination_not_regular_file:{destination}"
        )
    return destination, resolved_destination


def validate_receipt_destination(
    root_path: str | Path, relative: str
) -> dict[str, Any]:
    """Remote/local preflight for a receipt target; never creates a path."""
    safe_relative = _safe_receipt_relative(relative)
    root = Path(root_path)
    destination, resolved = _validate_receipt_destination(
        root.joinpath(*safe_relative.parts), root
    )
    return {
        "valid": True,
        "root": str(_lexical_absolute(root)),
        "relative": safe_relative.as_posix(),
        "destination": str(destination),
        "resolved_destination": str(resolved),
    }


@contextmanager
def _receipt_process_lock(resolved_destination: Path) -> Iterator[None]:
    """Serialize cooperating threads/processes installing one physical target."""
    lock_path = resolved_destination.with_name(
        f".{resolved_destination.name}.lock"
    )
    if lock_path.is_symlink():
        raise ReceiptValidationError(f"receipt_lock_is_symlink:{lock_path}")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    # msvcrt.locking is an OS byte-range lock, not a thread mutex.  Serialize
    # cooperating threads before touching the OS lock so Windows cannot raise
    # EDEADLOCK while a second thread waits for the same receipt destination.
    with _RECEIPT_THREAD_LOCK:
        descriptor = os.open(lock_path, flags, 0o600)
        with os.fdopen(descriptor, "a+b") as handle:
            if os.name == "nt":
                import msvcrt

                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _receipt_conflict_state(
    destination: Path,
    source_hash: str,
    expected_checkpoint: int | None,
    source_canonical_digest: str,
) -> tuple[bool, bool]:
    """Return (unchanged, replaced_invalid), rejecting valid conflicts."""
    if not destination.exists():
        return False, False
    existing = verify_hydration_receipt(destination, expected_checkpoint)
    if not existing["valid"]:
        return False, True
    existing_hash = hashlib.sha256(destination.read_bytes()).hexdigest()
    if existing_hash == source_hash or (
        source_canonical_digest
        and existing.get("computed_digest_sha256") == source_canonical_digest
    ):
        # timestamp_utc is not part of Movy's canonical identity.  Two nodes
        # that hydrated the same objects must not conflict on formatting/time.
        return True, False
    raise ReceiptValidationError(f"receipt_conflict:{destination}")


def install_valid_receipt(
    source_path: str | Path,
    destination_path: str | Path,
    expected_checkpoint: int | None = None,
    destination_root: str | Path | None = None,
) -> dict[str, Any]:
    """Validate, lock, recheck and atomically install a staged receipt."""
    source = Path(source_path)
    source_validation = validate_hydration_receipt(source, expected_checkpoint)
    source_canonical_digest = str(source_validation["computed_digest_sha256"])
    raw_destination = _lexical_absolute(destination_path)
    root = (
        Path(destination_root)
        if destination_root is not None
        else (
            raw_destination.parent.parent.parent
            if raw_destination.parent.name == "output_latest"
            else raw_destination.parent.parent
        )
    )
    destination, resolved_destination = _validate_receipt_destination(
        raw_destination, root
    )
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination, resolved_destination = _validate_receipt_destination(
        destination, root
    )
    with _receipt_process_lock(resolved_destination):
        locked_destination = resolved_destination
        destination, resolved_destination = _validate_receipt_destination(
            destination, root
        )
        if resolved_destination != locked_destination:
            raise ReceiptValidationError("receipt_destination_changed_before_lock")
        unchanged, replaced_invalid = _receipt_conflict_state(
            destination,
            source_hash,
            expected_checkpoint,
            source_canonical_digest,
        )
        if unchanged:
            return {
                "installed": False,
                "unchanged": True,
                "replaced_invalid": False,
                "sha256": source_hash,
            }
        temporary = destination.with_name(
            f".{destination.name}.{uuid.uuid4().hex}.tmp"
        )
        try:
            shutil.copyfile(source, temporary)
            validate_hydration_receipt(temporary, expected_checkpoint)
            with temporary.open("rb+") as handle:
                os.fsync(handle.fileno())
            destination, resolved_destination = _validate_receipt_destination(
                destination, root
            )
            if resolved_destination != locked_destination:
                raise ReceiptValidationError(
                    "receipt_destination_changed_during_install"
                )
            # A second check closes the staging window between the first read
            # and os.replace for every installer sharing this destination lock.
            unchanged, replaced_invalid = _receipt_conflict_state(
                destination,
                source_hash,
                expected_checkpoint,
                source_canonical_digest,
            )
            if unchanged:
                return {
                    "installed": False,
                    "unchanged": True,
                    "replaced_invalid": False,
                    "sha256": source_hash,
                }
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    return {
        "installed": True,
        "unchanged": False,
        "replaced_invalid": replaced_invalid,
        "sha256": source_hash,
    }


def write_json_atomic(path: str | Path, payload: Mapping[str, Any]) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(
        f".{destination.name}.{uuid.uuid4().hex}.tmp"
    )
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination

@dataclass(frozen=True)
class Peer:
    name: str
    host: str
    user: str = "azureuser"
    ipc_dir: str = DEFAULT_IPC_DIR
    movy_runs_dir: str = DEFAULT_MOVY_RUNS_DIR

    @property
    def address(self) -> str:
        return f"{self.user}@{self.host}"

    @property
    def bus_path(self) -> str:
        return str(PurePosixPath(self.ipc_dir) / BUS_FILENAME)


def _validate_peer(peer: Peer) -> Peer:
    if (
        not re.fullmatch(r"[A-Za-z0-9_.:-]+", peer.host)
        or peer.host.startswith("-")
        or not re.fullmatch(r"[A-Za-z0-9_.-]+", peer.user)
        or peer.user.startswith("-")
    ):
        raise BridgeError(f"unsafe_peer_address:{peer.name}")
    for path in (peer.ipc_dir, peer.movy_runs_dir):
        pure = PurePosixPath(path)
        if not pure.is_absolute() or ".." in pure.parts or any(
            character in path for character in "\r\n\x00"
        ):
            raise BridgeError(f"unsafe_peer_path:{peer.name}:{path}")
    return peer

def load_bridge_config(
    config_path: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    local_peer: str | None = None,
    local_ipc_dir: str | None = None,
    local_movy_runs_dir: str | None = None,
    remote_ipc_dir: str | None = None,
    remote_movy_runs_dir: str | None = None,
) -> dict[str, Any]:
    env = dict(os.environ if environ is None else environ)
    selected_path = config_path or env.get("SHADOW_BRIDGE_CONFIG")
    data: dict[str, Any] = {}
    if selected_path:
        loaded = json.loads(Path(selected_path).read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise BridgeError("bridge_config_must_be_json_object")
        data = loaded
    raw_peers = data.get("peers", {})
    if not isinstance(raw_peers, dict):
        raise BridgeError("bridge_config_peers_must_be_object")
    peers: dict[str, Peer] = {}
    for name, default_host in DEFAULT_HOSTS.items():
        entry = raw_peers.get(name, raw_peers.get(name.lower(), {}))
        if isinstance(entry, str):
            entry = {"host": entry}
        if not isinstance(entry, dict):
            raise BridgeError(f"invalid_peer_config:{name}")
        address = str(
            env.get(f"SHADOW_BRIDGE_{name}")
            or env.get(f"SHADOW_BRIDGE_{name}_HOST")
            or entry.get("host")
            or default_host
        )
        configured_user = str(
            env.get(f"SHADOW_BRIDGE_{name}_USER")
            or entry.get("user")
            or env.get("SHADOW_BRIDGE_USER")
            or "azureuser"
        )
        if "@" in address:
            configured_user, address = address.rsplit("@", 1)
        ipc_dir = str(
            env.get(f"SHADOW_BRIDGE_{name}_IPC_DIR")
            or entry.get("ipc_dir")
            or env.get("SHADOW_IPC_DIR")
            or DEFAULT_IPC_DIR
        )
        movy_dir = str(
            env.get(f"SHADOW_BRIDGE_{name}_MOVY_RUNS_DIR")
            or entry.get("movy_runs_dir")
            or _resolve_shared_movy_runs_dir(_REPO_ROOT)
        )
        peers[name] = _validate_peer(
            Peer(name, address, configured_user, ipc_dir, movy_dir)
        )
    local_name = str(
        local_peer
        or env.get("SHADOW_BRIDGE_LOCAL_PEER")
        or data.get("local_peer")
        or "VM1"
    ).upper()
    if local_name not in peers:
        raise BridgeError(f"unsupported_local_peer:{local_name}")
    remote_name = "VM2" if local_name == "VM1" else "VM1"
    if local_ipc_dir:
        peers[local_name] = replace(peers[local_name], ipc_dir=local_ipc_dir)
    if local_movy_runs_dir:
        peers[local_name] = replace(
            peers[local_name], movy_runs_dir=local_movy_runs_dir
        )
    if remote_ipc_dir:
        peers[remote_name] = replace(peers[remote_name], ipc_dir=remote_ipc_dir)
    if remote_movy_runs_dir:
        peers[remote_name] = replace(
            peers[remote_name], movy_runs_dir=remote_movy_runs_dir
        )
    expected_raw = env.get("SHADOW_BRIDGE_EXPECTED_CHECKPOINT") or data.get(
        "expected_checkpoint"
    )
    return {
        "peers": peers,
        "local_peer": local_name,
        "remote_peer": remote_name,
        "ssh_key": env.get("SHADOW_BRIDGE_SSH_KEY") or data.get("ssh_key"),
        "remote_python": env.get("SHADOW_BRIDGE_REMOTE_PYTHON")
        or data.get("remote_python")
        or "python3",
        "connect_timeout_s": int(
            env.get("SHADOW_BRIDGE_CONNECT_TIMEOUT_S")
            or data.get("connect_timeout_s")
            or 15
        ),
        "operation_timeout_s": int(
            env.get("SHADOW_BRIDGE_OPERATION_TIMEOUT_S")
            or data.get("operation_timeout_s")
            or 180
        ),
        "expected_checkpoint": int(expected_raw) if expected_raw else None,
    }


def _error(stage: str, exc: BaseException) -> dict[str, str]:
    return {
        "stage": stage,
        "error_type": type(exc).__name__,
        "error": str(exc),
    }


def _new_report(config: Mapping[str, Any], dry_run: bool) -> dict[str, Any]:
    return {
        "schema_version": "pkg155.cross_node_bridge.v1",
        "started_at_utc": _utc_now(),
        "finished_at_utc": None,
        "status": "RUNNING",
        "ok": False,
        "dry_run": dry_run,
        "local_peer": config["local_peer"],
        "remote_peer": config["remote_peer"],
        "peers": {
            name: asdict(peer) for name, peer in config["peers"].items()
        },
        "counters": {
            "queue_rows_inserted": 0,
            "queue_rows_promoted_verified_e2": 0,
            "witness_rows_inserted": 0,
            "receipts_installed": 0,
            "receipts_unchanged": 0,
            "receipts_replaced_invalid": 0,
            "solver_witness_files_copied": 0,
            "crash_files_copied": 0,
            "static_kuzu_facts_files_copied": 0,
            "error_count": 0,
        },
        "merges": {},
        "errors": [],
        "e3": 0,
        "full_loop_accepted": False,
    }


def _add_merge_counters(report: dict[str, Any], merge: Mapping[str, Any]) -> None:
    for key in (
        "queue_rows_inserted",
        "queue_rows_promoted_verified_e2",
        "witness_rows_inserted",
    ):
        report["counters"][key] += int(merge.get(key, 0))


class BridgeRunner:
    def __init__(self, config: Mapping[str, Any]):
        self.config = config

    def ssh_options(self) -> list[str]:
        options = [
            "-o",
            "BatchMode=yes",
            "-o",
            f"ConnectTimeout={self.config['connect_timeout_s']}",
        ]
        if self.config.get("ssh_key"):
            options.extend(["-i", str(self.config["ssh_key"])])
        return options

    def _checked(
        self,
        command: Sequence[str],
        stage: str,
        input_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        try:
            completed = subprocess.run(
                list(command),
                input=input_text,
                text=True,
                capture_output=True,
                timeout=self.config["operation_timeout_s"],
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise BridgeError(f"{stage}_timeout:{exc}") from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise BridgeError(
                f"{stage}_exit_{completed.returncode}:{detail[-2000:]}"
            )
        return completed

    def ssh(
        self, peer: Peer, arguments: Sequence[str], input_text: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        return self._checked(
            ["ssh", *self.ssh_options(), peer.address, *arguments],
            "ssh",
            input_text,
        )

    def remote_script(
        self, peer: Peer, arguments: Sequence[str]
    ) -> subprocess.CompletedProcess[str]:
        source = Path(__file__).read_text(encoding="utf-8")
        return self.ssh(
            peer,
            [
                shlex.join(
                    [str(self.config["remote_python"]), "-", *arguments]
                )
            ],
            input_text=source,
        )

    def rsync(
        self, source: str, destination: str, extra: Sequence[str] = ()
    ) -> subprocess.CompletedProcess[str]:
        ssh_command = shlex.join(["ssh", *self.ssh_options()])
        return self._checked(
            [
                "rsync",
                "-az",
                "--ignore-existing",
                "--itemize-changes",
                "--timeout=30",
                *extra,
                "-e",
                ssh_command,
                source,
                destination,
            ],
            "rsync",
        )


def _remote_path(peer: Peer, path: str | PurePosixPath) -> str:
    return f"{peer.address}:{path}"


def _remove_remote_paths(
    runner: BridgeRunner, peer: Peer, paths: Sequence[str | PurePosixPath]
) -> None:
    if paths:
        runner.ssh(
            peer,
            [shlex.join(["rm", "-f", "--", *[str(path) for path in paths]])],
        )


def _parse_remote_json(completed: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if not lines:
        raise BridgeError("remote_script_empty_json_response")
    try:
        value = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        raise BridgeError(f"remote_script_invalid_json:{lines[-1][-500:]}") from exc
    if not isinstance(value, dict):
        raise BridgeError("remote_script_json_not_object")
    return value


def _database_stage(
    config: Mapping[str, Any], runner: BridgeRunner, report: dict[str, Any]
) -> None:
    local = config["peers"][config["local_peer"]]
    remote = config["peers"][config["remote_peer"]]
    token = uuid.uuid4().hex
    remote_export = PurePosixPath("/tmp") / f"shadow-bridge-{token}-export.sqlite3"
    remote_import = PurePosixPath("/tmp") / f"shadow-bridge-{token}-import.sqlite3"
    with tempfile.TemporaryDirectory(prefix="shadow-bridge-db-") as temporary:
        temp = Path(temporary)
        local_snapshot = temp / "local.premerge.sqlite3"
        remote_snapshot = temp / "remote.premerge.sqlite3"
        try:
            report["merges"]["local_backup"] = backup_sqlite(
                Path(local.ipc_dir) / BUS_FILENAME, local_snapshot
            )
            remote_backup = runner.remote_script(
                remote,
                ["--backup-only", remote.bus_path, str(remote_export)],
            )
            report["merges"]["remote_backup"] = _parse_remote_json(remote_backup)
            runner.rsync(_remote_path(remote, remote_export), str(remote_snapshot))
            local_merge = merge_sqlite_bus(
                Path(local.ipc_dir) / BUS_FILENAME,
                remote_snapshot,
                f"{remote.name}->{local.name}",
            )
            report["merges"][local_merge["label"]] = local_merge
            _add_merge_counters(report, local_merge)
            runner.rsync(str(local_snapshot), _remote_path(remote, remote_import))
            remote_merge = _parse_remote_json(
                runner.remote_script(
                    remote,
                    [
                        "--merge-only",
                        remote.bus_path,
                        str(remote_import),
                        f"{local.name}->{remote.name}",
                    ],
                )
            )
            report["merges"][remote_merge["label"]] = remote_merge
            _add_merge_counters(report, remote_merge)
        finally:
            _remove_remote_paths(runner, remote, [remote_export, remote_import])


def _receipt_stage(
    config: Mapping[str, Any], runner: BridgeRunner, report: dict[str, Any]
) -> None:
    local = config["peers"][config["local_peer"]]
    remote = config["peers"][config["remote_peer"]]
    expected = config["expected_checkpoint"]
    local_scan = scan_movy_root(local.movy_runs_dir, expected)
    report["errors"].extend(local_scan["errors"])
    remote_args = ["--scan-movy", remote.movy_runs_dir]
    if expected is not None:
        remote_args.extend(["--expected-checkpoint", str(expected)])
    remote_scan = _parse_remote_json(runner.remote_script(remote, remote_args))
    report["errors"].extend(remote_scan.get("errors", []))
    local_root = str(local_scan.get("root") or local.movy_runs_dir)
    remote_root = str(remote_scan.get("root") or remote.movy_runs_dir)
    # Reuse the evidence-resolved roots for the subsequent artifact stage too.
    # `config` is the mutable run-local mapping built by load_bridge_config.
    config["peers"][local.name] = replace(local, movy_runs_dir=local_root)
    config["peers"][remote.name] = replace(remote, movy_runs_dir=remote_root)
    report["peers"] = {
        name: asdict(peer) for name, peer in config["peers"].items()
    }
    report["resolved_movy_runs_dir"] = {
        local.name: local_root,
        remote.name: remote_root,
    }
    token = uuid.uuid4().hex
    remote_temporary: list[PurePosixPath] = []
    try:
        with tempfile.TemporaryDirectory(prefix="shadow-bridge-receipts-") as temp:
            temp_root = Path(temp)
            for index, entry in enumerate(local_scan["valid_receipts"]):
                relative = _safe_receipt_relative(entry["relative"])
                try:
                    runner.remote_script(
                        remote,
                        [
                            "--check-receipt-destination",
                            remote_root,
                            relative.as_posix(),
                        ],
                    )
                    remote_temp = PurePosixPath("/tmp") / (
                        f"shadow-bridge-{token}-{index}-receipt.json"
                    )
                    remote_temporary.append(remote_temp)
                    runner.rsync(
                        str(PurePosixPath(local_root) / relative),
                        _remote_path(remote, remote_temp),
                    )
                    args = [
                        "--install-receipt",
                        str(remote_temp),
                        str(PurePosixPath(remote_root) / relative),
                        "--receipt-root",
                        remote_root,
                    ]
                    if expected is not None:
                        args.extend(["--expected-checkpoint", str(expected)])
                    installed = _parse_remote_json(
                        runner.remote_script(remote, args)
                    )
                    _add_receipt_counters(report, installed)
                except Exception as exc:
                    report["errors"].append(_error(f"receipt_push:{relative}", exc))
            for index, entry in enumerate(remote_scan.get("valid_receipts", [])):
                relative = _safe_receipt_relative(str(entry["relative"]))
                staged = temp_root / f"remote-{index}.json"
                try:
                    validate_receipt_destination(
                        local_root, relative.as_posix()
                    )
                    runner.rsync(
                        _remote_path(
                            remote, PurePosixPath(remote_root) / relative
                        ),
                        str(staged),
                    )
                    installed = install_valid_receipt(
                        staged,
                        Path(local_root) / Path(*relative.parts),
                        expected,
                        local_root,
                    )
                    _add_receipt_counters(report, installed)
                except Exception as exc:
                    report["errors"].append(_error(f"receipt_pull:{relative}", exc))
    finally:
        _remove_remote_paths(runner, remote, remote_temporary)


def _add_receipt_counters(
    report: dict[str, Any], installed: Mapping[str, Any]
) -> None:
    if installed.get("installed"):
        report["counters"]["receipts_installed"] += 1
    if installed.get("unchanged"):
        report["counters"]["receipts_unchanged"] += 1
    if installed.get("replaced_invalid"):
        report["counters"]["receipts_replaced_invalid"] += 1


def _count_rsync_files(output: str, report: dict[str, Any]) -> None:
    for line in output.splitlines():
        if len(line) < 3 or line[0] not in "<>" or line[1] != "f":
            continue
        normalized = line.replace(chr(92), "/")
        if "/solver_witnesses/" in normalized:
            report["counters"]["solver_witness_files_copied"] += 1
        elif "/crashes/" in normalized:
            report["counters"]["crash_files_copied"] += 1
        elif "static_kuzu_facts." in normalized:
            report["counters"]["static_kuzu_facts_files_copied"] += 1


def _static_facts_destination(
    ipc_root: str | Path, source_node: str, *, create: bool = False
) -> Path:
    """Return a root-confined peer facts path without following file links."""
    if source_node.upper() not in DEFAULT_HOSTS:
        raise BridgeError(f"unsafe_static_facts_source_node:{source_node}")
    root = _lexical_absolute(ipc_root)
    try:
        resolved_root = root.resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise BridgeError(f"static_facts_ipc_root_unresolvable:{root}") from exc
    if not resolved_root.is_dir():
        raise BridgeError(f"static_facts_ipc_root_not_directory:{root}")
    destination = (
        root
        / "peer"
        / f"static_kuzu_facts.{source_node.lower()}.jsonl"
    )
    try:
        destination.resolve(strict=False).relative_to(resolved_root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise BridgeError(f"static_facts_destination_outside_root:{destination}") from exc
    if destination.parent.exists() and not destination.parent.is_dir():
        raise BridgeError(f"static_facts_peer_not_directory:{destination.parent}")
    if destination.is_symlink():
        raise BridgeError(f"static_facts_destination_is_symlink:{destination}")
    if destination.exists() and not destination.is_file():
        raise BridgeError(f"static_facts_destination_not_file:{destination}")
    if create:
        destination.parent.mkdir(exist_ok=True)
        return _static_facts_destination(root, source_node, create=False)
    return destination


def _static_facts_stage(
    config: Mapping[str, Any], runner: BridgeRunner, report: dict[str, Any]
) -> None:
    local = config["peers"][config["local_peer"]]
    remote = config["peers"][config["remote_peer"]]
    local_source = Path(local.ipc_dir) / STATIC_FACTS_FILENAME
    if not local_source.is_file():
        raise BridgeError(f"static_facts_source_missing:{local_source}")
    remote_source = PurePosixPath(remote.ipc_dir) / STATIC_FACTS_FILENAME
    remote_destination = (
        PurePosixPath(remote.ipc_dir)
        / "peer"
        / f"static_kuzu_facts.{local.name.lower()}.jsonl"
    )
    runner.remote_script(
        remote,
        [
            "--prepare-static-facts-destination",
            remote.ipc_dir,
            local.name,
        ],
    )
    pushed = runner.rsync(
        str(local_source), _remote_path(remote, remote_destination)
    )
    _count_rsync_files(pushed.stdout, report)
    local_destination = _static_facts_destination(
        local.ipc_dir, remote.name, create=True
    )
    pulled = runner.rsync(
        _remote_path(remote, remote_source), str(local_destination)
    )
    _count_rsync_files(pulled.stdout, report)


def _artifact_stage(
    config: Mapping[str, Any], runner: BridgeRunner, report: dict[str, Any]
) -> None:
    local = config["peers"][config["local_peer"]]
    remote = config["peers"][config["remote_peer"]]
    filters = [
        "--include=*/",
        "--include=solver_witnesses/***",
        "--include=crashes/***",
        "--exclude=*",
    ]
    pushed = runner.rsync(
        str(PurePosixPath(local.movy_runs_dir)) + "/",
        _remote_path(remote, PurePosixPath(remote.movy_runs_dir)) + "/",
        filters,
    )
    _count_rsync_files(pushed.stdout, report)
    pulled = runner.rsync(
        _remote_path(remote, PurePosixPath(remote.movy_runs_dir)) + "/",
        str(PurePosixPath(local.movy_runs_dir)) + "/",
        filters,
    )
    _count_rsync_files(pulled.stdout, report)


def run_bridge(config: Mapping[str, Any], dry_run: bool = False) -> dict[str, Any]:
    report = _new_report(config, dry_run)
    local = config["peers"][config["local_peer"]]
    if dry_run:
        scan = scan_movy_root(
            local.movy_runs_dir, config["expected_checkpoint"]
        )
        report["errors"].extend(scan["errors"])
        report["dry_run_plan"] = {
            "network_operations": 0,
            "database_mutations": 0,
            "resolved_local_movy_runs_dir": scan["root"],
            "valid_local_receipts": len(scan["valid_receipts"]),
            "would_sync": [
                "ipc_validation_queue",
                "ipc_smt_witnesses",
                RECEIPT_FILENAME,
                "peer/static_kuzu_facts.<node>.jsonl",
                "solver_witnesses/",
                "crashes/",
            ],
        }
    else:
        runner = BridgeRunner(config)
        for name, stage in (
            ("database", _database_stage),
            ("receipts", _receipt_stage),
            ("static_kuzu_facts", _static_facts_stage),
            ("movy_artifacts", _artifact_stage),
        ):
            try:
                stage(config, runner, report)
            except Exception as exc:
                report["errors"].append(_error(name, exc))
    report["counters"]["error_count"] = len(report["errors"])
    report["ok"] = not report["errors"]
    report["status"] = (
        "ERROR" if report["errors"] else ("DRY_RUN" if dry_run else "OK")
    )
    report["finished_at_utc"] = _utc_now()
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    parser.add_argument("--local-peer", choices=("VM1", "VM2", "vm1", "vm2"))
    parser.add_argument("--ipc-dir")
    parser.add_argument("--movy-runs-dir")
    parser.add_argument("--remote-ipc-dir")
    parser.add_argument("--remote-movy-runs-dir")
    parser.add_argument("--status-path")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--expected-checkpoint", type=int)
    parser.add_argument("--merge-only", nargs=3, metavar=("TARGET", "PEER", "LABEL"))
    parser.add_argument("--backup-only", nargs=2, metavar=("SOURCE", "DESTINATION"))
    parser.add_argument("--scan-movy", metavar="ROOT")
    parser.add_argument(
        "--install-receipt", nargs=2, metavar=("STAGED_SOURCE", "DESTINATION")
    )
    parser.add_argument("--receipt-root")
    parser.add_argument(
        "--check-receipt-destination", nargs=2, metavar=("ROOT", "RELATIVE")
    )
    parser.add_argument(
        "--prepare-static-facts-destination",
        nargs=2,
        metavar=("IPC_ROOT", "SOURCE_NODE"),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.backup_only:
            result = backup_sqlite(*args.backup_only)
            print(json.dumps(result, sort_keys=True))
            return 0
        if args.merge_only:
            result = merge_sqlite_bus(*args.merge_only)
            print(json.dumps(result, sort_keys=True))
            return 0
        if args.scan_movy:
            result = scan_movy_root(args.scan_movy, args.expected_checkpoint)
            print(json.dumps(result, sort_keys=True))
            return 0
        if args.check_receipt_destination:
            result = validate_receipt_destination(*args.check_receipt_destination)
            print(json.dumps(result, sort_keys=True))
            return 0
        if args.prepare_static_facts_destination:
            result = _static_facts_destination(
                args.prepare_static_facts_destination[0],
                args.prepare_static_facts_destination[1],
                create=True,
            )
            print(json.dumps({"destination": str(result)}, sort_keys=True))
            return 0
        if args.install_receipt:
            result = install_valid_receipt(
                args.install_receipt[0],
                args.install_receipt[1],
                args.expected_checkpoint,
                args.receipt_root,
            )
            print(json.dumps(result, sort_keys=True))
            return 0
        config = load_bridge_config(
            config_path=args.config,
            local_peer=args.local_peer,
            local_ipc_dir=args.ipc_dir,
            local_movy_runs_dir=args.movy_runs_dir,
            remote_ipc_dir=args.remote_ipc_dir,
            remote_movy_runs_dir=args.remote_movy_runs_dir,
        )
        if args.expected_checkpoint is not None:
            config["expected_checkpoint"] = args.expected_checkpoint
        report = run_bridge(config, dry_run=args.dry_run)
        if not args.dry_run:
            status_path = Path(
                args.status_path
                or os.environ.get("SHADOW_BRIDGE_STATUS_FILE")
                or str(
                    Path(config["peers"][config["local_peer"]].ipc_dir)
                    / STATUS_FILENAME
                )
            )
            write_json_atomic(status_path, report)
        print(json.dumps(report, sort_keys=True))
        return 0 if report["ok"] else 1
    except Exception as exc:
        print(json.dumps(_error("bridge_main", exc), sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
