-- ============================================================================
-- Project SHADOW: Advanced Graph Functions & Multi-Stage Cross-Protocol Discovery
-- Target Dataset: `shadow-511912.shadow_asi_arch` (Region: europe-west3)
-- Integrates:
--   1. Group 1: `domain_group1_move_findings` (1,188 real-world Move findings)
--   2. Group 2: `property_spec_templates` (20 formal PropertySpec templates)
--   3. Group 3: `domain_group3_calibration_pairs` (16 vuln/patched ground-truth pairs)
--   4. Multi-Defect Catalog: `combinatorics_485_multi_defect_catalog` (485 combinations:
--      435 2-defect pairs + 40 3-defect causal triplets + 10 4/5-defect cross-protocol chains)
--   5. 4-Map Property Graph: `map1_program_nodes`, `map2_state_object_nodes`,
--      `map3_economic_and_oracle_nodes`, `map4_accumulation_and_epoch_nodes` + edge tables
--   6. UCB1 Bandit Arm BI Telemetry & Performance View
--   7. Advanced ISO GQL Views & TVFs (`GAP-M1`):
--      - `view_detect_cyclic_exploit_chains` / `tvf_detect_cyclic_exploit_chains`
--      - `view_shortest_path_to_capability` / `tvf_shortest_path_to_capability`
--      - `view_shared_object_contention_ranking` / `tvf_shared_object_contention_ranking`
--      - `view_hybrid_vector_and_graph_search` / `tvf_hybrid_vector_and_graph_search`
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. TABLE-VALUED FUNCTION: Multi-Hop Flash Loan -> Pool -> Oracle -> Liquidation
--    Traverses `map1_program_nodes` -[edge_ptb_composability]-> `map1_program_nodes`
--    -[edge_state_mutation]-> `map2_state_object_nodes`
--    -[edge_oracle_and_pool_coupling]-> `map3_economic_and_oracle_nodes`
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_multi_hop_flash_loan_paths`(
  entry_protocol_filter STRING,
  min_lag_seconds INT64
) AS (
  SELECT
    p1.protocol_name AS entry_protocol,
    p1.function_name AS flash_entrypoint,
    p2.protocol_name AS router_protocol,
    p2.function_name AS swap_entrypoint,
    econ.node_id AS coupled_oracle_or_pool,
    econ.economic_entity_type AS entity_type,
    econ.observed_lag_seconds AS observed_lag_seconds,
    econ.staleness_threshold_seconds AS staleness_threshold_seconds,
    econ.bad_debt_dust_threshold AS bad_debt_dust_threshold,
    e_orac.feed_provider AS feed_provider,
    e_orac.scaling_operation AS scaling_operation,
    ROUND(
      SAFE_DIVIDE(CAST(econ.observed_lag_seconds AS FLOAT64), NULLIF(CAST(econ.staleness_threshold_seconds AS FLOAT64), 0.0))
      * IF(econ.bad_debt_dust_threshold <= 0.0, 2.5, 1.0),
      3
    ) AS composite_exploitability_index,
    st.node_id AS mutated_state_node_id,
    st.object_id AS mutated_state_object_id
  FROM `shadow-511912.shadow_asi_arch.map1_program_nodes` p1
  JOIN `shadow-511912.shadow_asi_arch.edge_ptb_composability` e_ptb
    ON p1.node_id = e_ptb.src_node_id
  JOIN `shadow-511912.shadow_asi_arch.map1_program_nodes` p2
    ON e_ptb.dst_node_id = p2.node_id
  JOIN `shadow-511912.shadow_asi_arch.edge_state_mutation` e_mut
    ON p2.node_id = e_mut.src_node_id
  JOIN `shadow-511912.shadow_asi_arch.map2_state_object_nodes` st
    ON e_mut.dst_node_id = st.node_id
  JOIN `shadow-511912.shadow_asi_arch.edge_oracle_and_pool_coupling` e_orac
    ON st.node_id = e_orac.src_node_id
  JOIN `shadow-511912.shadow_asi_arch.map3_economic_and_oracle_nodes` econ
    ON e_orac.dst_node_id = econ.node_id
  WHERE (entry_protocol_filter = '*' OR p1.protocol_name = entry_protocol_filter)
    AND econ.observed_lag_seconds >= min_lag_seconds
);

-- ----------------------------------------------------------------------------
-- 2. MATERIALIZED TABLE: 485 Multi-Defect Combinations (`doc_03` & `doc_06`)
--    - 435 Pairs: C(30, 2) across the 30 Move Defect Classes (A1..F5)
--    - 40 Triplets: Top 40 3-Defect Causal Chains (Producer -> Propagator -> Monetizer)
--    - 10 Mega-Chains: 4-Bug / 5-Bug Cross-Protocol Chains (Cetus + NAVI + DeepBook + Pyth/Supra)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.combinatorics_485_multi_defect_catalog` AS
WITH pairs_435 AS (
  SELECT
    CONCAT('MD-PAIR-', LPAD(CAST(ROW_NUMBER() OVER (ORDER BY c1.class_id, c2.class_id) AS STRING), 3, '0')) AS multi_defect_id,
    '2_DEFECT_PAIR' AS combo_cardinality,
    CONCAT(c1.class_id, ' x ', c2.class_id) AS defect_signature,
    c1.class_id AS producer_class,
    c2.class_id AS propagator_class,
    c2.class_id AS monetizer_class,
    CAST(NULL AS STRING) AS amplifier_class,
    c1.primary_channel AS touch_channel,
    CASE
      WHEN c1.primary_channel = 'Betrag' THEN 'Cetus_CLMM + NAVI_Prime + DeepBook_v3 + Pyth'
      WHEN c1.primary_channel = 'Zeit' THEN 'NAVI_Prime + Suilend + Cetus_CLMM + Pyth/Supra'
      WHEN c1.primary_channel = 'Objekt' THEN 'Cetus_CLMM + DeepBook_v3 + Suilend + Pyth'
      WHEN c1.primary_channel = 'Berechtigung' THEN 'NAVI_Prime + Haedal_Volo + Scallop + Supra'
      WHEN c1.primary_channel = 'Position' THEN 'NAVI_Prime + Bucket_Protocol + Aftermath + Pyth'
      ELSE 'Sui_Bridge + DeepBook_v3 + Bluefin + Pyth/Supra'
    END AS cross_protocol_chain,
    'Pyth_Pull_v2 + Supra_DORA' AS oracle_feeds,
    ROUND(
      0.72 + (IF(c1.primary_channel = c2.primary_channel, 0.12, 0.06))
      + (IF(c1.causal_role = 'producer' AND c2.causal_role = 'monetizer', 0.08, 0.03)),
      4
    ) AS p_bounty_score,
    ROUND(
      1.35 + (IF(c1.primary_channel = c2.primary_channel, 0.25, 0.10))
      + (IF(c1.causal_role = 'producer' AND c2.causal_role = 'monetizer', 0.20, 0.05)),
      4
    ) AS ucb1_priority_score
  FROM `shadow-511912.shadow_asi_arch.move_defect_classes_30` c1
  JOIN `shadow-511912.shadow_asi_arch.move_defect_classes_30` c2
    ON c1.class_id < c2.class_id
),
triplets_40 AS (
  SELECT
    CONCAT('MD-TRIPLET-', LPAD(CAST(ROW_NUMBER() OVER (ORDER BY bounty_quality_score DESC, ucb1_bandit_score DESC, combo_id) AS STRING), 2, '0')) AS multi_defect_id,
    '3_DEFECT_TRIPLET' AS combo_cardinality,
    REPLACE(triplet_signature, ' ', '') AS defect_signature,
    class_1_producer AS producer_class,
    class_2_propagator AS propagator_class,
    class_3_monetizer AS monetizer_class,
    CAST(NULL AS STRING) AS amplifier_class,
    shared_channel AS touch_channel,
    CONCAT(target_protocols, ' + Pyth/Supra') AS cross_protocol_chain,
    'Pyth_Pull_v2 + Supra_DORA' AS oracle_feeds,
    bounty_quality_score AS p_bounty_score,
    ucb1_bandit_score AS ucb1_priority_score
  FROM `shadow-511912.shadow_asi_arch.combinatorics_multi_defect_matrix`
  QUALIFY ROW_NUMBER() OVER (ORDER BY bounty_quality_score DESC, ucb1_bandit_score DESC, combo_id) <= 40
),
megachains_10 AS (
  SELECT * FROM UNNEST([
    STRUCT(
      'MD-MEGA-01' AS multi_defect_id,
      '5_DEFECT_MEGACHAIN' AS combo_cardinality,
      'A1xD1xE1xF2xF1' AS defect_signature,
      'A1' AS producer_class,
      'D1' AS propagator_class,
      'F2' AS monetizer_class,
      'E1xF1' AS amplifier_class,
      'Betrag' AS touch_channel,
      'Cetus_CLMM + NAVI_Prime + DeepBook_v3 + Pyth/Supra' AS cross_protocol_chain,
      'Pyth_Pull_v2 + Supra_DORA' AS oracle_feeds,
      0.985 AS p_bounty_score,
      2.150 AS ucb1_priority_score
    ),
    STRUCT('MD-MEGA-02', '5_DEFECT_MEGACHAIN', 'E1xE2xB3xF2xF1', 'E1', 'E2', 'F2', 'B3xF1', 'Zeit', 'NAVI_Prime + Suilend + Cetus_CLMM + Pyth/Supra', 'Pyth_Pull_v2 + Supra_DORA', 0.972, 2.080),
    STRUCT('MD-MEGA-03', '5_DEFECT_MEGACHAIN', 'A1xB1xD3xF3xF1', 'A1', 'B1', 'F3', 'D3xF1', 'Betrag', 'Cetus_CLMM + DeepBook_v3 + Aftermath + Pyth', 'Pyth_Pull_v2', 0.968, 2.040),
    STRUCT('MD-MEGA-04', '4_DEFECT_MEGACHAIN', 'D2xD5xC3xF1', 'D5', 'D2', 'F1', 'C3', 'Objekt', 'NAVI_Prime + Haedal_Volo + Cetus_CLMM + Supra', 'Supra_DORA', 0.961, 1.990),
    STRUCT('MD-MEGA-05', '4_DEFECT_MEGACHAIN', 'A2xB4xE1xF2', 'A2', 'B4', 'F2', 'E1', 'Position', 'Suilend + Scallop + Bucket_Protocol + Pyth/Supra', 'Pyth_Pull_v2 + Supra_DORA', 0.955, 1.960),
    STRUCT('MD-MEGA-06', '4_DEFECT_MEGACHAIN', 'D1xD3xB5xF3', 'D1', 'D3', 'F3', 'B5', 'Objekt', 'DeepBook_v3 + Cetus_CLMM + NAVI_Prime + Pyth', 'Pyth_Pull_v2', 0.951, 1.940),
    STRUCT('MD-MEGA-07', '4_DEFECT_MEGACHAIN', 'A4xB2xE4xF1', 'A4', 'B2', 'F1', 'E4', 'Betrag', 'Nemo_Protocol + Cetus_CLMM + NAVI_Prime + Pyth/Supra', 'Pyth_Pull_v2 + Supra_DORA', 0.948, 1.920),
    STRUCT('MD-MEGA-08', '4_DEFECT_MEGACHAIN', 'C1xC4xD2xF4', 'C1', 'C4', 'F4', 'D2', 'Berechtigung', 'Typus + Scallop + Thala_Move + Supra', 'Supra_DORA', 0.944, 1.900),
    STRUCT('MD-MEGA-09', '4_DEFECT_MEGACHAIN', 'E3xD4xB3xF2', 'E3', 'D4', 'F2', 'B3', 'Zeit', 'Sui_Core + NAVI_Prime + Bluefin + Pyth/Supra', 'Pyth_Pull_v2 + Supra_DORA', 0.941, 1.880),
    STRUCT('MD-MEGA-10', '4_DEFECT_MEGACHAIN', 'F5xC3xD3xF4', 'F5', 'C3', 'F4', 'D3', 'Nachricht', 'Sui_Bridge + DeepBook_v3 + Cetus_CLMM + Pyth', 'Pyth_Pull_v2', 0.938, 1.860)
  ])
)
SELECT * FROM pairs_435
UNION ALL
SELECT * FROM triplets_40
UNION ALL
SELECT * FROM megachains_10;

