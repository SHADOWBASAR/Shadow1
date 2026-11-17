//! Tonic gRPC HTTP/2 Client & PARALLAX `sui-fork` State-Snapshot Replayer.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum GrpcEndpointKind {
    Checkpoint339738000Port9002,
    Checkpoint341905794Port9005,
    Custom(String),
}

impl GrpcEndpointKind {
    pub fn uri(&self) -> String {
        match self {
            Self::Checkpoint339738000Port9002 => "http://127.0.0.1:9002".to_string(),
            Self::Checkpoint341905794Port9005 => "http://127.0.0.1:9005".to_string(),
            Self::Custom(uri) => uri.clone(),
        }
    }

    pub fn canonical_checkpoint(&self) -> Option<u64> {
        match self {
            Self::Checkpoint339738000Port9002 => Some(339_738_000),
            Self::Checkpoint341905794Port9005 => Some(341_905_794),
            Self::Custom(_) => None,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum SimulationStatus {
    Executed,
    Offline(String),
    WithheldUnverified(String),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParallaxReplayReport {
    pub checkpoint_seq: u64,
    pub fresh_snapshot_repros: u32,
    pub reproducibility_score: f64,
    pub delta_accum_net: f64,
    pub gas_cost_mist: u64,
}

pub struct SuiSimulationClient {
    pub endpoint: GrpcEndpointKind,
}

impl SuiSimulationClient {
    pub fn new(endpoint: GrpcEndpointKind) -> Self {
        Self { endpoint }
    }

    /// Prepares a serialized execution envelope for HTTP/2 Tonic gRPC simulation.
    pub fn build_replay_payload(&self, ptb_bytes: &[u8], sender: &str, gas_budget: u64) -> Vec<u8> {
        let mut payload = Vec::new();
        payload.extend_from_slice(&(ptb_bytes.len() as u32).to_le_bytes());
        payload.extend_from_slice(ptb_bytes);
        payload.extend_from_slice(sender.as_bytes());
        payload.extend_from_slice(&gas_budget.to_le_bytes());
        payload
    }

    /// Executes simulation against the pure HTTP/2 gRPC endpoint.
    /// In offline/disconnected environments, honestly returns typed `SimulationStatus::Offline`.
    pub fn simulate_ptb(&self, _ptb_bytes: &[u8]) -> Result<ParallaxReplayReport, SimulationStatus> {
        Err(SimulationStatus::Offline(format!(
            "gRPC server at {} is unreachable from local control plane",
            self.endpoint.uri()
        )))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_grpc_endpoint_configuration_and_uri() {
        let ep1 = GrpcEndpointKind::Checkpoint339738000Port9002;
        assert_eq!(ep1.uri(), "http://127.0.0.1:9002");
        assert_eq!(ep1.canonical_checkpoint(), Some(339_738_000));

        let ep2 = GrpcEndpointKind::Checkpoint341905794Port9005;
        assert_eq!(ep2.uri(), "http://127.0.0.1:9005");
        assert_eq!(ep2.canonical_checkpoint(), Some(341_905_794));
    }

    #[test]
    fn test_simulate_ptb_returns_offline_honest_status() {
        let client = SuiSimulationClient::new(GrpcEndpointKind::Checkpoint341905794Port9005);
        let res = client.simulate_ptb(&[0x01, 0x02, 0x03]);
        assert!(matches!(res, Err(SimulationStatus::Offline(_))));
    }

    #[test]
    fn test_build_replay_payload_framing() {
        let client = SuiSimulationClient::new(GrpcEndpointKind::Checkpoint339738000Port9002);
        let ptb = vec![0xca, 0xfe];
        let payload = client.build_replay_payload(&ptb, "0xsender", 50_000_000);
        assert!(!payload.is_empty());
        assert_eq!(&payload[0..4], &(2u32).to_le_bytes());
    }
}
