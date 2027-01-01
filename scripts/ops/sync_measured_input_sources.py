#!/usr/bin/env python3
"""VM1-only additive replication of VM2 measured-input source files.

This is deliberately independent of the generation-bound cross-node evidence
transport.  It copies only the verified-findings ledger, solver witnesses and
(when present) grounded false-positive decisions.  It never recomputes or
replaces priors, never promotes an evidence tier and never publishes E2/E3.

SSH is non-interactive and uses the dedicated VM2 private-VNet identity.  Every
remote source is size-bounded and hashed before and after a bounded transfer;
the transferred bytes must match both remote hashes.  Local writes happen only
after all required sources have been fetched and parsed.  Ledger appends use
the canonical multi-graph ledger lock and contain only previously absent
canonical_finding_key values.  JSON merges keep every existing local value.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, Iterable, Optional

from edge_memory.sync_unified_multi_graph import _verified_findings_ledger_lock


SCHEMA_VERSION = "ersin5-vm1-measured-source-replication-v1"
VM2_PRIVATE_DESTINATION = "azureuser@10.40.1.4"
DEFAULT_SSH_KEY = Path("/home/azureuser/.ssh/shadow_cross_node_ed25519")
DEFAULT_REMOTE_ROOT = PurePosixPath("/srv/shadow/prod")
DEFAULT_MEMORY_DIR = Path("/srv/shadow/prod/data/memory")
DEFAULT_IPC_DIR = Path("/srv/shadow/prod/ipc")
RECEIPT_FILENAME = "measured_input_source_sync_receipt.json"
DEFAULT_MAX_SOURCE_BYTES = 16 * 1024 * 1024
DEFAULT_SSH_TIMEOUT_SECONDS = 45
DEFAULT_SSH_CONNECT_TIMEOUT_SECONDS = 15
_SSH_EXECUTABLE = "/usr/bin/ssh"


@dataclass(frozen=True)
class SourceSpec:
    name: str
    relative_path: PurePosixPath
    destination: str
    required: bool
    merge_kind: str
    collection_key: str = ""

    def staged_path(self, root: Path) -> Path:
        return root.joinpath(*self.relative_path.parts)

    def local_path(self, memory_dir: Path, ipc_dir: Path) -> Path:
        base = memory_dir if self.destination == "memory" else ipc_dir
        return base / self.relative_path.name


SOURCE_SPECS = (
    SourceSpec(
        "verified_findings_ledger",
        PurePosixPath("data/memory/verified_findings_ledger.jsonl"),
        "memory",
        True,
        "ledger",
    ),
    SourceSpec(
        "solver_witnesses",
        PurePosixPath("ipc/solver_witnesses.json"),
        "ipc",
        True,
        "json",
        "witnesses",
    ),
    SourceSpec(
        "grounded_false_positive_decisions",
        PurePosixPath("ipc/grounded_false_positive_decisions.json"),
        "ipc",
        False,
        "json",
        "decisions",
    ),
)


# The probe itself enforces the byte limit while hashing.  The transfer reads
# at most limit+1 bytes, so a source growing after the probe cannot produce an
# unbounded local capture.  Both programs run through the remote default shell
# by OpenSSH; the local subprocess always uses shell=False and quoted arguments.
_REMOTE_PROBE = r"""
import hashlib,json,os,stat,sys
p=sys.argv[1]
limit=int(sys.argv[2])
try:
    st=os.stat(p)
    if not stat.S_ISREG(st.st_mode):
        raise ValueError('source_not_regular_file')
    if st.st_size > limit:
        raise ValueError('source_size_limit_exceeded')
    h=hashlib.sha256()
    total=0
    with open(p,'rb') as f:
        while True:
            chunk=f.read(min(65536,limit+1-total))
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise ValueError('source_size_limit_exceeded_during_read')
            h.update(chunk)
    print(json.dumps({'exists':True,'size':total,'sha256':h.hexdigest()},sort_keys=True))
except FileNotFoundError:
    print(json.dumps({'exists':False},sort_keys=True))
