//! Framework Capability Registry & Oracle-Hole Definitions for all 10 Native Sui/Move Tools.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum VerificationFramework {
    ConcolicConcolic,
    MovyFuzzer,
    AsymptoticSuiProver,
    BoogieZ3Cvc5Smt,
    CertoraCvlm,
    RevelaSuiDecompiler,
    ParallaxSuiFork,
    SkryTreeSitterMove,
    SuiGrpcEdss,
    CargoFuzzLibFuzzer,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CapabilityProfile {
    pub framework: VerificationFramework,
    pub solver_family: String,
    pub reliability_score: f64,
    pub timeout_secs: u64,
    pub oracle_hole: String,
    pub swarm_mitigation: String,
}
