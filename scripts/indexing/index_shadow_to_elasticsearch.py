#!/usr/bin/env python3
"""Index SHADOW Markdown docs, Rust crates/modules/symbols, and domain knowledge to Elasticsearch.

Supports:
- Markdown chunking by heading with git commit, relative path, and GitHub-style #anchor
- Hybrid BM25 + dense_vector (cosine kNN) embeddings
- All Rust crates, modules, and symbols across rust_controller/, crates/, adapters/, crates_movy_adapted/
- Full domain knowledge (data/knowledge/, data/findings/, domain_gap_hypotheses.json,
  leontief_atlas_priors.json, 100PLUS_FINDINGS_BATCH_VERIFICATION_RECEIPT.json)
- --dry-run / NDJSON bulk export (--out) and live --push via ELASTIC_ENDPOINT or ELASTIC_CLOUD_ID + ELASTIC_API_KEY
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Iterator

import numpy as np
import requests

DEFAULT_INDEX_NAME = "shadow-knowledge-v1"
DEFAULT_VECTOR_DIMS = 384
DEFAULT_BATCH_SIZE = 500
RUST_ROOTS = ("rust_controller", "crates", "adapters", "crates_movy_adapted")
PYTHON_ROOTS = ("src/sui_audit_workflow", "edge_memory", "scripts")
MAX_TEXT_CHARS = 32_000

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_RUST_SYMBOL_RE = re.compile(
    r"^(?P<vis>pub(?:\([^)]+\))?\s+)?"
    r"(?:async\s+|unsafe\s+|const\s+|extern\s+(?:\"[^\"]+\"\s+)?)*"
    r"(?P<kind>fn|struct|enum|trait|impl|mod|type|const|static|macro_rules!)\s+"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_:<>\s]*)"
)


def get_git_commit(repo_root: Path) -> str:
    """Return current HEAD commit SHA, or 'unknown' outside a git checkout."""
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        return out or "unknown"
    except (subprocess.SubprocessError, OSError):
        return "unknown"


def compute_dense_vector(text: str, dims: int = DEFAULT_VECTOR_DIMS) -> list[float]:
    """Compute a deterministic L2-normalized signed feature-hashing vector for cosine kNN."""
    if dims <= 0:
        raise ValueError(f"dims must be positive, got {dims}")

    vec = np.zeros(dims, dtype=np.float32)
    normalized = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if not normalized:
        vec[0] = 1.0
        return vec.tolist()

    tokens = re.findall(r"[a-z0-9_]{2,}", normalized)
    features: list[tuple[str, float]] = []
    for tok in tokens[:512]:
        features.append((f"w:{tok}", 1.0))
    for i in range(min(len(tokens) - 1, 256)):
        features.append((f"b:{tokens[i]}_{tokens[i + 1]}", 0.7))

    # Character 4-grams capture subword/identifier similarity (e.g. CamelCase/snake_case).
    compact = normalized[:2048]
    for i in range(max(0, len(compact) - 3)):
        gram = compact[i : i + 4]
        if not gram.isspace():
            features.append((f"c:{gram}", 0.25))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little")
        idx = h % dims
        sign = 1.0 if ((h >> 63) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = float(np.linalg.norm(vec))
    if norm == 0.0:
        vec[0] = 1.0
    else:
        vec /= norm
    return [round(float(x), 6) for x in vec]


def slugify_anchor(heading: str) -> str:
    """Create a GitHub-style markdown heading anchor slug."""
    slug = heading.strip().lower()
    slug = re.sub(r"[`*_~\[\]()]", "", slug)
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"\s+", "-", slug).strip("-")
    return slug or "section"


def chunk_markdown(
    content: str,
    rel_path: str,
    commit: str,
    dims: int = DEFAULT_VECTOR_DIMS,
) -> list[dict[str, Any]]:
    """Split a Markdown document into heading-scoped chunks with commit, path, and #anchor."""
    lines = content.splitlines()
    chunks: list[dict[str, Any]] = []
    seen_anchors: Counter[str] = Counter()

    in_fence = False
    fence_marker = ""
    current_heading = Path(rel_path).stem
    current_level = 1
    current_anchor = slugify_anchor(current_heading)
    buf: list[str] = []
    doc_title = ""

    def flush_chunk() -> None:
        body = "\n".join(buf).strip()
        if not body:
            return
        text = body[:MAX_TEXT_CHARS]
        doc_id = hashlib.sha256(
            f"md:{rel_path}:{current_anchor}:{len(chunks)}".encode("utf-8")
        ).hexdigest()[:24]
        chunks.append(
            {
                "_id": doc_id,
                "doc_type": "markdown_chunk",
                "commit": commit,
                "path": rel_path,
                "anchor": f"#{current_anchor}",
                "title": doc_title or Path(rel_path).name,
                "heading": current_heading,
                "heading_level": current_level,
                "chunk_index": len(chunks),
                "char_count": len(text),
                "text": text,
                "embedding": compute_dense_vector(f"{current_heading}\n{text}", dims=dims),
            }
        )

    for line in lines:
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif line.strip().startswith(fence_marker):
                in_fence = False
                fence_marker = ""
            buf.append(line)
            continue

        if not in_fence:
            h_match = _HEADING_RE.match(line)
            if h_match:
                flush_chunk()
                buf = [line]
                current_level = len(h_match.group(1))
                current_heading = h_match.group(2).strip()
                if not doc_title and current_level == 1:
                    doc_title = current_heading
                base_slug = slugify_anchor(current_heading)
                count = seen_anchors[base_slug]
                seen_anchors[base_slug] += 1
                current_anchor = base_slug if count == 0 else f"{base_slug}-{count}"
                continue

        buf.append(line)

    flush_chunk()
    return chunks


