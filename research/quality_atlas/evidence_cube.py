"""Offline source-coverage cube for explicit change nodes in a curated atlas.

Each row is local to one change: shared targets do not transfer release or
source assertions between changes. URL counts are distinct citations, not
independent witnesses, and the cube assigns no scores or priorities.
"""

import argparse
import json
from pathlib import Path

try:
    from atlas import AtlasError, select
except ImportError:
    from research.quality_atlas.atlas import AtlasError, select


RELATION_DIMENSIONS = {
    "addresses": "problems",
    "touches": "components",
    "shipped_in": "releases",
}


def project(data, as_of=None):
    """Validate/select with atlas.py, then count direct distinct targets and URLs."""
    selected = select(data, as_of=as_of)
    changes = sorted(node["id"] for node in selected["nodes"] if node["kind"] == "change")
    buckets = {
        change: {"problems": set(), "components": set(), "releases": set(), "source_urls": set()}
        for change in changes
    }
    for edge in selected["edges"]:
        row = buckets[edge["src"]]
        row[RELATION_DIMENSIONS[edge["rel"]]].add(edge["dst"])
        row["source_urls"].add(edge["source"])
    return {
        "as_of": as_of,
        "changes": [
            {
                "change_id": change,
                "counts": {dimension: len(buckets[change][dimension]) for dimension in
                           ("problems", "components", "releases", "source_urls")},
                "source_urls": sorted(buckets[change]["source_urls"]),
            }
            for change in changes
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", metavar="INPUT.json", type=Path)
    parser.add_argument("--as-of", metavar="YYYY-MM-DD")
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8") as stream:
            data = json.load(stream)
        result = project(data, as_of=args.as_of)
    except (OSError, UnicodeError, json.JSONDecodeError, AtlasError) as exc:
        parser.exit(2, f"evidence_cube: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
