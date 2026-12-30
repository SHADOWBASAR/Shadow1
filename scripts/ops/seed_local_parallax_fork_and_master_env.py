#!/usr/bin/env python3
"""PKG-153B: offline local-fork warmup, master-env and patched-control staging.

The default invocation performs three bounded operations:

1. Resolve package/shared-object IDs only from the canonical registry and existing
   hydration catalogs, then issue read-only LedgerService/GetObject calls against
   http://127.0.0.1:9002. GetObject can warm the fork's rpc_store; this script never
   submits or simulates a transaction and never calls a public RPC endpoint.
2. Select the largest stable, non-empty env.bin below
   /srv/shadow/prod/movy_runs/*/output_latest and atomically stage it to the
   persistent and shared-memory master paths without shrinking either destination.
3. Verify real source diffs and invoke stage_patched_control_package.py for six
   allowlisted targets. Missing patched_src directories are explicit skips, not
   fabricated patches or successful controls.

--dry-run performs reads, hashing, validation and planning only. It does not open a
network connection, invoke the stager, create directories, write receipts or replace
files. Exit codes: 0 = no blockers (explicit skips are allowed), 1 = blocked/failed,
2 = invalid CLI usage. The JSON report is always written to stdout; non-dry runs also
write it atomically to the receipt path, including partial-failure diagnostics.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

# Do not create __pycache__ artifacts beside owned sources, including in dry runs.
sys.dont_write_bytecode = True
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.ops import stage_patched_control_package as control_stager
from scripts.ops import verify_e2_ptb_on_parallax_9005 as parallax
from scripts.ops.install_and_sync_sui_protocols import (
    CANONICAL_17_SUI_PROTOCOLS,
    resolve_protocol_slug,
)
from src.sui_audit_workflow.azure_paths import (
    resolve_movy_runs_dir as _resolve_shared_movy_runs_dir,
)


DEFAULT_RPC_ENDPOINT = "http://127.0.0.1:9002"
DEFAULT_IPC_ROOT = Path("/srv/shadow/prod/ipc")
DEFAULT_RUNS_ROOT = Path("/srv/shadow/prod/movy_runs")
DEFAULT_MASTER_ENV = Path("/srv/shadow/prod/hydrated_master_snapshot/env.bin")
DEFAULT_SHM_ENV = Path("/dev/shm/shadow/master_env.bin")
DEFAULT_MOVE_TARGETS_ROOT = Path("/srv/shadow/ref/move_targets")
DEFAULT_DATA_ROOT = Path("/srv/shadow/prod/data")
DEFAULT_RECEIPT = DEFAULT_IPC_ROOT / "parallax_9002_seed_receipt.json"
DEFAULT_CHECKPOINT = control_stager.DEFAULT_CHECKPOINT
DEFAULT_MIN_ENV_BYTES = 1_048_576
MAX_CATALOG_BYTES = 64 * 1024 * 1024
DIFF_LIST_LIMIT = 100
HASH_CHUNK_BYTES = 8 * 1024 * 1024
PATCHED_TARGETS = (
    "cetus_clmm",
    "scallop_protocol",
    "suilend",
    "navi_prime",
    "deepbook",
    "pyth_oracle",
)
ARTIFACT_SUFFIXES = frozenset({".move", ".mv", ".toml", ".json"})

# Verified NOT_FOUND both on the local fork and through read-only mainnet
# LedgerService/GetObject at this checkpoint.  These IDs remain visible as
# historical evidence, but must not block a live warmup or be relabeled as
# warmed.  Any other missing object remains fail-closed.
WARMUP_UNRESOLVED_OBJECT_IDS = frozenset({
    "0x0688081e78440262a5841d707f99b88a7d01f933106f4e45689e3c6b963d48f6",
    "0x22ebd90555c6334525a1929f950f852777030037067169e5082a9b9566e2230f",
    "0x91bf63da7702f346914d79d9687b576577b3be838f217a660271066926637302",
    "0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381",
    "0x9e06196b4d3e3f5b20008360b3d7a0c1b4713a40a9c33b419b4c6f59e0d12a7e",
    "0xbfd4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3",
})


def _warmup_unresolved_ids(checkpoint: int) -> frozenset[str]:
    return WARMUP_UNRESOLVED_OBJECT_IDS if int(checkpoint) == DEFAULT_CHECKPOINT else frozenset()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _bounded(value: object, limit: int = 400) -> str:
    return " ".join(str(value or "").split())[:limit]


def _error_text(exc: BaseException) -> str:
    return f"{type(exc).__name__}:{_bounded(exc)}"


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return parsed


def _nonnegative_int(value: str) -> int:
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return parsed


def _positive_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("must be finite and positive")
    return parsed


def _resolved_within(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


def _normalize_object_id(raw: object) -> str:
    value = str(raw or "").strip()
    decoded = parallax.decode_sui_address_32(value)
    if decoded == b"\x00" * 32:
        raise ValueError("zero_object_id_rejected")
    return "0x" + decoded.hex()


def _verify_hydration_receipt_payload(
    payload: Mapping[str, Any], expected_checkpoint: int
) -> tuple[bool, str]:
    """Verify the existing Movy hydration-receipt canonical digest preimage."""
    try:
        checkpoint = int(payload.get("checkpoint"))
    except (TypeError, ValueError):
        return False, "invalid_checkpoint"
    if checkpoint != expected_checkpoint:
        return False, f"checkpoint_mismatch:{checkpoint}!={expected_checkpoint}"
    rpc_url = str(payload.get("rpc_url") or "").strip()
    if not rpc_url:
        return False, "missing_rpc_url"
    raw_objects = payload.get("hydrated_objects")
    if not isinstance(raw_objects, list) or not raw_objects:
        return False, "empty_hydrated_objects"
    entries: list[tuple[str, int, str]] = []
    for item in raw_objects:
        if not isinstance(item, Mapping):
            return False, "malformed_hydrated_object"
        object_id = str(item.get("object_id") or "").strip()
        digest = str(item.get("digest") or "").strip()
        try:
            version = int(item.get("version"))
        except (TypeError, ValueError):
            return False, "invalid_hydrated_object_version"
        if not object_id or not digest or version < 0:
            return False, "incomplete_hydrated_object"
        entries.append((object_id, version, digest))
    entries.sort()
    source_mode = payload.get("source_mode")
    if source_mode is not None and str(source_mode).strip() != "LOCAL_GRPC_HYDRATED":
        return False, "invalid_hydration_source_mode"
    if "hydrated_count" in payload:
        try:
            hydrated_count = int(payload.get("hydrated_count"))
        except (TypeError, ValueError):
            return False, "invalid_hydrated_count"
        # Movy appends linkage dependencies to hydrated_objects.  The count
        # field covers primary objects and may therefore be smaller than the
        # entry list, but it can never exceed it.
        if hydrated_count <= 0 or hydrated_count > len(entries):
            return False, "invalid_hydrated_count"
        try:
            requested_count = int(payload.get("requested_count"))
        except (TypeError, ValueError):
            return False, "invalid_requested_count"
        if requested_count < hydrated_count:
            return False, "invalid_requested_count"
    hasher = hashlib.sha256()
    hasher.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode("utf-8"))
    for object_id, version, digest in entries:
        hasher.update(f"{object_id}|{version}|{digest}\n".encode("utf-8"))
    expected = str(payload.get("hydration_digest_sha256") or "").strip().lower()
    actual = hasher.hexdigest()
    if len(expected) != 64 or any(ch not in "0123456789abcdef" for ch in expected):
        return False, "malformed_hydration_digest"
    if expected != actual:
        return False, "hydration_digest_mismatch"
    return True, "verified"


def verify_local_grpc_hydration_receipt(
    receipt_path: Path,
    *,
    expected_checkpoint: int,
    expected_rpc_url: str,
) -> dict[str, Any]:
    """Validate a newly generated Movy receipt, including real Sui metadata.

    The canonical SHA-256 check alone proves internal consistency, not that an
    entry is a Sui object.  New receipts therefore additionally require the
    exact local RPC label, Movy's gRPC source mode, coherent primary/dependency
    counts, canonical 32-byte object IDs and non-zero 32-byte object digests.
    """
    path = Path(receipt_path)
    result: dict[str, Any] = {
        "path": str(path),
        "present": path.is_file(),
        "valid": False,
        "reason": "receipt_missing",
        "entry_count": 0,
        "hydrated_count": 0,
        "requested_count": 0,
    }
    if path.is_symlink():
        result["reason"] = "receipt_symlink_rejected"
        return result
    if not path.is_file():
        return result
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        result["reason"] = f"receipt_corrupt_json:{type(exc).__name__}"
        return result
    if not isinstance(payload, Mapping):
        result["reason"] = "receipt_not_object"
        return result
    valid, reason = _verify_hydration_receipt_payload(payload, expected_checkpoint)
    if not valid:
        result["reason"] = reason
        return result
    if str(payload.get("rpc_url") or "").strip() != expected_rpc_url.strip():
        result["reason"] = "hydration_rpc_mismatch"
        return result
    if str(payload.get("source_mode") or "").strip() != "LOCAL_GRPC_HYDRATED":
        result["reason"] = "invalid_hydration_source_mode"
        return result
    try:
        hydrated_count = int(payload.get("hydrated_count"))
        requested_count = int(payload.get("requested_count"))
    except (TypeError, ValueError):
        result["reason"] = "missing_hydration_counts"
        return result
    entries = payload.get("hydrated_objects")
    if not isinstance(entries, list):
        result["reason"] = "empty_hydrated_objects"
        return result
    result.update(
        {
            "entry_count": len(entries),
            "hydrated_count": hydrated_count,
            "requested_count": requested_count,
        }
    )
    if hydrated_count <= 0 or requested_count < hydrated_count or len(entries) < hydrated_count:
        result["reason"] = "invalid_hydration_counts"
        return result
    for entry in entries:
        if not isinstance(entry, Mapping):
            result["reason"] = "malformed_hydrated_object"
            return result
        object_id = str(entry.get("object_id") or "").strip()
        digest = str(entry.get("digest") or "").strip()
        try:
            canonical_id = "0x" + parallax.decode_sui_address_32(object_id).hex()
        except (TypeError, ValueError):
            result["reason"] = "invalid_sui_object_id"
            return result
        if object_id != canonical_id:
            result["reason"] = "noncanonical_sui_object_id"
            return result
        try:
            version = int(entry.get("version"))
        except (TypeError, ValueError):
            result["reason"] = "invalid_hydrated_object_version"
            return result
        if version <= 0:
            result["reason"] = "invalid_hydrated_object_version"
            return result
        if digest.startswith("0x"):
            result["reason"] = "invalid_sui_object_digest"
            return result
        try:
            digest_bytes = parallax.decode_base58_digest_32(digest)
        except (TypeError, ValueError):
            result["reason"] = "invalid_sui_object_digest"
            return result
        if len(digest_bytes) != 32 or not any(digest_bytes):
            result["reason"] = "invalid_sui_object_digest"
            return result
    result["reason"] = "verified"
    result["valid"] = True
    return result


def build_local_grpc_hydration_command(
    *,
    output_dir: Path,
    rpc_endpoint: str,
    checkpoint: int,
    package_ids: Sequence[str],
    object_ids: Sequence[str],
    movy_binary: str = "/usr/local/bin/movy",
    time_limit_seconds: int = 1,
) -> list[str]:
    """Build a fail-closed local Movy hydration command (no GraphQL fallback)."""
    parallax.validate_local_endpoint(rpc_endpoint)
    if int(checkpoint) <= 0:
        raise ValueError("hydration_checkpoint_must_be_positive")
    if int(time_limit_seconds) <= 0:
        raise ValueError("hydration_time_limit_must_be_positive")
    rpc_url = rpc_endpoint.strip()
    if "://" not in rpc_url:
        rpc_url = "http://" + rpc_url
    packages = list(dict.fromkeys(_normalize_object_id(item) for item in package_ids))
    objects = list(dict.fromkeys(_normalize_object_id(item) for item in object_ids))
    if not objects:
        raise ValueError("hydration_object_catalog_empty")
    command = [
        str(movy_binary),
        "sui",
        "fuzz",
        "-r",
        rpc_url,
        "--checkpoint",
        str(int(checkpoint)),
        "--graphql-deployment",
        "-o",
        str(Path(output_dir)),
        "--time-limit",
        str(int(time_limit_seconds)),
        "--objects",
        ",".join(objects),
    ]
    if packages:
        command.extend(
            [
                "--onchains",
                ",".join(packages),
                "--include-packages",
                ",".join(packages),
            ]
        )
    command.extend(
        [
            "--exclude-packages",
            "0x1,0x2,0x3",
            "--exclude-modules",
            "0x2::object_bag,0x2::kiosk",
        ]
    )
    return command


def _extract_catalog_ids(payload: Any) -> tuple[list[str], int]:
    """Use the same ID fields as the existing Parallax seeding contract."""
    found: set[str] = set()
    rejected = 0

    def register(raw: object) -> None:
        nonlocal rejected
        try:
            found.add(_normalize_object_id(raw))
        except (TypeError, ValueError):
            rejected += 1

    def walk(node: Any) -> None:
        if isinstance(node, Mapping):
            for key, value in node.items():
                if key in ("object_id", "package_id", "published_package_id") and isinstance(
                    value, str
                ):
                    register(value)
                elif key in ("addresses", "object_ids") and isinstance(value, list):
                    for item in value:
                        if isinstance(item, str):
                            register(item)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    return sorted(found), rejected


def _catalog_entry_flags(payload: Any) -> dict[str, tuple[bool, bool]]:
    """Read explicit per-entry historical/optional metadata without losing IDs."""
    flags: dict[str, tuple[bool, bool]] = {}

    def walk(node: Any) -> None:
        if isinstance(node, Mapping):
            historical = bool(node.get("historical") is True or node.get("historical_only") is True)
            optional = bool(node.get("optional") is True)
            ids: list[str] = []
            for key in ("object_id", "package_id", "published_package_id"):
                value = node.get(key)
                if isinstance(value, str):
                    try:
                        ids.append(_normalize_object_id(value))
                    except (TypeError, ValueError):
                        pass
            for key in ("addresses", "object_ids"):
                values = node.get(key)
                if isinstance(values, list):
                    for value in values:
                        if isinstance(value, str):
                            try:
                                ids.append(_normalize_object_id(value))
                            except (TypeError, ValueError):
                                pass
            for object_id in ids:
                # Unmarked occurrences are current/required and reset flags;
                # only entries that are historical/optional everywhere retain them.
                old_h, old_o = flags.get(object_id, (True, True))
                flags[object_id] = (old_h and historical, old_o and optional)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(payload)
    return flags


def _discover_catalog_paths(
    ipc_root: Path, runs_root: Path, explicit: Sequence[Path]
) -> tuple[list[Path], list[Path]]:
    standard = [
        ipc_root / "shared_objects_catalog.json",
        ipc_root / "grpc_hydration_receipt.json",
    ]
    discovered: set[Path] = set()
    if ipc_root.is_dir():
        for pattern in (
            "movy_objects*.json",
            "*/movy_objects*.json",
            "shared_objects_catalog*.json",
            "*/shared_objects_catalog*.json",
        ):
            discovered.update(ipc_root.glob(pattern))
    if runs_root.is_dir():
        discovered.update(runs_root.glob("*/output_latest/grpc_hydration_receipt.json"))
        discovered.update(runs_root.glob("*/output_latest/movy_objects*.json"))
    discovered.update(path for path in standard if path.is_file())
    missing_optional = [path for path in standard if not path.is_file()]
    discovered.update(explicit)
    return sorted(discovered, key=lambda item: str(item)), missing_optional


def build_warmup_catalog(
    *,
    ipc_root: Path,
    runs_root: Path,
    explicit_catalogs: Sequence[Path] = (),
    checkpoint: int = DEFAULT_CHECKPOINT,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str], list[str]]:
    """Resolve a deterministic catalog without introducing any new object IDs."""
    entries: dict[str, dict[str, Any]] = {}
    blockers: list[str] = []
    skips: list[str] = []
    sources: list[dict[str, Any]] = []

    def register(
        raw: object,
        kind: str,
        source: str,
        protocol: str = "",
        *,
        historical: bool = False,
        optional: bool = False,
    ) -> None:
        object_id = _normalize_object_id(raw)
        entry = entries.setdefault(
            object_id,
            {
                "object_id": object_id,
                "kinds": set(),
                "protocols": set(),
                "sources": set(),
                "historical": True,
                "optional": True,
            },
        )
        entry["kinds"].add(kind)
        entry["sources"].add(source)
        # Any current/canonical source wins over a historical alias.
        entry["historical"] = bool(entry["historical"] and historical)
        entry["optional"] = bool(entry["optional"] and optional)
        if protocol:
            entry["protocols"].add(protocol)

    unresolved_ids = _warmup_unresolved_ids(checkpoint)
    for object_id in sorted(unresolved_ids):
        register(
            object_id,
            "historical_unresolved",
            "mainnet_grpc_not_found_at_checkpoint",
            historical=True,
            optional=True,
        )

    registry = parallax.CANONICAL_17_PROTOCOL_REGISTRY
    if len(registry) < 17:
        blockers.append(f"canonical_registry_too_small:{len(registry)}")
    for protocol in sorted(registry):
        metadata = registry[protocol]
        for package_id in metadata.get("packages", ()):
            register(package_id, "canonical_package", "canonical_17_plus_registry", protocol)
        for object_id in metadata.get("shared_objects", ()):
            register(object_id, "canonical_shared_object", "canonical_17_plus_registry", protocol)

    for probe_name, object_id in sorted(parallax.default_onchain_probe_ids().items()):
        kind = (
            "root_shared_object"
            if probe_name in {"clock_0x6", "sui_system_0x5"}
            else "canonical_probe"
        )
        register(object_id, kind, f"canonical_probe:{probe_name}")

    paths, missing_optional = _discover_catalog_paths(ipc_root, runs_root, explicit_catalogs)
    for missing in missing_optional:
        skips.append(f"optional_catalog_missing:{missing}")
    explicit_set = {path.resolve() for path in explicit_catalogs}

    for raw_path in paths:
        path = raw_path.resolve()
        source_report: dict[str, Any] = {"path": str(path), "status": "pending"}
        sources.append(source_report)
        if not (_resolved_within(path, ipc_root) or _resolved_within(path, runs_root)):
            source_report["status"] = "rejected_outside_ipc_and_runs_roots"
            blockers.append(f"catalog_outside_allowed_roots:{path}")
            continue
        if path.suffix.lower() != ".json" or not path.is_file():
            source_report["status"] = "missing_or_not_json"
            message = f"catalog_missing_or_not_json:{path}"
            if path in explicit_set:
                blockers.append(message)
            else:
                skips.append(message)
            continue
        try:
            size = path.stat().st_size
            if size > MAX_CATALOG_BYTES:
                raise ValueError(f"catalog_too_large:{size}")
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, (Mapping, list)):
                raise ValueError("catalog_root_must_be_object_or_array")
            if path.name == "grpc_hydration_receipt.json":
                if not isinstance(payload, Mapping):
                    raise ValueError("hydration_receipt_not_object")
                valid, reason = _verify_hydration_receipt_payload(payload, checkpoint)
                source_report["hydration_receipt_valid"] = valid
                source_report["hydration_receipt_reason"] = reason
                if not valid:
                    raise ValueError(reason)
            object_ids, rejected = _extract_catalog_ids(payload)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            source_report["status"] = "invalid"
            source_report["error"] = _error_text(exc)
            blockers.append(f"catalog_invalid:{path}:{_bounded(exc, 160)}")
            continue
        payload_flags = payload if isinstance(payload, Mapping) else {}
        entry_flags = _catalog_entry_flags(payload)
        # Only explicit payload metadata can make an object historical or
        # optional.  A path named archive/backup/snapshot is not evidence.
        historical_source = bool(
            payload_flags.get("historical") is True
            or payload_flags.get("historical_only") is True
        )
        optional_source = bool(payload_flags.get("optional") is True)
        for object_id in object_ids:
            entry_historical, entry_optional = entry_flags.get(object_id, (False, False))
            register(
                object_id,
                "hydration_catalog",
                str(path),
                historical=historical_source or entry_historical,
                optional=optional_source or entry_optional,
            )
        source_report.update(
            {"status": "verified", "valid_id_count": len(object_ids), "rejected_id_count": rejected}
        )

    catalog = [
        {
            "object_id": object_id,
            "kinds": sorted(entry["kinds"]),
            "protocols": sorted(entry["protocols"]),
            "sources": sorted(entry["sources"]),
            "historical": bool(entry["historical"]),
            "optional": bool(entry["optional"]),
        }
        for object_id, entry in sorted(entries.items())
    ]
    report = {
        "canonical_protocol_count": len(registry),
        "canonical_protocols": sorted(registry),
        "catalog_object_count": len(catalog),
        "catalog_sources": sources,
    }
    return catalog, report, blockers, skips


def _is_rate_limited(response: Mapping[str, Any]) -> bool:
    code = str(response.get("grpc_code") or response.get("error_kind") or "").upper()
    detail = " ".join(
        str(response.get(key) or "")
        for key in ("grpc_error", "error_description", "error")
    ).lower()
    return (
        code == "RESOURCE_EXHAUSTED"
        or "429" in detail
        or "too many requests" in detail
        or "rate limit" in detail
        or "rate_limit" in detail
    )


def _is_deadline_exceeded(response: Mapping[str, Any]) -> bool:
    code = str(response.get("grpc_code") or response.get("error_kind") or "").upper()
    detail = " ".join(
        str(response.get(key) or "")
        for key in ("grpc_error", "error_description", "error")
    ).lower()
    return code == "DEADLINE_EXCEEDED" or "deadline exceeded" in detail or "deadline_exceeded" in detail


def warm_rpc_store(
    client: Any,
    catalog: Sequence[Mapping[str, Any]],
    *,
    max_retries: int = 5,
    initial_backoff_seconds: float = 0.5,
    max_backoff_seconds: float = 8.0,
    sleeper: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Warm objects with bounded retries for 429 and local DEADLINE_EXCEEDED."""
    results: list[dict[str, Any]] = []
    found_count = 0
    missing_count = 0
    error_count = 0
    rate_limit_retries = 0
    deadline_exceeded_retries = 0
    for entry in catalog:
        object_id = str(entry["object_id"])
        attempts = 0
        retries_429 = 0
        retries_deadline = 0
        final_status = "error"
        response: Mapping[str, Any] = {}
        for attempt in range(max_retries + 1):
            attempts = attempt + 1
            response = client.get_object(object_id)
            if response.get("found"):
                final_status = "warmed"
                break
            rate_limited = _is_rate_limited(response)
            deadline_exceeded = _is_deadline_exceeded(response)
            retry_rate_limit = rate_limited and attempt < max_retries
            # Two deadline retries at the moderate CLI default are sufficient
            # for a local fork; 429 retains the existing five-retry budget.
            retry_deadline = deadline_exceeded and attempt < min(2, max_retries)
            if retry_rate_limit or retry_deadline:
                if retry_rate_limit:
                    retries_429 += 1
                    rate_limit_retries += 1
                if retry_deadline:
                    retries_deadline += 1
                    deadline_exceeded_retries += 1
                delay = min(initial_backoff_seconds * (2**attempt), max_backoff_seconds)
                sleeper(delay)
                continue
            grpc_code = str(response.get("grpc_code") or "").upper()
            not_found = grpc_code == "NOT_FOUND"
            # Only an explicit NOT_FOUND is a missing object.  Empty/OK
            # responses and every transport/error marker remain failures.
            final_status = "missing" if not_found else "error"
            break
        if final_status == "warmed":
            found_count += 1
        elif final_status == "missing":
            missing_count += 1
        else:
            error_count += 1
        results.append(
            {
                "object_id": object_id,
                "status": final_status,
                "attempts": attempts,
                "rate_limit_retries": retries_429,
                "deadline_exceeded_retries": retries_deadline,
                "kinds": sorted(str(kind) for kind in entry.get("kinds", ())),
                "protocols": sorted(str(protocol) for protocol in entry.get("protocols", ())),
                "historical": bool(entry.get("historical")),
                "optional": bool(entry.get("optional")),
                "grpc_code": response.get("grpc_code"),
                "error": _bounded(response.get("grpc_error") or response.get("error"), 240)
                if final_status == "error"
                else None,
            }
        )
    return {
        "requested_count": len(catalog),
        "found_count": found_count,
        "missing_count": missing_count,
        "error_count": error_count,
        "rate_limit_retry_count": rate_limit_retries,
        "deadline_exceeded_retry_count": deadline_exceeded_retries,
        "skipped_not_at_checkpoint_count": 0,
        "results": results,
    }


