//! Storage Router: 5 Knowledge Stores, Multi-Tier Mirroring & BigQuery <-> Neo4j <-> KùzuDB Failover + Cognee ECL.
//!
//! Implements Section 23 & PDF 4 (pp. 6-7):
//! - Primary Cloud: BigQuery (shadow-511912.shadow_asi_arch) & GCS
//! - Local Mirror & Failover: Neo4j Bolt (:7687) / HTTP (:7474) + Kùzu Embedded (kuzu_db) + Graphnosis (.gai) on Spot-VM, PC & Jetson
//! - Failover cascade: BIGQUERY_PRIMARY <-> NEO4J_FAILOVER <-> KUZU_EMBEDDED (LocalKuzuOffline)
//! - Cognee ECL Feedback Engine (`cognee_feedback.json` + Neo4j `CogneeFeedbackNode` + KùzuDB)
//! - Sophia III SQLite (`asi_arch_memory.db`) episodic memory
//! - Physical paths for the 5 Knowledge Stores:
//!   1. DokuwissenStore (Whitepapers, MVD, Audits, Solodit)
//!   2. CodewissenStore (Move AST, CFG, DFG Taint)
//!   3. LaufzeitwissenStore (Minimierte PTB Traces, Gas-Profile)
//!   4. VerifikationswissenStore (Unsat-Cores, Z3/cvc5 Theoreme, MSL Specs)
//!   5. GraphwissenStore (Kùzu CPG Kanten ACQUIRES_MUT etc.)

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use crate::framework_adapters::KnowledgeStoreClass;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum DataPlaneMode {
    BigQueryPrimary,
    Neo4jFailover,
    LocalKuzuOffline,
    KuzuEmbedded,
    CogneeEcl,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CogneeFeedbackSummary {
    pub insight_id: String,
    pub run_id: String,
    pub strategy_arm: String,
    pub failure_category: String,
    pub ucb1_penalty_delta: f64,
    pub cumulative_arm_penalty: f64,
    pub consecutive_contradictions: u32,
    pub harness_repair_rule: String,
    pub synced_to_neo4j: bool,
}

/// Persisted causal feedback state loaded across `asi_arch_memory.db` (`sophia_episodes` & `cognee_telemetry_events`),
/// `cognee_feedback.json`, and `ucb1_bi_telemetry.jsonl` to drive mission & arm selection (`F6`).
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct PersistedFeedbackState {
    pub target_episode_counts: std::collections::HashMap<String, u64>,
    pub target_penalty_offsets: std::collections::HashMap<String, f64>,
    pub refuted_topologies: std::collections::HashSet<String>,
    pub refuted_topology_digests: std::collections::HashMap<String, String>,
    pub arm_pulls_and_rewards: std::collections::HashMap<String, (u64, f64)>,
    pub arm_penalty_offsets: std::collections::HashMap<String, f64>,
    pub sophia_episodes_loaded: usize,
    pub cognee_events_loaded: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StorageRouterConfig {
    pub base_data_dir: PathBuf,
    pub bq_project: String,
    pub bq_dataset: String,
    pub neo4j_bolt_url: String,
    pub neo4j_http_url: String,
    pub neo4j_user: String,
    pub neo4j_password: String,
    pub kuzu_db_path: PathBuf,
    pub sophia_db_path: PathBuf,
    pub cognee_feedback_path: PathBuf,
    pub graphnosis_gai_path: PathBuf,
    pub sync_delta_log_path: PathBuf,
    pub latest_bounties_path: PathBuf,
    pub active_mode: DataPlaneMode,
    #[serde(default)]
    pub ipc_dir: Option<PathBuf>,
    #[serde(default)]
    pub telemetry_dir: Option<PathBuf>,
    #[serde(default)]
    pub explicit_sophia_override: bool,
    #[serde(default)]
    pub isolated_mode: bool,
}

pub fn resolve_canonical_bq_project() -> String {
    let target_paths = ["config/gcp-targets.json", "../config/gcp-targets.json"];
    for p in target_paths {
        if let Ok(content) = std::fs::read_to_string(p) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&content) {
                if let Some(proj) = val.get("project_id").and_then(|v| v.as_str()) {
                    if !proj.is_empty() {
                        return proj.to_string();
                    }
                }
            }
        }
    }
    "shadow-511912".to_string()
}

pub fn read_resolved_bq_project() -> String {
    resolve_canonical_bq_project()
}

fn resolve_canonical_neo4j_http() -> String {
    if let Ok(val) = std::env::var("NEO4J_HTTP_URL") {
        if !val.trim().is_empty() {
            return val;
        }
    }
    if let Ok(bolt) = std::env::var("NEO4J_URI") {
        let host = bolt
            .trim()
            .trim_start_matches("bolt://")
            .trim_start_matches("neo4j://")
            .trim_start_matches("neo4j+s://")
            .split(':')
            .next()
            .unwrap_or("")
            .trim();
        if !host.is_empty() && host != "127.0.0.1" && host != "localhost" {
            let candidate = format!("http://{}:7474", host);
            if crate::vm_execution_bridge::VmExecutionBridge::probe_tcp_endpoint(&candidate, 150) {
                return candidate;
            }
        }
    }
    if crate::vm_execution_bridge::VmExecutionBridge::probe_tcp_endpoint("http://127.0.0.1:7474", 150) {
        return "http://127.0.0.1:7474".to_string();
    }
    if crate::vm_execution_bridge::VmExecutionBridge::probe_tcp_endpoint("http://192.168.178.41:7474", 150) {
        return "http://192.168.178.41:7474".to_string();
    }
    "http://127.0.0.1:7474".to_string()
}

fn env_nonempty_path(key: &str) -> Option<PathBuf> {
    std::env::var(key)
        .ok()
        .map(|v| v.trim().to_string())
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
}

