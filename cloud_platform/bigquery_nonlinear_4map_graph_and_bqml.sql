-- ============================================================================
-- SHADOW (shadow-511912) — Full Non-Linear 4-Map Property Graph & BQML
-- Synthesizes doc_01 through doc_10 from ARCHITWEKTURIDEEN:
--   1. 5 Typed Node Tables: Program, State, Economic/Oracle, Accumulation, DomainSpec
--   2. 6 Non-Linear & Cyclic Edge Tables (PTB, Mutation, Coupling, Causal Loop, Drift, Divergence)
--   3. BigQuery Native Property Graph (shadow_nonlinear_4map_graph) & GQL Traversal
--   4. BigQuery Vertex AI ML Remote Models & GenAI TVF / AI.GENERATE Integration
--   5. Materialized Cross-Protocol Candidate Exploit Chains & Feedback Loop Centrality
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS `shadow-511912.shadow_asi_arch`
OPTIONS(
  location = 'europe-west3',
  description = 'Shadow Sui Move Multi-Protocol Non-Linear 4-Map Graph, BQML & Causal Analysis'
);

-- ============================================================================
-- SECTION 1: 5 TYPED NODE TABLES
-- ============================================================================

-- 1. Map 1: Program Nodes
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
);

-- 2. Map 2: State Object Nodes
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
);

-- 3. Map 3: Economic & Oracle Nodes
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
);

-- 4. Map 4: Accumulation & Epoch Nodes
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
);

-- 5. Domain Exploit & Specification Nodes (Paper vs. Code Truth + Vector Embeddings)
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
);

-- ============================================================================
-- SECTION 2: 6 NON-LINEAR & CYCLIC DIRECTED EDGE TABLES
-- ============================================================================

-- 1. Edge: PTB Composability (Program -> Program)
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_ptb_composability` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  call_type STRING NOT NULL,
  atomic_execution BOOL NOT NULL,
  max_gas_budget INT64 NOT NULL
);

-- 2. Edge: State Mutation (Program -> State)
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_state_mutation` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  mutation_kind STRING NOT NULL,
  access_mode STRING NOT NULL,
  consensus_lock_acquired BOOL NOT NULL
);

-- 3. Edge: Oracle & Pool Coupling (State -> Economic/Oracle)
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_oracle_and_pool_coupling` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  coupling_mode STRING NOT NULL,
  feed_provider STRING NOT NULL,
  scaling_operation STRING NOT NULL
);

-- 4. Edge: Causal Feedback Loop (Economic -> Economic: CLOSED CYCLES!)
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  loop_step STRING NOT NULL,
  causal_propagation_weight FLOAT64 NOT NULL,
  amplification_factor FLOAT64 NOT NULL,
  is_feedback_cycle BOOL NOT NULL
);

-- 5. Edge: Temporal Accumulation (Economic -> Accumulation)
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_temporal_accumulation` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  drift_type STRING NOT NULL,
  temporal_window STRING NOT NULL,
  observed_rate_per_epoch FLOAT64 NOT NULL
);

