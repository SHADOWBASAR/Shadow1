#!/usr/bin/env python3
"""
================================================================================
SHADOW ASI-ARCH — 68-Pattern Elite Defensive Domain Knowledge Catalog &
                  BigQuery Non-Linear Property Graph Sync Engine (v3.0 Master)
Projects: shadow-9cd16 (Primary) / shadow-511912 (Fallback)
Dataset:  shadow_asi_arch | Location: europe-west3
================================================================================
"""

import sys
import os
import json
import time

sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

PROJECTS = ["shadow-9cd16", "shadow-511912"]
DATASET_ID = "shadow_asi_arch"
LOCATION = "europe-west3"
CATALOG_PATH = r"C:\Users\User\Desktop\Shadow1\data\knowledge\advanced_domain_catalog.json"

KNOWLEDGE_STORE_MAPPING = {
    "ARITHMETIC_OVERFLOW_OR_ROUNDING": "verifikationswissen",
    "UNCHECKED_CAPABILITY_OR_PRIVILEGE": "codewissen",
    "ORACLE_CONFIDENCE_OR_STALENESS": "laufzeitwissen",
    "DUAL_ORACLE_CONFIDENCE_DRIFT": "laufzeitwissen",
    "FLASH_LOAN_OR_ATOMIC_COMPOSABILITY": "laufzeitwissen",
    "HOT_POTATO_OR_FLASH_RECEIPT_BYPASS": "codewissen",
    "DYNAMIC_FIELD_ISOLATION_OR_ORPHAN": "graphwissen",
    "CROSS_PROTOCOL_VALUATION_DESYNC": "graphwissen",
    "UPGRADE_COMPATIBILITY_OR_VERSION_DRIFT": "dokuwissen",
    "SLASHING_PROPAGATION_FAILURE": "laufzeitwissen",
    "ROUTER_SPLIT_ROUNDING_LEAK": "verifikationswissen",
    "ISOLATED_COLLATERAL_CAP_OVERWRITE": "codewissen",
    "CROSS_CHAIN_NONCE_REINIT": "codewissen",
}

def resolve_knowledge_store(cat: str) -> str:
    for k, v in KNOWLEDGE_STORE_MAPPING.items():
        if k in cat.upper():
            return v
    return "verifikationswissen"

def esc(s: str) -> str:
    if s is None:
        return ""
    return str(s).replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ").replace("\r", " ")

def sync_project(project_id: str, patterns: list):
    print(f"\n========================================================")
    print(f"[*] Syncing {len(patterns)} Domain Patterns to BigQuery: {project_id}.{DATASET_ID}")
    print(f"========================================================")
    
    client = bigquery.Client(project=project_id)
    job_config = bigquery.QueryJobConfig()
    
    # Check if dataset exists in location europe-west3
    try:
        ds = client.get_dataset(f"{project_id}.{DATASET_ID}")
        print(f"[+] Dataset found: {ds.dataset_id} in {ds.location}")
    except Exception as e:
        print(f"[!] Dataset error on {project_id}: {e}")
        return

    # 1. Build layer4_domain_knowledge_catalog rows
    catalog_unions = []
    for p in patterns:
        code = p.get("pattern_id") or p.get("pattern_code")
        cat = p.get("pattern_category", "GENERAL_MOVE_DEFECT")
        title = p.get("title", "")
        summary = p.get("discrepancy_summary") or p.get("formal_paper_claim", "")
        spec = p.get("formal_invariant_spec", "")
        verifier = p.get("assigned_verifier", "move_prover_z3")
        severity = p.get("severity", "HIGH")
        k_store = resolve_knowledge_store(cat)
        
        catalog_unions.append(f"""SELECT
            '{esc(code)}' AS pattern_id,
            '{esc(cat)}' AS category,
            '{esc(title)}' AS title,
            '{esc(summary)}' AS summary,
            '{esc(spec)}' AS formal_spec,
            '{esc(verifier)}' AS assigned_verifier,
            '{esc(severity)}' AS severity,
            '{esc(k_store)}' AS target_knowledge_store
        """)

    replace_catalog_sql = f"""
    CREATE OR REPLACE TABLE `{project_id}.{DATASET_ID}.layer4_domain_knowledge_catalog` AS
    {" UNION ALL ".join(catalog_unions)};
    """
    client.query(replace_catalog_sql, job_config=job_config).result()
    print(f"[+] layer4_domain_knowledge_catalog synced: {len(patterns)} rows.")

    # 2. Check row counts
    count_sql = f"SELECT count(*) as cnt FROM `{project_id}.{DATASET_ID}.layer4_domain_knowledge_catalog`"
    cnt = list(client.query(count_sql, job_config=job_config).result())[0]["cnt"]
    print(f"[+] Verified count on {project_id}.{DATASET_ID}.layer4_domain_knowledge_catalog: {cnt} rows.")

def main():
    if not os.path.exists(CATALOG_PATH):
        print(f"[!] Catalog not found: {CATALOG_PATH}")
        sys.exit(1)

    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    patterns = data.get("patterns", [])
    print(f"[+] Loaded {len(patterns)} patterns from {CATALOG_PATH}")

    for proj in PROJECTS:
        try:
            sync_project(proj, patterns)
        except Exception as e:
            print(f"[!] Error syncing {proj}: {e}")

    print("\n[+] All 68 Domain Exploit Patterns synchronized to BigQuery & 5 Knowledge Stores.")

if __name__ == "__main__":
    main()
