//! 6-Field MinimalAiContextPacket (<= 1,500 Tokens) & 15-Line Argon Escalation Digest Builder.
//!
//! Canonical schema shared across `shadow-context-builder` and `shadow-rust-controller`.

use serde::{Deserialize, Serialize};

pub const MAX_CONTEXT_PACKET_TOKENS: usize = 1500;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MinimalAiContextPacket {
    pub task_type: String,
    pub target_slice_ast: String,
    pub relevant_graph_neighborhood: Vec<String>,
    pub candidate_property_spec: Option<serde_json::Value>,
    pub sophia_trajectory_and_negative_cache: Vec<String>,
    pub strict_output_schema: String,
}

impl MinimalAiContextPacket {
    /// Heuristic token estimate (~4 characters per token).
    pub fn estimate_tokens(&self) -> usize {
        let mut chars =
            self.task_type.len() + self.target_slice_ast.len() + self.strict_output_schema.len();
        for n in &self.relevant_graph_neighborhood {
            chars += n.len();
        }
        for item in &self.sophia_trajectory_and_negative_cache {
            chars += item.len();
        }
        if let Some(spec) = &self.candidate_property_spec {
            chars += spec.to_string().len();
        }
        chars.div_ceil(4)
    }

    /// Enforces the hard `< 1,500` token PUMA context hygiene budget.
    pub fn is_within_token_budget(&self) -> bool {
        self.estimate_tokens() < MAX_CONTEXT_PACKET_TOKENS
    }
}
