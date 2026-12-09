import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")

q1 = "SELECT node_id, module_name FROM `shadow-511912.shadow_asi_arch.canonical_module_nodes` WHERE node_id LIKE 'MOD_CETUS%'"
print("MOD_CETUS in canonical_module_nodes:", list(client.query(q1).result()))

q2 = "SELECT node_id, function_name FROM `shadow-511912.shadow_asi_arch.canonical_function_nodes` WHERE node_id LIKE 'FN_CETUS%'"
print("FN_CETUS in canonical_function_nodes:", list(client.query(q2).result()))
