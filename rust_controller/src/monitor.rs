//! Live Telemetry & Storage Mesh Monitor for the Consolidated 12-vCPU / 96 GB RAM Master VM
//! (`shadow-control`, `34.159.186.173`, `europe-west3-a`, Project `shadow-511912`).
//!
//! Queries the real-time telemetry & Prometheus daemon (`:9090` / `:9101` or via SSH fallback)
//! and reports:
//! - CPU load across all 12 vCPUs & physical RSS RAM per process (`movy`, `sui-fork-real`,
//!   `sui-prover`, `z3`, `cvc5`, `revela`, `shadow-rust-controller`, `neo4j`, `otelopscol`),
//! - Per-second Movy (`TreeTracer` + LCOV) & 8 orthogonal verification frameworks throughput,
//! - Multi-GB Mainnet Checkpoint Fork (`sui-fork-real` + `mdbx.dat` + `/dev/shm` Zero-Copy caches),
//! - Synchronisation status of Cloud Spanner (`shadow-spanner-free/shadow_graph_from_513712`), BigQuery (`shadow_asi_arch`),
//!   Neo4j (`127.0.0.1:7687`), Graphnosis (`.gai`), Cognee ECL, Sophia III, Knowdit/ReX/ItyFuzz, and Kùzu (`<15 µs`).

use serde::{Deserialize, Serialize};
use std::process::Command;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LiveTelemetryConfig {
    pub vm1_ip: String,
    pub vm1_port: u16,
    pub prometheus_port: u16,
    pub gcp_project_vm1: String,
    pub gcp_zone_vm1: String,
    pub vm1_instance_name: String,
    pub spanner_instance: String,
    pub spanner_database: String,
    pub spanner_doc_table: String,
    pub subagent_model: String,
    pub frameworks_count: u8,
    pub verified_shared_objects: Vec<String>,
}

impl Default for LiveTelemetryConfig {
    fn default() -> Self {
        let vm1_ip = std::env::var("SHADOW_CONTROL_HOST")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "10.156.0.2".to_string());
        let subagent_model = std::env::var("SHADOW_SUBAGENT_MODEL")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "model-router".to_string());
        Self {
            vm1_ip,
            vm1_port: 9090,
            prometheus_port: 9101,
            gcp_project_vm1: crate::storage_router::resolve_canonical_bq_project(),
            gcp_zone_vm1: "europe-west3-a".to_string(),
            vm1_instance_name: "shadow-control".to_string(),
            spanner_instance: "shadow-spanner-free".to_string(),
            spanner_database: "shadow_graph_from_513712".to_string(),
            spanner_doc_table: "ShadowDocumentationIndex".to_string(),
            subagent_model,
            frameworks_count: 10,
            verified_shared_objects: vec![
                "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f".to_string(), // Cetus GlobalConfig
                "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab".to_string(), // Cetus USDC/SUI
                "0x03d7739b33fe221a830ff101042fa81fd19188feca04a335f7dea4e37c0fca81".to_string(), // Cetus USDC/SUI 2
                "0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d".to_string(), // DeepBook v3 Registry
                "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407".to_string(), // DeepBook v3 Pool
                "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9".to_string(), // Scallop Market
                "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7".to_string(), // Scallop Version
                "0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1".to_string(), // Suilend LendingMarket
                "0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe".to_string(), // NAVI Storage
                "0x0000000000000000000000000000000000000000000000000000000000000006".to_string(), // Clock
                "0x0000000000000000000000000000000000000000000000000000000000000005".to_string(), // SuiSystemState
            ],
        }
    }
}

pub struct LiveMonitor {
    pub config: LiveTelemetryConfig,
}

impl LiveMonitor {
    pub fn new(config: LiveTelemetryConfig) -> Self {
        Self { config }
    }

    /// Constructs a canonical `shadow_observability::TelemetrySpan` for framework or telemetry execution.
    pub fn build_telemetry_span(
        &self,
        trace_id: impl Into<String>,
        component: impl Into<String>,
        latency_ms: f64,
        tokens_consumed: u32,
        success: bool,
    ) -> shadow_observability::TelemetrySpan {
        shadow_observability::TelemetrySpan {
            trace_id: trace_id.into(),
            component: component.into(),
            latency_ms,
            tokens_consumed,
            success,
        }
    }

