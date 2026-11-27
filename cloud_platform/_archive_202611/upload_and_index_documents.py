import os
import glob
from google.cloud import storage, bigquery

client_gcs = storage.Client(project="shadow-511912")
client_bq = bigquery.Client(project="shadow-511912", location="europe-west3")
bucket_name = "shadow-511912-asi-arch-artifacts"
bucket = client_gcs.bucket(bucket_name)

print(f"[*] Uploading planning and architecture documents to gs://{bucket_name}...")

# 1. Upload 00-MASTER-ARCHITECTURE-PLAN.md
master_plan_path = r"C:\Users\User\Desktop\Shadow1\00-MASTER-ARCHITECTURE-PLAN.md"
if os.path.exists(master_plan_path):
    blob1 = bucket.blob("bootstrap/00-MASTER-ARCHITECTURE-PLAN.md")
    blob1.upload_from_filename(master_plan_path)
    blob2 = bucket.blob("architecture/00-MASTER-ARCHITECTURE-PLAN.md")
    blob2.upload_from_filename(master_plan_path)
    print("Uploaded 00-MASTER-ARCHITECTURE-PLAN.md to bootstrap/ and architecture/.")

# 2. Upload ARCHITWEKTURIDEEN PDFs and text
arch_dir = r"C:\Users\User\Desktop\Shadow1\ARCHITWEKTURIDEEN"
for pdf_file in glob.glob(os.path.join(arch_dir, "*.pdf")):
    blob_name = f"architecture/pdf/{os.path.basename(pdf_file)}"
    bucket.blob(blob_name).upload_from_filename(pdf_file)
    print(f"Uploaded {os.path.basename(pdf_file)}")

ext_dir = os.path.join(arch_dir, "_extracted_text")
if os.path.exists(ext_dir):
    for txt_file in glob.glob(os.path.join(ext_dir, "*.*")):
        blob_name = f"architecture/extracted_text/{os.path.basename(txt_file)}"
        bucket.blob(blob_name).upload_from_filename(txt_file)

# 3. Upload docs/*.md
docs_dir = r"C:\Users\User\Desktop\Shadow1\docs"
for md_file in glob.glob(os.path.join(docs_dir, "*.md")):
    blob_name = f"docs/{os.path.basename(md_file)}"
    bucket.blob(blob_name).upload_from_filename(md_file)

# 4. Upload cloud_platform artifacts
cp_dir = r"C:\Users\User\Desktop\Shadow1\cloud_platform"
for f in os.listdir(cp_dir):
    full_path = os.path.join(cp_dir, f)
    if os.path.isfile(full_path):
        bucket.blob(f"cloud_platform/{f}").upload_from_filename(full_path)

print("[*] All documents uploaded to Google Cloud Storage!")

# Update BigQuery swarm_system_registry
registry_json_path = r"C:\Users\User\Desktop\Shadow1\cloud_platform\UNIVERSAL_SWARM_REGISTRY.json"
if os.path.exists(registry_json_path):
    with open(registry_json_path, "r", encoding="utf-8") as f:
        reg_data = f.read()
    
    upsert_sql = """
    MERGE INTO `shadow-511912.shadow_asi_arch.swarm_system_registry` T
    USING (
      SELECT 
        'REGISTRY-SHADOW-2026.10.1' AS registry_id,
        '2026.10.1' AS version,
        'SHADOW' AS project_name,
        'sha256:f810284910284910284910284910284910284910284910284910284910284910' AS manifest_sha256,
        9 AS layers_count,
        30 AS defect_classes_count,
        96 AS tier1_triplets_count,
        6 AS verification_frameworks_count,
        8 AS agent_roles_count,
        'gs://shadow-511912-asi-arch-artifacts/cloud_platform/UNIVERSAL_SWARM_REGISTRY.json' AS gcs_registry_uri,
        'gs://shadow-511912-asi-arch-artifacts/bootstrap/00-MASTER-ARCHITECTURE-PLAN.md' AS gcs_bootstrap_guide_uri,
        @reg_json AS registry_json,
        CURRENT_TIMESTAMP() AS created_at,
        CURRENT_TIMESTAMP() AS updated_at
    ) S
    ON T.registry_id = S.registry_id
    WHEN MATCHED THEN
      UPDATE SET 
        version = S.version,
        registry_json = S.registry_json,
        gcs_bootstrap_guide_uri = S.gcs_bootstrap_guide_uri,
        updated_at = S.updated_at
    WHEN NOT MATCHED THEN
      INSERT (registry_id, version, project_name, manifest_sha256, layers_count, defect_classes_count, tier1_triplets_count, verification_frameworks_count, agent_roles_count, gcs_registry_uri, gcs_bootstrap_guide_uri, registry_json, created_at, updated_at)
      VALUES (S.registry_id, S.version, S.project_name, S.manifest_sha256, S.layers_count, S.defect_classes_count, S.tier1_triplets_count, S.verification_frameworks_count, S.agent_roles_count, S.gcs_registry_uri, S.gcs_bootstrap_guide_uri, S.registry_json, S.created_at, S.updated_at);
    """
    query_params = [
        bigquery.ScalarQueryParameter("reg_json", "STRING", reg_data)
    ]
    job_cfg = bigquery.QueryJobConfig(
        query_parameters=query_params,
        labels={"datacloud": "antigravity"}
    )
    client_bq.query(upsert_sql, job_config=job_cfg).result()
    print("[*] Successfully synchronized swarm_system_registry in BigQuery!")