-- ----------------------------------------------------------------------------
-- 3. MULTI-STAGE ANALYTICAL VIEW: 4-Stage Cross-Protocol Bug Discovery
--    Combines:
--      Stage 1: `domain_group1_move_findings` (1,188 real-world findings)
--      Stage 2: `property_spec_templates` (20 formal PropertySpec templates)
--      Stage 3: `domain_group3_calibration_pairs` (16 positive/negative ground-truth pairs)
--      Stage 4: `combinatorics_485_multi_defect_catalog` (485 multi-defect combinations)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `shadow-511912.shadow_asi_arch.view_cross_protocol_bug_discovery_4stage` AS
WITH stage1_group1_agg AS (
  SELECT
    move_defect_class,
    COUNT(*) AS supporting_group1_findings_count,
    COUNT(DISTINCT protocol_name) AS affected_protocols_count,
    STRING_AGG(DISTINCT protocol_name, ', ' ORDER BY protocol_name LIMIT 6) AS historical_protocols,
    ARRAY_AGG(finding_id ORDER BY finding_id LIMIT 1)[OFFSET(0)] AS representative_finding_id,
    ARRAY_AGG(pattern_code ORDER BY finding_id LIMIT 1)[OFFSET(0)] AS representative_pattern_code
  FROM `shadow-511912.shadow_asi_arch.domain_group1_move_findings`
  GROUP BY move_defect_class
),
stage2_group2_specs AS (
  SELECT
    move_defect_class,
    ARRAY_AGG(template_id ORDER BY template_id LIMIT 1)[OFFSET(0)] AS primary_template_id,
    ARRAY_AGG(property_id ORDER BY template_id LIMIT 1)[OFFSET(0)] AS primary_property_id,
    ARRAY_AGG(transition_scope ORDER BY template_id LIMIT 1)[OFFSET(0)] AS transition_scope,
    ARRAY_AGG(artifact1_movy_oracle ORDER BY template_id LIMIT 1)[OFFSET(0)] AS movy_oracle_spec,
    ARRAY_AGG(artifact2_sui_prover_ext_spec ORDER BY template_id LIMIT 1)[OFFSET(0)] AS sui_prover_spec,
    ARRAY_AGG(artifact3_move_regression_test ORDER BY template_id LIMIT 1)[OFFSET(0)] AS move_regression_test_spec,
    ARRAY_AGG(artifact4_parallax_replay_rpc ORDER BY template_id LIMIT 1)[OFFSET(0)] AS parallax_replay_spec
  FROM `shadow-511912.shadow_asi_arch.property_spec_templates`
  WHERE compiler_status = 'SUPPORTED'
  GROUP BY move_defect_class
),
stage3_group3_calib AS (
  SELECT
    t.move_defect_class,
    ARRAY_AGG(c.calibration_id ORDER BY c.historical_loss_usd DESC LIMIT 1)[OFFSET(0)] AS calibration_id,
    ARRAY_AGG(c.vuln_package_digest ORDER BY c.historical_loss_usd DESC LIMIT 1)[OFFSET(0)] AS vuln_package_digest,
    ARRAY_AGG(c.patched_package_digest ORDER BY c.historical_loss_usd DESC LIMIT 1)[OFFSET(0)] AS patched_package_digest,
    MAX(c.patched_false_positive_count) AS max_patched_fp_count,
    ARRAY_AGG(c.verification_backends ORDER BY c.historical_loss_usd DESC LIMIT 1)[OFFSET(0)] AS calibrated_backends
  FROM `shadow-511912.shadow_asi_arch.domain_group3_calibration_pairs` c
  JOIN `shadow-511912.shadow_asi_arch.property_spec_templates` t
    ON c.template_id = t.template_id
  GROUP BY t.move_defect_class
)
SELECT
  CONCAT('MISSION-4D-', md.multi_defect_id) AS mission_id,
  md.multi_defect_id,
  md.combo_cardinality,
  md.defect_signature,
  md.producer_class,
  md.propagator_class,
  md.monetizer_class,
  COALESCE(md.amplifier_class, 'NONE') AS amplifier_class,
  md.touch_channel,
  md.cross_protocol_chain,
  md.oracle_feeds,
  COALESCE(s1_prod.supporting_group1_findings_count, 0)
    + COALESCE(s1_prop.supporting_group1_findings_count, 0)
    + COALESCE(s1_mon.supporting_group1_findings_count, 0) AS total_supporting_group1_findings,
  COALESCE(s2_prod.primary_template_id, s2_mon.primary_template_id, 'ARITH-03') AS primary_template_id,
  COALESCE(s2_prod.primary_property_id, s2_mon.primary_property_id, 'PROP-ARITH-03-70b711f0') AS primary_property_id,
  COALESCE(s2_prod.transition_scope, 'PTB_BUNDLE') AS transition_scope,
  COALESCE(s3_prod.calibration_id, s3_mon.calibration_id, 'CALIB-01') AS calibration_anchor_id,
  COALESCE(s3_prod.vuln_package_digest, s3_mon.vuln_package_digest, '0x1eabed72c53feb38_vuln_v1') AS old_package_version,
  COALESCE(s3_prod.patched_package_digest, s3_mon.patched_package_digest, '0x1eabed72c53feb38_patched_v2') AS new_package_version,
  COALESCE(s3_prod.max_patched_fp_count, 0) AS patched_fp_count,
  COALESCE(s3_prod.calibrated_backends, 'Movy_Sovereign_Core + Z3_BV256 + Parallax_Fork') AS assigned_frameworks,
  COALESCE(s2_prod.movy_oracle_spec, 'shadow_oracles::assert_composite_solvency()') AS movy_oracle_spec,
  COALESCE(s2_prod.sui_prover_spec, '#[ext(spec(prove))] fun verify_cross_protocol_invariant()') AS sui_prover_spec,
  CONCAT('cvlm::manifest::rule!("', md.defect_signature, '", ', md.cross_protocol_chain, ')') AS certora_cvlm_rule,
  CONCAT('ityfuzz_sui::concolic_hook!("', md.defect_signature, '", channel="', md.touch_channel, '")') AS ityfuzz_hook_spec,
  md.p_bounty_score,
  md.ucb1_priority_score
