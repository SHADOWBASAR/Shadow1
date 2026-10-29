import json
import time
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")

print("=== DEPLOYING NON-LINEAR 4-MAP PROPERTY GRAPH TABLES ===")

ddl_statements = [
    # 1. map1_program_nodes
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.map1_program_nodes` (
      node_id STRING NOT NULL,
      protocol_name STRING NOT NULL,
      package_id STRING NOT NULL,
      package_version STRING NOT NULL,
      module_name STRING NOT NULL,
      function_name STRING NOT NULL,
      entrypoint_type STRING NOT NULL,
      bytecode_sha256 STRING NOT NULL,
      channel STRING NOT NULL,
      is_ptb_composable BOOL NOT NULL
    )
    """,
    # 2. map2_state_object_nodes
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.map2_state_object_nodes` (
      node_id STRING NOT NULL,
      object_id STRING NOT NULL,
      protocol_name STRING NOT NULL,
      object_type STRING NOT NULL,
      type_tag STRING NOT NULL,
      version INT64 NOT NULL,
      is_consensus_shared BOOL NOT NULL,
      consensus_lock_contention_ms FLOAT64 NOT NULL,
      mutation_frequency INT64 NOT NULL,
      channel STRING NOT NULL
    )
    """,
    # 3. map3_economic_and_oracle_nodes
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.map3_economic_and_oracle_nodes` (
      node_id STRING NOT NULL,
      protocol_name STRING NOT NULL,
      economic_entity_type STRING NOT NULL,
      price_usd FLOAT64 NOT NULL,
      staleness_threshold_seconds INT64 NOT NULL,
      observed_lag_seconds INT64 NOT NULL,
      scaling_factor STRING NOT NULL,
      bad_debt_dust_threshold FLOAT64 NOT NULL,
      reserve_utilization_pct FLOAT64 NOT NULL,
      channel STRING NOT NULL
    )
    """,
    # 4. map4_accumulation_and_epoch_nodes
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.map4_accumulation_and_epoch_nodes` (
      node_id STRING NOT NULL,
      temporal_window STRING NOT NULL,
      epoch_window_id STRING NOT NULL,
      metric_e_anom FLOAT64 NOT NULL,
      metric_d_rounding INT64 NOT NULL,
      metric_r_bad_debt FLOAT64 NOT NULL,
      metric_i_desync FLOAT64 NOT NULL,
      metric_share_drift FLOAT64 NOT NULL,
      metric_reserve_delta FLOAT64 NOT NULL,
      metric_unique_transitions INT64 NOT NULL,
      metric_version_mix INT64 NOT NULL,
      metric_cross_path_count INT64 NOT NULL,
      metric_reproducibility FLOAT64 NOT NULL,
      alert_severity STRING NOT NULL
    )
    """,
    # 5. domain_exploit_and_spec_nodes
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes` (
      node_id STRING NOT NULL,
      pattern_code STRING NOT NULL,
      pattern_category STRING NOT NULL,
      formal_paper_claim STRING NOT NULL,
      actual_code_truth STRING NOT NULL,
      discrepancy_summary STRING NOT NULL,
      formal_invariant_spec STRING NOT NULL,
      assigned_verifier STRING NOT NULL,
      severity STRING NOT NULL,
      embedding ARRAY<FLOAT64>
    )
    """,
    # 6. edge_ptb_composability
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_ptb_composability` (
      edge_id STRING NOT NULL,
      src_node_id STRING NOT NULL,
      dst_node_id STRING NOT NULL,
      call_type STRING NOT NULL,
      atomic_execution BOOL NOT NULL,
      max_gas_budget INT64 NOT NULL
    )
    """,
    # 7. edge_state_mutation
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_state_mutation` (
      edge_id STRING NOT NULL,
      src_node_id STRING NOT NULL,
      dst_node_id STRING NOT NULL,
      mutation_kind STRING NOT NULL,
      access_mode STRING NOT NULL,
      consensus_lock_acquired BOOL NOT NULL
    )
    """,
    # 8. edge_oracle_and_pool_coupling
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_oracle_and_pool_coupling` (
      edge_id STRING NOT NULL,
      src_node_id STRING NOT NULL,
      dst_node_id STRING NOT NULL,
      coupling_mode STRING NOT NULL,
      feed_provider STRING NOT NULL,
      scaling_operation STRING NOT NULL
    )
    """,
    # 9. edge_causal_feedback_loop
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` (
      edge_id STRING NOT NULL,
      src_node_id STRING NOT NULL,
      dst_node_id STRING NOT NULL,
      loop_step STRING NOT NULL,
      causal_propagation_weight FLOAT64 NOT NULL,
      amplification_factor FLOAT64 NOT NULL,
      is_feedback_cycle BOOL NOT NULL
    )
    """,
    # 10. edge_temporal_accumulation
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_temporal_accumulation` (
      edge_id STRING NOT NULL,
      src_node_id STRING NOT NULL,
      dst_node_id STRING NOT NULL,
      drift_type STRING NOT NULL,
      temporal_window STRING NOT NULL,
      observed_rate_per_epoch FLOAT64 NOT NULL
    )
    """,
    # 11. edge_paper_vs_code_divergence
    """
    CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_paper_vs_code_divergence` (
      edge_id STRING NOT NULL,
      src_node_id STRING NOT NULL,
      dst_node_id STRING NOT NULL,
      divergence_kind STRING NOT NULL,
      evidence_source STRING NOT NULL,
      confidence_score FLOAT64 NOT NULL
    )
    """
]

job_config = bigquery.QueryJobConfig(labels={"datacloud": "antigravity"})

for i, stmt in enumerate(ddl_statements, 1):
    job = client.query(stmt, job_config=job_config)
    job.result()
    print(f"[{i}/11] Created table successfully.")

print("All 11 Node and Edge tables created successfully!")
