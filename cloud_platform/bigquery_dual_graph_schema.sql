-- ============================================================================
-- SHADOW (shadow-511912) — Google Cloud BigQuery Property Graph & 4-Layer Memory
-- Synthesizes doc_01 through doc_10 from ARCHITWEKTURIDEEN:
--   1. Dual Graph (Protocol Graph + Execution Graph) with 4 Synchronized Maps
--   2. NAVI Prime & Multi-Protocol DeFi Ontology (doc_06)
--   3. 4D Triplet-Matrix (6 Channels, Producer->Propagator->Monetizer, Upgrade Diff)
--   4. Multi-Window Accumulation & Micro-Drain Tracker (doc_07)
--   5. Sophia III System-3 Episodic Trajectory Cache & PUMA Symbolic Rules
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS `shadow-511912.shadow_asi_arch`
OPTIONS(
  location = 'europe-west3',
  description = 'Shadow Sui Move Multi-Protocol Bug Bounty Dual Graph, 4D Triplet Matrix & Sophia-III Memory'
);

-- 1. Dual Graph Nodes (Program, State, Economic & Causal Maps)
CREATE TABLE IF NOT EXISTS `shadow-511912.shadow_asi_arch.dual_graph_nodes` (
  node_id STRING NOT NULL,
  graph_plane STRING NOT NULL,       -- 'ProtocolGraph' | 'ExecutionGraph'
  map_layer STRING NOT NULL,         -- 'ProgramMap' | 'StateMap' | 'EconomicMap' | 'CausalMap'
  node_label STRING NOT NULL,        -- 'NaviMarket' | 'Reserve' | 'CollateralAsset' | 'DebtAsset' | 'OracleFeed' | 'PriceEpoch' | 'Pool' | 'Vault' | 'Router' | 'PackageVersion' | 'SharedObject' | 'Capability' | 'EntryFunction' | 'Invariant' | 'Integration'
  protocol_name STRING NOT NULL,
  package_version STRING NOT NULL,
  channel STRING NOT NULL,           -- 'Betrag' | 'Zeit' | 'Position' | 'Objekt' | 'Berechtigung' | 'Nachricht'
  title STRING NOT NULL,
  properties_json STRING NOT NULL,
  content_sha256 STRING NOT NULL,
  updated_at TIMESTAMP NOT NULL
);

-- 2. Dual Graph Edges (Structural, Upgrade & 6 Formal Causal Edges)
CREATE TABLE IF NOT EXISTS `shadow-511912.shadow_asi_arch.dual_graph_edges` (
  edge_id STRING NOT NULL,
  source_id STRING NOT NULL,
  target_id STRING NOT NULL,
  edge_type STRING NOT NULL,         -- 'ACCEPTS_COLLATERAL' | 'ISSUES_DEBT' | 'PRICED_BY' | 'READS' | 'WRITES' | 'USES' | 'UPGRADES_TO' | 'PINS' | 'DEPENDS_ON' | 'PRODUCES_MISPRICING' | 'PROPAGATES_ACCOUNTING_DRIFT' | 'ENABLES_CAPITAL_AMPLIFICATION' | 'MONETIZES_VIA_LIQUIDATION' | 'MONETIZES_VIA_FLASH_LOAN' | 'MASKS_WITH_DUST'
  channel STRING NOT NULL,
  properties_json STRING NOT NULL,
  updated_at TIMESTAMP NOT NULL
);

-- 3. Sophia III System-3 Episodic Trajectory Memory (~80-90% Search & CoT Reduction)
CREATE TABLE IF NOT EXISTS `shadow-511912.shadow_asi_arch.sophia_iii_episodes` (
  episode_id STRING NOT NULL,
  topology_hash STRING NOT NULL,
  invariant_id STRING NOT NULL,
  target_descriptor STRING NOT NULL,
  verdict STRING NOT NULL,           -- 'verified_safe' | 'candidate_flagged' | 'dead_end_refuted'
  confidence FLOAT64 NOT NULL,
  tokens_saved_estimate INT64 NOT NULL,
  hit_count INT64 NOT NULL,
  cot_trajectory_summary STRING NOT NULL,
  puma_symbolic_rule STRING,
  updated_at TIMESTAMP NOT NULL
);

-- 4. 4D Triplet-Matrix Missions (Tier 1 Same-Channel, Tier 2 Causal Chain, Tier 3 Cross-Channel + Version Diff)
CREATE TABLE IF NOT EXISTS `shadow-511912.shadow_asi_arch.triplet_4d_missions` (
  mission_id STRING NOT NULL,
  tier STRING NOT NULL,              -- 'Tier_1_SameChannel' | 'Tier_2_CausalChain' | 'Tier_3_CrossChannel'
  producer_class STRING NOT NULL,
  propagator_class STRING NOT NULL,
  monetizer_class STRING NOT NULL,
  shared_channel STRING NOT NULL,
  target_protocol STRING NOT NULL,
  old_package_version STRING NOT NULL,
  new_package_version STRING NOT NULL,
  oracle_invariant_spec STRING NOT NULL,
  assigned_framework STRING NOT NULL,
  bounty_quality_score FLOAT64 NOT NULL,
  bandit_ucb_score FLOAT64 NOT NULL,
  status STRING NOT NULL,
  updated_at TIMESTAMP NOT NULL
);

-- 5. Multi-Window Accumulation & Micro-Drain Sequence Families (doc_07)
CREATE TABLE IF NOT EXISTS `shadow-511912.shadow_asi_arch.accumulation_sequences` (
  sequence_family STRING NOT NULL,
  temporal_window STRING NOT NULL,   -- 'intra_ptb' | 'short_checkpoint' | 'medium_drift' | 'cross_version' | 'cross_integration'
  runs INT64 NOT NULL,
  state_versions ARRAY<STRING>,
  cumulative_value_delta FLOAT64 NOT NULL,
  cumulative_reserve_delta FLOAT64 NOT NULL,
  cumulative_share_drift FLOAT64 NOT NULL,
  cumulative_debt_drift FLOAT64 NOT NULL,
  oracle_age_and_deviation FLOAT64 NOT NULL,
  rounding_remainder_sum INT64 NOT NULL,
  net_anomalous_extraction FLOAT64 NOT NULL,
  reproducibility_score FLOAT64 NOT NULL,
  reproduced_on_fork BOOL NOT NULL,
  escalated_to_argon BOOL NOT NULL,
  updated_at TIMESTAMP NOT NULL
);
