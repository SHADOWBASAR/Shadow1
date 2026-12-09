-- Canonical SQLite STRICT WAL Bus Schema (/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3)
-- Reference: shadow1_full_architecture_master_plan.md §28.2, §28.3 & ERR-BUS-03/04/06
-- Exporter rule: shadow_prometheus_exporter.py MUST open via file:<path>?mode=ro (0 writes, 0 WAL creation).

PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS ipc_movy_control (
    target_slug TEXT PRIMARY KEY,
    package_digest TEXT NOT NULL,
    checkpoint_seq INTEGER NOT NULL,
    control_payload_blob BLOB NOT NULL,
    top_privilege_fns TEXT NOT NULL,
    updated_at_ms INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_smt_witnesses (
    witness_id TEXT PRIMARY KEY,
    target_slug TEXT NOT NULL,
    package_digest TEXT NOT NULL,
    module_fn TEXT NOT NULL,
    checkpoint_seq INTEGER NOT NULL,
    grounded_only INTEGER NOT NULL CHECK (grounded_only IN (0, 1)),
    solver_name TEXT NOT NULL,
    qf_bv256_model_blob BLOB NOT NULL,
    created_at_ms INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_validation_queue (
    job_id TEXT PRIMARY KEY,
    target_slug TEXT NOT NULL,
    package_digest TEXT NOT NULL,
    module_fn TEXT NOT NULL,
    witness_families_mask INTEGER NOT NULL,
    bayes_posterior REAL NOT NULL,
    unpatched_cp INTEGER NOT NULL DEFAULT 339738000,
    patched_cp INTEGER NOT NULL DEFAULT 341905794,
    ptb_bcs_bytes BLOB NOT NULL,
    validation_status TEXT NOT NULL CHECK (validation_status IN ('PENDING', 'CLAIMED', 'CONFIRMED_E2', 'CONFIRMED_E3', 'REFUTED_CONTROL', 'ERROR')),
    updated_at_ms INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_cross_protocol_ptb_seeds (
    seed_id TEXT PRIMARY KEY,
    combo_id TEXT NOT NULL,
    protocols_csv TEXT NOT NULL,
    hop_count INTEGER NOT NULL,
    ptb_bcs_bytes BLOB NOT NULL,
    expected_invariant_id TEXT NOT NULL,
    created_at_ms INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_kuzu_writeback_edges (
    edge_id TEXT PRIMARY KEY,
    src_node_key TEXT NOT NULL,
    dst_node_key TEXT NOT NULL,
    edge_kind TEXT NOT NULL CHECK (edge_kind IN ('SUPPORTS', 'REFUTES', 'PROPAGATES_TO')),
    weight_delta REAL NOT NULL,
    evidence_class TEXT NOT NULL CHECK (evidence_class IN ('E1', 'E2', 'E3', 'REFUTED')),
    applied_to_kuzu INTEGER NOT NULL DEFAULT 0,
    created_at_ms INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_controller_heartbeat (
    instance_id TEXT PRIMARY KEY,
    git_head_sha TEXT NOT NULL,
    exe_sha256 TEXT NOT NULL,
    cwd_path TEXT NOT NULL,
    active_workers INTEGER NOT NULL,
    kuzu_healthy_targets INTEGER NOT NULL,
    updated_at_ms INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS ipc_stream_telemetry (
    span_id TEXT PRIMARY KEY,
    framework_id TEXT NOT NULL,
    target_slug TEXT NOT NULL,
    outcome_class INTEGER NOT NULL CHECK (outcome_class BETWEEN 1 AND 6),
    info_gain_bits REAL NOT NULL,
    duration_ms INTEGER NOT NULL,
    ig_per_sec REAL NOT NULL,
    recorded_at_ms INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS bq_delta_outbox (
    outbox_id TEXT PRIMARY KEY,
    entity_kind TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    payload_bytes BLOB NOT NULL,
    synced_cloud INTEGER NOT NULL DEFAULT 0,
    created_at_ms INTEGER NOT NULL
) STRICT;

CREATE VIEW IF NOT EXISTS ipc_streaming_telemetry AS
SELECT
    span_id,
    framework_id,
    target_slug,
    outcome_class,
    info_gain_bits,
    duration_ms,
    ig_per_sec,
    recorded_at_ms
FROM ipc_stream_telemetry;

-- PKG-99 additive, isolated framework observation lane. No JSON payloads or
-- evidence promotion: the framework's measured run is immutable by run_id.
CREATE TABLE IF NOT EXISTS ipc_framework_observations (
    run_id TEXT PRIMARY KEY,
    framework_id TEXT NOT NULL,
    target_slug TEXT NOT NULL,
    module_fn TEXT NOT NULL,
    defect_class TEXT NOT NULL,
    reward_class TEXT NOT NULL CHECK (reward_class IN ('CLASS2_COVERAGE', 'CLASS3_REFUTED', 'TIMEOUT', 'ERROR', 'UNPROVEN', 'CALIBRATION_ONLY')),
    observed_delta REAL NOT NULL CHECK (observed_delta >= 0.0),
    source_sha256 TEXT NOT NULL CHECK (length(source_sha256) = 64),
    observed_at_ms INTEGER NOT NULL CHECK (observed_at_ms > 0)
) STRICT;
