#!/usr/bin/env python3
"""Index Shadow1 docs, architecture plans, Rust/Python modules, AST index & domain catalog
into Azure AI Search (Foundry IQ) and Azure Cosmos DB (shadow-memory) using Entra ID only.

Zero plaintext API keys; deterministic content SHA-256 document IDs; safe Free-Tier byte budget.
"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

DEFAULT_INDEX_NAME = "shadow1-docs-code-iq"
DEFAULT_COSMOS_DB = "shadow-memory"
DEFAULT_SUBSCRIPTION_ID = "f0378b3f-2882-43e9-97ee-c07cd45d0ae6"
DEFAULT_RESOURCE_GROUP = "rg-shadow-prod"
DEFAULT_TENANT_ID = "fa8d125a-ecdd-4f88-abd4-377aa1a76090"


class SubscriptionScopedAzCliCredential:
    """Entra-ID TokenCredential pinned to an explicit Azure subscription via `az account get-access-token`.

    Immune to multi-account default-subscription drift when multiple Azure tenants are logged into `az`.
    """

    def __init__(self, subscription_id: str) -> None:
        self.subscription_id = subscription_id
        self._cache: dict[str, tuple[str, int]] = {}

    def get_token(self, *scopes: str, **kwargs: Any) -> Any:
        import time
        from azure.core.credentials import AccessToken

        scope = scopes[0]
        resource = scope[:-len("/.default")] if scope.endswith("/.default") else scope
        now = int(time.time())
        cached = self._cache.get(resource)
        if cached and cached[1] > now + 120:
            return AccessToken(cached[0], cached[1])

        az_bin = "az.cmd" if sys.platform == "win32" else "az"
        out = subprocess.check_output(
            [
                az_bin,
                "account",
                "get-access-token",
                "--subscription",
                self.subscription_id,
                "--resource",
                resource,
                "-o",
                "json",
            ],
            text=True,
        )
        payload = json.loads(out)
        token = payload["accessToken"]
        expires_on = int(payload.get("expires_on") or (now + 3000))
        self._cache[resource] = (token, expires_on)
        return AccessToken(token, expires_on)
# Free-tier AI Search storage ceiling is 50 MB; keep indexed text payload well under 18 MB
# so inverted index + metadata remain safely inside Free tier.
MAX_TOTAL_CONTENT_BYTES = 16 * 1024 * 1024
MAX_DOC_CHUNK_CHARS = 12000
MAX_CHUNKS_PER_LARGE_FILE = 25

RUST_DECL_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(fn|struct|enum|trait|mod|const|type)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _safe_search_key(raw: str) -> str:
    """Azure AI Search keys allow only letters, digits, _, -, =."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def _git_head(repo_root: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return "unknown"


def _extract_python_module_summary(path: Path, rel: str) -> str:
    src = path.read_text(encoding="utf-8", errors="replace")
    lines = [f"# Python Module: {rel}", f"Lines: {len(src.splitlines())}"]
    try:
        tree = ast.parse(src)
        doc = ast.get_docstring(tree)
        if doc:
            lines.append("Docstring: " + doc.strip()[:600])
        classes: list[str] = []
        funcs: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = [
                    n.name
                    for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                ][:20]
                classes.append(f"class {node.name}({', '.join(methods)})")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args[:8]]
                funcs.append(f"def {node.name}({', '.join(args)})")
        if classes:
            lines.append("Classes:\n" + "\n".join(f"- {c}" for c in classes[:40]))
        if funcs:
            lines.append("Top-level functions:\n" + "\n".join(f"- {f}" for f in funcs[:80]))
    except SyntaxError:
        lines.append(src[:2000])
    return "\n".join(lines)[:MAX_DOC_CHUNK_CHARS]


def _extract_rust_module_summary(path: Path, rel: str) -> str:
    src = path.read_text(encoding="utf-8", errors="replace")
    header_comments = [
        ln.strip() for ln in src.splitlines()[:25] if ln.strip().startswith(("//!", "///", "//"))
    ]
    decls = [f"{m.group(1)} {m.group(2)}" for m in RUST_DECL_RE.finditer(src)]
    lines = [f"# Rust Module: {rel}", f"Lines: {len(src.splitlines())}"]
    if header_comments:
        lines.append("Header:\n" + "\n".join(header_comments[:12]))
    if decls:
        lines.append("Declarations:\n" + "\n".join(f"- {d}" for d in decls[:120]))
    else:
        lines.append(src[:1500])
    return "\n".join(lines)[:MAX_DOC_CHUNK_CHARS]


