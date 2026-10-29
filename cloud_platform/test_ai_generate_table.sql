SELECT *
FROM AI.GENERATE_TABLE(
  prompt => 'List 3 Sui DeFi vulnerability categories with severity',
  output_schema => 'category STRING, severity STRING, description STRING',
  connection_id => 'shadow-511912.europe-west3.vertex_ai_conn'
);
