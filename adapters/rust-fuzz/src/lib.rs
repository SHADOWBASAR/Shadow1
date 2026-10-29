//! Internal `cargo-fuzz` / `libFuzzer` Harnesses for Rust Workspace Parsers & IPC Envelopes.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RustFuzzTargetConfig {
    pub target_name: String,
    pub max_len: usize,
    pub timeout_secs: u32,
    pub sanitizers: Vec<String>,
}