def collect_markdown_documents(
    repo_root: Path,
    commit: str,
    dims: int = DEFAULT_VECTOR_DIMS,
) -> list[dict[str, Any]]:
    """Collect and chunk all Markdown files in root and docs/."""
    md_files: list[Path] = sorted(repo_root.glob("*.md"))
    docs_dir = repo_root / "docs"
    if docs_dir.exists():
        md_files.extend(sorted(docs_dir.rglob("*.md")))

    docs: list[dict[str, Any]] = []
    seen_paths: set[Path] = set()
    for path in md_files:
        if not path.is_file() or path in seen_paths:
            continue
        seen_paths.add(path)
        rel_path = path.relative_to(repo_root).as_posix()
        content = path.read_text(encoding="utf-8", errors="replace")
        docs.extend(chunk_markdown(content, rel_path, commit, dims=dims))
    return docs


def _find_crate_for_file(file_path: Path, crate_roots: dict[Path, str]) -> str:
    for parent in [file_path.parent, *file_path.parents]:
        if parent in crate_roots:
            return crate_roots[parent]
    return file_path.parts[0] if file_path.parts else "unknown"


def _rust_module_path(file_path: Path, crate_dir: Path, crate_name: str) -> str:
    try:
        rel = file_path.relative_to(crate_dir)
    except ValueError:
        return crate_name
    parts = list(rel.with_suffix("").parts)
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] in ("mod", "lib", "main"):
        parts = parts[:-1]
    return "::".join([crate_name, *parts]) if parts else crate_name


def parse_cargo_toml(
    toml_path: Path,
    repo_root: Path,
    commit: str,
    dims: int = DEFAULT_VECTOR_DIMS,
) -> dict[str, Any]:
    """Parse a Cargo.toml manifest into an indexable rust_crate document."""
    raw = toml_path.read_text(encoding="utf-8", errors="replace")
    rel_path = toml_path.relative_to(repo_root).as_posix()
    parsed: dict[str, Any] = {}
    try:
        parsed = tomllib.loads(raw)
    except tomllib.TOMLDecodeError:
        parsed = {}

    pkg = parsed.get("package", {}) if isinstance(parsed, dict) else {}
    crate_name = str(pkg.get("name") or toml_path.parent.name)
    crate_version = str(pkg.get("version") or "0.0.0")
    deps = sorted(list((parsed.get("dependencies") or {}).keys())) if isinstance(parsed, dict) else []
    text = f"Rust crate {crate_name} v{crate_version} ({rel_path})\nDependencies: {', '.join(deps)}\n{raw[:MAX_TEXT_CHARS]}"
    doc_id = hashlib.sha256(f"crate:{rel_path}".encode("utf-8")).hexdigest()[:24]
    return {
        "_id": doc_id,
        "doc_type": "rust_crate",
        "commit": commit,
        "path": rel_path,
        "crate_name": crate_name,
        "crate_version": crate_version,
        "dependencies": deps,
        "text": text[:MAX_TEXT_CHARS],
        "embedding": compute_dense_vector(text, dims=dims),
    }


