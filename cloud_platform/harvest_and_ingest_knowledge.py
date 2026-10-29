#!/usr/bin/env python3
"""
================================================================================
SHADOW ASI-ARCH — Advanced Domain Knowledge Harvester & Ingestion Engine (v2)
Project: shadow-511912 | Dataset: shadow_asi_arch | Location: europe-west3
Author: Shadow Defensive AI Swarm (Synthesizing doc_01 through doc_10)

Key Highlights:
1. 26 Deeply Technical Patterns (Cetus $223M checked_shlw, Move CFG bypass, Hot Potato, etc.)
2. Updates C:\\Users\\User\\Desktop\\Shadow1\\data\\knowledge\\advanced_domain_catalog.json.
3. Indexes all 26 patterns into Discovery Engine (shadow-sui-knowledge-store).
4. Direct BigQuery ML embedding generation & property graph ingestion.
5. Live ISO GQL + Vertex AI discovery query printing cross-protocol synthesis.
================================================================================
"""

import os
import sys
import json
import urllib.request
import urllib.parse
import urllib.error
from google.cloud import bigquery

PROJECT_ID = "shadow-511912"
DATASET_ID = "shadow_asi_arch"
LOCATION = "europe-west3"
CATALOG_PATH = r"C:\Users\User\Desktop\Shadow1\data\knowledge\advanced_domain_catalog.json"
OAUTH_PATH = r"C:\Users\User\.gemini\oauth_creds.json"

# Load the 26 patterns from catalog
with open(CATALOG_PATH, "r", encoding="utf-8") as f:
    catalog_data = json.load(f)
PATTERNS = catalog_data["patterns"]

def index_into_discovery_engine():
    print(f"[*] Indexing {len(PATTERNS)} patterns into Discovery Engine (shadow-sui-knowledge-store)...")
    with open(OAUTH_PATH, "r", encoding="utf-8") as f:
        token = json.load(f)["access_token"]
    
    base_url = "https://discoveryengine.googleapis.com/v1/projects/303598591671/locations/global/collections/default_collection/dataStores/shadow-sui-knowledge-store/branches/0/documents"
    indexed_count = 0
    for p in PATTERNS:
        doc_id = p["pattern_code"]
        doc_url = f"{base_url}?documentId={doc_id}"
        doc_body = {
            "name": f"projects/303598591671/locations/global/collections/default_collection/dataStores/shadow-sui-knowledge-store/branches/0/documents/{doc_id}",
            "id": doc_id,
            "schemaId": "default_schema",
            "structData": {
                "title": p["title"],
                "kind": p["pattern_category"],
                "domains": p["protocols"],
                "summary": p["discrepancy_summary"],
                "defensive_guidance": p["discovery_guidance"]
            }
        }
        body_bytes = json.dumps(doc_body).encode("utf-8")
        req = urllib.request.Request(
            doc_url,
            data=body_bytes,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "X-Goog-User-Project": PROJECT_ID
            }
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                indexed_count += 1
        except urllib.error.HTTPError as e:
            if e.code == 409:
                indexed_count += 1
        except Exception:
            pass
    print(f"[+] Verified {indexed_count}/{len(PATTERNS)} documents in Discovery Engine.")

