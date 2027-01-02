#!/usr/bin/env python3
"""Bounded Sui Move bytecode-v7 disassembly -> IR -> reader pipeline.

The only bytecode parser used here is the installed 'sui move disassemble'
binary. Revela/MoveScanner are deliberately not fallback parsers: the former
currently rejects real v7 input with UNKNOWN_VERSION and the latter can return
an empty graph. A module is accepted only when its binary header and the
normalised disassembly both identify bytecode v7.

Pipeline and fail-closed contract:

    .mv bytes -> sui move disassemble -> parse_disassembly -> ir/*.json
              -> ir_index.json -> resolve()/verify() -> next_decision

No partial index is published when any module fails. Unsupported versions,
malformed input, tool failures, stale artifacts, and unknown reader targets
never become an empty/successful IR.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

MAGIC = b"\xa1\x1c\xeb\x0b"
SUPPORTED_BYTECODE_VERSION = 7
SCHEMA_VERSION = 1
IR_KIND = "shadow.v7_source_binding.ir"
INDEX_KIND = "shadow.v7_source_binding.index"
SUI = os.environ.get("SUI_BIN", "/usr/local/bin/sui")

# These are deliberately finite. They bound a single reader invocation, not
# the size of a package stored elsewhere on VM2.
MAX_MODULES = 512
MAX_MODULE_BYTES = 32 * 1024 * 1024
MAX_DISASSEMBLY_BYTES = 64 * 1024 * 1024
MAX_TOOL_STDERR_BYTES = 1024 * 1024
MAX_JSON_BYTES = 96 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 120
MAX_TIMEOUT_SECONDS = 300

_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
_ADDRESS = r"(?:0x)?[0-9a-fA-F]+"
RE_HEADER = re.compile(r"^//\s*Move bytecode v(?P<version>\d+)\s*$")
RE_MODULE = re.compile(
    rf"^module\s+(?P<address>{_ADDRESS})\.(?P<name>{_NAME})\s*\{{\s*$"
)
RE_USE = re.compile(
    rf"^use\s+(?P<address>{_ADDRESS})::(?P<module>{_NAME})"
    rf"(?:\s+as\s+(?P<alias>[A-Za-z0-9_]+))?\s*;\s*$"
)
RE_STRUCT = re.compile(rf"^(?P<kind>struct|enum)\s+(?P<name>{_NAME})\b")
RE_LOCAL = re.compile(rf"^L(?P<slot>\d+):\s*(?P<name>{_NAME}):\s*(?P<type>.+?)\s*$")
RE_BLOCK = re.compile(r"^B(?P<number>\d+):\s*$")
RE_CONSTANT = re.compile(r"^(?P<index>\d+)\s*=>\s*(?P<type>[^:]+):\s*(?P<value>.+?)\s*$")
RE_JUMP_HEADER = re.compile(r"^\[(?P<index>\d+)\]:\s*variant_switch\s+(?P<type>.+?)\s*\{\s*$")
RE_JUMP_VARIANT = re.compile(r"^(?P<variant>[A-Za-z_][A-Za-z0-9_]*)\s*=>\s*jump\s+(?P<offset>\d+)\s*$")
RE_INSTR = re.compile(r"^\s*(?P<offset>\d+):\s*(?P<text>.+?)\s*$")
RE_CALL = re.compile(
    rf"\bCall(?:Generic)?\s+(?:(?P<address>{_ADDRESS})::)?"
    rf"(?P<module>{_NAME})::(?P<function>{_NAME})"
)
RE_FUNC = re.compile(
    rf"^(?P<prefix>(?:(?:public(?:\(friend\))?|entry|native|friend)\s+)*)"
    rf"(?P<name>{_NAME})\s*(?P<tparams><[^>]*>)?\s*"
    rf"\((?P<params>.*)\)\s*(?::\s*(?P<ret>.*?))?\s*"
    rf"(?P<end>[{{;])\s*$"
)
_OPCODE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*")
RE_CANONICAL_ADDRESS = re.compile(r"0x(?:0|[1-9a-f][0-9a-f]*)")

# Scratch directories for tool invocations live under this private root when
# configured; published artifacts stay inside SHADOW_IR_OUT_ROOT when it is set.
SHADOW_IPC_ROOT_ENV = "SHADOW_IPC_ROOT"
SHADOW_IR_OUT_ROOT_ENV = "SHADOW_IR_OUT_ROOT"


class BindingError(ValueError):
    """An expected, machine-readable rejection of input or an artifact."""

    def __init__(self, code: str, message: str, next_decision: str = "REJECT_INPUT"):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_decision = next_decision

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": "error",
            "error_code": self.code,
            "message": self.message,
            "next_decision": self.next_decision,
        }


def _fail(code: str, message: str, next_decision: str = "REJECT_INPUT") -> None:
    raise BindingError(code, message, next_decision)


def _bounded_text(value: str, limit: int = 600) -> str:
    value = value.replace("\x00", "\\0")
    return value if len(value) <= limit else value[:limit] + "..."


def _canonical_address(
    value: Any, field: str = "address", code: str = "INVALID_ADDRESS",
    next_decision: str = "REJECT_INPUT",
) -> str:
    """Normalise a Sui address to one identity: 0x-prefixed, lowercase, and
    free of leading zeros, so 0x2, 0x02, 2, and 0X-free spellings of the same
    address compare by identity instead of by spelling."""
    if not isinstance(value, str) or not re.fullmatch(_ADDRESS, value.strip()):
        _fail(code, f"invalid {field}: {value!r}", next_decision)
    text = value.strip()
    digits = text[2:] if text.startswith("0x") else text
    digits = digits.lower().lstrip("0")
    return "0x" + (digits or "0")


def _validated_out_dir(out_dir: Any) -> Path:
    """Resolve out_dir and confine it to the allowed root before mutation.

    Every write path calls this first: no directory is created, invalidated,
    or cleaned before out_dir itself has been validated.
    """
    if isinstance(out_dir, str):
        if not out_dir.strip():
            _fail("INVALID_OUT_DIR", "out_dir must be a non-empty path string")
        candidate = Path(out_dir)
    elif isinstance(out_dir, os.PathLike):
        if not str(out_dir).strip():
            _fail("INVALID_OUT_DIR", "out_dir must be a non-empty path")
        candidate = Path(out_dir)
    else:
        _fail("INVALID_OUT_DIR", "out_dir must be a path string or Path object")
    if ".." in candidate.parts:
        _fail("UNSAFE_OUT_DIR", "out_dir must not contain '..'")
    try:
        resolved = candidate.resolve()
    except OSError as exc:
        _fail("INVALID_OUT_DIR", f"cannot resolve out_dir: {_bounded_text(str(exc))}")
    if resolved.parent == resolved:
        _fail("UNSAFE_OUT_DIR", "out_dir must not be a filesystem root")
    allowed = os.environ.get(SHADOW_IR_OUT_ROOT_ENV)
    if allowed:
        try:
            allowed_root = Path(allowed).resolve()
        except OSError as exc:
            _fail("INVALID_OUT_DIR",
                  f"cannot resolve {SHADOW_IR_OUT_ROOT_ENV}: {_bounded_text(str(exc))}")
        if resolved != allowed_root and not resolved.is_relative_to(allowed_root):
            _fail("UNSAFE_OUT_DIR",
                  f"out_dir {resolved} is outside the allowed root {allowed_root}")
    return resolved


def _is_symlink(path: Path) -> bool:
    """Symlink probe; a module-level hook so tests can simulate links."""
    return os.path.islink(os.fspath(path))


def _is_reparse_point(path: Path) -> bool:
    """Detect Windows reparse points such as junctions, not just symlinks."""
    try:
        info = os.stat(os.fspath(path), follow_symlinks=False)
    except OSError:
        return False
    return bool(getattr(info, "st_reparse_tag", 0))


def _managed_path(root: Path, relative: str | Path) -> Path:
    """Prove a managed artifact cannot escape the validated output root.

    Every managed write, cleanup unlink and artifact read passes this gate:
    relative plain components only, no symlink/reparse-point component, and
    a final realpath containment check as defense in depth.
    """
    relative_path = Path(relative)
    parts = relative_path.parts
    if relative_path.is_absolute() or not parts:
        _fail("UNSAFE_OUTPUT_PATH",
              f"managed output path must be relative and non-empty: {relative!r}",
              "REJECT_ARTIFACT")
    for part in parts:
        if part in ("", ".", "..") or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part):
            _fail("UNSAFE_OUTPUT_PATH",
                  f"unsafe managed output path component: {part!r}", "REJECT_ARTIFACT")
    walked = root
    for part in parts:
        walked = walked / part
        if _is_symlink(walked) or _is_reparse_point(walked):
            _fail("UNSAFE_OUTPUT_SYMLINK",
                  f"managed output path component is a symlink/reparse point: {walked}",
                  "REJECT_ARTIFACT")
    target = root.joinpath(*parts)
    resolved = Path(os.path.realpath(target))
    if resolved != root and root not in resolved.parents:
        _fail("UNSAFE_OUTPUT_ESCAPE",
              f"managed output path resolves outside the output root: {target} -> {resolved}",
              "REJECT_ARTIFACT")
    return target


def _private_temp_dir(prefix: str) -> str:
    """Create a private 0700 scratch directory under SHADOW_IPC_ROOT."""
    base = os.environ.get(SHADOW_IPC_ROOT_ENV)
    if base:
        root = Path(base)
        if not root.is_dir():
            _fail("IPC_ROOT_UNAVAILABLE",
                  f"{SHADOW_IPC_ROOT_ENV} is not a directory: {base}")
        path = tempfile.mkdtemp(prefix=prefix, dir=str(root))
    else:
        path = tempfile.mkdtemp(prefix=prefix)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass  # Windows: mkdtemp is private through the user profile ACL
    return path


def _read_limited(path: Path, limit: int, code: str) -> bytes:
    candidate = Path(path)
    if ".." in candidate.parts:
        _fail(code, "Path traversal blocked in input path")
    if candidate.is_symlink():
        _fail(code, "input path must not be a symlink")
    try:
        path = candidate.resolve(strict=True)
    except OSError as exc:
        _fail(code, f"cannot resolve input path: {_bounded_text(str(exc))}")
    if not path.is_file():
        _fail(code, "input path is not a regular file")
    try:
        size = path.stat().st_size
        if size > limit:
            _fail(code, f"{path.name} exceeds the {limit}-byte bound")
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
    except BindingError:
        raise
    except OSError as exc:
        _fail(code, f"cannot read {path}: {_bounded_text(str(exc))}")
    if len(data) > limit:
        _fail(code, f"{path.name} exceeds the {limit}-byte bound")
    return data


def module_version(raw: bytes) -> int:
    """Validate Move magic and return the one-byte format version.

    Move's header has a four-byte magic followed by a one-byte version. The
    following bytes are table data, not a little-endian uint32 version.
    """
    if len(raw) < 5:
        _fail("TRUNCATED_MODULE", "module is shorter than the five-byte Move header")
    if raw[:4] != MAGIC:
        _fail("BAD_MAGIC", f"unexpected Move magic {raw[:4].hex()!r}")
    version = raw[4]
    if version != SUPPORTED_BYTECODE_VERSION:
        _fail(
            "UNSUPPORTED_BYTECODE_VERSION",
            f"bytecode v{version} is unsupported; this reader accepts only v7",
            "KEEP_TOOL_BOUNDARY",
        )
    return version


def _decode_disassembly(data: bytes) -> str:
    if len(data) > MAX_DISASSEMBLY_BYTES:
        _fail("DISASSEMBLY_TOO_LARGE", "disassembly exceeds the configured bound")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        _fail("INVALID_DISASSEMBLY_ENCODING", f"disassembly is not UTF-8: {exc}")


def _run_bounded_process(command: List[str], *, cwd: Optional[str], timeout: int,
                         stdout_limit: int, stderr_limit: int) -> Tuple[int, bytes, bytes]:
    """Run a process while retaining at most the declared stdout/stderr bytes.

    Reader threads drain both pipes concurrently. Crossing either bound kills
    the child immediately; excess bytes are discarded rather than accumulated.
    """
    if not command:
        _fail("INVALID_PROCESS_COMMAND", "process command must not be empty")
    command = [str(argument) for argument in command]
    if any("\x00" in argument or "\r" in argument or "\n" in argument for argument in command):
        _fail("INVALID_PROCESS_COMMAND", "process arguments contain control characters")
    executable = command[0]
    if executable not in {"sui", "sui.exe", "python", "python3", "python3.12"}:
        binary = Path(executable)
        # A venv commonly exposes sys.executable through a symlink chain to
        # the system Python.  Trust exactly that already-running interpreter;
        # every other absolute symlink (including sui/tool paths) remains
        # rejected by the no-follow process boundary.
        current_python = Path(sys.executable)
        trusted_current_python = (
            executable == sys.executable
            and binary.is_absolute()
            and binary.is_file()
            and binary.resolve() == current_python.resolve()
        )
        if not binary.is_absolute() or not binary.is_file() or (
            binary.is_symlink() and not trusted_current_python
        ):
            _fail("UNSAFE_PROCESS_EXECUTABLE", "process executable is not an allowed bare name or regular absolute file")
    process = subprocess.Popen(
        command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
        shell=False,
    )
    stdout = bytearray()
    stderr = bytearray()
    state: Dict[str, Any] = {"stdout_overflow": False, "stderr_overflow": False,
                             "reader_error": None}

    def pump(stream: Any, sink: bytearray, limit: int, flag: str) -> None:
        total = 0
        try:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                remaining = limit - len(sink)
                if remaining > 0:
                    sink.extend(chunk[:remaining])
                if total > limit and not state[flag]:
                    state[flag] = True
                    try:
                        process.kill()
                    except OSError:
                        pass
        except Exception as exc:  # reader failure must not hang the child
            state["reader_error"] = str(exc)
            try:
                process.kill()
            except OSError:
                pass
        finally:
            stream.close()

    threads = [
        threading.Thread(target=pump, args=(process.stdout, stdout, stdout_limit, "stdout_overflow"),
                         name="v7-stdout-reader", daemon=True),
        threading.Thread(target=pump, args=(process.stderr, stderr, stderr_limit, "stderr_overflow"),
                         name="v7-stderr-reader", daemon=True),
    ]
    for thread in threads:
        thread.start()
    try:
        returncode = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        for thread in threads:
            thread.join(timeout=5)
        _fail("DISASSEMBLY_TIMEOUT", f"process exceeded {timeout}s", "RETRY_WITH_BOUND")
    for thread in threads:
        thread.join(timeout=5)
    if any(thread.is_alive() for thread in threads) or state["reader_error"]:
        _fail("DISASSEMBLY_READER_FAILED", _bounded_text(str(state["reader_error"] or "reader thread stuck")))
    if state["stdout_overflow"]:
        _fail("DISASSEMBLY_STDOUT_TOO_LARGE", f"process stdout exceeded {stdout_limit} bytes")
    if state["stderr_overflow"]:
        _fail("DISASSEMBLY_STDERR_TOO_LARGE", f"process stderr exceeded {stderr_limit} bytes")
    return returncode, bytes(stdout), bytes(stderr)


def disassemble_mv(
    mv_path: str,
    sui_bin: Optional[str] = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    *,
    raw: Optional[bytes] = None,
) -> str:
    """Disassemble one validated v7 module in an isolated private directory.

    When `raw` is supplied it is the single authoritative module payload:
    header validation, the tool input, and every digest derived from this call
    bind to exactly those bytes and mv_path is never re-read. Callers that
    already read the module once pass those bytes so disassembly, hashes, and
    the managed bytecode copy cannot diverge (no read/validate/write TOCTOU).
    """
    path = Path(mv_path)
    if raw is None:
        raw = _read_limited(path, MAX_MODULE_BYTES, "MODULE_READ_FAILED")
    elif not isinstance(raw, bytes):
        _fail("INVALID_MODULE_BYTES", "raw module payload must be bytes")
    module_version(raw)
    binary = sui_bin or os.environ.get("SUI_BIN", SUI)
    try:
        timeout = max(1, min(int(timeout), MAX_TIMEOUT_SECONDS))
    except (TypeError, ValueError):
        _fail("INVALID_TIMEOUT", "disassembly timeout must be an integer")
    temp = _private_temp_dir("shadow-v7-disassemble-")
    try:
        work = Path(temp)
        local_module = work / "module.mv"
        local_module.write_bytes(raw)
        try:
            returncode, stdout_bytes, stderr_bytes = _run_bounded_process(
                [binary, "move", "disassemble", local_module.name], cwd=str(work),
                timeout=timeout, stdout_limit=MAX_DISASSEMBLY_BYTES,
                stderr_limit=MAX_TOOL_STDERR_BYTES,
            )
        except FileNotFoundError:
            _fail("SUI_NOT_FOUND", f"Sui binary not found: {binary}", "INSTALL_OR_SELECT_SUI")
        except OSError as exc:
            _fail("DISASSEMBLY_EXEC_FAILED", _bounded_text(str(exc)), "REJECT_INPUT")
        stderr_text = stderr_bytes.decode("utf-8", errors="replace")
        if returncode != 0:
            detail = stderr_text or stdout_bytes.decode("utf-8", errors="replace")
            _fail(
                "DISASSEMBLY_FAILED",
                f"sui exited {returncode}: {_bounded_text(detail)}",
                "REJECT_INPUT",
            )
        # Sui 1.69 writes stdout. Some older builds write a sibling .asm;
        # accept that representation only if it is non-empty and parseable.
        candidates: List[str] = []
        for candidate in (work / "module.mv.asm", work / "module.asm"):
            if candidate.exists():
                candidates.append(_decode_disassembly(_read_limited(
                    candidate, MAX_DISASSEMBLY_BYTES, "DISASSEMBLY_READ_FAILED"
                )))
        if stdout_bytes.strip():
            candidates.append(_decode_disassembly(stdout_bytes))
        for text in candidates:
            if text.strip():
                if len(text.encode("utf-8")) > MAX_DISASSEMBLY_BYTES:
                    _fail("DISASSEMBLY_TOO_LARGE", "disassembly exceeds the configured bound")
                return text
        _fail(
            "EMPTY_DISASSEMBLY",
            f"sui produced no disassembly: {_bounded_text(stderr_text)}",
            "REJECT_INPUT",
        )
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    raise AssertionError("unreachable")


def _split_top(value: str) -> List[str]:
    """Split comma-separated Move types without splitting generic arguments."""
    result: List[str] = []
    current: List[str] = []
    stack: List[str] = []
    pairs = {">": "<", ")": "("}
    for char in value:
        if char in "<(":
            stack.append(char)
            current.append(char)
        elif char in ">)":
            if not stack or stack[-1] != pairs[char]:
                _fail("MALFORMED_SIGNATURE", f"unbalanced type expression: {value}")
            stack.pop()
            current.append(char)
        elif char == "," and not stack:
            item = "".join(current).strip()
            if item:
                result.append(item)
            current = []
        else:
            current.append(char)
    if stack:
        _fail("MALFORMED_SIGNATURE", f"unbalanced type expression: {value}")
    item = "".join(current).strip()
    if item:
        result.append(item)
    return result


def _parse_params(raw: str) -> List[Dict[str, str]]:
    params: List[Dict[str, str]] = []
    for item in _split_top(raw):
        if ":" not in item:
            _fail("MALFORMED_SIGNATURE", f"parameter lacks a type: {item}")
        name, type_name = item.split(":", 1)
        name, type_name = name.strip(), type_name.strip()
        if not re.fullmatch(_NAME, name) or not type_name:
            _fail("MALFORMED_SIGNATURE", f"invalid parameter: {item}")
        params.append({"name": name, "type": type_name})
    return params


def _brace_delta(line: str) -> int:
    # Disassembly types do not contain quoted braces. Keeping this small and
    # strict is preferable to accepting a truncated declaration.
    return line.count("{") - line.count("}")


def _parse_struct(lines: List[str], start: int) -> Tuple[Dict[str, Any], int]:
    header = lines[start].strip()
    match = RE_STRUCT.match(header)
    if not match or "{" not in header:
        _fail("MALFORMED_DECLARATION", f"invalid struct/enum declaration: {header}")
    depth = _brace_delta(header)
    body: List[str] = []
    index = start + 1
    while index < len(lines) and depth > 0:
        line = lines[index]
        depth += _brace_delta(line)
        if depth > 0:
            body.append(line)
        index += 1
    if depth != 0:
        _fail("UNCLOSED_DECLARATION", f"unclosed {match.group('kind')} {match.group('name')}")
    entry: Dict[str, Any] = {
        "name": match.group("name"),
        "header": header,
        "fields": [],
    }
    if match.group("kind") == "enum":
        entry["variants"] = []
    for raw_line in body:
        line = raw_line.strip()
        if not line or line.startswith("//"):
            continue
        if match.group("kind") == "enum":
            entry["variants"].append(line.rstrip(","))
        elif ":" in line:
            field_name, field_type = line.rstrip(",").split(":", 1)
            if not re.fullmatch(_NAME, field_name.strip()) or not field_type.strip():
                _fail("MALFORMED_FIELD", f"invalid field in {match.group('name')}: {line}")
            entry["fields"].append({"name": field_name.strip(), "type": field_type.strip()})
        else:
            _fail("MALFORMED_FIELD", f"field lacks a type in {match.group('name')}: {line}")
    return entry, index


def _parse_constants(lines: List[str], start: int) -> Tuple[List[Dict[str, Any]], int]:
    if lines[start].strip() != "Constants [":
        _fail("MALFORMED_CONSTANTS", "expected Constants [")
    constants: List[Dict[str, Any]] = []
    seen = set()
    index = start + 1
    while index < len(lines):
        line = lines[index].strip()
        if line == "]":
            return constants, index + 1
        if not line or line.startswith("//"):
            index += 1
            continue
        match = RE_CONSTANT.match(line)
        if not match:
            _fail("MALFORMED_CONSTANT", f"invalid constant entry: {line}")
        number = int(match.group("index"))
        if number in seen:
            _fail("DUPLICATE_CONSTANT", f"duplicate constant index {number}")
        seen.add(number)
        constants.append({"index": number, "type": match.group("type").strip(),
                          "value": match.group("value").strip()})
        index += 1
    _fail("UNCLOSED_CONSTANTS", "Constants section is not closed")


def _parse_jump_tables(lines: List[str], start: int) -> Tuple[List[Dict[str, Any]], int]:
    """Parse Jump tables through the function's closing brace."""
    tables: List[Dict[str, Any]] = []
    seen = set()
    index = start + 1
    while index < len(lines):
        line = lines[index].strip()
        if line == "}":
            return tables, index + 1
        if not line or line.startswith("//"):
            index += 1
            continue
        header = RE_JUMP_HEADER.match(line)
        if not header:
            _fail("MALFORMED_JUMP_TABLE", f"invalid jump-table header: {line}")
        number = int(header.group("index"))
        if number in seen:
            _fail("DUPLICATE_JUMP_TABLE", f"duplicate jump table {number}")
        seen.add(number)
        table: Dict[str, Any] = {"index": number, "kind": "variant_switch",
                                 "type": header.group("type").strip(), "variants": []}
        index += 1
        closed = False
        while index < len(lines):
            entry_line = lines[index].strip()
            if entry_line == "}":
                closed = True
                index += 1
                break
            if not entry_line or entry_line.startswith("//"):
                index += 1
                continue
            variant = RE_JUMP_VARIANT.match(entry_line)
            if not variant:
                _fail("MALFORMED_JUMP_TABLE", f"invalid jump-table entry: {entry_line}")
            table["variants"].append({"variant": variant.group("variant"),
                                      "jump": int(variant.group("offset"))})
            index += 1
        if not closed:
            _fail("UNCLOSED_JUMP_TABLE", f"jump table {number} is not closed")
        tables.append(table)
    _fail("UNCLOSED_FUNCTION", "function with jump tables is not closed")


