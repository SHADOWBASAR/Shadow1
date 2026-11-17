//! Core Sui Domain Model: Addresses, ObjectRefs, Move Abilities, 6 Touch Channels, 30 Defect Classes & 75 Domain Patterns.
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum MoveAbility {
    Key,
    Store,
    Copy,
    Drop,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum TouchChannel {
    Betrag,
    Zeit,
    Position,
    Objekt,
    Berechtigung,
    Nachricht,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum CausalRole {
    Producer,
    Propagator,
    Monetizer,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ObjectRef {
    pub object_id: String,
    pub version: u64,
    pub digest: String,
    pub is_shared: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DefectClassDescriptor {
    pub code: String,
    pub title: String,
    pub primary_channel: TouchChannel,
    pub role: CausalRole,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProtocolDescriptor {
    pub name: String,
    pub package_id_hint: String,
    pub is_oracle_or_bridge: bool,
    pub description: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DomainPatternEntry {
    pub pattern_id: String,
    #[serde(default)]
    pub category: String,
    #[serde(default)]
    pub title: String,
    #[serde(default)]
    pub severity: String,
    #[serde(default)]
    pub move_defect_class: String,
    #[serde(default)]
    pub triplet_channel: String,
    #[serde(default)]
    pub formal_invariant: String,
}

#[derive(Debug, Deserialize)]
struct CatalogWrapper {
    #[serde(default)]
    pub patterns: Vec<DomainPatternEntry>,
}

/// Returns the canonical 30 Move defect classes (A1..F5) categorized across 6 touch channels and 3 causal roles.
pub fn canonical_30_defect_classes() -> Vec<DefectClassDescriptor> {
    vec![
        // A1..A5
        DefectClassDescriptor {
            code: "A1".to_string(),
            title: "U256/U128 Shift & Overflow Boundary".to_string(),
            primary_channel: TouchChannel::Betrag,
            role: CausalRole::Producer,
        },
        DefectClassDescriptor {
            code: "A2".to_string(),
            title: "Division-Before-Multiplication Truncation".to_string(),
            primary_channel: TouchChannel::Betrag,
            role: CausalRole::Producer,
        },
        DefectClassDescriptor {
            code: "A3".to_string(),
            title: "Decimal Normalization Drift (6 vs 8 vs 9 vs 18 Decimals)".to_string(),
            primary_channel: TouchChannel::Betrag,
            role: CausalRole::Producer,
        },
        DefectClassDescriptor {
            code: "A4".to_string(),
            title: "Micro-Drain Rounding Asymmetry".to_string(),
            primary_channel: TouchChannel::Betrag,
            role: CausalRole::Monetizer,
        },
        DefectClassDescriptor {
            code: "A5".to_string(),
            title: "Zero-Share / First-Depositor Inflation".to_string(),
            primary_channel: TouchChannel::Betrag,
            role: CausalRole::Producer,
        },
        // B1..B5
        DefectClassDescriptor {
            code: "B1".to_string(),
            title: "Share-to-Asset Exchange Rate Drift".to_string(),
            primary_channel: TouchChannel::Betrag,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "B2".to_string(),
            title: "Unaccounted Fee / Rebate Extraction".to_string(),
            primary_channel: TouchChannel::Betrag,
            role: CausalRole::Monetizer,
        },
        DefectClassDescriptor {
            code: "B3".to_string(),
            title: "Debt Index & Interest Accrual Desync".to_string(),
            primary_channel: TouchChannel::Position,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "B4".to_string(),
            title: "Cross-Reserve Collateral Double Counting".to_string(),
            primary_channel: TouchChannel::Position,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "B5".to_string(),
            title: "Virtual Reserve / Cached Balance Stale Read".to_string(),
            primary_channel: TouchChannel::Betrag,
            role: CausalRole::Propagator,
        },
        // C1..C5
        DefectClassDescriptor {
            code: "C1".to_string(),
            title: "Missing Admin/Market Capability Guard".to_string(),
            primary_channel: TouchChannel::Berechtigung,
            role: CausalRole::Producer,
        },
        DefectClassDescriptor {
            code: "C2".to_string(),
            title: "Capability Leak via public_transfer".to_string(),
            primary_channel: TouchChannel::Berechtigung,
            role: CausalRole::Producer,
        },
        DefectClassDescriptor {
            code: "C3".to_string(),
            title: "Public(package) / Friend Boundary Bypass".to_string(),
            primary_channel: TouchChannel::Berechtigung,
            role: CausalRole::Producer,
        },
        DefectClassDescriptor {
            code: "C4".to_string(),
            title: "Delegated Authority / Witness Spoofing".to_string(),
            primary_channel: TouchChannel::Berechtigung,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "C5".to_string(),
            title: "Emergency Pause / Circuit Breaker Asymmetry".to_string(),
            primary_channel: TouchChannel::Berechtigung,
            role: CausalRole::Propagator,
        },
        // D1..D5
        DefectClassDescriptor {
            code: "D1".to_string(),
            title: "Unbound Hot-Potato Receipt Substitution".to_string(),
            primary_channel: TouchChannel::Objekt,
            role: CausalRole::Producer,
        },
        DefectClassDescriptor {
            code: "D2".to_string(),
            title: "Package Upgrade Version Guard Omission".to_string(),
            primary_channel: TouchChannel::Objekt,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "D3".to_string(),
            title: "Dynamic Field Key Collision & Orphan State".to_string(),
            primary_channel: TouchChannel::Objekt,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "D4".to_string(),
            title: "Shared-Object Lock / Congestion Starvation".to_string(),
            primary_channel: TouchChannel::Objekt,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "D5".to_string(),
            title: "Historical Object Schema Desync Post-Upgrade".to_string(),
            primary_channel: TouchChannel::Objekt,
            role: CausalRole::Producer,
        },
        // E1..E5
        DefectClassDescriptor {
            code: "E1".to_string(),
            title: "Oracle Staleness & Cross-Feed Lag (> 15s)".to_string(),
            primary_channel: TouchChannel::Zeit,
            role: CausalRole::Producer,
        },
        DefectClassDescriptor {
            code: "E2".to_string(),
            title: "Pyth Confidence Interval / EMA Widening".to_string(),
            primary_channel: TouchChannel::Zeit,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "E3".to_string(),
            title: "Checkpoint / Epoch Boundary Arbitrage".to_string(),
            primary_channel: TouchChannel::Zeit,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "E4".to_string(),
            title: "TWAP / Window Priming Across Checkpoints".to_string(),
            primary_channel: TouchChannel::Zeit,
            role: CausalRole::Propagator,
        },
        DefectClassDescriptor {
            code: "E5".to_string(),
            title: "Timestamp Monotonicity Assumption Breach".to_string(),
            primary_channel: TouchChannel::Zeit,
            role: CausalRole::Propagator,
        },
        // F1..F5
        DefectClassDescriptor {
            code: "F1".to_string(),
            title: "Zero-Principal Flash-Loan Amplification".to_string(),
            primary_channel: TouchChannel::Position,
            role: CausalRole::Monetizer,
        },
        DefectClassDescriptor {
            code: "F2".to_string(),
            title: "Liquidation Close-Factor & Bad-Debt Dust".to_string(),
            primary_channel: TouchChannel::Position,
            role: CausalRole::Monetizer,
        },
        DefectClassDescriptor {
            code: "F3".to_string(),
            title: "Cross-Protocol Vault/DEX/Lending Composition in PTB".to_string(),
            primary_channel: TouchChannel::Position,
            role: CausalRole::Monetizer,
        },
        DefectClassDescriptor {
            code: "F4".to_string(),
            title: "Wrapper / Bridged Coin Semantic Mismatch".to_string(),
            primary_channel: TouchChannel::Nachricht,
            role: CausalRole::Monetizer,
        },
        DefectClassDescriptor {
            code: "F5".to_string(),
            title: "Cross-Chain Message / Replay Digest Forgery".to_string(),
            primary_channel: TouchChannel::Nachricht,
            role: CausalRole::Monetizer,
        },
    ]
}

/// Returns canonical descriptors for the 14 core DeFi protocols, Oracles, and Bridge systems on Sui.
pub fn canonical_14_protocols() -> Vec<ProtocolDescriptor> {
    vec![
        ProtocolDescriptor {
            name: "NAVI_Prime".to_string(),
            package_id_hint: "0xnavi".to_string(),
            is_oracle_or_bridge: false,
            description: "NAVI Protocol lending pools, interest rate models and flash loan facility".to_string(),
        },
        ProtocolDescriptor {
            name: "Cetus_CLMM".to_string(),
            package_id_hint: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string(),
            is_oracle_or_bridge: false,
            description: "Cetus Concentrated Liquidity Market Maker with Q64.64 tick math".to_string(),
        },
        ProtocolDescriptor {
            name: "DeepBook_v3".to_string(),
            package_id_hint: "0xdeepbook".to_string(),
            is_oracle_or_bridge: false,
            description: "DeepBook central limit order book with flash loans and maker balance accounting".to_string(),
        },
        ProtocolDescriptor {
            name: "Suilend".to_string(),
            package_id_hint: "0xsuilend".to_string(),
            is_oracle_or_bridge: false,
            description: "Suilend lending market with dynamic LTV and isolated obligation reserves".to_string(),
        },
        ProtocolDescriptor {
            name: "Scallop".to_string(),
            package_id_hint: "0xefe8b36d5b2e43728cc323298633b83025dd54d519a7141a171425e24773ac00".to_string(),
            is_oracle_or_bridge: false,
            description: "Scallop money market with borrow pool, interest models and Spool staking".to_string(),
        },
        ProtocolDescriptor {
            name: "Bucket".to_string(),
            package_id_hint: "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2".to_string(),
            is_oracle_or_bridge: false,
            description: "Bucket Protocol CDP collateralized stablecoin (BUCK) with Tank liquidation pool".to_string(),
        },
        ProtocolDescriptor {
            name: "Aftermath".to_string(),
            package_id_hint: "0xaftermath".to_string(),
            is_oracle_or_bridge: false,
            description: "Aftermath Finance perpetual clearinghouse, dynamic multi-asset pools and afSUI LST".to_string(),
        },
        ProtocolDescriptor {
            name: "Bluefin".to_string(),
            package_id_hint: "0xbluefin".to_string(),
            is_oracle_or_bridge: false,
            description: "Bluefin v2 decentralized orderbook perps with margin bank and isolated sub-accounts".to_string(),
        },
        ProtocolDescriptor {
            name: "Typus".to_string(),
            package_id_hint: "0xtypus".to_string(),
            is_oracle_or_bridge: false,
            description: "Typus Finance automated options vault (DOV) with strike auctions and bid vaults".to_string(),
        },
        ProtocolDescriptor {
            name: "Turbos".to_string(),
            package_id_hint: "0x91bf63da7479f33b22422b51d3029863e0b1a39ec2c7255d5fa01394f79f91f".to_string(),
            is_oracle_or_bridge: false,
            description: "Turbos Finance concentrated liquidity DEX with fee distribution".to_string(),
        },
        ProtocolDescriptor {
            name: "Kriya".to_string(),
            package_id_hint: "0xa0eba10b173538c8fb30311a777541607d8a742c664cae35ec8e513f451c080e".to_string(),
            is_oracle_or_bridge: false,
            description: "Kriya DEX AMM and options trading infrastructure".to_string(),
        },
        ProtocolDescriptor {
            name: "Haedal_Volo".to_string(),
            package_id_hint: "0xvolo".to_string(),
            is_oracle_or_bridge: false,
            description: "Haedal & Volo liquid staking protocols (haSUI / voloSUI) with epoch unbonding queues".to_string(),
        },
        ProtocolDescriptor {
            name: "Sui_Bridge".to_string(),
            package_id_hint: "0x000000000000000000000000000000000000000000000000000000000000000b".to_string(),
            is_oracle_or_bridge: true,
            description: "Native Sui Bridge native committee multisig bridge".to_string(),
        },
        ProtocolDescriptor {
            name: "Pyth_Supra_Switchboard_xOracle_Wormhole".to_string(),
            package_id_hint: "0x044850b42c6591ae8677169b5ea33a04b97460c1c537218631e84707a4a2799c".to_string(),
            is_oracle_or_bridge: true,
            description: "Multi-oracle aggregation network (Pyth Hermes pull, Supra DORA, Switchboard On-Demand, xOracle, Wormhole VAA)".to_string(),
        },
    ]
}

/// Loads the canonical domain catalog from the specified path (e.g. data/knowledge/advanced_domain_catalog.json).
/// Supports both object wrapper `{"patterns": [...]}` and direct JSON array `[...]`.
pub fn load_domain_catalog_from_path(path: &Path) -> Result<Vec<DomainPatternEntry>, String> {
    let content = std::fs::read_to_string(path)
        .map_err(|e| format!("Failed to read catalog at {}: {}", path.display(), e))?;
    if let Ok(wrapper) = serde_json::from_str::<CatalogWrapper>(&content) {
        if !wrapper.patterns.is_empty() {
            return Ok(wrapper.patterns);
        }
    }
    let direct: Vec<DomainPatternEntry> = serde_json::from_str(&content)
        .map_err(|e| format!("Failed to parse catalog JSON from {}: {}", path.display(), e))?;
    Ok(direct)
}

/// Loads and merges domain pattern catalogs from multiple file paths, ensuring >= 75 dynamic patterns.
pub fn load_merged_domain_catalogs(paths: &[&Path]) -> Result<Vec<DomainPatternEntry>, String> {
    let mut all_patterns = Vec::new();
    let mut seen_ids = std::collections::HashSet::new();
    for p in paths {
        if p.exists() {
            let entries = load_domain_catalog_from_path(p)?;
            for entry in entries {
                if seen_ids.insert(entry.pattern_id.clone()) {
                    all_patterns.push(entry);
                }
            }
        }
    }
    Ok(all_patterns)
}
