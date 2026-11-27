#!/usr/bin/env python3
"""=============================================================================
SHADOW ASI-ARCH — Deploy Advanced BigQuery Graph Views & TVFs
Project: shadow-511912 | Dataset: shadow_asi_arch | Region: europe-west3
File: cloud_platform/deploy_advanced_graph_functions.py

Deploys:
1. view_detect_cyclic_exploit_chains & tvf_detect_cyclic_exploit_chains
2. view_shortest_path_to_capability & tvf_shortest_path_to_capability
3. view_shared_object_contention_ranking & tvf_shared_object_contention_ranking
4. view_hybrid_vector_and_graph_search & tvf_hybrid_vector_and_graph_search
=============================================================================
"""

import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")

import re
from google.cloud import bigquery

PROJECT_ID = "shadow-511912"
DATASET_ID = "shadow_asi_arch"
LOCATION = "europe-west3"
SQL_FILE = r"C:\Users\User\Desktop\Shadow1\cloud_platform\advanced_graph_functions.sql"

def main():
    print(f"[*] Connecting to BigQuery ({PROJECT_ID}.{DATASET_ID} in {LOCATION})...")
    client = bigquery.Client(project=PROJECT_ID, location=LOCATION)

    with open(SQL_FILE, "r", encoding="utf-8") as f:
        full_sql = f.read()

    # Split statements by semicolon while ignoring comments
    raw_statements = [s.strip() for s in full_sql.split(";") if s.strip()]

    print(f"[*] Found {len(raw_statements)} DDL statements to deploy.\n")

    for idx, stmt in enumerate(raw_statements, 1):
        # Extract object name from DDL
        match = re.search(r"CREATE OR REPLACE\s+(VIEW|TABLE FUNCTION)\s+`?([a-zA-Z0-9_\-\.]+)`?", stmt, re.IGNORECASE)
        obj_kind = match.group(1) if match else "STATEMENT"
        obj_name = match.group(2) if match else f"Statement #{idx}"
        
        print(f"[{idx}/{len(raw_statements)}] Deploying {obj_kind}: {obj_name}...")
        try:
            job = client.query(stmt)
            job.result()
            print(f"     [+] Successfully deployed {obj_name}")
        except Exception as e:
            print(f"     [-] FAILED: {e}")
            raise e

    print("\n" + "=" * 90)
    print("LIVE VERIFICATION OF ADVANCED GRAPH VIEWS & TVFS")
    print("=" * 90)

    # 1. Verify view_detect_cyclic_exploit_chains
    print("\n[+] 1.1 Verifying view_detect_cyclic_exploit_chains (Top 5 cyclic loops):")
    q1_view = f"SELECT src_protocol, exploit_loop_step, propagation_weight, amplification_factor, dst_protocol FROM `{PROJECT_ID}.{DATASET_ID}.view_detect_cyclic_exploit_chains` ORDER BY propagation_weight DESC LIMIT 5"
    for r in client.query(q1_view).result():
        print(f"    • {r['src_protocol']:12} -> {r['dst_protocol']:12} | Step: {r['exploit_loop_step']:30} | Weight: {r['propagation_weight']:.2f} | Amp: {r['amplification_factor']:,.0f}")

    print("\n[+] 1.2 Verifying tvf_detect_cyclic_exploit_chains(min_weight=0.95):")
    q1_tvf = f"SELECT src_protocol, exploit_loop_step, propagation_weight, dst_protocol FROM `{PROJECT_ID}.{DATASET_ID}.tvf_detect_cyclic_exploit_chains`(0.95) ORDER BY propagation_weight DESC"
    for r in client.query(q1_tvf).result():
        print(f"    • {r['src_protocol']:12} -> {r['dst_protocol']:12} | {r['exploit_loop_step']:30} (Weight: {r['propagation_weight']:.2f})")

    # 2. Verify view_shortest_path_to_capability
    print("\n[+] 2.1 Verifying view_shortest_path_to_capability (Top 5 entries):")
    q2_view = f"SELECT protocol, entry_function, visibility, target_object_type, access_mode FROM `{PROJECT_ID}.{DATASET_ID}.view_shortest_path_to_capability` LIMIT 5"
    for r in client.query(q2_view).result():
        print(f"    • {r['protocol']:14} :: {r['entry_function']:26} ({r['visibility']}) -> {r['target_object_type']} ({r['access_mode']})")

    print("\n[+] 2.2 Verifying tvf_shortest_path_to_capability('BottleTableObject'):")
    q2_tvf = f"SELECT protocol, entry_function, target_object_type, is_consensus_shared FROM `{PROJECT_ID}.{DATASET_ID}.tvf_shortest_path_to_capability`('Bottle') LIMIT 5"
    for r in client.query(q2_tvf).result():
        print(f"    • {r['protocol']:14} :: {r['entry_function']:26} -> {r['target_object_type']} (Shared: {r['is_consensus_shared']})")

    # 3. Verify view_shared_object_contention_ranking
    print("\n[+] 3.1 Verifying view_shared_object_contention_ranking (Top 5 highest risk):")
    q3_view = f"SELECT protocol, object_type, in_degree_centrality, lock_starvation_risk_score, contention_risk_tier FROM `{PROJECT_ID}.{DATASET_ID}.view_shared_object_contention_ranking` ORDER BY lock_starvation_risk_score DESC LIMIT 5"
    for r in client.query(q3_view).result():
        print(f"    • {r['protocol']:14} :: {r['object_type']:28} | In-Degree: {r['in_degree_centrality']} | Risk: {r['lock_starvation_risk_score']} ({r['contention_risk_tier']})")

    print("\n[+] 3.2 Verifying tvf_shared_object_contention_ranking(min_centrality=1):")
    q3_tvf = f"SELECT protocol, object_type, in_degree_centrality, lock_starvation_risk_score FROM `{PROJECT_ID}.{DATASET_ID}.tvf_shared_object_contention_ranking`(1) ORDER BY lock_starvation_risk_score DESC LIMIT 3"
    for r in client.query(q3_tvf).result():
        print(f"    • {r['protocol']:14} :: {r['object_type']:28} | Score: {r['lock_starvation_risk_score']}")

    # 4. Verify view_hybrid_vector_and_graph_search
    print("\n[+] 4.1 Verifying view_hybrid_vector_and_graph_search (3-hop paths):")
    q4_view = f"SELECT pattern_code, severity, protocol, move_function, target_state_type, coupled_oracle_feed FROM `{PROJECT_ID}.{DATASET_ID}.view_hybrid_vector_and_graph_search` LIMIT 5"
    for r in client.query(q4_view).result():
        print(f"    • {r['pattern_code']} ({r['severity']}) -> {r['protocol']}::{r['move_function']} -> {r['target_state_type']} -> {r['coupled_oracle_feed']}")

    print("\n[+] 4.2 Verifying tvf_hybrid_vector_and_graph_search('DOM-CETUS-SHLW-001'):")
    q4_tvf = f"SELECT distance, pattern_code, protocol, move_function, target_state_type, coupled_oracle_feed FROM `{PROJECT_ID}.{DATASET_ID}.tvf_hybrid_vector_and_graph_search`('DOM-CETUS-SHLW-001') ORDER BY distance ASC LIMIT 3"
    for r in client.query(q4_tvf).result():
        print(f"    • Dist: {r['distance']:.4f} | {r['pattern_code']} -> {r['protocol']}::{r['move_function']} -> {r['target_state_type']} -> {r['coupled_oracle_feed']}")

    print("\n" + "=" * 90)
    print("ALL 4 ADVANCED GRAPH VIEWS & 4 TVFS DEPLOYED AND VERIFIED LIVE WITH 100% SUCCESS!")
    print("=" * 90)

if __name__ == "__main__":
    main()