def populate_bigquery_tables():
    print("[*] Populating BigQuery Tables with atomic ML Embeddings...")
    client = bigquery.Client(project=PROJECT_ID, location=LOCATION)

    # 1. Populate domain_exploit_and_spec_nodes using CREATE OR REPLACE TABLE + ML.GENERATE_TEXT_EMBEDDING
    # Construct UNNEST SQL query with all 26 patterns
    union_queries = []
    for p in PATTERNS:
        def esc(s): return s.replace("'", "\\'")
        q = f"""SELECT 
          '{esc(p["pattern_code"])}' AS node_id,
          '{esc(p["pattern_code"])}' AS pattern_code,
          '{esc(p["pattern_category"])}' AS pattern_category,
          '{esc(p["formal_paper_claim"])}' AS formal_paper_claim,
          '{esc(p["actual_code_truth"])}' AS actual_code_truth,
          '{esc(p["discrepancy_summary"])}' AS discrepancy_summary,
          '{esc(p["formal_invariant_spec"])}' AS formal_invariant_spec,
          '{esc(p["assigned_verifier"])}' AS assigned_verifier,
          '{esc(p["severity"])}' AS severity,
          '{esc(p["pattern_code"] + ": " + p["pattern_category"] + " | " + p["discrepancy_summary"])}' AS content
        """
        union_queries.append(q)
    
    all_unions = "\nUNION ALL\n".join(union_queries)

    create_domain_sql = f"""
    CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.domain_exploit_and_spec_nodes` AS
    WITH raw_nodes AS (
      {all_unions}
    )
    SELECT 
      r.node_id,
      r.pattern_code,
      r.pattern_category,
      r.formal_paper_claim,
      r.actual_code_truth,
      r.discrepancy_summary,
      r.formal_invariant_spec,
      r.assigned_verifier,
      r.severity,
      e.text_embedding AS embedding
    FROM raw_nodes r
    JOIN ML.GENERATE_TEXT_EMBEDDING(
      MODEL `{PROJECT_ID}.{DATASET_ID}.text_embedding_model`,
      (SELECT node_id, content FROM raw_nodes)
    ) e ON r.node_id = e.node_id;
    """
    print("[*] Executing atomic embedding generation for domain nodes...")
    client.query(create_domain_sql).result()
    cnt = list(client.query(f"SELECT COUNT(*) as c FROM `{PROJECT_ID}.{DATASET_ID}.domain_exploit_and_spec_nodes`").result())[0]["c"]
    print(f"[+] Successfully populated domain_exploit_and_spec_nodes with {cnt} rows and 768-dim embeddings.")

    # 2. Re-create Property Graph
    print("[*] Recreating Property Graph shadow_nonlinear_4map_graph...")
    prop_graph_sql = f"""
    CREATE OR REPLACE PROPERTY GRAPH `{PROJECT_ID}.{DATASET_ID}.shadow_nonlinear_4map_graph`
      NODE TABLES (
        `{PROJECT_ID}.{DATASET_ID}.map1_program_nodes` AS ProgramNode
          KEY (node_id)
          LABEL ProgramNode PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.map2_state_object_nodes` AS StateNode
          KEY (node_id)
          LABEL StateNode PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.map3_economic_and_oracle_nodes` AS EconomicNode
          KEY (node_id)
          LABEL EconomicNode PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.map4_accumulation_and_epoch_nodes` AS AccumulationNode
          KEY (node_id)
          LABEL AccumulationNode PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.domain_exploit_and_spec_nodes` AS DomainSpecNode
          KEY (node_id)
          LABEL DomainSpecNode PROPERTIES ALL COLUMNS
      )
      EDGE TABLES (
        `{PROJECT_ID}.{DATASET_ID}.edge_ptb_composability` AS PtbEdge
          KEY (edge_id)
          SOURCE KEY (src_node_id) REFERENCES ProgramNode (node_id)
          DESTINATION KEY (dst_node_id) REFERENCES ProgramNode (node_id)
          LABEL PtbComposability PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.edge_state_mutation` AS StateMutationEdge
          KEY (edge_id)
          SOURCE KEY (src_node_id) REFERENCES ProgramNode (node_id)
          DESTINATION KEY (dst_node_id) REFERENCES StateNode (node_id)
          LABEL StateMutation PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.edge_oracle_and_pool_coupling` AS CouplingEdge
          KEY (edge_id)
          SOURCE KEY (src_node_id) REFERENCES StateNode (node_id)
          DESTINATION KEY (dst_node_id) REFERENCES EconomicNode (node_id)
          LABEL OraclePoolCoupling PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.edge_causal_feedback_loop` AS FeedbackLoopEdge
          KEY (edge_id)
          SOURCE KEY (src_node_id) REFERENCES EconomicNode (node_id)
          DESTINATION KEY (dst_node_id) REFERENCES EconomicNode (node_id)
          LABEL CausalFeedbackLoop PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.edge_temporal_accumulation` AS AccumulationEdge
          KEY (edge_id)
          SOURCE KEY (src_node_id) REFERENCES EconomicNode (node_id)
          DESTINATION KEY (dst_node_id) REFERENCES AccumulationNode (node_id)
          LABEL TemporalAccumulation PROPERTIES ALL COLUMNS,
        `{PROJECT_ID}.{DATASET_ID}.edge_paper_vs_code_divergence` AS DivergenceEdge
          KEY (edge_id)
          SOURCE KEY (src_node_id) REFERENCES DomainSpecNode (node_id)
          DESTINATION KEY (dst_node_id) REFERENCES ProgramNode (node_id)
          LABEL PaperVsCodeDivergence PROPERTIES ALL COLUMNS
      );
    """
    client.query(prop_graph_sql).result()
    print("[+] Property Graph successfully compiled!")