    /// Exports the 9-link system reliability & Markov cascade baseline from `shadow_observability`.
    pub fn system_reliability_baseline(&self) -> serde_json::Value {
        serde_json::json!({
            "system_total_availability": shadow_observability::SYSTEM_TOTAL_AVAILABILITY,
            "tool_cluster_failure_prob": shadow_observability::TOOL_CLUSTER_FAILURE_PROB,
            "monthly_high_or_crit_prob": shadow_observability::MONTHLY_HIGH_OR_CRIT_PROB,
            "cascade_bounty_given_defect_prob": shadow_observability::CASCADE_BOUNTY_GIVEN_DEFECT_PROB,
            "subagent_model": self.config.subagent_model,
            "vm1_instance": self.config.vm1_instance_name,
            "gcp_project": self.config.gcp_project_vm1,
            "vm1_port": self.config.vm1_port,
            "prometheus_port": self.config.prometheus_port,
        })
    }

    /// Validates that the configuration adheres to the canonical master VM topology
    /// and active OpenClaw / Foundry model directives (`model-router`, `gpt-6.2-astra`, `gpt-6-astra`, `gpt-6.1-sol`).
    pub fn validate_master_topology(&self) -> Result<(), String> {
        let allowed_hosts = ["10.156.0.2", "127.0.0.1", "shadow-control", "34.159.186.173"];
        if !allowed_hosts.contains(&self.config.vm1_ip.as_str()) {
            return Err(format!("Invalid master VM IP/host: {}", self.config.vm1_ip));
        }
        if self.config.vm1_instance_name != "shadow-control" {
            return Err(format!("Invalid master VM instance: {}", self.config.vm1_instance_name));
        }
        if self.config.gcp_project_vm1 != "shadow-511912" {
            return Err(format!("Invalid GCP project: {}", self.config.gcp_project_vm1));
        }
        if self.config.spanner_doc_table != "ShadowDocumentationIndex" {
            return Err(format!("Invalid Spanner documentation index table: {}", self.config.spanner_doc_table));
        }
        if self.config.frameworks_count != 10 {
            return Err(format!("Expected 10 frameworks, found {}", self.config.frameworks_count));
        }
        let allowed_models = [
            "model-router",
            "shadow-foundry/model-router",
            "gpt-6.2-astra",
            "shadow-foundry/gpt-6.2-astra",
            "gpt62astra/gpt-6.2-astra",
            "gpt-6-astra",
            "gpt-6.1-sol",
            "shadow-foundry",
            "shadow-foundry-astra",
            "shadow-foundry-sol",
            "gemini-2.5-flash",
            "gemini-2.5-pro",
        ];
        if !allowed_models.contains(&self.config.subagent_model.as_str()) {
            return Err(format!("Invalid subagent model: {}", self.config.subagent_model));
        }
        if self.config.verified_shared_objects.len() < 10 {
            return Err(format!("Insufficient verified shared objects: {}", self.config.verified_shared_objects.len()));
        }
        Ok(())
    }

