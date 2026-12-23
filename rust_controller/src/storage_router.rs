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
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};
use crate::framework_adapters::KnowledgeStoreClass;

static NEO4J_L3_UNAVAILABLE_LOGGED: AtomicBool = AtomicBool::new(false);

/// Canonical 6-tuple `MissionKey` for Sophia III negative-cache binding and upgrade invalidation (`V13`).
/// Changing ANY of the 6 components produces a distinct cache key and forces re-evaluation while
/// preserving historical episodic knowledge.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct SophiaMissionKey {
    pub package_digest: String,
    pub checkpoint_or_state_hash: String,
    pub property_id: String,
    pub object_type_binding_hash: String,
    pub seed_corpus_digest: String,
    pub tool_policy_version: String,
}

impl SophiaMissionKey {
    pub fn compute_hash(&self) -> String {
        use sha2::{Digest, Sha256};
        let canonical = format!(
            "v13_6tuple|pkg={}|cp={}|prop={}|obj={}|seed={}|policy={}",
            self.package_digest.trim(),
            self.checkpoint_or_state_hash.trim(),
            self.property_id.trim(),
            self.object_type_binding_hash.trim(),
            self.seed_corpus_digest.trim(),
            self.tool_policy_version.trim(),
        );
        let mut hasher = Sha256::new();
        hasher.update(canonical.as_bytes());
        format!("{:x}", hasher.finalize())
    }

    pub fn from_seed(
        seed: &crate::search_space_4d::ConcreteExecutionSeed4D,
        property_id_override: Option<&str>,
        tool_policy_version: &str,
    ) -> Self {
        use sha2::{Digest, Sha256};
        let prop_id = property_id_override
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| {
                format!(
                    "PROP_DYN_{}_{}_{}",
                    seed.target_protocol.to_uppercase(),
                    seed.target_module.to_uppercase().replace("::", "_"),
                    seed.defect_triple_id
                )
            });
        let obj_binding = {
            let mut h = Sha256::new();
            h.update(
                format!(
                    "{}::{}::{}::DT_{:04}::{}",
                    seed.target_protocol.trim(),
                    seed.target_module.trim(),
                    seed.target_function.trim(),
                    seed.defect_triple_id,
                    seed.integration_context.trim()
                )
                .as_bytes(),
            );
            format!("{:x}", h.finalize())
        };
        let seed_digest = {
            let mut h = Sha256::new();
            h.update(seed.ptb_commands.join("|").as_bytes());
            format!("{:x}", h.finalize())
        };
        Self {
            package_digest: seed.package_digest.trim().to_string(),
            checkpoint_or_state_hash: format!("cp_{}", seed.checkpoint),
            property_id: prop_id,
            object_type_binding_hash: obj_binding,
            seed_corpus_digest: seed_digest,
            tool_policy_version: tool_policy_version.trim().to_string(),
        }
    }
}

