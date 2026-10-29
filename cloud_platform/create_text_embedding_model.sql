CREATE OR REPLACE MODEL `shadow-511912.shadow_asi_arch.text_embedding_model`
REMOTE WITH CONNECTION `shadow-511912.europe-west3.vertex_ai_conn`
OPTIONS (endpoint = 'text-embedding-005');
