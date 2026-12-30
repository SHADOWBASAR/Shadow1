"""Lint tests for fenced Mermaid diagrams across active docs/ and implementation_plan.md."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

SUPPORTED_MERMAID_TYPES = {
    "flowchart",
    "graph",
    "sequencediagram",
    "statediagram",
    "statediagram-v2",
    "classdiagram",
    "erdiagram",
    "xychart-beta",
}

UNQUOTED_PAREN_RE = re.compile(
    r"(?<![A-Za-z0-9_])([A-Za-z0-9_]+)\[(?!\"|\(\")([^\"\]\n]*\([^\]\n]*\)[^\"\]\n]*)\]"
)


def _iter_active_markdown_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted((REPO_ROOT / "docs").rglob("*.md")):
        rel_parts = path.relative_to(REPO_ROOT).parts
        # Preserve historical recovery-evidence snapshots untouched.
        if "recovery-evidence" in rel_parts:
            continue
        files.append(path)
    impl_plan = REPO_ROOT / "implementation_plan.md"
    if impl_plan.exists():
        files.append(impl_plan)
    return files


def _extract_mermaid_blocks(path: Path) -> tuple[list[tuple[int, list[str]]], int | None]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    blocks: list[tuple[int, list[str]]] = []
    in_mermaid = False
    start_line = 0
    buf: list[str] = []

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not in_mermaid:
            if stripped.startswith("```mermaid"):
                in_mermaid = True
                start_line = idx
                buf = []
        else:
            if stripped.startswith("```"):
                in_mermaid = False
                blocks.append((start_line, buf))
            else:
                buf.append(line)

    unclosed_at = start_line if in_mermaid else None
    return blocks, unclosed_at


def _detect_diagram_type(block_lines: list[str]) -> str:
    for line in block_lines:
        s = line.strip()
        if not s or s.startswith("%%") or s.startswith("---"):
            continue
        return s.split()[0].lower()
    return "empty"


def test_active_mermaid_diagrams_are_valid() -> None:
    unclosed: list[str] = []
    unsupported: list[str] = []
    unquoted_parens: list[str] = []

    for md_path in _iter_active_markdown_files():
        rel = md_path.relative_to(REPO_ROOT).as_posix()
        blocks, unclosed_at = _extract_mermaid_blocks(md_path)
        if unclosed_at is not None:
            unclosed.append(f"{rel}:{unclosed_at}")

        for start_line, block_lines in blocks:
            dtype = _detect_diagram_type(block_lines)
            if dtype not in SUPPORTED_MERMAID_TYPES:
                unsupported.append(f"{rel}:{start_line} ({dtype})")

            for offset, line in enumerate(block_lines, start=1):
                if UNQUOTED_PAREN_RE.search(line):
                    unquoted_parens.append(f"{rel}:{start_line + offset}: {line.strip()}")

    assert not unclosed, f"Unclosed mermaid fences: {unclosed}"
    assert not unsupported, f"Unsupported mermaid diagram types: {unsupported}"
    assert not unquoted_parens, f"Unquoted parentheses in node labels: {unquoted_parens}"
