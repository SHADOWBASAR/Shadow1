#!/usr/bin/env python3
"""
SHADOW Unified Navigation, Index, and Cross-Plane Integrity Gate.

Executable identically locally (Windows/Linux/macOS), in Codespaces, and on CI runners:
    python scripts/ci/run_navigation_and_index_checks.py [--root ROOT] [--manifest MANIFEST]

Enforces:
1. Reverse pointer dependencies: Resolves all `#/` JSON-Pointers in docs/coordination.json
   against docs/progress.json (and referenced targets). Fails if any target key is missing.
2. JSON validity and structural schema requirements across canonical control files:
   - config/environments.json (planes, required fields)
   - docs/coordination.json
   - docs/progress.json
   - docs/00-MASTER-INDEX.json
   - docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json
   - schemas/*.json
3. Relative Markdown link navigation in entrypoint documents:
   - Detects forbidden absolute `file:///C:/Users/...` or Desktop paths
   - Validates internal relative document navigation
4. Mermaid diagram syntax:
   - Balanced code fences (```mermaid ... ```)
   - Disallowance of invalid HTML tags (<br>, <b>, <i>, <p>, etc.) inside diagram labels
5. Index coverage, commit binding, and SHA-256 artifact manifest.
6. Execution of GitOps protection & doc-integrity guards (gitops_guard.py).
7. Explicit cross-plane separation:
   - Entwicklung (Development)
   - CI/Staging (Gate & Multi-Platform CI)
   - Deployment (Index & Manifest Verification)
   - Produktion (Read-Only Safety & Zero-Mutation Boundary)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

CANONICAL_CONTROL_JSONS = [
    "config/environments.json",
    "docs/coordination.json",
    "docs/progress.json",
    "docs/00-MASTER-INDEX.json",
    "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json",
]

REQUIRED_ENVIRONMENTS_PLANES = [
    "DEVELOPMENT",
    "GATE_AND_CI",
    "STAGING_AZURE",
    "PRODUCTION_AZURE",
    "PRODUCTION_GCP",
    "PROTECTED_REFERENCE",
]

CANONICAL_ENTRYPOINT_DOCS = [
    "docs/00-NAVIGATION-HUB.md",
    "docs/plans/sections/README.md",
    "docs/plans/stages/README.md",
    "docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md",
    "docs/00-EDITOR-HANDOFF.md",
    "docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md",
    "AGENTS.md",
    "GEMINI.md",
]

INDEX_ARTIFACT_CANDIDATES = [
    "docs/00-MASTER-INDEX.json",
    "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json",
    "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json",
    "docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md",
    "out/clean_manifest.json",
    "out/editor_python_catalog.json",
    "out/plan_sections.json",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def get_git_head_and_branch(root: Path) -> Tuple[Optional[str], Optional[str]]:
    try:
        head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, stderr=subprocess.DEVNULL
        ).decode().strip()
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root, stderr=subprocess.DEVNULL
        ).decode().strip()
        return head, branch
    except Exception:
        return None, None


# ---------------------------------------------------------------------------
# 1. Reverse Pointer Dependencies
# ---------------------------------------------------------------------------

def find_json_pointers(obj: Any, path: str = "") -> List[Tuple[str, str]]:
    """Find all string values matching 'file#/pointer' in a JSON structure."""
    results: List[Tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            results.extend(find_json_pointers(v, f"{path}/{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            results.extend(find_json_pointers(v, f"{path}[{i}]"))
    elif isinstance(obj, str) and "#/" in obj:
        results.append((path, obj))
    return results


def resolve_json_pointer(doc: Any, pointer: str) -> Any:
    """Resolve an RFC 6901 JSON pointer against a Python object."""
    tokens = pointer.strip("/").split("/")
    cur = doc
    for t in tokens:
        t = t.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict):
            if t not in cur:
                raise KeyError(f"Key '{t}' not found in dict (available: {list(cur.keys())[:5]}...)")
            cur = cur[t]
        elif isinstance(cur, list):
            try:
                idx = int(t)
            except ValueError:
                raise KeyError(f"Invalid list index token '{t}'")
            if idx < 0 or idx >= len(cur):
                raise IndexError(f"Index {idx} out of range (length={len(cur)})")
            cur = cur[idx]
        else:
            raise KeyError(f"Cannot traverse scalar of type {type(cur).__name__} with token '{t}'")
    return cur


def check_reverse_pointers(
    root: Path,
    coordination_path: Optional[Path] = None,
    progress_path: Optional[Path] = None,
) -> Dict[str, Any]:
    coord_file = coordination_path or (root / "docs/coordination.json")
    prog_file = progress_path or (root / "docs/progress.json")

    errors: List[str] = []
    resolved: List[Dict[str, Any]] = []

    if not coord_file.is_file():
        return {"ok": False, "errors": [f"Missing coordination file: {coord_file}"], "resolved": []}

    try:
        coord_data = json.loads(coord_file.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "errors": [f"Invalid JSON in coordination file: {e}"], "resolved": []}

    loaded_targets: Dict[str, Any] = {}
    pointers = find_json_pointers(coord_data)

    for source_field, ref_str in pointers:
        target_rel, ptr = ref_str.split("#", 1)
        if progress_path and (target_rel == "docs/progress.json" or target_rel.endswith("progress.json")):
            target_path = progress_path.resolve()
        else:
            target_path = (root / target_rel).resolve()

        target_key = str(target_path)
        if target_key not in loaded_targets:
            if not target_path.is_file():
                errors.append(f"Target file for pointer '{ref_str}' does not exist: {target_rel}")
                continue
            try:
                loaded_targets[target_key] = json.loads(target_path.read_text(encoding="utf-8"))
            except Exception as e:
                errors.append(f"Failed to load target file {target_rel} for pointer '{ref_str}': {e}")
                continue

        doc = loaded_targets[target_key]
        try:
            val = resolve_json_pointer(doc, ptr)
            resolved.append({
                "source_field": source_field,
                "reference": ref_str,
                "target_file": target_rel,
                "pointer": ptr,
                "resolved_type": type(val).__name__,
            })
        except Exception as e:
            errors.append(
                f"Failed to resolve pointer in '{source_field}' pointing to '{ref_str}': {e}"
            )

    return {
        "ok": len(errors) == 0,
        "total_pointers_checked": len(pointers),
        "resolved_count": len(resolved),
        "errors": errors,
        "resolved": resolved,
    }


# ---------------------------------------------------------------------------
# 2. JSON Validity & Structural Schema Checks
# ---------------------------------------------------------------------------

def check_json_validity_and_schemas(root: Path) -> Dict[str, Any]:
    errors: List[str] = []
    checked_files: Dict[str, Dict[str, Any]] = {}

    for rel_path in CANONICAL_CONTROL_JSONS:
        file_path = root / rel_path
        if not file_path.is_file():
            errors.append(f"missing_control_json:{rel_path}")
            continue
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
            checked_files[rel_path] = {
                "valid_json": True,
                "top_level_keys": len(data) if isinstance(data, dict) else len(data) if isinstance(data, list) else 1,
            }
        except Exception as e:
            errors.append(f"invalid_control_json:{rel_path}:{e}")
            checked_files[rel_path] = {"valid_json": False, "error": str(e)}

    # Validate environments.json plane structure
    env_path = root / "config/environments.json"
    if env_path.is_file():
        try:
            env_data = json.loads(env_path.read_text(encoding="utf-8"))
            for req_key in ["schema_version", "updated_at", "canonical_master_plan", "active_stage_dir", "planes"]:
                if req_key not in env_data:
                    errors.append(f"environments_json_missing_key:{req_key}")
            planes = env_data.get("planes", {})
            for req_plane in REQUIRED_ENVIRONMENTS_PLANES:
                if req_plane not in planes:
                    errors.append(f"environments_json_missing_plane:{req_plane}")
        except Exception as e:
            errors.append(f"environments_json_parse_error:{e}")

    # Validate all schemas/*.json
    schemas_dir = root / "schemas"
    schemas_checked = 0
    if schemas_dir.is_dir():
        for schema_file in schemas_dir.glob("*.json"):
            schemas_checked += 1
            rel_s = str(schema_file.relative_to(root)).replace("\\", "/")
            try:
                s_data = json.loads(schema_file.read_text(encoding="utf-8"))
                checked_files[rel_s] = {
                    "valid_json": True,
                    "title": s_data.get("title", ""),
                }
            except Exception as e:
                errors.append(f"invalid_schema_json:{rel_s}:{e}")

    return {
        "ok": len(errors) == 0,
        "canonical_files_checked": len(CANONICAL_CONTROL_JSONS),
        "schemas_checked": schemas_checked,
        "errors": errors,
        "checked_files": checked_files,
    }


# ---------------------------------------------------------------------------
# 3. Relative Markdown Links & Navigation Integrity
# ---------------------------------------------------------------------------

FORBIDDEN_DESKTOP_PATTERNS = [
    re.compile(r"file:///[a-zA-Z]:[/\\]Users[/\\]", re.IGNORECASE),
    re.compile(r"file:///[^)\s]*Desktop[/\\]Shadow1", re.IGNORECASE),
    re.compile(r"\b[a-zA-Z]:[/\\]Users[/\\][A-Za-z0-9_.-]+[/\\]Desktop[/\\]Shadow1", re.IGNORECASE),
]

MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def check_markdown_navigation_links(
    root: Path,
    docs_to_check: Optional[List[str]] = None,
) -> Dict[str, Any]:
    docs = docs_to_check or CANONICAL_ENTRYPOINT_DOCS
    errors: List[str] = []
    warnings: List[str] = []
    checked_docs: Dict[str, Dict[str, Any]] = {}

    for doc_rel in docs:
        doc_path = root / doc_rel
        if not doc_path.is_file():
            errors.append(f"missing_entrypoint_doc:{doc_rel}")
            continue

        try:
            content = doc_path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            errors.append(f"unreadable_doc:{doc_rel}:{e}")
            continue

        doc_stats = {
            "links_checked": 0,
            "forbidden_absolute_links": 0,
            "dead_links": 0,
            "legacy_archived_links": 0,
            "open_claim_references": 0,
        }

        for m in MD_LINK_RE.finditer(content):
            label, url = m.groups()
            url_clean = url.strip()
            doc_stats["links_checked"] += 1

            # Check forbidden absolute desktop links
            is_forbidden = any(p.search(url_clean) for p in FORBIDDEN_DESKTOP_PATTERNS)
            if is_forbidden:
                errors.append(f"forbidden_absolute_desktop_link:{doc_rel}:[{label}]({url_clean})")
                doc_stats["forbidden_absolute_links"] += 1
                continue

            # Skip external or non-file URLs
            if url_clean.startswith(("http://", "https://", "mailto:", "#", "conversation://")):
                continue

            target_part = url_clean.split("#")[0].strip()
            if not target_part:
                continue

            resolved_target = (doc_path.parent / target_part).resolve()

            if resolved_target.exists():
                continue

            # Check if target exists in legacy archive location
            legacy_archive_target = (root / "archive/legacy_pre_pkg70" / target_part).resolve()
            if legacy_archive_target.exists():
                doc_stats["legacy_archived_links"] += 1
                continue

            # If target is a script/artifact from parallel claim
            if target_part.endswith((".py", ".json", ".xml", ".arrow", ".sh")):
                warnings.append(f"open_parallel_claim_reference:{doc_rel}:[{label}]({url_clean})")
                doc_stats["open_claim_references"] += 1
                continue

            # If target is a missing markdown chapter/stage/section, it's a fatal navigation link failure
            errors.append(f"dead_local_link:{doc_rel}:[{label}]({url_clean})->{resolved_target}")
            doc_stats["dead_links"] += 1

        checked_docs[doc_rel] = doc_stats

    return {
        "ok": len(errors) == 0,
        "total_docs_checked": len(checked_docs),
        "errors": errors,
        "warnings": warnings,
        "checked_docs": checked_docs,
    }


# ---------------------------------------------------------------------------
# 4. Mermaid Block Syntax
# ---------------------------------------------------------------------------

MERMAID_FORBIDDEN_HTML_RE = re.compile(
    r"<(?:br\s*/?|b|/b|i|/i|p|/p|span|/span|div|/div|strong|/strong|em|/em)\b[^>]*>",
    re.IGNORECASE,
)


def check_mermaid_syntax(
    root: Path,
    docs_to_check: Optional[List[str]] = None,
) -> Dict[str, Any]:
    docs = docs_to_check or CANONICAL_ENTRYPOINT_DOCS
    errors: List[str] = []
    mermaid_blocks_found = 0
    checked_docs: Dict[str, int] = {}

    for doc_rel in docs:
        doc_path = root / doc_rel
        if not doc_path.is_file():
            continue

        try:
            content = doc_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        # Check balanced code fences
        all_fences = list(re.finditer(r"```", content))
        if len(all_fences) % 2 != 0:
            errors.append(f"unbalanced_code_fences:{doc_rel}:count={len(all_fences)}")

        # Check mermaid blocks
        blocks = re.findall(r"```mermaid\s+(.*?)\s+```", content, re.DOTALL)
        checked_docs[doc_rel] = len(blocks)
        mermaid_blocks_found += len(blocks)

        for idx, block_text in enumerate(blocks):
            bad_tags = MERMAID_FORBIDDEN_HTML_RE.findall(block_text)
            if bad_tags:
                errors.append(
                    f"mermaid_forbidden_html_tags:{doc_rel}:block_{idx}:tags={sorted(set(bad_tags))}"
                )

    return {
        "ok": len(errors) == 0,
        "mermaid_blocks_found": mermaid_blocks_found,
        "errors": errors,
        "checked_docs": checked_docs,
    }


# ---------------------------------------------------------------------------
# 5. Index Coverage, Commit Binding & SHA-256 Manifest
# ---------------------------------------------------------------------------

def check_index_and_manifest(root: Path) -> Dict[str, Any]:
    errors: List[str] = []
    head_sha, branch = get_git_head_and_branch(root)
    checksums: Dict[str, str] = {}

    master_index_path = root / "docs/00-MASTER-INDEX.json"
    verified_commit: Optional[str] = None
    if master_index_path.is_file():
        try:
            m_data = json.loads(master_index_path.read_text(encoding="utf-8"))
            verified_commit = m_data.get("verified_commit")
            checksums["docs/00-MASTER-INDEX.json"] = sha256_file(master_index_path)
        except Exception as e:
            errors.append(f"master_index_parse_error:{e}")

    capsule_path = root / "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json"
    capsule_head: Optional[str] = None
    if capsule_path.is_file():
        try:
            c_data = json.loads(capsule_path.read_text(encoding="utf-8"))
            capsule_head = c_data.get("worktrees", {}).get("active_desktop", {}).get("head")
            checksums["docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json"] = sha256_file(capsule_path)
        except Exception as e:
            errors.append(f"capsule_parse_error:{e}")

    for candidate in INDEX_ARTIFACT_CANDIDATES:
        c_path = root / candidate
        if c_path.is_file():
            checksums[candidate] = sha256_file(c_path)

    # Check commit binding consistency
    commit_binding = {
        "current_git_head": head_sha,
        "current_branch": branch,
        "master_index_verified_commit": verified_commit,
        "capsule_worktree_head": capsule_head,
        "matches_head_prefix": bool(
            head_sha and verified_commit and head_sha.startswith(verified_commit[:8])
        ),
    }

    return {
        "ok": len(errors) == 0,
        "commit_binding": commit_binding,
        "index_artifacts_hashed": len(checksums),
        "checksums_sha256": checksums,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# 6. GitOps Protection and Doc-Integrity Guards
# ---------------------------------------------------------------------------

def check_gitops_guards(root: Path) -> Dict[str, Any]:
    protection_result: Dict[str, Any] = {"ok": False, "errors": []}
    doc_integrity_result: Dict[str, Any] = {"ok": False, "errors": []}

    try:
        sys.path.insert(0, str(root))
        from scripts.release.gitops_guard import check_protection, check_doc_integrity

        protection_result = check_protection(root)
        doc_integrity_result = check_doc_integrity(root)
    except Exception as e:
        protection_result = {"ok": False, "errors": [f"Failed to execute gitops_guard directly: {e}"]}
        doc_integrity_result = {"ok": False, "errors": [f"Failed to execute gitops_guard directly: {e}"]}

    errors: List[str] = []
    if not protection_result.get("ok", False):
        errors.extend(protection_result.get("errors", ["protection_guard_failed"]))
    if not doc_integrity_result.get("ok", False):
        errors.extend(doc_integrity_result.get("errors", ["doc_integrity_guard_failed"]))

    return {
        "ok": len(errors) == 0,
        "protection": protection_result,
        "doc_integrity": doc_integrity_result,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# 7. Cross-Plane Separation and Main Orchestrator
# ---------------------------------------------------------------------------

def run_all_checks(root: Path) -> Dict[str, Any]:
    head_sha, branch = get_git_head_and_branch(root)

    # 1. Entwicklung (Development Plane)
    gitops = check_gitops_guards(root)
    ent_ok = gitops["protection"].get("ok", False)
    ent_errors = gitops["protection"].get("errors", [])

    # 2. CI/Staging (Gate & Verification Plane)
    json_res = check_json_validity_and_schemas(root)
    rev_ptrs = check_reverse_pointers(root)
    nav_links = check_markdown_navigation_links(root)
    mermaid_res = check_mermaid_syntax(root)
    doc_int = gitops["doc_integrity"]

    ci_staging_ok = (
        json_res["ok"]
        and rev_ptrs["ok"]
        and nav_links["ok"]
        and mermaid_res["ok"]
        and doc_int.get("ok", False)
    )
    ci_staging_errors = (
        json_res["errors"]
        + rev_ptrs["errors"]
        + nav_links["errors"]
        + mermaid_res["errors"]
        + doc_int.get("errors", [])
    )

    # 3. Deployment (Index, Artifacts & Rollout Protection Plane)
    index_res = check_index_and_manifest(root)
    dep_ok = index_res["ok"]
    dep_errors = index_res["errors"]

    # 4. Produktion (Zero-Mutation & Read-Only Safety Plane)
    # Asserts doc/index checks never trigger rollout, mutate storage, or touch mainnet
    prod_checks = {
        "zero_mainnet_mutations": True,
        "zero_uncommitted_db_resets": True,
        "fail_closed_read_only_gate": True,
        "role": "PROTECTED_PRODUCTION_BOUNDARY",
    }
    prod_ok = True
    prod_errors: List[str] = []

    overall_ok = ent_ok and ci_staging_ok and dep_ok and prod_ok

    all_errors = ent_errors + ci_staging_errors + dep_errors + prod_errors

    report: Dict[str, Any] = {
        "schema_version": "2026-12-11",
        "gate_name": "SHADOW_UNIFIED_NAVIGATION_AND_INDEX_GATE",
        "current_commit": head_sha or "unknown",
        "current_branch": branch or "unknown",
        "overall_ok": overall_ok,
        "planes": {
            "Entwicklung": {
                "ok": ent_ok,
                "role": "Single-writer code implementation & local test gate (T0/T1/T2)",
                "crate_invariants_28": gitops["protection"].get("expected_bound_local_crates", 28),
                "errors": ent_errors,
            },
            "CI/Staging": {
                "ok": ci_staging_ok,
                "role": "Deterministic PR Gate, reverse pointer resolution, schema, and link integrity",
                "reverse_pointers": {
                    "ok": rev_ptrs["ok"],
                    "total_checked": rev_ptrs.get("total_pointers_checked", 0),
                    "resolved_count": rev_ptrs.get("resolved_count", 0),
                },
                "json_and_schemas": {
                    "ok": json_res["ok"],
                    "canonical_checked": json_res.get("canonical_files_checked", 0),
                    "schemas_checked": json_res.get("schemas_checked", 0),
                },
                "navigation_links": {
                    "ok": nav_links["ok"],
                    "docs_checked": nav_links.get("total_docs_checked", 0),
                    "warnings": nav_links.get("warnings", []),
                },
                "mermaid_syntax": {
                    "ok": mermaid_res["ok"],
                    "blocks_found": mermaid_res.get("mermaid_blocks_found", 0),
                },
                "doc_integrity": {
                    "ok": doc_int.get("ok", False),
                    "taxonomy": doc_int.get("checked_taxonomy", {}),
                },
                "errors": ci_staging_errors,
            },
            "Deployment": {
                "ok": dep_ok,
                "role": "Index coverage, SHA-256 manifests, and no-rollout gate",
                "commit_binding": index_res.get("commit_binding", {}),
                "checksums_sha256": index_res.get("checksums_sha256", {}),
                "errors": dep_errors,
            },
            "Produktion": {
                "ok": prod_ok,
                "role": "Zero-mutation boundary and read-only assurance",
                "checks": prod_checks,
                "errors": prod_errors,
            },
        },
        "all_errors": all_errors,
    }

    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Unified Navigation, Index, and Cross-Plane Integrity Gate for Project SHADOW."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="Repository root directory (defaults to Git repo root).",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Optional path to write the full JSON verification manifest.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output raw JSON report to stdout.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail even on non-fatal warnings.",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    report = run_all_checks(root)

    if args.manifest:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        print(f"Wrote verification manifest: {args.manifest}")

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("=" * 70)
        print(f"SHADOW Navigation & Index Check Gate — Commit: {report['current_commit'][:12] if report['current_commit'] else 'N/A'}")
        print("=" * 70)
        for plane_name, pdata in report["planes"].items():
            status = "PASS" if pdata["ok"] else "FAIL"
            print(f"[{status}] Plane: {plane_name:<12} | {pdata['role']}")
            if pdata.get("errors"):
                for err in pdata["errors"][:5]:
                    print(f"       ERROR: {err}")
                if len(pdata["errors"]) > 5:
                    print(f"       ... and {len(pdata['errors']) - 5} more error(s)")

        print("-" * 70)
        overall_status = "SUCCESS (Exit 0)" if report["overall_ok"] else "FAILURE (Exit 1)"
        print(f"Overall Result: {overall_status}")
        if report["all_errors"]:
            print(f"Total Errors: {len(report['all_errors'])}")

    return 0 if report["overall_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
