CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.spark_candidate_exploit_chains` AS
WITH 
cycle_edges AS (
  SELECT 
    e1.src_node_id AS n0,
    e2.src_node_id AS n1,
    e3.src_node_id AS n2,
    e4.src_node_id AS n3,
    e5.src_node_id AS n4,
    e5.dst_node_id AS n5,
    (e1.causal_propagation_weight * e2.causal_propagation_weight * e3.causal_propagation_weight * e4.causal_propagation_weight * e5.causal_propagation_weight) AS prop_prod,
    (e1.amplification_factor * e2.amplification_factor * e3.amplification_factor * e4.amplification_factor * e5.amplification_factor) AS amp_prod
  FROM `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` e1
  JOIN `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` e2 ON e1.dst_node_id = e2.src_node_id
  JOIN `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` e3 ON e2.dst_node_id = e3.src_node_id
  JOIN `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` e4 ON e3.dst_node_id = e4.src_node_id
  JOIN `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` e5 ON e4.dst_node_id = e5.src_node_id
  WHERE e5.dst_node_id = e1.src_node_id
),
loop_centrality AS (
  SELECT 
    n0 AS cycle_root_node,
    COUNT(*) AS cycle_count,
    ROUND(MAX(prop_prod), 4) AS max_causal_propagation,
    ROUND(MAX(amp_prod), 2) AS max_amplification_factor
  FROM cycle_edges
  GROUP BY n0
),
accum_scored AS (
  SELECT 
    node_id,
    temporal_window,
    alert_severity,
    CASE 
      WHEN temporal_window = '1_tx' THEN 1.0
      WHEN temporal_window = '10_tx' THEN 2.5
      WHEN temporal_window = '1_epoch' THEN 5.0
      WHEN temporal_window = '7_epochs' THEN 12.0
      WHEN temporal_window = '30_epochs' THEN 25.0
      ELSE 1.0
    END * (metric_e_anom * 10.0 + metric_r_bad_debt * 5.0 + metric_i_desync * 20.0 + metric_d_rounding * 0.01) AS composite_drift_score
  FROM `shadow-511912.shadow_asi_arch.map4_accumulation_and_epoch_nodes`
),
econ_accum_risk AS (
  SELECT 
    t.src_node_id AS economic_node_id,
    ROUND(SUM(a.composite_drift_score), 2) AS total_accumulated_drift_risk,
    MAX(a.alert_severity) AS highest_epoch_alert
  FROM `shadow-511912.shadow_asi_arch.edge_temporal_accumulation` t
  JOIN accum_scored a ON t.dst_node_id = a.node_id
  GROUP BY t.src_node_id
)
SELECT DISTINCT
  dom.pattern_code,
  dom.pattern_category,
  prog.protocol_name AS entry_protocol,
  prog.function_name AS entry_function,
  ptb.call_type AS ptb_call_type,
  mut.mutation_kind,
  mut.dst_node_id AS mutated_state_node_id,
  coup.dst_node_id AS coupled_economic_node_id,
  coup.feed_provider,
  COALESCE(lc.max_causal_propagation, 0.0) AS max_causal_propagation,
  COALESCE(lc.max_amplification_factor, 1.0) AS max_amplification_factor,
  COALESCE(ear.total_accumulated_drift_risk, 0.0) AS total_accumulated_drift_risk,
  COALESCE(ear.highest_epoch_alert, 'INFO') AS highest_epoch_alert,
  dom.assigned_verifier,
  dom.formal_invariant_spec,
  CURRENT_TIMESTAMP() AS analyzed_at
FROM `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes` dom
JOIN `shadow-511912.shadow_asi_arch.edge_paper_vs_code_divergence` div ON dom.node_id = div.src_node_id
JOIN `shadow-511912.shadow_asi_arch.map1_program_nodes` prog ON div.dst_node_id = prog.node_id
LEFT JOIN `shadow-511912.shadow_asi_arch.edge_ptb_composability` ptb ON prog.node_id = ptb.src_node_id
JOIN `shadow-511912.shadow_asi_arch.edge_state_mutation` mut ON (prog.node_id = mut.src_node_id OR ptb.dst_node_id = mut.src_node_id)
JOIN `shadow-511912.shadow_asi_arch.edge_oracle_and_pool_coupling` coup ON mut.dst_node_id = coup.src_node_id
LEFT JOIN loop_centrality lc ON coup.dst_node_id = lc.cycle_root_node
LEFT JOIN econ_accum_risk ear ON coup.dst_node_id = ear.economic_node_id;
