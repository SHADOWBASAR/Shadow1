#!/usr/bin/env python3
import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")
gql = """
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.canonical_12node_context_graph`
  MATCH (p:ProtocolNode)-[:ProtocolModule]->(m:ModuleNode)-[:ModuleFunction]->(f:FunctionNode)
  COLUMNS (
    p.protocol_name AS protocol,
    p.category AS category,
    m.module_name AS module,
    f.function_name AS fn
  )
)
ORDER BY protocol, module;
"""
rows = list(client.query(gql).result())
print(f"Total Traversed Protocol-Module-Function Paths: {len(rows)}")
print("=" * 80)
for r in rows:
    print(f"{r['protocol']:16} | {r['category']:24} | {r['module']:20} | {r['fn']}")
print("=" * 80)
