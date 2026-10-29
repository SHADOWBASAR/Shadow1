//! Multi-Provider Model Router (Argon / Flash / Azure Foundry 500k TPM) with PUMA Context Hygiene.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ModelTier {
    LocalDeterministicZeroToken,
    FastWorkerFlashOrQwen,
    MathSpecialistDeepSeekR1,
    StrategicChiefScientistArgon,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RouteDecision {
    pub tier: ModelTier,
    pub provider: String,
    pub model_name: String,
    pub puma_context_hygiene_verified: bool,
}
