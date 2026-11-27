//! 3-Stage Combinatorial Graph Filter (4,060 -> 96 + 300 + 400 = 796) & 3-Tier Search Gating.
use serde::{Deserialize, Serialize};

pub const RAW_TRIPLET_SPACE: u32 = 4060;
pub const TIER1_SAME_CHANNEL: u32 = 96;
pub const TIER2_CAUSAL_CHAINS: u32 = 300;
pub const TIER3_CROSS_PROTOCOL: u32 = 400;
pub const FOCUSED_MISSION_SPACE: u32 = 796;
pub const MULTI_DEFECT_COMBO_SPACE: u32 = 489;

/// Combined Quality-Atlas 4-Maps + Supra-DIIM Leontief Mission Prior (`PKG-46 / PKG-52`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct AtlasLeontiefMissionPrior {
    pub mission_id: String,
    pub doc_package_key: String,
    pub move_package_digest: String,
    pub stage_effort_x: f64,
    pub adjoint_y: f64,
    pub bounded_e1_prior: f64,
    pub sink_distance_hops: u32,
}

impl AtlasLeontiefMissionPrior {
    pub fn effective_prior(&self, beta_sink: f64, visits: u64) -> f64 {
        if !self.bounded_e1_prior.is_finite() || self.bounded_e1_prior <= 0.0 {
            return 0.0;
        }
        let visit_cap = 0.20 / (1.0 + (visits as f64));
        let base = self.bounded_e1_prior.clamp(0.0, 0.20).min(visit_cap);
        let sink_decay = (-beta_sink.max(0.0) * (self.sink_distance_hops as f64)).exp();
        base * sink_decay
    }
}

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