/// Executes a child command with a strict wall-clock timeout and non-blocking stdout/stderr pipe readers,
/// killing the child immediately on expiry so a locked Kùzu/SQLite handle can never hang the daemon.
pub fn run_command_with_timeout(
    mut cmd: std::process::Command,
    timeout: Duration,
) -> Result<std::process::Output, String> {
    use std::io::Read;
    use std::process::Stdio;

    cmd.stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut child = cmd
        .spawn()
        .map_err(|e| format!("Failed to spawn subprocess: {}", e))?;

    let mut stdout_pipe = child.stdout.take();
    let mut stderr_pipe = child.stderr.take();
    let out_thread = std::thread::spawn(move || {
        let mut buf = Vec::new();
        if let Some(ref mut p) = stdout_pipe {
            let _ = p.read_to_end(&mut buf);
        }
        buf
    });
    let err_thread = std::thread::spawn(move || {
        let mut buf = Vec::new();
        if let Some(ref mut p) = stderr_pipe {
            let _ = p.read_to_end(&mut buf);
        }
        buf
    });

    let deadline = Instant::now() + timeout;
    let status = loop {
        match child.try_wait() {
            Ok(Some(st)) => break st,
            Ok(None) => {
                if Instant::now() >= deadline {
                    let _ = child.kill();
                    let _ = child.wait();
                    let _ = out_thread.join();
                    let _ = err_thread.join();
                    return Err(format!(
                        "SUBPROCESS_TIMEOUT: command exceeded bounded timeout of {}ms and was terminated",
                        timeout.as_millis()
                    ));
                }
                std::thread::sleep(Duration::from_millis(25));
            }
            Err(e) => {
                let _ = child.kill();
                let _ = child.wait();
                let _ = out_thread.join();
                let _ = err_thread.join();
                return Err(format!("Failed waiting on subprocess: {}", e));
            }
        }
    };

    let stdout = out_thread.join().unwrap_or_default();
    let stderr = err_thread.join().unwrap_or_default();
    Ok(std::process::Output {
        status,
        stdout,
        stderr,
    })
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum DataPlaneMode {
    BigQueryPrimary,
    Neo4jFailover,
    LocalKuzuOffline,
    KuzuEmbedded,
    CogneeEcl,
}

impl DataPlaneMode {
    /// Maps the controller's `DataPlaneMode` to `shadow_graph_store::DataPlaneMode`.
    pub fn to_graph_store_mode(&self) -> shadow_graph_store::DataPlaneMode {
        match self {
            DataPlaneMode::BigQueryPrimary => shadow_graph_store::DataPlaneMode::BigQueryPrimary,
            DataPlaneMode::Neo4jFailover => shadow_graph_store::DataPlaneMode::Neo4jFailover,
            DataPlaneMode::LocalKuzuOffline
            | DataPlaneMode::KuzuEmbedded
            | DataPlaneMode::CogneeEcl => shadow_graph_store::DataPlaneMode::LocalKuzuHotPath,
        }
    }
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

/// Explicit L3 graph backend selection from `SHADOW_GRAPH_BACKEND`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum GraphBackendMode {
    Auto,
    Neo4j,
    ArcadeDb,
    Disabled,
}

/// Parses `SHADOW_GRAPH_BACKEND` (`arcadedb`, `neo4j`, `none`/`kuzu`/`disabled`/`offline`, or `Auto`).
pub fn resolve_graph_backend_mode() -> GraphBackendMode {
    match std::env::var("SHADOW_GRAPH_BACKEND")
        .ok()
        .map(|v| v.trim().to_ascii_lowercase())
        .as_deref()
    {
        Some("arcadedb") | Some("arcade") => GraphBackendMode::ArcadeDb,
        Some("neo4j") => GraphBackendMode::Neo4j,
        Some("none") | Some("kuzu") | Some("kuzu_embedded") | Some("disabled") | Some("offline") => {
            GraphBackendMode::Disabled
        }
        _ => GraphBackendMode::Auto,
    }
}

fn resolve_canonical_neo4j_http() -> String {
    for env_key in ["SHADOW_NEO4J_HTTP_URL", "NEO4J_HTTP_URL"] {
        if let Ok(val) = std::env::var(env_key) {
            let trimmed = val.trim();
            if !trimmed.is_empty() {
                return trimmed.to_string();
            }
        }
    }
    if matches!(
        resolve_graph_backend_mode(),
        GraphBackendMode::ArcadeDb | GraphBackendMode::Disabled
    ) {
        return "http://127.0.0.1:1".to_string();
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
    // Fail closed to local loopback when SHADOW_NEO4J_HTTP_URL / NEO4J_HTTP_URL / NEO4J_URI is unset;
    // legacy home-LAN endpoints (e.g. 192.168.178.41) are never probed by default.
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

/// Returns true if `p` is one of the canonical production data roots on Azure, GCP, or local workspace.
pub fn is_canonical_prod_data_root(p: &Path) -> bool {
    let s = p.to_string_lossy().replace('\\', "/").to_ascii_lowercase();
    let trimmed = s.trim_end_matches('/');
    matches!(
        trimmed,
        "data"
            | "./data"
            | "../data"
            | "/srv/shadow/prod"
            | "/srv/shadow/prod/data"
            | "/srv/shadow/data"
            | "/opt/shadow/current"
            | "/opt/shadow/current/data"
            | "/mnt/shadow-stage"
            | "/mnt/shadow-stage/data"
            | "/mnt/disks/shadow-data"
            | "/mnt/disks/shadow-data/shadow1"
            | "/mnt/disks/shadow-data/shadow1/data"
            | "/mnt/disks/shadow-data/shadow1_release"
            | "/mnt/disks/shadow-data/shadow1_release/data"
            | "/home/or/shadow1"
            | "/home/or/shadow1/data"
    )
}

/// Central `SHADOW_DATA_ROOT` resolver (Azure `/srv/shadow/prod` / `/srv/shadow/data` / `/opt/shadow/current/data`
/// -> GCP `/mnt/disks/shadow-data/Shadow1/data` -> legacy `/home/or/shadow1/data` -> local `./data`).
pub fn resolve_shadow_data_root() -> PathBuf {
    if let Some(p) = env_nonempty_path("SHADOW_DATA_DIR") {
        return p;
    }
    if let Some(p) = env_nonempty_path("SHADOW_DATA_ROOT") {
        if p.join("data").join("memory").exists() || p.join("data").exists() {
            return p.join("data");
        }
        return p;
    }
    for cand in [
        "/srv/shadow/prod/data",
        "/srv/shadow/prod",
        "/srv/shadow/data",
        "/opt/shadow/current/data",
        "/mnt/disks/shadow-data/Shadow1_release/data",
        "/mnt/disks/shadow-data/Shadow1/data",
        "/home/or/shadow1/data",
    ] {
        let p = PathBuf::from(cand);
        if p.join("memory").exists() || p.exists() {
            return p;
        }
    }
    if Path::new("../data/memory").exists() && !Path::new("data/memory/kuzu_db").exists() {
        PathBuf::from("../data")
    } else {
        PathBuf::from("data")
    }
}

/// Central `SHADOW_IPC_ROOT` resolver (`SHADOW_IPC_ROOT` -> `SHADOW_IPC_DIR` ->
/// `/dev/shm/shadow_ipc` -> `<SHADOW_DATA_ROOT>/memory/shadow_ipc`).
pub fn resolve_shadow_ipc_root() -> PathBuf {
    if let Some(p) = env_nonempty_path("SHADOW_IPC_ROOT").or_else(|| env_nonempty_path("SHADOW_IPC_DIR")) {
        return p;
    }
    if Path::new("/dev/shm").is_dir() {
        PathBuf::from("/dev/shm/shadow_ipc")
    } else {
        resolve_shadow_data_root().join("memory").join("shadow_ipc")
    }
}

/// Resolves the canonical memory directory (`SHADOW_MEMORY_DIR` -> `<base_data_dir>/memory`)
/// for persistent ledgers such as `closed_loop_receipts.jsonl` and `ucb1_bi_telemetry.jsonl`.
pub fn resolve_shadow_memory_dir(base_data_dir: &Path) -> PathBuf {
    if let Some(p) = env_nonempty_path("SHADOW_MEMORY_DIR") {
        return p;
    }
    base_data_dir.join("memory")
}

fn resolve_dir_with_env_candidates(
    env_var: &str,
    candidates: &[PathBuf],
    default_path: &str,
) -> PathBuf {
    if let Some(p) = env_nonempty_path(env_var) {
        return p;
    }
    for cand in candidates {
        if cand.is_dir() {
            return cand.clone();
        }
    }
    PathBuf::from(default_path)
}

/// Central `SHADOW_DATA_ROOT` alias returning the canonical data root directory
/// (`SHADOW_DATA_ROOT` / Azure `/srv/shadow/prod` -> local `./data`).
pub fn resolve_data_root() -> PathBuf {
    resolve_shadow_data_root()
}

/// Central Azure-first Move targets directory resolver (`SHADOW_MOVE_TARGETS_DIR` ->
/// `/srv/shadow/ref/move_targets` -> `<SHADOW_DATA_ROOT>/move_targets` ->
/// `/srv/shadow/prod/move_targets` -> `/mnt/disks/shadow-data/move_targets`).
/// Avoids erroneous `/srv/shadow/prod/data/move_targets` lookups when `SHADOW_DATA_ROOT=/srv/shadow/prod/data`.
pub fn resolve_move_targets_dir() -> PathBuf {
    let candidates = [
        PathBuf::from("/srv/shadow/ref/move_targets"),
        resolve_shadow_data_root().join("move_targets"),
        PathBuf::from("/srv/shadow/prod/move_targets"),
        PathBuf::from("/opt/shadow/current/move_targets"),
        PathBuf::from("/mnt/disks/shadow-data/move_targets"),
    ];
    resolve_dir_with_env_candidates(
        "SHADOW_MOVE_TARGETS_DIR",
        &candidates,
        "/srv/shadow/ref/move_targets",
    )
}

/// Central Azure-first binary root resolver (`SHADOW_BIN_DIR` ->
/// `/usr/local/bin` -> `/srv/shadow/prod/bin` -> `/opt/shadow/current/bin` ->
/// `<SHADOW_DATA_ROOT>/bin` -> `/mnt/disks/shadow-data/bin`).
pub fn resolve_bin_dir() -> PathBuf {
    let candidates = [
        PathBuf::from("/usr/local/bin"),
        PathBuf::from("/srv/shadow/prod/bin"),
        PathBuf::from("/opt/shadow/current/bin"),
        resolve_shadow_data_root().join("bin"),
        PathBuf::from("/mnt/disks/shadow-data/bin"),
    ];
    resolve_dir_with_env_candidates("SHADOW_BIN_DIR", &candidates, "/usr/local/bin")
}

/// Central Azure-first `movy_runs` root resolver (`SHADOW_MOVY_RUNS_DIR` ->
/// `/srv/shadow/prod/movy_runs` -> `<SHADOW_DATA_ROOT>/movy_runs` -> `/mnt/disks/shadow-data/movy_runs`).
pub fn resolve_movy_runs_dir() -> PathBuf {
    let candidates = [
        PathBuf::from("/srv/shadow/prod/movy_runs"),
        resolve_shadow_data_root().join("movy_runs"),
        PathBuf::from("/opt/shadow/current/movy_runs"),
        PathBuf::from("/mnt/disks/shadow-data/movy_runs"),
    ];
    resolve_dir_with_env_candidates(
        "SHADOW_MOVY_RUNS_DIR",
        &candidates,
        "/srv/shadow/prod/movy_runs",
    )
}

/// Canonical SQLite WAL PRAGMA prelude shared by all inline Python SQLite helpers.
const PY_SQLITE_WAL_PRELUDE: &str = r#"
def _shadow_sqlite_connect(db_path, timeout=15):
    c = sqlite3.connect(db_path, timeout=timeout)
    for pragma in (
        "PRAGMA journal_mode = WAL",
        "PRAGMA synchronous = NORMAL",
        "PRAGMA busy_timeout = 5000",
        "PRAGMA wal_autocheckpoint = 0",
    ):
        try:
            c.execute(pragma)
        except sqlite3.OperationalError:
            pass
    return c
"#;

fn format_python_with_sqlite_wal(script_body: &str) -> String {
    format!("import sqlite3\n{PY_SQLITE_WAL_PRELUDE}\n{script_body}")
}

/// Resolves the best available Python interpreter for SQLite / IPC sidecars.
pub fn resolve_sqlite_python_bin() -> String {
    if let Some(explicit) = env_nonempty_path("SHADOW_PYTHON_BIN") {
        if explicit.is_file() {
            return explicit.display().to_string();
        }
    }
    for cand in [
        "/srv/shadow/venvs/shadow-py312/bin/python",
        "/srv/shadow/venvs/shadow-py312/bin/python3",
        ".venv/Scripts/python.exe",
        ".venv/bin/python3",
        "../.venv/Scripts/python.exe",
        "../.venv/bin/python3",
        "/opt/shadow/current/.venv/bin/python3",
        "/srv/shadow/prod/.venv/bin/python3",
        "/mnt/disks/shadow-data/Shadow1/.venv/bin/python3",
    ] {
        let p = Path::new(cand);
        if p.is_file() {
            return p.display().to_string();
        }
    }
    if Path::new("/usr/bin/python3").is_file() {
        "/usr/bin/python3".to_string()
    } else if cfg!(windows) {
        "python".to_string()
    } else {
        "python3".to_string()
    }
}

/// Applies the canonical SQLite WAL hardening PRAGMAs (`journal_mode=WAL`, `synchronous=NORMAL`,
/// `busy_timeout=5000`, `wal_autocheckpoint=0`) to `db_path` and reads back `(journal_mode, synchronous, wal_autocheckpoint)`.
pub fn configure_sqlite_wal_connection(db_path: &Path) -> Result<(String, i64, i64), String> {
    if let Some(parent) = db_path.parent() {
        if !parent.as_os_str().is_empty() {
            let _ = std::fs::create_dir_all(parent);
        }
    }
    let py_bin = resolve_sqlite_python_bin();
    let script = format_python_with_sqlite_wal(
        r#"
import json, sys
c = _shadow_sqlite_connect(sys.argv[1], timeout=5)
jm = str(c.execute("PRAGMA journal_mode").fetchone()[0]).lower()
sync = int(c.execute("PRAGMA synchronous").fetchone()[0])
ckpt = int(c.execute("PRAGMA wal_autocheckpoint").fetchone()[0])
c.commit()
c.close()
print(json.dumps({"journal_mode": jm, "synchronous": sync, "wal_autocheckpoint": ckpt}))
"#,
    );
    let mut cmd = std::process::Command::new(&py_bin);
    cmd.args(["-c", &script, &db_path.display().to_string()]);
    let out = run_command_with_timeout(cmd, std::time::Duration::from_secs(10))
        .map_err(|e| format!("configure_sqlite_wal_connection failed ({py_bin}): {e}"))?;
    if !out.status.success() {
        return Err(format!(
            "configure_sqlite_wal_connection exited {}: {}",
            out.status,
            String::from_utf8_lossy(&out.stderr).trim()
        ));
    }
    let stdout = String::from_utf8_lossy(&out.stdout);
    let line = stdout
        .lines()
        .rev()
        .find(|l| l.trim().starts_with('{'))
        .ok_or_else(|| format!("missing JSON response from sqlite WAL probe: {stdout}"))?;
    let val: serde_json::Value =
        serde_json::from_str(line).map_err(|e| format!("invalid sqlite WAL probe JSON: {e}"))?;
    let jm = val
        .get("journal_mode")
        .and_then(|v| v.as_str())
        .unwrap_or_default()
        .to_string();
    let sync = val
        .get("synchronous")
        .and_then(|v| v.as_i64())
        .unwrap_or(-1);
    let ckpt = val
        .get("wal_autocheckpoint")
        .and_then(|v| v.as_i64())
        .unwrap_or(-1);
    Ok((jm, sync, ckpt))
}

/// Central `SHADOW_CHECKPOINT_ROOT` resolver (`SHADOW_CHECKPOINT_ROOT` ->
/// `/srv/shadow/ref/checkpoint_full` -> `/mnt/disks/shadow-data/checkpoint_full` -> `<SHADOW_DATA_ROOT>/checkpoint_full`).
pub fn resolve_shadow_checkpoint_root() -> PathBuf {
    if let Some(p) = env_nonempty_path("SHADOW_CHECKPOINT_ROOT") {
        return p;
    }
    for cand in [
        "/srv/shadow/ref/checkpoint_full",
        "/mnt/disks/shadow-data/checkpoint_full",
    ] {
        let p = PathBuf::from(cand);
        if p.exists() {
            return p;
        }
    }
    resolve_shadow_data_root().join("checkpoint_full")
}

impl StorageRouterConfig {
    /// Builds configuration honoring explicit `SHADOW_*` isolation environment variables
    /// (`SHADOW_DATA_ROOT`, `SHADOW_IPC_ROOT`, `SHADOW_DATA_DIR`, `SHADOW_SOPHIA_DB_PATH`,
    /// `SHADOW_KUZU_DB_PATH`, `SHADOW_COGNEE_FEEDBACK_PATH`, `SHADOW_DELTA_LOG_PATH`,
    /// `SHADOW_LATEST_BOUNTIES_PATH`, `SHADOW_IPC_DIR`, `SHADOW_TELEMETRY_DIR`, `SHADOW_ISOLATED`,
    /// `SHADOW_DISABLE_NEO4J`).
    pub fn from_env() -> Self {
        let data_dir_override =
            env_nonempty_path("SHADOW_DATA_ROOT").or_else(|| env_nonempty_path("SHADOW_DATA_DIR"));
        let sophia_override = env_nonempty_path("SHADOW_SOPHIA_DB_PATH");
        let kuzu_override = env_nonempty_path("SHADOW_KUZU_DB_PATH");
        let cognee_override = env_nonempty_path("SHADOW_COGNEE_FEEDBACK_PATH");
        let graphnosis_override = env_nonempty_path("SHADOW_GRAPHNOSIS_GAI_PATH");
        let delta_override = env_nonempty_path("SHADOW_DELTA_LOG_PATH");
        let bounties_override = env_nonempty_path("SHADOW_LATEST_BOUNTIES_PATH");
        let ipc_override =
            env_nonempty_path("SHADOW_IPC_ROOT").or_else(|| env_nonempty_path("SHADOW_IPC_DIR"));
        let telemetry_override = env_nonempty_path("SHADOW_TELEMETRY_DIR");
        let isolated_mode = env_is_truthy("SHADOW_ISOLATED");
        let disable_neo4j = isolated_mode || env_is_truthy("SHADOW_DISABLE_NEO4J");

        let default_base = resolve_shadow_data_root();
        let non_canonical_data_override = data_dir_override
            .as_ref()
            .map(|p| !is_canonical_prod_data_root(p))
            .unwrap_or(false);
        let explicit_sophia_override =
            isolated_mode || non_canonical_data_override || sophia_override.is_some();
        let base = data_dir_override
            .map(|p| {
                if p.join("data").join("memory").exists() {
                    p.join("data")
                } else {
                    p
                }
            })
            .unwrap_or(default_base);

        let neo4j_bolt_url = if disable_neo4j {
            "bolt://127.0.0.1:1".to_string()
        } else {
            std::env::var("NEO4J_URI")
                .unwrap_or_else(|_| shadow_graph_store::MASTER_VM_NEO4J_BOLT.to_string())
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
            bq_dataset: shadow_graph_store::ACTIVE_BIGQUERY_DATASET.to_string(),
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

/// A fully parameterized Cypher statement with strict parameter binding to prevent injection.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ParameterizedCypherStatement {
    pub query: String,
    pub parameters: std::collections::HashMap<String, serde_json::Value>,
}

pub struct StorageRouter {
    pub config: StorageRouterConfig,
}

impl Default for StorageRouter {
    fn default() -> Self {
        Self::new(StorageRouterConfig::default())
    }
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
        resolve_shadow_ipc_root()
    }

    /// Canonical SQLite WAL bus path (`/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` or `<effective_ipc_dir>/shadow_ipc_bus.sqlite3`).
    pub fn effective_ipc_bus_db_path(&self) -> PathBuf {
        self.effective_ipc_dir().join("shadow_ipc_bus.sqlite3")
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
        let is_default_base = is_canonical_prod_data_root(&self.config.base_data_dir);
        if !is_default_base && !s.ends_with("asi_arch_memory.db") {
            return false;
        }
        s.ends_with("data/memory/asi_arch_memory.db")
            || s.ends_with("data\\memory\\asi_arch_memory.db")
            || (is_default_base && s.contains("/srv/shadow/"))
            || (is_default_base && s.contains("/opt/shadow/"))
            || (is_default_base && s.contains("/mnt/shadow-stage/"))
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
        let env_sophia = resolve_shadow_data_root().join("memory").join("asi_arch_memory.db");
        if env_sophia.exists() && !db_paths.iter().any(|x| x == &env_sophia) {
            db_paths.push(env_sophia);
        }
        for cand in [
            "data/memory/asi_arch_memory.db",
            "/srv/shadow/data/memory/asi_arch_memory.db",
            "/opt/shadow/current/data/memory/asi_arch_memory.db",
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

    /// Maps `KnowledgeStoreClass` to the canonical `shadow_graph_store::KnowledgeStoreKind` enum.
    pub fn resolve_store_kind(store: KnowledgeStoreClass) -> shadow_graph_store::KnowledgeStoreKind {
        store.to_store_kind()
    }

    /// Returns the canonical `/dev/shm` hot-path Kùzu directory from `shadow_graph_store`.
    pub fn canonical_shm_kuzu_path() -> &'static str {
        shadow_graph_store::MASTER_VM_KUZU_SHM_PATH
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
        let env_py = std::env::var("SHADOW_PYTHON_BIN")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty() && Path::new(s).exists());
        let data_root = resolve_shadow_data_root();
        let root_venv_lin = data_root.parent().map(|p| p.join(".venv/bin/python3"));
        let python_candidates = [
            "/srv/shadow/venvs/shadow/bin/python3",
            "/srv/shadow/venvs/shadow-py312/bin/python",
            "/srv/shadow/venvs/shadow-py312/bin/python3",
            "/opt/shadow/current/.venv/bin/python3",
            "/mnt/disks/shadow-data/Shadow1/.venv/bin/python3",
            "/home/or/shadow1/.venv/bin/python",
            "../.venv/bin/python3",
            ".venv/bin/python3",
            "../.venv/Scripts/python.exe",
            ".venv/Scripts/python.exe",
            "python3",
        ];
        let py_bin = env_py
            .or_else(|| root_venv_lin.filter(|p| p.exists()).map(|p| p.display().to_string()))
            .or_else(|| {
                python_candidates
                    .iter()
                    .find(|p| Path::new(p).exists())
                    .map(|p| (*p).to_string())
            })
            .unwrap_or_else(|| "python3".to_string());

        let root_kuzu_script = data_root
            .parent()
            .map(|p| p.join("edge_memory/kuzu_cpg_engine.py"));
        let script_candidates = [
            PathBuf::from("/opt/shadow/current/edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("/mnt/disks/shadow-data/Shadow1/edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("/home/or/shadow1/edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("../edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("edge_memory/kuzu_cpg_engine.py"),
        ];
        let script_path = root_kuzu_script
            .filter(|p| p.exists())
            .or_else(|| script_candidates.into_iter().find(|p| p.exists()))
            .unwrap_or_else(|| PathBuf::from("edge_memory/kuzu_cpg_engine.py"));

        (py_bin, script_path)
    }

    /// Resolves an optional ArcadeDB HTTP endpoint (`SHADOW_ARCADEDB_URL` or local `:2480` when
    /// `SHADOW_GRAPH_BACKEND=arcadedb` or Neo4j `:7474` is absent on Azure VM).
    pub fn resolve_arcadedb_http_url(&self) -> Option<String> {
        if let Ok(url) = std::env::var("SHADOW_ARCADEDB_URL") {
            let trimmed = url.trim().trim_end_matches('/').to_string();
            if !trimmed.is_empty() {
                return Some(trimmed);
            }
        }
        let backend_is_arcade = std::env::var("SHADOW_GRAPH_BACKEND")
            .ok()
            .is_some_and(|v| v.trim().eq_ignore_ascii_case("arcadedb"));
        if backend_is_arcade {
            return Some("http://127.0.0.1:2480".to_string());
        }
        None
    }

    fn is_arcadedb_loopback_url(url: &str) -> bool {
        let lower = url.trim().to_ascii_lowercase();
        let after_scheme = lower
            .strip_prefix("http://")
            .or_else(|| lower.strip_prefix("https://"))
            .unwrap_or(&lower);
        let host_port = after_scheme.split('/').next().unwrap_or("");
        let host = if let Some(rest) = host_port.strip_prefix('[') {
            rest.split(']').next().unwrap_or("")
        } else {
            host_port.split(':').next().unwrap_or("")
        };
        matches!(host, "127.0.0.1" | "localhost" | "::1")
    }

    fn parse_arcadedb_min_version_ok(version_str: &str) -> bool {
        let mut nums = version_str
            .split(|c: char| !c.is_ascii_digit())
            .filter(|s| !s.is_empty())
            .filter_map(|s| s.parse::<u32>().ok());
        match (nums.next(), nums.next(), nums.next()) {
            (Some(maj), Some(min), Some(pat)) => (maj, min, pat) >= (26, 10, 1),
            _ => false,
        }
    }

    /// Probes whether a CVE-hardened (>= 26.10.1), loopback-only ArcadeDB HTTP server is reachable.
    pub async fn has_live_arcadedb(&self) -> bool {
        let role = std::env::var("SHADOW_NODE_ROLE").unwrap_or_default();
        if role.trim().eq_ignore_ascii_case("jetson") {
            return false;
        }
        if std::env::var("SHADOW_ARCADEDB_FORBID_WITH_NEO4J")
            .map(|v| v.trim() == "1")
            .unwrap_or(false)
        {
            return false;
        }
        let ver_ok = std::env::var("SHADOW_ARCADEDB_VERSION")
            .map(|v| Self::parse_arcadedb_min_version_ok(&v))
            .unwrap_or(false);
        if !ver_ok {
            return false;
        }
        let candidate = self
            .resolve_arcadedb_http_url()
            .unwrap_or_else(|| "http://127.0.0.1:2480".to_string());
        if !Self::is_arcadedb_loopback_url(&candidate) {
            return false;
        }
        Self::probe_tcp_endpoint_async(&candidate, 100).await
    }

    /// Executes an OpenCypher statement against ArcadeDB HTTP (`/api/v1/command/<db>`) and
    /// adapts the JSON response into the Neo4j transactional response shape (`results[0].data[].row`).
    async fn query_arcadedb_opencypher(
        &self,
        arcade_url: &str,
        statement: &str,
        parameters: serde_json::Value,
    ) -> Result<serde_json::Value, String> {
        if !Self::is_arcadedb_loopback_url(arcade_url) {
            return Err("BLOCKED_ARCADEDB_NON_LOOPBACK".to_string());
        }
        if std::env::var("SHADOW_NODE_ROLE")
            .map(|v| v.trim().eq_ignore_ascii_case("jetson"))
            .unwrap_or(false)
        {
            return Err("BLOCKED_ARCADEDB_JETSON_RAM_GUARD".to_string());
        }
        let ver_ok = std::env::var("SHADOW_ARCADEDB_VERSION")
            .map(|v| Self::parse_arcadedb_min_version_ok(&v))
            .unwrap_or(false);
        if !ver_ok {
            return Err("BLOCKED_ARCADEDB_CVE_VERSION".to_string());
        }
        let db_name = std::env::var("SHADOW_ARCADEDB_DB")
            .ok()
            .map(|v| v.trim().to_string())
            .filter(|v| !v.is_empty())
            .unwrap_or_else(|| "shadow_l3_graph".to_string());
        let user = std::env::var("SHADOW_ARCADEDB_USER")
            .ok()
            .map(|v| v.trim().to_string())
            .filter(|v| !v.is_empty())
            .unwrap_or_else(|| "root".to_string());
        let pass = std::env::var("SHADOW_ARCADEDB_PASSWORD")
            .ok()
            .filter(|v| !v.is_empty())
            .unwrap_or_else(|| self.config.neo4j_password.clone());
        let endpoint = format!("{}/api/v1/command/{}", arcade_url.trim_end_matches('/'), db_name);
        let payload = serde_json::json!({
            "language": "opencypher",
            "command": statement,
            "params": parameters,
        });
        let http_client = reqwest::Client::new();
        let resp = http_client
            .post(&endpoint)
            .basic_auth(user, Some(pass))
            .header("Content-Type", "application/json")
            .header("Accept", "application/json")
            .json(&payload)
            .timeout(std::time::Duration::from_secs(15))
            .send()
            .await
            .map_err(|e| format!("ArcadeDB HTTP request failed: {}", e))?;
        if !resp.status().is_success() {
            return Err(format!("ArcadeDB HTTP status {}", resp.status()));
        }
        let body: serde_json::Value = resp
            .json()
            .await
            .map_err(|e| format!("Invalid ArcadeDB JSON response: {}", e))?;
        let mut data_rows = Vec::new();
        if let Some(arr) = body.get("result").and_then(|v| v.as_array()) {
            for item in arr {
                if let Some(obj) = item.as_object() {
                    let row: Vec<serde_json::Value> = obj.values().cloned().collect();
                    data_rows.push(serde_json::json!({ "row": row }));
                }
            }
        }
        Ok(serde_json::json!({
            "results": [{ "data": data_rows }],
            "errors": []
        }))
    }

    /// Returns true when L3 graph sync (Neo4j / ArcadeDB) is disabled by mode or `SHADOW_GRAPH_BACKEND`.
    pub fn is_l3_graph_disabled(&self) -> bool {
        self.config.isolated_mode
            || matches!(
                self.config.active_mode,
                DataPlaneMode::KuzuEmbedded | DataPlaneMode::LocalKuzuOffline
            )
            || resolve_graph_backend_mode() == GraphBackendMode::Disabled
    }

    /// Returns the human-readable L3 graph endpoint URL selected by `SHADOW_GRAPH_BACKEND` and env config.
    pub fn active_l3_endpoint_label(&self) -> String {
        match resolve_graph_backend_mode() {
            GraphBackendMode::ArcadeDb => self
                .resolve_arcadedb_http_url()
                .unwrap_or_else(|| "http://127.0.0.1:2480".to_string()),
            GraphBackendMode::Disabled => "disabled".to_string(),
            GraphBackendMode::Neo4j => self.config.neo4j_http_url.clone(),
            GraphBackendMode::Auto => {
                if let Some(arcade) = self.resolve_arcadedb_http_url() {
                    if self.config.neo4j_http_url == "http://127.0.0.1:1" {
                        return arcade;
                    }
                }
                self.config.neo4j_http_url.clone()
            }
        }
    }

    /// Probes the configured L3 graph backend (`Neo4j` or `ArcadeDB`) without touching `:7474` when
    /// `SHADOW_GRAPH_BACKEND=arcadedb` or disabled. Returns `(reachable, endpoint_label)`.
    pub async fn resolve_reachable_l3_target(&self) -> (bool, String) {
        if self.is_l3_graph_disabled() {
            return (false, "disabled".to_string());
        }
        match resolve_graph_backend_mode() {
            GraphBackendMode::Disabled => (false, "disabled".to_string()),
            GraphBackendMode::ArcadeDb => {
                let arcade = self
                    .resolve_arcadedb_http_url()
                    .unwrap_or_else(|| "http://127.0.0.1:2480".to_string());
                (Self::probe_tcp_endpoint_async(&arcade, 100).await, arcade)
            }
            GraphBackendMode::Neo4j => (
                Self::probe_tcp_endpoint_async(&self.config.neo4j_http_url, 100).await,
                self.config.neo4j_http_url.clone(),
            ),
            GraphBackendMode::Auto => {
                if Self::probe_tcp_endpoint_async(&self.config.neo4j_http_url, 100).await {
                    return (true, self.config.neo4j_http_url.clone());
                }
                let arcade = self
                    .resolve_arcadedb_http_url()
                    .unwrap_or_else(|| "http://127.0.0.1:2480".to_string());
                if Self::probe_tcp_endpoint_async(&arcade, 100).await {
                    return (true, arcade);
                }
                (false, format!("{} / {}", self.config.neo4j_http_url, arcade))
            }
        }
    }

    /// Executes a real Cypher query against the Neo4j HTTP Transactional Endpoint (`:7474/db/neo4j/tx/commit`),
    /// routing automatically to ArcadeDB OpenCypher (`:2480`) when configured or when Neo4j is absent on Azure.
    pub async fn query_neo4j_cypher(
        &self,
        statement: &str,
        parameters: serde_json::Value,
    ) -> Result<serde_json::Value, String> {
        match resolve_graph_backend_mode() {
            GraphBackendMode::Disabled => {
                return Err("L3 graph backend disabled via SHADOW_GRAPH_BACKEND".to_string());
            }
            GraphBackendMode::ArcadeDb => {
                let arcade_url = self
                    .resolve_arcadedb_http_url()
                    .unwrap_or_else(|| "http://127.0.0.1:2480".to_string());
                return self
                    .query_arcadedb_opencypher(&arcade_url, statement, parameters)
                    .await;
            }
            GraphBackendMode::Neo4j => {
                if !Self::probe_tcp_endpoint_async(&self.config.neo4j_http_url, 100).await {
                    return Err(format!(
                        "Neo4j TCP endpoint unreachable: {}",
                        self.config.neo4j_http_url
                    ));
                }
            }
            GraphBackendMode::Auto => {
                let explicit_arcade = self.resolve_arcadedb_http_url();
                let neo4j_reachable =
                    Self::probe_tcp_endpoint_async(&self.config.neo4j_http_url, 100).await;
                if let Some(arcade_url) = explicit_arcade {
                    if !neo4j_reachable {
                        return self
                            .query_arcadedb_opencypher(&arcade_url, statement, parameters)
                            .await;
                    }
                } else if !neo4j_reachable
                    && Self::probe_tcp_endpoint_async("http://127.0.0.1:2480", 100).await
                {
                    return self
                        .query_arcadedb_opencypher("http://127.0.0.1:2480", statement, parameters)
                        .await;
                }
                if !neo4j_reachable {
                    return Err(format!(
                        "Neo4j TCP endpoint unreachable: {}",
                        self.config.neo4j_http_url
                    ));
                }
            }
        }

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
            .timeout(std::time::Duration::from_secs(15))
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

    /// Resolves the active Kùzu L2 database path in strict priority order:
    /// `SHADOW_KUZU_L2_DB_PATH` -> `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db`
    /// -> `data/memory/kuzu_l2_db` (`base_data_dir/memory/kuzu_l2_db`) -> fallback `kuzu_db_path` (`data/memory/kuzu_db`).
    pub fn resolve_kuzu_l2_db_path(&self) -> PathBuf {
        if let Some(env_l2) = env_nonempty_path("SHADOW_KUZU_L2_DB_PATH") {
            if env_l2.exists() || self.config.isolated_mode {
                return env_l2;
            }
        }
        if !self.config.isolated_mode {
            for cand in [
                resolve_shadow_data_root().join("movy_engine/kuzu_l2_db"),
                PathBuf::from("/srv/shadow/data/movy_engine/kuzu_l2_db"),
                PathBuf::from("/mnt/disks/shadow-data/movy_engine/kuzu_l2_db"),
            ] {
                if cand.exists() {
                    return cand;
                }
            }
        }
        let base_l2 = self.config.base_data_dir.join("memory").join("kuzu_l2_db");
        if base_l2.exists() {
            return base_l2;
        }
        if !self.config.isolated_mode {
            let rel_l2 = PathBuf::from("data/memory/kuzu_l2_db");
            if rel_l2.exists() {
                return rel_l2;
            }
        }
        self.config.kuzu_db_path.clone()
    }

    fn kuzu_query_timeout() -> Duration {
        let secs = std::env::var("SHADOW_KUZU_QUERY_TIMEOUT_SECS")
            .ok()
            .and_then(|v| v.trim().parse::<u64>().ok())
            .unwrap_or(15)
            .clamp(1, 60);
        Duration::from_secs(secs)
    }

    /// Executes a real Cypher query against the embedded KùzuDB (`data/memory/kuzu_db`) with bounded timeout.
    pub fn query_kuzu_cypher(&self, cypher: &str) -> Result<serde_json::Value, String> {
        let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg(&script_path)
            .arg("--db-path")
            .arg(&self.config.kuzu_db_path)
            .arg("--query")
            .arg(cypher);
        let out = run_command_with_timeout(cmd, Self::kuzu_query_timeout())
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
    engine = KuzuCpgEngine(db_path=r"{}", reset_existing=False, read_only=True)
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

    fn resolve_default_cpg_db_path(&self) -> PathBuf {
        if let Some(parent) = self.config.kuzu_db_path.parent() {
            let lbug = parent.join("ladybug_cpg_v27.lbug");
            if lbug.exists() {
                return lbug;
            }
            let c = parent.join("kuzu_cpg.db");
            if c.exists() {
                return c;
            }
        }
        let lbug_default = PathBuf::from("data/memory/ladybug_cpg_v27.lbug");
        if lbug_default.exists() {
            return lbug_default;
        }
        // Never fall back to the L2 `kuzu_db`: CPG tables must not be created in a foreign store.
        // A missing CPG store yields a non-existent path so callers fail closed.
        PathBuf::from("data/memory/kuzu_cpg.db")
    }

    fn resolve_cpg_db_path_impl(&self, require_existing_ladybug: bool) -> PathBuf {
        for key in [
            "SHADOW_LADYBUG_CPG_DB_PATH",
            "SHADOW_LADYBUG_DB_PATH",
            "SHADOW_LBUG_CPG_DB_PATH",
        ] {
            if let Ok(p) = std::env::var(key) {
                let trimmed = p.trim();
                if trimmed.is_empty() {
                    continue;
                }
                let pb = PathBuf::from(trimmed);
                if !require_existing_ladybug || pb.exists() {
                    return pb;
                }
            }
        }
        if let Ok(p) = std::env::var("SHADOW_KUZU_CPG_DB_PATH") {
            let trimmed = p.trim();
            if !trimmed.is_empty() {
                let pb = PathBuf::from(trimmed);
                if pb.exists() {
                    return pb;
                }
            }
        }
        self.resolve_default_cpg_db_path()
    }

    /// Writer resolution: an explicit Ladybug path may be created on first write.
    pub fn resolve_kuzu_cpg_db_path(&self) -> PathBuf {
        self.resolve_cpg_db_path_impl(false)
    }

    /// Reader resolution: only existing Ladybug candidates are selected.
    pub fn resolve_kuzu_cpg_db_path_for_read(&self) -> PathBuf {
        self.resolve_cpg_db_path_impl(true)
    }

    /// Writes a bridge payload to a temp file; Windows caps argv at ~32 KiB, which large ASTs exceed.
    fn write_cpg_bridge_payload(payload: &serde_json::Value) -> Result<PathBuf, String> {
        static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        let seq = SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let path = std::env::temp_dir().join(format!(
            "shadow_cpg_payload_{}_{}.json",
            std::process::id(),
            seq
        ));
        std::fs::write(&path, payload.to_string())
            .map_err(|e| format!("Failed to write CPG bridge payload {}: {}", path.display(), e))?;
        Ok(path)
    }

    /// Zero-JSON Ladybug bridge payload: scalar parameters are length-prefixed and typed.
    fn write_ladybug_cpg_bridge_payload(
        repo_root: &str,
        cpg_db: &Path,
        statements: &[ParameterizedCypherStatement],
    ) -> Result<PathBuf, String> {
        fn push_u32(out: &mut Vec<u8>, value: usize) -> Result<(), String> {
            let value = u32::try_from(value).map_err(|_| "Ladybug bridge payload exceeds u32".to_string())?;
            out.extend_from_slice(&value.to_le_bytes());
            Ok(())
        }
        fn push_string(out: &mut Vec<u8>, value: &str) -> Result<(), String> {
            push_u32(out, value.len())?;
            out.extend_from_slice(value.as_bytes());
            Ok(())
        }
        fn push_value(out: &mut Vec<u8>, value: &serde_json::Value) -> Result<(), String> {
            if value.is_null() {
                out.push(0);
            } else if let Some(value) = value.as_bool() {
                out.extend_from_slice(&[1, u8::from(value)]);
            } else if let Some(value) = value.as_i64() {
                out.push(2);
                out.extend_from_slice(&value.to_le_bytes());
            } else if let Some(value) = value.as_u64() {
                out.push(3);
                out.extend_from_slice(&value.to_le_bytes());
            } else if let Some(value) = value.as_f64() {
                out.push(4);
                out.extend_from_slice(&value.to_le_bytes());
            } else if let Some(value) = value.as_str() {
                out.push(5);
                push_string(out, value)?;
            } else {
                return Err("Ladybug binary bridge accepts scalar parameters only".to_string());
            }
            Ok(())
        }

        let mut bytes = b"LBUGCPG1".to_vec();
        push_string(&mut bytes, repo_root)?;
        push_string(&mut bytes, &cpg_db.display().to_string())?;
        let ddl: Vec<&str> = Self::LBUG_CPG_NODE_COMPATIBILITY_DDL
            .iter()
            .chain(Self::CPG_AST_SCHEMA_DDL.iter())
            .copied()
            .collect();
        push_u32(&mut bytes, ddl.len())?;
        for statement in ddl {
            push_string(&mut bytes, statement)?;
        }
        push_u32(&mut bytes, statements.len())?;
        for statement in statements {
            push_string(&mut bytes, &statement.query)?;
            push_u32(&mut bytes, statement.parameters.len())?;
            for (key, value) in &statement.parameters {
                push_string(&mut bytes, key)?;
                push_value(&mut bytes, value)?;
            }
        }
        static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        let seq = SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let path = std::env::temp_dir().join(format!(
            "shadow_ladybug_cpg_payload_{}_{}.lbugbin",
            std::process::id(),
            seq
        ));
        std::fs::write(&path, bytes)
            .map_err(|e| format!("Failed to write Ladybug binary bridge payload {}: {}", path.display(), e))?;
        Ok(path)
    }

    /// Pure function producing parameterized Cypher MERGE statements to persist
    /// parsed tree-sitter AST nodes into Kùzu `CpgNode`, `AstNode`, and `AST_CHILD` tables.
    /// Strictly uses MERGE/append semantics with zero string interpolation into Cypher.
    pub fn build_cpg_ast_merge_statements(
        package_name: &str,
        module_name: &str,
        nodes: &[crate::vm_execution_bridge::TreeSitterAstNode],
    ) -> Vec<ParameterizedCypherStatement> {
        let mut statements = Vec::new();
        if nodes.is_empty() {
            return statements;
        }

        // Map node ID to enclosing function name by walking parent chain
        let mut enclosing_fn_map: std::collections::HashMap<usize, String> = std::collections::HashMap::new();
        for node in nodes {
            let mut curr_parent = node.parent_id;
            let mut found_fn = String::new();
            while let Some(pid) = curr_parent {
                if let Some(pnode) = nodes.iter().find(|n| n.id == pid) {
                    if pnode.kind == "function_definition" || pnode.kind == "function" {
                        if let Some(ref fname) = pnode.name {
                            found_fn = fname.clone();
                            break;
                        }
                    }
                    curr_parent = pnode.parent_id;
                } else {
                    break;
                }
            }
            if !found_fn.is_empty() {
                enclosing_fn_map.insert(node.id, found_fn);
            }
        }

        // 1. Generate CpgNode MERGE statements for significant definitions (module, function, struct)
        for node in nodes {
            let is_significant = node.kind == "module_definition"
                || node.kind == "module"
                || node.kind == "function_definition"
                || node.kind == "function"
                || node.kind == "struct_definition"
                || node.kind == "struct";

            if is_significant {
                let (cpg_node_id, fn_name, is_entry) = match node.kind.as_str() {
                    "function_definition" | "function" => {
                        let fname = node.name.as_deref().unwrap_or("anonymous_fn");
                        let entry = node.text.as_deref().map(|t| t.contains("entry")).unwrap_or(false);
                        (format!("{}::{}::{}", package_name, module_name, fname), fname.to_string(), entry)
                    }
                    "struct_definition" | "struct" => {
                        let sname = node.name.as_deref().unwrap_or("anonymous_struct");
                        (format!("{}::{}::{}", package_name, module_name, sname), String::new(), false)
                    }
                    _ => (format!("{}::{}", package_name, module_name), String::new(), false),
                };

                let mut params = std::collections::HashMap::new();
                params.insert("nid".to_string(), serde_json::json!(cpg_node_id));
                params.insert("proto".to_string(), serde_json::json!(package_name));
                params.insert("mod".to_string(), serde_json::json!(module_name));
                params.insert("fn".to_string(), serde_json::json!(fn_name));
                params.insert("ntype".to_string(), serde_json::json!(node.kind));
                params.insert("entry".to_string(), serde_json::json!(is_entry));

                statements.push(ParameterizedCypherStatement {
                    query: "MERGE (c:CpgNode {node_id: $nid}) SET c.protocol_name = $proto, c.module_id = $mod, c.function_name = $fn, c.node_type = $ntype, c.is_entry = $entry".to_string(),
                    parameters: params,
                });
            }
        }

        // 2. Generate AstNode MERGE statement for every parsed node
        for node in nodes {
            let ast_node_id = format!("{}::{}::ast_{}", package_name, module_name, node.id);
            let fn_name = enclosing_fn_map.get(&node.id).cloned().unwrap_or_default();
            let cpg_node_id = if !fn_name.is_empty() {
                format!("{}::{}::{}", package_name, module_name, fn_name)
            } else {
                format!("{}::{}", package_name, module_name)
            };

            let code_snippet = node
                .name
                .as_deref()
                .or(node.text.as_deref())
                .unwrap_or("");

            let mut params = std::collections::HashMap::new();
            params.insert("nid".to_string(), serde_json::json!(ast_node_id));
            params.insert("cpg".to_string(), serde_json::json!(cpg_node_id));
            params.insert("mod".to_string(), serde_json::json!(module_name));
            params.insert("fn".to_string(), serde_json::json!(fn_name));
            params.insert("kind".to_string(), serde_json::json!(node.kind));
            params.insert("code".to_string(), serde_json::json!(code_snippet));
            params.insert("line".to_string(), serde_json::json!(node.start_line as i64));

            statements.push(ParameterizedCypherStatement {
                query: "MERGE (a:AstNode {node_id: $nid}) SET a.cpg_node_id = $cpg, a.module_id = $mod, a.function_name = $fn, a.ast_kind = $kind, a.code_text = $code, a.line_number = $line".to_string(),
                parameters: params,
            });
        }

        // 3. Generate AST_CHILD relationship statements for edges from parent to child
        for node in nodes {
            if let Some(pid) = node.parent_id {
                let parent_ast_id = format!("{}::{}::ast_{}", package_name, module_name, pid);
                let child_ast_id = format!("{}::{}::ast_{}", package_name, module_name, node.id);
                let role = node.field_name.as_deref().unwrap_or("child");

                let mut params = std::collections::HashMap::new();
                params.insert("src".to_string(), serde_json::json!(parent_ast_id));
                params.insert("dst".to_string(), serde_json::json!(child_ast_id));
                params.insert("role".to_string(), serde_json::json!(role));
                params.insert("idx".to_string(), serde_json::json!(node.id as i64));

                statements.push(ParameterizedCypherStatement {
                    query: "MATCH (p:AstNode {node_id: $src}), (c:AstNode {node_id: $dst}) MERGE (p)-[r:AST_CHILD {child_role: $role, child_index: $idx}]->(c)".to_string(),
                    parameters: params,
                });
            }
        }

        statements
    }

    /// Additive DDL mirroring `KuzuCpgEngine.init_schema` (`edge_memory/kuzu_cpg_engine.py`), because
    /// older `kuzu_cpg.db` stores predate the `AstNode`/`AST_CHILD` tables. Never drops or resets.
    pub const CPG_AST_SCHEMA_DDL: [&'static str; 2] = [
        "CREATE NODE TABLE IF NOT EXISTS AstNode (node_id STRING, cpg_node_id STRING, module_id STRING, function_name STRING, ast_kind STRING, code_text STRING, line_number INT64, PRIMARY KEY (node_id))",
        "CREATE REL TABLE IF NOT EXISTS AST_CHILD (FROM AstNode TO AstNode, child_role STRING, child_index INT64)",
    ];

    /// Ladybug keeps `cpg_id` as primary key and exposes the legacy CPG reader fields additively.
    /// `IF NOT EXISTS` makes this a no-op once `LadybugGraphEngine.ensure_v27_schema` owns them.
    const LBUG_CPG_NODE_COMPATIBILITY_DDL: [&'static str; 4] = [
        "ALTER TABLE CpgNode ADD IF NOT EXISTS node_id STRING",
        "ALTER TABLE CpgNode ADD IF NOT EXISTS protocol_name STRING",
        "ALTER TABLE CpgNode ADD IF NOT EXISTS node_type STRING",
        "ALTER TABLE CpgNode ADD IF NOT EXISTS is_entry BOOL",
    ];

    fn normalize_cpg_path(path: &Path) -> PathBuf {
        if let Ok(canonical) = std::fs::canonicalize(path) {
            return canonical;
        }
        let absolute = if path.is_absolute() {
            path.to_path_buf()
        } else {
            std::env::current_dir()
                .unwrap_or_else(|_| PathBuf::from("."))
                .join(path)
        };
        let mut normalized = PathBuf::new();
        for component in absolute.components() {
            match component {
                std::path::Component::CurDir => {}
                std::path::Component::ParentDir => {
                    normalized.pop();
                }
                other => normalized.push(other.as_os_str()),
            }
        }
        normalized
    }

    pub fn is_ladybug_cpg_db_path(path: &Path) -> bool {
        let normalized_path = Self::normalize_cpg_path(path);
        if [
            "SHADOW_LADYBUG_CPG_DB_PATH",
            "SHADOW_LADYBUG_DB_PATH",
            "SHADOW_LBUG_CPG_DB_PATH",
        ]
        .iter()
        .any(|key| {
            std::env::var(key)
                .ok()
                .is_some_and(|value| Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == normalized_path)
        }) {
            return true;
        }
        if std::env::var("SHADOW_KUZU_CPG_DB_PATH")
            .ok()
            .is_some_and(|value| Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == normalized_path)
        {
            return false;
        }
        path.file_name()
            .and_then(|name| name.to_str())
            .is_some_and(|name| name.eq_ignore_ascii_case("ladybug_cpg_v27.lbug"))
            || path
                .extension()
                .and_then(|extension| extension.to_str())
                .is_some_and(|extension| extension.eq_ignore_ascii_case("lbug"))
    }

    pub fn validate_cpg_backend_configuration(path: &Path) -> Result<(), String> {
        let normalized_path = Self::normalize_cpg_path(path);
        let ladybug_override = [
            "SHADOW_LADYBUG_CPG_DB_PATH",
            "SHADOW_LADYBUG_DB_PATH",
            "SHADOW_LBUG_CPG_DB_PATH",
        ]
        .iter()
        .any(|key| {
            std::env::var(key)
                .ok()
                .is_some_and(|value| Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == normalized_path)
        });
        let kuzu_override = std::env::var("SHADOW_KUZU_CPG_DB_PATH")
            .ok()
            .is_some_and(|value| Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == normalized_path);
        if ladybug_override && kuzu_override {
            return Err(format!(
                "ambiguous CPG backend configuration: Ladybug and Kùzu overrides resolve to the same store {}",
                path.display()
            ));
        }
        Ok(())
    }

    /// Ladybug variant of the AST writer statements. AstNode/AST_CHILD stay identical; only
    /// CpgNode uses its native `cpg_id` key while writing both identity/property contracts.
    pub fn build_ladybug_cpg_ast_merge_statements(
        package_name: &str,
        module_name: &str,
        nodes: &[crate::vm_execution_bridge::TreeSitterAstNode],
    ) -> Vec<ParameterizedCypherStatement> {
        let mut statements = Self::build_cpg_ast_merge_statements(package_name, module_name, nodes);
        for stmt in &mut statements {
            if stmt.query.starts_with("MERGE (c:CpgNode {node_id: $nid})") {
                stmt.query = "MERGE (c:CpgNode {cpg_id: $nid}) SET c.node_id = $nid, c.protocol = $proto, c.protocol_name = $proto, c.module_id = $mod, c.function_name = $fn, c.node_type = $ntype, c.is_entry = $entry".to_string();
            }
        }
        statements
    }

    /// Persists parsed AST nodes through the backend-specific embedded graph bridge.
    pub fn persist_cpg_ast_nodes(
        &self,
        package_name: &str,
        module_name: &str,
        nodes: &[crate::vm_execution_bridge::TreeSitterAstNode],
    ) -> Result<usize, String> {
        let statements = Self::build_cpg_ast_merge_statements(package_name, module_name, nodes);
        if statements.is_empty() {
            return Ok(0);
        }

        let cpg_db = self.resolve_kuzu_cpg_db_path();
        let explicit_ladybug_override = [
            "SHADOW_LADYBUG_CPG_DB_PATH",
            "SHADOW_LADYBUG_DB_PATH",
            "SHADOW_LBUG_CPG_DB_PATH",
        ]
        .iter()
        .any(|key| {
            std::env::var(key)
                .ok()
                .is_some_and(|value| Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == Self::normalize_cpg_path(&cpg_db))
        });
        if !cpg_db.exists() && !explicit_ladybug_override {
            return Err(format!(
                "Kùzu CPG database not found at {}",
                cpg_db.display()
            ));
        }
        Self::validate_cpg_backend_configuration(&cpg_db)?;

        let ladybug_backend = Self::is_ladybug_cpg_db_path(&cpg_db);
        let statements = if ladybug_backend {
            Self::build_ladybug_cpg_ast_merge_statements(package_name, module_name, nodes)
        } else {
            statements
        };

        let (py_bin, kuzu_script) = self.resolve_python_and_kuzu_script();
        let script_path = std::fs::canonicalize(&kuzu_script).unwrap_or(kuzu_script);
        let repo_root = script_path
            .parent()
            .and_then(Path::parent)
            .map(|path| path.display().to_string())
            .unwrap_or_else(|| ".".to_string());
        let ladybug_py_code = r#"
import sys, struct

def read_u32(data, pos):
    return struct.unpack_from("<I", data, pos)[0], pos + 4

def read_string(data, pos):
    size, pos = read_u32(data, pos)
    return data[pos:pos + size].decode("utf-8"), pos + size

def read_value(data, pos):
    tag = data[pos]
    pos += 1
    if tag == 0:
        return None, pos
    if tag == 1:
        return bool(data[pos]), pos + 1
    if tag == 2:
        return struct.unpack_from("<q", data, pos)[0], pos + 8
    if tag == 3:
        return struct.unpack_from("<Q", data, pos)[0], pos + 8
    if tag == 4:
        return struct.unpack_from("<d", data, pos)[0], pos + 8
    if tag == 5:
        return read_string(data, pos)
    raise ValueError("unsupported Ladybug binary parameter tag")

written = 0
expected = 0
try:
    data = open(sys.argv[1], "rb").read()
    if not data.startswith(b"LBUGCPG1"):
        raise ValueError("invalid Ladybug binary payload magic")
    pos = 8
    repo_root, pos = read_string(data, pos)
    db_path, pos = read_string(data, pos)
    ddl_count, pos = read_u32(data, pos)
    ddl = []
    for _ in range(ddl_count):
        item, pos = read_string(data, pos)
        ddl.append(item)
    statement_count, pos = read_u32(data, pos)
    statements = []
    for _ in range(statement_count):
        query, pos = read_string(data, pos)
        parameter_count, pos = read_u32(data, pos)
        parameters = {}
        for _ in range(parameter_count):
            key, pos = read_string(data, pos)
            value, pos = read_value(data, pos)
            parameters[key] = value
        statements.append((query, parameters))
    if pos != len(data):
        raise ValueError("trailing bytes in Ladybug binary payload")
    expected = len(statements)
    if repo_root and repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from pathlib import Path
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    from edge_memory.ladybug_graph_engine import LadybugGraphEngine
    with LadybugGraphEngine(db_path, read_only=False, ensure_schema=False) as eng:
        eng.ensure_v27_schema()
        for item in ddl:
            eng._exec(item)
        eng._exec("BEGIN TRANSACTION")
        try:
            for query, parameters in statements:
                eng._exec(query, parameters)
                written += 1
            eng._exec("COMMIT")
        except Exception:
            eng._exec("ROLLBACK")
            raise
    sys.stdout.buffer.write(struct.pack("<III", 1, written, expected))
except Exception as e:
    message = str(e).encode("utf-8", errors="replace")[:512]
    sys.stdout.buffer.write(struct.pack("<III", 0, written, expected) + message)
"#;
        let legacy_py_code = r#"
import sys, json
try:
    import kuzu
    payload = json.load(open(sys.argv[1], encoding="utf-8"))
    db = kuzu.Database(payload["db_path"])
    conn = kuzu.Connection(db)
    for ddl in payload["schema"]:
        conn.execute(ddl)
    written = 0
    conn.execute("BEGIN TRANSACTION")
    try:
        for stmt in payload["statements"]:
            conn.execute(stmt["query"], stmt.get("parameters") or {})
            written += 1
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    print(json.dumps({"written": written, "status": "ok"}))
except Exception as e:
    print(json.dumps({"written": 0, "status": "error", "error": str(e)}))
"#;
        let py_code = if ladybug_backend { ladybug_py_code } else { legacy_py_code };
        let expected_written = statements.len();
        let payload_path = if ladybug_backend {
            Self::write_ladybug_cpg_bridge_payload(&repo_root, &cpg_db, &statements)?
        } else {
            let payload = serde_json::json!({
                "db_path": cpg_db.display().to_string(),
                "repo_root": repo_root,
                "schema": Self::CPG_AST_SCHEMA_DDL,
                "compatibility_schema": Self::LBUG_CPG_NODE_COMPATIBILITY_DDL,
                "statements": statements,
            });
            Self::write_cpg_bridge_payload(&payload)?
        };
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg("-c").arg(py_code).arg(&payload_path);
        let run = run_command_with_timeout(cmd, Self::kuzu_query_timeout());
        let _ = std::fs::remove_file(&payload_path);
        let out = run
            .map_err(|e| format!("Failed to invoke Kùzu CPG persistence bridge ({}): {}", py_bin, e))?;

        if !out.status.success() {
            let stderr = String::from_utf8_lossy(&out.stderr);
            return Err(format!("Kùzu CPG persistence failed: {}", stderr.trim()));
        }

        if ladybug_backend {
            if out.stdout.len() < 12 {
                return Err("Ladybug binary bridge returned a truncated status".to_string());
            }
            let ok = u32::from_le_bytes(out.stdout[0..4].try_into().expect("four status bytes"));
            let written = u32::from_le_bytes(out.stdout[4..8].try_into().expect("four written bytes")) as usize;
            let reported_expected = u32::from_le_bytes(out.stdout[8..12].try_into().expect("four expected bytes")) as usize;
            if ok == 0 {
                let message = String::from_utf8_lossy(&out.stdout[12..]);
                return Err(format!("Ladybug CPG execution error: {}", message.trim()));
            }
            if written != expected_written || reported_expected != expected_written {
                return Err(format!(
                    "Ladybug CPG persistence did not commit all statements: {}/{} (reported expected {})",
                    written, expected_written, reported_expected
                ));
            }
            return Ok(written);
        }

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout.lines().rev().find(|l| l.trim().starts_with('{')).unwrap_or(stdout.trim());
        let val: serde_json::Value = serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse Kùzu CPG bridge JSON: {}", e))?;

        if val.get("status").and_then(|s| s.as_str()) == Some("error") {
            let err_msg = val.get("error").and_then(|e| e.as_str()).unwrap_or("unknown error");
            return Err(format!("Kùzu CPG execution error: {}", err_msg));
        }

        let written = val
            .get("written")
            .and_then(|w| w.as_u64())
            .and_then(|w| usize::try_from(w).ok())
            .ok_or_else(|| "Kùzu CPG persistence response is missing a valid written count".to_string())?;
        if val.get("status").and_then(|s| s.as_str()) != Some("ok") || written != expected_written {
            return Err(format!("Kùzu CPG persistence did not commit all statements: {}/{}", written, expected_written));
        }
        Ok(written)
    }

    /// Pure function building the parameterized Cypher query to count AST/CPG facts for a module.
    /// Ladybug and legacy Kùzu both read through the additive `node_id`/`protocol_name` contract.
    pub fn build_cpg_fact_count_query(
        package_name: &str,
        module_name: &str,
    ) -> ParameterizedCypherStatement {
        let mut params = std::collections::HashMap::new();
        params.insert("pkg".to_string(), serde_json::json!(package_name));
        params.insert("mod".to_string(), serde_json::json!(module_name));
        let prefix = format!("{}::{}", package_name, module_name);
        params.insert("prefix".to_string(), serde_json::json!(prefix));
        ParameterizedCypherStatement {
            query: "MATCH (a:AstNode), (c:CpgNode) WHERE a.cpg_node_id = c.node_id AND c.protocol_name = $pkg AND (a.module_id = $mod OR a.module_id = $prefix) RETURN count(a) AS fact_count".to_string(),
            parameters: params,
        }
    }

    /// Reader function that queries Kùzu CPG database for recorded AST facts for a given module.
    /// Designed for mission selection to query CPG grounding for target modules.
    pub fn cpg_fact_count_for_module(
        &self,
        package_name: &str,
        module_name: &str,
    ) -> Result<usize, String> {
        let stmt = Self::build_cpg_fact_count_query(package_name, module_name);
        let cpg_db = self.resolve_kuzu_cpg_db_path_for_read();
        if !cpg_db.exists() {
            return Err(format!("Kùzu CPG database not found at {}", cpg_db.display()));
        }
        Self::validate_cpg_backend_configuration(&cpg_db)?;
        let ladybug_backend = Self::is_ladybug_cpg_db_path(&cpg_db);
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let py_code = r#"
import sys, json
try:
    _dbmod = None
    payload = json.load(open(sys.argv[1], encoding="utf-8"))
    _candidates = ("ladybug", "real_ladybug") if payload.get("backend") == "ladybug" else ("kuzu",)
    for _cand in _candidates:
        try:
            _dbmod = __import__(_cand)
            break
        except ImportError:
            continue
    if _dbmod is None:
        raise ImportError("No graph module available for the selected CPG backend")
    db = _dbmod.Database(payload["db_path"], read_only=True)
    conn = _dbmod.Connection(db)
    res = conn.execute(payload["query"], payload.get("parameters") or {})
    cnt = 0
    if res.has_next():
        row = res.get_next()
        cnt = int(row[0])
    print(json.dumps({"fact_count": cnt}))
except Exception as e:
    print(json.dumps({"fact_count": 0, "error": str(e)}))
"#;
        let payload = serde_json::json!({
            "db_path": cpg_db.display().to_string(),
            "backend": if ladybug_backend { "ladybug" } else { "kuzu" },
            "query": stmt.query,
            "parameters": stmt.parameters,
        });

        let payload_path = Self::write_cpg_bridge_payload(&payload)?;
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg("-c").arg(py_code).arg(&payload_path);
        let run = run_command_with_timeout(cmd, Self::kuzu_query_timeout());
        let _ = std::fs::remove_file(&payload_path);
        let out = run.map_err(|e| format!("Failed to query CPG fact count ({}): {}", py_bin, e))?;

        if !out.status.success() {
            return Err(format!("Kùzu CPG fact count failed ({}): {}", out.status, String::from_utf8_lossy(&out.stderr).trim()));
        }

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout.lines().rev().find(|l| l.trim().starts_with('{')).unwrap_or(stdout.trim());
        let val: serde_json::Value = serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse CPG fact count JSON: {}", e))?;
        if let Some(err) = val.get("error").and_then(|e| e.as_str()) {
            return Err(format!("Kùzu CPG fact count error: {}", err));
        }
        val.get("fact_count")
            .and_then(|v| v.as_u64())
            .and_then(|n| usize::try_from(n).ok())
            .ok_or_else(|| "Kùzu CPG fact count response is missing a valid count".to_string())
    }

    /// Bulk reader: AST fact counts qualified by CPG source protocol and module.
    pub fn cpg_ast_fact_counts_by_module(&self) -> Result<std::collections::HashMap<String, usize>, String> {
        let cpg_db = self.resolve_kuzu_cpg_db_path_for_read();
        if !cpg_db.exists() {
            return Err(format!("Kùzu CPG database not found at {}", cpg_db.display()));
        }
        Self::validate_cpg_backend_configuration(&cpg_db)?;
        let ladybug_backend = Self::is_ladybug_cpg_db_path(&cpg_db);
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let py_code = r#"
import sys, json
try:
    _dbmod = None
    payload = json.load(open(sys.argv[1], encoding="utf-8"))
    _candidates = ("ladybug", "real_ladybug") if payload.get("backend") == "ladybug" else ("kuzu",)
    for _cand in _candidates:
        try:
            _dbmod = __import__(_cand)
            break
        except ImportError:
            continue
    if _dbmod is None:
        raise ImportError("No graph module available for the selected CPG backend")
    db = _dbmod.Database(payload["db_path"], read_only=True)
    conn = _dbmod.Connection(db)
    res = conn.execute("MATCH (a:AstNode), (c:CpgNode) WHERE a.cpg_node_id = c.node_id RETURN c.protocol_name, a.module_id, count(a)")
    out = {}
    while res.has_next():
        row = res.get_next()
        protocol = str(row[0] or "").strip()
        module = str(row[1] or "").rsplit("::", 1)[-1].strip()
        if not protocol or not module:
            raise ValueError("CPG AST source identity is missing")
        key = f"{protocol}::{module}"
        out[key] = out.get(key, 0) + int(row[2])
    print(json.dumps({"counts": out}))
except Exception as e:
    print(json.dumps({"counts": {}, "error": str(e)}))
"#;
        let payload = serde_json::json!({
            "db_path": cpg_db.display().to_string(),
            "backend": if ladybug_backend { "ladybug" } else { "kuzu" },
        });
        let payload_path = Self::write_cpg_bridge_payload(&payload)?;
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg("-c").arg(py_code).arg(&payload_path);
        let run = run_command_with_timeout(cmd, Self::kuzu_query_timeout());
        let _ = std::fs::remove_file(&payload_path);
        let out = run.map_err(|e| format!("Failed to query CPG module counts ({}): {}", py_bin, e))?;
        if !out.status.success() {
            return Err(format!("Kùzu CPG module count failed ({}): {}", out.status, String::from_utf8_lossy(&out.stderr).trim()));
        }
        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout.lines().rev().find(|l| l.trim().starts_with('{')).unwrap_or(stdout.trim());
        let val: serde_json::Value = serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse CPG module counts JSON: {}", e))?;
        if let Some(err) = val.get("error").and_then(|e| e.as_str()) {
            return Err(format!("Kùzu CPG module count error: {}", err));
        }
        Ok(Self::parse_cpg_module_counts(&val))
    }

    /// Normalizes qualified source keys for constant-time mission lookup; unqualified facts are rejected.
    pub fn parse_cpg_module_counts(val: &serde_json::Value) -> std::collections::HashMap<String, usize> {
        let mut map = std::collections::HashMap::new();
        if let Some(obj) = val.get("counts").and_then(|c| c.as_object()) {
            for (k, v) in obj {
                let Some((protocol, module)) = k.split_once("::") else {
                    eprintln!("[CPG-AST] rejected unqualified module count");
                    continue;
                };
                let protocol = crate::mission_filter::canonical_protocol_token(protocol);
                let module = module.trim().to_ascii_lowercase().replace(['-', ' '], "_");
                let n = v.as_u64().unwrap_or(0) as usize;
                if !protocol.is_empty() && !module.is_empty() && n > 0 {
                    let count = map.entry(format!("{protocol}::{module}")).or_insert(0usize);
                    *count = count.saturating_add(n);
                }
            }
        }
        map
    }

    /// TTL-cached bulk reader for the per-iteration mission selector (avoids a Kùzu subprocess per iteration).
    pub fn cpg_ast_fact_counts_cached(&self) -> std::collections::HashMap<String, usize> {
        static CACHE: std::sync::Mutex<Option<(std::time::Instant, std::collections::HashMap<String, usize>)>> =
            std::sync::Mutex::new(None);
        let ttl = Duration::from_secs(300);
        if let Ok(guard) = CACHE.lock() {
            if let Some((at, map)) = guard.as_ref() {
                if at.elapsed() < ttl {
                    return map.clone();
                }
            }
        }
        let fresh = match self.cpg_ast_fact_counts_by_module() {
            Ok(m) => m,
            Err(e) => {
                eprintln!("[CPG-AST] reader unavailable: {}", e);
                std::collections::HashMap::new()
            }
        };
        if let Ok(mut guard) = CACHE.lock() {
            *guard = Some((std::time::Instant::now(), fresh.clone()));
        }
        fresh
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
        if let Ok((_nodes, edges)) =
            movy_adapter_graph::MovyGraphParser::parse_type_graph(&raw_graph, 341_905_794)
        {
            type_edge_count += edges.len();
        } else if let Ok((_nodes, edges)) =
            movy_adapter_graph::MovyGraphParser::parse_call_graph(&raw_graph, 341_905_794)
        {
            type_edge_count += edges.len();
        } else if let Ok(repo_info) =
            movy_adapter_graph::MovyGraphParser::parse_repo_info(&raw_graph)
        {
            type_edge_count += repo_info.modules.len();
        }
        if type_edge_count == 0 {
            if let Some(edges) = graph_val
                .get("graph")
                .and_then(|g| g.get("edges"))
                .and_then(|e| e.as_array())
            {
                type_edge_count += edges.len();
            } else if let Some(edges) = graph_val.get("edges").and_then(|e| e.as_array()) {
                type_edge_count += edges.len();
            }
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

    /// Persists Movy `export-repo-info` SQLite modules, functions, call edges, structs, and oracles
    /// into Kùzu (`kuzu_db` + `kuzu_cpg.db`) via `KuzuCpgEngine` and atomic IPC staging (`F-04`).
    pub fn ingest_movy_sqlite_to_kuzu(&self, sqlite_path: &Path) -> Result<serde_json::Value, String> {
        if !sqlite_path.exists() {
            return Err(format!("SQLite file not found: {}", sqlite_path.display()));
        }
        let file_sha256 = {
            use sha2::{Digest, Sha256};
            let bytes = std::fs::read(sqlite_path)
                .map_err(|e| format!("Failed reading SQLite file '{}': {}", sqlite_path.display(), e))?;
            let mut h = Sha256::new();
            h.update(&bytes);
            format!("{:x}", h.finalize())
        };
        let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
        let kuzu_db_path = self.config.kuzu_db_path.clone();
        let kuzu_cpg_db_path = kuzu_db_path
            .parent()
            .filter(|p| !p.as_os_str().is_empty())
            .unwrap_or_else(|| Path::new("data/memory"))
            .join("kuzu_cpg.db");
        let ipc_dir = self.effective_ipc_dir();
        let _ = std::fs::create_dir_all(&ipc_dir);
        let repo_root_hint = script_path
            .parent()
            .and_then(|p| p.parent())
            .filter(|p| !p.as_os_str().is_empty())
            .unwrap_or_else(|| Path::new("."))
            .to_path_buf();

        let py_code = format_python_with_sqlite_wal(
            r#"
import json, os, sys
from pathlib import Path

sqlite_path = sys.argv[1]
sha_digest = sys.argv[2]
kuzu_db_path = sys.argv[3]
kuzu_cpg_db_path = sys.argv[4]
ipc_dir = sys.argv[5]
repo_root_hint = sys.argv[6]

for cand in (repo_root_hint, os.getcwd()):
    if cand and cand not in sys.path:
        sys.path.insert(0, cand)

try:
    conn = _shadow_sqlite_connect(sqlite_path, timeout=5)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [row[0] for row in cursor.fetchall()]

    counts = {}
    for t in tables:
        try:
            safe_t = t.replace('"', '""')
            cursor.execute(f'SELECT COUNT(*) FROM "{safe_t}";')
            counts[t] = cursor.fetchone()[0]
        except Exception as e:
            counts[t] = str(e)

    contracts = []
    functions = []
    calls = []
    structs = []
    oracles = []
    skry_edges = []

    if "contract" in tables:
        try:
            for row in cursor.execute("SELECT id, name, relative_file_path FROM contract"):
                contracts.append({"id": str(row[0]), "name": str(row[1]), "path": str(row[2] or "")})
        except Exception:
            pass

    if "function" in tables:
        try:
            for row in cursor.execute("SELECT id, name, args, relative_file_path FROM function"):
                fname = str(row[1])
                fargs = str(row[2] or "")
                fpath = str(row[3] or "")
                functions.append({
                    "function_id": fname,
                    "name": fname,
                    "args": fargs,
                    "path": fpath,
                    "vis": "public",
                    "is_entry": True,
                })
                low = f"{fname} {fargs}".lower()
                if any(tok in low for tok in ("oracle", "pyth", "supra", "switchboard", "price", "clock")):
                    oracles.append({"function_id": fname, "args": fargs, "path": fpath})
                    skry_edges.append({
                        "rel": "READS_FEED",
                        "from": f"FN-{fname}",
                        "to": f"OBJ-ORACLE-{fname.split('::')[-1].upper()}",
                        "source_revision": "movy_sqlite_ingest",
                        "package_digest": sha_digest[:16],
                    })
                if "&mut" in fargs or any(tok in low for tok in ("pool", "reserve", "vault", "market", "storage")):
                    mod_part = fname.split("::")[-2] if "::" in fname else "module"
                    skry_edges.append({
                        "rel": "WRITES_SHARED",
                        "from": f"FN-{fname}",
                        "to": f"OBJ-SHARED-{mod_part}",
                        "source_revision": "movy_sqlite_ingest",
                        "package_digest": sha_digest[:16],
                    })
        except Exception:
            pass

    if "function_call" in tables:
        try:
            q = (
                "SELECT coalesce(f1.name, CAST(fc.lhs_id AS TEXT)), "
                "coalesce(f2.name, CAST(fc.rhs_id AS TEXT)), "
                "coalesce(fc.description, 'movy_repo_info') "
                "FROM function_call fc "
                "LEFT JOIN function f1 ON fc.lhs_id = f1.id "
                "LEFT JOIN function f2 ON fc.rhs_id = f2.id"
            )
            for row in cursor.execute(q):
                calls.append({"caller": str(row[0]), "callee": str(row[1]), "call_site": str(row[2])})
        except Exception:
            try:
                for row in cursor.execute("SELECT lhs_id, rhs_id, '' FROM function_call"):
                    calls.append({"caller": str(row[0]), "callee": str(row[1]), "call_site": "movy_repo_info"})
            except Exception:
                pass

    if "move_struct" in tables and "contract" in tables:
        try:
            for row in cursor.execute(
                "SELECT s.id, c.name, s.name, s.generic_params, s.fields "
                "FROM move_struct s JOIN contract c ON s.contract_id = c.id"
            ):
                structs.append({
                    "id": str(row[0]),
                    "contract_name": str(row[1]),
                    "name": str(row[2]),
                    "fields": str(row[4] or ""),
                })
        except Exception:
            pass

    conn.close()

    ipc_root = Path(ipc_dir)
    ipc_root.mkdir(parents=True, exist_ok=True)
    staged_payload = {
        "sqlite_path": sqlite_path,
        "sqlite_sha256": sha_digest,
        "contracts": contracts,
        "functions": functions,
        "calls": calls,
        "structs": structs,
        "oracles": oracles,
        "skry_edges": skry_edges,
    }
    staging_latest = ipc_root / "movy_repo_ingest_latest.json"
    staging_tmp = ipc_root / "movy_repo_ingest_latest.json.tmp"
    staging_tmp.write_text(json.dumps(staged_payload, indent=2), encoding="utf-8")
    os.replace(str(staging_tmp), str(staging_latest))

    ing_l1 = {"error": "kuzu_unavailable"}
    cpg_res = {"error": "kuzu_unavailable", "rel_edges_written": 0, "cpg_nodes": 0}
    kuzu_write_performed = False
    try:
        from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
        with KuzuCpgEngine(db_path=kuzu_db_path, reset_existing=False, read_only=False) as eng_l1:
            if eng_l1.conn is not None:
                ing_l1 = eng_l1.ingest_movy_repo_graph(
                    contracts=contracts,
                    functions=functions,
                    calls=calls,
                    structs=structs,
                    skry_edges=skry_edges,
                )
        with KuzuCpgEngine(db_path=kuzu_cpg_db_path, reset_existing=False, read_only=False) as eng_cpg:
            if eng_cpg.conn is not None:
                cpg_res = eng_cpg.populate_ast_cfg_cpg_from_sources(
                    [],
                    movy_analysis_json=staged_payload,
                    treetrace_json=None,
                )
        if "error" not in ing_l1 and "error" not in cpg_res:
            kuzu_write_performed = True
    except Exception as kuzu_exc:
        ing_l1 = {"error": str(kuzu_exc)}
        kuzu_write_performed = False

    nodes_ingested = (
        int(ing_l1.get("contracts_ingested", 0) or 0)
        + int(ing_l1.get("functions_ingested", 0) or 0)
        + int(ing_l1.get("structs_ingested", 0) or 0)
        + int(cpg_res.get("cpg_nodes", 0) or 0)
    )
    edges_ingested = (
        int(ing_l1.get("calls_ingested", 0) or 0)
        + int(ing_l1.get("skry_edges", 0) or 0)
        + int(cpg_res.get("rel_edges_written", 0) or 0)
    )
    print(json.dumps({
        "status": "kuzu_ingested" if kuzu_write_performed else "ipc_staged_only",
        "kuzu_write_performed": kuzu_write_performed,
        "sqlite_path": sqlite_path,
        "sqlite_sha256": sha_digest,
        "kuzu_db_path": kuzu_db_path,
        "kuzu_cpg_db_path": kuzu_cpg_db_path,
        "ipc_staging_path": str(staging_latest),
        "tables_scanned": tables,
        "counts": counts,
        "nodes_ingested": nodes_ingested,
        "edges_ingested": edges_ingested,
        "oracles_extracted": len(oracles),
        "l1_ingest": ing_l1,
        "cpg_ingest": {k: v for k, v in cpg_res.items() if k != "taint_flows"},
    }))
except Exception as e:
    print(json.dumps({"status": "error", "kuzu_write_performed": False, "message": str(e)}))
"#,
        );

        let mut cmd = std::process::Command::new(&py_bin);
        cmd.args([
            "-c",
            &py_code,
            &sqlite_path.display().to_string(),
            &file_sha256,
            &kuzu_db_path.display().to_string(),
            &kuzu_cpg_db_path.display().to_string(),
            &ipc_dir.display().to_string(),
            &repo_root_hint.display().to_string(),
        ]);
        let out = run_command_with_timeout(cmd, Self::kuzu_query_timeout())
            .map_err(|e| format!("Failed/timed out ingesting SQLite into Kùzu: {}", e))?;

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());
        serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse SQLite ingest JSON: {}", e))
    }

    /// Records an episodic memory entry into Sophia III SQLite (`asi_arch_memory.db`) via Python or direct CLI bridge.
    /// Passes all parameters as structured JSON via CLI argv (zero string-interpolation code injection).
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
        let payload = serde_json::json!({
            "db_path": self.config.sophia_db_path.to_string_lossy(),
            "topology_hash": topology_hash,
            "invariant_id": invariant_id,
            "target_descriptor": target_descriptor,
            "verdict": verdict,
            "confidence": confidence,
            "notes": notes,
        });
        let payload_str = serde_json::to_string(&payload)
            .map_err(|e| format!("Failed to serialize Sophia episode payload: {}", e))?;

        const PY_SOPHIA_RECORD_SCRIPT: &str = r#"
import json, sys
sys.path.insert(0, ".")
try:
    p = json.loads(sys.argv[1])
    from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory
    mem = SophiaEpisodicMemory(db_path=p["db_path"])
    ep = mem.record_episode(
        topology_hash=str(p["topology_hash"]),
        invariant_id=str(p["invariant_id"]),
        target_descriptor=str(p["target_descriptor"]),
        verdict=str(p["verdict"]),
        confidence=float(p["confidence"]),
        notes=str(p["notes"]),
    )
    print(json.dumps({
        "status": "RECORDED",
        "episode_id": ep.episode_id,
        "topology_hash": ep.topology_hash,
        "invariant_id": ep.invariant_id,
        "verdict": ep.verdict,
        "confidence": ep.confidence,
        "created_at": ep.created_at,
    }))
except Exception as e:
    print(json.dumps({"status": "error", "message": str(e)}))
"#;

        let out = std::process::Command::new(&py_bin)
            .arg("-c")
            .arg(PY_SOPHIA_RECORD_SCRIPT)
            .arg(&payload_str)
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

    /// Returns true ONLY for actual candidate/witness outcomes that should materialize a Neo4j
    /// `FindingCandidateNode`. Never returns true for `CLEAN_EXECUTION`, `ToolUnavailable`,
    /// `Timeout`, `Failed`, `STRUCTURAL_HINT_ONLY`, or `WITNESS_REJECTED_FP`.
    pub fn is_candidate_or_witness_verdict(verdict: &str) -> bool {
        let v = verdict.trim().to_ascii_uppercase();
        matches!(
            v.as_str(),
            "WITNESS_CANDIDATE"
                | "WITNESS_CONFIRMED"
                | "PASSED_STRICT_GATES"
                | "CONFIRMED_GROUND_TRUTH"
                | "TECHNICAL_WITNESS_SUB_THRESHOLD"
                | "VIOLATION_CANDIDATE"
                | "CONFIRMED"
        )
    }

    /// Filters evidence references to real PTB/trace/replay artifact paths or content hashes,
    /// stripping synthetic mission/job identifiers (`MISSION-...`, `JOB-EXEC-...`, `DAEMON-FP-...`).
    pub fn filter_real_evidence_refs(raw_refs: &[String]) -> Vec<String> {
        let mut out = Vec::new();
        for raw in raw_refs {
            let trimmed = raw.trim();
            if trimmed.is_empty() {
                continue;
            }
            let upper = trimmed.to_ascii_uppercase();
            if upper.starts_with("MISSION-")
                || upper.starts_with("JOB-EXEC-")
                || upper.starts_with("DAEMON-FP-")
                || upper.starts_with("AUDIT-FP-")
                || upper == "NONE"
                || upper == "N/A"
            {
                continue;
            }
            let is_path_or_uri = trimmed.contains('/')
                || trimmed.contains('\\')
                || trimmed.starts_with("gs://")
                || trimmed.ends_with(".json")
                || trimmed.ends_with(".bcs")
                || trimmed.ends_with(".tree")
                || trimmed.ends_with(".log")
                || trimmed.ends_with(".txt")
                || trimmed.ends_with(".move");
            let is_prefixed_ref = trimmed.starts_with("sha256:")
                || trimmed.starts_with("ptb:")
                || trimmed.starts_with("replay:")
                || trimmed.starts_with("trace:")
                || trimmed.starts_with("smt:")
                || trimmed.starts_with("REF-")
                || trimmed.starts_with("EVID-")
                || trimmed.starts_with("checkpoint_");
            let is_hex_digest = trimmed.len() == 64 && trimmed.chars().all(|c| c.is_ascii_hexdigit());
            if (is_path_or_uri || is_prefixed_ref || is_hex_digest)
                && !out.iter().any(|x| x == trimmed)
            {
                out.push(trimmed.to_string());
            }
        }
        out
    }

    /// Builds the Neo4j Cypher statement and parameter payload for a daemon iteration.
    /// ONLY creates `FindingCandidateNode` and `-[:PRODUCES_CANDIDATE]->` on actual candidate/witness
    /// outcomes (NEVER on `CLEAN_EXECUTION`), and NEVER puts synthetic `MISSION-...` strings into `evidence_refs`.
    #[allow(clippy::too_many_arguments)]
    pub fn build_daemon_neo4j_cypher_and_params(
        mission_key: &str,
        invariant_id: &str,
        protocol: &str,
        module_name: &str,
        function_name: &str,
        defect_triple_id: usize,
        arm_name: &str,
        reward: f64,
        ucb1_score: f64,
        verdict: &str,
        package_digest: &str,
        evidence_refs: &[String],
    ) -> (String, serde_json::Value) {
        let triplet_id = format!("DT_{:04}", defect_triple_id);
        let target_key = format!("{}::{}::{}", protocol, module_name, function_name);
        let digest_clean = package_digest.trim();
        let finding_id = format!("{}::{}", target_key, triplet_id);
        let mod_state_id = format!("{}::{}::state", protocol, module_name);
        let proto_state_id = format!("{}::protocol_state", protocol);
        let create_candidate = Self::is_candidate_or_witness_verdict(verdict);
        let is_negative_cache = verdict.contains("REJECTED")
            || verdict.eq_ignore_ascii_case("dead_end_refuted")
            || verdict.eq_ignore_ascii_case("CONTRADICTED");
        let assertion_status = if verdict.contains("CONFIRMED")
            || verdict.contains("PASSED")
            || verdict.contains("CANDIDATE")
            || verdict.eq_ignore_ascii_case("TECHNICAL_WITNESS_SUB_THRESHOLD")
        {
            "VIOLATION_CANDIDATE"
        } else if is_negative_cache {
            "CONTRADICTED"
        } else {
            "TESTED"
        };
        let real_evidence_refs = if create_candidate {
            Self::filter_real_evidence_refs(evidence_refs)
        } else {
            Vec::new()
        };
        let exec_status_cypher = if verdict.eq_ignore_ascii_case("Timeout") {
            "TIMEOUT"
        } else if verdict.eq_ignore_ascii_case("ToolUnavailable") {
            "UNSUPPORTED"
        } else if verdict.eq_ignore_ascii_case("Failed") {
            "FAILED"
        } else {
            "COMPLETED"
        };

        let mut cypher = String::from(
            "MERGE (m:MissionTripletNode {triplet_id: $triplet_id}) \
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
                 fn.package_digest = $package_digest, \
                 fn.negative_cache = $is_negative_cache, \
                 fn.visit_count = coalesce(fn.visit_count, 0) + 1, \
                 fn.last_arm = $arm_name, \
                 fn.last_verdict = $verdict, \
                 fn.last_reward = $reward, \
                 fn.ucb1 = $ucb1_score, \
                 fn.ucb1_score = $ucb1_score, \
                 fn.updated_at = timestamp() \
             MERGE (m)-[:EVALUATED_BY {arm: $arm_name}]->(fn) \
             MERGE (exec:FrameworkExecutionNode {exec_id: $mission_key}) \
             SET exec.execution_status = $exec_status, \
                 exec.arm = $arm_name, \
                 exec.target_key = $target_key, \
                 exec.updated_at = timestamp() \
             MERGE (producer:FunctionNode {node_id: $target_key}) \
             SET producer.id = $target_key, \
                 producer.protocol = $protocol, \
                 producer.module = $module, \
                 producer.function = $function, \
                 producer.package_digest = $package_digest, \
                 producer.updated_at = timestamp() \
             MERGE (mod_state:StateObjectNode {object_id: $mod_state_id}) \
             SET mod_state.protocol = $protocol, \
                 mod_state.module = $module, \
                 mod_state.updated_at = timestamp() \
             MERGE (proto_state:StateObjectNode {object_id: $proto_state_id}) \
             SET proto_state.protocol = $protocol, \
                 proto_state.updated_at = timestamp() \
             MERGE (producer)-[:WRITES]->(mod_state) \
             MERGE (producer)-[:READS]->(proto_state)",
        );

        if create_candidate {
            cypher.push_str(
                " MERGE (find:FindingCandidateNode {finding_id: $finding_id}) \
                  SET find.property_id = $invariant_id, \
                      find.target_protocol = $protocol, \
                      find.package_digest = $package_digest, \
                      find.assertion_status = $assertion_status, \
                      find.is_compiler_lint_or_balance_join = false, \
                      find.evidence_refs = CASE WHEN size($evidence_refs) > 0 THEN $evidence_refs ELSE coalesce(find.evidence_refs, []) END, \
                      find.confidence_score = $ucb1_score, \
                      find.updated_at = timestamp() \
                  MERGE (exec)-[:PRODUCES_CANDIDATE]->(find) \
                  MERGE (find)-[:VERIFIES_DEFECT_IN]->(producer)",
            );
        }

        let params = serde_json::json!({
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
            "is_negative_cache": is_negative_cache,
            "exec_status": exec_status_cypher,
            "assertion_status": assertion_status,
            "evidence_refs": real_evidence_refs,
            "mod_state_id": mod_state_id,
            "proto_state_id": proto_state_id
        });
        (cypher, params)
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
        let object_binding = format!(
            "{}::{}::{}::DT_{:04}",
            protocol.trim(),
            module_name.trim(),
            function_name.trim(),
            defect_triple_id
        );
        let mk = SophiaMissionKey {
            package_digest: package_digest.trim().to_string(),
            checkpoint_or_state_hash: String::new(),
            property_id: invariant_id.trim().to_string(),
            object_type_binding_hash: object_binding,
            seed_corpus_digest: String::new(),
            tool_policy_version: "v0.0.4-sovereign".to_string(),
        };
        self.record_daemon_iteration_with_mission_key(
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
            &mk,
            &[],
        )
        .await
    }

    /// Full 6-tuple `SophiaMissionKey` daemon episode writeback:
    /// - Binds `sophia_episodes.topology_hash` to the full 6-tuple `MissionKey` hash
    /// - Populates `sophia_episode_provenance` (`package_digest`, `package_version`, `object_id`, `source_ref`, `tool_version`, `assertion_status`)
    /// - Invalidates stale negative-cache entries on package upgrade (`superseded_by_upgrade` + provenance `STALE`)
    /// - Writes `cognee_telemetry_events` idempotently by `job_id`/`exec_id` (`INSERT OR IGNORE`, never duplicating `apply_cognee_feedback`)
    /// - Surfaces SQLite errors explicitly (no silent `except Exception: pass`)
    /// - Only writes Neo4j `FindingCandidateNode` on actual candidate/witness outcomes with real `evidence_refs`.
    #[allow(clippy::too_many_arguments)]
    pub async fn record_daemon_iteration_with_mission_key(
        &self,
        job_or_mission_id: &str,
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
        mission_key_tuple: &SophiaMissionKey,
        evidence_refs: &[String],
    ) -> Result<(u64, u64, bool), String> {
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let triplet_id = format!("DT_{:04}", defect_triple_id);
        let target_key = format!("{}::{}::{}", protocol, module_name, function_name);
        let topology_hash_hex = mission_key_tuple.compute_hash();

        let db_paths: Vec<String> = self
            .resolve_sophia_db_paths(true)
            .into_iter()
            .map(|p| p.display().to_string())
            .collect();

        let digest_clean = mission_key_tuple.package_digest.trim();
        let is_refuted_dead_end = verdict.eq_ignore_ascii_case("dead_end_refuted");
        let is_fp_verdict = (verdict.contains("REJECTED")
            || verdict.eq_ignore_ascii_case("CONTRADICTED"))
            && !verdict.eq_ignore_ascii_case("TECHNICAL_WITNESS_SUB_THRESHOLD")
            && !is_refuted_dead_end;
        let is_negative_cache_verdict = is_fp_verdict || is_refuted_dead_end;
        let prov_assertion_status = if is_negative_cache_verdict {
            "CONTRADICTED"
        } else if Self::is_candidate_or_witness_verdict(verdict) {
            "CONFIRMED"
        } else {
            "TESTED"
        };
        let payload = serde_json::json!({
            "db_paths": db_paths,
            "mission_key": job_or_mission_id,
            "topology_hash": topology_hash_hex,
            "invariant_id": invariant_id,
            "target_descriptor": format!("{} [{}]", target_key, triplet_id),
            "verdict": verdict,
            "confidence": reward,
            "arm_name": arm_name,
            "solver_family": solver_family,
            "package_digest": digest_clean,
            "checkpoint_or_state_hash": mission_key_tuple.checkpoint_or_state_hash,
            "object_type_binding_hash": mission_key_tuple.object_type_binding_hash,
            "seed_corpus_digest": mission_key_tuple.seed_corpus_digest,
            "tool_policy_version": mission_key_tuple.tool_policy_version,
            "assertion_status": prov_assertion_status,
            "notes": if digest_clean.is_empty() {
                format!(
                    "daemon_arm={} ucb1={:.4} triple={} cp={} policy={}",
                    arm_name, ucb1_score, triplet_id, mission_key_tuple.checkpoint_or_state_hash, mission_key_tuple.tool_policy_version
                )
            } else {
                format!(
                    "daemon_arm={} ucb1={:.4} triple={} pkg_digest={} cp={} policy={}",
                    arm_name, ucb1_score, triplet_id, digest_clean, mission_key_tuple.checkpoint_or_state_hash, mission_key_tuple.tool_policy_version
                )
            },
            "is_negative_cache": is_negative_cache_verdict,
            "is_false_positive": is_fp_verdict,
        });

        let py_script = format_python_with_sqlite_wal(
            r#"
import hashlib, json, os, re, sys, time
p = json.loads(sys.argv[1])
ts_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
ep_count = 0
ev_count = 0
seen_real = set()
errors = []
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
        conn = _shadow_sqlite_connect(real_p, timeout=15)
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
        cur.execute("""CREATE TABLE IF NOT EXISTS sophia_episode_provenance (
            episode_id TEXT PRIMARY KEY,
            package_digest TEXT NOT NULL DEFAULT '',
            package_version TEXT NOT NULL DEFAULT '',
            object_id TEXT NOT NULL DEFAULT '',
            source_ref TEXT NOT NULL DEFAULT '',
            tool_version TEXT NOT NULL DEFAULT '',
            assertion_status TEXT NOT NULL DEFAULT 'CONFIRMED',
            superseded_by TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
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
        ep_id = f"EP-DAEMON-{hashlib.sha256((p['topology_hash'] + ':' + p['invariant_id']).encode()).hexdigest()[:16].upper()}"
        new_neg = 1 if (p.get("is_negative_cache") or p["is_false_positive"]) else 0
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
        active_ep_id = ep_id
        if existing is not None:
            prev_ep_id, prev_verdict, prev_neg, prev_hits, prev_notes = existing
            active_ep_id = prev_ep_id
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
            cur_row_id = prev_ep_id if digest_changed else None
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
                cur.execute(f"INSERT OR REPLACE INTO sophia_episodes ({cols_s}) VALUES ({qs})", list(ins_ep.values()))
            cur_row_id = ep_id if cur_digest else None

        # Populate sophia_episode_provenance for the active episode
        prov_status = "CONTRADICTED" if new_neg == 1 else str(p.get("assertion_status") or "TESTED")
        source_ref_val = f"seed={p.get('seed_corpus_digest') or ''}|target={p['target_descriptor']}"
        cur.execute(
            """INSERT INTO sophia_episode_provenance (
                   episode_id, package_digest, package_version, object_id,
                   source_ref, tool_version, assertion_status, superseded_by, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, '', ?)
               ON CONFLICT(episode_id) DO UPDATE SET
                   package_digest = CASE WHEN excluded.package_digest != '' THEN excluded.package_digest ELSE sophia_episode_provenance.package_digest END,
                   package_version = CASE WHEN excluded.package_version != '' THEN excluded.package_version ELSE sophia_episode_provenance.package_version END,
                   object_id = CASE WHEN excluded.object_id != '' THEN excluded.object_id ELSE sophia_episode_provenance.object_id END,
                   source_ref = CASE WHEN excluded.source_ref != '' THEN excluded.source_ref ELSE sophia_episode_provenance.source_ref END,
                   tool_version = CASE WHEN excluded.tool_version != '' THEN excluded.tool_version ELSE sophia_episode_provenance.tool_version END,
                   assertion_status = excluded.assertion_status,
                   superseded_by = '',
                   updated_at = excluded.updated_at""",
            (
                active_ep_id,
                cur_digest,
                str(p.get("checkpoint_or_state_hash") or ""),
                str(p.get("object_type_binding_hash") or ""),
                source_ref_val,
                str(p.get("tool_policy_version") or ""),
                prov_status,
                ts_iso,
            ),
        )

        # Upgrade invalidation: supersede stale negative-cached rows for the same target/topology
        # whose package_digest differs from cur_digest, while preserving general knowledge rows!
        if cur_digest and "topology_hash" in ep_cols:
            notes_expr = "coalesce(e.notes, '')" if "notes" in ep_cols else "''"
            neg_expr = "coalesce(e.negative_cache, 0)" if "negative_cache" in ep_cols else "0"
            desc_expr = "coalesce(e.target_descriptor, '')" if "target_descriptor" in ep_cols else "''"
            cur.execute(
                f"""SELECT e.episode_id, e.verdict, {neg_expr}, {notes_expr}, coalesce(pr.package_digest, '')
                    FROM sophia_episodes e
                    LEFT JOIN sophia_episode_provenance pr ON e.episode_id = pr.episode_id
                    WHERE e.topology_hash = ? OR {desc_expr} = ?""",
                (p["topology_hash"], p["target_descriptor"]),
            )
            for o_id, o_verdict, o_neg, o_notes, pr_dig in cur.fetchall():
                if cur_row_id is not None and o_id == cur_row_id and not new_neg:
                    continue
                o_dig = str(pr_dig or "").strip() or extract_digest(o_notes)
                o_v = str(o_verdict or "")
                o_vu = o_v.upper()
                if o_dig and o_dig != cur_digest and (int(o_neg or 0) == 1 or "REJECTED" in o_vu or "CONTRADICTED" in o_vu or o_v == "dead_end_refuted"):
                    cur.execute(
                        "UPDATE sophia_episodes SET negative_cache = 0, verdict = ? WHERE episode_id = ?",
                        ("superseded_by_upgrade", o_id),
                    )
                    cur.execute(
                        "UPDATE sophia_episode_provenance SET assertion_status = 'STALE', superseded_by = ?, updated_at = ? WHERE episode_id = ?",
                        (cur_digest, ts_iso, o_id),
                    )

        # Idempotent Cognee telemetry event keyed by job_id/exec_id (never duplicates apply_cognee_feedback!)
        ev_cols = {r[1] for r in cur.execute("PRAGMA table_info(cognee_telemetry_events)").fetchall()}
        ev_id = f"COG-JOB-{hashlib.sha256(str(p['mission_key']).encode()).hexdigest()[:16]}"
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
            cur.execute(f"INSERT OR IGNORE INTO cognee_telemetry_events ({cols_s}) VALUES ({qs})", list(ins_ev.values()))

        conn.commit()
        ep_count = cur.execute("SELECT COUNT(*) FROM sophia_episodes").fetchone()[0]
        ev_count = cur.execute("SELECT COUNT(*) FROM cognee_telemetry_events").fetchone()[0]
        conn.close()
    except Exception as exc:
        errors.append(f"{real_p}: {exc}")
print(json.dumps({"ep": ep_count, "ev": ev_count, "errors": errors}))
"#,
        );

        let mut ep_count = 0u64;
        let mut ev_count = 0u64;
        let py_bin_cl = py_bin.clone();
        let py_script_cl = py_script.to_string();
        let payload_str = payload.to_string();
        let out = tokio::task::spawn_blocking(move || {
            std::process::Command::new(&py_bin_cl)
                .args(["-c", &py_script_cl, &payload_str])
                .output()
        })
        .await
        .map_err(|e| format!("Sophia SQLite writer join error: {}", e))?
        .map_err(|e| format!("Failed to run Sophia SQLite writer ({}): {}", py_bin, e))?;
        let stdout = String::from_utf8_lossy(&out.stdout);
        let stderr = String::from_utf8_lossy(&out.stderr);
        if !out.status.success() {
            return Err(format!(
                "Sophia SQLite writer exited {}: {}",
                out.status,
                stderr.trim()
            ));
        }
        if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                ep_count = val.get("ep").and_then(|v| v.as_u64()).unwrap_or(0);
                ev_count = val.get("ev").and_then(|v| v.as_u64()).unwrap_or(0);
                if let Some(errs) = val.get("errors").and_then(|v| v.as_array()) {
                    if !errs.is_empty() {
                        let joined: Vec<String> = errs
                            .iter()
                            .filter_map(|e| e.as_str().map(|s| s.to_string()))
                            .collect();
                        eprintln!("[SOPHIA-SQLITE] Write errors: {}", joined.join(" | "));
                        if !db_paths.is_empty() && errs.len() >= db_paths.len() {
                            return Err(format!(
                                "Sophia SQLite write failed on all targets: {}",
                                joined.join(" | ")
                            ));
                        }
                    }
                }
            }
        }

        let l3_disabled = self.is_l3_graph_disabled();
        let (l3_reachable, l3_endpoint) = if l3_disabled {
            (false, "disabled".to_string())
        } else {
            self.resolve_reachable_l3_target().await
        };
        let allow_neo4j = !l3_disabled && l3_reachable;

        let neo4j_ok = if allow_neo4j {
            let (cypher, params) = Self::build_daemon_neo4j_cypher_and_params(
                job_or_mission_id,
                invariant_id,
                protocol,
                module_name,
                function_name,
                defect_triple_id,
                arm_name,
                reward,
                ucb1_score,
                verdict,
                digest_clean,
                evidence_refs,
            );
            match self.query_neo4j_cypher(&cypher, params).await {
                Ok(_) => true,
                Err(err) => {
                    if !NEO4J_L3_UNAVAILABLE_LOGGED.swap(true, Ordering::Relaxed) {
                        eprintln!(
                            "[NEO4J-L3] Failed to update episode metrics at {} (suppressing repeats): {}",
                            l3_endpoint, err
                        );
                    }
                    false
                }
            }
        } else {
            if !l3_disabled && !NEO4J_L3_UNAVAILABLE_LOGGED.swap(true, Ordering::Relaxed) {
                eprintln!(
                    "[NEO4J-L3] Graph L3 endpoint unreachable ({}) — fail-soft active (suppressing repeats)",
                    l3_endpoint
                );
            }
            false
        };

        Ok((ep_count, ev_count, neo4j_ok))
    }

    /// Persists `Ucb1Bandit` state directly into `asi_arch_memory.db::strategy_bandit_state`
    /// (`state_id = 'rust_ucb1_bandit'`) and appends an idempotent history row into
    /// `strategy_bandit_history`. Surfaces SQLite errors explicitly.
    #[allow(clippy::too_many_arguments)]
    pub fn persist_bandit_state(
        &self,
        bandit: &crate::scheduler::Ucb1Bandit,
        arm_id: &str,
        raw_reward: f64,
        clipped_reward: f64,
        context_key: &str,
        mission_key: &str,
        provenance: &str,
    ) -> Result<(), String> {
        let db_paths: Vec<String> = self
            .resolve_sophia_db_paths(true)
            .into_iter()
            .map(|p| p.display().to_string())
            .collect();
        if db_paths.is_empty() {
            return Err("No Sophia SQLite database path available for strategy_bandit_state".to_string());
        }
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let payload = serde_json::json!({
            "db_paths": db_paths,
            "state_id": "rust_ucb1_bandit",
            "state_json": bandit.to_sqlite_state_json().to_string(),
            "arm_id": arm_id,
            "raw_reward": if raw_reward.is_finite() { raw_reward } else { 0.0 },
            "clipped_reward": if clipped_reward.is_finite() { clipped_reward } else { 0.0 },
            "context_key": context_key,
            "mission_key": mission_key,
            "provenance": provenance,
        });
        let py_script = format_python_with_sqlite_wal(
            r#"
import json, os, sys, time
p = json.loads(sys.argv[1])
now_ts = time.time()
now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts))
seen = set()
errors = []
for dbp in p["db_paths"]:
    parent = os.path.dirname(dbp)
    if parent:
        os.makedirs(parent, exist_ok=True)
    rp = os.path.realpath(dbp)
    if rp in seen:
        continue
    seen.add(rp)
    try:
        conn = _shadow_sqlite_connect(rp, timeout=15)
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS strategy_bandit_state (
            state_id TEXT PRIMARY KEY,
            state_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        cur.execute("""CREATE TABLE IF NOT EXISTS strategy_bandit_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            arm_id TEXT NOT NULL,
            raw_reward REAL NOT NULL,
            clipped_reward REAL NOT NULL,
            context_key TEXT NOT NULL,
            mission_key TEXT NOT NULL,
            provenance TEXT NOT NULL,
            created_at REAL NOT NULL
        )""")
        cur.execute(
            """INSERT INTO strategy_bandit_state (state_id, state_json, updated_at)
               VALUES (?, ?, ?)
               ON CONFLICT(state_id) DO UPDATE SET
                   state_json = excluded.state_json,
                   updated_at = excluded.updated_at""",
            (p["state_id"], p["state_json"], now_iso),
        )
        arm_id = str(p.get("arm_id") or "").strip()
        mkey = str(p.get("mission_key") or "").strip()
        if arm_id:
            dup = None
            if mkey:
                dup = cur.execute(
                    "SELECT 1 FROM strategy_bandit_history WHERE arm_id = ? AND mission_key = ? LIMIT 1",
                    (arm_id, mkey),
                ).fetchone()
            if dup is None:
                cur.execute(
                    """INSERT INTO strategy_bandit_history
                       (arm_id, raw_reward, clipped_reward, context_key, mission_key, provenance, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        arm_id,
                        float(p["raw_reward"]),
                        float(p["clipped_reward"]),
                        str(p.get("context_key") or "global"),
                        mkey,
                        str(p.get("provenance") or "empirical_execution"),
                        now_ts,
                    ),
                )
        conn.commit()
        conn.close()
    except Exception as exc:
        errors.append(f"{rp}: {exc}")
print(json.dumps({"errors": errors}))
"#,
        );
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.args(["-c", &py_script, &payload.to_string()]);
        let out = run_command_with_timeout(cmd, std::time::Duration::from_secs(15))
            .map_err(|e| format!("Failed/timed out persisting strategy_bandit_state ({}): {}", py_bin, e))?;
        if !out.status.success() {
            return Err(format!(
                "strategy_bandit_state persist exited {}: {}",
                out.status,
                String::from_utf8_lossy(&out.stderr).trim()
            ));
        }
        let stdout = String::from_utf8_lossy(&out.stdout);
        if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                if let Some(errs) = val.get("errors").and_then(|v| v.as_array()) {
                    if !errs.is_empty() {
                        let msg: Vec<String> = errs
                            .iter()
                            .filter_map(|e| e.as_str().map(|s| s.to_string()))
                            .collect();
                        return Err(format!("strategy_bandit_state SQLite errors: {}", msg.join(" | ")));
                    }
                }
            }
        }
        Ok(())
    }

    /// Loads persisted `Ucb1Bandit` state directly from `asi_arch_memory.db::strategy_bandit_state`
    /// (`state_id = 'rust_ucb1_bandit'`). Returns `Ok(None)` when no persisted row exists yet.
    pub fn load_bandit_state(&self) -> Result<Option<serde_json::Value>, String> {
        let existing_dbs: Vec<String> = self
            .resolve_sophia_db_paths(false)
            .into_iter()
            .filter(|p| p.exists())
            .map(|p| p.display().to_string())
            .collect();
        if existing_dbs.is_empty() {
            return Ok(None);
        }
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let payload = serde_json::json!({
            "db_paths": existing_dbs,
            "state_id": "rust_ucb1_bandit",
        });
        let py_script = format_python_with_sqlite_wal(
            r#"
import json, os, sys
p = json.loads(sys.argv[1])
found = None
errors = []
seen = set()
for dbp in p["db_paths"]:
    rp = os.path.realpath(dbp)
    if rp in seen or not os.path.exists(rp):
        continue
    seen.add(rp)
    try:
        conn = _shadow_sqlite_connect(rp, timeout=10)
        cur = conn.cursor()
        tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "strategy_bandit_state" in tables:
            row = cur.execute(
                "SELECT state_json FROM strategy_bandit_state WHERE state_id = ? LIMIT 1",
                (p["state_id"],),
            ).fetchone()
            if row and row[0]:
                found = json.loads(row[0])
                conn.close()
                break
        conn.close()
    except Exception as exc:
        errors.append(f"{rp}: {exc}")
print(json.dumps({"state": found, "errors": errors}))
"#,
        );
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.args(["-c", &py_script, &payload.to_string()]);
        let out = run_command_with_timeout(cmd, std::time::Duration::from_secs(15))
            .map_err(|e| format!("Failed/timed out loading strategy_bandit_state ({}): {}", py_bin, e))?;
        if !out.status.success() {
            return Err(format!(
                "strategy_bandit_state load exited {}: {}",
                out.status,
                String::from_utf8_lossy(&out.stderr).trim()
            ));
        }
        let stdout = String::from_utf8_lossy(&out.stdout);
        if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
            let val: serde_json::Value = serde_json::from_str(last)
                .map_err(|e| format!("Invalid strategy_bandit_state loader JSON: {}", e))?;
            if let Some(errs) = val.get("errors").and_then(|v| v.as_array()) {
                if !errs.is_empty() {
                    let msg: Vec<String> = errs
                        .iter()
                        .filter_map(|e| e.as_str().map(|s| s.to_string()))
                        .collect();
                    eprintln!("[BANDIT-SQLITE] Read errors: {}", msg.join(" | "));
                    if val.get("state").map(|s| s.is_null()).unwrap_or(true) {
                        return Err(format!("strategy_bandit_state read errors: {}", msg.join(" | ")));
                    }
                }
            }
            if let Some(st) = val.get("state").filter(|s| !s.is_null()) {
                return Ok(Some(st.clone()));
            }
        }
        Ok(None)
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

        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg(&script_path)
            .arg("--db-path")
            .arg(&self.config.kuzu_db_path)
            .arg("--upsert-finding")
            .arg(payload.to_string());
        let out = run_command_with_timeout(cmd, Self::kuzu_query_timeout())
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
        if self.config.active_mode == DataPlaneMode::BigQueryPrimary && !cloud_sync.is_bq_disabled() {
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
        let mut raw_ev_refs = finding.evidence_refs.clone();
        if let Some(ref rep_ref) = finding.reproduction_ref {
            raw_ev_refs.push(rep_ref.clone());
        }
        let evidence_refs = Self::filter_real_evidence_refs(&raw_ev_refs);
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
                      MERGE (mod_state:StateObjectNode {object_id: $mod_state_id}) \
                      SET mod_state.protocol = $protocol, mod_state.module = $target_module, \
                          mod_state.updated_at = timestamp() \
                      MERGE (proto_state:StateObjectNode {object_id: $proto_state_id}) \
                      SET proto_state.protocol = $protocol, proto_state.updated_at = timestamp() \
                      MERGE (producer)-[:WRITES]->(mod_state) \
                      MERGE (producer)-[:READS]->(proto_state) \
                      MERGE (exec)-[:PRODUCES_CANDIDATE]->(f) \
                      MERGE (f)-[:VERIFIES_DEFECT_IN]->(producer)";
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

        let neo4j_ok = if !self.is_l3_graph_disabled() {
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
            let script = format_python_with_sqlite_wal(
                r#"
import hashlib, json, os, sys, time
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
    conn = _shadow_sqlite_connect(rp, timeout=15)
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
"#,
            );
            match tokio::process::Command::new(py_bin)
                .args(["-c", &script, &db_list_json, &rec_json])
                .output()
                .await
            {
                Ok(out) if !out.status.success() => {
                    eprintln!(
                        "[SOPHIA-SQLITE] verified_findings_v4 mirror failed ({}): {}",
                        out.status,
                        String::from_utf8_lossy(&out.stderr).trim()
                    );
                }
                Err(e) => {
                    eprintln!("[SOPHIA-SQLITE] failed to spawn verified_findings_v4 mirror: {}", e);
                }
                _ => {}
            }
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
    /// Strictly idempotent by `run_id` (`job_id`) so duplicate deliveries NEVER double-penalize
    /// an arm or insert duplicate `cognee_telemetry_events` rows.
    pub async fn apply_cognee_feedback(
        &mut self,
        run_id: &str,
        strategy_arm: &str,
        tool_name: &str,
        property_status: &str,
        error_message: &str,
    ) -> Result<CogneeFeedbackSummary, String> {
        let cognee_write_path = if Self::is_cargo_test_process() && self.is_default_workspace_sophia() {
            std::env::temp_dir().join(format!("shadow_router_test_cognee_{}.json", std::process::id()))
        } else {
            self.config.cognee_feedback_path.clone()
        };
        let read_path = if cognee_write_path.exists() {
            &cognee_write_path
        } else {
            &self.config.cognee_feedback_path
        };

        let read_path_buf = read_path.to_path_buf();
        let mut store_json: serde_json::Value = if read_path.exists() {
            let raw = tokio::task::spawn_blocking(move || std::fs::read_to_string(read_path_buf))
                .await
                .map_err(|e| format!("Failed to join read thread: {}", e))?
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

        // Idempotency guard: if this exact (run_id, strategy_arm) has already been processed,
        // return existing summary with 0.0 incremental delta (NO double penalty, NO duplicate insert).
        if !run_id.trim().is_empty() {
            if let Some(existing_ins) = store_json
                .get("insights")
                .and_then(|v| v.as_array())
                .and_then(|arr| {
                    arr.iter().find(|item| {
                        item.get("run_id").and_then(|r| r.as_str()) == Some(run_id)
                            && item.get("strategy_arm").and_then(|a| a.as_str()) == Some(strategy_arm)
                    })
                })
            {
                let cum_pen = store_json
                    .get("strategy_penalties")
                    .and_then(|m| m.get(strategy_arm))
                    .and_then(|v| v.as_f64())
                    .unwrap_or(0.0);
                let existing_cc = store_json
                    .get("consecutive_contradictions")
                    .and_then(|m| m.get(strategy_arm))
                    .and_then(|v| v.as_u64())
                    .unwrap_or(0) as u32;
                return Ok(CogneeFeedbackSummary {
                    insight_id: existing_ins
                        .get("insight_id")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    run_id: run_id.to_string(),
                    strategy_arm: strategy_arm.to_string(),
                    failure_category: existing_ins
                        .get("failure_category")
                        .and_then(|v| v.as_str())
                        .unwrap_or("DUPLICATE_IDEMPOTENT_NOOP")
                        .to_string(),
                    ucb1_penalty_delta: 0.0,
                    cumulative_arm_penalty: cum_pen,
                    consecutive_contradictions: existing_cc,
                    harness_repair_rule: existing_ins
                        .get("harness_repair_rule")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    synced_to_neo4j: false,
                });
            }
        }

        let is_contradicted = property_status.eq_ignore_ascii_case("CONTRADICTED")
            || property_status.eq_ignore_ascii_case("FALSIFIED_FALSE_POSITIVE")
            || property_status.eq_ignore_ascii_case("WITNESS_REJECTED_FP")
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

        let (category, explanation, harness_rule, delta, updated_pen) = if !is_contradicted {
            // Non-contradicted / confirmed outcomes NEVER incur a negative Cognee penalty!
            // Existing prior penalty decays smoothly toward 0.0 under gamma = 0.95.
            let prev_pen = store_json
                .get("strategy_penalties")
                .and_then(|m| m.get(strategy_arm))
                .and_then(|v| v.as_f64())
                .unwrap_or(0.0);
            let decayed_prev = ((prev_pen * 0.95).clamp(-0.40, 0.0) * 10000.0).round() / 10000.0;
            (
                "CONFIRMED_OR_NON_CONTRADICTED",
                "Execution outcome was not contradicted; no negative Cognee penalty applied.",
                "preserve_current_preconditions",
                0.0_f64,
                decayed_prev,
            )
        } else {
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
            // Strictly clamp single contradiction delta within canonical [-0.40, -0.15] range
            let delta = ((raw_delta.clamp(-0.40, -0.15)) * 10000.0).round() / 10000.0;

            let prev_pen = store_json
                .get("strategy_penalties")
                .and_then(|m| m.get(strategy_arm))
                .and_then(|v| v.as_f64())
                .unwrap_or(0.0);
            // Apply temporal decay (gamma = 0.95) to prevent permanent UCB1 arm starvation
            let decayed_prev = prev_pen * 0.95;
            let updated_pen = ((decayed_prev + delta).clamp(-0.40, -0.15) * 10000.0).round() / 10000.0;
            (category, explanation, harness_rule, delta, updated_pen)
        };

        // Deterministic event/insight id derived from job/run_id so SQLite & JSON deduplicate cleanly
        let insight_id = {
            use sha2::{Digest, Sha256};
            let mut h = Sha256::new();
            h.update(run_id.as_bytes());
            format!("COG-JOB-{}", &format!("{:x}", h.finalize())[..16])
        };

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

        let cwp = cognee_write_path.clone();
        let payload_str = serde_json::to_string_pretty(&store_json).unwrap_or_default();
        let is_isolated = self.config.isolated_mode || self.config.explicit_sophia_override;
        let write_res = tokio::task::spawn_blocking(move || {
            if let Some(parent) = cwp.parent() {
                if !parent.exists() {
                    let _ = std::fs::create_dir_all(parent);
                }
            }
            if let Err(e) = std::fs::write(&cwp, &payload_str) {
                if !is_isolated {
                    let fallback_path = std::path::PathBuf::from("/tmp/cognee_feedback.json");
                    let _ = std::fs::write(&fallback_path, &payload_str);
                }
                if e.kind() != std::io::ErrorKind::PermissionDenied {
                    return Err(format!("Failed to persist cognee_feedback.json: {}", e));
                }
            }
            Ok(())
        })
        .await
        .map_err(|e| format!("Failed to join write thread: {}", e))?;
        if let Err(e) = write_res {
            return Err(e);
        }

        // Also mirror feedback idempotently into `asi_arch_memory.db` (`cognee_telemetry_events`)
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
        let py_sqlite_sync = format_python_with_sqlite_wal(
            r#"
import json, os, sys, time
p = json.loads(sys.argv[1])
ts_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
seen = set()
errors = []
for dbp in p["db_paths"]:
    parent = os.path.dirname(dbp)
    if parent:
        os.makedirs(parent, exist_ok=True)
    rp = os.path.realpath(dbp)
    if rp in seen:
        continue
    seen.add(rp)
    try:
        conn = _shadow_sqlite_connect(rp, timeout=10)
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
            """INSERT OR IGNORE INTO cognee_telemetry_events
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
    except Exception as exc:
        errors.append(f"{rp}: {exc}")
print(json.dumps({"errors": errors}))
"#,
        );
        match tokio::process::Command::new(&py_bin)
            .args(["-c", &py_sqlite_sync, &sqlite_payload.to_string()])
            .output()
            .await
        {
            Ok(out) => {
                if !out.status.success() {
                    eprintln!(
                        "[COGNEE-SQLITE] sync exited {}: {}",
                        out.status,
                        String::from_utf8_lossy(&out.stderr).trim()
                    );
                } else {
                    let stdout = String::from_utf8_lossy(&out.stdout);
                    if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
                        if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                            if let Some(errs) = val.get("errors").and_then(|v| v.as_array()) {
                                if !errs.is_empty() {
                                    eprintln!("[COGNEE-SQLITE] write errors: {:?}", errs);
                                }
                            }
                        }
                    }
                }
            }
            Err(e) => {
                eprintln!("[COGNEE-SQLITE] failed to spawn python helper: {}", e);
            }
        }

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

    /// Computes the sibling quarantine path for rejected/legacy delta log lines
    /// (e.g. `sync_delta_log.jsonl` -> `sync_delta_log.quarantined.jsonl`).
    pub fn quarantine_delta_log_path(&self) -> PathBuf {
        let stem = self
            .config
            .sync_delta_log_path
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("sync_delta_log");
        self.config
            .sync_delta_log_path
            .with_file_name(format!("{}.quarantined.jsonl", stem))
    }

    /// Replays valid confirmed records from local `sync_delta_log.jsonl` back to BigQuery and restores Primary mode.
    /// Legacy unconfirmed / barrier-violating lines (such as `UNIFIED_TREETRACER_BELOBOG_BRIDGE_SYNC`) are cleanly
    /// quarantined into `sync_delta_log.quarantined.jsonl` instead of permanently head-of-line blocking valid rows,
    /// while `SECURITY_FILTER_BARRIER_VIOLATION` remains strictly enforced on `stream_to_bigquery`.
    pub async fn replay_delta_log_to_bigquery(
        &mut self,
        cloud_sync: &crate::cloud_sync::CloudSyncClient,
        auth_token: Option<&str>,
    ) -> Result<usize, String> {
        if cloud_sync.is_bq_disabled() {
            return Ok(0);
        }
        if !self.config.sync_delta_log_path.exists() {
            return Ok(0);
        }

        let sync_p = self.config.sync_delta_log_path.clone();
        let content = tokio::task::spawn_blocking(move || std::fs::read_to_string(sync_p))
            .await
            .map_err(|e| format!("Failed to join read thread: {}", e))?
            .map_err(|e| format!("Failed to read sync_delta_log: {}", e))?;

        let mut valid_lines: Vec<String> = Vec::new();
        let mut valid_records: Vec<serde_json::Value> = Vec::new();
        let mut quarantined_entries: Vec<String> = Vec::new();

        for line in content.lines() {
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            match serde_json::from_str::<serde_json::Value>(trimmed) {
                Ok(val) => match crate::cloud_sync::CloudSyncClient::validate_bigquery_row_barrier(&val) {
                    Ok(()) => {
                        valid_lines.push(trimmed.to_string());
                        valid_records.push(val);
                    }
                    Err(reason) => {
                        quarantined_entries.push(
                            serde_json::json!({
                                "quarantined_at": chrono::Utc::now().to_rfc3339(),
                                "reason": reason,
                                "original_record": val
                            })
                            .to_string(),
                        );
                    }
                },
                Err(parse_err) => {
                    quarantined_entries.push(
                        serde_json::json!({
                            "quarantined_at": chrono::Utc::now().to_rfc3339(),
                            "reason": format!("MALFORMED_JSON: {}", parse_err),
                            "raw_line": trimmed
                        })
                        .to_string(),
                    );
                }
            }
        }

        if !quarantined_entries.is_empty() {
            let q_path = self.quarantine_delta_log_path();
            let sync_path = self.config.sync_delta_log_path.clone();
            let q_entries_clone = quarantined_entries.clone();
            let v_lines_clone = valid_lines.clone();
            tokio::task::spawn_blocking(move || -> Result<(), String> {
                if let Some(parent) = q_path.parent() {
                    let _ = std::fs::create_dir_all(parent);
                }
                use std::io::Write;
                let mut q_file = std::fs::OpenOptions::new()
                    .create(true)
                    .append(true)
                    .open(&q_path)
                    .map_err(|e| format!("Failed to open quarantine log {}: {}", q_path.display(), e))?;
                for qline in &q_entries_clone {
                    writeln!(q_file, "{}", qline)
                        .map_err(|e| format!("Failed to write quarantine log {}: {}", q_path.display(), e))?;
                }
                // Rewrite active delta log immediately with ONLY valid pending records
                let remaining = if v_lines_clone.is_empty() {
                    String::new()
                } else {
                    format!("{}\n", v_lines_clone.join("\n"))
                };
                std::fs::write(&sync_path, remaining)
                    .map_err(|e| format!("Failed to rewrite active sync_delta_log after quarantine: {}", e))?;
                Ok(())
            })
            .await
            .map_err(|e| format!("spawn_blocking join error: {}", e))??;
            eprintln!(
                "[STORAGE-ROUTER] Quarantined {} legacy/unconfirmed delta line(s) to {} so valid rows are not head-of-line blocked",
                quarantined_entries.len(),
                self.quarantine_delta_log_path().display()
            );
        }

        if valid_records.is_empty() {
            return Ok(0);
        }

        let count = valid_records.len();
        match cloud_sync.stream_to_bigquery(&valid_records, auth_token).await {
            Ok(res) => {
                if res.rows_inserted > 0 {
                    let _ = tokio::fs::write(&self.config.sync_delta_log_path, "").await;
                    self.restore_bigquery_primary();
                    Ok(count)
                } else {
                    // Credentials unavailable (`skipped_no_credentials`) — keep valid rows buffered
                    Ok(0)
                }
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

    /// Non-blocking TCP connection probe for async contexts (avoids blocking Tokio runtime threads).
    pub async fn probe_tcp_endpoint_async(addr_or_url: &str, timeout_ms: u64) -> bool {
        let host_port = if let Some(stripped) = addr_or_url.strip_prefix("http://") {
            stripped.split('/').next().unwrap_or(stripped)
        } else if let Some(stripped) = addr_or_url.strip_prefix("https://") {
            stripped.split('/').next().unwrap_or(stripped)
        } else {
            addr_or_url
        };
        let addr = if host_port.contains(':') {
            host_port.to_string()
        } else {
            format!("{}:7474", host_port)
        };
        match tokio::time::timeout(
            std::time::Duration::from_millis(timeout_ms),
            tokio::net::TcpStream::connect(&addr),
        )
        .await
        {
            Ok(Ok(_)) => true,
            _ => false,
        }
    }

    /// Queries live Neo4j L3 for existing visit counts and UCB1 scores across `MissionTripletNode`
    /// and `ExecutionTargetNode` so daemon restarts preserve exploration history across the graph.
    pub async fn fetch_live_neo4j_visit_and_ucb1_map(
        &self,
    ) -> std::collections::HashMap<String, (u64, f64)> {
        let mut out = std::collections::HashMap::new();
        if self.is_l3_graph_disabled() {
            return out;
        }
        let (l3_reachable, l3_endpoint) = self.resolve_reachable_l3_target().await;
        if !l3_reachable {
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
                if !NEO4J_L3_UNAVAILABLE_LOGGED.swap(true, Ordering::Relaxed) {
                    eprintln!(
                        "[NEO4J-L3] Failed to hydrate Neo4j visit counts from {} (suppressing repeats): {}",
                        l3_endpoint, err
                    );
                }
            }
        }
        out
    }

    /// Executes `DualGraphState::generate_self_sorting_cypher_feedback_query()` against Neo4j L3
    /// and returns structured 3-tuple `AutoComboCandidate`s (`producer_id`, `propagator_id`,
    /// `monetizer_id`, `seed_evidence`, `priority_hint`) without flattening the causal chain!
    pub async fn fetch_self_sorting_auto_combo_candidates(
        &self,
    ) -> Vec<crate::dual_graph::AutoComboCandidate> {
        let mut out = Vec::new();
        if self.is_l3_graph_disabled() {
            return out;
        }
        let (l3_reachable, _) = self.resolve_reachable_l3_target().await;
        if !l3_reachable {
            return out;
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
                for (idx, item) in rows.iter().enumerate() {
                    if let Some(row) = item.get("row").and_then(|r| r.as_array()) {
                        let producer_id = row
                            .first()
                            .and_then(|v| v.as_str())
                            .map(str::trim)
                            .unwrap_or("")
                            .to_string();
                        let propagator_id = row
                            .get(1)
                            .and_then(|v| v.as_str())
                            .map(str::trim)
                            .unwrap_or("")
                            .to_string();
                        let monetizer_id = row
                            .get(2)
                            .and_then(|v| v.as_str())
                            .map(str::trim)
                            .unwrap_or("")
                            .to_string();
                        if producer_id.is_empty() && propagator_id.is_empty() && monetizer_id.is_empty() {
                            continue;
                        }
                        let seed_evidence: Vec<String> = match row.get(3) {
                            Some(serde_json::Value::Array(arr)) => arr
                                .iter()
                                .filter_map(|v| v.as_str().map(str::trim))
                                .filter(|s| !s.is_empty())
                                .map(str::to_string)
                                .collect(),
                            Some(serde_json::Value::String(s)) if !s.trim().is_empty() => {
                                vec![s.trim().to_string()]
                            }
                            _ => Vec::new(),
                        };
                        let priority_hint = row
                            .get(4)
                            .and_then(|v| v.as_f64())
                            .filter(|v| v.is_finite() && *v > 0.0)
                            .unwrap_or_else(|| (1.0 - (idx as f64 * 0.05)).clamp(0.1, 1.0));
                        out.push(crate::dual_graph::AutoComboCandidate {
                            producer_id,
                            propagator_id,
                            monetizer_id,
                            seed_evidence,
                            priority_hint,
                        });
                    }
                }
            }
        }
        out
    }

    /// Executes `DualGraphState::generate_self_sorting_cypher_feedback_query()` against Neo4j L3
    /// and returns prioritized candidate identifiers (`producer_id`, `propagator_id`, `monetizer_id`).
    pub async fn fetch_self_sorting_cypher_candidates(&self) -> Vec<String> {
        let combos = self.fetch_self_sorting_auto_combo_candidates().await;
        let mut candidates = Vec::new();
        for c in combos {
            for node_id in [c.producer_id, c.propagator_id, c.monetizer_id] {
                let trimmed = node_id.trim();
                if !trimmed.is_empty() && !candidates.iter().any(|x| x == trimmed) {
                    candidates.push(trimmed.to_string());
                }
            }
        }
        candidates
    }

    /// Queries Sophia III SQLite (`asi_arch_memory.db`) using the full 6-tuple `SophiaMissionKey`
    /// to check whether this exact `(package_digest, checkpoint_or_state_hash, property_id,
    /// object_type_binding_hash, seed_corpus_digest, tool_policy_version)` is negatively cached
    /// and NOT marked `STALE` in `sophia_episode_provenance`.
    pub fn is_sophia_mission_negative_cached(&self, key: &SophiaMissionKey) -> bool {
        let key_hash = key.compute_hash();
        let digest = key.package_digest.trim();
        self.is_sophia_negative_cached(&key_hash, if digest.is_empty() { key.property_id.trim() } else { digest })
    }

    /// Queries Sophia III SQLite (`asi_arch_memory.db`) in `< 1 ms` to determine whether a topology/invariant
    /// has already been refuted and marked in `negative_cache` (for the matching `package_digest` and non-STALE provenance).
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
        let py_script = format_python_with_sqlite_wal(
            r#"
import json, re, sys
p = json.loads(sys.argv[1])
hit = False
errors = []
req_arg = str(p.get("digest_or_inv") or "").strip()
for dbp in p["db_paths"]:
    try:
        conn = _shadow_sqlite_connect(dbp, timeout=5)
        cur = conn.cursor()
        tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "sophia_episodes" not in tables:
            conn.close()
            continue
        cols = {r[1] for r in cur.execute("PRAGMA table_info(sophia_episodes)").fetchall()}
        notes_col = "coalesce(e.notes, '')" if "notes" in cols else "''"
        has_prov = "sophia_episode_provenance" in tables
        if has_prov:
            rows = cur.execute(
                f"""SELECT e.invariant_id, {notes_col}, coalesce(pr.package_digest, ''), coalesce(pr.assertion_status, ''), coalesce(e.verdict, '')
                    FROM sophia_episodes e
                    LEFT JOIN sophia_episode_provenance pr ON e.episode_id = pr.episode_id
                    WHERE e.topology_hash = ?
                      AND (coalesce(e.negative_cache, 0) = 1 OR e.verdict = 'dead_end_refuted')
                      AND coalesce(e.verdict, '') != 'superseded_by_upgrade'
                      AND coalesce(pr.assertion_status, '') != 'STALE'""",
                (p["topology_hash"],),
            ).fetchall()
        else:
            rows = cur.execute(
                f"""SELECT e.invariant_id, {notes_col}, '', '', coalesce(e.verdict, '')
                    FROM sophia_episodes e
                    WHERE e.topology_hash = ?
                      AND (coalesce(e.negative_cache, 0) = 1 OR e.verdict = 'dead_end_refuted')
                      AND coalesce(e.verdict, '') != 'superseded_by_upgrade'""",
                (p["topology_hash"],),
            ).fetchall()
        conn.close()
        for inv_id, notes, prov_dig, prov_status, _verd in rows:
            if prov_status == "STALE":
                continue
            if not req_arg:
                hit = True
                break
            m = re.search(r"pkg_digest=([^\s]+)", str(notes or ""))
            stored_digest = str(prov_dig or "").strip() or (m.group(1).strip() if m else "")
            if req_arg.startswith("0x"):
                if not stored_digest or stored_digest == req_arg:
                    hit = True
                    break
            elif inv_id == req_arg:
                hit = True
                break
        if hit:
            break
    except Exception as exc:
        errors.append(f"{dbp}: {exc}")
print(json.dumps({"hit": hit, "errors": errors}))
"#,
        );
        match std::process::Command::new(&py_bin)
            .args(["-c", &py_script, &payload.to_string()])
            .output()
        {
            Ok(out) if out.status.success() => {
                let stdout = String::from_utf8_lossy(&out.stdout);
                if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
                    if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                        if let Some(errs) = val.get("errors").and_then(|v| v.as_array()) {
                            if !errs.is_empty() {
                                eprintln!("[SOPHIA-SQLITE] negative_cache lookup errors: {:?}", errs);
                            }
                        }
                        return val.get("hit").and_then(|v| v.as_bool()).unwrap_or(false);
                    }
                }
            }
            Ok(out) => {
                eprintln!(
                    "[SOPHIA-SQLITE] negative_cache lookup exited {}: {}",
                    out.status,
                    String::from_utf8_lossy(&out.stderr).trim()
                );
            }
            Err(e) => {
                eprintln!("[SOPHIA-SQLITE] failed to spawn negative_cache lookup: {}", e);
            }
        }
        false
    }

    /// Executes a single bounded live Cypher subprocess query against Kùzu L2 (no heuristic
    /// fallback) so `kuzu_cache::KuzuHintCache` can distinguish fresh live L2 reads from
    /// lock-contention / timeout errors (`LockedDegraded` with 30s backoff).
    pub fn query_kuzu_w1_w10_live_subprocess_only(
        &self,
        module: &str,
        function: &str,
    ) -> Result<Vec<String>, String> {
        let db_path = self.resolve_kuzu_l2_db_path();
        if !db_path.exists() {
            return Err(format!("kuzu_db_not_found:{}", db_path.display()));
        }
        let fn_escaped = function.replace('\'', "");
        let mod_escaped = module.replace('\'', "");
        let is_l2_schema = db_path
            .file_name()
            .and_then(|n| n.to_str())
            .is_some_and(|n| n.eq_ignore_ascii_case("kuzu_l2_db"));
        let cypher = if is_l2_schema {
            format!(
                "MATCH (f:Function)-[r]->(t) \
                 WHERE f.name CONTAINS '{}' OR f.module CONTAINS '{}' OR f.id CONTAINS '{}' \
                 RETURN DISTINCT label(r) AS rel, coalesce(f.name, '') AS fn_name, \
                        coalesce(f.module, '') AS mod_name LIMIT 128",
                fn_escaped, mod_escaped, mod_escaped
            )
        } else {
            format!(
                "MATCH (f:FunctionNode)-[r]->(t) \
                 WHERE f.function_name CONTAINS '{}' OR f.module_name CONTAINS '{}' OR f.id CONTAINS '{}' \
                 RETURN DISTINCT label(r) AS rel, coalesce(f.function_name, '') AS fn_name, \
                        coalesce(f.module_name, '') AS mod_name LIMIT 128",
                fn_escaped, mod_escaped, mod_escaped
            )
        };
        let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg(&script_path)
            .arg("--db-path")
            .arg(&db_path)
            .arg("--query")
            .arg(&cypher);
        let out = run_command_with_timeout(cmd, Self::kuzu_query_timeout())?;
        if !out.status.success() {
            let stderr = String::from_utf8_lossy(&out.stderr).trim().to_string();
            return Err(format!(
                "kuzu_subprocess_exit_{}:{}",
                out.status,
                stderr.chars().take(180).collect::<String>()
            ));
        }
        let mut hints = Vec::new();
        let stdout = String::from_utf8_lossy(&out.stdout);
        if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                if let Some(err_msg) = val.get("error").and_then(|e| e.as_str()) {
                    if !err_msg.trim().is_empty() {
                        return Err(format!("kuzu_query_error:{}", err_msg.trim()));
                    }
                }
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
        Ok(hints)
    }

    /// Queries Kùzu L2 (`SHADOW_KUZU_L2_DB_PATH` -> `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db`
    /// -> `data/memory/kuzu_l2_db` -> fallback `data/memory/kuzu_db`) for W1..W10 structural predicates
    /// with a bounded subprocess timeout (default 15s) so a locked Kùzu DB can NEVER hang the daemon.
    ///
    /// Strictly honest (Zero-Fake): NEVER fabricates W1..W10 Cypher predicates from function-name
    /// substrings when Kùzu L2 is unavailable or returns no matching edges.
    pub fn query_kuzu_w1_w10_structural_hints(&self, module: &str, function: &str) -> Vec<String> {
        let mut hints = match self.query_kuzu_w1_w10_live_subprocess_only(module, function) {
            Ok(h) => h,
            Err(err) => {
                eprintln!("[KUZU-L2] Live query degraded: {}", err);
                Vec::new()
            }
        };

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
        let fallback_cognee_env = resolve_shadow_data_root()
            .join("memory")
            .join("cognee_feedback.json");
        if self.config.cognee_feedback_path.exists() {
            json_paths.push(self.config.cognee_feedback_path.clone());
        } else if is_default_workspace {
            for cand in [
                PathBuf::from("data/memory/cognee_feedback.json"),
                fallback_cognee_env,
                PathBuf::from("/srv/shadow/data/memory/cognee_feedback.json"),
                PathBuf::from("/mnt/disks/shadow-data/Shadow1/data/memory/cognee_feedback.json"),
            ] {
                if cand.exists() && !json_paths.iter().any(|x| x == &cand) {
                    json_paths.push(cand);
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
            let py_script = format_python_with_sqlite_wal(
                r#"
import json, os, re, sys
p = json.loads(sys.argv[1])
target_counts = {}
target_penalties = {}
refuted = []
refuted_digests = {}
arm_stats = {}
arm_penalties = {}
ep_loaded = 0
ev_loaded = 0
errors = []
seen = set()
for dbp in p["db_paths"]:
    rp = os.path.realpath(dbp)
    if rp in seen or not os.path.exists(rp):
        continue
    seen.add(rp)
    try:
        conn = _shadow_sqlite_connect(rp, timeout=5)
        cur = conn.cursor()
        tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "sophia_episodes" in tables:
            cols = {r[1] for r in cur.execute("PRAGMA table_info(sophia_episodes)").fetchall()}
            neg_col = "coalesce(e.negative_cache, 0)" if "negative_cache" in cols else "0"
            cot_col = "coalesce(e.cot_trajectory, '')" if "cot_trajectory" in cols else "''"
            notes_col = "coalesce(e.notes, '')" if "notes" in cols else "''"
            has_prov = "sophia_episode_provenance" in tables
            # Always load ALL active (non-STALE, non-superseded) negative-cached topologies
            if has_prov:
                ref_rows = cur.execute(
                    f"""SELECT e.topology_hash, {notes_col}, coalesce(pr.package_digest, '')
                        FROM sophia_episodes e
                        LEFT JOIN sophia_episode_provenance pr ON e.episode_id = pr.episode_id
                        WHERE (coalesce({neg_col}, 0) = 1 OR e.verdict = 'dead_end_refuted')
                          AND coalesce(e.verdict, '') != 'superseded_by_upgrade'
                          AND coalesce(pr.assertion_status, '') != 'STALE'"""
                ).fetchall()
            else:
                ref_rows = cur.execute(
                    f"""SELECT e.topology_hash, {notes_col}, ''
                        FROM sophia_episodes e
                        WHERE (coalesce({neg_col}, 0) = 1 OR e.verdict = 'dead_end_refuted')
                          AND coalesce(e.verdict, '') != 'superseded_by_upgrade'"""
                ).fetchall()
            for r_topo, r_notes, pr_dig in ref_rows:
                if r_topo:
                    t_s = str(r_topo)
                    refuted.append(t_s)
                    d_clean = str(pr_dig or "").strip()
                    if not d_clean:
                        m = re.search(r"pkg_digest=([^\s]+)", str(r_notes or ""))
                        if m:
                            d_clean = m.group(1).strip()
                    if d_clean:
                        refuted_digests[t_s] = d_clean
            rows = cur.execute(
                f"SELECT e.topology_hash, e.invariant_id, e.target_descriptor, e.verdict, e.confidence, {neg_col}, {cot_col} FROM sophia_episodes e ORDER BY e.rowid DESC LIMIT 500"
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
                    if v_str == "superseded_by_upgrade" or v_str == "TECHNICAL_WITNESS_SUB_THRESHOLD":
                        pass
                    elif int(neg or 0) == 1 or "REJECTED" in v_str.upper() or "CONTRADICTED" in v_str.upper() or v_str == "dead_end_refuted":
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
                    arm_stats[a_str] = [pulls + 1, rew + max(0.0, min(1.0, c_val))]
        if "cognee_telemetry_events" in tables:
            rows = cur.execute(
                "SELECT tool_name, solver_family, pattern_code, property_status, is_false_positive FROM cognee_telemetry_events ORDER BY rowid DESC LIMIT 250"
            ).fetchall()
            ev_loaded += len(rows)
            for tool_n, solv_f, pat_c, prop_s, is_fp in rows:
                t_str = str(tool_n or solv_f or "").strip()
                p_str = str(pat_c or "").strip()
                ps_str = str(prop_s or "").strip().upper()
                fp_flag = ps_str != "TECHNICAL_WITNESS_SUB_THRESHOLD" and (
                    int(is_fp or 0) == 1 or "CONTRADICTED" in ps_str or "REJECTED" in ps_str or "HARNESS_TYPE_BLOCK" in ps_str
                )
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
    except Exception as exc:
        errors.append(f"{rp}: {exc}")
print(json.dumps({
    "target_counts": target_counts,
    "target_penalties": target_penalties,
    "refuted": list(set(refuted)),
    "refuted_digests": refuted_digests,
    "arm_stats": arm_stats,
    "arm_penalties": arm_penalties,
    "ep_loaded": ep_loaded,
    "ev_loaded": ev_loaded,
    "errors": errors,
}))
"#,
            );
            match std::process::Command::new(&py_bin)
                .args(["-c", &py_script, &payload.to_string()])
                .output()
            {
                Ok(out) if out.status.success() => {
                    let stdout = String::from_utf8_lossy(&out.stdout);
                    if let Some(last) = stdout.lines().rev().find(|l| l.trim().starts_with('{')) {
                        if let Ok(val) = serde_json::from_str::<serde_json::Value>(last) {
                            if let Some(errs) = val.get("errors").and_then(|v| v.as_array()) {
                                if !errs.is_empty() {
                                    eprintln!("[SOPHIA-SQLITE] load_persisted_feedback_state errors: {:?}", errs);
                                }
                            }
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
                Ok(out) => {
                    eprintln!(
                        "[SOPHIA-SQLITE] load_persisted_feedback_state exited {}: {}",
                        out.status,
                        String::from_utf8_lossy(&out.stderr).trim()
                    );
                }
                Err(e) => {
                    eprintln!("[SOPHIA-SQLITE] failed to spawn feedback loader: {}", e);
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

        let target_path = ipc_dir.join(format!("movy_control_{}.json", target_name));
        let existing_doc: Option<serde_json::Map<String, serde_json::Value>> =
            std::fs::read_to_string(&target_path)
                .ok()
                .and_then(|raw| serde_json::from_str::<serde_json::Value>(&raw).ok())
                .and_then(|v| v.as_object().cloned());

        let effective_checkpoint = if !env_is_truthy("SHADOW_ALLOW_LEGACY_CHECKPOINT")
            && (seed.checkpoint == 0 || seed.checkpoint == 339_738_000)
        {
            crate::framework_adapters::UnifiedFrameworkController::DEFAULT_MAINNET_CHECKPOINT
        } else {
            seed.checkpoint
        };

        let mut merged_ptb_commands: Vec<String> = seed.ptb_commands.clone();
        let mut merged_kuzu_hints: Vec<String> = kuzu_hints.to_vec();
        if let Some(ref prev) = existing_doc {
            if let Some(prev_scores) = prev.get("function_scores").and_then(|v| v.as_object()) {
                for (k, v) in prev_scores {
                    if let Some(sc) = v.as_u64() {
                        let entry = function_scores.entry(k.clone()).or_insert(0);
                        *entry = (*entry).max(sc);
                    }
                }
            }
            if let Some(arr) = prev.get("ptb_commands").and_then(|v| v.as_array()) {
                for item in arr {
                    if let Some(s) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                        if !merged_ptb_commands.iter().any(|x| x == s) {
                            merged_ptb_commands.push(s.to_string());
                        }
                    }
                }
            }
            if let Some(arr) = prev.get("kuzu_hints").and_then(|v| v.as_array()) {
                for item in arr {
                    if let Some(s) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                        if !merged_kuzu_hints.iter().any(|x| x == s) {
                            merged_kuzu_hints.push(s.to_string());
                        }
                    }
                }
            }
            if let Some(arr) = prev.get("magic_numbers").and_then(|v| v.as_array()) {
                for item in arr {
                    let tok = item
                        .as_str()
                        .map(|s| s.trim().to_string())
                        .or_else(|| item.as_u64().map(|n| n.to_string()));
                    if let Some(s) = tok.filter(|s| !s.is_empty()) {
                        if !effective_magic_numbers.iter().any(|x| x == &s) {
                            effective_magic_numbers.push(s);
                        }
                    }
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
            "checkpoint": effective_checkpoint,
            "ptb_commands": merged_ptb_commands,
            "kuzu_hints": merged_kuzu_hints,
            "magic_numbers": effective_magic_numbers,
            "single_target_priority": true,
        })];

        let now_ms = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_millis() as u64)
            .unwrap_or(0);

        let mut payload = serde_json::json!({
            "schema_version": "shadow-movy-ipc-v1",
            "target_name": target_name,
            "target_protocol": seed.target_protocol,
            "target_module": seed.target_module,
            "target_function": seed.target_function,
            "package_digest": seed.package_digest,
            "checkpoint": effective_checkpoint,
            "defect_triple_id": seed.defect_triple_id,
            "selected_arm": selected_arm,
            "single_target_priority": true,
            "ptb_commands": merged_ptb_commands,
            "kuzu_hints": merged_kuzu_hints,
            "mission_score": (effective_mission_score * 10000.0).round() / 10000.0,
            "ucb1_score": (arm_ucb1_score * 10000.0).round() / 10000.0,
            "cognee_penalty": (cognee_penalty * 10000.0).round() / 10000.0,
            "neo4j_visits": neo4j_visits,
            "neo4j_ucb1": (neo4j_ucb1 * 10000.0).round() / 10000.0,
            "kuzu_hints_count": merged_kuzu_hints.len(),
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

        if let Some(payload_obj) = payload.as_object_mut() {
            const PRESERVED_PKG14_PKG16_KEYS: &[&str] = &[
                "invariants",
                "auto_combos",
                "extra_oracle_source",
                "grounded_smt_files",
                "non_triplet_mode",
                "flash_venue",
                "pyth_vaa_prefix",
                "pyth_feed_telemetry",
                "pyth_feed_status",
                "pyth_feed_ids",
                "pyth_freshness_epoch_ms",
                "oracle_mutation_generation",
                "mutated_invariant_family",
                "mutated_predicates",
                "asi_arch_fitness",
                "four_maps_snapshot_sha256",
                "nonlinear_metrics",
                "nonlinear_boost_factor",
                "nonlinear_loop_centrality",
            ];
            if let Some(ref prev) = existing_doc {
                for key in PRESERVED_PKG14_PKG16_KEYS {
                    if let Some(val) = prev.get(*key) {
                        if !val.is_null() {
                            payload_obj.insert((*key).to_string(), val.clone());
                        }
                    }
                }
                // F-54: Keep top-level `nonlinear_boost_factor` / `nonlinear_loop_centrality` and
                // nested `nonlinear_metrics` mutually consistent across IPC merges.
                if let Some(nm_obj) = payload_obj
                    .get("nonlinear_metrics")
                    .and_then(|v| v.as_object())
                    .cloned()
                {
                    if !payload_obj.contains_key("nonlinear_boost_factor") {
                        if let Some(bf) = nm_obj.get("nonlinear_boost_factor").filter(|v| !v.is_null()) {
                            payload_obj.insert("nonlinear_boost_factor".to_string(), bf.clone());
                        }
                    }
                    if !payload_obj.contains_key("nonlinear_loop_centrality") {
                        if let Some(lc) = nm_obj.get("nonlinear_loop_centrality").filter(|v| !v.is_null()) {
                            payload_obj.insert("nonlinear_loop_centrality".to_string(), lc.clone());
                        }
                    }
                } else if payload_obj.contains_key("nonlinear_boost_factor")
                    || payload_obj.contains_key("nonlinear_loop_centrality")
                {
                    let mut nm = serde_json::Map::new();
                    if let Some(bf) = payload_obj.get("nonlinear_boost_factor").cloned() {
                        nm.insert("nonlinear_boost_factor".to_string(), bf);
                    }
                    if let Some(lc) = payload_obj.get("nonlinear_loop_centrality").cloned() {
                        nm.insert("nonlinear_loop_centrality".to_string(), lc);
                    }
                    payload_obj.insert("nonlinear_metrics".to_string(), serde_json::Value::Object(nm));
                }
            }
            let field_is_empty = |obj: &serde_json::Map<String, serde_json::Value>, k: &str| -> bool {
                match obj.get(k) {
                    None | Some(serde_json::Value::Null) => true,
                    Some(serde_json::Value::String(s)) => s.trim().is_empty(),
                    _ => false,
                }
            };
            if field_is_empty(payload_obj, "flash_venue") {
                if let Some(fv) = crate::vm_execution_bridge::VmExecutionBridge::derive_flash_wrapper_for_target(target_name) {
                    payload_obj.insert("flash_venue".to_string(), serde_json::Value::String(fv));
                }
            }
            // PKG-20A: Strip any invalid <128-hex-char dummy VAA (such as 8-byte `504e415501000000`)
            // and propagate structured `pyth_feed_status`, `pyth_feed_ids`, `pyth_freshness_epoch_ms`,
            // and `pyth_feed_telemetry`.
            if let Some(existing_vaa) = payload_obj
                .get("pyth_vaa_prefix")
                .and_then(|v| v.as_str())
                .map(str::to_string)
            {
                if !PythFeedTelemetry::is_valid_signed_vaa_hex(&existing_vaa) {
                    payload_obj.remove("pyth_vaa_prefix");
                }
            }
            if field_is_empty(payload_obj, "pyth_vaa_prefix") {
                if let Some(vaa) = crate::vm_execution_bridge::VmExecutionBridge::derive_pyth_vaa_prefix_for_target(target_name) {
                    if PythFeedTelemetry::is_valid_signed_vaa_hex(&vaa) {
                        payload_obj.insert("pyth_vaa_prefix".to_string(), serde_json::Value::String(vaa));
                    }
                }
            }
            let existing_doc_val = existing_doc.as_ref().map(|m| serde_json::Value::Object(m.clone()));
            let pyth_tel = PythFeedTelemetry::resolve_from_ipc_or_env(
                &ipc_dir,
                existing_doc_val.as_ref(),
                effective_checkpoint,
            );
            payload_obj.insert(
                "pyth_feed_status".to_string(),
                serde_json::Value::String(pyth_tel.status.clone()),
            );
            payload_obj.insert(
                "pyth_feed_ids".to_string(),
                serde_json::json!(pyth_tel.feed_ids),
            );
            payload_obj.insert(
                "pyth_freshness_epoch_ms".to_string(),
                serde_json::json!(pyth_tel.freshness_epoch_ms),
            );
            let mut pyth_tel_val = serde_json::to_value(&pyth_tel).unwrap_or_else(|_| serde_json::json!({}));
            if pyth_tel.is_price_usable() {
                if let serde_json::Value::Object(ref mut pm) = pyth_tel_val {
                    let obj_id = std::fs::read_to_string(ipc_dir.join("pyth_feed_telemetry.json"))
                        .ok()
                        .and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok())
                        .and_then(|d| {
                            d.get("onchain_object_id")
                                .or_else(|| d.get("price_info_object_id"))
                                .and_then(|v| v.as_str())
                                .map(str::to_owned)
                        })
                        .or_else(|| {
                            existing_doc_val
                                .as_ref()
                                .and_then(|d| d.get("pyth_feed_telemetry"))
                                .and_then(|d| d.get("onchain_object_id").or_else(|| d.get("price_info_object_id")))
                                .and_then(|v| v.as_str())
                                .map(str::to_owned)
                        });
                    if let Some(oid) = obj_id {
                        pm.insert("onchain_object_id".to_string(), serde_json::Value::String(oid));
                    }
                }
            }
            payload_obj.insert("pyth_feed_telemetry".to_string(), pyth_tel_val);
            if field_is_empty(payload_obj, "extra_oracle_source") {
                let oracle_candidates = [
                    ipc_dir.join("oracles").join(format!("shadow_oracle_{}.move", target_name)),
                    PathBuf::from(format!("/dev/shm/shadow_ipc/oracles/shadow_oracle_{}.move", target_name)),
                ];
                if let Some(found) = oracle_candidates.into_iter().find(|p| p.is_file()) {
                    payload_obj.insert(
                        "extra_oracle_source".to_string(),
                        serde_json::Value::String(found.display().to_string()),
                    );
                }
            }
        }
        let raw_json = serde_json::to_string_pretty(&payload)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;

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

            let data_parent = resolve_movy_runs_dir();
            let live_out_dir = data_parent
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

    /// Atomically updates `movy_control_<target_name>.json` with adaptive zero-crash invariant
    /// mutation metadata (`oracle_mutation_generation`, `mutated_invariant_family`,
    /// `zero_crash_cycles`, `mutated_predicates`) and additively appends new predicates into `invariants` (`PKG-20A`).
    pub fn record_adaptive_invariant_mutation(
        &self,
        target_name: &str,
        mutation: &crate::invariant_synthesizer::AdaptiveInvariantMutationState,
    ) -> std::io::Result<PathBuf> {
        let ipc_dir = self.effective_ipc_dir();
        std::fs::create_dir_all(&ipc_dir)?;
        let target_path = ipc_dir.join(format!("movy_control_{}.json", target_name));
        let mut doc = std::fs::read_to_string(&target_path)
            .ok()
            .and_then(|raw| serde_json::from_str::<serde_json::Value>(&raw).ok())
            .filter(|v| v.is_object())
            .unwrap_or_else(|| serde_json::json!({"target_name": target_name}));

        if let Some(obj) = doc.as_object_mut() {
            obj.insert(
                "oracle_mutation_generation".to_string(),
                serde_json::json!(mutation.oracle_mutation_generation),
            );
            obj.insert(
                "mutated_invariant_family".to_string(),
                serde_json::Value::String(mutation.active_family.as_str().to_string()),
            );
            obj.insert(
                "zero_crash_cycles".to_string(),
                serde_json::json!(mutation.zero_crash_cycles),
            );
            obj.insert(
                "mutated_predicates".to_string(),
                serde_json::json!(mutation.mutated_predicates),
            );
            let mut inv_list: Vec<serde_json::Value> = obj
                .get("invariants")
                .and_then(|v| v.as_array())
                .cloned()
                .unwrap_or_default();
            for pred in &mutation.mutated_predicates {
                let already = inv_list.iter().any(|item| {
                    item.as_str() == Some(pred.as_str())
                        || item.get("id").and_then(|x| x.as_str()) == Some(pred.as_str())
                });
                if !already {
                    inv_list.push(serde_json::json!({
                        "id": pred,
                        "family": mutation.active_family.as_str(),
                        "mutation_generation": mutation.oracle_mutation_generation,
                        "source": "adaptive_zero_crash_mutation"
                    }));
                }
            }
            obj.insert("invariants".to_string(), serde_json::Value::Array(inv_list));
        }

        let raw_json = serde_json::to_string_pretty(&doc)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
        let tmp_path = ipc_dir.join(format!("movy_control_{}.json.tmp", target_name));
        std::fs::write(&tmp_path, &raw_json)?;
        std::fs::rename(&tmp_path, &target_path)?;
        Ok(target_path)
    }

    /// Stamps explicit Kùzu read outcome (`FreshIndex`, `CachedL2`, `IndexUnavailableFailClosed`,
    /// `StructuralFallbackIncomplete`, `LockedDegraded`) and `kuzu_index_complete` into
    /// `movy_control_<target_name>.json` so `FreshIndex(empty)` is never conflated with
    /// `IndexUnavailableFailClosed` (`PKG-21A` Blindreview #1).
    pub fn stamp_kuzu_read_outcome_in_control(
        &self,
        target_name: &str,
        outcome: crate::kuzu_cache::KuzuReadOutcome,
        source_detail: &str,
    ) -> std::io::Result<PathBuf> {
        let ipc_dir = self.effective_ipc_dir();
        std::fs::create_dir_all(&ipc_dir)?;
        let target_path = ipc_dir.join(format!("movy_control_{}.json", target_name));
        let mut doc = std::fs::read_to_string(&target_path)
            .ok()
            .and_then(|raw| serde_json::from_str::<serde_json::Value>(&raw).ok())
            .filter(|v| v.is_object())
            .unwrap_or_else(|| serde_json::json!({"target_name": target_name}));

        if let Some(obj) = doc.as_object_mut() {
            obj.insert(
                "kuzu_read_outcome".to_string(),
                serde_json::Value::String(outcome.as_str().to_string()),
            );
            obj.insert(
                "kuzu_index_complete".to_string(),
                serde_json::Value::Bool(outcome.is_complete_index()),
            );
            obj.insert(
                "kuzu_source_detail".to_string(),
                serde_json::Value::String(source_detail.to_string()),
            );
        }

        let raw_json = serde_json::to_string_pretty(&doc)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
        let tmp_path = ipc_dir.join(format!("movy_control_{}.json.tmp", target_name));
        std::fs::write(&tmp_path, &raw_json)?;
        std::fs::rename(&tmp_path, &target_path)?;
        Ok(target_path)
    }

    /// Reads real (non-mock) `auto_combos` published by Python L0–L9 cognition into
    /// `<ipc_dir>/movy_control_*.json` so Cycle 1 cross-protocol PTB synthesis can emit
    /// concrete multi-protocol seeds immediately even before Neo4j accumulates new combos (`PKG-21A`).
    pub fn load_ipc_auto_combo_candidates(ipc_dir: &Path) -> Vec<crate::dual_graph::AutoComboCandidate> {
        let mut out = Vec::new();
        let Ok(entries) = std::fs::read_dir(ipc_dir) else {
            return out;
        };
        for entry in entries.flatten() {
            let path = entry.path();
            let fname = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
            if !fname.starts_with("movy_control_") || !fname.ends_with(".json") {
                continue;
            }
            let Ok(raw) = std::fs::read_to_string(&path) else {
                continue;
            };
            let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
                continue;
            };
            let Some(arr) = val.get("auto_combos").and_then(|v| v.as_array()) else {
                continue;
            };
            for item in arr {
                let prod = item
                    .get("producer_id")
                    .or_else(|| item.get("producer"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .trim();
                let prop = item
                    .get("propagator_id")
                    .or_else(|| item.get("propagator"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .trim();
                let mon = item
                    .get("monetizer_id")
                    .or_else(|| item.get("monetizer"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .trim();
                if prod.is_empty() || prop.is_empty() || mon.is_empty() {
                    continue;
                }
                let combined_lc = format!("{} {} {}", prod, prop, mon).to_ascii_lowercase();
                if combined_lc.contains("mock")
                    || combined_lc.contains("canary")
                    || combined_lc.contains("defensive_audit")
                {
                    continue;
                }
                let prio = item
                    .get("priority_hint")
                    .or_else(|| item.get("score"))
                    .and_then(|v| v.as_f64())
                    .filter(|v| v.is_finite())
                    .unwrap_or(0.80)
                    .clamp(0.10, 1.0);
                let evidence: Vec<String> = item
                    .get("seed_evidence")
                    .and_then(|v| v.as_array())
                    .map(|e| {
                        e.iter()
                            .filter_map(|x| x.as_str().map(|s| s.to_string()))
                            .collect()
                    })
                    .unwrap_or_else(|| vec![format!("ipc:{}", fname)]);
                out.push(crate::dual_graph::AutoComboCandidate {
                    producer_id: prod.to_string(),
                    propagator_id: prop.to_string(),
                    monetizer_id: mon.to_string(),
                    seed_evidence: evidence,
                    priority_hint: prio,
                });
                if out.len() >= 32 {
                    return out;
                }
            }
        }
        out
    }
}

/// Canonical Pyth price feed telemetry propagated across IPC & daemon UCB/planning (`PKG-20A`/`PKG-21A`/`PKG-22A`).
/// Ensures `"AUTH_REQUIRED_401"` / `"PYTH_TELEMETRY_MISSING"` / placeholder / unverified VAAs
/// NEVER count as usable live prices (`F-D`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct PythFeedTelemetry {
    /// One of `"AUTH_REQUIRED_401"` | `"PYTH_TELEMETRY_MISSING"` | `"ONCHAIN_CHECKPOINT_341905794"` | `"HERMES_VERIFIED_VAA"`
    pub status: String,
    #[serde(default)]
    pub feed_ids: Vec<String>,
    #[serde(default)]
    pub freshness_epoch_ms: u64,
    #[serde(default)]
    pub checkpoint: u64,
    #[serde(default)]
    pub vaa_verified: bool,
    #[serde(default)]
    pub hermes_ready_only: bool,
    #[serde(default)]
    pub vaa_hex: Option<String>,
    #[serde(default)]
    pub observed_price_usd: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub onchain_object_id: Option<String>,
}

impl PythFeedTelemetry {
    pub const STATUS_AUTH_REQUIRED_401: &'static str = "AUTH_REQUIRED_401";
    pub const STATUS_TELEMETRY_MISSING: &'static str = "PYTH_TELEMETRY_MISSING";
    pub const STATUS_ONCHAIN_CP_341905794: &'static str = "ONCHAIN_CHECKPOINT_341905794";
    pub const STATUS_HERMES_VERIFIED_VAA: &'static str = "HERMES_VERIFIED_VAA";

    /// Verified Sui Mainnet Pyth PriceInfoObject feed IDs at checkpoint 341905794 (Zero-Mock: only verified on-chain objects).
    pub const CANONICAL_ONCHAIN_FEED_IDS: &'static [&'static str] = &[
        "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37", // SUI/USD
        "0x5dec622733a204ca27f5a90d8c2ced4531aa40d40e392dde5544144c1f5258d7", // USDC/USD (legacy)
        "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab", // USDC/USD (149B BCS)
        "0x35e5c78223d8b10b6a55f2e174b1a02c22e3c3c94878f80e6289f5b7e5f23d8d", // BTC/USD
        "0x50c67b3fd221689f15f9c337489c87883b9d0c14b249b96f5e503b354b7a9962", // ETH/USD
    ];

    /// Structural layout only; cryptographic signature verification is separate.
    pub fn is_valid_signed_vaa_hex(raw: &str) -> bool {
        let cleaned = raw.trim().strip_prefix("0x")
            .or_else(|| raw.trim().strip_prefix("0X"))
            .unwrap_or(raw.trim());
        if cleaned.len() % 2 != 0 { return false; }
        let Some(bytes) = (0..cleaned.len()).step_by(2)
            .map(|i| u8::from_str_radix(&cleaned[i..i + 2], 16).ok())
            .collect::<Option<Vec<_>>>() else { return false; };
        fn wormhole_v1(bytes: &[u8]) -> bool {
            if bytes.len() < 6 || bytes[0] != 1 || bytes[5] == 0 { return false; }
            let signatures_end = 6 + bytes[5] as usize * 66;
            bytes.len() >= signatures_end + 51
                && bytes[6..signatures_end].iter().any(|byte| *byte != 0)
        }
        if bytes.starts_with(b"PNAU") {
            bytes.len() >= 130 && bytes[4] >= 1
                && bytes[6..].iter().enumerate().any(|(offset, byte)| {
                    *byte == 1 && wormhole_v1(&bytes[6 + offset..])
                })
        } else { wormhole_v1(&bytes) }
    }

    /// Returns `true` ONLY when prices are backed by actual observed evidence (`F-D`):
    /// - `HERMES_VERIFIED_VAA`: requires `vaa_verified == true`, `!hermes_ready_only`, non-empty `feed_ids`,
    ///   `freshness_epoch_ms > 0`, AND structurally valid signed `vaa_hex`.
    /// - `ONCHAIN_CHECKPOINT_341905794`: requires `checkpoint >= 341_905_794`, non-empty `feed_ids`,
    ///   `freshness_epoch_ms > 0`, an on-chain object ID, positive observed price and `!hermes_ready_only`.
    /// NEVER returns `true` for `"AUTH_REQUIRED_401"`, `"PYTH_TELEMETRY_MISSING"`, or metadata-only claims!
    pub fn is_price_usable(&self) -> bool {
        match self.status.as_str() {
            Self::STATUS_HERMES_VERIFIED_VAA => {
                let has_signed_vaa = self
                    .vaa_hex
                    .as_deref()
                    .is_some_and(Self::is_valid_signed_vaa_hex);
                self.vaa_verified
                    && !self.hermes_ready_only
                    && !self.feed_ids.is_empty()
                    && self.freshness_epoch_ms > 0
                    && has_signed_vaa
            }
            Self::STATUS_ONCHAIN_CP_341905794 => {
                self.checkpoint >= 341_905_794
                    && !self.feed_ids.is_empty()
                    && self.freshness_epoch_ms > 0
                    && !self.hermes_ready_only
                    && self.observed_price_usd.is_some_and(|p| p.is_finite() && p > 0.0)
            }
            "ONCHAIN_PYTH_PRICE_INFO" => {
                self.checkpoint >= 341_905_794
                    && !self.feed_ids.is_empty()
                    && self.freshness_epoch_ms > 0
                    && !self.hermes_ready_only
                    && self.observed_price_usd.is_some_and(|p| p.is_finite() && p > 0.0)
            }
            _ => false,
        }
    }

    pub fn resolve_from_ipc_or_env(
        ipc_dir: &Path,
        existing_control: Option<&serde_json::Value>,
        checkpoint: u64,
    ) -> Self {
        let env_vaa = std::env::var("SHADOW_PYTH_VAA_HEX").ok().unwrap_or_default();
        if Self::is_valid_signed_vaa_hex(&env_vaa) {
            return Self {
                status: Self::STATUS_HERMES_VERIFIED_VAA.to_string(),
                feed_ids: Vec::new(),
                freshness_epoch_ms: 0,
                checkpoint,
                vaa_verified: true,
                hermes_ready_only: true,
                vaa_hex: Some(env_vaa.trim().to_string()),
                observed_price_usd: None,
                onchain_object_id: None,
            };
        }

        let existing_usable = existing_control
            .and_then(|d| d.get("pyth_feed_telemetry"))
            .filter(|c| {
                !matches!(
                    c.get("status").and_then(|v| v.as_str()).unwrap_or("").trim(),
                    "" | Self::STATUS_AUTH_REQUIRED_401 | Self::STATUS_TELEMETRY_MISSING
                )
            })
            .cloned();
        for candidate in [
            existing_usable,
            std::fs::read_to_string(ipc_dir.join("pyth_feed_telemetry.json"))
                .ok()
                .and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok()),
            std::fs::read_to_string(ipc_dir.join("pyth_vaa_cache.json"))
                .ok()
                .and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok()),
            existing_control.and_then(|d| d.get("pyth_feed_telemetry")).cloned(),
        ]
        .into_iter()
        .flatten()
        {
            let st = candidate
                .get("status")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim();
            let vaa_hex_str = candidate
                .get("vaa_hex")
                .or_else(|| candidate.get("pyth_vaa_prefix"))
                .and_then(|v| v.as_str())
                .map(str::trim)
                .unwrap_or("");
            let valid_vaa = Self::is_valid_signed_vaa_hex(vaa_hex_str);
            let observed_price_usd = candidate
                .get("observed_price_usd")
                .or_else(|| candidate.get("price_usd"))
                .and_then(|v| v.as_f64())
                .filter(|p| p.is_finite() && *p > 0.0);
            // F-D: NEVER inject 4 default feed_ids or a synthetic timestamp when absent in fixture!
            let feed_ids: Vec<String> = candidate
                .get("feed_ids")
                .map(|value| {
                    let values: Vec<&serde_json::Value> = match value {
                        serde_json::Value::Array(arr) => arr.iter().collect(),
                        serde_json::Value::Object(map) => map.values().collect(),
                        _ => Vec::new(),
                    };
                    let mut ids: Vec<String> = values
                        .into_iter()
                        .filter_map(|value| value.as_str().map(str::trim))
                        .filter(|id| !id.is_empty())
                        .map(str::to_owned)
                        .collect();
                    ids.sort_unstable();
                    ids.dedup();
                    ids
                })
                .unwrap_or_default();
            let freshness_epoch_ms = candidate
                .get("freshness_epoch_ms")
                .or_else(|| candidate.get("epoch_ms"))
                .and_then(|v| v.as_u64())
                .unwrap_or(0);
            let hermes_ready_only = candidate
                .get("hermes_ready_only")
                .and_then(|v| v.as_bool())
                .unwrap_or(false);
            let vaa_verified_flag = candidate
                .get("vaa_verified")
                .and_then(|v| v.as_bool())
                .unwrap_or(false);
            if st == Self::STATUS_HERMES_VERIFIED_VAA {
                // F-D: Reject bare `status: HERMES_VERIFIED_VAA, vaa_verified: true` lacking real
                // signed VAA, non-empty feed_ids, and freshness_epoch_ms > 0!
                let evidence_complete = vaa_verified_flag
                    && !feed_ids.is_empty()
                    && freshness_epoch_ms > 0
                    && valid_vaa;
                return Self {
                    status: Self::STATUS_HERMES_VERIFIED_VAA.to_string(),
                    feed_ids,
                    freshness_epoch_ms,
                    checkpoint: candidate.get("checkpoint").and_then(|v| v.as_u64()).unwrap_or(checkpoint),
                    vaa_verified: evidence_complete,
                    hermes_ready_only: !evidence_complete,
                    vaa_hex: if valid_vaa {
                        Some(vaa_hex_str.to_string())
                    } else {
                        None
                    },
                    observed_price_usd,
                    onchain_object_id: None,
                };
            }
            if st == Self::STATUS_AUTH_REQUIRED_401 {
                return Self {
                    status: Self::STATUS_AUTH_REQUIRED_401.to_string(),
                    feed_ids,
                    freshness_epoch_ms,
                    checkpoint: candidate.get("checkpoint").and_then(|v| v.as_u64()).unwrap_or(checkpoint),
                    vaa_verified: false,
                    hermes_ready_only: true,
                    vaa_hex: None,
                    observed_price_usd: None,
                    onchain_object_id: None,
                };
            }
            if st == Self::STATUS_ONCHAIN_CP_341905794 || st == "ONCHAIN_PYTH_PRICE_INFO" {
                let onchain_id = candidate.get("onchain_object_id")
                    .or_else(|| candidate.get("price_info_object_id"))
                    .and_then(|id| id.as_str())
                    .map(|id| id.trim().to_string())
                    .filter(|id| !id.is_empty());
                let object_id = onchain_id.is_some();
                return Self {
                    status: if object_id { st } else { Self::STATUS_TELEMETRY_MISSING }.to_string(),
                    feed_ids,
                    freshness_epoch_ms,
                    checkpoint: candidate.get("checkpoint").and_then(|v| v.as_u64()).unwrap_or(checkpoint),
                    vaa_verified: false,
                    hermes_ready_only,
                    vaa_hex: None,
                    observed_price_usd: if object_id { observed_price_usd } else { None },
                    onchain_object_id: onchain_id,
                };
            }
        }

        if let Ok(env_st) = std::env::var("SHADOW_PYTH_FEED_STATUS") {
            if env_st.trim().eq_ignore_ascii_case(Self::STATUS_AUTH_REQUIRED_401) {
                return Self {
                    status: Self::STATUS_AUTH_REQUIRED_401.to_string(),
                    feed_ids: Vec::new(),
                    freshness_epoch_ms: 0,
                    checkpoint,
                    vaa_verified: false,
                    hermes_ready_only: true,
                    vaa_hex: None,
                    observed_price_usd: None,
                    onchain_object_id: None,
                };
            }
        }

        // PKG-21A Blindreview #3 / PKG-22A F-D (STRICT FAIL-CLOSED):
        // When neither `pyth_feed_telemetry.json`, nor `pyth_feed_telemetry` in `movy_control_*.json`,
        // nor `pyth_vaa_cache.json`, nor a valid signed `SHADOW_PYTH_VAA_HEX` is present,
        // NEVER invent `ONCHAIN_CHECKPOINT_341905794` / `is_price_usable() == true`!
        Self {
            status: Self::STATUS_TELEMETRY_MISSING.to_string(),
            feed_ids: Vec::new(),
            freshness_epoch_ms: 0,
            checkpoint,
            vaa_verified: false,
            hermes_ready_only: true,
            vaa_hex: None,
            observed_price_usd: None,
            onchain_object_id: None,
        }
    }
}

/// Canonical preimage entry for a hydrated on-chain object inside `GrpcHydrationReceipt` (`F-C`,
/// 100% schema-identical to `external_frameworks/movy/crates/movy/src/sui/prepare.rs`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct HydratedObjectDigestEntry {
    pub object_id: String,
    pub version: u64,
    pub digest: String,
}

/// Cryptographic gRPC hydration receipt emitted by Movy (`PKG-20C`/`PKG-22C`: `output_latest/grpc_hydration_receipt.json`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct GrpcHydrationReceipt {
    pub checkpoint: u64,
    pub rpc_url: String,
    pub source_mode: String,
    pub hydrated_count: usize,
    pub requested_count: usize,
    pub hydration_digest_sha256: String,
    pub timestamp_utc: String,
    #[serde(default)]
    pub hydrated_objects: Vec<HydratedObjectDigestEntry>,
}

/// Computes the exact deterministic SHA-256 preimage matching `prepare.rs:248-269`:
/// `checkpoint={checkpoint}\nrpc_url={rpc_url}\n` + each lexicographically sorted
/// `{object_id}|{version}|{digest}\n` line, encoded as lowercase 64-hex (`F-C`).
pub fn compute_grpc_hydration_digest_sha256(
    checkpoint: u64,
    rpc_url: &str,
    hydrated_objects: &[HydratedObjectDigestEntry],
) -> String {
    let mut sorted: Vec<(&str, u64, &str)> = hydrated_objects
        .iter()
        .map(|e| (e.object_id.as_str(), e.version, e.digest.as_str()))
        .collect();
    sorted.sort();

    use sha2::Digest;
    let mut hasher = sha2::Sha256::new();
    let header = format!("checkpoint={}\nrpc_url={}\n", checkpoint, rpc_url);
    hasher.update(header.as_bytes());
    for (object_id, version, digest) in sorted {
        let line = format!("{}|{}|{}\n", object_id, version, digest);
        hasher.update(line.as_bytes());
    }
    format!("{:x}", hasher.finalize())
}

/// Result of verifying `output_latest/grpc_hydration_receipt.json` against the active fork checkpoint (`PKG-20A`/`PKG-22A`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HydrationReceiptVerification {
    pub present: bool,
    pub matched_checkpoint: bool,
    pub digest_valid: bool,
    pub source_mode: String,
    pub drift_warning: Option<String>,
    pub receipt: Option<GrpcHydrationReceipt>,
}

/// Reads and verifies `output_latest/grpc_hydration_receipt.json` against `expected_checkpoint` (`341905794`).
/// Recomputes `compute_grpc_hydration_digest_sha256(checkpoint, rpc_url, &hydrated_objects)` and rejects
/// any relabeled checkpoint, missing preimage (`hydrated_count > 0 && hydrated_objects.is_empty()`),
/// count mismatch, or digest tampering (`F-C`).
pub fn verify_grpc_hydration_receipt(
    output_latest_dir: &Path,
    expected_checkpoint: u64,
) -> HydrationReceiptVerification {
    let receipt_path = output_latest_dir.join("grpc_hydration_receipt.json");
    let raw = match std::fs::read_to_string(&receipt_path) {
        Ok(s) => s,
        Err(_) => {
            return HydrationReceiptVerification {
                present: false,
                matched_checkpoint: false,
                digest_valid: false,
                source_mode: "MISSING".to_string(),
                drift_warning: Some(format!(
                    "MISSING_GRPC_HYDRATION_RECEIPT: {} (expected_cp={})",
                    receipt_path.display(),
                    expected_checkpoint
                )),
                receipt: None,
            };
        }
    };
    let receipt = match serde_json::from_str::<GrpcHydrationReceipt>(&raw) {
        Ok(r) => r,
        Err(e) => {
            return HydrationReceiptVerification {
                present: true,
                matched_checkpoint: false,
                digest_valid: false,
                source_mode: "MALFORMED".to_string(),
                drift_warning: Some(format!(
                    "MALFORMED_GRPC_HYDRATION_RECEIPT: {} ({})",
                    receipt_path.display(),
                    e
                )),
                receipt: None,
            };
        }
    };

    let digest_clean = receipt.hydration_digest_sha256.trim();
    let digest_shape_ok = digest_clean.len() == 64
        && digest_clean.chars().all(|c| c.is_ascii_hexdigit())
        && !digest_clean.chars().all(|c| c == '0');
    let preimage_missing = receipt.hydrated_count > 0 && receipt.hydrated_objects.is_empty();
    let preimage_count_mismatch = receipt.hydrated_objects.len() != receipt.hydrated_count;
    let recomputed_digest = compute_grpc_hydration_digest_sha256(
        receipt.checkpoint,
        &receipt.rpc_url,
        &receipt.hydrated_objects,
    );
    let preimage_matches =
        !preimage_missing && !preimage_count_mismatch && digest_clean.eq_ignore_ascii_case(&recomputed_digest);

    let digest_valid = digest_shape_ok && preimage_matches;
    let matched_checkpoint = receipt.checkpoint == expected_checkpoint && digest_valid;
    let is_local_grpc = receipt.source_mode.eq_ignore_ascii_case("LOCAL_GRPC_HYDRATED");

    let mut warnings = Vec::new();
    if receipt.checkpoint != expected_checkpoint {
        warnings.push(format!(
            "CHECKPOINT_DRIFT(receipt_cp={} != fork_cp={})",
            receipt.checkpoint, expected_checkpoint
        ));
    }
    if !digest_shape_ok {
        warnings.push(format!("INVALID_HYDRATION_DIGEST({})", digest_clean));
    } else if preimage_missing {
        warnings.push(format!(
            "MISSING_HYDRATED_OBJECTS_PREIMAGE(hydrated_count={})",
            receipt.hydrated_count
        ));
    } else if preimage_count_mismatch {
        warnings.push(format!(
            "HYDRATED_OBJECTS_COUNT_MISMATCH(preimage_len={} != hydrated_count={})",
            receipt.hydrated_objects.len(),
            receipt.hydrated_count
        ));
    } else if !preimage_matches {
        warnings.push(format!(
            "HYDRATION_DIGEST_PREIMAGE_MISMATCH(claimed={} != recomputed={})",
            digest_clean, recomputed_digest
        ));
    }
    if !is_local_grpc {
        warnings.push(format!("NON_GRPC_SOURCE_MODE({})", receipt.source_mode));
    }
    if receipt.hydrated_count == 0 {
        warnings.push(format!(
            "ZERO_HYDRATED_OBJECTS(0/{})",
            receipt.requested_count
        ));
    }

    let drift_warning = if warnings.is_empty() {
        None
    } else {
        Some(warnings.join("; "))
    };
    let source_mode = receipt.source_mode.clone();
    HydrationReceiptVerification {
        present: true,
        matched_checkpoint,
        digest_valid,
        source_mode,
        drift_warning,
        receipt: Some(receipt),
    }
}

/// Canonical SQLite WAL Bus DDL for `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` (`PKG-30` / `PKG-39`).
/// Enforces `STRICT` typing, `non_vacuous_verified = 1`, `secondary_family IS NOT NULL`,
/// `witness_families_mask` (`>= 2` disjoint witness families), `patched_control = 'ZERO_LOSS_PASS'`,
/// and strict `UNPROVEN != FALSIFIED` separation at the database constraint layer.
pub const SHADOW_IPC_BUS_SCHEMA_SQL: &str = r#"
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 5000;
PRAGMA wal_autocheckpoint = 0;
PRAGMA foreign_keys = ON;
PRAGMA temp_store = MEMORY;

CREATE TABLE IF NOT EXISTS ipc_movy_control (
    target_name           TEXT PRIMARY KEY,
    checkpoint            INTEGER NOT NULL,
    package_digest        TEXT NOT NULL,
    privilege_fns_csv     TEXT NOT NULL DEFAULT '',
    include_modules_csv   TEXT NOT NULL DEFAULT '',
    include_functions_csv TEXT NOT NULL DEFAULT '',
    pyth_status           TEXT NOT NULL CHECK (pyth_status IN ('VERIFIED_149B','STALE','AUTH_REQUIRED_401','UNAVAILABLE')),
    pyth_freshness_ms     INTEGER NOT NULL DEFAULT 0,
    pyth_vaa_verified     INTEGER NOT NULL DEFAULT 0 CHECK (pyth_vaa_verified IN (0,1)),
    pyth_feed_count       INTEGER NOT NULL DEFAULT 0,
    mutation_policy_bcs   BLOB,
    updated_at_ms         INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_smt_witnesses (
    witness_id            TEXT PRIMARY KEY,
    property_id           TEXT NOT NULL,
    target_module         TEXT NOT NULL,
    target_function       TEXT NOT NULL,
    package_digest        TEXT NOT NULL,
    formula_sha256        TEXT NOT NULL,
    source_sha256         TEXT NOT NULL DEFAULT '',
    bytecode_grounded     INTEGER NOT NULL CHECK (bytecode_grounded IN (0,1)),
    non_vacuous_state     TEXT NOT NULL CHECK (non_vacuous_state IN ('CONFIRMED_NON_VACUOUS','VACUOUS','UNCHECKED')),
    solver_family         TEXT NOT NULL CHECK (solver_family IN ('z3','cvc5')),
    sat_status            TEXT NOT NULL CHECK (sat_status IN ('SAT','UNSAT','UNKNOWN','TIMEOUT','ERROR')),
    witness_bcs           BLOB,
    rlimit_units          INTEGER NOT NULL DEFAULT 0,
    duration_ms           INTEGER NOT NULL DEFAULT 0,
    created_at_ms         INTEGER NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS idx_smt_grounding ON ipc_smt_witnesses(package_digest, formula_sha256, bytecode_grounded);

CREATE TABLE IF NOT EXISTS ipc_validation_queue (
    queue_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id                   TEXT NOT NULL UNIQUE,
    property_id              TEXT NOT NULL,
    target_protocol          TEXT NOT NULL,
    target_module            TEXT NOT NULL,
    target_function          TEXT NOT NULL,
    package_digest           TEXT NOT NULL,
    checkpoint               INTEGER NOT NULL,
    primary_tool             TEXT NOT NULL,
    primary_family           TEXT NOT NULL,
    secondary_tool           TEXT,
    secondary_family         TEXT,
    witness_families_mask    INTEGER NOT NULL DEFAULT 0,
    non_vacuous_verified     INTEGER NOT NULL DEFAULT 0 CHECK (non_vacuous_verified IN (0,1)),
    bcs_tx_v1                BLOB,
    type_tags_bcs            BLOB,
    patched_control_tx_bcs   BLOB,
    status                   TEXT NOT NULL CHECK (status IN ('PENDING','CLAIMED','VERIFIED_E2','VERIFIED_E3','UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE')),
    patched_control_executed INTEGER NOT NULL DEFAULT 0 CHECK (patched_control_executed IN (0,1)),
    patched_control          TEXT NOT NULL DEFAULT 'NOT_RUN' CHECK (patched_control IN ('NOT_RUN','ZERO_LOSS_PASS','REPRODUCED_FP','ERROR')),
    evidence_tier            TEXT NOT NULL DEFAULT 'E1' CHECK (evidence_tier IN ('E1','E2','E3','NONE')),
    net_delta_usd            REAL NOT NULL DEFAULT 0.0,
    patched_profit_usd       REAL,
    bayes_confidence         REAL NOT NULL DEFAULT 0.0,
    verifier_signoff         INTEGER NOT NULL DEFAULT 0 CHECK (verifier_signoff IN (0,1)),
    claimed_by               TEXT,
    lease_until_ms           INTEGER,
    created_at_ms            INTEGER NOT NULL,
    updated_at_ms            INTEGER NOT NULL,
    CHECK (status NOT IN ('UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE') OR evidence_tier = 'NONE'),
    CHECK (status != 'FALSIFIED' OR (patched_control_executed = 1 AND patched_control = 'REPRODUCED_FP')),
    CHECK (status != 'VERIFIED_E2' OR evidence_tier = 'E2'),
    CHECK (status != 'VERIFIED_E3' OR evidence_tier = 'E3'),
    CHECK (evidence_tier != 'E2' OR (
        status = 'VERIFIED_E2'
        AND secondary_tool IS NOT NULL
        AND secondary_family IS NOT NULL
        AND primary_family != secondary_family
        AND witness_families_mask > 0
        AND (witness_families_mask & (witness_families_mask - 1)) != 0
        AND non_vacuous_verified = 1
        AND patched_control_executed = 1
        AND patched_control = 'ZERO_LOSS_PASS'
        AND bayes_confidence >= 0.9346
    )),
    CHECK (evidence_tier != 'E3' OR (
        status = 'VERIFIED_E3'
        AND secondary_tool IS NOT NULL
        AND secondary_family IS NOT NULL
        AND primary_family != secondary_family
        AND witness_families_mask > 0
        AND (witness_families_mask & (witness_families_mask - 1)) != 0
        AND non_vacuous_verified = 1
        AND patched_control_executed = 1
        AND patched_control = 'ZERO_LOSS_PASS'
        AND bayes_confidence >= 0.9346
        AND net_delta_usd > 100.0
        AND verifier_signoff = 1
    ))
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_cross_protocol_ptb_seeds (
    seed_sha256           TEXT PRIMARY KEY,
    protocols_csv         TEXT NOT NULL,
    checkpoint            INTEGER NOT NULL,
    bcs_tx_v1             BLOB NOT NULL,
    executed_on_fork      INTEGER NOT NULL DEFAULT 0 CHECK (executed_on_fork IN (0,1)),
    created_at_ms         INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_kuzu_writeback_edges (
    edge_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id                TEXT NOT NULL,
    edge_type             TEXT NOT NULL CHECK (edge_type IN ('TARGETS','TESTS_PROPERTY','SUPPORTS','REFUTES','DOCUMENTS')),
    src_node_id           TEXT NOT NULL,
    dst_node_id           TEXT NOT NULL,
    package_digest        TEXT NOT NULL,
    disposition           TEXT NOT NULL CHECK (disposition IN ('E1_CANDIDATE','E2_WITNESS','E3_VERIFIED','UNPROVEN','FALSIFIED')),
    consumed_by_kuzu      INTEGER NOT NULL DEFAULT 0 CHECK (consumed_by_kuzu IN (0,1)),
    created_at_ms         INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_controller_heartbeat (
    instance_id           TEXT PRIMARY KEY,
    cloud_target          TEXT NOT NULL CHECK (cloud_target IN ('gcp','azure','edge')),
    total_iterations      INTEGER NOT NULL,
    bound_local_crates    INTEGER NOT NULL CHECK (bound_local_crates = 28),
    monitor_topology_ok   INTEGER NOT NULL CHECK (monitor_topology_ok IN (0,1)),
    e1_candidates_seen    INTEGER NOT NULL,
    e2_witnesses_total    INTEGER NOT NULL,
    e3_bounties_total     INTEGER NOT NULL,
    falsified_fp_total    INTEGER NOT NULL,
    unproven_total        INTEGER NOT NULL,
    last_validation_score REAL NOT NULL,
    updated_at_ms         INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_stream_telemetry (
    stream_id             TEXT PRIMARY KEY,
    channel_name          TEXT NOT NULL,
    producer_fw           TEXT NOT NULL,
    consumer_fw           TEXT NOT NULL,
    rows_transferred      INTEGER NOT NULL,
    bytes_transferred     INTEGER NOT NULL,
    rows_per_sec          REAL NOT NULL,
    bytes_per_sec         REAL NOT NULL,
    p50_us                REAL NOT NULL,
    p99_us                REAL NOT NULL,
    recorded_at_ms        INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS bq_delta_outbox (
    outbox_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id                TEXT NOT NULL UNIQUE,
    payload_json          TEXT NOT NULL,
    synced_to_bq          INTEGER NOT NULL DEFAULT 0 CHECK (synced_to_bq IN (0,1)),
    created_at_ms         INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_closed_loop_receipts (
    run_id                TEXT PRIMARY KEY,
    target                TEXT NOT NULL,
    invariant_id          TEXT NOT NULL,
    leontief_prior        REAL NOT NULL CHECK (leontief_prior >= 0.0 AND leontief_prior <= 0.20),
    ucb_arm               TEXT NOT NULL,
    verifier_family       TEXT NOT NULL,
    verdict               TEXT NOT NULL,
    patched_control       TEXT NOT NULL CHECK (patched_control IN ('NOT_RUN','ZERO_LOSS_PASS','REPRODUCED_FP','ERROR')),
    next_decision         TEXT NOT NULL,
    payload_sha256        TEXT NOT NULL,
    recorded_at_ms        INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_framework_observations (
    run_id                TEXT PRIMARY KEY,
    framework_id          TEXT NOT NULL,
    target_slug           TEXT NOT NULL,
    module_fn             TEXT NOT NULL,
    defect_class          TEXT NOT NULL,
    reward_class          TEXT NOT NULL CHECK (reward_class IN ('CLASS2_COVERAGE', 'CLASS3_REFUTED', 'TIMEOUT', 'ERROR', 'UNPROVEN', 'CALIBRATION_ONLY')),
    observed_delta        REAL NOT NULL CHECK (observed_delta >= 0.0),
    source_sha256         TEXT NOT NULL CHECK (length(source_sha256) = 64),
    observed_at_ms        INTEGER NOT NULL CHECK (observed_at_ms > 0)
) STRICT;
"#;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IpcValidationJobInput {
    pub job_id: String,
    pub property_id: String,
    pub target_protocol: String,
    pub target_module: String,
    pub target_function: String,
    pub package_digest: String,
    pub checkpoint: u64,
    pub primary_tool: String,
    pub primary_family: String,
    pub witness_families_mask: u64,
    pub non_vacuous_verified: bool,
    pub net_delta_usd: f64,
    pub bayes_confidence: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IpcValidationQueueRow {
    pub queue_id: i64,
    pub job_id: String,
    pub property_id: String,
    pub target_protocol: String,
    pub target_module: String,
    pub target_function: String,
    pub package_digest: String,
    pub checkpoint: u64,
    pub primary_tool: String,
    pub primary_family: String,
    pub secondary_tool: Option<String>,
    pub secondary_family: Option<String>,
    pub witness_families_mask: u64,
    pub non_vacuous_verified: bool,
    pub status: String,
    pub patched_control_executed: bool,
    pub patched_control: String,
    pub evidence_tier: String,
    pub net_delta_usd: f64,
    pub patched_profit_usd: Option<f64>,
    pub bayes_confidence: f64,
    pub verifier_signoff: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IpcValidationJobOutcome {
    pub job_id: String,
    pub secondary_tool: Option<String>,
    pub secondary_family: Option<String>,
    pub witness_families_mask: u64,
    pub non_vacuous_verified: bool,
    pub status: String,
    pub patched_control_executed: bool,
    pub patched_control: String,
    pub evidence_tier: String,
    pub net_delta_usd: f64,
    pub patched_profit_usd: Option<f64>,
    pub bayes_confidence: f64,
    pub verifier_signoff: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IpcSmtWitnessRecord {
    pub witness_id: String,
    pub property_id: String,
    pub target_module: String,
    pub target_function: String,
    pub package_digest: String,
    pub formula_sha256: String,
    pub source_sha256: String,
    pub bytecode_grounded: bool,
    pub non_vacuous_state: String,
    pub solver_family: String,
    pub sat_status: String,
    #[serde(default)]
    pub witness_bcs: Option<Vec<u8>>,
    pub rlimit_units: u64,
    pub duration_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IpcStreamTelemetryRecord {
    pub stream_id: String,
    pub channel_name: String,
    pub producer_fw: String,
    pub consumer_fw: String,
    pub rows_transferred: u64,
    pub bytes_transferred: u64,
    pub rows_per_sec: f64,
    pub bytes_per_sec: f64,
    pub p50_us: f64,
    pub p99_us: f64,
    pub recorded_at_ms: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IpcFrameworkObservationRecord {
    pub run_id: String,
    pub framework_id: String,
    pub target_slug: String,
    pub module_fn: String,
    pub defect_class: String,
    pub reward_class: String,
    pub observed_delta: f64,
    pub source_sha256: String,
    pub observed_at_ms: i64,
}

/// Thread-safe in-memory metrics collector for high-throughput zero-JSON binary streams.
#[derive(Debug, Clone)]
pub struct IpcStreamMetricsCollector {
    pub stream_id: String,
    pub channel_name: String,
    pub producer_fw: String,
    pub consumer_fw: String,
    pub rows_transferred: u64,
    pub bytes_transferred: u64,
    pub latencies_us: Vec<f64>,
    pub start_instant: std::time::Instant,
}

impl IpcStreamMetricsCollector {
    pub fn new(stream_id: &str, channel_name: &str, producer_fw: &str, consumer_fw: &str) -> Self {
        Self {
            stream_id: stream_id.to_string(),
            channel_name: channel_name.to_string(),
            producer_fw: producer_fw.to_string(),
            consumer_fw: consumer_fw.to_string(),
            rows_transferred: 0,
            bytes_transferred: 0,
            latencies_us: Vec::new(),
            start_instant: std::time::Instant::now(),
        }
    }

    pub fn record_batch(&mut self, rows: u64, bytes: u64, duration_us: f64) {
        self.rows_transferred = self.rows_transferred.saturating_add(rows);
        self.bytes_transferred = self.bytes_transferred.saturating_add(bytes);
        if duration_us.is_finite() && duration_us >= 0.0 {
            self.latencies_us.push(duration_us);
        }
    }

    pub fn snapshot(&self) -> IpcStreamTelemetryRecord {
        let elapsed_secs = self.start_instant.elapsed().as_secs_f64().max(0.001);
        let rows_per_sec = self.rows_transferred as f64 / elapsed_secs;
        let bytes_per_sec = self.bytes_transferred as f64 / elapsed_secs;

        let (p50_us, p99_us) = if self.latencies_us.is_empty() {
            (0.0, 0.0)
        } else {
            let mut sorted = self.latencies_us.clone();
            sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
            let idx_50 = ((sorted.len() as f64 * 0.50).round() as usize).min(sorted.len() - 1);
            let idx_99 = ((sorted.len() as f64 * 0.99).round() as usize).min(sorted.len() - 1);
            (sorted[idx_50], sorted[idx_99])
        };

        IpcStreamTelemetryRecord {
            stream_id: self.stream_id.clone(),
            channel_name: self.channel_name.clone(),
            producer_fw: self.producer_fw.clone(),
            consumer_fw: self.consumer_fw.clone(),
            rows_transferred: self.rows_transferred,
            bytes_transferred: self.bytes_transferred,
            rows_per_sec,
            bytes_per_sec,
            p50_us,
            p99_us,
            recorded_at_ms: chrono::Utc::now().timestamp_millis(),
        }
    }
}

/// 4096-bit (64 x u64) Hyperdimensional Computing (HDC) sketch for high-speed XOR + popcount deduplication.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct HdcSignature4096(pub [u64; 64]);

impl serde::Serialize for HdcSignature4096 {
    fn serialize<S>(&self, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: serde::Serializer,
    {
        let mut hex = String::with_capacity(64 * 16);
        for w in &self.0 {
            hex.push_str(&format!("{:016x}", w));
        }
        serializer.serialize_str(&hex)
    }
}

impl<'de> serde::Deserialize<'de> for HdcSignature4096 {
    fn deserialize<D>(deserializer: D) -> Result<Self, D::Error>
    where
        D: serde::Deserializer<'de>,
    {
        let s = String::deserialize(deserializer)?;
        let mut words = [0u64; 64];
        if s.len() >= 64 * 16 {
            for (i, chunk) in s.as_bytes().chunks_exact(16).take(64).enumerate() {
                if let Ok(w_str) = std::str::from_utf8(chunk) {
                    words[i] = u64::from_str_radix(w_str, 16).unwrap_or(0);
                }
            }
        }
        Ok(HdcSignature4096(words))
    }
}

impl HdcSignature4096 {
    pub const TOTAL_BITS: usize = 4096;
    pub const WORDS: usize = 64;

    /// Builds a deterministic 4096-bit signature from input byte stream using chunked SHA-256 projections.
    pub fn from_bytes(bytes: &[u8]) -> Self {
        use sha2::{Digest, Sha256};
        let mut words = [0u64; 64];
        if bytes.is_empty() {
            return Self(words);
        }
        for (chunk_idx, chunk) in bytes.chunks(16).enumerate() {
            let mut h = Sha256::new();
            h.update((chunk_idx as u64).to_le_bytes());
            h.update(chunk);
            let digest = h.finalize();
            for segment in 0..16 {
                let shift = (chunk_idx + segment) % 16;
                for i in 0..4 {
                    let w = u64::from_le_bytes(digest[i * 8..(i + 1) * 8].try_into().unwrap());
                    words[shift * 4 + i] ^= w.rotate_left((segment * 4) as u32);
                }
            }
        }
        Self(words)
    }

    /// Computes the Hamming distance (number of differing bits) using hardware popcount.
    #[inline]
    pub fn hamming_distance(&self, other: &Self) -> u32 {
        let mut dist = 0u32;
        for i in 0..64 {
            dist += (self.0[i] ^ other.0[i]).count_ones();
        }
        dist
    }

    /// Computes normalized cosine/Hamming similarity in [0.0, 1.0].
    pub fn similarity(&self, other: &Self) -> f64 {
        let dist = self.hamming_distance(other);
        1.0 - (dist as f64 / 4096.0)
    }

    /// Returns true if the Hamming distance is within the specified bit threshold.
    pub fn is_near_duplicate(&self, other: &Self, max_bit_difference: u32) -> bool {
        self.hamming_distance(other) <= max_bit_difference
    }
}

/// Fast rolling deduplicator over 4096-bit HDC signatures.
#[derive(Debug, Clone, Default)]
pub struct HdcDeduplicator {
    signatures: Vec<HdcSignature4096>,
    max_history: usize,
}

impl HdcDeduplicator {
    pub fn new(max_history: usize) -> Self {
        Self {
            signatures: Vec::with_capacity(max_history),
            max_history: max_history.max(16),
        }
    }

    pub fn is_duplicate_or_insert(&mut self, sig: HdcSignature4096, max_bit_distance: u32) -> bool {
        for existing in &self.signatures {
            if existing.is_near_duplicate(&sig, max_bit_distance) {
                return true;
            }
        }
        if self.signatures.len() >= self.max_history {
            self.signatures.remove(0);
        }
        self.signatures.push(sig);
        false
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IpcKuzuWritebackEdge {
    pub job_id: String,
    pub edge_type: String,
    pub src_node_id: String,
    pub dst_node_id: String,
    pub package_digest: String,
    pub disposition: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IpcControllerHeartbeat {
    pub instance_id: String,
    pub cloud_target: String,
    pub total_iterations: u64,
    pub bound_local_crates: usize,
    pub monitor_topology_ok: bool,
    pub e1_candidates_seen: u64,
    pub e2_witnesses_total: u64,
    pub e3_bounties_total: u64,
    pub falsified_fp_total: u64,
    pub unproven_total: u64,
    pub last_validation_score: f64,
}

/// Deterministic end-to-end closed-loop receipt emitted once per controller cycle (`PKG-68`)
/// linking mission selection (`target`, `invariant_id`, `leontief_prior`) -> execution
/// (`ucb_arm`, `verifier_family`) -> gate outcome (`verdict`, `patched_control`) -> `next_decision`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ClosedLoopCycleReceipt {
    pub run_id: String,
    pub target: String,
    pub invariant_id: String,
    pub leontief_prior: f64,
    pub ucb_arm: String,
    pub verifier_family: String,
    pub verdict: String,
    pub patched_control: String,
    pub next_decision: String,
    pub payload_sha256: String,
    pub recorded_at_ms: i64,
}

impl ClosedLoopCycleReceipt {
    /// Builds a deterministic receipt with `leontief_prior` clamped to `[0.0, 0.20]` and
    /// computes `payload_sha256` over the canonical 9-field payload.
    #[allow(clippy::too_many_arguments)]
    pub fn new(
        run_id: impl Into<String>,
        target: impl Into<String>,
        invariant_id: impl Into<String>,
        leontief_prior: f64,
        ucb_arm: impl Into<String>,
        verifier_family: impl Into<String>,
        verdict: impl Into<String>,
        patched_control: impl Into<String>,
        next_decision: impl Into<String>,
        recorded_at_ms: i64,
    ) -> Self {
        let clamped_prior = if leontief_prior.is_finite() {
            leontief_prior.clamp(0.0, 0.20)
        } else {
            0.0
        };
        let norm_pc = match patched_control.into().trim().to_ascii_uppercase().as_str() {
            "ZERO_LOSS_PASS" => "ZERO_LOSS_PASS".to_string(),
            "REPRODUCED_FP" => "REPRODUCED_FP".to_string(),
            "ERROR" => "ERROR".to_string(),
            _ => "NOT_RUN".to_string(),
        };
        let mut rec = Self {
            run_id: run_id.into(),
            target: target.into(),
            invariant_id: invariant_id.into(),
            leontief_prior: clamped_prior,
            ucb_arm: ucb_arm.into(),
            verifier_family: verifier_family.into(),
            verdict: verdict.into(),
            patched_control: norm_pc,
            next_decision: next_decision.into(),
            payload_sha256: String::new(),
            recorded_at_ms,
        };
        rec.payload_sha256 = rec.compute_canonical_sha256();
        rec
    }

    /// Computes the deterministic SHA-256 hex digest over the 9 canonical receipt fields.
    pub fn compute_canonical_sha256(&self) -> String {
        use sha2::{Digest, Sha256};
        let prior = if self.leontief_prior.is_finite() {
            self.leontief_prior.clamp(0.0, 0.20)
        } else {
            0.0
        };
        let canonical = format!(
            "{}|{}|{}|{:.8}|{}|{}|{}|{}|{}",
            self.run_id.trim(),
            self.target.trim(),
            self.invariant_id.trim(),
            prior,
            self.ucb_arm.trim(),
            self.verifier_family.trim(),
            self.verdict.trim(),
            self.patched_control.trim(),
            self.next_decision.trim(),
        );
        let mut hasher = Sha256::new();
        hasher.update(canonical.as_bytes());
        format!("{:x}", hasher.finalize())
    }

    /// Verifies that `payload_sha256` matches the canonical payload digest.
    pub fn verify_payload_sha256(&self) -> bool {
        !self.run_id.trim().is_empty()
            && self.payload_sha256.len() == 64
            && self.payload_sha256 == self.compute_canonical_sha256()
    }
}

struct PersistentSqliteWorker {
    child: std::process::Child,
    stdin: std::io::BufWriter<std::process::ChildStdin>,
    rx: std::sync::mpsc::Receiver<std::io::Result<String>>,
}

const PERSISTENT_SQLITE_WORKER_PY: &str = r#"
import json, os, sqlite3, sys
conns = {}
def get_conn(dbp):
    rp = os.path.realpath(dbp)
    c = conns.get(rp)
    if c is None:
        parent = os.path.dirname(rp)
        if parent:
            os.makedirs(parent, exist_ok=True)
        c = sqlite3.connect(rp, timeout=5.0, isolation_level=None)
        c.execute("PRAGMA journal_mode = WAL")
        c.execute("PRAGMA synchronous = NORMAL")
        c.execute("PRAGMA busy_timeout = 5000")
        c.execute("PRAGMA wal_autocheckpoint = 0")
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA temp_store = MEMORY")
        conns[rp] = c
    return c
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
        dbp = req["db_path"]
        op = req["op"]
        c = get_conn(dbp)
        params = [sqlite3.Binary(bytes.fromhex(p["__blob_hex__"])) if isinstance(p, dict) and "__blob_hex__" in p else p for p in req.get("params", [])]
        if op == "exec_script":
            c.executescript(req["sql"])
            resp = {"ok": True}
        elif op == "exec":
            c.execute("BEGIN IMMEDIATE")
            try:
                cur = c.execute(req["sql"], params)
                rc = cur.rowcount
                c.execute("COMMIT")
            except Exception:
                try:
                    c.execute("ROLLBACK")
                except Exception:
                    pass
                raise
            resp = {"ok": True, "rowcount": rc}
        elif op == "query":
            cur = c.execute(req["sql"], params)
            cols = [d[0] for d in (cur.description or [])]
            raw_rows = cur.fetchall()
            rows = []
            for r in raw_rows:
                row_dict = {}
                for k, v in zip(cols, r):
                    if isinstance(v, (bytes, bytearray, memoryview)):
                        row_dict[k] = {"__blob_hex__": bytes(v).hex()}
                    else:
                        row_dict[k] = v
                rows.append(row_dict)
            resp = {"ok": True, "rows": rows}
        else:
            resp = {"ok": False, "error": f"unknown op {op}"}
    except Exception as exc:
        resp = {"ok": False, "error": str(exc)}
    try:
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    except Exception as exc2:
        try:
            sys.stdout.write(json.dumps({"ok": False, "error": f"json_serialize_error: {exc2}"}) + "\n")
            sys.stdout.flush()
        except Exception:
            pass
"#;

fn spawn_persistent_sqlite_worker(py_bin: &str) -> Result<PersistentSqliteWorker, String> {
    use std::process::{Command, Stdio};
    let mut child = Command::new(py_bin)
        .args(["-u", "-c", PERSISTENT_SQLITE_WORKER_PY])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("Failed to spawn persistent SQLite WAL worker ({}): {}", py_bin, e))?;
    let stdin = child
        .stdin
        .take()
        .ok_or_else(|| "Missing stdin on SQLite WAL worker".to_string())?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "Missing stdout on SQLite WAL worker".to_string())?;

    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::Builder::new()
        .name("shadow-sqlite-wal-reader".to_string())
        .spawn(move || {
            use std::io::BufRead;
            let mut reader = std::io::BufReader::new(stdout);
            loop {
                let mut line = String::new();
                match reader.read_line(&mut line) {
                    Ok(0) => break,
                    Ok(_) => {
                        if tx.send(Ok(line)).is_err() {
                            break;
                        }
                    }
                    Err(e) => {
                        let _ = tx.send(Err(e));
                        break;
                    }
                }
            }
        })
        .map_err(|e| format!("Failed to spawn SQLite WAL reader thread: {}", e))?;

    Ok(PersistentSqliteWorker {
        child,
        stdin: std::io::BufWriter::new(stdin),
        rx,
    })
}

fn persistent_sqlite_worker_slot() -> &'static std::sync::Mutex<Option<PersistentSqliteWorker>> {
    static WORKER: std::sync::OnceLock<std::sync::Mutex<Option<PersistentSqliteWorker>>> =
        std::sync::OnceLock::new();
    WORKER.get_or_init(|| std::sync::Mutex::new(None))
}

impl StorageRouter {
    fn sqlite_wal_rpc(&self, req: serde_json::Value) -> Result<serde_json::Value, String> {
        use std::io::Write;
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let line_payload = format!("{}\n", req);
        let mut guard = persistent_sqlite_worker_slot()
            .lock()
            .map_err(|_| "SQLite WAL worker mutex poisoned".to_string())?;

        for attempt in 0..2 {
            if guard.is_none() {
                *guard = Some(spawn_persistent_sqlite_worker(&py_bin)?);
            }
            if let Some(worker) = guard.as_mut() {
                let write_ok = worker.stdin.write_all(line_payload.as_bytes()).is_ok()
                    && worker.stdin.flush().is_ok();
                if write_ok {
                    match worker.rx.recv_timeout(std::time::Duration::from_secs(12)) {
                        Ok(Ok(resp_line)) if !resp_line.trim().is_empty() => {
                            let parsed: serde_json::Value = serde_json::from_str(resp_line.trim())
                                .map_err(|e| format!("Invalid SQLite WAL worker response: {}", e))?;
                            if parsed.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                                return Ok(parsed);
                            }
                            let err = parsed
                                .get("error")
                                .and_then(|v| v.as_str())
                                .unwrap_or("SQLite WAL worker error")
                                .to_string();
                            return Err(err);
                        }
                        Ok(Ok(_)) => {
                            // Empty line received, retry worker
                        }
                        Ok(Err(e)) => {
                            eprintln!("[sqlite_wal_rpc] Worker IO error: {}", e);
                        }
                        Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {
                            eprintln!("[sqlite_wal_rpc] Timeout (12s) waiting for SQLite WAL response; killing worker child");
                        }
                        Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => {
                            eprintln!("[sqlite_wal_rpc] Worker reader disconnected");
                        }
                    }
                }
                let _ = worker.child.kill();
                let _ = worker.child.wait();
                *guard = None;
                if attempt == 1 {
                    return Err("Persistent SQLite WAL worker communication failed after respawn".to_string());
                }
            }
        }
        Err("Unreachable SQLite WAL worker retry".to_string())
    }

    /// Initializes `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` (or `<effective_ipc_dir>/shadow_ipc_bus.sqlite3`)
    /// with the canonical WAL mode + `STRICT` schema and all Gate A–D / `E1/E2/E3` / `UNPROVEN != FALSIFIED` checks.
    pub fn init_ipc_bus_schema(&self) -> Result<PathBuf, String> {
        let bus_path = self.effective_ipc_bus_db_path();
        if let Some(parent) = bus_path.parent() {
            std::fs::create_dir_all(parent)
                .map_err(|e| format!("Failed creating IPC bus directory {}: {}", parent.display(), e))?;
        }
        self.sqlite_wal_rpc(serde_json::json!({
            "db_path": bus_path.display().to_string(),
            "op": "exec_script",
            "sql": SHADOW_IPC_BUS_SCHEMA_SQL,
        }))?;
        Ok(bus_path)
    }

    /// Executes an immediate SQLite WAL write (`BEGIN IMMEDIATE ... COMMIT`) on `shadow_ipc_bus.sqlite3`.
    pub fn ipc_bus_exec_immediate(&self, sql: &str, params: serde_json::Value) -> Result<u64, String> {
        let bus_path = self.init_ipc_bus_schema()?;
        let resp = self.sqlite_wal_rpc(serde_json::json!({
            "db_path": bus_path.display().to_string(),
            "op": "exec",
            "sql": sql,
            "params": params,
        }))?;
        Ok(resp.get("rowcount").and_then(|v| v.as_u64()).unwrap_or(0))
    }

    /// Executes a read-only WAL query on `shadow_ipc_bus.sqlite3`.
    pub fn ipc_bus_query(&self, sql: &str, params: serde_json::Value) -> Result<Vec<serde_json::Value>, String> {
        let bus_path = self.init_ipc_bus_schema()?;
        let resp = self.sqlite_wal_rpc(serde_json::json!({
            "db_path": bus_path.display().to_string(),
            "op": "query",
            "sql": sql,
            "params": params,
        }))?;
        Ok(resp
            .get("rows")
            .and_then(|v| v.as_array())
            .cloned()
            .unwrap_or_default())
    }

    /// Enqueues a candidate (`PENDING`, `E1`) idempotently into `ipc_validation_queue`.
    pub fn enqueue_validation_job(&self, job: &IpcValidationJobInput) -> Result<bool, String> {
        if crate::parallax_fork::CapabilityGuard::is_struct_or_type_identifier(&job.target_function)
            || !crate::parallax_fork::CapabilityGuard::is_valid_callable_function_name(&job.target_function)
        {
            return Ok(false);
        }
        let now_ms = chrono::Utc::now().timestamp_millis();
        let rc = self.ipc_bus_exec_immediate(
            "INSERT OR IGNORE INTO ipc_validation_queue (
                job_id, property_id, target_protocol, target_module, target_function,
                package_digest, checkpoint, primary_tool, primary_family,
                witness_families_mask, non_vacuous_verified, status,
                patched_control_executed, patched_control, evidence_tier,
                net_delta_usd, bayes_confidence, verifier_signoff, created_at_ms, updated_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', 0, 'NOT_RUN', 'E1', ?, ?, 0, ?, ?)",
            serde_json::json!([
                job.job_id,
                job.property_id,
                job.target_protocol,
                job.target_module,
                job.target_function,
                job.package_digest,
                job.checkpoint as i64,
                job.primary_tool,
                job.primary_family,
                job.witness_families_mask as i64,
                if job.non_vacuous_verified { 1 } else { 0 },
                if job.net_delta_usd.is_finite() { job.net_delta_usd } else { 0.0 },
                if job.bayes_confidence.is_finite() { job.bayes_confidence } else { 0.0 },
                now_ms,
                now_ms
            ]),
        )?;
        Ok(rc > 0)
    }

    /// Persists a cross-protocol unsigned BCS `TransactionData::V1` PTB seed into
    /// `ipc_cross_protocol_ptb_seeds` after `HdcSignature4096` POPCNT deduplication
    /// (strictly outside Gate B/C, `PKG-72`). Returns `Ok(false)` when a near-duplicate
    /// signature (`hamming_distance < min_hamming_bits`) is already in `seen_hdc_sigs`.
    pub fn enqueue_cross_protocol_ptb_seed_with_hdc_dedup(
        &self,
        protocols: &[String],
        checkpoint: u64,
        bcs_tx_v1: &[u8],
        executed_on_fork: bool,
        seen_hdc_sigs: &mut Vec<HdcSignature4096>,
        min_hamming_bits: u32,
    ) -> Result<bool, String> {
        if bcs_tx_v1.is_empty() || protocols.is_empty() {
            return Ok(false);
        }
        let mut sig_input = protocols.join(",").into_bytes();
        sig_input.push(b':');
        sig_input.extend_from_slice(bcs_tx_v1);
        let hdc_sig = HdcSignature4096::from_bytes(&sig_input);
        if seen_hdc_sigs
            .iter()
            .any(|prev| prev.hamming_distance(&hdc_sig) < min_hamming_bits)
        {
            return Ok(false);
        }
        let seed_sha256 = crate::result_schema::compute_artifact_digest_sha256(&sig_input);
        let protocols_csv = protocols.join(",");
        let now_ms = chrono::Utc::now().timestamp_millis();
        let bcs_hex: String = bcs_tx_v1.iter().map(|b| format!("{:02x}", b)).collect();
        let rc = self.ipc_bus_exec_immediate(
            "INSERT OR IGNORE INTO ipc_cross_protocol_ptb_seeds (
                seed_sha256, protocols_csv, checkpoint, bcs_tx_v1, executed_on_fork, created_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?)",
            serde_json::json!([
                seed_sha256,
                protocols_csv,
                checkpoint as i64,
                { "__blob_hex__": bcs_hex },
                if executed_on_fork { 1 } else { 0 },
                now_ms
            ]),
        )?;
        seen_hdc_sigs.push(hdc_sig);
        if seen_hdc_sigs.len() > 256 {
            seen_hdc_sigs.remove(0);
        }
        Ok(rc > 0)
    }

    /// Atomically claims up to `limit` `PENDING` validation jobs under `BEGIN IMMEDIATE`.
    pub fn claim_pending_validation_jobs(
        &self,
        claimant: &str,
        limit: usize,
    ) -> Result<Vec<IpcValidationQueueRow>, String> {
        let now_ms = chrono::Utc::now().timestamp_millis();
        let lease_until = now_ms + 120_000;
        let rows = self.ipc_bus_query(
            "SELECT queue_id, job_id, property_id, target_protocol, target_module, target_function,
                    package_digest, checkpoint, primary_tool, primary_family, secondary_tool,
                    secondary_family, witness_families_mask, non_vacuous_verified, status,
                    patched_control_executed, patched_control, evidence_tier, net_delta_usd,
                    patched_profit_usd, bayes_confidence, verifier_signoff
             FROM ipc_validation_queue
             WHERE status = 'PENDING' OR (status = 'CLAIMED' AND lease_until_ms < ?)
             ORDER BY queue_id ASC
             LIMIT ?",
            serde_json::json!([now_ms, limit.max(1) as i64]),
        )?;
        let mut claimed = Vec::new();
        for row in rows {
            let qid = row.get("queue_id").and_then(|v| v.as_i64()).unwrap_or(0);
            let updated = self.ipc_bus_exec_immediate(
                "UPDATE ipc_validation_queue
                 SET status = 'CLAIMED', claimed_by = ?, lease_until_ms = ?, updated_at_ms = ?
                 WHERE queue_id = ? AND (status = 'PENDING' OR (status = 'CLAIMED' AND lease_until_ms < ?))",
                serde_json::json!([claimant, lease_until, now_ms, qid, now_ms]),
            )?;
            if updated > 0 {
                claimed.push(IpcValidationQueueRow {
                    queue_id: qid,
                    job_id: row.get("job_id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    property_id: row.get("property_id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    target_protocol: row.get("target_protocol").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    target_module: row.get("target_module").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    target_function: row.get("target_function").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    package_digest: row.get("package_digest").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    checkpoint: row.get("checkpoint").and_then(|v| v.as_u64()).unwrap_or(0),
                    primary_tool: row.get("primary_tool").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    primary_family: row.get("primary_family").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    secondary_tool: row.get("secondary_tool").and_then(|v| v.as_str()).map(|s| s.to_string()),
                    secondary_family: row.get("secondary_family").and_then(|v| v.as_str()).map(|s| s.to_string()),
                    witness_families_mask: row.get("witness_families_mask").and_then(|v| v.as_u64()).unwrap_or(0),
                    non_vacuous_verified: row.get("non_vacuous_verified").and_then(|v| v.as_i64()).unwrap_or(0) == 1,
                    status: "CLAIMED".to_string(),
                    patched_control_executed: row.get("patched_control_executed").and_then(|v| v.as_i64()).unwrap_or(0) == 1,
                    patched_control: row.get("patched_control").and_then(|v| v.as_str()).unwrap_or("NOT_RUN").to_string(),
                    evidence_tier: row.get("evidence_tier").and_then(|v| v.as_str()).unwrap_or("E1").to_string(),
                    net_delta_usd: row.get("net_delta_usd").and_then(|v| v.as_f64()).unwrap_or(0.0),
                    patched_profit_usd: row.get("patched_profit_usd").and_then(|v| v.as_f64()),
                    bayes_confidence: row.get("bayes_confidence").and_then(|v| v.as_f64()).unwrap_or(0.0),
                    verifier_signoff: row.get("verifier_signoff").and_then(|v| v.as_i64()).unwrap_or(0) == 1,
                });
            }
        }
        Ok(claimed)
    }

    /// Updates a validation job in `ipc_validation_queue` (enforcing all SQL `CHECK` constraints).
    pub fn complete_validation_job(&self, outcome: &IpcValidationJobOutcome) -> Result<(), String> {
        let now_ms = chrono::Utc::now().timestamp_millis();
        let rows_affected = self.ipc_bus_exec_immediate(
            "UPDATE ipc_validation_queue
             SET secondary_tool = ?,
                 secondary_family = ?,
                 witness_families_mask = ?,
                 non_vacuous_verified = ?,
                 status = ?,
                 patched_control_executed = ?,
                 patched_control = ?,
                 evidence_tier = ?,
                 net_delta_usd = ?,
                 patched_profit_usd = ?,
                 bayes_confidence = ?,
                 verifier_signoff = ?,
                 updated_at_ms = ?
             WHERE job_id = ? AND (status = 'CLAIMED' OR status = 'PENDING')",
            serde_json::json!([
                outcome.secondary_tool,
                outcome.secondary_family,
                outcome.witness_families_mask as i64,
                if outcome.non_vacuous_verified { 1 } else { 0 },
                outcome.status,
                if outcome.patched_control_executed { 1 } else { 0 },
                outcome.patched_control,
                outcome.evidence_tier,
                if outcome.net_delta_usd.is_finite() { outcome.net_delta_usd } else { 0.0 },
                outcome.patched_profit_usd.filter(|v| v.is_finite()),
                if outcome.bayes_confidence.is_finite() { outcome.bayes_confidence } else { 0.0 },
                if outcome.verifier_signoff { 1 } else { 0 },
                now_ms,
                outcome.job_id
            ]),
        )?;
        if rows_affected == 0 {
            return Err(format!(
                "complete_validation_job updated 0 rows for job_id '{}' (job not found or status neither CLAIMED nor PENDING)",
                outcome.job_id
            ));
        }
        Ok(())
    }

    /// Queries measured `patched_profit_usd` from `ipc_validation_queue` ONLY when `patched_control_executed = 1`.
    pub fn get_measured_patched_control_profit(&self, job_id: &str) -> Option<f64> {
        if job_id.trim().is_empty() || !self.effective_ipc_bus_db_path().exists() {
            return None;
        }
        let rows = self
            .ipc_bus_query(
                "SELECT patched_control_executed, patched_control, patched_profit_usd
                 FROM ipc_validation_queue WHERE job_id = ? LIMIT 1",
                serde_json::json!([job_id]),
            )
            .ok()?;
        let row = rows.first()?;
        let executed = row.get("patched_control_executed").and_then(|v| v.as_i64()).unwrap_or(0) == 1;
        if !executed {
            return None;
        }
        if let Some(p) = row.get("patched_profit_usd").and_then(|v| v.as_f64()) {
            return Some(p);
        }
        match row.get("patched_control").and_then(|v| v.as_str()).unwrap_or("NOT_RUN") {
            "ZERO_LOSS_PASS" => Some(0.0),
            _ => None,
        }
    }

    /// Queries HelixDB `helix_graph_vector.sqlite3` in strict lock-free read-only mode
    /// (`?mode=ro` + `PRAGMA query_only=ON; PRAGMA busy_timeout=2000;`).
    /// Fail-open: returns `HelixQuerySummary { status: "UNAVAILABLE", helix_hits: 0, .. }`
    /// when the DB file is absent or unreadable.
    pub fn query_helix_graph_vector_readonly(
        &self,
        protocol: &str,
        module: &str,
        function: &str,
        min_similarity: f64,
        top_k: usize,
    ) -> HelixQuerySummary {
        let candidates = [
            self.config.base_data_dir.join("data/memory/helix_graph_vector.sqlite3"),
            self.config.base_data_dir.join("memory/helix_graph_vector.sqlite3"),
            self.config.base_data_dir.join("helix_graph_vector.sqlite3"),
            PathBuf::from("data/memory/helix_graph_vector.sqlite3"),
        ];
        let Some(db_path) = candidates.into_iter().find(|p| p.is_file()) else {
            return HelixQuerySummary::default();
        };
        query_helix_graph_vector_readonly_at(
            &db_path,
            protocol,
            module,
            function,
            min_similarity,
            top_k,
        )
    }

    /// Returns `true` ONLY when `@verifier` signoff (`verifier_signoff = 1`) is persisted in `ipc_validation_queue`.
    pub fn has_verifier_signoff(&self, job_id: &str) -> bool {
        if job_id.trim().is_empty() || !self.effective_ipc_bus_db_path().exists() {
            return false;
        }
        self.ipc_bus_query(
            "SELECT verifier_signoff FROM ipc_validation_queue WHERE job_id = ? LIMIT 1",
            serde_json::json!([job_id]),
        )
        .ok()
        .and_then(|rows| rows.first().and_then(|r| r.get("verifier_signoff").and_then(|v| v.as_i64())))
        .unwrap_or(0)
            == 1
    }

    /// Persists a grounded SMT witness row into `ipc_smt_witnesses`.
    pub fn record_smt_witness(&self, rec: &IpcSmtWitnessRecord) -> Result<(), String> {
        let now_ms = chrono::Utc::now().timestamp_millis();
        let bcs_param = match &rec.witness_bcs {
            Some(bytes) if !bytes.is_empty() => {
                let hex_str: String = bytes.iter().map(|b| format!("{:02x}", b)).collect();
                serde_json::json!({ "__blob_hex__": hex_str })
            }
            _ => serde_json::Value::Null,
        };
        self.ipc_bus_exec_immediate(
            "INSERT OR REPLACE INTO ipc_smt_witnesses (
                witness_id, property_id, target_module, target_function, package_digest,
                formula_sha256, source_sha256, bytecode_grounded, non_vacuous_state,
                solver_family, sat_status, witness_bcs, rlimit_units, duration_ms, created_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            serde_json::json!([
                rec.witness_id,
                rec.property_id,
                rec.target_module,
                rec.target_function,
                rec.package_digest,
                rec.formula_sha256,
                rec.source_sha256,
                if rec.bytecode_grounded { 1 } else { 0 },
                rec.non_vacuous_state,
                rec.solver_family,
                rec.sat_status,
                bcs_param,
                rec.rlimit_units as i64,
                rec.duration_ms as i64,
                now_ms
            ]),
        )?;
        Ok(())
    }

    /// Persists stream telemetry metrics into `ipc_stream_telemetry`.
    pub fn record_stream_telemetry(&self, rec: &IpcStreamTelemetryRecord) -> Result<(), String> {
        self.ipc_bus_exec_immediate(
            "INSERT OR REPLACE INTO ipc_stream_telemetry (
                stream_id, channel_name, producer_fw, consumer_fw,
                rows_transferred, bytes_transferred, rows_per_sec, bytes_per_sec,
                p50_us, p99_us, recorded_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            serde_json::json!([
                rec.stream_id,
                rec.channel_name,
                rec.producer_fw,
                rec.consumer_fw,
                rec.rows_transferred as i64,
                rec.bytes_transferred as i64,
                rec.rows_per_sec,
                rec.bytes_per_sec,
                rec.p50_us,
                rec.p99_us,
                rec.recorded_at_ms
            ]),
        )?;
        Ok(())
    }

    /// Persists framework observations into `ipc_framework_observations` STRICT table.
    pub fn record_framework_observation(&self, rec: &IpcFrameworkObservationRecord) -> Result<(), String> {
        self.ipc_bus_exec_immediate(
            "INSERT OR REPLACE INTO ipc_framework_observations (
                run_id, framework_id, target_slug, module_fn, defect_class,
                reward_class, observed_delta, source_sha256, observed_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            serde_json::json!([
                rec.run_id,
                rec.framework_id,
                rec.target_slug,
                rec.module_fn,
                rec.defect_class,
                rec.reward_class,
                rec.observed_delta,
                rec.source_sha256,
                rec.observed_at_ms
            ]),
        )?;
        Ok(())
    }
    pub fn get_latest_stream_telemetry(&self, channel_name: &str) -> Result<Option<IpcStreamTelemetryRecord>, String> {
        let rows = self.ipc_bus_query(
            "SELECT stream_id, channel_name, producer_fw, consumer_fw,
                    rows_transferred, bytes_transferred, rows_per_sec, bytes_per_sec,
                    p50_us, p99_us, recorded_at_ms
             FROM ipc_stream_telemetry
             WHERE channel_name = ?
             ORDER BY recorded_at_ms DESC LIMIT 1",
            serde_json::json!([channel_name]),
        )?;
        if let Some(r) = rows.first() {
            Ok(Some(IpcStreamTelemetryRecord {
                stream_id: r.get("stream_id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                channel_name: r.get("channel_name").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                producer_fw: r.get("producer_fw").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                consumer_fw: r.get("consumer_fw").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                rows_transferred: r.get("rows_transferred").and_then(|v| v.as_u64()).unwrap_or(0),
                bytes_transferred: r.get("bytes_transferred").and_then(|v| v.as_u64()).unwrap_or(0),
                rows_per_sec: r.get("rows_per_sec").and_then(|v| v.as_f64()).unwrap_or(0.0),
                bytes_per_sec: r.get("bytes_per_sec").and_then(|v| v.as_f64()).unwrap_or(0.0),
                p50_us: r.get("p50_us").and_then(|v| v.as_f64()).unwrap_or(0.0),
                p99_us: r.get("p99_us").and_then(|v| v.as_f64()).unwrap_or(0.0),
                recorded_at_ms: r.get("recorded_at_ms").and_then(|v| v.as_i64()).unwrap_or(0),
            }))
        } else {
            Ok(None)
        }
    }

    /// Checks whether a bytecode-grounded, non-vacuous SAT witness exists in `ipc_smt_witnesses`.
    pub fn has_grounded_smt_witness(&self, package_digest: &str, formula_sha256: &str) -> Result<bool, String> {
        let rows = self.ipc_bus_query(
            "SELECT 1 AS hit FROM ipc_smt_witnesses
             WHERE package_digest = ? AND formula_sha256 = ?
               AND bytecode_grounded = 1
               AND non_vacuous_state = 'CONFIRMED_NON_VACUOUS'
               AND sat_status = 'SAT'
             LIMIT 1",
            serde_json::json!([package_digest, formula_sha256]),
        )?;
        Ok(!rows.is_empty())
    }

    /// Finds a matching bytecode-grounded, non-vacuous SAT witness in `ipc_smt_witnesses` for a validation queue job (`PKG-47`).
    pub fn find_matching_grounded_smt_witness(
        &self,
        package_digest: &str,
        target_module: &str,
        target_function: &str,
    ) -> Option<String> {
        if !self.effective_ipc_bus_db_path().exists() {
            return None;
        }
        let rows = self
            .ipc_bus_query(
                "SELECT solver_family FROM ipc_smt_witnesses
                 WHERE bytecode_grounded = 1
                   AND non_vacuous_state = 'CONFIRMED_NON_VACUOUS'
                   AND sat_status = 'SAT'
                   AND (
                       (package_digest = ? AND target_module = ? AND target_function = ?)
                       OR (package_digest = ? AND (target_module = ? OR target_function = ?))
                       OR ((? = '' OR package_digest = '') AND target_module = ? AND target_function = ?)
                   )
                 ORDER BY created_at_ms DESC LIMIT 1",
                serde_json::json!([
                    package_digest,
                    target_module,
                    target_function,
                    package_digest,
                    target_module,
                    target_function,
                    package_digest,
                    target_module,
                    target_function
                ]),
            )
            .ok()?;
        rows.first()
            .and_then(|r| r.get("solver_family"))
            .and_then(|v| v.as_str())
            .map(|s| s.to_string())
    }

    /// Enqueues a semantic Kùzu writeback edge (`TARGETS`/`TESTS_PROPERTY`/`SUPPORTS`/`REFUTES`/`DOCUMENTS`)
    /// for single-writer Python consumption (`F-28`).
    pub fn enqueue_kuzu_writeback_edge(&self, edge: &IpcKuzuWritebackEdge) -> Result<(), String> {
        let now_ms = chrono::Utc::now().timestamp_millis();
        self.ipc_bus_exec_immediate(
            "INSERT INTO ipc_kuzu_writeback_edges (
                job_id, edge_type, src_node_id, dst_node_id, package_digest,
                disposition, consumed_by_kuzu, created_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
            serde_json::json!([
                edge.job_id,
                edge.edge_type,
                edge.src_node_id,
                edge.dst_node_id,
                edge.package_digest,
                edge.disposition,
                now_ms
            ]),
        )?;
        Ok(())
    }

    /// Updates `ipc_controller_heartbeat` in `shadow_ipc_bus.sqlite3` for `:9090` / `:9101` telemetry.
    pub fn update_ipc_controller_heartbeat(&self, hb: &IpcControllerHeartbeat) -> Result<(), String> {
        let now_ms = chrono::Utc::now().timestamp_millis();
        self.ipc_bus_exec_immediate(
            "INSERT OR REPLACE INTO ipc_controller_heartbeat (
                instance_id, cloud_target, total_iterations, bound_local_crates,
                monitor_topology_ok, e1_candidates_seen, e2_witnesses_total,
                e3_bounties_total, falsified_fp_total, unproven_total,
                last_validation_score, updated_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            serde_json::json!([
                hb.instance_id,
                hb.cloud_target,
                hb.total_iterations as i64,
                hb.bound_local_crates as i64,
                if hb.monitor_topology_ok { 1 } else { 0 },
                hb.e1_candidates_seen as i64,
                hb.e2_witnesses_total as i64,
                hb.e3_bounties_total as i64,
                hb.falsified_fp_total as i64,
                hb.unproven_total as i64,
                if hb.last_validation_score.is_finite() { hb.last_validation_score } else { 0.0 },
                now_ms
            ]),
        )?;
        Ok(())
    }

    fn parse_closed_loop_receipt_row(r: &serde_json::Value) -> ClosedLoopCycleReceipt {
        ClosedLoopCycleReceipt {
            run_id: r.get("run_id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
            target: r.get("target").and_then(|v| v.as_str()).unwrap_or("").to_string(),
            invariant_id: r.get("invariant_id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
            leontief_prior: r.get("leontief_prior").and_then(|v| v.as_f64()).unwrap_or(0.0),
            ucb_arm: r.get("ucb_arm").and_then(|v| v.as_str()).unwrap_or("").to_string(),
            verifier_family: r.get("verifier_family").and_then(|v| v.as_str()).unwrap_or("").to_string(),
            verdict: r.get("verdict").and_then(|v| v.as_str()).unwrap_or("").to_string(),
            patched_control: r.get("patched_control").and_then(|v| v.as_str()).unwrap_or("NOT_RUN").to_string(),
            next_decision: r.get("next_decision").and_then(|v| v.as_str()).unwrap_or("").to_string(),
            payload_sha256: r.get("payload_sha256").and_then(|v| v.as_str()).unwrap_or("").to_string(),
            recorded_at_ms: r.get("recorded_at_ms").and_then(|v| v.as_i64()).unwrap_or(0),
        }
    }

    /// Persists a deterministic `ClosedLoopCycleReceipt` into `ipc_closed_loop_receipts`
    /// (`shadow_ipc_bus.sqlite3` STRICT WAL) after validating `payload_sha256` (`PKG-68`).
    pub fn record_closed_loop_receipt(&self, rec: &ClosedLoopCycleReceipt) -> Result<(), String> {
        if !rec.verify_payload_sha256() {
            return Err(format!(
                "ClosedLoopCycleReceipt payload_sha256 mismatch for run_id '{}'",
                rec.run_id
            ));
        }
        let prior = if rec.leontief_prior.is_finite() {
            rec.leontief_prior.clamp(0.0, 0.20)
        } else {
            0.0
        };
        let now_ms = if rec.recorded_at_ms > 0 {
            rec.recorded_at_ms
        } else {
            chrono::Utc::now().timestamp_millis()
        };
        self.ipc_bus_exec_immediate(
            "INSERT OR REPLACE INTO ipc_closed_loop_receipts (
                run_id, target, invariant_id, leontief_prior, ucb_arm, verifier_family,
                verdict, patched_control, next_decision, payload_sha256, recorded_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            serde_json::json!([
                rec.run_id,
                rec.target,
                rec.invariant_id,
                prior,
                rec.ucb_arm,
                rec.verifier_family,
                rec.verdict,
                rec.patched_control,
                rec.next_decision,
                rec.payload_sha256,
                now_ms
            ]),
        )?;
        Ok(())
    }

    /// Fetches a persisted `ClosedLoopCycleReceipt` by deterministic `run_id`.
    pub fn get_closed_loop_receipt(&self, run_id: &str) -> Result<Option<ClosedLoopCycleReceipt>, String> {
        if run_id.trim().is_empty() || !self.effective_ipc_bus_db_path().exists() {
            return Ok(None);
        }
        let rows = self.ipc_bus_query(
            "SELECT run_id, target, invariant_id, leontief_prior, ucb_arm, verifier_family,
                    verdict, patched_control, next_decision, payload_sha256, recorded_at_ms
             FROM ipc_closed_loop_receipts
             WHERE run_id = ? LIMIT 1",
            serde_json::json!([run_id]),
        )?;
        Ok(rows.first().map(Self::parse_closed_loop_receipt_row))
    }

    /// Reads the most recent `limit` `ClosedLoopCycleReceipt` records for closed-loop steering.
    pub fn list_recent_closed_loop_receipts(&self, limit: usize) -> Result<Vec<ClosedLoopCycleReceipt>, String> {
        if !self.effective_ipc_bus_db_path().exists() {
            return Ok(Vec::new());
        }
        let rows = self.ipc_bus_query(
            "SELECT run_id, target, invariant_id, leontief_prior, ucb_arm, verifier_family,
                    verdict, patched_control, next_decision, payload_sha256, recorded_at_ms
             FROM ipc_closed_loop_receipts
             ORDER BY recorded_at_ms DESC LIMIT ?",
            serde_json::json!([limit.clamp(1, 64) as i64]),
        )?;
        Ok(rows.iter().map(Self::parse_closed_loop_receipt_row).collect())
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
        assert!(
            hints.is_empty(),
            "Unavailable Kuzu DB must return honest empty hints (never fabricated W1-W10 guesses), got {:?}",
            hints
        );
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

    #[test]
    fn test_graph_store_movy_adapter_graph_and_neo4j_state_object_node_wiring() {
        let cfg = StorageRouterConfig::from_env();
        assert!(matches!(
            cfg.bq_project.as_str(),
            "shadow-511912"
                | "project-6edb9a2f-24f9-4dec-a8c"
                | "cs-poc-ztew0bop6s0tpsplajemt7d"
        ));
        assert_eq!(cfg.bq_dataset, shadow_graph_store::ACTIVE_BIGQUERY_DATASET);
        assert_eq!(
            StorageRouter::canonical_shm_kuzu_path(),
            shadow_graph_store::MASTER_VM_KUZU_SHM_PATH
        );
        assert_eq!(
            StorageRouter::resolve_store_kind(KnowledgeStoreClass::Codewissen),
            shadow_graph_store::KnowledgeStoreKind::CodewissenStore
        );
        assert_eq!(
            DataPlaneMode::LocalKuzuOffline.to_graph_store_mode(),
            shadow_graph_store::DataPlaneMode::LocalKuzuHotPath
        );

        let (cypher, _params) = StorageRouter::build_daemon_neo4j_cypher_and_params(
            "MISSION-STATE-OBJ-1",
            "INV-001",
            "Cetus",
            "pool",
            "swap",
            1,
            "Movy_Fuzzer",
            0.5,
            0.9,
            "CLEAN_EXECUTION",
            "0x1eab",
            &[],
        );
        assert!(cypher.contains("StateObjectNode"));
        assert!(cypher.contains("-[:WRITES]->(mod_state)"));
        assert!(cypher.contains("-[:READS]->(proto_state)"));

        let tmp_base = std::env::temp_dir().join(format!("shadow_router_movy_graph_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp_base);
        std::fs::create_dir_all(&tmp_base).unwrap();
        let cg_path = tmp_base.join("movy_call_graph.json");
        std::fs::write(
            &cg_path,
            r#"{
                "functions": ["0x1eab::pool::swap", "0x1eab::oracle::get_price"],
                "calls": [["0x1eab::pool::swap", "0x1eab::oracle::get_price"]]
            }"#,
        )
        .unwrap();
        let router = StorageRouter::new(cfg);
        let (edges, findings) = router
            .ingest_movy_internal_type_graph_and_static_findings(&cg_path, None)
            .expect("MovyGraphParser call_graph JSON should parse cleanly");
        assert_eq!(edges, 1);
        assert_eq!(findings, 0);
        let _ = std::fs::remove_dir_all(&tmp_base);
    }

    #[test]
    fn test_f33_write_movy_ipc_control_non_destructive_merge_and_checkpoint_norm() {
        let tmp_base = std::env::temp_dir().join(format!("shadow_router_f33_merge_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp_base);
        let ipc_dir = tmp_base.join("ipc");
        let oracles_dir = ipc_dir.join("oracles");
        std::fs::create_dir_all(&oracles_dir).unwrap();
        let oracle_file = oracles_dir.join("shadow_oracle_cetus_clmm.move");
        std::fs::write(&oracle_file, "module shadow_oracle::cetus_clmm {}").unwrap();

        let existing_path = ipc_dir.join("movy_control_cetus_clmm.json");
        std::fs::write(
            &existing_path,
            serde_json::json!({
                "invariants": [{"id": "INV-CETUS-SHLW-01", "expr": "post >= pre"}],
                "auto_combos": [{"producer": "cetus::pool::swap", "monetizer": "navi::lending::liquidate"}],
                "grounded_smt_files": ["/dev/shm/shadow_ipc/grounded_smt_queue/cetus_shlw.smt2"],
                "non_triplet_mode": true,
                "asi_arch_fitness": 0.9125,
                "four_maps_snapshot_sha256": "abc123def456",
                "nonlinear_metrics": {"loop_centrality": 1.42},
                "ptb_commands": ["cetus::pool::flash_swap"],
                "kuzu_hints": ["W9:clmm_tick_crossing"],
                "magic_numbers": ["4294967296"],
                "function_scores": {"cetus::math::checked_shlw": 999, "pool::swap": 980}
            })
            .to_string(),
        )
        .unwrap();

        let cfg = StorageRouterConfig {
            base_data_dir: tmp_base.clone(),
            ipc_dir: Some(ipc_dir.clone()),
            isolated_mode: true,
            ..Default::default()
        };
        let router = StorageRouter::new(cfg);
        let seed = crate::search_space_4d::ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "pool",
            "swap",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            339_738_000,
            7,
            0,
        );
        let written = router
            .write_movy_ipc_control_with_graph_weights(
                "cetus_clmm",
                &seed,
                "Movy_Fuzzer",
                0.75,
                0.90,
                -0.15,
                &["pool::repay_flash_swap".to_string()],
                &["18446744073709551616".to_string()],
                1,
                0.8,
                &["W1:writes_shared".to_string()],
                0.1,
            )
            .expect("F-33 merge write must succeed");
        let doc: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(&written).unwrap()).unwrap();
        assert_eq!(doc["checkpoint"], 341_905_794);
        assert_eq!(doc["non_triplet_mode"], true);
        assert_eq!(doc["invariants"].as_array().unwrap().len(), 1);
        assert_eq!(doc["auto_combos"].as_array().unwrap().len(), 1);
        assert_eq!(doc["grounded_smt_files"].as_array().unwrap().len(), 1);
        assert_eq!(doc["asi_arch_fitness"], 0.9125);
        assert_eq!(doc["four_maps_snapshot_sha256"], "abc123def456");
        assert_eq!(doc["nonlinear_metrics"]["loop_centrality"], 1.42);
        assert_eq!(doc["function_scores"]["cetus::math::checked_shlw"], 999);
        assert!(doc["function_scores"]["pool::swap"].as_u64().unwrap() >= 980);
        assert!(doc["ptb_commands"]
            .as_array()
            .unwrap()
            .iter()
            .any(|v| v.as_str() == Some("cetus::pool::flash_swap")));
        assert!(doc["kuzu_hints"]
            .as_array()
            .unwrap()
            .iter()
            .any(|v| v.as_str() == Some("W9:clmm_tick_crossing")));
        assert!(doc["magic_numbers"]
            .as_array()
            .unwrap()
            .iter()
            .any(|v| v.as_str() == Some("4294967296")));
        assert!(doc["flash_venue"].as_str().is_some_and(|s| !s.is_empty()));
        assert_eq!(
            doc["extra_oracle_source"].as_str(),
            Some(oracle_file.to_str().unwrap())
        );

        let _ = std::fs::remove_dir_all(&tmp_base);
    }

    #[test]
    fn test_pkg132_helixdb_readonly_query_and_fail_open() {
        let missing = std::env::temp_dir().join(format!(
            "shadow_pkg132_helix_missing_{}.sqlite3",
            std::process::id()
        ));
        let _ = std::fs::remove_file(&missing);
        let empty = super::query_helix_graph_vector_readonly_at(
            &missing,
            "cetus",
            "pool",
            "swap",
            0.50,
            5,
        );
        assert_eq!(empty.helix_hits, 0);
        assert_eq!(empty.status, "UNAVAILABLE");

        let db_path = std::env::temp_dir().join(format!(
            "shadow_pkg132_helix_test_{}.sqlite3",
            std::process::id()
        ));
        let _ = std::fs::remove_file(&db_path);
        let py_bin = super::resolve_sqlite_python_bin();
        let seed_script = r#"
import hashlib, sqlite3, sys, time
db_path = sys.argv[1]
def hv64(protocol, channel, defect_class, target_fn=""):
    def _seed(label, rot):
        words = []
        for blk in range(16):
            d = hashlib.sha256(f"SHADOW_HDC_V1|{label}|{blk}".encode("utf-8")).digest()
            for off in range(0, 32, 8):
                w = int.from_bytes(d[off:off+8], "little")
                if rot:
                    w = ((w << rot) | (w >> (64 - rot))) & 0xFFFFFFFFFFFFFFFF
                words.append(w)
        return words
    p = _seed(f"PROTO:{protocol.lower()}", 0)
    c = _seed(f"CHAN:{channel.lower()}", 1)
    d = _seed(f"DEFECT:{defect_class.upper()}", 3)
    f = _seed(f"FN:{target_fn.lower()}", 7)
    out = bytearray(512)
    for i in range(64):
        out[i*8:(i+1)*8] = (p[i] ^ c[i] ^ d[i] ^ f[i]).to_bytes(8, "little")
    return bytes(out)

conn = sqlite3.connect(db_path)
conn.execute("""
CREATE TABLE IF NOT EXISTS helix_nodes (
    node_id TEXT PRIMARY KEY,
    node_kind TEXT NOT NULL,
    protocol TEXT NOT NULL,
    channel TEXT NOT NULL,
    hdc_hv64 BLOB NOT NULL,
    updated_at_ms INTEGER NOT NULL
) STRICT;
""")
now_ms = int(time.time() * 1000)
conn.execute(
    "INSERT INTO helix_nodes VALUES (?, ?, ?, ?, ?, ?)",
    ("cetus::pool::swap", "DualGraphNode", "cetus", "pool", hv64("cetus", "pool", "Node", "swap"), now_ms),
)
conn.commit()
conn.close()
"#;
        let out = std::process::Command::new(&py_bin)
            .args(["-c", seed_script, &db_path.to_string_lossy()])
            .output()
            .expect("seed temp helix sqlite3");
        assert!(out.status.success(), "stderr: {}", String::from_utf8_lossy(&out.stderr));

        let res = super::query_helix_graph_vector_readonly_at(
            &db_path,
            "cetus",
            "pool",
            "swap",
            0.90,
            5,
        );
        assert_eq!(res.status, "OK");
        assert!(res.helix_hits >= 1, "expected helix_hits >= 1, got {:?}", res);
        assert!(res.max_similarity >= 0.99, "expected exact HDC match, got {:?}", res);
        assert!(res.cluster_dedup_score > 0.0 && res.cluster_dedup_score <= 1.0);
        let _ = std::fs::remove_file(&db_path);
    }
}

/// Summary of a lock-free read-only HelixDB `helix_graph_vector.sqlite3` HDC lookup (`PKG-132`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HelixQuerySummary {
    pub status: String,
    pub helix_hits: usize,
    pub protocol_match_count: usize,
    pub total_nodes_scanned: usize,
    pub max_similarity: f64,
    pub cluster_dedup_score: f64,
    pub top_node_ids: Vec<String>,
}

impl Default for HelixQuerySummary {
    fn default() -> Self {
        Self {
            status: "UNAVAILABLE".to_string(),
            helix_hits: 0,
            protocol_match_count: 0,
            total_nodes_scanned: 0,
            max_similarity: 0.0,
            cluster_dedup_score: 0.0,
            top_node_ids: Vec::new(),
        }
    }
}

/// Executes a lock-free read-only query against `helix_graph_vector.sqlite3` matching the
/// exact 4,096-bit (64 x u64 LE) `hdc_hv64` role-filler XOR signature from
/// `edge_memory/sync_unified_multi_graph.py`.
pub fn query_helix_graph_vector_readonly_at(
    db_path: &Path,
    protocol: &str,
    module: &str,
    function: &str,
    min_similarity: f64,
    top_k: usize,
) -> HelixQuerySummary {
    if !db_path.is_file() {
        return HelixQuerySummary::default();
    }
    let py_bin = resolve_sqlite_python_bin();
    let py_script = r#"
import hashlib, json, sqlite3, sys
from urllib.parse import quote

db_path, proto, mod, fn_name, min_sim_s, top_k_s = sys.argv[1:7]
min_sim = float(min_sim_s)
top_k = max(1, int(top_k_s))

def compute_hv64(protocol, channel, defect_class, target_fn=""):
    def _seed(label, rot):
        words = []
        for blk in range(16):
            d = hashlib.sha256(f"SHADOW_HDC_V1|{label}|{blk}".encode("utf-8")).digest()
            for off in range(0, 32, 8):
                w = int.from_bytes(d[off:off+8], "little")
                if rot:
                    w = ((w << rot) | (w >> (64 - rot))) & 0xFFFFFFFFFFFFFFFF
                words.append(w)
        return words
    p = _seed(f"PROTO:{protocol.lower()}", 0)
    c = _seed(f"CHAN:{channel.lower()}", 1)
    d = _seed(f"DEFECT:{defect_class.upper()}", 3)
    f = _seed(f"FN:{target_fn.lower()}", 7)
    return [p[i] ^ c[i] ^ d[i] ^ f[i] for i in range(64)]

q_words = compute_hv64(proto, mod or "DualGraph", "Node", fn_name)
proto_lc = proto.lower().strip()
mod_lc = mod.lower().strip()
fn_lc = fn_name.lower().strip()

norm_path = db_path.replace("\\", "/")
uri = f"file:{quote(norm_path, safe='/:')}?mode=ro"
conn = sqlite3.connect(uri, uri=True, timeout=2.0)
try:
    conn.execute("PRAGMA query_only=ON;")
    conn.execute("PRAGMA busy_timeout=2000;")
    rows = conn.execute(
        "SELECT node_id, node_kind, protocol, channel, hdc_hv64 FROM helix_nodes LIMIT 4096"
    ).fetchall()
finally:
    conn.close()

hits = []
proto_matches = 0
max_sim = 0.0
for nid, _nkind, nproto, nchan, hv_blob in rows:
    nid_s = str(nid)
    nid_lc = nid_s.lower()
    np_lc = str(nproto).lower()
    nc_lc = str(nchan).lower()
    sim = 0.0
    if isinstance(hv_blob, (bytes, bytearray)) and len(hv_blob) == 512:
        ham = 0
        for i in range(64):
            w = int.from_bytes(hv_blob[i*8:(i+1)*8], "little")
            ham += (q_words[i] ^ w).bit_count()
        sim = 1.0 - (ham / 4096.0)
        if sim > max_sim:
            max_sim = sim
    is_proto = bool(proto_lc and (proto_lc in np_lc or proto_lc in nid_lc))
    is_mod_fn = bool((mod_lc and (mod_lc in nc_lc or mod_lc in nid_lc)) or (fn_lc and fn_lc in nid_lc))
    if is_proto:
        proto_matches += 1
    if sim >= min_sim or (is_proto and is_mod_fn):
        hits.append((round(sim, 6), nid_s))

hits.sort(key=lambda x: (-x[0], x[1]))
top_ids = [nid for _, nid in hits[:top_k]]
dedup_score = min(1.0, max(0.0, round(max_sim, 6)))
print(json.dumps({
    "status": "OK",
    "helix_hits": len(hits),
    "protocol_match_count": proto_matches,
    "total_nodes_scanned": len(rows),
    "max_similarity": round(max_sim, 6),
    "cluster_dedup_score": dedup_score,
    "top_node_ids": top_ids,
}))
"#;
    let mut cmd = std::process::Command::new(&py_bin);
    cmd.args([
        "-c",
        py_script,
        &db_path.to_string_lossy(),
        protocol,
        module,
        function,
        &format!("{min_similarity:.4}"),
        &top_k.max(1).to_string(),
    ]);
    let Ok(out) = run_command_with_timeout(cmd, Duration::from_secs(3)) else {
        return HelixQuerySummary::default();
    };
    if !out.status.success() {
        return HelixQuerySummary::default();
    }
    serde_json::from_slice::<HelixQuerySummary>(&out.stdout).unwrap_or_default()
}