def execute_warmup(args: argparse.Namespace) -> tuple[dict[str, Any], list[str], list[str]]:
    catalog, catalog_report, blockers, skips = build_warmup_catalog(
        ipc_root=args.ipc_root,
        runs_root=args.runs_root,
        explicit_catalogs=args.catalog,
        checkpoint=args.checkpoint,
    )
    report: dict[str, Any] = {
        "checkpoint": int(args.checkpoint),
        "endpoint": args.rpc_endpoint,
        "store": "rpc_store",
        "read_only_method": "/sui.rpc.v2.LedgerService/GetObject",
        "mainnet_transaction_count": 0,
        **catalog_report,
    }
    if not catalog:
        blockers.append("warmup_catalog_empty")
    if args.dry_run:
        report.update(
            {
                "status": "planned" if catalog else "blocked",
                "network_calls": 0,
                "found_count": None,
                "missing_count": None,
                "error_count": None,
                "catalog": catalog,
            }
        )
        return report, blockers, skips

    client = parallax.LocalParallaxGrpcClient(args.rpc_endpoint, timeout_sec=args.request_timeout)
    report["endpoint"] = f"http://{client.endpoint}"
    warmed = warm_rpc_store(
        client,
        catalog,
        max_retries=args.max_retries,
        initial_backoff_seconds=args.initial_backoff,
        max_backoff_seconds=args.max_backoff,
    )
    report.update(warmed)
    report["catalog"] = catalog
    report["status"] = "ok" if warmed["error_count"] == 0 and warmed["missing_count"] == 0 else "blocked"
    if warmed["missing_count"]:
        blockers.append(f"warmup_objects_missing:{warmed['missing_count']}")
    if warmed["error_count"]:
        blockers.append(f"warmup_objects_failed:{warmed['error_count']}")
    return report, blockers, skips


