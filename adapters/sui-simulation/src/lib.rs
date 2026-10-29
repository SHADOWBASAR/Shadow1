//! Tonic gRPC HTTP/2 Client & PARALLAX `sui-fork` State-Snapshot Replayer.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParallaxReplayReport {
    pub checkpoint_seq: u64,
    pub fresh_snapshot_repros: u32,
    pub reproducibility_score: f64,
    pub delta_accum_net: f64,
    pub gas_cost_mist: u64,
}
