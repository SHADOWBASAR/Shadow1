"""Kùzu Embedded Code Property Graph (CPG) & Unified Dual-Graph Engine.

Provides ultra-fast (< 5 ms) in-process Graph Query Engine for:
- 160 Canonical Dual-Graph Nodes (68 SecurityProperty, 68 Function, 12 ToolExecution, 12 Finding)
- 92 Canonical Dual-Graph Edges (68 IMPLEMENTS_PROPERTY, 12 TESTS, 12 PRODUCED)
- 68 Domain Patterns (AST, CFG, DFG, Invariant hooks)
- 20 PropertySpec 4-Artifact Compiler Templates (CAP-01..TIME-12, INV-13..INV-20)
- 16 Ground-Truth Calibration Pairs (CALIB-01..CALIB-16)
- 485 Multi-Defect Combinations (8 Named Archetypes + Tier-1 Same-Channel + Tier-2 Causal Chains)
- 30 Canonical Move Defect Classes (A1..F5)
- 796 Focused 4D Audit Missions (Tier 1: 96, Tier 2: 300, Tier 3: 400)
- Cognee ECL Feedback Nodes & Core Protocols
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

CPG_VECTOR_DIM = 64

# Only typed Move parameters qualify. Never infer capabilities from arbitrary source text
# (e.g. `capacity` or `escape`) or mutable state from an unrelated function name.
_MOVE_TYPED_PARAM = re.compile(
    r"(?:^|[, (])\s*[A-Za-z_][A-Za-z_0-9]*\s*:\s*(&\s*(?:mut\s+)?(?:(?:0x[0-9a-fA-F]+|[A-Za-z_][A-Za-z_0-9]*)::)*[A-Za-z_][A-Za-z_0-9]*(?:\s*<[^,()]*>)?)"
)
_MOVE_MUT_TYPE = re.compile(r"^&\s*mut\s+(?:(?:0x[0-9a-fA-F]+|[A-Za-z_][A-Za-z_0-9]*)::)*[A-Za-z_][A-Za-z_0-9]*")
_MOVE_SHARED_TYPE = re.compile(r"(?:^|::)(?:Pool|Reserve|Market|State|Storage|LendingMarket|BalanceManager)(?:\s*<|$)", re.I)
_MOVE_CAP_TYPE = re.compile(r"(?:^|::)(?:[A-Za-z_][A-Za-z_0-9]*Cap|Capability|Admin|Owner)(?:\s*<|$)", re.I)


def _movy_function_module_name(function_name: str) -> str:
    """Scope only the PKG-145 name scheme; preserve every legacy name verbatim."""
    name = str(function_name)
    match = re.fullmatch(r"([A-Za-z0-9_.-]+)::(.+)::([^:]+)#movy-([1-9][0-9]*)@\1", name)
    if match:
        return f"{match.group(1)}::{match.group(2)}"
    return name.split("::")[-2] if "::" in name else "module"


def _move_signature_type_flags(args: str) -> Tuple[bool, bool, bool]:
    """Return (mutable, mutable shared state, capability) from typed Move args only."""
    types = [m.group(1).strip() for m in _MOVE_TYPED_PARAM.finditer(args or "")]
    mutable = any(_MOVE_MUT_TYPE.match(t) for t in types)
    shared = any(_MOVE_MUT_TYPE.match(t) and _MOVE_SHARED_TYPE.search(re.sub(r"^&\s*mut\s+", "", t.split("<", 1)[0]).strip()) for t in types)
    capability = any(_MOVE_CAP_TYPE.search(t.lstrip("& ").removeprefix("mut ").split("<", 1)[0]) for t in types)
    return mutable, shared, capability

_DEFECT_FAMILY_TOKENS: Tuple[Tuple[int, Tuple[str, ...]], ...] = (
    # [0..7] Move AST/Opcode & Arithmetic
    (0, ("checked_mul", "full_mul", "mul", "u128", "u256", "overflow", "shlw")),
    (1, ("div", "checked_div", "round", "rounding", "ceil", "floor", "rem", "/")),
    (2, ("shl", "shr", "<<", ">>", "bitshift", "checked_shlw", "mask")),
    (3, ("assert!", "abort", "guard", "check_", "verify")),
    (4, ("&mut", "borrow_global_mut", "mut ", "set_", "update_")),
    (5, ("while", "loop", "iter", "fold", "branch")),
    (6, ("transfer", "public_transfer", "coin::take", "balance::split", "withdraw", "take")),
    (7, ("entry ", "public entry", "public fun", "is_entry")),
    # [8..15] Taint & CPG Call/Dataflow
    (8, ("taint", "taint_reaches", "taint_flow", "untrusted", "user_input")),
    (9, ("calls_cpg", "cross_module", "dispatch", "invoke", "::")),
    (10, ("data_dep", "assign", "let ", "mut ")),
    (11, ("cfg_next", "if ", "else", "match ")),
    (12, ("ast_child", "struct ", "expr", "call")),
    (13, ("amount", "delta", "shares", "liquidity", "collateral", "qty", "size")),
    (14, ("balance", "reserve", "debt", "reward", "pool", "vault", "treasury")),
    (15, ("receipt", "flash", "hot_potato", "ptb", "repay")),
    # [16..23] Shared-Object Writes & Access-Control / Cap
    (16, ("writes_shared", "&mut pool", "&mut reserve", "&mut market", "&mut state", "&mut storage", "balance_manager")),
    (17, ("reads_shared", "&pool", "&reserve", "&market", "&clock", "shared_object")),
    (18, ("admincap", "ownercap", "upgradecap", "operatorcap", "cap", "takes_cap")),
    (19, ("tx_context::sender", "sender", "assert_owner", "acl", "role")),
    (20, ("upgraded_from", "version", "assert_version", "package_version", "w2")),
    (21, ("wraps_object", "dynamic_field", "dynamic_object_field", "dof", "bag", "table")),
    (22, ("object::delete", "id::delete", "uid", "destroy")),
    (23, ("public(package)", "friend", "c3", "package_helper")),
    # [24..31] DeFi Domain Defect Families
    (24, ("flash_loan", "flashloan", "hot_potato", "f1", "f2", "repay_flash", "borrow_flash")),
    (25, ("pyth", "oracle", "price_info", "staleness", "publish_time", "conf", "clock", "e1", "e2", "x_oracle")),
    (26, ("rounding", "share_inflation", "precision_loss", "a1", "b1", "mul_div", "index", "ray", "wad", "sqrt_price")),
    (27, ("upgrade_bypass", "access_control", "d2", "d5", "c3", "admin", "cap_leak", "w6")),
    (28, ("liquidat", "solvency", "bad_debt", "d1", "b4", "ltv", "health", "collateral", "borrow")),
    (29, ("cetus", "clmm", "swap", "tick", "deepbook", "navi", "suilend", "scallop", "turbos", "aftermath")),
    (30, ("cross_protocol", "combo", "f3", "ptb", "aggregator", "router", "multi_pool")),
    (31, ("dust", "min_amount", "zero_fee", "evasion", "min_deposit", "e1", "f2")),
)


def compute_move_cpg_feature_vector(
    *,
    function_name: str = "",
    module_id: str = "",
    target_name: str = "",
    code_text: str = "",
    defect_tags: str = "",
    opcodes_count: int = 0,
    taint_count: int = 0,
    call_count: int = 0,
    cfg_blocks_count: int = 0,
    shared_writes_count: int = 0,
    is_entry: bool = False,
    takes_cap: bool = False,
) -> List[float]:
    """Compute a deterministic L2-normalized 64-dim Move AST/CFG/CPG/defect feature vector (`PKG-20B`)."""
    vec = [0.0] * CPG_VECTOR_DIM
    combined = " ".join(
        str(x or "")
        for x in (target_name, module_id, function_name, defect_tags, code_text[:2048])
    ).lower()

    _, typed_shared, typed_cap = _move_signature_type_flags(code_text)
    for idx, kws in _DEFECT_FAMILY_TOKENS:
        # Generic `cap` and `&mut` substrings are not evidence of Move type/ability.
        hits = sum(combined.count(kw) for kw in kws if kw not in {"cap", "&mut", "&mut pool", "&mut reserve", "&mut market", "&mut state", "&mut storage"})
        if idx == 4 and _move_signature_type_flags(code_text)[0]:
            hits += 1
        if idx == 16 and typed_shared:
            hits += 1
        if idx == 18 and typed_cap:
            hits += 1
        if hits > 0:
            vec[idx] += min(4.0, math.log1p(hits) * 1.4)

    # Numeric structural CPG/CFG/taint boosts on semantic slots
    if opcodes_count > 0:
        vec[0] += min(2.0, math.log1p(opcodes_count) * 0.4)
    if is_entry:
        vec[7] += 1.5
    if taint_count > 0:
        vec[8] += min(3.0, math.log1p(taint_count) * 1.2)
    if call_count > 0:
        vec[9] += min(2.5, math.log1p(call_count) * 0.9)
    if cfg_blocks_count > 1:
        vec[11] += min(2.5, math.log1p(cfg_blocks_count) * 0.7)
    if shared_writes_count > 0:
        vec[16] += min(3.0, math.log1p(shared_writes_count) * 1.3)
    if takes_cap:
        vec[18] += 1.5

    # [32..63] Deterministic token projection over identifiers & Move keywords
    tokens = re.findall(r"[a-z0-9_]{3,}", combined)
    for tok in tokens[:256]:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=4).digest()
        slot = 32 + (digest[0] % 32)
        weight = 1.0 + (digest[1] / 255.0) * 0.25
        vec[slot] += weight

    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        vec[0] = 1.0
        return vec
    return [round(float(x / norm), 6) for x in vec]


def _canonical_knowledge_bytes(path: Path, raw: bytes) -> bytes:
    """Return Git-blob-equivalent bytes for manifest-bound text sources.

    The manifests bind LF content. Windows checkouts may materialize the same
    blob with CRLF; normalize only real text suffixes and keep binary exports
    byte-exact. A genuine content mismatch still fails closed.
    """
    if path.suffix.lower() in {".json", ".jsonl", ".ndjson", ".sql", ".md", ".txt"}:
        return raw.replace(b"\r\n", b"\n")
    return raw


def read_verified_five_store_domain_vectors(
    store_root: Path | str, domain_catalog: Path | str, *, limit: int = 16,
) -> Dict[str, Any]:
    """Read manifest-verified knowledge and domain rows as E1-only 64-d search vectors.

    No store is opened for writing. A manifest mismatch is a hard error, not a
    reason to silently replace the missing evidence with an unverified proxy.
    """
    root = Path(store_root)
    catalog_path = Path(domain_catalog)
    if type(limit) is not int or not 1 <= limit <= 256:
        raise ValueError("limit must be in 1..256")
    names = ("codewissen", "dokuwissen", "graphwissen", "laufzeitwissen", "verifikationswissen")
    stores: Dict[str, Any] = {}
    for name in names:
        folder = root / name
        manifest_path = folder / "STORE_MANIFEST.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise ValueError(f"missing regular manifest: {name}")
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
        if manifest.get("store_name") != name or manifest.get("file_count") != len(manifest.get("files", [])):
            raise ValueError(f"invalid store manifest: {name}")
        entries = {}
        for entry in manifest["files"]:
            filename = entry["filename"]
            if not isinstance(filename, str) or Path(filename).name != filename:
                raise ValueError(f"unsafe knowledge filename: {name}")
            path = folder / filename
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"missing regular knowledge file: {name}/{filename}")
            raw = path.read_bytes()
            canonical = _canonical_knowledge_bytes(path, raw)
            raw_digest = hashlib.sha256(raw).hexdigest()
            canonical_digest = hashlib.sha256(canonical).hexdigest()
            raw_matches = len(raw) == entry["size_bytes"] and raw_digest == entry["sha256"]
            canonical_matches = len(canonical) == entry["size_bytes"] and canonical_digest == entry["sha256"]
            if not raw_matches and not canonical_matches:
                raise ValueError(f"knowledge digest mismatch: {name}/{filename}")
            if raw_matches:
                entries[filename] = {"sha256": raw_digest, "bytes": len(raw)}
            else:
                entries[filename] = {"sha256": canonical_digest, "bytes": len(canonical)}
            if canonical != raw:
                entries[filename]["working_tree_sha256"] = raw_digest
                entries[filename]["canonical_lf_sha256"] = canonical_digest
                if canonical_matches and not raw_matches:
                    entries[filename]["digest_normalization"] = "CRLF_TO_LF"
        stores[name] = {"manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(), "files": entries}

    if catalog_path.is_symlink() or not catalog_path.is_file():
        raise ValueError("domain catalog must be a regular file")
    catalog_raw = catalog_path.read_bytes()
    catalog_canonical = _canonical_knowledge_bytes(catalog_path, catalog_raw)
    catalog_raw_sha = hashlib.sha256(catalog_raw).hexdigest()
    catalog_canonical_sha = hashlib.sha256(catalog_canonical).hexdigest()
    domain_entry = stores["dokuwissen"]["files"].get(catalog_path.name)
    if domain_entry is None:
        raise ValueError("domain catalog not bound to verified dokuwissen manifest")
    if domain_entry["sha256"] == catalog_raw_sha and domain_entry["bytes"] == len(catalog_raw):
        catalog_sha = catalog_raw_sha
    elif domain_entry["sha256"] == catalog_canonical_sha and domain_entry["bytes"] == len(catalog_canonical):
        catalog_sha = catalog_canonical_sha
    else:
        raise ValueError("domain catalog not bound to verified dokuwissen manifest")
    catalog = json.loads(catalog_raw)
    patterns = catalog.get("patterns", [])
    if not isinstance(patterns, list) or not patterns:
        raise ValueError("domain catalog has no patterns")
    selected = []
    for item in patterns:
        if len(selected) >= limit:
            break
        if not isinstance(item, dict) or not item.get("pattern_id"):
            continue
        selected.append({
            "source_id": str(item["pattern_id"]),
            "target_name": str(item.get("entry_protocol") or ""),
            "function_name": str(item.get("function_name") or ""),
            "module_id": str(item.get("module_name") or ""),
            "defect_tags": str(item.get("move_defect_class") or ""),
            "embedding": compute_move_cpg_feature_vector(
                function_name=str(item.get("function_name") or ""),
                module_id=str(item.get("module_name") or ""),
                target_name=str(item.get("entry_protocol") or ""),
                defect_tags=str(item.get("move_defect_class") or ""),
                code_text=str(item.get("formal_invariant") or ""),
            ),
            "evidence_tier": "E1_SEARCH_PRIOR_ONLY",
        })
    if not selected:
        raise ValueError("no usable domain pattern rows")
    return {"stores": stores, "domain_sha256": catalog_sha,
            "domain_pattern_count": len(patterns), "vectors": selected,
            "evidence_tier": "E1_SEARCH_PRIOR_ONLY"}


# ---------------------------------------------------------------------------
# Provenance Contract & Strict Store-Role Separation (`PKG-22B`)
# ---------------------------------------------------------------------------
CANONICAL_STORE_ROLES: Dict[str, Dict[str, str]] = {
    "jetson/kuzu_tier1": {
        "host_id": "jetson",
        "store_id": "kuzu_tier1",
        "role": "tier1_edge_cpg_memory",
    },
    "vm/kuzu_cpg": {
        "host_id": "vm",
        "store_id": "kuzu_cpg",
        "role": "vm_l2_cpg_and_vector_store",
    },
    "pc/neo4j_l3": {
        "host_id": "pc",
        "store_id": "neo4j_l3",
        "role": "l3_cross_protocol_dual_graph",
    },
    "vm/sophia_sqlite": {
        "host_id": "vm",
        "store_id": "sophia_sqlite",
        "role": "episodic_feedback_and_refutations",
    },
}


def build_store_provenance_record(
    host_id: str,
    store_id: str,
    revision: str,
    checkpoint: int,
    digest: str,
    *,
    role: Optional[str] = None,
) -> Dict[str, Any]:
    """Build an explicit provenance record enforcing strict host/store role separation (`PKG-22B`)."""
    h = str(host_id or "").strip()
    s = str(store_id or "").strip()
    store_key = f"{h}/{s}"
    spec = CANONICAL_STORE_ROLES.get(store_key)
    if spec is None:
        raise ValueError(
            f"Unknown or conflated store role {store_key!r}; expected one of {sorted(CANONICAL_STORE_ROLES)}"
        )
    expected_role = spec["role"]
    eff_role = str(role or expected_role).strip()
    if eff_role != expected_role:
        raise ValueError(
            f"Role conflict for {store_key}: got {eff_role!r}, canonical role is {expected_role!r}"
        )
    return {
        "host_id": h,
        "store_id": s,
        "store_key": store_key,
        "role": eff_role,
        "revision": str(revision or "").strip(),
        "checkpoint": int(checkpoint),
        "digest": str(digest or "").strip(),
    }


def validate_store_provenance_readback(
    expected: Dict[str, Any],
    observed: Optional[Dict[str, Any]],
    *,
    edge_or_store_present: bool = True,
) -> Dict[str, Any]:
    """Validate provenance readback strictly (`MATCH` | `STALE` | `MISSING` | `MISMATCH`).
    Missing store/edge MUST return `MISSING`, never `MATCH` or silent zero findings (`PKG-22B`)."""
    exp_host = str(expected.get("host_id") or "").strip()
    exp_store = str(expected.get("store_id") or "").strip()
    exp_key = f"{exp_host}/{exp_store}"
    if not edge_or_store_present or not isinstance(observed, dict) or not observed:
        return {
            "status": "MISSING",
            "valid": False,
            "store_key": exp_key,
            "reason": "store_or_edge_missing",
        }

    obs_host = str(observed.get("host_id") or "").strip()
    obs_store = str(observed.get("store_id") or "").strip()
    obs_key = f"{obs_host}/{obs_store}"
    if not obs_host or not obs_store:
        return {
            "status": "MISSING",
            "valid": False,
            "store_key": exp_key,
            "reason": "provenance_identity_missing",
        }

    canonical = CANONICAL_STORE_ROLES.get(exp_key)
    obs_role = str(observed.get("role") or (canonical["role"] if canonical and obs_key == exp_key else "")).strip()
    exp_role = str(expected.get("role") or (canonical["role"] if canonical else "")).strip()
    if obs_key != exp_key or (exp_role and obs_role != exp_role):
        return {
            "status": "MISMATCH",
            "valid": False,
            "store_key": exp_key,
            "observed_store_key": obs_key,
            "reason": "host_or_store_role_mismatch",
        }

    exp_digest = str(expected.get("digest") or "").strip()
    obs_digest = str(observed.get("digest") or "").strip()
    if not obs_digest:
        return {
            "status": "MISSING",
            "valid": False,
            "store_key": exp_key,
            "reason": "digest_missing",
        }
    if exp_digest and obs_digest != exp_digest:
        return {
            "status": "MISMATCH",
            "valid": False,
            "store_key": exp_key,
            "reason": "digest_mismatch",
        }

    exp_rev = str(expected.get("revision") or "").strip()
    obs_rev = str(observed.get("revision") or "").strip()
    exp_cp = int(expected.get("checkpoint") or 0)
    obs_cp = int(observed.get("checkpoint") or 0)
    if (exp_rev and obs_rev != exp_rev) or (exp_cp > 0 and obs_cp != exp_cp):
        return {
            "status": "STALE",
            "valid": False,
            "store_key": exp_key,
            "reason": "revision_or_checkpoint_stale",
        }

    return {
        "status": "MATCH",
        "valid": True,
        "store_key": exp_key,
        "reason": "verified_readback_match",
    }

_LOCAL_LOCKS = set()
_LOCAL_LOCK_REFS: Dict[str, int] = {}
_LOCAL_LOCK_OWNERS: Dict[str, Tuple[int, bool]] = {}
_LOCAL_LOCK_OWNER_THREADS: Dict[str, int] = {}
_LOCAL_LOCK_RLOCKS: Dict[str, threading.RLock] = {}
_LOCAL_LOCKS_LOCK = threading.Lock()


def _get_path_rlock(str_path: str) -> threading.RLock:
    with _LOCAL_LOCKS_LOCK:
        rlock = _LOCAL_LOCK_RLOCKS.get(str_path)
        if rlock is None:
            rlock = threading.RLock()
            _LOCAL_LOCK_RLOCKS[str_path] = rlock
        return rlock


def _is_pid_alive(pid: int) -> bool:
    """Return True if a process ID is currently alive (best-effort across POSIX and Windows)."""
    if pid <= 0:
        return False
    if os.name == "posix":
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                err = kernel32.GetLastError()
                # ERROR_ACCESS_DENIED (5) means process exists; ERROR_INVALID_PARAMETER (87) means no such PID
                return err == 5
            try:
                exit_code = wintypes.DWORD()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return int(exit_code.value) == STILL_ACTIVE
                return True
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return True
    return True


@contextmanager
def acquire_edge_writer_lock(
    lock_path: Path | str,
    timeout_seconds: float = 10.0,
    retry_interval: float = 0.05,
):
    """Reusable thread-safe + cross-process file-lock context manager using RLock + O_CREAT | O_EXCL.

    Serializes concurrent threads in the same process via per-path `threading.RLock`
    while permitting genuine same-thread reentrancy (refcounted) and preserving
    compatibility with `edge_recovery.writer.lock` semantics across processes.
    """
    p = Path(lock_path).resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    str_path = str(p)
    tid = threading.get_ident()
    timeout_val = max(0.0, float(timeout_seconds))
    deadline = time.monotonic() + timeout_val
    rlock = _get_path_rlock(str_path)

    if not rlock.acquire(timeout=timeout_val):
        raise TimeoutError(f"Could not acquire edge writer lock at {lock_path} within {timeout_seconds}s")

    release_rlock_directly = True
    try:
        with _LOCAL_LOCKS_LOCK:
            if _LOCAL_LOCK_REFS.get(str_path, 0) > 0 and _LOCAL_LOCK_OWNER_THREADS.get(str_path) == tid:
                _LOCAL_LOCK_REFS[str_path] += 1
                _LOCAL_LOCKS.add(str_path)
                entered_reentrant = True
            else:
                entered_reentrant = False

        if entered_reentrant:
            release_rlock_directly = False
            try:
                yield p
            finally:
                _release_local_lock_ref(str_path, p, rlock)
            return

        fd = None
        created = False
        adopted = False
        while True:
            try:
                fd = os.open(str_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                try:
                    os.write(fd, f"{os.getpid()}:{tid}:{time.time()}".encode("utf-8"))
                except Exception:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
                    try:
                        p.unlink(missing_ok=True)
                    except OSError:
                        pass
                    raise
                created = True
                break
            except FileExistsError:
                try:
                    content = p.read_text(encoding="utf-8", errors="ignore")
                    if '"node_id"' in content:
                        adopted = True
                        break
                    if ":" in content:
                        pid_part = content.split(":", 1)[0].strip()
                        if pid_part.isdigit():
                            holder_pid = int(pid_part)
                            if holder_pid > 0 and holder_pid != os.getpid() and not _is_pid_alive(holder_pid):
                                try:
                                    p.unlink()
                                except OSError:
                                    pass
                                continue
                except Exception:
                    pass
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(max(0.001, float(retry_interval)), remaining))

        if not created and not adopted:
            raise TimeoutError(f"Could not acquire edge writer lock at {lock_path} within {timeout_seconds}s")

        with _LOCAL_LOCKS_LOCK:
            _LOCAL_LOCK_REFS[str_path] = 1
            _LOCAL_LOCK_OWNER_THREADS[str_path] = tid
            _LOCAL_LOCKS.add(str_path)
            if created and fd is not None:
                _LOCAL_LOCK_OWNERS[str_path] = (fd, True)
            else:
                _LOCAL_LOCK_OWNERS[str_path] = (-1, False)

        release_rlock_directly = False
        try:
            yield p
        finally:
            _release_local_lock_ref(str_path, p, rlock)
    finally:
        if release_rlock_directly:
            try:
                rlock.release()
            except RuntimeError:
                pass


def _release_local_lock_ref(str_path: str, lock_path: Path, rlock: Optional[threading.RLock] = None) -> None:
    owner_fd = -1
    should_unlink = False
    try:
        with _LOCAL_LOCKS_LOCK:
            remaining = _LOCAL_LOCK_REFS.get(str_path, 0) - 1
            if remaining > 0:
                _LOCAL_LOCK_REFS[str_path] = remaining
                return
            _LOCAL_LOCK_REFS.pop(str_path, None)
            _LOCAL_LOCK_OWNER_THREADS.pop(str_path, None)
            _LOCAL_LOCKS.discard(str_path)
            owner_fd, should_unlink = _LOCAL_LOCK_OWNERS.pop(str_path, (-1, False))
        if owner_fd >= 0:
            try:
                os.close(owner_fd)
            except OSError:
                pass
        if should_unlink:
            try:
                if lock_path.exists():
                    lock_path.unlink()
            except OSError:
                pass
    finally:
        if rlock is not None:
            try:
                rlock.release()
            except RuntimeError:
                pass

import re

_KUZU_HELPER_PYTHON: Optional[str] = None
_KUZU_WORKER_SCRIPT = r"""
import json, sys, kuzu

db = None
conn = None
for raw_line in sys.stdin:
    line = raw_line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
        op = req.get("op")
        if op == "open":
            db_path = req["db_path"]
            bp = int(req.get("buffer_pool_size") or 0)
            ro = bool(req.get("read_only", False))
            if bp > 0:
                db = kuzu.Database(db_path, buffer_pool_size=bp, read_only=ro)
            else:
                db = kuzu.Database(db_path, read_only=ro)
            conn = kuzu.Connection(db)
            sys.stdout.write(json.dumps({"ok": True}) + "\n")
            sys.stdout.flush()
        elif op == "execute":
            if conn is None:
                raise RuntimeError("Kuzu connection is closed")
            q = req["query"]
            params = req.get("params")
            res = conn.execute(q, params) if params else conn.execute(q)
            if isinstance(res, list):
                for item in res:
                    item.close()
                raise ValueError("query_as requires a single statement")
            try:
                cols = list(res.get_column_names()) if hasattr(res, "get_column_names") else []
                col_types = [str(v) for v in res.get_column_data_types()] if hasattr(res, "get_column_data_types") else []
                rows = []
                while res.has_next():
                    rows.append(res.get_next())
            finally:
                res.close()
            sys.stdout.write(json.dumps({"ok": True, "cols": cols, "col_types": col_types, "rows": rows}, default=str) + "\n")
            sys.stdout.flush()
        elif op == "close":
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
            try:
                if db is not None:
                    db.close()
            except Exception:
                pass
            conn = None
            db = None
            sys.stdout.write(json.dumps({"ok": True}) + "\n")
            sys.stdout.flush()
            break
    except BaseException as exc:
        sys.stdout.write(json.dumps({"ok": False, "error": str(exc), "exc_type": exc.__class__.__name__}) + "\n")
        sys.stdout.flush()
