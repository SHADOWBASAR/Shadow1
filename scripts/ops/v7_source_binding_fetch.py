#!/usr/bin/env python3
"""Fetch real Sui Move package bytes for the bounded v7 IR reader.

The fetcher is read-only with respect to the chain and performs no transaction.
It retrieves module bytes (and optional disassembly) through Sui GraphQL,
validates every module before publishing package_index.json, and rejects
unsupported bytecode by default. Output is a source directory for
v7_source_binding_ir.py:

    GraphQL -> validated .mv/.asm -> package_index.json -> IR build

Pagination, response size, module count, module bytes, and member count are
bounded. A failed page or invalid module never becomes a successful partial
package index.

The output directory is validated against an allowed root before any write
(and before the first GraphQL call): the root is the explicit --out-root /
allowed_root argument, then $V7_FETCH_OUT_ROOT, then the invocation
directory. Absolute, relative, and symlink escapes outside that root are
rejected without creating a single directory.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

EP = os.environ.get("SUI_GRAPHQL", "https://graphql.mainnet.sui.io/graphql")
MAGIC = b"\xa1\x1c\xeb\x0b"
SUPPORTED_BYTECODE_VERSION = 7
SCHEMA_VERSION = 1
INDEX_KIND = "shadow.v7_source_binding.package"
MAX_RESPONSE_BYTES = 96 * 1024 * 1024
MAX_MODULE_BYTES = 32 * 1024 * 1024
MAX_DISASSEMBLY_BYTES = 64 * 1024 * 1024
MAX_PACKAGE_BYTES = 512 * 1024 * 1024
MAX_MODULES = 512
MAX_PAGES = 128
MAX_MEMBERS = 20000
DEFAULT_TIMEOUT = 90
OUT_ROOT_ENV = "V7_FETCH_OUT_ROOT"
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_ADDRESS = re.compile(r"^(?:0[xX])?[0-9a-fA-F]+$")

MODULES_Q = """
query Mods($addr: SuiAddress!, $first: Int!, $after: String) {
  object(address: $addr) {
    asMovePackage {
      address version digest
      modules(first: $first, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { name fileFormatVersion bytes disassembly
                functions(first: 50) { pageInfo { hasNextPage endCursor } nodes { name visibility } }
                structs(first: 50) { pageInfo { hasNextPage endCursor } nodes { name } } }
      }
    }
  }
}
"""

FNS_Q = """
query Fns($addr: SuiAddress!, $mod: String!, $first: Int!, $after: String) {
  object(address: $addr) { asMovePackage { module(name: $mod) {
    functions(first: $first, after: $after) { pageInfo { hasNextPage endCursor } nodes { name visibility } }
    structs(first: $first, after: $after) { pageInfo { hasNextPage endCursor } nodes { name } }
  } } }
}
"""


class FetchError(ValueError):
    """A machine-readable fetch/validation rejection."""

    def __init__(self, code: str, message: str, next_decision: str = "REJECT_INPUT"):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_decision = next_decision

    def as_dict(self) -> Dict[str, Any]:
        return {"status": "error", "error_code": self.code, "message": self.message,
                "next_decision": self.next_decision}


def _fail(code: str, message: str, next_decision: str = "REJECT_INPUT") -> None:
    raise FetchError(code, message, next_decision)


def _short(value: Any, limit: int = 800) -> str:
    text = str(value).replace("\x00", "\\0")
    return text if len(text) <= limit else text[:limit] + "..."


def _name(value: Any, field: str = "module") -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        _fail("UNSAFE_NAME", f"invalid {field} name: {value!r}")
    return value


def _normalize_address(value: Any) -> str:
    if not isinstance(value, str) or not _ADDRESS.fullmatch(value):
        _fail("INVALID_ADDRESS", f"invalid Sui package address: {value!r}")
    digits = value[2:] if value.lower().startswith("0x") else value
    if len(digits) > 64:
        _fail("INVALID_ADDRESS", "Sui package address exceeds 32 bytes")
    return "0x" + (digits.lstrip("0").lower() or "0")


def _validate_out_dir(outdir: str | os.PathLike, allowed_root: Optional[str] = None) -> Path:
    """Resolve the output directory and require it strictly below an allowed root.

    Root precedence: the explicit argument, then $OUT_ROOT_ENV, then the
    invocation directory (the same convention the G0 manifest validator uses
    for its local write paths).  Everything is resolved before any write, so
    absolute, relative, and symlink escapes outside the root are rejected
    without creating a single directory.
    """
    if outdir is None:
        _fail("INVALID_OUT_DIR", "output directory must be a non-empty path")
    try:
        raw = os.fspath(outdir)
    except TypeError:
        _fail("INVALID_OUT_DIR", "output directory must be a path-like value")
    if not isinstance(raw, str) or not raw.strip() or "\0" in raw:
        _fail("INVALID_OUT_DIR", "output directory must be a non-empty NUL-free path string")
    root_raw: Optional[str]
    if allowed_root is not None:
        if not isinstance(allowed_root, str) or not allowed_root.strip() or "\0" in allowed_root:
            _fail("INVALID_OUT_DIR", "allowed output root must be a non-empty NUL-free string")
        root_raw = allowed_root
    else:
        env_root = os.environ.get(OUT_ROOT_ENV)
        root_raw = env_root if env_root is not None and env_root.strip() else None
    root_real = os.path.realpath(root_raw if root_raw is not None else os.getcwd())
    if not os.path.isdir(root_real):
        _fail("INVALID_OUT_DIR", f"allowed output root is not a directory: {root_real}")
    raw_path = raw if os.path.isabs(raw) else os.path.join(root_real, raw)
    candidate = os.path.realpath(raw_path)
    root_cmp = os.path.normcase(root_real)
    try:
        common = os.path.normcase(os.path.commonpath([root_real, candidate]))
    except ValueError:
        _fail("OUT_DIR_OUTSIDE_ROOT",
              f"output directory must stay below the allowed root {root_real}")
    if common != root_cmp or os.path.normcase(candidate) == root_cmp:
        _fail("OUT_DIR_OUTSIDE_ROOT",
              f"output directory must name a directory strictly below {root_real}")
    if os.path.exists(candidate) and not os.path.isdir(candidate):
        _fail("INVALID_OUT_DIR", f"output path exists and is not a directory: {candidate}")
    return Path(candidate)


def _version(raw: bytes, require_v7: bool = True) -> int:
    if len(raw) < 5:
        _fail("TRUNCATED_MODULE", "module is shorter than the five-byte Move header")
    if raw[:4] != MAGIC:
        _fail("BAD_MAGIC", f"unexpected Move magic {raw[:4].hex()!r}")
    version = raw[4]  # Move stores the format version in one byte, not uint32.
    if require_v7 and version != SUPPORTED_BYTECODE_VERSION:
        _fail("UNSUPPORTED_BYTECODE_VERSION",
              f"bytecode v{version} is unsupported; fetch requires v7",
              "KEEP_TOOL_BOUNDARY")
    return version


def post(query: str, variables: Dict[str, Any], *, endpoint: Optional[str] = None,
         timeout: int = DEFAULT_TIMEOUT) -> Dict[str, Any]:
    """Execute one bounded GraphQL POST and return its data object."""
    url = endpoint or EP
    try:
        timeout = max(1, min(int(timeout), 300))
    except (TypeError, ValueError):
        _fail("INVALID_TIMEOUT", "GraphQL timeout must be an integer")
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        _fail("GRAPHQL_UNREACHABLE", _short(exc), "RETRY_OR_REJECT_SOURCE")
    if len(raw) > MAX_RESPONSE_BYTES:
        _fail("GRAPHQL_RESPONSE_TOO_LARGE", "GraphQL response exceeds the configured bound")
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        _fail("GRAPHQL_JSON_INVALID", _short(exc), "REJECT_SOURCE")
    if not isinstance(document, dict):
        _fail("GRAPHQL_JSON_INVALID", "GraphQL response is not an object", "REJECT_SOURCE")
    if document.get("errors"):
        _fail("GRAPHQL_ERRORS", _short(document["errors"], 1500), "REJECT_SOURCE")
    data = document.get("data")
    if not isinstance(data, dict):
        _fail("GRAPHQL_DATA_MISSING", "GraphQL response has no data object", "REJECT_SOURCE")
    return data


def _package(data: Dict[str, Any]) -> Dict[str, Any]:
    try:
        package = data["object"]["asMovePackage"]
    except (KeyError, TypeError):
        _fail("PACKAGE_NOT_FOUND", "GraphQL object is not a Move package", "REJECT_SOURCE")
    if not isinstance(package, dict):
        _fail("PACKAGE_NOT_FOUND", "GraphQL object is not a Move package", "REJECT_SOURCE")
    return package


def _page_info(connection: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    if not isinstance(connection, dict) or not isinstance(connection.get("nodes"), list):
        _fail("GRAPHQL_SCHEMA_INVALID", "connection has no nodes list", "REJECT_SOURCE")
    info = connection.get("pageInfo")
    if not isinstance(info, dict) or not isinstance(info.get("hasNextPage"), bool):
        _fail("GRAPHQL_SCHEMA_INVALID", "connection has no valid pageInfo", "REJECT_SOURCE")
    cursor = info.get("endCursor")
    if info["hasNextPage"] and (not isinstance(cursor, str) or not cursor):
        _fail("GRAPHQL_CURSOR_MISSING", "hasNextPage without endCursor", "REJECT_SOURCE")
    return info["hasNextPage"], cursor


def _member_names(connection: Dict[str, Any], kind: str) -> Tuple[List[str], bool, Optional[str]]:
    has_next, cursor = _page_info(connection)
    names: List[str] = []
    for node in connection["nodes"]:
        if not isinstance(node, dict):
            _fail("GRAPHQL_SCHEMA_INVALID", f"{kind} node is not an object", "REJECT_SOURCE")
        names.append(_name(node.get("name"), kind[:-1]))
    if len(names) > MAX_MEMBERS:
        _fail("MEMBER_LIMIT_EXCEEDED", f"{kind} exceeds the configured bound")
    if len(names) != len(set(names)):
        _fail("DUPLICATE_MEMBER", f"duplicate name within one {kind} page", "REJECT_SOURCE")
    return names, has_next, cursor


def _extend_unique(result: List[str], names: List[str], kind: str) -> None:
    seen = set(result)
    for name in names:
        if name in seen:
            _fail("DUPLICATE_MEMBER", f"duplicate {kind} name across pages: {name}", "REJECT_SOURCE")
        seen.add(name)
        result.append(name)


def page_fns(addr: str, mod: str, kind: str, *,
             post_func: Optional[Callable[[str, Dict[str, Any]], Dict[str, Any]]] = None,
             max_pages: int = MAX_PAGES) -> List[str]:
    """Read all pages of a module's functions or structs, with a hard bound."""
    if kind not in ("functions", "structs"):
        _fail("INVALID_MEMBER_KIND", "kind must be functions or structs")
    _name(mod)
    requested_address = _normalize_address(addr)
    request = post_func or post
    result: List[str] = []
    after: Optional[str] = None
    for _ in range(max_pages):
        data = request(FNS_Q, {"addr": requested_address, "mod": mod, "first": 50, "after": after})
        package = _package(data)
        module = package.get("module")
        if not isinstance(module, dict):
            _fail("MODULE_NOT_FOUND", f"module disappeared while paginating: {mod}", "REJECT_SOURCE")
        names, has_next, cursor = _member_names(module.get(kind), kind)
        _extend_unique(result, names, kind)
        if len(result) > MAX_MEMBERS:
            _fail("MEMBER_LIMIT_EXCEEDED", f"{kind} exceeds the configured bound")
        if not has_next:
            return result
        after = cursor
    _fail("PAGE_LIMIT_EXCEEDED", f"{kind} pagination exceeded {max_pages} pages", "REJECT_SOURCE")


