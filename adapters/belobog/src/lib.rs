//! Containerized IPC Adapter for Belobog Concolic Engine & Movy Fuzzer.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BelobogExecutionTelemetry {
    pub paths_explored: u64,
    pub branches_inverted: u64,
    pub hot_potato_paired: bool,
    pub entry_abort_rate: f64,
}

impl BelobogExecutionTelemetry {
    pub fn is_valid_execution(&self) -> bool {
        self.paths_explored > 1 && self.entry_abort_rate <= 0.98
    }
}