"""

_REMOTE_TRANSFER = r"""
import sys
p=sys.argv[1]
limit=int(sys.argv[2])
with open(p,'rb') as f:
    data=f.read(limit+1)
sys.stdout.buffer.write(data)
"""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_local_path(path: Path) -> Path:
    """Contain local writes in the repo, canonical prod root or temp dir."""
    candidate = Path(path)
    if not candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError("unsafe_local_output_path")
    for component in (candidate, *candidate.parents):
        if component.is_symlink():
            raise ValueError("symlink_local_output_path")
    resolved = candidate.resolve()
    roots = (
        Path("/srv/shadow/prod").resolve(),
        Path(__file__).resolve().parents[2],
        Path(tempfile.gettempdir()).resolve(),
    )
    if not any(resolved == root or resolved.is_relative_to(root) for root in roots):
        raise ValueError("local_output_outside_allowlist")
    return resolved


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non_finite_json_number:{value}")


def _json_loads(data: bytes) -> Any:
    return json.loads(data.decode("utf-8"), parse_constant=_reject_json_constant)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path = _safe_local_path(Path(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    old_mode = None
    try:
        old_mode = stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        pass
    fd, tmp_name = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    tmp_path = _safe_local_path(Path(tmp_name))
    try:
        if old_mode is not None:
            os.chmod(tmp_path, old_mode)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    data = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    _atomic_write_bytes(path, data)


def _bounded_stderr(result: subprocess.CompletedProcess) -> str:
    raw = result.stderr or b""
    if isinstance(raw, str):
        return raw[-4096:]
    return raw.decode("utf-8", errors="replace")[-4096:]


def _validated_timeout(value: int, *, minimum: int, maximum: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{field}_out_of_bounds")
    return value


def _ssh_base_command(ssh_key: Path, connect_timeout: int) -> list[str]:
    connect_timeout = _validated_timeout(
        connect_timeout, minimum=1, maximum=60, field="ssh_connect_timeout",
    )
    return [
        _SSH_EXECUTABLE,
        "-T",
        "-n",
        "-i",
        str(ssh_key),
        "-o",
        "BatchMode=yes",
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "ConnectionAttempts=1",
        "-o",
        f"ConnectTimeout={connect_timeout}",
        "-o",
        "ServerAliveInterval=5",
        "-o",
        "ServerAliveCountMax=3",
        "-o",
        "LogLevel=ERROR",
        "--",
        VM2_PRIVATE_DESTINATION,
    ]


def _remote_source_path(raw: PurePosixPath) -> str:
    value = str(raw)
    path = PurePosixPath(value)
    allowed = {
        str(DEFAULT_REMOTE_ROOT / spec.relative_path)
        for spec in SOURCE_SPECS
    }
    if (
        not value.startswith("/") or ".." in path.parts
        or any(ch.isspace() for ch in value) or "\x00" in value
        or value not in allowed
    ):
        raise ValueError("unsafe_remote_source_path")
    return value


def _remote_command_line(command: Iterable[str]) -> str:
    """Allow only the fixed remote Python probe/transfer operations."""
    argv = [str(part) for part in command]
    if len(argv) != 5 or argv[0] != "/usr/bin/python3" or argv[1] != "-c":
        raise ValueError("unsafe_remote_python_argv")
    if argv[2] not in {_REMOTE_PROBE, _REMOTE_TRANSFER}:
        raise ValueError("remote_program_not_allowlisted")
    path = _remote_source_path(PurePosixPath(argv[3]))
    try:
        limit = int(argv[4])
    except ValueError as exc:
        raise ValueError("invalid_remote_source_limit") from exc
    if limit < 1 or limit > 64 * 1024 * 1024:
        raise ValueError("invalid_remote_source_limit")
    return shlex.join([argv[0], argv[1], argv[2], path, str(limit)])


def _run_ssh(
    remote_command: Iterable[str],
    *,
    ssh_key: Path,
    connect_timeout: int,
    timeout: int,
    stdout: Any = subprocess.PIPE,
    runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
) -> subprocess.CompletedProcess:
    timeout = _validated_timeout(timeout, minimum=5, maximum=300, field="ssh_timeout")
    command = _ssh_base_command(ssh_key, connect_timeout) + [_remote_command_line(remote_command)]
    env = dict(os.environ)
    env.update({
        "PAGER": "cat",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
        "CI": "true",
        "AZURE_CORE_OUTPUT": "json",
    })
    call = runner or subprocess.run
    try:
        result = call(
            command,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
            env=env,
            start_new_session=(os.name == "posix"),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ssh_timeout_after_{timeout}s") from exc
    if result.returncode != 0:
        raise RuntimeError(f"ssh_exit_{result.returncode}:{_bounded_stderr(result)}")
    return result


def _remote_probe(
    remote_path: PurePosixPath,
    *,
    ssh_key: Path,
    connect_timeout: int,
    timeout: int,
    max_source_bytes: int,
    runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
) -> Dict[str, Any]:
    command = [
        "/usr/bin/python3", "-c", _REMOTE_PROBE,
        str(remote_path), str(int(max_source_bytes)),
    ]
    result = _run_ssh(
        command,
        ssh_key=ssh_key,
        connect_timeout=connect_timeout,
        timeout=timeout,
        runner=runner,
    )
    try:
        observation = json.loads(result.stdout.decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise RuntimeError("invalid_remote_probe_response") from exc
    if not isinstance(observation, dict) or not isinstance(observation.get("exists"), bool):
        raise RuntimeError("invalid_remote_probe_schema")
    if observation["exists"]:
        size = observation.get("size")
        digest = str(observation.get("sha256") or "")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0 or size > max_source_bytes:
            raise RuntimeError("invalid_remote_probe_size")
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise RuntimeError("invalid_remote_probe_sha256")
    return observation


def fetch_remote_source(
    spec: SourceSpec,
    *,
    remote_root: PurePosixPath,
    staged_root: Path,
    ssh_key: Path = DEFAULT_SSH_KEY,
    connect_timeout: int = DEFAULT_SSH_CONNECT_TIMEOUT_SECONDS,
    timeout: int = DEFAULT_SSH_TIMEOUT_SECONDS,
    max_source_bytes: int = DEFAULT_MAX_SOURCE_BYTES,
    runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
) -> Dict[str, Any]:
    """Fetch one source with remote-before/after and local transfer hashes."""
    if remote_root != DEFAULT_REMOTE_ROOT:
        raise ValueError("canonical_vm2_remote_root_required")
    remote_path = remote_root / spec.relative_path
    before = _remote_probe(
        remote_path,
        ssh_key=ssh_key,
        connect_timeout=connect_timeout,
        timeout=timeout,
        max_source_bytes=max_source_bytes,
        runner=runner,
    )
    observation: Dict[str, Any] = {
        "source_name": spec.name,
        "remote_path": str(remote_path),
        "required": spec.required,
        "transport": "openssh_batch_identities_only",
    }
    if not before["exists"]:
        observation.update({"status": "SOURCE_ABSENT", "source_exists": False})
        return observation

    staged_path = spec.staged_path(staged_root)
    staged_path.parent.mkdir(parents=True, exist_ok=True)
    transfer_command = [
        "/usr/bin/python3", "-c", _REMOTE_TRANSFER,
        str(remote_path), str(int(max_source_bytes)),
    ]
    with staged_path.open("wb") as handle:
        _run_ssh(
            transfer_command,
            ssh_key=ssh_key,
            connect_timeout=connect_timeout,
            timeout=timeout,
            stdout=handle,
            runner=runner,
        )
        handle.flush()
        os.fsync(handle.fileno())
    transferred_size = staged_path.stat().st_size
    if transferred_size > max_source_bytes:
        raise RuntimeError(f"transferred_source_size_limit_exceeded:{spec.name}")
    transferred_sha256 = _sha256_file(staged_path)
    after = _remote_probe(
        remote_path,
        ssh_key=ssh_key,
        connect_timeout=connect_timeout,
        timeout=timeout,
        max_source_bytes=max_source_bytes,
        runner=runner,
    )
    if not after["exists"]:
        raise RuntimeError(f"remote_source_disappeared_after_transfer:{spec.name}")
    if before["sha256"] != after["sha256"] or before["size"] != after["size"]:
        raise RuntimeError(f"remote_source_changed_during_transfer:{spec.name}")
    if transferred_sha256 != before["sha256"] or transferred_size != before["size"]:
        raise RuntimeError(f"local_transfer_hash_mismatch:{spec.name}")
    observation.update(
        {
            "status": "FETCHED",
            "source_exists": True,
            "source_size_bytes": before["size"],
            "source_sha256_before": before["sha256"],
            "source_sha256_after": after["sha256"],
            "transferred_sha256": transferred_sha256,
        }
    )
    return observation


def _ledger_records(path: Path, *, remote: bool) -> tuple[list[Dict[str, Any]], int]:
    records: list[Dict[str, Any]] = []
    missing_keys = 0
    if not path.is_file():
        return records, missing_keys
    raw = path.read_bytes()
    for line_number, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = _json_loads(line)
        except (UnicodeError, ValueError) as exc:
            if remote:
                raise ValueError(f"invalid_remote_ledger_line:{line_number}") from exc
            continue
        if not isinstance(record, dict):
            if remote:
                raise ValueError(f"remote_ledger_record_not_object:{line_number}")
            continue
        if not str(record.get("canonical_finding_key") or "").strip():
            missing_keys += 1
            if remote:
                continue
        records.append(record)
    return records, missing_keys


def _merge_ledger(source_path: Path, local_path: Path) -> Dict[str, Any]:
    remote_records, missing_keys = _ledger_records(source_path, remote=True)
    local_path.parent.mkdir(parents=True, exist_ok=True)
    with _verified_findings_ledger_lock(local_path):
        local_existed_before = local_path.is_file()
        local_bytes_before = local_path.read_bytes() if local_path.is_file() else b""
        local_records, _ = _ledger_records(local_path, remote=False)
        seen = {
            str(record.get("canonical_finding_key") or "").strip()
            for record in local_records
            if str(record.get("canonical_finding_key") or "").strip()
        }
        append_records: list[Dict[str, Any]] = []
        duplicates = 0
        for record in remote_records:
            key = str(record.get("canonical_finding_key") or "").strip()
            if not key:
                continue
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            append_records.append(record)
        if append_records:
            payload = b""
            if local_bytes_before and not local_bytes_before.endswith(b"\n"):
                payload += b"\n"
            payload += b"".join(
                (json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
                for record in append_records
            )
            with local_path.open("ab") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
        readback_exists = local_path.is_file()
        readback = local_path.read_bytes() if readback_exists else b""
        records_after, _ = _ledger_records(local_path, remote=False)
        if not readback.startswith(local_bytes_before):
            raise RuntimeError("local_ledger_prefix_readback_mismatch")
        return {
            "status": "APPENDED" if append_records else "UNCHANGED",
            "local_sha256_before": _sha256_bytes(local_bytes_before) if local_existed_before else None,
            "local_sha256_readback": _sha256_bytes(readback) if readback_exists else None,
            "records_before": len(local_records),
            "records_after": len(records_after),
            "records_appended": len(append_records),
            "duplicate_canonical_finding_keys": duplicates,
            "remote_records_missing_canonical_finding_key": missing_keys,
            "evidence_tier_promotions": 0,
        }


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _list_item_identity(value: Any) -> str:
    if isinstance(value, dict):
        for field in ("witness_id", "decision_id", "canonical_finding_key", "id"):
            identity = str(value.get(field) or "").strip()
            if identity:
                return field + ":" + identity
    return "json:" + _canonical_json(value)


def _merge_list_additively(local: list[Any], remote: list[Any], stats: Dict[str, int]) -> list[Any]:
    merged = copy.deepcopy(local)
    seen = {_list_item_identity(item) for item in merged}
    for item in remote:
        identity = _list_item_identity(item)
        if identity in seen:
            stats["duplicate_list_items"] += 1
            continue
        seen.add(identity)
        merged.append(copy.deepcopy(item))
        stats["list_items_appended"] += 1
    return merged


def _merge_json_values(local: Any, remote: Any, stats: Dict[str, int]) -> Any:
    if isinstance(local, dict) and isinstance(remote, dict):
        merged = copy.deepcopy(local)
        for key, remote_value in remote.items():
            if key not in merged:
                merged[key] = copy.deepcopy(remote_value)
                stats["object_keys_added"] += 1
            elif isinstance(merged[key], dict) and isinstance(remote_value, dict):
                merged[key] = _merge_json_values(merged[key], remote_value, stats)
            elif isinstance(merged[key], list) and isinstance(remote_value, list):
                merged[key] = _merge_list_additively(merged[key], remote_value, stats)
            # Existing scalar/conflicting values are deliberately local-wins.
        return merged
    if isinstance(local, list) and isinstance(remote, list):
        return _merge_list_additively(local, remote, stats)
    raise ValueError("json_root_type_mismatch")


def _collection_count(payload: Any, collection_key: str) -> int:
    if isinstance(payload, list):
        return len(payload)
    if isinstance(payload, dict) and isinstance(payload.get(collection_key), list):
        return len(payload[collection_key])
    return 0


def _merge_json_source(source_path: Path, local_path: Path, collection_key: str) -> Dict[str, Any]:
    source_bytes = source_path.read_bytes()
    remote_payload = _json_loads(source_bytes)
    local_existed_before = local_path.is_file()
    local_bytes_before = local_path.read_bytes() if local_path.is_file() else b""
    if not local_bytes_before:
        _atomic_write_bytes(local_path, source_bytes)
        records_before = 0
        stats = {"list_items_appended": _collection_count(remote_payload, collection_key), "duplicate_list_items": 0, "object_keys_added": 0}
    else:
        local_payload = _json_loads(local_bytes_before)
        records_before = _collection_count(local_payload, collection_key)
        stats = {"list_items_appended": 0, "duplicate_list_items": 0, "object_keys_added": 0}
        merged = _merge_json_values(local_payload, remote_payload, stats)
        if stats["list_items_appended"] or stats["object_keys_added"]:
            _atomic_write_json(local_path, merged)
    readback_bytes = local_path.read_bytes()
    readback_payload = _json_loads(readback_bytes)
    records_after = _collection_count(readback_payload, collection_key)
    changed = bool(stats["list_items_appended"] or stats["object_keys_added"])
    return {
        "status": "ADDED" if not local_existed_before else ("APPENDED" if changed else "UNCHANGED"),
        "local_sha256_before": _sha256_bytes(local_bytes_before) if local_existed_before else None,
        "local_sha256_readback": _sha256_bytes(readback_bytes),
        "records_before": records_before,
        "records_after": records_after,
        "records_appended": max(0, records_after - records_before),
        "duplicate_list_items": stats["duplicate_list_items"],
        "object_keys_added": stats["object_keys_added"],
        "local_values_overwritten": 0,
    }


def _base_receipt() -> Dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "receipt_id": "",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "evidence_class": "E1_OPERATIONAL_REPLICATION_ONLY",
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
        "local_priors_modified": False,
        "evidence_tier_promotions": 0,
        "cross_node_evidence_transport_triggered": False,
        "trigger_independent_of_generation_bound_evidence_transport": True,
    }


def merge_staged_sources(
    *,
    staged_root: Path,
    memory_dir: Path,
    ipc_dir: Path,
    manifest_path: Path,
    source_observations: Optional[Dict[str, Dict[str, Any]]] = None,
    max_source_bytes: int = DEFAULT_MAX_SOURCE_BYTES,
) -> Dict[str, Any]:
    """Merge already hash-verified source bytes; also used by offline fixtures."""
    observations = source_observations or {}
    staged_paths: Dict[str, Path] = {}
    # Preflight every required source and every existing local JSON document
    # before the first additive write.  No production path is used by tests.
    for spec in SOURCE_SPECS:
        source_path = spec.staged_path(staged_root)
        if not source_path.is_file():
            if spec.required:
                raise FileNotFoundError(f"missing_required_staged_source:{spec.name}")
            continue
        if source_path.stat().st_size > max_source_bytes:
            raise ValueError(f"staged_source_size_limit_exceeded:{spec.name}")
        actual_staged_sha = _sha256_file(source_path)
        observation = observations.get(spec.name) or {}
        for field in ("source_sha256_before", "source_sha256_after", "transferred_sha256"):
            declared = observation.get(field)
            if declared is not None and declared != actual_staged_sha:
                raise RuntimeError(f"staged_source_hash_binding_mismatch:{spec.name}:{field}")
        if spec.merge_kind == "ledger":
            _ledger_records(source_path, remote=True)
        else:
            _json_loads(source_path.read_bytes())
            local_path = spec.local_path(memory_dir, ipc_dir)
            if local_path.is_file():
                _json_loads(local_path.read_bytes())
        staged_paths[spec.name] = source_path

    source_reports: Dict[str, Dict[str, Any]] = {}
    for spec in SOURCE_SPECS:
        local_path = spec.local_path(memory_dir, ipc_dir)
        observation = dict(observations.get(spec.name) or {})
        source_path = staged_paths.get(spec.name)
        if source_path is None:
            source_reports[spec.name] = {
                **observation,
                "status": "SOURCE_ABSENT",
                "required": spec.required,
                "local_path": str(local_path),
                "local_sha256_readback": _sha256_file(local_path) if local_path.is_file() else None,
                "records_appended": 0,
            }
            continue
        actual_staged_sha = _sha256_file(source_path)
        observation.setdefault("source_sha256_before", actual_staged_sha)
        observation.setdefault("source_sha256_after", actual_staged_sha)
        observation.setdefault("transferred_sha256", actual_staged_sha)
        observation.setdefault("source_size_bytes", source_path.stat().st_size)
        observation.setdefault("remote_path", str(source_path))
        if spec.merge_kind == "ledger":
            merge_report = _merge_ledger(source_path, local_path)
        else:
            merge_report = _merge_json_source(source_path, local_path, spec.collection_key)
        source_reports[spec.name] = {
            **observation,
            **merge_report,
            "required": spec.required,
            "local_path": str(local_path),
        }

    receipt = _base_receipt()
    receipt.update(
        {
            "status": "SUCCESS",
            "source_host": VM2_PRIVATE_DESTINATION if source_observations is not None else "offline_staged_sources",
            "manifest_path": str(manifest_path),
            "sources": source_reports,
            "counts": {
                name: {
                    key: report.get(key)
                    for key in ("records_before", "records_after", "records_appended")
                    if key in report
                }
                for name, report in source_reports.items()
            },
        }
    )
    identity_payload = {"sources": source_reports, "counts": receipt["counts"], "schema_version": SCHEMA_VERSION}
    receipt["receipt_id"] = _sha256_bytes(_canonical_json(identity_payload).encode("utf-8"))
    _atomic_write_json(manifest_path, receipt)
    return receipt


def run_replication(
    *,
    memory_dir: Path = DEFAULT_MEMORY_DIR,
    ipc_dir: Path = DEFAULT_IPC_DIR,
    manifest_path: Optional[Path] = None,
    remote_root: PurePosixPath = DEFAULT_REMOTE_ROOT,
    ssh_key: Path = DEFAULT_SSH_KEY,
    connect_timeout: int = DEFAULT_SSH_CONNECT_TIMEOUT_SECONDS,
    ssh_timeout: int = DEFAULT_SSH_TIMEOUT_SECONDS,
    max_source_bytes: int = DEFAULT_MAX_SOURCE_BYTES,
) -> Dict[str, Any]:
    if memory_dir != DEFAULT_MEMORY_DIR or ipc_dir != DEFAULT_IPC_DIR:
        raise ValueError("canonical_vm1_layout_required")
    if remote_root != DEFAULT_REMOTE_ROOT:
        raise ValueError("canonical_vm2_remote_root_required")
    if ssh_key != DEFAULT_SSH_KEY or ssh_key.is_symlink():
        raise ValueError("dedicated_vm2_ssh_key_required")
    if not ssh_key.is_file():
        raise FileNotFoundError(f"dedicated_ssh_key_missing:{ssh_key}")
    if max_source_bytes < 1 or max_source_bytes > 64 * 1024 * 1024:
        raise ValueError("max_source_bytes_out_of_bounds")
    receipt_path = manifest_path or (ipc_dir / RECEIPT_FILENAME)
    ipc_dir.mkdir(parents=True, exist_ok=True)
    observations: Dict[str, Dict[str, Any]] = {}
    staging_parent = Path(tempfile.mkdtemp(prefix=".measured-source-sync-", dir=str(ipc_dir)))
    os.chmod(staging_parent, 0o700)
    try:
        for spec in SOURCE_SPECS:
            observation = fetch_remote_source(
                spec,
                remote_root=remote_root,
                staged_root=staging_parent,
                ssh_key=ssh_key,
                connect_timeout=connect_timeout,
                timeout=ssh_timeout,
                max_source_bytes=max_source_bytes,
            )
            observations[spec.name] = observation
            if not observation["source_exists"] and spec.required:
                raise FileNotFoundError(f"required_remote_source_missing:{spec.name}")
        return merge_staged_sources(
            staged_root=staging_parent,
            memory_dir=memory_dir,
            ipc_dir=ipc_dir,
            manifest_path=receipt_path,
            source_observations=observations,
            max_source_bytes=max_source_bytes,
        )
    except Exception as exc:
        failure = _base_receipt()
        failure.update(
            {
                "status": "ERROR",
                "error_type": type(exc).__name__,
                "error": str(exc)[:1000],
                "source_host": VM2_PRIVATE_DESTINATION,
                "sources": observations,
            }
        )
        failure["receipt_id"] = "error-" + uuid.uuid4().hex
        _atomic_write_json(receipt_path, failure)
        raise
    finally:
        shutil.rmtree(staging_parent, ignore_errors=True)


def _bounded_int(minimum: int, maximum: int) -> Callable[[str], int]:
    def parse(value: str) -> int:
        parsed = int(value)
        if parsed < minimum or parsed > maximum:
            raise argparse.ArgumentTypeError(f"expected {minimum}..{maximum}")
        return parsed

    return parse


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory-dir", type=Path, default=DEFAULT_MEMORY_DIR)
    parser.add_argument("--ipc-dir", type=Path, default=DEFAULT_IPC_DIR)
    parser.add_argument("--manifest-path", type=Path)
    parser.add_argument("--remote-root", type=PurePosixPath, default=DEFAULT_REMOTE_ROOT)
    parser.add_argument("--ssh-key", type=Path, default=DEFAULT_SSH_KEY)
    parser.add_argument("--ssh-connect-timeout", type=_bounded_int(1, 60), default=DEFAULT_SSH_CONNECT_TIMEOUT_SECONDS)
    parser.add_argument("--ssh-timeout", type=_bounded_int(5, 300), default=DEFAULT_SSH_TIMEOUT_SECONDS)
    parser.add_argument("--max-source-bytes", type=_bounded_int(1, 64 * 1024 * 1024), default=DEFAULT_MAX_SOURCE_BYTES)
    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        receipt = run_replication(
            memory_dir=args.memory_dir,
            ipc_dir=args.ipc_dir,
            manifest_path=args.manifest_path,
            remote_root=args.remote_root,
            ssh_key=args.ssh_key,
            connect_timeout=args.ssh_connect_timeout,
            ssh_timeout=args.ssh_timeout,
            max_source_bytes=args.max_source_bytes,
        )
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc), "E2": 0, "E3": 0, "full_loop_accepted": False}), file=sys.stderr)
        return 1
    print(json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
