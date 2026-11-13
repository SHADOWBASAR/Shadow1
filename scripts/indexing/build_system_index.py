"""Build a bounded, content-free source index for CI and agent retrieval.

Inventory every Git-known path, including absent tracked files and nonignored
untracked files. Parse Python AST; label Rust matches lexical, not semantic.
Never execute indexed code or emit source literals, credentials, or payloads.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import pathlib
import re
import subprocess
from collections import Counter

SOURCE_EXTENSIONS = {".py", ".rs", ".toml", ".json", ".yml", ".yaml", ".md", ".sh"}
MAX_SOURCE_BYTES = 2 * 1024 * 1024
PAYLOAD_DIRS = {"data", "artifacts", "target", ".venv", "node_modules", "external_frameworks", "upstream_frameworks"}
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


def build(root: pathlib.Path, out: pathlib.Path) -> dict:
    tracked = set(filter(None, git(root, "ls-files", "-z").split("\0")))
    untracked = set(filter(None, git(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0")))
    paths = sorted(tracked | untracked)
    modules = {module_name(p): p for p in paths if p.endswith(".py")}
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
    out.mkdir(parents=True, exist_ok=True)
    digests = {}
    for name, rows in [("files", files), ("symbols", symbols), ("imports", imports), ("parse-errors", errors)]:
        payload = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")
        (out / f"{name}.jsonl").write_bytes(payload)
        digests[name] = hashlib.sha256(payload).hexdigest()
    summary = {"schema_version": 1, "root": str(root), "git_head": git(root, "rev-parse", "HEAD").strip(),
        "files": len(files), "missing_tracked_files": sum(not r["exists"] and r["tracked"] for r in files),
        "source_files_hashed": sum("sha256" in r for r in files), "symbols": len(symbols),
        "local_python_import_edges": sum(r["resolution"] == "local" for r in imports),
        "python_parse_errors": len(errors), "parsers": dict(Counter(r["parser"] for r in symbols)),
        "content_fingerprints": digests, "output_directory": str(out),
        "limits": ["No runtime verification", "Rust symbols are lexical", "External imports are not wiring failures",
                   "Payload/vendor paths are inventoried without reading", "Git HEAD alone excludes uncommitted changes; use fingerprints"]}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--strict-python", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    summary = build(root, args.out or root / "artifacts/system-index")
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if args.strict_python and summary["python_parse_errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
