// Strangler-Fig submodule: public API is re-exported by storage_router/mod.rs.
use super::*;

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
    recorded_at_ms        INTEGER NOT NULL,
    generation_id         TEXT NOT NULL DEFAULT '',
    snapshot_sha256       TEXT NOT NULL DEFAULT '',
    checkpoint_seq        INTEGER NOT NULL DEFAULT 0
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

struct PersistentSqliteWorker {
    child: std::process::Child,
    stdin: std::io::BufWriter<std::process::ChildStdin>,
    rx: std::sync::mpsc::Receiver<std::io::Result<String>>,
}

const PERSISTENT_SQLITE_WORKER_PY: &str = r#"
import json, os, sqlite3, sys
conns = {}
def get_conn(dbp, busy_timeout_ms):
    rp = os.path.realpath(dbp)
    c = conns.get(rp)
    if c is None:
        parent = os.path.dirname(rp)
        if parent:
            os.makedirs(parent, exist_ok=True)
        c = sqlite3.connect(rp, timeout=busy_timeout_ms / 1000.0, isolation_level=None)
        c.execute("PRAGMA journal_mode = WAL")
        c.execute("PRAGMA synchronous = NORMAL")
        c.execute("PRAGMA wal_autocheckpoint = 0")
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA temp_store = MEMORY")
        conns[rp] = c
    # PRAGMA busy_timeout accepts a numeric literal, not a bound parameter.
    # The value is normalized to an integer before reaching this worker.
    c.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")
    return c
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
        dbp = req["db_path"]
        op = req["op"]
        busy_timeout_ms = max(0, min(8000, int(req.get("busy_timeout_ms", 2000))))
        c = get_conn(dbp, busy_timeout_ms)
        params = [sqlite3.Binary(bytes.fromhex(p["__blob_hex__"])) if isinstance(p, dict) and "__blob_hex__" in p else p for p in req.get("params", [])]
        if op == "exec_script":
            # Keep the canonical DDL's standalone 5s default for direct
            # rusqlite callers, but never let it override this RPC's budget.
            script = req["sql"].replace(
                "PRAGMA busy_timeout = 5000;",
                f"PRAGMA busy_timeout = {busy_timeout_ms};",
            )
            c.executescript(script)
            c.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")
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
        .map_err(|e| {
            format!(
                "Failed to spawn persistent SQLite WAL worker ({}): {}",
                py_bin, e
            )
        })?;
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
        let rpc_started = std::time::Instant::now();
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        // PKG163 CROSSCUT: mutex backpressure, SQLite's own busy handler and
        // both possible worker attempts share ONE total RPC deadline.  The
        // remaining budget is sent to Python so SQLite never waits behind the
        // caller's deadline with its former independent five-second timeout.
        let bounded_ms = |name: &str, default: u64| -> u64 {
            std::env::var(name)
                .ok()
                .and_then(|v| v.trim().parse::<u64>().ok())
                .unwrap_or(default)
                .clamp(250, 8000)
        };
        let busy_timeout_ms = bounded_ms("SHADOW_SQLITE_RPC_BUSY_TIMEOUT_MS", 2000);
        let rpc_timeout_ms = bounded_ms("SHADOW_SQLITE_RPC_TIMEOUT_MS", 2000);
        let rpc_deadline = rpc_started + std::time::Duration::from_millis(rpc_timeout_ms);
        let busy_deadline =
            rpc_started + std::time::Duration::from_millis(busy_timeout_ms.min(rpc_timeout_ms));
        let mut guard = loop {
            match persistent_sqlite_worker_slot().try_lock() {
                Ok(guard) => break guard,
                Err(std::sync::TryLockError::Poisoned(poisoned)) => {
                    // recover a poisoned worker slot instead of blocking
                    break poisoned.into_inner();
                }
                Err(std::sync::TryLockError::WouldBlock) => {
                    let now = std::time::Instant::now();
                    if now >= busy_deadline || now >= rpc_deadline {
                        return Err(format!(
                            "SQLite WAL worker busy within total RPC budget {}ms (lock cap {}ms)",
                            rpc_timeout_ms, busy_timeout_ms
                        ));
                    }
                    let sleep_for = std::time::Duration::from_millis(25)
                        .min(busy_deadline.saturating_duration_since(now))
                        .min(rpc_deadline.saturating_duration_since(now));
                    std::thread::sleep(sleep_for);
                }
            }
        };

        for attempt in 0..2 {
            if guard.is_none() {
                *guard = Some(spawn_persistent_sqlite_worker(&py_bin)?);
            }
            let remaining = rpc_deadline.saturating_duration_since(std::time::Instant::now());
            if remaining.is_zero() {
                return Err(format!(
                    "SQLite WAL RPC total time budget exhausted ({}ms)",
                    rpc_timeout_ms
                ));
            }
            let remaining_ms = u64::try_from(remaining.as_millis())
                .unwrap_or(u64::MAX)
                .max(1);
            let sqlite_budget_ms = remaining_ms.min(busy_timeout_ms);
            let mut budgeted_req = req.clone();
            let request_object = budgeted_req
                .as_object_mut()
                .ok_or_else(|| "SQLite WAL RPC request must be a JSON object".to_string())?;
            request_object.insert(
                "busy_timeout_ms".to_string(),
                serde_json::Value::from(sqlite_budget_ms),
            );
            let line_payload = format!("{}\n", budgeted_req);
            if let Some(worker) = guard.as_mut() {
                let write_ok = worker.stdin.write_all(line_payload.as_bytes()).is_ok()
                    && worker.stdin.flush().is_ok();
                if write_ok {
                    // Spawn and pipe I/O consume the same total budget too;
                    // never reuse the attempt's earlier, longer remainder.
                    let remaining =
                        rpc_deadline.saturating_duration_since(std::time::Instant::now());
                    match worker.rx.recv_timeout(remaining) {
                        Ok(Ok(resp_line)) if !resp_line.trim().is_empty() => {
                            let parsed: serde_json::Value = serde_json::from_str(resp_line.trim())
                                .map_err(|e| {
                                    format!("Invalid SQLite WAL worker response: {}", e)
                                })?;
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
                            eprintln!(
                                "[sqlite_wal_rpc] Total RPC deadline {}ms reached (SQLite busy_timeout {}ms); killing worker child",
                                rpc_timeout_ms, sqlite_budget_ms
                            );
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
                    return Err(format!(
                        "Persistent SQLite WAL worker communication failed after respawn within total RPC budget {}ms",
                        rpc_timeout_ms
                    ));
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
            std::fs::create_dir_all(parent).map_err(|e| {
                format!(
                    "Failed creating IPC bus directory {}: {}",
                    parent.display(),
                    e
                )
            })?;
        }
        self.sqlite_wal_rpc(serde_json::json!({
            "db_path": bus_path.display().to_string(),
            "op": "exec_script",
            "sql": SHADOW_IPC_BUS_SCHEMA_SQL,
        }))?;
        Ok(bus_path)
    }

    /// Executes an immediate SQLite WAL write (`BEGIN IMMEDIATE ... COMMIT`) on `shadow_ipc_bus.sqlite3`.
    pub fn ipc_bus_exec_immediate(
        &self,
        sql: &str,
        params: serde_json::Value,
    ) -> Result<u64, String> {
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
    pub fn ipc_bus_query(
        &self,
        sql: &str,
        params: serde_json::Value,
    ) -> Result<Vec<serde_json::Value>, String> {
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
            || !crate::parallax_fork::CapabilityGuard::is_valid_callable_function_name(
                &job.target_function,
            )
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
                    job_id: row
                        .get("job_id")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    property_id: row
                        .get("property_id")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    target_protocol: row
                        .get("target_protocol")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    target_module: row
                        .get("target_module")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    target_function: row
                        .get("target_function")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    package_digest: row
                        .get("package_digest")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    checkpoint: row.get("checkpoint").and_then(|v| v.as_u64()).unwrap_or(0),
                    primary_tool: row
                        .get("primary_tool")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    primary_family: row
                        .get("primary_family")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string(),
                    secondary_tool: row
                        .get("secondary_tool")
                        .and_then(|v| v.as_str())
                        .map(|s| s.to_string()),
                    secondary_family: row
                        .get("secondary_family")
                        .and_then(|v| v.as_str())
                        .map(|s| s.to_string()),
                    witness_families_mask: row
                        .get("witness_families_mask")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0),
                    non_vacuous_verified: row
                        .get("non_vacuous_verified")
                        .and_then(|v| v.as_i64())
                        .unwrap_or(0)
                        == 1,
                    status: "CLAIMED".to_string(),
                    patched_control_executed: row
                        .get("patched_control_executed")
                        .and_then(|v| v.as_i64())
                        .unwrap_or(0)
                        == 1,
                    patched_control: row
                        .get("patched_control")
                        .and_then(|v| v.as_str())
                        .unwrap_or("NOT_RUN")
                        .to_string(),
                    evidence_tier: row
                        .get("evidence_tier")
                        .and_then(|v| v.as_str())
                        .unwrap_or("E1")
                        .to_string(),
                    net_delta_usd: row
                        .get("net_delta_usd")
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.0),
                    patched_profit_usd: row.get("patched_profit_usd").and_then(|v| v.as_f64()),
                    bayes_confidence: row
                        .get("bayes_confidence")
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.0),
                    verifier_signoff: row
                        .get("verifier_signoff")
                        .and_then(|v| v.as_i64())
                        .unwrap_or(0)
                        == 1,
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
                if outcome.patched_control_executed {
                    1
                } else {
                    0
                },
                outcome.patched_control,
                outcome.evidence_tier,
                if outcome.net_delta_usd.is_finite() {
                    outcome.net_delta_usd
                } else {
                    0.0
                },
                outcome.patched_profit_usd.filter(|v| v.is_finite()),
                if outcome.bayes_confidence.is_finite() {
                    outcome.bayes_confidence
                } else {
                    0.0
                },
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
        let executed = row
            .get("patched_control_executed")
            .and_then(|v| v.as_i64())
            .unwrap_or(0)
            == 1;
        if !executed {
            return None;
        }
        if let Some(p) = row.get("patched_profit_usd").and_then(|v| v.as_f64()) {
            return Some(p);
        }
        match row
            .get("patched_control")
            .and_then(|v| v.as_str())
            .unwrap_or("NOT_RUN")
        {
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
            self.config
                .base_data_dir
                .join("data/memory/helix_graph_vector.sqlite3"),
            self.config
                .base_data_dir
                .join("memory/helix_graph_vector.sqlite3"),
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
        .and_then(|rows| {
            rows.first()
                .and_then(|r| r.get("verifier_signoff").and_then(|v| v.as_i64()))
        })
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
    pub fn record_framework_observation(
        &self,
        rec: &IpcFrameworkObservationRecord,
    ) -> Result<(), String> {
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
    pub fn get_latest_stream_telemetry(
        &self,
        channel_name: &str,
    ) -> Result<Option<IpcStreamTelemetryRecord>, String> {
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
                stream_id: r
                    .get("stream_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string(),
                channel_name: r
                    .get("channel_name")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string(),
                producer_fw: r
                    .get("producer_fw")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string(),
                consumer_fw: r
                    .get("consumer_fw")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string(),
                rows_transferred: r
                    .get("rows_transferred")
                    .and_then(|v| v.as_u64())
                    .unwrap_or(0),
                bytes_transferred: r
                    .get("bytes_transferred")
                    .and_then(|v| v.as_u64())
                    .unwrap_or(0),
                rows_per_sec: r
                    .get("rows_per_sec")
                    .and_then(|v| v.as_f64())
                    .unwrap_or(0.0),
                bytes_per_sec: r
                    .get("bytes_per_sec")
                    .and_then(|v| v.as_f64())
                    .unwrap_or(0.0),
                p50_us: r.get("p50_us").and_then(|v| v.as_f64()).unwrap_or(0.0),
                p99_us: r.get("p99_us").and_then(|v| v.as_f64()).unwrap_or(0.0),
                recorded_at_ms: r
                    .get("recorded_at_ms")
                    .and_then(|v| v.as_i64())
                    .unwrap_or(0),
            }))
        } else {
            Ok(None)
        }
    }

    /// Checks whether a bytecode-grounded, non-vacuous SAT witness exists in `ipc_smt_witnesses`.
    pub fn has_grounded_smt_witness(
        &self,
        package_digest: &str,
        formula_sha256: &str,
    ) -> Result<bool, String> {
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
    pub fn update_ipc_controller_heartbeat(
        &self,
        hb: &IpcControllerHeartbeat,
    ) -> Result<(), String> {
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
                if hb.last_validation_score.is_finite() {
                    hb.last_validation_score
                } else {
                    0.0
                },
                now_ms
            ]),
        )?;
        Ok(())
    }
}
