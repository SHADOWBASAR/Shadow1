from google.cloud import bigquery

client = bigquery.Client(project='shadow-511912', location='europe-west3')

# Check connection id format
print("Listing connections in europe-west3:")
# In BigQuery, connection identifier in REMOTE WITH CONNECTION:
# REMOTE WITH CONNECTION `project.location.connection_name` or `location.connection_name`

test_queries = [
    # 1:
    """CREATE OR REPLACE MODEL `shadow-511912.shadow_asi_arch.gemini_enterprise_model`
REMOTE WITH CONNECTION `shadow-511912.europe-west3.vertex_ai_conn`
OPTIONS (ENDPOINT = 'gemini-2.5-pro')""",
    # 2:
    """CREATE OR REPLACE MODEL `shadow-511912`.`shadow_asi_arch`.`gemini_enterprise_model`
REMOTE WITH CONNECTION `shadow-511912`.`europe-west3`.`vertex_ai_conn`
OPTIONS (ENDPOINT = 'gemini-2.5-pro')""",
    # 3:
    """CREATE OR REPLACE MODEL `shadow-511912.shadow_asi_arch.gemini_enterprise_model`
REMOTE WITH CONNECTION `europe-west3.vertex_ai_conn`
OPTIONS (ENDPOINT = 'gemini-2.5-pro')""",
    # 4:
    """CREATE OR REPLACE MODEL `shadow-511912.shadow_asi_arch.gemini_enterprise_model`
REMOTE WITH CONNECTION DEFAULT
OPTIONS (ENDPOINT = 'gemini-2.5-pro')"""
]

for i, q in enumerate(test_queries):
    print(f"\n--- Trying variant {i+1} ---")
    try:
        job = client.query(q)
        job.result()
        print(f"Variant {i+1} SUCCESS!")
        break
    except Exception as e:
        print(f"Variant {i+1} failed: {e}")
