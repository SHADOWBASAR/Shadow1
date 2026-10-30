#!/usr/bin/env python3
import json
from datetime import datetime, timezone

with open("WORKTREE_INDEX.json", "r", encoding="utf-8") as f:
    idx = json.load(f)

idx["version"] = "1.8.0"
idx["timestamp"] = datetime.now(timezone.utc).isoformat()

# Find MOD-06-DOCS-AND-SPECIFICATIONS
doc_module = None
for mod in idx["modules"]:
    if mod["module_id"] == "MOD-06-DOCS-AND-SPECIFICATIONS":
        doc_module = mod
        break

if doc_module:
    existing_files = {sub["file"] for sub in doc_module["subcomponents"]}
    
    docs_to_add = [
        {
            "file": "docs/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md",
            "description": "Authoritative Final & Verification Report (v4.0): Formal proof of Move bugs (Cetus, balance::join Linter Guard), 373,740 BigQuery matrix, Neo4j dual-graph telemetry",
            "status": "DONE",
            "dataflow_target": "Authoritative Finding Verification"
        },
        {
            "file": "docs/12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md",
            "description": "Consolidated Mathematical Specification (v5.0): 9-state Markov chain, 3-tier cascade space reduction, 10 micro-drain metrics in u256, 8-rule Anti-FP gate",
            "status": "DONE",
            "dataflow_target": "Mathematical Modeling Core"
        },
        {
            "file": "docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md",
            "description": "Canonical Domain Knowledge & Synthesis Audit (v5.0): Audit of 68 domain patterns, 30 defect classes, 5 cross-protocol attack combinations",
            "status": "DONE",
            "dataflow_target": "Domain Knowledge Graph"
        },
        {
            "file": "docs/14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md",
            "description": "Multi-Tier Storage & Persistence Audit (v5.1): GCS Buckets, 95 BigQuery tables, Jetson Orin NVMe, Ubuntu Neo4j 5.26+ and Spot VM snapshots",
            "status": "DONE",
            "dataflow_target": "Multi-Tier Cluster Persistence"
        },
        {
            "file": "docs/15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md",
            "description": "Move Decompiler Analysis Matrix (v5.0): Deep-dive into Revela, Mysten Labs Disassembler, SuiGPT MAD, OtterSec movetool and MoveScan",
            "status": "DONE",
            "dataflow_target": "Decompiler Pipeline"
        },
        {
            "file": "docs/16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md",
            "description": "Movy vs. Belobog Comparative Study (v5.0): Type-guided greybox vs. concolic SMT inversion, memory footprints, UCB1 synergy, DOM-001 to DOM-075",
            "status": "DONE",
            "dataflow_target": "Fuzzer Synergy Optimization"
        },
        {
            "file": "docs/17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md",
            "description": "Master Cluster Verification & Zero-Day Discovery Report (v5.2): Live multi-node verification, zero-day proofs across NAVI and Cetus",
            "status": "DONE",
            "dataflow_target": "Cluster Telemetry & Ground Truth"
        },
        {
            "file": "docs/18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md",
            "description": "Cross-Protocol Interaction Matrix & Action Plan (v5.3): Full graph linkage of 16 findings ($6.68M TVL), Move Prover specs, Immunefi disclosure matrix",
            "status": "DONE",
            "dataflow_target": "Cross-Protocol Synthesis"
        },
        {
            "file": "docs/19_ZERO_DAY_FORMAL_SPECIFICATIONS_AND_FALSIFICATION_PROOFS.md",
            "description": "Formal MSL Specifications & Z3 SMT Proofs (v5.4): Move Prover specs (spec module, ensures, aborts_if) for all zero-days with production patches",
            "status": "DONE",
            "dataflow_target": "Move Prover MSL Specs"
        },
        {
            "file": "docs/20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md",
            "description": "Canonical Catalog of all 24 Verified Findings & Zero-Days ($360.78M TVL Risk): Full technical inventory from Neo4j Master, witnesses, and root causes",
            "status": "DONE",
            "dataflow_target": "Master Finding Inventory"
        },
        {
            "file": "docs/21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md",
            "description": "System Operations, Disaster Recovery & Resync Guide (v5.5): SOP for backup pipelines, live disk snapshots without downtime, atomic resync",
            "status": "DONE",
            "dataflow_target": "DevOps & Recovery Operations"
        },
        {
            "file": "docs/22_AUTONOMOUS_ZERO_DAY_DISCOVERY_AND_CROSS_PROTOCOL_FALSIFICATION_REPORT.md",
            "description": "Autonomous Zero-Day Discovery & Cross-Protocol Falsification (v5.6): 4 new unpatched zero-days ($150M reserve deadlock, xOracle DoS, limiter starvation)",
            "status": "DONE",
            "dataflow_target": "Zero-Day Research"
        },
        {
            "file": "docs/23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md",
            "description": "Multi-Dimensional Entangled Zero-Day Report (v5.7): 4 new phase-shifted, temporal, and composability zero-days ($360.78M TVL aggregate risk)",
            "status": "DONE",
            "dataflow_target": "Multi-Dimensional Analysis"
        },
        {
            "file": "docs/24_MULTI_VARIATE_SMT_BV_FORMAL_VERIFICATION_REPORT.md",
            "description": "Multi-Variate Non-Linear Constraint Engine Report: Z3 SMT-LIB2 bit-vector proofs, phantom solvency, and fixed-point scale overflow verification",
            "status": "DONE",
            "dataflow_target": "SMT Bit-Vector Prover"
        },
        {
            "file": "docs/24_UNIFIED_OMNI_DIMENSIONAL_HYPER_AGENT_AND_FULL_AUDIT_REPORT.md",
            "description": "Unified Omni-Dimensional Hyper-Agent Architecture & Synthesis (v6.0): Convergence of 5 specialized agents into omni_dimensional_hyper_verifier",
            "status": "DONE",
            "dataflow_target": "Master Agent Convergence"
        },
        {
            "file": "docs/25_DEFINITIVE_OMNI_DIMENSIONAL_HYPER_VERIFICATION_REPORT.md",
            "description": "Definitive Omni-Dimensional Hyper-Verification Report (v7.0 Master): Complete formal verification across all 4 dimensions, 24 verified zero-days ($360.78M TVL), MSL specs and defensive patches",
            "status": "DONE",
            "dataflow_target": "Omni-Dimensional Master Proof Suite"
        }
    ]
    
    for item in docs_to_add:
        if item["file"] not in existing_files:
            doc_module["subcomponents"].append(item)
            existing_files.add(item["file"])
            
    with open("WORKTREE_INDEX.json", "w", encoding="utf-8") as f:
        json.dump(idx, f, indent=2)
    print("WORKTREE_INDEX.json updated to v1.8.0 with all docs up to Doc 25.")
else:
    print("MOD-06-DOCUMENTATION-SUITE not found.")
