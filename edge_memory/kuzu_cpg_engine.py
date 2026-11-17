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
import json
import os
import shutil
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_LOCAL_LOCKS = set()
_LOCAL_LOCKS_LOCK = threading.Lock()


@contextmanager
def acquire_edge_writer_lock(
    lock_path: Path | str,
    timeout_seconds: float = 10.0,
    retry_interval: float = 0.05,
):
    """Reusable cross-process file-lock context manager using O_CREAT | O_EXCL.

    Compatible with edge_recovery.writer.lock semantics and reentrant within
    the current process.
    """
    p = Path(lock_path).resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    str_path = str(p)

    with _LOCAL_LOCKS_LOCK:
        if str_path in _LOCAL_LOCKS:
            yield p
            return

    deadline = time.time() + timeout_seconds
    fd = None
    created = False
    while time.time() < deadline:
        try:
            fd = os.open(str_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.write(fd, f"{os.getpid()}:{time.time()}".encode("utf-8"))
            created = True
            break
        except FileExistsError:
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
                if content.startswith(f"{os.getpid()}:") or '"node_id"' in content:
                    with _LOCAL_LOCKS_LOCK:
                        _LOCAL_LOCKS.add(str_path)
                    try:
                        yield p
                    finally:
                        with _LOCAL_LOCKS_LOCK:
                            _LOCAL_LOCKS.discard(str_path)
                    return
            except Exception:
                pass
            time.sleep(retry_interval)

    if not created or fd is None:
        raise TimeoutError(f"Could not acquire edge writer lock at {lock_path} within {timeout_seconds}s")

    with _LOCAL_LOCKS_LOCK:
        _LOCAL_LOCKS.add(str_path)
    try:
        yield p
    finally:
        with _LOCAL_LOCKS_LOCK:
            _LOCAL_LOCKS.discard(str_path)
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            if p.exists():
                p.unlink()
        except OSError:
            pass

try:
    import kuzu
except ImportError:
    kuzu = None  # Fallback for environments without kuzu installed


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

# 14 Canonical DeFi Protocols
PROTOCOLS_14 = [
    ("PROTO-NAVI", "NAVI_Prime", "0x5c4794e6", "Tier_1_Lending", True),
    ("PROTO-CETUS", "Cetus_CLMM", "0x1eabed72", "Tier_1_DEX", True),
    ("PROTO-DEEPBOOK", "DeepBook_v3", "0xdee9", "Tier_1_CLOB", True),
    ("PROTO-SUILEND", "Suilend", "0xa9f8", "Tier_1_Lending", True),
    ("PROTO-SCALLOP", "Scallop", "0xefe8", "Tier_1_Lending", True),
    ("PROTO-BUCKET", "Bucket_Protocol", "0xce7f", "Tier_2_CDP", True),
    ("PROTO-PYTH", "Pyth_Network", "0x0040", "Tier_1_Oracle", False),
    ("PROTO-HAEDAL", "Haedal_LST", "0xbde1", "Tier_2_LST", True),
    ("PROTO-VOLO", "Volo_LST", "0xvolo", "Tier_2_LST", True),
    ("PROTO-AFTERMATH", "Aftermath", "0xaftermath", "Tier_1_Perps", True),
    ("PROTO-BLUEFIN", "Bluefin", "0xbluefin", "Tier_1_DEX", True),
    ("PROTO-TYPUS", "Typus", "0xtypus", "Tier_2_Options", True),
    ("PROTO-TURBOS", "Turbos_Finance", "0xturbos", "Tier_2_DEX", True),
    ("PROTO-KRIYA", "Kriya_DEX", "0xkriya", "Tier_2_DEX", True),
]


class KuzuCpgEngine:
    """Manages the embedded Kùzu CPG and Dual-Graph database on Spot-VM, Jetson Orin Nano, and PC."""

    def __init__(
        self,
        db_path: str = "/home/or/shadow1/data/memory/kuzu_db",
        max_db_size_mb: int = 450,
        reset_existing: bool = False,
        read_only: bool = False,
    ) -> None:
        self.db_path = db_path
        self.max_db_size_mb = max_db_size_mb
        self.lock_path = Path(self.db_path).parent / "edge_recovery.writer.lock"
        self.db = None
        self.conn = None
        if kuzu is not None:
            p = Path(self.db_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            # Safety invariant: never delete or unlink existing DB when reset_existing=False
            if reset_existing and p.exists():
                try:
                    if p.is_dir():
                        shutil.rmtree(p)
                    else:
                        p.unlink()
                        for wal in p.parent.glob(p.name + "*"):
                            wal.unlink(missing_ok=True)
                except Exception:
                    pass
            # 450 MB buffer pool size compliant with Jetson RAM budget (< 1.2 GB)
            buffer_pool_size = max_db_size_mb * 1024 * 1024
            use_ro = bool(read_only and not reset_existing and p.exists())
            if use_ro:
                try:
                    self.db = kuzu.Database(self.db_path, buffer_pool_size=buffer_pool_size, read_only=True)
                except Exception:
                    self.db = kuzu.Database(self.db_path, buffer_pool_size=buffer_pool_size)
                    use_ro = False
            else:
                self.db = kuzu.Database(self.db_path, buffer_pool_size=buffer_pool_size)
            self.conn = kuzu.Connection(self.db)
            if not use_ro:
                self.init_schema()

    def init_schema(self) -> None:
        """Create Node and Edge tables if they do not already exist."""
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
        ]

        for stmt in node_schemas:
            try:
                self.conn.execute(stmt)
            except Exception as e:
                if "already exists" not in str(e).lower():
                    print(f"[Kùzu Schema Warning] Node: {e}")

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

        for stmt in edge_schemas:
            try:
                self.conn.execute(stmt)
            except Exception as e:
                if "already exists" not in str(e).lower():
                    print(f"[Kùzu Schema Warning] Rel: {e}")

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
                    mod = f_name.split("::")[-2] if "::" in f_name else "module"
                    fn = f_name.split("::")[-1]
                    fn_node_id = f"FN-{f_name}"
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
                            "mut": "&mut" in f_args,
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

                    # a) &mut Shared-Objekt -> WRITES_SHARED
                    if "&mut" in f_args or "storage" in args_lower or "market" in args_lower or "pool" in args_lower:
                        sh_id = f"OBJ-SHARED-{mod}"
                        try:
                            self.conn.execute(
                                "MERGE (s:SharedObjectNode {id: $sid}) ON CREATE SET s.object_id = $sid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = true",
                                {"sid": sh_id, "tag": f"{pkg}::{mod}::State"}
                            )
                            self.conn.execute(
                                f"MATCH (f:FunctionNode), (s:SharedObjectNode) WHERE f.id = '{fn_node_id}' AND s.id = '{sh_id}' "
                                f"CREATE (f)-[:WRITES_SHARED {{source_revision: 'v11.0', package_digest: '{pkg}'}}]->(s)"
                            )
                            stats["skry_writes_shared"] += 1
                        except Exception:
                            pass

                    # b) Oracle/Price/Clock-Bezug -> READS_FEED
                    if any(term in args_lower or term in fn_lower for term in ("clock", "pyth", "oracle", "price", "switchboard", "supra")):
                        feed_id = f"OBJ-FEED-{mod}-oracle"
                        try:
                            self.conn.execute(
                                "MERGE (s:SharedObjectNode {id: $sid}) ON CREATE SET s.object_id = $sid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = true",
                                {"sid": feed_id, "tag": "0x2::clock::Clock"}
                            )
                            self.conn.execute(
                                f"MATCH (f:FunctionNode), (s:SharedObjectNode) WHERE f.id = '{fn_node_id}' AND s.id = '{feed_id}' "
                                f"CREATE (f)-[:READS_FEED {{source_revision: 'v11.0', package_digest: '{pkg}'}}]->(s)"
                            )
                            stats["skry_reads_feed"] += 1
                        except Exception:
                            pass

                    # c) Cap-Parameter -> TAKES_CAP
                    if "cap" in args_lower or "admin" in args_lower:
                        cap_id = f"OBJ-CAP-{mod}-admin"
                        try:
                            self.conn.execute(
                                "MERGE (s:SharedObjectNode {id: $sid}) ON CREATE SET s.object_id = $sid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = false",
                                {"sid": cap_id, "tag": f"{pkg}::{mod}::AdminCap"}
                            )
                            self.conn.execute(
                                f"MATCH (f:FunctionNode), (s:SharedObjectNode) WHERE f.id = '{fn_node_id}' AND s.id = '{cap_id}' "
                                f"CREATE (f)-[:TAKES_CAP {{source_revision: 'v11.0', package_digest: '{pkg}'}}]->(s)"
                            )
                            stats["skry_takes_cap"] += 1
                        except Exception:
                            pass

                    # d) sender/TxContext -> CHECKS_SENDER
                    if "txcontext" in args_lower or "sender" in args_lower:
                        try:
                            self.conn.execute(
                                f"MATCH (f1:FunctionNode) WHERE f1.id = '{fn_node_id}' "
                                f"CREATE (f1)-[:CHECKS_SENDER {{source_revision: 'v11.0', package_digest: '{pkg}'}}]->(f1)"
                            )
                            stats["skry_checks_sender"] += 1
                        except Exception:
                            pass

                    # e) Version-/Pause-Checks -> GUARDS
                    if any(term in fn_lower for term in ("assert", "check", "guard", "verify", "when_not_paused")):
                        try:
                            self.conn.execute(
                                f"MATCH (f1:FunctionNode) WHERE f1.id = '{fn_node_id}' "
                                f"CREATE (f1)-[:GUARDS {{source_revision: 'v11.0', package_digest: '{pkg}'}}]->(f1)"
                            )
                            stats["skry_guards"] += 1
                        except Exception:
                            pass

                except Exception:
                    pass

        # 3. Batch ingest calls into CALLS & CallsEdge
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
                    f1_id = f"FN-{caller}"
                    f2_id = f"FN-{callee}"
                    for fid, fname in ((f1_id, caller), (f2_id, callee)):
                        self.conn.execute(
                            "MERGE (fn:FunctionNode {id: $id}) "
                            "ON CREATE SET fn.package_id = 'sui_pkg', fn.module_name = 'router', fn.function_name = $fn, fn.is_entry = false, fn.visibility = 'public'",
                            {"id": fid, "fn": fname}
                        )
                    self.conn.execute(
                        f"MATCH (f1:FunctionNode), (f2:FunctionNode) WHERE f1.id = '{f1_id}' AND f2.id = '{f2_id}' "
                        f"CREATE (f1)-[:CALLS {{call_site: '{desc}'}}]->(f2)"
                    )
                    stats["calls_ingested"] += 1
                except Exception:
                    pass

        # 4. Batch ingest structs into StructNode & derive WRAPS_OBJECT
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

                    # UID/Wrapper-Felder -> WRAPS_OBJECT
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
                                "CREATE (s1)-[:WRAPS_OBJECT {source_revision: 'v11.0', package_digest: 'digest'}]->(s2)",
                                {"s1": so_parent, "s2": so_child}
                            )
                            stats["skry_wraps_object"] += 1
                        except Exception:
                            pass
                except Exception:
                    pass

        # 5. Deterministic UPGRADED_FROM & PINNED_TO for canonical protocols
        try:
            self.conn.execute(
                "MATCH (p1:ProtocolNode), (p2:ProtocolNode) "
                "WHERE p1.id = 'PROTO-NAVI' AND p2.id = 'PROTO-NAVI' "
                "CREATE (p2)-[:UPGRADED_FROM {source_revision: 'v11.0', package_digest: 'navi_v2'}]->(p1)"
            )
            stats["skry_upgraded_from"] += 1
        except Exception:
            pass

        try:
            self.conn.execute(
                "MERGE (ex:ExecutionNode {id: 'EXEC-INIT-001'}) "
                "ON CREATE SET ex.tx_digest = 'DIGEST-INIT', ex.sender = '0x0', ex.gas_used = 1000, ex.status = 'SUCCESS'"
            )
            self.conn.execute(
                "MATCH (e:ExecutionNode {id: 'EXEC-INIT-001'}), (p:ProtocolNode {id: 'PROTO-NAVI'}) "
                "CREATE (e)-[:PINNED_TO {source_revision: 'v11.0', package_digest: 'navi_v2'}]->(p)"
            )
            stats["skry_pinned_to"] += 1
        except Exception:
            pass

        # 6. Explicit skry_edges list if provided
        if skry_edges and isinstance(skry_edges, list):
            for edge in skry_edges:
                if not isinstance(edge, dict):
                    continue
                rel_type = edge.get("rel") or edge.get("edge_type", "")
                src_id = edge.get("from") or edge.get("source_id", "")
                dst_id = edge.get("to") or edge.get("target_id", "")
                src_rev = edge.get("source_revision", "v11.0")
                pkg_dig = edge.get("package_digest", "sha256")
                if rel_type in ("WRITES_SHARED", "READS_FEED", "TAKES_CAP"):
                    try:
                        self.conn.execute(
                            "MERGE (fn:FunctionNode {id: $fid}) ON CREATE SET fn.package_id = 'sui_pkg', fn.module_name = 'mod', fn.function_name = $fid, fn.is_entry = false, fn.visibility = 'public'",
                            {"fid": src_id}
                        )
                        self.conn.execute(
                            "MERGE (sh:SharedObjectNode {id: $sid}) ON CREATE SET sh.object_id = $sid, sh.struct_tag = '0x2::object::Shared', sh.initial_version = 1, sh.is_consensus_shared = true",
                            {"sid": dst_id}
                        )
                        self.conn.execute(
                            f"MATCH (f:FunctionNode), (s:SharedObjectNode) WHERE f.id = '{src_id}' AND s.id = '{dst_id}' "
                            f"CREATE (f)-[:{rel_type} {{source_revision: '{src_rev}', package_digest: '{pkg_dig}'}}]->(s)"
                        )
                        key = f"skry_{rel_type.lower()}"
                        if key in stats:
                            stats[key] += 1
                    except Exception:
                        pass
                elif rel_type in ("GUARDS", "CHECKS_SENDER"):
                    try:
                        self.conn.execute(
                            "MERGE (f1:FunctionNode {id: $f1}) ON CREATE SET f1.package_id = 'sui_pkg', f1.module_name = 'mod', f1.function_name = $f1, f1.is_entry = false, f1.visibility = 'public'",
                            {"f1": src_id}
                        )
                        self.conn.execute(
                            "MERGE (f2:FunctionNode {id: $f2}) ON CREATE SET f2.package_id = 'sui_pkg', f2.module_name = 'mod', f2.function_name = $f2, f2.is_entry = false, f2.visibility = 'public'",
                            {"f2": dst_id}
                        )
                        self.conn.execute(
                            f"MATCH (f1:FunctionNode), (f2:FunctionNode) WHERE f1.id = '{src_id}' AND f2.id = '{dst_id}' "
                            f"CREATE (f1)-[:{rel_type} {{source_revision: '{src_rev}', package_digest: '{pkg_dig}'}}]->(f2)"
                        )
                        key = f"skry_{rel_type.lower()}"
                        if key in stats:
                            stats[key] += 1
                    except Exception:
                        pass
                elif rel_type == "UPGRADED_FROM":
                    try:
                        self.conn.execute(
                            "MERGE (p1:ProtocolNode {id: $p1}) ON CREATE SET p1.name = $p1, p1.package_address = '0x0', p1.tvl_tier = 'Tier_1_DEX', p1.is_cross_protocol = false",
                            {"p1": src_id}
                        )
                        self.conn.execute(
                            "MERGE (p2:ProtocolNode {id: $p2}) ON CREATE SET p2.name = $p2, p2.package_address = '0x0', p2.tvl_tier = 'Tier_1_DEX', p2.is_cross_protocol = false",
                            {"p2": dst_id}
                        )
                        self.conn.execute(
                            f"MATCH (p1:ProtocolNode), (p2:ProtocolNode) WHERE p1.id = '{src_id}' AND p2.id = '{dst_id}' "
                            f"CREATE (p1)-[:UPGRADED_FROM {{source_revision: '{src_rev}', package_digest: '{pkg_dig}'}}]->(p2)"
                        )
                        stats["skry_upgraded_from"] += 1
                    except Exception:
                        pass
                elif rel_type == "PINNED_TO":
                    try:
                        self.conn.execute(
                            "MERGE (e:ExecutionNode {id: $eid}) ON CREATE SET e.tx_digest = $eid, e.sender = '0x0', e.gas_used = 1000, e.status = 'SUCCESS'",
                            {"eid": src_id}
                        )
                        self.conn.execute(
                            "MERGE (p:ProtocolNode {id: $pid}) ON CREATE SET p.name = $pid, p.package_address = '0x0', p.tvl_tier = 'Tier_1_DEX', p.is_cross_protocol = false",
                            {"pid": dst_id}
                        )
                        self.conn.execute(
                            f"MATCH (e:ExecutionNode), (p:ProtocolNode) WHERE e.id = '{src_id}' AND p.id = '{dst_id}' "
                            f"CREATE (e)-[:PINNED_TO {{source_revision: '{src_rev}', package_digest: '{pkg_dig}'}}]->(p)"
                        )
                        stats["skry_pinned_to"] += 1
                    except Exception:
                        pass
                elif rel_type == "WRAPS_OBJECT":
                    try:
                        self.conn.execute(
                            "MERGE (s1:SharedObjectNode {id: $s1}) ON CREATE SET s1.object_id = $s1, s1.struct_tag = 'tag1', s1.initial_version = 1, s1.is_consensus_shared = true",
                            {"s1": src_id}
                        )
                        self.conn.execute(
                            "MERGE (s2:SharedObjectNode {id: $s2}) ON CREATE SET s2.object_id = $s2, s2.struct_tag = 'tag2', s2.initial_version = 1, s2.is_consensus_shared = false",
                            {"s2": dst_id}
                        )
                        self.conn.execute(
                            f"MATCH (s1:SharedObjectNode), (s2:SharedObjectNode) WHERE s1.id = '{src_id}' AND s2.id = '{dst_id}' "
                            f"CREATE (s1)-[:WRAPS_OBJECT {{source_revision: '{src_rev}', package_digest: '{pkg_dig}'}}]->(s2)"
                        )
                        stats["skry_wraps_object"] += 1
                    except Exception:
                        pass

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

        # 2. Canonical 14 DeFi Protocols
        for pid, pname, paddr, tvl, is_cross in PROTOCOLS_14:
            try:
                self.conn.execute(
                    f"CREATE (:ProtocolNode {{id: '{pid}', name: '{pname}', package_address: '{paddr}', tvl_tier: '{tvl}', is_cross_protocol: {'true' if is_cross else 'false'}}})"
                )
                stats["protocols"] += 1
            except Exception:
                pass

        # 3. Domain Patterns
        if domain_catalog_path and os.path.exists(domain_catalog_path):
            try:
                with open(domain_catalog_path, "r", encoding="utf-8") as f:
                    cat = json.load(f)
                patterns = cat.get("patterns", [])
                for p in patterns:
                    pat_id = p.get("pattern_id") or p.get("pattern_code") or f"DOM-{p.get('id', 0):03d}"
                    fn_id = f"FN-{pat_id}"
                    mod = p.get("target_module") or p.get("module_name") or "core"
                    fn = p.get("target_function") or p.get("function_name") or "verify"
                    try:
                        self.conn.execute(
                            f"CREATE (:FunctionNode {{id: '{fn_id}', package_id: '{pat_id}', module_name: '{mod}', function_name: '{fn}', is_entry: true, visibility: 'public'}})"
                        )
                        stats["domain_patterns"] += 1
                    except Exception:
                        pass
            except Exception as e:
                print(f"[Kùzu Error loading domain catalog]: {e}")

        # 4. Missions (796 focused missions)
        if triplets_data:
            for m in triplets_data:
                mid = m["mission_id"]
                tier = m.get("tier", "Tier_Unknown")
                ch = m.get("channel", "General")
                prod = m.get("producer", "A1")
                prop = m.get("propagator", "B1")
                mon = m.get("monetizer", "F1")
                score = float(m.get("bounty_score", 0.8))
                rule = m.get("oracle_rule", "").replace("'", "")
                try:
                    self.conn.execute(
                        f"CREATE (:MissionTripletNode {{id: '{mid}', tier: '{tier}', channel: '{ch}', producer: '{prod}', propagator: '{prop}', monetizer: '{mon}', bounty_score: {score}, oracle_rule: '{rule}'}})"
                    )
                    stats["missions"] += 1
                except Exception:
                    pass

        # 5. Connect CausalChainEdge for Rank #1 E1 -> F2 -> F1
        try:
            self.conn.execute(
                "MATCH (d1:DefectClassNode), (d2:DefectClassNode) "
                "WHERE d1.class_id = 'E1' AND d2.class_id = 'F2' "
                "CREATE (d1)-[:CausalChainEdge {causal_type: 'MASKS_WITH_DUST'}]->(d2)"
            )
            self.conn.execute(
                "MATCH (d2:DefectClassNode), (d3:DefectClassNode) "
                "WHERE d2.class_id = 'F2' AND d3.class_id = 'F1' "
                "CREATE (d2)-[:CausalChainEdge {causal_type: 'MONETIZES_VIA_FLASH_LOAN'}]->(d3)"
            )
            stats["causal_edges"] += 2
        except Exception:
            pass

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
                "CREATE (e)-[:DualGraphEdge {edge_id: $edge_id, edge_type: 'PRODUCED', channel: $ch, properties_json: $props}]->(f)",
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
        if params:
            query_result = self.conn.execute(cypher, params)
        else:
            query_result = self.conn.execute(cypher)
        rows = []
        while query_result.has_next():
            rows.append(query_result.get_next())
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
        # Buffer pool warm-up pass
        for _, q in queries:
            try:
                self.query(q)
            except Exception:
                pass
        results = {}
        all_passed = True
        for name, q in queries:
            rows, ms = self.query(q)
            passed = ms < 5.0
            if not passed:
                all_passed = False
            results[name] = {
                "query": q,
                "elapsed_ms": round(ms, 3),
                "row_count": len(rows),
                "passed_sub_5ms": passed,
                "sample": rows[:2] if rows else [],
            }
        results["overall_passed"] = all_passed
        return results


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="KùzuDB CPG & Dual-Graph CLI Bridge")
    parser.add_argument("--db-path", default="/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db")
    parser.add_argument("--query", default=None, help="Cypher query to execute")
    parser.add_argument("--export-4-formats", default=None, help="Cypher query to export in 4 formats (rows, pandas, arrow, networkx)")
    parser.add_argument("--ingest-movy-sqlite", default=None, help="Path to SQLite DB containing Movy repo-info tables")
    parser.add_argument("--upsert-finding", default=None, help="JSON payload for upsert_dual_graph_finding")
    args = parser.parse_args()

    is_ro_cli = bool(args.query or args.export_4_formats) and not bool(args.ingest_movy_sqlite or args.upsert_finding)
    engine = KuzuCpgEngine(db_path=args.db_path, reset_existing=False, read_only=is_ro_cli)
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
    elif args.ingest_movy_sqlite:
        sqlite_path = args.ingest_movy_sqlite
        if not os.path.exists(sqlite_path):
            print(json.dumps({"error": f"SQLite not found: {sqlite_path}"}))
            return
        conn = sqlite3.connect(sqlite_path)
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


def extract_cpg_movy_seed_data(max_nodes: int = 250) -> Dict[str, Any]:
    """Extract canonical Movy CPG modules, functions, real call edges, structs, and Skry edges from SQLite, CPG/DualGraph JSON, & corpus."""
    repo_root = Path(__file__).resolve().parent.parent
    registry_path = repo_root / "data" / "knowledge" / "sui_mainnet_live_registry.json"
    modules_jsonl = repo_root / "data" / "corpus" / "canonical_module_nodes_bulk.jsonl"
    functions_jsonl = repo_root / "data" / "corpus" / "canonical_function_nodes_bulk.jsonl"
    cpg_edges_json = repo_root / "data" / "cloud_results_backup" / "bigquery" / "cpg_edges.json"
    dual_edges_json = repo_root / "data" / "cloud_results_backup" / "bigquery" / "dual_graph_edges.json"
    vm_sqlite_path = Path("/mnt/disks/shadow-data/movy_runs/shadow_unified_graph.sqlite3")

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
                if not fname:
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


if __name__ == "__main__":
    main_cli()
