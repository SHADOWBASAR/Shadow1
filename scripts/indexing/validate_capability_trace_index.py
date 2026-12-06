"""Check that every `path:line` reference in the capability trace index resolves.

Each capability's 8-link chain must point at an existing repository file and a
line inside that file, or be an explicit gap marked with ``FEHLT``. Markdown
anchors (``](../path#L123)``) in the human-readable index are checked the same
way. ``--git-rev`` resolves files from a git revision instead of the working
tree, so uncommitted local edits cannot mask stale line numbers. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INDEX = REPO_ROOT / "docs" / "memory" / "CAPABILITY_TRACE_INDEX.json"
DEFAULT_MARKDOWN = REPO_ROOT / "docs" / "00-CAPABILITY-TRACE-INDEX.md"
MD_ANCHOR_RE = re.compile(r"\]\(\.\./([^)#\s]+)#L(\d+)\)")
REF_RE = re.compile(r"^([A-Za-z0-9_./\-]+\.[A-Za-z0-9]+):(\d+)")


def iter_capabilities(node):
    if isinstance(node, dict):
        if "chain_8_links" in node and "id" in node:
            yield node
        for value in node.values():
            yield from iter_capabilities(value)
    elif isinstance(node, list):
        for value in node:
            yield from iter_capabilities(value)


class LineCounter:
    def __init__(self, root: Path, git_rev: str | None) -> None:
        self.root = root
        self.git_rev = git_rev
        self.cache: dict[str, int | None] = {}

    def __call__(self, rel: str) -> int | None:
        if rel not in self.cache:
            self.cache[rel] = self._count(rel)
        return self.cache[rel]

    def _count(self, rel: str) -> int | None:
        if self.git_rev:
            proc = subprocess.run(
                ["git", "-C", str(self.root), "show", f"{self.git_rev}:{rel}"],
                capture_output=True,
                check=False,
            )
            return proc.stdout.count(b"\n") + (0 if proc.stdout.endswith(b"\n") else 1) if proc.returncode == 0 else None
        root_resolved = self.root.resolve()
        target = (root_resolved / rel).resolve()
        if not target.is_relative_to(root_resolved) or not target.is_file():
            return None
        with target.open("rb") as handle:
            return sum(1 for _ in handle)


def _resolve_within_root(path: Path, root: Path) -> Path:
    root_resolved = root.resolve()
    candidate = path if path.is_absolute() else (root_resolved / path)
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root_resolved):
        raise ValueError(f"Path outside repository root: {path}")
    return resolved


def check_ref(label: str, rel: str, line: int, count_lines: LineCounter, errors: list[str]) -> None:
    total = count_lines(rel)
    if total is None:
        errors.append(f"{label}: missing file {rel}")
    elif line < 1 or line > total:
        errors.append(f"{label}: {rel}:{line} beyond {total} lines")


def validate(index_path: Path, root: Path, markdown_path: Path | None = None, git_rev: str | None = None) -> list[str]:
    safe_index = _resolve_within_root(index_path, root)
    data = json.loads(safe_index.read_text(encoding="utf-8"))
    errors: list[str] = []
    capabilities = list(iter_capabilities(data))
    if not capabilities:
        return [f"{safe_index}: no capabilities with chain_8_links found"]
    count_lines = LineCounter(root, git_rev)
    for cap in capabilities:
        cap_id = cap["id"]
        for link, value in cap["chain_8_links"].items():
            text = str(value).strip()
            if text.upper().startswith("FEHLT") or text.upper().startswith("N/A"):
                continue
            match = REF_RE.match(text)
            if match:
                check_ref(f"{cap_id}.{link}", match.group(1), int(match.group(2)), count_lines, errors)
    if markdown_path is not None:
        safe_markdown = _resolve_within_root(markdown_path, root)
        if safe_markdown.is_file():
            for lineno, text in enumerate(safe_markdown.read_text(encoding="utf-8").splitlines(), 1):
                for match in MD_ANCHOR_RE.finditer(text):
                    check_ref(f"{safe_markdown.name}:{lineno}", match.group(1), int(match.group(2)), count_lines, errors)
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--git-rev", default=None, help="validate against this git revision instead of the working tree")
    args = parser.parse_args(argv)
    errors = validate(args.index, args.root, args.markdown, args.git_rev)
    for err in errors:
        print(f"ERROR {err}", file=sys.stderr)
    if errors:
        return 1
    print(f"capability trace index OK: {args.index}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
