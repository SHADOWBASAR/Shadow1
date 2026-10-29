CREATE OR REPLACE PROPERTY GRAPH `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`
  NODE TABLES (
    `shadow-511912.shadow_asi_arch.map1_program_nodes` AS ProgramNode
      KEY (node_id)
      LABEL ProgramNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.map2_state_object_nodes` AS StateNode
      KEY (node_id)
      LABEL StateNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.map3_economic_and_oracle_nodes` AS EconomicNode
      KEY (node_id)
      LABEL EconomicNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.map4_accumulation_and_epoch_nodes` AS AccumulationNode
      KEY (node_id)
      LABEL AccumulationNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes` AS DomainSpecNode
      KEY (node_id)
      LABEL DomainSpecNode PROPERTIES ALL COLUMNS
  )
  EDGE TABLES (
    `shadow-511912.shadow_asi_arch.edge_ptb_composability` AS PtbEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES ProgramNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES ProgramNode (node_id)
      LABEL PtbComposability PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_state_mutation` AS StateMutationEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES ProgramNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES StateNode (node_id)
      LABEL StateMutation PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_oracle_and_pool_coupling` AS CouplingEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES StateNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES EconomicNode (node_id)
      LABEL OraclePoolCoupling PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_causal_feedback_loop` AS FeedbackLoopEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES EconomicNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES EconomicNode (node_id)
      LABEL CausalFeedbackLoop PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_temporal_accumulation` AS AccumulationEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES EconomicNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES AccumulationNode (node_id)
      LABEL TemporalAccumulation PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.edge_paper_vs_code_divergence` AS DivergenceEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES DomainSpecNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES ProgramNode (node_id)
      LABEL PaperVsCodeDivergence PROPERTIES ALL COLUMNS
  );
