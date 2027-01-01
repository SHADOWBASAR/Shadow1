#!/usr/bin/env python3
"""SHADOW v26.0 Continuous Static & Decompile Loop (VM2 / PKG-132).

- Validates Move bytecode magic header (0xA11CEB0B little-endian: b"\\xa1\\x1c\\xeb\\x0b")
  and reads the bytecode version byte (v6 vs v7).
- Batch-decompiles Move bytecode (v6, and v7 once the deployed `revela` binary
  proves real v7 decompile capability via a live single-module probe) with
  `revela --bytecode` into BOTH `<target>/revela_decompiled/` and
  `/srv/shadow/prod/ipc/revela_decompiled/<target>/`.
- Disassembles any `revela`-unsupported bytecode (UNKNOWN_VERSION/failure and
  unproven-v7 binaries) .mv modules natively
  by copying the standalone `.mv` to an isolated temp directory (no parent Move.toml)
  so `sui move disassemble` takes the standalone `CompiledModule::deserialize_with_defaults`
  + `Disassembler::from_module` path, writing `/srv/shadow/prod/ipc/disassembled_v7/<target>/<mod>.mv.asm`
  (and mirroring to `<target>/disassembled_v7/`).
- Computes V1->V2 W2_VERSION_SKEW upgrade diffs across bytecode/decompiled outputs.
- Runs `skry` (37 rules, SKRY_NO_LLM=1, -o json) over BOTH target `sources/` AND
  `/srv/shadow/prod/ipc/revela_decompiled/<target>/`, robustly stripping non-JSON
  preambles (e.g. AST dumps), handling non-zero return codes (rc=1 when violations exist),
  and parsing all Skry schemas (`violations`, `findings`, `results`, `issues`, `diagnostics`,
  or top-level JSON list).
- Runs `move-scanner` (detector + all 6 IRs: sb, cm, cfg, du, fs, cg), reading both
  `detector.json` and `detector_graph.json`.
- Persists structured static graph facts into `/srv/shadow/prod/ipc/static_kuzu_facts.jsonl`
  (atomic, append-dedup; `shadow_multi_graph_feedback_daemon.py` is the single writer
  that merges `static_kuzu_facts.jsonl` into `kuzu_l2_w1_w10.arrow`), and enqueues
  HIGH/CRITICAL findings idempotently into `shadow_ipc_bus.sqlite3` (`ipc_validation_queue`)
  with strict SQLite CHECK-constraint compliance.
- Invokes knowdit (`import_to_neo4j.py`) when 127.0.0.1:7687 and either NEO4J_PASSWORD
  or explicit loopback-only NEO4J_AUTH_NONE=1 are available.
"""
from __future__ import annotations

import contextvars
import errno
import gc
import hashlib
import json
import os
import re
import signal
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

# systemd does not consistently inherit PYTHONPATH.  Bootstrap both installed
# layouts and this checkout before any lazy edge_memory import is attempted.
REPO_ROOT = Path(__file__).resolve().parents[2]
for _bootstrap_path in (
    REPO_ROOT,
    "/srv/shadow/prod/repo",
    "/srv/shadow/prod/repo/src",
):
    _bootstrap_text = str(_bootstrap_path)
    if _bootstrap_text not in sys.path:
        sys.path.insert(0, _bootstrap_text)

from scripts.ops.monotonic_bus_and_lbug_sync import private_flock  # noqa: E402

STATUS_PATH = Path("/srv/shadow/prod/ipc/static_decompile_status.json")
HEARTBEAT_PATH = Path("/srv/shadow/prod/ipc/static_decompile_heartbeat.json")
GATE_STATUS_PATH = Path("/srv/shadow/prod/ipc/skry_movescanner_gate_status.json")
KNOWDIT_FACTS_PATH = Path("/srv/shadow/prod/ipc/knowdit_facts.json")
SKEW_REPORT_PATH = Path("/srv/shadow/prod/ipc/w2_version_skew_report.json")
STATIC_KUZU_FACTS_PATH = Path("/srv/shadow/prod/ipc/static_kuzu_facts.jsonl")
IPC_REVELA_DIR = Path("/srv/shadow/prod/ipc/revela_decompiled")
IPC_DISASM_V7_DIR = Path("/srv/shadow/prod/ipc/disassembled_v7")
IPC_DISASM_SOURCE_DIR = Path("/srv/shadow/prod/ipc/disassembled_sources")
IPC_DB_PATH = Path("/srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3")
TARGETS_DIR = Path("/srv/shadow/ref/move_targets")
KNOWDIT_SCRIPT = Path("/srv/shadow/prod/repo/external_frameworks/knowdit/import_to_neo4j.py")
IR_WORK_DIR = Path("/srv/shadow/prod/ipc/movescanner_irs")

REVELA_BIN = os.environ.get("SHADOW_REVELA_BIN", "/usr/local/bin/revela")
SUI_BIN = os.environ.get("SHADOW_SUI_BIN", "/usr/local/bin/sui")
SKRY_BIN = "/usr/local/bin/skry"
SKRY_PYTHON_BIN = os.environ.get("SHADOW_SKRY_PYTHON_BIN", "/srv/shadow/venvs/skry/bin/python")
SKRY_SOURCE_DIR = Path(os.environ.get("SHADOW_SKRY_SOURCE_DIR", "/srv/shadow/upstream_frameworks/skry/src"))
# PKG-165-T3: skry resolves its default `./rules` directory relative to the caller
# CWD.  Production services run from arbitrary WorkingDirectories, so when the
# canonical upstream rules checkout exists, pass it explicitly (`-r`) to make rule
# loading CWD-independent.  Development/test hosts without that directory keep the
# exact legacy invocation.
SKRY_RULES_DIR = Path(
    os.environ.get("SHADOW_SKRY_RULES_DIR", "/srv/shadow/upstream_frameworks/skry/rules")
)
MOVESCANNER_BIN = os.environ.get("SHADOW_MOVESCANNER_BIN", "/usr/local/bin/move-scanner")
MOVESCANNER_MAX_BYTECODE_VERSION = 6
MOVESCANNER_RUN_RETENTION_COUNT = 4
MOVESCANNER_RUN_MIN_AGE_SECONDS = 24 * 60 * 60

# ERSIN5-V7-VERIFIER-REPAIR: native bytecode-v7 capability of the deployed
# binaries is proven per binary identity by a real single-module probe below
# (probe_revela_v7_capability / probe_movescanner_v7_capability).  The legacy
# floor MOVESCANNER_MAX_BYTECODE_VERSION = 6 stays the fail-closed default; a
# v7 module is only ever routed to a native tool after the probe succeeded on
# a real v7 module of the current batch.  Probes never fabricate success: any
# non-zero rc, missing binary, UNKNOWN_VERSION or panic keeps v7 on the
# honest sui-disassembly fallback with detector_attempted = False.
REVELA_V7_PROBE_TIMEOUT = 25
MOVESCANNER_V7_PROBE_TIMEOUT = 60
# ERSIN5-V7-VERIFIER-REPAIR (CodeRabbit): how many real v7 modules the Revela
# probe tries before concluding from the version gate alone.
V7_PROBE_CANDIDATES = 4
_V7_PROBE_CACHE: dict[tuple, dict[str, Any]] = {}
# ERSIN5-STATIC-PROBE-R2 (CodeRabbit): an EXISTING IPC root may host v7
# probe sandboxes directly only while it is provably private (owner-only).
# The canonical production IPC root is an intentionally shared directory,
# so probes sandbox inside this PRIVATE subroot below it instead - the
# shared production root itself is never chmod-ed.
PROBE_SUBROOT_NAME = "v7_probes"


def _validate_existing_probe_root(path: Path) -> None:
    """Safely validate an existing probe root WITHOUT touching its mode.

    An already existing root may be an operator-configured, intentionally
    shared directory (the canonical production IPC root hosts status writers,
    the sqlite bus and the arrow readers next to each other): re-chmod-ing it
    - tightening to 0700 or loosening - would break that explicit shared-root
    semantics.  Validation only proves that this process can actually use it
    as a sandbox parent (writable and searchable).
    """
    if not os.access(path, os.W_OK | os.X_OK):
        raise OSError(
            errno.EACCES,
            "existing probe root is not writable/searchable",
            str(path),
        )


def _probe_dir_is_private(path: Path) -> bool:
    """True when an existing directory is provably owner-only.

    POSIX: real permission-bit check - no group or other access bits may be
    set (the low 0o077 mask; setuid/sticky bits grant no directory access).
    Windows cannot express directory privacy through mode bits, so privacy
    is never provable there and existing roots always resolve to the private
    probe subroot instead.
    """
    if os.name == "nt":
        return False
    try:
        return (os.stat(path).st_mode & 0o077) == 0
    except OSError:
        return False


def _validate_existing_probe_subroot(subroot: Path) -> None:
    """Validate an EXISTING private probe subroot WITHOUT touching its mode."""
    _validate_existing_probe_root(subroot)
    if os.name != "nt" and not _probe_dir_is_private(subroot):
        # Never chmod an operator-visible subroot into privacy: a subroot
        # that lost its owner-only mode must fail closed instead.
        raise OSError(
            errno.EACCES,
            "existing private probe subroot is not owner-only",
            str(subroot),
        )


def _existing_probe_root_sandbox_parent(path: Path) -> str:
    """Resolve the sandbox parent directory for an EXISTING probe root.

    The root itself is only validated - NEVER chmod-ed: it may be an
    operator-configured, intentionally shared directory (the canonical
    production IPC root hosts status writers, the sqlite bus and the arrow
    readers next to each other).  Probes may place sandboxes directly into
    it only while it is PROVABLY private (owner-only); a shared root - or,
    on Windows, any existing root whose privacy is not provable - hosts
    them in the PRIVATE 0700 probe subroot PROBE_SUBROOT_NAME below it
    instead, so a shared production root is never chmod-ed and never hosts
    probe sandboxes itself.
    """
    _validate_existing_probe_root(path)
    if _probe_dir_is_private(path):
        return str(path)
    subroot = path / PROBE_SUBROOT_NAME
    if subroot.exists():
        if not subroot.is_dir():
            raise OSError(
                errno.ENOTDIR,
                "private probe subroot is occupied by a non-directory",
                str(subroot),
            )
        _validate_existing_probe_subroot(subroot)
        return str(subroot)
    try:
        # Brand-new private probe subroot (0700), mirroring the fresh-root
        # convention above.
        subroot.mkdir(mode=0o700, exist_ok=False)
    except FileExistsError:
        # Lost a creation race to a concurrent probe: validate it like an
        # existing subroot instead of failing the cycle.
        if not subroot.is_dir():
            raise
        _validate_existing_probe_subroot(subroot)
        return str(subroot)
    if os.name != "nt":
        # Defeat umask owner-bit stripping on the leaf we just created.
        with suppress(OSError):
            os.chmod(subroot, 0o700)
    return str(subroot)


def _v7_probe_tmp_root() -> str:
    """Private temp root for v7 probe sandboxes (never the system /tmp).

    Precedence: SHADOW_IPC_ROOT, SHADOW_IPC_DIR, then the canonical production
    IPC root /srv/shadow/prod/ipc.

    A root that does not exist yet is created PRIVATE (mode 0700, mirroring
    the repo-wide Sonar S5443 private-lockdir convention): a probe-only root
    must not become a world-readable directory.  mkdir's mode argument is
    still umask-filtered, so the exact private mode is re-enforced right after
    the fresh creation (POSIX only, best effort - Windows ignores the mode).
    An EXISTING root keeps its own permission semantics - including explicit
    shared-root configurations - and is only validated, never chmod-ed.  It
    may host probe sandboxes directly only while it is PROVABLY private
    (owner-only); a shared root (e.g. the canonical production IPC root) -
    or, on Windows, any existing root whose privacy is not provable - hosts
    them inside the PRIVATE 0700 probe subroot PROBE_SUBROOT_NAME below it
    instead, so the shared production root is never chmod-ed and never hosts
    probe sandboxes itself.  If the root or subroot cannot be created or
    validated the caller fails closed instead of silently falling back to a
    world-readable /tmp.
    """
    root = (
        os.environ.get("SHADOW_IPC_ROOT")
        or os.environ.get("SHADOW_IPC_DIR")
        or "/srv/shadow/prod/ipc"
    )
    path = Path(root)
    try:
        if path.is_dir():
            # Existing root: validate only, never re-chmod a configured
            # (potentially shared) directory; shared roots resolve to the
            # private probe subroot below them.
            return _existing_probe_root_sandbox_parent(path)
        try:
            # Brand-new probe root: create it privately (0700).
            path.mkdir(mode=0o700, parents=True, exist_ok=False)
        except FileExistsError:
            # Lost a creation race, or a non-directory occupies the root.
            if not path.is_dir():
                raise
            # A concurrent creator just made it a directory: treat it like
            # an existing (potentially shared) root - validate, never chmod,
            # and resolve the sandbox parent (subroot for shared roots).
            return _existing_probe_root_sandbox_parent(path)
        if os.name != "nt":
            # Defeat umask owner-bit stripping on the leaf we just created
            # (repo convention for private 0700 lock/sandbox dirs).
            with suppress(OSError):
                os.chmod(path, 0o700)
    except OSError as exc:
        raise RuntimeError(f"v7 probe temp root unavailable: {root}: {exc}") from exc
    return str(path)


def _binary_identity(bin_path: str) -> tuple | None:
    """Return (path, mtime_ns, size) for the probed binary, None if missing."""
    try:
        st = os.stat(bin_path)
    except OSError:
        return None
    return (bin_path, st.st_mtime_ns, st.st_size)


def probe_revela_v7_capability(sample_mv: "Path | str | list[Path] | list[str]") -> dict[str, Any]:
    """Prove per binary identity whether the deployed Revela decompiles Move v7.

    ERSIN5-V7-VERIFIER-REPAIR (CodeRabbit): the probe tries several real v7
    candidate modules and classifies every outcome instead of globally
    condemning the binary for one module's problem:

    * a successful decompile proves capability (hard-cached, with the proving
      module recorded);
    * a failure carrying UNKNOWN_VERSION is a *global* version error and the
      only negative outcome that is hard-cached as binary incapability;
    * SUI_V7_ENUM_UNSUPPORTED is module-specific (that error is only reachable
      after the v7 version gate passed): the probe continues with the next
      candidate, and if every candidate fails that way - and only that way -
      the version gate is still proven passed, so the binary counts as capable
      while the affected modules keep their per-module fail-closed fallback;
      a mixed batch (enum plus timeout, launcher error or any other failure)
      proves nothing about the gate and stays UNPROVEN and uncached;
    * timeouts (rc -1), launcher errors (-2/-3) or unrelated panics are never
      cached: the result stays UNPROVEN and is retried next cycle, so a
      transient or module-specific problem can never permanently hide a
      capable binary.
    """
    if isinstance(sample_mv, (str, Path)):
        candidates = [Path(sample_mv)]
    else:
        candidates = [Path(p) for p in sample_mv]
    ident = _binary_identity(REVELA_BIN)
    if ident is None:
        return {
            "tool": "revela",
            "capable": False,
            "probed": False,
            "hard": False,
            "rc": None,
            "status": "BINARY_MISSING",
            "err_tail": "",
        }
    cached = _V7_PROBE_CACHE.get(("revela", ident))
    if cached is not None and cached.get("hard"):
        return cached
    saw_enum_limitation = False
    saw_other_failure = False
    last: dict[str, Any] = {}
    for candidate in candidates:
        if not candidate.is_file():
            continue
        r = run_safe(
            [REVELA_BIN, "--bytecode", str(candidate.resolve())],
            timeout=REVELA_V7_PROBE_TIMEOUT,
        )
        stderr = r["stderr"] or ""
        positive = (
            r["rc"] == 0
            and bool(r["stdout"].strip())
            and r["out_len"] > 20
            and "UNKNOWN_VERSION" not in stderr
            and "panicked at " not in stderr
        )
        if positive:
            result = {
                "tool": "revela",
                "capable": True,
                "probed": True,
                "hard": True,
                "rc": 0,
                "out_len": r["out_len"],
                "proving_module": candidate.name,
                "status": "OK",
                "err_tail": "",
            }
            _V7_PROBE_CACHE[("revela", ident)] = result
            return result
        if r["rc"] != 0 and "UNKNOWN_VERSION" in stderr:
            result = {
                "tool": "revela",
                "capable": False,
                "probed": True,
                "hard": True,
                "rc": r["rc"],
                "proving_module": candidate.name,
                "status": "NOT_V7_CAPABLE",
                "err_tail": _bounded_skry_error(r["err_tail"]),
            }
            _V7_PROBE_CACHE[("revela", ident)] = result
            return result
        if "SUI_V7_ENUM_UNSUPPORTED" in stderr:
            saw_enum_limitation = True
            last = r
            continue
        # Any other non-positive outcome (timeout rc -1, launcher error
        # -2/-3, an unrelated panic or rc 0 without usable output) is NOT
        # enum evidence: mixed with enum failures it must leave the binary
        # UNPROVEN instead of hard-caching a capability verdict.
        saw_other_failure = True
        last = r
    if saw_enum_limitation and not saw_other_failure:
        result = {
            "tool": "revela",
            "capable": True,
            "probed": True,
            "hard": True,
            "rc": None,
            "proving_module": None,
            "status": "OK_V7_ENUM_ONLY_SAMPLES",
            "err_tail": "SUI_V7_ENUM_UNSUPPORTED on every probe candidate; the v7 version gate is proven passed",
        }
        _V7_PROBE_CACHE[("revela", ident)] = result
        return result
    return {
        "tool": "revela",
        "capable": False,
        "probed": True,
        "hard": False,
        "rc": (last or {}).get("rc"),
        "proving_module": None,
        "status": "UNPROVEN",
        "mixed_enum_and_other_failures": bool(saw_enum_limitation and saw_other_failure),
        "err_tail": _bounded_skry_error((last or {}).get("err_tail", "no decisive probe candidate")),
    }


