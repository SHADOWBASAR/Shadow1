#!/usr/bin/env python3
"""Grounded W11 source extractor, depth-store writer and read-only reader.

W11 is the canonical ``W11_PUBLIC_PACKAGE_ENTRY`` structural visibility hint;
it is not a vulnerability witness and is never mixed into W1..W10 Arrow.  The
extractor runs the real ``MoveAstParser`` in its own CLI process (that module
imports Kuzu).  Writer/reader commands import Ladybug lazily, so the two native
pybind11 stacks are never loaded by the same command.

All validation happens before a writer store is opened.  A source envelope is
content-bound to every parsed function, source-file digest, package digest,
source revision and checkpoint.  Missing/tampered grounding fails closed; no
status row or synthetic W11 count is manufactured.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SOURCE_SCHEMA = "shadow.w11-public-package-entry-source.v1"
READBACK_SCHEMA = "shadow.w11-depth-readback.v1"
W11_PUBLIC_PACKAGE_ENTRY = "W11_PUBLIC_PACKAGE_ENTRY"
W11_PREDICATE_VERSION = "W11-v1"
CANONICAL_DEPTH_STORE_FILENAME = "ladybug_cpg_depth_v1.lbug"
GROUNDED_PROVENANCE = "move-ast-parser"
_SHA256_RE = re.compile(r"[0-9a-f]{64}")


class W11GroundingError(ValueError):
    """The source envelope cannot ground canonical W11 (fail closed)."""


def _canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise W11GroundingError(f"{label}: non-empty text is required")
    return value.strip()


def _positive_int(value: Any, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise W11GroundingError(f"{label}: a positive integer is required")
    return value


def _sha256(value: Any, label: str) -> str:
    text = _text(value, label).lower()
    if not _SHA256_RE.fullmatch(text):
        raise W11GroundingError(f"{label}: expected 64 lower-case hex characters")
    return text


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def path_sha256(path: Path | str) -> str:
    """Hash a file, or a directory as sorted relative paths plus file bytes."""
    source = Path(path)
    if source.is_file():
        return _file_sha256(source)
    if not source.is_dir():
        raise W11GroundingError(f"cannot hash missing path: {source}")
    digest = hashlib.sha256()
    files = [item for item in source.rglob("*") if item.is_file()]
    for item in sorted(files, key=lambda p: p.relative_to(source).as_posix()):
        if item.is_symlink():
            raise W11GroundingError(f"symlink in store hash input: {item}")
        relative = item.relative_to(source).as_posix()
        digest.update(_canonical_json({"path": relative, "sha256": _file_sha256(item)}))
    return digest.hexdigest()


def _package_digest(source_files: List[Dict[str, str]]) -> str:
    selected = [
        {"path": item["path"], "sha256": item["sha256"]}
        for item in sorted(source_files, key=lambda row: row["path"])
    ]
    return hashlib.sha256(_canonical_json(selected)).hexdigest()


def _generation_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "schema": payload.get("schema"),
        "provenance": payload.get("provenance"),
        "source_revision": payload.get("source_revision"),
        "extraction_complete": payload.get("extraction_complete"),
        "package": payload.get("package"),
        "source_files": payload.get("source_files"),
        "functions": payload.get("functions"),
    }


def _source_generation(payload: Dict[str, Any]) -> str:
    return "w11-move-ast-v1:" + hashlib.sha256(
        _canonical_json(_generation_payload(payload))
    ).hexdigest()


def extract_source_envelope(
    package_root: Path | str,
    *,
    package_name: str,
    source_revision: str,
    checkpoint_seq: int,
) -> Dict[str, Any]:
    """Extract real visibility facts with the existing MoveAstParser.

    The package digest binds the exact Move source/manifest bytes.  Every file
    is re-read after parsing; a concurrent source change invalidates the run.
    """
    package_name = _text(package_name, "package_name")
    source_revision = _text(source_revision, "source_revision")
    checkpoint_seq = _positive_int(checkpoint_seq, "checkpoint_seq")
    supplied_root = Path(package_root).expanduser().absolute()
    if supplied_root.is_symlink():
        raise W11GroundingError("package_root must not be a symlink")
    try:
        root = supplied_root.resolve(strict=True)
    except OSError as exc:
        raise W11GroundingError(f"package_root is unavailable: {supplied_root}") from exc
    if not root.is_dir():
        raise W11GroundingError("package_root must be a directory")

    paths: List[Path] = []
    for item in root.rglob("*"):
        if item.is_symlink():
            raise W11GroundingError(f"package source symlink refused: {item}")
        if item.is_file() and (item.suffix == ".move" or item.name in {"Move.toml", "Move.lock"}):
            paths.append(item)
    move_paths = [item for item in paths if item.suffix == ".move"]
    if not move_paths:
        raise W11GroundingError("no Move source files found; W11 remains ungrounded")

    source_files: List[Dict[str, str]] = []
    raw_before: Dict[str, bytes] = {}
    for item in sorted(paths, key=lambda p: p.relative_to(root).as_posix()):
        relative = item.relative_to(root).as_posix()
        raw = item.read_bytes()
        raw_before[relative] = raw
        source_files.append({
            "path": relative,
            "sha256": hashlib.sha256(raw).hexdigest(),
        })

    # This import may load Kuzu.  Keep it in the extract CLI process only.
    from scripts.shadow_movy_l0_l9_engine import MoveAstParser

    functions: List[Dict[str, Any]] = []
    for item in sorted(move_paths, key=lambda p: p.relative_to(root).as_posix()):
        relative = item.relative_to(root).as_posix()
        _structs, parsed = MoveAstParser.parse_file(str(item), package_name)
        if item.read_bytes() != raw_before[relative]:
            raise W11GroundingError(f"source changed during extraction: {relative}")
        source_sha = hashlib.sha256(raw_before[relative]).hexdigest()
        for fact in parsed:
            functions.append({
                "function_id": str(fact.id),
                "package": str(fact.pkg),
                "module": str(fact.module),
                "name": str(fact.name),
                "visibility": str(fact.visibility),
                "is_entry_or_public": bool(fact.is_entry_or_public),
                "source_path": relative,
                "source_line": int(fact.line_no),
                "source_sha256": source_sha,
            })
    functions.sort(key=lambda row: (row["function_id"], row["source_path"], row["source_line"]))
    source_files.sort(key=lambda row: row["path"])
    envelope: Dict[str, Any] = {
        "schema": SOURCE_SCHEMA,
        "provenance": GROUNDED_PROVENANCE,
        "source_revision": source_revision,
        "extraction_complete": True,
        "package": {
            "name": package_name,
            "package_digest_sha256": _package_digest(source_files),
            "checkpoint_seq": checkpoint_seq,
        },
        "source_files": source_files,
        "functions": functions,
    }
    envelope["source_generation"] = _source_generation(envelope)
    return validate_source_envelope(envelope)


def validate_source_envelope(payload: Any) -> Dict[str, Any]:
    """Validate all grounding and recompute every content-bound identity."""
    if not isinstance(payload, dict) or payload.get("schema") != SOURCE_SCHEMA:
        raise W11GroundingError(f"schema must be {SOURCE_SCHEMA}")
    if payload.get("provenance") != GROUNDED_PROVENANCE:
        raise W11GroundingError("only the real move-ast-parser provenance is accepted")
    if payload.get("extraction_complete") is not True:
        raise W11GroundingError("complete, untruncated extraction is required")
    _text(payload.get("source_revision"), "source_revision")
    package = payload.get("package")
    if not isinstance(package, dict):
        raise W11GroundingError("package binding is required")
    package_name = _text(package.get("name"), "package.name")
    package_digest = _sha256(
        package.get("package_digest_sha256"), "package.package_digest_sha256"
    )
    checkpoint = _positive_int(package.get("checkpoint_seq"), "package.checkpoint_seq")

    raw_files = payload.get("source_files")
    if not isinstance(raw_files, list) or not raw_files:
        raise W11GroundingError("source_files must be a non-empty list")
    files: Dict[str, str] = {}
    normalized_files: List[Dict[str, str]] = []
    for index, item in enumerate(raw_files):
        if not isinstance(item, dict):
            raise W11GroundingError(f"source_files[{index}] must be an object")
        relative = _text(item.get("path"), f"source_files[{index}].path")
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or relative.startswith(("/", "\\")):
            raise W11GroundingError(f"source_files[{index}].path must be package-relative")
        if relative in files:
            raise W11GroundingError(f"duplicate source path: {relative}")
        files[relative] = _sha256(item.get("sha256"), f"source_files[{index}].sha256")
        normalized_files.append({"path": relative, "sha256": files[relative]})
    normalized_files.sort(key=lambda row: row["path"])
    if not any(item["path"].endswith(".move") for item in normalized_files):
        raise W11GroundingError("source_files contains no Move source")
    if _package_digest(normalized_files) != package_digest:
        raise W11GroundingError("package digest does not match source-file bytes")

    raw_functions = payload.get("functions")
    if not isinstance(raw_functions, list):
        raise W11GroundingError("functions must be a complete list")
    normalized_functions: List[Dict[str, Any]] = []
    seen_functions = set()
    for index, item in enumerate(raw_functions):
        if not isinstance(item, dict):
            raise W11GroundingError(f"functions[{index}] must be an object")
        function_id = _text(item.get("function_id"), f"functions[{index}].function_id")
        module = _text(item.get("module"), f"functions[{index}].module")
        name = _text(item.get("name"), f"functions[{index}].name")
        if item.get("package") != package_name:
            raise W11GroundingError(f"functions[{index}] crosses the package binding")
        if function_id != f"{package_name}::{module}::{name}":
            raise W11GroundingError(f"functions[{index}].function_id is inconsistent")
        visible = item.get("is_entry_or_public")
        if type(visible) is not bool:
            raise W11GroundingError(f"functions[{index}].is_entry_or_public must be boolean")
        visibility = _text(item.get("visibility"), f"functions[{index}].visibility")
        if visible and not re.search(r"\b(public|entry)\b", visibility):
            raise W11GroundingError(f"functions[{index}] lacks public/entry source visibility")
        relative = _text(item.get("source_path"), f"functions[{index}].source_path")
        if relative not in files or not relative.endswith(".move"):
            raise W11GroundingError(f"functions[{index}] has no bound Move source file")
        if item.get("source_sha256") != files[relative]:
            raise W11GroundingError(f"functions[{index}] source digest mismatch")
        line = _positive_int(item.get("source_line"), f"functions[{index}].source_line")
        identity = (function_id, relative, line)
        if identity in seen_functions:
            raise W11GroundingError(f"duplicate function fact: {function_id}")
        seen_functions.add(identity)
        normalized_functions.append({
            "function_id": function_id,
            "package": package_name,
            "module": module,
            "name": name,
            "visibility": visibility,
            "is_entry_or_public": visible,
            "source_path": relative,
            "source_line": line,
            "source_sha256": files[relative],
        })
    normalized_functions.sort(
        key=lambda row: (row["function_id"], row["source_path"], row["source_line"])
    )
    normalized: Dict[str, Any] = {
        "schema": SOURCE_SCHEMA,
        "provenance": GROUNDED_PROVENANCE,
        "source_revision": payload["source_revision"].strip(),
        "extraction_complete": True,
        "package": {
            "name": package_name,
            "package_digest_sha256": package_digest,
            "checkpoint_seq": checkpoint,
        },
        "source_files": normalized_files,
        "functions": normalized_functions,
    }
    expected_generation = _source_generation(normalized)
    if payload.get("source_generation") != expected_generation:
        raise W11GroundingError("source_generation does not match all grounded source facts")
    normalized["source_generation"] = expected_generation
    return normalized


def load_source_envelope(path: Path | str) -> Dict[str, Any]:
    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise W11GroundingError(f"source envelope is unreadable: {source}") from exc
    return validate_source_envelope(payload)


def derive_w11_rows(envelope: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Project only actual public/entry functions to the one canonical label."""
    package = envelope["package"]
    rows: List[Dict[str, Any]] = []
    for fact in envelope["functions"]:
        if fact["is_entry_or_public"] is not True:
            continue
        evidence = json.dumps({
            "function_id": fact["function_id"],
            "source_path": fact["source_path"],
            "source_line": fact["source_line"],
            "source_sha256": fact["source_sha256"],
            "visibility": fact["visibility"],
            "evidence_class": "static_structural_hint",
        }, sort_keys=True, separators=(",", ":"))
        rows.append({
            "w_key": W11_PUBLIC_PACKAGE_ENTRY,
            "module": fact["module"],
            "function": fact["name"],
            "evidence": evidence,
            "package_digest": package["package_digest_sha256"],
            "checkpoint_seq": package["checkpoint_seq"],
            "source_path": fact["source_path"],
            "source_line": fact["source_line"],
            "visibility": fact["visibility"],
        })
    return rows


