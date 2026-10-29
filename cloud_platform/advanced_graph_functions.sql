-- ==============================================================================
-- SHADOW ASI-ARCH — Advanced BigQuery Graph Views & Table-Valued Functions (TVFs)
-- Project: shadow-511912 | Dataset: shadow_asi_arch | Region: europe-west3
--
-- Implements 4 Advanced Graph Capabilities:
-- 1. Cyclic Exploit Chains & Multi-Hop Economic Loops (CausalFeedbackLoop)
-- 2. Shortest Path & Reachability to Privileged Capability Objects (StateMutation)
-- 3. Shared Object Contention Ranking (In-Degree Centrality & Lock Starvation Risk)
-- 4. Hybrid Semantic Vector Search + 3-Hop Graph Traversal (VECTOR_SEARCH + GRAPH_TABLE)
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- 1. CYCLIC EXPLOIT CHAINS & MULTI-HOP ECONOMIC LOOPS
-- ------------------------------------------------------------------------------

-- View: Canonical Multi-Hop Exploit Traversal & Causal Cycles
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

-- Parameterized TVF: Filter Cyclic Exploit Chains by Minimum Propagation Weight
CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_detect_cyclic_exploit_chains`(min_weight FLOAT64) AS
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  MATCH (src:EconomicNode)-[e:CausalFeedbackLoop]->(dst:EconomicNode)
  WHERE e.is_feedback_cycle = TRUE AND e.causal_propagation_weight >= min_weight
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


-- ------------------------------------------------------------------------------
-- 2. SHORTEST PATH & REACHABILITY TO PRIVILEGED CAPABILITY OBJECTS
-- ------------------------------------------------------------------------------

-- View: Entrypoint Reachability to Mutated State & Capability Objects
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

-- Parameterized TVF: Shortest Path Filter by Target State Object Type Pattern
CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_shortest_path_to_capability`(target_type_pattern STRING) AS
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
);


-- ------------------------------------------------------------------------------
-- 3. SHARED OBJECT CONTENTION RANKING (CENTRALITY & LOCK STARVATION RISK)
-- ------------------------------------------------------------------------------

-- View: Shared Object Degree Centrality & Lock Starvation Ranking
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

-- Parameterized TVF: Filter Shared Objects by Minimum In-Degree Centrality
CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_shared_object_contention_ranking`(min_centrality INT64) AS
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
HAVING COUNT(DISTINCT mutating_function) >= min_centrality;


-- ------------------------------------------------------------------------------
-- 4. HYBRID VECTOR SEARCH + 3-HOP GRAPH TRAVERSAL
-- ------------------------------------------------------------------------------

-- View: 3-Hop Traversal from Domain Spec Divergence to Economic Feeds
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

-- Parameterized TVF: Hybrid VECTOR_SEARCH Candidates Joined with 3-Hop Traversal
CREATE OR REPLACE TABLE FUNCTION `shadow-511912.shadow_asi_arch.tvf_hybrid_vector_and_graph_search`(seed_pattern STRING) AS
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
JOIN graph_traversal gt ON c.candidate_node_id = gt.spec_node_id;
