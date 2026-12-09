import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")

print("=================================================================")
print("TEST 1: Cyclic Exploit Chains & Multi-Hop Traversal")
print("=================================================================")
q1 = """
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  MATCH (src:EconomicNode)-[e:CausalFeedbackLoop]->(dst:EconomicNode)
  WHERE e.is_feedback_cycle = TRUE AND e.causal_propagation_weight >= 0.85
  COLUMNS (
    src.node_id AS source_economic_node,
    src.protocol_name AS src_protocol,
    e.loop_step AS exploit_loop_step,
    e.causal_propagation_weight AS propagation_weight,
    e.amplification_factor AS amplification_factor,
    dst.node_id AS target_economic_node,
    dst.protocol_name AS dst_protocol
  )
)
ORDER BY propagation_weight DESC, amplification_factor DESC
LIMIT 10;
"""
for r in client.query(q1).result():
    print(f"[{r['src_protocol']} -> {r['dst_protocol']}] {r['exploit_loop_step']} (weight={r['propagation_weight']}, amp={r['amplification_factor']:,.0f})")

print("\n=================================================================")
print("TEST 2: Shortest Path to Capability (Untrusted Entrypoint -> Cap)")
print("=================================================================")
q2 = """
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  MATCH (pr:ProgramNode)-[m:StateMutation]->(st:StateNode)
  WHERE pr.entrypoint_type IN ('public_entry', 'entry')
  COLUMNS (
    pr.protocol_name AS protocol,
    pr.module_name AS module,
    pr.function_name AS entry_function,
    pr.entrypoint_type AS visibility,
    m.mutation_kind AS mutation_kind,
    m.access_mode AS access_mode,
    st.node_id AS target_state_node,
    st.object_type AS target_object_type,
    st.is_consensus_shared AS is_shared
  )
)
ORDER BY target_object_type, protocol
LIMIT 10;
"""
for r in client.query(q2).result():
    print(f"[{r['protocol']}] {r['entry_function']} ({r['visibility']}) -> {r['target_object_type']} ({r['access_mode']}, shared={r['is_shared']})")

print("\n=================================================================")
print("TEST 3: Shared Object Contention Ranking (Centrality & Starvation)")
print("=================================================================")
q3 = """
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
    WHEN COUNT(DISTINCT mutating_function) * lock_contention_ms * (mutation_frequency / 100.0) >= 100.0 THEN 'CRITICAL_CONTENTION'
    WHEN COUNT(DISTINCT mutating_function) * lock_contention_ms * (mutation_frequency / 100.0) >= 50.0 THEN 'HIGH_CONTENTION'
    ELSE 'MODERATE_CONTENTION'
  END AS contention_tier
FROM object_mutations
GROUP BY state_node_id, protocol, object_type, lock_contention_ms, mutation_frequency
ORDER BY lock_starvation_risk_score DESC
LIMIT 10;
"""
for r in client.query(q3).result():
    print(f"[{r['protocol']}] {r['object_type']}: in-degree={r['in_degree_centrality']}, score={r['lock_starvation_risk_score']} ({r['contention_tier']})")

print("\n=================================================================")
print("TEST 4: Hybrid Vector and Graph Search (VECTOR_SEARCH + 3-Hop)")
print("=================================================================")
q4 = """
WITH candidates AS (
  SELECT base.node_id AS candidate_node_id, distance
  FROM VECTOR_SEARCH(
    TABLE `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes`,
    'embedding',
    query_value => (
      SELECT embedding 
      FROM `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes`
      WHERE pattern_code = 'DOM-CETUS-SHLW-001'
      LIMIT 1
    ),
    top_k => 5,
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
      d.severity AS severity,
      d.discrepancy_summary AS discrepancy_summary,
      pr.protocol_name AS protocol,
      pr.function_name AS move_function,
      st.object_type AS target_state_type,
      ec.node_id AS coupled_oracle_feed
    )
  )
)
SELECT 
  c.candidate_node_id,
  c.distance,
  gt.pattern_code,
  gt.severity,
  gt.protocol,
  gt.move_function,
  gt.target_state_type,
  gt.coupled_oracle_feed
FROM candidates c
JOIN graph_traversal gt ON c.candidate_node_id = gt.spec_node_id
ORDER BY c.distance ASC
LIMIT 5;
"""
for r in client.query(q4).result():
    print(f"Match: {r['pattern_code']} (dist={r['distance']:.4f}) -> {r['protocol']}::{r['move_function']} -> {r['target_state_type']} -> {r['coupled_oracle_feed']}")
