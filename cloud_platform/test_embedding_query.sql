SELECT *
FROM ML.GENERATE_TEXT_EMBEDDING(
  MODEL `shadow-511912.shadow_asi_arch.text_embedding_model`,
  (SELECT 'Sui Move invariant verification' AS content)
);
