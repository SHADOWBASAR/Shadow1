"""Build a bounded, content-free source index for CI and agent retrieval.

Inventory every Git-known path, including absent tracked files and nonignored
untracked files. Parse Python AST; label Rust matches lexical, not semantic.
Never execute indexed code or emit source literals, credentials, or payloads.

Opt-in curated framework indexing:
    python scripts/indexing/build_system_index.py --framework-source external_frameworks/movy

This indexes a selected *current* framework checkout (which is normally skipped
because ``external_frameworks`` is a payload directory). Curated files are read
as source only: their symbols, hashes, tracked/untracked provenance and
real Cargo package membership are recorded. No framework code is ever executed
and no runtime/behavioural coverage is claimed.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import pathlib
import re
import subprocess
import tomllib
from collections import Counter

SOURCE_EXTENSIONS = {".py", ".rs", ".toml", ".json", ".yml", ".yaml", ".md", ".sh"}
MAX_SOURCE_BYTES = 2 * 1024 * 1024
# Payload/vendor/credential directories that always stay uninspected.
PAYLOAD_DIRS = {
    "data",
    "artifacts",
    "target",
    "target_w2_rust",
    "target_paket_c2",
    "target_hydrogen_adapters",
    "target_hydrogen_adaptive",
    ".venv",
    "venv",
    ".pytest_cache",
    "node_modules",
    "tools",
    "knowdit-repo-model-0.6.0",
    "external_frameworks",
    "upstream_frameworks",
    ".backup_tokens_cleanup_20261029_2024",
    "ARCHITWEKTURIDEEN",
    "ArCHitektur DIAGrAMME",
    "_archive_202611",
}
# Hard-excluded path components, even inside an opt-in curated framework source.
FRAMEWORK_EXCLUDE_DIRS = {"target", ".git", ".venv", "venv", "__pycache__", ".cargo", "node_modules", "data", "artifacts", "_archive_202611"}
FRAMEWORK_SOURCE_EXTENSIONS = {".rs", ".py", ".toml", ".move", ".md"}
# Hard-excluded by filename, even inside an opt-in curated framework source.
FRAMEWORK_EXCLUDE_NAMES = (".env", "credential", "secret", "token", ".pem", ".key")
RUST_SYMBOL = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(fn|struct|enum|trait|mod)\s+([A-Za-z_][A-Za-z0-9_]*)", re.M)


def git(root: pathlib.Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True, encoding="utf-8")


def module_name(path: str) -> str:
    parts = list(pathlib.PurePosixPath(path).with_suffix("").parts)
    if parts and parts[0] == "src":
        parts.pop(0)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def within(root: pathlib.Path, candidate: pathlib.Path) -> bool:
    """True only if candidate resolves inside root, following symlinks."""
    try:
        candidate.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return False
    return True


def has_excluded_component(rel: str) -> bool:
    parts = set(pathlib.PurePosixPath(rel).parts)
    if parts & FRAMEWORK_EXCLUDE_DIRS:
        return True
    name = pathlib.PurePosixPath(rel).name.lower()
    return any(marker in name for marker in FRAMEWORK_EXCLUDE_NAMES)


def resolve_framework_dir(root: pathlib.Path, raw: str) -> pathlib.Path:
    """Resolve and validate an opt-in framework source relative to root."""
    directory = root / raw
    if directory.is_symlink():
        raise ValueError(f"--framework-source must not be a symlink: {raw}")
    resolved = directory.resolve()
    root_resolved = root.resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ValueError(f"--framework-source escapes the workspace root: {raw}")
    if not resolved.is_dir():
        raise ValueError(f"--framework-source is not an existing directory: {raw}")
    if has_excluded_component(resolved.relative_to(root_resolved).as_posix()):
        raise ValueError(f"--framework-source selects an excluded payload directory: {raw}")
    return resolved


def cargo_packages(fwdir: pathlib.Path) -> list[dict]:
    """Real Cargo package membership from every Cargo.toml under the framework.

    ``manifest`` is relative to the selected framework checkout.
    """
    packages = []
    for directory, dirs, names in os.walk(fwdir, followlinks=False):
        parent = pathlib.Path(directory)
        dirs[:] = sorted(d for d in dirs if not has_excluded_component(d)
                         and not (parent / d).is_symlink() and within(fwdir, parent / d))
        if "Cargo.toml" not in names:
            continue
        manifest = parent / "Cargo.toml"
        if (manifest.is_symlink() or not within(fwdir, manifest)
                or manifest.stat().st_size > MAX_SOURCE_BYTES):
            continue
        try:
            data = tomllib.loads(manifest.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, tomllib.TOMLDecodeError):
            continue
        name = data.get("package", {}).get("name")
        if isinstance(name, str):
            packages.append({"manifest": manifest.relative_to(fwdir).as_posix(), "name": name})
    return packages


def package_for(rel: str, fw_prefix: str, packages: list[dict]) -> str | None:
    """Map a workspace-relative file to its innermost Cargo package name."""
    fw_rel = pathlib.PurePosixPath(rel).relative_to(fw_prefix)
    best, best_depth = None, -1
    for package in packages:
        crate_dir = pathlib.PurePosixPath(package["manifest"]).parent
        crate_prefix = crate_dir.as_posix()
        contained = crate_prefix == "." or fw_rel == crate_dir or str(fw_rel).startswith(crate_prefix + "/")
        if contained and len(crate_dir.parts) > best_depth:
            best, best_depth = package, len(crate_dir.parts)
    return best["name"] if best else None


def collect_framework_source(root: pathlib.Path, raw: str) -> tuple[dict, list[dict], set[str]]:
    """Inventory one curated framework checkout. Reads source text only."""
    fwdir = resolve_framework_dir(root, raw)
    rel_prefix = fwdir.relative_to(root.resolve()).as_posix()
    tracked_all = set(filter(None, git(root, "ls-files", "-z", "--", rel_prefix).split("\0")))
    untracked_all = set(filter(None, git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", rel_prefix).split("\0")))
    packages = cargo_packages(fwdir)
    files, symbols, errors, excluded = [], [], [], []
    for rel in sorted(tracked_all | untracked_all):
        if has_excluded_component(rel):
            excluded.append({"path": rel, "reason": "excluded_directory_or_name"})
            continue
        path = root / rel
        if path.is_symlink():
            excluded.append({"path": rel, "reason": "symlink"})
            continue
        if not within(root, path):
            excluded.append({"path": rel, "reason": "outside_workspace"})
            continue
        if not path.is_file():
            files.append({"path": rel, "tracked": rel in tracked_all, "exists": False, "indexed_content": False})
            continue
        record = {"path": rel, "tracked": rel in tracked_all, "exists": True,
                  "runtime_verified": False, "package": package_for(rel, rel_prefix, packages)}
        size = path.stat().st_size
        record["bytes"] = size
        eligible = path.suffix in FRAMEWORK_SOURCE_EXTENSIONS and size <= MAX_SOURCE_BYTES
        record["indexed_content"] = eligible
        if not eligible:
            files.append(record)
            continue
        raw_bytes = path.read_bytes()
        record["sha256"] = hashlib.sha256(raw_bytes).hexdigest()
        files.append(record)
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        if path.suffix == ".py":
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError as exc:
                errors.append({"path": rel, "kind": "python_syntax", "line": exc.lineno})
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    symbols.append({"path": rel, "line": node.lineno, "end_line": node.end_lineno,
                                    "name": node.name, "kind": type(node).__name__,
                                    "parser": "python_ast", "scope": "framework_source"})
        elif path.suffix == ".rs":
            for match in RUST_SYMBOL.finditer(text):
                symbols.append({"path": rel, "line": text.count("\n", 0, match.start()) + 1,
                                "name": match.group(2), "kind": match.group(1),
                                "parser": "rust_lexical", "scope": "framework_source"})
    summary = {
        "requested": raw,
        "path": rel_prefix,
        "files": len(files),
        "tracked_files": sum(r["tracked"] for r in files),
        "untracked_files": sum(not r["tracked"] for r in files),
        "source_files_hashed": sum("sha256" in r for r in files),
        "symbols": len(symbols),
        "cargo_packages": packages,
        "python_parse_errors": len(errors),
        "excluded_entries": len(excluded),
    }
    return summary, files + symbols + errors, {r["path"] for r in files}


def build(root: pathlib.Path, out: pathlib.Path, framework_sources: list[str] | None = None) -> dict:
    framework_sources = framework_sources or []
    tracked = set(filter(None, git(root, "ls-files", "-z").split("\0")))
    untracked = set(filter(None, git(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0")))
    paths = sorted(tracked | untracked)
    modules = {
        module_name(p): p
        for p in paths
        if p.endswith(".py") and not (set(pathlib.PurePosixPath(p).parts) & PAYLOAD_DIRS)
    }
    files, symbols, imports, errors = [], [], [], []
    for rel in paths:
        path = root / rel
        record = {"path": rel, "tracked": rel in tracked, "exists": path.is_file(), "runtime_verified": False}
        if not record["exists"]:
            files.append(record)
            continue
        record["bytes"] = path.stat().st_size
        eligible = (path.suffix in SOURCE_EXTENSIONS and record["bytes"] <= MAX_SOURCE_BYTES
                    and not (set(pathlib.PurePosixPath(rel).parts) & PAYLOAD_DIRS)
                    and not path.is_symlink()
                    and not any(word in path.name.lower() for word in ["credential", "secret", "token", ".env"]))
        record["indexed_content"] = eligible
        if not eligible:
            files.append(record)
            continue
        raw = path.read_bytes()
        record["sha256"] = hashlib.sha256(raw).hexdigest()
        files.append(record)
        text = raw.decode("utf-8-sig", errors="replace")
        if path.suffix == ".py":
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError as exc:
                errors.append({"path": rel, "kind": "python_syntax", "line": exc.lineno})
                continue
            module = module_name(rel)
            package = module if path.name == "__init__.py" else module.rpartition(".")[0]
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    symbols.append({"path": rel, "line": node.lineno, "end_line": node.end_lineno,
                                    "name": node.name, "kind": type(node).__name__, "parser": "python_ast"})
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    prefix = node.module or ""
                    if node.level:
                        pieces = package.split(".") if package else []
                        prefix = ".".join(pieces[:len(pieces) - node.level + 1] + ([prefix] if prefix else []))
                    names = [prefix] + [prefix + "." + alias.name for alias in node.names if alias.name != "*"]
                else:
                    continue
                for name in sorted(set(filter(None, names))):
                    imports.append({"from": rel, "line": node.lineno, "module": name,
                                    "to": modules.get(name), "resolution": "local" if name in modules else "external_or_dynamic"})
        elif path.suffix == ".rs":
            for match in RUST_SYMBOL.finditer(text):
                symbols.append({"path": rel, "line": text.count("\n", 0, match.start()) + 1,
                                "name": match.group(2), "kind": match.group(1), "parser": "rust_lexical"})

    # Opt-in curated framework indexing: explicit, bounded, non-default.
    fw_files, fw_symbols, fw_summaries = [], [], []
    for raw in framework_sources:
        summary, records, _ = collect_framework_source(root, raw)
        fw_summaries.append(summary)
        fw_files.extend(r for r in records if r.get("exists") is not None or "sha256" in r)
        fw_symbols.extend(r for r in records if r.get("kind") in {"fn", "struct", "enum", "trait", "mod", "FunctionDef", "AsyncFunctionDef", "ClassDef"})
        errors.extend(r for r in records if r.get("kind") == "python_syntax")

    out.mkdir(parents=True, exist_ok=True)
    digests = {}
    for name, rows in [("files", files), ("symbols", symbols), ("imports", imports), ("parse-errors", errors),
                       ("framework-files", fw_files), ("framework-symbols", fw_symbols)]:
        payload = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")
        (out / f"{name}.jsonl").write_bytes(payload)
        digests[name] = hashlib.sha256(payload).hexdigest()
    summary = {"schema_version": 1, "root": str(root), "git_head": git(root, "rev-parse", "HEAD").strip(),
        "files": len(files), "missing_tracked_files": sum(not r["exists"] and r["tracked"] for r in files),
        "source_files_hashed": sum("sha256" in r for r in files), "symbols": len(symbols),
        "local_python_import_edges": sum(r["resolution"] == "local" for r in imports),
        "python_parse_errors": len(errors), "parsers": dict(Counter(r["parser"] for r in symbols)),
        "framework_sources": fw_summaries,
        "framework_source_symbols": len(fw_symbols),
        "content_fingerprints": digests, "output_directory": str(out),
        "limits": ["No runtime verification", "Rust symbols are lexical", "External imports are not wiring failures",
                   "Payload/vendor paths are inventoried without reading",
                   "Git HEAD alone excludes uncommitted changes; use fingerprints",
                   "Framework source indexing is opt-in and reads source only; no execution, no behavioural/runtime coverage claim"]}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--framework-source", action="append", default=[], metavar="REL_PATH",
                        help="Opt-in indexed framework checkout, relative to root; repeatable.")
    parser.add_argument("--strict-python", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        summary = build(root, args.out or root / "artifacts/system-index", args.framework_source)
    except ValueError as exc:
        parser.error(str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if args.strict_python and summary["python_parse_errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
