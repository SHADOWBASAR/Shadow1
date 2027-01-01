#!/usr/bin/env python3
"""Generation-bound Jetson Leontief event trigger.

The VM Leontief/UCB loops remain the native CPU writers.  This module only
observes their *existing* event sources, creates an idempotent job request and
(when explicitly enabled) asks the existing Jetson CUDA worker for a bounded
per-job result.  It never writes the native base Arrow, a UCB database, or an
observation table.  Jetson output is accepted only through the existing
canonical Arrow/receipt validator and the existing cross-node transport.

Event sources are deliberately read-only:

* ``ipc_framework_observations`` in the SQLite WAL bus (``mode=ro``; never
  ``immutable=1``, so committed WAL frames remain visible),
* ``ipc_observation_events`` graph/generation rows when that optional table
  exists,
* the measured-input JSON and explicitly selected graph artifacts, and
* a changed canonical VM Arrow export (the generation event).

No timer is started or consulted.  The old Jetson timer can remain a
compatibility caller, but it is not an input to this chain.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Iterator, Mapping, Sequence


_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

SCHEMA_VERSION = "shadow.jetson_leontief_event.v1"
STATE_SCHEMA_VERSION = "shadow.jetson_leontief_event_state.v1"
BUS_FILENAME = "shadow_ipc_bus.sqlite3"
MEASURED_INPUT_FILENAME = "unified_math_prob_inputs.json"
OBSERVATION_TABLE = "ipc_framework_observations"
GRAPH_EVENT_TABLE = "ipc_observation_events"
CANONICAL_EXPORT_NAME = "canonical_vm_leontief_atlas_priors.arrow"
ARTIFACT_FILES = (
    "leontief_atlas_priors.arrow",
    "leontief_atlas_priors.sbf",
    "leontief_atlas_priors.json",
    "domain_gap_hypotheses.json",
)
DEFAULT_JETSON_HOST = "or@192.168.178.36"
DEFAULT_JETSON_IPC_DIR = "/home/or/shadow1/data/memory/shadow_ipc"
DEFAULT_CANONICAL_SOURCE_HOST = "azureuser@20.84.49.17"
DEFAULT_CANONICAL_SOURCE_PATH = "/srv/shadow/prod/ipc/jetson/canonical_vm_leontief_atlas_priors.arrow"
DEFAULT_WORKER_PYTHON = "/home/or/venvs/shadow-gpu-current/bin/python3"
DEFAULT_WORKER_SCRIPT = "/home/or/shadow1/scripts/ops/run_jetson_cuda_leontief_worker.py"
DEFAULT_DOMAIN_POSTPROCESSOR_SCRIPT = "/home/or/shadow1/scripts/ops/run_jetson_29k_cpg_warp_leontief.py"
DEFAULT_JETSON_CPG_ARROW = "/home/or/shadow1/data/memory/kuzu_cpg_projection.arrow"
MODE_VM_REMOTE = "vm-remote"
MODE_JETSON_LOCAL = "jetson-local"
EXECUTION_MODES = (MODE_VM_REMOTE, MODE_JETSON_LOCAL)
DEFAULT_MAX_EVENTS = 8
MAX_EVENTS_LIMIT = 32
MAX_SEEN_RECORDS = 8192
HEX64 = re.compile(r"^[0-9a-f]{64}$")
JOB_ID = re.compile(r"^JETSON-[0-9a-f]{64}$")

# CLI paths are capabilities, not arbitrary filesystem access.  Keep the
# production roots explicit; _REPO_ROOT also permits isolated source checkouts
# and is itself derived from this trusted module, never from CLI input.
_ALLOWED_LOCAL_ROOTS = frozenset({
    _REPO_ROOT,
    Path("/home/or/shadow1"),
    Path("/srv/shadow/prod"),
})
_ALLOWED_REPO_ROOTS = frozenset({
    _REPO_ROOT,
    Path("/home/or/shadow1"),
    Path("/srv/shadow/prod/repo"),
})
# No key filename is assumed: production normally uses None and its existing
# SSH config.  An explicit key must be a regular file in a known user root.
_ALLOWED_SSH_KEY_ROOTS = frozenset({
    Path("/home/or/.ssh"),
    Path("/home/azureuser/.ssh"),
})
_SSH_EXECUTABLE = "/usr/bin/ssh"
_SCP_EXECUTABLE = "/usr/bin/scp"
_REMOTE_MKDIR = "/bin/mkdir"
_REMOTE_MV = "/bin/mv"
_REMOTE_SHA256SUM = "/usr/bin/sha256sum"
_JETSON_USB_HOST = "or@10.42.0.61"
_ALLOWED_JETSON_HOSTS = frozenset({DEFAULT_JETSON_HOST, _JETSON_USB_HOST})
_ALLOWED_SSH_HOSTS = frozenset({*_ALLOWED_JETSON_HOSTS, DEFAULT_CANONICAL_SOURCE_HOST})


class TriggerRefusal(RuntimeError):
    """A generation, hash, schema or ownership refusal (CLI exit 2)."""


class WorkerFailure(RuntimeError):
    """A Jetson/transport execution failure (CLI exit 1 in one-shot mode)."""


def _reject_symlink_chain(path: Path, field: str) -> None:
    """Reject every existing symlink component, including the leaf."""
    absolute = path.absolute()
    for component in (*reversed(absolute.parents), absolute):
        try:
            if component.is_symlink():
                raise TriggerRefusal(f"symlink_path_refused:{field}")
        except OSError as exc:
            raise TriggerRefusal(f"path_lstat_failed:{field}") from exc


def _canonical_local_path(
    raw: str | os.PathLike[str], *, field: str,
    roots: frozenset[Path] | set[Path] | None = None,
    must_exist: bool = False, expect: str | None = None,
) -> Path:
    """Normalize, canonicalize and contain a local CLI path before any sink."""
    value = os.fspath(raw)
    if not value or "\x00" in value:
        raise TriggerRefusal(f"invalid_{field}_path")
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise TriggerRefusal(f"relative_path_refused:{field}")
    if ".." in path.parts:
        raise TriggerRefusal(f"path_traversal_refused:{field}")
    _reject_symlink_chain(path, field)
    try:
        resolved = path.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise TriggerRefusal(f"path_canonicalization_failed:{field}") from exc
    allowed_roots = _ALLOWED_LOCAL_ROOTS if roots is None else roots
    contained = False
    for raw_root in allowed_roots:
        root = Path(raw_root)
        if not root.is_absolute():
            continue
        try:
            canonical_root = root.resolve(strict=False)
        except (OSError, RuntimeError):
            continue
        if resolved == canonical_root or canonical_root in resolved.parents:
            contained = True
            break
    if not contained:
        raise TriggerRefusal(f"path_outside_allowlist:{field}")
    if must_exist and not resolved.exists():
        raise TriggerRefusal(f"missing_{field}_path")
    if expect == "file" and resolved.exists() and not resolved.is_file():
        raise TriggerRefusal(f"not_a_regular_file:{field}")
    if expect == "dir" and resolved.exists() and not resolved.is_dir():
        raise TriggerRefusal(f"not_a_directory:{field}")
    if must_exist and expect == "file" and not resolved.is_file():
        raise TriggerRefusal(f"not_a_regular_file:{field}")
    if must_exist and expect == "dir" and not resolved.is_dir():
        raise TriggerRefusal(f"not_a_directory:{field}")
    _reject_symlink_chain(resolved, field)
    return resolved


def _fixed_posix_path(raw: str, allowed: str, field: str) -> str:
    """Accept only one explicit production executable/script/data path."""
    value = str(raw or "")
    path = PurePosixPath(value)
    if (
        value != allowed or not path.is_absolute() or ".." in path.parts
        or any(ch.isspace() for ch in value) or "\x00" in value
    ):
        raise TriggerRefusal(f"unsafe_{field}_path")
    if os.name == "posix":
        if field == "worker_python":
            # The production venv is intentionally versioned through a symlink.
            # Accept it only when the fully resolved executable is a regular
            # file inside one of these explicit trusted executable roots.
            try:
                resolved = Path(value).resolve(strict=True)
            except (OSError, RuntimeError) as exc:
                raise TriggerRefusal("worker_python_unresolvable") from exc
            if not resolved.is_file():
                raise TriggerRefusal("worker_python_not_regular_file")
            trusted_roots = (
                Path("/home/or/venvs"), Path("/usr/bin"), Path("/usr/local/bin"),
            )
            if not any(
                resolved == root or root in resolved.parents
                for root in trusted_roots
            ):
                raise TriggerRefusal("worker_python_outside_trusted_roots")
        else:
            _reject_symlink_chain(Path(value), field)
    return value


def _validated_repo_root() -> Path:
    return _canonical_local_path(
        _REPO_ROOT, field="repo", roots=_ALLOWED_REPO_ROOTS,
        must_exist=True, expect="dir",
    )


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha256_file(path: Path) -> str:
    path = _canonical_local_path(path, field="hash_input", must_exist=True, expect="file")
    if path.is_symlink() or not path.is_file():
        raise TriggerRefusal(f"not_a_regular_file:{path}")
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise TriggerRefusal(f"file_changed_during_hash:{path}")
    return digest.hexdigest()


def _require_hash(value: Any, field: str) -> str:
    text = str(value or "").strip().lower()
    if not HEX64.fullmatch(text):
        raise TriggerRefusal(f"invalid_{field}_sha256")
    return text


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise TriggerRefusal(f"invalid_{field}")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise TriggerRefusal(f"invalid_{field}") from exc
    if result <= 0 or str(value).strip() != str(result):
        raise TriggerRefusal(f"invalid_{field}")
    return result


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Atomically publish a private JSON file without following a symlink."""
    path = _canonical_local_path(path, field="json_output", expect="file")
    parent = _canonical_local_path(path.parent, field="json_parent", expect="dir")
    parent.mkdir(parents=True, exist_ok=True)
    parent = _canonical_local_path(parent, field="json_parent", must_exist=True, expect="dir")
    path = _canonical_local_path(path, field="json_output", expect="file")
    if path.is_symlink():
        raise TriggerRefusal(f"symlink_write_refused:{path}")
    raw = (_canonical_json(payload) + "\n").encode("utf-8")
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(parent))
    temporary = _canonical_local_path(
        temporary_name, field="json_temporary", must_exist=True, expect="file",
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        temporary = _canonical_local_path(
            temporary, field="json_temporary", must_exist=True, expect="file",
        )
        path = _canonical_local_path(path, field="json_output", expect="file")
        os.chmod(temporary, 0o640)
        os.replace(temporary, path)
    finally:
        try:
            temporary = _canonical_local_path(temporary, field="json_temporary", expect="file")
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _read_json(path: Path, *, max_bytes: int = 64 * 1024 * 1024) -> Any:
    path = _canonical_local_path(path, field="json_input", must_exist=True, expect="file")
    if path.is_symlink() or not path.is_file():
        raise TriggerRefusal(f"not_a_regular_file:{path}")
    if path.stat().st_size > max_bytes:
        raise TriggerRefusal(f"json_too_large:{path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TriggerRefusal(f"invalid_json:{path}") from exc


def _load_canonical(path: Path) -> dict[str, Any]:
    """Use the worker's canonical Arrow reader, then re-bind its exact bytes."""
    path = _canonical_local_path(path, field="canonical", must_exist=True, expect="file")
    if path.is_symlink() or not path.is_file():
        raise TriggerRefusal(f"missing_canonical_export:{path}")
    try:
        from scripts.ops.run_jetson_cuda_leontief_worker import (
            read_canonical_leontief_generation,
        )

        identity = read_canonical_leontief_generation(path)
    except TriggerRefusal:
        raise
    except Exception as exc:
        raise TriggerRefusal(f"invalid_canonical_generation:{type(exc).__name__}") from exc
    actual_hash = _sha256_file(path)
    if actual_hash.lower() != str(identity.get("canonical_export_sha256") or "").lower():
        raise TriggerRefusal("canonical_export_hash_readback_mismatch")
    return {
        "generation_id": str(identity["generation_id"]),
        "snapshot_sha256": _require_hash(identity["snapshot_sha256"], "snapshot"),
        "checkpoint_seq": _positive_int(identity["checkpoint_seq"], "checkpoint_seq"),
        "canonical_export_sha256": actual_hash,
        "canonical_export_file": path.name,
    }


def _assert_same_canonical(path: Path, expected: Mapping[str, Any]) -> dict[str, Any]:
    current = _load_canonical(path)
    fields = ("generation_id", "snapshot_sha256", "checkpoint_seq", "canonical_export_sha256")
    if any(current.get(field) != expected.get(field) for field in fields):
        raise TriggerRefusal("stale_canonical_generation")
    return current


def _read_only_connection(path: Path) -> sqlite3.Connection:
    path = _canonical_local_path(path, field="ipc_bus", must_exist=True, expect="file")
    if path.is_symlink() or not path.is_file():
        raise TriggerRefusal(f"missing_ipc_bus:{path}")
    # Do not use immutable=1: it would intentionally hide a live -WAL.
    uri = path.resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=2.0)
    con.execute("PRAGMA query_only=ON")
    con.execute("PRAGMA busy_timeout=1000")
    return con


def _table_columns(con: sqlite3.Connection, table: str) -> list[str]:
    return [str(row[1]) for row in con.execute(f"PRAGMA table_info({table})")]


@dataclass(frozen=True)
class Event:
    kind: str
    event_key: str
    event_id: str
    observed_at_ms: int
    source_sha256: str
    payload: Mapping[str, Any]
    content_addressed: bool = False

    @property
    def event_hash(self) -> str:
        return _sha256_bytes(_canonical_json({
            "kind": self.kind,
            "event_key": self.event_key,
            "event_id": self.event_id,
            # File events are content-addressed: chmod/touch or an mtime
            # refresh without a byte change must not enqueue another job.
            "observed_at_ms": None if self.content_addressed else self.observed_at_ms,
            "source_sha256": self.source_sha256,
            "payload": self.payload,
        }).encode("utf-8"))

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "event_key": self.event_key,
            "event_id": self.event_id,
            "observed_at_ms": self.observed_at_ms,
            "source_sha256": self.source_sha256,
            "event_hash": self.event_hash,
            "payload": dict(self.payload),
            "content_addressed": self.content_addressed,
        }


