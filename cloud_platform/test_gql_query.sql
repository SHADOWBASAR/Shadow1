GRAPH `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
MATCH p = (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)-[:OraclePoolCoupling]->(ec:EconomicNode)
RETURN TO_JSON(p) AS attack_chain
LIMIT 5;
