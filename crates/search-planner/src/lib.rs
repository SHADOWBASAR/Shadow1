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


/// Function visibility in Move 2024.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum MoveFunctionVisibility {
    Public,
    Entry,
    PublicPackage,
    PublicFriend,
    Private,
}

/// Call Graph Reachability from public/entry transaction entrypoints to internal math/helper targets.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CallGraphReachability {
    pub outer_entrypoint: String,
    pub outer_visibility: MoveFunctionVisibility,
    pub target_helper_function: String,
    pub target_visibility: MoveFunctionVisibility,
    pub shortest_call_path: Vec<String>,
    pub hop_distance: usize,
    pub is_externally_callable: bool,
}

impl CallGraphReachability {
    /// Determines whether an internal helper function is reachable from an external entrypoint.
    pub fn resolve(
        target_helper: &str,
        target_visibility: MoveFunctionVisibility,
        call_path_from_entry: &[String],
    ) -> Self {
        if target_visibility == MoveFunctionVisibility::Public || target_visibility == MoveFunctionVisibility::Entry {
            return Self {
                outer_entrypoint: target_helper.to_string(),
                outer_visibility: target_visibility,
                target_helper_function: target_helper.to_string(),
                target_visibility,
                shortest_call_path: vec![target_helper.to_string()],
                hop_distance: 0,
                is_externally_callable: true,
            };
        }

        if !call_path_from_entry.is_empty() {
            let outer = call_path_from_entry[0].clone();
            Self {
                outer_entrypoint: outer,
                outer_visibility: MoveFunctionVisibility::Entry,
                target_helper_function: target_helper.to_string(),
                target_visibility,
                shortest_call_path: call_path_from_entry.to_vec(),
                hop_distance: call_path_from_entry.len().saturating_sub(1),
                is_externally_callable: true,
            }
        } else {
            Self {
                outer_entrypoint: String::new(),
                outer_visibility: target_visibility,
                target_helper_function: target_helper.to_string(),
                target_visibility,
                shortest_call_path: Vec::new(),
                hop_distance: 0,
                is_externally_callable: false,
            }
        }
    }
}
