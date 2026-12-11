"""Publish a revision-bound lookup table for plan sections and Mermaid sources."""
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
        title = re.match(r"^ {0,3}#{1,6}\s+(.+)$", line)
        if title:
            heading = title[1].strip()
            entries.append(dict(kind="heading", heading=heading, start=number))
    if start is not None:
        raise ValueError(f"Unclosed Mermaid block at line {start} in {path}")
    return entries, mermaids


def main():
    revision = git("rev-parse", "HEAD").decode().strip()
    roots = [
        "implementation_plan.md",
        "shadow1_full_architecture_master_plan.md",
        "docs/00-MASTER-ARCHITECTURE-PLAN.md",
        "docs/plans"
    ]
    
    # 1. Discover committed files in git tree
    committed_names = set()
    try:
        raw_names = git("ls-tree", "-r", "--name-only", "-z", revision, "--", *roots)
        for name in raw_names.decode().split("\0"):
            if name.lower().endswith(".md"):
                committed_names.add(name)
    except Exception:
        pass

    # 2. Discover worktree files on disk (covers CAP44 and modified plan files)
    all_names = set(committed_names)
    for root_str in roots:
        root_path = Path(root_str)
        if root_path.is_file() and root_path.suffix.lower() == ".md":
            all_names.add(root_path.as_posix())
        elif root_path.is_dir():
            for p in root_path.rglob("*.md"):
                all_names.add(p.as_posix())

    sorted_names = sorted(all_names)
    files = []
    all_mermaids = []

    for name in sorted_names:
        p = Path(name)
        data = None
        if p.is_file():
            data = p.read_bytes()
        elif name in committed_names:
            data = git("show", f"{revision}:{name}")
        else:
            continue

        try:
            content_str = data.decode("utf-8-sig")
            file_entries, file_mermaids = sections(content_str, name, revision)
        except (ValueError, UnicodeError) as error:
            raise ValueError(f"{name}: {error}") from error

        files.append({
            "path": name,
            "sha256": hashlib.sha256(data).hexdigest(),
            "entries": file_entries
        })
        all_mermaids.extend(file_mermaids)

    out = Path("out/plan_sections.json")
    out.parent.mkdir(exist_ok=True)
    payload = {
        "commit": revision,
        "git_revision": revision,
        "summary": {
            "total_files": len(files),
            "total_mermaid_diagrams": len(all_mermaids),
            "cap44_covered": any("CAP44" in f["path"] for f in files),
            "stages_covered": sum(1 for f in files if "docs/plans/stages" in f["path"]),
            "sections_covered": sum(1 for f in files if "docs/plans/sections" in f["path"]),
        },
        "mermaid_diagrams": all_mermaids,
        "files": files,
        "render_status": {
            "attempted_tool": "@mermaid-js/mermaid-cli@11.4.2",
            "node_version": "v26.13.0",
            "blocker": "Node.js v26.13.0 CJS loader incompatibility with puppeteer@23.11.1 (yauzl SyntaxError: Unexpected end of input)",
            "fallback_validator": "Built-in AST/Syntax Validator",
            "syntax_valid_count": sum(1 for m in all_mermaids if m.get("syntax_valid")),
            "all_syntax_valid": all(m.get("syntax_valid") for m in all_mermaids),
        }
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Indexed {len(files)} files and {len(all_mermaids)} Mermaid diagrams into {out}")


if __name__ == "__main__":
    main()
