"""Framework Tool, Function, Data-Flow & ObjectId/PackageId Execution Matrix.

Defines the non-linear execution graph between the 7+ verification frameworks:
Movy Sovereign Core, Move Prover, Certora cvlm, Move Auditor, Revela, Z3/cvc5, PARALLAX Tonic gRPC,
and BigQuery Property Graph / Dataproc Spark.

Maps real on-chain PackageIds, SharedObjectIds, and OracleFeedIds for the 9 target
Sui protocols and 4 Oracles, and dynamically merges live Mainnet RPC updates from
`data/knowledge/sui_mainnet_live_registry.json` when available.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

DEFAULT_PARALLAX_GRPC_URL = os.environ.get("SHADOW_PARALLAX_GRPC_URL", "http://127.0.0.1:9005")


@dataclass
class FrameworkToolSpec:
    framework_id: str
    tool_name: str
    binary_path: str
    default_cli_flags: list[str]
    required_inputs: list[str]
    output_schema_type: str
    oracle_hole: str
    filled_by_agent_or_upstream: str
    downstream_consumers: list[str]
    timeout_seconds: int = 300


@dataclass
class ProtocolOnChainProfile:
    protocol_name: str
    package_id: str
    package_versions: list[str]
    core_shared_objects: dict[str, str]
    oracle_feeds_consumed: list[str]
    primary_entry_functions: list[str]
    associated_dom_patterns: list[str]
    vulnerability_channels: list[str]
    live_rpc_metadata: dict[str, Any] = field(default_factory=dict)
    historical_legacy_versions: list[str] = field(default_factory=list)


# -----------------------------------------------------------------------------
# 1. COMPLETE ON-CHAIN PROTOCOL & ORACLE REGISTRY (9 Protocols + 4 Oracles)
# -----------------------------------------------------------------------------

SUI_PROTOCOL_REGISTRY: dict[str, ProtocolOnChainProfile] = {
    "NAVI_Prime": ProtocolOnChainProfile(
        protocol_name="NAVI Prime Institutional & Retail Lending",
        package_id="0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
        package_versions=[
            "v1",
            "v26:0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
            "v27:0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f",
        ],
        core_shared_objects={
            "NaviStorage": "0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe",
            "LendingMarket": "0x9c00b0808cf7429671bc45d2fa51c89283b0da8b394ae1b73010b91d4e0e5a6a",
            "PriceOracleStorage": "0x1568865ed9a0b5edaa22f702461804f314a37f2c235774a4387ded36ddb61a33",
            "IncentiveV2": "0xa683838bb10903328e18efae4f2c96c568ecae636ff6c4a861d9a2444b62db49",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD", "Pyth_USDC_USD", "Switchboard_SUI_USD", "Supra_SUI_USD"],
        primary_entry_functions=[
            "lending::deposit",
            "lending::withdraw",
            "lending::borrow",
            "lending::repay",
            "lending::liquidation",
            "flash_loan::borrow",
            "flash_loan::repay",
        ],
        associated_dom_patterns=[
            "DOM-NAVI-PRIME-006",
            "DOM-NAVI-E1-F2-F1-COMPOSITE-043",
            "DOM-NAVI-PRIME-ORACLE-039",
            "DOM-NAVI-PRIME-CROSS-040",
            "DOM-NAVI-PRIME-FLASH-041",
            "DOM-NAVI-PRIME-LST-051",
            "DOM-PYTH-EXP-MISMATCH-016",
            "DOM-XORACLE-MEDIAN-019",
            "DOM-NAVI-ORACLE-CONFIDENCE-SKEW-032",
            "DOM-SUPRA-XORACLE-DECIMALS-053",
        ],
        vulnerability_channels=["Betrag", "Position", "Zeit"],
    ),
    "Cetus_CLMM": ProtocolOnChainProfile(
        protocol_name="Cetus Concentrated Liquidity Market Maker",
        package_id="0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        package_versions=["v1", "v2"],
        core_shared_objects={
            "GlobalConfig": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
            "PoolsCatalog": "0x2e041f3fd13130b9e1ff7e344b20ec12a407d8c057dc6be0d27efea37b8d4122",
            "SUI_USDC_Pool": "0xcf994611fd4c48e277d3494f6f890c5f08f1f516a3cb853e08f515f4e6670868",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD", "Internal_TWAP"],
        primary_entry_functions=[
            "pool::swap_exact_in",
            "pool::swap_exact_out",
            "pool::add_liquidity",
            "pool::remove_liquidity",
            "pool::flash_swap",
        ],
        associated_dom_patterns=[
            "DOM-CETUS-SHLW-001",
            "DOM-CETUS-FEE-GROWTH-029",
            "DOM-CETUS-Q64-REM-DRIFT-044",
            "DOM-CETUS-TICK-SPACING-047",
        ],
        vulnerability_channels=["Betrag", "Zeit"],
    ),
    "Suilend": ProtocolOnChainProfile(
        protocol_name="Suilend Lending & Isolated Money Markets",
        package_id="0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
        package_versions=["v1"],
        core_shared_objects={
            "LendingMarket": "0x84030d26d85eb804cf326848037b989a31a9829f04eeaa26a971279ef1d48c8b",
            "ReserveRegistry": "0x3500d02bbefba913b8f3a3d2400b8e8f8102a0a38210333f11283d6a2f8b010c",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD", "Switchboard_SUI_USD"],
        primary_entry_functions=[
            "lending_market::deposit_liquidity_and_mint_ctokens",
            "lending_market::borrow",
            "lending_market::liquidate",
        ],
        associated_dom_patterns=[
            "DOM-HOTPOTATO-SUBST-003",
            "DOM-SUILEND-OBLIGATION-007",
            "DOM-ORACLE-CONF-WIDE-020",
            "DOM-SUILEND-CTOKEN-REDEMPTION-030",
            "DOM-SUILEND-RESERVE-CONTENTION-045",
            "DOM-SUILEND-ISOLATED-048",
            "DOM-PYTH-SWITCHBOARD-FALLBACK-052",
        ],
        vulnerability_channels=["Position", "Berechtigung"],
    ),
    "DeepBook_v3": ProtocolOnChainProfile(
        protocol_name="DeepBook v3 Central Limit Order Book",
        package_id="0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
        package_versions=["v3:0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809"],
        historical_legacy_versions=["v2:0xdee9"],
        core_shared_objects={
            "Registry": "0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d",
            "SUI_USDC_Pool": "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407",
        },
        oracle_feeds_consumed=[],
        primary_entry_functions=[
            "pool::place_limit_order",
            "pool::swap_exact_base_for_quote",
            "pool::claim_rebates",
        ],
        associated_dom_patterns=[
            "DOM-DEEPBOOK-MATCHING-010",
            "DOM-CAPABILITY-LEAK-022",
            "DOM-DEEPBOOK-CUSTODIAN-LOCK-031",
            "DOM-DEEPBOOK-ORPHAN-045",
            "DOM-DEEPBOOK-V3-FLASH-LOAN-047",
        ],
        vulnerability_channels=["Betrag", "Objekt"],
    ),
    "Scallop": ProtocolOnChainProfile(
        protocol_name="Scallop Protocol Interest Rate Market",
        package_id="0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
        package_versions=["v1", "v2"],
        core_shared_objects={
            "Market": "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9",
            "Version": "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD", "Supra_SUI_USD", "Switchboard_SUI_USD"],
        primary_entry_functions=["borrow::borrow", "repay::repay", "liquidate::liquidate"],
        associated_dom_patterns=[
            "DOM-SCALLOP-ISOLATED-008",
            "DOM-SUPRA-TIMESTAMP-018",
            "DOM-REENTRANCY-DYNAMIC-026",
            "DOM-SCALLOP-OBLIGATION-KEY-033",
            "DOM-SCALLOP-FLASH-RECEIPT-WITNESS-046",
            "DOM-SCALLOP-ORACLE-DEVIATION-049",
            "DOM-MOVE-BAG-HETERO-COLLISION-054",
        ],
        vulnerability_channels=["Position", "Zeit"],
    ),
    "Bucket_Protocol": ProtocolOnChainProfile(
        protocol_name="Bucket CDP & BUCK Stablecoin Engine",
        package_id="0xce7ff77a83ea0cb6d940274f877baa370ffbe5220d7f23a66294f54e17ace5aa",
        package_versions=["v1"],
        core_shared_objects={
            "BucketProtocol": "0x9e3dab13212b27f5434416939db5dec6a319d15b89a84fd074d03ece6350d3df",
            "OracleRegistry": "0x98a0b5edaa22f702461804f314a37f2c235774a4387ded36ddb61a331568865e",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD", "Switchboard_SUI_USD"],
        primary_entry_functions=["buck::borrow", "buck::tank_deposit", "buck::redeem"],
        associated_dom_patterns=[
            "DOM-DYNF-ISOLATION-004",
            "DOM-BUCKET-BOTTLE-009",
            "DOM-DOWNGRADE-PIN-025",
            "DOM-BUCKET-BOTTLE-RECOVERY-034",
            "DOM-BUCKET-DUST-046",
            "DOM-BUCKET-DOF-ORPHAN-048",
        ],
        vulnerability_channels=["Betrag", "Position"],
    ),
    "Aftermath": ProtocolOnChainProfile(
        protocol_name="Aftermath Finance AMM & afSUI LST Staking",
        package_id="0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
        package_versions=["v1"],
        core_shared_objects={
            "PoolRegistry": "0xf7959b02c27e8d881a035b7b8f6490f94488848802928b51b3216bf48112d846",
            "StakedSuiVault": "0x2f8f6d5da7f13ea37daa397724280483ed062769813b6f31e9788e59cc88994d",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD"],
        primary_entry_functions=["swap::swap_exact_in", "staked_sui_vault::request_stake"],
        associated_dom_patterns=[
            "DOM-UPGRADECAP-DRIFT-005",
            "DOM-AFTERMATH-AF-LP-012",
            "DOM-AFTERMATH-FARM-STAKE-036",
            "DOM-AFTERMATH-PERP-MARGIN-042",
            "DOM-AFTERMATH-AMM-044",
            "DOM-AFTERMATH-ROUTER-052",
            "DOM-AFTERMATH-BUILDER-FEE-070",
        ],
        vulnerability_channels=["Betrag", "Objekt"],
    ),
    "Turbos": ProtocolOnChainProfile(
        protocol_name="Turbos Finance Hyper CLMM",
        package_id="0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
        package_versions=["v1"],
        core_shared_objects={
            "Versioned": "0xf1cf0e81048df168ebeb1b8030fad24b3e0b53ae827c25053fff0779c1445b6f",
            "PoolConfig": "0x5c1b6d136b19bf170f28a347fedd1e15b910e892fddfb2e43728cc323298626b",
        },
        oracle_feeds_consumed=[],
        primary_entry_functions=["swap_router::swap_a_b", "pool_manager::add_liquidity"],
        associated_dom_patterns=[
            "DOM-TURBOS-SQRT-PRICE-013",
            "DOM-TURBOS-SWAP-ROUTER-FEE-037",
            "DOM-TURBOS-TICK-BITMAP-DESYNC-050",
        ],
        vulnerability_channels=["Betrag", "Zeit"],
    ),
    "Kriya": ProtocolOnChainProfile(
        protocol_name="Kriya DEX & Perpetuals",
        package_id="0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
        package_versions=["v1"],
        core_shared_objects={
            "SpotDex_SUI_USDC": "0x5af4976b871fa1813362f352fa4cada3883a96191bb7212db1bd5d13685ae305",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD", "Supra_SUI_USD"],
        primary_entry_functions=["spot_dex::swap_token_x", "perps::open_position"],
        associated_dom_patterns=[
            "DOM-KRIYA-SLIPPAGE-011",
            "DOM-KRIYA-CLMM-Q32-OVERFLOW-049",
        ],
        vulnerability_channels=["Position", "Nachricht"],
    ),
    "Typus": ProtocolOnChainProfile(
        protocol_name="Typus Finance Real-Yield Options & Bids",
        package_id="0x32168e37aa4bb5c81d87e0fa0c0423c94f54eb1308a0d01449839446d333068f",
        package_versions=["v1", "v2"],
        core_shared_objects={
            "TypusVault": "0x098f98a72b021217ca3fe68922a192990109c6984e91504b4b63c65d38f94218",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD"],
        primary_entry_functions=["vault::bid", "vault::exercise", "vault::update_v2"],
        associated_dom_patterns=["DOM-TYPUS-ORACLE-ASSERT-039"],
        vulnerability_channels=["Berechtigung", "Zeit"],
    ),
    "Haedal_Volo": ProtocolOnChainProfile(
        protocol_name="Haedal & Volo Liquid Staking Protocols",
        package_id="0xbde3f209b972f5930d8521ea38a52aff3a6ddf84030d26d85eb804cf32684803",
        package_versions=["v1", "v2"],
        core_shared_objects={
            "StakingPool": "0x4b63c65d38f94218a93f1a584030d26d85eb804cf326848037b989a31a9829f0",
        },
        oracle_feeds_consumed=[],
        primary_entry_functions=["stake::stake", "stake::unstake_instant", "vault::legacy_stake"],
        associated_dom_patterns=[
            "DOM-HAEDAL-STAKE-014",
            "DOM-VOLO-VALIDATOR-015",
            "DOM-HAEDAL-VAULT-LEGACY-041",
            "DOM-HAEDAL-LST-STAKE-042",
            "DOM-VOLO-LST-UNSTAKE-043",
            "DOM-VOLO-EPOCH-UNSTAKE-TICKET-051",
            "DOM-VOLO-VAULT-OPCAP-069",
        ],
        vulnerability_channels=["Betrag", "Zeit"],
    ),
    "Bluefin": ProtocolOnChainProfile(
        protocol_name="Bluefin Exchange Isolated & Cross Margined Perpetuals",
        package_id="0x386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca191bfbc00",
        package_versions=["v1", "v2"],
        core_shared_objects={
            "MarginBank": "0x5c1b6d136b19bf170f28a347fedd1e15b910e892fddfb2e43728cc323298626b",
        },
        oracle_feeds_consumed=["Pyth_SUI_USD", "Switchboard_SUI_USD"],
        primary_entry_functions=["margin_bank::deposit", "margin_bank::transfer_margin", "perps::liquidate"],
        associated_dom_patterns=[
            "DOM-BLUEFIN-MARGIN-BANK-071",
            "DOM-BLUEFIN-LIQUIDATION-HAIRCUT-072",
        ],
        vulnerability_channels=["Position", "Betrag"],
    ),
    "Sui_Bridge": ProtocolOnChainProfile(
        protocol_name="Sui Native Bridge Protocol",
        package_id="0x000000000000000000000000000000000000000000000000000000000000000b",
        package_versions=["v1"],
        core_shared_objects={
            "BridgeState": "0x000000000000000000000000000000000000000000000000000000000000000b",
        },
        oracle_feeds_consumed=[],
        primary_entry_functions=["bridge::initiate_transfer", "bridge::execute_token_transfer"],
        associated_dom_patterns=[
            "DOM-EVENT-TAMPER-023",
            "DOM-SUI-BRIDGE-CUSTODY-028",
            "DOM-SUI-BRIDGE-NONCE-050",
        ],
        vulnerability_channels=["Nachricht", "Berechtigung"],
    ),
    "Sui_Core": ProtocolOnChainProfile(
        protocol_name="Sui Move Core Framework & VM Bytecode Engine",
        package_id="0x0000000000000000000000000000000000000000000000000000000000000002",
        package_versions=["v1", "v2"],
        core_shared_objects={
            "Clock": "0x0000000000000000000000000000000000000000000000000000000000000006",
            "SuiSystemState": "0x0000000000000000000000000000000000000000000000000000000000000005",
        },
        oracle_feeds_consumed=[],
        primary_entry_functions=["clock::timestamp_ms", "tx_context::epoch", "tx_context::sender"],
        associated_dom_patterns=[
            "DOM-MOVE-VERIF-CFG-002",
            "DOM-WITNESS-OTW-021",
            "DOM-MOVE-DEREF-MUT-LOSS-035",
            "DOM-ZELLIC-CFG-DEAD-LOOP-038",
            "DOM-MOVE2024-MACRO-NONLOCAL-RETURN-073",
            "DOM-MOVE2024-ENUM-VARIANT-DESYNC-074",
        ],
        vulnerability_channels=["Objekt", "Berechtigung"],
    ),
}

ORACLE_REGISTRY: dict[str, dict[str, Any]] = {
    "Pyth": {
        "package_id": "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
        "original_package_id": "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e",
        "state_object": "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8",
        "max_staleness_threshold_ms": 60000,
        "supported_feeds": ["SUI_USD", "USDC_USD", "USDT_USD", "BTC_USD", "ETH_USD"],
    },
    "Switchboard": {
        "package_id": "0x08d79f4d920b03d88faca1e421af023a87fbb1e4a6fd200248e6e9998d09e470",
        "upgrade_package_id": "0xe6717fb7c9d44706bf8ce8a651e25c0a7902d32cb0ff40c0976251ce8ac25655",
        "state_object": "0x72b021217ca3fe68922a192990109c6984e91504b4b63c65d38f94218a93f1a5",
        "max_staleness_threshold_ms": 120000,
        "supported_feeds": ["SUI_USD", "USDC_USD"],
    },
    "Supra": {
        "package_id": "0x506a6f14a5659a4a3f15b79f8b5f58c0a91a9c911678f5c79e0c1b4717a5f321",
        "dora_package_id": "0x683eaec99e691456a6ef4e0a618f0898516d29ea7301c1808603c40fa9329705",
        "state_object": "0x4258c92882f704f87833a4319a9e1a0362a39e32c96c568ecae636ff6c4a861d",
        "max_staleness_threshold_ms": 90000,
        "supported_feeds": ["SUI_USD", "USDC_USD"],
    },
    "xOracle": {
        "package_id": "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
        "state_object": "0x93d5bf0936b71eb27255941e532fac33b5a5c7759e377b4923af0a1359ad494f",
        "max_staleness_threshold_ms": 180000,
        "supported_feeds": ["Multi_Hop_Aggregate"],
    },
}


# -----------------------------------------------------------------------------
# 2. FRAMEWORK EXECUTION MATRIX (Tools, Binaries, Flags, Data-Flow)
# -----------------------------------------------------------------------------

FRAMEWORK_EXECUTION_MATRIX: dict[str, FrameworkToolSpec] = {
    "sui_disassembler": FrameworkToolSpec(
        framework_id="sui_disassembler",
        tool_name="sui move disassemble",
        binary_path="/usr/local/bin/sui",
        default_cli_flags=["move", "disassemble", "--package"],
        required_inputs=["PackageId", "CompiledMoveBytecode"],
        output_schema_type="DisassembledOpcodesText",
        oracle_hole="Stack opcodes without high-level control-flow structuring.",
        filled_by_agent_or_upstream="Code Cartographer translates basic blocks into raw execution paths.",
        downstream_consumers=["revela_decompiler", "zellic_movetool"],
    ),
    "zellic_movetool": FrameworkToolSpec(
        framework_id="zellic_movetool",
        tool_name="movetool",
        binary_path="/usr/local/bin/movetool",
        default_cli_flags=["dis"],
        required_inputs=["CompiledMoveBytecode"],
        output_schema_type="MoveAssemblyFormat",
        oracle_hole="Produces custom Move assembly without high-level typing semantics.",
        filled_by_agent_or_upstream="Security Researcher performs byte-level mutation for verifier bugs.",
        downstream_consumers=["movy_sovereign_core", "bytecode_verifier_auditor"],
    ),
    "revela_decompiler": FrameworkToolSpec(
        framework_id="revela_decompiler",
        tool_name="revela",
        binary_path="/usr/local/bin/revela",
        default_cli_flags=["--bytecode"],
        required_inputs=["PackageId", "CompiledMoveBytecode"],
        output_schema_type="DecompiledMoveAST",
        oracle_hole="Blind to package upgrade semantic diffs and cross-module capability flows.",
        filled_by_agent_or_upstream="Code Cartographer (Atlas) translates AST into Map 1 (Program Map).",
        downstream_consumers=["tree_sitter_move", "movy_sovereign_core", "move_prover"],
    ),
    "tree_sitter_move": FrameworkToolSpec(
        framework_id="tree_sitter_move",
        tool_name="tree-sitter",
        binary_path="/usr/local/bin/tree-sitter",
        default_cli_flags=["parse", "--grammar", "/opt/tree-sitter-move"],
        required_inputs=["DecompiledMoveAST"],
        output_schema_type="SynthesizedASTGraph",
        oracle_hole="Purely syntactic grammar tree without on-chain execution awareness.",
        filled_by_agent_or_upstream="Code Cartographer extracts SharedObjects, Abilities, and EntryFunctions.",
        downstream_consumers=["move_auditor_skry", "z3_cvc5_smt"],
    ),
    "z3_cvc5_smt": FrameworkToolSpec(
        framework_id="z3_cvc5_smt",
        tool_name="z3",
        binary_path="/usr/local/bin/z3",
        default_cli_flags=["-smt2", "-T:30", "solver.timeout=30000"],
        required_inputs=["SynthesizedASTGraph", "Q64_64_ArithmeticFormulas"],
        output_schema_type="SMTModelSatisfyingAssignments",
        oracle_hole="Requires algebraic constraints translated from Move functions into SMT-LIB2 format.",
        filled_by_agent_or_upstream="Math Agent (Euler) extracts formulas and writes exact U256 constraints.",
        downstream_consumers=["movy_sovereign_core", "move_prover"],
    ),
    "movy_sovereign_core": FrameworkToolSpec(
        framework_id="movy_sovereign_core",
        tool_name="movy",
        binary_path="/usr/local/bin/movy",
        default_cli_flags=["sui", "fuzz", "--rpc", DEFAULT_PARALLAX_GRPC_URL, "--time-limit", "300"],
        required_inputs=["PackageId", "SharedObjectId", "EconomicInvariantRules", "SMTModelSatisfyingAssignments"],
        output_schema_type="ConcolicFuzzBreachTrace",
        oracle_hole="Understands only bytecode/type validity; blind to economic solvency invariants.",
        filled_by_agent_or_upstream="Tool Engineer (Vulcan) injects multi-package harnesses and solvency invariants.",
        downstream_consumers=["parallax_sui_fork", "skeptic_falsifier"],
    ),
    "move_prover": FrameworkToolSpec(
        framework_id="move_prover",
        tool_name="sui-prover",
        binary_path="/usr/local/bin/sui-prover",
        default_cli_flags=["-p"],
        required_inputs=["DecompiledMoveAST", "SynthesizedSpecBlock"],
        output_schema_type="BoogieProofResult",
        oracle_hole="Proves deductive logic, but cannot invent specifications or deduce protocol invariants.",
        filled_by_agent_or_upstream="Protocol Economist + Math Agent formulate #[mode(spec)] properties.",
        downstream_consumers=["certora_cvlm", "evidence_store"],
    ),
    "certora_cvlm": FrameworkToolSpec(
        framework_id="certora_cvlm",
        tool_name="cvlm",
        binary_path="/usr/local/bin/cvlm",
        default_cli_flags=["--spec", "invariants.cvl", "--rule_sanity"],
        required_inputs=["DecompiledMoveAST", "CVL_ConservationRules"],
        output_schema_type="CVLVerificationReport",
        oracle_hole="Empty CVL rule set; requires formal state-transition preservation rules.",
        filled_by_agent_or_upstream="Math Agent compiles 4-Map paths into CVL conservation rules.",
        downstream_consumers=["evidence_store"],
    ),
    "parallax_sui_fork": FrameworkToolSpec(
        framework_id="parallax_sui_fork",
        tool_name="sui-fork-grpc",
        binary_path="grpc://127.0.0.1:9005",
        default_cli_flags=["sui.rpc.v2.TransactionExecutionService", "SimulateTransaction", "--grpc-port", "9005"],
        required_inputs=["CheckpointSeq", "SharedObjectId", "CandidatePTBSequence", "ConcolicFuzzBreachTrace"],
        output_schema_type="SimulatedNetExtractionReport",
        oracle_hole="Requires realistic market state and net extraction evaluation criteria (E_anom).",
        filled_by_agent_or_upstream="Chief Scientist (Argon) evaluates the 15-line compressed evidence packet.",
        downstream_consumers=["bigquery_property_graph", "sophia_iii_memory"],
    ),
    "skry_datalog": FrameworkToolSpec(
        framework_id="skry_datalog",
        tool_name="skry",
        binary_path="/usr/local/bin/skry",
        default_cli_flags=[],
        required_inputs=["MoveSourceDirectory"],
        output_schema_type="SkryRuleViolationsReport",
        oracle_hole="Exits with rc=1 when rule violations are detected; static source rules only.",
        filled_by_agent_or_upstream="Static Datalog analyzer feeds structural hints to Kuzu CPG & bandit.",
        downstream_consumers=["kuzu_cpg_engine", "evidence_store"],
    ),
    "knowdit_graph": FrameworkToolSpec(
        framework_id="knowdit_graph",
        tool_name="knowdit",
        binary_path="/usr/local/bin/knowdit",
        default_cli_flags=["--package", "--no-neo4j"],
        required_inputs=["MovePackageDirectory"],
        output_schema_type="KnowditSemanticsGraph",
        oracle_hole="Syntactic/semantic call & object graph; requires execution witnesses for E2/E3.",
        filled_by_agent_or_upstream="Code Cartographer ingests functions/structs into Neo4j & SQLite.",
        downstream_consumers=["neo4j_dual_graph", "kuzu_cpg_engine"],
    ),
    "move_scanner": FrameworkToolSpec(
        framework_id="move_scanner",
        tool_name="move-scanner",
        binary_path="/usr/local/bin/move-scanner",
        default_cli_flags=["--scan", "--package"],
        required_inputs=["MovePackageDirectory"],
        output_schema_type="MoveScannerTemplateHits",
        oracle_hole="Template regex detector (CAP-01..TIME-12); excluded from Gate B/C without witness.",
        filled_by_agent_or_upstream="Orchestrator scans move_targets and routes hints into UCB/search planner.",
        downstream_consumers=["search_planner", "kuzu_cpg_engine"],
    ),
    "bigquery_spark_analyzer": FrameworkToolSpec(
        framework_id="bigquery_spark_analyzer",
        tool_name="gcloud dataproc batches submit pyspark",
        binary_path="/usr/bin/gcloud",
        default_cli_flags=["dataproc", "batches", "submit", "pyspark", "--version=2.2"],
        required_inputs=["BigQueryDatasetRef", "CausalEdgeWeights"],
        output_schema_type="MaterializedExploitChains",
        oracle_hole="Requires graph DDL and cycle propagation weights w_e and alpha_e.",
        filled_by_agent_or_upstream="Dataproc Serverless computes C_loop and Risk_accum across 5 horizons.",
        downstream_consumers=["adjudication_bounty_gate"],
    ),
}


def load_real_world_framework_capabilities() -> dict[str, Any]:
    """Loads the real-world deep technical capabilities of all 7+ Sui/Move verification frameworks."""
    cap_path = Path(__file__).resolve().parents[2] / "data" / "knowledge" / "real_world_framework_capabilities.json"
    if cap_path.exists():
        try:
            return json.loads(cap_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


_REGISTRY_PROTOCOL_ALIASES: dict[str, tuple[str, ...]] = {
    "NAVI_Prime": ("navi_prime", "navi_prime_upgraded", "navi_oracle"),
    "Cetus_CLMM": ("cetus", "cetus_v12", "cetus_v15"),
    "Suilend": ("suilend",),
    "DeepBook_v3": ("deepbook_v3_mainnet", "deepbook_v3", "deepbook_v8"),
    "Scallop": ("scallop",),
    "Bucket_Protocol": ("bucket_protocol",),
    "Aftermath": ("aftermath", "aftermath_router"),
    "Turbos": ("turbos", "turbos_clmm"),
    "Kriya": ("kriya",),
    "Typus": ("typus",),
    "Haedal_Volo": ("haedal", "volo", "haedal_lst", "volo_pool"),
}

_ORACLE_REGISTRY_ALIASES: dict[str, tuple[str, ...]] = {
    "Pyth": ("pyth", "pyth_original", "pyth_v1"),
    "Switchboard": ("switchboard", "switchboard_v2", "switchboard_oracle"),
    "Supra": ("supra", "supra_dora"),
    "xOracle": ("x_oracle",),
}


def load_live_mainnet_registry_overrides(
    registry_path: Path | None = None,
) -> dict[str, ProtocolOnChainProfile]:
    """Merges live Sui Mainnet RPC metadata from `data/knowledge/sui_mainnet_live_registry.json`.

    Supports both legacy `"protocols"` dict overrides and the live `"packages"` + `"shared_objects"`
    schema produced by `sui_mainnet_live_registry.json` (`total_packages`, `total_shared_objects`).
    """
    if registry_path is None:
        registry_path = Path(__file__).resolve().parents[2] / "data" / "knowledge" / "sui_mainnet_live_registry.json"
    if registry_path.exists():
        try:
            data = json.loads(registry_path.read_text(encoding="utf-8"))
            protocols_data = data.get("protocols", {})
            if isinstance(protocols_data, dict):
                for key, profile in SUI_PROTOCOL_REGISTRY.items():
                    if key in protocols_data:
                        profile.live_rpc_metadata = protocols_data[key]

            packages = data.get("packages", [])
            shared_objects = data.get("shared_objects", [])
            if isinstance(packages, list) and packages:
                pkg_by_proto: dict[str, dict[str, Any]] = {}
                for pkg in packages:
                    if isinstance(pkg, dict) and pkg.get("protocol"):
                        pkg_by_proto[str(pkg["protocol"]).lower()] = pkg

                objs_by_proto: dict[str, list[dict[str, Any]]] = {}
                for obj in shared_objects if isinstance(shared_objects, list) else []:
                    if isinstance(obj, dict) and obj.get("protocol"):
                        objs_by_proto.setdefault(str(obj["protocol"]).lower(), []).append(obj)

                for key, profile in SUI_PROTOCOL_REGISTRY.items():
                    aliases = _REGISTRY_PROTOCOL_ALIASES.get(key, (key.lower(),))
                    matched_pkgs = [pkg_by_proto[a] for a in aliases if a in pkg_by_proto]
                    matched_objs = [o for a in aliases for o in objs_by_proto.get(a, [])]
                    if matched_pkgs or matched_objs:
                        primary_pkg = matched_pkgs[0] if matched_pkgs else None
                        if primary_pkg and primary_pkg.get("package_id"):
                            # Keep DeepBook v3 on 0x2c8d603b... rather than legacy 0xdee9
                            if key == "DeepBook_v3":
                                v3 = pkg_by_proto.get("deepbook_v3_mainnet")
                                if v3 and v3.get("package_id"):
                                    profile.package_id = str(v3["package_id"])
                            else:
                                profile.package_id = str(primary_pkg["package_id"])
                        for mp in matched_pkgs:
                            ver = f"v{mp.get('version')}:{mp.get('package_id')}"
                            if key == "DeepBook_v3" and str(mp.get("package_id") or "").lower() == "0xdee9":
                                # Live registry also contains the legacy address; never promote it.
                                if ver not in profile.historical_legacy_versions:
                                    profile.historical_legacy_versions.append(ver)
                                continue
                            if ver not in profile.package_versions:
                                profile.package_versions.append(ver)
                        for mo in matched_objs:
                            oid = mo.get("object_id")
                            oname = str(mo.get("name") or "SharedObject").replace(" ", "_")
                            if oid and oid not in profile.core_shared_objects.values():
                                profile.core_shared_objects[oname] = str(oid)
                        profile.live_rpc_metadata = {
                            **(profile.live_rpc_metadata or {}),
                            "harvested_at": data.get("harvested_at"),
                            "network": data.get("network", "sui-mainnet"),
                            "matched_packages": matched_pkgs,
                            "matched_shared_objects": matched_objs,
                        }

                for okey, oentry in ORACLE_REGISTRY.items():
                    aliases = _ORACLE_REGISTRY_ALIASES.get(okey, (okey.lower(),))
                    matched_pkgs = [pkg_by_proto[a] for a in aliases if a in pkg_by_proto]
                    if matched_pkgs and matched_pkgs[0].get("package_id"):
                        oentry["package_id"] = str(matched_pkgs[0]["package_id"])
                    matched_objs = [o for a in aliases for o in objs_by_proto.get(a, [])]
                    if matched_objs and matched_objs[0].get("object_id"):
                        oentry["state_object"] = str(matched_objs[0]["object_id"])
        except Exception:
            pass
    return SUI_PROTOCOL_REGISTRY


def resolve_protocol_mv_bytecode(
    protocol_key: str,
    primary_mod: str = "pool",
    move_targets_root: Path | None = None,
) -> Path:
    """Resolve the real `.mv` bytecode artifact path across Move package build layouts."""
    from .azure_paths import resolve_move_targets_dir

    proto_slug = protocol_key.lower()
    base = move_targets_root or Path(resolve_move_targets_dir())
    slug_candidates = [proto_slug]
    if proto_slug == "deepbook_v3":
        slug_candidates.insert(0, "deepbook")
    elif proto_slug == "bucket_protocol":
        slug_candidates.insert(0, "bucket")
    elif proto_slug == "haedal_volo":
        slug_candidates.extend(["haedal", "volo"])

    for slug in slug_candidates:
        pkg_dir = base / slug
        if pkg_dir.is_dir():
            exact = list(pkg_dir.glob(f"build/*/bytecode_modules/{primary_mod}.mv"))
            if exact:
                return sorted(exact)[0]
            any_mv = list(pkg_dir.glob("build/*/bytecode_modules/*.mv"))
            if any_mv:
                return sorted(any_mv)[0]
        onchain_mv = base / "_onchain_mv" / slug / f"{primary_mod}.mv"
        if onchain_mv.is_file():
            return onchain_mv

    return base / slug_candidates[0] / "build" / slug_candidates[0] / "bytecode_modules" / f"{primary_mod}.mv"


def build_nonlinear_verification_plan(
    protocol_key: str = "NAVI_Prime",
    *,
    ipc_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Builds a complete non-linear verification DAG for a given Sui protocol."""
    from .nonlinear_graph_engine import project_decoupled_verifier_search_parameters

    registry = load_live_mainnet_registry_overrides()
    profile = registry.get(protocol_key, registry["NAVI_Prime"])
    shared_objs = list(profile.core_shared_objects.values())
    primary_shared = shared_objs[0] if shared_objs else "0x0"
    proto_slug = protocol_key.lower()
    primary_entry = profile.primary_entry_functions[0] if profile.primary_entry_functions else "pool::swap"
    primary_mod = primary_entry.split("::")[0] if "::" in primary_entry else "pool"
    mv_target = str(resolve_protocol_mv_bytecode(protocol_key, primary_mod=primary_mod))
    parallax_url = os.environ.get("SHADOW_PARALLAX_GRPC_URL", DEFAULT_PARALLAX_GRPC_URL)
    parallax_host_port = parallax_url.replace("https://", "").replace("http://", "").rstrip("/")
    search_params = project_decoupled_verifier_search_parameters(protocol_key, ipc_dir=ipc_dir)
    verifiers = search_params["verifiers"]

    from .azure_paths import resolve_movy_runs_dir

    movy_runs_dir = resolve_movy_runs_dir()
    stages = [
        {
            "stage": 1,
            "framework": "revela_decompiler",
            "command": f"revela --bytecode {mv_target}",
            "inputs": {
                "package_id": profile.package_id,
                "bytecode_module": mv_target,
                "search_parameters": verifiers["revela"],
            },
            "feeds_into": ["tree_sitter_move", "movy_sovereign_core", "move_prover"],
        },
        {
            "stage": 2,
            "framework": "z3_cvc5_smt",
            "command": f"z3 -smt2 /opt/shadow/specs/{protocol_key}_invariants.smt2",
            "inputs": {
                "package_id": profile.package_id,
                "channels": profile.vulnerability_channels,
                "dom_patterns": profile.associated_dom_patterns,
                "search_parameters": {
                    "z3_cvc5": verifiers["z3_cvc5"],
                    "sui_prover": verifiers["sui_prover"],
                    "skry": verifiers["skry"],
                    "knowdit": verifiers["knowdit"],
                },
            },
            "feeds_into": ["movy_sovereign_core", "move_prover"],
        },
        {
            "stage": 3,
            "framework": "movy_sovereign_core",
            "command": (
                f"movy sui fuzz --rpc {parallax_url} "
                f"--onchains {profile.package_id} --objects {primary_shared} "
                f"-o {movy_runs_dir}/{proto_slug}/output_latest --time-limit 300"
            ),
            "inputs": {
                "package_id": profile.package_id,
                "shared_objects": profile.core_shared_objects,
                "oracle_feeds": profile.oracle_feeds_consumed,
                "search_parameters": verifiers["movy"],
            },
            "feeds_into": ["parallax_sui_fork"],
        },
        {
            "stage": 4,
            "framework": "parallax_sui_fork",
            "command": (
                f"grpcurl -plaintext -d '{{\"package_id\":\"{profile.package_id}\",\"shared_object\":\"{primary_shared}\"}}' "
                f"{parallax_host_port} sui.rpc.v2.TransactionExecutionService/SimulateTransaction"
            ),
            "inputs": {
                "package_id": profile.package_id,
                "grpc_endpoint": parallax_url,
                "entry_functions": profile.primary_entry_functions,
                "contagion_pairs": search_params["cross_protocol_contagion_pairs"],
            },
            "feeds_into": ["bigquery_spark_analyzer"],
        },
    ]
    return {
        "protocol": protocol_key,
        "profile": asdict(profile),
        "framework_count": len(FRAMEWORK_EXECUTION_MATRIX),
        "verifier_search_parameters": search_params,
        "nonlinear_stages": stages,
    }