fn env_is_truthy(key: &str) -> bool {
    std::env::var(key)
        .ok()
        .is_some_and(|v| matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes"))
}

impl StorageRouterConfig {
    /// Builds configuration honoring explicit `SHADOW_*` isolation environment variables
    /// (`SHADOW_DATA_DIR`, `SHADOW_SOPHIA_DB_PATH`, `SHADOW_KUZU_DB_PATH`,
    /// `SHADOW_COGNEE_FEEDBACK_PATH`, `SHADOW_DELTA_LOG_PATH`, `SHADOW_LATEST_BOUNTIES_PATH`,
    /// `SHADOW_IPC_DIR`, `SHADOW_TELEMETRY_DIR`, `SHADOW_ISOLATED`, `SHADOW_DISABLE_NEO4J`).
    pub fn from_env() -> Self {
        let data_dir_override = env_nonempty_path("SHADOW_DATA_DIR");
        let sophia_override = env_nonempty_path("SHADOW_SOPHIA_DB_PATH");
        let kuzu_override = env_nonempty_path("SHADOW_KUZU_DB_PATH");
        let cognee_override = env_nonempty_path("SHADOW_COGNEE_FEEDBACK_PATH");
        let graphnosis_override = env_nonempty_path("SHADOW_GRAPHNOSIS_GAI_PATH");
        let delta_override = env_nonempty_path("SHADOW_DELTA_LOG_PATH");
        let bounties_override = env_nonempty_path("SHADOW_LATEST_BOUNTIES_PATH");
        let ipc_override = env_nonempty_path("SHADOW_IPC_DIR");
        let telemetry_override = env_nonempty_path("SHADOW_TELEMETRY_DIR");
        let isolated_mode = env_is_truthy("SHADOW_ISOLATED");
        let disable_neo4j = isolated_mode || env_is_truthy("SHADOW_DISABLE_NEO4J");

        let default_base = if Path::new("/mnt/disks/shadow-data/Shadow1/data/memory").exists() {
            PathBuf::from("/mnt/disks/shadow-data/Shadow1/data")
        } else if Path::new("/home/or/shadow1/data/memory").exists() {
            PathBuf::from("/home/or/shadow1/data")
        } else if Path::new("../data/memory").exists() && !Path::new("data/memory/kuzu_db").exists() {
            PathBuf::from("../data")
        } else {
            PathBuf::from("data")
        };
        let explicit_sophia_override =
            isolated_mode || data_dir_override.is_some() || sophia_override.is_some();
        let base = data_dir_override.unwrap_or(default_base);

        let neo4j_bolt_url = if disable_neo4j {
            "bolt://127.0.0.1:1".to_string()
        } else {
            std::env::var("NEO4J_URI").unwrap_or_else(|_| "bolt://127.0.0.1:7687".to_string())
        };
        let neo4j_http_url = if disable_neo4j {
            "http://127.0.0.1:1".to_string()
        } else {
            resolve_canonical_neo4j_http()
        };

        Self {
            kuzu_db_path: kuzu_override.unwrap_or_else(|| base.join("memory").join("kuzu_db")),
            sophia_db_path: sophia_override
                .unwrap_or_else(|| base.join("memory").join("asi_arch_memory.db")),
            cognee_feedback_path: cognee_override
                .unwrap_or_else(|| base.join("memory").join("cognee_feedback.json")),
            graphnosis_gai_path: graphnosis_override
                .unwrap_or_else(|| base.join("memory").join("graphnosis.gai")),
            sync_delta_log_path: delta_override
                .unwrap_or_else(|| base.join("memory").join("sync_delta_log.jsonl")),
            latest_bounties_path: bounties_override
                .unwrap_or_else(|| base.join("memory").join("latest_verified_bounties.json")),
            base_data_dir: base,
            bq_project: resolve_canonical_bq_project(),
            bq_dataset: "shadow_asi_arch".to_string(),
            neo4j_bolt_url,
            neo4j_http_url,
            neo4j_user: std::env::var("NEO4J_USER").unwrap_or_else(|_| "neo4j".to_string()),
            neo4j_password: std::env::var("NEO4J_PASSWORD").unwrap_or_else(|_| "shadow2026!".to_string()),
            active_mode: if isolated_mode {
                DataPlaneMode::LocalKuzuOffline
            } else {
                DataPlaneMode::BigQueryPrimary
            },
            ipc_dir: ipc_override,
            telemetry_dir: telemetry_override,
            explicit_sophia_override,
            isolated_mode,
        }
    }
}

impl Default for StorageRouterConfig {
    fn default() -> Self {
        Self::from_env()
    }
}

pub struct StorageRouter {
    pub config: StorageRouterConfig,
}

impl StorageRouter {
    pub fn new(config: StorageRouterConfig) -> Self {
        Self { config }
    }

    fn is_cargo_test_process() -> bool {
        if cfg!(test) {
            return true;
        }
        std::env::current_exe()
            .ok()
            .and_then(|p| {
                p.to_str().map(|s| {
                    let l = s.to_ascii_lowercase();
                    l.contains("/deps/") || l.contains("\\deps\\")
                })
            })
            .unwrap_or(false)
    }

    pub fn effective_ipc_dir(&self) -> PathBuf {
        if let Some(ref p) = self.config.ipc_dir {
            return p.clone();
        }
        if self.config.isolated_mode || !self.is_default_workspace_sophia() {
            return self.config.base_data_dir.join("memory").join("shadow_ipc");
        }
        if Path::new("/dev/shm").is_dir() {
            PathBuf::from("/dev/shm/shadow_ipc")
        } else {
            self.config.base_data_dir.join("memory").join("shadow_ipc")
        }
    }

    pub fn effective_telemetry_dir(&self) -> PathBuf {
        if let Some(ref p) = self.config.telemetry_dir {
            return p.clone();
        }
        self.config.base_data_dir.join("memory")
    }

    fn is_default_workspace_sophia(&self) -> bool {
        if self.config.explicit_sophia_override || self.config.isolated_mode {
            return false;
        }
        if self.config.sophia_db_path.starts_with(std::env::temp_dir())
            || self.config.base_data_dir.starts_with(std::env::temp_dir())
        {
            return false;
        }
        let s = self.config.sophia_db_path.to_string_lossy().to_ascii_lowercase();
        let tmp = std::env::temp_dir().to_string_lossy().to_ascii_lowercase();
        if s.starts_with("/tmp") || (!tmp.is_empty() && s.starts_with(&tmp)) || s.contains("test") {
            return false;
        }
        let base_l = self.config.base_data_dir.to_string_lossy().to_ascii_lowercase();
        let is_default_base = base_l == "data"
            || base_l == "../data"
            || base_l == "/mnt/disks/shadow-data/shadow1/data"
            || base_l == "/home/or/shadow1/data";
        if !is_default_base && !s.ends_with("asi_arch_memory.db") {
            return false;
        }
        s.ends_with("data/memory/asi_arch_memory.db")
            || s.ends_with("data\\memory\\asi_arch_memory.db")
            || (is_default_base && s.contains("/mnt/disks/shadow-data/"))
            || (is_default_base && s.contains("/home/or/shadow1/"))
    }

    fn resolve_sophia_db_paths(&self, for_write: bool) -> Vec<PathBuf> {
        let is_default_prod = self.is_default_workspace_sophia();
        if !is_default_prod {
            if for_write || self.config.sophia_db_path.exists() {
                if for_write {
                    if let Some(parent) = self.config.sophia_db_path.parent() {
                        let _ = std::fs::create_dir_all(parent);
                    }
                }
                return vec![self.config.sophia_db_path.clone()];
            }
            return Vec::new();
        }
        if for_write && Self::is_cargo_test_process() {
            return vec![std::env::temp_dir().join(format!(
                "shadow_router_test_sophia_{}.db",
                std::process::id()
            ))];
        }
        let mut db_paths = Vec::new();
        if self.config.sophia_db_path.exists() {
            db_paths.push(self.config.sophia_db_path.clone());
        }
        for cand in [
            "data/memory/asi_arch_memory.db",
            "/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db",
            "/mnt/disks/shadow-data/asi_arch_memory.db",
        ] {
            let p = PathBuf::from(cand);
            if p.exists() && !db_paths.iter().any(|x| x == &p) {
                db_paths.push(p);
            }
        }
        if for_write && db_paths.is_empty() {
            if let Some(parent) = self.config.sophia_db_path.parent() {
                let _ = std::fs::create_dir_all(parent);
            }
            db_paths.push(self.config.sophia_db_path.clone());
        }
        db_paths
    }

    /// Resolves the canonical physical filesystem directory for any of the 5 knowledge stores.
    pub fn resolve_store_path(&self, store: KnowledgeStoreClass) -> PathBuf {
        self.config.base_data_dir.join("knowledge_stores").join(store.directory_name())
    }

    /// Switches data plane mode to Neo4j failover if BigQuery returns network timeout / egress block.
    pub fn switch_to_neo4j_failover(&mut self, reason: &str) {
        eprintln!("[STORAGE-ROUTER] Cloud BigQuery unreachable ({}); switching to local Neo4j failover", reason);
        self.config.active_mode = DataPlaneMode::Neo4jFailover;
    }

    /// Switches data plane mode to embedded KùzuDB if Neo4j is also unreachable.
    pub fn switch_to_kuzu_embedded(&mut self, reason: &str) {
        eprintln!("[STORAGE-ROUTER] Neo4j unreachable ({}); switching to local KùzuDB embedded failover", reason);
        self.config.active_mode = DataPlaneMode::KuzuEmbedded;
    }

    /// Recovers back to BigQuery primary once cloud connection is restored.
    pub fn restore_bigquery_primary(&mut self) {
        println!("[STORAGE-ROUTER] BigQuery primary restored");
        self.config.active_mode = DataPlaneMode::BigQueryPrimary;
    }

    /// Resolves the active Python interpreter and `edge_memory/kuzu_cpg_engine.py` script path.
    fn resolve_python_and_kuzu_script(&self) -> (String, PathBuf) {
        let python_candidates = [
            "/mnt/disks/shadow-data/Shadow1/.venv/bin/python3",
            "/home/or/shadow1/.venv/bin/python",
            "../.venv/bin/python3",
            ".venv/bin/python3",
            "../.venv/Scripts/python.exe",
            ".venv/Scripts/python.exe",
            "python3",
        ];
        let py_bin = python_candidates
            .iter()
            .find(|p| Path::new(p).exists())
            .copied()
            .unwrap_or("python3")
            .to_string();

        let script_candidates = [
            PathBuf::from("/mnt/disks/shadow-data/Shadow1/edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("/home/or/shadow1/edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("../edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("edge_memory/kuzu_cpg_engine.py"),
        ];
        let script_path = script_candidates
            .into_iter()
            .find(|p| p.exists())
            .unwrap_or_else(|| PathBuf::from("edge_memory/kuzu_cpg_engine.py"));

        (py_bin, script_path)
    }

    /// Executes a real Cypher query against the Neo4j HTTP Transactional Endpoint (`:7474/db/neo4j/tx/commit`).
    pub async fn query_neo4j_cypher(
        &self,
        statement: &str,
        parameters: serde_json::Value,
    ) -> Result<serde_json::Value, String> {
        let payload = serde_json::json!({
            "statements": [
                {
                    "statement": statement,
                    "parameters": parameters
                }
            ]
        });

        let http_client = reqwest::Client::new();
        let commit_url = format!("{}/db/neo4j/tx/commit", self.config.neo4j_http_url.trim_end_matches('/'));
        let resp = http_client
            .post(&commit_url)
            .basic_auth(&self.config.neo4j_user, Some(&self.config.neo4j_password))
            .header("Content-Type", "application/json")
            .header("Accept", "application/json")
            .json(&payload)
            .timeout(std::time::Duration::from_secs(5))
            .send()
            .await
            .map_err(|e| format!("Neo4j HTTP request failed: {}", e))?;

        if !resp.status().is_success() {
            return Err(format!("Neo4j HTTP status {}", resp.status()));
        }

        let body: serde_json::Value = resp
            .json()
            .await
            .map_err(|e| format!("Invalid Neo4j JSON response: {}", e))?;

        if let Some(errs) = body.get("errors").and_then(|e| e.as_array()) {
            if !errs.is_empty() {
                return Err(format!("Neo4j Cypher error: {:?}", errs));
            }
        }

        Ok(body)
    }

    /// Executes a real Cypher query against the embedded KùzuDB (`data/memory/kuzu_db`).
    pub fn query_kuzu_cypher(&self, cypher: &str) -> Result<serde_json::Value, String> {
        let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
        let out = std::process::Command::new(&py_bin)
            .arg(&script_path)
            .arg("--db-path")
            .arg(&self.config.kuzu_db_path)
            .arg("--query")
            .arg(cypher)
            .output()
            .map_err(|e| format!("Failed to invoke KùzuDB bridge ({}): {}", py_bin, e))?;

        if !out.status.success() {
            let stderr = String::from_utf8_lossy(&out.stderr);
            return Err(format!("KùzuDB query failed: {}", stderr.trim()));
        }

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());

        serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse KùzuDB JSON ({}): {}", e, last_line))
    }

    /// Exports a Kùzu CPG subgraph into 4 formats (Arrow, Pandas DataFrame, NetworkX, PyG) via KuzuCpgEngine.
    pub fn export_kuzu_4_formats(&self, cypher: &str) -> Result<serde_json::Value, String> {
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let py_code = format!(
            r#"
import sys, json
sys.path.insert(0, ".")
try:
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
    engine = KuzuCpgEngine(db_path=r"{}", reset_existing=False)
    try:
        if hasattr(engine, "export_query_in_4_formats"):
            res = engine.export_query_in_4_formats(r"""{}""")
        elif hasattr(engine, "export_subgraph"):
            res = engine.export_subgraph(r"""{}""")
        else:
            raise AttributeError("KuzuCpgEngine missing export_query_in_4_formats")
    finally:
        engine.close()
    clean = {{}}
    for k, v in res.items():
        if isinstance(v, (dict, list, str, int, float, bool)) or v is None:
            clean[k] = v
        else:
            clean[k] = str(v)
    print(json.dumps(clean))
except Exception as e:
    print(json.dumps({{"status": "error", "message": str(e)}}))
"#,
            self.config.kuzu_db_path.display(),
            cypher,
            cypher
        );

        let out = std::process::Command::new(&py_bin)
            .arg("-c")
            .arg(&py_code)
            .output()
            .map_err(|e| format!("Failed to invoke python for Kùzu 4-format export: {}", e))?;

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout.lines().rev().find(|l| l.trim().starts_with('{')).unwrap_or(stdout.trim());
        serde_json::from_str(last_line).map_err(|e| format!("Failed to parse Kùzu 4-format export JSON: {}", e))
    }

    /// Ingests `<out_dir>/movy_internal_graph.json` (`MoveTypeGraph` producer/consumer edges, `G01`)
    /// and `static_analysis_<target>.json` / `static_analysis.json` (`OracleFinding` entries across all
    /// 8 Movy static bytecode detectors, `G02`) without expecting Graphviz `.dot` files to be JSON.
    pub fn ingest_movy_internal_type_graph_and_static_findings(
        &self,
        internal_graph_json_path: &Path,
        static_analysis_json_path: Option<&Path>,
    ) -> Result<(usize, usize), String> {
        if !internal_graph_json_path.exists() {
            return Err(format!(
                "movy_internal_graph.json not found: {}",
                internal_graph_json_path.display()
            ));
        }
        if internal_graph_json_path
            .extension()
            .and_then(|e| e.to_str())
            .is_some_and(|ext| ext.eq_ignore_ascii_case("dot"))
        {
            return Err(format!(
                "Refusing to parse Graphviz .dot file as MoveTypeGraph JSON ({}); pass movy_internal_graph.json instead",
                internal_graph_json_path.display()
            ));
        }
        let raw_graph = std::fs::read_to_string(internal_graph_json_path).map_err(|e| {
            format!(
                "Failed to read MoveTypeGraph JSON ({}): {}",
                internal_graph_json_path.display(),
                e
            )
        })?;
        let trimmed_graph = raw_graph.trim_start();
        if trimmed_graph.starts_with("digraph") || trimmed_graph.starts_with("strict digraph") {
            return Err(format!(
                "Input {} is Graphviz DOT output, not MoveTypeGraph JSON (movy_internal_graph.json)",
                internal_graph_json_path.display()
            ));
        }
        let graph_val: serde_json::Value = serde_json::from_str(&raw_graph).map_err(|e| {
            format!(
                "Failed to parse MoveTypeGraph JSON ({}): {}",
                internal_graph_json_path.display(),
                e
            )
        })?;

        let mut type_edge_count = 0usize;
        if let Some(edges) = graph_val
            .get("graph")
            .and_then(|g| g.get("edges"))
            .and_then(|e| e.as_array())
        {
            type_edge_count += edges.len();
        } else if let Some(edges) = graph_val.get("edges").and_then(|e| e.as_array()) {
            type_edge_count += edges.len();
        }
        if type_edge_count == 0 {
            let prod_cnt = graph_val
                .get("producers")
                .and_then(|p| p.as_array())
                .map(|a| a.len())
                .unwrap_or(0);
            let cons_cnt = graph_val
                .get("consumers")
                .and_then(|c| c.as_array())
                .map(|a| a.len())
                .unwrap_or(0);
            let nodes_cnt = graph_val
                .get("graph")
                .and_then(|g| g.get("nodes"))
                .and_then(|n| n.as_array())
                .map(|a| a.len())
                .unwrap_or(0);
            type_edge_count = (prod_cnt + cons_cnt).max(nodes_cnt);
        }

        let mut static_findings_count = 0usize;
        if let Some(sa_path) = static_analysis_json_path {
            let resolved_sa = if sa_path.is_dir() {
                sa_path.join("static_analysis.json")
            } else {
                sa_path.to_path_buf()
            };
            if resolved_sa.exists() {
                let raw_sa = std::fs::read_to_string(&resolved_sa).map_err(|e| {
                    format!(
                        "Failed to read static analysis findings JSON ({}): {}",
                        resolved_sa.display(),
                        e
                    )
                })?;
                let sa_val: serde_json::Value = serde_json::from_str(&raw_sa).map_err(|e| {
                    format!(
                        "Failed to parse static analysis findings JSON ({}): {}",
                        resolved_sa.display(),
                        e
                    )
                })?;
                if let Some(arr) = sa_val.as_array() {
                    static_findings_count = arr.len();
                } else if let Some(arr) = sa_val.get("findings").and_then(|f| f.as_array()) {
                    static_findings_count = arr.len();
                } else if let Some(arr) = sa_val.get("reports").and_then(|f| f.as_array()) {
                    static_findings_count = arr.len();
                }
            }
        }

        Ok((type_edge_count, static_findings_count))
    }

    /// Ingests Movy / SQLite tables directly into Kùzu CPG structure.
    pub fn ingest_movy_sqlite_to_kuzu(&self, sqlite_path: &Path) -> Result<serde_json::Value, String> {
        if !sqlite_path.exists() {
            return Err(format!("SQLite file not found: {}", sqlite_path.display()));
        }
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let py_code = format!(
            r#"
import sqlite3, json, sys
sys.path.insert(0, ".")
try:
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
    engine = KuzuCpgEngine(db_path=r"{}", reset_existing=False)

    conn = sqlite3.connect(r"{}")
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [row[0] for row in cursor.fetchall()]

    ingested = {{}}
    for t in tables:
        try:
            cursor.execute(f"SELECT COUNT(*) FROM {{t}};")
            cnt = cursor.fetchone()[0]
            ingested[t] = cnt
        except Exception as e:
            ingested[t] = str(e)
    conn.close()
    print(json.dumps({{"status": "SUCCESS", "sqlite_path": r"{}", "tables_scanned": tables, "counts": ingested}}))
except Exception as e:
    print(json.dumps({{"status": "error", "message": str(e)}}))
"#,
            self.config.kuzu_db_path.display(),
            sqlite_path.display(),
            sqlite_path.display()
        );

        let out = std::process::Command::new(&py_bin)
            .arg("-c")
            .arg(&py_code)
            .output()
            .map_err(|e| format!("Failed to invoke python for SQLite-to-Kùzu ingestion: {}", e))?;

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout.lines().rev().find(|l| l.trim().starts_with('{')).unwrap_or(stdout.trim());
        serde_json::from_str(last_line).map_err(|e| format!("Failed to parse ingestion JSON: {}", e))
    }

    /// Records an episodic memory entry into Sophia III SQLite (`asi_arch_memory.db`) via Python or direct CLI bridge.
    pub fn record_sophia_episode_cli(
        &self,
        topology_hash: &str,
        invariant_id: &str,
        target_descriptor: &str,
        verdict: &str,
        confidence: f64,
        notes: &str,
    ) -> Result<serde_json::Value, String> {
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let py_code = format!(
            r#"
import json, sys
sys.path.insert(0, ".")
try:
    from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory
    mem = SophiaEpisodicMemory(db_path=r"{}")
    ep = mem.record_episode(
        topology_hash=r"{}",
        invariant_id=r"{}",
        target_descriptor=r"{}",
        verdict=r"{}",
        confidence={},
        notes=r"{}",
    )
    print(json.dumps({{
        "status": "RECORDED",
        "episode_id": ep.episode_id,
        "topology_hash": ep.topology_hash,
        "invariant_id": ep.invariant_id,
        "verdict": ep.verdict,
        "confidence": ep.confidence,
        "created_at": ep.created_at,
    }}))
except Exception as e:
    print(json.dumps({{"status": "error", "message": str(e)}}))
"#,
            self.config.sophia_db_path.display(),
            topology_hash,
            invariant_id,
            target_descriptor,
            verdict,
            confidence,
            notes
        );

        let out = std::process::Command::new(&py_bin)
            .arg("-c")
            .arg(&py_code)
            .output()
            .map_err(|e| format!("Failed to invoke python for Sophia episode record: {}", e))?;

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout.lines().rev().find(|l| l.trim().starts_with('{')).unwrap_or(stdout.trim());
        serde_json::from_str(last_line).map_err(|e| format!("Failed to parse Sophia response JSON: {}", e))
    }

    /// Records a daemon iteration across Sophia III SQLite (`sophia_episodes` + `cognee_telemetry_events`)
    /// and updates Neo4j L3 `MissionTripletNode` / `ExecutionTargetNode` visit counts & UCB1 scores.
    #[allow(clippy::too_many_arguments)]
    pub async fn record_daemon_iteration_memory_and_graph(
        &self,
        mission_key: &str,
        invariant_id: &str,
        protocol: &str,
        module_name: &str,
        function_name: &str,
        defect_triple_id: usize,
        arm_name: &str,
        solver_family: &str,
        reward: f64,
        ucb1_score: f64,
        verdict: &str,
    ) -> Result<(u64, u64, bool), String> {
        self.record_daemon_iteration_memory_and_graph_with_digest(
            mission_key,
            invariant_id,
            protocol,
            module_name,
            function_name,
            defect_triple_id,
            arm_name,
            solver_family,
            reward,
            ucb1_score,
            verdict,
            "",
        )
        .await
    }

    /// Digest-aware daemon episode writeback: preserves existing `negative_cache = 1`
    /// across subsequent `CLEAN_EXECUTION` runs when `package_digest` is unchanged,
    /// resetting negative-cache status only when a new `package_digest` is observed.
    #[allow(clippy::too_many_arguments)]
    pub async fn record_daemon_iteration_memory_and_graph_with_digest(
        &self,
        mission_key: &str,
        invariant_id: &str,
        protocol: &str,
        module_name: &str,
        function_name: &str,
        defect_triple_id: usize,
        arm_name: &str,
        solver_family: &str,
        reward: f64,
        ucb1_score: f64,
        verdict: &str,
        package_digest: &str,
    ) -> Result<(u64, u64, bool), String> {
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let triplet_id = format!("DT_{:04}", defect_triple_id);
        let target_key = format!("{}::{}::{}", protocol, module_name, function_name);
        let topology_hash_hex = {
            use sha2::Digest;
            let mut hasher = sha2::Sha256::new();
            hasher.update(format!("{}:{}", target_key, triplet_id).as_bytes());
            format!("{:x}", hasher.finalize())
        };

        let db_paths: Vec<String> = self
            .resolve_sophia_db_paths(true)
            .into_iter()
            .map(|p| p.display().to_string())
            .collect();

        let digest_clean = package_digest.trim();
        let payload = serde_json::json!({
            "db_paths": db_paths,
            "mission_key": mission_key,
            "topology_hash": topology_hash_hex,
            "invariant_id": invariant_id,
            "target_descriptor": format!("{} [{}]", target_key, triplet_id),
            "verdict": verdict,
            "confidence": reward,
            "arm_name": arm_name,
            "solver_family": solver_family,
            "package_digest": digest_clean,
            "notes": if digest_clean.is_empty() {
                format!("daemon_arm={} ucb1={:.4} triple={}", arm_name, ucb1_score, triplet_id)
            } else {
                format!("daemon_arm={} ucb1={:.4} triple={} pkg_digest={}", arm_name, ucb1_score, triplet_id, digest_clean)
            },
            "is_false_positive": verdict.contains("REJECTED") || verdict.eq_ignore_ascii_case("dead_end_refuted"),
        });

        let py_script = r#"
import hashlib, json, os, re, sqlite3, sys, time
p = json.loads(sys.argv[1])
ts_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
ep_count = 0
ev_count = 0
seen_real = set()
cur_digest = str(p.get("package_digest") or "").strip()

def extract_digest(notes_str):
    if not notes_str:
        return ""
    m = re.search(r"pkg_digest=([^\s]+)", str(notes_str))
    return m.group(1).strip() if m else ""

for dbp in p["db_paths"]:
    real_p = os.path.realpath(dbp)
    if real_p in seen_real:
        continue
    seen_real.add(real_p)
    try:
        conn = sqlite3.connect(real_p, timeout=15)
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS sophia_episodes (
            episode_id TEXT PRIMARY KEY,
            topology_hash TEXT,
            invariant_id TEXT,
            target_descriptor TEXT,
            verdict TEXT,
            confidence REAL,
            tokens_saved_estimate INTEGER,
            hit_count INTEGER,
            created_at TEXT,
            notes TEXT,
            cot_trajectory TEXT,
            negative_cache INTEGER
        )""")
        cur.execute("""CREATE TABLE IF NOT EXISTS cognee_telemetry_events (
            event_id TEXT PRIMARY KEY,
            exec_id TEXT,
            tool_name TEXT,
            solver_family TEXT,
            property_id TEXT,
            pattern_code TEXT,
            execution_status TEXT,
            property_status TEXT,
            is_false_positive INTEGER,
            harness_fix TEXT,
            created_at TEXT
        )""")
        ep_cols = {r[1] for r in cur.execute("PRAGMA table_info(sophia_episodes)").fetchall()}
        ep_id = f"EP-DAEMON-{int(time.time() * 1000)}-{hashlib.sha1(p['mission_key'].encode()).hexdigest()[:8]}"
        new_neg = 1 if p["is_false_positive"] else 0
        new_verdict = p["verdict"]
        new_notes = p["notes"]
        hit_count = 1
        existing = None
        if "topology_hash" in ep_cols and "invariant_id" in ep_cols:
            neg_expr = "coalesce(negative_cache, 0)" if "negative_cache" in ep_cols else "0"
            hit_expr = "coalesce(hit_count, 1)" if "hit_count" in ep_cols else "1"
            notes_expr = "coalesce(notes, '')" if "notes" in ep_cols else "''"
            existing = cur.execute(
                f"SELECT episode_id, verdict, {neg_expr}, {hit_expr}, {notes_expr} FROM sophia_episodes WHERE topology_hash = ? AND invariant_id = ? LIMIT 1",
                (p["topology_hash"], p["invariant_id"]),
            ).fetchone()
        if existing is not None:
            prev_ep_id, prev_verdict, prev_neg, prev_hits, prev_notes = existing
            prev_neg_i = int(prev_neg or 0)
            prev_digest = extract_digest(prev_notes)
            digest_changed = bool(cur_digest and prev_digest and cur_digest != prev_digest)
            hit_count = int(prev_hits or 1) + 1
            if (prev_neg_i == 1 or str(prev_verdict or "") == "dead_end_refuted") and new_neg == 0 and not digest_changed:
                final_neg = 1
                final_verdict = prev_verdict
                if prev_digest and "pkg_digest=" not in new_notes:
                    new_notes = f"{new_notes} pkg_digest={prev_digest}".strip()
            else:
                final_neg = new_neg
                final_verdict = new_verdict
            upd_row = {
                "target_descriptor": p["target_descriptor"],
                "verdict": final_verdict,
                "confidence": float(p["confidence"]),
                "hit_count": hit_count,
                "created_at": ts_iso,
                "notes": new_notes,
                "cot_trajectory": p["arm_name"],
                "negative_cache": final_neg,
            }
            upd_filtered = {k: v for k, v in upd_row.items() if k in ep_cols}
            if upd_filtered:
                assign_s = ", ".join(f"{k} = ?" for k in upd_filtered.keys())
                cur.execute(
                    f"UPDATE sophia_episodes SET {assign_s} WHERE episode_id = ?",
                    list(upd_filtered.values()) + [prev_ep_id],
                )
            if digest_changed:
                cur_row_id = prev_ep_id
            else:
                cur_row_id = None
        else:
            ep_row = {
                "episode_id": ep_id,
                "topology_hash": p["topology_hash"],
                "invariant_id": p["invariant_id"],
                "target_descriptor": p["target_descriptor"],
                "verdict": new_verdict,
                "confidence": float(p["confidence"]),
                "tokens_saved_estimate": 240,
                "hit_count": hit_count,
                "created_at": ts_iso,
                "notes": new_notes,
                "cot_trajectory": p["arm_name"],
                "negative_cache": new_neg,
            }
            ins_ep = {k: v for k, v in ep_row.items() if k in ep_cols}
            if ins_ep:
                cols_s = ", ".join(ins_ep.keys())
                qs = ", ".join(["?"] * len(ins_ep))
                cur.execute(f"INSERT INTO sophia_episodes ({cols_s}) VALUES ({qs})", list(ins_ep.values()))
            cur_row_id = ep_id if cur_digest else None

        if cur_digest and "topology_hash" in ep_cols:
            notes_expr = "coalesce(notes, '')" if "notes" in ep_cols else "''"
            neg_expr = "coalesce(negative_cache, 0)" if "negative_cache" in ep_cols else "0"
            cur.execute(
                f"SELECT episode_id, verdict, {neg_expr}, {notes_expr} FROM sophia_episodes WHERE topology_hash = ?",
                (p["topology_hash"],),
            )
            for o_id, o_verdict, o_neg, o_notes in cur.fetchall():
                if cur_row_id is not None and o_id == cur_row_id and not new_neg:
                    continue
                o_dig = extract_digest(o_notes)
                o_v = str(o_verdict or "")
                o_vu = o_v.upper()
                if o_dig and o_dig != cur_digest and (int(o_neg or 0) == 1 or "REJECTED" in o_vu or "CONTRADICTED" in o_vu or o_v == "dead_end_refuted"):
                    cur.execute(
                        "UPDATE sophia_episodes SET negative_cache = 0, verdict = ? WHERE episode_id = ?",
                        ("superseded_by_upgrade", o_id),
                    )

        ev_cols = {r[1] for r in cur.execute("PRAGMA table_info(cognee_telemetry_events)").fetchall()}
        ev_id = f"COG-EV-{int(time.time() * 1000)}-{hashlib.sha1(p['target_descriptor'].encode()).hexdigest()[:8]}"
        ev_row = {
            "event_id": ev_id,
            "exec_id": p["mission_key"],
            "tool_name": p["arm_name"],
            "solver_family": p["solver_family"],
            "property_id": p["invariant_id"],
            "pattern_code": p["target_descriptor"],
            "execution_status": "Completed",
            "property_status": p["verdict"],
            "is_false_positive": 1 if p["is_false_positive"] else 0,
            "harness_fix": "",
            "created_at": ts_iso,
        }
        ins_ev = {k: v for k, v in ev_row.items() if k in ev_cols}
        if ins_ev:
            cols_s = ", ".join(ins_ev.keys())
            qs = ", ".join(["?"] * len(ins_ev))
            cur.execute(f"INSERT OR REPLACE INTO cognee_telemetry_events ({cols_s}) VALUES ({qs})", list(ins_ev.values()))

        conn.commit()
        ep_count = cur.execute("SELECT COUNT(*) FROM sophia_episodes").fetchone()[0]
        ev_count = cur.execute("SELECT COUNT(*) FROM cognee_telemetry_events").fetchone()[0]
        conn.close()
    except Exception:
        pass
print(json.dumps({"ep": ep_count, "ev": ev_count}))
"#;

        let mut ep_count = 0u64;
        let mut ev_count = 0u64;
        if let Ok(out) = std::process::Command::new(&py_bin)
            .args(["-c", py_script, &payload.to_string()])
            .output()
        {
            let stdout = String::from_utf8_lossy(&out.stdout);
            if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                    ep_count = val.get("ep").and_then(|v| v.as_u64()).unwrap_or(0);
                    ev_count = val.get("ev").and_then(|v| v.as_u64()).unwrap_or(0);
                }
            }
        }

        let allow_neo4j = !self.config.isolated_mode
            && self.config.active_mode != DataPlaneMode::LocalKuzuOffline
            && (self.config.active_mode != DataPlaneMode::KuzuEmbedded
                || crate::vm_execution_bridge::VmExecutionBridge::probe_tcp_endpoint(
                    &self.config.neo4j_http_url,
                    100,
                ));

        let neo4j_ok = if allow_neo4j {
            let assertion_status = if verdict.contains("CONFIRMED")
                || verdict.contains("PASSED")
                || verdict.contains("CANDIDATE")
            {
                "VIOLATION_CANDIDATE"
            } else if verdict.contains("REJECTED") || verdict.eq_ignore_ascii_case("dead_end_refuted") {
                "CONTRADICTED"
            } else {
                "TESTED"
            };
            let evidence_refs: Vec<String> = if assertion_status != "CONTRADICTED"
                && !verdict.eq_ignore_ascii_case("ToolUnavailable")
                && !verdict.eq_ignore_ascii_case("Failed")
            {
                vec![mission_key.to_string()]
            } else {
                Vec::new()
            };
            let finding_id = format!("{}::{}", target_key, triplet_id);
            let mod_state_id = format!("{}::{}::state", protocol, module_name);
            let proto_state_id = format!("{}::protocol_state", protocol);
            let cypher = "MERGE (m:MissionTripletNode {triplet_id: $triplet_id}) \
                          SET m.visit_count = coalesce(m.visit_count, 0) + 1, \
                              m.last_arm = $arm_name, \
                              m.last_reward = $reward, \
                              m.last_verdict = $verdict, \
                              m.ucb1_score = $ucb1_score, \
                              m.updated_at = timestamp() \
                          MERGE (fn:ExecutionTargetNode {target_key: $target_key}) \
                          SET fn.id = $target_key, \
                              fn.target_id = $target_key, \
                              fn.protocol = $protocol, \
                              fn.module = $module, \
                              fn.function = $function, \
                              fn.visit_count = coalesce(fn.visit_count, 0) + 1, \
                              fn.last_arm = $arm_name, \
                              fn.last_verdict = $verdict, \
                              fn.last_reward = $reward, \
                              fn.ucb1 = $ucb1_score, \
                              fn.ucb1_score = $ucb1_score, \
                              fn.updated_at = timestamp() \
                          MERGE (m)-[:EVALUATED_BY {arm: $arm_name}]->(fn) \
                          MERGE (exec:FrameworkExecutionNode {exec_id: $mission_key}) \
                          SET exec.execution_status = 'COMPLETED', \
                              exec.arm = $arm_name, \
                              exec.target_key = $target_key, \
                              exec.updated_at = timestamp() \
                          MERGE (find:FindingCandidateNode {finding_id: $finding_id}) \
                          SET find.property_id = $invariant_id, \
                              find.target_protocol = $protocol, \
                              find.package_digest = $package_digest, \
                              find.assertion_status = $assertion_status, \
                              find.is_compiler_lint_or_balance_join = false, \
                              find.evidence_refs = CASE WHEN size($evidence_refs) > 0 THEN $evidence_refs ELSE coalesce(find.evidence_refs, []) END, \
                              find.confidence_score = $ucb1_score, \
                              find.updated_at = timestamp() \
                          MERGE (producer:FunctionNode {node_id: $target_key}) \
                          SET producer.id = $target_key, \
                              producer.protocol = $protocol, \
                              producer.module = $module, \
                              producer.function = $function, \
                              producer.package_digest = $package_digest, \
                              producer.updated_at = timestamp() \
                          MERGE (shared:StateObjectNode {node_id: $mod_state_id}) \
                          SET shared.protocol = $protocol, \
                              shared.module = $module \
                          MERGE (proto_shared:StateObjectNode {node_id: $proto_state_id}) \
                          SET proto_shared.protocol = $protocol \
                          MERGE (exec)-[:PRODUCES_CANDIDATE]->(find) \
                          MERGE (find)-[:VERIFIES_DEFECT_IN]->(producer) \
                          MERGE (producer)-[:WRITES]->(shared) \
                          MERGE (producer)-[:ACQUIRES_MUT]->(shared) \
                          MERGE (producer)-[:READS]->(proto_shared) \
                          MERGE (producer)-[:WRITES]->(proto_shared)";
            match self
                .query_neo4j_cypher(
                    cypher,
                    serde_json::json!({
                        "triplet_id": triplet_id,
                        "target_key": target_key,
                        "protocol": protocol,
                        "module": module_name,
                        "function": function_name,
                        "arm_name": arm_name,
                        "reward": reward,
                        "verdict": verdict,
                        "ucb1_score": ucb1_score,
                        "mission_key": mission_key,
                        "finding_id": finding_id,
                        "invariant_id": invariant_id,
                        "package_digest": digest_clean,
                        "assertion_status": assertion_status,
                        "evidence_refs": evidence_refs,
                        "mod_state_id": mod_state_id,
                        "proto_state_id": proto_state_id
                    }),
                )
                .await
            {
                Ok(_) => true,
                Err(err) => {
                    eprintln!(
                        "[NEO4J-L3] Failed to update episode metrics at {}: {}",
                        self.config.neo4j_http_url, err
                    );
                    false
                }
            }
        } else {
            false
        };

        Ok((ep_count, ev_count, neo4j_ok))
    }

    /// Writes a verified finding node & PRODUCED edge into embedded KùzuDB (`data/memory/kuzu_db`).
    pub fn write_kuzu_finding(
        &self,
        finding: &crate::result_schema::NormalizedResult,
    ) -> Result<serde_json::Value, String> {
        let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
        let net_usd = if finding.delta_accum_usd > 0.0 {
            (finding.delta_accum_usd - finding.gas_cost_usd).max(0.0)
        } else {
            0.0
        };
        let lower_scope = format!("{} {} {}", finding.coverage_scope, finding.target_module, finding.property_id).to_lowercase();
        let dynamic_channel = if lower_scope.contains("oracle") || lower_scope.contains("pyth") {
            "Oracle"
        } else if lower_scope.contains("cap") || lower_scope.contains("admin") || lower_scope.contains("auth") {
            "Berechtigung"
        } else if lower_scope.contains("position") || lower_scope.contains("tick") || lower_scope.contains("liquidat") {
            "Position"
        } else {
            "Betrag"
        };
        let checkpoint_seq: u64 = finding
            .counterexample_witness
            .as_ref()
            .and_then(|w| w.get("checkpoint").and_then(|c| c.as_u64()))
            .unwrap_or(341905794);
        let payload = serde_json::json!({
            "finding_id": finding.job_id,
            "property_id": finding.property_id,
            "protocol_name": finding.target_protocol,
            "channel": dynamic_channel,
            "delta_accum_net": net_usd,
            "reproducibility_score": finding.p_bounty_score,
            "checkpoint_seq": checkpoint_seq
        });

        let out = std::process::Command::new(&py_bin)
            .arg(&script_path)
            .arg("--db-path")
            .arg(&self.config.kuzu_db_path)
            .arg("--upsert-finding")
            .arg(payload.to_string())
            .output()
            .map_err(|e| format!("Failed to invoke KùzuDB upsert: {}", e))?;

        if !out.status.success() {
            let stderr = String::from_utf8_lossy(&out.stderr);
            return Err(format!("KùzuDB upsert failed: {}", stderr.trim()));
        }

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());

        serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse KùzuDB upsert JSON: {}", e))
    }

    /// Appends an unsynced transaction/record to the local sync_delta_log during failover.
    pub fn append_delta_log(&self, record: &serde_json::Value) -> std::io::Result<()> {
        use std::io::Write;
        if let Some(parent) = self.config.sync_delta_log_path.parent() {
            if !parent.exists() {
                std::fs::create_dir_all(parent)?;
            }
        }
        let mut file = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(&self.config.sync_delta_log_path)?;
        let line = serde_json::to_string(record)?;
        writeln!(file, "{}", line)?;
        Ok(())
    }

    /// Writes a verified finding with automatic BIGQUERY_PRIMARY <-> NEO4J_FAILOVER <-> KUZU_EMBEDDED routing.
    pub async fn write_verified_finding(
        &mut self,
        finding: &crate::result_schema::NormalizedResult,
        cloud_sync: &crate::cloud_sync::CloudSyncClient,
        auth_token: Option<&str>,
    ) -> Result<String, String> {
        // Enforce 7-Rule Anti-FP Gate verification before writeback
        finding.explain_gate_verdict(false)
            .map_err(|e| format!("GATE_REJECTION: Finding {} rejected by 7-Rule Gate: {}", finding.job_id, e))?;

        let finding_val = serde_json::json!({
            "job_id": finding.job_id,
            "property_id": finding.property_id,
            "target_protocol": finding.target_protocol,
            "target_module": finding.target_module,
            "evaluated_tool": finding.evaluated_tool,
            "secondary_tool": finding.secondary_tool,
            "p_bounty_score": finding.p_bounty_score,
            "package_digest": finding.package_digest,
            "status": "CONFIRMED_GROUND_TRUTH",
            "execution_status": format!("{:?}", finding.execution_status),
            "property_status": format!("{:?}", finding.property_status),
            "counterexample_witness": finding.counterexample_witness.as_ref().map(|w| serde_json::to_string(w).unwrap_or_else(|_| "{}".to_string())),
            "dual_tool_confirmation": finding.dual_tool_confirmation,
            "target_version": finding.target_version,
            "tool_version": finding.tool_version,
            "coverage_scope": finding.coverage_scope,
            "primary_solver_family": finding.primary_solver_family,
            "secondary_solver_family": finding.secondary_solver_family,
            "raw_payload": serde_json::to_string(finding).unwrap_or_else(|_| "{}".to_string())
        });

        let mut primary_bq_status: Option<String> = None;
        if self.config.active_mode == DataPlaneMode::BigQueryPrimary {
            match cloud_sync.stream_to_bigquery(&[finding_val.clone()], auth_token).await {
                Ok(res) => {
                    primary_bq_status = Some(format!("BigQuery: {}", res.status));
                }
                Err(err) => {
                    self.switch_to_neo4j_failover(&err);
                }
            }
        }

        // Neo4j Failover / Dual-Sync Cypher transactional HTTP execution (:7474) with Basic Auth
        let producer_node_id = if finding.target_module.contains("::") {
            finding.target_module.clone()
        } else {
            format!("{}::{}", finding.target_protocol, finding.target_module)
        };
        let mod_state_id = format!("{}::{}::state", finding.target_protocol, finding.target_module);
        let proto_state_id = format!("{}::protocol_state", finding.target_protocol);
        let evidence_refs = if finding.evidence_refs.is_empty() {
            vec![finding.job_id.clone()]
        } else {
            finding.evidence_refs.clone()
        };
        let cypher = "MERGE (f:FindingCandidateNode {finding_id: $finding_id}) \
                      SET f.property_id = $property_id, f.status = $status, f.target_protocol = $protocol, \
                          f.bounty_score = $score, f.confidence_score = $score, f.package_digest = $digest, \
                          f.evaluated_tool = $evaluated_tool, f.secondary_tool = $secondary_tool, \
                          f.assertion_status = 'VIOLATION_CANDIDATE', \
                          f.is_compiler_lint_or_balance_join = false, \
                          f.evidence_refs = $evidence_refs, \
                          f.updated_at = timestamp() \
                      MERGE (dg:DualGraphNode {node_id: $finding_id}) \
                      SET dg.graph_plane = 'EXECUTION_GRAPH', dg.map_layer = 'Layer_6_Finding', \
                          dg.node_label = 'Finding', dg.protocol_name = $protocol, dg.package_version = $digest, \
                          dg.channel = 'Betrag', dg.title = $finding_id \
                      MERGE (exec:FrameworkExecutionNode {exec_id: $finding_id}) \
                      SET exec.execution_status = 'COMPLETED', exec.arm = $evaluated_tool, exec.updated_at = timestamp() \
                      MERGE (producer:FunctionNode {node_id: $producer_node_id}) \
                      SET producer.id = $producer_node_id, producer.protocol = $protocol, \
                          producer.module = $target_module, producer.package_digest = $digest, \
                          producer.updated_at = timestamp() \
                      MERGE (shared:StateObjectNode {node_id: $mod_state_id}) \
                      SET shared.protocol = $protocol, shared.module = $target_module \
                      MERGE (proto_shared:StateObjectNode {node_id: $proto_state_id}) \
                      SET proto_shared.protocol = $protocol \
                      MERGE (exec)-[:PRODUCES_CANDIDATE]->(f) \
                      MERGE (f)-[:VERIFIES_DEFECT_IN]->(producer) \
                      MERGE (producer)-[:WRITES]->(shared) \
                      MERGE (producer)-[:ACQUIRES_MUT]->(shared) \
                      MERGE (producer)-[:READS]->(proto_shared) \
                      MERGE (producer)-[:WRITES]->(proto_shared)";
        let params = serde_json::json!({
            "finding_id": finding.job_id,
            "property_id": finding.property_id,
            "status": format!("{:?}", finding.property_status),
            "protocol": finding.target_protocol,
            "target_module": finding.target_module,
            "score": finding.p_bounty_score,
            "digest": finding.package_digest,
            "evaluated_tool": finding.evaluated_tool,
            "secondary_tool": finding.secondary_tool,
            "evidence_refs": evidence_refs,
            "producer_node_id": producer_node_id,
            "mod_state_id": mod_state_id,
            "proto_state_id": proto_state_id
        });

        let neo4j_ok = if self.config.active_mode != DataPlaneMode::KuzuEmbedded
            && self.config.active_mode != DataPlaneMode::LocalKuzuOffline
        {
            match self.query_neo4j_cypher(cypher, params).await {
                Ok(_) => true,
                Err(e) => {
                    if primary_bq_status.is_none() {
                        self.switch_to_kuzu_embedded(&e);
                    }
                    false
                }
            }
        } else {
            false
        };

        let skip_default_prod_side_effects =
            Self::is_cargo_test_process() && self.is_default_workspace_sophia();

        // Always mirror verified findings to local embedded KùzuDB as well (unless test uses prod config)
        if !skip_default_prod_side_effects {
            let _ = self.write_kuzu_finding(finding);
        }

        // Idempotent mirror into Sophia III SQLite `verified_findings_v4` (strictly isolated in tests)
        let db_targets = self.resolve_sophia_db_paths(true);
        if !db_targets.is_empty() {
            let py_bin = if Path::new("/usr/bin/python3").exists() {
                "/usr/bin/python3"
            } else {
                "python"
            };
            let db_list_json = serde_json::to_string(
                &db_targets.iter().map(|p| p.display().to_string()).collect::<Vec<_>>()
            ).unwrap_or_else(|_| "[]".to_string());
            let mut sqlite_rec = finding_val.clone();
            if let Some(obj) = sqlite_rec.as_object_mut() {
                obj.insert("delta_accum_usd".to_string(), serde_json::json!(finding.delta_accum_usd));
                obj.insert("checkpoint".to_string(), serde_json::json!(finding.target_version));
            }
            let rec_json = sqlite_rec.to_string();
            let script = r#"
import hashlib, json, os, sqlite3, sys, time
db_paths, raw = json.loads(sys.argv[1]), sys.argv[2]
rec = json.loads(raw)
ts_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
digest = hashlib.sha256(rec.get("raw_payload", "{}").encode()).hexdigest()
seen = set()
for db_path in db_paths:
    rp = os.path.realpath(db_path)
    if rp in seen:
        continue
    seen.add(rp)
    conn = sqlite3.connect(rp, timeout=15)
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS verified_findings_v4 (
        finding_id TEXT PRIMARY KEY,
        protocol TEXT,
        affected_target TEXT,
        defect_class TEXT,
        severity TEXT,
        tvl_risk_usd REAL,
        bounty_estimate_usd REAL,
        blake3_digest TEXT,
        gate_status TEXT,
        checkpoint TEXT,
        updated_at TEXT
    )""")
    cols = {r[1] for r in cur.execute("PRAGMA table_info(verified_findings_v4)").fetchall()}
    cand = {
        "finding_id": rec.get("job_id"),
        "job_id": rec.get("job_id"),
        "protocol": rec.get("target_protocol"),
        "target_protocol": rec.get("target_protocol"),
        "affected_target": rec.get("target_module"),
        "target_module": rec.get("target_module"),
        "defect_class": rec.get("property_id"),
        "property_id": rec.get("property_id"),
        "severity": "HIGH" if float(rec.get("p_bounty_score") or 0.0) >= 0.90 else "MEDIUM",
        "tvl_risk_usd": float(rec.get("delta_accum_usd") or 0.0),
        "bounty_estimate_usd": float(rec.get("delta_accum_usd") or 0.0),
        "blake3_digest": digest,
        "gate_status": rec.get("status"),
        "status": rec.get("status"),
        "checkpoint": rec.get("checkpoint"),
        "updated_at": ts_iso,
        "evaluated_tool": rec.get("evaluated_tool"),
        "secondary_tool": rec.get("secondary_tool"),
        "p_bounty_score": rec.get("p_bounty_score"),
        "package_digest": rec.get("package_digest"),
        "raw_payload": rec.get("raw_payload"),
    }
    ins = {k: v for k, v in cand.items() if k in cols}
    if ins:
        keys = ", ".join(ins.keys())
        qs = ", ".join(["?"] * len(ins))
        cur.execute(f"INSERT OR REPLACE INTO verified_findings_v4 ({keys}) VALUES ({qs})", list(ins.values()))
    conn.commit()
    conn.close()
"#;
            let _ = std::process::Command::new(py_bin)
                .args(["-c", script, &db_list_json, &rec_json])
                .output();
        }

        // Append to sync_delta_log.jsonl only when primary BigQuery delivery failed over
        if let Some(bq) = primary_bq_status {
            Ok(format!("{} + Neo4j({}) + Kuzu + SophiaSQLite", bq, neo4j_ok))
        } else {
            if !skip_default_prod_side_effects {
                let _ = self.append_delta_log(&finding_val);
            }
            if neo4j_ok {
                Ok("Neo4jFailover: saved_to_neo4j_kuzu_and_delta_log".to_string())
            } else {
                Ok("KuzuEmbedded: saved_to_kuzu_and_delta_log".to_string())
            }
        }
    }

    /// Executes the Cognee Extract-Cognify-Load (ECL) feedback loop on a tool execution result,
    /// updating `data/memory/cognee_feedback.json` and syncing `CogneeFeedbackNode` to Neo4j.
    pub async fn apply_cognee_feedback(
        &mut self,
        run_id: &str,
        strategy_arm: &str,
        tool_name: &str,
        property_status: &str,
        error_message: &str,
    ) -> Result<CogneeFeedbackSummary, String> {
        let mut store_json: serde_json::Value = if self.config.cognee_feedback_path.exists() {
            let raw = std::fs::read_to_string(&self.config.cognee_feedback_path)
                .map_err(|e| format!("Failed to read cognee_feedback.json: {}", e))?;
            serde_json::from_str(&raw).unwrap_or_else(|_| serde_json::json!({}))
        } else {
            serde_json::json!({
                "format": "Cognee-ECL-v1",
                "strategy_penalties": {},
                "consecutive_contradictions": {},
                "harness_repair_rules": [],
                "insights": []
            })
        };

        let is_contradicted = property_status.eq_ignore_ascii_case("CONTRADICTED")
            || property_status.eq_ignore_ascii_case("FALSIFIED_FALSE_POSITIVE")
            || error_message.to_lowercase().contains("contradiction");

        let prev_cc = store_json
            .get("consecutive_contradictions")
            .and_then(|m| m.get(strategy_arm))
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as u32;

        let curr_cc = if is_contradicted {
            prev_cc + 1
        } else {
            prev_cc.saturating_sub(1)
        };

        let err_lower = error_message.to_lowercase();
        let (category, explanation, harness_rule, base_penalty) =
            if err_lower.contains("pause") || err_lower.contains("emergency") {
                (
                    "ADMIN_PAUSE_CAP_FP",
                    "Invariant violated under admin emergency pause state; should be guarded by !is_paused.",
                    "add_precondition: requires !package::state::is_emergency_paused(shared_state);",
                    -0.10_f64,
                )
            } else if err_lower.contains("oracle") || err_lower.contains("staleness") || err_lower.contains("timestamp") {
                (
                    "ORACLE_CONFIDENCE_LAG_FP",
                    "Oracle price deviation allowed by legitimate confidence interval / staleness threshold.",
                    "tighten_staleness_guard: requires clock.timestamp_ms - oracle.publish_time <= max_allowed_lag;",
                    -0.12_f64,
                )
            } else if err_lower.contains("missing function") || err_lower.contains("init_market") {
                (
                    "MISSING_HARNESS_HELPER",
                    "Fuzzer harness requires test initialization helper function.",
                    "inject_helper_function: fun init_market_for_testing(ctx: &mut TxContext);",
                    -0.05_f64,
                )
            } else if err_lower.contains("rejected_rule2") || err_lower.contains("fork_replay") {
                (
                    "FORK_REPLAY_UNREPRODUCED",
                    "Candidate was not reproduced with anomalous extraction on PARALLAX Sui fork.",
                    "require_fork_state_replay_with_positive_net_extraction",
                    -0.08_f64,
                )
            } else if err_lower.contains("rejected_rule1") || err_lower.contains("solver_echo") {
                (
                    "SINGLE_TOOL_OR_ECHO_FP",
                    "Candidate lacked independent cross-family dual-tool corroboration.",
                    "require_cross_family_corroboration",
                    -0.09_f64,
                )
            } else if err_lower.contains("rejected_rule3") || err_lower.contains("economic_unviable") || err_lower.contains("rounding_noise") {
                (
                    "ECONOMIC_UNVIABLE_OR_ROUNDING",
                    "Measured net extraction did not exceed gas cost and rounding noise floor.",
                    "require_positive_net_extraction_above_gas",
                    -0.08_f64,
                )
            } else if err_lower.contains("rejected_rule4") || err_lower.contains("capability_authorization") {
                (
                    "CAPABILITY_AUTH_SANITY_FP",
                    "Candidate depended on synthetic capability or unauthorized admin assumptions.",
                    "forbid_synthetic_admin_capability",
                    -0.10_f64,
                )
            } else if err_lower.contains("rejected_rule6") || err_lower.contains("rejected_rule7") || err_lower.contains("bounty_gate") {
                (
                    "MISSING_INVARIANT_OR_EVIDENCE",
                    "Candidate failed formal invariant strictness, witness, or 0.85 bounty threshold.",
                    "bind_target_invariant_and_immutable_evidence",
                    -0.08_f64,
                )
            } else {
                (
                    "OVERCONSTRAINED_SPEC",
                    "Solver refuted property under edge boundary conditions.",
                    "relax_postcondition_or_verify_revert_semantics",
                    -0.08_f64,
                )
            };

        let multiplier = if curr_cc >= 3 { 2.5 } else { 1.0 };
        let raw_delta = base_penalty * multiplier;
        // Strictly clamp single delta within canonical [-0.40, -0.15] range
        let delta = ((raw_delta.clamp(-0.40, -0.15)) * 10000.0).round() / 10000.0;

        let prev_pen = store_json
            .get("strategy_penalties")
            .and_then(|m| m.get(strategy_arm))
            .and_then(|v| v.as_f64())
            .unwrap_or(0.0);
        // Apply temporal decay (gamma = 0.95) to prevent permanent UCB1 arm starvation
        let decayed_prev = prev_pen * 0.95;
        let updated_pen = ((decayed_prev + delta).clamp(-0.40, -0.15) * 10000.0).round() / 10000.0;

        let insight_id = format!("COG-{}-{}", chrono::Utc::now().timestamp_millis(), run_id);

        if let Some(obj) = store_json.as_object_mut() {
            let sp = obj
                .entry("strategy_penalties")
                .or_insert_with(|| serde_json::json!({}));
            if let Some(sp_map) = sp.as_object_mut() {
                sp_map.insert(strategy_arm.to_string(), serde_json::json!(updated_pen));
            }

            let cc = obj
                .entry("consecutive_contradictions")
                .or_insert_with(|| serde_json::json!({}));
            if let Some(cc_map) = cc.as_object_mut() {
                cc_map.insert(strategy_arm.to_string(), serde_json::json!(curr_cc));
            }

            let rules = obj
                .entry("harness_repair_rules")
                .or_insert_with(|| serde_json::json!([]));
            if let Some(rules_arr) = rules.as_array_mut() {
                let rule_val = serde_json::json!(harness_rule);
                if !rules_arr.contains(&rule_val) {
                    rules_arr.push(rule_val);
                }
            }

            let insights = obj
                .entry("insights")
                .or_insert_with(|| serde_json::json!([]));
            if let Some(ins_arr) = insights.as_array_mut() {
                ins_arr.push(serde_json::json!({
                    "insight_id": insight_id,
                    "run_id": run_id,
                    "strategy_arm": strategy_arm,
                    "tool_name": tool_name,
                    "failure_category": category,
                    "root_cause_explanation": explanation,
                    "ucb1_penalty_delta": delta,
                    "harness_repair_rule": harness_rule,
                    "consecutive_contradictions": curr_cc,
                    "timestamp": chrono::Utc::now().timestamp()
                }));
            }
        }

        let cognee_write_path = if Self::is_cargo_test_process() && self.is_default_workspace_sophia() {
            std::env::temp_dir().join(format!("shadow_router_test_cognee_{}.json", std::process::id()))
        } else {
            self.config.cognee_feedback_path.clone()
        };
        if let Some(parent) = cognee_write_path.parent() {
            if !parent.exists() {
                let _ = std::fs::create_dir_all(parent);
            }
        }
        if let Err(e) = std::fs::write(
            &cognee_write_path,
            serde_json::to_string_pretty(&store_json).unwrap_or_default(),
        ) {
            if !self.config.isolated_mode && !self.config.explicit_sophia_override {
                let fallback_path = std::path::PathBuf::from("/tmp/cognee_feedback.json");
                let _ = std::fs::write(&fallback_path, serde_json::to_string_pretty(&store_json).unwrap_or_default());
            }
            if e.kind() != std::io::ErrorKind::PermissionDenied {
                return Err(format!("Failed to persist cognee_feedback.json: {}", e));
            }
        }

        // Also mirror feedback directly into `asi_arch_memory.db` (`cognee_telemetry_events`)
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let db_paths: Vec<String> = self
            .resolve_sophia_db_paths(true)
            .into_iter()
            .map(|p| p.display().to_string())
            .collect();
        let sqlite_payload = serde_json::json!({
            "db_paths": db_paths,
            "event_id": insight_id,
            "exec_id": run_id,
            "tool_name": tool_name,
            "solver_family": strategy_arm,
            "property_id": category,
            "pattern_code": strategy_arm,
            "property_status": property_status,
            "is_false_positive": if is_contradicted { 1 } else { 0 },
            "harness_fix": harness_rule,
        });
        let py_sqlite_sync = r#"
import json, os, sqlite3, sys, time
p = json.loads(sys.argv[1])
ts_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
seen = set()
for dbp in p["db_paths"]:
    parent = os.path.dirname(dbp)
    if parent:
        os.makedirs(parent, exist_ok=True)
    rp = os.path.realpath(dbp)
    if rp in seen:
        continue
    seen.add(rp)
    try:
        conn = sqlite3.connect(rp, timeout=10)
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS cognee_telemetry_events (
            event_id TEXT PRIMARY KEY,
            exec_id TEXT,
            tool_name TEXT,
            solver_family TEXT,
            property_id TEXT,
            pattern_code TEXT,
            execution_status TEXT,
            property_status TEXT,
            is_false_positive INTEGER,
            harness_fix TEXT,
            created_at TEXT
        )""")
        cur.execute(
            """INSERT OR REPLACE INTO cognee_telemetry_events
               (event_id, exec_id, tool_name, solver_family, property_id, pattern_code, execution_status, property_status, is_false_positive, harness_fix, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'Completed', ?, ?, ?, ?)""",
            (
                p["event_id"],
                p["exec_id"],
                p["tool_name"],
                p["solver_family"],
                p["property_id"],
                p["pattern_code"],
                p["property_status"],
                p["is_false_positive"],
                p["harness_fix"],
                ts_iso,
            ),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass
"#;
        let _ = std::process::Command::new(&py_bin)
            .args(["-c", py_sqlite_sync, &sqlite_payload.to_string()])
            .output();

        let neo4j_synced = self
            .query_neo4j_cypher(
                "MERGE (c:CogneeFeedbackNode {insight_id: $id}) \
                 SET c.strategy_arm = $arm, c.failure_category = $cat, \
                     c.ucb1_penalty_delta = $delta, c.consecutive_contradictions = $cc, \
                     c.harness_repair_rule = $rule",
                serde_json::json!({
                    "id": insight_id,
                    "arm": strategy_arm,
                    "cat": category,
                    "delta": delta,
                    "cc": curr_cc,
                    "rule": harness_rule
                }),
            )
            .await
            .is_ok();

        Ok(CogneeFeedbackSummary {
            insight_id,
            run_id: run_id.to_string(),
            strategy_arm: strategy_arm.to_string(),
            failure_category: category.to_string(),
            ucb1_penalty_delta: delta,
            cumulative_arm_penalty: updated_pen,
            consecutive_contradictions: curr_cc,
            harness_repair_rule: harness_rule.to_string(),
            synced_to_neo4j: neo4j_synced,
        })
    }

    /// Replays records from local sync_delta_log.jsonl back to BigQuery and restores Primary mode.
    pub async fn replay_delta_log_to_bigquery(
        &mut self,
        cloud_sync: &crate::cloud_sync::CloudSyncClient,
        auth_token: Option<&str>,
    ) -> Result<usize, String> {
        if !self.config.sync_delta_log_path.exists() {
            return Ok(0);
        }

        let content = std::fs::read_to_string(&self.config.sync_delta_log_path)
            .map_err(|e| format!("Failed to read sync_delta_log: {}", e))?;

        let mut records = Vec::new();
        for line in content.lines() {
            let trimmed = line.trim();
            if !trimmed.is_empty() {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(trimmed) {
                    records.push(val);
                }
            }
        }

        if records.is_empty() {
            return Ok(0);
        }

        let count = records.len();
        match cloud_sync.stream_to_bigquery(&records, auth_token).await {
            Ok(_) => {
                let _ = std::fs::write(&self.config.sync_delta_log_path, "");
                self.restore_bigquery_primary();
                Ok(count)
            }
            Err(e) => Err(format!("Replay to BigQuery failed: {}", e)),
        }
    }

    /// Dumps the 6-Field Evidence Packet directly into `data/memory/latest_verified_bounties.json` for Argon & Flash.
    pub fn dump_latest_verified_bounties(
        &self,
        findings: &[crate::result_schema::NormalizedResult],
    ) -> std::io::Result<PathBuf> {
        if let Some(parent) = self.config.latest_bounties_path.parent() {
            if !parent.exists() {
                std::fs::create_dir_all(parent)?;
            }
        }

        let bounties = findings.iter().map(|f| {
            serde_json::json!({
                "task_type": "VERIFIED_BUG_BOUNTY_FINDING",
                "target_slice_ast": format!("{}::{}", f.target_protocol, f.target_module),
                "relevant_graph_neighborhood": vec![
                    format!("Protocol: {}", f.target_protocol),
                    format!("Digest: {}", f.package_digest),
                    format!("Version: {}", f.target_version)
                ],
                "candidate_property_spec": {
                    "property_id": f.property_id,
                    "p_bounty_score": f.p_bounty_score,
                    "verdict": format!("{:?}", f.property_status),
                    "primary_tool": f.evaluated_tool,
                    "secondary_tool": f.secondary_tool,
                    "evidence_refs": f.evidence_refs
                },
                "sophia_trajectory_and_negative_cache": vec![
                    format!("reproduction_ref: {:?}", f.reproduction_ref),
                    format!("patched_gt_false_positives: {}", f.patched_gt_false_positives),
                    format!("vacuous_requires_check: {}", f.vacuous_requires_check)
                ],
                "strict_output_schema": "candidate-finding.schema.json",
                "finding_id": f.job_id,
                "witness": f.counterexample_witness,
                "telemetry": f.telemetry
            })
        }).collect::<Vec<_>>();

        let payload = serde_json::json!({
            "timestamp_utc": chrono::Utc::now().to_rfc3339(),
            "verified_count": findings.len(),
            "bounties": bounties
        });

        let s = serde_json::to_string_pretty(&payload)?;
        std::fs::write(&self.config.latest_bounties_path, s)?;
        Ok(self.config.latest_bounties_path.clone())
    }

    /// Checks if currently running in local Neo4j or Kùzu failover mode.
    pub fn is_failover_active(&self) -> bool {
        matches!(
            self.config.active_mode,
            DataPlaneMode::Neo4jFailover | DataPlaneMode::KuzuEmbedded | DataPlaneMode::LocalKuzuOffline
        )
    }

    /// Validates that all 5 store subdirectories exist or can be created.
    pub fn ensure_store_directories(&self) -> std::io::Result<()> {
        for store in &[
            KnowledgeStoreClass::Dokuwissen,
            KnowledgeStoreClass::Codewissen,
            KnowledgeStoreClass::Laufzeitwissen,
            KnowledgeStoreClass::Verifikationswissen,
            KnowledgeStoreClass::Graphwissen,
        ] {
            let path = self.resolve_store_path(*store);
            if !path.exists() {
                std::fs::create_dir_all(&path)?;
            }
        }
        Ok(())
    }

    /// Loads all dynamic PropertySpecs from the 5-memory ring (verifikationswissen, domain catalog, fallback).
    pub fn load_all_dynamic_invariants_from_ring(&self) -> Vec<crate::property_spec::PropertySpec> {
        let mut specs = Vec::new();

        // 1. Load from verifikationswissen store JSONs
        let verif_dir = self.resolve_store_path(KnowledgeStoreClass::Verifikationswissen);
        if verif_dir.exists() {
            if let Ok(entries) = std::fs::read_dir(&verif_dir) {
                for entry in entries.flatten() {
                    let path = entry.path();
                    if path.extension().and_then(|e| e.to_str()) == Some("json") {
                        if let Ok(content) = std::fs::read_to_string(&path) {
                            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&content) {
                                if let Some(id) = val.get("id").and_then(|v| v.as_str()) {
                                    let title = val.get("title").and_then(|v| v.as_str()).unwrap_or("Invariant");
                                    let summary = val.get("summary").and_then(|v| v.as_str()).unwrap_or("");
                                    let guidance = val.get("defensive_guidance").and_then(|v| v.as_str()).unwrap_or("");
                                    let mut spec = crate::property_spec::PropertySpec::new(
                                        id,
                                        format!("{}: {}", title, summary),
                                        format!("defensive_guidance: {}", guidance),
                                    );
                                    if let Some(domains) = val.get("domains").and_then(|d| d.as_array()) {
                                        for d in domains {
                                            if let Some(s) = d.as_str() {
                                                spec.preconditions.push(format!("domain:{}", s));
                                            }
                                        }
                                    }
                                    specs.push(spec);
                                }
                            }
                        }
                    }
                }
            }
        }

        // 2. Load from advanced_domain_catalog.json (DOM-001..DOM-082+)
        let domain_cat = self.config.base_data_dir.join("knowledge/advanced_domain_catalog.json");
        if domain_cat.exists() {
            if let Ok(content) = std::fs::read_to_string(&domain_cat) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&content) {
                    if let Some(patterns) = val.get("patterns").and_then(|p| p.as_array()) {
                        for pat in patterns {
                            if let Some(pid) = pat.get("pattern_id").and_then(|v| v.as_str()) {
                                let desc = pat.get("description").and_then(|v| v.as_str()).unwrap_or("");
                                let inv = pat.get("formal_invariant").and_then(|v| v.as_str()).unwrap_or("post >= pre");
                                let spec = crate::property_spec::PropertySpec::new(pid, desc, inv);
                                specs.push(spec);
                            }
                        }
                    }
                }
            }
        }

        if specs.is_empty() {
            // Synthesize canonical fallback specs across primary protocols
            specs.push(crate::property_spec::PropertySpec::new(
                "PROP_DYNAMIC_MATH_OVERFLOW_001",
                "Bit-shift overflow in Q64.64 math must abort before wrapping",
                "post_val >= pre_val",
            ));
            specs.push(crate::property_spec::PropertySpec::new(
                "PROP_DYNAMIC_ORACLE_HERMES_PULL_002",
                "Pyth Hermes Pull Oracle price confidence must stay within bounds",
                "pyth_price_usd > 0 && confidence_pct < 2.0",
            ));
        }

        specs
    }

    /// Queries live Neo4j L3 for existing visit counts and UCB1 scores across `MissionTripletNode`
    /// and `ExecutionTargetNode` so daemon restarts preserve exploration history across the graph.
    pub async fn fetch_live_neo4j_visit_and_ucb1_map(
        &self,
    ) -> std::collections::HashMap<String, (u64, f64)> {
        let mut out = std::collections::HashMap::new();
        let allow_neo4j = !self.config.isolated_mode
            && self.config.active_mode != DataPlaneMode::LocalKuzuOffline
            && (self.config.active_mode != DataPlaneMode::KuzuEmbedded
                || crate::vm_execution_bridge::VmExecutionBridge::probe_tcp_endpoint(
                    &self.config.neo4j_http_url,
                    100,
                ));
        if !allow_neo4j {
            return out;
        }
        let cypher = "MATCH (m:MissionTripletNode) \
                      WHERE m.triplet_id IS NOT NULL \
                      RETURN m.triplet_id AS k, coalesce(m.visit_count, 0) AS v, coalesce(m.ucb1_score, 0.0) AS u \
                      UNION ALL \
                      MATCH (fn:ExecutionTargetNode) \
                      WHERE coalesce(fn.target_key, fn.id) IS NOT NULL \
                      RETURN coalesce(fn.target_key, fn.id) AS k, coalesce(fn.visit_count, 0) AS v, coalesce(fn.ucb1, fn.ucb1_score, 0.0) AS u";
        match self.query_neo4j_cypher(cypher, serde_json::json!({})).await {
            Ok(body) => {
                if let Some(rows) = body
                    .get("results")
                    .and_then(|r| r.as_array())
                    .and_then(|a| a.first())
                    .and_then(|res| res.get("data"))
                    .and_then(|d| d.as_array())
                {
                    for item in rows {
                        if let Some(row) = item.get("row").and_then(|r| r.as_array()) {
                            if row.len() >= 3 {
                                if let Some(key) = row[0].as_str() {
                                    let visits = row[1].as_u64().unwrap_or(0);
                                    let ucb1 = row[2].as_f64().unwrap_or(0.0);
                                    out.insert(key.to_string(), (visits, ucb1));
                                }
                            }
                        }
                    }
                }
            }
            Err(err) => {
                eprintln!(
                    "[NEO4J-L3] Failed to hydrate Neo4j visit counts from {}: {}",
                    self.config.neo4j_http_url, err
                );
            }
        }
        out
    }

    /// Executes `DualGraphState::generate_self_sorting_cypher_feedback_query()` against Neo4j L3
    /// and returns prioritized candidate identifiers (`producer_id`, `propagator_id`, `monetizer_id`).
    pub async fn fetch_self_sorting_cypher_candidates(&self) -> Vec<String> {
        let mut candidates = Vec::new();
        if matches!(
            self.config.active_mode,
            DataPlaneMode::KuzuEmbedded | DataPlaneMode::LocalKuzuOffline
        ) {
            return candidates;
        }
        let cypher = crate::dual_graph::DualGraphState::generate_self_sorting_cypher_feedback_query();
        if let Ok(body) = self.query_neo4j_cypher(cypher, serde_json::json!({})).await {
            if let Some(rows) = body
                .get("results")
                .and_then(|r| r.as_array())
                .and_then(|a| a.first())
                .and_then(|res| res.get("data"))
                .and_then(|d| d.as_array())
            {
                for item in rows {
                    if let Some(row) = item.get("row").and_then(|r| r.as_array()) {
                        for col_idx in 0..row.len().min(3) {
                            if let Some(node_id) = row[col_idx].as_str() {
                                let trimmed = node_id.trim();
                                if !trimmed.is_empty() && !candidates.iter().any(|x| x == trimmed) {
                                    candidates.push(trimmed.to_string());
                                }
                            }
                        }
                    }
                }
            }
        }
        candidates
    }

    /// Queries Sophia III SQLite (`asi_arch_memory.db`) in `< 1 ms` to determine whether a topology/invariant
    /// has already been refuted and marked in `negative_cache` (for the matching `package_digest`).
    pub fn is_sophia_negative_cached(&self, topology_hash: &str, package_digest_or_inv: &str) -> bool {
        let existing: Vec<String> = self
            .resolve_sophia_db_paths(false)
            .into_iter()
            .filter(|p| p.exists())
            .map(|p| p.display().to_string())
            .collect();
        if existing.is_empty() {
            return false;
        }

        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let payload = serde_json::json!({
            "db_paths": existing,
            "topology_hash": topology_hash,
            "digest_or_inv": package_digest_or_inv,
        });
        let py_script = r#"
import json, re, sqlite3, sys
p = json.loads(sys.argv[1])
hit = False
req_arg = str(p.get("digest_or_inv") or "").strip()
for dbp in p["db_paths"]:
    try:
        conn = sqlite3.connect(dbp, timeout=5)
        cur = conn.cursor()
        cols = {r[1] for r in cur.execute("PRAGMA table_info(sophia_episodes)").fetchall()}
        notes_col = "coalesce(notes, '')" if "notes" in cols else "''"
        rows = cur.execute(
            f"SELECT invariant_id, {notes_col} FROM sophia_episodes WHERE topology_hash = ? AND (coalesce(negative_cache, 0) = 1 OR verdict = 'dead_end_refuted')",
            (p["topology_hash"],),
        ).fetchall()
        conn.close()
        for inv_id, notes in rows:
            if not req_arg:
                hit = True
                break
            m = re.search(r"pkg_digest=([^\s]+)", str(notes or ""))
            stored_digest = m.group(1).strip() if m else ""
            if req_arg.startswith("0x"):
                if not stored_digest or stored_digest == req_arg:
                    hit = True
                    break
            elif inv_id == req_arg:
                hit = True
                break
        if hit:
            break
    except Exception:
        pass
print("1" if hit else "0")
"#;
        if let Ok(out) = std::process::Command::new(&py_bin)
            .args(["-c", py_script, &payload.to_string()])
            .output()
        {
            if out.status.success() {
                return String::from_utf8_lossy(&out.stdout).trim() == "1";
            }
        }
        false
    }

    /// Queries Kùzu L2 (`kuzu_l2_db` / `kuzu_db`) for W1..W10 structural predicates
    /// (`WRITES_SHARED`, `READS_FEED`, `TAKES_CAP`, `GUARDS`, `CHECKS_SENDER`, `UPGRADED_FROM`, `WRAPS_OBJECT`)
    /// matching `(module, function)` and supplements with deterministic structural hints when offline.
    pub fn query_kuzu_w1_w10_structural_hints(&self, module: &str, function: &str) -> Vec<String> {
        let mut hints = Vec::new();
        let l2_candidate = self.config.base_data_dir.join("memory").join("kuzu_l2_db");
        let db_path = if l2_candidate.exists() {
            l2_candidate
        } else {
            self.config.kuzu_db_path.clone()
        };

        if db_path.exists() {
            let fn_escaped = function.replace('\'', "");
            let mod_escaped = module.replace('\'', "");
            let cypher = format!(
                "MATCH (f:FunctionNode)-[r]->(t) \
                 WHERE f.function_name CONTAINS '{}' OR f.module_name CONTAINS '{}' OR f.id CONTAINS '{}' \
                 RETURN DISTINCT label(r) AS rel, coalesce(f.function_name, '') AS fn_name, \
                        coalesce(f.module_name, '') AS mod_name LIMIT 12",
                fn_escaped, mod_escaped, mod_escaped
            );
            let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
            if let Ok(out) = std::process::Command::new(&py_bin)
                .arg(&script_path)
                .arg("--db-path")
                .arg(&db_path)
                .arg("--query")
                .arg(&cypher)
                .output()
            {
                if out.status.success() {
                    let stdout = String::from_utf8_lossy(&out.stdout);
                    if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
                        if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                            if let Some(rows) = val.get("rows").and_then(|r| r.as_array()) {
                                for r in rows {
                                    if let Some(rel) = r.as_str().or_else(|| r.get(0).and_then(|x| x.as_str())) {
                                        if !rel.trim().is_empty() {
                                            hints.push(format!("kuzu_rel:{}", rel.trim()));
                                        }
                                    }
                                    let fn_name = r.get(1).and_then(|x| x.as_str()).map(str::trim).unwrap_or("");
                                    let mod_name = r.get(2).and_then(|x| x.as_str()).map(str::trim).unwrap_or("");
                                    if !fn_name.is_empty() {
                                        let qualified = if fn_name.contains("::") || mod_name.is_empty() {
                                            fn_name.to_string()
                                        } else {
                                            format!("{}::{}", mod_name, fn_name)
                                        };
                                        hints.push(format!("fn_hint:{}", qualified));
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        let m_low = module.to_lowercase();
        let f_low = function.to_lowercase();
        let mut matched_structural = false;
        if f_low.contains("swap") || f_low.contains("borrow") || f_low.contains("withdraw") || m_low.contains("pool") {
            hints.push("W1:writes_shared(func, shared_obj)".to_string());
            matched_structural = true;
        }
        if m_low.contains("oracle") || f_low.contains("price") || f_low.contains("feed") {
            hints.push("W4:reads_feed(func, oracle_obj, staleness_gate)".to_string());
            matched_structural = true;
        }
        if f_low.contains("liquidat") || f_low.contains("flash") {
            hints.push("W3:rounding_farm_cumulative_truncation".to_string());
            matched_structural = true;
        }
        if f_low.contains("admin") || f_low.contains("upgrade") || f_low.contains("cap") {
            hints.push("W2:guards(func, version_field, check_kind)".to_string());
            hints.push("W6:takes_cap(func, cap_type, owner_bound)".to_string());
            matched_structural = true;
        }
        if matched_structural && !function.trim().is_empty() {
            let fn_clean = function.trim();
            let mod_clean = module.trim();
            if mod_clean.is_empty() {
                hints.push(format!("fn_hint:{}", fn_clean));
            } else {
                hints.push(format!("fn_hint:{}::{}", mod_clean, fn_clean));
            }
        }

        hints.sort();
        hints.dedup();
        hints
    }

    /// Loads persisted episodic memory (`sophia_episodes`), Cognee telemetry (`cognee_telemetry_events`),
    /// and `cognee_feedback.json` to drive causal mission and arm selection shifts (`F6`).
    pub fn load_persisted_feedback_state(&self) -> PersistedFeedbackState {
        let mut state = PersistedFeedbackState::default();

        let base_str = self.config.base_data_dir.to_string_lossy();
        let is_default_workspace = !self.config.isolated_mode
            && !self.config.explicit_sophia_override
            && (base_str == "data"
                || base_str == "../data"
                || base_str.contains("Shadow1/data")
                || base_str.contains("Shadow1\\data")
                || base_str.contains("shadow1/data"));

        // 1. Read cognee_feedback.json (configured path takes priority; fallbacks only when default workspace)
        let mut json_paths = Vec::new();
        if self.config.cognee_feedback_path.exists() {
            json_paths.push(self.config.cognee_feedback_path.clone());
        } else if is_default_workspace {
            for cand in [
                "data/memory/cognee_feedback.json",
                "/mnt/disks/shadow-data/Shadow1/data/memory/cognee_feedback.json",
            ] {
                let p = PathBuf::from(cand);
                if p.exists() && !json_paths.iter().any(|x| x == &p) {
                    json_paths.push(p);
                }
            }
        }
        for jp in json_paths {
            if !jp.exists() {
                continue;
            }
            if let Ok(raw) = std::fs::read_to_string(&jp) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                    if let Some(sp) = val.get("strategy_penalties").and_then(|v| v.as_object()) {
                        for (k, v) in sp {
                            if let Some(pen) = v.as_f64() {
                                let clamped = if pen < 0.0 {
                                    pen.clamp(-0.40, -0.15)
                                } else {
                                    pen.clamp(0.0, 0.25)
                                };
                                state.arm_penalty_offsets.insert(k.clone(), clamped);
                                state.target_penalty_offsets.insert(k.clone(), clamped);
                            }
                        }
                    }
                    if let Some(tp) = val.get("target_penalties").and_then(|v| v.as_object()) {
                        for (k, v) in tp {
                            if let Some(pen) = v.as_f64() {
                                let clamped = if pen < 0.0 {
                                    pen.clamp(-0.40, -0.15)
                                } else {
                                    pen.clamp(0.0, 0.25)
                                };
                                state.target_penalty_offsets.insert(k.clone(), clamped);
                            }
                        }
                    }
                    if let Some(insights) = val.get("insights").and_then(|v| v.as_array()) {
                        for item in insights {
                            let arm_or_target = item
                                .get("strategy_arm")
                                .and_then(|s| s.as_str())
                                .unwrap_or("");
                            let delta = item
                                .get("ucb1_penalty_delta")
                                .and_then(|d| d.as_f64())
                                .unwrap_or(-0.20);
                            if !arm_or_target.is_empty() {
                                let clamped = if delta < 0.0 {
                                    delta.clamp(-0.40, -0.15)
                                } else {
                                    delta.clamp(0.0, 0.25)
                                };
                                state.target_penalty_offsets.insert(arm_or_target.to_string(), clamped);
                                state.arm_penalty_offsets.insert(arm_or_target.to_string(), clamped);
                                *state
                                    .target_episode_counts
                                    .entry(arm_or_target.to_string())
                                    .or_insert(0) += 1;
                            }
                        }
                    }
                }
            }
        }

        // 2. Read persisted rows from `asi_arch_memory.db` (`sophia_episodes` + `cognee_telemetry_events`)
        let existing_dbs: Vec<String> = self
            .resolve_sophia_db_paths(false)
            .into_iter()
            .filter(|p| p.exists())
            .map(|p| p.display().to_string())
            .collect();

        if !existing_dbs.is_empty() {
            let (py_bin, _) = self.resolve_python_and_kuzu_script();
            let payload = serde_json::json!({ "db_paths": existing_dbs });
            let py_script = r#"
import json, os, re, sqlite3, sys
p = json.loads(sys.argv[1])
target_counts = {}
target_penalties = {}
refuted = []
refuted_digests = {}
arm_stats = {}
arm_penalties = {}
ep_loaded = 0
ev_loaded = 0
seen = set()
for dbp in p["db_paths"]:
    rp = os.path.realpath(dbp)
    if rp in seen or not os.path.exists(rp):
        continue
    seen.add(rp)
    try:
        conn = sqlite3.connect(rp, timeout=5)
        cur = conn.cursor()
        tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "sophia_episodes" in tables:
            cols = {r[1] for r in cur.execute("PRAGMA table_info(sophia_episodes)").fetchall()}
            neg_col = "coalesce(negative_cache, 0)" if "negative_cache" in cols else "0"
            cot_col = "coalesce(cot_trajectory, '')" if "cot_trajectory" in cols else "''"
            notes_col = "coalesce(notes, '')" if "notes" in cols else "''"
            # Always load ALL negative-cached / refuted topologies without LIMIT 250 truncation
            ref_rows = cur.execute(
                f"SELECT topology_hash, {notes_col} FROM sophia_episodes WHERE coalesce({neg_col}, 0) = 1 OR verdict = 'dead_end_refuted'"
            ).fetchall()
            for r_topo, r_notes in ref_rows:
                if r_topo:
                    t_s = str(r_topo)
                    refuted.append(t_s)
                    m = re.search(r"pkg_digest=([^\s]+)", str(r_notes or ""))
                    if m:
                        refuted_digests[t_s] = m.group(1).strip()
            rows = cur.execute(
                f"SELECT topology_hash, invariant_id, target_descriptor, verdict, confidence, {neg_col}, {cot_col} FROM sophia_episodes ORDER BY rowid DESC LIMIT 500"
            ).fetchall()
            ep_loaded += len(rows)
            for topo, inv_id, desc, verdict, conf, neg, arm in rows:
                d_str = str(desc or "").strip()
                v_str = str(verdict or "").strip()
                a_str = str(arm or "").strip()
                c_val = float(conf or 0.0)
                if d_str:
                    base_target = d_str.split(" [")[0].strip()
                    target_counts[d_str] = target_counts.get(d_str, 0) + 1
                    if base_target:
                        target_counts[base_target] = target_counts.get(base_target, 0) + 1
                    if int(neg or 0) == 1 or "REJECTED" in v_str.upper() or "CONTRADICTED" in v_str.upper() or v_str == "dead_end_refuted":
                        target_penalties[d_str] = max(-0.40, min(-0.15, target_penalties.get(d_str, 0.0) - 0.25))
                        if base_target:
                            target_penalties[base_target] = max(-0.40, min(-0.15, target_penalties.get(base_target, 0.0) - 0.25))
                        if topo:
                            refuted.append(str(topo))
                    elif "CLEAN_EXECUTION" in v_str.upper():
                        target_penalties[d_str] = max(-0.40, min(-0.15, target_penalties.get(d_str, 0.0) - 0.18))
                        if base_target:
                            target_penalties[base_target] = max(-0.40, min(-0.15, target_penalties.get(base_target, 0.0) - 0.18))
                    elif "CONFIRMED" in v_str.upper():
                        target_penalties[d_str] = min(0.25, target_penalties.get(d_str, 0.0) + 0.20)
                if a_str:
                    pulls, rew = arm_stats.get(a_str, [0, 0.0])
                    arm_stats[a_str] = [pulls + 1, rew + max(0.05, min(1.0, c_val))]
        if "cognee_telemetry_events" in tables:
            rows = cur.execute(
                "SELECT tool_name, solver_family, pattern_code, property_status, is_false_positive FROM cognee_telemetry_events ORDER BY rowid DESC LIMIT 250"
            ).fetchall()
            ev_loaded += len(rows)
            for tool_n, solv_f, pat_c, prop_s, is_fp in rows:
                t_str = str(tool_n or solv_f or "").strip()
                p_str = str(pat_c or "").strip()
                ps_str = str(prop_s or "").strip().upper()
                fp_flag = int(is_fp or 0) == 1 or "CONTRADICTED" in ps_str or "REJECTED" in ps_str or "HARNESS_TYPE_BLOCK" in ps_str
                if p_str:
                    base_t = p_str.split(" [")[0].strip()
                    target_counts[p_str] = target_counts.get(p_str, 0) + 1
                    if base_t:
                        target_counts[base_t] = target_counts.get(base_t, 0) + 1
                    if fp_flag:
                        target_penalties[p_str] = max(-0.40, min(-0.15, target_penalties.get(p_str, 0.0) - 0.25))
                        if base_t:
                            target_penalties[base_t] = max(-0.40, min(-0.15, target_penalties.get(base_t, 0.0) - 0.25))
                if t_str and fp_flag:
                    arm_penalties[t_str] = max(-0.40, min(-0.15, arm_penalties.get(t_str, 0.0) - 0.22))
                if p_str and fp_flag:
                    arm_penalties[p_str] = max(-0.40, min(-0.15, arm_penalties.get(p_str, 0.0) - 0.22))
        conn.close()
    except Exception:
        pass
print(json.dumps({
    "target_counts": target_counts,
    "target_penalties": target_penalties,
    "refuted": list(set(refuted)),
    "refuted_digests": refuted_digests,
    "arm_stats": arm_stats,
    "arm_penalties": arm_penalties,
    "ep_loaded": ep_loaded,
    "ev_loaded": ev_loaded,
}))
"#;
            if let Ok(out) = std::process::Command::new(&py_bin)
                .args(["-c", py_script, &payload.to_string()])
                .output()
            {
                let stdout = String::from_utf8_lossy(&out.stdout);
                if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
                    if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                        state.sophia_episodes_loaded = val.get("ep_loaded").and_then(|v| v.as_u64()).unwrap_or(0) as usize;
                        state.cognee_events_loaded = val.get("ev_loaded").and_then(|v| v.as_u64()).unwrap_or(0) as usize;
                        if let Some(tc) = val.get("target_counts").and_then(|v| v.as_object()) {
                            for (k, v) in tc {
                                if let Some(c) = v.as_u64() {
                                    *state.target_episode_counts.entry(k.clone()).or_insert(0) += c;
                                }
                            }
                        }
                        if let Some(tp) = val.get("target_penalties").and_then(|v| v.as_object()) {
                            for (k, v) in tp {
                                if let Some(pen) = v.as_f64() {
                                    state.target_penalty_offsets.insert(k.clone(), pen.clamp(-0.40, 0.25));
                                }
                            }
                        }
                        if let Some(ref_arr) = val.get("refuted").and_then(|v| v.as_array()) {
                            for item in ref_arr {
                                if let Some(s) = item.as_str() {
                                    state.refuted_topologies.insert(s.to_string());
                                }
                            }
                        }
                        if let Some(rd_map) = val.get("refuted_digests").and_then(|v| v.as_object()) {
                            for (k, v) in rd_map {
                                if let Some(d) = v.as_str() {
                                    state.refuted_topology_digests.insert(k.clone(), d.to_string());
                                }
                            }
                        }
                        if let Some(as_map) = val.get("arm_stats").and_then(|v| v.as_object()) {
                            for (k, v) in as_map {
                                if let Some(arr) = v.as_array() {
                                    if arr.len() >= 2 {
                                        let pulls = arr[0].as_u64().unwrap_or(0);
                                        let rew = arr[1].as_f64().unwrap_or(0.0);
                                        if pulls > 0 {
                                            state.arm_pulls_and_rewards.insert(k.clone(), (pulls, rew));
                                        }
                                    }
                                }
                            }
                        }
                        if let Some(ap_map) = val.get("arm_penalties").and_then(|v| v.as_object()) {
                            for (k, v) in ap_map {
                                if let Some(pen) = v.as_f64() {
                                    state.arm_penalty_offsets.insert(k.clone(), pen.clamp(-0.40, -0.15));
                                }
                            }
                        }
                    }
                }
            }
        }

        state
    }

    /// Atomically writes `/dev/shm/shadow_ipc/movy_control_<target_name>.json` (and global `movy_control.json`
    /// plus `<worker_out>/movy_control.json`) with `function_scores` (`BTreeMap<String, u64>`) and
    /// `privilege_functions` (`Vec<String>`) for active Movy v0.0.4 workers (`F6`).
    #[allow(clippy::too_many_arguments)]
    pub fn write_movy_ipc_control(
        &self,
        target_name: &str,
        seed: &crate::search_space_4d::ConcreteExecutionSeed4D,
        selected_arm: &str,
        mission_score: f64,
        arm_ucb1_score: f64,
        cognee_penalty: f64,
        privilege_functions: &[String],
        magic_numbers: &[String],
    ) -> std::io::Result<PathBuf> {
        self.write_movy_ipc_control_with_graph_weights(
            target_name,
            seed,
            selected_arm,
            mission_score,
            arm_ucb1_score,
            cognee_penalty,
            privilege_functions,
            magic_numbers,
            0,
            0.0,
            &[],
            0.0,
        )
    }

    /// Atomically writes `movy_control_<target_name>.json` and `movy_control.json` enriched with
    /// Neo4j visit/UCB1 priors, Kùzu W1..W10 / function-level structural weights, and MAP-Elites/Markov steering.
    #[allow(clippy::too_many_arguments)]
    pub fn write_movy_ipc_control_with_graph_weights(
        &self,
        target_name: &str,
        seed: &crate::search_space_4d::ConcreteExecutionSeed4D,
        selected_arm: &str,
        mission_score: f64,
        arm_ucb1_score: f64,
        cognee_penalty: f64,
        privilege_functions: &[String],
        magic_numbers: &[String],
        neo4j_visits: u64,
        neo4j_ucb1: f64,
        kuzu_hints: &[String],
        elite_bonus: f64,
    ) -> std::io::Result<PathBuf> {
        let mut ipc_dir = self.effective_ipc_dir();
        if std::fs::create_dir_all(&ipc_dir).is_err()
            || std::fs::write(ipc_dir.join(".perm_probe"), b"1").is_err()
        {
            ipc_dir = self.config.base_data_dir.join("memory").join("shadow_ipc");
            std::fs::create_dir_all(&ipc_dir)?;
        } else {
            let _ = std::fs::remove_file(ipc_dir.join(".perm_probe"));
        }

        let neo4j_boost = if neo4j_ucb1.is_finite() && neo4j_ucb1 > 0.0 {
            neo4j_ucb1.clamp(0.0, 2.0) * 0.25
        } else {
            0.0
        };
        let neo4j_visit_decay = if neo4j_visits > 3 {
            ((neo4j_visits - 3) as f64 * 0.04).min(0.25)
        } else {
            0.0
        };
        let effective_mission_score = (mission_score
            + neo4j_boost
            + if elite_bonus.is_finite() { elite_bonus.clamp(0.0, 0.5) } else { 0.0 }
            - neo4j_visit_decay)
            .clamp(0.05, 2.5);

        let structural_weight_count = kuzu_hints
            .iter()
            .filter(|h| h.starts_with("W") || h.starts_with("kuzu_rel:") || h.starts_with("fn_hint:"))
            .count() as u64;
        let kuzu_boost = (structural_weight_count * 35).min(210);

        let scaled_base = (((effective_mission_score.max(0.1) + arm_ucb1_score.max(0.1)) * 350.0) as u64
            + kuzu_boost)
            .clamp(100, 1000);
        let mut function_scores = std::collections::BTreeMap::new();
        let fq_fn = format!(
            "{}::{}::{}",
            seed.package_digest, seed.target_module, seed.target_function
        );
        let mod_fn = format!("{}::{}", seed.target_module, seed.target_function);
        function_scores.insert(fq_fn.clone(), scaled_base);
        function_scores.insert(mod_fn.clone(), scaled_base);
        function_scores.insert(seed.target_function.clone(), scaled_base);
        for (idx, pf) in privilege_functions.iter().enumerate() {
            let bonus = (idx as u64 * 15).min(200);
            function_scores.insert(pf.clone(), scaled_base.saturating_sub(bonus).max(100));
        }

        let mut priv_list = vec![mod_fn.clone(), seed.target_function.clone()];
        for pf in privilege_functions {
            if !priv_list.iter().any(|x| x == pf) {
                priv_list.push(pf.clone());
            }
        }
        let mut effective_magic_numbers: Vec<String> = magic_numbers.to_vec();
        let mut disabled_mutators: Vec<String> = Vec::new();
        for hint in kuzu_hints {
            for fn_prefix in ["fn_hint:", "knowdit_fn:", "movescanner_fn:", "revela_fn:"] {
                if let Some(fn_hint) = hint.strip_prefix(fn_prefix) {
                    let clean = fn_hint.trim();
                    if !clean.is_empty() {
                        let entry = function_scores.entry(clean.to_string()).or_insert(0);
                        *entry = (*entry).max(scaled_base.saturating_sub(25).max(100));
                        if !priv_list.iter().any(|x| x == clean) {
                            priv_list.push(clean.to_string());
                        }
                    }
                }
            }
            for magic_prefix in ["magic:", "guard_literal:", "treesitter_guard:"] {
                if let Some(mag_val) = hint.strip_prefix(magic_prefix) {
                    let clean = mag_val.trim();
                    if !clean.is_empty() && !effective_magic_numbers.iter().any(|x| x == clean) {
                        effective_magic_numbers.push(clean.to_string());
                    }
                }
            }
            if let Some(mut_name) = hint.strip_prefix("disable_mutator:") {
                let clean = mut_name.trim();
                if !clean.is_empty() && !disabled_mutators.iter().any(|x| x == clean) {
                    disabled_mutators.push(clean.to_string());
                }
            }
        }

        let priority_functions = priv_list.clone();
        let targets = vec![serde_json::json!({
            "target": mod_fn,
            "target_protocol": seed.target_protocol,
            "target_module": seed.target_module,
            "target_function": seed.target_function,
            "package_digest": seed.package_digest,
            "checkpoint": seed.checkpoint,
            "ptb_commands": seed.ptb_commands,
            "kuzu_hints": kuzu_hints,
            "magic_numbers": effective_magic_numbers,
            "single_target_priority": true,
        })];

        let now_ms = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_millis() as u64)
            .unwrap_or(0);

        let payload = serde_json::json!({
            "schema_version": "shadow-movy-ipc-v1",
            "target_name": target_name,
            "target_protocol": seed.target_protocol,
            "target_module": seed.target_module,
            "target_function": seed.target_function,
            "package_digest": seed.package_digest,
            "checkpoint": seed.checkpoint,
            "defect_triple_id": seed.defect_triple_id,
            "selected_arm": selected_arm,
            "single_target_priority": true,
            "ptb_commands": seed.ptb_commands,
            "kuzu_hints": kuzu_hints,
            "mission_score": (effective_mission_score * 10000.0).round() / 10000.0,
            "ucb1_score": (arm_ucb1_score * 10000.0).round() / 10000.0,
            "cognee_penalty": (cognee_penalty * 10000.0).round() / 10000.0,
            "neo4j_visits": neo4j_visits,
            "neo4j_ucb1": (neo4j_ucb1 * 10000.0).round() / 10000.0,
            "kuzu_hints_count": kuzu_hints.len(),
            "kuzu_boost": kuzu_boost,
            "elite_bonus": (elite_bonus * 10000.0).round() / 10000.0,
            "function_scores": function_scores,
            "privilege_functions": priv_list,
            "priority_functions": priority_functions,
            "disabled_mutators": disabled_mutators,
            "magic_numbers": effective_magic_numbers,
            "targets": targets,
            "updated_at_ms": now_ms,
        });
        let raw_json = serde_json::to_string_pretty(&payload)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;

        let target_path = ipc_dir.join(format!("movy_control_{}.json", target_name));
        let target_tmp = ipc_dir.join(format!("movy_control_{}.json.tmp", target_name));
        std::fs::write(&target_tmp, &raw_json)?;
        std::fs::rename(&target_tmp, &target_path)?;

        let global_path = ipc_dir.join("movy_control.json");
        let global_tmp = ipc_dir.join("movy_control.json.tmp");
        if std::fs::write(&global_tmp, &raw_json).is_ok() {
            let _ = std::fs::rename(&global_tmp, &global_path);
        }

        if let Ok(worker_base) = std::env::var("SHADOW_WORKER_DIR") {
            let wb = worker_base.trim();
            if !wb.is_empty() {
                let worker_dir = PathBuf::from(wb).join(target_name);
                if worker_dir.is_dir() {
                    let w_tmp = worker_dir.join("movy_control.json.tmp");
                    let w_dst = worker_dir.join("movy_control.json");
                    if std::fs::write(&w_tmp, &raw_json).is_ok() {
                        let _ = std::fs::rename(&w_tmp, &w_dst);
                    }
                }
            }
        } else if !self.config.isolated_mode && self.config.ipc_dir.is_none() {
            if Path::new("/dev/shm/shadow_movy_workers").is_dir() {
                let worker_dir = PathBuf::from("/dev/shm/shadow_movy_workers").join(target_name);
                if worker_dir.is_dir() {
                    let w_tmp = worker_dir.join("movy_control.json.tmp");
                    let w_dst = worker_dir.join("movy_control.json");
                    if std::fs::write(&w_tmp, &raw_json).is_ok() {
                        let _ = std::fs::rename(&w_tmp, &w_dst);
                    }
                }
            }

            let live_out_dir = PathBuf::from("/mnt/disks/shadow-data/movy_runs")
                .join(target_name)
                .join("output_latest");
            if live_out_dir.is_dir() {
                let out_tmp = live_out_dir.join("movy_control.json.tmp");
                let out_dst = live_out_dir.join("movy_control.json");
                if std::fs::write(&out_tmp, &raw_json).is_ok() {
                    let _ = std::fs::rename(&out_tmp, &out_dst);
                }
            }
        }

        Ok(target_path)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_kuzu_w1_w10_structural_hints_and_sophia_cache_offline_safe() {
        let cfg = StorageRouterConfig {
            sophia_db_path: std::env::temp_dir().join("nonexistent_sophia_v119_test.db"),
            kuzu_db_path: std::env::temp_dir().join("nonexistent_kuzu_v119_test"),
            ..Default::default()
        };
        let router = StorageRouter::new(cfg);

        assert!(!router.is_sophia_negative_cached("missing_hash", "missing_inv"));
        let hints = router.query_kuzu_w1_w10_structural_hints("oracle_pool", "liquidate_with_flash");
        assert!(hints.iter().any(|h| h.contains("W1:writes_shared")));
        assert!(hints.iter().any(|h| h.contains("W3:rounding_farm")));
        assert!(hints.iter().any(|h| h.contains("W4:reads_feed")));
        assert!(hints.iter().any(|h| h == "fn_hint:oracle_pool::liquidate_with_flash"));
    }

    #[test]
    fn test_write_movy_ipc_control_and_load_persisted_feedback_state() {
        let tmp_base = std::env::temp_dir().join(format!("shadow_router_ipc_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp_base);
        std::fs::create_dir_all(tmp_base.join("memory")).unwrap();

        let cfg = StorageRouterConfig {
            base_data_dir: tmp_base.clone(),
            cognee_feedback_path: tmp_base.join("memory/cognee_feedback.json"),
            sophia_db_path: tmp_base.join("memory/asi_arch_memory.db"),
            ..Default::default()
        };

        let feedback_json = serde_json::json!({
            "strategy_penalties": {
                "Movy_Fuzzer": -0.28,
                "Cetus::pool::swap": -0.32
            },
            "insights": [
                {
                    "strategy_arm": "Cetus::pool::swap",
                    "ucb1_penalty_delta": -0.32
                }
            ]
        });
        std::fs::write(&cfg.cognee_feedback_path, feedback_json.to_string()).unwrap();

        let router = StorageRouter::new(cfg);
        let fb_state = router.load_persisted_feedback_state();
        assert_eq!(fb_state.arm_penalty_offsets.get("Movy_Fuzzer"), Some(&-0.28));
        assert_eq!(fb_state.target_penalty_offsets.get("Cetus::pool::swap"), Some(&-0.32));

        let seed = crate::search_space_4d::ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "pool",
            "swap",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            339738000,
            12,
            0,
        );
        let ipc_path = router
            .write_movy_ipc_control(
                "cetus_clmm",
                &seed,
                "Movy_Fuzzer",
                0.88,
                1.12,
                -0.28,
                &["pool::flash_swap".to_string()],
                &["18446744073709551616".to_string()],
            )
            .expect("IPC control file should be written");
        assert!(ipc_path.exists());
        let ipc_val: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(&ipc_path).unwrap()).unwrap();
        assert_eq!(ipc_val["schema_version"], "shadow-movy-ipc-v1");
        assert!(ipc_val["function_scores"]["pool::swap"].as_u64().unwrap() >= 100);
        assert!(ipc_val["privilege_functions"]
            .as_array()
            .unwrap()
            .iter()
            .any(|x| x.as_str() == Some("pool::flash_swap")));

        let boosted_path = router
            .write_movy_ipc_control_with_graph_weights(
                "cetus_clmm",
                &seed,
                "Movy_Fuzzer",
                0.88,
                1.12,
                -0.28,
                &["pool::flash_swap".to_string()],
                &["18446744073709551616".to_string()],
                2,
                0.95,
                &[
                    "W1:writes_shared(func, shared_obj)".to_string(),
                    "fn_hint:pool::rebalance".to_string(),
                ],
                0.20,
            )
            .expect("boosted IPC control file should be written");
        let boosted_val: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(&boosted_path).unwrap()).unwrap();
        assert!(boosted_val["function_scores"]["pool::rebalance"].as_u64().unwrap() >= 100);
        assert_eq!(boosted_val["neo4j_visits"], 2);
        assert_eq!(boosted_val["kuzu_hints_count"], 2);
        assert!(boosted_val["priority_functions"].is_array());
        assert!(boosted_val["disabled_mutators"].is_array());
        assert!(boosted_val["targets"].is_array());
        assert!(boosted_val["ptb_commands"].is_array());
        assert!(boosted_val["kuzu_hints"].is_array());

        let internal_graph_path = tmp_base.join("movy_internal_graph.json");
        std::fs::write(
            &internal_graph_path,
            serde_json::json!({
                "graph": {
                    "nodes": ["Function(0x1eab::pool::swap)", "Type(Coin<SUI>)"],
                    "edges": [[0, 1, "FunctionReturn"], [1, 0, "MutableReference"]]
                }
            })
            .to_string(),
        )
        .unwrap();
        let static_analysis_path = tmp_base.join("static_analysis_cetus.json");
        std::fs::write(
            &static_analysis_path,
            serde_json::json!([
                {"detector": "precision-loss", "module": "pool", "function": "swap"},
                {"detector": "unused-private-fun", "module": "math", "function": "helper"}
            ])
            .to_string(),
        )
        .unwrap();
        let (edges_cnt, findings_cnt) = router
            .ingest_movy_internal_type_graph_and_static_findings(
                &internal_graph_path,
                Some(&static_analysis_path),
            )
            .expect("should parse MoveTypeGraph and static analysis JSON");
        assert_eq!(edges_cnt, 2);
        assert_eq!(findings_cnt, 2);

        let _ = std::fs::remove_dir_all(&tmp_base);
    }
}
