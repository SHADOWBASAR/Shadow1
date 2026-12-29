//! PKG-148 CR3 regression: fail-closed live Leontief-UCB1 next-assignments
//! reader on the shared STRICT SQLite WAL bus contract for
//! `ipc/shadow_ipc_bus.sqlite3` (fully replaces the former JSON artifact
//! reader; no JSON steering artifact and no JSON priors re-read remains in the
//! Rust steering path).
//!
//! Contract under test (daemon steering input, NOT a second scheduler):
//! - The reader opens the bus strictly read-only (rusqlite READ_ONLY open
//!   flags, `PRAGMA query_only=ON`, `PRAGMA trusted_schema=OFF`,
//!   `PRAGMA foreign_keys=ON`) and validates the exact STRICT schema
//!   (columns, types, NOT NULL, PK/FK/CHECK/UNIQUE constraint tokens, WAL
//!   journal) before reading anything.
//! - Only a fully verified generation whose identity (snapshot_sha256 +
//!   checkpoint_seq) exactly matches the generation binding of the ALREADY
//!   loaded Leontief priors (SBF/Arrow via
//!   `load_leontief_atlas_priors_and_generation`; a mixed generation fails
//!   closed in `resolve_unique_leontief_priors_generation`) yields
//!   rank-ordered `target_key` candidates.
//! - Gate matrix (CR4): the GLOBALLY newest `write_seq` row is queried
//!   first without a generation filter, then its status/generation are
//!   checked; the generation binds via `generation_id` == the loaded
//!   priors' `snapshot_sha256` (never via `source_priors_sha256`, the
//!   source export file hash), a newest non-SUCCESS row without
//!   reconstructable identity blocks every older SUCCESS,
//!   `status` == 'SUCCESS', `reward_policy` exactly 'zero' (CR2),
//!   `receipts_verified` == 1, `gamma` == 0.95 and
//!   `exploration_reserve_ratio` == 0.15 (1e-12 band), primal/adjoint
//!   residua <= 1e-9, `updated_at` fresh within the default 240s TTL,
//!   `schema_version` == 1, and non-empty deduplicated `target_keys`
//!   (cap 24) ordered by the exact `assignment.rank` column (negative
//!   rank => closed).
//! - CR3 rank clamp: the live rank acts as a tie-breaker strictly AFTER the
//!   bounded (0.02, 2.5) mission score, so rank differences also decide at
//!   both clamp bounds without ever violating the cap; both directions are
//!   tested at the upper and the lower limit.
//! - CR4 (uniform `execution_target_key`, never double-prefixing an already
//!   qualified target) is covered in `pkg148_leontief_ucb.rs`.
//!
//! All fixtures are synthetic STRICT SQLite WAL databases written to
//! process-unique temp dirs by a contract-faithful test writer (WAL journal,
//! `PRAGMA foreign_keys=ON`, `BEGIN IMMEDIATE`, one transaction per
//! generation including schema init on the first, monotonic `write_seq`,
//! ERROR generations with `receipts_verified=0` and empty assignments).
//! No production DB/VM/service is touched, no oracle or gate logic changes,
//! and the real export under data/memory stays strictly read-only.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use rusqlite::{params, Connection, TransactionBehavior};
use shadow_rust_controller::bandit_policy::LeontiefAtlasPrior;
use shadow_rust_controller::mission_filter::{
    encode_leontief_atlas_priors_sbf, jetson_generation_can_merge, leontief_ucb1_live_ranked_bonus,
    load_leontief_atlas_priors_and_generation, load_verified_leontief_ucb1_next_assignments,
    prepend_leontief_ucb1_live_candidates, resolve_unique_leontief_priors_generation,
    select_next_adaptive_mission_idx_with_grounding_and_live_ranks, LeontiefUcb1LiveAssignments,
    LeontiefUcb1LiveRankedCandidate, LEONTIEF_UCB1_BUS_SCHEMA_VERSION,
    LEONTIEF_UCB1_GENERATION_TTL_SECS, LEONTIEF_UCB1_LIVE_RANK0_BONUS,
    LEONTIEF_UCB1_MAX_LIVE_CANDIDATES, SHADOW_IPC_BUS_DB_FILE,
};
use shadow_rust_controller::scheduler_mmode::{
    QueueGeneration, SPARSE_LEONTIEF_RESIDUUM_TOLERANCE, UCB1_DISCOUNT_GAMMA,
    UCB1_EXPLORATION_RESERVE_RATIO,
};
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::storage_router::PersistedFeedbackState;

/// Structurally valid 64-hex snapshot identity shared by the fixture pair.
const SNAPSHOT: &str = "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90";
/// Structurally valid alternate snapshot identity (stale-generation fixture).
const OTHER_SNAPSHOT: &str = "f0e1d2c3b4a5968778695a4b3c2d1e0f1e2d3c4b5a69788796a5b4c3d2e1f0aa";
const EDGES_SHA: &str = "0f1e2d3c4b5a69788796a5b4c3d2e1f0f0e1d2c3b4a5968778695a4b3c2d1e0f";
/// Distinct hash of the SOURCE priors export FILE (CR4: the
/// `source_priors_sha256` column carries the export file hash, NOT the
/// generation identity - the reader must never bind through it, so every
/// fixture of the EXPECTED generation deliberately carries a DIFFERENT
/// value here than `SNAPSHOT`).
const SOURCE_PRIORS_FILE_SHA: &str =
    "bb1aa2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f";
const CHECKPOINT: u64 = 341_905_794;

fn unique_temp_dir(tag: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "pkg148_live_{}_{}_{}",
        tag,
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_millis())
            .unwrap_or(0)
    ));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create pkg148_live temp dir");
    dir
}

fn expected_generation() -> QueueGeneration {
    QueueGeneration {
        snapshot_sha256: SNAPSHOT.to_string(),
        checkpoint_seq: CHECKPOINT,
    }
}

fn sha_bytes(hex: &str) -> [u8; 32] {
    let mut out = [0u8; 32];
    for (i, byte) in out.iter_mut().enumerate() {
        *byte = u8::from_str_radix(&hex[i * 2..i * 2 + 2], 16).expect("valid hex sha fixture");
    }
    out
}

fn now_unix_secs() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .expect("wall clock must be past the unix epoch")
        .as_secs()
}

/// RFC-3339 UTC timestamp of a unix timestamp (mirrors the shared writer's
/// `datetime.now(timezone.utc).isoformat()` contract form).
fn iso_utc_from_unix(unix: u64) -> String {
    use chrono::TimeZone;
    chrono::Utc
        .timestamp_opt(unix as i64, 0)
        .single()
        .expect("unix timestamp must format as UTC")
        .to_rfc3339()
}

/// Current UTC timestamp exactly as the shared writer stamps `updated_at`.
fn fresh_updated_at() -> String {
    iso_utc_from_unix(now_unix_secs())
}

// ===========================================================================
// Contract-faithful STRICT SQLite WAL test writer (shared bus DDL).
// ===========================================================================

const BUS_DDL: &str = r#"
CREATE TABLE leontief_ucb1_generation (generation_id TEXT PRIMARY KEY, write_seq INTEGER NOT NULL, checkpoint_seq INTEGER NOT NULL, status TEXT NOT NULL, reward_policy TEXT NOT NULL, gamma REAL NOT NULL, exploration_reserve_ratio REAL NOT NULL, primal_rel_l1 REAL NOT NULL, primal_rel_linf REAL NOT NULL, adjoint_rel_l1 REAL NOT NULL, adjoint_rel_linf REAL NOT NULL, receipts_verified INTEGER NOT NULL, effect_sequences_differ INTEGER NOT NULL, effect_improved_boosted_targets INTEGER NOT NULL, effect_boosted_target_count INTEGER NOT NULL, effect_mean_boosted_rank_delta REAL NOT NULL, effect_exploitation_selections INTEGER NOT NULL, effect_distinct_exploitation_targets INTEGER NOT NULL, source_priors_sha256 TEXT NOT NULL, source_edges_sha256 TEXT NOT NULL, updated_at TEXT NOT NULL, schema_version INTEGER NOT NULL DEFAULT 1, UNIQUE(write_seq), CHECK(status IN ('SUCCESS','ERROR','SKIPPED_LIVE_INPUTS_MISSING')), CHECK(receipts_verified IN (0,1)), CHECK(effect_sequences_differ IN (0,1))) STRICT;
CREATE TABLE leontief_ucb1_assignment (generation_id TEXT NOT NULL, rank INTEGER NOT NULL, step INTEGER NOT NULL, target_key TEXT NOT NULL, is_exploration INTEGER NOT NULL, channel TEXT NOT NULL, PRIMARY KEY(generation_id,rank), FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation(generation_id) ON DELETE CASCADE, CHECK(is_exploration IN (0,1)), CHECK(channel IN ('head','exploitation'))) STRICT;
CREATE TABLE leontief_ucb1_receipt (generation_id TEXT NOT NULL, reader_id TEXT NOT NULL, total_steps INTEGER NOT NULL, exploration_pulls INTEGER NOT NULL, verified INTEGER NOT NULL, PRIMARY KEY(generation_id,reader_id), FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation(generation_id) ON DELETE CASCADE, CHECK(verified IN (0,1))) STRICT;
"#;

