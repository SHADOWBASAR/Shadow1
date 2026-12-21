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
        )
        for ddl in node_ddls:
            self._exec(ddl)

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
        )
        for ddl in rel_ddls:
            self._exec(ddl)

    def upsert_program_node(self, node: Dict[str, Any]) -> None:
        self._exec(
            """MERGE (n:ProgramNode {node_id: $node_id})
               SET n.kind = $kind, n.package_key = $package_key,
                   n.move_package_digest = $move_package_digest,
                   n.module_id = $module_id, n.function_name = $function_name,
                   n.abilities_json = $abilities_json,
                   n.imported_at = $imported_at, n.describes_code_at = $describes_code_at,
                   n.modeled_effect_lag = $modeled_effect_lag,
                   n.first_affected = $first_affected, n.first_fixed = $first_fixed,
                   n.content_digest = $content_digest, n.is_stale = $is_stale""",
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
               SET o.object_kind = $object_kind, o.owner_kind = $owner_kind,
                   o.protocol = $protocol, o.version = $version,
                   o.is_shared = $is_shared, o.imported_at = $imported_at""",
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
               SET e.econ_kind = $econ_kind, e.protocol = $protocol,
                   e.oracle_family = $oracle_family, e.tvl_usd = $tvl_usd,
                   e.sink_distance = $sink_distance, e.imported_at = $imported_at""",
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
        vec64 = _normalize_vec(node.get("cpg_vec_64"), LADYBUG_VECTOR_DIM_CPG)
        self._exec(
            """MERGE (c:CpgNode {cpg_id: $cpg_id})
               SET c.protocol = $protocol, c.module_id = $module_id,
                   c.function_name = $function_name, c.defect_tags = $defect_tags,
                   c.cpg_vec_64 = $cpg_vec_64, c.content_digest = $content_digest,
                   c.first_affected = $first_affected, c.first_fixed = $first_fixed,
                   c.is_stale = $is_stale""",
            {
                "cpg_id": str(node["cpg_id"]),
                "protocol": str(node.get("protocol", "")),
                "module_id": str(node.get("module_id", "")),
                "function_name": str(node.get("function_name", "")),
                "defect_tags": str(node.get("defect_tags", "")),
                "cpg_vec_64": vec64,
                "content_digest": str(node.get("content_digest", "")),
                "first_affected": int(node.get("first_affected", 0)),
                "first_fixed": int(node.get("first_fixed", -1)),
                "is_stale": bool(node.get("is_stale", False)),
            },
        )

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

    def count_summary(self) -> Dict[str, int]:
        summary: Dict[str, int] = {}
        for label in (
            "ProgramNode",
            "StateObjectNode",
            "EconomicNode",
            "CpgNode",
            "SecurityProperty",
            "ExecutionRunNode",
            "DefectClass30",
        ):
            try:
                rows = self._exec(f"MATCH (n:{label}) RETURN count(n)")
                summary[f"node:{label}"] = int(rows[0][0]) if rows else 0
            except Exception:
                summary[f"node:{label}"] = -1
        for rel in ALL_CPG_EDGE_TYPES:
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