def _parse_function(lines: List[str], start: int) -> Tuple[Dict[str, Any], int]:
    header = lines[start].strip()
    match = RE_FUNC.match(header)
    if not match:
        _fail("MALFORMED_FUNCTION", f"invalid function signature: {header}")
    prefix = (match.group("prefix") or "").split()
    visibility = "private"
    for token in prefix:
        if token.startswith("public"):
            visibility = token
            break
    end = match.group("end")
    native = "native" in prefix
    if end == ";" and not native:
        _fail("MALFORMED_FUNCTION", f"non-native function ends with ';': {header}")
    function: Dict[str, Any] = {
        "name": match.group("name"),
        "visibility": visibility,
        "type_params": (match.group("tparams") or "")[1:-1].strip(),
        "params": _parse_params(match.group("params")),
        "returns": _split_top(match.group("ret")) if match.group("ret") else [],
        "header": header,
        "native": native,
        "locals": [],
        "blocks": [],
        "jump_tables": [],
        "calls": [],
    }
    if end == ";":
        return function, start + 1

    index = start + 1
    current_block: Optional[Dict[str, Any]] = None
    closed = False
    offsets = set()
    block_labels = set()
    while index < len(lines):
        raw_line = lines[index]
        line = raw_line.strip()
        if line == "}":
            closed = True
            index += 1
            break
        if not line or line.startswith("//"):
            index += 1
            continue
        if line == "Jump tables:":
            function["jump_tables"], index = _parse_jump_tables(lines, index)
            closed = True
            break
        local = RE_LOCAL.match(line)
        if local:
            function["locals"].append({
                "slot": int(local.group("slot")),
                "name": local.group("name"),
                "type": local.group("type").strip(),
            })
            index += 1
            continue
        block = RE_BLOCK.match(line)
        if block:
            label = "B" + block.group("number")
            if label in block_labels:
                _fail("DUPLICATE_BLOCK", f"duplicate block {label} in {function['name']}")
            block_labels.add(label)
            current_block = {"label": label, "instructions": []}
            function["blocks"].append(current_block)
            index += 1
            continue
        instruction = RE_INSTR.match(raw_line)
        if instruction:
            offset = int(instruction.group("offset"))
            if offset in offsets:
                _fail("DUPLICATE_INSTRUCTION", f"duplicate offset {offset} in {function['name']}")
            offsets.add(offset)
            op_text = instruction.group("text").strip()
            opcode_match = _OPCODE.match(op_text)
            if not opcode_match:
                _fail("MALFORMED_INSTRUCTION", f"invalid opcode in {function['name']}: {op_text}")
            item: Dict[str, Any] = {
                "offset": offset,
                "opcode": opcode_match.group(0),
                "text": op_text,
            }
            calls = []
            for call in RE_CALL.finditer(op_text):
                call_address = call.group("address")
                edge = {
                    "address": (
                        _canonical_address(call_address, "call address")
                        if call_address else None
                    ),
                    "module": call.group("module"),
                    "function": call.group("function"),
                    "instruction_offset": offset,
                }
                calls.append(edge)
                function["calls"].append(edge)
            if calls:
                item["calls"] = calls
                item["call"] = calls[0]  # compatibility with the prototype reader
            if current_block is None:
                current_block = {"label": "B0", "instructions": []}
                function["blocks"].append(current_block)
                block_labels.add("B0")
            current_block["instructions"].append(item)
            index += 1
            continue
        _fail("MALFORMED_FUNCTION_BODY", f"unrecognised line in {function['name']}: {line}")
    if not closed:
        _fail("UNCLOSED_FUNCTION", f"unclosed function {function['name']}")
    if not function["blocks"]:
        _fail("EMPTY_FUNCTION", f"function {function['name']} has no bytecode blocks")
    function["instruction_count"] = sum(len(b["instructions"]) for b in function["blocks"])
    return function, index