def resolve_depth_store_path(
    db_path: Path | str,
    *,
    require_canonical_name: bool = True,
) -> Path:
    path = Path(db_path).expanduser().resolve()
    if require_canonical_name and path.name != CANONICAL_DEPTH_STORE_FILENAME:
        raise W11GroundingError(
            f"W11 writer requires the canonical {CANONICAL_DEPTH_STORE_FILENAME} store"
        )
    if path.name.lower() == "ladybug_cpg_v27.lbug":
        raise W11GroundingError("dedicated CPG store is schema-isolated and read-only for W11")
    return path


def resolve_w11_lock_root(
    depth_store: Path,
    explicit_lock_root: Optional[Path | str] = None,
) -> tuple[Path, str]:
    """Use the existing IPC fair-lock domain, never a private DB-side lock.

    Explicit paths remain supported for isolated tests/operators.  Otherwise
    this mirrors sync_unified_multi_graph._resolve_private_ipc_dir exactly:
    SHADOW_IPC_ROOT/DIR -> /dev/shm/shadow_ipc -> canonical VM IPC -> memory
    fallback.  The small dependency-free mirror avoids importing the large
    multi-graph module (and its Kuzu dependency chain) in a Ladybug process.
    """
    if explicit_lock_root is not None:
        return Path(explicit_lock_root).expanduser().resolve(), "explicit"
    env_override = os.environ.get("SHADOW_IPC_ROOT") or os.environ.get("SHADOW_IPC_DIR")
    if env_override:
        raw = Path(env_override)
    else:
        ramdisk = Path("/", "dev", "shm")
        canonical_vm = Path("/", "srv", "shadow", "prod", "ipc")
        if ramdisk.is_dir():
            raw = ramdisk / "shadow_ipc"
        elif canonical_vm.is_dir():
            raw = canonical_vm
        else:
            raw = depth_store.parent
    if raw.is_symlink() or ".." in raw.parts:
        raise W11GroundingError("IPC lock root must be non-symlink and contain no '..'")
    real = os.path.realpath(os.path.expanduser(os.fspath(raw)))
    allowed_roots = [
        os.path.realpath(str(REPO_ROOT)),
        os.path.realpath(tempfile.gettempdir()),
        os.path.realpath(os.path.join("/", "dev", "shm")),
        os.path.realpath("/srv/shadow"),
        os.path.realpath("/opt/shadow"),
        os.path.realpath("/mnt/shadow-stage"),
        os.path.realpath(os.getcwd()),
    ]
    env_data = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if env_data:
        allowed_roots.append(os.path.realpath(env_data))
    if not any(real == root or real.startswith(root + os.sep) for root in allowed_roots):
        raise W11GroundingError(f"IPC lock root outside allowed local roots: {real}")
    Path(real).mkdir(mode=0o700, parents=True, exist_ok=True)
    return Path(real), "canonical_ipc_resolver"


