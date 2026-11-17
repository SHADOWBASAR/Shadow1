//! Tonic gRPC HTTP/2 Client & PARALLAX `sui-fork` State-Snapshot Replayer.
use serde::{Deserialize, Serialize};
use std::io::{Read, Write};
use std::net::{TcpStream, ToSocketAddrs};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

pub const HTTP2_CLIENT_CONNECTION_PREFACE: &[u8] = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n";
pub const HTTP2_EMPTY_SETTINGS_FRAME: [u8; 9] = [0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00];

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

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Http2ProbeReport {
    pub endpoint_uri: String,
    pub remote_addr: String,
    pub http2_preface_sent: bool,
    pub http2_settings_frame_received: bool,
    pub server_bytes_read: usize,
    pub latency_ms: u64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ParallaxForkStatus {
    pub binary_path: String,
    pub rpc_addr: String,
    pub checkpoint_sequence_number: Option<u64>,
    pub epoch: Option<u64>,
    pub timestamp_ms: Option<u64>,
    pub raw_json: serde_json::Value,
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

    /// Probes the target Tonic gRPC endpoint with a bounded TCP connect timeout and an explicit
    /// HTTP/2 connection preface (`PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n`) + SETTINGS frame handshake.
    pub fn probe_http2_endpoint(&self, timeout_ms: u64) -> Result<Http2ProbeReport, SimulationStatus> {
        let uri = self.endpoint.uri();
        let authority = extract_authority(&uri).ok_or_else(|| {
            SimulationStatus::Offline(format!("invalid gRPC endpoint URI: {}", uri))
        })?;

        let timeout = Duration::from_millis(timeout_ms.max(50));
        let start = Instant::now();

        let addrs: Vec<_> = authority
            .to_socket_addrs()
            .map_err(|e| {
                SimulationStatus::Offline(format!(
                    "failed resolving gRPC endpoint {} ({}): {}",
                    uri, authority, e
                ))
            })?
            .collect();

        let Some(first_addr) = addrs.first().copied() else {
            return Err(SimulationStatus::Offline(format!(
                "no socket addresses resolved for {}",
                uri
            )));
        };

        let mut last_err = None;
        let mut connected: Option<TcpStream> = None;
        let mut used_addr = first_addr;
        for addr in addrs {
            match TcpStream::connect_timeout(&addr, timeout) {
                Ok(stream) => {
                    used_addr = addr;
                    connected = Some(stream);
                    break;
                }
                Err(e) => {
                    last_err = Some(e);
                }
            }
        }

        let mut stream = connected.ok_or_else(|| {
            SimulationStatus::Offline(format!(
                "gRPC server at {} is unreachable: {}",
                uri,
                last_err
                    .map(|e| e.to_string())
                    .unwrap_or_else(|| "connection failed".to_string())
            ))
        })?;

        let _ = stream.set_read_timeout(Some(timeout));
        let _ = stream.set_write_timeout(Some(timeout));

        let mut preface = Vec::with_capacity(
            HTTP2_CLIENT_CONNECTION_PREFACE.len() + HTTP2_EMPTY_SETTINGS_FRAME.len(),
        );
        preface.extend_from_slice(HTTP2_CLIENT_CONNECTION_PREFACE);
        preface.extend_from_slice(&HTTP2_EMPTY_SETTINGS_FRAME);

        stream.write_all(&preface).map_err(|e| {
            SimulationStatus::Offline(format!(
                "failed sending HTTP/2 connection preface to {}: {}",
                uri, e
            ))
        })?;
        let _ = stream.flush();

        let mut buf = [0u8; 512];
        let n = stream.read(&mut buf).map_err(|e| {
            SimulationStatus::Offline(format!(
                "failed reading HTTP/2 server preface from {}: {}",
                uri, e
            ))
        })?;

        if n == 0 {
            return Err(SimulationStatus::Offline(format!(
                "gRPC endpoint {} closed connection before HTTP/2 SETTINGS",
                uri
            )));
        }

        let received = &buf[..n];
        if received.starts_with(b"HTTP/1.") {
            return Err(SimulationStatus::WithheldUnverified(format!(
                "endpoint {} responded with HTTP/1.x instead of pure HTTP/2 Tonic gRPC",
                uri
            )));
        }

        let is_http2_settings = received.len() >= 9 && received[3] == 0x04;
        if !is_http2_settings {
            return Err(SimulationStatus::WithheldUnverified(format!(
                "endpoint {} did not return an HTTP/2 SETTINGS frame (received {} bytes)",
                uri, n
            )));
        }

        Ok(Http2ProbeReport {
            endpoint_uri: uri,
            remote_addr: used_addr.to_string(),
            http2_preface_sent: true,
            http2_settings_frame_received: true,
            server_bytes_read: n,
            latency_ms: start.elapsed().as_millis() as u64,
        })
    }

    /// Invokes `sui-fork-real status --json --rpc-addr 127.0.0.1:<port>` to inspect live PARALLAX fork state.
    pub fn check_fork_binary_status(
        binary_path: &str,
        checkpoint_port: u16,
    ) -> Result<ParallaxForkStatus, SimulationStatus> {
        let resolved_bin = resolve_binary(binary_path).ok_or_else(|| {
            SimulationStatus::Offline(format!(
                "sui-fork-real binary not found at {}",
                binary_path
            ))
        })?;

        let rpc_addr = format!("127.0.0.1:{}", checkpoint_port);
        let output = Command::new(&resolved_bin)
            .args(["status", "--json", "--rpc-addr", &rpc_addr])
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .output()
            .map_err(|e| {
                SimulationStatus::Offline(format!(
                    "failed executing {} status --json --rpc-addr {}: {}",
                    resolved_bin.display(),
                    rpc_addr,
                    e
                ))
            })?;

        let stdout = String::from_utf8_lossy(&output.stdout).to_string();
        let stderr = String::from_utf8_lossy(&output.stderr).to_string();

        if !output.status.success() {
            return Err(SimulationStatus::Offline(format!(
                "sui-fork-real status exited with {:?} for {}: {}",
                output.status.code(),
                rpc_addr,
                if stderr.trim().is_empty() {
                    stdout.trim()
                } else {
                    stderr.trim()
                }
            )));
        }

        let raw_json: serde_json::Value = serde_json::from_str(stdout.trim()).map_err(|e| {
            SimulationStatus::WithheldUnverified(format!(
                "sui-fork-real status emitted invalid JSON for {}: {} (raw: {})",
                rpc_addr,
                e,
                stdout.trim()
            ))
        })?;

        let checkpoint_sequence_number = raw_json
            .get("checkpoint_sequence_number")
            .or_else(|| raw_json.get("checkpoint"))
            .or_else(|| raw_json.get("checkpointSequenceNumber"))
            .and_then(|v| v.as_u64());
        let epoch = raw_json.get("epoch").and_then(|v| v.as_u64());
        let timestamp_ms = raw_json
            .get("timestamp_ms")
            .or_else(|| raw_json.get("timestamp"))
            .and_then(|v| v.as_u64());

        Ok(ParallaxForkStatus {
            binary_path: resolved_bin.display().to_string(),
            rpc_addr,
            checkpoint_sequence_number,
            epoch,
            timestamp_ms,
            raw_json,
        })
    }

    /// Performs live HTTP/2 Tonic endpoint verification before simulation.
    /// Returns `SimulationStatus::Offline` when unreachable, or `WithheldUnverified` when
    /// only the HTTP/2 transport handshake was probed without an async Tonic protobuf RPC response.
    pub fn simulate_ptb(&self, ptb_bytes: &[u8]) -> Result<ParallaxReplayReport, SimulationStatus> {
        let probe = self.probe_http2_endpoint(350)?;
        if ptb_bytes.is_empty() {
            return Err(SimulationStatus::WithheldUnverified(
                "cannot simulate empty PTB payload".to_string(),
            ));
        }
        Err(SimulationStatus::WithheldUnverified(format!(
            "HTTP/2 Tonic endpoint {} is reachable ({} bytes SETTINGS handshake), full protobuf SimulateTransaction RPC requires async Tonic client",
            probe.endpoint_uri, probe.server_bytes_read
        )))
    }
}

fn extract_authority(uri: &str) -> Option<&str> {
    let trimmed = uri.trim();
    if trimmed.is_empty() {
        return None;
    }
    let without_scheme = trimmed
        .strip_prefix("http://")
        .or_else(|| trimmed.strip_prefix("https://"))
        .unwrap_or(trimmed);
    let authority = without_scheme.split(['/', '?', '#']).next()?.trim();
    if authority.is_empty() || !authority.contains(':') {
        return None;
    }
    Some(authority)
}

fn resolve_binary(binary_path: &str) -> Option<PathBuf> {
    let raw = binary_path.trim();
    if raw.is_empty() {
        return None;
    }
    let p = Path::new(raw);
    if raw.contains('/') || raw.contains('\\') {
        return if p.is_file() {
            Some(p.to_path_buf())
        } else {
            None
        };
    }
    if p.is_file() {
        return Some(p.to_path_buf());
    }
    let path_var = std::env::var_os("PATH")?;
    for dir in std::env::split_paths(&path_var) {
        let candidate = dir.join(raw);
        if candidate.is_file() {
            return Some(candidate);
        }
        #[cfg(windows)]
        if p.extension().is_none() {
            for ext in ["exe", "cmd", "bat"] {
                let with_ext = dir.join(format!("{}.{}", raw, ext));
                if with_ext.is_file() {
                    return Some(with_ext);
                }
            }
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;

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
        let closed_listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let closed_port = closed_listener.local_addr().unwrap().port();
        drop(closed_listener);
        let client = SuiSimulationClient::new(GrpcEndpointKind::Custom(format!(
            "http://127.0.0.1:{}",
            closed_port
        )));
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

    #[test]
    fn test_probe_http2_endpoint_offline_and_live_handshake() {
        // Offline closed port
        let listener_closed = TcpListener::bind("127.0.0.1:0").unwrap();
        let closed_port = listener_closed.local_addr().unwrap().port();
        drop(listener_closed);

        let offline_client = SuiSimulationClient::new(GrpcEndpointKind::Custom(format!(
            "http://127.0.0.1:{}",
            closed_port
        )));
        assert!(matches!(
            offline_client.probe_http2_endpoint(150),
            Err(SimulationStatus::Offline(_))
        ));

        // Live HTTP/2 SETTINGS server handshake
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        let handle = std::thread::spawn(move || {
            let (mut sock, _) = listener.accept().unwrap();
            let mut req_buf = [0u8; 64];
            let n = sock.read(&mut req_buf).unwrap();
            assert!(req_buf[..n].starts_with(HTTP2_CLIENT_CONNECTION_PREFACE));
            // Server HTTP/2 SETTINGS frame (length 6, type 0x04, flags 0, stream 0, MAX_CONCURRENT_STREAMS=100)
            let server_settings: [u8; 15] = [
                0x00, 0x00, 0x06, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x03, 0x00, 0x00, 0x00, 0x64,
            ];
            sock.write_all(&server_settings).unwrap();
            sock.flush().unwrap();
        });

        let live_client = SuiSimulationClient::new(GrpcEndpointKind::Custom(format!(
            "http://{}",
            addr
        )));
        let probe = live_client
            .probe_http2_endpoint(500)
            .expect("HTTP/2 SETTINGS handshake should succeed");
        assert!(probe.http2_preface_sent);
        assert!(probe.http2_settings_frame_received);
        assert_eq!(probe.server_bytes_read, 15);
        handle.join().unwrap();
    }

    #[test]
    fn test_probe_http2_endpoint_rejects_http1_response() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        let handle = std::thread::spawn(move || {
            let (mut sock, _) = listener.accept().unwrap();
            let mut buf = [0u8; 64];
            let _ = sock.read(&mut buf);
            sock.write_all(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
                .unwrap();
            sock.flush().unwrap();
        });

        let client = SuiSimulationClient::new(GrpcEndpointKind::Custom(format!("http://{}", addr)));
        let res = client.probe_http2_endpoint(500);
        assert!(matches!(res, Err(SimulationStatus::WithheldUnverified(_))));
        handle.join().unwrap();
    }

    #[test]
    fn test_check_fork_binary_status_offline_and_json_ok() {
        let missing = SuiSimulationClient::check_fork_binary_status(
            "/nonexistent/bin/sui-fork-real",
            9002,
        );
        assert!(matches!(missing, Err(SimulationStatus::Offline(_))));

        let dir = std::env::temp_dir().join(format!("shadow_fork_status_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();

        #[cfg(windows)]
        let script_path = {
            let p = dir.join("fake_fork.cmd");
            std::fs::write(
                &p,
                "@echo off\r\necho {\"checkpoint_sequence_number\":339738000,\"epoch\":1296,\"timestamp_ms\":1730000000000}\r\nexit /b 0\r\n",
            )
            .unwrap();
            p
        };
        #[cfg(not(windows))]
        let script_path = {
            use std::os::unix::fs::PermissionsExt;
            let p = dir.join("fake_fork.sh");
            std::fs::write(
                &p,
                "#!/bin/sh\necho '{\"checkpoint_sequence_number\":339738000,\"epoch\":1296,\"timestamp_ms\":1730000000000}'\nexit 0\n",
            )
            .unwrap();
            let mut perms = std::fs::metadata(&p).unwrap().permissions();
            perms.set_mode(0o755);
            std::fs::set_permissions(&p, perms).unwrap();
            p
        };

        let status = SuiSimulationClient::check_fork_binary_status(
            &script_path.to_string_lossy(),
            9002,
        )
        .expect("JSON status script should succeed");
        assert_eq!(status.rpc_addr, "127.0.0.1:9002");
        assert_eq!(status.checkpoint_sequence_number, Some(339_738_000));
        assert_eq!(status.epoch, Some(1296));
        assert_eq!(status.timestamp_ms, Some(1_730_000_000_000));

        let _ = std::fs::remove_dir_all(&dir);
    }
}