def _observation_events(bus: Path, limit: int) -> list[Event]:
    if not bus.is_file():
        return []
    con = _read_only_connection(bus)
    try:
        if OBSERVATION_TABLE not in _table_names(con):
            return []
        rows = con.execute(
            "SELECT run_id, framework_id, target_slug, module_fn, defect_class, "
            "reward_class, observed_delta, source_sha256, observed_at_ms "
            f"FROM {OBSERVATION_TABLE} ORDER BY observed_at_ms DESC, run_id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        con.close()
    result: list[Event] = []
    for row in rows:
        run_id = str(row[0] or "").strip()
        if not run_id or len(run_id) > 512:
            raise TriggerRefusal("invalid_observation_run_id")
        observed_at = _positive_int(row[8], "observed_at_ms")
        source_hash = _require_hash(row[7], "observation_source")
        payload = {
            "framework_id": str(row[1] or ""),
            "target_slug": str(row[2] or ""),
            "module_fn": str(row[3] or ""),
            "defect_class": str(row[4] or ""),
            "reward_class": str(row[5] or ""),
            "observed_delta": row[6],
        }
        result.append(Event(
            "framework_observation", f"observation:{run_id}", run_id,
            observed_at, source_hash, payload,
        ))
    return result


def _table_names(con: sqlite3.Connection) -> set[str]:
    return {
        str(row[0]) for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }


def _graph_events(bus: Path, limit: int) -> list[Event]:
    if not bus.is_file():
        return []
    con = _read_only_connection(bus)
    try:
        if GRAPH_EVENT_TABLE not in _table_names(con):
            return []
        columns = _table_columns(con, GRAPH_EVENT_TABLE)
        required = {"event_id", "event_kind", "created_at_ms"}
        if not required.issubset(columns):
            raise TriggerRefusal("invalid_graph_event_schema")
        rows = con.execute(
            f"SELECT * FROM {GRAPH_EVENT_TABLE} "
            "ORDER BY created_at_ms DESC, event_id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        con.close()
    result: list[Event] = []
    for values in rows:
        row = dict(zip(columns, values))
        kind = str(row.get("event_kind") or "").strip().upper()
        if not ("GRAPH" in kind or "GENERATION" in kind or "MEASURED_INPUT" in kind):
            continue
        event_id = str(row.get("event_id") or "").strip()
        if not event_id or len(event_id) > 512:
            raise TriggerRefusal("invalid_graph_event_id")
        created = _positive_int(row.get("created_at_ms"), "graph_created_at_ms")
        allowed = {
            key: row[key] for key in (
                "event_id", "run_id", "parent_event_id", "event_kind", "created_at_ms",
                "generation_id", "snapshot_sha256", "checkpoint_seq", "source_sha256",
                "content_digest", "receipt_id",
            ) if key in row and row[key] is not None
        }
        # Bytes are not JSON serializable; retain a bounded textual identity.
        payload = {key: (value.hex() if isinstance(value, bytes) else value)
                   for key, value in allowed.items()}
        raw_source = row.get("source_sha256") or row.get("content_digest")
        source_hash = (
            _require_hash(raw_source, "graph_source")
            if raw_source else _sha256_bytes(_canonical_json(payload).encode("utf-8"))
        )
        result.append(Event(
            "graph_event", f"graph_event:{event_id}", event_id,
            created, source_hash, payload,
        ))
    return result


def _file_event(path: Path, kind: str, *, parse_json: bool = False) -> Event | None:
    path = _canonical_local_path(path, field="event_source", expect="file")
    if path.is_symlink():
        raise TriggerRefusal(f"event_source_not_regular:{path}")
    if not path.exists():
        return None
    if path.is_symlink() or not path.is_file():
        raise TriggerRefusal(f"event_source_not_regular:{path}")
    source_hash = _sha256_file(path)
    payload: dict[str, Any] = {
        "file_name": path.name,
        "size_bytes": path.stat().st_size,
    }
    if parse_json:
        document = _read_json(path, max_bytes=16 * 1024 * 1024)
        if not isinstance(document, Mapping):
            raise TriggerRefusal(f"event_json_not_object:{path}")
        if document.get("schema_version") is not None:
            payload["schema_version"] = str(document["schema_version"])
        if document.get("generation_id") is not None:
            payload["generation_id"] = str(document["generation_id"])
    timestamp = path.stat().st_mtime_ns // 1_000_000
    return Event(
        kind, f"{kind}:{path.name}", source_hash,
        max(1, timestamp), source_hash, payload, content_addressed=True,
    )


def collect_events(
    *, ipc_dir: Path, memory_dir: Path, canonical: Mapping[str, Any],
    state: Mapping[str, Any], max_events: int = DEFAULT_MAX_EVENTS,
    graph_paths: Sequence[Path] = (), canonical_only: bool = False,
) -> list[Event]:
    """Collect a bounded newest-first batch; no source is mutated."""
    if not 1 <= max_events <= MAX_EVENTS_LIMIT:
        raise TriggerRefusal("invalid_max_events")
    ipc_dir = _canonical_local_path(ipc_dir, field="ipc", must_exist=True, expect="dir")
    memory_dir = _canonical_local_path(memory_dir, field="memory", must_exist=True, expect="dir")
    bus = ipc_dir / BUS_FILENAME
    events: list[Event] = []
    if not canonical_only:
        events.extend(_observation_events(bus, max_events))
        events.extend(_graph_events(bus, max_events))
        measured = _file_event(ipc_dir / MEASURED_INPUT_FILENAME, "measured_input", parse_json=True)
        if measured is not None:
            events.append(measured)
        paths = list(graph_paths) or [memory_dir / "dual_graph_state.json"]
        for raw_path in paths:
            graph = _file_event(Path(raw_path), "graph_snapshot", parse_json=False)
            if graph is not None:
                events.append(graph)
    if state.get("canonical") != dict(canonical):
        # The generation event is content-addressed.  A wall-clock timestamp
        # here would create a fresh job on every poll and defeat dedup.
        generation_ms = max(1, int(canonical["checkpoint_seq"]))
        events.append(Event(
            "canonical_generation", "canonical_generation", str(canonical["generation_id"]),
            generation_ms, str(canonical["canonical_export_sha256"]), dict(canonical),
        ))
    unique: dict[tuple[str, str], Event] = {}
    for event in events:
        unique.setdefault((event.event_key, event.event_hash), event)
    priority = {
        "canonical_generation": 4,
        "graph_event": 3,
        "measured_input": 3,
        "graph_snapshot": 2,
        "framework_observation": 1,
    }
    ordered = sorted(
        unique.values(),
        key=lambda item: (priority.get(item.kind, 0), item.observed_at_ms, item.kind, item.event_key),
        reverse=True,
    )
    return ordered[:max_events]


def _new_state() -> dict[str, Any]:
    return {"schema_version": STATE_SCHEMA_VERSION, "canonical": None, "seen": {}}


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return _new_state()
    value = _read_json(path, max_bytes=16 * 1024 * 1024)
    if not isinstance(value, dict) or value.get("schema_version") != STATE_SCHEMA_VERSION:
        raise TriggerRefusal("invalid_event_state_schema")
    if not isinstance(value.get("seen"), dict):
        raise TriggerRefusal("invalid_event_state_seen")
    return value


def _save_state(path: Path, state: dict[str, Any]) -> None:
    seen = state.setdefault("seen", {})
    if len(seen) > MAX_SEEN_RECORDS:
        keep = sorted(
            seen.items(),
            key=lambda item: int(item[1].get("recorded_at_ms") or 0),
            reverse=True,
        )[:MAX_SEEN_RECORDS]
        state["seen"] = dict(keep)
    _atomic_write_json(path, state)


def _request_identity(request: Mapping[str, Any]) -> dict[str, Any]:
    return {key: request[key] for key in (
        "schema_version", "job_id", "event", "generation", "canonical_export",
        "worker", "native_cpu_policy", "timer_trigger",
    )}


def build_job_request(
    event: Event, canonical: Mapping[str, Any], *, mode: str = MODE_VM_REMOTE,
) -> dict[str, Any]:
    """Bind event content and the full canonical generation into one job id."""
    if mode not in EXECUTION_MODES:
        raise TriggerRefusal("invalid_execution_mode")
    event_body = event.as_dict()
    generation = {
        "generation_id": str(canonical["generation_id"]),
        "snapshot_sha256": str(canonical["snapshot_sha256"]),
        "checkpoint_seq": int(canonical["checkpoint_seq"]),
        "canonical_export_sha256": str(canonical["canonical_export_sha256"]),
    }
    identity_material = {
        "schema_version": SCHEMA_VERSION,
        "event": event_body,
        "generation": generation,
    }
    if mode == MODE_JETSON_LOCAL:
        # Keep legacy VM job IDs stable while preventing cross-mode identity
        # conflicts on REQUESTED/FAILED/STAGED retries.
        identity_material["execution_mode"] = mode
    job_id = "JETSON-" + _sha256_bytes(_canonical_json(identity_material).encode("utf-8"))
    request: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "job_id": job_id,
        "event": event_body,
        "generation": generation,
        "canonical_export": {
            "file_name": str(canonical.get("canonical_export_file") or CANONICAL_EXPORT_NAME),
            "sha256": generation["canonical_export_sha256"],
        },
        "worker": {
            "script": "run_jetson_cuda_leontief_worker.py",
            "domain_graph": True,
            "max_domain_nodes": 529,
            "output_layout": (
                "isolated_per_job_local_directory"
                if mode == MODE_JETSON_LOCAL else "isolated_per_job_remote_directory"
            ),
        },
        "native_cpu_policy": {
            "native_base_arrow_write": False,
            "native_ucb_db_write": False,
            "jetson_failure_blocks_native_loop": False,
        },
        "timer_trigger": False,
    }
    if mode == MODE_JETSON_LOCAL:
        request["worker"]["execution_mode"] = mode
    request["request_sha256"] = _sha256_bytes(
        _canonical_json(_request_identity(request)).encode("utf-8")
    )
    request["status"] = "REQUESTED"
    request["attempts"] = 0
    request["requested_at"] = datetime.now(timezone.utc).isoformat()
    return request


def _job_path(job_dir: Path, job_id: str) -> Path:
    if not JOB_ID.fullmatch(job_id):
        raise TriggerRefusal("invalid_job_id")
    job_dir = _canonical_local_path(job_dir, field="job", expect="dir")
    return job_dir / f"{job_id}.json"


def request_job(
    job_dir: Path, event: Event, canonical: Mapping[str, Any], *, mode: str = MODE_VM_REMOTE,
) -> tuple[dict[str, Any], Path, bool]:
    request = build_job_request(event, canonical, mode=mode)
    path = _job_path(Path(job_dir), request["job_id"])
    if path.exists():
        existing = _read_json(path, max_bytes=16 * 1024 * 1024)
        if not isinstance(existing, dict):
            raise TriggerRefusal("invalid_existing_job")
        expected_hash = _sha256_bytes(_canonical_json(_request_identity(existing)).encode("utf-8"))
        if existing.get("request_sha256") != expected_hash or existing.get("job_id") != request["job_id"]:
            raise TriggerRefusal("job_request_hash_conflict")
        if _request_identity(existing) != _request_identity(request):
            raise TriggerRefusal("job_request_identity_conflict")
        return existing, path, False
    _atomic_write_json(path, request)
    return request, path, True


def _update_job(path: Path, request: Mapping[str, Any], **updates: Any) -> dict[str, Any]:
    current = _read_json(path, max_bytes=16 * 1024 * 1024)
    if not isinstance(current, dict) or current.get("request_sha256") != request.get("request_sha256"):
        raise TriggerRefusal("job_changed_during_update")
    if _request_identity(current) != _request_identity(request):
        raise TriggerRefusal("job_identity_changed_during_update")
    current.update(updates)
    current["updated_at"] = datetime.now(timezone.utc).isoformat()
    _atomic_write_json(path, current)
    return current


@contextmanager
def _local_lock(path: Path) -> Iterator[None]:
    """Serialize local requests; a busy watcher never touches native loops."""
    path = _canonical_local_path(path, field="trigger_lock", expect="file")
    parent = _canonical_local_path(path.parent, field="trigger_lock_parent", expect="dir")
    parent.mkdir(parents=True, exist_ok=True)
    path = _canonical_local_path(path, field="trigger_lock", expect="file")
    stream = path.open("a+")
    try:
        try:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            # Windows test hosts have no fcntl; atomic request files still
            # provide idempotence there.  Production VMs use the flock path.
            pass
        except BlockingIOError as exc:
            raise TriggerRefusal("event_trigger_already_running") from exc
        yield
    finally:
        try:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        except (ImportError, OSError):
            pass
        stream.close()


def _ssh_key_options(ssh_key: str | None) -> list[str]:
    if ssh_key is None:
        return []
    path = _canonical_local_path(
        ssh_key, field="ssh_key", roots=_ALLOWED_SSH_KEY_ROOTS,
        must_exist=True, expect="file",
    )
    if path.is_symlink() or not path.is_file():
        raise TriggerRefusal("ssh_key_not_regular_file")
    return ["-i", str(path)]


def _validate_ssh_host(raw: str) -> str:
    value = str(raw or "")
    if value not in _ALLOWED_SSH_HOSTS:
        raise TriggerRefusal("unsupported_ssh_host")
    # The allowlist above binds both the exact address and the required user.
    if not re.fullmatch(r"(?:or|azureuser)@[0-9]{1,3}(?:\.[0-9]{1,3}){3}", value):
        raise TriggerRefusal("unsupported_ssh_user_or_host")
    return value


def _validate_jetson_host(raw: str) -> str:
    if raw in _ALLOWED_JETSON_HOSTS:
        return _validate_ssh_host(raw)
    from scripts.ops.sync_jetson_leontief_cross_node import _resolve_allowed_jetson_host
    try:
        resolved = _resolve_allowed_jetson_host(raw)
    except ValueError as exc:
        raise TriggerRefusal("unsupported_jetson_host") from exc
    if resolved not in _ALLOWED_JETSON_HOSTS:
        raise TriggerRefusal("unsupported_jetson_host")
    return _validate_ssh_host(resolved)


def _validate_azure_host(raw: str) -> str:
    from scripts.ops.sync_jetson_leontief_cross_node import _resolve_allowed_azure_host
    try:
        return _resolve_allowed_azure_host(raw)
    except ValueError as exc:
        raise TriggerRefusal("unsupported_azure_host") from exc


def _process_timeout(raw: int, *, maximum: int = 300, field: str = "process_timeout") -> int:
    value = _positive_int(raw, field)
    if value > maximum:
        raise TriggerRefusal(f"invalid_{field}")
    return value


def _ssh_command(
    host: str, command: Sequence[str], timeout: int, *, ssh_key: str | None = None,
) -> subprocess.CompletedProcess[str]:
    resolved_host = _validate_ssh_host(host)
    remote_command = _remote_command_line(command)
    connect_timeout = _process_timeout(timeout)
    argv = [
        _SSH_EXECUTABLE, *_ssh_key_options(ssh_key), "-n", "-o", "BatchMode=yes",
        "-o", f"ConnectTimeout={connect_timeout}", "--", resolved_host, remote_command,
    ]
    try:
        return subprocess.run(
            argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=connect_timeout + 120, check=False, shell=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkerFailure(f"ssh_exec_failed:{type(exc).__name__}") from exc


def _ssh_ok(host: str, command: Sequence[str], timeout: int) -> subprocess.CompletedProcess[str]:
    proc = _ssh_command(_validate_jetson_host(host), command, timeout)
    if proc.returncode != 0:
        raise WorkerFailure(f"ssh_rc_{proc.returncode}:{(proc.stderr or proc.stdout)[-800:]}")
    return proc


def _scp_to(host: str, local: Path, remote: str, timeout: int) -> None:
    resolved_host = _validate_jetson_host(host)
    local_path = _canonical_local_path(local, field="scp_upload", must_exist=True, expect="file")
    remote_path = _validate_remote_jetson_path(remote)
    connect_timeout = _process_timeout(timeout)
    try:
        proc = subprocess.run(
            [_SCP_EXECUTABLE, "-o", "BatchMode=yes", "-o", f"ConnectTimeout={connect_timeout}",
             "--", str(local_path), f"{resolved_host}:{remote_path}"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=connect_timeout + 120, check=False, shell=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkerFailure(f"scp_exec_failed:{type(exc).__name__}") from exc
    if proc.returncode != 0:
        raise WorkerFailure(f"scp_rc_{proc.returncode}:{(proc.stderr or proc.stdout)[-800:]}")


def _validate_remote_root(raw: str) -> str:
    value = str(raw or "").strip()
    path = PurePosixPath(value)
    if (
        not value.startswith("/") or not value.rstrip("/") or ".." in path.parts
        or any(ch.isspace() for ch in value) or "\x00" in value or "\\" in value
    ):
        raise TriggerRefusal("unsafe_jetson_ipc_dir")
    return value.rstrip("/")


def _validate_remote_canonical_path(raw: str) -> str:
    value = _validate_remote_root(raw)
    if value != DEFAULT_CANONICAL_SOURCE_PATH or PurePosixPath(value).name != CANONICAL_EXPORT_NAME:
        raise TriggerRefusal("unsafe_canonical_source_path")
    return value


def _validate_remote_jetson_root(raw: str) -> str:
    value = _validate_remote_root(raw)
    if value != DEFAULT_JETSON_IPC_DIR:
        raise TriggerRefusal("unapproved_jetson_ipc_root")
    return value


def _validate_remote_jetson_path(raw: str) -> str:
    value = _validate_remote_root(raw)
    root = PurePosixPath(_validate_remote_jetson_root(DEFAULT_JETSON_IPC_DIR))
    path = PurePosixPath(value)
    if path != root and root not in path.parents:
        raise TriggerRefusal("remote_path_outside_jetson_allowlist")
    return value


def _validate_remote_hash_path(raw: str) -> str:
    value = _validate_remote_root(raw)
    if value == DEFAULT_CANONICAL_SOURCE_PATH:
        return _validate_remote_canonical_path(value)
    return _validate_remote_jetson_path(value)


def _remote_command_line(command: Sequence[str]) -> str:
    """Allow only fixed remote operations with already contained path args."""
    argv = [str(part) for part in command]
    if not argv:
        raise TriggerRefusal("empty_remote_command")
    executable = argv[0]
    if executable == _REMOTE_MKDIR:
        if len(argv) != 4 or argv[1:3] != ["-p", "--"]:
            raise TriggerRefusal("unsafe_remote_mkdir_argv")
        _validate_remote_jetson_path(argv[3])
    elif executable == _REMOTE_MV:
        if len(argv) != 5 or argv[1:3] != ["-f", "--"]:
            raise TriggerRefusal("unsafe_remote_mv_argv")
        _validate_remote_jetson_path(argv[3])
        _validate_remote_jetson_path(argv[4])
    elif executable == _REMOTE_SHA256SUM:
        if len(argv) < 3 or argv[1] != "--":
            raise TriggerRefusal("unsafe_remote_sha256_argv")
        for path in argv[2:]:
            _validate_remote_hash_path(path)
    elif executable == DEFAULT_WORKER_PYTHON:
        if (
            len(argv) != 12
            or _fixed_posix_path(argv[1], DEFAULT_WORKER_SCRIPT, "worker_script") != DEFAULT_WORKER_SCRIPT
            or argv[2:5] != ["--domain-graph", "--max-domain-nodes", "529"]
            or argv[5] != "--output-dir" or argv[7] != "--canonical-export"
            or argv[9] != "--checkpoint-seq" or argv[11] != "--json"
        ):
            raise TriggerRefusal("unsafe_remote_worker_argv")
        _validate_remote_jetson_path(argv[6])
        _validate_remote_jetson_path(argv[8])
        _positive_int(argv[10], "checkpoint_seq")
    else:
        raise TriggerRefusal("remote_executable_not_allowlisted")
    return shlex.join(argv)


def _remote_sha256(
    host: str, remote_path: str, timeout: int, *, ssh_key: str | None = None,
) -> str:
    validated_path = _validate_remote_hash_path(remote_path)
    proc = _ssh_command(
        host, (_REMOTE_SHA256SUM, "--", validated_path), timeout, ssh_key=ssh_key,
    )
    fields = proc.stdout.split()
    if proc.returncode != 0 or len(fields) < 2 or not HEX64.fullmatch(fields[0].lower()):
        raise WorkerFailure(f"remote_canonical_hash_unavailable:rc_{proc.returncode}")
    return fields[0].lower()


def _scp_from(
    host: str, remote: str, local: Path, timeout: int, *, ssh_key: str | None = None,
) -> None:
    resolved_host = _canonical_source_vm2_host(host)
    remote_path = _validate_remote_canonical_path(remote)
    local_path = _canonical_local_path(local, field="canonical_fetch", expect="file")
    connect_timeout = _process_timeout(timeout)
    try:
        proc = subprocess.run(
            [_SCP_EXECUTABLE, *_ssh_key_options(ssh_key), "-o", "BatchMode=yes",
             "-o", f"ConnectTimeout={connect_timeout}", "--",
             f"{resolved_host}:{remote_path}", str(local_path)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=connect_timeout + 120, check=False, shell=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkerFailure(f"canonical_fetch_exec_failed:{type(exc).__name__}") from exc
    if proc.returncode != 0:
        raise WorkerFailure(f"canonical_fetch_rc_{proc.returncode}")


def _canonical_source_vm2_host(raw: str) -> str:
    from scripts.ops.sync_jetson_leontief_cross_node import (
        ERSIN5_VM2_HOST,
        _resolve_allowed_azure_host,
    )

    try:
        resolved_host = _resolve_allowed_azure_host(raw)
    except ValueError as exc:
        raise TriggerRefusal("unsupported_canonical_source_host") from exc
    if resolved_host != ERSIN5_VM2_HOST:
        raise TriggerRefusal("canonical_source_must_be_current_vm2")
    return resolved_host


def fetch_canonical_from_vm2(
    canonical_path: Path, *, source_host: str = DEFAULT_CANONICAL_SOURCE_HOST,
    source_path: str = DEFAULT_CANONICAL_SOURCE_PATH, timeout: int = 15,
    ssh_key: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Fetch VM2's canonical Arrow on Jetson and bind exact remote/local bytes."""
    resolved_host = _canonical_source_vm2_host(source_host)
    remote_path = _validate_remote_canonical_path(source_path)
    canonical_path = _canonical_local_path(canonical_path, field="canonical", expect="file")
    if canonical_path.is_symlink():
        raise TriggerRefusal("canonical_destination_symlink_refused")
    before = _remote_sha256(resolved_host, remote_path, timeout, ssh_key=ssh_key)
    receipt = {
        "source_host": resolved_host,
        "source_path": remote_path,
        "canonical_export_sha256": before,
        "remote_hash_readback": True,
    }
    if canonical_path.exists() and _sha256_file(canonical_path) == before:
        current = _load_canonical(canonical_path)
        after = _remote_sha256(resolved_host, remote_path, timeout, ssh_key=ssh_key)
        if after != before:
            raise WorkerFailure("canonical_source_changed_during_readback")
        return current, {**receipt, "status": "UNCHANGED"}

    parent = _canonical_local_path(canonical_path.parent, field="canonical_parent", expect="dir")
    parent.mkdir(parents=True, exist_ok=True)
    parent = _canonical_local_path(parent, field="canonical_parent", must_exist=True, expect="dir")
    canonical_path = _canonical_local_path(canonical_path, field="canonical", expect="file")
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{canonical_path.name}.fetch.", dir=str(parent),
    )
    os.close(fd)
    temporary = _canonical_local_path(
        temporary_name, field="canonical_fetch", must_exist=True, expect="file",
    )
    try:
        _scp_from(resolved_host, remote_path, temporary, timeout, ssh_key=ssh_key)
        local_hash = _sha256_file(temporary)
        after = _remote_sha256(resolved_host, remote_path, timeout, ssh_key=ssh_key)
        if after != before:
            raise WorkerFailure("canonical_source_changed_during_fetch")
        if local_hash != before:
            raise TriggerRefusal("canonical_fetch_hash_mismatch")
        fetched = _load_canonical(temporary)
        temporary = _canonical_local_path(
            temporary, field="canonical_fetch", must_exist=True, expect="file",
        )
        canonical_path = _canonical_local_path(canonical_path, field="canonical", expect="file")
        os.replace(temporary, canonical_path)
    finally:
        try:
            temporary = _canonical_local_path(temporary, field="canonical_fetch", expect="file")
            temporary.unlink()
        except FileNotFoundError:
            pass
    published = _load_canonical(canonical_path)
    for field in ("generation_id", "snapshot_sha256", "checkpoint_seq", "canonical_export_sha256"):
        if published.get(field) != fetched.get(field):
            raise TriggerRefusal("canonical_publish_readback_mismatch")
    return published, {**receipt, "status": "FETCHED", "local_hash_readback": True}


def _remote_hashes(host: str, remote_dir: str, timeout: int, *, required: bool = True) -> dict[str, str]:
    resolved_host = _validate_jetson_host(host)
    validated_dir = _validate_remote_jetson_path(remote_dir)
    command = tuple(
        [_REMOTE_SHA256SUM, "--"]
        + [_validate_remote_jetson_path(f"{validated_dir}/{name}") for name in ARTIFACT_FILES]
    )
    proc = _ssh_command(resolved_host, command, timeout)
    hashes: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        fields = line.split()
        if len(fields) == 2 and HEX64.fullmatch(fields[0].lower()):
            hashes[Path(fields[1]).name] = fields[0].lower()
    if required and (proc.returncode != 0 or set(hashes) != set(ARTIFACT_FILES)):
        raise WorkerFailure("incomplete_remote_artifact_hash_manifest")
    return hashes


def _parse_worker_json(raw: str) -> Mapping[str, Any]:
    text = raw.strip()
    try:
        value = json.loads(text)
        if isinstance(value, Mapping):
            return value
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, Mapping) and value.get("status"):
            return value
    raise WorkerFailure("worker_json_missing")


def _validate_worker_result(result: Mapping[str, Any], request: Mapping[str, Any]) -> None:
    generation = request["generation"]
    if result.get("status") != "SUCCESS":
        raise WorkerFailure(f"worker_status_{result.get('status')}")
    for field in ("generation_id", "snapshot_sha256", "canonical_export_sha256"):
        if str(result.get(field) or "").lower() != str(generation[field]).lower():
            raise WorkerFailure(f"worker_{field}_mismatch")
    if int(result.get("checkpoint_seq") or 0) != int(generation["checkpoint_seq"]):
        raise WorkerFailure("worker_checkpoint_mismatch")
    if result.get("canonical_generation_bound") is not True:
        raise WorkerFailure("worker_unbound_generation")


def _pull_remote_artifacts(host: str, remote_dir: str, stage: Path, timeout: int) -> dict[str, str]:
    resolved_host = _validate_jetson_host(host)
    validated_dir = _validate_remote_jetson_path(remote_dir)
    stage = _canonical_local_path(stage, field="staging", must_exist=True, expect="dir")
    connect_timeout = _process_timeout(timeout)
    before = _remote_hashes(resolved_host, validated_dir, connect_timeout)
    stage.mkdir(parents=True, exist_ok=True)
    for name in ARTIFACT_FILES:
        temporary = stage / f".{name}.tmp.{os.getpid()}"
        temporary = _canonical_local_path(temporary, field="artifact_temporary", expect="file")
        remote_path = _validate_remote_jetson_path(f"{validated_dir}/{name}")
        # scp's source is remote; keep it separate from the upload helper.
        try:
            proc = subprocess.run(
                [_SCP_EXECUTABLE, "-o", "BatchMode=yes", "-o", f"ConnectTimeout={connect_timeout}",
                 "--", f"{resolved_host}:{remote_path}", str(temporary)],
                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                timeout=connect_timeout + 120, check=False, shell=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise WorkerFailure(f"artifact_pull_failed:{type(exc).__name__}") from exc
        if proc.returncode != 0:
            raise WorkerFailure(f"artifact_pull_rc_{proc.returncode}")
        temporary = _canonical_local_path(
            temporary, field="artifact_temporary", must_exist=True, expect="file",
        )
        destination = _canonical_local_path(stage / name, field="artifact_output", expect="file")
        os.replace(temporary, destination)
    after = _remote_hashes(resolved_host, validated_dir, connect_timeout)
    local = {name: _sha256_file(stage / name) for name in ARTIFACT_FILES}
    if before != after or local != after:
        raise TriggerRefusal("remote_artifact_hash_changed_during_pull")
    return local


def _deliver_stage(
    stage: Path, canonical_path: Path, canonical: Mapping[str, Any], *, host: str,
    ssh_key: str | None, timeout: int, include_canonical: bool = True,
) -> dict[str, Any]:
    from scripts.ops.sync_jetson_leontief_cross_node import (
        CANONICAL_ARTIFACT_FILE,
        build_atomic_bundle_tar,
        deliver_to_azure,
        sha256_file,
    )

    stage = _canonical_local_path(stage, field="staging", must_exist=True, expect="dir")
    canonical_path = _canonical_local_path(
        canonical_path, field="canonical", must_exist=True, expect="file",
    )
    resolved_host = _validate_azure_host(host)
    if ssh_key is not None:
        ssh_key = _ssh_key_options(ssh_key)[1]
    receipt_path = _canonical_local_path(
        stage / "jetson_delivery_receipt.json", field="delivery_receipt",
        must_exist=True, expect="file",
    )
    receipt = _read_json(receipt_path, max_bytes=4 * 1024 * 1024)
    tar_path = _canonical_local_path(stage / "jetson_event_bundle.tar.gz", field="delivery_bundle", expect="file")
    build_atomic_bundle_tar(stage, tar_path, canonical_path if include_canonical else None)
    tar_path = _canonical_local_path(
        tar_path, field="delivery_bundle", must_exist=True, expect="file",
    )
    expected = {
        "leontief_atlas_priors.arrow": receipt["arrow_sha256"],
        "leontief_atlas_priors.sbf": receipt["sbf_sha256"],
        "leontief_atlas_priors.json": receipt["priors_json_sha256"],
        "domain_gap_hypotheses.json": receipt["hypotheses_sha256"],
        "jetson_delivery_receipt.json": sha256_file(receipt_path),
    }
    if include_canonical:
        expected[CANONICAL_ARTIFACT_FILE] = canonical["canonical_export_sha256"]
    result = deliver_to_azure(
        tar_path, expected, host=resolved_host, ssh_key=ssh_key,
        connect_timeout_s=_process_timeout(timeout),
    )
    result["canonical_anchor_in_bundle"] = include_canonical
    return result


def _reader_check(ipc_dir: Path, memory_dir: Path, canonical_path: Path) -> dict[str, Any]:
    """Read the existing VM selector without writing or promoting a base."""
    try:
        from scripts.ops.sync_jetson_leontief_cross_node import select_generation_bound_priors
        return select_generation_bound_priors(
            canonical_export=canonical_path, memory_dir=memory_dir, ipc_dir=ipc_dir,
        )
    except Exception as exc:
        return {"status": "READER_CHECK_UNAVAILABLE", "error": type(exc).__name__}


def _new_stage(job_dir: Path, job_id: str) -> Path:
    if not JOB_ID.fullmatch(job_id):
        raise TriggerRefusal("invalid_job_id")
    job_dir = _canonical_local_path(job_dir, field="job", must_exist=True, expect="dir")
    staging = _canonical_local_path(
        job_dir / "staging", field="staging", must_exist=True, expect="dir",
    )
    stage = Path(tempfile.mkdtemp(prefix=f"{job_id}-", dir=str(staging)))
    return _canonical_local_path(stage, field="staging", must_exist=True, expect="dir")


def _validate_local_command(command: Sequence[str]) -> list[str]:
    """Validate the complete worker/postprocessor argv immediately before exec."""
    argv = [str(part) for part in command]
    if len(argv) < 2 or argv[0] != DEFAULT_WORKER_PYTHON:
        raise TriggerRefusal("local_executable_not_allowlisted")
    _fixed_posix_path(argv[0], DEFAULT_WORKER_PYTHON, "worker_python")
    if argv[1] == DEFAULT_WORKER_SCRIPT:
        if (
            len(argv) != 12
            or argv[2:5] != ["--domain-graph", "--max-domain-nodes", "529"]
            or argv[5] != "--output-dir" or argv[7] != "--canonical-export"
            or argv[9] != "--checkpoint-seq" or argv[11] != "--json"
        ):
            raise TriggerRefusal("unsafe_local_worker_argv")
        _fixed_posix_path(argv[1], DEFAULT_WORKER_SCRIPT, "worker_script")
        stage = _canonical_local_path(argv[6], field="staging", must_exist=True, expect="dir")
        canonical = _canonical_local_path(argv[8], field="canonical", must_exist=True, expect="file")
        checkpoint = _positive_int(argv[10], "checkpoint_seq")
        argv[6], argv[8], argv[10] = str(stage), str(canonical), str(checkpoint)
        return argv
    if argv[1] == DEFAULT_DOMAIN_POSTPROCESSOR_SCRIPT:
        if (
            len(argv) != 10 or argv[2] != "--cpg-arrow" or argv[4] != "--output"
            or argv[6] != "--checkpoint-seq" or argv[8] != "--canonical-export"
        ):
            raise TriggerRefusal("unsafe_local_postprocessor_argv")
        _fixed_posix_path(
            argv[1], DEFAULT_DOMAIN_POSTPROCESSOR_SCRIPT, "domain_postprocessor_script",
        )
        cpg = _fixed_posix_path(argv[3], DEFAULT_JETSON_CPG_ARROW, "cpg_arrow")
        output = _canonical_local_path(argv[5], field="postprocessor_output", expect="file")
        checkpoint = _positive_int(argv[7], "checkpoint_seq")
        canonical = _canonical_local_path(argv[9], field="canonical", must_exist=True, expect="file")
        argv[3], argv[5], argv[7], argv[9] = cpg, str(output), str(checkpoint), str(canonical)
        return argv
    raise TriggerRefusal("local_script_not_allowlisted")


def _run_local_command(command: Sequence[str], timeout: int) -> subprocess.CompletedProcess[str]:
    argv = _validate_local_command(command)
    worker_timeout = _process_timeout(timeout, maximum=3600, field="worker_timeout")
    repo = _validated_repo_root()
    return subprocess.run(
        argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        timeout=worker_timeout, check=False, cwd=str(repo), shell=False,
    )


def execute_remote_job(
    request: Mapping[str, Any], canonical_path: Path, *, job_dir: Path,
    jetson_host: str, jetson_ipc_dir: str, worker_python: str, worker_script: str,
    timeout: int, deliver: bool, azure_host: str, azure_ssh_key: str | None,
    ipc_dir: Path, memory_dir: Path,
) -> dict[str, Any]:
    """Run the unchanged worker in a per-job directory and validate its bytes."""
    if not JOB_ID.fullmatch(str(request.get("job_id"))):
        raise TriggerRefusal("invalid_job_id")
    jetson_host = _validate_jetson_host(jetson_host)
    remote_root = _validate_remote_jetson_root(jetson_ipc_dir)
    worker_python = _fixed_posix_path(worker_python, DEFAULT_WORKER_PYTHON, "worker_python")
    worker_script = _fixed_posix_path(worker_script, DEFAULT_WORKER_SCRIPT, "worker_script")
    canonical_path = _canonical_local_path(
        canonical_path, field="canonical", must_exist=True, expect="file",
    )
    job_dir = _canonical_local_path(job_dir, field="job", must_exist=True, expect="dir")
    checkpoint = _positive_int(request["generation"]["checkpoint_seq"], "checkpoint_seq")
    _require_hash(request["generation"]["canonical_export_sha256"], "canonical_export")
    job_id = str(request["job_id"])
    remote_job = f"{remote_root}/event_jobs/{job_id}"
    remote_output = f"{remote_job}/output"
    remote_canonical = f"{remote_job}/{CANONICAL_EXPORT_NAME}"
    _ssh_ok(jetson_host, (_REMOTE_MKDIR, "-p", "--", remote_output), timeout)
    temporary_canonical = remote_canonical + f".tmp.{os.getpid()}"
    _scp_to(jetson_host, canonical_path, temporary_canonical, timeout)
    _ssh_ok(jetson_host, (_REMOTE_MV, "-f", "--", temporary_canonical, remote_canonical), timeout)
    observed_canonical = _ssh_ok(
        jetson_host, (_REMOTE_SHA256SUM, "--", remote_canonical), timeout,
    ).stdout.split()[0].lower()
    if observed_canonical != request["generation"]["canonical_export_sha256"].lower():
        raise TriggerRefusal("remote_canonical_hash_mismatch")
    command = (
        worker_python, worker_script, "--domain-graph", "--max-domain-nodes", "529",
        "--output-dir", remote_output, "--canonical-export", remote_canonical,
        "--checkpoint-seq", str(checkpoint), "--json",
    )
    worker_proc = _ssh_command(jetson_host, command, timeout)
    if worker_proc.returncode != 0:
        raise WorkerFailure(f"cuda_worker_rc_{worker_proc.returncode}:{(worker_proc.stderr or worker_proc.stdout)[-800:]}")
    worker_result = _parse_worker_json(worker_proc.stdout)
    _validate_worker_result(worker_result, request)
    stage = _new_stage(job_dir, job_id)
    hashes = _pull_remote_artifacts(jetson_host, remote_output, stage, timeout)
    _assert_same_canonical(canonical_path, request["generation"])
    from scripts.ops.sync_jetson_leontief_cross_node import (
        validate_staged_jetson_artifacts,
        write_receipt_atomically,
    )
    receipt = validate_staged_jetson_artifacts(
        stage, expected_checkpoint=int(request["generation"]["checkpoint_seq"]),
        canonical_generation=request["generation"],
    )
    write_receipt_atomically(stage, receipt)
    delivery: dict[str, Any]
    if deliver:
        delivery = _deliver_stage(
            stage, canonical_path, request["generation"], host=azure_host,
            ssh_key=azure_ssh_key, timeout=timeout,
        )
        reader = _reader_check(ipc_dir, memory_dir, canonical_path)
    else:
        delivery = {"status": "STAGED_NOT_DELIVERED"}
        reader = {"status": "NOT_CHECKED_WITHOUT_DELIVERY"}
    return {
        "worker": {key: worker_result.get(key) for key in (
            "status", "backend", "generation_id", "snapshot_sha256", "checkpoint_seq",
            "canonical_export_sha256", "canonical_generation_bound", "row_count",
        )},
        "remote_job_dir": remote_job,
        "stage_dir": str(stage),
        "artifact_sha256": hashes,
        "receipt": receipt,
        "delivery": delivery,
        "vm_reader": reader,
    }


def execute_jetson_local_job(
    request: Mapping[str, Any], canonical_path: Path, *, job_dir: Path,
    worker_python: str, worker_script: str, timeout: int, deliver: bool,
    azure_host: str, azure_ssh_key: str | None,
    canonical_source_host: str, canonical_source_path: str,
    canonical_source_ssh_key: str | None,
    domain_postprocessor_script: str = DEFAULT_DOMAIN_POSTPROCESSOR_SCRIPT,
    cpg_arrow: str = DEFAULT_JETSON_CPG_ARROW, worker_timeout: int = 900,
) -> dict[str, Any]:
    """Run CUDA locally on Jetson; only VM2 source/delivery use outbound SSH."""
    if not JOB_ID.fullmatch(str(request.get("job_id"))):
        raise TriggerRefusal("invalid_job_id")
    worker_timeout = _process_timeout(worker_timeout, maximum=3600, field="worker_timeout")
    worker_python = _fixed_posix_path(worker_python, DEFAULT_WORKER_PYTHON, "worker_python")
    worker_script = _fixed_posix_path(worker_script, DEFAULT_WORKER_SCRIPT, "worker_script")
    domain_postprocessor_script = _fixed_posix_path(
        domain_postprocessor_script, DEFAULT_DOMAIN_POSTPROCESSOR_SCRIPT,
        "domain_postprocessor_script",
    )
    cpg_arrow = _fixed_posix_path(cpg_arrow, DEFAULT_JETSON_CPG_ARROW, "cpg_arrow")
    canonical_path = _canonical_local_path(
        canonical_path, field="canonical", must_exist=True, expect="file",
    )
    job_dir = _canonical_local_path(job_dir, field="job", must_exist=True, expect="dir")
    canonical_source_host = _canonical_source_vm2_host(canonical_source_host)
    canonical_source_path = _validate_remote_canonical_path(canonical_source_path)
    if canonical_source_ssh_key is not None:
        _ssh_key_options(canonical_source_ssh_key)
    if deliver:
        azure_host = _validate_azure_host(azure_host)
        if azure_ssh_key is not None:
            _ssh_key_options(azure_ssh_key)
    _validated_repo_root()
    checkpoint = _positive_int(request["generation"]["checkpoint_seq"], "checkpoint_seq")
    _require_hash(request["generation"]["canonical_export_sha256"], "canonical_export")
    job_id = str(request["job_id"])
    stage = _new_stage(job_dir, job_id)
    command = [
        worker_python, worker_script, "--domain-graph", "--max-domain-nodes", "529",
        "--output-dir", str(stage), "--canonical-export", str(canonical_path),
        "--checkpoint-seq", str(checkpoint), "--json",
    ]
    try:
        worker_proc = _run_local_command(command, worker_timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkerFailure(f"local_cuda_worker_exec_failed:{type(exc).__name__}") from exc
    if worker_proc.returncode != 0:
        raise WorkerFailure(
            f"local_cuda_worker_rc_{worker_proc.returncode}:"
            f"{(worker_proc.stderr or worker_proc.stdout)[-800:]}"
        )
    worker_result = _parse_worker_json(worker_proc.stdout)
    _validate_worker_result(worker_result, request)

    # The existing CUDA worker writes Arrow/SBF/priors.  The existing 29k CPG
    # postprocessor is the canonical-bound 8-operator domain-gap writer used
    # by the old Jetson unit; the transport validator requires exactly that
    # second artifact contract and must not be weakened.
    post_command = [
        worker_python, domain_postprocessor_script, "--cpg-arrow", cpg_arrow,
        "--output", str(stage / "domain_gap_hypotheses.json"),
        "--checkpoint-seq", str(checkpoint),
        "--canonical-export", str(canonical_path),
    ]
    try:
        post_proc = _run_local_command(post_command, worker_timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkerFailure(f"local_domain_postprocessor_exec_failed:{type(exc).__name__}") from exc
    if post_proc.returncode != 0:
        raise WorkerFailure(
            f"local_domain_postprocessor_rc_{post_proc.returncode}:"
            f"{(post_proc.stderr or post_proc.stdout)[-800:]}"
        )
    post_result = _parse_worker_json(post_proc.stdout)
    for field in ("generation_id", "snapshot_sha256", "canonical_export_sha256"):
        if str(post_result.get(field) or "").lower() != str(request["generation"][field]).lower():
            raise WorkerFailure(f"domain_postprocessor_{field}_mismatch")
    if int(post_result.get("checkpoint_seq") or 0) != int(request["generation"]["checkpoint_seq"]):
        raise WorkerFailure("domain_postprocessor_checkpoint_mismatch")
    if post_result.get("canonical_generation_bound") is not True:
        raise WorkerFailure("domain_postprocessor_unbound_generation")
    if post_result.get("all_8_operators_executed") is not True:
        raise WorkerFailure("domain_postprocessor_8op_incomplete")
    _assert_same_canonical(canonical_path, request["generation"])

    # Do not deliver a result if VM2 advanced while the local CUDA job ran.
    remote_hash = _remote_sha256(
        canonical_source_host,
        canonical_source_path,
        timeout, ssh_key=canonical_source_ssh_key,
    )
    if remote_hash != str(request["generation"]["canonical_export_sha256"]).lower():
        raise TriggerRefusal("stale_canonical_generation_on_vm2")

    hashes = {name: _sha256_file(stage / name) for name in ARTIFACT_FILES}
    from scripts.ops.sync_jetson_leontief_cross_node import (
        validate_staged_jetson_artifacts,
        write_receipt_atomically,
    )
    receipt = validate_staged_jetson_artifacts(
        stage, expected_checkpoint=int(request["generation"]["checkpoint_seq"]),
        canonical_generation=request["generation"],
    )
    write_receipt_atomically(stage, receipt)
    if deliver:
        try:
            delivery = _deliver_stage(
                stage, canonical_path, request["generation"], host=azure_host,
                ssh_key=azure_ssh_key, timeout=timeout, include_canonical=False,
            )
        except (subprocess.SubprocessError, RuntimeError) as exc:
            raise WorkerFailure(f"azure_delivery_failed:{type(exc).__name__}") from exc
        reader = {"status": "DELIVERY_HASH_READBACK_ONLY", "local_vm_reader": False}
    else:
        delivery = {"status": "STAGED_NOT_DELIVERED"}
        reader = {"status": "NOT_CHECKED_WITHOUT_DELIVERY"}
    return {
        "worker": {key: worker_result.get(key) for key in (
            "status", "backend", "solver_backend", "generation_id", "snapshot_sha256",
            "checkpoint_seq", "canonical_export_sha256", "canonical_generation_bound", "row_count",
        )},
        "domain_postprocessor": {key: post_result.get(key) for key in (
            "backend", "generation_id", "snapshot_sha256", "checkpoint_seq",
            "canonical_export_sha256", "canonical_generation_bound",
            "all_8_operators_executed", "node_count", "nnz",
        )},
        "local_job_dir": str(stage),
        "artifact_sha256": hashes,
        "canonical_source_hash_readback": remote_hash,
        "canonical_anchor_republished": False,
        "receipt": receipt,
        "delivery": delivery,
        "vm_reader": reader,
    }


WorkerCallable = Callable[[Mapping[str, Any], Path], Mapping[str, Any]]


def run_once(
    *, ipc_dir: Path, memory_dir: Path, canonical_export: Path, job_dir: Path,
    state_path: Path | None = None, execute: bool = False, deliver: bool = False,
    max_events: int = DEFAULT_MAX_EVENTS, graph_paths: Sequence[Path] = (),
    worker: WorkerCallable | None = None, jetson_host: str = DEFAULT_JETSON_HOST,
    jetson_ipc_dir: str = DEFAULT_JETSON_IPC_DIR, worker_python: str = DEFAULT_WORKER_PYTHON,
    worker_script: str = DEFAULT_WORKER_SCRIPT, ssh_timeout: int = 15,
    azure_host: str = "both", azure_ssh_key: str | None = None,
    mode: str = MODE_VM_REMOTE,
    canonical_source_host: str = DEFAULT_CANONICAL_SOURCE_HOST,
    canonical_source_path: str = DEFAULT_CANONICAL_SOURCE_PATH,
    canonical_source_ssh_key: str | None = None,
    domain_postprocessor_script: str = DEFAULT_DOMAIN_POSTPROCESSOR_SCRIPT,
    cpg_arrow: str = DEFAULT_JETSON_CPG_ARROW, worker_timeout: int = 900,
) -> dict[str, Any]:
    """Process one bounded batch and return an honest, machine-readable result."""
    ipc_dir = _canonical_local_path(ipc_dir, field="ipc", must_exist=True, expect="dir")
    memory_dir = _canonical_local_path(memory_dir, field="memory", must_exist=True, expect="dir")
    canonical_export = _canonical_local_path(canonical_export, field="canonical", expect="file")
    job_dir = _canonical_local_path(job_dir, field="job", expect="dir")
    state_path = _canonical_local_path(
        state_path if state_path is not None else job_dir / "state.json",
        field="state", expect="file",
    )
    graph_paths = tuple(
        _canonical_local_path(path, field="graph", expect="file") for path in graph_paths
    )
    _validated_repo_root()
    worker_python = _fixed_posix_path(worker_python, DEFAULT_WORKER_PYTHON, "worker_python")
    worker_script = _fixed_posix_path(worker_script, DEFAULT_WORKER_SCRIPT, "worker_script")
    domain_postprocessor_script = _fixed_posix_path(
        domain_postprocessor_script, DEFAULT_DOMAIN_POSTPROCESSOR_SCRIPT,
        "domain_postprocessor_script",
    )
    cpg_arrow = _fixed_posix_path(cpg_arrow, DEFAULT_JETSON_CPG_ARROW, "cpg_arrow")
    if deliver and not execute:
        raise TriggerRefusal("delivery_requires_execute")
    if mode not in EXECUTION_MODES:
        raise TriggerRefusal("invalid_execution_mode")
    worker_timeout = _process_timeout(worker_timeout, maximum=3600, field="worker_timeout")
    ssh_timeout = _process_timeout(ssh_timeout, field="ssh_timeout")
    if mode == MODE_JETSON_LOCAL:
        canonical_source_host = _canonical_source_vm2_host(canonical_source_host)
        canonical_source_path = _validate_remote_canonical_path(canonical_source_path)
    elif execute and worker is None:
        jetson_host = _validate_jetson_host(jetson_host)
        jetson_ipc_dir = _validate_remote_jetson_root(jetson_ipc_dir)
    if azure_ssh_key is not None:
        _ssh_key_options(azure_ssh_key)
    if canonical_source_ssh_key is not None:
        _ssh_key_options(canonical_source_ssh_key)
    if deliver:
        azure_host = _validate_azure_host(azure_host)
    job_dir.mkdir(parents=True, exist_ok=True)
    job_dir = _canonical_local_path(job_dir, field="job", must_exist=True, expect="dir")
    staging = _canonical_local_path(job_dir / "staging", field="staging", expect="dir")
    staging.mkdir(parents=True, exist_ok=True)
    _canonical_local_path(staging, field="staging", must_exist=True, expect="dir")
    with _local_lock(job_dir / ".trigger.lock"):
        canonical_fetch: dict[str, Any] | None = None
        if mode == MODE_JETSON_LOCAL:
            canonical, canonical_fetch = fetch_canonical_from_vm2(
                canonical_export, source_host=canonical_source_host,
                source_path=canonical_source_path, timeout=ssh_timeout,
                ssh_key=canonical_source_ssh_key,
            )
        else:
            canonical = _load_canonical(canonical_export)
        state = _load_state(state_path)
        events = collect_events(
            ipc_dir=ipc_dir, memory_dir=memory_dir, canonical=canonical,
            state=state, max_events=max_events, graph_paths=graph_paths,
            canonical_only=(mode == MODE_JETSON_LOCAL),
        )
        results: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        for event in events:
            previous = state["seen"].get(event.event_key)
            if previous and previous.get("event_hash") != event.event_hash:
                if event.kind in {"framework_observation", "graph_event"}:
                    raise TriggerRefusal(f"immutable_event_changed:{event.event_key}")
            same_generation = bool(
                previous
                and previous.get("event_hash") == event.event_hash
                and previous.get("generation_id") == canonical["generation_id"]
                and previous.get("canonical_export_sha256") == canonical["canonical_export_sha256"]
            )
            if same_generation and previous.get("status") in {"COMPLETED", "STAGED"}:
                if not (deliver and previous.get("status") == "STAGED"):
                    results.append({"job_id": previous.get("job_id"), "status": "DUPLICATE", "event_key": event.event_key})
                    continue
            if same_generation and previous.get("status") == "REQUESTED" and not execute:
                results.append({"job_id": previous.get("job_id"), "status": "DUPLICATE", "event_key": event.event_key})
                continue
            _assert_same_canonical(canonical_export, canonical)
            request, path, created = request_job(job_dir, event, canonical, mode=mode)
            job_id = str(request["job_id"])
            state["seen"][event.event_key] = {
                "event_hash": event.event_hash,
                "generation_id": canonical["generation_id"],
                "canonical_export_sha256": canonical["canonical_export_sha256"],
                "job_id": job_id,
                "status": request.get("status", "REQUESTED"),
                "recorded_at_ms": time.time_ns() // 1_000_000,
            }
            if not execute:
                results.append({"job_id": job_id, "status": "JOB_REQUESTED" if created else "DUPLICATE", "event_key": event.event_key, "request_sha256": request["request_sha256"]})
                continue
            attempts = int(request.get("attempts") or 0) + 1
            request = _update_job(path, request, attempts=attempts, status="RUNNING")
            try:
                if worker is not None:
                    outcome = dict(worker(request, canonical_export))
                elif mode == MODE_JETSON_LOCAL:
                    outcome = execute_jetson_local_job(
                        request, canonical_export, job_dir=job_dir,
                        worker_python=worker_python, worker_script=worker_script,
                        timeout=ssh_timeout, deliver=deliver, azure_host=azure_host,
                        azure_ssh_key=azure_ssh_key,
                        canonical_source_host=canonical_source_host,
                        canonical_source_path=canonical_source_path,
                        canonical_source_ssh_key=canonical_source_ssh_key,
                        domain_postprocessor_script=domain_postprocessor_script,
                        cpg_arrow=cpg_arrow, worker_timeout=worker_timeout,
                    )
                else:
                    outcome = execute_remote_job(
                        request, canonical_export, job_dir=job_dir,
                        jetson_host=jetson_host, jetson_ipc_dir=jetson_ipc_dir,
                        worker_python=worker_python, worker_script=worker_script,
                        timeout=ssh_timeout, deliver=deliver, azure_host=azure_host,
                        azure_ssh_key=azure_ssh_key, ipc_dir=ipc_dir, memory_dir=memory_dir,
                    )
                _assert_same_canonical(canonical_export, canonical)
                final_status = "COMPLETED" if deliver else "STAGED"
                request = _update_job(path, request, status=final_status, result=outcome, last_error=None)
                state["seen"][event.event_key].update({"status": final_status, "job_id": job_id})
                results.append({"job_id": job_id, "status": final_status, "event_key": event.event_key, "result": outcome})
            except (WorkerFailure, TriggerRefusal, OSError, ValueError) as exc:
                request = _update_job(path, request, status="FAILED", last_error=f"{type(exc).__name__}:{exc}"[-1200:])
                state["seen"][event.event_key].update({"status": "FAILED", "job_id": job_id})
                errors.append({"job_id": job_id, "event_key": event.event_key, "status": "WORKER_FAILED" if isinstance(exc, WorkerFailure) else "REFUSED", "error": f"{type(exc).__name__}:{exc}"[-1200:]})
                # A single unavailable Jetson must not cause a batch storm;
                # native VM services are independent and continue untouched.
                break
        if execute and not errors:
            state["canonical"] = dict(canonical)
        _save_state(state_path, state)
    if errors:
        status = "WORKER_FAILED" if any(item["status"] == "WORKER_FAILED" for item in errors) else "REFUSED"
        exit_code = 1 if status == "WORKER_FAILED" else 2
    elif not results:
        status, exit_code = "NO_NEW_EVENTS", 0
    else:
        status, exit_code = "OK", 0
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": mode,
        "status": status,
        "exit_code": exit_code,
        "generation": canonical,
        "canonical_fetch": canonical_fetch,
        "event_source_policy": (
            "canonical_generation_only_vm2_fetch"
            if mode == MODE_JETSON_LOCAL else "local_vm_event_sources"
        ),
        "events_seen": len(events),
        "jobs": results,
        "errors": errors,
        "native_cpu_untouched": True,
        "timer_used": False,
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=EXECUTION_MODES, default=MODE_VM_REMOTE)
    parser.add_argument("--ipc-dir", type=Path, default=Path(os.environ.get("SHADOW_IPC_DIR", "/srv/shadow/prod/ipc")))
    parser.add_argument("--memory-dir", type=Path, default=Path(os.environ.get("SHADOW_MEMORY_DIR", "/srv/shadow/prod/data/memory")))
    parser.add_argument("--canonical-export", type=Path, default=Path(os.environ.get("SHADOW_LEONTIEF_CANONICAL_EXPORT", "/srv/shadow/prod/ipc/jetson/canonical_vm_leontief_atlas_priors.arrow")))
    parser.add_argument("--job-dir", type=Path, default=None)
    parser.add_argument("--state-path", type=Path, default=None)
    parser.add_argument("--graph-path", type=Path, action="append", default=[])
    parser.add_argument("--max-events", type=int, default=DEFAULT_MAX_EVENTS)
    parser.add_argument("--poll-interval", type=float, default=5.0)
    parser.add_argument("--watch", action="store_true", help="Keep watching event sources; no timer unit is used")
    parser.add_argument("--execute", action="store_true", help="Enable CUDA execution; default only writes job requests")
    parser.add_argument("--deliver", action="store_true", help="Enable the existing validated Azure Arrow transport")
    parser.add_argument("--jetson-host", default=os.environ.get("SHADOW_JETSON_HOST", DEFAULT_JETSON_HOST))
    parser.add_argument("--jetson-ipc-dir", default=os.environ.get("SHADOW_JETSON_IPC_DIR", DEFAULT_JETSON_IPC_DIR))
    parser.add_argument("--worker-python", default=os.environ.get("SHADOW_JETSON_WORKER_PYTHON", DEFAULT_WORKER_PYTHON))
    parser.add_argument("--worker-script", default=os.environ.get("SHADOW_JETSON_WORKER_SCRIPT", DEFAULT_WORKER_SCRIPT))
    parser.add_argument("--ssh-timeout", type=int, default=int(os.environ.get("SHADOW_JETSON_SSH_TIMEOUT", "15")))
    parser.add_argument("--azure-host", default=os.environ.get("SHADOW_AZURE_HOST", "both"))
    parser.add_argument("--azure-ssh-key", default=os.environ.get("SHADOW_AZURE_SSH_KEY") or None)
    parser.add_argument("--canonical-source-host", default=os.environ.get("SHADOW_CANONICAL_SOURCE_HOST", DEFAULT_CANONICAL_SOURCE_HOST))
    parser.add_argument("--canonical-source-path", default=os.environ.get("SHADOW_CANONICAL_SOURCE_PATH", DEFAULT_CANONICAL_SOURCE_PATH))
    parser.add_argument("--canonical-source-ssh-key", default=os.environ.get("SHADOW_CANONICAL_SOURCE_SSH_KEY") or None)
    parser.add_argument("--domain-postprocessor-script", default=os.environ.get("SHADOW_JETSON_DOMAIN_POSTPROCESSOR", DEFAULT_DOMAIN_POSTPROCESSOR_SCRIPT))
    parser.add_argument("--cpg-arrow", default=os.environ.get("SHADOW_JETSON_CPG_ARROW", DEFAULT_JETSON_CPG_ARROW))
    parser.add_argument("--worker-timeout", type=int, default=int(os.environ.get("SHADOW_JETSON_WORKER_TIMEOUT", "900")))
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not 0.1 <= args.poll_interval <= 300.0:
        print(_canonical_json({"status": "REFUSED", "error": "invalid_poll_interval", "exit_code": 2}), flush=True)
        return 2
    job_dir = args.job_dir or (args.ipc_dir / "jetson" / "event_jobs")
    try:
        while True:
            try:
                result = run_once(
                    ipc_dir=args.ipc_dir, memory_dir=args.memory_dir,
                    canonical_export=args.canonical_export, job_dir=job_dir,
                    state_path=args.state_path, execute=args.execute, deliver=args.deliver,
                    max_events=args.max_events, graph_paths=args.graph_path,
                    jetson_host=args.jetson_host, jetson_ipc_dir=args.jetson_ipc_dir,
                    worker_python=args.worker_python, worker_script=args.worker_script,
                    ssh_timeout=args.ssh_timeout, azure_host=args.azure_host,
                    azure_ssh_key=args.azure_ssh_key,
                    mode=args.mode, canonical_source_host=args.canonical_source_host,
                    canonical_source_path=args.canonical_source_path,
                    canonical_source_ssh_key=args.canonical_source_ssh_key,
                    domain_postprocessor_script=args.domain_postprocessor_script,
                    cpg_arrow=args.cpg_arrow, worker_timeout=args.worker_timeout,
                )
                print(_canonical_json(result), flush=True)
                if not args.watch:
                    return int(result["exit_code"])
            except TriggerRefusal as exc:
                result = {"schema_version": SCHEMA_VERSION, "status": "REFUSED", "error": str(exc), "exit_code": 2, "native_cpu_untouched": True, "timer_used": False}
                print(_canonical_json(result), flush=True)
                if not args.watch:
                    return 2
            except (WorkerFailure, OSError, ValueError, sqlite3.Error) as exc:
                result = {"schema_version": SCHEMA_VERSION, "status": "WORKER_FAILED", "error": f"{type(exc).__name__}:{exc}", "exit_code": 1, "native_cpu_untouched": True, "timer_used": False}
                print(_canonical_json(result), flush=True)
                if not args.watch:
                    return 1
            if args.watch:
                time.sleep(args.poll_interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
