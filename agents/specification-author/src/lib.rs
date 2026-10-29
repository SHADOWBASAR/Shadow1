//! Specification Author Agent Module: Synthesizes PropertySpec, #[ext(spec(prove))] & Belobog Oracles.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuthoredSpecBundle {
    pub property_id: String,
    pub move_2024_prover_spec: String,
    pub certora_cvlm_rule: String,
    pub belobog_oracle_harness: String,
}
