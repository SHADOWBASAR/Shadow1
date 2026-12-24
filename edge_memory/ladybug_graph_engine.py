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
- PKG-148 additive, idempotent migration of the historical Kuzu CFG/L2/W1-W10
  snapshot universe (Zero-JSON Arrow IPC, kuzu_l2_w1_w10_index.json,
  kuzu_cpg_projection.arrow, BigQuery/Neo4j/Kuzu-DB JSON exports and canonical
  AST/CFG/CPG bundles) into L2WTargetNode/CpgNode/AstNode/CfgBlock/TaintFlow
  with stable SHA-256 canonical_finding_key dedup (legacy blake3 aware), strict enrichment
  preservation and a persisted Writer->Reader->Effect migration receipt that a
  read-only connection can verify (MigrationReceiptNode).
- CR2 hardening: receipt_seq advances monotonically on every successful
  migration write (the receipt_id stays content-bound and stable), the
  migration's bundle ingest reuses the normalized merged CpgNode records
  instead of re-upserting the original bundle rows (nullable
  first_affected/first_fixed land as honest defaults), and a regular
  ingest_movy_repo_graph with stable ids and changed content refreshes
  code_text/content_digest/condition_expr/Taint payload fields while purely
  additive enrichment remains the _historical_migration contract.
- CR3 data-loss hardening: duplicate L2 W-target rows are no longer dropped
  whole -- still-empty display fields of the kept first record are filled from
  later duplicate rows (same or other source, non-empty values keep
  precedence), and every Arrow/Index/Summary/Projection source file is read
  exactly once as immutable bytes so the imported rows and the content_sha256
  provenance always bind to the same bytes (an atomic publisher swap between
  reads can no longer forge the receipt provenance).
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
) + AST_CFG_CPG_NODE_TABLES + (
    "L2WTargetNode",
    "MigrationReceiptNode",
)
ALL_REL_TABLES: tuple[str, ...] = ALL_CPG_EDGE_TYPES + AST_CFG_CPG_EDGE_TYPES