FROM `shadow-511912.shadow_asi_arch.combinatorics_485_multi_defect_catalog` md
LEFT JOIN stage1_group1_agg s1_prod ON md.producer_class = s1_prod.move_defect_class
LEFT JOIN stage1_group1_agg s1_prop ON md.propagator_class = s1_prop.move_defect_class
LEFT JOIN stage1_group1_agg s1_mon  ON md.monetizer_class = s1_mon.move_defect_class
LEFT JOIN stage2_group2_specs s2_prod ON md.producer_class = s2_prod.move_defect_class
LEFT JOIN stage2_group2_specs s2_mon  ON md.monetizer_class = s2_mon.move_defect_class
LEFT JOIN stage3_group3_calib s3_prod ON md.producer_class = s3_prod.move_defect_class
LEFT JOIN stage3_group3_calib s3_mon  ON md.monetizer_class = s3_mon.move_defect_class;

-- ----------------------------------------------------------------------------
-- 4. TABLE-VALUED FUNCTION: Derive Prioritized Cross-Protocol 4D Missions
--    Directly callable by `rust_controller` & ADK Swarm
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_derive_cross_protocol_4d_missions`(
  min_bounty_score FLOAT64,
  max_missions INT64
) AS (
  SELECT
    mission_id,
    multi_defect_id,
    combo_cardinality,
    defect_signature,
    producer_class,
    propagator_class,
    monetizer_class,
    amplifier_class,
    touch_channel,
    cross_protocol_chain,
    oracle_feeds,
    total_supporting_group1_findings,
    primary_template_id,
    primary_property_id,
    transition_scope,
    calibration_anchor_id,
    old_package_version,
    new_package_version,
    patched_fp_count,
    assigned_frameworks,
    movy_oracle_spec,
    sui_prover_spec,
    certora_cvlm_rule,
    ityfuzz_hook_spec,
    p_bounty_score,
    ucb1_priority_score
  FROM `shadow-511912.shadow_asi_arch.view_cross_protocol_bug_discovery_4stage`
  WHERE p_bounty_score >= min_bounty_score
    AND patched_fp_count = 0
  QUALIFY ROW_NUMBER() OVER (
    ORDER BY p_bounty_score DESC, ucb1_priority_score DESC, total_supporting_group1_findings DESC
  ) <= max_missions
);

-- ----------------------------------------------------------------------------
-- 5. UCB1 BANDIT ARM BI TELEMETRY & PERFORMANCE VIEW
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `shadow-511912.shadow_asi_arch.ucb1_bandit_arm_bi_telemetry` (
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

CREATE OR REPLACE VIEW `shadow-511912.shadow_asi_arch.v_ucb1_bandit_arm_performance` AS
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
FROM `shadow-511912.shadow_asi_arch.ucb1_bandit_arm_bi_telemetry`
GROUP BY arm_name;

-- ----------------------------------------------------------------------------
-- 6. CYCLIC EXPLOIT CHAINS & MULTI-HOP ECONOMIC LOOPS (`GAP-M1`)
--    Traverses `shadow_nonlinear_4map_graph` over closed `CausalFeedbackLoop`
--    edges (`is_feedback_cycle = TRUE`).
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `shadow-511912.shadow_asi_arch.view_detect_cyclic_exploit_chains` AS
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  MATCH (src:EconomicNode)-[e:CausalFeedbackLoop]->(dst:EconomicNode)
  WHERE e.is_feedback_cycle = TRUE
  COLUMNS (
    src.node_id AS source_economic_node,
    src.protocol_name AS src_protocol,
    src.economic_entity_type AS src_entity_type,
    e.edge_id AS loop_edge_id,
    e.loop_step AS exploit_loop_step,
    e.causal_propagation_weight AS propagation_weight,
    e.amplification_factor AS amplification_factor,
    dst.node_id AS target_economic_node,
    dst.protocol_name AS dst_protocol,
    dst.economic_entity_type AS dst_entity_type
  )
);

CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_detect_cyclic_exploit_chains`(
  min_weight FLOAT64
) AS (
  SELECT * FROM GRAPH_TABLE(
    `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
    MATCH (src:EconomicNode)-[e:CausalFeedbackLoop]->(dst:EconomicNode)
    WHERE e.is_feedback_cycle = TRUE
      AND e.causal_propagation_weight >= min_weight
    COLUMNS (
      src.node_id AS source_economic_node,
      src.protocol_name AS src_protocol,
      src.economic_entity_type AS src_entity_type,
      e.edge_id AS loop_edge_id,
      e.loop_step AS exploit_loop_step,
      e.causal_propagation_weight AS propagation_weight,
      e.amplification_factor AS amplification_factor,
      dst.node_id AS target_economic_node,
      dst.protocol_name AS dst_protocol,
      dst.economic_entity_type AS dst_entity_type
    )
  )
);

-- ----------------------------------------------------------------------------
-- 7. SHORTEST PATH & REACHABILITY TO PRIVILEGED CAPABILITY OBJECTS
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `shadow-511912.shadow_asi_arch.view_shortest_path_to_capability` AS
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  MATCH (pr:ProgramNode)-[m:StateMutation]->(st:StateNode)
  WHERE pr.entrypoint_type IN ('public_entry', 'entry')
  COLUMNS (
    pr.protocol_name AS protocol,
    pr.module_name AS module,
    pr.function_name AS entry_function,
    pr.entrypoint_type AS visibility,
    pr.is_ptb_composable AS is_ptb_composable,
    m.edge_id AS mutation_edge_id,
    m.mutation_kind AS mutation_kind,
    m.access_mode AS access_mode,
    m.consensus_lock_acquired AS consensus_lock_acquired,
    st.node_id AS target_state_node,
    st.object_type AS target_object_type,
    st.is_consensus_shared AS is_consensus_shared,
    st.consensus_lock_contention_ms AS lock_contention_ms
  )
);

CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_shortest_path_to_capability`(
  target_type_pattern STRING
) AS (
  SELECT * FROM GRAPH_TABLE(
    `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
    MATCH (pr:ProgramNode)-[m:StateMutation]->(st:StateNode)
    WHERE pr.entrypoint_type IN ('public_entry', 'entry')
      AND LOWER(st.object_type) LIKE CONCAT('%', LOWER(target_type_pattern), '%')
    COLUMNS (
      pr.protocol_name AS protocol,
      pr.module_name AS module,
      pr.function_name AS entry_function,
      pr.entrypoint_type AS visibility,
      pr.is_ptb_composable AS is_ptb_composable,
      m.edge_id AS mutation_edge_id,
      m.mutation_kind AS mutation_kind,
      m.access_mode AS access_mode,
      m.consensus_lock_acquired AS consensus_lock_acquired,
      st.node_id AS target_state_node,
      st.object_type AS target_object_type,
      st.is_consensus_shared AS is_consensus_shared,
      st.consensus_lock_contention_ms AS lock_contention_ms
    )
  )
);

-- ----------------------------------------------------------------------------
-- 8. SHARED OBJECT CONTENTION RANKING (IN-DEGREE CENTRALITY & LOCK STARVATION)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `shadow-511912.shadow_asi_arch.view_shared_object_contention_ranking` AS
WITH object_mutations AS (
  SELECT * FROM GRAPH_TABLE(
    `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
    MATCH (pr:ProgramNode)-[m:StateMutation]->(st:StateNode)
    WHERE st.is_consensus_shared = TRUE
    COLUMNS (
      st.node_id AS state_node_id,
      st.protocol_name AS protocol,
      st.object_type AS object_type,
      st.consensus_lock_contention_ms AS lock_contention_ms,
      st.mutation_frequency AS mutation_frequency,
      pr.function_name AS mutating_function
    )
  )
)
SELECT
  state_node_id,
  protocol,
  object_type,
  COUNT(DISTINCT mutating_function) AS in_degree_centrality,
  lock_contention_ms,
  mutation_frequency,
  ROUND(COUNT(DISTINCT mutating_function) * lock_contention_ms * (mutation_frequency / 100.0), 2) AS lock_starvation_risk_score,
  CASE
    WHEN COUNT(DISTINCT mutating_function) * lock_contention_ms * (mutation_frequency / 100.0) >= 1000.0 THEN 'CRITICAL_STARVATION_RISK'
    WHEN COUNT(DISTINCT mutating_function) * lock_contention_ms * (mutation_frequency / 100.0) >= 100.0 THEN 'HIGH_CONTENTION_RISK'
    ELSE 'MODERATE_CONTENTION'
  END AS contention_risk_tier
FROM object_mutations
GROUP BY state_node_id, protocol, object_type, lock_contention_ms, mutation_frequency;

CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_shared_object_contention_ranking`(
  min_centrality INT64
) AS (
  WITH object_mutations AS (
    SELECT * FROM GRAPH_TABLE(
      `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
      MATCH (pr:ProgramNode)-[m:StateMutation]->(st:StateNode)
      WHERE st.is_consensus_shared = TRUE
      COLUMNS (
        st.node_id AS state_node_id,
        st.protocol_name AS protocol,
        st.object_type AS object_type,
        st.consensus_lock_contention_ms AS lock_contention_ms,
        st.mutation_frequency AS mutation_frequency,
        pr.function_name AS mutating_function
      )
    )
  )
  SELECT
    state_node_id,
    protocol,
    object_type,
    COUNT(DISTINCT mutating_function) AS in_degree_centrality,
    lock_contention_ms,
    mutation_frequency,
    ROUND(COUNT(DISTINCT mutating_function) * lock_contention_ms * (mutation_frequency / 100.0), 2) AS lock_starvation_risk_score,
    CASE
      WHEN COUNT(DISTINCT mutating_function) * lock_contention_ms * (mutation_frequency / 100.0) >= 1000.0 THEN 'CRITICAL_STARVATION_RISK'
      WHEN COUNT(DISTINCT mutating_function) * lock_contention_ms * (mutation_frequency / 100.0) >= 100.0 THEN 'HIGH_CONTENTION_RISK'
      ELSE 'MODERATE_CONTENTION'
    END AS contention_risk_tier
  FROM object_mutations
  GROUP BY state_node_id, protocol, object_type, lock_contention_ms, mutation_frequency
  HAVING COUNT(DISTINCT mutating_function) >= min_centrality
);

