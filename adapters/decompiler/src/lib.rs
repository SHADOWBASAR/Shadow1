//! Verichains `revela_sui` Bytecode Decompiler & AST Upgrade-Diff Adapter.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DecompiledModuleArtifact {
    pub module_name: String,
    pub bytecode_sha256: String,
    pub decompiled_fn_ratio: f64,
    pub struct_layout_complete: bool,
    pub source_fidelity: String,
}
