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
use std::path::PathBuf;

/// All 13 canonical verification frameworks monitored by `LiveMonitor` (`F-28`, zero reduction).
pub const CANONICAL_FRAMEWORKS_13: [&str; 13] = [
    "Movy_Fuzzer",
    "Movy_Concolic",
    "Sui_Move_Prover",
    "Certora_cvlm",
    "Z3_cvc5_SMT",
    "Revela_Decompiler",
    "MoveScanner_Templates",
    "Skry_Datalog_CPG",
    "Knowdit_Semantics",
    "PARALLAX_Fork_Replay",
    "Skry_TreeSitter_CPG",
    "Sui_EDSS_Sensor",
    "Cargo_Fuzz_LibFuzzer",
];
pub const CANONICAL_MULTI_DEFECT_COMBOS: usize =
    crate::search_planner::CANONICAL_MULTI_DEFECT_COMBOS_489;
pub const CANONICAL_FOCUSED_MISSIONS_4D: usize =
    shadow_search_planner::FOCUSED_MISSION_SPACE as usize;

fn resolve_default_cloud_target(env_host: Option<&str>) -> String {
    if let Ok(raw) = std::env::var("SHADOW_CLOUD_TARGET") {
        let norm = raw.trim().to_ascii_lowercase();
        if matches!(norm.as_str(), "azure" | "gcp" | "edge") {
            return norm;
        }
    }
    if matches!(
        env_host,
        Some("20.91.202.61") | Some("48.217.232.252") | Some("40.90.237.97") | Some("20.83.33.78")
    ) || std::path::Path::new("/srv/shadow/prod").is_dir()
        || std::path::Path::new("/opt/shadow/current").exists()
    {
        "azure".to_string()
    } else {
        "gcp".to_string()
    }
}

