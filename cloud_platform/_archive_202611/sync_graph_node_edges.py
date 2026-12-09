import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")

# 1. Insert seed modules if missing
modules_sql = """
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_module_nodes` (node_id, package_id, module_name, is_verified, has_hot_potatoes, bytecode_hash, created_at)
SELECT node_id, package_id, module_name, is_verified, has_hot_potatoes, bytecode_hash, CURRENT_TIMESTAMP()
FROM UNNEST([
  STRUCT('MOD_CETUS_INTEGER_MATE' AS node_id, '0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb' AS package_id, 'integer_mate' AS module_name, TRUE AS is_verified, FALSE AS has_hot_potatoes, 'hash_cetus_im_8a9f' AS bytecode_hash),
  STRUCT('MOD_CETUS_POOL', '0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb', 'pool', TRUE, TRUE, 'hash_cetus_pool_4b21'),
  STRUCT('MOD_SUILEND_LENDING_MARKET', '0x2bf398eb32fb7729f64bf778b7a9fb7f0cff657062f6be4e38e658097d8b5aa0', 'lending_market', TRUE, TRUE, 'hash_suilend_lm_7e12'),
  STRUCT('MOD_SUI_BRIDGE_COMMITTEE', '0x000000000000000000000000000000000000000000000000000000000000000b', 'bridge_committee', TRUE, FALSE, 'hash_sui_bridge_bc_9c44'),
  STRUCT('MOD_SCALLOP_SPOOL', '0xefe170ec0be4d762196bededd7a0623d6071800497464da5605ad600982141ad', 'spool', TRUE, FALSE, 'hash_scallop_spool_11a8'),
  STRUCT('MOD_BUCKET_BUCK', '0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2', 'buck', TRUE, TRUE, 'hash_bucket_buck_55dd'),
  STRUCT('MOD_NAVI_PRIME_POOL', '0xnavi_prime_pkg', 'lending_pool', TRUE, TRUE, 'hash_navi_pool'),
  STRUCT('MOD_NAVI_PRIME_FLASH', '0xnavi_prime_pkg', 'flashloan', TRUE, TRUE, 'hash_navi_flash'),
  STRUCT('MOD_NAVI_PRIME_ROUTER', '0xnavi_prime_pkg', 'oracle_router', TRUE, FALSE, 'hash_navi_router'),
  STRUCT('MOD_HAEDAL_STAKING', '0xhaedal_pkg', 'staking', TRUE, FALSE, 'hash_haedal_stake'),
  STRUCT('MOD_DEEPBOOK_ORDERBOOK', '0xdee9', 'orderbook', TRUE, TRUE, 'hash_deepbook_ob')
])
WHERE node_id NOT IN (SELECT node_id FROM `shadow-511912.shadow_asi_arch.canonical_module_nodes`);
"""
client.query(modules_sql).result()
print("[+] Seed modules synchronized.")

# 2. Insert seed functions if missing
functions_sql = """
INSERT INTO `shadow-511912.shadow_asi_arch.canonical_function_nodes` (node_id, module_id, function_name, visibility, is_entry, takes_mut_state, created_at)
SELECT node_id, module_id, function_name, visibility, is_entry, takes_mut_state, CURRENT_TIMESTAMP()
FROM UNNEST([
  STRUCT('FN_CETUS_CHECKED_SHLW' AS node_id, 'MOD_CETUS_INTEGER_MATE' AS module_id, 'checked_shlw' AS function_name, 'public' AS visibility, FALSE AS is_entry, FALSE AS takes_mut_state),
  STRUCT('FN_CETUS_SWAP', 'MOD_CETUS_POOL', 'swap', 'public_entry', TRUE, TRUE),
  STRUCT('FN_SUILEND_REPAY_FLASH', 'MOD_SUILEND_LENDING_MARKET', 'repay_flash_loan', 'public_entry', TRUE, TRUE),
  STRUCT('FN_SUI_BRIDGE_EXECUTE', 'MOD_SUI_BRIDGE_COMMITTEE', 'execute_message', 'public_entry', TRUE, TRUE),
  STRUCT('FN_SCALLOP_STAKE', 'MOD_SCALLOP_SPOOL', 'stake', 'public_entry', TRUE, TRUE),
  STRUCT('FN_BUCKET_LIQUIDATE', 'MOD_BUCKET_BUCK', 'liquidate_bottles', 'public_entry', TRUE, TRUE),
  STRUCT('FN_NAVI_CROSS_MARGIN_BORROW', 'MOD_NAVI_PRIME_POOL', 'borrow', 'public_entry', TRUE, TRUE),
  STRUCT('FN_NAVI_FLASH_LOAN', 'MOD_NAVI_PRIME_FLASH', 'flashloan', 'public_entry', TRUE, TRUE),
  STRUCT('FN_NAVI_ORACLE_GET_PRICE', 'MOD_NAVI_PRIME_ROUTER', 'get_price', 'public', FALSE, FALSE),
  STRUCT('FN_HAEDAL_MINT_HASUI', 'MOD_HAEDAL_STAKING', 'mint_hasui', 'public_entry', TRUE, TRUE),
  STRUCT('FN_DEEPBOOK_CANCEL_ORDER', 'MOD_DEEPBOOK_ORDERBOOK', 'cancel_order', 'public_entry', TRUE, TRUE)
])
WHERE node_id NOT IN (SELECT node_id FROM `shadow-511912.shadow_asi_arch.canonical_function_nodes`);
"""
client.query(functions_sql).result()
print("[+] Seed functions synchronized.")