def _chunk_text(text: str, max_chars: int = MAX_DOC_CHUNK_CHARS, max_chunks: int = MAX_CHUNKS_PER_LARGE_FILE) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text) and len(chunks) < max_chunks:
        end = min(len(text), start + max_chars)
        if end < len(text):
            nl = text.rfind("\n", start + max_chars // 2, end)
            if nl > start:
                end = nl
        chunks.append(text[start:end])
        start = end
    return chunks


def collect_corpus(
    repo_root: Path,
    extra_doc_roots: list[Path] | None = None,
    max_total_bytes: int = MAX_TOTAL_CONTENT_BYTES,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Collect curated docs, plans, skills, AST index, domain patterns, Rust & Python modules."""
    commit = _git_head(repo_root)
    now_iso = datetime.now(timezone.utc).isoformat()
    docs: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    total_bytes = 0
    counts_by_kind: dict[str, int] = {}

    def add_doc(kind: str, rel_path: str, title: str, module: str, content: str, chunk_idx: int = 0) -> None:
        nonlocal total_bytes
        body = content.strip()
        if not body:
            return
        body_bytes = len(body.encode("utf-8", errors="replace"))
        if total_bytes + body_bytes > max_total_bytes:
            return
        key_seed = f"{kind}:{rel_path}#c{chunk_idx}"
        doc_id = _safe_search_key(key_seed)
        if doc_id in seen_ids:
            return
        seen_ids.add(doc_id)
        total_bytes += body_bytes
        counts_by_kind[kind] = counts_by_kind.get(kind, 0) + 1
        docs.append(
            {
                "id": doc_id,
                "kind": kind,
                "path": rel_path,
                "title": title[:240],
                "module": module[:120],
                "git_commit": commit,
                "content_sha256": _sha256_text(body),
                "byte_size": body_bytes,
                "indexed_at_utc": now_iso,
                "content": body,
            }
        )

    # 1. Core root docs & governance
    for root_file in ("AGENTS.md", "GEMINI.md", "README.md"):
        p = repo_root / root_file
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace")
            add_doc("doc", root_file, root_file, "root", txt[:MAX_DOC_CHUNK_CHARS])

    # 2. All Markdown & curated JSON under docs/ (excluding huge raw logs/archives)
    docs_dir = repo_root / "docs"
    if docs_dir.is_dir():
        for p in sorted(docs_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(repo_root).as_posix()
            if "/archive/" in f"/{rel}/" or rel.endswith(".bak"):
                continue
            if p.suffix.lower() == ".md":
                txt = p.read_text(encoding="utf-8", errors="replace")
                kind = "architecture" if "/architecture/" in rel or "MASTER-ARCHITECTURE" in p.name else (
                    "plan_cap" if "/plans/" in rel else "doc"
                )
                first_h = next((ln.lstrip("# ").strip() for ln in txt.splitlines() if ln.startswith("#")), p.stem)
                chunks = _chunk_text(txt, MAX_DOC_CHUNK_CHARS, 12 if "MASTER-ARCHITECTURE" in p.name else 4)
                for idx, ch in enumerate(chunks):
                    add_doc(kind, rel, f"{first_h} (part {idx + 1})" if len(chunks) > 1 else first_h, p.parent.name, ch, idx)
            elif p.suffix.lower() == ".json" and p.stat().st_size <= 350_000:
                if p.name in {
                    "00-MASTER-INDEX.json",
                    "SWARM_AND_ARCHITECTURE_CAPSULE.json",
                    "coordination.json",
                    "progress.json",
                } or rel.startswith("docs/reports/2026-12-27"):
                    txt = p.read_text(encoding="utf-8", errors="replace")
                    for idx, ch in enumerate(_chunk_text(txt, MAX_DOC_CHUNK_CHARS, 4)):
                        add_doc("ssot_json", rel, p.name, p.parent.name, ch, idx)

    # 3. Extra doc roots (e.g. PKG-159 architecture tree & reports from Shadow1-openclaw-wt)
    for extra in extra_doc_roots or []:
        if not extra.exists():
            continue
        if extra.is_file():
            txt = extra.read_text(encoding="utf-8", errors="replace")
            first_h = next((ln.lstrip("# ").strip() for ln in txt.splitlines() if ln.startswith("#")), extra.stem)
            for idx, ch in enumerate(_chunk_text(txt, MAX_DOC_CHUNK_CHARS, 6)):
                add_doc("architecture", f"openclaw-wt/{extra.name}", first_h, "pkg159", ch, idx)
        elif extra.is_dir():
            for p in sorted(extra.rglob("*.md")):
                txt = p.read_text(encoding="utf-8", errors="replace")
                first_h = next((ln.lstrip("# ").strip() for ln in txt.splitlines() if ln.startswith("#")), p.stem)
                rel = f"openclaw-wt/{p.relative_to(extra).as_posix()}"
                for idx, ch in enumerate(_chunk_text(txt, MAX_DOC_CHUNK_CHARS, 4)):
                    add_doc("architecture", rel, first_h, "pkg159", ch, idx)

    # 4. implementation_plan.md (top router + latest chapters, bounded chunks)
    impl = repo_root / "implementation_plan.md"
    if impl.is_file():
        txt = impl.read_text(encoding="utf-8", errors="replace")
        head_txt = txt[:36000]
        tail_txt = txt[-48000:] if len(txt) > 84000 else ""
        for idx, ch in enumerate(_chunk_text(head_txt, MAX_DOC_CHUNK_CHARS, 3)):
            add_doc("plan_cap", "implementation_plan.md", f"implementation_plan.md (router {idx + 1})", "plans", ch, idx)
        if tail_txt:
            for idx, ch in enumerate(_chunk_text(tail_txt, MAX_DOC_CHUNK_CHARS, 4)):
                add_doc("plan_cap", "implementation_plan.md", f"implementation_plan.md (latest {idx + 1})", "plans", ch, 100 + idx)

    # 5. All SHADOW Skills & Rules
    for pattern, kind in ((".agents/skills/shadow-*/SKILL.md", "skill"), (".agents/rules/*.md", "governance")):
        for p in sorted(repo_root.glob(pattern)):
            rel = p.relative_to(repo_root).as_posix()
            txt = p.read_text(encoding="utf-8", errors="replace")
            add_doc(kind, rel, p.parent.name if kind == "skill" else p.stem, kind, txt[:MAX_DOC_CHUNK_CHARS])

    # 6. All Active Rust Modules (rust_controller, crates, crates_movy_adapted, adapters)
    for rdir in ("rust_controller/src", "crates", "crates_movy_adapted", "adapters"):
        base = repo_root / rdir
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.rs")):
            rel = p.relative_to(repo_root).as_posix()
            if "/target/" in rel or "/tests/" in rel:
                continue
            mod_name = rel.split("/")[1] if "/" in rel else rdir
            add_doc("rust_module", rel, f"Rust: {rel}", mod_name, _extract_rust_module_summary(p, rel))

    # 7. All Active Python Modules (src/sui_audit_workflow, edge_memory, scripts/ops, scripts/indexing, top scripts)
    py_dirs = ("src/sui_audit_workflow", "edge_memory", "scripts/ops", "scripts/indexing", "bicep")
    for pdir in py_dirs:
        base = repo_root / pdir
        if not base.is_dir():
            continue
        exts = ("*.bicep",) if pdir == "bicep" else ("*.py",)
        for ext in exts:
            for p in sorted(base.rglob(ext)):
                rel = p.relative_to(repo_root).as_posix()
                if "__pycache__" in rel:
                    continue
                if p.suffix == ".bicep":
                    txt = p.read_text(encoding="utf-8", errors="replace")
                    add_doc("infra_bicep", rel, f"Bicep: {rel}", "bicep", txt[:MAX_DOC_CHUNK_CHARS])
                else:
                    add_doc("python_module", rel, f"Python: {rel}", pdir.split("/")[-1], _extract_python_module_summary(p, rel))

    for top_py in ("scripts/movy_dual_solver_sync_orchestrator.py", "scripts/real_dual_solver_smt_racer.py", "scripts/knowdit_rex_ityfuzz_graph_engine.py", "scripts/shadow_movy_l0_l9_engine.py"):
        p = repo_root / top_py
        if p.is_file():
            add_doc("python_module", top_py, f"Python: {top_py}", "scripts", _extract_python_module_summary(p, top_py))

    # 8. Domain Knowledge Catalog (advanced_domain_catalog.json) + Config Targets
    dom_path = repo_root / "data/knowledge/advanced_domain_catalog.json"
    if dom_path.is_file():
        try:
            dom = json.loads(dom_path.read_text(encoding="utf-8"))
            patterns = dom.get("patterns", dom if isinstance(dom, list) else [])
            for idx in range(0, len(patterns), 10):
                batch = patterns[idx : idx + 10]
                text = json.dumps(batch, ensure_ascii=False, indent=1)
                add_doc(
                    "domain_pattern",
                    f"data/knowledge/advanced_domain_catalog.json#{idx}-{idx+len(batch)}",
                    f"Domain Patterns {idx+1}..{idx+len(batch)}",
                    "domain_knowledge",
                    text[:MAX_DOC_CHUNK_CHARS],
                    idx,
                )
        except Exception:
            pass

    for cfg_rel in ("config/azure-targets.json", "config/environments.json", "config/index_allowlist.json"):
        p = repo_root / cfg_rel
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace")
            add_doc("config", cfg_rel, cfg_rel, "config", txt[:MAX_DOC_CHUNK_CHARS])

    # 9. WORKTREE_AST_AND_WIRING_INDEX summary card
    ast_path = repo_root / "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json"
    if ast_path.is_file():
        try:
            ast_idx = json.loads(ast_path.read_text(encoding="utf-8"))
            summary = {
                "revision_binding": ast_idx.get("revision_binding"),
                "counts": ast_idx.get("counts") or ast_idx.get("summary"),
                "rust_crates_sample": list((ast_idx.get("rust_crates") or {}).keys())[:40]
                if isinstance(ast_idx.get("rust_crates"), dict)
                else len(ast_idx.get("rust_crates") or []),
                "python_modules_sample": list((ast_idx.get("python_modules") or {}).keys())[:40]
                if isinstance(ast_idx.get("python_modules"), dict)
                else len(ast_idx.get("python_modules") or []),
            }
            add_doc(
                "ast_summary",
                "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json",
                "WORKTREE AST and Wiring Index Summary",
                "ast_index",
                json.dumps(summary, ensure_ascii=False, indent=2),
            )
        except Exception:
            pass

    stats = {
        "git_commit": commit,
        "indexed_at_utc": now_iso,
        "total_documents": len(docs),
        "total_content_bytes": total_bytes,
        "counts_by_kind": counts_by_kind,
    }
    return docs, stats


def ensure_search_index_and_upload(
    search_endpoint: str,
    index_name: str,
    docs: list[dict[str, Any]],
    credential: Any,
    batch_size: int = 100,
) -> dict[str, Any]:
    from azure.search.documents import SearchClient
    from azure.search.documents.indexes import SearchIndexClient
    from azure.search.documents.indexes.models import (
        SearchField,
        SearchFieldDataType,
        SearchIndex,
        SearchableField,
        SimpleField,
    )

    idx_client = SearchIndexClient(endpoint=search_endpoint, credential=credential)
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True, filterable=True),
        SimpleField(name="kind", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SearchableField(name="path", type=SearchFieldDataType.String, filterable=True),
        SearchableField(name="title", type=SearchFieldDataType.String),
        SimpleField(name="module", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="git_commit", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="content_sha256", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="byte_size", type=SearchFieldDataType.Int64, filterable=True, sortable=True),
        SimpleField(name="indexed_at_utc", type=SearchFieldDataType.String, filterable=True, sortable=True),
        SearchField(name="content", type=SearchFieldDataType.String, searchable=True),
    ]
    index = SearchIndex(name=index_name, fields=fields)
    idx_client.create_or_update_index(index)

    search_client = SearchClient(endpoint=search_endpoint, index_name=index_name, credential=credential)
    succeeded = 0
    failed = 0
    for i in range(0, len(docs), batch_size):
        batch = docs[i : i + batch_size]
        results = search_client.merge_or_upload_documents(documents=batch)
        for r in results:
            if r.succeeded:
                succeeded += 1
            else:
                failed += 1

    # Readback verification
    doc_count = search_client.get_document_count()
    sample_hits = [
        {"path": h.get("path"), "kind": h.get("kind"), "title": h.get("title")}
        for h in search_client.search(search_text="LadybugDB Leontief Movy PARALLAX", top=5)
    ]
    return {
        "search_endpoint": search_endpoint,
        "index_name": index_name,
        "uploaded_succeeded": succeeded,
        "uploaded_failed": failed,
        "live_document_count": doc_count,
        "sample_query_hits": sample_hits,
    }


def upsert_cosmos_records(
    cosmos_endpoint: str,
    database_name: str,
    docs: list[dict[str, Any]],
    stats: dict[str, Any],
    search_receipt: dict[str, Any] | None,
    credential: Any,
    subscription_id: str = DEFAULT_SUBSCRIPTION_ID,
    resource_group: str = DEFAULT_RESOURCE_GROUP,
) -> dict[str, Any]:
    from azure.cosmos import CosmosClient

    client = CosmosClient(url=cosmos_endpoint, credential=credential)
    db = client.get_database_client(database_name)

    # 1. code_symbols container (partition key: /repo) — store compact metadata cards for all docs/modules
    symbols_c = db.get_container_client("code_symbols")
    upserted_symbols = 0
    for d in docs:
        if d["kind"] in ("rust_module", "python_module", "architecture", "skill", "ast_summary", "infra_bicep"):
            item = {
                "id": d["id"],
                "repo": "SHADOWBASAR/Shadow1",
                "kind": d["kind"],
                "path": d["path"],
                "title": d["title"],
                "module": d["module"],
                "git_commit": d["git_commit"],
                "content_sha256": d["content_sha256"],
                "byte_size": d["byte_size"],
                "indexed_at_utc": d["indexed_at_utc"],
                "summary": d["content"][:1500],
            }
            symbols_c.upsert_item(item)
            upserted_symbols += 1

    # 2. progress container (partition key: /project)
    progress_c = db.get_container_client("progress")
    progress_doc = {
        "id": "shadow-cloud-fabric-index-latest",
        "project": "SHADOW",
        "git_commit": stats["git_commit"],
        "indexed_at_utc": stats["indexed_at_utc"],
        "total_documents_indexed": stats["total_documents"],
        "counts_by_kind": stats["counts_by_kind"],
        "ai_search_receipt": search_receipt or {},
        "evidence_boundary": {
            "E2": 0,
            "E3": 0,
            "full_loop_accepted": False,
            "mainnet_tx": 0,
            "f27_bound_local_crates": 28,
        },
    }
    progress_c.upsert_item(progress_doc)

    # 3. decisions container (partition key: /project)
    decisions_c = db.get_container_client("decisions")
    decisions_c.upsert_item(
        {
            "id": "decision-2026-12-30-cloud-fabric-ersin5",
            "project": "SHADOW",
            "recorded_at_utc": stats["indexed_at_utc"],
            "title": "Unified basar.ersin5 Azure Cloud Fabric + OpenClaw Code-Mode Stack",
            "subscription_id": subscription_id,
            "resource_group": resource_group,
            "cosmos_endpoint": cosmos_endpoint,
            "ai_search_endpoint": (search_receipt or {}).get("search_endpoint", ""),
            "invariants": ["F-27 (28 crates + monitor)", "F-28 (0 DB resets, 0 swarm kills)", "0 Mainnet TX", "Entra-ID-only"],
        }
    )

    # Readback count
    readback_count = list(
        symbols_c.query_items(
            query="SELECT VALUE COUNT(1) FROM c WHERE c.repo = 'SHADOWBASAR/Shadow1'",
            enable_cross_partition_query=True,
        )
    )[0]
    return {
        "cosmos_endpoint": cosmos_endpoint,
        "database": database_name,
        "upserted_code_symbols": upserted_symbols,
        "live_code_symbols_count": readback_count,
        "progress_doc_id": progress_doc["id"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Index Shadow1 docs & modules into Azure AI Search (Foundry IQ) and Cosmos DB.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--extra-doc-root", type=Path, action="append", default=[])
    parser.add_argument("--search-endpoint", default="")
    parser.add_argument("--index-name", default=DEFAULT_INDEX_NAME)
    parser.add_argument("--cosmos-endpoint", default="")
    parser.add_argument("--cosmos-db", default=DEFAULT_COSMOS_DB)
    parser.add_argument("--subscription-id", default=DEFAULT_SUBSCRIPTION_ID)
    parser.add_argument("--resource-group", default=DEFAULT_RESOURCE_GROUP)
    parser.add_argument("--tenant-id", default=DEFAULT_TENANT_ID)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--receipt-out", type=Path, default=None)
    args = parser.parse_args(argv)

    docs, stats = collect_corpus(args.repo_root, extra_doc_roots=args.extra_doc_root)
    report: dict[str, Any] = {
        "dry_run": args.dry_run,
        "target": {
            "subscription_id": args.subscription_id,
            "resource_group": args.resource_group,
            "index_name": args.index_name,
            "cosmos_db": args.cosmos_db,
        },
        "corpus_stats": stats,
    }

    if not args.dry_run:
        cred = SubscriptionScopedAzCliCredential(subscription_id=args.subscription_id)
        search_receipt = None
        if args.search_endpoint:
            search_receipt = ensure_search_index_and_upload(
                args.search_endpoint, args.index_name, docs, cred
            )
            report["ai_search"] = search_receipt
        if args.cosmos_endpoint:
            report["cosmos"] = upsert_cosmos_records(
                args.cosmos_endpoint,
                args.cosmos_db,
                docs,
                stats,
                search_receipt,
                cred,
                args.subscription_id,
                args.resource_group,
            )

    if args.receipt_out:
        args.receipt_out.parent.mkdir(parents=True, exist_ok=True)
        args.receipt_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
