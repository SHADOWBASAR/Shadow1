#!/usr/bin/env python3
import json
from datetime import datetime, timezone

with open("WORKTREE_INDEX.json", "r", encoding="utf-8") as f:
    idx = json.load(f)

idx["version"] = "2.0.0"
idx["timestamp"] = datetime.now(timezone.utc).isoformat()

for mod in idx["modules"]:
    if mod["module_id"] == "MOD-06-DOCS-AND-SPECIFICATIONS":
        existing_files = {sub["file"] for sub in mod["subcomponents"]}
        doc27 = {
            "file": "docs/27_DEEP_COMBINATORIAL_ORACLE_AND_LENDING_ZERO_DAYS_REPORT.md",
            "description": "Combinatorial & Oracle Zero-Days Report (v9.0 Master): 8 new unpatched zero-days ($307M TVL new, $860.98M total TVL across 40 findings), MSL specs, Z3 SMT proofs and defensive patches",
            "status": "DONE",
            "dataflow_target": "Authoritative Master Zero-Day Catalog"
        }
        if doc27["file"] not in existing_files:
            mod["subcomponents"].append(doc27)
        break

with open("WORKTREE_INDEX.json", "w", encoding="utf-8") as f:
    json.dump(idx, f, indent=2)

print("WORKTREE_INDEX.json updated to v2.0.0 with Doc 27.")

