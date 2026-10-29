//! Strategic Campaign Planner Agent Module: 4D Triplet Selection & Hypothesis Generation.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PlannedAuditMission {
    pub mission_id: String,
    pub triplet: (String, String, String),
    pub target_protocol: String,
    pub primary_backend: String,
    pub independent_secondary_backend: String,
}