-- ----------------------------------------------------------------------------
-- 9. HYBRID VECTOR SEARCH + 3-HOP GRAPH TRAVERSAL (`GAP-M1`)
--    Combines BigQuery `VECTOR_SEARCH` (`COSINE` over `domain_exploit_and_spec_nodes`)
--    with 3-hop ISO GQL traversal across `shadow_nonlinear_4map_graph`:
--    DomainSpecNode -> ProgramNode -> StateNode -> EconomicNode.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `shadow-511912.shadow_asi_arch.view_hybrid_vector_and_graph_search` AS
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  MATCH (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)-[:OraclePoolCoupling]->(ec:EconomicNode)
  COLUMNS (
    d.node_id AS spec_node_id,
    d.pattern_code AS pattern_code,
    d.pattern_category AS pattern_category,
    d.severity AS severity,
    d.discrepancy_summary AS discrepancy_summary,
    pr.node_id AS program_node_id,
    pr.protocol_name AS protocol,
    pr.function_name AS move_function,
    pr.entrypoint_type AS entrypoint_type,
    st.node_id AS state_node_id,
    st.object_type AS target_state_type,
    st.is_consensus_shared AS is_consensus_shared,
    ec.node_id AS coupled_oracle_feed,
    ec.economic_entity_type AS economic_entity_type,
    ec.price_usd AS reference_price_usd
  )
);

CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_hybrid_vector_and_graph_search`(
  seed_pattern STRING
) AS (
  WITH candidates AS (
    SELECT base.node_id AS candidate_node_id, distance
    FROM VECTOR_SEARCH(
      TABLE `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes`,
      'embedding',
      query_value => (
        SELECT embedding
        FROM `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes`
        WHERE pattern_code = seed_pattern
        LIMIT 1
      ),
      top_k => 10,
      distance_type => 'COSINE'
    )
  ),
  graph_traversal AS (
    SELECT * FROM GRAPH_TABLE(
      `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
      MATCH (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)-[:OraclePoolCoupling]->(ec:EconomicNode)
      COLUMNS (
        d.node_id AS spec_node_id,
        d.pattern_code AS pattern_code,
        d.pattern_category AS pattern_category,
        d.severity AS severity,
        d.discrepancy_summary AS discrepancy_summary,
        pr.protocol_name AS protocol,
        pr.function_name AS move_function,
        st.object_type AS target_state_type,
        st.is_consensus_shared AS is_consensus_shared,
        ec.node_id AS coupled_oracle_feed,
        ec.economic_entity_type AS economic_entity_type
      )
    )
  )
  SELECT
    c.candidate_node_id,
    c.distance,
    gt.pattern_code,
    gt.pattern_category,
    gt.severity,
    gt.protocol,
    gt.move_function,
    gt.target_state_type,
    gt.is_consensus_shared,
    gt.coupled_oracle_feed,
    gt.economic_entity_type
  FROM candidates c
  JOIN graph_traversal gt
    ON c.candidate_node_id = gt.spec_node_id
);
