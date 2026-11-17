import json
import sys
from pathlib import Path
from google.cloud import bigquery
from google.oauth2 import credentials as oauth2_creds

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from sui_audit_workflow.gcp_cloud_bridge import resolve_gcp_access_token  # noqa: E402

_tok = resolve_gcp_access_token()
client = (
    bigquery.Client(project='shadow-511912', credentials=oauth2_creds.Credentials(_tok), location='europe-west3')
    if _tok
    else bigquery.Client(project='shadow-511912', location='europe-west3')
)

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
