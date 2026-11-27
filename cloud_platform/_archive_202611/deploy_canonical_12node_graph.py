#!/usr/bin/env python3
"""Execute bigquery_canonical_12node_context_graph.sql on shadow-511912.shadow_asi_arch."""

import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")

import re
from google.cloud import bigquery

PROJECT_ID = "shadow-511912"
DATASET_ID = "shadow_asi_arch"
LOCATION = "europe-west3"
SQL_FILE = r"C:\Users\User\Desktop\Shadow1\cloud_platform\bigquery_canonical_12node_context_graph.sql"

def main():
    print(f"[*] Connecting to BigQuery ({PROJECT_ID}.{DATASET_ID} in {LOCATION})...")
    client = bigquery.Client(project=PROJECT_ID, location=LOCATION)

    with open(SQL_FILE, "r", encoding="utf-8") as f:
        full_sql = f.read()

    # Split by semicolons while ignoring comments and empty chunks
    statements = [s.strip() for s in full_sql.split(";") if s.strip()]

    for idx, stmt in enumerate(statements, 1):
        # Extract a short summary of the statement
        first_line = stmt.strip().split("\n")[0]
        match = re.search(r"(CREATE OR REPLACE TABLE|INSERT INTO|CREATE OR REPLACE PROPERTY GRAPH)\s+`?([a-zA-Z0-9_\-\.]+)`?", stmt, re.IGNORECASE)
        action_desc = f"{match.group(1)} {match.group(2)}" if match else first_line[:60]
        print(f"[{idx}/{len(statements)}] Executing: {action_desc}...")
        try:
            job = client.query(stmt)
            job.result()
            print(f"     [+] OK")
        except Exception as e:
            print(f"     [-] ERROR: {e}")
            raise e

    print("\n[+] Testing ISO GQL GRAPH_TABLE query over canonical_12node_context_graph...")
    test_gql = f"""
    SELECT * FROM GRAPH_TABLE(
      `{PROJECT_ID}.{DATASET_ID}.canonical_12node_context_graph`
      MATCH (p:ProtocolNode)-[:ProtocolModule]->(m:ModuleNode)-[:ModuleFunction]->(f:FunctionNode)-[:FunctionFinding]->(find:FindingNode)-[:FindingCve]->(cve:CveNode)
      COLUMNS (
        p.protocol_name AS protocol,
        m.module_name AS module,
        f.function_name AS fn,
        find.title AS finding_title,
        find.severity AS severity,
        cve.cve_id AS cve,
        cve.exploit_loss_usd AS loss_usd
      )
    )
    ORDER BY loss_usd DESC;
    """
    rows = list(client.query(test_gql).result())
    print("\n" + "=" * 100)
    print("LIVE CANONICAL 12-NODE GRAPH TRAVERSAL RESULTS (ISO GQL MATCH):")
    print("=" * 100)
    for r in rows:
        print(f"[PATH] {r['protocol']}::{r['module']}::{r['fn']} -> {r['finding_title']} ({r['severity']}) -> {r['cve']} (Loss: ${r['loss_usd']:,.2f})")
    print("=" * 100)

    print("\n[+] Verification of canonical_prover_results table:")
    p_rows = list(client.query(f"SELECT result_id, protocol_name, function_name, invariant_name, property_holds, counterexample_found, solver_engine FROM `{PROJECT_ID}.{DATASET_ID}.canonical_prover_results`").result())
    for pr in p_rows:
        status = "PASSED" if pr['property_holds'] else f"FAILED (Counterexample Found: {pr['counterexample_found']})"
        print(f"  • {pr['result_id']}: {pr['protocol_name']}::{pr['function_name']} [{pr['invariant_name']}] -> {status} via {pr['solver_engine']}")

    print("\n[+] All 12 Canonical Entities, Prover Knowledge Table, and Property Graph Successfully Deployed!")

if __name__ == "__main__":
    main()