def _fingerprint_env(path: Path, *, minimum_bytes: int = 1) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError(f"env_symlink_rejected:{path}")
    resolved = path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"env_not_file:{resolved}")
    before_path = resolved.stat()
    if before_path.st_size < minimum_bytes:
        raise ValueError(f"env_below_minimum:{before_path.st_size}<{minimum_bytes}")
    hasher = hashlib.sha256()
    with resolved.open("rb") as handle:
        before = os.fstat(handle.fileno())
        while True:
            chunk = handle.read(HASH_CHUNK_BYTES)
            if not chunk:
                break
            hasher.update(chunk)
        after = os.fstat(handle.fileno())
    after_path = resolved.stat()
    identity_before = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    path_identity_after = (
        after_path.st_dev,
        after_path.st_ino,
        after_path.st_size,
        after_path.st_mtime_ns,
    )
    if identity_before != identity_after or identity_before != path_identity_after:
        raise ValueError(f"env_changed_during_hash:{resolved}")
    return {"path": str(resolved), "size_bytes": before.st_size, "sha256": hasher.hexdigest()}


def _atomic_copy_verified(source: Mapping[str, Any], destination: Path) -> dict[str, Any]:
    source_path = Path(str(source["path"]))
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as output, source_path.open("rb") as source_handle:
            shutil.copyfileobj(source_handle, output, length=HASH_CHUNK_BYTES)
            output.flush()
            os.fsync(output.fileno())
        staged = _fingerprint_env(temporary)
        if (
            staged["size_bytes"] != source["size_bytes"]
            or staged["sha256"] != source["sha256"]
        ):
            raise ValueError("staged_env_hash_or_size_mismatch")
        os.replace(temporary, destination)
        readback = _fingerprint_env(destination)
        if readback["size_bytes"] != source["size_bytes"] or readback["sha256"] != source["sha256"]:
            raise ValueError("destination_env_readback_mismatch")
        return readback
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _stage_one_master_destination(
    source: Mapping[str, Any], destination: Path, *, dry_run: bool
) -> tuple[dict[str, Any], str | None]:
    report: dict[str, Any] = {"path": str(destination), "action": "pending"}
    try:
        if destination.resolve() == Path(str(source["path"])).resolve():
            report.update({"action": "unchanged_source_path", "verified": True, **source})
            return report, None
        existing: dict[str, Any] | None = None
        if destination.exists() or destination.is_symlink():
            if destination.is_file() and not destination.is_symlink() and destination.stat().st_size == 0:
                existing = {
                    "path": str(destination.resolve()),
                    "size_bytes": 0,
                    "sha256": None,
                }
            else:
                existing = _fingerprint_env(destination)
            report["previous_size_bytes"] = existing["size_bytes"]
            report["previous_sha256"] = existing["sha256"]
            if existing["sha256"] == source["sha256"] and existing["size_bytes"] == source["size_bytes"]:
                report.update({"action": "unchanged", "verified": True, **existing})
                return report, None
            if existing["size_bytes"] > source["size_bytes"]:
                report.update({"action": "skipped_larger_destination", "verified": True, **existing})
                return report, None
            if existing["size_bytes"] == source["size_bytes"]:
                report.update({"action": "blocked_equal_size_hash_conflict", "verified": False})
                return report, f"master_env_equal_size_hash_conflict:{destination}"
        if dry_run:
            report.update(
                {
                    "action": "would_replace_smaller" if existing else "would_materialize",
                    "expected_size_bytes": source["size_bytes"],
                    "expected_sha256": source["sha256"],
                    "verified": False,
                }
            )
            return report, None
        readback = _atomic_copy_verified(source, destination)
        report.update(
            {
                "action": "replaced_smaller" if existing else "materialized",
                "verified": True,
                **readback,
            }
        )
        return report, None
    except (OSError, ValueError) as exc:
        report.update({"action": "blocked", "verified": False, "error": _error_text(exc)})
        return report, f"master_env_destination_failed:{destination}:{_bounded(exc, 160)}"


