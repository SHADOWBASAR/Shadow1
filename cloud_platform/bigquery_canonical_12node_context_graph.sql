-- ==============================================================================
-- SHADOW ASI-ARCH — Canonical 12-Node Entity Context Graph & Prover Knowledge
-- Project: shadow-511912 | Dataset: shadow_asi_arch | Region: europe-west3
-- 12 Entities: asset, module, function, wallet, protocol, finding,
--              cve, test_run, proof_result, tool_call, deployment, incident
-- Prover Knowledge: canonical_prover_results
-- Property Graph: canonical_12node_context_graph
-- ==============================================================================

-- 1. Canonical Prover Results Knowledge Table
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_prover_results` (
  result_id STRING NOT NULL,
  protocol_name STRING,
  package_id STRING,
  module_name STRING,
  function_name STRING,
  invariant_name STRING,
  property_holds BOOL,
  counterexample_found BOOL,
  proof_timeout BOOL,
  spec_coverage FLOAT64,
  solver_engine STRING,
  execution_duration_ms INT64,
  verification_timestamp TIMESTAMP,
  counterexample_trace STRING
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_prover_results` VALUES
('PROOF-CETUS-SHLW-001', 'Cetus', '0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb', 'integer_mate', 'checked_shlw', 'inv_checked_shlw_no_overflow', FALSE, TRUE, FALSE, 1.00, 'move_prover_z3', 4820, CURRENT_TIMESTAMP(), 'Tick=300100 induces mask overflow 0xFF..FF << 192'),
('PROOF-CETUS-SOLV-002', 'Cetus', '0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb', 'pool', 'swap', 'inv_pool_k_monotonic_increase', TRUE, FALSE, FALSE, 0.96, 'move_prover_z3', 8920, CURRENT_TIMESTAMP(), 'None'),
('PROOF-SUI-BRIDGE-003', 'Sui_Bridge', '0x000000000000000000000000000000000000000000000000000000000000000b', 'bridge_committee', 'execute_message', 'inv_bridge_nonce_strictly_monotonic', FALSE, TRUE, FALSE, 0.98, 'certora_cvl', 12400, CURRENT_TIMESTAMP(), 'Replay of executed message hash at epoch rollover'),
('PROOF-SUILEND-FLASH-004', 'Suilend', '0x2bf398eb32fb7729f64bf778b7a9fb7f0cff657062f6be4e38e658097d8b5aa0', 'lending_market', 'repay_flash_loan', 'inv_flash_receipt_pool_matching', FALSE, TRUE, FALSE, 1.00, 'belobog_concolic', 3150, CURRENT_TIMESTAMP(), 'Receipt counterfeit from pool 0xDEAD'),
('PROOF-SCALLOP-SPOOL-005', 'Scallop', '0xefe170ec0be4d762196bededd7a0623d6071800497464da5605ad600982141ad', 'spool', 'stake', 'inv_isolated_collateral_unmixed', FALSE, TRUE, FALSE, 0.95, 'move_prover_z3', 6300, CURRENT_TIMESTAMP(), 'Isolation bit cleared during spool deposit'),
('PROOF-BUCKET-BOTTLE-006', 'Bucket_Protocol', '0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2', 'buck', 'liquidate_bottles', 'inv_cdp_traversal_head_integrity', FALSE, TRUE, FALSE, 0.94, 'z3_smt_solve', 7100, CURRENT_TIMESTAMP(), 'Linked list insertion collision suppresses liquidation');


-- 2. 12 Canonical Entity Node Tables

-- Node 1: asset
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_asset_nodes` (
  node_id STRING NOT NULL,
  asset_symbol STRING,
  coin_type STRING,
  decimals INT64,
  is_isolated BOOL,
  total_supply NUMERIC,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_asset_nodes` VALUES
('ASSET_SUI', 'SUI', '0x2::sui::SUI', 9, FALSE, 10000000000, CURRENT_TIMESTAMP()),
('ASSET_USDC', 'USDC', '0xdba34672e30cb065b1f93e3ab55218768ed6f642::usdc::USDC', 6, FALSE, 500000000, CURRENT_TIMESTAMP()),
('ASSET_BUCK', 'BUCK', '0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2::buck::BUCK', 9, TRUE, 75000000, CURRENT_TIMESTAMP()),
('ASSET_CETUS', 'CETUS', '0x068eda0e6644ef6904173771b93f4c5d23ec0923::cetus::CETUS', 9, FALSE, 100000000, CURRENT_TIMESTAMP());

