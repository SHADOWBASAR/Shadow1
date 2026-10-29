#!/usr/bin/env python3
"""
================================================================================
SHADOW ASI-ARCH — Multimodal 10-PDF Architectural Synthesizer & Discovery Indexer
Project: shadow-511912 | Dataset: shadow_asi_arch | Location: europe-west3
Author: Shadow Defensive AI Swarm (Synthesizing doc_01 through doc_10)

This script:
1. Ingests the 10 full architectural specifications from ARCHITWEKTURIDEEN/_extracted_text.
2. Synthesizes key tables, formulas, and cross-framework linkages via BigQuery AI.GENERATE.
3. Indexes all 10 architectural specifications into Google Cloud Discovery Engine.
4. Saves multimodal synthesis to C:\\Users\\User\\Desktop\\Shadow1\\data\\knowledge\\multimodal_10pdf_synthesis.json.
================================================================================
"""

import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")

import os
import json
import time
import urllib.request
import urllib.error
from google.cloud import bigquery

PROJECT_ID = "shadow-511912"
LOCATION = "europe-west3"
TEXT_DIR = r"C:\Users\User\Desktop\Shadow1\ARCHITWEKTURIDEEN\_extracted_text"
OAUTH_PATH = r"C:\Users\User\.gemini\oauth_creds.json"
OUTPUT_PATH = r"C:\Users\User\Desktop\Shadow1\data\knowledge\multimodal_10pdf_synthesis.json"

DOC_MAPPING = [
    {
        "doc_id": "DOC-01-HARDWARE-TOPOLOGY",
        "file": "doc_01_8f798d83d75b.md",
        "title": "Hardware & Cloud 3-Tier Topology (Laptop, Jetson, Cloud Heavy Compute)",
        "domains": ["hardware_topology", "cloud_architecture", "belobog_isolation"],
        "core_focus": "Three-tier compute separation. Heavy frameworks (Belobog, Move Prover, Z3) run strictly in Cloud/Azure VMs (Standard_D8s_v5), Jetson handles 24/7 edge screening, PC acts as control cockpit."
    },
    {
        "doc_id": "DOC-02-DUAL-GRAPH-ENGINE",
        "file": "doc_02_9fdb5620fa47.md",
        "title": "Dual Graph Architecture (Protocol Graph & Execution Graph Coupling)",
        "domains": ["dual_graph", "graphnosis", "kuzu", "state_transition"],
        "core_focus": "Coupling Protocol Graph (Move packages, modules, entrypoints) with Execution Graph (shared objects, PTB sequences, dynamic fields) to prevent state explosion."
    },
    {
        "doc_id": "DOC-03-SOPHIA-EPISODIC-MEMORY",
        "file": "doc_03_61c8172400af.md",
        "title": "Sophia III Episodic Trajectory Cache & 80-90% Reasoning Reduction",
        "domains": ["episodic_memory", "sophia_iii", "trajectory_deduplication"],
        "core_focus": "SQLite episodic cache storing verified AST hashes, successful CoT trajectories, and disproven hypotheses, eliminating 80-90% redundant LLM token spend."
    },
    {
        "doc_id": "DOC-04-ADK-SWARM-ORCHESTRATION",
        "file": "doc_04_2688a5c0b296.md",
        "title": "8-Role ADK Swarm & OpenClaw Collaborative Orchestration",
        "domains": ["adk_swarm", "openclaw", "multi_agent", "role_specialization"],
        "core_focus": "Division of labor across 8 roles (Chief Scientist, Math Agent, Cartographer, Protocol Economist, Tool Engineer, Search Scientist, Skeptic, Evolution Agent)."
    },
    {
        "doc_id": "DOC-05-RUST-CONTROLLER-WORKSPACE",
        "file": "doc_05_cd59cc71bdc0.md",
        "title": "10-Crate Modular Rust Workspace & Fast Hot-Path Controller",
        "domains": ["rust_workspace", "tokio_event_bus", "fast_hot_path"],
        "core_focus": "High-throughput asynchronous Tokio event bus, zero-allocation BCS deserializers, capability registries, and local situation package compressors."
    },
    {
        "doc_id": "DOC-06-MOVE-BYTECODE-FRAMEWORKS",
        "file": "doc_06_aa7da804c673.md",
        "title": "Deep Move Bytecode Framework Wiring & Tool Oracle Holes",
        "domains": ["move_bytecode", "belobog", "revela", "move_prover"],
        "core_focus": "Detailed integration and gap analysis of Belobog (cross-package), Revela decompiler, Move Prover, and Certora, closing the oracle hole."
    },
    {
        "doc_id": "DOC-07-ACCUMULATION-DRIFT-TRACKER",
        "file": "doc_07_20f79388e2b2.md",
        "title": "Multi-Window Temporal Accumulation & 10 Formal Drift Metrics",
        "domains": ["temporal_accumulation", "micro_drain", "state_priming"],
        "core_focus": "Tracking multi-window sequences across 5 horizons (1_tx to 30_epochs) using 10 formal metrics (E_anom, D_rounding, R_bad_debt, I_desync, etc.)."
    },
    {
        "doc_id": "DOC-08-4D-TRIPLE-GENERATOR",
        "file": "doc_08_8cf3f86f1498.md",
        "title": "4D Triple Search-Space Reduction (4060 down to 800 Actionable Audits)",
        "domains": ["4d_triples", "search_reduction", "channel_filtering"],
        "core_focus": "Combinatorial reduction of 30 defect classes down to 96 Tier-1, 300 Tier-2 causal chains, and 400 Tier-3 cross-protocol audits using 6 touch channels."
    },
    {
        "doc_id": "DOC-09-SEARCH-GATING-CASCADE",
        "file": "doc_09_977faf9e52f6.md",
        "title": "3-Tier Search Gating Cascade (0-Token Local -> Internal Cloud -> External Discovery)",
        "domains": ["search_gating", "zero_token_retrieval", "cost_control"],
        "core_focus": "Strict search gating: Layer 1 local query (0 tokens), Layer 2 internal cloud graph/BigQuery, Layer 3 external discovery only on verified gaps."
    },
    {
        "doc_id": "DOC-10-INVARIANT-ORACLE-COMPILER",
        "file": "doc_10_a36de81ae5f0.md",
        "title": "Formal Invariant Synthesis, PARALLAX Multi-Fork & 7-Factor Bounty Gate",
        "domains": ["invariant_compiler", "parallax_fork", "bounty_gate"],
        "core_focus": "Translating causal graph loops into formal Move Prover / Belobog invariant files; simulating across Cloud Fork-Farm; enforcing 7-factor payout filter."
    }
]

