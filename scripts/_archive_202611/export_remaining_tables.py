#!/usr/bin/env python3
import json
from decimal import Decimal
from datetime import datetime, date
from pathlib import Path
from google.cloud import bigquery

client = bigquery.Client(project="project-6edb9a2f-24f9-4dec-a8c", location="europe-west3")
out_dir = Path("data/cloud_results_backup/bigquery")

def clean_val(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    return v

# 1. canonical_asset_nodes
query = "SELECT * FROM `project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch.canonical_asset_nodes`"
rows = [ {k: clean_val(r[k]) for k in r.keys()} for r in client.query(query).result() ]
with open(out_dir / "shadow_asi_arch__canonical_asset_nodes.json", "w", encoding="utf-8") as f:
    json.dump(rows, f, indent=2, ensure_ascii=False)
print("Exported canonical_asset_nodes:", len(rows))

# 2. sui_audit_reports_lake
query = "SELECT * FROM `project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch.sui_audit_reports_lake`"
rows = [ {k: clean_val(r[k]) for k in r.keys()} for r in client.query(query).result() ]
with open(out_dir / "shadow_asi_arch__sui_audit_reports_lake.json", "w", encoding="utf-8") as f:
    json.dump(rows, f, indent=2, ensure_ascii=False)
print("Exported sui_audit_reports_lake:", len(rows))

# 3. function_defect_eval_space sample
query = "SELECT * FROM `project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch.function_defect_eval_space` LIMIT 5000"
rows = [ {k: clean_val(r[k]) for k in r.keys()} for r in client.query(query).result() ]
with open(out_dir / "shadow_asi_arch__function_defect_eval_space.json", "w", encoding="utf-8") as f:
    json.dump(rows, f, indent=2, ensure_ascii=False)
print("Exported function_defect_eval_space (top 5000):", len(rows))
