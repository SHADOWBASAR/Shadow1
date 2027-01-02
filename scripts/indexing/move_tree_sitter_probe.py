#!/usr/bin/env python3
"""PKG-148: real Tree-sitter Move AST probe for SHADOW.

Loads the actually selected tree-sitter Move grammar (explicit ``--grammar``,
environment override, worktree copy, or configured absolute fallback) with
``tree_sitter.Language`` and parses real Move modules from this repository.

Honesty contract (no fake parse, no success claimed from an import alone):

* `parse_attempted` is True only when `parser.parse()` really ran in this
  process on at least one repository Move module.
* Every count (nodes, ERROR nodes, functions, calls) comes from walking the
  syntax tree of that actual parse; no number is invented.
* Without a usable backend the probe reports `parse_attempted=False`,
  explicit `unavailable_reasons` and leaves all count fields None.
* `probe(parse=False)` with a grammar that really loaded in this process
  reports its own success status `TREE_SITTER_MOVE_LOADABLE_NO_PARSE`
  (with `parse_attempted=False` and no AST evidence); without a loaded
  grammar the same call stays `BACKEND_UNAVAILABLE_HONEST`.
* The PyPI `tree_sitter_move` binding is never used as a grammar source
  (its wheel is a proven invalid ELF); its import status is evidence only.
* An implicit grammar candidate is accepted only after the loaded library
  also passes a `build_language` + `build_parser` compatibility probe with
  the bound py-tree-sitter runtime; an incompatible candidate is recorded
  and the next candidate is tried.  An explicit ``--grammar`` path stays
  authoritative and never falls back to other candidates.
* Grammar provenance is load-bound: the selected grammar file is captured
  once into a private immutable snapshot file under a unique unguessable
  path, `LoadLibrary` loads exactly that snapshot and never the original
  grammar path, the SHA-256/size are computed from exactly this snapshot,
  the snapshot is verified unchanged immediately after the load, and the
  snapshot file, the captured bytes and the loaded library handle are held
  for the whole parser lifetime.  A parallel replacement of the grammar
  path can never desynchronize the loaded library and its reported
  SHA-256/size, and loading a unique path makes a stale path-keyed loader
  cache (glibc dlopen) impossible: the loader can never serve a previously
  mapped library A while the report hashes a replaced file B.
* Held snapshots are cleaned up at the latest at process end: while a
  parser built from them is in use, the snapshot files, the captured bytes
  and the loaded library handles stay untouched; a process-exit hook then
  releases each loaded library handle (`FreeLibrary` on Windows, `dlclose`
  elsewhere, best effort) and unlinks the snapshot files and the private
  snapshot directory, so a successful probe leaves no private grammar
  snapshot files behind.  A handle or file that cannot be released stays
  honest and is left to OS temp cleanup.
* The snapshot capture itself stays honest under OS pressure: an
  unwritable or full system temp directory makes `mkdtemp`, `os.open` or
  `fsync` raise `OSError`; that failure is converted into
  `MoveTreeSitterUnavailable` with the honest OS reason, a partially
  written snapshot file is discarded, and the probe reports
  `BACKEND_UNAVAILABLE_HONEST` with that reason in `errors` and
  `grammar_rejection_reasons` instead of crashing with an `OSError`
  traceback.  The grammar source file itself is never modified by a
  failed capture.
* Load diagnostics stay separate from parse results: `load_parser` and
  `probe` report the checked grammar candidate list and the rejection
  reasons of non-selected candidates in their own diagnostic fields
  (`grammar_candidates_checked`, `grammar_rejection_reasons`,
  `grammar_fallback_used`); a successfully loaded fallback candidate is a
  diagnostic fact and never a parse error.
* A parse is static analysis, never a runtime acceptance: E2/E3 stay
  untouched and `runtime_acceptance` stays NOT_PERFORMED.

Exit codes of the CLI: 0 real parse of all requested sources without ERROR
nodes, 4 real parse with ERROR nodes or per-source errors, 3 no usable
backend or no resolvable sources (honest unavailable), 2 usage error.
"""
from __future__ import annotations

import argparse
import atexit
import ctypes
import hashlib
import importlib
import importlib.metadata
import json
import os
import platform
import sys
import tempfile
import uuid
import warnings
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
TASK_ID = "PKG-148-TREE-SITTER-MOVE-AST-20261224"
PROBE_SCHEMA_VERSION = "pkg148-move-tree-sitter-probe-v1"

GRAMMAR_ENV_VARS = ("SHADOW_TREE_SITTER_MOVE_SO", "SHADOW_TREE_SITTER_MOVE_LIB", "SHADOW_MOVE_TS_LIB")
CANONICAL_MOVE_GRAMMAR = "/srv/shadow/prod/runtime/tree-sitter/move.so"
GRAMMAR_FALLBACK_RELATIVE = (".tree_sitter_cache/move.so", "build/tree-sitter-move/move.so", "build/tree-sitter-move/move.dll")
GRAMMAR_FALLBACK_ABSOLUTE = (
    # Legacy discovery locations.  New deployments use CANONICAL_MOVE_GRAMMAR;
    # these entries remain only so older VMs keep working during cutover.
    "/opt/shadow/tools/skry/third-party/sui/external-crates/move/tooling/tree-sitter/build/move.so",
    "/opt/shadow/tools/skry/move.so",
    "/opt/shadow/shared/grammars/move.so",
    "/opt/tree-sitter-move/move.so",
    "/usr/local/lib/tree-sitter-move.so",
)
GRAMMAR_SYMBOL = "tree_sitter_move"
GRAMMAR_SOURCE_HINT = "direct grammar path; no remote provenance inferred"

_MOVESTDLIB_BASE = "data/cloud_results_backup/vm_spot/navi_prime_mock_package/build/navi_prime_mock/sources/dependencies"
DEFAULT_SOURCE_RELPATHS = (
    _MOVESTDLIB_BASE + "/MoveStdlib/option.move",
    _MOVESTDLIB_BASE + "/MoveStdlib/vector.move",
    _MOVESTDLIB_BASE + "/MoveStdlib/string.move",
)
INVALID_CONTROL_SOURCE = b"module 0x42::broken {\n  fun f( {\n    let = ;\n  }\n}\n"

FUNCTION_NODE_TYPES = ("function_definition", "macro_function_definition")
CALL_NODE_TYPES = ("call_expression", "macro_call_expression")
CALLEE_NODE_TYPES = ("name_expression", "dot_expression", "module_access", "identifier", "variable_identifier")
MACRO_CALLEE_NODE_TYPES = ("macro_module_access", "macro")
MAX_FUNCTIONS_PER_SOURCE = 60
MAX_CALLS_PER_SOURCE = 40
MAX_NODE_TYPES = 30


