//! Authoritative Sui Move Compiler Diagnostic & Bytecode Digest Extractor.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompiledPackageArtifact {
    pub package_name: String,
    pub package_digest: String,
    pub modules: Vec<String>,
    pub edition: String,
}
