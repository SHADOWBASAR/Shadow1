#!/usr/bin/env python3
"""Update WORKTREE_INDEX.json component statuses to DONE."""

import json

def update():
    with open("WORKTREE_INDEX.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    for mod in data.get("modules", []):
        if mod.get("module_id") == "MOD-01-RUST-CONTROLLER":
            mod["status"] = "DONE"
            for sub in mod.get("subcomponents", []):
                sub["status"] = "DONE"
        elif mod.get("module_id") == "MOD-04-EXTERNAL-FRAMEWORKS":
            # belobog, sui-prover, etc.
            for sub in mod.get("subcomponents", []):
                if sub.get("file") in ["external_frameworks/belobog", "external_frameworks/sui-prover", "external_frameworks/sui-lending-protocol"]:
                    sub["status"] = "DONE"
            mod["status"] = "DONE"

    # Also add doc 07 and doc 08 to MOD-06 if not present
    for mod in data.get("modules", []):
        if mod.get("module_id") == "MOD-06-DOCS-AND-SPECIFICATIONS":
            existing = {s["file"] for s in mod.get("subcomponents", [])}
            if "docs/07_CODEX_GAP_REPORT.md" not in existing:
                mod["subcomponents"].append({
                    "file": "docs/07_CODEX_GAP_REPORT.md",
                    "description": "Codex CLI & Rust Controller Gap Analysis: All 6 Gaps Closed & Verified on GCP Spot VM",
                    "status": "DONE",
                    "dataflow_target": "Verification Abnahme & Review"
                })
            if "docs/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md" not in existing:
                mod["subcomponents"].append({
                    "file": "docs/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md",
                    "description": "Unified Dual-Graph Storage, Neo4j 5.26+ Mirror, Anti-FP Cypher Gate & 5 Knowledge Stores",
                    "status": "DONE",
                    "dataflow_target": "Multi-Tier Storage Synchronization"
                })
            if "docs/09_CROSS_PACKAGE_AND_MULTI_TIER_EXECUTION_MASTER_GUIDE.md" not in existing:
                mod["subcomponents"].append({
                    "file": "docs/09_CROSS_PACKAGE_AND_MULTI_TIER_EXECUTION_MASTER_GUIDE.md",
                    "description": "Cross-Package & Multi-Tier Execution Master Guide for 16 Crates, Spot VM, Jetson & Foundry IQ",
                    "status": "DONE",
                    "dataflow_target": "Distributed Execution Orchestration"
                })
            if "docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md" not in existing:
                mod["subcomponents"].append({
                    "file": "docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md",
                    "description": "Canonical Verification & Markov System Specification (v4.0): 373,740 Function-Defect Matrix, 9x9 Absorbing Markov Chain & Multi-Tier Topology",
                    "status": "DONE",
                    "dataflow_target": "Markov Verification & Combinatorial Audit"
                })

    with open("WORKTREE_INDEX.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print("WORKTREE_INDEX.json successfully updated: All Controller, Framework, and Graph components marked DONE!")

if __name__ == "__main__":
    update()