class MoveTreeSitterUnavailable(RuntimeError):
    """Raised when no usable Tree-sitter Move backend exists in this environment."""


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_sitter_runtime_version(tree_sitter_module: Any) -> str:
    """Return the bound py-tree-sitter version for API/ABI diagnostics."""
    module_version = getattr(tree_sitter_module, "__version__", None)
    if module_version:
        return str(module_version)
    try:
        return str(importlib.metadata.version("tree-sitter"))
    except Exception:
        return "unknown"


def _describe_binary_head(head: bytes) -> dict[str, Any]:
    """Identify ELF/PE header facts from bytes that were already read."""
    if head[:4] == b"\x7fELF":
        little = head[5] == 1
        order = "little" if little else "big"
        elf_class = 64 if head[4] == 2 else 32
        e_type = int.from_bytes(head[16:18], order)
        e_machine = int.from_bytes(head[18:20], order)
        type_names = {2: "ET_EXEC", 3: "ET_DYN"}
        machine_names = {3: "x86", 40: "arm", 62: "x86_64", 183: "aarch64", 243: "riscv64"}
        return {
            "format": "ELF" + str(elf_class) + "-" + machine_names.get(e_machine, hex(e_machine)),
            "magic_hex": head[:6].hex(),
            "elf_class": elf_class,
            "elf_endian": "LSB" if little else "MSB",
            "e_type": e_type,
            "e_type_name": type_names.get(e_type, "ET_" + str(e_type)),
            "e_machine": e_machine,
            "e_machine_name": machine_names.get(e_machine, hex(e_machine)),
        }
    if head[:2] == b"MZ":
        return {"format": "PE-windows-binary", "magic_hex": head[:2].hex()}
    return {"format": "unknown", "magic_hex": head[:8].hex()}


def describe_binary(path: Path) -> dict[str, Any]:
    """Identify ELF/PE header facts by reading bytes only (no library load)."""
    try:
        with Path(path).open("rb") as handle:
            head = handle.read(64)
    except OSError as exc:
        return {"format": "unreadable", "error": type(exc).__name__ + ": " + str(exc)}
    return _describe_binary_head(head)


def grammar_info(
    grammar_path: Path,
    *,
    source_hint: str | None = None,
    load_verified: bool = False,
    snapshot: bytes | None = None,
    snapshot_path: str | Path | None = None,
) -> dict[str, Any]:
    """Describe the selected grammar; hash the load-bound snapshot when given.

    ``snapshot`` is the immutable byte-for-byte copy captured by
    `load_grammar_library` into its private snapshot file
    (``snapshot_path``) at load time.  When present it is the only hash
    input, so a parallel replacement of ``grammar_path`` after the capture
    can never desynchronize the loaded library and its reported
    SHA-256/size.  Without a snapshot the selected file is read at call
    time (previous behaviour, kept for direct callers without a
    load-bound copy).
    """
    # Keep provenance bound to the same absolute file used for the load.
    path = Path(grammar_path).resolve()
    if snapshot is not None:
        sha256 = hashlib.sha256(snapshot).hexdigest()
        size_bytes = len(snapshot)
        head: bytes | None = snapshot[:64]
        hash_source = "load_time_immutable_copy"
        hash_origin = (
            "computed from exactly the private immutable snapshot file that was captured from "
            "the selected grammar immediately before the library load, loaded by ctypes from "
            "its unique path, held during parser use and cleaned up at the latest at process end"
        )
    else:
        sha256 = sha256_file(path)
        size_bytes = path.stat().st_size
        head = None
        hash_source = "selected_file_at_call_time"
        hash_origin = "computed from the selected file"
    info: dict[str, Any] = {
        "path": str(path),
        "sha256": sha256,
        "size_bytes": size_bytes,
        "sha256_source": hash_source,
    }
    if snapshot_path is not None:
        info["snapshot_path"] = str(snapshot_path)
    info.update(_describe_binary_head(head) if head is not None else describe_binary(path))
    origin = source_hint or GRAMMAR_SOURCE_HINT
    verification = (
        "ctypes load and tree_sitter_move symbol verified in this process"
        if load_verified
        else "library load not verified by grammar_info"
    )
    loaded_from = (
        "; the library was loaded from the private snapshot " + str(snapshot_path)
        if snapshot_path is not None
        else ""
    )
    info["source_hint"] = (
        f"{origin}; actual selected grammar: {path}{loaded_from}; SHA-256 {info['sha256']} "
        f"{hash_origin}; {verification}; remote SSH verification not performed by this probe"
    )
    info["verification"] = {
        "selected_file_sha256": info["sha256"],
        "library_load_and_symbol": "VERIFIED_IN_THIS_PROCESS" if load_verified else "NOT_VERIFIED",
        "remote_ssh": "NOT_PERFORMED_BY_THIS_PROBE",
    }
    return info


def grammar_candidates(repo_root: Path = ROOT) -> list[dict[str, Any]]:
    root = Path(repo_root)
    ordered: list[Path] = []
    origins: dict[str, str] = {}
    for var in GRAMMAR_ENV_VARS:
        value = (os.environ.get(var) or "").strip()
        if value:
            path = Path(value)
            ordered.append(path)
            origins[str(path)] = f"environment variable {var}"
    canonical = Path(CANONICAL_MOVE_GRAMMAR)
    ordered.append(canonical)
    origins[str(canonical)] = "canonical production grammar target"
    for rel in GRAMMAR_FALLBACK_RELATIVE:
        path = root / rel
        ordered.append(path)
        origins[str(path)] = f"worktree fallback {rel}"
    for item in GRAMMAR_FALLBACK_ABSOLUTE:
        path = Path(item)
        ordered.append(path)
        origins[str(path)] = "configured absolute fallback candidate"
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in ordered:
        key = str(item)
        if key in seen:
            continue
        seen.add(key)
        result.append({"path": key, "exists": item.is_file(), "source_hint": origins.get(key, GRAMMAR_SOURCE_HINT)})
    return result