def _movescanner_probe_unavailable(reason: str, sandbox_root: str | None = None) -> dict[str, Any]:
    """Fail-closed, uncached MoveScanner probe result for sandbox problems.

    Covers an unavailable private root, a sandbox that cannot be created
    inside an available root (TemporaryDirectory OSError) and a sandbox
    whose preparation fails afterwards (chmod/copy2 OSError): the binary is
    never executed, nothing is cached, and the next cycle retries honestly.
    """
    result: dict[str, Any] = {
        "tool": "movescanner",
        "capable": False,
        "probed": False,
        "hard": False,
        "rc": None,
        "detector_output": False,
        "status": "PROBE_TMP_ROOT_UNAVAILABLE",
        "err_tail": _bounded_skry_error(reason),
    }
    if sandbox_root is not None:
        result["sandbox_root"] = sandbox_root
    return result


def probe_movescanner_v7_capability(sample_mv: Path) -> dict[str, Any]:
    """Really run the deployed MoveScanner detector once on a real v7 module.

    ERSIN5-V7-VERIFIER-REPAIR (CodeRabbit): a v7-capable detector proves itself
    via rc 0 plus *any* real output - the findings JSON file, JSON on stdout,
    or a structurally valid detector_graph.json (nodes/edges), mirroring the
    graph_only mode _run_movescanner_native already accepts; rc 0 without any
    of these stays incapable.  The sandbox lives under the private IPC root
    (SHADOW_IPC_ROOT / SHADOW_IPC_DIR, canonical /srv/shadow/prod/ipc) -
    directly while that root is provably private (owner-only), otherwise
    inside the PRIVATE 0700 probe subroot below a shared root - and never in
    the system /tmp; if that root is unavailable, a sandbox cannot be created
    inside it (TemporaryDirectory OSError) or sandbox preparation fails
    afterwards (chmod/copy2 OSError), the probe reports
    PROBE_TMP_ROOT_UNAVAILABLE (fail-closed, uncached) instead of falling
    back to /tmp or crashing the loop.  Caching follows the R3 rule, derived
    from the binary's own error behavior: only a proven capability or a
    PROVEN GLOBAL version error is hard-cached.  The binary's version gate
    rejects the version itself BEFORE any module body is parsed and reports
    the PartialVMError status UNKNOWN_VERSION ("failed to deserialize module
    blob: PartialVMError with status UNKNOWN_VERSION") for EVERY v7 module,
    intact or damaged - that signature alone is the proven global version
    error.  A deserialization failure WITHOUT that status is reached only
    while parsing the module body (unexpected EOF, bounds/length errors) and
    is therefore module-specific damage: a header-verified v7 sample can
    still be truncated or corrupt, so this outcome stays uncached and lets
    the candidate loop probe the next (possibly intact) v7 module.  Other
    module-specific failures, rc 0 without any output, timeouts and launcher
    errors stay uncached and allow further candidates and an honest retry.
    """
    ident = _binary_identity(MOVESCANNER_BIN)
    if ident is None:
        return {
            "tool": "movescanner",
            "capable": False,
            "probed": False,
            "hard": False,
            "rc": None,
            "detector_output": False,
            "status": "BINARY_MISSING",
            "err_tail": "",
        }
    cached = _V7_PROBE_CACHE.get(("movescanner", ident))
    if cached is not None and cached.get("hard"):
        return cached
    try:
        tmp_root = _v7_probe_tmp_root()
    except RuntimeError as exc:
        return _movescanner_probe_unavailable(str(exc))
    try:
        # CodeRabbit: sandbox creation itself can fail (EACCES, ENOSPC, a
        # vanished root); that must fail closed exactly like an unavailable
        # root instead of crashing the static loop with an unhandled OSError.
        sandbox = tempfile.TemporaryDirectory(prefix="shadow_ms_v7probe_", dir=tmp_root)
    except OSError as exc:
        return _movescanner_probe_unavailable(
            f"v7 probe sandbox unavailable under {tmp_root}: {exc}",
            sandbox_root=tmp_root,
        )
    with sandbox as tmp:
        tmp_dir = Path(tmp).resolve()
        try:
            # ERSIN5-STATIC-PROBE-R2 (CodeRabbit): preparing the sandbox
            # (privacy enforcement and sample staging) can also fail with
            # OSError - EACCES/ENOSPC on chmod, a vanished or unreadable
            # sample on copy2.  That fails closed exactly like sandbox
            # creation: uncached PROBE_TMP_ROOT_UNAVAILABLE, and the binary
            # is never executed for that attempt.
            os.chmod(tmp_dir, 0o700)
            # MoveScanner discovers bytecode below a ``bytecode_modules``
            # directory.  Copying the sample beside that directory made the
            # old probe exit 0 without reading any module, so a capable binary
            # was incorrectly left UNPROVEN.  Mirror the native input layout.
            probe_bytecode_dir = tmp_dir / "bytecode_modules"
            probe_bytecode_dir.mkdir()
            shutil.copy2(sample_mv, probe_bytecode_dir / Path(sample_mv).name)
        except OSError as exc:
            return _movescanner_probe_unavailable(
                f"v7 probe sandbox preparation failed under {tmp_root}: {exc}",
                sandbox_root=tmp_root,
            )
        det_out = tmp_dir / "detector.json"
        graph_out = tmp_dir / "detector_graph.json"
        r = run_safe(
            [
                MOVESCANNER_BIN,
                "--path",
                str(probe_bytecode_dir),
                "-o",
                str(det_out),
                "--skip-build",
                "-n",
                "detector",
            ],
            timeout=MOVESCANNER_V7_PROBE_TIMEOUT,
            cwd=str(tmp_dir),
        )
        produced = det_out.is_file() and det_out.stat().st_size > 2
        stdout_json = "{" in (r["stdout"] or "")[:2000]
        graph_valid = False
        if graph_out.is_file():
            try:
                graph = json.loads(graph_out.read_text(encoding="utf-8", errors="strict"))
                graph_valid = (
                    isinstance(graph, dict)
                    and "nodes" in graph
                    and "edges" in graph
                    and isinstance(graph["nodes"], (list, dict))
                    and isinstance(graph["edges"], (list, dict))
                )
            except Exception:
                graph_valid = False
        stderr_text = r["stderr"] or ""
        stdout_text = r["stdout"] or ""
        combined_diagnostics = f"{stdout_text}\n{stderr_text}"
        # MoveScanner 1.1.3 can exit 0, print "Fail to deserialize ... Skip"
        # and still emit an empty detector_graph.json when the output basename
        # is detector.json.  That empty graph is an error artifact, never V7
        # capability or a zero-finding scan.
        input_deserialization_failed = (
            "fail to deserialize" in combined_diagnostics.lower()
            or "unknown_version" in combined_diagnostics.lower()
        )
        capable = (
            r["rc"] == 0
            and not input_deserialization_failed
            and (produced or stdout_json or graph_valid)
        )
        # ERSIN5-STATIC-PROBE-R3 (CodeRabbit): only a PROVEN GLOBAL version
        # error may hard-cache a negative verdict, and the proof comes from
        # the binary's own error behavior - not from the sample's header.
        # The version gate rejects the version itself BEFORE any module body
        # is parsed and reports the PartialVMError status UNKNOWN_VERSION
        # ("failed to deserialize module blob: PartialVMError with status
        # UNKNOWN_VERSION") for EVERY v7 module, intact or damaged; that
        # signature is global and hard-caches.  A deserialization failure
        # WITHOUT the version-gate status is reached only while parsing the
        # module body (unexpected EOF, bounds/length errors): the module
        # bytes are damaged - a header-verified v7 sample can still be
        # truncated or corrupt - so it is module-specific, stays uncached
        # and lets the candidate loop probe the next (possibly intact) v7
        # module.  Every other failure stays uncached exactly as before:
        # module-specific detector errors/panics, rc 0 without any output,
        # timeouts (rc -1) and launcher errors (-2/-3) prove nothing about
        # the binary as a whole and must allow further candidates and an
        # honest retry next cycle.
        real_failure_rc = r["rc"] != 0 and r["rc"] not in (-1, -2, -3)
        stderr_lower = stderr_text.lower()
        deserialization_failure = real_failure_rc and "deserializ" in stderr_lower
        # Preserve the established conservative detector contract for a bare
        # "deserialization error": without a body-specific marker it remains a
        # hard/global failure.  Only an explicit module-body signature (EOF,
        # bounds, length or truncation) is soft and uncached; UNKNOWN_VERSION
        # stays the decisive global version gate in every case.
        module_body_error = any(
            marker in stderr_lower
            for marker in ("unexpected eof", "bounds", "length", "truncat")
        )
        version_gate_error = real_failure_rc and (
            "UNKNOWN_VERSION" in stderr_text
            or (deserialization_failure and not module_body_error)
        )
        module_specific_deserialization = deserialization_failure and not version_gate_error
        hard = capable or version_gate_error
        result = {
            "tool": "movescanner",
            "capable": capable,
            "probed": True,
            "hard": hard,
            "rc": r["rc"],
            "detector_output": produced,
            "stdout_json": stdout_json,
            "graph_valid": graph_valid,
            "version_gate_error": version_gate_error,
            "deserialization_failure": deserialization_failure,
            "module_specific_deserialization": module_specific_deserialization,
            "input_deserialization_failed": input_deserialization_failed,
            "sandbox_root": tmp_root,
            "status": "OK" if capable else "NOT_V7_CAPABLE",
            "err_tail": _bounded_skry_error(r["err_tail"] or stdout_text),
        }
    if hard:
        _V7_PROBE_CACHE[("movescanner", ident)] = result
    return result

MOVE_MAGIC_BYTES = b"\xa1\x1c\xeb\x0b"
IR_TYPES = ["sb", "cm", "cfg", "du", "fs", "cg"]
PUB_FN_RE = re.compile(r"\bpublic\s+(?:entry\s+)?fun\s+([A-Za-z0-9_]+)")
SKRY_LIST_KEYS = ("violations", "findings", "results", "issues", "diagnostics")
# These are the eight [LLM] rules in the deployed 45-rule Skry inventory.
# Live --list-rules metadata extends this set; the fallback also protects
# direct/older wrappers whose listing omits metadata.
SKRY_LLM_RULE_NAMES = frozenset({
    "admin-drain-risk",
    "cross-user-asset-theft",
    "missing-authorization",
    "missing-transfer",
    "sensitive-internal-public-exposure",
    "test-only-missing",
    "unauth-sensitive-setter",
    "user-asset-write-without-ownership",
})
_SKRY_RULE_INVENTORY: dict[str, Any] = {"llm_rules": [], "skip_tests_supported": True}
_SKRY_NO_LLM_METADATA_PREFIX = "SHADOW_SKRY_NO_LLM_METADATA="
# Skry 382f9cf2 has no functional SKRY_NO_LLM/SKRY_SKIP_LLM switch: its
# SemanticFactsBuilder still classifies every candidate through DeepSeek.
# This worker keeps the native parser, structural passes, heuristic fast-path
# and deterministic Hy rules, while replacing only the two unconditional LLM
# classification methods with empty classifications.  Rules carrying an LLM
# classify clause or requiring LLM-backed project features are not selected.
# No finding from the disabled semantic surface is emitted or promoted.
_SKRY_NO_LLM_WORKER = r'''
import json
import os
import sys

source_dir, rules_dir, skip_tests_arg = sys.argv[1:4]
sys.path.insert(0, os.environ["SHADOW_SKRY_SOURCE_DIR"])

from cli.helpers import parse_all_rules

rules = parse_all_rules([rules_dir])
selected = sorted(
    rule.name for rule in rules
    if not rule.requires_llm and not list(getattr(rule, "features", []) or [])
)
excluded_llm = sorted(rule.name for rule in rules if rule.requires_llm)
excluded_features = {
    rule.name: sorted(str(feature) for feature in (getattr(rule, "features", []) or []))
    for rule in rules
    if not rule.requires_llm and list(getattr(rule, "features", []) or [])
}
metadata = {
    "no_llm": True,
    "mode": "native_structural_and_heuristic_only",
    "rules_total": len(rules),
    "selected_rules": selected,
    "selected_rule_count": len(selected),
    "excluded_llm_rules": excluded_llm,
    "excluded_feature_rules": excluded_features,
    "semantic_classification": "DISABLED_NO_LLM",
    "semantic_fast_path": "NATIVE_HEURISTICS_ONLY",
}
print(
    "SHADOW_SKRY_NO_LLM_METADATA=" + json.dumps(metadata, sort_keys=True),
    file=sys.stderr,
)
if not selected:
    raise SystemExit(3)

from semantic_facts_builder import SemanticFactsBuilder

def empty_unified(self, *args, **kwargs):
    return {
        "is_role": False,
        "is_privileged": False,
        "is_user_asset": False,
        "is_config": False,
        "is_state_container": False,
        "config_fields": [],
        "mutable_config_fields": [],
        "state_fields": [],
        "privileged_fields": [],
        "lock_fields": [],
        "protocol_invariant_fields": [],
    }

def empty_external(self, *args, **kwargs):
    return {"is_role": False, "is_privileged": False}

SemanticFactsBuilder._classify_unified_llm = empty_unified
SemanticFactsBuilder._classify_external_type_llm = empty_external

from main import main
from reporter import OutputMode

raise SystemExit(main(
    input_path=source_dir,
    rule_paths=[rules_dir],
    dump_ast=True,
    output_mode=OutputMode.JSON,
    selected_rules=selected,
    skip_tests=skip_tests_arg == "1",
))
'''
_STATIC_IO_LOCK = threading.RLock()
# The direct adapter remains available for embedders and legacy contract tests.
# The production parallel entrypoint opts into process isolation so native
# Ladybug/Tree-sitter allocations can never accumulate in this long-lived daemon.
_LADYBUG_INGEST_ISOLATED: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "shadow_static_ladybug_ingest_isolated", default=False
)
_LADYBUG_SUBPROCESS_LOCK = threading.Lock()
_LADYBUG_BATCH_YIELD_SECONDS = 0.15


def _is_llm_rule_name(name: str, metadata: str = "") -> bool:
    normalized = name.strip().lower()
    details = metadata.strip().lower()
    return (
        normalized in SKRY_LLM_RULE_NAMES
        or "[llm]" in details
        or "paste json response" in details
        or "manual mode" in details
        or "manual-prompt" in normalized
        or "manual_prompt" in normalized
        or bool(re.search(r"(?:^|[-_])(?:llm|gpt|openai|deepseek|anthropic)(?:[-_]|$)", normalized))
    )


