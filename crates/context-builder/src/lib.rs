//! 6-Field MinimalAiContextPacket (<= 1,500 Tokens) & 15-Line Argon Escalation Digest Builder.
use serde::{Deserialize, Serialize};

pub const MAX_CONTEXT_PACKET_TOKENS: usize = 1500;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MinimalAiContextPacket {
    pub task_type: String,
    pub target_slice_ast: String,
    pub relevant_graph_neighborhood: String,
    pub candidate_property_spec: String,
    pub sophia_trajectory_and_negative_cache: Vec<String>,
    pub strict_output_schema: String,
}