def execute_master_env(args: argparse.Namespace) -> tuple[dict[str, Any], list[str], list[str]]:
    blockers: list[str] = []
    skips: list[str] = []
    report: dict[str, Any] = {
        "runs_root": str(args.runs_root),
        "minimum_size_bytes": args.min_env_bytes,
        "candidates": [],
        "invalid_candidates": [],
        "destinations": [],
    }
    if not args.runs_root.is_dir():
        report["status"] = "blocked"
        return report, [f"movy_runs_root_not_found:{args.runs_root}"], skips
    root = args.runs_root.resolve()
    candidates: list[dict[str, Any]] = []
    for candidate in sorted(root.glob("*/output_latest/env.bin"), key=lambda item: str(item)):
        if not _resolved_within(candidate, root):
            report["invalid_candidates"].append(
                {"path": str(candidate), "error": "outside_runs_root"}
            )
            continue
        try:
            candidates.append(_fingerprint_env(candidate, minimum_bytes=args.min_env_bytes))
        except (OSError, ValueError) as exc:
            report["invalid_candidates"].append(
                {"path": str(candidate), "error": _error_text(exc)}
            )
    candidates.sort(key=lambda item: (-int(item["size_bytes"]), str(item["path"])))
    report["candidates"] = candidates
    if not candidates:
        report["status"] = "blocked"
        blockers.append(f"no_verified_env_bin:{args.runs_root}")
        return report, blockers, skips
    source = candidates[0]
    report["source"] = source
    for destination in (args.master_env, args.shm_env):
        destination_report, blocker = _stage_one_master_destination(
            source, destination, dry_run=args.dry_run
        )
        report["destinations"].append(destination_report)
        if blocker:
            blockers.append(blocker)
        elif destination_report["action"] == "skipped_larger_destination":
            skips.append(f"master_env_preserved_larger:{destination}")
    report["status"] = "blocked" if blockers else ("planned" if args.dry_run else "ok")
    return report, blockers, skips