fn default_cloud_target() -> String {
    resolve_default_cloud_target(None)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LiveTelemetryConfig {
    pub vm1_ip: String,
    pub vm1_port: u16,
    pub prometheus_port: u16,
    #[serde(default = "default_cloud_target")]
    pub cloud_target: String,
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
        let env_host = std::env::var("SHADOW_PRIMARY_VM_HOST")
            .or_else(|_| std::env::var("SHADOW_CONTROL_HOST"))
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty());
        let cloud_target = resolve_default_cloud_target(env_host.as_deref());
        let vm1_ip = env_host.unwrap_or_else(|| {
            if cloud_target == "azure" {
                "20.91.202.61".to_string()
            } else {
                "10.156.0.2".to_string()
            }
        });
        let gcp_project_vm1 = if cloud_target == "azure" {
            std::env::var("SHADOW_AZURE_RESOURCE_GROUP")
                .ok()
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| "SHADOW-CONTROL_GROUP".to_string())
        } else {
            crate::storage_router::resolve_canonical_bq_project()
        };
        let gcp_zone_vm1 = if cloud_target == "azure" {
            "eastus-1".to_string()
        } else {
            "europe-west3-a".to_string()
        };
        let subagent_model = std::env::var("SHADOW_SUBAGENT_MODEL")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "shadow-foundry/model-router".to_string());
        Self {
            vm1_ip,
            vm1_port: 9090,
            prometheus_port: 9101,
            cloud_target,
            gcp_project_vm1,
            gcp_zone_vm1,
            vm1_instance_name: "shadow-control".to_string(),
            spanner_instance: "shadow-spanner-free".to_string(),
            spanner_database: "shadow_graph_from_513712".to_string(),
            spanner_doc_table: "ShadowDocumentationIndex".to_string(),
            subagent_model,
            frameworks_count: 13,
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

    /// Constructs a W3C Trace-Context `shadow_observability::FrameworkHandoffSpan` (`PKG-51`) measuring `IG/s`.
    pub fn build_handoff_span(
        &self,
        trace_id: impl Into<String>,
        source_framework: impl Into<String>,
        target_framework: impl Into<String>,
        generation_id: u64,
        move_package_digest: impl Into<String>,
        kl_divergence_bits: f64,
        cpu_seconds: f64,
    ) -> shadow_observability::FrameworkHandoffSpan {
        let tid = trace_id.into();
        shadow_observability::FrameworkHandoffSpan {
            span_id: format!("{}_handoff", tid),
            trace_id: tid,
            parent_span_id: None,
            source_framework: source_framework.into(),
            target_framework: target_framework.into(),
            generation_id,
            move_package_digest: move_package_digest.into(),
            prior_entropy_bits: 8.0,
            posterior_entropy_bits: (8.0 - kl_divergence_bits.max(0.0)).max(0.0),
            kl_divergence_bits,
            cpu_seconds: cpu_seconds.max(1e-3),
        }
    }

    /// Returns `(frameworks_13, combos_489, missions_796, combos_x_missions)` without reduction (`F-28`).
    pub fn full_coverage_matrix_dimensions(&self) -> (usize, usize, usize, usize) {
        let fw = CANONICAL_FRAMEWORKS_13.len();
        let combos = CANONICAL_MULTI_DEFECT_COMBOS;
        let missions = CANONICAL_FOCUSED_MISSIONS_4D;
        (fw, combos, missions, combos * missions)
    }

    /// Exports the 9-link system reliability & Markov cascade baseline from `shadow_observability`.
    pub fn system_reliability_baseline(&self) -> serde_json::Value {
        let (fw_13, combos_489, missions_796, matrix_cells) =
            self.full_coverage_matrix_dimensions();
        serde_json::json!({
            "system_total_availability": shadow_observability::SYSTEM_TOTAL_AVAILABILITY,
            "tool_cluster_failure_prob": shadow_observability::TOOL_CLUSTER_FAILURE_PROB,
            "monthly_high_or_crit_prob": shadow_observability::MONTHLY_HIGH_OR_CRIT_PROB,
            "cascade_bounty_given_defect_prob": shadow_observability::CASCADE_BOUNTY_GIVEN_DEFECT_PROB,
            "subagent_model": self.config.subagent_model,
            "cloud_target": self.config.cloud_target,
            "vm1_instance": self.config.vm1_instance_name,
            "gcp_project": self.config.gcp_project_vm1,
            "vm1_port": self.config.vm1_port,
            "prometheus_port": self.config.prometheus_port,
            "frameworks_count": self.config.frameworks_count,
            "canonical_frameworks_13": CANONICAL_FRAMEWORKS_13,
            "canonical_frameworks_count": fw_13,
            "multi_defect_combos_489": combos_489,
            "focused_missions_796": missions_796,
            "mission_combo_matrix_size": matrix_cells,
            "filter_drops": Self::filter_drop_telemetry(),
        })
    }

    /// Production reader for mission-filter and 4D search-space drop counters (PKG-74).
    pub fn filter_drop_telemetry() -> serde_json::Value {
        let f = crate::mission_filter::get_filter_drop_stats();
        let s = crate::search_space_4d::get_search_space_drop_stats();
        serde_json::json!({
            "mission_filter": {
                "empty_target": f.empty_target,
                "system_or_test_address": f.system_or_test_address,
                "stdlib_or_compiler_test_package": f.stdlib_or_compiler_test_package,
                "belobog_target": f.belobog_target,
                "rejected_exact_module": f.rejected_exact_module,
                "test_module": f.test_module,
                "rejected_module_substring": f.rejected_module_substring,
                "test_function": f.test_function,
                "unverified_module_hint": f.unverified_module_hint,
                "total_drops": f.total_drops,
            },
            "search_space_4d": {
                "unmapped_non_defi_module_hint": s.unmapped_non_defi_module_hint,
                "non_production_defi_target": s.non_production_defi_target,
                "unmatched_protocol_tuple": s.unmatched_protocol_tuple,
                "total_drops": s.total_drops,
            },
        })
    }

    /// Validates that the configuration adheres to the canonical Dual-Cloud (GCP + Azure `40.90.237.97`)
    /// master VM topology and active Foundry-only model directives (`shadow-foundry/model-router`,
    /// `shadow-foundry/gpt-6.2-astra`).
    pub fn validate_master_topology(&self) -> Result<(), String> {
        let cloud = self.config.cloud_target.trim().to_ascii_lowercase();
        let allowed_hosts = [
            "10.156.0.2",
            "127.0.0.1",
            "shadow-control",
            "shadow-spot-control",
            "instance-20261210-151437",
            "34.159.186.173",
            "35.234.72.132",
            "34.179.193.198",
            "20.91.202.61",
            "48.217.232.252",
            "40.90.237.97",
            "20.83.33.78",
        ];
        let azure_vnet_ip = std::env::var("SHADOW_AZURE_VNET_IP")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty());
        let host_ok = allowed_hosts.contains(&self.config.vm1_ip.as_str())
            || azure_vnet_ip.as_deref() == Some(self.config.vm1_ip.as_str());
        if !host_ok {
            return Err(format!("Invalid master VM IP/host: {}", self.config.vm1_ip));
        }
        let allowed_instances = [
            "shadow-control",
            "shadow-spot-control",
            "instance-20261210-151437",
            "shadow-azure-primary",
            "shadow-vm2-replacement",
        ];
        if !allowed_instances.contains(&self.config.vm1_instance_name.as_str()) {
            return Err(format!(
                "Invalid master VM instance: {}",
                self.config.vm1_instance_name
            ));
        }
        match cloud.as_str() {
            "gcp" => {
                if !matches!(
                    self.config.gcp_project_vm1.as_str(),
                    "shadow-511912"
                        | "project-6edb9a2f-24f9-4dec-a8c"
                        | "shadow1-517117"
                        | "cs-poc-ztew0bop6s0tpsplajemt7d"
                ) {
                    return Err(format!(
                        "Invalid GCP project: {}",
                        self.config.gcp_project_vm1
                    ));
                }
            }
            "azure" => {
                if !matches!(
                    self.config.gcp_project_vm1.as_str(),
                    "SHADOW-CONTROL_GROUP"
                        | "shadow2222"
                        | "shads"
                        | "AZURE-SIGNUP-RG"
                        | "shadow-511912"
                        | "project-6edb9a2f-24f9-4dec-a8c"
                        | "shadow1-517117"
                        | "cs-poc-ztew0bop6s0tpsplajemt7d"
                ) {
                    return Err(format!(
                        "Invalid Azure resource group / project: {}",
                        self.config.gcp_project_vm1
                    ));
                }
            }
            other => {
                return Err(format!("Unsupported cloud target: {}", other));
            }
        }
        if self.config.spanner_doc_table != "ShadowDocumentationIndex" {
            return Err(format!(
                "Invalid Spanner documentation index table: {}",
                self.config.spanner_doc_table
            ));
        }
        if !(10..=14).contains(&self.config.frameworks_count) {
            return Err(format!(
                "Expected 10..=14 frameworks, found {}",
                self.config.frameworks_count
            ));
        }
        let allowed_models = [
            "shadow-foundry/model-router",
            "shadow-foundry/gpt-6.2-astra",
        ];
        if !allowed_models.contains(&self.config.subagent_model.as_str()) {
            return Err(format!(
                "Invalid subagent model: {}",
                self.config.subagent_model
            ));
        }
        if self.config.verified_shared_objects.len() < 10 {
            return Err(format!(
                "Insufficient verified shared objects: {}",
                self.config.verified_shared_objects.len()
            ));
        }
        Ok(())
    }

    /// Resolves platform-neutral `(ssh_key_path, ssh_target, remote_telemetry_cmd)` for SSH telemetry fallback.
    pub fn build_ssh_telemetry_command_args(
        cfg: &LiveTelemetryConfig,
    ) -> (PathBuf, String, String) {
        let home_dir = std::env::var("HOME")
            .or_else(|_| std::env::var("USERPROFILE"))
            .unwrap_or_else(|_| ".".to_string());
        let is_azure = cfg.cloud_target.eq_ignore_ascii_case("azure")
            || matches!(
                cfg.vm1_ip.as_str(),
                "20.91.202.61" | "48.217.232.252" | "40.90.237.97" | "20.83.33.78"
            );

        let ssh_key = std::env::var("SHADOW_SSH_KEY_PATH")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                let ssh_dir = PathBuf::from(&home_dir).join(".ssh");
                if is_azure {
                    let azure_key = ssh_dir.join("shadow-control_key.pem");
                    if azure_key.exists() {
                        azure_key
                    } else {
                        let dl_key = PathBuf::from(&home_dir)
                            .join("Downloads")
                            .join("shadow-control_key.pem");
                        if dl_key.exists() {
                            dl_key
                        } else {
                            azure_key
                        }
                    }
                } else {
                    ssh_dir.join("google_compute_engine")
                }
            });

        let ssh_user = std::env::var("SHADOW_SSH_USER")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| {
                if is_azure {
                    "azureuser".to_string()
                } else {
                    "User".to_string()
                }
            });

        let agent_path = std::env::var("SHADOW_TELEMETRY_AGENT_PATH")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "/opt/shadow/telemetry_agent.py".to_string());

        (
            ssh_key,
            format!("{}@{}", ssh_user, cfg.vm1_ip),
            format!("python3 {} --once", agent_path),
        )
    }

    /// Queries the live telemetry JSON from `127.0.0.1:9090/state` (or Azure/GCP `:9090/state`)
    /// with automatic platform-neutral SSH fallback (`build_ssh_telemetry_command_args`).
    pub async fn fetch_vm1_telemetry(&self) -> Result<serde_json::Value, String> {
        let poll_start = std::time::Instant::now();
        let url = format!(
            "http://{}:{}/state",
            self.config.vm1_ip, self.config.vm1_port
        );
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
                        obj.insert(
                            "transport".to_string(),
                            serde_json::json!("http_direct_9090"),
                        );
                        obj.insert(
                            "telemetry_span".to_string(),
                            serde_json::to_value(&span).unwrap_or_default(),
                        );
                        obj.insert(
                            "reliability_baseline".to_string(),
                            self.system_reliability_baseline(),
                        );
                    }
                    return Ok(json_val);
                }
            }
        }

        // Platform-neutral SSH fallback (honors SHADOW_SSH_KEY_PATH / SHADOW_SSH_USER / SHADOW_TELEMETRY_AGENT_PATH)
        let (ssh_key, ssh_target, remote_cmd) =
            Self::build_ssh_telemetry_command_args(&self.config);
        if !ssh_key.is_empty() {
            let _ = tokio::fs::try_exists(&ssh_key).await;
        }
        let output = tokio::time::timeout(
            std::time::Duration::from_secs(12),
            tokio::process::Command::new("ssh")
                .arg("-i")
                .arg(&ssh_key)
                .arg("-o")
                .arg("StrictHostKeyChecking=no")
                .arg("-o")
                .arg("ConnectTimeout=10")
                .arg(&ssh_target)
                .arg(&remote_cmd)
                .output(),
        )
        .await
        .map_err(|_| "SSH telemetry command timed out after 12s".to_string())?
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
                obj.insert(
                    "transport".to_string(),
                    serde_json::json!("ssh_direct_telemetry_agent"),
                );
                obj.insert(
                    "telemetry_span".to_string(),
                    serde_json::to_value(&span).unwrap_or_default(),
                );
                obj.insert(
                    "reliability_baseline".to_string(),
                    self.system_reliability_baseline(),
                );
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
        assert_eq!(monitor.config.frameworks_count, 13);
        assert_eq!(CANONICAL_FRAMEWORKS_13.len(), 13);
        assert_eq!(
            monitor.full_coverage_matrix_dimensions(),
            (13, 489, 796, 389_244)
        );
        assert_eq!(monitor.config.subagent_model, "shadow-foundry/model-router");
        assert_eq!(monitor.config.spanner_doc_table, "ShadowDocumentationIndex");
        assert!(
            matches!(
                monitor.config.vm1_ip.as_str(),
                "10.156.0.2"
                    | "127.0.0.1"
                    | "shadow-control"
                    | "20.91.202.61"
                    | "48.217.232.252"
                    | "40.90.237.97"
            ),
            "unexpected default vm1_ip: {}",
            monitor.config.vm1_ip
        );
        assert_eq!(monitor.config.vm1_instance_name, "shadow-control");
        if monitor.config.cloud_target == "azure" {
            assert!(matches!(
                monitor.config.gcp_project_vm1.as_str(),
                "SHADOW-CONTROL_GROUP" | "shadow-511912" | "project-6edb9a2f-24f9-4dec-a8c"
            ));
        } else {
            assert!(matches!(
                monitor.config.gcp_project_vm1.as_str(),
                "shadow-511912"
                    | "project-6edb9a2f-24f9-4dec-a8c"
                    | "cs-poc-ztew0bop6s0tpsplajemt7d"
            ));
        }
        assert!(monitor.config.verified_shared_objects.len() >= 10);

        for active_model in [
            "shadow-foundry/model-router",
            "shadow-foundry/gpt-6.2-astra",
        ] {
            let mut cfg = LiveTelemetryConfig::default();
            cfg.subagent_model = active_model.to_string();
            assert!(
                LiveMonitor::new(cfg).validate_master_topology().is_ok(),
                "active OpenClaw/Foundry model '{}' must be allowed",
                active_model
            );
        }

        for rejected_model in [
            "model-router",
            "gpt-6.2-astra",
            "gpt62astra/gpt-6.2-astra",
            "gpt-6-astra",
            "gpt-6.1-sol",
            "shadow-foundry",
            "shadow-foundry-astra",
            "shadow-foundry-sol",
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-3.8-flash",
        ] {
            let mut cfg = monitor.config.clone();
            cfg.subagent_model = rejected_model.to_string();
            assert_eq!(
                LiveMonitor::new(cfg).validate_master_topology(),
                Err(format!("Invalid subagent model: {}", rejected_model))
            );
        }

        // Dual-cloud Azure 40.90.237.97 topology validation & platform-neutral SSH path
        let mut azure_cfg = LiveTelemetryConfig::default();
        azure_cfg.cloud_target = "azure".to_string();
        azure_cfg.vm1_ip = "40.90.237.97".to_string();
        azure_cfg.gcp_project_vm1 = "SHADOW-CONTROL_GROUP".to_string();
        azure_cfg.gcp_zone_vm1 = "eastus-1".to_string();
        azure_cfg.subagent_model = "shadow-foundry/gpt-6.2-astra".to_string();
        assert!(LiveMonitor::new(azure_cfg.clone())
            .validate_master_topology()
            .is_ok());

        // Secondary GCP 8-vCPU Heavy Formal Node topology validation
        let mut gcp_heavy_cfg = LiveTelemetryConfig::default();
        gcp_heavy_cfg.cloud_target = "gcp".to_string();
        gcp_heavy_cfg.vm1_ip = "35.234.72.132".to_string();
        gcp_heavy_cfg.vm1_instance_name = "instance-20261210-151437".to_string();
        gcp_heavy_cfg.gcp_project_vm1 = "shadow1-517117".to_string();
        gcp_heavy_cfg.gcp_zone_vm1 = "europe-west3-b".to_string();
        gcp_heavy_cfg.subagent_model = "shadow-foundry/gpt-6.2-astra".to_string();
        assert!(LiveMonitor::new(gcp_heavy_cfg.clone())
            .validate_master_topology()
            .is_ok());

        // GCP Spot 12-vCPU Node topology validation
        let mut gcp_spot_cfg = LiveTelemetryConfig::default();
        gcp_spot_cfg.cloud_target = "gcp".to_string();
        gcp_spot_cfg.vm1_ip = "34.179.193.198".to_string();
        gcp_spot_cfg.vm1_instance_name = "shadow-spot-control".to_string();
        gcp_spot_cfg.gcp_project_vm1 = "project-6edb9a2f-24f9-4dec-a8c".to_string();
        gcp_spot_cfg.gcp_zone_vm1 = "europe-west3-a".to_string();
        gcp_spot_cfg.subagent_model = "shadow-foundry/model-router".to_string();
        assert!(LiveMonitor::new(gcp_spot_cfg.clone())
            .validate_master_topology()
            .is_ok());

        let (ssh_key, ssh_target, ssh_cmd) =
            LiveMonitor::build_ssh_telemetry_command_args(&azure_cfg);
        assert_eq!(ssh_target, "azureuser@40.90.237.97");
        assert!(ssh_cmd.contains("telemetry_agent.py --once"));
        assert!(!ssh_key.to_string_lossy().is_empty());

        let span = monitor.build_telemetry_span("trace-001", "daemon_iter", 42.5, 0, true);
        assert_eq!(span.trace_id, "trace-001");
        assert!(span.success);
        let baseline = monitor.system_reliability_baseline();
        assert!((baseline["system_total_availability"].as_f64().unwrap() - 0.9969).abs() < 1e-6);
        assert!(
            (baseline["cascade_bounty_given_defect_prob"]
                .as_f64()
                .unwrap()
                - 0.4120)
                .abs()
                < 1e-6
        );
        assert!(baseline["filter_drops"]["mission_filter"]["total_drops"].is_u64());
        assert!(baseline["filter_drops"]["search_space_4d"]["total_drops"].is_u64());
    }

    #[test]
    fn test_pkg146_replacement_topology_validation() {
        let mut cfg = LiveTelemetryConfig::default();
        cfg.cloud_target = "azure".to_string();
        cfg.vm1_ip = "20.83.33.78".to_string();
        cfg.vm1_instance_name = "shadow-vm2-replacement".to_string();
        cfg.gcp_project_vm1 = "shads".to_string();
        cfg.gcp_zone_vm1 = "centralus-1".to_string();
        assert!(LiveMonitor::new(cfg).validate_master_topology().is_ok());
    }
}