def _inventory_flag(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in {"0", "false", "no", "off", "unsupported"}
    return bool(value)
HIGH_KEYWORDS = (
    "generic-type-mismatch",
    "version_skew",
    "capability",
    "cap-leak",
    "leak",
    "overflow",
    "unchecked",
    "arbitrary",
    "reentrancy",
    "oracle",
    "flash",
    "drain",
    "theft",
    "unauth",
    "access",
    "missing-auth",
    "shared",
    "precision",
    "rounding",
    "div-zero",
    "abort",
    "dos",
    "unused-return",
    "price",
    "stale",
    "hot-potato",
    "borrow",
    "liquidat",
)

ARROW_CORE_COLS = (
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


def inspect_mv_header(mv_path: Path) -> tuple[bool, int]:
    """Validate 0xA11CEB0B Move bytecode magic header and return (is_valid, version)."""
    data = mv_path.read_bytes()
    if len(data) < 8 or data[:4] != MOVE_MAGIC_BYTES:
        return False, -1
    return True, int(data[4])


def is_valid_disasm_text(text: str) -> bool:
    """Return True only if stdout is genuine Move bytecode disassembly."""
    s = text.strip()
    # PKG-165-T3: genuine disassembly of near-empty stdlib modules (e.g. bool.mv:
    # "// Move bytecode v7\nmodule 1.bool {\n\n}\n") is ~36 bytes; the marker checks
    # below still reject every known error surface, so a 24-byte floor keeps real
    # short modules measurable instead of reporting INVALID_OUTPUT.
    if len(s) < 24:
        return False
    bad_markers = (
        "Unable to find module or script",
        "Bad path to .mv file",
        "panicked at ",
        "UNKNOWN_VERSION",
    )
    if any(m in s for m in bad_markers):
        return False
    return ("// Move bytecode" in s) or ("module " in s and "{" in s)


def run_safe(
    cmd: list[str],
    timeout: int = 45,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
) -> dict[str, Any]:
    noninteractive_env = dict(os.environ)
    if env:
        noninteractive_env.update(env)
    noninteractive_env.update({
        "PAGER": "cat",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
        "CI": "true",
        "AZURE_CORE_OUTPUT": "json",
    })
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=noninteractive_env,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
        raw_stderr = p.stderr or ""
        # Redact the complete diagnostic stream, then derive only the display
        # tail.  revela's rev_ok() must still see early error markers.
        stderr = _bounded_skry_error(raw_stderr, limit=len(raw_stderr))
        return {
            "rc": p.returncode,
            "stdout": p.stdout or "",
            "stderr": stderr,
            "out_len": len(p.stdout or ""),
            "err_tail": stderr[-300:],
        }
    except subprocess.TimeoutExpired:
        return {"rc": -1, "stdout": "", "stderr": "TIMEOUT", "out_len": 0, "err_tail": "TIMEOUT"}
    except Exception as e:
        return {"rc": -2, "stdout": "", "stderr": str(e), "out_len": 0, "err_tail": str(e)}


def disassemble_standalone_mv(mv_path: Path, timeout: int = 20) -> dict[str, Any]:
    """Disassemble a standalone .mv file (including Move v7) via isolated temp dir.

    Sui's `crates/sui-move/src/disassemble.rs` calls `base::reroot_path` first; when
    the `.mv` path is inside a Move package directory with a `Move.toml`, it tries to
    look up the module name inside `build/<pkg>/bytecode_modules/` and fails for
    pre-fetched on-chain bytecode. Copying the `.mv` to a clean temp dir without any
    ancestor `Move.toml` forces the standalone `CompiledModule::deserialize_with_defaults`
    + `Disassembler::from_module` branch.  The caller still validates stdout and
    records the real return code; bytecode v7 success is never inferred from the
    header or from a zero exit status alone.
    """
    valid, ver = inspect_mv_header(mv_path)
    if not valid:
        return {"ok": False, "rc": -4, "stdout": "", "version": ver, "err": "INVALID_MAGIC"}
    tmp_dir = tempfile.mkdtemp(prefix="shadow_dis_")
    try:
        tmp_mv = Path(tmp_dir) / mv_path.name
        shutil.copy2(mv_path, tmp_mv)
        res = run_safe([SUI_BIN, "move", "disassemble", str(tmp_mv)], timeout=timeout, cwd=tmp_dir)
        ok = res["rc"] == 0 and is_valid_disasm_text(res["stdout"])
        return {
            "ok": ok,
            "rc": res["rc"],
            "stdout": res["stdout"] if ok else "",
            "version": ver,
            "err": "" if ok else (res["err_tail"] or res["stdout"][:200]),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def disassembly_to_move_stub(asm_text: str, fallback_module: str) -> str | None:
    """Convert bytecode disassembly declarations to parseable, semantics-free Move stubs.

    The generated bodies are deliberately ``abort 0``: they carry no inferred
    bytecode behavior, calls, CFG or taint.  Their only purpose is to let Skry
    inspect source-level declarations when Revela cannot decompile Move v7.
    """
    if re.search(r"\bmodule\s+[A-Za-z0-9_]+(?:::[A-Za-z0-9_]+)+\s*\{", asm_text) and re.search(r"\bfun\s+", asm_text):
        return (
            "// SHADOW_BYTECODE_DISASSEMBLY_INTERFACE_ONLY\n"
            "// Existing parseable disassembly; no semantics inferred by this fallback.\n"
            + asm_text
        )
    module_match = re.search(
        r"\bmodule\s+([A-Za-z0-9_]+)(?:::|\.)([A-Za-z0-9_]+)\s*\{",
        asm_text,
    )
    if module_match is None:
        return None
    address, module_name = module_match.group(1), module_match.group(2)
    # Sui's standalone disassembler prints numeric addresses without `0x` and
    # separates multiple return values with `*`.  Both are bytecode syntax,
    # not Move source syntax (the live grammar reported exactly these ERROR
    # nodes in ac_table.move).  Normalize them without inferring any body
    # semantics.  Modifier order also differs: disassembly emits e.g.
    # `entry public`, `public(friend)` and `native public` without `fun`.
    if re.fullmatch(r"[0-9A-Fa-f]+", address):
        address = f"0x{address}"
    function_pattern = re.compile(
        r"(?m)^[ \t]*(?P<modifiers>(?:(?:public(?:\(friend\))?|entry|native)\s+)*)"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
        r"(?P<generics>\s*<[^\n{;]+>)?"
        r"(?P<args>\s*\([^\n{;]*\))"
        r"(?P<returns>\s*:\s*[^\n{;]+)?"
        r"(?:\s*(?P<body>\{)|;)"
    )

    def source_return_type(raw: str | None) -> str:
        if not raw:
            return ""
        value = raw.strip()
        if value.startswith(":"):
            value = value[1:].strip()
        # A top-level `*` is the disassembler's return separator.  Track
        # nested generic/tuple delimiters so no type internals are rewritten.
        parts: list[str] = []
        depth = 0
        start = 0
        for index, char in enumerate(value):
            if char in "<([":
                depth += 1
            elif char in ">)]":
                depth = max(0, depth - 1)
            elif char == "*" and depth == 0:
                parts.append(value[start:index].strip())
                start = index + 1
        if not parts:
            return f": {value}"
        parts.append(value[start:].strip())
        if any(not part for part in parts):
            raise ValueError("INVALID_DISASSEMBLY_RETURN_TYPE")
        return f": ({', '.join(parts)})"

    declarations: list[str] = []
    for match in function_pattern.finditer(asm_text):
        modifiers = set(re.findall(r"public(?:\(friend\))?|entry|native", match.group("modifiers") or ""))
        visibility = (
            "public(friend) "
            if "public(friend)" in modifiers
            else ("public " if "public" in modifiers else "")
        )
        entry = "entry " if "entry" in modifiers else ""
        native = "native " if "native" in modifiers else ""
        name = match.group("name")
        generics = match.group("generics") or ""
        args = match.group("args")
        returns = source_return_type(match.group("returns"))
        terminator = ";" if native else "{ abort 0 }"
        declarations.append(
            f"    {visibility}{entry}{native}fun {name}{generics}{args}{returns} {terminator}"
        )
    if not declarations:
        declarations.append("    // No function declaration was present in the disassembly.")
    return (
        "// SHADOW_BYTECODE_DISASSEMBLY_INTERFACE_ONLY\n"
        "// abort 0 bodies are placeholders; bytecode semantics/CFG/calls/taint are UNAVAILABLE.\n"
        f"module {address}::{module_name} {{\n" + "\n".join(declarations) + "\n}\n"
    )


def materialize_disassembled_sources(
    tdir: Path,
    *,
    ipc_disasm_root: Path | None = None,
    ipc_source_root: Path | None = None,
) -> dict[str, Any]:
    """Materialize .move interface stubs from local/IPC .mv.asm files idempotently."""
    ipc_asm_dir = (ipc_disasm_root or IPC_DISASM_V7_DIR) / tdir.name
    candidates: dict[str, Path] = {}
    for directory in (tdir / "disassembled_v7", ipc_asm_dir):
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.asm")):
            candidates[path.name] = path
    output_dir = (ipc_source_root or IPC_DISASM_SOURCE_DIR) / tdir.name
    written: list[str] = []
    failures: list[dict[str, str]] = []
    for name, asm_path in candidates.items():
        try:
            generated = disassembly_to_move_stub(
                asm_path.read_text(encoding="utf-8", errors="replace"),
                asm_path.name.removesuffix(".mv.asm").removesuffix(".asm"),
            )
            if generated is None:
                failures.append({"file": name, "error": "NO_MODULE_DECLARATION"})
                continue
            output_dir.mkdir(parents=True, exist_ok=True)
            base = name.removesuffix(".mv.asm").removesuffix(".asm")
            destination = output_dir / f"{base}.move"
            if not destination.is_file() or destination.read_text(encoding="utf-8", errors="replace") != generated:
                temporary = destination.with_suffix(".move.tmp")
                temporary.write_text(generated, encoding="utf-8")
                temporary.replace(destination)
            written.append(str(destination))
        except Exception as exc:
            failures.append({"file": name, "error": f"{type(exc).__name__}:{str(exc)[:160]}"})
    return {
        "status": "OK" if written else ("NO_DISASSEMBLY" if not candidates else "CONVERSION_FAILED"),
        "source_dir": str(output_dir),
        "files": written,
        "count": len(written),
        "failures": failures,
        "provenance": "BYTECODE_DISASSEMBLY_UNINTERPRETED_INTERFACE_STUBS",
    }


def parse_skry_json_output(raw_stdout: str) -> list[dict[str, Any]]:
    items, _error = _parse_skry_json_output_checked(raw_stdout)
    return items


def _skry_no_llm_worker_available() -> bool:
    return (
        Path(SKRY_PYTHON_BIN).is_file()
        and (SKRY_SOURCE_DIR / "main.py").is_file()
        and SKRY_RULES_DIR.is_dir()
    )


def _parse_skry_no_llm_metadata(stderr: str) -> dict[str, Any] | None:
    for line in str(stderr or "").splitlines():
        if not line.startswith(_SKRY_NO_LLM_METADATA_PREFIX):
            continue
        try:
            payload = json.loads(line[len(_SKRY_NO_LLM_METADATA_PREFIX):])
        except ValueError:
            return None
        if isinstance(payload, dict) and payload.get("no_llm") is True:
            return payload
    return None


def _parse_skry_json_output_checked(raw_stdout: str) -> tuple[list[dict[str, Any]], str | None]:
    """Parse Skry `-o json` stdout, stripping any non-JSON preamble (e.g. AST dump).

    Supports all Skry output schemas:
    - dict with `violations`, `findings`, `results`, `issues`, or `diagnostics` list
    - top-level JSON list of finding dicts
    """
    if not raw_stdout or not raw_stdout.strip():
        return [], "EMPTY_SKRY_JSON_OUTPUT"

    decoder = json.JSONDecoder()
    candidates: list[int] = []

    # 1) Prefer line-start JSON objects/arrays (handles huge AST preambles cleanly)
    for m in re.finditer(r"(?m)^[\{\[]", raw_stdout):
        candidates.append(m.start())

    # 2) Fallback to first '{' and '[' if none matched at line start
    if not candidates:
        for ch in ("{", "["):
            pos = raw_stdout.find(ch)
            if pos >= 0:
                candidates.append(pos)
        candidates.sort()

    for pos in reversed(candidates):
        try:
            obj, end = decoder.raw_decode(raw_stdout[pos:])
        except json.JSONDecodeError:
            continue
        if raw_stdout[pos + end:].strip():
            continue
        if isinstance(obj, list):
            if any(not isinstance(item, dict) for item in obj):
                return [], "INVALID_SKRY_FINDING_ITEMS"
            return obj, None
        if isinstance(obj, dict):
            for key in SKRY_LIST_KEYS:
                val = obj.get(key)
                if isinstance(val, list):
                    if any(not isinstance(item, dict) for item in val):
                        return [], "INVALID_SKRY_FINDING_ITEMS"
                    return val, None
            # Only an explicit numeric zero establishes an empty result.
            # Positive/malformed totals without items are incomplete, not clean.
            if "total" in obj:
                if type(obj["total"]) in (int, float) and obj["total"] == 0:
                    return [], None
                return [], "MISSING_SKRY_FINDING_ITEMS"
    return [], "NO_VALID_SKRY_JSON_DOCUMENT"


def normalize_finding(raw: dict[str, Any], target_name: str, source_dir_label: str = "") -> dict[str, Any]:
    """Normalize a Skry or MoveScanner finding dict into uniform fields."""
    rule = str(
        raw.get("rule")
        or raw.get("detector")
        or raw.get("name")
        or raw.get("id")
        or "static_finding"
    )
    sev = str(raw.get("severity") or raw.get("level") or "INFO").upper()
    fn_raw = str(raw.get("function") or "unknown")
    mod = str(raw.get("module") or "")
    fn = fn_raw
    if not mod and "::" in fn_raw:
        parts = fn_raw.split("::", 1)
        mod, fn = parts[0], parts[1]
    loc = raw.get("location")
    if isinstance(loc, dict):
        loc_file = str(loc.get("file") or "")
        if not mod and loc_file:
            mod = Path(loc_file).stem
        line = loc.get("line")
    else:
        loc_file = str(loc or "")
        line = raw.get("line")
    return {
        "target": target_name,
        "module": mod or "unknown",
        "function": fn or "unknown",
        "rule": rule,
        "severity": sev,
        "file": loc_file,
        "line": line,
        "message": str(raw.get("message") or raw.get("description") or "")[:240],
        "source_dir": source_dir_label,
    }


def decompile_target_mvs(
    tdir: Path,
    max_per_cycle: int | None = None,
    ipc_revela_root: Path | None = None,
    ipc_disasm_root: Path | None = None,
) -> dict[str, Any]:
    bc_dir = tdir / "bytecode_modules"
    mv_files = sorted(bc_dir.glob("*.mv")) if bc_dir.exists() else []
    rev_dir = tdir / "revela_decompiled"
    dis_dir = tdir / "disassembled_v7"
    ipc_rev_dir = (ipc_revela_root or IPC_REVELA_DIR) / tdir.name
    ipc_dis_dir = (ipc_disasm_root or IPC_DISASM_V7_DIR) / tdir.name
    for d in (rev_dir, dis_dir, ipc_rev_dir, ipc_dis_dir):
        d.mkdir(parents=True, exist_ok=True)

    revela_ok = 0
    disasm_v7 = 0
    failed = 0
    invalid_magic = 0
    revela_attempted = 0
    revela_failures: list[dict[str, Any]] = []
    fns_by_mod: dict[str, set[str]] = {}

    selected_mv_files = mv_files if max_per_cycle is None else mv_files[:max(0, int(max_per_cycle))]
    # ERSIN5-V7-VERIFIER-REPAIR: prove per binary identity whether the deployed
    # Revela really decompiles Move v7 before routing any v7 module to it.
    revela_v7 = {
        "tool": "revela",
        "capable": False,
        "probed": False,
        "hard": False,
        "status": "NOT_PROBED_NO_V7",
    }
    v7_candidates = [
        mv for mv in selected_mv_files if inspect_mv_header(mv)[1] == 7
    ][:V7_PROBE_CANDIDATES]
    if v7_candidates:
        revela_v7 = probe_revela_v7_capability(v7_candidates)
    revela_max_version = 7 if revela_v7.get("capable") else 6
    for mv in selected_mv_files:
        valid, ver = inspect_mv_header(mv)
        if not valid:
            invalid_magic += 1
            failed += 1
            continue

        out_rev = rev_dir / f"{mv.stem}.move"
        ipc_rev = ipc_rev_dir / f"{mv.stem}.move"
        out_dis = dis_dir / f"{mv.stem}.mv.asm"
        ipc_dis = ipc_dis_dir / f"{mv.stem}.mv.asm"

        # Fast-path cached valid Revela output
        if out_rev.exists() and out_rev.stat().st_size > 20:
            txt = out_rev.read_text(encoding="utf-8", errors="ignore")
            if txt.strip():
                if not ipc_rev.exists() or ipc_rev.stat().st_size != out_rev.stat().st_size:
                    shutil.copy2(out_rev, ipc_rev)
                revela_ok += 1
                fns_by_mod[mv.stem] = set(PUB_FN_RE.findall(txt))
                continue

        # Fast-path cached valid disassembly output (reject old error messages!).
        # ERSIN5-V7-VERIFIER-REPAIR: once the deployed Revela has *proven* v7
        # capability, a cached v7 disassembly no longer short-circuits the
        # module; Revela gets a real chance to upgrade the corpus artifact and
        # its own cached output becomes the fast path from the next cycle on.
        if (
            out_dis.exists()
            and out_dis.stat().st_size > 40
            and not (ver == 7 and revela_max_version >= 7)
        ):
            txt = out_dis.read_text(encoding="utf-8", errors="ignore")
            if is_valid_disasm_text(txt):
                if not ipc_dis.exists() or ipc_dis.stat().st_size != out_dis.stat().st_size:
                    shutil.copy2(out_dis, ipc_dis)
                disasm_v7 += 1
                fns_by_mod[mv.stem] = set(PUB_FN_RE.findall(txt))
                continue

        revela_failure: dict[str, Any] | None = None
        # Move <= proven Revela capability -> try Revela first; anything newer
        # (or any Revela failure below) -> direct standalone disassembly.
        if ver <= revela_max_version:
            # Revela receives an absolute existing .mv path, also when tdir is relative.
            revela_attempted += 1
            r = run_safe([REVELA_BIN, "--bytecode", str(mv.resolve())], timeout=15)
            rev_ok = (
                r["rc"] == 0
                and bool(r["stdout"].strip())
                and r["out_len"] > 20
                and "UNKNOWN_VERSION" not in r["stderr"]
                and "panicked at " not in r["stderr"]
            )
            if rev_ok:
                out_rev.write_text(r["stdout"], encoding="utf-8")
                ipc_rev.write_text(r["stdout"], encoding="utf-8")
                revela_ok += 1
                fns_by_mod[mv.stem] = set(PUB_FN_RE.findall(r["stdout"]))
                continue
            stderr = str(r.get("stderr") or "")
            if "SUI_V7_ENUM_UNSUPPORTED" in stderr:
                revela_status = "SUI_V7_ENUM_UNSUPPORTED"
            elif "UNKNOWN_VERSION" in stderr:
                revela_status = "UNKNOWN_VERSION"
            elif r.get("rc") == -1:
                revela_status = "REVELA_TIMEOUT"
            elif "panicked at " in stderr:
                revela_status = "REVELA_PANIC"
            elif r.get("rc") != 0:
                revela_status = f"REVELA_RC_{r.get('rc')}"
            else:
                revela_status = "REVELA_EMPTY_OR_INVALID_OUTPUT"
            revela_failure = {
                "file": mv.name,
                "bytecode_version": ver,
                "status": revela_status,
                "rc": r.get("rc"),
                "error": _bounded_skry_error(r.get("err_tail") or r.get("stdout")),
            }

        # Fallback (or direct path for Move v7): isolated standalone disassembly
        d = disassemble_standalone_mv(mv, timeout=20)
        if d["ok"]:
            out_dis.write_text(d["stdout"], encoding="utf-8")
            ipc_dis.write_text(d["stdout"], encoding="utf-8")
            disasm_v7 += 1
            fns_by_mod[mv.stem] = set(PUB_FN_RE.findall(d["stdout"]))
        else:
            failed += 1
        if revela_failure is not None:
            revela_failure["disassembly"] = {
                "status": "OK" if d["ok"] else "ERROR",
                "rc": d.get("rc"),
                "path": str(ipc_dis) if d["ok"] else None,
                "bytes": ipc_dis.stat().st_size if d["ok"] else 0,
                "error": "" if d["ok"] else _bounded_skry_error(d.get("err")),
            }
            revela_failures.append(revela_failure)

    return {
        "mv_total": len(mv_files),
        "mv_processed": len(selected_mv_files),
        "mv_deferred": len(mv_files) - len(selected_mv_files),
        "revela_ok": revela_ok,
        "revela_attempted": revela_attempted,
        "revela_failed": len(revela_failures),
        "revela_enum_unsupported": sum(
            item["status"] == "SUI_V7_ENUM_UNSUPPORTED" for item in revela_failures
        ),
        "revela_failures": revela_failures,
        "disasm_v7_fallback": disasm_v7,
        "disasm_v7": disasm_v7,
        "invalid_magic": invalid_magic,
        "failed": failed,
        "revela_v7_capability": revela_v7,
        "modules_indexed": len(fns_by_mod),
        "fns_by_mod": {k: sorted(v)[:50] for k, v in fns_by_mod.items()},
    }


def compute_w2_version_skew(tdir: Path, fns_by_mod: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Compute V1->V2 W2_VERSION_SKEW upgrade diffs against backup/build artifacts."""
    skews: list[dict[str, Any]] = []
    bak_src = tdir / "sources.interface_stubs_bak"
    cur_src = tdir / "sources"
    if cur_src.exists() and bak_src.exists():
        for f in sorted(cur_src.rglob("*.move")):
            bf = bak_src / f.name
            if not bf.exists():
                continue
            cur_fns = set(PUB_FN_RE.findall(f.read_text(encoding="utf-8", errors="ignore")))
            bak_fns = set(PUB_FN_RE.findall(bf.read_text(encoding="utf-8", errors="ignore")))
            added = sorted(cur_fns - bak_fns)
            removed = sorted(bak_fns - cur_fns)
            if added or removed:
                skews.append(
                    {
                        "target": tdir.name,
                        "module": f.stem,
                        "function": (removed or added)[0],
                        "rule": "W2_VERSION_SKEW",
                        "severity": "HIGH" if removed else "MEDIUM",
                        "added_functions": added[:10],
                        "removed_functions": removed[:10],
                    }
                )
    bc_dir = tdir / "bytecode_modules"
    build_dir = tdir / "build"
    if bc_dir.exists() and build_dir.exists():
        build_mvs = {p.stem: p for p in build_dir.rglob("bytecode_modules/*.mv")}
        for mv in sorted(bc_dir.glob("*.mv")):
            bmv = build_mvs.get(mv.stem)
            if bmv and bmv.exists():
                h1 = hashlib.sha256(mv.read_bytes()).hexdigest()[:16]
                h2 = hashlib.sha256(bmv.read_bytes()).hexdigest()[:16]
                if h1 != h2:
                    skews.append(
                        {
                            "target": tdir.name,
                            "module": mv.stem,
                            "function": "module_upgrade",
                            "rule": "W2_VERSION_SKEW",
                            "severity": "HIGH",
                            "onchain_sha16": h1,
                            "build_sha16": h2,
                        }
                    )
    return skews


def run_skry_target(
    tdir: Path,
    ipc_revela_root: Path | None = None,
    timeout: int = 60,
    ipc_disasm_root: Path | None = None,
    ipc_disasm_source_root: Path | None = None,
    rule_inventory: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Skry fail-closed on sources/Revela and bytecode-derived Move stubs.

    Only rc=0 and rc=1 with a complete JSON document are successful scans.
    Skry uses rc=1 for findings; parser, spawn, timeout and every other exit
    code remain technical failures even when stdout happens to contain JSON.
    """
    env = dict(os.environ)
    env["SKRY_NO_LLM"] = "1"
    env["SKRY_SKIP_LLM"] = "1"
    # This Skry release still validates the LLM mode even with NO_LLM set.
    # Manual mode keeps the defensive static scan credential-free.
    env["SKRY_LLM_MODE"] = "manual"
    inventory = rule_inventory if rule_inventory is not None else _SKRY_RULE_INVENTORY
    # A successful live listing is authoritative: do not pass stale/unknown
    # names to wrappers containing only the deterministic rule set.  The
    # known eight-name set is a fallback for an unavailable listing only.
    live_listing = rule_inventory is not None or inventory.get("rules_status") == "OK" or bool(inventory.get("rule_names"))
    suppressed_rules = set() if live_listing else set(SKRY_LLM_RULE_NAMES)
    suppressed_rules.update(str(name) for name in (inventory.get("llm_rules") or []) if str(name))
    skip_tests = _inventory_flag(inventory.get("skip_tests_supported"), True)
    scan_dirs: list[tuple[str, Path]] = []

    src_dir = tdir / "sources"
    if src_dir.exists() and any(src_dir.rglob("*.move")):
        scan_dirs.append(("sources", src_dir))

    rev_dir = (ipc_revela_root or IPC_REVELA_DIR) / tdir.name
    if rev_dir.exists() and any(rev_dir.glob("*.move")):
        scan_dirs.append(("revela_decompiled", rev_dir))

    disassembled: dict[str, Any] = {
        "status": "NOT_REQUESTED", "count": 0, "files": [], "failures": []
    }
    if not any(label == "revela_decompiled" for label, _ in scan_dirs):
        disassembled = materialize_disassembled_sources(
            tdir,
            ipc_disasm_root=ipc_disasm_root,
            ipc_source_root=ipc_disasm_source_root,
        )
        if disassembled["count"] > 0:
            scan_dirs.append(("disassembled_source", Path(disassembled["source_dir"])))

    if not scan_dirs:
        return {
            "rc": -3,
            "status": "NO_MOVE_SOURCES",
            "findings": [],
            "out_len": 0,
            "err_tail": "NO_MOVE_SOURCES",
            "error": "NO_MOVE_SOURCES",
            "scanned_dirs": [],
            "runs": [],
            "fallback_status": "NO_MOVE_SOURCES",
            "disassembled_source": disassembled,
        }

    seen: set[tuple[str, str, str, str]] = set()
    findings: list[dict[str, Any]] = []
    total_out = 0
    err_tails: list[str] = []
    runs: list[dict[str, Any]] = []
    technical_errors: list[dict[str, Any]] = []
    use_no_llm_worker = _skry_no_llm_worker_available()
    if use_no_llm_worker:
        env["SHADOW_SKRY_SOURCE_DIR"] = str(SKRY_SOURCE_DIR)

    for label, sdir in scan_dirs:
        # -da is required for the Datalog/AST evidence chain.  The JSON parser
        # removes its non-JSON preamble without confusing it with scan output.
        # The explicit `-r` rules path (when present) keeps the scan independent
        # of the service WorkingDirectory (PKG-165-T3).
        if use_no_llm_worker:
            command = [
                SKRY_PYTHON_BIN,
                "-c",
                _SKRY_NO_LLM_WORKER,
                str(sdir),
                str(SKRY_RULES_DIR),
                "1" if skip_tests else "0",
            ]
        else:
            command = [SKRY_BIN]
            if SKRY_RULES_DIR.is_dir():
                command.extend(["-r", str(SKRY_RULES_DIR)])
            command.extend([str(sdir), "-da", "-o", "json"])
            # Keep the explicit legacy-wrapper escape hatch for old direct callers.
            # Production inventory always advertises support and therefore always
            # emits --skip-tests.
            if skip_tests:
                command.append("--skip-tests")
            for rule_name in sorted(suppressed_rules):
                command.extend(["--suppress-rule", rule_name])
        try:
            r = run_safe(command, timeout=timeout, env=env)
        except Exception as exc:  # defensive: run_safe normally converts spawn errors
            r = {
                "rc": -2,
                "stdout": "",
                "stderr": f"{type(exc).__name__}: {exc}",
                "out_len": 0,
                "err_tail": f"{type(exc).__name__}: {exc}",
            }
        rc = int(r.get("rc", -2))
        total_out += int(r.get("out_len") or len(str(r.get("stdout") or "")))
        diagnostic_stderr = "\n".join(
            line for line in str(r.get("stderr") or "").splitlines()
            if not line.startswith(_SKRY_NO_LLM_METADATA_PREFIX)
        )
        error_tail = _bounded_skry_error(diagnostic_stderr or r.get("err_tail"))
        if error_tail:
            err_tails.append(f"{label}:{error_tail[:120]}")
        raw_items: list[dict[str, Any]] = []
        parse_error: str | None = None
        run_status = "OK"
        run_error = ""
        no_llm_metadata = _parse_skry_no_llm_metadata(str(r.get("stderr") or "")) if use_no_llm_worker else None
        if rc == -1:
            run_status = "TIMEOUT"
            run_error = error_tail or "SKRY_TIMEOUT"
        elif rc < 0:
            run_status = "SPAWN_ERROR"
            run_error = error_tail or f"SKRY_SPAWN_RC_{rc}"
        elif rc not in (0, 1):
            run_status = f"RC_{rc}"
            run_error = error_tail or f"SKRY_UNSUPPORTED_RC_{rc}"
        elif use_no_llm_worker and no_llm_metadata is None:
            run_status = "NO_LLM_METADATA_MISSING"
            run_error = "SKRY_NO_LLM_METADATA_MISSING_OR_INVALID"
        elif use_no_llm_worker and int(no_llm_metadata.get("selected_rule_count") or 0) <= 0:
            run_status = "NO_LLM_RULES_EMPTY"
            run_error = "SKRY_NO_LLM_RULES_EMPTY"
        elif use_no_llm_worker and re.search(
            r"DeepSeek not available|LLM error|LLM PROMPT|Paste JSON response",
            diagnostic_stderr,
            flags=re.IGNORECASE,
        ):
            run_status = "LLM_PATH_UNEXPECTED"
            run_error = "SKRY_NO_LLM_WORKER_REACHED_LLM_PATH"
        else:
            raw_items, parse_error = _parse_skry_json_output_checked(str(r.get("stdout") or ""))
            if parse_error is not None:
                run_status = "PARSE_ERROR"
                run_error = parse_error
                raw_items = []

        accepted_before = len(findings)
        if run_status == "OK":
            for item in raw_items:
                norm = normalize_finding(item, tdir.name, label)
                if _is_llm_rule_name(norm["rule"]) or norm["rule"] in suppressed_rules:
                    continue
                key = (norm["rule"], norm["module"], norm["function"], str(norm.get("line") or ""))
                if key in seen:
                    continue
                seen.add(key)
                findings.append(norm)
        else:
            technical_errors.append({
                "source_dir": label,
                "status": run_status,
                "rc": rc,
                "error": run_error,
            })
            err_tails.append(f"{label}:{run_status}:{_bounded_skry_error(run_error, limit=120)}")
        runs.append({
            "source_dir": label,
            "rc": rc,
            "status": run_status,
            "json_valid": rc in (0, 1) and parse_error is None and run_status == "OK",
            "findings_count": len(findings) - accepted_before,
            "out_len": int(r.get("out_len") or 0),
            "error": run_error,
            "execution_mode": "native_no_llm_worker" if use_no_llm_worker else "legacy_cli_manual",
            "no_llm": no_llm_metadata,
        })

    status = technical_errors[0]["status"] if technical_errors else "OK"
    result_rc = (
        int(technical_errors[0]["rc"])
        if technical_errors
        else (1 if any(run["rc"] == 1 for run in runs) else 0)
    )
    combined_error = " | ".join(err_tails)

    return {
        "rc": result_rc,
        "status": status,
        "outcome": "ERROR" if technical_errors else ("FINDINGS" if findings else "NO_FINDINGS"),
        "findings": findings,
        "out_len": total_out,
        "err_tail": _bounded_skry_error(combined_error),
        "error": _bounded_skry_error(combined_error) if technical_errors else "",
        "scanned_dirs": [lbl for lbl, _ in scan_dirs],
        "runs": runs,
        "fallback_status": (
            "DISASSEMBLED_SOURCE_FALLBACK"
            if any(label == "disassembled_source" for label, _ in scan_dirs)
            else "SOURCE_OR_REVELA"
        ),
        "disassembled_source": disassembled,
        "suppressed_rules": sorted(suppressed_rules),
        "skip_tests": skip_tests,
        "execution_mode": "native_no_llm_worker" if use_no_llm_worker else "legacy_cli_manual",
        "no_llm": {
            "verified": bool(runs) and all((run.get("no_llm") or {}).get("no_llm") is True for run in runs) if use_no_llm_worker else False,
            "selected_rules": sorted({
                name for run in runs for name in ((run.get("no_llm") or {}).get("selected_rules") or [])
            }),
            "selected_rule_count": max([int((run.get("no_llm") or {}).get("selected_rule_count") or 0) for run in runs] or [0]),
            "excluded_llm_rules": sorted({
                name for run in runs for name in ((run.get("no_llm") or {}).get("excluded_llm_rules") or [])
            }),
            "excluded_feature_rules": (next(iter(runs), {}).get("no_llm") or {}).get("excluded_feature_rules", {}) if runs else {},
            "semantic_classification": "DISABLED_NO_LLM" if use_no_llm_worker else "UNPROVEN_LEGACY_CLI",
        },
    }


def _bounded_skry_error(value: Any, limit: int = 300) -> str:
    """Keep diagnostic tails useful without copying credential-like values."""
    text = str(value or "")
    assignment = re.compile(r"(?i)(?<![A-Za-z0-9_])[\"']?(?:password|token|secret|api[_-]?key)[\"']?\s*[=:]\s*")
    cursor = 0
    while True:
        match = assignment.search(text, cursor)
        if match is None:
            break
        start = match.end()
        if start >= len(text):
            break
        quote = text[start] if text[start] in "\"'" else ""
        if quote:
            end = start + 1
            while end < len(text):
                if text[end] == "\\":
                    end += 2
                    continue
                if text[end] == quote:
                    end += 1
                    break
                end += 1
            replacement = quote + "<redacted>" + quote
        else:
            end = start
            while end < len(text) and text[end] not in " \t\r\n,;&":
                end += 1
            replacement = "<redacted>"
        text = text[:start] + replacement + text[end:]
        cursor = start + len(replacement)
    return text[-limit:]


def load_skry_rule_inventory() -> dict[str, Any]:
    """Read the rule inventory without turning a loader failure into 37 rules."""
    list_rules_cmd = [SKRY_BIN, "--list-rules"]
    if SKRY_RULES_DIR.is_dir():
        list_rules_cmd.extend(["-r", str(SKRY_RULES_DIR)])
    result = run_safe(list_rules_cmd, timeout=15)
    rc = int(result.get("rc", -2))
    rule_names: list[str] = []
    llm_rules: list[str] = []
    deterministic_rules: list[str] = []
    for line in str(result.get("stdout", "")).splitlines():
        stripped = line.strip()
        is_rule_line = stripped.startswith("-") or re.match(
            r"^[a-z][a-z0-9_-]*\s+\[[A-Z]+\]", stripped
        )
        if not is_rule_line:
            continue
        name_match = re.search(r"([a-z][a-z0-9_-]*)\s+\[[A-Z]+\]", stripped)
        if name_match is None:
            rule_text = stripped.lstrip("-* ")
            rule_text = re.sub(r"^\[(?:LLM|MANUAL|PROMPT)\]\s*", "", rule_text, flags=re.IGNORECASE)
            name_match = re.match(r"[\"']?([a-z][a-z0-9_-]*)\b", rule_text)
        if name_match is None:
            continue
        name = name_match.group(1)
        rule_names.append(name)
        metadata = stripped.lower()
        if _is_llm_rule_name(name, metadata):
            llm_rules.append(name)
        else:
            deterministic_rules.append(name)
    parsed_count = len(rule_names)
    error = _bounded_skry_error(result.get("err_tail") or result.get("stderr"))
    if rc != 0:
        status = "LOAD_FAILED"
        count = 0
    elif parsed_count == 0:
        status = "EMPTY"
        count = 0
    else:
        status = "OK"
        count = parsed_count
    inventory = {
        "rule_count": count,
        "rule_names": rule_names,
        "deterministic_rules": deterministic_rules,
        "deterministic_rule_count": len(deterministic_rules),
        "llm_rules": sorted(set(llm_rules)),
        "llm_rule_count": len(set(llm_rules)),
        "skip_tests_supported": True,
        "rules_status": status,
        "gate_status": "OK" if status == "OK" else ("RULES_EMPTY" if status == "EMPTY" else "RULES_LOAD_FAILED"),
        "list_rules_rc": rc,
        "rules_error": error if status != "OK" else "",
    }
    global _SKRY_RULE_INVENTORY
    _SKRY_RULE_INVENTORY = inventory
    return inventory


def _movescanner_findings_payload(raw: Any, target_name: str) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = None
        for key in ("findings", "results", "vulnerabilities", "violations"):
            if key in raw:
                items = raw[key]
                break
        if items is None:
            raise ValueError("MoveScanner detector JSON has no findings array")
    else:
        raise ValueError("MoveScanner detector JSON must be an object or array")
    if not isinstance(items, list):
        raise ValueError("MoveScanner detector findings must be an array")
    return [normalize_finding(item, target_name, "movescanner") for item in items if isinstance(item, dict)]


def _run_movescanner_native(tdir: Path, bc_dir: Path, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    det_out = out_dir / "detector.json"
    det_graph_out = out_dir / "detector_graph.json"
    detector_command = [
        MOVESCANNER_BIN,
        "--path",
        str(bc_dir),
        "-o",
        str(det_out),
        "--skip-build",
        "-n",
        "detector",
    ]
    try:
        # MoveScanner writes detector_graph.json in its invocation cwd.  Pin
        # that cwd per run (and per isolated module below) instead of racing
        # parallel targets on a shared repository-level graph file.
        det = run_safe(detector_command, timeout=45, cwd=str(out_dir))
    except Exception as exc:
        det = {"rc": -2, "stdout": "", "stderr": str(exc), "err_tail": str(exc)}
    detector_rc = int(det.get("rc", -2))
    detector_status = "OK"
    errors: list[str] = []
    findings: list[dict[str, Any]] = []
    findings_count: int | None = None
    detector_output_missing = False
    detector_output_mode = "findings_json"
    combined_diagnostics = f"{det.get('stdout') or ''}\n{det.get('stderr') or ''}"
    input_deserialization_failed = (
        "fail to deserialize" in combined_diagnostics.lower()
        or "unknown_version" in combined_diagnostics.lower()
    )
    if detector_rc != 0:
        detector_status = f"DETECTOR_RC_{detector_rc}"
        errors.append(f"{detector_status}:{det.get('err_tail') or det.get('stderr') or 'no diagnostic'}")
    elif input_deserialization_failed:
        detector_status = "DETECTOR_INPUT_DESERIALIZE_ERROR"
        detector_output_mode = "unavailable"
        errors.append(
            f"{detector_status}:"
            f"{_bounded_skry_error(det.get('err_tail') or det.get('stdout') or 'no diagnostic')}"
        )
    else:
        try:
            if det_out.is_file():
                raw = json.loads(det_out.read_text(encoding="utf-8", errors="strict"))
            elif str(det.get("stdout") or "").strip():
                raw = json.loads(str(det["stdout"]))
            else:
                # MoveScanner 1.1.3 graph generation intentionally emits no
                # findings JSON when no detectors run.  Accept this only after
                # the independent graph schema has been validated below.
                detector_output_missing = True
                detector_output_mode = "graph_only"
            if not detector_output_missing:
                findings = _movescanner_findings_payload(raw, tdir.name)
                findings_count = len(findings)
        except Exception as exc:
            detector_status = "DETECTOR_PARSE_ERROR"
            errors.append(f"{detector_status}:{type(exc).__name__}:{exc}")

    graph_nodes: int | None = None
    graph_edges: int | None = None
    graph_valid = False
    if det_graph_out.is_file():
        try:
            graph = json.loads(det_graph_out.read_text(encoding="utf-8", errors="strict"))
            if not isinstance(graph, dict) or "nodes" not in graph or "edges" not in graph:
                raise ValueError("graph JSON requires nodes and edges")
            nodes, edges = graph["nodes"], graph["edges"]
            graph_nodes = len(nodes) if isinstance(nodes, (list, dict)) else int(nodes)
            graph_edges = len(edges) if isinstance(edges, (list, dict)) else int(edges)
            graph_valid = isinstance(nodes, (list, dict)) and isinstance(edges, (list, dict))
        except Exception as exc:
            errors.append(f"GRAPH_PARSE_ERROR:{type(exc).__name__}:{exc}")
            if detector_status == "OK":
                detector_status = "GRAPH_PARSE_ERROR"
    if detector_output_missing and not input_deserialization_failed:
        if graph_valid:
            # A valid graph-only result is a real zero-findings outcome for
            # this MoveScanner build, not a parser failure or a fabricated
            # vulnerability count.
            findings = []
            findings_count = 0
            detector_status = "OK"
        else:
            detector_status = "DETECTOR_PARSE_ERROR"
            errors.append("DETECTOR_PARSE_ERROR:ValueError:MoveScanner detector produced no JSON output and no valid graph")

    irs: dict[str, dict[str, Any]] = {}
    for ir in IR_TYPES:
        command = [
            MOVESCANNER_BIN,
            "--path",
            str(bc_dir),
            "--skip-build",
            "-n",
            "-i",
            ir,
            "printer",
        ]
        ir_dir = out_dir / "printer" / ir
        try:
            rr = run_safe(command, timeout=30, cwd=str(out_dir))
        except Exception as exc:
            rr = {"rc": -2, "err_tail": str(exc)}
        rc = int(rr.get("rc", -2))
        ir_files = list(ir_dir.glob("*")) if ir_dir.exists() else []
        irs[ir] = {
            "rc": rc,
            "status": "OK" if rc == 0 else f"RC_{rc}",
            "files": len(ir_files),
            "bytes": sum(f.stat().st_size for f in ir_files if f.is_file()),
            "error": _bounded_skry_error(rr.get("err_tail")) if rc != 0 else "",
        }
        if rc != 0:
            errors.append(f"IR_{ir}_RC_{rc}:{rr.get('err_tail') or 'no diagnostic'}")
    if detector_status == "OK" and any(item["rc"] != 0 for item in irs.values()):
        detector_status = "IR_ERROR"
    return {
        "detector_rc": detector_rc,
        "detector_attempted": True,
        "detector_status": detector_status,
        "detector_output_mode": detector_output_mode,
        "input_deserialization_failed": input_deserialization_failed,
        "graph_valid": graph_valid,
        "detector_command": detector_command,
        "findings": findings,
        "findings_count": findings_count,
        "irs": irs,
        "graph_nodes": graph_nodes,
        "graph_edges": graph_edges,
        "errors": errors,
    }


def _run_movescanner_native_per_module(
    tdir: Path,
    modules: list[Path],
    out_dir: Path,
) -> dict[str, Any]:
    """Isolate native MoveScanner executions after a multi-module failure.

    MoveScanner 1.1.3 can panic while building a cross-module batch CFG even
    when every contained module succeeds independently.  Running each real
    ``.mv`` in its own bytecode directory preserves native detector/IR
    evidence for healthy modules and identifies the exact modules that still
    require disassembly fallback.  No timeout, panic or missing output is
    converted into a successful zero-finding result.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    module_results: list[dict[str, Any]] = []
    native_results: list[tuple[Path, dict[str, Any]]] = []
    failed_modules: list[str] = []
    detector_failed_modules: list[str] = []
    findings: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, mv in enumerate(modules):
        safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", mv.stem)[:100] or "module"
        module_root = out_dir / f"module_{index:04d}_{safe_stem}"
        isolated_bytecode = module_root / "bytecode_modules"
        isolated_bytecode.mkdir(parents=True, exist_ok=True)
        shutil.copy2(mv, isolated_bytecode / mv.name)
        result = _run_movescanner_native(tdir, isolated_bytecode, module_root / "result")
        native_results.append((mv, result))
        status = str(result.get("detector_status") or "NOT_RUN")
        if status != "OK":
            failed_modules.append(mv.name)
        if result.get("detector_rc") != 0 or result.get("findings_count") is None:
            detector_failed_modules.append(mv.name)
        module_errors = [str(item) for item in (result.get("errors") or [])]
        errors.extend(f"{mv.name}:{item}" for item in module_errors)
        # Detector findings and graphs remain real E1 evidence even when a
        # supplemental IR printer fails.  Keep them separate from the honest
        # full-pipeline/IR failure status instead of discarding them.
        if result.get("detector_rc") == 0 and result.get("findings_count") is not None:
            findings.extend(result.get("findings") or [])
        module_results.append({
            "file": mv.name,
            "status": status,
            "detector_rc": result.get("detector_rc"),
            "findings_count": result.get("findings_count"),
            "graph_nodes": result.get("graph_nodes"),
            "graph_edges": result.get("graph_edges"),
            "errors": module_errors,
        })

    successful = [result for _mv, result in native_results if result.get("detector_status") == "OK"]
    failed = [result for _mv, result in native_results if result.get("detector_status") != "OK"]
    detector_successful = [
        result for _mv, result in native_results
        if result.get("detector_rc") == 0 and result.get("findings_count") is not None
    ]
    first_failure = failed[0] if failed else {}
    irs: dict[str, dict[str, Any]] = {}
    for ir in IR_TYPES:
        items = [result.get("irs", {}).get(ir, {}) for _mv, result in native_results]
        first_bad = next((item for item in items if int(item.get("rc", -2)) != 0), None)
        ir_errors = [
            f"{mv.name}:{(result.get('irs', {}).get(ir, {}) or {}).get('error')}"
            for mv, result in native_results
            if int((result.get("irs", {}).get(ir, {}) or {}).get("rc", -2)) != 0
        ]
        irs[ir] = {
            "rc": 0 if first_bad is None else int(first_bad.get("rc", -2)),
            "status": "OK" if first_bad is None else f"RC_{int(first_bad.get('rc', -2))}",
            "files": sum(int(item.get("files") or 0) for item in items if int(item.get("rc", -2)) == 0),
            "bytes": sum(int(item.get("bytes") or 0) for item in items if int(item.get("rc", -2)) == 0),
            "error": _bounded_skry_error(" | ".join(ir_errors)),
            "modules_total": len(native_results),
            "modules_ok": sum(int(item.get("rc", -2)) == 0 for item in items),
        }

    complete = not failed
    detector_complete = not detector_failed_modules
    counts = [result.get("findings_count") for result in detector_successful]
    graph_nodes = [result.get("graph_nodes") for result in detector_successful]
    graph_edges = [result.get("graph_edges") for result in detector_successful]
    return {
        "detector_rc": 0 if complete else first_failure.get("detector_rc"),
        "detector_attempted": bool(native_results),
        "detector_status": "OK" if complete else str(first_failure.get("detector_status") or "NATIVE_MODULE_FAILURE"),
        "detector_output_mode": "per_module_native",
        "graph_valid": bool(detector_successful) and all(result.get("graph_valid") for result in detector_successful),
        "detector_command": (successful[0] if successful else native_results[0][1]).get("detector_command") if native_results else None,
        "detector_command_scope": "one_real_bytecode_module_per_process",
        "findings": findings,
        # A partial native batch has no honest total finding count.  Keep the
        # parsed findings as E1 candidates but mark the aggregate incomplete.
        "findings_count": sum(int(value or 0) for value in counts) if detector_complete else None,
        "successful_findings_count": sum(int(value or 0) for value in counts),
        "findings_partial": not detector_complete,
        "ir_partial": bool(failed),
        "irs": irs,
        "graph_nodes": (
            sum(int(value) for value in graph_nodes)
            if detector_complete and all(value is not None for value in graph_nodes)
            else None
        ),
        "graph_edges": (
            sum(int(value) for value in graph_edges)
            if detector_complete and all(value is not None for value in graph_edges)
            else None
        ),
        "failed_modules": failed_modules,
        "detector_failed_modules": detector_failed_modules,
        "module_results": module_results,
        "modules_total": len(native_results),
        "modules_ok": len(successful),
        "detector_modules_ok": len(detector_successful),
        "errors": errors,
    }


def _prune_movescanner_run_dirs(
    run_root: Path,
    *,
    current_run: Path,
    keep: int,
    min_age_seconds: float,
) -> dict[str, Any]:
    """Prune only old, direct ``run_*`` children owned by this target.

    The current run and the newest ``keep`` runs always remain available for
    diagnostics.  Non-directories, symlinks and every non-``run_*`` entry are
    left untouched.  A minimum age avoids removing recent work merely because
    several targets finish in quick succession.
    """
    report: dict[str, Any] = {
        "status": "OK",
        "keep": max(1, int(keep)),
        "min_age_seconds": max(0.0, float(min_age_seconds)),
        "removed": [],
        "retained": [],
        "skipped": [],
        "errors": [],
    }
    try:
        root_resolved = run_root.resolve()
        current_resolved = current_run.resolve()
        candidates: list[tuple[float, str, Path]] = []
        for candidate in run_root.iterdir():
            if re.fullmatch(r"run_[A-Za-z0-9_]+", candidate.name) is None:
                continue
            try:
                if candidate.is_symlink() or not candidate.is_dir():
                    report["skipped"].append(candidate.name)
                    continue
                resolved = candidate.resolve()
                if resolved.parent != root_resolved:
                    report["skipped"].append(candidate.name)
                    continue
                mtime = candidate.stat(follow_symlinks=False).st_mtime
                candidates.append((mtime, candidate.name, candidate))
            except OSError as exc:
                report["errors"].append({
                    "path": candidate.name,
                    "error": f"{type(exc).__name__}: {_bounded_skry_error(exc)}",
                })

        candidates.sort(reverse=True)
        now = time.time()
        retained_count = max(1, int(keep))
        minimum_age = max(0.0, float(min_age_seconds))
        for index, (mtime, _name, candidate) in enumerate(candidates):
            if candidate.resolve() == current_resolved or index < retained_count:
                report["retained"].append(candidate.name)
                continue
            if now - mtime < minimum_age:
                report["retained"].append(candidate.name)
                continue
            try:
                shutil.rmtree(candidate)
                report["removed"].append(candidate.name)
            except FileNotFoundError:
                report["skipped"].append(candidate.name)
            except OSError as exc:
                report["errors"].append({
                    "path": candidate.name,
                    "error": f"{type(exc).__name__}: {_bounded_skry_error(exc)}",
                })
    except OSError as exc:
        report["errors"].append({
            "path": run_root.name,
            "error": f"{type(exc).__name__}: {_bounded_skry_error(exc)}",
        })
    if report["errors"]:
        report["status"] = "PARTIAL"
    return report


def _movescanner_ir_only_failure(result: dict[str, Any]) -> bool:
    """Return whether a completed detector run failed only in an IR printer."""
    return (
        result.get("detector_rc") == 0
        and result.get("detector_status") == "IR_ERROR"
        and result.get("findings_count") is not None
    )


def run_movescanner_6ir(tdir: Path) -> dict[str, Any]:
    """Run native MoveScanner on supported bytecode and honest Sui disassembly on v7+.

    The deployed MoveScanner historically understands v6 only.  Since
    ERSIN5-V7-VERIFIER-REPAIR a real single-module detector probe on a v7
    module of this batch decides per binary identity whether v7 modules join
    the native run.  Without a proven probe (or on any native failure) v7
    modules are never reported as a successful zero-finding scan: native
    findings stay unknown and the real disassembly fallback is persisted with
    per-module return codes and byte counts.
    """
    bc_dir = (tdir / "bytecode_modules").resolve()
    mv_files = sorted(bc_dir.glob("*.mv")) if bc_dir.exists() else []
    if not mv_files:
        return {
            "status": "SKIPPED_NO_BYTECODE",
            "mode": "not_applicable",
            "detector_rc": None,
            "detector_attempted": False,
            "detector_status": "NOT_RUN_NO_BYTECODE",
            "findings": [],
            "findings_count": None,
            "irs": {},
            "graph_nodes": None,
            "graph_edges": None,
            "fallback": {"status": "NOT_REQUESTED", "files": 0, "bytes": 0, "results": []},
            "error": "",
        }

    supported: list[Path] = []
    unsupported: list[tuple[Path, int]] = []
    invalid: list[dict[str, Any]] = []
    for mv in mv_files:
        valid, version = inspect_mv_header(mv)
        if not valid:
            invalid.append({"file": mv.name, "error": "INVALID_MAGIC"})
        elif version <= MOVESCANNER_MAX_BYTECODE_VERSION:
            supported.append(mv)
        else:
            unsupported.append((mv, version))

    # ERSIN5-V7-VERIFIER-REPAIR: promote v7 modules into the native run only
    # after the deployed binary really detected a v7 module (rc == 0 with real
    # detector output).  The probe result is cached per binary identity, so a
    # v6-only binary keeps the fail-closed fallback at zero extra cost.
    ms_v7 = {"tool": "movescanner", "capable": False, "probed": False, "status": "NOT_PROBED_NO_V7"}
    promoted_v7: list[Path] = []
    if unsupported:
        # ERSIN5-STATIC-PROBE-R2/R3 (CodeRabbit): a module-specific probe
        # failure (hard=False) - including a module-specific deserialization
        # failure of a damaged/truncated v7 sample - never condemns the
        # binary globally: the loop moves on to the next real v7 candidate,
        # and an all-soft batch stays uncached for an honest retry next
        # cycle.  Only a decisive verdict (proven capability, or a
        # hard-cached global version error proven by the binary's own
        # UNKNOWN_VERSION version-gate signature) stops the candidate loop.
        v7_probe_candidates = [
            mv for mv, ver in unsupported if ver == 7
        ][:V7_PROBE_CANDIDATES]
        for candidate in v7_probe_candidates:
            ms_v7 = probe_movescanner_v7_capability(candidate)
            if ms_v7.get("capable") or ms_v7.get("hard"):
                break
        if ms_v7.get("capable"):
            promoted_v7 = [mv for mv, ver in unsupported if ver == 7]
            supported.extend(promoted_v7)
            unsupported = [(mv, ver) for mv, ver in unsupported if ver != 7]

    run_root = IR_WORK_DIR / tdir.name
    run_root.mkdir(parents=True, exist_ok=True)
    out_dir = Path(tempfile.mkdtemp(prefix="run_", dir=run_root))
    native: dict[str, Any] = {
        "detector_rc": None,
        "detector_attempted": False,
        "detector_status": "NOT_RUN_UNSUPPORTED_BYTECODE_V7" if unsupported else "NOT_RUN_NO_SUPPORTED_BYTECODE",
        "findings": [],
        "findings_count": None,
        "irs": {},
        "graph_nodes": None,
        "graph_edges": None,
        "errors": [],
    }
    if supported:
        if unsupported:
            with tempfile.TemporaryDirectory(prefix="shadow_ms_v6_") as isolated:
                isolated_dir = Path(isolated).resolve()
                isolated_bytecode_dir = isolated_dir / "bytecode_modules"
                isolated_bytecode_dir.mkdir()
                for mv in supported:
                    shutil.copy2(mv, isolated_bytecode_dir / mv.name)
                native = _run_movescanner_native(tdir, isolated_bytecode_dir, out_dir)
        else:
            native = _run_movescanner_native(tdir, bc_dir, out_dir)
        if (
            str(native.get("detector_status") or "NOT_RUN") != "OK"
            and not _movescanner_ir_only_failure(native)
        ):
            batch_failure = {
                "detector_rc": native.get("detector_rc"),
                "detector_status": native.get("detector_status"),
                "errors": list(native.get("errors") or []),
            }
            native = _run_movescanner_native_per_module(
                tdir,
                supported,
                out_dir / "native_module_isolation",
            )
            native["batch_failure"] = batch_failure

    fallback_dir = out_dir / "sui_disassemble_v7_fallback"
    fallback_results: list[dict[str, Any]] = []
    fallback_files = 0
    fallback_bytes = 0
    # A promoted v7 module whose native detector run failed must not be
    # reported as a successful native zero-findings scan; it falls back to the
    # honest per-module disassembly evidence like any unproven module.
    native_failed = (
        bool(supported)
        and str(native.get("detector_status") or "NOT_RUN")
        not in {
            "OK",
            "NOT_RUN_UNSUPPORTED_BYTECODE_V7",
            "NOT_RUN_NO_SUPPORTED_BYTECODE",
        }
        and not _movescanner_ir_only_failure(native)
    )
    fallback_targets: list[tuple[Path, int]] = list(unsupported)
    if native_failed:
        failed_module_names = set(native.get("failed_modules") or [])
        if failed_module_names:
            fallback_targets.extend(
                (mv, inspect_mv_header(mv)[1])
                for mv in supported
                if mv.name in failed_module_names
            )
        elif promoted_v7:
            # Backwards-compatible fail-closed behavior for embedders whose
            # custom native adapter does not return per-module diagnostics.
            fallback_targets.extend((mv, 7) for mv in promoted_v7)
    for mv, version in fallback_targets:
        try:
            disassembled = disassemble_standalone_mv(mv, timeout=30)
        except Exception as exc:
            disassembled = {
                "ok": False,
                "rc": -2,
                "stdout": "",
                "version": version,
                "err": f"{type(exc).__name__}: {exc}",
            }
        payload = str(disassembled.get("stdout") or "")
        disassembly_ok = bool(disassembled.get("ok"))
        valid_output = disassembly_ok and is_valid_disasm_text(payload)
        error = _bounded_skry_error(disassembled.get("err"))
        if disassembly_ok and not valid_output:
            error = "EMPTY_OR_INVALID_DISASSEMBLY"
        record: dict[str, Any] = {
            "file": mv.name,
            "bytecode_version": version,
            "rc": disassembled.get("rc"),
            "status": "OK" if valid_output else "ERROR",
            "error": error,
            "bytes": 0,
        }
        if valid_output:
            fallback_dir.mkdir(parents=True, exist_ok=True)
            destination = fallback_dir / f"{mv.stem}.mv.asm"
            destination.write_text(payload, encoding="utf-8")
            record["path"] = str(destination)
            record["bytes"] = destination.stat().st_size
            fallback_files += 1
            fallback_bytes += int(record["bytes"])
        fallback_results.append(record)

    errors = list(native.get("errors") or [])
    errors.extend(f"{item['file']}:{item['error']}" for item in invalid)
    for item in fallback_results:
        if item["status"] == "OK":
            continue
        reason = (
            f"SUI_DISASSEMBLE_RC_{item['rc']}"
            if item.get("rc") != 0
            else "SUI_DISASSEMBLE_INVALID_OUTPUT"
        )
        errors.append(f"{item['file']}:{reason}:{item['error']}")
    fallback_status = "NOT_REQUESTED"
    if fallback_targets:
        fallback_status = "OK" if all(item["status"] == "OK" for item in fallback_results) else "ERROR"
    native_status = str(native.get("detector_status") or "NOT_RUN")
    native_mode = "movescanner_native_v7" if promoted_v7 else "movescanner_native_v6"
    if unsupported:
        first_version = unsupported[0][1]
        status = f"UNSUPPORTED_BYTECODE_V{first_version}"
        mode = native_mode if supported else "sui_disassemble_v7_fallback"
    elif invalid:
        status = "INVALID_BYTECODE"
        mode = native_mode if supported else "unavailable"
    elif native_status != "OK":
        status = native_status
        mode = native_mode
    else:
        status = "OK"
        mode = native_mode
    technical_error = bool(invalid) or native_status not in {
        "OK",
        "NOT_RUN_UNSUPPORTED_BYTECODE_V7",
        "NOT_RUN_NO_SUPPORTED_BYTECODE",
    } or fallback_status == "ERROR"
    retention = _prune_movescanner_run_dirs(
        run_root,
        current_run=out_dir,
        keep=MOVESCANNER_RUN_RETENTION_COUNT,
        min_age_seconds=MOVESCANNER_RUN_MIN_AGE_SECONDS,
    )
    return {
        "status": status,
        "mode": mode,
        "native_status": native_status,
        "native_batch_failure": native.get("batch_failure"),
        "native_modules_total": native.get("modules_total"),
        "native_modules_ok": native.get("modules_ok"),
        "native_detector_modules_ok": native.get("detector_modules_ok"),
        "native_failed_modules": native.get("failed_modules") or [],
        "native_detector_failed_modules": native.get("detector_failed_modules") or [],
        "native_module_results": native.get("module_results") or [],
        "detector_rc": native.get("detector_rc"),
        "detector_attempted": bool(native.get("detector_attempted")),
        "detector_status": native_status,
        "detector_output_mode": native.get("detector_output_mode"),
        "graph_valid": native.get("graph_valid"),
        "detector_command": native.get("detector_command"),
        "output_dir": str(out_dir),
        "retention": retention,
        "findings": native.get("findings") or [],
        "findings_count": native.get("findings_count"),
        "irs": native.get("irs") or {},
        "graph_nodes": native.get("graph_nodes"),
        "graph_edges": native.get("graph_edges"),
        "v7_capability": ms_v7,
        "bytecode": {
            "total": len(mv_files),
            "native_v6": len(supported) - len(promoted_v7),
            "native_v7": len(promoted_v7),
            "unsupported": [{"file": mv.name, "version": version} for mv, version in unsupported],
            "invalid": invalid,
            "sui_contract": (
                "Sui 1.85.2 bytecode v7; MoveScanner native maximum v7 (probed on a real v7 module)"
                if ms_v7.get("capable")
                else "Sui 1.85.2 bytecode v7; MoveScanner native maximum v6 (v7 unproven)"
            ),
        },
        "fallback": {
            "status": fallback_status,
            "mode": "sui_disassemble_v7_fallback" if fallback_targets else None,
            "files": fallback_files,
            "bytes": fallback_bytes,
            "results": fallback_results,
        },
        "technical_error": technical_error,
        "error": _bounded_skry_error(" | ".join(errors)),
    }


def is_enqueueable_finding(item: dict[str, Any]) -> bool:
    rule = str(item.get("rule") or item.get("detector") or item.get("name") or item.get("id") or "")
    sev = str(item.get("severity") or item.get("level") or "").upper()
    if sev in ("HIGH", "CRITICAL"):
        return True
    rl = rule.lower()
    return any(k in rl for k in HIGH_KEYWORDS)


def enqueue_high_findings(
    target_name: str,
    items: list[dict[str, Any]],
    source_tool: str,
    db_path: Path | None = None,
) -> int:
    """Idempotently enqueue HIGH/CRITICAL static findings into ipc_validation_queue.

    Strictly respects every SQLite CHECK constraint on `ipc_validation_queue`:
    - `status = 'PENDING'`
    - `evidence_tier = 'E1'`
    - `patched_control = 'NOT_RUN'`
    - `patched_control_executed = 0`
    - `non_vacuous_verified = 0`
    - `verifier_signoff = 0`
    - `witness_families_mask = 1`
    - `bayes_confidence = 0.5`
    - `net_delta_usd = 0.0`
    """
    target_db = db_path or IPC_DB_PATH
    enqueueable = [item for item in items if is_enqueueable_finding(item)]
    if not enqueueable:
        return 0
    if not target_db.exists():
        raise FileNotFoundError(f"validation queue database is missing: {target_db}")
    now_ms = int(time.time() * 1000)
    inserted = 0
    con: sqlite3.Connection | None = None
    try:
        con = sqlite3.connect(str(target_db), timeout=10.0)
        con.execute("PRAGMA busy_timeout=10000")
        journal_mode = str(con.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
        if journal_mode != "wal":
            raise RuntimeError(f"validation queue requires SQLite WAL, got {journal_mode}")
        con.execute("PRAGMA synchronous=NORMAL")
        for it in enqueueable:
            rule = str(it.get("rule") or it.get("detector") or it.get("name") or it.get("id") or "static_finding")
            mod = str(it.get("module") or "unknown")
            fn = str(it.get("function") or "unknown")
            job_id = f"STATIC-{source_tool}-{target_name}-{mod}-{fn}-{rule}"[:120]
            digest = hashlib.sha256(job_id.encode("utf-8")).hexdigest()[:12]
            cur = con.execute(
                """
                INSERT OR IGNORE INTO ipc_validation_queue (
                    job_id, property_id, target_protocol, target_module, target_function,
                    package_digest, checkpoint, primary_tool, primary_family,
                    witness_families_mask, non_vacuous_verified, status,
                    patched_control_executed, patched_control, evidence_tier,
                    net_delta_usd, bayes_confidence, verifier_signoff,
                    created_at_ms, updated_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 'PENDING', 0, 'NOT_RUN', 'E1', 0.0, 0.5, 0, ?, ?)
                """,
                (
                    job_id,
                    f"PROP_STATIC_{rule.upper().replace('-', '_')[:40]}",
                    target_name,
                    mod,
                    fn,
                    f"0x{digest}",
                    341905794,
                    source_tool,
                    "static",
                    now_ms,
                    now_ms,
                ),
            )
            inserted += cur.rowcount
        con.commit()
    except Exception:
        if con is not None:
            con.rollback()
        raise
    finally:
        if con is not None:
            con.close()
    return inserted


def map_rule_to_w_predicate(rule: str) -> str:
    rl = rule.lower()
    if "version_skew" in rl or "skew" in rl:
        return "W2_VERSION_SKEW"
    if "flash" in rl:
        return "W4_FLASH_LOAN_ARBITRAGE"
    if "oracle" in rl or "price" in rl or "stale" in rl:
        return "W6_ORACLE_MANIPULATION"
    if "cap" in rl or "auth" in rl or "access" in rl or "admin" in rl or "owner" in rl:
        return "W1_CAPABILITY_ACCESS"
    if "overflow" in rl or "precision" in rl or "round" in rl or "div" in rl:
        return "W3_ARITHMETIC_PRECISION"
    if "reentran" in rl:
        return "W5_REENTRANCY_HOT_POTATO"
    if "shared" in rl:
        return "W7_SHARED_OBJECT_CONTENTION"
    return "W8_STATIC_INVARIANT"


def write_static_kuzu_facts(
    target_name: str,
    skry_findings: list[dict[str, Any]],
    ms_res: dict[str, Any],
    skews: list[dict[str, Any]],
    facts_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Persist deduplicated structured static facts to JSONL."""
    from hashlib import sha256

    out_path = facts_path or STATIC_KUZU_FACTS_PATH
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    new_records: list[dict[str, Any]] = []
    for f in skry_findings:
        rule = str(f.get("rule") or "skry_finding")
        mod = str(f.get("module") or "unknown")
        fn = str(f.get("function") or "unknown")
        sev = str(f.get("severity") or "INFO").upper()
        # Keep the consumer prefix and bounded ID, but bind identity to the
        # exact function too; module/rule-only IDs silently replace siblings.
        identity = json.dumps([target_name, mod, fn, rule], ensure_ascii=False, separators=(",", ":"))
        identity_digest = sha256(identity.encode("utf-8")).hexdigest()[:24]
        prefix = f"PAT_SKRY_{target_name.upper()}_{mod.upper()}_{rule.upper().replace('-', '_')}"
        pid = f"{prefix[:95]}_{identity_digest}"
        new_records.append(
            {
                "ts": ts,
                "source_tool": "Skry",
                "target": f"{target_name}::{mod}",
                "module": mod,
                "function": fn,
                "protocol": target_name,
                "defect_class": f"SKRY_{rule.upper().replace('-', '_')}",
                "w_predicate": map_rule_to_w_predicate(rule),
                "pattern_id": pid,
                "category": f"STATIC_SKRY_{sev}",
                "title": f"{target_name}::{mod}::{fn} ({rule}/{sev})",
                "relation_hint": f"SKRY_RULE->{rule},SEVERITY->{sev}",
            }
        )
    for sk in skews:
        mod = str(sk.get("module") or "unknown")
        pid = f"PAT_SKEW_{target_name.upper()}_{mod.upper()}"[:120]
        new_records.append(
            {
                "ts": ts,
                "source_tool": "W2VersionSkew",
                "target": f"{target_name}::{mod}",
                "module": mod,
                "function": str(sk.get("function") or "module_upgrade"),
                "protocol": target_name,
                "defect_class": "W2_VERSION_SKEW",
                "w_predicate": "W2_VERSION_SKEW",
                "pattern_id": pid,
                "category": "STATIC_UPGRADE_SKEW",
                "title": f"{target_name}::{mod} (W2_VERSION_SKEW)",
                "relation_hint": "UPGRADES->V2,DIFFS->Bytecode",
            }
        )
    if (ms_res.get("graph_edges") or 0) > 0:
        pid = f"PAT_MSGRAPH_{target_name.upper()}"[:120]
        new_records.append(
            {
                "ts": ts,
                "source_tool": "MoveScanner",
                "target": f"{target_name}::graph",
                "module": "bytecode_graph",
                "function": "all",
                "protocol": target_name,
                "defect_class": "STATIC_BYTECODE_GRAPH",
                "w_predicate": "W8_STATIC_INVARIANT",
                "pattern_id": pid,
                "category": "STATIC_MOVESCANNER_GRAPH",
                "title": f"{target_name} MoveScanner graph (nodes={ms_res['graph_nodes']}, edges={ms_res['graph_edges']})",
                "relation_hint": f"NODES->{ms_res['graph_nodes']},EDGES->{ms_res['graph_edges']}",
            }
        )

    existing_by_id: dict[str, dict[str, Any]] = {}
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                pid = str(rec.get("pattern_id") or "")
                if pid:
                    existing_by_id[pid] = rec
            except Exception:
                continue

    for rec in new_records:
        existing_by_id[rec["pattern_id"]] = rec

    tmp = out_path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for rec in existing_by_id.values():
            fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
    tmp.replace(out_path)
    return list(existing_by_id.values())


def count_skry_edges(static_records: list[dict[str, Any]]) -> int:
    """Count Skry-sourced static graph facts in the persisted JSONL set."""
    return sum(1 for rec in static_records if rec.get("source_tool") == "Skry")


def _is_loopback_bolt_uri(uri: str) -> bool:
    """Allow auth-less Neo4j only on an exact local bolt endpoint."""
    try:
        parsed = urlsplit(uri)
        # Accessing port also rejects malformed endpoint ports.
        _ = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme.lower() == "bolt"
        and (parsed.hostname or "").lower() in {"127.0.0.1", "localhost"}
        and parsed.username is None
        and parsed.password is None
    )


def maybe_run_knowdit_neo4j(tdir: Path) -> str:
    neo_uri = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")
    auth_none = os.environ.get("NEO4J_AUTH_NONE") == "1"
    if auth_none and not _is_loopback_bolt_uri(neo_uri):
        return "REJECTED_NEO4J_AUTH_NONE_NON_LOOPBACK"
    knowdit_script = KNOWDIT_SCRIPT
    if not knowdit_script.exists():
        fallback_script = REPO_ROOT / "external_frameworks" / "knowdit" / "import_to_neo4j.py"
        if fallback_script.is_file():
            knowdit_script = fallback_script
        else:
            return "MISSING_SCRIPT"
    neo_user = os.environ.get("NEO4J_USER", "neo4j")
    neo_pass = os.environ.get("NEO4J_PASSWORD", "")
    if not auth_none and not neo_pass:
        return "SKIPPED_NO_NEO4J_PASSWORD"
    try:
        with socket.create_connection(("127.0.0.1", 7687), timeout=2.0):
            pass
    except Exception:
        return "SKIPPED_PORT_7687_UNREACHABLE"
    env = dict(os.environ)
    env["NEO4J_URI"] = neo_uri
    env["NEO4J_USER"] = neo_user
    cmd = [
        sys.executable,
        str(knowdit_script),
        "--project-name",
        tdir.name,
        "--neo4j-uri",
        neo_uri,
        "--neo4j-user",
        neo_user,
    ]
    if auth_none:
        env["NEO4J_AUTH_NONE"] = "1"
        for key in ("NEO4J_PASSWORD", "NEO4J_PASS", "SHADOW_NEO4J_PASSWORD", "SHADOW_NEO4J_PASS"):
            env.pop(key, None)
    else:
        env["NEO4J_PASSWORD"] = neo_pass
        cmd.extend(["--neo4j-pass", neo_pass])
    cmd.extend([
        "--output-dir",
        str(IR_WORK_DIR / tdir.name),
        str(tdir),
    ])
    r = run_safe(
        cmd,
        timeout=45,
        env=env,
        cwd=str(knowdit_script.parent),
    )
    return "OK" if r["rc"] == 0 else f"RC_{r['rc']}"


_LADYBUG_READBACK_WORKER = r"""
import json
import sys
from pathlib import Path

from edge_memory.ladybug_graph_engine import LadybugGraphEngine
from edge_memory.tree_sitter_move_ingest import ladybug_writer_lock

payload = json.loads(sys.stdin.read())
try:
    # The read-only probe takes the same short advisory lock as writers.  This
    # excludes a checkpoint transition without ever upgrading the probe to RW.
    with ladybug_writer_lock(Path(payload["ipc_root"]), timeout_secs=30.0) as acquired:
        if not acquired:
            raise RuntimeError("Ladybug readback lock could not be acquired")
        with LadybugGraphEngine(
            Path(payload["db_path"]),
            read_only=True,
            ensure_schema=False,
            buffer_pool_mb=1024,
            max_num_threads=1,
        ) as engine:
            target = str(payload["target"])
            targeted_queries = {
                "target_cpg_nodes": "MATCH (c:CpgNode {protocol: $target}) RETURN count(c)",
                "target_ast_of_function_edges": (
                    "MATCH (a:AstNode)-[r:AST_OF_FUNCTION]->(c:CpgNode {protocol: $target}) "
                    "RETURN count(r)"
                ),
                "target_cfg_of_function_edges": (
                    "MATCH (b:CfgBlock)-[r:CFG_OF_FUNCTION]->(c:CpgNode {protocol: $target}) "
                    "RETURN count(r)"
                ),
                "target_ast_child_edges": (
                    "MATCH (a:AstNode)-[r:AST_CHILD]->(b:AstNode)"
                    "-[:AST_OF_FUNCTION]->(c:CpgNode {protocol: $target}) RETURN count(r)"
                ),
            }
            counts = {}
            for key, query in targeted_queries.items():
                rows = engine._exec(query, {"target": target})
                counts[key] = int(rows[0][0]) if rows else 0
            global_queries = {
                "economic_nodes": "MATCH (n:EconomicNode) RETURN count(n)",
                "producer_to_propagator_edges": (
                    "MATCH ()-[r:PRODUCER_TO_PROPAGATOR]->() RETURN count(r)"
                ),
                "propagator_to_monetizer_edges": (
                    "MATCH ()-[r:PROPAGATOR_TO_MONETIZER]->() RETURN count(r)"
                ),
            }
            for key, query in global_queries.items():
                rows = engine._exec(query)
                counts[key] = int(rows[0][0]) if rows else 0
    print(json.dumps({
        "status": "EMBEDDED_SYNCED",
        "mode": "read_only_verified",
        "target": target,
        "counts": counts,
        "buffer_pool_mb": 1024,
        "writer_process_exited_before_open": True,
    }, sort_keys=True, separators=(",", ":")))
except Exception as exc:
    print(json.dumps({
        "status": "ERROR",
        "error_type": type(exc).__name__,
        "error": " ".join(str(exc).split())[:400],
    }, sort_keys=True, separators=(",", ":")), file=sys.stderr)
    raise SystemExit(2)
"""


def _bounded_env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def _worker_environment(env: dict[str, str] | None = None) -> dict[str, str]:
    resolved = dict(os.environ)
    if env:
        resolved.update(env)
    resolved.update({
        "PAGER": "cat",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
        "CI": "true",
    })
    pythonpath = [str(REPO_ROOT), "/srv/shadow/prod/repo", "/srv/shadow/prod/repo/src"]
    if resolved.get("PYTHONPATH"):
        pythonpath.append(str(resolved["PYTHONPATH"]))
    resolved["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(pythonpath))
    return resolved


def _kill_reaped_process_group(process: subprocess.Popen[str]) -> None:
    """Kill the worker's whole POSIX process group; always reap the leader."""
    if os.name == "nt":
        with suppress(ProcessLookupError):
            process.kill()
        return
    # start_new_session=True makes the child pid the process-group id.  Kill
    # even when the leader already exited: a grandchild may still hold pipes,
    # Ladybug FDs or the advisory lock open.
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


def _run_reaped_subprocess(
    cmd: list[str],
    *,
    timeout: float,
    input_text: str | None = None,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run a bounded worker and reap it on success, timeout or interruption."""
    process = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=_worker_environment(env),
        start_new_session=True,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0,
    )
    timed_out = False
    try:
        stdout, stderr = process.communicate(input=input_text, timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_reaped_process_group(process)
        stdout, stderr = process.communicate()
    except BaseException:
        _kill_reaped_process_group(process)
        process.communicate()
        raise
    cleaned_stderr = _bounded_skry_error(stderr or "", limit=len(stderr or ""))
    return {
        "rc": -1 if timed_out else process.returncode,
        "stdout": stdout or "",
        "stderr": cleaned_stderr,
        "err_tail": cleaned_stderr[-300:],
        "timed_out": timed_out,
        "pid": process.pid,
        "reaped": process.poll() is not None,
    }


def _worker_json_payload(process_result: dict[str, Any], operation: str) -> dict[str, Any]:
    if process_result.get("timed_out"):
        raise RuntimeError(f"{operation}_TIMEOUT_REAPED")
    if process_result.get("rc") != 0:
        detail = _bounded_skry_error(process_result.get("err_tail") or "NO_STDERR")
        raise RuntimeError(f"{operation}_RC_{process_result.get('rc')}:{detail}")
    for line in reversed((process_result.get("stdout") or "").splitlines()):
        try:
            payload = json.loads(line)
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            return payload
    raise RuntimeError(f"{operation}_INVALID_JSON")


def _source_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source_fh:
        for chunk in iter(lambda: source_fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _link_source_view(source: Path, view: Path) -> bool:
    """Link one real source into a batch view; return True for hardlink fallback."""
    try:
        view.symlink_to(source)
        return False
    except (NotImplementedError, OSError):
        # Windows developer/test hosts may not permit symlinks.  A hardlink
        # avoids copying and is paired with an explicit before/after digest.
        os.link(source, view)
        return True


def _run_ladybug_readback(database: Path, ipc_root: Path, target: str) -> dict[str, Any]:
    request = json.dumps({"db_path": str(database), "ipc_root": str(ipc_root), "target": target})
    with _LADYBUG_SUBPROCESS_LOCK:
        process_result = _run_reaped_subprocess(
            [sys.executable, "-c", _LADYBUG_READBACK_WORKER],
            input_text=request,
            timeout=_bounded_env_float("SHADOW_LADYBUG_READBACK_TIMEOUT_SEC", 45.0, 5.0, 120.0),
            cwd=str(REPO_ROOT),
        )
    result = _worker_json_payload(process_result, "LADYBUG_READBACK")
    if result.get("status") != "EMBEDDED_SYNCED" or result.get("mode") != "read_only_verified":
        raise RuntimeError("LADYBUG_READBACK_NOT_SYNCED")
    result["process_reaped"] = bool(process_result.get("reaped"))
    if not result["process_reaped"]:
        raise RuntimeError("LADYBUG_READBACK_PROCESS_NOT_REAPED")
    return result


_MOVE_GRAMMAR_ENV_VARS = (
    "SHADOW_TREE_SITTER_MOVE_SO",
    "SHADOW_TREE_SITTER_MOVE_LIB",
    "SHADOW_MOVE_TS_LIB",
)
_MOVE_GRAMMAR_CANDIDATES = (
    Path("/srv/shadow/prod/runtime/tree-sitter/move.so"),
    Path("/srv/shadow/upstream_frameworks/skry/third-party/sui/external-crates/move/tooling/tree-sitter/build/move.so"),
    Path("/opt/shadow/tools/skry/third-party/sui/external-crates/move/tooling/tree-sitter/build/move.so"),
    Path("/opt/shadow/shared/grammars/move.so"),
    Path("/usr/local/lib/tree-sitter-move.so"),
)


def _resolve_move_grammar_path() -> Path | None:
    """Return the explicit or first existing real Move grammar candidate.

    The parser still performs its own ELF/ABI/load validation.  This resolver
    only closes the deployment-path gap; an explicitly configured missing
    path remains authoritative and fails honestly in the parser.
    """
    for name in _MOVE_GRAMMAR_ENV_VARS:
        configured = os.environ.get(name, "").strip()
        if configured:
            return Path(configured).expanduser()
    for candidate in (
        *_MOVE_GRAMMAR_CANDIDATES,
        REPO_ROOT / ".tree_sitter_cache" / "move.so",
        REPO_ROOT / "build" / "tree-sitter-move" / "move.so",
        REPO_ROOT / "build" / "tree-sitter-move" / "move.dll",
    ):
        if candidate.is_file():
            return candidate
    return None


def _run_ladybug_ingest_isolated(
    source_root: Path,
    database: Path,
    *,
    ipc_root: Path,
    target: str,
    max_files: int | None,
    batch_size: int | None = None,
    grammar_path: Path | str | None = None,
) -> dict[str, Any]:
    """Ingest every selected source in short-lived writer processes.

    A batch view preserves each source's relative path (and therefore stable
    AST IDs).  Every batch releases both the native DB handle and flock before
    the next one, giving the economic writer and other readers a real lock gap.
    """
    root = source_root.resolve()
    database = database.resolve()
    ipc_root = ipc_root.resolve()
    all_files = sorted(root.rglob("*.move"))
    selected = all_files if max_files is None else all_files[:max(0, int(max_files))]
    if not selected:
        return {
            "status": "NO_MOVE_SOURCES",
            "target": target,
            "source_root": str(root),
            "db_path": str(database),
            "stats": {"files_seen": 0, "files_total": len(all_files), "files_deferred": len(all_files)},
            "syntax_only_no_fabricated_semantics": True,
        }
    resolved_batch_size = batch_size or _bounded_env_int("SHADOW_LADYBUG_INGEST_BATCH_SIZE", 4, 1, 32)
    resolved_batch_size = max(1, min(32, int(resolved_batch_size)))
    ingest_timeout = _bounded_env_float("SHADOW_LADYBUG_INGEST_TIMEOUT_SEC", 120.0, 10.0, 900.0)
    batch_payloads: list[dict[str, Any]] = []
    writer_reaped = 0
    for offset in range(0, len(selected), resolved_batch_size):
        batch = selected[offset:offset + resolved_batch_size]
        with tempfile.TemporaryDirectory(prefix="shadow_ladybug_batch_") as temporary:
            view_root = Path(temporary)
            hardlink_digests: dict[Path, str] = {}
            for source in batch:
                relative = source.relative_to(root)
                view = view_root / relative
                view.parent.mkdir(parents=True, exist_ok=True)
                if _link_source_view(source, view):
                    hardlink_digests[source] = _source_digest(source)
            command = [
                sys.executable,
                "-m",
                "edge_memory.tree_sitter_move_ingest",
                "--source-root",
                str(view_root),
                "--db-path",
                str(database),
                "--ipc-root",
                str(ipc_root),
                "--target",
                target,
                "--source-tool",
                "TreeSitterMove",
                "--require-tree-sitter",
            ]
            if grammar_path is not None:
                command.extend(["--grammar", str(grammar_path)])
            with _LADYBUG_SUBPROCESS_LOCK:
                process_result = _run_reaped_subprocess(
                    command,
                    timeout=ingest_timeout,
                    cwd=str(REPO_ROOT),
                )
            payload = _worker_json_payload(process_result, "LADYBUG_INGEST")
            for source, before_digest in hardlink_digests.items():
                if _source_digest(source) != before_digest:
                    raise RuntimeError(f"LADYBUG_SOURCE_CHANGED:{source.name}")
        if payload.get("status") != "OK_TREE_SITTER":
            raise RuntimeError(f"LADYBUG_INGEST_STATUS:{payload.get('status') or 'MISSING'}")
        if not process_result.get("reaped"):
            raise RuntimeError("LADYBUG_WRITER_PROCESS_NOT_REAPED")
        writer_reaped += 1
        batch_payloads.append(payload)
        if offset + resolved_batch_size < len(selected):
            # ladybug_writer_lock retries at 100 ms.  Leave a slightly larger
            # cooperative gap so another writer can acquire between batches.
            time.sleep(_LADYBUG_BATCH_YIELD_SECONDS)

    stat_keys = set().union(*(set(payload.get("stats") or {}) for payload in batch_payloads))
    stats = {
        key: sum(int((payload.get("stats") or {}).get(key) or 0) for payload in batch_payloads)
        for key in stat_keys
    }
    stats.update({
        "files_seen": len(selected),
        "files_total": len(all_files),
        "files_deferred": len(all_files) - len(selected),
    })
    reader = _run_ladybug_readback(database, ipc_root, target)
    counts = reader.get("counts") or {}
    expected_edges = {
        "target_cpg_nodes": "functions_merged",
        "target_ast_of_function_edges": "functions_merged",
        "target_cfg_of_function_edges": "functions_merged",
        "target_ast_child_edges": "ast_child_edges_merged",
    }
    for count_key, stat_key in expected_edges.items():
        if int(stats.get(stat_key) or 0) > 0 and int(counts.get(count_key) or 0) <= 0:
            raise RuntimeError(f"LADYBUG_READBACK_MISSING:{count_key}")
    first = batch_payloads[0]
    return {
        "status": "OK_TREE_SITTER",
        "backend": first.get("backend"),
        "parser": first.get("parser"),
        "target": target,
        "source_root": str(root),
        "db_path": str(database),
        "stats": stats,
        "batch_count": len(batch_payloads),
        "batch_size": resolved_batch_size,
        "writer_processes_reaped": writer_reaped,
        "reader_verification": reader,
        "cpg_store_status": reader["status"],
        "written_at": batch_payloads[-1].get("written_at"),
        "syntax_only_no_fabricated_semantics": True,
        "grounded_evidence_path": None,
    }


@contextmanager
def _ladybug_ingest_isolation(enabled: bool):
    token = _LADYBUG_INGEST_ISOLATED.set(bool(enabled))
    try:
        yield
    finally:
        _LADYBUG_INGEST_ISOLATED.reset(token)


def run_tree_sitter_ingest_cycle(tdir: Path) -> dict[str, Any]:
    """Ingest every available source representation for this target into Ladybug."""
    grammar_path = _resolve_move_grammar_path()
    source_roots = [
        ("sources", tdir / "sources"),
        ("revela_decompiled", IPC_REVELA_DIR / tdir.name),
        ("disassembled_source", IPC_DISASM_SOURCE_DIR / tdir.name),
    ]
    database = Path(
        os.environ.get("SHADOW_LADYBUG_CPG_DB_PATH")
        or os.environ.get("SHADOW_LADYBUG_DB_PATH")
        or "/srv/shadow/prod/data/memory/ladybug_cpg_v27.lbug"
    )
    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    configured_max_files = os.environ.get("SHADOW_TREE_SITTER_INGEST_MAX_FILES")
    max_files = int(configured_max_files) if configured_max_files else None
    # Lock only each short write batch. Decompilation, parsing and sleep intervals
    # never retain an RW Ladybug handle or the process lock.
    for label, root in source_roots:
        if not root.is_dir() or not any(root.rglob("*.move")):
            continue
        try:
            if _LADYBUG_INGEST_ISOLATED.get():
                result = _run_ladybug_ingest_isolated(
                    root,
                    database,
                    ipc_root=STATUS_PATH.parent,
                    target=tdir.name,
                    max_files=max_files,
                    grammar_path=grammar_path,
                )
            else:
                # Backwards-compatible embedded adapter for direct callers.
                # The daemon's parallel entrypoint always selects the isolated
                # branch above; no native DB handle is retained in its process.
                from edge_memory.tree_sitter_move_ingest import ingest_move_sources

                ingest_kwargs = {
                    "ipc_root": STATUS_PATH.parent,
                    "target": tdir.name,
                    "max_files": max_files,
                    "source_tool": "TreeSitterMove",
                    "require_tree_sitter": True,
                }
                if grammar_path is not None:
                    ingest_kwargs["grammar_path"] = grammar_path
                result = ingest_move_sources(root, database, **ingest_kwargs)
            result["source_label"] = label
            results.append(result)
            gc.collect()
        except Exception as exc:
            errors.append({
                "source_label": label,
                "error": f"{type(exc).__name__}:{' '.join(str(exc).split())[:240]}",
            })
    if not results and not errors:
        return {"status": "SKIPPED_NO_MOVE_SOURCES", "results": [], "errors": []}
    unexpected_results = [result for result in results if result.get("status") != "OK_TREE_SITTER"]
    reader_verified = not errors and not unexpected_results and bool(results) and all(
        result.get("cpg_store_status") == "EMBEDDED_SYNCED" for result in results
    )
    return {
        "status": "ERROR" if errors or unexpected_results else "OK",
        "cpg_store_status": "EMBEDDED_SYNCED" if reader_verified else ("ERROR" if errors else "NOT_PROBED"),
        "results": results,
        "errors": errors,
        "db_path": str(database),
        "grammar_path": str(grammar_path) if grammar_path is not None else None,
        "files_ingested": sum(int(result.get("stats", {}).get("files_ingested") or 0) for result in results),
        "ast_nodes_merged": sum(int(result.get("stats", {}).get("ast_nodes_merged") or 0) for result in results),
        "ast_child_edges_merged": sum(int(result.get("stats", {}).get("ast_child_edges_merged") or 0) for result in results),
        "unexpected_results": unexpected_results,
        "syntax_only_no_fabricated_semantics": True,
    }


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    temporary.replace(path)


def emit_json_event(
    event: str,
    status: str,
    *,
    heartbeat_path: Path | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """Write one clean heartbeat JSON object and emit one JSONL cycle event."""
    payload = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "node": "vm2-azure_heavy_verifier",
        "pid": os.getpid(),
        "event": str(event),
        "status": str(status),
        **fields,
    }
    _atomic_write_json(heartbeat_path or HEARTBEAT_PATH, payload)
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
    return payload


def _static_worker_count() -> int:
    """Return a small, valid worker bound for static target processing."""
    try:
        configured = int(os.environ.get("SHADOW_STATIC_WORKERS", "4"))
    except (TypeError, ValueError):
        configured = 4
    return max(1, min(32, configured))


def _fail_closed_movescanner_limitations(ms_res: dict[str, Any]) -> list[str]:
    """Return proven limitations only when every unsupported module has evidence.

    Native V7 support and partial native CFG/IR support remain unproven.  They
    do not invalidate otherwise functional AST/CPG/Skry output when Sui wrote a
    real disassembly for every unsupported module and native detector coverage
    of the supported modules is complete.  Invalid bytecode, missing fallback
    files, or incomplete native detector coverage stay DEGRADED.
    """
    status = str(ms_res.get("status") or "")
    if not status.startswith("UNSUPPORTED_BYTECODE_V"):
        return []
    bytecode = ms_res.get("bytecode") or {}
    unsupported = bytecode.get("unsupported") or []
    fallback = ms_res.get("fallback") or {}
    if bytecode.get("invalid") or not unsupported:
        return []
    if fallback.get("status") != "OK" or int(fallback.get("files") or 0) != len(unsupported):
        return []
    limitations = ["MOVESCANNER_NATIVE_V7_UNPROVEN_SUI_DISASSEMBLY_COMPLETE"]
    native_total_raw = ms_res.get("native_modules_total")
    native_total = int(native_total_raw or 0)
    native_status = str(ms_res.get("native_status") or "")
    if native_status not in {
        "OK",
        "NOT_RUN_UNSUPPORTED_BYTECODE_V7",
        "NOT_RUN_NO_SUPPORTED_BYTECODE",
        "",
    }:
        batch_detector_complete = (
            native_status == "IR_ERROR"
            and native_total_raw is None
            and ms_res.get("native_batch_failure") is None
            and ms_res.get("detector_rc") == 0
            and ms_res.get("graph_valid") is True
            and ms_res.get("findings_count") is not None
        )
        if native_total > 0:
            detector_ok = int(ms_res.get("native_detector_modules_ok") or 0)
            if detector_ok != native_total:
                return []
        elif not batch_detector_complete:
            return []
        limitations.append("MOVESCANNER_NATIVE_CFG_IR_PARTIAL_DETECTOR_COMPLETE")
    return limitations


def process_target(tdir: Path) -> dict[str, Any]:
    """Run all static tools for one target; only Ladybug is file-locked."""
    dec = decompile_target_mvs(tdir)
    skews = compute_w2_version_skew(tdir, dec.pop("fns_by_mod", {}))
    skry_res = run_skry_target(tdir)
    tree_sitter_res = run_tree_sitter_ingest_cycle(tdir)
    ms_res = run_movescanner_6ir(tdir)
    enqueued = {"Skry": 0, "MoveScanner": 0, "W2VersionSkew": 0}
    enqueue_errors: list[dict[str, str]] = []
    with _STATIC_IO_LOCK:
        for source_tool, items in (
            ("Skry", skry_res.get("findings", [])),
            ("MoveScanner", ms_res.get("findings", [])),
            ("W2VersionSkew", skews),
        ):
            try:
                enqueued[source_tool] = enqueue_high_findings(tdir.name, items, source_tool)
            except Exception as exc:
                # Earlier calls have already committed.  Preserve their counts,
                # expose this failure and still emit the remaining target
                # diagnostics instead of aborting the whole parallel batch.
                enqueue_errors.append({
                    "source_tool": source_tool,
                    "error_type": type(exc).__name__,
                    "error": _bounded_skry_error(" ".join(str(exc).split())[:300]),
                })
        static_facts = write_static_kuzu_facts(tdir.name, skry_res.get("findings", []), ms_res, skews)
    enq_skry = enqueued["Skry"]
    enq_ms = enqueued["MoveScanner"]
    enq_skew = enqueued["W2VersionSkew"]
    enq_total = enq_skry + enq_ms + enq_skew
    skry_edges_count = count_skry_edges(static_facts)
    knowdit_st = maybe_run_knowdit_neo4j(tdir)
    inventory = _SKRY_RULE_INVENTORY
    skry_status = str(skry_res.get("status") or ("OK" if skry_res.get("rc") in (0, 1) else "ERROR"))
    skry_gate_status = inventory.get("gate_status") or "OK"
    if skry_gate_status == "OK":
        skry_gate_status = skry_status
    ms_status = str(ms_res.get("status") or ("OK" if ms_res.get("detector_rc") == 0 else "ERROR"))
    ms_findings_count = (
        ms_res["findings_count"]
        if "findings_count" in ms_res
        else len(ms_res.get("findings") or [])
    )
    limitations: list[str] = []
    revela_v7 = dec.get("revela_v7_capability") or {}
    if revela_v7.get("status") == "NOT_V7_CAPABLE" and int(dec.get("disasm_v7") or 0) > 0:
        limitations.append("REVELA_NATIVE_V7_UNKNOWN_VERSION_SUI_DISASSEMBLY_COMPLETE")
    if int(dec.get("revela_enum_unsupported") or 0) > 0:
        limitations.append(f"REVELA_ENUM_MODULES_SUI_DISASSEMBLY_COMPLETE:{int(dec['revela_enum_unsupported'])}")
    limitations.extend(_fail_closed_movescanner_limitations(ms_res))
    if knowdit_st == "SKIPPED_NO_NEO4J_PASSWORD":
        limitations.append("KNOWDIT_SKIPPED_NO_NEO4J_PASSWORD")
    cycle_status = "OK_WITH_LIMITATIONS" if limitations else "OK"
    if enqueue_errors:
        cycle_status = "ERROR"
    elif (
        skry_gate_status != "OK"
        or tree_sitter_res.get("status") not in {"OK", "SKIPPED_NO_MOVE_SOURCES"}
        or (
            ms_status not in {"OK", "SKIPPED_NO_BYTECODE"}
            and not _fail_closed_movescanner_limitations(ms_res)
        )
    ):
        cycle_status = "DEGRADED"
    return {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "node": "vm2-azure_heavy_verifier",
        "version": "v26.0",
        "cycle": 0,
        "target": tdir.name,
        "status": cycle_status,
        "functional": cycle_status in {"OK", "OK_WITH_LIMITATIONS"},
        "limitations": limitations,
        "decompile": dec,
        "revela_ok": dec["revela_ok"],
        "disasm_v7": dec["disasm_v7"],
        "tree_sitter_ingest": tree_sitter_res,
        "w2_version_skew_count": len(skews),
        "skry_findings": len(skry_res.get("findings", [])),
        "skry": {
            "rc": skry_res["rc"],
            "status": skry_status,
            "outcome": skry_res.get("outcome"),
            "gate_status": skry_gate_status,
            "rule_count": inventory.get("rule_count", 0),
            "rules_status": inventory.get("rules_status", "UNKNOWN"),
            "list_rules_rc": inventory.get("list_rules_rc", -2),
            "rules_error": inventory.get("rules_error", ""),
            "findings_count": len(skry_res.get("findings", [])),
            "enqueued_high": enq_skry,
            "scanned_dirs": skry_res.get("scanned_dirs", []),
            "err_tail": _bounded_skry_error(skry_res.get("err_tail")),
            "error": _bounded_skry_error(skry_res.get("error")),
            "runs": skry_res.get("runs", []),
            "suppressed_rules": skry_res.get("suppressed_rules", []),
            "skip_tests": skry_res.get("skip_tests"),
            "execution_mode": skry_res.get("execution_mode"),
            "no_llm": skry_res.get("no_llm"),
        },
        "move_scanner": {
            "status": ms_status,
            "mode": ms_res.get("mode"),
            "output_dir": ms_res.get("output_dir"),
            "retention": ms_res.get("retention"),
            "native_status": ms_res.get("native_status"),
            "detector_rc": ms_res["detector_rc"],
            "detector_attempted": ms_res.get("detector_attempted"),
            "detector_status": ms_res.get("detector_status"),
            "v7_capability": ms_res.get("v7_capability"),
            "findings_count": ms_findings_count,
            "enqueued_high": enq_ms,
            "graph_nodes": ms_res.get("graph_nodes", 0),
            "graph_edges": ms_res.get("graph_edges", 0),
            "irs": ms_res["irs"],
            "fallback": ms_res.get("fallback"),
            "bytecode": ms_res.get("bytecode"),
            "technical_error": ms_res.get("technical_error"),
            "error": _bounded_skry_error(ms_res.get("error")),
        },
        "enqueued_skew": enq_skew,
        "enqueued_total": enq_total,
        "enqueue_status": "ERROR" if enqueue_errors else "OK",
        "enqueue_errors": enqueue_errors,
        "static_kuzu_facts_count": len(static_facts),
        "skry_edges_count": skry_edges_count,
        "arrow_writer": "delegated_to_shadow_multi_graph_feedback_daemon",
        "knowdit_neo4j": knowdit_st,
        "_skews": skews,
    }


def _process_target_with_ladybug_isolation(tdir: Path, enabled: bool) -> dict[str, Any]:
    with _ladybug_ingest_isolation(enabled):
        return process_target(tdir)


def run_parallel_targets(
    targets: list[Path],
    max_workers: int | None = None,
    *,
    isolate_ladybug: bool = False,
) -> list[dict[str, Any]]:
    """Process targets concurrently; production opts into isolated Ladybug workers."""
    ordered_targets = list(targets)
    if not ordered_targets:
        return []
    workers = _static_worker_count() if max_workers is None else max(1, min(32, int(max_workers)))
    results: list[dict[str, Any] | None] = [None] * len(ordered_targets)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_process_target_with_ladybug_isolation, tdir, isolate_ladybug): index
            for index, tdir in enumerate(ordered_targets)
        }
        for future in as_completed(futures):
            results[futures[future]] = future.result()
    return [result for result in results if result is not None]


def _main_impl() -> None:
    once = "--once" in sys.argv
    targets = sorted([d for d in TARGETS_DIR.iterdir() if d.is_dir()]) if TARGETS_DIR.exists() else []
    idx = 0
    total_skews: list[dict[str, Any]] = []
    skry_inventory = load_skry_rule_inventory()
    global _SKRY_RULE_INVENTORY
    _SKRY_RULE_INVENTORY = skry_inventory
    skry_rule_count = skry_inventory["rule_count"]
    emit_json_event("heartbeat", "STARTING", cycle=0, targets=len(targets))

    while True:
        if not targets:
            emit_json_event("heartbeat", "WAITING_FOR_TARGETS", cycle=idx)
            if once:
                break
            time.sleep(30)
            continue

        # Revela/disassembly, Skry and MoveScanner run concurrently across
        # targets.  Only the short Ladybug portion takes the writer lock.
        batch = run_parallel_targets(targets, isolate_ladybug=True)
        for offset, res in enumerate(batch):
            idx += 1
            tdir = targets[offset]
            skews = res.pop("_skews", [])
            total_skews = (skews + total_skews)[:200]
            res["cycle"] = idx
            dec = res["decompile"]
            tree_sitter_res = res["tree_sitter_ingest"]
            ms_res = res["move_scanner"]
            tmp = STATUS_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(res, indent=2), encoding="utf-8")
            tmp.replace(STATUS_PATH)

            tmp_s = SKEW_REPORT_PATH.with_suffix(".tmp")
            tmp_s.write_text(
                json.dumps({"ts": res["ts"], "count": len(total_skews), "skews": total_skews}, indent=2),
                encoding="utf-8",
            )
            tmp_s.replace(SKEW_REPORT_PATH)

            tmp_g = GATE_STATUS_PATH.with_suffix(".tmp")
            tmp_g.write_text(
                json.dumps(
                    {
                        "ts": res["ts"],
                        "last_target": tdir.name,
                        "skry_rule_count": skry_rule_count,
                        "skry_rules_status": skry_inventory["rules_status"],
                        "skry_list_rules_rc": skry_inventory["list_rules_rc"],
                        "skry_rules_error": skry_inventory["rules_error"],
                        "skry_status": res["skry"]["gate_status"],
                        "skry_outcome": res["skry"].get("outcome"),
                        "status": res["status"],
                        "functional": res["functional"],
                        "limitations": res["limitations"],
                        "skry_findings": res["skry_findings"],
                        "skry_edges_count": res["skry_edges_count"],
                        "skry_execution_mode": res["skry"].get("execution_mode"),
                        "skry_no_llm": res["skry"].get("no_llm"),
                        "skry_err_tail": res["skry"]["err_tail"],
                        "movescanner_findings": res["move_scanner"]["findings_count"],
                        "movescanner_status": res["move_scanner"]["status"],
                        "movescanner_mode": res["move_scanner"]["mode"],
                        "movescanner_v7_status": (res["move_scanner"].get("v7_capability") or {}).get("status"),
                        "movescanner_error": res["move_scanner"]["error"],
                        "movescanner_fallback": res["move_scanner"].get("fallback"),
                        "movescanner_output_dir": res["move_scanner"].get("output_dir"),
                        "movescanner_retention": res["move_scanner"].get("retention"),
                        "movescanner_irs_ok": sum(1 for v in ms_res["irs"].values() if v.get("rc") == 0),
                        "enqueued_total": res["enqueued_total"],
                        "enqueue_status": res["enqueue_status"],
                        "enqueue_errors": res["enqueue_errors"],
                        "revela_ok": dec["revela_ok"],
                        "revela_v7_status": (dec.get("revela_v7_capability") or {}).get("status"),
                        "disasm_v7": dec["disasm_v7"],
                        "tree_sitter_status": tree_sitter_res["status"],
                        "knowdit_neo4j": res["knowdit_neo4j"],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            tmp_g.replace(GATE_STATUS_PATH)

            emit_json_event(
                "cycle",
                res["status"],
                cycle=idx,
                target=tdir.name,
                rev=dec["revela_ok"],
                dis=dec["disasm_v7"],
                tree_sitter=tree_sitter_res["status"],
                skry_f=res["skry_findings"],
                skry_edges=res["skry_edges_count"],
                skry_rules=skry_rule_count,
                skry_rules_status=skry_inventory["rules_status"],
                skry_list_rc=skry_inventory["list_rules_rc"],
                skry_execution_mode=res["skry"].get("execution_mode"),
                skry_no_llm=(res["skry"].get("no_llm") or {}).get("verified"),
                skry_native_rules=(res["skry"].get("no_llm") or {}).get("selected_rule_count"),
                limitations=res["limitations"],
                skry_err=skry_inventory["rules_error"] or res["skry"]["err_tail"],
                ms_f=res["move_scanner"]["findings_count"],
                ms_status=res["move_scanner"]["status"],
                ms_mode=res["move_scanner"]["mode"],
                ms_error=res["move_scanner"]["error"],
                enq=res["enqueued_total"],
                enqueue_status=res["enqueue_status"],
                enqueue_errors=len(res["enqueue_errors"]),
                knowdit=res["knowdit_neo4j"],
            )

        if once:
            break
        time.sleep(20)

def main() -> None:
    try:
        _main_impl()
    except Exception as exc:
        emit_json_event(
            "cycle",
            "ERROR",
            error_type=type(exc).__name__,
            error=_bounded_skry_error(" ".join(str(exc).split())[:300]),
        )
        raise


if __name__ == "__main__":
    main()
