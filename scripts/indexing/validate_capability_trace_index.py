"""Check that every `path:line` reference in the capability trace index resolves.

Each capability's 8-link chain must point at an existing repository file and a
line inside that file, or be an explicit gap marked with ``FEHLT``. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INDEX = REPO_ROOT / "docs" / "memory" / "CAPABILITY_TRACE_INDEX.json"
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


def validate(index_path: Path, root: Path) -> list[str]:
    data = json.loads(index_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    capabilities = list(iter_capabilities(data))
    if not capabilities:
        return [f"{index_path}: no capabilities with chain_8_links found"]
    line_counts: dict[Path, int] = {}
    for cap in capabilities:
        cap_id = cap["id"]
        for link, value in cap["chain_8_links"].items():
            text = str(value).strip()
            if text.upper().startswith("FEHLT") or text.upper().startswith("N/A"):
                continue
            match = REF_RE.match(text)
            if not match:
                continue
            rel, line = match.group(1), int(match.group(2))
            target = (root / rel).resolve()
            if not target.is_file():
                errors.append(f"{cap_id}.{link}: missing file {rel}")
                continue
            if target not in line_counts:
                with target.open("rb") as handle:
                    line_counts[target] = sum(1 for _ in handle)
            if line < 1 or line > line_counts[target]:
                errors.append(f"{cap_id}.{link}: {rel}:{line} beyond {line_counts[target]} lines")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    errors = validate(args.index, args.root)
    for err in errors:
        print(f"ERROR {err}", file=sys.stderr)
    if errors:
        return 1
    print(f"capability trace index OK: {args.index}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
