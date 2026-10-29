import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")

# Test 1: Can we create a VIEW wrapping GRAPH_TABLE?
view_ddl = """
CREATE OR REPLACE VIEW `shadow-511912.shadow_asi_arch.v_test_graph_table` AS
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.canonical_12node_context_graph`
  MATCH (p:ProtocolNode)-[:ProtocolModule]->(m:ModuleNode)-[:ModuleFunction]->(f:FunctionNode)
  COLUMNS (
    p.protocol_name AS protocol_name,
    m.module_name AS module_name,
    f.function_name AS function_name
  )
);
"""
try:
    client.query(view_ddl).result()
    print("[+] CREATE OR REPLACE VIEW with GRAPH_TABLE succeeded!")
    rows = list(client.query("SELECT * FROM `shadow-511912.shadow_asi_arch.v_test_graph_table` LIMIT 3").result())
    print("    Sample rows:", [dict(r) for r in rows])
    client.query("DROP VIEW `shadow-511912.shadow_asi_arch.v_test_graph_table`").result()
    print("[+] Cleaned up test view.")
except Exception as e:
    print("[-] View test failed:", e)

# Test 2: Can we create a TABLE FUNCTION wrapping GRAPH_TABLE?
tvf_ddl = """
CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_test_graph`(filter_proto STRING) AS
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.canonical_12node_context_graph`
  MATCH (p:ProtocolNode)-[:ProtocolModule]->(m:ModuleNode)-[:ModuleFunction]->(f:FunctionNode)
  WHERE p.protocol_name = filter_proto
  COLUMNS (
    p.protocol_name AS protocol_name,
    m.module_name AS module_name,
    f.function_name AS function_name
  )
);
"""
try:
    client.query(tvf_ddl).result()
    print("[+] CREATE OR REPLACE TABLE FUNCTION with GRAPH_TABLE succeeded!")
    rows = list(client.query("SELECT * FROM `shadow-511912.shadow_asi_arch.tvf_test_graph`('Cetus')").result())
    print("    Sample TVF rows:", [dict(r) for r in rows])
    client.query("DROP TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_test_graph`").result()
    print("[+] Cleaned up test TVF.")
except Exception as e:
    print("[-] TVF test failed:", e)