struct AssignmentFixture {
    rank: i64,
    step: i64,
    target_key: String,
    is_exploration: bool,
    channel: &'static str,
}

struct ReceiptFixture {
    reader_id: String,
    total_steps: i64,
    exploration_pulls: i64,
    verified: i64,
}

#[allow(clippy::too_many_arguments)]
struct GenerationFixture {
    generation_id: String,
    write_seq: i64,
    checkpoint_seq: i64,
    status: &'static str,
    reward_policy: &'static str,
    gamma: f64,
    exploration_reserve_ratio: f64,
    primal_rel_l1: f64,
    primal_rel_linf: f64,
    adjoint_rel_l1: f64,
    adjoint_rel_linf: f64,
    receipts_verified: i64,
    effect_sequences_differ: i64,
    effect_improved_boosted_targets: i64,
    effect_boosted_target_count: i64,
    effect_mean_boosted_rank_delta: f64,
    effect_exploitation_selections: i64,
    effect_distinct_exploitation_targets: i64,
    source_priors_sha256: String,
    source_edges_sha256: String,
    /// `None` stamps the current UTC time (the shared writer contract);
    /// `Some(ts)` pins an explicit fixture timestamp (TTL fixtures).
    updated_at: Option<String>,
    assignments: Vec<AssignmentFixture>,
    receipts: Vec<ReceiptFixture>,
}

/// Canonical all-gates-green SUCCESS generation fixture (rank-ordered
/// assignments with a whitespace-only key, a case-variant duplicate, and
/// non-contiguous ranks 0/1/3/7). CR4: `generation_id` is the EXPECTED
/// generation's `snapshot_sha256` (the identity binding the reader uses),
/// while `source_priors_sha256` deliberately carries the distinct source
/// export FILE hash - proving the reader never binds through it.
fn base_generation(generation_id: &str, write_seq: i64) -> GenerationFixture {
    GenerationFixture {
        generation_id: generation_id.to_string(),
        write_seq,
        checkpoint_seq: CHECKPOINT as i64,
        status: "SUCCESS",
        reward_policy: "zero",
        gamma: UCB1_DISCOUNT_GAMMA,
        exploration_reserve_ratio: UCB1_EXPLORATION_RESERVE_RATIO,
        primal_rel_l1: 5e-10,
        primal_rel_linf: 4e-10,
        adjoint_rel_l1: 3e-10,
        adjoint_rel_linf: 2e-10,
        receipts_verified: 1,
        effect_sequences_differ: 1,
        effect_improved_boosted_targets: 2,
        effect_boosted_target_count: 3,
        effect_mean_boosted_rank_delta: 1.5,
        effect_exploitation_selections: 10,
        effect_distinct_exploitation_targets: 4,
        source_priors_sha256: SOURCE_PRIORS_FILE_SHA.to_string(),
        source_edges_sha256: EDGES_SHA.to_string(),
        updated_at: None,
        assignments: vec![
            AssignmentFixture {
                rank: 0,
                step: 1,
                target_key: "cetus_clmm::pool::flash_swap".to_string(),
                is_exploration: true,
                channel: "head",
            },
            AssignmentFixture {
                rank: 1,
                step: 2,
                target_key: "navi_prime::lending::borrow_coin".to_string(),
                is_exploration: false,
                channel: "exploitation",
            },
            AssignmentFixture {
                rank: 2,
                step: 2,
                target_key: "   ".to_string(),
                is_exploration: false,
                channel: "exploitation",
            },
            AssignmentFixture {
                rank: 3,
                step: 5,
                target_key: "deepbook::pool::place_limit_order".to_string(),
                is_exploration: false,
                channel: "exploitation",
            },
            AssignmentFixture {
                rank: 5,
                step: 9,
                target_key: "NAVI_PRIME::lending::borrow_coin".to_string(),
                is_exploration: false,
                channel: "exploitation",
            },
            AssignmentFixture {
                rank: 7,
                step: 12,
                target_key: "scallop::borrow::borrow_flashloan".to_string(),
                is_exploration: false,
                channel: "exploitation",
            },
        ],
        receipts: vec![
            ReceiptFixture {
                reader_id: "pkg148-planner-a".to_string(),
                total_steps: 12,
                exploration_pulls: 3,
                verified: 1,
            },
            ReceiptFixture {
                reader_id: "pkg148-planner-b".to_string(),
                total_steps: 9,
                exploration_pulls: 2,
                verified: 1,
            },
        ],
    }
}

/// Writes the contract bus with the exact shared DDL, WAL journal, FK
/// enforcement, one `BEGIN IMMEDIATE` transaction per generation, and
/// monotonic write_seq (the writer contract under test).
fn write_bus(dir: &Path, generations: &[GenerationFixture]) -> PathBuf {
    write_bus_with_options(dir, "WAL", BUS_DDL, generations)
}

/// Writes a bus with a custom journal mode and/or custom (weakened) DDL for
/// the fail-closed schema-gate fixtures.
fn write_bus_with_options(
    dir: &Path,
    journal_mode: &str,
    ddl: &str,
    generations: &[GenerationFixture],
) -> PathBuf {
    std::fs::create_dir_all(dir).expect("create fixture dir");
    let db_path = dir.join(SHADOW_IPC_BUS_DB_FILE);
    let _ = std::fs::remove_file(&db_path);
    let mut conn = Connection::open(&db_path).expect("open fixture bus db");
    let mode: String = conn
        .query_row(
            &format!("PRAGMA journal_mode = {journal_mode}"),
            [],
            |row| row.get(0),
        )
        .expect("set fixture journal mode");
    assert!(
        mode.eq_ignore_ascii_case(journal_mode),
        "fixture journal mode must be {journal_mode}, got {mode}"
    );
    conn.execute_batch("PRAGMA foreign_keys = ON; PRAGMA synchronous = NORMAL;")
        .expect("fixture pragmas");
    conn.execute_batch(ddl).expect("init fixture STRICT schema");
    for gen in generations {
        let tx = conn
            .transaction_with_behavior(TransactionBehavior::Immediate)
            .expect("writer BEGIN IMMEDIATE");
        tx.execute(
            "INSERT INTO leontief_ucb1_generation (generation_id, write_seq, checkpoint_seq, status, reward_policy, gamma, exploration_reserve_ratio, primal_rel_l1, primal_rel_linf, adjoint_rel_l1, adjoint_rel_linf, receipts_verified, effect_sequences_differ, effect_improved_boosted_targets, effect_boosted_target_count, effect_mean_boosted_rank_delta, effect_exploitation_selections, effect_distinct_exploitation_targets, source_priors_sha256, source_edges_sha256, updated_at, schema_version) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, ?15, ?16, ?17, ?18, ?19, ?20, ?21, ?22)",
            params![
                gen.generation_id,
                gen.write_seq,
                gen.checkpoint_seq,
                gen.status,
                gen.reward_policy,
                gen.gamma,
                gen.exploration_reserve_ratio,
                gen.primal_rel_l1,
                gen.primal_rel_linf,
                gen.adjoint_rel_l1,
                gen.adjoint_rel_linf,
                gen.receipts_verified,
                gen.effect_sequences_differ,
                gen.effect_improved_boosted_targets,
                gen.effect_boosted_target_count,
                gen.effect_mean_boosted_rank_delta,
                gen.effect_exploitation_selections,
                gen.effect_distinct_exploitation_targets,
                gen.source_priors_sha256,
                gen.source_edges_sha256,
                gen.updated_at.clone().unwrap_or_else(fresh_updated_at),
                LEONTIEF_UCB1_BUS_SCHEMA_VERSION
            ],
        )
        .expect("insert generation row");
        for assignment in &gen.assignments {
            tx.execute(
                "INSERT INTO leontief_ucb1_assignment (generation_id, rank, step, target_key, is_exploration, channel) VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
                params![
                    gen.generation_id,
                    assignment.rank,
                    assignment.step,
                    assignment.target_key,
                    i64::from(assignment.is_exploration),
                    assignment.channel
                ],
            )
            .expect("insert assignment row");
        }
        for receipt in &gen.receipts {
            tx.execute(
                "INSERT INTO leontief_ucb1_receipt (generation_id, reader_id, total_steps, exploration_pulls, verified) VALUES (?1, ?2, ?3, ?4, ?5)",
                params![
                    gen.generation_id,
                    receipt.reader_id,
                    receipt.total_steps,
                    receipt.exploration_pulls,
                    receipt.verified
                ],
            )
            .expect("insert receipt row");
        }
        tx.commit().expect("commit generation transaction");
    }
    conn.close()
        .map_err(|(_, e)| e)
        .expect("close fixture writer");
    db_path
}

// ===========================================================================
// Reader gate matrix (temp SQLite WAL fixtures).
// ===========================================================================

