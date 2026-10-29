//! 4-Artifact PropertySpec Compiler: Belobog Oracle, Sui Prover #[ext(spec(prove))], Move #[test], PARALLAX Replay.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum VerificationArtifactKind {
    BelobogMoveOracle,
    AsymptoticSuiProverSpec,
    CertoraCvlmRule,
    MoveRegressionTest,
    ParallaxPtbReplay,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompiledVerificationArtifact {
    pub property_id: String,
    pub kind: VerificationArtifactKind,
    pub compiler_status: String,
    pub code_or_payload: String,
}