def _reclassify_historical_not_at_checkpoint(
    warmup_report: dict[str, Any], master_env_report: dict[str, Any]
) -> tuple[list[str], list[str]]:
    """Skip only catalog-only historical absences after live hydration proof.

    Canonical packages, every canonical Pyth package/shared object and both
    master-env destinations must be verified first.  Missing live objects are
    never reclassified, and all other warmup errors remain blocking.
    """
    results = warmup_report.get("results")
    if not isinstance(results, list) or not results:
        return [], []
    if not any(isinstance(item, Mapping) and item.get("status") == "missing" for item in results):
        return [], []

    pyth_metadata = parallax.CANONICAL_17_PROTOCOL_REGISTRY.get("pyth", {})
    pyth_ids = {
        _normalize_object_id(raw)
        for key in ("packages", "shared_objects")
        for raw in pyth_metadata.get(key, ())
    }
    pyth_ids.update(
        _normalize_object_id(raw)
        for name, raw in parallax.default_onchain_probe_ids().items()
        if name.startswith("pyth_")
    )
    unresolved_ids = _warmup_unresolved_ids(
        int(warmup_report.get("checkpoint", DEFAULT_CHECKPOINT))
    )
    canonical_package_ids = {
        _normalize_object_id(raw)
        for metadata in parallax.CANONICAL_17_PROTOCOL_REGISTRY.values()
        for raw in metadata.get("packages", ())
        if _normalize_object_id(raw) not in unresolved_ids
    }
    live_package_results = [
        item for item in results
        if isinstance(item, Mapping) and "canonical_package" in item.get("kinds", ())
    ]
    pyth_results = [
        item for item in results
        if isinstance(item, Mapping) and str(item.get("object_id")) in pyth_ids
    ]
    warmed_package_ids = {
        str(item.get("object_id"))
        for item in live_package_results
        if item.get("status") == "warmed"
        and str(item.get("object_id")) in canonical_package_ids
    }
    warmed_pyth_ids = {
        str(item.get("object_id")) for item in pyth_results if item.get("status") == "warmed"
    }
    live_packages_ok = bool(canonical_package_ids) and warmed_package_ids == canonical_package_ids
    pyth_ok = bool(pyth_ids) and warmed_pyth_ids == pyth_ids
    destinations = master_env_report.get("destinations")
    master_env_ok = (
        master_env_report.get("status") == "ok"
        and isinstance(destinations, list)
        and bool(destinations)
        and all(isinstance(item, Mapping) and item.get("verified") is True for item in destinations)
    )
    policy: dict[str, Any] = {
        "canonical_live_packages_verified": live_packages_ok,
        "canonical_pyth_objects_verified": pyth_ok,
        "master_env_verified": master_env_ok,
        "applied": False,
        "reclassified_count": 0,
    }
    warmup_report["historical_not_found_policy"] = policy
    if not (live_packages_ok and pyth_ok and master_env_ok):
        return [], []

    skips: list[str] = []
    for item in results:
        if not isinstance(item, dict) or item.get("status") != "missing":
            continue
        kinds = set(str(kind) for kind in item.get("kinds", ()))
        protocols = set(str(protocol) for protocol in item.get("protocols", ()))
        if str(item.get("object_id")) in unresolved_ids:
            item["status"] = "skipped_not_at_checkpoint"
            object_id = str(item["object_id"])
            skips.append(f"warmup_object_not_at_checkpoint:{object_id}")
            continue
        if (
            kinds != {"hydration_catalog"}
            or protocols
            or not (item.get("historical") is True or item.get("optional") is True)
        ):
            # Current catalog objects are required, never reclassified as
            # historical merely because they have no protocol label.
            continue
        item["status"] = "skipped_not_at_checkpoint"
        object_id = str(item["object_id"])
        skips.append(f"warmup_object_not_at_checkpoint:{object_id}")

    policy["applied"] = bool(skips)
    policy["reclassified_count"] = len(skips)
    warmup_report["skipped_not_at_checkpoint_count"] = len(skips)
    warmup_report["missing_count"] = sum(
        1 for item in results if isinstance(item, Mapping) and item.get("status") == "missing"
    )
    warmup_report["status"] = (
        "ok"
        if int(warmup_report.get("error_count") or 0) == 0
        and int(warmup_report.get("missing_count") or 0) == 0
        else "blocked"
    )
    replacement_blockers: list[str] = []
    if int(warmup_report.get("missing_count") or 0):
        replacement_blockers.append(f"warmup_objects_missing:{warmup_report['missing_count']}")
    if int(warmup_report.get("error_count") or 0):
        replacement_blockers.append(f"warmup_objects_failed:{warmup_report['error_count']}")
    return skips, replacement_blockers


