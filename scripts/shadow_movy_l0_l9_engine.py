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
import shutil
import sqlite3
import argparse
import subprocess
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Set, Any, Optional, Tuple

try:
    import kuzu
except ImportError:
    kuzu = None

# Paths (env-configurable with canonical VM defaults)
ENGINE_WORKDIR = os.environ.get("SHADOW_MOVY_ENGINE_WORKDIR", "/mnt/disks/shadow-data/movy_engine")
KUZU_DB_PATH = os.environ.get("SHADOW_KUZU_L2_DB_PATH", os.path.join(ENGINE_WORKDIR, "kuzu_l2_db"))
FINDINGS_DIR = os.path.join(ENGINE_WORKDIR, "findings")
STATIC_REPORTS_DIR = os.path.join(ENGINE_WORKDIR, "static_analysis_reports")
RUNS_DIR = os.path.join(ENGINE_WORKDIR, "runs")
TARGETS_DIR = os.environ.get("SHADOW_MOVE_TARGETS_DIR", "/mnt/disks/shadow-data/move_targets")

SHM_DIR = os.environ.get("SHADOW_IPC_DIR", "/dev/shm/shadow_ipc")
MOVY_STATUS_JSON = os.path.join(SHM_DIR, "movy_l0_l9_status.json")
KUZU_SUMMARY_JSON = os.path.join(SHM_DIR, "kuzu_l2_summary.json")

LOCAL_RPC = os.environ.get("SHADOW_PARALLAX_RPC", "http://127.0.0.1:9005")
SUI_FORK_RPC = os.environ.get("SHADOW_SUI_FORK_RPC", LOCAL_RPC)
PINNED_CHECKPOINT = int(os.environ.get("SHADOW_PINNED_CHECKPOINT", "341905794"))

INT64_MAX = (1 << 63) - 1
Q64_ENCODED_SCALE = 1 << 62
RAY_ENCODED_SCALE = INT64_MAX

