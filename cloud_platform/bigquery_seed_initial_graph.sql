-- ============================================================================
-- Seed Initial NAVI Prime + Multi-Protocol Dual Graph, Sophia-III & 4D Triplets
-- Project: shadow-511912 | Dataset: shadow_asi_arch
-- ============================================================================

CREATE OR REPLACE PROPERTY GRAPH `shadow-511912.shadow_asi_arch.shadow_dual_graph`
  NODE TABLES (
    `shadow-511912.shadow_asi_arch.dual_graph_nodes` AS dual_graph_nodes
      KEY (node_id)
      LABEL DualGraphNode PROPERTIES (
        node_id, graph_plane, map_layer, node_label, protocol_name,
        package_version, channel, title, properties_json, content_sha256
      )
  )
  EDGE TABLES (
    `shadow-511912.shadow_asi_arch.dual_graph_edges` AS dual_graph_edges
      KEY (edge_id)
      SOURCE KEY (source_id) REFERENCES dual_graph_nodes (node_id)
      DESTINATION KEY (target_id) REFERENCES dual_graph_nodes (node_id)
      LABEL DualGraphEdge PROPERTIES (
        edge_id, edge_type, channel, properties_json
      )
  );

INSERT INTO `shadow-511912.shadow_asi_arch.triplet_4d_missions` (
  mission_id, tier, producer_class, propagator_class, monetizer_class,
  shared_channel, target_protocol, old_package_version, new_package_version,
  oracle_invariant_spec, assigned_framework, bounty_quality_score,
  bandit_ucb_score, status, updated_at
)
VALUES
  (
    'MISSION-4D-001',
    'Tier_2_CausalChain',
    'E1', 'F2', 'F1',
    'Position',
    'NAVI_Prime_Composed_Cluster',
    'pkg:v17', 'pkg:v18',
    'spec liquidate { ensures post_debt == 0 || post_debt >= min_liquidatable_dust_threshold; requires clock.timestamp_ms - oracle.publish_time <= max_staleness_ms; }',
    'belobog_issta26 + parallax_cloud_fork_superposition',
    0.9284, 1.9412, 'READY_FOR_CLOUD_WORKER', CURRENT_TIMESTAMP()
  ),
  (
    'MISSION-4D-002',
    'Tier_2_CausalChain',
    'D5', 'D2', 'F3',
    'Objekt',
    'NAVI_Prime_Composed_Cluster',
    'pkg:v17', 'pkg:v18',
    'spec mutate_reserve { requires reserve.version == CURRENT_PACKAGE_VERSION; ensures total_shares * share_price <= total_underlying_reserve; }',
    'revela_decompiler + move_prover_and_sui_prover',
    0.9082, 1.8840, 'READY_FOR_CLOUD_WORKER', CURRENT_TIMESTAMP()
  ),
  (
    'MISSION-4D-003',
    'Tier_1_SameChannel',
    'A2', 'B1', 'A4',
    'Betrag',
    'NAVI_Prime_Composed_Cluster',
    'pkg:v17', 'pkg:v18',
    'spec redeem_and_redeposit { ensures post_user_value <= pre_user_value - protocol_fees; ensures cumulative_rounding_remainder == 0; }',
    'z3_cvc5_smt + belobog_issta26',
    0.9016, 1.8520, 'READY_FOR_CLOUD_WORKER', CURRENT_TIMESTAMP()
  ),
  (
    'MISSION-4D-004',
    'Tier_2_CausalChain',
    'D1', 'B4', 'F1',
    'Objekt',
    'NAVI_Prime_Composed_Cluster',
    'pkg:v17', 'pkg:v18',
    'spec settle_flash_receipt { requires receipt.pool_id == object::id(pool); ensures pool.reserve >= pre_pool_reserve + receipt.fee; }',
    'belobog_issta26 + certora_sui_prover',
    0.9102, 1.8690, 'READY_FOR_CLOUD_WORKER', CURRENT_TIMESTAMP()
  );