# PKG-148: canonical W1..W10 predicate keys (byte-identical parity with
# edge_memory/sync_unified_multi_graph.CANONICAL_W1_TO_W10_KEYS; duplicated
# locally so this engine never imports the heavy sync module).
CANONICAL_W1_TO_W10_KEYS: tuple[str, ...] = (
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

# PKG-148: the historical Zero-JSON L2 W1..W10 Arrow IPC row contract
# (kuzu_l2_w1_w10.arrow / lbug_l2_w1_w10.arrow: 9 canonical string columns).
L2_ARROW_ROW_FIELDS: tuple[str, ...] = (
    "target",
    "module",
    "protocol",
    "defect_class",
    "w_predicate",
    "pattern_id",
    "category",
    "title",
    "relation_hint",
)
# Semantic identity fields of one historical L2 W-target finding (stable SHA-256 dedup).
L2_TARGET_KEY_FIELDS: tuple[str, ...] = ("w_predicate", "target", "module")
L2_MIGRATION_KIND = "kuzu_l2_w1_w10_to_ladybug"
L2_MIGRATION_RECEIPT_FILE = "lbug_l2_migration_receipt.json"
# The historical Kuzu artifact is the primary source (that is what this
# migration is for); the Ladybug mirror name is the seamless fallback and is
# never read in addition to the historical file.
L2_MIGRATION_ARROW_CANDIDATES: tuple[str, ...] = (
    "kuzu_l2_w1_w10.arrow",
    "lbug_l2_w1_w10.arrow",
)
# Receipt bookkeeping fields excluded from the receipt digest (they describe
# the writing act, not the migrated state); see read_migration_receipt.
MIGRATION_RECEIPT_DIGEST_EXCLUDED_FIELDS: tuple[str, ...] = (
    "written_at",
    "receipt_digest",
    "receipt_seq",
)
# PKG-148 schema isolation: canonical filename of the dedicated CPG store
# (default <memory_dir>/ladybug_cpg_v27.lbug; same convention as the
# orchestrator LADYBUG_DB_PATH resolution and rust_controller's
# storage_router).  A store carrying this name keeps exactly CPG_ALL_TABLES
# from ensure_v27_schema; the additive L2/migration tables below exist only
# where the migration actually writes them.
DEDICATED_CPG_STORE_FILENAME = "ladybug_cpg_v27.lbug"
L2_MIGRATION_NODE_TABLES: tuple[str, ...] = ("L2WTargetNode", "MigrationReceiptNode")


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


def _digest_canonical(obj: Any, algorithm: str = "") -> Tuple[str, str]:
    """Deterministic blake3 (honest sha256 fallback) digest over canonical JSON.

    Returns (hex_digest, algorithm) so every receipt records which algorithm
    produced it; a receipt recorded with blake3 never silently re-verifies as
    sha256 (E1/E2 honesty).
    """
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")
    if algorithm in ("", "blake3"):
        try:
            import blake3  # type: ignore

            return blake3.blake3(payload).hexdigest(), "blake3"
        except Exception:
            if algorithm == "blake3":
                raise RuntimeError(
                    "receipt was recorded with blake3 but the blake3 module is not importable here"
                )
    return hashlib.sha256(payload).hexdigest(), "sha256"


def _canonical_finding_identity(*, w_predicate: str, target: str, module: str = "") -> Tuple[str, str, str]:
    """Normalized semantic identity shared by current and historical key algorithms."""
    return (
        str(w_predicate or "").strip(),
        str(target or "").strip(),
        str(module or "").strip().lower(),
    )


def compute_canonical_finding_key(*, w_predicate: str, target: str, module: str = "") -> Tuple[str, str]:
    """Canonical stable SHA-256 finding key over one historical L2 W-target.

    Identity policy (PKG-148): a W1..W10 target finding is identified by
    (w_predicate, target, module) -- the predicate is the detector, the
    target is the code location and the module (case-insensitive, because the
    historical kuzu_l2_w1_w10_index.json publisher lower-cases modules)
    disambiguates equal target names.  pattern_id / defect_class / protocol
    are attributes of the finding, not identity, so the same finding exported
    by several historical snapshots deduplicates onto exactly one
    L2WTargetNode row.
    """
    identity = _canonical_finding_identity(w_predicate=w_predicate, target=target, module=module)
    material = dict(zip(L2_TARGET_KEY_FIELDS, identity))
    # Finding identity must not depend on whether the optional blake3 wheel is
    # installed.  Receipts may still use blake3; persisted finding keys do not.
    return _digest_canonical(material, "sha256")


def _coerce_bool_honest(value: Any, default: bool = False) -> bool:
    """Parse booleans without Python truthy-string traps ("False" -> False)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value if value is not None else "").strip().lower()
    if text in ("true", "1", "yes", "y"):
        return True
    if text in ("false", "0", "no", "n", "", "none", "null"):
        return False
    return bool(default)


def _optional_int(value: Any) -> Optional[int]:
    """Keep missing numeric export/bundle fields distinct from an explicit zero."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return int(value)


def _optional_bool(value: Any) -> Optional[bool]:
    """Keep missing boolean export fields distinct from an explicit false."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return _coerce_bool_honest(value)


def _int_or_default(value: Any, default: int) -> int:
    """Coerce nullable/blank numeric fields to the column default.

    Historical bundle/export records may carry an explicit ``null`` for
    first_affected/first_fixed; ``int(None)`` would raise a TypeError after
    partial migration writes, so a missing value lands as the honest default
    (0 / -1) exactly like the batched export upsert already does.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    return int(value)


def _upsert_assignments(
    label: str,
    fields: Sequence[str],
    record: Dict[str, Any],
    *,
    content_fields: Sequence[str] = (),
    historical: bool = False,
) -> List[str]:
    """Build the ON MATCH SET assignments for one node upsert.

    Metadata fields only fill empty stored values (additive enrichment).
    Content fields (AstNode code_text/content_digest, CfgBlock
    condition_expr/content_digest and the TaintFlow payload fields) follow
    the ingest mode: a REGULAR ingest with stable ids and changed content
    refreshes them -- an empty incoming value never erases stored payload --
    while the _historical_migration stays purely additive so independently
    enriched state always wins.
    """
    assignments: List[str] = []
    for field in fields:
        if field not in record:
            continue
        if field in content_fields and not historical:
            assignments.append(
                f"{label}.{field} = CASE WHEN ${field} IS NULL OR ${field} = '' "
                f"THEN {label}.{field} ELSE ${field} END"
            )
        else:
            assignments.append(
                f"{label}.{field} = CASE WHEN {label}.{field} IS NULL OR {label}.{field} = '' "
                f"THEN ${field} ELSE {label}.{field} END"
            )
    return assignments


def _read_arrow_ipc_rows(path: Path | str | bytes) -> List[Dict[str, Any]]:
    """Read an Arrow IPC stream OR file snapshot (read-only, memory-mapped).

    CR3 provenance: raw bytes are accepted so a caller that already read a
    publisher file once can parse the rows from exactly those immutable bytes
    (import and content digest then share one single read of the file).
    """
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    if isinstance(path, (bytes, bytearray)):
        raw = bytes(path)
        source = pa.BufferReader(raw)
        try:
            reader = (
                pa_ipc.open_file(source)
                if raw[:6] == b"ARROW1"
                else pa_ipc.open_stream(source)
            )
            return reader.read_all().to_pylist()
        finally:
            source.close()
    arrow_path = Path(path)
    with open(arrow_path, "rb") as magic_fh:
        magic = magic_fh.read(6)
    with pa.memory_map(str(arrow_path), "r") as src:
        reader = pa_ipc.open_file(src) if magic == b"ARROW1" else pa_ipc.open_stream(src)
        table = reader.read_all()
    return table.to_pylist()


def _normalize_l2_target_row(row: Any) -> Dict[str, str]:
    if not isinstance(row, dict):
        return {field: "" for field in L2_ARROW_ROW_FIELDS}
    return {field: str(row.get(field) or "").strip() for field in L2_ARROW_ROW_FIELDS}


def _load_json_any(value: Any) -> Any:
    """Accept an already-loaded object, raw bytes, or a read-only path to a JSON snapshot.

    CR3 provenance: raw bytes let a caller parse a publisher file from the
    same single immutable read that also produces its content digest.
    """
    if isinstance(value, (bytes, bytearray)):
        return json.loads(bytes(value))
    if isinstance(value, (str, Path)):
        with open(Path(value), "r", encoding="utf-8") as fh:
            return json.load(fh)
    return value


def _records_from_any(value: Any, id_field: str) -> List[Dict[str, Any]]:
    """Normalise list / id-keyed mapping / single-dict record forms."""
    if not value:
        return []
    if isinstance(value, dict):
        if value and all(isinstance(v, dict) for v in value.values()):
            records: List[Dict[str, Any]] = []
            for key, item in value.items():
                record = dict(item)
                if not str(record.get(id_field) or "").strip():
                    record[id_field] = str(key)
                records.append(record)
            return records
        return [value]
    return [item for item in value if isinstance(item, dict)]


def _l2_rows_from_index(index_obj: Any) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    """Expand a historical kuzu_l2_w1_w10_index.json into W-target rows + stats."""
    rows: List[Dict[str, str]] = []
    stats: Dict[str, Any] = {}
    if not isinstance(index_obj, dict):
        return rows, stats
    by_target = index_obj.get("by_target")
    entries = index_obj.get("entries")
    base: List[Tuple[str, Dict[str, Any]]] = []
    if isinstance(by_target, dict) and by_target:
        base = [(str(k), v) for k, v in by_target.items() if isinstance(v, dict)]
    elif isinstance(entries, list):
        base = [
            (str(entry.get("target") or ""), entry)
            for entry in entries
            if isinstance(entry, dict)
        ]
    for target_key, rec in sorted(base, key=lambda item: item[0]):
        target = str(rec.get("target") or target_key or "").strip()
        module = str(rec.get("module") or "").strip()
        function = str(rec.get("function") or "").strip()
        if not target and module and function:
            target = f"{module}::{function}"
        relations = sorted({str(r) for r in (rec.get("relations") or []) if str(r)})
        hints = [str(h) for h in (rec.get("hints") or []) if str(h)] or [""]
        for hint in hints:
            rows.append(
                {
                    "target": target,
                    "module": module,
                    "protocol": "",
                    "defect_class": "",
                    "w_predicate": hint,
                    "pattern_id": "",
                    "category": "kuzu_l2_w1_w10_index",
                    "title": target,
                    "relation_hint": "+".join(relations) if relations else "TARGETS",
                }
            )
    stat_block = index_obj.get("stats") if isinstance(index_obj.get("stats"), dict) else {}
    for key, value in (
        (
            "kuzu_nodes",
            stat_block.get("kuzu_nodes") if stat_block.get("kuzu_nodes") is not None else index_obj.get("kuzu_nodes"),
        ),
        (
            "kuzu_edges",
            stat_block.get("kuzu_edges") if stat_block.get("kuzu_edges") is not None else index_obj.get("kuzu_edges"),
        ),
        ("targets_indexed", stat_block.get("targets_indexed")),
        ("modules_indexed", stat_block.get("modules_indexed")),
        ("w1_w10_counts", index_obj.get("w1_w10_counts")),
        ("corpus_sha256", index_obj.get("corpus_sha256")),
    ):
        if value is not None:
            stats[key] = value
    return rows, stats


def _cpg_record_from_json_export(rec: Dict[str, Any]) -> Dict[str, Any]:
    """Map one historical CpgNode JSON export record (BigQuery/Neo4j/Kuzu dump).

    Tolerates the canonical Rust-parity form (node_id / protocol_name) and
    the legacy Movy form (cpg_id / protocol); the complete original record
    is preserved verbatim in legacy_export_json.
    """
    cpg_id = str(rec.get("node_id") or rec.get("cpg_id") or rec.get("id") or "").strip()
    vec = rec.get("cpg_vec_64")
    if not isinstance(vec, (list, tuple)):
        vec = rec.get("embedding")
    return {
        "cpg_id": cpg_id,
        "protocol": str(rec.get("protocol_name") or rec.get("protocol") or "").strip(),
        "module_id": str(rec.get("module_id") or rec.get("module_name") or rec.get("module") or "").strip(),
        "function_name": str(rec.get("function_name") or rec.get("function") or "").strip(),
        "node_type": str(rec.get("node_type") or rec.get("node_kind") or rec.get("kind") or "").strip(),
        # Missing is_entry (None) stays distinct from an explicit False so the
        # pre-upsert record merge can let an explicit True from another source
        # win instead of being blocked by a coerced default.
        "is_entry": _optional_bool(rec.get("is_entry")),
        "defect_tags": str(rec.get("defect_tags") or "").strip(),
        "content_digest": str(rec.get("content_digest") or "").strip(),
        "first_affected": _optional_int(rec.get("first_affected")),
        "first_fixed": _optional_int(rec.get("first_fixed")),
        "is_stale": _optional_bool(rec.get("is_stale")),
        "cpg_vec_64": list(vec) if isinstance(vec, (list, tuple)) else None,
        "legacy_export_json": json.dumps(rec, sort_keys=True, separators=(",", ":"), default=str),
    }


def _cpg_record_from_projection_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Map one kuzu_cpg_projection.arrow row (historical FLOAT[64] vectors)."""
    vec = row.get("embedding")
    if not isinstance(vec, (list, tuple)):
        vec = row.get("cpg_vec_64")
    return {
        "cpg_id": str(row.get("node_id") or row.get("vector_id") or "").strip(),
        "protocol": str(row.get("target_key") or row.get("target_name") or row.get("protocol") or "").strip(),
        "module_id": str(row.get("module_id") or "").strip(),
        "function_name": str(row.get("function_name") or "").strip(),
        "node_type": str(row.get("node_kind") or row.get("node_type") or "").strip(),
        "is_entry": _optional_bool(row.get("is_entry")),
        "defect_tags": str(row.get("defect_tags") or "").strip(),
        "content_digest": str(row.get("content_digest") or "").strip(),
        "first_affected": _optional_int(row.get("first_affected")),
        "first_fixed": _optional_int(row.get("first_fixed")),
        "is_stale": _optional_bool(row.get("is_stale")),
        "cpg_vec_64": [float(x) for x in vec] if isinstance(vec, (list, tuple)) else None,
        "legacy_export_json": json.dumps(row, sort_keys=True, separators=(",", ":"), default=str),
    }


def _merge_provenance_objects(*values: Any) -> List[Any]:
    """Flatten provenance arrays and deduplicate equivalent export objects.

    Stored values are JSON arrays, while incoming records can be objects,
    arrays, or JSON-encoded strings.  Canonical JSON supplies stable equality
    without changing the original object shape exposed to readers.
    """
    merged: List[Any] = []
    seen: set[str] = set()
    for value in values:
        if value is None or value == "":
            continue
        parsed = value
        if isinstance(parsed, str):
            try:
                parsed = json.loads(parsed)
            except json.JSONDecodeError:
                pass
        items = parsed if isinstance(parsed, list) else [parsed]
        for item in items:
            identity = json.dumps(item, sort_keys=True, separators=(",", ":"), default=str)
            if identity in seen:
                continue
            seen.add(identity)
            merged.append(item)
    return merged


def _provenance_json(*values: Any) -> str:
    return json.dumps(
        _merge_provenance_objects(*values),
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def _merge_cpg_records(earlier: Dict[str, Any], later: Dict[str, Any]) -> Dict[str, Any]:
    """Additively merge two historical records describing the same cpg_id.

    Non-empty earlier fields win; the later record only fills gaps and never
    erases anything.  is_entry uses honest OR (True is a strong claim, False
    only a weak default).  Both original provenance blobs are kept.
    """
    merged = dict(earlier)
    for field in ("protocol", "module_id", "function_name", "node_type", "defect_tags", "content_digest"):
        if not str(merged.get(field) or "").strip() and str(later.get(field) or "").strip():
            merged[field] = later[field]
    for field in ("first_affected", "first_fixed", "is_stale"):
        if merged.get(field) is None and later.get(field) is not None:
            merged[field] = later[field]
    # A missing is_entry (None) is filled by the later record's explicit value;
    # an explicit True always wins because True is a strong claim while a
    # missing/False value is only a weak default.
    if merged.get("is_entry") is None and later.get("is_entry") is not None:
        merged["is_entry"] = later["is_entry"]
    if not merged.get("cpg_vec_64") or (
        not any(float(x) for x in merged["cpg_vec_64"])
        and any(float(x) for x in (later.get("cpg_vec_64") or []))
    ):
        merged["cpg_vec_64"] = later.get("cpg_vec_64")
    if later.get("is_entry") is True:
        merged["is_entry"] = True
    sources = _merge_provenance_objects(
        merged.get("legacy_sources"),
        earlier.get("legacy_export_json"),
        later.get("legacy_export_json"),
    )
    if sources:
        merged["legacy_sources"] = sources
    merged.pop("legacy_export_json", None)
    return merged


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
        """Idempotently create the full v27.0 4-Maps, Dual-Graph & 8+5 edge schema.

        PKG-148 schema isolation (fail-closed): the dedicated CPG store
        ('<memory_dir>/ladybug_cpg_v27.lbug') keeps exactly CPG_ALL_TABLES.
        The additive L2/migration tables are only created for non-dedicated
        (migration working) stores; the migration itself creates them on
        demand wherever it actually writes.
        """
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

        # PKG-148 schema isolation (fail-closed): the dedicated CPG store
        # (ladybug_cpg_v27.lbug, any directory) keeps exactly CPG_ALL_TABLES.
        # The additive L2/migration tables belong to the migration context
        # and are created on demand by migrate_kuzu_l2_w1_w10_snapshot
        # wherever that migration actually writes.
        if self.db_path.name.lower() != DEDICATED_CPG_STORE_FILENAME:
            self._ensure_l2_migration_tables()

    def _ensure_l2_migration_tables(self) -> None:
        """Idempotently create the additive PKG-148 L2/migration node tables.

        Only two contexts may create these tables: ensure_v27_schema on
        non-dedicated (migration working) stores, and
        migrate_kuzu_l2_w1_w10_snapshot right before it writes -- the
        contexts that actually use them.  A dedicated CPG store therefore
        never receives them from a plain CPG writer, and no productive DB is
        opened to decide this (path-name convention only, mirroring
        rust_controller/src/storage_router.rs).
        """
        migration_node_ddls = (
            """CREATE NODE TABLE IF NOT EXISTS L2WTargetNode(
                canonical_finding_key STRING, target STRING, module STRING, protocol STRING,
                defect_class STRING, w_predicate STRING, pattern_id STRING, category STRING,
                title STRING, relation_hint STRING, source_kind STRING, source_revision STRING,
                migrated_at STRING, PRIMARY KEY(canonical_finding_key)
            )""",
            """CREATE NODE TABLE IF NOT EXISTS MigrationReceiptNode(
                receipt_id STRING, receipt_seq INT64, migration_kind STRING,
                source_revision STRING, receipt_digest STRING, digest_algorithm STRING,
                written_at STRING, receipt_json STRING, PRIMARY KEY(receipt_id)
            )""",
        )
        for ddl in migration_node_ddls:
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
        ever required (idempotent, read-only safe).  PKG-148 appends the
        historical-export provenance columns (``legacy_export_json``,
        ``migrated_at``) to CpgNode and TaintFlow the same additive way.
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
            ("legacy_export_json", "STRING"),
            ("migrated_at", "STRING"),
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
        # PKG-148: the historical-export provenance columns on TaintFlow.
        taint_columns = self._table_columns("TaintFlow")
        if taint_columns:
            for name, col_type in (("legacy_export_json", "STRING"), ("migrated_at", "STRING")):
                if name.lower() in taint_columns:
                    continue
                try:
                    self._exec(f"ALTER TABLE TaintFlow ADD {name} {col_type}")
                except Exception:
                    continue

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

    def upsert_cpg_node(
        self, node: Dict[str, Any], *, _preserve_content_digest: bool = False
    ) -> None:
        """Idempotently upsert a CpgNode, keeping the PKG-145 compat mirrors in sync.

        ``cpg_id`` remains the PRIMARY KEY and every legacy field is preserved.
        The Rust-parity columns are kept aligned: ``cpg_id == node_id`` and
        ``protocol == protocol_name`` so the canonical Kùzu dict form
        (``node_id``/``protocol_name``/``node_type``/``is_entry``) and the legacy
        Movy form (``cpg_id``/``protocol``) both land in the same row.
        Nullable first_affected/first_fixed (an explicit ``None`` in a bundle
        or export record) land as the honest defaults 0/-1 instead of raising
        a TypeError after partial writes.
        """
        vec64 = _normalize_vec(node.get("cpg_vec_64"), LADYBUG_VECTOR_DIM_CPG)
        resolved_id = str(node.get("node_id") or node.get("cpg_id") or "")
        resolved_protocol = str(node.get("protocol_name") or node.get("protocol") or "")
        query = """MERGE (c:CpgNode {cpg_id: $cpg_id})
               ON CREATE SET c.protocol = $protocol, c.module_id = $module_id,
                   c.function_name = $function_name, c.defect_tags = $defect_tags,
                   c.cpg_vec_64 = $cpg_vec_64, c.content_digest = $content_digest,
                   c.first_affected = $first_affected, c.first_fixed = $first_fixed,
                   c.is_stale = $is_stale, c.node_id = $node_id,
                   c.protocol_name = $protocol_name, c.node_type = $node_type,
                   c.is_entry = $is_entry
               ON MATCH SET c.node_id = $node_id,
                   c.protocol = CASE WHEN c.protocol IS NULL OR c.protocol = '' THEN $protocol ELSE c.protocol END,
                   c.protocol_name = CASE WHEN c.protocol_name IS NULL OR c.protocol_name = '' THEN $protocol_name ELSE c.protocol_name END,
                   c.module_id = CASE WHEN c.module_id IS NULL OR c.module_id = '' THEN $module_id ELSE c.module_id END,
                   c.function_name = CASE WHEN c.function_name IS NULL OR c.function_name = '' THEN $function_name ELSE c.function_name END,
                   c.node_type = CASE WHEN c.node_type IS NULL OR c.node_type = '' THEN $node_type ELSE c.node_type END,
                   c.defect_tags = CASE WHEN c.defect_tags IS NULL OR c.defect_tags = '' THEN $defect_tags ELSE c.defect_tags END"""
        if _preserve_content_digest:
            query += (
                ", c.content_digest = CASE WHEN c.content_digest IS NULL OR c.content_digest = '' "
                "THEN $content_digest ELSE c.content_digest END"
            )
        elif "content_digest" in node:
            query += ", c.content_digest = $content_digest"
        self._exec(
            query,
            {
                "cpg_id": resolved_id,
                "protocol": resolved_protocol,
                "module_id": str(node.get("module_id", "")),
                "function_name": str(node.get("function_name", "")),
                "defect_tags": str(node.get("defect_tags", "")),
                "cpg_vec_64": vec64,
                "content_digest": str(node.get("content_digest", "")),
                "first_affected": _int_or_default(node.get("first_affected"), 0),
                "first_fixed": _int_or_default(node.get("first_fixed"), -1),
                "is_stale": bool(node.get("is_stale", False)),
                "node_id": resolved_id,
                "protocol_name": resolved_protocol,
                "node_type": str(node.get("node_type", "")),
                "is_entry": _coerce_bool_honest(node.get("is_entry")),
            },
        )

    def upsert_ast_node(self, node: Dict[str, Any], *, _historical_migration: bool = False) -> None:
        """Upsert an AstNode; content fields follow the ingest mode.

        A regular ingest refreshes code_text/content_digest on stable ids when
        the incoming record carries a non-empty value; the historical
        migration stays purely additive.  Metadata fields and the fill-once
        line_number never erase stored payload in either mode.
        """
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
            "line_number": _optional_int(node.get("line_number")),
            "content_digest": str(node.get("content_digest", "")),
        }
        query = """MERGE (a:AstNode {node_id: $node_id})
               ON CREATE SET a.cpg_node_id = $cpg_node_id, a.module_id = $module_id,
                   a.function_name = $function_name, a.ast_kind = $ast_kind,
                   a.code_text = $code_text, a.line_number = $line_number,
                   a.content_digest = $content_digest"""
        assignments = _upsert_assignments(
            "a",
            ("cpg_node_id", "module_id", "function_name", "ast_kind", "code_text", "content_digest"),
            node,
            content_fields=("code_text", "content_digest"),
            historical=_historical_migration,
        )
        if _optional_int(node.get("line_number")) is not None:
            assignments.append(
                "a.line_number = CASE WHEN a.line_number IS NULL THEN $line_number ELSE a.line_number END"
            )
        if assignments:
            query += " ON MATCH SET " + ", ".join(assignments)
        self._exec(query, params)

    def upsert_cfg_block(self, block: Dict[str, Any], *, _historical_migration: bool = False) -> None:
        """Upsert a CfgBlock; condition_expr/content_digest follow the ingest mode."""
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
            "block_index": _optional_int(block.get("block_index")),
            "content_digest": str(block.get("content_digest", "")),
        }
        query = """MERGE (b:CfgBlock {block_id: $block_id})
               ON CREATE SET b.cpg_node_id = $cpg_node_id, b.module_id = $module_id,
                   b.function_name = $function_name, b.block_kind = $block_kind,
                   b.condition_expr = $condition_expr, b.block_index = $block_index,
                   b.content_digest = $content_digest"""
        assignments = _upsert_assignments(
            "b",
            ("cpg_node_id", "module_id", "function_name", "block_kind", "condition_expr", "content_digest"),
            block,
            content_fields=("condition_expr", "content_digest"),
            historical=_historical_migration,
        )
        if _optional_int(block.get("block_index")) is not None:
            assignments.append(
                "b.block_index = CASE WHEN b.block_index IS NULL THEN $block_index ELSE b.block_index END"
            )
        if assignments:
            query += " ON MATCH SET " + ", ".join(assignments)
        self._exec(query, params)

    def upsert_taint_flow(self, flow: Dict[str, Any], *, _historical_migration: bool = False) -> None:
        """Upsert a TaintFlow; every payload field follows the ingest mode."""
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
        assignments = _upsert_assignments(
            "t",
            ("defect_class", "severity", "source", "sink", "taint_kind", "content_digest"),
            flow,
            content_fields=("defect_class", "severity", "source", "sink", "taint_kind", "content_digest"),
            historical=_historical_migration,
        )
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
        _historical_migration: bool = False,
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
        ``content_digest`` bound.  A regular ingest refreshes the content
        fields (AstNode code_text/content_digest, CfgBlock
        condition_expr/content_digest and the TaintFlow payload fields) on
        stable ids when the incoming record carries a non-empty value; purely
        additive enrichment stays the ``_historical_migration`` contract, and
        independently enriched state (versions, vectors, tags, fill-once
        numbers) is protected in both modes.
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
            self.upsert_cpg_node(
                {**record, "content_digest": str(record.get("content_digest") or digest)},
                _preserve_content_digest=_historical_migration,
            )
            stats["cpg_nodes_ingested"] += 1

        for record in _as_records(ast_nodes, "node_id"):
            if not str(record.get("node_id") or record.get("id") or "").strip():
                continue
            self.upsert_ast_node(
                {**record, "content_digest": str(record.get("content_digest") or digest)},
                _historical_migration=_historical_migration,
            )
            stats["ast_nodes_ingested"] += 1

        for record in _as_records(cfg_blocks, "block_id"):
            if not str(record.get("block_id") or record.get("id") or "").strip():
                continue
            self.upsert_cfg_block(
                {**record, "content_digest": str(record.get("content_digest") or digest)},
                _historical_migration=_historical_migration,
            )
            stats["cfg_blocks_ingested"] += 1

        for record in _as_records(taint_flows, "flow_id"):
            if not str(record.get("flow_id") or record.get("id") or "").strip():
                continue
            self.upsert_taint_flow(
                {**record, "content_digest": str(record.get("content_digest") or digest)},
                _historical_migration=_historical_migration,
            )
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
            variable_name = str(edge.get("variable_name") or edge.get("call_site") or edge.get("call_kind") or "")
            _merge_edge(
                "CPG_CALLS", "CpgNode", "cpg_id", "CpgNode", "cpg_id",
                str(edge.get("src") or ""), str(edge.get("dst") or ""),
                {"variable_name": variable_name} if variable_name else {},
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
                # PKG-148 schema isolation: the additive L2/migration tables
                # are optional -- a dedicated CPG store that never ran the
                # migration genuinely holds zero of them.  Missing mandatory
                # core tables keep the honest -1 sentinel.
                summary[f"node:{label}"] = 0 if label in L2_MIGRATION_NODE_TABLES else -1
        for rel in ALL_REL_TABLES:
            try:
                rows = self._exec(f"MATCH ()-[r:{rel}]->() RETURN count(r)")
                summary[f"rel:{rel}"] = int(rows[0][0]) if rows else 0
            except Exception:
                summary[f"rel:{rel}"] = -1
        return summary

    # ------------------------------------------------------------------
    # PKG-148: additive, idempotent migration of the historical Kuzu
    # CFG / L2 / W1-W10 snapshot universe into LadybugDB.
    # ------------------------------------------------------------------

    def _migration_counts(self) -> Dict[str, int]:
        """count_summary without the receipt bookkeeping table itself."""
        return {key: val for key, val in self.count_summary().items() if key != "node:MigrationReceiptNode"}

    def _existing_keys(self, label: str, key_field: str) -> set[str]:
        rows = self._exec(f"MATCH (n:{label}) RETURN n.{key_field}")
        return {str(row[0]) for row in rows if row[0] is not None}

    def _l2_corpus_digest(self, algorithm: str = "") -> Tuple[str, str, int]:
        """Digest over the complete migrated L2 W-target corpus (reader-verifiable).

        Covers all nine exported Arrow row fields (target, module, protocol,
        defect_class, w_predicate, pattern_id, category, title, relation_hint)
        plus the canonical_finding_key itself, so an enrichment of a display
        field changes the corpus digest exactly like a new target would and
        the reader-side re-verification stays honest.
        """
        rows = self._exec(
            "MATCH (t:L2WTargetNode) "
            "RETURN t.canonical_finding_key, t.w_predicate, t.target, t.defect_class, "
            "t.protocol, t.module, t.pattern_id, t.category, t.title, t.relation_hint "
            "ORDER BY t.canonical_finding_key"
        )
        corpus = [[("" if value is None else str(value)) for value in row] for row in rows]
        digest, algo = _digest_canonical(corpus, algorithm)
        return digest, algo, len(corpus)

    def _l2_effect_snapshot(self) -> Dict[str, Any]:
        """Deterministic Writer/Reader effect queries over the migrated data."""
        distribution: Dict[str, int] = {}
        for w_predicate, count in self._exec(
            "MATCH (t:L2WTargetNode) RETURN t.w_predicate AS w, count(t) AS c ORDER BY w"
        ):
            distribution[str(w_predicate)] = int(count)
        coverage_exact: Dict[str, int] = {}
        coverage_prefix: Dict[str, int] = {}
        lowered = {str(key).lower(): val for key, val in distribution.items()}
        for w_key in CANONICAL_W1_TO_W10_KEYS:
            coverage_exact[w_key] = int(lowered.get(w_key.lower(), 0))
            coverage_prefix[w_key] = 0
        for w_predicate, count in distribution.items():
            upper = str(w_predicate).upper()
            for w_key in CANONICAL_W1_TO_W10_KEYS:
                if upper == w_key or upper.startswith(w_key + "_") or upper.startswith(w_key + ":"):
                    coverage_prefix[w_key] += int(count)
        l2_modules = {
            str(row[0])
            for row in self._exec("MATCH (t:L2WTargetNode) WHERE t.module <> '' RETURN DISTINCT t.module")
        }
        cpg_modules = {
            str(row[0])
            for row in self._exec("MATCH (c:CpgNode) WHERE c.module_id <> '' RETURN DISTINCT c.module_id")
        }
        linked_modules = sorted(l2_modules & cpg_modules)

        def _single_count(query: str) -> int:
            rows = self._exec(query)
            return int(rows[0][0]) if rows else 0

        return {
            "l2_targets_by_w_predicate": distribution,
            "l2_targets_total": sum(distribution.values()),
            "canonical_w_coverage_exact": coverage_exact,
            "canonical_w_coverage_prefix": coverage_prefix,
            "l2_modules_total": len(l2_modules),
            "l2_modules_with_cpg_nodes": len(linked_modules),
            "l2_cpg_linked_modules_sample": linked_modules[:25],
            "cpg_nodes_total": _single_count("MATCH (c:CpgNode) RETURN count(c)"),
            "ast_nodes_total": _single_count("MATCH (a:AstNode) RETURN count(a)"),
            "cfg_blocks_total": _single_count("MATCH (b:CfgBlock) RETURN count(b)"),
            "taint_flows_total": _single_count("MATCH (t:TaintFlow) RETURN count(t)"),
            "taint_source_edges": _single_count("MATCH ()-[r:TAINT_SOURCE_OF]->() RETURN count(r)"),
            "taint_sink_edges": _single_count("MATCH ()-[r:TAINT_SINKS_INTO]->() RETURN count(r)"),
        }

    def _upsert_l2_targets(
        self,
        candidates: List[Tuple[str, Dict[str, str]]],
        *,
        source_revision: str,
        migrated_at: str,
        batch_size: int,
        stats: Dict[str, Any],
        existing_keys: set[str],
    ) -> None:
        """Batch-merge L2 W-target rows keyed by stable canonical_finding_key.

        Deduplication happens twice: in memory across and within the read-only
        sources (first occurrence wins, duplicates are counted) and in the
        graph via MERGE on canonical_finding_key.  Existing rows are never
        overwritten: only still-empty display fields are filled.  CR3: a
        counted duplicate is no longer dropped whole -- its still-empty display
        fields fill the kept first record (same or other source; non-empty
        first values keep precedence), so no row can silently lose fields a
        duplicate carries exclusively.
        """
        if not candidates:
            return
        existing_identity_keys: Dict[Tuple[str, str, str], str] = {}
        if existing_keys:
            for stored_key, w_predicate, target, module in self._exec(
                "MATCH (n:L2WTargetNode) RETURN n.canonical_finding_key, "
                "n.w_predicate, n.target, n.module"
            ):
                if stored_key is None:
                    continue
                identity = _canonical_finding_identity(
                    w_predicate=str(w_predicate or ""),
                    target=str(target or ""),
                    module=str(module or ""),
                )
                existing_identity_keys.setdefault(identity, str(stored_key))
        unique: Dict[str, Dict[str, str]] = {}
        seen_by_source: Dict[str, set[str]] = {}
        for source_kind, row in candidates:
            stats["l2_rows_read"] += 1
            identity = _canonical_finding_identity(
                **{field: row.get(field, "") for field in L2_TARGET_KEY_FIELDS}
            )
            key, _algo = compute_canonical_finding_key(
                **{field: row.get(field, "") for field in L2_TARGET_KEY_FIELDS}
            )
            # Rows written by older builds may carry a blake3 digest.  Resolve
            # them by semantic identity so an optional-wheel change cannot
            # create a second row even when blake3 is no longer importable.
            key = existing_identity_keys.get(identity, key)
            seen = seen_by_source.setdefault(source_kind, set())
            if key in unique:
                # The first hit in source B counts as a cross-source duplicate
                # (an earlier source carried the key); marking the key as seen
                # right here keeps every following hit of the same source
                # correctly counted as an intra-source duplicate.
                if key in seen:
                    stats["l2_duplicates_within_source"] += 1
                else:
                    stats["l2_duplicates_cross_source"] += 1
                seen.add(key)
                # CR3 fix (data loss): fill the kept first record from this
                # duplicate BEFORE the continue.  Only still-empty display
                # fields take the later row's value; every non-empty value of
                # the kept record keeps precedence.  This runs for cross-source
                # and repeated same-source hits alike, so a later row (or a
                # repeated hit of the same source) can no longer silently lose
                # protocol/title/other fields it carries exclusively.
                kept = unique[key]
                for field in L2_ARROW_ROW_FIELDS:
                    if kept.get(field):
                        continue
                    value = str(row.get(field) or "").strip()
                    if value:
                        kept[field] = value
                        stats["l2_duplicates_fields_filled"] += 1
                continue
            seen.add(key)
            record = dict(row)
            record["canonical_finding_key"] = key
            record["source_kind"] = source_kind
            unique[key] = record
        stats["l2_unique_keys"] = len(unique)
        new_keys = [key for key in unique if key not in existing_keys]
        stats["l2_keys_new"] = len(new_keys)
        stats["l2_keys_existing"] = len(unique) - len(new_keys)
        payload = [
            {
                "ck": key,
                "target": record.get("target", ""),
                "module": record.get("module", ""),
                "protocol": record.get("protocol", ""),
                "defect_class": record.get("defect_class", ""),
                "w_predicate": record.get("w_predicate", ""),
                "pattern_id": record.get("pattern_id", ""),
                "category": record.get("category", ""),
                "title": record.get("title", ""),
                "relation_hint": record.get("relation_hint", ""),
                "source_kind": record.get("source_kind", ""),
                "source_revision": source_revision,
                "migrated_at": migrated_at,
            }
            for key, record in unique.items()
        ]
        query = (
            "UNWIND $rows AS row "
            "MERGE (n:L2WTargetNode {canonical_finding_key: row.ck}) "
            "ON CREATE SET n.target = row.target, n.module = row.module, "
            "n.protocol = row.protocol, n.defect_class = row.defect_class, "
            "n.w_predicate = row.w_predicate, n.pattern_id = row.pattern_id, "
            "n.category = row.category, n.title = row.title, "
            "n.relation_hint = row.relation_hint, n.source_kind = row.source_kind, "
            "n.source_revision = row.source_revision, n.migrated_at = row.migrated_at "
            "ON MATCH SET "
            "n.target = CASE WHEN n.target IS NULL OR n.target = '' THEN row.target ELSE n.target END, "
            "n.module = CASE WHEN n.module IS NULL OR n.module = '' THEN row.module ELSE n.module END, "
            "n.protocol = CASE WHEN n.protocol IS NULL OR n.protocol = '' THEN row.protocol ELSE n.protocol END, "
            "n.defect_class = CASE WHEN n.defect_class IS NULL OR n.defect_class = '' THEN row.defect_class ELSE n.defect_class END, "
            "n.w_predicate = CASE WHEN n.w_predicate IS NULL OR n.w_predicate = '' THEN row.w_predicate ELSE n.w_predicate END, "
            "n.pattern_id = CASE WHEN n.pattern_id IS NULL OR n.pattern_id = '' THEN row.pattern_id ELSE n.pattern_id END, "
            "n.category = CASE WHEN n.category IS NULL OR n.category = '' THEN row.category ELSE n.category END, "
            "n.title = CASE WHEN n.title IS NULL OR n.title = '' THEN row.title ELSE n.title END, "
            "n.relation_hint = CASE WHEN n.relation_hint IS NULL OR n.relation_hint = '' THEN row.relation_hint ELSE n.relation_hint END, "
            "n.migrated_at = CASE WHEN n.migrated_at IS NULL OR n.migrated_at = '' THEN row.migrated_at ELSE n.migrated_at END"
        )
        step = max(1, int(batch_size))
        for offset in range(0, len(payload), step):
            self._exec(query, {"rows": payload[offset : offset + step]})

    def _upsert_cpg_export_records(
        self,
        merged_records: Dict[str, Dict[str, Any]],
        *,
        migrated_at: str,
        content_digest: str,
        batch_size: int,
        stats: Dict[str, Any],
        bundle_only_ids: Optional[set[str]] = None,
    ) -> None:
        """Batch-merge historical CpgNode records additively.

        Bool/numeric enrichment fields (is_entry, first_affected, first_fixed,
        is_stale) and real vectors are only written when the node is created;
        on match only still-empty string fields and the cpg_id/node_id +
        protocol/protocol_name mirrors are touched, so no enrichment is ever
        overwritten by defaults.  Historical embeddings fill existing
        all-zero placeholder vectors.

        bundle_only_ids lists cpg_ids that come exclusively from the AST/CFG/CPG
        bundle: their new/existing accounting stays inside the bundle ingest
        stats, so cpg_nodes_new/cpg_nodes_existing keep counting the
        export-side records only.
        """
        if not merged_records:
            return
        existing_ids = self._existing_keys("CpgNode", "cpg_id")
        stored_legacy: Dict[str, Any] = {}
        existing_id_list = sorted(existing_ids.intersection(merged_records))
        chunk = 5000
        for offset in range(0, len(existing_id_list), chunk):
            for cpg_id, legacy_json in self._exec(
                "MATCH (c:CpgNode) WHERE c.cpg_id IN $ids RETURN c.cpg_id, c.legacy_export_json",
                {"ids": existing_id_list[offset : offset + chunk]},
            ):
                stored_legacy[str(cpg_id)] = legacy_json
        payload: List[Dict[str, Any]] = []
        for cpg_id, record in merged_records.items():
            payload.append(
                {
                    "cpg_id": cpg_id,
                    "protocol": str(record.get("protocol") or ""),
                    "module_id": str(record.get("module_id") or ""),
                    "function_name": str(record.get("function_name") or ""),
                    "defect_tags": str(record.get("defect_tags") or ""),
                    "cpg_vec_64": _normalize_vec(record.get("cpg_vec_64"), LADYBUG_VECTOR_DIM_CPG),
                    "content_digest": str(record.get("content_digest") or content_digest),
                    "node_type": str(record.get("node_type") or ""),
                    "is_entry": _coerce_bool_honest(record.get("is_entry")),
                    "first_affected": 0 if record.get("first_affected") is None else int(record["first_affected"]),
                    "first_fixed": -1 if record.get("first_fixed") is None else int(record["first_fixed"]),
                    "is_stale": False if record.get("is_stale") is None else _coerce_bool_honest(record["is_stale"]),
                    "legacy_export_json": _provenance_json(
                        stored_legacy.get(cpg_id),
                        record.get("legacy_sources"),
                        record.get("legacy_export_json"),
                    ),
                    "migrated_at": migrated_at,
                }
            )
        bundle_only_ids = bundle_only_ids or set()
        stats["cpg_nodes_new"] += sum(
            1
            for item in payload
            if item["cpg_id"] not in existing_ids and item["cpg_id"] not in bundle_only_ids
        )
        stats["cpg_nodes_existing"] += sum(
            1
            for item in payload
            if item["cpg_id"] in existing_ids and item["cpg_id"] not in bundle_only_ids
        )
        query = (
            "UNWIND $rows AS row "
            "MERGE (c:CpgNode {cpg_id: row.cpg_id}) "
            "ON CREATE SET c.protocol = row.protocol, c.module_id = row.module_id, "
            "c.function_name = row.function_name, c.defect_tags = row.defect_tags, "
            "c.cpg_vec_64 = row.cpg_vec_64, c.content_digest = row.content_digest, "
            "c.first_affected = row.first_affected, c.first_fixed = row.first_fixed, c.is_stale = row.is_stale, "
            "c.node_id = row.cpg_id, c.protocol_name = row.protocol, "
            "c.node_type = row.node_type, c.is_entry = row.is_entry, "
            "c.legacy_export_json = row.legacy_export_json, c.migrated_at = row.migrated_at "
            "ON MATCH SET c.node_id = row.cpg_id, "
            "c.protocol = CASE WHEN c.protocol IS NULL OR c.protocol = '' THEN row.protocol ELSE c.protocol END, "
            "c.protocol_name = CASE WHEN c.protocol_name IS NULL OR c.protocol_name = '' THEN row.protocol ELSE c.protocol_name END, "
            "c.module_id = CASE WHEN c.module_id IS NULL OR c.module_id = '' THEN row.module_id ELSE c.module_id END, "
            "c.function_name = CASE WHEN c.function_name IS NULL OR c.function_name = '' THEN row.function_name ELSE c.function_name END, "
            "c.node_type = CASE WHEN c.node_type IS NULL OR c.node_type = '' THEN row.node_type ELSE c.node_type END, "
            "c.defect_tags = CASE WHEN c.defect_tags IS NULL OR c.defect_tags = '' THEN row.defect_tags ELSE c.defect_tags END, "
            "c.content_digest = CASE WHEN c.content_digest IS NULL OR c.content_digest = '' THEN row.content_digest ELSE c.content_digest END, "
            "c.legacy_export_json = row.legacy_export_json, "
            "c.migrated_at = CASE WHEN c.migrated_at IS NULL OR c.migrated_at = '' THEN row.migrated_at ELSE c.migrated_at END"
        )
        step = max(1, int(batch_size))
        for offset in range(0, len(payload), step):
            self._exec(query, {"rows": payload[offset : offset + step]})
        incoming_vecs = {item["cpg_id"]: item["cpg_vec_64"] for item in payload}
        fill_candidates = [
            cpg_id
            for cpg_id, vec in incoming_vecs.items()
            if cpg_id in existing_ids and any(float(x) for x in vec)
        ]
        for offset in range(0, len(fill_candidates), chunk):
            for cpg_id, stored_vec in self._exec(
                "MATCH (c:CpgNode) WHERE c.cpg_id IN $ids RETURN c.cpg_id, c.cpg_vec_64",
                {"ids": fill_candidates[offset : offset + chunk]},
            ):
                if any(float(x) for x in (stored_vec or [])):
                    continue
                self._exec(
                    "MATCH (c:CpgNode {cpg_id: $cid}) SET c.cpg_vec_64 = $vec",
                    {"cid": str(cpg_id), "vec": incoming_vecs[str(cpg_id)]},
                )
                stats["cpg_placeholder_vectors_filled"] += 1

    def _link_cpg_export_edges(self, edges: List[Dict[str, Any]], stats: Dict[str, Any]) -> None:
        """Link historical CPG edges (CALLS/ACQUIRES) without inventing endpoints."""
        supported = {
            "CALLS": "CPG_CALLS",
            "CPG_CALLS": "CPG_CALLS",
            "ACQUIRES": "CPG_ACQUIRES",
            "CPG_ACQUIRES": "CPG_ACQUIRES",
        }
        for edge in edges:
            stats["cpg_edges_read"] += 1
            src = str(edge.get("source_node_id") or edge.get("src") or edge.get("from") or "").strip()
            dst = str(edge.get("target_node_id") or edge.get("dst") or edge.get("to") or "").strip()
            rel_type = str(edge.get("edge_type") or edge.get("rel_type") or edge.get("rel") or edge.get("type") or "").strip().upper()
            rel = supported.get(rel_type)
            if rel is None:
                stats["cpg_edges_skipped_unsupported"] += 1
                continue
            if not src or not dst:
                stats["cpg_edges_skipped_missing_endpoint"] += 1
                continue
            found = self._exec(
                "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) RETURN count(*)",
                {"src": src, "dst": dst},
            )
            if not found or int(found[0][0]) < 1:
                stats["cpg_edges_skipped_missing_endpoint"] += 1
                continue
            if rel == "CPG_CALLS":
                variable_name = str(
                    edge.get("variable_name") or edge.get("call_site") or edge.get("call_kind") or ""
                )
                rel_signature = ":CPG_CALLS {variable_name: $vn}" if variable_name else ":CPG_CALLS"
                params = {"src": src, "dst": dst}
                if variable_name:
                    params["vn"] = variable_name
                self._exec(
                    "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                    f"MERGE (a)-[r{rel_signature}]->(b)",
                    params,
                )
            else:
                self._exec(
                    "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                    "MERGE (a)-[r:CPG_ACQUIRES]->(b)",
                    {"src": src, "dst": dst},
                )
            stats["cpg_edges_linked"] += 1

    def _upsert_taint_flows_export(
        self,
        records: List[Dict[str, Any]],
        *,
        migrated_at: str,
        content_digest: str,
        stats: Dict[str, Any],
    ) -> None:
        """Additively upsert historical taint flow NODES (no endpoint edges).

        Endpoint edges are linked separately by _link_taint_export_edges once
        every node source (exports, projection arrow, AST/CFG/CPG bundle) has
        been written, so TaintFlow nodes exist before the bundle links its
        edges and every endpoint comes from whichever source carried it.
        """
        stored_legacy: Dict[str, Any] = {}
        flow_ids = sorted(
            {
                str(record.get("flow_id") or record.get("id") or "").strip()
                for record in records
                if str(record.get("flow_id") or record.get("id") or "").strip()
            }
        )
        for offset in range(0, len(flow_ids), 5000):
            for flow_id, legacy_json in self._exec(
                "MATCH (t:TaintFlow) WHERE t.flow_id IN $ids RETURN t.flow_id, t.legacy_export_json",
                {"ids": flow_ids[offset : offset + 5000]},
            ):
                stored_legacy[str(flow_id)] = legacy_json
        for record in records:
            flow_id = str(record.get("flow_id") or record.get("id") or "").strip()
            if not flow_id:
                stats["taint_flows_skipped_no_id"] += 1
                continue
            stats["taint_flows_read"] += 1
            record_content_digest = str(record.get("content_digest") or "").strip()
            flow: Dict[str, Any] = {
                "flow_id": flow_id,
                "content_digest": record_content_digest or str(content_digest or "").strip(),
            }
            for src_key, dst_key in (
                ("defect_class", "defect_class"),
                ("severity", "severity"),
                ("source", "source"),
                ("source_expr", "source"),
                ("sink", "sink"),
                ("sink_expr", "sink"),
                ("taint_kind", "taint_kind"),
                ("taint_channel", "taint_kind"),
            ):
                value = str(record.get(src_key) or "").strip()
                if value and dst_key not in flow:
                    flow[dst_key] = value
            # CR2: the export upsert is historical-migration context -- purely
            # additive enrichment, never a content refresh.
            self.upsert_taint_flow(flow, _historical_migration=True)
            # Keep the same provenance-array contract as CpgNode: readers can
            # inspect the original export fields without a second JSON decode.
            legacy_json = _provenance_json(stored_legacy.get(flow_id), record)
            stored_legacy[flow_id] = legacy_json
            self._exec(
                "MATCH (t:TaintFlow {flow_id: $fid}) "
                "SET t.legacy_export_json = $lj, "
                "t.migrated_at = CASE WHEN t.migrated_at IS NULL OR t.migrated_at = '' THEN $ma ELSE t.migrated_at END",
                {"fid": flow_id, "lj": legacy_json, "ma": migrated_at},
            )

    def _link_taint_export_edges(self, records: List[Dict[str, Any]], *, stats: Dict[str, Any]) -> None:
        """Link historical taint endpoint edges after every node source exists.

        Runs after the export/projection node upsert, the bundle ingest and the
        JSON export edge linking, so a TAINT_SOURCE_OF/TAINT_SINKS_INTO edge
        never fails just because its endpoint still lived in a source that had
        not been written yet.  Missing endpoints are counted, never invented.
        """
        for record in records:
            flow_id = str(record.get("flow_id") or record.get("id") or "").strip()
            if not flow_id:
                # Already counted as taint_flows_skipped_no_id by the node phase.
                continue
            src_cpg = str(record.get("source_node_id") or record.get("source_cpg_id") or "").strip()
            sink_cpg = str(record.get("sink_node_id") or record.get("sink_cpg_id") or "").strip()
            if not src_cpg or not sink_cpg:
                stats["taint_edges_skipped_missing_endpoint"] += 1
                continue
            found = self._exec(
                "MATCH (s:CpgNode {cpg_id: $s}), (k:CpgNode {cpg_id: $k}), (t:TaintFlow {flow_id: $f}) RETURN count(*)",
                {"s": src_cpg, "k": sink_cpg, "f": flow_id},
            )
            if not found or int(found[0][0]) < 1:
                stats["taint_edges_skipped_missing_endpoint"] += 1
                continue
            self._exec(
                "MATCH (s:CpgNode {cpg_id: $s}), (t:TaintFlow {flow_id: $f}) MERGE (s)-[:TAINT_SOURCE_OF]->(t)",
                {"s": src_cpg, "f": flow_id},
            )
            self._exec(
                "MATCH (t:TaintFlow {flow_id: $f}), (k:CpgNode {cpg_id: $k}) MERGE (t)-[:TAINT_SINKS_INTO]->(k)",
                {"f": flow_id, "k": sink_cpg},
            )
            stats["taint_edges_linked"] += 1

    def migrate_kuzu_l2_w1_w10_snapshot(
        self,
        snapshot_root: Optional[Path | str] = None,
        *,
        source_revision: str = "",
        l2_rows: Optional[Iterable[Dict[str, Any]]] = None,
        l2_arrow_path: Optional[Path | str] = None,
        index_json_path: Optional[Path | str] = None,
        summary_json_path: Optional[Path | str] = None,
        cpg_projection_arrow_path: Optional[Path | str] = None,
        cpg_nodes: Optional[Any] = None,
        cpg_edges: Optional[Any] = None,
        cpg_taint_flows: Optional[Any] = None,
        cpg_bundle: Optional[Dict[str, Any]] = None,
        batch_size: int = 20000,
        receipt_path: Optional[Path | str] = None,
    ) -> Dict[str, Any]:
        """Additively and idempotently migrate the historical Kuzu CFG/L2/W1-W10 data.

        Sources (all read-only, all optional, at least one required):

        * kuzu_l2_w1_w10.arrow (seamless fallback: lbug_l2_w1_w10.arrow) under
          snapshot_root or an explicit l2_arrow_path -- the historical
          Zero-JSON L2 W1..W10 target rows (9 canonical string columns),
        * kuzu_l2_w1_w10_index.json and kuzu_l2_summary.json under
          snapshot_root -- every by_target hint becomes an additional W-target
          row; the historical kuzu node/edge counts, w1_w10_counts and
          corpus_sha256 are preserved verbatim in the receipt,
        * kuzu_cpg_projection.arrow -- the historical CPG nodes including their
          FLOAT[64] embeddings (vectors are applied on node creation and fill
          all-zero placeholder vectors; real vectors are never overwritten),
        * cpg_nodes / cpg_edges / cpg_taint_flows -- historical
          BigQuery/Neo4j/Kuzu-DB JSON export records (lists, id-keyed maps or
          paths to JSON files).  The complete original records are preserved
          in CpgNode.legacy_export_json / TaintFlow.legacy_export_json;
          endpoint-missing edges and flows are counted, never invented,
        * cpg_bundle -- a canonical _extract_ast_cfg_cpg_bundle dict
          (AST/CFG/CPG parity forms), ingested through ingest_movy_repo_graph
          so AST_CHILD/CFG_NEXT/DATA_DEP/CPG_CALLS/CPG_ACQUIRES/TAINT edges
          keep their proven PKG-145 semantics,
        * l2_rows -- inline W-target rows (programmatic use).

        Deduplication and enrichment preservation:

        * L2 W-targets are merged on canonical_finding_key (stable SHA-256,
          identity = (w_predicate, target, module)).  Historical blake3 keys
          are recognized through their stored semantic identity.  Duplicates
          within and across sources are counted and field-merged: the kept
          first record keeps every non-empty value and takes still-empty
          display fields from later duplicate rows (same or other source);
          existing rows are never overwritten -- only still-empty display
          fields are filled.
        * CpgNode/TaintFlow merges never overwrite Bool/numeric enrichment
          fields (is_entry, first_affected, first_fixed, is_stale), real
          vectors, non-empty defect_tags or content_digest generation
          bindings; empty fields are filled additively.  Their provenance
          arrays are merged and canonically deduplicated across migrations.

        The returned receipt (also persisted in MigrationReceiptNode and, with
        receipt_path, atomically published as JSON) records the per-source
        SHA-256 provenance, before/after node+edge counts, the migrated L2
        corpus digest and deterministic effect queries; a fresh read-only
        connection verifies it via read_migration_receipt
        (Writer -> Reader -> Effect).  Every successful write advances
        receipt_seq monotonically (the content-bound receipt_id may stay
        identical), so the default read_migration_receipt always resolves the
        last written state.  Batching keeps >100k-node snapshots practical
        (batch_size rows per UNWIND MERGE).
        """
        if self.read_only:
            raise RuntimeError("migrate_kuzu_l2_w1_w10_snapshot requires the active single writer")
        root = Path(snapshot_root) if snapshot_root is not None else None

        def _resolve(*candidates: Optional[Path | str]) -> Optional[Path]:
            for candidate in candidates:
                if candidate is None:
                    continue
                path = Path(candidate)
                if path.is_file():
                    return path
            return None

        arrow_path = _resolve(
            l2_arrow_path,
            None if root is None else root / L2_MIGRATION_ARROW_CANDIDATES[0],
            None if root is None else root / L2_MIGRATION_ARROW_CANDIDATES[1],
        )
        index_path = _resolve(index_json_path, None if root is None else root / "kuzu_l2_w1_w10_index.json")
        summary_path = _resolve(summary_json_path, None if root is None else root / "kuzu_l2_summary.json")
        projection_path = _resolve(cpg_projection_arrow_path, None if root is None else root / "kuzu_cpg_projection.arrow")

        def _file_meta(path: Path, kind: str, rows: int, raw: bytes) -> Dict[str, Any]:
            # CR3 fix (provenance): the digest is computed from the very bytes
            # that were imported.  _file_meta never re-reads the publisher's
            # file, so an atomic replacement between two reads can no longer
            # bind the receipt to bytes that were never imported.
            digest = hashlib.sha256(raw).hexdigest()
            return {
                "kind": kind,
                "path": str(path),
                "bytes": len(raw),
                "sha256": digest,
                "content_sha256": digest,
                "rows": int(rows),
            }

        sources_meta: Dict[str, Any] = {}
        source_summary: Dict[str, Any] = {}
        l2_candidates: List[Tuple[str, Dict[str, str]]] = []
        cpg_records: List[Tuple[str, Dict[str, Any]]] = []
        edge_records: List[Dict[str, Any]] = []
        taint_records: List[Dict[str, Any]] = []

        if arrow_path is not None:
            # CR3 fix (provenance): ONE single immutable byte read feeds both
            # the imported rows and the content digest.
            arrow_raw = arrow_path.read_bytes()
            arrow_rows = _read_arrow_ipc_rows(arrow_raw)
            for row in arrow_rows:
                l2_candidates.append(("kuzu_l2_w1_w10_arrow", _normalize_l2_target_row(row)))
            sources_meta["l2_arrow"] = _file_meta(arrow_path, "arrow_ipc", len(arrow_rows), arrow_raw)

        if index_path is not None:
            # CR3 fix (provenance): ONE single immutable byte read feeds both
            # the imported rows and the content digest.
            index_raw = index_path.read_bytes()
            index_obj = _load_json_any(index_raw)
            index_rows, index_stats = _l2_rows_from_index(index_obj)
            for row in index_rows:
                l2_candidates.append(("kuzu_l2_w1_w10_index", row))
            for key, value in index_stats.items():
                if value is not None and key not in source_summary:
                    source_summary[key] = value
            sources_meta["l2_index_json"] = _file_meta(
                index_path, "kuzu_l2_w1_w10_index_json", len(index_rows), index_raw
            )

        if summary_path is not None:
            # CR3 fix (provenance): ONE single immutable byte read feeds both
            # the imported summary and the content digest.
            summary_raw = summary_path.read_bytes()
            summary_obj = _load_json_any(summary_raw)
            if isinstance(summary_obj, dict):
                counts_block = summary_obj.get("counts") if isinstance(summary_obj.get("counts"), dict) else {}
                by_table = counts_block.get("by_table") if isinstance(counts_block.get("by_table"), dict) else {}
                for key, value in (
                    (
                        "kuzu_nodes",
                        summary_obj.get("kuzu_nodes") if summary_obj.get("kuzu_nodes") is not None else counts_block.get("nodes"),
                    ),
                    (
                        "kuzu_edges",
                        summary_obj.get("kuzu_edges") if summary_obj.get("kuzu_edges") is not None else counts_block.get("edges"),
                    ),
                    ("w1_w10_counts", summary_obj.get("w1_w10_counts")),
                    ("corpus_sha256", summary_obj.get("corpus_sha256")),
                    ("kuzu_table_counts", by_table if by_table else None),
                ):
                    if value is not None and key not in source_summary:
                        source_summary[key] = value
            sources_meta["l2_summary_json"] = _file_meta(summary_path, "kuzu_l2_summary_json", 0, summary_raw)

        if projection_path is not None:
            # CR3 fix (provenance): ONE single immutable byte read feeds both
            # the imported projection rows and the content digest.
            projection_raw = projection_path.read_bytes()
            projection_rows = _read_arrow_ipc_rows(projection_raw)
            applied = 0
            for row in projection_rows:
                record = _cpg_record_from_projection_row(row)
                if record["cpg_id"]:
                    cpg_records.append(("kuzu_cpg_projection_arrow", record))
                    applied += 1
            sources_meta["cpg_projection_arrow"] = _file_meta(
                projection_path, "arrow_ipc", applied, projection_raw
            )

        if cpg_nodes is not None:
            cpg_nodes_payload = _load_json_any(cpg_nodes)
            node_records = _records_from_any(cpg_nodes_payload, "node_id")
            applied = 0
            skipped_no_id = 0
            for record in node_records:
                canonical = _cpg_record_from_json_export(record)
                if canonical["cpg_id"]:
                    cpg_records.append(("json_export", canonical))
                    applied += 1
                else:
                    skipped_no_id += 1
            sources_meta["cpg_nodes"] = {
                "kind": "json_export",
                "rows": applied,
                "content_sha256": _digest_canonical(cpg_nodes_payload, "sha256")[0],
            }
        else:
            skipped_no_id = 0

        if cpg_edges is not None:
            cpg_edges_payload = _load_json_any(cpg_edges)
            edge_records = _records_from_any(cpg_edges_payload, "edge_id")
            sources_meta["cpg_edges"] = {
                "kind": "json_export",
                "rows": len(edge_records),
                "content_sha256": _digest_canonical(cpg_edges_payload, "sha256")[0],
            }

        if cpg_taint_flows is not None:
            cpg_taint_payload = _load_json_any(cpg_taint_flows)
            taint_records = _records_from_any(cpg_taint_payload, "flow_id")
            sources_meta["cpg_taint_flows"] = {
                "kind": "json_export",
                "rows": len(taint_records),
                "content_sha256": _digest_canonical(cpg_taint_payload, "sha256")[0],
            }

        inline_rows = list(l2_rows) if l2_rows is not None else []
        if inline_rows:
            normalized_inline = [_normalize_l2_target_row(row) for row in inline_rows]
            for row in normalized_inline:
                l2_candidates.append(("inline_l2_rows", row))
            sources_meta["inline_l2_rows"] = {
                "kind": "inline",
                "rows": len(inline_rows),
                "content_sha256": _digest_canonical(normalized_inline, "sha256")[0],
            }

        if cpg_bundle:
            bundle_count = sum(len(v) for v in cpg_bundle.values() if isinstance(v, (list, dict)))
            sources_meta["cpg_bundle"] = {
                "kind": "ast_cfg_cpg_bundle",
                "rows": bundle_count,
                "content_sha256": _digest_canonical(cpg_bundle, "sha256")[0],
            }

        if not l2_candidates and not cpg_records and not edge_records and not taint_records and not cpg_bundle:
            return {
                "status": "NO_SOURCES",
                "source_revision": str(source_revision or ""),
                "sources": sources_meta,
            }

        # PKG-148 schema isolation: the L2/migration tables are created only
        # here, inside the migration context that actually writes them --
        # never by a plain CPG writer on the dedicated store.
        self._ensure_l2_migration_tables()
        migrated_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        effective_revision = str(source_revision or "").strip()
        before_counts = self._migration_counts()
        bundle_stats: Optional[Dict[str, Any]] = None
        if cpg_bundle and not effective_revision:
            effective_revision = _digest_canonical(cpg_bundle)[0]

        stats: Dict[str, Any] = {
            "l2_rows_read": 0,
            "l2_duplicates_within_source": 0,
            "l2_duplicates_cross_source": 0,
            "l2_duplicates_fields_filled": 0,
            "l2_unique_keys": 0,
            "l2_keys_new": 0,
            "l2_keys_existing": 0,
            "cpg_export_records_read": 0,
            "cpg_export_records_skipped_no_id": skipped_no_id,
            "cpg_bundle_records_read": 0,
            "cpg_bundle_records_merged": 0,
            "cpg_nodes_new": 0,
            "cpg_nodes_existing": 0,
            "cpg_placeholder_vectors_filled": 0,
            "cpg_edges_read": 0,
            "cpg_edges_linked": 0,
            "cpg_edges_skipped_missing_endpoint": 0,
            "cpg_edges_skipped_unsupported": 0,
            "taint_flows_read": 0,
            "taint_flows_skipped_no_id": 0,
            "taint_flows_new": 0,
            "taint_flows_existing": 0,
            "taint_edges_linked": 0,
            "taint_edges_skipped_missing_endpoint": 0,
            "source_revision": effective_revision,
            "sources_used": sorted(sources_meta.keys()),
        }
        existing_l2_keys = self._existing_keys("L2WTargetNode", "canonical_finding_key")
        self._upsert_l2_targets(
            l2_candidates,
            source_revision=effective_revision,
            migrated_at=migrated_at,
            batch_size=batch_size,
            stats=stats,
            existing_keys=existing_l2_keys,
        )
        merged_cpg: Dict[str, Dict[str, Any]] = {}
        for source_kind, record in cpg_records:
            cpg_id = record["cpg_id"]
            stats["cpg_export_records_read"] += 1
            prior = merged_cpg.get(cpg_id)
            if prior is None:
                merged_cpg[cpg_id] = record
            else:
                merged_cpg[cpg_id] = _merge_cpg_records(prior, record)
        # CR fix: Arrow/projection/JSON-export records AND the bundle's CPG
        # records are merged into ONE combined record per cpg_id BEFORE any
        # upsert, so missing-vs-explicit values (is_entry, first_affected /
        # first_fixed, is_stale), zero vs real vectors and the merged
        # provenance are decided once -- instead of sequential upserts where
        # an earlier source's defaults block a later source's real values.
        bundle_cpg_ids: set[str] = set()
        if cpg_bundle:
            for bundle_raw in _records_from_any(cpg_bundle.get("cpg_nodes"), "node_id"):
                bundle_record = _cpg_record_from_json_export(bundle_raw)
                if not bundle_record["cpg_id"]:
                    continue
                stats["cpg_bundle_records_read"] += 1
                bundle_cpg_ids.add(bundle_record["cpg_id"])
                prior = merged_cpg.get(bundle_record["cpg_id"])
                if prior is None:
                    merged_cpg[bundle_record["cpg_id"]] = bundle_record
                else:
                    merged_cpg[bundle_record["cpg_id"]] = _merge_cpg_records(prior, bundle_record)
                    stats["cpg_bundle_records_merged"] += 1
        # Records that come ONLY from the bundle keep their new/existing
        # accounting inside the bundle ingest; ids carried by both an export
        # source and the bundle count as export-side records.
        bundle_only_ids = bundle_cpg_ids - {record["cpg_id"] for _, record in cpg_records}
        if merged_cpg:
            self._upsert_cpg_export_records(
                merged_cpg,
                migrated_at=migrated_at,
                content_digest=effective_revision,
                batch_size=batch_size,
                stats=stats,
                bundle_only_ids=bundle_only_ids,
            )
        # CR fix (order): TaintFlow NODES from the JSON export sources are
        # written BEFORE the bundle ingest links its edges, and the export
        # endpoint edges are linked only AFTER the bundle ingest -- endpoints
        # from all sources (exports, projection, bundle) exist before any
        # edge phase runs, in either direction.
        if taint_records:
            existing_flow_ids = self._existing_keys("TaintFlow", "flow_id")
            def _flow_id_of(rec: Dict[str, Any]) -> str:
                return str(rec.get("flow_id") or rec.get("id") or "").strip()
            stats["taint_flows_new"] = sum(
                1 for rec in taint_records if _flow_id_of(rec) and _flow_id_of(rec) not in existing_flow_ids
            )
            stats["taint_flows_existing"] = sum(
                1 for rec in taint_records if _flow_id_of(rec) and _flow_id_of(rec) in existing_flow_ids
            )
            self._upsert_taint_flows_export(
                taint_records,
                migrated_at=migrated_at,
                content_digest=effective_revision,
                stats=stats,
            )
        if cpg_bundle:
            # CR2 fix (bundle ingest): the bundle's ORIGINAL cpg_nodes must not
            # reach upsert_cpg_node a second time.  Every bundle cpg record was
            # already normalized, merged with the other historical sources and
            # written by _upsert_cpg_export_records, so the bundle ingest
            # receives exactly those normalized merged records (its
            # cpg_nodes_ingested accounting keeps counting them) while the
            # AST/CFG/taint nodes and every edge phase continue unchanged.
            bundle_cpg_records = {
                cpg_id: merged_cpg[cpg_id]
                for cpg_id in sorted(bundle_cpg_ids)
                if cpg_id in merged_cpg
            }
            bundle_stats = self.ingest_movy_repo_graph(
                source_generation=effective_revision,
                cpg_nodes=bundle_cpg_records,
                ast_nodes=cpg_bundle.get("ast_nodes"),
                cfg_blocks=cpg_bundle.get("cfg_blocks"),
                taint_flows=cpg_bundle.get("taint_flows"),
                ast_child_edges=cpg_bundle.get("ast_child_edges"),
                cfg_next_edges=cpg_bundle.get("cfg_next_edges"),
                data_dep_edges=cpg_bundle.get("data_dep_edges"),
                calls_cpg_edges=cpg_bundle.get("calls_cpg_edges") or cpg_bundle.get("cpg_calls_edges"),
                acquires_edges=cpg_bundle.get("acquires_edges") or cpg_bundle.get("cpg_acquires_edges"),
                taint_reaches_edges=cpg_bundle.get("taint_reaches_edges"),
                _historical_migration=True,
            )
        if edge_records:
            self._link_cpg_export_edges(edge_records, stats)
        if taint_records:
            self._link_taint_export_edges(taint_records, stats=stats)
        after_counts = self._migration_counts()
        corpus_digest, digest_algo, l2_total = self._l2_corpus_digest()
        effect = self._l2_effect_snapshot()
        receipt_prior_count = self.count_summary().get("node:MigrationReceiptNode", 0)
        receipt_core: Dict[str, Any] = {
            "migration_kind": L2_MIGRATION_KIND,
            "source_revision": effective_revision,
            "digest_algorithm": digest_algo,
            "key_fields": list(L2_TARGET_KEY_FIELDS),
            "sources": sources_meta,
            "source_summary": source_summary,
            "stats": stats,
            "bundle_ingest_stats": bundle_stats,
            "before_counts": before_counts,
            "after_counts": after_counts,
            "receipt_nodes_prior": receipt_prior_count,
            "l2_corpus_digest": corpus_digest,
            "l2_targets_total": l2_total,
            "w_predicate_distribution": effect["l2_targets_by_w_predicate"],
            "canonical_w_coverage": effect["canonical_w_coverage_prefix"],
            "effect": effect,
        }
        # CR fix: the receipt id binds to the CONTENT digests of every
        # migration source (not to paths, byte sizes or row counts), so
        # re-migrating the same sources -- from any location -- yields the
        # same receipt id and MERGEs onto the existing receipt: identical
        # sources stay idempotent.
        source_content_sha256 = {
            str(name): str((meta or {}).get("content_sha256") or "")
            for name, meta in sources_meta.items()
        }
        receipt_id, _rid_algo = _digest_canonical(
            {
                "migration_kind": receipt_core["migration_kind"],
                "source_revision": receipt_core["source_revision"],
                "source_content_sha256": source_content_sha256,
                "l2_corpus_digest": corpus_digest,
            }
        )
        receipt: Dict[str, Any] = dict(receipt_core)
        receipt["receipt_id"] = receipt_id
        receipt["status"] = "MIGRATED_L2_W1_W10_OK"
        receipt["written_at"] = migrated_at
        # CR2 fix (receipt_seq): EVERY successful migration write advances the
        # sequence number monotonically.  Re-writing the same content-bound
        # receipt_id MERGEs onto the existing receipt node, but reusing its
        # stored seq would leave an older sibling receipt that was written in
        # between as the ORDER BY receipt_seq DESC winner -- so the default
        # read_migration_receipt would return a stale state as "latest".
        seq_rows = self._exec("MATCH (m:MigrationReceiptNode) RETURN m.receipt_seq")
        seq_values = [int(row[0]) for row in seq_rows if row[0] is not None]
        receipt_seq = (max(seq_values) + 1) if seq_values else 1
        receipt["receipt_seq"] = receipt_seq
        digest_input = {k: v for k, v in receipt.items() if k not in MIGRATION_RECEIPT_DIGEST_EXCLUDED_FIELDS}
        receipt["receipt_digest"], _dig_algo = _digest_canonical(digest_input, digest_algo)
        self._exec(
            """MERGE (m:MigrationReceiptNode {receipt_id: $rid})
               ON CREATE SET m.receipt_seq = $seq, m.migration_kind = $kind,
                   m.source_revision = $srev, m.digest_algorithm = $algo,
                   m.written_at = $ts, m.receipt_digest = $dig, m.receipt_json = $json
               ON MATCH SET m.receipt_seq = $seq, m.written_at = $ts,
                   m.receipt_digest = $dig, m.receipt_json = $json""",
            {
                "rid": receipt_id,
                "seq": receipt_seq,
                "kind": L2_MIGRATION_KIND,
                "srev": effective_revision,
                "algo": digest_algo,
                "ts": receipt["written_at"],
                "dig": receipt["receipt_digest"],
                "json": json.dumps(receipt, sort_keys=True, separators=(",", ":"), default=str),
            },
        )
        if receipt_path is not None:
            _atomic_write_bytes(
                Path(receipt_path),
                (json.dumps(receipt, sort_keys=True, indent=2, default=str) + "\n").encode("utf-8"),
            )
        return receipt

    def read_migration_receipt(self, receipt_id: Optional[str] = None) -> Dict[str, Any]:
        """Reader side of the PKG-148 Writer->Reader->Effect migration receipt.

        Re-opens the persisted receipt (default: the latest by receipt_seq)
        and independently re-verifies it against the live graph from a fresh,
        typically read-only connection:

        * receipt_digest -- integrity of the stored receipt document,
        * l2_corpus_digest -- the migrated L2 W-target corpus is unchanged,
        * after_counts -- every node/relation count still matches,
        * effect -- the deterministic effect queries return the same rows.

        The verdict is honest: READER_RECEIPT_VERIFIED only when all four
        checks pass, READER_RECEIPT_MISMATCH (with per-check details)
        otherwise.  Never raises on a mismatch.
        """
        try:
            if receipt_id:
                rows = self._exec(
                    "MATCH (m:MigrationReceiptNode {receipt_id: $rid}) "
                    "RETURN m.receipt_id, m.receipt_json, m.receipt_digest, m.digest_algorithm, m.written_at, m.receipt_seq",
                    {"rid": str(receipt_id)},
                )
            else:
                rows = self._exec(
                    "MATCH (m:MigrationReceiptNode) "
                    "RETURN m.receipt_id, m.receipt_json, m.receipt_digest, m.digest_algorithm, m.written_at, m.receipt_seq "
                    "ORDER BY m.receipt_seq DESC"
                )
        except Exception:
            return {
                "mode": "READER_RECEIPT_MISSING",
                "receipt_id": str(receipt_id or ""),
                "verified": False,
            }
        if not rows:
            return {
                "mode": "READER_RECEIPT_MISSING",
                "receipt_id": str(receipt_id or ""),
                "verified": False,
            }
        top = rows[0]
        rid = str(top[0])
        receipt_json = str(top[1] or "")
        stored_digest = str(top[2] or "")
        digest_algorithm = str(top[3] or "")
        written_at = str(top[4] or "")
        receipt_seq = top[5]
        try:
            stored_receipt = json.loads(receipt_json)
        except Exception:
            stored_receipt = None
        if not isinstance(stored_receipt, dict):
            return {"mode": "READER_RECEIPT_CORRUPT", "receipt_id": rid, "verified": False}
        algorithm = str(stored_receipt.get("digest_algorithm") or digest_algorithm or "")
        if algorithm not in ("blake3", "sha256"):
            algorithm = "sha256"
        checks: Dict[str, bool] = {
            "receipt_digest": False,
            "l2_corpus_digest": False,
            "after_counts": False,
            "effect": False,
        }
        digest_errors: List[str] = []
        live_digest = ""
        live_total = 0
        live_counts: Dict[str, int] = {}
        live_effect: Dict[str, Any] = {}
        try:
            recomputed_digest, _algo = _digest_canonical(
                {k: v for k, v in stored_receipt.items() if k not in MIGRATION_RECEIPT_DIGEST_EXCLUDED_FIELDS},
                algorithm,
            )
            checks["receipt_digest"] = recomputed_digest == stored_digest
            live_digest, _live_algo, live_total = self._l2_corpus_digest(algorithm)
            checks["l2_corpus_digest"] = (
                live_digest == str(stored_receipt.get("l2_corpus_digest") or "")
                # Zero is a valid empty-L2 migration result; ``or -1``
                # would falsely reject an otherwise exact reader receipt.
                and live_total == int(
                    stored_receipt.get("l2_targets_total")
                    if stored_receipt.get("l2_targets_total") is not None
                    else -1
                )
            )
            live_counts = self._migration_counts()
            checks["after_counts"] = live_counts == stored_receipt.get("after_counts")
            live_effect = self._l2_effect_snapshot()
            checks["effect"] = live_effect == stored_receipt.get("effect")
        except Exception as exc:
            digest_errors.append(f"{type(exc).__name__}:{str(exc)[:120]}")
        verified = all(checks.values()) and not digest_errors
        stored_counts = stored_receipt.get("after_counts") or {}
        count_mismatches = sorted(
            key
            for key in set(live_counts) | set(stored_counts)
            if live_counts.get(key) != stored_counts.get(key)
        )
        return {
            "mode": "READER_RECEIPT_VERIFIED" if verified else "READER_RECEIPT_MISMATCH",
            "receipt_id": rid,
            "receipt_seq": int(receipt_seq) if receipt_seq is not None else None,
            "written_at": written_at,
            "verified": verified,
            "checks": checks,
            "digest_errors": digest_errors,
            "count_mismatches": count_mismatches,
            "writer": {
                "l2_corpus_digest": stored_receipt.get("l2_corpus_digest"),
                "l2_targets_total": stored_receipt.get("l2_targets_total"),
                "counts": stored_receipt.get("after_counts"),
                "effect": stored_receipt.get("effect"),
            },
            "reader": {
                "l2_corpus_digest": live_digest,
                "l2_targets_total": live_total,
                "counts": live_counts,
                "effect": live_effect,
            },
            "receipt": stored_receipt,
        }

    def export_l2_arrow_ipc(
        self,
        ipc_root: Path | str,
        *,
        extra_rows: Optional[Iterable[Dict[str, str]]] = None,
        mirror_legacy_kuzu_name: bool = True,
    ) -> Dict[str, Any]:
        """Atomically publish Zero-JSON Arrow IPC v2 stream for rust_controller/kuzu_cache.rs.

        PKG-148: migrated L2WTargetNode rows are published alongside the
        CpgNode and WCOJ rows so the Zero-JSON hot path carries the complete
        historical W1..W10 target universe after a migration.
        """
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
        # PKG-148 schema isolation: a store without the additive L2 migration
        # table (e.g. a dedicated CPG store that never ran the migration)
        # publishes no migrated W-rows -- exactly the pre-PKG-148 projection.
        l2w_target_rows = (
            self._exec(
                "MATCH (w:L2WTargetNode) RETURN w.target, w.module, w.protocol, w.defect_class, "
                "w.w_predicate, w.pattern_id, w.category, w.title, w.relation_hint"
            )
            if self._table_columns("L2WTargetNode")
            else []
        )
        for w in l2w_target_rows:
            target = str(w[0] or "")
            rows.append(
                {
                    "target": target,
                    "module": str(w[1] or ""),
                    "protocol": str(w[2] or ""),
                    "defect_class": str(w[3] or ""),
                    "w_predicate": str(w[4] or ""),
                    "pattern_id": str(w[5] or ""),
                    "category": str(w[6] or "") or "kuzu_l2_migration",
                    "title": str(w[7] or "") or target,
                    "relation_hint": str(w[8] or "") or "L2WTargetNode",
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
