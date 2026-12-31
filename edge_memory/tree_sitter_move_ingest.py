#!/usr/bin/env python3
"""PKG-150 Tree-Sitter Move -> Ladybug AST/CFG/CPG ingest for VM1 and VM2.

Syntax produces only syntax facts (AstNode/AST_CHILD and explicitly unverified
function-scope CfgBlock records).  Resolved CPG_CALLS, CFG_NEXT and TaintFlow
are accepted exclusively from separately grounded compiler/IR/Skry/MoveScanner
evidence.  No call target, control-flow edge or taint flow is inferred from a
Tree-Sitter tree or the structural fallback.
"""
from __future__ import annotations

import argparse
import contextvars
import ctypes
import gc
import time
import hashlib
import json
import os
import platform
import re
import sys
import tempfile
import threading
import warnings
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence

from edge_memory.ladybug_graph_engine import (
    LADYBUG_GROUNDED_DEPTH_TOOLS,
    LADYBUG_GROUNDED_TAINT_TOOLS,
    LadybugGraphEngine,
)
from scripts.indexing.move_tree_sitter_probe import (
    CANONICAL_MOVE_GRAMMAR,
    MoveTreeSitterUnavailable,
    build_language as _probe_build_language,
    build_parser,
    grammar_candidates,
    load_grammar_library,
    tree_sitter_runtime_version,
)
from scripts.ops.monotonic_bus_and_lbug_sync import private_flock

DEFAULT_MOVE_GRAMMAR = Path(CANONICAL_MOVE_GRAMMAR)
DEFAULT_LADYBUG_DB = Path("/srv/shadow/prod/data/memory/ladybug_cpg_v27.lbug")
DEFAULT_IPC_ROOT = Path("/srv/shadow/prod/ipc")
GROUNDED_EVIDENCE_TOOLS = {
    "compiler",
    "move_compiler",
    "move-bytecode",
    "move_bytecode",
    "movescanner",
    "move-scanner",
    "skry",
    "movy",
    "revela",
    # PKG-160 P1-A2: align with the central grounded taint/depth contract
    # (TreeTrace/IR are grounded taint sources; see ladybug_graph_engine).
    "treetrace",
    "tree-tracer",
    "tree_tracer",
    "ir",
    "movy-ir",
}
RESOLVED_CALL_STATUSES = {
    "resolved",
    "compiler_resolved",
    "ir_resolved",
    "bytecode_resolved",
}

# Ladybug permits one writer.  The thread lock also covers Windows (where
# private_flock is intentionally a no-op), while the context variable makes
# the outer loop lock and ingest's inner lock re-entrant instead of
# self-deadlocking on a second flock descriptor.
_LADYBUG_THREAD_LOCK = threading.RLock()
_LADYBUG_LOCK_DEPTH: contextvars.ContextVar[int] = contextvars.ContextVar(
    "shadow_ladybug_lock_depth", default=0
)


@contextmanager
def ladybug_writer_lock(lock_root: Path | str, *, timeout_secs: float | None = None, retry_interval_secs: float = 0.1):
    """Serialize writers; finite timeouts use bounded non-blocking retries.

    A missing timeout preserves the original blocking adapter contract for
    legacy callers. Production write batches pass a finite timeout explicitly.
    """
    # PKG161-CODERABBIT: the thread-lock wait is part of the timeout budget
    # (deadline computed BEFORE acquiring; blocking mode unchanged).
    legacy_blocking = timeout_secs is None
    deadline = None if legacy_blocking else time.monotonic() + max(0.0, float(timeout_secs))
    if legacy_blocking:
        _LADYBUG_THREAD_LOCK.acquire()
    else:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not _LADYBUG_THREAD_LOCK.acquire(timeout=max(0.0, remaining)):
            yield False
            return
    try:
        if _LADYBUG_LOCK_DEPTH.get() > 0:
            yield True
            return
        while True:
            with private_flock(Path(lock_root), "ladybug_cpg_v27.write.lock", blocking=legacy_blocking) as acquired:
                if acquired:
                    token = _LADYBUG_LOCK_DEPTH.set(1)
                    try:
                        yield True
                    finally:
                        _LADYBUG_LOCK_DEPTH.reset(token)
                        gc.collect()
                    return
            if legacy_blocking or time.monotonic() >= deadline:
                yield False
                return
            time.sleep(max(0.01, float(retry_interval_secs)))
    finally:
        _LADYBUG_THREAD_LOCK.release()


@dataclass(frozen=True)
class FunctionSpan:
    name: str
    fun_start: int
    end: int
    line: int
    visibility: str
    is_entry: bool


@dataclass(frozen=True)
class ModuleSpan:
    module_id: str
    start: int
    end: int
    line: int
    functions: tuple[FunctionSpan, ...]


@dataclass(frozen=True)
class _SourceSnapshot:
    source: Path
    relative: str
    digest: str
    path: Path


class MoveTreeSitterParseError(MoveTreeSitterUnavailable):
    """Raised when a real parser returns no tree or a tree with ERROR nodes."""


class MoveTreeSitterSourceChanged(MoveTreeSitterUnavailable):
    """Raised when a source no longer matches its validated disk snapshot."""


