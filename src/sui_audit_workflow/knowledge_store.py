"""Fail-closed Cosmos DB import for approved defensive knowledge records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .cli import FORMAT_CHECKER, SCHEMA_DIR
from .memory_graph import graph_sources_to_json, resolve_ladybug_first_sources


KNOWLEDGE_SCHEMA = SCHEMA_DIR / "knowledge-record.schema.json"


def load_approved_records(directory: Path) -> tuple[list[dict[str, Any]], list[str]]:
    schema = json.loads(KNOWLEDGE_SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FORMAT_CHECKER)
    files = sorted(directory.glob("*.json"))
    if not files:
        raise ValueError("No JSON knowledge records found in the directory.")

    approved: list[dict[str, Any]] = []
    blocked: list[str] = []
    for record_file in files:
        try:
            record = json.loads(record_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            blocked.append(f"{record_file.name}: unreadable JSON ({type(error).__name__})")
            continue

        errors = list(validator.iter_errors(record))
        if errors:
            blocked.append(f"{record_file.name}: schema validation failed")
            continue
        if record["id"] != record["record_id"]:
            blocked.append(f"{record_file.name}: Cosmos id must match record_id")
            continue

        review = record["review"]
        if review["status"] != "approved" or not review["approved_for_cloud"]:
            blocked.append(f"{record_file.name}: human/cloud review is pending")
            continue

        approved.append(record)

    return approved, blocked


def create_records(container: Any, records: list[dict[str, Any]]) -> int:
    """Create new records only; existing IDs are never overwritten."""
    for record in records:
        container.create_item(body=record)
    return len(records)


def upload_approved_records(
    endpoint: str,
    database_name: str,
    container_name: str,
    records: list[dict[str, Any]],
) -> int:
    from azure.cosmos import CosmosClient
    from azure.identity import AzureCliCredential

    with AzureCliCredential() as credential:
        with CosmosClient(endpoint, credential=credential) as client:
            container = client.get_database_client(database_name).get_container_client(
                container_name
            )
            return create_records(container, records)


# ---------------------------------------------------------------------------
# Unified Local Vulnerability Knowledge Loader (PKG-73)
# Loads all 4 defensive catalogs + all 5 data/knowledge_stores/ strictly Read-Only.
# ---------------------------------------------------------------------------
_UNIFIED_KNOWLEDGE_CACHE: dict[str, dict[str, Any]] = {}
CANONICAL_5_KNOWLEDGE_STORES: tuple[str, ...] = (
    "codewissen",
    "dokuwissen",
    "graphwissen",
    "laufzeitwissen",
    "verifikationswissen",
)


def _read_json_safe(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, json.JSONDecodeError):
        return None


def _norm_proto_token(raw: str) -> str:
    tok = str(raw or "").strip().lower().replace("-", "_")
    for suffix in ("_clmm", "_protocol", "_v3", "_v2", "_prime", "_core", "_perps", "_lst", "_dov", "_yield", "_amm"):
        if tok.endswith(suffix) and len(tok) > len(suffix):
            tok = tok[: -len(suffix)]
            break
    return tok


def _load_5_knowledge_stores(ws: Path) -> dict[str, dict[str, Any]]:
    import hashlib

    stores_root = (ws / "data" / "knowledge_stores").resolve()
    summary: dict[str, dict[str, Any]] = {}
    for store_name in CANONICAL_5_KNOWLEDGE_STORES:
        store_dir = (stores_root / store_name).resolve()
        if not store_dir.is_relative_to(stores_root) or not store_dir.is_dir():
            summary[store_name] = {
                "present": False,
                "file_count": 0,
                "topics": [],
                "sha256_verified": False,
                "sha256_mismatches": [],
            }
            continue
        manifest = _read_json_safe(store_dir / "STORE_MANIFEST.json")
        manifest_files = manifest.get("files") if isinstance(manifest, dict) and isinstance(manifest.get("files"), list) else []
        mismatches: list[str] = []
        verified_count = 0
        for entry in manifest_files:
            if not isinstance(entry, dict):
                continue
            rel = str(entry.get("filename") or entry.get("file") or entry.get("path") or entry.get("name") or "").strip()
            exp_sha = str(entry.get("sha256") or "").strip().lower()
            if not rel or len(exp_sha) != 64 or any(c not in "0123456789abcdef" for c in exp_sha):
                mismatches.append(f"invalid_manifest_entry:{rel}")
                continue
            fpath = (store_dir / rel).resolve()
            if not fpath.is_relative_to(store_dir) or not fpath.is_file():
                mismatches.append(f"missing:{rel}")
                continue
            actual_bytes = fpath.read_bytes()
            if len(actual_bytes) != entry.get("size_bytes"):
                mismatches.append(f"size_mismatch:{rel}")
                continue
            actual_sha = hashlib.sha256(actual_bytes).hexdigest().lower()
            if actual_sha != exp_sha:
                mismatches.append(f"sha_mismatch:{rel}")
            else:
                verified_count += 1
        topics: list[str] = []
        for jf in sorted(store_dir.glob("*.json")):
            if jf.name == "STORE_MANIFEST.json":
                continue
            rec = _read_json_safe(jf)
            if isinstance(rec, dict):
                topics.append(str(rec.get("id") or rec.get("store_class") or jf.stem))
            elif isinstance(rec, list):
                topics.append(f"{jf.stem}({len(rec)})")
        summary[store_name] = {
            "present": True,
            "file_count": len(manifest_files) if manifest_files else len(list(store_dir.glob("*"))),
            "topics": topics,
            "sha256_verified": bool(manifest_files) and verified_count == len(manifest_files) and not mismatches,
            "sha256_checked_files": verified_count,
            "sha256_mismatches": mismatches,
        }
    return summary


def load_unified_vulnerability_knowledge(
    workspace_dir: Path | str | None = None,
    *,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Load all 4 canonical vulnerability catalogs (`advanced_domain_catalog.json`, Group-1 `1,188` Move findings,
    `canonical_defect_taxonomy.json` 30 classes, `codex_model_router_8_couplings_specs.json` 8 couplings)
    plus `20` PropertySpec templates, `16` calibration pairs, and all `5` `data/knowledge_stores/`."""
    ws = Path(workspace_dir).resolve() if workspace_dir is not None else Path(__file__).resolve().parents[2]
    cache_key = str(ws)
    if use_cache and cache_key in _UNIFIED_KNOWLEDGE_CACHE:
        return _UNIFIED_KNOWLEDGE_CACHE[cache_key]

    # 1. DOM-001..101 domain catalog
    cat_path = ws / "data" / "knowledge" / "advanced_domain_catalog.json"
    cat_raw = _read_json_safe(cat_path)
    patterns: list[dict[str, Any]] = list(cat_raw.get("patterns") or []) if isinstance(cat_raw, dict) else []

    # 2. 1,188 Group-1 Move/DeFi findings
    g1_path = ws / "data" / "cloud_results_backup" / "bigquery" / "domain_group1_move_findings.json"
    g1_raw = _read_json_safe(g1_path)
    group1_findings: list[dict[str, Any]] = g1_raw if isinstance(g1_raw, list) else []

    # 3. 30 canonical defect taxonomy classes
    tax_path = ws / "data" / "knowledge" / "canonical_defect_taxonomy.json"
    tax_raw = _read_json_safe(tax_path)
    defect_classes: dict[str, Any] = dict(tax_raw.get("classes") or {}) if isinstance(tax_raw, dict) else {}

    # 4. 8 cross-protocol couplings
    c8_path = ws / "data" / "knowledge" / "codex_model_router_8_couplings_specs.json"
    c8_raw = _read_json_safe(c8_path)
    couplings_8: list[dict[str, Any]] = list(c8_raw.get("couplings") or []) if isinstance(c8_raw, dict) else []

    # 5. 20 PropertySpec templates + 16 calibration pairs (canonical Python builders)
    templates_20: list[dict[str, Any]] = []
    calibrations_16: list[dict[str, Any]] = []
    try:
        from edge_memory.sync_unified_multi_graph import (
            build_16_calibration_pairs,
            build_20_propertyspec_templates,
            load_canonical_101_patterns,
        )

        if cat_path.is_file():
            patterns = load_canonical_101_patterns(cat_path)
        templates_20 = build_20_propertyspec_templates()
        calibrations_16 = build_16_calibration_pairs()
    except Exception:
        pass

    # 6. All 5 data/knowledge_stores/
    stores_5 = _load_5_knowledge_stores(ws)

    # LadybugDB is the primary CPG/L2 source; legacy Kùzu artifacts remain read-only fallback.
    # Resolution records provenance only and never hydrates a graph or fabricates row counts.
    graph_sources = resolve_ladybug_first_sources(ws / "data" / "memory")

    # A source inventory is not a runtime load. Keep full-corpus scanning an
    # explicit operation; matching a single target must not hydrate 373k rows.
    corpus_path = ws / "data" / "corpus" / "function_defect_eval_space_373740.jsonl.gz"

    # Pre-index Group-1 findings by normalized protocol token for O(1) lookup
    g1_by_proto: dict[str, list[dict[str, Any]]] = {}
    for row in group1_findings:
        if not isinstance(row, dict):
            continue
        ptok = _norm_proto_token(str(row.get("protocol_name") or ""))
        if ptok:
            g1_by_proto.setdefault(ptok, []).append(row)

    bundle = {
        "workspace_dir": str(ws),
        "patterns": patterns,
        "group1_findings": group1_findings,
        "group1_by_proto": g1_by_proto,
        "defect_classes": defect_classes,
        "couplings_8": couplings_8,
        "propertyspec_templates_20": templates_20,
        "calibration_pairs_16": calibrations_16,
        "knowledge_stores_5": stores_5,
        "graph_sources": graph_sources_to_json(graph_sources),
        "source_backend": graph_sources["source_backend"],
        "graph_hint_policy": graph_sources["graph_hint_policy"],
        "function_defect_source": {
            "path": str(corpus_path),
            "present": corpus_path.is_file(),
            "runtime_rows_loaded": 0,
            "runtime_rows_used_by_target_match": 0,
            "source_rows": None,
        },
        "counts": {
            "domain_patterns": len(patterns),
            "group1_findings": len(group1_findings),
            "defect_classes": len(defect_classes),
            "couplings_8": len(couplings_8),
            "propertyspec_templates": len(templates_20),
            "calibration_pairs": len(calibrations_16),
            "knowledge_stores_present": sum(1 for v in stores_5.values() if v.get("present")),
        },
    }
    if use_cache:
        _UNIFIED_KNOWLEDGE_CACHE[cache_key] = bundle
    return bundle