    /// Queries the live telemetry JSON from `127.0.0.1:9090/state` with automatic
    /// fallback to `gcloud compute ssh ... python3 /opt/shadow/telemetry_agent.py --once`.
    pub async fn fetch_vm1_telemetry(&self) -> Result<serde_json::Value, String> {
        let poll_start = std::time::Instant::now();
        let url = format!("http://{}:{}/state", self.config.vm1_ip, self.config.vm1_port);
        if let Ok(client) = reqwest::Client::builder()
            .timeout(std::time::Duration::from_secs(4))
            .build()
        {
            if let Ok(resp) = client.get(&url).send().await {
                if let Ok(mut json_val) = resp.json::<serde_json::Value>().await {
                    let span = self.build_telemetry_span(
                        "vm1-telemetry-poll-http",
                        "LiveMonitor::fetch_vm1_telemetry",
                        poll_start.elapsed().as_secs_f64() * 1000.0,
                        0,
                        true,
                    );
                    if let Some(obj) = json_val.as_object_mut() {
                        obj.insert("transport".to_string(), serde_json::json!("http_direct_9090"));
                        obj.insert("telemetry_span".to_string(), serde_json::to_value(&span).unwrap_or_default());
                        obj.insert("reliability_baseline".to_string(), self.system_reliability_baseline());
                    }
                    return Ok(json_val);
                }
            }
        }

        // Fallback to direct SSH query against `User@127.0.0.1` using `~/.ssh/google_compute_engine`
        let home_dir = std::env::var("USERPROFILE")
            .or_else(|_| std::env::var("HOME"))
            .unwrap_or_else(|_| "C:\\Users\\User".to_string());
        let ssh_key = format!("{}\\.ssh\\google_compute_engine", home_dir);
        let output = Command::new("ssh")
            .arg("-i")
            .arg(&ssh_key)
            .arg("-o")
            .arg("StrictHostKeyChecking=no")
            .arg("-o")
            .arg("ConnectTimeout=10")
            .arg(format!("User@{}", self.config.vm1_ip))
            .arg("python3 /opt/shadow/telemetry_agent.py --once")
            .output()
            .map_err(|e| format!("Failed to spawn ssh: {}", e))?;

        let stdout = String::from_utf8_lossy(&output.stdout);
        if let Some(idx) = stdout.find('{') {
            let mut parsed: serde_json::Value = serde_json::from_str(&stdout[idx..])
                .map_err(|e| format!("Invalid JSON from telemetry_agent.py: {}", e))?;
            let span = self.build_telemetry_span(
                "vm1-telemetry-poll-ssh",
                "LiveMonitor::fetch_vm1_telemetry",
                poll_start.elapsed().as_secs_f64() * 1000.0,
                0,
                true,
            );
            if let Some(obj) = parsed.as_object_mut() {
                obj.insert("transport".to_string(), serde_json::json!("ssh_direct_telemetry_agent"));
                obj.insert("telemetry_span".to_string(), serde_json::to_value(&span).unwrap_or_default());
                obj.insert("reliability_baseline".to_string(), self.system_reliability_baseline());
            }
            Ok(parsed)
        } else {
            Err(format!(
                "Telemetry agent returned no JSON (exit {:?}): {}",
                output.status.code(),
                String::from_utf8_lossy(&output.stderr)
            ))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_master_topology_validation() {
        let monitor = LiveMonitor::new(LiveTelemetryConfig::default());
        assert!(monitor.validate_master_topology().is_ok());
        assert_eq!(monitor.config.frameworks_count, 10);
        assert_eq!(monitor.config.subagent_model, "model-router");
        assert_eq!(monitor.config.spanner_doc_table, "ShadowDocumentationIndex");
        assert!(
            matches!(monitor.config.vm1_ip.as_str(), "10.156.0.2" | "127.0.0.1" | "shadow-control"),
            "unexpected default vm1_ip: {}",
            monitor.config.vm1_ip
        );
        assert_eq!(monitor.config.vm1_instance_name, "shadow-control");
        assert_eq!(monitor.config.gcp_project_vm1, "shadow-511912");
        assert!(monitor.config.verified_shared_objects.len() >= 10);

        for active_model in [
            "model-router",
            "shadow-foundry/model-router",
            "gpt-6.2-astra",
            "shadow-foundry/gpt-6.2-astra",
            "gpt62astra/gpt-6.2-astra",
            "gpt-6-astra",
            "gpt-6.1-sol",
        ] {
            let mut cfg = LiveTelemetryConfig::default();
            cfg.subagent_model = active_model.to_string();
            assert!(
                LiveMonitor::new(cfg).validate_master_topology().is_ok(),
                "active OpenClaw/Foundry model '{}' must be allowed",
                active_model
            );
        }

        let mut bad_cfg = LiveTelemetryConfig::default();
        bad_cfg.subagent_model = "gemini-3.8-flash".to_string();
        assert!(LiveMonitor::new(bad_cfg).validate_master_topology().is_err());

        let span = monitor.build_telemetry_span("trace-001", "daemon_iter", 42.5, 0, true);
        assert_eq!(span.trace_id, "trace-001");
        assert!(span.success);
        let baseline = monitor.system_reliability_baseline();
        assert!((baseline["system_total_availability"].as_f64().unwrap() - 0.9969).abs() < 1e-6);
        assert!((baseline["cascade_bounty_given_defect_prob"].as_f64().unwrap() - 0.4120).abs() < 1e-6);
    }
}
