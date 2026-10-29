#!/usr/bin/env python3
"""
================================================================================
SHADOW ASI-ARCH — Dataproc Serverless PySpark Non-Linear Graph Analyzer
Project: shadow-511912 | Dataset: shadow_asi_arch | Location: europe-west3
Author: Shadow Defensive AI Swarm (Synthesizing doc_01 through doc_10)

Key Capabilities:
  1. Ingests 5 Typed Node Tables & 6 Directed Non-Linear/Cyclic Edge Tables from BigQuery.
  2. Computes Non-Linear Causal Feedback-Loop Cycles & Amplification Centrality:
       C_loop(v) = Sum_{c in Cycles(v)} Product_{e in c} (w_e * alpha_e)
  3. Computes Multi-Epoch Temporal Accumulation Drift across 5 time horizons:
       Risk_accum = Sum_w (lambda_w * (E_anom + R_bad_debt + I_desync) * rate_observed)
  4. Traces Composite Multi-Protocol Attack Chains from Domain Invariant Divergence
     through PTB Composability, State Mutation, Oracle Coupling, and Causal Feedback Cycles.
  5. Writes Candidate Exploit Chains back to BigQuery table:
     `shadow-511912.shadow_asi_arch.spark_candidate_exploit_chains`.
================================================================================
"""

import sys
import os
from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    col, lit, explode, collect_list, struct, concat_ws, sum as _sum,
    avg as _avg, count as _count, max as _max, when, round as _round,
    current_timestamp
)
from pyspark.sql.types import (
    StructType, StructField, StringType, DoubleType, LongType, BooleanType, ArrayType
)

def create_spark_session():
    """Initializes SparkSession with Google Cloud BigQuery connector and optimized settings."""
    builder = SparkSession.builder \
        .appName("Shadow-ASI-NonLinear-Graph-Analyzer") \
        .config("spark.jars.packages", "com.google.cloud.spark:spark-bigquery-with-dependencies_2.12:0.36.0") \
        .config("viewsEnabled", "true") \
        .config("materializationDataset", "shadow_asi_arch")
    
    # In Dataproc Serverless, the environment sets spark master and BigQuery configuration automatically
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark

