//! PARALLAX configuration and report types.
//!
//! A verified checkpoint transport and fork replay are not implemented. Their
//! public entry points return errors instead of fabricating observations.

use serde::{Deserialize, Serialize};

/// Standard Sui Mainnet gRPC Endpoint.
pub const SUI_GRPC_MAINNET_ENDPOINT: &str = "https://grpc.mainnet.sui.io:443";

/// Standard Sui Testnet gRPC Endpoint.
pub const SUI_GRPC_TESTNET_ENDPOINT: &str = "https://grpc.testnet.sui.io:443";

/// Internal VM 2 PARALLAX Dedicated gRPC Fork Replay Endpoint.
pub const PARALLAX_VM2_GRPC_ENDPOINT: &str = "http://10.0.1.5:50051";

// ============================================================================
// 1. Sui gRPC Architecture Types (sui.rpc.v2.SubscriptionService)
// ============================================================================

/// Request payload for `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SubscribeCheckpointsRequest {
    pub start_checkpoint_seq: Option<u64>,
    pub end_checkpoint_seq: Option<u64>,
    pub read_mask: Option<String>,
    pub include_transactions: bool,
    pub include_events: bool,
}

/// End-of-Epoch commitment metadata streamed via Sui gRPC.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcEndOfEpochData {
    pub next_epoch: u64,
    pub next_protocol_version: u64,
    pub epoch_commitments: Vec<String>,
}

/// Checkpoint payload received from `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcCheckpointData {
    pub sequence_number: u64,
    pub epoch: u64,
    pub checkpoint_digest: String,
    pub timestamp_ms: u64,
    pub network_total_transactions: u64,
    pub transaction_digests: Vec<String>,
    pub end_of_epoch_data: Option<GrpcEndOfEpochData>,
}

/// gRPC Subscription client configuration for streaming checkpoints into PARALLAX.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SuiGrpcSubscriptionConfig {
    pub grpc_endpoint: String,
    pub channel_buffer_capacity: usize,
    pub connect_timeout_ms: u64,
    pub request_timeout_ms: u64,
    pub auth_token: Option<String>,
    pub use_tls: bool,
}

impl Default for SuiGrpcSubscriptionConfig {
    fn default() -> Self {
        Self {
            grpc_endpoint: PARALLAX_VM2_GRPC_ENDPOINT.to_string(),
            channel_buffer_capacity: 10_000,
            connect_timeout_ms: 5_000,
            request_timeout_ms: 30_000,
            auth_token: None,
            use_tls: false,
        }
    }
}

// ============================================================================
// 2. PARALLAX Fork Replay State & Configuration
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OracleProviderState {
    pub provider: String, // "Pyth", "Switchboard", "Supra", "xOracle"
    pub price_usd: f64,
    pub confidence_usd: f64,
    pub staleness_ms: u64,
    pub is_stale: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DynamicFieldIsolationState {
    pub parent_object_id: String,
    pub dynamic_field_count: usize,
    pub has_orphaned_keys: bool,
    pub has_type_collision: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParallaxForkConfig {
    pub vm_endpoint: String,
    pub grpc_endpoint: String,
    pub use_grpc_streaming: bool,
    pub checkpoint_start: u64,
    pub checkpoint_end: u64,
    pub simulated_oracle_lag_ms: u64,
    pub protocols: Vec<String>,
    pub oracles: Vec<String>,
    pub max_parallel_dry_runs: usize,
}

impl Default for ParallaxForkConfig {
    fn default() -> Self {
        Self {
            vm_endpoint: "http://vm2-parallax-forks.shadow.internal:8080".to_string(),
            grpc_endpoint: PARALLAX_VM2_GRPC_ENDPOINT.to_string(),
            use_grpc_streaming: true,
            checkpoint_start: 54_000_000,
            checkpoint_end: 54_005_000,
            simulated_oracle_lag_ms: 15_000,
            protocols: vec![
                "NAVI_Prime".to_string(),
                "Cetus_CLMM".to_string(),
                "Suilend".to_string(),
                "DeepBook_v3".to_string(),
                "Scallop".to_string(),
                "Aftermath".to_string(),
                "Turbos".to_string(),
                "Kriya".to_string(),
                "Bucket".to_string(),
            ],
            oracles: vec![
                "Pyth".to_string(),
                "Switchboard".to_string(),
                "Supra".to_string(),
                "xOracle".to_string(),
            ],
            max_parallel_dry_runs: 100,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProtocolReplayObservation {
    pub protocol: String,
    pub checkpoint_seq: u64,
    pub oracle_price_usd: f64,
    pub spot_price_usd: f64,
    pub price_divergence_pct: f64,
    pub share_ratio_delta: f64,
    pub anomalous_dust_extracted: f64,
    pub dynamic_field_check: DynamicFieldIsolationState,
    pub oracle_states: Vec<OracleProviderState>,
    pub invariant_passed: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParallaxReplayReport {
    pub mission_id: String,
    pub fork_snapshot_sha256: String,
    pub checkpoints_replayed: u64,
    pub protocols_evaluated: Vec<String>,
    pub oracles_evaluated: Vec<String>,
    pub simulated_oracle_lag_ms: u64,
    pub total_anomalous_extraction_usd: f64,
    pub observations: Vec<ProtocolReplayObservation>,
    pub reproduced_on_fork: bool,
    pub temporal_window: String,
    pub status: String,
    pub grpc_streaming_active: bool,
    pub grpc_endpoint_used: String,
    pub timestamp: String,
}

// ============================================================================
// 3. PARALLAX Fork Runner Implementation
// ============================================================================

pub struct ParallaxForkRunner {
    config: ParallaxForkConfig,
}

impl ParallaxForkRunner {
    pub fn new(config: ParallaxForkConfig) -> Self {
        Self { config }
    }

    /// Returns an error until a verified local checkpoint transport exists.
    pub async fn subscribe_checkpoints_grpc(
        &self,
        _request: SubscribeCheckpointsRequest,
    ) -> Result<Vec<GrpcCheckpointData>, String> {
        Err("PARALLAX gRPC checkpoint transport is unavailable; no stream was opened".to_string())
    }

    /// Returns an error until fork replay and its provenance are verified.
    pub async fn replay_checkpoints(
        &self,
        _mission_id: &str,
        _custom_protocols: Option<&[&str]>,
    ) -> Result<ParallaxReplayReport, String> {
        let mode = if self.config.use_grpc_streaming {
            "gRPC"
        } else {
            "offline"
        };
        Err(format!("PARALLAX {mode} replay is unavailable; no fork was accessed"))
    }
}