-- 6. Edge: Paper vs. Code Divergence (DomainSpec -> Program)
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.edge_paper_vs_code_divergence` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  divergence_kind STRING NOT NULL,
  evidence_source STRING NOT NULL,
  confidence_score FLOAT64 NOT NULL
);

-- ============================================================================
-- SECTION 3: BIGQUERY VERTEX AI REMOTE MODEL DEFINITION
-- ============================================================================

CREATE OR REPLACE MODEL `shadow-511912.shadow_asi_arch.text_embedding_model`
REMOTE WITH CONNECTION `shadow-511912.europe-west3.vertex_ai_conn`
OPTIONS (ENDPOINT = 'text-embedding-005');

-- ============================================================================
-- SECTION 4: CREATE PROPERTY GRAPH (ISO GQL STANDARD)
-- ============================================================================

CREATE OR REPLACE PROPERTY GRAPH `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  NODE TABLES (
    `shadow-511912.shadow_asi_arch.map1_program_nodes` AS ProgramNode
      KEY (node_id)
      LABEL ProgramNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.map2_state_object_nodes` AS StateNode
      KEY (node_id)
      LABEL StateNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.map3_economic_and_oracle_nodes` AS EconomicNode
      KEY (node_id)
      LABEL EconomicNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.map4_accumulation_and_epoch_nodes` AS AccumulationNode
      KEY (node_id)
      LABEL AccumulationNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes` AS DomainSpecNode
      KEY (node_id)
      LABEL DomainSpecNode PROPERTIES ALL COLUMNS
  )
  EDGE TABLES (
    `shadow-511912.shadow_asi_arch.edge_ptb_composability` AS PtbEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES ProgramNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES ProgramNode (node_id)
      LABEL PtbComposability PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_state_mutation` AS StateMutationEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES ProgramNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES StateNode (node_id)
      LABEL StateMutation PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_oracle_and_pool_coupling` AS CouplingEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES StateNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES EconomicNode (node_id)
      LABEL OraclePoolCoupling PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` AS FeedbackLoopEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES EconomicNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES EconomicNode (node_id)
      LABEL CausalFeedbackLoop PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_temporal_accumulation` AS AccumulationEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES EconomicNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES AccumulationNode (node_id)
      LABEL TemporalAccumulation PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_paper_vs_code_divergence` AS DivergenceEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES DomainSpecNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES ProgramNode (node_id)
      LABEL PaperVsCodeDivergence PROPERTIES ALL COLUMNS
  );

-- ============================================================================
-- SECTION 5: LIVE VERIFICATION QUERIES
-- ============================================================================

-- Query 1: Multi-Hop Non-Linear Attack Chain (DomainSpec -> Program -> State -> Economic)
GRAPH `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
MATCH p = (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)-[:OraclePoolCoupling]->(ec:EconomicNode)
RETURN TO_JSON(p) AS attack_chain
LIMIT 5;

-- Query 2: Cyclic Economic Feedback Loop Traversal (Oracle Lag -> Liquidation Dust -> Bad Debt -> Reserve Drain -> Pool Imbalance -> Oracle Lag)
GRAPH `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
MATCH p = (src:EconomicNode)-[:CausalFeedbackLoop]->{1, 5}(dst:EconomicNode)
WHERE src.node_id = 'ECON_ORACLE_PYTH_SUI_USD'
RETURN TO_JSON(p) AS cyclic_feedback_path
LIMIT 5;

-- Query 3: Multi-Modal BQML + GRAPH_TABLE + Vertex AI LLM Generation
WITH graph_paths AS (
  SELECT * FROM GRAPH_TABLE(
    `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
    MATCH (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)
    COLUMNS (
      d.pattern_code AS pattern_code,
      d.discrepancy_summary AS discrepancy,
      pr.function_name AS move_fn,
      st.object_type AS state_obj_type
    )
  )
)
SELECT 
  gp.pattern_code,
  gp.move_fn,
  gp.state_obj_type,
  emb.text_embedding[OFFSET(0)] AS embedding_sample,
  ARRAY_LENGTH(emb.text_embedding) AS embedding_dim,
  AI.GENERATE(
    CONCAT('Summarize defensive vulnerability in 1 concise sentence: Pattern ', gp.pattern_code, ' in Move function ', gp.move_fn, ' (', gp.discrepancy, ')'),
    connection_id => 'shadow-511912.europe-west3.vertex_ai_conn'
  ).result AS ai_defensive_summary
FROM graph_paths gp
JOIN ML.GENERATE_TEXT_EMBEDDING(
  MODEL `shadow-511912.shadow_asi_arch.text_embedding_model`,
  (
    SELECT pattern_code, CONCAT(pattern_code, ': ', discrepancy) AS content
    FROM graph_paths
  )
) emb
ON gp.pattern_code = emb.pattern_code
LIMIT 3;
