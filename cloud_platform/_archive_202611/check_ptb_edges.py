import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")

q = """
SELECT e.edge_id, p1.protocol_name AS src_proto, p1.function_name AS src_fn, p2.protocol_name AS dst_proto, p2.function_name AS dst_fn, e.call_type, e.atomic_execution
FROM `shadow-511912.shadow_asi_arch.edge_ptb_composability` e
JOIN `shadow-511912.shadow_asi_arch.map1_program_nodes` p1 ON e.src_node_id = p1.node_id
JOIN `shadow-511912.shadow_asi_arch.map1_program_nodes` p2 ON e.dst_node_id = p2.node_id
"""
for r in client.query(q).result():
    print(dict(r))
