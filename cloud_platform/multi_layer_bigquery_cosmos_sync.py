"""Project SHADOW — Multi-Layer Data Separation & Sync: Google BigQuery & Azure Cosmos DB.

Separates and synchronizes 6 architectural data layers:
- Layer 1: Program AST & Bytecode (Revela, Tree-sitter, Move modules, visibility)
- Layer 2: State & Shared Objects (Sui Shared/Owned Objects, Dynamic Fields, Hot Potatoes, AdminCap)
- Layer 3: Economic & Oracle Feeds (Pyth, Switchboard, Supra, xOracle, Q64.64 fixed-point)
- Layer 4: Temporal Accumulation Drift (5 windows: 1_tx, 10_tx, 1_epoch, 7_epochs, 30_epochs)
- Layer 5: Domain Knowledge & Audits (OtterSec, Zellic, MoveBit, Cetus, NAVI, Suilend, 768-dim embeddings)
- Layer 6: Framework Verdicts & Proofs (Z3 SMT counterexamples, Belobog concolic traces, PARALLAX fork)
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COSMOS_MIRROR_DIR = PROJECT_ROOT / "data" / "cosmos_mirror"
COSMOS_MIRROR_DIR.mkdir(parents=True, exist_ok=True)

# Try imports
try:
    from google.cloud import bigquery
    HAVE_BIGQUERY = True
except ImportError:
    HAVE_BIGQUERY = False

try:
    from azure.cosmos import CosmosClient, PartitionKey
    HAVE_COSMOS = True
except ImportError:
    HAVE_COSMOS = False


# ==============================================================================
# SECTION 1: SEED DATA ACROSS ALL 6 ARCHITECTURAL LAYERS
# ==============================================================================

LAYER1_PROGRAMS = [
    {
        "node_id": "PROG_CETUS_CHECKED_SHLW",
        "package_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        "module_name": "clmm_math",
        "function_name": "checked_shlw",
        "package_version": "v1.2.0",
        "visibility": "public",
        "is_entry": False,
        "revela_decompiled_ast": "fun checked_shlw(val: u256, shift: u8): u256 { let mask = 0xFFFFFFFFFFFFFFFF << 192; (val << shift) }",
        "treesitter_syntax_hash": "sha256_treesitter_cetus_clmm_math_checked_shlw",
        "bytecode_sha256": "cetus_math_bytecode_320_overflow_hash",
        "protocol_name": "Cetus_CLMM",
    },
    {
        "node_id": "PROG_NAVI_LIQUIDATE",
        "package_id": "0x83556835f147b3b963d1db47493404e54e8be",
        "module_name": "lending",
        "function_name": "liquidate",
        "package_version": "v18",
        "visibility": "public(package)",
        "is_entry": True,
        "revela_decompiled_ast": "entry fun liquidate(clock: &Clock, oracle: &PriceFeed, pool: &mut Pool, position: &mut Position) { ... }",
        "treesitter_syntax_hash": "sha256_treesitter_navi_lending_liquidate",
        "bytecode_sha256": "a7f920dbec30421e_navi_liquidate",
        "protocol_name": "NAVI_Prime",
    },
    {
        "node_id": "PROG_SCALLOP_FLASH_REPAY",
        "package_id": "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
        "module_name": "flash_loan",
        "function_name": "repay_flash_loan",
        "package_version": "v3",
        "visibility": "public",
        "is_entry": False,
        "revela_decompiled_ast": "fun repay_flash_loan(pool: &mut Pool, receipt: Receipt, payment: Coin<SUI>) { let Receipt { amount, fee } = receipt; ... }",
        "treesitter_syntax_hash": "sha256_treesitter_scallop_flash_loan_repay",
        "bytecode_sha256": "scallop_flash_repay_missing_pool_check_hash",
        "protocol_name": "Scallop",
    },
]

LAYER2_STATE_OBJECTS = [
    {
        "object_id": "0xbb3eb2688b1670984920849201582049182049",
        "protocol_name": "NAVI_Prime",
        "object_type": "SharedObject",
        "type_tag": "navi::reserve::Reserve<USDC>",
        "version": 18,
        "is_consensus_shared": True,
        "is_dynamic_field": False,
        "has_hot_potato_receipt": False,
        "has_admin_cap": False,
        "belobog_pool_ref": "POOL_NAVI_RESERVE_USDC",
        "lock_contention_ms": 142.5,
    },
    {
        "object_id": "0xc0ffee4219803128904128904182904128904128",
        "protocol_name": "Cetus_CLMM",
        "object_type": "SharedObject",
        "type_tag": "cetus::pool::Pool<SUI, USDC>",
        "version": 42,
        "is_consensus_shared": True,
        "is_dynamic_field": True,
        "has_hot_potato_receipt": False,
        "has_admin_cap": False,
        "belobog_pool_ref": "POOL_CETUS_SUI_USDC",
        "lock_contention_ms": 310.2,
    },
    {
        "object_id": "0xpotato9999999999999999999999999999999999",
        "protocol_name": "Scallop",
        "object_type": "HotPotatoReceipt",
        "type_tag": "scallop::flash_loan::Receipt",
        "version": 1,
        "is_consensus_shared": False,
        "is_dynamic_field": False,
        "has_hot_potato_receipt": True,
        "has_admin_cap": False,
        "belobog_pool_ref": "RECEIPT_HOT_POTATO_CROSS_POOL",
        "lock_contention_ms": 0.0,
    },
]

LAYER3_ECONOMIC_FEEDS = [
    {
        "feed_id": "ECON_ORACLE_PYTH_SUI_USD",
        "protocol_name": "NAVI_Prime",
        "oracle_provider": "Pyth_Network",
        "base_asset": "SUI",
        "quote_asset": "USD",
        "spot_price_usd": 2.15,
        "oracle_price_usd": 2.20,
        "observed_lag_seconds": 25.0,
        "max_staleness_threshold_seconds": 15.0,
        "fixed_point_scaling": "Q64.64",
        "reserve_utilization_pct": 88.4,
    },
    {
        "feed_id": "ECON_POOL_CETUS_SUI_USDC",
        "protocol_name": "Cetus_CLMM",
        "oracle_provider": "Cetus_CLMM_Spot",
        "base_asset": "SUI",
        "quote_asset": "USDC",
        "spot_price_usd": 2.14,
        "oracle_price_usd": 2.14,
        "observed_lag_seconds": 0.5,
        "max_staleness_threshold_seconds": 5.0,
        "fixed_point_scaling": "Q64.64",
        "reserve_utilization_pct": 72.1,
    },
]

LAYER4_TEMPORAL_DRIFT = [
    {
        "window_id": "WIN_1_TX_HOT",
        "temporal_window": "1_tx",
        "epoch_id": 482,
        "metric_e_anom": 0.945,
        "metric_d_rounding": 1,
        "metric_r_bad_debt": 99999.0,
        "metric_c_loop": 0.88,
        "metric_share_drift": 0.052,
        "metric_reserve_delta": 2450.0,
        "alert_severity": "CRITICAL",
    },
    {
        "window_id": "WIN_1_EPOCH_MACRO",
        "temporal_window": "1_epoch",
        "epoch_id": 482,
        "metric_e_anom": 0.720,
        "metric_d_rounding": 1420,
        "metric_r_bad_debt": 1450200.0,
        "metric_c_loop": 0.65,
        "metric_share_drift": 0.038,
        "metric_reserve_delta": 182000.0,
        "alert_severity": "HIGH",
    },
]

LAYER5_DOMAIN_KNOWLEDGE = [
    {
        "finding_id": "DOM-CETUS-SHLW-001",
        "authority": "Cetus Protocol $223M Exploit Post-Mortem",
        "protocol_name": "Cetus",
        "pattern_code": "DOM-CETUS-002",
        "severity": "CRITICAL",
        "formal_claim": "Concentrated liquidity tick math guarantees shifts exceeding 256 bits safely abort.",
        "actual_code_truth": "Bitmask checked_shlw allowed inputs with upper bits non-zero to silently wrap to 1 token deposit forging shares.",
        "discrepancy_summary": "Faulty bitmask comparison allows silent u256 overflow during tick liquidity math, forging shares.",
        "embedding": [0.0329, -0.0112, -0.0368, 0.0531, 0.0195, -0.0852, 0.0815, -0.0260],
    },
    {
        "finding_id": "DOM-NAVI-ORACLE-001",
        "authority": "Zellic / OtterSec Sui Move Security Reports",
        "protocol_name": "NAVI_Prime",
        "pattern_code": "DOM-NAVI-001",
        "severity": "CRITICAL",
        "formal_claim": "Documentation claims oracle freshness check strictly bounded before liquidation eligibility.",
        "actual_code_truth": "Stale oracle (>15s lag) combined with partial close-factor leaves residual debt < 100,000 MIST permanently unliquidatable.",
        "discrepancy_summary": "Oracle lag and dust close-factor bypass leaves unliquidatable bad debt on protocol reserves.",
        "embedding": [0.0412, -0.0210, -0.0154, 0.0682, 0.0234, -0.0712, 0.0921, -0.0189],
    },
]

LAYER6_VERDICTS_AND_PROOFS = [
    {
        "proof_id": "PROOF-Z3-CETUS-002",
        "framework_name": "Z3_SMT_BitVector_Solver",
        "target_protocol": "Cetus_CLMM",
        "defect_class": "ARITHMETIC_BITSHIFT_OVERFLOW",
        "theorem_name": "checked_shlw Q64.64 U256 Truncation",
        "is_sat": True,
        "verdict_status": "SAT_COUNTEREXAMPLE_FOUND",
        "counterexample_witness": {
            "input_val_hex": "0xffffffffffffffff000000000000000000000000000000000000000000000001",
            "shift": 64,
            "mathematical_bit_length": 320,
            "wrapped_u256_result": "0x10000000000000000",
        },
        "formal_spec": "spec checked_shlw { ensures (val <= (0x1 << (256 - shift))) || aborts_if true; }",
        "fork_reproduced": True,
        "verification_duration_ms": 21.65,
    },
    {
        "proof_id": "PROOF-Z3-E1-F2-F1-001",
        "framework_name": "Z3_SMT_Real_and_Int_Solver",
        "target_protocol": "NAVI_Prime / Suilend / Bucket",
        "defect_class": "E1_F2_F1",
        "theorem_name": "Pyth Oracle Lag + Liquidation Dust Bad-Debt Insolvency",
        "is_sat": True,
        "verdict_status": "SAT_COUNTEREXAMPLE_FOUND",
        "counterexample_witness": {
            "oracle_lag_ms": 15001,
            "post_debt_dust_mist": 99999,
            "min_dust_threshold_mist": 100000,
            "solvency_breach": True,
        },
        "formal_spec": "spec liquidate { requires clock.timestamp_ms - oracle.publish_time <= max_staleness; ensures post_debt == 0 || post_debt >= min_dust_threshold; }",
        "fork_reproduced": True,
        "verification_duration_ms": 3.82,
    },
]


# ==============================================================================
# SECTION 2: BIGQUERY SCHEMA SETUP & SYNC
# ==============================================================================

def sync_bigquery_layers(project_id: str = "shadow-511912", dataset_id: str = "shadow_asi_arch") -> dict[str, Any]:
    """Ensures structured tables exist in BigQuery and populates seed rows."""
    if not HAVE_BIGQUERY:
        return {"status": "bigquery_library_missing"}

    client = bigquery.Client(project=project_id, location="europe-west3")
    bt = chr(96)

    table_definitions = {
        "layer1_program_ast_bytecode": f"""
        CREATE TABLE IF NOT EXISTS {bt}{project_id}.{dataset_id}.layer1_program_ast_bytecode{bt} (
            node_id STRING NOT NULL,
            package_id STRING NOT NULL,
            module_name STRING NOT NULL,
            function_name STRING NOT NULL,
            package_version STRING NOT NULL,
            visibility STRING NOT NULL,
            is_entry BOOL NOT NULL,
            revela_decompiled_ast STRING NOT NULL,
            treesitter_syntax_hash STRING NOT NULL,
            bytecode_sha256 STRING NOT NULL,
            protocol_name STRING NOT NULL
        );
        """,
        "layer2_state_and_shared_objects": f"""
        CREATE TABLE IF NOT EXISTS {bt}{project_id}.{dataset_id}.layer2_state_and_shared_objects{bt} (
            object_id STRING NOT NULL,
            protocol_name STRING NOT NULL,
            object_type STRING NOT NULL,
            type_tag STRING NOT NULL,
            version INT64 NOT NULL,
            is_consensus_shared BOOL NOT NULL,
            is_dynamic_field BOOL NOT NULL,
            has_hot_potato_receipt BOOL NOT NULL,
            has_admin_cap BOOL NOT NULL,
            belobog_pool_ref STRING NOT NULL,
            lock_contention_ms FLOAT64 NOT NULL
        );
        """,
        "layer3_economic_and_oracle_feeds": f"""
        CREATE TABLE IF NOT EXISTS {bt}{project_id}.{dataset_id}.layer3_economic_and_oracle_feeds{bt} (
            feed_id STRING NOT NULL,
            protocol_name STRING NOT NULL,
            oracle_provider STRING NOT NULL,
            base_asset STRING NOT NULL,
            quote_asset STRING NOT NULL,
            spot_price_usd FLOAT64 NOT NULL,
            oracle_price_usd FLOAT64 NOT NULL,
            observed_lag_seconds FLOAT64 NOT NULL,
            max_staleness_threshold_seconds FLOAT64 NOT NULL,
            fixed_point_scaling STRING NOT NULL,
            reserve_utilization_pct FLOAT64 NOT NULL
        );
        """,
        "layer4_temporal_accumulation_drift": f"""
        CREATE TABLE IF NOT EXISTS {bt}{project_id}.{dataset_id}.layer4_temporal_accumulation_drift{bt} (
            window_id STRING NOT NULL,
            temporal_window STRING NOT NULL,
            epoch_id INT64 NOT NULL,
            metric_e_anom FLOAT64 NOT NULL,
            metric_d_rounding INT64 NOT NULL,
            metric_r_bad_debt FLOAT64 NOT NULL,
            metric_c_loop FLOAT64 NOT NULL,
            metric_share_drift FLOAT64 NOT NULL,
            metric_reserve_delta FLOAT64 NOT NULL,
            alert_severity STRING NOT NULL
        );
        """,
        "layer5_domain_knowledge_and_audits": f"""
        CREATE TABLE IF NOT EXISTS {bt}{project_id}.{dataset_id}.layer5_domain_knowledge_and_audits{bt} (
            finding_id STRING NOT NULL,
            authority STRING NOT NULL,
            protocol_name STRING NOT NULL,
            pattern_code STRING NOT NULL,
            severity STRING NOT NULL,
            formal_claim STRING NOT NULL,
            actual_code_truth STRING NOT NULL,
            discrepancy_summary STRING NOT NULL,
            embedding ARRAY<FLOAT64>
        );
        """,
        "layer6_framework_verdicts_and_proofs": f"""
        CREATE TABLE IF NOT EXISTS {bt}{project_id}.{dataset_id}.layer6_framework_verdicts_and_proofs{bt} (
            proof_id STRING NOT NULL,
            framework_name STRING NOT NULL,
            target_protocol STRING NOT NULL,
            defect_class STRING NOT NULL,
            theorem_name STRING NOT NULL,
            is_sat BOOL NOT NULL,
            verdict_status STRING NOT NULL,
            counterexample_witness JSON NOT NULL,
            formal_spec STRING NOT NULL,
            fork_reproduced BOOL NOT NULL,
            verification_duration_ms FLOAT64 NOT NULL
        );
        """,
    }

    # Execute DDL
    created_tables = []
    for tname, ddl in table_definitions.items():
        job = client.query(ddl)
        job.result()
        created_tables.append(tname)

    # Insert / Replace rows cleanly
    data_map = {
        "layer1_program_ast_bytecode": LAYER1_PROGRAMS,
        "layer2_state_and_shared_objects": LAYER2_STATE_OBJECTS,
        "layer3_economic_and_oracle_feeds": LAYER3_ECONOMIC_FEEDS,
        "layer4_temporal_accumulation_drift": LAYER4_TEMPORAL_DRIFT,
        "layer5_domain_knowledge_and_audits": LAYER5_DOMAIN_KNOWLEDGE,
        "layer6_framework_verdicts_and_proofs": [
            {
                **row,
                "counterexample_witness": json.dumps(row["counterexample_witness"]),
            }
            for row in LAYER6_VERDICTS_AND_PROOFS
        ],
    }

    inserted_counts = {}
    for tname, rows in data_map.items():
        table_ref = f"{project_id}.{dataset_id}.{tname}"
        errors = client.insert_rows_json(table_ref, rows)
        if errors:
            inserted_counts[tname] = f"error: {errors}"
        else:
            inserted_counts[tname] = len(rows)

    return {
        "status": "bigquery_layers_synced",
        "project_id": project_id,
        "dataset_id": dataset_id,
        "location": "europe-west3",
        "tables": created_tables,
        "rows_inserted": inserted_counts,
    }


# ==============================================================================
# SECTION 3: COSMOS DB SYNC & LOCAL DETERMINISTIC MIRROR
# ==============================================================================

def sync_cosmos_and_local_mirror() -> dict[str, Any]:
    """Writes all 6 data layers to local deterministic Cosmos mirror and syncs to Azure Cosmos if endpoint configured."""
    all_layers = {
        "layer1_program_ast_bytecode": LAYER1_PROGRAMS,
        "layer2_state_and_shared_objects": LAYER2_STATE_OBJECTS,
        "layer3_economic_and_oracle_feeds": LAYER3_ECONOMIC_FEEDS,
        "layer4_temporal_accumulation_drift": LAYER4_TEMPORAL_DRIFT,
        "layer5_domain_knowledge_and_audits": LAYER5_DOMAIN_KNOWLEDGE,
        "layer6_framework_verdicts_and_proofs": LAYER6_VERDICTS_AND_PROOFS,
    }

    # Write local mirror JSON files
    local_files = []
    for layer_name, data in all_layers.items():
        file_path = COSMOS_MIRROR_DIR / f"{layer_name}.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        local_files.append(str(file_path))

    # Check for live Azure Cosmos DB
    cosmos_endpoint = os.getenv("AZURE_COSMOS_ENDPOINT")
    cosmos_key = os.getenv("AZURE_COSMOS_KEY")

    cosmos_status = "local_deterministic_mirror_only"
    if HAVE_COSMOS and cosmos_endpoint and cosmos_key:
        try:
            client = CosmosClient(cosmos_endpoint, credential=cosmos_key)
            db = client.create_database_if_not_exists("shadow-asi-arch-db")
            for layer_name, data in all_layers.items():
                container = db.create_container_if_not_exists(
                    id=layer_name,
                    partition_key=PartitionKey(path="/protocol_name" if "protocol_name" in data[0] else "/window_id")
                )
                for item in data:
                    item_copy = dict(item)
                    item_copy["id"] = item_copy.get("node_id") or item_copy.get("object_id") or item_copy.get("feed_id") or item_copy.get("window_id") or item_copy.get("finding_id") or item_copy.get("proof_id")
                    container.upsert_item(item_copy)
            cosmos_status = "synced_to_azure_cosmos_live"
        except Exception as e:
            cosmos_status = f"cosmos_live_sync_failed: {e}"

    return {
        "status": "completed",
        "cosmos_status": cosmos_status,
        "mirror_directory": str(COSMOS_MIRROR_DIR),
        "files_written": local_files,
        "layers_count": len(all_layers),
    }


def main():
    print("=== [1/2] Syncing BigQuery 6-Layer Architecture ===")
    bq_result = sync_bigquery_layers()
    print(json.dumps(bq_result, indent=2))

    print("\n=== [2/2] Syncing Cosmos DB & Local Deterministic Mirror ===")
    cosmos_result = sync_cosmos_and_local_mirror()
    print(json.dumps(cosmos_result, indent=2))


if __name__ == "__main__":
    main()