#[test]
fn verified_generation_yields_rank_ordered_deduped_candidates_with_bus_ranks() {
    let dir = unique_temp_dir("positive");
    write_bus(&dir, &[base_generation(SNAPSHOT, 1)]);

    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("fully verified generation must yield live candidates");
    assert_eq!(live.snapshot_sha256, SNAPSHOT);
    assert_eq!(live.checkpoint_seq, CHECKPOINT);
    // Rank order from the exact assignment.rank column; the whitespace-only
    // key (rank 2) is skipped and the case-variant duplicate (rank 5) is
    // deduplicated; the later distinct keys survive behind it.
    assert_eq!(
        live.target_keys,
        vec![
            "cetus_clmm::pool::flash_swap".to_string(),
            "navi_prime::lending::borrow_coin".to_string(),
            "deepbook::pool::place_limit_order".to_string(),
            "scallop::borrow::borrow_flashloan".to_string(),
        ]
    );
    assert_eq!(live.assignment_ranks, vec![0, 1, 3, 7]);
    assert!(live.effect.sequences_differ);
    assert_eq!(live.effect.improved_boosted_targets, 2);
    assert_eq!(live.effect.boosted_target_count, 3);
    assert!((live.effect.mean_boosted_rank_delta - 1.5).abs() <= 1e-12);
    assert_eq!(live.effect.exploitation_selections, 10);
    assert_eq!(live.effect.distinct_exploitation_targets, 4);
    // The rank-preserving steering view carries the exact bus ranks.
    assert_eq!(
        live.ranked_candidates(),
        vec![
            LeontiefUcb1LiveRankedCandidate {
                target_key: "cetus_clmm::pool::flash_swap".to_string(),
                rank: 0,
            },
            LeontiefUcb1LiveRankedCandidate {
                target_key: "navi_prime::lending::borrow_coin".to_string(),
                rank: 1,
            },
            LeontiefUcb1LiveRankedCandidate {
                target_key: "deepbook::pool::place_limit_order".to_string(),
                rank: 3,
            },
            LeontiefUcb1LiveRankedCandidate {
                target_key: "scallop::borrow::borrow_flashloan".to_string(),
                rank: 7,
            },
        ]
    );
}

