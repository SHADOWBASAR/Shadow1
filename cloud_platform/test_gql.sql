SELECT * 
FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  MATCH (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)-[:OraclePoolCoupling]->(ec:EconomicNode)
  COLUMNS (
    d.pattern_code AS pattern_code, 
    pr.function_name AS function_name, 
    st.object_type AS object_type, 
    ec.node_id AS econ_node
  )
)
LIMIT 10;