def _remaining_members(addr: str, module: str, kind: str, initial: Dict[str, Any],
                       request: Callable[[str, Dict[str, Any]], Dict[str, Any]],
                       max_pages: int) -> List[str]:
    names, has_next, cursor = _member_names(initial, kind)
    if not has_next:
        return names
    # The initial page was already consumed; continue from its cursor rather
    # than duplicating the first 50 entries.
    after = cursor
    pages = 1
    while has_next:
        if pages >= max_pages:
            _fail("PAGE_LIMIT_EXCEEDED", f"{kind} pagination exceeded {max_pages} pages", "REJECT_SOURCE")
        data = request(FNS_Q, {"addr": addr, "mod": module, "first": 50, "after": after})
        package = _package(data)
        node = package.get("module")
        if not isinstance(node, dict):
            _fail("MODULE_NOT_FOUND", f"module disappeared while paginating: {module}", "REJECT_SOURCE")
        more, has_next, cursor = _member_names(node.get(kind), kind)
        _extend_unique(names, more, kind)
        if len(names) > MAX_MEMBERS:
            _fail("MEMBER_LIMIT_EXCEEDED", f"{kind} exceeds the configured bound")
        after = cursor
        pages += 1
    return names


def _decode_module(node: Dict[str, Any], require_v7: bool) -> Tuple[str, bytes, int, Optional[str]]:
    name = _name(node.get("name"))
    encoded = node.get("bytes")
    if not isinstance(encoded, str) or not encoded:
        _fail("BYTECODE_MISSING", f"{name} has no base64 bytecode", "REJECT_SOURCE")
    try:
        raw = base64.b64decode(encoded.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        _fail("BYTECODE_BASE64_INVALID", f"{name}: {_short(exc)}", "REJECT_SOURCE")
    if len(raw) > MAX_MODULE_BYTES:
        _fail("MODULE_TOO_LARGE", f"{name} exceeds the module byte bound")
    version = _version(raw, require_v7=require_v7)
    declared = node.get("fileFormatVersion")
    if declared is not None:
        try:
            declared_int = int(declared)
        except (TypeError, ValueError):
            _fail("VERSION_METADATA_INVALID", f"{name}: invalid fileFormatVersion", "REJECT_SOURCE")
        if declared_int != version:
            _fail("VERSION_MISMATCH", f"{name}: metadata v{declared_int} != bytes v{version}", "REJECT_SOURCE")
    disassembly = node.get("disassembly")
    if disassembly is not None:
        if not isinstance(disassembly, str):
            _fail("DISASSEMBLY_INVALID", f"{name}: disassembly is not text", "REJECT_SOURCE")
        if len(disassembly.encode("utf-8")) > MAX_DISASSEMBLY_BYTES:
            _fail("DISASSEMBLY_TOO_LARGE", f"{name} exceeds the disassembly bound")
    return name, raw, version, disassembly


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _write_json(path: Path, value: Dict[str, Any]) -> None:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=str(path.parent),
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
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


def _managed_package_modules(index_path: Path) -> set:
    try:
        value = json.loads(index_path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or not isinstance(value.get("modules"), list):
            return set()
        return {m["name"] for m in value["modules"]
                if isinstance(m, dict) and isinstance(m.get("name"), str)
                and _NAME.fullmatch(m["name"])}
    except (OSError, ValueError, TypeError):
        return set()


def _commit(staging: Path, output: Path, index: Dict[str, Any]) -> None:
    """Replace managed sources and publish the index last, preserving other files."""
    output.mkdir(parents=True, exist_ok=True)
    old_modules = _managed_package_modules(output / "package_index.json")
    new_modules = {m["name"] for m in index["modules"]}
    new_asm = {m["name"] for m in index["modules"] if m.get("disassembly_present")}
    for directory in ("bytecode_modules", "disassembled"):
        source = staging / directory
        if not source.exists():
            continue
        for path in source.iterdir():
            if path.is_file():
                destination = output / directory / path.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                temporary = destination.with_name(destination.name + ".tmp")
                shutil.copyfile(path, temporary)
                os.replace(temporary, destination)
    # Only names explicitly owned by the prior package index are removable.
    # Unrelated files and unmanaged stale files are never recursively deleted.
    for name in sorted(old_modules):
        if name not in new_modules:
            try:
                (output / "bytecode_modules" / (name + ".mv")).unlink()
            except FileNotFoundError:
                pass
        if name not in new_asm:
            try:
                (output / "disassembled" / (name + ".mv.asm")).unlink()
            except FileNotFoundError:
                pass
    _write_json(output / "package_index.json", index)


def fetch_package(addr: str, outdir: str, *, require_v7: bool = True,
                  max_modules: int = MAX_MODULES, max_pages: int = MAX_PAGES,
                  timeout: int = DEFAULT_TIMEOUT,
                  post_func: Optional[Callable[[str, Dict[str, Any]], Dict[str, Any]]] = None,
                  allowed_root: Optional[str] = None) -> Dict[str, Any]:
    """Fetch and validate a complete package before writing its source index.

    ``outdir`` must resolve strictly below ``allowed_root`` (falling back to
    $V7_FETCH_OUT_ROOT and then the invocation directory) and is validated
    before the first GraphQL call and before any write.
    """
    requested_address = _normalize_address(addr)
    output = _validate_out_dir(outdir, allowed_root)
    try:
        max_modules = max(1, min(int(max_modules), MAX_MODULES))
        max_pages = max(1, min(int(max_pages), MAX_PAGES))
    except (TypeError, ValueError):
        _fail("INVALID_LIMIT", "module/page limits must be integers")
    request = post_func or (lambda query, variables: post(query, variables, timeout=timeout))
    modules: List[Dict[str, Any]] = []
    package_meta: Optional[Dict[str, Any]] = None
    after: Optional[str] = None
    total_bytes = 0
    for page in range(max_pages):
        data = request(MODULES_Q, {"addr": requested_address, "first": 50, "after": after})
        package = _package(data)
        response_address = package.get("address")
        if not response_address or not package.get("digest"):
            _fail("PACKAGE_METADATA_MISSING", "package address/digest is missing", "REJECT_SOURCE")
        normalized_response = _normalize_address(response_address)
        if normalized_response != requested_address:
            _fail("PACKAGE_ADDRESS_MISMATCH",
                  f"requested {requested_address}, received {normalized_response}", "REJECT_SOURCE")
        current_meta = {"address": normalized_response, "version": package.get("version"),
                        "digest": package.get("digest")}
        if package_meta is not None and current_meta != package_meta:
            _fail("PACKAGE_IDENTITY_CHANGED", "package identity changed across pages", "REJECT_SOURCE")
        package_meta = current_meta
        connection = package.get("modules")
        has_next, cursor = _page_info(connection)
        if not connection["nodes"] and not modules:
            _fail("PACKAGE_EMPTY", "Move package contains no modules", "REJECT_SOURCE")
        for node in connection["nodes"]:
            if not isinstance(node, dict):
                _fail("GRAPHQL_SCHEMA_INVALID", "module node is not an object", "REJECT_SOURCE")
            if len(modules) >= max_modules:
                _fail("MODULE_LIMIT_EXCEEDED", f"package exceeds {max_modules} modules", "REJECT_SOURCE")
            name, raw, version, disassembly = _decode_module(node, require_v7)
            if any(item["name"] == name for item in modules):
                _fail("DUPLICATE_MODULE", f"duplicate module {name}", "REJECT_SOURCE")
            total_bytes += len(raw)
            if total_bytes > MAX_PACKAGE_BYTES:
                _fail("PACKAGE_TOO_LARGE", "package bytecode exceeds the configured bound", "REJECT_SOURCE")
            functions = _remaining_members(requested_address, name, "functions", node.get("functions"), request, max_pages)
            structs = _remaining_members(requested_address, name, "structs", node.get("structs"), request, max_pages)
            modules.append({
                "name": name, "raw": raw, "version": version, "disassembly": disassembly,
                "functions": functions, "structs": structs,
                "sha256": hashlib.sha256(raw).hexdigest(),
            })
        if not has_next:
            break
        if len(modules) >= max_modules:
            _fail("MODULE_LIMIT_EXCEEDED", "more modules exist beyond the configured bound", "REJECT_SOURCE")
        after = cursor
    else:
        _fail("PAGE_LIMIT_EXCEEDED", f"module pagination exceeded {max_pages} pages", "REJECT_SOURCE")
    if not modules or package_meta is None:
        _fail("PACKAGE_EMPTY", "Move package contains no modules", "REJECT_SOURCE")

    output.parent.mkdir(parents=True, exist_ok=True)
    # No destination file is touched until every network page and module has
    # passed validation. The temporary directory is always isolated.
    with tempfile.TemporaryDirectory(prefix=".v7-fetch-", dir=str(output.parent)) as temp:
        staging = Path(temp)
        index_modules = []
        for module in modules:
            name = module["name"]
            raw = module["raw"]
            _write_bytes(staging / "bytecode_modules" / (name + ".mv"), raw)
            if module["disassembly"]:
                _write_bytes(staging / "disassembled" / (name + ".mv.asm"),
                             module["disassembly"].encode("utf-8"))
            index_modules.append({
                "name": name,
                "fileFormatVersion": module["version"],
                "bytecode_version": module["version"],
                "bytecode_version_byte": module["version"],
                "bytecode_bytes": len(raw),
                "sha256": module["sha256"],
                "functions": module["functions"],
                "structs": module["structs"],
                "disassembly_present": bool(module["disassembly"]),
            })
        all_v7 = all(module["version"] == SUPPORTED_BYTECODE_VERSION for module in modules)
        index: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "kind": INDEX_KIND,
            "status": "fetched" if all_v7 else "fetched_unsupported",
            "address": package_meta["address"],
            "version": package_meta.get("version"),
            "digest": package_meta["digest"],
            "module_count": len(index_modules),
            "modules": index_modules,
            "source": {"kind": "sui_graphql", "read_only": True},
            "next_decision": "RUN_V7_IR_BUILD" if all_v7 else "REJECT_UNSUPPORTED_BYTECODE",
        }
        _write_json(staging / "package_index.json", index)
        _commit(staging, output, index)
    return index


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address")
    parser.add_argument("outdir")
    parser.add_argument("--max-modules", type=int, default=MAX_MODULES)
    parser.add_argument("--max-pages", type=int, default=MAX_PAGES)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--out-root", default=None,
                        help="allowed output root (default: $%s, then the invocation directory)" % OUT_ROOT_ENV)
    parser.add_argument("--allow-non-v7", action="store_true",
                        help="fetch metadata for other versions; IR build still rejects them")
    args = parser.parse_args(argv)
    try:
        index = fetch_package(args.address, args.outdir, require_v7=not args.allow_non_v7,
                              max_modules=args.max_modules, max_pages=args.max_pages,
                              timeout=args.timeout, allowed_root=args.out_root)
        print(json.dumps({
            "status": index["status"], "package": index["address"],
            "version": index["version"], "digest": index["digest"],
            "modules": index["module_count"],
            "versions": sorted({str(m["bytecode_version"]) for m in index["modules"]}),
            "total_functions": sum(len(m["functions"]) for m in index["modules"]),
            "next_decision": index["next_decision"],
        }, indent=2, sort_keys=True))
        return 0 if index["status"] == "fetched" else 1
    except FetchError as exc:
        print(json.dumps(exc.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError) as exc:
        error = FetchError("FETCH_FAILURE", _short(exc), "REJECT_SOURCE")
        print(json.dumps(error.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 1
    except Exception as exc:
        error = FetchError("FETCH_FAILURE", _short(exc), "REJECT_SOURCE")
        print(json.dumps(error.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
