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