def parse_disassembly(text: str, expected_version: int = SUPPORTED_BYTECODE_VERSION) -> Dict[str, Any]:
    """Parse and validate one Sui disassembly, rejecting partial structures."""
    if not isinstance(text, str):
        _fail("INVALID_DISASSEMBLY", "disassembly must be text")
    if len(text.encode("utf-8")) > MAX_DISASSEMBLY_BYTES:
        _fail("DISASSEMBLY_TOO_LARGE", "disassembly exceeds the configured bound")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ir: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "kind": IR_KIND,
        "bytecode_version": None,
        "module": None,
        "self_address": None,
        "imports": [],
        "structs": [],
        "enums": [],
        "constants": [],
        "functions": [],
    }
    header_seen = False
    module_seen = False
    module_closed = False
    constants_seen = False
    index = 0
    while index < len(lines):
        raw_line = lines[index]
        line = raw_line.strip()
        if not line:
            index += 1
            continue
        header = RE_HEADER.match(line)
        if header:
            if header_seen or module_seen:
                _fail("DUPLICATE_HEADER", "disassembly has a duplicate/misplaced version header")
            header_seen = True
            ir["bytecode_version"] = int(header.group("version"))
            index += 1
            continue
        if line.startswith("//"):
            index += 1
            continue
        if not header_seen:
            _fail("MISSING_VERSION", "disassembly lacks '// Move bytecode v7'")
        if not module_seen:
            module = RE_MODULE.match(line)
            if not module:
                _fail("MISSING_MODULE", f"expected one module declaration, got: {line}")
            module_seen = True
            ir["self_address"] = _canonical_address(module.group("address"), "module address")
            ir["module"] = module.group("name")
            index += 1
            continue
        if module_closed:
            _fail("TRAILING_CONTENT", f"content after module close: {line}")
        if line == "}":
            module_closed = True
            index += 1
            continue
        use = RE_USE.match(line)
        if use:
            ir["imports"].append({
                "address": _canonical_address(use.group("address"), "import address"),
                "module": use.group("module"),
                "alias": use.group("alias"),
            })
            index += 1
            continue
        if RE_STRUCT.match(line):
            entry, index = _parse_struct(lines, index)
            target = "structs" if entry["header"].startswith("struct ") else "enums"
            ir[target].append(entry)
            continue
        if line == "Constants [":
            if constants_seen:
                _fail("DUPLICATE_CONSTANTS", "module has multiple Constants sections")
            constants_seen = True
            ir["constants"], index = _parse_constants(lines, index)
            continue
        function = RE_FUNC.match(line)
        if function:
            entry, index = _parse_function(lines, index)
            ir["functions"].append(entry)
            continue
        _fail("UNRECOGNIZED_DECLARATION", f"unrecognised module line: {line}")
    if not header_seen:
        _fail("MISSING_VERSION", "disassembly lacks a bytecode version")
    if ir["bytecode_version"] != expected_version:
        _fail(
            "UNSUPPORTED_DISASSEMBLY_VERSION",
            f"disassembly v{ir['bytecode_version']} is unsupported; expected v{expected_version}",
            "KEEP_TOOL_BOUNDARY",
        )
    if not module_seen or not module_closed:
        _fail("UNCLOSED_MODULE", "disassembly does not contain one complete module")
    names = [f["name"] for f in ir["functions"]]
    if len(names) != len(set(names)):
        _fail("DUPLICATE_FUNCTION", "module contains duplicate function names")
    ir["module_id"] = f"{ir['self_address']}::{ir['module']}"
    return ir


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


