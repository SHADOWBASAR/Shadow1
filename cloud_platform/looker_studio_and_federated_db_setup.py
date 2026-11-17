"""
Google Cloud Free-Tier Database Federation (Spanner + AlloyDB + Cloud SQL + BigQuery)
& Looker Studio Dashboard Materialization for SHADOW-ASI-ARCH.
"""
import json
import os
import time
from pathlib import Path
from google.cloud import bigquery

os.environ["CLOUDSDK_METRICS_ENVIRONMENT"] = "datacloud.antigravity"

# Dynamically load from config/gcp-targets.json with defaults
WORKSPACE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = WORKSPACE_DIR / "config" / "gcp-targets.json"

PROJECT_ID = "shadow-511912"
DATASET_ID = "shadow_asi_arch"
LOCATION = "europe-west3"

if CONFIG_PATH.exists():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            PROJECT_ID = cfg.get("project_id", PROJECT_ID)
            LOCATION = cfg.get("region", LOCATION)
            DATASET_ID = cfg.get("datasets", {}).get("canonical_projection", DATASET_ID)
    except Exception:
        pass


def deploy_federation_and_looker_views():
    client = bigquery.Client(project=PROJECT_ID, location=LOCATION)
    job_config = bigquery.QueryJobConfig(labels={"datacloud": "antigravity"})

    # 1. Create federated Spanner-to-BigQuery state mirror & Looker Studio unified analytical view
    sql_looker_view = f"""
    CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.v_looker_studio_security_intelligence` AS
    SELECT
      c.doc_id AS finding_or_doc_id,
      c.framework_source,
      c.category AS vulnerability_category,
      c.severity,
      c.module_name,
      c.file_path,
      c.line_count,
      c.byte_size,
      c.ingested_at,
      'projects/{PROJECT_ID}/instances/shadow-spanner-free/databases/shadow_state_db' AS spanner_lock_db_uri,
      '0x0000000000000000000000000000000000000000000000000000000000000006' AS sui_clock_object_id,
      782699262 AS sui_clock_version
    FROM `{PROJECT_ID}.{DATASET_ID}.sui_move_full_security_corpus` c;
    """
    client.query(sql_looker_view, job_config=job_config).result()

    # 1b. Create UCB1 Multi-Armed Bandit Telemetry Table & View
    sql_ucb1_ddl = f"""
    CREATE TABLE IF NOT EXISTS `{PROJECT_ID}.{DATASET_ID}.ucb1_bandit_arm_bi_telemetry` (
      run_id STRING NOT NULL,
      source_revision STRING NOT NULL,
      mission_id STRING NOT NULL,
      d1_protocol STRING NOT NULL,
      d2_triplet STRING NOT NULL,
      arm_name STRING NOT NULL,
      discounted_pulls FLOAT64 NOT NULL,
      empirical_mean FLOAT64 NOT NULL,
      exploration_bonus FLOAT64 NOT NULL,
      cognee_penalty FLOAT64 NOT NULL,
      ucb_score FLOAT64 NOT NULL,
      measured_reward FLOAT64 NOT NULL,
      coverage_delta_bps INT64 NOT NULL,
      witness_status STRING NOT NULL,
      duration_ms INT64 NOT NULL,
      timestamp_utc STRING NOT NULL
    );

    CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.v_ucb1_bandit_arm_performance` AS
    SELECT
      arm_name,
      COUNT(*) AS total_pulls,
      ROUND(AVG(measured_reward), 4) AS avg_measured_reward,
      ROUND(AVG(ucb_score), 4) AS avg_ucb_score,
      ROUND(AVG(empirical_mean), 4) AS current_empirical_mean,
      ROUND(AVG(cognee_penalty), 4) AS avg_cognee_penalty,
      ROUND(AVG(coverage_delta_bps), 1) AS avg_coverage_delta_bps,
      ROUND(AVG(duration_ms), 1) AS avg_duration_ms,
      COUNTIF(witness_status = 'WITNESS_FOUND' OR witness_status = 'SAT') AS orthogonal_witness_count,
      MAX(timestamp_utc) AS last_active_utc
    FROM `{PROJECT_ID}.{DATASET_ID}.ucb1_bandit_arm_bi_telemetry`
    GROUP BY arm_name;
    """
    client.query(sql_ucb1_ddl, job_config=job_config).result()

    # 2. Record Spanner Free Trial + AlloyDB/CloudSQL Federation & Looker Studio config in kb3_laufzeitwissen
    federation_payload = {
        "spanner_free_trial": {
            "instance_uri": f"projects/{PROJECT_ID}/instances/shadow-spanner-free",
            "config": "regional-europe-west3",
            "edition": "ENTERPRISE",
            "instance_type": "FREE_INSTANCE",
            "processing_units": 100,
            "expire_time": "2027-01-20T21:37:07.974042Z",
            "database": "shadow_state_db",
            "ddl_table": "sui_live_object_locks (object_id STRING(66) NOT NULL, version INT64, locked_by_ptb STRING(64), lock_timestamp TIMESTAMP) PRIMARY KEY (object_id)",
            "seeded_rows": 2,
            "role_in_architecture": "High-throughput strongly-consistent Sui Shared Object Lock & PTB ordering state store (0 USD cost via 90-day Free Trial instance)."
        },
        "alloydb_and_cloudsql_trial_federation": {
            "alloydb_region": LOCATION,
            "active_clusters": 0,
            "active_cloudsql_instances": 0,
            "vpc_network": f"projects/{PROJECT_ID}/global/networks/default (and shadow-vpc Private Services Access)",
            "vpc_peering_requirements": {
                "api": "servicenetworking.googleapis.com (ENABLED)",
                "allocated_ip_range": "google-managed-services-shadow-vpc (/16 or /20 internal CIDR)",
                "peering_command": f"gcloud services vpc-peerings connect --service=servicenetworking.googleapis.com --ranges=google-managed-services-shadow-vpc --network=default --project={PROJECT_ID}"
            },
            "cost_guardrail": "AlloyDB and Cloud SQL instances are kept at 0 running instances until active pgvector transactional queue bursts, preventing idle compute charges outside free-trial quotas."
        },
        "looker_studio_connection": {
            "project_id": PROJECT_ID,
            "dataset_id": DATASET_ID,
            "location": LOCATION,
            "primary_analytical_view": f"{PROJECT_ID}.{DATASET_ID}.v_looker_studio_security_intelligence",
            "dashboards": [
                "1. Vulnerability Intelligence Lake (5,004 JSONL Corpus + Audit Findings by Severity & Prover Verdict)",
                "2. 4D Non-Linear Triplet Matrix (300x300 Tensor & 20D Hyperbolic Poincare Embeddings)",
                "3. Live Sui Mainnet Object Lock & Prover Telemetry (Federated Spanner + BigQuery)",
                "4. UCB1 Multi-Armed Bandit Tool Arm Performance (v_ucb1_bandit_arm_performance)"
            ]
        }
    }

    now_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rows = [
        {
            "memory_id": f"MEM-DB-FEDERATION-SPANNER-{int(time.time())}",
            "session_id": "SESSION-SPANNER-ALLOYDB-FEDERATION-20261022",
            "agent_name": "Database_Federation_Architect",
            "memory_tier": "HOT_SPANNER_AND_WARM_BQ_FEDERATION",
            "context_summary": (
                f"Provisioned Cloud Spanner Free Trial instance shadow-spanner-free (regional-europe-west3, 100 PU, FREE_INSTANCE) "
                f"with database shadow_state_db and table sui_live_object_locks (2 live Sui Mainnet object lock rows). "
                f"Verified MCP tools across Spanner, AlloyDB, and Cloud SQL, materialized Looker Studio views v_looker_studio_security_intelligence "
                f"and v_ucb1_bandit_arm_performance."
            ),
            "Memory_Payload": json.dumps(federation_payload),
            "importance_score": 1.0,
            "created_at": now_ts,
            "expires_at": "2027-01-20T21:37:07Z",
        }
    ]
    try:
        errors = client.insert_rows_json(f"{PROJECT_ID}.{DATASET_ID}.kb3_laufzeitwissen", rows)
        if errors:
            print(f"Warning: kb3_laufzeitwissen insert errors: {errors}")
    except Exception as ex:
        print(f"Notice: kb3_laufzeitwissen append skipped ({ex})")

    print(f"Looker Studio views and UCB1 telemetry deployed in {PROJECT_ID}.{DATASET_ID}.")


if __name__ == "__main__":
    deploy_federation_and_looker_views()
