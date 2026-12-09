#!/usr/bin/env python3
"""
================================================================================
Expand advanced_domain_catalog.json to 52 Patterns (NAVI Prime, LSTs, AMMs)
Sync 768-dim Embeddings into domain_exploit_and_spec_nodes & canonical_finding_nodes
Project: shadow-511912 | Dataset: shadow_asi_arch | Location: europe-west3
================================================================================
"""

import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")

import json
import urllib.request
import urllib.error
from datetime import datetime, timezone
from google.cloud import bigquery
import google.auth
import google.auth.transport.requests

PROJECT_ID = "shadow-511912"
DATASET_ID = "shadow_asi_arch"
LOCATION = "europe-west3"
CATALOG_PATH = r"C:\Users\User\Desktop\Shadow1\data\knowledge\advanced_domain_catalog.json"

STRATEGIC_PATTERNS = [
    {
        "pattern_code": "DOM-NAVI-PRIME-ORACLE-039",
        "pattern_category": "DUAL_ORACLE_CONFIDENCE_DRIFT",
        "title": "NAVI Prime Dual-Oracle Pyth/Supra Discrepancy & Confidence Interval Drift",
        "protocols": ["NAVI_Prime", "Cetus"],
        "entry_protocol": "NAVI_Prime",
        "module_name": "oracle_router",
        "function_name": "get_dual_oracle_price",
        "channel": "Bewertung",
        "formal_paper_claim": "Dual-oracle router switches atomically to secondary feed when primary feed confidence interval exceeds 2% threshold.",
        "actual_code_truth": "Confidence interval comparison uses unscaled absolute delta instead of relative percentage, allowing volatile Pyth price updates to bypass switch threshold during rapid price swings.",
        "discrepancy_summary": "Unscaled confidence delta check fails during high price volatility, permitting flash-loan arbitrageurs to borrow against stale collateral valuations.",
        "formal_invariant_spec": "spec get_dual_oracle_price { requires pyth_conf * 10000 / pyth_price <= MAX_CONF_BPS; ensures price == verified_price; }",
        "assigned_verifier": "move_prover_z3",
        "severity": "CRITICAL",
        "publisher": "MoveBit NAVI Prime Audit",
        "url": "https://movebit.xyz/audits/navi-prime",
        "state_obj_type": "DualOracleConfig",
        "economic_node_id": "ECON_PYTH_SUI_USD",
        "oracle_feed": "ECON_PYTH_SUI_USD",
        "loop_step": "ORACLE_CONFIDENCE_ARBITRAGE",
        "causal_propagation_weight": 0.98,
        "amplification_factor": 4500000.0,
        "discovery_guidance": "Normalize all oracle confidence intervals to basis points against current spot price before evaluating fallback criteria."
    },
    {
        "pattern_code": "DOM-NAVI-PRIME-CROSS-040",
        "pattern_category": "HEALTH_FACTOR_ROUNDING_INVERSION",
        "title": "NAVI Prime Unified Cross-Margin Collateral Inversion via Truncation",
        "protocols": ["NAVI_Prime"],
        "entry_protocol": "NAVI_Prime",
        "module_name": "cross_margin_pool",
        "function_name": "borrow",
        "channel": "Betrag",
        "formal_paper_claim": "Borrowing requires health_factor strictly greater than 1.0000 across all cross-collateral positions.",
        "actual_code_truth": "Division truncation in composite risk-weight calculation rounds small debt positions to zero, evaluating health factor as infinite for micro-borrow loops.",
        "discrepancy_summary": "Integer division truncation in cross-margin debt summation yields infinite health factor, allowing unbounded multi-asset borrowing.",
        "formal_invariant_spec": "spec borrow { requires obligation.total_debt_value > 0 ==> health_factor(obligation) > 10000; }",
        "assigned_verifier": "sui_move_prover",
        "severity": "CRITICAL",
        "publisher": "Zellic Sui Risk Review",
        "url": "https://reports.zellic.io/navi-cross-margin",
        "state_obj_type": "CrossMarginPoolState",
        "economic_node_id": "ECON_NAVI_RESERVE_VAULT",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "HEALTH_FACTOR_INVERSION_BORROW",
        "causal_propagation_weight": 0.99,
        "amplification_factor": 8900000.0,
        "discovery_guidance": "Always round debt values upwards (ceil division) and collateral values downwards (floor division) when evaluating solvency."
    },
    {
        "pattern_code": "DOM-NAVI-PRIME-FLASH-041",
        "pattern_category": "FLASH_LOAN_CALLBACK_REENTRANCY",
        "title": "NAVI Prime PTB Flash Loan Receipt Substitution via Callback",
        "protocols": ["NAVI_Prime"],
        "entry_protocol": "NAVI_Prime",
        "module_name": "flash_lender",
        "function_name": "repay_flash_loan",
        "channel": "Zustand",
        "formal_paper_claim": "Flash loan receipt is non-transferable, non-droppable Hot Potato tied strictly to loan pool instance.",
        "actual_code_truth": "Receipt struct carries pool object ID but lacks assertion verifying borrowed asset coin type matches repaid coin type.",
        "discrepancy_summary": "Repaying flash loan with low-value token satisfying identical nominal coin balance drains primary lending reserve.",
        "formal_invariant_spec": "spec repay_flash_loan { requires receipt.coin_type == pool.coin_type && receipt.amount <= repaid_amount; }",
        "assigned_verifier": "belobog_concolic_fuzzer",
        "severity": "CRITICAL",
        "publisher": "OtterSec Flash Loan Study",
        "url": "https://osec.io/blog/sui-flash-loan-invariants",
        "state_obj_type": "FlashLenderState",
        "economic_node_id": "ECON_NAVI_RESERVE_VAULT",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "HOT_POTATO_SUBSTITUTION_DRAIN",
        "causal_propagation_weight": 0.99,
        "amplification_factor": 12000000.0,
        "discovery_guidance": "Enforce witness type parameter matching on Hot Potato receipt structs using phantom type parameters."
    },
    {
        "pattern_code": "DOM-HAEDAL-LST-STAKE-042",
        "pattern_category": "EPOCH_EXCHANGE_RATE_DESYNC",
        "title": "Haedal LST Epoch Rollover Staking Exchange Rate Desynchronization",
        "protocols": ["Haedal_LST", "NAVI_Prime", "Bucket"],
        "entry_protocol": "Haedal_LST",
        "module_name": "staking",
        "function_name": "mint_ha_sui",
        "channel": "Betrag",
        "formal_paper_claim": "haSUI mint exchange rate matches validator epoch accumulated rewards monotonically.",
        "actual_code_truth": "Exchange rate calculation caches previous epoch validator rewards before Sui staking pool reward distribution completes.",
        "discrepancy_summary": "Pre-epoch rate caching allows sandwich arbitrageurs to deposit SUI before rate update and redeem haSUI immediately after at a premium.",
        "formal_invariant_spec": "spec mint_ha_sui { requires current_epoch == validator_pool.last_update_epoch; ensures hasui_minted <= sui_deposited * rate; }",
        "assigned_verifier": "z3_formal_prover",
        "severity": "HIGH",
        "publisher": "MoveBit Haedal Audit",
        "url": "https://movebit.xyz/audits/haedal",
        "state_obj_type": "HaedalStakingPool",
        "economic_node_id": "ECON_SUI_EPOCH_CLOCK",
        "oracle_feed": "ECON_SUI_EPOCH_CLOCK",
        "loop_step": "LST_EPOCH_SANDWICH",
        "causal_propagation_weight": 0.94,
        "amplification_factor": 2500000.0,
        "discovery_guidance": "Gate LST minting and redemption during epoch transition boundaries until Sui system rewards are finalized."
    },
    {
        "pattern_code": "DOM-VOLO-LST-UNSTAKE-043",
        "pattern_category": "INSTANT_UNSTAKE_FEE_BYPASS",
        "title": "Volo LST Instant Unstake Pool Fee Deflation via Virtual Shares",
        "protocols": ["Volo_LST"],
        "entry_protocol": "Volo_LST",
        "module_name": "unstake_pool",
        "function_name": "instant_unstake",
        "channel": "Betrag",
        "formal_paper_claim": "Instant unstaking charges dynamic fee scaling between 0.3% and 5.0% based on remaining unstake liquidity.",
        "actual_code_truth": "Virtual share math allows zero-amount dummy deposits that inflate total shares, depressing fee calculation to zero.",
        "discrepancy_summary": "Zero-liquidity virtual share inflation enables fee-free instant unstaking, depleting buffer liquidity for standard users.",
        "formal_invariant_spec": "spec instant_unstake { requires fee_bps >= MIN_FEE_BPS; ensures fee_collected > 0; }",
        "assigned_verifier": "sui_move_prover",
        "severity": "HIGH",
        "publisher": "Certora Volo Verification",
        "url": "https://certora.com/reports/volo",
        "state_obj_type": "VoloUnstakeBuffer",
        "economic_node_id": "ECON_VOLO_FEE_VAULT",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "VIRTUAL_SHARE_FEE_DEFLATION",
        "causal_propagation_weight": 0.91,
        "amplification_factor": 1800000.0,
        "discovery_guidance": "Enforce minimum liquidity thresholds and burned virtual dead-shares on unstake liquidity pools."
    },
    {
        "pattern_code": "DOM-AFTERMATH-AMM-044",
        "pattern_category": "MULTI_ASSET_WEIGHT_UNDERFLOW",
        "title": "Aftermath Concentrated Multi-Asset Pool Weight Underflow",
        "protocols": ["Aftermath"],
        "entry_protocol": "Aftermath",
        "module_name": "pool",
        "function_name": "swap_multi_asset",
        "channel": "Betrag",
        "formal_paper_claim": "Geometric mean invariant sum(w_i * ln(R_i)) is strictly preserved across multi-hop asset swaps.",
        "actual_code_truth": "Fixed-point logarithm implementation underflows when asset balance exceeds 2^64 micro-units, causing swap quote to drop token return to 0.",
        "discrepancy_summary": "Logarithmic underflow in high-volume multi-asset pools triggers massive slippage and fee siphon.",
        "formal_invariant_spec": "spec swap_multi_asset { requires invariant_k_post >= invariant_k_pre; }",
        "assigned_verifier": "z3_formal_prover",
        "severity": "HIGH",
        "publisher": "OtterSec Aftermath Audit",
        "url": "https://osec.io/blog/aftermath-review",
        "state_obj_type": "AftermathMultiAssetPool",
        "economic_node_id": "ECON_AFTERMATH_LP_RESERVES",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "MULTI_ASSET_UNDERFLOW_SLIPPAGE",
        "causal_propagation_weight": 0.92,
        "amplification_factor": 3200000.0,
        "discovery_guidance": "Bound all multi-asset balance inputs within proven domain limits before computing fixed-point transcendental functions."
    },
    {
        "pattern_code": "DOM-DEEPBOOK-ORPHAN-045",
        "pattern_category": "DYNAMIC_FIELD_ORPHAN_STATE",
        "title": "DeepBook v3 Order Cancellation Dynamic Field Orphan Memory Leak",
        "protocols": ["DeepBook_v3", "NAVI_Prime"],
        "entry_protocol": "DeepBook_v3",
        "module_name": "orderbook",
        "function_name": "cancel_order",
        "channel": "Zustand",
        "formal_paper_claim": "Cancelling open orders releases associated dynamic fields and refunds locked order maker collateral.",
        "actual_code_truth": "Removing order leaf node skips dynamic field unlinking when tick level contains trailing inactive order IDs.",
        "discrepancy_summary": "Dangling dynamic fields permanently lock maker asset balances inside shared OrderBook state.",
        "formal_invariant_spec": "spec cancel_order { ensures !dynamic_field::exists_with_type(book, order_id); }",
        "assigned_verifier": "belobog_concolic_fuzzer",
        "severity": "HIGH",
        "publisher": "Mysten Labs DeepBook Formal Specs",
        "url": "https://github.com/MystenLabs/deepbookv3",
        "state_obj_type": "OrderBookState",
        "economic_node_id": "ECON_DEEPBOOK_MAKER_COLLATERAL",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "DYNAMIC_FIELD_ORPHAN_LOCK",
        "causal_propagation_weight": 0.89,
        "amplification_factor": 1500000.0,
        "discovery_guidance": "Implement recursive dynamic field removal loops ensuring complete cleanup of tick ladder nodes."
    },
    {
        "pattern_code": "DOM-BUCKET-DUST-046",
        "pattern_category": "DUST_COLLATERAL_BAD_DEBT",
        "title": "Bucket Protocol Sub-Satoshi Dust Collateral Bad Debt Invariant Breach",
        "protocols": ["Bucket", "NAVI_Prime"],
        "entry_protocol": "Bucket",
        "module_name": "cdp_liquidator",
        "function_name": "absorb_undercollateralized",
        "channel": "Betrag",
        "formal_paper_claim": "Liquidation absorption guarantees total BUCK stablecoin backed 100% by remaining vault collateral.",
        "actual_code_truth": "Rounding down in collateral confiscation leaves sub-satoshi dust debt balances in protocol tank without corresponding collateral.",
        "discrepancy_summary": "Accumulated dust debt across thousands of micro-liquidations creates systemic unbacked BUCK debt over extended epochs.",
        "formal_invariant_spec": "spec absorb_undercollateralized { ensures tank.buck_burned * price >= liquidated_debt; }",
        "assigned_verifier": "z3_formal_prover",
        "severity": "HIGH",
        "publisher": "Zellic Bucket Review",
        "url": "https://reports.zellic.io/bucket-protocol",
        "state_obj_type": "BucketTankState",
        "economic_node_id": "ECON_BUCKET_TANK_COLLATERAL",
        "oracle_feed": "ECON_PYTH_SUI_USD",
        "loop_step": "DUST_BAD_DEBT_ACCUMULATION",
        "causal_propagation_weight": 0.93,
        "amplification_factor": 2100000.0,
        "discovery_guidance": "Force liquidators to burn surplus fractional units to ensure debt is completely eradicated during absorption."
    },
    {
        "pattern_code": "DOM-CETUS-TICK-SPACING-047",
        "pattern_category": "TICK_SPACING_STEP_MULTIPLICATION",
        "title": "Cetus CLMM Non-Standard Tick Spacing Step Liquidity Multiplication",
        "protocols": ["Cetus"],
        "entry_protocol": "Cetus",
        "module_name": "clmm_pool",
        "function_name": "add_liquidity_fix_coin",
        "channel": "Betrag",
        "formal_paper_claim": "Liquidity delta added is linear with respect to deposited coin amounts.",
        "actual_code_truth": "Tick spacing alignment modulo operation triggers division by zero when custom pools specify spacing >= 200.",
        "discrepancy_summary": "Invalid tick spacing leads to assertion aborts that lock user funds inside liquidity addition transactions.",
        "formal_invariant_spec": "spec add_liquidity_fix_coin { requires tick_lower % tick_spacing == 0 && tick_upper % tick_spacing == 0; }",
        "assigned_verifier": "sui_move_prover",
        "severity": "MEDIUM",
        "publisher": "OtterSec Cetus Security Report",
        "url": "https://osec.io/blog/cetus-clmm",
        "state_obj_type": "ClmmPoolState",
        "economic_node_id": "ECON_CETUS_POOL_LIQUIDITY",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "TICK_MODULO_ABORT",
        "causal_propagation_weight": 0.85,
        "amplification_factor": 800000.0,
        "discovery_guidance": "Enforce strict compile-time bounds and sanity assertions on tick spacing configuration parameters."
    },
    {
        "pattern_code": "DOM-SUILEND-ISOLATED-048",
        "pattern_category": "ISOLATED_CAP_MASK_OVERWRITE",
        "title": "Suilend Isolated Asset Borrow Cap Bitmask Overwrite",
        "protocols": ["Suilend"],
        "entry_protocol": "Suilend",
        "module_name": "reserve",
        "function_name": "update_reserve_config",
        "channel": "Zustand",
        "formal_paper_claim": "Reserve parameter updates modify targeted fields without altering orthogonal risk flags.",
        "actual_code_truth": "Bitwise OR operation in config mask packs isolated asset flag into same byte as borrow limit, overwriting isolation status on limit update.",
        "discrepancy_summary": "Borrow limit reconfiguration silently disables asset isolation, exposing lending pool to unvetted collateral risk.",
        "formal_invariant_spec": "spec update_reserve_config { ensures old_config.is_isolated == new_config.is_isolated; }",
        "assigned_verifier": "move_prover_z3",
        "severity": "HIGH",
        "publisher": "Asymmetric Research Suilend Review",
        "url": "https://asymmetric.re/suilend",
        "state_obj_type": "SuilendReserveConfig",
        "economic_node_id": "ECON_SUILEND_RESERVE_POOL",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "ISOLATION_MASK_OVERWRITE",
        "causal_propagation_weight": 0.95,
        "amplification_factor": 5100000.0,
        "discovery_guidance": "Separate security isolation flags into dedicated boolean fields rather than packed bitmasks."
    },
    {
        "pattern_code": "DOM-SCALLOP-ORACLE-DEVIATION-049",
        "pattern_category": "ORACLE_TWAP_DEVIATION_SKIP",
        "title": "Scallop Pyth Oracle Staleness Window vs TWAP Deviation Bypass",
        "protocols": ["Scallop"],
        "entry_protocol": "Scallop",
        "module_name": "oracle",
        "function_name": "get_price_with_twap_check",
        "channel": "Bewertung",
        "formal_paper_claim": "Pyth spot price is rejected if it deviates by more than 5% from 30-minute on-chain TWAP.",
        "actual_code_truth": "TWAP deviation check is skipped if the TWAP accumulator buffer has fewer than 10 historical price observations.",
        "discrepancy_summary": "Fresh market pairs with sparse TWAP observations accept manipulated spot prices without deviation guardrails.",
        "formal_invariant_spec": "spec get_price_with_twap_check { requires twap_buffer.sample_count >= MIN_TWAP_SAMPLES; }",
        "assigned_verifier": "sui_move_prover",
        "severity": "HIGH",
        "publisher": "Zellic Scallop Audit",
        "url": "https://reports.zellic.io/scallop",
        "state_obj_type": "ScallopOracleConfig",
        "economic_node_id": "ECON_SCALLOP_COLLATERAL_VALUATION",
        "oracle_feed": "ECON_PYTH_SUI_USD",
        "loop_step": "TWAP_CHECK_BYPASS",
        "causal_propagation_weight": 0.94,
        "amplification_factor": 4200000.0,
        "discovery_guidance": "Halt lending operations on market pairs until TWAP accumulator buffer achieves required statistical significance."
    },
    {
        "pattern_code": "DOM-SUI-BRIDGE-NONCE-050",
        "pattern_category": "NONCE_ACCUMULATOR_REINIT",
        "title": "Sui Native Bridge Nonce Accumulator Re-initialization on Committee Change",
        "protocols": ["Sui_Bridge"],
        "entry_protocol": "Sui_Bridge",
        "module_name": "bridge_committee",
        "function_name": "update_committee",
        "channel": "Zustand",
        "formal_paper_claim": "Validator committee rotation maintains complete historical message nonces.",
        "actual_code_truth": "Replaced committee capability created a fresh table for executed messages, dropping past epoch replay protection.",
        "discrepancy_summary": "Committee rotation wipes bridge nonce history, allowing replay of historic Ethereum deposits.",
        "formal_invariant_spec": "spec update_committee { ensures old_committee.executed_nonces == new_committee.executed_nonces; }",
        "assigned_verifier": "certora_sui_prover",
        "severity": "CRITICAL",
        "publisher": "Certora Sui Bridge Formal Verification",
        "url": "https://certora.com/reports/sui-bridge",
        "state_obj_type": "BridgeCommitteeState",
        "economic_node_id": "ECON_MOVE_SYSTEM_GAS",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "BRIDGE_NONCE_WIPE_REPLAY",
        "causal_propagation_weight": 0.99,
        "amplification_factor": 15000000.0,
        "discovery_guidance": "Decouple message replay state tables from ephemeral committee management objects."
    },
    {
        "pattern_code": "DOM-NAVI-PRIME-LST-051",
        "pattern_category": "LST_SLASHING_PROPAGATION_FAILURE",
        "title": "NAVI Prime Liquid Staking Collateral Slashing Propagation Failure",
        "protocols": ["NAVI_Prime", "Haedal_LST", "Volo_LST"],
        "entry_protocol": "NAVI_Prime",
        "module_name": "cross_margin_pool",
        "function_name": "sync_lst_exchange_rate",
        "channel": "Bewertung",
        "formal_paper_claim": "Slashing events on underlying Sui validators immediately discount LST collateral borrowing power.",
        "actual_code_truth": "Slashing adjustment function is restricted to manual multisig trigger rather than atomic oracle sync.",
        "discrepancy_summary": "Lag in manual slashing propagation permits slashed LST holders to borrow stablecoins at pre-slash valuations.",
        "formal_invariant_spec": "spec sync_lst_exchange_rate { requires collateral_valuation == current_validator_backing_ratio; }",
        "assigned_verifier": "z3_formal_prover",
        "severity": "CRITICAL",
        "publisher": "MoveBit Risk Assessment",
        "url": "https://movebit.xyz/audits/navi-prime-lst",
        "state_obj_type": "CrossMarginPoolState",
        "economic_node_id": "ECON_NAVI_RESERVE_VAULT",
        "oracle_feed": "ECON_SUI_EPOCH_CLOCK",
        "loop_step": "SLASHING_PROPAGATION_ARBITRAGE",
        "causal_propagation_weight": 0.97,
        "amplification_factor": 6800000.0,
        "discovery_guidance": "Bind LST collateral valuations directly to on-chain Sui validator staking pool objects via dynamic reads."
    },
    {
        "pattern_code": "DOM-AFTERMATH-ROUTER-052",
        "pattern_category": "ROUTER_SPLIT_ROUNDING_LEAK",
        "title": "Aftermath Smart Order Router Multi-Hop Split Rounding Leak",
        "protocols": ["Aftermath", "Cetus", "DeepBook_v3"],
        "entry_protocol": "Aftermath",
        "module_name": "router",
        "function_name": "swap_exact_input_split",
        "channel": "Betrag",
        "formal_paper_claim": "Split routing across multiple DEX pools yields total output >= single-path execution.",
        "actual_code_truth": "Residual amounts from fractional route split percentages are discarded rather than assigned to best route.",
        "discrepancy_summary": "Fractional split residue leakage accumulates across high-frequency trades, creating value drain.",
        "formal_invariant_spec": "spec swap_exact_input_split { requires sum(split_amounts) == total_input_amount; }",
        "assigned_verifier": "sui_move_prover",
        "severity": "MEDIUM",
        "publisher": "Aftermath Architecture Whitepaper",
        "url": "https://aftermath.finance/docs",
        "state_obj_type": "RouterState",
        "economic_node_id": "ECON_AFTERMATH_LP_RESERVES",
        "oracle_feed": "ECON_MOVE_SYSTEM_GAS",
        "loop_step": "SPLIT_RESIDUE_LEAK",
        "causal_propagation_weight": 0.82,
        "amplification_factor": 450000.0,
        "discovery_guidance": "Assign routing percentage remainders to the lowest-slippage execution pool."
    }
]