-- Node 2: module
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_module_nodes` (
  node_id STRING NOT NULL,
  package_id STRING,
  module_name STRING,
  is_verified BOOL,
  has_hot_potatoes BOOL,
  bytecode_hash STRING,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_module_nodes` VALUES
('MOD_CETUS_INTEGER_MATE', '0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb', 'integer_mate', TRUE, FALSE, 'hash_cetus_im_8a9f', CURRENT_TIMESTAMP()),
('MOD_CETUS_POOL', '0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb', 'pool', TRUE, TRUE, 'hash_cetus_pool_4b21', CURRENT_TIMESTAMP()),
('MOD_SUILEND_LENDING_MARKET', '0x2bf398eb32fb7729f64bf778b7a9fb7f0cff657062f6be4e38e658097d8b5aa0', 'lending_market', TRUE, TRUE, 'hash_suilend_lm_7e12', CURRENT_TIMESTAMP()),
('MOD_SUI_BRIDGE_COMMITTEE', '0x000000000000000000000000000000000000000000000000000000000000000b', 'bridge_committee', TRUE, FALSE, 'hash_sui_bridge_bc_9c44', CURRENT_TIMESTAMP()),
('MOD_SCALLOP_SPOOL', '0xefe170ec0be4d762196bededd7a0623d6071800497464da5605ad600982141ad', 'spool', TRUE, FALSE, 'hash_scallop_spool_11a8', CURRENT_TIMESTAMP()),
('MOD_BUCKET_BUCK', '0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2', 'buck', TRUE, TRUE, 'hash_bucket_buck_55dd', CURRENT_TIMESTAMP());

-- Node 3: function
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_function_nodes` (
  node_id STRING NOT NULL,
  module_id STRING,
  function_name STRING,
  visibility STRING,
  is_entry BOOL,
  takes_mut_state BOOL,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_function_nodes` VALUES
('FN_CETUS_CHECKED_SHLW', 'MOD_CETUS_INTEGER_MATE', 'checked_shlw', 'public', FALSE, FALSE, CURRENT_TIMESTAMP()),
('FN_CETUS_SWAP', 'MOD_CETUS_POOL', 'swap', 'public_entry', TRUE, TRUE, CURRENT_TIMESTAMP()),
('FN_SUILEND_REPAY_FLASH', 'MOD_SUILEND_LENDING_MARKET', 'repay_flash_loan', 'public_entry', TRUE, TRUE, CURRENT_TIMESTAMP()),
('FN_SUI_BRIDGE_EXECUTE', 'MOD_SUI_BRIDGE_COMMITTEE', 'execute_message', 'public_entry', TRUE, TRUE, CURRENT_TIMESTAMP()),
('FN_SCALLOP_STAKE', 'MOD_SCALLOP_SPOOL', 'stake', 'public_entry', TRUE, TRUE, CURRENT_TIMESTAMP()),
('FN_BUCKET_LIQUIDATE', 'MOD_BUCKET_BUCK', 'liquidate_bottles', 'public_entry', TRUE, TRUE, CURRENT_TIMESTAMP());

-- Node 4: wallet
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_wallet_nodes` (
  node_id STRING NOT NULL,
  address STRING,
  is_admin_cap_holder BOOL,
  wallet_role STRING,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_wallet_nodes` VALUES
('WALLET_CETUS_DEPLOYER', '0x7b238fa09e32f180749a4f6cf70e30d3597c5a913bc5e2474945d47e45fb8163', TRUE, 'Protocol_Deployer', CURRENT_TIMESTAMP()),
('WALLET_EXPLOITER_CETUS', '0x0001deadbeef0912384719283749182374918273918273918273918273918273', FALSE, 'Adversary_Blackhat', CURRENT_TIMESTAMP()),
('WALLET_SUILEND_ADMIN', '0x9991823749182739182739182739182739182739182739182739182739182739', TRUE, 'MultiSig_Admin', CURRENT_TIMESTAMP()),
('WALLET_ARBITRAGE_BOT', '0x4441823749182739182739182739182739182739182739182739182739182739', FALSE, 'MEV_Searcher', CURRENT_TIMESTAMP());