_ARG_MISSING = object()


def _write_json_atomic(root: Path, relative: str | Path, value: Any = _ARG_MISSING) -> None:
    if value is _ARG_MISSING:
        # Backward-compatible direct helper form (full target, value).  The
        # production root/relative form below always uses the full managed
        # chain; this compatibility path still validates parent and leaf.
        target = Path(root)
        path = _managed_path(_validated_out_dir(target.parent), target.name)
        value = relative
    else:
        path = _managed_path(root, relative)
    data = _json_bytes(value)
    if len(data) > MAX_JSON_BYTES:
        _fail("IR_JSON_TOO_LARGE",
              f"{path.name} would exceed the {MAX_JSON_BYTES}-byte JSON bound")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=str(path.parent), prefix=path.name + ".", suffix=".tmp", delete=False
        ) as handle:
            temporary = handle.name
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def _write_bytes_atomic(root: Path, relative: str | Path, data: bytes) -> None:
    path = _managed_path(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=str(path.parent), prefix=path.name + ".", suffix=".tmp", delete=False
        ) as handle:
            temporary = handle.name
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def _managed_ir_modules(index_path: Path) -> set:
    """Read only safe managed names from a prior index for stale-file cleanup."""
    try:
        value = json.loads(index_path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or not isinstance(value.get("modules"), list):
            return set()
        return {m["module"] for m in value["modules"]
                if isinstance(m, dict) and isinstance(m.get("module"), str)
                and re.fullmatch(_NAME, m["module"])}
    except (OSError, ValueError, TypeError):
        return set()


def _invalidate_old_index(output: Path) -> set:
    index_path = _managed_path(output, "ir_index.json")
    if not index_path.exists():
        return set()
    old_modules = _managed_ir_modules(index_path)
    _write_json_atomic(output, "ir_index.json", {
        "schema_version": SCHEMA_VERSION, "kind": INDEX_KIND,
        "status": "invalidated", "supported_bytecode_version": SUPPORTED_BYTECODE_VERSION,
        "module_count": 0, "modules": [], "bytecode_versions": {},
        "total_functions": 0, "total_call_edges": 0,
        "reader": {"entrypoint": "resolve", "artifact_pattern": "ir/<module>.json"},
        "next_decision": "REJECT_ARTIFACT",
    })
    return old_modules


def _remove_stale_managed(output: Path, old_modules: set, new_modules: set) -> None:
    """Unlink only files explicitly owned by the previous IR index."""
    for module in sorted(old_modules - new_modules):
        for relative in ("ir/" + module + ".json",
                         "bytecode_modules/" + module + ".mv"):
            path = _managed_path(output, relative)
            try:
                path.unlink()
            except FileNotFoundError:
                pass


def _load_json(path: Path) -> Dict[str, Any]:
    raw = _read_limited(path, MAX_JSON_BYTES, "ARTIFACT_READ_FAILED")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        _fail("ARTIFACT_JSON_INVALID", f"invalid JSON {path.name}: {exc}", "REJECT_ARTIFACT")
    if not isinstance(value, dict):
        _fail("ARTIFACT_JSON_INVALID", f"{path.name} is not a JSON object", "REJECT_ARTIFACT")
    return value


def _safe_name(value: Any, field: str = "module") -> str:
    if not isinstance(value, str) or not re.fullmatch(_NAME, value):
        _fail("UNSAFE_NAME", f"invalid {field} name: {value!r}", "REJECT_ARTIFACT")
    return value


def _check_object(value: Any, where: str,
                  fields: Dict[str, Callable[[Any, str], None]],
                  required: Tuple[str, ...] = ()) -> None:
    if not isinstance(value, dict):
        _fail("ARTIFACT_SCHEMA_INVALID", f"{where} must be an object", "REJECT_ARTIFACT")
    for key in required:
        if key not in value:
            _fail("ARTIFACT_SCHEMA_INVALID", f"{where}.{key} is missing", "REJECT_ARTIFACT")
    for key, checker in fields.items():
        if key in value:
            checker(value[key], f"{where}.{key}")


def _check_str(value: Any, where: str) -> None:
    if not isinstance(value, str):
        _fail("ARTIFACT_SCHEMA_INVALID", f"{where} must be a string", "REJECT_ARTIFACT")


def _check_bool(value: Any, where: str) -> None:
    if not isinstance(value, bool):
        _fail("ARTIFACT_SCHEMA_INVALID", f"{where} must be a boolean", "REJECT_ARTIFACT")


def _check_int(value: Any, where: str, minimum: int = 0) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        _fail("ARTIFACT_SCHEMA_INVALID",
              f"{where} must be an integer >= {minimum}", "REJECT_ARTIFACT")


def _check_name(value: Any, where: str) -> None:
    _check_str(value, where)
    if not re.fullmatch(_NAME, value):
        _fail("ARTIFACT_SCHEMA_INVALID",
              f"{where} is not a safe name: {value!r}", "REJECT_ARTIFACT")


def _check_alias(value: Any, where: str) -> None:
    _check_str(value, where)
    if not re.fullmatch(r"[A-Za-z0-9_]+", value):
        _fail("ARTIFACT_SCHEMA_INVALID",
              f"{where} is not a valid import alias: {value!r}", "REJECT_ARTIFACT")


def _check_canonical_address(value: Any, where: str) -> None:
    _check_str(value, where)
    if not RE_CANONICAL_ADDRESS.fullmatch(value):
        _fail("ARTIFACT_SCHEMA_INVALID",
              f"{where} is not a canonical address "
              f"(0x, lowercase, no leading zeros): {value!r}", "REJECT_ARTIFACT")


def _check_hex64(value: Any, where: str) -> None:
    _check_str(value, where)
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        _fail("ARTIFACT_SCHEMA_INVALID",
              f"{where} is not a lowercase SHA-256 digest", "REJECT_ARTIFACT")


def _check_list_of(item: Callable[[Any, str], None]) -> Callable[[Any, str], None]:
    def checker(value: Any, where: str) -> None:
        if not isinstance(value, list):
            _fail("ARTIFACT_SCHEMA_INVALID", f"{where} must be a list", "REJECT_ARTIFACT")
        for position, entry in enumerate(value):
            item(entry, f"{where}[{position}]")
    return checker


def _check_nullable(item: Callable[[Any, str], None]) -> Callable[[Any, str], None]:
    def checker(value: Any, where: str) -> None:
        if value is not None:
            item(value, where)
    return checker


def _check_choice(*options: str) -> Callable[[Any, str], None]:
    def checker(value: Any, where: str) -> None:
        if value not in options:
            _fail("ARTIFACT_SCHEMA_INVALID",
                  f"{where} must be one of {options}", "REJECT_ARTIFACT")
    return checker


def _check_str_int_map(value: Any, where: str) -> None:
    if not isinstance(value, dict):
        _fail("ARTIFACT_SCHEMA_INVALID", f"{where} must be an object", "REJECT_ARTIFACT")
    for key, item in value.items():
        _check_int(item, f"{where}[{key!r}]")


def _check_import(value: Any, where: str) -> None:
    _check_object(value, where, {
        "address": _check_canonical_address,
        "module": _check_name,
        "alias": _check_nullable(_check_alias),
    }, required=("address", "module", "alias"))


def _check_field(value: Any, where: str) -> None:
    _check_object(value, where, {
        "name": _check_name,
        "type": _check_str,
    }, required=("name", "type"))


def _check_local(value: Any, where: str) -> None:
    _check_object(value, where, {
        "slot": _check_int,
        "name": _check_name,
        "type": _check_str,
    }, required=("slot", "name", "type"))


def _check_struct_entry(value: Any, where: str) -> None:
    _check_object(value, where, {
        "name": _check_name,
        "header": _check_str,
        "fields": _check_list_of(_check_field),
        "variants": _check_list_of(_check_str),
    }, required=("name", "header", "fields"))


def _check_constant(value: Any, where: str) -> None:
    _check_object(value, where, {
        "index": _check_int,
        "type": _check_str,
        "value": _check_str,
    }, required=("index", "type", "value"))


def _check_call(value: Any, where: str) -> None:
    _check_object(value, where, {
        "address": _check_nullable(_check_canonical_address),
        "module": _check_name,
        "function": _check_name,
        "instruction_offset": _check_int,
    }, required=("address", "module", "function", "instruction_offset"))


def _check_instruction(value: Any, where: str) -> None:
    _check_object(value, where, {
        "offset": _check_int,
        "opcode": _check_str,
        "text": _check_str,
        "calls": _check_list_of(_check_call),
        "call": _check_call,
    }, required=("offset", "opcode", "text"))


def _check_block(value: Any, where: str) -> None:
    _check_object(value, where, {
        "label": _check_str,
        "instructions": _check_list_of(_check_instruction),
    }, required=("label", "instructions"))


def _check_jump_variant(value: Any, where: str) -> None:
    _check_object(value, where, {
        "variant": _check_str,
        "jump": _check_int,
    }, required=("variant", "jump"))


def _check_jump_table(value: Any, where: str) -> None:
    _check_object(value, where, {
        "index": _check_int,
        "kind": _check_str,
        "type": _check_str,
        "variants": _check_list_of(_check_jump_variant),
    }, required=("index", "kind", "type", "variants"))


def _check_function_entry(value: Any, where: str) -> None:
    _check_object(value, where, {
        "name": _check_name,
        "visibility": _check_str,
        "type_params": _check_str,
        "params": _check_list_of(_check_field),
        "returns": _check_list_of(_check_str),
        "header": _check_str,
        "native": _check_bool,
        "locals": _check_list_of(_check_local),
        "blocks": _check_list_of(_check_block),
        "jump_tables": _check_list_of(_check_jump_table),
        "calls": _check_list_of(_check_call),
        "instruction_count": _check_int,
    }, required=("name", "visibility", "type_params", "params", "returns", "header",
                 "native", "locals", "blocks", "jump_tables", "calls"))


def _check_source(value: Any, where: str) -> None:
    _check_object(value, where, {
        "kind": _check_str,
        "file": _check_str,
        "bytes": _check_int,
        "sha256": _check_nullable(_check_hex64),
        "parser": _check_str,
        "parser_version": _check_nullable(_check_str),
    }, required=("kind", "file", "bytes", "sha256", "parser", "parser_version"))


def _check_reader(value: Any, where: str) -> None:
    _check_object(value, where, {
        "entrypoint": _check_str,
        "artifact_pattern": _check_str,
        "bytecode_pattern": _check_str,
    }, required=("entrypoint", "artifact_pattern"))


def _validate_ir_structure(ir: Dict[str, Any]) -> None:
    """Validate every nested IR field the reader consumes.

    Deliberately stdlib-only: scripts/ops carries no runtime dependencies, so
    the nested artifact schema is expressed with the small checker DSL above
    instead of introducing a new (unwired) msgspec/jsonschema import.
    """
    _check_object(ir, "ir", {
        "schema_version": _check_int,
        "kind": _check_str,
        "bytecode_version": _check_int,
        "bytecode_version_byte": _check_nullable(_check_int),
        "module": _check_name,
        "module_id": _check_str,
        "self_address": _check_canonical_address,
        "imports": _check_list_of(_check_import),
        "structs": _check_list_of(_check_struct_entry),
        "enums": _check_list_of(_check_struct_entry),
        "constants": _check_list_of(_check_constant),
        "functions": _check_list_of(_check_function_entry),
        "module_sha256": _check_nullable(_check_hex64),
        "disassembly_sha256": _check_hex64,
        "source_binding": _check_choice("bytecode_sha256", "disassembly_only"),
        "source": _check_source,
        "content_sha256": _check_hex64,
    }, required=("schema_version", "kind", "bytecode_version", "module", "module_id",
                 "self_address", "imports", "structs", "enums", "constants",
                 "functions", "disassembly_sha256", "source_binding", "source"))


def _check_module_summary(value: Any, where: str) -> None:
    _check_object(value, where, {
        "module": _check_name,
        "self_address": _check_canonical_address,
        "bytecode_version": _check_int,
        "structs": _check_int,
        "enums": _check_int,
        "constants": _check_int,
        "functions": _check_int,
        "function_names": _check_list_of(_check_name),
        "call_edges": _check_int,
        "instruction_count": _check_int,
        "module_sha256": _check_nullable(_check_hex64),
        "source_binding": _check_choice("bytecode_sha256", "disassembly_only"),
        "content_sha256": _check_hex64,
    }, required=("module", "self_address", "bytecode_version", "structs", "enums",
                 "constants", "functions", "function_names", "call_edges",
                 "instruction_count", "module_sha256", "source_binding",
                 "content_sha256"))


def _validate_index_structure(index: Dict[str, Any]) -> None:
    """Validate the nested index structure (invalidated indexes included)."""
    _check_object(index, "index", {
        "schema_version": _check_int,
        "kind": _check_str,
        "status": _check_str,
        "source_mode": _check_str,
        "supported_bytecode_version": _check_int,
        "module_count": _check_int,
        "modules": _check_list_of(_check_module_summary),
        "bytecode_versions": _check_str_int_map,
        "total_functions": _check_int,
        "total_call_edges": _check_int,
        "reader": _check_reader,
        "next_decision": _check_str,
    }, required=("schema_version", "kind", "status", "supported_bytecode_version",
                 "module_count", "modules", "bytecode_versions", "total_functions",
                 "total_call_edges", "reader", "next_decision"))


def _content_sha256(ir: Dict[str, Any]) -> str:
    """Digest over the full serialised IR content (every field except the
    digest itself), binding nested artifacts beyond summary-level counts."""
    payload = {key: value for key, value in ir.items() if key != "content_sha256"}
    return hashlib.sha256(_json_bytes(payload)).hexdigest()


def _summary(ir: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "module": ir["module"],
        "self_address": ir["self_address"],
        "bytecode_version": ir["bytecode_version"],
        "structs": len(ir["structs"]),
        "enums": len(ir["enums"]),
        "constants": len(ir.get("constants", [])),
        "functions": len(ir["functions"]),
        "function_names": [f["name"] for f in ir["functions"]],
        "call_edges": sum(len(f["calls"]) for f in ir["functions"]),
        "instruction_count": sum(
            len(block["instructions"]) for f in ir["functions"] for block in f["blocks"]
        ),
        "module_sha256": ir.get("module_sha256"),
        "source_binding": ir.get("source_binding", "disassembly_only"),
        "content_sha256": ir.get("content_sha256"),
    }


def _sui_version(binary: Optional[str]) -> Optional[str]:
    if not binary:
        return None
    try:
        returncode, stdout, _ = _run_bounded_process(
            [binary, "--version"], cwd=None, timeout=10,
            stdout_limit=65536, stderr_limit=65536,
        )
    except (BindingError, OSError):
        return None
    return stdout.decode("utf-8", errors="replace").strip() if returncode == 0 else None


def build(
    src_dir: str,
    out_dir: str,
    *,
    sui_bin: Optional[str] = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    max_modules: int = MAX_MODULES,
    disassembler: Optional[Callable[[str], str]] = None,
) -> Dict[str, Any]:
    """Build a complete IR index, publishing it only after every module passes."""
    source = Path(src_dir)
    output = _validated_out_dir(out_dir)
    old_modules = _invalidate_old_index(output)
    if not source.is_dir():
        _fail("SOURCE_NOT_DIRECTORY", f"source directory does not exist: {source}")
    try:
        max_modules = max(1, min(int(max_modules), MAX_MODULES))
    except (TypeError, ValueError):
        _fail("INVALID_MODULE_LIMIT", "max_modules must be an integer")
    mv_files = sorted(p for p in source.iterdir() if p.is_file() and p.suffix == ".mv")
    asm_files = sorted(p for p in source.iterdir() if p.is_file() and p.suffix == ".asm")
    if mv_files and asm_files:
        _fail("AMBIGUOUS_SOURCE", "source directory contains both .mv and .asm files")
    files = mv_files or asm_files
    if not files:
        _fail("EMPTY_SOURCE", "source directory contains no .mv or .asm modules")
    if len(files) > max_modules:
        _fail("MODULE_LIMIT_EXCEEDED", f"{len(files)} modules exceed the {max_modules}-module bound")
    mode = "sui_move_disassemble" if mv_files else "graphql_disassembly"
    parsed: List[Dict[str, Any]] = []
    bytecode_payloads: Dict[str, bytes] = {}
    seen_modules = set()
    tool_version = _sui_version(sui_bin or os.environ.get("SUI_BIN", SUI)) if mv_files and disassembler is None else None
    for path in files:
        name = path.name[:-7] if path.name.endswith(".mv.asm") else path.stem
        _safe_name(name, "source file")
        if mv_files:
            raw = _read_limited(path, MAX_MODULE_BYTES, "MODULE_READ_FAILED")
            version = module_version(raw)
            if disassembler is None:
                # Bind disassembly, digests, and the managed bytecode copy to
                # the bytes read once above: no second read, no TOCTOU window.
                disassembly = disassemble_mv(str(path), sui_bin=sui_bin,
                                             timeout=timeout, raw=raw)
            else:
                disassembly = disassembler(str(path))
            ir = parse_disassembly(disassembly)
            if ir["module"] != name:
                _fail("MODULE_NAME_MISMATCH", f"{path.name} declares module {ir['module']}")
            ir["bytecode_version_byte"] = version
            ir["module_sha256"] = hashlib.sha256(raw).hexdigest()
            ir["disassembly_sha256"] = hashlib.sha256(disassembly.encode("utf-8")).hexdigest()
            ir["source_binding"] = "bytecode_sha256"
            bytecode_payloads[ir["module"]] = raw
            ir["source"] = {
                "kind": "move_bytecode",
                "file": path.name,
                "bytes": len(raw),
                "sha256": ir["module_sha256"],
                "parser": "sui move disassemble",
                "parser_version": tool_version,
            }
        else:
            raw_text = _read_limited(path, MAX_DISASSEMBLY_BYTES, "DISASSEMBLY_READ_FAILED")
            disassembly = _decode_disassembly(raw_text)
            ir = parse_disassembly(disassembly)
            if ir["module"] != name:
                _fail("MODULE_NAME_MISMATCH", f"{path.name} declares module {ir['module']}")
            ir["bytecode_version_byte"] = None
            ir["module_sha256"] = None
            ir["disassembly_sha256"] = hashlib.sha256(raw_text).hexdigest()
            ir["source_binding"] = "disassembly_only"
            ir["source"] = {
                "kind": "disassembly",
                "file": path.name,
                "bytes": len(raw_text),
                "sha256": ir["disassembly_sha256"],
                "parser": "sui move disassemble text",
                "parser_version": None,
            }
        ir["content_sha256"] = _content_sha256(ir)
        if ir["module"] in seen_modules:
            _fail("DUPLICATE_MODULE", f"duplicate module {ir['module']}")
        seen_modules.add(ir["module"])
        parsed.append(ir)
    index: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "kind": INDEX_KIND,
        "status": "ready" if mv_files else "unbound",
        "source_mode": mode,
        "supported_bytecode_version": SUPPORTED_BYTECODE_VERSION,
        "module_count": len(parsed),
        "modules": [_summary(ir) for ir in parsed],
        "bytecode_versions": {str(SUPPORTED_BYTECODE_VERSION): len(parsed)},
        "total_functions": sum(len(ir["functions"]) for ir in parsed),
        "total_call_edges": sum(len(f["calls"]) for ir in parsed for f in ir["functions"]),
        "reader": {"entrypoint": "resolve", "artifact_pattern": "ir/<module>.json",
                   "bytecode_pattern": "bytecode_modules/<module>.mv"},
        "next_decision": "READ_V7_IR" if mv_files else "BYTECODE_BINDING_REQUIRED",
    }
    # The old index was invalidated before parsing. Any write failure leaves
    # that rejected state; the new ready index is always published last.
    for ir in parsed:
        module = ir["module"]
        _write_json_atomic(output, "ir/" + module + ".json", ir)
        if module in bytecode_payloads:
            _write_bytes_atomic(output, "bytecode_modules/" + module + ".mv",
                                bytecode_payloads[module])
    _remove_stale_managed(output, old_modules, set(seen_modules))
    _write_json_atomic(output, "ir_index.json", index)
    return index