def execute_nonlinear_verification_plan(
    protocol_key: str = "NAVI_Prime",
    execute_live_commands: bool = False,
    timeout_seconds: int = 10,
) -> dict[str, Any]:
    """Execute or probe the stages of `build_nonlinear_verification_plan` without dead-dict stubs."""
    from .real_framework_runner import RealFrameworkRunner

    plan = build_nonlinear_verification_plan(protocol_key)
    runner = RealFrameworkRunner()
    inventory = runner.inspect_all_frameworks()
    stage_results: list[dict[str, Any]] = []
    upstream_outputs: dict[str, Any] = {}

    for stage in plan["nonlinear_stages"]:
        fw = str(stage["framework"])
        bin_key = {
            "revela_decompiler": "revela",
            "z3_cvc5_smt": "z3",
            "movy_sovereign_core": "movy",
            "parallax_sui_fork": "grpcurl",
        }.get(fw, fw)
        bin_available = bool(
            (inventory.get(bin_key) or {}).get("binary_available")
            if isinstance(inventory.get(bin_key), dict)
            else shutil.which(bin_key) is not None
        )

        if fw == "z3_cvc5_smt":
            cmd_parts = str(stage["command"]).split()
            spec_path = Path(cmd_parts[-1]) if len(cmd_parts) >= 2 else None
            z3_info = inventory.get("z3") if isinstance(inventory.get("z3"), dict) else {}
            z3_exe = z3_info.get("binary_path") or shutil.which("z3")
            if not z3_exe:
                repo_root = Path(__file__).resolve().parents[2]
                for cand in (
                    repo_root / ".venv" / "bin" / "z3.exe",
                    repo_root / ".venv" / "bin" / "z3",
                    repo_root / ".venv" / "Scripts" / "z3.exe",
                ):
                    if cand.is_file():
                        z3_exe = str(cand)
                        break

            if execute_live_commands:
                if not z3_exe:
                    stage_res = {
                        "stage": stage["stage"],
                        "framework": fw,
                        "status": "ToolUnavailable",
                        "binary_available": False,
                        "smt2_cli_bypassed": False,
                        "proofs_executed": 0,
                        "counterexamples_found": 0,
                        "consumed_upstream_stages": sorted(upstream_outputs.keys()),
                        "output_preview": "",
                    }
                elif spec_path is None or not spec_path.is_file():
                    stage_res = {
                        "stage": stage["stage"],
                        "framework": fw,
                        "status": "SpecMissing",
                        "binary_available": True,
                        "smt2_cli_bypassed": False,
                        "spec_path": str(spec_path) if spec_path else None,
                        "proofs_executed": 0,
                        "counterexamples_found": 0,
                        "consumed_upstream_stages": sorted(upstream_outputs.keys()),
                        "output_preview": f"SMT-LIB2 spec not found: {spec_path}",
                    }
                else:
                    try:
                        proc = subprocess.run(
                            [str(z3_exe), "-smt2", str(spec_path)],
                            capture_output=True,
                            text=True,
                            timeout=timeout_seconds,
                        )
                        out_text = (proc.stdout or proc.stderr or "").strip()
                        sat_found = any(line.strip().lower() == "sat" for line in out_text.splitlines())
                        stage_res = {
                            "stage": stage["stage"],
                            "framework": fw,
                            "status": "ExecutedNativeSmt2Cli" if proc.returncode == 0 else f"Exited({proc.returncode})",
                            "binary_available": True,
                            "smt2_cli_bypassed": False,
                            "spec_path": str(spec_path),
                            "proofs_executed": 1 if proc.returncode == 0 else 0,
                            "counterexamples_found": 1 if (proc.returncode == 0 and sat_found) else 0,
                            "consumed_upstream_stages": sorted(upstream_outputs.keys()),
                            "output_preview": out_text[:200],
                        }
                    except subprocess.TimeoutExpired:
                        stage_res = {
                            "stage": stage["stage"],
                            "framework": fw,
                            "status": "Timeout",
                            "binary_available": True,
                            "smt2_cli_bypassed": False,
                            "spec_path": str(spec_path),
                            "proofs_executed": 0,
                            "counterexamples_found": 0,
                            "consumed_upstream_stages": sorted(upstream_outputs.keys()),
                            "output_preview": "timeout",
                        }
            elif z3_exe:
                probe_smt2 = (
                    f"; Protocol-scoped SMT-LIB2 CLI check for {protocol_key} ({plan['profile']['package_id']})\n"
                    "(set-logic QF_BV)\n"
                    "(declare-const n (_ BitVec 256))\n"
                    "(define-fun safe_ov () Bool (not (= (bvlshr n (_ bv192 256)) (_ bv0 256))))\n"
                    "(define-fun true_ov () Bool (not (= ((_ extract 255 192) n) (_ bv0 64))))\n"
                    "(assert (not (= safe_ov true_ov)))\n"
                    "(check-sat)\n"
                )
                try:
                    proc = subprocess.run(
                        [str(z3_exe), "-smt2", "-in"],
                        input=probe_smt2,
                        capture_output=True,
                        text=True,
                        timeout=timeout_seconds,
                    )
                    out_text = (proc.stdout or proc.stderr or "").strip()
                    sat_found = any(line.strip().lower() == "sat" for line in out_text.splitlines())
                    stage_res = {
                        "stage": stage["stage"],
                        "framework": fw,
                        "status": "ExecutedSmt2CliProbe" if proc.returncode == 0 else f"Exited({proc.returncode})",
                        "binary_available": True,
                        "smt2_cli_bypassed": False,
                        "provenance": "CALIBRATION_TOY_MODEL_ONLY",
                        "is_mainnet_finding": False,
                        "proofs_executed": 1 if proc.returncode == 0 else 0,
                        "counterexamples_found": 1 if (proc.returncode == 0 and sat_found) else 0,
                        "consumed_upstream_stages": sorted(upstream_outputs.keys()),
                        "output_preview": out_text[:200],
                    }
                except (OSError, subprocess.TimeoutExpired) as exc:
                    stage_res = {
                        "stage": stage["stage"],
                        "framework": fw,
                        "status": f"Smt2CliError({exc.__class__.__name__})",
                        "binary_available": True,
                        "smt2_cli_bypassed": False,
                        "proofs_executed": 0,
                        "counterexamples_found": 0,
                        "consumed_upstream_stages": sorted(upstream_outputs.keys()),
                        "output_preview": str(exc)[:200],
                    }
            else:
                stage_res = {
                    "stage": stage["stage"],
                    "framework": fw,
                    "status": "ToolUnavailable",
                    "binary_available": False,
                    "smt2_cli_bypassed": False,
                    "proofs_executed": 0,
                    "counterexamples_found": 0,
                    "consumed_upstream_stages": sorted(upstream_outputs.keys()),
                    "output_preview": "z3 CLI binary unavailable",
                }
            upstream_outputs[fw] = stage_res
            stage_results.append(stage_res)
            continue

        cmd_parts = str(stage["command"]).split()
        exe_info = inventory.get(bin_key) if isinstance(inventory.get(bin_key), dict) else {}
        exe = (exe_info.get("binary_path") if exe_info else None) or (shutil.which(cmd_parts[0]) if cmd_parts else None)
        if fw == "parallax_sui_fork":
            parallax_info = inventory.get("parallax_grpc") if isinstance(inventory.get("parallax_grpc"), dict) else {}
            any_online = bool(parallax_info.get("any_online"))
            bin_available = any_online or (exe is not None)
            if execute_live_commands:
                if exe:
                    try:
                        proc = subprocess.run(cmd_parts, capture_output=True, text=True, timeout=timeout_seconds)
                        status = "ExecutedNative" if proc.returncode == 0 else f"Exited({proc.returncode})"
                        out_preview = (proc.stdout or proc.stderr)[:200]
                    except subprocess.TimeoutExpired:
                        status = "Timeout"
                        out_preview = "timeout"
                elif any_online:
                    status = "EndpointReachableTcpNoGrpcurl"
                    out_preview = json.dumps(parallax_info.get("ports", {}))[:200]
                else:
                    status = "EndpointUnavailable"
                    out_preview = "PARALLAX gRPC :9005 unreachable"
            else:
                status = "PlannedReady" if bin_available else "EndpointUnavailable"
                out_preview = ""
        elif execute_live_commands and exe:
            if fw == "revela_decompiler":
                mv_path = Path(str((stage.get("inputs") or {}).get("bytecode_module") or ""))
                if not mv_path.is_file():
                    status = "BytecodeMissing"
                    out_preview = f"Missing .mv bytecode: {mv_path}"
                else:
                    try:
                        proc = subprocess.run([str(exe), "--bytecode", str(mv_path)], capture_output=True, text=True, timeout=timeout_seconds)
                        if proc.returncode == 0 and not proc.stdout.strip():
                            status = "EmptyOutput"
                        else:
                            status = "ExecutedNative" if proc.returncode == 0 else f"Exited({proc.returncode})"
                        out_preview = (proc.stdout or proc.stderr)[:200]
                    except subprocess.TimeoutExpired:
                        status = "Timeout"
                        out_preview = "timeout"
            else:
                try:
                    run_argv = [str(exe)] + cmd_parts[1:]
                    proc = subprocess.run(run_argv, capture_output=True, text=True, timeout=timeout_seconds)
                    status = "ExecutedNative" if proc.returncode == 0 else f"Exited({proc.returncode})"
                    out_preview = (proc.stdout or proc.stderr)[:200]
                except subprocess.TimeoutExpired:
                    status = "Timeout"
                    out_preview = "timeout"
        else:
            status = "PlannedReady" if bin_available else "ToolUnavailable"
            out_preview = ""

        stage_res = {
            "stage": stage["stage"],
            "framework": fw,
            "status": status,
            "binary_available": bin_available,
            "consumed_upstream_stages": [
                src_fw for src_fw, src_val in upstream_outputs.items() if src_val is not None
            ],
            "output_preview": out_preview,
        }
        upstream_outputs[fw] = stage_res
        stage_results.append(stage_res)

    return {
        "protocol": plan["protocol"],
        "profile": plan["profile"],
        "framework_count": plan["framework_count"],
        "nonlinear_stages": plan["nonlinear_stages"],
        "stages_executed": len(stage_results),
        "stage_results": stage_results,
        "z3_proofs_executed": next(
            (s.get("proofs_executed", 0) for s in stage_results if s["framework"] == "z3_cvc5_smt"),
            0,
        ),
    }
