CREATE OR REPLACE MODEL `shadow-511912.shadow_asi_arch.gemini_enterprise_model`
REMOTE WITH CONNECTION `shadow-511912.europe-west3.vertex_ai_conn`
OPTIONS (endpoint = 'gemini-1.5-pro');
