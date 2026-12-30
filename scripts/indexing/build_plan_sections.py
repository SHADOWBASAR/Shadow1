"""Publish a revision-bound lookup table for plan sections and Mermaid sources."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


def git(*args):
    return subprocess.check_output(["git", *args])


def validate_mermaid_syntax(code: str) -> tuple[bool, str]:
    """Validate common Mermaid diagram syntax (flowchart, graph, sequence, etc.)."""
    lines = [line.strip() for line in code.splitlines() if line.strip() and not line.strip().startswith("%%")]
    if not lines:
        return False, "Empty diagram"
    first = lines[0].lower()
    valid_prefixes = (
        "flowchart", "graph", "sequencediagram", "classdiagram",
        "statediagram", "statediagram-v2", "erdiagram", "pie",
        "gantt", "gitgraph", "journey", "quadrantchart", "xychart-beta"
    )
    if not any(first.startswith(p) for p in valid_prefixes):
        return False, f"Unknown diagram type header: {first}"
    
    subgraph_depth = 0
    for line in lines:
        tokens = line.split()
        if tokens and tokens[0].lower() == "subgraph":
            subgraph_depth += 1
        elif tokens and tokens[0].lower() == "end":
            subgraph_depth -= 1
            if subgraph_depth < 0:
                return False, "Unmatched 'end' without preceding subgraph"
    if subgraph_depth != 0:
        return False, f"Unbalanced subgraphs: {subgraph_depth} unclosed"
    return True, "Valid"


def sections(content: str, path: str, revision: str) -> tuple[list[dict], list[dict]]:
    entries = []
    mermaids = []
    heading = ""
    fence = None
    start = None
    lines = content.splitlines()
    open_headings = []
    anchor = None
    for number, line in enumerate(lines, 1):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence is not None:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                if start is not None:
                    code_lines = lines[start:number - 1]
                    code = "\n".join(code_lines)
                    source_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
                    is_valid, reason = validate_mermaid_syntax(code)
                    mermaid_entry = {
                        "kind": "mermaid",
                        "path": path,
                        "heading": heading,
                        "start": start,
                        "end": number,
                        "lines": [start, number],
                        "source_hash": source_hash,
                        "git_revision": revision,
                        "syntax_valid": is_valid,
                        "syntax_status": reason,
                        # German localized aliases for strict schema/query parity:
                        "pfad": path,
                        "ueberschrift": heading,
                        "zeilen": [start, number],
                        "quellenhash": source_hash,
                    }
                    entries.append(mermaid_entry)
                    mermaids.append(mermaid_entry)
                fence, start = None, None
            continue
        if marker:
            fence = marker[1]
            start = number if marker[2].strip().lower() == "mermaid" else None
            continue
        explicit_anchor = re.fullmatch(r'\s*<a id="([^"]+)"></a>\s*', line)
        if explicit_anchor:
            anchor = explicit_anchor[1]
            continue
        title = re.match(r"^ {0,3}(#{1,6})\s+(.+)$", line)
        if title:
            level = len(title[1])
            heading = title[2].strip()
            while open_headings and open_headings[-1]["level"] >= level:
                open_headings.pop()["end"] = number - 1
            entry = dict(kind="heading", heading=heading, level=level,
                         start=number, end=len(lines),
                         trail=[parent["heading"] for parent in open_headings] + [heading])
            if anchor:
                entry["anchor"] = anchor
            entries.append(entry)
            open_headings.append(entry)
        if line.strip():
            anchor = None
    if start is not None:
        raise ValueError(f"Unclosed Mermaid block at line {start} in {path}")
    return entries, mermaids


CONTROL_JSON = (
    "config/environments.json",
    "config/architecture_source_inventory.json",
    "docs/coordination.json",
    "docs/progress.json",
    "docs/00-MASTER-INDEX.json",
    "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json",
    "docs/memory/CAPABILITY_TRACE_INDEX.json",
    "docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json",
)


def json_paths(value, pointer=""):
    """Index structural JSON references without exporting field values."""
    yield {"kind": "json_pointer", "pointer": pointer, "type": type(value).__name__}
    if isinstance(value, dict):
        for key, child in value.items():
            token = key.replace("~", "~0").replace("/", "~1")
            yield from json_paths(child, f"{pointer}/{token}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", action="store_true", help="Inspect local files against HEAD")
    parser.add_argument("--out", type=Path, default=Path("out/plan_sections.json"))
    args = parser.parse_args()
    revision = git("rev-parse", "HEAD").decode().strip()
    roots = [
        "README.md", "implementation_plan.md", "shadow1_full_architecture_master_plan.md",
        "docs/00-MASTER-ARCHITECTURE-PLAN.md", "docs/00-NAVIGATION-HUB.md",
        "docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md", "docs/plans", "schemas",
        *CONTROL_JSON,
    ]

    def included(name):
        return name.endswith(".md") or name in CONTROL_JSON or (
            name.startswith("schemas/") and name.endswith(".json")
        )

    raw_names = git("ls-tree", "-r", "--name-only", "-z", revision, "--", *roots)
    committed_names = {name for name in raw_names.decode().split("\0") if included(name)}
    names = committed_names
    if args.worktree:
        names = {path.as_posix() for root in map(Path, roots)
                 for path in (root.rglob("*") if root.is_dir() else [root])
                 if path.is_file() and included(path.as_posix())}

    files = []
    all_mermaids = []
    for name in sorted(names):
        data = Path(name).read_bytes() if args.worktree else git("show", f"{revision}:{name}")
        try:
            if name.endswith(".md"):
                entries, diagrams = sections(data.decode("utf-8-sig"), name, revision)
                for diagram in diagrams:
                    diagram["source_mode"] = "worktree" if args.worktree else "commit"
                all_mermaids.extend(diagrams)
            else:
                entries = list(json_paths(json.loads(data)))
        except (ValueError, UnicodeError) as error:
            raise ValueError(f"{name}: {error}") from error
        files.append(dict(path=name, sha256=hashlib.sha256(data).hexdigest(), entries=entries))

    out = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "commit": revision,
        "git_revision": revision,
        "source_mode": "worktree" if args.worktree else "commit",
        "summary": {
            "total_files": len(files),
            "total_mermaid_diagrams": len(all_mermaids),
            "cap44_covered": any("CAP44" in f["path"] for f in files),
            "stages_covered": sum(1 for f in files if f["path"].startswith("docs/plans/stages/")),
            "sections_covered": sum(1 for f in files if f["path"].startswith("docs/plans/sections/")),
        },
        "mermaid_diagrams": all_mermaids,
        "files": files,
        "render_status": {
            "rendered": False,
            "syntax_valid_count": sum(m["syntax_valid"] for m in all_mermaids),
            "all_syntax_valid": all(m["syntax_valid"] for m in all_mermaids),
        },
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Indexed {len(files)} files and {len(all_mermaids)} Mermaid diagrams into {out}")


if __name__ == "__main__":
    main()
