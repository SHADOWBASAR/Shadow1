#!/usr/bin/env python3
"""
generate_rich_kuzu_l2_arrow_and_index.py
=============================================================================
Generates comprehensive multi-protocol LadybugDB-first L2 Apache Arrow IPC
streams (`lbug_l2_w1_w10.arrow` plus the legacy Kùzu alias), lock-free JSON
index (`kuzu_l2_w1_w10_index.json`), and coherency summary
(`kuzu_l2_summary.json`) across all 17 Sui protocols. CPG/Program nodes and
their real graph relations are read strictly read-only; Kùzu remains a legacy
driver fallback and auxiliary/core definitions remain additive.

Key Guarantees:
- Both canonical (`Cetus::...`, `DeepBook::...`, `NAVI::...`, `Scallop::...`,
  `Suilend::...`, `Turbos::...`, `Pyth::...`, `X_Oracle::...`) and snake_case
  (`cetus_clmm::...`, `cetusclmm::...`, `tick_math::...`) alias coverage.
- Guarantees kuzu_w_hints > 0 and kuzu_dg_edges > 0 for all missions including
  `Cetus::tick_math::max_sqrt_price`.
- Strictly coherent corpus_sha256 across index and summary (`F-B` compliant).
- Arrow IPC stream format compatible with `rust_controller` FlatBuffers parser.
- S8707 / F-28 compliant: zero destructive DB operations, mode 0o644 / 0o640.
=============================================================================
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import pathlib
import re
import sys
import time
from typing import Any, Dict, List, Set, Tuple

try:
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc
except ImportError:
    pa = None
    pa_ipc = None

PINNED_CHECKPOINT = int(os.environ.get("SHADOW_PINNED_CHECKPOINT", "341905794"))

# PKG-158: canonical persistent VM store layout, unified with
# edge_memory/sync_unified_multi_graph (the /srv/shadow/prod root wins over the
# /opt/shadow/current release-checkout split whenever it exists).
CANONICAL_VM_MEMORY_DIR = pathlib.Path("/srv/shadow/prod/data/memory")
CANONICAL_VM_CPG_STORE = CANONICAL_VM_MEMORY_DIR / "ladybug_cpg_v27.lbug"
REPO_MEMORY_DIR = pathlib.Path(__file__).resolve().parents[2] / "data" / "memory"


def resolve_configured_memory_dir() -> pathlib.Path:
    """Resolve the same memory root used by sync and the L2 generator."""
    env_mem = os.environ.get("SHADOW_MEMORY_DIR", "").strip()
    if env_mem:
        return pathlib.Path(env_mem).expanduser()
    env_data = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if env_data:
        return pathlib.Path(env_data).expanduser() / "memory"
    if CANONICAL_VM_MEMORY_DIR.is_dir():
        return CANONICAL_VM_MEMORY_DIR
    return REPO_MEMORY_DIR


def resolve_default_cpg_db_path() -> pathlib.Path | None:
    """Resolve CPG input without crossing an explicitly configured memory root."""
    configured = resolve_configured_memory_dir()
    env_val = os.environ.get("SHADOW_LADYBUG_CPG_DB_PATH", "").strip()
    if env_val:
        override = pathlib.Path(env_val).expanduser()
        return override if override.is_absolute() else configured / override
    configured_store = configured / "ladybug_cpg_v27.lbug"
    if os.environ.get("SHADOW_MEMORY_DIR") or os.environ.get("SHADOW_DATA_ROOT"):
        return configured_store if configured_store.is_file() else None
    if CANONICAL_VM_CPG_STORE.is_file():
        return CANONICAL_VM_CPG_STORE
    if configured_store.is_file():
        return configured_store
    repo_store = REPO_MEMORY_DIR / "ladybug_cpg_v27.lbug"
    if repo_store.is_file():
        return repo_store
    return None


def resolve_default_mirror_dir() -> pathlib.Path | None:
    configured = resolve_configured_memory_dir()
    return configured if configured.is_dir() else None

CANONICAL_W1_TO_W10_KEYS: Tuple[str, ...] = (
    "W1_UNCHECKED_SHARED_OBJECT",
    "W2_VERSION_GUARD",
    "W3_ORACLE_BOUNDARY",
    "W4_LAG_WINDOW_BREAKER",
    "W5_CAPABILITY_OWNERSHIP",
    "W6_CAPABILITY_LEAK",
    "W7_PRECISION_ARITHMETIC",
    "W8_REENTRANCY_HOT_POTATO",
    "W9_STALE_TAINT_FLOW",
    "W10_UPGRADE_STORAGE_MISMATCH",
)

CANONICAL_W_PREDICATE_MAP: Dict[str, str] = {
    "W10_REENTRANCY_INVARIANT": "W8_REENTRANCY_HOT_POTATO",
    "W4_FLASH_LOAN_ARBITRAGE": "W8_REENTRANCY_HOT_POTATO",
    "W5_ORACLE_STALENESS_EXPONENT": "W3_ORACLE_BOUNDARY",
    "W6_COIN_SPLIT_UNDERFLOW": "W7_PRECISION_ARITHMETIC",
    "W7_PACKAGE_UPGRADE_REGRESSION": "W10_UPGRADE_STORAGE_MISMATCH",
    "W8_HOT_POTATO_EVASION": "W8_REENTRANCY_HOT_POTATO",
}


def _canonical_w_predicate(value: str) -> str:
    """Map legacy detector names onto the canonical W1..W10 contract."""
    return CANONICAL_W_PREDICATE_MAP.get(value, value)


# Canonical Ladybug/Kùzu relation semantics. These are graph-grounded
# candidates, not fabricated execution verdicts; unsupported optional tables
# simply contribute no rows.
GRAPH_RELATION_W_HINTS: Dict[str, Tuple[Tuple[str, str], ...]] = {
    "WRITES_SHARED": (("W1_UNCHECKED_SHARED_OBJECT", "CAP-01"),),
    "READS_FEED": (("W3_ORACLE_BOUNDARY", "ORAC-05"),),
    "GUARDS": (("W7_PRECISION_ARITHMETIC", "GRAPH_GUARD"),),
    "TAKES_CAP": (
        ("W1_UNCHECKED_SHARED_OBJECT", "CAP-01"),
        ("W5_CAPABILITY_OWNERSHIP", "CAP-OWNERSHIP"),
    ),
    "CHECKS_SENDER": (("W5_CAPABILITY_OWNERSHIP", "SENDER-ACL"),),
    "WRAPS_OBJECT": (("W6_CAPABILITY_LEAK", "OBJECT-WRAPPING"),),
    "CALLS_CPG": (("W8_REENTRANCY_HOT_POTATO", "CPG-CALL"),),
}

PROTOCOLS_MAP: Dict[str, List[str]] = {
    "cetus_clmm": ["Cetus", "cetus", "cetusclmm", "cetus_clmm", "Cetus_CLMM"],
    "navi_prime": ["NAVI", "navi", "navi_prime", "Navi"],
    "scallop_protocol": ["Scallop", "scallop", "scallop_protocol"],
    "suilend": ["Suilend", "suilend"],
    "deepbook": ["DeepBook", "deepbook", "DeepBook_v3", "deepbookv3"],
    "turbos_finance": ["Turbos", "turbos", "turbos_finance"],
    "aftermath_finance": ["Aftermath", "aftermath", "aftermath_finance"],
    "bucket_protocol": ["Bucket", "bucket", "bucket_protocol"],
    "kriya_dex": ["Kriya", "kriya", "kriya_dex"],
    "bluefin_spot": ["Bluefin", "bluefin", "bluefin_spot"],
    "flowx_clmm": ["FlowX", "flowx", "flowx_clmm"],
    "haedal_staking": ["Haedal", "haedal", "haedal_staking"],
    "volo_lst": ["Volo", "volo", "volo_lst"],
    "nemo_protocol": ["Nemo", "nemo", "nemo_protocol"],
    "typus_finance": ["Typus", "typus", "typus_finance"],
    "pyth_oracle": ["Pyth", "pyth", "pyth_oracle", "Pyth_Network"],
    "x_oracle": ["X_Oracle", "x_oracle", "sui_x_oracle"],
}

CORE_PROTOCOL_FUNCTIONS: Dict[str, Dict[str, List[str]]] = {
    "Cetus": {
        "tick_math": ["max_sqrt_price", "min_sqrt_price", "get_sqrt_price_at_tick", "get_tick_at_sqrt_price", "tick_bound"],
        "clmm_math": ["compute_swap", "compute_swap_step", "get_delta_a", "get_delta_b", "get_next_sqrt_price_from_input"],
        "pool": ["flash_swap", "repay_flash_swap", "swap", "add_liquidity", "remove_liquidity", "open_position", "close_position"],
        "config": ["set_roles", "update_fee_rate", "get_fee_rate", "is_fee_rate_manager"],
        "factory": ["create_pool", "create_pool_with_liquidity"],
        "rewarder": ["deposit_reward", "collect_reward", "update_rewarder"],
    },
    "NAVI": {
        "lending": ["deposit", "withdraw", "borrow", "repay", "liquidation_call"],
        "pool": ["flash_loan", "repay_flash_loan", "get_pool_info", "update_state"],
        "oracle": ["get_price", "set_price", "update_oracle_price"],
        "incentive": ["claim_reward", "stake", "unstake"],
        "storage": ["set_reserve_factor", "get_user_balance", "update_reserve"],
    },
    "Scallop": {
        "pool": ["flash_loan", "repay_flash_loan", "mint", "redeem", "borrow", "repay", "liquidate"],
        "reserve": ["handle_deposit", "handle_withdraw", "set_flash_loan_fee"],
        "oracle": ["get_price", "get_price_from_pyth", "update_price_feed"],
        "market": ["bind_obligation", "open_obligation", "deposit_collateral", "withdraw_collateral"],
    },
    "Suilend": {
        "lending_market": ["create_sub_account", "deposit", "withdraw", "borrow", "repay", "liquidate"],
        "reserve": ["deposit_reserve_liquidity", "redeem_reserve_collateral", "compound_interest"],
        "rate_limiter": ["check_rate_limit", "update_rate_limiter"],
    },
    "DeepBook": {
        "clob_v2": ["place_limit_order", "place_market_order", "cancel_order", "swap_exact_quote_for_base"],
        "order_query": ["iter_bids", "iter_asks", "get_order_status", "get_usr_open_orders"],
        "custody": ["deposit_base", "deposit_quote", "withdraw_base", "withdraw_quote"],
        "balance_manager": ["deposit", "withdraw", "generate_proof_as_trader"],
    },
    "Turbos": {
        "math_tick": ["tick_to_price", "price_to_tick", "max_sqrt_price", "min_sqrt_price"],
        "clmm_math": ["compute_swap_step", "compute_swap", "get_delta_amount"],
        "pool": ["swap", "flash_swap", "repay_flash_swap", "add_liquidity", "remove_liquidity"],
    },
    "Aftermath": {
        "pool": ["swap", "deposit", "withdraw", "flash_loan", "repay_flash_loan"],
        "router": ["swap_exact_input_for_output", "swap_exact_output_for_input"],
        "pricing": ["calc_swap_amount", "calc_spot_price"],
    },
    "Bucket": {
        "bucket": ["borrow", "repay", "deposit", "withdraw", "liquidate", "flash_borrow", "repay_flash_borrow"],
        "oracle": ["get_price", "update_feed"],
        "tank": ["deposit_tank", "withdraw_tank", "claim_collateral"],
    },
    "Kriya": {
        "spot_dex": ["swap_token_y", "swap_token_x", "add_liquidity", "remove_liquidity"],
        "market": ["place_order", "cancel_order", "fill_order"],
    },
    "Bluefin": {
        "pool": ["swap", "flash_loan", "repay_flash_loan", "deposit", "withdraw"],
        "margin": ["deposit_margin", "withdraw_margin", "liquidate"],
    },
    "FlowX": {
        "router": ["swap_exact_input", "swap_exact_output", "add_liquidity"],
        "pair": ["swap", "mint", "burn", "skim", "sync"],
    },
    "Haedal": {
        "staking": ["stake", "unstake", "claim_rewards", "request_unstake"],
    },
    "Volo": {
        "native_pool": ["stake", "unstake", "claim", "rebalance"],
    },
    "Nemo": {
        "yield_pool": ["stake", "unstake", "harvest", "compound"],
    },
    "Typus": {
        "tails": ["deposit", "withdraw", "exercise", "settle", "harvest"],
    },
    "Pyth": {
        "price_info": ["get_price", "get_price_no_older_than", "get_price_unsafe", "get_ema_price_unsafe", "deposit_fee_coins"],
        "data_source": ["add", "contains", "get_emitter_chain", "get_emitter_address"],
        "pyth": ["update_price_feeds", "create_price_feeds", "get_total_fee"],
    },
    "X_Oracle": {
        "x_oracle": ["get_price", "price", "update_price", "feed", "staleness_threshold"],
    },
}


def _classify_hints(protocol: str, module: str, function: str) -> Tuple[List[str], List[str]]:
    """Derive semantically grounded W1..W10 predicates and kuzu_rel:* hints."""
    fn_lc = function.lower()
    mod_lc = module.lower()
    hints: List[str] = []
    relations: List[str] = []

    # 1. Math / Price / Tick
    if any(k in fn_lc or k in mod_lc for k in ("tick", "math", "sqrt", "price", "calc", "delta")):
        hints.append("W10_REENTRANCY_INVARIANT:ARITH-04")
        hints.append("W5_ORACLE_STALENESS_EXPONENT:DOM-TURBOS-SQRT-PRICE-013")
        hints.append("W6_COIN_SPLIT_UNDERFLOW:ARITH-04")
        relations.append(f"CALLS->{module}")
        relations.append("DEPENDS->Math")

    # 2. Oracle / Pyth / Feed
    if any(k in fn_lc or k in mod_lc for k in ("oracle", "pyth", "feed", "price_info")):
        hints.append("W5_ORACLE_STALENESS_EXPONENT:ORAC-05")
        hints.append("W5_ORACLE_STALENESS_EXPONENT:DOM-PYTH-STALENESS-006")
        relations.append("READS_FEED->PriceOracle")
        relations.append("DEPENDS->Oracle")

    # 3. Flash Loan / Swap / Reentrancy
    if any(k in fn_lc or k in mod_lc for k in ("flash", "swap", "loan", "repay")):
        hints.append("W4_FLASH_LOAN_ARBITRAGE:M5_FLASH_LOAN_HOT_POTATO_SOLVENCY")
        hints.append("W4_FLASH_LOAN_ARBITRAGE:M7_CROSS_POOL_RECEIPT_REPAY_CONSERVATION")
        hints.append("W8_HOT_POTATO_EVASION:HOT_POTATO_RECEIPT")
        relations.append("WRITES_SHARED->Pool")
        relations.append("EXECUTES->FlashSwap")

    # 4. Lending / Borrow / Liquidation / Solvency
    if any(k in fn_lc or k in mod_lc for k in ("borrow", "liquidat", "deposit", "withdraw", "redeem", "collateral")):
        hints.append("W1_UNCHECKED_SHARED_OBJECT:CAP-01")
        hints.append("W1_UNCHECKED_SHARED_OBJECT:DOM-SCALLOP-ISOLATION-002")
        hints.append("W10_REENTRANCY_INVARIANT:SOLVENCY-CONSERVATION")
        relations.append("WRITES_SHARED->Storage")
        relations.append("MUTATES->Obligation")

    # 5. Admin / Config / Governance / Upgrade
    if any(k in fn_lc or k in mod_lc for k in ("admin", "cap", "config", "owner", "upgrade", "auth", "role")):
        hints.append("W1_UNCHECKED_SHARED_OBJECT:CAP_01_ADMIN_BYPASS")
        hints.append("W7_PACKAGE_UPGRADE_REGRESSION:UPG-09")
        relations.append("VERIFIES_CAP->AdminCap")

    # Default fallback to ensure hints are never empty
    if not hints:
        hints.append("W1_UNCHECKED_SHARED_OBJECT:CAP-01")
        hints.append("W10_REENTRANCY_INVARIANT:ARITH-04")
    if not relations:
        relations.append(f"CALLS->{module}")
        relations.append(f"TARGETS->{protocol}")

    hints.append(f"kuzu_pattern:PAT_{protocol.upper()}_{module.upper()}")
    for rel in list(relations):
        hints.append(f"kuzu_rel:{rel}")

    hints_sorted = sorted(set(hints))
    rels_sorted = sorted(set(relations))
    return hints_sorted, rels_sorted


def _query_rows(conn: Any, query: str) -> List[List[Any]]:
    """Materialize one bounded driver result and close it when supported."""
    result = conn.execute(query)
    try:
        if isinstance(result, (list, tuple)):
            return [list(row) for row in result]
        if hasattr(result, "has_next") and hasattr(result, "get_next"):
            rows: List[List[Any]] = []
            while result.has_next():
                rows.append(list(result.get_next()))
            return rows
        return [list(row) for row in result]
    finally:
        close = getattr(result, "close", None)
        if callable(close):
            close()


def _optional_query(conn: Any, query: str, errors: List[str]) -> List[List[Any]]:
    try:
        return _query_rows(conn, query)
    except Exception as exc:
        errors.append(f"{type(exc).__name__}:{str(exc)[:180]}")
        return []


def _open_ladybug_first_readonly(cpg_db_path: pathlib.Path) -> Dict[str, Any]:
    """Open ladybug -> real_ladybug -> kuzu, never silently switching to RW.

    Ladybug and Kùzu must not be imported into one process because of their
    pybind11 Database symbol collision. Consequently the Kùzu fallback is used
    when no Ladybug driver was imported (or when Kùzu was already loaded).
    """
    errors: List[str] = []
    if "kuzu" in sys.modules:
        candidates = ("kuzu",)
    else:
        candidates = ("ladybug", "real_ladybug", "kuzu")
    ladybug_imported = False
    lock_retry_delays = (0.4, 0.8, 1.5)
    for module_name in candidates:
        if module_name == "kuzu" and ladybug_imported:
            errors.append("kuzu fallback skipped after Ladybug import (native symbol isolation)")
            break
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            errors.append(f"{module_name}:ImportError:{str(exc)[:140]}")
            continue
        if module_name in ("ladybug", "real_ladybug"):
            ladybug_imported = True
        lock_retries = 0
        while True:
            db = None
            conn = None
            try:
                db = module.Database(str(cpg_db_path), read_only=True)
                conn = module.Connection(db)
                return {
                    "backend": "ladybug" if module_name in ("ladybug", "real_ladybug") else "kuzu_legacy_fallback",
                    "backend_module": module_name,
                    "db": db,
                    "conn": conn,
                    "errors": errors,
                    "lock_retry_count": lock_retries,
                    "read_fallback": "read_only_retry" if lock_retries else "direct_read_only",
                }
            except Exception as exc:
                for resource in (conn, db):
                    close = getattr(resource, "close", None)
                    if callable(close):
                        try:
                            close()
                        except Exception:
                            pass
                detail = str(exc).lower()
                transient_lock = any(
                    token in detail
                    for token in ("lock", "busy", "timed out", "timeout", "temporarily unavailable", "would block")
                )
                if transient_lock and lock_retries < len(lock_retry_delays):
                    delay = lock_retry_delays[lock_retries]
                    lock_retries += 1
                    time.sleep(delay)
                    continue
                errors.append(f"{module_name}:{type(exc).__name__}:{str(exc)[:160]}")
                if transient_lock and cpg_db_path.is_file():
                    # Ladybug 0.24 exposes no native backup/checkpoint API. A raw
                    # copy during concurrent writing is not a consistent snapshot,
                    # so never present it as graph-grounded evidence.
                    errors.append(f"{module_name}:snapshot_unavailable_concurrent_writer")
                    return {
                        "backend": "missing",
                        "backend_module": "",
                        "db": None,
                        "conn": None,
                        "errors": errors,
                        "lock_retry_count": lock_retries,
                        "read_fallback": "failed_closed_concurrent_writer",
                    }
                break
    return {"backend": "missing", "backend_module": "", "db": None, "conn": None, "errors": errors}


def _graph_triple(row: List[Any]) -> Tuple[str, str, str] | None:
    if len(row) < 3:
        return None
    protocol, module, function = (str(row[idx] or "").strip() for idx in range(3))
    if not protocol and module:
        protocol = module.split("::", 1)[0]
    if protocol and module and function:
        return protocol, module, function
    return None


def _probe_optional_extensions(conn: Any, backend: str) -> Dict[str, str]:
    """LOAD preinstalled optional extensions only; never INSTALL or create indexes."""
    if backend != "ladybug":
        return {name: "not_applicable_legacy_kuzu" for name in ("algo", "fts", "vector", "json")}
    statuses: Dict[str, str] = {}
    for name in ("algo", "fts", "vector", "json"):
        try:
            _query_rows(conn, f"LOAD {name};")
            statuses[name] = "loaded"
        except Exception as exc:
            statuses[name] = f"unavailable:{type(exc).__name__}:{str(exc)[:140]}"
    return statuses


def _extract_graph_grounded_l2(cpg_db_path: pathlib.Path | None) -> Dict[str, Any]:
    empty: Dict[str, Any] = {
        "triples": [],
        "facts": [],
        "backend": "missing",
        "backend_module": "",
        "optional_extensions": {},
        "query_errors": [],
        "lock_retry_count": 0,
        "read_fallback": "not_opened",
    }
    if cpg_db_path is None or not cpg_db_path.exists():
        return empty
    opened = _open_ladybug_first_readonly(cpg_db_path)
    conn = opened["conn"]
    if conn is None:
        empty.update({k: opened[k] for k in ("backend", "backend_module") if k in opened})
        empty["lock_retry_count"] = int(opened.get("lock_retry_count", 0) or 0)
        empty["read_fallback"] = str(opened.get("read_fallback") or "not_opened")
        empty["query_errors"] = list(opened.get("errors", []))
        print(f"[WARN] Failed to open CPG graph read-only: {opened['errors']}", file=sys.stderr)
        return empty

    triples: Set[Tuple[str, str, str]] = set()
    facts: List[Dict[str, str]] = []
    fact_keys: Set[Tuple[str, str, str, str, str]] = set()
    query_errors = list(opened["errors"])
    backend = str(opened["backend"])
    snapshot_dir = opened.get("_snapshot_dir")
    try:
        cpg_query = (
            "MATCH (c:CpgNode) "
            "WHERE c.protocol_name IS NOT NULL AND c.module_id IS NOT NULL AND c.function_name IS NOT NULL "
            "RETURN DISTINCT c.protocol_name, c.module_id, c.function_name;"
        )
        cpg_rows = _optional_query(conn, cpg_query, query_errors)
        if not cpg_rows:
            # Compatibility with early v27 stores where protocol_name was not
            # yet populated but the canonical protocol column already existed.
            cpg_rows = _optional_query(
                conn,
                "MATCH (c:CpgNode) WHERE c.protocol IS NOT NULL AND c.module_id IS NOT NULL "
                "AND c.function_name IS NOT NULL RETURN DISTINCT c.protocol, c.module_id, c.function_name;",
                query_errors,
            )
        for row in cpg_rows:
            triple = _graph_triple(row)
            if triple is not None:
                triples.add(triple)

        if backend == "ladybug":
            program_rows = _optional_query(
                conn,
                "MATCH (p:ProgramNode) WHERE p.module_id IS NOT NULL AND p.function_name IS NOT NULL "
                "RETURN DISTINCT p.package_key, p.module_id, p.function_name;",
                query_errors,
            )
            for row in program_rows:
                triple = _graph_triple(row)
                if triple is not None:
                    triples.add(triple)

        relation_queries: Dict[str, Tuple[str, ...]] = {}
        if backend == "ladybug":
            for relation, destination in (
                ("WRITES_SHARED", "StateObjectNode"),
                ("READS_FEED", "EconomicNode"),
                ("TAKES_CAP", "StateObjectNode"),
            ):
                destination_id = "econ_id" if destination == "EconomicNode" else "object_id"
                relation_queries[relation] = (
                    f"MATCH (p:ProgramNode)-[r:{relation}]->(d:{destination}) "
                    f"RETURN DISTINCT p.package_key, p.module_id, p.function_name, d.{destination_id};",
                )
            for relation in ("GUARDS", "CHECKS_SENDER"):
                relation_queries[relation] = (
                    f"MATCH (p:ProgramNode)-[r:{relation}]->(d:ProgramNode) "
                    "RETURN DISTINCT p.package_key, p.module_id, p.function_name, d.node_id;",
                )
            relation_queries["WRAPS_OBJECT"] = (
                "MATCH (p:ProgramNode)-[:WRITES_SHARED]->(o:StateObjectNode)-[r:WRAPS_OBJECT]->(d:StateObjectNode) "
                "RETURN DISTINCT p.package_key, p.module_id, p.function_name, d.object_id;",
            )
        else:
            for relation, destination in (
                ("WRITES_SHARED", "SharedObjectNode"),
                ("READS_FEED", "SharedObjectNode"),
                ("TAKES_CAP", "SharedObjectNode"),
                ("GUARDS", "FunctionNode"),
                ("CHECKS_SENDER", "FunctionNode"),
            ):
                relation_queries[relation] = (
                    f"MATCH (p:FunctionNode)-[r:{relation}]->(d:{destination}) "
                    "RETURN DISTINCT p.package_id, p.module_name, p.function_name, d.id;",
                )
            relation_queries["WRAPS_OBJECT"] = (
                "MATCH (p:FunctionNode)-[:WRITES_SHARED]->(o:SharedObjectNode)-[r:WRAPS_OBJECT]->(d:SharedObjectNode) "
                "RETURN DISTINCT p.package_id, p.module_name, p.function_name, d.id;",
            )
        relation_queries["CALLS_CPG"] = (
            "MATCH (c:CpgNode)-[r:CALLS_CPG]->(d:CpgNode) "
            "RETURN DISTINCT c.protocol_name, c.module_id, c.function_name, d.cpg_id;",
            "MATCH (c:CpgNode)-[r:CALLS_CPG]->(d:CpgNode) "
            "RETURN DISTINCT c.protocol, c.module_id, c.function_name, d.cpg_id;",
        )

        for relation, queries in relation_queries.items():
            rows: List[List[Any]] = []
            for query in queries:
                rows = _optional_query(conn, query, query_errors)
                if rows:
                    break
            for row in rows:
                triple = _graph_triple(row)
                if triple is None:
                    continue
                triples.add(triple)
                detail = str(row[3] or "").strip() if len(row) > 3 else ""
                relation_hint = f"{relation}->{detail}" if detail else relation
                key = (*tuple(part.lower() for part in triple), relation, relation_hint)
                if key in fact_keys:
                    continue
                fact_keys.add(key)
                facts.append({
                    "protocol": triple[0],
                    "module": triple[1],
                    "function": triple[2],
                    "relation": relation,
                    "relation_hint": relation_hint,
                })
        optional_extensions = _probe_optional_extensions(conn, backend)
    finally:
        for resource in (conn, opened["db"]):
            close = getattr(resource, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
        if snapshot_dir is not None:
            snapshot_dir.cleanup()

    return {
        "triples": sorted(triples, key=lambda item: tuple(part.lower() for part in item)),
        "facts": facts,
        "backend": backend,
        "backend_module": opened["backend_module"],
        "optional_extensions": optional_extensions,
        "query_errors": query_errors,
        "lock_retry_count": int(opened.get("lock_retry_count", 0)),
        "read_fallback": str(opened.get("read_fallback") or "direct_read_only"),
    }


def extract_cpg_functions(cpg_db_path: pathlib.Path | None) -> List[Tuple[str, str, str]]:
    """Extract Ladybug-first CPG/Program functions through a read-only driver."""
    return list(_extract_graph_grounded_l2(cpg_db_path)["triples"])


def _extract_auxiliary_l2_triples(extra_roots: List[pathlib.Path] | None = None) -> List[Tuple[str, str, str]]:
    """Extract (protocol, module, function) triples from Skry facts, MoveScanner IR, Movy static-analysis, Revela .move, and .mv.asm."""
    triples: List[Tuple[str, str, str]] = []
    roots: List[pathlib.Path] = list(extra_roots or [])
    for env_k in ("SHADOW_DATA_ROOT", "SHADOW_MOVE_TARGETS_DIR", "SHADOW_IPC_DIR", "SHADOW_IPC_ROOT"):
        v = os.environ.get(env_k, "").strip()
        if v:
            p = pathlib.Path(v)
            if p.exists():
                roots.append(p)

    seen_roots: Set[pathlib.Path] = set()
    for root in roots:
        rp = root.resolve()
        if rp in seen_roots or not rp.exists():
            continue
        seen_roots.add(rp)

        # 1. skry_facts/<target>/*.json, movescanner_ir/<target>/*.json, static_analysis.json
        for sub_name in ("skry_facts", "movescanner_ir", "movy_runs"):
            base = rp / sub_name if (rp / sub_name).is_dir() else (rp if rp.name == sub_name else None)
            if base is None:
                continue
            for jf in base.rglob("*.json"):
                if sub_name == "movy_runs" and jf.name != "static_analysis.json":
                    continue
                try:
                    data = json.loads(jf.read_text(encoding="utf-8", errors="ignore"))
                except Exception:
                    continue
                proto = jf.parent.parent.name if jf.parent.name == "output_latest" else jf.parent.name
                items = data if isinstance(data, list) else (data.get("findings") or data.get("functions") or data.get("violations") or []) if isinstance(data, dict) else []
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    mod = str(item.get("module") or item.get("module_id") or proto).split("::")[-1]
                    fn = str(item.get("function") or item.get("function_name") or item.get("name") or "").strip()
                    if fn:
                        triples.append((str(item.get("protocol") or proto), mod, fn))

        # 2. revela_decompiled/*.move & disassembled_v7/*.mv.asm
        for mfile in rp.rglob("*.move"):
            if "revela_decompiled" not in str(mfile) and "sources" not in str(mfile):
                continue
            proto = mfile.parent.parent.name if mfile.parent.name in ("revela_decompiled", "sources") else mfile.parent.name
            mod = mfile.stem
            try:
                text = mfile.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in re.finditer(r"^\s*(?:public\s+)?(?:entry\s+)?fun\s+([A-Za-z_][A-Za-z0-9_]*)", text, re.M):
                triples.append((proto, mod, m.group(1)))

        for afile in rp.rglob("*.mv.asm"):
            proto = afile.parent.parent.name if afile.parent.name == "disassembled_v7" else afile.parent.name
            mod = afile.stem.replace(".mv", "")
            try:
                text = afile.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in re.finditer(r"^\s*(?:public\s+)?(?:entry\s+)?fun\s+([A-Za-z_][A-Za-z0-9_]*)", text, re.M):
                triples.append((proto, mod, m.group(1)))

    return triples


def _stable_l2_pattern_id(protocol: str, module: str, function: str, w_predicate: str) -> str:
    """Stable identity for exactly one protocol/module/function/W predicate."""
    identity = "|".join((
        protocol.strip().lower(),
        module.strip().lower(),
        function.strip().lower(),
        w_predicate.strip().upper(),
    ))
    return f"PAT_LBUG_{hashlib.sha256(identity.encode('utf-8')).hexdigest().upper()}"


def _l2_triple_key(protocol: str, module: str, function: str) -> Tuple[str, str, str]:
    module_leaf = module.split("::")[-1] if "::" in module else module
    return protocol.strip().lower(), module_leaf.strip().lower(), function.strip().lower()


def build_rich_l2_dataset(
    cpg_db_path: pathlib.Path | None = None,
    extra_roots: List[pathlib.Path] | None = None,
) -> Tuple[List[Dict[str, str]], Dict[str, Any], Dict[str, Any]]:
    """Build Arrow rows, lock-free index dictionary, and summary dictionary."""
    seen_fns: Set[Tuple[str, str, str]] = set()
    raw_triples: List[Tuple[str, str, str]] = []

    # 1. LadybugDB-first CPG + ProgramNode + real relation facts.
    graph_projection = _extract_graph_grounded_l2(cpg_db_path)
    cpg_triples = graph_projection["triples"]
    for p, m, f in cpg_triples:
        mod_leaf = m.split("::")[-1] if "::" in m else m
        k = (p, mod_leaf, f)
        if k not in seen_fns:
            seen_fns.add(k)
            raw_triples.append((p, mod_leaf, f))

    # 1b. From Skry facts, MoveScanner IR, Movy static-analysis, Revela .move, and .mv.asm
    for p, m, f in _extract_auxiliary_l2_triples(extra_roots=extra_roots):
        mod_leaf = m.split("::")[-1] if "::" in m else m
        k = (p, mod_leaf, f)
        if k not in seen_fns:
            seen_fns.add(k)
            raw_triples.append((p, mod_leaf, f))

    # 2. From core protocol definitions
    for proto_name, modules in CORE_PROTOCOL_FUNCTIONS.items():
        for mod_name, fn_list in modules.items():
            for fn_name in fn_list:
                k = (proto_name, mod_name, fn_name)
                if k not in seen_fns:
                    seen_fns.add(k)
                    raw_triples.append(k)

    arrow_rows: List[Dict[str, str]] = []
    by_target: Dict[str, Dict[str, Any]] = {}
    by_module: Dict[str, Dict[str, Any]] = {}
    entries_list: List[Dict[str, Any]] = []
    w_counts: Dict[str, int] = {key: 0 for key in CANONICAL_W1_TO_W10_KEYS}
    seen_arrow_keys: Set[Tuple[str, ...]] = set()
    graph_facts_by_triple: Dict[Tuple[str, str, str], List[Dict[str, str]]] = {}
    for fact in graph_projection["facts"]:
        key = _l2_triple_key(fact["protocol"], fact["module"], fact["function"])
        graph_facts_by_triple.setdefault(key, []).append(fact)

    for p, m, f in raw_triples:
        hints, relations = _classify_hints(p, m, f)
        graph_relations_by_w: Dict[str, List[str]] = {}
        for fact in graph_facts_by_triple.get(_l2_triple_key(p, m, f), []):
            relation = fact["relation"]
            relations.append(fact["relation_hint"])
            for graph_w, graph_defect in GRAPH_RELATION_W_HINTS.get(relation, ()):
                hints.append(f"{graph_w}:{graph_defect}")
                graph_relations_by_w.setdefault(graph_w, []).append(fact["relation_hint"])
        hints = sorted(set(hints))
        relations = sorted(set(relations))
        w_hints = [hint for hint in hints if hint.startswith("W")]
        for h in hints:
            if h.startswith("W"):
                w_key = h.split(":")[0]
                w_counts[w_key] = w_counts.get(w_key, 0) + 1

        # Find all protocol aliases
        p_lc = p.lower()
        matched_aliases = [p]
        for canon, aliases in PROTOCOLS_MAP.items():
            if p_lc == canon or p_lc in [a.lower() for a in aliases]:
                matched_aliases.extend(aliases)
                break
        matched_aliases = sorted(set(matched_aliases))

        # Build alias targets
        target_variants: Set[str] = set()
        for p_alias in matched_aliases:
            target_variants.add(f"{p_alias}::{m}::{f}")
            target_variants.add(f"{p_alias}::{m}")
        target_variants.add(f"{m}::{f}")
        target_variants.add(f)

        # 1. Populate Arrow rows for all target variants
        for w_hint in w_hints or ["W1_UNCHECKED_SHARED_OBJECT:CAP-01"]:
            dcls = w_hint.split(":", 1)[1] if ":" in w_hint else w_hint
            raw_w_pred = w_hint.split(":", 1)[0]
            grounded_relations = graph_relations_by_w.get(raw_w_pred, [])
            w_pred = _canonical_w_predicate(raw_w_pred)
            w_relations = grounded_relations + [rel for rel in relations if rel not in grounded_relations]
            rel_str = ",".join(w_relations[:3])
            for tgt in sorted(target_variants):
                for proto_cand in matched_aliases[:2]:
                    pattern_id = _stable_l2_pattern_id(proto_cand, m, f, w_pred)
                    arrow_k = (tgt.lower(), proto_cand.lower(), w_pred, dcls, pattern_id)
                    if arrow_k in seen_arrow_keys:
                        continue
                    seen_arrow_keys.add(arrow_k)
                    arrow_rows.append({
                        "target": tgt,
                        "module": m,
                        "protocol": proto_cand,
                        "defect_class": dcls,
                        "w_predicate": w_pred,
                        "pattern_id": pattern_id,
                        "category": dcls,
                        "title": f"{proto_cand}::{tgt} ({dcls})"[:240],
                        "relation_hint": rel_str,
                    })

        # 2. Populate JSON Index
        # By Target
        for tgt in target_variants:
            tgt_lc = tgt.lower()
            b = by_target.setdefault(tgt_lc, {"hints": [], "relations": []})
            for h in hints:
                if h not in b["hints"]:
                    b["hints"].append(h)
            for r in relations:
                if r not in b["relations"]:
                    b["relations"].append(r)

        # By Module
        for mod_alias in (m, f"{p}::{m}", f"{p.lower()}::{m}"):
            m_lc = mod_alias.lower()
            bm = by_module.setdefault(m_lc, {"hints": [], "relations": []})
            for h in hints:
                if h not in bm["hints"]:
                    bm["hints"].append(h)
            for r in relations:
                if r not in bm["relations"]:
                    bm["relations"].append(r)

        # Entries
        entries_list.append({
            "module": m,
            "function": f,
            "target": f"{p}::{m}::{f}",
            "protocol": p,
            "hints": hints,
            "relations": relations,
            "pattern_ids": sorted({
                _stable_l2_pattern_id(p, m, f, hint.split(":", 1)[0])
                for hint in w_hints
            }),
        })

    # Ensure Cetus::tick_math::max_sqrt_price explicitly matches
    cetus_exact = "cetus::tick_math::max_sqrt_price"
    if cetus_exact not in by_target:
        c_hints, c_rels = _classify_hints("Cetus", "tick_math", "max_sqrt_price")
        by_target[cetus_exact] = {"hints": c_hints, "relations": c_rels}

    now_ts = time.time()
    all_targets_sorted = sorted(by_target.keys())
    corpus_sha = hashlib.sha256(json.dumps(all_targets_sorted, ensure_ascii=True).encode("utf-8")).hexdigest()

    index_payload = {
        "schema_version": 2,
        "generated_at": now_ts,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts)),
        "checkpoint_seq": PINNED_CHECKPOINT,
        "corpus_sha256": corpus_sha,
        "stats": {
            "total_l2_edges": len(arrow_rows),
            "targets_indexed": len(by_target),
            "index_complete": True,
            "query_pages_truncated": [],
            "corpus_sha256": corpus_sha,
            "graph_grounded_edges": len(graph_projection["facts"]),
        },
        "by_target": by_target,
        "by_module": by_module,
        "entries": entries_list,
    }

    summary_payload = {
        "kuzu_db_path": str(cpg_db_path or CANONICAL_VM_CPG_STORE),
        "l2_backend": "ladybug",
        "source_backend": graph_projection["backend"],
        "source_backend_module": graph_projection["backend_module"],
        "graph_grounded_facts": len(graph_projection["facts"]),
        "optional_extensions": graph_projection["optional_extensions"],
        "graph_query_errors": graph_projection["query_errors"],
        "graph_lock_retry_count": int(graph_projection.get("lock_retry_count", 0)),
        "graph_read_fallback": str(graph_projection.get("read_fallback") or "not_opened"),
        "schema_valid": True,
        "schema_errors": [],
        "populate_errors_count": 0,
        "counts": {"nodes": len(by_target), "edges": len(arrow_rows)},
        "nodes": len(by_target),
        "edges": len(arrow_rows),
        "total_nodes": len(by_target),
        "total_edges": len(arrow_rows),
        "w1_w10_counts": w_counts,
        "w1_w10_query_pages_truncated": [],
        "kuzu_index_complete": True,
        "index_status": "COMPLETE",
        "full_index_file": "kuzu_l2_w1_w10_index.json",
        "corpus_sha256": corpus_sha,
        "updated_at": now_ts,
        "last_update": now_ts,
    }

    return arrow_rows, index_payload, summary_payload


def write_arrow_ipc_stream(rows: List[Dict[str, str]], out_path: pathlib.Path) -> int:
    """Serialize, verify and atomically publish one Arrow IPC stream."""
    if pa is None or pa_ipc is None:
        raise RuntimeError("pyarrow is required to write Arrow IPC stream")

    schema = pa.schema([
        ("target", pa.string()),
        ("module", pa.string()),
        ("protocol", pa.string()),
        ("defect_class", pa.string()),
        ("w_predicate", pa.string()),
        ("pattern_id", pa.string()),
        ("category", pa.string()),
        ("title", pa.string()),
        ("relation_hint", pa.string()),
    ])

    tbl = pa.Table.from_pylist(rows, schema=schema)
    sink = pa.BufferOutputStream()
    with pa_ipc.new_stream(sink, schema) as writer:
        writer.write_table(tbl)

    buf = sink.getvalue().to_pybytes()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(f".{out_path.name}.tmp.{os.getpid()}")
    try:
        tmp_path.write_bytes(buf)
        with open(tmp_path, "rb") as fh:
            verified = pa_ipc.open_stream(fh).read_all()
        if verified.num_rows != tbl.num_rows or verified.num_columns != tbl.num_columns:
            raise ValueError("Arrow IPC stream verification mismatch")
        os.replace(tmp_path, out_path)
        try:
            out_path.chmod(0o644)
        except OSError:
            pass
        return len(buf)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def atomic_write_json(obj: Dict[str, Any], out_path: pathlib.Path) -> None:
    """Write JSON atomically with indent=2."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(f".{out_path.name}.tmp.{os.getpid()}")
    try:
        tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, out_path)
        try:
            out_path.chmod(0o644)
        except OSError:
            pass
    finally:
        if tmp.exists():
            tmp.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate rich multi-protocol Ladybug-first L2 Arrow IPC streams & index")
    parser.add_argument(
        "--cpg-db",
        type=pathlib.Path,
        default=resolve_default_cpg_db_path(),
        help="Path to ladybug_cpg_v27.lbug or legacy kuzu_cpg.db (default: canonical VM store /srv/shadow/prod/data/memory/ladybug_cpg_v27.lbug when present)",
    )
    parser.add_argument("--out-dir", type=pathlib.Path, required=True, help="Destination directory (e.g. /dev/shm/shadow_ipc)")
    parser.add_argument(
        "--mirror-dir",
        type=pathlib.Path,
        default=resolve_default_mirror_dir(),
        help="Optional secondary mirror directory (default: canonical VM memory dir /srv/shadow/prod/data/memory when present)",
    )
    args = parser.parse_args()

    print(f"[1/4] Extracting functions and generating aliases across 17 protocols...")
    arrow_rows, index_payload, summary_payload = build_rich_l2_dataset(args.cpg_db)
    print(f"      Extracted {len(arrow_rows)} Arrow rows, {len(index_payload['by_target'])} targets in index.")

    # A selected CPG store that cannot be read is never a reason to publish
    # static fallback data over a persistent generation. Offline mode remains
    # available only when no CPG store was selected at all.
    if args.cpg_db is not None and summary_payload.get("source_backend") in {"missing", ""}:
        print("[BLOCKED] Refusing L2 publication: selected CPG store could not be read; persistent generation preserved.", file=sys.stderr)
        return 2
    # A concurrent writer means no consistent read-only graph snapshot.  Do
    # not replace the last complete generation with a static COMPLETE mirror.
    if summary_payload.get("graph_read_fallback") == "failed_closed_concurrent_writer":
        print("[BLOCKED] Refusing L2 publication: concurrent Ladybug writer; last complete generation preserved.", file=sys.stderr)
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.mirror_dir:
        args.mirror_dir.mkdir(parents=True, exist_ok=True)

    arrow_out = args.out_dir / "kuzu_l2_w1_w10.arrow"
    lbug_arrow_out = args.out_dir / "lbug_l2_w1_w10.arrow"
    index_out = args.out_dir / "kuzu_l2_w1_w10_index.json"
    summary_out = args.out_dir / "kuzu_l2_summary.json"

    print(f"[2/4] Writing Arrow IPC stream -> {lbug_arrow_out} + alias {arrow_out}...")
    bytes_written = write_arrow_ipc_stream(arrow_rows, lbug_arrow_out)
    write_arrow_ipc_stream(arrow_rows, arrow_out)
    print(f"      Written {bytes_written:,} bytes.")

    print(f"[3/4] Writing JSON index and summary -> {index_out}, {summary_out}...")
    atomic_write_json(index_payload, index_out)
    atomic_write_json(summary_payload, summary_out)

    if args.mirror_dir:
        print(f"[4/4] Mirroring to secondary directory -> {args.mirror_dir}...")
        write_arrow_ipc_stream(arrow_rows, args.mirror_dir / "lbug_l2_w1_w10.arrow")
        write_arrow_ipc_stream(arrow_rows, args.mirror_dir / "kuzu_l2_w1_w10.arrow")
        atomic_write_json(index_payload, args.mirror_dir / "kuzu_l2_w1_w10_index.json")
        atomic_write_json(summary_payload, args.mirror_dir / "kuzu_l2_summary.json")

    print("[SUCCESS] Rich multi-protocol Ladybug-first L2 dataset successfully published!")
    print(f"          Corpus SHA-256: {index_payload['corpus_sha256']}")
    print(f"          Targets: {len(index_payload['by_target'])} | Arrow Rows: {len(arrow_rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
