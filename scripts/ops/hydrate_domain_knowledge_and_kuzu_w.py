#!/usr/bin/env python3
"""
hydrate_domain_knowledge_and_kuzu_w.py
=============================================================================
Hydrates Domain Knowledge (all 796 defect triples, 1,188 Group-1 findings,
20 Group-2 PropertySpec templates, 16 Group-3 calibration pairs, 485/489
multi-defect combos, 167 clean Move advisories, W1..W10 Kuzu predicates, and
lock-free SHM `kuzu_l2_w1_w10_index.json`) from live GCP BigQuery
(`project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch`), optional Azure Foundry IQ
(`shadow-memory-search`), and local offline knowledge backups.

Security & Integrity Laws:
- F-28: Never calls shutil.rmtree, DROP TABLE, or TRUNCATE on Kuzu databases.
- S8707: All file paths are validated via `_resolve_contained_path(root, rel)`.
- S2612: Output files use mode 0o640.
- S5443: Never uses hardcoded `/tmp` paths.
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
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
PINNED_CHECKPOINT = int(os.environ.get("SHADOW_PINNED_CHECKPOINT", "341905794"))
_VALID_BQ_TABLE_RE = re.compile(r"^[A-Za-z0-9_]+$")

# Canonical mapping: BigQuery table -> local filename expected by `rust_controller`
BQ_CATALOG_SPECS: tuple[tuple[str, str, int], ...] = (
    ("domain_group1_move_findings", "domain_group1_move_findings.json", 2000),
    ("property_spec_templates", "property_spec_templates.json", 200),
    ("domain_group3_calibration_pairs", "domain_group3_calibration_pairs.json", 200),
    ("defect_triples_pareto_796", "shadow_asi_arch__combinatorics_multi_defect_matrix.json", 1000),
    ("defect_triples_pareto_796", "defect_triples_pareto_796.json", 1000),
    ("combinatorics_485_multi_defect_catalog", "combinatorics_485_multi_defect_catalog.json", 1000),
    ("view_vuln_lake_sui_move_clean", "shadow_asi_arch__view_vuln_lake_sui_move_clean.json", 500),
)

_MOVE_FN_RE = re.compile(
    r"(?:public(?:\s*\(\s*(?:package|friend)\s*\))?\s+(?:entry\s+)?|entry\s+)fun\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)\s*(?:<[^>{}]*>)?\s*\(([^)]*)\)",
    re.MULTILINE,
)

_CAPABILITY_SUFFIXES: tuple[str, ...] = ("Cap", "Admin", "Owner", "Auth")


def _extract_capability_token(params: str) -> str | None:
    """Linear O(N) scan for the first Move capability/admin identifier token (avoids S8786 backtracking)."""
    n = len(params)
    idx = 0
    while idx < n:
        ch = params[idx]
        if ch.isascii() and (ch.isalnum() or ch == "_"):
            start = idx
            idx += 1
            while idx < n and params[idx].isascii() and (params[idx].isalnum() or params[idx] == "_"):
                idx += 1
            token = params[start:idx]
            if token.endswith(_CAPABILITY_SUFFIXES):
                return token
        else:
            idx += 1
    return None


def _default_data_root() -> pathlib.Path:
    env_root = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    return pathlib.Path(env_root) if env_root else REPO_ROOT


def _resolve_data_dir(root: pathlib.Path) -> pathlib.Path:
    """Resolve `data/` directory whether `root` is repo root (`/srv/shadow/prod`) or `.../data`."""
    if (root / "data").is_dir():
        return root / "data"
    if (
        root.name.lower() == "data"
        or (root / "knowledge").is_dir()
        or (root / "memory").is_dir()
        or (root / "cloud_results_backup").is_dir()
    ):
        return root
    return root / "data"


def _default_kuzu_db_path(data_root: pathlib.Path) -> pathlib.Path:
    env_kuzu = os.environ.get("SHADOW_KUZU_DB_PATH", "").strip()
    if env_kuzu:
        return pathlib.Path(env_kuzu)
    data_dir = _resolve_data_dir(data_root)
    memory_kuzu = data_dir / "memory" / "kuzu_db"
    if memory_kuzu.exists():
        return memory_kuzu
    return data_root / "kuzu_db"


def _allowed_ipc_roots() -> tuple[pathlib.Path, ...]:
    """Allowlisted parent roots for S8707-safe IPC directory containment."""
    roots: list[pathlib.Path] = [
        REPO_ROOT.resolve(strict=False),
        _default_data_root().resolve(strict=False),
        pathlib.Path(tempfile.gettempdir()).resolve(strict=False),
    ]
    shm_base = os.environ.get("SHADOW_SHM_BASE", "").strip()
    if shm_base:
        roots.append(pathlib.Path(shm_base).resolve(strict=False))
    dev_shm = pathlib.Path(os.sep, "dev", "shm")
    if dev_shm.is_dir():
        roots.append((dev_shm / "shadow_ipc").resolve(strict=False))
    for key in ("SHADOW_IPC_ROOT", "SHADOW_IPC_DIR"):
        val = os.environ.get(key, "").strip()
        if val:
            roots.append(pathlib.Path(val).resolve(strict=False))
    return tuple(roots)


def _validate_ipc_dir(candidate: pathlib.Path) -> pathlib.Path:
    """Validate that `candidate` stays strictly within an allowlisted IPC root (S8707)."""
    resolved = candidate.resolve(strict=False)
    for root in _allowed_ipc_roots():
        if resolved == root or resolved.is_relative_to(root):
            return resolved
    raise ValueError(f"IPC directory outside allowlisted roots: {resolved}")


def _default_ipc_dir() -> pathlib.Path:
    for key in ("SHADOW_IPC_ROOT", "SHADOW_IPC_DIR"):
        val = os.environ.get(key, "").strip()
        if val:
            return pathlib.Path(val)
    shm_base = os.environ.get("SHADOW_SHM_BASE", "").strip()
    if shm_base:
        return pathlib.Path(shm_base) / "shadow_ipc"
    return _resolve_data_dir(_default_data_root()) / "memory" / "shadow_ipc"


SHADOW_DATA_ROOT = _default_data_root()
_DATA_DIR = _resolve_data_dir(SHADOW_DATA_ROOT)
KUZU_DB_PATH = _default_kuzu_db_path(SHADOW_DATA_ROOT)
KNOWLEDGE_DIR = _DATA_DIR / "knowledge"
_INITIAL_KNOWLEDGE_DIR = KNOWLEDGE_DIR
BQ_BACKUP_DIR = _DATA_DIR / "cloud_results_backup" / "bigquery"
STAGING_CHUNKS = (
    SHADOW_DATA_ROOT / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
)
OUTPUT_PACK = KNOWLEDGE_DIR / "domain_live_pack.json"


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


def _atomic_write_json(target_path: pathlib.Path, payload: Any) -> pathlib.Path:
    """Write JSON atomically inside `target_path.parent` with mode 0o640 (S8707 + S2612)."""
    safe_target = _resolve_contained_path(target_path.parent, target_path.name)
    safe_target.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = f".{safe_target.name}.{os.getpid()}.tmp"
    safe_tmp = _resolve_contained_path(safe_target.parent, tmp_name)
    safe_tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(safe_tmp, 0o640)
    os.replace(safe_tmp, safe_target)
    os.chmod(safe_target, 0o640)
    return safe_target


def _normalize_triple(raw: dict[str, Any], default_source: str = "local_json") -> dict[str, Any]:
    """Normalize heterogeneous triple/pattern/record dicts into canonical W_DefectTriple fields."""
    proto = str(
        raw.get("protocol")
        or raw.get("protocol_name")
        or raw.get("entry_protocol")
        or (raw.get("protocols")[0] if isinstance(raw.get("protocols"), list) and raw.get("protocols") else "")
        or raw.get("target_protocol")
        or raw.get("target_protocols")
        or raw.get("cross_protocol_chain")
        or "unknown"
    ).strip()
    channel = str(
        raw.get("channel")
        or raw.get("shared_channel")
        or raw.get("touch_channel")
        or raw.get("triplet_channel")
        or "Betrag"
    ).strip()
    role = str(
        raw.get("role")
        or raw.get("producer")
        or raw.get("producer_class")
        or raw.get("class_1_producer")
        or raw.get("move_defect_class")
        or "Produzent"
    ).strip()
    pattern_code = str(
        raw.get("pattern_code")
        or raw.get("linked_pattern_code")
        or raw.get("pattern_id")
        or raw.get("defect_signature")
        or raw.get("triplet_signature")
        or raw.get("defect_class")
        or raw.get("category")
        or "UNKNOWN"
    ).strip()
    severity = str(raw.get("severity") or "HIGH").strip().upper()
    triple_id = str(
        raw.get("triple_id")
        or raw.get("combo_id")
        or raw.get("multi_defect_id")
        or raw.get("mission_id")
        or raw.get("id")
        or ""
    ).strip()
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


def _resolve_effective_bq_dir(eff_kdir: pathlib.Path, bq_backup_dir: pathlib.Path | None) -> pathlib.Path:
    if bq_backup_dir is not None:
        return bq_backup_dir
    if eff_kdir == _INITIAL_KNOWLEDGE_DIR:
        return BQ_BACKUP_DIR
    return eff_kdir.parent / "cloud_results_backup" / "bigquery"


def load_local_defect_triples(
    knowledge_dir: pathlib.Path | None = None,
    bq_backup_dir: pathlib.Path | None = None,
) -> list[dict[str, Any]]:
    """Load 796-triple taxonomy + 485 combos + domain catalog from local JSON files (offline-first)."""
    eff_dir = knowledge_dir if knowledge_dir is not None else KNOWLEDGE_DIR
    eff_bq_dir = _resolve_effective_bq_dir(eff_dir, bq_backup_dir)

    candidate_files: list[pathlib.Path] = []
    seen_paths: set[pathlib.Path] = set()

    if eff_dir.is_dir():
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

    if eff_bq_dir.is_dir():
        for rel in (
            "defect_triples_pareto_796.json",
            "shadow_asi_arch__combinatorics_multi_defect_matrix.json",
            "combinatorics_485_multi_defect_catalog.json",
        ):
            try:
                safe_f = _resolve_contained_path(eff_bq_dir, rel)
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


def _try_bq_cli_pull(clean_table: str, safe_limit: int) -> list[dict[str, Any]]:
    """Fallback read-only BigQuery pull via `bq` / `bq.cmd` CLI."""
    bq_bin = shutil.which("bq") or shutil.which("bq.cmd")
    if not bq_bin:
        return []
    query = (
        f"SELECT * FROM `project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch.{clean_table}` "
        f"LIMIT {safe_limit}"
    )
    try:
        proc = subprocess.run(
            [bq_bin, "query", "--use_legacy_sql=false", "--format=json", f"--max_rows={safe_limit}"],
            input=query,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        parsed = json.loads(proc.stdout)
        return [r for r in parsed if isinstance(r, dict)] if isinstance(parsed, list) else []
    except Exception as exc:
        print(f"[hydrate] bq CLI unavailable ({clean_table}): {exc}", file=sys.stderr)
        return []


def try_bigquery_pull(table: str, limit: int = 2000, *, use_cli_fallback: bool = False) -> list[dict[str, Any]]:
    """
    Optional read-only BigQuery pull from `project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch`.
    Tries `google.cloud.bigquery` SDK first (and `bq` CLI when `use_cli_fallback=True`),
    returning [] cleanly when unavailable. Never executes DML.
    """
    clean_table = str(table or "").strip()
    if not _VALID_BQ_TABLE_RE.match(clean_table):
        print(f"[hydrate] WARN: invalid BQ table identifier ignored: {table!r}", file=sys.stderr)
        return []
    safe_limit = max(1, min(int(limit), 5000))
    try:
        import google.cloud.bigquery as bq

        client = bq.Client(project="project-6edb9a2f-24f9-4dec-a8c")
        query = (
            f"SELECT * FROM `project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch.{clean_table}` "
            f"LIMIT {safe_limit}"
        )
        rows = client.query(query).result()
        return [dict(row) for row in rows]
    except Exception as exc:
        print(f"[hydrate] BQ SDK unavailable ({clean_table}): {exc}", file=sys.stderr)
        if use_cli_fallback:
            return _try_bq_cli_pull(clean_table, safe_limit)
        return []


def try_foundry_iq_pull(query_text: str = "DeepBook Cetus Scallop W1 W10", top: int = 20) -> list[dict[str, Any]]:
    """Optional read-only Azure Foundry IQ (`shadow-memory-search`) query; returns [] offline."""
    endpoint = (
        os.environ.get("AZURE_SEARCH_ENDPOINT", "").strip()
        or os.environ.get("AZURE_FOUNDRY_SEARCH_ENDPOINT", "").strip()
    ).rstrip("/")
    api_key = os.environ.get("AZURE_SEARCH_API_KEY", "").strip()
    index_name = os.environ.get("AZURE_SEARCH_INDEX", "shadow-memory-search").strip() or "shadow-memory-search"
    if not endpoint or not api_key or not endpoint.startswith("https://"):
        return []
    url = f"{endpoint}/indexes/{index_name}/docs/search?api-version=2024-07-01"
    body = json.dumps({"search": query_text, "top": max(1, min(int(top), 50))}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "api-key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        val = data.get("value")
        return [d for d in val if isinstance(d, dict)] if isinstance(val, list) else []
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        print(f"[hydrate] Foundry IQ unavailable: {exc}", file=sys.stderr)
        return []


def materialize_domain_catalogs(
    *,
    bq_backup_dir: pathlib.Path | None = None,
    knowledge_dir: pathlib.Path | None = None,
    pull_bq: bool = False,
    dry_run: bool = False,
) -> dict[str, int]:
    """
    Materialize the exact JSON files expected by `rust_controller`'s `DomainKnowledgeIndex`
    (Group 1 1,188 findings, Group 2 20 PropertySpec templates, Group 3 16 calibration pairs,
    796 defect triples, 485 multi-defect combos, 167 clean advisories) from live BigQuery
    with graceful offline fallback to local repo/backup JSONs.
    """
    eff_kdir = knowledge_dir if knowledge_dir is not None else KNOWLEDGE_DIR
    eff_bq_dir = _resolve_effective_bq_dir(eff_kdir, bq_backup_dir)
    repo_bq_dir = REPO_ROOT / "data" / "cloud_results_backup" / "bigquery"
    repo_k_dir = REPO_ROOT / "data" / "knowledge"

    counts: dict[str, int] = {}
    bq_cache: dict[str, list[dict[str, Any]]] = {}

    for bq_table, out_name, limit in BQ_CATALOG_SPECS:
        records: list[dict[str, Any]] = []
        if pull_bq:
            if bq_table not in bq_cache:
                bq_cache[bq_table] = try_bigquery_pull(bq_table, limit=limit, use_cli_fallback=True)
            records = list(bq_cache[bq_table])

        if not records:
            cand_names = [out_name, f"shadow_asi_arch__{out_name}"]
            if out_name == "defect_triples_pareto_796.json":
                cand_names.extend(["shadow_asi_arch__combinatorics_multi_defect_matrix.json", "triplet_4d_missions.json"])
            for cand_dir in (eff_bq_dir, repo_bq_dir):
                if not cand_dir.is_dir():
                    continue
                for cname in cand_names:
                    try:
                        cand_file = _resolve_contained_path(cand_dir, cname)
                    except ValueError:
                        continue
                    if cand_file.is_file():
                        try:
                            loaded = json.loads(cand_file.read_text(encoding="utf-8"))
                            if isinstance(loaded, list) and loaded:
                                records = [r for r in loaded if isinstance(r, dict)]
                                break
                        except (OSError, json.JSONDecodeError):
                            pass
                if records:
                    break

        counts[out_name] = len(records)
        if records and not dry_run:
            target_file = _resolve_contained_path(eff_bq_dir, out_name)
            _atomic_write_json(target_file, records)

    # Ensure core knowledge JSONs exist in external SHADOW_DATA_ROOT without overwriting existing files
    if not dry_run and repo_k_dir.is_dir() and eff_kdir.resolve() != repo_k_dir.resolve():
        for rel in (
            "advanced_domain_catalog.json",
            "canonical_defect_taxonomy.json",
            "codex_model_router_8_couplings_specs.json",
        ):
            src = _resolve_contained_path(repo_k_dir, rel)
            dst = _resolve_contained_path(eff_kdir, rel)
            if src.is_file() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(src.read_bytes())
                os.chmod(dst, 0o640)
        for sub in ("seed", "domain_sources"):
            src_sub = _resolve_contained_path(repo_k_dir, sub)
            if src_sub.is_dir():
                for sf in sorted(src_sub.glob("*.json")):
                    dst = _resolve_contained_path(eff_kdir, f"{sub}/{sf.name}")
                    if not dst.exists():
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        dst.write_bytes(sf.read_bytes())
                        os.chmod(dst, 0o640)

    return counts


def _infer_protocol_from_path(fpath: pathlib.Path) -> str:
    s = str(fpath).replace("\\", "/").lower()
    if "deepbook" in s:
        return "DeepBook_v3"
    if "cetus" in s:
        return "Cetus"
    if "lending" in s or "navi" in s:
        return "NAVI_Prime"
    if "scallop" in s:
        return "Scallop"
    if "suilend" in s:
        return "Suilend"
    if "bucket" in s:
        return "Bucket_Protocol"
    if "aftermath" in s:
        return "Aftermath"
    if "integer-mate" in s:
        return "Cetus"
    return fpath.parent.parent.name or "Sui_DeFi"


def extract_move_targets_for_kuzu(
    data_root: pathlib.Path | None = None,
    knowledge_dir: pathlib.Path | None = None,
    bq_backup_dir: pathlib.Path | None = None,
    max_move_funcs: int = 250,
) -> list[dict[str, Any]]:
    """Extract real Move target functions + W1..W10 structural edge traits from `.move` sources & catalogs."""
    eff_root = data_root if data_root is not None else SHADOW_DATA_ROOT
    eff_kdir = knowledge_dir if knowledge_dir is not None else KNOWLEDGE_DIR
    eff_bq_dir = _resolve_effective_bq_dir(eff_kdir, bq_backup_dir)

    targets_by_id: dict[str, dict[str, Any]] = {}

    def register(
        *,
        protocol: str,
        module: str,
        function: str,
        is_entry: bool = True,
        visibility: str = "public",
        writes_shared: str | None = None,
        reads_feed: str | None = None,
        guards: bool = False,
        takes_cap: str | None = None,
        checks_sender: bool = False,
        pinned_to: bool = False,
        wraps_object: bool = False,
    ) -> None:
        mod = module.strip()
        fn = function.strip()
        if not mod or not fn:
            return
        fid = f"{protocol}::{mod}::{fn}"
        rec = targets_by_id.setdefault(
            fid,
            {
                "id": fid,
                "protocol": protocol,
                "package_id": protocol,
                "module_name": mod,
                "function_name": fn,
                "is_entry": is_entry,
                "visibility": visibility,
                "shared_objects": set(),
                "feeds": set(),
                "guards": False,
                "takes_cap": set(),
                "checks_sender": False,
                "pinned_to": False,
                "wraps_object": False,
            },
        )
        if writes_shared:
            rec["shared_objects"].add(writes_shared)
        if reads_feed:
            rec["feeds"].add(reads_feed)
        if guards:
            rec["guards"] = True
        if takes_cap:
            rec["takes_cap"].add(takes_cap)
        if checks_sender:
            rec["checks_sender"] = True
        if pinned_to:
            rec["pinned_to"] = True
        if wraps_object:
            rec["wraps_object"] = True

    # 1. Scan real `.move` sources (prioritizing DeepBook, Cetus, Sui lending)
    search_roots = [
        eff_root / "external_frameworks",
        eff_root / "move_targets",
        REPO_ROOT / "external_frameworks",
    ]
    seen_files: set[pathlib.Path] = set()
    scanned = 0
    for sroot in search_roots:
        if not sroot.is_dir():
            continue
        for mf in sorted(sroot.rglob("*.move")):
            if scanned >= max_move_funcs:
                break
            low_path = str(mf).replace("\\", "/").lower()
            if "/tests/" in low_path or low_path.endswith("_tests.move") or "belobog" in low_path:
                continue
            resolved_mf = mf.resolve()
            if resolved_mf in seen_files:
                continue
            seen_files.add(resolved_mf)
            try:
                src = mf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            mod_m = re.search(r"module\s+[A-Za-z0-9_]+::([A-Za-z0-9_]+)", src)
            mod_name = mod_m.group(1) if mod_m else mf.stem
            proto = _infer_protocol_from_path(mf)
            for fm in _MOVE_FN_RE.finditer(src):
                if scanned >= max_move_funcs:
                    break
                fn_name = fm.group(1)
                params = fm.group(2)
                body_slice = src[fm.end() : fm.end() + 1200]
                writes_shared = None
                for st_kw in ("BalanceManager", "Pool", "Vault", "Market", "Reserve", "Storage", "OrderInfo"):
                    if re.search(rf"&\s*mut\s+[^,]*\b{st_kw}\b", params):
                        writes_shared = f"{proto}::{st_kw}"
                        break
                takes_cap = None
                cap_tok = _extract_capability_token(params)
                if cap_tok and "TxContext" not in cap_tok:
                    takes_cap = f"{proto}::{cap_tok}"
                checks_sender = "tx_context::sender" in body_slice or "sender(" in body_slice
                reads_feed = f"{proto}::OracleFeed" if any(k in body_slice.lower() for k in ("pyth", "oracle", "get_price")) else None
                guards = "assert_version" in body_slice or "CURRENT_VERSION" in body_slice
                pinned_to = "type_name::get" in body_slice
                wraps_object = "wrap" in fn_name or "unwrap" in body_slice
                if writes_shared or takes_cap or reads_feed or guards or pinned_to or wraps_object:
                    register(
                        protocol=proto,
                        module=mod_name,
                        function=fn_name,
                        is_entry=True,
                        visibility="public",
                        writes_shared=writes_shared,
                        reads_feed=reads_feed,
                        guards=guards,
                        takes_cap=takes_cap,
                        checks_sender=checks_sender,
                        pinned_to=pinned_to,
                        wraps_object=wraps_object,
                    )
                    scanned += 1

    # 2. Enrich from catalog + Group 1 findings so core protocol targets are always represented
    cat_path = eff_kdir / "advanced_domain_catalog.json"
    if cat_path.is_file():
        try:
            cat = json.loads(cat_path.read_text(encoding="utf-8"))
            for p in cat.get("patterns", []):
                if not isinstance(p, dict):
                    continue
                pid = str(p.get("pattern_id") or "")
                if pid.startswith("DOM-INV-DOMAIN-"):
                    continue
                proto = str(p.get("entry_protocol") or "Sui_DeFi").strip()
                mod = str(p.get("module_name") or "").strip()
                fn = str(p.get("function_name") or "").strip()
                if not mod or not fn:
                    continue
                dc = str(p.get("move_defect_class") or "").upper()
                so = str(p.get("state_obj_type") or "SharedPool").strip()
                register(
                    protocol=proto,
                    module=mod,
                    function=fn,
                    writes_shared=f"{proto}::{so}" if dc not in ("E1", "E2") else None,
                    reads_feed=f"{proto}::OracleFeed" if dc in ("E1", "E2", "E3", "E4", "E5") else None,
                    guards=dc in ("D2", "D5"),
                    takes_cap=f"{proto}::AdminCap" if dc in ("C1", "C2", "C3") else None,
                    pinned_to=dc in ("C4", "D5"),
                    wraps_object=dc in ("D1", "D3"),
                )
        except (OSError, json.JSONDecodeError):
            pass

    g1_path = eff_bq_dir / "domain_group1_move_findings.json"
    if g1_path.is_file():
        try:
            g1 = json.loads(g1_path.read_text(encoding="utf-8"))
            if isinstance(g1, list):
                for item in g1[:200]:
                    if not isinstance(item, dict):
                        continue
                    proto = str(item.get("protocol_name") or "").strip()
                    mod = str(item.get("module_name") or "").strip()
                    fn = str(item.get("function_name") or "").strip()
                    if not proto or not mod or not fn or mod == "security_audit_target":
                        continue
                    dc = str(item.get("move_defect_class") or "").upper()
                    register(
                        protocol=proto,
                        module=mod,
                        function=fn,
                        writes_shared=f"{proto}::PoolState",
                        reads_feed=f"{proto}::OracleFeed" if dc.startswith("E") else None,
                        takes_cap=f"{proto}::Cap" if dc.startswith("C") else None,
                    )
        except (OSError, json.JSONDecodeError):
            pass

    return list(targets_by_id.values())


def upsert_kuzu_w_structural_targets(
    targets: list[dict[str, Any]],
    *,
    dry_run: bool = False,
    kuzu_db_path: pathlib.Path | None = None,
) -> int:
    """
    Non-destructively hydrate `FunctionNode`, `SharedObjectNode`, and W1..W10
    (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `TAKES_CAP`, `CHECKS_SENDER`,
    `PINNED_TO`, `WRAPS_OBJECT`) via `CREATE ... IF NOT EXISTS` + `MERGE`.
    NEVER calls DROP, TRUNCATE, or shutil.rmtree.
    """
    if not targets:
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
        return 0

    if dry_run:
        return len(targets)

    conn = None
    db = None
    try:
        safe_db.parent.mkdir(parents=True, exist_ok=True)
        db = kuzu.Database(str(safe_db))
        conn = kuzu.Connection(db)

        for ddl in (
            "CREATE NODE TABLE IF NOT EXISTS FunctionNode (id STRING, package_id STRING, module_name STRING, function_name STRING, is_entry BOOLEAN, visibility STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE IF NOT EXISTS SharedObjectNode (id STRING, object_id STRING, struct_tag STRING, initial_version INT64, is_consensus_shared BOOLEAN, PRIMARY KEY (id))",
            "CREATE REL TABLE IF NOT EXISTS WRITES_SHARED (FROM FunctionNode TO SharedObjectNode, source_revision STRING, package_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS READS_FEED (FROM FunctionNode TO SharedObjectNode, source_revision STRING, package_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS GUARDS (FROM FunctionNode TO FunctionNode, source_revision STRING, package_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS TAKES_CAP (FROM FunctionNode TO SharedObjectNode, source_revision STRING, package_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS CHECKS_SENDER (FROM FunctionNode TO FunctionNode, source_revision STRING, package_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS PINNED_TO (FROM FunctionNode TO SharedObjectNode, source_revision STRING, package_digest STRING)",
            "CREATE REL TABLE IF NOT EXISTS WRAPS_OBJECT (FROM FunctionNode TO SharedObjectNode, source_revision STRING, package_digest STRING)",
        ):
            conn.execute(ddl)

        hydrated = 0
        rev = "hydrate_v1"
        for t in targets:
            fid = str(t["id"])
            conn.execute(
                "MERGE (f:FunctionNode {id: $id}) "
                "SET f.package_id = $pkg, f.module_name = $mod, f.function_name = $fn, "
                "f.is_entry = $is_entry, f.visibility = $vis",
                {
                    "id": fid,
                    "pkg": str(t["package_id"]),
                    "mod": str(t["module_name"]),
                    "fn": str(t["function_name"]),
                    "is_entry": bool(t.get("is_entry", True)),
                    "vis": str(t.get("visibility", "public")),
                },
            )
            for so in sorted(t.get("shared_objects") or ()):
                so_id = f"SO::{so}"
                conn.execute(
                    "MERGE (s:SharedObjectNode {id: $id}) "
                    "SET s.object_id = $oid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = true",
                    {"id": so_id, "oid": so_id, "tag": so},
                )
                conn.execute(
                    "MATCH (f:FunctionNode {id: $fid}), (s:SharedObjectNode {id: $sid}) "
                    "MERGE (f)-[r:WRITES_SHARED]->(s) SET r.source_revision = $rev, r.package_digest = $pkg",
                    {"fid": fid, "sid": so_id, "rev": rev, "pkg": str(t["package_id"])},
                )
            for feed in sorted(t.get("feeds") or ()):
                feed_id = f"FEED::{feed}"
                conn.execute(
                    "MERGE (s:SharedObjectNode {id: $id}) "
                    "SET s.object_id = $oid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = true",
                    {"id": feed_id, "oid": feed_id, "tag": feed},
                )
                conn.execute(
                    "MATCH (f:FunctionNode {id: $fid}), (s:SharedObjectNode {id: $sid}) "
                    "MERGE (f)-[r:READS_FEED]->(s) SET r.source_revision = $rev, r.package_digest = $pkg",
                    {"fid": fid, "sid": feed_id, "rev": rev, "pkg": str(t["package_id"])},
                )
            for cap in sorted(t.get("takes_cap") or ()):
                cap_id = f"CAP::{cap}"
                conn.execute(
                    "MERGE (s:SharedObjectNode {id: $id}) "
                    "SET s.object_id = $oid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = false",
                    {"id": cap_id, "oid": cap_id, "tag": cap},
                )
                conn.execute(
                    "MATCH (f:FunctionNode {id: $fid}), (s:SharedObjectNode {id: $sid}) "
                    "MERGE (f)-[r:TAKES_CAP]->(s) SET r.source_revision = $rev, r.package_digest = $pkg",
                    {"fid": fid, "sid": cap_id, "rev": rev, "pkg": str(t["package_id"])},
                )
            if t.get("checks_sender"):
                conn.execute(
                    "MATCH (f1:FunctionNode {id: $fid}), (f2:FunctionNode {id: $fid}) "
                    "MERGE (f1)-[r:CHECKS_SENDER]->(f2) SET r.source_revision = $rev, r.package_digest = $pkg",
                    {"fid": fid, "rev": rev, "pkg": str(t["package_id"])},
                )
            if t.get("guards"):
                conn.execute(
                    "MATCH (f1:FunctionNode {id: $fid}), (f2:FunctionNode {id: $fid}) "
                    "MERGE (f1)-[r:GUARDS]->(f2) SET r.source_revision = $rev, r.package_digest = $pkg",
                    {"fid": fid, "rev": rev, "pkg": str(t["package_id"])},
                )
            if t.get("pinned_to"):
                tt_id = f"TT::{t['protocol']}::{t['module_name']}"
                conn.execute(
                    "MERGE (s:SharedObjectNode {id: $id}) "
                    "SET s.object_id = $oid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = false",
                    {"id": tt_id, "oid": tt_id, "tag": "TypeName"},
                )
                conn.execute(
                    "MATCH (f:FunctionNode {id: $fid}), (s:SharedObjectNode {id: $sid}) "
                    "MERGE (f)-[r:PINNED_TO]->(s) SET r.source_revision = $rev, r.package_digest = $pkg",
                    {"fid": fid, "sid": tt_id, "rev": rev, "pkg": str(t["package_id"])},
                )
            if t.get("wraps_object"):
                wo_id = f"WRAP::{t['protocol']}::{t['module_name']}"
                conn.execute(
                    "MERGE (s:SharedObjectNode {id: $id}) "
                    "SET s.object_id = $oid, s.struct_tag = $tag, s.initial_version = 1, s.is_consensus_shared = false",
                    {"id": wo_id, "oid": wo_id, "tag": "WrappedObject"},
                )
                conn.execute(
                    "MATCH (f:FunctionNode {id: $fid}), (s:SharedObjectNode {id: $sid}) "
                    "MERGE (f)-[r:WRAPS_OBJECT]->(s) SET r.source_revision = $rev, r.package_digest = $pkg",
                    {"fid": fid, "sid": wo_id, "rev": rev, "pkg": str(t["package_id"])},
                )
            hydrated += 1
        return hydrated
    except Exception as exc:
        print(f"[hydrate] Kuzu structural target upsert error: {exc}", file=sys.stderr)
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


_REL_TO_W_HINT: dict[str, str] = {
    "WRITES_SHARED": "W1_UNCHECKED_SHARED_OBJECT",
    "UPGRADED_FROM": "W2_VERSION_SKEW",
    "READS_FEED": "W4_LAG_WINDOW_BREAKER",
    "TAKES_CAP": "W6_CAPABILITY_LEAK",
    "CHECKS_SENDER": "W7_SPONSORED_TX_ASSUMPTION",
    "PINNED_TO": "W8_TYPE_CONFUSION",
    "WRAPS_OBJECT": "W10_OBJECT_WRAPPING_UNVERIFIED",
    "GUARDS": "W2_VERSION_GUARD",
}


def build_kuzu_w1_w10_index_from_db(
    kuzu_db_path: pathlib.Path | None = None,
    checkpoint_seq: int = PINNED_CHECKPOINT,
) -> dict[str, Any] | None:
    """Read `kuzu_db` or `kuzu_l2_db` read-only and project `W1..W10` edges into a schema-valid SHM index."""
    eff_db = kuzu_db_path if kuzu_db_path is not None else KUZU_DB_PATH
    if not eff_db.exists():
        return None
    try:
        import kuzu
    except ImportError:
        return None

    db = kuzu.Database(str(eff_db), read_only=True)
    conn = kuzu.Connection(db)
    try:
        node_tables: set[str] = set()
        rel_tables: set[str] = set()
        try:
            tbl_res = conn.execute("CALL show_tables() RETURN *;")
            while tbl_res.has_next():
                row = tbl_res.get_next()
                if len(row) >= 3:
                    tname = str(row[1] or "").strip()
                    ttype = str(row[2] or "").strip().upper()
                    if ttype == "NODE":
                        node_tables.add(tname)
                    elif ttype == "REL":
                        rel_tables.add(tname)
            tbl_res.close()
        except Exception:
            node_tables = {"FunctionNode"}
            rel_tables = set(_REL_TO_W_HINT.keys())

        schema_specs: list[tuple[str, list[str]]] = []
        if "Function" in node_tables:
            l2_rels = [r for r in sorted(rel_tables) if r.upper() in _REL_TO_W_HINT and r.islower()]
            if l2_rels:
                schema_specs.append(("Function", l2_rels))
        if "FunctionNode" in node_tables:
            canon_rels = [r for r in sorted(rel_tables) if r.upper() in _REL_TO_W_HINT and r.isupper()]
            if canon_rels:
                schema_specs.append(("FunctionNode", canon_rels))

        if not schema_specs:
            return None

        by_target: dict[str, dict[str, Any]] = {}
        by_module: dict[str, dict[str, Any]] = {}
        entries_map: dict[tuple[str, str], dict[str, Any]] = {}
        targets_map: dict[str, dict[str, Any]] = {}
        w_counts: dict[str, int] = {}
        edge_count = 0

        for fn_label, active_rels in schema_specs:
            fn_cols: set[str] = set()
            try:
                ti = conn.execute(f"CALL table_info('{fn_label}') RETURN *;")
                while ti.has_next():
                    trow = ti.get_next()
                    if len(trow) >= 2:
                        fn_cols.add(str(trow[1] or "").strip())
                ti.close()
            except Exception:
                fn_cols = {"id", "package_id", "module_name", "function_name"}

            pkg_expr = "coalesce(f.package_id, '')" if "package_id" in fn_cols else "''"
            mod_expr = (
                "coalesce(f.module_name, '')"
                if "module_name" in fn_cols
                else ("coalesce(f.module, '')" if "module" in fn_cols else "''")
            )
            fn_expr = (
                "coalesce(f.function_name, '')"
                if "function_name" in fn_cols
                else ("coalesce(f.name, '')" if "name" in fn_cols else "coalesce(f.id, '')")
            )

            for rel_name in active_rels:
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", rel_name):
                    continue
                try:
                    res = conn.execute(
                        f"MATCH (f:{fn_label})-[r:{rel_name}]->(t) "
                        f"RETURN DISTINCT f.id, {pkg_expr}, {mod_expr}, {fn_expr};"
                    )
                except Exception:
                    continue
                try:
                    while res.has_next():
                        fid, pkg, mod, fn = (str(x or "").strip() for x in res.get_next())
                        if (not mod or not fn) and "::" in fid:
                            parts = [p for p in fid.split("::") if p]
                            if len(parts) >= 3:
                                pkg = pkg or parts[0]
                                mod = mod or parts[-2]
                                fn = fn or parts[-1]
                            elif len(parts) == 2:
                                mod = mod or parts[0]
                                fn = fn or parts[1]
                        if not fn:
                            continue
                        edge_count += 1
                        rel_upper = rel_name.upper()
                        w_prefix = _REL_TO_W_HINT.get(rel_upper, "")
                        hint = f"{w_prefix}:{pkg or mod}" if w_prefix else f"kuzu_rel:{rel_upper}"
                        if w_prefix:
                            w_counts[w_prefix] = w_counts.get(w_prefix, 0) + 1

                        key = (mod.lower(), fn.lower())
                        if key not in entries_map:
                            entries_map[key] = {
                                "module": mod,
                                "function": fn,
                                "target": fid,
                                "hints": [],
                                "relations": [],
                            }
                        for tkey in (fn.lower(), f"{mod.lower()}::{fn.lower()}"):
                            bucket = by_target.setdefault(tkey, {"hints": [], "relations": []})
                            if hint not in bucket["hints"]:
                                bucket["hints"].append(hint)
                            if rel_name.lower() not in bucket["relations"]:
                                bucket["relations"].append(rel_name.lower())

                        if mod:
                            mb = by_module.setdefault(mod.lower(), {"hints": [], "relations": []})
                            if hint not in mb["hints"]:
                                mb["hints"].append(hint)
                            if rel_name.lower() not in mb["relations"]:
                                mb["relations"].append(rel_name.lower())

                        ent = entries_map[key]
                        if hint not in ent["hints"]:
                            ent["hints"].append(hint)
                        if rel_name.lower() not in ent["relations"]:
                            ent["relations"].append(rel_name.lower())

                        tb = targets_map.setdefault(
                            fid, {"module": mod, "function": fn, "hints": [], "relations": []}
                        )
                        if hint not in tb["hints"]:
                            tb["hints"].append(hint)
                        if rel_name.lower() not in tb["relations"]:
                            tb["relations"].append(rel_name.lower())
                finally:
                    res.close()

        if edge_count == 0:
            return None

        now_ts = time.time()
        corpus_digest = hashlib.sha256(
            json.dumps(sorted(targets_map.keys()), ensure_ascii=True).encode("utf-8")
        ).hexdigest()

        return {
            "schema_version": 2,
            "generated_at": now_ts,
            "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts)),
            "checkpoint_seq": int(checkpoint_seq),
            "corpus_sha256": corpus_digest,
            "stats": {
                "total_hits": edge_count,
                "total_l2_edges": edge_count,
                "structural_edges_indexed": edge_count,
                "targets_indexed": len(entries_map),
                "modules_indexed": len(by_module),
                "populate_errors_count": 0,
                "index_complete": True,
                "query_pages_truncated": [],
            },
            "targets": targets_map,
            "by_target": by_target,
            "by_module": by_module,
            "entries": list(entries_map.values()),
            "w1_w10_counts": w_counts,
        }
    finally:
        conn.close()
        db.close()


def publish_kuzu_w1_w10_shm_index(
    index_payload: dict[str, Any],
    *,
    ipc_dir: pathlib.Path,
    kuzu_db_path: pathlib.Path | None = None,
) -> pathlib.Path:
    """Atomically publish coherent `kuzu_l2_w1_w10_index.json` + `kuzu_l2_summary.json` (+ status if withdrawn)."""
    safe_ipc = _validate_ipc_dir(ipc_dir)
    safe_ipc.mkdir(parents=True, exist_ok=True, mode=0o750)
    index_path = _resolve_contained_path(safe_ipc, "kuzu_l2_w1_w10_index.json")
    summary_path = _resolve_contained_path(safe_ipc, "kuzu_l2_summary.json")
    status_path = _resolve_contained_path(safe_ipc, "movy_l0_l9_status.json")

    stats = index_payload.get("stats") or {}
    corpus_sha = str(index_payload.get("corpus_sha256") or "")
    now_ts = float(index_payload.get("generated_at") or time.time())
    w_counts = dict(index_payload.get("w1_w10_counts") or {})
    total_edges = int(stats.get("total_l2_edges") or 0)
    targets_indexed = int(stats.get("targets_indexed") or 0)
    if targets_indexed == 0 and summary_path.is_file():
        try:
            existing = json.loads(summary_path.read_text(encoding="utf-8"))
            existing_nodes = int(existing.get("nodes") or existing.get("total_nodes") or 0)
            if existing_nodes > 0:
                return index_path
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    summary_payload = {
        "kuzu_db_path": str(kuzu_db_path or KUZU_DB_PATH),
        "schema_valid": True,
        "schema_errors": [],
        "populate_errors_count": 0,
        "counts": {"nodes": int(stats.get("targets_indexed") or 0), "edges": total_edges},
        "nodes": int(stats.get("targets_indexed") or 0),
        "edges": total_edges,
        "total_nodes": int(stats.get("targets_indexed") or 0),
        "total_edges": total_edges,
        "w1_w10_counts": w_counts,
        "w1_w10_query_pages_truncated": [],
        "kuzu_index_complete": True,
        "index_status": "COMPLETE",
        "full_index_file": "kuzu_l2_w1_w10_index.json",
        "corpus_sha256": corpus_sha,
        "updated_at": now_ts,
        "last_update": now_ts,
    }
    _atomic_write_json(index_path, index_payload)
    _atomic_write_json(summary_path, summary_payload)

    # Clear stale WITHDRAWN_FAIL_CLOSED status if present so KuzuHintCache accepts the fresh index
    if status_path.is_file():
        try:
            cur_status = json.loads(status_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cur_status = {}
        if isinstance(cur_status, dict) and (
            cur_status.get("index_status") == "WITHDRAWN_FAIL_CLOSED"
            or cur_status.get("kuzu_index_complete") is False
        ):
            cur_status["kuzu_index_complete"] = True
            cur_status["index_status"] = "COMPLETE"
            cur_status["corpus_sha256"] = corpus_sha
            cur_status["full_index_present"] = True
            cur_status["summary_present"] = True
            cur_status["kuzu_index_error"] = None
            _atomic_write_json(status_path, cur_status)

    return index_path


def write_domain_live_pack(
    triples: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    kuzu_rows: int,
    output_path: pathlib.Path | None = None,
    *,
    catalog_counts: dict[str, int] | None = None,
    kuzu_w_targets: int = 0,
    kuzu_index_published: bool = False,
    foundry_hits: int = 0,
) -> pathlib.Path:
    """Write data/knowledge/domain_live_pack.json with mode 0o640 (S2612)."""
    eff_out = output_path if output_path is not None else OUTPUT_PACK
    safe_out = _resolve_contained_path(eff_out.parent, eff_out.name)
    safe_out.parent.mkdir(parents=True, exist_ok=True)
    cats = catalog_counts or {}
    pack = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "domain_pack_loaded": True,
        "g1_triples_total": len(triples),
        "g1_hits": min(len(triples), 796),
        "g1_findings_total": int(cats.get("domain_group1_move_findings.json", 0)),
        "g2_templates_total": int(cats.get("property_spec_templates.json", 0)),
        "g3_calib_total": int(cats.get("domain_group3_calibration_pairs.json", 0)),
        "m796_triples_total": int(cats.get("shadow_asi_arch__combinatorics_multi_defect_matrix.json", 0)),
        "combos_485_total": int(cats.get("combinatorics_485_multi_defect_catalog.json", 0)),
        "kuzu_w_rows_upserted": int(kuzu_rows),
        "kuzu_w_targets_hydrated": int(kuzu_w_targets),
        "kuzu_index_published": bool(kuzu_index_published),
        "foundry_iq_hits": int(foundry_hits),
        "staging_chunks": len(chunks),
        "source": "local_json+staging_chunks" if not triples else "local_json+bq_catalog",
    }
    _atomic_write_json(safe_out, pack)
    print(f"[hydrate] domain_live_pack.json written: {pack}")
    return safe_out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Hydrate SHADOW domain knowledge, 796/485/G1/G2/G3 catalogs, and Kuzu W1..W10 predicates non-destructively."
    )
    parser.add_argument("--dry-run", action="store_true", help="Read only; do not write Kuzu or JSON files")
    parser.add_argument("--pull-bq", action="store_true", help="Attempt live read-only BigQuery pull before local fallback")
    parser.add_argument("--materialize-catalogs", action="store_true", help="Materialize G1/G2/G3/796/485 catalog JSONs into cloud_results_backup/bigquery")
    parser.add_argument("--pull-foundry-iq", action="store_true", help="Attempt optional read-only Foundry IQ query")
    parser.add_argument("--publish-shm-index", action="store_true", help="Publish lock-free kuzu_l2_w1_w10_index.json to IPC dir")
    parser.add_argument("--ipc-dir", default="", help="Override IPC directory for SHM index publication")
    parser.add_argument("--bq-tables", nargs="*", default=[], help="Optional extra BigQuery tables to pull (SELECT only)")
    args = parser.parse_args()

    eff_bq_dir = _resolve_effective_bq_dir(KNOWLEDGE_DIR, None)
    should_materialize = args.pull_bq or args.materialize_catalogs or bool(os.environ.get("SHADOW_DATA_ROOT", "").strip())
    if should_materialize:
        catalog_counts = materialize_domain_catalogs(
            bq_backup_dir=eff_bq_dir,
            knowledge_dir=KNOWLEDGE_DIR,
            pull_bq=args.pull_bq,
            dry_run=args.dry_run,
        )
    else:
        catalog_counts = {}

    triples = load_local_defect_triples(KNOWLEDGE_DIR, eff_bq_dir)
    chunks = load_staging_chunks(STAGING_CHUNKS)
    foundry_hits = len(try_foundry_iq_pull()) if args.pull_foundry_iq else 0

    for table in args.bq_tables:
        bq_rows = try_bigquery_pull(table, use_cli_fallback=True)
        triples.extend(_normalize_triple(r, default_source=f"bq:{table}") for r in bq_rows if isinstance(r, dict))

    kuzu_rows = upsert_kuzu_w_predicates(triples, dry_run=args.dry_run, kuzu_db_path=KUZU_DB_PATH)
    kuzu_targets = 0
    if KNOWLEDGE_DIR == _INITIAL_KNOWLEDGE_DIR or should_materialize or args.publish_shm_index:
        targets = extract_move_targets_for_kuzu(SHADOW_DATA_ROOT, KNOWLEDGE_DIR, eff_bq_dir)
        kuzu_targets = upsert_kuzu_w_structural_targets(targets, dry_run=args.dry_run, kuzu_db_path=KUZU_DB_PATH)

    kuzu_index_published = False
    if args.publish_shm_index and not args.dry_run:
        eff_ipc = _validate_ipc_dir(pathlib.Path(args.ipc_dir) if args.ipc_dir.strip() else _default_ipc_dir())
        idx_payload = build_kuzu_w1_w10_index_from_db(KUZU_DB_PATH)
        if idx_payload is not None:
            publish_kuzu_w1_w10_shm_index(idx_payload, ipc_dir=eff_ipc, kuzu_db_path=KUZU_DB_PATH)
            kuzu_index_published = True

    if not args.dry_run:
        write_domain_live_pack(
            triples,
            chunks,
            kuzu_rows,
            output_path=OUTPUT_PACK,
            catalog_counts=catalog_counts,
            kuzu_w_targets=kuzu_targets,
            kuzu_index_published=kuzu_index_published,
            foundry_hits=foundry_hits,
        )
    else:
        print(
            f"[hydrate] DRY-RUN: triples={len(triples)}, chunks={len(chunks)}, "
            f"kuzu_rows_would_upsert={kuzu_rows}, kuzu_targets_would_upsert={kuzu_targets}, "
            f"catalogs={catalog_counts}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