def _resolve_grammar_with_library(
    repo_root: Path = ROOT,
    grammar_path: str | Path | None = None,
    tree_sitter_module: Any | None = None,
) -> tuple[Path | None, list[dict[str, Any]], list[str], tuple[int, dict[str, Any]] | None]:
    """Resolve and really load one grammar, retaining every candidate failure.

    Implicit candidates are accepted only after the loaded library also passes
    a `build_language` + `build_parser` compatibility probe with the provided
    `tree_sitter_module`; on failure the next candidate is tried.  Without a
    runtime module only the library load is verifiable here.  An explicit
    ``--grammar`` path stays authoritative and never falls back; its
    language/parser compatibility is proven by `load_parser` itself.
    """
    candidates = grammar_candidates(repo_root)
    if grammar_path is not None:
        # An explicit path is authoritative: no silent fallback to other candidates.
        # Path("./move.so") stringifies to "move.so"; resolving before the
        # file check and dlopen prevents Linux loader search-path confusion.
        explicit = Path(grammar_path).resolve()
        listed = [{
            "path": str(explicit),
            "exists": explicit.is_file(),
            "source_hint": "explicit --grammar path",
        }]
        candidates = listed + [item for item in candidates if item["path"] != str(explicit)]
        if not explicit.is_file():
            return None, candidates, ["explicit grammar path does not exist: " + str(explicit)], None
        try:
            loaded = load_grammar_library(explicit)
        except MoveTreeSitterUnavailable as exc:
            error = str(exc)
            listed[0]["load_error"] = error
            return None, candidates, [error], None
        listed[0]["load_verified"] = True
        return explicit, candidates, [], loaded
    errors: list[str] = []
    for candidate in candidates:
        path = Path(candidate["path"])
        if not candidate["exists"]:
            continue
        try:
            if not path.is_file() or path.stat().st_size == 0:
                errors.append(str(path) + ": not a non-empty regular file")
                continue
        except OSError as exc:
            errors.append(str(path) + ": " + type(exc).__name__ + ": " + str(exc))
            continue
        try:
            loaded = load_grammar_library(path)
        except MoveTreeSitterUnavailable as exc:
            error = str(exc)
            candidate["load_error"] = error
            errors.append(error)
            continue
        candidate["load_verified"] = True
        if tree_sitter_module is None:
            # No runtime module provided (plain resolve_grammar): only the
            # library load is verifiable here.  load_parser always passes its
            # imported tree_sitter runtime, so the real parser path always
            # runs the compatibility probe below before accepting.
            return path, candidates, errors, loaded
        try:
            # Implicit candidates are accepted only after the loaded library
            # also passes the build_language + build_parser compatibility
            # probe with the bound runtime; an ABI-incompatible candidate is
            # recorded and the next candidate is tried instead.
            language, _method, _notes = build_language(tree_sitter_module, loaded[0])
            build_parser(tree_sitter_module, language)
        except Exception as exc:
            error = (
                str(path) + " loads and exports " + GRAMMAR_SYMBOL
                + " but failed the build_language+build_parser compatibility probe with the bound py-tree-sitter runtime: "
                + type(exc).__name__ + ": " + str(exc)
            )
            candidate["compatibility_error"] = error
            errors.append(error)
            continue
        candidate["compatibility_verified"] = True
        return path, candidates, errors, loaded
    return None, candidates, errors, None


def resolve_grammar(
    repo_root: Path = ROOT,
    grammar_path: str | Path | None = None,
    tree_sitter_module: Any | None = None,
) -> tuple[Path | None, list[dict[str, Any]], list[str]]:
    """Resolve a loadable grammar; only implicit candidates may fall through.

    With a provided `tree_sitter_module` implicit acceptance additionally
    requires the `build_language` + `build_parser` compatibility probe;
    `load_parser` always passes its imported runtime, so the real parser
    path never accepts an ABI-incompatible implicit candidate.
    """
    grammar, candidates, errors, _loaded = _resolve_grammar_with_library(repo_root, grammar_path, tree_sitter_module=tree_sitter_module)
    return grammar, candidates, errors


# Grammar snapshots held for the parser lifetime: every entry keeps the
# private immutable snapshot file (a unique path, never the original
# grammar path) together with its captured bytes and the loaded library
# handle, so neither the hash input nor the mapped grammar can be
# invalidated, replaced or unloaded while a parser built from them is in
# use.  Successful snapshots are never deleted early; they are cleaned up
# at the latest at process end by `_release_held_grammar_snapshots`
# (registered with atexit below), which releases each loader handle first
# so the unlink can also succeed on Windows.
_HELD_GRAMMAR_SNAPSHOTS: list[dict[str, Any]] = []

# Private directory for the grammar snapshot files, created on first use.
_GRAMMAR_SNAPSHOT_DIR: Path | None = None


def _private_grammar_snapshot_dir() -> Path:
    """Return the private directory that holds the grammar snapshot files.

    Created once per process via `tempfile.mkdtemp`: 0700 on POSIX, the
    per-user temp directory on Windows.  Every snapshot file inside gets a
    unique unguessable name, so no other process can predict or race on
    the path that is actually loaded.
    """
    global _GRAMMAR_SNAPSHOT_DIR
    directory = _GRAMMAR_SNAPSHOT_DIR
    if directory is None or not directory.is_dir():
        directory = Path(tempfile.mkdtemp(prefix="shadow-move-grammar-snapshot-"))
        _GRAMMAR_SNAPSHOT_DIR = directory
    return directory


def _discard_grammar_snapshot(snapshot_path: Path) -> None:
    """Best-effort removal of a snapshot file that no successful load holds."""
    path = Path(snapshot_path)
    try:
        # Snapshots are created without write permission (creation mode
        # 0o400), so the permission must be restored before the unlink can
        # succeed; this is our own private file, never a held snapshot.
        os.chmod(path, 0o600)
    except OSError:
        pass
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # A snapshot that is already mapped by the loader (a real load that
        # failed after a successful dlopen) cannot be unlinked on Windows;
        # it stays in the private temp directory and is left to OS temp
        # cleanup.
        pass


def _free_grammar_library_handle(library: Any) -> None:
    """Release the OS loader handle of a loaded grammar library (best effort).

    A Windows loader handle keeps its snapshot file mapped and therefore
    undeletable, so it must be released before the snapshot unlink can
    succeed; on POSIX the release is optional for the unlink but still
    frees the mapping at process end.  Objects without a loader handle
    (for example test fakes) are skipped.  This never raises: a handle
    that cannot be released keeps the cleanup honest and the remaining
    file is left to OS temp cleanup.
    """
    handle = getattr(library, "_handle", None)
    if not handle:
        return
    try:
        if platform.system() == "Windows":
            ctypes.WinDLL("kernel32", use_last_error=True).FreeLibrary(ctypes.c_void_p(handle))
            return
        libdl = None
        for candidate in ("libc.so.6", "libdl.so.2"):
            try:
                candidate_library = ctypes.CDLL(candidate)
            except OSError:
                continue
            if hasattr(candidate_library, "dlclose"):
                libdl = candidate_library
                break
        if libdl is None:
            libdl = ctypes.CDLL(None)
        libdl.dlclose(ctypes.c_void_p(handle))
    except Exception:
        # A handle that cannot be released keeps the snapshot mapped; the
        # unlink below then fails and the file stays for OS temp cleanup.
        # The process-exit cleanup must never raise.
        pass


