SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  MATCH (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)
  COLUMNS (d.pattern_code AS pattern, pr.function_name AS fn)
);