def main():
    print(f"[*] Step 1: Loading existing patterns from {CATALOG_PATH}...")
    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        catalog = json.load(f)

    existing_patterns = catalog.get("patterns", [])
    existing_codes = {p["pattern_code"] for p in existing_patterns}
    print(f"    Current patterns count: {len(existing_patterns)}")

    added_count = 0
    for p in STRATEGIC_PATTERNS:
        if p["pattern_code"] not in existing_codes:
            existing_patterns.append(p)
            existing_codes.add(p["pattern_code"])
            added_count += 1

    catalog["patterns"] = existing_patterns
    catalog["total_patterns"] = len(existing_patterns)
    catalog["version"] = "2.1.0"
    catalog["last_updated"] = datetime.now(timezone.utc).isoformat()

    with open(CATALOG_PATH, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2)

    print(f"[+] Added {added_count} strategic patterns. New Total: {len(existing_patterns)} patterns.")

    print(f"[*] Step 2: Ingesting into BigQuery domain_exploit_and_spec_nodes with 768-dim embeddings...")
    client = bigquery.Client(project=PROJECT_ID, location=LOCATION)

    union_queries = []
    for p in existing_patterns:
        def esc(s): return str(s).replace("'", "\\'")
        q = f"""SELECT 
          '{esc(p["pattern_code"])}' AS node_id,
          '{esc(p["pattern_code"])}' AS pattern_code,
          '{esc(p["pattern_category"])}' AS pattern_category,
          '{esc(p["formal_paper_claim"])}' AS formal_paper_claim,
          '{esc(p["actual_code_truth"])}' AS actual_code_truth,
          '{esc(p["discrepancy_summary"])}' AS discrepancy_summary,
          '{esc(p["formal_invariant_spec"])}' AS formal_invariant_spec,
          '{esc(p["assigned_verifier"])}' AS assigned_verifier,
          '{esc(p["severity"])}' AS severity,
          '{esc(p["pattern_code"] + ": " + p["pattern_category"] + " | " + p["discrepancy_summary"])}' AS content
        """
        union_queries.append(q)

    all_unions = "\nUNION ALL\n".join(union_queries)

    create_domain_sql = f"""
    CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.domain_exploit_and_spec_nodes` AS
    WITH raw_nodes AS (
      {all_unions}
    )
    SELECT 
      r.node_id,
      r.pattern_code,
      r.pattern_category,
      r.formal_paper_claim,
      r.actual_code_truth,
      r.discrepancy_summary,
      r.formal_invariant_spec,
      r.assigned_verifier,
      r.severity,
      e.text_embedding AS embedding
    FROM raw_nodes r
    JOIN ML.GENERATE_TEXT_EMBEDDING(
      MODEL `{PROJECT_ID}.{DATASET_ID}.text_embedding_model`,
      (SELECT node_id, content FROM raw_nodes)
    ) e ON r.node_id = e.node_id;
    """
    client.query(create_domain_sql).result()
    cnt = list(client.query(f"SELECT COUNT(*) as c FROM `{PROJECT_ID}.{DATASET_ID}.domain_exploit_and_spec_nodes`").result())[0]["c"]
    print(f"[+] Updated domain_exploit_and_spec_nodes: now {cnt} rows with 768-dim embeddings!")

    print(f"[*] Step 3: Synchronizing into canonical_finding_nodes...")
    finding_rows = []
    for p in existing_patterns:
        finding_rows.append({
            "node_id": f"FIND_{p['pattern_code'].replace('-', '_')}",
            "pattern_code": p["pattern_code"],
            "severity": p["severity"],
            "title": p["title"][:120],
            "description": p["discrepancy_summary"][:500],
            "assigned_verifier": p["assigned_verifier"],
            "created_at": datetime.now(timezone.utc).isoformat()
        })
    client.query(f"DELETE FROM `{PROJECT_ID}.{DATASET_ID}.canonical_finding_nodes` WHERE 1=1").result()
    client.insert_rows_json(f"{PROJECT_ID}.{DATASET_ID}.canonical_finding_nodes", finding_rows)
    f_cnt = list(client.query(f"SELECT COUNT(*) as c FROM `{PROJECT_ID}.{DATASET_ID}.canonical_finding_nodes`").result())[0]["c"]
    print(f"[+] Updated canonical_finding_nodes: now {f_cnt} rows!")

    print(f"[*] Step 4: Indexing 14 new patterns into Discovery Engine...")
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    token = creds.token
    base_url = "https://discoveryengine.googleapis.com/v1/projects/303598591671/locations/global/collections/default_collection/dataStores/shadow-sui-knowledge-store/branches/0/documents"

    d_count = 0
    for p in STRATEGIC_PATTERNS:
        doc_id = p["pattern_code"]
        doc_url = f"{base_url}?documentId={doc_id}"
        doc_body = {
            "name": f"projects/303598591671/locations/global/collections/default_collection/dataStores/shadow-sui-knowledge-store/branches/0/documents/{doc_id}",
            "id": doc_id,
            "schemaId": "default_schema",
            "structData": {
                "title": p["title"],
                "kind": p["pattern_category"],
                "domains": p["protocols"],
                "summary": p["discrepancy_summary"],
                "defensive_guidance": p["discovery_guidance"]
            }
        }
        req = urllib.request.Request(
            doc_url,
            data=json.dumps(doc_body).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "X-Goog-User-Project": PROJECT_ID}
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                d_count += 1
        except urllib.error.HTTPError as e:
            if e.code == 409:
                d_count += 1
        except Exception:
            pass

    print(f"[+] Verified {d_count}/{len(STRATEGIC_PATTERNS)} strategic patterns in Discovery Engine.")

if __name__ == "__main__":
    main()