def _release_held_grammar_snapshots() -> None:
    """Clean up every successfully held grammar snapshot at process end.

    While a parser is in use nothing is removed: the held snapshots stay
    on disk and mapped for the whole parser lifetime.  This hook runs at
    the latest at process end (registered via ``atexit``): it releases
    each loaded library handle first (a Windows loader handle keeps the
    snapshot file undeletable), then unlinks every held snapshot file and
    removes the private snapshot directory.  Every step is best effort
    and never raises; a handle or file that cannot be released stays
    honest and is left to OS temp cleanup.
    """
    entries = list(_HELD_GRAMMAR_SNAPSHOTS)
    _HELD_GRAMMAR_SNAPSHOTS.clear()
    for entry in entries:
        _free_grammar_library_handle(entry.get("library"))
        try:
            _discard_grammar_snapshot(Path(entry["snapshot_path"]))
        except Exception:
            # Defence in depth: the discard helper already swallows OS
            # errors; anything else must still never break process exit.
            pass
    directory = _GRAMMAR_SNAPSHOT_DIR
    if directory is not None:
        try:
            directory.rmdir()
        except OSError:
            # Not empty (a snapshot could not be unlinked) or already
            # removed: both stay honest; remaining files are left to OS
            # temp cleanup.
            pass


# Held grammar snapshots stay usable for the whole parser lifetime; this
# process-exit hook cleans them up at the latest at process end.
atexit.register(_release_held_grammar_snapshots)


