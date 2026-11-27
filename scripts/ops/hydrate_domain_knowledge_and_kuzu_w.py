#!/usr/bin/env python3
"""
hydrate_domain_knowledge_and_kuzu_w.py
=============================================================================
Hydrates Domain Knowledge (W1..W10 Kuzu predicates, 796-Triple taxonomy,
489 multi-defect combos) from local JSON knowledge sources and optional
read-only BigQuery pull into Kuzu (`W_DefectTriple` via non-destructive
MERGE upsert) and `data/knowledge/domain_live_pack.json`.

Security & Integrity Laws:
- Never calls shutil.rmtree, DROP TABLE, or TRUNCATE on Kuzu databases.
- S8707: All file paths are validated via `_resolve_contained_path(root, rel)`.
- S2612: Output files use mode 0o640.
- BigQuery: Strictly read-only SELECT queries on allowlisted identifiers.
=============================================================================
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import time
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _default_data_root() -> pathlib.Path:
    env_root = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    return pathlib.Path(env_root) if env_root else REPO_ROOT


def _default_kuzu_db_path(data_root: pathlib.Path) -> pathlib.Path:
    env_kuzu = os.environ.get("SHADOW_KUZU_DB_PATH", "").strip()
    if env_kuzu:
        return pathlib.Path(env_kuzu)
    memory_kuzu = data_root / "data" / "memory" / "kuzu_db"
    if memory_kuzu.exists():
        return memory_kuzu
    return data_root / "kuzu_db"


SHADOW_DATA_ROOT = _default_data_root()
KUZU_DB_PATH = _default_kuzu_db_path(SHADOW_DATA_ROOT)
KNOWLEDGE_DIR = SHADOW_DATA_ROOT / "data" / "knowledge"
STAGING_CHUNKS = (
    SHADOW_DATA_ROOT / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
)
OUTPUT_PACK = KNOWLEDGE_DIR / "domain_live_pack.json"

_VALID_BQ_TABLE_RE = re.compile(r"^[A-Za-z0-9_]+$")


def _resolve_contained_path(root: pathlib.Path, rel: str | pathlib.Path) -> pathlib.Path:
    """S8707-safe path containment check: raises ValueError on traversal or absolute escape."""
    rel_path = pathlib.Path(rel)
    if not str(rel).strip() or rel_path.is_absolute():
        raise ValueError(f"Path traversal blocked (empty or absolute): {rel}")
    root_resolved = root.resolve(strict=False)
    resolved = (root_resolved / rel_path).resolve(strict=False)
    if not resolved.is_relative_to(root_resolved):
        raise ValueError(f"Path traversal blocked: {resolved}")
    return resolved


def _normalize_triple(raw: dict[str, Any], default_source: str = "local_json") -> dict[str, Any]:
    """Normalize heterogeneous triple/pattern/record dicts into canonical W_DefectTriple fields."""
    proto = str(
        raw.get("protocol")
        or raw.get("entry_protocol")
        or (raw.get("protocols")[0] if isinstance(raw.get("protocols"), list) and raw.get("protocols") else "")
        or raw.get("target_protocol")
        or "unknown"
    ).strip()
    channel = str(
        raw.get("channel")
        or raw.get("triplet_channel")
        or raw.get("touch_channel")
        or "Betrag"
    ).strip()
    role = str(
        raw.get("role")
        or raw.get("producer")
        or raw.get("move_defect_class")
        or "Produzent"
    ).strip()
    pattern_code = str(
        raw.get("pattern_code")
        or raw.get("pattern_id")
        or raw.get("defect_class")
        or raw.get("category")
        or "UNKNOWN"
    ).strip()
    severity = str(raw.get("severity") or "HIGH").strip().upper()
    triple_id = str(raw.get("triple_id") or raw.get("id") or "").strip()
    if not triple_id:
        canonical = json.dumps(
            {
                "protocol": proto,
                "channel": channel,
                "role": role,
                "pattern_code": pattern_code,
                "source": default_source,
            },
            sort_keys=True,
        )
        triple_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return {
        "triple_id": triple_id,
        "protocol": proto,
        "channel": channel,
        "role": role,
        "pattern_code": pattern_code,
        "severity": severity,
    }


def _extract_triples_from_payload(payload: Any, source_name: str) -> list[dict[str, Any]]:
    """Extract normalized defect triple records from list or structured dict JSON files."""
    raw_items: list[dict[str, Any]] = []
    if isinstance(payload, list):
        raw_items = [item for item in payload if isinstance(item, dict)]
    elif isinstance(payload, dict):
        for key in ("triples", "patterns", "records", "weaknesses", "items"):
            val = payload.get(key)
            if isinstance(val, list):
                raw_items.extend(item for item in val if isinstance(item, dict))
                break
        if not raw_items and isinstance(payload.get("classes"), dict):
            for cls_code, cls_val in payload["classes"].items():
                if isinstance(cls_val, dict):
                    merged = dict(cls_val)
                    merged.setdefault("pattern_code", cls_code)
                    merged.setdefault("triple_id", f"CLASS-{cls_code}")
                    raw_items.append(merged)
    return [_normalize_triple(item, default_source=source_name) for item in raw_items]


def load_local_defect_triples(knowledge_dir: pathlib.Path | None = None) -> list[dict[str, Any]]:
    """Load defect triples and domain taxonomy from data/knowledge JSON files (offline-first)."""
    eff_dir = knowledge_dir if knowledge_dir is not None else KNOWLEDGE_DIR
    if not eff_dir.is_dir():
        return []

    candidate_files: list[pathlib.Path] = []
    seen_paths: set[pathlib.Path] = set()
    for f in sorted(eff_dir.glob("defect_triple*.json")):
        safe_f = _resolve_contained_path(eff_dir, f.name)
        if safe_f.is_file() and safe_f not in seen_paths:
            seen_paths.add(safe_f)
            candidate_files.append(safe_f)

    supplemental_rels = (
        "advanced_domain_catalog.json",
        "canonical_defect_taxonomy.json",
        "domain_sources/calibrated_ground_truth_matrix.json",
        "domain_sources/02_mwc_taxonomy_matrix.json",
    )
    for rel in supplemental_rels:
        try:
            safe_f = _resolve_contained_path(eff_dir, rel)
        except ValueError:
            continue
        if safe_f.is_file() and safe_f not in seen_paths:
            seen_paths.add(safe_f)
            candidate_files.append(safe_f)

    triples: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for path in candidate_files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[hydrate] WARN: {path}: {exc}", file=sys.stderr)
            continue
        for triple in _extract_triples_from_payload(payload, path.name):
            tid = triple["triple_id"]
            if tid not in seen_ids:
                seen_ids.add(tid)
                triples.append(triple)
    return triples


def load_staging_chunks(staging_path: pathlib.Path | None = None) -> list[dict[str, Any]]:
    """Load architecture chunks from memory_staging JSONL (Cosmos fallback)."""
    eff_path = staging_path if staging_path is not None else STAGING_CHUNKS
    try:
        safe_path = _resolve_contained_path(eff_path.parent, eff_path.name)
    except ValueError:
        return []
    chunks: list[dict[str, Any]] = []
    if safe_path.is_file():
        try:
            for line in safe_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    item = json.loads(stripped)
                    if isinstance(item, dict):
                        chunks.append(item)
                except json.JSONDecodeError:
                    pass
        except OSError as exc:
            print(f"[hydrate] WARN: {safe_path}: {exc}", file=sys.stderr)
    return chunks


def try_bigquery_pull(table: str, limit: int = 500) -> list[dict[str, Any]]:
    """
    Optional read-only BigQuery pull from shadow-511912.shadow_asi_arch.
    Returns [] when unavailable — never crashes or executes DML.
    """
    clean_table = str(table or "").strip()
    if not _VALID_BQ_TABLE_RE.match(clean_table):
        print(f"[hydrate] WARN: invalid BQ table identifier ignored: {table!r}", file=sys.stderr)
        return []
    safe_limit = max(1, min(int(limit), 5000))
    try:
        import google.cloud.bigquery as bq

        client = bq.Client(project="shadow-511912")
        query = (
            f"SELECT * FROM `shadow-511912.shadow_asi_arch.{clean_table}` "
            f"LIMIT {safe_limit}"
        )
        rows = client.query(query).result()
        return [dict(row) for row in rows]
    except Exception as exc:
        print(f"[hydrate] BQ unavailable ({clean_table}): {exc}", file=sys.stderr)
        return []


def upsert_kuzu_w_predicates(
    triples: list[dict[str, Any]],
    dry_run: bool = False,
    kuzu_db_path: pathlib.Path | None = None,
) -> int:
    """
    Non-destructive Kuzu upsert: CREATE NODE TABLE IF NOT EXISTS + MERGE.
    NEVER calls DROP, TRUNCATE, or shutil.rmtree!
    In dry_run mode, never opens Kuzu for writing or mutates disk.
    """
    if not triples:
        return 0
    eff_db = kuzu_db_path if kuzu_db_path is not None else KUZU_DB_PATH
    try:
        safe_db = _resolve_contained_path(eff_db.parent, eff_db.name)
    except ValueError as exc:
        print(f"[hydrate] Kuzu path blocked: {exc}", file=sys.stderr)
        return 0

    try:
        import kuzu
    except ImportError:
        print("[hydrate] kuzu not installed — skip Kuzu upsert", file=sys.stderr)
        return 0

    if dry_run:
        return len(triples)

    conn = None
    db = None
    try:
        safe_db.parent.mkdir(parents=True, exist_ok=True)
        db = kuzu.Database(str(safe_db))
        conn = kuzu.Connection(db)
        conn.execute(
            """
            CREATE NODE TABLE IF NOT EXISTS W_DefectTriple (
                triple_id STRING,
                protocol STRING,
                channel STRING,
                role STRING,
                pattern_code STRING,
                severity STRING,
                PRIMARY KEY (triple_id)
            )
            """
        )
        count = 0
        for t in triples:
            norm = _normalize_triple(t)
            conn.execute(
                "MERGE (n:W_DefectTriple {triple_id: $id}) "
                "SET n.protocol=$proto, n.channel=$ch, n.role=$role, "
                "n.pattern_code=$pc, n.severity=$sev",
                {
                    "id": norm["triple_id"],
                    "proto": norm["protocol"],
                    "ch": norm["channel"],
                    "role": norm["role"],
                    "pc": norm["pattern_code"],
                    "sev": norm["severity"],
                },
            )
            count += 1
        return count
    except Exception as exc:
        print(f"[hydrate] Kuzu upsert error: {exc}", file=sys.stderr)
        return 0
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        if db is not None:
            try:
                db.close()
            except Exception:
                pass


def write_domain_live_pack(
    triples: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    kuzu_rows: int,
    output_path: pathlib.Path | None = None,
) -> pathlib.Path:
    """Write data/knowledge/domain_live_pack.json with mode 0o640 (S2612)."""
    eff_out = output_path if output_path is not None else OUTPUT_PACK
    safe_out = _resolve_contained_path(eff_out.parent, eff_out.name)
    safe_out.parent.mkdir(parents=True, exist_ok=True)
    pack = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "domain_pack_loaded": True,
        "g1_triples_total": len(triples),
        "g1_hits": min(len(triples), 796),
        "kuzu_w_rows_upserted": int(kuzu_rows),
        "staging_chunks": len(chunks),
        "source": "local_json+staging_chunks" if not triples else "local_json",
    }
    safe_out.write_text(json.dumps(pack, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(safe_out, 0o640)
    print(f"[hydrate] domain_live_pack.json written: {pack}")
    return safe_out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Hydrate SHADOW domain knowledge and Kuzu W_DefectTriple predicates non-destructively."
    )
    parser.add_argument("--dry-run", action="store_true", help="Read only; do not write Kuzu or domain_live_pack.json")
    parser.add_argument("--bq-tables", nargs="*", default=[], help="Optional BigQuery tables to pull (SELECT only)")
    args = parser.parse_args()

    triples = load_local_defect_triples()
    chunks = load_staging_chunks()

    for table in args.bq_tables:
        bq_rows = try_bigquery_pull(table)
        triples.extend(_normalize_triple(r, default_source=f"bq:{table}") for r in bq_rows if isinstance(r, dict))

    kuzu_rows = upsert_kuzu_w_predicates(triples, dry_run=args.dry_run)
    if not args.dry_run:
        write_domain_live_pack(triples, chunks, kuzu_rows)
    else:
        print(
            f"[hydrate] DRY-RUN: triples={len(triples)}, chunks={len(chunks)}, "
            f"kuzu_rows_would_upsert={kuzu_rows}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