def extract_rust_symbols(
    source: str,
    rel_path: str,
    crate_name: str,
    module_path: str,
    commit: str,
    dims: int = DEFAULT_VECTOR_DIMS,
) -> list[dict[str, Any]]:
    """Extract Rust symbols (fn, struct, enum, trait, impl, mod, type, const, static, macro_rules!)."""
    symbols: list[dict[str, Any]] = []
    lines = source.splitlines()
    doc_buf: list[str] = []

    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if stripped.startswith("///") or stripped.startswith("//!"):
            doc_buf.append(stripped[3:].strip())
            continue
        if stripped.startswith("#["):
            continue

        match = _RUST_SYMBOL_RE.match(stripped)
        if match:
            vis = (match.group("vis") or "private").strip()
            kind = match.group("kind").strip()
            raw_name = match.group("name").strip()
            name = raw_name.split("{")[0].split("(")[0].split(";")[0].strip()
            if kind == "impl":
                name = raw_name.split("{")[0].strip()
            doc_comment = " ".join(doc_buf).strip()
            doc_buf = []
            sig = stripped.split("{")[0].strip()
            text = f"{crate_name}::{module_path} {kind} {name}\n{sig}\n{doc_comment}".strip()
            doc_id = hashlib.sha256(
                f"rs_sym:{rel_path}:{idx}:{kind}:{name}".encode("utf-8")
            ).hexdigest()[:24]
            symbols.append(
                {
                    "_id": doc_id,
                    "doc_type": "rust_symbol",
                    "commit": commit,
                    "path": rel_path,
                    "crate_name": crate_name,
                    "module_path": module_path,
                    "symbol_name": name,
                    "symbol_kind": kind,
                    "visibility": vis,
                    "line": idx,
                    "signature": sig[:512],
                    "text": text[:MAX_TEXT_CHARS],
                    "embedding": compute_dense_vector(text, dims=dims),
                }
            )
        elif stripped:
            doc_buf = []

    return symbols


def collect_rust_documents(
    repo_root: Path,
    commit: str,
    dims: int = DEFAULT_VECTOR_DIMS,
) -> list[dict[str, Any]]:
    """Index all Cargo crates, Rust modules, and extracted symbols under RUST_ROOTS."""
    docs: list[dict[str, Any]] = []
    crate_dirs: dict[Path, str] = {}

    for root_name in RUST_ROOTS:
        root_dir = repo_root / root_name
        if not root_dir.exists():
            continue
        for toml_path in sorted(root_dir.rglob("Cargo.toml")):
            if "target" in toml_path.parts:
                continue
            crate_doc = parse_cargo_toml(toml_path, repo_root, commit, dims=dims)
            docs.append(crate_doc)
            crate_dirs[toml_path.parent] = crate_doc["crate_name"]

    for root_name in RUST_ROOTS:
        root_dir = repo_root / root_name
        if not root_dir.exists():
            continue
        for rs_path in sorted(root_dir.rglob("*.rs")):
            if "target" in rs_path.parts:
                continue
            rel_path = rs_path.relative_to(repo_root).as_posix()
            crate_name = _find_crate_for_file(rs_path, crate_dirs)
            crate_dir = next(
                (p for p in [rs_path.parent, *rs_path.parents] if p in crate_dirs),
                root_dir,
            )
            module_path = _rust_module_path(rs_path, crate_dir, crate_name)
            source = rs_path.read_text(encoding="utf-8", errors="replace")
            symbols = extract_rust_symbols(
                source, rel_path, crate_name, module_path, commit, dims=dims
            )
            mod_id = hashlib.sha256(f"rs_mod:{rel_path}".encode("utf-8")).hexdigest()[:24]
            mod_text = f"Rust module {module_path} ({rel_path})\n{source[:MAX_TEXT_CHARS]}"
            docs.append(
                {
                    "_id": mod_id,
                    "doc_type": "rust_module",
                    "commit": commit,
                    "path": rel_path,
                    "crate_name": crate_name,
                    "module_path": module_path,
                    "symbol_count": len(symbols),
                    "symbol_names": [s["symbol_name"] for s in symbols[:128]],
                    "text": mod_text[:MAX_TEXT_CHARS],
                    "embedding": compute_dense_vector(mod_text, dims=dims),
                }
            )
            docs.extend(symbols)

    return docs