def run_synthesis_and_indexing():
    print(f"[*] Starting Multimodal 10-PDF Synthesis and Discovery Engine Indexing...")
    bq_client = bigquery.Client(project=PROJECT_ID, location=LOCATION)

    with open(OAUTH_PATH, "r", encoding="utf-8") as f:
        token = json.load(f)["access_token"]
    
    discovery_base_url = "https://discoveryengine.googleapis.com/v1/projects/303598591671/locations/global/collections/default_collection/dataStores/shadow-sui-knowledge-store/branches/0/documents"

    synthesis_results = []

    for d in DOC_MAPPING:
        print(f"\n[*] Processing {d['doc_id']}: {d['title']}...")
        fpath = os.path.join(TEXT_DIR, d["file"])
        if not os.path.exists(fpath):
            print(f"  [-] File not found: {fpath}")
            continue

        with open(fpath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()

        # Generate live BigQuery Vertex AI synthesis
        prompt_snippet = content[:3000].replace("'", "\\'")
        ai_query = f"""
        SELECT AI.GENERATE(
          CONCAT('Synthesize the core architecture, mathematical formulas, and cross-framework data flows of this document in 2 highly detailed technical sentences: ', '{prompt_snippet}'),
          connection_id => '{PROJECT_ID}.europe-west3.vertex_ai_conn'
        ).result AS doc_synthesis;
        """
        try:
            job = bq_client.query(ai_query)
            ai_synthesis = list(job.result())[0]["doc_synthesis"].strip()
            print(f"  [+] AI Synthesis: {ai_synthesis[:120]}...")
        except Exception as e:
            ai_synthesis = d["core_focus"]
            print(f"  [-] AI Query note: {e}")

        doc_entry = {
            "doc_id": d["doc_id"],
            "title": d["title"],
            "domains": d["domains"],
            "core_focus": d["core_focus"],
            "ai_synthesis": ai_synthesis,
            "char_count": len(content),
            "gcs_pdf_uri": f"gs://{PROJECT_ID}-asi-arch-artifacts/architecture_pdfs/doc_{DOC_MAPPING.index(d)+1:02d}.pdf"
        }
        synthesis_results.append(doc_entry)

        # Index into Discovery Engine
        doc_url = f"{discovery_base_url}?documentId={d['doc_id']}"
        doc_body = {
            "name": f"projects/303598591671/locations/global/collections/default_collection/dataStores/shadow-sui-knowledge-store/branches/0/documents/{d['doc_id']}",
            "id": d["doc_id"],
            "schemaId": "default_schema",
            "structData": {
                "title": d["title"],
                "kind": "ARCHITECTURAL_SPECIFICATION",
                "domains": d["domains"],
                "summary": ai_synthesis,
                "defensive_guidance": d["core_focus"]
            }
        }
        req = urllib.request.Request(
            doc_url,
            data=json.dumps(doc_body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "X-Goog-User-Project": PROJECT_ID
            }
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                print(f"  [+] Indexed {d['doc_id']} into Discovery Engine.")
        except urllib.error.HTTPError as e:
            if e.code == 409:
                # Patch existing document
                patch_url = f"{discovery_base_url}/{d['doc_id']}"
                patch_req = urllib.request.Request(
                    patch_url,
                    data=json.dumps(doc_body).encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "X-Goog-User-Project": PROJECT_ID
                    },
                    method="PATCH"
                )
                try:
                    with urllib.request.urlopen(patch_req, timeout=10) as p_resp:
                        print(f"  [+] Updated {d['doc_id']} in Discovery Engine.")
                except Exception:
                    pass
        except Exception as e:
            print(f"  [-] Discovery Engine error: {e}")

    # Save to JSON
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(synthesis_results, f, indent=2)
    print(f"\n[+] Saved complete 10-PDF synthesis to {OUTPUT_PATH}")

if __name__ == "__main__":
    run_synthesis_and_indexing()