def _load_index(out_dir: str) -> Dict[str, Any]:
    root = _validated_out_dir(out_dir)
    index = _load_json(_managed_path(root, "ir_index.json"))
    if index.get("kind") != INDEX_KIND or index.get("schema_version") != SCHEMA_VERSION:
        _fail("ARTIFACT_SCHEMA_UNSUPPORTED", "unsupported IR index schema", "REJECT_ARTIFACT")
    _validate_index_structure(index)
    if index.get("supported_bytecode_version") != SUPPORTED_BYTECODE_VERSION:
        _fail("ARTIFACT_VERSION_UNSUPPORTED", "IR index is not v7-only", "REJECT_ARTIFACT")
    if index.get("status") not in ("ready", "unbound"):
        _fail("ARTIFACT_STATUS_INVALID", "IR index has an invalid readiness state", "REJECT_ARTIFACT")
    if not isinstance(index.get("modules"), list) or not index["modules"]:
        _fail("ARTIFACT_EMPTY", "IR index contains no modules", "REJECT_ARTIFACT")
    return index


def _load_module(out_dir: str, module: str) -> Dict[str, Any]:
    _safe_name(module)
    root = _validated_out_dir(out_dir)
    ir = _load_json(_managed_path(root, "ir/" + module + ".json"))
    if ir.get("kind") != IR_KIND or ir.get("schema_version") != SCHEMA_VERSION:
        _fail("ARTIFACT_SCHEMA_UNSUPPORTED", f"unsupported IR schema for {module}", "REJECT_ARTIFACT")
    _validate_ir_structure(ir)
    if ir.get("module") != module:
        _fail("ARTIFACT_MODULE_MISMATCH", f"invalid IR module identity for {module}", "REJECT_ARTIFACT")
    stored_digest = ir.get("content_sha256")
    if not isinstance(stored_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", stored_digest):
        _fail("ARTIFACT_CONTENT_UNBOUND",
              f"{module} has no full-content integrity binding", "REJECT_ARTIFACT")
    if _content_sha256(ir) != stored_digest:
        _fail("ARTIFACT_CONTENT_HASH_MISMATCH",
              f"{module}: IR content does not match its digest", "REJECT_ARTIFACT")
    if ir.get("bytecode_version") != SUPPORTED_BYTECODE_VERSION:
        _fail("ARTIFACT_VERSION_UNSUPPORTED", f"{module} is not bytecode v7", "REJECT_ARTIFACT")
    binding = ir.get("source_binding")
    if binding not in ("bytecode_sha256", "disassembly_only"):
        _fail("ARTIFACT_BINDING_MISSING", f"{module} has no declared source binding", "REJECT_ARTIFACT")
    if binding == "bytecode_sha256" and not re.fullmatch(r"[0-9a-f]{64}", ir.get("module_sha256", "")):
        _fail("ARTIFACT_BINDING_MISSING", f"{module} has no valid bytecode SHA-256", "REJECT_ARTIFACT")
    return ir


def _require_bytecode_binding(out_dir: str, module: str, ir: Dict[str, Any]) -> None:
    if ir.get("source_binding") != "bytecode_sha256":
        _fail("ARTIFACT_BYTECODE_UNBOUND", f"{module} is not bound to bytecode", "REJECT_ARTIFACT")
    root = _validated_out_dir(out_dir)
    path = _managed_path(root, "bytecode_modules/" + module + ".mv")
    try:
        raw = _read_limited(path, MAX_MODULE_BYTES, "ARTIFACT_BYTECODE_MISSING")
        module_version(raw)
    except BindingError as exc:
        _fail("ARTIFACT_BYTECODE_INVALID", f"{module}: {exc.message}", "REJECT_ARTIFACT")
    digest = hashlib.sha256(raw).hexdigest()
    source = ir.get("source")
    if digest != ir.get("module_sha256"):
        _fail("ARTIFACT_BYTECODE_HASH_MISMATCH", f"{module}: managed bytecode hash mismatch", "REJECT_ARTIFACT")
    if not isinstance(source, dict) or source.get("kind") != "move_bytecode" or source.get("sha256") != digest:
        _fail("ARTIFACT_BYTECODE_HASH_MISMATCH", f"{module}: source metadata hash mismatch", "REJECT_ARTIFACT")


def _import_identities(ir: Dict[str, Any]) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
    """Map imported module names and aliases to canonical identities."""
    by_module: Dict[str, List[str]] = {}
    by_alias: Dict[str, str] = {}
    for imported in ir["imports"]:
        identity = f"{imported['address']}::{imported['module']}"
        by_module.setdefault(imported["module"], []).append(identity)
        alias = imported.get("alias")
        if alias:
            by_alias[alias] = identity
    return by_module, by_alias


def _call_identity(ir: Dict[str, Any], call: Dict[str, Any],
                   imports_by_module: Dict[str, List[str]],
                   imports_by_alias: Dict[str, str]) -> Optional[str]:
    """Canonical address::module identity of a call edge, resolved through the
    explicit address, the import aliases, the imports, or the module itself.

    A namesake module at another address is never credited with the call, and
    ambiguous imports stay unresolved instead of guessing."""
    address = call.get("address")
    if address:
        return (
            f"{_canonical_address(address, 'call address', code='ARTIFACT_SCHEMA_INVALID', next_decision='REJECT_ARTIFACT')}"
            f"::{call['module']}"
        )
    aliased = imports_by_alias.get(call["module"])
    if aliased:
        return aliased
    candidates = imports_by_module.get(call["module"], [])
    if len(candidates) == 1:
        return candidates[0]
    if not candidates and call["module"] == ir["module"]:
        return f"{ir['self_address']}::{ir['module']}"
    return None


def _validate_index_bindings(out_dir: str, index: Dict[str, Any]) -> None:
    for summary in index["modules"]:
        if not isinstance(summary, dict):
            _fail("ARTIFACT_SCHEMA_INVALID", "module summary is not an object", "REJECT_ARTIFACT")
        module = _safe_name(summary.get("module"))
        ir = _load_module(out_dir, module)
        expected = _summary(ir)
        for key, value in expected.items():
            if summary.get(key) != value:
                _fail("ARTIFACT_SUMMARY_MISMATCH", f"{module}: index mismatch in {key}", "REJECT_ARTIFACT")
        if index["status"] == "ready":
            _require_bytecode_binding(out_dir, module, ir)
        elif ir.get("source_binding") != "disassembly_only":
            _fail("ARTIFACT_STATUS_MISMATCH", f"{module}: unbound index contains bytecode-bound IR", "REJECT_ARTIFACT")


def resolve(out_dir: str, target: str, *, _check_ready: bool = True) -> Dict[str, Any]:
    """Read one module/function from a validated artifact and state the next action."""
    out = _validated_out_dir(out_dir)
    if not isinstance(target, str) or not target:
        _fail("INVALID_TARGET", "target must be module or module::function", "REJECT_UNKNOWN_TARGET")
    parts = target.split("::")
    if len(parts) == 1:
        module, function, address = parts[0], None, None
    elif len(parts) == 2:
        module, function, address = parts[0], parts[1], None
    elif len(parts) == 3:
        address, module, function = parts
    else:
        _fail("INVALID_TARGET", "target must be module::function or address::module::function", "REJECT_UNKNOWN_TARGET")
    _safe_name(module)
    if function is not None:
        _safe_name(function, "function")
    if address is not None:
        address = _canonical_address(address, "target address",
                                     code="INVALID_TARGET",
                                     next_decision="REJECT_UNKNOWN_TARGET")
    index = _load_index(out)
    summaries = {m.get("module"): m for m in index["modules"] if isinstance(m, dict)}
    if module not in summaries:
        return {"resolved": False, "status": "not_found", "reason": "module not found",
                "module": module, "next_decision": "REJECT_UNKNOWN_TARGET"}
    ir = _load_module(out, module)
    expected_summary = _summary(ir)
    for key, value in expected_summary.items():
        if summaries[module].get(key) != value:
            _fail("ARTIFACT_SUMMARY_MISMATCH", f"{module}: index mismatch in {key}", "REJECT_ARTIFACT")
    if address is not None and ir.get("self_address") != address:
        return {"resolved": False, "status": "not_found", "reason": "address mismatch",
                "module": module, "next_decision": "REJECT_UNKNOWN_TARGET"}
    if _check_ready:
        _validate_index_bindings(out, index)
    if function is None:
        return {
            "resolved": True, "status": index["status"], "module": module,
            "self_address": ir["self_address"], "functions": [f["name"] for f in ir["functions"]],
            "source": ir.get("source"),
            "next_decision": "SELECT_V7_FUNCTION" if index["status"] == "ready" else "BYTECODE_BINDING_REQUIRED",
        }
    for item in ir["functions"]:
        if item.get("name") == function:
            return {
                "resolved": True, "status": index["status"], "module": module,
                "self_address": ir["self_address"], "function": function,
                "visibility": item["visibility"], "type_params": item["type_params"],
                "params": item["params"], "returns": item["returns"], "locals": item["locals"],
                "native": item.get("native", False), "blocks": item["blocks"],
                "num_blocks": len(item["blocks"]), "instruction_count": item.get("instruction_count", 0),
                "calls": item["calls"], "source": ir.get("source"),
                "source_binding": ir.get("source_binding"),
                "next_decision": "DISPATCH_V7_IR_CONSUMER" if index["status"] == "ready" else "BYTECODE_BINDING_REQUIRED",
            }
    return {"resolved": False, "status": "not_found", "reason": "function not found",
            "module": module, "function": function, "next_decision": "REJECT_UNKNOWN_TARGET"}


def verify(out_dir: str, source_dir: Optional[str] = None, *, sui_bin: Optional[str] = None,
           timeout: int = DEFAULT_TIMEOUT_SECONDS) -> Dict[str, Any]:
    """Verify index/IR consistency and optionally re-derive every source module."""
    out = _validated_out_dir(out_dir)
    index = _load_index(out)
    errors: List[str] = []
    summaries = {}
    for summary in index["modules"]:
        if not isinstance(summary, dict):
            errors.append("non-object module summary")
            continue
        try:
            module = _safe_name(summary.get("module"))
            if module in summaries:
                _fail("DUPLICATE_MODULE", module, "REJECT_ARTIFACT")
            ir = _load_module(out, module)
            expected = _summary(ir)
            for key, value in expected.items():
                if summary.get(key) != value:
                    errors.append(f"{module}: summary mismatch in {key}")
            names = [f.get("name") for f in ir["functions"]]
            if len(names) != len(set(names)):
                errors.append(f"{module}: duplicate function names")
            for function in ir["functions"]:
                if not function.get("blocks") and not function.get("native"):
                    errors.append(f"{module}::{function.get('name')}: missing blocks")
                for block in function.get("blocks", []):
                    for instruction in block.get("instructions", []):
                        if not isinstance(instruction.get("offset"), int) or not instruction.get("opcode"):
                            errors.append(f"{module}::{function.get('name')}: invalid instruction")
            if index["status"] == "ready":
                _require_bytecode_binding(out, module, ir)
            elif ir.get("source_binding") != "disassembly_only":
                _fail("ARTIFACT_STATUS_MISMATCH", f"{module}: unbound index contains bytecode-bound IR", "REJECT_ARTIFACT")
            summaries[module] = summary
            if source_dir is not None:
                source_path = Path(source_dir) / (module + ".mv")
                raw = _read_limited(source_path, MAX_MODULE_BYTES, "SOURCE_READ_FAILED")
                module_version(raw)
                if hashlib.sha256(raw).hexdigest() != ir.get("module_sha256"):
                    errors.append(f"{module}: source SHA-256 mismatch")
                fresh_text = disassemble_mv(str(source_path), sui_bin=sui_bin,
                                            timeout=timeout, raw=raw)
                if hashlib.sha256(fresh_text.encode("utf-8")).hexdigest() != ir.get("disassembly_sha256"):
                    errors.append(f"{module}: disassembly SHA-256 mismatch")
                fresh = parse_disassembly(fresh_text)
                for key in ("module", "self_address", "imports", "structs", "enums", "constants", "functions"):
                    if fresh[key] != ir[key]:
                        errors.append(f"{module}: re-derived {key} mismatch")
        except BindingError as exc:
            errors.append(f"{summary.get('module', '<unknown>')}: {exc.code}: {exc.message}")
    all_functions_resolve = True
    for summary in index["modules"]:
        if not isinstance(summary, dict):
            all_functions_resolve = False
            continue
        module = summary.get("module")
        if module not in summaries:
            all_functions_resolve = False
            continue
        for name in summary.get("function_names", []):
            try:
                if not resolve(out, f"{module}::{name}", _check_ready=False).get("resolved"):
                    all_functions_resolve = False
            except BindingError:
                all_functions_resolve = False
    cross_module: List[Dict[str, str]] = []
    identities: Dict[str, Dict[str, Any]] = {}
    for summary in index["modules"]:
        if isinstance(summary, dict):
            identity = (
                f"{_canonical_address(summary.get('self_address'), 'index self_address', code='ARTIFACT_SCHEMA_INVALID', next_decision='REJECT_ARTIFACT')}"
                f"::{summary.get('module')}"
            )
            identities[identity] = summary
    for module in summaries:
        ir = _load_module(out, module)
        imports_by_module, imports_by_alias = _import_identities(ir)
        for function in ir["functions"]:
            for call in function["calls"]:
                identity = _call_identity(ir, call, imports_by_module, imports_by_alias)
                target = identities.get(identity) if identity else None
                if target and call["function"] in target.get("function_names", []):
                    cross_module.append({
                        "from": f"{ir['self_address']}::{module}::{function['name']}",
                        "to": f"{identity}::{call['function']}",
                    })
    if index.get("module_count") != len(index["modules"]):
        errors.append("index module_count mismatch")
    actual_functions = sum(m.get("functions", 0) for m in index["modules"] if isinstance(m, dict))
    actual_edges = sum(m.get("call_edges", 0) for m in index["modules"] if isinstance(m, dict))
    if index.get("total_functions") != actual_functions:
        errors.append("index total_functions mismatch")
    if index.get("total_call_edges") != actual_edges:
        errors.append("index total_call_edges mismatch")
    if index.get("bytecode_versions") != {str(SUPPORTED_BYTECODE_VERSION): len(index["modules"])}:
        errors.append("index bytecode_versions mismatch")
    structurally_valid = not errors and all_functions_resolve
    ready = structurally_valid and index["status"] == "ready"
    proofs = {
        "status": "verified" if ready else ("unbound" if structurally_valid else "rejected"),
        "verified": ready,
        "ir_index_parses": True,
        "modules": len(index["modules"]),
        "bytecode_versions": index["bytecode_versions"],
        "total_functions": sum(m.get("functions", 0) for m in index["modules"] if isinstance(m, dict)),
        "total_call_edges": sum(m.get("call_edges", 0) for m in index["modules"] if isinstance(m, dict)),
        "all_declared_functions_resolve": all_functions_resolve,
        "cross_module_resolutions": cross_module[:8],
        "source_rederivation": source_dir is not None,
        "errors": errors,
        "next_decision": "DISPATCH_V7_IR_CONSUMER" if ready else ("BYTECODE_BINDING_REQUIRED" if structurally_valid else "REJECT_ARTIFACT"),
    }
    return proofs


def next_decision(out_dir: str) -> Dict[str, Any]:
    try:
        out = _validated_out_dir(out_dir)
        index = _load_index(out)
        proof = verify(out)
    except BindingError as exc:
        return {
            "status": "rejected", "modules": 0,
            "reader": {"entrypoint": "resolve", "artifact_pattern": "ir/<module>.json"},
            "next_decision": "REJECT_ARTIFACT", "error_code": exc.code,
            "message": exc.message,
        }
    valid_unbound = proof["status"] == "unbound"
    return {
        "status": index["status"] if proof["verified"] or valid_unbound else "rejected",
        "modules": index["module_count"],
        "reader": index["reader"],
        "next_decision": "READ_V7_IR" if proof["verified"] else proof["next_decision"],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    build_parser = sub.add_parser("build", help="disassemble and normalise a directory")
    build_parser.add_argument("src_dir")
    build_parser.add_argument("out_dir")
    build_parser.add_argument("--sui-bin", default=None)
    build_parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    build_parser.add_argument("--max-modules", type=int, default=MAX_MODULES)
    resolve_parser = sub.add_parser("resolve", help="read module::function IR")
    resolve_parser.add_argument("out_dir")
    resolve_parser.add_argument("target")
    verify_parser = sub.add_parser("verify", help="verify artifacts and optionally re-derive bytes")
    verify_parser.add_argument("out_dir")
    verify_parser.add_argument("--source-dir", default=None)
    verify_parser.add_argument("--sui-bin", default=None)
    verify_parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    decision_parser = sub.add_parser("decision", help="read the explicit next decision")
    decision_parser.add_argument("out_dir")
    args = parser.parse_args(argv)
    try:
        if args.mode == "build":
            result = build(args.src_dir, args.out_dir, sui_bin=args.sui_bin,
                           timeout=args.timeout, max_modules=args.max_modules)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0
        if args.mode == "resolve":
            result = resolve(args.out_dir, args.target)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result.get("resolved") else 3
        if args.mode == "verify":
            result = verify(args.out_dir, source_dir=args.source_dir,
                            sui_bin=args.sui_bin, timeout=args.timeout)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result.get("verified") else 1
        if args.mode == "decision":
            result = next_decision(args.out_dir)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result["next_decision"] in ("READ_V7_IR", "BYTECODE_BINDING_REQUIRED") else 1
        parser.error("unknown mode")
    except BindingError as exc:
        print(json.dumps(exc.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError) as exc:
        error = BindingError("READER_FAILURE", _bounded_text(str(exc)), "REJECT_ARTIFACT")
        print(json.dumps(error.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 1
    except Exception as exc:
        error = BindingError("READER_FAILURE", _bounded_text(str(exc)), "REJECT_ARTIFACT")
        print(json.dumps(error.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
