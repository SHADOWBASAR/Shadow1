"""Build and emit the Universal Zero-Relearning Swarm Registry for Project SHADOW."""

import json
from pathlib import Path

REGISTRY = {
    "manifest_version": "2026.10.1",
    "schema_standard": "SHADOW_ASI_ARCH_UNIVERSAL_REGISTRY_V1",
    "project": {
        "name": "SHADOW",
        "description": "Sui Move Multi-Protocol Bug Bounty, Formal Verification & Defensive Security Swarm",
        "workspace_root": "C:/Users/User/Desktop/Shadow1",
        "security_policy": {
            "mode": "strictly_defensive_and_authorized",
            "execution_boundary": "isolated_sandbox_or_fork_only",
            "forbidden_actions": [
                "live_mainnet_unauthorized_transactions",
                "malicious_exploit_weaponization",
                "direct_mainnet_private_key_mutation"
            ]
        },
        "governance_documents": {
            "master_plan": "C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md",
            "agents_directive": "C:/Users/User/Desktop/Shadow1/AGENTS.md",
            "zero_shot_bootstrap": "C:/Users/User/Desktop/Shadow1/SWARM_ZERO_SHOT_BOOTSTRAP.md",
            "architecture_ideas_dir": "C:/Users/User/Desktop/Shadow1/ARCHITWEKTURIDEEN/_extracted_text"
        }
    },
    "architecture_layers_9": [
        {
            "layer_index": 1,
            "layer_id": "six_touch_channels_and_domain_model",
            "title": "The 6-Channel & Sui Domain Model",
            "source_docs": ["doc_06", "doc_10"],
            "description": "Maps every state transition, resource mutation, and defect class on Sui/Move into 6 orthogonal physical touch channels.",
            "channels": [
                {
                    "name": "Betrag",
                    "dimension": "Amount / Precision / Arithmetic",
                    "focus": "Rounding direction, share inflation, Q64.64/u256 fixed-point math, fee accumulators, decimal normalization across Coin<T> types."
                },
                {
                    "name": "Zeit",
                    "dimension": "Time / Clocks / Epoches",
                    "focus": "Sui Clock (0x6) staleness, Pyth oracle timestamp drift, epoch boundary transitions, TWAP priming across checkpoints."
                },
                {
                    "name": "Position",
                    "dimension": "Position / Collateral / Solvency",
                    "focus": "Collateral valuation, debt indices, LTV thresholds, partial liquidation close-factor, sub-threshold bad-debt dust."
                },
                {
                    "name": "Objekt",
                    "dimension": "Objects / Dynamic Fields / Ownership",
                    "focus": "SharedObject vs OwnedObject mutation contention, dynamic field key collisions, Hot-Potato receipt isolation, package upgrade object compatibility."
                },
                {
                    "name": "Berechtigung",
                    "dimension": "Capabilities / Visibility / Authority",
                    "focus": "AdminCap/UpgradeCap guards, public(package) friend exposure, generic Witness spoofing, emergency pause asymmetry."
                },
                {
                    "name": "Nachricht",
                    "dimension": "Cross-Package / Messages / Adapters",
                    "focus": "Cross-package PTB composition, bridge replay digests, wrapper semantic drift, event payload desync."
                }
            ]
        },
        {
            "layer_index": 2,
            "layer_id": "mathematical_cartography_4_maps",
            "title": "Mathematical Cartography in 4 Synchronized Maps",
            "source_docs": ["doc_01", "doc_03", "doc_06", "doc_07"],
            "description": "Constructs and maintains 4 coupled graph projections in the Dual Graph (Protocol Graph + Execution Graph).",
            "maps": [
                {
                    "name": "ProgramMap",
                    "purpose": "Static code topology, module structure, and capability flows.",
                    "elements": ["Packages", "PackageVersion", "Modules", "EntryFunctions", "Abilities (key, store, copy, drop)", "Capabilities", "Read/Write Sets"]
                },
                {
                    "name": "StateMap",
                    "purpose": "Object-level storage topology, dynamic fields, and upgrade version locks.",
                    "elements": ["SharedObjects", "OwnedObjects", "DynamicFields", "ObjectVersions", "UpgradeEdges (UPGRADES_TO, PINS, DEPENDS_ON)"]
                },
                {
                    "name": "EconomicMap",
                    "purpose": "DeFi lending, DEX, vault, and oracle financial topology focused on NAVI Prime.",
                    "elements": ["NaviMarket", "Reserve", "CollateralAsset", "DebtAsset", "OracleFeed", "PriceEpoch", "Pool", "Vault", "Router"],
                    "edges": ["ACCEPTS_COLLATERAL", "ISSUES_DEBT", "PRICED_BY", "READS", "WRITES", "USES", "UPGRADES_TO", "PINS", "DEPENDS_ON", "HAS_DECIMALS", "HAS_WRAPPING", "HAS_RISK_PROFILE"]
                },
                {
                    "name": "CausalAndAccumulationMap",
                    "purpose": "Causal influence tracking and multi-window state accumulation anomaly detection.",
                    "causal_edges": [
                        "PRODUCES_MISPRICING",
                        "PROPAGATES_ACCOUNTING_DRIFT",
                        "ENABLES_CAPITAL_AMPLIFICATION",
                        "MONETIZES_VIA_LIQUIDATION",
                        "MONETIZES_VIA_FLASH_LOAN",
                        "MASKS_WITH_DUST"
                    ],
                    "accumulation_tracker": {
                        "windows": ["intra_ptb", "short_checkpoint", "medium_drift", "cross_version", "cross_integration"],
                        "metrics_count": 10,
                        "escalation_target": "Argon Evidence Packet (compressed 15-line digest)"
                    }
                }
            ]
        },
        {
            "layer_index": 3,
            "layer_id": "triplet_generator_and_prioritizer_4d",
            "title": "4D Triplet Generator & Search-Space Prioritizer",
            "source_docs": ["doc_08", "doc_10"],
            "description": "Reduces the combinatorial explosion of C(30, 3) = 4,060 raw defect triplets down to ~800 highly prioritized audit missions.",
            "tiers": [
                {
                    "tier_id": "Tier_1_SameChannel",
                    "count": 96,
                    "formula": "C(7,3)[Betrag=35] + C(6,3)[Zeit=20] + C(6,3)[Position=20] + C(5,3)[Objekt=10] + C(5,3)[Berechtigung=10] + C(3,3)[Nachricht=1] = 96",
                    "description": "High-density single-channel triple interactions."
                },
                {
                    "tier_id": "Tier_2_CausalChain",
                    "count": "~300 (filtered from 9 x 8 x 7 = 504)",
                    "formula": "Producers (9) x Propagators (8) x Monetizers (7) sharing state variables",
                    "lead_archetype": "E1 x F2 x F1 (Oracle-Lag -> Liquidation-Dust -> Flash-Loan Amplification)"
                },
                {
                    "tier_id": "Tier_3_CrossChannel",
                    "count": "~400",
                    "formula": "Multi-protocol paths across Lending, DEX, Oracle, and Vault boundaries",
                    "examples": ["Cetus/DeepBook <-> Pyth <-> NAVI Prime/Suilend/Scallop"]
                }
            ],
            "dimension_4": {
                "name": "Version and Integration Diff",
                "axes": ["old_package_version", "new_package_version", "legacy_shared_objects", "new_asset_wrappers", "dependent_integrations"]
            }
        },
        {
            "layer_index": 4,
            "layer_id": "framework_capability_and_oracle_hole_registry",
            "title": "Framework Capability & Reliability Registry",
            "source_docs": ["doc_10"],
            "description": "Maps the 7 specialized Move/Sui verification frameworks to their exact blindspots ('Oracle Hole') and defines how the Swarm fills each hole."
        },
        {
            "layer_index": 5,
            "layer_id": "invariant_and_oracle_compiler",
            "title": "Invariant & Oracle Synthesis Compiler",
            "source_docs": ["doc_10"],
            "description": "Automated generation of formal specifications, CVL rules, SMT formulas, and Belobog economic invariant files from graph topology."
        },
        {
            "layer_index": 6,
            "layer_id": "parallax_superposition_and_fork_engine",
            "title": "PARALLAX Superposition & Cloud Fork Engine",
            "source_docs": ["doc_10"],
            "description": "Dry-run transaction superposition (SimulateTransaction) on local/cloud snapshots + isolated multi-checkpoint cloud fork-farms for state-priming."
        },
        {
            "layer_index": 7,
            "layer_id": "four_layer_memory_and_three_tier_search",
            "title": "4-Layer Memory & 3-Tier Search Gating",
            "source_docs": ["doc_03", "doc_05", "doc_09"],
            "description": "Unified cognitive architecture combining local embedded relational graphs, episodic trajectory caches, symbolic logic, and semantic search."
        },
        {
            "layer_index": 8,
            "layer_id": "eight_specialized_agent_swarm",
            "title": "8-Specialized Agent Swarm (ADK + OpenClaw)",
            "source_docs": ["doc_03", "doc_05"],
            "description": "Cognitive division of labor across 8 specialized roles with strict model policies, fallback chains, and token quotas."
        },
        {
            "layer_index": 9,
            "layer_id": "adjudication_and_bounty_gate",
            "title": "Adjudication & 7-Factor Bounty Gate",
            "source_docs": ["doc_08", "doc_10"],
            "description": "Strict 7-dimensional scoring filter before promoting any candidate finding into an official bug bounty submission."
        }
    ],
    "hardware_topology_and_offloading_rules": {
        "node_1_windows_control_laptop": {
            "device": "Windows Control Cockpit",
            "hardware": {
                "cpu": "Intel Core i5-6600 (4 Cores / 4 Threads @ 3.30GHz)",
                "ram": "16 GB DDR4",
                "gpu": "NVIDIA GeForce GTX 10-Series (3 GB VRAM)",
                "os": "Windows 10/11 x64"
            },
            "role": "Mission Control, Antigravity Cockpit, OpenClaw Orchestrator, MCP Server Host, Local Fast Caches",
            "allowed_workloads": [
                "Antigravity Desktop and agent coordinator execution",
                "OpenClaw local controller plane",
                "FastMCP server host (sui-shadow-audit-local)",
                "Local SQLite Sophia III episodic memory and trajectory cache",
                "Embedded Kùzu graph and Graphnosis .gai deterministic relation store",
                "Tree-sitter-move lightweight AST parsing and static indexing",
                "Contextual Bandit (UCB1) scheduler calculations",
                "Argon evidence packet validation and schema enforcement"
            ],
            "strictly_forbidden_workloads": [
                "Parallel sui-fork cluster / multi-instance fork farm (each fork requires 2-8 GB RAM)",
                "Heavy Belobog cross-package concolic fuzzing runs",
                "Large Move Prover / Boogie / Z3 cluster verification jobs",
                "Local LLM weight execution above 3B parameters",
                "Long-running raw byte decompilation batches without container isolation"
            ],
            "governing_rule": "NEVER run memory-intensive Move Prover, Belobog, or sui-fork farms locally; always offload to GCP Cloud Run / Cloud Build / Compute Engine."
        },
        "node_2_jetson_orin_nano": {
            "device": "Local Edge Sensor & Tensor Screener",
            "hardware": {
                "cpu": "6-Core ARM Cortex-A78AE v8.2 64-bit",
                "gpu": "1024 NVIDIA Ampere CUDA Cores + 32 Tensor Cores",
                "ram": "8 GB LPDDR5 (Unified Memory)",
                "storage": "512 GB NVMe PCIe SSD"
            },
            "role": "24/7 Low-Power Sui Checkpoint Watcher, Zero-Copy CUDA Matrix Pre-Filter, NVMe Warm Store",
            "allowed_workloads": [
                "24/7 Sui gRPC/GraphQL checkpoint, transaction, and upgrade event streaming",
                "Mapped-pinned zero-copy CUDA bitmap pre-filtering (Position x ShockRegime x Notional)",
                "Local NVMe warm delta storage and Graphnosis engram caching",
                "Local Sophia III episode replication and sync"
            ],
            "strictly_forbidden_workloads": [
                "Heavy LLM execution (>4B parameters)",
                "Multi-instance sui-fork sandbox farms"
            ]
        },
        "node_3_gcp_and_azure_cloud": {
            "platform": "Google Cloud Platform (shadow-511912, europe-west3) + Azure AI Foundry Hybrid",
            "services": {
                "gcp_project_id": "shadow-511912",
                "gcp_fallback_project_id": "shadow-511912",
                "gcp_region": "europe-west3",
                "bigquery_dataset": "shadow-511912.shadow_asi_arch",
                "gcs_bucket": "gs://shadow-511912-asi-arch-artifacts",
                "cloud_build": "cloud_platform/cloudbuild_heavy_frameworks.yaml",
                "cloud_run_dockerfile": "cloud_platform/Dockerfile.heavy_sui_worker",
                "vertex_ai": "Gemini 4 Argon, Gemini 3.1 Pro, Gemini 3.0 Flash, Vertex AI Context Caching",
                "cloud_code_assist": "cloudaicompanion.googleapis.com (Cloud AI Companion)",
                "azure_foundry": "Azure AI Foundry IQ, Model Router (DeepSeek-R1, Qwen-2.5-Coder-32B)"
            },
            "role": "Heavy Framework Execution, Containerized Cloud Run Jobs, BigQuery Dual Graph, Distributed Swarm",
            "workloads": [
                "Belobog Cross-Package concolic fuzzing runs in Cloud Run Jobs",
                "Move Prover / Sui Prover Boogie SMT cluster proofs",
                "Certora Sui Prover CVL verification",
                "Revela bytecode decompiler batch runs",
                "PARALLAX multi-fork sui-fork farms for state-priming and accumulation replay",
                "BigQuery Property Graph GQL storage and queries",
                "Vertex AI Context Caching (caching AST, NAVI Prime graph, and 4 Maps)",
                "Cloud Code Assist automated Rust kernel compilation and refactoring"
            ]
        }
    },
    "four_synchronized_maps": {
        "map_1_program_map": {
            "description": "Static code topology, module structure, and capability flows.",
            "entities": ["Package", "PackageVersion", "Module", "EntryFunction", "Ability", "Capability", "ReadWriteSet"],
            "abilities_tracked": ["key", "store", "copy", "drop"],
            "analysis_engines": ["tree-sitter-move (local AST)", "Revela Decompiler (on-chain bytecode)"]
        },
        "map_2_state_map": {
            "description": "Object-level storage topology, dynamic fields, and upgrade version locks.",
            "object_types": ["SharedObject", "OwnedObject", "HotPotatoReceipt", "DynamicField", "DynamicObjectField"],
            "upgrade_edges": [
                {"edge": "UPGRADES_TO", "desc": "Connects package v1 to v2; tracks schema evolution"},
                {"edge": "PINS", "desc": "Connects shared state to immutable package or witness versions"},
                {"edge": "DEPENDS_ON", "desc": "Inter-package dependency binding"}
            ]
        },
        "map_3_economic_map_navi_prime": {
            "description": "Complete DeFi lending, DEX, vault, and oracle financial topology focused on NAVI Prime.",
            "node_labels": [
                "Protocol", "PackageVersion", "Module", "EntryFunction", "SharedObject",
                "Capability", "Asset", "CollateralAsset", "DebtAsset", "Reserve",
                "NaviMarket", "OracleFeed", "PriceEpoch", "Pool", "Vault",
                "Router", "Invariant", "Integration"
            ],
            "edge_types": [
                "ACCEPTS_COLLATERAL", "ISSUES_DEBT", "PRICED_BY", "READS",
                "WRITES", "USES", "UPGRADES_TO", "PINS", "DEPENDS_ON",
                "HAS_DECIMALS", "HAS_WRAPPING", "HAS_RISK_PROFILE"
            ],
            "invariants_tracked": [
                "Total Reserve Solvency: sum(Collateral) * Price >= sum(Debt) * Price",
                "Share Price Monotonicity: AssetPerShare(t+1) >= AssetPerShare(t)",
                "Liquidation Close-Factor Bound: RepaidDebt <= TotalDebt * CloseFactor",
                "No Bad Debt Left Unguarded: Position Collateral > 0 or Position Debt == 0",
                "Decimals Normalization: NormalizationScale = 10^(18 - Decimals)"
            ]
        },
        "map_4_causal_and_accumulation_map": {
            "causal_edges": [
                {"name": "PRODUCES_MISPRICING", "desc": "Action leads to an inaccurate valuation of assets."},
                {"name": "PROPAGATES_ACCOUNTING_DRIFT", "desc": "Inaccuracy spreads through share calculation or indices."},
                {"name": "ENABLES_CAPITAL_AMPLIFICATION", "desc": "Drift allows borrowing or extracting larger capital pools."},
                {"name": "MONETIZES_VIA_LIQUIDATION", "desc": "Extractor profits by triggering collateral liquidations."},
                {"name": "MONETIZES_VIA_FLASH_LOAN", "desc": "Extractor uses zero-principal capital to extract arbitrage."},
                {"name": "MASKS_WITH_DUST", "desc": "Residual sub-threshold dust hides bad debt from keepers."}
            ],
            "accumulation_tracker": {
                "windows": [
                    {"window": "intra_ptb", "desc": "Within a single Programmable Transaction Block (same checkpoint)"},
                    {"window": "short_checkpoint", "desc": "Across 2 to 10 consecutive Sui checkpoints (seconds to minutes)"},
                    {"window": "medium_drift", "desc": "Across hours to days of subtle pool drift"},
                    {"window": "cross_version", "desc": "Across package upgrade boundaries (v1 -> v2)"},
                    {"window": "cross_integration", "desc": "Across composed third-party integrations (e.g. Cetus + NAVI + Pyth)"}
                ],
                "metrics_10": [
                    {"id": 1, "name": "cumulative_value_delta", "type": "float64", "desc": "Gross cumulative value delta across runs"},
                    {"id": 2, "name": "cumulative_reserve_delta", "type": "float64", "desc": "Net reserve change across tracked pools"},
                    {"id": 3, "name": "cumulative_share_drift", "type": "float64", "desc": "Total drift in share-to-asset redemption ratio"},
                    {"id": 4, "name": "cumulative_debt_drift", "type": "float64", "desc": "Total drift in borrower debt index calculation"},
                    {"id": 5, "name": "oracle_age_and_deviation", "type": "float64", "desc": "Max discrepancy between Pyth feed age and Clock 0x6"},
                    {"id": 6, "name": "rounding_remainder_sum", "type": "int64", "desc": "Sum of integer truncation remainders captured by caller"},
                    {"id": 7, "name": "unique_state_transitions", "type": "int64", "desc": "Count of distinct storage slot transitions"},
                    {"id": 8, "name": "version_mix", "type": "array_string", "desc": "Set of distinct package versions touched"},
                    {"id": 9, "name": "cross_protocol_path_count", "type": "int64", "desc": "Number of cross-protocol hops in PTBs"},
                    {"id": 10, "name": "reproducibility_score", "type": "float64", "desc": "Empirical rerun success rate on fresh fork (0.0 to 1.0)"}
                ],
                "net_anomalous_extraction_formula": "E_anom = cumulative_value_delta - legitimate_fees - market_movement_baseline - gas_costs",
                "escalation_threshold": "abs(E_anom) > 1e-6 and reproducibility_score >= 0.7 -> generate Argon Evidence Packet"
            }
        }
    },
    "triplet_matrix_4d_specification": {
        "defect_classes_30": [
            {"class_id": "A1", "group": "A", "name": "U256/U128 Shift & Overflow Boundary", "channel": "Betrag", "role": "producer", "desc": "Bit-shift or integer boundary truncation in Q64.64/u256 math (Cetus-class)."},
            {"class_id": "A2", "group": "A", "name": "Division-Before-Multiplication Truncation", "channel": "Betrag", "role": "producer", "desc": "Precision loss via integer division prior to multiplication."},
            {"class_id": "A3", "group": "A", "name": "Decimal Normalization Drift", "channel": "Betrag", "role": "producer", "desc": "Mismatched Coin<T> decimals (e.g. 6 vs 8 vs 9) across reserves/pools."},
            {"class_id": "A4", "group": "A", "name": "Micro-Drain Rounding Asymmetry", "channel": "Betrag", "role": "monetizer", "desc": "Directional rounding favors caller on mint/redeem or swap/withdraw loops."},
            {"class_id": "A5", "group": "A", "name": "Zero-Share / First-Depositor Inflation", "channel": "Betrag", "role": "producer", "desc": "Empty pool or reserve share ratio manipulation via direct donation or dust."},
            {"class_id": "B1", "group": "B", "name": "Share-to-Asset Exchange Rate Drift", "channel": "Betrag", "role": "propagator", "desc": "Exchange rate diverges between deposit receipt shares and underlying reserve."},
            {"class_id": "B2", "group": "B", "name": "Unaccounted Fee / Rebate Extraction", "channel": "Betrag", "role": "monetizer", "desc": "Fee accumulator or rebate claim bypasses reserve solvency check."},
            {"class_id": "B3", "group": "B", "name": "Debt Index & Interest Accrual Desync", "channel": "Position", "role": "propagator", "desc": "Borrow index updates out of order relative to collateral valuation."},
            {"class_id": "B4", "group": "B", "name": "Cross-Reserve Collateral Double Counting", "channel": "Position", "role": "propagator", "desc": "Same underlying collateral or wrapper credited across isolated/prime markets."},
            {"class_id": "B5", "group": "B", "name": "Virtual Reserve / Cached Balance Stale Read", "channel": "Position", "role": "propagator", "desc": "Cached balance read before write commit across composed PTB calls."},
            {"class_id": "C1", "group": "C", "name": "Missing Admin/Market Capability Guard", "channel": "Berechtigung", "role": "producer", "desc": "Public/entry function mutates privileged configuration without Cap reference."},
            {"class_id": "C2", "group": "C", "name": "Capability Leak via public_transfer", "channel": "Berechtigung", "role": "producer", "desc": "Privileged capability struct has `store` ability allowing unguarded transfer."},
            {"class_id": "C3", "group": "C", "name": "Public(package) / Friend Boundary Bypass", "channel": "Berechtigung", "role": "producer", "desc": "Exposed helper function callable outside intended router module."},
            {"class_id": "C4", "group": "C", "name": "Delegated Authority / Witness Spoofing", "channel": "Berechtigung", "role": "propagator", "desc": "Generic type witness or adapter authority not bound to canonical package."},
            {"class_id": "C5", "group": "C", "name": "Emergency Pause / Circuit Breaker Asymmetry", "channel": "Berechtigung", "role": "propagator", "desc": "Pause blocks repayment/liquidation while allowing debt or price drift."},
            {"class_id": "D1", "group": "D", "name": "Unbound Hot-Potato Receipt Substitution", "channel": "Objekt", "role": "producer", "desc": "Flash-loan or swap receipt lacks originating pool/market ObjectID check."},
            {"class_id": "D2", "group": "D", "name": "Package Upgrade Version Guard Omission", "channel": "Objekt", "role": "propagator", "desc": "Legacy v1 entry function mutates SharedObject after v2 migration."},
            {"class_id": "D3", "group": "D", "name": "Dynamic Field Key Collision / Orphan State", "channel": "Objekt", "role": "propagator", "desc": "Dynamic field key unisolated across user positions or package upgrades."},
            {"class_id": "D4", "group": "D", "name": "Shared-Object Lock / Congestion Starvation", "channel": "Objekt", "role": "propagator", "desc": "High-contention shared object ordering delays critical keeper/liquidation PTB."},
            {"class_id": "D5", "group": "D", "name": "Historical Object Schema Desync Post-Upgrade", "channel": "Objekt", "role": "producer", "desc": "Old user Position object interacts with upgraded Reserve logic under stale invariants."},
            {"class_id": "E1", "group": "E", "name": "Oracle Staleness & Cross-Feed Lag", "channel": "Zeit", "role": "producer", "desc": "Primary/secondary oracle price timestamp or epoch lags Clock (0x6)."},
            {"class_id": "E2", "group": "E", "name": "Pyth Confidence Interval / EMA Widening", "channel": "Zeit", "role": "propagator", "desc": "Wide confidence interval accepted as spot point price during volatility."},
            {"class_id": "E3", "group": "E", "name": "Checkpoint / Epoch Boundary Arbitrage", "channel": "Zeit", "role": "producer", "desc": "State transition straddles Sui epoch boundary or staking reward distribution."},
            {"class_id": "E4", "group": "E", "name": "TWAP / Window Priming Across Checkpoints", "channel": "Zeit", "role": "producer", "desc": "Multi-checkpoint state priming shifts windowed oracle or rate model."},
            {"class_id": "E5", "group": "E", "name": "Timestamp Monotonicity Assumption Breach", "channel": "Zeit", "role": "producer", "desc": "Strict inequality vs >= timestamp check causes abort or zero-delta bypass."},
            {"class_id": "F1", "group": "F", "name": "Zero-Principal Flash-Loan Capital Amplification", "channel": "Betrag", "role": "monetizer", "desc": "Same-PTB flash loan amplifies state delta without prefunded capital."},
            {"class_id": "F2", "group": "F", "name": "Liquidation Close-Factor & Bad-Debt Dust Bypass", "channel": "Position", "role": "monetizer", "desc": "Partial liquidation leaves sub-threshold dust position with unbacked debt."},
            {"class_id": "F3", "group": "F", "name": "Cross-Protocol Vault/DEX/Lending Re-Entrant Composition", "channel": "Position", "role": "monetizer", "desc": "PTB chains DEX swap -> Oracle/Vault valuation -> Lending borrow/redeem."},
            {"class_id": "F4", "group": "F", "name": "Wrapper / Bridged Coin Semantic Mismatch", "channel": "Nachricht", "role": "monetizer", "desc": "Bridged/wrapped asset breaks canonical issuer or fee-on-transfer invariant."},
            {"class_id": "F5", "group": "F", "name": "Cross-Chain Message / Replay Digest Forgery", "channel": "Nachricht", "role": "monetizer", "desc": "Bridge message payload or emitter chain ID lacks replay/domain separation."}
        ],
        "channel_same_triplets_count": {
            "Betrag": 35,
            "Zeit": 20,
            "Position": 20,
            "Objekt": 10,
            "Berechtigung": 10,
            "Nachricht": 1,
            "total_tier_1": 96
        },
        "producer_classes_9": ["A1", "A2", "A3", "A5", "D1", "D5", "E1", "E4", "C3"],
        "propagator_classes_8": ["B1", "B3", "B4", "B5", "D2", "D3", "C4", "E2"],
        "monetizer_classes_7": ["F1", "F2", "F3", "F4", "B2", "A4", "E1"],
        "top_tier_2_lead_chain": {
            "chain": "E1 x F2 x F1",
            "name": "Oracle-Lag -> Liquidation-Dust -> Flash-Loan Amplification",
            "mechanism": "Stale Pyth oracle lags spot price (E1); liquidation close-factor leaves undercollateralized dust (F2); PTB flash loan extracts net value with 0 prefunded capital (F1)."
        },
        "dimension_4_version_diff": {
            "focus": "Old Package Logic vs New Package Logic & Old Dynamic Fields vs Upgraded Structs",
            "cross_product": "old_version x new_version x legacy_shared_objects x integration_diff"
        }
    },
    "verification_frameworks_7": [
        {
            "framework_id": "belobog_issta26",
            "category": "Type-Guided Concolic Move Fuzzer",
            "native_move_sui": True,
            "provides": "Type-valid PTB sequences, ability-aware state mutations, invariant violation detection",
            "oracle_hole": "Understands only bytecode/type validity; completely blind to economic invariants, share solvency, and cross-package accounting rules.",
            "swarm_contribution": "Synthesizes cross-package test harnesses, writes economic invariants (solvency, share conservation), and maps raw aborts to defect classes.",
            "served_classes": ["A3", "A4", "B1", "D1", "F1", "F3", "F4"],
            "reliability_score": 0.92,
            "false_positive_rate": 0.06
        },
        {
            "framework_id": "move_prover_and_sui_prover",
            "category": "Formal Verification (Boogie / Z3)",
            "native_move_sui": True,
            "provides": "Universal mathematical proofs and counterexamples across all possible input domains.",
            "oracle_hole": "Knows how to prove formal logic, but cannot invent specifications or deduce what high-level economic invariants the protocol requires.",
            "swarm_contribution": "Synthesizes #[mode(spec)] / spec blocks, function postconditions, loop invariants, and decodes Boogie counterexample states.",
            "served_classes": ["A1", "A2", "B1", "B3", "B5", "D2"],
            "reliability_score": 0.95,
            "false_positive_rate": 0.03
        },
        {
            "framework_id": "certora_sui_prover",
            "category": "Rule-Based Formal Verification (CVL)",
            "native_move_sui": True,
            "provides": "Cross-function conservation theorems and inductive state transition verification.",
            "oracle_hole": "Comes with an empty rule set; requires formal CVL rules expressing economic equilibrium and solvency.",
            "swarm_contribution": "Compiles 4-Map causal graph paths and NAVI Prime invariants into formal CVL conservation rules.",
            "served_classes": ["B1", "B4", "C1", "D2", "E1"],
            "reliability_score": 0.94,
            "false_positive_rate": 0.04
        },
        {
            "framework_id": "sui_move_analyzer_and_skry",
            "category": "Static AST & Interprocedural Taint Slicer",
            "native_move_sui": True,
            "provides": "Static capability-flow graphs, read/write mutation sets, dynamic field key tracking, taint slices.",
            "oracle_hole": "Extremely high false-positive noise; lacks economic semantics and cannot determine if a taint path is profitably exploitable.",
            "swarm_contribution": "Triages warnings against Sophia-3 trajectory cache, filters noise, and chains isolated taints into 3-tier causal attack paths.",
            "served_classes": ["C1", "C2", "C3", "C4", "C5", "D1", "D2", "D3"],
            "reliability_score": 0.86,
            "false_positive_rate": 0.18
        },
        {
            "framework_id": "revela_decompiler",
            "category": "Move Bytecode Decompiler (Verichains)",
            "native_move_sui": True,
            "provides": "Synthesizes human- and tool-readable Move source code from on-chain compiled bytecode blobs.",
            "oracle_hole": "Performs pure syntax decompilation without semantic diffing or understanding package upgrade regression risks.",
            "swarm_contribution": "Feeds decompiled modules into Code Cartographer to build Program/State maps and compute AST version diffs.",
            "served_classes": ["D2", "D5", "C3"],
            "reliability_score": 0.91,
            "false_positive_rate": 0.05
        },
        {
            "framework_id": "z3_cvc5_smt",
            "category": "SMT & Exact U256 Constraint Solver",
            "native_move_sui": True,
            "provides": "Exact input solutions and boundary-condition counterexamples for non-linear integer arithmetic.",
            "oracle_hole": "Requires algebraic equations and constraints translated from Move functions into SMT-LIB2 format.",
            "swarm_contribution": "Math Agent extracts Q64.64 and u256 formulas from Move code and solves for non-zero rounding drift or zero-share inflation.",
            "served_classes": ["A1", "A2", "A3", "A4", "A5", "F2"],
            "reliability_score": 0.97,
            "false_positive_rate": 0.01
        },
        {
            "framework_id": "parallax_sui_fork",
            "category": "Parallel Dry-Run & Local/Cloud Fork Superposition Simulator",
            "native_move_sui": True,
            "provides": "High-throughput parallel SimulateTransaction dry-runs and stateful multi-step sandbox forks.",
            "oracle_hole": "Requires crafted PTB execution sequences, realistic market states, and anomaly evaluation criteria.",
            "swarm_contribution": "Schedules candidate 4D Triplet missions, constructs PTBs, and measures net anomalous extraction (E_anom).",
            "served_classes": ["E1", "E4", "F1", "F2", "F3", "F4"],
            "reliability_score": 0.96,
            "false_positive_rate": 0.02
        }
    ],
    "memory_layers_4": {
        "layer_1_structural_truth": {
            "components": [
                "Kùzu Embedded Graph (Local Windows/Linux)",
                "Graphnosis .gai Deterministic Relational Store (0 embedding drift)",
                "BigQuery Property Graph (GQL) in Google Cloud"
            ],
            "role": "Deterministic ground-truth topology for the 4 Synchronized Maps (Program, State, Economic NAVI Prime, Causal/Accumulation)."
        },
        "layer_2_episodic_system3": {
            "components": [
                "Sophia III Persistent Trajectory Wrapper (SQLite local)",
                "BigQuery table shadow_asi_arch.sophia_iii_episodes"
            ],
            "role": "Episodic cache of verified-safe topologies, CoT trajectories, and refuted dead-ends. Achieves ~80-90% token and search reduction."
        },
        "layer_3_symbolic_cognitive": {
            "components": [
                "PUMA (Hyperon / MeTTa Symbolic Rule Store)"
            ],
            "role": "Self-modifying first-order logic engine that consolidates empirical findings into abstract cross-protocol inspection rules."
        },
        "layer_4_semantic_procedural": {
            "components": [
                "Cognee ECL (Extract-Cognify-Load) Knowledge Graph",
                "Google Vertex AI Search",
                "Azure AI Foundry IQ Knowledge Store"
            ],
            "role": "Curated security corpus, audit history, Sui documentation, patch diffs, and tool repair playbooks."
        }
    },
    "search_cascade_3_tiers": {
        "tier_1_local": {
            "source": "Local Dual Graph (Kùzu / Graphnosis) + Sophia III + Capability Registry",
            "cost": "0 cloud tokens / 0 network latency",
            "always_first": True
        },
        "tier_2_internal_cloud": {
            "source": "BigQuery Property Graph + Vertex AI Search + Azure AI Foundry IQ",
            "trigger": "Unknown package version, unindexed shared object, or novel cross-protocol edge",
            "cost": "Internal cloud query"
        },
        "tier_3_external_discovery": {
            "source": "Sui gRPC/GraphQL Nodes, Protocol GitHub Repositories, Security Advisories",
            "trigger": "Verified knowledge gap confirmed by Tier 1 & Tier 2 on newly deployed packages",
            "cost": "External discovery quota"
        }
    },
    "agent_roles_8": [
        {
            "role_id": "chief_scientist",
            "callsign": "Argon",
            "title": "Chief Scientist & Strategic Orchestrator",
            "primary_model": "gemini-4-argon / gemini-3.1-pro",
            "fallback_model": "claude-opus-4-6",
            "provider": "google_vertex_ai",
            "max_calls_per_campaign": 5,
            "escalation_trigger": "novel_causal_chain_or_accumulated_drift_above_threshold",
            "responsibility": "Receives compressed 15-line evidence packets from doc_07; directs campaigns, resolves contradictions, approves final bounty reports."
        },
        {
            "role_id": "math_agent",
            "callsign": "Euler",
            "title": "Math & Invariant Specialist",
            "primary_model": "deepseek-r1 / nemotron-math",
            "fallback_model": "gemini-3.0-flash-thinking",
            "provider": "multi_provider_router",
            "max_calls_per_campaign": 25,
            "escalation_trigger": "q64_64_u256_rounding_or_share_solvency_constraint",
            "responsibility": "Formulates exact Z3/cvc5 SMT algebraic formulas and Move Prover specs for fixed-point rounding, share math, and solvency bounds."
        },
        {
            "role_id": "code_cartographer",
            "callsign": "Atlas",
            "title": "Code & Upgrade Cartographer",
            "primary_model": "gemini-3.0-flash",
            "fallback_model": "local_tree_sitter_revela",
            "provider": "google_vertex_ai",
            "max_calls_per_campaign": 50,
            "escalation_trigger": "new_package_deployment_or_upgrade_diff",
            "responsibility": "Extracts Program Map and State Map using tree-sitter-move and Revela; computes semantic AST diffs for package upgrades."
        },
        {
            "role_id": "protocol_economist",
            "callsign": "Krugman",
            "title": "Protocol Economist (NAVI Prime / DeFi)",
            "primary_model": "gemini-3.1-pro",
            "fallback_model": "gemini-3.0-flash",
            "provider": "google_vertex_ai",
            "max_calls_per_campaign": 15,
            "escalation_trigger": "cross_protocol_collateral_debt_oracle_composition",
            "responsibility": "Maintains NAVI Prime Economic Map and maps Tier-2 Causal Chains (Producer -> Propagator -> Monetizer)."
        },
        {
            "role_id": "tool_and_rust_engineer",
            "callsign": "Vulcan",
            "title": "Tool & Rust Kernel Engineer",
            "primary_model": "openclaw-coder / google-cloud-code-assist",
            "fallback_model": "qwen-2.5-coder-32b",
            "provider": "openclaw_plus_cloud_code_assist",
            "max_calls_per_campaign": 30,
            "escalation_trigger": "framework_oracle_hole_or_adapter_repair",
            "responsibility": "Writes and maintains Rust kernels, builds Belobog economic harnesses, generates Move Prover specs, manages Cloud Build compilation."
        },
        {
            "role_id": "search_scientist",
            "callsign": "Hermes",
            "title": "3-Tier Search Scientist",
            "primary_model": "gemini-3.0-flash",
            "fallback_model": "local_graph_index",
            "provider": "google_vertex_search_and_foundry_iq",
            "max_calls_per_campaign": 20,
            "escalation_trigger": "verified_knowledge_gap_in_local_dual_graph",
            "responsibility": "Executes the 3-Tier Search Cascade; discovers new Sui package upgrades and protocol documentation."
        },
        {
            "role_id": "skeptic",
            "callsign": "Pyrrho",
            "title": "Adversarial Skeptic & Falsifier",
            "primary_model": "gemini-3.1-pro",
            "fallback_model": "deepseek-r1",
            "provider": "google_vertex_ai",
            "max_calls_per_campaign": 15,
            "escalation_trigger": "candidate_flagged_before_bounty_promotion",
            "responsibility": "Attempts to disprove candidate vulnerabilities through adversarial counter-hypotheses and mandates 2 independent framework proofs."
        },
        {
            "role_id": "evolution_agent",
            "callsign": "Darwin",
            "title": "Bandit Scheduler & Evolution Agent",
            "primary_model": "local_ucb1_bandit_plus_alphaevolve",
            "fallback_model": "gemini-3.0-flash",
            "provider": "local_controller_plus_gcp",
            "max_calls_per_campaign": 10,
            "escalation_trigger": "campaign_epoch_completion_or_stagnation",
            "responsibility": "Updates UCB1 contextual bandit strategy weights based on real sandbox rewards; consolidates rules into PUMA."
        }
    ],
    "seven_factor_bounty_gate": [
        {"factor_id": 1, "name": "Technical Validity", "weight": 0.20, "description": "Candidate reproduces deterministically on fresh Sui fork without abort."},
        {"factor_id": 2, "name": "Economic Relevance", "weight": 0.20, "description": "Net anomalous extraction exceeds legitimate protocol fees and gas costs."},
        {"factor_id": 3, "name": "Fresh Snapshot Reproducibility", "weight": 0.15, "description": "Executes successfully against a brand new snapshot state from mainnet."},
        {"factor_id": 4, "name": "Mainnet Closeness", "weight": 0.15, "description": "Relies strictly on currently live package versions and active shared objects."},
        {"factor_id": 5, "name": "Integration Scope", "weight": 0.10, "description": "Multi-protocol reach across lending pools, DEX swaps, or oracle feeds."},
        {"factor_id": 6, "name": "Capital Amplification", "weight": 0.10, "description": "Feasible with zero-principal flash loans or low initial capital."},
        {"factor_id": 7, "name": "Patch Resistance", "weight": 0.10, "description": "Target is not mitigated by pending commits or documented design trade-offs."}
    ],
    "system_catalog": {
        "local_cli_commands": [
            {"command": "sui-audit-workflow check-schemas", "description": "Validates bundled JSON Schemas in .github/schemas/."},
            {"command": "sui-audit-workflow validate <artifact> <path>", "description": "Validates a local JSON artifact against schema ('run', 'candidate', 'result', 'knowledge')."},
            {"command": "sui-audit-workflow upload-knowledge <directory> [--apply]", "description": "Dry-run or upload human-approved defensive knowledge records."},
            {"command": "sui-audit-workflow setup-search --search-endpoint <url> ...", "description": "Provisions Cosmos and Azure AI Search knowledge objects."},
            {"command": "sui-audit-workflow eval-corpus [--project-id <id>]", "description": "Executes synthetic evaluation protocol, measures recall, and updates SYNTHETIC_EVAL_REPORT.md."}
        ],
        "python_entrypoints": [
            {"symbol": "sui_audit_workflow.cli:main", "description": "CLI console script entrypoint."},
            {"symbol": "sui_audit_workflow.mcp_server:mcp", "description": "FastMCP server instance for sui-shadow-audit-local."},
            {"symbol": "sui_audit_workflow.asi_arch_swarm:ASIArchSwarmCoordinator", "description": "Master coordinator for 10-layer ASI-Arch swarm."},
            {"symbol": "sui_audit_workflow.cartography_and_4maps:MathematicalCartographer", "description": "Cartography engine for 4 synchronized maps."},
            {"symbol": "sui_audit_workflow.triplet_matrix_and_control:TripletMatrixPrioritizer", "description": "4D Triplet matrix prioritization and UCB1 scheduler."},
            {"symbol": "sui_audit_workflow.gcp_cloud_bridge:ThreeLayerMemoryAndSearchBridge", "description": "GCP/Azure cloud connector and 3-layer search cascade."}
        ],
        "mcp_server_sui_shadow_audit_local": [
            {"tool": "check_schemas", "description": "Check validity of bundled JSON schemas."},
            {"tool": "validate_artifact_json", "description": "Validate caller-supplied JSON against schema."},
            {"tool": "query_defensive_knowledge", "description": "Search curated Sui defensive knowledge graph with citation provenance."},
            {"tool": "analyze_move_modules_asi_arch", "description": "Execute 4-phase ASI-Arch audit pipeline on Move source modules."},
            {"tool": "sophia_memory_status", "description": "Retrieve Sophia III episodic telemetry and Cognee property graph counts."},
            {"tool": "export_bigquery_graph_ddl", "description": "Export BigQuery Property Graph (ISO GQL) DDL."}
        ],
        "gcp_bigquery_tables": [
            {"table_id": "shadow-511912.shadow_asi_arch.dual_graph_nodes", "description": "Dual Graph nodes across Program, State, Economic, and Causal maps."},
            {"table_id": "shadow-511912.shadow_asi_arch.dual_graph_edges", "description": "Dual Graph edges including structural, upgrade, and 6 formal causal edges."},
            {"table_id": "shadow-511912.shadow_asi_arch.sophia_iii_episodes", "description": "Sophia III System-3 episodic trajectory cache (~80-90% token reduction)."},
            {"table_id": "shadow-511912.shadow_asi_arch.triplet_4d_missions", "description": "4D Triplet-Matrix missions (Tier 1, Tier 2, Tier 3 + Version Diff)."},
            {"table_id": "shadow-511912.shadow_asi_arch.accumulation_sequences", "description": "Multi-window accumulation tracker and micro-drain sequence families."},
            {"table_id": "shadow-511912.shadow_asi_arch.swarm_system_registry", "description": "Universal Swarm Architecture and System Registry metadata table."}
        ],
        "gcs_bucket_paths": [
            {"uri": "gs://shadow-511912-asi-arch-artifacts/bootstrap/", "description": "Bootstrap registry JSON and zero-shot onboarding markdown."},
            {"uri": "gs://shadow-511912-asi-arch-artifacts/architecture/", "description": "Master architecture plans, schemas, and diagrams."},
            {"uri": "gs://shadow-511912-asi-arch-artifacts/knowledge_seeds/", "description": "Curated defensive knowledge JSON records."},
            {"uri": "gs://shadow-511912-asi-arch-artifacts/runs/", "description": "Audit run output artifacts and candidate finding records."},
            {"uri": "gs://shadow-511912-asi-arch-artifacts/eval/", "description": "Synthetic evaluation queries and benchmark results."}
        ],
        "cloud_code_assist_api": {
            "endpoint": "https://cloudaicompanion.googleapis.com/v1",
            "service_name": "Google Cloud AI Companion / Cloud Code Assist",
            "purpose": "Autonomous Rust kernel development, framework adapter wiring, and refactoring."
        },
        "vertex_ai_context_caching": {
            "service": "Google Cloud Vertex AI Context Caching",
            "supported_models": ["gemini-1.5-pro", "gemini-2.0-flash", "gemini-3.1-pro", "gemini-4-argon"],
            "cached_objects": [
                "Full AST of canonical Sui Move frameworks",
                "NAVI Prime complete economic graph & invariants",
                "Sophia III consolidated safe topology archive"
            ],
            "ttl": "86400s (24 hours)"
        },
        "azure_foundry_model_router": {
            "service": "Azure AI Foundry Model Catalog & Router",
            "models_routed": [
                {"model": "DeepSeek-R1", "workload": "Complex SMT mathematical constraints and invariant solving"},
                {"model": "Qwen-2.5-Coder-32B", "workload": "Rust adapter implementation and test harness generation"},
                {"model": "Phi-4", "workload": "Lightweight intermediate AST filtering"}
            ]
        }
    }
}

out_path = Path("C:/Users/User/Desktop/Shadow1/cloud_platform/UNIVERSAL_SWARM_REGISTRY.json")
out_path.write_text(json.dumps(REGISTRY, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Registry successfully written to {out_path} ({out_path.stat().st_size} bytes)")
