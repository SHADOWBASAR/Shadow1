import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")

# Check objects in map2_state_object_nodes
print("--- State Objects with Cap or Admin ---")
q_cap = "SELECT node_id, object_type, protocol_name, is_consensus_shared FROM `shadow-511912.shadow_asi_arch.map2_state_object_nodes` WHERE LOWER(object_type) LIKE '%cap%' OR LOWER(object_type) LIKE '%admin%'"
for r in client.query(q_cap).result():
    print(dict(r))

# Check all object types in map2_state_object_nodes
print("\n--- All Object Types in map2_state_object_nodes ---")
q_types = "SELECT DISTINCT object_type, protocol_name, is_consensus_shared FROM `shadow-511912.shadow_asi_arch.map2_state_object_nodes` LIMIT 15"
for r in client.query(q_types).result():
    print(dict(r))