def _write_private_grammar_snapshot(source: Path) -> tuple[Path, bytes]:
    """Capture the grammar bytes once into a private immutable snapshot file.

    The snapshot is created exclusively (`O_CREAT | O_EXCL` with creation
    mode 0o400, i.e. read-only on POSIX and carrying the read-only
    attribute on Windows through the msvcrt creation mode) under a unique
    unguessable path in the private snapshot directory, written exactly
    once with the bytes read from ``source``, flushed and fsynced.  The
    original grammar path is never written, modified or loaded during the
    capture.  Returns the snapshot
    path and the captured bytes; both describe one immutable unit,
    whatever a parallel writer does to `source` afterwards.

    Every OS-level failure of the capture itself is converted into
    `MoveTreeSitterUnavailable` with the honest OS reason: creating the
    private snapshot directory (`tempfile.mkdtemp`), creating the snapshot
    file (`os.open`) and writing it (`write`/`flush`/`fsync`).  An
    unwritable or full system temp directory therefore reaches the caller
    as one honest unavailable reason (reported by `probe` as
    `BACKEND_UNAVAILABLE_HONEST`) instead of escaping as a raw `OSError`
    traceback; a partially written snapshot file is always discarded
    before the raise, and the grammar source file is never modified by a
    failed capture.
    """
    data = _read_grammar_file_once(source)
    try:
        directory = _private_grammar_snapshot_dir()
    except OSError as exc:
        raise MoveTreeSitterUnavailable(
            "cannot create the private grammar snapshot directory in the system temp directory: "
            + type(exc).__name__ + ": " + str(exc)
        ) from exc
    snapshot_path = directory / (
        "move-grammar-" + str(os.getpid()) + "-" + uuid.uuid4().hex + (source.suffix or "")
    )
    try:
        descriptor = os.open(snapshot_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    except OSError as exc:
        # An O_CREAT | O_EXCL failure cannot leave a partial file behind;
        # the discard still runs so even an exotic creator failure cannot
        # leak a snapshot path.
        _discard_grammar_snapshot(snapshot_path)
        raise MoveTreeSitterUnavailable(
            "cannot create the private grammar snapshot file " + str(snapshot_path)
            + " in the private snapshot directory: " + type(exc).__name__ + ": " + str(exc)
        ) from exc
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        # A snapshot that could not be written completely (for example a
        # full disk at fsync) must never be loaded: discard the partial
        # file and report the honest OS reason.
        _discard_grammar_snapshot(snapshot_path)
        raise MoveTreeSitterUnavailable(
            "cannot write the private grammar snapshot file " + str(snapshot_path)
            + " completely; the partial snapshot was discarded: "
            + type(exc).__name__ + ": " + str(exc)
        ) from exc
    except BaseException:
        _discard_grammar_snapshot(snapshot_path)
        raise
    return snapshot_path, data


def _mark_grammar_snapshot_readonly(snapshot_path: Path) -> None:
    """Mark a held snapshot read-only (best effort; defence in depth)."""
    try:
        os.chmod(snapshot_path, 0o400)
    except OSError:
        # The exclusive unique path already isolates the snapshot; the
        # read-only marking is additional hardening only.
        pass


def _read_grammar_file_once(path: Path) -> bytes:
    """Read the grammar file exactly once as one immutable in-memory copy."""
    try:
        with Path(path).open("rb") as handle:
            return handle.read()
    except OSError as exc:
        raise MoveTreeSitterUnavailable(
            "cannot read grammar bytes from " + str(path) + ": " + type(exc).__name__ + ": " + str(exc)
        ) from exc


def load_grammar_library(grammar_path: Path) -> tuple[int, dict[str, Any]]:
    """ctypes-load the grammar from a private immutable snapshot file.

    The selected grammar file itself is never passed to `LoadLibrary`:
    its bytes are captured once into a private snapshot file under a
    unique unguessable path, the library is loaded from exactly that
    snapshot path, the snapshot is verified unchanged immediately after
    the load, and the reported SHA-256/size are computed from exactly
    this snapshot.  Snapshot file, captured bytes and the loaded library
    handle are held for the whole parser lifetime.  Because every load
    uses its own unique path, a path-keyed loader cache (glibc dlopen
    caches by pathname) can never serve a previously mapped library A for
    a later load while the report hashes the replaced file B.
    ``info["snapshot"]`` carries the load-bound provenance; the internal
    ``info["snapshot_bytes"]`` key holds the raw copy and is kept out of
    the serializable parser info by `load_parser`.
    """
    path = Path(grammar_path).resolve()
    info: dict[str, Any] = {"source_grammar_path": str(path), "symbol": GRAMMAR_SYMBOL}
    snapshot_path, snapshot = _write_private_grammar_snapshot(path)
    try:
        library = ctypes.cdll.LoadLibrary(str(snapshot_path))
    except OSError as exc:
        _discard_grammar_snapshot(snapshot_path)
        raise MoveTreeSitterUnavailable(
            "ctypes cannot load the private grammar snapshot " + str(snapshot_path)
            + " (captured from " + str(path) + ") on " + platform.system() + "/" + platform.machine()
            + ": " + type(exc).__name__ + ": " + str(exc)
        ) from exc
    symbol = getattr(library, GRAMMAR_SYMBOL, None)
    if symbol is None:
        _discard_grammar_snapshot(snapshot_path)
        raise MoveTreeSitterUnavailable(
            str(path) + " (loaded from the private snapshot " + str(snapshot_path)
            + ") does not export " + GRAMMAR_SYMBOL
        )
    symbol.restype = ctypes.c_void_p
    pointer = symbol()
    if not pointer:
        _discard_grammar_snapshot(snapshot_path)
        raise MoveTreeSitterUnavailable(
            GRAMMAR_SYMBOL + "() returned NULL for " + str(path)
            + " (loaded from the private snapshot " + str(snapshot_path) + ")"
        )
    if _read_grammar_file_once(snapshot_path) != snapshot:
        # The private snapshot itself changed between the write and the
        # load, so the mapped library and the captured bytes would no
        # longer be the same file; refuse instead of reporting an
        # ambiguous provenance.
        _discard_grammar_snapshot(snapshot_path)
        raise MoveTreeSitterUnavailable(
            "private grammar snapshot " + str(snapshot_path) + " (captured from " + str(path)
            + ") changed while it was being loaded; refusing ambiguous grammar provenance"
        )
    _mark_grammar_snapshot_readonly(snapshot_path)
    info["library_path"] = str(snapshot_path)
    info["language_pointer_hex"] = hex(int(pointer))
    info["snapshot_bytes"] = snapshot
    info["snapshot"] = {
        "source_path": str(path),
        "snapshot_path": str(snapshot_path),
        "sha256": hashlib.sha256(snapshot).hexdigest(),
        "size_bytes": len(snapshot),
        "unique_load_path": True,
        "held_during_parser_use": True,
        "cleaned_up_at_process_end": True,
        "provenance": (
            "the selected grammar file was captured once into a private immutable snapshot under a "
            "unique unguessable path; ctypes loaded exactly that snapshot, never the original "
            "path, so neither a parallel replacement of the grammar path nor a path-keyed loader "
            "cache (glibc dlopen) can serve a different library than the hashed one; the snapshot "
            "was verified unchanged immediately after the load and is held together with the "
            "loaded library handle for the whole parser lifetime; the held snapshot is cleaned up "
            "at the latest at process end by releasing the loader handle first and then unlinking "
            "the snapshot file (best effort; failures stay with OS temp cleanup)"
        ),
    }
    _HELD_GRAMMAR_SNAPSHOTS.append({
        "source_path": str(path),
        "snapshot_path": str(snapshot_path),
        "bytes": snapshot,
        "library": library,
    })
    return int(pointer), info


def build_language(tree_sitter_module: Any, pointer: int) -> tuple[Any, str, list[str]]:
    """Construct tree_sitter.Language from a raw TSLanguage pointer (capsule first, int fallback)."""
    notes: list[str] = []
    try:
        capsule_new = ctypes.pythonapi.PyCapsule_New
        capsule_new.restype = ctypes.py_object
        capsule_new.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
        capsule = capsule_new(pointer, b"tree_sitter.Language", None)
        return tree_sitter_module.Language(capsule), "capsule", notes
    except Exception as exc:
        notes.append("capsule construction failed: " + type(exc).__name__ + ": " + str(exc))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return tree_sitter_module.Language(pointer), "int-pointer-deprecated", notes
    except Exception as exc:
        notes.append("int-pointer construction failed: " + type(exc).__name__ + ": " + str(exc))
    try:
        return tree_sitter_module.Language(pointer, "move"), "int-pointer-with-name", notes
    except Exception as exc:
        notes.append("int-pointer-with-name construction failed: " + type(exc).__name__ + ": " + str(exc))
    raise MoveTreeSitterUnavailable("tree_sitter.Language rejected the raw grammar pointer: " + "; ".join(notes))


def build_parser(tree_sitter_module: Any, language: Any) -> Any:
    """Build a parser and make sure the language is really attached.

    Some tree_sitter versions accept a constructor argument but leave the
    parser without a language, which only fails later at parse time; the
    explicit attach avoids that silent gap.
    """
    constructor_error: Exception | None = None
    try:
        parser = tree_sitter_module.Parser(language)
    except Exception as exc:
        constructor_error = exc
        try:
            parser = tree_sitter_module.Parser()
        except Exception as fallback_exc:
            version = tree_sitter_runtime_version(tree_sitter_module)
            raise MoveTreeSitterUnavailable(
                f"tree_sitter {version} could not construct a parser for the Move grammar: "
                f"constructor {type(exc).__name__}: {exc}; "
                f"no-argument constructor {type(fallback_exc).__name__}: {fallback_exc}"
            ) from fallback_exc
    attached = False
    try:
        attached = parser.language is language or parser.language == language
    except Exception:
        attached = False
    if not attached:
        try:
            # py-tree-sitter <= 0.24 exposes set_language(); newer releases
            # use the writable language property.  Both can reject an
            # incompatible grammar ABI with ValueError.
            if hasattr(parser, "set_language"):
                parser.set_language(language)
            elif hasattr(parser, "language"):
                parser.language = language
            else:
                raise AttributeError("parser exposes neither a language property nor set_language")
        except Exception as exc:
            version = tree_sitter_runtime_version(tree_sitter_module)
            constructor_note = (
                f"; constructor {type(constructor_error).__name__}: {constructor_error}"
                if constructor_error is not None
                else ""
            )
            raise MoveTreeSitterUnavailable(
                f"tree_sitter {version} could not attach the Move grammar language; "
                f"the grammar ABI may be incompatible with the bound py-tree-sitter runtime: "
                f"{type(exc).__name__}: {exc}{constructor_note}"
            ) from exc
    return parser


def walk_nodes(node: Any) -> Iterable[Any]:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        index = current.child_count
        while index > 0:
            index -= 1
            stack.append(current.child(index))


def node_text(source: bytes, node: Any) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", "replace")


def _named_children(node: Any) -> list[Any]:
    getter = getattr(node, "named_children", None)
    if getter is not None:
        try:
            return list(getter)
        except Exception:
            pass
    result = []
    for index in range(node.child_count):
        child = node.child(index)
        if bool(getattr(child, "is_named", True)):
            result.append(child)
    return result


def _point_parts(point: Any) -> tuple[int, int]:
    try:
        return int(point[0]), int(point[1])
    except Exception:
        return int(getattr(point, "row", 0)), int(getattr(point, "column", 0))


def _function_name(source: bytes, node: Any) -> str | None:
    for child in walk_nodes(node):
        if child.type == "function_identifier":
            return node_text(source, child)
    return None


def _callee(source: bytes, call_node: Any) -> str | None:
    for child in _named_children(call_node):
        if child.type in CALLEE_NODE_TYPES:
            return node_text(source, child)
    for child in _named_children(call_node):
        if child.type in MACRO_CALLEE_NODE_TYPES:
            return node_text(source, child).rstrip("!")
    return None


def _arg_count(call_node: Any) -> int:
    for child in _named_children(call_node):
        if child.type == "arg_list":
            return len(_named_children(child))
    return 0


def extract_move_symbols(source: bytes, root: Any) -> dict[str, Any]:
    nodes = list(walk_nodes(root))
    error_nodes = [node for node in nodes if node.type == "ERROR"]
    missing_nodes = [node for node in nodes if bool(getattr(node, "is_missing", False))]
    functions: list[dict[str, Any]] = []
    for node in nodes:
        if node.type in FUNCTION_NODE_TYPES:
            row, column = _point_parts(node.start_point)
            end_row, end_column = _point_parts(node.end_point)
            functions.append({
                "name": _function_name(source, node),
                "kind": node.type,
                "start_row_0based": row,
                "start_line_1based": row + 1,
                "start_column_0based": column,
                "end_row_0based": end_row,
                "end_line_1based": end_row + 1,
                "end_column_0based": end_column,
                "start_byte": int(node.start_byte),
                "end_byte": int(node.end_byte),
            })
    calls: list[dict[str, Any]] = []
    for node in nodes:
        if node.type in CALL_NODE_TYPES:
            row, column = _point_parts(node.start_point)
            calls.append({
                "callee": _callee(source, node),
                "kind": node.type,
                "arg_count": _arg_count(node),
                "start_row_0based": row,
                "start_line_1based": row + 1,
                "start_column_0based": column,
            })
    histogram = Counter(node.type for node in nodes)
    return {
        "root_type": str(root.type),
        "has_error": bool(root.has_error),
        "node_count": len(nodes),
        "error_node_count": len(error_nodes),
        "missing_node_count": len(missing_nodes),
        "function_count": len(functions),
        "call_count": len(calls),
        "functions": functions[:MAX_FUNCTIONS_PER_SOURCE],
        "calls": calls[:MAX_CALLS_PER_SOURCE],
        "node_type_histogram": dict(histogram.most_common(MAX_NODE_TYPES)),
    }


def parse_bytes(parser: Any, source: bytes, label: str) -> dict[str, Any]:
    """Run a real parser.parse() call and return AST facts for the given bytes."""
    tree = parser.parse(source)
    result: dict[str, Any] = {"label": label, "source_bytes": len(source)}
    result.update(extract_move_symbols(source, tree.root_node))
    return result


def resolve_sources(repo_root: Path = ROOT, sources: Iterable[str | Path] | None = None) -> tuple[list[Path], list[str]]:
    root = Path(repo_root).resolve()
    requested = [Path(item) for item in sources] if sources is not None else [Path(item) for item in DEFAULT_SOURCE_RELPATHS]
    found: list[Path] = []
    missing: list[str] = []
    for item in requested:
        candidate = (item if item.is_absolute() else root / item).resolve()
        if candidate.is_file():
            found.append(candidate)
        else:
            missing.append(str(item))
    return found, missing


def load_parser(repo_root: Path = ROOT, grammar_path: str | Path | None = None) -> tuple[Any, dict[str, Any]]:
    """Build a configured Move parser or raise MoveTreeSitterUnavailable with the honest reason.

    The returned parser info carries the checked grammar candidate list and
    the rejection reasons of non-selected candidates as separate diagnostic
    fields (`grammar_candidates_checked`, `grammar_rejection_reasons`,
    `grammar_fallback_used`); a successfully loaded fallback candidate is a
    selection diagnostic and never a parse error.  A raised
    `MoveTreeSitterUnavailable` carries the same two structured fields as
    instance attributes so reporting callers can show them as diagnostics
    separately from the error message.
    """
    try:
        tree_sitter = importlib.import_module("tree_sitter")
    except Exception as exc:
        raise MoveTreeSitterUnavailable("tree_sitter python module not importable in this environment: " + type(exc).__name__ + ": " + str(exc)) from exc
    grammar, candidates, grammar_errors, loaded = _resolve_grammar_with_library(repo_root, grammar_path, tree_sitter_module=tree_sitter)
    if grammar is None:
        error = MoveTreeSitterUnavailable(
            "no usable Move grammar candidate (searched: " + ", ".join(item["path"] for item in candidates) + ")"
            + ("; " + "; ".join(grammar_errors) if grammar_errors else "")
        )
        error.grammar_candidates_checked = candidates
        error.grammar_rejection_reasons = grammar_errors
        raise error
    if loaded is None:
        error = MoveTreeSitterUnavailable("internal grammar resolver returned no loaded library for " + str(grammar))
        error.grammar_candidates_checked = candidates
        error.grammar_rejection_reasons = grammar_errors
        raise error
    pointer, library_info = loaded
    grammar_snapshot = library_info.get("snapshot_bytes")
    try:
        language, method, notes = build_language(tree_sitter, pointer)
        parser = build_parser(tree_sitter, language)
    except MoveTreeSitterUnavailable as exc:
        # Keep the selection diagnostics available even when the selected
        # grammar fails the language/parser construction.
        exc.grammar_candidates_checked = candidates
        exc.grammar_rejection_reasons = grammar_errors
        raise
    info: dict[str, Any] = {
        "tree_sitter_version": tree_sitter_runtime_version(tree_sitter),
        "tree_sitter_module": getattr(tree_sitter, "__file__", None),
        "grammar": grammar_info(
            grammar,
            source_hint=next(
                (item.get("source_hint") for item in candidates if item.get("path") == str(grammar)),
                GRAMMAR_SOURCE_HINT,
            ),
            load_verified=True,
            # Hash the immutable snapshot captured at load time, never a
            # later state of the grammar path (load/hash race fix).
            snapshot=grammar_snapshot,
            snapshot_path=(library_info.get("snapshot") or {}).get("snapshot_path"),
        ),
        "language_construction": method,
        "language_construction_notes": notes,
        "grammar_candidates_checked": candidates,
        "grammar_rejection_reasons": grammar_errors,
        "grammar_fallback_used": bool(grammar_errors),
        "grammar_fallback_policy": (
            "checked candidates and rejection reasons are grammar-selection diagnostics; "
            "a successfully loaded fallback candidate is never a parse error"
        ),
    }
    # Keep the raw snapshot bytes out of the parser info (it stays
    # JSON-serializable); the copy itself stays held in the module-level
    # snapshot registry for the parser lifetime.
    info.update({key: value for key, value in library_info.items() if key != "snapshot_bytes"})
    return parser, info


def _negative_control_error(control: Any) -> str | None:
    """Return an explicit error unless the invalid-source control passed."""
    if isinstance(control, dict) and control.get("ok") is True:
        return None
    if isinstance(control, dict) and control.get("error"):
        return "negative control failed: " + str(control["error"])
    return (
        "negative control failed: invalid Move snippet did not produce "
        "has_error=True with at least one ERROR node"
    )


def _finalize_result(result: dict[str, Any]) -> dict[str, Any]:
    parsed = result.get("parse_attempted") is True and bool(result.get("parsed_sources"))
    control = result.get("negative_control")
    control_error = _negative_control_error(control) if parsed or control is not None else None
    if control_error:
        errors = result.setdefault("errors", [])
        if control_error not in errors:
            errors.append(control_error)
    if parsed:
        if result.get("has_error") is False and not result.get("errors") and control_error is None:
            result["status"] = "REAL_PARSE_OK"
        else:
            result["status"] = "REAL_PARSE_WITH_ERRORS"
        result["backend"] = "tree_sitter_move"
        result["backend_status"] = "TREE_SITTER_MOVE_REAL_PARSE"
    else:
        result["parse_attempted"] = False
        if (
            result.get("parser_configured") is True
            and result.get("backend_status") == "TREE_SITTER_MOVE_LOADABLE_NO_PARSE"
        ):
            # The grammar really loaded in this process, but the caller
            # disabled parsing: that is the probe's own success status, not
            # an unavailable claim.  parse_attempted stays False and no AST
            # evidence (parsed_sources/totals/has_error) is produced or
            # implied.
            result["status"] = "TREE_SITTER_MOVE_LOADABLE_NO_PARSE"
        else:
            result["status"] = "BACKEND_UNAVAILABLE_HONEST"
            result["backend"] = "STRUCTURAL_ONLY_NOT_TREE_SITTER"
            if result.get("parser_configured") is True and result.get("backend_status") != "TREE_SITTER_MOVE_LOADABLE_NO_PARSE":
                result["backend_status"] = "STRUCTURAL_ONLY_NOT_TREE_SITTER"
            if not result.get("unavailable_reasons") and not result.get("errors"):
                result.setdefault("unavailable_reasons", []).append("no usable backend in this environment")
    result["fake_parse"] = False
    result["runtime_acceptance"] = "NOT_PERFORMED"
    return result


def probe(
    repo_root: str | Path = ROOT,
    *,
    grammar_path: str | Path | None = None,
    sources: Iterable[str | Path] | None = None,
    parse: bool = True,
    pypi_check: bool = True,
) -> dict[str, Any]:
    """Probe the Move Tree-sitter backend and, when possible, really parse repository Move modules.

    The checked grammar candidate list and the rejection reasons of
    non-selected candidates are reported in the separate diagnostic fields
    `grammar_candidates_checked` and `grammar_rejection_reasons`
    (plus `grammar_fallback_used`); a successfully loaded fallback
    candidate is a diagnostic fact and never a parse error, so those
    reasons never enter `errors` or change the exit code.
    """
    root = Path(repo_root).resolve()
    result: dict[str, Any] = {
        "task_id": TASK_ID,
        "probe_schema_version": PROBE_SCHEMA_VERSION,
        "generated_at_utc": now_utc(),
        "probe_scope": "real_parse_of_repository_move_modules" if parse else "backend_availability_only",
        "platform": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "repo_root": str(root),
        "tree_sitter_importable": False,
        "tree_sitter_version": None,
        "tree_sitter_module": None,
        "pypi_tree_sitter_move": {
            "attempted": False,
            "importable": False,
            "error": None,
            "policy": "never used as a grammar source (invalid ELF wheel history); import status is evidence only",
        },
        "grammar": None,
        "grammar_candidates": grammar_candidates(root),
        "grammar_candidates_checked": None,
        "grammar_rejection_reasons": [],
        "grammar_fallback_used": None,
        "grammar_fallback_policy": (
            "checked candidates and rejection reasons are grammar-selection diagnostics kept in "
            "separate fields; a successfully loaded fallback candidate is never a parse error"
        ),
        "language_construction": None,
        "language_construction_notes": [],
        "parser_configured": False,
        "parse_attempted": False,
        "fake_parse": False,
        "parsed_sources": [],
        "totals": None,
        "has_error": None,
        "negative_control": None,
        "backend": "STRUCTURAL_ONLY_NOT_TREE_SITTER",
        "backend_status": "STRUCTURAL_ONLY_NOT_TREE_SITTER",
        "errors": [],
        "unavailable_reasons": [],
        "runtime_acceptance": "NOT_PERFORMED",
        "limits": [
            "Static analysis evidence only: no runtime acceptance, no E2/E3 promotion, no full_loop_accepted.",
            "The PyPI tree_sitter_move binding is never a grammar source; only the actually selected shared object is.",
            "Without a loadable backend all counts stay None instead of being invented.",
        ],
    }
    if pypi_check:
        # The PyPI binding status is independent evidence and is collected even
        # when the tree_sitter runtime itself is missing in this environment.
        pypi = result["pypi_tree_sitter_move"]
        pypi["attempted"] = True
        try:
            grammar_pkg = importlib.import_module("tree_sitter_move")
            pypi["importable"] = True
            pypi["module_file"] = getattr(grammar_pkg, "__file__", None)
            pypi["note"] = "import succeeded; binding still not used as a grammar source (policy)"
        except Exception as exc:
            pypi["error"] = type(exc).__name__ + ": " + str(exc)
    try:
        tree_sitter = importlib.import_module("tree_sitter")
    except Exception as exc:
        result["errors"].append("tree_sitter: " + type(exc).__name__ + ": " + str(exc))
        result["unavailable_reasons"].append(
            "tree_sitter python module is not importable in this environment (" + type(exc).__name__ + ")"
        )
        return _finalize_result(result)
    result["tree_sitter_importable"] = True
    result["tree_sitter_version"] = tree_sitter_runtime_version(tree_sitter)
    result["tree_sitter_module"] = getattr(tree_sitter, "__file__", None)
    try:
        parser, info = load_parser(root, grammar_path)
    except MoveTreeSitterUnavailable as exc:
        reason = str(exc)
        # Carry the structured selection diagnostics of the failed search
        # into their own probe fields; they stay separate from the error
        # message and never replace it.
        checked = getattr(exc, "grammar_candidates_checked", None)
        if checked is not None:
            result["grammar_candidates_checked"] = checked
        rejection_reasons = getattr(exc, "grammar_rejection_reasons", None)
        if rejection_reasons is not None:
            result["grammar_rejection_reasons"] = list(rejection_reasons)
        result["errors"].append(reason)
        lowered = reason.lower()
        if "not a valid win32" in lowered or "invalid elf" in lowered or ("load" in lowered and platform.system() == "Windows"):
            result["unavailable_reasons"].append(
                "ELF grammar object cannot be loaded on this Windows host; a Linux environment (Primary or local Docker container) is required"
            )
        elif "no usable move grammar candidate" in lowered:
            result["unavailable_reasons"].append("no loadable Move grammar shared object found at the permitted candidate path(s)")
        else:
            result["unavailable_reasons"].append(reason)
        return _finalize_result(result)
    result["grammar"] = info["grammar"]
    result["grammar"]["exports_tree_sitter_move"] = True
    # Selection diagnostics of a successful load: the checked candidate
    # list and the rejection reasons of non-selected candidates are
    # separate diagnostic fields; a successfully loaded fallback candidate
    # is never a parse error, so the reasons must not reach `errors`.
    result["grammar_candidates_checked"] = info.get("grammar_candidates_checked")
    result["grammar_rejection_reasons"] = list(info.get("grammar_rejection_reasons") or [])
    result["grammar_fallback_used"] = info.get("grammar_fallback_used")
    result["language_construction"] = info["language_construction"]
    result["language_construction_notes"] = info["language_construction_notes"]
    result["parser_configured"] = True
    if not parse:
        result["backend_status"] = "TREE_SITTER_MOVE_LOADABLE_NO_PARSE"
        result["unavailable_reasons"].append("parse disabled by caller (probe-only mode); no parse is claimed")
        return _finalize_result(result)
    source_paths, missing = resolve_sources(root, sources)
    if missing:
        result["errors"].append("missing requested Move sources: " + ", ".join(missing))
    if not source_paths:
        result["unavailable_reasons"].append("no repository Move source files resolved; refusing to parse invented input")
        return _finalize_result(result)
    result["parse_attempted"] = True
    parsed: list[dict[str, Any]] = []
    for path in source_paths:
        try:
            source = path.read_bytes()
            entry: dict[str, Any] = {
                "rel_path": path.relative_to(root).as_posix(),
                "sha256": hashlib.sha256(source).hexdigest(),
            }
            entry.update(parse_bytes(parser, source, path.name))
            parsed.append(entry)
        except Exception as exc:
            result["errors"].append(str(path) + ": parse failed: " + type(exc).__name__ + ": " + str(exc))
    result["parsed_sources"] = parsed
    if parsed:
        result["totals"] = {
            "sources": len(parsed),
            "source_bytes": sum(entry["source_bytes"] for entry in parsed),
            "nodes": sum(entry["node_count"] for entry in parsed),
            "error_nodes": sum(entry["error_node_count"] for entry in parsed),
            "missing_nodes": sum(entry["missing_node_count"] for entry in parsed),
            "functions": sum(entry["function_count"] for entry in parsed),
            "calls": sum(entry["call_count"] for entry in parsed),
        }
        result["has_error"] = any(bool(entry["has_error"]) for entry in parsed)
    else:
        result["unavailable_reasons"].append("every source parse raised an exception; no AST evidence produced")
    try:
        control = parse_bytes(parser, INVALID_CONTROL_SOURCE, "invalid-control")
        result["negative_control"] = {
            "expectation": "invalid Move snippet must produce has_error=True with at least one ERROR node",
            "has_error": bool(control["has_error"]),
            "error_node_count": int(control["error_node_count"]),
            "ok": bool(control["has_error"]) and int(control["error_node_count"]) > 0,
        }
    except Exception as exc:
        result["negative_control"] = {
            "expectation": "invalid Move snippet must produce has_error=True with at least one ERROR node",
            "ok": False,
            "error": type(exc).__name__ + ": " + str(exc),
        }
    return _finalize_result(result)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument("--grammar", type=Path, default=None, help="explicit grammar shared object (overrides env and fallback candidates)")
    parser.add_argument("--source", action="append", type=Path, default=None, help="Move source (repeatable, repo-relative or absolute); default: three MoveStdlib modules")
    parser.add_argument("--json-out", type=Path, default=None, help="write the full probe result JSON to this path")
    parser.add_argument("--no-parse", action="store_true", help="check backend availability only; never claims a parse")
    args = parser.parse_args(argv)
    result = _finalize_result(probe(args.repo_root, grammar_path=args.grammar, sources=args.source, parse=not args.no_parse))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json_out is not None:
        target = Path(args.json_out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n", encoding="utf-8")
    summary = {
        "task_id": TASK_ID,
        "status": result["status"],
        "backend": result["backend"],
        "backend_status": result["backend_status"],
        "parse_attempted": result["parse_attempted"],
        "fake_parse": result["fake_parse"],
        "has_error": result["has_error"],
        "totals": result["totals"],
        "negative_control_ok": (result.get("negative_control") or {}).get("ok"),
        "grammar_sha256": (result.get("grammar") or {}).get("sha256"),
        "grammar_path": (result.get("grammar") or {}).get("path"),
        "grammar_snapshot_path": (result.get("grammar") or {}).get("snapshot_path"),
        "grammar_fallback_used": result.get("grammar_fallback_used"),
        "tree_sitter_version": result.get("tree_sitter_version"),
        "unavailable_reasons": result["unavailable_reasons"],
        "json_out": str(args.json_out) if args.json_out is not None else None,
    }
    print(json.dumps(summary, ensure_ascii=False))
    if result["parse_attempted"] and result["parsed_sources"]:
        control = result.get("negative_control")
        negative_control_ok = isinstance(control, dict) and control.get("ok") is True
        return 0 if result["has_error"] is False and not result["errors"] and negative_control_ok else 4
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