def run_live_discovery():
    print("\n[*] Executing Live ISO GQL + AI.GENERATE Cross-Protocol Attack Discovery Query...")
    client = bigquery.Client(project=PROJECT_ID, location=LOCATION)
    
    discovery_sql = f"""
    WITH cross_chains AS (
      SELECT * FROM GRAPH_TABLE(
        `{PROJECT_ID}.{DATASET_ID}.shadow_nonlinear_4map_graph`
        MATCH (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)
        COLUMNS (
          d.pattern_code AS pattern_code,
          d.pattern_category AS category,
          d.discrepancy_summary AS discrepancy,
          pr.protocol_name AS protocol,
          pr.function_name AS move_fn,
          st.object_type AS state_obj
        )
      )
    )
    SELECT 
      cc.pattern_code,
      cc.protocol,
      cc.move_fn,
      cc.state_obj,
      cc.category,
      AI.GENERATE(
        CONCAT(
          'Analyze this defensive Move security vulnerability in 1 technical sentence: [', 
          cc.pattern_code, '] in protocol ', cc.protocol, '::', cc.move_fn, ' on object ', cc.state_obj, 
          ' due to: ', cc.discrepancy
        ),
        connection_id => '{PROJECT_ID}.europe-west3.vertex_ai_conn'
      ).result AS ai_defensive_synthesis
    FROM cross_chains cc
    WHERE cc.pattern_code IN (
      'DOM-CETUS-SHLW-001',
      'DOM-MOVE-VERIF-CFG-002',
      'DOM-HOTPOTATO-SUBST-003',
      'DOM-ORACLE-CONF-WIDE-020',
      'DOM-DYNF-ISOLATION-004',
      'DOM-PYTH-EXP-MISMATCH-016',
      'DOM-BUCKET-BOTTLE-009',
      'DOM-DEEPBOOK-MATCHING-010'
    )
    LIMIT 8;
    """
    job = client.query(discovery_sql)
    results = list(job.result())
    
    print("=" * 100)
    print("LIVE BIGQUERY ISO GQL + VERTEX AI CROSS-PROTOCOL DISCOVERY RESULTS:")
    print("=" * 100)
    for r in results:
        print(f"\n[VULN PATTERN] {r['pattern_code']} | Category: {r['category']}")
        print(f"  Target:     {r['protocol']}::{r['move_fn']}() -> State: {r['state_obj']}")
        print(f"  AI Synthes: {r['ai_defensive_synthesis'].strip()}")
    print("\n" + "=" * 100)

if __name__ == "__main__":
    index_into_discovery_engine()
    populate_bigquery_tables()
    run_live_discovery()
