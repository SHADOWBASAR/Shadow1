CREATE TABLE IF NOT EXISTS `shadow-511912.shadow_asi_arch.swarm_system_registry` (
  registry_id STRING NOT NULL,
  version STRING NOT NULL,
  project_name STRING NOT NULL,
  manifest_sha256 STRING NOT NULL,
  layers_count INT64 NOT NULL,
  defect_classes_count INT64 NOT NULL,
  tier1_triplets_count INT64 NOT NULL,
  verification_frameworks_count INT64 NOT NULL,
  agent_roles_count INT64 NOT NULL,
  gcs_registry_uri STRING NOT NULL,
  gcs_bootstrap_guide_uri STRING NOT NULL,
  registry_json STRING NOT NULL,
  created_at TIMESTAMP NOT NULL,
  updated_at TIMESTAMP NOT NULL
)
OPTIONS(
  description = 'Universal Zero-Relearning Swarm Registry for Project SHADOW (Doc_01 to Doc_10 Synthesis)'
);