def match_vulnerability_knowledge_for_target(
    knowledge: dict[str, Any],
    protocol: str,
    module: str = "",
    function: str = "",
) -> dict[str, Any]:
    """Match a target protocol/module/function against all 4 vulnerability catalogs + 5 knowledge stores."""
    ptok = _norm_proto_token(protocol)
    mod_low = str(module or "").strip().lower()
    fn_low = str(function or "").strip().lower()

    matched_patterns: list[str] = []
    matched_defects: set[str] = set()
    matched_fn_hints: dict[str, int] = {}
    matched_invariants: list[dict[str, Any]] = []
    # A manifest-backed store is available to decisions only after all its payload digests pass.
    verified_stores = sum(
        bool(store.get("sha256_verified"))
        for store in (knowledge.get("knowledge_stores_5") or {}).values()
    )

    for pat in knowledge.get("patterns") or []:
        if not isinstance(pat, dict):
            continue
        p_protos = [_norm_proto_token(str(p)) for p in (pat.get("protocols") or [])]
        p_entry = _norm_proto_token(str(pat.get("entry_protocol") or ""))
        p_mod = str(pat.get("module_name") or "").strip().lower()
        p_fn = str(pat.get("function_name") or "").strip().lower()
        proto_hit = bool(ptok) and (ptok in p_protos or ptok == p_entry or any(ptok in x for x in p_protos if x))
        sym_hit = (bool(mod_low) and p_mod and mod_low in p_mod) or (bool(fn_low) and p_fn and fn_low in p_fn)
        if not (proto_hit or sym_hit):
            continue
        pid = str(pat.get("pattern_id") or pat.get("pattern_code") or "")
        if pid:
            matched_patterns.append(pid)
        dcls = str(pat.get("move_defect_class") or "").strip()
        if dcls and dcls in (knowledge.get("defect_classes") or {}):
            matched_defects.add(dcls)
        if p_mod and p_fn and "::" not in p_fn:
            sev = str(pat.get("severity") or "").upper()
            score = 965 if sev == "CRITICAL" else (930 if sev == "HIGH" else 880)
            matched_fn_hints[f"{p_mod}::{p_fn}"] = max(matched_fn_hints.get(f"{p_mod}::{p_fn}", 0), score)
        if len(matched_invariants) < 8 and pat.get("formal_invariant"):
            matched_invariants.append({
                "invariant_id": pid or f"DOM-{len(matched_invariants) + 1}",
                "defect_class": dcls or "A1",
                "formal_invariant": str(pat["formal_invariant"])[:240],
                "source": "advanced_domain_catalog",
            })

    g1_hits = (knowledge.get("group1_by_proto") or {}).get(ptok, [])
    for g1 in g1_hits:
        dcls = str(g1.get("move_defect_class") or "").strip()
        if dcls and dcls in (knowledge.get("defect_classes") or {}):
            matched_defects.add(dcls)

    matched_couplings: list[str] = []
    for cp in knowledge.get("couplings_8") or []:
        if not isinstance(cp, dict):
            continue
        c_protos = [_norm_proto_token(str(p)) for p in (cp.get("protocols") or [])]
        if ptok and any(ptok == x or ptok in x or x in ptok for x in c_protos if x):
            cid = str(cp.get("coupling_id") or "")
            if cid:
                matched_couplings.append(cid)
            t_mfn = str(cp.get("target_module_fn") or "").strip()
            parts = [p.strip() for p in t_mfn.split("::") if p.strip()]
            if len(parts) >= 2:
                leaf = f"{parts[-2]}::{parts[-1]}"
                matched_fn_hints[leaf] = max(matched_fn_hints.get(leaf, 0), 955)

    return {
        "protocol_token": ptok,
        "matched_pattern_ids": matched_patterns[:24],
        "matched_patterns_count": len(matched_patterns),
        "group1_findings_count": len(g1_hits),
        "matched_defect_classes": sorted(matched_defects),
        "matched_coupling_ids": matched_couplings,
        "function_score_hints": matched_fn_hints,
        "invariants": matched_invariants,
        "knowledge_stores_active": verified_stores,
        "graph_source_backend": str(knowledge.get("source_backend") or "missing"),
        "graph_sources": dict(knowledge.get("graph_sources") or {}),
        "propertyspec_templates_count": int((knowledge.get("counts") or {}).get("propertyspec_templates", 0)),
        "calibration_pairs_count": int((knowledge.get("counts") or {}).get("calibration_pairs", 0)),
        "function_defect_runtime_rows_used": 0,
    }


