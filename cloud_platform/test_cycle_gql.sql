GRAPH `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
MATCH p = (src:EconomicNode)-[:CausalFeedbackLoop]->{1, 5}(dst:EconomicNode)
WHERE src.node_id = 'ECON_ORACLE_PYTH_SUI_USD'
RETURN TO_JSON(p) AS cyclic_feedback_path
LIMIT 5;
