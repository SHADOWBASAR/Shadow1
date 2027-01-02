#!/usr/bin/env python3
"""
shadow_movy_l0_l9_engine.py - Production Movy Offline Combination Engine (L0-L9)
Project SHADOW: Master Architecture Specification (docs/64 & docs/65)

Layers:
  L0: Ingestion & Discovery of Move Packages (decompiled, worktrees, canary)
  L1: Source AST & Bytecode Normalization
  L2: Kùzu Embedded CPG Graph Storage (8 deterministic edge types, W1-W10 Cypher queries)
  L3 & L8: Move Arithmetic Pre-Filter (M1-M8 / P1-P8) & Gate D Circuit Breaker Monitor
  L4-L7: Deterministic Movy Offline Test Runner & Cartesian Matrix Combinations
  L9: Dual-Witness Bayes Calibration (Gate B >= 93.5% Precision) & Telemetry Export
"""

import os
import sys
import re
import json
import time
import glob
import hashlib
import shutil
import sqlite3
import pathlib
import argparse
import subprocess
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Set, Any, Optional, Tuple

try:
    import kuzu
except ImportError:
    kuzu = None

# Paths (Azure-first env-configurable defaults via sui_audit_workflow.azure_paths)
_REPO_ROOT_ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SRC_DIR_ENGINE = os.path.join(_REPO_ROOT_ENGINE, "src")
if _SRC_DIR_ENGINE not in sys.path:
    sys.path.insert(0, _SRC_DIR_ENGINE)
from sui_audit_workflow.azure_paths import (  # noqa: E402
    resolve_data_root,
    resolve_move_targets_dir,
    resolve_movy_runs_dir,
)
from sui_audit_workflow.memory_graph import (  # noqa: E402
    graph_sources_to_json,
    mirror_validated_arrow_to_ladybug,
    resolve_ladybug_first_sources,
)

_DEFAULT_DATA_ROOT = resolve_data_root(_REPO_ROOT_ENGINE)
ENGINE_WORKDIR = os.environ.get("SHADOW_MOVY_ENGINE_WORKDIR", os.path.join(_DEFAULT_DATA_ROOT, "movy_engine"))
KUZU_DB_PATH = os.environ.get("SHADOW_KUZU_L2_DB_PATH", os.path.join(ENGINE_WORKDIR, "kuzu_l2_db"))
FINDINGS_DIR = os.path.join(ENGINE_WORKDIR, "findings")
STATIC_REPORTS_DIR = os.path.join(ENGINE_WORKDIR, "static_analysis_reports")
RUNS_DIR = os.path.join(ENGINE_WORKDIR, "runs")
TARGETS_DIR = resolve_move_targets_dir(_REPO_ROOT_ENGINE)

_DEFAULT_IPC_RAMFS = os.path.join(os.path.sep, "dev", "shm", "shadow_ipc")


def _resolve_local_runtime_ipc_root() -> str:
    """Canonical local-runtime IPC root shared with racer/orchestrator (CR-SMT-QUEUE-R3).

    `<data_root>/shm_ipc` is exactly the racer's local fallback grounded-queue root, so
    grounded `.smt2` theorems produced by this engine stay discoverable without env
    overrides; VM behavior is unchanged (env / `/dev/shm` tiers take precedence).
    """
    return os.path.join(_DEFAULT_DATA_ROOT, "shm_ipc")


def _resolve_engine_ipc_dir(*, has_ramfs: Optional[bool] = None) -> str:
    """Resolve the engine IPC root: SHADOW_IPC_DIR -> SHADOW_IPC_ROOT -> SHM ramfs -> local runtime root."""
    env_dir = os.environ.get("SHADOW_IPC_DIR") or os.environ.get("SHADOW_IPC_ROOT")
    if env_dir:
        return env_dir
    ramfs_present = (
        has_ramfs
        if has_ramfs is not None
        else os.path.isdir(os.path.join(os.path.sep, "dev", "shm"))
    )
    if ramfs_present:
        return _DEFAULT_IPC_RAMFS
    return _resolve_local_runtime_ipc_root()


SHM_DIR = _resolve_engine_ipc_dir()
MOVY_STATUS_JSON = os.path.join(SHM_DIR, "movy_l0_l9_status.json")
KUZU_SUMMARY_JSON = os.path.join(SHM_DIR, "kuzu_l2_summary.json")
KUZU_W1_W10_INDEX_JSON = os.path.join(SHM_DIR, "kuzu_l2_w1_w10_index.json")

LOCAL_RPC = os.environ.get("SHADOW_PARALLAX_RPC", "http://127.0.0.1:9005")
SUI_FORK_RPC = os.environ.get("SHADOW_SUI_FORK_RPC", LOCAL_RPC)
PINNED_CHECKPOINT = int(os.environ.get("SHADOW_PINNED_CHECKPOINT", "341905794"))

INT64_MAX = (1 << 63) - 1
KUZU_QUERY_PAGE_ROWS = 32000
KUZU_INDEX_MAX_BYTES = 32 * 1024 * 1024
KUZU_INDEX_MAX_TARGETS = 32000
KUZU_INDEX_MAX_VALUE_BYTES = 4096
Q64_ENCODED_SCALE = 1 << 62
RAY_ENCODED_SCALE = INT64_MAX
KUZU_CPG_MIN_FREE_BYTES = int(os.environ.get("SHADOW_KUZU_CPG_MIN_FREE_BYTES", str(20 * 1024 * 1024 * 1024)))


def _resolve_existing_filesystem_anchor(path: pathlib.Path) -> pathlib.Path:
    """Return the nearest existing filesystem path without creating the target DB directory."""
    probe = path if path.exists() and path.is_dir() else path.parent
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return probe if probe.exists() else pathlib.Path(os.path.abspath(os.path.sep))


def _preflight_kuzu_cpg_disk_capacity(db_path: str, min_free_bytes: Optional[int] = None) -> Dict[str, Any]:
    """Fail-closed physical-filesystem free-space guard before opening writable Kùzu CPG stores."""
    required = int(KUZU_CPG_MIN_FREE_BYTES if min_free_bytes is None else min_free_bytes)
    resolved_db = pathlib.Path(db_path).expanduser().resolve()
    anchor = _resolve_existing_filesystem_anchor(resolved_db)
    info: Dict[str, Any] = {
        "ok": False,
        "db_path": str(resolved_db),
        "filesystem_anchor": str(anchor.resolve()),
        "min_free_bytes": required,
    }
    try:
        usage = shutil.disk_usage(str(anchor))
    except Exception as exc:
        info.update({
            "status": "DISK_CAPACITY_PROBE_FAILED",
            "error": f"{exc.__class__.__name__}: {exc}",
        })
        return info
    free_bytes = int(usage.free)
    info.update({
        "free_bytes": free_bytes,
        "total_bytes": int(usage.total),
        "used_bytes": int(usage.used),
    })
    if free_bytes < required:
        info.update({
            "status": "LOW_DISK_SPACE_FAIL_CLOSED",
            "error": f"Kùzu CPG writable open blocked: {free_bytes} free bytes < {required} required on {anchor}",
        })
        return info
    info.update({"ok": True, "status": "OK"})
    return info

# Canonical production package search roots (Azure-first & local checkout)
_OPT_CURRENT = "/opt/shadow/current"
_AZURE_REF_UPSTREAM = "/srv/shadow/ref/upstream_frameworks"
PACKAGE_SEARCH_PATHS = [
    p for p in [
        TARGETS_DIR,
        f"{_AZURE_REF_UPSTREAM}/sui-lending-protocol/contracts/protocol",
        f"{_AZURE_REF_UPSTREAM}/sui-lending-protocol/contracts/sui_x_oracle/x_oracle",
        f"{_AZURE_REF_UPSTREAM}/sui-lending-protocol/contracts/sui_x_oracle/pyth_rule",
        f"{_AZURE_REF_UPSTREAM}/sui-lending-protocol/contracts/sui_x_oracle/switchboard_rule",
        f"{_AZURE_REF_UPSTREAM}/cetus-clmm-interface/sui/cetus_clmm",
        f"{_AZURE_REF_UPSTREAM}/deepbookv3/packages/deepbook",
        f"{_AZURE_REF_UPSTREAM}/deepbookv3/packages/margin_liquidation",
        f"{_OPT_CURRENT}/external_frameworks/sui-lending-protocol/contracts/protocol",
        f"{_OPT_CURRENT}/external_frameworks/cetus-clmm-interface/sui/cetus_clmm",
        f"{_OPT_CURRENT}/external_frameworks/deepbookv3/packages/deepbook",
        os.path.join(_REPO_ROOT_ENGINE, "external_frameworks", "sui-lending-protocol", "contracts", "protocol"),
        os.path.join(_REPO_ROOT_ENGINE, "external_frameworks", "cetus-clmm-interface", "sui", "cetus_clmm"),
        os.path.join(_REPO_ROOT_ENGINE, "external_frameworks", "deepbookv3", "packages", "deepbook"),
        "/srv/shadow/prod/move_targets",
    ]
    if os.path.exists(p)
] or [
    TARGETS_DIR,
    _AZURE_REF_UPSTREAM,
]

# Expected Kùzu L2 schema contract (used for drift detection against legacy kuzu_cpg.db clones)
EXPECTED_L2_NODE_SCHEMAS: Dict[str, Set[str]] = {
    "Function": {
        "id", "name", "pkg", "module", "is_entry_or_public",
        "rounding_dir", "scale_factor", "mints_shares",
    },
    "SharedObject": {
        "id", "name", "obj_type", "virtual_offset_shares",
        "allows_direct_balance_join", "breaker_cap",
    },
    "Oracle": {"id", "name", "staleness_window_ms", "tau_keeper"},
    "CapObject": {"id", "name", "cap_type"},
    "Package": {"id", "name", "version"},
    "TxContext": {"id", "name"},
    "TypeTag": {"id", "name"},
    "DynamicField": {"id", "name"},
    "Object": {"id", "name"},
}

EXPECTED_L2_REL_SCHEMAS: Dict[str, Tuple[str, str, Set[str]]] = {
    "writes_shared": ("Function", "SharedObject", {"df_key_type", "has_domain_prefix", "user_controlled_key"}),
    "reads_feed": ("Function", "Oracle", {"feed_id", "max_age_guard", "conf_guard", "staleness_window_ms"}),
    "guards": ("Function", "SharedObject", {"check_id", "check_kind"}),
    "upgraded_from": ("Package", "Package", set()),
    "pinned_to": ("Function", "TypeTag", {"generic_param_idx", "bound_to_pool_type", "uses_type_name_get"}),
    "takes_cap": ("Function", "CapObject", {"cap_type", "passed_by_value", "stored_in_shared", "checks_owner_field"}),
    "checks_sender": (
        "Function",
        "TxContext",
        {"has_check", "uses_gas_sponsor", "validates_tx_effects", "checks_sender_eq_sponsor"},
    ),
    "wraps_object": (
        "Function",
        "Object",
        {"wrapper_type", "inner_type", "verifies_inner_package_id", "verifies_inner_object_id"},
    ),
    "CONTAINS": ("Package", "Function", set()),
}


def normalize_cap_type(raw_type: str) -> str:
    """Normalize Move capability type strings by stripping leading '&' and '&mut ' modifiers."""
    cleaned = (raw_type or "").strip()
    while True:
        updated = re.sub(r"^&\s*(?:mut\s+)?", "", cleaned).strip()
        if updated == cleaned:
            break
        cleaned = updated
    return cleaned


_EXCLUDED_JUNK_TARGET_EXACT = frozenset({
    "belobog_runs",
    "movy_runs",
    "shadow_ipc",
    "navi_prime_mock",
    "shadow_canary_pkg",
    "movy_test_install",
})


def _is_excluded_target_name(name: str, *, allow_defensive_audit: bool = False) -> bool:
    """Reject junk/mock/Belobog/pseudo (`0x<pkg>::<mod>`) targets from discovery, controls & oracles (`F-48`)."""
    raw = str(name or "").strip()
    if not raw:
        return True
    low = raw.lower()
    if "::" in raw or low.startswith("0x"):
        return True
    if low in _EXCLUDED_JUNK_TARGET_EXACT:
        return True
    if low.startswith("install_") or low.startswith("concolic_install_"):
        return True
    if "belobog" in low or low.endswith("_mock") or "canary" in low:
        return True
    if not allow_defensive_audit and ("_defensive_audit" in low or low.endswith("_defensive_audit")):
        return True
    return False


def _sanitize_oracle_target_slug(name: str) -> str:
    """Sanitize oracle filename slug so `::` or path separators never appear in `shadow_oracle_<slug>.move` (`F-48`)."""
    slug = str(name or "pool").strip().replace("::", "__")
    slug = re.sub(r"[^a-zA-Z0-9_.-]", "_", slug)
    return slug or "pool"


def encode_scale_factor_i64(scale_factor: int) -> int:
    """Encode Move fixed-point scale factors into distinct signed INT64 values for Kùzu."""
    val = int(scale_factor)
    if -(1 << 63) <= val <= INT64_MAX:
        return val
    if val == (1 << 64):
        return Q64_ENCODED_SCALE
    if val >= 10**27:
        return RAY_ENCODED_SCALE
    return min(max(val, Q64_ENCODED_SCALE + 1), INT64_MAX - 1)


@dataclass
class StructDef:
    name: str
    abilities: List[str]
    fields: Dict[str, str]
    is_shared: bool = False
    is_cap: bool = False
    virtual_offset_shares: int = 0
    allows_direct_balance_join: bool = True
    breaker_cap: int = 0


@dataclass
class FuncDef:
    id: str
    pkg: str
    module: str
    name: str
    visibility: str
    is_entry_or_public: bool
    params: List[Tuple[str, str]]
    return_type: Optional[str]
    raw_body: str
    line_no: int
    rounding_dir: str = "trunc"
    scale_factor: int = 0
    mints_shares: bool = False
    has_share_offset_guard: bool = False
    writes_shared: List[str] = field(default_factory=list)
    reads_feed: List[Dict[str, Any]] = field(default_factory=list)
    guards_version: List[str] = field(default_factory=list)
    takes_cap: List[Dict[str, Any]] = field(default_factory=list)
    checks_sender: bool = False
    uses_gas_sponsor: bool = False
    validates_tx_effects: bool = False
    checks_sender_eq_sponsor: bool = False
    pinned_types: List[Dict[str, Any]] = field(default_factory=list)
    dynamic_fields: List[Dict[str, Any]] = field(default_factory=list)
    wraps_object: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class MovePackageInfo:
    name: str
    root_path: str
    version: int = 1
    modules: Dict[str, List[FuncDef]] = field(default_factory=dict)
    structs: Dict[str, StructDef] = field(default_factory=dict)
    upgraded_from: Optional[str] = None
    published_at: Optional[str] = None
    original_published_id: Optional[str] = None
    upgrade_history: List[str] = field(default_factory=list)


def extract_package_upgrade_metadata(pkg_root: str) -> Dict[str, Any]:
    """Parse Move.toml and Move.lock for published-at, original-published-id, version, and upgrade history."""
    meta: Dict[str, Any] = {
        "version": 1,
        "upgraded_from": None,
        "published_at": None,
        "original_published_id": None,
        "upgrade_history": [],
    }
    if not pkg_root or not os.path.isdir(pkg_root):
        return meta

    base_name = os.path.basename(os.path.normpath(pkg_root))
    ver_m = re.search(r"(?:^|[_-])v(\d+)$", base_name, re.IGNORECASE)
    if ver_m:
        meta["version"] = max(1, int(ver_m.group(1)))

    toml_path = os.path.join(pkg_root, "Move.toml")
    if os.path.isfile(toml_path):
        try:
            with open(toml_path, "r", encoding="utf-8", errors="ignore") as f:
                toml_text = f.read()
            pub_m = re.search(r'(?:published-at|published_at)\s*=\s*"([^"]+)"', toml_text)
            if pub_m and pub_m.group(1).strip():
                meta["published_at"] = pub_m.group(1).strip()
            orig_m = re.search(r'(?:original-published-id|original_published_id)\s*=\s*"([^"]+)"', toml_text)
            if orig_m and orig_m.group(1).strip():
                meta["original_published_id"] = orig_m.group(1).strip()
            upg_m = re.search(r'(?:upgraded-from|upgraded_from|previous-package|previous_package)\s*=\s*"([^"]+)"', toml_text)
            if upg_m and upg_m.group(1).strip():
                meta["upgraded_from"] = upg_m.group(1).strip()
            v_m = re.search(r'^\s*version\s*=\s*"?(\d+)(?:\.\d+\.\d+)?"?', toml_text, re.MULTILINE)
            if v_m:
                parsed_v = int(v_m.group(1))
                if parsed_v > meta["version"]:
                    meta["version"] = parsed_v
        except Exception:
            pass

    lock_path = os.path.join(pkg_root, "Move.lock")
    if os.path.isfile(lock_path):
        try:
            with open(lock_path, "r", encoding="utf-8", errors="ignore") as f:
                lock_text = f.read()
            orig_m = re.search(r'(?:original-published-id|original_published_id)\s*=\s*"([^"]+)"', lock_text)
            if orig_m and orig_m.group(1).strip():
                meta["original_published_id"] = orig_m.group(1).strip()
            latest_m = re.search(
                r'(?:latest-published-id|latest_published_id|published-at|published_at)\s*=\s*"([^"]+)"',
                lock_text,
            )
            if latest_m and latest_m.group(1).strip():
                meta["published_at"] = latest_m.group(1).strip()
            pver_m = re.search(r'(?:published-version|published_version)\s*=\s*"?(\d+)"?', lock_text)
            if pver_m:
                meta["version"] = max(meta["version"], int(pver_m.group(1)))
            upg_m = re.search(
                r'(?:upgraded-from|upgraded_from|previous-package|previous_package)\s*=\s*"([^"]+)"',
                lock_text,
            )
            if upg_m and upg_m.group(1).strip() and not meta["upgraded_from"]:
                meta["upgraded_from"] = upg_m.group(1).strip()
            hist_m = re.search(r'(?:upgrade-history|upgrade_history)\s*=\s*\[([^\]]+)\]', lock_text)
            if hist_m:
                items = [
                    tok.strip().strip('"').strip("'")
                    for tok in hist_m.group(1).split(",")
                    if tok.strip().strip('"').strip("'")
                ]
                meta["upgrade_history"].extend(items)
        except Exception:
            pass

    return meta


def resolve_package_upgrades(packages: List[MovePackageInfo]) -> List[Tuple[str, str]]:
    """Populate MovePackageInfo.upgraded_from using Move.lock/Move.toml metadata, module-stem overlap, and naming."""
    if not packages:
        return []

    pkg_by_name: Dict[str, MovePackageInfo] = {p.name: p for p in packages}
    pkg_names: Set[str] = set(pkg_by_name.keys())

    # Enrich packages from Move.toml / Move.lock on disk when root_path exists
    for pkg in packages:
        if pkg.root_path and os.path.isdir(pkg.root_path):
            meta = extract_package_upgrade_metadata(pkg.root_path)
            if not pkg.upgraded_from and meta.get("upgraded_from"):
                pkg.upgraded_from = str(meta["upgraded_from"])
            if not pkg.published_at and meta.get("published_at"):
                pkg.published_at = str(meta["published_at"])
            if not pkg.original_published_id and meta.get("original_published_id"):
                pkg.original_published_id = str(meta["original_published_id"])
            if not pkg.upgrade_history and meta.get("upgrade_history"):
                pkg.upgrade_history = list(meta["upgrade_history"])
            if int(pkg.version) <= 1 and int(meta.get("version", 1)) > 1:
                pkg.version = int(meta["version"])

    # Index packages by published_at / original_published_id
    by_published_id: Dict[str, List[MovePackageInfo]] = {}
    for pkg in packages:
        for pid in (pkg.published_at, pkg.original_published_id):
            if pid:
                by_published_id.setdefault(pid.lower(), []).append(pkg)

    def _module_stems(p: MovePackageInfo) -> Set[str]:
        stems: Set[str] = set()
        for mod_name in p.modules.keys():
            clean = re.sub(r"(?:[_-]v\d+)$", "", mod_name.lower().strip())
            if clean:
                stems.add(clean)
        return stems

    stems_by_pkg: Dict[str, Set[str]] = {p.name: _module_stems(p) for p in packages}

    resolved_pairs: List[Tuple[str, str]] = []
    for pkg in packages:
        old_pkg_name = pkg.upgraded_from

        # 1. Upgrade history in Move.lock / Move.toml
        if not old_pkg_name and pkg.upgrade_history:
            for hist_item in reversed(pkg.upgrade_history):
                if hist_item in pkg_names and hist_item != pkg.name:
                    old_pkg_name = hist_item
                    break
                matched_by_id = by_published_id.get(hist_item.lower(), [])
                for cand in matched_by_id:
                    if cand.name != pkg.name:
                        old_pkg_name = cand.name
                        break
                if old_pkg_name:
                    break

        # 2. Move.lock / Move.toml original-published-id -> predecessor package
        if not old_pkg_name and pkg.original_published_id:
            orig_low = pkg.original_published_id.lower()
            candidates = [
                c for c in by_published_id.get(orig_low, [])
                if c.name != pkg.name
            ]
            if candidates:
                candidates.sort(key=lambda c: (int(c.version), c.name))
                best = candidates[0]
                if int(pkg.version) > int(best.version) or (
                    pkg.published_at and pkg.published_at.lower() != orig_low
                ) or best.published_at and best.published_at.lower() == orig_low:
                    old_pkg_name = best.name

        # 3. Naming heuristics (*_v2 -> *_v1, *-v2 -> *-v1, *_vN -> *_vN-1, base -> base_v1)
        if not old_pkg_name:
            m_ver = re.match(r"^(.*?)([_-])v(\d+)$", pkg.name, re.IGNORECASE)
            if m_ver:
                base_prefix, sep, ver_str = m_ver.group(1), m_ver.group(2), m_ver.group(3)
                ver_num = int(ver_str)
                if ver_num > 1:
                    prev_candidates = [
                        f"{base_prefix}{sep}v{ver_num - 1}",
                        f"{base_prefix}_v1",
                        f"{base_prefix}-v1",
                        base_prefix,
                    ]
                    for pc in prev_candidates:
                        if pc in pkg_names and pc != pkg.name:
                            old_pkg_name = pc
                            break
            elif f"{pkg.name}_v1" in pkg_names and f"{pkg.name}_v1" != pkg.name:
                old_pkg_name = f"{pkg.name}_v1"

        # 4. Module-stem overlap between V1 and V2 packages
        if not old_pkg_name:
            my_stems = stems_by_pkg.get(pkg.name, set())
            if my_stems:
                is_newer_name = bool(
                    re.search(r"(?:^|[_-])(?:v[2-9]\d*|new|upgraded|next|patched)(?:$|[_-])", pkg.name, re.IGNORECASE)
                )
                has_upgrade_lock = bool(
                    pkg.original_published_id
                    and pkg.published_at
                    and pkg.original_published_id.lower() != pkg.published_at.lower()
                )
                best_cand: Optional[MovePackageInfo] = None
                best_score: Tuple[int, int] = (0, -1)
                for cand in packages:
                    if cand.name == pkg.name:
                        continue
                    cand_stems = stems_by_pkg.get(cand.name, set())
                    overlap = len(my_stems & cand_stems)
                    if overlap == 0:
                        continue
                    cand_is_older_name = bool(
                        re.search(r"(?:^|[_-])(?:v1|old|legacy|base|orig)(?:$|[_-])", cand.name, re.IGNORECASE)
                    )
                    version_skew = int(pkg.version) > int(cand.version)
                    if version_skew or (is_newer_name and (cand_is_older_name or int(cand.version) <= int(pkg.version))) or (
                        has_upgrade_lock and int(cand.version) <= int(pkg.version)
                    ):
                        common_prefix_len = len(os.path.commonprefix([pkg.name.lower(), cand.name.lower()]))
                        cand_score = (overlap, common_prefix_len)
                        if cand_score > best_score:
                            best_score = cand_score
                            best_cand = cand
                if best_cand is not None:
                    old_pkg_name = best_cand.name
                    if int(pkg.version) <= int(best_cand.version):
                        pkg.version = int(best_cand.version) + 1

        # 5. Standalone Move.lock / Move.toml with original-published-id != published-at
        if not old_pkg_name and pkg.original_published_id and pkg.published_at:
            if pkg.original_published_id.lower() != pkg.published_at.lower():
                old_pkg_name = pkg.upgrade_history[-1] if pkg.upgrade_history else f"{pkg.name}_v1"
                if int(pkg.version) <= 1:
                    pkg.version = 2

        if old_pkg_name and old_pkg_name != pkg.name:
            pkg.upgraded_from = old_pkg_name
            resolved_pairs.append((pkg.name, old_pkg_name))

    return resolved_pairs


class MoveAstParser:
    """Fast semantic AST parser for Move 2024 source files."""

    @staticmethod
    def parse_file(file_path: str, pkg_name: str) -> Tuple[Dict[str, StructDef], List[FuncDef]]:
        structs: Dict[str, StructDef] = {}
        funcs: List[FuncDef] = []

        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return structs, funcs

        # Detect module name
        mod_match = re.search(r"module\s+([a-zA-Z0-9_:]+)::([a-zA-Z0-9_]+)", content)
        module_name = mod_match.group(2) if mod_match else os.path.basename(file_path).replace(".move", "")

        # Parse module-level constants for real breaker_cap / tau_keeper (never fabricate constants)
        parsed_breaker_cap = 0
        parsed_module_tau_keeper = 0
        for const_m in re.finditer(
            r"\bconst[ \t]+([A-Z0-9_]+)[ \t]*:[ \t]*u\d+[ \t]*=[ \t]*([0-9_]+)",
            content,
        ):
            cname = const_m.group(1)
            cval = int(const_m.group(2).replace("_", ""))
            if parsed_breaker_cap == 0 and "BREAKER_CAP" in cname:
                parsed_breaker_cap = cval
            if parsed_module_tau_keeper == 0 and any(
                tok in cname for tok in ("TAU_KEEPER", "MAX_ORACLE_AGE", "STALENESS_LIMIT")
            ):
                parsed_module_tau_keeper = cval

        # 1. Parse Structs
        struct_iter = re.finditer(
            r"struct\s+([A-Za-z0-9_]+)(?:<[^>]+>)?(?:\s+has\s+([A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*))?\s*\{([^}]*)\}",
            content,
            re.MULTILINE | re.DOTALL,
        )
        for sm in struct_iter:
            sname = sm.group(1)
            abilities_str = sm.group(2) or ""
            abilities = [a.strip() for a in abilities_str.split(",") if a.strip()]
            fields_body = sm.group(3)
            fields = {}
            for fline in fields_body.split(","):
                fparts = fline.strip().split(":")
                if len(fparts) == 2:
                    fields[fparts[0].strip()] = fparts[1].strip()

            is_shared = ("key" in abilities) and ("Pool" in sname or "Vault" in sname or "Market" in sname or "Storage" in sname)
            is_cap = "Cap" in sname or "Admin" in sname or "Emergency" in sname
            fields_text = " ".join(f"{k} {v}" for k, v in fields.items()).lower()
            has_virtual_offset = bool(
                re.search(r"virtual_offset|virtual_shares|dead_shares|minimum_liquidity", fields_text)
            )
            allows_direct_join = not bool(
                re.search(r"no_direct_balance_join|disallow_direct_balance_join", fields_text)
            )
            structs[sname] = StructDef(
                name=sname,
                abilities=abilities,
                fields=fields,
                is_shared=is_shared,
                is_cap=is_cap,
                virtual_offset_shares=1000 if has_virtual_offset else 0,
                allows_direct_balance_join=allows_direct_join,
                breaker_cap=parsed_breaker_cap,
            )

        # 2. Parse Functions with balanced braces (supports Move-2024 tuples & &/&mut refs)
        fun_pattern = re.compile(
            r"((?:public(?:\([a-z_]+\))?\s+)?(?:entry\s+)?fun)\s+([A-Za-z0-9_]+)(?:<[^>]*>)?\s*\(([^)]*)\)([^{;]*)\{",
            re.MULTILINE,
        )

        for fm in fun_pattern.finditer(content):
            vis_decl = fm.group(1).strip()
            fname = fm.group(2)
            params_str = fm.group(3)
            sig_tail = (fm.group(4) or "").strip()
            if sig_tail.startswith(":"):
                ret_type = re.split(r"\bacquires\b", sig_tail[1:], maxsplit=1)[0].strip() or None
            else:
                ret_type = None
            start_pos = fm.end() - 1

            # Extract body by matching braces
            depth = 0
            body_chars = []
            for idx in range(start_pos, len(content)):
                ch = content[idx]
                body_chars.append(ch)
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        break
            body = "".join(body_chars)

            line_no = content[:fm.start()].count("\n") + 1
            is_entry_or_public = "public" in vis_decl or "entry" in vis_decl

            # Parse params cleanly while respecting commas inside `<...>` or `(...)`
            params = []
            cur_param: List[str] = []
            angle_depth = 0
            paren_depth = 0
            for ch in params_str:
                if ch == "<":
                    angle_depth += 1
                elif ch == ">" and angle_depth > 0:
                    angle_depth -= 1
                elif ch == "(":
                    paren_depth += 1
                elif ch == ")" and paren_depth > 0:
                    paren_depth -= 1
                if ch == "," and angle_depth == 0 and paren_depth == 0:
                    token = "".join(cur_param).strip()
                    cur_param = []
                    if ":" in token:
                        pname, ptype = token.split(":", 1)
                        params.append((pname.strip(), ptype.strip()))
                else:
                    cur_param.append(ch)
            tail_token = "".join(cur_param).strip()
            if ":" in tail_token:
                pname, ptype = tail_token.split(":", 1)
                params.append((pname.strip(), ptype.strip()))

            fid = f"{pkg_name}::{module_name}::{fname}"
            fdef = FuncDef(
                id=fid,
                pkg=pkg_name,
                module=module_name,
                name=fname,
                visibility=vis_decl,
                is_entry_or_public=is_entry_or_public,
                params=params,
                return_type=ret_type,
                raw_body=body,
                line_no=line_no,
            )

            # Analyze function properties
            fdef.checks_sender = bool(re.search(r"tx_context::sender\s*\(", body) and re.search(r"==|!=|assert!", body))
            fdef.uses_gas_sponsor = "tx_context::sponsor" in body or "gas_price" in body
            fdef.validates_tx_effects = "validate" in body or "effects" in body
            fdef.checks_sender_eq_sponsor = False
            for raw_stmt in body.replace("\r", "\n").replace(";", "\n").split("\n"):
                if "==" not in raw_stmt or "sender" not in raw_stmt or "sponsor" not in raw_stmt:
                    continue
                for clause in re.split(r"&&|\|\|", raw_stmt):
                    if "==" not in clause:
                        continue
                    lhs, rhs = clause.split("==", 1)
                    if (re.search(r"sender[ \t]*\([^)]*\)", lhs) and "sponsor" in rhs) or (
                        re.search(r"sponsor[ \t]*\([^)]*\)", lhs) and "sender" in rhs
                    ):
                        fdef.checks_sender_eq_sponsor = True
                        break
                if fdef.checks_sender_eq_sponsor:
                    break

            # Rounding direction
            if "round_up" in body or "div_up" in body or "ceil" in body:
                fdef.rounding_dir = "up"
            elif "div_down" in body or "floor" in body:
                fdef.rounding_dir = "down"
            else:
                fdef.rounding_dir = "trunc"

            # Scale factor (parsed from Move source; 0 when absent)
            if "WAD" in body or "1000000000000000000" in body or "10^18" in body:
                fdef.scale_factor = 10**18
            elif "RAY" in body or "1000000000000000000000000000" in body or "10^27" in body:
                fdef.scale_factor = 10**27
            elif "Q64" in body or "18446744073709551616" in body or "1 << 64" in body:
                fdef.scale_factor = 2**64
            elif "1000000" in body or "1_000_000" in body:
                fdef.scale_factor = 10**6
            else:
                fdef.scale_factor = 0

            # Minting shares
            fdef.mints_shares = bool(re.search(r"(mint|deposit|supply|add_liquidity)", fname, re.IGNORECASE) and re.search(r"(share|shares|lp)", body, re.IGNORECASE))
            fdef.has_share_offset_guard = bool(re.search(r"MINIMUM_LIQUIDITY|dead_shares|virtual_shares|virtual_offset", body))

            # Shared object writes
            for p_name, p_type in params:
                if re.search(r"&\s*mut\b", p_type) and any(kw in p_type for kw in ["Pool", "Vault", "Market", "Storage", "Account", "Global"]):
                    clean_type = re.sub(r"&\s*mut\s*", "", p_type).strip()
                    fdef.writes_shared.append(clean_type)
            if "transfer::share_object" in body:
                fdef.writes_shared.append(f"{module_name}::SharedState")

            # Takes capability (normalize leading '&' / '&mut ' consistently on cap_type)
            for p_name, p_type in params:
                if any(kw in p_type for kw in ["Cap", "Admin", "Owner", "Auth"]):
                    passed_by_val = not p_type.strip().startswith("&")
                    cap_type_norm = normalize_cap_type(p_type)
                    stored_shared = passed_by_val and ("transfer::share_object" in body or "::".join(("df", "add")) in body)
                    checks_owner = bool(re.search(r"assert!\s*\([^)]*sender", body))
                    fdef.takes_cap.append({
                        "cap_type": cap_type_norm,
                        "passed_by_value": passed_by_val,
                        "stored_in_shared": stored_shared,
                        "checks_owner_field": checks_owner,
                    })

            # Version guards
            if re.search(r"assert_version|version\s*==\s*CURRENT_VERSION|assert!\s*\([^)]*version", body):
                fdef.guards_version.append("assert_version")

            # Reads oracle feeds (parse actual staleness_window_ms / tau_keeper from Move source; 0 when absent)
            if any(feed in body for feed in ["pyth", "switchboard", "supra", "x_oracle", "price_feed", "get_price"]):
                has_max_age = bool(re.search(r"get_price_no_older_than|max_age|staleness", body))
                has_conf = bool(re.search(r"confidence|conf_threshold|max_confidence", body))
                parsed_staleness = 0
                stale_m = re.search(r"get_price_no_older_than\s*\([^,]+,\s*([0-9_]+)\s*\)", body)
                if not stale_m:
                    stale_m = re.search(r"(?:max_age|staleness_window_ms|max_staleness(?:_ms)?)\s*(?:<=|<|==|=)\s*([0-9_]+)", body)
                if stale_m:
                    parsed_staleness = int(stale_m.group(1).replace("_", ""))
                fdef.reads_feed.append({
                    "feed_id": f"{module_name}_feed",
                    "max_age_guard": has_max_age,
                    "conf_guard": has_conf,
                    "staleness_window_ms": parsed_staleness,
                    "tau_keeper": parsed_module_tau_keeper,
                })

            # Dynamic fields
            if "::".join(("df", "add")) in body or "df::borrow_mut" in body or "dof::add" in body:
                has_prefix = bool(re.search(r"DomainPrefix|domain_key|Tag", body))
                user_key = not has_prefix
                fdef.dynamic_fields.append({
                    "has_domain_prefix": has_prefix,
                    "user_controlled_key": user_key,
                })

            # Pinned type tags
            if "type_name::get" in body:
                bound_pool = bool(re.search(r"pool|coin_type|asset_type", body))
                fdef.pinned_types.append({
                    "bound_to_pool_type": bound_pool,
                    "uses_type_name_get": True,
                })

            # Object wrapping (parse actual wrapper_type / inner_type from Move params/return; "" when absent)
            if "transfer::wrap" in body or "unwrap" in body or "destroy_empty" in body:
                verifies_id = bool(re.search(r"assert!\s*\([^)]*(id|package)", body))
                verifies_pkg = bool(re.search(r"assert!\s*\([^)]*package", body))
                parsed_wrapper = ""
                for _pn, pt in params:
                    norm_pt = normalize_cap_type(pt)
                    if norm_pt and norm_pt not in ("TxContext", "Clock", "u8", "u16", "u32", "u64", "u128", "u256", "bool", "address"):
                        parsed_wrapper = norm_pt
                        break
                parsed_inner = (ret_type or "").strip() if ret_type else ""
                fdef.wraps_object.append({
                    "wrapper_type": parsed_wrapper,
                    "inner_type": parsed_inner,
                    "verifies_inner_package_id": verifies_pkg,
                    "verifies_inner_object_id": verifies_id,
                })

            funcs.append(fdef)

        return structs, funcs