def _artifact_file_hashes(path: Path) -> dict[str, str]:
    if path.is_symlink():
        raise ValueError(f"artifact_symlink_rejected:{path}")
    resolved = path.resolve()
    if resolved.is_file():
        return {resolved.name: hashlib.sha256(resolved.read_bytes()).hexdigest()}
    if not resolved.is_dir():
        raise FileNotFoundError(f"artifact_not_found:{resolved}")
    files = sorted(
        (item for item in resolved.rglob("*") if item.is_file() and item.suffix in ARTIFACT_SUFFIXES),
        key=lambda item: item.relative_to(resolved).as_posix(),
    )
    if not files:
        raise ValueError(f"empty_package_dir:{resolved}")
    result: dict[str, str] = {}
    for item in files:
        if not _resolved_within(item, resolved):
            raise ValueError(f"artifact_symlink_escapes_root:{item}")
        result[item.relative_to(resolved).as_posix()] = hashlib.sha256(item.read_bytes()).hexdigest()
    return result


def _deterministic_diff(original: Path, patched: Path) -> dict[str, Any]:
    before = _artifact_file_hashes(original)
    after = _artifact_file_hashes(patched)
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = sorted(key for key in before.keys() & after.keys() if before[key] != after[key])
    unchanged = sorted(key for key in before.keys() & after.keys() if before[key] == after[key])
    return {
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "unchanged_count": len(unchanged),
        "added_files": added[:DIFF_LIST_LIMIT],
        "removed_files": removed[:DIFF_LIST_LIMIT],
        "changed_files": changed[:DIFF_LIST_LIMIT],
        "lists_truncated": any(
            len(items) > DIFF_LIST_LIMIT for items in (added, removed, changed)
        ),
    }


def _resolve_original_source(target: str, move_targets_root: Path) -> Path:
    candidates = [move_targets_root / target]
    canonical = resolve_protocol_slug(target)
    metadata = CANONICAL_17_SUI_PROTOCOLS.get(canonical, {})
    for raw in metadata.get("local_paths", ()):
        parts = Path(str(raw)).parts
        if not parts or parts[0] != "move_targets" or ".." in parts:
            continue
        candidates.append(move_targets_root.joinpath(*parts[1:]))
    for candidate in candidates:
        if candidate.exists() and _resolved_within(candidate, move_targets_root):
            return candidate.resolve()
    return candidates[0]


