//! 3-Stage Combinatorial Graph Filter (4,060 -> 96 + 300 + 400 = 796) & 3-Tier Search Gating.
use serde::{Deserialize, Serialize};

pub const RAW_TRIPLET_SPACE: u32 = 4060;
pub const TIER1_SAME_CHANNEL: u32 = 96;
pub const TIER2_CAUSAL_CHAINS: u32 = 300;
pub const TIER3_CROSS_PROTOCOL: u32 = 400;
pub const FOCUSED_MISSION_SPACE: u32 = 796;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum SearchTier {
    Tier1LocalZeroToken,
    Tier2InternalCloudKnowledge,
    Tier3ExternalDiscovery,
}