def _utc_now() -> str:
    import time

    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def validate_grammar_architecture(
    grammar_path: Path | str, *, host_machine: Optional[str] = None
) -> dict[str, Any]:
    """Validate ELF/PE class, endianness, shared-object type and host machine."""
    path = Path(grammar_path).resolve()
    raw = path.read_bytes()
    if len(raw) < 64:
        raise MoveTreeSitterUnavailable(f"grammar binary is too small: {path}")
    machine = (host_machine or platform.machine()).lower()
    expected_by_host = {
        "x86_64": 62,
        "amd64": 62,
        "aarch64": 183,
        "arm64": 183,
    }
    expected = expected_by_host.get(machine)
    if expected is None:
        raise MoveTreeSitterUnavailable(f"unsupported host architecture: {machine}")
    if raw[:4] == b"\x7fELF":
        if raw[4] != 2 or raw[5] != 1:
            raise MoveTreeSitterUnavailable("Move grammar must be a 64-bit little-endian ELF shared object")
        e_type = int.from_bytes(raw[16:18], "little")
        e_machine = int.from_bytes(raw[18:20], "little")
        if e_type != 3:
            raise MoveTreeSitterUnavailable(f"Move grammar ELF is not ET_DYN (e_type={e_type})")
        if e_machine != expected:
            raise MoveTreeSitterUnavailable(
                f"Move grammar architecture mismatch: ELF e_machine={e_machine}, host={machine} ({expected})"
            )
        return {
            "status": "OK",
            "format": "ELF64_LSB_ET_DYN",
            "e_machine": e_machine,
            "host_machine": machine,
            "size_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    if raw[:2] == b"MZ":
        pe_offset = int.from_bytes(raw[0x3C:0x40], "little")
        if pe_offset + 6 > len(raw) or raw[pe_offset:pe_offset + 4] != b"PE\0\0":
            raise MoveTreeSitterUnavailable("invalid PE grammar header")
        pe_machine = int.from_bytes(raw[pe_offset + 4:pe_offset + 6], "little")
        expected_pe = 0x8664 if expected == 62 else 0xAA64
        if pe_machine != expected_pe:
            raise MoveTreeSitterUnavailable(
                f"Move grammar PE architecture mismatch: machine={pe_machine:#x}, host={machine}"
            )
        return {
            "status": "OK",
            "format": "PE64",
            "e_machine": pe_machine,
            "host_machine": machine,
            "size_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    raise MoveTreeSitterUnavailable(f"unsupported grammar binary format for {path}")


def _semantic_version(value: Any) -> tuple[int, int, int]:
    if isinstance(value, (tuple, list)) and len(value) >= 3:
        parts = value[:3]
    elif isinstance(value, str):
        parts = value.lstrip("v").split(".")[:3]
    else:
        raise MoveTreeSitterUnavailable("Move grammar exposes no valid semantic_version")
    try:
        version = tuple(int(part) for part in parts)
    except (TypeError, ValueError) as exc:
        raise MoveTreeSitterUnavailable(f"invalid Move grammar semantic_version: {value!r}") from exc
    if len(version) != 3 or any(part < 0 for part in version):
        raise MoveTreeSitterUnavailable(f"invalid Move grammar semantic_version: {value!r}")
    return version  # type: ignore[return-value]


def build_language(tree_sitter_module: Any, pointer: int) -> tuple[Any, str, list[str]]:
    """Construct Language from the native ``TSLanguage*`` without a capsule detour.

    The VM grammars export ``tree_sitter_move`` as a C function returning a
    raw pointer.  Current py-tree-sitter accepts a ``ctypes.c_void_p``
    directly; older runtimes retain the probe's capsule/int fallbacks.
    """
    notes: list[str] = []
    raw_pointer = pointer if isinstance(pointer, ctypes.c_void_p) else ctypes.c_void_p(pointer)
    try:
        return tree_sitter_module.Language(raw_pointer), "ctypes-c_void_p", notes
    except Exception as exc:
        notes.append("c_void_p construction failed: " + type(exc).__name__ + ": " + str(exc))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return tree_sitter_module.Language(pointer), "int-pointer-deprecated", notes
    except Exception as exc:
        notes.append("int-pointer construction failed: " + type(exc).__name__ + ": " + str(exc))
    try:
        language, construction, fallback_notes = _probe_build_language(tree_sitter_module, pointer)
        notes.extend(fallback_notes)
        return language, construction, notes
    except Exception as exc:
        notes.append("probe fallback construction failed: " + type(exc).__name__ + ": " + str(exc))
    raise MoveTreeSitterUnavailable(
        "tree_sitter.Language rejected the raw grammar pointer: " + "; ".join(notes)
    )


def _load_move_parser_candidate(selected: Path, tree_sitter: Any) -> tuple[Any, dict[str, Any]]:
    """Load and validate one concrete grammar candidate."""
    architecture = validate_grammar_architecture(selected)
    pointer, load_info = load_grammar_library(selected)
    language, construction, notes = build_language(tree_sitter, pointer)
    abi_value = getattr(language, "abi_version", None)
    if abi_value is None:
        abi_value = getattr(language, "version", None)
    try:
        abi = int(abi_value)
    except (TypeError, ValueError) as exc:
        raise MoveTreeSitterUnavailable("Move grammar exposes no valid Tree-Sitter ABI") from exc
    minimum = int(getattr(tree_sitter, "MIN_COMPATIBLE_LANGUAGE_VERSION", 13))
    current = int(getattr(tree_sitter, "LANGUAGE_VERSION", 15))
    if not minimum <= abi <= current:
        raise MoveTreeSitterUnavailable(
            f"Move grammar Tree-Sitter ABI {abi} is outside runtime range {minimum}..{current}"
        )
    semantic_value = getattr(language, "semantic_version", None)
    semantic = _semantic_version(semantic_value) if semantic_value is not None else None
    raw_name = getattr(language, "name", None)
    grammar_name = str(raw_name) if raw_name is not None else ""
    if raw_name is not None and grammar_name.lower() != "move":
        raise MoveTreeSitterUnavailable(f"unexpected grammar name: {grammar_name}")
    parser = build_parser(tree_sitter, language)
    snapshot = load_info.get("snapshot") or {}
    return parser, {
        "status": "TREE_SITTER_MOVE_VALIDATED",
        "path": str(selected),
        "sha256": snapshot.get("sha256") or architecture["sha256"],
        "size_bytes": snapshot.get("size_bytes") or architecture["size_bytes"],
        "architecture": architecture,
        "tree_sitter_runtime": tree_sitter_runtime_version(tree_sitter),
        "tree_sitter_abi": abi,
        "tree_sitter_abi_supported": [minimum, current],
        "grammar_semantic_version": (
            ".".join(str(v) for v in semantic)
            if semantic is not None
            else f"abi_{abi}_unversioned"
        ),
        "grammar_name": grammar_name or "move",
        "language_construction": construction,
        "language_notes": notes,
    }


def load_move_parser(grammar_path: Path | str | None = None) -> tuple[Any, dict[str, Any]]:
    """Load the first fully validated Move grammar, never a silent fallback.

    Explicit paths remain authoritative.  Otherwise the same environment,
    worktree and configured candidates as the PKG148 probe are tried, but
    with the PKG151 raw-pointer ABI15 constructor.  Every rejected candidate
    remains visible in the returned/raised diagnostics.
    """
    try:
        import tree_sitter
    except ImportError as exc:
        raise MoveTreeSitterUnavailable("tree_sitter Python module is unavailable") from exc

    explicit = grammar_path is not None
    if explicit:
        selected = Path(grammar_path).resolve()  # type: ignore[arg-type]
        candidates = [{
            "path": str(selected),
            "exists": selected.is_file(),
            "source_hint": "explicit grammar path",
        }]
    else:
        candidates = grammar_candidates(Path(__file__).resolve().parents[1])
    checked: list[dict[str, Any]] = []
    errors: list[str] = []
    for original in candidates:
        candidate = dict(original)
        selected = Path(str(candidate["path"])).resolve()
        candidate["path"] = str(selected)
        try:
            if not selected.is_file():
                raise MoveTreeSitterUnavailable(f"grammar path does not exist: {selected}")
            parser, info = _load_move_parser_candidate(selected, tree_sitter)
            candidate["load_verified"] = True
            candidate["compatibility_verified"] = True
            checked.append(candidate)
            info["grammar_candidates_checked"] = checked + [
                dict(item) for item in candidates[len(checked):]
            ]
            info["grammar_rejection_reasons"] = list(errors)
            info["grammar_fallback_used"] = bool(errors)
            return parser, info
        except Exception as exc:
            reason = f"{selected}: {type(exc).__name__}: {' '.join(str(exc).split())[:500]}"
            candidate["load_error"] = reason
            checked.append(candidate)
            errors.append(reason)
            if explicit:
                break
    error = MoveTreeSitterUnavailable(
        "no usable Move grammar candidate; " + "; ".join(errors)
    )
    error.grammar_candidates_checked = checked
    error.grammar_rejection_reasons = errors
    raise error


def _mask_comments_and_strings(text: str) -> str:
    """Mask comments/string payloads while preserving byte-oriented character offsets."""
    chars = list(text)
    out = list(text)
    i = 0
    state = "code"
    block_depth = 0
    while i < len(chars):
        ch = chars[i]
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if state == "code":
            if ch == "/" and nxt == "/":
                out[i] = out[i + 1] = " "
                state = "line_comment"
                i += 2
                continue
            if ch == "/" and nxt == "*":
                out[i] = out[i + 1] = " "
                state = "block_comment"
                block_depth = 1
                i += 2
                continue
            if ch == '"':
                out[i] = " "
                state = "string"
                i += 1
                continue
        elif state == "line_comment":
            if ch == "\n":
                state = "code"
            else:
                out[i] = " "
        elif state == "block_comment":
            if ch == "/" and nxt == "*":
                out[i] = out[i + 1] = " "
                block_depth += 1
                i += 2
                continue
            if ch == "*" and nxt == "/":
                out[i] = out[i + 1] = " "
                block_depth -= 1
                i += 2
                if block_depth == 0:
                    state = "code"
                continue
            if ch != "\n":
                out[i] = " "
        elif state == "string":
            if ch == "\\":
                out[i] = " "
                if i + 1 < len(chars):
                    out[i + 1] = "\n" if chars[i + 1] == "\n" else " "
                i += 2
                continue
            if ch == '"':
                out[i] = " "
                state = "code"
            elif ch != "\n":
                out[i] = " "
        i += 1
    return "".join(out)


def _matching_brace(masked: str, opening: int) -> int:
    depth = 0
    for index in range(opening, len(masked)):
        if masked[index] == "{":
            depth += 1
        elif masked[index] == "}":
            depth -= 1
            if depth == 0:
                return index
    return -1


def _byte_offset(text: str, char_index: int) -> int:
    """UTF-8 byte offset for a char index (tree-sitter spans are byte-based)."""
    return len(text[:char_index].encode("utf-8"))


def parse_move_structure(text: str) -> list[ModuleSpan]:
    """Deterministic structural Move fallback; extracts declarations, never call semantics."""
    masked = _mask_comments_and_strings(text)
    modules: list[ModuleSpan] = []
    module_pattern = re.compile(r"\bmodule\s+([A-Za-z0-9_]+(?:::[A-Za-z0-9_]+)+)\s*\{")
    function_pattern = re.compile(r"\bfun\s+([A-Za-z_][A-Za-z0-9_]*)\b")
    for module_match in module_pattern.finditer(masked):
        module_open = module_match.end() - 1
        module_close = _matching_brace(masked, module_open)
        if module_close < 0:
            continue
        functions: list[FunctionSpan] = []
        # PKG161-CODERABBIT: the modifier prefix is bounded by the END of the
        # previous sibling function, so a prior fun keyword never causes a
        # valid following function to be skipped.
        boundary = module_match.end()
        for function_match in function_pattern.finditer(masked, module_match.start(), module_close):
            prefix = masked[boundary:function_match.start()]
            boundary = max(boundary, function_match.end())
            if "fun" in prefix.split():
                # A nested fun token is not legal Move; keep scanning conservatively.
                continue
            next_open = masked.find("{", function_match.end(), module_close)
            next_semicolon = masked.find(";", function_match.end(), module_close)
            if next_open < 0 or (0 <= next_semicolon < next_open):
                continue
            function_close = _matching_brace(masked, next_open)
            if function_close < 0 or function_close > module_close:
                continue
            functions.append(FunctionSpan(
                name=function_match.group(1),
                fun_start=function_match.start(),
                end=function_close + 1,
                line=text.count("\n", 0, function_match.start()) + 1,
                visibility="public" if re.search(r"\bpublic\b", prefix) else "private",
                is_entry=bool(re.search(r"\bentry\b", prefix)),
            ))
        modules.append(ModuleSpan(
            module_id=module_match.group(1),
            start=module_match.start(),
            end=module_close + 1,
            line=text.count("\n", 0, module_match.start()) + 1,
            functions=tuple(functions),
        ))
    return modules


def canonical_function_cpg_id(target: str, module_id: str, function_name: str) -> str:
    return f"CPG_FN_{target}::{module_id}::{function_name}"


def canonical_ast_module_id(target: str, module_id: str) -> str:
    return f"AST_MOD_{target}::{module_id}"


def canonical_ast_function_id(target: str, module_id: str, function_name: str) -> str:
    return f"AST_FN_{target}::{module_id}::{function_name}"


def canonical_cfg_block_id(target: str, module_id: str, function_name: str) -> str:
    return f"CFG_{target}::{module_id}::{function_name}::syntax0"


def _generic_ast_id(relative_path: str, node: Any, *, target: str = "") -> str:
    # PKG161-CODERABBIT: the target namespace is part of the hash material so
    # identical relative paths/spans in DIFFERENT targets can never collide.
    material = f"{target}\0{relative_path}\0{node.type}\0{node.start_byte}\0{node.end_byte}"
    return "AST_TS_" + hashlib.sha256(material.encode("utf-8")).hexdigest()[:40]


def _node_line(node: Any) -> int:
    try:
        return int(node.start_point[0]) + 1
    except Exception:
        return 0


def _grounded_tool(record: dict[str, Any], default_tool: str) -> str:
    return str(record.get("source_tool") or default_tool).strip().lower().replace(" ", "_")


def ingest_grounded_evidence(
    engine: LadybugGraphEngine,
    evidence: dict[str, Any],
    *,
    content_digest: str = "",
) -> dict[str, int]:
    """MERGE only explicitly grounded resolved calls, CFG edges and taint flows."""
    default_tool = str(evidence.get("source_tool") or "").strip().lower().replace(" ", "_")
    # PKG161-CODERABBIT: grounded accepts ONLY the strict boolean True; truthy
    # text like "false" is rejected instead of being laundered into True.
    default_grounded = evidence.get("grounded", False) is True
    stats = {
        "cpg_calls_merged": 0,
        "cfg_next_merged": 0,
        "taint_flows_merged": 0,
        "skipped_ungrounded": 0,
        # PKG161-CODERABBIT: resolved endpoints missing in the store are
        # counted separately -- *_merged only counts actually created edges.
        "skipped_missing_endpoint": 0,
    }
    for record in evidence.get("cpg_calls", evidence.get("calls", [])):
        tool = _grounded_tool(record, default_tool)
        grounded = record.get("grounded", default_grounded) is True
        resolution = str(record.get("resolution") or "").strip().lower()
        if not grounded or tool not in GROUNDED_EVIDENCE_TOOLS or resolution not in RESOLVED_CALL_STATUSES:
            stats["skipped_ungrounded"] += 1
            continue
        caller = str(record.get("caller_cpg_id") or record.get("caller") or "").strip()
        callee = str(record.get("callee_cpg_id") or record.get("callee") or "").strip()
        if not caller or not callee:
            stats["skipped_ungrounded"] += 1
            continue
        call_site = str(record.get("call_site") or resolution)
        found = engine._exec(
            "MATCH (a:CpgNode {cpg_id: $x}), (b:CpgNode {cpg_id: $y}) RETURN a.cpg_id, b.cpg_id",
            {"x": caller, "y": callee},
        )
        if not found:
            stats["skipped_missing_endpoint"] += 1
            continue
        engine._exec(
            "MATCH (a:CpgNode {cpg_id: $caller}), (b:CpgNode {cpg_id: $callee}) "
            "MERGE (a)-[r:CPG_CALLS]->(b) SET r.variable_name = $provenance",
            {"caller": caller, "callee": callee, "provenance": f"grounded:{tool}:{call_site}"[:240]},
        )
        stats["cpg_calls_merged"] += 1

    # PKG-160 P1-A2: every accepted fact needs a non-empty source_generation
    # (content_digest bound) and a tool from the central grounded-depth set.
    evidence_generation = str(evidence.get("source_generation") or content_digest or "").strip()
    for record in evidence.get("cfg_next", []):
        tool = _grounded_tool(record, default_tool)
        grounded = record.get("grounded", default_grounded) is True
        evidence_kind = str(record.get("evidence_kind") or "").strip().lower()
        record_generation = str(record.get("source_generation") or evidence_generation).strip()
        if (
            not grounded
            or tool not in GROUNDED_EVIDENCE_TOOLS
            or tool not in LADYBUG_GROUNDED_DEPTH_TOOLS
            or not record_generation
            or evidence_kind in {"", "syntax", "tree_sitter", "structural"}
        ):
            stats["skipped_ungrounded"] += 1
            continue
        source = str(record.get("source_block_id") or record.get("source") or "").strip()
        target = str(record.get("target_block_id") or record.get("target") or "").strip()
        if not source or not target:
            stats["skipped_ungrounded"] += 1
            continue
        branch = str(record.get("branch_kind") or "ir")
        found_blocks = engine._exec(
            "MATCH (a:CfgBlock {block_id: $source}), (b:CfgBlock {block_id: $target}) "
            "RETURN a.block_id, b.block_id",
            {"source": source, "target": target},
        )
        if not found_blocks:
            stats["skipped_missing_endpoint"] += 1
            continue
        engine._exec(
            "MATCH (a:CfgBlock {block_id: $source}), (b:CfgBlock {block_id: $target}) "
            "MERGE (a)-[r:CFG_NEXT]->(b) SET r.branch_kind = $branch, r.guard_expr = $guard",
            {
                "source": source,
                "target": target,
                "branch": f"grounded:{tool}:{branch}"[:240],
                "guard": str(record.get("guard_expr") or ""),
            },
        )
        stats["cfg_next_merged"] += 1

    for record in evidence.get("taint_flows", evidence.get("taint", [])):
        tool = _grounded_tool(record, default_tool)
        grounded = record.get("grounded", default_grounded) is True
        # PKG-160 P1-A2: taint ONLY from TreeTrace/IR/Skry-class tools with a
        # non-empty source_generation (fail-closed skip; never counted as fact).
        record_generation = str(record.get("source_generation") or evidence_generation).strip()
        if (
            not grounded
            or tool not in GROUNDED_EVIDENCE_TOOLS
            or tool not in LADYBUG_GROUNDED_TAINT_TOOLS
            or not record_generation
        ):
            stats["skipped_ungrounded"] += 1
            continue
        flow_id = str(record.get("flow_id") or "").strip()
        if not flow_id:
            flow_id = "TAINT_" + hashlib.sha256(
                json.dumps(record, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
            ).hexdigest()[:40]
        kind = str(record.get("taint_kind") or "ir_taint")
        engine.upsert_taint_flow({
            "flow_id": flow_id,
            "defect_class": str(record.get("defect_class") or "UNCLASSIFIED"),
            "severity": str(record.get("severity") or "INFO"),
            "source": str(record.get("source") or ""),
            "sink": str(record.get("sink") or ""),
            "taint_kind": f"grounded:{tool}:{kind}",
            "content_digest": str(record.get("content_digest") or content_digest),
        })
        source_cpg = str(record.get("source_cpg_id") or "").strip()
        sink_cpg = str(record.get("sink_cpg_id") or "").strip()
        if source_cpg:
            engine._exec(
                "MATCH (c:CpgNode {cpg_id: $cid}), (t:TaintFlow {flow_id: $fid}) "
                "MERGE (c)-[:TAINT_SOURCE_OF]->(t)",
                {"cid": source_cpg, "fid": flow_id},
            )
        if sink_cpg:
            engine._exec(
                "MATCH (t:TaintFlow {flow_id: $fid}), (c:CpgNode {cpg_id: $cid}) "
                "MERGE (t)-[:TAINT_SINKS_INTO]->(c)",
                {"fid": flow_id, "cid": sink_cpg},
            )
        stats["taint_flows_merged"] += 1
    return stats


def _ingest_tree_nodes(
    engine: LadybugGraphEngine,
    root: Any,
    source_bytes: bytes,
    relative_path: str,
    source_sha: str,
    canonical_spans: dict[tuple[int, int], str],
    max_nodes: int,
    *,
    target: str = "",
) -> dict[str, int]:
    stats = {"ast_nodes_merged": 0, "ast_child_edges_merged": 0, "truncated": 0}
    stack: list[tuple[Any, Optional[str]]] = [(root, None)]
    visited = 0
    node_rows: list[dict[str, Any]] = []
    edge_rows: list[dict[str, Any]] = []
    while stack:
        node, parent_id = stack.pop()
        if not getattr(node, "is_named", False):
            continue
        if visited >= max_nodes:
            stats["truncated"] = 1
            break
        visited += 1
        node_id = canonical_spans.get((int(node.start_byte), int(node.end_byte)))
        if node_id is None:
            node_id = _generic_ast_id(relative_path, node, target=target)
            code = source_bytes[int(node.start_byte):int(node.end_byte)].decode("utf-8", errors="replace")
            node_rows.append({
                "node_id": node_id,
                "ast_kind": f"tree_sitter:{node.type}",
                "code_text": code[:4000],
                "line_number": _node_line(node),
                "content_digest": source_sha,
            })
            stats["ast_nodes_merged"] += 1
        if parent_id:
            edge_rows.append({
                "pa": parent_id,
                "pb": node_id,
                "cr": f"tree_sitter:{node.type}",
                "ci": visited - 1,
            })
            stats["ast_child_edges_merged"] += 1
        children = [child for child in getattr(node, "named_children", []) if getattr(child, "is_named", False)]
        for child in reversed(children):
            stack.append((child, node_id))

    # PKG-163: preserve the exact node/edge identities and upsert semantics,
    # but avoid two auto-committing Ladybug calls per syntax node.  Bounded
    # UNWIND batches use the same engine protocol as the existing L2/domain
    # writers and reduce a file from thousands of calls to a handful.
    batch_size = 5000
    for start in range(0, len(node_rows), batch_size):
        engine._exec(
            """UNWIND $rows AS row
               MERGE (a:AstNode {node_id: row.node_id})
               ON CREATE SET a.cpg_node_id = '', a.module_id = '',
                   a.function_name = '', a.ast_kind = row.ast_kind,
                   a.code_text = row.code_text, a.line_number = row.line_number,
                   a.content_digest = row.content_digest
               ON MATCH SET
                   a.ast_kind = CASE WHEN row.ast_kind = '' THEN a.ast_kind ELSE row.ast_kind END,
                   a.code_text = CASE WHEN row.code_text = '' THEN a.code_text ELSE row.code_text END,
                   a.content_digest = CASE WHEN row.content_digest = '' THEN a.content_digest ELSE row.content_digest END,
                   a.line_number = CASE WHEN a.line_number IS NULL THEN row.line_number ELSE a.line_number END""",
            {"rows": node_rows[start:start + batch_size]},
        )
    for start in range(0, len(edge_rows), batch_size):
        engine._exec(
            """UNWIND $rows AS row
               MATCH (a:AstNode {node_id: row.pa}), (b:AstNode {node_id: row.pb})
               MERGE (a)-[r:AST_CHILD]->(b)
               SET r.child_role = row.cr, r.child_index = row.ci""",
            {"rows": edge_rows[start:start + batch_size]},
        )
    return stats


def _tree_error_node_count(root: Any) -> int:
    count = 0
    stack = [root]
    while stack:
        node = stack.pop()
        if str(getattr(node, "type", "")) == "ERROR" or bool(getattr(node, "is_error", False)):
            count += 1
        children = getattr(node, "children", None)
        if children is None:
            children = getattr(node, "named_children", [])
        stack.extend(list(children))
    return count


def _parse_validated_tree(parser: Any, raw: bytes, relative: str) -> Any:
    try:
        tree = parser.parse(raw)
    except Exception as exc:
        raise MoveTreeSitterParseError(
            f"Tree-sitter parse raised for {relative}: {type(exc).__name__}: {exc}"
        ) from exc
    root = getattr(tree, "root_node", None)
    if root is None:
        raise MoveTreeSitterParseError(f"Tree-sitter returned no root node for {relative}")
    error_nodes = _tree_error_node_count(root)
    if bool(getattr(root, "has_error", False)) or error_nodes:
        raise MoveTreeSitterParseError(
            f"Tree-sitter parse contains {error_nodes} ERROR node(s) in {relative}"
        )
    return tree


def _sha256_source(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def _preflight_source_snapshots(
    files: Sequence[Path],
    root: Path,
    parser: Any,
    snapshot_parent: Path,
) -> Iterator[list[_SourceSnapshot]]:
    """Validate every source while retaining only one tree and byte string.

    Immutable source bytes live in a private temporary directory. Syntax
    trees are discarded after each validation and reconstructed from one
    snapshot at a time after the writer lock has been acquired.
    """
    snapshot_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="move_ingest_preflight_", dir=snapshot_parent) as temp_dir:
        snapshot_root = Path(temp_dir)
        snapshots: list[_SourceSnapshot] = []
        for index, source in enumerate(files):
            relative = source.relative_to(root).as_posix()
            raw = source.read_bytes()
            source_sha = hashlib.sha256(raw).hexdigest()
            snapshot_path = snapshot_root / f"{index:08d}.move"
            snapshot_path.write_bytes(raw)
            if parser is not None:
                _parse_validated_tree(parser, raw, relative)
            snapshots.append(_SourceSnapshot(source, relative, source_sha, snapshot_path))
            del raw
        yield snapshots


def ingest_move_sources(
    source_root: Path | str,
    db_path: Path | str,
    *,
    grammar_path: Path | str | None = None,
    ipc_root: Path | str | None = None,
    target: Optional[str] = None,
    grounded_evidence_path: Path | str | None = None,
    require_tree_sitter: bool = False,
    max_files: int | None = None,
    max_nodes_per_file: int = 5000,
    source_tool: str = "TreeSitterMove",
) -> dict[str, Any]:
    """Ingest Move files idempotently on either VM, with an honest structural fallback."""
    root = Path(source_root).resolve()
    database = Path(db_path).resolve()
    target_name = str(target or root.name)
    all_files = sorted(root.rglob("*.move"))
    files = all_files if max_files is None else all_files[:max(0, int(max_files))]
    parser = None
    parser_info: dict[str, Any]
    backend = "tree_sitter_move"
    try:
        parser, parser_info = load_move_parser(grammar_path)
    except Exception as exc:
        if require_tree_sitter:
            raise
        backend = "structural_move_fallback"
        parser_info = {
            "status": "TREE_SITTER_UNAVAILABLE_STRUCTURAL_FALLBACK",
            "reason": f"{type(exc).__name__}:{' '.join(str(exc).split())[:400]}",
            "grammar_path": str(grammar_path or os.environ.get("SHADOW_TREE_SITTER_MOVE_SO") or DEFAULT_MOVE_GRAMMAR),
        }
    stats: dict[str, Any] = {
        "files_seen": len(files),
        "files_total": len(all_files),
        "files_deferred": len(all_files) - len(files),
        "tree_sitter_files_parsed": 0,
        "files_ingested": 0,
        "modules_merged": 0,
        "functions_merged": 0,
        "ast_nodes_merged": 0,
        "ast_child_edges_merged": 0,
        "cfg_blocks_merged": 0,
        "cpg_calls_merged": 0,
        "cfg_next_merged": 0,
        "taint_flows_merged": 0,
        "skipped_ungrounded": 0,
        "truncated_files": 0,
    }
    if not files:
        return {
            "status": "NO_MOVE_SOURCES",
            "backend": backend,
            "parser": parser_info,
            "target": target_name,
            "source_root": str(root),
            "stats": stats,
            "syntax_only_no_fabricated_semantics": True,
        }
    lock_root = Path(ipc_root) if ipc_root is not None else Path(os.environ.get("SHADOW_IPC_ROOT") or DEFAULT_IPC_ROOT)
    # Complete the full parse/validation pass before entering the writer lock.
    # Only disk snapshots and small metadata survive that pass.
    with _preflight_source_snapshots(files, root, parser, lock_root) as snapshots, ladybug_writer_lock(
        lock_root, timeout_secs=30.0
    ) as lock_acquired:
        if not lock_acquired:
            raise MoveTreeSitterUnavailable("Ladybug writer lock could not be acquired")
        if parser is not None:
            stats["tree_sitter_files_parsed"] = len(snapshots)
        # Never let an older preflight snapshot overwrite a newer source
        # generation. This check finishes before Ladybug is opened or written.
        for snapshot in snapshots:
            try:
                current_sha = _sha256_source(snapshot.source)
            except OSError as exc:
                raise MoveTreeSitterSourceChanged(
                    f"Move source became unreadable after preflight: {snapshot.relative}"
                ) from exc
            if current_sha != snapshot.digest:
                raise MoveTreeSitterSourceChanged(
                    f"Move source changed after preflight: {snapshot.relative} "
                    f"(expected {snapshot.digest}, got {current_sha})"
                )
        # Isolated daemon batches must not multiply the multi-GiB default
        # pool across concurrent native writers.  One GiB is explicit and
        # independent of the global production-writer setting.
        with LadybugGraphEngine(
            database,
            read_only=False,
            ensure_schema=True,
            buffer_pool_mb=1024,
            max_num_threads=1,
        ) as engine:
            for snapshot in snapshots:
                raw = snapshot.path.read_bytes()
                text = raw.decode("utf-8", errors="replace")
                source_sha = snapshot.digest
                relative = snapshot.relative
                tree = _parse_validated_tree(parser, raw, relative) if parser is not None else None
                modules = parse_move_structure(text)
                canonical_spans: dict[tuple[int, int], str] = {}
                for module in modules:
                    module_ast = canonical_ast_module_id(target_name, module.module_id)
                    # PKG161-CODERABBIT: canonical span keys use UTF-8 BYTE
                    # offsets to match tree-sitter start_byte/end_byte even
                    # with multi-byte characters before a declaration.
                    canonical_spans[
                        (_byte_offset(text, module.start), _byte_offset(text, module.end))
                    ] = module_ast
                    engine.upsert_ast_node({
                        "node_id": module_ast,
                        "module_id": module.module_id,
                        "ast_kind": f"{backend}:module_declaration",
                        "code_text": text[module.start:module.end][:4000],
                        "line_number": module.line,
                        "content_digest": source_sha,
                    })
                    stats["ast_nodes_merged"] += 1
                    stats["modules_merged"] += 1
                    for index, function in enumerate(module.functions):
                        cpg_id = canonical_function_cpg_id(target_name, module.module_id, function.name)
                        function_ast = canonical_ast_function_id(target_name, module.module_id, function.name)
                        canonical_spans[
                            (_byte_offset(text, function.fun_start), _byte_offset(text, function.end))
                        ] = function_ast
                        engine.upsert_cpg_node({
                            "cpg_id": cpg_id,
                            "protocol": target_name,
                            "module_id": module.module_id,
                            "function_name": function.name,
                            "node_type": "CanonicalFunction",
                            "is_entry": function.is_entry,
                            "content_digest": source_sha,
                        })
                        engine._upsert_knowledge_node(
                            "MovyFunctionNode" if "movy" in source_tool.lower() else "FunctionNode",
                            {
                                "id": cpg_id,
                                "package_id": target_name,
                                "module_id": module.module_id,
                                "module_name": module.module_id,
                                "function_name": function.name,
                                "visibility": function.visibility,
                                "is_entry": function.is_entry,
                            },
                            source_path=relative,
                            source_revision=source_sha,
                        )
                        engine.upsert_ast_node({
                            "node_id": function_ast,
                            "cpg_node_id": cpg_id,
                            "module_id": module.module_id,
                            "function_name": function.name,
                            "ast_kind": f"{backend}:function_declaration",
                            "code_text": text[function.fun_start:function.end][:4000],
                            "line_number": function.line,
                            "content_digest": source_sha,
                        })
                        engine._exec(
                            "MATCH (a:AstNode {node_id: $pa}), (b:AstNode {node_id: $pb}) "
                            "MERGE (a)-[r:AST_CHILD]->(b) SET r.child_role = $cr, r.child_index = $ci",
                            {"pa": module_ast, "pb": function_ast, "cr": f"{backend}:function", "ci": index},
                        )
                        engine._exec(
                            "MATCH (a:AstNode {node_id: $aid}), (c:CpgNode {cpg_id: $cid}) "
                            "MERGE (a)-[r:AST_OF_FUNCTION]->(c) SET r.content_digest = $digest",
                            {"aid": function_ast, "cid": cpg_id, "digest": source_sha},
                        )
                        block_id = canonical_cfg_block_id(target_name, module.module_id, function.name)
                        engine.upsert_cfg_block({
                            "block_id": block_id,
                            "cpg_node_id": cpg_id,
                            "module_id": module.module_id,
                            "function_name": function.name,
                            "block_kind": f"{backend}:function_scope_unverified_cfg",
                            "block_index": 0,
                            "content_digest": source_sha,
                        })
                        engine._exec(
                            "MATCH (b:CfgBlock {block_id: $bid}), (c:CpgNode {cpg_id: $cid}) "
                            "MERGE (b)-[r:CFG_OF_FUNCTION]->(c) SET r.content_digest = $digest",
                            {"bid": block_id, "cid": cpg_id, "digest": source_sha},
                        )
                        stats["ast_nodes_merged"] += 1
                        stats["ast_child_edges_merged"] += 1
                        stats["cfg_blocks_merged"] += 1
                        stats["functions_merged"] += 1
                if tree is not None:
                    tree_stats = _ingest_tree_nodes(
                        engine,
                        tree.root_node,
                        raw,
                        relative,
                        source_sha,
                        canonical_spans,
                        max(1, int(max_nodes_per_file)),
                        target=target_name,
                    )
                    for key in ("ast_nodes_merged", "ast_child_edges_merged"):
                        stats[key] += tree_stats[key]
                    stats["truncated_files"] += int(bool(tree_stats["truncated"]))
                stats["files_ingested"] += 1
                # Keep at most one file's tree, bytes and spans alive.
                del tree, raw, text, modules, canonical_spans
            if grounded_evidence_path is not None:
                evidence = json.loads(Path(grounded_evidence_path).read_text(encoding="utf-8"))
                grounded_stats = ingest_grounded_evidence(engine, evidence)
                for key, value in grounded_stats.items():
                    stats[key] += value
    return {
        "status": "OK_TREE_SITTER" if parser is not None else "OK_STRUCTURAL_FALLBACK",
        "backend": backend,
        "parser": parser_info,
        "target": target_name,
        "source_root": str(root),
        "db_path": str(database),
        "stats": stats,
        "syntax_only_no_fabricated_semantics": True,
        "grounded_evidence_path": str(grounded_evidence_path) if grounded_evidence_path else None,
        "written_at": _utc_now(),
    }


def build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--db-path", type=Path, default=Path(os.environ.get("SHADOW_LADYBUG_CPG_DB_PATH") or DEFAULT_LADYBUG_DB))
    parser.add_argument(
        "--grammar",
        type=Path,
        default=None,
        help=(
            "Defaults to SHADOW_TREE_SITTER_MOVE_SO, then "
            + CANONICAL_MOVE_GRAMMAR
            + ", then backward-compatible discovery fallbacks"
        ),
    )
    parser.add_argument("--ipc-root", type=Path, default=None)
    parser.add_argument("--target", default=None)
    parser.add_argument("--source-tool", default="TreeSitterMove", help="Use a Movy-bearing name only for genuine Movy records")
    parser.add_argument("--grounded-evidence", type=Path, default=None, help="Compiler/IR/Skry/MoveScanner JSON; syntax JSON is rejected")
    parser.add_argument("--require-tree-sitter", action="store_true")
    parser.add_argument("--probe-only", action="store_true", help="Validate grammar and print metadata without opening Ladybug")
    parser.add_argument("--max-files", type=int, default=None)
    parser.add_argument("--max-nodes-per-file", type=int, default=5000)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_cli_parser().parse_args(argv)
    try:
        if args.probe_only:
            _parser, info = load_move_parser(args.grammar)
            print(json.dumps({"status": "OK", "parser": info}, sort_keys=True))
            return 0
        result = ingest_move_sources(
            args.source_root,
            args.db_path,
            grammar_path=args.grammar,
            ipc_root=args.ipc_root,
            target=args.target,
            grounded_evidence_path=args.grounded_evidence,
            require_tree_sitter=args.require_tree_sitter,
            max_files=args.max_files,
            max_nodes_per_file=args.max_nodes_per_file,
            source_tool=args.source_tool,
        )
        print(json.dumps(result, sort_keys=True, separators=(",", ":")))
        return 0
    except Exception as exc:
        print(json.dumps({
            "status": "ERROR",
            "error_type": type(exc).__name__,
            "error": " ".join(str(exc).split())[:500],
        }, sort_keys=True, separators=(",", ":")), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