-- Node 5: protocol
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_protocol_nodes` (
  node_id STRING NOT NULL,
  protocol_name STRING,
  category STRING,
  mainnet_tvl_usd FLOAT64,
  is_audited BOOL,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_protocol_nodes` VALUES
('PROTO_CETUS', 'Cetus', 'DEX_CLMM', 145000000.0, TRUE, CURRENT_TIMESTAMP()),
('PROTO_SUILEND', 'Suilend', 'Lending_CDP', 210000000.0, TRUE, CURRENT_TIMESTAMP()),
('PROTO_SUI_BRIDGE', 'Sui_Bridge', 'Cross_Chain_Bridge', 350000000.0, TRUE, CURRENT_TIMESTAMP()),
('PROTO_SCALLOP', 'Scallop', 'Lending_Pool', 180000000.0, TRUE, CURRENT_TIMESTAMP()),
('PROTO_BUCKET', 'Bucket_Protocol', 'CDP_Stablecoin', 62000000.0, TRUE, CURRENT_TIMESTAMP());

-- Node 6: finding
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_finding_nodes` (
  node_id STRING NOT NULL,
  pattern_code STRING,
  severity STRING,
  title STRING,
  description STRING,
  assigned_verifier STRING,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_finding_nodes` VALUES
('FIND_CETUS_SHLW', 'DOM-CETUS-SHLW-001', 'CRITICAL', 'Cetus checked_shlw Bitmask Inversion Overflow', 'Faulty bitmask 0xFF..FF << 192 causes u256 wrap during tick calculation', 'belobog_concolic_fuzzer', CURRENT_TIMESTAMP()),
('FIND_BRIDGE_REPLAY', 'DOM-SUI-BRIDGE-CUSTODY-028', 'CRITICAL', 'Sui Native Bridge Sequence Replay Across Epochs', 'Sequence reset without nonce persistence enables double mint', 'certora_sui_prover', CURRENT_TIMESTAMP()),
('FIND_SUILEND_FLASH', 'DOM-HOTPOTATO-SUBST-003', 'CRITICAL', 'Flash Loan Receipt Cross-Pool Substitution', 'repay_flash_loan does not check receipt.pool_id == pool.id', 'belobog_concolic_fuzzer', CURRENT_TIMESTAMP()),
('FIND_SCALLOP_LEAK', 'DOM-SCALLOP-ISOLATED-008', 'CRITICAL', 'Scallop Isolated Collateral Cross-Margin Leakage', 'Spool staking clears isolation bit laundering risky collateral', 'sui_move_prover', CURRENT_TIMESTAMP()),
('FIND_BUCKET_COLLISION', 'DOM-BUCKET-BOTTLE-009', 'CRITICAL', 'Bucket CDP Linked List Collision Liquidation Bypass', 'Node collision shields undercollateralized vaults from liquidation', 'z3_formal_prover', CURRENT_TIMESTAMP());

-- Node 7: cve
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_cve_nodes` (
  node_id STRING NOT NULL,
  cve_id STRING,
  cvss_score FLOAT64,
  exploit_loss_usd FLOAT64,
  disclosure_url STRING,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_cve_nodes` VALUES
('CVE_2025_CETUS_01', 'CVE-2025-CETUS-223M', 9.8, 223000000.0, 'https://github.com/abortfuzz/belobog', CURRENT_TIMESTAMP()),
('CVE_2025_NEMO_02', 'CVE-2025-NEMO-2M', 9.4, 2590000.0, 'https://osec.io/blog/2024-03-nemo-protocol-incident', CURRENT_TIMESTAMP()),
('CVE_2024_SUI_BRIDGE', 'CVE-2024-SUI-BRIDGE-01', 9.1, 0.0, 'https://www.certora.com/reports/sui-bridge/', CURRENT_TIMESTAMP()),
('CVE_2024_SCALLOP_01', 'CVE-2024-SCALLOP-01', 8.8, 0.0, 'https://reports.zellic.io/scallop-audit', CURRENT_TIMESTAMP());

