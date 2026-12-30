-- ============================================================================
-- SHADOW IPC Bus Contract -- VERSION-BOUND MIRROR (PKG161 P0-4, 2026-12-29)
-- ============================================================================
-- CONTRACT VERSION: v27.0-pkg161-buscontract
-- SOURCE OF TRUTH: rust_controller/src/storage_router/sqlite_bus.rs
--   (const SHADOW_IPC_BUS_SCHEMA_SQL -- Rust is the productive bus writer).
-- This file is a VERBATIM mirror of that constant: every table, column,
-- CHECK status value and index MUST match byte-for-byte after whitespace
-- normalization.  Drift is a contract violation and fails
-- tests/test_pkg161_ipc_bus_schema_contract.py (roundtrip + parity).
-- Column/status-name drift between this file and any reader/bridge is
-- exactly ERR-BUS-03/04: readers select columns that do not exist.
--
-- WRITER OWNERSHIP (PKG161 P0-5, single writer per state):
--   * ipc_framework_observations: RUST is the single productive row writer
--     (rust_controller persist_framework_observation, INSERT OR IGNORE,
--     immutable per run_id).  Movy/framework runs and orchestrators are
--     SOURCE/TRIGGER only -- they never write bus rows.  The Python
--     projection (edge_memory.sync_unified_multi_graph.
--     project_framework_observation_arrow_wal) is restricted to ISOLATED
--     staging/test IPC dirs (graph feedback loop + tests), never the
--     productive /dev/shm bus: no dual writer on one state path.
--   * ipc_movy_control: Rust ingests source control docs; the Python
--     control-channel bridge is the single PYTHON writer (writer lock,
--     scripts/ops/shadow_control_channel_bridge.py) and reorders selectors
--     only.
--   * leontief_ucb1_* generation/assignment/receipt tables: the graph
--     feedback loop writer under its generation lock (PKG-148 CR3/CR4).
-- Exporter rule: shadow_prometheus_exporter.py MUST open via
-- file:<path>?mode=ro (0 writes, 0 WAL creation).
-- ============================================================================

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