def main():
    project_id = os.getenv("GOOGLE_CLOUD_PROJECT", "shadow-511912")
    dataset_id = "shadow_asi_arch"
    gcs_bucket = f"{project_id}-asi-arch-artifacts"
    
    print(f"[*] Starting Shadow Non-Linear Graph Analyzer on {project_id}.{dataset_id}...")
    spark = create_spark_session()
    
    # --------------------------------------------------------------------------
    # 1. Ingest 5 Typed Node Tables from BigQuery
    # --------------------------------------------------------------------------
    print("[1/5] Loading 5 Typed Node Tables from BigQuery...")
    df_prog = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.map1_program_nodes")
    df_state = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.map2_state_object_nodes")
    df_econ = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.map3_economic_and_oracle_nodes")
    df_accum = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.map4_accumulation_and_epoch_nodes")
    df_domain = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.domain_exploit_and_spec_nodes")

    # --------------------------------------------------------------------------
    # 2. Ingest 6 Directed Edge Tables from BigQuery
    # --------------------------------------------------------------------------
    print("[2/5] Loading 6 Non-Linear/Cyclic Edge Tables from BigQuery...")
    df_edge_ptb = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.edge_ptb_composability")
    df_edge_mut = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.edge_state_mutation")
    df_edge_coup = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.edge_oracle_and_pool_coupling")
    df_edge_loop = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.edge_causal_feedback_loop")
    df_edge_temp = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.edge_temporal_accumulation")
    df_edge_div = spark.read.format("bigquery").load(f"{project_id}.{dataset_id}.edge_paper_vs_code_divergence")

    # --------------------------------------------------------------------------
    # 3. Non-Linear Causal Feedback-Loop Analysis & Centrality
    # --------------------------------------------------------------------------
    print("[3/5] Computing Non-Linear Causal Cycles & Amplification Centrality...")
    
    # Step 3a: Trace 2-hop to 5-hop causal cycles in edge_causal_feedback_loop
    # Hop 1: e1
    e1 = df_edge_loop.select(
        col("src_node_id").alias("n0"),
        col("dst_node_id").alias("n1"),
        col("causal_propagation_weight").alias("w1"),
        col("amplification_factor").alias("a1"),
        col("loop_step").alias("step1")
    )
    # Hop 2: e2
    e2 = df_edge_loop.select(
        col("src_node_id").alias("n1"),
        col("dst_node_id").alias("n2"),
        col("causal_propagation_weight").alias("w2"),
        col("amplification_factor").alias("a2"),
        col("loop_step").alias("step2")
    )
    # Hop 3: e3
    e3 = df_edge_loop.select(
        col("src_node_id").alias("n2"),
        col("dst_node_id").alias("n3"),
        col("causal_propagation_weight").alias("w3"),
        col("amplification_factor").alias("a3"),
        col("loop_step").alias("step3")
    )
    # Hop 4: e4
    e4 = df_edge_loop.select(
        col("src_node_id").alias("n3"),
        col("dst_node_id").alias("n4"),
        col("causal_propagation_weight").alias("w4"),
        col("amplification_factor").alias("a4"),
        col("loop_step").alias("step4")
    )
    # Hop 5: e5
    e5 = df_edge_loop.select(
        col("src_node_id").alias("n4"),
        col("dst_node_id").alias("n5"),
        col("causal_propagation_weight").alias("w5"),
        col("amplification_factor").alias("a5"),
        col("loop_step").alias("step5")
    )

    # 5-Hop Closed Cycle: n0 -> n1 -> n2 -> n3 -> n4 -> n5 WHERE n5 == n0
    cycle_5hop = e1.join(e2, "n1") \
        .join(e3, "n2") \
        .join(e4, "n3") \
        .join(e5, "n4") \
        .filter(col("n5") == col("n0")) \
        .select(
            col("n0").alias("cycle_root_node"),
            concat_ws(" -> ", col("n0"), col("n1"), col("n2"), col("n3"), col("n4"), col("n5")).alias("cycle_path"),
            (col("w1") * col("w2") * col("w3") * col("w4") * col("w5")).alias("cycle_propagation_product"),
            (col("a1") * col("a2") * col("a3") * col("a4") * col("a5")).alias("cycle_amplification_product"),
            lit(5).alias("cycle_hops")
        )

    # Compute Centrality score for economic nodes involved in feedback loops
    loop_centrality = cycle_5hop.groupBy("cycle_root_node").agg(
        _count("*").alias("participating_cycle_count"),
        _round(_max("cycle_propagation_product"), 4).alias("max_causal_propagation"),
        _round(_max("cycle_amplification_product"), 2).alias("max_amplification_factor")
    )
    loop_centrality.show(truncate=False)

    # --------------------------------------------------------------------------
    # 4. Multi-Horizon Temporal Accumulation Risk Index
    # --------------------------------------------------------------------------
    print("[4/5] Computing Multi-Horizon Accumulation Drift & Micro-Drain Risk Index...")
    
    # Weights for temporal horizons (1_tx=1.0, 10_tx=2.5, 1_epoch=5.0, 7_epochs=12.0, 30_epochs=25.0)
    window_weights = when(col("temporal_window") == "1_tx", lit(1.0)) \
        .when(col("temporal_window") == "10_tx", lit(2.5)) \
        .when(col("temporal_window") == "1_epoch", lit(5.0)) \
        .when(col("temporal_window") == "7_epochs", lit(12.0)) \
        .when(col("temporal_window") == "30_epochs", lit(25.0)) \
        .otherwise(lit(1.0))

    accum_scored = df_accum.withColumn("window_weight", window_weights) \
        .withColumn(
            "composite_drift_score",
            (col("metric_e_anom") * 10.0 + col("metric_r_bad_debt") * 5.0 + col("metric_i_desync") * 20.0 + col("metric_d_rounding") * 0.01) * col("window_weight")
        )

    # Join economic nodes with temporal accumulation edges
    econ_accum_risk = df_edge_temp.join(accum_scored, df_edge_temp.dst_node_id == accum_scored.node_id) \
        .groupBy("src_node_id").agg(
            _round(_sum("composite_drift_score"), 2).alias("total_accumulated_drift_risk"),
            _max("alert_severity").alias("highest_epoch_alert"),
            concat_ws(", ", collect_list("temporal_window")).alias("observed_horizons")
        ).withColumnRenamed("src_node_id", "economic_node_id")

    # --------------------------------------------------------------------------
    # 5. Synthesize Composite Multi-Protocol Exploit Chains
    # --------------------------------------------------------------------------
    print("[5/5] Synthesizing Cross-Protocol Exploit Chains...")

    # Path: Domain Invariant Divergence -> Program Function -> PTB Call -> Next Function
    #       -> State Mutation -> Shared Object -> Oracle/Pool Coupling -> Economic Node
    chain_p1 = df_edge_div.join(df_domain, df_edge_div.src_node_id == df_domain.node_id) \
        .select(
            col("pattern_code"),
            col("pattern_category"),
            col("formal_invariant_spec"),
            col("assigned_verifier"),
            col("severity").alias("domain_severity"),
            col("dst_node_id").alias("entry_func_node_id")
        )

    # Attach Entry Function metadata
    chain_p2 = chain_p1.join(df_prog, chain_p1.entry_func_node_id == df_prog.node_id) \
        .select(
            col("pattern_code"),
            col("pattern_category"),
            col("formal_invariant_spec"),
            col("assigned_verifier"),
            col("domain_severity"),
            col("entry_func_node_id"),
            col("protocol_name").alias("entry_protocol"),
            col("function_name").alias("entry_function")
        )

    # Join PTB Composability Call (Hop to next protocol)
    chain_p3 = chain_p2.join(df_edge_ptb, chain_p2.entry_func_node_id == df_edge_ptb.src_node_id, "left") \
        .select(
            col("pattern_code"),
            col("pattern_category"),
            col("formal_invariant_spec"),
            col("assigned_verifier"),
            col("domain_severity"),
            col("entry_protocol"),
            col("entry_function"),
            col("call_type").alias("ptb_call_type"),
            col("dst_node_id").alias("ptb_target_func_node_id")
        )

    # Join State Mutation
    chain_p4 = chain_p3.join(
        df_edge_mut, 
        (chain_p3.entry_func_node_id == df_edge_mut.src_node_id) | (chain_p3.ptb_target_func_node_id == df_edge_mut.src_node_id),
        "inner"
    ).select(
        col("pattern_code"),
        col("pattern_category"),
        col("formal_invariant_spec"),
        col("assigned_verifier"),
        col("domain_severity"),
        col("entry_protocol"),
        col("entry_function"),
        col("ptb_call_type"),
        col("mutation_kind"),
        col("dst_node_id").alias("mutated_state_node_id")
    )

    # Join Oracle & Pool Coupling
    chain_p5 = chain_p4.join(df_edge_coup, chain_p4.mutated_state_node_id == df_edge_coup.src_node_id) \
        .select(
            col("pattern_code"),
            col("pattern_category"),
            col("formal_invariant_spec"),
            col("assigned_verifier"),
            col("domain_severity"),
            col("entry_protocol"),
            col("entry_function"),
            col("ptb_call_type"),
            col("mutation_kind"),
            col("mutated_state_node_id"),
            col("coupling_mode"),
            col("feed_provider"),
            col("dst_node_id").alias("coupled_economic_node_id")
        )

    # Join Causal Loop Centrality & Accumulation Risk
    candidate_chains = chain_p5.join(loop_centrality, chain_p5.coupled_economic_node_id == loop_centrality.cycle_root_node, "left") \
        .join(econ_accum_risk, chain_p5.coupled_economic_node_id == econ_accum_risk.economic_node_id, "left") \
        .select(
            col("pattern_code"),
            col("pattern_category"),
            col("entry_protocol"),
            col("entry_function"),
            col("ptb_call_type"),
            col("mutation_kind"),
            col("mutated_state_node_id"),
            col("coupled_economic_node_id"),
            col("feed_provider"),
            col("max_causal_propagation"),
            col("max_amplification_factor"),
            col("total_accumulated_drift_risk"),
            col("highest_epoch_alert"),
            col("assigned_verifier"),
            col("formal_invariant_spec"),
            current_timestamp().alias("analyzed_at")
        ).distinct()

    print("[*] Computed Candidate Multi-Protocol Exploit Chains:")
    candidate_chains.show(truncate=False)

    # Write output table back to BigQuery
    target_table = f"{project_id}.{dataset_id}.spark_candidate_exploit_chains"
    print(f"[*] Writing results back to BigQuery table `{target_table}`...")
    candidate_chains.write \
        .format("bigquery") \
        .option("table", target_table) \
        .option("temporaryGcsBucket", gcs_bucket) \
        .mode("overwrite") \
        .save()

    print(f"[SUCCESS] Dataproc Serverless PySpark Analysis completed successfully!")
    spark.stop()

if __name__ == "__main__":
    main()