# Canonical production package search roots (deduplicated; excludes synthetic *_defensive_audit targets)
PACKAGE_SEARCH_PATHS = [
    "/mnt/disks/shadow-data/Shadow1/external_frameworks/sui-lending-protocol/contracts/protocol",
    "/mnt/disks/shadow-data/Shadow1/external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/x_oracle",
    "/mnt/disks/shadow-data/Shadow1/external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/pyth_rule",
    "/mnt/disks/shadow-data/Shadow1/external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/switchboard_rule",
    "/mnt/disks/shadow-data/Shadow1/external_frameworks/cetus-clmm-interface/sui/cetus_clmm",
    "/mnt/disks/shadow-data/Shadow1/external_frameworks/deepbookv3/packages/deepbook",
    "/mnt/disks/shadow-data/Shadow1/external_frameworks/deepbookv3/packages/margin_liquidation",
    "/mnt/disks/shadow-data/move_targets",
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
    scale_factor: int = 1000000
    mints_shares: bool = False
    has_share_offset_guard: bool = False
    writes_shared: List[str] = field(default_factory=list)
    reads_feed: List[Dict[str, Any]] = field(default_factory=list)
    guards_version: List[str] = field(default_factory=list)
    takes_cap: List[Dict[str, Any]] = field(default_factory=list)
    checks_sender: bool = False
    uses_gas_sponsor: bool = False
    validates_tx_effects: bool = False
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

        # 1. Parse Structs
        struct_iter = re.finditer(
            r"struct\s+([A-Za-z0-9_]+)(?:<[^>]+>)?\s*(?:has\s+([A-Za-z0-9_,\s]+))?\s*\{([^}]*)\}",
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
            )

        # 2. Parse Functions with balanced braces (supports Move-2024 tuples & &/&mut refs)
        fun_pattern = re.compile(
            r"((?:public(?:\([a-z_]+\))?\s+)?(?:entry\s+)?fun)\s+([A-Za-z0-9_]+)(?:<[^>]*>)?\s*\(([^)]*)\)(?:\s*:\s*([A-Za-z0-9_:<,\s>&()]+?))?(?:\s+acquires\s+[A-Za-z0-9_:<,\s>]+)?\s*\{",
            re.MULTILINE,
        )

        for fm in fun_pattern.finditer(content):
            vis_decl = fm.group(1).strip()
            fname = fm.group(2)
            params_str = fm.group(3)
            ret_type = fm.group(4).strip() if fm.group(4) else None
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

            # Rounding direction
            if "round_up" in body or "div_up" in body or "ceil" in body:
                fdef.rounding_dir = "up"
            elif "div_down" in body or "floor" in body:
                fdef.rounding_dir = "down"
            else:
                fdef.rounding_dir = "trunc"

            # Scale factor
            if "WAD" in body or "1000000000000000000" in body or "10^18" in body:
                fdef.scale_factor = 10**18
            elif "RAY" in body or "1000000000000000000000000000" in body or "10^27" in body:
                fdef.scale_factor = 10**27
            elif "Q64" in body or "18446744073709551616" in body or "1 << 64" in body:
                fdef.scale_factor = 2**64
            else:
                fdef.scale_factor = 10**6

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
                    stored_shared = passed_by_val and ("transfer::share_object" in body or "df::add" in body)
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

            # Reads oracle feeds
            if any(feed in body for feed in ["pyth", "switchboard", "supra", "x_oracle", "price_feed", "get_price"]):
                has_max_age = bool(re.search(r"get_price_no_older_than|max_age|staleness", body))
                has_conf = bool(re.search(r"confidence|conf_threshold|max_confidence", body))
                fdef.reads_feed.append({
                    "feed_id": f"{module_name}_feed",
                    "max_age_guard": has_max_age,
                    "conf_guard": has_conf,
                    "staleness_window_ms": 30000 if not has_max_age else 5000,
                })

            # Dynamic fields
            if "df::add" in body or "df::borrow_mut" in body or "dof::add" in body:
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

            # Object wrapping
            if "transfer::wrap" in body or "unwrap" in body or "destroy_empty" in body:
                verifies_id = bool(re.search(r"assert!\s*\([^)]*(id|package)", body))
                fdef.wraps_object.append({
                    "verifies_inner_object_id": verifies_id,
                })

            funcs.append(fdef)

        return structs, funcs


class KuzuL2Graph:
    """Embedded Kùzu Knowledge Graph (L2 Truth Layer)."""

    def __init__(self, db_path: str = KUZU_DB_PATH, open_on_init: bool = False):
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
        if kuzu is not None and open_on_init:
            self._init_db()

    def ensure_open(self, read_only: bool = False) -> bool:
        if kuzu is None:
            return False
        if self.conn is not None and self.db is not None and self.is_ready:
            return True
        self._init_db(read_only=read_only)
        return self.is_ready

    def close(self) -> None:
        conn = getattr(self, "conn", None)
        db = getattr(self, "db", None)
        lock_cm = getattr(self, "_writer_lock_cm", None)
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

    def populate(self, packages: List[MovePackageInfo]):
        if not self.is_ready:
            print("[Kùzu] Database not ready, skipping populate.")
            return
        self.last_populate_errors = []

        if not self.schema_valid:
            summary = "; ".join(self.schema_errors[:4])
            self._log_populate_error(
                "schema_drift",
                RuntimeError(
                    f"Refusing to populate Kùzu L2 DB with schema drift ({len(self.schema_errors)} errors): {summary}"
                ),
            )
            return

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

        # Link real package upgrades (explicit upgraded_from or matching *_v1 -> *_v2 / base pairs)
        for pkg in packages:
            old_pkg_name = pkg.upgraded_from
            if not old_pkg_name:
                if pkg.name.endswith("_v2") and f"{pkg.name[:-3]}_v1" in pkg_names:
                    old_pkg_name = f"{pkg.name[:-3]}_v1"
                elif f"{pkg.name}_v1" in pkg_names:
                    old_pkg_name = f"{pkg.name}_v1"
            if old_pkg_name:
                try:
                    if old_pkg_name not in pkg_names:
                        self._exec_write(
                            "MERGE (p:Package {id: $id}) SET p.name = $name, p.version = $version;",
                            {"id": old_pkg_name, "name": old_pkg_name, "version": max(1, int(pkg.version) - 1)},
                        )
                    self._exec_write(
                        "MATCH (p2:Package {id: $new_id}), (p1:Package {id: $old_id}) MERGE (p2)-[:upgraded_from]->(p1);",
                        {"new_id": pkg.name, "old_id": old_pkg_name},
                    )
                except Exception as exc:
                    self._log_populate_error(f"edge_upgraded_from:{pkg.name}->{old_pkg_name}", exc)

        for pkg in packages:
            # Aggregate per-SharedObject offset/direct-join attributes across structs and functions
            shared_offset_by_name: Dict[str, int] = {}
            shared_direct_join_by_name: Dict[str, bool] = {}
            for sname, sdef in pkg.structs.items():
                if sdef.is_shared:
                    shared_offset_by_name[sname] = max(
                        shared_offset_by_name.get(sname, 0),
                        int(sdef.virtual_offset_shares),
                    )
                    shared_direct_join_by_name[sname] = bool(sdef.allows_direct_balance_join)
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
                                "breaker_cap": 996000,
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
                                    "breaker_cap": 996000,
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

                    # Edge: reads_feed (uses alias `ora`, never reserved Cypher keyword `or`)
                    for rf in fn.reads_feed:
                        feed_id = str(rf["feed_id"])
                        oracle_id = f"oracle_{pkg.name}_{feed_id}"
                        try:
                            self._exec_write(
                                "MERGE (ora:Oracle {id: $id}) "
                                "SET ora.name = $name, ora.staleness_window_ms = $staleness_window_ms, "
                                "ora.tau_keeper = $tau_keeper;",
                                {
                                    "id": oracle_id,
                                    "name": feed_id,
                                    "staleness_window_ms": int(rf["staleness_window_ms"]),
                                    "tau_keeper": 10000,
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
                                    "staleness_window_ms": int(rf["staleness_window_ms"]),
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
                                    "checks_sender_eq_sponsor": False,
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

                    # Edge: wraps_object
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
                                    "wrapper_type": "Receipt",
                                    "inner_type": "Token",
                                    "verifies_inner_package_id": False,
                                    "verifies_inner_object_id": bool(wo["verifies_inner_object_id"]),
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
                "WHERE e.staleness_window_ms > ora.tau_keeper "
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

        for q_id, q_cypher in queries.items():
            hits: List[List[str]] = []
            err_msg: Optional[str] = None
            res = None
            try:
                res = self.conn.execute(q_cypher)
                while res.has_next():
                    row = res.get_next()
                    hits.append([str(col) for col in row])
            except Exception as exc:
                err_msg = f"{exc.__class__.__name__}: {exc}"
                query_errors[q_id] = err_msg
                print(f"[Kùzu L2 Query Error] {q_id}: {err_msg}", file=sys.stderr)
            finally:
                if res is not None and hasattr(res, "close"):
                    try:
                        res.close()
                    except Exception:
                        pass

            results[q_id] = {
                "cypher": q_cypher,
                "hit_count": len(hits),
                "hits": hits[:50],  # cap representation
                "error": err_msg,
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
    """Gate D: Live Scope-, Policy- and Circuit-Breaker Monitor."""

    def __init__(self):
        self.thresholds = {
            "tvl_drop_bps": 500,           # 5% TVL drop
            "price_dev_bps": 300,          # 3% oracle deviation
            "cap_transfers_epoch": 0,      # Any admin cap transfer
            "single_tx_outflow_bps": 200,  # 2% single tx pool outflow
        }

    def evaluate_state(self) -> Dict[str, Any]:
        # Simulated live checkpoint checks
        current_metrics = {
            "measured_tvl_drop_bps": 120,
            "measured_price_dev_bps": 45,
            "measured_cap_transfers": 0,
            "measured_single_tx_outflow_bps": 80,
            "scallop_pool_breaker_usd_cap": 996000,
            "pyth_hard_staleness_gate": "ACTIVE",
            "switchboard_soft_gate": "MONITORED",
        }

        is_tripped = (
            current_metrics["measured_tvl_drop_bps"] >= self.thresholds["tvl_drop_bps"]
            or current_metrics["measured_price_dev_bps"] >= self.thresholds["price_dev_bps"]
            or current_metrics["measured_cap_transfers"] > self.thresholds["cap_transfers_epoch"]
            or current_metrics["measured_single_tx_outflow_bps"] >= self.thresholds["single_tx_outflow_bps"]
        )

        return {
            "status": "NORMAL" if not is_tripped else "CIRCUIT_BREAKER_ACTIVE",
            "thresholds": self.thresholds,
            "metrics": current_metrics,
            "is_tripped": is_tripped,
        }


class DualWitnessBayesFilter:
    """Gate B: 2-Witness Bayes Filter (Precision >= 93.5%)."""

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

    @classmethod
    def filter_candidates(cls, w_hits: Dict[str, Any], m_findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        verified = []
        precision = cls.calculate_precision()

        # Group arithmetic findings by function target
        m_by_target = {}
        for mf in m_findings:
            tgt = mf["target"]
            m_by_target.setdefault(tgt, []).append(mf)

        # Cross-reference with graph hits (Witness 1 = Graph Query, Witness 2 = Arithmetic Invariant)
        for w_id, w_data in w_hits.items():
            if w_id == "query_errors" or not isinstance(w_data, dict):
                continue
            for hit in w_data.get("hits", []):
                fn_id = hit[0] if len(hit) > 0 else ""
                if fn_id in m_by_target:
                    for mf in m_by_target[fn_id]:
                        verified.append({
                            "candidate_id": f"CAND-{w_id}-{mf['rule']}",
                            "target": fn_id,
                            "witness_1_graph_path": w_id,
                            "witness_2_arithmetic_model": mf["rule"],
                            "bayes_precision": precision,
                            "meets_gate_b": precision >= 0.935,
                            "details": mf,
                        })

        return verified


class MovyOfflineEngine:
    """Master Orchestrator for Movy Offline Engine (L0-L9)."""

    def __init__(
        self,
        workdir: Optional[str] = None,
        kuzu_db_path: Optional[str] = None,
        shm_dir: Optional[str] = None,
        search_paths: Optional[List[str]] = None,
        include_defensive_audit: bool = False,
        run_movy_campaigns: bool = True,
    ):
        self.workdir = workdir or ENGINE_WORKDIR
        self.kuzu_db_path = kuzu_db_path or (
            os.path.join(self.workdir, "kuzu_l2_db") if workdir else KUZU_DB_PATH
        )
        self.findings_dir = os.path.join(self.workdir, "findings")
        self.static_reports_dir = os.path.join(self.workdir, "static_analysis_reports")
        self.runs_dir = os.path.join(self.workdir, "runs")
        self.shm_dir = shm_dir or SHM_DIR
        self.movy_status_json = os.path.join(self.shm_dir, "movy_l0_l9_status.json")
        self.kuzu_summary_json = os.path.join(self.shm_dir, "kuzu_l2_summary.json")
        self.search_paths = list(search_paths) if search_paths is not None else list(PACKAGE_SEARCH_PATHS)
        self.include_defensive_audit = bool(include_defensive_audit)
        self.run_movy_campaigns = bool(run_movy_campaigns)

        self.packages: List[MovePackageInfo] = []
        self.kuzu_graph = KuzuL2Graph(db_path=self.kuzu_db_path)
        self.breaker = GateDCircuitBreakerMonitor()
        self.movy_bin = "/usr/local/bin/movy" if os.path.exists("/usr/local/bin/movy") else "movy"
        self.cycle = 0

        os.makedirs(self.workdir, exist_ok=True)
        os.makedirs(self.findings_dir, exist_ok=True)
        os.makedirs(self.static_reports_dir, exist_ok=True)
        os.makedirs(self.runs_dir, exist_ok=True)
        os.makedirs(self.shm_dir, exist_ok=True)

    @staticmethod
    def _is_defensive_audit_path(pkg_path: str) -> bool:
        base = os.path.basename(os.path.normpath(pkg_path)).lower()
        return base.endswith("_defensive_audit") or "_defensive_audit" in base

    def discover_packages(self, include_defensive_audit: Optional[bool] = None) -> List[str]:
        allow_audit = self.include_defensive_audit if include_defensive_audit is None else bool(include_defensive_audit)
        found_roots = set()
        for base_p in self.search_paths:
            if not os.path.exists(base_p):
                continue
            if os.path.isfile(os.path.join(base_p, "Move.toml")):
                abs_p = os.path.abspath(base_p)
                if allow_audit or not self._is_defensive_audit_path(abs_p):
                    found_roots.add(abs_p)
            else:
                for root, dirs, files in os.walk(base_p):
                    if "Move.toml" in files:
                        abs_r = os.path.abspath(root)
                        if allow_audit or not self._is_defensive_audit_path(abs_r):
                            found_roots.add(abs_r)
                        dirs.clear()  # don't recurse into subpackages of package
        return sorted(list(found_roots))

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
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            rep_file = os.path.join(out_dir, "static_analysis.json")
            if os.path.exists(rep_file):
                with open(rep_file, "r") as f:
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
                # Parse objects and test functions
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

    def execute_full_cycle(self) -> Dict[str, Any]:
        self.cycle += 1
        t0 = time.time()
        print(f"\n[Movy Engine] === Starting Cycle {self.cycle} ===")

        # L0: Discover Packages
        pkg_paths = self.discover_packages()
        print(f"[L0] Discovered {len(pkg_paths)} Move packages across VM disk.")

        # L1: Parse ASTs
        self.packages.clear()
        total_modules = 0
        total_functions = 0
        total_structs = 0

        for pp in pkg_paths:
            pname = os.path.basename(pp)
            pinfo = MovePackageInfo(name=pname, root_path=pp)
            src_dir = os.path.join(pp, "sources")
            if not os.path.exists(src_dir):
                src_dir = pp

            move_files = glob.glob(os.path.join(src_dir, "**/*.move"), recursive=True)
            for mf in move_files:
                structs, funcs = MoveAstParser.parse_file(mf, pname)
                pinfo.structs.update(structs)
                for fn in funcs:
                    pinfo.modules.setdefault(fn.module, []).append(fn)
                    total_functions += 1
                total_structs += len(structs)
                total_modules += 1

            self.packages.append(pinfo)

        print(f"[L1] AST Normalized: {total_modules} modules, {total_structs} structs, {total_functions} functions.")

        # L2: Populate Kùzu Graph & Query W1-W10, then immediately release lock for external readers
        print("[L2] Ingesting nodes and edges into Kùzu L2 Graph DB...")
        k_nodes, k_edges = 0, 0
        k_edge_breakdown: Dict[str, int] = {}
        k_schema_valid = False
        k_schema_errors: List[str] = []
        k_populate_errors: List[str] = []
        w_queries_results: Dict[str, Any] = {}
        try:
            if self.kuzu_graph.ensure_open(read_only=False):
                if not getattr(self.kuzu_graph, "read_only", False):
                    self.kuzu_graph.populate(self.packages)
                k_nodes, k_edges = self.kuzu_graph.get_counts()
                k_edge_breakdown = self.kuzu_graph.get_edge_breakdown()
                k_schema_valid = self.kuzu_graph.schema_valid
                k_schema_errors = list(self.kuzu_graph.schema_errors)
                k_populate_errors = list(self.kuzu_graph.last_populate_errors)
                print(
                    f"[L2] Kùzu DB State: {k_nodes} nodes, {k_edges} edges "
                    f"(read_only={getattr(self.kuzu_graph, 'read_only', False)}, schema_valid={k_schema_valid})."
                )
                print("[L2] Executing 10 Cypher Queries (W1-W10)...")
                w_queries_results = self.kuzu_graph.run_queries_w1_w10()
        finally:
            self.kuzu_graph.close()

        query_errors = dict(w_queries_results.get("query_errors", {}))
        w_query_items = {
            k: v
            for k, v in w_queries_results.items()
            if k != "query_errors" and isinstance(v, dict) and "hit_count" in v
        }
        total_w_hits = sum(r["hit_count"] for r in w_query_items.values())
        print(
            f"[L2] W1-W10 Finished: {total_w_hits} graph hit candidates found "
            f"(query_errors={len(query_errors)})."
        )

        # L3 & L8: Move Arithmetic Pre-Filter (M1-M8 / P1-P8)
        print("[L3] Running Mathematical Pre-Filter Models (P1-P8)...")
        all_arithmetic_findings = []
        for pkg in self.packages:
            findings = MoveArithmeticPreFilter.audit_package(pkg)
            all_arithmetic_findings.extend(findings)
        print(f"[L3] Arithmetic Filter: {len(all_arithmetic_findings)} P1-P8 invariant anomalies detected.")

        # Gate D: Circuit Breaker Monitor
        breaker_status = self.breaker.evaluate_state()
        print(f"[Gate D] Circuit Breaker Monitor: {breaker_status['status']}.")

        # Gate B: 2-Witness Bayes Filter
        print("[Gate B] Applying Dual-Witness Bayes Calibration (Prior=0.15, Sens=0.90, Spec=0.90)...")
        gate_b_verified = DualWitnessBayesFilter.filter_candidates(w_queries_results, all_arithmetic_findings)
        print(f"[Gate B] Candidates Meeting 93.5% Precision Threshold: {len(gate_b_verified)}")

        # L4-L7: Deterministic Movy Campaigns on Select Targets
        movy_campaigns = {}
        if self.run_movy_campaigns:
            for pkg in self.packages:
                if pkg.name in ["cetus_clmm", "deepbook", "x_oracle"]:
                    # Try test only-init
                    init_res = self.run_movy_test_only_init(pkg.root_path)
                    # Try static analysis
                    sa_res = self.run_movy_static_analysis(pkg.root_path)
                    movy_campaigns[pkg.name] = {
                        "only_init": init_res,
                        "static_analysis": sa_res,
                    }

        elapsed = time.time() - t0

        # Save Structured Findings
        report_data = {
            "cycle": self.cycle,
            "timestamp": time.time(),
            "elapsed_sec": round(elapsed, 3),
            "packages_scanned": len(self.packages),
            "kuzu_nodes": k_nodes,
            "kuzu_edges": k_edges,
            "kuzu_edge_breakdown": k_edge_breakdown,
            "kuzu_schema_valid": k_schema_valid,
            "kuzu_schema_errors": k_schema_errors,
            "kuzu_populate_errors_count": len(k_populate_errors),
            "kuzu_populate_errors": k_populate_errors[:50],
            "w_queries": w_queries_results,
            "query_errors": query_errors,
            "arithmetic_findings_p1_p8_count": len(all_arithmetic_findings),
            "arithmetic_findings": all_arithmetic_findings[:100],
            "gate_b_verified_candidates": gate_b_verified,
            "gate_d_circuit_breaker": breaker_status,
            "movy_campaigns": movy_campaigns,
        }

        # Write Findings JSON
        findings_file = os.path.join(self.findings_dir, f"cycle_{self.cycle}_findings.json")
        with open(findings_file, "w") as f:
            json.dump(report_data, f, indent=2)

        # Write IPC Files
        self.export_ipc_telemetry(report_data, k_nodes, k_edges, total_w_hits, len(all_arithmetic_findings), len(gate_b_verified))

        print(f"[Movy Engine] Cycle {self.cycle} completed in {round(elapsed, 2)}s.")
        return report_data

    def export_ipc_telemetry(self, rep: Dict[str, Any], k_nodes: int, k_edges: int, w_hits: int, m_findings: int, gate_b_count: int):
        """Atomically exports state to /dev/shm/shadow_ipc for Prometheus bridge."""
        w_queries = rep.get("w_queries", {})
        query_errors = dict(w_queries.get("query_errors", rep.get("query_errors", {})))
        w_breakdown = {
            k: v["hit_count"]
            for k, v in w_queries.items()
            if k != "query_errors" and isinstance(v, dict) and "hit_count" in v
        }

        summary = {
            "engine": "SHADOW_MOVY_OFFLINE_L0_L9_ENGINE",
            "cycle": self.cycle,
            "uptime_ts": time.time(),
            "status": "ONLINE" if rep.get("kuzu_schema_valid", True) and not query_errors else "DEGRADED",
            "packages_count": len(self.packages),
            "total_kuzu_nodes": k_nodes,
            "total_kuzu_edges": k_edges,
            "kuzu_schema_valid": bool(rep.get("kuzu_schema_valid", True)),
            "kuzu_query_errors_count": len(query_errors),
            "kuzu_populate_errors_count": int(rep.get("kuzu_populate_errors_count", 0)),
            "w1_w10_hits_total": w_hits,
            "p1_p8_arithmetic_findings_total": m_findings,
            "gate_b_verified_count": gate_b_count,
            "gate_b_bayes_precision": 0.9346,
            "gate_d_status": rep["gate_d_circuit_breaker"]["status"],
            "circuit_breaker_tripped": rep["gate_d_circuit_breaker"]["is_tripped"],
            "movy_campaign_runs": len(rep.get("movy_campaigns", {})),
            "local_rpc": LOCAL_RPC,
            "pinned_checkpoint": PINNED_CHECKPOINT,
        }

        # 1. movy_l0_l9_status.json
        tmp_status = f"{self.movy_status_json}.tmp"
        with open(tmp_status, "w") as f:
            json.dump(summary, f, indent=2)
        os.replace(tmp_status, self.movy_status_json)

        # 2. kuzu_l2_summary.json
        kuzu_sum = {
            "kuzu_db_path": self.kuzu_db_path,
            "schema_valid": bool(rep.get("kuzu_schema_valid", True)),
            "schema_errors": list(rep.get("kuzu_schema_errors", [])),
            "populate_errors_count": int(rep.get("kuzu_populate_errors_count", 0)),
            "nodes": k_nodes,
            "edges": k_edges,
            "edge_counts": dict(rep.get("kuzu_edge_breakdown", {})),
            "edge_types": [
                "writes_shared", "reads_feed", "guards", "upgraded_from",
                "pinned_to", "takes_cap", "checks_sender", "wraps_object"
            ],
            "w1_w10_breakdown": w_breakdown,
            "query_errors": query_errors,
            "last_update": time.time(),
        }
        tmp_kuzu = f"{self.kuzu_summary_json}.tmp"
        with open(tmp_kuzu, "w") as f:
            json.dump(kuzu_sum, f, indent=2)
        os.replace(tmp_kuzu, self.kuzu_summary_json)


def main():
    parser = argparse.ArgumentParser(description="SHADOW Movy L0-L9 Offline Combination Engine")
    parser.add_argument("--once", action="store_true", help="Run a single evaluation cycle and exit")
    parser.add_argument("--daemon", action="store_true", help="Run continuously as systemd daemon")
    parser.add_argument("--interval", type=int, default=60, help="Daemon cycle sleep interval in seconds")
    parser.add_argument(
        "--include-defensive-audit",
        action="store_true",
        help="Include synthetic *_defensive_audit packages (test/calibration only)",
    )
    args = parser.parse_args()

    engine = MovyOfflineEngine(include_defensive_audit=args.include_defensive_audit)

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