-- Node 8: test_run
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_test_run_nodes` (
  node_id STRING NOT NULL,
  run_id STRING,
  framework STRING,
  ptb_harness_count INT64,
  passed_count INT64,
  failed_count INT64,
  duration_ms INT64,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_test_run_nodes` VALUES
('TESTRUN_BELOBOG_01', 'RUN-BELOBOG-CETUS-881', 'belobog_concolic', 142, 140, 2, 5420, CURRENT_TIMESTAMP()),
('TESTRUN_MOVE_PROVER_02', 'RUN-PROVER-SUILEND-412', 'sui_move_prover', 28, 27, 1, 14200, CURRENT_TIMESTAMP()),
('TESTRUN_CERTORA_03', 'RUN-CERTORA-BRIDGE-901', 'certora_cvl', 44, 43, 1, 38100, CURRENT_TIMESTAMP());

-- Node 9: proof_result
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_proof_result_nodes` (
  node_id STRING NOT NULL,
  result_id STRING,
  invariant_name STRING,
  property_holds BOOL,
  counterexample_found BOOL,
  proof_timeout BOOL,
  spec_coverage FLOAT64,
  solver_engine STRING,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_proof_result_nodes` VALUES
('NODE_PROOF_CETUS', 'PROOF-CETUS-SHLW-001', 'inv_checked_shlw_no_overflow', FALSE, TRUE, FALSE, 1.00, 'move_prover_z3', CURRENT_TIMESTAMP()),
('NODE_PROOF_BRIDGE', 'PROOF-SUI-BRIDGE-003', 'inv_bridge_nonce_strictly_monotonic', FALSE, TRUE, FALSE, 0.98, 'certora_cvl', CURRENT_TIMESTAMP()),
('NODE_PROOF_SUILEND', 'PROOF-SUILEND-FLASH-004', 'inv_flash_receipt_pool_matching', FALSE, TRUE, FALSE, 1.00, 'belobog_concolic', CURRENT_TIMESTAMP());

-- Node 10: tool_call
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_tool_call_nodes` (
  node_id STRING NOT NULL,
  tool_name STRING,
  caller_agent STRING,
  duration_ms INT64,
  success BOOL,
  cost_usd FLOAT64,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_tool_call_nodes` VALUES
('TOOLCALL_01', 'belobog_ptb_fuzzer', 'ExecutorAgent', 4820, TRUE, 0.021, CURRENT_TIMESTAMP()),
('TOOLCALL_02', 'sui_move_prove', 'VerifierAgent', 8920, TRUE, 0.015, CURRENT_TIMESTAMP()),
('TOOLCALL_03', 'vertex_search_docs', 'RetrieverAgent', 420, TRUE, 0.005, CURRENT_TIMESTAMP()),
('TOOLCALL_04', 'vertex_ai_memory_bank_consolidate', 'MemoryAgent', 810, TRUE, 0.008, CURRENT_TIMESTAMP());

-- Node 11: deployment
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_deployment_nodes` (
  node_id STRING NOT NULL,
  deployment_version STRING,
  upgrade_epoch INT64,
  is_immutable BOOL,
  created_at TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_deployment_nodes` VALUES
('DEP_CETUS_V1', 'v1.0.4', 1140, FALSE, CURRENT_TIMESTAMP()),
('DEP_SUILEND_MAIN', 'v2.1.0', 1210, FALSE, CURRENT_TIMESTAMP()),
('DEP_BRIDGE_V1', 'v1.0.0', 1080, TRUE, CURRENT_TIMESTAMP());