def read_w11_depth_store(
    db_path: Path | str,
    *,
    expected_source_generation: str,
    expected_package_digest: str,
    expected_checkpoint_seq: int,
    expected_source_revision: str,
) -> Dict[str, Any]:
    """Fresh RO readback; LIVE requires a complete expected binding.

    Every selected row must retain its canonical ID and semantic digest,
    predicate version/status, and structured source-SHA evidence.  Missing
    expectations are caller errors, never a reason to infer or accept state.
    """
    generation = _text(expected_source_generation, "expected_source_generation")
    package_digest = _sha256(expected_package_digest, "expected_package_digest")
    checkpoint = _positive_int(expected_checkpoint_seq, "expected_checkpoint_seq")
    revision = _text(expected_source_revision, "expected_source_revision")
    path = resolve_depth_store_path(db_path)
    base: Dict[str, Any] = {
        "schema": READBACK_SCHEMA,
        "predicate_version": W11_PREDICATE_VERSION,
        "w_key": W11_PUBLIC_PACKAGE_ENTRY,
        "store_path": str(path),
        "read_only": True,
        "expected_binding": {
            "source_generation": generation,
            "package_digest": package_digest,
            "checkpoint_seq": checkpoint,
            "source_revision": revision,
        },
    }
    if not path.exists():
        return {
            **base,
            "status": "MISSING",
            "reason": "canonical depth store is absent",
            "rows": [],
            "row_count": None,
            "missing_not_measured_zero": True,
        }

    # Lazy import: the extract command never loads Ladybug after importing Kuzu.
    from edge_memory.ladybug_graph_engine import LadybugGraphEngine

    engine = LadybugGraphEngine(
        path, read_only=True, ensure_schema=False, max_num_threads=1
    )
    try:
        state = engine.read_w11_predicate_state()
        try:
            l2_rows = engine._exec(
                "MATCH (t:L2WTargetNode) WHERE t.w_predicate CONTAINS 'W11' RETURN count(t)"
            )
            l2_w11_count = int(l2_rows[0][0]) if l2_rows else 0
        except Exception as exc:
            if "does not exist" in str(exc).lower():
                l2_w11_count = 0
            else:
                raise
    finally:
        engine.close()

    result = {
        **base,
        "engine_status": state.get("status"),
        "scope_status": state.get("scope_status") or {},
        "open_reason": state.get("open_reason") or "",
        "l2_w11_target_count": l2_w11_count,
        "store_sha256": path_sha256(path),
    }
    if state.get("status") == "MISSING":
        return {
            **result,
            "status": "MISSING",
            "reason": "no W11PredicateNode state exists",
            "rows": [],
            "row_count": None,
            "missing_not_measured_zero": True,
        }
    active_scopes = {
        scope for scope, status in (state.get("scope_status") or {}).items()
        if status == "SOURCED"
    }
    rows = [
        row for row in (state.get("rows") or [])
        if str(row.get("scope") or "") in active_scopes
    ]
    rows = [
        row for row in rows
        if row.get("source_generation") == generation
        and row.get("package_digest") == package_digest
        and row.get("checkpoint_seq") == checkpoint
        and row.get("source_revision") == revision
    ]

    invalid_reasons: List[str] = []
    for row in rows:
        if row.get("predicate_version") != W11_PREDICATE_VERSION:
            invalid_reasons.append("predicate version mismatch")
        if row.get("status") != "SOURCED":
            invalid_reasons.append("row is not SOURCED")
        if row.get("w_key") != W11_PUBLIC_PACKAGE_ENTRY:
            invalid_reasons.append("non-canonical W11 label")
        if row.get("provenance") != GROUNDED_PROVENANCE:
            invalid_reasons.append("ungrounded provenance")
        if not row.get("source_generation") or not row.get("source_revision"):
            invalid_reasons.append("missing generation/revision")
        if not _SHA256_RE.fullmatch(str(row.get("package_digest") or "")):
            invalid_reasons.append("missing package digest")
        if type(row.get("checkpoint_seq")) is not int or row.get("checkpoint_seq") <= 0:
            invalid_reasons.append("missing checkpoint")
        if not row.get("source_path") or not row.get("source_line") or not row.get("visibility"):
            invalid_reasons.append("missing source visibility evidence")
        if row.get("w11_id_valid") is not True:
            invalid_reasons.append("w11_id recompute mismatch")
        if row.get("content_digest_valid") is not True:
            invalid_reasons.append("content_digest recompute mismatch")
        try:
            evidence = json.loads(str(row.get("evidence") or ""))
        except ValueError:
            evidence = None
        if not isinstance(evidence, dict):
            invalid_reasons.append("structured evidence is missing")
            continue
        if not _SHA256_RE.fullmatch(str(evidence.get("source_sha256") or "")):
            invalid_reasons.append("evidence.source_sha256 is missing or invalid")
        if (
            evidence.get("source_path") != row.get("source_path")
            or evidence.get("source_line") != row.get("source_line")
            or evidence.get("visibility") != row.get("visibility")
            or evidence.get("function_id")
            != f"{row.get('scope')}::{row.get('module')}::{row.get('function')}"
            or evidence.get("evidence_class") != "static_structural_hint"
        ):
            invalid_reasons.append("structured evidence does not match persisted row fields")
    if state.get("status") == "OPEN":
        status = "PARTIAL"
        reason = state.get("open_reason") or "W11 is explicitly open"
    elif not rows:
        status = "PARTIAL"
        reason = "no active W11 row matches the complete generation/package/checkpoint/revision binding"
    elif invalid_reasons:
        status = "PARTIAL"
        reason = "; ".join(sorted(set(invalid_reasons)))
    else:
        status = "LIVE"
        reason = "fresh read-only reader recomputed every row ID/digest and verified the complete binding"
    return {
        **result,
        "status": status,
        "reason": reason,
        "rows": rows,
        "row_count": len(rows),
        "row_ids": sorted(str(row.get("w11_id")) for row in rows),
        "row_digests": sorted(str(row.get("content_digest")) for row in rows),
        "all_row_digests_verified": not invalid_reasons and bool(rows),
        "missing_not_measured_zero": False,
        "source_generations": sorted({str(row.get("source_generation")) for row in rows}),
        "package_bindings": sorted({
            (str(row.get("package_digest")), int(row.get("checkpoint_seq") or 0))
            for row in rows
        }),
    }


