"""LadybugDB 0.24.0 (lbug, MIT) L2 Embedded Multi-Graph & NaviX Vector Engine.

Replaces archived KuzuDB 0.11.3 in the active L2 hot-path while keeping all
existing ``kuzu_*`` archives untouched on disk (F-28).

Key capabilities:
- Full 4-Maps schema (Program, State, Economic, Causal) + Dual-Graph separation
  (ProtocolGraph vs ExecutionGraph).
- All 8 canonical Datalog CPG edges (A[target, source]-oriented):
  WRITES_SHARED, READS_FEED, GUARDS, UPGRADED_FROM, PINNED_TO, TAKES_CAP,
  CHECKS_SENDER, WRAPS_OBJECT (+ CALLS_CPG, TAINT_REACHES,
  PRODUCER_TO_PROPAGATOR, PROPAGATOR_TO_MONETIZER, TESTS_PROPERTY).
- Tritemporal 3-times contract (imported_at, describes_code_at,
  modeled_effect_lag), content_digest != run_id, and half-open validity
  intervals [first_affected, first_fixed) with automatic STALE marking.
- Native NaviX disk-backed HNSW vector index support (FLOAT[64] + FLOAT[1536])
  with honest cosine fallback when offline without the vector extension.
- Atomic Zero-JSON Apache Arrow IPC v2 publisher (private 0o700 .locks/,
  Write-Temp + fsync + os.replace()) compatible with rust_controller/kuzu_cache.rs.
- Hard pybind11 collision guard refusing to load ladybug when kuzu is already
  imported in the same Python process.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import pathlib
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

LADYBUG_VECTOR_DIM_CPG = 64
LADYBUG_VECTOR_DIM_SEMANTIC = 1536
CANONICAL_DATALOG_EDGES: tuple[str, ...] = (
    "WRITES_SHARED",
    "READS_FEED",
    "GUARDS",
    "UPGRADED_FROM",
    "PINNED_TO",
    "TAKES_CAP",
    "CHECKS_SENDER",
    "WRAPS_OBJECT",
)
EXTENDED_FLOW_EDGES: tuple[str, ...] = (
    "CALLS_CPG",
    "TAINT_REACHES",
    "PRODUCER_TO_PROPAGATOR",
    "PROPAGATOR_TO_MONETIZER",
    "TESTS_PROPERTY",
)
ALL_CPG_EDGE_TYPES: tuple[str, ...] = CANONICAL_DATALOG_EDGES + EXTENDED_FLOW_EDGES

# PKG-145: AST/CFG/CPG parity tables and edges added next to the 4-Maps + 8+5 edges.
AST_CFG_CPG_NODE_TABLES: tuple[str, ...] = ("AstNode", "CfgBlock", "TaintFlow")
AST_CFG_CPG_EDGE_TYPES: tuple[str, ...] = (
    "AST_CHILD",
    "CFG_NEXT",
    "DATA_DEP",
    "CPG_CALLS",
    "CPG_ACQUIRES",
    "TAINT_SOURCE_OF",
    "TAINT_SINKS_INTO",
)
ALL_NODE_TABLES: tuple[str, ...] = (
    "ProgramNode",
    "StateObjectNode",
    "EconomicNode",
    "CpgNode",
    "SecurityProperty",
    "ExecutionRunNode",
    "DefectClass30",
) + AST_CFG_CPG_NODE_TABLES
ALL_REL_TABLES: tuple[str, ...] = ALL_CPG_EDGE_TYPES + AST_CFG_CPG_EDGE_TYPES


def import_ladybug_module() -> tuple[Any, str]:
    """Import LadybugDB preferring ``ladybug`` (0.24.0) before legacy ``real_ladybug``.

    Fails fast if ``kuzu`` is already loaded in this process to prevent the
    pybind11 C++ global ``Database`` symbol collision / segfault.
    """
    if "kuzu" in sys.modules:
        raise RuntimeError(
            "Refusing to import ladybug in the same Python process as kuzu "
            "(pybind11 C++ Database symbol collision). Use isolated subprocesses."
        )
    for mod_name in ("ladybug", "real_ladybug"):
        try:
            mod = __import__(mod_name)
            return mod, mod_name
        except ImportError:
            continue
    raise ImportError("Neither 'ladybug' (0.24.0+) nor 'real_ladybug' is installed.")


def _normalize_vec(vec: Optional[Sequence[float]], dim: int) -> List[float]:
    if not vec:
        return [0.0] * dim
    out = [float(x) if math.isfinite(float(x)) else 0.0 for x in list(vec)[:dim]]
    if len(out) < dim:
        out.extend([0.0] * (dim - len(out)))
    return out


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return dot / (na * nb)


def _private_lock_dir(ipc_root: Path) -> Path:
    lock_dir = ipc_root / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    try:
        lock_dir.chmod(0o700)
    except OSError:
        pass
    return lock_dir


def _atomic_write_bytes(target: Path, data: bytes, *, lock_dir: Optional[Path] = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if lock_dir is not None:
        lock_dir.mkdir(parents=True, exist_ok=True)
        try:
            lock_dir.chmod(0o700)
        except OSError:
            pass
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(str(tmp_path), str(target))
        try:
            target.chmod(0o644)
        except OSError:
            pass
    except BaseException:
        with contextlib.suppress(OSError):
            tmp_path.unlink()
        raise


def _arrow_rows_to_ipc_bytes(rows: List[Dict[str, str]]) -> bytes:
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    schema = pa.schema(
        [
            ("target", pa.string()),
            ("module", pa.string()),
            ("protocol", pa.string()),
            ("defect_class", pa.string()),
            ("w_predicate", pa.string()),
            ("pattern_id", pa.string()),
            ("category", pa.string()),
            ("title", pa.string()),
            ("relation_hint", pa.string()),
        ]
    )
    tbl = pa.Table.from_pylist(rows, schema=schema)
    sink = pa.BufferOutputStream()
    with pa_ipc.new_stream(sink, schema) as writer:
        writer.write_table(tbl)
    return sink.getvalue().to_pybytes()


class LadybugGraphEngine:
    """Embedded LadybugDB 0.24.0 L2 graph engine with 4-Maps, Dual-Graph, Tritemporal & NaviX."""

    def __init__(
        self,
        db_path: Path | str,
        *,
        buffer_pool_mb: int = 256,
        max_num_threads: int = 4,
        read_only: bool = False,
        ensure_schema: bool = True,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lb_mod, self.backend_module_name = import_ladybug_module()
        self.backend_version = str(getattr(self.lb_mod, "__version__", "unknown"))
        self.read_only = bool(read_only)
        self._vector_ext_loaded = False
        self._vector_index_status: Dict[str, str] = {}

        kwargs: Dict[str, Any] = {
            "buffer_pool_size": int(buffer_pool_mb) * 1024 * 1024,
            "max_num_threads": max(1, int(max_num_threads)),
        }
        if self.read_only:
            kwargs["read_only"] = True
        try:
            self.db = self.lb_mod.Database(str(self.db_path), **kwargs)
        except TypeError:
            self.db = self.lb_mod.Database(str(self.db_path))
        self.conn = self.lb_mod.Connection(self.db)

        if ensure_schema and not self.read_only:
            self.ensure_v27_schema()

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self.conn.close()
        with contextlib.suppress(Exception):
            self.db.close()

    def __enter__(self) -> "LadybugGraphEngine":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _exec(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[List[Any]]:
        res = self.conn.execute(query, parameters=params) if params else self.conn.execute(query)
        rows: List[List[Any]] = []
        try:
            while res.has_next():
                rows.append(list(res.get_next()))
        finally:
            with contextlib.suppress(Exception):
                res.close()
        return rows

    def ensure_v27_schema(self) -> None:
        """Idempotently create the full v27.0 4-Maps, Dual-Graph & 8+5 edge schema."""
        node_ddls = (
            """CREATE NODE TABLE IF NOT EXISTS ProgramNode(
                node_id STRING, kind STRING, package_key STRING, move_package_digest STRING,
                module_id STRING, function_name STRING, abilities_json STRING,
                imported_at STRING, describes_code_at STRING, modeled_effect_lag INT64,
                first_affected INT64, first_fixed INT64, content_digest STRING, is_stale BOOL,
                PRIMARY KEY(node_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS StateObjectNode(
                object_id STRING, object_kind STRING, owner_kind STRING,
                protocol STRING, version INT64, is_shared BOOL, imported_at STRING,
                PRIMARY KEY(object_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS EconomicNode(
                econ_id STRING, econ_kind STRING, protocol STRING, oracle_family STRING,
                tvl_usd DOUBLE, sink_distance INT64, imported_at STRING,
                PRIMARY KEY(econ_id)
            )""",
            f"""CREATE NODE TABLE IF NOT EXISTS CpgNode(
                cpg_id STRING, protocol STRING, module_id STRING, function_name STRING,
                defect_tags STRING, cpg_vec_64 FLOAT[{LADYBUG_VECTOR_DIM_CPG}],
                content_digest STRING, first_affected INT64, first_fixed INT64, is_stale BOOL,
                node_id STRING, protocol_name STRING, node_type STRING, is_entry BOOL,
                PRIMARY KEY(cpg_id)
            )""",
            f"""CREATE NODE TABLE IF NOT EXISTS SecurityProperty(
                prop_id STRING, class_id STRING, protocol STRING,
                semantic_vec_1536 FLOAT[{LADYBUG_VECTOR_DIM_SEMANTIC}], content_digest STRING,
                PRIMARY KEY(prop_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS ExecutionRunNode(
                run_id STRING, tool_name STRING, evidence_grade STRING,
                verdict STRING, target_digest STRING, executed_at STRING,
                PRIMARY KEY(run_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS DefectClass30(
                class_id STRING, primary_channel STRING, causal_role STRING,
                PRIMARY KEY(class_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS AstNode(
                node_id STRING, cpg_node_id STRING, module_id STRING, function_name STRING,
                ast_kind STRING, code_text STRING, line_number INT64, content_digest STRING,
                PRIMARY KEY(node_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS CfgBlock(
                block_id STRING, cpg_node_id STRING, module_id STRING, function_name STRING,
                block_kind STRING, condition_expr STRING, block_index INT64, content_digest STRING,
                PRIMARY KEY(block_id)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS TaintFlow(
                flow_id STRING, defect_class STRING, severity STRING, source STRING,
                sink STRING, taint_kind STRING, content_digest STRING,
                PRIMARY KEY(flow_id)
            )""",
        )
        for ddl in node_ddls:
            self._exec(ddl)

        # PKG-145: migrate pre-existing temp DBs in place (no reset) so the
        # CpgNode compatibility columns exist before any upsert relies on them.
        self._migrate_cpg_node_compat_columns()

        rel_ddls = (
            "CREATE REL TABLE IF NOT EXISTS WRITES_SHARED(FROM ProgramNode TO StateObjectNode, source_rev STRING, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS READS_FEED(FROM ProgramNode TO EconomicNode, oracle_family STRING, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS GUARDS(FROM ProgramNode TO ProgramNode, guard_kind STRING, content_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS UPGRADED_FROM(FROM ProgramNode TO ProgramNode, old_digest STRING, new_digest STRING, upgraded_at STRING)",
            "CREATE REL TABLE IF NOT EXISTS PINNED_TO(FROM ProgramNode TO StateObjectNode, checkpoint INT64)",
            "CREATE REL TABLE IF NOT EXISTS TAKES_CAP(FROM ProgramNode TO StateObjectNode, cap_type STRING)",
            "CREATE REL TABLE IF NOT EXISTS CHECKS_SENDER(FROM ProgramNode TO ProgramNode, acl_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS WRAPS_OBJECT(FROM StateObjectNode TO StateObjectNode, field_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS CALLS_CPG(FROM CpgNode TO CpgNode, call_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS TAINT_REACHES(FROM CpgNode TO CpgNode, sink_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS PRODUCER_TO_PROPAGATOR(FROM EconomicNode TO EconomicNode, weight DOUBLE)",
            "CREATE REL TABLE IF NOT EXISTS PROPAGATOR_TO_MONETIZER(FROM EconomicNode TO EconomicNode, weight DOUBLE)",
            "CREATE REL TABLE IF NOT EXISTS TESTS_PROPERTY(FROM ExecutionRunNode TO SecurityProperty, outcome STRING, is_stale BOOL)",
            "CREATE REL TABLE IF NOT EXISTS AST_CHILD(FROM AstNode TO AstNode, child_role STRING, child_index INT64)",
            "CREATE REL TABLE IF NOT EXISTS CFG_NEXT(FROM CfgBlock TO CfgBlock, branch_kind STRING, guard_expr STRING)",
            "CREATE REL TABLE IF NOT EXISTS DATA_DEP(FROM AstNode TO AstNode, var_name STRING, dep_kind STRING)",
            "CREATE REL TABLE IF NOT EXISTS CPG_CALLS(FROM CpgNode TO CpgNode, variable_name STRING)",
            "CREATE REL TABLE IF NOT EXISTS CPG_ACQUIRES(FROM CpgNode TO CpgNode)",
            "CREATE REL TABLE IF NOT EXISTS TAINT_SOURCE_OF(FROM CpgNode TO TaintFlow)",
            "CREATE REL TABLE IF NOT EXISTS TAINT_SINKS_INTO(FROM TaintFlow TO CpgNode)",
        )
        for ddl in rel_ddls:
            self._exec(ddl)

    def _table_columns(self, table: str) -> set[str]:
        """Return the lower-cased column names of ``table`` (empty when unknown)."""
        columns: set[str] = set()
        try:
            rows = self._exec(f"CALL TABLE_INFO('{table}') RETURN *")
        except Exception:
            return columns
        for row in rows:
            if len(row) >= 2 and row[1] is not None:
                columns.add(str(row[1]).lower())
        return columns

    def _migrate_cpg_node_compat_columns(self) -> None:
        """Add the PKG-145 CpgNode compatibility columns to existing temp DBs.

        ``CREATE NODE TABLE IF NOT EXISTS`` never widens a pre-existing table, so
        a temp DB created before PKG-145 would silently lack ``node_id``,
        ``protocol_name``, ``node_type`` and ``is_entry``.  This performs an
        in-place ``ALTER TABLE ... ADD`` and backfills the mirrors so no reset is
        ever required (idempotent, read-only safe).
        """
        if self.read_only:
            return
        columns = self._table_columns("CpgNode")
        if not columns:
            return
        for name, col_type in (
            ("node_id", "STRING"),
            ("protocol_name", "STRING"),
            ("node_type", "STRING"),
            ("is_entry", "BOOL"),
        ):
            if name.lower() in columns:
                continue
            try:
                self._exec(f"ALTER TABLE CpgNode ADD {name} {col_type}")
            except Exception:
                continue
        with contextlib.suppress(Exception):
            self._exec(
                "MATCH (c:CpgNode) WHERE c.node_id IS NULL OR c.node_id = '' "
                "SET c.node_id = c.cpg_id"
            )
        with contextlib.suppress(Exception):
            self._exec(
                "MATCH (c:CpgNode) WHERE c.protocol_name IS NULL OR c.protocol_name = '' "
                "SET c.protocol_name = c.protocol"
            )

    def upsert_program_node(self, node: Dict[str, Any]) -> None:
        self._exec(
            """MERGE (n:ProgramNode {node_id: $node_id})
               ON CREATE SET n.kind = $kind, n.package_key = $package_key,
                   n.move_package_digest = $move_package_digest,
                   n.module_id = $module_id, n.function_name = $function_name,
                   n.abilities_json = $abilities_json,
                   n.imported_at = $imported_at, n.describes_code_at = $describes_code_at,
                   n.modeled_effect_lag = $modeled_effect_lag,
                   n.first_affected = $first_affected, n.first_fixed = $first_fixed,
                   n.content_digest = $content_digest, n.is_stale = $is_stale
               ON MATCH SET n.package_key = $package_key,
                   n.move_package_digest = $move_package_digest,
                   n.module_id = $module_id, n.function_name = $function_name,
                   n.content_digest = $content_digest""",
            {
                "node_id": str(node["node_id"]),
                "kind": str(node.get("kind", "function")),
                "package_key": str(node.get("package_key", "")),
                "move_package_digest": str(node.get("move_package_digest", "")),
                "module_id": str(node.get("module_id", "")),
                "function_name": str(node.get("function_name", "")),
                "abilities_json": json.dumps(node.get("abilities", []), sort_keys=True),
                "imported_at": str(node.get("imported_at", "")),
                "describes_code_at": str(node.get("describes_code_at", "")),
                "modeled_effect_lag": int(node.get("modeled_effect_lag", 0)),
                "first_affected": int(node.get("first_affected", 0)),
                "first_fixed": int(node.get("first_fixed", -1)),
                "content_digest": str(node.get("content_digest", "")),
                "is_stale": bool(node.get("is_stale", False)),
            },
        )

    def upsert_state_object_node(self, obj: Dict[str, Any]) -> None:
        self._exec(
            """MERGE (o:StateObjectNode {object_id: $object_id})
               ON CREATE SET o.object_kind = $object_kind, o.owner_kind = $owner_kind,
                   o.protocol = $protocol, o.version = $version,
                   o.is_shared = $is_shared, o.imported_at = $imported_at
               ON MATCH SET o.protocol = $protocol""",
            {
                "object_id": str(obj["object_id"]),
                "object_kind": str(obj.get("object_kind", "SharedObject")),
                "owner_kind": str(obj.get("owner_kind", "shared")),
                "protocol": str(obj.get("protocol", "")),
                "version": int(obj.get("version", 0)),
                "is_shared": bool(obj.get("is_shared", True)),
                "imported_at": str(obj.get("imported_at", "")),
            },
        )

    def upsert_economic_node(self, econ: Dict[str, Any]) -> None:
        self._exec(
            """MERGE (e:EconomicNode {econ_id: $econ_id})
               ON CREATE SET e.econ_kind = $econ_kind, e.protocol = $protocol,
                   e.oracle_family = $oracle_family, e.tvl_usd = $tvl_usd,
                   e.sink_distance = $sink_distance, e.imported_at = $imported_at
               ON MATCH SET e.protocol = $protocol, e.oracle_family = $oracle_family""",
            {
                "econ_id": str(econ["econ_id"]),
                "econ_kind": str(econ.get("econ_kind", "LiquidityPool")),
                "protocol": str(econ.get("protocol", "")),
                "oracle_family": str(econ.get("oracle_family", "")),
                "tvl_usd": float(econ.get("tvl_usd", 0.0)),
                "sink_distance": int(econ.get("sink_distance", -1)),
                "imported_at": str(econ.get("imported_at", "")),
            },
        )

    def upsert_cpg_node(self, node: Dict[str, Any]) -> None:
        """Idempotently upsert a CpgNode, keeping the PKG-145 compat mirrors in sync.

        ``cpg_id`` remains the PRIMARY KEY and every legacy field is preserved.
        The Rust-parity columns are kept aligned: ``cpg_id == node_id`` and
        ``protocol == protocol_name`` so the canonical Kùzu dict form
        (``node_id``/``protocol_name``/``node_type``/``is_entry``) and the legacy
        Movy form (``cpg_id``/``protocol``) both land in the same row.
        """
        vec64 = _normalize_vec(node.get("cpg_vec_64"), LADYBUG_VECTOR_DIM_CPG)
        resolved_id = str(node.get("node_id") or node.get("cpg_id") or "")
        resolved_protocol = str(node.get("protocol_name") or node.get("protocol") or "")
        self._exec(
            """MERGE (c:CpgNode {cpg_id: $cpg_id})
               ON CREATE SET c.protocol = $protocol, c.module_id = $module_id,
                   c.function_name = $function_name, c.defect_tags = $defect_tags,
                   c.cpg_vec_64 = $cpg_vec_64, c.content_digest = $content_digest,
                   c.first_affected = $first_affected, c.first_fixed = $first_fixed,
                   c.is_stale = $is_stale, c.node_id = $node_id,
                   c.protocol_name = $protocol_name, c.node_type = $node_type,
                   c.is_entry = $is_entry
               ON MATCH SET c.protocol = $protocol, c.module_id = $module_id,
                   c.function_name = $function_name, c.content_digest = $content_digest,
                   c.node_id = $node_id, c.protocol_name = $protocol_name,
                   c.node_type = $node_type, c.is_entry = $is_entry""",
            {
                "cpg_id": resolved_id,
                "protocol": resolved_protocol,
                "module_id": str(node.get("module_id", "")),
                "function_name": str(node.get("function_name", "")),
                "defect_tags": str(node.get("defect_tags", "")),
                "cpg_vec_64": vec64,
                "content_digest": str(node.get("content_digest", "")),
                "first_affected": int(node.get("first_affected", 0)),
                "first_fixed": int(node.get("first_fixed", -1)),
                "is_stale": bool(node.get("is_stale", False)),
                "node_id": resolved_id,
                "protocol_name": resolved_protocol,
                "node_type": str(node.get("node_type", "")),
                "is_entry": bool(node.get("is_entry", False)),
            },
        )

    def upsert_ast_node(self, node: Dict[str, Any]) -> None:
        node_id = str(node.get("node_id") or node.get("id") or "").strip()
        if not node_id:
            return
        params = {
            "node_id": node_id,
            "cpg_node_id": str(node.get("cpg_node_id", "")),
            "module_id": str(node.get("module_id", "")),
            "function_name": str(node.get("function_name", "")),
            "ast_kind": str(node.get("ast_kind", "")),
            "code_text": str(node.get("code_text", "")),
            "line_number": int(node.get("line_number", 0)),
            "content_digest": str(node.get("content_digest", "")),
        }
        query = """MERGE (a:AstNode {node_id: $node_id})
               ON CREATE SET a.cpg_node_id = $cpg_node_id, a.module_id = $module_id,
                   a.function_name = $function_name, a.ast_kind = $ast_kind,
                   a.code_text = $code_text, a.line_number = $line_number,
                   a.content_digest = $content_digest"""
        assignments = [
            f"a.{field} = ${field}"
            for field in (
                "cpg_node_id", "module_id", "function_name", "ast_kind",
                "code_text", "line_number", "content_digest",
            )
            if field in node
        ]
        if assignments:
            query += " ON MATCH SET " + ", ".join(assignments)
        self._exec(query, params)

    def upsert_cfg_block(self, block: Dict[str, Any]) -> None:
        block_id = str(block.get("block_id") or block.get("id") or "").strip()
        if not block_id:
            return
        params = {
            "block_id": block_id,
            "cpg_node_id": str(block.get("cpg_node_id", "")),
            "module_id": str(block.get("module_id", "")),
            "function_name": str(block.get("function_name", "")),
            "block_kind": str(block.get("block_kind", "")),
            "condition_expr": str(block.get("condition_expr", "")),
            "block_index": int(block.get("block_index", 0)),
            "content_digest": str(block.get("content_digest", "")),
        }
        query = """MERGE (b:CfgBlock {block_id: $block_id})
               ON CREATE SET b.cpg_node_id = $cpg_node_id, b.module_id = $module_id,
                   b.function_name = $function_name, b.block_kind = $block_kind,
                   b.condition_expr = $condition_expr, b.block_index = $block_index,
                   b.content_digest = $content_digest"""
        assignments = [
            f"b.{field} = ${field}"
            for field in (
                "cpg_node_id", "module_id", "function_name", "block_kind",
                "condition_expr", "block_index", "content_digest",
            )
            if field in block
        ]
        if assignments:
            query += " ON MATCH SET " + ", ".join(assignments)
        self._exec(query, params)

    def upsert_taint_flow(self, flow: Dict[str, Any]) -> None:
        flow_id = str(flow.get("flow_id") or flow.get("id") or "").strip()
        if not flow_id:
            return
        params = {
            "flow_id": flow_id,
            "defect_class": str(flow.get("defect_class", "")),
            "severity": str(flow.get("severity", "")),
            "source": str(flow.get("source", "")),
            "sink": str(flow.get("sink", "")),
            "taint_kind": str(flow.get("taint_kind", "")),
            "content_digest": str(flow.get("content_digest", "")),
        }
        query = """MERGE (t:TaintFlow {flow_id: $flow_id})
               ON CREATE SET t.defect_class = $defect_class, t.severity = $severity,
                   t.source = $source, t.sink = $sink, t.taint_kind = $taint_kind,
                   t.content_digest = $content_digest"""
        assignments = [
            f"t.{field} = ${field}"
            for field in (
                "defect_class", "severity", "source", "sink",
                "taint_kind", "content_digest",
            )
            if field in flow
        ]
        if assignments:
            query += " ON MATCH SET " + ", ".join(assignments)
        self._exec(query, params)

    def link_writes_shared(self, program_id: str, object_id: str, source_rev: str = "", content_digest: str = "") -> None:
        self._exec(
            """MATCH (p:ProgramNode {node_id: $pid}), (o:StateObjectNode {object_id: $oid})
               MERGE (p)-[r:WRITES_SHARED]->(o)
               SET r.source_rev = $srev, r.content_digest = $dig""",
            {"pid": program_id, "oid": object_id, "srev": source_rev, "dig": content_digest},
        )

    def link_reads_feed(self, program_id: str, econ_id: str, oracle_family: str = "", content_digest: str = "") -> None:
        self._exec(
            """MATCH (p:ProgramNode {node_id: $pid}), (e:EconomicNode {econ_id: $eid})
               MERGE (p)-[r:READS_FEED]->(e)
               SET r.oracle_family = $ofam, r.content_digest = $dig""",
            {"pid": program_id, "eid": econ_id, "ofam": oracle_family, "dig": content_digest},
        )

    def link_econ_flow(self, rel_type: str, src_econ_id: str, dst_econ_id: str, weight: float = 1.0) -> None:
        if rel_type not in ("PRODUCER_TO_PROPAGATOR", "PROPAGATOR_TO_MONETIZER"):
            raise ValueError(f"Unsupported econ flow rel_type: {rel_type}")
        self._exec(
            f"""MATCH (a:EconomicNode {{econ_id: $src}}), (b:EconomicNode {{econ_id: $dst}})
                MERGE (a)-[r:{rel_type}]->(b)
                SET r.weight = $w""",
            {"src": src_econ_id, "dst": dst_econ_id, "w": float(weight)},
        )

    def query_active_nodes_for_version(self, package_key: str, version: int) -> List[Dict[str, Any]]:
        """Half-open interval filter: first_affected <= version < first_fixed (or open-ended -1)."""
        rows = self._exec(
            """MATCH (n:ProgramNode)
               WHERE n.package_key = $pkg
                 AND n.first_affected <= $ver
                 AND (n.first_fixed < 0 OR $ver < n.first_fixed)
               RETURN n.node_id, n.module_id, n.function_name, n.first_affected, n.first_fixed, n.is_stale, n.content_digest""",
            {"pkg": str(package_key), "ver": int(version)},
        )
        return [
            {
                "node_id": r[0],
                "module_id": r[1],
                "function_name": r[2],
                "first_affected": r[3],
                "first_fixed": r[4],
                "is_stale": bool(r[5]),
                "content_digest": r[6],
            }
            for r in rows
        ]

    def mark_stale_on_upgrade(self, old_digest: str, new_digest: str, upgraded_at: str = "") -> int:
        """Create UPGRADED_FROM lineage between versions and mark prior proofs STALE."""
        ts = upgraded_at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._exec(
            """MATCH (old_n:ProgramNode), (new_n:ProgramNode)
               WHERE old_n.move_package_digest = $old_d
                 AND new_n.move_package_digest = $new_d
                 AND old_n.node_id <> new_n.node_id
                 AND old_n.module_id = new_n.module_id
                 AND old_n.function_name = new_n.function_name
               MERGE (new_n)-[r:UPGRADED_FROM]->(old_n)
               SET r.old_digest = $old_d, r.new_digest = $new_d, r.upgraded_at = $ts""",
            {"old_d": old_digest, "new_d": new_digest, "ts": ts},
        )
        self._exec(
            "MATCH (n:ProgramNode) WHERE n.move_package_digest = $old_d SET n.is_stale = true",
            {"old_d": old_digest},
        )
        self._exec(
            "MATCH (c:CpgNode) WHERE c.content_digest = $old_d SET c.is_stale = true",
            {"old_d": old_digest},
        )
        self._exec(
            "MATCH (:ExecutionRunNode {target_digest: $old_d})-[t:TESTS_PROPERTY]->(:SecurityProperty) SET t.is_stale = true",
            {"old_d": old_digest},
        )
        cnt_rows = self._exec(
            "MATCH (n:ProgramNode) WHERE n.move_package_digest = $old_d AND n.is_stale = true RETURN count(n)",
            {"old_d": old_digest},
        )
        return int(cnt_rows[0][0]) if cnt_rows else 0

    def ensure_vector_indexes(self) -> Dict[str, str]:
        """Attempt to install/load NaviX vector extension and create HNSW indexes."""
        if self.read_only:
            return {"status": "SKIPPED_READ_ONLY"}
        try:
            self._exec("INSTALL vector;")
            self._exec("LOAD vector;")
            self._vector_ext_loaded = True
        except Exception as exc:
            self._vector_ext_loaded = False
            msg = f"VECTOR_EXTENSION_UNAVAILABLE:{type(exc).__name__}:{str(exc)[:160]}"
            self._vector_index_status = {"status": msg}
            return dict(self._vector_index_status)

        statuses: Dict[str, str] = {"status": "VECTOR_EXTENSION_LOADED"}
        for table, idx_name, col in (
            ("CpgNode", "idx_cpg_vec64", "cpg_vec_64"),
            ("SecurityProperty", "idx_secprop_vec1536", "semantic_vec_1536"),
        ):
            try:
                self._exec(
                    f"CALL CREATE_VECTOR_INDEX('{table}', '{idx_name}', '{col}', metric := 'cosine');"
                )
                statuses[idx_name] = "CREATED"
            except Exception as exc:
                err_txt = str(exc)
                if "already exists" in err_txt.lower():
                    statuses[idx_name] = "ALREADY_EXISTS"
                else:
                    try:
                        self._exec(
                            f"CALL CREATE_VECTOR_INDEX('{table}', '{idx_name}', ['{col}'], metric := 'cosine');"
                        )
                        statuses[idx_name] = "CREATED"
                    except Exception as exc2:
                        statuses[idx_name] = f"ERROR:{type(exc2).__name__}:{str(exc2)[:120]}"
        self._vector_index_status = statuses
        return dict(statuses)

    def query_similar_cpg_nodes(
        self,
        query_vec_64: Sequence[float],
        *,
        top_k: int = 10,
        protocol_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Hybrid vector similarity search via NaviX HNSW or honest exact-cosine fallback."""
        qvec = _normalize_vec(query_vec_64, LADYBUG_VECTOR_DIM_CPG)
        if self._vector_ext_loaded:
            try:
                rows = self._exec(
                    """CALL QUERY_VECTOR_INDEX('CpgNode', 'idx_cpg_vec64', $qvec, $k)
                       RETURN node.cpg_id, node.protocol, node.module_id, node.function_name, distance
                       ORDER BY distance ASC""",
                    {"qvec": qvec, "k": max(1, int(top_k))},
                )
                hits = []
                for r in rows:
                    if protocol_filter and str(r[1]).lower() != protocol_filter.lower():
                        continue
                    hits.append(
                        {
                            "cpg_id": r[0],
                            "protocol": r[1],
                            "module_id": r[2],
                            "function_name": r[3],
                            "score": round(1.0 - float(r[4]), 6),
                        }
                    )
                return {"vector_backend": "navix_hnsw", "results": hits[:top_k]}
            except Exception:
                pass

        # Honest exact cosine fallback over persisted FLOAT[64] vectors
        if protocol_filter:
            rows = self._exec(
                """MATCH (c:CpgNode) WHERE lower(c.protocol) = lower($prot)
                   RETURN c.cpg_id, c.protocol, c.module_id, c.function_name, c.cpg_vec_64""",
                {"prot": protocol_filter},
            )
        else:
            rows = self._exec(
                "MATCH (c:CpgNode) RETURN c.cpg_id, c.protocol, c.module_id, c.function_name, c.cpg_vec_64"
            )
        scored = []
        for r in rows:
            sim = _cosine_similarity(qvec, list(r[4] or []))
            scored.append(
                {
                    "cpg_id": r[0],
                    "protocol": r[1],
                    "module_id": r[2],
                    "function_name": r[3],
                    "score": round(sim, 6),
                }
            )
        scored.sort(key=lambda item: item["score"], reverse=True)
        return {"vector_backend": "exact_cosine_fallback", "results": scored[:top_k]}

    def query_wcoj_oracle_shared_cycles(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Multi-hop WCOJ query uniting oracle feeds, shared-object writes & economic flows."""
        rows = self._exec(
            """MATCH (feed:EconomicNode)<-[:READS_FEED]-(p:ProgramNode)-[:WRITES_SHARED]->(obj:StateObjectNode)
               RETURN p.node_id, p.module_id, p.function_name, feed.econ_id, feed.oracle_family, obj.object_id, obj.protocol
               LIMIT $lim""",
            {"lim": max(1, int(limit))},
        )
        out = [
            {
                "kind": "oracle_to_shared_write",
                "node_id": r[0],
                "module_id": r[1],
                "function_name": r[2],
                "oracle_id": r[3],
                "oracle_family": r[4],
                "object_id": r[5],
                "protocol": r[6],
            }
            for r in rows
        ]
        chain_rows = self._exec(
            """MATCH (prod:EconomicNode)-[:PRODUCER_TO_PROPAGATOR]->(prop:EconomicNode)-[:PROPAGATOR_TO_MONETIZER]->(mon:EconomicNode)
               RETURN prod.econ_id, prop.econ_id, mon.econ_id, mon.protocol
               LIMIT $lim""",
            {"lim": max(1, int(limit))},
        )
        for r in chain_rows:
            out.append(
                {
                    "kind": "producer_propagator_monetizer_chain",
                    "producer": r[0],
                    "propagator": r[1],
                    "monetizer": r[2],
                    "protocol": r[3],
                }
            )
        return out

    def ingest_movy_repo_graph(
        self,
        contracts: Optional[Any] = None,
        functions: Optional[Any] = None,
        calls: Optional[Any] = None,
        structs: Optional[Any] = None,
        skry_edges: Optional[Any] = None,
        source_generation: str = "",
        cpg_nodes: Optional[Any] = None,
        ast_nodes: Optional[Any] = None,
        cfg_blocks: Optional[Any] = None,
        taint_flows: Optional[Any] = None,
        ast_child_edges: Optional[Any] = None,
        cfg_next_edges: Optional[Any] = None,
        data_dep_edges: Optional[Any] = None,
        calls_cpg_edges: Optional[Any] = None,
        acquires_edges: Optional[Any] = None,
        taint_reaches_edges: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Ingest the orchestrator's validated Movy projection into LadybugDB.

        Function names are already package-bound by the orchestrator.  This method
        deliberately preserves those names instead of rebuilding them from local
        numeric IDs.  CALLS_CPG endpoints are never created as a side effect: a
        call is linked only when both CPG nodes already exist.

        The trailing ``cpg_nodes``/``ast_nodes``/``cfg_blocks``/``taint_flows`` and
        edge parameters are optional and backward compatible.  They accept the
        canonical Kùzu ``_extract_ast_cfg_cpg_bundle`` dict forms (id-keyed
        mappings or lists of dicts) without importing kùzu.  No edge is created
        with a detached endpoint: a missing endpoint is counted, never invented.
        The whole ingestion stays idempotent and ``source_generation``/
        ``content_digest`` bound.
        """
        digest = str(source_generation or "")
        stats: Dict[str, Any] = {
            "contracts_ingested": 0,
            "functions_ingested": 0,
            "calls_ingested": 0,
            "calls_skipped_missing_endpoint": 0,
            "structs_ingested": 0,
            "skry_writes_shared": 0,
            "skry_reads_feed": 0,
            "skry_takes_cap": 0,
            "skry_checks_sender": 0,
            "skry_guards": 0,
            "skry_wraps_object": 0,
            "skry_upgraded_from": 0,
            "skry_pinned_to": 0,
            "skry_edges_skipped_missing_endpoint": 0,
            "skry_edges_skipped_unsupported": 0,
            "cpg_nodes_ingested": 0,
            "ast_nodes_ingested": 0,
            "cfg_blocks_ingested": 0,
            "taint_flows_ingested": 0,
            "ast_child_edges_ingested": 0,
            "cfg_next_edges_ingested": 0,
            "data_dep_edges_ingested": 0,
            "cpg_calls_edges_ingested": 0,
            "cpg_acquires_edges_ingested": 0,
            "taint_reaches_edges_ingested": 0,
            "ast_child_edges_skipped_missing_endpoint": 0,
            "cfg_next_edges_skipped_missing_endpoint": 0,
            "data_dep_edges_skipped_missing_endpoint": 0,
            "cpg_calls_edges_skipped_missing_endpoint": 0,
            "cpg_acquires_edges_skipped_missing_endpoint": 0,
            "taint_reaches_edges_skipped_missing_endpoint": 0,
            "source_generation": digest,
        }

        def _package_from_module(module_id: str) -> str:
            value = str(module_id or "")
            for prefix in ("OBJ-SHARED-", "OBJ-FEED-", "OBJ-CAP-", "OBJ-INNER-", "STRUCT-"):
                if value.startswith(prefix):
                    value = value[len(prefix):]
                    break
            parts = value.split("::")
            return parts[0] if parts and parts[0] else ""

        contract_modules: List[str] = []
        for contract in contracts or []:
            if isinstance(contract, dict):
                c_name = str(contract.get("name") or contract.get("module_name") or "").strip()
                c_path = str(contract.get("path") or contract.get("file_path") or "")
            elif isinstance(contract, (list, tuple)) and len(contract) >= 2:
                c_name = str(contract[1] or "").strip()
                c_path = str(contract[2] or "") if len(contract) > 2 else ""
            else:
                continue
            if not c_name:
                continue
            node_id = f"MOD-{c_name}"
            self.upsert_program_node(
                {
                    "node_id": node_id,
                    "kind": "AST_MODULE",
                    "package_key": _package_from_module(c_name),
                    "move_package_digest": digest,
                    "module_id": c_name,
                    "function_name": "",
                    "abilities": [],
                    "describes_code_at": c_path,
                    "content_digest": digest,
                }
            )
            contract_modules.append(c_name)
            stats["contracts_ingested"] += 1

        # Aliases are used only to resolve calls to nodes ingested above.  Short
        # names become ambiguous (and therefore unusable) across packages.
        aliases: Dict[str, str] = {}
        ambiguous_aliases: set[str] = set()

        def _add_alias(alias: str, cpg_id: str) -> None:
            alias = str(alias or "").strip()
            if not alias or alias in ambiguous_aliases:
                return
            previous = aliases.get(alias)
            if previous is not None and previous != cpg_id:
                aliases.pop(alias, None)
                ambiguous_aliases.add(alias)
            else:
                aliases[alias] = cpg_id

        for function in functions or []:
            if isinstance(function, dict):
                f_name = str(
                    function.get("function_id") or function.get("name") or function.get("id") or ""
                ).strip()
            elif isinstance(function, (list, tuple)) and len(function) >= 2:
                f_name = str(function[1] or "").strip()
            else:
                continue
            if f_name.startswith("FN-"):
                f_name = f_name[3:]
            if not f_name:
                continue
            core_name = f_name.split("#", 1)[0]
            function_name = core_name.split("::")[-1]
            if "::" in core_name:
                module_id = core_name.rsplit("::", 1)[0]
            elif len(contract_modules) == 1:
                module_id = contract_modules[0]
            else:
                module_id = ""
            package_key = f_name.rsplit("@", 1)[1] if "@" in f_name else _package_from_module(module_id)
            node_id = f"FN-{f_name}"
            cpg_id = f"CPG_FN_{f_name}"
            self.upsert_program_node(
                {
                    "node_id": node_id,
                    "kind": "CPG_FUNCTION",
                    "package_key": package_key,
                    "move_package_digest": digest,
                    "module_id": module_id,
                    "function_name": function_name,
                    "abilities": [],
                    "content_digest": digest,
                }
            )
            self.upsert_cpg_node(
                {
                    "cpg_id": cpg_id,
                    "protocol": package_key,
                    "module_id": module_id,
                    "function_name": function_name,
                    "defect_tags": "",
                    "content_digest": digest,
                }
            )
            for alias in (f_name, node_id, cpg_id, core_name, function_name):
                _add_alias(alias, cpg_id)
            stats["functions_ingested"] += 1

        def _resolve_cpg_endpoint(value: Any) -> Optional[str]:
            raw = str(value or "").strip()
            if not raw or raw in ambiguous_aliases:
                return None
            if raw in aliases:
                return aliases[raw]
            if raw.startswith("CPG_FN_"):
                return raw
            normalized = raw[3:] if raw.startswith("FN-") else raw
            if normalized in ambiguous_aliases:
                return None
            if normalized in aliases:
                return aliases[normalized]
            return f"CPG_FN_{normalized}"

        for call in calls or []:
            if isinstance(call, dict):
                caller = call.get("caller") or call.get("from") or call.get("src")
                callee = call.get("callee") or call.get("to") or call.get("dst")
                call_kind = str(call.get("call_kind") or call.get("desc") or call.get("call_site") or "movy_call")
            elif isinstance(call, (list, tuple)) and len(call) >= 2:
                caller, callee = call[0], call[1]
                call_kind = str(call[2] or "movy_call") if len(call) > 2 else "movy_call"
            else:
                continue
            src_cpg = _resolve_cpg_endpoint(caller)
            dst_cpg = _resolve_cpg_endpoint(callee)
            if not src_cpg or not dst_cpg:
                stats["calls_skipped_missing_endpoint"] += 1
                continue
            found = self._exec(
                "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                "RETURN a.cpg_id, b.cpg_id",
                {"src": src_cpg, "dst": dst_cpg},
            )
            if not found:
                stats["calls_skipped_missing_endpoint"] += 1
                continue
            self._exec(
                "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                "MERGE (a)-[r:CALLS_CPG]->(b) SET r.call_kind = $kind",
                {"src": src_cpg, "dst": dst_cpg, "kind": call_kind},
            )
            stats["calls_ingested"] += 1

        for struct in structs or []:
            if isinstance(struct, dict):
                module_id = str(struct.get("contract_name") or struct.get("mod") or struct.get("module_id") or "")
                struct_name = str(struct.get("name") or struct.get("struct_name") or "")
            elif isinstance(struct, (list, tuple)) and len(struct) >= 3:
                module_id = str(struct[1] or "")
                struct_name = str(struct[2] or "")
            else:
                continue
            if not module_id or not struct_name:
                continue
            object_id = f"STRUCT-{module_id}::{struct_name}"
            self.upsert_state_object_node(
                {
                    "object_id": object_id,
                    "object_kind": "MoveStruct",
                    "owner_kind": "module",
                    "protocol": _package_from_module(module_id),
                    "version": 0,
                    "is_shared": False,
                }
            )
            stats["structs_ingested"] += 1

        # ---- Optional canonical AST/CFG/CPG bundle (Kùzu _extract_ast_cfg_cpg_bundle forms) ----
        def _as_records(value: Any, id_field: str = "") -> List[Dict[str, Any]]:
            """Normalise records without discarding IDs carried only by map keys."""
            if not value:
                return []
            if isinstance(value, dict):
                if value and all(isinstance(v, dict) for v in value.values()):
                    records = []
                    for key, item in value.items():
                        record = dict(item)
                        if id_field and not str(record.get(id_field) or "").strip():
                            record[id_field] = str(key)
                        records.append(record)
                    return records
                return [value]
            return [item for item in value if isinstance(item, dict)]

        def _exists(label: str, key: str, value: str) -> bool:
            if not value:
                return False
            return bool(
                self._exec(
                    f"MATCH (n:{label} {{{key}: $v}}) RETURN n.{key} LIMIT 1",
                    {"v": value},
                )
            )

        def _merge_edge(
            rel: str,
            src_label: str,
            src_key: str,
            dst_label: str,
            dst_key: str,
            src_val: str,
            dst_val: str,
            merge_props: Dict[str, Any],
            set_props: Dict[str, Any],
            ingested_key: str,
            skipped_key: str,
        ) -> None:
            if (
                not src_val
                or not dst_val
                or not _exists(src_label, src_key, src_val)
                or not _exists(dst_label, dst_key, dst_val)
            ):
                stats[skipped_key] += 1
                return
            rel_sig = f":{rel}"
            if merge_props:
                rel_sig += " {" + ", ".join(f"{k}: ${k}" for k in merge_props) + "}"
            query = (
                f"MATCH (a:{src_label} {{{src_key}: $src}}), (b:{dst_label} {{{dst_key}: $dst}}) "
                f"MERGE (a)-[r{rel_sig}]->(b)"
            )
            if set_props:
                query += " SET " + ", ".join(f"r.{k} = ${k}" for k in set_props)
            self._exec(query, {"src": src_val, "dst": dst_val, **merge_props, **set_props})
            stats[ingested_key] += 1

        for record in _as_records(cpg_nodes, "node_id"):
            self.upsert_cpg_node({**record, "content_digest": str(record.get("content_digest") or digest)})
            stats["cpg_nodes_ingested"] += 1

        for record in _as_records(ast_nodes, "node_id"):
            if not str(record.get("node_id") or record.get("id") or "").strip():
                continue
            self.upsert_ast_node({**record, "content_digest": str(record.get("content_digest") or digest)})
            stats["ast_nodes_ingested"] += 1

        for record in _as_records(cfg_blocks, "block_id"):
            if not str(record.get("block_id") or record.get("id") or "").strip():
                continue
            self.upsert_cfg_block({**record, "content_digest": str(record.get("content_digest") or digest)})
            stats["cfg_blocks_ingested"] += 1

        for record in _as_records(taint_flows, "flow_id"):
            if not str(record.get("flow_id") or record.get("id") or "").strip():
                continue
            self.upsert_taint_flow({**record, "content_digest": str(record.get("content_digest") or digest)})
            stats["taint_flows_ingested"] += 1

        for edge in _as_records(ast_child_edges):
            _merge_edge(
                "AST_CHILD", "AstNode", "node_id", "AstNode", "node_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"child_role": str(edge.get("child_role") or ""), "child_index": int(edge.get("child_index") or 0)},
                {}, "ast_child_edges_ingested", "ast_child_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(cfg_next_edges):
            _merge_edge(
                "CFG_NEXT", "CfgBlock", "block_id", "CfgBlock", "block_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"branch_kind": str(edge.get("branch_kind") or "")},
                {"guard_expr": str(edge.get("guard_expr") or "")},
                "cfg_next_edges_ingested", "cfg_next_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(data_dep_edges):
            _merge_edge(
                "DATA_DEP", "AstNode", "node_id", "AstNode", "node_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"var_name": str(edge.get("var_name") or ""), "dep_kind": str(edge.get("dep_kind") or "")},
                {}, "data_dep_edges_ingested", "data_dep_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(calls_cpg_edges):
            _merge_edge(
                "CPG_CALLS", "CpgNode", "cpg_id", "CpgNode", "cpg_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"variable_name": str(edge.get("call_site") or edge.get("call_kind") or "")},
                {}, "cpg_calls_edges_ingested", "cpg_calls_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(acquires_edges):
            _merge_edge(
                "CPG_ACQUIRES", "CpgNode", "cpg_id", "CpgNode", "cpg_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {}, {}, "cpg_acquires_edges_ingested", "cpg_acquires_edges_skipped_missing_endpoint",
            )

        for edge in _as_records(taint_reaches_edges):
            src_cpg = str(edge.get("src") or "")
            flow_id = str(edge.get("flow_id") or edge.get("id") or "")
            sink_cpg = str(edge.get("sink_node_id") or edge.get("sink") or "")
            if (
                not src_cpg
                or not flow_id
                or not sink_cpg
                or not _exists("CpgNode", "cpg_id", src_cpg)
                or not _exists("TaintFlow", "flow_id", flow_id)
                or not _exists("CpgNode", "cpg_id", sink_cpg)
            ):
                stats["taint_reaches_edges_skipped_missing_endpoint"] += 1
                continue
            self._exec(
                "MATCH (s:CpgNode {cpg_id: $src}), (t:TaintFlow {flow_id: $fid}) "
                "MERGE (s)-[:TAINT_SOURCE_OF]->(t)",
                {"src": src_cpg, "fid": flow_id},
            )
            self._exec(
                "MATCH (t:TaintFlow {flow_id: $fid}), (k:CpgNode {cpg_id: $sink}) "
                "MERGE (t)-[:TAINT_SINKS_INTO]->(k)",
                {"fid": flow_id, "sink": sink_cpg},
            )
            stats["taint_reaches_edges_ingested"] += 1

        def _program_id(value: Any) -> str:
            raw = str(value or "").strip()
            if raw.startswith(("FN-", "MOD-")):
                return raw
            return f"FN-{raw}"

        for edge in skry_edges or []:
            if isinstance(edge, dict):
                src = str(edge.get("from") or edge.get("src") or edge.get("source_id") or "").strip()
                rel_type = str(edge.get("rel") or edge.get("edge_type") or "").strip().upper()
                dst = str(edge.get("to") or edge.get("dst") or edge.get("target_id") or "").strip()
                source_rev = str(edge.get("source_revision") or "movy")
            elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
                src = str(edge[0] or "").strip()
                rel_type = str(edge[1] or "").strip().upper()
                dst = str(edge[2] or "").strip()
                source_rev = str(edge[3] or "movy") if len(edge) > 3 else "movy"
            else:
                continue
            if not src or not dst:
                continue
            stat_key = f"skry_{rel_type.lower()}"
            if stat_key not in stats:
                stats["skry_edges_skipped_unsupported"] += 1
                continue

            if rel_type in ("WRITES_SHARED", "TAKES_CAP"):
                self.upsert_state_object_node(
                    {
                        "object_id": dst,
                        "object_kind": "AdminCapability" if rel_type == "TAKES_CAP" else "SharedObject",
                        "owner_kind": "capability" if rel_type == "TAKES_CAP" else "shared",
                        "protocol": _package_from_module(dst),
                        "is_shared": rel_type != "TAKES_CAP",
                    }
                )
                src_id = _program_id(src)
                found = self._exec(
                    "MATCH (p:ProgramNode {node_id: $src}), (o:StateObjectNode {object_id: $dst}) "
                    "RETURN p.node_id, o.object_id",
                    {"src": src_id, "dst": dst},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                if rel_type == "WRITES_SHARED":
                    self.link_writes_shared(src_id, dst, source_rev, digest)
                else:
                    self._exec(
                        "MATCH (p:ProgramNode {node_id: $src}), (o:StateObjectNode {object_id: $dst}) "
                        "MERGE (p)-[r:TAKES_CAP]->(o) SET r.cap_type = $cap_type",
                        {"src": src_id, "dst": dst, "cap_type": "AdminCap"},
                    )
            elif rel_type == "READS_FEED":
                self.upsert_economic_node(
                    {
                        "econ_id": dst,
                        "econ_kind": "OracleFeed",
                        "protocol": _package_from_module(dst),
                        "oracle_family": "oracle",
                    }
                )
                src_id = _program_id(src)
                found = self._exec(
                    "MATCH (p:ProgramNode {node_id: $src}), (e:EconomicNode {econ_id: $dst}) "
                    "RETURN p.node_id, e.econ_id",
                    {"src": src_id, "dst": dst},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                self.link_reads_feed(src_id, dst, "oracle", digest)
            elif rel_type in ("CHECKS_SENDER", "GUARDS"):
                src_id, dst_id = _program_id(src), _program_id(dst)
                found = self._exec(
                    "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                    "RETURN a.node_id, b.node_id",
                    {"src": src_id, "dst": dst_id},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                if rel_type == "CHECKS_SENDER":
                    self._exec(
                        "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                        "MERGE (a)-[r:CHECKS_SENDER]->(b) SET r.acl_kind = $acl",
                        {"src": src_id, "dst": dst_id, "acl": "sender"},
                    )
                else:
                    self._exec(
                        "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                        "MERGE (a)-[r:GUARDS]->(b) SET r.guard_kind = $kind, r.content_digest = $dig",
                        {"src": src_id, "dst": dst_id, "kind": "movy_guard", "dig": digest},
                    )
            elif rel_type == "WRAPS_OBJECT":
                for object_id, object_kind, is_shared in (
                    (src, "WrapperObject", True),
                    (dst, "WrappedObject", False),
                ):
                    self.upsert_state_object_node(
                        {
                            "object_id": object_id,
                            "object_kind": object_kind,
                            "owner_kind": "shared" if is_shared else "owned",
                            "protocol": _package_from_module(object_id),
                            "is_shared": is_shared,
                        }
                    )
                found = self._exec(
                    "MATCH (a:StateObjectNode {object_id: $src}), (b:StateObjectNode {object_id: $dst}) "
                    "RETURN a.object_id, b.object_id",
                    {"src": src, "dst": dst},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                self._exec(
                    "MATCH (a:StateObjectNode {object_id: $src}), (b:StateObjectNode {object_id: $dst}) "
                    "MERGE (a)-[r:WRAPS_OBJECT]->(b) SET r.field_kind = $kind",
                    {"src": src, "dst": dst, "kind": "uid"},
                )
            elif rel_type == "UPGRADED_FROM":
                src_id, dst_id = _program_id(src), _program_id(dst)
                found = self._exec(
                    "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                    "RETURN a.node_id, b.node_id",
                    {"src": src_id, "dst": dst_id},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                edge_meta = edge if isinstance(edge, dict) else {}
                self._exec(
                    "MATCH (a:ProgramNode {node_id: $src}), (b:ProgramNode {node_id: $dst}) "
                    "MERGE (a)-[r:UPGRADED_FROM]->(b) "
                    "SET r.old_digest = $old_d, r.new_digest = $new_d, r.upgraded_at = $ts",
                    {
                        "src": src_id,
                        "dst": dst_id,
                        "old_d": str(edge_meta.get("old_digest") or ""),
                        "new_d": str(edge_meta.get("new_digest") or digest),
                        "ts": str(
                            edge_meta.get("upgraded_at")
                            or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                        ),
                    },
                )
            elif rel_type == "PINNED_TO":
                self.upsert_state_object_node(
                    {
                        "object_id": dst,
                        "object_kind": "CheckpointObject",
                        "owner_kind": "checkpoint",
                        "protocol": _package_from_module(dst),
                        "is_shared": False,
                    }
                )
                src_id = _program_id(src)
                found = self._exec(
                    "MATCH (p:ProgramNode {node_id: $src}), (o:StateObjectNode {object_id: $dst}) "
                    "RETURN p.node_id, o.object_id",
                    {"src": src_id, "dst": dst},
                )
                if not found:
                    stats["skry_edges_skipped_missing_endpoint"] += 1
                    continue
                edge_meta = edge if isinstance(edge, dict) else {}
                self._exec(
                    "MATCH (p:ProgramNode {node_id: $src}), (o:StateObjectNode {object_id: $dst}) "
                    "MERGE (p)-[r:PINNED_TO]->(o) SET r.checkpoint = $cp",
                    {"src": src_id, "dst": dst, "cp": int(edge_meta.get("checkpoint") or 0)},
                )
            stats[stat_key] += 1

        return stats

    def count_summary(self) -> Dict[str, int]:
        """Count every node table and relation type (4-Maps + 8+5 edges + AST/CFG/CPG)."""
        summary: Dict[str, int] = {}
        for label in ALL_NODE_TABLES:
            try:
                rows = self._exec(f"MATCH (n:{label}) RETURN count(n)")
                summary[f"node:{label}"] = int(rows[0][0]) if rows else 0
            except Exception:
                summary[f"node:{label}"] = -1
        for rel in ALL_REL_TABLES:
            try:
                rows = self._exec(f"MATCH ()-[r:{rel}]->() RETURN count(r)")
                summary[f"rel:{rel}"] = int(rows[0][0]) if rows else 0
            except Exception:
                summary[f"rel:{rel}"] = -1
        return summary

    def export_l2_arrow_ipc(
        self,
        ipc_root: Path | str,
        *,
        extra_rows: Optional[Iterable[Dict[str, str]]] = None,
        mirror_legacy_kuzu_name: bool = True,
    ) -> Dict[str, Any]:
        """Atomically publish Zero-JSON Arrow IPC v2 stream for rust_controller/kuzu_cache.rs."""
        root = Path(ipc_root)
        lock_dir = _private_lock_dir(root)
        rows: List[Dict[str, str]] = []
        for c in self._exec(
            "MATCH (n:CpgNode) RETURN n.cpg_id, n.protocol, n.module_id, n.function_name, n.defect_tags"
        ):
            target = f"{c[2]}::{c[3]}" if c[2] and c[3] else str(c[0])
            rows.append(
                {
                    "target": target,
                    "module": str(c[2] or ""),
                    "protocol": str(c[1] or ""),
                    "defect_class": str(c[4] or ""),
                    "w_predicate": "W_LBUG_CPG",
                    "pattern_id": str(c[0] or ""),
                    "category": "ladybug_cpg_v27",
                    "title": target,
                    "relation_hint": "CpgNode",
                }
            )
        for p in self.query_wcoj_oracle_shared_cycles(limit=500):
            if p["kind"] == "oracle_to_shared_write":
                rows.append(
                    {
                        "target": f"{p['module_id']}::{p['function_name']}",
                        "module": str(p["module_id"]),
                        "protocol": str(p["protocol"]),
                        "defect_class": "oracle_shared_write_path",
                        "w_predicate": "W4:reads_feed_writes_shared",
                        "pattern_id": str(p["node_id"]),
                        "category": "wcoj_4map",
                        "title": f"{p['oracle_family']}->{p['object_id']}",
                        "relation_hint": "READS_FEED+WRITES_SHARED",
                    }
                )
        if extra_rows:
            for item in extra_rows:
                rows.append({k: str(item.get(k, "")) for k in (
                    "target",
                    "module",
                    "protocol",
                    "defect_class",
                    "w_predicate",
                    "pattern_id",
                    "category",
                    "title",
                    "relation_hint",
                )})

        raw_bytes = _arrow_rows_to_ipc_bytes(rows)
        lbug_arrow = root / "lbug_l2_w1_w10.arrow"
        _atomic_write_bytes(lbug_arrow, raw_bytes, lock_dir=lock_dir)
        legacy_arrow = root / "kuzu_l2_w1_w10.arrow"
        if mirror_legacy_kuzu_name:
            _atomic_write_bytes(legacy_arrow, raw_bytes, lock_dir=lock_dir)
        digest = hashlib.sha256(raw_bytes).hexdigest()
        return {
            "status": "PUBLISHED",
            "l2_backend": "ladybug",
            "backend_module": self.backend_module_name,
            "backend_version": self.backend_version,
            "rows": len(rows),
            "bytes": len(raw_bytes),
            "sha256": digest,
            "lbug_arrow_path": str(lbug_arrow),
            "legacy_mirror_path": str(legacy_arrow) if mirror_legacy_kuzu_name else None,
        }
