from google.cloud import bigquery
import json

client = bigquery.Client(project='shadow-511912')

queries = {
    "count_eval_space": "SELECT count(*) as cnt FROM `shadow-511912.shadow_asi_arch.function_defect_eval_space`",
    "count_bqai_discovery": "SELECT count(*) as cnt FROM `shadow-511912.shadow_asi_arch.autonomous_bqai_discovery_findings`",
    "count_verified_invariants": "SELECT count(*) as cnt FROM `shadow-511912.shadow_asi_arch.verified_invariants`"
}

results = {}
for name, q in queries.items():
    try:
        job = client.query(q)
        row = list(job.result())[0]
        results[name] = row['cnt']
        print(f"{name}: {row['cnt']}")
    except Exception as e:
        results[name] = str(e)
        print(f"{name} error: {e}")

# Check schema and samples from autonomous_bqai_discovery_findings
try:
    q_sample = "SELECT * FROM `shadow-511912.shadow_asi_arch.autonomous_bqai_discovery_findings` LIMIT 3"
    job = client.query(q_sample)
    rows = [dict(r) for r in job.result()]
    print("\nSample autonomous_bqai_discovery_findings:")
    for r in rows:
        print(json.dumps(r, default=str)[:200] + "...")
except Exception as e:
    print("Error fetching sample bqai findings:", e)

# Check schema and samples from verified_invariants
try:
    q_sample = "SELECT * FROM `shadow-511912.shadow_asi_arch.verified_invariants` LIMIT 3"
    job = client.query(q_sample)
    rows = [dict(r) for r in job.result()]
    print("\nSample verified_invariants:")
    for r in rows:
        print(json.dumps(r, default=str)[:200] + "...")
except Exception as e:
    print("Error fetching sample verified invariants:", e)
