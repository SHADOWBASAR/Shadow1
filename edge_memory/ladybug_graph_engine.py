"""LadybugDB 0.24.0 (lbug, MIT) L2 Embedded Multi-Graph & NaviX Vector Engine.

Replaces archived KuzuDB 0.11.3 in the active L2 hot-path while keeping all
existing ``kuzu_*`` archives untouched on disk (F-28).

Key capabilities:
- Full 4-Maps schema (Program, State, Economic, Causal) + Dual-Graph separation
  (ProtocolGraph vs ExecutionGraph).
- All 8 canonical Datalog CPG edges (A[target, source]-oriented):
  WRITES_SHARED, READS_FEED, GUARDS, UPGRADED_FROM, PINNED_TO, TAKES_CAP,
  CHECKS_SENDER, WRAPS_OBJECT (+ CALLS_CPG, TAINT_REACHES,
  PRODUCER_TO_PROPAGATOR, PROPAGATOR_TO_MONETIZER, TESTS_PROPERTY).
- Tritemporal 3-times contract (imported_at, describes_code_at,
  modeled_effect_lag), content_digest != run_id, and half-open validity
  intervals [first_affected, first_fixed) with automatic STALE marking.
- Native NaviX disk-backed HNSW vector index support (FLOAT[64] + FLOAT[1536])
  with honest cosine fallback when offline without the vector extension.
- Atomic Zero-JSON Apache Arrow IPC v2 publisher (private 0o700 .locks/,
  Write-Temp + fsync + os.replace()) compatible with rust_controller/kuzu_cache.rs.
- PKG-148 additive, idempotent migration of the historical Kuzu CFG/L2/W1-W10
  snapshot universe (Zero-JSON Arrow IPC, kuzu_l2_w1_w10_index.json,
  kuzu_cpg_projection.arrow, BigQuery/Neo4j/Kuzu-DB JSON exports and canonical
  AST/CFG/CPG bundles) into L2WTargetNode/CpgNode/AstNode/CfgBlock/TaintFlow
  with stable SHA-256 canonical_finding_key dedup (legacy blake3 aware), strict enrichment
  preservation and a persisted Writer->Reader->Effect migration receipt that a
  read-only connection can verify (MigrationReceiptNode).
- CR2 hardening: receipt_seq advances monotonically on every successful
  migration write (the receipt_id stays content-bound and stable), the
  migration's bundle ingest reuses the normalized merged CpgNode records
  instead of re-upserting the original bundle rows (nullable
  first_affected/first_fixed land as honest defaults), and a regular
  ingest_movy_repo_graph with stable ids and changed content refreshes
  code_text/content_digest/condition_expr/Taint payload fields while purely
  additive enrichment remains the _historical_migration contract.
- CR3 data-loss hardening: duplicate L2 W-target rows are no longer dropped
  whole -- still-empty display fields of the kept first record are filled from
  later duplicate rows (same or other source, non-empty values keep
  precedence), and every Arrow/Index/Summary/Projection source file is read
  exactly once as immutable bytes so the imported rows and the content_sha256
  provenance always bind to the same bytes (an atomic publisher swap between
  reads can no longer forge the receipt provenance).
- Hard pybind11 collision guard refusing to load ladybug when kuzu is already
  imported in the same Python process.
"""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import json
import math
import os
import pathlib
import re
import sqlite3
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

LADYBUG_VECTOR_DIM_CPG = 64
LADYBUG_VECTOR_DIM_SEMANTIC = 1536
LADYBUG_EXTENSIONS: tuple[str, ...] = ("vector", "fts", "algo", "json")
DEFAULT_LBUG_BUFFER_POOL_MB = 4096
MIN_LBUG_BUFFER_POOL_MB = 4096
MAX_LBUG_BUFFER_POOL_MB = 8192
LBUG_RECOVERY_MAX_ATTEMPTS = 3
LBUG_RECOVERY_RETRY_DELAY_SEC = 0.25
_MOVY_REPO_GRAPH_UPSERT_BATCH_SIZE = 2000
CANONICAL_DATALOG_EDGES: tuple[str, ...] = (
    "WRITES_SHARED",
    "READS_FEED",
    "GUARDS",
    "UPGRADED_FROM",
    "PINNED_TO",
    "TAKES_CAP",
    "CHECKS_SENDER",
    "WRAPS_OBJECT",
)
EXTENDED_FLOW_EDGES: tuple[str, ...] = (
    "CALLS_CPG",
    "TAINT_REACHES",
    "PRODUCER_TO_PROPAGATOR",
    "PROPAGATOR_TO_MONETIZER",
    "TESTS_PROPERTY",
)
ALL_CPG_EDGE_TYPES: tuple[str, ...] = CANONICAL_DATALOG_EDGES + EXTENDED_FLOW_EDGES

# PKG-145: AST/CFG/CPG parity tables and edges added next to the 4-Maps + 8+5 edges.
AST_CFG_CPG_NODE_TABLES: tuple[str, ...] = ("AstNode", "CfgBlock", "TaintFlow")
AST_CFG_CPG_EDGE_TYPES: tuple[str, ...] = (
    "AST_CHILD",
    "CFG_NEXT",
    "DATA_DEP",
    "CPG_CALLS",
    "CPG_ACQUIRES",
    "TAINT_SOURCE_OF",
    "TAINT_SINKS_INTO",
)
ALL_NODE_TABLES: tuple[str, ...] = (
    "ProgramNode",
    "StateObjectNode",
    "EconomicNode",
    "CpgNode",
    "SecurityProperty",
    "ExecutionRunNode",
    "DefectClass30",
) + AST_CFG_CPG_NODE_TABLES + (
    "CpgIngestionStateNode",
    "ProtocolNode",
    "ExecutionNode",
    "FunctionNode",
    "SharedObjectNode",
    "MoveModuleNode",
    "ContractNode",
    "StructNode",
    "MovyModuleNode",
    "MovyFunctionNode",
    "MovyStructNode",
    "DefectClassNode",
    "MissionTripletNode",
    "DualGraphNode",
    "DomainPatternNode",
    "PropertySpecTemplateNode",
    "CalibrationPairNode",
    "MultiDefectComboNode",
    "CogneeFeedbackNode",
    "CpgVectorNode",
    "VerificationNode",
    "HypothesisNode",
    "VerifiedBounty",
    "SophiaEpisode",
    "StoreProvenanceNode",
    "PropertySpecNode",
    "KnowledgeDecisionNode",
    "L2WTargetNode",
    "MigrationReceiptNode",
)
KUZU_SUPERSET_REL_TABLES: tuple[str, ...] = (
    "CallsEdge",
    "CALLS",
    "MutatesSharedEdge",
    "RequiresCapEdge",
    "CausalChainEdge",
    "VerifiedByEdge",
    "DualGraphEdge",
    "MovyCallsEdge",
    "MovyDefinesStructEdge",
)
CROSS_LAYER_REL_TABLES: tuple[str, ...] = (
    "AST_OF_FUNCTION",
    "CFG_OF_FUNCTION",
    "CPG_IMPLEMENTS_PROGRAM",
    "L2_EVIDENCE_FOR",
    "PATTERN_MATCHES_CPG",
)
ALL_REL_TABLES: tuple[str, ...] = (
    ALL_CPG_EDGE_TYPES + AST_CFG_CPG_EDGE_TYPES + KUZU_SUPERSET_REL_TABLES + CROSS_LAYER_REL_TABLES
)

KNOWLEDGE_STORE_NAMES: tuple[str, ...] = (
    "dokuwissen",
    "codewissen",
    "laufzeitwissen",
    "verifikationswissen",
    "graphwissen",
)

# PKG-148: canonical W1..W10 predicate keys (byte-identical parity with
# edge_memory/sync_unified_multi_graph.CANONICAL_W1_TO_W10_KEYS; duplicated
# locally so this engine never imports the heavy sync module).
CANONICAL_W1_TO_W10_KEYS: tuple[str, ...] = (
    "W1_UNCHECKED_SHARED_OBJECT",
    "W2_VERSION_GUARD",
    "W3_ORACLE_BOUNDARY",
    "W4_LAG_WINDOW_BREAKER",
    "W5_CAPABILITY_OWNERSHIP",
    "W6_CAPABILITY_LEAK",
    "W7_PRECISION_ARITHMETIC",
    "W8_REENTRANCY_HOT_POTATO",
    "W9_STALE_TAINT_FLOW",
    "W10_UPGRADE_STORAGE_MISMATCH",
)

# PKG-148: the historical Zero-JSON L2 W1..W10 Arrow IPC row contract
# (kuzu_l2_w1_w10.arrow / lbug_l2_w1_w10.arrow: 9 canonical string columns).
L2_ARROW_ROW_FIELDS: tuple[str, ...] = (
    "target",
    "module",
    "protocol",
    "defect_class",
    "w_predicate",
    "pattern_id",
    "category",
    "title",
    "relation_hint",
)
# Semantic identity fields of one historical L2 W-target finding (stable SHA-256 dedup).
L2_TARGET_KEY_FIELDS: tuple[str, ...] = ("w_predicate", "target", "module")
L2_MIGRATION_KIND = "kuzu_l2_w1_w10_to_ladybug"
L2_MIGRATION_RECEIPT_FILE = "lbug_l2_migration_receipt.json"
# The historical Kuzu artifact is the primary source (that is what this
# migration is for); the Ladybug mirror name is the seamless fallback and is
# never read in addition to the historical file.
L2_MIGRATION_ARROW_CANDIDATES: tuple[str, ...] = (
    "kuzu_l2_w1_w10.arrow",
    "lbug_l2_w1_w10.arrow",
)
# Receipt bookkeeping fields excluded from the receipt digest (they describe
# the writing act, not the migrated state); see read_migration_receipt.
MIGRATION_RECEIPT_DIGEST_EXCLUDED_FIELDS: tuple[str, ...] = (
    "written_at",
    "receipt_digest",
    "receipt_seq",
)
# PKG-148 schema isolation: canonical filename of the dedicated CPG store
# (default <memory_dir>/ladybug_cpg_v27.lbug; same convention as the
# orchestrator LADYBUG_DB_PATH resolution and rust_controller's
# storage_router).  A store carrying this name keeps exactly CPG_ALL_TABLES
# from ensure_v27_schema; the additive L2/migration tables below exist only
# where the migration actually writes them.
DEDICATED_CPG_STORE_FILENAME = "ladybug_cpg_v27.lbug"
# PKG-158: canonical persistent VM memory root (same convention as
# edge_memory/sync_unified_multi_graph.CANONICAL_VM_MEMORY_DIR; duplicated
# locally because this engine deliberately never imports the heavy sync module).
CANONICAL_VM_MEMORY_DIR = Path("/srv/shadow/prod/data/memory")


def resolve_dedicated_cpg_store_path(memory_dir: Path | str | None = None) -> Path:
    """Resolve the dedicated CPG store path on the canonical VM layout (PKG-158).

    Priority: SHADOW_LADYBUG_CPG_DB_PATH env > <memory_dir>/ladybug_cpg_v27.lbug
    > canonical VM root /srv/shadow/prod/data/memory/ladybug_cpg_v27.lbug.
    Pure path resolution; the store itself is only ever opened read-modify.
    """
    env_override = os.environ.get("SHADOW_LADYBUG_CPG_DB_PATH", "").strip()
    if env_override:
        override = Path(env_override).expanduser()
        if override.is_absolute():
            return override
        base = Path(memory_dir).expanduser() if memory_dir is not None else CANONICAL_VM_MEMORY_DIR
        return base / override
    base = Path(memory_dir) if memory_dir is not None else CANONICAL_VM_MEMORY_DIR
    return base / DEDICATED_CPG_STORE_FILENAME
L2_MIGRATION_NODE_TABLES: tuple[str, ...] = ("L2WTargetNode", "MigrationReceiptNode")


def resolve_ladybug_buffer_pool_mb(buffer_pool_mb: int | None = None) -> int:
    """Resolve the Ladybug buffer pool without changing explicit probe/test sizes.

    Production writers default to 4 GiB. ``SHADOW_LBUG_BUFFER_POOL_MB`` may
    select a value in the bounded 4..8 GiB range; malformed or out-of-range
    values fail closed instead of silently reproducing the buffer-pool OOM.
    Explicit positive values remain available for small read-only probes and
    isolated tests.
    """
    if buffer_pool_mb is not None:
        resolved = int(buffer_pool_mb)
        if resolved <= 0:
            raise ValueError("Ladybug buffer_pool_mb must be positive")
        return resolved
    raw = os.environ.get("SHADOW_LBUG_BUFFER_POOL_MB", "").strip()
    if not raw:
        return DEFAULT_LBUG_BUFFER_POOL_MB
    try:
        resolved = int(raw)
    except ValueError as exc:
        raise ValueError("SHADOW_LBUG_BUFFER_POOL_MB must be an integer") from exc
    if not MIN_LBUG_BUFFER_POOL_MB <= resolved <= MAX_LBUG_BUFFER_POOL_MB:
        raise ValueError(
            f"SHADOW_LBUG_BUFFER_POOL_MB must be between {MIN_LBUG_BUFFER_POOL_MB} "
            f"and {MAX_LBUG_BUFFER_POOL_MB} MiB"
        )
    return resolved


def _is_checkpoint_recovery_pending(exc: BaseException) -> bool:
    message = str(exc).lower()
    return "recovery" in message and "pending" in message


def import_ladybug_module() -> tuple[Any, str]:
    """Import LadybugDB preferring ``ladybug`` (0.24.0) before legacy ``real_ladybug``.

    Fails fast if ``kuzu`` is already loaded in this process to prevent the
    pybind11 C++ global ``Database`` symbol collision / segfault.
    """
    if "kuzu" in sys.modules:
        raise RuntimeError(
            "Refusing to import ladybug in the same Python process as kuzu "
            "(pybind11 C++ Database symbol collision). Use isolated subprocesses."
        )
    for mod_name in ("ladybug", "real_ladybug"):
        try:
            mod = __import__(mod_name)
            return mod, mod_name
        except ImportError:
            continue
    raise ImportError("Neither 'ladybug' (0.24.0+) nor 'real_ladybug' is installed.")
# =============================================================================
# PKG-160 P1-A: fair cross-process single-writer lock contract for Ladybug stores
# =============================================================================
# Exactly one active writer per Ladybug store. Base mutex stays the legacy flock
# file of edge_memory.tree_sitter_move_ingest.ladybug_writer_lock so legacy and new
# writers keep excluding each other on POSIX. On top: FIFO ticket queue, owner
# lease with pid/generation/heartbeat/commits, durable committed generation, stale
# owner + dead waiter recovery (lock metadata files ONLY -- never store/WAL, F-28),
# bounded fail-closed wait (no blanket 30s kill during legitimate write work).
# Windows note: private_flock is a no-op there, so legacy callers had NO real
# cross-process protection; the queue/owner protocol provides it for cooperating
# callers of ladybug_fair_writer_lock() on all platforms.
LADYBUG_WRITE_LOCK_NAME = "ladybug_cpg_v27.write.lock"
LADYBUG_WRITE_QUEUE_DIR_NAME = "ladybug_cpg_v27.write.queue"
LADYBUG_WRITE_OWNER_FILE_NAME = "ladybug_cpg_v27.write.owner"
LADYBUG_WRITE_GENERATION_FILE_NAME = "ladybug_cpg_v27.write.generation"
DEFAULT_LADYBUG_WRITER_MAX_WAIT_SECS = 900.0
DEFAULT_LADYBUG_WRITER_STALE_OWNER_SECS = 180.0
DEFAULT_LADYBUG_WRITER_HEARTBEAT_SECS = 15.0


class LadybugWriterLockError(RuntimeError):
    """Fail-closed fair-writer-lock error; never triggers DB/WAL mutation or reset."""

    def __init__(self, kind: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.kind = str(kind)
        self.details: Dict[str, Any] = dict(details)


def _ladybug_writer_pid_alive(pid: Any) -> bool:
    """Best-effort portable liveness check (never a reason to touch the store)."""
    try:
        pid_i = int(pid)
    except (TypeError, ValueError):
        return False
    if pid_i <= 0:
        return False
    if pid_i == os.getpid():
        return True
    if os.name == "nt":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        try:
            kernel32 = ctypes.windll.kernel32
        except Exception:
            return True
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid_i)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == STILL_ACTIVE
            return True
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid_i, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _ladybug_write_json_atomic(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            with contextlib.suppress(OSError):
                os.unlink(tmp)


def _ladybug_read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def _ladybug_queue_dir(lock_root: Path) -> Path:
    queue = Path(lock_root) / LADYBUG_WRITE_QUEUE_DIR_NAME
    queue.mkdir(parents=True, exist_ok=True)
    return queue


def _ladybug_queue_tickets(queue_dir: Path) -> List[str]:
    try:
        names = [p.name for p in queue_dir.iterdir() if p.is_file() and p.name.endswith(".ticket")]
    except OSError:
        return []
    return sorted(names)


def _ladybug_generation_value(lock_root: Path) -> int:
    raw = _ladybug_read_json(Path(lock_root) / LADYBUG_WRITE_GENERATION_FILE_NAME)
    if raw is not None:
        try:
            return max(0, int(raw.get("committed_generation", 0)))
        except (TypeError, ValueError):
            return 0
    try:
        return max(0, int((Path(lock_root) / LADYBUG_WRITE_GENERATION_FILE_NAME).read_text(encoding="utf-8", errors="ignore").strip() or 0))
    except (OSError, ValueError):
        return 0


def _ladybug_write_generation(lock_root: Path, value: int) -> None:
    _ladybug_write_json_atomic(
        Path(lock_root) / LADYBUG_WRITE_GENERATION_FILE_NAME,
        {"committed_generation": int(value), "updated_epoch": time.time()},
    )


class LadybugWriterLease:
    """Active single-writer lease handle (the one owner of a Ladybug store)."""

    def __init__(self, lock_root: Path, ticket: str) -> None:
        self.lock_root = Path(lock_root)
        self.ticket = str(ticket)
        self.acquired = False
        self.commits = 0
        self.generation = 0
        self._io_lock = threading.Lock()

    def _owner_payload(self) -> Dict[str, Any]:
        now = time.time()
        return {
            "owner_pid": os.getpid(),
            "ticket": self.ticket,
            "acquired_epoch": now,
            "heartbeat_epoch": now,
            "generation": self.generation,
            "commits": self.commits,
        }

    def refresh_heartbeat(self) -> bool:
        """Touch the owner lease so waiters see live progress (False when lost)."""
        if not self.acquired:
            return False
        owner_path = self.lock_root / LADYBUG_WRITE_OWNER_FILE_NAME
        with self._io_lock:
            current = _ladybug_read_json(owner_path)
            if current is None or current.get("ticket") != self.ticket:
                return False
            current["heartbeat_epoch"] = time.time()
            current["generation"] = self.generation
            current["commits"] = self.commits
            _ladybug_write_json_atomic(owner_path, current)
        return True

    def record_commit(self, note: str = "") -> int:
        """Advance the durable committed generation; readers verify freshness with it."""
        if not self.acquired:
            raise LadybugWriterLockError(
                "not_owner", "record_commit requires the active single writer lease"
            )
        with self._io_lock:
            owner_path = self.lock_root / LADYBUG_WRITE_OWNER_FILE_NAME
            current = _ladybug_read_json(owner_path)
            # PKG161-CODERABBIT: verify ownership BEFORE any durable write --
            # a released/lost lease must never bump the persisted generation.
            if current is None or current.get("ticket") != self.ticket:
                self.acquired = False
                raise LadybugWriterLockError(
                    "not_owner",
                    "record_commit refused: the writer lease is no longer owned by this ticket",
                )
            self.generation = _ladybug_generation_value(self.lock_root) + 1
            _ladybug_write_generation(self.lock_root, self.generation)
            self.commits += 1
            if current is not None and current.get("ticket") == self.ticket:
                current["heartbeat_epoch"] = time.time()
                current["generation"] = self.generation
                current["commits"] = self.commits
                if note:
                    current["last_commit_note"] = str(note)[:200]
                _ladybug_write_json_atomic(owner_path, current)
        return self.generation


def read_ladybug_writer_state(lock_root: Path | str) -> Dict[str, Any]:
    """Reader-side view of the fair single-writer contract (never opens the store)."""
    root = Path(lock_root)
    owner = _ladybug_read_json(root / LADYBUG_WRITE_OWNER_FILE_NAME)
    queue_dir = root / LADYBUG_WRITE_QUEUE_DIR_NAME
    tickets = _ladybug_queue_tickets(queue_dir) if queue_dir.is_dir() else []
    owner_pid = (owner or {}).get("owner_pid")
    return {
        "lock_root": str(root),
        "owner": owner,
        "owner_pid": owner_pid,
        "owner_alive": _ladybug_writer_pid_alive(owner_pid) if owner is not None else False,
        "queue_depth": len(tickets),
        "committed_generation": _ladybug_generation_value(root),
    }


def _ladybug_heartbeat_loop(
    lease: "LadybugWriterLease", stop_event: threading.Event, interval_secs: float
) -> None:
    while not stop_event.wait(max(0.05, float(interval_secs))):
        try:
            if not lease.refresh_heartbeat():
                return
        except Exception:
            return


def _ladybug_legacy_flock(lock_root: Path, *, blocking: bool):
    """Same base mutex file as the legacy ladybug_writer_lock (POSIX interop)."""
    from scripts.ops.monotonic_bus_and_lbug_sync import private_flock  # lazy: no import cycle

    return private_flock(Path(lock_root), LADYBUG_WRITE_LOCK_NAME, blocking=blocking)


@contextlib.contextmanager
def ladybug_fair_writer_lock(
    lock_root: Path | str,
    *,
    max_wait_secs: Optional[float] = None,
    stale_owner_secs: float = DEFAULT_LADYBUG_WRITER_STALE_OWNER_SECS,
    heartbeat_interval_secs: float = DEFAULT_LADYBUG_WRITER_HEARTBEAT_SECS,
    poll_interval_secs: float = 0.2,
):
    """Fair FIFO single-writer lock for a Ladybug store (PKG-160 P1-A).

    Contract (Writer -> Reader):
    - exactly one active writer per store: legacy flock base mutex on POSIX
      plus an O_EXCL-claimed owner lease everywhere (incl. Windows);
    - fair FIFO ticket queue instead of competing 30s timeout races;
    - no blanket 30s kill: waiters queue up to max_wait_secs (default 900s,
      env SHADOW_LADYBUG_WRITER_MAX_WAIT_SECS) while the owner heartbeats;
    - fail-closed LadybugWriterLockError on timeout / lost queue; stale-owner
      and dead-waiter recovery removes ONLY lock metadata files;
    - readers use read_ladybug_writer_state() for the live owner and the
      durable committed generation;
    - NEVER deletes or resets the store, WAL or checkpoints (F-28).
    """
    root = Path(lock_root)
    queue_dir = _ladybug_queue_dir(root)
    owner_path = root / LADYBUG_WRITE_OWNER_FILE_NAME
    if max_wait_secs is None:
        raw = os.environ.get("SHADOW_LADYBUG_WRITER_MAX_WAIT_SECS", "").strip()
        try:
            max_wait_secs = float(raw) if raw else DEFAULT_LADYBUG_WRITER_MAX_WAIT_SECS
        except ValueError:
            max_wait_secs = DEFAULT_LADYBUG_WRITER_MAX_WAIT_SECS
    deadline = time.monotonic() + max(0.0, float(max_wait_secs))
    poll = max(0.02, float(poll_interval_secs))

    seq = 0
    for name in _ladybug_queue_tickets(queue_dir):
        try:
            seq = max(seq, int(name.split(".", 1)[0]))
        except ValueError:
            continue
    ticket_id = f"{seq + 1:012d}.{uuid.uuid4().hex}"
    ticket_path = queue_dir / (ticket_id + ".ticket")
    _ladybug_write_json_atomic(
        ticket_path, {"pid": os.getpid(), "seq": seq + 1, "created_epoch": time.time()}
    )

    lease = LadybugWriterLease(root, ticket_id + ".ticket")
    flock_cm = None
    heartbeat_stop = threading.Event()
    heartbeat_thread: Optional[threading.Thread] = None
    acquired = False
    try:
        while True:
            tickets = _ladybug_queue_tickets(queue_dir)
            if (ticket_id + ".ticket") not in tickets:
                raise LadybugWriterLockError(
                    "queue_lost", "writer ticket vanished from the fair queue", ticket=ticket_id
                )
            if not tickets:
                raise LadybugWriterLockError(
                    "queue_lost", "fair writer queue drained unexpectedly", ticket=ticket_id
                )
            head = tickets[0]
            if head == ticket_id + ".ticket":
                flock_cm = _ladybug_legacy_flock(root, blocking=False)
                flock_acquired = bool(flock_cm.__enter__())
                if flock_acquired:
                    owner = _ladybug_read_json(owner_path)
                    if owner is not None and not _ladybug_writer_pid_alive(owner.get("owner_pid")):
                        # Stale owner (crashed writer): remove ONLY lease metadata,
                        # then retry the atomic O_EXCL claim on the next iteration.
                        with contextlib.suppress(OSError):
                            owner_path.unlink()
                        owner = None
                    elif owner is None and owner_path.exists():
                        # PKG161-CODERABBIT: a crash between the O_EXCL create and
                        # the payload write leaves an unreadable claim that would
                        # block every future writer forever.  Recover it ONLY after
                        # the stale window (lock metadata only -- never the store,
                        # WAL or checkpoints; F-28).
                        try:
                            age = time.time() - owner_path.stat().st_mtime
                        except OSError:
                            age = 0.0
                        if age > stale_owner_secs:
                            with contextlib.suppress(OSError):
                                owner_path.unlink()
                    if owner is None and not owner_path.exists():
                        # Atomic O_EXCL claim: on Windows private_flock is a no-op,
                        # so this is the real single-writer gate (no check-then-write
                        # TOCTOU between competing claimants).
                        lease.generation = _ladybug_generation_value(root)
                        try:
                            claim_fd = os.open(
                                str(owner_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600
                            )
                        except FileExistsError:
                            claim_fd = None  # another claimant won; keep queuing
                        if claim_fd is not None:
                            try:
                                with os.fdopen(claim_fd, "w", encoding="utf-8") as stream:
                                    json.dump(
                                        lease._owner_payload(), stream, sort_keys=True
                                    )
                                    stream.flush()
                                    os.fsync(stream.fileno())
                            except BaseException:
                                with contextlib.suppress(OSError):
                                    owner_path.unlink()
                                raise
                            lease.acquired = True
                            acquired = True
                            break
                    # Fresh foreign owner (or lost O_EXCL race): release the
                    # flock and keep queuing fairly.
                    with contextlib.suppress(Exception):
                        flock_cm.__exit__(None, None, None)
                    flock_cm = None
            else:
                head_path = queue_dir / head
                head_info = _ladybug_read_json(head_path)
                head_pid = (head_info or {}).get("pid") if head_info is not None else None
                try:
                    head_pid_i = int(head_pid) if head_pid is not None else None
                except (TypeError, ValueError):
                    head_pid_i = -1
                if (
                    head_info is not None
                    and head_pid_i is not None
                    and head_pid_i > 0
                    and head_pid_i != os.getpid()
                    and not _ladybug_writer_pid_alive(head_pid_i)
                ):
                    with contextlib.suppress(OSError):
                        head_path.unlink()
                    continue
            if time.monotonic() >= deadline:
                owner = _ladybug_read_json(owner_path)
                raise LadybugWriterLockError(
                    "timeout",
                    "fair Ladybug writer lock timed out (fail-closed; store untouched)",
                    ticket=ticket_id,
                    queue_head=head,
                    queue_depth=len(_ladybug_queue_tickets(queue_dir)),
                    owner_pid=(owner or {}).get("owner_pid"),
                    max_wait_secs=float(max_wait_secs),
                )
            time.sleep(poll)
        if heartbeat_interval_secs and heartbeat_interval_secs > 0:
            heartbeat_thread = threading.Thread(
                target=_ladybug_heartbeat_loop,
                args=(lease, heartbeat_stop, heartbeat_interval_secs),
                daemon=True,
                name="ladybug-writer-heartbeat-" + ticket_id,
            )
            heartbeat_thread.start()
        yield lease
    finally:
        heartbeat_stop.set()
        if heartbeat_thread is not None:
            heartbeat_thread.join(timeout=max(1.0, float(heartbeat_interval_secs) * 2))
        if acquired:
            current = _ladybug_read_json(owner_path)
            if current is not None and current.get("ticket") == lease.ticket:
                with contextlib.suppress(OSError):
                    owner_path.unlink()
            # PKG161-CODERABBIT: invalidate the lease on context exit so a
            # later record_commit() fails closed instead of writing without
            # ownership.
            lease.acquired = False
        if flock_cm is not None:
            with contextlib.suppress(Exception):
                flock_cm.__exit__(None, None, None)
        with contextlib.suppress(OSError):
            ticket_path.unlink()




# =============================================================================
# PKG-160 P1-A2: grounded graph-depth provenance contract
# =============================================================================
# Tree-Sitter syntax facts may ONLY produce AstNode/AST_CHILD and explicitly
# unverified CfgBlock records.  CFG_NEXT / DATA_DEP are accepted exclusively
# from grounded MoveScanner / Revela / compiler-IR / cpg_bundle evidence, and
# every taint fact (TaintFlow, TAINT_SOURCE_OF, TAINT_REACHES, TAINT_SINKS_INTO)
# exclusively from TreeTrace / IR / Skry -- always with a non-empty
# source_generation.  Ungrounded facts raise fail-closed; nothing is written,
# counted as productive, or reset (F-28).

LADYBUG_GROUNDED_DEPTH_TOOLS: frozenset = frozenset({
    "movescanner", "move-scanner", "move_scanner", "revela", "ir", "compiler",
    "move_compiler", "move-compiler", "movy-ir", "cpg_bundle", "cpg-bundle",
    "treetrace", "tree-tracer", "tree_tracer", "skry",
    # real upgrade-history sources (Move.lock pins / on-chain upgrade receipts)
    "move-lock", "move_lock", "onchain-upgrade", "on_chain_upgrade",
})
LADYBUG_GROUNDED_TAINT_TOOLS: frozenset = frozenset({
    "treetrace", "tree-tracer", "tree_tracer", "ir", "movy-ir", "skry",
})
W11_PREDICATE_VERSION = "W11-v1"
W11_STATUS_ROW_KEY = "__W11_STATUS__"
W11_PUBLIC_PACKAGE_ENTRY = "W11_PUBLIC_PACKAGE_ENTRY"
W11_GROUNDED_VISIBILITY_TOOLS: frozenset = frozenset({
    "move-ast-parser", "move-compiler", "move_compiler", "compiler", "movy-ir",
})


def compute_w11_row_content_digest(row: Dict[str, Any]) -> str:
    """Canonical semantic digest over exact persisted W11 row fields.

    ``w11_id``, ``imported_at`` and the digest itself are identities/metadata,
    not semantic inputs. Evidence is hashed as the complete stored STRING --
    never truncated -- so a fresh reader can recompute this value byte-for-byte.
    """
    def _text(value: Any) -> str:
        return "" if value is None else str(value)

    def _int(value: Any) -> int:
        return int(value) if type(value) is int else 0

    payload = {
        "predicate_version": _text(row.get("predicate_version")),
        "w_key": _text(row.get("w_key")),
        "module": _text(row.get("module")),
        "function": _text(row.get("function")),
        "status": _text(row.get("status")),
        "evidence": _text(row.get("evidence")),
        "provenance": _text(row.get("provenance")),
        "source_generation": _text(row.get("source_generation")),
        "source_revision": _text(row.get("source_revision")),
        "scope": _text(row.get("scope")),
        "package_digest": _text(row.get("package_digest")),
        "checkpoint_seq": _int(row.get("checkpoint_seq")),
        "source_path": _text(row.get("source_path")),
        "source_line": _int(row.get("source_line")),
        "visibility": _text(row.get("visibility")),
    }
    return hashlib.sha256(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()


def compute_w11_row_id(row: Dict[str, Any]) -> str:
    """Stable W11 identity; preserves the original public ID contract."""
    checkpoint = row.get("checkpoint_seq")
    checkpoint_value = int(checkpoint) if type(checkpoint) is int else 0
    return "W11-" + hashlib.sha256(
        "|".join([
            str(row.get("predicate_version") or W11_PREDICATE_VERSION),
            str(row.get("w_key") or ""),
            str(row.get("module") or ""),
            str(row.get("function") or ""),
            str(row.get("source_generation") or ""),
            str(row.get("package_digest") or ""),
            str(checkpoint_value),
        ]).encode("utf-8")
    ).hexdigest()[:20]


class UngroundedDepthFactError(ValueError):
    """A depth/taint fact lacks grounded provenance or source_generation (fail-closed)."""


def validate_depth_fact_provenance(kind: str, provenance: str, source_generation: str) -> None:
    """Enforce the grounded-evidence contract for one fact kind (PKG-160 P1-A2)."""
    tool = str(provenance or "").strip().lower()
    generation = str(source_generation or "").strip()
    if not generation:
        raise UngroundedDepthFactError(f"{kind}: source_generation is required")
    if not tool:
        raise UngroundedDepthFactError(f"{kind}: provenance tool is required")
    kind_u = str(kind or "").upper()
    allowed = LADYBUG_GROUNDED_TAINT_TOOLS if kind_u.startswith("TAINT") else LADYBUG_GROUNDED_DEPTH_TOOLS
    if tool not in allowed:
        raise UngroundedDepthFactError(
            f"{kind}: provenance '{provenance}' is not grounded (allowed: {sorted(allowed)}); "
            "tree-sitter syntax facts may never assert control-flow, dataflow or taint"
        )


def parse_move_lock_pinned_packages(lock_text: str) -> List[Dict[str, str]]:
    """Parse REAL Move.lock pinned-package blocks; never invents history.

    Returns one record per '[pinned.<environment>.<package_id>]' block:
    {package_id, environment, manifest_digest, revision, source_kind}.
    Blocks without a manifest_digest are skipped (honest, no heuristics).
    """
    import re as _re

    records: List[Dict[str, str]] = []
    header = _re.compile(r"^\[pinned\.([A-Za-z0-9_-]+)\.([A-Za-z0-9_:.-]+)\]\s*$")
    digest_re = _re.compile(r'^manifest_digest\s*=\s*"([0-9A-Fa-f]+)"')
    rev_re = _re.compile(r'(git|subdir|registry)\s*=\s*"([^"]+)"')
    current: Optional[Dict[str, str]] = None
    for raw_line in str(lock_text or "").splitlines():
        line = raw_line.strip()
        # PKG161-CODERABBIT: ANY TOML section header closes the previous pin
        # block, so a manifest_digest in a following non-pin section can never
        # be attributed to the previous package.
        if line.startswith("["):
            if current is not None and current.get("manifest_digest"):
                records.append(current)
            current = None
            match = header.match(line)
            if match is None:
                continue
            current = {
                "environment": match.group(1),
                "package_id": match.group(2),
                "manifest_digest": "",
                "revision": "",
                "source_kind": "pinned",
            }
            continue
        if current is None:
            continue
        digest_match = digest_re.match(line)
        if digest_match:
            current["manifest_digest"] = digest_match.group(1).upper()
            continue
        rev_match = rev_re.search(line)
        if rev_match and not current["revision"]:
            current["revision"] = rev_match.group(2)
    if current is not None and current.get("manifest_digest"):
        records.append(current)
    return records


def build_upgrade_entries_from_move_locks(
    snapshots: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build UPGRADED_FROM entries from an ordered series of real Move.lock snapshots.

    A package gets an upgrade entry only when it is pinned in at least two
    snapshots with DIFFERENT manifest digests -- no '*_v2' name heuristics, no
    invented digests.  Snapshots without real pinned digests contribute
    nothing; the result reports them as OPEN.
    """
    ordered: List[Dict[str, Any]] = []
    open_snapshots: List[str] = []
    for snapshot in snapshots or []:
        text = str(snapshot.get("text") or "")
        if not text and snapshot.get("path"):
            try:
                text = Path(snapshot["path"]).read_text(encoding="utf-8", errors="ignore")
            except OSError as exc:
                open_snapshots.append(f"{snapshot.get('path')}:{exc.__class__.__name__}")
                continue
        pinned = parse_move_lock_pinned_packages(text)
        if not pinned:
            open_snapshots.append(str(snapshot.get("path") or snapshot.get("source_generation") or "snapshot"))
            continue
        ordered.append({
            "source_generation": str(snapshot.get("source_generation") or ""),
            "source_revision": str(snapshot.get("revision") or ""),
            "pinned": pinned,
        })
    # PKG161-CODERABBIT: group by (package, environment) -- two environments
    # inside ONE snapshot are different pins, never an upgrade -- and pair
    # only entries from DIFFERENT snapshots.
    by_key: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for snap_index, snap in enumerate(ordered):
        for pinned in snap["pinned"]:
            by_key.setdefault((pinned["package_id"], pinned["environment"]), []).append({
                **pinned,
                "snapshot_index": snap_index,
                "source_generation": snap["source_generation"],
                "source_revision": snap["source_revision"],
            })
    entries: List[Dict[str, str]] = []
    open_packages: List[str] = []
    for (package_id, environment), history in sorted(by_key.items()):
        if len(history) < 2:
            open_packages.append(package_id)
            continue
        for older, newer in zip(history, history[1:]):
            if int(newer.get("snapshot_index", 0)) == int(older.get("snapshot_index", 0)):
                open_packages.append(package_id)  # same snapshot: never an upgrade
                continue
            if older["manifest_digest"] and newer["manifest_digest"] and older["manifest_digest"] != newer["manifest_digest"]:
                entries.append({
                    "package_id": package_id,
                    "from_manifest_digest": older["manifest_digest"],
                    "to_manifest_digest": newer["manifest_digest"],
                    "from_revision": older.get("revision") or older.get("source_revision") or "",
                    "to_revision": newer.get("revision") or newer.get("source_revision") or "",
                    "from_source_generation": older.get("source_generation") or "",
                    "to_source_generation": newer.get("source_generation") or "",
                })
            else:
                open_packages.append(package_id)
    return {
        "entries": entries,
        "open_snapshots": open_snapshots,
        "open_packages": sorted(set(open_packages)),
        "status": "SOURCED" if entries else "OPEN",
    }


def _extension_unavailable(exc: Exception) -> str:
    reason = " ".join(str(exc).split())[:220]
    return f"unavailable:{type(exc).__name__}:{reason}"


def _validated_graph_identifier(value: str, *, kind: str = "identifier") -> str:
    text = str(value).strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", text):
        raise ValueError(f"invalid Ladybug graph {kind}: {value!r}")
    return text


def map_pkg149_node_type(record: Dict[str, Any]) -> Optional[str]:
    """Resolve explicit PKG-149 source labels without collapsing distinct schemas.

    ``CanonicalFunction`` is a source contract, not a Ladybug table.  Movy
    provenance selects ``MovyFunctionNode``; all other canonical compiler or
    Tree-Sitter inputs select ``FunctionNode``.  The two defect tables remain
    intentionally distinct and the legacy ``DomainPattern`` label is rejected.
    """
    raw = str(
        record.get("node_type")
        or record.get("canonical_node_type")
        or record.get("schema_type")
        or ""
    ).strip()
    if raw == "DomainPattern":
        raise ValueError("DomainPattern is not a PKG-149 table; use DomainPatternNode")
    if raw in {"DefectClass30", "DefectClassNode", "DomainPatternNode"}:
        return raw
    if raw != "CanonicalFunction":
        return None
    provenance = " ".join(
        str(record.get(key) or "")
        for key in ("source_tool", "source_framework", "framework", "origin", "engine")
    ).lower()
    return "MovyFunctionNode" if "movy" in provenance else "FunctionNode"


def _normalize_vec(vec: Optional[Sequence[float]], dim: int) -> List[float]:
    if not vec:
        return [0.0] * dim
    out = [float(x) if math.isfinite(float(x)) else 0.0 for x in list(vec)[:dim]]
    if len(out) < dim:
        out.extend([0.0] * (dim - len(out)))
    return out


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return dot / (na * nb)


def _private_lock_dir(ipc_root: Path) -> Path:
    lock_dir = ipc_root / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    try:
        lock_dir.chmod(0o700)
    except OSError:
        pass
    return lock_dir


def _atomic_write_bytes(target: Path, data: bytes, *, lock_dir: Optional[Path] = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if lock_dir is not None:
        lock_dir.mkdir(parents=True, exist_ok=True)
        try:
            lock_dir.chmod(0o700)
        except OSError:
            pass
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(str(tmp_path), str(target))
        try:
            target.chmod(0o644)
        except OSError:
            pass
    except BaseException:
        with contextlib.suppress(OSError):
            tmp_path.unlink()
        raise


def _arrow_rows_to_ipc_bytes(rows: List[Dict[str, str]]) -> bytes:
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    schema = pa.schema(
        [
            ("target", pa.string()),
            ("module", pa.string()),
            ("protocol", pa.string()),
            ("defect_class", pa.string()),
            ("w_predicate", pa.string()),
            ("pattern_id", pa.string()),
            ("category", pa.string()),
            ("title", pa.string()),
            ("relation_hint", pa.string()),
        ]
    )
    tbl = pa.Table.from_pylist(rows, schema=schema)
    sink = pa.BufferOutputStream()
    with pa_ipc.new_stream(sink, schema) as writer:
        writer.write_table(tbl)
    return sink.getvalue().to_pybytes()


def _canonical_knowledge_bytes(path: Path, raw: bytes) -> bytes:
    """Normalize checkout CRLF to the manifest's canonical LF text bytes."""
    if path.suffix.lower() in {".json", ".jsonl", ".ndjson", ".sql", ".md", ".txt"}:
        return raw.replace(b"\r\n", b"\n")
    return raw


def _digest_canonical(obj: Any, algorithm: str = "") -> Tuple[str, str]:
    """Deterministic blake3 (honest sha256 fallback) digest over canonical JSON.

    Returns (hex_digest, algorithm) so every receipt records which algorithm
    produced it; a receipt recorded with blake3 never silently re-verifies as
    sha256 (E1/E2 honesty).
    """
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")
    if algorithm in ("", "blake3"):
        try:
            import blake3  # type: ignore

            return blake3.blake3(payload).hexdigest(), "blake3"
        except Exception:
            if algorithm == "blake3":
                raise RuntimeError(
                    "receipt was recorded with blake3 but the blake3 module is not importable here"
                )
    return hashlib.sha256(payload).hexdigest(), "sha256"


def _canonical_finding_identity(*, w_predicate: str, target: str, module: str = "") -> Tuple[str, str, str]:
    """Normalized semantic identity shared by current and historical key algorithms."""
    return (
        str(w_predicate or "").strip(),
        str(target or "").strip(),
        str(module or "").strip().lower(),
    )


def compute_canonical_finding_key(*, w_predicate: str, target: str, module: str = "") -> Tuple[str, str]:
    """Canonical stable SHA-256 finding key over one historical L2 W-target.

    Identity policy (PKG-148): a W1..W10 target finding is identified by
    (w_predicate, target, module) -- the predicate is the detector, the
    target is the code location and the module (case-insensitive, because the
    historical kuzu_l2_w1_w10_index.json publisher lower-cases modules)
    disambiguates equal target names.  pattern_id / defect_class / protocol
    are attributes of the finding, not identity, so the same finding exported
    by several historical snapshots deduplicates onto exactly one
    L2WTargetNode row.
    """
    identity = _canonical_finding_identity(w_predicate=w_predicate, target=target, module=module)
    material = dict(zip(L2_TARGET_KEY_FIELDS, identity))
    # Finding identity must not depend on whether the optional blake3 wheel is
    # installed.  Receipts may still use blake3; persisted finding keys do not.
    return _digest_canonical(material, "sha256")


def _coerce_bool_honest(value: Any, default: bool = False) -> bool:
    """Parse booleans without Python truthy-string traps ("False" -> False)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value if value is not None else "").strip().lower()
    if text in ("true", "1", "yes", "y"):
        return True
    if text in ("false", "0", "no", "n", "", "none", "null"):
        return False
    return bool(default)


def _optional_int(value: Any) -> Optional[int]:
    """Keep missing numeric export/bundle fields distinct from an explicit zero."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return int(value)


def _optional_bool(value: Any) -> Optional[bool]:
    """Keep missing boolean export fields distinct from an explicit false."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return _coerce_bool_honest(value)


def _int_or_default(value: Any, default: int) -> int:
    """Coerce nullable/blank numeric fields to the column default.

    Historical bundle/export records may carry an explicit ``null`` for
    first_affected/first_fixed; ``int(None)`` would raise a TypeError after
    partial migration writes, so a missing value lands as the honest default
    (0 / -1) exactly like the batched export upsert already does.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    return int(value)


def _upsert_assignments(
    label: str,
    fields: Sequence[str],
    record: Dict[str, Any],
    *,
    content_fields: Sequence[str] = (),
    historical: bool = False,
) -> List[str]:
    """Build the ON MATCH SET assignments for one node upsert.

    Metadata fields only fill empty stored values (additive enrichment).
    Content fields (AstNode code_text/content_digest, CfgBlock
    condition_expr/content_digest and the TaintFlow payload fields) follow
    the ingest mode: a REGULAR ingest with stable ids and changed content
    refreshes them -- an empty incoming value never erases stored payload --
    while the _historical_migration stays purely additive so independently
    enriched state always wins.
    """
    assignments: List[str] = []
    for field in fields:
        if field not in record:
            continue
        if field in content_fields and not historical:
            assignments.append(
                f"{label}.{field} = CASE WHEN ${field} IS NULL OR ${field} = '' "
                f"THEN {label}.{field} ELSE ${field} END"
            )
        else:
            assignments.append(
                f"{label}.{field} = CASE WHEN {label}.{field} IS NULL OR {label}.{field} = '' "
                f"THEN ${field} ELSE {label}.{field} END"
            )
    return assignments


def _read_arrow_ipc_rows(path: Path | str | bytes) -> List[Dict[str, Any]]:
    """Read an Arrow IPC stream OR file snapshot (read-only, memory-mapped).

    CR3 provenance: raw bytes are accepted so a caller that already read a
    publisher file once can parse the rows from exactly those immutable bytes
    (import and content digest then share one single read of the file).
    """
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    if isinstance(path, (bytes, bytearray)):
        raw = bytes(path)
        source = pa.BufferReader(raw)
        try:
            reader = (
                pa_ipc.open_file(source)
                if raw[:6] == b"ARROW1"
                else pa_ipc.open_stream(source)
            )
            return reader.read_all().to_pylist()
        finally:
            source.close()
    arrow_path = Path(path)
    with open(arrow_path, "rb") as magic_fh:
        magic = magic_fh.read(6)
    with pa.memory_map(str(arrow_path), "r") as src:
        reader = pa_ipc.open_file(src) if magic == b"ARROW1" else pa_ipc.open_stream(src)
        table = reader.read_all()
    return table.to_pylist()


def _normalize_l2_target_row(row: Any) -> Dict[str, str]:
    if not isinstance(row, dict):
        return {field: "" for field in L2_ARROW_ROW_FIELDS}
    return {field: str(row.get(field) or "").strip() for field in L2_ARROW_ROW_FIELDS}


def _load_json_any(value: Any) -> Any:
    """Accept an already-loaded object, raw bytes, or a read-only path to a JSON snapshot.

    CR3 provenance: raw bytes let a caller parse a publisher file from the
    same single immutable read that also produces its content digest.
    """
    if isinstance(value, (bytes, bytearray)):
        return json.loads(bytes(value))
    if isinstance(value, (str, Path)):
        with open(Path(value), "r", encoding="utf-8") as fh:
            return json.load(fh)
    return value


def _records_from_any(value: Any, id_field: str) -> List[Dict[str, Any]]:
    """Normalise list / id-keyed mapping / single-dict record forms."""
    if not value:
        return []
    if isinstance(value, dict):
        if value and all(isinstance(v, dict) for v in value.values()):
            records: List[Dict[str, Any]] = []
            for key, item in value.items():
                record = dict(item)
                if not str(record.get(id_field) or "").strip():
                    record[id_field] = str(key)
                records.append(record)
            return records
        return [value]
    return [item for item in value if isinstance(item, dict)]


def _l2_rows_from_index(index_obj: Any) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    """Expand a historical kuzu_l2_w1_w10_index.json into W-target rows + stats."""
    rows: List[Dict[str, str]] = []
    stats: Dict[str, Any] = {}
    if not isinstance(index_obj, dict):
        return rows, stats
    by_target = index_obj.get("by_target")
    entries = index_obj.get("entries")
    base: List[Tuple[str, Dict[str, Any]]] = []
    if isinstance(by_target, dict) and by_target:
        base = [(str(k), v) for k, v in by_target.items() if isinstance(v, dict)]
    elif isinstance(entries, list):
        base = [
            (str(entry.get("target") or ""), entry)
            for entry in entries
            if isinstance(entry, dict)
        ]
    for target_key, rec in sorted(base, key=lambda item: item[0]):
        target = str(rec.get("target") or target_key or "").strip()
        module = str(rec.get("module") or "").strip()
        function = str(rec.get("function") or "").strip()
        if not target and module and function:
            target = f"{module}::{function}"
        relations = sorted({str(r) for r in (rec.get("relations") or []) if str(r)})
        hints = [str(h) for h in (rec.get("hints") or []) if str(h)] or [""]
        for hint in hints:
            rows.append(
                {
                    "target": target,
                    "module": module,
                    "protocol": "",
                    "defect_class": "",
                    "w_predicate": hint,
                    "pattern_id": "",
                    "category": "kuzu_l2_w1_w10_index",
                    "title": target,
                    "relation_hint": "+".join(relations) if relations else "TARGETS",
                }
            )
    stat_block = index_obj.get("stats") if isinstance(index_obj.get("stats"), dict) else {}
    for key, value in (
        (
            "kuzu_nodes",
            stat_block.get("kuzu_nodes") if stat_block.get("kuzu_nodes") is not None else index_obj.get("kuzu_nodes"),
        ),
        (
            "kuzu_edges",
            stat_block.get("kuzu_edges") if stat_block.get("kuzu_edges") is not None else index_obj.get("kuzu_edges"),
        ),
        ("targets_indexed", stat_block.get("targets_indexed")),
        ("modules_indexed", stat_block.get("modules_indexed")),
        ("w1_w10_counts", index_obj.get("w1_w10_counts")),
        ("corpus_sha256", index_obj.get("corpus_sha256")),
    ):
        if value is not None:
            stats[key] = value
    return rows, stats


def _cpg_record_from_json_export(rec: Dict[str, Any]) -> Dict[str, Any]:
    """Map one historical CpgNode JSON export record (BigQuery/Neo4j/Kuzu dump).

    Tolerates the canonical Rust-parity form (node_id / protocol_name) and
    the legacy Movy form (cpg_id / protocol); the complete original record
    is preserved verbatim in legacy_export_json.
    """
    cpg_id = str(rec.get("node_id") or rec.get("cpg_id") or rec.get("id") or "").strip()
    vec = rec.get("cpg_vec_64")
    if not isinstance(vec, (list, tuple)):
        vec = rec.get("embedding")
    return {
        "cpg_id": cpg_id,
        "protocol": str(rec.get("protocol_name") or rec.get("protocol") or "").strip(),
        "module_id": str(rec.get("module_id") or rec.get("module_name") or rec.get("module") or "").strip(),
        "function_name": str(rec.get("function_name") or rec.get("function") or "").strip(),
        "node_type": str(rec.get("node_type") or rec.get("node_kind") or rec.get("kind") or "").strip(),
        # Missing is_entry (None) stays distinct from an explicit False so the
        # pre-upsert record merge can let an explicit True from another source
        # win instead of being blocked by a coerced default.
        "is_entry": _optional_bool(rec.get("is_entry")),
        "defect_tags": str(rec.get("defect_tags") or "").strip(),
        "content_digest": str(rec.get("content_digest") or "").strip(),
        "first_affected": _optional_int(rec.get("first_affected")),
        "first_fixed": _optional_int(rec.get("first_fixed")),
        "is_stale": _optional_bool(rec.get("is_stale")),
        "cpg_vec_64": list(vec) if isinstance(vec, (list, tuple)) else None,
        "legacy_export_json": json.dumps(rec, sort_keys=True, separators=(",", ":"), default=str),
    }


def _cpg_record_from_projection_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Map one kuzu_cpg_projection.arrow row (historical FLOAT[64] vectors)."""
    vec = row.get("embedding")
    if not isinstance(vec, (list, tuple)):
        vec = row.get("cpg_vec_64")
    return {
        "cpg_id": str(row.get("node_id") or row.get("vector_id") or "").strip(),
        "protocol": str(row.get("target_key") or row.get("target_name") or row.get("protocol") or "").strip(),
        "module_id": str(row.get("module_id") or "").strip(),
        "function_name": str(row.get("function_name") or "").strip(),
        "node_type": str(row.get("node_kind") or row.get("node_type") or "").strip(),
        "is_entry": _optional_bool(row.get("is_entry")),
        "defect_tags": str(row.get("defect_tags") or "").strip(),
        "content_digest": str(row.get("content_digest") or "").strip(),
        "first_affected": _optional_int(row.get("first_affected")),
        "first_fixed": _optional_int(row.get("first_fixed")),
        "is_stale": _optional_bool(row.get("is_stale")),
        "cpg_vec_64": [float(x) for x in vec] if isinstance(vec, (list, tuple)) else None,
        "legacy_export_json": json.dumps(row, sort_keys=True, separators=(",", ":"), default=str),
    }


def _merge_provenance_objects(*values: Any) -> List[Any]:
    """Flatten provenance arrays and deduplicate equivalent export objects.

    Stored values are JSON arrays, while incoming records can be objects,
    arrays, or JSON-encoded strings.  Canonical JSON supplies stable equality
    without changing the original object shape exposed to readers.
    """
    merged: List[Any] = []
    seen: set[str] = set()
    for value in values:
        if value is None or value == "":
            continue
        parsed = value
        if isinstance(parsed, str):
            try:
                parsed = json.loads(parsed)
            except json.JSONDecodeError:
                pass
        items = parsed if isinstance(parsed, list) else [parsed]
        for item in items:
            identity = json.dumps(item, sort_keys=True, separators=(",", ":"), default=str)
            if identity in seen:
                continue
            seen.add(identity)
            merged.append(item)
    return merged


def _provenance_json(*values: Any) -> str:
    return json.dumps(
        _merge_provenance_objects(*values),
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def _merge_cpg_records(earlier: Dict[str, Any], later: Dict[str, Any]) -> Dict[str, Any]:
    """Additively merge two historical records describing the same cpg_id.

    Non-empty earlier fields win; the later record only fills gaps and never
    erases anything.  is_entry uses honest OR (True is a strong claim, False
    only a weak default).  Both original provenance blobs are kept.
    """
    merged = dict(earlier)
    for field in ("protocol", "module_id", "function_name", "node_type", "defect_tags", "content_digest"):
        if not str(merged.get(field) or "").strip() and str(later.get(field) or "").strip():
            merged[field] = later[field]
    for field in ("first_affected", "first_fixed", "is_stale"):
        if merged.get(field) is None and later.get(field) is not None:
            merged[field] = later[field]
    # A missing is_entry (None) is filled by the later record's explicit value;
    # an explicit True always wins because True is a strong claim while a
    # missing/False value is only a weak default.
    if merged.get("is_entry") is None and later.get("is_entry") is not None:
        merged["is_entry"] = later["is_entry"]
    if not merged.get("cpg_vec_64") or (
        not any(float(x) for x in merged["cpg_vec_64"])
        and any(float(x) for x in (later.get("cpg_vec_64") or []))
    ):
        merged["cpg_vec_64"] = later.get("cpg_vec_64")
    if later.get("is_entry") is True:
        merged["is_entry"] = True
    sources = _merge_provenance_objects(
        merged.get("legacy_sources"),
        earlier.get("legacy_export_json"),
        later.get("legacy_export_json"),
    )
    if sources:
        merged["legacy_sources"] = sources
    merged.pop("legacy_export_json", None)
    return merged


class LadybugGraphEngine:
    """Embedded LadybugDB 0.24.0 L2 graph engine with 4-Maps, Dual-Graph, Tritemporal & NaviX."""

    def __init__(
        self,
        db_path: Path | str,
        *,
        buffer_pool_mb: int | None = None,
        max_num_threads: int = 4,
        read_only: bool = False,
        ensure_schema: bool = True,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lb_mod, self.backend_module_name = import_ladybug_module()
        self.backend_version = str(getattr(self.lb_mod, "__version__", "unknown"))
        self.read_only = bool(read_only)
        self._vector_ext_loaded = False
        self._vector_index_status: Dict[str, str] = {}
        self._fts_ext_loaded = False
        self._fts_index_status: Dict[str, str] = {}
        self._table_columns_cache: Dict[str, set[str]] = {}
        self.db = None
        self.conn = None
        self.recovery_open_attempts = 0
        self.recovery_retries = 0

        self.requested_buffer_pool_mb = resolve_ladybug_buffer_pool_mb(buffer_pool_mb)
        # Ladybug 0.24 needs additional metadata headroom for the 37-table
        # superset on the second write.  Keep read-only/small probes unchanged,
        # but never let a writer fail at 64 MiB merely because schema grew.
        self.buffer_pool_mb = (
            max(128, self.requested_buffer_pool_mb)
            if ensure_schema and not self.read_only
            else self.requested_buffer_pool_mb
        )
        kwargs: Dict[str, Any] = {
            "buffer_pool_size": self.buffer_pool_mb * 1024 * 1024,
            "max_num_threads": max(1, int(max_num_threads)),
        }
        if self.read_only:
            kwargs["read_only"] = True
        for attempt in range(LBUG_RECOVERY_MAX_ATTEMPTS):
            self.recovery_open_attempts = attempt + 1
            try:
                try:
                    self.db = self.lb_mod.Database(str(self.db_path), **kwargs)
                except TypeError:
                    self.db = self.lb_mod.Database(str(self.db_path))
                self.conn = self.lb_mod.Connection(self.db)
                if ensure_schema and not self.read_only:
                    self.ensure_v27_schema()
                break
            except Exception as exc:
                # A failed writer open/schema pass must not leak a native RW
                # handle into the next supervisor cycle or recovery attempt.
                self._close_native_handles()
                if (
                    _is_checkpoint_recovery_pending(exc)
                    and attempt + 1 < LBUG_RECOVERY_MAX_ATTEMPTS
                ):
                    self.recovery_retries += 1
                    time.sleep(LBUG_RECOVERY_RETRY_DELAY_SEC)
                    continue
                raise

    def close(self) -> None:
        conn = self.conn
        if conn is not None and not self.read_only:
            # Flush committed pages before releasing the only writer handle.
            # Cleanup remains best-effort; the next open still has bounded
            # recovery-pending retries and never falls back to a second writer.
            with contextlib.suppress(Exception):
                result = conn.execute("CHECKPOINT;")
                if result is not None and hasattr(result, "close"):
                    result.close()
        self._close_native_handles()

    def _close_native_handles(self) -> None:
        conn = self.conn
        db = self.db
        self.conn = None
        self.db = None
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.close()
        if db is not None:
            with contextlib.suppress(Exception):
                db.close()

    def __enter__(self) -> "LadybugGraphEngine":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def __del__(self) -> None:
        with contextlib.suppress(Exception):
            self.close()

    def _exec(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[List[Any]]:
        res = self.conn.execute(query, parameters=params) if params else self.conn.execute(query)
        rows: List[List[Any]] = []
        try:
            while res.has_next():
                rows.append(list(res.get_next()))
        finally:
            with contextlib.suppress(Exception):
                res.close()
        return rows

    def load_ladybug_extensions(
        self, extensions: Sequence[str] = LADYBUG_EXTENSIONS
    ) -> Dict[str, str]:
        """LOAD preinstalled extensions; never INSTALL from a runtime/read-only path."""
        statuses: Dict[str, str] = {}
        for extension in extensions:
            name = str(extension).strip().lower()
            if name not in LADYBUG_EXTENSIONS:
                raise ValueError(f"unsupported Ladybug extension: {extension}")
            try:
                self._exec(f"LOAD {name};")
                statuses[name] = "loaded"
            except Exception as exc:
                statuses[name] = _extension_unavailable(exc)
        self._extension_status = dict(statuses)
        if "vector" in statuses:
            self._vector_ext_loaded = statuses["vector"] == "loaded"
        if "fts" in statuses:
            self._fts_ext_loaded = statuses["fts"] == "loaded"
        return statuses

    def preinstall_extensions(
        self, extensions: Sequence[str] = LADYBUG_EXTENSIONS
    ) -> Dict[str, str]:
        """Explicit deployment-only INSTALL+LOAD helper (never called by queries)."""
        statuses: Dict[str, str] = {}
        for extension in extensions:
            name = str(extension).strip().lower()
            if name not in LADYBUG_EXTENSIONS:
                raise ValueError(f"unsupported Ladybug extension: {extension}")
            if self.read_only:
                statuses[name] = "unavailable:read_only_preinstall_forbidden"
                continue
            try:
                self._exec(f"INSTALL {name};")
                self._exec(f"LOAD {name};")
                statuses[name] = "loaded"
            except Exception as exc:
                statuses[name] = _extension_unavailable(exc)
        self._extension_status = dict(statuses)
        if "vector" in statuses:
            self._vector_ext_loaded = statuses["vector"] == "loaded"
        if "fts" in statuses:
            self._fts_ext_loaded = statuses["fts"] == "loaded"
        return statuses

    def project_graph(
        self,
        graph_name: str = "shadow_cpg_calls",
        *,
        node_tables: Sequence[str] = ("CpgNode",),
        rel_tables: Sequence[str] = ("CPG_CALLS",),
    ) -> Dict[str, Any]:
        """Create an in-memory PROJECT_GRAPH for algo, including read-only connections."""
        extensions = self.load_ladybug_extensions(("algo",))
        if extensions["algo"] != "loaded":
            return {
                "status": "UNCHECKED",
                "reason": extensions["algo"],
                "extensions": extensions,
                "result_count": None,
            }
        name = _validated_graph_identifier(graph_name, kind="projected graph name")
        nodes = [_validated_graph_identifier(v, kind="node table") for v in node_tables]
        rels = [_validated_graph_identifier(v, kind="relationship table") for v in rel_tables]
        if not nodes or not rels:
            raise ValueError("PROJECT_GRAPH requires at least one node and relationship table")
        try:
            self._exec(f"PROJECT GRAPH {name} ({', '.join(nodes + rels)});")
            status = "PROJECTED"
        except Exception as exc:
            if "already" not in str(exc).lower() or "exist" not in str(exc).lower():
                return {
                    "status": "UNCHECKED",
                    "reason": _extension_unavailable(exc),
                    "extensions": extensions,
                    "result_count": None,
                }
            status = "ALREADY_PROJECTED"
        return {
            "status": status,
            "graph_name": name,
            "node_tables": nodes,
            "rel_tables": rels,
            "extensions": extensions,
        }

    def run_graph_algorithm(
        self,
        algorithm: str,
        *,
        graph_name: str = "shadow_cpg_calls",
        node_tables: Sequence[str] = ("CpgNode",),
        rel_tables: Sequence[str] = ("CPG_CALLS",),
        id_column: str = "cpg_id",
        limit: int = 100,
    ) -> Dict[str, Any]:
        """Run PageRank, WCC or SCC on a projected graph with honest UNCHECKED status."""
        normalized = str(algorithm).strip().lower().replace("-", "_")
        specs = {
            "pagerank": ("PAGE_RANK", "rank"),
            "page_rank": ("PAGE_RANK", "rank"),
            "wcc": ("WEAKLY_CONNECTED_COMPONENTS", "group_id"),
            "weakly_connected_components": ("WEAKLY_CONNECTED_COMPONENTS", "group_id"),
            "scc": ("STRONGLY_CONNECTED_COMPONENTS", "group_id"),
            "strongly_connected_components": ("STRONGLY_CONNECTED_COMPONENTS", "group_id"),
        }
        if normalized not in specs:
            raise ValueError(f"unsupported Ladybug graph algorithm: {algorithm}")
        function_name, value_name = specs[normalized]
        projected = self.project_graph(
            graph_name, node_tables=node_tables, rel_tables=rel_tables
        )
        if projected.get("status") not in {"PROJECTED", "ALREADY_PROJECTED"}:
            return {
                "status": "UNCHECKED",
                "algorithm": function_name,
                "results": [],
                "result_count": None,
                "projection": projected,
            }
        column = _validated_graph_identifier(id_column, kind="node id column")
        try:
            rows = self._exec(
                f"CALL {function_name}('{graph_name}') "
                f"RETURN node.{column}, {value_name} "
                f"ORDER BY {value_name} DESC LIMIT $lim",
                {"lim": max(1, int(limit))},
            )
        except Exception as exc:
            return {
                "status": "UNCHECKED",
                "algorithm": function_name,
                "results": [],
                "result_count": None,
                "reason": _extension_unavailable(exc),
                "projection": projected,
            }
        results = []
        for row in rows:
            value = row[1]
            if value_name == "rank" and value is not None:
                value = float(value)
            elif value is not None:
                value = int(value)
            results.append({"node_id": row[0], value_name: value})
        return {
            "status": "OK",
            "algorithm": function_name,
            "results": results,
            "result_count": len(results),
            "projection": projected,
        }

    def query_cpg_graph_algorithms(self, *, limit: int = 100) -> Dict[str, Any]:
        """Convenience helper for the canonical CPG_CALLS PageRank/WCC/SCC projection."""
        return {
            name: self.run_graph_algorithm(name, limit=limit)
            for name in ("PageRank", "WCC", "SCC")
        }

    def ensure_v27_schema(self) -> None:
        """Idempotently create the full v27.0 4-Maps, Dual-Graph & 8+5 edge schema.

        PKG-148 schema isolation (fail-closed): the dedicated CPG store
        ('<memory_dir>/ladybug_cpg_v27.lbug') keeps exactly CPG_ALL_TABLES.
        The additive L2/migration tables are only created for non-dedicated
        (migration working) stores; the migration itself creates them on
        demand wherever it actually writes.
        """
        node_ddls = (
            """CREATE NODE TABLE IF NOT EXISTS ProgramNode(
                node_id STRING, kind STRING, package_key STRING, move_package_digest STRING,
                module_id STRING, function_name STRING, abilities_json STRING,
                imported_at STRING, describes_code_at STRING, modeled_effect_lag INT64,
                first_affected INT64, first_fixed INT64, content_digest STRING, is_stale BOOL,
                PRIMARY KEY(node_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS StateObjectNode(
                object_id STRING, object_kind STRING, owner_kind STRING,
                protocol STRING, version INT64, is_shared BOOL, imported_at STRING,
                PRIMARY KEY(object_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS EconomicNode(
                econ_id STRING, econ_kind STRING, protocol STRING, oracle_family STRING,
                tvl_usd DOUBLE, sink_distance INT64, imported_at STRING,
                PRIMARY KEY(econ_id)
            )""",
            f"""CREATE NODE TABLE IF NOT EXISTS CpgNode(
                cpg_id STRING, protocol STRING, module_id STRING, function_name STRING,
                defect_tags STRING, cpg_vec_64 FLOAT[{LADYBUG_VECTOR_DIM_CPG}],
                content_digest STRING, first_affected INT64, first_fixed INT64, is_stale BOOL,
                imported_at STRING, describes_code_at STRING,
                node_id STRING, protocol_name STRING, node_type STRING, is_entry BOOL,
                PRIMARY KEY(cpg_id)
            )""",
            f"""CREATE NODE TABLE IF NOT EXISTS SecurityProperty(
                prop_id STRING, class_id STRING, protocol STRING,
                semantic_vec_1536 FLOAT[{LADYBUG_VECTOR_DIM_SEMANTIC}], content_digest STRING,
                target_cpg_id STRING, imported_at STRING, describes_code_at STRING,
                first_affected INT64, first_fixed INT64, is_stale BOOL,
                PRIMARY KEY(prop_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS ExecutionRunNode(
                run_id STRING, tool_name STRING, evidence_grade STRING,
                verdict STRING, target_digest STRING, executed_at STRING,
                PRIMARY KEY(run_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS DefectClass30(
                class_id STRING, primary_channel STRING, causal_role STRING,
                PRIMARY KEY(class_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS AstNode(
                node_id STRING, cpg_node_id STRING, module_id STRING, function_name STRING,
                ast_kind STRING, code_text STRING, line_number INT64, content_digest STRING,
                PRIMARY KEY(node_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CfgBlock(
                block_id STRING, cpg_node_id STRING, module_id STRING, function_name STRING,
                block_kind STRING, condition_expr STRING, block_index INT64, content_digest STRING,
                PRIMARY KEY(block_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS TaintFlow(
                flow_id STRING, defect_class STRING, severity STRING, source STRING,
                sink STRING, taint_kind STRING, content_digest STRING,
                PRIMARY KEY(flow_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CpgIngestionStateNode(
                state_id STRING, source_digest STRING, files_digest STRING, aux_digest STRING,
                files_count INT64, aux_count INT64, updated_at STRING, PRIMARY KEY(state_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS ProtocolNode(
                id STRING, name STRING, package_address STRING, tvl_tier STRING,
                is_cross_protocol BOOL, content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS ExecutionNode(
                id STRING, tx_digest STRING, sender STRING, gas_used INT64, status STRING,
                content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS FunctionNode(
                id STRING, package_id STRING, module_name STRING, function_name STRING,
                is_entry BOOL, visibility STRING, content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS SharedObjectNode(
                id STRING, object_id STRING, struct_tag STRING, initial_version INT64,
                is_consensus_shared BOOL, content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MoveModuleNode(
                id STRING, package_id STRING, module_name STRING, is_verified BOOL,
                has_hot_potatoes BOOL, bytecode_hash STRING, content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS ContractNode(
                id STRING, package_id STRING, module_name STRING, file_path STRING,
                content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS StructNode(
                id STRING, package_id STRING, module_name STRING, struct_name STRING,
                fields STRING, content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MovyModuleNode(
                id STRING, package_id STRING, module_name STRING, is_verified BOOL,
                has_hot_potatoes BOOL, bytecode_hash STRING, content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MovyFunctionNode(
                id STRING, module_id STRING, package_id STRING, module_name STRING,
                function_name STRING, visibility STRING, is_entry BOOL, takes_mut_state BOOL,
                content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MovyStructNode(
                id STRING, package_id STRING, module_name STRING, struct_name STRING,
                fields STRING, content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS DefectClassNode(
                id STRING, class_id STRING, name STRING, primary_channel STRING,
                causal_role STRING, description STRING, content_digest STRING, PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MissionTripletNode(
                id STRING, tier STRING, channel STRING, producer STRING, propagator STRING,
                monetizer STRING, bounty_score DOUBLE, oracle_rule STRING, content_digest STRING,
                PRIMARY KEY(id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS DualGraphNode(
                node_id STRING, graph_plane STRING, map_layer STRING, node_label STRING,
                protocol_name STRING, package_version STRING, channel STRING, title STRING,
                properties_json STRING, content_sha256 STRING, content_digest STRING,
                source_path STRING, source_revision STRING, payload_json STRING,
                imported_at STRING, is_stale BOOL, PRIMARY KEY(node_id)
            )""",
            f"""CREATE NODE TABLE IF NOT EXISTS DomainPatternNode(
                pattern_id STRING, pattern_code STRING, category STRING, title STRING,
                entry_protocol STRING, module_name STRING, function_name STRING,
                triplet_channel STRING, move_defect_class STRING, severity STRING,
                formal_invariant STRING, target_cpg_id STRING, content_digest STRING,
                source_path STRING, source_revision STRING, payload_json STRING,
                imported_at STRING, describes_code_at STRING, first_affected INT64,
                first_fixed INT64, is_stale BOOL,
                semantic_vec_1536 FLOAT[{LADYBUG_VECTOR_DIM_SEMANTIC}], PRIMARY KEY(pattern_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS PropertySpecTemplateNode(
                template_id STRING, property_id STRING, template_name STRING, touch_channel STRING,
                move_defect_class STRING, transition_scope STRING, canonical_target_fn STRING,
                compiler_status STRING, content_digest STRING, source_path STRING,
                source_revision STRING, payload_json STRING, imported_at STRING, is_stale BOOL,
                PRIMARY KEY(template_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CalibrationPairNode(
                calibration_id STRING, protocol_name STRING, pattern_code STRING, template_id STRING,
                title STRING, vuln_package_digest STRING, patched_package_digest STRING,
                historical_loss_usd DOUBLE, patched_false_positive_count INT64,
                phase6_gate_passed BOOL, content_digest STRING, source_path STRING,
                source_revision STRING, payload_json STRING, imported_at STRING, is_stale BOOL,
                PRIMARY KEY(calibration_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MultiDefectComboNode(
                combo_id STRING, tier STRING, class_1_producer STRING, class_2_propagator STRING,
                class_3_monetizer STRING, triplet_signature STRING, shared_channel STRING,
                target_protocols STRING, combination_title STRING, linked_pattern_code STRING,
                linked_template_id STRING, bounty_quality_score DOUBLE, ucb1_bandit_score DOUBLE,
                content_digest STRING, source_path STRING, source_revision STRING,
                payload_json STRING, imported_at STRING, is_stale BOOL, PRIMARY KEY(combo_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CogneeFeedbackNode(
                insight_id STRING, strategy_arm STRING, failure_category STRING,
                ucb1_penalty_delta DOUBLE, consecutive_contradictions INT64,
                harness_repair_rule STRING, content_digest STRING, source_path STRING,
                source_revision STRING, payload_json STRING, imported_at STRING,
                is_stale BOOL, PRIMARY KEY(insight_id)
            )""",
            f"""CREATE NODE TABLE IF NOT EXISTS CpgVectorNode(
                vector_id STRING, node_kind STRING, source_id STRING, target_name STRING,
                function_name STRING, embedding FLOAT[{LADYBUG_VECTOR_DIM_CPG}],
                embedding_json STRING, defect_tags STRING, content_digest STRING,
                PRIMARY KEY(vector_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS VerificationNode(
                verification_id STRING, verdict STRING, content_digest STRING, is_stale BOOL,
                source_path STRING, payload_json STRING, PRIMARY KEY(verification_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS HypothesisNode(
                hypothesis_id STRING, claim STRING, content_digest STRING, is_stale BOOL,
                source_path STRING, payload_json STRING, PRIMARY KEY(hypothesis_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS VerifiedBounty(
                bounty_id STRING, protocol_name STRING, defect_class STRING, p_score DOUBLE,
                content_digest STRING, source_path STRING, source_revision STRING,
                payload_json STRING, imported_at STRING, is_stale BOOL, PRIMARY KEY(bounty_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS SophiaEpisode(
                episode_id STRING, topology_hash STRING, invariant_id STRING,
                target_descriptor STRING, verdict STRING, confidence DOUBLE,
                tokens_saved_estimate INT64, hit_count INT64, created_at STRING, notes STRING,
                cot_trajectory STRING, negative_cache BOOL, content_digest STRING,
                source_path STRING, source_revision STRING, payload_json STRING, is_stale BOOL,
                imported_at STRING, PRIMARY KEY(episode_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS StoreProvenanceNode(
                store_key STRING, host_id STRING, store_id STRING, role STRING,
                revision STRING, checkpoint INT64, digest STRING, updated_at STRING,
                source_generation STRING, source_path STRING, scope STRING,
                facts_written INT64, facts_rejected INT64, payload_json STRING,
                PRIMARY KEY(store_key)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS PropertySpecNode(
                property_id STRING, specification STRING, content_digest STRING,
                source_path STRING, is_stale BOOL, PRIMARY KEY(property_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS KnowledgeDecisionNode(
                decision_id STRING, decision STRING, target_id STRING, source_digest STRING,
                reason STRING, reader STRING, created_at STRING, evidence_grade STRING,
                content_digest STRING, PRIMARY KEY(decision_id)
            )""",
        )
        for ddl in node_ddls:
            self._exec(ddl)

        # PKG-145: migrate pre-existing temp DBs in place (no reset) so the
        # CpgNode compatibility columns exist before any upsert relies on them.
        self._migrate_cpg_node_compat_columns()
        self._migrate_superset_columns()
        self._table_columns_cache.clear()

        rel_ddls = (
            "CREATE REL TABLE IF NOT EXISTS WRITES_SHARED(FROM ProgramNode TO StateObjectNode, source_rev STRING, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS READS_FEED(FROM ProgramNode TO EconomicNode, oracle_family STRING, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS GUARDS(FROM ProgramNode TO ProgramNode, guard_kind STRING, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS UPGRADED_FROM(FROM ProgramNode TO ProgramNode, old_digest STRING, new_digest STRING, upgraded_at STRING)",
            "CREATE REL TABLE IF NOT EXISTS PINNED_TO(FROM ProgramNode TO StateObjectNode, checkpoint INT64)",
            "CREATE REL TABLE IF NOT EXISTS TAKES_CAP(FROM ProgramNode TO StateObjectNode, cap_type STRING)",
            "CREATE REL TABLE IF NOT EXISTS CHECKS_SENDER(FROM ProgramNode TO ProgramNode, acl_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS WRAPS_OBJECT(FROM StateObjectNode TO StateObjectNode, field_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS CALLS_CPG(FROM CpgNode TO CpgNode, call_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS TAINT_REACHES(FROM CpgNode TO CpgNode, sink_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS PRODUCER_TO_PROPAGATOR(FROM EconomicNode TO EconomicNode, weight DOUBLE)",
            "CREATE REL TABLE IF NOT EXISTS PROPAGATOR_TO_MONETIZER(FROM EconomicNode TO EconomicNode, weight DOUBLE)",
            "CREATE REL TABLE IF NOT EXISTS TESTS_PROPERTY(FROM ExecutionRunNode TO SecurityProperty, outcome STRING, is_stale BOOL)",
            "CREATE REL TABLE IF NOT EXISTS AST_CHILD(FROM AstNode TO AstNode, child_role STRING, child_index INT64)",
            "CREATE REL TABLE IF NOT EXISTS CFG_NEXT(FROM CfgBlock TO CfgBlock, branch_kind STRING, guard_expr STRING)",
            "CREATE REL TABLE IF NOT EXISTS DATA_DEP(FROM AstNode TO AstNode, var_name STRING, dep_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS CPG_CALLS(FROM CpgNode TO CpgNode, variable_name STRING)",
            "CREATE REL TABLE IF NOT EXISTS CPG_ACQUIRES(FROM CpgNode TO CpgNode)",
            "CREATE REL TABLE IF NOT EXISTS TAINT_SOURCE_OF(FROM CpgNode TO TaintFlow)",
            "CREATE REL TABLE IF NOT EXISTS TAINT_SINKS_INTO(FROM TaintFlow TO CpgNode)",
            "CREATE REL TABLE IF NOT EXISTS CallsEdge(FROM FunctionNode TO FunctionNode)",
            "CREATE REL TABLE IF NOT EXISTS CALLS(FROM FunctionNode TO FunctionNode, call_site STRING)",
            "CREATE REL TABLE IF NOT EXISTS MutatesSharedEdge(FROM FunctionNode TO SharedObjectNode)",
            "CREATE REL TABLE IF NOT EXISTS RequiresCapEdge(FROM FunctionNode TO SharedObjectNode)",
            "CREATE REL TABLE IF NOT EXISTS CausalChainEdge(FROM DefectClassNode TO DefectClassNode, causal_type STRING)",
            "CREATE REL TABLE IF NOT EXISTS VerifiedByEdge(FROM MissionTripletNode TO FunctionNode)",
            "CREATE REL TABLE IF NOT EXISTS DualGraphEdge(FROM DualGraphNode TO DualGraphNode, edge_id STRING, edge_type STRING, channel STRING, properties_json STRING)",
            "CREATE REL TABLE IF NOT EXISTS MovyCallsEdge(FROM MovyFunctionNode TO MovyFunctionNode, call_site STRING)",
            "CREATE REL TABLE IF NOT EXISTS MovyDefinesStructEdge(FROM MovyModuleNode TO MovyStructNode)",
            "CREATE REL TABLE IF NOT EXISTS AST_OF_FUNCTION(FROM AstNode TO CpgNode, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS CFG_OF_FUNCTION(FROM CfgBlock TO CpgNode, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS CPG_IMPLEMENTS_PROGRAM(FROM CpgNode TO ProgramNode, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS L2_EVIDENCE_FOR(FROM CpgNode TO SecurityProperty, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS PATTERN_MATCHES_CPG(FROM DomainPatternNode TO CpgNode, content_digest STRING)",
        )
        for ddl in rel_ddls:
            self._exec(ddl)

        # PKG-148 schema isolation (fail-closed): the dedicated CPG store
        # (ladybug_cpg_v27.lbug, any directory) keeps exactly CPG_ALL_TABLES.
        # The additive L2/migration tables belong to the migration context
        # and are created on demand by migrate_kuzu_l2_w1_w10_snapshot
        # wherever that migration actually writes.
        if self.db_path.name.lower() != DEDICATED_CPG_STORE_FILENAME:
            self._ensure_l2_migration_tables()

    def _ensure_l2_migration_tables(self) -> None:
        """Idempotently create the additive PKG-148 L2/migration node tables.

        Only two contexts may create these tables: ensure_v27_schema on
        non-dedicated (migration working) stores, and
        migrate_kuzu_l2_w1_w10_snapshot right before it writes -- the
        contexts that actually use them.  A dedicated CPG store therefore
        never receives them from a plain CPG writer, and no productive DB is
        opened to decide this (path-name convention only, mirroring
        rust_controller/src/storage_router.rs).
        """
        migration_node_ddls = (
            """CREATE NODE TABLE IF NOT EXISTS L2WTargetNode(
                canonical_finding_key STRING, target STRING, module STRING, protocol STRING,
                defect_class STRING, w_predicate STRING, pattern_id STRING, category STRING,
                title STRING, relation_hint STRING, source_kind STRING, source_revision STRING,
                migrated_at STRING, PRIMARY KEY(canonical_finding_key)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MigrationReceiptNode(
                receipt_id STRING, receipt_seq INT64, migration_kind STRING,
                source_revision STRING, receipt_digest STRING, digest_algorithm STRING,
                written_at STRING, receipt_json STRING, PRIMARY KEY(receipt_id)
            )""",
        )
        for ddl in migration_node_ddls:
            self._exec(ddl)
        self._table_columns_cache.clear()

    def _table_columns(self, table: str) -> set[str]:
        """Return the lower-cased column names of ``table`` (empty when unknown)."""
        cached = self._table_columns_cache.get(table)
        if cached is not None:
            return set(cached)
        columns: set[str] = set()
        try:
            rows = self._exec(f"CALL TABLE_INFO('{table}') RETURN *")
        except Exception:
            return columns
        for row in rows:
            if len(row) >= 2 and row[1] is not None:
                columns.add(str(row[1]).lower())
        if columns:
            self._table_columns_cache[table] = set(columns)
        return columns

    def _migrate_cpg_node_compat_columns(self) -> None:
        """Add the PKG-145 CpgNode compatibility columns to existing temp DBs.

        ``CREATE NODE TABLE IF NOT EXISTS`` never widens a pre-existing table, so
        a temp DB created before PKG-145 would silently lack ``node_id``,
        ``protocol_name``, ``node_type`` and ``is_entry``.  This performs an
        in-place ``ALTER TABLE ... ADD`` and backfills the mirrors so no reset is
        ever required (idempotent, read-only safe).  PKG-148 appends the
        historical-export provenance columns (``legacy_export_json``,
        ``migrated_at``) to CpgNode and TaintFlow the same additive way.
        """
        if self.read_only:
            return
        columns = self._table_columns("CpgNode")
        if not columns:
            return
        for name, col_type in (
            ("node_id", "STRING"),
            ("protocol_name", "STRING"),
            ("node_type", "STRING"),
            ("is_entry", "BOOL"),
            ("imported_at", "STRING"),
            ("describes_code_at", "STRING"),
            ("legacy_export_json", "STRING"),
            ("migrated_at", "STRING"),
        ):
            if name.lower() in columns:
                continue
            try:
                self._exec(f"ALTER TABLE CpgNode ADD {name} {col_type}")
            except Exception:
                continue
        with contextlib.suppress(Exception):
            self._exec(
                "MATCH (c:CpgNode) WHERE c.node_id IS NULL OR c.node_id = '' "
                "SET c.node_id = c.cpg_id"
            )
        with contextlib.suppress(Exception):
            self._exec(
                "MATCH (c:CpgNode) WHERE c.protocol_name IS NULL OR c.protocol_name = '' "
                "SET c.protocol_name = c.protocol"
            )
        # PKG-148: the historical-export provenance columns on TaintFlow.
        taint_columns = self._table_columns("TaintFlow")
        if taint_columns:
            for name, col_type in (("legacy_export_json", "STRING"), ("migrated_at", "STRING")):
                if name.lower() in taint_columns:
                    continue
                try:
                    self._exec(f"ALTER TABLE TaintFlow ADD {name} {col_type}")
                except Exception:
                    continue
        # The compatibility pass may have altered CpgNode/TaintFlow after
        # TABLE_INFO was cached; the superset pass must see those new columns.
        self._table_columns_cache.clear()

    def _migrate_superset_columns(self) -> None:
        """Additively widen pre-existing Kùzu/Ladybug tables (never reset).

        ``CREATE ... IF NOT EXISTS`` does not widen an existing table.  The
        v28 superset therefore uses explicit ``ALTER TABLE ... ADD`` for every
        later column its readers/writers rely on.  Missing columns are added
        once and the operation is idempotent on subsequent opens.
        """
        if self.read_only:
            return
        common_knowledge = (
            ("content_digest", "STRING"),
            ("source_path", "STRING"),
            ("source_revision", "STRING"),
            ("payload_json", "STRING"),
            ("imported_at", "STRING"),
            ("is_stale", "BOOL"),
        )
        required: Dict[str, Tuple[Tuple[str, str], ...]] = {
            "CpgNode": (("imported_at", "STRING"), ("describes_code_at", "STRING")),
            "SecurityProperty": (
                ("target_cpg_id", "STRING"),
                ("imported_at", "STRING"),
                ("describes_code_at", "STRING"),
                ("first_affected", "INT64"),
                ("first_fixed", "INT64"),
                ("is_stale", "BOOL"),
            ),
            "DomainPatternNode": common_knowledge + (
                ("target_cpg_id", "STRING"),
                ("describes_code_at", "STRING"),
                ("first_affected", "INT64"),
                ("first_fixed", "INT64"),
                ("semantic_vec_1536", f"FLOAT[{LADYBUG_VECTOR_DIM_SEMANTIC}]"),
            ),
            "PropertySpecTemplateNode": common_knowledge,
            "CalibrationPairNode": common_knowledge,
            "MultiDefectComboNode": common_knowledge,
            "DualGraphNode": common_knowledge,
            "CogneeFeedbackNode": common_knowledge,
            "SophiaEpisode": common_knowledge,
            "StoreProvenanceNode": (
                ("source_generation", "STRING"), ("source_path", "STRING"),
                ("scope", "STRING"), ("facts_written", "INT64"),
                ("facts_rejected", "INT64"), ("payload_json", "STRING"),
            ),
            "CpgVectorNode": (("content_digest", "STRING"),),
            "VerificationNode": (
                ("content_digest", "STRING"),
                ("is_stale", "BOOL"),
                ("source_path", "STRING"),
                ("source_revision", "STRING"),
                ("payload_json", "STRING"),
                ("imported_at", "STRING"),
            ),
            "HypothesisNode": (
                ("content_digest", "STRING"),
                ("is_stale", "BOOL"),
                ("source_path", "STRING"),
                ("payload_json", "STRING"),
            ),
            "VerifiedBounty": (
                *common_knowledge,
            ),
        }
        for table, columns_to_add in required.items():
            existing = self._table_columns(table)
            if not existing:
                raise RuntimeError(f"Ladybug superset table missing after DDL: {table}")
            for name, col_type in columns_to_add:
                if name.lower() in existing:
                    continue
                try:
                    self._exec(f"ALTER TABLE {table} ADD {name} {col_type}")
                except Exception as exc:
                    raise RuntimeError(
                        f"Ladybug additive schema migration failed for {table}.{name}"
                    ) from exc
                existing.add(name.lower())

    def upsert_program_node(self, node: Dict[str, Any]) -> None:
        self._exec(
            """MERGE (n:ProgramNode {node_id: $node_id})
               ON CREATE SET n.kind = $kind, n.package_key = $package_key,
                   n.move_package_digest = $move_package_digest,
                   n.module_id = $module_id, n.function_name = $function_name,
                   n.abilities_json = $abilities_json,
                   n.imported_at = $imported_at, n.describes_code_at = $describes_code_at,
                   n.modeled_effect_lag = $modeled_effect_lag,
                   n.first_affected = $first_affected, n.first_fixed = $first_fixed,
                   n.content_digest = $content_digest, n.is_stale = $is_stale
               ON MATCH SET n.package_key = $package_key,
                   n.move_package_digest = $move_package_digest,
                   n.module_id = $module_id, n.function_name = $function_name,
                   n.content_digest = $content_digest""",
            {
                "node_id": str(node["node_id"]),
                "kind": str(node.get("kind", "function")),
                "package_key": str(node.get("package_key", "")),
                "move_package_digest": str(node.get("move_package_digest", "")),
                "module_id": str(node.get("module_id", "")),
                "function_name": str(node.get("function_name", "")),
                "abilities_json": json.dumps(node.get("abilities", []), sort_keys=True),
                "imported_at": str(node.get("imported_at", "")),
                "describes_code_at": str(node.get("describes_code_at", "")),
                "modeled_effect_lag": int(node.get("modeled_effect_lag", 0)),
                "first_affected": int(node.get("first_affected", 0)),
                "first_fixed": int(node.get("first_fixed", -1)),
                "content_digest": str(node.get("content_digest", "")),
                "is_stale": bool(node.get("is_stale", False)),
            },
        )

    def upsert_state_object_node(self, obj: Dict[str, Any]) -> None:
        self._exec(
            """MERGE (o:StateObjectNode {object_id: $object_id})
               ON CREATE SET o.object_kind = $object_kind, o.owner_kind = $owner_kind,
                   o.protocol = $protocol, o.version = $version,
                   o.is_shared = $is_shared, o.imported_at = $imported_at
               ON MATCH SET o.protocol = $protocol""",
            {
                "object_id": str(obj["object_id"]),
                "object_kind": str(obj.get("object_kind", "SharedObject")),
                "owner_kind": str(obj.get("owner_kind", "shared")),
                "protocol": str(obj.get("protocol", "")),
                "version": int(obj.get("version", 0)),
                "is_shared": bool(obj.get("is_shared", True)),
                "imported_at": str(obj.get("imported_at", "")),
            },
        )

    def upsert_economic_node(self, econ: Dict[str, Any]) -> None:
        self._exec(
            """MERGE (e:EconomicNode {econ_id: $econ_id})
               ON CREATE SET e.econ_kind = $econ_kind, e.protocol = $protocol,
                   e.oracle_family = $oracle_family, e.tvl_usd = $tvl_usd,
                   e.sink_distance = $sink_distance, e.imported_at = $imported_at
               ON MATCH SET e.protocol = $protocol, e.oracle_family = $oracle_family""",
            {
                "econ_id": str(econ["econ_id"]),
                "econ_kind": str(econ.get("econ_kind", "LiquidityPool")),
                "protocol": str(econ.get("protocol", "")),
                "oracle_family": str(econ.get("oracle_family", "")),
                "tvl_usd": float(econ.get("tvl_usd", 0.0)),
                "sink_distance": int(econ.get("sink_distance", -1)),
                "imported_at": str(econ.get("imported_at", "")),
            },
        )

    def upsert_cpg_node(
        self, node: Dict[str, Any], *, _preserve_content_digest: bool = False
    ) -> None:
        """Idempotently upsert a CpgNode, keeping the PKG-145 compat mirrors in sync.

        ``cpg_id`` remains the PRIMARY KEY and every legacy field is preserved.
        The Rust-parity columns are kept aligned: ``cpg_id == node_id`` and
        ``protocol == protocol_name`` so the canonical Kùzu dict form
        (``node_id``/``protocol_name``/``node_type``/``is_entry``) and the legacy
        Movy form (``cpg_id``/``protocol``) both land in the same row.
        Nullable first_affected/first_fixed (an explicit ``None`` in a bundle
        or export record) land as the honest defaults 0/-1 instead of raising
        a TypeError after partial writes.
        """
        vec64 = _normalize_vec(node.get("cpg_vec_64"), LADYBUG_VECTOR_DIM_CPG)
        resolved_id = str(node.get("node_id") or node.get("cpg_id") or "")
        resolved_protocol = str(node.get("protocol_name") or node.get("protocol") or "")
        query = """MERGE (c:CpgNode {cpg_id: $cpg_id})
               ON CREATE SET c.protocol = $protocol, c.module_id = $module_id,
                   c.function_name = $function_name, c.defect_tags = $defect_tags,
                   c.cpg_vec_64 = $cpg_vec_64, c.content_digest = $content_digest,
                   c.first_affected = $first_affected, c.first_fixed = $first_fixed,
                   c.is_stale = $is_stale, c.node_id = $node_id,
                   c.protocol_name = $protocol_name, c.node_type = $node_type,
                   c.is_entry = $is_entry
               ON MATCH SET c.node_id = $node_id,
                   c.protocol = CASE WHEN c.protocol IS NULL OR c.protocol = '' THEN $protocol ELSE c.protocol END,
                   c.protocol_name = CASE WHEN c.protocol_name IS NULL OR c.protocol_name = '' THEN $protocol_name ELSE c.protocol_name END,
                   c.module_id = CASE WHEN c.module_id IS NULL OR c.module_id = '' THEN $module_id ELSE c.module_id END,
                   c.function_name = CASE WHEN c.function_name IS NULL OR c.function_name = '' THEN $function_name ELSE c.function_name END,
                   c.node_type = CASE WHEN c.node_type IS NULL OR c.node_type = '' THEN $node_type ELSE c.node_type END,
                   c.defect_tags = CASE WHEN c.defect_tags IS NULL OR c.defect_tags = '' THEN $defect_tags ELSE c.defect_tags END"""
        if _preserve_content_digest:
            query += (
                ", c.content_digest = CASE WHEN c.content_digest IS NULL OR c.content_digest = '' "
                "THEN $content_digest ELSE c.content_digest END"
            )
        elif "content_digest" in node:
            query += ", c.content_digest = $content_digest"
        self._exec(
            query,
            {
                "cpg_id": resolved_id,
                "protocol": resolved_protocol,
                "module_id": str(node.get("module_id", "")),
                "function_name": str(node.get("function_name", "")),
                "defect_tags": str(node.get("defect_tags", "")),
                "cpg_vec_64": vec64,
                "content_digest": str(node.get("content_digest", "")),
                "first_affected": _int_or_default(node.get("first_affected"), 0),
                "first_fixed": _int_or_default(node.get("first_fixed"), -1),
                "is_stale": bool(node.get("is_stale", False)),
                "node_id": resolved_id,
                "protocol_name": resolved_protocol,
                "node_type": str(node.get("node_type", "")),
                "is_entry": _coerce_bool_honest(node.get("is_entry")),
            },
        )

    def upsert_ast_node(self, node: Dict[str, Any], *, _historical_migration: bool = False) -> None:
        """Upsert an AstNode; content fields follow the ingest mode.

        A regular ingest refreshes code_text/content_digest on stable ids when
        the incoming record carries a non-empty value; the historical
        migration stays purely additive.  Metadata fields and the fill-once
        line_number never erase stored payload in either mode.
        """
        node_id = str(node.get("node_id") or node.get("id") or "").strip()
        if not node_id:
            return
        params = {
            "node_id": node_id,
            "cpg_node_id": str(node.get("cpg_node_id", "")),
            "module_id": str(node.get("module_id", "")),
            "function_name": str(node.get("function_name", "")),
            "ast_kind": str(node.get("ast_kind", "")),
            "code_text": str(node.get("code_text", "")),
            "line_number": _optional_int(node.get("line_number")),
            "content_digest": str(node.get("content_digest", "")),
        }
        query = """MERGE (a:AstNode {node_id: $node_id})
               ON CREATE SET a.cpg_node_id = $cpg_node_id, a.module_id = $module_id,
                   a.function_name = $function_name, a.ast_kind = $ast_kind,
                   a.code_text = $code_text, a.line_number = $line_number,
                   a.content_digest = $content_digest"""
        assignments = _upsert_assignments(
            "a",
            ("cpg_node_id", "module_id", "function_name", "ast_kind", "code_text", "content_digest"),
            node,
            content_fields=("code_text", "content_digest"),
            historical=_historical_migration,
        )
        if _optional_int(node.get("line_number")) is not None:
            assignments.append(
                "a.line_number = CASE WHEN a.line_number IS NULL THEN $line_number ELSE a.line_number END"
            )
        if assignments:
            query += " ON MATCH SET " + ", ".join(assignments)
        self._exec(query, params)

    def upsert_cfg_block(self, block: Dict[str, Any], *, _historical_migration: bool = False) -> None:
        """Upsert a CfgBlock; condition_expr/content_digest follow the ingest mode."""
        block_id = str(block.get("block_id") or block.get("id") or "").strip()
        if not block_id:
            return
        params = {
            "block_id": block_id,
            "cpg_node_id": str(block.get("cpg_node_id", "")),
            "module_id": str(block.get("module_id", "")),
            "function_name": str(block.get("function_name", "")),
            "block_kind": str(block.get("block_kind", "")),
            "condition_expr": str(block.get("condition_expr", "")),
            "block_index": _optional_int(block.get("block_index")),
            "content_digest": str(block.get("content_digest", "")),
        }
        query = """MERGE (b:CfgBlock {block_id: $block_id})
               ON CREATE SET b.cpg_node_id = $cpg_node_id, b.module_id = $module_id,
                   b.function_name = $function_name, b.block_kind = $block_kind,
                   b.condition_expr = $condition_expr, b.block_index = $block_index,
                   b.content_digest = $content_digest"""
        assignments = _upsert_assignments(
            "b",
            ("cpg_node_id", "module_id", "function_name", "block_kind", "condition_expr", "content_digest"),
            block,
            content_fields=("condition_expr", "content_digest"),
            historical=_historical_migration,
        )
        if _optional_int(block.get("block_index")) is not None:
            assignments.append(
                "b.block_index = CASE WHEN b.block_index IS NULL THEN $block_index ELSE b.block_index END"
            )
        if assignments:
            query += " ON MATCH SET " + ", ".join(assignments)
        self._exec(query, params)

    def upsert_taint_flow(self, flow: Dict[str, Any], *, _historical_migration: bool = False) -> None:
        """Upsert a TaintFlow; every payload field follows the ingest mode."""
        flow_id = str(flow.get("flow_id") or flow.get("id") or "").strip()
        if not flow_id:
            return
        params = {
            "flow_id": flow_id,
            "defect_class": str(flow.get("defect_class", "")),
            "severity": str(flow.get("severity", "")),
            "source": str(flow.get("source", "")),
            "sink": str(flow.get("sink", "")),
            "taint_kind": str(flow.get("taint_kind", "")),
            "content_digest": str(flow.get("content_digest", "")),
        }
        query = """MERGE (t:TaintFlow {flow_id: $flow_id})
               ON CREATE SET t.defect_class = $defect_class, t.severity = $severity,
                   t.source = $source, t.sink = $sink, t.taint_kind = $taint_kind,
                   t.content_digest = $content_digest"""
        assignments = _upsert_assignments(
            "t",
            ("defect_class", "severity", "source", "sink", "taint_kind", "content_digest"),
            flow,
            content_fields=("defect_class", "severity", "source", "sink", "taint_kind", "content_digest"),
            historical=_historical_migration,
        )
        if assignments:
            query += " ON MATCH SET " + ", ".join(assignments)
        self._exec(query, params)

    def link_writes_shared(self, program_id: str, object_id: str, source_rev: str = "", content_digest: str = "") -> None:
        self._exec(
            """MATCH (p:ProgramNode {node_id: $pid}), (o:StateObjectNode {object_id: $oid})
               MERGE (p)-[r:WRITES_SHARED]->(o)
               SET r.source_rev = $srev, r.content_digest = $dig""",
            {"pid": program_id, "oid": object_id, "srev": source_rev, "dig": content_digest},
        )

    def link_reads_feed(self, program_id: str, econ_id: str, oracle_family: str = "", content_digest: str = "") -> None:
        self._exec(
            """MATCH (p:ProgramNode {node_id: $pid}), (e:EconomicNode {econ_id: $eid})
               MERGE (p)-[r:READS_FEED]->(e)
               SET r.oracle_family = $ofam, r.content_digest = $dig""",
            {"pid": program_id, "eid": econ_id, "ofam": oracle_family, "dig": content_digest},
        )

    def link_econ_flow(self, rel_type: str, src_econ_id: str, dst_econ_id: str, weight: float = 1.0) -> None:
        if rel_type not in ("PRODUCER_TO_PROPAGATOR", "PROPAGATOR_TO_MONETIZER"):
            raise ValueError(f"Unsupported econ flow rel_type: {rel_type}")
        self._exec(
            f"""MATCH (a:EconomicNode {{econ_id: $src}}), (b:EconomicNode {{econ_id: $dst}})
                MERGE (a)-[r:{rel_type}]->(b)
                SET r.weight = $w""",
            {"src": src_econ_id, "dst": dst_econ_id, "w": float(weight)},
        )

    # ------------------------------------------------------------------
    # PKG-158: real graph-depth writers for the declared LadybugDB depth gap
    # (CFG_NEXT / DATA_DEP / TAINT_REACHES had no direct writer; UPGRADED_FROM
    # keeps its existing mark_stale_on_upgrade / skry-ingest writers). Every
    # linker is an append-only MERGE and never invents a missing endpoint.
    # ------------------------------------------------------------------

    def link_cfg_next(
        self,
        src_block_id: str,
        dst_block_id: str,
        *,
        branch_kind: str = "",
        guard_expr: str = "",
    ) -> bool:
        """Write one real CFG_NEXT edge between two existing CfgBlocks (PKG-158).

        Returns ``True`` when the edge was MERGEd; a missing endpoint is
        reported as ``False`` and never created as a side effect.
        """
        src = str(src_block_id or "").strip()
        dst = str(dst_block_id or "").strip()
        if not src or not dst:
            return False
        found = self._exec(
            "MATCH (a:CfgBlock {block_id: $s}), (b:CfgBlock {block_id: $d}) RETURN count(*)",
            {"s": src, "d": dst},
        )
        if not found or int(found[0][0]) < 1:
            return False
        self._exec(
            "MATCH (a:CfgBlock {block_id: $s}), (b:CfgBlock {block_id: $d}) "
            "MERGE (a)-[r:CFG_NEXT {branch_kind: $bk}]->(b) "
            "SET r.guard_expr = CASE WHEN $ge = '' THEN r.guard_expr ELSE $ge END",
            {"s": src, "d": dst, "bk": str(branch_kind or ""), "ge": str(guard_expr or "")},
        )
        return True

    def link_data_dep(
        self,
        src_node_id: str,
        dst_node_id: str,
        *,
        var_name: str = "",
        dep_kind: str = "",
    ) -> bool:
        """Write one real DATA_DEP edge between two existing AstNodes (PKG-158)."""
        src = str(src_node_id or "").strip()
        dst = str(dst_node_id or "").strip()
        if not src or not dst:
            return False
        found = self._exec(
            "MATCH (a:AstNode {node_id: $s}), (b:AstNode {node_id: $d}) RETURN count(*)",
            {"s": src, "d": dst},
        )
        if not found or int(found[0][0]) < 1:
            return False
        self._exec(
            "MATCH (a:AstNode {node_id: $s}), (b:AstNode {node_id: $d}) "
            "MERGE (a)-[r:DATA_DEP {var_name: $vn, dep_kind: $dk}]->(b)",
            {"s": src, "d": dst, "vn": str(var_name or ""), "dk": str(dep_kind or "")},
        )
        return True

    def link_taint_reaches(
        self,
        src_cpg_id: str,
        sink_cpg_id: str,
        *,
        sink_kind: str = "",
        historical_migration: bool = False,
    ) -> bool:
        """Write one real TAINT_REACHES edge between two existing CpgNodes (PKG-158).

        TAINT_REACHES was declared in the v27 schema but had no writer before
        PKG-158, so a dedicated CPG store could never hold a single edge of
        this type.  TAINT_SOURCE_OF/TAINT_SINKS_INTO keep their own linkers.
        """
        src = str(src_cpg_id or "").strip()
        dst = str(sink_cpg_id or "").strip()
        if not src or not dst:
            return False
        found = self._exec(
            "MATCH (a:CpgNode {cpg_id: $s}), (b:CpgNode {cpg_id: $d}) RETURN count(*)",
            {"s": src, "d": dst},
        )
        if not found or int(found[0][0]) < 1:
            return False
        if historical_migration:
            self._exec(
                "MATCH (a:CpgNode {cpg_id: $s}), (b:CpgNode {cpg_id: $d}) "
                "MERGE (a)-[r:TAINT_REACHES]->(b) "
                "SET r.sink_kind = CASE WHEN coalesce(r.sink_kind, '') = '' THEN $sk ELSE r.sink_kind END",
                {"s": src, "d": dst, "sk": str(sink_kind or "")},
            )
        else:
            self._exec(
                "MATCH (a:CpgNode {cpg_id: $s}), (b:CpgNode {cpg_id: $d}) "
                "MERGE (a)-[r:TAINT_REACHES]->(b) "
                "SET r.sink_kind = CASE WHEN $sk = '' THEN r.sink_kind ELSE $sk END",
                {"s": src, "d": dst, "sk": str(sink_kind or "")},
            )
        return True

    def query_active_nodes_for_version(self, package_key: str, version: int) -> List[Dict[str, Any]]:
        """Half-open interval filter: first_affected <= version < first_fixed (or open-ended -1)."""
        rows = self._exec(
            """MATCH (n:ProgramNode)
               WHERE n.package_key = $pkg
                 AND n.first_affected <= $ver
                 AND (n.first_fixed < 0 OR $ver < n.first_fixed)
               RETURN n.node_id, n.module_id, n.function_name, n.first_affected, n.first_fixed, n.is_stale, n.content_digest""",
            {"pkg": str(package_key), "ver": int(version)},
        )
        return [
            {
                "node_id": r[0],
                "module_id": r[1],
                "function_name": r[2],
                "first_affected": r[3],
                "first_fixed": r[4],
                "is_stale": bool(r[5]),
                "content_digest": r[6],
            }
            for r in rows
        ]

    def mark_stale_on_upgrade(self, old_digest: str, new_digest: str, upgraded_at: str = "") -> int:
        """Create UPGRADED_FROM lineage between versions and mark prior proofs STALE."""
        ts = upgraded_at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._exec(
            """MATCH (old_n:ProgramNode), (new_n:ProgramNode)
               WHERE old_n.move_package_digest = $old_d
                 AND new_n.move_package_digest = $new_d
                 AND old_n.node_id <> new_n.node_id
                 AND old_n.module_id = new_n.module_id
                 AND old_n.function_name = new_n.function_name
               MERGE (new_n)-[r:UPGRADED_FROM]->(old_n)
               SET r.old_digest = $old_d, r.new_digest = $new_d, r.upgraded_at = $ts""",
            {"old_d": old_digest, "new_d": new_digest, "ts": ts},
        )
        self._exec(
            "MATCH (n:ProgramNode) WHERE n.move_package_digest = $old_d SET n.is_stale = true",
            {"old_d": old_digest},
        )
        self._exec(
            "MATCH (c:CpgNode) WHERE c.content_digest = $old_d SET c.is_stale = true",
            {"old_d": old_digest},
        )
        self._exec(
            "MATCH (:ExecutionRunNode {target_digest: $old_d})-[t:TESTS_PROPERTY]->(:SecurityProperty) SET t.is_stale = true",
            {"old_d": old_digest},
        )
        self._exec(
            "MATCH (s:SecurityProperty) WHERE s.content_digest = $old_d SET s.is_stale = true",
            {"old_d": old_digest},
        )
        self._exec(
            "MATCH (:ExecutionRunNode {target_digest: $old_d})-[:TESTS_PROPERTY]->(s:SecurityProperty) "
            "SET s.is_stale = true",
            {"old_d": old_digest},
        )
        self._exec(
            "MATCH (v:VerificationNode) WHERE v.content_digest = $old_d SET v.is_stale = true",
            {"old_d": old_digest},
        )
        cnt_rows = self._exec(
            "MATCH (n:ProgramNode) WHERE n.move_package_digest = $old_d AND n.is_stale = true RETURN count(n)",
            {"old_d": old_digest},
        )
        return int(cnt_rows[0][0]) if cnt_rows else 0

    def invalidate_stale_on_upgrade(
        self, old_digest: str, new_digest: str, upgraded_at: str = ""
    ) -> int:
        """Invalidate every digest-bound proof after an upgrade, additively.

        This is the canonical PKG-148D name; ``mark_stale_on_upgrade`` remains
        as a backward-compatible alias.  No evidence row is deleted.
        """
        if not str(old_digest).strip() or not str(new_digest).strip():
            raise ValueError("old_digest and new_digest must be non-empty")
        if str(old_digest) == str(new_digest):
            raise ValueError("old_digest and new_digest must differ")
        return self.mark_stale_on_upgrade(old_digest, new_digest, upgraded_at)

    def ensure_vector_indexes(self) -> Dict[str, str]:
        """LOAD the preinstalled vector extension and create HNSW indexes on writers."""
        extensions = self.load_ladybug_extensions(("vector",))
        if extensions["vector"] != "loaded":
            msg = f"VECTOR_EXTENSION_UNAVAILABLE:{extensions['vector']}"
            self._vector_index_status = {"status": msg}
            return dict(self._vector_index_status)
        if self.read_only:
            return {"status": "SKIPPED_READ_ONLY", **extensions}

        statuses: Dict[str, str] = {"status": "VECTOR_EXTENSION_LOADED"}
        for table, idx_name, col in (
            ("CpgNode", "idx_cpg_vec64", "cpg_vec_64"),
            ("SecurityProperty", "idx_secprop_vec1536", "semantic_vec_1536"),
            ("DomainPatternNode", "idx_domain_pattern_vec1536", "semantic_vec_1536"),
        ):
            try:
                self._exec(
                    f"CALL CREATE_VECTOR_INDEX('{table}', '{idx_name}', '{col}', metric := 'cosine');"
                )
                statuses[idx_name] = "CREATED"
            except Exception as exc:
                err_txt = str(exc)
                if "already exists" in err_txt.lower():
                    statuses[idx_name] = "ALREADY_EXISTS"
                else:
                    try:
                        self._exec(
                            f"CALL CREATE_VECTOR_INDEX('{table}', '{idx_name}', ['{col}'], metric := 'cosine');"
                        )
                        statuses[idx_name] = "CREATED"
                    except Exception as exc2:
                        statuses[idx_name] = f"ERROR:{type(exc2).__name__}:{str(exc2)[:120]}"
        self._vector_index_status = statuses
        return dict(statuses)

    def ensure_hnsw_vector_indexes(self) -> Dict[str, str]:
        """Create native cosine HNSW indexes without fabricating embeddings."""
        return self.ensure_vector_indexes()

    def query_similar_cpg_nodes(
        self,
        query_vec_64: Sequence[float],
        *,
        top_k: int = 10,
        protocol_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Hybrid vector similarity search via NaviX HNSW or honest exact-cosine fallback."""
        qvec = _normalize_vec(query_vec_64, LADYBUG_VECTOR_DIM_CPG)
        extensions = self.load_ladybug_extensions(("vector",))
        if self._vector_ext_loaded:
            try:
                rows = self._exec(
                    """CALL QUERY_VECTOR_INDEX('CpgNode', 'idx_cpg_vec64', $qvec, $k)
                       RETURN node.cpg_id, node.protocol, node.module_id, node.function_name, distance
                       ORDER BY distance ASC""",
                    {"qvec": qvec, "k": max(1, int(top_k))},
                )
                hits = []
                for r in rows:
                    if protocol_filter and str(r[1]).lower() != protocol_filter.lower():
                        continue
                    hits.append(
                        {
                            "cpg_id": r[0],
                            "protocol": r[1],
                            "module_id": r[2],
                            "function_name": r[3],
                            "score": round(1.0 - float(r[4]), 6),
                        }
                    )
                return {"vector_backend": "navix_hnsw", "results": hits[:top_k]}
            except Exception:
                pass

        if extensions["vector"] == "loaded":
            native = self.query_array_cosine_similarity(
                qvec, top_k=top_k, protocol_filter=protocol_filter, _load_extension=False
            )
            if native.get("status") == "OK":
                return {
                    "vector_backend": "ladybug_array_cosine_similarity",
                    "results": native["results"],
                    "extensions": extensions,
                }

        # Honest exact cosine fallback over persisted FLOAT[64] vectors
        if protocol_filter:
            rows = self._exec(
                """MATCH (c:CpgNode) WHERE lower(c.protocol) = lower($prot)
                   RETURN c.cpg_id, c.protocol, c.module_id, c.function_name, c.cpg_vec_64""",
                {"prot": protocol_filter},
            )
        else:
            rows = self._exec(
                "MATCH (c:CpgNode) RETURN c.cpg_id, c.protocol, c.module_id, c.function_name, c.cpg_vec_64"
            )
        scored = []
        for r in rows:
            sim = _cosine_similarity(qvec, list(r[4] or []))
            scored.append(
                {
                    "cpg_id": r[0],
                    "protocol": r[1],
                    "module_id": r[2],
                    "function_name": r[3],
                    "score": round(sim, 6),
                }
            )
        scored.sort(key=lambda item: item["score"], reverse=True)
        return {"vector_backend": "exact_cosine_fallback", "results": scored[:top_k]}

    def query_array_cosine_similarity(
        self,
        query_vec_64: Sequence[float],
        *,
        top_k: int = 10,
        protocol_filter: Optional[str] = None,
        _load_extension: bool = True,
    ) -> Dict[str, Any]:
        """Run native ARRAY_COSINE_SIMILARITY without confusing unavailable with zero hits."""
        qvec = _normalize_vec(query_vec_64, LADYBUG_VECTOR_DIM_CPG)
        extensions = (
            self.load_ladybug_extensions(("vector",))
            if _load_extension
            else {"vector": "loaded" if self._vector_ext_loaded else "unavailable:not_loaded"}
        )
        if extensions["vector"] != "loaded":
            return {
                "status": "UNCHECKED",
                "backend": "ladybug_array_cosine_similarity",
                "results": [],
                "result_count": None,
                "reason": extensions["vector"],
            }
        where = "WHERE lower(c.protocol) = lower($prot)" if protocol_filter else ""
        params: Dict[str, Any] = {"qvec": qvec, "k": max(1, int(top_k))}
        if protocol_filter:
            params["prot"] = protocol_filter
        try:
            rows = self._exec(
                "MATCH (c:CpgNode) " + where + " "
                "RETURN c.cpg_id, c.protocol, c.module_id, c.function_name, "
                "ARRAY_COSINE_SIMILARITY(c.cpg_vec_64, $qvec) AS similarity "
                "ORDER BY similarity DESC LIMIT $k",
                params,
            )
        except Exception as exc:
            return {
                "status": "UNCHECKED",
                "backend": "ladybug_array_cosine_similarity",
                "results": [],
                "result_count": None,
                "reason": _extension_unavailable(exc),
            }
        results = [
            {
                "cpg_id": row[0],
                "protocol": row[1],
                "module_id": row[2],
                "function_name": row[3],
                "score": None if row[4] is None else float(row[4]),
            }
            for row in rows
        ]
        return {
            "status": "OK",
            "backend": "ladybug_array_cosine_similarity",
            "results": results,
            "result_count": len(results),
        }

    def query_wcoj_oracle_shared_cycles(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Multi-hop WCOJ query uniting oracle feeds, shared-object writes & economic flows."""
        rows = self._exec(
            """MATCH (feed:EconomicNode)<-[:READS_FEED]-(p:ProgramNode)-[:WRITES_SHARED]->(obj:StateObjectNode)
               RETURN p.node_id, p.module_id, p.function_name, feed.econ_id, feed.oracle_family, obj.object_id, obj.protocol
               LIMIT $lim""",
            {"lim": max(1, int(limit))},
        )
        out = [
            {
                "kind": "oracle_to_shared_write",
                "node_id": r[0],
                "module_id": r[1],
                "function_name": r[2],
                "oracle_id": r[3],
                "oracle_family": r[4],
                "object_id": r[5],
                "protocol": r[6],
            }
            for r in rows
        ]
        chain_rows = self._exec(
            """MATCH (prod:EconomicNode)-[:PRODUCER_TO_PROPAGATOR]->(prop:EconomicNode)-[:PROPAGATOR_TO_MONETIZER]->(mon:EconomicNode)
               RETURN prod.econ_id, prop.econ_id, mon.econ_id, mon.protocol
               LIMIT $lim""",
            {"lim": max(1, int(limit))},
        )
        for r in chain_rows:
            out.append(
                {
                    "kind": "producer_propagator_monetizer_chain",
                    "producer": r[0],
                    "propagator": r[1],
                    "monetizer": r[2],
                    "protocol": r[3],
                }
            )
        return out

    def _ensure_fts_bm25_indexes(self) -> Dict[str, str]:
        """Load Ladybug FTS and create lexical indexes, or report UNCHECKED."""
        extensions = self.load_ladybug_extensions(("fts",))
        if extensions["fts"] != "loaded":
            self._fts_index_status = {
                "status": "UNCHECKED",
                "reason": f"FTS_EXTENSION_UNAVAILABLE:{extensions['fts']}",
            }
            return dict(self._fts_index_status)
        if self.read_only:
            return {"status": "UNCHECKED", "reason": "READ_ONLY", **extensions}
        # Ladybug 0.24.0 on Windows blocks inside CREATE_FTS_INDEX even for a
        # one-row raw table.  Neither set_query_timeout nor interrupt() can
        # safely cancel that native call.  Fail closed instead of hanging the
        # single-writer process; other versions/platforms still use native FTS.
        if os.name == "nt" and self.backend_version.startswith("0.24"):
            self._fts_ext_loaded = False
            self._fts_index_status = {
                "status": "UNCHECKED",
                "reason": "FTS_CREATE_INDEX_UNSAFE_WINDOWS_LADYBUG_0_24",
            }
            return dict(self._fts_index_status)
        if self._fts_ext_loaded:
            if self._fts_index_status:
                return dict(self._fts_index_status)
        else:
            self._fts_index_status = {"status": "UNCHECKED", "reason": "FTS_NOT_LOADED"}
            return dict(self._fts_index_status)

        statuses: Dict[str, str] = {"status": "FTS_EXTENSION_LOADED"}
        for table, index_name, columns in (
            ("DomainPatternNode", "idx_domain_pattern_fts", ("pattern_code", "title", "formal_invariant")),
            ("CpgNode", "idx_cpg_fts", ("module_id", "function_name", "defect_tags")),
            ("SecurityProperty", "idx_security_property_fts", ("class_id", "protocol")),
        ):
            cols = "[" + ", ".join(f"'{col}'" for col in columns) + "]"
            try:
                self._exec(f"CALL CREATE_FTS_INDEX('{table}', '{index_name}', {cols});")
                statuses[index_name] = "CREATED"
            except Exception as exc:
                if "already exists" in str(exc).lower():
                    statuses[index_name] = "ALREADY_EXISTS"
                else:
                    statuses[index_name] = f"ERROR:{type(exc).__name__}:{str(exc)[:140]}"
        self._fts_index_status = statuses
        return dict(statuses)

    def query_fts_bm25(
        self,
        query_text: str,
        *,
        table: str = "DomainPatternNode",
        top_k: int = 10,
    ) -> Dict[str, Any]:
        """Run native FTS/BM25; never relabel a lexical fallback as BM25."""
        specs = {
            "DomainPatternNode": (
                "idx_domain_pattern_fts",
                "node.pattern_id, node.title, node.formal_invariant, score",
                "pattern_id",
            ),
            "CpgNode": (
                "idx_cpg_fts",
                "node.cpg_id, node.module_id, node.function_name, score",
                "cpg_id",
            ),
            "SecurityProperty": (
                "idx_security_property_fts",
                "node.prop_id, node.class_id, node.protocol, score",
                "prop_id",
            ),
        }
        if table not in specs:
            raise ValueError(f"unsupported FTS table: {table}")
        if not str(query_text).strip():
            raise ValueError("query_text must be non-empty")
        index_name, return_fields, id_field = specs[table]
        statuses = self._ensure_fts_bm25_indexes()
        index_status = statuses.get(index_name, "")
        if (
            not self._fts_ext_loaded
            or statuses.get("status") != "FTS_EXTENSION_LOADED"
            or index_status.startswith("ERROR")
        ):
            return {
                "status": "UNCHECKED",
                "backend": "ladybug_fts_bm25",
                "results": [],
                "index_status": statuses,
            }
        try:
            rows = self._exec(
                f"CALL QUERY_FTS_INDEX('{table}', '{index_name}', $query) "
                f"RETURN {return_fields} ORDER BY score DESC LIMIT $lim",
                {"query": str(query_text), "lim": max(1, int(top_k))},
            )
        except Exception as exc:
            return {
                "status": "UNCHECKED",
                "backend": "ladybug_fts_bm25",
                "results": [],
                "reason": f"FTS_QUERY_FAILED:{type(exc).__name__}:{str(exc)[:180]}",
            }
        return {
            "status": "OK",
            "backend": "ladybug_fts_bm25",
            "results": [
                {
                    id_field: row[0],
                    "field_1": row[1],
                    "field_2": row[2],
                    "score": float(row[3]),
                }
                for row in rows
            ],
        }

    def query_multi_hop_exploit_chains(
        self, max_hops: int = 5, *, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Execute native 3--5-hop joins over economic and CPG edge streams.

        Fixed-hop Ladybug joins avoid a Python/mock graph and preserve every
        intermediate node.  CPG queries cover homogeneous and alternating
        CALLS_CPG/TAINT_REACHES paths; economic queries extend the canonical
        PRODUCER_TO_PROPAGATOR -> PROPAGATOR_TO_MONETIZER chain.
        """
        max_hops = int(max_hops)
        if max_hops < 3 or max_hops > 5:
            raise ValueError("max_hops must be between 3 and 5")
        remaining = max(1, int(limit))
        out: List[Dict[str, Any]] = []

        def run(kind: str, label: str, key: str, edge_types: Tuple[str, ...]) -> None:
            nonlocal remaining
            if remaining <= 0:
                return
            hops = len(edge_types)
            pattern = ""
            for idx, edge_type in enumerate(edge_types):
                pattern += f"(n{idx}:{label})-[:{edge_type}]->"
            pattern += f"(n{hops}:{label})"
            returns = ", ".join(f"n{idx}.{key}" for idx in range(hops + 1))
            rows = self._exec(
                f"MATCH {pattern} RETURN {returns} LIMIT $lim",
                {"lim": remaining},
            )
            for row in rows:
                out.append(
                    {
                        "kind": kind,
                        "hops": hops,
                        "node_ids": [str(value) for value in row],
                        "edge_types": list(edge_types),
                        "query_backend": "ladybug_native_multi_join",
                    }
                )
            remaining = max(0, remaining - len(rows))

        for hops in range(3, max_hops + 1):
            # PKG161-CODERABBIT: cover BOTH call relations -- CALLS_CPG (repo
            # projection) and CPG_CALLS (bundle ingest) -- without double
            # counting (distinct edge types are distinct facts).
            sequences = set()
            for call_rel in ("CALLS_CPG", "CPG_CALLS"):
                sequences.add(tuple(call_rel for _ in range(hops)))
                sequences.add(tuple(call_rel if idx % 2 == 0 else "TAINT_REACHES" for idx in range(hops)))
                sequences.add(tuple("TAINT_REACHES" if idx % 2 == 0 else call_rel for idx in range(hops)))
            sequences.add(tuple("TAINT_REACHES" for _ in range(hops)))
            for sequence in sorted(sequences):
                run("cpg_exploit_chain", "CpgNode", "cpg_id", sequence)
            run(
                "economic_exploit_chain",
                "EconomicNode",
                "econ_id",
                ("PRODUCER_TO_PROPAGATOR",) + tuple(
                    "PROPAGATOR_TO_MONETIZER" for _ in range(hops - 1)
                ),
            )
        return out

    def ingest_movy_repo_graph(
        self,
        contracts: Optional[Any] = None,
        functions: Optional[Any] = None,
        calls: Optional[Any] = None,
        structs: Optional[Any] = None,
        skry_edges: Optional[Any] = None,
        source_generation: str = "",
        cpg_nodes: Optional[Any] = None,
        ast_nodes: Optional[Any] = None,
        cfg_blocks: Optional[Any] = None,
        taint_flows: Optional[Any] = None,
        ast_child_edges: Optional[Any] = None,
        cfg_next_edges: Optional[Any] = None,
        data_dep_edges: Optional[Any] = None,
        calls_cpg_edges: Optional[Any] = None,
        acquires_edges: Optional[Any] = None,
        taint_reaches_edges: Optional[Any] = None,
        _historical_migration: bool = False,
    ) -> Dict[str, Any]:
        """Ingest the orchestrator's validated Movy projection into LadybugDB.

        Function names are already package-bound by the orchestrator.  This method
        deliberately preserves those names instead of rebuilding them from local
        numeric IDs.  CALLS_CPG endpoints are never created as a side effect: a
        call is linked only when both CPG nodes already exist.

        The trailing ``cpg_nodes``/``ast_nodes``/``cfg_blocks``/``taint_flows`` and
        edge parameters are optional and backward compatible.  They accept the
        canonical Kùzu ``_extract_ast_cfg_cpg_bundle`` dict forms (id-keyed
        mappings or lists of dicts) without importing kùzu.  No edge is created
        with a detached endpoint: a missing endpoint is counted, never invented.
        The whole ingestion stays idempotent and ``source_generation``/
        ``content_digest`` bound.  A regular ingest refreshes the content
        fields (AstNode code_text/content_digest, CfgBlock
        condition_expr/content_digest and the TaintFlow payload fields) on
        stable ids when the incoming record carries a non-empty value; purely
        additive enrichment stays the ``_historical_migration`` contract, and
        independently enriched state (versions, vectors, tags, fill-once
        numbers) is protected in both modes.
        """
        digest = str(source_generation or "")
        # PKG161-CODERABBIT: taint facts on the PUBLIC entry need a non-empty
        # source_generation (fail-closed; grounded provenance goes through
        # ingest_cpg_depth_facts).  The PKG-148 historical migration of
        # already-grounded kuzu snapshots is the only exempt path.
        if (taint_flows or taint_reaches_edges) and not _historical_migration and not digest:
            raise UngroundedDepthFactError(
                "TAINT: ingest_movy_repo_graph requires a non-empty source_generation "
                "for taint facts; use ingest_cpg_depth_facts with grounded provenance "
                "(the historical PKG-148 migration is the only exempt path)"
            )
        stats: Dict[str, Any] = {
            "contracts_ingested": 0,
            "functions_ingested": 0,
            "calls_ingested": 0,
            "calls_skipped_missing_endpoint": 0,
            "structs_ingested": 0,
            "skry_writes_shared": 0,
            "skry_reads_feed": 0,
            "skry_takes_cap": 0,
            "skry_checks_sender": 0,
            "skry_guards": 0,
            "skry_wraps_object": 0,
            "skry_upgraded_from": 0,
            "skry_pinned_to": 0,
            "skry_edges_skipped_missing_endpoint": 0,
            "skry_edges_skipped_unsupported": 0,
            "cpg_nodes_ingested": 0,
            "ast_nodes_ingested": 0,
            "cfg_blocks_ingested": 0,
            "taint_flows_ingested": 0,
            "ast_child_edges_ingested": 0,
            "cfg_next_edges_ingested": 0,
            "data_dep_edges_ingested": 0,
            "cpg_calls_edges_ingested": 0,
            "cpg_acquires_edges_ingested": 0,
            "taint_reaches_edges_ingested": 0,
            "ast_child_edges_skipped_missing_endpoint": 0,
            "cfg_next_edges_skipped_missing_endpoint": 0,
            "data_dep_edges_skipped_missing_endpoint": 0,
            "cpg_calls_edges_skipped_missing_endpoint": 0,
            "cpg_acquires_edges_skipped_missing_endpoint": 0,
            "taint_reaches_edges_skipped_missing_endpoint": 0,
            "source_generation": digest,
        }
        # Nodes successfully written by this ingest are known edge endpoints.
        # Keep this cache ingest-local so unknown ids still fail closed via DB.
        existing_node_cache: set[tuple[str, str, str]] = set()

        def _package_from_module(module_id: str) -> str:
            value = str(module_id or "")
            for prefix in ("OBJ-SHARED-", "OBJ-FEED-", "OBJ-CAP-", "OBJ-INNER-", "STRUCT-"):
                if value.startswith(prefix):
                    value = value[len(prefix):]
                    break
            parts = value.split("::")
            return parts[0] if parts and parts[0] else ""

        contract_modules: List[str] = []
        for contract in contracts or []:
            if isinstance(contract, dict):
                c_name = str(contract.get("name") or contract.get("module_name") or "").strip()
                c_path = str(contract.get("path") or contract.get("file_path") or "")
            elif isinstance(contract, (list, tuple)) and len(contract) >= 2:
                c_name = str(contract[1] or "").strip()
                c_path = str(contract[2] or "") if len(contract) > 2 else ""
            else:
                continue
            if not c_name:
                continue
            node_id = f"MOD-{c_name}"
            self.upsert_program_node(
                {
                    "node_id": node_id,
                    "kind": "AST_MODULE",
                    "package_key": _package_from_module(c_name),
                    "move_package_digest": digest,
                    "module_id": c_name,
                    "function_name": "",
                    "abilities": [],
                    "describes_code_at": c_path,
                    "content_digest": digest,
                }
            )
            contract_modules.append(c_name)
            stats["contracts_ingested"] += 1

        # Aliases are used only to resolve calls to nodes ingested above.  Short
        # names become ambiguous (and therefore unusable) across packages.
        aliases: Dict[str, str] = {}
        ambiguous_aliases: set[str] = set()

        def _add_alias(alias: str, cpg_id: str) -> None:
            alias = str(alias or "").strip()
            if not alias or alias in ambiguous_aliases:
                return
            previous = aliases.get(alias)
            if previous is not None and previous != cpg_id:
                aliases.pop(alias, None)
                ambiguous_aliases.add(alias)
            else:
                aliases[alias] = cpg_id

        for function in functions or []:
            if isinstance(function, dict):
                f_name = str(
                    function.get("function_id") or function.get("name") or function.get("id") or ""
                ).strip()
            elif isinstance(function, (list, tuple)) and len(function) >= 2:
                f_name = str(function[1] or "").strip()
            else:
                continue
            if f_name.startswith("FN-"):
                f_name = f_name[3:]
            if not f_name:
                continue
            core_name = f_name.split("#", 1)[0]
            function_name = core_name.split("::")[-1]
            if "::" in core_name:
                module_id = core_name.rsplit("::", 1)[0]
            elif len(contract_modules) == 1:
                module_id = contract_modules[0]
            else:
                module_id = ""
            package_key = f_name.rsplit("@", 1)[1] if "@" in f_name else _package_from_module(module_id)
            node_id = f"FN-{f_name}"
            cpg_id = f"CPG_FN_{f_name}"
            self.upsert_program_node(
                {
                    "node_id": node_id,
                    "kind": "CPG_FUNCTION",
                    "package_key": package_key,
                    "move_package_digest": digest,
                    "module_id": module_id,
                    "function_name": function_name,
                    "abilities": [],
                    "content_digest": digest,
                }
            )
            self.upsert_cpg_node(
                {
                    "cpg_id": cpg_id,
                    "protocol": package_key,
                    "module_id": module_id,
                    "function_name": function_name,
                    "defect_tags": "",
                    "content_digest": digest,
                }
            )
            existing_node_cache.add(("CpgNode", "cpg_id", cpg_id))
            for alias in (f_name, node_id, cpg_id, core_name, function_name):
                _add_alias(alias, cpg_id)
            stats["functions_ingested"] += 1

        def _resolve_cpg_endpoint(value: Any) -> Optional[str]:
            raw = str(value or "").strip()
            if not raw or raw in ambiguous_aliases:
                return None
            if raw in aliases:
                return aliases[raw]
            if raw.startswith("CPG_FN_"):
                return raw
            normalized = raw[3:] if raw.startswith("FN-") else raw
            if normalized in ambiguous_aliases:
                return None
            if normalized in aliases:
                return aliases[normalized]
            return f"CPG_FN_{normalized}"

        for call in calls or []:
            if isinstance(call, dict):
                caller = call.get("caller") or call.get("from") or call.get("src")
                callee = call.get("callee") or call.get("to") or call.get("dst")
                call_kind = str(call.get("call_kind") or call.get("desc") or call.get("call_site") or "movy_call")
            elif isinstance(call, (list, tuple)) and len(call) >= 2:
                caller, callee = call[0], call[1]
                call_kind = str(call[2] or "movy_call") if len(call) > 2 else "movy_call"
            else:
                continue
            src_cpg = _resolve_cpg_endpoint(caller)
            dst_cpg = _resolve_cpg_endpoint(callee)
            if not src_cpg or not dst_cpg:
                stats["calls_skipped_missing_endpoint"] += 1
                continue
            found = self._exec(
                "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                "RETURN a.cpg_id, b.cpg_id",
                {"src": src_cpg, "dst": dst_cpg},
            )
            if not found:
                stats["calls_skipped_missing_endpoint"] += 1
                continue
            self._exec(
                "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                "MERGE (a)-[r:CALLS_CPG]->(b) SET r.call_kind = $kind",
                {"src": src_cpg, "dst": dst_cpg, "kind": call_kind},
            )
            stats["calls_ingested"] += 1

        for struct in structs or []:
            if isinstance(struct, dict):
                module_id = str(struct.get("contract_name") or struct.get("mod") or struct.get("module_id") or "")
                struct_name = str(struct.get("name") or struct.get("struct_name") or "")
            elif isinstance(struct, (list, tuple)) and len(struct) >= 3:
                module_id = str(struct[1] or "")
                struct_name = str(struct[2] or "")
            else:
                continue
            if not module_id or not struct_name:
                continue
            object_id = f"STRUCT-{module_id}::{struct_name}"
            self.upsert_state_object_node(
                {
                    "object_id": object_id,
                    "object_kind": "MoveStruct",
                    "owner_kind": "module",
                    "protocol": _package_from_module(module_id),
                    "version": 0,
                    "is_shared": False,
                }
            )
            stats["structs_ingested"] += 1

        # ---- Optional canonical AST/CFG/CPG bundle (Kùzu _extract_ast_cfg_cpg_bundle forms) ----
        def _as_records(value: Any, id_field: str = "") -> List[Dict[str, Any]]:
            """Normalise records without discarding IDs carried only by map keys."""
            if not value:
                return []
            if isinstance(value, dict):
                if value and all(isinstance(v, dict) for v in value.values()):
                    records = []
                    for key, item in value.items():
                        record = dict(item)
                        if id_field and not str(record.get(id_field) or "").strip():
                            record[id_field] = str(key)
                        records.append(record)
                    return records
                return [value]
            return [item for item in value if isinstance(item, dict)]

        def _exists(label: str, key: str, value: str) -> bool:
            if not value:
                return False
            cache_key = (label, key, value)
            if cache_key in existing_node_cache:
                return True
            found = bool(
                self._exec(
                    f"MATCH (n:{label} {{{key}: $v}}) RETURN n.{key} LIMIT 1",
                    {"v": value},
                )
            )
            if found:
                existing_node_cache.add(cache_key)
            return found

        def _merge_edge(
            rel: str,
            src_label: str,
            src_key: str,
            dst_label: str,
            dst_key: str,
            src_val: str,
            dst_val: str,
            merge_props: Dict[str, Any],
            set_props: Dict[str, Any],
            ingested_key: str,
            skipped_key: str,
        ) -> None:
            if (
                not src_val
                or not dst_val
                or not _exists(src_label, src_key, src_val)
                or not _exists(dst_label, dst_key, dst_val)
            ):
                stats[skipped_key] += 1
                return
            rel_sig = f":{rel}"
            if merge_props:
                rel_sig += " {" + ", ".join(f"{k}: ${k}" for k in merge_props) + "}"
            query = (
                f"MATCH (a:{src_label} {{{src_key}: $src}}), (b:{dst_label} {{{dst_key}: $dst}}) "
                f"MERGE (a)-[r{rel_sig}]->(b)"
            )
            if set_props:
                query += " SET " + ", ".join(f"r.{k} = ${k}" for k in set_props)
            self._exec(query, {"src": src_val, "dst": dst_val, **merge_props, **set_props})
            stats[ingested_key] += 1

        # Keep the public single-record upserts unchanged for other callers.
        # The full-sync hot path uses bounded UNWIND batches instead.  Presence
        # flags retain the single-upsert distinction between an absent optional
        # field (no ON MATCH assignment) and a present, possibly empty value.
        def _exec_upsert_batches(query: str, rows: List[Dict[str, Any]]) -> None:
            step = max(1, int(_MOVY_REPO_GRAPH_UPSERT_BATCH_SIZE))
            for offset in range(0, len(rows), step):
                self._exec(query, {"rows": rows[offset : offset + step]})

        def _flush_upsert_rows(
            query: str, rows: List[Dict[str, Any]], label: str, key: str, stats_key: str,
        ) -> None:
            """Write and account one bounded buffer before releasing its rows."""
            if not rows:
                return
            _exec_upsert_batches(query, rows)
            existing_node_cache.update(
                (label, key, str(row.get(key) or ""))
                for row in rows
                if str(row.get(key) or "")
            )
            stats[stats_key] += len(rows)
            rows.clear()

        def _presence_params(
            record: Dict[str, Any], params: Dict[str, Any], fields: Sequence[str]
        ) -> Dict[str, Any]:
            return {
                **params,
                **{f"has_{field}": field in record for field in fields},
            }

        def _batch_assignments(
            label: str, fields: Sequence[str], *, content_fields: Sequence[str] = ()
        ) -> List[str]:
            # Reuse the canonical single-upsert assignment builder, then add a
            # per-row guard for fields absent from that particular input record.
            template = {field: None for field in fields}
            assignments = _upsert_assignments(
                label,
                fields,
                template,
                content_fields=content_fields,
                historical=_historical_migration,
            )
            batched: List[str] = []
            for field, assignment in zip(fields, assignments):
                assignment = assignment.replace(
                    f"{label}.{field} = CASE WHEN",
                    f"{label}.{field} = CASE WHEN NOT row.has_{field} "
                    f"THEN {label}.{field} WHEN",
                    1,
                )
                batched.append(assignment.replace(f"${field}", f"row.{field}"))
            return batched

        cpg_query = """UNWIND $rows AS row
               MERGE (c:CpgNode {cpg_id: row.cpg_id})
               ON CREATE SET c.protocol = row.protocol, c.module_id = row.module_id,
                   c.function_name = row.function_name, c.defect_tags = row.defect_tags,
                   c.cpg_vec_64 = row.cpg_vec_64, c.content_digest = row.content_digest,
                   c.first_affected = row.first_affected, c.first_fixed = row.first_fixed,
                   c.is_stale = row.is_stale, c.node_id = row.node_id,
                   c.protocol_name = row.protocol_name, c.node_type = row.node_type,
                   c.is_entry = row.is_entry
               ON MATCH SET c.node_id = row.node_id,
                   c.protocol = CASE WHEN c.protocol IS NULL OR c.protocol = '' THEN row.protocol ELSE c.protocol END,
                   c.protocol_name = CASE WHEN c.protocol_name IS NULL OR c.protocol_name = '' THEN row.protocol_name ELSE c.protocol_name END,
                   c.module_id = CASE WHEN c.module_id IS NULL OR c.module_id = '' THEN row.module_id ELSE c.module_id END,
                   c.function_name = CASE WHEN c.function_name IS NULL OR c.function_name = '' THEN row.function_name ELSE c.function_name END,
                   c.node_type = CASE WHEN c.node_type IS NULL OR c.node_type = '' THEN row.node_type ELSE c.node_type END,
                   c.defect_tags = CASE WHEN c.defect_tags IS NULL OR c.defect_tags = '' THEN row.defect_tags ELSE c.defect_tags END"""
        # ingest_movy_repo_graph always supplies content_digest, so the regular
        # path always refreshes it exactly like upsert_cpg_node does when that
        # key is present; historical migration remains purely additive.
        if _historical_migration:
            cpg_query += (
                ", c.content_digest = CASE WHEN c.content_digest IS NULL OR c.content_digest = '' "
                "THEN row.content_digest ELSE c.content_digest END"
            )
        else:
            cpg_query += ", c.content_digest = row.content_digest"

        ast_fields = (
            "cpg_node_id", "module_id", "function_name", "ast_kind", "code_text", "content_digest"
        )
        ast_assignments = _batch_assignments(
            "a", ast_fields, content_fields=("code_text", "content_digest")
        )
        ast_assignments.append(
            "a.line_number = CASE WHEN row.line_number IS NULL THEN a.line_number "
            "WHEN a.line_number IS NULL THEN row.line_number ELSE a.line_number END"
        )
        ast_query = (
            """UNWIND $rows AS row
               MERGE (a:AstNode {node_id: row.node_id})
               ON CREATE SET a.cpg_node_id = row.cpg_node_id, a.module_id = row.module_id,
                   a.function_name = row.function_name, a.ast_kind = row.ast_kind,
                   a.code_text = row.code_text, a.line_number = row.line_number,
                   a.content_digest = row.content_digest"""
            + " ON MATCH SET "
            + ", ".join(ast_assignments)
        )

        cfg_fields = (
            "cpg_node_id", "module_id", "function_name", "block_kind", "condition_expr", "content_digest"
        )
        cfg_assignments = _batch_assignments(
            "b", cfg_fields, content_fields=("condition_expr", "content_digest")
        )
        cfg_assignments.append(
            "b.block_index = CASE WHEN row.block_index IS NULL THEN b.block_index "
            "WHEN b.block_index IS NULL THEN row.block_index ELSE b.block_index END"
        )
        cfg_query = (
            """UNWIND $rows AS row
               MERGE (b:CfgBlock {block_id: row.block_id})
               ON CREATE SET b.cpg_node_id = row.cpg_node_id, b.module_id = row.module_id,
                   b.function_name = row.function_name, b.block_kind = row.block_kind,
                   b.condition_expr = row.condition_expr, b.block_index = row.block_index,
                   b.content_digest = row.content_digest"""
            + " ON MATCH SET "
            + ", ".join(cfg_assignments)
        )

        taint_fields = (
            "defect_class", "severity", "source", "sink", "taint_kind", "content_digest"
        )
        taint_assignments = _batch_assignments("t", taint_fields, content_fields=taint_fields)
        taint_query = (
            """UNWIND $rows AS row
               MERGE (t:TaintFlow {flow_id: row.flow_id})
               ON CREATE SET t.defect_class = row.defect_class, t.severity = row.severity,
                   t.source = row.source, t.sink = row.sink, t.taint_kind = row.taint_kind,
                   t.content_digest = row.content_digest"""
            + " ON MATCH SET "
            + ", ".join(taint_assignments)
        )

        cpg_rows: List[Dict[str, Any]] = []
        for record in _as_records(cpg_nodes, "node_id"):
            record = {**record, "content_digest": str(record.get("content_digest") or digest)}
            resolved_id = str(record.get("node_id") or record.get("cpg_id") or "")
            resolved_protocol = str(record.get("protocol_name") or record.get("protocol") or "")
            cpg_rows.append(
                {
                    "cpg_id": resolved_id,
                    "protocol": resolved_protocol,
                    "module_id": str(record.get("module_id", "")),
                    "function_name": str(record.get("function_name", "")),
                    "defect_tags": str(record.get("defect_tags", "")),
                    "cpg_vec_64": _normalize_vec(record.get("cpg_vec_64"), LADYBUG_VECTOR_DIM_CPG),
                    "content_digest": str(record.get("content_digest", "")),
                    "first_affected": _int_or_default(record.get("first_affected"), 0),
                    "first_fixed": _int_or_default(record.get("first_fixed"), -1),
                    "is_stale": bool(record.get("is_stale", False)),
                    "node_id": resolved_id,
                    "protocol_name": resolved_protocol,
                    "node_type": str(record.get("node_type", "")),
                    "is_entry": _coerce_bool_honest(record.get("is_entry")),
                }
            )
            if len(cpg_rows) >= _MOVY_REPO_GRAPH_UPSERT_BATCH_SIZE:
                _flush_upsert_rows(cpg_query, cpg_rows, "CpgNode", "cpg_id", "cpg_nodes_ingested")
        _flush_upsert_rows(cpg_query, cpg_rows, "CpgNode", "cpg_id", "cpg_nodes_ingested")

        ast_rows: List[Dict[str, Any]] = []
        for record in _as_records(ast_nodes, "node_id"):
            node_id = str(record.get("node_id") or record.get("id") or "").strip()
            if not node_id:
                continue
            record = {**record, "content_digest": str(record.get("content_digest") or digest)}
            params = {
                "node_id": node_id,
                "cpg_node_id": str(record.get("cpg_node_id", "")),
                "module_id": str(record.get("module_id", "")),
                "function_name": str(record.get("function_name", "")),
                "ast_kind": str(record.get("ast_kind", "")),
                "code_text": str(record.get("code_text", "")),
                "line_number": _optional_int(record.get("line_number")),
                "content_digest": str(record.get("content_digest", "")),
            }
            ast_rows.append(_presence_params(record, params, ast_fields))
            if len(ast_rows) >= _MOVY_REPO_GRAPH_UPSERT_BATCH_SIZE:
                _flush_upsert_rows(ast_query, ast_rows, "AstNode", "node_id", "ast_nodes_ingested")
        _flush_upsert_rows(ast_query, ast_rows, "AstNode", "node_id", "ast_nodes_ingested")

        cfg_rows: List[Dict[str, Any]] = []
        for record in _as_records(cfg_blocks, "block_id"):
            block_id = str(record.get("block_id") or record.get("id") or "").strip()
            if not block_id:
                continue
            record = {**record, "content_digest": str(record.get("content_digest") or digest)}
            params = {
                "block_id": block_id,
                "cpg_node_id": str(record.get("cpg_node_id", "")),
                "module_id": str(record.get("module_id", "")),
                "function_name": str(record.get("function_name", "")),
                "block_kind": str(record.get("block_kind", "")),
                "condition_expr": str(record.get("condition_expr", "")),
                "block_index": _optional_int(record.get("block_index")),
                "content_digest": str(record.get("content_digest", "")),
            }
            cfg_rows.append(_presence_params(record, params, cfg_fields))
            if len(cfg_rows) >= _MOVY_REPO_GRAPH_UPSERT_BATCH_SIZE:
                _flush_upsert_rows(cfg_query, cfg_rows, "CfgBlock", "block_id", "cfg_blocks_ingested")
        _flush_upsert_rows(cfg_query, cfg_rows, "CfgBlock", "block_id", "cfg_blocks_ingested")

        taint_rows: List[Dict[str, Any]] = []
        for record in _as_records(taint_flows, "flow_id"):
            flow_id = str(record.get("flow_id") or record.get("id") or "").strip()
            if not flow_id:
                continue
            record = {**record, "content_digest": str(record.get("content_digest") or digest)}
            params = {
                "flow_id": flow_id,
                "defect_class": str(record.get("defect_class", "")),
                "severity": str(record.get("severity", "")),
                "source": str(record.get("source", "")),
                "sink": str(record.get("sink", "")),
                "taint_kind": str(record.get("taint_kind", "")),
                "content_digest": str(record.get("content_digest", "")),
            }
            taint_rows.append(_presence_params(record, params, taint_fields))
            if len(taint_rows) >= _MOVY_REPO_GRAPH_UPSERT_BATCH_SIZE:
                _flush_upsert_rows(taint_query, taint_rows, "TaintFlow", "flow_id", "taint_flows_ingested")
        _flush_upsert_rows(taint_query, taint_rows, "TaintFlow", "flow_id", "taint_flows_ingested")

        for edge in _as_records(ast_child_edges):
            _merge_edge(
                "AST_CHILD", "AstNode", "node_id", "AstNode", "node_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"child_role": str(edge.get("child_role") or ""), "child_index": int(edge.get("child_index") or 0)},
                {}, "ast_child_edges_ingested", "ast_child_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(cfg_next_edges):
            _merge_edge(
                "CFG_NEXT", "CfgBlock", "block_id", "CfgBlock", "block_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"branch_kind": str(edge.get("branch_kind") or "")},
                {"guard_expr": str(edge.get("guard_expr") or "")},
                "cfg_next_edges_ingested", "cfg_next_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(data_dep_edges):
            _merge_edge(
                "DATA_DEP", "AstNode", "node_id", "AstNode", "node_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"var_name": str(edge.get("var_name") or ""), "dep_kind": str(edge.get("dep_kind") or "")},
                {}, "data_dep_edges_ingested", "data_dep_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(calls_cpg_edges):
            variable_name = str(edge.get("variable_name") or edge.get("call_site") or edge.get("call_kind") or "")
            _merge_edge(
                "CPG_CALLS", "CpgNode", "cpg_id", "CpgNode", "cpg_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"variable_name": variable_name} if variable_name else {},
                {}, "cpg_calls_edges_ingested", "cpg_calls_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(acquires_edges):
            _merge_edge(
                "CPG_ACQUIRES", "CpgNode", "cpg_id", "CpgNode", "cpg_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {}, {}, "cpg_acquires_edges_ingested", "cpg_acquires_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(taint_reaches_edges):
            src_cpg = str(edge.get("src") or "")
            flow_id = str(edge.get("flow_id") or edge.get("id") or "")
            sink_cpg = str(edge.get("sink_node_id") or edge.get("sink") or "")
            if (
                not src_cpg
                or not flow_id
                or not sink_cpg
                or not _exists("CpgNode", "cpg_id", src_cpg)
                or not _exists("TaintFlow", "flow_id", flow_id)
                or not _exists("CpgNode", "cpg_id", sink_cpg)
            ):
                stats["taint_reaches_edges_skipped_missing_endpoint"] += 1
                continue
            self._exec(
                "MATCH (s:CpgNode {cpg_id: $src}), (t:TaintFlow {flow_id: $fid}) "
                "MERGE (s)-[:TAINT_SOURCE_OF]->(t)",
                {"src": src_cpg, "fid": flow_id},
            )
            self._exec(
                "MATCH (t:TaintFlow {flow_id: $fid}), (k:CpgNode {cpg_id: $sink}) "
                "MERGE (t)-[:TAINT_SINKS_INTO]->(k)",
                {"fid": flow_id, "sink": sink_cpg},
            )
            # PKG-158: also persist the direct CpgNode->CpgNode TAINT_REACHES
            # edge (the v27 schema declared it, but before PKG-158 no writer
            # ever created one), keeping the flow-bound endpoint edges intact.
            self.link_taint_reaches(
                src_cpg,
                sink_cpg,
                sink_kind=str(edge.get("sink_kind") or edge.get("taint_kind") or ""),
                historical_migration=_historical_migration,
            )
            stats["taint_reaches_edges_ingested"] += 1

        def _program_id(value: Any) -> str:
            raw = str(value or "").strip()
            if raw.startswith(("FN-", "MOD-")):
                return raw
            return f"FN-{raw}"

        for edge in skry_edges or []:
            if isinstance(edge, dict):
                src = str(edge.get("from") or edge.get("src") or edge.get("source_id") or "").strip()
                rel_type = str(edge.get("rel") or edge.get("edge_type") or "").strip().upper()
                dst = str(edge.get("to") or edge.get("dst") or edge.get("target_id") or "").strip()
                source_rev = str(edge.get("source_revision") or "movy")
            elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
                src = str(edge[0] or "").strip()
                rel_type = str(edge[1] or "").strip().upper()
                dst = str(edge[2] or "").strip()
                source_rev = str(edge[3] or "movy") if len(edge) > 3 else "movy"
            else:
                continue
            if not src or not dst:
                continue
            stat_key = f"skry_{rel_type.lower()}"
            if stat_key not in stats:
                stats["skry_edges_skipped_unsupported"] += 1
                continue

            if rel_type in ("WRITES_SHARED", "TAKES_CAP"):
                self.upsert_state_object_node(
                    {
                        "object_id": dst,
                        "object_kind": "AdminCapability" if rel_type == "TAKES_CAP" else "SharedObject",
                        "owner_kind": "capability" if rel_type == "TAKES_CAP" else "shared",
                        "protocol": _package_from_module(dst),
                        "is_shared": rel_type != "TAKES_CAP",
                    }
                )
                src_id = _program_id(src)
                found = self._exec(
                    "MATCH (p:ProgramNode {node_id: $src}), (o:StateObjectNode {object_id: $dst}) "
                    "RETURN p.node_id, o.object_id",
                    {"src": src_id, "dst": dst},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                if rel_type == "WRITES_SHARED":
                    self.link_writes_shared(src_id, dst, source_rev, digest)
                else:
                    self._exec(
                        "MATCH (p:ProgramNode {node_id: $src}), (o:StateObjectNode {object_id: $dst}) "
                        "MERGE (p)-[r:TAKES_CAP]->(o) SET r.cap_type = $cap_type",
                        {"src": src_id, "dst": dst, "cap_type": "AdminCap"},
                    )
            elif rel_type == "READS_FEED":
                self.upsert_economic_node(
                    {
                        "econ_id": dst,
                        "econ_kind": "OracleFeed",
                        "protocol": _package_from_module(dst),
                        "oracle_family": "oracle",
                    }
                )
                src_id = _program_id(src)
                found = self._exec(
                    "MATCH (p:ProgramNode {node_id: $src}), (e:EconomicNode {econ_id: $dst}) "
                    "RETURN p.node_id, e.econ_id",
                    {"src": src_id, "dst": dst},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                self.link_reads_feed(src_id, dst, "oracle", digest)
            elif rel_type in ("CHECKS_SENDER", "GUARDS"):
                src_id, dst_id = _program_id(src), _program_id(dst)
                found = self._exec(
                    "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                    "RETURN a.node_id, b.node_id",
                    {"src": src_id, "dst": dst_id},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                if rel_type == "CHECKS_SENDER":
                    self._exec(
                        "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                        "MERGE (a)-[r:CHECKS_SENDER]->(b) SET r.acl_kind = $acl",
                        {"src": src_id, "dst": dst_id, "acl": "sender"},
                    )
                else:
                    self._exec(
                        "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                        "MERGE (a)-[r:GUARDS]->(b) SET r.guard_kind = $kind, r.content_digest = $dig",
                        {"src": src_id, "dst": dst_id, "kind": "movy_guard", "dig": digest},
                    )
            elif rel_type == "WRAPS_OBJECT":
                for object_id, object_kind, is_shared in (
                    (src, "WrapperObject", True),
                    (dst, "WrappedObject", False),
                ):
                    self.upsert_state_object_node(
                        {
                            "object_id": object_id,
                            "object_kind": object_kind,
                            "owner_kind": "shared" if is_shared else "owned",
                            "protocol": _package_from_module(object_id),
                            "is_shared": is_shared,
                        }
                    )
                found = self._exec(
                    "MATCH (a:StateObjectNode {object_id: $src}), (b:StateObjectNode {object_id: $dst}) "
                    "RETURN a.object_id, b.object_id",
                    {"src": src, "dst": dst},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                self._exec(
                    "MATCH (a:StateObjectNode {object_id: $src}), (b:StateObjectNode {object_id: $dst}) "
                    "MERGE (a)-[r:WRAPS_OBJECT]->(b) SET r.field_kind = $kind",
                    {"src": src, "dst": dst, "kind": "uid"},
                )
            elif rel_type == "UPGRADED_FROM":
                src_id, dst_id = _program_id(src), _program_id(dst)
                found = self._exec(
                    "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                    "RETURN a.node_id, b.node_id",
                    {"src": src_id, "dst": dst_id},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                edge_meta = edge if isinstance(edge, dict) else {}
                self._exec(
                    "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                    "MERGE (a)-[r:UPGRADED_FROM]->(b) "
                    "SET r.old_digest = $old_d, r.new_digest = $new_d, r.upgraded_at = $ts",
                    {
                        "src": src_id,
                        "dst": dst_id,
                        "old_d": str(edge_meta.get("old_digest") or ""),
                        "new_d": str(edge_meta.get("new_digest") or digest),
                        "ts": str(
                            edge_meta.get("upgraded_at")
                            or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                        ),
                    },
                )
            elif rel_type == "PINNED_TO":
                self.upsert_state_object_node(
                    {
                        "object_id": dst,
                        "object_kind": "CheckpointObject",
                        "owner_kind": "checkpoint",
                        "protocol": _package_from_module(dst),
                        "is_shared": False,
                    }
                )
                src_id = _program_id(src)
                found = self._exec(
                    "MATCH (p:ProgramNode {node_id: $src}), (o:StateObjectNode {object_id: $dst}) "
                    "RETURN p.node_id, o.object_id",
                    {"src": src_id, "dst": dst},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                edge_meta = edge if isinstance(edge, dict) else {}
                self._exec(
                    "MATCH (p:ProgramNode {node_id: $src}), (o:StateObjectNode {object_id: $dst}) "
                    "MERGE (p)-[r:PINNED_TO]->(o) SET r.checkpoint = $cp",
                    {"src": src_id, "dst": dst, "cp": int(edge_meta.get("checkpoint") or 0)},
                )
            stats[stat_key] += 1

        stats["cross_layer_bridges"] = self.ensure_cross_layer_bridges()
        return stats

    def ensure_cross_layer_bridges(self) -> Dict[str, int]:
        """Materialize bridges without Cartesian MATCH memory explosions."""
        if self.read_only:
            return {rel: -1 for rel in CROSS_LAYER_REL_TABLES}

        def merge(
            rel: str, src_label: str, src_key: str, dst_label: str, dst_key: str,
            src: str, dst: str, digest: str = "",
        ) -> None:
            if not src or not dst:
                return
            self._exec(
                f"MATCH (a:{src_label} {{{src_key}: $src}}), (b:{dst_label} {{{dst_key}: $dst}}) "
                f"MERGE (a)-[r:{rel}]->(b) SET r.content_digest = $digest",
                {"src": src, "dst": dst, "digest": str(digest or "")},
            )

        for node_id, cpg_id, digest in self._exec(
            "MATCH (a:AstNode) RETURN a.node_id, a.cpg_node_id, a.content_digest"
        ):
            merge("AST_OF_FUNCTION", "AstNode", "node_id", "CpgNode", "cpg_id",
                  str(node_id or ""), str(cpg_id or ""), str(digest or ""))
        for block_id, cpg_id, digest in self._exec(
            "MATCH (b:CfgBlock) RETURN b.block_id, b.cpg_node_id, b.content_digest"
        ):
            merge("CFG_OF_FUNCTION", "CfgBlock", "block_id", "CpgNode", "cpg_id",
                  str(block_id or ""), str(cpg_id or ""), str(digest or ""))

        cpg_rows = self._exec(
            "MATCH (c:CpgNode) RETURN c.cpg_id, c.module_id, c.function_name, c.content_digest"
        )
        program_rows = self._exec(
            "MATCH (p:ProgramNode) WHERE p.kind = 'CPG_FUNCTION' "
            "RETURN p.node_id, p.module_id, p.function_name, p.content_digest"
        )
        programs_by_signature: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
        for node_id, module_id, function_name, digest in program_rows:
            key = (str(module_id or ""), str(function_name or ""))
            programs_by_signature.setdefault(key, []).append((str(node_id or ""), str(digest or "")))
        cpg_by_digest: Dict[str, List[str]] = {}
        for cpg_id, module_id, function_name, digest in cpg_rows:
            cpg_id = str(cpg_id or "")
            digest = str(digest or "")
            if digest:
                cpg_by_digest.setdefault(digest, []).append(cpg_id)
            candidates = programs_by_signature.get((str(module_id or ""), str(function_name or "")), [])
            exact = [item for item in candidates if digest and item[1] == digest]
            compatible = exact or [item for item in candidates if not digest or not item[1]]
            if exact or len(compatible) == 1:
                for program_id, _ in compatible:
                    merge("CPG_IMPLEMENTS_PROGRAM", "CpgNode", "cpg_id", "ProgramNode", "node_id",
                          cpg_id, program_id, digest)

        for prop_id, target_cpg_id, digest in self._exec(
            "MATCH (s:SecurityProperty) RETURN s.prop_id, s.target_cpg_id, s.content_digest"
        ):
            target_cpg_id = str(target_cpg_id or "")
            digest = str(digest or "")
            targets = [target_cpg_id] if target_cpg_id else cpg_by_digest.get(digest, [])
            for cpg_id in targets:
                merge("L2_EVIDENCE_FOR", "CpgNode", "cpg_id", "SecurityProperty", "prop_id",
                      cpg_id, str(prop_id or ""), digest)
        for pattern_id, target_cpg_id, digest in self._exec(
            "MATCH (d:DomainPatternNode) RETURN d.pattern_id, d.target_cpg_id, d.content_digest"
        ):
            merge("PATTERN_MATCHES_CPG", "DomainPatternNode", "pattern_id", "CpgNode", "cpg_id",
                  str(pattern_id or ""), str(target_cpg_id or ""), str(digest or ""))

        counts: Dict[str, int] = {}
        for rel in CROSS_LAYER_REL_TABLES:
            rows = self._exec(f"MATCH ()-[r:{rel}]->() RETURN count(r)")
            counts[rel] = int(rows[0][0]) if rows else 0
        return counts

    def upsert_security_property(self, prop: Dict[str, Any]) -> None:
        """Upsert a tritemporal security property without inventing vectors."""
        prop_id = str(prop.get("prop_id") or prop.get("property_id") or "").strip()
        if not prop_id:
            raise ValueError("SecurityProperty requires prop_id")
        params = {
            "prop_id": prop_id,
            "class_id": str(prop.get("class_id") or prop.get("defect_class") or ""),
            "protocol": str(prop.get("protocol") or prop.get("protocol_name") or ""),
            "content_digest": str(prop.get("content_digest") or ""),
            "target_cpg_id": str(prop.get("target_cpg_id") or ""),
            "imported_at": str(prop.get("imported_at") or ""),
            "describes_code_at": str(prop.get("describes_code_at") or ""),
            "first_affected": _optional_int(prop.get("first_affected")),
            "first_fixed": _optional_int(prop.get("first_fixed")),
            "is_stale": bool(prop.get("is_stale", False)),
        }
        # PKG161-CODERABBIT: validate the vector BEFORE the first write (the
        # metadata MERGE) so an invalid vector can never leave a half-written
        # record behind.
        vector = prop.get("semantic_vec_1536")
        vector_values: Optional[List[float]] = None
        if vector is not None:
            vector_values = [float(v) for v in vector]
            if len(vector_values) != LADYBUG_VECTOR_DIM_SEMANTIC or not all(math.isfinite(v) for v in vector_values):
                raise ValueError("semantic_vec_1536 must contain exactly 1536 finite values")
        new_target = str(prop.get("target_cpg_id") or "")
        # PKG161-CODERABBIT: when the property's target CpgNode changes, the
        # replaced L2_EVIDENCE_FOR bridge to the OLD target is invalidated
        # (edge-level correction of an obsolete mapping -- never a store
        # reset; F-28).  The current target bridge is rebuilt by
        # ensure_cross_layer_bridges().
        prior_target = self._exec(
            "MATCH (s:SecurityProperty {prop_id: $prop_id}) RETURN s.target_cpg_id",
            {"prop_id": prop_id},
        )
        self._exec(
            """MERGE (s:SecurityProperty {prop_id: $prop_id})
               SET s.class_id = $class_id, s.protocol = $protocol,
                   s.content_digest = $content_digest, s.target_cpg_id = $target_cpg_id,
                   s.imported_at = $imported_at, s.describes_code_at = $describes_code_at,
                   s.first_affected = $first_affected, s.first_fixed = $first_fixed,
                   s.is_stale = $is_stale""",
            params,
        )
        if prior_target and str(prior_target[0][0] or "") and str(prior_target[0][0]) != new_target:
            self._exec(
                "MATCH (c:CpgNode)-[r:L2_EVIDENCE_FOR]->(s:SecurityProperty {prop_id: $prop_id}) "
                "WHERE c.cpg_id <> $keep DELETE r",
                {"prop_id": prop_id, "keep": new_target},
            )
        if vector_values is not None:
            self._exec(
                "MATCH (s:SecurityProperty {prop_id: $prop_id}) SET s.semantic_vec_1536 = $vec",
                {"prop_id": prop_id, "vec": vector_values},
            )

    @staticmethod
    def read_knowledge_store_manifest(
        manifest_path: Path | str, *, verify_files: bool = True
    ) -> Dict[str, Any]:
        """Read and optionally SHA-256-verify one KB STORE_MANIFEST.json."""
        path = Path(manifest_path).resolve()
        raw = path.read_bytes()
        manifest = json.loads(raw.decode("utf-8"))
        if not isinstance(manifest, dict) or not str(manifest.get("store_name") or "").strip():
            raise ValueError(f"invalid knowledge-store manifest: {path}")
        store_dir = path.parent
        entries: List[Dict[str, Any]] = []
        for item in manifest.get("files", []):
            if not isinstance(item, dict):
                raise ValueError(f"invalid file entry in {path}")
            filename = str(item.get("filename") or "")
            candidate = (store_dir / filename).resolve()
            if not filename or candidate.parent != store_dir:
                raise ValueError(f"unsafe knowledge-store filename: {filename!r}")
            entry = dict(item)
            entry["path"] = str(candidate)
            if not candidate.is_file():
                entry.update(status="MISSING", actual_sha256=None, actual_size=None)
            elif verify_files:
                data = candidate.read_bytes()
                canonical = _canonical_knowledge_bytes(candidate, data)
                raw_digest = hashlib.sha256(data).hexdigest()
                canonical_digest = hashlib.sha256(canonical).hexdigest()
                expected = str(item.get("sha256") or "").lower()
                raw_matches = (
                    raw_digest == expected
                    and (item.get("size_bytes") is None or int(item["size_bytes"]) == len(data))
                )
                canonical_matches = (
                    canonical_digest == expected
                    and (item.get("size_bytes") is None or int(item["size_bytes"]) == len(canonical))
                )
                entry.update(
                    status="VERIFIED" if raw_matches or canonical_matches else "DIGEST_MISMATCH",
                    actual_sha256=raw_digest if raw_matches else canonical_digest,
                    actual_size=len(data) if raw_matches else len(canonical),
                )
                if canonical != data:
                    entry["working_tree_sha256"] = raw_digest
                    entry["canonical_lf_sha256"] = canonical_digest
                    if canonical_matches and not raw_matches:
                        entry["digest_normalization"] = "CRLF_TO_LF"
            else:
                entry.update(status="UNVERIFIED", actual_sha256=None, actual_size=candidate.stat().st_size)
            entries.append(entry)
        return {
            **manifest,
            "manifest_path": str(path),
            "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "files": entries,
        }

    @staticmethod
    def _iter_knowledge_source_records(path: Path | str) -> Iterable[Dict[str, Any]]:
        """Stream JSONL/GZIP rows and extract known JSON collections."""
        source = Path(path)
        for record in LadybugGraphEngine._iter_knowledge_records_from_bytes(
            source.read_bytes(), source.name, source.stem
        ):
            yield record

    @staticmethod
    def _iter_knowledge_records_from_bytes(
        data: bytes, filename: str, stem: str = ""
    ) -> Iterable[Dict[str, Any]]:
        """PKG161-CODERABBIT (#4): iterate records from EXACTLY the given bytes.

        Byte-variant of _iter_knowledge_source_records: the manifest-verified
        snapshot is imported without re-opening the source path, so a file
        swapped between verification and import can never enter the store
        under the verified provenance.  Format selection mirrors the path
        variant 1:1.
        """
        lower_name = str(filename).lower()
        stem = stem or Path(str(filename)).stem
        # PKG161-CODERABBIT re-triage: .json.gz is the ESTABLISHED repo
        # contract for a gzip-compressed JSONL stream (tests/
        # test_ladybug_v28_superset_knowledge.py writes batch.json.gz as
        # JSONL lines); the #15 finding premise does not hold for this
        # codebase, so the original line-oriented handling is preserved.
        line_oriented = lower_name.endswith(
            (".jsonl", ".ndjson", ".json.gz", ".jsonl.gz", ".ndjson.gz")
        )
        # PKG161-CODERABBIT: only line-oriented formats use the JSONL parser;
        # .json.gz is compressed JSON and shares the .json collection path.
        raw = bytes(data)
        if lower_name.endswith(".gz"):
            raw = gzip.decompress(raw)
        if line_oriented:
            for line_number, line in enumerate(raw.decode("utf-8").splitlines(), start=1):
                if not line.strip():
                    continue
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError(f"{filename}:{line_number}: expected JSON object")
                yield value
            return
        if lower_name.endswith((".sql", ".md", ".txt")):
            yield {
                "doc_id": stem,
                "title": stem,
                "summary": raw.decode("utf-8", errors="replace"),
                "kind": "source_document",
            }
            return
        value = json.loads(raw.decode("utf-8"))

        def extract(obj: Any) -> Iterable[Dict[str, Any]]:
            if isinstance(obj, list):
                for item in obj:
                    if isinstance(item, dict):
                        yield item
                return
            if not isinstance(obj, dict):
                return
            collection_keys = (
                "patterns", "templates", "property_specs", "calibration_pairs",
                "multi_defect_combinations", "combinations", "episodes", "insights",
                "records", "nodes", "targets", "functions", "packages",
                "shared_objects", "frameworks",
            )
            for key in collection_keys:
                collection = obj.get(key)
                if isinstance(collection, list):
                    for item in collection:
                        if isinstance(item, dict):
                            yield item
                    return
                if isinstance(collection, dict):
                    for item_id, item in collection.items():
                        if isinstance(item, dict):
                            yield {"id": str(item_id), **item}
                    return
            yield obj

        yield from extract(value)

    @staticmethod
    def _knowledge_node_type(record: Dict[str, Any], store_name: str) -> str:
        explicit = map_pkg149_node_type(record)
        if explicit is not None:
            return explicit
        keys = set(record)
        if {"episode_id", "topology_hash", "invariant_id"} & keys and "verdict" in keys:
            return "SophiaEpisode"
        if "calibration_id" in keys or {"vuln_package_digest", "patched_package_digest"} <= keys:
            return "CalibrationPairNode"
        if "combo_id" in keys or "triplet_signature" in keys:
            return "MultiDefectComboNode"
        if (
            "template_id" in keys
            or "property_id" in keys
            or (store_name == "verifikationswissen" and "record_id" in keys)
        ):
            return "PropertySpecTemplateNode"
        return "DomainPatternNode"

    def _upsert_domain_pattern_batch(
        self,
        records: Sequence[Dict[str, Any]],
        *,
        source_path: str,
        source_revision: str,
    ) -> List[Tuple[str, str]]:
        """UNWIND/MERGE domain rows in bounded batches with stable digests."""
        rows_by_id: Dict[str, Dict[str, Any]] = {}
        identities: List[Tuple[str, str]] = []
        for record in records:
            canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)
            digest = hashlib.sha256(
                json.dumps(
                    {
                        "node_type": "DomainPatternNode",
                        "source_path": source_path,
                        "source_revision": source_revision,
                        "record": record,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                    default=str,
                ).encode("utf-8")
            ).hexdigest()

            def first(fields: Tuple[str, ...]) -> Any:
                for field in fields:
                    value = record.get(field)
                    if value is not None and value != "":
                        return value
                return None

            node_id = str(
                first(
                    (
                        "pattern_id", "finding_id", "record_id", "doc_id", "node_id",
                        "module_key", "telemetry_id", "id",
                    )
                )
                or f"DOM-{digest[:24].upper()}"
            )
            identities.append((node_id, digest))

            def text(fields: Tuple[str, ...]) -> Optional[str]:
                value = first(fields)
                if isinstance(value, (dict, list)):
                    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
                return None if value is None else str(value)

            rows_by_id[node_id] = {
                "id": node_id,
                "pattern_code": text(("pattern_code", "pattern_id", "finding_id", "record_id", "id")),
                "category": text(("category", "kind", "channel")),
                "title": text(("title", "name", "alias", "pattern_code")),
                "entry_protocol": text(("entry_protocol", "protocol", "protocol_name", "package_label", "package_id")),
                "module_name": text(("module_name", "module_id", "contract")),
                "function_name": text(("function_name", "function")),
                "triplet_channel": text(("triplet_channel", "channel")),
                "move_defect_class": text(("move_defect_class", "defect_class")),
                "severity": text(("severity",)),
                "formal_invariant": text(("formal_invariant", "summary", "defensive_guidance", "core_focus")),
                "target_cpg_id": text(("target_cpg_id",)),
                "content_digest": digest,
                "source_path": source_path,
                "source_revision": source_revision,
                "payload_json": canonical,
                "imported_at": text(("imported_at", "created_at", "ingested_at", "recorded_at")) or "",
                "describes_code_at": text(("describes_code_at", "source_revision")) or source_revision,
                "first_affected": _optional_int(record.get("first_affected")),
                "first_fixed": _optional_int(record.get("first_fixed")),
                "is_stale": bool(record.get("is_stale", False)),
            }
        rows = list(rows_by_id.values())
        # PKG161-CODERABBIT: validate ALL vectors BEFORE the first metadata
        # write so an invalid vector can never leave half-written records.
        for record in records:
            vector = record.get("semantic_vec_1536")
            if vector is None:
                continue
            values = [float(v) for v in vector]
            if len(values) != LADYBUG_VECTOR_DIM_SEMANTIC or not all(math.isfinite(v) for v in values):
                raise ValueError("semantic_vec_1536 must contain exactly 1536 finite values")
        if rows:
            self._exec(
                """UNWIND $rows AS row
                   MERGE (n:DomainPatternNode {pattern_id: row.id})
                   SET n.pattern_code = row.pattern_code, n.category = row.category,
                       n.title = row.title, n.entry_protocol = row.entry_protocol,
                       n.module_name = row.module_name, n.function_name = row.function_name,
                       n.triplet_channel = row.triplet_channel,
                       n.move_defect_class = row.move_defect_class, n.severity = row.severity,
                       n.formal_invariant = row.formal_invariant,
                       n.target_cpg_id = row.target_cpg_id,
                       n.content_digest = row.content_digest, n.source_path = row.source_path,
                       n.source_revision = row.source_revision, n.payload_json = row.payload_json,
                       n.imported_at = row.imported_at,
                       n.describes_code_at = row.describes_code_at,
                       n.first_affected = row.first_affected, n.first_fixed = row.first_fixed,
                       n.is_stale = row.is_stale""",
                {"rows": rows},
            )
        for record, (node_id, _) in zip(records, identities):
            vector = record.get("semantic_vec_1536")
            if vector is None:
                continue
            values = [float(v) for v in vector]
            if len(values) != LADYBUG_VECTOR_DIM_SEMANTIC or not all(math.isfinite(v) for v in values):
                raise ValueError("semantic_vec_1536 must contain exactly 1536 finite values")
            self._exec(
                "MATCH (n:DomainPatternNode {pattern_id: $id}) SET n.semantic_vec_1536 = $vec",
                {"id": node_id, "vec": values},
            )
        return identities

    def _upsert_knowledge_node(
        self,
        node_type: str,
        record: Dict[str, Any],
        *,
        source_path: str,
        source_revision: str,
    ) -> Tuple[str, str]:
        """Upsert one source record with a content-bound, deterministic identity."""
        if node_type == "DomainPatternNode":
            return self._upsert_domain_pattern_batch(
                [record], source_path=source_path, source_revision=source_revision
            )[0]
        specs: Dict[str, Tuple[str, str, Tuple[str, ...], Dict[str, Tuple[str, ...]]]] = {
            "FunctionNode": (
                "id", "FN",
                ("id", "function_id", "node_id", "cpg_id"),
                {
                    "package_id": ("package_id", "protocol", "protocol_name"),
                    "module_name": ("module_name", "module_id", "module"),
                    "function_name": ("function_name", "function", "name"),
                    "visibility": ("visibility",),
                    "is_entry": ("is_entry", "entry"),
                },
            ),
            "MovyFunctionNode": (
                "id", "MVF",
                ("id", "function_id", "node_id", "cpg_id"),
                {
                    "module_id": ("module_id",),
                    "package_id": ("package_id", "protocol", "protocol_name"),
                    "module_name": ("module_name", "module_id", "module"),
                    "function_name": ("function_name", "function", "name"),
                    "visibility": ("visibility",),
                    "is_entry": ("is_entry", "entry"),
                    "takes_mut_state": ("takes_mut_state",),
                },
            ),
            "DefectClass30": (
                "class_id", "DC30",
                ("class_id", "id"),
                {
                    "primary_channel": ("primary_channel", "channel"),
                    "causal_role": ("causal_role", "role"),
                },
            ),
            "DefectClassNode": (
                "id", "DCN",
                ("id", "class_id"),
                {
                    "class_id": ("class_id",),
                    "name": ("name", "title"),
                    "primary_channel": ("primary_channel", "channel"),
                    "causal_role": ("causal_role", "role"),
                    "description": ("description", "summary"),
                },
            ),
            "DomainPatternNode": (
                "pattern_id", "DOM",
                ("pattern_id", "finding_id", "record_id", "doc_id", "node_id", "module_key", "telemetry_id", "id"),
                {
                    "pattern_code": ("pattern_code", "pattern_id", "finding_id", "record_id", "id"),
                    "category": ("category", "kind", "channel"),
                    "title": ("title", "name", "alias", "pattern_code"),
                    "entry_protocol": ("entry_protocol", "protocol", "protocol_name", "package_label", "package_id"),
                    "module_name": ("module_name", "module_id", "contract"),
                    "function_name": ("function_name", "function"),
                    "triplet_channel": ("triplet_channel", "channel"),
                    "move_defect_class": ("move_defect_class", "defect_class"),
                    "severity": ("severity",),
                    "formal_invariant": ("formal_invariant", "summary", "defensive_guidance", "core_focus"),
                    "target_cpg_id": ("target_cpg_id",),
                },
            ),
            "PropertySpecTemplateNode": (
                "template_id", "PSP",
                ("template_id", "property_id", "record_id", "id"),
                {
                    "property_id": ("property_id", "record_id", "id"),
                    "template_name": ("template_name", "title", "name"),
                    "touch_channel": ("touch_channel", "channel", "kind"),
                    "move_defect_class": ("move_defect_class", "defect_class"),
                    "transition_scope": ("transition_scope", "summary", "defensive_guidance"),
                    "canonical_target_fn": ("canonical_target_fn", "function_name"),
                    "compiler_status": ("compiler_status",),
                },
            ),
            "CalibrationPairNode": (
                "calibration_id", "CAL",
                ("calibration_id", "record_id", "id"),
                {
                    "protocol_name": ("protocol_name", "protocol"),
                    "pattern_code": ("pattern_code",),
                    "template_id": ("template_id",),
                    "title": ("title",),
                    "vuln_package_digest": ("vuln_package_digest",),
                    "patched_package_digest": ("patched_package_digest",),
                    "historical_loss_usd": ("historical_loss_usd",),
                    "patched_false_positive_count": ("patched_false_positive_count",),
                    "phase6_gate_passed": ("phase6_gate_passed",),
                },
            ),
            "MultiDefectComboNode": (
                "combo_id", "COMBO",
                ("combo_id", "record_id", "id"),
                {
                    "tier": ("tier",),
                    "class_1_producer": ("class_1_producer",),
                    "class_2_propagator": ("class_2_propagator",),
                    "class_3_monetizer": ("class_3_monetizer",),
                    "triplet_signature": ("triplet_signature",),
                    "shared_channel": ("shared_channel",),
                    "target_protocols": ("target_protocols",),
                    "combination_title": ("combination_title", "title"),
                    "linked_pattern_code": ("linked_pattern_code",),
                    "linked_template_id": ("linked_template_id",),
                    "bounty_quality_score": ("bounty_quality_score",),
                    "ucb1_bandit_score": ("ucb1_bandit_score",),
                },
            ),
            "SophiaEpisode": (
                "episode_id", "EP",
                ("episode_id",),
                {
                    "topology_hash": ("topology_hash",),
                    "invariant_id": ("invariant_id",),
                    "target_descriptor": ("target_descriptor",),
                    "verdict": ("verdict",),
                    "confidence": ("confidence",),
                    "tokens_saved_estimate": ("tokens_saved_estimate",),
                    "hit_count": ("hit_count",),
                    "created_at": ("created_at",),
                    "notes": ("notes",),
                    "cot_trajectory": ("cot_trajectory",),
                    "negative_cache": ("negative_cache",),
                },
            ),
            "CogneeFeedbackNode": (
                "insight_id", "COG",
                ("insight_id",),
                {
                    "strategy_arm": ("strategy_arm",),
                    "failure_category": ("failure_category",),
                    "ucb1_penalty_delta": ("ucb1_penalty_delta",),
                    "consecutive_contradictions": ("consecutive_contradictions",),
                    "harness_repair_rule": ("harness_repair_rule",),
                },
            ),
        }
        if node_type not in specs:
            raise ValueError(f"unsupported knowledge node type: {node_type}")
        key_field, prefix, identity_fields, field_map = specs[node_type]
        canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)
        digest = hashlib.sha256(
            json.dumps(
                {
                    "node_type": node_type,
                    "source_path": source_path,
                    "source_revision": source_revision,
                    "record": record,
                },
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            ).encode("utf-8")
        ).hexdigest()

        def first(fields: Tuple[str, ...]) -> Any:
            for field in fields:
                value = record.get(field)
                if value is not None and value != "":
                    return value
            return None

        node_id = str(first(identity_fields) or f"{prefix}-{digest[:24].upper()}")
        params: Dict[str, Any] = {
            "id": node_id,
            "content_digest": digest,
            "source_path": source_path,
            "source_revision": source_revision,
            "payload_json": canonical,
            "imported_at": str(first(("imported_at", "created_at", "ingested_at", "recorded_at")) or ""),
            "describes_code_at": str(first(("describes_code_at", "source_revision")) or source_revision),
            "first_affected": _optional_int(record.get("first_affected")),
            "first_fixed": _optional_int(record.get("first_fixed")),
            "is_stale": bool(record.get("is_stale", False)),
        }
        # Ladybug primary keys are immutable; MERGE binds the key and SET
        # updates only non-key payload columns.
        assignments: List[str] = []
        for column, aliases in field_map.items():
            value = first(aliases)
            if isinstance(value, (dict, list)):
                value = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
            if column in {"historical_loss_usd", "bounty_quality_score", "ucb1_bandit_score", "confidence", "ucb1_penalty_delta"}:
                value = None if value is None else float(value)
            elif column in {"patched_false_positive_count", "tokens_saved_estimate", "hit_count", "consecutive_contradictions"}:
                value = None if value is None else int(value)
            elif column in {"phase6_gate_passed", "negative_cache", "is_entry", "takes_mut_state"}:
                value = _optional_bool(value)
            else:
                value = None if value is None else str(value)
            params[column] = value
            assignments.append("n." + column + " = $" + column)
        for column in (
            "content_digest", "source_path", "source_revision", "payload_json",
            "imported_at", "is_stale",
        ):
            if column in self._table_columns(node_type):
                assignments.append("n." + column + " = $" + column)
        if node_type == "DomainPatternNode":
            for column in ("describes_code_at", "first_affected", "first_fixed"):
                assignments.append("n." + column + " = $" + column)
        self._exec(
            f"MERGE (n:{node_type} {{{key_field}: $id}}) SET " + ", ".join(assignments),
            params,
        )
        vector = record.get("semantic_vec_1536")
        if node_type == "DomainPatternNode" and vector is not None:
            values = [float(v) for v in vector]
            if len(values) != LADYBUG_VECTOR_DIM_SEMANTIC or not all(math.isfinite(v) for v in values):
                raise ValueError("semantic_vec_1536 must contain exactly 1536 finite values")
            self._exec(
                f"MATCH (n:DomainPatternNode {{pattern_id: $id}}) SET n.semantic_vec_1536 = $vec",
                {"id": node_id, "vec": values},
            )
        return node_id, digest

    def _import_knowledge_file(
        self,
        path: Path | str,
        *,
        store_name: str,
        source_revision: str = "",
        verified_bytes: Optional[bytes] = None,
    ) -> Dict[str, Any]:
        source = Path(path).resolve()
        # PKG161-CODERABBIT (#4): with verified_bytes the EXACT verified
        # snapshot is imported -- the path is never re-opened for content, so
        # revision digest, rows and bytes always describe the same generation.
        if verified_bytes is not None:
            raw_verified = bytes(verified_bytes)
            revision = source_revision or hashlib.sha256(raw_verified).hexdigest()
            record_iter = self._iter_knowledge_records_from_bytes(
                raw_verified, source.name, source.stem
            )
        else:
            revision = source_revision or hashlib.sha256(source.read_bytes()).hexdigest()
            record_iter = self._iter_knowledge_source_records(source)
        counts: Dict[str, int] = {}
        records_read = 0
        pending_domain: List[Dict[str, Any]] = []

        def flush_domain() -> None:
            if pending_domain:
                self._upsert_domain_pattern_batch(
                    list(pending_domain), source_path=str(source), source_revision=revision
                )
                pending_domain.clear()

        for record in record_iter:
            records_read += 1
            node_type = self._knowledge_node_type(record, store_name)
            counts[node_type] = counts.get(node_type, 0) + 1
            if node_type == "DomainPatternNode":
                pending_domain.append(record)
                if len(pending_domain) >= 1000:
                    flush_domain()
            else:
                flush_domain()
                self._upsert_knowledge_node(
                    node_type,
                    record,
                    source_path=str(source),
                    source_revision=revision,
                )
        flush_domain()
        return {
            "path": str(source),
            "source_revision": revision,
            "records_read": records_read,
            "nodes_written": sum(counts.values()),
            "node_types": counts,
        }

    def _import_unmanifested_knowledge_root(
        self, root: Path | str, *, store_name: str
    ) -> Dict[str, Any]:
        base = Path(root)
        if not base.exists():
            return {"status": "MISSING", "path": str(base), "files": None, "records_read": None}
        files = sorted(
            path for path in base.rglob("*")
            if path.is_file() and path.name.lower().endswith(
                (".json", ".jsonl", ".ndjson", ".json.gz", ".jsonl.gz", ".ndjson.gz", ".sql")
            )
        )
        file_results: List[Dict[str, Any]] = []
        errors: List[Dict[str, str]] = []
        for path in files:
            try:
                file_results.append(self._import_knowledge_file(path, store_name=store_name))
            except Exception as exc:
                errors.append({"path": str(path), "status": f"ERROR:{type(exc).__name__}:{exc}"})
        return {
            "status": "OK" if not errors else "PARTIAL",
            "path": str(base),
            "files": len(files),
            "records_read": sum(item["records_read"] for item in file_results),
            "nodes_written": sum(item["nodes_written"] for item in file_results),
            "file_results": file_results,
            "errors": errors,
        }

    def import_knowledge_stores(
        self,
        knowledge_root: Path | str,
        *,
        bq_exports_root: Optional[Path | str] = None,
        bigquery_ddl_root: Optional[Path | str] = None,
    ) -> Dict[str, Any]:
        """Import KB1..KB5 and optional local BQ exports additively.

        Manifest-listed files are fail-closed on missing paths or SHA-256
        mismatch. A missing optional directory is MISSING with null counts,
        never a measured empty corpus.
        """
        root = Path(knowledge_root)
        stores: Dict[str, Any] = {}
        for store_name in KNOWLEDGE_STORE_NAMES:
            manifest_path = root / store_name / "STORE_MANIFEST.json"
            if not manifest_path.is_file():
                stores[store_name] = {
                    "status": "MISSING", "manifest_path": str(manifest_path),
                    "records_read": None, "nodes_written": None,
                }
                continue
            manifest = self.read_knowledge_store_manifest(manifest_path, verify_files=True)
            source_revision = str(
                manifest.get("updated_at") or manifest.get("created_at") or manifest["manifest_sha256"]
            )
            file_results: List[Dict[str, Any]] = []
            errors: List[Dict[str, str]] = []
            for entry in manifest["files"]:
                if entry["status"] != "VERIFIED":
                    errors.append({"path": entry["path"], "status": entry["status"]})
                    continue
                try:
                    # PKG161-CODERABBIT (#4): read the source EXACTLY ONCE for
                    # import and bind it to the verification-time digest: a
                    # file swapped between manifest verification and import
                    # fails closed here and can never be imported unverified
                    # under the verified provenance.
                    entry_path = Path(entry["path"])
                    entry_bytes = entry_path.read_bytes()
                    expected = str(entry.get("actual_sha256") or entry.get("sha256") or "").lower()
                    actual = hashlib.sha256(entry_bytes).hexdigest()
                    canonical = _canonical_knowledge_bytes(entry_path, entry_bytes)
                    canonical_actual = hashlib.sha256(canonical).hexdigest()
                    if actual != expected and canonical_actual != expected:
                        errors.append({
                            "path": entry["path"],
                            "status": "SWAPPED_AFTER_VERIFICATION",
                            "expected_sha256": expected,
                            "actual_sha256": actual,
                        })
                        continue
                    file_results.append(
                        self._import_knowledge_file(
                            entry["path"], store_name=store_name,
                            source_revision=source_revision, verified_bytes=entry_bytes,
                        )
                    )
                except Exception as exc:
                    errors.append({"path": entry["path"], "status": f"ERROR:{type(exc).__name__}:{exc}"})
            stores[store_name] = {
                "status": "OK" if not errors else "PARTIAL",
                "manifest_sha256": manifest["manifest_sha256"],
                "source_revision": source_revision,
                "records_read": sum(item["records_read"] for item in file_results),
                "nodes_written": sum(item["nodes_written"] for item in file_results),
                "files": file_results,
                "errors": errors,
            }
        bq_result = (
            self._import_unmanifested_knowledge_root(bq_exports_root, store_name="bigquery_exports")
            if bq_exports_root is not None else {"status": "NOT_CONFIGURED"}
        )
        ddl_result = (
            self._import_unmanifested_knowledge_root(bigquery_ddl_root, store_name="bigquery_ddl")
            if bigquery_ddl_root is not None else {"status": "NOT_CONFIGURED"}
        )
        statuses = [s["status"] for s in stores.values()]
        statuses.extend(
            item["status"] for item in (bq_result, ddl_result) if item["status"] != "NOT_CONFIGURED"
        )
        result: Dict[str, Any] = {
            "status": "OK" if all(status == "OK" for status in statuses) else "PARTIAL",
            "stores": stores,
            "bq_exports": bq_result,
            "bigquery_ddl": ddl_result,
            "evidence_grade": "E1",
            "e3": 0,
            "full_loop_accepted": False,
        }
        return result

    def import_sophia_episodes(
        self, db_path: Path | str, *, limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """Read Sophia III through SQLite mode=ro and project episodes."""
        source = Path(db_path).resolve()
        if not source.is_file():
            return {"status": "MISSING", "path": str(source), "records_read": None}
        revision = hashlib.sha256(source.read_bytes()).hexdigest()
        uri = source.as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA query_only=ON")
            tables = {
                str(row[0]) for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "sophia_episodes" not in tables:
                return {"status": "SCHEMA_MISSING", "path": str(source), "records_read": None}
            provenance = "sophia_episode_provenance" in tables
            query = "SELECT e.*" + (", p.*" if provenance else "") + " FROM sophia_episodes e"
            if provenance:
                query += " LEFT JOIN sophia_episode_provenance p ON p.episode_id=e.episode_id"
            if limit is not None:
                query += " LIMIT " + str(max(1, int(limit)))
            rows = conn.execute(query).fetchall()
        finally:
            conn.close()
        for row in rows:
            record = dict(row)
            self._upsert_knowledge_node(
                "SophiaEpisode",
                record,
                source_path=str(source) + "::sophia_episodes",
                source_revision=revision,
            )
        return {
            "status": "OK",
            "path": str(source),
            "source_revision": revision,
            "records_read": len(rows),
            "nodes_written": len(rows),
            "read_only": True,
        }

    def import_puma_rules(self, metta_path: Path | str) -> Dict[str, Any]:
        """Project actual PUMA MeTTa rule definitions as domain patterns."""
        source = Path(metta_path).resolve()
        if not source.is_file():
            return {"status": "MISSING", "path": str(source), "records_read": None}
        raw = source.read_bytes()
        text = raw.decode("utf-8")
        revision = hashlib.sha256(raw).hexdigest()
        count = 0
        for match in re.finditer(r"\(=\s*\(([^\s()]+)", text):
            start = match.start()
            depth = 0
            end = start
            for idx in range(start, len(text)):
                if text[idx] == "(":
                    depth += 1
                elif text[idx] == ")":
                    depth -= 1
                    if depth == 0:
                        end = idx + 1
                        break
            expression = text[start:end]
            rule_name = match.group(1)
            # PKG161-CODERABBIT: identity PER EQUATION, not per rule name --
            # multiple definitions of the same rule name are all preserved
            # (no overwrite) and each write is an actually stored record.
            equation_id = hashlib.sha256(f"{rule_name}\0{expression}".encode("utf-8")).hexdigest()[:12]
            self._upsert_knowledge_node(
                "DomainPatternNode",
                {
                    "pattern_id": "PUMA-" + rule_name + "-" + equation_id,
                    "pattern_code": rule_name,
                    "category": "puma_metta",
                    "title": "PUMA MeTTa rule " + rule_name,
                    "formal_invariant": expression,
                },
                source_path=str(source),
                source_revision=revision,
            )
            count += 1
        return {
            "status": "OK",
            "path": str(source),
            "source_revision": revision,
            "records_read": count,
            "nodes_written": count,
        }

    def import_cognee_feedback(self, storage_path: Path | str) -> Dict[str, Any]:
        """Import an explicit Cognee JSON file, never native OpenClaw memory."""
        source = Path(storage_path).resolve()
        if not source.is_file():
            return {"status": "MISSING", "path": str(source), "records_read": None}
        raw = source.read_bytes()
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict) or not str(payload.get("format", "")).startswith("Cognee-ECL"):
            raise ValueError("not a Cognee ECL feedback snapshot")
        revision = hashlib.sha256(raw).hexdigest()
        insights = [item for item in payload.get("insights", []) if isinstance(item, dict)]
        for insight in insights:
            self._upsert_knowledge_node(
                "CogneeFeedbackNode",
                insight,
                source_path=str(source),
                source_revision=revision,
            )
        return {
            "status": "OK",
            "path": str(source),
            "source_revision": revision,
            "records_read": len(insights),
            "nodes_written": len(insights),
            "ucb_effect": "NOT_APPLIED",
        }

    def derive_knowledge_next_decision(self, *, source_generation: str = "") -> Dict[str, Any]:
        """Read KB state and derive the next deterministic review decision.

        With no argument the historical global-first behaviour is unchanged.
        A requested generation restricts the effect to DomainPatternNode rows
        whose content_digest is exactly that generation; never fall back to a
        different generation when the requested one has no usable knowledge.
        """
        generation = str(source_generation or "").strip()
        query = "MATCH (d:DomainPatternNode) "
        params: Dict[str, Any] = {}
        if generation:
            query += "WHERE d.content_digest = $gen "
            params["gen"] = generation
        query += (
            "RETURN d.pattern_id, d.content_digest, d.title, d.is_stale "
            "ORDER BY d.pattern_id"
        )
        rows = self._exec(query, params)
        usable = [row for row in rows if not bool(row[3])]
        if not usable:
            reason = (
                "No non-stale DomainPatternNode matches the requested source_generation."
                if generation
                else "No non-stale DomainPatternNode is persisted."
            )
            return {
                "status": "DECIDED",
                "decision": "NO_KNOWLEDGE_AVAILABLE",
                "target_id": "",
                "source_digest": "",
                "reason": reason,
                "reader": "LadybugGraphEngine",
                "evidence_grade": "E1",
                "e3": 0,
                "full_loop_accepted": False,
            }
        pattern_id, digest, title, _ = usable[0]
        return {
            "status": "DECIDED",
            "decision": "REVIEW_DOMAIN_PATTERN",
            "target_id": str(pattern_id),
            "source_digest": str(digest or ""),
            "reason": (
                "First deterministic non-stale domain pattern in requested source_generation: "
                if generation
                else "First deterministic non-stale domain pattern: "
            ) + str(title or pattern_id),
            "reader": "LadybugGraphEngine",
            "evidence_grade": "E1",
            "e3": 0,
            "full_loop_accepted": False,
        }

    def persist_knowledge_next_decision(self) -> Dict[str, Any]:
        """Persist the reader-derived decision idempotently by content digest."""
        if self.read_only:
            raise RuntimeError("persist_knowledge_next_decision requires the single writer")
        decision = self.derive_knowledge_next_decision()
        semantic = {
            key: decision[key]
            for key in ("decision", "target_id", "source_digest", "reason", "reader", "evidence_grade")
        }
        digest = hashlib.sha256(
            json.dumps(semantic, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        decision_id = "KD-" + digest[:24].upper()
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._exec(
            """MERGE (d:KnowledgeDecisionNode {decision_id: $decision_id})
               ON CREATE SET d.created_at = $timestamp, d.decision = $decision,
                   d.target_id = $target_id, d.source_digest = $source_digest,
                   d.reason = $reason, d.reader = $reader,
                   d.evidence_grade = $evidence_grade, d.content_digest = $content_digest
               ON MATCH SET d.decision = $decision, d.target_id = $target_id,
                   d.source_digest = $source_digest, d.reason = $reason,
                   d.reader = $reader, d.evidence_grade = $evidence_grade,
                   d.content_digest = $content_digest""",
            {
                "decision_id": decision_id,
                "timestamp": timestamp,
                "decision": decision["decision"],
                "target_id": decision["target_id"],
                "source_digest": decision["source_digest"],
                "reason": decision["reason"],
                "reader": decision["reader"],
                "evidence_grade": decision["evidence_grade"],
                "content_digest": digest,
            },
        )
        return {**decision, "decision_id": decision_id, "content_digest": digest, "persisted": True}

    def wire_knowledge_and_memory(
        self,
        knowledge_root: Path | str,
        *,
        bq_exports_root: Optional[Path | str] = None,
        bigquery_ddl_root: Optional[Path | str] = None,
        sophia_db_path: Optional[Path | str] = None,
        puma_rules_path: Optional[Path | str] = None,
        cognee_feedback_path: Optional[Path | str] = None,
    ) -> Dict[str, Any]:
        """Wire KB1..KB5, Sophia III, PUMA and Cognee into LadybugDB."""
        components: Dict[str, Any] = {
            "knowledge_stores": self.import_knowledge_stores(
                knowledge_root,
                bq_exports_root=bq_exports_root,
                bigquery_ddl_root=bigquery_ddl_root,
            )
        }
        if sophia_db_path is not None:
            components["sophia"] = self.import_sophia_episodes(sophia_db_path)
        if puma_rules_path is not None:
            components["puma"] = self.import_puma_rules(puma_rules_path)
        if cognee_feedback_path is not None:
            components["cognee"] = self.import_cognee_feedback(cognee_feedback_path)
        components["next_decision"] = self.persist_knowledge_next_decision()
        component_ok = [components["knowledge_stores"]["status"] == "OK"]
        component_ok.extend(
            value.get("status") in {"OK", "DECIDED"}
            for key, value in components.items() if key != "knowledge_stores"
        )
        return {
            "status": "WIRED_WITH_SOURCE_PROVENANCE" if all(component_ok) else "PARTIAL_WITH_SOURCE_PROVENANCE",
            "components": components,
            "next_decision": components["next_decision"],
            "evidence_grade": "E1",
            "e3": 0,
            "full_loop_accepted": False,
        }

    def count_summary(self) -> Dict[str, int]:
        """Count every node table and relation type (4-Maps + 8+5 edges + AST/CFG/CPG)."""
        summary: Dict[str, int] = {}
        for label in ALL_NODE_TABLES:
            try:
                rows = self._exec(f"MATCH (n:{label}) RETURN count(n)")
                summary[f"node:{label}"] = int(rows[0][0]) if rows else 0
            except Exception:
                # PKG-148 schema isolation: the additive L2/migration tables
                # are optional -- a dedicated CPG store that never ran the
                # migration genuinely holds zero of them.  Missing mandatory
                # core tables keep the honest -1 sentinel.
                summary[f"node:{label}"] = 0 if label in L2_MIGRATION_NODE_TABLES else -1
        for rel in ALL_REL_TABLES:
            try:
                rows = self._exec(f"MATCH ()-[r:{rel}]->() RETURN count(r)")
                summary[f"rel:{rel}"] = int(rows[0][0]) if rows else 0
            except Exception:
                summary[f"rel:{rel}"] = -1
        return summary

    def read_graph_depth_edges(self, *, limit: int = 100) -> Dict[str, List[Dict[str, Any]]]:
        """Read back the real PKG-158 graph-depth edges (reader half of the proof).

        Companion reader for the PKG-158 depth writers (link_cfg_next,
        link_data_dep, link_taint_reaches and the pre-existing
        mark_stale_on_upgrade / skry UPGRADED_FROM writers): returns the
        actually persisted CFG_NEXT / DATA_DEP / TAINT_REACHES / UPGRADED_FROM
        edges with endpoint ids and properties, so a writer->reader cycle can
        be verified against values and not only against counts.  Works on
        read-only connections; query errors propagate honestly.
        """
        bounded = max(1, int(limit))
        queries: Dict[str, Tuple[str, Tuple[str, ...]]] = {
            "CFG_NEXT": (
                "MATCH (a:CfgBlock)-[r:CFG_NEXT]->(b:CfgBlock) "
                "RETURN a.block_id, b.block_id, r.branch_kind, r.guard_expr",
                ("src", "dst", "branch_kind", "guard_expr"),
            ),
            "DATA_DEP": (
                "MATCH (a:AstNode)-[r:DATA_DEP]->(b:AstNode) "
                "RETURN a.node_id, b.node_id, r.var_name, r.dep_kind",
                ("src", "dst", "var_name", "dep_kind"),
            ),
            "TAINT_REACHES": (
                "MATCH (a:CpgNode)-[r:TAINT_REACHES]->(b:CpgNode) "
                "RETURN a.cpg_id, b.cpg_id, r.sink_kind",
                ("src", "dst", "sink_kind"),
            ),
            "UPGRADED_FROM": (
                "MATCH (a:ProgramNode)-[r:UPGRADED_FROM]->(b:ProgramNode) "
                "RETURN a.node_id, b.node_id, r.old_digest, r.new_digest, r.upgraded_at",
                ("src", "dst", "old_digest", "new_digest", "upgraded_at"),
            ),
        }
        result: Dict[str, List[Dict[str, Any]]] = {}
        for rel, (query, fields) in queries.items():
            edges: List[Dict[str, Any]] = []
            for row in self._exec(f"{query} LIMIT {bounded}"):
                edges.append(
                    {name: ("" if value is None else str(value)) for name, value in zip(fields, row)}
                )
            result[rel] = edges
        return result

    # ------------------------------------------------------------------
    # PKG-148: additive, idempotent migration of the historical Kuzu
    # CFG / L2 / W1-W10 snapshot universe into LadybugDB.
    # ------------------------------------------------------------------

    def _migration_counts(self) -> Dict[str, int]:
        """count_summary without the receipt bookkeeping table itself."""
        return {key: val for key, val in self.count_summary().items() if key != "node:MigrationReceiptNode"}

    def _existing_keys(self, label: str, key_field: str) -> set[str]:
        rows = self._exec(f"MATCH (n:{label}) RETURN n.{key_field}")
        return {str(row[0]) for row in rows if row[0] is not None}

    def _l2_corpus_digest(self, algorithm: str = "") -> Tuple[str, str, int]:
        """Digest over the complete migrated L2 W-target corpus (reader-verifiable).

        Covers all nine exported Arrow row fields (target, module, protocol,
        defect_class, w_predicate, pattern_id, category, title, relation_hint)
        plus the canonical_finding_key itself, so an enrichment of a display
        field changes the corpus digest exactly like a new target would and
        the reader-side re-verification stays honest.
        """
        rows = self._exec(
            "MATCH (t:L2WTargetNode) "
            "RETURN t.canonical_finding_key, t.w_predicate, t.target, t.defect_class, "
            "t.protocol, t.module, t.pattern_id, t.category, t.title, t.relation_hint "
            "ORDER BY t.canonical_finding_key"
        )
        corpus = [[("" if value is None else str(value)) for value in row] for row in rows]
        digest, algo = _digest_canonical(corpus, algorithm)
        return digest, algo, len(corpus)

    # ------------------------------------------------------------------
    # PKG-160 P1-A2: grounded graph-depth writers + versioned readers
    # ------------------------------------------------------------------

    def _ensure_pkg160_depth_tables(self) -> None:
        """Idempotently create the additive PKG-160 depth/L2-context tables.

        Dedicated CPG stores (ladybug_cpg_v27.lbug) keep exactly CPG_ALL_TABLES
        (schema isolation), so receipts/W11 live only in non-dedicated L2/depth
        contexts.  Additive + idempotent; never resets anything (F-28).
        """
        if Path(self.db_path).name.lower() == DEDICATED_CPG_STORE_FILENAME:
            raise RuntimeError(
                "PKG-160 P1-A2 depth/L2 tables (receipts, W11) are not part of the "
                "dedicated CPG store ladybug_cpg_v27.lbug (schema isolation)"
            )
        self._exec(
            """CREATE NODE TABLE IF NOT EXISTS CPGDepthFactNode(
                receipt_id STRING, fact_kind STRING, facts_written INT64, facts_rejected INT64,
                provenance STRING, source_generation STRING, source_revision STRING, scope STRING,
                committed_generation INT64, imported_at STRING, content_digest STRING,
                PRIMARY KEY(receipt_id))"""
        )
        self._exec(
            """CREATE NODE TABLE IF NOT EXISTS W11PredicateNode(
                w11_id STRING, predicate_version STRING, w_key STRING, module STRING,
                function STRING, status STRING, evidence STRING, provenance STRING,
                source_generation STRING, source_revision STRING, scope STRING,
                imported_at STRING, content_digest STRING, package_digest STRING,
                checkpoint_seq INT64, source_path STRING, source_line INT64,
                visibility STRING, PRIMARY KEY(w11_id))"""
        )
        if not self.read_only:
            # Add only the W11 source-binding columns; never reset or move a DB.
            columns = self._table_columns("W11PredicateNode")
            for name, col_type in (
                ("package_digest", "STRING"),
                ("checkpoint_seq", "INT64"),
                ("source_path", "STRING"),
                ("source_line", "INT64"),
                ("visibility", "STRING"),
            ):
                if name in columns:
                    continue
                try:
                    self._exec(f"ALTER TABLE W11PredicateNode ADD {name} {col_type}")
                except Exception as exc:
                    raise RuntimeError(
                        f"Ladybug additive W11 schema migration failed for {name}"
                    ) from exc
                columns.add(name)
        if hasattr(self, "_table_columns_cache"):
            self._table_columns_cache.clear()

    def _pkg160_receipt(
        self,
        fact_kind: str,
        facts_written: int,
        facts_rejected: int,
        *,
        provenance: str,
        source_generation: str,
        source_revision: str,
        scope: str,
    ) -> str:
        """Write the deterministic, idempotent depth-fact receipt node."""
        receipt_id = "DEPTH-" + hashlib.sha256(
            "|".join([
                str(fact_kind), str(provenance), str(source_generation),
                str(source_revision), str(scope),
            ]).encode("utf-8")
        ).hexdigest()[:24]
        digest = hashlib.sha256(
            f"{receipt_id}|{facts_written}|{facts_rejected}".encode("utf-8")
        ).hexdigest()
        self._exec(
            """MERGE (r:CPGDepthFactNode {receipt_id: $rid})
               SET r.fact_kind = $kind, r.facts_written = $written, r.facts_rejected = $rejected,
                   r.provenance = $prov, r.source_generation = $gen, r.source_revision = $rev,
                   r.scope = $scope, r.imported_at = $ts, r.content_digest = $dig""",
            {
                "rid": receipt_id, "kind": str(fact_kind), "written": int(facts_written),
                "rejected": int(facts_rejected), "prov": str(provenance),
                "gen": str(source_generation), "rev": str(source_revision),
                "scope": str(scope), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "dig": digest,
            },
        )
        return receipt_id

    def _cognitive_bridge_receipt(
        self,
        *,
        facts_written: int,
        facts_rejected: int,
        provenance: str,
        source_generation: str,
        source_revision: str,
        scope: str,
        allow_dedicated_cpg: bool,
    ) -> Tuple[str, str]:
        """Persist a cognitive receipt without widening the dedicated CPG schema.

        Depth stores retain the historical CPGDepthFactNode receipt.  The
        dedicated CPG store already owns StoreProvenanceNode, so its receipt is
        projected there additively instead of creating the depth-only W11 /
        CPGDepthFactNode tables.  The payload binds counts, generation and the
        selected-source SHA-256; no commit generation is invented here.
        """
        if Path(self.db_path).name.lower() != DEDICATED_CPG_STORE_FILENAME:
            return self._pkg160_receipt(
                "COGNITIVE_BRIDGE", facts_written, facts_rejected,
                provenance=provenance, source_generation=source_generation,
                source_revision=source_revision, scope=scope,
            ), "CPGDepthFactNode"
        if not allow_dedicated_cpg:
            raise RuntimeError("dedicated CPG cognitive receipt was not enabled")
        receipt_id = "COGNITIVE-" + hashlib.sha256(
            "|".join([
                "COGNITIVE_BRIDGE", str(provenance), str(source_generation),
                str(source_revision), str(scope),
            ]).encode("utf-8")
        ).hexdigest()[:24]
        payload = {
            "receipt_id": receipt_id,
            "fact_kind": "COGNITIVE_BRIDGE",
            "facts_written": int(facts_written),
            "facts_rejected": int(facts_rejected),
            "provenance": str(provenance),
            "source_generation": str(source_generation),
            "source_revision": str(source_revision),
            "scope": str(scope),
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        self._exec(
            """MERGE (r:StoreProvenanceNode {store_key: $rid})
               SET r.host_id = $scope, r.store_id = $store, r.role = 'COGNITIVE_BRIDGE',
                   r.revision = $rev, r.checkpoint = 0, r.digest = $dig,
                   r.updated_at = $ts, r.source_generation = $gen,
                   r.source_path = $prov, r.scope = $scope,
                   r.facts_written = $written, r.facts_rejected = $rejected,
                   r.payload_json = $payload""",
            {
                "rid": receipt_id, "scope": str(scope), "store": self.db_path.name,
                "rev": str(source_revision), "dig": digest,
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "gen": str(source_generation), "prov": str(provenance),
                "written": int(facts_written), "rejected": int(facts_rejected),
                "payload": canonical,
            },
        )
        return receipt_id, "StoreProvenanceNode"

    def ingest_cpg_depth_facts(
        self,
        *,
        provenance: str,
        source_generation: str,
        source_revision: str = "",
        scope: str = "",
        cpg_nodes: Optional[Any] = None,
        ast_nodes: Optional[Any] = None,
        cfg_blocks: Optional[Any] = None,
        taint_flows: Optional[Any] = None,
        cfg_next_edges: Optional[Any] = None,
        data_dep_edges: Optional[Any] = None,
        taint_reaches_edges: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Versioned grounded Writer for CFG_NEXT / DATA_DEP / TAINT_* (PKG-160 P1-A2).

        Contract:
        - provenance gate: cfg_next/data_dep only from MoveScanner/Revela/IR/
          compiler/cpg_bundle/TreeTrace/Skry-class tools; every taint fact only
          from TreeTrace/IR/Skry.  Tree-Sitter syntax provenance raises
          UngroundedDepthFactError BEFORE anything is written (fail-closed).
        - every fact requires a non-empty source_generation; detached endpoints
          are counted, never invented (delegated to ingest_movy_repo_graph).
        - idempotent MERGE + deterministic receipt (CPGDepthFactNode) carrying
          provenance / generation / revision / scope.
        """
        if cfg_next_edges:
            validate_depth_fact_provenance("CFG_NEXT", provenance, source_generation)
        if data_dep_edges:
            validate_depth_fact_provenance("DATA_DEP", provenance, source_generation)
        if taint_flows or taint_reaches_edges:
            validate_depth_fact_provenance("TAINT", provenance, source_generation)
        # PKG-160 REVIEW FIX: preflight the store/schema contract BEFORE any
        # write access -- a dedicated CPG store must fail without a single
        # partial mutation (facts are never written ahead of the guaranteed
        # RuntimeError from the schema-isolation guard).
        self._ensure_pkg160_depth_tables()
        base = self.ingest_movy_repo_graph(
            cpg_nodes=cpg_nodes,
            ast_nodes=ast_nodes,
            cfg_blocks=cfg_blocks,
            taint_flows=taint_flows,
            cfg_next_edges=cfg_next_edges,
            data_dep_edges=data_dep_edges,
            taint_reaches_edges=taint_reaches_edges,
            source_generation=source_generation,
        )
        written = sum(
            int(base.get(key, 0))
            for key in (
                "cfg_next_edges_ingested", "data_dep_edges_ingested",
                "taint_flows_ingested", "taint_reaches_edges_ingested",
                "cpg_nodes_ingested", "ast_nodes_ingested", "cfg_blocks_ingested",
            )
        )
        rejected = sum(
            int(base.get(key, 0))
            for key in (
                "cfg_next_edges_skipped_missing_endpoint", "data_dep_edges_skipped_missing_endpoint",
                "taint_reaches_edges_skipped_missing_endpoint",
            )
        )
        receipt_id = self._pkg160_receipt(
            "CPG_DEPTH",
            written,
            rejected,
            provenance=provenance,
            source_generation=source_generation,
            source_revision=source_revision,
            scope=scope,
        )
        return {
            "status": "WRITTEN",
            "provenance": str(provenance),
            "source_generation": str(source_generation),
            "source_revision": str(source_revision),
            "scope": str(scope),
            "facts_written": written,
            "facts_rejected_missing_endpoint": rejected,
            "receipt_id": receipt_id,
            "base_stats": base,
        }

    def ingest_upgrade_history(
        self,
        entries: Sequence[Dict[str, Any]],
        *,
        provenance: str,
        source_generation: str,
        source_revision: str = "",
        scope: str = "",
    ) -> Dict[str, Any]:
        """UPGRADED_FROM strictly from real Move.lock / on-chain upgrade history.

        Each entry needs package_id + from/to manifest digests (or on-chain
        package digests) that DIFFER; endpoints must already exist as
        ProgramNodes (from_node_id/to_node_id or FN- ids).  Missing or
        self-identical history stays OPEN with zero edges -- no '*_v2' name
        heuristics, no invented digests, no reset (F-28).
        """
        validate_depth_fact_provenance("UPGRADED_FROM", provenance, source_generation)
        self._ensure_pkg160_depth_tables()
        edges_written = 0
        rejected: List[Dict[str, str]] = []
        open_entries: List[str] = []
        for entry in entries or []:
            package_id = str(entry.get("package_id") or "").strip()
            from_digest = str(entry.get("from_manifest_digest") or entry.get("from_digest") or "").strip()
            to_digest = str(entry.get("to_manifest_digest") or entry.get("to_digest") or "").strip()
            from_node = str(entry.get("from_node_id") or "").strip()
            to_node = str(entry.get("to_node_id") or "").strip()
            if not package_id or not from_digest or not to_digest or from_digest.upper() == to_digest.upper():
                open_entries.append(package_id or "<missing-package-id>")
                continue
            if not from_node:
                from_node = f"PKG-{package_id}@{from_digest[:12]}"
            if not to_node:
                to_node = f"PKG-{package_id}@{to_digest[:12]}"
            if not from_node.startswith(("FN-", "MOD-", "PKG-")):
                from_node = f"PKG-{from_node}"
            if not to_node.startswith(("FN-", "MOD-", "PKG-")):
                to_node = f"PKG-{to_node}"
            # PKG161-CODERABBIT: write UPGRADED_FROM from the NEW version to
            # the OLD one, exactly like mark_stale_on_upgrade() -- the legacy
            # version is the upgrade target lineage source.
            found = self._exec(
                "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                "RETURN a.node_id, b.node_id",
                {"src": to_node, "dst": from_node},
            )
            if not found:
                rejected.append({"package_id": package_id, "reason": "missing_program_endpoint"})
                continue
            self._exec(
                "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                "MERGE (a)-[r:UPGRADED_FROM]->(b) "
                "SET r.old_digest = $old_d, r.new_digest = $new_d, r.upgraded_at = $ts",
                {
                    "src": to_node, "dst": from_node,
                    "old_d": from_digest, "new_d": to_digest,
                    "ts": str(entry.get("upgraded_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
                },
            )
            edges_written += 1
        receipt_id = self._pkg160_receipt(
            "UPGRADED_FROM",
            edges_written,
            len(rejected) + len(open_entries),
            provenance=provenance,
            source_generation=source_generation,
            source_revision=source_revision,
            scope=scope,
        )
        status = "SOURCED" if edges_written else "OPEN"
        return {
            "status": status,
            "edges_written": edges_written,
            "entries_open": open_entries,
            "entries_rejected": rejected,
            "provenance": str(provenance),
            "source_generation": str(source_generation),
            "receipt_id": receipt_id,
        }

    def ingest_movy_repo_info_functions(
        self,
        functions: Sequence[Dict[str, Any]],
        calls: Sequence[Dict[str, Any]],
        *,
        provenance: str = "movy-repo-info",
        source_generation: str = "",
        source_revision: str = "",
        scope: str = "",
    ) -> Dict[str, Any]:
        """MovyFunctionNode / MovyCallsEdge writer from read_repo_info_graph_facts.

        Idempotent MERGE; a call edge is written only when BOTH function nodes
        exist (missing endpoints counted, never invented).
        """
        if not str(source_generation or "").strip():
            raise UngroundedDepthFactError("MovyFunctionNode: source_generation is required")
        # PKG-160 REVIEW FIX: preflight the store/schema contract BEFORE any
        # write access (dedicated CPG store -> RuntimeError, zero mutation).
        self._ensure_pkg160_depth_tables()
        digest = str(source_generation)
        functions_ingested = 0
        id_by_repo_id: Dict[str, str] = {}
        for fn in functions or []:
            repo_id = str(fn.get("repo_id") or fn.get("id") or "").strip()
            module_id = str(fn.get("module_id") or fn.get("module_name") or "").strip()
            function_name = str(fn.get("function_name") or fn.get("name") or "").strip()
            if not repo_id or not function_name:
                continue
            node_id = str(fn.get("node_id") or "").strip() or (
                f"MOVYFN-{module_id or 'module'}::{function_name}#{repo_id}"
            )
            id_by_repo_id[repo_id] = node_id
            self._exec(
                """MERGE (f:MovyFunctionNode {id: $nid})
                   SET f.module_id = $mod, f.package_id = $pkg, f.module_name = $mod,
                       f.function_name = $fn, f.visibility = $vis, f.is_entry = $entry,
                       f.takes_mut_state = $mut, f.content_digest = $dig""",
                {
                    "nid": node_id, "mod": module_id,
                    "pkg": str(fn.get("package_id") or ""), "fn": function_name,
                    "vis": str(fn.get("visibility") or ""),
                    "entry": bool(fn.get("is_entry", False)),
                    "mut": bool(fn.get("takes_mut_state", False)), "dig": digest,
                },
            )
            functions_ingested += 1
        calls_ingested = 0
        calls_skipped = 0
        for call in calls or []:
            caller_id = id_by_repo_id.get(str(call.get("caller_repo_id") or call.get("caller_id") or ""))
            callee_id = id_by_repo_id.get(str(call.get("callee_repo_id") or call.get("callee_id") or ""))
            if not caller_id or not callee_id:
                calls_skipped += 1
                continue
            self._exec(
                "MATCH (a:MovyFunctionNode {id: $src}), (b:MovyFunctionNode {id: $dst}) "
                "MERGE (a)-[r:MovyCallsEdge]->(b) SET r.call_site = $site",
                {
                    "src": caller_id, "dst": callee_id,
                    "site": str(call.get("call_site") or "repo-info:function_call"),
                },
            )
            calls_ingested += 1
        receipt_id = self._pkg160_receipt(
            "MOVY_REPO_INFO",
            functions_ingested + calls_ingested,
            calls_skipped,
            provenance=provenance,
            source_generation=source_generation,
            source_revision=source_revision,
            scope=scope,
        )
        return {
            "status": "WRITTEN",
            "functions_ingested": functions_ingested,
            "calls_ingested": calls_ingested,
            "calls_skipped_missing_endpoint": calls_skipped,
            "receipt_id": receipt_id,
        }

    def ingest_cognitive_bridge_facts(
        self,
        *,
        sophia_episodes: Optional[Sequence[Dict[str, Any]]] = None,
        cognee_feedback: Optional[Sequence[Dict[str, Any]]] = None,
        dual_graph_nodes: Optional[Sequence[Dict[str, Any]]] = None,
        domain_patterns: Optional[Sequence[Dict[str, Any]]] = None,
        propertyspec_templates: Optional[Sequence[Dict[str, Any]]] = None,
        calibration_pairs: Optional[Sequence[Dict[str, Any]]] = None,
        multi_defect_combos: Optional[Sequence[Dict[str, Any]]] = None,
        verified_bounties: Optional[Sequence[Dict[str, Any]]] = None,
        graphnosis_assertions: Optional[Sequence[Dict[str, Any]]] = None,
        pattern_matches_cpg: Optional[Sequence[Dict[str, Any]]] = None,
        causal_chain_edges: Optional[Sequence[Dict[str, Any]]] = None,
        provenance: str,
        source_generation: str,
        source_revision: str = "",
        scope: str = "",
        allow_dedicated_cpg: bool = False,
    ) -> Dict[str, Any]:
        """Cognitive bridges ONLY from actually existing stores/receipts.

        Records are written verbatim (no synthesis); PATTERN_MATCHES_CPG and
        CausalChainEdge require BOTH endpoints to exist (counted skips, never
        invented).  Missing stores stay empty at the CALLER (honest MISSING
        statuses); this writer never fabricates productive claims.
        """
        if not str(source_generation or "").strip():
            raise UngroundedDepthFactError("CognitiveBridge: source_generation is required")
        # Preserve the historical fail-closed default for direct depth writers.
        # The explicit production CPG bridge opts in and uses the already
        # existing StoreProvenanceNode receipt instead of depth-only tables.
        if Path(self.db_path).name.lower() != DEDICATED_CPG_STORE_FILENAME:
            self._ensure_pkg160_depth_tables()
        elif not allow_dedicated_cpg:
            self._ensure_pkg160_depth_tables()  # preflight raises before mutation
        imported_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        stats: Dict[str, Any] = {
            "sophia_episodes": 0, "cognee_feedback": 0, "dual_graph_nodes": 0,
            "domain_patterns": 0, "propertyspec_templates": 0, "calibration_pairs": 0,
            "multi_defect_combos": 0, "verified_bounties": 0, "graphnosis_assertions": 0,
            "pattern_matches_cpg": 0, "causal_chain_edges": 0,
            "pattern_matches_skipped_missing_endpoint": 0,
            "pattern_matches_skipped_ambiguous_endpoint": 0,
            "causal_chain_skipped_missing_endpoint": 0,
        }
        for ep in sophia_episodes or []:
            episode_id = str(ep.get("episode_id") or "").strip()
            if not episode_id:
                continue
            self._exec(
                """MERGE (e:SophiaEpisode {episode_id: $eid})
                   SET e.topology_hash = $th, e.invariant_id = $inv, e.target_descriptor = $td,
                       e.verdict = $verdict, e.confidence = $conf, e.hit_count = $hits,
                       e.tokens_saved_estimate = $tokens, e.cot_trajectory = $cot,
                       e.created_at = $created, e.notes = $notes, e.negative_cache = $neg,
                       e.content_digest = $dig, e.source_path = $prov,
                       e.source_revision = $rev, e.payload_json = $payload,
                       e.imported_at = $ts, e.is_stale = $stale""",
                {
                    "eid": episode_id, "th": str(ep.get("topology_hash") or ""),
                    "inv": str(ep.get("invariant_id") or ""),
                    "td": str(ep.get("target_descriptor") or ""),
                    "verdict": str(ep.get("verdict") or ""),
                    "conf": float(ep.get("confidence") or 0.0),
                    "tokens": int(ep.get("tokens_saved_estimate") or 0),
                    "hits": int(ep.get("hit_count") or 0),
                    "created": str(ep.get("created_at") or ""),
                    "notes": str(ep.get("notes") or "")[:500],
                    "cot": str(ep.get("cot_trajectory") or ""),
                    "neg": bool(ep.get("negative_cache", False)),
                    "dig": str(source_generation),
                    "prov": str(ep.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "payload": str(ep.get("payload_json") or json.dumps(ep, sort_keys=True, default=str)),
                    "stale": _coerce_bool_honest(ep.get("is_stale")),
                },
            )
            stats["sophia_episodes"] += 1
        for insight in cognee_feedback or []:
            insight_id = str(insight.get("insight_id") or "").strip()
            if not insight_id:
                continue
            self._exec(
                """MERGE (c:CogneeFeedbackNode {insight_id: $iid})
                   SET c.strategy_arm = $arm, c.failure_category = $cat,
                       c.ucb1_penalty_delta = $delta, c.consecutive_contradictions = $cc,
                       c.harness_repair_rule = $rule, c.content_digest = $dig,
                       c.source_path = $prov, c.source_revision = $rev,
                       c.payload_json = $payload, c.imported_at = $ts,
                       c.is_stale = $stale""",
                {
                    "iid": insight_id, "arm": str(insight.get("strategy_arm") or ""),
                    "cat": str(insight.get("failure_category") or ""),
                    "delta": float(insight.get("ucb1_penalty_delta") or 0.0),
                    "cc": int(insight.get("consecutive_contradictions") or 0),
                    "rule": str(insight.get("harness_repair_rule") or "")[:500],
                    "dig": str(source_generation),
                    "prov": str(insight.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "payload": str(insight.get("payload_json") or json.dumps(insight, sort_keys=True, default=str)),
                    "stale": _coerce_bool_honest(insight.get("is_stale")),
                },
            )
            stats["cognee_feedback"] += 1
        for node in dual_graph_nodes or []:
            node_id = str(node.get("node_id") or "").strip()
            if not node_id:
                continue
            self._exec(
                """MERGE (d:DualGraphNode {node_id: $nid})
                   SET d.graph_plane = $plane, d.map_layer = $layer, d.node_label = $label,
                       d.protocol_name = $proto, d.package_version = $ver, d.channel = $chan,
                       d.title = $title, d.properties_json = $props, d.content_sha256 = $sha,
                       d.content_digest = $dig, d.source_path = $prov,
                       d.source_revision = $rev, d.payload_json = $payload,
                       d.imported_at = $ts, d.is_stale = $stale""",
                {
                    "nid": node_id, "plane": str(node.get("graph_plane") or ""),
                    "layer": str(node.get("map_layer") or ""), "label": str(node.get("node_label") or ""),
                    "proto": str(node.get("protocol_name") or ""), "ver": str(node.get("package_version") or ""),
                    "chan": str(node.get("channel") or ""), "title": str(node.get("title") or ""),
                    "props": str(node.get("properties_json") or "")[:2000],
                    "sha": str(node.get("content_sha256") or hashlib.sha256(str(node_id).encode("utf-8")).hexdigest()),
                    "dig": str(source_generation),
                    "prov": str(node.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "payload": str(node.get("payload_json") or json.dumps(node, sort_keys=True, default=str)),
                    "stale": _coerce_bool_honest(node.get("is_stale")),
                },
            )
            stats["dual_graph_nodes"] += 1
        for pattern in domain_patterns or []:
            pattern_id = str(pattern.get("pattern_id") or "").strip()
            if not pattern_id:
                continue
            target_cpg_assignment = (
                "p.target_cpg_id = $cpg,"
                if str(pattern.get("target_cpg_id") or "").strip()
                else ""
            )
            is_stale_assignment = (
                "p.is_stale = $stale," if "is_stale" in pattern else ""
            )
            self._exec(
                f"""MERGE (p:DomainPatternNode {{pattern_id: $pid}})
                   SET p.pattern_code = $code, p.category = $cat, p.title = $title,
                       p.entry_protocol = $proto, p.module_name = $mod, p.function_name = $fn,
                       p.triplet_channel = $chan, p.move_defect_class = $cls, p.severity = $sev,
                       p.formal_invariant = $inv, {target_cpg_assignment}
                       {is_stale_assignment}
                       p.content_digest = $dig, p.source_path = $prov,
                       p.source_revision = $rev, p.payload_json = $payload,
                       p.imported_at = $ts""",
                {
                    "pid": pattern_id, "code": str(pattern.get("pattern_code") or ""),
                    "cat": str(pattern.get("category") or ""), "title": str(pattern.get("title") or ""),
                    "proto": str(pattern.get("entry_protocol") or ""), "mod": str(pattern.get("module_name") or ""),
                    "fn": str(pattern.get("function_name") or ""), "chan": str(pattern.get("triplet_channel") or ""),
                    "cls": str(pattern.get("move_defect_class") or ""), "sev": str(pattern.get("severity") or ""),
                    "inv": str(pattern.get("formal_invariant") or ""), "cpg": str(pattern.get("target_cpg_id") or ""),
                    "dig": str(source_generation),
                    "prov": str(pattern.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "stale": _coerce_bool_honest(pattern.get("is_stale")),
                    "payload": str(pattern.get("payload_json") or json.dumps(pattern, sort_keys=True, default=str)),
                },
            )
            stats["domain_patterns"] += 1
        for template in propertyspec_templates or []:
            template_id = str(template.get("template_id") or "").strip()
            if not template_id:
                continue
            self._exec(
                """MERGE (t:PropertySpecTemplateNode {template_id: $tid})
                   SET t.property_id = $pid, t.template_name = $name,
                       t.touch_channel = $chan, t.move_defect_class = $cls,
                       t.transition_scope = $scope, t.canonical_target_fn = $fn,
                       t.compiler_status = $compiler, t.content_digest = $dig,
                       t.source_path = $prov, t.source_revision = $rev,
                       t.payload_json = $payload, t.imported_at = $ts,
                       t.is_stale = $stale""",
                {
                    "tid": template_id, "pid": str(template.get("property_id") or ""),
                    "name": str(template.get("template_name") or ""),
                    "chan": str(template.get("touch_channel") or ""),
                    "cls": str(template.get("move_defect_class") or ""),
                    "scope": str(template.get("transition_scope") or ""),
                    "fn": str(template.get("canonical_target_fn") or ""),
                    "compiler": str(template.get("compiler_status") or ""),
                    "dig": str(source_generation),
                    "prov": str(template.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "payload": str(template.get("payload_json") or json.dumps(template, sort_keys=True, default=str)),
                    "stale": _coerce_bool_honest(template.get("is_stale")),
                },
            )
            stats["propertyspec_templates"] += 1
        for pair in calibration_pairs or []:
            calibration_id = str(pair.get("calibration_id") or "").strip()
            if not calibration_id:
                continue
            raw_loss = pair.get("historical_loss_usd")
            raw_fp = pair.get("patched_false_positive_count")
            self._exec(
                """MERGE (c:CalibrationPairNode {calibration_id: $cid})
                   SET c.protocol_name = $proto, c.pattern_code = $code,
                       c.template_id = $tid, c.title = $title,
                       c.vuln_package_digest = $vuln, c.patched_package_digest = $patched,
                       c.historical_loss_usd = $loss, c.patched_false_positive_count = $fp,
                       c.phase6_gate_passed = $gate, c.content_digest = $dig,
                       c.source_path = $prov, c.source_revision = $rev,
                       c.payload_json = $payload, c.imported_at = $ts,
                       c.is_stale = $stale""",
                {
                    "cid": calibration_id, "proto": str(pair.get("protocol_name") or ""),
                    "code": str(pair.get("pattern_code") or ""),
                    "tid": str(pair.get("template_id") or ""),
                    "title": str(pair.get("title") or ""),
                    "vuln": str(pair.get("vuln_package_digest") or ""),
                    "patched": str(pair.get("patched_package_digest") or ""),
                    "loss": float(raw_loss) if raw_loss not in (None, "") else None,
                    "fp": int(raw_fp) if raw_fp not in (None, "") else None,
                    "gate": _coerce_bool_honest(pair.get("phase6_gate_passed")),
                    "dig": str(source_generation),
                    "prov": str(pair.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "payload": str(pair.get("payload_json") or json.dumps(pair, sort_keys=True, default=str)),
                    "stale": _coerce_bool_honest(pair.get("is_stale")),
                },
            )
            stats["calibration_pairs"] += 1
        for combo in multi_defect_combos or []:
            combo_id = str(combo.get("combo_id") or "").strip()
            if not combo_id:
                continue
            self._exec(
                """MERGE (m:MultiDefectComboNode {combo_id: $cid})
                   SET m.tier = $tier, m.class_1_producer = $c1, m.class_2_propagator = $c2,
                       m.class_3_monetizer = $c3, m.triplet_signature = $sig,
                       m.shared_channel = $chan, m.target_protocols = $protos,
                       m.combination_title = $title, m.linked_pattern_code = $lpc,
                       m.linked_template_id = $ltid, m.bounty_quality_score = $bqs,
                       m.ucb1_bandit_score = $ucb, m.content_digest = $dig,
                       m.source_path = $prov, m.source_revision = $rev,
                       m.payload_json = $payload, m.imported_at = $ts,
                       m.is_stale = $stale""",
                {
                    "cid": combo_id, "tier": str(combo.get("tier") or ""),
                    "c1": str(combo.get("class_1_producer") or ""), "c2": str(combo.get("class_2_propagator") or ""),
                    "c3": str(combo.get("class_3_monetizer") or ""), "sig": str(combo.get("triplet_signature") or ""),
                    "chan": str(combo.get("shared_channel") or ""), "protos": str(combo.get("target_protocols") or ""),
                    "title": str(combo.get("combination_title") or ""), "lpc": str(combo.get("linked_pattern_code") or ""),
                    "ltid": str(combo.get("linked_template_id") or ""),
                    "bqs": float(combo.get("bounty_quality_score") or 0.0),
                    "ucb": float(combo.get("ucb1_bandit_score") or 0.0),
                    "dig": str(source_generation),
                    "prov": str(combo.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "payload": str(combo.get("payload_json") or json.dumps(combo, sort_keys=True, default=str)),
                    "stale": _coerce_bool_honest(combo.get("is_stale")),
                },
            )
            stats["multi_defect_combos"] += 1
        for bounty in verified_bounties or []:
            bounty_id = str(bounty.get("bounty_id") or "").strip()
            if not bounty_id:
                continue
            raw_p_score = bounty.get("p_score")
            # Missing probability is NULL, never a fabricated measured zero.
            p_score = float(raw_p_score) if raw_p_score not in (None, "") else None
            self._exec(
                """MERGE (v:VerifiedBounty {bounty_id: $bid})
                   SET v.protocol_name = $proto, v.defect_class = $cls, v.p_score = $p,
                       v.content_digest = $dig, v.source_path = $prov,
                       v.source_revision = $rev, v.payload_json = $payload,
                       v.imported_at = $ts, v.is_stale = $stale""",
                {
                    "bid": bounty_id, "proto": str(bounty.get("protocol_name") or ""),
                    "cls": str(bounty.get("defect_class") or ""),
                    "p": p_score,
                    "dig": str(source_generation),
                    "prov": str(bounty.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "payload": str(bounty.get("payload_json") or json.dumps(bounty, sort_keys=True, default=str)),
                    "stale": _coerce_bool_honest(bounty.get("is_stale")),
                },
            )
            stats["verified_bounties"] += 1
        for assertion in graphnosis_assertions or []:
            verification_id = str(
                assertion.get("verification_id") or assertion.get("assertion_id") or ""
            ).strip()
            if not verification_id:
                continue
            self._exec(
                """MERGE (v:VerificationNode {verification_id: $vid})
                   SET v.verdict = $verdict, v.content_digest = $dig,
                       v.is_stale = $stale, v.source_path = $prov,
                       v.source_revision = $rev, v.payload_json = $payload,
                       v.imported_at = $ts""",
                {
                    "vid": verification_id,
                    "verdict": str(assertion.get("status") or assertion.get("verdict") or ""),
                    "dig": str(source_generation),
                    "stale": str(assertion.get("status") or "").upper() == "STALE",
                    "prov": str(assertion.get("source_path") or provenance),
                    "rev": str(source_revision), "ts": imported_at,
                    "payload": str(assertion.get("payload_json") or json.dumps(assertion, sort_keys=True, default=str)),
                },
            )
            stats["graphnosis_assertions"] += 1
        for match in pattern_matches_cpg or []:
            pattern_id = str(match.get("pattern_id") or "").strip()
            cpg_id = str(match.get("cpg_id") or "").strip()
            if not pattern_id or not cpg_id:
                stats["pattern_matches_skipped_missing_endpoint"] += 1
                continue
            found = self._exec(
                "MATCH (p:DomainPatternNode {pattern_id: $pid}), (c:CpgNode {cpg_id: $cid}) "
                "RETURN p.pattern_id, c.cpg_id",
                {"pid": pattern_id, "cid": cpg_id},
            )
            if not found:
                stats["pattern_matches_skipped_missing_endpoint"] += 1
                continue
            self._exec(
                "MATCH (p:DomainPatternNode {pattern_id: $pid}), (c:CpgNode {cpg_id: $cid}) "
                "MERGE (p)-[r:PATTERN_MATCHES_CPG]->(c) SET r.content_digest = $dig",
                {"pid": pattern_id, "cid": cpg_id, "dig": str(source_generation)},
            )
            stats["pattern_matches_cpg"] += 1
        for chain in causal_chain_edges or []:
            src_class = str(chain.get("src_class_id") or "").strip()
            dst_class = str(chain.get("dst_class_id") or "").strip()
            if not src_class or not dst_class:
                stats["causal_chain_skipped_missing_endpoint"] += 1
                continue
            found = self._exec(
                "MATCH (a:DefectClassNode {class_id: $src}), (b:DefectClassNode {class_id: $dst}) "
                "RETURN a.class_id, b.class_id",
                {"src": src_class, "dst": dst_class},
            )
            if not found:
                stats["causal_chain_skipped_missing_endpoint"] += 1
                continue
            self._exec(
                "MATCH (a:DefectClassNode {class_id: $src}), (b:DefectClassNode {class_id: $dst}) "
                "MERGE (a)-[r:CausalChainEdge]->(b) SET r.causal_type = $ctype",
                {"src": src_class, "dst": dst_class, "ctype": str(chain.get("causal_type") or "")},
            )
            stats["causal_chain_edges"] += 1
        skipped_keys = ("missing_endpoint", "ambiguous_endpoint")
        written = sum(v for k, v in stats.items() if not k.endswith(skipped_keys))
        rejected = sum(v for k, v in stats.items() if k.endswith(skipped_keys))
        receipt_id, receipt_table = self._cognitive_bridge_receipt(
            facts_written=written,
            facts_rejected=rejected,
            provenance=provenance,
            source_generation=source_generation,
            source_revision=source_revision,
            scope=scope,
            allow_dedicated_cpg=allow_dedicated_cpg,
        )
        return {
            "status": "WRITTEN", **stats, "receipt_id": receipt_id,
            "receipt_table": receipt_table,
            "provenance": str(provenance), "source_generation": str(source_generation),
            "source_revision": str(source_revision), "scope": str(scope),
        }

    def ingest_w11_predicate_state(
        self,
        *,
        rows: Optional[Sequence[Dict[str, Any]]] = None,
        status: str = "",
        open_reason: str = "",
        provenance: str = "",
        source_generation: str = "",
        source_revision: str = "",
        scope: str = "",
        require_canonical_public_entry: bool = False,
    ) -> Dict[str, Any]:
        """W11 as a SEPARATE versioned predicate (never mixed into W1..W10).

        rows require provenance + source_generation (fail-closed otherwise).
        When the fachliche source is missing the caller passes status='OPEN'
        with open_reason; the OPEN state is recorded explicitly and read back
        by read_w11_predicate_state() -- it is never silently counted as
        productive coverage.
        """
        imported_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        status_u = str(status or "").strip().upper()
        if rows:
            if status_u == "OPEN":
                raise UngroundedDepthFactError("W11: OPEN status cannot carry rows")
            if not str(provenance or "").strip() or not str(source_generation or "").strip():
                raise UngroundedDepthFactError("W11: rows require provenance and source_generation")
        if require_canonical_public_entry:
            tool = str(provenance or "").strip().lower()
            if tool not in W11_GROUNDED_VISIBILITY_TOOLS:
                raise UngroundedDepthFactError(
                    f"W11: provenance '{provenance}' cannot ground source visibility"
                )
            if not rows or not str(source_revision or "").strip() or not str(scope or "").strip():
                raise UngroundedDepthFactError(
                    "W11: canonical rows require source_revision, package scope and non-empty rows"
                )
        prepared_rows: List[Dict[str, Any]] = []
        seen_ids: set[str] = set()
        for row in rows or []:
            w_key = str(row.get("w_key") or "").strip()
            if not w_key or w_key == W11_STATUS_ROW_KEY:
                continue
            package_digest = str(row.get("package_digest") or "").strip().lower()
            checkpoint_seq = row.get("checkpoint_seq")
            source_path = str(row.get("source_path") or "").strip()
            source_line = row.get("source_line")
            visibility = str(row.get("visibility") or "").strip()
            if require_canonical_public_entry:
                if w_key != W11_PUBLIC_PACKAGE_ENTRY:
                    raise UngroundedDepthFactError(
                        f"W11: non-canonical predicate '{w_key}' refused"
                    )
                if (
                    not re.fullmatch(r"[0-9a-f]{64}", package_digest)
                    or type(checkpoint_seq) is not int
                    or checkpoint_seq <= 0
                    or not source_path
                    or type(source_line) is not int
                    or source_line <= 0
                    or not visibility
                    or not str(row.get("module") or "").strip()
                    or not str(row.get("function") or "").strip()
                    or not str(row.get("evidence") or "").strip()
                ):
                    raise UngroundedDepthFactError(
                        "W11: every canonical row requires package_digest, checkpoint_seq, "
                        "source path/line, visibility, module, function and evidence"
                    )
                try:
                    evidence_object = json.loads(str(row.get("evidence") or ""))
                except ValueError as exc:
                    raise UngroundedDepthFactError(
                        "W11: canonical evidence must be a structured JSON object"
                    ) from exc
                if not isinstance(evidence_object, dict) or not re.fullmatch(
                    r"[0-9a-f]{64}", str(evidence_object.get("source_sha256") or "")
                ):
                    raise UngroundedDepthFactError(
                        "W11: structured evidence requires source_sha256"
                    )
                if (
                    evidence_object.get("source_path") != source_path
                    or evidence_object.get("source_line") != source_line
                    or evidence_object.get("visibility") != visibility
                    or evidence_object.get("function_id")
                    != f"{scope}::{str(row.get('module') or '')}::{str(row.get('function') or '')}"
                ):
                    raise UngroundedDepthFactError(
                        "W11: structured evidence does not match the persisted source fields"
                    )
            checkpoint_value = int(checkpoint_seq) if type(checkpoint_seq) is int else 0
            source_line_value = int(source_line) if type(source_line) is int else 0
            prepared = {
                "predicate_version": W11_PREDICATE_VERSION,
                "w_key": w_key,
                "module": str(row.get("module") or ""),
                "function": str(row.get("function") or ""),
                "status": "SOURCED",
                "evidence": str(row.get("evidence") or ""),
                "provenance": str(provenance),
                "source_generation": str(source_generation),
                "source_revision": str(source_revision),
                "scope": str(scope),
                "package_digest": package_digest,
                "checkpoint_seq": checkpoint_value,
                "source_path": source_path,
                "source_line": source_line_value,
                "visibility": visibility,
            }
            prepared["content_digest"] = compute_w11_row_content_digest(prepared)
            prepared["w11_id"] = compute_w11_row_id(prepared)
            if require_canonical_public_entry and prepared["w11_id"] in seen_ids:
                raise UngroundedDepthFactError(
                    f"W11: duplicate canonical row identity {prepared['w11_id']}"
                )
            seen_ids.add(prepared["w11_id"])
            prepared_rows.append(prepared)

        # All rows and evidence are validated before schema/data mutation.
        self._ensure_pkg160_depth_tables()
        self._exec("BEGIN TRANSACTION")
        try:
            for prepared in prepared_rows:
                self._exec(
                    """MERGE (w:W11PredicateNode {w11_id: $wid})
                       SET w.predicate_version = $ver, w.w_key = $key, w.module = $mod,
                           w.function = $fn, w.status = 'SOURCED', w.evidence = $ev,
                           w.provenance = $prov, w.source_generation = $gen,
                           w.source_revision = $rev, w.scope = $scope, w.imported_at = $ts,
                           w.content_digest = $dig, w.package_digest = $pkg,
                           w.checkpoint_seq = $cp, w.source_path = $path,
                           w.source_line = $line, w.visibility = $vis""",
                    {
                        "wid": prepared["w11_id"], "ver": prepared["predicate_version"],
                        "key": prepared["w_key"], "mod": prepared["module"],
                        "fn": prepared["function"], "ev": prepared["evidence"],
                        "prov": prepared["provenance"], "gen": prepared["source_generation"],
                        "rev": prepared["source_revision"], "scope": prepared["scope"],
                        "ts": imported_at, "dig": prepared["content_digest"],
                        "pkg": prepared["package_digest"], "cp": prepared["checkpoint_seq"],
                        "path": prepared["source_path"], "line": prepared["source_line"],
                        "vis": prepared["visibility"],
                    },
                )
            if status_u == "OPEN":
                status_id = "W11-STATUS-" + hashlib.sha256(
                    f"{W11_PREDICATE_VERSION}|{scope}|OPEN".encode("utf-8")
                ).hexdigest()[:20]
                self._exec(
                    """MERGE (w:W11PredicateNode {w11_id: $wid})
                       SET w.predicate_version = $ver, w.w_key = $key, w.status = 'OPEN',
                           w.evidence = $ev, w.scope = $scope, w.imported_at = $ts""",
                    {
                        "wid": status_id, "ver": W11_PREDICATE_VERSION,
                        "key": W11_STATUS_ROW_KEY,
                        "ev": str(open_reason or "fachliche Quelle fehlt"),
                        "scope": str(scope), "ts": imported_at,
                    },
                )
            self._exec("COMMIT")
        except BaseException:
            try:
                self._exec("ROLLBACK")
            except Exception as rollback_exc:
                raise RuntimeError("W11 transaction and rollback both failed") from rollback_exc
            raise
        written = len(prepared_rows)
        final_status = "SOURCED" if written else (status_u or "OPEN")
        return {
            "predicate_version": W11_PREDICATE_VERSION,
            "status": final_status,
            "rows_written": written,
            "row_ids": [row["w11_id"] for row in prepared_rows],
            "row_digests": [row["content_digest"] for row in prepared_rows],
            "transactional": True,
            "open_reason": str(open_reason or "") if final_status == "OPEN" else "",
            "provenance": str(provenance),
            "source_generation": str(source_generation),
            "source_revision": str(source_revision),
            "scope": str(scope),
        }

    def read_w11_predicate_state(self) -> Dict[str, Any]:
        """Reader for the separate versioned W11 predicate (never W1..W10)."""
        try:
            columns = self._table_columns("W11PredicateNode")
            selected = [
                "w11_id", "predicate_version", "w_key", "module", "function",
                "status", "evidence", "provenance", "source_generation",
                "source_revision", "scope", "imported_at", "content_digest",
            ]
            selected.extend(
                name for name in (
                    "package_digest", "checkpoint_seq", "source_path",
                    "source_line", "visibility",
                ) if name in columns
            )
            rows = self._exec(
                "MATCH (w:W11PredicateNode) RETURN "
                + ", ".join("w." + name for name in selected)
                + " ORDER BY w.w11_id"
            )
        except Exception as exc:
            if "does not exist" in str(exc).lower():
                return {"predicate_version": W11_PREDICATE_VERSION, "status": "MISSING", "rows": []}
            raise
        records = [
            {
                name: (
                    int(value) if name in {"checkpoint_seq", "source_line"} and value is not None
                    else ("" if value is None else str(value))
                )
                for name, value in zip(selected, r)
            }
            for r in rows
        ]
        for record in records:
            record.setdefault("package_digest", "")
            record.setdefault("checkpoint_seq", 0)
            record.setdefault("source_path", "")
            record.setdefault("source_line", 0)
            record.setdefault("visibility", "")
        status_rows = [r for r in records if r["w_key"] == W11_STATUS_ROW_KEY]
        sourced = [r for r in records if r["w_key"] != W11_STATUS_ROW_KEY]
        for record in sourced:
            record["computed_content_digest"] = compute_w11_row_content_digest(record)
            record["content_digest_valid"] = (
                bool(record.get("content_digest"))
                and record["computed_content_digest"] == record.get("content_digest")
            )
            record["computed_w11_id"] = compute_w11_row_id(record)
            record["w11_id_valid"] = record["computed_w11_id"] == record.get("w11_id")
        # PKG161-CODERABBIT: the ACTIVE status per scope is decided by the
        # NEWEST record of that scope (historical rows are retained but never
        # override a newer OPEN report).
        scopes: Dict[str, str] = {}
        open_reasons: Dict[str, str] = {}
        # Timestamps have second precision. An OPEN row wins a same-second tie.
        ordered = sorted(
            records,
            key=lambda r: (
                str(r.get("imported_at") or ""),
                1 if r["w_key"] == W11_STATUS_ROW_KEY else 0,
                str(r.get("w11_id") or ""),
            ),
        )
        for record in ordered:
            scope_key = record.get("scope") or ""
            if record["w_key"] == W11_STATUS_ROW_KEY:
                scopes[scope_key] = "OPEN"
                open_reasons[scope_key] = record.get("evidence") or ""
            else:
                scopes[scope_key] = "SOURCED"
        if any(v == "SOURCED" for v in scopes.values()):
            status = "SOURCED"
        elif scopes:
            status = "OPEN"
        else:
            status = "MISSING"
        open_scope = next((k for k, v in scopes.items() if v == "OPEN"), "")
        return {
            "predicate_version": W11_PREDICATE_VERSION,
            "status": status,
            "rows": sourced,
            "scope_status": dict(scopes),
            "open_reason": open_reasons.get(open_scope, ""),
        }

    def read_cpg_depth_state(self) -> Dict[str, Any]:
        """Reader-side Writer->Reader->Effect view of the PKG-160 depth contract.

        Honest counts (0 when a table/edge set does not exist yet), latest
        receipts with provenance/generation/revision/scope, upgrade-history and
        W11 status.  NEVER claims productive live counts as verified -- callers
        must bind receipts to source evidence themselves (E1/E2/E3 honesty).
        """
        def _count(query: str) -> int:
            try:
                rows = self._exec(query)
                return int(rows[0][0]) if rows else 0
            except Exception as exc:
                # PKG161-CODERABBIT: only PROVEN missing tables count as 0;
                # connection/query errors propagate instead of being reported
                # as empty tables.
                if "does not exist" in str(exc).lower():
                    return 0
                raise

        receipts: List[Dict[str, Any]] = []
        try:
            for row in self._exec(
                "MATCH (r:CPGDepthFactNode) RETURN r.receipt_id, r.fact_kind, "
                "r.facts_written, r.facts_rejected, r.provenance, r.source_generation, "
                "r.source_revision, r.scope ORDER BY r.receipt_id"
            ):
                receipts.append({
                    "receipt_id": str(row[0]), "fact_kind": str(row[1]),
                    "facts_written": int(row[2] or 0), "facts_rejected": int(row[3] or 0),
                    "provenance": str(row[4]), "source_generation": str(row[5]),
                    "source_revision": str(row[6]), "scope": str(row[7]),
                })
        except Exception:
            receipts = []
        upgrade_sample: List[Dict[str, Any]] = []
        try:
            for row in self._exec(
                "MATCH (a:ProgramNode)-[r:UPGRADED_FROM]->(b:ProgramNode) "
                "RETURN a.node_id, b.node_id, r.old_digest, r.new_digest, r.upgraded_at "
                "LIMIT 50"
            ):
                # Direction: a = NEW version, b = legacy/old version.
                upgrade_sample.append({
                    "new_node_id": str(row[0]), "legacy_node_id": str(row[1]),
                    "old_digest": str(row[2]), "new_digest": str(row[3]),
                    "upgraded_at": str(row[4]),
                })
        except Exception:
            upgrade_sample = []
        return {
            "counts": {
                "cpg_nodes": _count("MATCH (c:CpgNode) RETURN count(c)"),
                "ast_nodes": _count("MATCH (a:AstNode) RETURN count(a)"),
                "ast_child_edges": _count("MATCH ()-[r:AST_CHILD]->() RETURN count(r)"),
                "cfg_blocks": _count("MATCH (b:CfgBlock) RETURN count(b)"),
                "cfg_next_edges": _count("MATCH ()-[r:CFG_NEXT]->() RETURN count(r)"),
                "data_dep_edges": _count("MATCH ()-[r:DATA_DEP]->() RETURN count(r)"),
                "taint_flows": _count("MATCH (t:TaintFlow) RETURN count(t)"),
                "taint_source_edges": _count("MATCH ()-[r:TAINT_SOURCE_OF]->() RETURN count(r)"),
                "taint_sink_edges": _count("MATCH ()-[r:TAINT_SINKS_INTO]->() RETURN count(r)"),
                "taint_reaches_edges": _count("MATCH ()-[r:TAINT_REACHES]->() RETURN count(r)"),
                "upgraded_from_edges": _count("MATCH ()-[r:UPGRADED_FROM]->() RETURN count(r)"),
                "movy_function_nodes": _count("MATCH (f:MovyFunctionNode) RETURN count(f)"),
                "movy_calls_edges": _count("MATCH ()-[r:MovyCallsEdge]->() RETURN count(r)"),
                "sophia_episodes": _count("MATCH (e:SophiaEpisode) RETURN count(e)"),
                "cognee_feedback_nodes": _count("MATCH (c:CogneeFeedbackNode) RETURN count(c)"),
                "dual_graph_nodes": _count("MATCH (d:DualGraphNode) RETURN count(d)"),
                "domain_pattern_nodes": _count("MATCH (p:DomainPatternNode) RETURN count(p)"),
                "propertyspec_templates": _count("MATCH (p:PropertySpecTemplateNode) RETURN count(p)"),
                "calibration_pairs": _count("MATCH (c:CalibrationPairNode) RETURN count(c)"),
                "multi_defect_combo_nodes": _count("MATCH (m:MultiDefectComboNode) RETURN count(m)"),
                "verified_bounties": _count("MATCH (v:VerifiedBounty) RETURN count(v)"),
                "graphnosis_assertions": _count("MATCH (v:VerificationNode) RETURN count(v)"),
                "pattern_matches_cpg": _count("MATCH ()-[r:PATTERN_MATCHES_CPG]->() RETURN count(r)"),
                "causal_chain_edges": _count("MATCH ()-[r:CausalChainEdge]->() RETURN count(r)"),
            },
            "receipts": receipts,
            "upgrade_history_sample": upgrade_sample,
            "w11": self.read_w11_predicate_state(),
        }

    def read_cognitive_bridge_state(
        self,
        *,
        source_generation: str = "",
        source_revision: str = "",
        scope: str = "",
    ) -> Dict[str, Any]:
        """Read cognitive counts, generation/SHA binding and reader effect.

        Missing tables are honest measured zeros only when Ladybug reports that
        the table does not exist.  Every other query error propagates; a broken
        reader can therefore never be misreported as an empty productive graph.
        """
        specs = {
            "sophia_episodes": ("SophiaEpisode", "episode_id"),
            "cognee_feedback": ("CogneeFeedbackNode", "insight_id"),
            "dual_graph_nodes": ("DualGraphNode", "node_id"),
            "domain_patterns": ("DomainPatternNode", "pattern_id"),
            "propertyspec_templates": ("PropertySpecTemplateNode", "template_id"),
            "calibration_pairs": ("CalibrationPairNode", "calibration_id"),
            "multi_defect_combos": ("MultiDefectComboNode", "combo_id"),
            "verified_bounties": ("VerifiedBounty", "bounty_id"),
            "graphnosis_assertions": ("VerificationNode", "verification_id"),
        }

        def _rows(query: str, params: Optional[Dict[str, Any]] = None) -> List[List[Any]]:
            try:
                return self._exec(query, params or {})
            except Exception as exc:
                if "does not exist" in str(exc).lower():
                    return []
                raise

        def _count(query: str, params: Optional[Dict[str, Any]] = None) -> int:
            rows = _rows(query, params)
            return int(rows[0][0]) if rows else 0

        counts = {
            key: _count(f"MATCH (n:{label}) RETURN count(n)")
            for key, (label, _id_field) in specs.items()
        }
        counts["pattern_matches_cpg"] = _count(
            "MATCH ()-[r:PATTERN_MATCHES_CPG]->() RETURN count(r)"
        )
        generation_counts = {
            key: _count(
                f"MATCH (n:{label}) WHERE n.content_digest = $gen RETURN count(n)",
                {"gen": str(source_generation)},
            )
            for key, (label, _id_field) in specs.items()
        }
        generation_counts["pattern_matches_cpg"] = _count(
            "MATCH ()-[r:PATTERN_MATCHES_CPG]->() "
            "WHERE r.content_digest = $gen RETURN count(r)",
            {"gen": str(source_generation)},
        )
        revision_mismatches: Dict[str, int] = {}
        if source_revision:
            for key, (label, _id_field) in specs.items():
                revision_mismatches[key] = _count(
                    f"MATCH (n:{label}) WHERE n.content_digest = $gen "
                    "AND coalesce(n.source_revision, '') <> $rev RETURN count(n)",
                    {"gen": str(source_generation), "rev": str(source_revision)},
                )
        receipts: List[Dict[str, Any]] = []
        for row in _rows(
            "MATCH (r:StoreProvenanceNode) WHERE r.role = 'COGNITIVE_BRIDGE' "
            "AND r.source_generation = $gen AND r.revision = $rev AND r.scope = $scope "
            "RETURN r.store_key, r.source_generation, r.revision, r.scope, "
            "r.facts_written, r.facts_rejected, r.digest",
            {"gen": str(source_generation), "rev": str(source_revision), "scope": str(scope)},
        ):
            receipts.append({
                "receipt_id": str(row[0]), "receipt_table": "StoreProvenanceNode",
                "source_generation": str(row[1]), "source_revision": str(row[2]),
                "scope": str(row[3]), "facts_written": int(row[4] or 0),
                "facts_rejected": int(row[5] or 0), "digest": str(row[6]),
            })
        for row in _rows(
            "MATCH (r:CPGDepthFactNode) WHERE r.fact_kind = 'COGNITIVE_BRIDGE' "
            "AND r.source_generation = $gen AND r.source_revision = $rev AND r.scope = $scope "
            "RETURN r.receipt_id, r.source_generation, r.source_revision, r.scope, "
            "r.facts_written, r.facts_rejected, r.content_digest",
            {"gen": str(source_generation), "rev": str(source_revision), "scope": str(scope)},
        ):
            receipts.append({
                "receipt_id": str(row[0]), "receipt_table": "CPGDepthFactNode",
                "source_generation": str(row[1]), "source_revision": str(row[2]),
                "scope": str(row[3]), "facts_written": int(row[4] or 0),
                "facts_rejected": int(row[5] or 0), "digest": str(row[6]),
            })
        return {
            "counts": counts,
            "generation_counts": generation_counts,
            "revision_mismatches": revision_mismatches,
            "receipts": receipts,
            "effect": self.derive_knowledge_next_decision(
                source_generation=str(source_generation)
            ),
        }

    def verify_cognitive_bridge_readback(
        self,
        *,
        expected: Dict[str, int],
        source_generation: str,
        source_revision: str,
        scope: str,
        require_effect: bool,
    ) -> Dict[str, Any]:
        """Fail closed unless every selected fact and its receipt is readable."""
        state = self.read_cognitive_bridge_state(
            source_generation=source_generation,
            source_revision=source_revision,
            scope=scope,
        )
        mismatches = []
        for key, expected_count in sorted(expected.items()):
            actual = int(state["generation_counts"].get(key, 0))
            if actual != int(expected_count):
                mismatches.append({"fact": key, "expected": int(expected_count), "actual": actual})
        revision_errors = {
            key: value for key, value in state["revision_mismatches"].items() if value
        }
        effect = state["effect"]
        effect_ok = (
            effect.get("decision") == "REVIEW_DOMAIN_PATTERN"
            and bool(str(effect.get("target_id") or "").strip())
        ) if require_effect else True
        ok = not mismatches and not revision_errors and bool(state["receipts"]) and effect_ok
        return {
            "ok": ok,
            "status": "VERIFIED" if ok else "READBACK_MISMATCH",
            "mismatches": mismatches,
            "revision_mismatches": revision_errors,
            "receipt_verified": bool(state["receipts"]),
            "effect_verified": effect_ok,
            "reader": state,
        }

    def _l2_effect_snapshot(self) -> Dict[str, Any]:
        """Deterministic Writer/Reader effect queries over the migrated data."""
        distribution: Dict[str, int] = {}
        for w_predicate, count in self._exec(
            "MATCH (t:L2WTargetNode) RETURN t.w_predicate AS w, count(t) AS c ORDER BY w"
        ):
            distribution[str(w_predicate)] = int(count)
        coverage_exact: Dict[str, int] = {}
        coverage_prefix: Dict[str, int] = {}
        lowered = {str(key).lower(): val for key, val in distribution.items()}
        for w_key in CANONICAL_W1_TO_W10_KEYS:
            coverage_exact[w_key] = int(lowered.get(w_key.lower(), 0))
            coverage_prefix[w_key] = 0
        for w_predicate, count in distribution.items():
            upper = str(w_predicate).upper()
            for w_key in CANONICAL_W1_TO_W10_KEYS:
                if upper == w_key or upper.startswith(w_key + "_") or upper.startswith(w_key + ":"):
                    coverage_prefix[w_key] += int(count)
        l2_modules = {
            str(row[0])
            for row in self._exec("MATCH (t:L2WTargetNode) WHERE t.module <> '' RETURN DISTINCT t.module")
        }
        cpg_modules = {
            str(row[0])
            for row in self._exec("MATCH (c:CpgNode) WHERE c.module_id <> '' RETURN DISTINCT c.module_id")
        }
        linked_modules = sorted(l2_modules & cpg_modules)

        def _single_count(query: str) -> int:
            rows = self._exec(query)
            return int(rows[0][0]) if rows else 0

        return {
            "l2_targets_by_w_predicate": distribution,
            "l2_targets_total": sum(distribution.values()),
            "canonical_w_coverage_exact": coverage_exact,
            "canonical_w_coverage_prefix": coverage_prefix,
            "l2_modules_total": len(l2_modules),
            "l2_modules_with_cpg_nodes": len(linked_modules),
            "l2_cpg_linked_modules_sample": linked_modules[:25],
            "cpg_nodes_total": _single_count("MATCH (c:CpgNode) RETURN count(c)"),
            "ast_nodes_total": _single_count("MATCH (a:AstNode) RETURN count(a)"),
            "cfg_blocks_total": _single_count("MATCH (b:CfgBlock) RETURN count(b)"),
            "taint_flows_total": _single_count("MATCH (t:TaintFlow) RETURN count(t)"),
            "taint_source_edges": _single_count("MATCH ()-[r:TAINT_SOURCE_OF]->() RETURN count(r)"),
            "taint_sink_edges": _single_count("MATCH ()-[r:TAINT_SINKS_INTO]->() RETURN count(r)"),
        }

    def _upsert_l2_targets(
        self,
        candidates: List[Tuple[str, Dict[str, str]]],
        *,
        source_revision: str,
        migrated_at: str,
        batch_size: int,
        stats: Dict[str, Any],
        existing_keys: set[str],
    ) -> None:
        """Batch-merge L2 W-target rows keyed by stable canonical_finding_key.

        Deduplication happens twice: in memory across and within the read-only
        sources (first occurrence wins, duplicates are counted) and in the
        graph via MERGE on canonical_finding_key.  Existing rows are never
        overwritten: only still-empty display fields are filled.  CR3: a
        counted duplicate is no longer dropped whole -- its still-empty display
        fields fill the kept first record (same or other source; non-empty
        first values keep precedence), so no row can silently lose fields a
        duplicate carries exclusively.
        """
        if not candidates:
            return
        existing_identity_keys: Dict[Tuple[str, str, str], str] = {}
        if existing_keys:
            for stored_key, w_predicate, target, module in self._exec(
                "MATCH (n:L2WTargetNode) RETURN n.canonical_finding_key, "
                "n.w_predicate, n.target, n.module"
            ):
                if stored_key is None:
                    continue
                identity = _canonical_finding_identity(
                    w_predicate=str(w_predicate or ""),
                    target=str(target or ""),
                    module=str(module or ""),
                )
                existing_identity_keys.setdefault(identity, str(stored_key))
        unique: Dict[str, Dict[str, str]] = {}
        seen_by_source: Dict[str, set[str]] = {}
        for source_kind, row in candidates:
            stats["l2_rows_read"] += 1
            identity = _canonical_finding_identity(
                **{field: row.get(field, "") for field in L2_TARGET_KEY_FIELDS}
            )
            key, _algo = compute_canonical_finding_key(
                **{field: row.get(field, "") for field in L2_TARGET_KEY_FIELDS}
            )
            # Rows written by older builds may carry a blake3 digest.  Resolve
            # them by semantic identity so an optional-wheel change cannot
            # create a second row even when blake3 is no longer importable.
            key = existing_identity_keys.get(identity, key)
            seen = seen_by_source.setdefault(source_kind, set())
            if key in unique:
                # The first hit in source B counts as a cross-source duplicate
                # (an earlier source carried the key); marking the key as seen
                # right here keeps every following hit of the same source
                # correctly counted as an intra-source duplicate.
                if key in seen:
                    stats["l2_duplicates_within_source"] += 1
                else:
                    stats["l2_duplicates_cross_source"] += 1
                seen.add(key)
                # CR3 fix (data loss): fill the kept first record from this
                # duplicate BEFORE the continue.  Only still-empty display
                # fields take the later row's value; every non-empty value of
                # the kept record keeps precedence.  This runs for cross-source
                # and repeated same-source hits alike, so a later row (or a
                # repeated hit of the same source) can no longer silently lose
                # protocol/title/other fields it carries exclusively.
                kept = unique[key]
                for field in L2_ARROW_ROW_FIELDS:
                    if kept.get(field):
                        continue
                    value = str(row.get(field) or "").strip()
                    if value:
                        kept[field] = value
                        stats["l2_duplicates_fields_filled"] += 1
                continue
            seen.add(key)
            record = dict(row)
            record["canonical_finding_key"] = key
            record["source_kind"] = source_kind
            unique[key] = record
        stats["l2_unique_keys"] = len(unique)
        new_keys = [key for key in unique if key not in existing_keys]
        stats["l2_keys_new"] = len(new_keys)
        stats["l2_keys_existing"] = len(unique) - len(new_keys)
        payload = [
            {
                "ck": key,
                "target": record.get("target", ""),
                "module": record.get("module", ""),
                "protocol": record.get("protocol", ""),
                "defect_class": record.get("defect_class", ""),
                "w_predicate": record.get("w_predicate", ""),
                "pattern_id": record.get("pattern_id", ""),
                "category": record.get("category", ""),
                "title": record.get("title", ""),
                "relation_hint": record.get("relation_hint", ""),
                "source_kind": record.get("source_kind", ""),
                "source_revision": source_revision,
                "migrated_at": migrated_at,
            }
            for key, record in unique.items()
        ]
        query = (
            "UNWIND $rows AS row "
            "MERGE (n:L2WTargetNode {canonical_finding_key: row.ck}) "
            "ON CREATE SET n.target = row.target, n.module = row.module, "
            "n.protocol = row.protocol, n.defect_class = row.defect_class, "
            "n.w_predicate = row.w_predicate, n.pattern_id = row.pattern_id, "
            "n.category = row.category, n.title = row.title, "
            "n.relation_hint = row.relation_hint, n.source_kind = row.source_kind, "
            "n.source_revision = row.source_revision, n.migrated_at = row.migrated_at "
            "ON MATCH SET "
            "n.target = CASE WHEN n.target IS NULL OR n.target = '' THEN row.target ELSE n.target END, "
            "n.module = CASE WHEN n.module IS NULL OR n.module = '' THEN row.module ELSE n.module END, "
            "n.protocol = CASE WHEN n.protocol IS NULL OR n.protocol = '' THEN row.protocol ELSE n.protocol END, "
            "n.defect_class = CASE WHEN n.defect_class IS NULL OR n.defect_class = '' THEN row.defect_class ELSE n.defect_class END, "
            "n.w_predicate = CASE WHEN n.w_predicate IS NULL OR n.w_predicate = '' THEN row.w_predicate ELSE n.w_predicate END, "
            "n.pattern_id = CASE WHEN n.pattern_id IS NULL OR n.pattern_id = '' THEN row.pattern_id ELSE n.pattern_id END, "
            "n.category = CASE WHEN n.category IS NULL OR n.category = '' THEN row.category ELSE n.category END, "
            "n.title = CASE WHEN n.title IS NULL OR n.title = '' THEN row.title ELSE n.title END, "
            "n.relation_hint = CASE WHEN n.relation_hint IS NULL OR n.relation_hint = '' THEN row.relation_hint ELSE n.relation_hint END, "
            "n.migrated_at = CASE WHEN n.migrated_at IS NULL OR n.migrated_at = '' THEN row.migrated_at ELSE n.migrated_at END"
        )
        step = max(1, int(batch_size))
        for offset in range(0, len(payload), step):
            self._exec(query, {"rows": payload[offset : offset + step]})

    def _upsert_cpg_export_records(
        self,
        merged_records: Dict[str, Dict[str, Any]],
        *,
        migrated_at: str,
        content_digest: str,
        batch_size: int,
        stats: Dict[str, Any],
        bundle_only_ids: Optional[set[str]] = None,
    ) -> None:
        """Batch-merge historical CpgNode records additively.

        Bool/numeric enrichment fields (is_entry, first_affected, first_fixed,
        is_stale) and real vectors are only written when the node is created;
        on match only still-empty string fields and the cpg_id/node_id +
        protocol/protocol_name mirrors are touched, so no enrichment is ever
        overwritten by defaults.  Historical embeddings fill existing
        all-zero placeholder vectors.

        bundle_only_ids lists cpg_ids that come exclusively from the AST/CFG/CPG
        bundle: their new/existing accounting stays inside the bundle ingest
        stats, so cpg_nodes_new/cpg_nodes_existing keep counting the
        export-side records only.
        """
        if not merged_records:
            return
        existing_ids = self._existing_keys("CpgNode", "cpg_id")
        stored_legacy: Dict[str, Any] = {}
        existing_id_list = sorted(existing_ids.intersection(merged_records))
        chunk = 5000
        for offset in range(0, len(existing_id_list), chunk):
            for cpg_id, legacy_json in self._exec(
                "MATCH (c:CpgNode) WHERE c.cpg_id IN $ids RETURN c.cpg_id, c.legacy_export_json",
                {"ids": existing_id_list[offset : offset + chunk]},
            ):
                stored_legacy[str(cpg_id)] = legacy_json
        payload: List[Dict[str, Any]] = []
        for cpg_id, record in merged_records.items():
            payload.append(
                {
                    "cpg_id": cpg_id,
                    "protocol": str(record.get("protocol") or ""),
                    "module_id": str(record.get("module_id") or ""),
                    "function_name": str(record.get("function_name") or ""),
                    "defect_tags": str(record.get("defect_tags") or ""),
                    "cpg_vec_64": _normalize_vec(record.get("cpg_vec_64"), LADYBUG_VECTOR_DIM_CPG),
                    "content_digest": str(record.get("content_digest") or content_digest),
                    "node_type": str(record.get("node_type") or ""),
                    "is_entry": _coerce_bool_honest(record.get("is_entry")),
                    "first_affected": 0 if record.get("first_affected") is None else int(record["first_affected"]),
                    "first_fixed": -1 if record.get("first_fixed") is None else int(record["first_fixed"]),
                    "is_stale": False if record.get("is_stale") is None else _coerce_bool_honest(record["is_stale"]),
                    "legacy_export_json": _provenance_json(
                        stored_legacy.get(cpg_id),
                        record.get("legacy_sources"),
                        record.get("legacy_export_json"),
                    ),
                    "migrated_at": migrated_at,
                }
            )
        bundle_only_ids = bundle_only_ids or set()
        stats["cpg_nodes_new"] += sum(
            1
            for item in payload
            if item["cpg_id"] not in existing_ids and item["cpg_id"] not in bundle_only_ids
        )
        stats["cpg_nodes_existing"] += sum(
            1
            for item in payload
            if item["cpg_id"] in existing_ids and item["cpg_id"] not in bundle_only_ids
        )
        query = (
            "UNWIND $rows AS row "
            "MERGE (c:CpgNode {cpg_id: row.cpg_id}) "
            "ON CREATE SET c.protocol = row.protocol, c.module_id = row.module_id, "
            "c.function_name = row.function_name, c.defect_tags = row.defect_tags, "
            "c.cpg_vec_64 = row.cpg_vec_64, c.content_digest = row.content_digest, "
            "c.first_affected = row.first_affected, c.first_fixed = row.first_fixed, c.is_stale = row.is_stale, "
            "c.node_id = row.cpg_id, c.protocol_name = row.protocol, "
            "c.node_type = row.node_type, c.is_entry = row.is_entry, "
            "c.legacy_export_json = row.legacy_export_json, c.migrated_at = row.migrated_at "
            "ON MATCH SET c.node_id = row.cpg_id, "
            "c.protocol = CASE WHEN c.protocol IS NULL OR c.protocol = '' THEN row.protocol ELSE c.protocol END, "
            "c.protocol_name = CASE WHEN c.protocol_name IS NULL OR c.protocol_name = '' THEN row.protocol ELSE c.protocol_name END, "
            "c.module_id = CASE WHEN c.module_id IS NULL OR c.module_id = '' THEN row.module_id ELSE c.module_id END, "
            "c.function_name = CASE WHEN c.function_name IS NULL OR c.function_name = '' THEN row.function_name ELSE c.function_name END, "
            "c.node_type = CASE WHEN c.node_type IS NULL OR c.node_type = '' THEN row.node_type ELSE c.node_type END, "
            "c.defect_tags = CASE WHEN c.defect_tags IS NULL OR c.defect_tags = '' THEN row.defect_tags ELSE c.defect_tags END, "
            "c.content_digest = CASE WHEN c.content_digest IS NULL OR c.content_digest = '' THEN row.content_digest ELSE c.content_digest END, "
            "c.legacy_export_json = row.legacy_export_json, "
            "c.migrated_at = CASE WHEN c.migrated_at IS NULL OR c.migrated_at = '' THEN row.migrated_at ELSE c.migrated_at END"
        )
        step = max(1, int(batch_size))
        for offset in range(0, len(payload), step):
            self._exec(query, {"rows": payload[offset : offset + step]})
        incoming_vecs = {item["cpg_id"]: item["cpg_vec_64"] for item in payload}
        fill_candidates = [
            cpg_id
            for cpg_id, vec in incoming_vecs.items()
            if cpg_id in existing_ids and any(float(x) for x in vec)
        ]
        for offset in range(0, len(fill_candidates), chunk):
            for cpg_id, stored_vec in self._exec(
                "MATCH (c:CpgNode) WHERE c.cpg_id IN $ids RETURN c.cpg_id, c.cpg_vec_64",
                {"ids": fill_candidates[offset : offset + chunk]},
            ):
                if any(float(x) for x in (stored_vec or [])):
                    continue
                self._exec(
                    "MATCH (c:CpgNode {cpg_id: $cid}) SET c.cpg_vec_64 = $vec",
                    {"cid": str(cpg_id), "vec": incoming_vecs[str(cpg_id)]},
                )
                stats["cpg_placeholder_vectors_filled"] += 1

    def _link_cpg_export_edges(self, edges: List[Dict[str, Any]], stats: Dict[str, Any]) -> None:
        """Link historical CPG edges (CALLS/ACQUIRES) without inventing endpoints."""
        supported = {
            "CALLS": "CPG_CALLS",
            "CPG_CALLS": "CPG_CALLS",
            "ACQUIRES": "CPG_ACQUIRES",
            "CPG_ACQUIRES": "CPG_ACQUIRES",
        }
        for edge in edges:
            stats["cpg_edges_read"] += 1
            src = str(edge.get("source_node_id") or edge.get("src") or edge.get("from") or "").strip()
            dst = str(edge.get("target_node_id") or edge.get("dst") or edge.get("to") or "").strip()
            rel_type = str(edge.get("edge_type") or edge.get("rel_type") or edge.get("rel") or edge.get("type") or "").strip().upper()
            rel = supported.get(rel_type)
            if rel is None:
                stats["cpg_edges_skipped_unsupported"] += 1
                continue
            if not src or not dst:
                stats["cpg_edges_skipped_missing_endpoint"] += 1
                continue
            found = self._exec(
                "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) RETURN count(*)",
                {"src": src, "dst": dst},
            )
            if not found or int(found[0][0]) < 1:
                stats["cpg_edges_skipped_missing_endpoint"] += 1
                continue
            if rel == "CPG_CALLS":
                variable_name = str(
                    edge.get("variable_name") or edge.get("call_site") or edge.get("call_kind") or ""
                )
                rel_signature = ":CPG_CALLS {variable_name: $vn}" if variable_name else ":CPG_CALLS"
                params = {"src": src, "dst": dst}
                if variable_name:
                    params["vn"] = variable_name
                self._exec(
                    "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                    f"MERGE (a)-[r{rel_signature}]->(b)",
                    params,
                )
            else:
                self._exec(
                    "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                    "MERGE (a)-[r:CPG_ACQUIRES]->(b)",
                    {"src": src, "dst": dst},
                )
            stats["cpg_edges_linked"] += 1

    def _upsert_taint_flows_export(
        self,
        records: List[Dict[str, Any]],
        *,
        migrated_at: str,
        content_digest: str,
        stats: Dict[str, Any],
    ) -> None:
        """Additively upsert historical taint flow NODES (no endpoint edges).

        Endpoint edges are linked separately by _link_taint_export_edges once
        every node source (exports, projection arrow, AST/CFG/CPG bundle) has
        been written, so TaintFlow nodes exist before the bundle links its
        edges and every endpoint comes from whichever source carried it.
        """
        stored_legacy: Dict[str, Any] = {}
        flow_ids = sorted(
            {
                str(record.get("flow_id") or record.get("id") or "").strip()
                for record in records
                if str(record.get("flow_id") or record.get("id") or "").strip()
            }
        )
        for offset in range(0, len(flow_ids), 5000):
            for flow_id, legacy_json in self._exec(
                "MATCH (t:TaintFlow) WHERE t.flow_id IN $ids RETURN t.flow_id, t.legacy_export_json",
                {"ids": flow_ids[offset : offset + 5000]},
            ):
                stored_legacy[str(flow_id)] = legacy_json
        for record in records:
            flow_id = str(record.get("flow_id") or record.get("id") or "").strip()
            if not flow_id:
                stats["taint_flows_skipped_no_id"] += 1
                continue
            stats["taint_flows_read"] += 1
            record_content_digest = str(record.get("content_digest") or "").strip()
            flow: Dict[str, Any] = {
                "flow_id": flow_id,
                "content_digest": record_content_digest or str(content_digest or "").strip(),
            }
            for src_key, dst_key in (
                ("defect_class", "defect_class"),
                ("severity", "severity"),
                ("source", "source"),
                ("source_expr", "source"),
                ("sink", "sink"),
                ("sink_expr", "sink"),
                ("taint_kind", "taint_kind"),
                ("taint_channel", "taint_kind"),
            ):
                value = str(record.get(src_key) or "").strip()
                if value and dst_key not in flow:
                    flow[dst_key] = value
            # CR2: the export upsert is historical-migration context -- purely
            # additive enrichment, never a content refresh.
            self.upsert_taint_flow(flow, _historical_migration=True)
            # Keep the same provenance-array contract as CpgNode: readers can
            # inspect the original export fields without a second JSON decode.
            legacy_json = _provenance_json(stored_legacy.get(flow_id), record)
            stored_legacy[flow_id] = legacy_json
            self._exec(
                "MATCH (t:TaintFlow {flow_id: $fid}) "
                "SET t.legacy_export_json = $lj, "
                "t.migrated_at = CASE WHEN t.migrated_at IS NULL OR t.migrated_at = '' THEN $ma ELSE t.migrated_at END",
                {"fid": flow_id, "lj": legacy_json, "ma": migrated_at},
            )

    def _link_taint_export_edges(self, records: List[Dict[str, Any]], *, stats: Dict[str, Any]) -> None:
        """Link historical taint endpoint edges after every node source exists.

        Runs after the export/projection node upsert, the bundle ingest and the
        JSON export edge linking, so a TAINT_SOURCE_OF/TAINT_SINKS_INTO edge
        never fails just because its endpoint still lived in a source that had
        not been written yet.  Missing endpoints are counted, never invented.
        """
        for record in records:
            flow_id = str(record.get("flow_id") or record.get("id") or "").strip()
            if not flow_id:
                # Already counted as taint_flows_skipped_no_id by the node phase.
                continue
            src_cpg = str(record.get("source_node_id") or record.get("source_cpg_id") or "").strip()
            sink_cpg = str(record.get("sink_node_id") or record.get("sink_cpg_id") or "").strip()
            if not src_cpg or not sink_cpg:
                stats["taint_edges_skipped_missing_endpoint"] += 1
                continue
            found = self._exec(
                "MATCH (s:CpgNode {cpg_id: $s}), (k:CpgNode {cpg_id: $k}), (t:TaintFlow {flow_id: $f}) RETURN count(*)",
                {"s": src_cpg, "k": sink_cpg, "f": flow_id},
            )
            if not found or int(found[0][0]) < 1:
                stats["taint_edges_skipped_missing_endpoint"] += 1
                continue
            self._exec(
                "MATCH (s:CpgNode {cpg_id: $s}), (t:TaintFlow {flow_id: $f}) MERGE (s)-[:TAINT_SOURCE_OF]->(t)",
                {"s": src_cpg, "f": flow_id},
            )
            self._exec(
                "MATCH (t:TaintFlow {flow_id: $f}), (k:CpgNode {cpg_id: $k}) MERGE (t)-[:TAINT_SINKS_INTO]->(k)",
                {"f": flow_id, "k": sink_cpg},
            )
            stats["taint_edges_linked"] += 1

    def migrate_kuzu_l2_w1_w10_snapshot(
        self,
        snapshot_root: Optional[Path | str] = None,
        *,
        source_revision: str = "",
        l2_rows: Optional[Iterable[Dict[str, Any]]] = None,
        l2_arrow_path: Optional[Path | str] = None,
        index_json_path: Optional[Path | str] = None,
        summary_json_path: Optional[Path | str] = None,
        cpg_projection_arrow_path: Optional[Path | str] = None,
        cpg_nodes: Optional[Any] = None,
        cpg_edges: Optional[Any] = None,
        cpg_taint_flows: Optional[Any] = None,
        cpg_bundle: Optional[Dict[str, Any]] = None,
        batch_size: int = 20000,
        receipt_path: Optional[Path | str] = None,
    ) -> Dict[str, Any]:
        """Additively and idempotently migrate the historical Kuzu CFG/L2/W1-W10 data.

        Sources (all read-only, all optional, at least one required):

        * kuzu_l2_w1_w10.arrow (seamless fallback: lbug_l2_w1_w10.arrow) under
          snapshot_root or an explicit l2_arrow_path -- the historical
          Zero-JSON L2 W1..W10 target rows (9 canonical string columns),
        * kuzu_l2_w1_w10_index.json and kuzu_l2_summary.json under
          snapshot_root -- every by_target hint becomes an additional W-target
          row; the historical kuzu node/edge counts, w1_w10_counts and
          corpus_sha256 are preserved verbatim in the receipt,
        * kuzu_cpg_projection.arrow -- the historical CPG nodes including their
          FLOAT[64] embeddings (vectors are applied on node creation and fill
          all-zero placeholder vectors; real vectors are never overwritten),
        * cpg_nodes / cpg_edges / cpg_taint_flows -- historical
          BigQuery/Neo4j/Kuzu-DB JSON export records (lists, id-keyed maps or
          paths to JSON files).  The complete original records are preserved
          in CpgNode.legacy_export_json / TaintFlow.legacy_export_json;
          endpoint-missing edges and flows are counted, never invented,
        * cpg_bundle -- a canonical _extract_ast_cfg_cpg_bundle dict
          (AST/CFG/CPG parity forms), ingested through ingest_movy_repo_graph
          so AST_CHILD/CFG_NEXT/DATA_DEP/CPG_CALLS/CPG_ACQUIRES/TAINT edges
          keep their proven PKG-145 semantics,
        * l2_rows -- inline W-target rows (programmatic use).

        Deduplication and enrichment preservation:

        * L2 W-targets are merged on canonical_finding_key (stable SHA-256,
          identity = (w_predicate, target, module)).  Historical blake3 keys
          are recognized through their stored semantic identity.  Duplicates
          within and across sources are counted and field-merged: the kept
          first record keeps every non-empty value and takes still-empty
          display fields from later duplicate rows (same or other source);
          existing rows are never overwritten -- only still-empty display
          fields are filled.
        * CpgNode/TaintFlow merges never overwrite Bool/numeric enrichment
          fields (is_entry, first_affected, first_fixed, is_stale), real
          vectors, non-empty defect_tags or content_digest generation
          bindings; empty fields are filled additively.  Their provenance
          arrays are merged and canonically deduplicated across migrations.

        The returned receipt (also persisted in MigrationReceiptNode and, with
        receipt_path, atomically published as JSON) records the per-source
        SHA-256 provenance, before/after node+edge counts, the migrated L2
        corpus digest and deterministic effect queries; a fresh read-only
        connection verifies it via read_migration_receipt
        (Writer -> Reader -> Effect).  Every successful write advances
        receipt_seq monotonically (the content-bound receipt_id may stay
        identical), so the default read_migration_receipt always resolves the
        last written state.  Batching keeps >100k-node snapshots practical
        (batch_size rows per UNWIND MERGE).
        """
        if self.read_only:
            raise RuntimeError("migrate_kuzu_l2_w1_w10_snapshot requires the active single writer")
        root = Path(snapshot_root) if snapshot_root is not None else None

        def _resolve(*candidates: Optional[Path | str]) -> Optional[Path]:
            for candidate in candidates:
                if candidate is None:
                    continue
                path = Path(candidate)
                if path.is_file():
                    return path
            return None

        arrow_path = _resolve(
            l2_arrow_path,
            None if root is None else root / L2_MIGRATION_ARROW_CANDIDATES[0],
            None if root is None else root / L2_MIGRATION_ARROW_CANDIDATES[1],
        )
        index_path = _resolve(index_json_path, None if root is None else root / "kuzu_l2_w1_w10_index.json")
        summary_path = _resolve(summary_json_path, None if root is None else root / "kuzu_l2_summary.json")
        projection_path = _resolve(cpg_projection_arrow_path, None if root is None else root / "kuzu_cpg_projection.arrow")

        def _file_meta(path: Path, kind: str, rows: int, raw: bytes) -> Dict[str, Any]:
            # CR3 fix (provenance): the digest is computed from the very bytes
            # that were imported.  _file_meta never re-reads the publisher's
            # file, so an atomic replacement between two reads can no longer
            # bind the receipt to bytes that were never imported.
            digest = hashlib.sha256(raw).hexdigest()
            return {
                "kind": kind,
                "path": str(path),
                "bytes": len(raw),
                "sha256": digest,
                "content_sha256": digest,
                "rows": int(rows),
            }

        sources_meta: Dict[str, Any] = {}
        source_summary: Dict[str, Any] = {}
        l2_candidates: List[Tuple[str, Dict[str, str]]] = []
        cpg_records: List[Tuple[str, Dict[str, Any]]] = []
        edge_records: List[Dict[str, Any]] = []
        taint_records: List[Dict[str, Any]] = []

        if arrow_path is not None:
            # CR3 fix (provenance): ONE single immutable byte read feeds both
            # the imported rows and the content digest.
            arrow_raw = arrow_path.read_bytes()
            arrow_rows = _read_arrow_ipc_rows(arrow_raw)
            for row in arrow_rows:
                l2_candidates.append(("kuzu_l2_w1_w10_arrow", _normalize_l2_target_row(row)))
            sources_meta["l2_arrow"] = _file_meta(arrow_path, "arrow_ipc", len(arrow_rows), arrow_raw)

        if index_path is not None:
            # CR3 fix (provenance): ONE single immutable byte read feeds both
            # the imported rows and the content digest.
            index_raw = index_path.read_bytes()
            index_obj = _load_json_any(index_raw)
            index_rows, index_stats = _l2_rows_from_index(index_obj)
            for row in index_rows:
                l2_candidates.append(("kuzu_l2_w1_w10_index", row))
            for key, value in index_stats.items():
                if value is not None and key not in source_summary:
                    source_summary[key] = value
            sources_meta["l2_index_json"] = _file_meta(
                index_path, "kuzu_l2_w1_w10_index_json", len(index_rows), index_raw
            )

        if summary_path is not None:
            # CR3 fix (provenance): ONE single immutable byte read feeds both
            # the imported summary and the content digest.
            summary_raw = summary_path.read_bytes()
            summary_obj = _load_json_any(summary_raw)
            if isinstance(summary_obj, dict):
                counts_block = summary_obj.get("counts") if isinstance(summary_obj.get("counts"), dict) else {}
                by_table = counts_block.get("by_table") if isinstance(counts_block.get("by_table"), dict) else {}
                for key, value in (
                    (
                        "kuzu_nodes",
                        summary_obj.get("kuzu_nodes") if summary_obj.get("kuzu_nodes") is not None else counts_block.get("nodes"),
                    ),
                    (
                        "kuzu_edges",
                        summary_obj.get("kuzu_edges") if summary_obj.get("kuzu_edges") is not None else counts_block.get("edges"),
                    ),
                    ("w1_w10_counts", summary_obj.get("w1_w10_counts")),
                    ("corpus_sha256", summary_obj.get("corpus_sha256")),
                    ("kuzu_table_counts", by_table if by_table else None),
                ):
                    if value is not None and key not in source_summary:
                        source_summary[key] = value
            sources_meta["l2_summary_json"] = _file_meta(summary_path, "kuzu_l2_summary_json", 0, summary_raw)

        if projection_path is not None:
            # CR3 fix (provenance): ONE single immutable byte read feeds both
            # the imported projection rows and the content digest.
            projection_raw = projection_path.read_bytes()
            projection_rows = _read_arrow_ipc_rows(projection_raw)
            applied = 0
            for row in projection_rows:
                record = _cpg_record_from_projection_row(row)
                if record["cpg_id"]:
                    cpg_records.append(("kuzu_cpg_projection_arrow", record))
                    applied += 1
            sources_meta["cpg_projection_arrow"] = _file_meta(
                projection_path, "arrow_ipc", applied, projection_raw
            )

        if cpg_nodes is not None:
            cpg_nodes_payload = _load_json_any(cpg_nodes)
            node_records = _records_from_any(cpg_nodes_payload, "node_id")
            applied = 0
            skipped_no_id = 0
            for record in node_records:
                canonical = _cpg_record_from_json_export(record)
                if canonical["cpg_id"]:
                    cpg_records.append(("json_export", canonical))
                    applied += 1
                else:
                    skipped_no_id += 1
            sources_meta["cpg_nodes"] = {
                "kind": "json_export",
                "rows": applied,
                "content_sha256": _digest_canonical(cpg_nodes_payload, "sha256")[0],
            }
        else:
            skipped_no_id = 0

        if cpg_edges is not None:
            cpg_edges_payload = _load_json_any(cpg_edges)
            edge_records = _records_from_any(cpg_edges_payload, "edge_id")
            sources_meta["cpg_edges"] = {
                "kind": "json_export",
                "rows": len(edge_records),
                "content_sha256": _digest_canonical(cpg_edges_payload, "sha256")[0],
            }

        if cpg_taint_flows is not None:
            cpg_taint_payload = _load_json_any(cpg_taint_flows)
            taint_records = _records_from_any(cpg_taint_payload, "flow_id")
            sources_meta["cpg_taint_flows"] = {
                "kind": "json_export",
                "rows": len(taint_records),
                "content_sha256": _digest_canonical(cpg_taint_payload, "sha256")[0],
            }

        inline_rows = list(l2_rows) if l2_rows is not None else []
        if inline_rows:
            normalized_inline = [_normalize_l2_target_row(row) for row in inline_rows]
            for row in normalized_inline:
                l2_candidates.append(("inline_l2_rows", row))
            sources_meta["inline_l2_rows"] = {
                "kind": "inline",
                "rows": len(inline_rows),
                "content_sha256": _digest_canonical(normalized_inline, "sha256")[0],
            }

        if cpg_bundle:
            bundle_count = sum(len(v) for v in cpg_bundle.values() if isinstance(v, (list, dict)))
            sources_meta["cpg_bundle"] = {
                "kind": "ast_cfg_cpg_bundle",
                "rows": bundle_count,
                "content_sha256": _digest_canonical(cpg_bundle, "sha256")[0],
            }

        if not l2_candidates and not cpg_records and not edge_records and not taint_records and not cpg_bundle:
            return {
                "status": "NO_SOURCES",
                "source_revision": str(source_revision or ""),
                "sources": sources_meta,
            }

        # PKG-148 schema isolation: the L2/migration tables are created only
        # here, inside the migration context that actually writes them --
        # never by a plain CPG writer on the dedicated store.
        self._ensure_l2_migration_tables()
        migrated_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        effective_revision = str(source_revision or "").strip()
        before_counts = self._migration_counts()
        bundle_stats: Optional[Dict[str, Any]] = None
        if cpg_bundle and not effective_revision:
            effective_revision = _digest_canonical(cpg_bundle)[0]

        stats: Dict[str, Any] = {
            "l2_rows_read": 0,
            "l2_duplicates_within_source": 0,
            "l2_duplicates_cross_source": 0,
            "l2_duplicates_fields_filled": 0,
            "l2_unique_keys": 0,
            "l2_keys_new": 0,
            "l2_keys_existing": 0,
            "cpg_export_records_read": 0,
            "cpg_export_records_skipped_no_id": skipped_no_id,
            "cpg_bundle_records_read": 0,
            "cpg_bundle_records_merged": 0,
            "cpg_nodes_new": 0,
            "cpg_nodes_existing": 0,
            "cpg_placeholder_vectors_filled": 0,
            "cpg_edges_read": 0,
            "cpg_edges_linked": 0,
            "cpg_edges_skipped_missing_endpoint": 0,
            "cpg_edges_skipped_unsupported": 0,
            "taint_flows_read": 0,
            "taint_flows_skipped_no_id": 0,
            "taint_flows_new": 0,
            "taint_flows_existing": 0,
            "taint_edges_linked": 0,
            "taint_edges_skipped_missing_endpoint": 0,
            "source_revision": effective_revision,
            "sources_used": sorted(sources_meta.keys()),
        }
        existing_l2_keys = self._existing_keys("L2WTargetNode", "canonical_finding_key")
        self._upsert_l2_targets(
            l2_candidates,
            source_revision=effective_revision,
            migrated_at=migrated_at,
            batch_size=batch_size,
            stats=stats,
            existing_keys=existing_l2_keys,
        )
        merged_cpg: Dict[str, Dict[str, Any]] = {}
        for source_kind, record in cpg_records:
            cpg_id = record["cpg_id"]
            stats["cpg_export_records_read"] += 1
            prior = merged_cpg.get(cpg_id)
            if prior is None:
                merged_cpg[cpg_id] = record
            else:
                merged_cpg[cpg_id] = _merge_cpg_records(prior, record)
        # CR fix: Arrow/projection/JSON-export records AND the bundle's CPG
        # records are merged into ONE combined record per cpg_id BEFORE any
        # upsert, so missing-vs-explicit values (is_entry, first_affected /
        # first_fixed, is_stale), zero vs real vectors and the merged
        # provenance are decided once -- instead of sequential upserts where
        # an earlier source's defaults block a later source's real values.
        bundle_cpg_ids: set[str] = set()
        if cpg_bundle:
            for bundle_raw in _records_from_any(cpg_bundle.get("cpg_nodes"), "node_id"):
                bundle_record = _cpg_record_from_json_export(bundle_raw)
                if not bundle_record["cpg_id"]:
                    continue
                stats["cpg_bundle_records_read"] += 1
                bundle_cpg_ids.add(bundle_record["cpg_id"])
                prior = merged_cpg.get(bundle_record["cpg_id"])
                if prior is None:
                    merged_cpg[bundle_record["cpg_id"]] = bundle_record
                else:
                    merged_cpg[bundle_record["cpg_id"]] = _merge_cpg_records(prior, bundle_record)
                    stats["cpg_bundle_records_merged"] += 1
        # Records that come ONLY from the bundle keep their new/existing
        # accounting inside the bundle ingest; ids carried by both an export
        # source and the bundle count as export-side records.
        bundle_only_ids = bundle_cpg_ids - {record["cpg_id"] for _, record in cpg_records}
        if merged_cpg:
            self._upsert_cpg_export_records(
                merged_cpg,
                migrated_at=migrated_at,
                content_digest=effective_revision,
                batch_size=batch_size,
                stats=stats,
                bundle_only_ids=bundle_only_ids,
            )
        # CR fix (order): TaintFlow NODES from the JSON export sources are
        # written BEFORE the bundle ingest links its edges, and the export
        # endpoint edges are linked only AFTER the bundle ingest -- endpoints
        # from all sources (exports, projection, bundle) exist before any
        # edge phase runs, in either direction.
        if taint_records:
            existing_flow_ids = self._existing_keys("TaintFlow", "flow_id")
            def _flow_id_of(rec: Dict[str, Any]) -> str:
                return str(rec.get("flow_id") or rec.get("id") or "").strip()
            stats["taint_flows_new"] = sum(
                1 for rec in taint_records if _flow_id_of(rec) and _flow_id_of(rec) not in existing_flow_ids
            )
            stats["taint_flows_existing"] = sum(
                1 for rec in taint_records if _flow_id_of(rec) and _flow_id_of(rec) in existing_flow_ids
            )
            self._upsert_taint_flows_export(
                taint_records,
                migrated_at=migrated_at,
                content_digest=effective_revision,
                stats=stats,
            )
        if cpg_bundle:
            # CR2 fix (bundle ingest): the bundle's ORIGINAL cpg_nodes must not
            # reach upsert_cpg_node a second time.  Every bundle cpg record was
            # already normalized, merged with the other historical sources and
            # written by _upsert_cpg_export_records, so the bundle ingest
            # receives exactly those normalized merged records (its
            # cpg_nodes_ingested accounting keeps counting them) while the
            # AST/CFG/taint nodes and every edge phase continue unchanged.
            bundle_cpg_records = {
                cpg_id: merged_cpg[cpg_id]
                for cpg_id in sorted(bundle_cpg_ids)
                if cpg_id in merged_cpg
            }
            bundle_stats = self.ingest_movy_repo_graph(
                source_generation=effective_revision,
                cpg_nodes=bundle_cpg_records,
                ast_nodes=cpg_bundle.get("ast_nodes"),
                cfg_blocks=cpg_bundle.get("cfg_blocks"),
                taint_flows=cpg_bundle.get("taint_flows"),
                ast_child_edges=cpg_bundle.get("ast_child_edges"),
                cfg_next_edges=cpg_bundle.get("cfg_next_edges"),
                data_dep_edges=cpg_bundle.get("data_dep_edges"),
                calls_cpg_edges=cpg_bundle.get("calls_cpg_edges") or cpg_bundle.get("cpg_calls_edges"),
                acquires_edges=cpg_bundle.get("acquires_edges") or cpg_bundle.get("cpg_acquires_edges"),
                taint_reaches_edges=cpg_bundle.get("taint_reaches_edges"),
                _historical_migration=True,
            )
        if edge_records:
            self._link_cpg_export_edges(edge_records, stats)
        if taint_records:
            self._link_taint_export_edges(taint_records, stats=stats)
        after_counts = self._migration_counts()
        corpus_digest, digest_algo, l2_total = self._l2_corpus_digest()
        effect = self._l2_effect_snapshot()
        receipt_prior_count = self.count_summary().get("node:MigrationReceiptNode", 0)
        receipt_core: Dict[str, Any] = {
            "migration_kind": L2_MIGRATION_KIND,
            "source_revision": effective_revision,
            "digest_algorithm": digest_algo,
            "key_fields": list(L2_TARGET_KEY_FIELDS),
            "sources": sources_meta,
            "source_summary": source_summary,
            "stats": stats,
            "bundle_ingest_stats": bundle_stats,
            "before_counts": before_counts,
            "after_counts": after_counts,
            "receipt_nodes_prior": receipt_prior_count,
            "l2_corpus_digest": corpus_digest,
            "l2_targets_total": l2_total,
            "w_predicate_distribution": effect["l2_targets_by_w_predicate"],
            "canonical_w_coverage": effect["canonical_w_coverage_prefix"],
            "effect": effect,
        }
        # CR fix: the receipt id binds to the CONTENT digests of every
        # migration source (not to paths, byte sizes or row counts), so
        # re-migrating the same sources -- from any location -- yields the
        # same receipt id and MERGEs onto the existing receipt: identical
        # sources stay idempotent.
        source_content_sha256 = {
            str(name): str((meta or {}).get("content_sha256") or "")
            for name, meta in sources_meta.items()
        }
        receipt_id, _rid_algo = _digest_canonical(
            {
                "migration_kind": receipt_core["migration_kind"],
                "source_revision": receipt_core["source_revision"],
                "source_content_sha256": source_content_sha256,
                "l2_corpus_digest": corpus_digest,
            }
        )
        receipt: Dict[str, Any] = dict(receipt_core)
        receipt["receipt_id"] = receipt_id
        receipt["status"] = "MIGRATED_L2_W1_W10_OK"
        receipt["written_at"] = migrated_at
        # CR2 fix (receipt_seq): EVERY successful migration write advances the
        # sequence number monotonically.  Re-writing the same content-bound
        # receipt_id MERGEs onto the existing receipt node, but reusing its
        # stored seq would leave an older sibling receipt that was written in
        # between as the ORDER BY receipt_seq DESC winner -- so the default
        # read_migration_receipt would return a stale state as "latest".
        seq_rows = self._exec("MATCH (m:MigrationReceiptNode) RETURN m.receipt_seq")
        seq_values = [int(row[0]) for row in seq_rows if row[0] is not None]
        receipt_seq = (max(seq_values) + 1) if seq_values else 1
        receipt["receipt_seq"] = receipt_seq
        digest_input = {k: v for k, v in receipt.items() if k not in MIGRATION_RECEIPT_DIGEST_EXCLUDED_FIELDS}
        receipt["receipt_digest"], _dig_algo = _digest_canonical(digest_input, digest_algo)
        self._exec(
            """MERGE (m:MigrationReceiptNode {receipt_id: $rid})
               ON CREATE SET m.receipt_seq = $seq, m.migration_kind = $kind,
                   m.source_revision = $srev, m.digest_algorithm = $algo,
                   m.written_at = $ts, m.receipt_digest = $dig, m.receipt_json = $json
               ON MATCH SET m.receipt_seq = $seq, m.written_at = $ts,
                   m.receipt_digest = $dig, m.receipt_json = $json""",
            {
                "rid": receipt_id,
                "seq": receipt_seq,
                "kind": L2_MIGRATION_KIND,
                "srev": effective_revision,
                "algo": digest_algo,
                "ts": receipt["written_at"],
                "dig": receipt["receipt_digest"],
                "json": json.dumps(receipt, sort_keys=True, separators=(",", ":"), default=str),
            },
        )
        if receipt_path is not None:
            _atomic_write_bytes(
                Path(receipt_path),
                (json.dumps(receipt, sort_keys=True, indent=2, default=str) + "\n").encode("utf-8"),
            )
        return receipt

    def read_migration_receipt(self, receipt_id: Optional[str] = None) -> Dict[str, Any]:
        """Reader side of the PKG-148 Writer->Reader->Effect migration receipt.

        Re-opens the persisted receipt (default: the latest by receipt_seq)
        and independently re-verifies it against the live graph from a fresh,
        typically read-only connection:

        * receipt_digest -- integrity of the stored receipt document,
        * l2_corpus_digest -- the migrated L2 W-target corpus is unchanged,
        * after_counts -- every node/relation count still matches,
        * effect -- the deterministic effect queries return the same rows.

        The verdict is honest: READER_RECEIPT_VERIFIED only when all four
        checks pass, READER_RECEIPT_MISMATCH (with per-check details)
        otherwise.  Never raises on a mismatch.
        """
        try:
            if receipt_id:
                rows = self._exec(
                    "MATCH (m:MigrationReceiptNode {receipt_id: $rid}) "
                    "RETURN m.receipt_id, m.receipt_json, m.receipt_digest, m.digest_algorithm, m.written_at, m.receipt_seq",
                    {"rid": str(receipt_id)},
                )
            else:
                rows = self._exec(
                    "MATCH (m:MigrationReceiptNode) "
                    "RETURN m.receipt_id, m.receipt_json, m.receipt_digest, m.digest_algorithm, m.written_at, m.receipt_seq "
                    "ORDER BY m.receipt_seq DESC"
                )
        except Exception:
            return {
                "mode": "READER_RECEIPT_MISSING",
                "receipt_id": str(receipt_id or ""),
                "verified": False,
            }
        if not rows:
            return {
                "mode": "READER_RECEIPT_MISSING",
                "receipt_id": str(receipt_id or ""),
                "verified": False,
            }
        top = rows[0]
        rid = str(top[0])
        receipt_json = str(top[1] or "")
        stored_digest = str(top[2] or "")
        digest_algorithm = str(top[3] or "")
        written_at = str(top[4] or "")
        receipt_seq = top[5]
        try:
            stored_receipt = json.loads(receipt_json)
        except Exception:
            stored_receipt = None
        if not isinstance(stored_receipt, dict):
            return {"mode": "READER_RECEIPT_CORRUPT", "receipt_id": rid, "verified": False}
        algorithm = str(stored_receipt.get("digest_algorithm") or digest_algorithm or "")
        if algorithm not in ("blake3", "sha256"):
            algorithm = "sha256"
        checks: Dict[str, bool] = {
            "receipt_digest": False,
            "l2_corpus_digest": False,
            "after_counts": False,
            "effect": False,
        }
        digest_errors: List[str] = []
        live_digest = ""
        live_total = 0
        live_counts: Dict[str, int] = {}
        live_effect: Dict[str, Any] = {}
        try:
            recomputed_digest, _algo = _digest_canonical(
                {k: v for k, v in stored_receipt.items() if k not in MIGRATION_RECEIPT_DIGEST_EXCLUDED_FIELDS},
                algorithm,
            )
            checks["receipt_digest"] = recomputed_digest == stored_digest
            live_digest, _live_algo, live_total = self._l2_corpus_digest(algorithm)
            checks["l2_corpus_digest"] = (
                live_digest == str(stored_receipt.get("l2_corpus_digest") or "")
                # Zero is a valid empty-L2 migration result; ``or -1``
                # would falsely reject an otherwise exact reader receipt.
                and live_total == int(
                    stored_receipt.get("l2_targets_total")
                    if stored_receipt.get("l2_targets_total") is not None
                    else -1
                )
            )
            live_counts = self._migration_counts()
            checks["after_counts"] = live_counts == stored_receipt.get("after_counts")
            live_effect = self._l2_effect_snapshot()
            checks["effect"] = live_effect == stored_receipt.get("effect")
        except Exception as exc:
            digest_errors.append(f"{type(exc).__name__}:{str(exc)[:120]}")
        verified = all(checks.values()) and not digest_errors
        stored_counts = stored_receipt.get("after_counts") or {}
        count_mismatches = sorted(
            key
            for key in set(live_counts) | set(stored_counts)
            if live_counts.get(key) != stored_counts.get(key)
        )
        return {
            "mode": "READER_RECEIPT_VERIFIED" if verified else "READER_RECEIPT_MISMATCH",
            "receipt_id": rid,
            "receipt_seq": int(receipt_seq) if receipt_seq is not None else None,
            "written_at": written_at,
            "verified": verified,
            "checks": checks,
            "digest_errors": digest_errors,
            "count_mismatches": count_mismatches,
            "writer": {
                "l2_corpus_digest": stored_receipt.get("l2_corpus_digest"),
                "l2_targets_total": stored_receipt.get("l2_targets_total"),
                "counts": stored_receipt.get("after_counts"),
                "effect": stored_receipt.get("effect"),
            },
            "reader": {
                "l2_corpus_digest": live_digest,
                "l2_targets_total": live_total,
                "counts": live_counts,
                "effect": live_effect,
            },
            "receipt": stored_receipt,
        }

    def export_l2_arrow_ipc(
        self,
        ipc_root: Path | str,
        *,
        extra_rows: Optional[Iterable[Dict[str, str]]] = None,
        mirror_legacy_kuzu_name: bool = True,
    ) -> Dict[str, Any]:
        """Atomically publish Zero-JSON Arrow IPC v2 stream for rust_controller/kuzu_cache.rs.

        PKG-148: migrated L2WTargetNode rows are published alongside the
        CpgNode and WCOJ rows so the Zero-JSON hot path carries the complete
        historical W1..W10 target universe after a migration.
        """
        root = Path(ipc_root)
        lock_dir = _private_lock_dir(root)
        rows: List[Dict[str, str]] = []
        for c in self._exec(
            "MATCH (n:CpgNode) RETURN n.cpg_id, n.protocol, n.module_id, n.function_name, n.defect_tags"
        ):
            target = f"{c[2]}::{c[3]}" if c[2] and c[3] else str(c[0])
            rows.append(
                {
                    "target": target,
                    "module": str(c[2] or ""),
                    "protocol": str(c[1] or ""),
                    "defect_class": str(c[4] or ""),
                    "w_predicate": "W_LBUG_CPG",
                    "pattern_id": str(c[0] or ""),
                    "category": "ladybug_cpg_v27",
                    "title": target,
                    "relation_hint": "CpgNode",
                }
            )
        for p in self.query_wcoj_oracle_shared_cycles(limit=500):
            if p["kind"] == "oracle_to_shared_write":
                rows.append(
                    {
                        "target": f"{p['module_id']}::{p['function_name']}",
                        "module": str(p["module_id"]),
                        "protocol": str(p["protocol"]),
                        "defect_class": "oracle_shared_write_path",
                        "w_predicate": "W4:reads_feed_writes_shared",
                        "pattern_id": str(p["node_id"]),
                        "category": "wcoj_4map",
                        "title": f"{p['oracle_family']}->{p['object_id']}",
                        "relation_hint": "READS_FEED+WRITES_SHARED",
                    }
                )
        # PKG-148 schema isolation: a store without the additive L2 migration
        # table (e.g. a dedicated CPG store that never ran the migration)
        # publishes no migrated W-rows -- exactly the pre-PKG-148 projection.
        l2w_target_rows = (
            self._exec(
                "MATCH (w:L2WTargetNode) RETURN w.target, w.module, w.protocol, w.defect_class, "
                "w.w_predicate, w.pattern_id, w.category, w.title, w.relation_hint"
            )
            if self._table_columns("L2WTargetNode")
            else []
        )
        for w in l2w_target_rows:
            target = str(w[0] or "")
            rows.append(
                {
                    "target": target,
                    "module": str(w[1] or ""),
                    "protocol": str(w[2] or ""),
                    "defect_class": str(w[3] or ""),
                    "w_predicate": str(w[4] or ""),
                    "pattern_id": str(w[5] or ""),
                    "category": str(w[6] or "") or "kuzu_l2_migration",
                    "title": str(w[7] or "") or target,
                    "relation_hint": str(w[8] or "") or "L2WTargetNode",
                }
            )
        if extra_rows:
            for item in extra_rows:
                rows.append({k: str(item.get(k, "")) for k in (
                    "target",
                    "module",
                    "protocol",
                    "defect_class",
                    "w_predicate",
                    "pattern_id",
                    "category",
                    "title",
                    "relation_hint",
                )})

        raw_bytes = _arrow_rows_to_ipc_bytes(rows)
        lbug_arrow = root / "lbug_l2_w1_w10.arrow"
        _atomic_write_bytes(lbug_arrow, raw_bytes, lock_dir=lock_dir)
        legacy_arrow = root / "kuzu_l2_w1_w10.arrow"
        if mirror_legacy_kuzu_name:
            _atomic_write_bytes(legacy_arrow, raw_bytes, lock_dir=lock_dir)
        digest = hashlib.sha256(raw_bytes).hexdigest()
        return {
            "status": "PUBLISHED",
            "l2_backend": "ladybug",
            "backend_module": self.backend_module_name,
            "backend_version": self.backend_version,
            "rows": len(rows),
            "bytes": len(raw_bytes),
            "sha256": digest,
            "lbug_arrow_path": str(lbug_arrow),
            "legacy_mirror_path": str(legacy_arrow) if mirror_legacy_kuzu_name else None,
        }

    def export_cpg_projection_arrow_ipc(self, ipc_root: Path | str) -> Dict[str, Any]:
        """Atomically export CPG rows, cross-layer counts and FLOAT64 vectors."""
        import pyarrow as pa
        import pyarrow.ipc as pa_ipc

        if not self.read_only:
            self.ensure_cross_layer_bridges()
        root = Path(ipc_root)
        lock_dir = _private_lock_dir(root)
        cpg_rows = self._exec(
            "MATCH (c:CpgNode) RETURN c.cpg_id, c.protocol, c.module_id, c.function_name, "
            "c.node_type, c.content_digest, c.is_stale, c.cpg_vec_64"
        )

        def grouped(query: str) -> Dict[str, int]:
            return {str(row[0]): int(row[1]) for row in self._exec(query)}

        ast_counts = grouped(
            "MATCH (a:AstNode)-[:AST_OF_FUNCTION]->(c:CpgNode) RETURN c.cpg_id, count(a)"
        )
        cfg_counts = grouped(
            "MATCH (b:CfgBlock)-[:CFG_OF_FUNCTION]->(c:CpgNode) RETURN c.cpg_id, count(b)"
        )
        call_counts = grouped(
            "MATCH (c:CpgNode)-[:CALLS_CPG]->(d:CpgNode) RETURN c.cpg_id, count(d)"
        )
        # PKG161-CODERABBIT: the bundle ingest writes CPG_CALLS; count it as
        # its own projection key (never merged with CALLS_CPG to avoid double
        # counting).
        cpg_call_counts = grouped(
            "MATCH (c:CpgNode)-[:CPG_CALLS]->(d:CpgNode) RETURN c.cpg_id, count(d)"
        )
        program_counts = grouped(
            "MATCH (c:CpgNode)-[:CPG_IMPLEMENTS_PROGRAM]->(p:ProgramNode) RETURN c.cpg_id, count(p)"
        )
        evidence_counts = grouped(
            "MATCH (c:CpgNode)-[:L2_EVIDENCE_FOR]->(s:SecurityProperty) RETURN c.cpg_id, count(s)"
        )
        pattern_counts = grouped(
            "MATCH (d:DomainPatternNode)-[:PATTERN_MATCHES_CPG]->(c:CpgNode) RETURN c.cpg_id, count(d)"
        )
        ast_total_rows = self._exec("MATCH (a:AstNode) RETURN count(a)")
        cfg_total_rows = self._exec("MATCH (b:CfgBlock) RETURN count(b)")
        ast_total = int(ast_total_rows[0][0]) if ast_total_rows else 0
        cfg_total = int(cfg_total_rows[0][0]) if cfg_total_rows else 0
        rows: List[Dict[str, Any]] = []
        for row in sorted(cpg_rows, key=lambda item: str(item[0])):
            cpg_id = str(row[0])
            rows.append(
                {
                    "cpg_id": cpg_id,
                    "protocol": str(row[1] or ""),
                    "module_id": str(row[2] or ""),
                    "function_name": str(row[3] or ""),
                    "node_type": str(row[4] or ""),
                    "content_digest": str(row[5] or ""),
                    "is_stale": bool(row[6]),
                    "cpg_vec_64": _normalize_vec(row[7], LADYBUG_VECTOR_DIM_CPG),
                    "ast_count": ast_counts.get(cpg_id, 0),
                    "cfg_count": cfg_counts.get(cpg_id, 0),
                    "cpg_call_count": call_counts.get(cpg_id, 0),
                    "implements_program_count": program_counts.get(cpg_id, 0),
                    "l2_evidence_count": evidence_counts.get(cpg_id, 0),
                    "pattern_match_count": pattern_counts.get(cpg_id, 0),
                }
            )
        global_counts = {
            "cpg_nodes": len(rows),
            "ast_nodes": ast_total,
            "cfg_nodes": cfg_total,
            "cpg_calls": sum(call_counts.values()),
            "ast_of_function_edges": sum(ast_counts.values()),
            "cfg_of_function_edges": sum(cfg_counts.values()),
            "cpg_implements_program_edges": sum(program_counts.values()),
            "l2_evidence_for_edges": sum(evidence_counts.values()),
            "pattern_matches_cpg_edges": sum(pattern_counts.values()),
        }
        content_digest = hashlib.sha256(
            json.dumps(
                {"rows": rows, "counts": global_counts},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        schema = pa.schema(
            [
                pa.field("cpg_id", pa.string(), nullable=False),
                pa.field("protocol", pa.string(), nullable=False),
                pa.field("module_id", pa.string(), nullable=False),
                pa.field("function_name", pa.string(), nullable=False),
                pa.field("node_type", pa.string(), nullable=False),
                pa.field("content_digest", pa.string(), nullable=False),
                pa.field("is_stale", pa.bool_(), nullable=False),
                pa.field("cpg_vec_64", pa.list_(pa.float64()), nullable=False),
                pa.field("ast_count", pa.int64(), nullable=False),
                pa.field("cfg_count", pa.int64(), nullable=False),
                pa.field("cpg_call_count", pa.int64(), nullable=False),
                pa.field("implements_program_count", pa.int64(), nullable=False),
                pa.field("l2_evidence_count", pa.int64(), nullable=False),
                pa.field("pattern_match_count", pa.int64(), nullable=False),
            ],
            metadata={
                b"format": b"lbug-cpg-projection-arrow-ipc-v2",
                b"content_digest": content_digest.encode("ascii"),
                **{key.encode("ascii"): str(value).encode("ascii") for key, value in global_counts.items()},
            },
        )
        arrays = [pa.array([row[field.name] for row in rows], type=field.type) for field in schema]
        table = pa.Table.from_arrays(arrays, schema=schema)
        sink = pa.BufferOutputStream()
        with pa_ipc.new_stream(sink, table.schema) as writer:
            writer.write_table(table)
        raw_bytes = sink.getvalue().to_pybytes()
        target = root / "lbug_cpg_projection.arrow"
        _atomic_write_bytes(target, raw_bytes, lock_dir=lock_dir)
        return {
            "status": "PUBLISHED",
            "l2_backend": "ladybug",
            "format": "ARROW_IPC_STREAM_V2",
            "rows": len(rows),
            "bytes": len(raw_bytes),
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "content_digest": content_digest,
            "counts": global_counts,
            "cpg_projection_arrow_path": str(target),
        }


def preinstall_ladybug_extensions(
    db_path: Path | str,
    *,
    extensions: Sequence[str] = LADYBUG_EXTENSIONS,
    buffer_pool_mb: int = 256,
    max_num_threads: int = 1,
) -> Dict[str, str]:
    """Deployment entry point for preinstalling extensions before runtime LOAD-only use."""
    with LadybugGraphEngine(
        db_path,
        buffer_pool_mb=buffer_pool_mb,
        max_num_threads=max_num_threads,
        read_only=False,
        ensure_schema=False,
    ) as engine:
        return engine.preinstall_extensions(extensions)