#[test]
fn missing_bus_yields_no_candidates() {
    // An empty IPC dir (no bus file) is the normal idle state.
    let dir = unique_temp_dir("idle");
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn residuum_at_tolerance_boundary_is_accepted() {
    let dir = unique_temp_dir("boundary");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.primal_rel_l1 = SPARSE_LEONTIEF_RESIDUUM_TOLERANCE;
    gen.primal_rel_linf = SPARSE_LEONTIEF_RESIDUUM_TOLERANCE;
    gen.adjoint_rel_l1 = SPARSE_LEONTIEF_RESIDUUM_TOLERANCE;
    gen.adjoint_rel_linf = SPARSE_LEONTIEF_RESIDUUM_TOLERANCE;
    write_bus(&dir, &[gen]);
    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("residua exactly at the inclusive 1e-9 tolerance must pass");
    assert_eq!(live.target_keys.len(), 4);
}

#[test]
fn residuum_above_tolerance_yields_no_candidates() {
    for (tag, field) in [
        ("primal_l1", ResiduumField::PrimalL1),
        ("primal_linf", ResiduumField::PrimalLinf),
        ("adjoint_l1", ResiduumField::AdjointL1),
        ("adjoint_linf", ResiduumField::AdjointLinf),
    ] {
        let dir = unique_temp_dir(&format!("bad_{tag}"));
        let mut gen = base_generation(SNAPSHOT, 1);
        gen.apply_residuum(field, if tag == "adjoint_linf" { 5e-9 } else { 1e-6 });
        write_bus(&dir, &[gen]);
        assert!(
            load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none(),
            "residuum {tag} above the tolerance must close the reader"
        );
    }
}

enum ResiduumField {
    PrimalL1,
    PrimalLinf,
    AdjointL1,
    AdjointLinf,
}

impl GenerationFixture {
    fn apply_residuum(&mut self, field: ResiduumField, value: f64) {
        match field {
            ResiduumField::PrimalL1 => self.primal_rel_l1 = value,
            ResiduumField::PrimalLinf => self.primal_rel_linf = value,
            ResiduumField::AdjointL1 => self.adjoint_rel_l1 = value,
            ResiduumField::AdjointLinf => self.adjoint_rel_linf = value,
        }
    }
}

#[test]
fn error_status_yields_no_candidates() {
    let dir = unique_temp_dir("error_status");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.status = "ERROR";
    gen.receipts_verified = 0;
    gen.assignments.clear();
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn skipped_live_inputs_missing_status_yields_no_candidates() {
    let dir = unique_temp_dir("skipped_status");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.status = "SKIPPED_LIVE_INPUTS_MISSING";
    gen.receipts_verified = 0;
    gen.assignments.clear();
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn error_replan_of_the_expected_generation_closes_the_reader() {
    // CR4 contract: `generation_id` == the generation's `snapshot_sha256`
    // and is the table's PRIMARY KEY, so a same-generation re-plan REPLACES
    // the previous row under a fresh monotonic write_seq. The replaced
    // ERROR-class row (receipts_verified=0, no assignments, exactly as the
    // fail-closed writer publishes) closes the reader fail-closed.
    let dir = unique_temp_dir("newest_error");
    let mut replan = base_generation(SNAPSHOT, 2);
    replan.status = "ERROR";
    replan.receipts_verified = 0;
    replan.assignments.clear();
    write_bus(&dir, &[replan]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());

    // The SUCCESS re-publish of the same generation under the newer
    // write_seq is the consumable newest row of the expected generation.
    let dir = unique_temp_dir("newest_success");
    write_bus(&dir, &[base_generation(SNAPSHOT, 2)]);
    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("the newest SUCCESS row of the expected generation must win");
    assert_eq!(live.target_keys.len(), 4);
}

#[test]
fn newest_error_without_reconstructable_identity_blocks_older_success() {
    // CR4-1: the production fail-closed writers (canonical
    // `write_leontief_ucb1_fail_closed_generation` and the daemon mirror)
    // publish ERROR/SKIPPED rows under SYNTHETIC generation ids
    // (`pkg148-cp<cp>-ws<seq>`) whose generation identity cannot be
    // reconstructed. Querying the globally newest write_seq FIRST (without a
    // generation filter) is what makes this race visible to the reader: the
    // synthetic ERROR may be a re-plan of the EXACT expected generation, so
    // it must block the older SUCCESS instead of letting a stale SUCCESS
    // keep steering the live mission selection.
    for (tag, status) in [
        ("error", "ERROR"),
        ("skipped", "SKIPPED_LIVE_INPUTS_MISSING"),
    ] {
        let dir = unique_temp_dir(&format!("unattributable_{tag}"));
        write_bus(
            &dir,
            &[base_generation(SNAPSHOT, 1), {
                let mut replan = base_generation(&format!("pkg148-cp{CHECKPOINT}-ws00000002"), 2);
                replan.status = status;
                replan.receipts_verified = 0;
                replan.assignments.clear();
                replan
            }],
        );
        assert!(
            load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none(),
            "a newest {status} row without reconstructable identity must block the older SUCCESS"
        );
    }
}

#[test]
fn newest_row_of_a_different_attributable_generation_neither_steers_nor_blocks() {
    // CR4-1/CR4-2: a newest row whose 64-hex `generation_id` is POSITIVELY
    // attributed to a DIFFERENT generation does not block the loaded
    // generation: the reader falls back to the newest row of the EXACT
    // expected generation (bound via `generation_id`, never via
    // `source_priors_sha256`).
    let dir = unique_temp_dir("other_gen_error");
    let mut other = base_generation(OTHER_SNAPSHOT, 2);
    other.status = "ERROR";
    other.receipts_verified = 0;
    other.assignments.clear();
    write_bus(&dir, &[base_generation(SNAPSHOT, 1), other]);
    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("an attributable ERROR of another generation must not block the expected SUCCESS");
    assert_eq!(live.snapshot_sha256, SNAPSHOT);
    assert_eq!(live.target_keys.len(), 4);

    // The same holds for a newest SUCCESS of another generation: the loaded
    // generation's own plan stays the steering input.
    let dir = unique_temp_dir("other_gen_success");
    write_bus(
        &dir,
        &[
            base_generation(SNAPSHOT, 1),
            base_generation(OTHER_SNAPSHOT, 2),
        ],
    );
    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("a SUCCESS of another generation must not steal the expected generation plan");
    assert_eq!(live.snapshot_sha256, SNAPSHOT);
    assert_eq!(live.target_keys.len(), 4);
}

#[test]
fn non_attributable_error_blocks_older_success_even_behind_a_later_success_of_another_generation() {
    // PKG-148 CR5 fallback error lock (exact Python reader contract): the
    // CR4-1 globally-newest-row gate alone stops blocking once a SUCCESS of
    // ANOTHER generation becomes the newest row. A non-attributable
    // ERROR/SKIPPED row (synthetic id) with write_seq S must keep blocking
    // the expected generation whose newest row carries write_seq < S; only
    // a newer SUCCESS of the SAME expected generation (write_seq > S)
    // lifts the lock.
    for (tag, status) in [
        ("error", "ERROR"),
        ("skipped", "SKIPPED_LIVE_INPUTS_MISSING"),
    ] {
        // A later SUCCESS of another generation does NOT lift the lock.
        let dir = unique_temp_dir(&format!("cr5_lock_{tag}"));
        write_bus(
            &dir,
            &[
                base_generation(SNAPSHOT, 1),
                {
                    let mut replan =
                        base_generation(&format!("pkg148-cp{CHECKPOINT}-ws00000002"), 2);
                    replan.status = status;
                    replan.receipts_verified = 0;
                    replan.assignments.clear();
                    replan
                },
                base_generation(OTHER_SNAPSHOT, 3),
            ],
        );
        assert!(
            load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none(),
            "a non-attributable {status} with write_seq 2 must keep blocking the expected SUCCESS with write_seq 1 even behind a later SUCCESS of another generation"
        );
    }

    // Only a newer SUCCESS of the SAME expected generation lifts the lock:
    // the fallback selects the fresh write_seq 5 row and the older synthetic
    // blocker (write_seq 2) no longer applies.
    let dir = unique_temp_dir("cr5_lock_lifted");
    write_bus(
        &dir,
        &[
            {
                let mut replan = base_generation(&format!("pkg148-cp{CHECKPOINT}-ws00000002"), 2);
                replan.status = "ERROR";
                replan.receipts_verified = 0;
                replan.assignments.clear();
                replan
            },
            base_generation(SNAPSHOT, 5),
            base_generation(OTHER_SNAPSHOT, 7),
        ],
    );
    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("a newer SUCCESS of the expected generation must lift the CR5 lock");
    assert_eq!(live.snapshot_sha256, SNAPSHOT);
    assert_eq!(live.target_keys.len(), 4);

    // Attributable non-SUCCESS rows of other generations never block the
    // fallback (positive attribution to another generation; the newest row
    // is a SUCCESS of yet another generation, so the CR5 scan itself must
    // skip the attributable ERROR sitting above the expected SUCCESS).
    let dir = unique_temp_dir("cr5_lock_attributable");
    let mut other_error = base_generation(OTHER_SNAPSHOT, 2);
    other_error.status = "ERROR";
    other_error.receipts_verified = 0;
    other_error.assignments.clear();
    let third_snapshot = "9d".repeat(32);
    write_bus(
        &dir,
        &[
            base_generation(SNAPSHOT, 1),
            other_error,
            base_generation(&third_snapshot, 3),
        ],
    );
    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("an attributable ERROR of another generation must not block the fallback");
    assert_eq!(live.snapshot_sha256, SNAPSHOT);
    assert_eq!(live.target_keys.len(), 4);
}

#[test]
fn receipts_verified_zero_yields_no_candidates() {
    let dir = unique_temp_dir("unverified_receipts");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.receipts_verified = 0;
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn wrong_gamma_or_reserve_ratio_yields_no_candidates() {
    let dir = unique_temp_dir("wrong_gamma");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.gamma = 0.90;
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());

    let dir = unique_temp_dir("wrong_reserve");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.exploration_reserve_ratio = 0.10;
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn reward_policy_must_be_exactly_zero() {
    // Exact 'zero' is accepted (base_generation mirrors the writer contract).
    let dir = unique_temp_dir("rp_zero");
    write_bus(&dir, &[base_generation(SNAPSHOT, 1)]);
    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("reward_policy exactly 'zero' must be accepted");
    assert_eq!(live.target_keys.len(), 4);

    for (tag, policy) in [
        ("demo", "demo_top_cascade"),
        ("other", "nonzero"),
        ("upper", "ZERO"),
        ("empty", ""),
    ] {
        let dir = unique_temp_dir(&format!("rp_{tag}"));
        let mut gen = base_generation(SNAPSHOT, 1);
        gen.reward_policy = policy;
        write_bus(&dir, &[gen]);
        assert!(
            load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none(),
            "reward_policy '{policy}' must close the reader"
        );
    }
}

#[test]
fn stale_generation_identity_yields_no_candidates() {
    // Different snapshot identity in `generation_id` - deliberately with a
    // `source_priors_sha256` that EQUALS the expected snapshot: CR4-2 binds
    // the generation via `generation_id`, never via `source_priors_sha256`.
    let dir = unique_temp_dir("stale_sha");
    let mut gen = base_generation(OTHER_SNAPSHOT, 1);
    gen.source_priors_sha256 = SNAPSHOT.to_string();
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());

    // Different checkpoint only (same 64-hex `generation_id`).
    let dir = unique_temp_dir("stale_cp");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.checkpoint_seq = (CHECKPOINT - 1) as i64;
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());

    // Future checkpoint is stale too (exact identity in both directions).
    let dir = unique_temp_dir("future_cp");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.checkpoint_seq = (CHECKPOINT + 1) as i64;
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn schema_version_mismatch_yields_no_candidates() {
    let dir = unique_temp_dir("schema_v2");
    let db_path = write_bus(&dir, &[base_generation(SNAPSHOT, 1)]);
    let conn = Connection::open(&db_path).expect("reopen fixture bus");
    conn.execute("UPDATE leontief_ucb1_generation SET schema_version = 2", [])
        .expect("bump schema_version");
    conn.close().map_err(|(_, e)| e).expect("close");
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn negative_assignment_rank_yields_no_candidates() {
    let dir = unique_temp_dir("negative_rank");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.assignments.push(AssignmentFixture {
        rank: -1,
        step: 0,
        target_key: "negative::rank::target".to_string(),
        is_exploration: false,
        channel: "exploitation",
    });
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn empty_assignments_yield_no_candidates() {
    let dir = unique_temp_dir("no_assignments");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.assignments.clear();
    write_bus(&dir, &[gen]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn expired_updated_at_fails_closed_while_fresh_passes() {
    // CR4-3: the default TTL is 240 seconds.
    assert_eq!(LEONTIEF_UCB1_GENERATION_TTL_SECS, 240);
    let now = now_unix_secs();

    // Current timestamp (aktuell): accepted.
    let dir = unique_temp_dir("ttl_fresh");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.updated_at = Some(iso_utc_from_unix(now));
    write_bus(&dir, &[gen]);
    assert!(
        load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_some(),
        "a current updated_at must stay consumable"
    );

    // Well inside the TTL: accepted.
    let dir = unique_temp_dir("ttl_recent");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.updated_at = Some(iso_utc_from_unix(now.saturating_sub(60)));
    write_bus(&dir, &[gen]);
    assert!(
        load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_some(),
        "an updated_at well inside the TTL must stay consumable"
    );

    // Older than the TTL (alt): fail-closed - a stale SUCCESS never steers.
    let dir = unique_temp_dir("ttl_expired");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.updated_at = Some(iso_utc_from_unix(
        now.saturating_sub(LEONTIEF_UCB1_GENERATION_TTL_SECS + 60),
    ));
    write_bus(&dir, &[gen]);
    assert!(
        load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none(),
        "an updated_at older than the TTL must fail closed"
    );

    // Unparsable timestamp: fail-closed.
    let dir = unique_temp_dir("ttl_garbage");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.updated_at = Some("not-a-timestamp".to_string());
    write_bus(&dir, &[gen]);
    assert!(
        load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none(),
        "an unparsable updated_at must fail closed"
    );
}

#[test]
fn updated_at_in_the_future_beyond_tolerance_fails_closed() {
    // PKG-148 CR5: a future `updated_at` beyond the small clock-skew
    // tolerance is rejected fail-closed; the previous `saturating_sub`
    // silently mapped any future stamp to age 0 and kept it consumable.
    // Current stamps stay consumable (covered by
    // `expired_updated_at_fails_closed_while_fresh_passes`).
    let now = now_unix_secs();

    // Far ahead of the reader clock: fail closed.
    let dir = unique_temp_dir("ttl_future");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.updated_at = Some(iso_utc_from_unix(now + 3600));
    write_bus(&dir, &[gen]);
    assert!(
        load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none(),
        "an updated_at far in the future must fail closed instead of saturating to age 0"
    );

    // A few seconds ahead (writer/reader clock drift): stays consumable.
    let dir = unique_temp_dir("ttl_slightly_ahead");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.updated_at = Some(iso_utc_from_unix(now + 5));
    write_bus(&dir, &[gen]);
    assert!(
        load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_some(),
        "a slightly-ahead updated_at within the tolerance must stay consumable"
    );
}

#[test]
fn twenty_four_cap_and_case_insensitive_dedup_preserve_rank_order() {
    assert_eq!(LEONTIEF_UCB1_MAX_LIVE_CANDIDATES, 24);
    let dir = unique_temp_dir("cap_dedup");
    let mut gen = base_generation(SNAPSHOT, 1);
    gen.assignments.clear();
    // 30 distinct keys with an early case-variant duplicate of key #0 and a
    // whitespace-only key, ordered by rank.
    for rank in 0..30i64 {
        let key = if rank == 1 {
            "PROTO_00::MOD::FN_00".to_string()
        } else if rank == 2 {
            "   ".to_string()
        } else {
            format!("proto_{rank:02}::mod::fn_{rank:02}")
        };
        gen.assignments.push(AssignmentFixture {
            rank,
            step: rank + 1,
            target_key: key,
            is_exploration: rank % 2 == 0,
            channel: if rank % 2 == 0 {
                "head"
            } else {
                "exploitation"
            },
        });
    }
    write_bus(&dir, &[gen]);

    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation())
        .expect("verified oversized generation must yield capped candidates");
    assert_eq!(live.target_keys.len(), LEONTIEF_UCB1_MAX_LIVE_CANDIDATES);
    // Rank order preserved: proto_00 (rank 0) first, case-variant (rank 1)
    // and whitespace (rank 2) skipped, proto_03 (rank 3) second. The 24-cap
    // breaks at rank 25 (1 + 23 keys from ranks 3..25).
    assert_eq!(live.target_keys[0], "proto_00::mod::fn_00");
    assert_eq!(live.target_keys[1], "proto_03::mod::fn_03");
    assert_eq!(live.target_keys[2], "proto_04::mod::fn_04");
    assert_eq!(
        live.target_keys[LEONTIEF_UCB1_MAX_LIVE_CANDIDATES - 1],
        "proto_25::mod::fn_25"
    );
    assert_eq!(
        live.assignment_ranks.last().copied(),
        Some(25),
        "bus ranks must stay parallel to the capped keys"
    );
    assert!(!live.target_keys.iter().any(|k| k == "proto_26::mod::fn_26"));
    assert!(!live.target_keys.iter().any(|k| k == "proto_28::mod::fn_28"));
    let mut lowercased: Vec<String> = live
        .target_keys
        .iter()
        .map(|k| k.to_ascii_lowercase())
        .collect();
    let mut sorted = lowercased.clone();
    sorted.sort();
    lowercased.dedup();
    assert_eq!(
        lowercased.len(),
        sorted.len(),
        "no case-insensitive duplicates"
    );
}

// ===========================================================================
// STRICT schema gates (fail-closed on weakened/non-contract buses).
// ===========================================================================

#[test]
fn non_wal_journal_yields_no_candidates() {
    let dir = unique_temp_dir("journal_delete");
    write_bus_with_options(&dir, "DELETE", BUS_DDL, &[base_generation(SNAPSHOT, 1)]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn missing_leontief_tables_yield_no_candidates() {
    let dir = unique_temp_dir("no_tables");
    write_bus_with_options(
        &dir,
        "WAL",
        "CREATE TABLE unrelated(x INTEGER NOT NULL) STRICT;",
        &[],
    );
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn non_strict_ddl_yields_no_candidates() {
    let dir = unique_temp_dir("non_strict");
    let non_strict_ddl = BUS_DDL.replace(") STRICT;", ") ;");
    write_bus_with_options(
        &dir,
        "WAL",
        &non_strict_ddl,
        &[base_generation(SNAPSHOT, 1)],
    );
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}

#[test]
fn weakened_constraints_yield_no_candidates() {
    // A narrowed status CHECK (dropped SKIPPED_LIVE_INPUTS_MISSING) must be
    // rejected: the shared contract is not optional.
    let dir = unique_temp_dir("weak_status_check");
    let weakened = BUS_DDL.replace(
        "CHECK(status IN ('SUCCESS','ERROR','SKIPPED_LIVE_INPUTS_MISSING'))",
        "CHECK(status IN ('SUCCESS','ERROR'))",
    );
    write_bus_with_options(&dir, "WAL", &weakened, &[base_generation(SNAPSHOT, 1)]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());

    // Dropped UNIQUE(write_seq).
    let dir = unique_temp_dir("no_unique_write_seq");
    let weakened = BUS_DDL.replace("UNIQUE(write_seq), ", "");
    write_bus_with_options(&dir, "WAL", &weakened, &[base_generation(SNAPSHOT, 1)]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());

    // Dropped FK ON DELETE CASCADE on the assignment table.
    let dir = unique_temp_dir("no_fk_cascade");
    let weakened = BUS_DDL.replace(
        "FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation(generation_id) ON DELETE CASCADE, CHECK(is_exploration IN (0,1))",
        "FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation(generation_id), CHECK(is_exploration IN (0,1))",
    );
    write_bus_with_options(&dir, "WAL", &weakened, &[base_generation(SNAPSHOT, 1)]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());

    // Extra column beyond the contract.
    let dir = unique_temp_dir("extra_column");
    let weakened = BUS_DDL.replace(
        "source_priors_sha256 TEXT NOT NULL,",
        "source_priors_sha256 TEXT NOT NULL, extra_col TEXT NOT NULL DEFAULT 'x',",
    );
    write_bus_with_options(&dir, "WAL", &weakened, &[base_generation(SNAPSHOT, 1)]);
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());

    // Wrong column type (gamma TEXT instead of REAL): the schema gate must
    // reject the bus even though the rows themselves are well-formed (the
    // STRICT insert therefore stores gamma as text '0.95').
    let dir = unique_temp_dir("gamma_text");
    let weakened = BUS_DDL.replace("gamma REAL NOT NULL", "gamma TEXT NOT NULL");
    std::fs::create_dir_all(&dir).expect("create fixture dir");
    let db_path = dir.join(SHADOW_IPC_BUS_DB_FILE);
    let conn = Connection::open(&db_path).expect("open gamma-text fixture");
    let _: String = conn
        .query_row("PRAGMA journal_mode = WAL", [], |row| row.get(0))
        .expect("set WAL");
    conn.execute_batch(&weakened)
        .expect("init gamma-text schema");
    conn.execute(
        "INSERT INTO leontief_ucb1_generation (generation_id, write_seq, checkpoint_seq, status, reward_policy, gamma, exploration_reserve_ratio, primal_rel_l1, primal_rel_linf, adjoint_rel_l1, adjoint_rel_linf, receipts_verified, effect_sequences_differ, effect_improved_boosted_targets, effect_boosted_target_count, effect_mean_boosted_rank_delta, effect_exploitation_selections, effect_distinct_exploitation_targets, source_priors_sha256, source_edges_sha256, updated_at, schema_version) VALUES ('gen-1', 1, ?1, 'SUCCESS', 'zero', '0.95', ?2, 5e-10, 4e-10, 3e-10, 2e-10, 1, 1, 2, 3, 1.5, 10, 4, ?3, ?4, '2026-12-24T19:00:00Z', 1)",
        params![CHECKPOINT as i64, UCB1_EXPLORATION_RESERVE_RATIO, SNAPSHOT, EDGES_SHA],
    )
    .expect("insert gamma-text row");
    conn.execute(
        "INSERT INTO leontief_ucb1_assignment (generation_id, rank, step, target_key, is_exploration, channel) VALUES ('gen-1', 0, 1, 'cetus_clmm::pool::flash_swap', 1, 'head')",
        [],
    )
    .expect("insert gamma-text assignment");
    conn.close().map_err(|(_, e)| e).expect("close");
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}
// ===========================================================================
// PKG-148 CR3 generation binding of the actually loaded priors (SBF/Arrow).
// ===========================================================================

fn prior_fixture(doc: &str, module_fn: &str) -> LeontiefAtlasPrior {
    LeontiefAtlasPrior {
        doc_package_key: doc.to_string(),
        move_package_digest: format!("0xdigest_{doc}"),
        module_fn: module_fn.to_string(),
        stage_effort_x: 0.4,
        adjoint_y: 0.3,
        bounded_e1_prior: 0.12,
        spectral_radius_hat: 0.5,
        kappa_cond: 2.0,
        truncated: false,
        imported_at_unix: 0,
        describes_code_at_cp: 0,
        modeled_effect_lag_ticks: 0,
        ..Default::default()
    }
}

fn generation_binding(sha: &str, checkpoint_seq: u64) -> QueueGeneration {
    QueueGeneration {
        snapshot_sha256: sha.to_string(),
        checkpoint_seq,
    }
}

#[test]
fn generation_binding_resolution_is_unique_or_fails_closed() {
    let a = generation_binding(SNAPSHOT, CHECKPOINT);
    // Empty binding list: nothing loaded => no binding.
    assert!(resolve_unique_leontief_priors_generation(&[]).is_none());
    // A single distinct identity resolves.
    assert_eq!(
        resolve_unique_leontief_priors_generation(&[a.clone()]),
        Some(a.clone())
    );
    // The same identity from two contributing sources is still unique
    // (case-insensitive on the sha).
    assert_eq!(
        resolve_unique_leontief_priors_generation(&[
            a.clone(),
            generation_binding(&SNAPSHOT.to_ascii_uppercase(), CHECKPOINT),
        ]),
        Some(a.clone())
    );
    // Mixed checkpoint with the same sha => fail closed.
    assert!(resolve_unique_leontief_priors_generation(&[
        a.clone(),
        generation_binding(SNAPSHOT, CHECKPOINT + 1),
    ])
    .is_none());
    // Mixed sha with the same checkpoint => fail closed.
    assert!(resolve_unique_leontief_priors_generation(&[
        a.clone(),
        generation_binding(OTHER_SNAPSHOT, CHECKPOINT),
    ])
    .is_none());
    // Three sources with two distinct identities => fail closed.
    assert!(resolve_unique_leontief_priors_generation(&[
        a.clone(),
        a.clone(),
        generation_binding(OTHER_SNAPSHOT, CHECKPOINT - 1),
    ])
    .is_none());
}

#[test]
fn mismatched_jetson_generation_is_excluded_before_prior_merge() {
    let local = generation_binding(SNAPSHOT, CHECKPOINT);
    let same = generation_binding(&SNAPSHOT.to_ascii_uppercase(), CHECKPOINT);
    let other = generation_binding(OTHER_SNAPSHOT, CHECKPOINT);
    assert!(jetson_generation_can_merge(Some(&local), &same));
    assert!(!jetson_generation_can_merge(None, &other));
    assert!(!jetson_generation_can_merge(Some(&local), &other));
    assert!(!jetson_generation_can_merge(
        Some(&local),
        &generation_binding(SNAPSHOT, CHECKPOINT + 1)
    ));
    // Excluding the mismatched auxiliary source leaves the local generation
    // uniquely bound; an actually mixed contributing set still fails closed.
    assert_eq!(
        resolve_unique_leontief_priors_generation(&[local.clone()]),
        Some(local.clone())
    );
    assert!(resolve_unique_leontief_priors_generation(&[local, other]).is_none());
}

#[test]
fn loaded_sbf_priors_expose_their_exact_generation_binding() {
    let dir = unique_temp_dir("sbf_binding");
    let sbf = encode_leontief_atlas_priors_sbf(
        &[prior_fixture("cetus_clmm", "pool::flash_swap")],
        &sha_bytes(SNAPSHOT),
        CHECKPOINT,
        1_700_000_000_000_000_000,
    );
    std::fs::write(dir.join("leontief_atlas_priors.sbf"), &sbf).expect("write sbf fixture");

    let (priors, binding) = load_leontief_atlas_priors_and_generation(&dir, None, None);
    assert_eq!(priors.len(), 1);
    assert_eq!(
        binding,
        Some(generation_binding(SNAPSHOT, CHECKPOINT)),
        "the binding must expose the exact sbf header generation"
    );

    // An empty/corrupt buffer contributes neither priors nor a binding.
    let dir = unique_temp_dir("sbf_corrupt");
    std::fs::write(dir.join("leontief_atlas_priors.sbf"), b"garbage-not-sbf")
        .expect("write corrupt sbf fixture");
    let (priors, binding) = load_leontief_atlas_priors_and_generation(&dir, None, None);
    assert!(priors.is_empty());
    assert!(binding.is_none());
}

/// Resolves a Python interpreter with pyarrow for building Arrow IPC
/// fixtures (worktree `.venv` first, then the canonical checkout venv, then
/// `python` from PATH).
fn resolve_pyarrow_python() -> String {
    if let Ok(p) = std::env::var("SHADOW_PYTHON_BIN") {
        if Path::new(&p).is_file() {
            return p;
        }
    }
    let candidates = [
        Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join(".venv")
            .join("Scripts")
            .join("python.exe"),
        PathBuf::from("C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe"),
    ];
    for candidate in candidates {
        if candidate.is_file() {
            return candidate.to_string_lossy().to_string();
        }
    }
    "python".to_string()
}

#[test]
fn older_arrow_format_without_snapshot_sha_never_yields_unbound_priors() {
    // PKG-148 CR5: an older Arrow export that passes the checkpoint gate
    // but carries NO snapshot_sha256 identity (neither schema metadata nor
    // a column) must never yield its priors unbound - the loader fails
    // closed instead of delivering non-empty priors with no complete
    // generation to bind. The complete format keeps loading with its exact
    // binding.
    let older = unique_temp_dir("arrow_older");
    let complete = unique_temp_dir("arrow_complete");
    let py_bin = resolve_pyarrow_python();
    // Older format: checkpoint_seq metadata only (no snapshot_sha256).
    // Complete format: both generation metadata keys.
    let script = r#"
import sys
import pyarrow as pa
import pyarrow.ipc as ipc

def build(path, metadata):
    fields = [
        ('doc_package_key', pa.string()),
        ('move_package_digest', pa.string()),
        ('module_fn', pa.string()),
        ('stage_effort_x', pa.float64()),
        ('adjoint_y', pa.float64()),
        ('bounded_e1_prior', pa.float64()),
        ('spectral_radius_hat', pa.float64()),
        ('kappa_cond', pa.float64()),
        ('truncated', pa.bool_()),
    ]
    schema = pa.schema(fields, metadata=metadata)
    data = [
        pa.array(['cetus_clmm']),
        pa.array(['0xdigest_cetus_clmm']),
        pa.array(['pool::flash_swap']),
        pa.array([0.4]),
        pa.array([0.3]),
        pa.array([0.12]),
        pa.array([0.5]),
        pa.array([2.0]),
        pa.array([False]),
    ]
    batch = pa.RecordBatch.from_arrays(data, schema=schema)
    with open(path, 'wb') as handle:
        writer = ipc.new_file(handle, schema)
        writer.write_batch(batch)
        writer.close()

build(sys.argv[1], {'checkpoint_seq': '341905794'})
build(sys.argv[2], {'snapshot_sha256': '@SNAPSHOT@', 'checkpoint_seq': '341905794'})
"#
    .replace("@SNAPSHOT@", SNAPSHOT);
    let out = std::process::Command::new(&py_bin)
        .args([
            "-c",
            &script,
            &older.join("leontief_atlas_priors.arrow").to_string_lossy(),
            &complete
                .join("leontief_atlas_priors.arrow")
                .to_string_lossy(),
        ])
        .output();
    if !matches!(&out, Ok(built) if built.status.success()) {
        println!(
            "[SKIP] pyarrow unavailable via '{py_bin}' - the older Arrow format fixture was not built (CR5 loader invariant exercised by the SBF fail-closed fixtures only)"
        );
        let _ = std::fs::remove_dir_all(&older);
        let _ = std::fs::remove_dir_all(&complete);
        return;
    }

    // Older format (checkpoint only, no snapshot sha): fail closed - no
    // priors, no binding.
    let (priors, binding) = load_leontief_atlas_priors_and_generation(
        &older,
        Some(shadow_rust_controller::vm_execution_bridge::LIVE_FORK_FALLBACK_CHECKPOINT),
        None,
    );
    assert!(
        priors.is_empty(),
        "the older Arrow format must not deliver unbound priors"
    );
    assert!(binding.is_none());

    // Complete format: non-empty priors WITH their exact generation binding.
    let (priors, binding) = load_leontief_atlas_priors_and_generation(
        &complete,
        Some(shadow_rust_controller::vm_execution_bridge::LIVE_FORK_FALLBACK_CHECKPOINT),
        None,
    );
    assert_eq!(priors.len(), 1);
    let binding = binding.expect("the complete Arrow format must bind its generation");
    assert_eq!(binding.snapshot_sha256, SNAPSHOT);
    assert_eq!(binding.checkpoint_seq, CHECKPOINT);
    assert!(binding.is_complete());

    let _ = std::fs::remove_dir_all(&older);
    let _ = std::fs::remove_dir_all(&complete);
}

#[test]
fn end_to_end_sbf_priors_generation_binds_the_sqlite_reader() {
    // The exact generation of the ACTUALLY loaded sbf priors is the only
    // identity the reader accepts; a matching bus generation yields the
    // candidates while a stale bus generation yields none.
    let dir = unique_temp_dir("e2e_match");
    let sbf = encode_leontief_atlas_priors_sbf(
        &[prior_fixture("cetus_clmm", "pool::flash_swap")],
        &sha_bytes(SNAPSHOT),
        CHECKPOINT,
        1_700_000_000_000_000_000,
    );
    std::fs::write(dir.join("leontief_atlas_priors.sbf"), &sbf).expect("write sbf fixture");
    write_bus(&dir, &[base_generation(SNAPSHOT, 1)]);

    let (priors, binding) = load_leontief_atlas_priors_and_generation(&dir, None, None);
    assert!(!priors.is_empty());
    let expected = resolve_unique_leontief_priors_generation(&[binding.expect("binding")])
        .expect("unique binding");
    let live = load_verified_leontief_ucb1_next_assignments(&dir, &expected)
        .expect("generation-bound bus must yield candidates");
    assert_eq!(live.snapshot_sha256, SNAPSHOT);
    assert_eq!(live.checkpoint_seq, CHECKPOINT);
    assert_eq!(live.target_keys.len(), 4);

    // Stale bus generation (planned against a different priors snapshot).
    let dir = unique_temp_dir("e2e_stale");
    std::fs::write(dir.join("leontief_atlas_priors.sbf"), &sbf).expect("write sbf fixture");
    // CR4-2: the stale plan carries the OTHER snapshot in `generation_id`
    // (its `source_priors_sha256` matching the loaded snapshot changes
    // nothing - that column is the export file hash, not the identity).
    let mut gen = base_generation(OTHER_SNAPSHOT, 1);
    gen.source_priors_sha256 = SNAPSHOT.to_string();
    write_bus(&dir, &[gen]);
    let (_, binding) = load_leontief_atlas_priors_and_generation(&dir, None, None);
    let expected = resolve_unique_leontief_priors_generation(&[binding.expect("binding")])
        .expect("unique binding");
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected).is_none());
}

// ===========================================================================
// Prepend + rank-dependent live steering (bus ranks).
// ===========================================================================

#[test]
fn prepend_is_duplicate_free_order_preserving_and_front_loaded() {
    let live = LeontiefUcb1LiveAssignments {
        snapshot_sha256: SNAPSHOT.to_string(),
        checkpoint_seq: CHECKPOINT,
        target_keys: vec![
            "cetus_clmm::pool::flash_swap".to_string(),
            // Case-variant of an existing candidate: must not be duplicated.
            "NAVI_PRIME::lending::borrow_coin".to_string(),
        ],
        assignment_ranks: vec![0, 7],
        effect: Default::default(),
    };
    let mut combined = vec![
        "navi_prime::lending::borrow_coin".to_string(),
        "existing::token".to_string(),
    ];
    let prepended = prepend_leontief_ucb1_live_candidates(&mut combined, &live);
    assert_eq!(prepended, 1);
    assert_eq!(
        combined,
        vec![
            "cetus_clmm::pool::flash_swap".to_string(),
            "navi_prime::lending::borrow_coin".to_string(),
            "existing::token".to_string(),
        ]
    );

    // Prepending an entirely new set keeps existing entries behind it, and a
    // second prepend of the same keys is a no-op (idempotent, duplicate-free).
    let prepended_again = prepend_leontief_ucb1_live_candidates(&mut combined, &live);
    assert_eq!(prepended_again, 0);
    assert_eq!(combined.len(), 3);
}

fn ranked(target_key: &str, rank: usize) -> LeontiefUcb1LiveRankedCandidate {
    LeontiefUcb1LiveRankedCandidate {
        target_key: target_key.to_string(),
        rank,
    }
}

#[test]
fn ranked_bonus_requires_complete_identity_and_is_strictly_rank_dependent() {
    // Dense 0-based writer ranks.
    let live = vec![
        ranked("cetus_clmm::pool::flash_swap", 0),
        ranked("navi_prime::lending::borrow_coin", 1),
    ];
    let half_bonus = LEONTIEF_UCB1_LIVE_RANK0_BONUS / 2.0;
    assert!(
        (leontief_ucb1_live_ranked_bonus(&live, "cetus_clmm::pool::flash_swap")
            - LEONTIEF_UCB1_LIVE_RANK0_BONUS)
            .abs()
            <= 1e-12
    );
    assert!(
        (leontief_ucb1_live_ranked_bonus(&live, "navi_prime::lending::borrow_coin") - half_bonus)
            .abs()
            <= 1e-12
    );
    // Complete target identity is required: partial or substring keys never match.
    assert_eq!(
        leontief_ucb1_live_ranked_bonus(&live, "pool::flash_swap"),
        0.0
    );
    assert_eq!(leontief_ucb1_live_ranked_bonus(&live, "flash_swap"), 0.0);
    assert_eq!(
        leontief_ucb1_live_ranked_bonus(&live, "cetus_clmm::pool"),
        0.0
    );
    // Case-insensitive complete identity still matches.
    assert!(
        (leontief_ucb1_live_ranked_bonus(&live, "CETUS_CLMM::POOL::FLASH_SWAP")
            - LEONTIEF_UCB1_LIVE_RANK0_BONUS)
            .abs()
            <= 1e-12
    );
    // Unmatched targets get nothing, and an empty list has no effect.
    assert_eq!(
        leontief_ucb1_live_ranked_bonus(&live, "kriya::spot_dex::swap"),
        0.0
    );
    assert_eq!(
        leontief_ucb1_live_ranked_bonus(&[], "cetus_clmm::pool::flash_swap"),
        0.0
    );
    // Reversing the live order provably swaps the two rank-dependent bonuses.
    let reversed = vec![
        ranked("navi_prime::lending::borrow_coin", 0),
        ranked("cetus_clmm::pool::flash_swap", 1),
    ];
    assert!(
        (leontief_ucb1_live_ranked_bonus(&reversed, "cetus_clmm::pool::flash_swap") - half_bonus)
            .abs()
            <= 1e-12
    );
    assert!(
        (leontief_ucb1_live_ranked_bonus(&reversed, "navi_prime::lending::borrow_coin")
            - LEONTIEF_UCB1_LIVE_RANK0_BONUS)
            .abs()
            <= 1e-12
    );
}

#[test]
fn ranked_bonus_normalizes_writer_rank_bases() {
    let key_a = "cetus_clmm::pool::flash_swap";
    let key_b = "navi_prime::lending::borrow_coin";
    let half_bonus = LEONTIEF_UCB1_LIVE_RANK0_BONUS / 2.0;
    // 1-based writer ranks (1, 2): the best-ranked target still earns the
    // full rank-0 bonus, the second exactly half.
    let one_based = vec![ranked(key_a, 1), ranked(key_b, 2)];
    assert!(
        (leontief_ucb1_live_ranked_bonus(&one_based, key_a) - LEONTIEF_UCB1_LIVE_RANK0_BONUS).abs()
            <= 1e-12
    );
    assert!((leontief_ucb1_live_ranked_bonus(&one_based, key_b) - half_bonus).abs() <= 1e-12);
    // Sparse bus ranks (5, 9) normalize identically.
    let sparse = vec![ranked(key_a, 5), ranked(key_b, 9)];
    assert!(
        (leontief_ucb1_live_ranked_bonus(&sparse, key_a) - LEONTIEF_UCB1_LIVE_RANK0_BONUS).abs()
            <= 1e-12
    );
    assert!((leontief_ucb1_live_ranked_bonus(&sparse, key_b) - half_bonus).abs() <= 1e-12);
}

#[test]
fn sparse_gap_ranks_scale_the_bonus_by_sorted_position() {
    // PKG-148 CR5: gapped bus ranks (e.g. [0, 10, 20]) scale the live bonus
    // by the SORTED POSITION of the rank, not by the raw (min-normalized)
    // value: the previous clamping handed every gapped rank beyond the list
    // length the identical last-position bonus. Dense 0-based and 1-based
    // writer ranks keep their exact previous bonuses, and the RESULT keeps
    // the ORIGINAL bus ranks.
    let key_a = "cetus_clmm::pool::flash_swap";
    let key_b = "navi_prime::lending::borrow_coin";
    let key_c = "deepbook::pool::place_limit_order";
    let third = LEONTIEF_UCB1_LIVE_RANK0_BONUS / 3.0;
    let two_thirds = LEONTIEF_UCB1_LIVE_RANK0_BONUS * 2.0 / 3.0;

    // Sparse/gapped writer ranks [0, 10, 20]: strictly position-scaled.
    let sparse = vec![ranked(key_a, 0), ranked(key_b, 10), ranked(key_c, 20)];
    assert!(
        (leontief_ucb1_live_ranked_bonus(&sparse, key_a) - LEONTIEF_UCB1_LIVE_RANK0_BONUS).abs()
            <= 1e-12
    );
    assert!((leontief_ucb1_live_ranked_bonus(&sparse, key_b) - two_thirds).abs() <= 1e-12);
    assert!((leontief_ucb1_live_ranked_bonus(&sparse, key_c) - third).abs() <= 1e-12);
    // Regression: the old clamping handed ranks 10 and 20 the identical
    // last-position bonus; gapped ranks must stay strictly rank-dependent.
    assert!(
        leontief_ucb1_live_ranked_bonus(&sparse, key_b)
            > leontief_ucb1_live_ranked_bonus(&sparse, key_c),
        "gapped ranks must stay strictly rank-dependent"
    );

    // Dense 0-based [0, 1, 2] and 1-based [1, 2, 3] writer ranks are
    // unchanged: identical bonuses in the same sorted order.
    for live in [
        vec![ranked(key_a, 0), ranked(key_b, 1), ranked(key_c, 2)],
        vec![ranked(key_a, 1), ranked(key_b, 2), ranked(key_c, 3)],
    ] {
        assert!(
            (leontief_ucb1_live_ranked_bonus(&live, key_a) - LEONTIEF_UCB1_LIVE_RANK0_BONUS).abs()
                <= 1e-12
        );
        assert!((leontief_ucb1_live_ranked_bonus(&live, key_b) - two_thirds).abs() <= 1e-12);
        assert!((leontief_ucb1_live_ranked_bonus(&live, key_c) - third).abs() <= 1e-12);
    }

    // The RESULT keeps the ORIGINAL bus ranks - only the bonus scaling is
    // positional; the candidates never carry normalized positions.
    let assignments = LeontiefUcb1LiveAssignments {
        snapshot_sha256: SNAPSHOT.to_string(),
        checkpoint_seq: CHECKPOINT,
        target_keys: vec![key_a.to_string(), key_b.to_string(), key_c.to_string()],
        assignment_ranks: vec![0, 10, 20],
        effect: Default::default(),
    };
    let ranked_view = assignments.ranked_candidates();
    assert_eq!(
        ranked_view
            .iter()
            .map(|candidate| candidate.rank)
            .collect::<Vec<_>>(),
        vec![0, 10, 20],
        "ranked_candidates must keep the original bus ranks"
    );
    assert_eq!(ranked_view[0].target_key, key_a);
    assert_eq!(ranked_view[1].target_key, key_b);
    assert_eq!(ranked_view[2].target_key, key_c);
}

// ===========================================================================
// Mission evaluation: rank-dependent steering + CR3 clamp tie-breaker.
// ===========================================================================

fn mission(protocol: &str, module: &str, function: &str, id: usize) -> ConcreteExecutionSeed4D {
    ConcreteExecutionSeed4D::new_canonical(
        protocol,
        module,
        function,
        "0xpkg148",
        341_905_794,
        id,
        id,
    )
}

#[test]
fn rank_order_changes_mission_evaluation_score() {
    let single = vec![mission("cetus_clmm", "pool", "flash_swap", 1)];
    let single_pool = [0usize];
    let live_cetus_first = vec![
        ranked("cetus_clmm::pool::flash_swap", 0),
        ranked("navi_prime::lending::borrow", 1),
    ];
    let live_navi_first = vec![
        ranked("navi_prime::lending::borrow", 0),
        ranked("cetus_clmm::pool::flash_swap", 1),
    ];
    let evaluate = |live: Option<&[LeontiefUcb1LiveRankedCandidate]>| {
        select_next_adaptive_mission_idx_with_grounding_and_live_ranks(
            &single,
            &[("Tier1", single_pool.as_slice())],
            1,
            None,
            false,
            &PersistedFeedbackState::default(),
            &HashMap::new(),
            // No cypher candidates: isolates the rank-dependent live term.
            &[],
            "FOCUSED_EXP_WEIGHTED",
            None,
            &[],
            None,
            None,
            live,
        )
        .mission_score
    };
    let score_rank0 = evaluate(Some(live_cetus_first.as_slice()));
    let score_rank1 = evaluate(Some(live_navi_first.as_slice()));
    let score_baseline = evaluate(None);
    let half_bonus = LEONTIEF_UCB1_LIVE_RANK0_BONUS / 2.0;
    // Rank 0 of 2 carries the full bonus, rank 1 exactly half of it, and the
    // baseline (no live candidates) carries none.
    assert!((score_rank0 - score_rank1 - half_bonus).abs() <= 1e-12);
    assert!((score_rank1 - score_baseline - half_bonus).abs() <= 1e-12);
    assert!(score_rank0 > score_baseline);
}

/// Two missions whose raw scores both exceed the same clamp bound. The pool
/// order always scans the lower-live-ranked mission FIRST, so only the CR3
/// tie-breaker (live rank strictly after the bounded score) can make the
/// higher-ranked live mission win; both live orders are tested.
fn clamp_tiebreak_setup(
    offset: f64,
) -> (
    Vec<ConcreteExecutionSeed4D>,
    [usize; 2],
    PersistedFeedbackState,
) {
    let missions = vec![
        mission("cetus_clmm", "pool", "flash_swap", 1),
        mission("navi_prime", "lending", "borrow", 2),
    ];
    // Pool order [B, A]: the lower-live-ranked mission is scanned first.
    let pool = [1usize, 0usize];
    let mut persisted = PersistedFeedbackState::default();
    // A symmetric dominating feedback offset drives BOTH raw scores past the
    // same clamp bound, so the clamped scores tie exactly.
    persisted
        .target_penalty_offsets
        .insert("cetus_clmm::pool::flash_swap".to_string(), offset);
    persisted
        .target_penalty_offsets
        .insert("navi_prime::lending::borrow".to_string(), offset);
    (missions, pool, persisted)
}

fn select_with_live(
    missions: &[ConcreteExecutionSeed4D],
    pool: &[usize],
    persisted: &PersistedFeedbackState,
    live: Option<&[LeontiefUcb1LiveRankedCandidate]>,
) -> shadow_rust_controller::mission_filter::AdaptiveMissionSelection {
    select_next_adaptive_mission_idx_with_grounding_and_live_ranks(
        missions,
        &[("Tier1", pool)],
        1,
        None,
        false,
        persisted,
        &HashMap::new(),
        &[],
        "FOCUSED_EXP_WEIGHTED",
        None,
        &[],
        None,
        None,
        live,
    )
}

#[test]
fn rank_tiebreak_decides_at_upper_clamp_bound_in_both_directions() {
    let (missions, pool, persisted) = clamp_tiebreak_setup(5.0);
    // Direction 1: cetus carries live rank 0 (full bonus). It is scanned
    // AFTER navi (rank 1), so only the tie-breaker can select it.
    let live_cetus_first = vec![
        ranked("cetus_clmm::pool::flash_swap", 0),
        ranked("navi_prime::lending::borrow", 1),
    ];
    let sel = select_with_live(
        &missions,
        &pool,
        &persisted,
        Some(live_cetus_first.as_slice()),
    );
    assert_eq!(sel.mission_idx, 0, "higher live rank must win the cap tie");
    assert_eq!(
        sel.mission_score, 2.5,
        "the upper clamp bound is never violated"
    );

    // Direction 2: navi carries live rank 0 and is ALSO scanned first - it
    // must still win, proving the tie-breaker is symmetric.
    let live_navi_first = vec![
        ranked("navi_prime::lending::borrow", 0),
        ranked("cetus_clmm::pool::flash_swap", 1),
    ];
    let sel = select_with_live(
        &missions,
        &pool,
        &persisted,
        Some(live_navi_first.as_slice()),
    );
    assert_eq!(sel.mission_idx, 1, "higher live rank must win the cap tie");
    assert_eq!(
        sel.mission_score, 2.5,
        "the upper clamp bound is never violated"
    );
}

#[test]
fn rank_tiebreak_decides_at_lower_clamp_bound_in_both_directions() {
    let (missions, pool, persisted) = clamp_tiebreak_setup(-5.0);
    // A symmetric dominating negative offset drives BOTH raw scores below
    // the lower clamp bound (0.02); the clamped scores tie exactly there.
    let live_cetus_first = vec![
        ranked("cetus_clmm::pool::flash_swap", 0),
        ranked("navi_prime::lending::borrow", 1),
    ];
    let sel = select_with_live(
        &missions,
        &pool,
        &persisted,
        Some(live_cetus_first.as_slice()),
    );
    assert_eq!(
        sel.mission_idx, 0,
        "higher live rank must win the lower-cap tie"
    );
    assert_eq!(
        sel.mission_score, 0.02,
        "the lower clamp bound is never violated"
    );

    let live_navi_first = vec![
        ranked("navi_prime::lending::borrow", 0),
        ranked("cetus_clmm::pool::flash_swap", 1),
    ];
    let sel = select_with_live(
        &missions,
        &pool,
        &persisted,
        Some(live_navi_first.as_slice()),
    );
    assert_eq!(
        sel.mission_idx, 1,
        "higher live rank must win the lower-cap tie"
    );
    assert_eq!(
        sel.mission_score, 0.02,
        "the lower clamp bound is never violated"
    );
}

#[test]
fn wal_read_transaction_pins_generation_and_assignments_during_replan() {
    let dir = unique_temp_dir("wal_snapshot_replan");
    let db_path = write_bus(&dir, &[base_generation(SNAPSHOT, 1)]);
    let reader = Connection::open_with_flags(
        &db_path,
        rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY | rusqlite::OpenFlags::SQLITE_OPEN_NO_MUTEX,
    )
    .expect("open WAL snapshot reader");
    reader
        .execute_batch(
            "PRAGMA query_only = ON; PRAGMA trusted_schema = OFF; PRAGMA foreign_keys = ON;",
        )
        .expect("reader pragmas");
    let tx = reader
        .unchecked_transaction()
        .expect("begin pinned WAL read");
    let status: String = tx
        .query_row(
            "SELECT status FROM leontief_ucb1_generation WHERE generation_id = ?1",
            params![SNAPSHOT],
            |row| row.get(0),
        )
        .expect("read generation before replan");
    assert_eq!(status, "SUCCESS");

    let mut writer = Connection::open(&db_path).expect("open replan writer");
    writer
        .execute_batch("PRAGMA journal_mode = WAL; PRAGMA foreign_keys = ON;")
        .expect("configure replan writer");
    let replan = writer
        .transaction_with_behavior(TransactionBehavior::Immediate)
        .expect("begin replan transaction");
    replan
        .execute(
            "UPDATE leontief_ucb1_generation SET reward_policy = 'demo_top_cascade', write_seq = 2 WHERE generation_id = ?1",
            params![SNAPSHOT],
        )
        .expect("replace generation with demo policy");
    replan
        .execute(
            "DELETE FROM leontief_ucb1_assignment WHERE generation_id = ?1",
            params![SNAPSHOT],
        )
        .expect("replace assignments with demo rows");
    replan
        .execute(
            "INSERT INTO leontief_ucb1_assignment (generation_id, rank, step, target_key, is_exploration, channel) VALUES (?1, 99, 99, 'demo::reward', 0, 'head')",
            params![SNAPSHOT],
        )
        .expect("insert demo assignment");
    replan.commit().expect("commit demo replan");

    // The pinned WAL snapshot still sees the original zero-policy generation
    // and its original assignments, never a mixture of old metadata and the
    // newly committed demo rows.
    let policy: String = tx
        .query_row(
            "SELECT reward_policy FROM leontief_ucb1_generation WHERE generation_id = ?1",
            params![SNAPSHOT],
            |row| row.get(0),
        )
        .expect("read generation in pinned snapshot");
    assert_eq!(policy, "zero");
    let mut stmt = tx
        .prepare("SELECT target_key FROM leontief_ucb1_assignment WHERE generation_id = ?1 ORDER BY rank ASC")
        .expect("prepare pinned assignment read");
    let rows = stmt
        .query_map(params![SNAPSHOT], |row| row.get::<_, String>(0))
        .expect("read assignments in pinned snapshot");
    let keys: Vec<String> = rows.map(|row| row.expect("assignment row")).collect();
    assert_eq!(keys.len(), 6);
    assert!(!keys.iter().any(|key| key == "demo::reward"));
    drop(stmt);
    tx.commit().expect("finish pinned WAL read");

    // A fresh reader sees the committed demo policy and rejects it fail-closed.
    assert!(load_verified_leontief_ucb1_next_assignments(&dir, &expected_generation()).is_none());
}