def _make_domain_doc(
    doc_id_seed: str,
    doc_type: str,
    rel_path: str,
    commit: str,
    text: str,
    dims: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    bounded = text[:MAX_TEXT_CHARS]
    doc: dict[str, Any] = {
        "_id": hashlib.sha256(doc_id_seed.encode("utf-8")).hexdigest()[:24],
        "doc_type": doc_type,
        "commit": commit,
        "path": rel_path,
        "text": bounded,
        "embedding": compute_dense_vector(bounded, dims=dims),
    }
    if extra:
        doc.update(extra)
    return doc


def collect_domain_knowledge_documents(
    repo_root: Path,
    commit: str,
    dims: int = DEFAULT_VECTOR_DIMS,
) -> list[dict[str, Any]]:
    """Index domain knowledge, findings, Leontief priors, hypotheses, and verification receipt."""
    docs: list[dict[str, Any]] = []

    # 1. data/knowledge/*
    knowledge_dir = repo_root / "data" / "knowledge"
    if knowledge_dir.exists():
        for path in sorted(knowledge_dir.rglob("*")):
            if not path.is_file():
                continue
            rel_path = path.relative_to(repo_root).as_posix()
            raw = path.read_text(encoding="utf-8", errors="replace")
            if path.suffix.lower() == ".md":
                docs.extend(chunk_markdown(raw, rel_path, commit, dims=dims))
            else:
                docs.append(
                    _make_domain_doc(
                        f"knowledge:{rel_path}",
                        "domain_knowledge",
                        rel_path,
                        commit,
                        f"Knowledge artifact {rel_path}\n{raw}",
                        dims,
                    )
                )

    # 2. data/memory/domain_gap_hypotheses.json
    hyp_path = repo_root / "data" / "memory" / "domain_gap_hypotheses.json"
    if hyp_path.exists():
        rel_path = hyp_path.relative_to(repo_root).as_posix()
        data = json.loads(hyp_path.read_text(encoding="utf-8"))
        summary_meta = {k: v for k, v in data.items() if k != "hypotheses"}
        docs.append(
            _make_domain_doc(
                f"hyp_summary:{rel_path}",
                "domain_gap_summary",
                rel_path,
                commit,
                f"Domain gap hypotheses summary\n{json.dumps(summary_meta, ensure_ascii=False)}",
                dims,
                {"evidence_tier": str(data.get("evidence_tier", ""))},
            )
        )
        for idx, hyp in enumerate(data.get("hypotheses") or []):
            proto = str(hyp.get("protocol") or hyp.get("protocol_slug") or "")
            fn_name = str(hyp.get("module_fn") or "")
            tags = str(hyp.get("defect_tags") or "")
            text = f"Hypothesis #{idx + 1} [{proto}] {fn_name} {tags}\n{json.dumps(hyp, ensure_ascii=False)}"
            docs.append(
                _make_domain_doc(
                    f"hyp:{rel_path}:{idx}:{proto}:{fn_name}",
                    "domain_gap_hypothesis",
                    rel_path,
                    commit,
                    text,
                    dims,
                    {"protocol": proto, "evidence_tier": str(data.get("evidence_tier", ""))},
                )
            )

    # 3. data/findings/*
    findings_dir = repo_root / "data" / "findings"
    if findings_dir.exists():
        for path in sorted(findings_dir.rglob("*.json")):
            rel_path = path.relative_to(repo_root).as_posix()
            raw = path.read_text(encoding="utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = None

            if isinstance(parsed, dict) and isinstance(parsed.get("findings"), list):
                meta = {k: v for k, v in parsed.items() if k != "findings"}
                docs.append(
                    _make_domain_doc(
                        f"findings_summary:{rel_path}",
                        "findings_bundle",
                        rel_path,
                        commit,
                        f"Findings bundle {rel_path}\n{json.dumps(meta, ensure_ascii=False)}",
                        dims,
                    )
                )
                for idx, item in enumerate(parsed["findings"]):
                    proto = str(item.get("protocol") or "") if isinstance(item, dict) else ""
                    tier = str(item.get("evidence_tier") or item.get("tier") or "") if isinstance(item, dict) else ""
                    text = f"Finding {rel_path} #{idx}\n{json.dumps(item, ensure_ascii=False)}"
                    docs.append(
                        _make_domain_doc(
                            f"finding:{rel_path}:{idx}",
                            "domain_finding",
                            rel_path,
                            commit,
                            text,
                            dims,
                            {"protocol": proto, "evidence_tier": tier},
                        )
                    )
            else:
                docs.append(
                    _make_domain_doc(
                        f"findings_raw:{rel_path}",
                        "domain_finding",
                        rel_path,
                        commit,
                        f"Findings artifact {rel_path}\n{raw}",
                        dims,
                    )
                )

    # 4. data/memory/leontief_atlas_priors.json
    priors_path = repo_root / "data" / "memory" / "leontief_atlas_priors.json"
    if priors_path.exists():
        rel_path = priors_path.relative_to(repo_root).as_posix()
        data = json.loads(priors_path.read_text(encoding="utf-8"))
        meta = {k: v for k, v in data.items() if k != "priors"}
        docs.append(
            _make_domain_doc(
                f"priors_summary:{rel_path}",
                "leontief_priors_summary",
                rel_path,
                commit,
                f"Leontief atlas priors summary\n{json.dumps(meta, ensure_ascii=False)}",
                dims,
            )
        )
        for idx, prior in enumerate(data.get("priors") or []):
            proto = str(prior.get("doc_package_key") or "")
            fn_name = str(prior.get("module_fn") or "")
            text = f"Leontief prior [{proto}] {fn_name}\n{json.dumps(prior, ensure_ascii=False)}"
            docs.append(
                _make_domain_doc(
                    f"prior:{rel_path}:{idx}:{proto}:{fn_name}",
                    "leontief_atlas_prior",
                    rel_path,
                    commit,
                    text,
                    dims,
                    {"protocol": proto},
                )
            )

    # 5. artifacts/inventory_checks/100PLUS_FINDINGS_BATCH_VERIFICATION_RECEIPT.json
    receipt_path = (
        repo_root / "artifacts" / "inventory_checks" / "100PLUS_FINDINGS_BATCH_VERIFICATION_RECEIPT.json"
    )
    if receipt_path.exists():
        rel_path = receipt_path.relative_to(repo_root).as_posix()
        data = json.loads(receipt_path.read_text(encoding="utf-8"))
        docs.append(
            _make_domain_doc(
                f"receipt_summary:{rel_path}",
                "verification_receipt_summary",
                rel_path,
                commit,
                f"100+ Findings Batch Verification Receipt\n{json.dumps(data.get('summary', {}), ensure_ascii=False)}",
                dims,
            )
        )
        for bucket, doc_type in (
            ("verified_findings", "verified_finding_receipt"),
            ("rejected_findings", "rejected_finding_receipt"),
        ):
            for idx, item in enumerate(data.get(bucket) or []):
                proto = str(item.get("protocol") or "") if isinstance(item, dict) else ""
                tier = str(item.get("evidence_tier") or "") if isinstance(item, dict) else ""
                text = f"{bucket} #{idx} [{proto}]\n{json.dumps(item, ensure_ascii=False)}"
                docs.append(
                    _make_domain_doc(
                        f"receipt:{bucket}:{idx}:{proto}",
                        doc_type,
                        rel_path,
                        commit,
                        text,
                        dims,
                        {"protocol": proto, "evidence_tier": tier},
                    )
                )

    return docs


def collect_python_and_schema_documents(
    repo_root: Path,
    commit: str,
    dims: int = DEFAULT_VECTOR_DIMS,
) -> list[dict[str, Any]]:
    """Index allowlisted Python modules, schemas/*.json, and out/plan_sections.json Mermaid entries."""
    docs: list[dict[str, Any]] = []

    for root_rel in PYTHON_ROOTS:
        root_dir = repo_root / root_rel
        if not root_dir.is_dir():
            continue
        for py_path in sorted(root_dir.rglob("*.py")):
            if "__pycache__" in py_path.parts or "_archive_202611" in py_path.parts:
                continue
            rel_path = py_path.relative_to(repo_root).as_posix()
            raw = py_path.read_text(encoding="utf-8", errors="replace")
            docs.append(
                _make_domain_doc(
                    f"py:{rel_path}",
                    "python_module",
                    rel_path,
                    commit,
                    f"Python module {rel_path}\n{raw}",
                    dims,
                )
            )

    schemas_dir = repo_root / "schemas"
    if schemas_dir.is_dir():
        for sp in sorted(schemas_dir.glob("*.json")):
            rel_path = sp.relative_to(repo_root).as_posix()
            raw = sp.read_text(encoding="utf-8", errors="replace")
            docs.append(
                _make_domain_doc(
                    f"schema:{rel_path}",
                    "schema_contract",
                    rel_path,
                    commit,
                    f"Schema contract {rel_path}\n{raw}",
                    dims,
                )
            )

    plan_sec_path = repo_root / "out" / "plan_sections.json"
    if plan_sec_path.is_file():
        rel_path = plan_sec_path.relative_to(repo_root).as_posix()
        try:
            plan_data = json.loads(plan_sec_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            plan_data = {}
        sections = plan_data.get("mermaid_diagrams") or plan_data.get("sections") if isinstance(plan_data, dict) else None
        if isinstance(sections, list):
            for idx, sec in enumerate(sections):
                if not isinstance(sec, dict):
                    continue
                title = str(sec.get("heading") or sec.get("title") or sec.get("id") or f"diagram_{idx}")
                text = f"Plan Mermaid {title}\n{json.dumps(sec, ensure_ascii=False)}"
                docs.append(
                    _make_domain_doc(
                        f"plan_sec:{idx}:{title}",
                        "plan_section_mermaid",
                        rel_path,
                        commit,
                        text,
                        dims,
                    )
                )

    return docs


def build_all_documents(
    repo_root: Path,
    dims: int = DEFAULT_VECTOR_DIMS,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Build all indexable documents and return (documents, breakdown_counts)."""
    commit = get_git_commit(repo_root)
    md_docs = collect_markdown_documents(repo_root, commit, dims=dims)
    rust_docs = collect_rust_documents(repo_root, commit, dims=dims)
    domain_docs = collect_domain_knowledge_documents(repo_root, commit, dims=dims)
    py_schema_docs = collect_python_and_schema_documents(repo_root, commit, dims=dims)
    all_docs = md_docs + rust_docs + domain_docs + py_schema_docs
    counts = dict(Counter(d["doc_type"] for d in all_docs))
    counts["total"] = len(all_docs)
    return all_docs, counts


def build_index_mapping(dims: int = DEFAULT_VECTOR_DIMS) -> dict[str, Any]:
    """Return Elasticsearch index settings and mappings for hybrid BM25 + kNN search."""
    return {
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 1,
        },
        "mappings": {
            "properties": {
                "doc_type": {"type": "keyword"},
                "commit": {"type": "keyword"},
                "path": {"type": "keyword"},
                "anchor": {"type": "keyword"},
                "title": {"type": "text"},
                "heading": {"type": "text"},
                "heading_level": {"type": "integer"},
                "chunk_index": {"type": "integer"},
                "char_count": {"type": "integer"},
                "crate_name": {"type": "keyword"},
                "crate_version": {"type": "keyword"},
                "module_path": {"type": "keyword"},
                "symbol_name": {"type": "keyword"},
                "symbol_kind": {"type": "keyword"},
                "visibility": {"type": "keyword"},
                "line": {"type": "integer"},
                "signature": {"type": "text"},
                "protocol": {"type": "keyword"},
                "evidence_tier": {"type": "keyword"},
                "text": {"type": "text"},
                "embedding": {
                    "type": "dense_vector",
                    "dims": dims,
                    "index": True,
                    "similarity": "cosine",
                },
            }
        },
    }


def resolve_elastic_endpoint(
    endpoint: str | None = None,
    cloud_id: str | None = None,
) -> str:
    """Resolve an Elasticsearch HTTPS endpoint from ELASTIC_ENDPOINT or ELASTIC_CLOUD_ID."""
    ep = (endpoint or "").strip().rstrip("/")
    if ep:
        if not ep.startswith(("http://", "https://")):
            ep = f"https://{ep}"
        return ep

    cid = (cloud_id or "").strip()
    if cid:
        if ":" not in cid:
            raise ValueError("Invalid ELASTIC_CLOUD_ID format (expected '<name>:<base64>')")
        _, b64_part = cid.split(":", 1)
        padded = b64_part + "=" * (-len(b64_part) % 4)
        decoded = base64.b64decode(padded).decode("utf-8")
        es_host = decoded.split("$", 1)[0].strip()
        if not es_host:
            raise ValueError("Empty Elasticsearch host in decoded ELASTIC_CLOUD_ID")
        return f"https://{es_host}" if not es_host.startswith(("http://", "https://")) else es_host

    raise ValueError("Missing ELASTIC_ENDPOINT or ELASTIC_CLOUD_ID")


def iter_ndjson_lines(docs: Iterable[dict[str, Any]], index_name: str) -> Iterator[str]:
    """Yield Elasticsearch _bulk NDJSON action and document lines."""
    for doc in docs:
        doc_id = doc.get("_id")
        meta = {"index": {"_index": index_name}}
        if doc_id:
            meta["index"]["_id"] = doc_id
        payload = {k: v for k, v in doc.items() if k != "_id"}
        yield json.dumps(meta, ensure_ascii=False)
        yield json.dumps(payload, ensure_ascii=False)


def write_ndjson_bulk(docs: Iterable[dict[str, Any]], index_name: str, out_path: Path) -> int:
    """Write documents as Elasticsearch _bulk NDJSON to out_path and return document count."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with out_path.open("w", encoding="utf-8") as fh:
        for i, line in enumerate(iter_ndjson_lines(docs, index_name)):
            fh.write(line + "\n")
            if i % 2 == 1:
                count += 1
    return count


def push_to_elasticsearch(
    docs: list[dict[str, Any]],
    index_name: str,
    endpoint: str,
    api_key: str,
    dims: int = DEFAULT_VECTOR_DIMS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    timeout: float = 30.0,
) -> dict[str, int]:
    """Ensure index mapping exists and bulk-index all documents to Elasticsearch."""
    if not api_key:
        raise ValueError("ELASTIC_API_KEY is required for --push")

    headers = {
        "Authorization": f"ApiKey {api_key}",
        "Content-Type": "application/json",
    }
    base = endpoint.rstrip("/")

    head_resp = requests.head(f"{base}/{index_name}", headers=headers, timeout=timeout)
    if head_resp.status_code == 404:
        put_resp = requests.put(
            f"{base}/{index_name}",
            headers=headers,
            json=build_index_mapping(dims=dims),
            timeout=timeout,
        )
        put_resp.raise_for_status()
    elif not head_resp.ok:
        head_resp.raise_for_status()

    indexed = 0
    failed = 0
    batches = 0
    bulk_headers = {
        "Authorization": f"ApiKey {api_key}",
        "Content-Type": "application/x-ndjson",
    }

    for start in range(0, len(docs), batch_size):
        batch = docs[start : start + batch_size]
        body = "\n".join(iter_ndjson_lines(batch, index_name)) + "\n"
        resp = requests.post(
            f"{base}/{index_name}/_bulk",
            headers=bulk_headers,
            data=body.encode("utf-8"),
            timeout=timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
        batches += 1
        items = payload.get("items") or []
        for item in items:
            op = item.get("index") or {}
            if op.get("error"):
                failed += 1
            else:
                indexed += 1

    return {"indexed": indexed, "failed": failed, "batches": batches}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Index SHADOW docs, Rust crates/symbols, and domain knowledge to Elasticsearch."
    )
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--index", default=DEFAULT_INDEX_NAME)
    parser.add_argument("--dims", type=int, default=DEFAULT_VECTOR_DIMS)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--dry-run", action="store_true", help="Build documents without pushing to Elastic")
    parser.add_argument("--out", type=Path, default=None, help="Optional NDJSON _bulk output file path")
    parser.add_argument("--push", action="store_true", help="Push documents to live Elasticsearch endpoint")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = args.repo_root.resolve()
    docs, counts = build_all_documents(repo_root, dims=args.dims)

    result: dict[str, Any] = {
        "repo_root": str(repo_root),
        "index": args.index,
        "dims": args.dims,
        "counts": counts,
        "dry_run": bool(args.dry_run or not args.push),
    }

    if args.out is not None:
        written = write_ndjson_bulk(docs, args.index, args.out)
        result["ndjson_out"] = str(args.out)
        result["ndjson_docs_written"] = written

    if args.push and not args.dry_run:
        endpoint = resolve_elastic_endpoint(
            os.environ.get("ELASTIC_ENDPOINT"),
            os.environ.get("ELASTIC_CLOUD_ID"),
        )
        api_key = os.environ.get("ELASTIC_API_KEY", "").strip()
        push_stats = push_to_elasticsearch(
            docs=docs,
            index_name=args.index,
            endpoint=endpoint,
            api_key=api_key,
            dims=args.dims,
            batch_size=args.batch_size,
        )
        result["push"] = push_stats

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