"""


def _discover_kuzu_helper_python() -> Optional[str]:
    repo_root = Path(__file__).resolve().parent.parent
    candidates = [
        os.environ.get("SHADOW_KUZU_PYTHON", "").strip(),
        str(repo_root / ".venv" / "Scripts" / "python.exe"),
        str(repo_root / ".venv" / "bin" / "python3"),
        "/opt/shadow/current/.venv/bin/python3",
        "/opt/shadow/current/.venv/bin/python",
        str(repo_root.parent / "Shadow1_FULL_BACKUP_20261030_PRE_REVERT" / ".venv" / "Scripts" / "python.exe"),
        "/home/or/venvs/shadow-gpu-current/bin/python3",
        "/home/or/shadow1/.venv/bin/python",
    ]
    for cand in candidates:
        if not cand:
            continue
        p = Path(cand)
        if not p.is_file():
            continue
        try:
            proc = subprocess.run(
                [str(p), "-c", "import kuzu"],
                capture_output=True,
                text=True,
                timeout=5.0,
            )
            if proc.returncode == 0:
                return str(p)
        except Exception:
            continue
    return None


class _ProxyQueryResult:
    def __init__(self, rows: List[Any], cols: List[str], col_types: List[str]) -> None:
        self._rows = list(rows)
        self._cols = list(cols)
        self._col_types = list(col_types)
        self._idx = 0

    def has_next(self) -> bool:
        return self._idx < len(self._rows)

    def get_next(self) -> List[Any]:
        row = self._rows[self._idx]
        self._idx += 1
        return row

    def get_column_names(self) -> List[str]:
        return list(self._cols)

    def get_column_data_types(self) -> List[str]:
        return list(self._col_types)

    def get_as_df(self) -> Any:
        import pandas as pd

        return pd.DataFrame(self._rows, columns=self._cols)

    def get_as_arrow(self) -> Any:
        import pyarrow as pa

        if not self._cols:
            return pa.table({})
        col_data = {col: [r[i] if i < len(r) else None for r in self._rows] for i, col in enumerate(self._cols)}
        return pa.table(col_data)

    def get_as_networkx(self) -> Any:
        import networkx as nx

        g = nx.DiGraph()
        for r_idx, row in enumerate(self._rows):
            if len(row) >= 2:
                g.add_edge(str(row[0]), str(row[1]), row_index=r_idx)
            elif len(row) == 1:
                g.add_node(str(row[0]))
        return g

    def get_as_torch_geometric(self) -> Any:
        raise RuntimeError("torch_geometric optional dependency not installed")

    def close(self) -> None:
        pass


class _ProxyDatabase:
    def __init__(self, db_path: str, buffer_pool_size: int = 0, read_only: bool = False) -> None:
        if not _KUZU_HELPER_PYTHON:
            raise RuntimeError("No Kuzu Python interpreter available")
        self.db_path = str(db_path)
        self.buffer_pool_size = int(buffer_pool_size)
        self.read_only = bool(read_only)
        self._lock = threading.RLock()
        self._closed = False
        self._proc = subprocess.Popen(
            [_KUZU_HELPER_PYTHON, "-u", "-c", _KUZU_WORKER_SCRIPT],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        resp = self._rpc(
            {
                "op": "open",
                "db_path": self.db_path,
                "buffer_pool_size": self.buffer_pool_size,
                "read_only": self.read_only,
            }
        )
        if not resp.get("ok"):
            err = str(resp.get("error") or "Failed to open Kuzu database")
            self.close()
            raise RuntimeError(err)

    def _rpc(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
                return {"ok": False, "error": "Kuzu proxy process not running"}
            try:
                self._proc.stdin.write(json.dumps(payload) + "\n")
                self._proc.stdin.flush()
                line = self._proc.stdout.readline()
                if not line:
                    stderr_out = ""
                    if self._proc.stderr is not None:
                        try:
                            stderr_out = self._proc.stderr.read()
                        except Exception:
                            pass
                    return {"ok": False, "error": f"Kuzu proxy EOF: {stderr_out.strip()}"}
                return json.loads(line)
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            proc = self._proc
            self._proc = None
            if proc is not None:
                try:
                    if proc.stdin is not None and not proc.stdin.closed:
                        proc.stdin.write(json.dumps({"op": "close"}) + "\n")
                        proc.stdin.flush()
                    proc.wait(timeout=3.0)
                except Exception:
                    try:
                        proc.kill()
                        proc.wait(timeout=1.0)
                    except Exception:
                        pass
                finally:
                    for stream in (proc.stdin, proc.stdout, proc.stderr):
                        if stream is not None:
                            try:
                                stream.close()
                            except Exception:
                                pass


class _ProxyConnection:
    def __init__(self, db: _ProxyDatabase) -> None:
        self._db = db
        self._closed = False

    def execute(self, query: str, params: Optional[Dict[str, Any]] = None) -> _ProxyQueryResult:
        if self._closed or self._db is None:
            raise RuntimeError("Kuzu connection is closed")
        if query.count(";") > 1 and query.strip().rstrip(";").find(";") != -1:
            raise ValueError("query_as requires a single statement")
        resp = self._db._rpc({"op": "execute", "query": query, "params": params})
        if not resp.get("ok"):
            err = str(resp.get("error") or "Kuzu execute failed")
            if resp.get("exc_type") == "ValueError":
                raise ValueError(err)
            raise RuntimeError(err)
        return _ProxyQueryResult(
            rows=resp.get("rows") or [],
            cols=resp.get("cols") or [],
            col_types=resp.get("col_types") or [],
        )

    def close(self) -> None:
        self._closed = True


class _ProxyKuzuModule:
    Database = _ProxyDatabase
    Connection = _ProxyConnection


try:
    import kuzu
except ImportError:
    _KUZU_HELPER_PYTHON = _discover_kuzu_helper_python()
    kuzu = _ProxyKuzuModule() if _KUZU_HELPER_PYTHON else None  # Fallback for environments without kuzu installed


# 30 Canonical Move Defect Classes (docs/10_*)
DEFECT_CLASSES_30 = [
    ("A1", "U256/U128 Shift & Overflow Boundary", "Betrag", "producer", "Bit-shift or integer boundary truncation in Q64.64/u256 math (Cetus-class)."),
    ("A2", "Division-Before-Multiplication Truncation", "Betrag", "producer", "Precision loss via integer division prior to multiplication."),
    ("A3", "Decimal Normalization Drift", "Betrag", "producer", "Mismatched Coin<T> decimals (e.g. 6 vs 8 vs 9) across reserves/pools."),
    ("A4", "Micro-Drain Rounding Asymmetry", "Betrag", "monetizer", "Directional rounding favors caller on mint/redeem or swap/withdraw loops."),
    ("A5", "Zero-Share / First-Depositor Inflation", "Betrag", "producer", "Empty pool or reserve share ratio manipulation via direct donation or dust."),
    ("B1", "Share-to-Asset Exchange Rate Drift", "Betrag", "propagator", "Exchange rate diverges between deposit receipt shares and underlying reserve."),
    ("B2", "Unaccounted Fee / Rebate Extraction", "Betrag", "monetizer", "Fee accumulator or rebate claim bypasses reserve solvency check."),
    ("B3", "Debt Index & Interest Accrual Desync", "Position", "propagator", "Borrow index updates out of order relative to collateral valuation."),
    ("B4", "Cross-Reserve Collateral Double Counting", "Position", "propagator", "Same underlying collateral or wrapper credited across isolated/prime markets."),
    ("B5", "Virtual Reserve / Cached Balance Stale Read", "Position", "propagator", "Cached balance read before write commit across composed PTB calls."),
    ("C1", "Missing Admin/Market Capability Guard", "Berechtigung", "producer", "Public/entry function mutates privileged configuration without Cap reference."),
    ("C2", "Capability Leak via public_transfer", "Berechtigung", "producer", "Privileged capability struct has store ability allowing unguarded transfer."),
    ("C3", "Public(package) / Friend Boundary Bypass", "Berechtigung", "producer", "Exposed helper function callable outside intended router module."),
    ("C4", "Delegated Authority / Witness Spoofing", "Berechtigung", "propagator", "Generic type witness or adapter authority not bound to canonical package."),
    ("C5", "Emergency Pause / Circuit Breaker Asymmetry", "Berechtigung", "propagator", "Pause blocks repayment/liquidation while allowing debt or price drift."),
    ("D1", "Unbound Hot-Potato Receipt Substitution", "Objekt", "producer", "Flash-loan or swap receipt lacks originating pool/market ObjectID check."),
    ("D2", "Package Upgrade Version Guard Omission", "Objekt", "propagator", "Legacy v1 entry function mutates SharedObject after v2 migration."),
    ("D3", "Dynamic Field Key Collision / Orphan State", "Objekt", "propagator", "Dynamic field key unisolated across user positions or package upgrades."),
    ("D4", "Shared-Object Lock / Congestion Starvation", "Objekt", "propagator", "High-contention shared object ordering delays critical keeper/liquidation PTB."),
    ("D5", "Historical Object Schema Desync Post-Upgrade", "Objekt", "producer", "Old user Position object interacts with upgraded Reserve logic under stale invariants."),
    ("E1", "Oracle Staleness & Cross-Feed Lag", "Zeit", "producer", "Primary/secondary oracle price timestamp or epoch lags Clock (0x6)."),
    ("E2", "Pyth Confidence Interval / EMA Widening", "Zeit", "propagator", "Wide confidence interval accepted as spot point price during volatility."),
    ("E3", "Checkpoint / Epoch Boundary Arbitrage", "Zeit", "producer", "State transition straddles Sui epoch boundary or staking reward distribution."),
    ("E4", "TWAP / Window Priming Across Checkpoints", "Zeit", "producer", "Multi-checkpoint state priming shifts windowed oracle or rate model."),
    ("E5", "Timestamp Monotonicity Assumption Breach", "Zeit", "producer", "Strict inequality vs >= timestamp check causes abort or zero-delta bypass."),
    ("F1", "Zero-Principal Flash-Loan Capital Amplification", "Betrag", "monetizer", "Same-PTB flash loan amplifies state delta without prefunded capital."),
    ("F2", "Liquidation Close-Factor & Bad-Debt Dust Bypass", "Position", "monetizer", "Partial liquidation leaves sub-threshold dust position with unbacked debt."),
    ("F3", "Cross-Protocol Vault/DEX/Lending Re-Entrant Composition", "Position", "monetizer", "PTB chains DEX swap -> Oracle/Vault valuation -> Lending borrow/redeem."),
    ("F4", "Wrapper / Bridged Coin Semantic Mismatch", "Nachricht", "monetizer", "Bridged/wrapped asset breaks canonical issuer or fee-on-transfer invariant."),
    ("F5", "Cross-Chain Message / Replay Digest Forgery", "Nachricht", "monetizer", "Bridge message payload or emitter chain ID lacks replay/domain separation."),
]

# 14 Historical Baseline DeFi Protocols (kept at len==14 for v11 compatibility; real 64-hex digests)
PROTOCOLS_14 = [
    ("PROTO-NAVI", "NAVI_Prime", "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca", "Tier_1_Lending", True),
    ("PROTO-CETUS", "Cetus_CLMM", "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb", "Tier_1_DEX", True),
    ("PROTO-DEEPBOOK", "DeepBook_v3", "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809", "Tier_1_CLOB", True),
    ("PROTO-SUILEND", "Suilend", "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf", "Tier_1_Lending", True),
    ("PROTO-SCALLOP", "Scallop", "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf", "Tier_1_Lending", True),
    ("PROTO-BUCKET", "Bucket_Protocol", "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2", "Tier_2_CDP", True),
    ("PROTO-PYTH", "Pyth_Network", "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e", "Tier_1_Oracle", False),
    ("PROTO-HAEDAL", "Haedal_LST", "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d", "Tier_2_LST", True),
    ("PROTO-VOLO", "Volo_LST", "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55", "Tier_2_LST", True),
    ("PROTO-AFTERMATH", "Aftermath", "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c", "Tier_1_Perps", True),
    ("PROTO-BLUEFIN", "Bluefin", "0x3aa59e9192647d17e01f3738c4c39812e9e9745a4f8b9261654909a7272d06b9", "Tier_1_DEX", True),
    ("PROTO-TYPUS", "Typus", "0x322ef74c9091a8b67b1a14c2a3a6880886b6476d1564a85a269c0d8d59b99044", "Tier_2_Options", True),
    ("PROTO-TURBOS", "Turbos_Finance", "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1", "Tier_2_DEX", True),
    ("PROTO-KRIYA", "Kriya_DEX", "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66", "Tier_2_DEX", True),
]

# 17 Canonical Production Sui Protocols & Oracle Suite (PKG-49 / §27.1-27.2)
PROTOCOLS_17 = PROTOCOLS_14 + [
    ("PROTO-FLOWX", "FlowX_CLMM", "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0", "Tier_2_DEX", True),
    ("PROTO-NEMO", "Nemo_Yield", "0x46b3b0343a91651e5b27147c8a9198229d3a3a0808b90d35f0b8a8b1a9e77153", "Tier_2_Yield", True),
    ("PROTO-WORMHOLE", "Wormhole_Bridge", "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a", "Tier_1_Bridge", True),
]

# 4 Canonical Oracle Providers
ORACLES_4 = [
    (
        "Pyth",
        "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
        "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8",
        60000,
    ),
    (
        "Supra",
        "0x508e2943123b12c86694a442c444ca10b0976bf796d3f1244d3803c14210f4c4",
        "0x4258c92882f704f87833a4319a9e1a0362a39e32c96c568ecae636ff6c4a861d",
        90000,
    ),
    (
        "Switchboard",
        "0x9bd7e1586a2f1de4c59987021c1e2bf51a192a4942fe33f39d247eb2a1c3f1c7",
        "0x72b021217ca3fe68922a192990109c6984e91504b4b63c65d38f94218a93f1a5",
        120000,
    ),
    (
        "x_oracle",
        "0xca441b44943c16be0e6e23c5a955bb971537ea3289ae8016fb33fffe1fd210f4",
        "0x1568865ed9a0b5edaa22f702461804f314a37f2c235774a4387ded36ddb61a33",
        180000,
    ),
]

NON_TEST_EXCLUSION_TOKENS: Tuple[str, ...] = (
    "test_",
    "_test",
    "_tests",
    "::tests::",
    "mock",
    "fixture",
    "for_testing",
    "defensive_audit",
    "isolated_markets",
    "example_",
    "dummy_",
    "benchmark_",
)

PRODUCTION_DEFI_PROTOCOL_TOKENS: Tuple[str, ...] = (
    "navi",
    "cetus",
    "deepbook",
    "suilend",
    "scallop",
    "bucket",
    "pyth",
    "supra",
    "switchboard",
    "x_oracle",
    "xoracle",
    "haedal",
    "volo",
    "aftermath",
    "bluefin",
    "typus",
    "turbos",
    "kriya",
    "krya",
    "flowx",
    "nemo",
    "bridge",
    "wormhole",
)

PRODUCTION_DEFI_ACTION_TOKENS: Tuple[str, ...] = (
    "liquidat",
    "flash",
    "borrow",
    "repay",
    "swap",
    "withdraw",
    "deposit",
    "redeem",
    "mint",
    "burn",
    "oracle",
    "price",
    "feed",
    "clock",
    "reserve",
    "obligation",
    "collateral",
    "margin",
    "vault",
    "pool",
    "stake",
    "unstake",
    "checked_shl",
    "tick",
    "bridge",
)


def is_test_or_mock_symbol(
    function_name: str = "",
    module_name: str = "",
    package_name: str = "",
) -> bool:
    """Return True if a Move symbol belongs to test, mock, or calibration harness code."""
    combined = f"{package_name}::{module_name}::{function_name}".lower()
    if any(tok in combined for tok in NON_TEST_EXCLUSION_TOKENS):
        return True
    mod_l = module_name.strip().lower()
    fn_l = function_name.strip().lower()
    if mod_l in ("test", "tests", "mock", "mocks") or fn_l == "test":
        return True
    return False


def precision_loss_oracle_utility_fp(
    signal: Optional[Dict[str, Any]],
    *,
    source_digest: Optional[str] = None,
) -> Tuple[bool, str]:
    """Identify low-utility numeric-oracle hints without rejecting findings.

    This only classifies whether a PrecisionLossOracle hint is useful enough to
    rank. It is not a vulnerability verdict or evidence gate. Missing or
    mismatched provenance is intentionally retained for review, never filtered.
    """
    if not isinstance(signal, dict):
        return False, "missing_or_non_object_signal"
    source_kind = signal.get("source_kind") if "source_kind" in signal else signal.get("source")
    detector = signal.get("detector") if "detector" in signal else signal.get("oracle")
    accepted_aliases = {"precisionlossoracle", "precision_loss_oracle", "precision-loss-oracle"}
    if not isinstance(source_kind, str) or source_kind.strip().casefold() not in accepted_aliases:
        # A detector tag alone is insufficient provenance to classify another source.
        return False, "not_precision_loss_oracle"
    if "source_kind" in signal and "source" in signal:
        source_alias = signal.get("source")
        if not isinstance(source_alias, str) or source_alias.strip().casefold() not in accepted_aliases:
            return False, "source_alias_mismatch_preserved"
    if detector is not None and (not isinstance(detector, str) or detector.strip().casefold() not in accepted_aliases):
        return False, "detector_source_mismatch_preserved"
    if "detector" in signal and "oracle" in signal:
        oracle_alias = signal.get("oracle")
        if not isinstance(oracle_alias, str) or oracle_alias.strip().casefold() not in accepted_aliases:
            return False, "detector_alias_mismatch_preserved"
    if signal.get("confirmed") or signal.get("native_replay") or signal.get("verified_finding"):
        return False, "confirmed_or_replayed_signal_preserved"
    if not source_digest:
        return False, "source_digest_unavailable_preserved"
    observed_digest = signal.get("source_digest") if "source_digest" in signal else signal.get("package_digest")
    if not isinstance(source_digest, str) or not isinstance(observed_digest, str):
        return False, "source_digest_invalid_type_preserved"
    observed_digest = observed_digest.strip().lower()
    expected_digest = source_digest.strip().lower()
    if not observed_digest or not expected_digest or observed_digest != expected_digest:
        return False, "source_digest_mismatch_preserved"
    confidence = signal.get("confidence")
    try:
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise TypeError("confidence must be a numeric JSON value")
        score = float(confidence)
    except (TypeError, ValueError, OverflowError):
        return False, "confidence_missing_or_invalid_preserved"
    if not math.isfinite(score) or not 0.0 <= score <= 1.0:
        return False, "confidence_out_of_range_preserved"
    has_numeric_site = any(
        isinstance(signal.get(key), (str, int))
        and not isinstance(signal.get(key), bool)
        and bool(str(signal.get(key)).strip())
        for key in ("function_id", "function_name", "location", "pc")
    )
    if not has_numeric_site and score < 0.75:
        return True, "unlocated_low_confidence_utility_hint"
    return False, "useful_or_grounded_hint_preserved"


def build_production_defi_priority_index(
    eval_space_path: Optional[Path | str] = None,
    function_nodes_path: Optional[Path | str] = None,
    module_nodes_path: Optional[Path | str] = None,
    top_k: int = 100,
    max_eval_scan: Optional[int] = None,
) -> Dict[str, Any]:
    """Build a prioritized non-test Production-DeFi & Oracle index over the 373,740 space and bulk Move functions.

    Excludes `*_tests`, `test_*`, mocks, and calibration harnesses so adaptive execution
    focuses on real mainnet DeFi/Oracle entrypoints and critical state-mutating functions.
    """
    import gzip

    repo_root = Path(__file__).resolve().parent.parent
    eval_path = Path(eval_space_path) if eval_space_path else (repo_root / "data" / "corpus" / "function_defect_eval_space_373740.jsonl.gz")
    fn_path = Path(function_nodes_path) if function_nodes_path else (repo_root / "data" / "corpus" / "canonical_function_nodes_bulk.jsonl")
    mod_path = Path(module_nodes_path) if module_nodes_path else (repo_root / "data" / "corpus" / "canonical_module_nodes_bulk.jsonl")

    modules_by_id: Dict[str, Dict[str, Any]] = {}
    if mod_path.exists():
        with open(mod_path, "r", encoding="utf-8") as mf:
            for line in mf:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                mid = str(rec.get("node_id") or "")
                if mid:
                    modules_by_id[mid] = rec

    sev_weights = {"CRITICAL": 1.0, "HIGH": 0.72, "MEDIUM": 0.40, "LOW": 0.15}
    oracle_tokens = ("pyth", "supra", "switchboard", "x_oracle", "xoracle", "oracle", "price", "clock")

    fn_meta_by_id: Dict[str, Dict[str, Any]] = {}
    fn_bulk_total = 0
    fn_bulk_filtered_tests = 0
    fn_bulk_prod_count = 0
    fn_path_exists = fn_path.exists()
    if fn_path_exists:
        with open(fn_path, "r", encoding="utf-8") as ff:
            for line in ff:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                fn_bulk_total += 1
                fn_id = str(rec.get("node_id") or "")
                mid = str(rec.get("module_id") or "")
                mod_rec = modules_by_id.get(mid, {})
                mod_name = str(mod_rec.get("module_name") or "")
                pkg_id = str(mod_rec.get("package_id") or "")
                fn_name = str(rec.get("function_name") or "")
                if is_test_or_mock_symbol(fn_name, mod_name, pkg_id):
                    fn_bulk_filtered_tests += 1
                    continue
                fn_bulk_prod_count += 1
                if fn_id:
                    combined_l = f"{pkg_id}::{mod_name}::{fn_name}".lower()
                    is_oracle = any(tok in combined_l for tok in oracle_tokens)
                    is_entry = bool(rec.get("is_entry", False))
                    takes_mut = bool(rec.get("takes_mut_state", False))
                    proto_hits = sum(1 for tok in PRODUCTION_DEFI_PROTOCOL_TOKENS if tok in combined_l)
                    action_hits = sum(1 for tok in PRODUCTION_DEFI_ACTION_TOKENS if tok in combined_l)
                    static_boost = (
                        (0.45 if is_oracle else 0.0)
                        + (0.35 if takes_mut else 0.0)
                        + (0.20 if is_entry else 0.0)
                        + min(0.60, proto_hits * 0.30)
                        + min(0.50, action_hits * 0.15)
                    )
                    fn_meta_by_id[fn_id] = {
                        "module_name": mod_name,
                        "package_id": pkg_id,
                        "function_name": fn_name,
                        "is_entry": is_entry,
                        "takes_mut_state": takes_mut,
                        "visibility": str(rec.get("visibility") or "public"),
                        "is_oracle_linked": is_oracle,
                        "static_boost": static_boost,
                    }

    total_scanned = 0
    filtered_test_or_mock = 0
    precision_loss_utility_hints = 0
    production_candidates = 0
    oracle_linked_count = 0
    best_by_function: Dict[str, Dict[str, Any]] = {}

    if eval_path.exists():
        opener = gzip.open if str(eval_path).endswith(".gz") else open
        with opener(eval_path, "rt", encoding="utf-8") as ef:
            for line in ef:
                if not line.strip():
                    continue
                row = json.loads(line)
                total_scanned += 1
                fn_id = str(row.get("function_node_id") or "")
                fn_name = str(row.get("function_name") or "")
                fn_meta = fn_meta_by_id.get(fn_id) if fn_id else None

                if fn_meta is None:
                    if fn_id and fn_path_exists:
                        filtered_test_or_mock += 1
                        if max_eval_scan and total_scanned >= max_eval_scan:
                            break
                        continue
                    mid = str(row.get("module_id") or "")
                    mod_rec = modules_by_id.get(mid, {})
                    mod_name = str(mod_rec.get("module_name") or "")
                    pkg_id = str(mod_rec.get("package_id") or "")
                    if is_test_or_mock_symbol(fn_name, mod_name, pkg_id):
                        filtered_test_or_mock += 1
                        if max_eval_scan and total_scanned >= max_eval_scan:
                            break
                        continue
                    combined_l = f"{pkg_id}::{mod_name}::{fn_name}".lower()
                    is_oracle_linked = any(tok in combined_l for tok in oracle_tokens)
                    is_entry = False
                    takes_mut = False
                    static_boost = (
                        (0.45 if is_oracle_linked else 0.0)
                        + min(0.60, sum(1 for tok in PRODUCTION_DEFI_PROTOCOL_TOKENS if tok in combined_l) * 0.30)
                        + min(0.50, sum(1 for tok in PRODUCTION_DEFI_ACTION_TOKENS if tok in combined_l) * 0.15)
                    )
                else:
                    mod_name = fn_meta["module_name"]
                    pkg_id = fn_meta["package_id"]
                    is_oracle_linked = fn_meta["is_oracle_linked"]
                    is_entry = fn_meta["is_entry"]
                    takes_mut = fn_meta["takes_mut_state"]
                    static_boost = fn_meta["static_boost"]

                production_candidates += 1
                if is_oracle_linked:
                    oracle_linked_count += 1

                sev = str(row.get("severity") or "MEDIUM").upper()
                try:
                    pw = float(row.get("priority_weight") or 0.0)
                except (TypeError, ValueError, OverflowError):
                    pw = 0.0
                if not math.isfinite(pw):
                    pw = 0.0
                priority_score = round(pw + sev_weights.get(sev, 0.25) + static_boost, 4)

                # Optional upstream hint is honored only when the row carries its
                # own digest binding; ordinary corpus records have no such field.
                utility_hint = row.get("precision_loss_oracle_hint")
                source_binding = row.get("code_fingerprint") if "code_fingerprint" in row else row.get("package_digest")
                utility_filtered, utility_reason = precision_loss_oracle_utility_fp(
                    utility_hint if isinstance(utility_hint, dict) else None,
                    source_digest=source_binding if isinstance(source_binding, str) else None,
                )
                if utility_filtered:
                    # Keep the candidate and provenance visible; only apply a
                    # bounded ranking demotion. Never change witness/finding state.
                    priority_score = round(priority_score - 0.25, 4)
                    precision_loss_utility_hints += 1

                dedup_key = fn_id or f"{mod_name}::{fn_name}"
                prev = best_by_function.get(dedup_key)
                if prev is None or priority_score > prev["priority_score"]:
                    best_by_function[dedup_key] = {
                        "eval_vector_id": row.get("eval_vector_id"),
                        "function_node_id": fn_id,
                        "package_id": pkg_id,
                        "module_name": mod_name,
                        "function_name": fn_name,
                        "defect_class_id": row.get("defect_class_id"),
                        "severity": sev,
                        "priority_weight": pw,
                        "priority_score": priority_score,
                        "precision_loss_oracle_utility_demoted": utility_filtered,
                        "precision_loss_oracle_utility_reason": utility_reason if isinstance(utility_hint, dict) else None,
                        "is_oracle_linked": is_oracle_linked,
                        "is_entry": is_entry,
                        "takes_mut_state": takes_mut,
                        "assigned_primary_tool": str(row.get("assigned_primary_tool") or "movy_concolic").replace("belobog", "movy").replace("Belobog", "Movy"),
                        "assigned_secondary_tool": str(row.get("assigned_secondary_tool") or "sui_prover").replace("belobog", "movy").replace("Belobog", "Movy"),
                    }

                if max_eval_scan and total_scanned >= max_eval_scan:
                    break

    ranked = sorted(
        best_by_function.values(),
        key=lambda item: (-item["priority_score"], -item["priority_weight"], item["function_name"]),
    )
    return {
        "eval_space_path": str(eval_path),
        "total_eval_rows_scanned": total_scanned,
        "filtered_test_or_mock_eval_rows": filtered_test_or_mock,
        "precision_loss_oracle_utility_hints_demoted": precision_loss_utility_hints,
        "production_eval_rows": production_candidates,
        "oracle_linked_eval_rows": oracle_linked_count,
        "unique_production_functions": len(best_by_function),
        "function_bulk_total": fn_bulk_total,
        "function_bulk_filtered_tests": fn_bulk_filtered_tests,
        "function_bulk_production": fn_bulk_prod_count,
        "top_k_requested": top_k,
        "top_priority_targets": ranked[: max(1, top_k)],
    }


def quarantine_torn_kuzu_wal_if_sigsegv(db_path: str | Path) -> Dict[str, Any]:
    """Probe Kùzu database in an isolated child subprocess when a non-empty `.wal` file exists.

    If and only if the child subprocess terminates with a native crash signal (`returncode < 0`,
    such as `-11` `SIGSEGV` or `-6` `SIGABRT` caused by a torn `.wal` replay), quarantine-renames
    the `.wal` file to `<wal_path>.quarantined_<ts>` (preserving bytes for forensics and NEVER
    deleting or resetting `db_path`) and re-verifies read-only opening (`returncode == 0`).
    """
    p = Path(db_path)
    if os.environ.get("SHADOW_KUZU_WAL_PROBED") == "1":
        return {
            "db_path": str(p),
            "wal_present": False,
            "probed": False,
            "quarantined": False,
            "quarantined_wal_path": None,
            "skipped_env_guard": True,
        }
    if not p.exists():
        return {
            "db_path": str(p),
            "wal_present": False,
            "probed": False,
            "quarantined": False,
            "quarantined_wal_path": None,
        }

    wal_candidates: List[Path] = [Path(f"{p}.wal")]
    if p.is_dir():
        wal_candidates.append(p / ".wal")

    active_wal: Optional[Path] = None
    for cand in wal_candidates:
        try:
            if cand.exists() and cand.is_file() and cand.stat().st_size > 0:
                active_wal = cand
                break
        except OSError:
            continue

    if active_wal is None:
        return {
            "db_path": str(p),
            "wal_present": False,
            "probed": False,
            "quarantined": False,
            "quarantined_wal_path": None,
        }

    env = os.environ.copy()
    env["SHADOW_KUZU_WAL_PROBED"] = "1"
    env["SHADOW_KUZU_PROBE_PATH"] = str(p)
    probe_cmd = [
        _KUZU_HELPER_PYTHON or sys.executable,
        "-c",
        "import kuzu, os; kuzu.Database(os.environ['SHADOW_KUZU_PROBE_PATH'], read_only=True)",
    ]
    try:
        proc = subprocess.run(
            probe_cmd,
            capture_output=True,
            text=True,
            timeout=5.0,
            env=env,
        )
    except Exception as exc:
        return {
            "db_path": str(p),
            "wal_present": True,
            "wal_path": str(active_wal),
            "probed": True,
            "quarantined": False,
            "quarantined_wal_path": None,
            "error": str(exc),
        }

    rc = int(proc.returncode)
    is_native_crash = rc < 0 or (
        os.name == "nt"
        and (
            rc in (3221225477, 3221226505, 3221225512, -1073741819, -1073740791)
            or (rc & 0xFFFFFFFF) in (0xC0000005, 0xC0000409, 0xC0000028)
        )
    )
    if is_native_crash:
        active_wal_res = active_wal.resolve()
        wal_dir = active_wal_res.parent
        ts = int(time.time())
        quarantined_path = (wal_dir / f"{active_wal_res.name}.quarantined_{ts}").resolve()
        suffix_idx = 1
        while quarantined_path.exists():
            quarantined_path = (wal_dir / f"{active_wal_res.name}.quarantined_{ts}_{suffix_idx}").resolve()
            suffix_idx += 1
        if not quarantined_path.is_relative_to(wal_dir):
            raise ValueError(f"Quarantined WAL path escapes DB directory: {quarantined_path}")
        os.replace(str(active_wal_res), str(quarantined_path))

        reverify_rc: Optional[int] = None
        reverified = False
        try:
            reverify_proc = subprocess.run(
                probe_cmd,
                capture_output=True,
                text=True,
                timeout=5.0,
                env=env,
            )
            reverify_rc = int(reverify_proc.returncode)
            reverified = reverify_rc == 0
        except Exception:
            reverified = False

        return {
            "db_path": str(p),
            "wal_present": True,
            "wal_path": str(active_wal),
            "probed": True,
            "probe_returncode": rc,
            "quarantined": True,
            "quarantined_wal_path": str(quarantined_path),
            "reverified": reverified,
            "reverified_returncode": reverify_rc,
        }

    return {
        "db_path": str(p),
        "wal_present": True,
        "wal_path": str(active_wal),
        "probed": True,
        "probe_returncode": rc,
        "quarantined": False,
        "quarantined_wal_path": None,
        "reverified": rc == 0,
        "reverified_returncode": rc,
    }


def _default_kuzu_l1_db_path() -> str:
    env_path = os.environ.get("SHADOW_KUZU_L1_DB_PATH", "").strip()
    if env_path:
        return env_path
    return str(Path(__file__).resolve().parent.parent / "data" / "memory" / "kuzu_db")


def _read_kuzu_table_catalog(conn: Any) -> Dict[str, str]:
    """Read ``SHOW_TABLES`` without assuming one native result implementation.

    Kuzu's native and subprocess-proxy results expose the same columns, but
    Ladybug/legacy adapters may omit the id/comment columns or use a
    ``table_name``/``table_type`` spelling.  Returning an empty catalog on a
    probe error is intentional: callers must classify that as ``unknown``
    rather than turning an unreadable schema into a successful empty graph.
    """
    if conn is None:
        return {}
    result = None
    tables: Dict[str, str] = {}
    try:
        result = conn.execute("CALL SHOW_TABLES() RETURN *;")
        columns = (
            [str(value).strip().lower() for value in result.get_column_names()]
            if hasattr(result, "get_column_names")
            else []
        )

        def _column_index(*names: str) -> Optional[int]:
            for name in names:
                if name in columns:
                    return columns.index(name)
            return None

        name_idx = _column_index("name", "table_name", "table name")
        type_idx = _column_index("type", "table_type", "table type")
        while result.has_next():
            row = result.get_next()
            if isinstance(row, dict):
                raw_name = next(
                    (row.get(key) for key in ("name", "table_name", "table name") if key in row),
                    None,
                )
                raw_type = next(
                    (row.get(key) for key in ("type", "table_type", "table type") if key in row),
                    "",
                )
            else:
                values = list(row) if isinstance(row, (list, tuple)) else [row]
                # Kuzu 0.11/Ladybug 0.24 use [id, name, type, ...].  The
                # fallback is deliberately conservative for name-only adapters.
                ni = 1 if name_idx is None and len(values) > 1 else name_idx
                ti = 2 if type_idx is None and len(values) > 2 else type_idx
                raw_name = values[ni] if ni is not None and len(values) > ni else (values[0] if values else None)
                raw_type = values[ti] if ti is not None and len(values) > ti else ""
            name = str(raw_name or "").strip()
            if name:
                tables[name] = str(raw_type or "").strip().upper()
    except Exception:
        return {}
    finally:
        if result is not None and hasattr(result, "close"):
            try:
                result.close()
            except Exception:
                pass
    return tables


def detect_kuzu_schema_tag(conn: Any) -> str:
    """Classify only a complete, readable Kuzu/Ladybug graph schema.

    Returns:
      - `"l2_movy"`: Movy L2 graph (`Function`, `SharedObject`, `Package`, `Oracle`)
      - `"l1_cpg"`: CPG & Dual-Graph L1 (`FunctionNode`, `ProtocolNode`, `DualGraphNode`, `MissionTripletNode`)
      - `"unknown"`: empty, unrecognized, or unreadable catalog
    """
    catalog = _read_kuzu_table_catalog(conn)
    # Match names case-insensitively across native/proxy/Ladybug adapters,
    # while retaining the table type whenever the backend exposes it.
    table_names = {name.lower(): kind for name, kind in catalog.items()}
    l2_anchors = {"Function", "SharedObject", "Package", "Oracle"}
    l1_anchors = {"FunctionNode", "ProtocolNode", "DualGraphNode", "MissionTripletNode"}

    def _complete(anchors: set[str]) -> bool:
        for anchor in anchors:
            kind = table_names.get(anchor.lower())
            if kind is None or (kind and kind != "NODE"):
                return False
        return True

    if _complete(l2_anchors):
        return "l2_movy"
    if _complete(l1_anchors):
        return "l1_cpg"
    return "unknown"


class KuzuCpgEngine:
    """Manages the embedded Kùzu CPG and Dual-Graph database on Spot-VM, Jetson Orin Nano, and PC."""

    @staticmethod
    def _detect_default_buffer_mb() -> int:
        """Select 1024 MB on >=16 GiB hosts (VM) and 450 MB on small-RAM edge nodes (Jetson)."""
        env_mb = os.environ.get("SHADOW_KUZU_CPG_BUFFER_MB", "").strip()
        if env_mb.isdigit() and int(env_mb) >= 128:
            return int(env_mb)
        try:
            if hasattr(os, "sysconf") and "SC_PHYS_PAGES" in os.sysconf_names:
                pages = os.sysconf("SC_PHYS_PAGES")
                psize = os.sysconf("SC_PAGE_SIZE")
                total_gb = (pages * psize) / (1024 ** 3)
                return 4096 if total_gb >= 16.0 else 450
            if os.path.isfile("/proc/meminfo"):
                with open("/proc/meminfo", "r", encoding="utf-8", errors="ignore") as mf:
                    for line in mf:
                        if line.startswith("MemTotal:"):
                            kb = int(line.split()[1])
                            return 1024 if kb >= 16 * 1024 * 1024 else 450
        except Exception:
            pass
        return 450

    @staticmethod
    def _assert_reset_isolated_test_path(db_path: str) -> Path:
        """Permit destructive reset only under an actual pytest temp root, never production."""
        forbidden = RuntimeError("PRODUCTION_DB_RESET_FORBIDDEN")
        try:
            path = Path(db_path).resolve(strict=False)
            temp_root = Path(tempfile.gettempdir()).resolve(strict=False)
            relative = path.relative_to(temp_root)
            parts = tuple(part.lower() for part in relative.parts)
            # pytest tmp_path lives beneath pytest-of-*/pytest-N; plain /tmp is not enough.
            if (
                len(parts) < 3
                or not parts[0].startswith("pytest-of-")
                or not parts[1].startswith("pytest-")
                or not parts[1][7:].isdigit()
                or any(part in {"shadow-data", "data", "memory", "movy_engine"} for part in parts)
                or not path.parent.is_dir()
            ):
                raise forbidden
            # Resolve links for the actual directory too; the candidate DB may not exist yet.
            if not path.parent.resolve(strict=True).is_relative_to(temp_root):
                raise forbidden
            if not path.is_relative_to(temp_root):
                raise forbidden
            return path
        except (OSError, ValueError) as exc:
            raise forbidden from exc

    def __init__(
        self,
        db_path: Optional[str] = None,
        max_db_size_mb: Optional[int] = None,
        reset_existing: bool = False,
        read_only: bool = False,
    ) -> None:
        self.db_path = str(db_path) if db_path else _default_kuzu_l1_db_path()
        reset_target: Optional[Path] = None
        if reset_existing:
            # Validate before mkdir, writer lock, WAL quarantine or Kuzu open, even if Kuzu is unavailable.
            reset_target = self._assert_reset_isolated_test_path(self.db_path)
        eff_mb = int(max_db_size_mb) if max_db_size_mb is not None else self._detect_default_buffer_mb()
        self.max_db_size_mb = eff_mb
        self.lock_path = Path(self.db_path).parent / "edge_recovery.writer.lock"
        self.db = None
        self.conn = None
        self.read_only = bool(read_only)
        self._writer_lock_cm: Any = None
        self.last_wal_quarantine_report: Optional[Dict[str, Any]] = None
        if kuzu is not None:
            p = Path(self.db_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            buffer_pool_size = eff_mb * 1024 * 1024
            if read_only and not reset_existing:
                if not p.exists():
                    raise RuntimeError(
                        f"Kùzu read_only=True requires existing database at {self.db_path}"
                    )
                self.last_wal_quarantine_report = quarantine_torn_kuzu_wal_if_sigsegv(self.db_path)
                last_ro_exc: Optional[Exception] = None
                for attempt in range(12):
                    try:
                        self.db = kuzu.Database(
                            self.db_path, buffer_pool_size=buffer_pool_size, read_only=True
                        )
                        self.conn = kuzu.Connection(self.db)
                        self.read_only = True
                        last_ro_exc = None
                        break
                    except Exception as ro_exc:
                        last_ro_exc = ro_exc
                        msg_l = str(ro_exc).lower()
                        if "lock" in msg_l and "simulated" not in msg_l and attempt < 11:
                            time.sleep(0.1)
                            continue
                        break
                if last_ro_exc is not None:
                    self.close()
                    raise RuntimeError(
                        f"Kùzu read-only open failed at {self.db_path} (fail-closed, no RW fallback): {last_ro_exc}"
                    ) from last_ro_exc
            else:
                lock_cm = acquire_edge_writer_lock(self.lock_path)
                lock_cm.__enter__()
                self._writer_lock_cm = lock_cm
                try:
                    # Reset is reachable only after the strict pytest-temp interlock above.
                    if reset_target is not None and reset_target.exists():
                        temp_root_check = Path(tempfile.gettempdir()).resolve(strict=False)
                        if not reset_target.is_relative_to(temp_root_check):
                            raise RuntimeError("PRODUCTION_DB_RESET_FORBIDDEN")
                        if reset_target.is_dir():
                            shutil.rmtree(reset_target)
                        else:
                            reset_target.unlink()
                        # Delete ONLY explicit suffixes (.wal, .shadow, .lock) — NO name* prefix glob that could touch backups
                        for suffix in [".wal", ".shadow", ".lock"]:
                            candidate_f = reset_target.parent / f"{reset_target.name}{suffix}"
                            if candidate_f.exists() and candidate_f.is_file():
                                wal_res = candidate_f.resolve(strict=False)
                                if wal_res.is_relative_to(temp_root_check):
                                    wal_res.unlink(missing_ok=True)
                    elif p.exists():
                        self.last_wal_quarantine_report = quarantine_torn_kuzu_wal_if_sigsegv(
                            self.db_path
                        )
                    self.db = kuzu.Database(
                        self.db_path, buffer_pool_size=buffer_pool_size, read_only=False
                    )
                    self.conn = kuzu.Connection(self.db)
                    self.read_only = False
                    try:
                        self.conn.execute("CHECKPOINT;")
                    except Exception:
                        pass
                    self.init_schema()
                except BaseException:
                    self.close()
                    raise

    def close(self) -> None:
        """Deterministically close Kùzu connection, database handle, and release writer lock."""
        conn = getattr(self, "conn", None)
        db = getattr(self, "db", None)
        lock_cm = getattr(self, "_writer_lock_cm", None)
        self.conn = None
        self.db = None
        self._writer_lock_cm = None
        try:
            if conn is not None and hasattr(conn, "close"):
                try:
                    conn.close()
                except Exception:
                    pass
            if db is not None and hasattr(db, "close"):
                try:
                    db.close()
                except Exception:
                    pass
        finally:
            if lock_cm is not None:
                try:
                    lock_cm.__exit__(None, None, None)
                except Exception:
                    pass

    def __enter__(self) -> "KuzuCpgEngine":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    @staticmethod
    def _extract_ddl_table_name(stmt: str) -> str:
        m = re.search(r"CREATE\s+(?:NODE|REL)\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_]+)", stmt)
        return m.group(1) if m else ""

    def _execute_missing_ddl(self, schemas: Sequence[str], label: str) -> None:
        if self.conn is None:
            return
        existing = self._list_tables_unlocked()
        created_any = False

        def _execute_and_close(statement: str) -> None:
            result = self.conn.execute(statement)
            if result is not None and hasattr(result, "close"):
                result.close()

        for stmt in schemas:
            tbl = self._extract_ddl_table_name(stmt)
            if tbl and tbl in existing:
                continue
            try:
                _execute_and_close(stmt)
                if tbl:
                    existing.add(tbl)
                created_any = True
            except Exception as e:
                err_l = str(e).lower()
                if "buffer manager exception" in err_l or "buffer pool is full" in err_l:
                    try:
                        _execute_and_close("CHECKPOINT;")
                        _execute_and_close(stmt)
                        if tbl:
                            existing.add(tbl)
                        created_any = True
                        continue
                    except Exception as retry_e:
                        e = retry_e
                        err_l = str(e).lower()
                if "already exists" not in err_l:
                    print(f"[Kùzu {label} Warning]: {e}")
        if created_any:
            try:
                _execute_and_close("CHECKPOINT;")
            except Exception:
                pass

    def _ensure_cpg_ingestion_state_table_unlocked(self) -> None:
        """Create the tiny CPG ingestion-state table used to skip unchanged rebuild writes.

        This is intentionally separate from graph fact tables: it records only the
        deterministic source/input digest for ``populate_ast_cfg_cpg_from_sources``
        and lets repeated timer/service invocations avoid re-MERGEing the same
        large AST/CFG/CPG graph into Kùzu.
        """
        self._execute_missing_ddl(
            [
                """CREATE NODE TABLE IF NOT EXISTS CpgIngestionStateNode (
                    state_id STRING,
                    source_digest STRING,
                    files_digest STRING,
                    aux_digest STRING,
                    files_count INT64,
                    aux_count INT64,
                    updated_at STRING,
                    PRIMARY KEY (state_id)
                )"""
            ],
            "CPG Ingestion State",
        )

    @staticmethod
    def _hash_path_for_cpg_digest(path: Path, base: Optional[Path] = None) -> Dict[str, Any]:
        """Return a stable content fingerprint for one CPG input path."""
        try:
            rp = Path(path).resolve()
            st = rp.stat()
            h = hashlib.sha256()
            with rp.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    h.update(chunk)
            rel = str(rp.relative_to(base)) if base is not None else str(rp)
            return {"path": rel.replace("\\", "/"), "size": int(st.st_size), "sha256": h.hexdigest()}
        except Exception as exc:
            return {"path": str(path).replace("\\", "/"), "error": str(exc)}

    def _build_cpg_ingestion_digest_unlocked(
        self,
        *,
        package_dirs: Any,
        move_files: Sequence[Path],
        aux_inputs: Dict[str, List[Path]],
        movy_analysis_json: Any,
        treetrace_json: Any,
        expand_system: bool,
    ) -> Dict[str, Any]:
        """Fingerprint all sources that can affect CPG expansion.

        The digest is computed before parsing and includes discovered Move files,
        auxiliary files, explicit Movy/TreeTracer arguments and selected env roots.
        It deliberately does not include current DB counts, so an unchanged source
        tree maps to a true no-op even when timers reopen the same Kùzu store.
        """

        raw_items = [str(x) for x in _raw_pkg_items(package_dirs)]
        bases: List[Path] = []
        for item in _raw_pkg_items(package_dirs):
            try:
                p = Path(item).resolve()
                bases.append(p if p.is_dir() else p.parent)
            except Exception:
                continue

        def _best_base(p: Path) -> Optional[Path]:
            try:
                rp = p.resolve()
                candidates = [b for b in bases if rp == b or rp.is_relative_to(b)]
                if candidates:
                    return max(candidates, key=lambda b: len(str(b)))
            except Exception:
                return None
            return None

        aux_flat: List[Path] = []
        for key in sorted(aux_inputs):
            aux_flat.extend(sorted(aux_inputs[key], key=lambda x: str(x)))

        explicit_paths: List[Path] = []
        for obj in (movy_analysis_json, treetrace_json):
            for raw in _raw_pkg_items(obj):
                try:
                    p = Path(raw)
                    if p.exists() and p.is_file():
                        explicit_paths.append(p.resolve())
                except Exception:
                    continue

        move_entries = [self._hash_path_for_cpg_digest(p, _best_base(p)) for p in sorted(move_files, key=lambda x: str(x))]
        aux_entries = [self._hash_path_for_cpg_digest(p, _best_base(p)) for p in aux_flat]
        explicit_entries = [self._hash_path_for_cpg_digest(p, _best_base(p)) for p in sorted(set(explicit_paths), key=lambda x: str(x))]
        descriptor = {
            "version": 1,
            "raw_items": raw_items,
            "expand_system": bool(expand_system),
            "shadow_extra_cpg_roots": os.environ.get("SHADOW_EXTRA_CPG_ROOTS", ""),
            "shadow_data_root": os.environ.get("SHADOW_DATA_ROOT", ""),
            "shadow_ipc_dir": os.environ.get("SHADOW_IPC_DIR", "") or os.environ.get("SHADOW_IPC_ROOT", ""),
            "move_files": move_entries,
            "aux_files": aux_entries,
            "explicit_files": explicit_entries,
        }
        files_digest = hashlib.sha256(json.dumps(move_entries, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        aux_digest = hashlib.sha256(json.dumps({"aux": aux_entries, "explicit": explicit_entries}, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        source_digest = hashlib.sha256(json.dumps(descriptor, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        return {
            "source_digest": source_digest,
            "files_digest": files_digest,
            "aux_digest": aux_digest,
            "files_count": len(move_entries),
            "aux_count": len(aux_entries) + len(explicit_entries),
        }

    def _read_cpg_ingestion_state_unlocked(self) -> Optional[Dict[str, Any]]:
        if self.conn is None or "CpgIngestionStateNode" not in self._list_tables_unlocked():
            return None
        rows, _ = self.query(
            "MATCH (s:CpgIngestionStateNode {state_id: 'ast_cfg_cpg_sources'}) "
            "RETURN s.source_digest, s.files_digest, s.aux_digest, s.files_count, s.aux_count, s.updated_at"
        )
        if not rows:
            return None
        row = rows[0]
        return {
            "source_digest": str(row[0] or ""),
            "files_digest": str(row[1] or ""),
            "aux_digest": str(row[2] or ""),
            "files_count": int(row[3] or 0),
            "aux_count": int(row[4] or 0),
            "updated_at": str(row[5] or ""),
        }

    def _write_cpg_ingestion_state_unlocked(self, digest_info: Dict[str, Any]) -> None:
        if self.conn is None:
            return
        self._ensure_cpg_ingestion_state_table_unlocked()
        self.conn.execute(
            "MERGE (s:CpgIngestionStateNode {state_id: 'ast_cfg_cpg_sources'}) "
            "SET s.source_digest = $sd, s.files_digest = $fd, s.aux_digest = $ad, "
            "s.files_count = $fc, s.aux_count = $ac, s.updated_at = $ts",
            {
                "sd": str(digest_info.get("source_digest") or ""),
                "fd": str(digest_info.get("files_digest") or ""),
                "ad": str(digest_info.get("aux_digest") or ""),
                "fc": int(digest_info.get("files_count") or 0),
                "ac": int(digest_info.get("aux_count") or 0),
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
        )

    def init_schema(self) -> None:
        """Create Node and Edge tables if they do not already exist (skips existing tables cleanly)."""
        if self.conn is None:
            return

        # 1. Node Tables
        node_schemas = [
            """CREATE NODE TABLE IF NOT EXISTS ProtocolNode (
                id STRING,
                name STRING,
                package_address STRING,
                tvl_tier STRING,
                is_cross_protocol BOOLEAN,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS ExecutionNode (
                id STRING,
                tx_digest STRING,
                sender STRING,
                gas_used INT64,
                status STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS FunctionNode (
                id STRING,
                package_id STRING,
                module_name STRING,
                function_name STRING,
                is_entry BOOLEAN,
                visibility STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS SharedObjectNode (
                id STRING,
                object_id STRING,
                struct_tag STRING,
                initial_version INT64,
                is_consensus_shared BOOLEAN,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS DefectClassNode (
                id STRING,
                class_id STRING,
                name STRING,
                primary_channel STRING,
                causal_role STRING,
                description STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MissionTripletNode (
                id STRING,
                tier STRING,
                channel STRING,
                producer STRING,
                propagator STRING,
                monetizer STRING,
                bounty_score DOUBLE,
                oracle_rule STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS DualGraphNode (
                node_id STRING,
                graph_plane STRING,
                map_layer STRING,
                node_label STRING,
                protocol_name STRING,
                package_version STRING,
                channel STRING,
                title STRING,
                properties_json STRING,
                content_sha256 STRING,
                PRIMARY KEY (node_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS DomainPatternNode (
                pattern_id STRING,
                pattern_code STRING,
                category STRING,
                title STRING,
                entry_protocol STRING,
                module_name STRING,
                function_name STRING,
                triplet_channel STRING,
                move_defect_class STRING,
                severity STRING,
                formal_invariant STRING,
                PRIMARY KEY (pattern_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS PropertySpecTemplateNode (
                template_id STRING,
                property_id STRING,
                template_name STRING,
                touch_channel STRING,
                move_defect_class STRING,
                transition_scope STRING,
                canonical_target_fn STRING,
                compiler_status STRING,
                PRIMARY KEY (template_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CalibrationPairNode (
                calibration_id STRING,
                protocol_name STRING,
                pattern_code STRING,
                template_id STRING,
                title STRING,
                vuln_package_digest STRING,
                patched_package_digest STRING,
                historical_loss_usd DOUBLE,
                patched_false_positive_count INT64,
                phase6_gate_passed BOOLEAN,
                PRIMARY KEY (calibration_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MultiDefectComboNode (
                combo_id STRING,
                tier STRING,
                class_1_producer STRING,
                class_2_propagator STRING,
                class_3_monetizer STRING,
                triplet_signature STRING,
                shared_channel STRING,
                target_protocols STRING,
                combination_title STRING,
                linked_pattern_code STRING,
                linked_template_id STRING,
                bounty_quality_score DOUBLE,
                ucb1_bandit_score DOUBLE,
                PRIMARY KEY (combo_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CogneeFeedbackNode (
                insight_id STRING,
                strategy_arm STRING,
                failure_category STRING,
                ucb1_penalty_delta DOUBLE,
                consecutive_contradictions INT64,
                harness_repair_rule STRING,
                PRIMARY KEY (insight_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS ContractNode (
                id STRING,
                package_id STRING,
                module_name STRING,
                file_path STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS StructNode (
                id STRING,
                package_id STRING,
                module_name STRING,
                struct_name STRING,
                fields STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MoveModuleNode (
                id STRING,
                package_id STRING,
                module_name STRING,
                is_verified BOOLEAN,
                has_hot_potatoes BOOLEAN,
                bytecode_hash STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MovyModuleNode (
                id STRING,
                package_id STRING,
                module_name STRING,
                is_verified BOOLEAN,
                has_hot_potatoes BOOLEAN,
                bytecode_hash STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MovyFunctionNode (
                id STRING,
                module_id STRING,
                package_id STRING,
                module_name STRING,
                function_name STRING,
                visibility STRING,
                is_entry BOOLEAN,
                takes_mut_state BOOLEAN,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MovyStructNode (
                id STRING,
                package_id STRING,
                module_name STRING,
                struct_name STRING,
                fields STRING,
                PRIMARY KEY (id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CpgVectorNode (
                vector_id STRING,
                node_kind STRING,
                source_id STRING,
                target_name STRING,
                function_name STRING,
                embedding FLOAT[64],
                embedding_json STRING,
                defect_tags STRING,
                PRIMARY KEY (vector_id)
            )""",
        ]

        self._execute_missing_ddl(node_schemas, "Schema")

        # 2. Edge Tables
        edge_schemas = [
            """CREATE REL TABLE IF NOT EXISTS CallsEdge (
                FROM FunctionNode TO FunctionNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS CALLS (
                FROM FunctionNode TO FunctionNode,
                call_site STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS MutatesSharedEdge (
                FROM FunctionNode TO SharedObjectNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS RequiresCapEdge (
                FROM FunctionNode TO SharedObjectNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS CausalChainEdge (
                FROM DefectClassNode TO DefectClassNode,
                causal_type STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS VerifiedByEdge (
                FROM MissionTripletNode TO FunctionNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS DualGraphEdge (
                FROM DualGraphNode TO DualGraphNode,
                edge_id STRING,
                edge_type STRING,
                channel STRING,
                properties_json STRING
            )""",
            # 8 Canonical Skry Datalog Edge Relations with Provenance Properties
            """CREATE REL TABLE IF NOT EXISTS WRITES_SHARED (
                FROM FunctionNode TO SharedObjectNode,
                source_revision STRING,
                package_digest STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS READS_FEED (
                FROM FunctionNode TO SharedObjectNode,
                source_revision STRING,
                package_digest STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS GUARDS (
                FROM FunctionNode TO FunctionNode,
                source_revision STRING,
                package_digest STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS UPGRADED_FROM (
                FROM ProtocolNode TO ProtocolNode,
                source_revision STRING,
                package_digest STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS PINNED_TO (
                FROM ExecutionNode TO ProtocolNode,
                source_revision STRING,
                package_digest STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS TAKES_CAP (
                FROM FunctionNode TO SharedObjectNode,
                source_revision STRING,
                package_digest STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS CHECKS_SENDER (
                FROM FunctionNode TO FunctionNode,
                source_revision STRING,
                package_digest STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS WRAPS_OBJECT (
                FROM SharedObjectNode TO SharedObjectNode,
                source_revision STRING,
                package_digest STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS MovyCallsEdge (
                FROM MovyFunctionNode TO MovyFunctionNode,
                call_site STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS MovyDefinesStructEdge (
                FROM MovyModuleNode TO MovyStructNode
            )""",
        ]

        self._execute_missing_ddl(edge_schemas, "Schema Rel")

        self.init_cpg_schema()

    def init_cpg_schema(self) -> None:
        """Ensure AST, CFG, and CPG node and relationship tables exist in Kùzu (`F-07`)."""
        if self.conn is None:
            return

        cpg_node_schemas = [
            """CREATE NODE TABLE IF NOT EXISTS CpgNode (
                node_id STRING,
                protocol_name STRING,
                module_id STRING,
                function_name STRING,
                node_type STRING,
                is_entry BOOLEAN,
                PRIMARY KEY (node_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS AstNode (
                node_id STRING,
                cpg_node_id STRING,
                module_id STRING,
                function_name STRING,
                ast_kind STRING,
                code_text STRING,
                line_number INT64,
                PRIMARY KEY (node_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CfgBlock (
                block_id STRING,
                cpg_node_id STRING,
                module_id STRING,
                function_name STRING,
                block_kind STRING,
                condition_expr STRING,
                block_index INT64,
                PRIMARY KEY (block_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS TaintFlow (
                flow_id STRING,
                defect_class STRING,
                severity STRING,
                PRIMARY KEY (flow_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS VerifiedBounty (
                bounty_id STRING,
                protocol_name STRING,
                defect_class STRING,
                p_score DOUBLE,
                PRIMARY KEY (bounty_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CpgVectorNode (
                vector_id STRING,
                node_kind STRING,
                source_id STRING,
                target_name STRING,
                function_name STRING,
                embedding FLOAT[64],
                embedding_json STRING,
                defect_tags STRING,
                PRIMARY KEY (vector_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS StoreProvenanceNode (
                store_key STRING,
                host_id STRING,
                store_id STRING,
                role STRING,
                revision STRING,
                checkpoint INT64,
                digest STRING,
                updated_at STRING,
                PRIMARY KEY (store_key)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS HypothesisNode (
                hypothesis_id STRING, claim STRING, PRIMARY KEY (hypothesis_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS PropertySpecNode (
                property_id STRING, specification STRING, PRIMARY KEY (property_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS VerificationNode (
                verification_id STRING, verdict STRING, PRIMARY KEY (verification_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CpgIngestionStateNode (
                state_id STRING,
                source_digest STRING,
                files_digest STRING,
                aux_digest STRING,
                files_count INT64,
                aux_count INT64,
                updated_at STRING,
                PRIMARY KEY (state_id)
            )""",
        ]
        self._execute_missing_ddl(cpg_node_schemas, "CPG Schema")

        self._ensure_cpg_vector_table_unlocked()

        cpg_edge_schemas = [
            """CREATE REL TABLE IF NOT EXISTS AST_CHILD (
                FROM AstNode TO AstNode,
                child_role STRING,
                child_index INT64
            )""",
            """CREATE REL TABLE IF NOT EXISTS CFG_NEXT (
                FROM CfgBlock TO CfgBlock,
                branch_kind STRING,
                guard_expr STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS DATA_DEP (
                FROM AstNode TO AstNode,
                var_name STRING,
                dep_kind STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS CALLS_CPG (
                FROM CpgNode TO CpgNode,
                call_site STRING,
                call_kind STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS TAINT_REACHES (
                FROM CpgNode TO TaintFlow,
                sink_node_id STRING,
                taint_kind STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS CPG_CALLS (
                FROM CpgNode TO CpgNode,
                variable_name STRING
            )""",
            """CREATE REL TABLE IF NOT EXISTS CPG_ACQUIRES (
                FROM CpgNode TO CpgNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS TAINT_SOURCE_OF (
                FROM CpgNode TO TaintFlow
            )""",
            """CREATE REL TABLE IF NOT EXISTS TAINT_SINKS_INTO (
                FROM TaintFlow TO CpgNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS TARGETS (
                FROM HypothesisNode TO CpgNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS TESTS_PROPERTY (
                FROM HypothesisNode TO PropertySpecNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS SUPPORTS (
                FROM VerificationNode TO HypothesisNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS REFUTES (
                FROM VerificationNode TO HypothesisNode
            )""",
            """CREATE REL TABLE IF NOT EXISTS DOCUMENTS (
                FROM VerificationNode TO PropertySpecNode
            )""",
        ]
        self._execute_missing_ddl(cpg_edge_schemas, "CPG Schema Rel")

    def export_live_snapshot(
        self, ipc_dir: Optional[str] = None, vector_boost_by_target: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """Publish measured CPG counts while this process owns the writer; never open a competing RO DB.

        The persistent mirror is usable after an IPC tmpfs restart, but readers must
        still enforce freshness and an exact DB-path binding before using either copy.
        """
        if self.conn is None or self.read_only:
            raise RuntimeError("CPG snapshot requires the active single writer")
        tables: Dict[str, str] = {}
        result = self.conn.execute("CALL SHOW_TABLES() RETURN *;")
        try:
            while result.has_next():
                row = result.get_next()
                if len(row) >= 3 and str(row[2]).upper() in ("NODE", "REL"):
                    tables[str(row[1])] = str(row[2]).upper()
        finally:
            if hasattr(result, "close"):
                result.close()
        required = {"CpgNode", "CPG_CALLS", "CfgBlock", "CFG_NEXT", "AstNode", "CpgVectorNode",
                    "TARGETS", "TESTS_PROPERTY", "SUPPORTS", "REFUTES", "DOCUMENTS"}
        counts: Dict[str, int] = {}
        for name, kind in tables.items():
            if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name):
                raise ValueError(f"unsafe Kuzu table name: {name!r}")
            query = (f"MATCH (n:`{name}`) RETURN count(n);" if kind == "NODE" else
                     f"MATCH ()-[r:`{name}`]->() RETURN count(r);")
            cursor = self.conn.execute(query)
            try:
                counts[name] = int(cursor.get_next()[0])
            finally:
                if hasattr(cursor, "close"):
                    cursor.close()
        boosts = {}
        for target, value in (vector_boost_by_target or {}).items():
            if isinstance(value, (int, float)) and math.isfinite(value) and value >= 1.0:
                boosts[str(target).lower()] = float(value)
        payload = {
            "db_path": str(Path(self.db_path).resolve()),
            "kuzu_nodes": sum(counts[n] for n, kind in tables.items() if kind == "NODE"),
            "kuzu_edges": sum(counts[n] for n, kind in tables.items() if kind == "REL"),
            "kuzu_tables": len(tables),
            "cpg_vector_nodes": counts.get("CpgVectorNode", 0),
            "cfg_blocks": counts.get("CfgBlock", 0),
            "ast_nodes": counts.get("AstNode", 0),
            "schema_tables": sorted(tables),
            "vector_boost_by_target": boosts,
            "updated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "writer_pid": os.getpid(),
            "schema_verified": required.issubset(tables),
        }
        default_ipc = Path(ipc_dir) if ipc_dir else Path(os.environ.get("SHADOW_IPC_DIR") or Path("/", "dev", "shm", "shadow_ipc"))
        for directory in (Path(self.db_path).parent, default_ipc):
            if directory.is_symlink():
                raise ValueError(f"Refusing symlinked IPC directory: {directory}")
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            target = directory / "kuzu_cpg_live_snapshot.json"
            fd, tmp = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=str(directory))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(payload, stream, allow_nan=False, sort_keys=True)
                os.replace(tmp, target)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        return payload

    def record_cpg_verification_links(
        self,
        links: Sequence[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Record the 5 canonical CPG semantic verification edges under single-writer lock (`PKG-31`).

        Edges:
        - ``TARGETS``:        ``HypothesisNode -> CpgNode``
        - ``TESTS_PROPERTY``: ``HypothesisNode -> PropertySpecNode``
        - ``SUPPORTS``:       ``VerificationNode -> HypothesisNode`` (confirmed/verified verdicts only)
        - ``REFUTES``:        ``VerificationNode -> HypothesisNode`` (explicitly falsified/refuted only;
                               NEVER emitted for ``UNPROVEN``, ``TIMEOUT``, ``ERROR`` or ``UNCHECKED``)
        - ``DOCUMENTS``:      ``VerificationNode -> PropertySpecNode``
        """
        if self.conn is None or self.read_only:
            raise RuntimeError("record_cpg_verification_links requires the active single writer")
        if not links:
            return {
                "processed": 0,
                "edges_written": {
                    "TARGETS": 0,
                    "TESTS_PROPERTY": 0,
                    "SUPPORTS": 0,
                    "REFUTES": 0,
                    "DOCUMENTS": 0,
                },
                "unproven_non_refuting": 0,
                "skipped": 0,
            }

        support_verdicts = {
            "CONFIRMED",
            "VERIFIED",
            "SUPPORTED",
            "PROVED",
            "E2",
            "E3",
            "VERIFIED_E2",
            "VERIFIED_E3",
            "SAT_CONFIRMED",
        }
        refute_verdicts = {
            "REFUTED",
            "FALSIFIED",
            "CONTRADICTED",
            "DISPROVED",
        }
        unproven_verdicts = {
            "UNPROVEN",
            "UNKNOWN",
            "TIMEOUT",
            "ERROR",
            "TOOL_UNAVAILABLE",
            "UNCHECKED",
            "INCONCLUSIVE",
            "SKIPPED",
            "",
        }

        edges_written = {
            "TARGETS": 0,
            "TESTS_PROPERTY": 0,
            "SUPPORTS": 0,
            "REFUTES": 0,
            "DOCUMENTS": 0,
        }
        processed = 0
        unproven_non_refuting = 0
        skipped = 0

        with acquire_edge_writer_lock(self.lock_path):
            self.init_cpg_schema()
            for item in links:
                if not isinstance(item, dict):
                    skipped += 1
                    continue

                hypothesis_id = str(item.get("hypothesis_id") or "").strip()
                claim = str(item.get("claim") or item.get("hypothesis_claim") or "")
                cpg_node_id = str(item.get("cpg_node_id") or item.get("target_node_id") or "").strip()
                property_id = str(item.get("property_id") or "").strip()
                specification = str(item.get("specification") or item.get("property_spec") or "")
                verification_id = str(item.get("verification_id") or "").strip()
                raw_verdict = str(item.get("verdict") or item.get("status") or "UNPROVEN").strip().upper()
                if not raw_verdict:
                    raw_verdict = "UNPROVEN"

                if not any((hypothesis_id, property_id, verification_id)):
                    skipped += 1
                    continue

                processed += 1

                if hypothesis_id:
                    self.conn.execute(
                        "MERGE (h:HypothesisNode {hypothesis_id: $hid}) SET h.claim = $claim;",
                        {"hid": hypothesis_id, "claim": claim},
                    )

                if cpg_node_id:
                    proto = str(item.get("protocol_name") or item.get("target_name") or "unknown")
                    mod_id = str(item.get("module_id") or item.get("module_name") or proto)
                    fn_name = str(item.get("function_name") or cpg_node_id.split("::")[-1])
                    node_type = str(item.get("node_type") or "function")
                    is_entry = bool(item.get("is_entry", False))
                    self.conn.execute(
                        "MERGE (c:CpgNode {node_id: $cid}) "
                        "ON CREATE SET c.protocol_name = $proto, c.module_id = $mod, "
                        "c.function_name = $fn, c.node_type = $ntype, c.is_entry = $is_entry;",
                        {
                            "cid": cpg_node_id,
                            "proto": proto,
                            "mod": mod_id,
                            "fn": fn_name,
                            "ntype": node_type,
                            "is_entry": is_entry,
                        },
                    )

                if property_id:
                    self.conn.execute(
                        "MERGE (p:PropertySpecNode {property_id: $pid}) SET p.specification = $spec;",
                        {"pid": property_id, "spec": specification},
                    )

                if verification_id:
                    self.conn.execute(
                        "MERGE (v:VerificationNode {verification_id: $vid}) SET v.verdict = $verdict;",
                        {"vid": verification_id, "verdict": raw_verdict},
                    )

                # 1. TARGETS: HypothesisNode -> CpgNode
                if hypothesis_id and cpg_node_id:
                    self.conn.execute(
                        "MATCH (h:HypothesisNode {hypothesis_id: $hid}), (c:CpgNode {node_id: $cid}) "
                        "MERGE (h)-[:TARGETS]->(c);",
                        {"hid": hypothesis_id, "cid": cpg_node_id},
                    )
                    edges_written["TARGETS"] += 1

                # 2. TESTS_PROPERTY: HypothesisNode -> PropertySpecNode
                if hypothesis_id and property_id:
                    self.conn.execute(
                        "MATCH (h:HypothesisNode {hypothesis_id: $hid}), (p:PropertySpecNode {property_id: $pid}) "
                        "MERGE (h)-[:TESTS_PROPERTY]->(p);",
                        {"hid": hypothesis_id, "pid": property_id},
                    )
                    edges_written["TESTS_PROPERTY"] += 1

                # 3 & 4. SUPPORTS / REFUTES: VerificationNode -> HypothesisNode (strict UNPROVEN != FALSIFIED)
                if verification_id and hypothesis_id:
                    if raw_verdict in support_verdicts:
                        self.conn.execute(
                            "MATCH (v:VerificationNode {verification_id: $vid}), (h:HypothesisNode {hypothesis_id: $hid}) "
                            "MERGE (v)-[:SUPPORTS]->(h);",
                            {"vid": verification_id, "hid": hypothesis_id},
                        )
                        edges_written["SUPPORTS"] += 1
                    elif raw_verdict in refute_verdicts:
                        self.conn.execute(
                            "MATCH (v:VerificationNode {verification_id: $vid}), (h:HypothesisNode {hypothesis_id: $hid}) "
                            "MERGE (v)-[:REFUTES]->(h);",
                            {"vid": verification_id, "hid": hypothesis_id},
                        )
                        edges_written["REFUTES"] += 1
                    else:
                        # UNPROVEN / TIMEOUT / ERROR / UNKNOWN must NEVER be persisted as REFUTES
                        if raw_verdict in unproven_verdicts or raw_verdict not in refute_verdicts:
                            unproven_non_refuting += 1

                # 5. DOCUMENTS: VerificationNode -> PropertySpecNode
                if verification_id and property_id:
                    self.conn.execute(
                        "MATCH (v:VerificationNode {verification_id: $vid}), (p:PropertySpecNode {property_id: $pid}) "
                        "MERGE (v)-[:DOCUMENTS]->(p);",
                        {"vid": verification_id, "pid": property_id},
                    )
                    edges_written["DOCUMENTS"] += 1

        return {
            "processed": processed,
            "edges_written": edges_written,
            "total_edges_written": sum(edges_written.values()),
            "unproven_non_refuting": unproven_non_refuting,
            "skipped": skipped,
        }

    def ingest_bigquery_and_corpus_vectors(
        self,
        *,
        workspace_dir: Optional[Path | str] = None,
        signatures: Optional[Sequence[Dict[str, Any]]] = None,
        backup_root: Optional[Path | str] = None,
        seed_manifest_path: Optional[Path | str] = None,
        table: Optional[str] = None,
        parquet_path: Optional[Path | str] = None,
        max_vectors: int = 5000,
    ) -> Dict[str, Any]:
        """Validate offline BigQuery/corpus priors and upsert 64-dim ``CpgVectorNode`` embeddings (`PKG-31`).

        Strictly bounded to ``E1_OFFLINE_BQ_PRIOR`` / ``E1_CORPUS_PRIOR`` selection hints;
        never mutates source manifests or promotes hints to E2/E3 evidence.
        """
        if self.conn is None or self.read_only:
            raise RuntimeError("ingest_bigquery_and_corpus_vectors requires the active single writer")

        readback_receipt: Optional[Dict[str, Any]] = None
        readback_verified = False
        collected_sigs: List[Dict[str, Any]] = []
        bq_count = 0
        corpus_count = 0
        defect_classes: set[str] = set()

        # Optional fail-closed offline BigQuery readback validation
        if backup_root is not None and seed_manifest_path is not None and table is not None:
            from scripts.reports.check_bq_consumer_readback import readback as _bq_readback

            b_root = Path(backup_root)
            s_path = Path(seed_manifest_path)
            readback_receipt = _bq_readback(b_root, s_path, table)
            readback_verified = True
            export_file = b_root / "bigquery" / (table.replace(".", "__", 1) + ".json")
            raw_rows = json.loads(export_file.read_text(encoding="utf-8"))
            if isinstance(raw_rows, list):
                for idx, row in enumerate(raw_rows[:max_vectors]):
                    if not isinstance(row, dict):
                        continue
                    d_cls = str(
                        row.get("defect_class")
                        or row.get("category")
                        or row.get("vulnerability_class")
                        or "bq_prior"
                    )
                    proto = str(row.get("protocol") or row.get("target_name") or row.get("package_name") or "sui")
                    mod = str(row.get("module_name") or row.get("module_id") or "")
                    fn_name = str(row.get("function_name") or row.get("fn_name") or "")
                    sig_id = str(row.get("signature_id") or row.get("id") or f"BQ::{table}::{idx}")
                    code_txt = str(row.get("code_text") or row.get("description") or row.get("summary") or "")
                    collected_sigs.append(
                        {
                            "signature_id": sig_id,
                            "node_kind": "BqDefectSignature",
                            "source": "bigquery_mirror",
                            "target_name": proto,
                            "module_name": mod,
                            "function_name": fn_name,
                            "defect_class": d_cls,
                            "defect_tags": f"E1_OFFLINE_BQ_PRIOR,{d_cls},{proto}",
                            "code_text": code_txt,
                            "takes_mut_state": bool(row.get("takes_mut_state", False)),
                        }
                    )

        # Optional Arrow/Parquet prior ingestion (zero-JSON path)
        if parquet_path is not None:
            import pyarrow as pa
            import pyarrow.ipc as pa_ipc
            import pyarrow.parquet as pq

            p_path = Path(parquet_path)
            if not p_path.is_file():
                raise FileNotFoundError(f"Parquet/Arrow prior file not found: {p_path}")
            if p_path.suffix.lower() == ".arrow":
                with pa.memory_map(str(p_path), "r") as source:
                    tbl = pa_ipc.open_file(source).read_all()
            else:
                tbl = pq.read_table(str(p_path))
            for idx, row in enumerate(tbl.to_pylist()[:max_vectors]):
                if not isinstance(row, dict):
                    continue
                d_cls = str(row.get("defect_class") or row.get("category") or "bq_prior")
                proto = str(row.get("target_name") or row.get("protocol") or "sui")
                sig_id = str(row.get("signature_id") or row.get("vector_id") or f"PARQUET::{p_path.stem}::{idx}")
                collected_sigs.append(
                    {
                        "signature_id": sig_id,
                        "node_kind": str(row.get("node_kind") or "BqDefectSignature"),
                        "source": str(row.get("source") or "bigquery_mirror"),
                        "target_name": proto,
                        "module_name": str(row.get("module_name") or ""),
                        "function_name": str(row.get("function_name") or ""),
                        "defect_class": d_cls,
                        "defect_tags": str(row.get("defect_tags") or f"E1_OFFLINE_BQ_PRIOR,{d_cls},{proto}"),
                        "code_text": str(row.get("code_text") or ""),
                        "embedding": row.get("embedding"),
                    }
                )

        if signatures is not None:
            collected_sigs.extend(sig for sig in signatures if isinstance(sig, dict))
        elif not collected_sigs and workspace_dir is not None:
            try:
                from scripts.movy_dual_solver_sync_orchestrator import load_bq_and_corpus_defect_signatures

                loaded = load_bq_and_corpus_defect_signatures(workspace_dir=Path(workspace_dir))
                collected_sigs.extend(loaded.get("signatures") or [])
            except Exception:
                pass

        records: List[Dict[str, Any]] = []
        seen_ids: set[str] = set()
        for sig in collected_sigs[:max_vectors]:
            sig_id = str(sig.get("signature_id") or sig.get("vector_id") or "").strip()
            if not sig_id or sig_id in seen_ids:
                continue
            seen_ids.add(sig_id)
            src_kind = str(sig.get("source") or "bigquery_mirror")
            d_cls = str(sig.get("defect_class") or "general_move_invariant")
            if d_cls:
                defect_classes.add(d_cls)
            if src_kind == "bigquery_mirror":
                bq_count += 1
            else:
                corpus_count += 1

            raw_tags = str(sig.get("defect_tags") or "")
            tier_tag = "E1_OFFLINE_BQ_PRIOR" if src_kind == "bigquery_mirror" else "E1_CORPUS_PRIOR"
            tags = raw_tags if tier_tag in raw_tags else (f"{tier_tag},{raw_tags}" if raw_tags else tier_tag)

            emb = sig.get("embedding") or sig.get("_embedding")
            if not isinstance(emb, (list, tuple)) or len(emb) != CPG_VECTOR_DIM:
                emb = compute_move_cpg_feature_vector(
                    function_name=str(sig.get("function_name") or ""),
                    module_id=str(sig.get("module_name") or ""),
                    target_name=str(sig.get("target_name") or sig.get("protocol") or ""),
                    code_text=str(sig.get("code_text") or ""),
                    defect_tags=tags,
                    taint_count=2 if src_kind == "bigquery_mirror" else 1,
                    shared_writes_count=1 if sig.get("takes_mut_state") else 0,
                )

            records.append(
                {
                    "vector_id": sig_id,
                    "node_kind": str(sig.get("node_kind") or ("BqDefectSignature" if src_kind == "bigquery_mirror" else "CorpusDefectSignature")),
                    "source_id": sig_id,
                    "target_name": str(sig.get("target_name") or sig.get("protocol") or ""),
                    "function_name": str(sig.get("function_name") or ""),
                    "defect_tags": tags,
                    "embedding": list(emb),
                }
            )

        written = self.upsert_cpg_vectors(records) if records else 0
        return {
            "vectors_ingested": written,
            "bq_count": bq_count,
            "corpus_count": corpus_count,
            "defect_classes": sorted(defect_classes),
            "evidence_tier": "E1_OFFLINE_BQ_PRIOR",
            "readback_verified": readback_verified,
            "readback_receipt": readback_receipt,
        }

    def export_cpg_projection_arrow(
        self,
        *,
        ipc_dir: Optional[Path | str] = None,
        output_path: Optional[Path | str] = None,
        vector_boost_by_target: Optional[Dict[str, float]] = None,
        corpus_sha256: str = "",
        bus_db_path: Optional[Path | str] = None,
        fallback_vector_db_path: Optional[Path | str] = None,
    ) -> Dict[str, Any]:
        """Atomically publish ``kuzu_cpg_projection.arrow`` (Arrow IPC v2) with 64-d vectors & semantic link counts."""
        if self.conn is None or self.read_only:
            raise RuntimeError("export_cpg_projection_arrow requires the active single writer")

        import pyarrow as pa
        import pyarrow.ipc as pa_ipc

        target_dir = Path(ipc_dir) if ipc_dir else Path(os.environ.get("SHADOW_IPC_DIR") or Path("/", "dev", "shm", "shadow_ipc"))
        arrow_path = Path(output_path) if output_path is not None else (target_dir / "kuzu_cpg_projection.arrow")
        if arrow_path.parent.is_symlink():
            raise ValueError(f"Refusing symlinked IPC directory: {arrow_path.parent}")
        arrow_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

        boosts: Dict[str, float] = {}
        for target, val in (vector_boost_by_target or {}).items():
            if isinstance(val, (int, float)) and math.isfinite(val) and val >= 1.0:
                boosts[str(target).strip().lower()] = float(val)

        # Count semantic verification edges per CpgNode (TARGETS) and totals across all 5 rel tables
        semantic_tables = ("TARGETS", "TESTS_PROPERTY", "SUPPORTS", "REFUTES", "DOCUMENTS")
        semantic_edge_counts: Dict[str, int] = {name: 0 for name in semantic_tables}
        existing_tables: set[str] = set()
        t_res = self.conn.execute("CALL SHOW_TABLES() RETURN *;")
        try:
            while t_res.has_next():
                row = t_res.get_next()
                if len(row) >= 2:
                    existing_tables.add(str(row[1]))
        finally:
            if hasattr(t_res, "close"):
                t_res.close()

        for rel_name in semantic_tables:
            if rel_name in existing_tables:
                c_res = self.conn.execute(f"MATCH ()-[r:`{rel_name}`]->() RETURN count(r);")
                try:
                    semantic_edge_counts[rel_name] = int(c_res.get_next()[0])
                finally:
                    if hasattr(c_res, "close"):
                        c_res.close()

        links_by_cpg_node: Dict[str, int] = {}
        if "TARGETS" in existing_tables and "CpgNode" in existing_tables:
            l_res = self.conn.execute(
                "MATCH (h:HypothesisNode)-[:TARGETS]->(c:CpgNode) "
                "RETURN c.node_id, count(h);"
            )
            try:
                while l_res.has_next():
                    row = l_res.get_next()
                    links_by_cpg_node[str(row[0])] = int(row[1] or 0)
            finally:
                if hasattr(l_res, "close"):
                    l_res.close()

        node_ids: List[str] = []
        node_kinds: List[str] = []
        target_keys: List[str] = []
        function_names: List[str] = []
        defect_tags_list: List[str] = []
        embeddings: List[List[float]] = []
        vector_boosts: List[float] = []
        semantic_links_col: List[int] = []

        if "CpgVectorNode" in existing_tables:
            v_res = self.conn.execute(
                "MATCH (v:CpgVectorNode) "
                "RETURN v.vector_id, v.node_kind, v.source_id, v.target_name, "
                "v.function_name, v.defect_tags, v.embedding, v.embedding_json;"
            )
            try:
                while v_res.has_next():
                    vid, nkind, sid, tname, fname, dtags, emb_arr, emb_json = v_res.get_next()
                    vec: Optional[List[float]] = None
                    if isinstance(emb_arr, (list, tuple)) and len(emb_arr) == CPG_VECTOR_DIM:
                        vec = [float(x) if math.isfinite(float(x)) else 0.0 for x in emb_arr]
                    elif isinstance(emb_json, str) and emb_json.strip():
                        try:
                            parsed = json.loads(emb_json)
                            if isinstance(parsed, list) and len(parsed) == CPG_VECTOR_DIM:
                                vec = [float(x) if math.isfinite(float(x)) else 0.0 for x in parsed]
                        except Exception:
                            vec = None
                    if vec is None:
                        vec = [0.0] * CPG_VECTOR_DIM

                    t_str = str(tname or "")
                    s_str = str(sid or "")
                    v_str = str(vid or "")
                    node_ids.append(v_str)
                    node_kinds.append(str(nkind or "CpgVectorNode"))
                    target_keys.append(t_str)
                    function_names.append(str(fname or ""))
                    defect_tags_list.append(str(dtags or ""))
                    embeddings.append(vec)
                    vector_boosts.append(float(boosts.get(t_str.strip().lower(), 1.0)))
                    link_cnt = links_by_cpg_node.get(s_str, 0) or links_by_cpg_node.get(v_str, 0)
                    semantic_links_col.append(int(link_cnt))
            finally:
                if hasattr(v_res, "close"):
                    v_res.close()

        # Merge read-only CpgVectorNode rows from canonical sibling `kuzu_db` (278,554 nodes / 27,829 vectors)
        # when `kuzu_cpg.db` holds only incremental writeback subsets (`F-28` non-shrinking parity).
        if len(node_ids) < 2000:
            cand_fb = (
                Path(fallback_vector_db_path).resolve()
                if fallback_vector_db_path is not None
                else (Path(self.db_path).resolve().parent / "kuzu_db")
            )
            if cand_fb.exists() and cand_fb != Path(self.db_path).resolve():
                seen_vids = set(node_ids)
                fb_db = None
                fb_conn = None
                try:
                    fb_db = kuzu.Database(str(cand_fb), read_only=True)
                    fb_conn = kuzu.Connection(fb_db)
                    fb_res = fb_conn.execute(
                        "MATCH (v:CpgVectorNode) "
                        "RETURN v.vector_id, v.node_kind, v.source_id, v.target_name, "
                        "v.function_name, v.defect_tags, v.embedding, v.embedding_json;"
                    )
                    while fb_res.has_next():
                        vid, nkind, sid, tname, fname, dtags, emb_arr, emb_json = fb_res.get_next()
                        v_str = str(vid or "")
                        if not v_str or v_str in seen_vids:
                            continue
                        seen_vids.add(v_str)
                        vec_fb: Optional[List[float]] = None
                        if isinstance(emb_arr, (list, tuple)) and len(emb_arr) == CPG_VECTOR_DIM:
                            vec_fb = [float(x) if math.isfinite(float(x)) else 0.0 for x in emb_arr]
                        elif isinstance(emb_json, str) and emb_json.strip():
                            try:
                                parsed = json.loads(emb_json)
                                if isinstance(parsed, list) and len(parsed) == CPG_VECTOR_DIM:
                                    vec_fb = [float(x) if math.isfinite(float(x)) else 0.0 for x in parsed]
                            except Exception:
                                vec_fb = None
                        if vec_fb is None:
                            vec_fb = [0.0] * CPG_VECTOR_DIM
                        t_str = str(tname or "")
                        s_str = str(sid or "")
                        node_ids.append(v_str)
                        node_kinds.append(str(nkind or "CpgVectorNode"))
                        target_keys.append(t_str)
                        function_names.append(str(fname or ""))
                        defect_tags_list.append(str(dtags or ""))
                        embeddings.append(vec_fb)
                        vector_boosts.append(float(boosts.get(t_str.strip().lower(), 1.0)))
                        link_cnt = links_by_cpg_node.get(s_str, 0) or links_by_cpg_node.get(v_str, 0)
                        semantic_links_col.append(int(link_cnt))
                except Exception:
                    pass
                finally:
                    if fb_conn is not None and hasattr(fb_conn, "close"):
                        try:
                            fb_conn.close()
                        except Exception:
                            pass
                    if fb_db is not None and hasattr(fb_db, "close"):
                        try:
                            fb_db.close()
                        except Exception:
                            pass

        # Fallback to CpgNode rows when CpgVectorNode is empty so kuzu_cpg_projection.arrow is never 0-row schema-only
        if not node_ids and "CpgNode" in existing_tables:
            c_rows = self.conn.execute(
                "MATCH (c:CpgNode) "
                "RETURN c.node_id, c.protocol_name, c.module_id, c.function_name, c.node_type;"
            )
            try:
                while c_rows.has_next():
                    cid, proto, mod_id, fname, ntype = c_rows.get_next()
                    cid_s = str(cid or "")
                    proto_s = str(proto or "unknown")
                    fname_s = str(fname or cid_s.split("::")[-1])
                    digest = hashlib.sha256(f"{cid_s}|{proto_s}|{mod_id}|{fname_s}".encode("utf-8")).digest()
                    vec = [round((digest[i % len(digest)] / 255.0) * 2.0 - 1.0, 6) for i in range(CPG_VECTOR_DIM)]
                    node_ids.append(cid_s)
                    node_kinds.append(str(ntype or "CpgNode"))
                    target_keys.append(proto_s)
                    function_names.append(fname_s)
                    defect_tags_list.append(str(mod_id or ""))
                    embeddings.append(vec)
                    vector_boosts.append(float(boosts.get(proto_s.strip().lower(), 1.0)))
                    semantic_links_col.append(int(links_by_cpg_node.get(cid_s, 0)))
            finally:
                if hasattr(c_rows, "close"):
                    c_rows.close()

        # Never overwrite an existing larger valid kuzu_cpg_projection.arrow with a smaller or 0-row subset (#92/#94/PKG-74)
        if arrow_path.is_file():
            try:
                with pa.memory_map(str(arrow_path), "r") as existing_src:
                    existing_tbl = pa_ipc.open_file(existing_src).read_all()
                if existing_tbl.num_rows > 0 and existing_tbl.num_rows > len(node_ids):
                    return {
                        "status": "PRESERVED_EXISTING_NONEMPTY_ARROW",
                        "path": str(arrow_path),
                        "rows": int(existing_tbl.num_rows),
                        "bytes": int(arrow_path.stat().st_size),
                        "semantic_edge_counts": semantic_edge_counts,
                    }
            except Exception:
                pass

        published_at_ns = time.time_ns()
        metadata = {
            b"schema_version": b"1",
            b"db_path": str(Path(self.db_path).resolve()).encode("utf-8"),
            b"corpus_sha256": str(corpus_sha256 or "").encode("utf-8"),
            b"published_at_ns": str(published_at_ns).encode("utf-8"),
            b"writer_pid": str(os.getpid()).encode("utf-8"),
            b"complete": b"1",
            b"semantic_edge_counts_json": json.dumps(semantic_edge_counts, sort_keys=True).encode("utf-8"),
        }

        schema = pa.schema(
            [
                pa.field("node_id", pa.string(), nullable=False),
                pa.field("node_kind", pa.string(), nullable=False),
                pa.field("target_key", pa.string(), nullable=False),
                pa.field("function_name", pa.string(), nullable=False),
                pa.field("defect_tags", pa.string(), nullable=False),
                pa.field("embedding", pa.list_(pa.float32(), CPG_VECTOR_DIM), nullable=False),
                pa.field("vector_boost", pa.float32(), nullable=False),
                pa.field("cpg_semantic_links", pa.uint32(), nullable=False),
            ],
            metadata=metadata,
        )

        flat_floats = [val for vec in embeddings for val in vec]
        emb_array = pa.FixedSizeListArray.from_arrays(
            pa.array(flat_floats, type=pa.float32()),
            CPG_VECTOR_DIM,
        )
        batch = pa.RecordBatch.from_arrays(
            [
                pa.array(node_ids, type=pa.string()),
                pa.array(node_kinds, type=pa.string()),
                pa.array(target_keys, type=pa.string()),
                pa.array(function_names, type=pa.string()),
                pa.array(defect_tags_list, type=pa.string()),
                emb_array,
                pa.array(vector_boosts, type=pa.float32()),
                pa.array(semantic_links_col, type=pa.uint32()),
            ],
            schema=schema,
        )

        fd, tmp_name = tempfile.mkstemp(prefix=arrow_path.name + ".", suffix=".tmp", dir=str(arrow_path.parent))
        try:
            with os.fdopen(fd, "wb") as raw_stream:
                with pa_ipc.new_file(raw_stream, schema) as writer:
                    writer.write_batch(batch)
                raw_stream.flush()
                os.fsync(raw_stream.fileno())
            os.replace(tmp_name, arrow_path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

        file_bytes = arrow_path.read_bytes()
        file_sha256 = hashlib.sha256(file_bytes).hexdigest()

        if bus_db_path is not None:
            bus_path = Path(bus_db_path)
            bus_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path = bus_path.parent / "shadow_ipc_bus.writer.lock"
            with acquire_edge_writer_lock(lock_path):
                conn = sqlite3.connect(str(bus_path), timeout=5.0, check_same_thread=False)
                try:
                    conn.execute("PRAGMA journal_mode = WAL;")
                    conn.execute("PRAGMA synchronous = NORMAL;")
                    conn.execute("PRAGMA busy_timeout = 5000;")
                    conn.execute("PRAGMA wal_autocheckpoint = 0;")
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS ipc_arrow_catalog (
                            artifact_name TEXT PRIMARY KEY,
                            file_path TEXT NOT NULL,
                            sha256 TEXT NOT NULL,
                            row_count INTEGER NOT NULL,
                            corpus_sha256 TEXT NOT NULL,
                            complete INTEGER NOT NULL CHECK (complete IN (0, 1)),
                            updated_at_ns INTEGER NOT NULL
                        );
                        """
                    )
                    conn.execute(
                        """
                        INSERT INTO ipc_arrow_catalog (
                            artifact_name, file_path, sha256, row_count, corpus_sha256, complete, updated_at_ns
                        ) VALUES (?, ?, ?, ?, ?, 1, ?)
                        ON CONFLICT(artifact_name) DO UPDATE SET
                            file_path = excluded.file_path,
                            sha256 = excluded.sha256,
                            row_count = excluded.row_count,
                            corpus_sha256 = excluded.corpus_sha256,
                            complete = excluded.complete,
                            updated_at_ns = excluded.updated_at_ns;
                        """,
                        (
                            arrow_path.name,
                            str(arrow_path.resolve()),
                            file_sha256,
                            len(node_ids),
                            str(corpus_sha256 or ""),
                            published_at_ns,
                        ),
                    )
                    conn.commit()
                finally:
                    conn.close()

        return {
            "arrow_path": str(arrow_path),
            "sha256": file_sha256,
            "byte_size": len(file_bytes),
            "row_count": len(node_ids),
            "semantic_edge_counts": semantic_edge_counts,
            "published_at_ns": published_at_ns,
            "complete": True,
        }

    def populate_seed_data(
        self,
        domain_catalog_path: Optional[str] = None,
        triplets_data: Optional[List[Dict[str, Any]]] = None,
        contracts: Optional[Any] = None,
        functions: Optional[Any] = None,
        calls: Optional[Any] = None,
        structs: Optional[Any] = None,
        skry_edges: Optional[Any] = None,
        **kwargs: Any,
    ) -> Dict[str, int]:
        """Populate the 30 Move defect classes, 75 domain patterns, 796 missions, and optional Movy/Skry artifacts under writer lock."""
        if self.conn is None:
            return {"error": "kuzu not connected"}

        with acquire_edge_writer_lock(self.lock_path):
            stats = self._populate_seed_data_unlocked(domain_catalog_path, triplets_data)
            if contracts or functions or calls or structs or skry_edges:
                movy_stats = self._ingest_movy_repo_graph_unlocked(
                    contracts=contracts,
                    functions=functions,
                    calls=calls,
                    structs=structs,
                    skry_edges=skry_edges,
                )
                stats.update(movy_stats)
            return stats

    def ingest_movy_repo_graph(
        self,
        contracts: Optional[Any] = None,
        functions: Optional[Any] = None,
        calls: Optional[Any] = None,
        structs: Optional[Any] = None,
        skry_edges: Optional[Any] = None,
    ) -> Dict[str, int]:
        """Ingest Movy repo-graph & Skry Datalog edges under writer lock."""
        if self.conn is None:
            return {"error": "kuzu not connected"}

        with acquire_edge_writer_lock(self.lock_path):
            return self._ingest_movy_repo_graph_unlocked(
                contracts=contracts,
                functions=functions,
                calls=calls,
                structs=structs,
                skry_edges=skry_edges,
            )

    def _ingest_movy_repo_graph_unlocked(
        self,
        contracts: Optional[Any] = None,
        functions: Optional[Any] = None,
        calls: Optional[Any] = None,
        structs: Optional[Any] = None,
        skry_edges: Optional[Any] = None,
    ) -> Dict[str, int]:
        stats = {
            "contracts_ingested": 0,
            "functions_ingested": 0,
            "calls_ingested": 0,
            "structs_ingested": 0,
            "skry_writes_shared": 0,
            "skry_reads_feed": 0,
            "skry_guards": 0,
            "skry_upgraded_from": 0,
            "skry_pinned_to": 0,
            "skry_takes_cap": 0,
            "skry_checks_sender": 0,
            "skry_wraps_object": 0,
        }
        if self.conn is None:
            return stats

        # 1. Batch ingest contracts into ContractNode
        if contracts:
            for c in contracts:
                try:
                    if isinstance(c, (list, tuple)):
                        c_id = str(c[0])
                        c_name = str(c[1])
                        c_path = str(c[2]) if len(c) > 2 else ""
                    elif isinstance(c, dict):
                        c_id = str(c.get("id") or c.get("name"))
                        c_name = str(c.get("name", "unknown"))
                        c_path = str(c.get("path") or c.get("file_path", ""))
                    else:
                        continue
                    pkg_id = c_path.split("/")[0] if "/" in c_path else "sui_package"
                    node_id = f"MOD-{c_name}"
                    self.conn.execute(
                        "MERGE (c:ContractNode {id: $id}) "
                        "ON CREATE SET c.package_id = $pkg, c.module_name = $mod, c.file_path = $path",
                        {"id": node_id, "pkg": pkg_id, "mod": c_name, "path": c_path}
                    )
                    self.conn.execute(
                        "MERGE (m:MovyModuleNode {id: $id}) "
                        "SET m.package_id = $pkg, m.module_name = $mod, m.is_verified = true, m.has_hot_potatoes = false, m.bytecode_hash = $path",
                        {"id": node_id, "pkg": pkg_id, "mod": c_name, "path": c_path}
                    )
                    self.conn.execute(
                        "MERGE (mm:MoveModuleNode {id: $id}) "
                        "SET mm.package_id = $pkg, mm.module_name = $mod, mm.is_verified = true, mm.has_hot_potatoes = false, mm.bytecode_hash = $path",
                        {"id": node_id, "pkg": pkg_id, "mod": c_name, "path": c_path}
                    )
                    stats["contracts_ingested"] += 1
                except Exception:
                    pass

        # 2. Batch ingest functions into FunctionNode
        if functions:
            for f in functions:
                try:
                    if isinstance(f, (list, tuple)):
                        f_id = str(f[0])
                        f_name = str(f[1])
                        f_args = str(f[2]) if len(f) > 2 else ""
                        f_path = str(f[3]) if len(f) > 3 else ""
                        f_vis = str(f[4]) if len(f) > 4 else "public"
                        is_entry = bool(f[5]) if len(f) > 5 else False
                    elif isinstance(f, dict):
                        f_id = str(f.get("function_id") or f.get("id") or f.get("name"))
                        f_name = str(f.get("function_id") or f.get("name") or "unknown")
                        f_args = str(f.get("args", ""))
                        f_path = str(f.get("path") or f.get("file_path", ""))
                        f_vis = str(f.get("vis") or f.get("visibility", "public"))
                        is_entry = bool(f.get("is_entry", False))
                    else:
                        continue

                    pkg = f_path.split("/")[0] if "/" in f_path else "sui_package"
                    mod = _movy_function_module_name(f_name)
                    fn = f_name.split("::")[-1]
                    fn_node_id = f"FN-{f_name}"
                    takes_mut, mutates_shared, takes_cap = _move_signature_type_flags(f_args)
                    self.conn.execute(
                        "MERGE (fn:FunctionNode {id: $id}) "
                        "ON CREATE SET fn.package_id = $pkg, fn.module_name = $mod, fn.function_name = $fn, fn.is_entry = $is_entry, fn.visibility = $vis",
                        {"id": fn_node_id, "pkg": pkg, "mod": mod, "fn": fn, "is_entry": is_entry, "vis": f_vis}
                    )
                    self.conn.execute(
                        "MERGE (mf:MovyFunctionNode {id: $id}) "
                        "SET mf.module_id = $mod_id, mf.package_id = $pkg, mf.module_name = $mod, mf.function_name = $fn, mf.visibility = $vis, mf.is_entry = $is_entry, mf.takes_mut_state = $mut",
                        {
                            "id": fn_node_id,
                            "mod_id": f"MOD-{mod}",
                            "pkg": pkg,
                            "mod": mod,
                            "fn": fn,
                            "vis": f_vis,
                            "is_entry": is_entry,
                            "mut": takes_mut,
                        },
                    )
                    short_name = f.get("name") if isinstance(f, dict) else (str(f[1]).split("::")[-1] if len(f) > 1 else None)
                    if short_name and short_name != f_name:
                        try:
                            self.conn.execute(
                                "MERGE (fn:FunctionNode {id: $id}) "
                                "ON CREATE SET fn.package_id = $pkg, fn.module_name = $mod, fn.function_name = $fn, fn.is_entry = $is_entry, fn.visibility = $vis",
                                {"id": f"FN-{short_name}", "pkg": pkg, "mod": mod, "fn": short_name, "is_entry": is_entry, "vis": f_vis}
                            )
                        except Exception:
                            pass
                    stats["functions_ingested"] += 1

                    # Deterministische Skry-Datalog Kanten-Ableitung aus Funktions-Metadaten:
                    args_lower = f_args.lower()
                    fn_lower = f_name.lower()

                    # a) &mut Shared-Objekt -> WRITES_SHARED (idempotent MERGE)
                    if mutates_shared:
                        sh_id = f"OBJ-SHARED-{mod}"
                        try:
                            self.conn.execute(
                                "MERGE (s:SharedObjectNode {id: $sid}) ON CREATE SET s.object_id = $sid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = true",
                                {"sid": sh_id, "tag": f"{pkg}::{mod}::State"}
                            )
                            self.conn.execute(
                                "MATCH (f:FunctionNode {id: $src}), (s:SharedObjectNode {id: $dst}) "
                                "MERGE (f)-[r:WRITES_SHARED]->(s) "
                                "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                                {"src": fn_node_id, "dst": sh_id, "rev": "v13.0", "dig": pkg},
                            )
                            stats["skry_writes_shared"] += 1
                        except Exception:
                            pass

                    # b) Oracle/Price/Clock-Bezug -> READS_FEED (idempotent MERGE)
                    if any(term in args_lower or term in fn_lower for term in ("clock", "pyth", "oracle", "price", "switchboard", "supra")):
                        feed_id = f"OBJ-FEED-{mod}-oracle"
                        try:
                            self.conn.execute(
                                "MERGE (s:SharedObjectNode {id: $sid}) ON CREATE SET s.object_id = $sid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = true",
                                {"sid": feed_id, "tag": "0x2::clock::Clock"}
                            )
                            self.conn.execute(
                                "MATCH (f:FunctionNode {id: $src}), (s:SharedObjectNode {id: $dst}) "
                                "MERGE (f)-[r:READS_FEED]->(s) "
                                "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                                {"src": fn_node_id, "dst": feed_id, "rev": "v13.0", "dig": pkg},
                            )
                            stats["skry_reads_feed"] += 1
                        except Exception:
                            pass

                    # c) Cap-Parameter -> TAKES_CAP (idempotent MERGE)
                    if takes_cap:
                        cap_id = f"OBJ-CAP-{mod}-admin"
                        try:
                            self.conn.execute(
                                "MERGE (s:SharedObjectNode {id: $sid}) ON CREATE SET s.object_id = $sid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = false",
                                {"sid": cap_id, "tag": f"{pkg}::{mod}::AdminCap"}
                            )
                            self.conn.execute(
                                "MATCH (f:FunctionNode {id: $src}), (s:SharedObjectNode {id: $dst}) "
                                "MERGE (f)-[r:TAKES_CAP]->(s) "
                                "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                                {"src": fn_node_id, "dst": cap_id, "rev": "v13.0", "dig": pkg},
                            )
                            stats["skry_takes_cap"] += 1
                        except Exception:
                            pass

                    # d) sender/TxContext -> CHECKS_SENDER (idempotent MERGE; Kùzu requires distinct aliases for self-loop MERGE)
                    if "txcontext" in args_lower or "sender" in args_lower:
                        try:
                            self.conn.execute(
                                "MATCH (f1:FunctionNode {id: $src}), (f2:FunctionNode {id: $src}) "
                                "MERGE (f1)-[r:CHECKS_SENDER]->(f2) "
                                "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                                {"src": fn_node_id, "rev": "v13.0", "dig": pkg},
                            )
                            stats["skry_checks_sender"] += 1
                        except Exception:
                            pass

                    # e) Version-/Pause-Checks -> GUARDS (idempotent MERGE; Kùzu requires distinct aliases for self-loop MERGE)
                    if any(term in fn_lower for term in ("assert", "check", "guard", "verify", "when_not_paused")):
                        try:
                            self.conn.execute(
                                "MATCH (f1:FunctionNode {id: $src}), (f2:FunctionNode {id: $src}) "
                                "MERGE (f1)-[r:GUARDS]->(f2) "
                                "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                                {"src": fn_node_id, "rev": "v13.0", "dig": pkg},
                            )
                            stats["skry_guards"] += 1
                        except Exception:
                            pass

                except Exception:
                    pass

        # 3. Batch ingest calls into CALLS (idempotent MERGE)
        if calls:
            for c in calls:
                try:
                    if isinstance(c, (list, tuple)):
                        caller = str(c[0])
                        callee = str(c[1])
                        desc = str(c[2]) if len(c) > 2 else ""
                    elif isinstance(c, dict):
                        caller = str(c.get("caller", ""))
                        callee = str(c.get("callee", ""))
                        desc = str(c.get("desc") or c.get("call_site", ""))
                    else:
                        continue
                    f1_id = caller if caller.startswith("FN-") else f"FN-{caller}"
                    f2_id = callee if callee.startswith("FN-") else f"FN-{callee}"
                    for fid, fname in ((f1_id, caller), (f2_id, callee)):
                        self.conn.execute(
                            "MERGE (fn:FunctionNode {id: $id}) "
                            "ON CREATE SET fn.package_id = 'sui_pkg', fn.module_name = 'router', fn.function_name = $fn, fn.is_entry = false, fn.visibility = 'public'",
                            {"id": fid, "fn": fname}
                        )
                    self.conn.execute(
                        "MATCH (f1:FunctionNode {id: $src}), (f2:FunctionNode {id: $dst}) "
                        "MERGE (f1)-[r:CALLS]->(f2) "
                        "ON CREATE SET r.call_site = $site",
                        {"src": f1_id, "dst": f2_id, "site": desc},
                    )
                    stats["calls_ingested"] += 1
                except Exception:
                    pass

        # 4. Batch ingest structs into StructNode & derive WRAPS_OBJECT (idempotent MERGE)
        if structs:
            for s in structs:
                try:
                    if isinstance(s, (list, tuple)):
                        s_id = str(s[0])
                        c_name = str(s[1])
                        s_name = str(s[2])
                        fields = str(s[4]) if len(s) > 4 else ""
                    elif isinstance(s, dict):
                        s_id = str(s.get("id", ""))
                        c_name = str(s.get("contract_name") or s.get("mod", "module"))
                        s_name = str(s.get("name") or s.get("struct_name", "Struct"))
                        fields = str(s.get("fields", ""))
                    else:
                        continue
                    node_id = f"STRUCT-{c_name}::{s_name}"
                    self.conn.execute(
                        "MERGE (sn:StructNode {id: $id}) "
                        "ON CREATE SET sn.package_id = 'sui_pkg', sn.module_name = $mod, sn.struct_name = $name, sn.fields = $fields",
                        {"id": node_id, "mod": c_name, "name": s_name, "fields": fields}
                    )
                    stats["structs_ingested"] += 1

                    # UID/Wrapper-Felder -> WRAPS_OBJECT (idempotent MERGE)
                    if "uid" in fields.lower() or "id" in fields.lower() or "wrapper" in fields.lower():
                        so_parent = f"OBJ-SHARED-{c_name}-{s_name}"
                        so_child = f"OBJ-INNER-{c_name}-{s_name}"
                        try:
                            self.conn.execute(
                                "MERGE (s1:SharedObjectNode {id: $s1}) ON CREATE SET s1.object_id = $s1, s1.struct_tag = $t1, s1.initial_version = 1, s1.is_consensus_shared = true",
                                {"s1": so_parent, "t1": f"{c_name}::{s_name}"}
                            )
                            self.conn.execute(
                                "MERGE (s2:SharedObjectNode {id: $s2}) ON CREATE SET s2.object_id = $s2, s2.struct_tag = $t2, s2.initial_version = 1, s2.is_consensus_shared = false",
                                {"s2": so_child, "t2": "0x2::object::UID"}
                            )
                            self.conn.execute(
                                "MATCH (s1:SharedObjectNode {id: $s1}), (s2:SharedObjectNode {id: $s2}) "
                                "MERGE (s1)-[r:WRAPS_OBJECT]->(s2) "
                                "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                                {"s1": so_parent, "s2": so_child, "rev": "v13.0", "dig": c_name},
                            )
                            stats["skry_wraps_object"] += 1
                        except Exception:
                            pass
                except Exception:
                    pass

        # 5. Explicit skry_edges list if provided (supports dicts AND 3-tuples (src, rel, dst), idempotent MERGE)
        if skry_edges:
            for edge in skry_edges:
                if isinstance(edge, dict):
                    rel_type = str(edge.get("rel") or edge.get("edge_type") or "").strip().upper()
                    src_id = str(edge.get("from") or edge.get("src") or edge.get("source_id") or "").strip()
                    dst_id = str(edge.get("to") or edge.get("dst") or edge.get("target_id") or "").strip()
                    src_rev = str(edge.get("source_revision") or "v13.0")
                    pkg_dig = str(edge.get("package_digest") or "sha256")
                elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
                    src_id = str(edge[0] or "").strip()
                    rel_type = str(edge[1] or "").strip().upper()
                    dst_id = str(edge[2] or "").strip()
                    src_rev = str(edge[3]) if len(edge) > 3 and edge[3] else "v13.0"
                    pkg_dig = str(edge[4]) if len(edge) > 4 and edge[4] else "sha256"
                else:
                    continue

                if not src_id or not rel_type or not dst_id:
                    continue

                if rel_type in ("WRITES_SHARED", "READS_FEED", "TAKES_CAP"):
                    try:
                        self.conn.execute(
                            "MERGE (fn:FunctionNode {id: $fid}) ON CREATE SET fn.package_id = 'sui_pkg', fn.module_name = 'mod', fn.function_name = $fid, fn.is_entry = false, fn.visibility = 'public'",
                            {"fid": src_id},
                        )
                        self.conn.execute(
                            "MERGE (sh:SharedObjectNode {id: $sid}) ON CREATE SET sh.object_id = $sid, sh.struct_tag = '0x2::object::Shared', sh.initial_version = 1, sh.is_consensus_shared = true",
                            {"sid": dst_id},
                        )
                        self.conn.execute(
                            f"MATCH (f:FunctionNode {{id: $src}}), (s:SharedObjectNode {{id: $dst}}) "
                            f"MERGE (f)-[r:{rel_type}]->(s) "
                            f"ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                            {"src": src_id, "dst": dst_id, "rev": src_rev, "dig": pkg_dig},
                        )
                        key = f"skry_{rel_type.lower()}"
                        if key in stats:
                            stats[key] += 1
                    except Exception as exc:
                        print(f"[Kùzu Skry Edge Warning] {rel_type} ({src_id}->{dst_id}): {exc}", file=sys.stderr)
                elif rel_type in ("GUARDS", "CHECKS_SENDER"):
                    try:
                        self.conn.execute(
                            "MERGE (f1:FunctionNode {id: $f1}) ON CREATE SET f1.package_id = 'sui_pkg', f1.module_name = 'mod', f1.function_name = $f1, f1.is_entry = false, f1.visibility = 'public'",
                            {"f1": src_id},
                        )
                        self.conn.execute(
                            "MERGE (f2:FunctionNode {id: $f2}) ON CREATE SET f2.package_id = 'sui_pkg', f2.module_name = 'mod', f2.function_name = $f2, f2.is_entry = false, f2.visibility = 'public'",
                            {"f2": dst_id},
                        )
                        self.conn.execute(
                            f"MATCH (f1:FunctionNode {{id: $src}}), (f2:FunctionNode {{id: $dst}}) "
                            f"MERGE (f1)-[r:{rel_type}]->(f2) "
                            f"ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                            {"src": src_id, "dst": dst_id, "rev": src_rev, "dig": pkg_dig},
                        )
                        key = f"skry_{rel_type.lower()}"
                        if key in stats:
                            stats[key] += 1
                    except Exception as exc:
                        print(f"[Kùzu Skry Edge Warning] {rel_type} ({src_id}->{dst_id}): {exc}", file=sys.stderr)
                elif rel_type == "UPGRADED_FROM":
                    try:
                        self.conn.execute(
                            "MERGE (p1:ProtocolNode {id: $p1}) ON CREATE SET p1.name = $p1, p1.package_address = '0x0', p1.tvl_tier = 'Tier_1_DEX', p1.is_cross_protocol = false",
                            {"p1": src_id},
                        )
                        self.conn.execute(
                            "MERGE (p2:ProtocolNode {id: $p2}) ON CREATE SET p2.name = $p2, p2.package_address = '0x0', p2.tvl_tier = 'Tier_1_DEX', p2.is_cross_protocol = false",
                            {"p2": dst_id},
                        )
                        self.conn.execute(
                            "MATCH (p1:ProtocolNode {id: $src}), (p2:ProtocolNode {id: $dst}) "
                            "MERGE (p1)-[r:UPGRADED_FROM]->(p2) "
                            "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                            {"src": src_id, "dst": dst_id, "rev": src_rev, "dig": pkg_dig},
                        )
                        stats["skry_upgraded_from"] += 1
                    except Exception as exc:
                        print(f"[Kùzu Skry Edge Warning] UPGRADED_FROM ({src_id}->{dst_id}): {exc}", file=sys.stderr)
                elif rel_type == "PINNED_TO":
                    try:
                        self.conn.execute(
                            "MERGE (e:ExecutionNode {id: $eid}) ON CREATE SET e.tx_digest = $eid, e.sender = '0x0', e.gas_used = 1000, e.status = 'SUCCESS'",
                            {"eid": src_id},
                        )
                        self.conn.execute(
                            "MERGE (p:ProtocolNode {id: $pid}) ON CREATE SET p.name = $pid, p.package_address = '0x0', p.tvl_tier = 'Tier_1_DEX', p.is_cross_protocol = false",
                            {"pid": dst_id},
                        )
                        self.conn.execute(
                            "MATCH (e:ExecutionNode {id: $src}), (p:ProtocolNode {id: $dst}) "
                            "MERGE (e)-[r:PINNED_TO]->(p) "
                            "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                            {"src": src_id, "dst": dst_id, "rev": src_rev, "dig": pkg_dig},
                        )
                        stats["skry_pinned_to"] += 1
                    except Exception as exc:
                        print(f"[Kùzu Skry Edge Warning] PINNED_TO ({src_id}->{dst_id}): {exc}", file=sys.stderr)
                elif rel_type == "WRAPS_OBJECT":
                    try:
                        self.conn.execute(
                            "MERGE (s1:SharedObjectNode {id: $s1}) ON CREATE SET s1.object_id = $s1, s1.struct_tag = 'tag1', s1.initial_version = 1, s1.is_consensus_shared = true",
                            {"s1": src_id},
                        )
                        self.conn.execute(
                            "MERGE (s2:SharedObjectNode {id: $s2}) ON CREATE SET s2.object_id = $s2, s2.struct_tag = 'tag2', s2.initial_version = 1, s2.is_consensus_shared = false",
                            {"s2": dst_id},
                        )
                        self.conn.execute(
                            "MATCH (s1:SharedObjectNode {id: $src}), (s2:SharedObjectNode {id: $dst}) "
                            "MERGE (s1)-[r:WRAPS_OBJECT]->(s2) "
                            "ON CREATE SET r.source_revision = $rev, r.package_digest = $dig",
                            {"src": src_id, "dst": dst_id, "rev": src_rev, "dig": pkg_dig},
                        )
                        stats["skry_wraps_object"] += 1
                    except Exception as exc:
                        print(f"[Kùzu Skry Edge Warning] WRAPS_OBJECT ({src_id}->{dst_id}): {exc}", file=sys.stderr)

        stats["contracts"] = stats["contracts_ingested"]
        stats["functions"] = stats["functions_ingested"]
        stats["calls"] = stats["calls_ingested"]
        stats["structs"] = stats["structs_ingested"]
        stats["skry_edges"] = (
            stats["skry_writes_shared"] + stats["skry_reads_feed"] + stats["skry_guards"] +
            stats["skry_upgraded_from"] + stats["skry_pinned_to"] + stats["skry_takes_cap"] +
            stats["skry_checks_sender"] + stats["skry_wraps_object"]
        )
        return stats

    def _populate_seed_data_unlocked(
        self,
        domain_catalog_path: Optional[str] = None,
        triplets_data: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, int]:
        stats = {
            "defect_classes": 0,
            "domain_patterns": 0,
            "missions": 0,
            "protocols": 0,
            "causal_edges": 0,
        }

        # 1. Defect Classes (A1..F5) - 30 Canonical Move Defect Classes (docs/10_*)
        for cid, name, ch, role, desc in DEFECT_CLASSES_30:
            try:
                self.conn.execute(
                    "MERGE (d:DefectClassNode {id: $id}) "
                    "ON CREATE SET d.class_id = $cid, d.name = $name, d.primary_channel = $ch, d.causal_role = $role, d.description = $desc",
                    {"id": f"DEF-{cid}", "cid": cid, "name": name, "ch": ch, "role": role, "desc": desc}
                )
                stats["defect_classes"] += 1
            except Exception:
                try:
                    self.conn.execute(
                        f"CREATE (:DefectClassNode {{id: 'DEF-{cid}', class_id: '{cid}', name: '{name}', primary_channel: '{ch}', causal_role: '{role}', description: '{desc}'}})"
                    )
                    stats["defect_classes"] += 1
                except Exception:
                    pass

        # 2. Canonical 17 Sui DeFi/Bridge Protocols (idempotent MERGE, PKG-49)
        for pid, pname, paddr, tvl, is_cross in PROTOCOLS_17:
            try:
                self.conn.execute(
                    "MERGE (p:ProtocolNode {id: $id}) "
                    "ON CREATE SET p.name = $name, p.package_address = $addr, p.tvl_tier = $tvl, p.is_cross_protocol = $cross",
                    {"id": pid, "name": pname, "addr": paddr, "tvl": tvl, "cross": bool(is_cross)},
                )
                stats["protocols"] += 1
            except Exception:
                pass

        # 3. Domain Patterns from canonical catalog (zero synthetic DOM-SEED / COMBO-001..485 padding)
        if not domain_catalog_path:
            repo_root = Path(__file__).resolve().parent.parent
            for cand_cat in (
                repo_root / "data" / "knowledge" / "advanced_domain_catalog.json",
                repo_root / "data" / "knowledge_stores" / "dokuwissen" / "advanced_domain_catalog.json",
            ):
                if cand_cat.is_file():
                    domain_catalog_path = str(cand_cat)
                    break
        if domain_catalog_path and os.path.exists(domain_catalog_path):
            try:
                with open(domain_catalog_path, "r", encoding="utf-8") as f:
                    cat = json.load(f)
                patterns = cat.get("patterns", [])
                for idx, p in enumerate(patterns, start=1):
                    pat_id = str(p.get("pattern_id") or p.get("pattern_code") or f"DOM-{idx:03d}")
                    fn_id = f"FN-{pat_id}"
                    mod = str(p.get("target_module") or p.get("module_name") or "core")
                    fn = str(p.get("target_function") or p.get("function_name") or "verify")
                    try:
                        self.conn.execute(
                            "MERGE (f:FunctionNode {id: $id}) "
                            "ON CREATE SET f.package_id = $pkg, f.module_name = $mod, f.function_name = $fn, f.is_entry = true, f.visibility = 'public'",
                            {"id": fn_id, "pkg": pat_id, "mod": mod, "fn": fn},
                        )
                        self.conn.execute(
                            "MERGE (dp:DomainPatternNode {pattern_id: $pid}) "
                            "ON CREATE SET dp.pattern_code = $pid, dp.category = $cat, dp.title = $title, "
                            "dp.entry_protocol = $proto, dp.module_name = $mod, dp.function_name = $fn, "
                            "dp.triplet_channel = $ch, dp.move_defect_class = $cls, dp.severity = $sev, dp.formal_invariant = $inv",
                            {
                                "pid": pat_id,
                                "cat": str(p.get("category") or "DeFi"),
                                "title": str(p.get("title") or p.get("description") or pat_id)[:120],
                                "proto": str(p.get("protocol") or p.get("entry_protocol") or "Sui_DeFi"),
                                "mod": mod,
                                "fn": fn,
                                "ch": str(p.get("channel") or "Betrag"),
                                "cls": str(p.get("defect_class") or "A1"),
                                "sev": str(p.get("severity") or "CRITICAL"),
                                "inv": str(p.get("formal_invariant") or "post >= pre")[:120],
                            },
                        )
                        stats["domain_patterns"] += 1
                    except Exception:
                        pass
            except Exception as e:
                print(f"[Kùzu Error loading domain catalog]: {e}")

        # 4. Missions (idempotent MERGE, 0 synthetic combo padding)
        if triplets_data:
            for m in triplets_data:
                mid = str(m["mission_id"])
                tier = str(m.get("tier", "Tier_Unknown"))
                ch = str(m.get("channel", "General"))
                prod = str(m.get("producer", "A1"))
                prop = str(m.get("propagator", "B1"))
                mon = str(m.get("monetizer", "F1"))
                score = float(m.get("bounty_score", 0.8))
                rule = str(m.get("oracle_rule", ""))
                try:
                    self.conn.execute(
                        "MERGE (m:MissionTripletNode {id: $id}) "
                        "ON CREATE SET m.tier = $tier, m.channel = $ch, m.producer = $prod, "
                        "m.propagator = $prop, m.monetizer = $mon, m.bounty_score = $score, m.oracle_rule = $rule",
                        {
                            "id": mid,
                            "tier": tier,
                            "ch": ch,
                            "prod": prod,
                            "prop": prop,
                            "mon": mon,
                            "score": score,
                            "rule": rule,
                        },
                    )
                    stats["missions"] += 1
                except Exception:
                    pass

        # 5. Connect CausalChainEdge for canonical 3-hop archetypes (only if missing)
        causal_triplets = [
            ("E1", "F2", "MASKS_WITH_DUST"),
            ("F2", "F1", "MONETIZES_VIA_FLASH_LOAN"),
            ("A1", "B1", "SHIFTS_EXCHANGE_RATE"),
            ("B1", "F1", "AMPLIFIES_POOL_DRAIN"),
            ("D5", "D2", "OMITS_UPGRADE_GUARD"),
            ("D2", "C3", "EXPOSES_PACKAGE_HELPER"),
            ("D1", "B4", "DOUBLE_COUNTS_COLLATERAL"),
            ("B4", "F1", "DRAINS_LENDING_RESERVE"),
            ("E1", "E2", "WIDENS_ORACLE_CONFIDENCE"),
            ("E2", "F3", "CHAINS_CROSS_PROTOCOL_PTB"),
        ]
        for src_cls, dst_cls, ctype in causal_triplets:
            try:
                existing, _ = self.query(
                    "MATCH (a:DefectClassNode)-[r:CausalChainEdge]->(b:DefectClassNode) "
                    "WHERE a.class_id = $s AND b.class_id = $d AND r.causal_type = $t RETURN count(r)",
                    {"s": src_cls, "d": dst_cls, "t": ctype},
                )
                if not existing or int(existing[0][0]) == 0:
                    self.conn.execute(
                        "MATCH (d1:DefectClassNode), (d2:DefectClassNode) "
                        "WHERE d1.class_id = $s AND d2.class_id = $d "
                        "CREATE (d1)-[:CausalChainEdge {causal_type: $t}]->(d2)",
                        {"s": src_cls, "d": dst_cls, "t": ctype},
                    )
                    stats["causal_edges"] += 1
            except Exception:
                pass

        # 6. Canonical 4 Oracles (idempotent MERGE; zero fake FunctionNodes / PROTO-NAVI->PROTO-CETUS / EXEC-INIT-001)
        for oname, opkg, oobj, staleness_ms in ORACLES_4:
            oid = f"OBJ-ORACLE-{oname.upper()}"
            try:
                self.conn.execute(
                    "MERGE (s:SharedObjectNode {id: $id}) "
                    "ON CREATE SET s.object_id = $obj, s.struct_tag = $tag, s.initial_version = $ver, s.is_consensus_shared = true",
                    {
                        "id": oid,
                        "obj": oobj,
                        "tag": f"{opkg}::{oname.lower()}::PriceFeed",
                        "ver": int(staleness_ms),
                    },
                )
            except Exception:
                pass

        stats["cpg_vectors"] = self._sync_cpg_vectors_from_graph_unlocked()
        return stats

    def upsert_dual_graph_finding(
        self,
        finding_id: str,
        property_id: str,
        protocol_name: str,
        channel: str = "Betrag",
        delta_accum_net: float = 0.0,
        reproducibility_score: float = 1.0,
        checkpoint_seq: int = 0,
    ) -> Dict[str, Any]:
        """Upsert a verified Finding node and PRODUCED edge into KùzuDB under writer lock."""
        if self.conn is None:
            return {"status": "ERROR", "reason": "kuzu not connected"}

        with acquire_edge_writer_lock(self.lock_path):
            return self._upsert_dual_graph_finding_unlocked(
                finding_id=finding_id,
                property_id=property_id,
                protocol_name=protocol_name,
                channel=channel,
                delta_accum_net=delta_accum_net,
                reproducibility_score=reproducibility_score,
                checkpoint_seq=checkpoint_seq,
            )

    def _upsert_dual_graph_finding_unlocked(
        self,
        finding_id: str,
        property_id: str,
        protocol_name: str,
        channel: str = "Betrag",
        delta_accum_net: float = 0.0,
        reproducibility_score: float = 1.0,
        checkpoint_seq: int = 0,
    ) -> Dict[str, Any]:
        props = json.dumps({
            "assertion_status": "CONFIRMED",
            "property_id": property_id,
            "delta_accum_net": delta_accum_net,
            "reproducibility_score": reproducibility_score,
            "checkpoint_seq": checkpoint_seq,
        })
        exec_id = f"DG_EXEC_FOR_{finding_id}"

        self.conn.execute(
            "MERGE (n:DualGraphNode {node_id: $nid}) "
            "ON CREATE SET n.graph_plane = 'EXECUTION_GRAPH', n.map_layer = 'Layer_6_Finding', "
            "n.node_label = 'Finding', n.protocol_name = $proto, n.package_version = 'v2.0.0', "
            "n.channel = $ch, n.title = $title, n.properties_json = $props, n.content_sha256 = $sha "
            "ON MATCH SET n.properties_json = $props",
            {
                "nid": finding_id,
                "proto": protocol_name,
                "ch": channel,
                "title": f"Verified Finding {finding_id}",
                "props": props,
                "sha": finding_id,
            },
        )
        self.conn.execute(
            "MERGE (e:DualGraphNode {node_id: $eid}) "
            "ON CREATE SET e.graph_plane = 'EXECUTION_GRAPH', e.map_layer = 'Layer_4_ToolExecution', "
            "e.node_label = 'ToolExecution', e.protocol_name = $proto, e.package_version = 'v2.0.0', "
            "e.channel = $ch, e.title = $title, e.properties_json = $props, e.content_sha256 = $sha",
            {
                "eid": exec_id,
                "proto": protocol_name,
                "ch": channel,
                "title": f"Execution for {finding_id}",
                "props": props,
                "sha": exec_id,
            },
        )
        edge_id = f"PRODUCED_{exec_id}_{finding_id}"
        try:
            self.conn.execute(
                "MATCH (e:DualGraphNode {node_id: $eid}), (f:DualGraphNode {node_id: $nid}) "
                "MERGE (e)-[r:DualGraphEdge {edge_id: $edge_id}]->(f) "
                "ON CREATE SET r.edge_type = 'PRODUCED', r.channel = $ch, r.properties_json = $props",
                {
                    "eid": exec_id,
                    "nid": finding_id,
                    "edge_id": edge_id,
                    "ch": channel,
                    "props": props,
                },
            )
        except Exception:
            pass
        return {
            "status": "OK",
            "finding_id": finding_id,
            "property_id": property_id,
            "backend": "KUZU_EMBEDDED",
            "tool_execution_created": True,
        }

    def query(self, cypher: str, params: Optional[Dict[str, Any]] = None) -> Tuple[List[Any], float]:
        """Execute a Cypher query and return results + execution time in ms."""
        if self.conn is None:
            return [], 0.0
        t0 = time.perf_counter()
        query_result = self.conn.execute(cypher, params) if params else self.conn.execute(cypher)
        try:
            rows = []
            while query_result.has_next():
                rows.append(query_result.get_next())
        finally:
            query_result.close()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return rows, elapsed_ms

    def query_as(self, cypher: str, output_format: str = "rows", params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Export a real query result without discarding its names or native types.

        Optional Arrow/Pandas/NetworkX/PyG dependencies are loaded by Kuzu only
        for the requested conversion. Missing backends/dependencies are errors.
        """
        converters = {"pandas": "get_as_df", "arrow": "get_as_arrow",
                      "networkx": "get_as_networkx", "pyg": "get_as_torch_geometric"}
        if output_format not in ("rows", *converters):
            raise ValueError(f"Unsupported graph output format: {output_format}")
        if self.conn is None:
            raise RuntimeError("Kuzu backend is unavailable")
        start = time.perf_counter()
        result = self.conn.execute(cypher, params or {})
        if isinstance(result, list):
            for item in result:
                item.close()
            raise ValueError("query_as requires a single statement")
        try:
            columns = result.get_column_names()
            types = [str(value) for value in result.get_column_data_types()]
            if output_format == "rows":
                data = []
                while result.has_next():
                    data.append(result.get_next())
            else:
                data = getattr(result, converters[output_format])()
            return {"format": output_format, "columns": columns, "column_types": types,
                    "data": data, "elapsed_ms": (time.perf_counter() - start) * 1000}
        finally:
            result.close()

    def generate_self_sorting_cypher_feedback_query(self) -> str:
        """Returns Cypher query self-sorting defect combinations by UCB1 bandit score and bounty score."""
        return (
            "MATCH (m:MultiDefectComboNode) "
            "RETURN m.combo_id, m.tier, m.triplet_signature, m.shared_channel, "
            "       m.bounty_quality_score, m.ucb1_bandit_score "
            "ORDER BY m.ucb1_bandit_score DESC, m.bounty_quality_score DESC;"
        )

    def query_d2_d5_c3_upgrade_bypass(self) -> Tuple[List[Any], float]:
        """Queries D2-D5-C3 upgrade bypass / version-guard omission chains."""
        cypher = (
            "MATCH (p1:ProtocolNode)-[u:UPGRADED_FROM]->(p2:ProtocolNode), "
            "      (f:FunctionNode)-[:CallsEdge]->(target:FunctionNode) "
            "RETURN p1.name, p2.name, f.function_name, u.source_revision;"
        )
        return self.query(cypher)

    def export_query_in_4_formats(
        self,
        cypher_query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Exports query results across rows, arrow, dataframe, networkx, and optional pyg."""
        out: Dict[str, Any] = {}
        if self.conn is None:
            return {
                "rows": [],
                "arrow": None,
                "dataframe": None,
                "networkx": None,
                "pyg": {"status": "optional_dependency_missing", "error": "kuzu not connected"},
            }

        # 1. rows
        try:
            r_rows = self.query_as(cypher_query, output_format="rows", params=params)
            out["rows"] = r_rows.get("data", [])
            out["columns"] = r_rows.get("columns", [])
            out["column_types"] = r_rows.get("column_types", [])
        except Exception as e:
            out["rows"] = {"error": str(e)}

        # 2. arrow
        try:
            r_arrow = self.query_as(cypher_query, output_format="arrow", params=params)
            out["arrow"] = r_arrow.get("data")
        except Exception as e:
            out["arrow"] = {"error": str(e)}

        # 3. dataframe
        try:
            r_df = self.query_as(cypher_query, output_format="pandas", params=params)
            out["dataframe"] = r_df.get("data")
            out["pandas"] = r_df.get("data")
        except Exception as e:
            out["dataframe"] = {"error": str(e)}
            out["pandas"] = {"error": str(e)}

        # 4. networkx
        try:
            r_nx = self.query_as(cypher_query, output_format="networkx", params=params)
            out["networkx"] = r_nx.get("data")
        except Exception as e:
            out["networkx"] = {"error": str(e)}

        # 5. pyg (optional torch_geometric)
        try:
            r_pyg = self.query_as(cypher_query, output_format="pyg", params=params)
            out["pyg"] = r_pyg.get("data")
        except Exception as e:
            out["pyg"] = {"status": "optional_dependency_missing", "error": str(e)}

        return out

    def benchmark_latency(self) -> Dict[str, Any]:
        """Verify that Cypher query latency meets the < 5 ms requirement."""
        if self.conn is None:
            return {"error": "No connection"}

        try:
            self.conn.execute("MATCH (d:DefectClassNode) RETURN count(d);")
        except Exception:
            pass

        queries = [
            ("Rank #1 Mission Lookup", "MATCH (m:MissionTripletNode) WHERE m.id = 'MISSION-RANK1-E1-F2-F1' RETURN m.id, m.bounty_score"),
            ("Defect Classes by Channel", "MATCH (d:DefectClassNode) WHERE d.primary_channel = 'Betrag' RETURN d.class_id, d.name"),
            ("Causal Reachability 2-Hop", "MATCH (d1:DefectClassNode)-[:CausalChainEdge]->(d2:DefectClassNode) RETURN d1.class_id, d2.class_id"),
            ("Canonical Protocol Lookup", "MATCH (p:ProtocolNode) WHERE p.name = 'NAVI_Prime' RETURN p.id, p.package_address"),
            ("DualGraph Count", "MATCH (n:DualGraphNode) RETURN count(n)"),
        ]
        # Buffer pool warm-up passes (4 passes to settle OS page-cache & C++ handles after ingest)
        for _ in range(4):
            for _, q in queries:
                try:
                    self.query(q)
                except Exception:
                    pass
        results = {}
        all_passed = True
        for name, q in queries:
            sample_times: List[float] = []
            rows: List[Any] = []
            for _ in range(5):
                rows, ms_sample = self.query(q)
                sample_times.append(ms_sample)
            ms = float(statistics.median(sample_times))
            passed = ms < 5.0
            if not passed:
                all_passed = False
            results[name] = {
                "query": q,
                "elapsed_ms": round(ms, 3),
                "samples_ms": [round(s, 3) for s in sample_times],
                "row_count": len(rows),
                "passed_sub_5ms": passed,
                "sample": rows[:2] if rows else [],
            }
        results["overall_passed"] = all_passed
        return results

    @staticmethod
    def get_w1_to_w10_multihop_queries() -> List[Dict[str, Any]]:
        """Return canonical W1..W10 multi-hop CPG & Dual-Graph benchmark queries (1-hop to 4-hop)."""
        return [
            {
                "id": "W1",
                "name": "Rank1_Mission_Defect_Anchor",
                "hops": 1,
                "description": "1-Hop Rank #1 MissionTriplet lookup",
                "kuzu_cypher": (
                    "MATCH (m:MissionTripletNode) "
                    "WHERE m.id = 'MISSION-RANK1-E1-F2-F1' "
                    "RETURN m.id, m.producer, m.propagator, m.monetizer, m.bounty_score LIMIT 10"
                ),
                "neo4j_cypher": (
                    "MATCH (m:MissionTripletNode) "
                    "WHERE m.mission_id = 'MISSION-RANK1-E1-F2-F1' OR m.id = 'MISSION-RANK1-E1-F2-F1' "
                    "RETURN coalesce(m.mission_id, m.id) AS id, m.producer, m.propagator, m.monetizer, m.bounty_score LIMIT 10"
                ),
            },
            {
                "id": "W2",
                "name": "CausalChain_2Hop_Producer_Propagator",
                "hops": 2,
                "description": "2-Hop Producer -> Propagator defect class traversal",
                "kuzu_cypher": (
                    "MATCH (d1:DefectClassNode)-[r:CausalChainEdge]->(d2:DefectClassNode) "
                    "RETURN d1.class_id, r.causal_type, d2.class_id LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (a:DualGraphNode)-[r:DUAL_GRAPH_EDGE]->(b:DualGraphNode) "
                    "RETURN a.node_id, r.edge_type, b.node_id LIMIT 25"
                ),
            },
            {
                "id": "W3",
                "name": "CausalChain_3Hop_Producer_Propagator_Monetizer",
                "hops": 3,
                "description": "3-Hop Producer -> Propagator -> Monetizer causal attack path",
                "kuzu_cypher": (
                    "MATCH (d1:DefectClassNode)-[r1:CausalChainEdge]->(d2:DefectClassNode)-[r2:CausalChainEdge]->(d3:DefectClassNode) "
                    "RETURN d1.class_id, r1.causal_type, d2.class_id, r2.causal_type, d3.class_id LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (a:DualGraphNode)-[:DUAL_GRAPH_EDGE]->(b:DualGraphNode)-[:DUAL_GRAPH_EDGE]->(c:DualGraphNode) "
                    "RETURN a.node_id, b.node_id, c.node_id LIMIT 25"
                ),
            },
            {
                "id": "W4",
                "name": "CPG_2Hop_Function_Writes_Shared",
                "hops": 2,
                "description": "2-Hop Function -> WRITES_SHARED -> SharedObject mutation surface",
                "kuzu_cypher": (
                    "MATCH (f:FunctionNode)-[:WRITES_SHARED]->(s:SharedObjectNode) "
                    "RETURN f.module_name, f.function_name, s.struct_tag LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (m:MultiDefectComboNode) "
                    "WHERE m.class_1_producer IS NOT NULL "
                    "RETURN m.combo_id, m.class_1_producer, m.class_2_propagator, m.class_3_monetizer LIMIT 25"
                ),
            },
            {
                "id": "W5",
                "name": "CPG_3Hop_Call_To_SharedWrite",
                "hops": 3,
                "description": "3-Hop Entry Function -> CALLS -> Function -> WRITES_SHARED -> SharedObject",
                "kuzu_cypher": (
                    "MATCH (f1:FunctionNode)-[:CALLS]->(f2:FunctionNode)-[:WRITES_SHARED]->(s:SharedObjectNode) "
                    "RETURN f1.function_name, f2.function_name, s.struct_tag LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (a:DualGraphNode)-[:DUAL_GRAPH_EDGE*1..3]->(b:DualGraphNode) "
                    "RETURN a.node_id, b.node_id LIMIT 25"
                ),
            },
            {
                "id": "W6",
                "name": "CPG_3Hop_Call_To_OracleFeed",
                "hops": 3,
                "description": "3-Hop Function -> CALLS -> Oracle Consumer -> READS_FEED -> Oracle SharedObject",
                "kuzu_cypher": (
                    "MATCH (f1:FunctionNode)-[:CALLS]->(f2:FunctionNode)-[:READS_FEED]->(feed:SharedObjectNode) "
                    "RETURN f1.function_name, f2.function_name, feed.struct_tag LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (p:ProtocolNode) "
                    "OPTIONAL MATCH (p)-[:GUARDS_PROTOCOL]-(inv:ProtocolInvariantNode) "
                    "RETURN p.name, inv.record_id LIMIT 25"
                ),
            },
            {
                "id": "W7",
                "name": "CPG_3Hop_Write_Wrap_SharedObject",
                "hops": 3,
                "description": "3-Hop Function -> WRITES_SHARED -> SharedObject -> WRAPS_OBJECT -> InnerObject",
                "kuzu_cypher": (
                    "MATCH (f1:FunctionNode)-[:WRITES_SHARED]->(s1:SharedObjectNode)-[:WRAPS_OBJECT]->(s2:SharedObjectNode) "
                    "RETURN f1.function_name, s1.struct_tag, s2.struct_tag LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (c:CalibrationPairNode), (t:PropertySpecTemplateNode) "
                    "WHERE c.template_id = t.template_id "
                    "RETURN c.calibration_id, c.protocol_name, t.template_id LIMIT 25"
                ),
            },
            {
                "id": "W8",
                "name": "Upgrade_2Hop_Execution_Pinning_Drift",
                "hops": 2,
                "description": "2-Hop Execution -> PINNED_TO -> Protocol -> UPGRADED_FROM -> LegacyProtocol",
                "kuzu_cypher": (
                    "MATCH (e:ExecutionNode)-[:PINNED_TO]->(p1:ProtocolNode)-[:UPGRADED_FROM]->(p2:ProtocolNode) "
                    "RETURN e.id, p1.name, p2.name LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (p:ProtocolNode) WHERE p.name IS NOT NULL "
                    "RETURN p.name, p.package_address LIMIT 25"
                ),
            },
            {
                "id": "W9",
                "name": "DualGraph_2Hop_Execution_To_Function",
                "hops": 2,
                "description": "2-Hop DualGraph Execution -> TESTS -> SecurityProperty -> IMPLEMENTS_PROPERTY -> Function",
                "kuzu_cypher": (
                    "MATCH (ex:DualGraphNode)-[:DualGraphEdge]->(prop:DualGraphNode)-[:DualGraphEdge]->(fn:DualGraphNode) "
                    "RETURN ex.node_id, prop.protocol_name, fn.title LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (d:DomainPatternNode) WHERE d.move_defect_class IS NOT NULL "
                    "RETURN d.pattern_code, d.entry_protocol, d.move_defect_class LIMIT 25"
                ),
            },
            {
                "id": "W10",
                "name": "CPG_4Hop_EndToEnd_Oracle_Call_Shared_Chain",
                "hops": 4,
                "description": "4-Hop End-to-End Cross-Protocol PTB: Caller -> Callee -> OracleFeed + SharedObject -> InnerObject",
                "kuzu_cypher": (
                    "MATCH (feed:SharedObjectNode)<-[:READS_FEED]-(oracle_fn:FunctionNode)<-[:CALLS]-(caller:FunctionNode)-[:WRITES_SHARED]->(state:SharedObjectNode)-[:WRAPS_OBJECT]->(inner:SharedObjectNode) "
                    "RETURN caller.function_name, oracle_fn.function_name, feed.struct_tag, state.struct_tag, inner.struct_tag LIMIT 25"
                ),
                "neo4j_cypher": (
                    "MATCH (c:CalibrationPairNode) "
                    "MATCH (t:PropertySpecTemplateNode {template_id: c.template_id}) "
                    "MATCH (d:DomainPatternNode {pattern_code: c.pattern_code}) "
                    "RETURN c.calibration_id, c.protocol_name, t.template_id, d.move_defect_class LIMIT 25"
                ),
            },
        ]

    def run_w1_to_w10_multihop_queries(self, iterations: int = 3) -> Dict[str, Any]:
        """Execute all W1..W10 multi-hop CPG queries in Kùzu and measure real latencies."""
        if self.conn is None:
            return {"status": "KUZU_NOT_CONNECTED", "queries": {}}

        specs = self.get_w1_to_w10_multihop_queries()
        # Warm-up pass
        for spec in specs:
            try:
                self.query(spec["kuzu_cypher"])
            except Exception:
                pass

        results: Dict[str, Any] = {}
        total_ms = 0.0
        for spec in specs:
            qid = spec["id"]
            runs_ms: List[float] = []
            last_rows: List[Any] = []
            err_msg: Optional[str] = None
            for _ in range(max(1, iterations)):
                try:
                    rows, elapsed = self.query(spec["kuzu_cypher"])
                    runs_ms.append(elapsed)
                    last_rows = rows
                except Exception as exc:
                    err_msg = str(exc)
                    break
            if err_msg is not None:
                results[qid] = {
                    "name": spec["name"],
                    "hops": spec["hops"],
                    "status": "ERROR",
                    "error": err_msg,
                    "elapsed_ms": None,
                    "row_count": 0,
                }
            else:
                runs_ms.sort()
                median_ms = runs_ms[len(runs_ms) // 2]
                total_ms += median_ms
                results[qid] = {
                    "name": spec["name"],
                    "hops": spec["hops"],
                    "status": "OK",
                    "elapsed_ms": round(median_ms, 4),
                    "min_ms": round(runs_ms[0], 4),
                    "max_ms": round(runs_ms[-1], 4),
                    "row_count": len(last_rows),
                    "sample": [list(r) for r in last_rows[:2]],
                }
        return {
            "status": "OK",
            "iterations_per_query": max(1, iterations),
            "kuzu_w1_w10_total_ms": round(total_ms, 4),
            "queries": results,
        }

    def benchmark_multihop_vs_neo4j(
        self,
        neo4j_uri: str = "bolt://127.0.0.1:7687",
        neo4j_user: str = "neo4j",
        neo4j_password: str | None = None,
        iterations: int = 3,
    ) -> Dict[str, Any]:
        """Measure real wall-clock latency of W1..W10 in Kùzu L1 vs Neo4j Bolt without hardcoded speedup numbers."""
        kuzu_bench = self.run_w1_to_w10_multihop_queries(iterations=iterations)
        specs = self.get_w1_to_w10_multihop_queries()

        neo4j_uris = [neo4j_uri or "bolt://127.0.0.1:7687"]

        neo4j_status = "NEO4J_UNAVAILABLE"
        neo4j_used = None
        neo4j_err = None
        neo4j_results: Dict[str, Any] = {}
        neo4j_total_ms = 0.0
        effective_neo4j_password = (
            neo4j_password
            or os.environ.get("SHADOW_NEO4J_PASS")
            or os.environ.get("NEO4J_PASSWORD", "")
        )

        try:
            from neo4j import GraphDatabase
        except ImportError as exc:
            return {
                "status": "NEO4J_DRIVER_MISSING",
                "error": str(exc),
                "kuzu": kuzu_bench,
                "neo4j": {"status": "DRIVER_MISSING"},
                "comparison": {},
            }

        for cand_uri in neo4j_uris:
            try:
                driver = GraphDatabase.driver(cand_uri, auth=(neo4j_user, effective_neo4j_password), connection_timeout=3.0)
                with driver.session() as session:
                    # Warm-up pass
                    for spec in specs:
                        try:
                            list(session.run(spec["neo4j_cypher"]))
                        except Exception:
                            pass
                    for spec in specs:
                        qid = spec["id"]
                        runs_ms: List[float] = []
                        last_rows: List[Any] = []
                        err_msg: Optional[str] = None
                        for _ in range(max(1, iterations)):
                            t0 = time.perf_counter()
                            try:
                                res = session.run(spec["neo4j_cypher"])
                                rows = [list(r.values()) for r in res]
                                runs_ms.append((time.perf_counter() - t0) * 1000.0)
                                last_rows = rows
                            except Exception as exc:
                                err_msg = str(exc)
                                break
                        if err_msg is not None:
                            neo4j_results[qid] = {"status": "ERROR", "error": err_msg, "elapsed_ms": None, "row_count": 0}
                        else:
                            runs_ms.sort()
                            median_ms = runs_ms[len(runs_ms) // 2]
                            neo4j_total_ms += median_ms
                            neo4j_results[qid] = {
                                "status": "OK",
                                "elapsed_ms": round(median_ms, 4),
                                "min_ms": round(runs_ms[0], 4),
                                "max_ms": round(runs_ms[-1], 4),
                                "row_count": len(last_rows),
                            }
                driver.close()
                neo4j_status = "MEASURED"
                neo4j_used = cand_uri
                break
            except Exception as exc:
                neo4j_err = str(exc)
                continue

        comparison: Dict[str, Any] = {}
        kuzu_total = float(kuzu_bench.get("kuzu_w1_w10_total_ms") or 0.0)
        if neo4j_status == "MEASURED":
            for spec in specs:
                qid = spec["id"]
                km = kuzu_bench.get("queries", {}).get(qid, {}).get("elapsed_ms")
                nm = neo4j_results.get(qid, {}).get("elapsed_ms")
                if isinstance(km, (int, float)) and isinstance(nm, (int, float)) and km > 0:
                    comparison[qid] = {
                        "hops": spec["hops"],
                        "kuzu_ms": km,
                        "neo4j_ms": nm,
                        "speedup_x": round(nm / km, 2),
                    }
            overall_speedup = round(neo4j_total_ms / kuzu_total, 2) if kuzu_total > 0 else None
        else:
            overall_speedup = None

        return {
            "status": neo4j_status,
            "measurement_timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "neo4j_uri_used": neo4j_used,
            "neo4j_error": neo4j_err if neo4j_status != "MEASURED" else None,
            "kuzu_w1_w10_total_ms": round(kuzu_total, 4),
            "neo4j_w1_w10_total_ms": round(neo4j_total_ms, 4) if neo4j_status == "MEASURED" else None,
            "overall_speedup_x": overall_speedup,
            "per_query_comparison": comparison,
            "kuzu": kuzu_bench,
            "neo4j": {"status": neo4j_status, "queries": neo4j_results},
        }

    @staticmethod
    def _normalize_vector_64(raw_vec: Sequence[Any]) -> List[float]:
        """Coerce a vector to 64 L2-normalized floats for `CpgVectorNode` queries."""
        floats = [float(x) for x in list(raw_vec)[:CPG_VECTOR_DIM]]
        if len(floats) < CPG_VECTOR_DIM:
            floats.extend([0.0] * (CPG_VECTOR_DIM - len(floats)))
        norm = math.sqrt(sum(x * x for x in floats))
        if norm <= 1e-12:
            floats[0] = 1.0
            return floats
        return [round(float(x / norm), 6) for x in floats]

    def _upsert_cpg_vectors_unlocked(self, records: Sequence[Dict[str, Any]]) -> int:
        """Persist `CpgVectorNode` 64-dim embeddings into Kùzu via batched UNWIND."""
        if self.conn is None or not records:
            return 0
        tbl_info = self._ensure_cpg_vector_table_unlocked()
        rows: List[Dict[str, Any]] = []
        for rec in records:
            vid = str(rec.get("vector_id") or "").strip()
            if not vid:
                continue
            emb = self._normalize_vector_64(rec.get("embedding") or [])
            rows.append(
                {
                    "vid": vid,
                    "kind": str(rec.get("node_kind") or "CpgNode"),
                    "sid": str(rec.get("source_id") or vid),
                    "tgt": str(rec.get("target_name") or ""),
                    "fn": str(rec.get("function_name") or ""),
                    "emb": emb,
                    "emb_json": json.dumps(emb),
                    "tags": str(rec.get("defect_tags") or "")[:256],
                }
            )
        if not rows:
            return 0

        has_emb_col = tbl_info.get("schema_mode") != "json"
        if has_emb_col:
            cypher = (
                "UNWIND $rows AS row "
                "MERGE (v:CpgVectorNode {vector_id: row.vid}) "
                "SET v.node_kind = row.kind, v.source_id = row.sid, v.target_name = row.tgt, "
                "v.function_name = row.fn, v.embedding = row.emb, v.embedding_json = row.emb_json, "
                "v.defect_tags = row.tags"
            )
        else:
            cypher = (
                "UNWIND $rows AS row "
                "MERGE (v:CpgVectorNode {vector_id: row.vid}) "
                "SET v.node_kind = row.kind, v.source_id = row.sid, v.target_name = row.tgt, "
                "v.function_name = row.fn, v.embedding_json = row.emb_json, "
                "v.defect_tags = row.tags"
            )
        json_fallback_cypher = (
            "UNWIND $rows AS row "
            "MERGE (v:CpgVectorNode {vector_id: row.vid}) "
            "SET v.node_kind = row.kind, v.source_id = row.sid, v.target_name = row.tgt, "
            "v.function_name = row.fn, v.embedding_json = row.emb_json, "
            "v.defect_tags = row.tags"
        )
        single_cypher = cypher.replace("UNWIND $rows AS row ", "")
        single_json_cypher = json_fallback_cypher.replace("UNWIND $rows AS row ", "")
        written = 0
        for idx in range(0, len(rows), 250):
            chunk = rows[idx : idx + 250]
            try:
                self.conn.execute(cypher, {"rows": chunk})
                written += len(chunk)
            except Exception:
                try:
                    self.conn.execute(json_fallback_cypher, {"rows": chunk})
                    written += len(chunk)
                except Exception:
                    for item in chunk:
                        try:
                            self.conn.execute(single_cypher, {"row": item})
                            written += 1
                        except Exception:
                            try:
                                self.conn.execute(single_json_cypher, {"row": item})
                                written += 1
                            except Exception:
                                continue
        try:
            self.conn.execute("CHECKPOINT;")
        except Exception:
            pass
        return written

    def _list_tables_unlocked(self) -> set[str]:
        return set(_read_kuzu_table_catalog(self.conn))

    def _ensure_cpg_vector_table_unlocked(self) -> Dict[str, Any]:
        """Idempotently create/migrate `CpgVectorNode` even on legacy pre-existing `kuzu_cpg.db` (`PKG-22B`)."""
        if self.conn is None:
            return {"present": False, "schema_mode": "unavailable", "migrated": False}
        tables = self._list_tables_unlocked()
        if "CpgVectorNode" in tables:
            col_names: set[str] = set()
            tinfo = None
            try:
                tinfo = self.conn.execute("CALL TABLE_INFO('CpgVectorNode') RETURN *;")
                cols = [str(c).lower() for c in tinfo.get_column_names()] if hasattr(tinfo, "get_column_names") else []
                cidx = cols.index("name") if "name" in cols else 1
                while tinfo.has_next():
                    r = tinfo.get_next()
                    if len(r) > cidx:
                        col_names.add(str(r[cidx]).lower())
            except Exception:
                pass
            finally:
                if tinfo is not None and hasattr(tinfo, "close"):
                    try:
                        tinfo.close()
                    except Exception:
                        pass
            mode = "float64" if "embedding" in col_names else "json"
            return {"present": True, "schema_mode": mode, "migrated": False}

        if self.read_only:
            return {"present": False, "schema_mode": "read_only_missing", "migrated": False}

        ddl_candidates = (
            (
                "float64",
                """CREATE NODE TABLE IF NOT EXISTS CpgVectorNode (
                    vector_id STRING,
                    node_kind STRING,
                    source_id STRING,
                    target_name STRING,
                    function_name STRING,
                    embedding FLOAT[64],
                    embedding_json STRING,
                    defect_tags STRING,
                    PRIMARY KEY (vector_id)
                )""",
            ),
            (
                "double_list",
                """CREATE NODE TABLE IF NOT EXISTS CpgVectorNode (
                    vector_id STRING,
                    node_kind STRING,
                    source_id STRING,
                    target_name STRING,
                    function_name STRING,
                    embedding DOUBLE[],
                    embedding_json STRING,
                    defect_tags STRING,
                    PRIMARY KEY (vector_id)
                )""",
            ),
            (
                "json",
                """CREATE NODE TABLE IF NOT EXISTS CpgVectorNode (
                    vector_id STRING,
                    node_kind STRING,
                    source_id STRING,
                    target_name STRING,
                    function_name STRING,
                    embedding_json STRING,
                    defect_tags STRING,
                    PRIMARY KEY (vector_id)
                )""",
            ),
        )
        last_err: Optional[str] = None
        for schema_mode, ddl in ddl_candidates:
            try:
                result = self.conn.execute(ddl)
                if result is not None and hasattr(result, "close"):
                    result.close()
                try:
                    checkpoint = self.conn.execute("CHECKPOINT;")
                    if checkpoint is not None and hasattr(checkpoint, "close"):
                        checkpoint.close()
                except Exception:
                    pass
                return {"present": True, "schema_mode": schema_mode, "migrated": True}
            except Exception as exc:
                last_err = str(exc)
                if "already exists" in last_err.lower():
                    return {"present": True, "schema_mode": schema_mode, "migrated": False}
        return {"present": False, "schema_mode": "error", "migrated": False, "error": last_err}

    def ensure_cpg_vector_table(self) -> Dict[str, Any]:
        """Public lock-safe migration hook ensuring `CpgVectorNode` exists on existing DBs (`PKG-22B`)."""
        if self.conn is None:
            return {"present": False, "schema_mode": "unavailable", "migrated": False}
        if self.read_only:
            return self._ensure_cpg_vector_table_unlocked()
        with acquire_edge_writer_lock(self.lock_path):
            return self._ensure_cpg_vector_table_unlocked()

    def record_store_provenance(
        self,
        host_id: str,
        store_id: str,
        revision: str,
        checkpoint: int,
        digest: str,
        *,
        role: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persist explicit provenance record into `StoreProvenanceNode` (`PKG-22B`)."""
        rec = build_store_provenance_record(
            host_id=host_id,
            store_id=store_id,
            revision=revision,
            checkpoint=checkpoint,
            digest=digest,
            role=role,
        )
        if self.conn is None or self.read_only:
            return rec
        with acquire_edge_writer_lock(self.lock_path):
            try:
                self.conn.execute(
                    """CREATE NODE TABLE IF NOT EXISTS StoreProvenanceNode (
                        store_key STRING,
                        host_id STRING,
                        store_id STRING,
                        role STRING,
                        revision STRING,
                        checkpoint INT64,
                        digest STRING,
                        updated_at STRING,
                        PRIMARY KEY (store_key)
                    )"""
                )
            except Exception:
                pass
            ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            self.conn.execute(
                "MERGE (p:StoreProvenanceNode {store_key: $k}) "
                "SET p.host_id = $h, p.store_id = $s, p.role = $r, p.revision = $rev, "
                "p.checkpoint = $cp, p.digest = $dig, p.updated_at = $ts",
                {
                    "k": rec["store_key"],
                    "h": rec["host_id"],
                    "s": rec["store_id"],
                    "r": rec["role"],
                    "rev": rec["revision"],
                    "cp": int(rec["checkpoint"]),
                    "dig": rec["digest"],
                    "ts": ts,
                },
            )
            try:
                self.conn.execute("CHECKPOINT;")
            except Exception:
                pass
            rec["updated_at"] = ts
        return rec

    def read_store_provenance(self, host_id: str, store_id: str) -> Optional[Dict[str, Any]]:
        """Read persisted `StoreProvenanceNode` for readback validation (`PKG-22B`)."""
        if self.conn is None:
            return None
        store_key = f"{str(host_id or '').strip()}/{str(store_id or '').strip()}"
        try:
            rows, _ = self.query(
                "MATCH (p:StoreProvenanceNode {store_key: $k}) "
                "RETURN p.host_id, p.store_id, p.role, p.revision, p.checkpoint, p.digest, p.updated_at;",
                {"k": store_key},
            )
            if not rows:
                return None
            r = rows[0]
            return {
                "host_id": str(r[0] or ""),
                "store_id": str(r[1] or ""),
                "store_key": store_key,
                "role": str(r[2] or ""),
                "revision": str(r[3] or ""),
                "checkpoint": int(r[4] or 0),
                "digest": str(r[5] or ""),
                "updated_at": str(r[6] or ""),
            }
        except Exception:
            return None

    def upsert_cpg_vectors(self, records: Sequence[Dict[str, Any]]) -> int:
        """Public lock-safe batch upsert for `CpgVectorNode` 64-dim Move feature vectors (`PKG-20B`)."""
        if self.conn is None or not records:
            return 0
        if self.read_only:
            raise RuntimeError("Cannot upsert CpgVectorNode on read_only KuzuCpgEngine")
        with acquire_edge_writer_lock(self.lock_path):
            return self._upsert_cpg_vectors_unlocked(records)

    def _sync_cpg_vectors_from_graph_unlocked(self) -> int:
        """Generate and store 64-dim feature vectors for existing `CpgNode`, `FunctionNode`, and `DomainPatternNode` rows."""
        if self.conn is None or self.read_only:
            return 0
        self._ensure_cpg_vector_table_unlocked()
        records: List[Dict[str, Any]] = []

        # 1. DomainPatternNode (Cetus / NAVI / Suilend / DeepBook defect patterns)
        try:
            rows, _ = self.query(
                "MATCH (dp:DomainPatternNode) "
                "RETURN dp.pattern_id, dp.entry_protocol, dp.module_name, dp.function_name, "
                "dp.move_defect_class, dp.category, dp.title, dp.formal_invariant;"
            )
            for row in rows:
                pid, proto, mod, fn, dcls, cat, title, inv = (str(x or "") for x in row[:8])
                tags = ",".join(x for x in (dcls, cat, proto) if x)
                records.append(
                    {
                        "vector_id": f"DomainPatternNode::{pid}",
                        "node_kind": "DomainPatternNode",
                        "source_id": pid,
                        "target_name": proto,
                        "function_name": fn or mod,
                        "defect_tags": tags,
                        "embedding": compute_move_cpg_feature_vector(
                            function_name=fn,
                            module_id=mod,
                            target_name=proto,
                            code_text=f"{title} {inv}",
                            defect_tags=tags,
                        ),
                    }
                )
        except Exception:
            pass

        # 2. FunctionNode
        try:
            rows, _ = self.query(
                "MATCH (fn:FunctionNode) "
                "RETURN fn.id, fn.package_id, fn.module_name, fn.function_name, fn.is_entry;"
            )
            for row in rows:
                fid, pkg, mod, fn_name, is_entry = row[:5]
                records.append(
                    {
                        "vector_id": f"FunctionNode::{fid}",
                        "node_kind": "FunctionNode",
                        "source_id": str(fid),
                        "target_name": str(pkg or ""),
                        "function_name": str(fn_name or ""),
                        "defect_tags": "entry" if is_entry else "internal",
                        "embedding": compute_move_cpg_feature_vector(
                            function_name=str(fn_name or ""),
                            module_id=str(mod or ""),
                            target_name=str(pkg or ""),
                            is_entry=bool(is_entry),
                        ),
                    }
                )
        except Exception:
            pass

        # 3. CpgNode
        try:
            rows, _ = self.query(
                "MATCH (c:CpgNode) "
                "RETURN c.node_id, c.protocol_name, c.module_id, c.function_name, c.node_type, c.is_entry;"
            )
            for row in rows:
                nid, proto, mod, fn_name, ntype, is_entry = row[:6]
                records.append(
                    {
                        "vector_id": f"CpgNode::{nid}",
                        "node_kind": "CpgNode",
                        "source_id": str(nid),
                        "target_name": str(proto or ""),
                        "function_name": str(fn_name or ""),
                        "defect_tags": str(ntype or ""),
                        "embedding": compute_move_cpg_feature_vector(
                            function_name=str(fn_name or ""),
                            module_id=str(mod or ""),
                            target_name=str(proto or ""),
                            defect_tags=str(ntype or ""),
                            is_entry=bool(is_entry),
                        ),
                    }
                )
        except Exception:
            pass

        return self._upsert_cpg_vectors_unlocked(records)

    def sync_cpg_vectors_from_graph(self) -> int:
        """Lock-safe synchronization of `CpgVectorNode` from `CpgNode`, `FunctionNode`, and `DomainPatternNode`."""
        if self.conn is None:
            return 0
        if self.read_only:
            raise RuntimeError("Cannot sync CpgVectorNode on read_only KuzuCpgEngine")
        with acquire_edge_writer_lock(self.lock_path):
            return self._sync_cpg_vectors_from_graph_unlocked()

    def query_similar_cpg_functions(
        self,
        query_vec: Sequence[float],
        top_k: int = 10,
        node_kinds: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Query `CpgVectorNode` via Kùzu cosine similarity (`array_cosine_similarity`) with Python fallback (`PKG-20B`)."""
        if self.conn is None:
            return []
        q_norm = self._normalize_vector_64(query_vec)
        k_lim = max(1, int(top_k))
        allowed_kinds = [str(k) for k in node_kinds if str(k).strip()] if node_kinds else []

        # Primary path: native Kùzu array_cosine_similarity on FLOAT[64]
        try:
            where_clause = "WHERE v.node_kind IN $kinds " if allowed_kinds else ""
            cypher = (
                "MATCH (v:CpgVectorNode) "
                f"{where_clause}"
                "RETURN v.vector_id, v.node_kind, v.source_id, v.target_name, v.function_name, "
                "v.defect_tags, array_cosine_similarity(v.embedding, $q) AS similarity "
                "ORDER BY similarity DESC LIMIT $k;"
            )
            params: Dict[str, Any] = {"q": q_norm, "k": k_lim}
            if allowed_kinds:
                params["kinds"] = allowed_kinds
            rows, _ = self.query(cypher, params)
            hits: List[Dict[str, Any]] = []
            for row in rows:
                if len(row) < 7:
                    continue
                sim_val = row[6]
                sim = float(sim_val) if sim_val is not None and not math.isnan(float(sim_val)) else 0.0
                hits.append(
                    {
                        "vector_id": str(row[0] or ""),
                        "node_kind": str(row[1] or ""),
                        "source_id": str(row[2] or ""),
                        "target_name": str(row[3] or ""),
                        "function_name": str(row[4] or ""),
                        "defect_tags": str(row[5] or ""),
                        "similarity": round(sim, 6),
                    }
                )
            if hits:
                return hits
        except Exception:
            pass

        # Fallback: compute cosine similarity in Python from stored FLOAT[64] or embedding_json
        try:
            rows, _ = self.query(
                "MATCH (v:CpgVectorNode) "
                "RETURN v.vector_id, v.node_kind, v.source_id, v.target_name, v.function_name, "
                "v.defect_tags, v.embedding, v.embedding_json;"
            )
        except Exception:
            return []

        scored: List[Dict[str, Any]] = []
        for row in rows:
            if len(row) < 7:
                continue
            nkind = str(row[1] or "")
            if allowed_kinds and nkind not in allowed_kinds:
                continue
            raw_emb = row[6]
            if not raw_emb and len(row) >= 8 and row[7]:
                try:
                    raw_emb = json.loads(str(row[7]))
                except Exception:
                    raw_emb = None
            if not isinstance(raw_emb, (list, tuple)) or not raw_emb:
                continue
            cand = self._normalize_vector_64(raw_emb)
            dot = sum(a * b for a, b in zip(q_norm, cand))
            scored.append(
                {
                    "vector_id": str(row[0] or ""),
                    "node_kind": nkind,
                    "source_id": str(row[2] or ""),
                    "target_name": str(row[3] or ""),
                    "function_name": str(row[4] or ""),
                    "defect_tags": str(row[5] or ""),
                    "similarity": round(float(dot), 6),
                }
            )
        scored.sort(key=lambda item: item["similarity"], reverse=True)
        return scored[:k_lim]

    def populate_ast_cfg_cpg_from_sources(
        self,
        package_dirs: Any,
        movy_analysis_json: Any = None,
        treetrace_json: Any = None,
    ) -> Dict[str, Any]:
        """Deterministically parse Move/Revela sources, Movy analysis outputs, and TreeTracer snapshots
        into real AST/CFG/CPG nodes (`CpgNode`, `AstNode`, `CfgBlock`, `TaintFlow`) and relations
        (`AST_CHILD`, `CFG_NEXT`, `DATA_DEP`, `CALLS_CPG`, `TAINT_REACHES`) in `kuzu_cpg.db` (`F-07`).
        """
        if self.conn is None:
            return {"error": "kuzu not connected", "rel_edges_written": 0, "taint_flows": []}
        if self.read_only:
            raise RuntimeError("Cannot populate CPG on read_only KuzuCpgEngine")

        with acquire_edge_writer_lock(self.lock_path):
            return self._populate_ast_cfg_cpg_from_sources_unlocked(
                package_dirs=package_dirs,
                movy_analysis_json=movy_analysis_json,
                treetrace_json=treetrace_json,
            )

    def _populate_ast_cfg_cpg_from_sources_unlocked(
        self,
        package_dirs: Any,
        movy_analysis_json: Any = None,
        treetrace_json: Any = None,
    ) -> Dict[str, Any]:
        self.init_cpg_schema()

        expand_sys = (
            os.environ.get("SHADOW_CPG_EXPAND_SYSTEM_PACKAGES", "").strip() == "1"
            or len(_raw_pkg_items(package_dirs)) >= 10
        )
        move_files = _discover_move_files_for_cpg(package_dirs, expand_system=expand_sys)
        aux_inputs = _discover_cpg_auxiliary_inputs(package_dirs)
        digest_info = self._build_cpg_ingestion_digest_unlocked(
            package_dirs=package_dirs,
            move_files=move_files,
            aux_inputs=aux_inputs,
            movy_analysis_json=movy_analysis_json,
            treetrace_json=treetrace_json,
            expand_system=expand_sys,
        )
        self._ensure_cpg_ingestion_state_table_unlocked()
        previous_state = self._read_cpg_ingestion_state_unlocked()
        if previous_state and previous_state.get("source_digest") == digest_info["source_digest"]:
            persisted_nodes = {}
            for tbl in ("CpgNode", "AstNode", "CfgBlock", "TaintFlow", "CpgVectorNode"):
                rows, _ = self.query(f"MATCH (n:{tbl}) RETURN count(n)")
                persisted_nodes[tbl] = int(rows[0][0]) if rows else 0
            persisted_rels = {}
            for rel_tbl in ("AST_CHILD", "CFG_NEXT", "DATA_DEP", "CALLS_CPG", "TAINT_REACHES"):
                rows, _ = self.query(f"MATCH ()-[r:{rel_tbl}]->() RETURN count(r)")
                persisted_rels[rel_tbl] = int(rows[0][0]) if rows else 0
            return {
                "status": "OK",
                "parser_backend": "unchanged_digest_skip",
                "files_parsed": len(move_files),
                "cpg_nodes": persisted_nodes.get("CpgNode", 0),
                "ast_nodes": persisted_nodes.get("AstNode", 0),
                "cfg_blocks": persisted_nodes.get("CfgBlock", 0),
                "taint_flow_count": persisted_nodes.get("TaintFlow", 0),
                "taint_flows": [],
                "cpg_vectors": 0,
                "ast_child_edges": persisted_rels.get("AST_CHILD", 0),
                "cfg_next_edges": persisted_rels.get("CFG_NEXT", 0),
                "data_dep_edges": persisted_rels.get("DATA_DEP", 0),
                "calls_cpg_edges": persisted_rels.get("CALLS_CPG", 0),
                "acquires_edges": 0,
                "taint_reaches_edges": persisted_rels.get("TAINT_REACHES", 0),
                "rel_edges_written": sum(persisted_rels.values()),
                "persisted_node_counts": persisted_nodes,
                "persisted_rel_counts": persisted_rels,
                "persisted_rel_edges_total": sum(persisted_rels.values()),
                "structural_nodes_written": {},
                "movy_analysis_items": 0,
                "treetrace_items": 0,
                "ingestion_state": {
                    "status": "unchanged_skip",
                    "write_operations_skipped": True,
                    "source_digest": digest_info["source_digest"],
                    "files_digest": digest_info["files_digest"],
                    "aux_digest": digest_info["aux_digest"],
                    "files_count": digest_info["files_count"],
                    "aux_count": digest_info["aux_count"],
                    "previous_updated_at": previous_state.get("updated_at", ""),
                },
            }
        parsed = _extract_ast_cfg_cpg_bundle(
            move_files=move_files,
            movy_analysis_json=movy_analysis_json,
            treetrace_json=treetrace_json,
        )
        _ingest_auxiliary_cpg_artifacts(parsed, aux_inputs)

        def _exec_batched(cypher: str, rows: List[Dict[str, Any]], chunk_size: int = 400) -> int:
            written = 0
            if not rows:
                return 0
            for start in range(0, len(rows), chunk_size):
                chunk = rows[start : start + chunk_size]
                try:
                    self.conn.execute(cypher, {"rows": chunk})
                    written += len(chunk)
                except Exception:
                    single_cypher = cypher.replace("UNWIND $rows AS row ", "")
                    for item in chunk:
                        try:
                            self.conn.execute(single_cypher, {"row": item})
                            written += 1
                        except Exception:
                            continue
            return written

        # Upsert all CpgNode, AstNode, CfgBlock, TaintFlow nodes idempotently via UNWIND batches (`F-49`)
        cpg_nodes = parsed["cpg_nodes"]
        ast_nodes = parsed["ast_nodes"]
        cfg_blocks = parsed["cfg_blocks"]
        taint_flows = parsed["taint_flows"]

        _exec_batched(
            "UNWIND $rows AS row "
            "MERGE (n:CpgNode {node_id: row.nid}) "
            "SET n.protocol_name = row.proto, n.module_id = row.mod, "
            "n.function_name = row.fn, n.node_type = row.ntype, n.is_entry = row.entry",
            [
                {
                    "nid": node["node_id"],
                    "proto": node["protocol_name"],
                    "mod": node["module_id"],
                    "fn": node["function_name"],
                    "ntype": node["node_type"],
                    "entry": bool(node["is_entry"]),
                }
                for node in cpg_nodes.values()
            ],
        )

        _exec_batched(
            "UNWIND $rows AS row "
            "MERGE (a:AstNode {node_id: row.nid}) "
            "SET a.cpg_node_id = row.cpg, a.module_id = row.mod, "
            "a.function_name = row.fn, a.ast_kind = row.kind, "
            "a.code_text = row.code, a.line_number = row.line",
            [
                {
                    "nid": anode["node_id"],
                    "cpg": anode["cpg_node_id"],
                    "mod": anode["module_id"],
                    "fn": anode["function_name"],
                    "kind": anode["ast_kind"],
                    "code": anode["code_text"][:512],
                    "line": int(anode["line_number"]),
                }
                for anode in ast_nodes.values()
            ],
        )

        _exec_batched(
            "UNWIND $rows AS row "
            "MERGE (b:CfgBlock {block_id: row.bid}) "
            "SET b.cpg_node_id = row.cpg, b.module_id = row.mod, "
            "b.function_name = row.fn, b.block_kind = row.kind, "
            "b.condition_expr = row.cond, b.block_index = row.idx",
            [
                {
                    "bid": blk["block_id"],
                    "cpg": blk["cpg_node_id"],
                    "mod": blk["module_id"],
                    "fn": blk["function_name"],
                    "kind": blk["block_kind"],
                    "cond": blk["condition_expr"][:256],
                    "idx": int(blk["block_index"]),
                }
                for blk in cfg_blocks.values()
            ],
        )

        _exec_batched(
            "UNWIND $rows AS row "
            "MERGE (t:TaintFlow {flow_id: row.fid}) "
            "SET t.defect_class = row.cls, t.severity = row.sev",
            [
                {
                    "fid": tf["flow_id"],
                    "cls": tf["defect_class"],
                    "sev": tf["severity"],
                }
                for tf in taint_flows.values()
            ],
        )
        try:
            self.conn.execute("CHECKPOINT;")
        except Exception:
            pass

        # Populate structural ProtocolNode, ContractNode, FunctionNode, StructNode in kuzu_cpg.db
        proto_rows: Dict[str, Dict[str, Any]] = {}
        contract_rows: Dict[str, Dict[str, Any]] = {}
        fn_rows: Dict[str, Dict[str, Any]] = {}
        struct_rows: Dict[str, Dict[str, Any]] = {}
        for node in cpg_nodes.values():
            proto = str(node.get("protocol_name") or "unknown").strip() or "unknown"
            mod_id = str(node.get("module_id") or "unknown").strip() or "unknown"
            fn_name = str(node.get("function_name") or "").strip()
            ntype = str(node.get("node_type") or "")
            pkg_id = mod_id.split("::")[0] if "::" in mod_id else proto
            mod_leaf = mod_id.split("::")[-1] if "::" in mod_id else mod_id
            proto_rows.setdefault(
                proto,
                {"id": proto, "name": proto, "addr": pkg_id, "tier": "canonical", "cross": False},
            )
            contract_rows.setdefault(
                mod_id,
                {"id": mod_id, "pkg": pkg_id, "mod": mod_leaf, "path": mod_id},
            )
            if ntype == "struct" and fn_name:
                struct_rows.setdefault(
                    f"{mod_id}::{fn_name}",
                    {"id": f"{mod_id}::{fn_name}", "pkg": pkg_id, "mod": mod_leaf, "sname": fn_name, "fields": "{}"},
                )
            elif fn_name and not fn_name.startswith("__"):
                fn_rows.setdefault(
                    f"{mod_id}::{fn_name}",
                    {
                        "id": f"{mod_id}::{fn_name}",
                        "pkg": pkg_id,
                        "mod": mod_leaf,
                        "fn": fn_name,
                        "entry": bool(node.get("is_entry")),
                        "vis": "public entry" if node.get("is_entry") else "public",
                    },
                )
        for anode in ast_nodes.values():
            if "struct" in str(anode.get("ast_kind") or "").lower():
                mod_id = str(anode.get("module_id") or "unknown").strip() or "unknown"
                pkg_id = mod_id.split("::")[0] if "::" in mod_id else mod_id
                mod_leaf = mod_id.split("::")[-1] if "::" in mod_id else mod_id
                code_txt = str(anode.get("code_text") or "")
                m_st = re.search(r"\bstruct\s+([A-Za-z_][A-Za-z0-9_]*)", code_txt)
                if m_st:
                    sname = m_st.group(1)
                    struct_rows.setdefault(
                        f"{mod_id}::{sname}",
                        {"id": f"{mod_id}::{sname}", "pkg": pkg_id, "mod": mod_leaf, "sname": sname, "fields": "{}"},
                    )

        structural_written = {
            "ProtocolNode": _exec_batched(
                "UNWIND $rows AS row MERGE (p:ProtocolNode {id: row.id}) "
                "SET p.name = row.name, p.package_address = row.addr, p.tvl_tier = row.tier, p.is_cross_protocol = row.cross",
                list(proto_rows.values()),
            ),
            "ContractNode": _exec_batched(
                "UNWIND $rows AS row MERGE (c:ContractNode {id: row.id}) "
                "SET c.package_id = row.pkg, c.module_name = row.mod, c.file_path = row.path",
                list(contract_rows.values()),
            ),
            "FunctionNode": _exec_batched(
                "UNWIND $rows AS row MERGE (f:FunctionNode {id: row.id}) "
                "SET f.package_id = row.pkg, f.module_name = row.mod, f.function_name = row.fn, f.is_entry = row.entry, f.visibility = row.vis",
                list(fn_rows.values()),
            ),
            "StructNode": _exec_batched(
                "UNWIND $rows AS row MERGE (s:StructNode {id: row.id}) "
                "SET s.package_id = row.pkg, s.module_name = row.mod, s.struct_name = row.sname, s.fields = row.fields",
                list(struct_rows.values()),
            ),
        }

        # Upsert all relation edges idempotently (CALLS_CPG and TAINT_REACHES guaranteed non-starved)
        calls_cpg_written = _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (c1:CpgNode {node_id: row.src}), (c2:CpgNode {node_id: row.dst}) "
            "MERGE (c1)-[r:CALLS_CPG {call_site: row.site, call_kind: row.ck}]->(c2)",
            [
                {
                    "src": edge["src"],
                    "dst": edge["dst"],
                    "site": edge["call_site"],
                    "ck": edge["call_kind"],
                }
                for edge in parsed["calls_cpg_edges"]
            ],
        )
        _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (c1:CpgNode {node_id: row.src}), (c2:CpgNode {node_id: row.dst}) "
            "MERGE (c1)-[r:CPG_CALLS {variable_name: row.site}]->(c2)",
            [
                {"src": edge["src"], "dst": edge["dst"], "site": edge["call_site"]}
                for edge in parsed["calls_cpg_edges"]
            ],
        )

        taint_reaches_written = _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (src:CpgNode {node_id: row.src}), (tf:TaintFlow {flow_id: row.fid}) "
            "MERGE (src)-[r:TAINT_REACHES {sink_node_id: row.sink, taint_kind: row.tk}]->(tf)",
            [
                {
                    "src": edge["src"],
                    "fid": edge["flow_id"],
                    "sink": edge["sink_node_id"],
                    "tk": edge["taint_kind"],
                }
                for edge in parsed["taint_reaches_edges"]
            ],
        )
        _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (src:CpgNode {node_id: row.src}), (tf:TaintFlow {flow_id: row.fid}) "
            "MERGE (src)-[:TAINT_SOURCE_OF]->(tf)",
            [
                {"src": edge["src"], "fid": edge["flow_id"]}
                for edge in parsed["taint_reaches_edges"]
            ],
        )
        _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (tf:TaintFlow {flow_id: row.fid}), (snk:CpgNode {node_id: row.sink}) "
            "MERGE (tf)-[:TAINT_SINKS_INTO]->(snk)",
            [
                {"fid": edge["flow_id"], "sink": edge["sink_node_id"]}
                for edge in parsed["taint_reaches_edges"]
                if edge["sink_node_id"] in cpg_nodes
            ],
        )

        acquires_written = _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (c1:CpgNode {node_id: row.src}), (c2:CpgNode {node_id: row.dst}) "
            "MERGE (c1)-[:CPG_ACQUIRES]->(c2)",
            [{"src": edge["src"], "dst": edge["dst"]} for edge in parsed["acquires_edges"]],
        )

        ast_child_written = _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (p:AstNode {node_id: row.src}), (c:AstNode {node_id: row.dst}) "
            "MERGE (p)-[r:AST_CHILD {child_role: row.role, child_index: row.idx}]->(c)",
            [
                {
                    "src": edge["src"],
                    "dst": edge["dst"],
                    "role": edge["child_role"],
                    "idx": int(edge["child_index"]),
                }
                for edge in parsed["ast_child_edges"]
            ],
        )

        cfg_next_written = _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (b1:CfgBlock {block_id: row.src}), (b2:CfgBlock {block_id: row.dst}) "
            "MERGE (b1)-[r:CFG_NEXT {branch_kind: row.bk}]->(b2) "
            "SET r.guard_expr = row.guard",
            [
                {
                    "src": edge["src"],
                    "dst": edge["dst"],
                    "bk": edge["branch_kind"],
                    "guard": edge["guard_expr"][:256],
                }
                for edge in parsed["cfg_next_edges"]
            ],
        )

        data_dep_written = _exec_batched(
            "UNWIND $rows AS row "
            "MATCH (a1:AstNode {node_id: row.src}), (a2:AstNode {node_id: row.dst}) "
            "MERGE (a1)-[r:DATA_DEP {var_name: row.var, dep_kind: row.dk}]->(a2)",
            [
                {
                    "src": edge["src"],
                    "dst": edge["dst"],
                    "var": edge["var_name"],
                    "dk": edge["dep_kind"],
                }
                for edge in parsed["data_dep_edges"]
            ],
        )

        rel_edges_written = (
            ast_child_written
            + cfg_next_written
            + data_dep_written
            + calls_cpg_written
            + taint_reaches_written
        )

        # Populate deterministic 64-dim AST/CFG/CPG/defect feature vectors in CpgVectorNode (`PKG-20B`)
        ast_code_by_cpg: Dict[str, List[str]] = {}
        for anode in ast_nodes.values():
            cid = str(anode.get("cpg_node_id") or "")
            if cid:
                ast_code_by_cpg.setdefault(cid, []).append(str(anode.get("code_text") or ""))
        cfg_count_by_cpg: Dict[str, int] = {}
        for blk in cfg_blocks.values():
            cid = str(blk.get("cpg_node_id") or "")
            if cid:
                cfg_count_by_cpg[cid] = cfg_count_by_cpg.get(cid, 0) + 1
        calls_count_by_cpg: Dict[str, int] = {}
        for edge in parsed["calls_cpg_edges"]:
            src = str(edge.get("src") or "")
            if src:
                calls_count_by_cpg[src] = calls_count_by_cpg.get(src, 0) + 1
        taint_tags_by_cpg: Dict[str, List[str]] = {}
        for edge in parsed["taint_reaches_edges"]:
            src = str(edge.get("src") or "")
            snk = str(edge.get("sink_node_id") or "")
            tk = str(edge.get("taint_kind") or "")
            if src:
                taint_tags_by_cpg.setdefault(src, []).append(tk)
            if snk:
                taint_tags_by_cpg.setdefault(snk, []).append(tk)
        shared_writes_by_cpg: Dict[str, int] = {}
        for edge in parsed["acquires_edges"]:
            src = str(edge.get("src") or "")
            if src:
                shared_writes_by_cpg[src] = shared_writes_by_cpg.get(src, 0) + 1

        cpg_vector_records: List[Dict[str, Any]] = []
        for nid, node in cpg_nodes.items():
            code_joined = " ".join(ast_code_by_cpg.get(nid, []))[:2048]
            taint_list = taint_tags_by_cpg.get(nid, [])
            tags = ",".join(
                sorted({str(node.get("node_type") or ""), *[t for t in taint_list if t]})
            )
            cpg_vector_records.append(
                {
                    "vector_id": f"CpgNode::{nid}",
                    "node_kind": "CpgNode",
                    "source_id": nid,
                    "target_name": str(node.get("protocol_name") or ""),
                    "function_name": str(node.get("function_name") or ""),
                    "defect_tags": tags,
                    "embedding": compute_move_cpg_feature_vector(
                        function_name=str(node.get("function_name") or ""),
                        module_id=str(node.get("module_id") or ""),
                        target_name=str(node.get("protocol_name") or ""),
                        code_text=code_joined,
                        defect_tags=tags,
                        opcodes_count=len(ast_code_by_cpg.get(nid, [])),
                        taint_count=len(taint_list),
                        call_count=calls_count_by_cpg.get(nid, 0),
                        cfg_blocks_count=cfg_count_by_cpg.get(nid, 0),
                        shared_writes_count=shared_writes_by_cpg.get(nid, 0),
                        is_entry=bool(node.get("is_entry")),
                        takes_cap=_move_signature_type_flags(code_joined)[2],
                    ),
                }
            )
        cpg_vectors_written = self._upsert_cpg_vectors_unlocked(cpg_vector_records)
        self._write_cpg_ingestion_state_unlocked(digest_info)

        # Query authoritative persisted totals in kuzu_cpg.db
        persisted_nodes = {}
        for tbl in ("CpgNode", "AstNode", "CfgBlock", "TaintFlow", "CpgVectorNode"):
            rows, _ = self.query(f"MATCH (n:{tbl}) RETURN count(n)")
            persisted_nodes[tbl] = int(rows[0][0]) if rows else 0

        persisted_rels = {}
        for rel_tbl in ("AST_CHILD", "CFG_NEXT", "DATA_DEP", "CALLS_CPG", "TAINT_REACHES"):
            rows, _ = self.query(f"MATCH ()-[r:{rel_tbl}]->() RETURN count(r)")
            persisted_rels[rel_tbl] = int(rows[0][0]) if rows else 0

        return {
            "status": "OK",
            "parser_backend": parsed["parser_backend"],
            "files_parsed": len(move_files),
            "cpg_nodes": len(cpg_nodes),
            "ast_nodes": len(ast_nodes),
            "cfg_blocks": len(cfg_blocks),
            "taint_flow_count": len(taint_flows),
            "taint_flows": list(taint_flows.values()),
            "cpg_vectors": cpg_vectors_written,
            "ast_child_edges": ast_child_written,
            "cfg_next_edges": cfg_next_written,
            "data_dep_edges": data_dep_written,
            "calls_cpg_edges": calls_cpg_written,
            "acquires_edges": acquires_written,
            "taint_reaches_edges": taint_reaches_written,
            "rel_edges_written": rel_edges_written,
            "persisted_node_counts": persisted_nodes,
            "persisted_rel_counts": persisted_rels,
            "persisted_rel_edges_total": sum(persisted_rels.values()),
            "structural_nodes_written": structural_written,
            "movy_analysis_items": parsed["movy_analysis_items"],
            "treetrace_items": parsed["treetrace_items"],
            "ingestion_state": {
                "status": "updated",
                "source_digest": digest_info["source_digest"],
                "files_digest": digest_info["files_digest"],
                "aux_digest": digest_info["aux_digest"],
                "files_count": digest_info["files_count"],
                "aux_count": digest_info["aux_count"],
                "previous_source_digest": (previous_state or {}).get("source_digest", ""),
            },
        }


def _resolve_default_data_root() -> Optional[Path]:
    """Resolve Azure-first persistent runtime data root without falling back to legacy GCP paths unless absent."""
    env_root = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if env_root:
        p = Path(env_root)
        if p.exists():
            return p
    azure_root = Path("/srv/shadow/prod")
    if azure_root.exists():
        return azure_root
    return None


def _validate_cli_local_path(raw_path: str) -> str:
    """Validate CLI filesystem paths against URI injection and out-of-root escapes (`S8707`/`S5443`)."""
    text = str(raw_path or "").strip()
    if not text or "\x00" in text or "?" in text or text.lower().startswith("file:"):
        raise ValueError(f"Rejected unsafe CLI path: {raw_path!r}")
    raw_candidate = Path(text)
    resolved = (
        raw_candidate.resolve(strict=False)
        if raw_candidate.is_absolute()
        else (Path.cwd() / raw_candidate).resolve(strict=False)
    )
    repo_root = Path(__file__).resolve().parents[1]
    allowed_roots = [
        repo_root,
        Path.cwd().resolve(),
        Path(tempfile.gettempdir()).resolve(),
        Path("/srv/shadow").resolve(strict=False),
        Path("/opt/shadow").resolve(strict=False),
        Path("/mnt/shadow-stage").resolve(strict=False),
        Path("/", "dev", "shm", "shadow_ipc").resolve(strict=False),
    ]
    for env_key in ("SHADOW_DATA_ROOT", "SHADOW_IPC_ROOT", "SHADOW_IPC_DIR"):
        env_val = os.environ.get(env_key, "").strip()
        if env_val:
            allowed_roots.append(Path(env_val).resolve(strict=False))
    if not any(resolved.is_relative_to(root) for root in allowed_roots):
        raise ValueError(f"CLI path outside allowed SHADOW roots rejected: {resolved}")
    return str(resolved)


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="KùzuDB CPG & Dual-Graph CLI Bridge")
    default_db = str(resolve_kuzu_db_targets()["kuzu_db"])
    parser.add_argument("--db-path", default=default_db)
    parser.add_argument("--query", default=None, help="Cypher query to execute")
    parser.add_argument("--export-4-formats", default=None, help="Cypher query to export in 4 formats (rows, pandas, arrow, networkx)")
    parser.add_argument("--ingest-movy-sqlite", default=None, help="Path to SQLite DB containing Movy repo-info tables")
    parser.add_argument("--upsert-finding", default=None, help="JSON payload for upsert_dual_graph_finding")
    parser.add_argument("--multihop-benchmark", action="store_true", help="Run W1..W10 Kùzu vs Neo4j Bolt benchmark")
    parser.add_argument("--neo4j-uri", default=os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687"))
    parser.add_argument("--priority-index", action="store_true", help="Build non-test Production-DeFi/Oracle priority index from 373,740 space")
    parser.add_argument("--top-k", type=int, default=25, help="Top K targets for --priority-index")
    args = parser.parse_args()

    if args.priority_index:
        print(json.dumps(build_production_defi_priority_index(top_k=args.top_k), indent=2))
        return

    safe_db_path = _validate_cli_local_path(args.db_path)
    safe_sqlite_path = _validate_cli_local_path(args.ingest_movy_sqlite) if args.ingest_movy_sqlite else None
    if safe_sqlite_path:
        sqlite_check_file = Path(safe_sqlite_path)
        if not sqlite_check_file.is_file():
            print(json.dumps({"error": f"SQLite not found: {sqlite_check_file}"}))
            sys.exit(1)

    is_ro_cli = bool(args.query or args.export_4_formats or args.multihop_benchmark) and not bool(safe_sqlite_path or args.upsert_finding)
    if is_ro_cli:
        # Strict fail-closed read-only CLI open (NEVER fall back to read_only=False).
        # Retry transiently while a live daemon writer finishes a short transaction on kuzu_db.
        ro_deadline = time.monotonic() + 10.0
        attempt = 0
        while True:
            attempt += 1
            try:
                engine = KuzuCpgEngine(db_path=safe_db_path, reset_existing=False, read_only=True)
                break
            except RuntimeError as exc:
                if "Could not set lock on file" in str(exc) and time.monotonic() < ro_deadline:
                    time.sleep(min(0.25 * attempt, 1.0))
                    continue
                raise
    else:
        engine = KuzuCpgEngine(db_path=safe_db_path, reset_existing=False, read_only=False)
    try:
        if args.multihop_benchmark:
            print(json.dumps(engine.benchmark_multihop_vs_neo4j(neo4j_uri=args.neo4j_uri), indent=2))
            return
        if args.export_4_formats:
            res = engine.export_query_in_4_formats(args.export_4_formats)
            safe_res = {}
            for k, v in res.items():
                if k == "dataframe" and v is not None:
                    safe_res[k] = v.to_dict(orient="records") if hasattr(v, "to_dict") else str(v)
                elif k == "arrow" and v is not None:
                    safe_res[k] = {col: [str(x) for x in v[col].to_pylist()] for col in v.column_names} if hasattr(v, "column_names") else str(v)
                elif k == "networkx" and v is not None:
                    safe_res[k] = {"num_nodes": v.number_of_nodes(), "num_edges": v.number_of_edges()} if hasattr(v, "number_of_nodes") else str(v)
                else:
                    safe_res[k] = v
            print(json.dumps(safe_res, indent=2))
        elif safe_sqlite_path:
            sqlite_file = Path(safe_sqlite_path)
            if not sqlite_file.is_file():
                print(json.dumps({"error": f"SQLite not found: {sqlite_file}"}))
                return
            conn = sqlite3.connect(str(sqlite_file), uri=False)
            cur = conn.cursor()
            contracts, functions, calls, structs = [], [], [], []
            try:
                contracts = cur.execute("SELECT id, name, relative_file_path FROM contract").fetchall()
            except Exception:
                pass
            try:
                functions = cur.execute("SELECT id, name, args, relative_file_path, 'public', 1 FROM function").fetchall()
            except Exception:
                pass
            try:
                calls = cur.execute("SELECT lhs_id, rhs_id, description FROM function_call").fetchall()
            except Exception:
                pass
            try:
                structs = cur.execute("SELECT s.id, c.name, s.name, s.generic_params, s.fields FROM move_struct s JOIN contract c ON s.contract_id = c.id").fetchall()
            except Exception:
                pass
            conn.close()
            res = engine.ingest_movy_repo_graph(contracts=contracts, functions=functions, calls=calls, structs=structs)
            print(json.dumps(res, indent=2))
        elif args.upsert_finding:
            payload = json.loads(args.upsert_finding)
            res = engine.upsert_dual_graph_finding(
                finding_id=payload["finding_id"],
                property_id=payload.get("property_id", "PROP-UNKNOWN"),
                protocol_name=payload.get("protocol_name", "Sui_Move"),
                channel=payload.get("channel", "Betrag"),
                delta_accum_net=float(payload.get("delta_accum_net", 0.0)),
                reproducibility_score=float(payload.get("reproducibility_score", 1.0)),
                checkpoint_seq=int(payload.get("checkpoint_seq", 0)),
            )
            print(json.dumps(res))
        elif args.query:
            rows, elapsed_ms = engine.query(args.query)
            print(json.dumps({"rows": rows, "elapsed_ms": round(elapsed_ms, 3)}))
        else:
            print(json.dumps(engine.benchmark_latency()))
    finally:
        engine.close()


KUZU_DB_SCHEMA_ANCHORS: Dict[str, Tuple[str, ...]] = {
    "kuzu_db": ("FunctionNode", "ProtocolNode", "MissionTripletNode", "DualGraphNode", "CpgVectorNode"),
    "kuzu_cpg.db": ("CpgNode", "AstNode", "CfgBlock", "TaintFlow", "VerifiedBounty", "CpgVectorNode"),
    "kuzu_l2_db": ("Function", "SharedObject", "Package", "Oracle"),
}

_CPG_REL_TABLES: Tuple[str, ...] = (
    "AST_CHILD",
    "CFG_NEXT",
    "DATA_DEP",
    "CALLS_CPG",
    "TAINT_REACHES",
    "CPG_CALLS",
    "CPG_ACQUIRES",
    "TAINT_SOURCE_OF",
    "TAINT_SINKS_INTO",
)


def _raw_pkg_items(package_dirs: Any) -> List[Any]:
    if package_dirs is None:
        return []
    return [package_dirs] if isinstance(package_dirs, (str, os.PathLike)) else list(package_dirs)


def _discover_move_files_for_cpg(package_dirs: Any, *, expand_system: bool = False) -> List[Path]:
    """Deterministically discover `*.move` source or Revela-decompiled files from `package_dirs`."""
    raw_items = _raw_pkg_items(package_dirs)
    if expand_system:
        extra_roots: List[Path] = []
        env_extra = os.environ.get("SHADOW_EXTRA_CPG_ROOTS", "").strip()
        if env_extra:
            extra_roots.extend(Path(p.strip()) for p in env_extra.split(os.pathsep) if p.strip())
        home_move = Path.home() / ".move"
        if home_move.is_dir():
            for sub in home_move.glob("*/crates/sui-framework"):
                extra_roots.append(sub)
            for sub in home_move.glob("*/crates/move-stdlib"):
                extra_roots.append(sub)
        for cand in [
            Path("/opt/shadow/current/data/decompiled"),
            Path("/opt/shadow/current/upstream_frameworks"),
            Path("/srv/shadow/ref/upstream_frameworks"),
        ]:
            if cand.is_dir():
                extra_roots.append(cand)
        raw_items = list(raw_items) + extra_roots

    discovered: List[Path] = []
    seen: set[Path] = set()
    skip_dirs = {".git", "build", "dependencies", "target", "node_modules", "__pycache__"}
    for item in raw_items:
        if not item:
            continue
        p = Path(item)
        if not p.exists():
            continue
        if p.is_file():
            if p.suffix.lower() == ".move":
                rp = p.resolve()
                if rp not in seen:
                    seen.add(rp)
                    discovered.append(rp)
            continue
        for root, dirs, files in os.walk(p):
            dirs[:] = sorted(d for d in dirs if d not in skip_dirs and not d.startswith("."))
            for fname in sorted(files):
                if fname.endswith(".move"):
                    fpath = (Path(root) / fname).resolve()
                    if fpath not in seen:
                        seen.add(fpath)
                        discovered.append(fpath)
    discovered.sort(key=lambda x: str(x))
    return discovered


def _discover_cpg_auxiliary_inputs(package_dirs: Any) -> Dict[str, List[Path]]:
    """Discover Move-v7 `.mv.asm`, Movy `.dot` call-graphs, `repo_*.sqlite3`, and `movescanner_ir` JSONs."""
    raw_items = _raw_pkg_items(package_dirs)
    data_root = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if data_root:
        for sub in ("movescanner_ir", "movy_runs"):
            cand = Path(data_root) / sub
            if cand.is_dir():
                raw_items.append(cand)
    ipc_root = os.environ.get("SHADOW_IPC_DIR", "").strip() or os.environ.get("SHADOW_IPC_ROOT", "").strip()
    if ipc_root and Path(ipc_root).is_dir():
        raw_items.append(Path(ipc_root))

    asm_files: List[Path] = []
    dot_files: List[Path] = []
    sqlite_files: List[Path] = []
    ir_files: List[Path] = []
    seen: set[Path] = set()
    skip_dirs = {".git", "build", "target", "node_modules", "__pycache__"}
    for item in raw_items:
        if not item:
            continue
        p = Path(item)
        if not p.exists() or p.is_file():
            continue
        for root, dirs, files in os.walk(p):
            dirs[:] = sorted(d for d in dirs if d not in skip_dirs and not d.startswith("."))
            for fname in sorted(files):
                fpath = (Path(root) / fname).resolve()
                if fpath in seen:
                    continue
                fl = fname.lower()
                if fl.endswith(".mv.asm"):
                    seen.add(fpath)
                    asm_files.append(fpath)
                elif fl.endswith(".dot") and ("call_graph" in fl or "movy" in fl):
                    seen.add(fpath)
                    dot_files.append(fpath)
                elif fl.endswith(".sqlite3") and ("repo" in fl or "movy_repo_info" in fl):
                    seen.add(fpath)
                    sqlite_files.append(fpath)
                elif fl.endswith(".json") and "movescanner_ir" in str(fpath).lower():
                    seen.add(fpath)
                    ir_files.append(fpath)
    return {"asm": asm_files, "dot": dot_files, "sqlite": sqlite_files, "ir": ir_files}


def _ingest_auxiliary_cpg_artifacts(parsed: Dict[str, Any], aux: Dict[str, List[Path]]) -> None:
    """Merge `.mv.asm`, `.dot`, `repo_*.sqlite3`, and `movescanner_ir` into the parsed CPG bundle."""
    cpg_nodes = parsed["cpg_nodes"]
    ast_nodes = parsed["ast_nodes"]
    cfg_blocks = parsed["cfg_blocks"]
    calls_edges = parsed["calls_cpg_edges"]

    def _add_aux_cpg(nid: str, proto: str, mod_id: str, fn_name: str, ntype: str, is_entry: bool = False) -> None:
        cpg_nodes.setdefault(
            nid,
            {
                "node_id": nid,
                "protocol_name": proto,
                "module_id": mod_id,
                "function_name": fn_name,
                "node_type": ntype,
                "is_entry": is_entry,
            },
        )

    for asm_p in aux.get("asm", []):
        try:
            text = asm_p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        proto = asm_p.parent.parent.name if asm_p.parent.name == "disassembled_v7" else asm_p.parent.name
        mod_name = asm_p.stem.replace(".mv", "")
        mod_id = f"{proto}::{mod_name}"
        cur_fn = ""
        for ln_no, line in enumerate(text.splitlines(), start=1):
            s = line.strip()
            m_fn = re.match(r"^(?:public\s+)?(?:entry\s+)?fun\s+([A-Za-z_][A-Za-z0-9_]*)", s)
            if m_fn:
                cur_fn = m_fn.group(1)
                nid = f"cpg::asm::{mod_id}::{cur_fn}"
                _add_aux_cpg(nid, proto, mod_id, cur_fn, "function", "entry " in s)
                ast_id = f"ast::asm::{mod_id}::{cur_fn}::{ln_no}"
                ast_nodes.setdefault(
                    ast_id,
                    {"node_id": ast_id, "cpg_node_id": nid, "module_id": mod_id, "function_name": cur_fn, "ast_kind": "asm_function", "code_text": s[:240], "line_number": ln_no},
                )
            elif re.match(r"^struct\s+([A-Za-z_][A-Za-z0-9_]*)", s):
                sname = s.split()[1].split("<")[0].rstrip("{")
                _add_aux_cpg(f"cpg::asm::{mod_id}::{sname}", proto, mod_id, sname, "struct", False)
            elif cur_fn and ("Call" in s or "BrTrue" in s or "BrFalse" in s):
                bid = f"cfg::asm::{mod_id}::{cur_fn}::{ln_no}"
                cfg_blocks.setdefault(
                    bid,
                    {"block_id": bid, "cpg_node_id": f"cpg::asm::{mod_id}::{cur_fn}", "module_id": mod_id, "function_name": cur_fn, "block_kind": "asm_op", "condition_expr": s[:120], "block_index": ln_no},
                )

    for dot_p in aux.get("dot", []):
        try:
            text = dot_p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        proto = dot_p.stem.replace("movy_call_graph_", "") or "movy_dot"
        for m in re.finditer(r'"([^"]+)"\s*->\s*"([^"]+)"', text):
            src_lbl, dst_lbl = m.group(1).strip(), m.group(2).strip()
            src_id = f"cpg::dot::{proto}::{src_lbl}"
            dst_id = f"cpg::dot::{proto}::{dst_lbl}"
            _add_aux_cpg(src_id, proto, src_lbl.rsplit("::", 1)[0] if "::" in src_lbl else proto, src_lbl.split("::")[-1], "function")
            _add_aux_cpg(dst_id, proto, dst_lbl.rsplit("::", 1)[0] if "::" in dst_lbl else proto, dst_lbl.split("::")[-1], "function")
            calls_edges.append({"src": src_id, "dst": dst_id, "call_site": "dot_edge", "call_kind": "dot_call_graph"})

    for ir_p in aux.get("ir", []):
        try:
            data = json.loads(ir_p.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        proto = ir_p.parent.name
        items = data if isinstance(data, list) else data.get("functions", []) if isinstance(data, dict) else []
        for idx, item in enumerate(items[:500]):
            if not isinstance(item, dict):
                continue
            fn = str(item.get("function") or item.get("name") or f"ir_fn_{idx}")
            mod = str(item.get("module") or proto)
            _add_aux_cpg(f"cpg::ir::{proto}::{mod}::{fn}", proto, f"{proto}::{mod}", fn, "function")

    for sq_p in aux.get("sqlite", []):
        try:
            con = sqlite3.connect(f"file:{sq_p}?mode=ro", uri=True)
            tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for t in tables:
                if "func" in t.lower():
                    cols = [c[1] for c in con.execute(f'PRAGMA table_info("{t}")').fetchall()]
                    if "name" in cols or "function_name" in cols:
                        col = "function_name" if "function_name" in cols else "name"
                        for (fn,) in con.execute(f'SELECT DISTINCT "{col}" FROM "{t}" LIMIT 500').fetchall():
                            if fn:
                                _add_aux_cpg(f"cpg::repo::{sq_p.stem}::{fn}", sq_p.stem, sq_p.stem, str(fn), "function")
            con.close()
        except Exception:
            continue


def _try_init_tree_sitter_move() -> Any:
    """Return a configured `tree_sitter.Parser` for Move if `tree_sitter` + Move grammar are available."""
    try:
        import tree_sitter  # type: ignore
    except ImportError:
        return None

    lang_obj = None
    try:
        import tree_sitter_move  # type: ignore

        for fn_name in ("language", "language_move", "move"):
            fn = getattr(tree_sitter_move, fn_name, None)
            if callable(fn):
                lang_obj = tree_sitter.Language(fn())
                break
    except Exception:
        lang_obj = None

    if lang_obj is None:
        repo_root = Path(__file__).resolve().parents[1]
        lib_candidates = [
            os.environ.get("SHADOW_TREE_SITTER_MOVE_SO", "").strip(),
            os.environ.get("SHADOW_TREE_SITTER_MOVE_LIB", "").strip(),
            "/opt/shadow/shared/grammars/move.so",
            "/opt/tree-sitter-move/move.so",
            "/usr/local/lib/tree-sitter-move.so",
            str(repo_root / "build" / "tree-sitter-move" / "move.so"),
            str(repo_root / "build" / "tree-sitter-move" / "move.dll"),
        ]
        for lib_path in lib_candidates:
            if lib_path and Path(lib_path).is_file():
                try:
                    lang_obj = tree_sitter.Language(lib_path, "move")
                    break
                except TypeError:
                    try:
                        import ctypes

                        cdll = ctypes.cdll.LoadLibrary(lib_path)
                        ts_fn = getattr(cdll, "tree_sitter_move", None)
                        if ts_fn is not None:
                            ts_fn.restype = ctypes.c_void_p
                            ptr = ts_fn()
                            if ptr:
                                try:
                                    lang_obj = tree_sitter.Language(ptr)
                                except TypeError:
                                    py_cap_new = ctypes.pythonapi.PyCapsule_New
                                    py_cap_new.restype = ctypes.py_object
                                    py_cap_new.argtypes = [
                                        ctypes.c_void_p,
                                        ctypes.c_char_p,
                                        ctypes.c_void_p,
                                    ]
                                    cap = py_cap_new(ptr, b"tree_sitter.Language", None)
                                    lang_obj = tree_sitter.Language(cap)
                                break
                    except Exception:
                        continue
                except Exception:
                    continue

    if lang_obj is None:
        return None

    try:
        parser = tree_sitter.Parser()
        if hasattr(parser, "language"):
            parser.language = lang_obj
        else:
            parser.set_language(lang_obj)
        return parser
    except Exception:
        return None


def _find_matching_brace(text: str, open_idx: int) -> int:
    """Find matching `}` for `{` at `open_idx`, skipping Move comments and string literals."""
    n = len(text)
    depth = 0
    i = open_idx
    in_str = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_str:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == "/" and nxt == "/":
            nl = text.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and nxt == "*":
            end_blk = text.find("*/", i + 2)
            i = n if end_blk == -1 else end_blk + 2
            continue
        if ch == '"':
            in_str = True
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return n - 1


def _strip_move_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def _split_top_level_statements(body: str) -> List[Tuple[int, str]]:
    """Split a Move function body into top-level statements/blocks with relative line offsets."""
    stmts: List[Tuple[int, str]] = []
    n = len(body)
    buf: List[str] = []
    depth_brace = 0
    depth_paren = 0
    in_str = False
    stmt_start_line = 0
    cur_line = 0
    i = 0
    while i < n:
        ch = body[i]
        nxt = body[i + 1] if i + 1 < n else ""
        if ch == "\n":
            cur_line += 1
        if not buf and not ch.isspace():
            stmt_start_line = cur_line
        if in_str:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(nxt)
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == "/" and nxt == "/":
            nl = body.find("\n", i + 2)
            if nl == -1:
                break
            cur_line += 1
            i = nl + 1
            continue
        if ch == "/" and nxt == "*":
            end_blk = body.find("*/", i + 2)
            if end_blk == -1:
                break
            cur_line += body[i : end_blk + 2].count("\n")
            i = end_blk + 2
            continue
        if ch == '"':
            in_str = True
            buf.append(ch)
            i += 1
            continue
        if ch == "(":
            depth_paren += 1
        elif ch == ")" and depth_paren > 0:
            depth_paren -= 1
        elif ch == "{":
            depth_brace += 1
        elif ch == "}" and depth_brace > 0:
            depth_brace -= 1
            buf.append(ch)
            if depth_brace == 0 and depth_paren == 0:
                rest = body[i + 1 :].lstrip()
                if rest.startswith("else"):
                    i += 1
                    continue
                s = "".join(buf).strip()
                if s:
                    stmts.append((stmt_start_line, s))
                buf.clear()
            i += 1
            continue
        elif ch == ";" and depth_brace == 0 and depth_paren == 0:
            s = "".join(buf).strip()
            if s:
                stmts.append((stmt_start_line, s))
            buf.clear()
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append((stmt_start_line, tail))
    return stmts


def _classify_move_statement_kind(stmt: str) -> str:
    s = stmt.strip()
    if re.match(r"^if\b", s):
        return "if_statement"
    if re.match(r"^while\b", s):
        return "while_loop"
    if re.match(r"^loop\b", s):
        return "loop_expr"
    if re.match(r"^abort\b", s):
        return "abort_expr"
    if re.match(r"^assert!\s*\(", s):
        return "assert_macro"
    if re.match(r"^let\b", s):
        return "let_binding"
    if re.match(r"^return\b", s):
        return "return_expr"
    if re.search(r"(?<![=!<>])=(?![=])", s):
        return "assign_expr"
    if "(" in s:
        return "call_expr"
    return "expr_stmt"


def _extract_identifiers(expr: str) -> List[str]:
    return re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", expr)


def _infer_protocol_name(path_str: str, module_id: str) -> str:
    low = f"{path_str} {module_id}".lower()
    for token, proto in (
        ("cetus", "Cetus_CLMM"),
        ("navi", "NAVI_Prime"),
        ("suilend", "Suilend"),
        ("scallop", "Scallop"),
        ("deepbook", "DeepBook_v3"),
        ("x_oracle", "x_oracle"),
        ("pyth", "Pyth_Network"),
        ("turbos", "Turbos_Finance"),
        ("bucket", "Bucket_Protocol"),
        ("aftermath", "Aftermath"),
    ):
        if token in low:
            return proto
    return module_id.split("::")[0] if "::" in module_id else "Sui_Move"


def _load_movy_analysis_items(movy_analysis_json: Any) -> List[Dict[str, Any]]:
    if movy_analysis_json is None:
        return []
    raw_items = (
        movy_analysis_json
        if isinstance(movy_analysis_json, (list, tuple))
        else [movy_analysis_json]
    )
    loaded: List[Dict[str, Any]] = []
    for item in raw_items:
        if isinstance(item, dict):
            loaded.append(item)
            continue
        if not isinstance(item, (str, os.PathLike)):
            continue
        p = Path(item)
        if not p.exists():
            continue
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.suffix.lower() in (".json", ".dot", ".sqlite", ".sqlite3", ".db"):
                    loaded.extend(_load_movy_analysis_items(child))
            continue
        suf = p.suffix.lower()
        if suf in (".sqlite", ".sqlite3", ".db"):
            try:
                sq = sqlite3.connect(str(p))
                cur = sq.cursor()
                contracts = []
                functions = []
                calls = []
                structs = []
                try:
                    contracts = [
                        {"id": str(r[0]), "name": str(r[1]), "path": str(r[2] or "")}
                        for r in cur.execute("SELECT id, name, relative_file_path FROM contract").fetchall()
                    ]
                except Exception:
                    pass
                try:
                    functions = [
                        {"id": str(r[0]), "name": str(r[1]), "args": str(r[2] or ""), "path": str(r[3] or "")}
                        for r in cur.execute("SELECT id, name, args, relative_file_path FROM function").fetchall()
                    ]
                except Exception:
                    pass
                try:
                    calls = [
                        {"caller": str(r[0]), "callee": str(r[1]), "call_site": str(r[2] or "movy_sqlite")}
                        for r in cur.execute(
                            "SELECT f1.name, f2.name, fc.description FROM function_call fc "
                            "JOIN function f1 ON fc.lhs_id = f1.id JOIN function f2 ON fc.rhs_id = f2.id"
                        ).fetchall()
                    ]
                except Exception:
                    pass
                try:
                    structs = [
                        {"id": str(r[0]), "contract_name": str(r[1]), "name": str(r[2]), "fields": str(r[3] or "")}
                        for r in cur.execute(
                            "SELECT s.id, c.name, s.name, s.fields FROM move_struct s JOIN contract c ON s.contract_id = c.id"
                        ).fetchall()
                    ]
                except Exception:
                    pass
                sq.close()
                loaded.append({"contracts": contracts, "functions": functions, "calls": calls, "structs": structs})
            except Exception:
                continue
        elif suf == ".dot":
            try:
                dot_txt = p.read_text(encoding="utf-8", errors="ignore")
                node_labels: Dict[str, str] = {}
                dot_label_re = re.compile(r'\blabel[ \t]*=[ \t]*"([^"\r\n]*)"')
                for nid, attrs in re.findall(r'^[ \t]*"?([A-Za-z0-9_]+)"?[ \t]*\[([^\]\r\n]+)\]', dot_txt, flags=re.M):
                    lm = dot_label_re.search(attrs)
                    if lm and lm.group(1):
                        node_labels[nid] = lm.group(1)
                dot_edges = []
                dot_id_chars = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:-")
                for raw_line in dot_txt.splitlines():
                    if "->" not in raw_line:
                        continue
                    line_len = len(raw_line)
                    search_pos = 0
                    while True:
                        arrow_idx = raw_line.find("->", search_pos)
                        if arrow_idx == -1:
                            break
                        search_pos = arrow_idx + 2
                        # Parse source token left of '->' in O(k) without regex backtracking
                        left = arrow_idx - 1
                        while left >= 0 and raw_line[left] in (" ", "\t"):
                            left -= 1
                        if left >= 0 and raw_line[left] == '"':
                            left -= 1
                        src_end = left + 1
                        while left >= 0 and raw_line[left] in dot_id_chars:
                            left -= 1
                        src = raw_line[left + 1 : src_end]
                        if not src:
                            continue
                        # Parse destination token right of '->'
                        right = arrow_idx + 2
                        while right < line_len and raw_line[right] in (" ", "\t"):
                            right += 1
                        if right < line_len and raw_line[right] == '"':
                            right += 1
                        dst_start = right
                        while right < line_len and raw_line[right] in dot_id_chars:
                            right += 1
                        dst = raw_line[dst_start:right]
                        if not dst:
                            continue
                        if right < line_len and raw_line[right] == '"':
                            right += 1
                        while right < line_len and raw_line[right] in (" ", "\t"):
                            right += 1
                        attrs = ""
                        if right < line_len and raw_line[right] == "[":
                            close_b = raw_line.find("]", right + 1)
                            if close_b != -1:
                                attrs = raw_line[right + 1 : close_b]
                        lm = dot_label_re.search(attrs) if attrs else None
                        lbl = lm.group(1) if lm else ""
                        dot_edges.append({
                            "caller": node_labels.get(src, src),
                            "callee": node_labels.get(dst, dst),
                            "call_site": lbl or p.stem,
                        })
                if dot_edges:
                    loaded.append({"calls": dot_edges, "dot_source": str(p)})
            except Exception:
                continue
        else:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    loaded.append(data)
                elif isinstance(data, list):
                    loaded.append({"findings": data})
            except Exception:
                continue
    return loaded


def _load_treetrace_items(treetrace_json: Any) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if treetrace_json is None:
        if os.environ.get("SHADOW_ISOLATED", "").strip().lower() not in ("1", "true", "yes"):
            shm_ipc = Path(os.environ.get("SHADOW_IPC_DIR") or Path("/", "dev", "shm", "shadow_ipc"))
            candidates: List[Path] = []
            if shm_ipc.is_dir() and not shm_ipc.is_symlink():
                candidates.extend(sorted(shm_ipc.glob("treetrace_*.json"))[:16])
                tt_dir = shm_ipc / "tree_traces"
                if tt_dir.is_dir():
                    candidates.extend(sorted(tt_dir.glob("*.json"))[:16])
            for c in candidates:
                try:
                    data = json.loads(c.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        items.append(data)
                    elif isinstance(data, list):
                        items.extend(x for x in data if isinstance(x, dict))
                except Exception:
                    continue
        return items

    raw = treetrace_json if isinstance(treetrace_json, (list, tuple)) else [treetrace_json]
    for entry in raw:
        if isinstance(entry, dict):
            items.append(entry)
        elif isinstance(entry, (str, os.PathLike)):
            p = Path(entry)
            if p.is_file():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        items.append(data)
                    elif isinstance(data, list):
                        items.extend(x for x in data if isinstance(x, dict))
                except Exception:
                    continue
            elif p.is_dir():
                for child in sorted(p.glob("*.json"))[:32]:
                    try:
                        data = json.loads(child.read_text(encoding="utf-8"))
                        if isinstance(data, dict):
                            items.append(data)
                    except Exception:
                        continue
    return items


def _extract_ast_cfg_cpg_bundle(
    move_files: List[Path],
    movy_analysis_json: Any = None,
    treetrace_json: Any = None,
) -> Dict[str, Any]:
    ts_parser = _try_init_tree_sitter_move()
    parser_backend = "tree_sitter_move" if ts_parser is not None else "structural_move_revela_ast_cfg"

    cpg_nodes: Dict[str, Dict[str, Any]] = {}
    ast_nodes: Dict[str, Dict[str, Any]] = {}
    cfg_blocks: Dict[str, Dict[str, Any]] = {}
    taint_flows: Dict[str, Dict[str, Any]] = {}

    ast_child_edges: List[Dict[str, Any]] = []
    cfg_next_edges: List[Dict[str, Any]] = []
    data_dep_edges: List[Dict[str, Any]] = []
    calls_cpg_edges: List[Dict[str, Any]] = []
    acquires_edges: List[Dict[str, Any]] = []
    taint_reaches_edges: List[Dict[str, Any]] = []

    seen_ast_child: set[Tuple[str, str, str, int]] = set()
    seen_cfg_next: set[Tuple[str, str, str]] = set()
    seen_data_dep: set[Tuple[str, str, str, str]] = set()
    seen_calls: set[Tuple[str, str, str, str]] = set()
    seen_acquires: set[Tuple[str, str]] = set()
    seen_taint: set[Tuple[str, str]] = set()

    fn_index_by_short: Dict[str, str] = {}
    fn_index_by_mod_fn: Dict[str, str] = {}
    struct_cpg_by_name: Dict[str, str] = {}
    struct_ast_by_name: Dict[str, str] = {}

    def add_cpg(nid: str, proto: str, mod_id: str, fn_name: str, ntype: str, is_entry: bool) -> str:
        cpg_nodes.setdefault(
            nid,
            {
                "node_id": nid,
                "protocol_name": proto,
                "module_id": mod_id,
                "function_name": fn_name,
                "node_type": ntype,
                "is_entry": bool(is_entry),
            },
        )
        return nid

    def add_ast(nid: str, cpg_id: str, mod_id: str, fn_name: str, kind: str, code: str, line: int) -> str:
        ast_nodes.setdefault(
            nid,
            {
                "node_id": nid,
                "cpg_node_id": cpg_id,
                "module_id": mod_id,
                "function_name": fn_name,
                "ast_kind": kind,
                "code_text": code,
                "line_number": int(line),
            },
        )
        return nid

    def add_ast_child(src: str, dst: str, role: str, idx: int) -> None:
        key = (src, dst, role, int(idx))
        if key not in seen_ast_child:
            seen_ast_child.add(key)
            ast_child_edges.append({"src": src, "dst": dst, "child_role": role, "child_index": int(idx)})

    def add_cfg_block(bid: str, cpg_id: str, mod_id: str, fn_name: str, kind: str, cond: str, idx: int) -> str:
        cfg_blocks.setdefault(
            bid,
            {
                "block_id": bid,
                "cpg_node_id": cpg_id,
                "module_id": mod_id,
                "function_name": fn_name,
                "block_kind": kind,
                "condition_expr": cond,
                "block_index": int(idx),
            },
        )
        return bid

    def add_cfg_next(src: str, dst: str, branch_kind: str, guard_expr: str = "") -> None:
        key = (src, dst, branch_kind)
        if key not in seen_cfg_next:
            seen_cfg_next.add(key)
            cfg_next_edges.append({"src": src, "dst": dst, "branch_kind": branch_kind, "guard_expr": guard_expr})

    def add_data_dep(src: str, dst: str, var_name: str, dep_kind: str) -> None:
        key = (src, dst, var_name, dep_kind)
        if key not in seen_data_dep:
            seen_data_dep.add(key)
            data_dep_edges.append({"src": src, "dst": dst, "var_name": var_name, "dep_kind": dep_kind})

    def add_call(src: str, dst: str, site: str, call_kind: str) -> None:
        key = (src, dst, site, call_kind)
        if key not in seen_calls:
            seen_calls.add(key)
            calls_cpg_edges.append({"src": src, "dst": dst, "call_site": site, "call_kind": call_kind})

    def add_acquires(src: str, dst: str) -> None:
        key = (src, dst)
        if key not in seen_acquires:
            seen_acquires.add(key)
            acquires_edges.append({"src": src, "dst": dst})

    def add_taint(flow_id: str, src_cpg: str, sink_cpg: str, taint_kind: str, defect_class: str, severity: str, source_desc: str, sink_desc: str) -> None:
        taint_flows.setdefault(
            flow_id,
            {
                "flow_id": flow_id,
                "id": flow_id,
                "defect_class": defect_class,
                "severity": severity,
                "source": source_desc,
                "sink": sink_desc,
                "taint_kind": taint_kind,
            },
        )
        key = (src_cpg, flow_id)
        if key not in seen_taint:
            seen_taint.add(key)
            taint_reaches_edges.append({"src": src_cpg, "flow_id": flow_id, "sink_node_id": sink_cpg, "taint_kind": taint_kind})

    pending_calls: List[Tuple[str, str, str, str]] = []
    pending_type_uses: List[Tuple[str, str, str, str]] = []

    for mv_path in move_files:
        try:
            raw_text = mv_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        # Parse module header (supports both `module pkg::mod { ... }` and Move 2024 `module pkg::mod;`)
        mod_match = re.search(r"module\s+([A-Za-z0-9_]+)::([A-Za-z0-9_]+)\s*([;{])", raw_text)
        if mod_match:
            pkg_addr = mod_match.group(1)
            mod_name = mod_match.group(2)
        else:
            pkg_addr = mv_path.parent.parent.name or "sui_pkg"
            mod_name = mv_path.stem
        module_id = f"{pkg_addr}::{mod_name}"
        proto = _infer_protocol_name(str(mv_path), module_id)

        mod_cpg_id = add_cpg(f"CPG_MOD_{module_id}", proto, module_id, mod_name, "MODULE_DEF", False)
        mod_ast_id = add_ast(f"AST_MOD_{module_id}", mod_cpg_id, module_id, mod_name, "module_definition", f"module {module_id}", 1)

        # Optional tree-sitter CST enrichment when grammar is installed
        if ts_parser is not None:
            try:
                tree = ts_parser.parse(raw_text.encode("utf-8"))
                stack: List[Tuple[Any, str, int]] = [(tree.root_node, mod_ast_id, 0)]
                visited = 0
                while stack and visited < 120:
                    ts_node, parent_ast, cidx = stack.pop(0)
                    visited += 1
                    ts_nid = f"AST_TS_{module_id}_{ts_node.start_byte}_{ts_node.end_byte}"
                    snippet = raw_text[ts_node.start_byte : min(ts_node.end_byte, ts_node.start_byte + 120)].strip()
                    add_ast(
                        ts_nid,
                        mod_cpg_id,
                        module_id,
                        mod_name,
                        f"ts:{ts_node.type}",
                        snippet or ts_node.type,
                        ts_node.start_point[0] + 1,
                    )
                    add_ast_child(parent_ast, ts_nid, ts_node.type, cidx)
                    for idx_ch, ch in enumerate(getattr(ts_node, "children", [])[:16]):
                        if getattr(ch, "is_named", True):
                            stack.append((ch, ts_nid, idx_ch))
            except Exception:
                pass

        # Extract structs & abilities (including Hot Potato detection)
        struct_pat = re.compile(
            r"(?:public\s+)?struct\s+([A-Za-z_][A-Za-z0-9_]*)(?:<[^>]*>)?(?:\s+has\s+([A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+){0,6}))?\s*(?:\{|;)"
        )
        for s_idx, sm in enumerate(struct_pat.finditer(raw_text)):
            s_name = sm.group(1)
            abilities_raw = (sm.group(2) or "").strip()
            abilities = [a.strip() for a in abilities_raw.split(",") if a.strip()]
            is_hot_potato = len(abilities) == 0 or ("drop" not in abilities and "store" not in abilities and "key" not in abilities)
            line_no = raw_text[: sm.start()].count("\n") + 1
            ntype = "TYPE_HOT_POTATO" if is_hot_potato else "TYPE_STRUCT_DEF"
            scpg_id = add_cpg(f"CPG_TYPE_{module_id}::{s_name}", proto, module_id, s_name, ntype, False)
            sast_id = add_ast(
                f"AST_STRUCT_{module_id}::{s_name}",
                scpg_id,
                module_id,
                s_name,
                "struct_definition",
                f"struct {s_name} abilities=[{','.join(abilities)}]",
                line_no,
            )
            add_ast_child(mod_ast_id, sast_id, "struct_member", s_idx)
            struct_cpg_by_name[s_name] = scpg_id
            struct_ast_by_name[s_name] = sast_id

        # Extract functions + signatures + bodies
        fn_pat = re.compile(
            r"(?:(?P<vis>public(?:\s*\(\s*(?:package|friend)\s*\))?)\s+)?(?:(?P<entry>entry)\s+)?fun\s+"
            r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?:\s*<[^>]*>)?\s*\((?P<params>[^)]*)\)"
            r"(?:\s*:\s*(?P<ret>[^{\r\n;]+)|\s*)\{"
        )
        for f_idx, fm in enumerate(fn_pat.finditer(raw_text)):
            fn_name = fm.group("name")
            is_entry = bool(fm.group("entry")) or (fm.group("vis") or "").strip() == "public"
            params_raw = fm.group("params") or ""
            line_no = raw_text[: fm.start()].count("\n") + 1
            open_brace_idx = fm.end() - 1
            close_brace_idx = _find_matching_brace(raw_text, open_brace_idx)
            fn_body = raw_text[open_brace_idx + 1 : close_brace_idx]

            fn_cpg_id = add_cpg(f"CPG_FN_{module_id}::{fn_name}", proto, module_id, fn_name, "FUNCTION_ENTRY", is_entry)
            fn_ast_id = add_ast(
                f"AST_FN_{module_id}::{fn_name}",
                fn_cpg_id,
                module_id,
                fn_name,
                "function_definition",
                f"fun {fn_name}({params_raw.strip()})",
                line_no,
            )
            add_ast_child(mod_ast_id, fn_ast_id, "function_member", f_idx)
            fn_index_by_short.setdefault(fn_name, fn_cpg_id)
            fn_index_by_mod_fn[f"{mod_name}::{fn_name}"] = fn_cpg_id
            fn_index_by_mod_fn[f"{module_id}::{fn_name}"] = fn_cpg_id

            # Parameters + Type/Ability bindings
            param_ast_by_var: Dict[str, str] = {}
            mut_params: set[str] = set()
            for p_idx, raw_p in enumerate(p.strip() for p in params_raw.split(",") if p.strip()):
                if ":" not in raw_p:
                    continue
                pname, ptype = [x.strip() for x in raw_p.split(":", 1)]
                pname_clean = pname.lstrip("mut ").strip()
                p_ast_id = add_ast(
                    f"AST_PARAM_{module_id}::{fn_name}::{pname_clean}",
                    fn_cpg_id,
                    module_id,
                    fn_name,
                    "parameter",
                    f"{pname_clean}: {ptype}",
                    line_no,
                )
                add_ast_child(fn_ast_id, p_ast_id, "parameter", p_idx)
                param_ast_by_var[pname_clean] = p_ast_id
                if _MOVE_MUT_TYPE.match(ptype.strip()):
                    mut_params.add(pname_clean)
                for type_tok in _extract_identifiers(ptype):
                    if type_tok[0].isupper():
                        pending_type_uses.append((fn_cpg_id, p_ast_id, type_tok, ptype))

            # CFG & Statement / Dataflow / Taint extraction
            stmts = _split_top_level_statements(fn_body)
            block_counter = 0

            def next_bid(tag: str) -> str:
                nonlocal block_counter
                bid = f"CFG_{module_id}::{fn_name}::B{block_counter}_{tag}"
                block_counter += 1
                return bid

            entry_bid = add_cfg_block(next_bid("ENTRY"), fn_cpg_id, module_id, fn_name, "ENTRY", "", 0)
            prev_bids: List[str] = [entry_bid]
            local_ast_by_var: Dict[str, str] = dict(param_ast_by_var)
            tainted_vars: Dict[str, Tuple[str, str]] = {}
            for pname_clean in param_ast_by_var:
                if pname_clean in ("ctx", "_ctx"):
                    continue
                tainted_vars[pname_clean] = (param_ast_by_var[pname_clean], "Param")

            oracle_keywords = ("oracle", "pyth", "price", "supra", "switchboard", "clock", "timestamp_ms")
            coin_transfer_keywords = (
                "coin::put",
                "coin::take",
                "coin::split",
                "coin::join",
                "coin::from_balance",
                "coin::into_balance",
                "balance::split",
                "balance::join",
                "transfer::public_transfer",
                "transfer::transfer",
                "public_share_object",
            )

            for s_idx, (rel_line, stmt_txt) in enumerate(stmts):
                stmt_line = line_no + rel_line
                stmt_kind = _classify_move_statement_kind(stmt_txt)
                stmt_ast_id = add_ast(
                    f"AST_STMT_{module_id}::{fn_name}::L{stmt_line}_{s_idx}",
                    fn_cpg_id,
                    module_id,
                    fn_name,
                    stmt_kind,
                    stmt_txt[:240],
                    stmt_line,
                )
                add_ast_child(fn_ast_id, stmt_ast_id, "statement", s_idx)

                # Control-Flow Graph basic blocks
                if stmt_kind == "if_statement":
                    cond_m = re.match(r"^if\s*\(([^)]*)\)", stmt_txt, flags=re.DOTALL)
                    cond_expr = cond_m.group(1).strip() if cond_m else "cond"
                    cond_bid = add_cfg_block(next_bid("IF_COND"), fn_cpg_id, module_id, fn_name, "IF_COND", cond_expr, block_counter)
                    then_bid = add_cfg_block(next_bid("IF_THEN"), fn_cpg_id, module_id, fn_name, "IF_THEN", cond_expr, block_counter)
                    has_else = bool(re.search(r"\}\s*else\b", stmt_txt))
                    merge_bid = add_cfg_block(next_bid("MERGE"), fn_cpg_id, module_id, fn_name, "MERGE", "", block_counter)
                    for pb in prev_bids:
                        add_cfg_next(pb, cond_bid, "fallthrough")
                    add_cfg_next(cond_bid, then_bid, "true_branch", cond_expr)
                    add_cfg_next(then_bid, merge_bid, "fallthrough")
                    if has_else:
                        else_bid = add_cfg_block(next_bid("ELSE"), fn_cpg_id, module_id, fn_name, "ELSE_BRANCH", f"!({cond_expr})", block_counter)
                        add_cfg_next(cond_bid, else_bid, "false_branch", f"!({cond_expr})")
                        add_cfg_next(else_bid, merge_bid, "fallthrough")
                    else:
                        add_cfg_next(cond_bid, merge_bid, "false_branch", f"!({cond_expr})")
                    prev_bids = [merge_bid]
                elif stmt_kind == "while_loop":
                    cond_m = re.match(r"^while\s*\(([^)]*)\)", stmt_txt, flags=re.DOTALL)
                    cond_expr = cond_m.group(1).strip() if cond_m else "loop_cond"
                    hdr_bid = add_cfg_block(next_bid("WHILE_HDR"), fn_cpg_id, module_id, fn_name, "WHILE_HEADER", cond_expr, block_counter)
                    body_bid = add_cfg_block(next_bid("WHILE_BODY"), fn_cpg_id, module_id, fn_name, "WHILE_BODY", cond_expr, block_counter)
                    exit_bid = add_cfg_block(next_bid("WHILE_EXIT"), fn_cpg_id, module_id, fn_name, "WHILE_EXIT", f"!({cond_expr})", block_counter)
                    for pb in prev_bids:
                        add_cfg_next(pb, hdr_bid, "fallthrough")
                    add_cfg_next(hdr_bid, body_bid, "true_branch", cond_expr)
                    add_cfg_next(body_bid, hdr_bid, "loop_back", cond_expr)
                    add_cfg_next(hdr_bid, exit_bid, "false_branch", f"!({cond_expr})")
                    prev_bids = [exit_bid]
                elif stmt_kind == "loop_expr":
                    hdr_bid = add_cfg_block(next_bid("LOOP_HDR"), fn_cpg_id, module_id, fn_name, "LOOP_HEADER", "true", block_counter)
                    body_bid = add_cfg_block(next_bid("LOOP_BODY"), fn_cpg_id, module_id, fn_name, "LOOP_BODY", "true", block_counter)
                    exit_bid = add_cfg_block(next_bid("LOOP_EXIT"), fn_cpg_id, module_id, fn_name, "LOOP_EXIT", "break", block_counter)
                    for pb in prev_bids:
                        add_cfg_next(pb, hdr_bid, "fallthrough")
                    add_cfg_next(hdr_bid, body_bid, "true_branch", "true")
                    add_cfg_next(body_bid, hdr_bid, "loop_back", "continue")
                    add_cfg_next(body_bid, exit_bid, "break_edge", "break")
                    prev_bids = [exit_bid]
                elif stmt_kind == "assert_macro":
                    chk_bid = add_cfg_block(next_bid("ASSERT"), fn_cpg_id, module_id, fn_name, "ASSERT_CHECK", stmt_txt[:120], block_counter)
                    abt_bid = add_cfg_block(next_bid("ABORT"), fn_cpg_id, module_id, fn_name, "ABORT_EXIT", f"!({stmt_txt[:80]})", block_counter)
                    ok_bid = add_cfg_block(next_bid("CONT"), fn_cpg_id, module_id, fn_name, "SEQ_BLOCK", "", block_counter)
                    for pb in prev_bids:
                        add_cfg_next(pb, chk_bid, "fallthrough")
                    add_cfg_next(chk_bid, abt_bid, "assert_fail", "abort")
                    add_cfg_next(chk_bid, ok_bid, "true_branch", "assert_ok")
                    prev_bids = [ok_bid]
                elif stmt_kind == "abort_expr":
                    abt_bid = add_cfg_block(next_bid("ABORT"), fn_cpg_id, module_id, fn_name, "ABORT_EXIT", stmt_txt[:120], block_counter)
                    for pb in prev_bids:
                        add_cfg_next(pb, abt_bid, "abort_edge", "abort")
                    prev_bids = []
                else:
                    seq_bid = add_cfg_block(next_bid("SEQ"), fn_cpg_id, module_id, fn_name, "SEQ_BLOCK", "", block_counter)
                    for pb in prev_bids:
                        add_cfg_next(pb, seq_bid, "fallthrough")
                    prev_bids = [seq_bid]

                # Dataflow & Taint propagation
                stmt_low = stmt_txt.lower()
                if stmt_kind == "let_binding" and "=" in stmt_txt:
                    lhs_raw, rhs_raw = stmt_txt.split("=", 1)
                    lhs_body = lhs_raw.strip()
                    rhs_expr = rhs_raw.strip()
                    if lhs_body.startswith("let") and len(lhs_body) > 3 and lhs_body[3].isspace() and rhs_expr:
                        lhs_body = lhs_body[3:].strip()
                        if lhs_body.startswith("mut") and len(lhs_body) > 3 and lhs_body[3].isspace():
                            lhs_body = lhs_body[3:].strip()
                        if ":" in lhs_body:
                            lhs_body = lhs_body.split(":", 1)[0].strip()
                        lhs_body = lhs_body.strip("() \t\r\n")
                        lhs_vars = [
                            v.strip()
                            for v in lhs_body.split(",")
                            if v.strip() and v.strip() != "_" and v.strip().replace("_", "").isalnum()
                        ]
                        rhs_ids = _extract_identifiers(rhs_expr)
                        is_oracle_src = any(ok in rhs_expr.lower() for ok in oracle_keywords)
                        for lv in lhs_vars:
                            local_ast_by_var[lv] = stmt_ast_id
                            for rid in rhs_ids:
                                if rid in local_ast_by_var:
                                    dep_kind = "param_to_local" if rid in param_ast_by_var else "local_to_local"
                                    add_data_dep(local_ast_by_var[rid], stmt_ast_id, rid, dep_kind)
                                    if rid in tainted_vars:
                                        tainted_vars[lv] = (stmt_ast_id, "OracleRead" if is_oracle_src else tainted_vars[rid][1])
                            if is_oracle_src and lv not in tainted_vars:
                                tainted_vars[lv] = (stmt_ast_id, "OracleRead")
                else:
                    rhs_ids = _extract_identifiers(stmt_txt)
                    for rid in rhs_ids:
                        if rid in local_ast_by_var and local_ast_by_var[rid] != stmt_ast_id:
                            dep_kind = "param_to_use" if rid in param_ast_by_var else "local_to_use"
                            add_data_dep(local_ast_by_var[rid], stmt_ast_id, rid, dep_kind)

                # Sink detection: SharedObjectWrite / OracleRead / CoinTransfer / ArithmeticShiftDiv
                sink_kind: Optional[str] = None
                defect_cls = "B5"
                severity = "HIGH"
                if any(kw in stmt_low for kw in coin_transfer_keywords):
                    sink_kind = "CoinTransfer"
                    defect_cls = "F1"
                    severity = "CRITICAL"
                elif any(mp in stmt_txt for mp in mut_params) and (
                    re.search(r"[.*]\s*[A-Za-z0-9_]+\s*=", stmt_txt)
                    or "borrow_mut" in stmt_low
                    or any(
                        f"::{mut_method}" in stmt_low
                        for mut_method in ("add", "deposit", "withdraw", "swap", "update", "set_")
                    )
                ):
                    sink_kind = "SharedObjectWrite"
                    defect_cls = "B1"
                    severity = "HIGH"
                elif any(kw in stmt_low for kw in oracle_keywords):
                    sink_kind = "OracleRead"
                    defect_cls = "E1"
                    severity = "CRITICAL"
                elif "checked_shl" in stmt_low or "<<" in stmt_txt or (
                    "/" in stmt_txt and not stmt_txt.strip().startswith("//")
                ):
                    sink_kind = "ArithmeticShiftDiv"
                    defect_cls = "A1" if ("<<" in stmt_txt or "checked_shl" in stmt_low) else "A2"
                    severity = "CRITICAL"

                if sink_kind is not None:
                    sink_cpg_id = add_cpg(
                        f"CPG_SINK_{module_id}::{fn_name}::L{stmt_line}_{s_idx}",
                        proto,
                        module_id,
                        fn_name,
                        f"SINK_{sink_kind.upper()}",
                        False,
                    )
                    used_tainted = [rid for rid in _extract_identifiers(stmt_txt) if rid in tainted_vars]
                    for tv in used_tainted or list(param_ast_by_var.keys())[:1]:
                        src_ast = tainted_vars.get(tv, (param_ast_by_var.get(tv, fn_ast_id), "Param"))[0]
                        src_tag = tainted_vars.get(tv, (fn_ast_id, "Param"))[1]
                        add_data_dep(src_ast, stmt_ast_id, tv, f"{src_tag}_to_{sink_kind}")
                    flow_id = f"TAINT-{module_id}::{fn_name}::L{stmt_line}_{s_idx}-{sink_kind}"
                    add_taint(
                        flow_id=flow_id,
                        src_cpg=fn_cpg_id,
                        sink_cpg=sink_cpg_id,
                        taint_kind=f"Param->Local->{sink_kind}",
                        defect_class=defect_cls,
                        severity=severity,
                        source_desc=f"{module_id}::{fn_name}({','.join(used_tainted) or 'param'})",
                        sink_desc=f"{sink_kind}@{stmt_line}",
                    )

                # Call expressions inside statement -> CALLS_CPG
                for cm in re.finditer(r"(?:([A-Za-z_][A-Za-z0-9_]*)::)?([A-Za-z_][A-Za-z0-9_]*)\s*\(", stmt_txt):
                    callee_mod = cm.group(1) or mod_name
                    callee_fn = cm.group(2)
                    if callee_fn in ("if", "while", "loop", "return", "assert", "vector"):
                        continue
                    pending_calls.append((fn_cpg_id, f"{callee_mod}::{callee_fn}", f"line_{stmt_line}", "ast_call"))

            exit_bid = add_cfg_block(next_bid("EXIT"), fn_cpg_id, module_id, fn_name, "EXIT", "", block_counter)
            for pb in prev_bids:
                add_cfg_next(pb, exit_bid, "fallthrough")

    # Resolve pending AST calls to known or external CpgNodes
    for caller_cpg, callee_ref, site, call_kind in pending_calls:
        callee_short = callee_ref.split("::")[-1]
        dst_cpg = (
            fn_index_by_mod_fn.get(callee_ref)
            or fn_index_by_short.get(callee_short)
            or add_cpg(f"CPG_EXT_{callee_ref}", _infer_protocol_name(callee_ref, callee_ref), callee_ref.rsplit("::", 1)[0] if "::" in callee_ref else "external", callee_short, "EXTERNAL_CALL_TARGET", False)
        )
        add_call(caller_cpg, dst_cpg, site, call_kind)

    # Resolve Struct Type / Ability edges (CPG_ACQUIRES + DATA_DEP type_ability)
    for fn_cpg_id, p_ast_id, type_tok, ptype_str in pending_type_uses:
        scpg = struct_cpg_by_name.get(type_tok)
        sast = struct_ast_by_name.get(type_tok)
        if scpg:
            add_acquires(fn_cpg_id, scpg)
        if sast:
            add_data_dep(sast, p_ast_id, type_tok, "type_ability")

    # Ingest Movy export-repo-info / call-graph / type-graph payloads
    movy_items = _load_movy_analysis_items(movy_analysis_json)
    for m_item in movy_items:
        for fn_rec in m_item.get("functions", []):
            if isinstance(fn_rec, dict):
                fname = str(fn_rec.get("function_id") or fn_rec.get("name") or "")
                fpath = str(fn_rec.get("path") or "")
            elif isinstance(fn_rec, (list, tuple)) and len(fn_rec) >= 2:
                fname = str(fn_rec[1])
                fpath = str(fn_rec[3]) if len(fn_rec) > 3 else ""
            else:
                continue
            if not fname:
                continue
            mod_id = fname.rsplit("::", 1)[0] if "::" in fname else "movy_repo"
            short = fname.split("::")[-1]
            cpg_id = add_cpg(f"CPG_FN_{fname}", _infer_protocol_name(fpath, mod_id), mod_id, short, "MOVY_FUNCTION", True)
            fn_index_by_mod_fn.setdefault(fname, cpg_id)
            fn_index_by_short.setdefault(short, cpg_id)

        for call_rec in m_item.get("calls", []):
            if not isinstance(call_rec, dict):
                continue
            caller = str(call_rec.get("caller") or call_rec.get("from") or "")
            callee = str(call_rec.get("callee") or call_rec.get("to") or "")
            site = str(call_rec.get("call_site") or "movy_call_graph")
            if caller and callee:
                c1 = fn_index_by_mod_fn.get(caller) or fn_index_by_short.get(caller.split("::")[-1]) or add_cpg(
                    f"CPG_FN_{caller}", _infer_protocol_name(caller, caller), caller.rsplit("::", 1)[0] if "::" in caller else "movy", caller.split("::")[-1], "MOVY_CALLER", True
                )
                c2 = fn_index_by_mod_fn.get(callee) or fn_index_by_short.get(callee.split("::")[-1]) or add_cpg(
                    f"CPG_FN_{callee}", _infer_protocol_name(callee, callee), callee.rsplit("::", 1)[0] if "::" in callee else "movy", callee.split("::")[-1], "MOVY_CALLEE", False
                )
                add_call(c1, c2, site, "movy_call_graph")

        # Handle Movy `type-graph` / `movy_internal_graph.json` (`graph.nodes` + `graph.edges`)
        graph_obj = m_item.get("graph")
        if isinstance(graph_obj, dict):
            g_nodes = graph_obj.get("nodes") or []
            g_edges = graph_obj.get("edges") or []
            for e in g_edges:
                if isinstance(e, (list, tuple)) and len(e) >= 2:
                    s_idx, d_idx = e[0], e[1]
                    elbl = str(e[2]) if len(e) > 2 else "type_edge"
                    if isinstance(s_idx, int) and isinstance(d_idx, int) and 0 <= s_idx < len(g_nodes) and 0 <= d_idx < len(g_nodes):
                        s_lbl = str(g_nodes[s_idx])
                        d_lbl = str(g_nodes[d_idx])
                        c1 = add_cpg(f"CPG_TG_{s_idx}_{abs(hash(s_lbl)) % 100000}", _infer_protocol_name(s_lbl, s_lbl), "movy_type_graph", s_lbl[:80], "MOVY_TYPE_GRAPH_NODE", False)
                        c2 = add_cpg(f"CPG_TG_{d_idx}_{abs(hash(d_lbl)) % 100000}", _infer_protocol_name(d_lbl, d_lbl), "movy_type_graph", d_lbl[:80], "MOVY_TYPE_GRAPH_NODE", False)
                        add_call(c1, c2, elbl, "movy_type_graph")

    # Ingest TreeTracer snapshots (`/dev/shm/shadow_ipc/treetrace_*.json` or passed JSON)
    tt_items = _load_treetrace_items(treetrace_json)
    for tt_idx, tt in enumerate(tt_items):
        target_name = str(tt.get("target") or tt.get("target_name") or tt.get("package") or "treetrace_target")
        branches = tt.get("branches") or tt.get("traces") or tt.get("executed_paths") or [tt]
        if not isinstance(branches, list):
            branches = [tt]
        prev_tt_blk: Optional[str] = None
        for b_idx, br in enumerate(branches):
            if not isinstance(br, dict):
                continue
            fn_sym = str(br.get("function") or br.get("symbol") or tt.get("function") or "execute")
            pc = int(br.get("branch_pc") or br.get("pc") or b_idx)
            taken = bool(br.get("taken", True))
            abort_code = br.get("abort_code", tt.get("abort_code"))
            cpg_id = fn_index_by_mod_fn.get(fn_sym) or fn_index_by_short.get(fn_sym.split("::")[-1]) or add_cpg(
                f"CPG_TT_{target_name}::{fn_sym}", _infer_protocol_name(target_name, target_name), target_name, fn_sym.split("::")[-1], "TREETRACE_FUNCTION", True
            )
            bid = add_cfg_block(
                f"CFG_TT_{target_name}::{fn_sym}::{tt_idx}_{b_idx}_pc{pc}",
                cpg_id,
                target_name,
                fn_sym,
                "TREETRACE_BRANCH",
                f"pc={pc} taken={taken} abort={abort_code}",
                pc,
            )
            if prev_tt_blk is not None:
                add_cfg_next(prev_tt_blk, bid, "treetrace_taken" if taken else "treetrace_untaken", f"pc={pc}")
            prev_tt_blk = bid
            if abort_code is not None or str(tt.get("status") or "").lower() in ("moveabort", "failure") or tt.get("trigger") == "new_crash":
                flow_id = f"TAINT-TT-{target_name}::{fn_sym}::pc{pc}"
                add_taint(
                    flow_id=flow_id,
                    src_cpg=cpg_id,
                    sink_cpg=cpg_id,
                    taint_kind="TreeTracer->MoveAbort",
                    defect_class="B5",
                    severity="HIGH",
                    source_desc=f"{target_name}::{fn_sym}@pc={pc}",
                    sink_desc=f"abort={abort_code}",
                )

    return {
        "parser_backend": parser_backend,
        "cpg_nodes": cpg_nodes,
        "ast_nodes": ast_nodes,
        "cfg_blocks": cfg_blocks,
        "taint_flows": taint_flows,
        "ast_child_edges": ast_child_edges,
        "cfg_next_edges": cfg_next_edges,
        "data_dep_edges": data_dep_edges,
        "calls_cpg_edges": calls_cpg_edges,
        "acquires_edges": acquires_edges,
        "taint_reaches_edges": taint_reaches_edges,
        "movy_analysis_items": len(movy_items),
        "treetrace_items": len(tt_items),
    }


def resolve_kuzu_db_targets(base_dir: Optional[Path | str] = None) -> Dict[str, Path]:
    """Resolve canonical paths for `kuzu_db`, `kuzu_cpg.db`, and `kuzu_l2_db` across local and Azure/VM layouts."""
    if base_dir is not None:
        root = Path(base_dir)
        mem = root / "data" / "memory" if (root / "data").is_dir() else root
        l2 = root / "movy_engine" / "kuzu_l2_db" if (root / "movy_engine").exists() else mem / "kuzu_l2_db"
        return {
            "kuzu_db": mem / "kuzu_db",
            "kuzu_cpg.db": mem / "kuzu_cpg.db",
            "kuzu_l2_db": l2,
        }

    repo_root = Path(__file__).resolve().parent.parent
    data_root = _resolve_default_data_root()
    if data_root is not None:
        mem = data_root / "data" / "memory"
        l2 = (
            data_root / "movy_engine" / "kuzu_l2_db"
            if (data_root / "movy_engine").exists()
            else mem / "kuzu_l2_db"
        )
    else:
        mem = repo_root / "data" / "memory"
        l2 = mem / "kuzu_l2_db"
    return {
        "kuzu_db": mem / "kuzu_db",
        "kuzu_cpg.db": mem / "kuzu_cpg.db",
        "kuzu_l2_db": l2,
    }


def inspect_kuzu_db_schema_and_counts(db_path: Path | str) -> Dict[str, Any]:
    """Read-only, schema-aware Kùzu probe for `kuzu_db`, `kuzu_cpg.db`, and `kuzu_l2_db`.

    Always closes `Connection` and `Database` before returning and never queries
    non-existent `MoveFunction` tables.
    """
    p = Path(db_path)
    name = p.name
    if not p.exists():
        return {"db_path": str(p), "db_name": name, "status": "missing", "counts": {}}
    if kuzu is None:
        return {"db_path": str(p), "db_name": name, "status": "kuzu_unavailable", "counts": {}}

    anchors = KUZU_DB_SCHEMA_ANCHORS.get(
        name,
        ("FunctionNode", "Function", "CpgNode", "ProtocolNode", "MissionTripletNode", "DualGraphNode", "CpgVectorNode"),
    )
    wal_report = quarantine_torn_kuzu_wal_if_sigsegv(str(p))
    ro_db = None
    ro_conn = None
    try:
        ro_db = kuzu.Database(str(p), read_only=True)
        ro_conn = kuzu.Connection(ro_db)
        present_tables: List[str] = []
        try:
            tbl_res = ro_conn.execute("CALL SHOW_TABLES() RETURN *;")
            try:
                while tbl_res.has_next():
                    row = tbl_res.get_next()
                    if len(row) >= 2:
                        present_tables.append(str(row[1]))
                    elif row:
                        present_tables.append(str(row[0]))
            finally:
                tbl_res.close()
        except Exception:
            present_tables = []

        target_tables = (
            [t for t in anchors if t in present_tables]
            if present_tables
            else list(anchors)
        )
        counts: Dict[str, int] = {}
        for tbl in target_tables:
            try:
                qres = ro_conn.execute(f"MATCH (n:{tbl}) RETURN count(n);")
                try:
                    counts[tbl] = int(qres.get_next()[0]) if qres.has_next() else 0
                finally:
                    qres.close()
            except Exception:
                continue

        rel_counts: Dict[str, int] = {}
        for rel_tbl in _CPG_REL_TABLES:
            if present_tables and rel_tbl not in present_tables:
                continue
            try:
                rres = ro_conn.execute(f"MATCH ()-[r:{rel_tbl}]->() RETURN count(r);")
                try:
                    rel_counts[rel_tbl] = int(rres.get_next()[0]) if rres.has_next() else 0
                finally:
                    rres.close()
            except Exception:
                continue

        schema_tag = detect_kuzu_schema_tag(ro_conn)
        return {
            "db_path": str(p),
            "db_name": name,
            "schema_tag": schema_tag,
            "status": "read_only_verified",
            "tables": present_tables,
            "counts": counts,
            "rel_counts": rel_counts,
            "total_rel_edges": sum(rel_counts.values()),
            "wal_quarantine": wal_report,
        }
    except Exception as exc:
        err_msg = str(exc)
        status = "lock_held_by_active_writer" if "lock" in err_msg.lower() else f"probe_error:{exc.__class__.__name__}"
        return {
            "db_path": str(p),
            "db_name": name,
            "status": status,
            "error": err_msg,
            "counts": {},
            "wal_quarantine": wal_report,
        }
    finally:
        if ro_conn is not None and hasattr(ro_conn, "close"):
            try:
                ro_conn.close()
            except Exception:
                pass
        if ro_db is not None and hasattr(ro_db, "close"):
            try:
                ro_db.close()
            except Exception:
                pass
        del ro_conn
        del ro_db


def extract_cpg_movy_seed_data(max_nodes: int = 250) -> Dict[str, Any]:
    """Extract canonical Movy CPG modules, functions, real call edges, structs, and Skry edges from SQLite, CPG/DualGraph JSON, & corpus."""
    repo_root = Path(__file__).resolve().parent.parent
    registry_path = repo_root / "data" / "knowledge" / "sui_mainnet_live_registry.json"
    modules_jsonl = repo_root / "data" / "corpus" / "canonical_module_nodes_bulk.jsonl"
    functions_jsonl = repo_root / "data" / "corpus" / "canonical_function_nodes_bulk.jsonl"
    cpg_edges_json = repo_root / "data" / "cloud_results_backup" / "bigquery" / "cpg_edges.json"
    dual_edges_json = repo_root / "data" / "cloud_results_backup" / "bigquery" / "dual_graph_edges.json"
    data_root = _resolve_default_data_root()
    if data_root is not None:
        vm_sqlite_path = data_root / "movy_runs" / "shadow_unified_graph.sqlite3"
    else:
        vm_sqlite_path = repo_root / "data" / "memory" / "shadow_unified_graph.sqlite3"

    contracts: List[Dict[str, Any]] = []
    functions: List[Dict[str, Any]] = []
    calls: List[Dict[str, Any]] = []
    structs: List[Dict[str, Any]] = []
    skry_edges: List[Dict[str, Any]] = []

    seen_contracts = set()
    seen_functions = set()
    seen_calls = set()
    fn_ids_by_mod: Dict[str, str] = {}

    # 1. Prefer real Movy export-repo-info SQLite on Cloud VM if available
    if vm_sqlite_path.exists():
        try:
            sq = sqlite3.connect(str(vm_sqlite_path))
            cur = sq.cursor()
            for row in cur.execute("SELECT id, name, relative_file_path FROM contract LIMIT ?", (max_nodes,)):
                cid = str(row[0])
                cname = str(row[1])
                cpath = str(row[2] or f"vm/{cname}.move")
                if cname not in seen_contracts:
                    seen_contracts.add(cname)
                    contracts.append({"id": cid, "name": cname, "path": cpath})
            for row in cur.execute("SELECT id, name, args, relative_file_path FROM function LIMIT ?", (max_nodes,)):
                fid = str(row[0])
                fname = str(row[1])
                fargs = str(row[2] or "")
                fpath = str(row[3] or "vm/module.move")
                if fname not in seen_functions:
                    seen_functions.add(fname)
                    functions.append({
                        "function_id": fname,
                        "name": fname.split("::")[-1],
                        "args": fargs,
                        "path": fpath,
                        "vis": "public",
                        "is_entry": True,
                    })
                    mod_key = fname.split("::")[-2] if "::" in fname else "module"
                    fn_ids_by_mod.setdefault(mod_key, f"FN-{fname}")
            for row in cur.execute(
                "SELECT f1.name, f2.name, fc.description "
                "FROM function_call fc "
                "JOIN function f1 ON fc.lhs_id = f1.id "
                "JOIN function f2 ON fc.rhs_id = f2.id "
                "LIMIT ?",
                (max_nodes,),
            ):
                caller, callee, desc = str(row[0]), str(row[1]), str(row[2] or "movy_call_graph")
                if (caller, callee) not in seen_calls:
                    seen_calls.add((caller, callee))
                    calls.append({"caller": caller, "callee": callee, "call_site": desc})
            for row in cur.execute(
                "SELECT s.id, c.name, s.name, s.fields "
                "FROM move_struct s JOIN contract c ON s.contract_id = c.id LIMIT ?",
                (max_nodes,),
            ):
                structs.append({
                    "id": str(row[0]),
                    "contract_name": str(row[1]),
                    "name": str(row[2]),
                    "fields": str(row[3] or ""),
                })
            sq.close()
        except Exception:
            pass

    # 2. Enrich / fill from canonical corpus JSONLs (no sequential fake call chaining)
    module_lookup: Dict[str, Dict[str, Any]] = {}
    if modules_jsonl.exists():
        with open(modules_jsonl, "r", encoding="utf-8") as mf:
            for line in mf:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                mid = str(rec.get("node_id") or "")
                mname = str(rec.get("module_name") or "unknown")
                pkg = str(rec.get("package_id") or "sui_pkg")
                if mid:
                    module_lookup[mid] = rec
                if mname not in seen_contracts and len(contracts) < max_nodes:
                    seen_contracts.add(mname)
                    contracts.append({
                        "id": mid or f"MOD-{mname}",
                        "name": mname,
                        "path": f"{pkg}/{mname}.move",
                    })

    if functions_jsonl.exists() and len(functions) < max_nodes:
        with open(functions_jsonl, "r", encoding="utf-8") as ff:
            for line in ff:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                mid = str(rec.get("module_id") or "")
                mod_rec = module_lookup.get(mid, {})
                mname = str(mod_rec.get("module_name") or "module")
                pkg = str(mod_rec.get("package_id") or "sui_pkg")
                fname = str(rec.get("function_name") or "")
                if not fname or is_test_or_mock_symbol(fname, mname, pkg):
                    continue
                fq = f"{mname}::{fname}"
                if fq in seen_functions:
                    continue
                seen_functions.add(fq)
                args_hint = "&mut Pool" if rec.get("takes_mut_state") else ""
                functions.append({
                    "function_id": fq,
                    "name": fname,
                    "args": args_hint,
                    "path": f"{pkg}/{mname}.move",
                    "vis": str(rec.get("visibility") or "public"),
                    "is_entry": bool(rec.get("is_entry", False)),
                })
                fn_ids_by_mod.setdefault(mname, f"FN-{fq}")
                if len(functions) >= max_nodes:
                    break

    # 3. Load real call & Skry edges from BigQuery CPG / DualGraph JSON backups
    if cpg_edges_json.exists() and len(calls) < max_nodes:
        try:
            cpg_edges = json.loads(cpg_edges_json.read_text(encoding="utf-8"))
            if isinstance(cpg_edges, list):
                for edge in cpg_edges:
                    if len(calls) >= max_nodes:
                        break
                    etype = str(edge.get("edge_type") or "")
                    src = str(edge.get("source_node_id") or "")
                    meta = edge.get("metadata") if isinstance(edge.get("metadata"), dict) else {}
                    dst = str(meta.get("callee") or edge.get("target_node_id") or "")
                    if etype == "CALLS" and src and dst and (src, dst) not in seen_calls:
                        seen_calls.add((src, dst))
                        calls.append({
                            "caller": src,
                            "callee": dst,
                            "call_site": str(edge.get("edge_id") or "cpg_calls"),
                        })
        except Exception:
            pass

    if dual_edges_json.exists():
        try:
            dual_edges = json.loads(dual_edges_json.read_text(encoding="utf-8"))
            if isinstance(dual_edges, list):
                rel_map = {
                    "WRITES": "WRITES_SHARED",
                    "READS_FEED": "READS_FEED",
                    "READS": "READS_FEED",
                    "REQUIRES_CAPABILITY": "TAKES_CAP",
                    "TAKES_CAP": "TAKES_CAP",
                    "GUARDS": "GUARDS",
                    "CHECKS_SENDER": "CHECKS_SENDER",
                    "UPGRADED_FROM": "UPGRADED_FROM",
                    "PINNED_TO": "PINNED_TO",
                    "WRAPS_OBJECT": "WRAPS_OBJECT",
                }
                for edge in dual_edges:
                    if len(skry_edges) >= max_nodes:
                        break
                    etype = str(edge.get("edge_type") or "").upper()
                    mapped_rel = rel_map.get(etype)
                    src = str(edge.get("source_id") or "")
                    dst = str(edge.get("target_id") or "")
                    if mapped_rel and src and dst:
                        skry_edges.append({
                            "rel": mapped_rel,
                            "from": f"FN-{src}" if mapped_rel in ("WRITES_SHARED", "READS_FEED", "TAKES_CAP", "GUARDS", "CHECKS_SENDER") and not src.startswith("FN-") else src,
                            "to": dst,
                            "source_revision": "dual_graph_v11",
                            "package_digest": str(edge.get("edge_id") or "dual_graph"),
                        })
        except Exception:
            pass

    # 4. Bind real Sui mainnet shared objects to valid FunctionNode sources
    default_fn_id = next(iter(fn_ids_by_mod.values()), None)
    if registry_path.exists():
        reg = json.loads(registry_path.read_text(encoding="utf-8"))
        for so in reg.get("shared_objects", [])[:max_nodes]:
            type_tag = str(so.get("type_tag") or "")
            parts = type_tag.split("::")
            mod_name = parts[1] if len(parts) >= 3 else str(so.get("protocol") or "protocol").lower()
            struct_name = parts[-1].split("<")[0] if parts else str(so.get("name") or "SharedState")
            obj_id = str(so.get("object_id") or struct_name)
            structs.append({
                "id": obj_id,
                "contract_name": mod_name,
                "name": struct_name,
                "fields": f"uid: UID, object_id: {obj_id}, channel: {so.get('channel', 'Betrag')}",
            })
            src_fn = fn_ids_by_mod.get(mod_name) or default_fn_id
            if src_fn and obj_id:
                rel_kind = "READS_FEED" if str(so.get("channel") or "") == "Zeit" or obj_id == "0x6" else "WRITES_SHARED"
                skry_edges.append({
                    "rel": rel_kind,
                    "from": src_fn,
                    "to": obj_id,
                    "source_revision": "mainnet_registry_v11",
                    "package_digest": obj_id,
                })

    return {
        "contracts": contracts,
        "functions": functions,
        "calls": calls,
        "structs": structs,
        "skry_edges": skry_edges,
    }


def resolve_l2_graph_backend() -> str:
    """Resolve the active L2 embedded graph backend without dual-loading kuzu and ladybug."""
    explicit = os.environ.get("SHADOW_L2_GRAPH_BACKEND", "").strip().lower()
    if explicit in ("ladybug", "kuzu"):
        return explicit
    import importlib.util

    if "kuzu" not in sys.modules and any(
        importlib.util.find_spec(name) is not None for name in ("ladybug", "real_ladybug")
    ):
        return "ladybug"
    return "kuzu"


def open_l2_graph_store(db_path: Path | str, *, read_only: bool = False, **kwargs: Any) -> Any:
    """Open the configured L2 embedded graph store (LadybugDB 0.24.0 preferred)."""
    backend = resolve_l2_graph_backend()
    if backend == "ladybug":
        from edge_memory.ladybug_graph_engine import LadybugGraphEngine

        return LadybugGraphEngine(db_path, read_only=read_only, **kwargs)
    import kuzu  # type: ignore

    return kuzu.Database(str(db_path), read_only=read_only)


if __name__ == "__main__":
    main_cli()