class KuzuL2Graph:
    """Embedded Kùzu Knowledge Graph (L2 Truth Layer)."""

    def __init__(
        self,
        db_path: str = KUZU_DB_PATH,
        open_on_init: bool = False,
        graphnosis_engine: Optional[Any] = None,
    ):
        self.db_path = db_path
        self.db = None
        self.conn = None
        self.is_ready = False
        self.read_only = False
        self._writer_lock_cm: Any = None
        self.schema_valid: bool = True
        self.schema_errors: List[str] = []
        self.last_populate_errors: List[str] = []
        self.last_query_errors: Dict[str, str] = {}
        self.last_close_error: Optional[str] = None
        self.graphnosis_engine: Optional[Any] = graphnosis_engine
        self.last_upgrade_cascades: List[Dict[str, Any]] = []
        if kuzu is not None and open_on_init:
            self._init_db()

    def ensure_open(self, read_only: bool = False) -> bool:
        if kuzu is None:
            return False
        if self.conn is not None and self.db is not None and self.is_ready:
            return True
        self._init_db(read_only=read_only)
        return self.is_ready

    def checkpoint(self) -> None:
        """Flush a writable graph before its native handles are released."""
        if self.conn is None or self.read_only:
            return
        result = self.conn.execute("CHECKPOINT;")
        if result is not None and hasattr(result, "close"):
            result.close()

    def close(self) -> None:
        conn = getattr(self, "conn", None)
        db = getattr(self, "db", None)
        lock_cm = getattr(self, "_writer_lock_cm", None)
        read_only = bool(getattr(self, "read_only", False))
        self.last_close_error = None
        if conn is not None and not read_only:
            try:
                self.checkpoint()
            except Exception as exc:
                # Closing must still release the native handles and writer
                # lock.  Staging publication checks this error and refuses
                # to replace the last known-good database.
                self.last_close_error = str(exc)
        self.conn = None
        self.db = None
        self._writer_lock_cm = None
        self.is_ready = False
        self.read_only = False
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

    def __enter__(self) -> "KuzuL2Graph":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def _acquire_writer_lock(self) -> Any:
        try:
            from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock
        except ImportError:
            return None
        lock_path = os.path.join(os.path.dirname(os.path.abspath(self.db_path)), "edge_recovery.writer.lock")
        cm = acquire_edge_writer_lock(lock_path)
        cm.__enter__()
        return cm

    def _exec_write(self, cypher: str, params: Optional[Dict[str, Any]] = None) -> None:
        res = self.conn.execute(cypher, params) if params is not None else self.conn.execute(cypher)
        if res is not None and hasattr(res, "close"):
            try:
                res.close()
            except Exception:
                pass

    def _fetch_all(self, cypher: str, params: Optional[Dict[str, Any]] = None) -> Tuple[List[str], List[List[Any]]]:
        res = self.conn.execute(cypher, params) if params is not None else self.conn.execute(cypher)
        try:
            cols = list(res.get_column_names()) if hasattr(res, "get_column_names") else []
            rows: List[List[Any]] = []
            while res.has_next():
                rows.append(list(res.get_next()))
            return cols, rows
        finally:
            if res is not None and hasattr(res, "close"):
                try:
                    res.close()
                except Exception:
                    pass

    def _introspect_tables(self) -> Dict[str, Tuple[str, str]]:
        """Returns {lower_name: (actual_name, table_type)} from CALL SHOW_TABLES()."""
        cols, rows = self._fetch_all("CALL SHOW_TABLES() RETURN *;")
        cols_low = [c.lower() for c in cols]
        name_idx = cols_low.index("name") if "name" in cols_low else 1
        type_idx = cols_low.index("type") if "type" in cols_low else 2
        tables: Dict[str, Tuple[str, str]] = {}
        for row in rows:
            if len(row) > max(name_idx, type_idx):
                actual_name = str(row[name_idx])
                tbl_type = str(row[type_idx]).upper()
                tables[actual_name.lower()] = (actual_name, tbl_type)
        return tables

    def _introspect_table_columns(self, actual_table_name: str) -> Set[str]:
        """Returns lowercase property/column names from CALL TABLE_INFO(...)."""
        safe_name = actual_table_name.replace("'", "")
        cols, rows = self._fetch_all(f"CALL TABLE_INFO('{safe_name}') RETURN *;")
        cols_low = [c.lower() for c in cols]
        name_idx = cols_low.index("name") if "name" in cols_low else 1
        return {str(row[name_idx]).lower() for row in rows if len(row) > name_idx}

    def _introspect_rel_connections(self, actual_rel_name: str) -> Set[Tuple[str, str]]:
        """Returns {(src_lower, dst_lower)} from CALL SHOW_CONNECTION(...)."""
        safe_name = actual_rel_name.replace("'", "")
        cols, rows = self._fetch_all(f"CALL SHOW_CONNECTION('{safe_name}') RETURN *;")
        cols_low = [c.lower() for c in cols]
        src_idx = cols_low.index("source table name") if "source table name" in cols_low else 0
        dst_idx = cols_low.index("destination table name") if "destination table name" in cols_low else 1
        conns: Set[Tuple[str, str]] = set()
        for row in rows:
            if len(row) > max(src_idx, dst_idx):
                conns.add((str(row[src_idx]).lower(), str(row[dst_idx]).lower()))
        return conns

    def _detect_preexisting_rel_collisions(self) -> List[str]:
        """Checks existing REL tables before DDL creation to prevent mutating a legacy kuzu_cpg.db clone."""
        collisions: List[str] = []
        try:
            tables = self._introspect_tables()
        except Exception:
            return collisions
        for rel_name, (exp_src, exp_dst, exp_props) in EXPECTED_L2_REL_SCHEMAS.items():
            entry = tables.get(rel_name.lower())
            if entry is None:
                continue
            actual_name, tbl_type = entry
            if tbl_type != "REL":
                collisions.append(
                    f"Preexisting table '{actual_name}' has type '{tbl_type}', expected REL for '{rel_name}'"
                )
                continue
            try:
                conns = self._introspect_rel_connections(actual_name)
                if (exp_src.lower(), exp_dst.lower()) not in conns:
                    collisions.append(
                        f"Preexisting REL '{actual_name}' connects {sorted(conns)} instead of ({exp_src} -> {exp_dst}) "
                        f"[case-insensitive legacy kuzu_cpg.db collision]"
                    )
                actual_props = self._introspect_table_columns(actual_name)
                missing_props = {p.lower() for p in exp_props} - actual_props
                if missing_props:
                    collisions.append(
                        f"Preexisting REL '{actual_name}' missing L2 properties {sorted(missing_props)} "
                        f"(found={sorted(actual_props)})"
                    )
            except Exception as exc:
                collisions.append(f"Preexisting REL '{actual_name}' introspection failed: {exc}")
        return collisions

    def validate_schema(self) -> List[str]:
        """Introspects Kùzu catalog via CALL SHOW_TABLES/SHOW_CONNECTION/TABLE_INFO and flags any L2 schema drift."""
        errors: List[str] = []
        if self.conn is None:
            self.schema_errors = ["No active Kùzu connection for schema validation"]
            self.schema_valid = False
            return list(self.schema_errors)

        try:
            tables = self._introspect_tables()
        except Exception as exc:
            msg = f"Schema catalog introspection failed: {exc.__class__.__name__}: {exc}"
            self.schema_errors = [msg]
            self.schema_valid = False
            self._log_populate_error("validate_schema", exc)
            return list(self.schema_errors)

        for node_name, exp_cols in EXPECTED_L2_NODE_SCHEMAS.items():
            entry = tables.get(node_name.lower())
            if entry is None:
                errors.append(f"Missing required NODE table '{node_name}'")
                continue
            actual_name, tbl_type = entry
            if tbl_type != "NODE":
                errors.append(f"Table '{actual_name}' has type '{tbl_type}', expected NODE '{node_name}'")
                continue
            try:
                actual_cols = self._introspect_table_columns(actual_name)
                missing_cols = {c.lower() for c in exp_cols} - actual_cols
                if missing_cols:
                    errors.append(
                        f"NODE table '{node_name}' (actual '{actual_name}') missing columns {sorted(missing_cols)}"
                    )
            except Exception as exc:
                errors.append(f"NODE table '{actual_name}' TABLE_INFO failed: {exc}")

        for rel_name, (exp_src, exp_dst, exp_props) in EXPECTED_L2_REL_SCHEMAS.items():
            entry = tables.get(rel_name.lower())
            if entry is None:
                errors.append(f"Missing required REL table '{rel_name}' ({exp_src} -> {exp_dst})")
                continue
            actual_name, tbl_type = entry
            if tbl_type != "REL":
                errors.append(f"Table '{actual_name}' has type '{tbl_type}', expected REL '{rel_name}'")
                continue
            try:
                conns = self._introspect_rel_connections(actual_name)
                if (exp_src.lower(), exp_dst.lower()) not in conns:
                    errors.append(
                        f"REL table '{rel_name}' (actual '{actual_name}') connects {sorted(conns)} "
                        f"instead of expected ({exp_src} -> {exp_dst}) [possible legacy kuzu_cpg.db case collision]"
                    )
                actual_props = self._introspect_table_columns(actual_name)
                missing_props = {p.lower() for p in exp_props} - actual_props
                if missing_props:
                    errors.append(
                        f"REL table '{rel_name}' (actual '{actual_name}') missing properties {sorted(missing_props)} "
                        f"(actual={sorted(actual_props)})"
                    )
            except Exception as exc:
                errors.append(f"REL table '{actual_name}' introspection failed: {exc}")

        self.schema_errors = errors
        self.schema_valid = len(errors) == 0
        if errors:
            for err in errors:
                msg = f"[Kùzu L2 Schema Drift ERROR] {err}"
                self.last_populate_errors.append(msg)
                print(msg, file=sys.stderr)
            print(
                f"[Kùzu L2 Schema Drift ERROR] Refusing silent 0-edge corruption on {self.db_path}. "
                f"Archive the colliding DB via `mv {self.db_path} {self.db_path}.legacy_backup` and re-initialize.",
                file=sys.stderr,
            )
        return list(errors)

    def _init_db(self, read_only: bool = False):
        parent_dir = os.path.dirname(self.db_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        if os.path.isdir(self.db_path) and not os.listdir(self.db_path):
            os.rmdir(self.db_path)
        use_ro = bool(read_only and os.path.exists(self.db_path))
        self.schema_errors = []
        self.schema_valid = True
        try:
            if use_ro:
                self.db = kuzu.Database(self.db_path, read_only=True)
            else:
                self._writer_lock_cm = self._acquire_writer_lock()
                self.db = kuzu.Database(self.db_path, read_only=False)
            self.conn = kuzu.Connection(self.db)
            self.read_only = use_ro
            if not use_ro:
                preexisting_collisions = self._detect_preexisting_rel_collisions()
                if not preexisting_collisions:
                    self._init_schema()
            self.validate_schema()
            self.is_ready = True
            print(
                f"[Kùzu] Initialized database at {self.db_path} "
                f"(read_only={use_ro}, schema_valid={self.schema_valid})"
            )
        except Exception as e:
            if not use_ro and "lock" in str(e).lower() and os.path.exists(self.db_path):
                try:
                    self.close()
                    self.db = kuzu.Database(self.db_path, read_only=True)
                    self.conn = kuzu.Connection(self.db)
                    self.read_only = True
                    self.validate_schema()
                    self.is_ready = True
                    print(
                        f"[Kùzu] RW lock held; attached read-only at {self.db_path} "
                        f"(schema_valid={self.schema_valid})"
                    )
                    return
                except Exception as ro_e:
                    e = ro_e
            self.close()
            print(f"[Kùzu] Initialization error: {e}", file=sys.stderr)

    def _log_populate_error(self, context: str, exc: Exception) -> None:
        msg = f"[Kùzu L2 Populate Warning] {context}: {exc.__class__.__name__}: {exc}"
        self.last_populate_errors.append(msg)
        print(msg, file=sys.stderr)

    def _init_schema(self):
        node_schemas = [
            "CREATE NODE TABLE IF NOT EXISTS Function(id STRING, name STRING, pkg STRING, module STRING, is_entry_or_public BOOLEAN, rounding_dir STRING, scale_factor INT64, mints_shares BOOLEAN, PRIMARY KEY(id));",
            "CREATE NODE TABLE IF NOT EXISTS SharedObject(id STRING, name STRING, obj_type STRING, virtual_offset_shares INT64, allows_direct_balance_join BOOLEAN, breaker_cap INT64, PRIMARY KEY(id));",
            "CREATE NODE TABLE IF NOT EXISTS Oracle(id STRING, name STRING, staleness_window_ms INT64, tau_keeper INT64, PRIMARY KEY(id));",
            "CREATE NODE TABLE IF NOT EXISTS CapObject(id STRING, name STRING, cap_type STRING, PRIMARY KEY(id));",
            "CREATE NODE TABLE IF NOT EXISTS Package(id STRING, name STRING, version INT64, PRIMARY KEY(id));",
            "CREATE NODE TABLE IF NOT EXISTS TxContext(id STRING, name STRING, PRIMARY KEY(id));",
            "CREATE NODE TABLE IF NOT EXISTS TypeTag(id STRING, name STRING, PRIMARY KEY(id));",
            "CREATE NODE TABLE IF NOT EXISTS DynamicField(id STRING, name STRING, PRIMARY KEY(id));",
            "CREATE NODE TABLE IF NOT EXISTS Object(id STRING, name STRING, PRIMARY KEY(id));",
        ]
        rel_schemas = [
            "CREATE REL TABLE IF NOT EXISTS writes_shared(FROM Function TO SharedObject, df_key_type STRING, has_domain_prefix BOOLEAN, user_controlled_key BOOLEAN);",
            "CREATE REL TABLE IF NOT EXISTS reads_feed(FROM Function TO Oracle, feed_id STRING, max_age_guard BOOLEAN, conf_guard BOOLEAN, staleness_window_ms INT64);",
            "CREATE REL TABLE IF NOT EXISTS guards(FROM Function TO SharedObject, check_id STRING, check_kind STRING);",
            "CREATE REL TABLE IF NOT EXISTS upgraded_from(FROM Package TO Package);",
            "CREATE REL TABLE IF NOT EXISTS pinned_to(FROM Function TO TypeTag, generic_param_idx INT64, bound_to_pool_type BOOLEAN, uses_type_name_get BOOLEAN);",
            "CREATE REL TABLE IF NOT EXISTS takes_cap(FROM Function TO CapObject, cap_type STRING, passed_by_value BOOLEAN, stored_in_shared BOOLEAN, checks_owner_field BOOLEAN);",
            "CREATE REL TABLE IF NOT EXISTS checks_sender(FROM Function TO TxContext, has_check BOOLEAN, uses_gas_sponsor BOOLEAN, validates_tx_effects BOOLEAN, checks_sender_eq_sponsor BOOLEAN);",
            "CREATE REL TABLE IF NOT EXISTS wraps_object(FROM Function TO Object, wrapper_type STRING, inner_type STRING, verifies_inner_package_id BOOLEAN, verifies_inner_object_id BOOLEAN);",
            "CREATE REL TABLE IF NOT EXISTS CONTAINS(FROM Package TO Function);",
        ]

        for s in node_schemas + rel_schemas:
            try:
                self._exec_write(s)
            except Exception as e:
                if "already exists" not in str(e).lower():
                    self._log_populate_error("init_schema", e)

    def populate(self, packages: List[MovePackageInfo], graphnosis_engine: Optional[Any] = None):
        if not self.is_ready:
            print("[Kùzu] Database not ready, skipping populate.")
            return
        self.last_populate_errors = []
        self.last_upgrade_cascades = []

        if not self.schema_valid:
            summary = "; ".join(self.schema_errors[:4])
            self._log_populate_error(
                "schema_drift",
                RuntimeError(
                    f"Refusing to populate Kùzu L2 DB with schema drift ({len(self.schema_errors)} errors): {summary}"
                ),
            )
            return

        # Resolve MovePackageInfo.upgraded_from via Move.lock/Move.toml, module-stem overlaps, and naming
        resolve_package_upgrades(packages)

        # Ensure TxContext node exists (PK-only MERGE + SET)
        try:
            self._exec_write(
                "MERGE (ctx:TxContext {id: $id}) SET ctx.name = $name;",
                {"id": "tx_context", "name": "TxContext"},
            )
        except Exception as exc:
            self._log_populate_error("merge_tx_context", exc)

        # First pass: merge all Package nodes cleanly (PK-only MERGE + SET)
        pkg_names = {pkg.name for pkg in packages}
        for pkg in packages:
            try:
                self._exec_write(
                    "MERGE (p:Package {id: $id}) SET p.name = $name, p.version = $version;",
                    {"id": pkg.name, "name": pkg.name, "version": int(pkg.version)},
                )
            except Exception as exc:
                self._log_populate_error(f"merge_package:{pkg.name}", exc)

        active_graphnosis = graphnosis_engine or self.graphnosis_engine
        if active_graphnosis is None:
            try:
                from edge_memory.graphnosis_engine import GraphnosisEngine
                gai_dir = os.path.dirname(os.path.abspath(self.db_path)) or "."
                active_graphnosis = GraphnosisEngine(file_path=os.path.join(gai_dir, "graphnosis.gai"))
                self.graphnosis_engine = active_graphnosis
            except Exception:
                active_graphnosis = None

        # Link real package upgrades (explicit upgraded_from, Move.lock/Move.toml, module-stem overlap, or *_v1 -> *_v2)
        synthesized_old_pkgs: Dict[str, MovePackageInfo] = {}
        for pkg in packages:
            old_pkg_name = pkg.upgraded_from
            if not old_pkg_name:
                if pkg.name.endswith("_v2") and f"{pkg.name[:-3]}_v1" in pkg_names:
                    old_pkg_name = f"{pkg.name[:-3]}_v1"
                elif f"{pkg.name}_v1" in pkg_names:
                    old_pkg_name = f"{pkg.name}_v1"
                if old_pkg_name:
                    pkg.upgraded_from = old_pkg_name
            if old_pkg_name:
                try:
                    if old_pkg_name not in pkg_names:
                        self._exec_write(
                            "MERGE (p:Package {id: $id}) SET p.name = $name, p.version = $version;",
                            {"id": old_pkg_name, "name": old_pkg_name, "version": max(1, int(pkg.version) - 1)},
                        )
                        synthesized_old_pkgs[old_pkg_name] = pkg
                    self._exec_write(
                        "MATCH (p2:Package {id: $new_id}), (p1:Package {id: $old_id}) MERGE (p2)-[:upgraded_from]->(p1);",
                        {"new_id": pkg.name, "old_id": old_pkg_name},
                    )
                    stale_count = 0
                    if active_graphnosis is not None and hasattr(active_graphnosis, "trigger_upgrade_cascade"):
                        try:
                            stale_count = int(active_graphnosis.trigger_upgrade_cascade(old_pkg_name, pkg.name))
                        except Exception:
                            stale_count = 0
                    self.last_upgrade_cascades.append({
                        "old_package": old_pkg_name,
                        "new_package": pkg.name,
                        "stale_count": stale_count,
                    })
                except Exception as exc:
                    self._log_populate_error(f"edge_upgraded_from:{pkg.name}->{old_pkg_name}", exc)

        for pkg in packages:
            # Aggregate per-SharedObject offset/direct-join/breaker_cap attributes across structs and functions
            shared_offset_by_name: Dict[str, int] = {}
            shared_direct_join_by_name: Dict[str, bool] = {}
            shared_breaker_cap_by_name: Dict[str, int] = {}
            for sname, sdef in pkg.structs.items():
                if sdef.is_shared:
                    shared_offset_by_name[sname] = max(
                        shared_offset_by_name.get(sname, 0),
                        int(sdef.virtual_offset_shares),
                    )
                    shared_direct_join_by_name[sname] = bool(sdef.allows_direct_balance_join)
                    shared_breaker_cap_by_name[sname] = int(getattr(sdef, "breaker_cap", 0) or 0)
            for funcs in pkg.modules.values():
                for fn in funcs:
                    if fn.has_share_offset_guard:
                        for ws_type in fn.writes_shared:
                            ws_clean = ws_type.split("<")[0].split("::")[-1].strip()
                            if ws_clean:
                                shared_offset_by_name[ws_clean] = max(shared_offset_by_name.get(ws_clean, 0), 1000)

            # Structs -> SharedObject or CapObject (PK-only MERGE + SET)
            for sname, sdef in pkg.structs.items():
                sid = f"{pkg.name}::{sname}"
                if sdef.is_shared:
                    try:
                        self._exec_write(
                            "MERGE (o:SharedObject {id: $id}) "
                            "SET o.name = $name, o.obj_type = $obj_type, "
                            "o.virtual_offset_shares = $virtual_offset_shares, "
                            "o.allows_direct_balance_join = $allows_direct_balance_join, "
                            "o.breaker_cap = $breaker_cap;",
                            {
                                "id": sid,
                                "name": sname,
                                "obj_type": sid,
                                "virtual_offset_shares": int(shared_offset_by_name.get(sname, sdef.virtual_offset_shares)),
                                "allows_direct_balance_join": bool(shared_direct_join_by_name.get(sname, sdef.allows_direct_balance_join)),
                                "breaker_cap": int(shared_breaker_cap_by_name.get(sname, 0)),
                            },
                        )
                    except Exception as exc:
                        self._log_populate_error(f"merge_shared_struct:{sid}", exc)
                if sdef.is_cap:
                    cap_norm = normalize_cap_type(sname)
                    try:
                        self._exec_write(
                            "MERGE (c:CapObject {id: $id}) SET c.name = $name, c.cap_type = $cap_type;",
                            {"id": sid, "name": sname, "cap_type": cap_norm},
                        )
                    except Exception as exc:
                        self._log_populate_error(f"merge_cap_struct:{sid}", exc)

            # Functions and Edges
            for mod_name, funcs in pkg.modules.items():
                for fn in funcs:
                    fn_id = fn.id
                    fn_name = fn.name
                    encoded_scale = encode_scale_factor_i64(fn.scale_factor)
                    try:
                        self._exec_write(
                            "MERGE (f:Function {id: $id}) "
                            "SET f.name = $name, f.pkg = $pkg, f.module = $module, "
                            "f.is_entry_or_public = $is_entry_or_public, f.rounding_dir = $rounding_dir, "
                            "f.scale_factor = $scale_factor, f.mints_shares = $mints_shares;",
                            {
                                "id": fn_id,
                                "name": fn_name,
                                "pkg": pkg.name,
                                "module": fn.module,
                                "is_entry_or_public": bool(fn.is_entry_or_public),
                                "rounding_dir": str(fn.rounding_dir),
                                "scale_factor": encoded_scale,
                                "mints_shares": bool(fn.mints_shares),
                            },
                        )
                        self._exec_write(
                            "MATCH (p:Package {id: $pkg_id}), (f:Function {id: $fn_id}) MERGE (p)-[:CONTAINS]->(f);",
                            {"pkg_id": pkg.name, "fn_id": fn_id},
                        )
                        if pkg.upgraded_from and pkg.upgraded_from in synthesized_old_pkgs:
                            self._exec_write(
                                "MATCH (p:Package {id: $pkg_id}), (f:Function {id: $fn_id}) MERGE (p)-[:CONTAINS]->(f);",
                                {"pkg_id": pkg.upgraded_from, "fn_id": fn_id},
                            )
                    except Exception as exc:
                        self._log_populate_error(f"merge_function:{fn_id}", exc)

                    # Edge: writes_shared
                    for ws_type in fn.writes_shared:
                        ws_clean = ws_type.split("<")[0].split("::")[-1].strip()
                        if not ws_clean:
                            continue
                        ws_id = f"{pkg.name}::{ws_clean}"
                        try:
                            self._exec_write(
                                "MERGE (o:SharedObject {id: $id}) "
                                "SET o.name = $name, o.obj_type = $obj_type, "
                                "o.virtual_offset_shares = $virtual_offset_shares, "
                                "o.allows_direct_balance_join = $allows_direct_balance_join, "
                                "o.breaker_cap = $breaker_cap;",
                                {
                                    "id": ws_id,
                                    "name": ws_clean,
                                    "obj_type": ws_id,
                                    "virtual_offset_shares": int(shared_offset_by_name.get(ws_clean, 0)),
                                    "allows_direct_balance_join": bool(shared_direct_join_by_name.get(ws_clean, True)),
                                    "breaker_cap": int(shared_breaker_cap_by_name.get(ws_clean, 0)),
                                },
                            )
                            has_df_prefix = fn.dynamic_fields[0]["has_domain_prefix"] if fn.dynamic_fields else True
                            user_df_key = fn.dynamic_fields[0]["user_controlled_key"] if fn.dynamic_fields else False
                            self._exec_write(
                                "MATCH (f:Function {id: $fn_id}), (o:SharedObject {id: $ws_id}) "
                                "MERGE (f)-[r:writes_shared]->(o) "
                                "SET r.df_key_type = $df_key_type, "
                                "r.has_domain_prefix = $has_domain_prefix, "
                                "r.user_controlled_key = $user_controlled_key;",
                                {
                                    "fn_id": fn_id,
                                    "ws_id": ws_id,
                                    "df_key_type": "String",
                                    "has_domain_prefix": bool(has_df_prefix),
                                    "user_controlled_key": bool(user_df_key),
                                },
                            )
                        except Exception as exc:
                            self._log_populate_error(f"edge_writes_shared:{fn_id}->{ws_id}", exc)

                    # Edge: guards
                    for gkind in fn.guards_version:
                        for ws_type in fn.writes_shared:
                            ws_clean = ws_type.split("<")[0].split("::")[-1].strip()
                            if not ws_clean:
                                continue
                            ws_id = f"{pkg.name}::{ws_clean}"
                            try:
                                self._exec_write(
                                    "MATCH (f:Function {id: $fn_id}), (o:SharedObject {id: $ws_id}) "
                                    "MERGE (f)-[r:guards]->(o) "
                                    "SET r.check_id = $check_id, r.check_kind = $check_kind;",
                                    {
                                        "fn_id": fn_id,
                                        "ws_id": ws_id,
                                        "check_id": "version_guard",
                                        "check_kind": str(gkind),
                                    },
                                )
                            except Exception as exc:
                                self._log_populate_error(f"edge_guards:{fn_id}->{ws_id}", exc)

                    # Edge: reads_feed (uses alias `ora`, never reserved Cypher keyword `or`; 0 when absent in source)
                    for rf in fn.reads_feed:
                        feed_id = str(rf["feed_id"])
                        oracle_id = f"oracle_{pkg.name}_{feed_id}"
                        parsed_staleness = int(rf.get("staleness_window_ms") or 0)
                        parsed_tau_keeper = int(rf.get("tau_keeper") or 0)
                        try:
                            self._exec_write(
                                "MERGE (ora:Oracle {id: $id}) "
                                "SET ora.name = $name, ora.staleness_window_ms = $staleness_window_ms, "
                                "ora.tau_keeper = $tau_keeper;",
                                {
                                    "id": oracle_id,
                                    "name": feed_id,
                                    "staleness_window_ms": parsed_staleness,
                                    "tau_keeper": parsed_tau_keeper,
                                },
                            )
                            self._exec_write(
                                "MATCH (f:Function {id: $fn_id}), (ora:Oracle {id: $oracle_id}) "
                                "MERGE (f)-[r:reads_feed]->(ora) "
                                "SET r.feed_id = $feed_id, r.max_age_guard = $max_age_guard, "
                                "r.conf_guard = $conf_guard, r.staleness_window_ms = $staleness_window_ms;",
                                {
                                    "fn_id": fn_id,
                                    "oracle_id": oracle_id,
                                    "feed_id": feed_id,
                                    "max_age_guard": bool(rf["max_age_guard"]),
                                    "conf_guard": bool(rf["conf_guard"]),
                                    "staleness_window_ms": parsed_staleness,
                                },
                            )
                        except Exception as exc:
                            self._log_populate_error(f"edge_reads_feed:{fn_id}->{oracle_id}", exc)

                    # Edge: takes_cap (PK-only MERGE + normalized cap_type prevents duplicate PK errors)
                    for tc in fn.takes_cap:
                        cap_norm = normalize_cap_type(str(tc["cap_type"]))
                        cap_clean = cap_norm.split("<")[0].split("::")[-1].strip()
                        if not cap_clean:
                            continue
                        cap_id = f"{pkg.name}::{cap_clean}"
                        try:
                            self._exec_write(
                                "MERGE (c:CapObject {id: $id}) SET c.name = $name, c.cap_type = $cap_type;",
                                {"id": cap_id, "name": cap_clean, "cap_type": cap_norm},
                            )
                            self._exec_write(
                                "MATCH (f:Function {id: $fn_id}), (c:CapObject {id: $cap_id}) "
                                "MERGE (f)-[r:takes_cap]->(c) "
                                "SET r.cap_type = $cap_type, r.passed_by_value = $passed_by_value, "
                                "r.stored_in_shared = $stored_in_shared, r.checks_owner_field = $checks_owner_field;",
                                {
                                    "fn_id": fn_id,
                                    "cap_id": cap_id,
                                    "cap_type": cap_norm,
                                    "passed_by_value": bool(tc["passed_by_value"]),
                                    "stored_in_shared": bool(tc["stored_in_shared"]),
                                    "checks_owner_field": bool(tc["checks_owner_field"]),
                                },
                            )
                        except Exception as exc:
                            self._log_populate_error(f"edge_takes_cap:{fn_id}->{cap_id}", exc)

                    # Edge: checks_sender
                    if fn.checks_sender:
                        try:
                            self._exec_write(
                                "MATCH (f:Function {id: $fn_id}), (ctx:TxContext {id: $ctx_id}) "
                                "MERGE (f)-[r:checks_sender]->(ctx) "
                                "SET r.has_check = $has_check, r.uses_gas_sponsor = $uses_gas_sponsor, "
                                "r.validates_tx_effects = $validates_tx_effects, "
                                "r.checks_sender_eq_sponsor = $checks_sender_eq_sponsor;",
                                {
                                    "fn_id": fn_id,
                                    "ctx_id": "tx_context",
                                    "has_check": True,
                                    "uses_gas_sponsor": bool(fn.uses_gas_sponsor),
                                    "validates_tx_effects": bool(fn.validates_tx_effects),
                                    "checks_sender_eq_sponsor": bool(getattr(fn, "checks_sender_eq_sponsor", False)),
                                },
                            )
                        except Exception as exc:
                            self._log_populate_error(f"edge_checks_sender:{fn_id}", exc)

                    # Edge: pinned_to
                    for pt in fn.pinned_types:
                        tt_id = f"type_tag_{pkg.name}_{fn.module}"
                        try:
                            self._exec_write(
                                "MERGE (t:TypeTag {id: $id}) SET t.name = $name;",
                                {"id": tt_id, "name": tt_id},
                            )
                            self._exec_write(
                                "MATCH (f:Function {id: $fn_id}), (t:TypeTag {id: $tt_id}) "
                                "MERGE (f)-[r:pinned_to]->(t) "
                                "SET r.generic_param_idx = $generic_param_idx, "
                                "r.bound_to_pool_type = $bound_to_pool_type, "
                                "r.uses_type_name_get = $uses_type_name_get;",
                                {
                                    "fn_id": fn_id,
                                    "tt_id": tt_id,
                                    "generic_param_idx": 0,
                                    "bound_to_pool_type": bool(pt["bound_to_pool_type"]),
                                    "uses_type_name_get": bool(pt["uses_type_name_get"]),
                                },
                            )
                        except Exception as exc:
                            self._log_populate_error(f"edge_pinned_to:{fn_id}->{tt_id}", exc)

                    # Edge: wraps_object (parsed wrapper_type/inner_type or "" when absent from Move source)
                    for wo in fn.wraps_object:
                        obj_id = f"obj_{pkg.name}_{fn.module}"
                        try:
                            self._exec_write(
                                "MERGE (o:Object {id: $id}) SET o.name = $name;",
                                {"id": obj_id, "name": obj_id},
                            )
                            self._exec_write(
                                "MATCH (f:Function {id: $fn_id}), (o:Object {id: $obj_id}) "
                                "MERGE (f)-[r:wraps_object]->(o) "
                                "SET r.wrapper_type = $wrapper_type, r.inner_type = $inner_type, "
                                "r.verifies_inner_package_id = $verifies_inner_package_id, "
                                "r.verifies_inner_object_id = $verifies_inner_object_id;",
                                {
                                    "fn_id": fn_id,
                                    "obj_id": obj_id,
                                    "wrapper_type": str(wo.get("wrapper_type") or ""),
                                    "inner_type": str(wo.get("inner_type") or ""),
                                    "verifies_inner_package_id": bool(wo.get("verifies_inner_package_id", False)),
                                    "verifies_inner_object_id": bool(wo.get("verifies_inner_object_id", False)),
                                },
                            )
                        except Exception as exc:
                            self._log_populate_error(f"edge_wraps_object:{fn_id}->{obj_id}", exc)

    def run_queries_w1_w10(self) -> Dict[str, Any]:
        """Runs the 10 canonical Cypher queries W1-W10 against Kùzu graph with explicit error reporting."""
        if not self.is_ready:
            err_msg = "Kùzu L2 database is not ready"
            self.last_query_errors = {"_database": err_msg}
            print(f"[Kùzu L2 Query Error] _database: {err_msg}", file=sys.stderr)
            return {"query_errors": dict(self.last_query_errors)}

        results: Dict[str, Any] = {}
        query_errors: Dict[str, str] = {}

        queries = {
            "W1_UNCHECKED_SHARED_OBJECT": (
                "MATCH (f:Function)-[:writes_shared]->(o:SharedObject) "
                "WHERE f.is_entry_or_public = true AND NOT (f)-[:checks_sender]->() AND NOT (f)-[:takes_cap]->() "
                "RETURN f.id, f.name, o.name;"
            ),
            "W2_VERSION_SKEW": (
                "MATCH (p_new:Package)-[:upgraded_from]->(p_old:Package), (p_old)-[:CONTAINS]->(f:Function), (f)-[:writes_shared]->(o:SharedObject) "
                "WHERE NOT (f)-[:guards]->(o) "
                "RETURN f.id, p_new.name, p_old.name, o.name;"
            ),
            "W3_ROUNDING_FARM": (
                "MATCH (f1:Function)-[:writes_shared]->(o:SharedObject), (f2:Function)-[:writes_shared]->(o:SharedObject) "
                "WHERE f1.rounding_dir = f2.rounding_dir AND f1.scale_factor <> f2.scale_factor "
                "RETURN f1.id, f2.id, o.name;"
            ),
            "W4_LAG_WINDOW_BREAKER": (
                "MATCH (f:Function)-[e:reads_feed]->(ora:Oracle) "
                "WHERE e.max_age_guard = false OR (ora.tau_keeper > 0 AND e.staleness_window_ms > ora.tau_keeper) "
                "RETURN f.id, ora.name, e.staleness_window_ms;"
            ),
            "W5_SHARE_INFLATION": (
                "MATCH (f:Function)-[:writes_shared]->(p:SharedObject) "
                "WHERE f.mints_shares = true AND p.virtual_offset_shares = 0 AND p.allows_direct_balance_join = true "
                "RETURN f.id, p.name;"
            ),
            "W6_CAPABILITY_LEAK": (
                "MATCH (f:Function)-[e:takes_cap]->(c:CapObject) "
                "WHERE e.stored_in_shared = true AND e.checks_owner_field = false "
                "RETURN f.id, c.name, e.cap_type;"
            ),
            "W7_SPONSORED_TX_ASSUMPTION": (
                "MATCH (f:Function)-[e:checks_sender]->(ctx:TxContext) "
                "WHERE e.uses_gas_sponsor = true AND e.validates_tx_effects = false "
                "RETURN f.id, ctx.name;"
            ),
            "W8_TYPE_CONFUSION": (
                "MATCH (f:Function)-[e:pinned_to]->(t:TypeTag) "
                "WHERE e.bound_to_pool_type = false AND e.uses_type_name_get = true "
                "RETURN f.id, t.name;"
            ),
            "W9_DYNAMIC_FIELD_COLLISION": (
                "MATCH (f:Function)-[e:writes_shared]->(d:SharedObject) "
                "WHERE e.user_controlled_key = true AND e.has_domain_prefix = false "
                "RETURN f.id, d.name;"
            ),
            "W10_OBJECT_WRAPPING_UNVERIFIED": (
                "MATCH (f:Function)-[e:wraps_object]->(o:Object) "
                "WHERE e.verifies_inner_object_id = false "
                "RETURN f.id, o.name;"
            ),
        }

        if self.schema_valid:
            # W2's CPG query requires package-to-function membership; preserve the
            # concrete relationship instead of fabricating a name-based fallback.
            queries["W2_VERSION_SKEW"] = (
                "MATCH (p_new:Package)-[:upgraded_from]->(p_old:Package), "
                "(p_old)-[:CONTAINS]->(f:Function)-[:writes_shared]->(o:SharedObject) "
                "WHERE NOT (f)-[:guards]->(o) "
                "RETURN f.id, p_new.name, p_old.name, o.name;"
            )

        if not self.schema_valid:
            drift_msg = (
                f"SchemaDriftError: Kùzu L2 schema mismatch ({len(self.schema_errors)} issues): "
                + "; ".join(self.schema_errors[:3])
            )
            print(f"[Kùzu L2 Query Error] {drift_msg}", file=sys.stderr)
            for q_id, q_cypher in queries.items():
                query_errors[q_id] = drift_msg
                results[q_id] = {
                    "cypher": q_cypher,
                    "hit_count": 0,
                    "hits": [],
                    "error": drift_msg,
                }
            results["query_errors"] = query_errors
            self.last_query_errors = dict(query_errors)
            return results

        def _read_page(cypher: str) -> Tuple[int, List[List[str]], Optional[str]]:
            # Stream and count every row; keep only a deterministic smallest page.
            count = 0
            page: List[Tuple[str, ...]] = []
            result = None
            error: Optional[str] = None
            page_bytes = 0
            try:
                result = self.conn.execute(cypher)
                while result.has_next():
                    row = tuple(str(col) for col in result.get_next())
                    if sum(len(col.encode("utf-8")) for col in row) > KUZU_INDEX_MAX_VALUE_BYTES:
                        raise ValueError("Kuzu query row exceeds per-row byte cap")
                    count += 1
                    if len(page) < KUZU_QUERY_PAGE_ROWS:
                        page.append(row)
                        page_bytes += sum(len(col.encode("utf-8")) for col in row)
                        if len(page) == KUZU_QUERY_PAGE_ROWS:
                            page.sort()
                    elif row < page[-1]:
                        page_bytes -= sum(len(col.encode("utf-8")) for col in page[-1])
                        page[-1] = row
                        page_bytes += sum(len(col.encode("utf-8")) for col in row)
                        page.sort()
                    if page_bytes > KUZU_QUERY_PAGE_ROWS * KUZU_INDEX_MAX_VALUE_BYTES:
                        raise ValueError("Kuzu query page exceeds byte cap")
            except Exception as exc:
                error = f"{exc.__class__.__name__}: {exc}"
                page.clear()  # Never expose partial rows as complete evidence.
            finally:
                if result is not None and hasattr(result, "close"):
                    try:
                        result.close()
                    except Exception:
                        pass
            return count, [list(row) for row in sorted(page)], error

        for q_id, q_cypher in queries.items():
            hit_count, hits, err_msg = _read_page(q_cypher)
            if err_msg:
                query_errors[q_id] = err_msg
                print(f"[Kuzu L2 Query Error] {q_id}: {err_msg}", file=sys.stderr)
            results[q_id] = {
                "cypher": q_cypher,
                "hit_count": hit_count,
                "hits": hits,
                "hits_truncated": hit_count > len(hits),
                "hits_page_size": len(hits),
                "query_complete": err_msg is None,
                "error": err_msg,
            }

        # W11 is a source-visibility hint, not a witness.
        w11_count, w11_hits, w11_error = _read_page(
            "MATCH (f:Function) WHERE f.is_entry_or_public = true "
            "RETURN f.id, f.name, f.pkg, f.module;"
        )
        if w11_error:
            query_errors["W11_PUBLIC_PACKAGE_ENTRY"] = w11_error
            print(f"[Kuzu L2 Query Error] W11_PUBLIC_PACKAGE_ENTRY: {w11_error}", file=sys.stderr)
        results["W11_PUBLIC_PACKAGE_ENTRY"] = {
            "cypher": "MATCH entry_or_public functions (structural hint only)",
            "hit_count": w11_count,
            "hits": w11_hits,
            "hits_truncated": w11_count > len(w11_hits),
            "hits_page_size": len(w11_hits),
            "query_complete": w11_error is None,
            "error": w11_error,
            "evidence_class": "static_structural_hint",
        }

        results["query_errors"] = query_errors
        self.last_query_errors = dict(query_errors)
        return results

    def get_edge_breakdown(self) -> Dict[str, int]:
        """Counts REAL L2 edges per expected (src_label, rel, dst_label) tuple, never legacy kuzu_cpg edges."""
        breakdown: Dict[str, int] = {et: 0 for et in EXPECTED_L2_REL_SCHEMAS}
        if not self.is_ready or self.conn is None:
            return breakdown
        for et, (src_lbl, dst_lbl, _props) in EXPECTED_L2_REL_SCHEMAS.items():
            res = None
            try:
                res = self.conn.execute(f"MATCH (:{src_lbl})-[e:{et}]->(:{dst_lbl}) RETURN count(e);")
                if res.has_next():
                    breakdown[et] = int(res.get_next()[0])
            except Exception:
                breakdown[et] = 0
            finally:
                if res is not None and hasattr(res, "close"):
                    try:
                        res.close()
                    except Exception:
                        pass
        return breakdown

    def get_counts(self) -> Tuple[int, int]:
        """Returns (l2_node_count, l2_edge_count) restricted strictly to L2 node & typed L2 edge tables."""
        if not self.is_ready or self.conn is None:
            return (0, 0)
        nodes = 0
        for nt in EXPECTED_L2_NODE_SCHEMAS:
            res = None
            try:
                res = self.conn.execute(f"MATCH (n:{nt}) RETURN count(n);")
                if res.has_next():
                    nodes += int(res.get_next()[0])
            except Exception:
                pass
            finally:
                if res is not None and hasattr(res, "close"):
                    try:
                        res.close()
                    except Exception:
                        pass

        edges = sum(self.get_edge_breakdown().values())
        return nodes, edges


class MoveArithmeticPreFilter:
    """Mathematical Pre-Filter Models (M1-M8 / P1-P8) for Move DeFi Invariants."""

    @staticmethod
    def audit_package(pkg: MovePackageInfo) -> List[Dict[str, Any]]:
        findings = []

        for mod_name, funcs in pkg.modules.items():
            for fn in funcs:
                body = fn.raw_body

                # P1: Asymmetric Rounding (div_down vs div_up, truncation delta k >= L * 2^-64)
                if re.search(r"/\s*([A-Za-z0-9_]+)", body) and ("div_up" in body or "round_up" in body):
                    findings.append({
                        "rule": "P1_ASYMMETRIC_ROUNDING",
                        "model": "M2",
                        "target": fn.id,
                        "line": fn.line_no,
                        "severity": "HIGH",
                        "description": "Asymmetric rounding direction found in swap/deposit path. Potential fee/lp truncation drain.",
                        "formula": "e = sum((a_i * b_i) mod d) / d > 0",
                    })

                # P2: U256 Cast Truncation ((x * y as u64) before shift >> 64)
                if re.search(r"\(\s*[^)]+\s+as\s+u64\s*\)\s*>>\s*64|\(\s*[^)]+\s+as\s+u64\s*\)\s*<<|\(\s*[^)]+\*\s*[^)]+\s+as\s+u64\s*\)", body):
                    findings.append({
                        "rule": "P2_U256_CAST_TRUNCATION",
                        "model": "M8",
                        "target": fn.id,
                        "line": fn.line_no,
                        "severity": "CRITICAL",
                        "description": "U256/U128 downcast to u64 occurs before shift or scaling, silently dropping high bits.",
                        "formula": "(x * y as u64) >> 64 truncates MSB before fixed-point resolution",
                    })

                # P3: Compound Interest Drift (linear Taylor approximation vs exact Ray math)
                if re.search(r"rate\s*\*\s*(?:delta_time|dt|time_delta)", body) and not re.search(r"compound|exp|pow|ray_mul", body):
                    findings.append({
                        "rule": "P3_COMPOUND_INTEREST_DRIFT",
                        "model": "M8",
                        "target": fn.id,
                        "line": fn.line_no,
                        "severity": "MEDIUM",
                        "description": "Linear interest accrual (rate * dt) drifts from exponential compounding over large delta_time.",
                        "formula": "idx(t) = idx(t0) * (1 + rate)^dt vs idx(t0) * (1 + rate * dt)",
                    })

                # P4: Oracle Scaling (decimal conversion before multiplication)
                if re.search(r"/\s*(?:1000|1000000|100000000|10\s*\^\s*decimals|scale)\s*\*", body):
                    findings.append({
                        "rule": "P4_ORACLE_SCALING_ORDER",
                        "model": "M1",
                        "target": fn.id,
                        "line": fn.line_no,
                        "severity": "HIGH",
                        "description": "Decimal scaling division precedes multiplication in oracle normalization, losing precision.",
                        "formula": "(price / scale) * amount drops (price % scale) * amount decimals",
                    })

                # P5: LP-Share Inflation (first depositor without MINIMUM_LIQUIDITY)
                if fn.mints_shares and not re.search(r"MINIMUM_LIQUIDITY|dead_shares|virtual_shares|offset", body):
                    findings.append({
                        "rule": "P5_LP_SHARE_INFLATION",
                        "model": "M3",
                        "target": fn.id,
                        "line": fn.line_no,
                        "severity": "CRITICAL",
                        "description": "First depositor mints shares without burned MINIMUM_LIQUIDITY or virtual offset.",
                        "formula": "shares = floor(a * S / (A + D)) vulnerable to donation D when S=0",
                    })

                # P6: Fee Deduction Before/After Swap Invariant
                if re.search(r"fee", body, re.IGNORECASE) and re.search(r"(balance::split|coin::split)", body) and not re.search(r"assert!\s*\([^)]*k", body):
                    findings.append({
                        "rule": "P6_FEE_DEDUCTION_TIMING",
                        "model": "M6",
                        "target": fn.id,
                        "line": fn.line_no,
                        "severity": "MEDIUM",
                        "description": "Fee deduction occurs without explicit invariant verification or net reserve balance closure.",
                        "formula": "sum(in) == sum(out) + fee conservation violated",
                    })

                # P7: Liquidation Bonus > 1 / LLTV (bonus * lltv > 10000)
                if re.search(r"bonus|liquidation_discount", body, re.IGNORECASE) and re.search(r"threshold|lltv", body, re.IGNORECASE):
                    findings.append({
                        "rule": "P7_LIQUIDATION_BONUS_INSOLVENCY",
                        "model": "M7",
                        "target": fn.id,
                        "line": fn.line_no,
                        "severity": "HIGH",
                        "description": "Liquidation incentive parameters must guarantee bonus * LLTV <= 10000 to prevent bad debt cascade.",
                        "formula": "bonus * lltv > 10000 causes net insolvent protocol liquidation",
                    })

                # P8: Bit-Shift Overflow (x << s with s >= 64 or checked_shlw bug)
                if re.search(r"<<\s*(?:64|128|192|s|shift)|shlw", body) and not re.search(r"assert!\s*\([^)]*<\s*64", body):
                    findings.append({
                        "rule": "P8_BIT_SHIFT_OVERFLOW",
                        "model": "M8",
                        "target": fn.id,
                        "line": fn.line_no,
                        "severity": "CRITICAL",
                        "description": "Bit-shift operation without strict upper bound assertion (Cetus checked_shlw class).",
                        "formula": "x << s with s >= 64 wraps or overflows 256-bit accumulator",
                    })

        return findings


class GateDCircuitBreakerMonitor:
    """Gate D: Live Scope-, Policy- and Circuit-Breaker Monitor (zero simulated defaults)."""

    def __init__(self):
        self.thresholds = {
            "tvl_drop_bps": 500,           # 5% TVL drop
            "price_dev_bps": 300,          # 3% oracle deviation
            "cap_transfers_epoch": 0,      # Any admin cap transfer
            "single_tx_outflow_bps": 200,  # 2% single tx pool outflow
        }

    def evaluate_state(self, live_metrics: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Evaluate Gate D circuit-breaker thresholds strictly on real measured telemetry.

        Per AGENTS.md §4.6: when no live probe telemetry is available, report
        `UNKNOWN_NO_LIVE_PROBE` with `telemetry_available=False` rather than fabricated numbers.
        """
        if not isinstance(live_metrics, dict) or not live_metrics:
            return {
                "status": "UNKNOWN_NO_LIVE_PROBE",
                "thresholds": dict(self.thresholds),
                "metrics": {},
                "is_tripped": False,
                "telemetry_available": False,
            }

        def _num(key: str) -> Optional[float]:
            val = live_metrics.get(key)
            if isinstance(val, bool) or val is None:
                return None
            if isinstance(val, (int, float)):
                return float(val)
            return None

        tvl_drop = _num("measured_tvl_drop_bps")
        price_dev = _num("measured_price_dev_bps")
        cap_transfers = _num("measured_cap_transfers")
        outflow = _num("measured_single_tx_outflow_bps")

        if all(m is None for m in (tvl_drop, price_dev, cap_transfers, outflow)):
            return {
                "status": "UNKNOWN_NO_LIVE_PROBE",
                "thresholds": dict(self.thresholds),
                "metrics": dict(live_metrics),
                "is_tripped": False,
                "telemetry_available": False,
            }

        is_tripped = bool(
            (tvl_drop is not None and tvl_drop >= self.thresholds["tvl_drop_bps"])
            or (price_dev is not None and price_dev >= self.thresholds["price_dev_bps"])
            or (cap_transfers is not None and cap_transfers > self.thresholds["cap_transfers_epoch"])
            or (outflow is not None and outflow >= self.thresholds["single_tx_outflow_bps"])
        )

        return {
            "status": "CIRCUIT_BREAKER_ACTIVE" if is_tripped else "NORMAL",
            "thresholds": dict(self.thresholds),
            "metrics": dict(live_metrics),
            "is_tripped": is_tripped,
            "telemetry_available": True,
        }


class DualWitnessBayesFilter:
    """Gate B: 2-Witness Bayes Filter (honestly flags same-source AST/Kùzu echo)."""

    @staticmethod
    def calculate_precision(prior: float = 0.15, sens1: float = 0.90, spec1: float = 0.90, sens2: float = 0.90, spec2: float = 0.90) -> float:
        """
        P(V | E1 and E2) = (P(V) * sens1 * sens2) / (P(V) * sens1 * sens2 + P(~V) * (1-spec1) * (1-spec2))
        """
        p_v = prior
        p_not_v = 1.0 - prior
        p_e1_e2_given_v = sens1 * sens2
        p_e1_e2_given_not_v = (1.0 - spec1) * (1.0 - spec2)

        numerator = p_v * p_e1_e2_given_v
        denominator = numerator + (p_not_v * p_e1_e2_given_not_v)
        return numerator / denominator if denominator > 0 else 0.0

    _ORTHOGONAL_VERIFIER_TAGS: Tuple[str, ...] = (
        "smt",
        "z3",
        "cvc5",
        "movy",
        "prover",
        "sui_prover",
        "sui-prover",
        "move_prover",
        "move-prover",
        "skry",
        "revela",
        "parallax",
        "certora",
    )

    @classmethod
    def _has_orthogonal_verifier_witness(
        cls,
        fn_id: str,
        mf: Dict[str, Any],
        independent_witness: bool = False,
        orthogonal_witnesses: Optional[Any] = None,
    ) -> bool:
        """Return True iff a second orthogonal verifier witness (SMT/Movy/Prover/Skry/Revela/PARALLAX) exists alongside AST."""
        if mf.get("independent_witness") is False or mf.get("independent_witnesses") is False:
            return False
        if independent_witness or mf.get("independent_witness") is True or mf.get("independent_witnesses") is True:
            return True

        for flag_key in (
            "smt_witness",
            "movy_witness",
            "prover_witness",
            "skry_witness",
            "revela_witness",
            "parallax_witness",
        ):
            val = mf.get(flag_key)
            if val is True or (isinstance(val, (str, dict, list)) and bool(val)):
                return True

        for key in (
            "orthogonal_witness",
            "verifier_witness",
            "second_witness",
            "witness_2_source",
            "solver_family",
            "verifier",
            "framework",
        ):
            raw_val = mf.get(key)
            if isinstance(raw_val, dict) and raw_val:
                tag_str = json.dumps(raw_val).lower()
                if any(tag in tag_str for tag in cls._ORTHOGONAL_VERIFIER_TAGS):
                    return True
            elif isinstance(raw_val, str) and raw_val.strip():
                low = raw_val.strip().lower()
                if any(tag in low for tag in cls._ORTHOGONAL_VERIFIER_TAGS):
                    return True

        if orthogonal_witnesses:
            fn_short = fn_id.split("::")[-1] if "::" in fn_id else fn_id
            mod_fn = "::".join(fn_id.split("::")[-2:]) if fn_id.count("::") >= 2 else fn_id
            lookup_keys = {fn_id, mod_fn, fn_short}
            if isinstance(orthogonal_witnesses, dict):
                for lk in lookup_keys:
                    if lk in orthogonal_witnesses and orthogonal_witnesses[lk]:
                        w_val = orthogonal_witnesses[lk]
                        if w_val is True:
                            return True
                        w_str = json.dumps(w_val).lower() if not isinstance(w_val, str) else w_val.lower()
                        if any(tag in w_str for tag in cls._ORTHOGONAL_VERIFIER_TAGS):
                            return True
            elif isinstance(orthogonal_witnesses, (set, list, tuple)):
                for item in orthogonal_witnesses:
                    if isinstance(item, str) and item in lookup_keys:
                        return True
                    if isinstance(item, dict):
                        tgt = str(item.get("target") or item.get("fn") or item.get("function") or "")
                        if tgt and tgt in lookup_keys:
                            return True

        return False

    @classmethod
    def filter_candidates(
        cls,
        w_hits: Dict[str, Any],
        m_findings: List[Dict[str, Any]],
        independent_witness: bool = False,
        graph: Optional["KuzuL2Graph"] = None,
        orthogonal_witnesses: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        """Cross-reference Kùzu W1-W10 hits with P1-P8 arithmetic heuristics.

        When `independent_witness=False` (default, because both W1-W10 and P1-P8 derive from
        the same MoveAstParser regex AST), candidates without a second orthogonal verifier witness
        (e.g. SMT/Movy/Prover/Skry/Revela) are explicitly marked `same_source_echo=True`,
        `independent_witnesses=False`, `bayes_precision=None`, and `meets_gate_b=False`.
        """
        verified = []
        base_precision = round(cls.calculate_precision(), 4)
        # Query errors mean the graph search is incomplete. Truncated report
        # pages are continued only when a concrete target list is available.
        if w_hits.get("query_errors"):
            return []
        required_queries = set(_W_QUERY_TO_RELATION) | {"W11_PUBLIC_PACKAGE_ENTRY"}
        for query_id in required_queries:
            result = w_hits.get(query_id)
            if not isinstance(result, dict) or result.get("error"):
                return []
            if not result.get("hits_truncated") and len(result.get("hits", [])) != result.get("hit_count"):
                return []
            if result.get("query_complete") is not True:
                return []

        # Group arithmetic findings by function target
        m_by_target: Dict[str, List[Dict[str, Any]]] = {}
        for mf in m_findings:
            tgt = mf["target"]
            m_by_target.setdefault(tgt, []).append(mf)

        # Query pages are incomplete. An open graph allows a complete streamed
        # continuation filtered against the arithmetic targets; otherwise fail
        # closed instead of treating missing page rows as negative evidence.
        if any(isinstance(v, dict) and v.get("hits_truncated") for v in w_hits.values()):
            if graph is None:
                return []
            if not graph.is_ready or graph.conn is None:
                return []
            completed = {}
            for w_id, data in w_hits.items():
                if w_id == "query_errors" or not isinstance(data, dict):
                    continue
                if not data.get("hits_truncated"):
                    completed[w_id] = data
                    continue
                query = data.get("cypher")
                if w_id == "W11_PUBLIC_PACKAGE_ENTRY":
                    query = ("MATCH (f:Function) WHERE f.is_entry_or_public = true "
                             "RETURN f.id, f.name, f.pkg, f.module;")
                if not query:
                    return []
                rows = []
                try:
                    cursor = graph.conn.execute(query)
                except Exception:
                    return []
                count = 0
                close_failed = False
                try:
                    while cursor.has_next():
                        row = cursor.get_next()
                        count += 1
                        if row and str(row[0]) in m_by_target:
                            rows.append([str(x) for x in row])
                except Exception:
                    return []
                finally:
                    if hasattr(cursor, "close"):
                        try:
                            cursor.close()
                        except Exception:
                            close_failed = True
                if close_failed or count != data.get("hit_count"):
                    return []
                completed[w_id] = {**data, "hits": rows}
            w_hits = completed
        for w_id, w_data in w_hits.items():
            if w_id == "query_errors" or not isinstance(w_data, dict):
                continue
            for hit in w_data.get("hits", []):
                fn_id = hit[0] if len(hit) > 0 else ""
                if fn_id in m_by_target:
                    for mf in m_by_target[fn_id]:
                        cand_independent = cls._has_orthogonal_verifier_witness(
                            fn_id,
                            mf,
                            independent_witness=independent_witness,
                            orthogonal_witnesses=orthogonal_witnesses,
                        )
                        precision = base_precision if cand_independent else None
                        verified.append({
                            "candidate_id": f"CAND-{w_id}-{mf['rule']}",
                            "target": fn_id,
                            "witness_1_graph_path": w_id,
                            "witness_2_arithmetic_model": mf["rule"],
                            "same_source_echo": not cand_independent,
                            "independent_witnesses": bool(cand_independent),
                            "bayes_precision": precision,
                            "meets_gate_b": bool(cand_independent and precision is not None and precision >= 0.9346),
                            "details": mf,
                        })

        return verified


_W_QUERY_TO_RELATION: Dict[str, str] = {
    "W1_UNCHECKED_SHARED_OBJECT": "writes_shared",
    "W2_VERSION_SKEW": "upgraded_from",
    "W3_ROUNDING_FARM": "writes_shared",
    "W4_LAG_WINDOW_BREAKER": "reads_feed",
    "W5_SHARE_INFLATION": "writes_shared",
    "W6_CAPABILITY_LEAK": "takes_cap",
    "W7_SPONSORED_TX_ASSUMPTION": "checks_sender",
    "W8_TYPE_CONFUSION": "pinned_to",
    "W9_DYNAMIC_FIELD_COLLISION": "writes_shared",
    "W10_OBJECT_WRAPPING_UNVERIFIED": "wraps_object",
}


class StrategyPivotGuard:
    """
    Erkennt stagnierende Movy-Targets und rotiert deterministisch die Strategie.
    Triggert wenn: executions >= PIVOT_MIN_EXECS AND abort_rate > PIVOT_ABORT_THRESH AND coverage_hits <= PIVOT_MAX_HITS
    """

    PIVOT_MIN_EXECS = 1000
    PIVOT_ABORT_THRESH = 0.95
    PIVOT_MAX_HITS = 5
    PIVOT_STRATEGIES = [
        {"flags": ["--include-functions", "swap,borrow,flash"], "label": "fn-filter-swap-borrow"},
        {"flags": ["--exclude-functions", "admin,upgrade,migrate"], "label": "fn-filter-no-admin"},
        {"flags": ["--trace-movy-init"], "label": "trace-init"},
        {"flags": ["--seed-inject-z3"], "label": "z3-seed-inject"},
    ]

    def should_pivot(self, executions: int, abort_rate: float, coverage_hits: int) -> bool:
        """Return True when a Movy target exhibits high abort rate and stagnant coverage."""
        return (
            int(executions) >= self.PIVOT_MIN_EXECS
            and float(abort_rate) > self.PIVOT_ABORT_THRESH
            and int(coverage_hits) <= self.PIVOT_MAX_HITS
        )

    def get_next_strategy(self, pivot_count: int) -> Dict[str, Any]:
        """Deterministically select the next Movy CLI flag rotation for pivot_count."""
        entry = self.PIVOT_STRATEGIES[int(pivot_count) % len(self.PIVOT_STRATEGIES)]
        return {"flags": list(entry["flags"]), "label": str(entry["label"])}

    @staticmethod
    def _resolve_contained_ipc_path(ipc_root: str, filename: str) -> pathlib.Path:
        """Resolve filename inside ipc_root while blocking path traversal (S8707)."""
        if not filename or os.path.basename(filename) != filename or ".." in filename:
            raise ValueError(f"Path traversal blocked: {filename}")
        ipc = pathlib.Path(ipc_root).resolve()
        pivot_file = (ipc / filename).resolve()
        try:
            pivot_file.relative_to(ipc)
        except ValueError as exc:
            raise ValueError(f"Path traversal blocked: {pivot_file}") from exc
        return pivot_file

    def emit_pivot_event(
        self,
        target: str,
        old_strategy: str,
        new_strategy: str,
        ipc_root: str,
        *,
        executions: int = 0,
        abort_rate: float = 0.0,
        coverage_hits: int = 0,
        strategy_flags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Schreibt strategy_pivot Event in IPC-Datei (kein path-traversal, S8707-safe)."""
        pivot_file = self._resolve_contained_ipc_path(ipc_root, "strategy_pivots.jsonl")
        pivot_file.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "ts": time.time(),
            "target": str(target),
            "old_strategy": str(old_strategy),
            "new_strategy": str(new_strategy),
            "flags": list(strategy_flags or []),
            "executions": int(executions),
            "abort_rate": round(float(abort_rate), 6),
            "coverage_hits": int(coverage_hits),
            "type": "strategy_pivot",
        }
        with open(pivot_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
        return event


class RamGuard:
    """Prüft /proc/meminfo MemAvailable vor Worker-Spawn. Linux-only (kein Windows /proc)."""

    DEFAULT_MIN_AVAIL_MB = 8192
    DEFAULT_MAX_WORKERS = 12 if ((os.cpu_count() or 8) >= 12 and (os.path.isdir("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1")) else 6

    def available_ram_mb(self, meminfo_path: str = "/proc/meminfo") -> int:
        """Liest /proc/meminfo MemAvailable (stdlib only, kein subprocess)."""
        try:
            with open(meminfo_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) // 1024
        except (OSError, ValueError, IndexError):
            pass
        return 99999  # Windows/kein /proc → kein Block

    def can_spawn_worker(
        self, current_workers: int, meminfo_path: str = "/proc/meminfo"
    ) -> Tuple[bool, str]:
        """Return (allowed, reason) enforcing worker cap and MemAvailable >= min_avail_mb."""
        max_workers = int(os.environ.get("SHADOW_MAX_MOVY_WORKERS", self.DEFAULT_MAX_WORKERS))
        min_avail = int(os.environ.get("SHADOW_MIN_RAM_MB", self.DEFAULT_MIN_AVAIL_MB))
        avail = self.available_ram_mb(meminfo_path=meminfo_path)
        if int(current_workers) >= max_workers:
            return False, f"worker_cap ({current_workers}/{max_workers})"
        if avail < min_avail:
            return False, f"ram_pressure ({avail}MB available < {min_avail}MB required)"
        return True, "ok"


class MovyOfflineEngine:
    """Master Orchestrator for Movy Offline Engine (L0-L9) with hash-gated staging swap & lock-free JSON IPC."""

    _KNOWLEDGE_MAP_CACHE: Dict[str, Dict[str, Any]] = {}

    def __init__(
        self,
        workdir: Optional[str] = None,
        kuzu_db_path: Optional[str] = None,
        kuzu_cpg_db_path: Optional[str] = None,
        shm_dir: Optional[str] = None,
        ipc_dir: Optional[str] = None,
        search_paths: Optional[List[str]] = None,
        include_defensive_audit: bool = False,
        run_movy_campaigns: bool = True,
        harvest_artifact_paths: Optional[List[str]] = None,
        max_campaign_targets: int = int(os.environ.get("SHADOW_MAX_CAMPAIGN_TARGETS", "17")),
        knowledge_stores_dir: Optional[str] = None,
        sophia_db_path: Optional[str] = None,
        cognee_feedback_path: Optional[str] = None,
        movy_runs_dir: Optional[str] = None,
        memory_dir: Optional[str] = None,
        ladybug_db_path: Optional[str] = None,
    ):
        self.workdir = workdir or ENGINE_WORKDIR
        self.kuzu_db_path = kuzu_db_path or (
            os.path.join(self.workdir, "kuzu_l2_db") if workdir else KUZU_DB_PATH
        )
        self.kuzu_cpg_db_path = kuzu_cpg_db_path or os.path.join(self.workdir, "kuzu_cpg.db")
        self.findings_dir = os.path.join(self.workdir, "findings")
        self.static_reports_dir = os.path.join(self.workdir, "static_analysis_reports")
        self.runs_dir = os.path.join(self.workdir, "runs")
        self.state_json_path = os.path.join(self.workdir, "kuzu_l2_state.json")
        self.shm_dir = ipc_dir or shm_dir or SHM_DIR
        self.oracles_dir = os.path.join(self.shm_dir, "oracles")
        self.grounded_smt_queue_dir = os.path.join(self.shm_dir, "grounded_smt_queue")
        self.synthetic_hypothesis_queue_dir = os.path.join(self.shm_dir, "synthetic_hypothesis_queue")
        self.movy_status_json = os.path.join(self.shm_dir, "movy_l0_l9_status.json")
        self.kuzu_summary_json = os.path.join(self.shm_dir, "kuzu_l2_summary.json")
        self.kuzu_w1_w10_index_json = os.path.join(self.shm_dir, "kuzu_l2_w1_w10_index.json")
        self.ipc_bus_db_path = os.path.join(self.shm_dir, "shadow_ipc_bus.sqlite3")
        self.leontief_atlas_priors_arrow = os.path.join(self.shm_dir, "leontief_atlas_priors.arrow")
        self.cognee_penalties_arrow = os.path.join(self.shm_dir, "cognee_ucb_penalties.arrow")
        self.search_paths = list(search_paths) if search_paths is not None else list(PACKAGE_SEARCH_PATHS)
        self.include_defensive_audit = bool(include_defensive_audit)
        self.run_movy_campaigns = bool(run_movy_campaigns)
        self.harvest_artifact_paths = list(harvest_artifact_paths) if harvest_artifact_paths is not None else []
        configured_memory_dir = str(memory_dir or os.environ.get("SHADOW_MEMORY_DIR") or "").strip()
        configured_analysis_dir = str(os.environ.get("SHADOW_MOVY_ANALYSIS_DIR") or "").strip()
        self.memory_dir = os.path.abspath(configured_memory_dir) if configured_memory_dir else None
        self.movy_analysis_dir = os.path.abspath(configured_analysis_dir) if configured_analysis_dir else None
        graph_memory_dir = self.memory_dir or os.path.join(_DEFAULT_DATA_ROOT, "memory")
        self.graph_sources = resolve_ladybug_first_sources(graph_memory_dir, self.shm_dir)
        self.ladybug_db_path = ladybug_db_path or str(self.graph_sources["ladybug_db_path"])
        self.source_backend = self.graph_sources["source_backend"]
        self.ladybug_cpg_projection_arrow = os.path.join(self.shm_dir, "lbug_cpg_projection.arrow")
        self.ladybug_l2_arrow = os.path.join(self.shm_dir, "lbug_l2_w1_w10.arrow")
        self.max_campaign_targets = max(1, int(max_campaign_targets))
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.repo_root = repo_root
        self.knowledge_stores_dir = knowledge_stores_dir or os.path.join(repo_root, "data", "knowledge_stores")
        self.sophia_db_path = sophia_db_path
        self.cognee_feedback_path = cognee_feedback_path
        if movy_runs_dir:
            self.movy_runs_dir = movy_runs_dir
        else:
            resolved_runs = resolve_movy_runs_dir(repo_root)
            self.movy_runs_dir = resolved_runs if os.path.isdir(resolved_runs) else os.path.join(self.workdir, "movy_runs")

        self.packages: List[MovePackageInfo] = []
        self.kuzu_graph = KuzuL2Graph(db_path=self.kuzu_db_path)
        self.breaker = GateDCircuitBreakerMonitor()
        self.strategy_pivot_guard = StrategyPivotGuard()
        self.ram_guard = RamGuard()
        self.movy_bin = "/usr/local/bin/movy" if os.path.exists("/usr/local/bin/movy") else "movy"
        self.cycle = 0

        os.makedirs(self.workdir, exist_ok=True)
        os.makedirs(self.findings_dir, exist_ok=True)
        os.makedirs(self.static_reports_dir, exist_ok=True)
        os.makedirs(self.runs_dir, exist_ok=True)
        os.makedirs(self.shm_dir, exist_ok=True)
        os.makedirs(self.oracles_dir, exist_ok=True)
        os.makedirs(self.grounded_smt_queue_dir, exist_ok=True)
        os.makedirs(self.synthetic_hypothesis_queue_dir, exist_ok=True)

    @staticmethod
    def _atomic_write_text(target_path: str, content: str) -> None:
        parent = os.path.dirname(os.path.abspath(target_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp_path = f"{target_path}.{os.getpid()}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_path, target_path)

    def load_five_knowledge_stores_and_domain_patterns(self, cycle: Optional[int] = None) -> Dict[str, Any]:
        """Load the 5 knowledge stores (`codewissen`, `dokuwissen`, `graphwissen`, `laufzeitwissen`, `verifikationswissen`)
        via `scripts/indexing/codewissen_static_map.py` (`map_codewissen`) + JSONL/JSON readers and the 101 domain patterns.
        """
        from pathlib import Path

        eff_cycle = int(self.cycle if cycle is None else cycle)
        repo_root = Path(self.repo_root)
        cache_key = os.path.abspath(self.knowledge_stores_dir)
        cached = self._KNOWLEDGE_MAP_CACHE.get(cache_key)
        if cached is not None:
            out_cached = dict(cached)
            try:
                from scripts.movy_dual_solver_sync_orchestrator import load_supplemental_corpus_and_mission_sources
                out_cached["supplemental_sources"] = load_supplemental_corpus_and_mission_sources(
                    workspace_dir=repo_root,
                    cycle=eff_cycle,
                )
            except Exception as exc:
                out_cached["supplemental_sources"] = {"stats": {}, "error": str(exc)}
            return out_cached

        stores_root = Path(self.knowledge_stores_dir)
        stores_info: Dict[str, Dict[str, Any]] = {}
        stores_loaded: List[str] = []
        store_priors: List[Dict[str, Any]] = []
        for store_name in ("codewissen", "dokuwissen", "graphwissen", "laufzeitwissen", "verifikationswissen"):
            manifest_path = stores_root / store_name / "STORE_MANIFEST.json"
            if not manifest_path.is_file():
                continue
            try:
                raw = manifest_path.read_bytes()
                manifest = json.loads(raw)
                if not isinstance(manifest, dict) or manifest.get("store_name") != store_name:
                    continue
                store_priors.append({
                    "store_id": store_name, "evidence_level": "E1_PRIOR",
                    "role": "CALIBRATION_REFERENCE", "source": str(manifest_path),
                    "manifest_sha256": hashlib.sha256(raw).hexdigest(),
                    "description": str(manifest.get("description") or ""),
                    "files": [str(item.get("filename")) for item in manifest.get("files", [])
                              if isinstance(item, dict) and item.get("filename")],
                    "usage": ["target_prioritization", "invariant_hints"],
                    "cycle": eff_cycle,
                })
            except (OSError, ValueError, TypeError):
                continue

        # 1. Store 1: codewissen via scripts/indexing/codewissen_static_map.py (`map_codewissen`)
        codewissen_dir = stores_root / "codewissen"
        codewissen_summary: Dict[str, Any] = {"modules_count": 0, "functions_count": 0, "edges_count": 0, "source_sha256": {}}
        if codewissen_dir.is_dir():
            try:
                from scripts.indexing.codewissen_static_map import map_codewissen
                cw_proj = map_codewissen(codewissen_dir)
                codewissen_summary = {
                    "modules_count": len(cw_proj.get("modules", [])),
                    "functions_count": len(cw_proj.get("functions", [])),
                    "edges_count": len(cw_proj.get("edges", [])),
                    "source_sha256": dict(cw_proj.get("source_sha256", {})),
                    "sample_modules": cw_proj.get("modules", [])[:10],
                }
            except Exception as exc:
                codewissen_summary["error"] = str(exc)
            stores_loaded.append("codewissen")
            stores_info["codewissen"] = codewissen_summary

        # 2. Store 2: dokuwissen (94 catalog patterns + 7 domain_sources = 101 domain patterns)
        dokuwissen_dir = stores_root / "dokuwissen"
        domain_patterns: List[Dict[str, Any]] = []
        cat_path = dokuwissen_dir / "advanced_domain_catalog.json"
        if not cat_path.is_file():
            cat_path = repo_root / "data" / "knowledge" / "advanced_domain_catalog.json"
        if cat_path.is_file():
            try:
                cat_data = json.loads(cat_path.read_text(encoding="utf-8"))
                for pat in cat_data.get("patterns", []):
                    if isinstance(pat, dict):
                        domain_patterns.append(pat)
            except Exception:
                pass
        domain_sources_dir = repo_root / "data" / "knowledge" / "domain_sources"
        if domain_sources_dir.is_dir():
            for ds_file in sorted(domain_sources_dir.glob("0[1-7]_*.json")):
                try:
                    ds_data = json.loads(ds_file.read_text(encoding="utf-8"))
                    if isinstance(ds_data, dict):
                        domain_patterns.append({
                            "pattern_id": f"DOM-SRC-{ds_file.stem.upper()}",
                            "pattern_code": f"DOM-SRC-{ds_file.stem[:18].upper()}",
                            "title": str(ds_data.get("source_name") or ds_data.get("title") or ds_file.stem),
                            "entry_protocol": "Multi_Protocol_Sui",
                            "module_name": ds_file.stem,
                            "function_name": "benchmark_ground_truth",
                            "severity": "HIGH",
                            "source_file": ds_file.name,
                        })
                except Exception:
                    pass
        if dokuwissen_dir.is_dir() or domain_patterns:
            stores_loaded.append("dokuwissen")
            stores_info["dokuwissen"] = {
                "domain_patterns_count": len(domain_patterns),
                "catalog_path": str(cat_path),
            }

        # 3. Store 3: graphwissen (`dual_graph_and_373k_manifest.json`)
        graphwissen_dir = stores_root / "graphwissen"
        graphwissen_manifest: Dict[str, Any] = {}
        gw_man_path = graphwissen_dir / "dual_graph_and_373k_manifest.json"
        if gw_man_path.is_file():
            try:
                graphwissen_manifest = json.loads(gw_man_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        if graphwissen_dir.is_dir() or graphwissen_manifest:
            stores_loaded.append("graphwissen")
            stores_info["graphwissen"] = {
                "canonical_protocols_count": len(graphwissen_manifest.get("canonical_protocols_14", [])),
                "canonical_oracles_count": len(graphwissen_manifest.get("canonical_oracles_4", [])),
                "manifest": graphwissen_manifest,
            }

        # 4. Store 4: laufzeitwissen (`kb3_laufzeitwissen_live.jsonl` & `parallax_open_zerodays_replay_evidence.json`)
        laufzeit_dir = stores_root / "laufzeitwissen"
        laufzeit_rows: List[Dict[str, Any]] = []
        kb3_jsonl = laufzeit_dir / "kb3_laufzeitwissen_live.jsonl"
        if kb3_jsonl.is_file():
            try:
                for line in kb3_jsonl.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        rec = json.loads(line)
                        if isinstance(rec, dict):
                            laufzeit_rows.append(rec)
            except Exception:
                pass
        if laufzeit_dir.is_dir() or laufzeit_rows:
            stores_loaded.append("laufzeitwissen")
            stores_info["laufzeitwissen"] = {
                "jsonl_records_count": len(laufzeit_rows),
                "latest_epoch": laufzeit_rows[0].get("epoch") if laufzeit_rows else None,
            }

        # 5. Store 5: verifikationswissen (12 formal verification invariant specs)
        verif_dir = stores_root / "verifikationswissen"
        verif_invariants: List[Dict[str, Any]] = []
        if verif_dir.is_dir():
            for vf in sorted(verif_dir.glob("*.json")):
                if vf.name == "STORE_MANIFEST.json":
                    continue
                try:
                    vrec = json.loads(vf.read_text(encoding="utf-8"))
                    if isinstance(vrec, dict):
                        verif_invariants.append({
                            "id": vrec.get("record_id") or vrec.get("id") or vf.stem,
                            "title": vrec.get("title") or vf.stem,
                            "domains": vrec.get("domains", []),
                            "file": vf.name,
                        })
                except Exception:
                    pass
            stores_loaded.append("verifikationswissen")
            stores_info["verifikationswissen"] = {
                "formal_invariants_count": len(verif_invariants),
            }

        adk_isolation_status: Dict[str, Any] = {"active": False, "stores": []}
        try:
            from src.sui_audit_workflow.adk_canonical_pipeline import KnowledgeIsolationManager
            km_iso = KnowledgeIsolationManager()
            adk_isolation_status = {
                "active": True,
                "stores": [
                    km_iso.doku.store_type.value,
                    km_iso.code.store_type.value,
                    km_iso.laufzeit.store_type.value,
                    km_iso.verifikation.store_type.value,
                    km_iso.graph.store_type.value,
                ],
            }
        except Exception as exc:
            adk_isolation_status["error"] = str(exc)

        supplemental_sources: Dict[str, Any] = {"stats": {}}
        try:
            from scripts.movy_dual_solver_sync_orchestrator import load_supplemental_corpus_and_mission_sources
            supplemental_sources = load_supplemental_corpus_and_mission_sources(workspace_dir=repo_root, cycle=eff_cycle)
        except Exception as exc:
            supplemental_sources["error"] = str(exc)

        result = {
            "stores_loaded": stores_loaded,
            "store_priors": store_priors,
            "stores_count": len(stores_loaded),
            "stores": stores_info,
            "codewissen_projection": codewissen_summary,
            "domain_patterns": domain_patterns,
            "domain_patterns_count": len(domain_patterns),
            "verifikationswissen_invariants": verif_invariants,
            "laufzeitwissen_telemetry": laufzeit_rows,
            "graphwissen_manifest": graphwissen_manifest,
            "adk_isolation_manager": adk_isolation_status,
            "supplemental_sources": supplemental_sources,
        }
        if len(stores_loaded) == 5 and len(store_priors) == 5 and len(domain_patterns) >= 94:
            self._KNOWLEDGE_MAP_CACHE[cache_key] = dict(result)
        return result

    def harvest_treetrace_feedback(self) -> List[Dict[str, Any]]:
        """Harvest runtime TreeTracer snapshots from `<shm_dir>/treetrace_*.json` and `<shm_dir>/tree_traces/*.json`."""
        feedback: List[Dict[str, Any]] = []
        patterns = [
            os.path.join(self.shm_dir, "treetrace_*.json"),
            os.path.join(self.shm_dir, "tree_traces", "*.json"),
            os.path.join(self.shm_dir, "tree_traces", "*.tree.json"),
        ]
        seen_files: Set[str] = set()
        for pat in patterns:
            for fpath in sorted(glob.glob(pat)):
                abs_f = os.path.abspath(fpath)
                if abs_f in seen_files or not os.path.isfile(abs_f):
                    continue
                seen_files.add(abs_f)
                try:
                    with open(abs_f, "r", encoding="utf-8") as tf:
                        data = json.load(tf)
                except Exception:
                    continue
                if isinstance(data, dict):
                    target = str(
                        data.get("target")
                        or data.get("target_name")
                        or data.get("package")
                        or os.path.basename(abs_f).replace("treetrace_", "").split(".")[0]
                    )
                    branches = data.get("branches") or data.get("traces") or data.get("executed_paths") or []
                    if isinstance(branches, list) and branches:
                        for br in branches:
                            if isinstance(br, dict):
                                feedback.append({
                                    "kind": "treetrace",
                                    "source_file": abs_f,
                                    "target": str(br.get("target") or target),
                                    "function": str(br.get("function") or br.get("symbol") or data.get("function") or "execute"),
                                    "branch_pc": int(br.get("branch_pc") or br.get("pc") or 0),
                                    "abort_code": br.get("abort_code", data.get("abort_code")),
                                    "magic_number": br.get("magic_number") or br.get("operand") or data.get("magic_number"),
                                    "taken": bool(br.get("taken", True)),
                                })
                    else:
                        feedback.append({
                            "kind": "treetrace",
                            "source_file": abs_f,
                            "target": target,
                            "function": str(data.get("function") or data.get("symbol") or "execute"),
                            "branch_pc": int(data.get("branch_pc") or data.get("pc") or 0),
                            "abort_code": data.get("abort_code"),
                            "magic_number": data.get("magic_number"),
                            "taken": True,
                        })
        return feedback

    def sync_kuzu_cpg_and_extract_taint_flows(
        self,
        pkg_paths: List[str],
        treetrace_paths: List[Dict[str, Any]],
        domain_patterns: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Invoke `KuzuCpgEngine.populate_ast_cfg_cpg_from_sources`, persist `CpgVectorNode` 64-dim
        embeddings, and query `query_similar_cpg_functions` for live defect-pattern boosts (`PKG-20B`)."""
        cpg_info: Dict[str, Any] = {
            "source_backend": self.source_backend,
            "cpg_write_backend": "kuzu_legacy_fallback",
            "ladybug_db_path": self.ladybug_db_path,
            "graph_sources": graph_sources_to_json(self.graph_sources),
            "method_available": False,
            "populated": False,
            "taint_flows": [],
            "treetrace_paths": list(treetrace_paths),
            "stats": {},
            "cpg_vector_hits": [],
            "vector_boosts_by_target": {},
            "vector_boosts_by_function": {},
        }
        try:
            from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, compute_move_cpg_feature_vector
        except Exception as exc:
            cpg_info["error"] = f"KuzuCpgEngine import failed: {exc}"
            return cpg_info

        has_method = hasattr(KuzuCpgEngine, "populate_ast_cfg_cpg_from_sources")
        cpg_info["method_available"] = bool(has_method)
        if has_method:
            # PKG-31: Mandatory sequential Kùzu lifecycle — close KuzuL2Graph BEFORE opening KuzuCpgEngine
            if getattr(self, "kuzu_graph", None) is not None:
                try:
                    self.kuzu_graph.close()
                    cpg_info["kuzu_l2_closed_before_cpg"] = True
                except Exception as close_exc:
                    cpg_info["kuzu_l2_close_warning"] = str(close_exc)
            cpg_engine = None
            try:
                capacity = _preflight_kuzu_cpg_disk_capacity(self.kuzu_cpg_db_path)
                cpg_info["capacity_preflight"] = capacity
                if not capacity.get("ok"):
                    cpg_info["error"] = str(capacity.get("error") or capacity.get("status") or "capacity_preflight_failed")
                    return cpg_info
                cpg_engine = KuzuCpgEngine(
                    db_path=self.kuzu_cpg_db_path,
                    reset_existing=False,
                    read_only=False,
                )
                if hasattr(cpg_engine, "ensure_cpg_vector_table"):
                    cpg_info["cpg_vector_table_status"] = cpg_engine.ensure_cpg_vector_table()
                pop_fn = getattr(cpg_engine, "populate_ast_cfg_cpg_from_sources", None)
                if callable(pop_fn):
                    res = pop_fn(
                        pkg_paths,
                        movy_analysis_json=None,
                        treetrace_json=treetrace_paths,
                    )
                    if isinstance(res, dict):
                        cpg_info["stats"] = dict(res)
                        if res.get("error"):
                            raise RuntimeError(f"populate_ast_cfg_cpg_from_sources failed: {res.get('error')}")
                        if isinstance(res.get("taint_flows"), list):
                            cpg_info["taint_flows"].extend(res["taint_flows"])
                    cpg_info["populated"] = True
                if (
                    hasattr(cpg_engine, "sync_cpg_vectors_from_graph")
                    and int((cpg_info.get("stats") or {}).get("cpg_vectors") or 0) == 0
                ):
                    synced_legacy = cpg_engine.sync_cpg_vectors_from_graph()
                    cpg_info["legacy_cpg_vectors_migrated"] = int(synced_legacy)

                # Seed DomainPatternNode + BigQuery Mirror + Move Security Corpus defect signatures (`PKG-20B`, `PKG-21B`)
                bq_corpus_sigs: List[Dict[str, Any]] = []
                try:
                    from pathlib import Path as _Path
                    from scripts.movy_dual_solver_sync_orchestrator import load_bq_and_corpus_defect_signatures

                    bq_corpus_data = load_bq_and_corpus_defect_signatures(
                        workspace_dir=_Path(self.repo_root),
                    )
                    bq_corpus_sigs = list(bq_corpus_data.get("signatures") or [])
                    cpg_info["bq_defect_signatures_count"] = int(bq_corpus_data.get("bq_count") or 0)
                    cpg_info["corpus_defect_signatures_count"] = int(bq_corpus_data.get("corpus_count") or 0)
                    cpg_info["bq_corpus_defect_classes"] = list(bq_corpus_data.get("defect_classes") or [])
                except Exception:
                    bq_corpus_sigs = []

                if hasattr(cpg_engine, "upsert_cpg_vectors"):
                    pattern_records: List[Dict[str, Any]] = []
                    for idx, pat in enumerate((domain_patterns or [])[:120], start=1):
                        if not isinstance(pat, dict):
                            continue
                        pid = str(pat.get("pattern_id") or pat.get("pattern_code") or f"PAT-{idx:03d}")
                        proto = str(pat.get("entry_protocol") or pat.get("protocol") or "")
                        mod = str(pat.get("module_name") or pat.get("target_module") or "")
                        fn_n = str(pat.get("function_name") or pat.get("target_function") or "")
                        tags = ",".join(
                            x for x in (str(pat.get("move_defect_class") or pat.get("defect_class") or ""), str(pat.get("category") or ""), proto) if x
                        )
                        pattern_records.append(
                            {
                                "vector_id": f"DomainPatternNode::{pid}",
                                "node_kind": "DomainPatternNode",
                                "source_id": pid,
                                "target_name": proto,
                                "function_name": fn_n or mod,
                                "defect_tags": tags,
                                "embedding": compute_move_cpg_feature_vector(
                                    function_name=fn_n,
                                    module_id=mod,
                                    target_name=proto,
                                    code_text=f"{pat.get('title', '')} {pat.get('formal_invariant', '')}",
                                    defect_tags=tags,
                                ),
                            }
                        )
                    for sig in bq_corpus_sigs:
                        sig_id = str(sig.get("signature_id") or "")
                        if not sig_id:
                            continue
                        sig_vec = compute_move_cpg_feature_vector(
                            function_name=str(sig.get("function_name") or ""),
                            module_id=str(sig.get("module_name") or ""),
                            target_name=str(sig.get("target_name") or sig.get("protocol") or ""),
                            code_text=str(sig.get("code_text") or ""),
                            defect_tags=str(sig.get("defect_tags") or ""),
                            taint_count=2 if sig.get("source") == "bigquery_mirror" else 1,
                            shared_writes_count=1 if sig.get("takes_mut_state") else 0,
                        )
                        sig["_embedding"] = sig_vec
                        pattern_records.append(
                            {
                                "vector_id": sig_id,
                                "node_kind": str(sig.get("node_kind") or "BqDefectSignature"),
                                "source_id": sig_id,
                                "target_name": str(sig.get("target_name") or sig.get("protocol") or ""),
                                "function_name": str(sig.get("function_name") or ""),
                                "defect_tags": str(sig.get("defect_tags") or ""),
                                "embedding": sig_vec,
                            }
                        )
                    if pattern_records:
                        cpg_engine.upsert_cpg_vectors(pattern_records)
                        cpg_info["bq_corpus_vectors_persisted"] = len(bq_corpus_sigs)

                # PKG-31: Canonical BigQuery + Corpus vector ingest hook (E1_OFFLINE_BQ_PRIOR only)
                if hasattr(cpg_engine, "ingest_bigquery_and_corpus_vectors"):
                    try:
                        cpg_info["bq_vector_ingest"] = cpg_engine.ingest_bigquery_and_corpus_vectors(
                            workspace_dir=self.repo_root,
                            signatures=bq_corpus_sigs if bq_corpus_sigs else None,
                        )
                    except Exception as bq_exc:
                        cpg_info["bq_vector_ingest_error"] = str(bq_exc)

                # Persist target scoring vectors too, not just functions and reference signatures.
                target_vectors = []
                for target in sorted({str(p.name) for p in self.packages} | {os.path.basename(p) for p in pkg_paths}):
                    if not target:
                        continue
                    target_vectors.append({
                        "vector_id": f"TargetScore::{target}", "node_kind": "TargetScore",
                        "source_id": target, "target_name": target, "function_name": "target_prior",
                        "defect_tags": "E1_PRIOR,CALIBRATION_REFERENCE",
                        "embedding": compute_move_cpg_feature_vector(target_name=target, defect_tags="target_prior"),
                    })
                if target_vectors and hasattr(cpg_engine, "upsert_cpg_vectors"):
                    cpg_info["target_vectors_written"] = cpg_engine.upsert_cpg_vectors(target_vectors)

                # Reader: query_similar_cpg_functions against canonical + ALL BigQuery/Corpus defect classes -> live boosts
                if hasattr(cpg_engine, "query_similar_cpg_functions"):
                    query_probes: List[Tuple[str, str, str, str, List[float]]] = []
                    canonical_defect_probes = [
                        ("cetus_rounding_shlw", "cetus_clmm", "checked_shlw", "A1,B1,rounding,bitshift,clmm,liquidity,swap,sqrt_price"),
                        ("navi_suilend_oracle_solvency", "suilend", "liquidate", "E1,E2,B4,D1,oracle,pyth,staleness,collateral,debt,reserve"),
                        ("flash_loan_hot_potato", "navi_prime", "flash_loan", "F1,F2,flash_loan,hot_potato,receipt,repay,balance"),
                        ("deepbook_cap_version_skew", "deepbook", "balance_manager", "D2,D5,C3,W2,cap,admin,upgrade,version,shared_object"),
                    ]
                    for probe_id, p_target, p_fn, p_tags in canonical_defect_probes:
                        query_probes.append((
                            probe_id,
                            "canonical_probe",
                            probe_id,
                            p_tags,
                            compute_move_cpg_feature_vector(
                                function_name=p_fn,
                                target_name=p_target,
                                code_text=p_tags,
                                defect_tags=p_tags,
                                taint_count=2,
                                shared_writes_count=1,
                            ),
                        ))

                    # Build deduplicated query bank covering every BigQuery & Corpus defect class
                    seen_probe_buckets: Set[str] = set()
                    for sig in bq_corpus_sigs:
                        d_cls = str(sig.get("defect_class") or "general_move_invariant")
                        src_kind = str(sig.get("source") or "bigquery_mirror")
                        bucket_key = f"{src_kind}:{d_cls}:{sig.get('target_name') or ''}"
                        if bucket_key in seen_probe_buckets and len(seen_probe_buckets) >= 32:
                            continue
                        seen_probe_buckets.add(bucket_key)
                        emb = sig.get("_embedding") or compute_move_cpg_feature_vector(
                            function_name=str(sig.get("function_name") or ""),
                            module_id=str(sig.get("module_name") or ""),
                            target_name=str(sig.get("target_name") or sig.get("protocol") or ""),
                            code_text=str(sig.get("code_text") or ""),
                            defect_tags=str(sig.get("defect_tags") or ""),
                            taint_count=2 if src_kind == "bigquery_mirror" else 1,
                            shared_writes_count=1 if sig.get("takes_mut_state") else 0,
                        )
                        query_probes.append((
                            str(sig.get("signature_id") or bucket_key),
                            src_kind,
                            d_cls,
                            str(sig.get("defect_tags") or ""),
                            emb,
                        ))

                    seen_hit_ids: Set[str] = set()
                    vector_hits: List[Dict[str, Any]] = []
                    target_boosts: Dict[str, float] = {}
                    fn_boosts: Dict[str, float] = {}
                    matched_bq_corpus_classes: Set[str] = set()
                    bq_corpus_hits_count = 0
                    for probe_id, probe_source, probe_dcls, _p_tags, q_vec in query_probes:
                        matches = cpg_engine.query_similar_cpg_functions(
                            q_vec,
                            top_k=10,
                            node_kinds=("CpgNode", "FunctionNode"),
                        )
                        for m in matches:
                            sim = float(m.get("similarity") or 0.0)
                            if sim < 0.35:
                                continue
                            vid = str(m.get("vector_id") or "")
                            t_key = str(m.get("target_name") or "").strip().lower()
                            f_key = str(m.get("function_name") or "").strip()
                            # Map similarity [0.35..1.0] -> boost multiplier [1.05..1.35]
                            boost = round(min(1.35, 1.0 + max(0.0, sim - 0.25) * 0.45), 4)
                            if t_key:
                                target_boosts[t_key] = max(target_boosts.get(t_key, 1.0), boost)
                            if f_key:
                                fn_boosts[f_key] = max(fn_boosts.get(f_key, 1.0), boost)
                            if probe_source in ("bigquery_mirror", "move_security_corpus"):
                                matched_bq_corpus_classes.add(probe_dcls)
                                bq_corpus_hits_count += 1
                            if vid and vid not in seen_hit_ids:
                                seen_hit_ids.add(vid)
                                vector_hits.append({
                                    **m,
                                    "matched_probe": probe_id,
                                    "matched_source": probe_source,
                                    "matched_defect_class": probe_dcls,
                                    "boost_factor": boost,
                                })

                    cpg_info["cpg_vector_hits"] = sorted(
                        vector_hits,
                        key=lambda item: float(item.get("similarity") or 0.0),
                        reverse=True,
                    )[:60]
                    cpg_info["vector_boosts_by_target"] = target_boosts
                    cpg_info["vector_boosts_by_function"] = fn_boosts
                    cpg_info["bq_corpus_vector_matches_count"] = bq_corpus_hits_count
                    cpg_info["matched_bq_corpus_defect_classes"] = sorted(matched_bq_corpus_classes)

                # PKG-31: Record 5 semantic CPG verification edges (UNPROVEN != FALSIFIED strictly enforced)
                if hasattr(cpg_engine, "record_cpg_verification_links"):
                    verification_links: List[Dict[str, Any]] = []
                    for idx, hit in enumerate(cpg_info["cpg_vector_hits"][:25], start=1):
                        t_name = str(hit.get("target_name") or "unknown")
                        fn_name = str(hit.get("function_name") or "entry")
                        cpg_nid = str(hit.get("source_id") or f"{t_name}::{fn_name}")
                        d_cls = str(hit.get("matched_defect_class") or "general_move_invariant")
                        verification_links.append({
                            "hypothesis_id": f"HYP::cpg::{t_name}::{fn_name}::{idx}",
                            "claim": f"E1 similarity match ({d_cls}) on {t_name}::{fn_name}",
                            "cpg_node_id": cpg_nid,
                            "protocol_name": t_name,
                            "function_name": fn_name,
                            "property_id": f"PROP::{d_cls}",
                            "specification": f"Move invariant property for defect class {d_cls}",
                            "verification_id": f"VERIF::e1_hint::{self.cycle}::{idx}",
                            "verdict": "UNPROVEN",
                        })
                    for idx, tf in enumerate(treetrace_paths[:15], start=1):
                        t_name = str(tf.get("target") or "unknown")
                        fn_name = str(tf.get("function") or "execute")
                        verification_links.append({
                            "hypothesis_id": f"HYP::trace::{t_name}::{fn_name}::{idx}",
                            "claim": f"TreeTrace branch pc={tf.get('branch_pc', 0)} abort={tf.get('abort_code')}",
                            "cpg_node_id": f"{t_name}::{fn_name}",
                            "protocol_name": t_name,
                            "function_name": fn_name,
                            "property_id": f"PROP::treetrace::{t_name}::{fn_name}",
                            "specification": f"Reachability & abort-guard property for {t_name}::{fn_name}",
                            "verification_id": f"VERIF::treetrace::{self.cycle}::{idx}",
                            "verdict": "UNPROVEN",
                        })
                    if verification_links:
                        cpg_info["cpg_verification_links"] = cpg_engine.record_cpg_verification_links(
                            verification_links
                        )

                # Snapshot under the existing writer handle: no lock-colliding second DB open.
                if hasattr(cpg_engine, "export_live_snapshot"):
                    cpg_info["live_snapshot"] = cpg_engine.export_live_snapshot(
                        ipc_dir=self.shm_dir,
                        vector_boost_by_target=cpg_info["vector_boosts_by_target"],
                    )

                # PKG-31: Atomic Arrow IPC v2 projection (`kuzu_cpg_projection.arrow`) + bus catalog entry
                if hasattr(cpg_engine, "export_cpg_projection_arrow"):
                    try:
                        cpg_info["cpg_projection_arrow"] = cpg_engine.export_cpg_projection_arrow(
                            ipc_dir=self.shm_dir,
                            vector_boost_by_target=cpg_info["vector_boosts_by_target"],
                            bus_db_path=self.ipc_bus_db_path,
                        )
                        legacy_projection = os.path.join(self.shm_dir, "kuzu_cpg_projection.arrow")
                        if os.path.isfile(legacy_projection):
                            cpg_info["ladybug_cpg_projection_arrow"] = mirror_validated_arrow_to_ladybug(
                                legacy_projection,
                                self.ladybug_cpg_projection_arrow,
                                origin_backend="kuzu_legacy_fallback",
                            )
                    except Exception as arrow_exc:
                        cpg_info["cpg_projection_arrow_error"] = str(arrow_exc)

                if not cpg_info["taint_flows"] and getattr(cpg_engine, "conn", None) is not None:
                    try:
                        rows, _ms = cpg_engine.query(
                            "MATCH (t:TaintFlow) RETURN t.id, t.source, t.sink LIMIT 50;"
                        )
                        for r in rows:
                            if len(r) >= 3:
                                cpg_info["taint_flows"].append({
                                    "id": str(r[0]),
                                    "source": str(r[1]),
                                    "sink": str(r[2]),
                                })
                    except Exception:
                        pass
            except Exception as exc:
                cpg_info["error"] = str(exc)
            finally:
                if cpg_engine is not None:
                    try:
                        cpg_engine.close()
                    except Exception:
                        pass

        # Synthesize AST-derived taint flows from self.packages when CPG table has none yet
        if not cpg_info["taint_flows"]:
            for pkg in self.packages:
                for mod_name, funcs in pkg.modules.items():
                    for fn in funcs:
                        if fn.writes_shared:
                            cpg_info["taint_flows"].append({
                                "target": pkg.name,
                                "function": fn.id,
                                "source": f"Param({fn.params[0][0] if fn.params else 'amount'})",
                                "sink": f"SharedObjectWrite({fn.writes_shared[0]})",
                            })
                        if fn.reads_feed:
                            cpg_info["taint_flows"].append({
                                "target": pkg.name,
                                "function": fn.id,
                                "source": f"OracleRead({fn.reads_feed[0].get('feed_id', 'feed')})",
                                "sink": f"FunctionBody({fn.name})",
                            })
        self.graph_sources = resolve_ladybug_first_sources(
            self.memory_dir or os.path.join(_DEFAULT_DATA_ROOT, "memory"),
            self.shm_dir,
        )
        self.source_backend = self.graph_sources["source_backend"]
        cpg_info["source_backend"] = self.source_backend
        cpg_info["graph_sources"] = graph_sources_to_json(self.graph_sources)
        return cpg_info

    def validate_invariants_with_puma(self, synthesis_result: Dict[str, Any]) -> Dict[str, Any]:
        """Deterministically validate candidate invariants via `PumaSymbolicEngine.validate_candidate_invariants` (`move_rules.metta`)."""
        from edge_memory.puma_symbolic_engine import PumaSymbolicEngine

        puma = PumaSymbolicEngine()
        by_target = synthesis_result.get("by_target") or {}
        total_checked = 0
        total_approved = 0
        total_rejected = 0
        validation_records: List[Dict[str, Any]] = []

        for t_name, bundle in by_target.items():
            invs = bundle.get("invariants") or []
            if not invs:
                continue
            verdicts = puma.validate_candidate_invariants(invs)
            approved_invs: List[Dict[str, Any]] = []
            for inv, v_res in zip(invs, verdicts):
                total_checked += 1
                inv["puma_validated"] = bool(v_res.is_valid)
                inv["puma_matched_rules"] = list(v_res.matched_rules)
                inv["puma_rejection_reason"] = v_res.rejection_reason
                validation_records.append({
                    "target": t_name,
                    "invariant_id": inv.get("invariant_id"),
                    "is_valid": bool(v_res.is_valid),
                    "matched_rules": list(v_res.matched_rules),
                    "rejection_reason": v_res.rejection_reason,
                })
                if v_res.is_valid:
                    total_approved += 1
                    approved_invs.append(inv)
                else:
                    total_rejected += 1
            bundle["invariants"] = approved_invs
            sanitized = puma.sanitize_multi_llm_context(
                {
                    "target_slice_ast": "",
                    "hypotheses": [
                        {
                            "id": str(inv.get("invariant_id") or f"inv_{i}"),
                            "claim": str(inv.get("expression") or inv.get("title") or inv.get("category") or ""),
                            "assertion_status": "HYPOTHESIZED",
                        }
                        for i, inv in enumerate(approved_invs, start=1)
                    ],
                    "proven_facts": {
                        "target_name": t_name,
                        "metta_rules_count": len(puma.parsed_metta_rules),
                    },
                },
                target_llm="model-router",
            )
            bundle["puma_sanitized_context"] = {
                "dispatch_id": sanitized["dispatch_id"],
                "hygiene_verdict": sanitized["hygiene_verdict"],
                "quarantined_hypotheses_count": len(sanitized["quarantined_hypotheses"]),
                "strict_segregation_flag": sanitized["strict_segregation_flag"],
            }

        return {
            "metta_file_path": puma.metta_file_path,
            "loaded_metta_rules": sorted(list(puma.parsed_metta_rules.keys())),
            "total_checked": total_checked,
            "total_approved": total_approved,
            "total_rejected": total_rejected,
            "context_sanitization_enforced": True,
            "validation_records": validation_records,
        }

    @staticmethod
    def ensure_nonzero_smt_guards(smt_text: str) -> str:
        """Ensure SMT-LIB2 obligations include explicit non-zero guards (`bvugt` / `> 0`) (`F-36b`)."""
        if not smt_text or not smt_text.strip():
            return smt_text
        guards: List[str] = []
        for var_name, width_s in re.findall(
            r"\(\s*declare-const\s+([A-Za-z0-9_\-\.]+)\s+\(\s*_\s+BitVec\s+(\d+)\s*\)\s*\)",
            smt_text,
        ):
            width = int(width_s)
            if width <= 0 or width % 4 != 0:
                continue
            zero_hex = "#x" + ("0" * (width // 4))
            if f"(bvugt {var_name}" in smt_text or f"(= {var_name} " in smt_text:
                continue
            guards.append(f"(assert (bvugt {var_name} {zero_hex}))")

        for var_name in re.findall(r"\(\s*declare-const\s+([A-Za-z0-9_\-\.]+)\s+Int\s*\)", smt_text):
            v_low = var_name.lower()
            if not any(
                tok in v_low
                for tok in ("amount", "price", "shift", "liq", "balance", "reserve", "val", "collateral", "debt")
            ):
                continue
            if f"(> {var_name} 0)" in smt_text or f"(>= {var_name} 1)" in smt_text or f"(= {var_name} " in smt_text:
                continue
            guards.append(f"(assert (> {var_name} 0))")

        if not guards:
            return smt_text
        guard_block = ";; [F-36b NONZERO_SMT_GUARDS]\n" + "\n".join(guards) + "\n"
        idx = smt_text.lower().rfind("(check-sat)")
        if idx != -1:
            return smt_text[:idx] + guard_block + smt_text[idx:]
        return smt_text.rstrip() + "\n" + guard_block

    @staticmethod
    def build_bv256_guarded_smt2(
        target_name: str,
        module_name: str,
        fn_name: str,
        inv: Dict[str, Any],
    ) -> str:
        """Build a 256-bit `QF_BV` synthetic hypothesis template (`;; [SYNTHETIC_HYPOTHESIS_TEMPLATE]`)
        with explicit `(assert (bvugt ...))` non-zero guards (`F-36b` + `F-46`)."""
        inv_id = str(inv.get("invariant_id") or f"INV-{target_name.upper()}-001")
        cat = str(inv.get("category") or "reserve_share_conservation")
        return "\n".join([
            ";; [SYNTHETIC_HYPOTHESIS_TEMPLATE]",
            f";; target={target_name} module={module_name} function={fn_name} archetype={inv_id}",
            f";; Category: {cat}",
            "(set-logic QF_BV)",
            "(declare-const pre_balance (_ BitVec 256))",
            "(declare-const post_balance (_ BitVec 256))",
            "(declare-const pre_val (_ BitVec 256))",
            "(declare-const post_val (_ BitVec 256))",
            "(declare-const amount_in (_ BitVec 256))",
            "(declare-const fee_charged (_ BitVec 256))",
            "(declare-const expected_reserve (_ BitVec 256))",
            "(define-fun fee_bps () (_ BitVec 256) #x0000000000000000000000000000000000000000000000000000000000000019)",
            "(assert (bvugt pre_balance #x00000000000000000000000000000000000000000000000000000000000f4240))",
            "(assert (bvule pre_balance #x000000000000000000000000000000000000000000000000000000e8d4a51000))",
            "(assert (bvugt amount_in #x0000000000000000000000000000000000000000000000000000000000000000))",
            "(assert (bvule amount_in #x000000000000000000000000000000000000000000000000000000001dcd6500))",
            "(assert (= pre_val pre_balance))",
            "(assert (= fee_charged (bvudiv (bvmul amount_in fee_bps) #x0000000000000000000000000000000000000000000000000000000000002710)))",
            "(assert (bvugt fee_charged #x0000000000000000000000000000000000000000000000000000000000000000))",
            "(assert (= post_val (bvsub (bvadd pre_val amount_in) (bvadd amount_in #x0000000000000000000000000000000000000000000000000000000000000001))))",
            "(assert (= post_balance post_val))",
            "(assert (= expected_reserve (bvadd pre_balance fee_charged)))",
            "(assert (bvult post_balance expected_reserve))",
            "(check-sat)",
            "(get-value (amount_in pre_balance fee_charged))",
            "",
        ])

    ADAPTIVE_ORACLE_FAMILIES: Tuple[str, ...] = (
        "arithmetic_rounding",
        "oracle_staleness",
        "flash_loan_solvency",
        "shared_object_version_skew",
    )

    def _read_target_eval_metrics(self, target_name: str) -> Dict[str, Any]:
        """Read `eval.json` (`execs`, `crashes`, `abort_seeds`, `coverage_hits`, `abort_rate`) for a target under `self.movy_runs_dir` (`PKG-20B`)."""
        out_dir = os.path.join(self.movy_runs_dir, target_name, "output_latest")
        eval_path = os.path.join(out_dir, "eval.json")
        execs = 0
        crashes = 0
        abort_seeds = 0
        coverage_hits = 0
        eval_found = False
        if os.path.isfile(eval_path):
            try:
                with open(eval_path, "r", encoding="utf-8") as ef:
                    ed = json.load(ef)
                if isinstance(ed, dict):
                    eval_found = True
                    raw_execs = ed.get("execs") if ed.get("execs") is not None else ed.get("executions_total")
                    execs = int(raw_execs or 0)
                    abort_seeds = int(ed.get("abort_seeds") or 0)
                    coverage_hits = int(ed.get("coverage_hits") or 0)
                    if ed.get("crashes") is not None:
                        crashes = int(ed.get("crashes") or 0)
                    else:
                        crashes_dir = os.path.join(out_dir, "crashes")
                        if os.path.isdir(crashes_dir):
                            crashes = sum(
                                1 for p in glob.glob(os.path.join(crashes_dir, "*.json"))
                                if not os.path.basename(p).startswith(".")
                            )
            except Exception:
                pass
        abort_rate = min(1.0, max(0.0, abort_seeds / float(execs))) if execs > 0 else 0.0
        return {
            "eval_found": eval_found,
            "eval_path": eval_path,
            "execs": execs,
            "crashes": crashes,
            "abort_seeds": abort_seeds,
            "coverage_hits": coverage_hits,
            "abort_rate": round(abort_rate, 6),
        }

    def evaluate_and_apply_strategy_pivot(
        self,
        target_name: str,
        eval_metrics: Optional[Dict[str, Any]] = None,
        prev_ctrl: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Evaluate stagnation on a target and emit a deterministic strategy pivot when triggered."""
        metrics = eval_metrics if eval_metrics is not None else self._read_target_eval_metrics(target_name)
        ctrl = prev_ctrl if prev_ctrl is not None else self._read_existing_movy_control(target_name)
        executions = int(metrics.get("execs") or 0)
        abort_rate = float(metrics.get("abort_rate") or 0.0)
        coverage_hits = int(metrics.get("coverage_hits") or 0)
        prev_count = int(ctrl.get("strategy_pivot_count") or 0)
        old_strategy = str(ctrl.get("active_strategy_label") or "default")
        old_flags = list(ctrl.get("active_strategy_flags") or [])

        if not self.strategy_pivot_guard.should_pivot(executions, abort_rate, coverage_hits):
            return {
                "pivoted": False,
                "strategy_pivot_count": prev_count,
                "active_strategy_label": old_strategy,
                "active_strategy_flags": old_flags,
                "abort_rate": round(abort_rate, 6),
            }

        next_strat = self.strategy_pivot_guard.get_next_strategy(prev_count)
        new_label = str(next_strat["label"])
        new_flags = list(next_strat["flags"])
        event = self.strategy_pivot_guard.emit_pivot_event(
            target_name,
            old_strategy,
            new_label,
            self.shm_dir,
            executions=executions,
            abort_rate=abort_rate,
            coverage_hits=coverage_hits,
            strategy_flags=new_flags,
        )
        self._record_strategy_pivot_in_ipc_bus(event)
        return {
            "pivoted": True,
            "strategy_pivot_count": prev_count + 1,
            "active_strategy_label": new_label,
            "active_strategy_flags": new_flags,
            "old_strategy": old_strategy,
            "abort_rate": round(abort_rate, 6),
            "event": event,
        }

    def _record_strategy_pivot_in_ipc_bus(self, event: Dict[str, Any]) -> None:
        """Persist a strategy_pivot telemetry row additively in shadow_ipc_bus.sqlite3."""
        bus_path = pathlib.Path(self.ipc_bus_db_path)
        if not bus_path.parent.exists():
            return
        try:
            with sqlite3.connect(str(bus_path), timeout=3.0, check_same_thread=False) as conn:
                conn.execute("PRAGMA busy_timeout = 3000;")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS ipc_strategy_pivots (
                        pivot_id TEXT PRIMARY KEY,
                        target TEXT NOT NULL,
                        old_strategy TEXT NOT NULL,
                        new_strategy TEXT NOT NULL,
                        flags_json TEXT NOT NULL,
                        executions INTEGER NOT NULL,
                        abort_rate REAL NOT NULL,
                        coverage_hits INTEGER NOT NULL,
                        created_at REAL NOT NULL
                    );
                    """
                )
                pivot_id = hashlib.sha256(
                    f"{event.get('target')}|{event.get('new_strategy')}|{event.get('ts')}".encode("utf-8")
                ).hexdigest()[:24]
                conn.execute(
                    """
                    INSERT OR IGNORE INTO ipc_strategy_pivots (
                        pivot_id, target, old_strategy, new_strategy, flags_json,
                        executions, abort_rate, coverage_hits, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pivot_id,
                        str(event.get("target") or ""),
                        str(event.get("old_strategy") or "default"),
                        str(event.get("new_strategy") or ""),
                        json.dumps(event.get("flags") or []),
                        int(event.get("executions") or 0),
                        float(event.get("abort_rate") or 0.0),
                        int(event.get("coverage_hits") or 0),
                        float(event.get("ts") or time.time()),
                    ),
                )
                conn.commit()
        except sqlite3.Error:
            pass

    def _read_existing_movy_control(self, target_name: str) -> Dict[str, Any]:
        ctrl_path = os.path.join(self.shm_dir, f"movy_control_{target_name}.json")
        if os.path.isfile(ctrl_path):
            try:
                with open(ctrl_path, "r", encoding="utf-8") as cf:
                    loaded = json.load(cf)
                if isinstance(loaded, dict):
                    return loaded
            except Exception:
                pass
        return {}

    @staticmethod
    def _apply_adaptive_oracle_mutation(
        oracle_src: str,
        target_name: str,
        family: str,
        generation: int,
        execs: int,
        crashes: int,
    ) -> str:
        """Rotate/append family-specific Move 2024 oracle assertions when `execs >= 10000 && crashes == 0`."""
        header = (
            f"// [PKG-20B ADAPTIVE_ORACLE_MUTATION] target={target_name} "
            f"generation={generation} family={family} execs={execs} crashes={crashes}\n"
        )
        if generation <= 0:
            return header + oracle_src

        if family == "oracle_staleness":
            extra_fn = (
                f"\n    public fun assert_mutated_oracle_staleness_gen_{generation}(\n"
                f"        clock_timestamp_ms: u64,\n"
                f"        publish_time_ms: u64,\n"
                f"        oracle_price: u64,\n"
                f"        oracle_conf: u64,\n"
                f"    ) {{\n"
                f"        assert!(clock_timestamp_ms >= publish_time_ms, E_ORACLE_STALENESS_OR_CONFIDENCE);\n"
                f"        assert!((clock_timestamp_ms - publish_time_ms) <= 30000, E_ORACLE_STALENESS_OR_CONFIDENCE);\n"
                f"        assert!(oracle_price > 0 && ((oracle_conf as u128) * 10000) <= ((oracle_price as u128) * 200), E_ORACLE_STALENESS_OR_CONFIDENCE);\n"
                f"    }}\n"
            )
        elif family == "flash_loan_solvency":
            extra_fn = (
                f"\n    public fun assert_mutated_flash_solvency_gen_{generation}(\n"
                f"        pre_liquidity: u64,\n"
                f"        post_liquidity: u64,\n"
                f"        fee_owed: u64,\n"
                f"        receipt_pool_tag: u64,\n"
                f"        settled_pool_tag: u64,\n"
                f"    ) {{\n"
                f"        assert!(receipt_pool_tag == settled_pool_tag, E_HOT_POTATO_POOL_ID_MISMATCH);\n"
                f"        assert!((post_liquidity as u128) >= (pre_liquidity as u128) + (fee_owed as u128), E_LIQUIDATION_SOLVENCY_BREACH);\n"
                f"    }}\n"
            )
        elif family == "shared_object_version_skew":
            extra_fn = (
                f"\n    public fun assert_mutated_version_skew_gen_{generation}(\n"
                f"        expected_version: u64,\n"
                f"        observed_version: u64,\n"
                f"        expected_epoch: u64,\n"
                f"        observed_epoch: u64,\n"
                f"    ) {{\n"
                f"        assert!(observed_version == expected_version, E_VERSION_SKEW_W2_BYPASS);\n"
                f"        assert!(observed_epoch == expected_epoch, E_VERSION_SKEW_W2_BYPASS);\n"
                f"    }}\n"
            )
        else:
            extra_fn = (
                f"\n    public fun assert_mutated_rounding_asymmetry_gen_{generation}(\n"
                f"        pre_reserve_a: u128,\n"
                f"        post_reserve_a: u128,\n"
                f"        pre_total_shares: u128,\n"
                f"        post_total_shares: u128,\n"
                f"    ) {{\n"
                f"        assert!(post_reserve_a * pre_total_shares >= pre_reserve_a * post_total_shares, E_ROUNDING_ASYMMETRY_DRIFT);\n"
                f"    }}\n"
            )

        rbrace = oracle_src.rfind("}")
        if rbrace != -1:
            return header + oracle_src[:rbrace] + extra_fn + oracle_src[rbrace:]
        return header + oracle_src + extra_fn

    def publish_autonomous_pool_artifacts(
        self,
        synthesis_result: Dict[str, Any],
        puma_summary: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Write `--extra-sources` Move Oracles, `movy_control_<target>.json`, and separate synthetic hypothesis `.smt2` files (`F-46`, `F-48`, `PKG-20B`)."""
        from src.sui_audit_workflow.combinatorics_engine import synthesize_move_extra_oracle_module

        os.makedirs(self.oracles_dir, exist_ok=True)
        os.makedirs(self.grounded_smt_queue_dir, exist_ok=True)
        os.makedirs(self.synthetic_hypothesis_queue_dir, exist_ok=True)

        # F-46: Evict any synthetic hypothesis files accidentally sitting inside grounded_smt_queue/
        for stale_smt in glob.glob(os.path.join(self.grounded_smt_queue_dir, "*.smt2")):
            try:
                base_n = os.path.basename(stale_smt)
                is_synth_name = "__INV-" in base_n or base_n.startswith("bv256_")
                with open(stale_smt, "r", encoding="utf-8", errors="ignore") as sf:
                    head_txt = sf.read(4096)
                if is_synth_name or "[SYNTHETIC_HYPOTHESIS_TEMPLATE]" in head_txt:
                    os.unlink(stale_smt)
            except OSError:
                pass

        by_target = synthesis_result.get("by_target") or {}
        oracle_files: Dict[str, str] = {}
        control_files: Dict[str, str] = {}
        smt_files: List[str] = []
        synth_smt_files: List[str] = []
        now_ms = int(time.time() * 1000)

        for t_name, bundle in by_target.items():
            if _is_excluded_target_name(t_name, allow_defensive_audit=self.include_defensive_audit):
                continue

            # 1. `/dev/shm/shadow_ipc/oracles/shadow_oracle_<slug>.move` + Adaptive Oracle Mutation (`PKG-20B`)
            oracle_slug = _sanitize_oracle_target_slug(t_name)
            prev_ctrl = self._read_existing_movy_control(t_name)
            prev_gen = int(prev_ctrl.get("oracle_mutation_generation") or 0)
            eval_metrics = self._read_target_eval_metrics(t_name)
            eval_execs = int(eval_metrics.get("execs") or 0)
            eval_crashes = int(eval_metrics.get("crashes") or 0)
            pivot_info = self.evaluate_and_apply_strategy_pivot(
                t_name,
                eval_metrics=eval_metrics,
                prev_ctrl=prev_ctrl,
            )
            if eval_execs >= 10000 and eval_crashes == 0:
                oracle_mutation_gen = prev_gen + 1
            else:
                oracle_mutation_gen = prev_gen
            oracle_family = self.ADAPTIVE_ORACLE_FAMILIES[
                oracle_mutation_gen % len(self.ADAPTIVE_ORACLE_FAMILIES)
            ]

            oracle_src = synthesize_move_extra_oracle_module(t_name, bundle)
            oracle_src = self._apply_adaptive_oracle_mutation(
                oracle_src,
                target_name=t_name,
                family=oracle_family,
                generation=oracle_mutation_gen,
                execs=eval_execs,
                crashes=eval_crashes,
            )
            oracle_path = os.path.join(self.oracles_dir, f"shadow_oracle_{oracle_slug}.move")
            self._atomic_write_text(oracle_path, oracle_src)
            oracle_files[t_name] = oracle_path

            # 2. Separate synthetic hypothesis templates (`;; [SYNTHETIC_HYPOTHESIS_TEMPLATE]`) from grounded_smt_queue (`F-46`)
            t_mod = str(bundle.get("target_module") or t_name)
            t_fn = str(bundle.get("target_function") or "execute")
            target_smt_paths: List[str] = []
            target_synth_paths: List[str] = []
            bv256_synth_paths: List[str] = []
            for inv in bundle.get("invariants") or []:
                inv_id = re.sub(r"[^a-zA-Z0-9_-]", "_", str(inv.get("invariant_id") or "INV_001"))
                raw_smt = str(inv.get("synthetic_hypothesis_smt2") or inv.get("grounded_smt2") or "")
                smt_text = self.ensure_nonzero_smt_guards(raw_smt)
                if smt_text:
                    is_truly_grounded = (
                        "[BYTECODE_GROUNDED_SMT2]" in smt_text
                        and "[SYNTHETIC_HYPOTHESIS_TEMPLATE]" not in smt_text
                    )
                    if is_truly_grounded:
                        smt_path = os.path.join(self.grounded_smt_queue_dir, f"{oracle_slug}__{inv_id}.smt2")
                        self._atomic_write_text(smt_path, smt_text)
                        target_smt_paths.append(smt_path)
                        smt_files.append(smt_path)
                    else:
                        if "[BYTECODE_GROUNDED_SMT2]" in smt_text:
                            smt_text = smt_text.replace(
                                ";; [BYTECODE_GROUNDED_SMT2]",
                                ";; [SYNTHETIC_HYPOTHESIS_TEMPLATE]",
                            )
                        synth_path = os.path.join(
                            self.synthetic_hypothesis_queue_dir,
                            f"{oracle_slug}__{inv_id}.smt2",
                        )
                        self._atomic_write_text(synth_path, smt_text)
                        target_synth_paths.append(synth_path)
                        synth_smt_files.append(synth_path)

                bv256_text = self.build_bv256_guarded_smt2(t_name, t_mod, t_fn, inv)
                bv256_path = os.path.join(
                    self.synthetic_hypothesis_queue_dir,
                    f"bv256_{oracle_slug}__{inv_id}.smt2",
                )
                self._atomic_write_text(bv256_path, bv256_text)
                bv256_synth_paths.append(bv256_path)
                synth_smt_files.append(bv256_path)

            # 3. `/dev/shm/shadow_ipc/movy_control_<target>.json` with `kuzu_hints`, `ptb_commands`, `auto_combos`
            pkg_digest = str(bundle.get("package_id") or t_name)
            kuzu_hints = list(bundle.get("kuzu_hints") or [])
            ptb_commands = list(bundle.get("ptb_commands") or [])
            auto_combos = list(bundle.get("auto_combos") or [])
            magic_numbers = list(bundle.get("magic_numbers") or [])
            entry_fns = list(bundle.get("entry_functions") or [f"{t_mod}::{t_fn}"])

            base_score = min(1000, 650 + len(kuzu_hints) * 25)
            nonlinear_boost = float(bundle.get("nonlinear_boost_factor") or 1.0)
            cpg_vector_boost = float(bundle.get("cpg_vector_boost_factor") or 1.0)
            cpg_fn_boosts = dict(bundle.get("cpg_vector_function_boosts") or {})
            cpg_vector_matches = list(bundle.get("cpg_vector_similarity_matches") or [])
            cognee_penalty = float(bundle.get("cognee_strategy_penalty") or 0.0)
            effective_multiplier = max(0.60, min(1.65, nonlinear_boost * cpg_vector_boost + cognee_penalty))
            adj_score = max(50, min(1500, int(round(base_score * effective_multiplier))))
            function_scores: Dict[str, int] = {
                f"{pkg_digest}::{t_mod}::{t_fn}": adj_score,
                f"{t_mod}::{t_fn}": adj_score,
                t_fn: adj_score,
            }
            privilege_functions: List[str] = [f"{t_mod}::{t_fn}", t_fn]
            for idx, ef in enumerate(entry_fns):
                if ef not in privilege_functions:
                    privilege_functions.append(ef)
                ef_short = ef.split("::")[-1] if "::" in ef else ef
                ef_vec_boost = float(cpg_fn_boosts.get(ef) or cpg_fn_boosts.get(ef_short) or cpg_vector_boost)
                ef_mult = max(0.60, min(1.65, nonlinear_boost * ef_vec_boost + cognee_penalty))
                function_scores[ef] = max(100, min(1500, int(round(max(100, base_score - idx * 15) * ef_mult))))
            for matched_fn, m_boost in cpg_fn_boosts.items():
                if matched_fn and matched_fn not in function_scores:
                    function_scores[matched_fn] = max(
                        100,
                        min(1500, int(round(base_score * max(0.60, min(1.65, nonlinear_boost * float(m_boost) + cognee_penalty))))),
                    )
                    if matched_fn not in privilege_functions:
                        privilege_functions.append(matched_fn)

            nonlinear_loop_centrality = bundle.get("nonlinear_loop_centrality") or {}
            nonlinear_metrics = {
                "nonlinear_boost_factor": nonlinear_boost,
                "nonlinear_loop_centrality": nonlinear_loop_centrality,
            }

            control_payload = {
                "schema_version": "shadow-movy-ipc-v1",
                "non_triplet_mode": True,
                "triplet_constraint_removed": True,
                "target_name": t_name,
                "target_protocol": str(bundle.get("protocol") or t_name),
                "target_module": t_mod,
                "target_function": t_fn,
                "package_digest": pkg_digest,
                "checkpoint": PINNED_CHECKPOINT,
                "single_target_priority": True,
                "kuzu_hints": kuzu_hints,
                "kuzu_hints_count": len(kuzu_hints),
                "ptb_commands": ptb_commands,
                "ptb_command_objects": list(bundle.get("ptb_command_objects") or []),
                "auto_combos": auto_combos,
                "invariants": [
                    {
                        "invariant_id": inv.get("invariant_id"),
                        "category": inv.get("category"),
                        "title": inv.get("title"),
                        "formula": inv.get("formula"),
                        "puma_validated": inv.get("puma_validated", True),
                        "puma_matched_rules": inv.get("puma_matched_rules", []),
                    }
                    for inv in (bundle.get("invariants") or [])
                ],
                "function_scores": function_scores,
                "privilege_functions": privilege_functions,
                "priority_functions": list(privilege_functions),
                "magic_numbers": magic_numbers,
                "extra_oracle_source": oracle_path,
                "grounded_smt_files": target_smt_paths,
                "synthetic_hypothesis_smt_files": target_synth_paths + bv256_synth_paths,
                "puma_metta_rules_loaded": puma_summary.get("loaded_metta_rules", []),
                "nonlinear_loop_centrality": nonlinear_loop_centrality,
                "nonlinear_boost_factor": nonlinear_boost,
                "nonlinear_metrics": nonlinear_metrics,
                "cpg_vector_boost_factor": cpg_vector_boost,
                "kuzu_vector_similarity_matches": cpg_vector_matches,
                "bq_corpus_vector_matches_count": int(bundle.get("bq_corpus_vector_matches_count") or 0),
                "bq_corpus_defect_classes_matched": list(bundle.get("bq_corpus_defect_classes_matched") or []),
                "oracle_mutation_generation": oracle_mutation_gen,
                "oracle_invariant_family": oracle_family,
                "oracle_eval_metrics": eval_metrics,
                "strategy_pivoted": bool(pivot_info.get("pivoted", False)),
                "strategy_pivot_count": int(pivot_info.get("strategy_pivot_count") or 0),
                "active_strategy_label": str(pivot_info.get("active_strategy_label") or "default"),
                "active_strategy_flags": list(pivot_info.get("active_strategy_flags") or []),
                "cognee_strategy_penalty": cognee_penalty,
                "asi_arch_fitness": bundle.get("asi_arch_fitness") or {},
                "four_maps_snapshot_sha256": bundle.get("four_maps_snapshot_sha256"),
                "sophia_skipped_missions": list(bundle.get("sophia_skipped_missions") or []),
                "targets": [
                    {
                        "target": f"{t_mod}::{t_fn}",
                        "target_protocol": str(bundle.get("protocol") or t_name),
                        "target_module": t_mod,
                        "target_function": t_fn,
                        "package_digest": pkg_digest,
                        "checkpoint": PINNED_CHECKPOINT,
                        "ptb_commands": ptb_commands,
                        "kuzu_hints": kuzu_hints,
                        "auto_combos": auto_combos,
                        "magic_numbers": magic_numbers,
                        "single_target_priority": True,
                    }
                ],
                "updated_at_ms": now_ms,
            }
            ctrl_path = os.path.join(self.shm_dir, f"movy_control_{t_name}.json")
            self._atomic_write_json(ctrl_path, control_payload)
            control_files[t_name] = ctrl_path

        object_files: Dict[str, str] = {}
        try:
            from pathlib import Path as _Path
            from scripts.movy_dual_solver_sync_orchestrator import generate_target_movy_objects
            object_files = generate_target_movy_objects(
                ipc_dir=self.shm_dir,
                workspace_dir=_Path(self.repo_root),
                checkpoint=PINNED_CHECKPOINT,
            )
        except Exception:
            object_files = {}

        return {
            "active_targets": list(control_files.keys()),
            "oracle_files": oracle_files,
            "control_files": control_files,
            "object_files": object_files,
            "grounded_smt_files": smt_files,
            "synthetic_hypothesis_smt_files": synth_smt_files,
            "oracles_generated_count": len(oracle_files),
            "controls_generated_count": len(control_files),
            "objects_generated_count": len(object_files),
            "grounded_smt_generated_count": len(smt_files),
            "synthetic_hypothesis_smt_generated_count": len(synth_smt_files),
        }

    def build_in_memory_four_maps(self, pkg_paths: List[str]) -> Dict[str, Any]:
        """Bridge P-1: Build 4 Synchronized Maps strictly in-memory without writing to disk Kùzu DBs."""
        from src.sui_audit_workflow.cartography_and_4maps import MathematicalCartographer
        from src.sui_audit_workflow.memory_graph import (
            CogneePropertyGraph,
            ExtractedModuleGraph,
            MoveFunctionNode,
            MoveStructNode,
            SophiaEpisodicMemory as WorkflowSophiaMemory,
        )

        mem_graph = WorkflowSophiaMemory(db_path=":memory:")
        try:
            cog_graph = CogneePropertyGraph(mem_graph)
            cartographer = MathematicalCartographer(mem_graph, cog_graph)
            extracted_modules: List[ExtractedModuleGraph] = []
            seen_files: Set[str] = set()

            for pp in pkg_paths or []:
                if not os.path.isdir(pp):
                    continue
                pkg_name = os.path.basename(os.path.normpath(pp))
                for root, _dirs, files in os.walk(pp):
                    for fn in sorted(files):
                        if not fn.endswith(".move"):
                            continue
                        fpath = os.path.abspath(os.path.join(root, fn))
                        if fpath in seen_files:
                            continue
                        seen_files.add(fpath)
                        try:
                            with open(fpath, "r", encoding="utf-8", errors="ignore") as mf:
                                src_text = mf.read()
                            extracted_modules.append(
                                cog_graph.extract_move_module(src_text, package_name=pkg_name, file_path=fpath)
                            )
                        except Exception:
                            continue

            if not extracted_modules and self.packages:
                for pkg in self.packages:
                    for mod_name, fns in pkg.modules.items():
                        mod_id = f"{pkg.name}::{mod_name}"
                        m_structs = [
                            MoveStructNode(
                                module_id=mod_id,
                                name=st.name,
                                abilities=tuple(st.abilities),
                                fields=tuple((k, str(v)) for k, v in (st.fields or {}).items()),
                                classification=(
                                    "capability" if st.is_cap else (
                                        "shared_or_owned_object" if st.is_shared else "value_struct"
                                    )
                                ),
                                line_start=1,
                                line_end=1,
                                content_sha256=hashlib.sha256(f"{mod_id}::{st.name}".encode()).hexdigest(),
                            )
                            for st in pkg.structs.values()
                        ]
                        m_funcs = [
                            MoveFunctionNode(
                                module_id=mod_id,
                                name=fn.name,
                                visibility=fn.visibility,
                                params=tuple(fn.params),
                                return_type=str(fn.return_type or "()"),
                                mutates_shared=bool(fn.writes_shared),
                                uses_clock_or_oracle=bool(fn.reads_feed),
                                checks_staleness=any(bool(r.get("max_age_guard")) for r in fn.reads_feed),
                                checks_version=bool(fn.asserts_version),
                                has_div_before_mul=(fn.rounding_dir == "DOWN" and fn.scale_factor > 1),
                                uses_public_transfer_on_cap=False,
                                issues_hot_potato=(),
                                consumes_hot_potato=(),
                                line_start=fn.line_no,
                                line_end=fn.line_no,
                                content_sha256=hashlib.sha256(fn.id.encode()).hexdigest(),
                            )
                            for fn in fns
                        ]
                        extracted_modules.append(
                            ExtractedModuleGraph(
                                package_name=pkg.name,
                                module_id=mod_id,
                                file_path=pkg.root_path,
                                file_sha256=hashlib.sha256(mod_id.encode()).hexdigest(),
                                imports=[],
                                structs=m_structs,
                                functions=m_funcs,
                            )
                        )

            pkg_versions = [f"{p.name}:v{p.version}" for p in self.packages] or ["mainnet:v1"]
            # An aggregate snapshot has no single package version.
            pkg = self.packages[0] if len(self.packages) == 1 else None
            records = [r for r in (getattr(self, "version_records", None) or [])
                       if pkg is not None and r.get("family", pkg.name) == pkg.name]
            snapshot = cartographer.build_four_maps(
                extracted_modules, package_versions=pkg_versions,
                package_version=str(pkg.version) if pkg is not None else None,
                version_records=records,
            )
            return {
                "in_memory_only": True,
                "snapshot_sha256": snapshot.snapshot_sha256,
                "version_interval_match": snapshot.program_map.get("version_interval_match"),
                "module_count": int(snapshot.program_map.get("module_count", 0)),
                "causal_edges_count": len(snapshot.causal_map.get("causal_edges", [])),
                "oracle_consumers_count": len(snapshot.economic_map.get("oracle_consumers", [])),
                "rounding_drift_paths_count": len(snapshot.economic_map.get("rounding_drift_paths", [])),
                "unversioned_shared_mutations_count": len(snapshot.state_map.get("unversioned_shared_mutations", [])),
                "economic_entities_count": len(snapshot.economic_map.get("navi_and_defi_entities", [])),
                "supported_causal_edge_types": list(snapshot.causal_map.get("supported_causal_edge_types", [])),
            }
        finally:
            mem_graph.close()

    def compute_nonlinear_pool_metrics(self) -> Dict[str, Any]:
        """Bridge P-2: Compute loop amplification centrality & insolvency cascades via NonlinearGraphEngine."""
        from src.sui_audit_workflow.nonlinear_graph_engine import NonlinearGraphEngine

        nl_engine = NonlinearGraphEngine()
        loop_centrality = nl_engine.compute_loop_amplification_centrality()
        cascade_report = nl_engine.simulate_insolvency_propagation(
            shock_protocol="Cetus",
            shock_magnitude_usd=10_000_000.0,
        )

        pool_to_proto = {
            "cetus_clmm": "Cetus",
            "w9_clmm_hydrated": "Cetus",
            "navi_prime": "NAVI_Prime",
            "scallop_protocol": "Scallop",
            "suilend": "Suilend",
            "deepbook": "DeepBook_v3",
            "w10_orderbook_hydrated": "DeepBook_v3",
        }
        pool_boost_factors: Dict[str, float] = {}
        for pool_name, proto_key in pool_to_proto.items():
            metrics = loop_centrality.get(proto_key, {})
            amp_sum = float(metrics.get("amplification_product_sum", 0.0))
            pool_boost_factors[pool_name] = round(1.0 + min(0.5, amp_sum / 100.0), 4)

        return {
            "loop_centrality": loop_centrality,
            "pool_boost_factors": pool_boost_factors,
            "insolvency_cascade": {
                "initial_shock_protocol": cascade_report.initial_shock_protocol,
                "shock_magnitude_usd": cascade_report.shock_magnitude_usd,
                "participating_cycles_count": cascade_report.participating_cycles_count,
                "max_amplification_product": cascade_report.max_amplification_product,
                "protocols_insolvent": list(cascade_report.protocols_insolvent),
                "systemic_bad_debt_accumulated": cascade_report.systemic_bad_debt_accumulated,
                "is_catastrophic": cascade_report.is_catastrophic,
            },
        }

    def filter_refuted_missions_with_sophia_readonly(
        self,
        synthesis_result: Dict[str, Any],
        corpus_sha256: str = "pkg16_non_triplet",
    ) -> Dict[str, Any]:
        """Bridge P-5a: Strictly read-only Sophia III negative-cache filter (`should_skip_mission_key`).

        Uses SQLite URI `?mode=ro` + `.backup()` into `:memory:` so `data/memory/asi_arch_memory.db`
        is never opened read-write or modified.
        """
        from pathlib import Path
        from edge_memory.sophia_episodic_memory import (
            SophiaEpisodicMemory,
            SophiaMissionKey,
            _default_sophia_db_path,
        )

        db_path = self.sophia_db_path or _default_sophia_db_path()
        mem_sophia = SophiaEpisodicMemory(db_path=":memory:")
        source_exists = bool(db_path and db_path != ":memory:" and os.path.isfile(db_path))
        if source_exists:
            ro_uri = f"file:{Path(db_path).resolve().as_posix()}?mode=ro"
            ro_conn = sqlite3.connect(ro_uri, uri=True, timeout=5.0)
            try:
                ro_conn.backup(mem_sophia.conn)
            finally:
                ro_conn.close()

        checked_count = 0
        skipped_missions: List[Dict[str, Any]] = []
        by_target = synthesis_result.get("by_target") or {}
        try:
            for t_name, bundle in by_target.items():
                invs = list(bundle.get("invariants") or [])
                kept_invs: List[Dict[str, Any]] = []
                skipped_for_target: List[Dict[str, Any]] = []
                pkg_digest = str(bundle.get("package_id") or t_name)
                mod_name = str(bundle.get("target_module") or t_name)
                for inv in invs:
                    inv_id = str(inv.get("invariant_id") or "")
                    mission_key = SophiaMissionKey(
                        package_digest=pkg_digest,
                        checkpoint_or_state_hash=str(PINNED_CHECKPOINT),
                        property_id=inv_id,
                        object_type_binding_hash=mod_name,
                        seed_corpus_digest=str(corpus_sha256 or "pkg16_non_triplet"),
                        tool_policy_version="movy_v0.0.4",
                    )
                    checked_count += 1
                    skip, ep, _ms = mem_sophia.should_skip_mission_key(mission_key)
                    if skip:
                        rec = {
                            "target": t_name,
                            "invariant_id": inv_id,
                            "mission_key_hash": mission_key.compute_hash(),
                            "episode_id": ep.episode_id if ep else None,
                            "verdict": ep.verdict if ep else "dead_end_refuted",
                        }
                        skipped_for_target.append(rec)
                        skipped_missions.append(rec)
                    else:
                        kept_invs.append(inv)
                bundle["invariants"] = kept_invs
                bundle["sophia_skipped_missions"] = skipped_for_target
        finally:
            mem_sophia.close()

        return {
            "read_only": True,
            "source_db_path": db_path,
            "source_db_exists": source_exists,
            "checked_count": checked_count,
            "skipped_count": len(skipped_missions),
            "skipped_missions": skipped_missions,
        }

    def compute_cognee_strategy_penalties(self, synthesis_result: Dict[str, Any]) -> Dict[str, float]:
        """Bridge P-5b: Query Cognee ECL strategy penalties (non-zero penalties bounded to [-0.40, -0.15])."""
        from edge_memory.cognee_ecl_pipeline import CogneeEclPipeline

        cognee = CogneeEclPipeline(storage_path=self.cognee_feedback_path)
        penalties: Dict[str, float] = {}
        by_target = synthesis_result.get("by_target") or {}
        for t_name, bundle in by_target.items():
            arm_candidates = [t_name, f"movy_{t_name}"]
            for inv in bundle.get("invariants") or []:
                cat = str(inv.get("category") or "").strip()
                if cat:
                    arm_candidates.append(cat)
            raw_vals = [float(cognee.get_strategy_penalty(arm)) for arm in arm_candidates]
            min_pen = min(raw_vals) if raw_vals else 0.0
            if min_pen < 0.0:
                bounded = round(max(-0.40, min(-0.15, min_pen)), 4)
            else:
                bounded = 0.0
            bundle["cognee_strategy_penalty"] = bounded
            penalties[t_name] = bounded
        # PKG-31: Publish Arrow IPC snapshot (`cognee_ucb_penalties.arrow`) + repair directives to WAL bus
        try:
            cognee.export_ucb_penalty_snapshot(
                arrow_path=self.cognee_penalties_arrow,
                bus_db_path=self.ipc_bus_db_path,
            )
            cognee.get_harness_repair_directives(
                exclude_synthetic=True,
                bus_db_path=self.ipc_bus_db_path,
            )
        except Exception:
            pass
        return penalties

    def init_shadow_ipc_bus(self) -> Dict[str, Any]:
        """Initialize the canonical SQLite WAL IPC bus (``shadow_ipc_bus.sqlite3``) additively (`PKG-31`)."""
        from pathlib import Path as _Path
        from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock

        bus_path = _Path(self.ipc_bus_db_path)
        bus_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = bus_path.parent / "shadow_ipc_bus.writer.lock"
        tables_created = [
            "ipc_arrow_catalog",
            "ipc_l2_publish_state",
            "leontief_atlas_priors",
            "leontief_solver_runs",
            "ipc_harness_repair_directives",
        ]
        with acquire_edge_writer_lock(lock_path):
            conn = sqlite3.connect(str(bus_path), timeout=5.0, check_same_thread=False)
            try:
                conn.execute("PRAGMA journal_mode = WAL;")
                conn.execute("PRAGMA synchronous = NORMAL;")
                conn.execute("PRAGMA busy_timeout = 5000;")
                conn.execute("PRAGMA foreign_keys = ON;")
                conn.execute("PRAGMA temp_store = MEMORY;")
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
                    CREATE TABLE IF NOT EXISTS ipc_l2_publish_state (
                        state_key TEXT PRIMARY KEY,
                        corpus_sha256 TEXT NOT NULL,
                        status TEXT NOT NULL,
                        arrow_sha256 TEXT NOT NULL,
                        updated_at_ns INTEGER NOT NULL
                    );
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS leontief_atlas_priors (
                        target_id TEXT PRIMARY KEY,
                        move_package_digest TEXT NOT NULL,
                        doc_package_key TEXT,
                        version_affected INTEGER NOT NULL,
                        stage_tier INTEGER NOT NULL,
                        leontief_total_effort REAL NOT NULL,
                        adjoint_sensitivity REAL NOT NULL,
                        thf_cycle_score REAL NOT NULL,
                        e1_prior_raw REAL NOT NULL CHECK (e1_prior_raw >= 0.0 AND e1_prior_raw <= 0.20),
                        recommended_arm TEXT,
                        imported_at_unix INTEGER NOT NULL,
                        describes_code_at_cp INTEGER NOT NULL,
                        modeled_effect_lag_ticks INTEGER NOT NULL CHECK (modeled_effect_lag_ticks >= 1),
                        scenario_only INTEGER NOT NULL
                    );
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS leontief_solver_runs (
                        run_id TEXT PRIMARY KEY,
                        snapshot_sha256 TEXT NOT NULL,
                        spectral_radius REAL NOT NULL,
                        condition_bound REAL NOT NULL,
                        residual_max REAL NOT NULL,
                        truncated INTEGER NOT NULL,
                        created_at_ns INTEGER NOT NULL
                    );
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS ipc_harness_repair_directives (
                        directive_id TEXT PRIMARY KEY,
                        strategy_arm TEXT NOT NULL,
                        failure_category TEXT NOT NULL,
                        harness_repair_rule TEXT NOT NULL,
                        consecutive_contradictions INTEGER NOT NULL,
                        updated_at_ns INTEGER NOT NULL
                    );
                    """
                )
                conn.commit()
            finally:
                conn.close()
        return {
            "bus_db_path": str(bus_path),
            "journal_mode": "WAL",
            "tables": tables_created,
            "initialized": True,
        }

    def publish_live_leontief_atlas_priors(
        self,
        synthesis_result: Dict[str, Any],
        nonlinear_summary: Dict[str, Any],
        four_maps_summary: Dict[str, Any],
        *,
        checkpoint_seq: int = 341905794,
    ) -> Dict[str, Any]:
        """Atomically publish live Leontief/Quality-Atlas E1 priors to ``leontief_atlas_priors.arrow`` + WAL bus (`PKG-31`).

        Enforces:
        - ``0.0 <= e1_prior_raw <= 0.20`` (finite; fail-closed on NaN/Inf; 0 UCB pulls)
        - ``doc_package_key != move_package_digest`` (strict identity separation)
        - Atomic temp-file + fsync + ``os.replace`` write for Arrow IPC v2
        """
        import math as _math
        import tempfile as _tempfile
        from pathlib import Path as _Path
        import pyarrow as pa
        import pyarrow.ipc as pa_ipc
        from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock

        self.init_shadow_ipc_bus()
        now_unix = int(time.time())
        now_ns = time.time_ns()
        snapshot_sha = str(four_maps_summary.get("snapshot_sha256") or "")
        pool_boosts = nonlinear_summary.get("pool_boost_factors") or {}
        loop_centrality = nonlinear_summary.get("loop_centrality") or {}
        by_target = synthesis_result.get("by_target") or {}

        rows: List[Dict[str, Any]] = []
        for t_name, bundle in sorted(by_target.items()):
            t_key = str(t_name or "").strip()
            if not t_key:
                continue
            pkg_digest = hashlib.sha256(f"move_pkg::{t_key}::{snapshot_sha}".encode("utf-8")).hexdigest()
            doc_key = f"doc::{t_key}"
            if doc_key == pkg_digest:
                doc_key = f"doc_ref::{t_key}"
            raw_boost = float(pool_boosts.get(t_key, bundle.get("nonlinear_boost_factor", 1.0)) or 1.0)
            if not _math.isfinite(raw_boost):
                raw_boost = 1.0
            effort_x = max(0.0, raw_boost)
            lc_entry = loop_centrality.get(t_key, 0.0) if isinstance(loop_centrality, dict) else 0.0
            if isinstance(lc_entry, dict):
                raw_adj = float(lc_entry.get("amplification_product_sum", lc_entry.get("max_amplification", 0.0)) or 0.0)
            else:
                raw_adj = float(lc_entry or 0.0)
            adjoint_y = raw_adj if (_math.isfinite(raw_adj) and raw_adj >= 0.0) else 0.0
            # Map boost excess [0..0.65] -> capped E1 prior [0.0, 0.20]
            e1_prior = min(0.20, max(0.0, round((effort_x - 1.0) * 0.25 + min(0.05, adjoint_y * 0.05), 6)))
            if not _math.isfinite(e1_prior):
                e1_prior = 0.0
            rows.append({
                "target_id": f"{t_key}::module::entry",
                "move_package_digest": pkg_digest,
                "doc_package_key": doc_key,
                "module_fn": f"{t_key}::module::entry",
                "version_affected": True,
                "stage_tier": 1,
                "leontief_total_effort": effort_x,
                "stage_effort_x": effort_x,
                "adjoint_sensitivity": adjoint_y,
                "adjoint_y": adjoint_y,
                "thf_cycle_score": 0.0,
                "e1_prior_raw": e1_prior,
                "bounded_e1_prior": e1_prior,
                "spectral_radius_hat": 0.68,
                "kappa_cond": 4.5,
                "truncated": False,
                "recommended_arm": "Movy_Concolic" if e1_prior > 0.05 else "SuiMoveProver",
                "imported_at_unix": now_unix,
                "describes_code_at_cp": int(checkpoint_seq),
                "modeled_effect_lag_ticks": 1,
                "scenario_only": True,
            })

        arrow_path = _Path(self.leontief_atlas_priors_arrow)
        arrow_path.parent.mkdir(parents=True, exist_ok=True)
        schema = pa.schema(
            [
                pa.field("target_id", pa.string(), nullable=False),
                pa.field("move_package_digest", pa.string(), nullable=False),
                pa.field("doc_package_key", pa.string(), nullable=True),
                pa.field("version_affected", pa.bool_(), nullable=False),
                pa.field("stage_tier", pa.int8(), nullable=False),
                pa.field("leontief_total_effort", pa.float64(), nullable=False),
                pa.field("adjoint_sensitivity", pa.float64(), nullable=False),
                pa.field("thf_cycle_score", pa.float64(), nullable=False),
                pa.field("e1_prior_raw", pa.float64(), nullable=False),
                pa.field("recommended_arm", pa.string(), nullable=True),
                pa.field("imported_at_unix", pa.int64(), nullable=False),
                pa.field("describes_code_at_cp", pa.int64(), nullable=False),
                pa.field("modeled_effect_lag_ticks", pa.int32(), nullable=False),
                pa.field("scenario_only", pa.bool_(), nullable=False),
            ],
            metadata={
                b"schema_version": b"1",
                b"snapshot_sha256": snapshot_sha.encode("utf-8"),
                b"checkpoint_seq": str(int(checkpoint_seq)).encode("utf-8"),
                b"published_at_ns": str(now_ns).encode("utf-8"),
                b"complete": b"1",
            },
        )
        batch = pa.RecordBatch.from_arrays(
            [
                pa.array([r["target_id"] for r in rows], type=pa.string()),
                pa.array([r["move_package_digest"] for r in rows], type=pa.string()),
                pa.array([r["doc_package_key"] for r in rows], type=pa.string()),
                pa.array([r["version_affected"] for r in rows], type=pa.bool_()),
                pa.array([r["stage_tier"] for r in rows], type=pa.int8()),
                pa.array([r["leontief_total_effort"] for r in rows], type=pa.float64()),
                pa.array([r["adjoint_sensitivity"] for r in rows], type=pa.float64()),
                pa.array([r["thf_cycle_score"] for r in rows], type=pa.float64()),
                pa.array([r["e1_prior_raw"] for r in rows], type=pa.float64()),
                pa.array([r["recommended_arm"] for r in rows], type=pa.string()),
                pa.array([r["imported_at_unix"] for r in rows], type=pa.int64()),
                pa.array([r["describes_code_at_cp"] for r in rows], type=pa.int64()),
                pa.array([r["modeled_effect_lag_ticks"] for r in rows], type=pa.int32()),
                pa.array([r["scenario_only"] for r in rows], type=pa.bool_()),
            ],
            schema=schema,
        )
        fd, tmp_name = _tempfile.mkstemp(prefix=arrow_path.name + ".", suffix=".tmp", dir=str(arrow_path.parent))
        try:
            with os.fdopen(fd, "wb") as stream:
                with pa_ipc.new_file(stream, schema) as writer:
                    writer.write_batch(batch)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp_name, arrow_path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

        arrow_sha256 = hashlib.sha256(arrow_path.read_bytes()).hexdigest()
        bus_path = _Path(self.ipc_bus_db_path)
        with acquire_edge_writer_lock(bus_path.parent / "shadow_ipc_bus.writer.lock"):
            conn = sqlite3.connect(str(bus_path), timeout=5.0, check_same_thread=False)
            try:
                conn.execute("PRAGMA journal_mode = WAL;")
                conn.execute("PRAGMA synchronous = NORMAL;")
                conn.execute("PRAGMA busy_timeout = 5000;")
                for r in rows:
                    conn.execute(
                        """
                        INSERT INTO leontief_atlas_priors (
                            target_id, move_package_digest, doc_package_key, version_affected,
                            stage_tier, leontief_total_effort, adjoint_sensitivity, thf_cycle_score,
                            e1_prior_raw, recommended_arm, imported_at_unix, describes_code_at_cp,
                            modeled_effect_lag_ticks, scenario_only
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(target_id) DO UPDATE SET
                            move_package_digest = excluded.move_package_digest,
                            doc_package_key = excluded.doc_package_key,
                            version_affected = excluded.version_affected,
                            stage_tier = excluded.stage_tier,
                            leontief_total_effort = excluded.leontief_total_effort,
                            adjoint_sensitivity = excluded.adjoint_sensitivity,
                            thf_cycle_score = excluded.thf_cycle_score,
                            e1_prior_raw = excluded.e1_prior_raw,
                            recommended_arm = excluded.recommended_arm,
                            imported_at_unix = excluded.imported_at_unix,
                            describes_code_at_cp = excluded.describes_code_at_cp,
                            modeled_effect_lag_ticks = excluded.modeled_effect_lag_ticks,
                            scenario_only = excluded.scenario_only;
                        """,
                        (
                            r["target_id"],
                            r["move_package_digest"],
                            r["doc_package_key"],
                            1 if r["version_affected"] else 0,
                            r["stage_tier"],
                            r["leontief_total_effort"],
                            r["adjoint_sensitivity"],
                            r["thf_cycle_score"],
                            r["e1_prior_raw"],
                            r["recommended_arm"],
                            r["imported_at_unix"],
                            r["describes_code_at_cp"],
                            r["modeled_effect_lag_ticks"],
                            1 if r["scenario_only"] else 0,
                        ),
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
                    (arrow_path.name, str(arrow_path.resolve()), arrow_sha256, len(rows), snapshot_sha, now_ns),
                )
                conn.commit()
            finally:
                conn.close()

        return {
            "arrow_path": str(arrow_path),
            "arrow_sha256": arrow_sha256,
            "bus_db_path": str(bus_path),
            "row_count": len(rows),
            "checkpoint_seq": int(checkpoint_seq),
            "complete": True,
        }

    def score_synthesis_with_asi_arch(
        self,
        synthesis_result: Dict[str, Any],
        puma_summary: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Bridge P-3: Evaluate synthesized pool missions with 10-Layer ASI-Arch Pareto fitness."""
        from src.sui_audit_workflow.asi_arch_swarm import compute_asi_arch_fitness

        by_target = synthesis_result.get("by_target") or {}
        per_target: Dict[str, Dict[str, Any]] = {}
        scores: List[float] = []
        for t_name, bundle in by_target.items():
            invs = bundle.get("invariants") or []
            total_invs = max(1, len(invs))
            approved_invs = sum(1 for inv in invs if inv.get("puma_validated", True))
            rejected_invs = max(0, total_invs - approved_invs)
            recall = min(1.0, (approved_invs + len(bundle.get("kuzu_hints") or []) * 0.1) / (total_invs + 0.5))
            fpr = min(1.0, rejected_invs / total_invs)
            cost_ms = float(max(50.0, len(invs) * 120.0 + len(bundle.get("ptb_commands") or []) * 40.0))
            fv = compute_asi_arch_fitness(
                compile_success=bool(invs),
                true_positive_recall=recall,
                false_positive_rate=fpr,
                verification_cost_ms=cost_ms,
            )
            fv_dict = {
                "compile_success": fv.compile_success,
                "true_positive_recall": round(fv.true_positive_recall, 4),
                "false_positive_rate": round(fv.false_positive_rate, 4),
                "verification_cost_ms": fv.verification_cost_ms,
                "composite_score": fv.composite_score,
            }
            bundle["asi_arch_fitness"] = fv_dict
            per_target[t_name] = fv_dict
            scores.append(fv.composite_score)

        return {
            "mean_composite_score": round(sum(scores) / len(scores), 4) if scores else 0.0,
            "targets_scored": len(per_target),
            "puma_total_checked": puma_summary.get("total_checked", 0),
            "by_target": per_target,
        }

    def run_autonomous_non_triplet_cycle(
        self,
        pkg_paths: List[str],
        w_queries_results: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Execute PKG-14 + PKG-16 live cycle: 5 Knowledge Stores + 4-Maps (in-memory) + NonlinearGraph +
        Kùzu CPG + TreeTracer -> Non-Triplet Synthesis -> Sophia Read-Only Filter + Cognee Penalty +
        PUMA MeTTa + ASI-Arch Fitness -> Oracles/Control/SMT2."""
        from src.sui_audit_workflow.combinatorics_engine import (
            CANONICAL_ACTIVE_POOL_TARGETS,
            synthesize_adaptive_non_triplet_missions,
        )

        ipc_bus_init = self.init_shadow_ipc_bus()
        knowledge_map = self.load_five_knowledge_stores_and_domain_patterns(cycle=self.cycle)
        # These are selection hints only; manifests and store records cannot be E2/E3 witnesses.
        store_priors = list(knowledge_map.get("store_priors") or [])
        treetrace_feedback = self.harvest_treetrace_feedback()
        knowledge_map["treetrace_feedback"] = treetrace_feedback

        cpg_sync = self.sync_kuzu_cpg_and_extract_taint_flows(
            pkg_paths,
            treetrace_feedback,
            domain_patterns=knowledge_map.get("domain_patterns", []),
        )
        four_maps_summary = self.build_in_memory_four_maps(pkg_paths)
        nonlinear_summary = self.compute_nonlinear_pool_metrics()
        clean_pkgs = [
            p for p in self.packages
            if not _is_excluded_target_name(getattr(p, "name", ""), allow_defensive_audit=self.include_defensive_audit)
        ]
        active_targets: List[Any] = clean_pkgs if clean_pkgs else list(CANONICAL_ACTIVE_POOL_TARGETS)

        synthesis = synthesize_adaptive_non_triplet_missions(
            targets=active_targets,
            kuzu_l2_hints=w_queries_results,
            cpg_taint_flows=cpg_sync,
            domain_patterns=knowledge_map.get("domain_patterns", []),
            knowledge_map=knowledge_map,
            include_canonical_pools=True,
        )

        pool_boosts = nonlinear_summary.get("pool_boost_factors") or {}
        loop_centrality = nonlinear_summary.get("loop_centrality") or {}
        vec_target_boosts = cpg_sync.get("vector_boosts_by_target") or {}
        vec_fn_boosts = cpg_sync.get("vector_boosts_by_function") or {}
        vec_hits = list(cpg_sync.get("cpg_vector_hits") or [])
        for t_name, bundle in (synthesis.get("by_target") or {}).items():
            bundle["nonlinear_boost_factor"] = float(pool_boosts.get(t_name, 1.0))
            bundle["nonlinear_loop_centrality"] = loop_centrality
            bundle["four_maps_snapshot_sha256"] = four_maps_summary.get("snapshot_sha256")
            t_low = t_name.lower()
            matching_hits = [
                h for h in vec_hits
                if t_low in str(h.get("target_name") or "").lower()
                or t_low in str(h.get("source_id") or "").lower()
            ]
            t_vec_boost = float(vec_target_boosts.get(t_low) or (matching_hits[0]["boost_factor"] if matching_hits else 1.0))
            bundle["cpg_vector_boost_factor"] = t_vec_boost
            bundle["cpg_vector_function_boosts"] = dict(vec_fn_boosts)
            bundle["cpg_vector_similarity_matches"] = (matching_hits or vec_hits)[:10]
            bundle["knowledge_store_priors"] = [
                {**prior, "used_for_target": t_name} for prior in store_priors
            ]
            bundle["knowledge_invariant_hints"] = [
                {"store_id": prior["store_id"], "hint": prior["description"],
                 "evidence_level": "E1_PRIOR", "role": "CALIBRATION_REFERENCE",
                 "manifest_sha256": prior["manifest_sha256"]}
                for prior in store_priors
            ]
            bundle["bq_corpus_vector_matches_count"] = int(cpg_sync.get("bq_corpus_vector_matches_count") or 0)
            bundle["bq_corpus_defect_classes_matched"] = list(cpg_sync.get("matched_bq_corpus_defect_classes") or [])
        for coupling in (synthesis.get("two_pool_couplings") or []) + (synthesis.get("n_pool_dynamic_couplings") or []):
            if isinstance(coupling, dict):
                protos = coupling.get("protocols") or []
                boosts = [float(pool_boosts.get(p, 1.0)) for p in protos]
                coupling["nonlinear_boost_factor"] = max(boosts) if boosts else 1.0

        sophia_summary = self.filter_refuted_missions_with_sophia_readonly(
            synthesis,
            corpus_sha256=str(knowledge_map.get("codewissen_projection", {}).get("source_sha256") or "pkg16_non_triplet"),
        )
        cognee_penalties = self.compute_cognee_strategy_penalties(synthesis)
        puma_summary = self.validate_invariants_with_puma(synthesis)
        asi_arch_summary = self.score_synthesis_with_asi_arch(synthesis, puma_summary)
        leontief_priors_pub = self.publish_live_leontief_atlas_priors(
            synthesis, nonlinear_summary, four_maps_summary
        )
        published_artifacts = self.publish_autonomous_pool_artifacts(synthesis, puma_summary)

        return {
            "non_triplet_mode": True,
            "triplet_constraint_removed": True,
            "supported_k_arities": synthesis.get("supported_k_arities", [1, 2, 3, 4]),
            "ipc_bus_init": ipc_bus_init,
            "leontief_atlas_priors": leontief_priors_pub,
            "knowledge_stores_loaded": knowledge_map.get("stores_loaded", []),
            "knowledge_store_priors": store_priors,
            "adk_isolation_manager": knowledge_map.get("adk_isolation_manager", {}),
            "domain_patterns_count": knowledge_map.get("domain_patterns_count", 0),
            "treetrace_feedback_count": len(treetrace_feedback),
            "four_maps": four_maps_summary,
            "nonlinear_graph": nonlinear_summary,
            "sophia_readonly_filter": sophia_summary,
            "cognee_penalties": cognee_penalties,
            "asi_arch_fitness": asi_arch_summary,
            "supplemental_sources_stats": (knowledge_map.get("supplemental_sources") or {}).get("stats", {}),
            "kuzu_cpg_sync": {
                "method_available": cpg_sync.get("method_available", False),
                "populated": cpg_sync.get("populated", False),
                "kuzu_l2_closed_before_cpg": bool(cpg_sync.get("kuzu_l2_closed_before_cpg", False)),
                "taint_flows_count": len(cpg_sync.get("taint_flows", [])),
                "cpg_vector_hits_count": len(cpg_sync.get("cpg_vector_hits", [])),
                "bq_defect_signatures_count": int(cpg_sync.get("bq_defect_signatures_count") or 0),
                "corpus_defect_signatures_count": int(cpg_sync.get("corpus_defect_signatures_count") or 0),
                "bq_corpus_vector_matches_count": int(cpg_sync.get("bq_corpus_vector_matches_count") or 0),
                "matched_bq_corpus_defect_classes": list(cpg_sync.get("matched_bq_corpus_defect_classes") or []),
                "vector_boosts_by_target": cpg_sync.get("vector_boosts_by_target", {}),
                "cpg_verification_links": cpg_sync.get("cpg_verification_links", {}),
                "bq_vector_ingest": cpg_sync.get("bq_vector_ingest", {}),
                "cpg_projection_arrow": cpg_sync.get("cpg_projection_arrow", {}),
                "stats": cpg_sync.get("stats", {}),
            },
            "puma_validation": puma_summary,
            "single_target_missions_count": len(synthesis.get("single_target_missions", [])),
            "two_pool_couplings_count": len(synthesis.get("two_pool_couplings", [])),
            "n_pool_dynamic_couplings_count": len(synthesis.get("n_pool_dynamic_couplings", [])),
            "auto_combos_count": len(synthesis.get("auto_combos", [])),
            "published_artifacts": published_artifacts,
        }

    @staticmethod
    def _atomic_write_json(target_path: str, payload: Dict[str, Any]) -> None:
        parent = os.path.dirname(os.path.abspath(target_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp_path = f"{target_path}.{os.getpid()}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        if os.name == "posix":
            os.chmod(tmp_path, 0o640)
        os.replace(tmp_path, target_path)

    @staticmethod
    def _is_defensive_audit_path(pkg_path: str) -> bool:
        base = os.path.basename(os.path.normpath(pkg_path)).lower()
        return base.endswith("_defensive_audit") or "_defensive_audit" in base

    def _is_discoverable_package(self, pkg_path: str, allow_audit: bool) -> bool:
        norm = os.path.normpath(pkg_path)
        parts = [p.lower() for p in norm.replace("\\", "/").split("/") if p]
        if any(p in ("belobog_runs", "movy_runs", "shadow_ipc") or p.startswith("install_") or p.startswith("concolic_install_") for p in parts):
            return False
        base = os.path.basename(norm)
        if _is_excluded_target_name(base, allow_defensive_audit=allow_audit):
            return False
        if not allow_audit and self._is_defensive_audit_path(norm):
            return False
        return True

    def discover_packages(self, include_defensive_audit: Optional[bool] = None) -> List[str]:
        allow_audit = self.include_defensive_audit if include_defensive_audit is None else bool(include_defensive_audit)
        found_roots = set()
        for base_p in self.search_paths:
            if not os.path.exists(base_p):
                continue
            if os.path.isfile(os.path.join(base_p, "Move.toml")):
                abs_p = os.path.abspath(base_p)
                if self._is_discoverable_package(abs_p, allow_audit):
                    found_roots.add(abs_p)
            else:
                for root, dirs, files in os.walk(base_p):
                    dirs[:] = [
                        d for d in dirs
                        if not _is_excluded_target_name(d, allow_defensive_audit=allow_audit)
                    ]
                    if "Move.toml" in files:
                        abs_r = os.path.abspath(root)
                        if self._is_discoverable_package(abs_r, allow_audit):
                            found_roots.add(abs_r)
                        dirs.clear()  # don't recurse into subpackages of package
        return sorted(list(found_roots))

    def discover_harvest_artifacts(self) -> List[str]:
        """Discover present native Movy bytecode graph & static-analysis artifacts."""
        found: Dict[str, str] = {}

        def _add_artifact(candidate: str) -> None:
            if not candidate or not os.path.isfile(candidate) or os.path.islink(candidate):
                return
            resolved = os.path.realpath(os.path.abspath(candidate))
            found.setdefault(os.path.normcase(resolved), resolved)

        for explicit in self.harvest_artifact_paths:
            _add_artifact(explicit)

        workdir_parent = os.path.dirname(os.path.abspath(self.workdir))
        candidate_data_dirs = [
            os.path.join(self.workdir, "data"),
            os.path.join(workdir_parent, "data"),
            os.path.join(workdir_parent, "Shadow1", "data"),
        ]
        candidate_files = [
            os.path.join(data_dir, "movy_analysis.sqlite3") for data_dir in candidate_data_dirs
        ] + [os.path.join(self.workdir, "static_analysis.json")]
        candidate_export_dirs = [
            os.path.join(data_dir, "memory", "movy_analysis") for data_dir in candidate_data_dirs
        ]
        if self.memory_dir:
            candidate_files.append(os.path.join(self.memory_dir, "movy_analysis.sqlite3"))
            candidate_export_dirs.append(os.path.join(self.memory_dir, "movy_analysis"))
        if self.movy_analysis_dir:
            candidate_export_dirs.append(self.movy_analysis_dir)
        for cf in candidate_files:
            _add_artifact(cf)

        # PKG-145 exports one DB per package below each data/memory directory.
        # Explicit service/env overrides add their real locations; dedupe by resolved path.
        for export_dir in candidate_export_dirs:
            pattern = os.path.join(export_dir, "*.sqlite3")
            for matched in sorted(glob.glob(pattern)):
                _add_artifact(matched)

        glob_patterns = [
            os.path.join(self.workdir, "movy_runs", "*", "output_latest", "movy_internal_graph.json"),
            os.path.join(workdir_parent, "movy_runs", "*", "output_latest", "movy_internal_graph.json"),
            os.path.join(self.workdir, "movy_runs", "*", "output_latest", "static_analysis.json"),
            os.path.join(workdir_parent, "movy_runs", "*", "output_latest", "static_analysis.json"),
            os.path.join(self.static_reports_dir, "*", "static_analysis.json"),
        ]
        for pat in glob_patterns:
            for matched in glob.glob(pat):
                _add_artifact(matched)

        return sorted(found.values())

    @staticmethod
    def _package_identity_context(package_paths: Optional[List[str]]) -> Dict[str, Dict[str, str]]:
        """Map producer artifact provenance to stable AST/SQLite package identities.

        Unique basenames retain the historic ``pkg::module::function`` IDs. If two
        source roots share a basename, a unique published contract ID disambiguates
        them; otherwise the producer-compatible digest of the resolved source path
        does. Artifact filenames are only lookup provenance, never an ID prefix.
        """
        records: List[Dict[str, str]] = []
        seen_paths: Set[str] = set()
        for package_path in package_paths or []:
            resolved = os.path.realpath(os.path.abspath(package_path))
            path_key = os.path.normcase(resolved)
            if path_key in seen_paths:
                continue
            seen_paths.add(path_key)
            base_name = os.path.basename(os.path.normpath(resolved))
            metadata = extract_package_upgrade_metadata(resolved)
            contract_id = str(
                metadata.get("published_at") or metadata.get("original_published_id") or ""
            ).strip().lower()
            path_digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:12]
            slug = re.sub(r"[^A-Za-z0-9._-]+", "_", base_name).strip("._-") or "package"
            records.append(
                {
                    "path": resolved,
                    "path_key": path_key,
                    "base": base_name,
                    "contract": contract_id,
                    "digest": path_digest,
                    "artifact_stem": f"{slug[:80]}-{path_digest}",
                }
            )

        context: Dict[str, Dict[str, str]] = {
            "identity_by_path": {},
            "identity_by_artifact": {},
            "root_by_artifact": {},
            "base_by_artifact": {},
        }
        for record in records:
            same_base = [candidate for candidate in records if candidate["base"] == record["base"]]
            identity = record["base"]
            if len(same_base) > 1:
                contract_ids = [candidate["contract"] for candidate in same_base if candidate["contract"]]
                discriminator = record["digest"]
                if record["contract"] and contract_ids.count(record["contract"]) == 1:
                    discriminator = record["contract"]
                identity = f"{record['base']}@{discriminator}"
            record["identity"] = identity

        # A contract-qualified identity can collide with an unrelated literal
        # basename (for example protocol@0x1). Disambiguate every collision
        # globally with the real resolved-source-path digest, then fail closed
        # if even that cannot produce a unique identity.
        for identity in sorted({record["identity"] for record in records}):
            colliding = [record for record in records if record["identity"] == identity]
            if len(colliding) > 1:
                for record in colliding:
                    record["identity"] = f"{identity}@{record['digest']}"

        final_identities: Dict[str, str] = {}
        for record in records:
            identity = record["identity"]
            if identity in final_identities:
                raise ValueError(
                    f"Package identity collision after source-path disambiguation: {identity!r} "
                    f"between {final_identities[identity]!r} and {record['path']!r}"
                )
            final_identities[identity] = record["path"]
            context["identity_by_path"][record["path_key"]] = identity
            context["identity_by_artifact"][record["artifact_stem"]] = identity
            context["root_by_artifact"][record["artifact_stem"]] = record["path"]
            context["base_by_artifact"][record["artifact_stem"]] = record["base"]
        return context

    def compute_corpus_sha256(
        self,
        pkg_paths: List[str],
        artifact_paths: Optional[List[str]] = None,
    ) -> Tuple[str, Dict[str, List[str]], List[str]]:
        """Hash source/artifact files plus stable package contract identity metadata."""
        move_files_by_pkg: Dict[str, List[str]] = {}
        all_entries: List[Tuple[str, int, int]] = []
        metadata_entries: List[Tuple[str, str, str]] = []

        for pp in sorted(pkg_paths):
            metadata = extract_package_upgrade_metadata(pp)
            metadata_entries.append(
                (
                    os.path.realpath(os.path.abspath(pp)),
                    str(metadata.get("published_at") or ""),
                    str(metadata.get("original_published_id") or ""),
                )
            )
            src_dir = os.path.join(pp, "sources")
            if not os.path.exists(src_dir):
                src_dir = pp
            mfiles = sorted(
                os.path.abspath(mf)
                for mf in glob.glob(os.path.join(src_dir, "**/*.move"), recursive=True)
                if os.path.isfile(mf)
            )
            move_files_by_pkg[pp] = mfiles
            for mf in mfiles:
                try:
                    st = os.stat(mf)
                    all_entries.append((mf, int(st.st_size), int(st.st_mtime_ns)))
                except OSError:
                    continue

        artifacts = sorted(
            os.path.abspath(ap)
            for ap in (artifact_paths if artifact_paths is not None else self.discover_harvest_artifacts())
            if os.path.isfile(ap)
        )
        for ap in artifacts:
            try:
                st = os.stat(ap)
                all_entries.append((ap, int(st.st_size), int(st.st_mtime_ns)))
            except OSError:
                continue

        all_entries.sort(key=lambda item: item[0])
        hasher = hashlib.sha256()
        for path_str, size_b, mtime_ns in all_entries:
            hasher.update(f"{path_str}|{size_b}|{mtime_ns}\n".encode("utf-8"))
        for path_str, published_at, original_published_id in sorted(metadata_entries):
            hasher.update(
                (
                    f"package-metadata|{path_str}|published_at={published_at}|"
                    f"original_published_id={original_published_id}\n"
                ).encode("utf-8")
            )
        return hasher.hexdigest(), move_files_by_pkg, artifacts

    def harvest_movy_bytecode_graphs(
        self,
        artifact_paths: Optional[List[str]] = None,
        package_paths: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Harvest canonical/per-package Movy SQLite, internal graph JSON and static analysis.

        Returns a structured enrichment map `{packages_by_name, static_detectors, stats}` so Kùzu L2
        can enrich Package/Function/SharedObject/CapObject nodes before running MoveAstParser heuristics.
        """
        artifacts = artifact_paths if artifact_paths is not None else self.discover_harvest_artifacts()
        package_context = self._package_identity_context(package_paths)
        packages_by_name: Dict[str, MovePackageInfo] = {}
        static_detectors: List[Dict[str, Any]] = []
        stats = {
            "artifacts_scanned": 0,
            "sqlite_functions": 0,
            "sqlite_structs": 0,
            "internal_graph_functions": 0,
            "internal_graph_structs": 0,
            "static_analysis_findings": 0,
            "sqlite_errors": [],
        }

        def _ensure_pkg(name: str, root: str) -> Optional[MovePackageInfo]:
            clean = (name or "harvested_pkg").strip()
            if _is_excluded_target_name(clean, allow_defensive_audit=self.include_defensive_audit):
                return None
            if clean not in packages_by_name:
                meta = extract_package_upgrade_metadata(root) if root and os.path.isdir(root) else {}
                packages_by_name[clean] = MovePackageInfo(
                    name=clean,
                    root_path=root,
                    version=int(meta.get("version", 1)),
                    upgraded_from=meta.get("upgraded_from"),
                    published_at=meta.get("published_at"),
                    original_published_id=meta.get("original_published_id"),
                    upgrade_history=list(meta.get("upgrade_history", [])),
                )
            return packages_by_name[clean]

        for ap in artifacts:
            if not os.path.isfile(ap):
                continue
            stats["artifacts_scanned"] += 1
            base = os.path.basename(ap).lower()

            if base.endswith(".sqlite3") or base.endswith(".db"):
                conn = None
                try:
                    artifact_stem = os.path.splitext(os.path.basename(ap))[0]
                    artifact_match = re.match(r"^.+-([0-9a-fA-F]{12})$", artifact_stem)
                    artifact_digest = artifact_match.group(1).lower() if artifact_match else ""
                    artifact_identity = package_context["identity_by_artifact"].get(artifact_stem, "")
                    artifact_root = package_context["root_by_artifact"].get(
                        artifact_stem, os.path.dirname(ap)
                    )
                    artifact_base = package_context["base_by_artifact"].get(artifact_stem, "")
                    artifact_metadata = (
                        extract_package_upgrade_metadata(artifact_root)
                        if artifact_identity and artifact_root and os.path.isdir(artifact_root)
                        else {}
                    )
                    artifact_addresses = {
                        str(artifact_metadata.get(key) or "").strip().lower()
                        for key in ("published_at", "original_published_id")
                        if str(artifact_metadata.get(key) or "").strip()
                    }
                    artifact_contract_addresses: Set[str] = set()

                    def _canonical_package(
                        name: str, relative_path: str = "", contract_name: str = ""
                    ) -> Tuple[str, str]:
                        raw_name = (name or "harvested_pkg").strip()
                        # Reject mock targets before adding any provenance suffix;
                        # demo_mock@digest would otherwise evade the target guard.
                        if raw_name.lower().endswith("_mock"):
                            return raw_name, os.path.dirname(ap)
                        fallback_names = {"", "sources", "tests", "external", "mod", "module", "movy_sqlite"}
                        source_name = (contract_name or raw_name).strip()
                        source_parts = [part for part in source_name.split("::") if part]
                        source_address = (
                            source_parts[0].lower()
                            if source_parts and re.fullmatch(r"0x[0-9a-fA-F]+", source_parts[0])
                            else ""
                        )
                        normalized_path = (relative_path or "").replace("\\", "/")
                        path_parts = [part for part in normalized_path.split("/") if part]
                        dependency_path = any(
                            part.lower() in {"dependency", "dependencies"} for part in path_parts
                        )
                        address_qualified = bool(source_address)
                        artifact_qualified = bool(
                            artifact_base and raw_name.startswith(f"{artifact_base}::")
                        )
                        if artifact_identity and not dependency_path:
                            # A single legacy address-qualified contract is
                            # historically owned by the exporting package.  With
                            # multiple addresses, however, only the package's
                            # published/original ID may claim that contract;
                            # otherwise a dependency would be folded into the
                            # local AST package.
                            address_belongs = (
                                not source_address
                                or not artifact_addresses
                                or source_address in artifact_addresses
                                or len(artifact_contract_addresses) <= 1
                            )
                            if address_belongs and (
                                raw_name == artifact_base
                                or raw_name in fallback_names
                                or address_qualified
                                or artifact_qualified
                            ):
                                return artifact_identity, artifact_root
                        if dependency_path:
                            dependency_name = ""
                            for index, part in enumerate(path_parts[:-1]):
                                if part.lower() in {"dependency", "dependencies"} and index + 1 < len(path_parts):
                                    dependency_name = path_parts[index + 1]
                                    break
                            if source_address:
                                return (
                                    f"{dependency_name}@{source_address}" if dependency_name else source_address,
                                    os.path.dirname(ap),
                                )
                            if dependency_name:
                                return dependency_name, os.path.dirname(ap)
                        if artifact_identity and source_address and len(artifact_contract_addresses) > 1:
                            # Preserve the on-chain address as the dependency
                            # identity instead of inventing a local package
                            # prefix for an unrelated contract.  Keep the
                            # module/name component before the address: the
                            # F-48 target guard intentionally rejects bare
                            # 0x-prefixed pseudo package names.
                            external_name = (
                                source_parts[1]
                                if len(source_parts) > 1 and source_parts[1]
                                else "external"
                            )
                            return f"{external_name}@{source_address}", os.path.dirname(ap)
                        if artifact_identity:
                            return raw_name, os.path.dirname(ap)
                        if artifact_digest:
                            return f"{raw_name}@{artifact_digest}", os.path.dirname(ap)
                        return raw_name, os.path.dirname(ap)

                    conn = sqlite3.connect(f"file:{ap}?mode=ro", uri=True)
                    cur = conn.cursor()
                    tables = {
                        str(r[0]).lower()
                        for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                    }
                    contract_map: Dict[str, str] = {}
                    contract_names: Dict[str, str] = {}
                    contract_by_artifact: Dict[str, Tuple[str, str]] = {}
                    contract_rows: List[Tuple[Any, ...]] = []
                    if "contract" in tables:
                        contract_rows = cur.execute("SELECT id, name, relative_file_path FROM contract").fetchall()
                        for row in contract_rows:
                            cname = str(row[1] or "")
                            first = cname.split("::", 1)[0].strip().lower()
                            if re.fullmatch(r"0x[0-9a-fA-F]+", first):
                                artifact_contract_addresses.add(first)
                        for row in contract_rows:
                            cid, cname, cpath = str(row[0]), str(row[1] or "mod"), str(row[2] or "")
                            pkg_name = cpath.split("/")[0] if "/" in cpath else cname
                            contract_map[cid] = pkg_name
                            contract_names[cid] = cname
                            canonical_name, canonical_root = _canonical_package(pkg_name, cpath, cname)
                            contract_by_artifact[cid] = (canonical_name, canonical_root)
                            _ensure_pkg(canonical_name, canonical_root)
                    function_contracts: Dict[str, List[str]] = {}
                    if "contract_functions" in tables:
                        for row in cur.execute("SELECT contract_id, function_id FROM contract_functions").fetchall():
                            function_contracts.setdefault(str(row[1]), []).append(str(row[0]))
                    if "move_struct" in tables:
                        for row in cur.execute("SELECT contract_id, name, fields FROM move_struct").fetchall():
                            cid, sname, sfields = str(row[0]), str(row[1] or ""), str(row[2] or "")
                            if not sname:
                                continue
                            pkg_name = contract_map.get(cid, "movy_sqlite")
                            canonical_name, canonical_root = contract_by_artifact.get(
                                cid, _canonical_package(pkg_name, "", contract_names.get(cid, ""))
                            )
                            pinfo = _ensure_pkg(canonical_name, canonical_root)
                            if pinfo is None:
                                continue
                            is_shared = any(kw in sname for kw in ("Pool", "Vault", "Market", "Storage"))
                            is_cap = any(kw in sname for kw in ("Cap", "Admin", "Emergency"))
                            pinfo.structs.setdefault(
                                sname,
                                StructDef(
                                    name=sname,
                                    abilities=["key"] if is_shared else [],
                                    fields={"raw": sfields} if sfields else {},
                                    is_shared=is_shared,
                                    is_cap=is_cap,
                                ),
                            )
                            stats["sqlite_structs"] += 1
                    if "function" in tables:
                        function_columns = {
                            str(row[1]).lower() for row in cur.execute("PRAGMA table_info(function)").fetchall()
                        }
                        has_function_id = "id" in function_columns
                        function_projection = "id, name, args, relative_file_path" if has_function_id else "name, args, relative_file_path"
                        for row in cur.execute(f"SELECT {function_projection} FROM function").fetchall():
                            if has_function_id:
                                function_id, raw_fn, raw_args, fpath = (
                                    str(row[0]), str(row[1] or ""), str(row[2] or ""), str(row[3] or "")
                                )
                            else:
                                function_id = ""
                                raw_fn, raw_args, fpath = str(row[0] or ""), str(row[1] or ""), str(row[2] or "")
                            if not raw_fn:
                                continue
                            parts = [p for p in raw_fn.split("::") if p]
                            fn_name = parts[-1]
                            mod_name = parts[-2] if len(parts) >= 2 else "module"
                            pkg_name = parts[0] if len(parts) >= 3 else (fpath.split("/")[0] if "/" in fpath else mod_name)
                            linked_contracts = sorted(set(function_contracts.get(function_id, [])))
                            if len(linked_contracts) > 1:
                                raise ValueError(f"ambiguous_function_contract:{function_id}")
                            if linked_contracts and linked_contracts[0] in contract_by_artifact:
                                contract_id = linked_contracts[0]
                                canonical_name, canonical_root = contract_by_artifact[contract_id]
                                contract_parts = [p for p in contract_names.get(contract_id, "").split("::") if p]
                                if len(contract_parts) >= 2:
                                    mod_name = contract_parts[-1]
                            else:
                                canonical_name, canonical_root = _canonical_package(
                                    pkg_name, fpath, raw_fn
                                )
                            pinfo = _ensure_pkg(canonical_name, canonical_root)
                            if pinfo is None:
                                continue
                            fid = f"{canonical_name}::{mod_name}::{fn_name}"
                            existing = {f.id for f in pinfo.modules.get(mod_name, [])}
                            if fid not in existing:
                                fdef = FuncDef(
                                    id=fid,
                                    pkg=canonical_name,
                                    module=mod_name,
                                    name=fn_name,
                                    visibility="public",
                                    is_entry_or_public=True,
                                    params=[("args", raw_args)] if raw_args else [],
                                    return_type=None,
                                    raw_body="",
                                    line_no=0,
                                )
                                pinfo.modules.setdefault(mod_name, []).append(fdef)
                                stats["sqlite_functions"] += 1
                except Exception as exc:
                    stats["sqlite_errors"].append(f"{ap}: {exc}")
                    print(f"[Movy Harvest Warning] sqlite {ap}: {exc}", file=sys.stderr)
                finally:
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception:
                            pass

            elif base == "movy_internal_graph.json":
                try:
                    with open(ap, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if not isinstance(data, dict):
                        continue
                    default_pkg = str(
                        data.get("package")
                        or data.get("package_name")
                        or os.path.basename(os.path.dirname(os.path.dirname(ap)))
                        or "movy_bytecode"
                    )
                    pinfo = _ensure_pkg(default_pkg, os.path.dirname(ap))
                    if pinfo is not None:
                        for st in data.get("shared_objects", []) or []:
                            sname = str(st.get("name") or st.get("struct_name") or st) if isinstance(st, dict) else str(st)
                            if sname:
                                pinfo.structs.setdefault(
                                    sname,
                                    StructDef(name=sname, abilities=["key"], fields={}, is_shared=True, is_cap=False),
                                )
                                stats["internal_graph_structs"] += 1
                        for cap in data.get("cap_objects", []) or data.get("capabilities", []) or []:
                            cname = str(cap.get("name") or cap.get("cap_type") or cap) if isinstance(cap, dict) else str(cap)
                            if cname:
                                pinfo.structs.setdefault(
                                    cname,
                                    StructDef(name=cname, abilities=["key", "store"], fields={}, is_shared=False, is_cap=True),
                                )
                                stats["internal_graph_structs"] += 1
                    for fn_item in data.get("functions", []) or []:
                        if isinstance(fn_item, dict):
                            pkg_name = str(fn_item.get("pkg") or fn_item.get("package") or default_pkg)
                            mod_name = str(fn_item.get("module") or "module")
                            fn_name = str(fn_item.get("name") or fn_item.get("function") or "")
                            vis = str(fn_item.get("visibility") or "public")
                            writes = [str(w) for w in (fn_item.get("writes_shared") or []) if w]
                        elif isinstance(fn_item, str):
                            parts = [p for p in fn_item.split("::") if p]
                            if not parts:
                                continue
                            fn_name = parts[-1]
                            mod_name = parts[-2] if len(parts) >= 2 else "module"
                            pkg_name = parts[0] if len(parts) >= 3 else default_pkg
                            vis = "public"
                            writes = []
                        else:
                            continue
                        if not fn_name:
                            continue
                        tp = _ensure_pkg(pkg_name, os.path.dirname(ap))
                        if tp is None:
                            continue
                        fid = f"{pkg_name}::{mod_name}::{fn_name}"
                        if fid not in {f.id for f in tp.modules.get(mod_name, [])}:
                            tp.modules.setdefault(mod_name, []).append(
                                FuncDef(
                                    id=fid,
                                    pkg=pkg_name,
                                    module=mod_name,
                                    name=fn_name,
                                    visibility=vis,
                                    is_entry_or_public=("public" in vis or "entry" in vis),
                                    params=[],
                                    return_type=None,
                                    raw_body="",
                                    line_no=0,
                                    writes_shared=writes,
                                )
                            )
                            stats["internal_graph_functions"] += 1
                except Exception as exc:
                    print(f"[Movy Harvest Warning] internal_graph {ap}: {exc}", file=sys.stderr)

            elif base == "static_analysis.json":
                try:
                    with open(ap, "r", encoding="utf-8") as f:
                        sa = json.load(f)
                    if isinstance(sa, dict):
                        detectors = sa.get("detectors") or sa.get("findings") or sa.get("results") or []
                        if isinstance(detectors, dict):
                            for det_name, det_items in detectors.items():
                                if isinstance(det_items, list):
                                    for item in det_items:
                                        static_detectors.append(
                                            {"detector": str(det_name), "artifact": ap, "detail": item}
                                        )
                        elif isinstance(detectors, list):
                            for item in detectors:
                                static_detectors.append(
                                    {
                                        "detector": str(item.get("detector") or item.get("rule") or "movy_static")
                                        if isinstance(item, dict)
                                        else "movy_static",
                                        "artifact": ap,
                                        "detail": item,
                                    }
                                )
                    elif isinstance(sa, list):
                        for item in sa:
                            static_detectors.append({"detector": "movy_static", "artifact": ap, "detail": item})
                    stats["static_analysis_findings"] = len(static_detectors)
                except Exception as exc:
                    print(f"[Movy Harvest Warning] static_analysis {ap}: {exc}", file=sys.stderr)

        return {
            "packages_by_name": packages_by_name,
            "static_detectors": static_detectors,
            "stats": stats,
        }

    def run_movy_static_analysis(self, pkg_path: str) -> Optional[Dict[str, Any]]:
        """Runs movy sui static-analysis against local RPC if package compiles."""
        pkg_name = os.path.basename(pkg_path)
        out_dir = os.path.join(self.static_reports_dir, pkg_name)
        os.makedirs(out_dir, exist_ok=True)

        cmd = [
            self.movy_bin, "sui", "static-analysis",
            "-r", LOCAL_RPC,
            "-l", pkg_path,
            "-o", out_dir,
            "--checkpoint", str(PINNED_CHECKPOINT),
        ]
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            rep_file = os.path.join(out_dir, "static_analysis.json")
            if os.path.exists(rep_file):
                with open(rep_file, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return None

    def run_movy_test_only_init(self, pkg_path: str) -> Optional[Dict[str, Any]]:
        """Runs movy sui test --only-init to harvest deployed objects and test signatures."""
        cmd = [
            self.movy_bin, "sui", "test",
            "-r", LOCAL_RPC,
            "-l", pkg_path,
            "--only-init",
            "--checkpoint", str(PINNED_CHECKPOINT),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            if res.returncode == 0:
                output = res.stdout + res.stderr
                objects = re.findall(r"(0x[0-9a-fA-F]{64})\s+([^\n\r]+)", output)
                tests = re.findall(r"(0x[0-9a-fA-F]+::[A-Za-z0-9_:]+\([^)]*\))", output)
                return {
                    "raw_output": output,
                    "objects_count": len(objects),
                    "objects": objects[:10],
                    "tests_count": len(tests),
                    "test_functions": tests,
                }
        except Exception:
            pass
        return None

    def _load_state(self) -> Dict[str, Any]:
        if not os.path.isfile(self.state_json_path):
            return {}
        try:
            with open(self.state_json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_state(self, state: Dict[str, Any]) -> None:
        self._atomic_write_json(self.state_json_path, state)

    @staticmethod
    def _cleanup_db_artifacts(path: str) -> None:
        for suffix in ("", ".wal", ".shadow", ".lock"):
            cand = f"{path}{suffix}"
            if os.path.isdir(cand):
                shutil.rmtree(cand, ignore_errors=True)
            elif os.path.exists(cand):
                try:
                    os.unlink(cand)
                except OSError:
                    pass

    def _populate_via_staging_swap(
        self,
        packages: List[MovePackageInfo],
    ) -> Tuple[int, int, Dict[str, int], bool, List[str], List[str], Dict[str, Any]]:
        """Populate Kùzu L2 into `<kuzu_db_path>.staging`, validate/query, cleanly close (0 .wal), then os.replace."""
        staging_path = f"{self.kuzu_db_path}.staging"
        self._cleanup_db_artifacts(staging_path)

        k_nodes, k_edges = 0, 0
        k_edge_breakdown: Dict[str, int] = {}
        k_schema_valid = False
        k_schema_errors: List[str] = []
        k_populate_errors: List[str] = []
        w_queries_results: Dict[str, Any] = {}

        graphnosis_engine = None
        try:
            from edge_memory.graphnosis_engine import GraphnosisEngine
            gai_path = os.path.join(os.path.dirname(os.path.abspath(self.kuzu_db_path)), "shadow_engram.gai")
            graphnosis_engine = GraphnosisEngine(file_path=gai_path)
        except Exception:
            graphnosis_engine = None

        staging_graph = KuzuL2Graph(db_path=staging_path, graphnosis_engine=graphnosis_engine)
        try:
            staging_open = staging_graph.ensure_open(read_only=False)
            if staging_open and not getattr(staging_graph, "read_only", False):
                staging_graph.populate(packages)
                staging_graph.validate_schema()
                k_nodes, k_edges = staging_graph.get_counts()
                k_edge_breakdown = staging_graph.get_edge_breakdown()
                k_schema_valid = staging_graph.schema_valid
                k_schema_errors = list(staging_graph.schema_errors)
                k_populate_errors = list(staging_graph.last_populate_errors)
                w_queries_results = staging_graph.run_queries_w1_w10()
                if k_schema_valid:
                    try:
                        # Kuzu normally checkpoints on close, but the staging
                        # contract must not depend on that implementation
                        # detail before removing the WAL and swapping files.
                        staging_graph.checkpoint()
                    except Exception as exc:
                        k_schema_valid = False
                        k_schema_errors.append(f"Staging checkpoint failed: {exc}")
            else:
                fallback_ro = bool(getattr(staging_graph, "read_only", False))
                k_schema_errors = list(staging_graph.schema_errors) or [
                    (
                        "Staging writer unavailable: read-only fallback is not publishable"
                        if fallback_ro
                        else "Staging graph unavailable during writable open"
                    )
                ]
                w_queries_results = {
                    "query_errors": {
                        "_database": (
                            "staging writer read-only fallback"
                            if fallback_ro
                            else "staging graph unavailable"
                        )
                    }
                }
        finally:
            staging_graph.close()

        close_error = getattr(staging_graph, "last_close_error", None)
        if close_error and k_schema_valid:
            k_schema_valid = False
            k_schema_errors.append(f"Staging close/checkpoint failed: {close_error}")

        if not k_schema_valid:
            if not w_queries_results.get("query_errors"):
                w_queries_results["query_errors"] = {
                    "_database": "staging schema/checkpoint unavailable"
                }
            return (
                k_nodes,
                k_edges,
                k_edge_breakdown,
                False,
                k_schema_errors,
                k_populate_errors,
                w_queries_results,
            )

        # Remove any stale staging/target .wal cleanly ONLY while closed, then atomically swap
        if k_schema_valid and os.path.exists(staging_path):
            for wal_cand in (
                f"{staging_path}.wal",
                f"{staging_path}.shadow",
                f"{self.kuzu_db_path}.wal",
                f"{self.kuzu_db_path}.shadow",
            ):
                if os.path.isfile(wal_cand):
                    try:
                        os.unlink(wal_cand)
                    except OSError:
                        pass
            if os.path.isdir(staging_path):
                # Directory-backed fallback (older Kùzu layouts)
                backup_path = f"{self.kuzu_db_path}.prev_swap"
                self._cleanup_db_artifacts(backup_path)
                if os.path.exists(self.kuzu_db_path):
                    os.replace(self.kuzu_db_path, backup_path)
                os.replace(staging_path, self.kuzu_db_path)
                self._cleanup_db_artifacts(backup_path)
            else:
                os.replace(staging_path, self.kuzu_db_path)

        return (
            k_nodes,
            k_edges,
            k_edge_breakdown,
            k_schema_valid,
            k_schema_errors,
            k_populate_errors,
            w_queries_results,
        )

    def _read_only_snapshot_from_live_db(
        self,
    ) -> Tuple[int, int, Dict[str, int], bool, List[str], Dict[str, Any]]:
        """Read counts, edge breakdown, and W1-W10 strictly in read_only=True mode (0 RW locks)."""
        ro_graph = KuzuL2Graph(db_path=self.kuzu_db_path)
        try:
            if ro_graph.ensure_open(read_only=True):
                ro_graph.validate_schema()
                k_nodes, k_edges = ro_graph.get_counts()
                k_edge_breakdown = ro_graph.get_edge_breakdown()
                k_schema_valid = ro_graph.schema_valid
                k_schema_errors = list(ro_graph.schema_errors)
                w_queries_results = ro_graph.run_queries_w1_w10()
                return k_nodes, k_edges, k_edge_breakdown, k_schema_valid, k_schema_errors, w_queries_results
        finally:
            ro_graph.close()
        return 0, 0, {et: 0 for et in EXPECTED_L2_REL_SCHEMAS}, False, ["RO open failed"], {"query_errors": {"_database": "RO open failed"}}

    def _build_w1_w10_index_payload(
        self,
        w_queries_results: Dict[str, Any],
        corpus_sha256: str,
    ) -> Dict[str, Any]:
        """Bounded full target projection. Never publish a partial index as complete.

        Existing Rust readers parse the entire JSON and treat missing hints as zero.
        Therefore any overflow raises before atomic publication; it cannot be
        represented by a partial SHM file without changing those readers.
        """
        now_ts = time.time()
        try:
            db_mtime = float(os.path.getmtime(self.kuzu_db_path)) if os.path.exists(self.kuzu_db_path) else now_ts
        except OSError:
            db_mtime = now_ts

        if w_queries_results.get("query_errors"):
            raise ValueError("Kuzu index incomplete: query_errors; refusing partial index")
        required_queries = set(_W_QUERY_TO_RELATION) | {"W11_PUBLIC_PACKAGE_ENTRY"}
        if not required_queries.issubset(w_queries_results):
            raise ValueError("Kuzu index incomplete: missing W1-W11 query")
        for q_id, result in w_queries_results.items():
            if q_id != "query_errors" and isinstance(result, dict) and result.get("error"):
                raise ValueError(f"Kuzu index incomplete: {q_id} failed")

        by_target: Dict[str, Dict[str, Any]] = {}
        by_module: Dict[str, Dict[str, Any]] = {}
        entries_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
        seen_w11_targets: Set[Tuple[str, str]] = set()
        total_hits = 0
        structural_edges_indexed = 0
        measured_bytes = 0
        # A conservative upper bound counts serialized additions AND the three
        # alternative lookup projections. It is not an exact JSON byte count.
        budget = KUZU_INDEX_MAX_BYTES

        def charge(value: Any, copies: int = 1) -> None:
            nonlocal measured_bytes
            size = len(json.dumps(value, ensure_ascii=False).encode("utf-8"))
            if size > KUZU_INDEX_MAX_VALUE_BYTES:
                raise ValueError("Kuzu index overflow: value exceeds per-value byte cap")
            measured_bytes += copies * (size + 32)
            if measured_bytes > budget:
                raise ValueError("Kuzu index overflow: byte budget exceeded")

        def bucket(container: Dict[str, Dict[str, Any]], key: str) -> Dict[str, Any]:
            if key not in container:
                charge(key, 2)
                container[key] = {"hints": [], "relations": [], "findings": []}
            return container[key]

        def add_unique(values: List[str], value: str) -> None:
            if value and value not in values:
                charge(value)
                values.append(value)

        def consume(w_id: str, row: List[Any]) -> None:
            nonlocal total_hits
            if not row:
                return
            row = [str(col) for col in row]
            fn_id = row[0]
            parts = [part for part in fn_id.split("::") if part]
            fn_name = parts[-1] if parts else fn_id
            mod_name = parts[-2] if len(parts) >= 2 else ""
            key = (mod_name, fn_name)
            rel = _W_QUERY_TO_RELATION.get(w_id, "")
            is_w11 = w_id == "W11_PUBLIC_PACKAGE_ENTRY"
            if is_w11:
                w11_key = (mod_name.lower(), fn_name.lower())
                if w11_key in seen_w11_targets:
                    total_hits += 1
                    return
                seen_w11_targets.add(w11_key)
                hint = w_id
                finding = {
                    "query_id": w_id,
                    "target": fn_id,
                    "module": mod_name,
                    "function": fn_name,
                }
            else:
                extra = ":".join(col for col in row[1:] if col.strip())
                hint = f"{w_id}:{extra}" if extra else w_id
                finding = {"query_id": w_id, "target": fn_id, "module": mod_name,
                           "function": fn_name, "relation": rel, "columns": row}
            if key not in entries_map:
                if len(entries_map) >= KUZU_INDEX_MAX_TARGETS:
                    raise ValueError("Kuzu index overflow: target cap exceeded")
                charge([mod_name, fn_name, fn_id], 2)
                entries_map[key] = {"module": mod_name, "function": fn_name,
                                    "target": fn_id, "hints": [], "relations": [], "findings": []}
            targets = [bucket(by_target, k) for k in {fn_name.lower(), f"{mod_name}::{fn_name}"} if k]
            modules = [bucket(by_module, mod_name.lower())] if mod_name else []
            for dest in [*targets, *modules, entries_map[key]]:
                add_unique(dest["hints"], hint)
                add_unique(dest["relations"], rel)
                if not is_w11 or dest is entries_map[key]:
                    charge(finding)
                    dest["findings"].append(finding)
            total_hits += 1

        # The small report page is NOT an authoritative full-target projection.
        # Query again read-only and consume the entire Kuzu cursor without a row list.
        from_graph = KuzuL2Graph(db_path=self.kuzu_db_path)
        try:
            if not from_graph.ensure_open(read_only=True) or not from_graph.schema_valid or from_graph.conn is None:
                raise ValueError("Kuzu index incomplete: read-only graph unavailable or schema invalid")
            for q_id, result in w_queries_results.items():
                if q_id == "query_errors" or not isinstance(result, dict):
                    continue
                query = result.get("cypher")
                if q_id == "W11_PUBLIC_PACKAGE_ENTRY":
                    query = ("MATCH (f:Function) WHERE f.is_entry_or_public = true "
                             "RETURN f.id, f.name, f.pkg, f.module;")
                if not query:
                    raise ValueError(f"Kuzu index incomplete: missing query for {q_id}")
                cursor = from_graph.conn.execute(query)
                seen = 0
                try:
                    while cursor.has_next():
                        consume(q_id, cursor.get_next())
                        seen += 1
                finally:
                    if hasattr(cursor, "close"):
                        cursor.close()
                if seen != result.get("hit_count"):
                    raise ValueError(f"Kuzu index incomplete: changed query count for {q_id}")

            cursor = from_graph.conn.execute(
                "MATCH (f:Function)-[r]->(t) "
                "RETURN DISTINCT f.id, coalesce(f.module, ''), coalesce(f.name, ''), label(r);"
            )
            try:
                while cursor.has_next():
                    fn_id, raw_mod, raw_fn, rel_label = (str(x or "") for x in cursor.get_next())
                    rel = rel_label.strip()
                    if not rel:
                        continue
                    parts = [part for part in fn_id.split("::") if part]
                    fn_name = raw_fn.strip() or (parts[-1] if parts else fn_id)
                    mod_name = raw_mod.strip() or (parts[-2] if len(parts) >= 2 else "")
                    key = (mod_name, fn_name)
                    if key not in entries_map:
                        if len(entries_map) >= KUZU_INDEX_MAX_TARGETS:
                            raise ValueError("Kuzu index overflow: target cap exceeded")
                        charge([mod_name, fn_name, fn_id], 2)
                        entries_map[key] = {"module": mod_name, "function": fn_name,
                                            "target": fn_id, "hints": [], "relations": [], "findings": []}
                    for name in {fn_name.lower(), f"{mod_name}::{fn_name}"}:
                        if name:
                            add_unique(bucket(by_target, name)["relations"], rel)
                    if mod_name:
                        add_unique(bucket(by_module, mod_name.lower())["relations"], rel)
                    add_unique(entries_map[key]["relations"], rel)
                    structural_edges_indexed += 1
            finally:
                if hasattr(cursor, "close"):
                    cursor.close()
        finally:
            from_graph.close()

        payload = {
            "schema_version": 2, "generated_at": now_ts, "db_mtime": db_mtime,
            "corpus_sha256": corpus_sha256,
            "stats": {"total_hits": total_hits, "structural_edges_indexed": structural_edges_indexed,
                      "targets_indexed": len(entries_map), "modules_indexed": len(by_module),
                      "index_complete": True, "max_index_bytes": budget,
                      "max_targets": KUZU_INDEX_MAX_TARGETS,
                      "query_pages_truncated": sorted(
                          q_id for q_id, result in w_queries_results.items()
                          if q_id != "query_errors" and isinstance(result, dict)
                          and result.get("hits_truncated") is True
                      )},
            "by_target": by_target, "by_module": by_module, "entries": list(entries_map.values()),
        }
        # _atomic_write_json uses indent=2 and default ASCII escaping. Measure
        # that exact wire format; compact JSON undercounts SHM bytes.
        if len(json.dumps(payload, indent=2).encode("utf-8")) > budget:
            raise ValueError("Kuzu index overflow: serialized byte cap exceeded")
        return payload

    def _publish_complete_index(self, w_queries: Dict[str, Any], corpus_sha256: str) -> None:
        """Publish only a full revision, invalidating stale files on *any* failure."""
        try:
            payload = self._build_w1_w10_index_payload(w_queries, corpus_sha256)
            self._atomic_write_json(self.kuzu_w1_w10_index_json, payload)
        except Exception as exc:
            try:
                os.unlink(self.kuzu_w1_w10_index_json)
            except FileNotFoundError:
                pass
            raise ValueError(f"Kuzu index not published: {exc}") from exc

    def _invalidate_kuzu_publication(self, reason: str) -> None:
        """Withdraw stale index/summary when recovery fails before normal export."""
        errors = []
        for path in (self.kuzu_w1_w10_index_json, self.kuzu_summary_json):
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
            except OSError as exc:
                errors.append(f"{path}: {exc}")
        status = {
            "engine": "SHADOW_MOVY_OFFLINE_L0_L9_ENGINE",
            "cycle": self.cycle,
            "uptime_ts": time.time(),
            "status": "DEGRADED",
            "kuzu_index_complete": False,
            "index_status": "WITHDRAWN_FAIL_CLOSED",
            "summary_file": "kuzu_l2_summary.json",
            "full_index_file": "kuzu_l2_w1_w10_index.json",
            "summary_present": os.path.isfile(self.kuzu_summary_json),
            "full_index_present": os.path.isfile(self.kuzu_w1_w10_index_json),
            "kuzu_index_error": reason,
            "index_invalidation_errors": errors,
        }
        self._atomic_write_json(self.movy_status_json, status)

    def execute_full_cycle(
        self,
        live_circuit_breaker_metrics: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        previous_cycle = self.cycle
        try:
            return self._execute_full_cycle_impl(live_circuit_breaker_metrics)
        except Exception as exc:
            if self.cycle == previous_cycle:
                self.cycle += 1
            failure = f"Kuzu cycle aborted before consistent publication: {exc}"
            self._invalidate_kuzu_publication(failure)
            return {"cycle": self.cycle, "status": "DEGRADED",
                    "kuzu_index_complete": False, "kuzu_index_error": failure}

    def _execute_full_cycle_impl(
        self,
        live_circuit_breaker_metrics: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self.cycle += 1
        t0 = time.time()
        print(f"\n[Movy Engine] === Starting Cycle {self.cycle} ===")

        # L0: Discover Packages + Harvestable Movy Artifacts & compute corpus_sha256
        pkg_paths = self.discover_packages()
        corpus_sha256, move_files_by_pkg, artifact_paths = self.compute_corpus_sha256(pkg_paths)
        print(f"[L0] Discovered {len(pkg_paths)} Move packages, {len(artifact_paths)} Movy artifacts (sha256={corpus_sha256[:12]}).")

        prev_state = self._load_state()
        can_skip_ingest = (
            bool(prev_state)
            and prev_state.get("corpus_sha256") == corpus_sha256
            and bool(prev_state.get("schema_valid", False))
        )

        # Gate D: Circuit Breaker Monitor (honest probe state)
        breaker_status = self.breaker.evaluate_state(live_circuit_breaker_metrics)

        if can_skip_ingest:
            # FAST LOCK-FREE IDLE PATH: 0 MoveAstParser runs, 0 RW locks, 0 Movy subprocesses
            summary_exists = os.path.isfile(self.kuzu_summary_json)
            index_exists = False
            if os.path.isfile(self.kuzu_w1_w10_index_json):
                try:
                    with open(self.kuzu_w1_w10_index_json, "r", encoding="utf-8") as _ixf:
                        _ix_hdr = json.load(_ixf)
                    index_exists = (int(_ix_hdr.get("schema_version", 1)) >= 2
                                    and _ix_hdr.get("stats", {}).get("index_complete") is True
                                    and _ix_hdr.get("corpus_sha256") == corpus_sha256)
                except Exception:
                    index_exists = False
            k_schema_valid = True
            k_schema_errors: List[str] = []
            w_queries_results: Dict[str, Any] = {}
            if not summary_exists or not index_exists or "counts" not in prev_state or not os.path.exists(self.kuzu_db_path):
                try:
                    (
                        k_nodes,
                        k_edges,
                        k_edge_breakdown,
                        k_schema_valid,
                        k_schema_errors,
                        w_queries_results,
                    ) = self._read_only_snapshot_from_live_db()
                except Exception as exc:
                    failure = f"Kuzu idle read-only snapshot failed: {exc}"
                    self._invalidate_kuzu_publication(failure)
                    return {
                        "cycle": self.cycle,
                        "corpus_sha256": corpus_sha256,
                        "ingest_skipped_unchanged": True,
                        "status": "DEGRADED",
                        "kuzu_index_complete": False,
                        "kuzu_index_error": failure,
                    }
                w_breakdown = {
                    k: v["hit_count"]
                    for k, v in w_queries_results.items()
                    if k != "query_errors" and isinstance(v, dict) and "hit_count" in v
                }
                query_errors = dict(w_queries_results.get("query_errors", {}))
                if not k_schema_valid or query_errors:
                    failure = "Kuzu RO recovery incomplete; index unavailable"
                    self._invalidate_kuzu_publication(failure)
                    return {
                        "cycle": self.cycle,
                        "corpus_sha256": corpus_sha256,
                        "ingest_skipped_unchanged": True,
                        "kuzu_schema_valid": k_schema_valid,
                        "query_errors": query_errors,
                        "status": "DEGRADED",
                        "kuzu_index_complete": False,
                        "kuzu_index_error": failure,
                    }
            else:
                counts_state = prev_state.get("counts", {})
                k_nodes = int(counts_state.get("nodes", 0))
                k_edges = int(counts_state.get("edges", 0))
                k_edge_breakdown = dict(prev_state.get("edge_breakdown", {}))
                w_breakdown = dict(prev_state.get("w1_w10_counts", {}))
                query_errors = {}

            total_w_hits = sum(int(v) for v in w_breakdown.values())
            # PKG-31: Close KuzuL2Graph BEFORE run_autonomous_non_triplet_cycle opens KuzuCpgEngine
            self.kuzu_graph.close()
            autonomous_non_triplet = self.run_autonomous_non_triplet_cycle(pkg_paths, w_queries_results)
            elapsed = time.time() - t0
            report_data = {
                "cycle": self.cycle,
                "timestamp": time.time(),
                "elapsed_sec": round(elapsed, 4),
                "ingest_skipped_unchanged": True,
                "corpus_sha256": corpus_sha256,
                "packages_scanned": len(pkg_paths),
                "kuzu_nodes": k_nodes,
                "kuzu_edges": k_edges,
                "kuzu_edge_breakdown": k_edge_breakdown,
                "kuzu_schema_valid": k_schema_valid,
                "kuzu_schema_errors": k_schema_errors,
                "kuzu_populate_errors_count": 0,
                "kuzu_populate_errors": [],
                "w_queries": w_queries_results,
                "w1_w10_counts": w_breakdown,
                "query_errors": query_errors,
                "arithmetic_findings_p1_p8_count": int(prev_state.get("arithmetic_findings_p1_p8_count", 0)),
                "arithmetic_findings": [],
                "gate_b_verified_candidates": [],
                "gate_d_circuit_breaker": breaker_status,
                "movy_campaigns": {},
                "harvest_stats": prev_state.get("harvest_stats", {}),
                "autonomous_non_triplet": autonomous_non_triplet,
            }
            self.export_ipc_telemetry(
                report_data,
                k_nodes,
                k_edges,
                total_w_hits,
                int(prev_state.get("arithmetic_findings_p1_p8_count", 0)),
                int(prev_state.get("gate_b_verified_count", 0)),
                publish_index=(not index_exists or bool(w_queries_results)),
                publish_summary=(not summary_exists or bool(w_queries_results)),
            )
            self.kuzu_graph.close()
            print(f"[Movy Engine] Cycle {self.cycle} idle skip (unchanged sha256) in {round(elapsed, 4)}s.")
            return report_data

        # DELTA/BUILD PATH: Harvest native Movy bytecode graphs first (Zero-Redundancy G01/G02)
        package_context = self._package_identity_context(pkg_paths)
        harvested = self.harvest_movy_bytecode_graphs(artifact_paths, pkg_paths)
        harvested_pkgs: Dict[str, MovePackageInfo] = harvested["packages_by_name"]

        # L1: Parse ASTs on discovered Move files for source-body heuristics (rounding_dir, scale_factor, assert_version, P1-P8)
        self.packages.clear()
        total_modules = 0
        total_functions = 0
        total_structs = 0
        merged_pkg_names: Set[str] = set()

        for pp in pkg_paths:
            path_key = os.path.normcase(os.path.realpath(os.path.abspath(pp)))
            pname = package_context["identity_by_path"].get(path_key, os.path.basename(pp))
            merged_pkg_names.add(pname)
            pkg_meta = extract_package_upgrade_metadata(pp)
            pinfo = MovePackageInfo(
                name=pname,
                root_path=pp,
                version=int(pkg_meta.get("version", 1)),
                upgraded_from=pkg_meta.get("upgraded_from"),
                published_at=pkg_meta.get("published_at"),
                original_published_id=pkg_meta.get("original_published_id"),
                upgrade_history=list(pkg_meta.get("upgrade_history", [])),
            )
            if pname in harvested_pkgs:
                pinfo.structs.update(harvested_pkgs[pname].structs)
                for h_mod, h_fns in harvested_pkgs[pname].modules.items():
                    pinfo.modules.setdefault(h_mod, []).extend(h_fns)

            for mf in move_files_by_pkg.get(pp, []):
                structs, funcs = MoveAstParser.parse_file(mf, pname)
                pinfo.structs.update(structs)
                for fn in funcs:
                    mod_list = pinfo.modules.setdefault(fn.module, [])
                    # Replace bytecode-only stub of same function id with rich AST-parsed FuncDef
                    mod_list[:] = [existing for existing in mod_list if existing.id != fn.id]
                    mod_list.append(fn)
                    total_functions += 1
                total_structs += len(structs)
                total_modules += 1

            self.packages.append(pinfo)

        # Include any additional bytecode-harvested packages not already in pkg_paths
        for h_name, h_pkg in sorted(harvested_pkgs.items()):
            if h_name not in merged_pkg_names:
                self.packages.append(h_pkg)

        resolve_package_upgrades(self.packages)

        print(
            f"[L1] Normalized: {total_modules} modules, {total_structs} structs, {total_functions} functions "
            f"(harvested_artifacts={harvested['stats']['artifacts_scanned']})."
        )

        # L2: Populate into staging Kùzu L2 DB, validate + query W1-W10, cleanly close, then atomically swap
        print("[L2] Populating Kùzu L2 via atomic staging-swap (0 idle RW locks)...")
        (
            k_nodes,
            k_edges,
            k_edge_breakdown,
            k_schema_valid,
            k_schema_errors,
            k_populate_errors,
            w_queries_results,
        ) = self._populate_via_staging_swap(self.packages)
        self.kuzu_graph.close()

        query_errors = dict(w_queries_results.get("query_errors", {}))
        if not k_schema_valid or query_errors:
            details = list(k_schema_errors) + list(k_populate_errors)
            details.extend(f"{key}: {value}" for key, value in query_errors.items())
            reason = "; ".join(str(item) for item in details if str(item)) or "unknown staging failure"
            raise ValueError(f"Kuzu staging publication unavailable: {reason}")
        w_query_items = {
            k: v
            for k, v in w_queries_results.items()
            if k != "query_errors" and isinstance(v, dict) and "hit_count" in v
        }
        w_breakdown = {k: int(v["hit_count"]) for k, v in w_query_items.items()}
        total_w_hits = sum(w_breakdown.values())
        print(
            f"[L2] Staging-Swap Complete: {k_nodes} nodes, {k_edges} edges, "
            f"{total_w_hits} W1-W10 hits (schema_valid={k_schema_valid}, query_errors={len(query_errors)})."
        )

        # L3 & L8: Move Arithmetic Pre-Filter (M1-M8 / P1-P8)
        all_arithmetic_findings = []
        for pkg in self.packages:
            findings = MoveArithmeticPreFilter.audit_package(pkg)
            all_arithmetic_findings.extend(findings)

        # Gate B: Cross-reference filter (explicitly flagged same_source_echo=True, independent_witnesses=False)
        with KuzuL2Graph(db_path=self.kuzu_db_path) as gate_graph:
            if not gate_graph.ensure_open(read_only=True) or not gate_graph.schema_valid:
                detail = "; ".join(gate_graph.schema_errors) or "read-only open/schema validation failed"
                raise ValueError(f"Gate B graph unavailable after staging swap: {detail}")
            published_counts = gate_graph.get_counts()
            if published_counts != (k_nodes, k_edges):
                raise ValueError(
                    "Gate B graph changed during staging swap: "
                    f"staged={(k_nodes, k_edges)} published={published_counts}"
                )
            gate_b_candidates = DualWitnessBayesFilter.filter_candidates(
                w_queries_results,
                all_arithmetic_findings,
                independent_witness=False,
                graph=gate_graph,
            )

        # L4-L7: Dynamic Movy Campaigns over discovered production packages (capped by RamGuard, skipped on unchanged hash)
        movy_campaigns: Dict[str, Any] = {}
        if self.run_movy_campaigns:
            os.environ.setdefault("SHADOW_MAX_MOVY_WORKERS", str(RamGuard.DEFAULT_MAX_WORKERS))
            campaign_pkgs = [
                pkg for pkg in self.packages
                if os.path.isdir(pkg.root_path) and os.path.isfile(os.path.join(pkg.root_path, "Move.toml"))
            ][: self.max_campaign_targets]
            for idx, pkg in enumerate(campaign_pkgs):
                allowed, guard_reason = self.ram_guard.can_spawn_worker(idx)
                if not allowed:
                    movy_campaigns[pkg.name] = {"status": "THROTTLED_RAM_GUARD", "reason": guard_reason}
                    break
                init_res = self.run_movy_test_only_init(pkg.root_path)
                sa_res = self.run_movy_static_analysis(pkg.root_path)
                movy_campaigns[pkg.name] = {
                    "only_init": init_res,
                    "static_analysis": sa_res,
                }

        # PKG-14: Autonomous Non-Triplet Invariant & Multi-Pool PTB Synthesis + PUMA MeTTa + Oracles/Control/SMT2
        autonomous_non_triplet = self.run_autonomous_non_triplet_cycle(pkg_paths, w_queries_results)

        elapsed = time.time() - t0
        now_ts = time.time()

        # Persist hash/delta state atomically
        try:
            self._save_state({
                "corpus_sha256": corpus_sha256,
                "updated_at": now_ts,
                "schema_valid": k_schema_valid,
                "packages_count": len(self.packages),
                "counts": {"nodes": k_nodes, "edges": k_edges},
                "edge_breakdown": k_edge_breakdown,
                "w1_w10_counts": w_breakdown,
                "arithmetic_findings_p1_p8_count": len(all_arithmetic_findings),
                "gate_b_verified_count": len(gate_b_candidates),
                "harvest_stats": harvested["stats"],
            })
        except Exception as exc:
            failure = f"Kuzu cycle failed before publication: {exc}"
            self._invalidate_kuzu_publication(failure)
            return {"cycle": self.cycle, "corpus_sha256": corpus_sha256,
                    "status": "DEGRADED", "kuzu_index_complete": False,
                    "kuzu_index_error": failure}

        # Save Structured Findings
        report_data = {
            "cycle": self.cycle,
            "timestamp": now_ts,
            "elapsed_sec": round(elapsed, 3),
            "ingest_skipped_unchanged": False,
            "corpus_sha256": corpus_sha256,
            "packages_scanned": len(self.packages),
            "kuzu_nodes": k_nodes,
            "kuzu_edges": k_edges,
            "kuzu_edge_breakdown": k_edge_breakdown,
            "kuzu_schema_valid": k_schema_valid,
            "kuzu_schema_errors": k_schema_errors,
            "kuzu_populate_errors_count": len(k_populate_errors),
            "kuzu_populate_errors": k_populate_errors[:50],
            "w_queries": w_queries_results,
            "w1_w10_counts": w_breakdown,
            "query_errors": query_errors,
            "arithmetic_findings_p1_p8_count": len(all_arithmetic_findings),
            "arithmetic_findings": all_arithmetic_findings[:100],
            "gate_b_verified_candidates": gate_b_candidates,
            "gate_d_circuit_breaker": breaker_status,
            "movy_campaigns": movy_campaigns,
            "harvest_stats": harvested["stats"],
            "harvested_static_detectors_count": len(harvested["static_detectors"]),
            "autonomous_non_triplet": autonomous_non_triplet,
        }

        findings_file = os.path.join(self.findings_dir, f"cycle_{self.cycle}_findings.json")
        self._atomic_write_json(findings_file, report_data)

        # Atomically publish IPC status + lock-free kuzu_l2_summary.json + kuzu_l2_w1_w10_index.json
        self.export_ipc_telemetry(
            report_data,
            k_nodes,
            k_edges,
            total_w_hits,
            len(all_arithmetic_findings),
            len(gate_b_candidates),
            publish_index=True,
            publish_summary=True,
        )

        print(f"[Movy Engine] Cycle {self.cycle} completed in {round(elapsed, 2)}s.")
        return report_data

    def export_ipc_telemetry(
        self,
        rep: Dict[str, Any],
        k_nodes: int,
        k_edges: int,
        w_hits: int,
        m_findings: int,
        gate_b_count: int,
        publish_index: bool = True,
        publish_summary: bool = True,
    ):
        """Atomically exports state + lock-free Kùzu L2 summary & W1-W10 index to IPC dir."""
        now_ts = time.time()
        corpus_sha256 = str(rep.get("corpus_sha256") or "")
        w_queries = rep.get("w_queries", {})
        query_errors = dict(w_queries.get("query_errors", rep.get("query_errors", {})))
        w_breakdown = {
            k: int(v["hit_count"])
            for k, v in w_queries.items()
            if k != "query_errors" and isinstance(v, dict) and "hit_count" in v
        } or dict(rep.get("w1_w10_counts", {}))
        query_pages_truncated = sorted(
            q_id for q_id, result in w_queries.items()
            if q_id != "query_errors" and isinstance(result, dict)
            and result.get("hits_truncated") is True
        )

        # Compute measured Gate B precision ONLY from truly independent 2-witness candidates (never hardcoded 0.9346)
        gate_b_candidates = rep.get("gate_b_verified_candidates") or []
        independent_precisions = [
            float(c["bayes_precision"])
            for c in gate_b_candidates
            if isinstance(c, dict)
            and c.get("independent_witnesses") is True
            and isinstance(c.get("bayes_precision"), (int, float))
        ]
        measured_gate_b_precision: Optional[float] = (
            round(sum(independent_precisions) / len(independent_precisions), 4)
            if independent_precisions
            else None
        )

        summary = {
            "engine": "SHADOW_MOVY_OFFLINE_L0_L9_ENGINE",
            "cycle": self.cycle,
            "uptime_ts": now_ts,
            "status": "ONLINE" if rep.get("kuzu_schema_valid", True) and not query_errors else "DEGRADED",
            "ingest_skipped_unchanged": bool(rep.get("ingest_skipped_unchanged", False)),
            "corpus_sha256": corpus_sha256,
            "packages_count": int(rep.get("packages_scanned", len(self.packages))),
            "total_kuzu_nodes": k_nodes,
            "total_kuzu_edges": k_edges,
            "kuzu_schema_valid": bool(rep.get("kuzu_schema_valid", True)),
            "kuzu_query_errors_count": len(query_errors),
            "kuzu_populate_errors_count": int(rep.get("kuzu_populate_errors_count", 0)),
            "w1_w10_hits_total": w_hits,
            "p1_p8_arithmetic_findings_total": m_findings,
            "gate_b_verified_count": gate_b_count,
            "gate_b_independent_witness_count": len(independent_precisions),
            "gate_b_bayes_precision": measured_gate_b_precision,
            "gate_d_status": rep["gate_d_circuit_breaker"]["status"],
            "gate_d_telemetry_available": bool(rep["gate_d_circuit_breaker"].get("telemetry_available", False)),
            "circuit_breaker_tripped": rep["gate_d_circuit_breaker"]["is_tripped"],
            "movy_campaign_runs": len(rep.get("movy_campaigns", {})),
            "local_rpc": LOCAL_RPC,
            "pinned_checkpoint": PINNED_CHECKPOINT,
        }

        # Publish the full index first; never describe an unbuilt revision as
        # complete in the independently consumed summary/status files.
        index_error: Optional[str] = None
        if publish_index:
            try:
                if not rep.get("kuzu_schema_valid", True) or query_errors:
                    raise ValueError("Kuzu index incomplete: schema or query errors")
                self._publish_complete_index(w_queries, corpus_sha256)
            except Exception as exc:
                index_error = str(exc)
        elif publish_summary:
            # A summary publication without a matching new projection must not
            # imply that an old revision's index belongs to this report.
            index_error = "Kuzu index not published for this summary"

        if index_error:
            summary["status"] = "DEGRADED"
            # Even failures before _publish_complete_index (schema/query) must
            # withdraw the previous corpus' index from lock-free readers.
            try:
                os.unlink(self.kuzu_w1_w10_index_json)
            except FileNotFoundError:
                pass
        full_index_present = os.path.isfile(self.kuzu_w1_w10_index_json)
        index_complete = (index_error is None) and full_index_present
        if not index_complete:
            summary["status"] = "DEGRADED"
            if index_error is None:
                index_error = "Full index kuzu_l2_w1_w10_index.json missing on disk (fail-closed)"
        summary["kuzu_index_complete"] = index_complete
        summary["index_status"] = "COMPLETE" if index_complete else "WITHDRAWN_FAIL_CLOSED"
        summary["summary_file"] = "kuzu_l2_summary.json"
        summary["full_index_file"] = "kuzu_l2_w1_w10_index.json"
        summary["full_index_present"] = full_index_present
        summary["kuzu_index_error"] = index_error

        # kuzu_l2_summary.json (lock-free consumer contract for :9090 & Rust)
        if publish_summary:
            edge_breakdown = dict(rep.get("kuzu_edge_breakdown", {}))
            kuzu_sum = {
                "kuzu_db_path": self.kuzu_db_path,
                "schema_valid": bool(rep.get("kuzu_schema_valid", True)),
                "schema_errors": list(rep.get("kuzu_schema_errors", [])),
                "populate_errors_count": int(rep.get("kuzu_populate_errors_count", 0)),
                "counts": {"nodes": k_nodes, "edges": k_edges},
                "nodes": k_nodes,
                "edges": k_edges,
                "total_nodes": k_nodes,
                "total_edges": k_edges,
                "edge_breakdown": edge_breakdown,
                "edge_counts": edge_breakdown,
                "edge_types": [
                    "writes_shared", "reads_feed", "guards", "upgraded_from",
                    "pinned_to", "takes_cap", "checks_sender", "wraps_object"
                ],
                "w1_w10_counts": w_breakdown,
                "w1_w10_query_pages_truncated": query_pages_truncated,
                "kuzu_index_complete": index_complete,
                "index_status": "COMPLETE" if index_complete else "WITHDRAWN_FAIL_CLOSED",
                "full_index_file": "kuzu_l2_w1_w10_index.json",
                "kuzu_index_error": index_error,
                "w1_w10_breakdown": w_breakdown,
                "query_errors": query_errors,
                "corpus_sha256": corpus_sha256,
                "updated_at": now_ts,
                "last_update": now_ts,
            }
            try:
                self._atomic_write_json(self.kuzu_summary_json, kuzu_sum)
            except Exception:
                # A previously complete summary is no longer truthful if its
                # replacement failed. Invalidate both projection and summary.
                for path in (self.kuzu_w1_w10_index_json, self.kuzu_summary_json):
                    try:
                        os.unlink(path)
                    except FileNotFoundError:
                        pass
                summary["status"] = "DEGRADED"
                summary["kuzu_index_complete"] = False
                summary["index_status"] = "WITHDRAWN_FAIL_CLOSED"
                summary["summary_present"] = False
                summary["full_index_present"] = False
                summary["kuzu_index_error"] = "Kuzu summary publication failed"
                self._atomic_write_json(self.movy_status_json, summary)
                raise

        summary["summary_present"] = os.path.isfile(self.kuzu_summary_json)
        summary["full_index_present"] = os.path.isfile(self.kuzu_w1_w10_index_json)
        if not summary["kuzu_index_complete"]:
            summary["status"] = "DEGRADED"
            summary["index_status"] = "WITHDRAWN_FAIL_CLOSED"

        # Status is last: an index/summary failure cannot leave ONLINE status
        # advertising a new cycle before its projection has been decided.
        self._atomic_write_json(self.movy_status_json, summary)


def main():
    parser = argparse.ArgumentParser(description="SHADOW Movy L0-L9 Offline Combination Engine")
    parser.add_argument("--once", action="store_true", help="Run a single evaluation cycle and exit")
    parser.add_argument("--daemon", action="store_true", help="Run continuously as systemd daemon")
    parser.add_argument("--interval", type=int, default=60, help="Daemon cycle sleep interval in seconds")
    parser.add_argument(
        "--memory-dir",
        default=os.environ.get("SHADOW_MEMORY_DIR"),
        help="Producer memory directory containing movy_analysis/*.sqlite3 (or set SHADOW_MEMORY_DIR)",
    )
    parser.add_argument(
        "--include-defensive-audit",
        action="store_true",
        help="Include synthetic *_defensive_audit packages (test/calibration only)",
    )
    args = parser.parse_args()

    engine = MovyOfflineEngine(
        include_defensive_audit=args.include_defensive_audit,
        memory_dir=args.memory_dir,
    )

    if args.once or not args.daemon:
        engine.execute_full_cycle()
    else:
        print("[Movy Engine] Starting daemon mode...")
        while True:
            try:
                engine.execute_full_cycle()
            except Exception as e:
                print(f"[Movy Engine Daemon Error]: {e}", file=sys.stderr)
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
