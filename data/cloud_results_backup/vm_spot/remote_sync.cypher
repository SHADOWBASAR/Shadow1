CREATE CONSTRAINT cpg_node_id_unique IF NOT EXISTS FOR (c:CpgNode) REQUIRE c.node_id IS UNIQUE;
CREATE CONSTRAINT taint_flow_id_unique IF NOT EXISTS FOR (t:TaintFlow) REQUIRE t.flow_id IS UNIQUE;
CREATE CONSTRAINT verified_bounty_id_unique IF NOT EXISTS FOR (b:VerifiedBounty) REQUIRE b.bounty_id IS UNIQUE;
MERGE (n:CpgNode {node_id: 'CPG_TYPE_CROSS_MARGIN_POOL'}) SET n += {node_id: 'CPG_TYPE_CROSS_MARGIN_POOL', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'cross_margin_pool', node_type: 'TYPE_STRUCT_DEF', code_snippet: 'public struct CrossMarginPool<phantom T> has key { id: UID, reserve: Balance<T>, total_debt: u64, total_shares: u64, is_isolated: bool, liquidation_threshold_bps: u64 }', ast_type: 'StructDef', type_signature: 'CrossMarginPool<phantom T> has key', is_entry: 'False', visibility: 'public', line_number: '20', metadata: '{"abilities": ["key"], "is_shared": true, "hot_path": true}'};
MERGE (n:CpgNode {node_id: 'CPG_TYPE_OBLIGATION'}) SET n += {node_id: 'CPG_TYPE_OBLIGATION', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'cross_margin_pool', node_type: 'TYPE_STRUCT_DEF', code_snippet: 'public struct Obligation has key, store { id: UID, owner: address, collateral_amount: u64, borrowed_debt: u64, risk_weight: u64, last_update_epoch: u64 }', ast_type: 'StructDef', type_signature: 'Obligation has key, store', is_entry: 'False', visibility: 'public', line_number: '29', metadata: '{"abilities": ["key", "store"], "is_shared": false}'};
MERGE (n:CpgNode {node_id: 'CPG_TYPE_FLASH_RECEIPT'}) SET n += {node_id: 'CPG_TYPE_FLASH_RECEIPT', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'cross_margin_pool', node_type: 'TYPE_HOT_POTATO', code_snippet: 'public struct FlashReceipt<phantom T> { pool_id: ID, borrow_amount: u64, fee_amount: u64 }', ast_type: 'StructDef', type_signature: 'FlashReceipt<phantom T>', is_entry: 'False', visibility: 'public', line_number: '40', metadata: '{"abilities": [], "hot_potato": true, "linear_unpack_required": true}'};
MERGE (n:CpgNode {node_id: 'CPG_TYPE_DUAL_ORACLE_ROUTER'}) SET n += {node_id: 'CPG_TYPE_DUAL_ORACLE_ROUTER', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::oracle_router', function_name: 'oracle_router', node_type: 'TYPE_STRUCT_DEF', code_snippet: 'public struct DualOracleRouter has key { id: UID, max_confidence_bps: u64, max_staleness_sec: u64, is_supra_active: bool }', ast_type: 'StructDef', type_signature: 'DualOracleRouter has key', is_entry: 'False', visibility: 'public', line_number: '154', metadata: '{"abilities": ["key"], "is_shared": true}'};
MERGE (n:CpgNode {node_id: 'CPG_TYPE_PRICE_FEED'}) SET n += {node_id: 'CPG_TYPE_PRICE_FEED', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::oracle_router', function_name: 'oracle_router', node_type: 'TYPE_STRUCT_DEF', code_snippet: 'public struct PriceFeed has copy, drop, store { price: u64, confidence: u64, timestamp_sec: u64 }', ast_type: 'StructDef', type_signature: 'PriceFeed has copy, drop, store', is_entry: 'False', visibility: 'public', line_number: '161', metadata: '{"abilities": ["copy", "drop", "store"]}'};
MERGE (n:CpgNode {node_id: 'CPG_FN_DEPOSIT_COLLATERAL'}) SET n += {node_id: 'CPG_FN_DEPOSIT_COLLATERAL', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'deposit_collateral', node_type: 'FUNCTION_ENTRY', code_snippet: 'public fun deposit_collateral<T>(pool: &mut CrossMarginPool<T>, obligation: &mut Obligation, deposit_coin: Coin<T>, _ctx: &mut TxContext)', ast_type: 'FunctionDef', type_signature: 'fun<T>(&mut CrossMarginPool<T>, &mut Obligation, Coin<T>, &mut TxContext)', is_entry: 'True', visibility: 'public', line_number: '54', metadata: '{"mutates": ["pool.reserve", "obligation.collateral_amount"], "defect_target": "A1_UNCHECKED_RETURN_VALUE"}'};
MERGE (n:CpgNode {node_id: 'CPG_FN_BORROW'}) SET n += {node_id: 'CPG_FN_BORROW', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'borrow', node_type: 'FUNCTION_ENTRY', code_snippet: 'public fun borrow<T>(pool: &mut CrossMarginPool<T>, obligation: &mut Obligation, borrow_amount: u64, ctx: &mut TxContext): Coin<T>', ast_type: 'FunctionDef', type_signature: 'fun<T>(&mut CrossMarginPool<T>, &mut Obligation, u64, &mut TxContext): Coin<T>', is_entry: 'True', visibility: 'public', line_number: '66', metadata: '{"mutates": ["obligation.borrowed_debt", "pool.total_debt", "pool.reserve"]}'};
MERGE (n:CpgNode {node_id: 'CPG_FN_FLASH_LOAN'}) SET n += {node_id: 'CPG_FN_FLASH_LOAN', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'flash_loan', node_type: 'FUNCTION_ENTRY', code_snippet: 'public fun flash_loan<T>(pool: &mut CrossMarginPool<T>, amount: u64, ctx: &mut TxContext): (Coin<T>, FlashReceipt<T>)', ast_type: 'FunctionDef', type_signature: 'fun<T>(&mut CrossMarginPool<T>, u64, &mut TxContext): (Coin<T>, FlashReceipt<T>)', is_entry: 'True', visibility: 'public', line_number: '83', metadata: '{"instantiates": "FlashReceipt<T>", "fee_bps": 9}'};
MERGE (n:CpgNode {node_id: 'CPG_FN_REPAY_FLASH_LOAN'}) SET n += {node_id: 'CPG_FN_REPAY_FLASH_LOAN', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'repay_flash_loan', node_type: 'FUNCTION_ENTRY', code_snippet: 'public fun repay_flash_loan<T>(pool: &mut CrossMarginPool<T>, repay_coin: Coin<T>, receipt: FlashReceipt<T>)', ast_type: 'FunctionDef', type_signature: 'fun<T>(&mut CrossMarginPool<T>, Coin<T>, FlashReceipt<T>)', is_entry: 'True', visibility: 'public', line_number: '101', metadata: '{"unpacks": "FlashReceipt<T>", "defect_target": "A1_UNCHECKED_RETURN_VALUE"}'};
MERGE (n:CpgNode {node_id: 'CPG_FN_GET_DUAL_ORACLE_PRICE'}) SET n += {node_id: 'CPG_FN_GET_DUAL_ORACLE_PRICE', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::oracle_router', function_name: 'get_dual_oracle_price', node_type: 'FUNCTION_ENTRY', code_snippet: 'public fun get_dual_oracle_price(router: &DualOracleRouter, pyth_feed: PriceFeed, supra_feed: PriceFeed, current_time_sec: u64): u64', ast_type: 'FunctionDef', type_signature: 'fun(&DualOracleRouter, PriceFeed, PriceFeed, u64): u64', is_entry: 'False', visibility: 'public', line_number: '167', metadata: '{"defect_target": "C1_ORACLE_INTERVAL_UNCHECKED"}'};
MERGE (n:CpgNode {node_id: 'CPG_STMT_DEPOSIT_BALANCE_JOIN'}) SET n += {node_id: 'CPG_STMT_DEPOSIT_BALANCE_JOIN', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'deposit_collateral', node_type: 'CALL_SITE_UNCHECKED_RETURN', code_snippet: 'balance::join(&mut pool.reserve, bal);', ast_type: 'CallExpr', type_signature: 'sui::balance::join<T>(&mut Balance<T>, Balance<T>): u64', is_entry: 'False', visibility: 'internal', line_number: '62', metadata: '{"ignored_return_type": "u64", "taint_sink": true}'};
MERGE (n:CpgNode {node_id: 'CPG_STMT_REPAY_BALANCE_JOIN'}) SET n += {node_id: 'CPG_STMT_REPAY_BALANCE_JOIN', protocol_name: 'NAVI_Prime', module_id: '0xnavi_prime::cross_margin_pool', function_name: 'repay_flash_loan', node_type: 'CALL_SITE_UNCHECKED_RETURN', code_snippet: 'balance::join(&mut pool.reserve, repay_bal);', ast_type: 'CallExpr', type_signature: 'sui::balance::join<T>(&mut Balance<T>, Balance<T>): u64', is_entry: 'False', visibility: 'internal', line_number: '113', metadata: '{"ignored_return_type": "u64", "taint_sink": true}'};

        MATCH (s:CpgNode {node_id: 'CPG_FN_DEPOSIT_COLLATERAL'}), (t:CpgNode {node_id: 'CPG_STMT_DEPOSIT_BALANCE_JOIN'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_DEPOSIT_CALLS_JOIN'}]->(t)
        SET r.edge_type = 'CALLS', r.variable_name = 'bal';
        

        MATCH (s:CpgNode {node_id: 'CPG_FN_REPAY_FLASH_LOAN'}), (t:CpgNode {node_id: 'CPG_STMT_REPAY_BALANCE_JOIN'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_REPAY_CALLS_JOIN'}]->(t)
        SET r.edge_type = 'CALLS', r.variable_name = 'repay_bal';
        

        MATCH (s:CpgNode {node_id: 'CPG_FN_FLASH_LOAN'}), (t:CpgNode {node_id: 'CPG_TYPE_FLASH_RECEIPT'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_FLASH_INSTANTIATES_RECEIPT'}]->(t)
        SET r.edge_type = 'INSTANTIATES_HOT_POTATO', r.variable_name = 'receipt';
        

        MATCH (s:CpgNode {node_id: 'CPG_FN_REPAY_FLASH_LOAN'}), (t:CpgNode {node_id: 'CPG_TYPE_FLASH_RECEIPT'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_REPAY_UNPACKS_RECEIPT'}]->(t)
        SET r.edge_type = 'UNPACKS_HOT_POTATO', r.variable_name = 'receipt';
        

        MATCH (s:CpgNode {node_id: 'CPG_FN_DEPOSIT_COLLATERAL'}), (t:CpgNode {node_id: 'CPG_TYPE_CROSS_MARGIN_POOL'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_DEPOSIT_ACQUIRES_POOL'}]->(t)
        SET r.edge_type = 'ACQUIRES_MUT', r.variable_name = 'pool';
        

        MATCH (s:CpgNode {node_id: 'CPG_FN_DEPOSIT_COLLATERAL'}), (t:CpgNode {node_id: 'CPG_TYPE_OBLIGATION'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_DEPOSIT_ACQUIRES_OBLIGATION'}]->(t)
        SET r.edge_type = 'ACQUIRES_MUT', r.variable_name = 'obligation';
        

        MATCH (s:CpgNode {node_id: 'CPG_FN_BORROW'}), (t:CpgNode {node_id: 'CPG_TYPE_CROSS_MARGIN_POOL'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_BORROW_ACQUIRES_POOL'}]->(t)
        SET r.edge_type = 'ACQUIRES_MUT', r.variable_name = 'pool';
        

        MATCH (s:CpgNode {node_id: 'CPG_FN_REPAY_FLASH_LOAN'}), (t:CpgNode {node_id: 'CPG_TYPE_CROSS_MARGIN_POOL'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_REPAY_ACQUIRES_POOL'}]->(t)
        SET r.edge_type = 'ACQUIRES_MUT', r.variable_name = 'pool';
        

        MATCH (s:CpgNode {node_id: 'CPG_FN_GET_DUAL_ORACLE_PRICE'}), (t:CpgNode {node_id: 'CPG_TYPE_PRICE_FEED'})
        MERGE (s)-[r:CPG_EDGE {edge_id: 'CPG_EDGE_ROUTER_READS_PRICE_FEED'}]->(t)
        SET r.edge_type = 'READS', r.variable_name = 'pyth_feed';
        

        MERGE (tf:TaintFlow {flow_id: 'TAINT-FLOW-NAVI-001-UNCHECKED-DEPOSIT-JOIN'})
        SET tf.taint_channel = 'AMOUNT', tf.defect_class = 'A1_UNCHECKED_RETURN_VALUE', tf.severity = 'CRITICAL';
        WITH tf
        MATCH (s:CpgNode {node_id: 'CPG_FN_DEPOSIT_COLLATERAL'}), (t:CpgNode {node_id: 'CPG_STMT_DEPOSIT_BALANCE_JOIN'})
        MERGE (s)-[:TAINT_SOURCE_OF]->(tf)
        MERGE (tf)-[:TAINT_SINKS_INTO]->(t);
        

        MERGE (tf:TaintFlow {flow_id: 'TAINT-FLOW-NAVI-002-UNCHECKED-REPAY-JOIN'})
        SET tf.taint_channel = 'AMOUNT', tf.defect_class = 'A1_UNCHECKED_RETURN_VALUE', tf.severity = 'CRITICAL';
        WITH tf
        MATCH (s:CpgNode {node_id: 'CPG_FN_REPAY_FLASH_LOAN'}), (t:CpgNode {node_id: 'CPG_STMT_REPAY_BALANCE_JOIN'})
        MERGE (s)-[:TAINT_SOURCE_OF]->(tf)
        MERGE (tf)-[:TAINT_SINKS_INTO]->(t);
        

        MERGE (tf:TaintFlow {flow_id: 'TAINT-FLOW-NAVI-003-ORACLE-CONFIDENCE-DRIFT'})
        SET tf.taint_channel = 'TIME', tf.defect_class = 'C1_ORACLE_INTERVAL_UNCHECKED', tf.severity = 'HIGH';
        WITH tf
        MATCH (s:CpgNode {node_id: 'CPG_TYPE_PRICE_FEED'}), (t:CpgNode {node_id: 'CPG_FN_GET_DUAL_ORACLE_PRICE'})
        MERGE (s)-[:TAINT_SOURCE_OF]->(tf)
        MERGE (tf)-[:TAINT_SINKS_INTO]->(t);
        

        MERGE (tf:TaintFlow {flow_id: 'TAINT-FLOW-CROSS-PROTO-004-CASCADE'})
        SET tf.taint_channel = 'CrossProtocolBridge', tf.defect_class = 'A1_CETUS_SHLW x D1_HOT_POTATO x E1_ORACLE_LAG', tf.severity = 'CRITICAL';
        WITH tf
        MATCH (s:CpgNode {node_id: 'CPG_FN_FLASH_LOAN'}), (t:CpgNode {node_id: 'CPG_FN_REPAY_FLASH_LOAN'})
        MERGE (s)-[:TAINT_SOURCE_OF]->(tf)
        MERGE (tf)-[:TAINT_SINKS_INTO]->(t);
        
RETURN count(*) AS synced;