def extract_8_coupling_ptb_pairs(knowledge: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract all 8 cross-protocol coupling pairs from `codex_model_router_8_couplings_specs.json` for PTB seeding."""
    pairs: list[dict[str, Any]] = []
    for cp in knowledge.get("couplings_8") or []:
        if not isinstance(cp, dict):
            continue
        protos = [str(p).strip() for p in (cp.get("protocols") or []) if str(p).strip()]
        if len(protos) < 2:
            continue
        t_mfn = str(cp.get("target_module_fn") or "pool::swap").strip()
        parts = [p.strip() for p in t_mfn.split("::") if p.strip()]
        leaf_fn = f"{parts[-2]}::{parts[-1]}" if len(parts) >= 2 else t_mfn
        pspec = cp.get("property_spec") if isinstance(cp.get("property_spec"), dict) else {}
        pairs.append({
            "coupling_id": str(cp.get("coupling_id") or ""),
            "coupling_name": str(cp.get("coupling_name") or ""),
            "source_protocol": protos[0],
            "target_protocol": protos[1],
            "all_protocols": protos,
            "source_function": leaf_fn,
            "defect_triplet": str(cp.get("defect_triplet") or ""),
            "property_id": str(pspec.get("property_id") or cp.get("coupling_id") or ""),
            "contagion_score": 0.92,
            "bounded_e1_prior": 0.185,
        })
    return pairs