def write_w11_depth_store(
    source_envelope: Path | str,
    db_path: Path | str,
    *,
    lock_root: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Validate, write under the fair lock, close, then fresh-read read-only."""
    envelope = load_source_envelope(source_envelope)
    rows = derive_w11_rows(envelope)
    if not rows:
        raise W11GroundingError(
            "complete source has no public/entry function; refusing to manufacture W11 coverage"
        )
    path = resolve_depth_store_path(db_path)
    locks, lock_root_source = resolve_w11_lock_root(path, lock_root)

    from edge_memory.ladybug_graph_engine import (
        LadybugGraphEngine,
        ladybug_fair_writer_lock,
        read_ladybug_writer_state,
    )

    package = envelope["package"]
    with ladybug_fair_writer_lock(locks) as lease:
        if not lease.acquired:
            raise RuntimeError("Ladybug fair writer lock was not acquired")
        engine = LadybugGraphEngine(path, max_num_threads=2)
        try:
            writer = engine.ingest_w11_predicate_state(
                rows=rows,
                provenance=envelope["provenance"],
                source_generation=envelope["source_generation"],
                source_revision=envelope["source_revision"],
                scope=package["name"],
                require_canonical_public_entry=True,
            )
        finally:
            engine.close()
        lease.record_commit("w11_public_package_entry")
        committed_generation = read_ladybug_writer_state(locks)["committed_generation"]

    readback = read_w11_depth_store(
        path,
        expected_source_generation=envelope["source_generation"],
        expected_package_digest=package["package_digest_sha256"],
        expected_checkpoint_seq=package["checkpoint_seq"],
        expected_source_revision=envelope["source_revision"],
    )
    expected_ids = sorted(str(value) for value in writer.get("row_ids", []))
    expected_digests = sorted(str(value) for value in writer.get("row_digests", []))
    actual_ids = sorted(str(row.get("w11_id")) for row in readback.get("rows", []))
    actual_digests = sorted(str(row.get("content_digest")) for row in readback.get("rows", []))
    full_row_set_verified = (
        readback.get("status") == "LIVE"
        and writer.get("rows_written") == len(rows)
        and readback.get("row_count") == len(rows)
        and actual_ids == expected_ids
        and actual_digests == expected_digests
        and len(expected_ids) == len(rows)
        and len(expected_digests) == len(rows)
    )
    readback_verification = {
        "expected_row_ids": expected_ids,
        "expected_row_digests": expected_digests,
        "actual_row_ids": actual_ids,
        "actual_row_digests": actual_digests,
        "expected_row_count": len(rows),
        "full_expected_row_set_verified": full_row_set_verified,
    }
    if not full_row_set_verified and readback.get("status") == "LIVE":
        readback["status"] = "PARTIAL"
        readback["reason"] = "fresh readback did not match the complete expected row ID/digest set"
    return {
        "schema": "shadow.w11-depth-writer-readback.v1",
        "status": "LIVE" if full_row_set_verified else "PARTIAL",
        "store_path": str(path),
        "store_sha256": path_sha256(path),
        "lock_root": str(locks),
        "lock_root_source": lock_root_source,
        "source_generation": envelope["source_generation"],
        "source_revision": envelope["source_revision"],
        "package": package,
        "writer": writer,
        "committed_generation": committed_generation,
        "readback": readback,
        "readback_verification": readback_verification,
        "ipc_effect": "NOT_APPLIED",
        "e2": 0,
        "e3": 0,
        "full_loop_accepted": False,
    }


def _print(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, sort_keys=True, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    extract = commands.add_parser("extract", help="extract real Move visibility facts")
    extract.add_argument("--package-root", required=True)
    extract.add_argument("--package-name", required=True)
    extract.add_argument("--source-revision", required=True)
    extract.add_argument("--checkpoint-seq", required=True, type=int)
    extract.add_argument("--output", required=True)
    write = commands.add_parser("write", help="validate and write canonical W11")
    write.add_argument("--source", required=True)
    write.add_argument("--db-path", required=True)
    write.add_argument("--lock-root")
    read = commands.add_parser("read", help="fresh read-only W11 readback")
    read.add_argument("--db-path", required=True)
    read.add_argument("--expect-source-generation", required=True)
    read.add_argument("--expect-package-digest", required=True)
    read.add_argument("--expect-checkpoint-seq", required=True, type=int)
    read.add_argument("--expect-source-revision", required=True)
    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        if args.command == "extract":
            envelope = extract_source_envelope(
                args.package_root,
                package_name=args.package_name,
                source_revision=args.source_revision,
                checkpoint_seq=args.checkpoint_seq,
            )
            output = Path(args.output).expanduser().resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_name(output.name + ".tmp")
            temporary.write_bytes(_canonical_json(envelope) + b"\n")
            os.replace(temporary, output)
            _print({
                "status": "SOURCED",
                "source_path": str(output),
                "source_sha256": path_sha256(output),
                "source_generation": envelope["source_generation"],
                "package": envelope["package"],
                "functions_read": len(envelope["functions"]),
                "w11_candidates": sum(
                    fact["is_entry_or_public"] is True for fact in envelope["functions"]
                ),
            })
            return 0
        if args.command == "write":
            result = write_w11_depth_store(
                args.source, args.db_path, lock_root=args.lock_root
            )
            _print(result)
            return 0 if result["status"] == "LIVE" else 4
        if args.command == "read":
            result = read_w11_depth_store(
                args.db_path,
                expected_source_generation=args.expect_source_generation,
                expected_package_digest=args.expect_package_digest,
                expected_checkpoint_seq=args.expect_checkpoint_seq,
                expected_source_revision=args.expect_source_revision,
            )
            _print(result)
            return {"LIVE": 0, "PARTIAL": 4, "MISSING": 3}[result["status"]]
    except W11GroundingError as exc:
        _print({
            "status": "MISSING",
            "fail_closed": True,
            "store_written": False,
            "reason": str(exc),
        })
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