def _load_manifest(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dict(payload) if isinstance(payload, Mapping) else None


def _manifest_matches(
    manifest: Mapping[str, Any] | None,
    *,
    target: str,
    original_digest: str,
    patched_digest: str,
    checkpoint: int,
) -> bool:
    return bool(
        manifest
        and manifest.get("target") == target
        and manifest.get("original_package_digest") == original_digest
        and manifest.get("patched_package_digest") == patched_digest
        and manifest.get("checkpoint") == checkpoint
        and manifest.get("distinct_from_unpatched") is True
    )


def _minimal_subprocess_env() -> dict[str, str]:
    env = {
        "PAGER": "cat",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
        "CI": "true",
        "AZURE_CORE_OUTPUT": "json",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in ("PATH", "SystemRoot", "WINDIR"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


def _terminate_expired_process(process: subprocess.Popen[str]) -> None:
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except OSError:
            return
    else:
        process.kill()


def _run_bounded_command(
    argv: Sequence[str], timeout_seconds: float
) -> dict[str, Any]:
    """Run Movy without a shell and terminate its POSIX process group on timeout."""
    try:
        process = subprocess.Popen(
            list(argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(_REPO_ROOT),
            env=_minimal_subprocess_env(),
            shell=False,
            start_new_session=os.name == "posix",
        )
    except OSError as exc:
        return {"returncode": 126, "error": _error_text(exc)}
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        _terminate_expired_process(process)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except OSError:
                    pass
            else:
                process.kill()
            stdout, stderr = process.communicate()
        return {
            "returncode": 124,
            "error": f"hydration_timeout:{timeout_seconds}s",
            "stdout": _bounded(stdout),
            "stderr": _bounded(stderr),
        }
    result: dict[str, Any] = {"returncode": process.returncode}
    if process.returncode != 0:
        result.update(
            {
                "error": "movy_hydration_failed",
                "stdout": _bounded(stdout),
                "stderr": _bounded(stderr),
            }
        )
    return result


def run_local_grpc_hydration(
    *,
    runs_root: Path,
    rpc_endpoint: str,
    checkpoint: int,
    package_ids: Sequence[str],
    object_ids: Sequence[str],
    movy_binary: str = "/usr/local/bin/movy",
    time_limit_seconds: int = 1,
    timeout_seconds: float = 90.0,
    command_runner: Callable[[Sequence[str], float], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate and verify a real receipt through Movy's Rust writer.

    No Python gRPC package is required: Movy performs LedgerService/GetObject
    hydration and writes object IDs, versions and digests.  This function never
    creates a receipt itself and reports every missing/invalid writer output.
    ``command_runner`` exists for isolated synthetic fixtures only.
    """
    root = Path(runs_root).resolve()
    output_dir = root / "ipc" / "output_latest"
    receipt_path = output_dir / "grpc_hydration_receipt.json"
    result: dict[str, Any] = {
        "status": "HYDRATION_FAILED",
        "valid": False,
        "runs_root": str(root),
        "receipt_path": str(receipt_path),
        "mainnet_transaction_count": 0,
        "full_loop_accepted": False,
    }
    if not root.is_dir():
        result["error"] = "movy_runs_root_missing"
        return result
    if not _resolved_within(output_dir, root):
        result["error"] = "hydration_output_outside_runs_root"
        return result
    if not math.isfinite(float(timeout_seconds)) or float(timeout_seconds) <= 0:
        result["error"] = "invalid_hydration_timeout"
        return result
    try:
        command = build_local_grpc_hydration_command(
            output_dir=output_dir,
            rpc_endpoint=rpc_endpoint,
            checkpoint=checkpoint,
            package_ids=package_ids,
            object_ids=object_ids,
            movy_binary=movy_binary,
            time_limit_seconds=time_limit_seconds,
        )
    except (TypeError, ValueError) as exc:
        result["error"] = _error_text(exc)
        return result
    result["command"] = command
    runner = command_runner or _run_bounded_command
    if command_runner is None and not Path(movy_binary).is_file():
        result["status"] = "MOVY_BINARY_UNAVAILABLE"
        result["error"] = f"movy_binary_not_found:{movy_binary}"
        return result
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        result["error"] = _error_text(exc)
        return result
    try:
        completed = runner(command, float(timeout_seconds))
    except Exception as exc:
        result["error"] = _error_text(exc)
        return result
    result["returncode"] = int(completed.get("returncode", 1))
    if result["returncode"] != 0:
        result["error"] = str(completed.get("error") or "movy_hydration_failed")
        return result
    rpc_url = str(command[command.index("-r") + 1])
    verdict = verify_local_grpc_hydration_receipt(
        receipt_path,
        expected_checkpoint=checkpoint,
        expected_rpc_url=rpc_url,
    )
    result["receipt"] = verdict
    if not verdict["valid"]:
        result["status"] = "HYDRATION_RECEIPT_INVALID"
        result["error"] = str(verdict["reason"])
        return result
    result.update({"status": "HYDRATED_SUCCESS", "valid": True})
    return result


def _run_control_stager(
    *,
    target: str,
    original: Path,
    patched: Path,
    data_root: Path,
    checkpoint: int,
    timeout_seconds: float,
) -> dict[str, Any]:
    script = Path(__file__).with_name("stage_patched_control_package.py").resolve()
    if not script.is_file():
        return {"returncode": 127, "error": f"stager_not_found:{script}"}
    argv = [
        sys.executable,
        str(script),
        "--target",
        target,
        "--original-path",
        str(original),
        "--patched-path",
        str(patched),
        "--data-root",
        str(data_root),
        "--checkpoint",
        str(checkpoint),
    ]
    try:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(_REPO_ROOT),
            env=_minimal_subprocess_env(),
            shell=False,
            start_new_session=os.name == "posix",
        )
    except OSError as exc:
        return {"returncode": 126, "error": _error_text(exc)}
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        _terminate_expired_process(process)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except OSError:
                    pass
            else:
                process.kill()
            stdout, stderr = process.communicate()
        return {
            "returncode": 124,
            "error": f"stager_timeout:{timeout_seconds}s",
            "stdout": _bounded(stdout),
            "stderr": _bounded(stderr),
        }
    result: dict[str, Any] = {"returncode": process.returncode}
    if process.returncode != 0:
        result["error"] = "stager_failed"
        result["stdout"] = _bounded(stdout)
        result["stderr"] = _bounded(stderr)
    return result


def execute_patched_controls(args: argparse.Namespace) -> tuple[dict[str, Any], list[str], list[str]]:
    blockers: list[str] = []
    skips: list[str] = []
    target_reports: dict[str, Any] = {}
    for target in PATCHED_TARGETS:
        safe_target = control_stager.resolve_allowed_target(target)
        original = _resolve_original_source(safe_target, args.move_targets_root)
        control_dir = (args.data_root / "patched_controls" / safe_target).resolve()
        patched = control_dir / "patched_src"
        manifest_path = control_dir / "manifest.json"
        report: dict[str, Any] = {
            "original_path": str(original),
            "patched_path": str(patched),
            "manifest_path": str(manifest_path),
            "distinct_from_unpatched": False,
            "status": "pending",
        }
        target_reports[safe_target] = report
        if not _resolved_within(control_dir, args.data_root):
            report["status"] = "blocked"
            blockers.append(f"patched_control_path_escape:{safe_target}")
            continue
        if not patched.exists():
            report["status"] = "skipped_missing_optional_patched_source"
            skips.append(f"patched_source_missing:{safe_target}")
            continue
        if not original.exists():
            report["status"] = "blocked_missing_original_source"
            blockers.append(f"original_move_source_missing:{safe_target}:{original}")
            continue
        try:
            diff = _deterministic_diff(original, patched)
            original_digest = control_stager.compute_artifact_tree_sha256(original)
            patched_digest = control_stager.compute_artifact_tree_sha256(patched)
        except (OSError, ValueError) as exc:
            report.update({"status": "blocked", "error": _error_text(exc)})
            blockers.append(f"patched_control_hash_failed:{safe_target}:{_bounded(exc, 160)}")
            continue
        distinct = original_digest != patched_digest and bool(
            diff["added_count"] or diff["removed_count"] or diff["changed_count"]
        )
        report.update(
            {
                "original_package_digest": original_digest,
                "patched_package_digest": patched_digest,
                "diff": diff,
                "distinct_from_unpatched": distinct,
            }
        )
        existing_manifest = _load_manifest(manifest_path)
        if not distinct:
            report["status"] = "skipped_identical_control"
            skips.append(f"patched_control_identical:{safe_target}")
            if existing_manifest and existing_manifest.get("distinct_from_unpatched") is True:
                blockers.append(f"existing_manifest_false_distinct_claim:{safe_target}")
            continue
        if args.dry_run:
            report["status"] = "would_stage"
            continue
        if _manifest_matches(
            existing_manifest,
            target=safe_target,
            original_digest=original_digest,
            patched_digest=patched_digest,
            checkpoint=args.checkpoint,
        ):
            report["status"] = "unchanged_verified_manifest"
            continue
        staged = _run_control_stager(
            target=safe_target,
            original=original,
            patched=patched,
            data_root=args.data_root,
            checkpoint=args.checkpoint,
            timeout_seconds=args.stager_timeout,
        )
        report["stager"] = staged
        if staged.get("returncode") != 0:
            report["status"] = "blocked"
            blockers.append(f"patched_control_stager_failed:{safe_target}:{staged.get('returncode')}")
            continue
        readback = _load_manifest(manifest_path)
        if not _manifest_matches(
            readback,
            target=safe_target,
            original_digest=original_digest,
            patched_digest=patched_digest,
            checkpoint=args.checkpoint,
        ):
            report["status"] = "blocked_manifest_readback_mismatch"
            blockers.append(f"patched_control_manifest_readback:{safe_target}")
            continue
        report["status"] = "staged_and_verified"
    summary = {
        "targets": target_reports,
        "target_count": len(PATCHED_TARGETS),
        "status": "blocked"
        if blockers
        else ("planned" if args.dry_run else "ok"),
    }
    return summary, blockers, skips


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="Read and plan only; no network or writes.")
    parser.add_argument("--rpc-endpoint", default=DEFAULT_RPC_ENDPOINT)
    parser.add_argument("--ipc-root", type=Path, default=DEFAULT_IPC_ROOT)
    parser.add_argument(
        "--runs-root",
        type=Path,
        default=Path(_resolve_shared_movy_runs_dir(_REPO_ROOT)),
        help="Movy runs root (SHADOW_MOVY_RUNS_DIR; production default: /srv/shadow/prod/movy_runs).",
    )
    parser.add_argument("--master-env", type=Path, default=DEFAULT_MASTER_ENV)
    parser.add_argument("--shm-env", type=Path, default=DEFAULT_SHM_ENV)
    parser.add_argument("--move-targets-root", type=Path, default=DEFAULT_MOVE_TARGETS_ROOT)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    parser.add_argument(
        "--catalog",
        type=Path,
        action="append",
        default=[],
        help="Additional JSON catalog; must be contained in --ipc-root or --runs-root.",
    )
    parser.add_argument("--checkpoint", type=_positive_int, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--min-env-bytes", type=_positive_int, default=DEFAULT_MIN_ENV_BYTES)
    parser.add_argument("--request-timeout", type=_positive_float, default=15.0)
    parser.add_argument("--stager-timeout", type=_positive_float, default=120.0)
    parser.add_argument("--max-retries", type=_nonnegative_int, default=5)
    parser.add_argument("--initial-backoff", type=_positive_float, default=0.5)
    parser.add_argument("--max-backoff", type=_positive_float, default=8.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report: dict[str, Any] = {
        "schema_version": "pkg153b_parallax_master_seed_v1",
        "generated_at_utc": _utc_now(),
        "dry_run": bool(args.dry_run),
        "mainnet_transaction_count": 0,
        "full_loop_accepted": False,
        "receipt": {
            "path": str(args.receipt),
            "atomic": True,
            "written": False,
        },
    }
    blockers: list[str] = []
    skips: list[str] = []
    for name, executor in (
        ("warmup", execute_warmup),
        ("master_env", execute_master_env),
        ("patched_controls", execute_patched_controls),
    ):
        try:
            part_report, part_blockers, part_skips = executor(args)
            report[name] = part_report
            blockers.extend(part_blockers)
            skips.extend(part_skips)
        except Exception as exc:
            report[name] = {"status": "failed", "error": _error_text(exc)}
            blockers.append(f"{name}_unexpected_failure:{_error_text(exc)}")
    if isinstance(report.get("warmup"), dict) and isinstance(report.get("master_env"), dict):
        historical_skips, warmup_blockers = _reclassify_historical_not_at_checkpoint(
            report["warmup"], report["master_env"]
        )
        if historical_skips:
            blockers = [
                item for item in blockers
                if not item.startswith(("warmup_objects_missing:", "warmup_objects_failed:"))
            ]
            blockers.extend(warmup_blockers)
            skips.extend(historical_skips)
    report["blockers"] = sorted(dict.fromkeys(blockers))
    report["skips"] = sorted(dict.fromkeys(skips))
    report["status"] = "blocked" if report["blockers"] else "ok"
    report["exit_code"] = 1 if report["blockers"] else 0
    if not args.dry_run:
        try:
            report["receipt"]["written"] = True
            _write_json_atomic(args.receipt, report)
        except (OSError, ValueError) as exc:
            report["receipt"]["written"] = False
            report["receipt"]["error"] = _error_text(exc)
            report["blockers"].append(f"receipt_write_failed:{_error_text(exc)}")
            report["blockers"] = sorted(dict.fromkeys(report["blockers"]))
            report["status"] = "blocked"
            report["exit_code"] = 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(report["exit_code"])


if __name__ == "__main__":
    sys.exit(main())