-- Node 12: incident
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_incident_nodes` (
  node_id STRING NOT NULL,
  incident_id STRING,
  incident_name STRING,
  root_cause_type STRING,
  financial_damage_usd FLOAT64,
  incident_timestamp TIMESTAMP
);

INSERT INTO `shadow-511912.shadow_asi_arch.canonical_incident_nodes` VALUES
('INCIDENT_CETUS', 'INC-2025-05-CETUS', 'Cetus $223M Bitmask Overflow Drain', 'ARITHMETIC_OVERFLOW_MASK', 223000000.0, TIMESTAMP('2025-05-22 03:14:00+00')),
('INCIDENT_NEMO', 'INC-2025-09-NEMO', 'Nemo Protocol $2.59M Multiplier Drain', 'UNCONSTRAINED_REWARD_MULTIPLIER', 2590000.0, TIMESTAMP('2025-09-07 18:22:00+00'));


-- 3. Canonical Edge Tables

-- Edge 1: edge_asset_module
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_edge_asset_module` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  relation STRING
);
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_edge_asset_module` VALUES
('E_AM_01', 'ASSET_CETUS', 'MOD_CETUS_POOL', 'TRADED_IN'),
('E_AM_02', 'ASSET_BUCK', 'MOD_BUCKET_BUCK', 'MINTED_BY');

-- Edge 2: edge_protocol_module
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_edge_protocol_module` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  relation STRING
);
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_edge_protocol_module` VALUES
('E_PM_01', 'PROTO_CETUS', 'MOD_CETUS_INTEGER_MATE', 'DEPLOYS_MODULE'),
('E_PM_02', 'PROTO_CETUS', 'MOD_CETUS_POOL', 'DEPLOYS_MODULE'),
('E_PM_03', 'PROTO_SUILEND', 'MOD_SUILEND_LENDING_MARKET', 'DEPLOYS_MODULE'),
('E_PM_04', 'PROTO_SUI_BRIDGE', 'MOD_SUI_BRIDGE_COMMITTEE', 'DEPLOYS_MODULE'),
('E_PM_05', 'PROTO_SCALLOP', 'MOD_SCALLOP_SPOOL', 'DEPLOYS_MODULE'),
('E_PM_06', 'PROTO_BUCKET', 'MOD_BUCKET_BUCK', 'DEPLOYS_MODULE');

-- Edge 3: edge_module_function
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_edge_module_function` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  relation STRING
);
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_edge_module_function` VALUES
('E_MF_01', 'MOD_CETUS_INTEGER_MATE', 'FN_CETUS_CHECKED_SHLW', 'CONTAINS_FUNCTION'),
('E_MF_02', 'MOD_CETUS_POOL', 'FN_CETUS_SWAP', 'CONTAINS_FUNCTION'),
('E_MF_03', 'MOD_SUILEND_LENDING_MARKET', 'FN_SUILEND_REPAY_FLASH', 'CONTAINS_FUNCTION'),
('E_MF_04', 'MOD_SUI_BRIDGE_COMMITTEE', 'FN_SUI_BRIDGE_EXECUTE', 'CONTAINS_FUNCTION'),
('E_MF_05', 'MOD_SCALLOP_SPOOL', 'FN_SCALLOP_STAKE', 'CONTAINS_FUNCTION'),
('E_MF_06', 'MOD_BUCKET_BUCK', 'FN_BUCKET_LIQUIDATE', 'CONTAINS_FUNCTION');

-- Edge 4: edge_function_finding
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_edge_function_finding` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  relation STRING
);
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_edge_function_finding` VALUES
('E_FF_01', 'FN_CETUS_CHECKED_SHLW', 'FIND_CETUS_SHLW', 'AFFLICTED_BY'),
('E_FF_02', 'FN_SUI_BRIDGE_EXECUTE', 'FIND_BRIDGE_REPLAY', 'AFFLICTED_BY'),
('E_FF_03', 'FN_SUILEND_REPAY_FLASH', 'FIND_SUILEND_FLASH', 'AFFLICTED_BY'),
('E_FF_04', 'FN_SCALLOP_STAKE', 'FIND_SCALLOP_LEAK', 'AFFLICTED_BY'),
('E_FF_05', 'FN_BUCKET_LIQUIDATE', 'FIND_BUCKET_COLLISION', 'AFFLICTED_BY');

-- Edge 5: edge_finding_cve
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_edge_finding_cve` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  relation STRING
);
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_edge_finding_cve` VALUES
('E_FC_01', 'FIND_CETUS_SHLW', 'CVE_2025_CETUS_01', 'CATALOGED_AS'),
('E_FC_02', 'FIND_BRIDGE_REPLAY', 'CVE_2024_SUI_BRIDGE', 'CATALOGED_AS'),
('E_FC_03', 'FIND_SCALLOP_LEAK', 'CVE_2024_SCALLOP_01', 'CATALOGED_AS');

-- Edge 6: edge_function_proof
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_edge_function_proof` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  relation STRING
);
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_edge_function_proof` VALUES
('E_FP_01', 'FN_CETUS_CHECKED_SHLW', 'NODE_PROOF_CETUS', 'VERIFIED_BY'),
('E_FP_02', 'FN_SUI_BRIDGE_EXECUTE', 'NODE_PROOF_BRIDGE', 'VERIFIED_BY'),
('E_FP_03', 'FN_SUILEND_REPAY_FLASH', 'NODE_PROOF_SUILEND', 'VERIFIED_BY');

-- Edge 7: edge_incident_protocol
CREATE OR REPLACE TABLE `shadow-511912.shadow_asi_arch.canonical_edge_incident_protocol` (
  edge_id STRING NOT NULL,
  src_node_id STRING NOT NULL,
  dst_node_id STRING NOT NULL,
  relation STRING
);
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_edge_incident_protocol` VALUES
('E_IP_01', 'INCIDENT_CETUS', 'PROTO_CETUS', 'EXPLOITED_PROTOCOL');


