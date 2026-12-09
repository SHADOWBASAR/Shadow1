import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")

q = """
SELECT e.edge_id, e.src_node_id, p.function_name, p.entrypoint_type, e.dst_node_id, s.object_type, e.mutation_kind, e.access_mode
FROM `shadow-511912.shadow_asi_arch.edge_state_mutation` e
JOIN `shadow-511912.shadow_asi_arch.map1_program_nodes` p ON e.src_node_id = p.node_id
JOIN `shadow-511912.shadow_asi_arch.map2_state_object_nodes` s ON e.dst_node_id = s.node_id
LIMIT 20;
"""
for r in client.query(q).result():
    print(dict(r))