-- 4. Property Graph Compilation: canonical_12node_context_graph
CREATE OR REPLACE PROPERTY GRAPH `shadow-511912.shadow_asi_arch.canonical_12node_context_graph`
  NODE TABLES (
    `shadow-511912.shadow_asi_arch.canonical_asset_nodes` AS AssetNode
      KEY (node_id)
      LABEL AssetNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_module_nodes` AS ModuleNode
      KEY (node_id)
      LABEL ModuleNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_function_nodes` AS FunctionNode
      KEY (node_id)
      LABEL FunctionNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_wallet_nodes` AS WalletNode
      KEY (node_id)
      LABEL WalletNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_protocol_nodes` AS ProtocolNode
      KEY (node_id)
      LABEL ProtocolNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_finding_nodes` AS FindingNode
      KEY (node_id)
      LABEL FindingNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_cve_nodes` AS CveNode
      KEY (node_id)
      LABEL CveNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_test_run_nodes` AS TestRunNode
      KEY (node_id)
      LABEL TestRunNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_proof_result_nodes` AS ProofResultNode
      KEY (node_id)
      LABEL ProofResultNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_tool_call_nodes` AS ToolCallNode
      KEY (node_id)
      LABEL ToolCallNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_deployment_nodes` AS DeploymentNode
      KEY (node_id)
      LABEL DeploymentNode PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_incident_nodes` AS IncidentNode
      KEY (node_id)
      LABEL IncidentNode PROPERTIES ALL COLUMNS
  )
  EDGE TABLES (
    `shadow-511912.shadow_asi_arch.canonical_edge_asset_module` AS AssetModuleEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES AssetNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES ModuleNode (node_id)
      LABEL AssetModule PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_edge_protocol_module` AS ProtocolModuleEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES ProtocolNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES ModuleNode (node_id)
      LABEL ProtocolModule PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_edge_module_function` AS ModuleFunctionEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES ModuleNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES FunctionNode (node_id)
      LABEL ModuleFunction PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_edge_function_finding` AS FunctionFindingEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES FunctionNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES FindingNode (node_id)
      LABEL FunctionFinding PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_edge_finding_cve` AS FindingCveEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES FindingNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES CveNode (node_id)
      LABEL FindingCve PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_edge_function_proof` AS FunctionProofEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES FunctionNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES ProofResultNode (node_id)
      LABEL FunctionProof PROPERTIES ALL COLUMNS,
    `shadow-511912.shadow_asi_arch.canonical_edge_incident_protocol` AS IncidentProtocolEdge
      KEY (edge_id)
      SOURCE KEY (src_node_id) REFERENCES IncidentNode (node_id)
      DESTINATION KEY (dst_node_id) REFERENCES ProtocolNode (node_id)
      LABEL IncidentProtocol PROPERTIES ALL COLUMNS
  );
