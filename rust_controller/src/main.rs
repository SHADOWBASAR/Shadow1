//! Project SHADOW: Distributed Rust Controller CLI & Daemon.
//!
//! Orchestrates heavy-compute verification on dedicated cloud instances:
//! - Movy (VM 1): fuzzing.
//! - PARALLAX (VM 2): Fork replay across NAVI Prime, Cetus, Suilend, and DeepBook v3.
//! - Move Prover / SMT: Boogie, Z3, cvc5 formal proof verification.
//! - Multi-Strategy Audit & Anti-FP Filter ($\Phi_{\text{filter}}$): Dual-tool confirmation,
//!   Anti-Loop Circuit Breaker, Multi-Bug combinations (A1 x D1 x E1 x F2 x F1), and BigQuery streaming.

use chrono::Utc;
use clap::{Parser, Subcommand};
use serde::{Deserialize, Serialize};
use sha2::Digest;
use shadow_rust_controller::cloud_sync::{CloudSyncClient, CloudSyncConfig};
use shadow_rust_controller::framework_adapters::HarvestedPtbJobBinding;
use shadow_rust_controller::multi_protocol_aggregator::{
    MultiProtocolAggregator, RawFrameworkInputs,
};
use shadow_rust_controller::parallax_fork::{ParallaxForkConfig, ParallaxForkRunner};
use shadow_rust_controller::prover_smt::{ProverSmtConfig, ProverSmtRunner};
use shadow_rust_controller::result_schema::{
    apply_phi_anti_fp_filter, ExecutionStatus, FrameworkLogicTelemetry, NormalizedResult,
    PropertyStatus, StrictGateVerdict,
};
use shadow_rust_controller::ring_resonance::{
    analyze_ring_divergence, verify_ring_divergence_control_artifact, RingDivergenceRequest,
};
use shadow_rust_controller::scheduler::{ArmSelectionOutcome, ToolArm, Ucb1BiTelemetryRow};
// PKG-165 T1 (#11): Helix storage routing is delegated to the storage_router
// module (storage_router::helix_routing); the orchestrator only consumes it.
use shadow_rust_controller::storage_router::helix_routing::{
    append_helix_storage_routing_receipt, decide_helix_storage_routing,
    merge_helix_storage_routing, HelixStorageRoutingDecision,
};
use shadow_rust_controller::validation_gate::{TargetIsolationVerdict, ValidationGate};
use shadow_rust_controller::vm_execution_bridge::{
    movy_subcommand_spawn_decision_for_role, tool_arm_spawn_decision_for_role, MovySubcommand,
    RoleSpawnDecision, VmExecutionBridge,
};

pub const MOVY_ONLY_PRIMARY_DESIRED_ROLE: &str = "movy_only_primary";
pub const ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE: &str =
    "orthogonal_frameworks_graphs_zero_production_movy";

/// Maps the two desired-role labels from the active SSOT onto the exact runtime
/// role signals consumed by the central VM-bridge Role x Tool/Subcommand matrix.
/// Matching is exact after trimming; unknown values remain unmanaged.
pub fn canonical_controller_spawn_role(raw_role: Option<&str>) -> Option<&str> {
    match raw_role.map(str::trim) {
        Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE) => Some("azure_primary_multirole"),
        Some(ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE) => Some("azure_heavy_verifier"),
        other => other,
    }
}

/// Normalizes only the two documented desired-role aliases before any CLI or
/// daemon side path can spawn a tool. Existing runtime role signals and unknown
/// roles are left byte-identical. This mutates no file, service or cloud state.
fn normalize_controller_node_role_env_for_spawn_contract() {
    let raw = std::env::var("SHADOW_NODE_ROLE").ok();
    let canonical = canonical_controller_spawn_role(raw.as_deref());
    if canonical != raw.as_deref() {
        if let Some(role) = canonical {
            std::env::set_var("SHADOW_NODE_ROLE", role);
        }
    }
}

/// Only explicitly named Primary/Hybrid roles may launch controller-owned `movy sui fuzz`.
/// An Azure Heavy Verifier hostname (`shadow-azure-worker`, `gcp-spot-recovery`, `shadow-azure-heavy`)
/// remains blocked even if a primary role was set by mistake, while `shadow-azure-primary`
/// (`azure_primary_multirole`) is explicitly authorized.
pub fn controller_movy_fuzz_allowed(role: Option<&str>, hostname: Option<&str>) -> bool {
    let host = hostname.unwrap_or("").trim().to_ascii_lowercase();
    if host == "shadow-azure-worker"
        || host.starts_with("shadow-azure-worker.")
        || host == "gcp-spot-recovery"
        || host.starts_with("gcp-spot-recovery.")
        || host == "shadow-azure-heavy"
        || host.starts_with("shadow-azure-heavy.")
    {
        return false;
    }
    match movy_subcommand_spawn_decision_for_role(
        canonical_controller_spawn_role(role),
        MovySubcommand::SuiFuzz,
    ) {
        RoleSpawnDecision::Allowed => true,
        RoleSpawnDecision::RoleBlocked { .. } => false,
        RoleSpawnDecision::UnmanagedNode { .. } => matches!(
            role.map(str::trim)
                .map(|r| r.to_ascii_lowercase())
                .as_deref(),
            Some("azure_primary" | "gcp_primary_multirole" | "gcp_primary" | "primary" | "node1")
                | Some("gcp_secondary_hybrid" | "gcp_secondary" | "secondary")
        ),
    }
}

fn controller_movy_fuzz_allowed_here() -> bool {
    let role = std::env::var("SHADOW_NODE_ROLE").ok();
    let hostname = std::fs::read_to_string("/etc/hostname")
        .ok()
        .or_else(|| std::env::var("HOSTNAME").ok());
    controller_movy_fuzz_allowed(role.as_deref(), hostname.as_deref())
}

/// Apply the runtime role decision to the actual selection inputs. This same
/// function is exercised by the isolated Azure/GCP role regression tests.
pub fn mask_controller_movy_fuzz_arm(
    eligible_arms: &mut std::collections::HashSet<ToolArm>,
    catalog_prior: &mut Option<(ToolArm, f64)>,
    fuzz_allowed: bool,
) {
    if !fuzz_allowed {
        eligible_arms.remove(&ToolArm::MovyFuzzer);
        if matches!(catalog_prior, Some((ToolArm::MovyFuzzer, _))) {
            *catalog_prior = None;
        }
    }
}

/// PKG-162 R4 (2026-12-29): the controller's own `SHADOW_NODE_ROLE` signal - the same
/// existing source the fuzz gate reads; no new environment switch is introduced.
fn controller_node_role_string() -> Option<String> {
    let raw = std::env::var("SHADOW_NODE_ROLE").ok();
    canonical_controller_spawn_role(raw.as_deref()).map(str::to_string)
}

/// PKG-162 R4: typed dual-VM role gating for the controller's arm eligibility, applied
/// BEFORE any scheduler selection. VM1 `azure_primary_multirole` keeps ONLY the Movy arms
/// (dedicated Movy engine: all 10 CLI subcommands, event-driven); VM2
/// `azure_heavy_verifier` drops ALL Movy arms (ZERO ALL Movy, incl. one-shots) and keeps
/// the orthogonal set (Prover/Skry/Revela/MoveScanner/Knowdit/TripleSMT/PARALLAX).
/// Unknown/unset roles are `UnmanagedNode` - the mask is left untouched, so no unknown
/// role is ever silently defaulted onto either VM contract.
pub fn mask_controller_arms_for_node_role(
    raw_role: Option<&str>,
    eligible_arms: &mut std::collections::HashSet<ToolArm>,
    catalog_prior: &mut Option<(ToolArm, f64)>,
) {
    let raw_role = canonical_controller_spawn_role(raw_role);
    eligible_arms.retain(|arm| {
        !matches!(
            tool_arm_spawn_decision_for_role(raw_role, *arm),
            RoleSpawnDecision::RoleBlocked { .. }
        )
    });
    if let Some((prior_arm, _)) = *catalog_prior {
        if !eligible_arms.contains(&prior_arm) {
            *catalog_prior = None;
        }
    }
}

/// PKG-162 R4: direct-Main-caller gate for Movy subcommand spawns (the post-Prover
/// `movy sui test` supplement). Returns `Some(denial)` exactly when the typed central
/// decision is `RoleBlocked`; unmanaged nodes keep their historical behavior.
pub fn controller_movy_subcommand_blocked_for_role(
    raw_role: Option<&str>,
    subcommand: MovySubcommand,
) -> Option<String> {
    match movy_subcommand_spawn_decision_for_role(
        canonical_controller_spawn_role(raw_role),
        subcommand,
    ) {
        RoleSpawnDecision::RoleBlocked { role, reason } => Some(format!(
            "role={} denied movy {}: {}",
            role.as_str(),
            subcommand.cli_subcommand_tokens().join(" "),
            reason
        )),
        RoleSpawnDecision::Allowed | RoleSpawnDecision::UnmanagedNode { .. } => None,
    }
}

/// PKG-162 R4: direct-Main-caller gate for Movy tool-arm dispatches (the `MovyConcolic`
/// arm and the co-verifier followup). Same typed contract as above.
pub fn controller_tool_arm_blocked_for_role(
    raw_role: Option<&str>,
    arm: ToolArm,
) -> Option<String> {
    match tool_arm_spawn_decision_for_role(canonical_controller_spawn_role(raw_role), arm) {
        RoleSpawnDecision::RoleBlocked { role, reason } => Some(format!(
            "role={} denied arm {}: {}",
            role.as_str(),
            arm.name(),
            reason
        )),
        RoleSpawnDecision::Allowed | RoleSpawnDecision::UnmanagedNode { .. } => None,
    }
}

/// PKG-163 REVIEW FIX (VM1 Movy export): role decision for the Parallel Slice D
/// repo-export path. The Movy `analysis export-repo-info` export is gated by its
/// OWN central Role x Subcommand contract (VM1 `azure_primary_multirole` is the
/// dedicated Movy engine and keeps it; VM2 `azure_heavy_verifier` denies every
/// Movy subcommand), while the Revela `.mv` fallback is gated separately by the
/// Role x ToolArm contract. The previous single guard tested only the Revela
/// fallback arm, so VM1 wrongly lost its intended Movy export and VM2 could
/// reach the export path through its allowed Revela arm.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum SliceDExportRoleDecision {
    /// The Movy export subcommand itself is role-blocked (VM2: ZERO ALL Movy):
    /// the whole Parallel Slice D is skipped, fail-closed with the denial.
    MovyExportRoleBlocked { denial: String },
    /// The Movy export is allowed but the Revela fallback arm is role-blocked
    /// (VM1 keeps ONLY Movy arms): export-only Slice D, no Revela fallback.
    ExportOnlyRevelaBlocked { denial: String },
    /// Export and Revela fallback are both allowed (unmanaged nodes: the
    /// historical combined path with the Revela fallback stays available).
    ExportWithRevelaFallback,
}

/// Resolves the Parallel Slice D role decision from the same central
/// Role x Subcommand / Role x ToolArm chokepoints used by every other side path.
pub fn controller_slice_d_export_role_decision(raw_role: Option<&str>) -> SliceDExportRoleDecision {
    if let Some(denial) = controller_movy_subcommand_blocked_for_role(
        raw_role,
        MovySubcommand::AnalysisExportRepoInfo,
    ) {
        return SliceDExportRoleDecision::MovyExportRoleBlocked { denial };
    }
    match controller_tool_arm_blocked_for_role(raw_role, ToolArm::RevelaDecompile) {
        Some(denial) => SliceDExportRoleDecision::ExportOnlyRevelaBlocked { denial },
        None => SliceDExportRoleDecision::ExportWithRevelaFallback,
    }
}

/// PKG-163 REVIEW FIX (VM1 Movy export): export-only Parallel Slice D for nodes
/// whose role contract denies the Revela fallback arm (VM1
/// `azure_primary_multirole` keeps ONLY Movy arms). Mirrors the cadence
/// (`iter_count % 5 == 0`) and manifest-root resolution of
/// `run_parallel_slice_d_repo_export_or_revela`, but never spawns the Revela
/// decompiler: a denied fallback becomes a structured skip that carries the
/// exact denial reason, never a role leak.
async fn run_slice_d_movy_export_only(
    pkg_path: &std::path::Path,
    db_path: &std::path::Path,
    iter_count: u64,
    revela_denial: &str,
) -> shadow_rust_controller::vm_execution_bridge::ParallelSliceDOutcome {
    let start = std::time::Instant::now();
    let skipped_revela = |mode: &'static str, reason: String| {
        shadow_rust_controller::vm_execution_bridge::ParallelSliceDOutcome {
            mode,
            exit_code: 0,
            duration_ms: start.elapsed().as_millis() as u64,
            skipped: true,
            skip_reason: Some(reason),
            stdout: String::new(),
            stderr: String::new(),
        }
    };
    if iter_count % 5 != 0 {
        return skipped_revela(
            "skipped_revela_role_blocked",
            format!("revela fallback denied by node role: {revela_denial}"),
        );
    }
    let Some(manifest_root) = VmExecutionBridge::resolve_move_package_root_with_manifest(pkg_path)
    else {
        return skipped_revela(
            "skipped_no_manifest_revela_role_blocked",
            format!(
                "no Move.toml manifest under {}; revela fallback denied by node role: {revela_denial}",
                pkg_path.display()
            ),
        );
    };
    if let Some(parent) = db_path.parent() {
        let _ = tokio::fs::create_dir_all(parent).await;
    }
    let db_url = VmExecutionBridge::format_sqlite_rwc_url(db_path);
    match VmExecutionBridge::run_movy_analysis_export_repo_info(&manifest_root, &db_url).await {
        Ok(res) if res.exit_code == 0 => {
            shadow_rust_controller::vm_execution_bridge::ParallelSliceDOutcome {
                mode: "movy_export_repo_info",
                exit_code: 0,
                duration_ms: res.duration_ms,
                skipped: false,
                skip_reason: None,
                stdout: res.stdout,
                stderr: res.stderr,
            }
        }
        Ok(res) => {
            let reason = format!(
                "export_repo_info_exit_{}: {}; revela fallback denied by node role: {}",
                res.exit_code,
                res.stderr
                    .trim()
                    .lines()
                    .next()
                    .unwrap_or("export_repo_info_failed"),
                revela_denial
            );
            shadow_rust_controller::vm_execution_bridge::ParallelSliceDOutcome {
                mode: "skipped_export_failed_revela_role_blocked",
                exit_code: 0,
                duration_ms: res.duration_ms,
                skipped: true,
                skip_reason: Some(reason),
                stdout: res.stdout,
                stderr: res.stderr,
            }
        }
        Err(e) => {
            let reason = format!(
                "export_repo_info_io_err: {e}; revela fallback denied by node role: {revela_denial}"
            );
            shadow_rust_controller::vm_execution_bridge::ParallelSliceDOutcome {
                mode: "skipped_export_io_error_revela_role_blocked",
                exit_code: 0,
                duration_ms: start.elapsed().as_millis() as u64,
                skipped: true,
                skip_reason: Some(reason),
                stdout: String::new(),
                stderr: e.to_string(),
            }
        }
    }
}

/// PKG-163 REVIEW FIX (cooldown deadlock): AdapterHealth cooldown windows are
/// counted in bandit steps, but a closed-eligibility round performs no dispatch
/// and therefore never advances `total_steps`. On the Movy-only node role (VM1),
/// two cooled-down Movy arms previously wedged the daemon into a PERMANENT
/// no-dispatch skip loop. Each closed round now ticks every non-permanent
/// transient cooldown exactly one step toward expiry, so dispatch recovers after
/// at most the bounded backoff window (<= 8 closed rounds). Permanently
/// unavailable arms (exit 127 / three crash panics) stay fail-closed until an
/// explicit successful probe; nothing reopens `base_available` and no pull,
/// reward or step is fabricated.
pub fn tick_closed_round_transient_cooldowns(
    bandit: &mut shadow_rust_controller::scheduler::Ucb1Bandit,
) -> usize {
    let step = bandit.total_steps;
    let mut ticked = 0usize;
    for entry in bandit.adapter_health.entries.values_mut() {
        if !entry.permanently_unavailable && entry.cooldown_until_step > step {
            entry.cooldown_until_step -= 1;
            ticked += 1;
        }
    }
    ticked
}

/// Python-owned control row read by Rust through a genuinely read-only SQLite
/// connection. The table owner is scripts/ops/shadow_control_channel_bridge.py.
#[derive(Debug, Clone, PartialEq)]
pub struct IpcMovyControlRow {
    pub target_name: String,
    pub checkpoint: u64,
    pub package_digest: String,
    pub privilege_functions: Vec<String>,
    pub include_modules: Vec<String>,
    pub include_functions: Vec<String>,
    pub pyth_status: String,
    pub pyth_freshness_ms: u64,
    pub pyth_vaa_verified: bool,
    pub pyth_feed_count: u64,
    pub mutation_policy_bcs: Option<Vec<u8>>,
    pub updated_at_ms: i64,
}

fn parse_ipc_control_csv(raw: &str) -> Vec<String> {
    let mut values = Vec::new();
    for value in raw
        .split(',')
        .map(str::trim)
        .filter(|v| !v.is_empty())
        .take(128)
    {
        if value.len() <= 512 && !value.chars().any(char::is_whitespace) {
            if !values.iter().any(|existing| existing == value) {
                values.push(value.to_string());
            }
        }
    }
    values
}

impl IpcMovyControlRow {
    fn to_legacy_control_json(&self) -> serde_json::Value {
        let mutation_policy_hex = self.mutation_policy_bcs.as_ref().map(|bytes| {
            bytes
                .iter()
                .map(|byte| format!("{:02x}", byte))
                .collect::<String>()
        });
        serde_json::json!({
            "schema_version": "shadow-movy-ipc-v1",
            "target_name": self.target_name,
            "checkpoint": self.checkpoint,
            "package_digest": self.package_digest,
            "privilege_functions": self.privilege_functions,
            "priority_functions": self.privilege_functions,
            "include_modules": self.include_modules,
            "include_functions": self.include_functions,
            "pyth_feed_status": self.pyth_status,
            "pyth_freshness_epoch_ms": self.pyth_freshness_ms,
            "pyth_vaa_verified": self.pyth_vaa_verified,
            "pyth_feed_telemetry": {
                "status": self.pyth_status,
                "freshness_epoch_ms": self.pyth_freshness_ms,
                "vaa_verified": self.pyth_vaa_verified,
            },
            "mutation_policy_bcs_hex": mutation_policy_hex,
            "updated_at_ms": self.updated_at_ms,
            "control_channel": "ipc_movy_control",
        })
    }

    fn merge_into_legacy_control_json(
        &self,
        legacy: Option<serde_json::Value>,
    ) -> serde_json::Value {
        let mut merged = legacy
            .and_then(|value| value.as_object().cloned())
            .unwrap_or_default();
        if let serde_json::Value::Object(overlay) = self.to_legacy_control_json() {
            for (key, value) in overlay {
                merged.insert(key, value);
            }
        }
        serde_json::Value::Object(merged)
    }
}

/// Reads and target-binds one Python control row. Missing DB/row retains the
/// legacy fallback; malformed or cross-target rows are explicit errors.
pub fn read_ipc_movy_control(
    bus_path: &std::path::Path,
    target_name: &str,
    expected_package_digest: &str,
    expected_checkpoint: u64,
) -> Result<Option<IpcMovyControlRow>, String> {
    use rusqlite::OptionalExtension;

    if !bus_path.is_file() {
        return Ok(None);
    }
    if target_name.trim().is_empty()
        || expected_package_digest.trim().is_empty()
        || expected_checkpoint == 0
    {
        return Err("control target binding requires target, package digest and checkpoint".into());
    }
    let connection = rusqlite::Connection::open_with_flags(
        bus_path,
        rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY | rusqlite::OpenFlags::SQLITE_OPEN_NO_MUTEX,
    )
    .map_err(|error| {
        format!(
            "open control bus read-only {}: {}",
            bus_path.display(),
            error
        )
    })?;
    connection
        .busy_timeout(std::time::Duration::from_secs(5))
        .map_err(|error| format!("control reader busy_timeout: {}", error))?;
    connection
        .execute_batch("PRAGMA query_only=ON;")
        .map_err(|error| format!("control reader query_only: {}", error))?;
    let mut statement = connection
        .prepare(
            "SELECT target_name, checkpoint, package_digest, privilege_fns_csv,
                    include_modules_csv, include_functions_csv, pyth_status,
                    pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                    mutation_policy_bcs, updated_at_ms
             FROM ipc_movy_control WHERE target_name = ?1 LIMIT 1",
        )
        .map_err(|error| format!("prepare control reader: {}", error))?;
    let control = statement
        .query_row(rusqlite::params![target_name], |row| {
            let privilege_csv: String = row.get("privilege_fns_csv")?;
            let modules_csv: String = row.get("include_modules_csv")?;
            let functions_csv: String = row.get("include_functions_csv")?;
            Ok(IpcMovyControlRow {
                target_name: row.get("target_name")?,
                checkpoint: row.get::<_, i64>("checkpoint")? as u64,
                package_digest: row.get("package_digest")?,
                privilege_functions: parse_ipc_control_csv(&privilege_csv),
                include_modules: parse_ipc_control_csv(&modules_csv),
                include_functions: parse_ipc_control_csv(&functions_csv),
                pyth_status: row.get("pyth_status")?,
                pyth_freshness_ms: row.get::<_, i64>("pyth_freshness_ms")? as u64,
                pyth_vaa_verified: row.get::<_, i64>("pyth_vaa_verified")? == 1,
                pyth_feed_count: row.get::<_, i64>("pyth_feed_count")? as u64,
                mutation_policy_bcs: row.get("mutation_policy_bcs")?,
                updated_at_ms: row.get("updated_at_ms")?,
            })
        })
        .optional()
        .map_err(|error| format!("read ipc_movy_control {}: {}", target_name, error))?;
    if let Some(ref row) = control {
        if row.target_name != target_name
            || row.package_digest.trim() != expected_package_digest.trim()
            || row.checkpoint != expected_checkpoint
            || row.updated_at_ms <= 0
        {
            return Err(format!(
                "reject cross-target/stale control binding target={} checkpoint={} package={}",
                target_name, expected_checkpoint, expected_package_digest
            ));
        }
    }
    Ok(control)
}

/// Owned source target for the real PKG163 ring-divergence stage caller.
/// `generation` is the controller's control-emission generation (the daemon
/// iteration), never an alias for the Sui checkpoint or package digest.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RingControlStageInput {
    pub package_path: std::path::PathBuf,
    pub target_module: String,
    pub target_function: String,
    pub generation: u32,
    pub tau: u128,
}

impl RingControlStageInput {
    pub fn new(
        package_path: std::path::PathBuf,
        target_module: String,
        target_function: String,
        generation: u32,
    ) -> Self {
        Self {
            package_path,
            target_module,
            target_function,
            generation,
            tau: 1,
        }
    }
}

/// Observable Writer -> adapter effect of one control-stage call. Analysis
/// failures never fabricate ring values and never suppress the already
/// validated legacy selector handoff; they are reported explicitly.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RingControlStageEffect {
    pub status: String,
    pub magic_numbers_added: usize,
    pub source_sha256: Option<String>,
    pub detail: String,
}

/// Materializes the already validated row into the legacy adapter handoff and,
/// when requested, runs the REAL source-grounded QF_BV256-vs-Z/Stern-Brocot
/// analysis. The integrity-checked ring artifact stays nested and unchanged;
/// only its numeric constants are deduplicated into the top-level
/// `magic_numbers` array consumed by movy-fuzz `input.rs` -> FuzzMetadata.
/// SQLite remains Python-single-writer; this JSON is only Rust's adapter input.
pub fn stage_ipc_movy_control_json(
    control: &IpcMovyControlRow,
    target_path: &std::path::Path,
    ring_input: Option<&RingControlStageInput>,
) -> Result<RingControlStageEffect, String> {
    let legacy = std::fs::read_to_string(target_path)
        .ok()
        .and_then(|raw| serde_json::from_str::<serde_json::Value>(&raw).ok());
    if legacy.is_none() {
        return Err(format!(
            "refusing to stage control without a valid adapter document {}",
            target_path.display()
        ));
    }
    let mut merged = control.merge_into_legacy_control_json(legacy);
    let mut effect = RingControlStageEffect {
        status: "not_requested".to_string(),
        magic_numbers_added: 0,
        source_sha256: None,
        detail: "legacy selector staging only".to_string(),
    };
    let magic_token = |value: &serde_json::Value| {
        value
            .as_str()
            .map(str::to_string)
            .or_else(|| value.as_u64().map(|n| n.to_string()))
    };
    if let Some(input) = ring_input {
        // A new analysis supersedes the previous ring artifact. Remove its
        // old pool values before analyzing so a later NotGrounded/error cannot
        // leave stale source provenance or stale ring constants in the adapter.
        let previous_ring_magic = merged
            .get("ring_divergence_artifact")
            .and_then(|artifact| artifact.get("magic_numbers"))
            .and_then(|values| values.as_array())
            .map(|values| {
                values
                    .iter()
                    .filter_map(&magic_token)
                    .collect::<std::collections::HashSet<_>>()
            })
            .unwrap_or_default();
        if let Some(merged_obj) = merged.as_object_mut() {
            merged_obj.remove("ring_divergence_artifact");
            if !previous_ring_magic.is_empty() {
                if let Some(values) = merged_obj.get_mut("magic_numbers") {
                    let values = values.as_array_mut().ok_or_else(|| {
                        "staged control magic_numbers must be an array".to_string()
                    })?;
                    values.retain(|value| {
                        magic_token(value)
                            .map(|token| !previous_ring_magic.contains(&token))
                            .unwrap_or(true)
                    });
                }
            }
        }
        let request = RingDivergenceRequest::new(
            &input.package_path,
            &input.target_module,
            &input.target_function,
            input.tau,
            input.generation,
        );
        match analyze_ring_divergence(&request) {
            Ok(analysis) => {
                let artifact = analysis.to_control_artifact();
                verify_ring_divergence_control_artifact(
                    &artifact,
                    &analysis.source_sha256,
                    input.generation,
                )
                .map_err(|error| format!("verify staged ring artifact: {error}"))?;
                let target_matches = merged.get("target_module").and_then(|v| v.as_str())
                    == Some(input.target_module.as_str())
                    && merged.get("target_function").and_then(|v| v.as_str())
                        == Some(input.target_function.as_str());
                if !target_matches {
                    return Err(
                        "ring stage target mismatch: refusing cross-target magic-number injection"
                            .to_string(),
                    );
                }
                let ring_magic = analysis.magic_number_pool();
                let merged_obj = merged
                    .as_object_mut()
                    .ok_or_else(|| "staged control must be a JSON object".to_string())?;
                let magic = merged_obj
                    .entry("magic_numbers".to_string())
                    .or_insert_with(|| serde_json::json!([]));
                let magic_arr = magic
                    .as_array_mut()
                    .ok_or_else(|| "staged control magic_numbers must be an array".to_string())?;
                let mut existing = magic_arr
                    .iter()
                    .filter_map(&magic_token)
                    .collect::<std::collections::HashSet<_>>();
                for value in ring_magic {
                    if existing.insert(value.clone()) {
                        magic_arr.push(serde_json::Value::String(value));
                        effect.magic_numbers_added += 1;
                    }
                }
                merged_obj.insert("ring_divergence_artifact".to_string(), artifact);
                effect.status = "applied_source_bound_ring_control".to_string();
                effect.source_sha256 = Some(analysis.source_sha256.clone());
                effect.detail = format!(
                    "kind={} stern_brocot={} generation={}",
                    analysis.kind.as_str(),
                    analysis.stern_brocot_status.as_str(),
                    input.generation
                );
            }
            Err(error) => {
                effect.status = "skipped_fail_closed".to_string();
                effect.detail = format!("{error:?}");
            }
        }
    }
    let raw = serde_json::to_string_pretty(&merged)
        .map_err(|error| format!("serialize staged control: {}", error))?;
    let file_name = target_path
        .file_name()
        .and_then(|name| name.to_str())
        .ok_or_else(|| "staged control has no valid file name".to_string())?;
    let temporary =
        target_path.with_file_name(format!(".{}.tmp.{}", file_name, std::process::id()));
    std::fs::write(&temporary, raw)
        .map_err(|error| format!("write staged control {}: {}", temporary.display(), error))?;
    std::fs::rename(&temporary, target_path).map_err(|error| {
        format!(
            "publish staged control {}: {}",
            target_path.display(),
            error
        )
    })?;
    Ok(effect)
}

#[derive(Debug, Clone, PartialEq)]
pub struct IpcFrameworkObservationRow {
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

pub fn framework_observation_reward_class(
    outcome: shadow_rust_controller::bandit_policy::BanditOutcomeClass,
    execution_status: &str,
    exit_code: i32,
    calibration_only: bool,
) -> &'static str {
    use shadow_rust_controller::bandit_policy::BanditOutcomeClass;
    if calibration_only {
        return "CALIBRATION_ONLY";
    }
    match outcome {
        // The existing DDL has one positive class. It carries the measured
        // reward only; neither coverage nor a confirmed witness implies E2/E3.
        BanditOutcomeClass::NewRelevantCoverage | BanditOutcomeClass::ConfirmedWitness => {
            "CLASS2_COVERAGE"
        }
        BanditOutcomeClass::RefutedByProofOrTrace | BanditOutcomeClass::RetroactiveFpRejection => {
            "CLASS3_REFUTED"
        }
        BanditOutcomeClass::TechnicalErrorOrTimeout
            if execution_status.eq_ignore_ascii_case("timeout") || exit_code == 124 =>
        {
            "TIMEOUT"
        }
        BanditOutcomeClass::CrashPanic | BanditOutcomeClass::TechnicalErrorOrTimeout => "ERROR",
        BanditOutcomeClass::StagnantRepeat => "UNPROVEN",
    }
}

/// Rust is the sole row writer for observations. INSERT OR IGNORE makes a
/// retried run idempotent without updating or deleting any existing evidence.
pub fn persist_framework_observation(
    bus_path: &std::path::Path,
    observation: &IpcFrameworkObservationRow,
) -> Result<bool, String> {
    if observation.run_id.trim().is_empty()
        || observation.framework_id.trim().is_empty()
        || observation.target_slug.trim().is_empty()
        || observation.module_fn.trim().is_empty()
        || observation.defect_class.trim().is_empty()
        || !matches!(
            observation.reward_class.as_str(),
            "CLASS2_COVERAGE"
                | "CLASS3_REFUTED"
                | "TIMEOUT"
                | "ERROR"
                | "UNPROVEN"
                | "CALIBRATION_ONLY"
        )
        || !observation.observed_delta.is_finite()
        || observation.observed_delta < 0.0
        || observation.source_sha256.len() != 64
        || !observation
            .source_sha256
            .chars()
            .all(|c| c.is_ascii_hexdigit())
        || observation.observed_at_ms <= 0
    {
        return Err("invalid ipc_framework_observations row".into());
    }
    let mut connection = rusqlite::Connection::open_with_flags(
        bus_path,
        rusqlite::OpenFlags::SQLITE_OPEN_READ_WRITE | rusqlite::OpenFlags::SQLITE_OPEN_NO_MUTEX,
    )
    .map_err(|error| format!("open observation bus {}: {}", bus_path.display(), error))?;
    connection
        .busy_timeout(std::time::Duration::from_secs(5))
        .map_err(|error| format!("observation writer busy_timeout: {}", error))?;
    connection
        .execute_batch("PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;")
        .map_err(|error| format!("observation writer pragmas: {}", error))?;
    let transaction = connection
        .transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)
        .map_err(|error| format!("begin observation transaction: {}", error))?;
    let inserted = transaction
        .execute(
            "INSERT OR IGNORE INTO ipc_framework_observations (
                run_id, framework_id, target_slug, module_fn, defect_class,
                reward_class, observed_delta, source_sha256, observed_at_ms
             ) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9)",
            rusqlite::params![
                observation.run_id,
                observation.framework_id,
                observation.target_slug,
                observation.module_fn,
                observation.defect_class,
                observation.reward_class,
                observation.observed_delta,
                observation.source_sha256,
                observation.observed_at_ms,
            ],
        )
        .map_err(|error| format!("insert framework observation: {}", error))?;
    transaction
        .commit()
        .map_err(|error| format!("commit framework observation: {}", error))?;
    Ok(inserted == 1)
}

#[cfg(test)]
mod pkg157_control_channel_tests {
    use super::*;

    fn isolated_ipc_dir(label: &str) -> std::path::PathBuf {
        std::env::temp_dir().join(format!(
            "shadow_pkg157_control_channel_{}_{}_{}",
            label,
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ))
    }

    #[test]
    fn control_read_stage_and_observation_write_are_real_sqlite_effects() {
        let ipc_dir = isolated_ipc_dir("roundtrip");
        std::fs::create_dir_all(&ipc_dir).unwrap();
        let bus_path = ipc_dir.join("shadow_ipc_bus.sqlite3");
        let connection = rusqlite::Connection::open(&bus_path).unwrap();
        connection
            .execute_batch(shadow_rust_controller::storage_router::SHADOW_IPC_BUS_SCHEMA_SQL)
            .unwrap();
        connection
            .execute(
                "INSERT INTO ipc_movy_control (
                    target_name, checkpoint, package_digest, privilege_fns_csv,
                    include_modules_csv, include_functions_csv, pyth_status,
                    pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                    mutation_policy_bcs, updated_at_ms
                 ) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12)",
                rusqlite::params![
                    "navi_prime",
                    341_905_794i64,
                    "0xreal-package",
                    "pool::swap,pool::liquidate",
                    "pool",
                    "pool::swap,pool::liquidate",
                    "VERIFIED_149B",
                    149i64,
                    1i64,
                    1i64,
                    vec![1u8, 2u8, 255u8],
                    1_000i64,
                ],
            )
            .unwrap();
        drop(connection);

        let control = read_ipc_movy_control(&bus_path, "navi_prime", "0xreal-package", 341_905_794)
            .unwrap()
            .expect("published control row");
        assert_eq!(control.privilege_functions[0], "pool::swap");
        assert_eq!(control.mutation_policy_bcs, Some(vec![1, 2, 255]));
        assert!(
            read_ipc_movy_control(&bus_path, "navi_prime", "0xwrong-package", 341_905_794,)
                .is_err()
        );

        let control_path = ipc_dir.join("movy_control_navi_prime.json");
        std::fs::write(
            &control_path,
            serde_json::json!({
                "target_name": "navi_prime",
                "target_module": "pool",
                "target_function": "swap",
                "pyth_feed_ids": ["real-feed-id"],
                "privilege_functions": ["pool::liquidate"],
                "preserved_adapter_field": "retained"
            })
            .to_string(),
        )
        .unwrap();
        let effect = stage_ipc_movy_control_json(&control, &control_path, None).unwrap();
        assert_eq!(effect.status, "not_requested");
        let staged: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(&control_path).unwrap()).unwrap();
        assert_eq!(staged["privilege_functions"][0], "pool::swap");
        assert_eq!(staged["include_functions"][0], "pool::swap");
        assert_eq!(staged["pyth_feed_ids"][0], "real-feed-id");
        assert_eq!(staged["preserved_adapter_field"], "retained");

        let observation = IpcFrameworkObservationRow {
            run_id: "pkg157-real-roundtrip".into(),
            framework_id: "Movy_Fuzzer".into(),
            target_slug: "navi_prime".into(),
            module_fn: "pool::swap".into(),
            defect_class: "DT_0001_ORACLE".into(),
            reward_class: framework_observation_reward_class(
                shadow_rust_controller::bandit_policy::BanditOutcomeClass::NewRelevantCoverage,
                "Completed",
                0,
                false,
            )
            .into(),
            observed_delta: 0.25,
            source_sha256: "ab".repeat(32),
            observed_at_ms: 2_000,
        };
        assert!(persist_framework_observation(&bus_path, &observation).unwrap());
        assert!(!persist_framework_observation(&bus_path, &observation).unwrap());
        let reader = rusqlite::Connection::open_with_flags(
            &bus_path,
            rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY,
        )
        .unwrap();
        let persisted: (String, f64, String) = reader
            .query_row(
                "SELECT reward_class, observed_delta, source_sha256
                 FROM ipc_framework_observations WHERE run_id = ?1",
                rusqlite::params![observation.run_id],
                |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?)),
            )
            .unwrap();
        assert_eq!(persisted.0, "CLASS2_COVERAGE");
        assert_eq!(persisted.1, 0.25);
        assert_eq!(persisted.2, "ab".repeat(32));
        drop(reader);
        std::fs::remove_dir_all(ipc_dir).unwrap();
    }

    #[test]
    fn observation_classes_never_promote_errors_or_calibration() {
        use shadow_rust_controller::bandit_policy::BanditOutcomeClass;
        assert_eq!(
            framework_observation_reward_class(
                BanditOutcomeClass::TechnicalErrorOrTimeout,
                "Timeout",
                124,
                false,
            ),
            "TIMEOUT"
        );
        assert_eq!(
            framework_observation_reward_class(
                BanditOutcomeClass::ConfirmedWitness,
                "Completed",
                0,
                true,
            ),
            "CALIBRATION_ONLY"
        );
        assert_eq!(
            framework_observation_reward_class(
                BanditOutcomeClass::StagnantRepeat,
                "Completed",
                0,
                false,
            ),
            "UNPROVEN"
        );
    }
}

/// An observation is not an independent witness. Dispatch entries are requests, not results.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct FrameworkValidationEvidence {
    pub target_digest: String,
    pub witness_digests: Vec<(String, String)>, // (orthogonal framework, bound target digest)
    pub patched_profit_usd: Option<f64>,
    pub unpatched_profit_usd: Option<f64>,
    pub parallax_mainnet_fork_reproduced: bool,
    pub verifier_signed_off: bool,
    pub checkpoint: Option<u64>,
    pub provenance: String,
    pub synthetic: bool,
}

pub use shadow_rust_controller::result_schema::FrameworkValidationResult;

pub fn normalize_witness_tool_and_family(tool: &str) -> (&'static str, &'static str) {
    let t = tool.trim();
    if t.eq_ignore_ascii_case("Revela")
        || t.eq_ignore_ascii_case("Revela_Decompile")
        || t.eq_ignore_ascii_case("Revela_Decompiler")
    {
        ("Revela", "decompiler")
    } else if t.eq_ignore_ascii_case("Z3") || t.eq_ignore_ascii_case("Z3_cvc5_SMT") {
        ("Z3", "smt")
    } else if t.eq_ignore_ascii_case("CVC5") {
        ("CVC5", "smt")
    } else if t.eq_ignore_ascii_case("Sui-Prover") || t.eq_ignore_ascii_case("Sui_Move_Prover") {
        ("Sui-Prover", "prover")
    } else if t.eq_ignore_ascii_case("Skry")
        || t.eq_ignore_ascii_case("Skry_Datalog")
        || t.eq_ignore_ascii_case("Skry_Datalog_CPG")
        || t.eq_ignore_ascii_case("Skry_TreeSitter")
    {
        ("Skry", "datalog")
    } else if t.eq_ignore_ascii_case("Knowdit")
        || t.eq_ignore_ascii_case("Knowdit_Semantics")
        || t.eq_ignore_ascii_case("knowdit_semantics")
        || t.eq_ignore_ascii_case("Knowdit_Suffix")
    {
        ("Knowdit", "semantics")
    } else if t.eq_ignore_ascii_case("MoveScanner")
        || t.eq_ignore_ascii_case("MoveScanner_Templates")
        || t.eq_ignore_ascii_case("Sui_EDSS_Sensor")
    {
        ("MoveScanner", "scanner")
    } else if t.eq_ignore_ascii_case("Movy")
        || t.eq_ignore_ascii_case("Movy_Fuzzer")
        || t.eq_ignore_ascii_case("Movy_Concolic")
        || t.eq_ignore_ascii_case("belobog")
        || t.eq_ignore_ascii_case("belobog_concolic")
        || t.eq_ignore_ascii_case("treetracer")
    {
        ("Movy", "fuzzer")
    } else if t.eq_ignore_ascii_case("PARALLAX-Replay")
        || t.eq_ignore_ascii_case("PARALLAX_Fork_Replay")
    {
        ("PARALLAX-Replay", "parallax")
    } else {
        ("Unknown", "unknown")
    }
}

pub fn witness_family_bit(family: &str) -> u64 {
    match family.to_ascii_lowercase().as_str() {
        "decompiler" => 1 << 0,
        "smt" | "cvc5_z3_qf_bv256" => 1 << 1,
        "prover" | "sui_move_prover_boogie" => 1 << 2,
        "datalog" | "skry_datalog" => 1 << 3,
        "semantics" | "knowdit" => 1 << 4,
        "scanner" | "movescanner_ast" => 1 << 5,
        "fuzzer" | "movy_concolic_treetracer" | "movy_fuzzer_libafl" => 1 << 6,
        "parallax" => 1 << 7,
        _ => 0,
    }
}

pub fn compute_sha256_hex(data: &str) -> String {
    let mut hasher = sha2::Sha256::new();
    hasher.update(data.as_bytes());
    hasher
        .finalize()
        .iter()
        .map(|b| format!("{:02x}", b))
        .collect()
}

pub fn extract_smt_theorem_source_sha256(theorem: &str, fallback_digest: &str) -> String {
    for line in theorem.lines() {
        let trimmed = line.trim();
        if let Some(rest) = trimmed.strip_prefix(";; source_sha256:") {
            let val = rest.trim();
            if !val.is_empty() {
                return val.to_string();
            }
        }
    }
    if !fallback_digest.trim().is_empty() {
        fallback_digest.trim().to_string()
    } else {
        compute_sha256_hex(theorem)
    }
}

pub fn format_grounded_smt_witness_report(
    report: &shadow_rust_controller::prover_smt::ProverVerificationReport,
    theorem: &str,
    target_protocol: &str,
    target_module: &str,
    target_function: &str,
    package_digest: &str,
) -> String {
    let bytecode_grounded =
        theorem.contains("[BYTECODE_GROUNDED_SMT2]") && !is_ungrounded_free_var_smt(theorem);
    let formula_sha256 = compute_sha256_hex(theorem);
    let source_sha256 = extract_smt_theorem_source_sha256(theorem, package_digest);
    serde_json::json!({
        "module_id": report.module_id,
        "target_protocol": target_protocol,
        "target_module": target_module,
        "target_function": target_function,
        "bound_target": format!("{}::{}::{}", target_protocol, target_module, target_function),
        "spec_name": report.spec_name,
        "prover_backend": report.prover_backend,
        "verification_passed": report.verification_passed,
        "counterexample_trace": report.counterexample_trace,
        "z3_resource_units": report.z3_resource_units,
        "duration_ms": report.duration_ms,
        "timestamp": report.timestamp,
        "bytecode_grounded": bytecode_grounded,
        "provenance": if bytecode_grounded { "BYTECODE_GROUNDED_SMT2" } else { "MODEL_TEMPLATE_UNGROUNDED" },
        "formula_sha256": formula_sha256,
        "source_sha256": source_sha256,
        "package_digest": package_digest,
    })
    .to_string()
}

/// Recognizes real Movy oracle violations (`ProceedsOracle` only when `!has_testing_mint`,
/// `OverflowOracle`, `PrecisionLossOracle`, `TypedBugOracle`, `VIOLATION`, `ASSERT_FAIL`).
pub fn movy_output_has_real_oracle_witness(output: &str) -> bool {
    let lc = output.to_ascii_lowercase();
    let has_testing_mint = lc.contains("has_testing_mint=true")
        || lc.contains("has_testing_mint: true")
        || lc.contains("\"has_testing_mint\":true")
        || lc.contains("\"has_testing_mint\": true")
        || lc.contains("mint_for_testing")
        || lc.contains("testing_mint=true")
        || lc.contains("testing_mint: true");
    let proceeds_hit = output.contains("ProceedsOracle") && !has_testing_mint;
    output.contains("VIOLATION")
        || output.contains("ASSERT_FAIL")
        || output.contains("panicked at")
        || output.contains("TypedBugOracle")
        || output.contains("[MovyFuzzerCrashFile]")
        || output.contains("OverflowOracle")
        || output.contains("PrecisionLossOracle")
        || proceeds_hit
}

pub use shadow_rust_controller::result_schema::{
    classify_gate_disposition, is_corroboration_pending_reason, CandidateGateDisposition,
};

/// Pure evidence gate: a crash/SAT hit stays E1 until independent, target-bound
/// witnesses and a measured patched control exist. No inferred profits/sign-offs.
pub fn aggregate_framework_validation(
    observed_crash: bool,
    e: &FrameworkValidationEvidence,
) -> FrameworkValidationResult {
    const DISPATCH: &[&str] = &[
        "Revela",
        "Z3",
        "CVC5",
        "Sui-Prover",
        "Skry",
        "Knowdit",
        "MoveScanner",
        "PARALLAX-Replay",
    ];
    let admissible = observed_crash
        && !e.synthetic
        && !e.target_digest.trim().is_empty()
        && !shadow_rust_controller::bandit_policy::is_calibration_or_synthetic(
            &e.provenance,
            &e.target_digest,
        );
    let mut families = std::collections::HashSet::new();
    if admissible {
        for (tool, digest) in &e.witness_digests {
            if digest == &e.target_digest && !digest.is_empty() && !e.provenance.trim().is_empty() {
                let (_canon, family) = normalize_witness_tool_and_family(tool);
                if family != "unknown" {
                    families.insert(family);
                }
            }
        }
    }
    let patched_ok = e
        .patched_profit_usd
        .is_some_and(|v| v.is_finite() && v <= 0.0);
    let e2 = admissible && families.len() >= 2 && patched_ok && !e.provenance.trim().is_empty();
    let unpatched_ok = match e.unpatched_profit_usd {
        Some(v) if v.is_finite() && v > 100.0 => true,
        Some(v) if v.is_finite() && v <= 0.0 => true,
        None => true,
        _ => false,
    };
    let e3 = e2
        && e.parallax_mainnet_fork_reproduced
        && unpatched_ok
        && e.verifier_signed_off
        && e.checkpoint.is_some_and(|cp| cp > 0)
        && !e.provenance.trim().is_empty();
    let (tier, score, reward) = if e3 {
        ("E3", 0.95, 1.0)
    } else if e2 {
        (
            "E2",
            0.70 + (families.len().min(4) as f64 - 2.0) * 0.05,
            0.75,
        )
    } else {
        (
            "E1",
            if admissible {
                0.20 + (families.len().min(3) as f64) * 0.05
            } else {
                0.0
            },
            0.0,
        )
    };
    FrameworkValidationResult {
        tier,
        real_validation_score: score,
        reward,
        independent_witnesses: families.len(),
        parallel_verifier_dispatch: if admissible && !e3 {
            DISPATCH.to_vec()
        } else {
            vec![]
        },
    }
}

/// Input parameters for validating whether an E2 technical witness or E3 monetary finding
/// satisfies SQL-ready IPC validation queue constraints (strictly fail-closed on mocks/errors/ungrounded).
#[derive(Debug, Clone, PartialEq)]
pub struct SqlE2ReadinessInput {
    pub has_disjoint_second: bool,
    pub is_technical_witness: bool,
    pub unpatched_profit_usd: Option<f64>,
    pub measured_patched_profit: Option<f64>,
    pub patched_control_status: String,
    pub p_bounty_score: f64,
    pub non_vacuous: bool,
    pub patched_control_executed: bool,
    pub patched_reproduced_fp: bool,
    pub is_mock_or_synthetic: bool,
    pub is_timeout_or_error: bool,
    pub gate_d_tripped: bool,
}

impl Default for SqlE2ReadinessInput {
    fn default() -> Self {
        Self {
            has_disjoint_second: false,
            is_technical_witness: false,
            unpatched_profit_usd: None,
            measured_patched_profit: None,
            patched_control_status: "NOT_RUN".to_string(),
            p_bounty_score: 0.0,
            non_vacuous: false,
            patched_control_executed: false,
            patched_reproduced_fp: false,
            is_mock_or_synthetic: false,
            is_timeout_or_error: false,
            gate_d_tripped: false,
        }
    }
}

/// Evaluates whether a finding is ready for SQL E2/E3 insertion into `ipc_validation_queue`.
/// Strictly fail-closed: unverified, mock, timeout, or ungrounded runs return false.
/// Non-monetary technical witnesses (e.g. defect_abort / TECHNICAL_WITNESS_CONFIRMED with verified
/// patched control zero-loss pass) MUST NOT be downgraded when patched_profit is None.
pub fn is_sql_e2_ready(input: &SqlE2ReadinessInput) -> bool {
    // Fail-closed checks for mocks, timeouts, errors, and tripped circuit breakers
    if input.is_mock_or_synthetic
        || input.is_timeout_or_error
        || input.gate_d_tripped
        || input.patched_reproduced_fp
    {
        return false;
    }

    // Must have at least 2 disjoint witness families
    if !input.has_disjoint_second {
        return false;
    }

    // Must be confirmed non-vacuous and pass Bayes confidence threshold (>= 0.9346)
    if !input.non_vacuous || !input.p_bounty_score.is_finite() || input.p_bounty_score < 0.9346 {
        return false;
    }

    // If measured patched profit is finite and positive, it reproduced the exploit -> fail closed
    if input
        .measured_patched_profit
        .is_some_and(|p| p.is_finite() && p > 0.0)
    {
        return false;
    }

    // Explicit rejection or error statuses fail closed
    if input.patched_control_status == "REPRODUCED_FP"
        || input.patched_control_status == "ERROR"
        || input.patched_control_status == "TIMEOUT"
    {
        return false;
    }

    // Measured zero-loss pass (measured_patched_profit <= 0.0)
    let measured_zero_ok = input
        .measured_patched_profit
        .is_some_and(|p| p.is_finite() && p <= 0.0);

    // Explicit ZERO_LOSS_PASS status
    let status_zero_loss_pass = input.patched_control_status == "ZERO_LOSS_PASS";

    // Non-monetary technical witness (e.g., defect_abort, DoS, assert failure, freeze, auth bypass)
    // where delta_accum_usd / unpatched_profit is None or <= 0.0:
    // A verified non-monetary technical witness with executed/verified patched control
    // must NOT be downgraded just because patched_profit is None!
    let non_monetary_tech_verified = input.is_technical_witness
        && input.unpatched_profit_usd.map_or(true, |p| p <= 0.0)
        && (status_zero_loss_pass
            || (input.patched_control_executed && input.patched_control_status != "NOT_RUN"));

    // Standard monetary witness requires measured zero loss or status ZERO_LOSS_PASS
    let monetary_verified = input.unpatched_profit_usd.is_some_and(|p| p > 0.0)
        && (measured_zero_ok || status_zero_loss_pass);

    measured_zero_ok || status_zero_loss_pass || non_monetary_tech_verified || monetary_verified
}

/// Helper function to evaluate SQL E2 readiness with explicit arguments.
pub fn evaluate_sql_e2_readiness(
    has_disjoint_second: bool,
    is_technical_witness: bool,
    unpatched_profit_usd: Option<f64>,
    measured_patched_profit: Option<f64>,
    patched_control_status: &str,
    p_bounty_score: f64,
    non_vacuous: bool,
    patched_control_executed: bool,
    patched_reproduced_fp: bool,
    is_mock_or_synthetic: bool,
    is_timeout_or_error: bool,
    gate_d_tripped: bool,
) -> bool {
    let input = SqlE2ReadinessInput {
        has_disjoint_second,
        is_technical_witness,
        unpatched_profit_usd,
        measured_patched_profit,
        patched_control_status: patched_control_status.to_string(),
        p_bounty_score,
        non_vacuous,
        patched_control_executed,
        patched_reproduced_fp,
        is_mock_or_synthetic,
        is_timeout_or_error,
        gate_d_tripped,
    };
    is_sql_e2_ready(&input)
}

/// Computes effective patched profit for evidence aggregation and SQL queue writeback.
/// Non-monetary technical witnesses with verified patched control receive Some(0.0)
/// so that patched_ok evaluates to true, preventing false E1/UNPROVEN downgrades.
pub fn compute_effective_patched_profit_usd(
    measured_patched_profit: Option<f64>,
    is_technical_witness: bool,
    cycle_patched_control: &str,
    has_patched_ctrl_digest: bool,
    patched_reproduced_fp: bool,
) -> Option<f64> {
    if let Some(p) = measured_patched_profit {
        Some(p)
    } else if is_technical_witness
        && (cycle_patched_control == "ZERO_LOSS_PASS" || has_patched_ctrl_digest)
        && !patched_reproduced_fp
    {
        Some(0.0)
    } else {
        None
    }
}

#[derive(Debug, Clone)]
struct GateBcCrossCrateSummary {
    tgms_e2_qualified: bool,
    campaign_bounty_accepted: bool,
    concolic_candidate_id: String,
    sim_ptb_status: String,
}

fn evaluate_gate_bc_cross_crate_hooks(
    vf: &NormalizedResult,
    witness_families_mask: u32,
    patched_control_passed: bool,
    bayes_confidence: f64,
    checkpoint_seq: u64,
    vacuous_requires: bool,
    patched_gt_fp_count: usize,
) -> GateBcCrossCrateSummary {
    let tgms = shadow_evidence_store::TgmsTrustBoundaryDescriptor {
        finding_id: vf.job_id.clone(),
        witness_families_mask,
        patched_control_passed,
        bayes_confidence,
        checkpoint_seq,
    };
    let tgms_e2_qualified = tgms.is_e2_qualified();

    let concolic = shadow_validators::continuous_falsification_loop::ContinuousFalsificationLoop::evaluate_from_telemetry(
        &shadow_validators::continuous_falsification_loop::TelemetryEvaluationInput {
            package: vf.target_protocol.clone(),
            module: vf.target_module.clone(),
            function: vf.target_version.clone(),
            delta_coin_trigger: vf.delta_accum_usd,
            paths_explored: 1,
            entry_abort_rate: 0.0,
            hot_potato_paired: true,
            opcode_or_abort: vf.property_id.clone(),
            inverting_branch_condition: None,
        },
    );

    let (prim_fam, sec_fam) = (
        normalize_witness_tool_and_family(&vf.evaluated_tool).1,
        normalize_witness_tool_and_family(&vf.secondary_tool).1,
    );
    let audit_job = shadow_campaign_controller::engine::AuditJobDefinition {
        job_id: vf.job_id.clone(),
        target_protocol: vf.target_protocol.clone(),
        target_module: vf.target_module.clone(),
        target_function: vf.target_version.clone(),
        package_digest: vf.package_digest.clone(),
        target_version: if vf.target_version.is_empty() {
            "v24.0".to_string()
        } else {
            vf.target_version.clone()
        },
        mission_triplet: (
            vf.target_protocol.clone(),
            vf.target_module.clone(),
            vf.property_id.clone(),
        ),
        property_id: vf.property_id.clone(),
        property_intent: vf.property_id.clone(),
        observation_predicate: vf.coverage_scope.clone(),
        concolic_crash_opcode: concolic.opcode_or_abort.clone(),
        inverting_branch_condition: concolic
            .inverting_branch_condition
            .clone()
            .unwrap_or_else(|| "none".to_string()),
        expected_delta_accum_mist: (vf.delta_accum_usd.max(0.0) * 1_000_000_000.0) as u64,
        gas_cost_mist: 50_000_000,
        protocol_fee_mist: 0,
        primary_tool_name: vf.evaluated_tool.clone(),
        secondary_tool_name: vf.secondary_tool.clone(),
        primary_solver_family: prim_fam.to_string(),
        secondary_solver_family: sec_fam.to_string(),
        evidence_refs: vf.evidence_refs.clone(),
        fork_reproducibility_score: if patched_control_passed { 0.98 } else { 0.0 },
        patched_gt_fp_count,
        vacuous_requires,
    };
    let campaign_outcome =
        shadow_campaign_controller::engine::ContinuousFalsificationEngine::process_audit_job(
            &audit_job, None,
        );

    let sim_ptb_status = {
        let mut status_out = "Offline".to_string();
        for endpoint in [
            shadow_adapter_sui_simulation::GrpcEndpointKind::Checkpoint339738000Port9002,
            shadow_adapter_sui_simulation::GrpcEndpointKind::Custom(
                "http://127.0.0.1:9006".to_string(),
            ),
        ] {
            let client = shadow_adapter_sui_simulation::SuiSimulationClient::new(endpoint);
            let ptb_owned = vf
                .counterexample_witness
                .as_ref()
                .map(|v| v.to_string())
                .unwrap_or_else(|| "shadow_ptb_probe".to_string());
            let ptb_bytes = ptb_owned.as_bytes();
            match client.simulate_ptb(ptb_bytes) {
                Ok(rep) => {
                    status_out = format!("Simulated(cp={})", rep.checkpoint_seq);
                    break;
                }
                Err(shadow_adapter_sui_simulation::SimulationStatus::WithheldUnverified(msg)) => {
                    status_out = format!("ReachableWithheld({})", msg);
                    break;
                }
                Err(shadow_adapter_sui_simulation::SimulationStatus::Offline(_)) => continue,
                Err(shadow_adapter_sui_simulation::SimulationStatus::Executed) => {
                    status_out = "Executed".to_string();
                    break;
                }
            }
        }
        status_out
    };

    GateBcCrossCrateSummary {
        tgms_e2_qualified,
        campaign_bounty_accepted: campaign_outcome.is_accepted_bounty,
        concolic_candidate_id: concolic.candidate_id,
        sim_ptb_status,
    }
}

fn evaluate_finding_with_validation_gate(
    vf: &NormalizedResult,
    gate_d_tripped: bool,
    validation_gate: &ValidationGate,
) -> Result<StrictGateVerdict, String> {
    let source_hint = format!(
        "{}/{}/{}",
        vf.coverage_scope, vf.target_protocol, vf.target_module
    );
    let target_verdict = validation_gate.evaluate_target(
        &source_hint,
        &vf.package_digest,
        &vf.property_id,
        &vf.assumptions,
    );
    match &target_verdict {
        TargetIsolationVerdict::RejectedBenignLint { reason } => {
            return Err(format!("REJECTED_LINT_FP: {}", reason));
        }
        TargetIsolationVerdict::RejectedUnverifiedTarget { reason } => {
            return Err(format!("REJECTED_GATE_A_UNVERIFIED_TARGET: {}", reason));
        }
        _ => {}
    }
    let gate_a_quarantine = if vf.is_calibration_benchmark()
        || matches!(
            target_verdict,
            TargetIsolationVerdict::CalibrationOnly { .. }
        )
        || vf
            .target_module
            .to_ascii_lowercase()
            .contains("isolated_markets")
        || vf
            .target_module
            .to_ascii_lowercase()
            .contains("defensive_audit")
        || vf.package_digest.eq_ignore_ascii_case(
            "0x89201948d9ef1d6d4916da05a0f500d6224b0492f0ec441ec53c3048779c84d6",
        ) {
        Some(shadow_rust_controller::result_schema::GateAQuarantineReason::MockOrTestModule)
    } else {
        None
    };
    let self_equity_usd = vf
        .counterexample_witness
        .as_ref()
        .and_then(|w| w.get("attacker_self_equity_usd").and_then(|v| v.as_f64()))
        .filter(|v| v.is_finite() && *v >= 0.0)
        .unwrap_or(0.0);
    Ok(StrictGateVerdict::evaluate(
        gate_a_quarantine,
        vf.p_bounty_score,
        gate_d_tripped,
        vf.delta_accum_usd,
        self_equity_usd,
    ))
}

pub const DEFAULT_DAEMON_PACKAGE: &str = "/srv/shadow/ref/move_targets/cetus_clmm";
pub const DAEMON_TOOL_POLICY_VERSION: &str = "v0.0.4-sovereign-v13";

/// BigQuery TVF rows are advisory scheduling hints, never evidence or new executable missions.
/// Only already-loaded protocol/module/function targets may enter the audit priority queue.
pub fn prioritized_4d_audit_targets(
    rows: &[serde_json::Value],
    missions: &[shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D],
) -> Vec<String> {
    let mut priorities = Vec::new();
    for row in rows.iter().take(64) {
        let field = |name: &str| {
            row.get(name)
                .and_then(|v| v.get("v").or(Some(v)))
                .and_then(|v| v.as_str())
        };
        let Some(chain) = field("cross_protocol_chain") else {
            continue;
        };
        let score = row
            .get("p_bounty_score")
            .and_then(|v| v.get("v").or(Some(v)))
            .and_then(|v| {
                v.as_str()
                    .and_then(|s| s.parse::<f64>().ok())
                    .or_else(|| v.as_f64())
            })
            .unwrap_or(0.0);
        if !score.is_finite() || score < 0.85 {
            continue;
        }
        for seed in missions {
            let target = format!(
                "{}::{}::{}",
                seed.target_protocol, seed.target_module, seed.target_function
            );
            if chain
                .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
                .any(|token| token.eq_ignore_ascii_case(&seed.target_protocol))
                && !priorities
                    .iter()
                    .any(|p: &String| p.eq_ignore_ascii_case(&target))
            {
                priorities.push(target);
            }
        }
    }
    priorities
}

/// Only explicit opt-in may consult the live model; offline/error paths keep the existing
/// grounded PropertySpec and produce no fabricated template or oracle observation.
pub fn stagnant_invariant_template_hint(
    packet: &shadow_rust_controller::search_planner::MinimalAiContextPacket,
    stagnant: bool,
    new_edges: u64,
    enabled: bool,
    timeout: std::time::Duration,
    bridge: &shadow_model_router::OpenClawSolBridge,
) -> Option<serde_json::Value> {
    if (!stagnant && new_edges != 0)
        || !enabled
        || !packet.is_within_token_budget()
        || timeout.is_zero()
    {
        return None;
    }
    let prompt = serde_json::to_string(&packet.to_canonical_context_packet()).ok()?;
    if !shadow_model_router::OpenClawSolBridge::verify_puma_context_hygiene(&prompt, 1500) {
        return None;
    }
    let req = shadow_model_router::SolConsultationRequest {
        role: "shadow-framework-engineer".into(),
        profile: "shadow-foundry/model-router".into(),
        prompt: format!("Defensive auditing only. Return JSON with invariant_template and oracle_parameters; no payloads or evidence claims. Context: {prompt}"),
        max_tokens_approx: Some(1500),
        thread_id: None,
    };
    if !shadow_model_router::OpenClawSolBridge::verify_puma_context_hygiene(&req.prompt, 1500) {
        return None;
    }
    // The bridge performs blocking MCP I/O without its own deadline. Isolate the worker and
    // return on timeout; never block the async daemon or treat an unfinished call as evidence.
    let (tx, rx) = std::sync::mpsc::sync_channel(1);
    // One outstanding consultation at most: the existing MCP implementation has no transport
    // cancellation. Do not spawn an unbounded number of blocking workers after timeouts.
    static SOL_BUSY: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    if SOL_BUSY
        .compare_exchange(
            false,
            true,
            std::sync::atomic::Ordering::AcqRel,
            std::sync::atomic::Ordering::Relaxed,
        )
        .is_err()
    {
        return None;
    }
    let bridge = bridge.clone();
    std::thread::spawn(move || {
        let result = std::panic::catch_unwind(|| bridge.consult_via_openclaw_mcp(&req));
        SOL_BUSY.store(false, std::sync::atomic::Ordering::Release);
        let _ = tx.send(result);
    });
    let response = match rx.recv_timeout(timeout) {
        Ok(Ok(Ok(response))) => response,
        _ => return None,
    };
    if response.gateway_port_used.is_none() || response.profile != "shadow-foundry/model-router" {
        return None;
    }
    let parsed: serde_json::Value = serde_json::from_str(response.reply.trim()).ok()?;
    let obj = parsed.as_object()?;
    if obj.len() != 2 {
        return None;
    }
    let template = obj.get("invariant_template")?.as_str()?.trim();
    let oracle = obj.get("oracle_parameters")?.as_object()?;
    if template.is_empty()
        || template.len() > 512
        || oracle.len() > 12
        || template.to_ascii_lowercase().contains("payload")
        || oracle
            .values()
            .any(|v| !v.is_string() && !v.is_number() && !v.is_boolean())
    {
        return None;
    }
    Some(parsed)
}

pub use shadow_rust_controller::generated_invariants::is_ungrounded_free_var_smt;

/// Evaluates whether the CLI `--package` override matches or should replace dynamic mission resolution (`V03`).
/// Non-isolated `--missions-file` runs only override when a non-default `--package` matches `seed_protocol`,
/// guaranteeing execution package == feedback identity unless an explicitly isolated single test fixture is running.
pub fn should_override_context_with_cli_package_for_seed(
    package_arg: &str,
    storage_isolated: bool,
    explicit_missions_file: bool,
    explicit_pkg_has_manifest: bool,
    executed_pkg_name_or_dir: &str,
    seed_protocol: &str,
) -> bool {
    if !explicit_pkg_has_manifest {
        return false;
    }
    if storage_isolated {
        return !explicit_missions_file || package_arg.trim() != DEFAULT_DAEMON_PACKAGE;
    }
    if explicit_missions_file && package_arg.trim() != DEFAULT_DAEMON_PACKAGE {
        let pkg_lc = executed_pkg_name_or_dir.trim().to_lowercase();
        let proto_lc = seed_protocol.trim().to_lowercase();
        let proto_head = proto_lc.split('_').next().unwrap_or(&proto_lc);
        return !pkg_lc.is_empty()
            && !proto_head.is_empty()
            && (pkg_lc.contains(proto_head) || proto_lc.contains(&pkg_lc));
    }
    false
}

pub fn should_override_context_with_cli_package(
    package_arg: &str,
    storage_isolated: bool,
    explicit_missions_file: bool,
    explicit_pkg_has_manifest: bool,
) -> bool {
    should_override_context_with_cli_package_for_seed(
        package_arg,
        storage_isolated,
        explicit_missions_file,
        explicit_pkg_has_manifest,
        "",
        "",
    )
}

fn package_dir_has_mv_bytecode(dir: &std::path::Path, depth: usize) -> bool {
    if depth > 4 || !dir.is_dir() {
        return false;
    }
    let Ok(entries) = std::fs::read_dir(dir) else {
        return false;
    };
    for entry in entries.flatten() {
        let p = entry.path();
        if p.is_file() && p.extension().and_then(|e| e.to_str()) == Some("mv") {
            return true;
        }
        if p.is_dir() && package_dir_has_mv_bytecode(&p, depth + 1) {
            return true;
        }
    }
    false
}

/// Precomputes the canonical set of SMT-grounded, non-admin DeFi/Oracle mission keys
/// (`protocol::module::function`) across `dynamic_missions` so `MissionSelection`
/// strictly prioritizes grounded targets ahead of ungrounded/admin/0-.mv stubs (`PKG-68`).
pub fn build_grounded_mission_keys(
    dynamic_missions: &[shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D],
    package_arg: &str,
    storage_isolated: bool,
    explicit_missions_file: bool,
) -> std::collections::HashSet<String> {
    let explicit_pkg = std::path::Path::new(package_arg);
    let explicit_pkg_has_manifest = explicit_pkg.join("Move.toml").is_file();
    let explicit_pkg_label = VmExecutionBridge::read_move_toml_package_name(explicit_pkg)
        .or_else(|| {
            explicit_pkg
                .file_name()
                .and_then(|n| n.to_str())
                .map(|s| s.to_string())
        })
        .unwrap_or_default();

    let mut pkg_cache: std::collections::HashMap<String, std::path::PathBuf> =
        std::collections::HashMap::new();
    let mut mv_cache: std::collections::HashMap<std::path::PathBuf, bool> =
        std::collections::HashMap::new();
    let mut fn_cache: std::collections::HashMap<(std::path::PathBuf, String, String), bool> =
        std::collections::HashMap::new();
    let mut grounded = std::collections::HashSet::new();

    for seed in dynamic_missions {
        if shadow_rust_controller::mission_filter::is_admin_or_setup_non_defi_target(
            &seed.target_protocol,
            &seed.target_module,
            &seed.target_function,
        ) {
            continue;
        }
        let pkg_path = pkg_cache
            .entry(seed.target_protocol.clone())
            .or_insert_with(|| {
                let mut ctx = VmExecutionBridge::resolve_target_package_and_snapshot(
                    &seed.target_protocol,
                    explicit_pkg,
                );
                if should_override_context_with_cli_package_for_seed(
                    package_arg,
                    storage_isolated,
                    explicit_missions_file,
                    explicit_pkg_has_manifest,
                    &explicit_pkg_label,
                    &seed.target_protocol,
                ) {
                    ctx.package_path = explicit_pkg.to_path_buf();
                }
                ctx.package_path
            })
            .clone();

        let is_hydrated_move_target = pkg_path.to_string_lossy().contains("move_targets");
        if is_hydrated_move_target {
            let has_mv = *mv_cache.entry(pkg_path.clone()).or_insert_with(|| {
                package_dir_has_mv_bytecode(&pkg_path, 0)
                    || !VmExecutionBridge::discover_mainnet_protocol_bytecodes(&pkg_path).is_empty()
            });
            if !has_mv {
                continue;
            }
        }

        let cache_key = (
            pkg_path.clone(),
            seed.target_module.trim().to_ascii_lowercase(),
            seed.target_function.trim().to_ascii_lowercase(),
        );
        let is_grounded = *fn_cache.entry(cache_key).or_insert_with(|| {
            if shadow_rust_controller::invariant_synthesizer::synthesize_grounded_smt2_from_source(
                &pkg_path,
                &seed.target_module,
                &seed.target_function,
                &[],
                &[],
            )
            .is_grounded()
            {
                return true;
            }
            if let Some(canon) =
                shadow_rust_controller::mission_filter::resolve_canonical_17_protocol_grounding(
                    &seed.target_protocol,
                    std::path::Path::new("/dev/shm/shadow_ipc"),
                    std::path::Path::new("data"),
                )
            {
                return shadow_rust_controller::invariant_synthesizer::synthesize_grounded_smt2_from_source(
                    &pkg_path,
                    &canon.module_name,
                    &canon.function_name,
                    &[],
                    &[],
                )
                .is_grounded();
            }
            false
        });
        if is_grounded {
            grounded.insert(
                shadow_rust_controller::mission_filter::build_grounded_mission_key(
                    &seed.target_protocol,
                    &seed.target_module,
                    &seed.target_function,
                ),
            );
        }
    }
    grounded
}

/// Parses newly discovered tainted/diffed `module::function` items from `Skry`, `tree-sitter` AST,
/// `MoveScanner`, `Knowdit`, `Revela` V1->V2 upgrade diff, `sui move build --lint`, and `movy`
/// crash outputs for `t -> t+1` queue & `movy_control_<target>.json` feedback (`PKG-72`).
/// Filters out `*_for_testing`, `wit_table`, `balance::join`, `string_tools::*`, and admin stubs.
pub fn extract_discovered_module_functions_from_tool_output(
    raw_output: &str,
    target_protocol: &str,
    default_module: &str,
) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = Vec::new();
    let mut seen: std::collections::HashSet<(String, String)> = std::collections::HashSet::new();

    let mut push_pair = |m_raw: &str, f_raw: &str| -> bool {
        if out.len() >= 16 {
            return false;
        }
        let m = m_raw
            .trim()
            .trim_matches(|c: char| !c.is_ascii_alphanumeric() && c != '_')
            .to_string();
        let f = f_raw
            .trim()
            .trim_matches(|c: char| !c.is_ascii_alphanumeric() && c != '_')
            .to_string();
        if m.len() < 2 || f.len() < 2 {
            return true;
        }
        if shadow_rust_controller::parallax_fork::CapabilityGuard::is_struct_or_type_identifier(&f)
            || !shadow_rust_controller::parallax_fork::CapabilityGuard::is_valid_callable_function_name(&f)
        {
            return true;
        }
        let ml = m.to_ascii_lowercase();
        let fl = f.to_ascii_lowercase();
        if fl.contains("_for_testing")
            || fl.contains("mint_for_testing")
            || ml == "wit_table"
            || ml == "string_tools"
            || (ml == "balance" && fl == "join")
            || fl.ends_with("_to_string")
            || fl.ends_with("_to_hexstring")
            || fl == "get_type_string"
            || fl == "get_position_key"
            || shadow_rust_controller::mission_filter::is_admin_or_setup_non_defi_target(
                target_protocol,
                &m,
                &f,
            )
        {
            return true;
        }
        let key = (ml, fl);
        if seen.insert(key) {
            out.push((m, f));
        }
        out.len() < 16
    };

    'line_loop: for line in raw_output.lines().take(512) {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        // Match `pkg::module::function` or `module::function` tokens
        for tok in trimmed.split(|c: char| {
            c.is_whitespace()
                || matches!(
                    c,
                    '(' | ')' | '[' | ']' | '{' | '}' | ',' | '"' | '\'' | ';' | '<' | '>'
                )
        }) {
            if let Some((lhs, rhs)) = tok.rsplit_once("::") {
                let mod_leaf = lhs.rsplit("::").next().unwrap_or(lhs);
                if !mod_leaf.starts_with("0x")
                    && mod_leaf
                        .chars()
                        .all(|c| c.is_ascii_alphanumeric() || c == '_')
                    && rhs.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
                    && !push_pair(mod_leaf, rhs)
                {
                    break 'line_loop;
                }
            }
        }
        // Match Move function declarations from Revela/tree-sitter (`public fun <name>(`)
        if let Some(idx) = trimmed.find("fun ") {
            let after = &trimmed[idx + 4..];
            let fname: String = after
                .chars()
                .take_while(|c| c.is_ascii_alphanumeric() || *c == '_')
                .collect();
            if !fname.is_empty()
                && !default_module.trim().is_empty()
                && !push_pair(default_module, &fname)
            {
                break 'line_loop;
            }
        }
    }
    out
}

/// Appends one sanitized, bounded (`<= 5 MiB` rotating) diagnostic JSONL record to
/// `<ipc_dir>/live_debug_trace.jsonl` when `SHADOW_LIVE_DEBUG=1` is active (`PKG-91`).
/// Strictly strips control chars and caps `stderr_tail` to 320 bytes; never logs keys or raw BCS.
fn append_live_debug_trace_if_enabled(ipc_dir: &std::path::Path, record: &serde_json::Value) {
    let enabled = std::env::var("SHADOW_LIVE_DEBUG")
        .map(|v| {
            matches!(
                v.trim().to_ascii_lowercase().as_str(),
                "1" | "true" | "yes" | "on"
            )
        })
        .unwrap_or(false);
    if !enabled {
        return;
    }
    let trace_path = ipc_dir.join("live_debug_trace.jsonl");
    const MAX_LIVE_DEBUG_BYTES: u64 = 5 * 1024 * 1024;
    if let Ok(meta) = std::fs::metadata(&trace_path) {
        if meta.len() >= MAX_LIVE_DEBUG_BYTES {
            let prev_path = ipc_dir.join("live_debug_trace.jsonl.prev");
            let _ = std::fs::rename(&trace_path, &prev_path);
        }
    }
    if let Ok(line) = serde_json::to_string(record) {
        if let Ok(mut f) = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(&trace_path)
        {
            use std::io::Write;
            let _ = writeln!(f, "{}", line);
        }
    }
}

fn sanitize_debug_stderr_tail(raw: &str) -> String {
    let cleaned: String = raw
        .chars()
        .map(|c| if c.is_control() { ' ' } else { c })
        .collect();
    let collapsed = cleaned.split_whitespace().collect::<Vec<_>>().join(" ");
    if collapsed.len() > 320 {
        let mut start = collapsed.len() - 320;
        while !collapsed.is_char_boundary(start) {
            start += 1;
        }
        format!("...{}", &collapsed[start..])
    } else {
        collapsed
    }
}

#[cfg(test)]
mod sanitize_debug_stderr_tail_tests {
    use super::sanitize_debug_stderr_tail;

    #[test]
    fn preserves_ascii_and_exact_320_byte_input() {
        let exact = "a".repeat(320);
        let exact_multibyte = "é".repeat(160);
        assert_eq!(sanitize_debug_stderr_tail("plain stderr"), "plain stderr");
        assert_eq!(sanitize_debug_stderr_tail(&exact), exact);
        assert_eq!(
            sanitize_debug_stderr_tail(&exact_multibyte),
            exact_multibyte
        );
    }

    #[test]
    fn handles_empty_and_multibyte_suffix_without_panicking() {
        assert_eq!(sanitize_debug_stderr_tail(""), "");
        let input = format!("{}{}{}", "x".repeat(319), "é", "x".repeat(319));
        let output = sanitize_debug_stderr_tail(&input);
        assert_eq!(output, format!("...{}", "x".repeat(319)));
        assert!(std::str::from_utf8(output.as_bytes()).is_ok());
    }
}

/// Appends a fail-closed UCB combination feedback record (`PKG-92` B8) to
/// `<ipc_dir>/combination_feedback_delta.jsonl` strictly for grounded non-timeout outcomes
/// (`NewRelevantCoverage`, `RefutedByProofOrTrace`, `ConfirmedWitness`, `RetroactiveFpRejection`).
/// NEVER records positive feedback for crashes, timeouts, ungrounded runs, or `CALIBRATION_ONLY` fixtures.
use std::fs::OpenOptions;
use std::io::Write;

fn append_ucb_combination_feedback(
    ipc_dir: &std::path::Path,
    outcome_class: shadow_rust_controller::bandit_policy::BanditOutcomeClass,
    run_id: &str,
    protocol: &str,
    module_fn: &str,
    defect_triple_id: &str,
    strategy_arm: &str,
    verified_delta: f64,
    is_calibration: bool,
) {
    use shadow_rust_controller::bandit_policy::BanditOutcomeClass;
    if is_calibration {
        return;
    }
    let (reward_class, is_support, weight) = match outcome_class {
        BanditOutcomeClass::NewRelevantCoverage => ("CLASS2_COVERAGE", true, 0.25f64),
        BanditOutcomeClass::RefutedByProofOrTrace => ("CLASS3_REFUTED", false, 0.30f64),
        BanditOutcomeClass::ConfirmedWitness => ("CLASS4_CONFIRMED", true, 0.90f64),
        BanditOutcomeClass::RetroactiveFpRejection => ("CLASS6_FALSIFIED_FP", false, 0.35f64),
        BanditOutcomeClass::CrashPanic
        | BanditOutcomeClass::TechnicalErrorOrTimeout
        | BanditOutcomeClass::StagnantRepeat => return,
    };

    // ZERO-JSON & FAST IPC: Append to raw CSV in /dev/shm (or local ipc_dir).
    // Python (DuckDB/Polars) will read this memory-mapped file natively as Arrow.
    let csv_path = ipc_dir.join("ipc_ucb_combination_feedback.csv");
    let v_delta = if verified_delta.is_finite() {
        verified_delta
    } else {
        0.0
    };

    let needs_header = !csv_path.exists();
    if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(&csv_path) {
        if needs_header {
            let _ = writeln!(file, "ts_utc,run_id,protocol,module_fn,defect_triple_id,strategy_arm,reward_class,is_support,weight,verified_delta,calibration_only");
        }
        let _ = writeln!(
            file,
            "{},{},{},{},{},{},{},{},{},{},0",
            chrono::Utc::now().to_rfc3339(),
            run_id,
            protocol,
            module_fn,
            defect_triple_id,
            strategy_arm,
            reward_class,
            is_support as i32,
            weight,
            v_delta
        );
    }
}

#[cfg(test)]
mod ucb_combination_feedback_crash_panic_tests {
    use super::append_ucb_combination_feedback;
    use shadow_rust_controller::bandit_policy::BanditOutcomeClass;

    #[test]
    fn crash_panic_produces_no_combination_feedback() {
        let ipc_dir = std::env::temp_dir().join(format!(
            "shadow_pkg145_crash_panic_feedback_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&ipc_dir);
        std::fs::create_dir_all(&ipc_dir).unwrap();

        append_ucb_combination_feedback(
            &ipc_dir,
            BanditOutcomeClass::CrashPanic,
            "pkg145-crash",
            "Cetus",
            "pool::swap",
            "DT_PKG145",
            "Movy_Concolic",
            1.0,
            false,
        );

        assert!(!ipc_dir.join("ipc_ucb_combination_feedback.csv").exists());
        std::fs::remove_dir_all(ipc_dir).unwrap();
    }
}

/// Derives deterministic `(verdict, next_decision)` strings for `ClosedLoopCycleReceipt` (`PKG-68`).
pub fn derive_closed_loop_verdict_and_next_decision(
    has_e3: bool,
    has_e2: bool,
    has_rejected_fp: bool,
    bandit_class: shadow_rust_controller::bandit_policy::BanditOutcomeClass,
    guardrail_engaged: bool,
    execution_status: &str,
) -> (&'static str, &'static str) {
    if has_e3 {
        ("VERIFIED_E3", "PROMOTE_E3_AND_FEED_ADJOINT")
    } else if has_e2 {
        ("VERIFIED_E2", "PRESERVE_E2_AND_SKIP_FP_PENALTY")
    } else if has_rejected_fp
        || bandit_class
            == shadow_rust_controller::bandit_policy::BanditOutcomeClass::RetroactiveFpRejection
    {
        ("FALSIFIED_FP", "PENALIZE_COGNEE_AND_BLACKLIST_SLUG")
    } else if bandit_class
        == shadow_rust_controller::bandit_policy::BanditOutcomeClass::RefutedByProofOrTrace
    {
        ("REFUTED_PROOF", "BLACKLIST_SOPHIA_6TUPLE")
    } else if guardrail_engaged {
        ("GUARDRAIL_BLOCKED", "HOLD_GUARDRAIL_UNGROUNDED")
    } else if execution_status == "ToolUnavailable" {
        ("TOOL_UNAVAILABLE", "COOLDOWN_OR_MASK_ARM")
    } else {
        ("UNPROVEN", "ADVANCE_GROUNDED_MISSION")
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ClosedLoopReceiptTargetBinding {
    pub run_id: String,
    pub package_digest: String,
    pub snapshot_sha256: String,
    pub checkpoint_seq: u64,
}

/// Serializes the existing closed-loop receipt and adds the execution target's
/// own package digest as a separate field. The generation snapshot remains
/// untouched; no live-control value is read or copied into the observation identity.
pub fn closed_loop_receipt_json_with_target_package_digest(
    receipt: &shadow_rust_controller::storage_router::ClosedLoopCycleReceipt,
    target_package_digest: &str,
) -> Result<serde_json::Value, String> {
    let package_digest = target_package_digest.trim();
    if package_digest.is_empty() {
        return Err("closed-loop target package_digest must be non-empty".to_string());
    }
    if !receipt.verify_payload_sha256() {
        return Err(format!(
            "closed-loop receipt payload hash mismatch for {}",
            receipt.run_id
        ));
    }
    let mut value = serde_json::to_value(receipt)
        .map_err(|error| format!("serialize closed-loop receipt: {}", error))?;
    let object = value
        .as_object_mut()
        .ok_or_else(|| "closed-loop receipt did not serialize as an object".to_string())?;
    object.insert(
        "package_digest".to_string(),
        serde_json::Value::String(package_digest.to_string()),
    );
    Ok(value)
}

/// PKG163-R2-REVIEW-FIX (#10): binds package_digest on the exact run receipt
/// through the StorageRouter's single serialized SQLite writer
/// (\`ipc_bus_exec_immediate\`/\`ipc_bus_query\`, the persistent WAL worker with a
/// bounded RPC budget) instead of opening a second per-call rusqlite
/// connection with its own IMMEDIATE transaction. The digest comes only from
/// the execution target, never from ipc_movy_control; snapshot_sha256 and
/// checkpoint_seq must read back value-identical.
pub fn bind_closed_loop_receipt_target_package_digest(
    router: &shadow_rust_controller::storage_router::StorageRouter,
    receipt: &shadow_rust_controller::storage_router::ClosedLoopCycleReceipt,
    target_package_digest: &str,
) -> Result<ClosedLoopReceiptTargetBinding, String> {
    let package_digest = target_package_digest.trim();
    if package_digest.is_empty() || receipt.run_id.trim().is_empty() {
        return Err("closed-loop run_id and target package_digest must be non-empty".to_string());
    }
    if !receipt.verify_payload_sha256() {
        return Err(format!(
            "closed-loop receipt payload hash mismatch for {}",
            receipt.run_id
        ));
    }
    let existing_columns = router.ipc_bus_query(
        "PRAGMA table_info(ipc_closed_loop_receipts)",
        serde_json::json!([]),
    )?;
    let has_package_digest = existing_columns.iter().any(|row| {
        row.get("name")
            .and_then(|value| value.as_str())
            .map(|name| name == "package_digest")
            .unwrap_or(false)
    });
    if !has_package_digest {
        router.ipc_bus_exec_immediate(
            "ALTER TABLE ipc_closed_loop_receipts \
             ADD COLUMN package_digest TEXT NOT NULL DEFAULT ''",
            serde_json::json!([]),
        )?;
    }
    let updated = router.ipc_bus_exec_immediate(
        "UPDATE ipc_closed_loop_receipts SET package_digest = ? WHERE run_id = ?",
        serde_json::json!([package_digest, receipt.run_id]),
    )?;
    if updated != 1 {
        return Err(format!(
            "closed-loop target binding expected one row for {}, got {}",
            receipt.run_id, updated
        ));
    }
    let rows = router.ipc_bus_query(
        "SELECT package_digest, snapshot_sha256, checkpoint_seq \
         FROM ipc_closed_loop_receipts WHERE run_id = ? LIMIT 1",
        serde_json::json!([receipt.run_id]),
    )?;
    let row = rows.first().ok_or_else(|| {
        format!(
            "closed-loop target binding readback found no row for {}",
            receipt.run_id
        )
    })?;
    let binding = ClosedLoopReceiptTargetBinding {
        run_id: receipt.run_id.clone(),
        package_digest: row
            .get("package_digest")
            .and_then(|value| value.as_str())
            .unwrap_or("")
            .to_string(),
        snapshot_sha256: row
            .get("snapshot_sha256")
            .and_then(|value| value.as_str())
            .unwrap_or("")
            .to_string(),
        checkpoint_seq: row
            .get("checkpoint_seq")
            .and_then(|value| value.as_u64())
            .unwrap_or(0),
    };
    if binding.package_digest != package_digest
        || binding.snapshot_sha256 != receipt.snapshot_sha256
        || binding.checkpoint_seq != receipt.checkpoint_seq
    {
        return Err(format!(
            "closed-loop target binding readback mismatch for {}",
            receipt.run_id
        ));
    }
    Ok(binding)
}

/// Returns true only when MoveScanner stdout/stderr reports an explicit template hit or finding rather than baseline eligibility.
pub fn movescanner_has_pattern_finding(raw_output: &str) -> bool {
    const PATTERN_TOKENS: &[&str] = &[
        "VULNERABILITY",
        "FINDING",
        "\"finding_id\"",
        "VIOLATION",
        "CAP-",
        "ORC-",
        "ORACLE-",
        "FL-",
        "ACC-",
        "UPG-",
        "REENT-",
        "HOTP-",
        "DIV-",
        "TYP-",
        "TIME-",
    ];
    PATTERN_TOKENS.iter().any(|tok| raw_output.contains(tok))
}

fn find_fresh_matching_movy_crash_summary(
    search_dirs: &[std::path::PathBuf],
    started_at: std::time::SystemTime,
    target_package_digest: &str,
    target_module: &str,
    target_function: &str,
) -> Option<String> {
    let tm = target_module.trim().to_lowercase();
    let tf = target_function.trim().to_lowercase();
    let td = target_package_digest
        .trim()
        .trim_start_matches("0x")
        .to_lowercase();
    let check_digest = td.len() >= 8 && td.chars().all(|c| c.is_ascii_hexdigit());

    for crashes_dir in search_dirs {
        let Ok(entries) = std::fs::read_dir(crashes_dir) else {
            continue;
        };
        let mut files: Vec<std::path::PathBuf> = entries
            .flatten()
            .map(|e| e.path())
            .filter(|p| {
                let fname = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
                !fname.starts_with('.')
                    && fname.ends_with(".json")
                    && p.metadata()
                        .and_then(|m| m.modified().map(|mt| (mt, m.len())))
                        .map(|(mt, len)| len >= 32 && mt >= started_at)
                        .unwrap_or(false)
            })
            .collect();
        files.sort();
        for path in files.into_iter().rev().take(32) {
            let Ok(bytes) = std::fs::read(&path) else {
                continue;
            };
            let Ok(doc) = serde_json::from_slice::<serde_json::Value>(&bytes) else {
                continue;
            };
            let disp_lc = doc
                .get("display")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_lowercase();
            if disp_lc.contains("isolated_markets")
                || disp_lc.contains("calibration_harness")
                || disp_lc.contains("shadow_canary")
            {
                continue;
            }
            let cmds = match doc.pointer("/sequence/commands").and_then(|v| v.as_array()) {
                Some(arr) => arr,
                None => continue,
            };
            let mut matched_pkg = String::new();
            let mut structured_hit = false;
            for cmd in cmds {
                let mc = cmd
                    .get("Call")
                    .or_else(|| cmd.get("MoveCall"))
                    .unwrap_or(cmd);
                let c_mod = mc
                    .get("module")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_lowercase();
                let c_fn = mc
                    .get("function")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_lowercase();
                let c_pkg_raw = mc.get("package").and_then(|v| v.as_str()).unwrap_or("");
                let c_pkg = c_pkg_raw.trim().trim_start_matches("0x").to_lowercase();
                if c_mod.contains("isolated_markets")
                    || c_mod.contains("shadow_canary")
                    || c_fn.contains("calibration")
                {
                    structured_hit = false;
                    break;
                }
                let mod_ok = !c_mod.is_empty()
                    && (tm.is_empty() || c_mod == tm || c_mod.ends_with(&format!("::{}", tm)));
                let fn_ok = !c_fn.is_empty() && (tf.is_empty() || c_fn == tf);
                let pkg_ok = !check_digest
                    || c_pkg.is_empty()
                    || c_pkg == td
                    || td.starts_with(&c_pkg)
                    || c_pkg.starts_with(&td);
                if mod_ok && fn_ok && pkg_ok {
                    structured_hit = true;
                    matched_pkg = c_pkg_raw.to_string();
                    break;
                }
            }
            if !structured_hit {
                continue;
            }
            let oracle = doc
                .pointer("/outcome/findings/0/oracle")
                .or_else(|| doc.pointer("/outcome/findings/0"))
                .and_then(|v| v.as_str())
                .unwrap_or("MovyOracle");
            let mut positive_mist: i128 = 0;
            let mut negative_mist: i128 = 0;
            if let Some(findings) = doc.pointer("/outcome/findings").and_then(|v| v.as_array()) {
                for f in findings {
                    if let Some(bcs) = f
                        .pointer("/extra/balance_changes")
                        .and_then(|v| v.as_array())
                    {
                        for bc in bcs {
                            let amt = bc
                                .get("amount")
                                .and_then(|v| {
                                    v.as_i64()
                                        .map(|n| n as i128)
                                        .or_else(|| v.as_str().and_then(|s| s.parse::<i128>().ok()))
                                })
                                .unwrap_or(0);
                            if amt > 0 {
                                positive_mist = positive_mist.saturating_add(amt);
                            } else if amt < 0 {
                                negative_mist = negative_mist.saturating_add(amt.saturating_abs());
                            }
                        }
                    }
                }
            }
            let net_positive_mist = positive_mist.saturating_sub(negative_mist);
            let mut hasher = sha2::Sha256::new();
            hasher.update(&bytes);
            let crash_sha256 = format!("{:x}", hasher.finalize());
            let delta_tag = if net_positive_mist > 0 {
                format!(" delta_mist={}", net_positive_mist)
            } else {
                String::new()
            };
            return Some(format!(
                "[MovyFuzzerCrashFile] path={} sha256={} oracle={} package={} module={} fn={}{}",
                path.display(),
                crash_sha256,
                oracle,
                matched_pkg,
                target_module,
                target_function,
                delta_tag
            ));
        }
    }
    None
}

/// Formal verification verdict strictly separated from OS process exit code and production witness eligibility (`F3`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum FormalVerdict {
    Verified,
    CounterexampleFound,
    Inconclusive,
    NoWitness,
    StructuralHintOnly,
    ToolError,
    NotApplicable,
}

impl FormalVerdict {
    pub fn as_str(&self) -> &'static str {
        match self {
            FormalVerdict::Verified => "Verified",
            FormalVerdict::CounterexampleFound => "CounterexampleFound",
            FormalVerdict::Inconclusive => "Inconclusive",
            FormalVerdict::NoWitness => "NoWitness",
            FormalVerdict::StructuralHintOnly => "StructuralHintOnly",
            FormalVerdict::ToolError => "ToolError",
            FormalVerdict::NotApplicable => "NotApplicable",
        }
    }
}

/// Measured artifact metrics extracted from tool output files (`eval.json`, trace reports, solver output)
/// without fixed coverage proxies (`0.85`/`0.30`) or line-count path estimates (`F3`).
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct MeasuredArtifactMetrics {
    pub coverage_estimate: f64,
    pub paths_explored: u64,
    pub instructions_executed: u64,
    pub coverage_hits: u64,
    pub code_fb_edges_hit: u64,
    pub code_fb_edges_total: u64,
    pub code_fb_valid: bool,
    pub validated_unique_edges: u64,
    pub abort_seeds: u64,
}

/// Canonical Execution Event emitted during daemon tool execution (`F3`: separates `process_exit_code`,
/// `formal_verdict`, `spec_provenance`, and `witness_present`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExecutionEvent {
    pub job_id: String,
    pub mission_id: String,
    pub arm: String,
    pub package_path: String,
    pub module_id: String,
    pub execution_status: String,
    pub exit_code: i32,
    #[serde(default)]
    pub process_exit_code: i32,
    #[serde(default)]
    pub formal_verdict: String,
    #[serde(default)]
    pub spec_provenance: String,
    #[serde(default)]
    pub instructions_executed: u64,
    /// Adapter-reported verified targets for the selected prover arm. Other arms
    /// and dry runs emit zero; non-vacuity stays separate and no count comes from a binary probe.
    #[serde(default)]
    pub verified_targets: u32,
    pub duration_ms: u64,
    pub witness_present: bool,
    pub counterexample: Option<String>,
    pub coverage_estimate: f64,
    pub reward: f64,
    pub is_exploration: bool,
    pub timestamp: String,
    pub raw_output_sha256: String,
}

/// Binds adapter-reported target counts only to the arm that actually ran the prover.
pub fn execution_event_verified_targets(
    arm: ToolArm,
    telemetry: Option<&shadow_adapter_sui_prover::SuiProverTelemetry>,
) -> u32 {
    if arm == ToolArm::SuiMoveProver {
        telemetry.map_or(0, |report| report.verified_targets)
    } else {
        0
    }
}

/// Reopens a previously unavailable prover arm only after an executable
/// `--version` probe succeeded. Failed probes preserve cooldown and lockout.
pub fn apply_sui_prover_probe_recovery(
    bandit: &mut shadow_rust_controller::scheduler::Ucb1Bandit,
    probe: &Result<
        shadow_rust_controller::framework_adapters::SuiProverReadiness,
        shadow_adapter_sui_prover::AdapterExecutionStatus,
    >,
) -> bool {
    let arm = ToolArm::SuiMoveProver;
    let needs_recovery = bandit.is_arm_unavailable(arm)
        || !bandit.adapter_health.is_eligible(arm, bandit.total_steps);
    if !needs_recovery || probe.is_err() {
        return false;
    }
    bandit.adapter_health.record_success(arm);
    bandit.mark_arm_available(arm);
    true
}

/// Uses structured prover telemetry for non-vacuity instead of rejecting
/// truthful output containing words such as `non-vacuous` or `0 vacuous`.
pub fn is_non_vacuous_verified_execution(
    arm: ToolArm,
    formal_verdict: FormalVerdict,
    spec_provenance: &str,
    raw_output: &str,
    prover_telemetry: Option<&shadow_adapter_sui_prover::SuiProverTelemetry>,
) -> bool {
    if formal_verdict != FormalVerdict::Verified
        || !matches!(
            spec_provenance,
            "TARGET_BOUND_COMPANION_SPEC" | "BYTECODE_GROUNDED_SMT2"
        )
    {
        return false;
    }
    if arm == ToolArm::SuiMoveProver {
        prover_telemetry.is_some_and(|report| report.is_non_vacuous_proof())
    } else {
        !raw_output.to_ascii_lowercase().contains("vacuous")
    }
}

/// Missing prover telemetry is unchecked and therefore fail-closed. For an
/// actual prover run, only the adapter's structured vacuity flag is decisive.
pub fn has_vacuous_requires_for_execution(
    arm: ToolArm,
    raw_output: &str,
    prover_telemetry: Option<&shadow_adapter_sui_prover::SuiProverTelemetry>,
) -> bool {
    if arm == ToolArm::SuiMoveProver {
        prover_telemetry.map_or(true, |report| report.vacuous_requires_check)
    } else {
        raw_output.to_ascii_lowercase().contains("vacuous")
    }
}

#[derive(clap::Args, Debug, Clone, Default)]
struct StorageIsolationArgs {
    #[arg(long, env = "SHADOW_DATA_DIR", global = true)]
    data_dir: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_SOPHIA_DB_PATH", global = true)]
    sophia_db: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_KUZU_DB_PATH", global = true)]
    kuzu_db: Option<std::path::PathBuf>,
    #[arg(long = "ladybug-db", env = "SHADOW_LADYBUG_DB_PATH", global = true)]
    ladybug_db: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_COGNEE_FEEDBACK_PATH", global = true)]
    cognee_feedback: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_DELTA_LOG_PATH", global = true)]
    delta_log: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_LATEST_BOUNTIES_PATH", global = true)]
    latest_bounties: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_IPC_DIR", global = true)]
    ipc_dir: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_TELEMETRY_DIR", global = true)]
    telemetry_dir: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_MISSIONS_FILE", global = true)]
    missions_file: Option<std::path::PathBuf>,
    #[arg(long, env = "SHADOW_ISOLATED", default_value_t = false, global = true)]
    isolated: bool,
    #[arg(long, env = "SHADOW_DISABLE_NEO4J", default_value_t = false, global = true, value_parser = clap::builder::BoolishValueParser::new())]
    disable_neo4j: bool,
    #[arg(long, env = "SHADOW_DISABLE_BQ_STREAM", default_value_t = false, global = true, value_parser = clap::builder::BoolishValueParser::new())]
    disable_bq: bool,
}

#[derive(Parser, Debug)]
#[command(
    name = "shadow-rust-controller",
    about = "Project SHADOW: Distributed Rust Controller for Sui Move Multi-Protocol Audit Swarm",
    version = "0.1.0"
)]
struct Cli {
    #[command(flatten)]
    storage: StorageIsolationArgs,
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand, Debug)]
enum Commands {
    /// Orchestrate PARALLAX sui-fork replay across NAVI Prime, Cetus, Suilend, DeepBook v3 on VM 2
    Parallax {
        #[arg(short, long, default_value = "MISSION-4D-001")]
        mission_id: String,
        #[arg(long, default_value_t = 15000)]
        oracle_lag_ms: u64,
        #[arg(long, num_args = 1..)]
        protocols: Option<Vec<String>>,
    },
    /// Run Move Prover (Boogie / Z3 / cvc5) & Revela decompilation
    Prover {
        #[arg(short, long, default_value = "0xnavi_prime::market")]
        module_id: String,
        #[arg(
            short,
            long,
            default_value = "spec liquidate { ensures post_debt == 0 || post_debt >= min_dust_threshold; }"
        )]
        spec: String,
        #[arg(long)]
        decompile_package: Option<String>,
    },
    /// Stream audit findings to BigQuery and GCS
    Sync {
        #[arg(short, long)]
        finding_file: Option<String>,
        #[arg(long, default_value = "shadow-511912")]
        project: String,
        #[arg(long, default_value_t = false)]
        dry_run: bool,
    },
    /// Run continuous supervisor daemon orchestrating all stages
    Daemon {
        #[arg(short, long, default_value = "edge")]
        mode: String,
        #[arg(short, long, default_value_t = 60)]
        poll_interval_secs: u64,
        #[arg(short, long, default_value_t = 0)]
        iterations: u64,
        #[arg(long, default_value = DEFAULT_DAEMON_PACKAGE)]
        package: String,
        #[arg(long, default_value = "shadow-511912")]
        project: String,
        #[arg(long, default_value_t = false)]
        dry_run: bool,
    },
    /// Ingest raw outputs of PARALLAX, and Prover across all 9 protocols & oracles
    Synthesize {
        #[arg(short, long, default_value = "MISSION-4D-001")]
        mission_id: String,
    },
    /// Execute End-to-End Multi-Strategy Audit with Anti-FP Filter (\Phi_{filter}), Circuit Breaker & BigQuery Sync
    Audit {
        #[arg(short, long, default_value = "MISSION-4D-001")]
        mission_id: String,
        #[arg(long, default_value = "shadow-511912")]
        project: String,
        #[arg(long, default_value_t = false)]
        dry_run: bool,
    },
    /// Display 5-node cluster topology, allowed tools, and tunnel endpoints
    ClusterStatus,
    /// Route an audit workload according to strict framework isolation axioms
    RouteWorkload {
        #[arg(short, long)]
        framework: String,
        #[arg(short, long, default_value = "MISSION-CASCADE-001")]
        mission_id: String,
    },
    /// Consult an OpenClaw specialist agent (e.g. shadow-coordinator, shadow-framework-engineer) with gpt-6.1-sol
    ConsultSol {
        agent: String,
        task: String,
        #[arg(long, default_value = "shadow-foundry-sol")]
        profile: String,
    },
    /// Export a Kùzu CPG query into 4 formats (Arrow, Pandas DataFrame, NetworkX, PyG)
    KuzuExport { query: String },
    /// Synchronize edge memory across PC, Jetson Orin Nano, Kùzu, and Sophia III SQLite
    EdgeSync,
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    normalize_controller_node_role_env_for_spawn_contract();
    let cli = Cli::parse();
    let storage_args = cli.storage.clone();

    match cli.command {
        Commands::Parallax {
            mission_id,
            oracle_lag_ms,
            protocols,
        } => {
            println!(
                "[RUST-CONTROLLER] Orchestrating PARALLAX sui-fork replay on VM 2 (Oracle lag: {}ms)",
                oracle_lag_ms
            );
            let mut cfg = ParallaxForkConfig::default();
            cfg.simulated_oracle_lag_ms = oracle_lag_ms;
            let runner = ParallaxForkRunner::new(cfg);
            let proto_refs = protocols
                .as_ref()
                .map(|v| v.iter().map(|s| s.as_str()).collect::<Vec<_>>());
            let report = runner
                .replay_checkpoints(&mission_id, proto_refs.as_deref())
                .await?;
            println!("{}", serde_json::to_string_pretty(&report)?);
        }

        Commands::Prover {
            module_id,
            spec,
            decompile_package,
        } => {
            let runner = ProverSmtRunner::new(ProverSmtConfig::default());
            if let Some(pkg) = decompile_package {
                println!(
                    "[RUST-CONTROLLER] Running Revela bytecode decompiler for package: {}",
                    pkg
                );
                let decomp_report = runner.decompile_package(&pkg).await?;
                println!("{}", serde_json::to_string_pretty(&decomp_report)?);
            } else {
                println!(
                    "[RUST-CONTROLLER] Running Move Prover / Z3 verification on module: {}",
                    module_id
                );
                let prover_report = runner.verify_spec(&module_id, &spec).await?;
                println!("{}", serde_json::to_string_pretty(&prover_report)?);
            }
        }

        Commands::Sync {
            finding_file,
            project,
            dry_run,
        } => {
            println!(
                "[RUST-CONTROLLER] Syncing results to BigQuery ({}.shadow_asi_arch) and GCS",
                project
            );
            let mut cfg = CloudSyncConfig::default();
            cfg.gcp_project = project;
            cfg.dry_run = dry_run;
            cfg.disable_bq = cli.storage.disable_bq;
            let client = CloudSyncClient::new(cfg);

            // Read candidates only from an explicitly identified file or the existing memory file.
            let candidates: Vec<shadow_rust_controller::result_schema::NormalizedResult> =
                if let Some(ref path) = finding_file {
                    println!("[RUST-CONTROLLER] Ingesting finding file for Anti-FP Gate verification: {}", path);
                    let content = tokio::fs::read_to_string(path).await?;
                    parse_bounties_json(&content)
                        .map_err(|error| format!("Failed to parse {}: {}", path, error))?
                } else if tokio::fs::try_exists("data/memory/latest_verified_bounties.json")
                    .await
                    .unwrap_or(false)
                {
                    println!("[RUST-CONTROLLER] Ingesting data/memory/latest_verified_bounties.json for gate verification");
                    let content =
                        tokio::fs::read_to_string("data/memory/latest_verified_bounties.json")
                            .await?;
                    parse_bounties_json(&content)
                        .map_err(|error| format!("Failed to parse the memory file: {}", error))?
                } else {
                    return Err("No finding file or existing memory file was provided; refusing to sync demonstration data".into());
                };

            // Strict Filter-Schranke: Enforce 5-Stage / 7-Rule Gate + UNPROVEN != FALSIFIED
            let filter_report =
                shadow_rust_controller::result_schema::apply_phi_anti_fp_filter(&candidates, &[]);
            let mut sync_unproven = 0usize;
            let mut sync_falsified = 0usize;
            for (rejected_id, reason) in &filter_report.rejected_false_positives {
                let reason_u = reason.to_ascii_uppercase();
                let is_falsified = reason_u.contains("RULE4")
                    || reason_u.contains("CALIBRATION")
                    || reason_u.contains("MOCK")
                    || reason_u.contains("QUARANTINE")
                    || reason_u.contains("SYNTHETIC")
                    || reason_u.contains("REPRODUCED_FP");
                if is_falsified {
                    sync_falsified += 1;
                    eprintln!(
                        "[Anti-FP Gate][FALSIFIED] Candidate {}: {}",
                        rejected_id, reason
                    );
                } else {
                    sync_unproven += 1;
                    eprintln!(
                        "[Anti-FP Gate][UNPROVEN] Candidate {}: {}",
                        rejected_id, reason
                    );
                }
            }
            println!(
                "[Anti-FP Gate] Filter evaluated {} candidates: {} passed, {} unproven, {} falsified (Rejection rate: {:.1}%)",
                filter_report.total_candidates_evaluated,
                filter_report.passed_verified_findings.len(),
                sync_unproven,
                sync_falsified,
                filter_report.filter_rejection_rate_pct
            );

            if filter_report.passed_verified_findings.is_empty() {
                println!("[RUST-CONTROLLER] Zero candidates passed all 7 rules. BigQuery streaming aborted to prevent false-positive pollution.");
                return Ok(());
            }

            let rows_to_stream: Vec<serde_json::Value> = filter_report
                .passed_verified_findings
                .iter()
                .map(|f| serde_json::json!({
                    "job_id": f.job_id,
                    "property_id": f.property_id,
                    "target_protocol": f.target_protocol,
                    "target_module": f.target_module,
                    "evaluated_tool": f.evaluated_tool,
                    "secondary_tool": f.secondary_tool,
                    "p_bounty_score": f.p_bounty_score,
                    "package_digest": f.package_digest,
                    "status": "CONFIRMED_GROUND_TRUTH",
                    "execution_status": format!("{:?}", f.execution_status),
                    "property_status": format!("{:?}", f.property_status),
                    "counterexample_witness": f.counterexample_witness.as_ref().map(|w| serde_json::to_string(w).unwrap_or_else(|_| "{}".to_string())),
                    "dual_tool_confirmation": f.dual_tool_confirmation,
                    "target_version": f.target_version,
                    "tool_version": f.tool_version,
                    "coverage_scope": f.coverage_scope,
                    "primary_solver_family": f.primary_solver_family,
                    "secondary_solver_family": f.secondary_solver_family,
                    "raw_payload": serde_json::to_string(f).unwrap_or_else(|_| "{}".to_string())
                }))
                .collect();

            let bq_res = client.stream_to_bigquery(&rows_to_stream, None).await?;
            println!(
                "[BigQuery Result]: {}",
                serde_json::to_string_pretty(&bq_res)?
            );

            let gcs_payload = serde_json::to_vec_pretty(&filter_report.passed_verified_findings)?;
            let gcs_res = client
                .upload_to_gcs("findings/verified_bounties.json", &gcs_payload, None)
                .await?;
            println!("[GCS Result]: {}", serde_json::to_string_pretty(&gcs_res)?);
        }

        Commands::Daemon {
            mode,
            poll_interval_secs,
            iterations,
            package,
            project,
            dry_run,
        } => {
            let max_iters = if dry_run && iterations == 0 {
                1
            } else {
                iterations
            };
            println!(
                "[RUST-CONTROLLER-DAEMON] Starting closed-loop supervisor in mode '{}' on {} (iterations={}, interval={}s, dry_run={})",
                mode, package, max_iters, poll_interval_secs, dry_run
            );

            let mut trigger_engine =
                shadow_rust_controller::trigger_engine::TriggerEngine::default();
            let mut bandit = shadow_rust_controller::scheduler::Ucb1Bandit::default();
            let mut circuit_breaker =
                shadow_rust_controller::scheduler::AntiLoopCircuitBreaker::new(3, 1e-5);
            let mut storage_config = apply_storage_isolation(&storage_args, Some(&project));
            if mode == "edge" && !storage_config.isolated_mode {
                storage_config.active_mode =
                    shadow_rust_controller::storage_router::DataPlaneMode::LocalKuzuOffline;
                println!("[RUST-CONTROLLER-DAEMON] Active Data Plane: LocalKuzuOffline (CPG + Graphnosis memory)");
            }
            let storage_isolated = storage_config.isolated_mode;
            let mut storage_router =
                shadow_rust_controller::storage_router::StorageRouter::new(storage_config);
            let effective_ipc_dir = storage_router.effective_ipc_dir();
            let effective_telemetry_dir = storage_router.effective_telemetry_dir();
            if !storage_isolated {
                if let Err(e) = storage_router.ensure_store_directories() {
                    eprintln!(
                        "[RUST-CONTROLLER-DAEMON] Note initializing store dirs: {}",
                        e
                    );
                }
            }
            if mode == "edge" || (!storage_isolated && storage_router.is_failover_active()) {
                println!("[RUST-CONTROLLER-DAEMON] Validating Edge Kùzu CPG & Graphnosis connectivity...");
                match storage_router.query_kuzu_cypher("RETURN 'EDGE_KUZU_ONLINE' AS status") {
                    Ok(val) => println!("[RUST-CONTROLLER-DAEMON] Kùzu CPG Status: OK ({})", val),
                    Err(e) => eprintln!("[RUST-CONTROLLER-DAEMON] Note: Kùzu bridge query: {}", e),
                }
            }
            let cloud_sync = shadow_rust_controller::cloud_sync::CloudSyncClient::new(
                shadow_rust_controller::cloud_sync::CloudSyncConfig {
                    gcp_project: project.clone(),
                    dry_run: dry_run || storage_isolated,
                    disable_bq: cli.storage.disable_bq,
                    ..Default::default()
                },
            );

            let orchestrator_slices = movy_adapter_orchestrator::canonical_master_vm_slices();
            // PKG-148: the movy_rocks_cache size probe is a blocking directory walk
            // (read_dir/metadata); relocate it to the blocking pool so the async runtime
            // never stalls. The measured byte total is identical.
            let shm_rocks_bytes = tokio::task::spawn_blocking(|| {
                measure_dir_bytes(std::path::Path::new("/dev/shm/movy_rocks_cache"))
            })
            .await
            .unwrap_or(0);
            match movy_adapter_orchestrator::validate_shm_rocks_cache_budget(shm_rocks_bytes) {
                Ok(()) => println!(
                    "[Orchestrator] Initialized {} CPU-pinned slices | movy_rocks_cache={:.2} MiB / 32 GiB budget OK",
                    orchestrator_slices.len(),
                    shm_rocks_bytes as f64 / (1024.0 * 1024.0)
                ),
                Err(msg) => eprintln!(
                    "[Orchestrator] Budget warning ({} slices, {:.2} MiB): {}",
                    orchestrator_slices.len(),
                    shm_rocks_bytes as f64 / (1024.0 * 1024.0),
                    msg
                ),
            }

            // Dynamically load missions either from explicit --missions-file (fail-closed if empty) or from the 5-memory ring
            let explicit_missions_file = storage_args.missions_file.is_some();
            let dynamic_missions = load_daemon_missions(
                storage_args.missions_file.as_deref(),
                std::path::Path::new("."),
            )?;
            let dynamic_ring_specs = storage_router.load_all_dynamic_invariants_from_ring();
            println!(
                "[5-Memory Ring] Loaded {} dynamic 4D missions (missions_file={}, isolated={}) and {} dynamic PropertySpecs",
                dynamic_missions.len(), explicit_missions_file, storage_isolated, dynamic_ring_specs.len()
            );

            let map_elites_archive_path =
                effective_telemetry_dir.join("map_elites_archive_4d_10d.json");
            let mut map_elites_archive = if !dry_run {
                tokio::fs::read_to_string(&map_elites_archive_path)
                    .await
                    .ok()
                    .and_then(|raw| serde_json::from_str::<serde_json::Value>(&raw).ok())
                    .and_then(|val| {
                        shadow_rust_controller::scheduler_mmode::MapElitesArchive::from_json(&val)
                    })
                    .unwrap_or_default()
            } else {
                shadow_rust_controller::scheduler_mmode::MapElitesArchive::default()
            };
            let mut hdc_deduplicator =
                shadow_rust_controller::storage_router::HdcDeduplicator::new(64);
            let mut seen_cross_ptb_hdc_sigs: Vec<
                shadow_rust_controller::storage_router::HdcSignature4096,
            > = Vec::new();
            let mut markov_policy =
                shadow_rust_controller::scheduler_mmode::DirichletMarkovPolicy::default();
            let dual_graph_state_path = if storage_isolated {
                effective_telemetry_dir.join("dual_graph_state.json")
            } else {
                std::path::PathBuf::from("data/memory/dual_graph_state.json")
            };
            let mut dual_graph = if !dry_run {
                let loaded = shadow_rust_controller::dual_graph::DualGraphState::load_from_file(
                    &dual_graph_state_path,
                );
                if !loaded.execution_nodes.is_empty() || !loaded.protocol_edges.is_empty() {
                    println!(
                        "[DualGraphPersistence] Restored DualGraphState from {} (proto_nodes={}, proto_edges={}, exec_nodes={}, exec_edges={})",
                        dual_graph_state_path.display(),
                        loaded.protocol_nodes.len(),
                        loaded.protocol_edges.len(),
                        loaded.execution_nodes.len(),
                        loaded.execution_edges.len()
                    );
                }
                loaded
            } else {
                shadow_rust_controller::dual_graph::DualGraphState::new()
            };
            let mut node_visit_counts: std::collections::HashMap<usize, u64> =
                std::collections::HashMap::new();
            let mut neo4j_map: std::collections::HashMap<String, (u64, f64)> =
                std::collections::HashMap::new();

            let (tier1_indices, tier2_indices, tier3_indices) =
                shadow_rust_controller::search_planner::SearchPlanner::partition_into_3tiers(
                    &dynamic_missions,
                );
            let mut hydrated_from_bandit_state = false;
            if !dry_run {
                match storage_router.load_bandit_state() {
                    Ok(Some(state_json)) => {
                        if bandit.load_from_sqlite_state_json(&state_json) {
                            hydrated_from_bandit_state = true;
                            println!(
                                "[BanditPersistence] Restored Ucb1Bandit directly from strategy_bandit_state (total_steps={}, reserve_pulls={}, unavailable={})",
                                bandit.total_steps,
                                bandit.reserve_pulls,
                                bandit.unavailable_arms.len()
                            );
                        }
                    }
                    Ok(None) => {}
                    Err(e) => {
                        eprintln!(
                            "[BanditPersistence] Warning loading strategy_bandit_state: {}",
                            e
                        );
                    }
                }
                let bin_cvlm =
                    shadow_rust_controller::storage_router::resolve_bin_dir().join("cvlm");
                let upstream_cvlm = std::path::PathBuf::from(VmExecutionBridge::join_shadow_root(
                    &VmExecutionBridge::resolve_shadow_upstream_root(),
                    "cvl-move-proto/target/release/cvlm",
                ));
                // PKG-148: the CVLM binary availability probe is a blocking `is_file`
                // scan; relocate it to the blocking pool. A failed probe task keeps the
                // arm conservatively unavailable, exactly like a missing binary.
                let cvlm_available = {
                    let bin_cvlm_owned = bin_cvlm.clone();
                    let upstream_cvlm_owned = upstream_cvlm.clone();
                    tokio::task::spawn_blocking(move || {
                        [
                            std::path::Path::new("/usr/local/bin/cvlm"),
                            std::path::Path::new("/usr/local/bin/certoraSuiProver"),
                            std::path::Path::new("/usr/local/bin/certoraRun"),
                            bin_cvlm_owned.as_path(),
                            upstream_cvlm_owned.as_path(),
                        ]
                        .iter()
                        .any(|p| p.is_file())
                    })
                    .await
                    .unwrap_or(false)
                };
                if !cvlm_available {
                    bandit.mark_arm_unavailable(
                        shadow_rust_controller::scheduler::ToolArm::CertoraCvlm,
                    );
                }
                let prover_arm = ToolArm::SuiMoveProver;
                let prover_needs_recovery = bandit.is_arm_unavailable(prover_arm)
                    || !bandit
                        .adapter_health
                        .is_eligible(prover_arm, bandit.total_steps);
                if prover_needs_recovery {
                    let probe = shadow_rust_controller::framework_adapters::UnifiedFrameworkController::probe_sui_prover_readiness()
                        .await;
                    match &probe {
                        Ok(readiness) => println!(
                            "[SuiProverReadiness] executable={} version={}",
                            readiness.binary_path, readiness.version
                        ),
                        Err(error) => eprintln!(
                            "[SuiProverReadiness] probe failed; persisted arm health unchanged: {:?}",
                            error
                        ),
                    }
                    if apply_sui_prover_probe_recovery(&mut bandit, &probe) {
                        println!(
                            "[BanditPersistence] Sui_Move_Prover health reset after successful executable probe"
                        );
                    }
                }
            }
            let initial_persisted_fb = storage_router.load_persisted_feedback_state();
            let hydrated_fb = if !dry_run {
                if !hydrated_from_bandit_state {
                    bandit.hydrate_from_persisted_feedback(&initial_persisted_fb)
                } else {
                    // F-54: Always sync real (non-`test_*`) tool-arm Cognee FP penalties on startup
                    // even when `strategy_bandit_state` was already hydrated from SQLite.
                    bandit.sync_arm_penalties_from_persisted_feedback(&initial_persisted_fb)
                }
            } else {
                0
            };
            let initial_cognee_synced = if !dry_run {
                // PKG-148: the startup feedback-path probes moved from blocking
                // `Path::exists` to `tokio::fs::try_exists`; which file penalties are
                // synced from is unchanged.
                let cognee_primary_exists =
                    tokio::fs::try_exists(&storage_router.config.cognee_feedback_path)
                        .await
                        .unwrap_or(false);
                let cognee_fallback_exists =
                    tokio::fs::try_exists("data/memory/cognee_feedback.json")
                        .await
                        .unwrap_or(false);
                if storage_router.config.isolated_mode
                    || storage_router.config.explicit_sophia_override
                    || cognee_primary_exists
                {
                    bandit.sync_penalties_from_cognee_json(
                        &storage_router.config.cognee_feedback_path,
                    )
                } else if cognee_fallback_exists {
                    bandit.sync_penalties_from_cognee_json(std::path::Path::new(
                        "data/memory/cognee_feedback.json",
                    ))
                } else {
                    bandit.sync_penalties_from_cognee_json(
                        &storage_router.config.cognee_feedback_path,
                    )
                }
            } else {
                0
            };
            let cognee_synced = if hydrated_from_bandit_state {
                (bandit.total_steps as usize).max(hydrated_fb + initial_cognee_synced)
            } else {
                hydrated_fb + initial_cognee_synced
            };
            if !dry_run && !storage_isolated {
                neo4j_map = storage_router.fetch_live_neo4j_visit_and_ucb1_map().await;
                for (idx, seed) in dynamic_missions.iter().enumerate() {
                    let target_key = format!(
                        "{}::{}::{}",
                        seed.target_protocol, seed.target_module, seed.target_function
                    );
                    let triplet_id = format!("DT_{:04}", seed.defect_triple_id);
                    if let Some((v, _)) = neo4j_map
                        .get(&target_key)
                        .or_else(|| neo4j_map.get(&triplet_id))
                    {
                        if *v > 0 {
                            node_visit_counts.insert(idx, *v);
                        }
                    }
                }
                println!(
                    "[5-Memory Ring] Hydrated {} Neo4j visit counts & {} bandit feedback priors | Tiers: T1={}, T2={}, T3={}",
                    node_visit_counts.len(), cognee_synced, tier1_indices.len(), tier2_indices.len(), tier3_indices.len()
                );

                // Initial Movy static-analysis, call/type graph (.dot), and export-repo-info intake into Kuzu CPG
                // PKG-148: the initial intake target resolution is a blocking
                // filesystem walk; relocate it to the blocking pool (resolved context
                // unchanged).
                let intake_ctx = {
                    let intake_resolve_package = package.clone();
                    tokio::task::spawn_blocking(move || {
                        VmExecutionBridge::resolve_target_package_and_snapshot(
                            "cetus",
                            std::path::Path::new(&intake_resolve_package),
                        )
                    })
                    .await
                    .expect("PKG-148 intake target resolution blocking task failed")
                };
                run_adaptive_movy_intake_for_target(&intake_ctx, &storage_router).await;
            }
            let mut cypher_priority_candidates: Vec<String> = Vec::new();
            let mut auto_combo_candidates: Vec<
                shadow_rust_controller::dual_graph::AutoComboCandidate,
            > = Vec::new();
            let mut elite_priority_candidates: Vec<String> = Vec::new();
            let mut hotspot_priority_candidates: Vec<String> = Vec::new();
            let mut dynamic_feedback_priorities: Vec<String> = Vec::new();
            let mut csr_hyperedge_boosts: std::collections::HashMap<String, f64> =
                std::collections::HashMap::new();
            let mut bq_audit_priorities: Vec<String> = Vec::new();
            let markov_baseline =
                shadow_campaign_controller::markov::AbsorbingMarkovSystem::compute_statistics();
            let live_monitor = shadow_rust_controller::monitor::LiveMonitor::new(
                shadow_rust_controller::monitor::LiveTelemetryConfig::default(),
            );
            let monitor_topology_ok = live_monitor.validate_master_topology().is_ok();
            let mut discounted_arm_states: std::collections::HashMap<
                ToolArm,
                shadow_scheduler::DiscountedUcbArmState,
            > = std::collections::HashMap::new();
            println!(
                "[MarkovBaseline shadow_campaign_controller] base_expected_steps={:.3} E[Steps]={:.2} E[Time]={:.1}m P(Bounty|E1)={:.4} (obs_ref={:.4}, A_total={:.4}, p_fail={:.5}) P(Bounty)={:.4} monitor_ok={} crates={}",
                markov_baseline.base_expected_steps,
                markov_baseline.expected_steps_with_retries,
                markov_baseline.expected_time_minutes,
                markov_baseline.conditional_bounty_prob_given_defect,
                shadow_observability::CASCADE_BOUNTY_GIVEN_DEFECT_PROB,
                shadow_observability::SYSTEM_TOTAL_AVAILABILITY,
                shadow_observability::TOOL_CLUSTER_FAILURE_PROB,
                markov_baseline.unconditional_bounty_prob,
                monitor_topology_ok,
                shadow_rust_controller::bound_local_crates_count()
            );
            let mut p_accept_from_s3 = markov_baseline.conditional_bounty_prob_given_defect;
            let mut expected_steps_s0 = markov_baseline.expected_steps_with_retries;
            let mut last_mission_idx: Option<usize> = None;
            let mut last_measured_drift = 0.0f64;
            let mut kuzu_cache = shadow_rust_controller::kuzu_cache::KuzuHintCache::default();
            let mut cross_protocol_window =
                shadow_rust_controller::cross_protocol_correlator::RollingCrossProtocolWindow::default();
            let mut invariant_synthesizer =
                shadow_rust_controller::invariant_synthesizer::MarkovInvariantSynthesizer::with_knowledge_root(
                    std::path::Path::new("."),
                );
            {
                let ki = &invariant_synthesizer.knowledge_index;
                println!(
                    "[DomainKnowledge] Loaded {} valid catalog patterns ({} stubs filtered), {} defect_classes, {} protocols, Group1={} findings, Group2={} templates, Group3={} calib_pairs, Missions796={}, CleanAdvisories={}, Stores={:?}, {} seeds, {} domain_sources, {} couplings, Graphnosis={}n/{}e/{}a",
                    ki.valid_catalog_patterns_count(),
                    ki.placeholder_stub_patterns_count(),
                    ki.defect_classes.len(),
                    ki.canonical_protocols.len(),
                    ki.group1_findings.len(),
                    ki.group2_templates.len(),
                    ki.group3_calibration_pairs.len(),
                    ki.triplet_missions_796.len(),
                    ki.clean_move_advisories_count,
                    ki.loaded_knowledge_stores,
                    ki.seed_records.len(),
                    ki.domain_sources.len(),
                    ki.couplings.len(),
                    ki.graphnosis_nodes_count,
                    ki.graphnosis_edges_count,
                    ki.graphnosis_assertions_count
                );
            }
            let mut live_e3_bounties_total: u64 = 0;
            let mut live_e2_witnesses_total: u64 = 0;
            let mut live_unproven_total: u64 = 0;
            let mut live_gate_candidates_total: u64 = 0;
            let mut live_rejected_by_rule: std::collections::BTreeMap<String, u64> =
                std::collections::BTreeMap::new();
            let mut live_recent_candidates: Vec<serde_json::Value> = Vec::new();
            let mut live_validation_queue: Vec<serde_json::Value> = Vec::new();
            #[allow(unused_assignments)]
            let mut last_real_validation_score = 0.0f64;
            let mut live_movy_hotspots_summary: Vec<serde_json::Value> = Vec::new();
            let mut prev_pkg_digests: std::collections::HashMap<String, (String, Vec<String>)> =
                std::collections::HashMap::new();
            let mut refuted_mission_keys: std::collections::HashSet<String> =
                std::collections::HashSet::new();
            if !dry_run {
                let _ = storage_router.init_ipc_bus_schema();
            }
            let mut seen_intake_targets: std::collections::HashSet<String> =
                std::collections::HashSet::new();
            seen_intake_targets.insert("cetus_clmm".to_string());
            // F-54: Persistent M1..M10 AccumulationTracker across daemon iterations for real replay deltas.
            let mut daemon_accum_tracker = shadow_rust_controller::accumulation_engine::AccumulationTracker::new(
                shadow_rust_controller::accumulation_engine::TemporalZoomLevel::ShortTermCheckpoints,
                "DAEMON-LIVE-ACCUM-M1-M10",
            );
            let cached_domain_hit_counts =
                shadow_rust_controller::mission_filter::build_domain_hit_counts_for_seeds(
                    &dynamic_missions,
                    &invariant_synthesizer.knowledge_index,
                );
            let mut grounded_mission_keys = build_grounded_mission_keys(
                &dynamic_missions,
                &package,
                storage_isolated,
                explicit_missions_file,
            );
            println!(
                "[GroundedMissionIndex] precomputed={} non_admin_grounded_targets out of {} missions",
                grounded_mission_keys.len(),
                dynamic_missions.len()
            );

            let mut iter_count = 0u64;
            loop {
                iter_count += 1;
                println!("\n=======================================================");
                println!(
                    "[DAEMON ITERATION {}] Initiating Closed-Loop Verification",
                    iter_count
                );
                println!("=======================================================");

                // 1. TriggerEngine: evaluate triggers using real measured invariant drift (never hardcoded 0.94)
                let dep_trigger = trigger_engine.check_deployment(
                    &package,
                    &[
                        "cetus_clmm".to_string(),
                        "navi_prime".to_string(),
                        "pyth".to_string(),
                    ],
                );
                let near_viol_trigger =
                    trigger_engine.check_near_violation(&package, last_measured_drift);
                let stag_trigger = trigger_engine.check_stagnation(
                    &package,
                    circuit_breaker.consecutive_stagnant_steps,
                    3,
                );
                println!(
                    "[TriggerEngine] Triggers: Deployment={:?}, NearViolation={:?} (drift={:.4}), Stagnation={:?}",
                    dep_trigger.is_some(), near_viol_trigger.is_some(), last_measured_drift, stag_trigger.is_some()
                );

                // 2. SearchPlanner: 3-tier cascade reduction (4,060 -> 796) & Neo4j self-sorting feedback
                let (_tier1_model, _tier2_model, _tier3_model, _total_model) =
                    shadow_rust_controller::search_planner::SearchPlanner::compute_cascade_reduction();
                let all_indices: Vec<usize> = (0..dynamic_missions.len()).collect();
                let (tier_label, ordered_pools): (&str, Vec<(&str, &[usize])>) =
                    match iter_count % 10 {
                        0..=6 if !tier1_indices.is_empty() => (
                            "Tier1_SameChannel",
                            vec![
                                ("Tier1_SameChannel", tier1_indices.as_slice()),
                                ("Tier2_CausalChain", tier2_indices.as_slice()),
                                ("Tier3_CrossProtocol", tier3_indices.as_slice()),
                                ("AllMissions", all_indices.as_slice()),
                            ],
                        ),
                        7..=8 if !tier2_indices.is_empty() => (
                            "Tier2_CausalChain",
                            vec![
                                ("Tier2_CausalChain", tier2_indices.as_slice()),
                                ("Tier3_CrossProtocol", tier3_indices.as_slice()),
                                ("Tier1_SameChannel", tier1_indices.as_slice()),
                                ("AllMissions", all_indices.as_slice()),
                            ],
                        ),
                        _ if !tier3_indices.is_empty() => (
                            "Tier3_CrossProtocol",
                            vec![
                                ("Tier3_CrossProtocol", tier3_indices.as_slice()),
                                ("Tier1_SameChannel", tier1_indices.as_slice()),
                                ("Tier2_CausalChain", tier2_indices.as_slice()),
                                ("AllMissions", all_indices.as_slice()),
                            ],
                        ),
                        _ => ("AllMissions", vec![("AllMissions", all_indices.as_slice())]),
                    };
                if !dry_run && !storage_isolated && (iter_count == 1 || iter_count % 5 == 0) {
                    let neo4j_combos = storage_router
                        .fetch_self_sorting_auto_combo_candidates()
                        .await;
                    shadow_rust_controller::dual_graph::DualGraphState::merge_auto_combo_candidates(
                        &mut auto_combo_candidates,
                        neo4j_combos,
                        64,
                    );
                    let ipc_combos = shadow_rust_controller::storage_router::StorageRouter::load_ipc_auto_combo_candidates(&effective_ipc_dir);
                    if !ipc_combos.is_empty() {
                        shadow_rust_controller::dual_graph::DualGraphState::merge_auto_combo_candidates(
                            &mut auto_combo_candidates,
                            ipc_combos,
                            64,
                        );
                    }
                    cross_protocol_window.set_auto_combos(auto_combo_candidates.clone());
                    // PKG-21A: Emit concrete multi-protocol PTB seeds already in Cycle 1 whenever
                    // real AutoCombos exist (zero mocks; writes to `/dev/shm/shadow_ipc/seeds/cross_protocol_ptb_*.json`).
                    if !auto_combo_candidates.is_empty() {
                        let cross_seeds_dir = effective_ipc_dir.join("seeds");
                        let emitted_cycle1 =
                            MultiProtocolAggregator::synthesize_and_emit_cross_protocol_ptb_seeds(
                                &cross_protocol_window,
                                &auto_combo_candidates,
                                &cross_seeds_dir,
                                341_905_794,
                            );
                        if !emitted_cycle1.is_empty() {
                            let seed_ids: Vec<&str> =
                                emitted_cycle1.iter().map(|s| s.seed_id.as_str()).collect();
                            println!(
                                "[CrossProtocolPtbSynthesis][Cycle={}] emitted={} dir={} ids={:?}",
                                iter_count,
                                emitted_cycle1.len(),
                                cross_seeds_dir.display(),
                                seed_ids
                            );
                        }
                    }
                    cypher_priority_candidates.clear();
                    for combo in &auto_combo_candidates {
                        for id in [
                            &combo.producer_id,
                            &combo.propagator_id,
                            &combo.monetizer_id,
                        ] {
                            let t = id.trim();
                            if !t.is_empty() && !cypher_priority_candidates.iter().any(|x| x == t) {
                                cypher_priority_candidates.push(t.to_string());
                            }
                        }
                    }
                    if iter_count > 1 {
                        let refreshed = storage_router.fetch_live_neo4j_visit_and_ucb1_map().await;
                        for (k, v) in refreshed {
                            neo4j_map.insert(k, v);
                        }
                        // F-54: Propagate refreshed Neo4j visit counts into `node_visit_counts`
                        // so adaptive mission selection sees live cross-worker visit updates.
                        for (idx, seed) in dynamic_missions.iter().enumerate() {
                            let target_key = format!(
                                "{}::{}::{}",
                                seed.target_protocol, seed.target_module, seed.target_function
                            );
                            let triplet_id = format!("DT_{:04}", seed.defect_triple_id);
                            if let Some((v, _)) = neo4j_map
                                .get(&target_key)
                                .or_else(|| neo4j_map.get(&triplet_id))
                            {
                                if *v > 0 {
                                    let entry = node_visit_counts.entry(idx).or_insert(0);
                                    *entry = (*entry).max(*v);
                                }
                            }
                        }
                    }
                }
                if !dry_run && !storage_isolated && (iter_count == 1 || iter_count % 3 == 0) {
                    let movy_runs_dir =
                        shadow_rust_controller::storage_router::resolve_movy_runs_dir();
                    let live_hotspots =
                        shadow_rust_controller::mission_filter::collect_live_movy_hotspots(
                            &movy_runs_dir,
                        );
                    hotspot_priority_candidates =
                        shadow_rust_controller::mission_filter::expand_hotspot_and_coupling_priorities(
                            &live_hotspots,
                            &invariant_synthesizer.knowledge_index,
                        );
                    let top_summary: Vec<String> = live_hotspots
                        .iter()
                        .take(5)
                        .map(|h| {
                            format!(
                                "{}(hit={}/{},crashes={})",
                                h.worker_target,
                                h.code_fb_edges_hit,
                                h.code_fb_edges_total,
                                h.crashes_count
                            )
                        })
                        .collect();
                    live_movy_hotspots_summary = live_hotspots
                        .iter()
                        .take(12)
                        .map(|h| {
                            serde_json::json!({
                                "worker_target": h.worker_target,
                                "code_fb_edges_hit": h.code_fb_edges_hit,
                                "code_fb_edges_total": h.code_fb_edges_total,
                                "crashes_count": h.crashes_count,
                                "priority_score": h.priority_score
                            })
                        })
                        .collect();
                    let movy_runs_str = movy_runs_dir.to_string_lossy();
                    let live_movy_ingest =
                        MultiProtocolAggregator::ingest_live_movy_crashes_and_oracles(
                            movy_runs_str.as_ref(),
                            false,
                        );
                    println!(
                        "[MovyCrashIngest] status={:?} records={} unreadable={}",
                        live_movy_ingest.status,
                        live_movy_ingest.records.len(),
                        live_movy_ingest.files_unreadable
                    );
                    let live_movy_crashes = live_movy_ingest.records;
                    // PKG-148: the crash-gate registry read is a blocking file read;
                    // relocate it to the blocking pool. A failed task yields the same
                    // default gate as a missing registry file (fail-closed).
                    let crash_gate = tokio::task::spawn_blocking(|| {
                        ValidationGate::from_registry_file(std::path::Path::new(
                            "data/knowledge/sui_mainnet_live_registry.json",
                        ))
                        .unwrap_or_default()
                    })
                    .await
                    .unwrap_or_default();
                    let mut verified_crash_targets = 0usize;
                    for cr in &live_movy_crashes {
                        let combined_sig = format!(
                            "{}::{}::{} {}",
                            cr.campaign, cr.module_name, cr.function_name, cr.oracle_type
                        );
                        if is_rejected_mock_or_benign_stdlib_seed(&combined_sig) {
                            continue;
                        }
                        let verdict =
                            crash_gate.evaluate_target(&combined_sig, "", &cr.oracle_type, &[]);
                        if !matches!(
                            verdict,
                            TargetIsolationVerdict::ConfirmedMainnet
                                | TargetIsolationVerdict::ConfirmedExternalFramework
                        ) {
                            continue;
                        }
                        verified_crash_targets += 1;
                        // A raw crash stays E1: these are dispatch requests, not results.
                        let validation = aggregate_framework_validation(
                            true,
                            &FrameworkValidationEvidence {
                                target_digest: cr.campaign.clone(),
                                provenance: cr.raw_path.clone(),
                                ..FrameworkValidationEvidence::default()
                            },
                        );
                        if validation.real_validation_score > 0.0 {
                            let work = serde_json::json!({
                                "target": cr.campaign, "module": cr.module_name,
                                "function": cr.function_name, "crash_id": cr.crash_id,
                                "tier": validation.tier,
                                "real_validation_score": validation.real_validation_score,
                                "dispatch": validation.parallel_verifier_dispatch,
                                "status": "pending_independent_validation"
                            });
                            if !live_validation_queue.contains(&work) {
                                live_validation_queue.push(work);
                            }
                        }
                        let target_tok = format!("{}::{}", cr.module_name, cr.function_name);
                        if !cr.function_name.eq_ignore_ascii_case("unknown")
                            && !hotspot_priority_candidates
                                .iter()
                                .any(|x| x.eq_ignore_ascii_case(&target_tok))
                        {
                            hotspot_priority_candidates.push(target_tok);
                        }
                    }
                    println!(
                        "[MovyHotspots] active={} top={:?} expanded_priorities={} live_crashes={} verified_crash_targets={}",
                        live_hotspots.len(),
                        top_summary,
                        hotspot_priority_candidates.len(),
                        live_movy_crashes.len(),
                        verified_crash_targets
                    );
                }
                let (selected_strategy_id, selected_strategy_score, strategy_keywords) =
                    bandit.strategy_family_bandit.select_strategy();
                println!(
                    "[Level1StrategyUCB] selected={} score={:.4} total_steps={} keywords={:?}",
                    selected_strategy_id,
                    selected_strategy_score,
                    bandit.strategy_family_bandit.total_steps,
                    strategy_keywords
                );
                let mut combined_priority_candidates = cypher_priority_candidates.clone();
                for kw in strategy_keywords {
                    if !combined_priority_candidates
                        .iter()
                        .any(|x| x.eq_ignore_ascii_case(kw))
                    {
                        combined_priority_candidates.push((*kw).to_string());
                    }
                }
                for src in [
                    &bq_audit_priorities,
                    &elite_priority_candidates,
                    &hotspot_priority_candidates,
                    &dynamic_feedback_priorities,
                ] {
                    for ec in src {
                        if !combined_priority_candidates
                            .iter()
                            .any(|x| x.eq_ignore_ascii_case(ec))
                        {
                            combined_priority_candidates.push(ec.clone());
                        }
                    }
                }
                let mut csr_ranked_keys: Vec<(&String, &f64)> = csr_hyperedge_boosts
                    .iter()
                    .filter(|(_, v)| v.is_finite() && **v > 0.0)
                    .collect();
                csr_ranked_keys.sort_by(|a, b| {
                    b.1.partial_cmp(a.1)
                        .unwrap_or(std::cmp::Ordering::Equal)
                        .then_with(|| a.0.cmp(b.0))
                });
                for (ck, _) in csr_ranked_keys.into_iter().take(8) {
                    if !combined_priority_candidates
                        .iter()
                        .any(|x| x.eq_ignore_ascii_case(ck))
                    {
                        combined_priority_candidates.push(ck.clone());
                    }
                }
                let (bv_projection, mut combined_priority_candidates) =
                    shadow_rust_controller::search_planner::SearchPlanner::prioritize_from_dual_graph(
                        &dual_graph,
                        &combined_priority_candidates,
                    );
                println!(
                    "[SearchPlanner] {} active (T1={}, T2={}, T3={}; BitVecNodes={}, BitVecEdges={}, AutoCombos={}, CypherPriority={}, EliteSteering={}, Hotspots={}, GraphFeedback={}, MarkovP_accept={:.3}, E[Steps]={:.2})",
                    tier_label, tier1_indices.len(), tier2_indices.len(), tier3_indices.len(),
                    bv_projection.node_count, bv_projection.edge_count,
                    auto_combo_candidates.len(), cypher_priority_candidates.len(), elite_priority_candidates.len(),
                    hotspot_priority_candidates.len(), dynamic_feedback_priorities.len(),
                    p_accept_from_s3, expected_steps_s0
                );
                // PKG-165 T1 (architecture plan §12.3, research direction 4):
                // deterministic Beam Search over multi-stage Producer ->
                // Propagator -> Monetizer investigation paths. Stage candidates
                // come from the real dual-graph auto-combo candidates; the
                // shared-object field is unknown for these nodes, so linking
                // relies on the real Filter-3 cross-protocol topology only.
                // Verified signals start empty (0 verified findings, no CALIB
                // prior, no solver pre-check) and are never fabricated: the
                // engine scores only gate-verified evidence
                // (search_planner::BeamStageVerifiedSignals).
                let beam_stage_candidates: Vec<
                    shadow_rust_controller::search_planner::BeamStageCandidate,
                > = auto_combo_candidates
                    .iter()
                    .flat_map(|combo| {
                        let stage =
                            |id: &str, role: shadow_rust_controller::search_planner::CausalRole| {
                                shadow_rust_controller::search_planner::BeamStageCandidate {
                                    mission_id: id.trim().to_string(),
                                    role,
                                    protocol: id
                                        .split("::")
                                        .next()
                                        .unwrap_or(id)
                                        .trim()
                                        .to_string(),
                                    defect_class: String::new(),
                                    shared_object_field: String::new(),
                                }
                            };
                        [
                            stage(
                                &combo.producer_id,
                                shadow_rust_controller::search_planner::CausalRole::Producer,
                            ),
                            stage(
                                &combo.propagator_id,
                                shadow_rust_controller::search_planner::CausalRole::Propagator,
                            ),
                            stage(
                                &combo.monetizer_id,
                                shadow_rust_controller::search_planner::CausalRole::Monetizer,
                            ),
                        ]
                    })
                    .collect();
                let beam_verified_signals: std::collections::HashMap<
                    String,
                    shadow_rust_controller::search_planner::BeamStageVerifiedSignals,
                > = std::collections::HashMap::new();
                let beam_outcome =
                    shadow_rust_controller::search_planner::SearchPlanner::beam_search_causal_mission_paths(
                        &beam_stage_candidates,
                        &beam_verified_signals,
                        8,
                        512,
                    );
                println!(
                    "[BeamSearch] status={:?} beam_width={} expansions={} completed={} invalid_links={} solver_infeasible={} nonfinite={} top_cross_protocol={}",
                    beam_outcome.status,
                    beam_outcome.beam_width,
                    beam_outcome.expansions,
                    beam_outcome.completed_paths,
                    beam_outcome.pruned_invalid_links,
                    beam_outcome.pruned_solver_infeasible,
                    beam_outcome.pruned_nonfinite_signals,
                    beam_outcome
                        .paths
                        .first()
                        .map(|p| p.cross_protocol)
                        .unwrap_or(false)
                );

                // 3. Sophia III Anti-Loop & Persisted Negative Cache Refresh (SQLite + JSON + Neo4j)
                let mission_key = format!("MISSION-{}-{}", package.replace('/', "_"), iter_count);
                if circuit_breaker.status
                    == shadow_rust_controller::scheduler::CircuitBreakerStatus::Tripped
                {
                    println!("[Sophia III] Circuit Breaker tripped; resetting stagnant branch for new target");
                    circuit_breaker.reset_for_new_target();
                }
                let persisted_fb = storage_router.load_persisted_feedback_state();

                // 4. Full-Pool Adaptive 5-Memory-Ring Selection (delegated to mission_filter.rs, honoring neo4j_ucb1 + bounded Leontief/Atlas E1 priors + GraphActionLoop boost)
                if !dry_run {
                    if let Ok(recent_receipts) = storage_router.list_recent_closed_loop_receipts(4)
                    {
                        for r in recent_receipts {
                            if r.verify_payload_sha256()
                                && matches!(
                                    r.next_decision.as_str(),
                                    "PROMOTE_E3_AND_FEED_ADJOINT"
                                        | "PRESERVE_E2_AND_SKIP_FP_PENALTY"
                                )
                                && !combined_priority_candidates
                                    .iter()
                                    .any(|x| x.eq_ignore_ascii_case(&r.target))
                            {
                                combined_priority_candidates.push(r.target);
                            }
                        }
                    }
                }
                let (mut leontief_priors, local_priors_generation) =
                    load_leontief_priors_with_data_fallback(
                        &effective_ipc_dir,
                        &storage_router.config.base_data_dir,
                        Some(shadow_rust_controller::vm_execution_bridge::LIVE_FORK_FALLBACK_CHECKPOINT),
                        None,
                    );
                // PKG-148 CR3: generation binding of the ACTUALLY loaded
                // Leontief priors (SBF/Arrow). Every source that contributes
                // to the merge registers its generation below. An auxiliary
                // Jetson export with a different content generation is
                // rejected BEFORE it can contribute; any actual mixed merge
                // still fails closed before the live reader is consulted.
                let mut loaded_leontief_generations: Vec<
                    shadow_rust_controller::scheduler_mmode::QueueGeneration,
                > = Vec::new();
                // PKG-148 CR5: a non-empty local priors source that cannot
                // prove a complete generation identity is UNBOUND - live
                // steering stays disabled for it even when the Jetson export
                // contributes its own verified generation, because the
                // merged priors would otherwise steer against an
                // unverifiable local source.
                let local_priors_unbound = !leontief_priors.is_empty()
                    && local_priors_generation
                        .as_ref()
                        .map_or(true, |generation| !generation.is_complete());
                if let Some(local_generation) = &local_priors_generation {
                    loaded_leontief_generations.push(local_generation.clone());
                }
                if let Some((j_summary, mut j_priors)) =
                    shadow_rust_controller::mission_filter::load_verified_jetson_leontief_priors(
                        &effective_ipc_dir,
                        Some(shadow_rust_controller::vm_execution_bridge::LIVE_FORK_FALLBACK_CHECKPOINT),
                    )
                {
                    let missions_rescored = dynamic_missions
                        .iter()
                        .filter(|m| {
                            shadow_rust_controller::mission_filter::match_leontief_prior_for_seed(
                                &j_priors,
                                &m.package_digest,
                                &m.target_protocol,
                            )
                            .is_some()
                        })
                        .count();
                    static LAST_JETSON_GEN: std::sync::atomic::AtomicU64 =
                        std::sync::atomic::AtomicU64::new(0);
                    if LAST_JETSON_GEN.swap(j_summary.generation, std::sync::atomic::Ordering::Relaxed)
                        != j_summary.generation
                    {
                        println!(
                            "[JetsonLeontiefReceipt] arrow_sha256={} sbf_sha256={} cp={} gen={} missions_rescored={}",
                            j_summary.arrow_sha256,
                            j_summary.sbf_sha256,
                            j_summary.checkpoint,
                            j_summary.generation,
                            missions_rescored
                        );
                    }
                    let jetson_generation =
                        shadow_rust_controller::scheduler_mmode::QueueGeneration {
                            snapshot_sha256: j_summary.snapshot_sha256.clone(),
                            checkpoint_seq: j_summary.checkpoint,
                        };
                    if shadow_rust_controller::mission_filter::jetson_generation_can_merge(
                        local_priors_generation.as_ref(),
                        &jetson_generation,
                    ) {
                        // Only a generation-compatible Jetson export may
                        // contribute to the actual prior merge and binding.
                        loaded_leontief_generations.push(jetson_generation);
                        j_priors.extend(leontief_priors);
                        leontief_priors = j_priors;
                    } else {
                        println!(
                            "[JetsonLeontiefReceipt] generation_mismatch local_snapshot={} jetson_snapshot={} cp={} - auxiliary Jetson priors excluded before merge (fail-closed source selection)",
                            local_priors_generation
                                .as_ref()
                                .map(|g| g.snapshot_sha256.as_str())
                                .unwrap_or("<none>"),
                            jetson_generation.snapshot_sha256,
                            jetson_generation.checkpoint_seq,
                        );
                    }
                }
                // PKG-148 CR3: fail-closed live Leontief-UCB1 next-assignment
                // reader on the shared STRICT SQLite WAL bus
                // (`ipc/shadow_ipc_bus.sqlite3`). Only a fully verified
                // generation whose identity exactly matches the generation of
                // the ALREADY loaded Leontief priors (SBF/Arrow) may prepend
                // its next-assignment target keys ahead of the mission
                // selection below; no JSON steering artifact and no JSON
                // priors re-read happens in the Rust steering path. This is
                // pure steering input for the existing selector - no second
                // scheduler, no oracle, arm-eligibility, reward, or E1/E2/E3
                // gate changes, and no live effect derived from file
                // existence alone.
                // CR2/CR3: the prepend alone cannot carry rank (the priority
                // list is consumed with a uniform 0.30 boost), so the same
                // verified keys are additionally handed to the actual mission
                // evaluation as separate rank-dependent live candidates with
                // complete target identity and their exact bus
                // `leontief_ucb1_assignment.rank` values (mixed-generation
                // priors fail closed before the reader is consulted).
                let mut live_ranked_candidates: Vec<
                    shadow_rust_controller::mission_filter::LeontiefUcb1LiveRankedCandidate,
                > = Vec::new();
                let live_generation = if local_priors_unbound {
                    println!(
                        "[LeontiefSparseUcb1] local leontief priors are non-empty but unbound (no complete generation identity) - live steering disabled (fail-closed)"
                    );
                    None
                } else {
                    shadow_rust_controller::mission_filter::resolve_unique_leontief_priors_generation(
                        &loaded_leontief_generations,
                    )
                };
                if !local_priors_unbound
                    && !loaded_leontief_generations.is_empty()
                    && live_generation.is_none()
                {
                    println!(
                        "[LeontiefSparseUcb1] mixed leontief priors generation ({} distinct identities) - live steering disabled (fail-closed)",
                        loaded_leontief_generations.len()
                    );
                }
                if let Some(expected_generation) = live_generation.clone() {
                    if let Some(live_assignments) = shadow_rust_controller::mission_filter::load_verified_leontief_ucb1_next_assignments(
                        &effective_ipc_dir,
                        &expected_generation,
                    ) {
                        let prepended =
                            shadow_rust_controller::mission_filter::prepend_leontief_ucb1_live_candidates(
                                &mut combined_priority_candidates,
                                &live_assignments,
                            );
                        live_ranked_candidates = live_assignments.ranked_candidates();
                        println!(
                            "[LeontiefSparseUcb1] snapshot={} cp={} candidate_count={} prepended={} effect=[sequences_differ={} improved_boosted={}/{} mean_rank_delta={:.4} exploitation={} distinct={}]",
                            live_assignments
                                .snapshot_sha256
                                .get(0..12)
                                .unwrap_or(live_assignments.snapshot_sha256.as_str()),
                            live_assignments.checkpoint_seq,
                            live_assignments.target_keys.len(),
                            prepended,
                            live_assignments.effect.sequences_differ,
                            live_assignments.effect.improved_boosted_targets,
                            live_assignments.effect.boosted_target_count,
                            live_assignments.effect.mean_boosted_rank_delta,
                            live_assignments.effect.exploitation_selections,
                            live_assignments.effect.distinct_exploitation_targets,
                        );
                    }
                }
                let mut graph_action_ctx =
                    shadow_rust_controller::mission_filter::load_graph_action_context(
                        &effective_ipc_dir,
                        Some(cached_domain_hit_counts.clone()),
                    );
                graph_action_ctx.cpg_ast_fact_counts = storage_router.cpg_ast_fact_counts_cached();
                let sel =
                    shadow_rust_controller::mission_filter::select_next_adaptive_mission_idx_with_grounding_and_live_ranks(
                        &dynamic_missions,
                        &ordered_pools,
                        iter_count,
                        last_mission_idx,
                        dry_run,
                        &persisted_fb,
                        &node_visit_counts,
                        &combined_priority_candidates,
                        DAEMON_TOOL_POLICY_VERSION,
                        Some(&neo4j_map),
                        &leontief_priors,
                        Some(&graph_action_ctx),
                        Some(&grounded_mission_keys),
                        Some(live_ranked_candidates.as_slice()),
                    );
                let mission_idx = sel.mission_idx;
                let selected_mission_score = sel.mission_score;
                let selected_mission_visits = sel.total_visits;
                let selected_mission_fb_offset = sel.fb_offset;
                let sophia_skipped = sel.sophia_skipped;
                last_mission_idx = Some(mission_idx);
                *node_visit_counts.entry(mission_idx).or_insert(0) += 1;
                let active_seed = &dynamic_missions[mission_idx];
                let matched_snapshot =
                    shadow_rust_controller::mission_filter::match_leontief_prior_for_seed_with_fn(
                        &leontief_priors,
                        active_seed,
                    )
                    .map(shadow_rust_controller::mission_filter::to_leontief_prior_snapshot)
                    .filter(|s| s.passes_five_guards());
                let mission_priority_boost =
                    lookup_csr_hyperedge_mission_boost(&csr_hyperedge_boosts, active_seed);
                let base_atlas_e1_prior = matched_snapshot
                    .as_ref()
                    .map(|s| s.bounded_e1_prior)
                    .unwrap_or_else(|| selected_mission_score.clamp(0.0, 0.195));
                let effective_atlas_e1_prior =
                    shadow_rust_controller::bandit_policy::damped_subcap_leontief_prior(
                        base_atlas_e1_prior,
                        mission_priority_boost,
                    );
                let leontief_stage_effort_x = matched_snapshot
                    .as_ref()
                    .map(|s| s.stage_effort_x)
                    .unwrap_or(0.5);
                let leontief_adjoint_y = matched_snapshot
                    .as_ref()
                    .map(|s| s.adjoint_y)
                    .unwrap_or(0.5);
                let (atlas_prior_cfg, atlas_eff_prior, atlas_pareto10) =
                    shadow_rust_controller::search_planner::SearchPlanner::evaluate_atlas_leontief_mission_prior(
                        &mission_key,
                        matched_snapshot
                            .as_ref()
                            .map(|s| s.doc_package_key.as_str())
                            .unwrap_or(&active_seed.target_protocol),
                        &active_seed.package_digest,
                        leontief_stage_effort_x,
                        leontief_adjoint_y,
                        effective_atlas_e1_prior,
                        0,
                        selected_mission_visits,
                    );
                // Live MathOperators cycle: Woodbury Rank-1 + Max-Plus + Eisenberg-Noe + Supra-DIIM
                let woodbury_ok = shadow_rust_controller::search_planner::SearchPlanner::update_leontief_resolvent_rank1(
                    &[1.0, 0.0, 0.0, 1.0],
                    2,
                    &[leontief_stage_effort_x.clamp(0.0, 0.4), 0.0],
                    &[0.0, leontief_adjoint_y.clamp(0.0, 0.4)],
                    1e-9,
                )
                .ok()
                .map(|m| m.get(1).copied().unwrap_or(0.0))
                .unwrap_or(0.0);
                let max_plus_len = shadow_rust_controller::search_planner::SearchPlanner::compute_tropical_critical_path(
                    3,
                    &[
                        (0, 1, leontief_stage_effort_x.max(0.0)),
                        (1, 2, effective_atlas_e1_prior.max(0.0)),
                    ],
                    0,
                    2,
                )
                .map(|r| r.critical_length)
                .unwrap_or(0.0);
                let eisenberg_sum: f64 = shadow_rust_controller::search_planner::SearchPlanner::compute_eisenberg_noe_clearing(
                    2,
                    &[0.0, 1.0, 0.5, 0.0],
                    &[2.0, 1.0],
                    &[10.0, 10.0],
                    1e-9,
                    200,
                )
                .map(|r| r.clearing_vector.iter().sum())
                .unwrap_or(0.0);
                let supra_diim_a = shadow_graph_projection::CsrMatrixF64 {
                    nrows: 2,
                    ncols: 2,
                    indptr: vec![0, 1, 2],
                    indices: vec![1, 0],
                    data: vec![0.2, 0.1],
                };
                let supra_diim_q0 =
                    shadow_rust_controller::search_planner::SearchPlanner::compute_supra_diim(
                        &supra_diim_a,
                        &[0.5, 0.5],
                        &[effective_atlas_e1_prior.clamp(0.0, 0.9), 0.2],
                        &[0.0, 0.0],
                        200,
                        1e-9,
                    )
                    .ok()
                    .and_then(|r| r.state.first().copied())
                    .unwrap_or(0.0);
                println!(
                    "[MathOperators] target={} hedge_w=[{:.3},{:.3},{:.3},{:.3}] woodbury_l12={:.4} max_plus={:.4} eisenberg_sum={:.2} supra_diim_q0={:.4}",
                    active_seed.target_protocol,
                    atlas_pareto10.dimensions[6],
                    atlas_pareto10.dimensions[7],
                    atlas_pareto10.dimensions[8],
                    atlas_pareto10.dimensions[9],
                    woodbury_ok,
                    max_plus_len,
                    eisenberg_sum,
                    supra_diim_q0
                );
                let mission_reachability =
                    shadow_rust_controller::mission_filter::verify_mission_entrypoint_reachability(
                        active_seed,
                    );
                println!(
                    "[CallGraphReachability] outer={} target={} vis={:?} callable={} hops={} atlas_eff_prior={:.4} sbf_e1_prior={:.4} visits={} csr_boost={:.4} doc_key={}",
                    mission_reachability.outer_entrypoint,
                    mission_reachability.target_helper_function,
                    mission_reachability.target_visibility,
                    mission_reachability.is_externally_callable,
                    mission_reachability.hop_distance,
                    atlas_eff_prior,
                    base_atlas_e1_prior,
                    selected_mission_visits,
                    mission_priority_boost,
                    atlas_prior_cfg.doc_package_key
                );

                // 4b. Target Package Resolution BEFORE SMT grounding & arm eligibility gating
                // PKG-148: target package/snapshot resolution, the Move.toml label read and
                // the explicit-package manifest probe are blocking filesystem walks; they
                // are relocated to the blocking pool. The resolved context, label and CLI
                // override decision are unchanged - only the executing thread changes.
                let mut resolved_ctx = {
                    let resolve_protocol = active_seed.target_protocol.clone();
                    let resolve_package_arg = package.clone();
                    tokio::task::spawn_blocking(move || {
                        VmExecutionBridge::resolve_target_package_and_snapshot(
                            &resolve_protocol,
                            std::path::Path::new(&resolve_package_arg),
                        )
                    })
                    .await
                    .expect("PKG-148 target package resolution blocking task failed")
                };
                let explicit_pkg = std::path::Path::new(&package);
                let explicit_pkg_label = {
                    let label_pkg = explicit_pkg.to_path_buf();
                    tokio::task::spawn_blocking(move || {
                        VmExecutionBridge::read_move_toml_package_name(&label_pkg)
                    })
                    .await
                    .ok()
                    .flatten()
                    .or_else(|| {
                        explicit_pkg
                            .file_name()
                            .and_then(|n| n.to_str())
                            .map(|s| s.to_string())
                    })
                    .unwrap_or_default()
                };
                let explicit_pkg_has_manifest =
                    VmExecutionBridge::path_is_file_async(&explicit_pkg.join("Move.toml")).await;
                let did_cli_override = should_override_context_with_cli_package_for_seed(
                    &package,
                    storage_isolated,
                    explicit_missions_file,
                    explicit_pkg_has_manifest,
                    &explicit_pkg_label,
                    &active_seed.target_protocol,
                );
                if did_cli_override {
                    resolved_ctx.package_path = explicit_pkg.to_path_buf();
                    resolved_ctx.snapshot_dir = None;
                    resolved_ctx.env_bin_path = None;
                    resolved_ctx.fuzz_meta_path = None;
                    resolved_ctx.seed_path = None;
                } else if explicit_missions_file
                    && !storage_isolated
                    && package.trim() != DEFAULT_DAEMON_PACKAGE
                {
                    eprintln!(
                        "[V03 MissionBinding] Preserving dynamic package '{}' for mission protocol '{}' instead of overriding with mismatched CLI --package '{}'",
                        resolved_ctx.package_path.display(),
                        active_seed.target_protocol,
                        explicit_pkg.display()
                    );
                }
                if !dry_run {
                    // PKG-148: the resolved-package match verification probes the package
                    // path on disk (blocking `exists`); relocate it to the blocking pool.
                    // A failed probe task surfaces as TargetUnavailable so the iteration
                    // is skipped cleanly (fail-closed) instead of running an unverified
                    // target.
                    let target_match_verification = {
                        let verify_protocol = active_seed.target_protocol.clone();
                        let verify_target_name = resolved_ctx.target_name.clone();
                        let verify_package_path = resolved_ctx.package_path.clone();
                        tokio::task::spawn_blocking(move || {
                            shadow_rust_controller::validation_gate::verify_resolved_target_package_match(
                                &verify_protocol,
                                &verify_target_name,
                                &verify_package_path,
                                did_cli_override,
                            )
                        })
                        .await
                        .unwrap_or_else(|probe_err| {
                            Err(format!(
                                "TargetUnavailable: package match verification probe failed: {probe_err}"
                            ))
                        })
                    };
                    if let Err(unavail_reason) = target_match_verification {
                        eprintln!(
                            "[TargetUnavailable] {} (iter={}) — skipping cleanly before arm selection",
                            unavail_reason, iter_count
                        );
                        if max_iters > 0 && iter_count >= max_iters {
                            println!("\n[RUST-CONTROLLER-DAEMON] Completed {} requested iterations. Terminating daemon.", iter_count);
                            break;
                        }
                        continue;
                    }
                }
                let pkg_path = resolved_ctx.package_path.as_path();

                // Lock-free-first Kuzu L2 W1..W10 structural hint lookup (fail-closed when index missing/withdrawn)
                let kuzu_lookup = kuzu_cache.lookup_w1_w10_hints(
                    &storage_router,
                    &active_seed.target_module,
                    &active_seed.target_function,
                );
                let kuzu_outcome = kuzu_lookup.outcome;
                let kuzu_source_detail = kuzu_lookup.source_detail.clone();
                let graph_source_backend =
                    shadow_rust_controller::storage_router::graph_source_backend_from_detail(
                        &kuzu_source_detail,
                    );
                println!(
                    "[GraphHints] source_backend={} policy={} source={}",
                    graph_source_backend,
                    shadow_rust_controller::storage_router::LADYBUG_FIRST_GRAPH_HINT_POLICY,
                    kuzu_source_detail
                );
                let kuzu_hints = if kuzu_outcome
                    == shadow_rust_controller::kuzu_cache::KuzuReadOutcome::IndexUnavailableFailClosed
                {
                    Vec::new()
                } else {
                    kuzu_lookup.hints
                };
                if kuzu_outcome.is_complete_index() {
                    println!(
                        "[KuzuCache] outcome={:?} hints={} source={}",
                        kuzu_outcome,
                        kuzu_hints.len(),
                        kuzu_source_detail
                    );
                } else {
                    eprintln!(
                        "[KuzuCache][FAIL_CLOSED] outcome={:?} hints={} source={}",
                        kuzu_outcome,
                        kuzu_hints.len(),
                        kuzu_source_detail
                    );
                }

                // PKG-20A: Verify Movy `output_latest/grpc_hydration_receipt.json` checkpoint & SHA-256 digest
                // against active fork checkpoint (explicit drift warning, zero silent fallback).
                if !dry_run {
                    let receipt_dir = resolved_ctx.snapshot_dir.clone().unwrap_or_else(|| {
                        shadow_rust_controller::storage_router::resolve_movy_runs_dir()
                            .join(&resolved_ctx.target_name)
                            .join("output_latest")
                    });
                    // PKG-148: the hydration-receipt dir probe moved from blocking
                    // `is_dir` to the async metadata probe (tokio::fs).
                    if VmExecutionBridge::path_is_dir_async(&receipt_dir).await {
                        let receipt_check =
                            shadow_rust_controller::storage_router::verify_grpc_hydration_receipt(
                                &receipt_dir,
                                resolved_ctx.checkpoint,
                            );
                        if let Some(ref warn) = receipt_check.drift_warning {
                            eprintln!(
                                "[HydrationReceipt][DRIFT_WARNING] target={} expected_cp={} mode={} detail={}",
                                resolved_ctx.target_name,
                                resolved_ctx.checkpoint,
                                receipt_check.source_mode,
                                warn
                            );
                        } else if let Some(ref rec) = receipt_check.receipt {
                            println!(
                                "[HydrationReceipt] target={} cp={} mode={} hydrated={}/{} digest={}.. OK",
                                resolved_ctx.target_name,
                                rec.checkpoint,
                                rec.source_mode,
                                rec.hydrated_count,
                                rec.requested_count,
                                &rec.hydration_digest_sha256[..12.min(rec.hydration_digest_sha256.len())]
                            );
                        }
                    }
                }
                dual_graph.add_protocol_edge(
                    format!(
                        "edge_{}_{}_{}",
                        active_seed.target_protocol,
                        active_seed.target_module,
                        active_seed.target_function
                    ),
                    format!(
                        "{}::{}",
                        active_seed.target_protocol, active_seed.target_module
                    ),
                    format!(
                        "{}::{}::{}",
                        active_seed.target_protocol,
                        active_seed.target_module,
                        active_seed.target_function
                    ),
                    "HAS_ENTRYPOINT",
                );
                // F-A: Never feed empty hints from an `IndexUnavailableFailClosed` state as a zero-hit OK graph lookup!
                let kuzu_dg_edges = if kuzu_outcome
                    == shadow_rust_controller::kuzu_cache::KuzuReadOutcome::IndexUnavailableFailClosed
                {
                    0
                } else {
                    dual_graph.ingest_kuzu_hints_as_protocol_edges_with_source(
                        &active_seed.target_protocol,
                        &active_seed.target_module,
                        &active_seed.target_function,
                        &kuzu_hints,
                        &active_seed.package_digest,
                        Some(kuzu_source_detail.as_str()),
                    )
                };
                let current_entrypoint = format!(
                    "{}::{}",
                    active_seed.target_module, active_seed.target_function
                );
                if let Some(pkg_diff_ev) = trigger_engine.check_package_diff(
                    &active_seed.target_protocol,
                    &active_seed.package_digest,
                    &mut dual_graph,
                ) {
                    println!("[TriggerEngine] {}", pkg_diff_ev.message);
                    if let Some((old_digest, old_eps)) =
                        prev_pkg_digests.get(&active_seed.target_protocol)
                    {
                        let new_eps = vec![current_entrypoint.clone()];
                        let upg_diff = dual_graph.diff_cross_package_upgrade(
                            &active_seed.target_protocol,
                            &format!(
                                "{}@{}",
                                active_seed.target_protocol, active_seed.package_digest
                            ),
                            old_digest,
                            &active_seed.package_digest,
                            old_eps,
                            &new_eps,
                            &[],
                            &[],
                        );
                        println!(
                            "[UpgradeDiff] protocol={} stale_edges={} missing_version_guards={} risk={:.2}",
                            active_seed.target_protocol,
                            upg_diff.stale_edges_marked,
                            upg_diff.missing_version_guards.len(),
                            upg_diff.regression_risk_score
                        );
                    }
                    seen_intake_targets.clear();
                    bandit.reset_feedback_for_new_target();
                }
                let entry = prev_pkg_digests
                    .entry(active_seed.target_protocol.clone())
                    .or_insert_with(|| (active_seed.package_digest.clone(), Vec::new()));
                entry.0 = active_seed.package_digest.clone();
                if !entry.1.iter().any(|x| x == &current_entrypoint) {
                    entry.1.push(current_entrypoint);
                }
                let s_mod = active_seed.target_module.to_lowercase();
                let s_fn = active_seed.target_function.to_lowercase();
                let matched_ring_spec = dynamic_ring_specs.iter().find(|s| {
                    s.preconditions.iter().any(|p| {
                        let pl = p.to_lowercase();
                        (pl.contains("oracle")
                            && (s_mod.contains("oracle") || s_fn.contains("price")))
                            || (pl.contains("defi")
                                && (s_fn.contains("liquidat")
                                    || s_fn.contains("borrow")
                                    || s_fn.contains("swap")))
                            || (pl.contains("shared")
                                && (s_mod.contains("pool") || s_fn.contains("flash")))
                            || (pl.contains("math")
                                && (s_fn.contains("shlw")
                                    || s_fn.contains("mul")
                                    || s_fn.contains("round")))
                    })
                });
                // PKG-148: SAT magic harvesting scans solver witness/seed JSON files
                // (blocking read_dir/read); relocate it to the blocking pool. The
                // harvested magics are identical - only the executing thread changes.
                let active_seed_magics = {
                    let magics_seed = active_seed.clone();
                    let magics_target_name = resolved_ctx.target_name.clone();
                    let magics_ipc_dir = effective_ipc_dir.clone();
                    tokio::task::spawn_blocking(move || {
                        collect_sat_magic_numbers(
                            &magics_seed,
                            &magics_target_name,
                            &magics_ipc_dir,
                        )
                    })
                    .await
                    .unwrap_or_default()
                };
                let markov_plan = invariant_synthesizer.synthesize_next_plan(
                    pkg_path,
                    active_seed,
                    &markov_policy,
                    &map_elites_archive,
                    &auto_combo_candidates,
                    &kuzu_hints,
                    &active_seed_magics,
                );
                let custom_obs_owned = {
                    let mut parts: Vec<String> = Vec::new();
                    if let Some(spec) = matched_ring_spec {
                        parts.push(spec.observation.clone());
                    } else if !markov_plan.observation.trim().is_empty() {
                        parts.push(markov_plan.observation.clone());
                    }
                    if !markov_plan.matched_template_intents.is_empty() {
                        parts.push(markov_plan.matched_template_intents.join(" ; "));
                    }
                    if !kuzu_hints.is_empty() {
                        parts.push(kuzu_hints.join("; "));
                    }
                    if parts.is_empty() {
                        None
                    } else {
                        Some(parts.join(" && "))
                    }
                };
                let (mut active_spec, mut compiled_artifacts, mut grounded_smt_plan) =
                    shadow_rust_controller::generated_invariants::synthesize_dynamic_property_spec_for_package(
                        active_seed,
                        custom_obs_owned.as_deref(),
                        Some(pkg_path),
                        &kuzu_hints,
                        &active_seed_magics,
                    );
                if !grounded_smt_plan.is_grounded() {
                    if let Some(canon) =
                        shadow_rust_controller::mission_filter::resolve_canonical_17_protocol_grounding(
                            &active_seed.target_protocol,
                            &effective_ipc_dir,
                            &storage_router.config.base_data_dir,
                        )
                    {
                        let mut canon_seed = active_seed.clone();
                        if shadow_rust_controller::validation_gate::normalize_sui_address(&canon_seed.package_digest)
                            .is_none()
                        {
                            canon_seed.package_digest = canon.package_digest.clone();
                        }
                        if canon_seed.checkpoint == 0 {
                            canon_seed.checkpoint = canon.checkpoint;
                        }
                        canon_seed.target_module = canon.module_name.clone();
                        canon_seed.target_function = canon.function_name.clone();
                        let (c_spec, c_art, c_plan) =
                            shadow_rust_controller::generated_invariants::synthesize_dynamic_property_spec_for_package(
                                &canon_seed,
                                custom_obs_owned.as_deref(),
                                Some(pkg_path),
                                &kuzu_hints,
                                &active_seed_magics,
                            );
                        if c_plan.is_grounded() {
                            active_spec = c_spec;
                            compiled_artifacts = c_art;
                            grounded_smt_plan = c_plan;
                            active_spec.preconditions.push(format!(
                                "canonical_17_grounding:{}::{}::{}({})",
                                canon.canonical_key,
                                canon.module_name,
                                canon.function_name,
                                canon.source_origin
                            ));
                        }
                    }
                }
                active_spec
                    .preconditions
                    .push(format!("graph_source_backend:{}", graph_source_backend));
                active_spec.preconditions.push(format!(
                    "graph_hint_policy:{}",
                    shadow_rust_controller::storage_router::LADYBUG_FIRST_GRAPH_HINT_POLICY
                ));
                if let Some(spec) = matched_ring_spec {
                    active_spec.intent =
                        format!("{} | Local Ring Spec: {}", active_spec.intent, spec.intent);
                    active_spec.preconditions.extend(spec.preconditions.clone());
                }
                active_spec
                    .preconditions
                    .push(format!("markov_archetype:{}", markov_plan.archetype_id));
                if let Some(ref combo_ref) = markov_plan.steered_by_auto_combo {
                    active_spec
                        .preconditions
                        .push(format!("auto_combo:{}", combo_ref));
                }
                for pid in &markov_plan.matched_domain_pattern_ids {
                    active_spec
                        .preconditions
                        .push(format!("domain_pattern:{}", pid));
                }
                for tid in &markov_plan.matched_template_ids {
                    active_spec
                        .preconditions
                        .push(format!("group2_template:{}", tid));
                }
                for cid in &markov_plan.matched_calibration_ids {
                    active_spec
                        .preconditions
                        .push(format!("group3_calibration:{}", cid));
                }
                for m796 in &markov_plan.matched_796_combo_ids {
                    active_spec
                        .preconditions
                        .push(format!("mission_796:{}", m796));
                }
                for kt in &markov_plan.kuzu_mapped_templates {
                    active_spec
                        .preconditions
                        .push(format!("kuzu_w_template:{}", kt));
                }
                for cid in &markov_plan.matched_coupling_ids {
                    active_spec.preconditions.push(format!("coupling:{}", cid));
                }
                for gp in &markov_plan.matched_graphnosis_props {
                    active_spec.preconditions.push(format!("graphnosis:{}", gp));
                }
                for sid in &markov_plan.matched_seed_ids {
                    active_spec
                        .preconditions
                        .push(format!("seed_invariant:{}", sid));
                }
                for vid in &markov_plan.matched_verification_rule_ids {
                    active_spec
                        .preconditions
                        .push(format!("verification_rule:{}", vid));
                }
                active_spec.preconditions.extend(kuzu_hints.clone());

                // PKG-58: Live Closed-Loop Recombiner driven by `strategy_pivots.jsonl`,
                // `sheaf_tension_hotspots.json`, and `falsified_recombinations.json` in `effective_ipc_dir`.
                let live_recombined_outcome = apply_live_recombination_step(
                    &effective_ipc_dir,
                    pkg_path,
                    &resolved_ctx.target_name,
                    active_seed,
                    &mut invariant_synthesizer,
                    &kuzu_hints,
                    &active_seed_magics,
                    &mut active_spec,
                    &mut compiled_artifacts,
                    &mut grounded_smt_plan,
                    dry_run,
                );
                let active_recombination_slug = live_recombined_outcome
                    .as_ref()
                    .map(|(plan, _)| plan.recombination_slug.clone());

                let (_prop_spec_model, _compiled_backend_bundle) =
                    shadow_rust_controller::search_planner::SearchPlanner::compile_mission_property_bundle(
                        &compiled_artifacts.property_id,
                        &active_spec.intent,
                        &active_spec.observation,
                        &active_seed.target_version,
                    );

                let mut emitted_movy_oracle_path: Option<std::path::PathBuf> = None;
                if let Some((ref recomb_plan, ref emitted_pair)) = live_recombined_outcome {
                    if let Some((ref slug_oracle_path, ref active_oracle_path)) = emitted_pair {
                        std::env::set_var("SHADOW_IPC_DIR", effective_ipc_dir.as_os_str());
                        emitted_movy_oracle_path = Some(slug_oracle_path.clone());
                        println!(
                            "[LiveRecombiner] target={} slug={} tier={} iface={} tension={:.3} adjoint={:.3} skipped_falsified={} smt_grounded={} slug_oracle={} active_oracle={}",
                            resolved_ctx.target_name,
                            recomb_plan.recombination_slug,
                            recomb_plan.tier,
                            recomb_plan.selected_interface,
                            recomb_plan.sheaf_tension_score,
                            recomb_plan.adjoint_sensitivity,
                            recomb_plan.skipped_falsified_count,
                            recomb_plan.smt_plan.is_grounded(),
                            slug_oracle_path.display(),
                            active_oracle_path.display()
                        );
                    } else {
                        println!(
                            "[LiveRecombiner] target={} slug={} tier={} iface={} tension={:.3} adjoint={:.3} skipped_falsified={} smt_grounded={} (dry_run={})",
                            resolved_ctx.target_name,
                            recomb_plan.recombination_slug,
                            recomb_plan.tier,
                            recomb_plan.selected_interface,
                            recomb_plan.sheaf_tension_score,
                            recomb_plan.adjoint_sensitivity,
                            recomb_plan.skipped_falsified_count,
                            recomb_plan.smt_plan.is_grounded(),
                            dry_run
                        );
                    }
                } else if !dry_run {
                    if let Some(ref oracle_move_src) = markov_plan.custom_movy_oracle_move {
                        let oracle_dir = effective_ipc_dir.join("oracles");
                        if tokio::fs::create_dir_all(&oracle_dir).await.is_ok() {
                            let target_oracle_path = oracle_dir.join(format!(
                                "shadow_oracle_{}.move",
                                sanitize_seed_tag(&resolved_ctx.target_name)
                            ));
                            let tmp_oracle_path = oracle_dir.join(format!(
                                ".shadow_oracle_{}.{}.tmp",
                                sanitize_seed_tag(&resolved_ctx.target_name),
                                std::process::id()
                            ));
                            if tokio::fs::write(&tmp_oracle_path, oracle_move_src)
                                .await
                                .is_ok()
                                && tokio::fs::rename(&tmp_oracle_path, &target_oracle_path)
                                    .await
                                    .is_ok()
                            {
                                std::env::set_var("SHADOW_IPC_DIR", effective_ipc_dir.as_os_str());
                                emitted_movy_oracle_path = Some(target_oracle_path);
                            }
                        }
                    }
                    if let Some(ref stateful_src) = markov_plan.stateful_movy_harness_move {
                        let oracle_dir = effective_ipc_dir.join("oracles");
                        if tokio::fs::create_dir_all(&oracle_dir).await.is_ok() {
                            let tag = sanitize_seed_tag(&resolved_ctx.target_name);
                            let dst =
                                oracle_dir.join(format!("shadow_stateful_oracle_{}.move", tag));
                            let tmp = oracle_dir.join(format!(
                                ".shadow_stateful_oracle_{}.{}.tmp",
                                tag,
                                std::process::id()
                            ));
                            if tokio::fs::write(&tmp, stateful_src).await.is_ok() {
                                let _ = tokio::fs::rename(&tmp, &dst).await;
                            }
                        }
                    }
                    if let Some(ref spec_prove_src) = markov_plan.move2024_spec_prove_module {
                        let spec_dir = effective_ipc_dir.join("specs");
                        if tokio::fs::create_dir_all(&spec_dir).await.is_ok() {
                            let tag = sanitize_seed_tag(&resolved_ctx.target_name);
                            let dst = spec_dir.join(format!("spec_prove_{}.move", tag));
                            let tmp = spec_dir.join(format!(
                                ".spec_prove_{}.{}.tmp",
                                tag,
                                std::process::id()
                            ));
                            if tokio::fs::write(&tmp, spec_prove_src).await.is_ok() {
                                let _ = tokio::fs::rename(&tmp, &dst).await;
                            }
                        }
                    }
                }
                println!(
                    "[DomainKnowledge] target={} patterns={:?} g1_hits={} g2_templates={:?} g3_calib={:?} m796={:?} kuzu_w_tmpls={:?} rec_arm={:?} sources={:?} seeds={:?} couplings={:?} partners={:?} graphnosis={:?} kuzu_dg_edges={} movy_oracle={}",
                    markov_plan.target_qualified,
                    markov_plan.matched_domain_pattern_ids,
                    markov_plan.matched_group1_count,
                    markov_plan.matched_template_ids,
                    markov_plan.matched_calibration_ids,
                    markov_plan.matched_796_combo_ids,
                    markov_plan.kuzu_mapped_templates,
                    markov_plan.recommended_bandit_arm,
                    markov_plan.matched_source_names,
                    markov_plan.matched_seed_ids,
                    markov_plan.matched_coupling_ids,
                    markov_plan.matched_coupling_partners,
                    markov_plan.matched_graphnosis_props,
                    kuzu_dg_edges,
                    emitted_movy_oracle_path
                        .as_ref()
                        .map(|p| p.display().to_string())
                        .unwrap_or_else(|| "none".to_string())
                );
                let active_domain_hits = markov_plan.matched_domain_pattern_ids.len()
                    + markov_plan.matched_group1_count
                    + markov_plan.matched_coupling_ids.len();
                let active_graph_breakdown =
                    shadow_rust_controller::mission_filter::compute_graph_action_boost(
                        &graph_action_ctx,
                        active_seed,
                        selected_mission_visits,
                        Some(active_domain_hits),
                    );
                println!(
                    "{}",
                    shadow_rust_controller::mission_filter::format_graph_action_loop_log(
                        active_seed,
                        base_atlas_e1_prior,
                        &active_graph_breakdown,
                    )
                );

                let has_grounded_smt = grounded_smt_plan.is_grounded()
                    && !is_ungrounded_free_var_smt(&compiled_artifacts.smtlib2_qf_bv256_theorem);
                if !dry_run && has_grounded_smt {
                    // PKG-148: grounded SMT2 queue staging writes real files (create_dir_all
                    // + atomic rename); relocate it to the blocking pool. Staged file names
                    // and contents are unchanged.
                    let smt_queue_ipc_dir = effective_ipc_dir.clone();
                    let smt_queue_target = resolved_ctx.target_name.clone();
                    let smt_queue_property = compiled_artifacts.property_id.clone();
                    let smt_queue_theorem = compiled_artifacts.smtlib2_qf_bv256_theorem.clone();
                    let _ = tokio::task::spawn_blocking(move || {
                        stage_grounded_smt2_to_ipc_queue(
                            &smt_queue_ipc_dir,
                            &smt_queue_target,
                            &smt_queue_property,
                            &smt_queue_theorem,
                            storage_isolated,
                        )
                    })
                    .await;
                }
                let mut missing_semantic_refs = Vec::new();
                if matched_ring_spec.is_none() {
                    missing_semantic_refs.push(format!(
                        "ring_spec:{}::{}",
                        active_seed.target_protocol, active_seed.target_module
                    ));
                }
                if kuzu_hints.is_empty() {
                    missing_semantic_refs.push(format!(
                        "kuzu_cpg:{}::{}",
                        active_seed.target_module, active_seed.target_function
                    ));
                }
                if !has_grounded_smt {
                    missing_semantic_refs
                        .push(format!("grounded_smt:{}", compiled_artifacts.property_id));
                }
                if let Some(gap_ev) = trigger_engine
                    .check_search_gap(&active_seed.target_protocol, &missing_semantic_refs)
                {
                    let ai_packet = trigger_engine.build_minimal_ai_context_packet(
                        "SEMANTIC_SPEC_SYNTHESIS",
                        format!(
                            "{}::{}::{}",
                            active_seed.target_protocol,
                            active_seed.target_module,
                            active_seed.target_function
                        ),
                        kuzu_hints.clone(),
                        Some(active_spec.clone()),
                        vec![
                            format!("sophia_skipped={}", sophia_skipped),
                            format!("target_visits={}", selected_mission_visits),
                            format!("fb_offset={:.4}", selected_mission_fb_offset),
                            format!("markov_p_accept_s3={:.4}", p_accept_from_s3),
                        ],
                        "PropertySpecJSON",
                    );
                    if !dry_run && tokio::fs::create_dir_all(&effective_ipc_dir).await.is_ok() {
                        let canonical_pkt = ai_packet.to_canonical_context_packet();
                        if let Ok(raw_pkt) = serde_json::to_string_pretty(&canonical_pkt) {
                            let _ = tokio::fs::write(
                                effective_ipc_dir.join("minimal_ai_context_packet.json"),
                                raw_pkt,
                            )
                            .await;
                        }
                    }
                    println!(
                        "[TriggerEngine] {} -> MinimalAiContextPacket (~{} tokens)",
                        gap_ev.message,
                        ai_packet.estimate_tokens()
                    );
                    if !dry_run && stag_trigger.is_some() {
                        let enabled = std::env::var("SHADOW_STAGNATION_SOL_OPT_IN")
                            .ok()
                            .as_deref()
                            == Some("1");
                        let hint = stagnant_invariant_template_hint(
                            &ai_packet,
                            stag_trigger.is_some(),
                            0,
                            enabled,
                            std::time::Duration::from_secs(3),
                            &shadow_model_router::OpenClawSolBridge::default(),
                        );
                        if let Some(hint) = hint {
                            // Advisory only: feed a validated template to the next audit-priority cycle,
                            // never classify model output as a verified invariant or oracle reading.
                            if let Some(template) = hint["invariant_template"].as_str() {
                                dynamic_feedback_priorities.push(template.to_string());
                                dynamic_feedback_priorities.truncate(16);
                            }
                            println!("[StagnationSol] bounded defensive template hint accepted (unverified)");
                        } else {
                            println!("[StagnationSol] offline/disabled/invalid: deterministic existing PropertySpec retained");
                        }
                    }
                }
                println!(
                    "[PropertySpec] Synthesized {} (archetype={}, grounded_smt={}, sophia_skipped={}, local_ring_spec_matched={}, kuzu_w_hints={}, preconditions={})",
                    compiled_artifacts.property_id,
                    markov_plan.archetype_id,
                    has_grounded_smt,
                    sophia_skipped,
                    matched_ring_spec.is_some(),
                    kuzu_hints.len(),
                    active_spec.preconditions.len()
                );

                // 5. Contextual UCB1 Bandit Selection with §12.6 Adaptive Eligibility Mask + AdapterHealth + 15% Reserve
                let pred_label =
                    shadow_rust_controller::search_space_4d::format_defect_triple_label(
                        active_seed.defect_triple_id,
                    );
                let lower_proto = active_seed.target_protocol.to_lowercase();
                let lower_mod = active_seed.target_module.to_lowercase();
                let lower_fn = active_seed.target_function.to_lowercase();
                let has_shared_objects = lower_mod.contains("pool")
                    || lower_proto.contains("cetus")
                    || lower_proto.contains("navi")
                    || lower_proto.contains("deepbook");
                let ipc_movy_control = if dry_run {
                    None
                } else {
                    let bus_path = storage_router.effective_ipc_bus_db_path();
                    let target_name = resolved_ctx.target_name.clone();
                    let package_digest = active_seed.package_digest.clone();
                    let checkpoint = resolved_ctx.checkpoint;
                    match tokio::task::spawn_blocking(move || {
                        read_ipc_movy_control(&bus_path, &target_name, &package_digest, checkpoint)
                    })
                    .await
                    {
                        Ok(Ok(control)) => {
                            if let Some(ref row) = control {
                                println!(
                                    "[ControlChannel] reader=ipc_movy_control target={} checkpoint={} privilege={} include_functions={} updated_at_ms={}",
                                    row.target_name,
                                    row.checkpoint,
                                    row.privilege_functions.len(),
                                    row.include_functions.len(),
                                    row.updated_at_ms
                                );
                            }
                            control
                        }
                        Ok(Err(error)) => {
                            eprintln!("[ControlChannel][FAIL_CLOSED] {}", error);
                            None
                        }
                        Err(error) => {
                            eprintln!("[ControlChannel][FAIL_CLOSED] reader task: {}", error);
                            None
                        }
                    }
                };
                let legacy_existing_ctrl_doc = tokio::fs::read_to_string(
                    effective_ipc_dir
                        .join(format!("movy_control_{}.json", resolved_ctx.target_name)),
                )
                .await
                .ok()
                .and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok());
                let existing_ctrl_doc = ipc_movy_control
                    .as_ref()
                    .map(|control| {
                        control.merge_into_legacy_control_json(legacy_existing_ctrl_doc.clone())
                    })
                    .or(legacy_existing_ctrl_doc);
                let pyth_telemetry = shadow_rust_controller::storage_router::PythFeedTelemetry::resolve_from_ipc_or_env(
                    &effective_ipc_dir,
                    existing_ctrl_doc.as_ref(),
                    resolved_ctx.checkpoint,
                );
                let pyth_price_usable = pyth_telemetry.is_price_usable();
                println!(
                    "[PythTelemetry] target={} status={} usable={} feeds={} freshness_epoch_ms={} vaa_verified={}",
                    resolved_ctx.target_name,
                    pyth_telemetry.status,
                    pyth_price_usable,
                    pyth_telemetry.feed_ids.len(),
                    pyth_telemetry.freshness_epoch_ms,
                    pyth_telemetry.vaa_verified
                );
                // PKG-20A: Placeholder / AUTH_REQUIRED_401 / unverified Pyth prices MUST NEVER
                // count as an active oracle feed in UCB1 selection or planning!
                let has_oracle_feed = pyth_price_usable
                    && (lower_mod.contains("oracle")
                        || lower_fn.contains("price")
                        || pred_label.contains("ORACLE_")
                        || active_seed.ptb_commands.iter().any(|c| c.contains("pyth")));
                let cpg_path_is_pool_drain = lower_fn.contains("swap")
                    || lower_fn.contains("liquidat")
                    || lower_fn.contains("borrow")
                    || lower_fn.contains("flash")
                    || pred_label.contains("FLASH_")
                    || pred_label.contains("LIQ_");

                // PKG-148: the review-documented blocking companion-spec/prover path
                // probes (Move.toml manifest probe, on-disk companion spec discovery,
                // target Move source + signature scan) previously ran directly on the
                // async runtime inside `async fn main`. They are pure read-only discovery
                // walks, so they are relocated to the blocking pool. Probe results - and
                // therefore arm eligibility, oracles and verdicts - stay byte-identical;
                // only the executing thread changes. A failed probe task degrades
                // fail-closed to "no manifest / no companion spec", the same
                // conservative state as a missing target package.
                let (has_target_move_toml, has_companion_spec) = {
                    let probe_pkg_path = pkg_path.to_path_buf();
                    let probe_target_name = resolved_ctx.target_name.clone();
                    let probe_protocol = active_seed.target_protocol.clone();
                    let probe_module = active_seed.target_module.clone();
                    let probe_function = active_seed.target_function.clone();
                    tokio::task::spawn_blocking(move || {
                        let has_target_move_toml = probe_pkg_path.join("Move.toml").is_file();
                        let has_companion_spec = has_target_move_toml
                            && (VmExecutionBridge::resolve_disk_companion_spec_dir(
                                &probe_pkg_path,
                                &probe_target_name,
                                &probe_protocol,
                            )
                            .is_some()
                                || shadow_rust_controller::invariant_synthesizer::find_target_move_source(
                                    &probe_pkg_path,
                                    &probe_module,
                                    &probe_function,
                                )
                                .and_then(|(_, src)| {
                                    shadow_rust_controller::invariant_synthesizer::extract_move_function_signature(
                                        &src,
                                        &probe_function,
                                    )
                                })
                                .is_some());
                        (has_target_move_toml, has_companion_spec)
                    })
                    .await
                    .unwrap_or((false, false))
                };
                let has_live_fork = !dry_run
                    && ParallaxForkRunner::probe_endpoint_reachability(
                        &resolved_ctx.parallax_rpc,
                        150,
                    );
                let mut eligible_arms =
                    shadow_rust_controller::bandit_policy::build_arm_eligibility_mask(
                        has_grounded_smt,
                        has_target_move_toml,
                        has_companion_spec,
                        has_live_fork,
                        &bandit.adapter_health,
                        bandit.total_steps,
                    );
                let controller_fuzz_allowed = controller_movy_fuzz_allowed_here();
                mask_controller_movy_fuzz_arm(
                    &mut eligible_arms,
                    &mut None,
                    controller_fuzz_allowed,
                );
                let is_admin_setup_target =
                    shadow_rust_controller::mission_filter::is_admin_or_setup_non_defi_target(
                        &active_seed.target_protocol,
                        &active_seed.target_module,
                        &active_seed.target_function,
                    );
                let graph_recommended_arm: Option<&str> =
                    if markov_plan.recommended_bandit_arm.is_some() {
                        markov_plan.recommended_bandit_arm.as_deref()
                    } else if active_graph_breakdown.attack_path > 0.0
                        || active_graph_breakdown.knn > 0.0
                    {
                        Some("Movy_Fuzzer")
                    } else if active_graph_breakdown.knowdit_flags > 0 {
                        if has_companion_spec {
                            Some("Sui_Move_Prover")
                        } else {
                            Some("Movy_Fuzzer")
                        }
                    } else {
                        None
                    };
                let effective_arm_bonus =
                    markov_plan.score_bonus + active_graph_breakdown.graph_action_boost;
                let mut catalog_prior = shadow_rust_controller::bandit_policy::catalog_arm_prior(
                    graph_recommended_arm,
                    effective_arm_bonus,
                    &markov_plan.matched_domain_pattern_ids,
                );
                mask_controller_movy_fuzz_arm(
                    &mut eligible_arms,
                    &mut catalog_prior,
                    controller_fuzz_allowed,
                );
                if let Some((leo_arm, leo_bonus)) =
                    shadow_rust_controller::bandit_policy::snapshot_grounded_leontief_arm_prior(
                        matched_snapshot
                            .as_ref()
                            .map(|s| (s.stage_effort_x, s.adjoint_y)),
                        &atlas_pareto10.dimensions,
                        has_grounded_smt,
                        has_companion_spec,
                        has_live_fork,
                        is_admin_setup_target,
                    )
                {
                    let should_apply = match catalog_prior {
                        None => true,
                        Some((_, existing_bonus)) => leo_bonus > existing_bonus,
                    };
                    if should_apply && (controller_fuzz_allowed || leo_arm != ToolArm::MovyFuzzer) {
                        catalog_prior = Some((leo_arm, leo_bonus));
                    }
                }
                shadow_rust_controller::bandit_policy::apply_invariant_guardrails_to_mask_and_prior(
                    &mut eligible_arms,
                    &mut catalog_prior,
                    has_grounded_smt,
                    has_companion_spec,
                    is_admin_setup_target,
                );
                mask_controller_movy_fuzz_arm(
                    &mut eligible_arms,
                    &mut catalog_prior,
                    controller_fuzz_allowed,
                );
                // PKG-162 R4: typed dual-VM role contract applied BEFORE selection - VM1
                // azure_primary_multirole keeps ONLY Movy arms, VM2 azure_heavy_verifier
                // drops ALL Movy arms (ZERO ALL Movy incl. one-shots); unknown/unset roles
                // stay unmanaged (no silent default onto either VM).
                mask_controller_arms_for_node_role(
                    controller_node_role_string().as_deref(),
                    &mut eligible_arms,
                    &mut catalog_prior,
                );
                let (mut selected_arm, mut is_exploration, mut selected_arm_score) =
                    match select_arm_with_catalog_prior_typed(
                        &mut bandit,
                        &pred_label,
                        has_shared_objects,
                        has_oracle_feed,
                        cpg_path_is_pool_drain,
                        &eligible_arms,
                        catalog_prior,
                    ) {
                        ArmSelectionOutcome::Selected {
                            arm,
                            is_exploration,
                            score,
                        } => (arm, is_exploration, score),
                        ArmSelectionOutcome::SkippedClosedEligibility {
                            eligible_arms: eligible_count,
                            base_available_arms,
                        } => {
                            // PKG-162 R4: closed eligibility stays closed - typed Skip of
                            // this dispatch round (no base_available reopen, no panic).
                            println!(
                                "[SchedulerRoleSkip] step={} closed_eligibility eligible={} \
                                 base_available={} - no tool dispatch this round (PKG-162 R4)",
                                iter_count, eligible_count, base_available_arms
                            );
                            // PKG-163 REVIEW FIX (cooldown deadlock): a closed round
                            // performs no dispatch, so step-counted transient cooldowns
                            // would never expire (permanent no-dispatch when both Movy
                            // arms cool down on the Movy-only role). Tick every
                            // non-permanent cooldown one step toward expiry; permanent
                            // unavailability still requires an explicit successful probe.
                            let ticked_cooldowns =
                                tick_closed_round_transient_cooldowns(&mut bandit);
                            if ticked_cooldowns > 0 {
                                println!(
                                    "[SchedulerRoleSkip] step={} ticked {} transient \
                                     cooldown(s) toward expiry (PKG-163)",
                                    iter_count, ticked_cooldowns
                                );
                            }
                            if max_iters > 0 && iter_count >= max_iters {
                                println!("\n[RUST-CONTROLLER-DAEMON] Completed {} requested iterations. Terminating daemon.", iter_count);
                                break;
                            }
                            // PKG-162 R4 (native validation): loop pacing on skip rounds -
                            // mirror the loop-bottom sleep policy so a persistently closed
                            // eligibility can never spin the daemon without pacing.
                            let skip_sleep_secs = if max_iters > 0 {
                                poll_interval_secs.min(2)
                            } else {
                                poll_interval_secs
                            };
                            tokio::time::sleep(tokio::time::Duration::from_secs(skip_sleep_secs))
                                .await;
                            continue;
                        }
                    };
                // PKG-21A: Real `shadow-scheduler` (`discounted_arm_states`) readback & tie-breaker
                // so discounted arm states actively inform the next arm decision (never write-only!).
                let (tb_arm, tb_disc_score, tb_switched) = apply_discounted_arm_tie_breaker(
                    selected_arm,
                    selected_arm_score,
                    is_exploration,
                    &eligible_arms,
                    &discounted_arm_states,
                    &bandit,
                );
                if tb_switched && tb_arm != selected_arm {
                    let orig_arm = selected_arm;
                    let _ = bandit.cancel_pending_selections(orig_arm);
                    let mut single_mask = std::collections::HashSet::new();
                    single_mask.insert(tb_arm);
                    // PKG-162 R4: the tie-break re-selection uses the typed API too - a
                    // closed single-arm mask keeps the PRIMARY selection instead of
                    // reopening anything.
                    match select_arm_with_catalog_prior_typed(
                        &mut bandit,
                        &pred_label,
                        has_shared_objects,
                        has_oracle_feed,
                        cpg_path_is_pool_drain,
                        &single_mask,
                        catalog_prior,
                    ) {
                        ArmSelectionOutcome::Selected {
                            arm,
                            is_exploration: re_exploration,
                            score: re_score,
                        } => {
                            selected_arm = arm;
                            is_exploration = re_exploration;
                            selected_arm_score = re_score;
                        }
                        ArmSelectionOutcome::SkippedClosedEligibility { .. } => {}
                    }
                    println!(
                        "[DiscountedSchedulerReadback] tie_break_override={} -> {} (discounted_score={:.4})",
                        orig_arm.name(),
                        selected_arm.name(),
                        tb_disc_score
                    );
                } else if tb_disc_score.is_finite() {
                    println!(
                        "[DiscountedSchedulerReadback] arm={} discounted_score={:.4} tracked_arms={}",
                        selected_arm.name(),
                        tb_disc_score,
                        discounted_arm_states.len()
                    );
                }
                let active_arm_penalty = bandit
                    .cognee_penalty_offset
                    .get(&selected_arm)
                    .copied()
                    .unwrap_or(0.0);
                let arm_cap_profile = selected_arm.capability_profile();
                println!(
                    "[CapabilityRegistry] arm={} framework={:?} solver_family={} reliability={:.2} timeout={}s",
                    selected_arm.name(),
                    arm_cap_profile.framework,
                    arm_cap_profile.solver_family,
                    arm_cap_profile.reliability_score,
                    arm_cap_profile.timeout_secs
                );
                println!(
                    "[MissionSelection] step={} mission_idx={} mission_target={}::{}::{} (DT_{:04}) mission_score={:.4} (total_visits={}, fb_offset={:.4}, sophia_skipped={}, grounded_smt_capable={}, admin_setup_filtered={}) | selected_arm={} (eligible={}) arm_score={:.4} (cognee_penalty={:.4}, hydrated_fb={}, exploration={})",
                    iter_count,
                    mission_idx,
                    active_seed.target_protocol,
                    active_seed.target_module,
                    active_seed.target_function,
                    active_seed.defect_triple_id,
                    selected_mission_score,
                    selected_mission_visits,
                    selected_mission_fb_offset,
                    sophia_skipped,
                    sel.grounded_smt_capable,
                    sel.admin_setup_filtered,
                    selected_arm.name(),
                    eligible_arms.len(),
                    selected_arm_score,
                    active_arm_penalty,
                    cognee_synced,
                    is_exploration
                );
                println!(
                    "[UCB1 Scheduler] Contextual arm: {} (predicate={}, cognee_synced={}, Reserve: {}, share={:.2}%)",
                    selected_arm.name(),
                    pred_label,
                    cognee_synced,
                    is_exploration,
                    if bandit.total_steps > 0 { (bandit.reserve_pulls as f64 / bandit.total_steps as f64) * 100.0 } else { 0.0 }
                );

                let mut markov_machine =
                    shadow_rust_controller::scheduler_mmode::MarkovCampaignMachine::new(
                        &mission_key,
                    );
                let _ = markov_machine
                    .transition(shadow_rust_controller::scheduler_mmode::CampaignState::S1Mapped);
                markov_policy.record_transition(0, 1);
                let _ = markov_machine.transition(
                    shadow_rust_controller::scheduler_mmode::CampaignState::S2PropertySynthesized,
                );
                markov_policy.record_transition(1, 2);
                let _ = markov_machine.transition(
                    shadow_rust_controller::scheduler_mmode::CampaignState::S3MultiToolRunning,
                );
                markov_policy.record_transition(2, 3);

                // 6. Movy IPC Control Emission & Real Framework Execution via VmExecutionBridge
                let pkg_selector_ref = VmExecutionBridge::read_move_toml_package_name(pkg_path)
                    .or_else(|| {
                        let d = active_seed.package_digest.trim();
                        if d.starts_with("0x") && d[2..].chars().all(|c| c.is_ascii_hexdigit()) {
                            Some(d.to_string())
                        } else {
                            None
                        }
                    });
                let mut priv_candidates = Vec::new();
                if let Some(ref pkg_ref) = pkg_selector_ref {
                    priv_candidates.push(format!(
                        "{}::{}::{}/1000",
                        pkg_ref, active_seed.target_module, active_seed.target_function
                    ));
                }
                priv_candidates.push(format!(
                    "{}::{}",
                    active_seed.target_module, active_seed.target_function
                ));
                priv_candidates.push(active_seed.target_function.clone());
                if let Some(ref control) = ipc_movy_control {
                    for selector in control
                        .privilege_functions
                        .iter()
                        .chain(control.include_functions.iter())
                    {
                        if !priv_candidates.iter().any(|existing| existing == selector) {
                            priv_candidates.push(selector.clone());
                        }
                    }
                }

                let flash_venue_opt = map_protocol_to_flash_venue(&active_seed.target_protocol);
                if let Some(venue) = flash_venue_opt.clone() {
                    let flash_hook =
                        movy_adapter_flash::FlashBracketHook::get_venue_hook(venue.clone());
                    let inner_step = movy_adapter_flash::FlashPtbStep {
                        step_index: 1,
                        package_id: active_seed.package_digest.clone(),
                        module_name: active_seed.target_module.clone(),
                        function_name: active_seed.target_function.clone(),
                        arguments: vec![flash_hook.shared_pool_id.clone()],
                    };
                    let (borrow_step, _inners, repay_step) =
                        movy_adapter_flash::FlashWrapper::build_bracket(
                            venue,
                            1_000_000_000,
                            vec![inner_step],
                        );
                    let receipt_ref = repay_step
                        .arguments
                        .get(1)
                        .map(|s| s.as_str())
                        .unwrap_or("");
                    if let Err(reason) =
                        movy_adapter_flash::FlashWrapper::verify_sui_fuzz_flash_patch(
                            &flash_hook,
                            borrow_step.step_index,
                            repay_step.step_index,
                            receipt_ref,
                        )
                    {
                        eprintln!(
                            "[FlashBracket] {} rejected: {}",
                            active_seed.target_protocol, reason
                        );
                    } else {
                        if let Some(ref pkg_ref) = pkg_selector_ref {
                            priv_candidates
                                .push(format!("{}::{}/850", pkg_ref, flash_hook.borrow_fn));
                            priv_candidates
                                .push(format!("{}::{}/850", pkg_ref, flash_hook.repay_fn));
                        }
                        priv_candidates.push(flash_hook.borrow_fn.clone());
                        priv_candidates.push(flash_hook.repay_fn.clone());
                        println!(
                            "[FlashBracket] Venue={:?} pool={} borrow={} repay={}",
                            flash_hook.venue,
                            flash_hook.shared_pool_id,
                            flash_hook.borrow_fn,
                            flash_hook.repay_fn
                        );
                    }
                } else {
                    println!(
                        "[FlashBracket] Venue=None (non-flash target protocol={})",
                        active_seed.target_protocol
                    );
                }

                // PKG-148: Gate-A shared-object validation walks the checkpoint
                // shared-objects tree (blocking read_dir + staging writes); relocate it
                // to the blocking pool. Validation results and staged objects are
                // unchanged.
                let gate_a_summary = {
                    let gate_a_protocol = active_seed.target_protocol.clone();
                    let gate_a_target = resolved_ctx.target_name.clone();
                    let gate_a_ipc_dir = effective_ipc_dir.clone();
                    tokio::task::spawn_blocking(move || {
                        validate_and_stage_gate_a_objects(
                            &gate_a_protocol,
                            &gate_a_target,
                            &gate_a_ipc_dir,
                        )
                    })
                    .await
                    .unwrap_or_default()
                };
                println!(
                    "[Gate-A DOF] target={} validated={} rejected={} objects_json={} checkpoint_root={}",
                    resolved_ctx.target_name,
                    gate_a_summary.validated_count,
                    gate_a_summary.rejected_count,
                    gate_a_summary
                        .objects_json_path
                        .as_ref()
                        .map(|p| p.display().to_string())
                        .unwrap_or_else(|| "none".to_string()),
                    gate_a_summary
                        .checkpoint_descriptor
                        .as_ref()
                        .map(|d| d.shm_root.as_str())
                        .unwrap_or("none")
                );
                if gate_a_summary.rejected_count > 0 && gate_a_summary.validated_count == 0 {
                    eprintln!(
                        "[Gate-A DOF Blocked] All {} shared objects failed Gate A (initial_shared_version 0 or 9); cancelling pending bandit selection step={}",
                        gate_a_summary.rejected_count, iter_count
                    );
                    bandit.cancel_pending_selections(selected_arm);
                    if max_iters > 0 && iter_count >= max_iters {
                        println!("\n[RUST-CONTROLLER-DAEMON] Completed {} requested iterations. Terminating daemon.", iter_count);
                        break;
                    }
                    continue;
                }

                let worker_targets = if storage_isolated {
                    vec![resolved_ctx.target_name.clone()]
                } else {
                    // PKG-148: active worker discovery scans the movy runs/worker roots
                    // (blocking read_dir); relocate it to the blocking pool. On a failed
                    // probe task only the primary target is controlled - the same
                    // conservative fallback as isolated storage mode.
                    let worker_primary = resolved_ctx.target_name.clone();
                    let worker_primary_fallback = worker_primary.clone();
                    tokio::task::spawn_blocking(move || {
                        collect_active_movy_worker_targets(&worker_primary)
                    })
                    .await
                    .unwrap_or_else(|_| vec![worker_primary_fallback])
                };
                for wt in &worker_targets {
                    let wt_seed = select_seed_for_worker_target(
                        wt,
                        &resolved_ctx.target_name,
                        active_seed,
                        &dynamic_missions,
                        iter_count,
                    );
                    let mut wt_priv = if wt == &resolved_ctx.target_name {
                        priv_candidates.clone()
                    } else {
                        collect_worker_privilege_candidates(wt_seed)
                    };
                    let wt_lc = wt.to_ascii_lowercase();
                    let wt_is_coupled_partner =
                        markov_plan.matched_coupling_partners.iter().any(|p| {
                            let pl = p.to_ascii_lowercase();
                            wt_lc.contains(&pl) || pl.contains(&wt_lc)
                        }) || dynamic_feedback_priorities.iter().any(|p| {
                            let pl = p.to_ascii_lowercase();
                            !pl.is_empty() && (wt_lc.contains(&pl) || pl.contains(&wt_lc))
                        });
                    if wt_is_coupled_partner {
                        if !wt_priv.iter().any(|x| x == &active_seed.target_function) {
                            wt_priv.push(active_seed.target_function.clone());
                        }
                        let qual_fn = format!(
                            "{}::{}",
                            active_seed.target_module, active_seed.target_function
                        );
                        if !wt_priv.iter().any(|x| x == &qual_fn) {
                            wt_priv.push(qual_fn);
                        }
                    }
                    let wt_magic = collect_sat_magic_numbers(wt_seed, wt, &effective_ipc_dir);
                    let wt_target_key = format!(
                        "{}::{}::{}",
                        wt_seed.target_protocol, wt_seed.target_module, wt_seed.target_function
                    );
                    let wt_triplet_id = format!("DT_{:04}", wt_seed.defect_triple_id);
                    let (wt_neo_visits, wt_neo_ucb1) = neo4j_map
                        .get(&wt_target_key)
                        .or_else(|| neo4j_map.get(&wt_triplet_id))
                        .copied()
                        .unwrap_or((0, 0.0));
                    // PKG-21A Blindreview #1: Second Kùzu read path strictly preserves and propagates
                    // `KuzuReadOutcome` (`IndexUnavailableFailClosed` / `StructuralFallbackIncomplete` /
                    // `LockedDegraded`) identically to the primary path (`FreshIndex(empty)` != `IndexUnavailableFailClosed`).
                    let (wt_kuzu_hints, wt_kuzu_outcome, wt_kuzu_source_detail) = if wt
                        == &resolved_ctx.target_name
                    {
                        (kuzu_hints.clone(), kuzu_outcome, kuzu_source_detail.clone())
                    } else {
                        let wt_res = kuzu_cache.lookup_w1_w10_hints(
                            &storage_router,
                            &wt_seed.target_module,
                            &wt_seed.target_function,
                        );
                        if !wt_res.outcome.is_complete_index() {
                            eprintln!(
                                    "[KuzuCache][FAIL_CLOSED][WORKER_IPC] target={} outcome={:?} hints={} source={}",
                                    wt,
                                    wt_res.outcome,
                                    wt_res.hints.len(),
                                    wt_res.source_detail
                                );
                        }
                        let safe_hints = if wt_res.outcome
                                == shadow_rust_controller::kuzu_cache::KuzuReadOutcome::IndexUnavailableFailClosed
                            {
                                Vec::new()
                            } else {
                                wt_res.hints
                            };
                        (safe_hints, wt_res.outcome, wt_res.source_detail)
                    };
                    let wt_dims = shadow_rust_controller::scheduler_mmode::MissionDimensions::new(
                        wt_seed.target_protocol.clone(),
                        [
                            format!("DT_{}", wt_seed.defect_triple_id),
                            wt_seed.target_module.clone(),
                            wt_seed.target_function.clone(),
                        ],
                        wt_seed.package_digest.clone(),
                        wt_seed.checkpoint.to_string(),
                    );
                    let wt_frontier_bonus = map_elites_archive
                        .pareto_frontier_for_mission(&wt_dims)
                        .iter()
                        .map(|t| t.scalar_score)
                        .fold(0.0f64, f64::max)
                        * 0.15;
                    let wt_partner_bonus = if wt_is_coupled_partner { 0.25 } else { 0.0 };
                    let wt_elite_bonus = wt_frontier_bonus
                        + wt_partner_bonus
                        + (p_accept_from_s3 - 0.5).max(0.0) * 0.25;
                    let _ = storage_router.write_movy_ipc_control_with_graph_weights(
                        wt,
                        wt_seed,
                        selected_arm.name(),
                        selected_mission_score,
                        selected_arm_score,
                        active_arm_penalty,
                        &wt_priv,
                        &wt_magic,
                        wt_neo_visits,
                        wt_neo_ucb1,
                        &wt_kuzu_hints,
                        wt_elite_bonus,
                    );
                    let _ = storage_router.stamp_kuzu_read_outcome_in_control(
                        wt,
                        wt_kuzu_outcome,
                        &wt_kuzu_source_detail,
                    );
                }
                if !dry_run && seen_intake_targets.insert(resolved_ctx.target_name.clone()) {
                    run_adaptive_movy_intake_for_target(&resolved_ctx, &storage_router).await;
                }
                if !dry_run {
                    if let Some(ref control) = ipc_movy_control {
                        let staged_control = control.clone();
                        let staged_path = effective_ipc_dir
                            .join(format!("movy_control_{}.json", resolved_ctx.target_name));
                        let ring_input = RingControlStageInput::new(
                            pkg_path.to_path_buf(),
                            active_seed.target_module.clone(),
                            active_seed.target_function.clone(),
                            u32::try_from(iter_count).unwrap_or(0),
                        );
                        match tokio::task::spawn_blocking(move || {
                            stage_ipc_movy_control_json(
                                &staged_control,
                                &staged_path,
                                Some(&ring_input),
                            )
                        })
                        .await
                        {
                            Ok(Ok(effect)) => println!(
                                "[ControlChannel] effect=staged_movy_selectors target={} ring_status={} ring_magic_added={} ring_source={} ring_detail={}",
                                resolved_ctx.target_name,
                                effect.status,
                                effect.magic_numbers_added,
                                effect.source_sha256.unwrap_or_else(|| "none".to_string()),
                                effect.detail
                            ),
                            Ok(Err(error)) => {
                                eprintln!("[ControlChannel][STAGE_ERROR] {}", error)
                            }
                            Err(error) => {
                                eprintln!("[ControlChannel][STAGE_ERROR] task: {}", error)
                            }
                        }
                    }
                }
                println!(
                    "[Execution] Invoking arm={} against {} (target={}, rpc={}, cp={})",
                    selected_arm.name(),
                    pkg_path.display(),
                    resolved_ctx.target_name,
                    resolved_ctx.parallax_rpc,
                    resolved_ctx.checkpoint
                );

                let start_exec = std::time::Instant::now();
                let mut witness_present = false;
                let mut static_structural_hint = false;
                let mut static_hint_source: &'static str = "StaticAnalyzer";
                let mut real_evidence_refs: Vec<String> = Vec::new();
                let mut counterexample: Option<String> = None;
                let mut coverage_estimate = 0.0f64;
                let mut exit_code = 0i32;
                let mut formal_verdict = FormalVerdict::NotApplicable;
                let mut spec_provenance = "NATIVE_EXECUTION".to_string();
                let mut instructions_executed = 0u64;
                let mut execution_status = "Completed".to_string();
                let mut exec_status_enum = ExecutionStatus::Completed;
                #[allow(unused_assignments)]
                let mut raw_output = String::new();
                let mut paths_explored = 0u64;
                let mut branches_inverted = 0u64;
                let mut measured_metrics = MeasuredArtifactMetrics::default();
                let module_id = format!(
                    "{}::{}::{}",
                    active_seed.target_protocol,
                    active_seed.target_module,
                    active_seed.target_function
                );
                let mut generated_tmp_spec_dir: Option<std::path::PathBuf> = None;
                let dyn_spec_dir = if !dry_run
                    && matches!(
                        selected_arm,
                        ToolArm::SuiMoveProver
                            | ToolArm::MoveScanner
                            | ToolArm::SuiEdssSensor
                            | ToolArm::SkryDatalog
                            | ToolArm::SkryTreeSitter
                            | ToolArm::Knowdit
                            | ToolArm::RevelaDecompile
                    ) {
                    // PKG-148: on-disk companion resolution + dynamic companion spec
                    // package generation are blocking filesystem operations (directory
                    // creation, Move.toml + spec source emission); they are relocated to
                    // the blocking pool. The resolved spec dir, its emitted contents and
                    // therefore every prover verdict stay byte-identical. A failed task
                    // yields no spec dir (fail-closed: the prover then classifies
                    // provenance itself, exactly like an absent companion package).
                    let gen_pkg_path = pkg_path.to_path_buf();
                    let gen_target_name = resolved_ctx.target_name.clone();
                    let gen_protocol = active_seed.target_protocol.clone();
                    let gen_module = active_seed.target_module.clone();
                    let gen_function = active_seed.target_function.clone();
                    let gen_property_id = compiled_artifacts.property_id.clone();
                    let gen_observation = active_spec.observation.clone();
                    let (resolved_spec_dir, generated_spec_dir) =
                        tokio::task::spawn_blocking(move || {
                            if let Some(on_disk_spec) =
                                VmExecutionBridge::resolve_disk_companion_spec_dir(
                                    &gen_pkg_path,
                                    &gen_target_name,
                                    &gen_protocol,
                                )
                            {
                                (Some(on_disk_spec), None)
                            } else {
                                let generated =
                                    VmExecutionBridge::generate_dynamic_companion_spec_package(
                                        &gen_pkg_path,
                                        &gen_protocol,
                                        &gen_module,
                                        &gen_function,
                                        &gen_property_id,
                                        &gen_observation,
                                    )
                                    .ok();
                                (generated.clone(), generated)
                            }
                        })
                        .await
                        .unwrap_or((None, None));
                    generated_tmp_spec_dir = generated_spec_dir;
                    resolved_spec_dir
                } else {
                    None
                };
                let dyn_spec_dir_ref = dyn_spec_dir.as_deref();
                let mut parallax_slice_report: Option<
                    shadow_rust_controller::parallax_fork::ParallaxReplayReport,
                > = None;
                let mut prover_slice_report: Option<
                    shadow_rust_controller::prover_smt::ProverVerificationReport,
                > = None;
                let mut sui_prover_telemetry: Option<
                    shadow_adapter_sui_prover::SuiProverTelemetry,
                > = None;
                let mut precomputed_co_verifier: Option<(String, String, bool, String)> = None;

                if dry_run {
                    let dry_res = shadow_rust_controller::search_space_4d::ArmedSeedDispatcher::dispatch_arm_with_seed(
                        selected_arm,
                        active_seed,
                        true,
                    ).await;
                    exit_code = dry_res.exit_code;
                    coverage_estimate = dry_res.coverage_estimate;
                    witness_present = dry_res.has_witness;
                    counterexample = dry_res.counterexample_trace.map(|v| v.to_string());
                    raw_output = dry_res.executed_cmd;
                    paths_explored = dry_res.telemetry.paths_explored as u64;
                    branches_inverted = dry_res.telemetry.branches_inverted as u64;
                    measured_metrics.paths_explored = paths_explored;
                    measured_metrics.coverage_estimate = coverage_estimate;
                } else {
                    let primary_fut = async {
                        if let Some(denial) = controller_tool_arm_blocked_for_role(
                            controller_node_role_string().as_deref(),
                            selected_arm,
                        ) {
                            execution_status = "RoleBlocked".to_string();
                            exec_status_enum = ExecutionStatus::Unsupported;
                            formal_verdict = FormalVerdict::NotApplicable;
                            exit_code = 126;
                            raw_output =
                                format!("[ControllerRoleGuard] primary arm denied: {}", denial);
                            return;
                        }
                        match selected_arm {
                            ToolArm::MovyFuzzer => {
                                if !controller_movy_fuzz_allowed_here() {
                                    execution_status = "RoleBlocked".to_string();
                                    exec_status_enum = ExecutionStatus::Unsupported;
                                    formal_verdict = FormalVerdict::NotApplicable;
                                    exit_code = 127;
                                    raw_output = "[ControllerRoleGuard] movy sui fuzz denied: role/host not explicitly authorized".to_string();
                                    return;
                                }
                                let fuzz_started_at = std::time::SystemTime::now();
                                let fuzz_secs = std::env::var("SHADOW_MOVY_FUZZ_SECS")
                                    .ok()
                                    .and_then(|v| v.trim().parse::<u64>().ok())
                                    .unwrap_or(45)
                                    .clamp(15, 180);
                                match VmExecutionBridge::run_movy_fuzzer_with_context(
                                    &resolved_ctx,
                                    fuzz_secs,
                                )
                                .await
                                {
                                    Ok(res) => {
                                        exit_code = res.exit_code;
                                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                                        if exit_code == 127 {
                                            execution_status = "ToolUnavailable".to_string();
                                            exec_status_enum = ExecutionStatus::Unsupported;
                                        } else if exit_code == 124 {
                                            execution_status = "Timeout".to_string();
                                            exec_status_enum = ExecutionStatus::Timeout;
                                        } else if exit_code != 0 {
                                            execution_status = "Failed".to_string();
                                            exec_status_enum = ExecutionStatus::Failed;
                                        }
                                        let mut crash_dirs =
                                            vec![VmExecutionBridge::effective_worker_shm_base()
                                                .join(&resolved_ctx.target_name)
                                                .join("crashes")];
                                        if let Some(ref sd) = resolved_ctx.snapshot_dir {
                                            crash_dirs.push(sd.join("crashes"));
                                        }
                                        // PKG-148: fresh crash discovery scans crashes
                                        // directories (blocking read_dir/read); relocate it to
                                        // the blocking pool. A failed probe task yields no
                                        // crash summary, exactly like an empty or unreadable
                                        // crashes directory (no witness is fabricated).
                                        let fresh_crash_dirs = std::mem::take(&mut crash_dirs);
                                        let fresh_crash_digest = active_seed.package_digest.clone();
                                        let fresh_crash_module = active_seed.target_module.clone();
                                        let fresh_crash_function =
                                            active_seed.target_function.clone();
                                        let fresh_crash = tokio::task::spawn_blocking(move || {
                                            find_fresh_matching_movy_crash_summary(
                                                &fresh_crash_dirs,
                                                fuzz_started_at,
                                                &fresh_crash_digest,
                                                &fresh_crash_module,
                                                &fresh_crash_function,
                                            )
                                        })
                                        .await
                                        .unwrap_or(None);
                                        if let Some(fresh_crash) = fresh_crash {
                                            if let Some(p_part) = fresh_crash.split("path=").nth(1)
                                            {
                                                if let Some(crash_path) =
                                                    p_part.split_whitespace().next()
                                                {
                                                    real_evidence_refs.push(crash_path.to_string());
                                                }
                                            }
                                            raw_output.push('\n');
                                            raw_output.push_str(&fresh_crash);
                                        }
                                        if exit_code == 0
                                            && (movy_output_has_real_oracle_witness(&res.stdout)
                                                || movy_output_has_real_oracle_witness(&raw_output))
                                        {
                                            witness_present = true;
                                            formal_verdict = FormalVerdict::CounterexampleFound;
                                            counterexample = Some("Movy v0.0.4 execution trace triggered invariant/oracle violation".to_string());
                                        } else if exit_code == 0 {
                                            // Clean native dynamic fuzz run: applicable & completed without violation (enables §12.6 Class 2 coverage delta).
                                            formal_verdict = FormalVerdict::Inconclusive;
                                        }
                                        if witness_present || iter_count % 5 == 0 {
                                            if let Ok(fr) =
                                                VmExecutionBridge::run_movy_fuzz_one_trace(
                                                    &resolved_ctx,
                                                    45,
                                                )
                                                .await
                                            {
                                                raw_output.push_str(&format!(
                                                    "\n[MovyFuzzOneTrace]: exit={} {}",
                                                    fr.exit_code, fr.stdout
                                                ));
                                            }
                                        }
                                        let harvested_traces =
                                            VmExecutionBridge::harvest_and_archive_movy_tree_traces(
                                                &resolved_ctx.target_name,
                                            );
                                        if !harvested_traces.is_empty() {
                                            for tp in harvested_traces.iter().take(4) {
                                                if let Some(p_str) =
                                                    tp.get("path").and_then(|v| v.as_str())
                                                {
                                                    real_evidence_refs.push(p_str.to_string());
                                                } else if let Some(cyc) =
                                                    tp.get("cycle").and_then(|v| v.as_u64())
                                                {
                                                    real_evidence_refs.push(format!(
                                                        "trace:{}_{}.tree.json",
                                                        resolved_ctx.target_name, cyc
                                                    ));
                                                }
                                            }
                                            raw_output.push_str(&format!(
                                                "\n[TreeTracesHarvested]: {}",
                                                harvested_traces.len()
                                            ));
                                        }
                                        let (tg_edges, sa_findings) =
                                            ingest_movy_graph_and_static_findings_for_target(
                                                &resolved_ctx,
                                                &storage_router,
                                            );
                                        if tg_edges > 0 || sa_findings > 0 {
                                            raw_output.push_str(&format!(
                                            "\n[MovyInternalGraph]: type_edges={} static_findings={}",
                                            tg_edges, sa_findings
                                        ));
                                        }
                                    }
                                    Err(e) => {
                                        execution_status = "ToolUnavailable".to_string();
                                        exec_status_enum = ExecutionStatus::Unsupported;
                                        exit_code = 127;
                                        raw_output = e.to_string();
                                    }
                                }
                            }
                            ToolArm::SuiMoveProver => {
                                let mut prover_opts = shadow_rust_controller::vm_execution_bridge::SuiProverRunOptions::default();
                                if !active_seed.target_function.trim().is_empty() {
                                    prover_opts
                                        .functions
                                        .push(active_seed.target_function.trim().to_string());
                                }
                                if !active_seed.target_module.trim().is_empty() {
                                    prover_opts
                                        .modules
                                        .push(active_seed.target_module.trim().to_string());
                                }
                                match VmExecutionBridge::run_sui_prover_cli_with_options(
                                    pkg_path,
                                    dyn_spec_dir_ref,
                                    &prover_opts,
                                )
                                .await
                                {
                                    Ok(res) => {
                                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                                        let (telemetry, _, _, _) =
                                        shadow_adapter_sui_prover::SuiProverAdapter::parse_prover_output(
                                            res.exit_code, &res.stdout, &res.stderr,
                                        );
                                        sui_prover_telemetry = Some(telemetry);
                                        let (proc_rc, verdict, prod_witness, ce_note, mut prov) =
                                            classify_sui_prover_execution(
                                                res.exit_code,
                                                &res.stdout,
                                                &res.stderr,
                                            );
                                        // PKG-148: the target-bound companion check reads the
                                        // spec package's Move.toml (blocking read); relocate it to
                                        // the blocking pool. A failed probe task keeps the
                                        // prover's own provenance classification (never upgrades
                                        // it), and `None` still short-circuits exactly like the
                                        // previous `is_some_and`.
                                        let spec_dir_is_target_bound = match dyn_spec_dir_ref {
                                            Some(bound_spec_dir) => {
                                                let bound_dir = bound_spec_dir.to_path_buf();
                                                tokio::task::spawn_blocking(move || {
                                                VmExecutionBridge::companion_spec_is_target_bound(&bound_dir)
                                            })
                                            .await
                                            .unwrap_or(false)
                                            }
                                            None => false,
                                        };
                                        if spec_dir_is_target_bound && prov != "CALIBRATION_HARNESS"
                                        {
                                            prov = "TARGET_BOUND_COMPANION_SPEC".to_string();
                                        }
                                        exit_code = proc_rc;
                                        formal_verdict = verdict;
                                        spec_provenance = prov;
                                        witness_present = prod_witness;
                                        counterexample = ce_note;
                                        if matches!(
                                            formal_verdict,
                                            FormalVerdict::Verified
                                                | FormalVerdict::CounterexampleFound
                                        ) {
                                            prover_slice_report = Some(shadow_rust_controller::prover_smt::ProverVerificationReport {
                                            module_id: module_id.clone(),
                                            spec_name: compiled_artifacts.property_id.clone(),
                                            prover_backend: "Sui_Move_Prover_Boogie".to_string(),
                                            verification_passed: formal_verdict == FormalVerdict::Verified,
                                            counterexample_trace: counterexample.clone(),
                                            z3_resource_units: 0,
                                            duration_ms: res.duration_ms,
                                            timestamp: Utc::now().to_rfc3339(),
                                        });
                                        }
                                        if exit_code == 127 {
                                            execution_status = "ToolUnavailable".to_string();
                                            exec_status_enum = ExecutionStatus::Unsupported;
                                        } else if exit_code == 124 {
                                            execution_status = "Timeout".to_string();
                                            exec_status_enum = ExecutionStatus::Timeout;
                                        } else if formal_verdict == FormalVerdict::ToolError {
                                            execution_status = "Failed".to_string();
                                            exec_status_enum = ExecutionStatus::Failed;
                                        }
                                    }
                                    Err(e) => {
                                        execution_status = "ToolUnavailable".to_string();
                                        exec_status_enum = ExecutionStatus::Unsupported;
                                        formal_verdict = FormalVerdict::ToolError;
                                        exit_code = 127;
                                        raw_output = e.to_string();
                                    }
                                }
                                // PKG-148: the pre-`run_movy_sui_test` manifest probe moved
                                // from blocking `Path::exists` to `tokio::fs::try_exists`.
                                if tokio::fs::try_exists(pkg_path.join("Move.toml"))
                                    .await
                                    .unwrap_or(false)
                                {
                                    // PKG-162 R4: the post-Prover `movy sui test` one-shot
                                    // is a direct Main caller and is role-gated exactly
                                    // like every other Movy spawn (VM2: ZERO ALL Movy).
                                    if let Some(denial) =
                                        controller_movy_subcommand_blocked_for_role(
                                            controller_node_role_string().as_deref(),
                                            MovySubcommand::SuiTest,
                                        )
                                    {
                                        raw_output.push_str(&format!(
                                            "\n[MovySuiTest]: RoleBlocked: {}",
                                            denial
                                        ));
                                    } else if let Ok(test_res) =
                                        VmExecutionBridge::run_movy_sui_test(pkg_path, 45).await
                                    {
                                        raw_output.push_str(&format!(
                                            "\n[MovySuiTest]: exit={} {}",
                                            test_res.exit_code, test_res.stdout
                                        ));
                                    }
                                }
                            }
                            ToolArm::Z3Cvc5Smt => {
                                if is_ungrounded_free_var_smt(
                                    &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                ) {
                                    spec_provenance = "MODEL_TEMPLATE_UNGROUNDED".to_string();
                                    formal_verdict = FormalVerdict::NotApplicable;
                                    witness_present = false;
                                    counterexample = None;
                                    raw_output = "Z3_cvc5_SMT skipped witness confirmation: SMT formula is an ungrounded free-variable template without concrete target transition constraints".to_string();
                                } else {
                                    spec_provenance = "BYTECODE_GROUNDED_SMT2".to_string();
                                    // PKG-148: grounded SMT2 queue staging writes real files
                                    // (create_dir_all + atomic rename); relocate it to the
                                    // blocking pool. Staged file names and contents are
                                    // unchanged; a failed task stages nothing (no fabricated
                                    // evidence refs).
                                    let queued_smt2 = {
                                        let z3_queue_ipc_dir = effective_ipc_dir.clone();
                                        let z3_queue_target = resolved_ctx.target_name.clone();
                                        let z3_queue_property =
                                            compiled_artifacts.property_id.clone();
                                        let z3_queue_theorem =
                                            compiled_artifacts.smtlib2_qf_bv256_theorem.clone();
                                        tokio::task::spawn_blocking(move || {
                                            stage_grounded_smt2_to_ipc_queue(
                                                &z3_queue_ipc_dir,
                                                &z3_queue_target,
                                                &z3_queue_property,
                                                &z3_queue_theorem,
                                                storage_isolated,
                                            )
                                        })
                                        .await
                                        .unwrap_or_default()
                                    };
                                    if let Some(first_smt) = queued_smt2.first() {
                                        real_evidence_refs.push(first_smt.display().to_string());
                                    }
                                    let smt_runner =
                                        ProverSmtRunner::new(ProverSmtConfig::default());
                                    match smt_runner
                                        .verify_spec(
                                            &module_id,
                                            &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                        )
                                        .await
                                    {
                                        Ok(res) => {
                                            prover_slice_report = Some(res.clone());
                                            raw_output = format_grounded_smt_witness_report(
                                                &res,
                                                &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                                &active_seed.target_protocol,
                                                &active_seed.target_module,
                                                &active_seed.target_function,
                                                &active_seed.package_digest,
                                            );
                                            // PKG-165 T1 (§12.3 research direction 1): CEGIS
                                            // record for the real QF_BV256 verification. The
                                            // oracle is the actual verify_spec result adapted
                                            // via cegis_verdict_from_prover_report; exactly
                                            // one real check is available per cycle
                                            // (max_iterations=1), a real counterexample is
                                            // recorded verbatim as an added refinement
                                            // constraint, and the assertion text stays
                                            // immutable (never weakened or deleted).
                                            let cegis_outcome =
                                                shadow_rust_controller::prover_smt::run_cegis_loop(
                                                    shadow_rust_controller::prover_smt::CegisCandidate::new(
                                                        compiled_artifacts.property_id.clone(),
                                                        compiled_artifacts
                                                            .smtlib2_qf_bv256_theorem
                                                            .clone(),
                                                    ),
                                                    |_| shadow_rust_controller::prover_smt::cegis_verdict_from_prover_report(&res),
                                                    1,
                                                    None::<fn(&str) -> bool>,
                                                );
                                            println!(
                                                "[CEGIS] property={} status={:?} iterations={} refinements={}",
                                                cegis_outcome.property_id,
                                                cegis_outcome.status,
                                                cegis_outcome.iterations,
                                                cegis_outcome.final_candidate.refinement_constraints.len()
                                            );
                                            if !dry_run {
                                                let formula_sha = compute_sha256_hex(
                                                    &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                                );
                                                let source_sha = extract_smt_theorem_source_sha256(
                                                    &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                                    &active_seed.package_digest,
                                                );
                                                let bytecode_grounded = compiled_artifacts
                                                    .smtlib2_qf_bv256_theorem
                                                    .contains("BYTECODE_GROUNDED_SMT2")
                                                    && !is_ungrounded_free_var_smt(
                                                        &compiled_artifacts
                                                            .smtlib2_qf_bv256_theorem,
                                                    )
                                                    && !source_sha.trim().is_empty();
                                                let theorem_lc = compiled_artifacts
                                                    .smtlib2_qf_bv256_theorem
                                                    .to_ascii_lowercase();
                                                let trace_lc = res
                                                    .counterexample_trace
                                                    .as_deref()
                                                    .unwrap_or("")
                                                    .to_ascii_lowercase();
                                                let vacuous_detected = theorem_lc
                                                    .contains("(assert false)")
                                                    || theorem_lc.contains("vacuous_requires")
                                                    || trace_lc.contains("vacuous");
                                                let solver_failed_or_timed_out = trace_lc
                                                    .contains("timeout")
                                                    || trace_lc.contains("error")
                                                    || trace_lc.contains("unknown")
                                                    || res.prover_backend.trim().is_empty();
                                                let has_grounded_witness = bytecode_grounded
                                                    && !res.verification_passed
                                                    && !trace_lc.trim().is_empty()
                                                    && (trace_lc.contains("(model")
                                                        || trace_lc.contains("define-fun"));
                                                let non_vacuous_state = if vacuous_detected {
                                                    "VACUOUS".to_string()
                                                } else if !solver_failed_or_timed_out
                                                    && bytecode_grounded
                                                    && (res.z3_resource_units > 0
                                                        || has_grounded_witness)
                                                {
                                                    "CONFIRMED_NON_VACUOUS".to_string()
                                                } else {
                                                    "UNCHECKED".to_string()
                                                };
                                                let witness_bcs_bytes = res
                                                    .counterexample_trace
                                                    .as_ref()
                                                    .map(|t| t.as_bytes().to_vec())
                                                    .or_else(|| {
                                                        let s = format!(
                                                            "{}:{}:{}",
                                                            compiled_artifacts.property_id,
                                                            formula_sha,
                                                            non_vacuous_state
                                                        );
                                                        Some(s.into_bytes())
                                                    });
                                                if let Err(e) = storage_router.record_smt_witness(
                                                &shadow_rust_controller::storage_router::IpcSmtWitnessRecord {
                                                    witness_id: format!("SMT-{}-{}", compiled_artifacts.property_id, iter_count),
                                                    property_id: compiled_artifacts.property_id.clone(),
                                                    target_module: active_seed.target_module.clone(),
                                                    target_function: active_seed.target_function.clone(),
                                                    package_digest: active_seed.package_digest.clone(),
                                                    formula_sha256: formula_sha,
                                                    source_sha256: source_sha,
                                                    bytecode_grounded,
                                                    non_vacuous_state,
                                                    solver_family: if res.prover_backend.to_ascii_lowercase().contains("cvc5") {
                                                        "cvc5".to_string()
                                                    } else {
                                                        "z3".to_string()
                                                    },
                                                    sat_status: if res.verification_passed {
                                                        "UNSAT".to_string()
                                                    } else {
                                                        "SAT".to_string()
                                                    },
                                                    witness_bcs: witness_bcs_bytes,
                                                    rlimit_units: res.z3_resource_units,
                                                    duration_ms: res.duration_ms,
                                                },
                                            ) {
                                                eprintln!(
                                                    "[ERROR] record_smt_witness failed for {}: {}",
                                                    compiled_artifacts.property_id, e
                                                );
                                            }
                                            }
                                            formal_verdict = if res.verification_passed {
                                                FormalVerdict::Verified
                                            } else {
                                                FormalVerdict::CounterexampleFound
                                            };
                                            if !res.verification_passed {
                                                witness_present = true;
                                                counterexample = res.counterexample_trace.clone();
                                                if let Some(ref model_txt) =
                                                    res.counterexample_trace
                                                {
                                                    // PKG-148: the /dev/shm probe moved from blocking
                                                    // `is_dir` to the async metadata probe.
                                                    let seed_dir = if storage_isolated {
                                                        effective_ipc_dir.join("smt_seeds")
                                                    } else if VmExecutionBridge::path_is_dir_async(
                                                        std::path::Path::new("/dev/shm"),
                                                    )
                                                    .await
                                                    {
                                                        std::path::PathBuf::from(
                                                            "/dev/shm/shadow_smt_seeds",
                                                        )
                                                    } else {
                                                        std::env::temp_dir()
                                                            .join("shadow_smt_seeds")
                                                    };
                                                    if let Ok(gen_seed) = shadow_rust_controller::prover_smt::generate_bcs_seed_from_smt_model(
                                                    &compiled_artifacts.property_id,
                                                    model_txt,
                                                    &seed_dir,
                                                ) {
                                                    let wit_u64: Vec<u64> = gen_seed
                                                        .extracted_words
                                                        .values()
                                                        .map(|w| w[0])
                                                        .collect();
                                                    let mut wit_hex: Vec<String> = gen_seed
                                                        .bcs_hex
                                                        .values()
                                                        .cloned()
                                                        .collect();
                                                    // Actively wire original 19b9e17 `shadow_validators::seed_feedback::Z3SeedFeedbackTransmuter`
                                                    // to expand grounded Z3 bitvector witnesses into Exact/Plus1/Minus1/BitFlip/Dust BCS seeds.
                                                    let z3_bv_witnesses: Vec<shadow_validators::seed_feedback::Z3BitVectorWitness> =
                                                        gen_seed
                                                            .bcs_hex
                                                            .iter()
                                                            .take(4)
                                                            .map(|(var, hex_s)| {
                                                                shadow_validators::seed_feedback::Z3BitVectorWitness::new_u256(
                                                                    var,
                                                                    hex_s,
                                                                    &compiled_artifacts.property_id,
                                                                )
                                                            })
                                                            .collect();
                                                    if !z3_bv_witnesses.is_empty() {
                                                        let mut transmuted = shadow_validators::seed_feedback::Z3SeedFeedbackTransmuter::transmute_to_concolic_seeds(&z3_bv_witnesses);
                                                        transmuted.extend(shadow_validators::seed_feedback::Z3SeedFeedbackTransmuter::transmute_to_movy_corpus(&z3_bv_witnesses));
                                                        let transmuted_cnt = transmuted.len();
                                                        for sv in transmuted {
                                                            if wit_hex.len() >= 16 {
                                                                break;
                                                            }
                                                            if !wit_hex.iter().any(|x| x == &sv.bcs_bytes_hex) {
                                                                wit_hex.push(sv.bcs_bytes_hex);
                                                            }
                                                        }
                                                        println!(
                                                            "[Z3SeedFeedbackTransmuter] Transmuted {} witnesses -> {} boundary/movy BCS seeds",
                                                            z3_bv_witnesses.len(),
                                                            transmuted_cnt
                                                        );
                                                    }
                                                    // PKG-148: SAT witness/replay-seed persistence
                                                    // writes seed + witness files (blocking IO);
                                                    // relocate it to the blocking pool. The
                                                    // written files are unchanged; a failed
                                                    // task persists nothing (fail-closed).
                                                    let persisted_seeds = {
                                                        let pers1_ctx = resolved_ctx.clone();
                                                        let pers1_seed = active_seed.clone();
                                                        let pers1_ipc_dir = effective_ipc_dir.clone();
                                                        let pers1_property = compiled_artifacts.property_id.clone();
                                                        let pers1_witness = mission_key.clone();
                                                        let pers1_seed_path = std::path::PathBuf::from(&gen_seed.bcs_path);
                                                        let pers1_wit_u64 = wit_u64.clone();
                                                        let pers1_wit_hex = wit_hex.clone();
                                                        tokio::task::spawn_blocking(move || {
                                                            persist_sat_witness_and_replay_seed_to_target_pool(
                                                                &pers1_ctx,
                                                                &pers1_seed,
                                                                &pers1_ipc_dir,
                                                                &pers1_property,
                                                                &pers1_witness,
                                                                "smt",
                                                                Some(pers1_seed_path.as_path()),
                                                                &pers1_wit_u64,
                                                                &pers1_wit_hex,
                                                                storage_isolated,
                                                            )
                                                        })
                                                        .await
                                                        .unwrap_or_default()
                                                    };
                                                    let replay_seed_path = persisted_seeds
                                                        .first()
                                                        .cloned()
                                                        .unwrap_or_else(|| {
                                                            VmExecutionBridge::ensure_movy_fuzz_input_json_seed(
                                                                std::path::Path::new(&gen_seed.bcs_path),
                                                            )
                                                        });
                                                    real_evidence_refs.push(replay_seed_path.display().to_string());
                                                    raw_output.push_str(&format!(
                                                        "\n[SatSeedPersisted]: count={} primary={}",
                                                        persisted_seeds.len(),
                                                        replay_seed_path.display()
                                                    ));
                                                    let bridge = VmExecutionBridge::default();
                                                    if let Ok(rr) = bridge.replay_smt_seed_with_movy_full(
                                                        pkg_path,
                                                        &replay_seed_path,
                                                        resolved_ctx.env_bin_path.as_deref(),
                                                        resolved_ctx.fuzz_meta_path.as_deref(),
                                                    ).await {
                                                        raw_output.push_str(&format!("\n[MovyReplay]: exit={} {}", rr.exit_code, rr.stdout));
                                                        if rr.exit_code == 0 {
                                                            branches_inverted += 1;
                                                        }
                                                    }
                                                    if let Ok(fr) = VmExecutionBridge::run_movy_fuzz_one_trace(&resolved_ctx, 45).await {
                                                        raw_output.push_str(&format!("\n[MovyFuzzOneTrace]: exit={} {}", fr.exit_code, fr.stdout));
                                                    }
                                                }
                                                }
                                            }
                                        }
                                        Err(e) => {
                                            execution_status = "Failed".to_string();
                                            exec_status_enum = ExecutionStatus::Failed;
                                            formal_verdict = FormalVerdict::ToolError;
                                            exit_code = 1;
                                            raw_output = e;
                                        }
                                    }
                                }
                            }
                            ToolArm::CertoraCvlm => {
                                match VmExecutionBridge::run_certora_cvlm(pkg_path, None).await {
                                    Ok(res) => {
                                        exit_code = res.exit_code;
                                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                                        let (st_label, st_enum) = shadow_rust_controller::result_schema::classify_exit_code_status(exit_code);
                                        if exit_code == 127 || exit_code == 124 {
                                            execution_status = st_label.to_string();
                                            exec_status_enum = st_enum;
                                            formal_verdict = FormalVerdict::ToolError;
                                        } else if res.stdout.contains("VIOLATED")
                                            || res.stdout.contains("Counterexample")
                                        {
                                            formal_verdict = FormalVerdict::CounterexampleFound;
                                            witness_present = true;
                                            counterexample = Some(
                                                "Certora cvlm violated invariant with model"
                                                    .to_string(),
                                            );
                                        } else if exit_code == 0 {
                                            formal_verdict = FormalVerdict::Verified;
                                        } else {
                                            execution_status = st_label.to_string();
                                            exec_status_enum = st_enum;
                                            formal_verdict = FormalVerdict::ToolError;
                                        }
                                    }
                                    Err(e) => {
                                        execution_status = "ToolUnavailable".to_string();
                                        exec_status_enum = ExecutionStatus::Unsupported;
                                        formal_verdict = FormalVerdict::ToolError;
                                        exit_code = 127;
                                        raw_output = e.to_string();
                                    }
                                }
                            }
                            ToolArm::RevelaDecompile => {
                                match VmExecutionBridge::decompile_bytecode_revela(pkg_path).await {
                                    Ok(res) => {
                                        exit_code = res.exit_code;
                                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                                        let (st_label, st_enum) = shadow_rust_controller::result_schema::classify_exit_code_status(exit_code);
                                        execution_status = st_label.to_string();
                                        exec_status_enum = st_enum;
                                        if exit_code == 0 {
                                            let v2_pairs = extract_discovered_module_functions_from_tool_output(
                                            &raw_output,
                                            &active_seed.target_protocol,
                                            &active_seed.target_module,
                                        );
                                            let v2_owned: Vec<String> = v2_pairs
                                                .iter()
                                                .map(|(m, f)| format!("{}::{}", m, f))
                                                .collect();
                                            let v1_owned: Vec<String> = prev_pkg_digests
                                                .get(&active_seed.target_protocol)
                                                .map(|(_, eps)| eps.clone())
                                                .unwrap_or_default();
                                            if !v2_owned.is_empty() {
                                                let v1_refs: Vec<&str> =
                                                    v1_owned.iter().map(String::as_str).collect();
                                                let v2_refs: Vec<&str> =
                                                    v2_owned.iter().map(String::as_str).collect();
                                                let diff_rep = shadow_rust_controller::framework_adapters::UnifiedFrameworkController::extract_revela_upgrade_diff(
                                                &format!("{}@v1", active_seed.target_protocol),
                                                &v1_refs,
                                                &format!("{}@{}", active_seed.target_protocol, active_seed.package_digest),
                                                &v2_refs,
                                            );
                                                if !diff_rep.added_functions.is_empty()
                                                    || !diff_rep.removed_functions.is_empty()
                                                {
                                                    raw_output.push_str(&format!(
                                                    "\n[RevelaUpgradeDiff] added=[{}] removed=[{}]",
                                                    diff_rep.added_functions.join(","),
                                                    diff_rep.removed_functions.join(",")
                                                ));
                                                }
                                            }
                                        }
                                        let ro_up = raw_output.to_ascii_uppercase();
                                        if exit_code == 0
                                            && (ro_up.contains("VIOLATION")
                                                || ro_up.contains("VERSION_SKEW")
                                                || ro_up.contains("MISSING_VERSION")
                                                || ro_up.contains("UNCHECKED_CAP")
                                                || ro_up.contains("CAP-")
                                                || ro_up.contains("PUBLIC_PACKAGE")
                                                || ro_up.contains("STRUCTURAL_HINT")
                                                || ro_up.contains("[REVELAUPGRADEDIFF]"))
                                        {
                                            static_structural_hint = true;
                                            static_hint_source = "Revela";
                                            formal_verdict = FormalVerdict::StructuralHintOnly;
                                            raw_output.push_str(
                                            "\n[RevelaStructuralHint] decompiled_bytecode_hint=true (requires Stage-2 SuiMoveProver/MovyFuzzer corroboration)",
                                        );
                                        }
                                    }
                                    Err(e) => {
                                        execution_status = "ToolUnavailable".to_string();
                                        exec_status_enum = ExecutionStatus::Unsupported;
                                        exit_code = 127;
                                        raw_output = e.to_string();
                                    }
                                }
                            }
                            ToolArm::ParallaxForkReplay => {
                                // PKG-148: concrete PTB harvesting scans worker traces/dirs
                                // (blocking read_dir/read); relocate it to the blocking pool.
                                // A failed probe task yields no candidate PTB (nothing is
                                // fabricated), exactly like an empty worker dir.
                                let (candidate_ptb_opt, harvested_trace_cnt) = {
                                    let ptb_ctx = resolved_ctx.clone();
                                    let ptb_binding = HarvestedPtbJobBinding::new(
                                        active_seed.package_digest.clone(),
                                        active_seed.target_module.clone(),
                                        active_seed.target_function.clone(),
                                        compiled_artifacts.property_id.clone(),
                                        mission_key.clone(),
                                    );
                                    tokio::task::spawn_blocking(move || {
                                        collect_concrete_candidate_ptb_for_target(
                                            &ptb_ctx,
                                            &ptb_binding,
                                        )
                                    })
                                    .await
                                    .unwrap_or((None, 0))
                                };
                                let mut fork_cfg = ParallaxForkConfig::default();
                                fork_cfg.grpc_endpoint = resolved_ctx.parallax_rpc.clone();
                                fork_cfg.vm_endpoint = resolved_ctx.parallax_rpc.clone();
                                fork_cfg.checkpoint_start = resolved_ctx.checkpoint;
                                fork_cfg.checkpoint_end =
                                    resolved_ctx.checkpoint.saturating_add(10);
                                fork_cfg.use_grpc_streaming = false;
                                let fork_runner = ParallaxForkRunner::new(fork_cfg);
                                let coupled_protos = collect_coupled_replay_protocols(
                                    &active_seed.target_protocol,
                                    &markov_plan.matched_coupling_partners,
                                    &auto_combo_candidates,
                                );
                                let protos: Vec<&str> =
                                    coupled_protos.iter().map(String::as_str).collect();
                                match fork_runner
                                    .replay_checkpoints_with_candidate_ptb(
                                        &mission_key,
                                        Some(&protos),
                                        candidate_ptb_opt.as_deref(),
                                        None,
                                    )
                                    .await
                                {
                                    Ok(res) => {
                                        parallax_slice_report = Some(res.clone());
                                        raw_output = format!(
                                            "{:?}\n[TreeTracesHarvested]: {}",
                                            res, harvested_trace_cnt
                                        );
                                        if res.reproduced_on_fork
                                            && res.has_concrete_candidate_ptb()
                                        {
                                            witness_present = true;
                                            formal_verdict = FormalVerdict::CounterexampleFound;
                                            if !res.fork_snapshot_sha256.trim().is_empty() {
                                                real_evidence_refs.push(format!(
                                                    "replay:{}",
                                                    res.fork_snapshot_sha256.trim()
                                                ));
                                            }
                                            counterexample = Some(format!(
                                            "PARALLAX fork replay confirmed state divergence with concrete candidate PTB (net_extracted_value_usd={:.4})",
                                            res.net_extracted_value_usd()
                                        ));
                                        }
                                    }
                                    Err(e) => {
                                        execution_status = "Failed".to_string();
                                        exec_status_enum = ExecutionStatus::Failed;
                                        exit_code = 111;
                                        raw_output = e;
                                    }
                                }
                            }
                            ToolArm::MovyConcolic => {
                                // PKG-162 R4: MovyConcolic is Movy - this direct Main
                                // caller is role-gated exactly like every other Movy
                                // spawn (VM2 azure_heavy_verifier: ZERO ALL Movy).
                                if let Some(denial) = controller_tool_arm_blocked_for_role(
                                    controller_node_role_string().as_deref(),
                                    ToolArm::MovyConcolic,
                                ) {
                                    execution_status = "RoleBlocked".to_string();
                                    exec_status_enum = ExecutionStatus::Unsupported;
                                    formal_verdict = FormalVerdict::NotApplicable;
                                    exit_code = 127;
                                    raw_output = format!(
                                        "[ControllerRoleGuard] movy concolic denied: {}",
                                        denial
                                    );
                                    return;
                                }
                                match VmExecutionBridge::run_movy_concolic_with_context(
                                    &resolved_ctx,
                                )
                                .await
                                {
                                    Ok(res) => {
                                        exit_code = res.exit_code;
                                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                                        let (st_label, st_enum) = shadow_rust_controller::result_schema::classify_exit_code_status(exit_code);
                                        execution_status = st_label.to_string();
                                        exec_status_enum = st_enum;
                                        let trace_rep = shadow_rust_controller::framework_adapters::TreeTracerTraceReport::parse_from_trace_output(&raw_output);
                                        branches_inverted =
                                            trace_rep.inverted_candidate_offsets.len() as u64;
                                        if trace_rep.branches.len() >= 2 {
                                            let mut loop_oracle =
                                                movy_adapter_oracles::InfiniteLoopOracle::new(3);
                                            let mut true_back_edges = 0usize;
                                            for win in trace_rep.branches.windows(2) {
                                                let src_pc = win[0].instruction_offset as usize;
                                                let dst_pc = win[1].instruction_offset as usize;
                                                if movy_adapter_oracles::is_true_back_edge(
                                                    src_pc,
                                                    dst_pc,
                                                    &active_seed.target_module,
                                                    &active_seed.target_function,
                                                ) {
                                                    true_back_edges += 1;
                                                }
                                                let _ = loop_oracle.record_branch(
                                                    src_pc,
                                                    dst_pc,
                                                    &active_seed.target_module,
                                                    &active_seed.target_function,
                                                );
                                            }
                                            if true_back_edges > 0 {
                                                raw_output.push_str(&format!(
                                                "\n[InfiniteLoopOracle] true_back_edges={} seen_filtered={}",
                                                true_back_edges, loop_oracle.seen_back_edges
                                            ));
                                            }
                                        }
                                        // Never treat normal defensive MoveAbort or unverified branch offsets as a witness!
                                        // Require concrete inversion confirmation, invariant/oracle violation, or non-zero balance delta.
                                        if exit_code == 0
                                            && (raw_output.contains("INVERSION_SUCCESS")
                                                || movy_output_has_real_oracle_witness(&raw_output)
                                                || extract_mist_deltas(&raw_output)
                                                    .iter()
                                                    .any(|&d| d != 0))
                                        {
                                            branches_inverted = branches_inverted.max(1);
                                            witness_present = true;
                                            formal_verdict = FormalVerdict::CounterexampleFound;
                                            counterexample = Some("TreeTracer concolic branch / replay-seed trace reproduced diverging state".to_string());
                                            let mut wit_u64: Vec<u64> = trace_rep
                                                .inverted_candidate_offsets
                                                .iter()
                                                .copied()
                                                .collect();
                                            for d in extract_mist_deltas(&raw_output) {
                                                if d > 0 && !wit_u64.contains(&(d as u64)) {
                                                    wit_u64.push(d as u64);
                                                }
                                            }
                                            let raw_seed_opt = resolved_ctx
                                            .snapshot_dir
                                            .as_deref()
                                            .and_then(|sd| {
                                                VmExecutionBridge::find_compact_replay_seed_for_target(
                                                    sd,
                                                    &active_seed.target_module,
                                                    &active_seed.target_function,
                                                )
                                            })
                                            .or_else(|| resolved_ctx.seed_path.clone());
                                            // PKG-148: SAT witness/replay-seed persistence
                                            // writes seed + witness files (blocking IO);
                                            // relocate it to the blocking pool (files
                                            // unchanged; a failed task persists nothing).
                                            let persisted = {
                                                let pers2_ctx = resolved_ctx.clone();
                                                let pers2_seed = active_seed.clone();
                                                let pers2_ipc_dir = effective_ipc_dir.clone();
                                                // R2 (2026-12-31): persist the CANONICAL
                                                // property id; the concolic artifact name is
                                                // derived inside the persist fn from the
                                                // explicit artifact kind (file naming only).
                                                let pers2_property = compiled_artifacts.property_id.clone();
                                                let pers2_witness = mission_key.clone();
                                                let pers2_raw_seed = raw_seed_opt.clone();
                                                let pers2_wit_u64 = wit_u64.clone();
                                                tokio::task::spawn_blocking(move || {
                                                persist_sat_witness_and_replay_seed_to_target_pool(
                                                    &pers2_ctx,
                                                    &pers2_seed,
                                                    &pers2_ipc_dir,
                                                    &pers2_property,
                                                    &pers2_witness,
                                                    "concolic",
                                                    pers2_raw_seed.as_deref(),
                                                    &pers2_wit_u64,
                                                    &[],
                                                    storage_isolated,
                                                )
                                            })
                                            .await
                                            .unwrap_or_default()
                                            };
                                            if !persisted.is_empty() {
                                                for pp in persisted.iter().take(2) {
                                                    real_evidence_refs
                                                        .push(pp.display().to_string());
                                                }
                                                raw_output.push_str(&format!(
                                                    "\n[ConcolicSeedPersisted]: count={}",
                                                    persisted.len()
                                                ));
                                            }
                                        } else if exit_code == 0 {
                                            // Clean native concolic/trace run: applicable & completed without violation (enables §12.6 Class 2 coverage delta).
                                            formal_verdict = FormalVerdict::Inconclusive;
                                        }
                                        let harvested_traces =
                                            VmExecutionBridge::harvest_and_archive_movy_tree_traces(
                                                &resolved_ctx.target_name,
                                            );
                                        if !harvested_traces.is_empty() {
                                            for tp in harvested_traces.iter().take(4) {
                                                if let Some(p_str) =
                                                    tp.get("path").and_then(|v| v.as_str())
                                                {
                                                    real_evidence_refs.push(p_str.to_string());
                                                } else if let Some(cyc) =
                                                    tp.get("cycle").and_then(|v| v.as_u64())
                                                {
                                                    real_evidence_refs.push(format!(
                                                        "trace:{}_{}.tree.json",
                                                        resolved_ctx.target_name, cyc
                                                    ));
                                                }
                                            }
                                            raw_output.push_str(&format!(
                                                "\n[TreeTracesHarvested]: {}",
                                                harvested_traces.len()
                                            ));
                                        }
                                    }
                                    Err(e) => {
                                        execution_status = "ToolUnavailable".to_string();
                                        exec_status_enum = ExecutionStatus::Unsupported;
                                        exit_code = 127;
                                        raw_output = e.to_string();
                                    }
                                }
                            }
                            ToolArm::MoveScanner | ToolArm::SuiEdssSensor => {
                                match VmExecutionBridge::run_movescanner_cli(pkg_path, None).await {
                                    Ok(res) => {
                                        exit_code = res.exit_code;
                                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                                        let (st_label, st_enum) = shadow_rust_controller::result_schema::classify_exit_code_status(exit_code);
                                        execution_status = st_label.to_string();
                                        exec_status_enum = st_enum;
                                        // Heuristic regex hits from MoveScanner_Templates are structural hints ONLY:
                                        // NEVER claim witness_present=true or high bandit reward without corroboration!
                                        if exit_code == 0
                                            && movescanner_has_pattern_finding(&raw_output)
                                        {
                                            static_structural_hint = true;
                                            static_hint_source = "MoveScanner";
                                            formal_verdict = FormalVerdict::StructuralHintOnly;
                                            raw_output.push_str(
                                            "\n[MoveScannerStructuralHint] heuristic_regex_match=true (non-witness structural hint; requires dynamic/formal corroboration)",
                                        );
                                        } else if exit_code == 0 {
                                            formal_verdict = FormalVerdict::NoWitness;
                                        }
                                    }
                                    Err(e) => {
                                        execution_status = "ToolUnavailable".to_string();
                                        exec_status_enum = ExecutionStatus::Unsupported;
                                        exit_code = 127;
                                        raw_output = e.to_string();
                                    }
                                }
                            }
                            ToolArm::SkryDatalog | ToolArm::SkryTreeSitter => {
                                let cpg_res =
                                    VmExecutionBridge::run_skry_datalog_cpg(pkg_path, None).await;
                                let ast_res =
                                    VmExecutionBridge::run_tree_sitter_ast(pkg_path).await;
                                match (cpg_res, ast_res) {
                                    (Ok(cpg), Ok(ast)) => {
                                        let skry_rule_hits =
                                            VmExecutionBridge::skry_output_has_rule_violations(
                                                &cpg.stdout,
                                                &cpg.stderr,
                                            );
                                        // F-53: Skry exits 1 when reporting `Found N violation(s)`.
                                        // Treat verified rule-hit exit 1 (and normalized exit 0) as Completed + StructuralHintOnly.
                                        let skry_completed = cpg.exit_code == 0
                                            || (cpg.exit_code == 1 && skry_rule_hits);
                                        exit_code = if cpg.exit_code == 124 || ast.exit_code == 124
                                        {
                                            124
                                        } else if skry_completed {
                                            0
                                        } else if ast.exit_code == 127 {
                                            cpg.exit_code
                                        } else {
                                            cpg.exit_code.max(ast.exit_code)
                                        };
                                        let (st_label, st_enum) = shadow_rust_controller::result_schema::classify_exit_code_status(exit_code);
                                        execution_status = st_label.to_string();
                                        exec_status_enum = st_enum;
                                        raw_output = format!(
                                            "CPG:\n{}\n{}\nAST:\n{}",
                                            cpg.stdout, cpg.stderr, ast.stdout
                                        );
                                        // SkryDatalog / TreeSitter static taint & rule matches are structural hints ONLY:
                                        // never promote directly to CounterexampleFound without dynamic/formal corroboration.
                                        if exit_code == 0
                                            && (skry_rule_hits
                                                || raw_output.contains("TAINT_FLOW")
                                                || raw_output.contains("DEFECT_PATTERN")
                                                || raw_output.contains("CRITICAL")
                                                || raw_output.contains("[HIGH]"))
                                        {
                                            static_structural_hint = true;
                                            static_hint_source = "SkryDatalog";
                                            formal_verdict = FormalVerdict::StructuralHintOnly;
                                            raw_output.push_str(
                                            "\n[SkryStructuralHint] static_cpg_taint_match=true (non-witness structural hint; requires dynamic/formal corroboration)",
                                        );
                                        } else if exit_code == 0 {
                                            formal_verdict = FormalVerdict::StructuralHintOnly;
                                        }
                                    }
                                    (Ok(cpg), Err(_)) => {
                                        let skry_rule_hits =
                                            VmExecutionBridge::skry_output_has_rule_violations(
                                                &cpg.stdout,
                                                &cpg.stderr,
                                            );
                                        exit_code = if cpg.exit_code == 1 && skry_rule_hits {
                                            0
                                        } else {
                                            cpg.exit_code
                                        };
                                        let (st_label, st_enum) = shadow_rust_controller::result_schema::classify_exit_code_status(exit_code);
                                        execution_status = st_label.to_string();
                                        exec_status_enum = st_enum;
                                        raw_output = format!("{}\n{}", cpg.stdout, cpg.stderr);
                                        if exit_code == 0 {
                                            formal_verdict = FormalVerdict::StructuralHintOnly;
                                            if skry_rule_hits
                                                || raw_output.contains("TAINT_FLOW")
                                                || raw_output.contains("DEFECT_PATTERN")
                                                || raw_output.contains("CRITICAL")
                                                || raw_output.contains("[HIGH]")
                                            {
                                                static_structural_hint = true;
                                                static_hint_source = "SkryDatalog";
                                            }
                                        }
                                    }
                                    (Err(_), Ok(ast)) => {
                                        exit_code = ast.exit_code;
                                        let (st_label, st_enum) = shadow_rust_controller::result_schema::classify_exit_code_status(exit_code);
                                        execution_status = st_label.to_string();
                                        exec_status_enum = st_enum;
                                        raw_output = ast.stdout;
                                    }
                                    (Err(e), Err(_)) => {
                                        execution_status = "ToolUnavailable".to_string();
                                        exec_status_enum = ExecutionStatus::Unsupported;
                                        exit_code = 127;
                                        raw_output = e.to_string();
                                    }
                                }
                            }
                            ToolArm::Knowdit => {
                                let knowdit_pkg_root =
                                    VmExecutionBridge::resolve_move_package_root_with_manifest(
                                        pkg_path,
                                    )
                                    .unwrap_or_else(|| pkg_path.to_path_buf());
                                let knowdit_res =
                                    VmExecutionBridge::run_knowdit_cli(&knowdit_pkg_root).await;
                                let prefix = movy_adapter_sequence::build_pyth_pull_oracle_ptb_prefix(
                                shadow_rust_controller::property_spec::SUI_MAINNET_WORMHOLE_PACKAGE_ID,
                                shadow_rust_controller::property_spec::SUI_MAINNET_PYTH_PACKAGE_ID,
                                0,
                                1,
                                2,
                                3,
                                4,
                            );
                                let suffix = [movy_adapter_sequence::PtbCommandStep {
                                    step_index: 4,
                                    package_id: active_seed.package_digest.clone(),
                                    module_name: active_seed.target_module.clone(),
                                    function_name: active_seed.target_function.clone(),
                                    type_arguments: vec![],
                                    arguments: vec![movy_adapter_sequence::PtbArgumentRef::Input(
                                        0,
                                    )],
                                    produces_hot_potato: None,
                                    consumes_hot_potato: None,
                                }];
                                let chain_len =
                                    movy_adapter_sequence::validate_multi_hop_suffix_chain(
                                        &prefix, &suffix,
                                    )
                                    .unwrap_or(0);
                                let discovered_mv = VmExecutionBridge::discover_move_bytecode_files(
                                    &knowdit_pkg_root,
                                );
                                let mods_arg = discovered_mv
                                    .first()
                                    .map(|p| p.display().to_string())
                                    .unwrap_or_else(|| knowdit_pkg_root.display().to_string());
                                // PKG-148: the /dev/shm probe moved from blocking `is_dir`
                                // to the async metadata probe (tokio::fs).
                                let (cg_out, tg_out) = if storage_isolated {
                                    (
                                        effective_ipc_dir.join("movy_call_graph.dot"),
                                        effective_ipc_dir.join("movy_type_graph.dot"),
                                    )
                                } else if VmExecutionBridge::path_is_dir_async(
                                    std::path::Path::new("/dev/shm"),
                                )
                                .await
                                {
                                    (
                                        std::path::PathBuf::from("/dev/shm/movy_call_graph.dot"),
                                        std::path::PathBuf::from("/dev/shm/movy_type_graph.dot"),
                                    )
                                } else {
                                    (
                                        std::env::temp_dir().join("movy_call_graph.dot"),
                                        std::env::temp_dir().join("movy_type_graph.dot"),
                                    )
                                };
                                let cg_res = VmExecutionBridge::run_movy_analysis_call_graph(
                                    &mods_arg, &cg_out,
                                )
                                .await;
                                let tg_res = VmExecutionBridge::run_movy_analysis_type_graph(
                                    &mods_arg, &tg_out,
                                )
                                .await;
                                let cg_rc = cg_res.as_ref().map(|r| r.exit_code).unwrap_or(-1);
                                let tg_rc = tg_res.as_ref().map(|r| r.exit_code).unwrap_or(-1);
                                let (tg_edges, sa_findings) =
                                    ingest_movy_graph_and_static_findings_for_target(
                                        &resolved_ctx,
                                        &storage_router,
                                    );
                                match knowdit_res {
                                    Ok(k) => {
                                        exit_code = k.exit_code;
                                        let (st_label, st_enum) = shadow_rust_controller::result_schema::classify_exit_code_status(exit_code);
                                        execution_status = st_label.to_string();
                                        exec_status_enum = st_enum;
                                        let tool_text = format!("{}\n{}", k.stdout, k.stderr);
                                        let knowdit_summary =
                                            VmExecutionBridge::parse_knowdit_engine_json_summary(
                                                &k.stdout,
                                            );
                                        raw_output = format!(
                                        "KNOWDIT:\n{}\nKNOWDIT_SUMMARY: status={} modules={} functions={} call_edges={} shared_objects={} skry_violations={} defect_patterns={}\nSUFFIX_CHAIN_LEN={}\ncall_graph_rc={}, type_graph_rc={}, internal_type_edges={}, static_findings={}",
                                        tool_text,
                                        knowdit_summary.status,
                                        knowdit_summary.modules_count,
                                        knowdit_summary.functions_count,
                                        knowdit_summary.call_edges_count,
                                        knowdit_summary.shared_objects_count,
                                        knowdit_summary.skry_violations_count,
                                        knowdit_summary.defect_patterns_count,
                                        chain_len, cg_rc, tg_rc, tg_edges, sa_findings
                                    );
                                        // Knowdit static/regex path hits are structural hints ONLY:
                                        // never promote directly to CounterexampleFound without dynamic/formal corroboration.
                                        // With 0 corroborated witness, honestly report Completed/NoWitness (reward=0.0).
                                        if exit_code == 0 {
                                            formal_verdict = FormalVerdict::NoWitness;
                                            if knowdit_output_has_finding(&tool_text)
                                                || knowdit_summary.has_static_signal()
                                            {
                                                static_structural_hint = true;
                                                static_hint_source = "Knowdit";
                                                raw_output.push_str(
                                                "\n[KnowditStructuralHint] static_graph_match=true (non-witness structural hint; requires dynamic/formal corroboration)",
                                            );
                                            }
                                        } else {
                                            formal_verdict = FormalVerdict::ToolError;
                                        }
                                    }
                                    Err(e) => {
                                        execution_status = "ToolUnavailable".to_string();
                                        exec_status_enum = ExecutionStatus::Unsupported;
                                        exit_code = 127;
                                        formal_verdict = FormalVerdict::ToolError;
                                        raw_output = e.to_string();
                                    }
                                }
                            }
                        }
                        measured_metrics = extract_measured_execution_metrics(
                            selected_arm,
                            &resolved_ctx,
                            &raw_output,
                        );
                        coverage_estimate = measured_metrics.coverage_estimate;
                        paths_explored = measured_metrics.paths_explored;
                        instructions_executed = measured_metrics.instructions_executed;
                    };
                    let parallax_fut = async {
                        if let Some(denial) = controller_tool_arm_blocked_for_role(
                            controller_node_role_string().as_deref(),
                            ToolArm::ParallaxForkReplay,
                        ) {
                            println!(
                                "[ControllerRoleGuard] PARALLAX side path denied: {}",
                                denial
                            );
                            return None;
                        }
                        // PKG-148: concrete PTB harvesting scans worker traces/dirs
                        // (blocking read_dir/read); relocate it to the blocking pool.
                        // A failed probe task yields no candidate PTB (nothing is
                        // fabricated), exactly like an empty worker dir.
                        let (candidate_ptb_opt, _harvested_trace_cnt) = {
                            let ptb_ctx = resolved_ctx.clone();
                            let ptb_binding = HarvestedPtbJobBinding::new(
                                active_seed.package_digest.clone(),
                                active_seed.target_module.clone(),
                                active_seed.target_function.clone(),
                                compiled_artifacts.property_id.clone(),
                                mission_key.clone(),
                            );
                            tokio::task::spawn_blocking(move || {
                                collect_concrete_candidate_ptb_for_target(&ptb_ctx, &ptb_binding)
                            })
                            .await
                            .unwrap_or((None, 0))
                        };
                        let mut pcfg =
                            shadow_rust_controller::parallax_fork::ParallaxForkConfig::default();
                        pcfg.grpc_endpoint = resolved_ctx.parallax_rpc.clone();
                        pcfg.vm_endpoint = resolved_ctx.parallax_rpc.clone();
                        pcfg.checkpoint_start = resolved_ctx.checkpoint;
                        pcfg.checkpoint_end = resolved_ctx.checkpoint.saturating_add(10);
                        pcfg.use_grpc_streaming = false;
                        let runner =
                            shadow_rust_controller::parallax_fork::ParallaxForkRunner::new(pcfg);
                        let coupled_protos = collect_coupled_replay_protocols(
                            &active_seed.target_protocol,
                            &markov_plan.matched_coupling_partners,
                            &auto_combo_candidates,
                        );
                        let proto_refs: Vec<&str> =
                            coupled_protos.iter().map(String::as_str).collect();
                        runner
                            .replay_checkpoints_with_candidate_ptb(
                                &mission_key,
                                Some(&proto_refs),
                                candidate_ptb_opt.as_deref(),
                                None,
                            )
                            .await
                            .ok()
                    };
                    let co_verifier_fut = async {
                        match selected_arm {
                            ToolArm::MovyFuzzer
                            | ToolArm::MovyConcolic
                            | ToolArm::SuiMoveProver
                            | ToolArm::CertoraCvlm => {
                                let co_verifier_arm = if is_ungrounded_free_var_smt(
                                    &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                ) {
                                    ToolArm::MoveScanner
                                } else {
                                    ToolArm::Z3Cvc5Smt
                                };
                                if let Some(denial) = controller_tool_arm_blocked_for_role(
                                    controller_node_role_string().as_deref(),
                                    co_verifier_arm,
                                ) {
                                    (
                                        "ControllerRoleGuard".to_string(),
                                        "role_blocked".to_string(),
                                        false,
                                        format!(
                                            "co-verifier {:?} denied: {}",
                                            co_verifier_arm, denial
                                        ),
                                    )
                                } else if is_ungrounded_free_var_smt(
                                    &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                ) {
                                    match VmExecutionBridge::run_movescanner_cli(pkg_path, None)
                                        .await
                                    {
                                        Ok(mr) => {
                                            let out = format!("{}\n{}", mr.stdout, mr.stderr);
                                            let ok = mr.exit_code != 127
                                                && movescanner_has_pattern_finding(&out);
                                            (
                                                "MoveScanner_Templates".to_string(),
                                                "movescanner_ast".to_string(),
                                                ok,
                                                out,
                                            )
                                        }
                                        Err(e) => (
                                            "MoveScanner_Templates".to_string(),
                                            "movescanner_ast".to_string(),
                                            false,
                                            e.to_string(),
                                        ),
                                    }
                                } else {
                                    // PKG-148: grounded SMT2 queue staging writes real files;
                                    // relocate it to the blocking pool (staged contents
                                    // unchanged).
                                    let alt_queue_ipc_dir = effective_ipc_dir.clone();
                                    let alt_queue_target = resolved_ctx.target_name.clone();
                                    let alt_queue_property = compiled_artifacts.property_id.clone();
                                    let alt_queue_theorem =
                                        compiled_artifacts.smtlib2_qf_bv256_theorem.clone();
                                    let _ = tokio::task::spawn_blocking(move || {
                                        stage_grounded_smt2_to_ipc_queue(
                                            &alt_queue_ipc_dir,
                                            &alt_queue_target,
                                            &alt_queue_property,
                                            &alt_queue_theorem,
                                            storage_isolated,
                                        )
                                    })
                                    .await;
                                    let smt_runner =
                                        ProverSmtRunner::new(ProverSmtConfig::default());
                                    match smt_runner
                                        .verify_spec(
                                            &module_id,
                                            &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                        )
                                        .await
                                    {
                                        Ok(r) => {
                                            if !r.verification_passed {
                                                if let Some(ref model_txt) = r.counterexample_trace
                                                {
                                                    // PKG-148: the /dev/shm probe moved from blocking
                                                    // `is_dir` to the async metadata probe (tokio::fs).
                                                    let seed_dir = if storage_isolated {
                                                        effective_ipc_dir.join("smt_seeds")
                                                    } else if VmExecutionBridge::path_is_dir_async(
                                                        std::path::Path::new("/dev/shm"),
                                                    )
                                                    .await
                                                    {
                                                        std::path::PathBuf::from(
                                                            "/dev/shm/shadow_smt_seeds",
                                                        )
                                                    } else {
                                                        std::env::temp_dir()
                                                            .join("shadow_smt_seeds")
                                                    };
                                                    if let Ok(gen_seed) = shadow_rust_controller::prover_smt::generate_bcs_seed_from_smt_model(
                                                        &compiled_artifacts.property_id,
                                                        model_txt,
                                                        &seed_dir,
                                                    ) {
                                                        let wit_u64: Vec<u64> = gen_seed.extracted_words.values().map(|w| w[0]).collect();
                                                        let wit_hex: Vec<String> = gen_seed.bcs_hex.values().cloned().collect();
                                                        // PKG-148: SAT witness/replay-seed
                                                        // persistence writes seed + witness
                                                        // files (blocking IO); relocate it to
                                                        // the blocking pool (files unchanged).
                                                        let _ = {
                                                            let pers3_ctx = resolved_ctx.clone();
                                                            let pers3_seed = active_seed.clone();
                                                            let pers3_ipc_dir = effective_ipc_dir.clone();
                                                            let pers3_property = compiled_artifacts.property_id.clone();
                                                            let pers3_witness = mission_key.clone();
                                                            let pers3_seed_path = std::path::PathBuf::from(&gen_seed.bcs_path);
                                                            let pers3_wit_u64 = wit_u64.clone();
                                                            let pers3_wit_hex = wit_hex.clone();
                                                            tokio::task::spawn_blocking(move || {
                                                                persist_sat_witness_and_replay_seed_to_target_pool(
                                                                    &pers3_ctx,
                                                                    &pers3_seed,
                                                                    &pers3_ipc_dir,
                                                                    &pers3_property,
                                                                    &pers3_witness,
                                                                    "smt",
                                                                    Some(pers3_seed_path.as_path()),
                                                                    &pers3_wit_u64,
                                                                    &pers3_wit_hex,
                                                                    storage_isolated,
                                                                )
                                                            })
                                                            .await
                                                        };
                                                    }
                                                }
                                            }
                                            let out = format_grounded_smt_witness_report(
                                                &r,
                                                &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                                &active_seed.target_protocol,
                                                &active_seed.target_module,
                                                &active_seed.target_function,
                                                &active_seed.package_digest,
                                            );
                                            (
                                                "Z3_cvc5_SMT".to_string(),
                                                "cvc5_z3_qf_bv256".to_string(),
                                                !r.verification_passed,
                                                out,
                                            )
                                        }
                                        Err(e) => (
                                            "Z3_cvc5_SMT".to_string(),
                                            "cvc5_z3_qf_bv256".to_string(),
                                            false,
                                            format!("{:?}", e),
                                        ),
                                    }
                                }
                            }
                            ToolArm::RevelaDecompile
                            | ToolArm::SkryDatalog
                            | ToolArm::SkryTreeSitter
                            | ToolArm::MoveScanner
                            | ToolArm::SuiEdssSensor
                            | ToolArm::Knowdit => {
                                // 2-Stage Promotion in the same cycle: static/decompiler hit -> targeted SuiMoveProver or MovyFuzzer
                                let co_verifier_arm = if has_companion_spec {
                                    ToolArm::SuiMoveProver
                                } else {
                                    ToolArm::MovyFuzzer
                                };
                                if let Some(denial) = controller_tool_arm_blocked_for_role(
                                    controller_node_role_string().as_deref(),
                                    co_verifier_arm,
                                ) {
                                    (
                                        "ControllerRoleGuard".to_string(),
                                        "role_blocked".to_string(),
                                        false,
                                        format!(
                                            "static-followup {:?} denied: {}",
                                            co_verifier_arm, denial
                                        ),
                                    )
                                } else if has_companion_spec {
                                    let mut prover_opts = shadow_rust_controller::vm_execution_bridge::SuiProverRunOptions::default();
                                    if !active_seed.target_function.trim().is_empty() {
                                        prover_opts
                                            .functions
                                            .push(active_seed.target_function.trim().to_string());
                                    }
                                    if !active_seed.target_module.trim().is_empty() {
                                        prover_opts
                                            .modules
                                            .push(active_seed.target_module.trim().to_string());
                                    }
                                    match VmExecutionBridge::run_sui_prover_cli_with_options(
                                        pkg_path,
                                        dyn_spec_dir_ref,
                                        &prover_opts,
                                    )
                                    .await
                                    {
                                        Ok(pr) => {
                                            let out = format!("{}\n{}", pr.stdout, pr.stderr);
                                            let (_rc, _verdict, prod_witness, _note, _prov) =
                                                classify_sui_prover_execution(
                                                    pr.exit_code,
                                                    &pr.stdout,
                                                    &pr.stderr,
                                                );
                                            (
                                                "Sui_Move_Prover".to_string(),
                                                "sui_move_prover_boogie".to_string(),
                                                prod_witness,
                                                out,
                                            )
                                        }
                                        Err(e) => (
                                            "Sui_Move_Prover".to_string(),
                                            "sui_move_prover_boogie".to_string(),
                                            false,
                                            e.to_string(),
                                        ),
                                    }
                                } else {
                                    if !controller_movy_fuzz_allowed_here() {
                                        ("ControllerRoleGuard".to_string(), "role_blocked".to_string(), false,
                                            "movy sui fuzz denied: role/host not explicitly authorized".to_string())
                                    } else {
                                        match VmExecutionBridge::run_movy_fuzzer_with_context(
                                            &resolved_ctx,
                                            20,
                                        )
                                        .await
                                        {
                                            Ok(mr) => {
                                                let out = format!("{}\n{}", mr.stdout, mr.stderr);
                                                let ok = mr.exit_code == 0
                                                    && movy_output_has_real_oracle_witness(&out);
                                                (
                                                    "Movy_Fuzzer".to_string(),
                                                    "movy_fuzzer_libafl".to_string(),
                                                    ok,
                                                    out,
                                                )
                                            }
                                            Err(e) => (
                                                "Movy_Fuzzer".to_string(),
                                                "movy_fuzzer_libafl".to_string(),
                                                false,
                                                e.to_string(),
                                            ),
                                        }
                                    }
                                }
                            }
                            _ => {
                                // PKG-162 R4: the co-verifier (secondary followup) Movy
                                // dispatch is a direct Main caller and is role-gated like
                                // every other Movy spawn (VM2: ZERO ALL Movy incl. the
                                // concolic followup witness).
                                if let Some(denial) = controller_tool_arm_blocked_for_role(
                                    controller_node_role_string().as_deref(),
                                    ToolArm::MovyConcolic,
                                ) {
                                    (
                                        "ControllerRoleGuard".to_string(),
                                        "role_blocked".to_string(),
                                        false,
                                        format!("movy concolic denied: {}", denial),
                                    )
                                } else {
                                    match VmExecutionBridge::run_movy_concolic_for_target_bounded(
                                        &resolved_ctx,
                                        &active_seed.target_module,
                                        &active_seed.target_function,
                                        Some(20),
                                    )
                                    .await
                                    {
                                        Ok(r) => {
                                            let out = format!("{}\n{}", r.stdout, r.stderr);
                                            let tr = shadow_rust_controller::framework_adapters::TreeTracerTraceReport::parse_from_trace_output(&out);
                                            let has_signal =
                                                !tr.inverted_candidate_offsets.is_empty()
                                                    || out.contains("INVERSION_SUCCESS")
                                                    || movy_output_has_real_oracle_witness(&out)
                                                    || extract_mist_deltas(&out)
                                                        .iter()
                                                        .any(|&d| d != 0);
                                            (
                                                "Movy_Concolic".to_string(),
                                                "movy_concolic_treetracer".to_string(),
                                                has_signal,
                                                out,
                                            )
                                        }
                                        Err(e) => (
                                            "Movy_Concolic".to_string(),
                                            "movy_concolic_treetracer".to_string(),
                                            false,
                                            e.to_string(),
                                        ),
                                    }
                                }
                            }
                        }
                    };
                    let slice_d_fut = async {
                        // PKG-163 REVIEW FIX (VM1 Movy export): the Slice D gate now
                        // checks the intended Movy export subcommand itself (VM1 keeps
                        // it; VM2 ZERO ALL Movy denies it) instead of gating the whole
                        // slice on the Revela fallback arm, which wrongly skipped the
                        // export on the dedicated Movy engine VM1.
                        let slice_d_role = controller_slice_d_export_role_decision(
                            controller_node_role_string().as_deref(),
                        );
                        if let SliceDExportRoleDecision::MovyExportRoleBlocked { denial } =
                            &slice_d_role
                        {
                            let outcome = shadow_rust_controller::vm_execution_bridge::ParallelSliceDOutcome {
                                mode: "role_blocked_movy_export",
                                exit_code: 126,
                                duration_ms: 0,
                                skipped: true,
                                skip_reason: Some(denial.clone()),
                                stdout: String::new(),
                                stderr: denial.clone(),
                            };
                            return (outcome, None);
                        }
                        let db_path = if storage_isolated {
                            let _ = tokio::fs::create_dir_all(&effective_ipc_dir).await;
                            effective_ipc_dir.join("movy_analysis.sqlite3")
                        } else {
                            let base_db = storage_router
                                .config
                                .base_data_dir
                                .join("movy_analysis.sqlite3");
                            if let Some(parent) = base_db.parent() {
                                let _ = tokio::fs::create_dir_all(parent).await;
                            }
                            base_db
                        };
                        let lint_opt = if iter_count % 3 == 1
                            && tokio::fs::try_exists(pkg_path.join("Move.toml"))
                                .await
                                .unwrap_or(false)
                        {
                            VmExecutionBridge::run_sui_compiler_build(pkg_path, &["--lint"])
                                .await
                                .ok()
                        } else {
                            None
                        };
                        if let SliceDExportRoleDecision::ExportOnlyRevelaBlocked { denial } =
                            &slice_d_role
                        {
                            // PKG-163 REVIEW FIX (VM1 Movy export): VM1 keeps its intended
                            // Movy `analysis export-repo-info` export; only the Revela
                            // fallback is denied by the role contract, so the slice runs
                            // export-only with structured skips instead of the fallback.
                            let slice_res = run_slice_d_movy_export_only(
                                pkg_path, &db_path, iter_count, denial,
                            )
                            .await;
                            return (slice_res, lint_opt);
                        }
                        let slice_res =
                            VmExecutionBridge::run_parallel_slice_d_repo_export_or_revela(
                                pkg_path, &db_path, iter_count,
                            )
                            .await;
                        (slice_res, lint_opt)
                    };

                    let (_, p_rep, co_res, (slice_d_res, sui_lint_res)) =
                        tokio::join!(primary_fut, parallax_fut, co_verifier_fut, slice_d_fut);
                    parallax_slice_report = p_rep;
                    precomputed_co_verifier = Some(co_res);
                    if let Some(lint_r) = sui_lint_res {
                        // PKG-147: report the TRUE non-benign warning count. The previous
                        // `.take(12)` cap hid every warning beyond the first 12 and froze the
                        // reported count at 12; the evidence block now binds the diagnostics to
                        // the linted package (so the failing source is identifiable on the next
                        // VM readback) and surfaces build failures that emit no `warning[`/
                        // `error[` diagnostics (e.g. unresolved Move dependency closures).
                        // Benign classification stays exactly `ValidationGate::is_benign_lint`.
                        let non_benign_count =
                            VmExecutionBridge::collect_sui_lint_non_benign_lines(
                                &lint_r.stdout,
                                &lint_r.stderr,
                            )
                            .len();
                        if let Some(lint_block) = VmExecutionBridge::build_sui_lint_evidence_block(
                            &pkg_path.display().to_string(),
                            lint_r.exit_code,
                            &lint_r.stdout,
                            &lint_r.stderr,
                            200,
                        ) {
                            raw_output.push_str(&lint_block);
                        }
                        println!(
                            "[Parallel Slice D] sui_move_build_lint pkg={} exit={} non_benign_warnings={} duration={}ms",
                            pkg_path.display(),
                            lint_r.exit_code,
                            non_benign_count,
                            lint_r.duration_ms
                        );
                    }
                    if slice_d_res.skipped {
                        println!(
                            "[Parallel Slice D] repo_export_or_revela skipped=true mode={} exit={} duration={}ms reason={}",
                            slice_d_res.mode,
                            slice_d_res.exit_code,
                            slice_d_res.duration_ms,
                            slice_d_res.skip_reason.as_deref().unwrap_or("none")
                        );
                    } else {
                        println!(
                            "[Parallel Slice D] repo_export_or_revela mode={} exit={} duration={}ms",
                            slice_d_res.mode, slice_d_res.exit_code, slice_d_res.duration_ms
                        );
                    }
                }

                if let Some(ref spec_dir) = generated_tmp_spec_dir {
                    let _ = tokio::fs::remove_dir_all(spec_dir).await;
                }

                let duration_ms = start_exec.elapsed().as_millis().max(1) as u64;

                let mut hasher = sha2::Sha256::new();
                hasher.update(raw_output.as_bytes());
                let raw_output_sha256 = format!("{:x}", hasher.finalize());

                // Corroboration check for static analyzer structural hints (MoveScanner / SkryDatalog / Knowdit):
                // Only promote a static/regex hint to witness_present=true when an independent
                // dynamic/formal co-verifier confirms a causal witness on the exact target!
                if !dry_run
                    && static_structural_hint
                    && !witness_present
                    && exec_status_enum == ExecutionStatus::Completed
                {
                    if let Some(ref co) = precomputed_co_verifier {
                        if co.2
                            && verify_causal_witness_match(
                                &active_seed.target_protocol,
                                &active_seed.target_module,
                                &active_seed.target_function,
                                &co.3,
                                &co.0,
                            )
                        {
                            witness_present = true;
                            formal_verdict = FormalVerdict::CounterexampleFound;
                            counterexample = Some(format!(
                                "{} structural hint corroborated by independent verifier {}",
                                static_hint_source, co.0
                            ));
                        }
                    }
                }

                let smt_ig_bits = if matches!(
                    selected_arm,
                    ToolArm::Z3Cvc5Smt | ToolArm::SuiMoveProver | ToolArm::CertoraCvlm
                ) && witness_present
                    && spec_provenance != "MODEL_TEMPLATE_UNGROUNDED"
                {
                    (branches_inverted.max(1) as f64 * 16.0).min(64.0)
                } else {
                    0.0
                };
                let _pre_gate_measured_reward =
                    shadow_rust_controller::scheduler::compute_grounded_execution_reward(
                        &execution_status,
                        exit_code,
                        formal_verdict.as_str(),
                        &spec_provenance,
                        witness_present,
                        (coverage_estimate.clamp(0.0, 1.0) * 10_000.0) as u32,
                        smt_ig_bits,
                        duration_ms,
                        60_000,
                        0.0,
                    );

                let mut exec_event = ExecutionEvent {
                    job_id: format!(
                        "JOB-EXEC-{}-{}-{}",
                        std::process::id(),
                        iter_count,
                        Utc::now().timestamp_millis()
                    ),
                    mission_id: mission_key.clone(),
                    arm: selected_arm.name().to_string(),
                    package_path: pkg_path.display().to_string(),
                    module_id: module_id.clone(),
                    execution_status: execution_status.clone(),
                    exit_code,
                    process_exit_code: exit_code,
                    formal_verdict: formal_verdict.as_str().to_string(),
                    spec_provenance: spec_provenance.clone(),
                    instructions_executed,
                    verified_targets: execution_event_verified_targets(
                        selected_arm,
                        sui_prover_telemetry.as_ref(),
                    ),
                    duration_ms,
                    witness_present,
                    counterexample: counterexample.clone(),
                    coverage_estimate,
                    reward: 0.0,
                    is_exploration,
                    timestamp: Utc::now().to_rfc3339(),
                    raw_output_sha256: raw_output_sha256.clone(),
                };

                // 6b. Pre-Gate Markov Transition (S3 -> S4 on live witness candidate; S3 -> S7 ONLY on formally verified/refuted safety, NEVER on UNPROVEN/Timeout/Error)
                if !dry_run && witness_present && exec_status_enum == ExecutionStatus::Completed {
                    let _ = markov_machine.transition(
                        shadow_rust_controller::scheduler_mmode::CampaignState::S4AnomalyFlagged,
                    );
                    markov_policy.record_transition(3, 4);
                } else if !dry_run
                    && exec_status_enum == ExecutionStatus::Completed
                    && formal_verdict == FormalVerdict::Verified
                {
                    let _ = markov_machine.transition(
                        shadow_rust_controller::scheduler_mmode::CampaignState::S7NegativeCache,
                    );
                    markov_policy.record_transition(3, 7);
                }

                let anchor_shared_objs: Vec<String> = parallax_slice_report
                    .as_ref()
                    .map(|p| {
                        p.observations
                            .iter()
                            .map(|o| o.dynamic_field_check.parent_object_id.clone())
                            .collect()
                    })
                    .unwrap_or_default();
                let executed_cross_protocol_ptb = parallax_slice_report.as_ref().is_some_and(|p| {
                    p.has_concrete_candidate_ptb() && p.protocols_evaluated.len() >= 2
                });
                cross_protocol_window.record_slice(
                    shadow_rust_controller::cross_protocol_correlator::CorrelationSlice {
                        checkpoint: resolved_ctx.checkpoint,
                        protocol: active_seed.target_protocol.clone(),
                        module_id: module_id.clone(),
                        parallax_report: parallax_slice_report.clone(),
                        prover_report: prover_slice_report.clone(),
                        static_taint_warnings: kuzu_hints.clone(),
                        shared_objects: anchor_shared_objs.clone(),
                        executed_cross_protocol_ptb,
                        recorded_at_utc: Utc::now().to_rfc3339(),
                    },
                );
                let corr_summary = cross_protocol_window.correlate_for_anchor(
                    resolved_ctx.checkpoint,
                    &active_seed.target_protocol,
                    &anchor_shared_objs,
                );
                let agg_report = corr_summary.synthesis_report;
                println!(
                    "  [MultiProtocolAggregator] Correlated protocols={:?} partners={:?} knowledge_corr={} exec_cross_ptb={} prover_passed={} slices={} novel_exploits={} highest_bounty_score={:.2}",
                    agg_report.protocols_correlated,
                    corr_summary.partner_protocols,
                    corr_summary.knowledge_correlation,
                    corr_summary.executed_cross_protocol_ptb,
                    corr_summary.prover_report_passed,
                    corr_summary.window_slices_used,
                    agg_report.novel_exploits_discovered.len(),
                    agg_report.highest_bounty_score
                );
                // PKG-20A / PKG-72: Synthesize concrete cross-protocol candidate PTB JSON + unsigned BCS seeds
                // into `<ipc_dir>/seeds/cross_protocol_ptb_*.json`, deduplicate via `HdcSignature4096` POPCNT
                // (outside Gate B/C), and persist into `ipc_cross_protocol_ptb_seeds` in `shadow_ipc_bus.sqlite3`.
                if !dry_run {
                    let cross_seeds_dir = effective_ipc_dir.join("seeds");
                    let emitted_cross_ptbs =
                        MultiProtocolAggregator::synthesize_and_emit_cross_protocol_ptb_seeds(
                            &cross_protocol_window,
                            &auto_combo_candidates,
                            &cross_seeds_dir,
                            resolved_ctx.checkpoint,
                        );
                    let mut hdc_persisted_ptbs = 0usize;
                    for s in &emitted_cross_ptbs {
                        if let Ok(raw_seed_str) = tokio::fs::read_to_string(&s.file_path).await {
                            let bcs_bytes =
                                serde_json::from_str::<serde_json::Value>(&raw_seed_str)
                                    .ok()
                                    .and_then(|v| {
                                        v.get("tx_bcs_hex")
                                            .and_then(|h| h.as_str())
                                            .map(String::from)
                                    })
                                    .and_then(|hex_s| {
                                        if hex_s.len() % 2 != 0 {
                                            return None;
                                        }
                                        (0..hex_s.len())
                                            .step_by(2)
                                            .map(|i| u8::from_str_radix(&hex_s[i..i + 2], 16).ok())
                                            .collect::<Option<Vec<u8>>>()
                                    })
                                    .unwrap_or_else(|| raw_seed_str.into_bytes());
                            if storage_router
                                .enqueue_cross_protocol_ptb_seed_with_hdc_dedup(
                                    &s.protocols,
                                    s.checkpoint,
                                    &bcs_bytes,
                                    false,
                                    &mut seen_cross_ptb_hdc_sigs,
                                    640,
                                )
                                .unwrap_or(false)
                            {
                                hdc_persisted_ptbs += 1;
                            }
                        }
                    }
                    if !emitted_cross_ptbs.is_empty() {
                        let seed_ids: Vec<&str> = emitted_cross_ptbs
                            .iter()
                            .map(|s| s.seed_id.as_str())
                            .collect();
                        println!(
                            "  [CrossProtocolPtbSynthesis] emitted={} hdc_bus_inserted={} dir={} ids={:?}",
                            emitted_cross_ptbs.len(),
                            hdc_persisted_ptbs,
                            cross_seeds_dir.display(),
                            seed_ids
                        );
                    }

                    // PKG-72: Feedback newly discovered tainted/diffed `module::function` items from
                    // Skry / tree-sitter AST / MoveScanner / Knowdit / Revela V1->V2 diff / sui lint / movy
                    // into `ipc_validation_queue` AND `movy_control_<target>.json` function scores for `t+1`.
                    let discovered_t1_fns = extract_discovered_module_functions_from_tool_output(
                        &raw_output,
                        &active_seed.target_protocol,
                        &active_seed.target_module,
                    );
                    if !discovered_t1_fns.is_empty() {
                        let (norm_tool, norm_fam) =
                            normalize_witness_tool_and_family(selected_arm.name());
                        let fam_mask = witness_family_bit(norm_fam);
                        let mut queued_t1 = 0usize;
                        let mut boosted_selectors: Vec<String> = Vec::new();
                        for (disc_mod, disc_fn) in discovered_t1_fns.iter().take(6) {
                            let sel = format!(
                                "{}::{}::{}/8500",
                                resolved_ctx.target_name, disc_mod, disc_fn
                            );
                            boosted_selectors.push(sel);
                            let t1_job =
                                shadow_rust_controller::storage_router::IpcValidationJobInput {
                                    job_id: format!(
                                        "T1-{}-{}-{}::{}",
                                        iter_count,
                                        sanitize_seed_tag(&resolved_ctx.target_name),
                                        disc_mod,
                                        disc_fn
                                    ),
                                    property_id: compiled_artifacts.property_id.clone(),
                                    target_protocol: active_seed.target_protocol.clone(),
                                    target_module: disc_mod.clone(),
                                    target_function: disc_fn.clone(),
                                    package_digest: active_seed.package_digest.clone(),
                                    checkpoint: resolved_ctx.checkpoint,
                                    primary_tool: norm_tool.to_string(),
                                    primary_family: norm_fam.to_string(),
                                    witness_families_mask: fam_mask,
                                    non_vacuous_verified: false,
                                    net_delta_usd: 0.0,
                                    bayes_confidence: compute_e1_enqueue_prior(norm_fam, true),
                                };
                            if storage_router
                                .enqueue_validation_job(&t1_job)
                                .unwrap_or(false)
                            {
                                queued_t1 += 1;
                            }
                        }
                        let _ = storage_router.write_movy_ipc_control_with_graph_weights(
                            &resolved_ctx.target_name,
                            active_seed,
                            selected_arm.name(),
                            selected_mission_score,
                            selected_arm_score,
                            active_arm_penalty,
                            &boosted_selectors,
                            &[],
                            selected_mission_visits,
                            selected_arm_score,
                            &kuzu_hints,
                            effective_atlas_e1_prior,
                        );
                        if queued_t1 > 0 {
                            println!(
                                "  [ClosedLoopT1Feedback] arm={} discovered_fns={} queued_ipc={} boosted_movy_control={}",
                                selected_arm.name(),
                                discovered_t1_fns.len(),
                                queued_t1,
                                boosted_selectors.len()
                            );
                        }
                    }
                }

                // 7. Genuine Disjoint Secondary Verification & 7-Rule Gate (Zero Mock Audit in Daemon)
                let mut verified_findings: Vec<NormalizedResult> = Vec::new();
                let mut technical_verified_sub_threshold: Vec<NormalizedResult> = Vec::new();
                let mut rejected_fps: Vec<(String, String)> = Vec::new();
                let mut witness_status = if witness_present {
                    "WITNESS_CANDIDATE".to_string()
                } else if static_structural_hint {
                    "STRUCTURAL_HINT_ONLY".to_string()
                } else if execution_status != "Completed" {
                    execution_status.clone()
                } else {
                    "CLEAN_EXECUTION".to_string()
                };

                if witness_present || static_structural_hint {
                    println!(
                        "[FrameworkValidation] witness_candidate digest={} provenance={} (single observations stay E1 until independent evidence)",
                        active_seed.package_digest, spec_provenance
                    );
                    let e1_dispatch_plan = cross_protocol_window.plan_e1_corroboration_for_anchor(
                        &trigger_engine,
                        selected_arm,
                        &active_seed.target_protocol,
                        &active_seed.target_module,
                        &active_seed.target_function,
                        &active_seed.package_digest,
                        &anchor_shared_objs,
                        has_grounded_smt,
                        has_companion_spec,
                        has_live_fork,
                    );
                    println!(
                        "[E1->E2 DisjointDispatch] primary={}({}) -> secondary={}({}) disjoint={} patched_control_rpc={} partners={:?}",
                        e1_dispatch_plan.primary_arm.name(),
                        e1_dispatch_plan.primary_family,
                        e1_dispatch_plan.secondary_arm.name(),
                        e1_dispatch_plan.secondary_family,
                        e1_dispatch_plan.families_strictly_disjoint,
                        e1_dispatch_plan.patched_control_rpc,
                        e1_dispatch_plan.partner_protocols
                    );
                    if !dry_run && e1_dispatch_plan.families_strictly_disjoint {
                        let (prim_canon, prim_fam) =
                            normalize_witness_tool_and_family(e1_dispatch_plan.primary_arm.name());
                        let job_input = e1_dispatch_plan.to_initial_e1_validation_job(
                            format!(
                                "E1-DISJOINT-{}-{}-{}",
                                iter_count,
                                sanitize_seed_tag(&resolved_ctx.target_name),
                                sanitize_seed_tag(e1_dispatch_plan.secondary_arm.name())
                            ),
                            compiled_artifacts.property_id.clone(),
                            resolved_ctx.checkpoint,
                            prim_canon,
                            prim_fam,
                            witness_family_bit(prim_fam),
                        );
                        let _ = storage_router.enqueue_validation_job(&job_input);
                    }
                }
                let mut cycle_witnesses: Vec<(String, String)> = Vec::new();
                if (witness_present || static_structural_hint)
                    && !active_seed.package_digest.trim().is_empty()
                {
                    cycle_witnesses.push((
                        selected_arm.name().to_string(),
                        active_seed.package_digest.clone(),
                    ));
                }
                let cycle_e1_validation = aggregate_framework_validation(
                    witness_present || static_structural_hint,
                    &FrameworkValidationEvidence {
                        target_digest: active_seed.package_digest.clone(),
                        witness_digests: cycle_witnesses,
                        provenance: spec_provenance.clone(),
                        synthetic: false,
                        ..FrameworkValidationEvidence::default()
                    },
                );
                last_real_validation_score = cycle_e1_validation.real_validation_score;
                if !cycle_e1_validation.parallel_verifier_dispatch.is_empty() {
                    let (prim_canon, prim_fam) =
                        normalize_witness_tool_and_family(selected_arm.name());
                    let prim_mask = witness_family_bit(prim_fam);
                    if !dry_run {
                        let _ = storage_router.enqueue_validation_job(
                            &shadow_rust_controller::storage_router::IpcValidationJobInput {
                                job_id: exec_event.job_id.clone(),
                                property_id: compiled_artifacts.property_id.clone(),
                                target_protocol: active_seed.target_protocol.clone(),
                                target_module: active_seed.target_module.clone(),
                                target_function: active_seed.target_function.clone(),
                                package_digest: active_seed.package_digest.clone(),
                                checkpoint: resolved_ctx.checkpoint,
                                primary_tool: prim_canon.to_string(),
                                primary_family: prim_fam.to_string(),
                                witness_families_mask: prim_mask,
                                non_vacuous_verified: false,
                                net_delta_usd: 0.0,
                                bayes_confidence: compute_e1_enqueue_prior(
                                    prim_fam,
                                    !cycle_e1_validation.parallel_verifier_dispatch.is_empty(),
                                ),
                            },
                        );
                    }
                    live_validation_queue.push(serde_json::json!({
                        "target": active_seed.target_protocol, "module": active_seed.target_module,
                        "function": active_seed.target_function, "digest": active_seed.package_digest,
                        "tier": cycle_e1_validation.tier,
                        "real_validation_score": cycle_e1_validation.real_validation_score,
                        "dispatch": cycle_e1_validation.parallel_verifier_dispatch,
                        "status": "pending_independent_validation"
                    }));
                }
                if !dry_run && witness_present && exec_status_enum == ExecutionStatus::Completed {
                    let initial_co = if let Some(pre) = precomputed_co_verifier.take() {
                        pre
                    } else {
                        ("None".to_string(), "none".to_string(), false, String::new())
                    };
                    let initial_match = initial_co.2
                        && verify_causal_witness_match(
                            &active_seed.target_protocol,
                            &active_seed.target_module,
                            &active_seed.target_function,
                            &initial_co.3,
                            &initial_co.0,
                        );
                    let (sec_tool, sec_family, raw_sec_ok, sec_stdout) = if initial_match {
                        initial_co
                    } else if matches!(
                        selected_arm,
                        ToolArm::Z3Cvc5Smt | ToolArm::MovyConcolic | ToolArm::MovyFuzzer
                    ) {
                        match VmExecutionBridge::run_movescanner_cli(pkg_path, None).await {
                            Ok(mr) => {
                                let out = format!("{}\n{}", mr.stdout, mr.stderr);
                                let ok =
                                    mr.exit_code != 127 && movescanner_has_pattern_finding(&out);
                                (
                                    "MoveScanner_Templates".to_string(),
                                    "movescanner_ast".to_string(),
                                    ok,
                                    out,
                                )
                            }
                            Err(_) => initial_co,
                        }
                    } else if matches!(
                        selected_arm,
                        ToolArm::MoveScanner
                            | ToolArm::SuiEdssSensor
                            | ToolArm::SkryDatalog
                            | ToolArm::SkryTreeSitter
                            | ToolArm::Knowdit
                            | ToolArm::RevelaDecompile
                    ) {
                        let mut prover_opts = shadow_rust_controller::vm_execution_bridge::SuiProverRunOptions::default();
                        if !active_seed.target_function.trim().is_empty() {
                            prover_opts
                                .functions
                                .push(active_seed.target_function.trim().to_string());
                        }
                        if !active_seed.target_module.trim().is_empty() {
                            prover_opts
                                .modules
                                .push(active_seed.target_module.trim().to_string());
                        }
                        let prover_res = match VmExecutionBridge::run_sui_prover_cli_with_options(
                            pkg_path,
                            dyn_spec_dir_ref,
                            &prover_opts,
                        )
                        .await
                        {
                            Ok(pr) => {
                                let out = format!("{}\n{}", pr.stdout, pr.stderr);
                                let (_rc, _verdict, prod_witness, _note, _prov) =
                                    classify_sui_prover_execution(
                                        pr.exit_code,
                                        &pr.stdout,
                                        &pr.stderr,
                                    );
                                (
                                    "Sui_Move_Prover".to_string(),
                                    "sui_move_prover_boogie".to_string(),
                                    prod_witness,
                                    out,
                                )
                            }
                            Err(_) => initial_co.clone(),
                        };
                        if prover_res.2
                            && verify_causal_witness_match(
                                &active_seed.target_protocol,
                                &active_seed.target_module,
                                &active_seed.target_function,
                                &prover_res.3,
                                &prover_res.0,
                            )
                        {
                            prover_res
                        } else if !is_ungrounded_free_var_smt(
                            &compiled_artifacts.smtlib2_qf_bv256_theorem,
                        ) {
                            let smt_runner = ProverSmtRunner::new(ProverSmtConfig::default());
                            match smt_runner
                                .verify_spec(
                                    &module_id,
                                    &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                )
                                .await
                            {
                                Ok(r) => (
                                    "Z3_cvc5_SMT".to_string(),
                                    "cvc5_z3_qf_bv256".to_string(),
                                    !r.verification_passed,
                                    format_grounded_smt_witness_report(
                                        &r,
                                        &compiled_artifacts.smtlib2_qf_bv256_theorem,
                                        &active_seed.target_protocol,
                                        &active_seed.target_module,
                                        &active_seed.target_function,
                                        &active_seed.package_digest,
                                    ),
                                ),
                                Err(_) => prover_res,
                            }
                        } else {
                            prover_res
                        }
                    } else {
                        initial_co
                    };

                    let causal_match = raw_sec_ok
                        && verify_causal_witness_match(
                            &active_seed.target_protocol,
                            &active_seed.target_module,
                            &active_seed.target_function,
                            &sec_stdout,
                            &sec_tool,
                        );
                    let sec_confirmed = raw_sec_ok && causal_match;
                    let mut combined_replay_trace = raw_output.clone();
                    let mut seed_replay_ok = false;
                    if !storage_isolated && sec_confirmed {
                        if let Some(seed_p) = resolved_ctx.seed_path.as_deref() {
                            if let Ok(json_seed_p) =
                                VmExecutionBridge::try_build_movy_fuzz_input_json_seed(
                                    seed_p,
                                    pkg_selector_ref.as_deref(),
                                    Some(&active_seed.target_module),
                                    Some(&active_seed.target_function),
                                )
                            {
                                let bridge = VmExecutionBridge::new(pkg_path);
                                if let Ok(rep) = bridge
                                    .replay_smt_seed_with_movy_full(
                                        pkg_path,
                                        &json_seed_p,
                                        resolved_ctx.env_bin_path.as_deref(),
                                        resolved_ctx.fuzz_meta_path.as_deref(),
                                    )
                                    .await
                                {
                                    let rep_txt = format!("{}\n{}", rep.stdout, rep.stderr);
                                    // Require real positive delta_mist or concrete oracle/invariant breach —
                                    // NEVER mark generic `"Trace"`/`"events"`/`"effects"`/`"MoveAbort"` as reproduced!
                                    seed_replay_ok = rep.exit_code == 0
                                        && (extract_mist_deltas(&rep_txt).iter().any(|&d| d > 0)
                                            || rep_txt.contains("VIOLATION")
                                            || rep_txt.contains("ASSERT_FAIL")
                                            || rep_txt.contains("TypedBugOracle")
                                            || rep_txt.contains("ProceedsOracle")
                                            || rep_txt.contains("PrecisionLossOracle")
                                            || rep_txt.contains("OverflowOracle"));
                                    combined_replay_trace.push('\n');
                                    combined_replay_trace.push_str(&rep_txt);
                                }
                            }
                        }
                    }
                    let (dynamic_usd, mut fork_reproduced) = compute_dynamic_extraction_usd(
                        &combined_replay_trace,
                        &sec_stdout,
                        parallax_slice_report.as_ref(),
                        2.0,
                    );
                    // Technical fork reproduction (E2) is strictly independent of the economic $100 threshold (E3)!
                    if seed_replay_ok {
                        fork_reproduced = true;
                    }

                    let mut candidate = NormalizedResult::default();
                    candidate.job_id = exec_event.job_id.clone();
                    candidate.property_id = compiled_artifacts.property_id.clone();
                    candidate.property_status = PropertyStatus::ViolationCandidate;
                    candidate.execution_status = ExecutionStatus::Completed;
                    candidate.target_protocol = active_seed.target_protocol.clone();
                    candidate.target_module = module_id.clone();
                    candidate.evaluated_tool = selected_arm.name().to_string();
                    let sec_tool_lc = sec_tool.to_ascii_lowercase();
                    candidate.secondary_tool = sec_tool;
                    candidate.dual_tool_confirmation = sec_confirmed;
                    candidate.primary_solver_family = arm_cap_profile.solver_family.clone();
                    candidate.secondary_solver_family = sec_family;
                    candidate.package_digest = active_seed.package_digest.clone();
                    candidate.tool_version = "v0.0.4-sovereign".to_string();
                    // Normalize truncated legacy `cp_<n>@0x1234567890` target_version prefixes to full
                    // 66-char `package_digest` so Rule 7 never falsely rejects valid Mainnet candidates,
                    // while genuinely mismatched digests still fail closed in `validate_anti_fp_rules`.
                    candidate.target_version = {
                        let raw_tv = active_seed.target_version.trim();
                        let pd = active_seed.package_digest.trim();
                        if raw_tv.is_empty() {
                            format!("cp_{}@{}", resolved_ctx.checkpoint, pd)
                        } else if let Some((prefix, emb)) = raw_tv.split_once('@') {
                            let emb_t = emb.trim();
                            if !pd.is_empty()
                                && emb_t.len() < pd.len()
                                && pd
                                    .to_ascii_lowercase()
                                    .starts_with(&emb_t.to_ascii_lowercase())
                            {
                                format!("{}@{}", prefix, pd)
                            } else {
                                raw_tv.to_string()
                            }
                        } else {
                            raw_tv.to_string()
                        }
                    };
                    candidate.coverage_scope = format!(
                        "{}::{} (checkpoint={})",
                        pkg_path.display(),
                        active_seed.target_function,
                        resolved_ctx.checkpoint
                    );
                    // Canonical Gate B Bayesian 2-Witness posterior using calibrated prior P(V) = 0.15
                    // (`docs/12 §5.1`, `docs/65 §2.2`, `math_recovery.rs:291`):
                    // - Dual disjoint confirmation: P = 0.934615 >= 0.9346 (passes Gate B)
                    // - Single unconfirmed witness: P = 0.3551 < 0.85 (fails closed)
                    candidate.p_bounty_score = if sec_confirmed {
                        shadow_rust_controller::result_schema::compute_calibrated_two_witness_posterior(
                            0.15,
                            &candidate.evaluated_tool,
                            &candidate.secondary_tool,
                        )
                    } else {
                        shadow_rust_controller::result_schema::compute_two_witness_posterior(
                            0.15, 0.78, 0.25, 0.50, 0.50,
                        )
                    };
                    candidate.delta_accum_usd = dynamic_usd;
                    candidate.gas_cost_usd = if instructions_executed > 0 {
                        (instructions_executed as f64 * 1e-7).clamp(0.005, 0.50)
                    } else {
                        0.05
                    };
                    let net_accum_usd = shadow_replay::compute_net_accumulation(
                        dynamic_usd,
                        candidate.gas_cost_usd,
                        0.0,
                    );
                    let replay_zoom_window = if corr_summary.executed_cross_protocol_ptb {
                        shadow_replay::TemporalZoomWindow::ShortTermCheckpoints
                    } else {
                        shadow_replay::TemporalZoomWindow::IntraPtb
                    };
                    candidate.formal_invariant_violated = sec_confirmed;
                    candidate.reproduced_on_fork = fork_reproduced && sec_confirmed;
                    candidate.capability_authorization_valid =
                        !active_spec.preconditions.iter().any(|p| {
                            let pl = p.to_lowercase();
                            pl.contains("dummy_admin_cap")
                                || pl.contains("unauthorized_admin")
                                || pl.contains("synthetic_capability")
                        });
                    let mut cand_refs = real_evidence_refs.clone();
                    cand_refs.push(format!("sha256:{}", exec_event.raw_output_sha256));
                    if let Some(ref rslug) = active_recombination_slug {
                        cand_refs.push(format!("recombination_slug:{}", rslug));
                    }
                    candidate.evidence_refs = cand_refs;
                    let ev_exec_status =
                        candidate.to_evidence_execution_status(duration_ms as f64 / 1000.0);
                    let ev_prop_status = candidate.to_evidence_property_status();
                    candidate.counterexample_witness = Some(serde_json::json!({
                        "trace": counterexample.clone().unwrap_or_default(),
                        "checkpoint": resolved_ctx.checkpoint,
                        "raw_output_sha256": exec_event.raw_output_sha256,
                        "net_accumulation_usd": net_accum_usd,
                        "temporal_zoom_window": format!("{:?}", replay_zoom_window),
                        "evidence_execution_status": ev_exec_status,
                        "evidence_property_status": ev_prop_status,
                    }));

                    let output_oracle_hits = raw_output
                        .lines()
                        .chain(sec_stdout.lines())
                        .filter(|l| {
                            l.contains("TypedBugOracle")
                                || l.contains("VIOLATION")
                                || l.contains("ASSERT_FAIL")
                                || l.contains("VIOLATED")
                                || l.contains('✅')
                                || l.contains('❌')
                                || l.contains("error: prover::")
                        })
                        .count();
                    let parallax_obs_count = parallax_slice_report
                        .as_ref()
                        .map(|p| p.observations.len())
                        .unwrap_or(0);
                    let oracle_assertions_checked =
                        if matches!(selected_arm, ToolArm::MovyFuzzer | ToolArm::MovyConcolic) {
                            (measured_metrics.paths_explored as usize)
                                .max(measured_metrics.abort_seeds as usize)
                                .max(output_oracle_hits)
                                .max(parallax_obs_count)
                        } else {
                            output_oracle_hits
                                .max(parallax_obs_count)
                                .max(measured_metrics.paths_explored as usize)
                        };
                    let vacuous_detected = has_vacuous_requires_for_execution(
                        selected_arm,
                        &raw_output,
                        sui_prover_telemetry.as_ref(),
                    ) || spec_provenance == "MODEL_TEMPLATE_UNGROUNDED";
                    let is_hot_potato_flash = flash_venue_opt.is_some()
                        || active_seed
                            .ptb_commands
                            .iter()
                            .any(|c| c.contains("flash") || c.contains("repay"));
                    let measured_entry_abort_rate = if measured_metrics.paths_explored > 0 {
                        Some(
                            (measured_metrics.abort_seeds as f64
                                / measured_metrics.paths_explored as f64)
                                .clamp(0.0, 1.0),
                        )
                    } else {
                        None
                    };
                    let measured_boogie_vcs = if selected_arm == ToolArm::SuiMoveProver {
                        sui_prover_telemetry
                            .as_ref()
                            .map(|report| report.boogie_vc_count as usize)
                    } else if sec_tool_lc.contains("prover") {
                        Some(
                            raw_output
                                .lines()
                                .chain(sec_stdout.lines())
                                .filter(|l| {
                                    l.contains('✅')
                                        || l.contains('❌')
                                        || l.contains("error: prover::")
                                })
                                .count(),
                        )
                    } else {
                        None
                    };
                    let measured_cvlm_hits =
                        if selected_arm == ToolArm::CertoraCvlm || sec_tool_lc.contains("cvlm") {
                            Some(
                                raw_output
                                    .lines()
                                    .chain(sec_stdout.lines())
                                    .filter(|l| {
                                        l.contains("VIOLATED")
                                            || l.contains("VERIFIED")
                                            || l.contains("Counterexample")
                                    })
                                    .count(),
                            )
                        } else {
                            None
                        };
                    candidate.telemetry = Some(FrameworkLogicTelemetry {
                        paths_explored: paths_explored as usize,
                        branches_inverted: branches_inverted as usize,
                        oracle_assertions_checked,
                        vacuous_requires_check: vacuous_detected,
                        solver_family: selected_arm.name().to_string(),
                        hot_potato_paired: if is_hot_potato_flash {
                            Some(true)
                        } else {
                            None
                        },
                        entry_abort_rate: measured_entry_abort_rate,
                        boogie_vc_count: measured_boogie_vcs,
                        cvlm_assert_hit_count: measured_cvlm_hits,
                    });

                    let gate_report = apply_phi_anti_fp_filter(&[candidate], &[]);
                    verified_findings = gate_report.passed_verified_findings;
                    let fork_was_executed = fork_reproduced || parallax_slice_report.is_some();
                    rejected_fps = gate_report
                        .rejected_false_positives
                        .into_iter()
                        .filter(|(_, r)| {
                            !r.contains("SINGLE_TOOL_UNCONFIRMED")
                                && (fork_was_executed || !r.contains("FORK_REPLAY_FAILED"))
                        })
                        .collect();
                    for (rejected_id, reason) in &rejected_fps {
                        eprintln!(
                            "[Anti-FP Gate Blocked] Candidate {}: {}",
                            rejected_id, reason
                        );
                    }
                    witness_status = if !verified_findings.is_empty() {
                        "WITNESS_CONFIRMED".to_string()
                    } else if !rejected_fps.is_empty() {
                        "WITNESS_REJECTED_FP".to_string()
                    } else {
                        "PENDING_FORK_REPLAY".to_string()
                    };
                    println!(
                        "[Anti-FP Gate] 7-Rule Verdict: {} verified, {} rejected (status={})",
                        verified_findings.len(),
                        rejected_fps.len(),
                        witness_status
                    );
                }

                // PKG-175 T8 FALSE-PROMOTION-FIX: load the coupled `:9006` patched-control
                // attestation once for BOTH the queue-drain and Gate-D paths. A resolver digest
                // is only discovery state and never substitutes for this attestation.
                let patched_control_attestation: Option<serde_json::Value> = {
                    let att_path = storage_router
                        .effective_ipc_dir()
                        .join("parallax_9006_patch_attestation.json");
                    tokio::fs::read_to_string(&att_path)
                        .await
                        .ok()
                        .and_then(|raw| serde_json::from_str(&raw).ok())
                };

                // 8. ValidationGate + StrictGateVerdict Evaluation & StorageRouter Writeback & Post-Gate Markov/MAP-Elites & UCB1 Telemetry
                if !dry_run {
                    let claim_batch = std::env::var("SHADOW_VALIDATION_CLAIM_BATCH")
                        .ok()
                        .and_then(|v| v.trim().parse::<usize>().ok())
                        .filter(|&n| n >= 1)
                        .unwrap_or(32);
                    if let Ok(claimed_jobs) = storage_router
                        .claim_pending_validation_jobs("shadow-rust-controller", claim_batch)
                    {
                        for job in claimed_jobs {
                            println!(
                                "[IpcValidationQueue] Claimed pending job={} protocol={} module={} fn={} checkpoint={} primary={}/{}",
                                job.job_id,
                                job.target_protocol,
                                job.target_module,
                                job.target_function,
                                job.checkpoint,
                                job.primary_tool,
                                job.primary_family
                            );
                            let entry = serde_json::json!({
                                "job_id": job.job_id,
                                "target": job.target_protocol,
                                "module": job.target_module,
                                "function": job.target_function,
                                "digest": job.package_digest,
                                "checkpoint": job.checkpoint,
                                "tier": job.evidence_tier,
                                "status": job.status,
                                "claimed_by": "shadow-rust-controller",
                            });
                            if !live_validation_queue.iter().any(|v| {
                                v.get("job_id").and_then(|x| x.as_str())
                                    == Some(job.job_id.as_str())
                            }) {
                                live_validation_queue.push(entry);
                            }
                            if shadow_rust_controller::parallax_fork::CapabilityGuard::is_struct_or_type_identifier(&job.target_function)
                                || !shadow_rust_controller::parallax_fork::CapabilityGuard::is_valid_callable_function_name(&job.target_function)
                            {
                                let _ = storage_router.complete_validation_job(
                                    &shadow_rust_controller::storage_router::IpcValidationJobOutcome {
                                        job_id: job.job_id.clone(),
                                        secondary_tool: Some("CapabilityGuard".to_string()),
                                        secondary_family: Some("struct_type_filter".to_string()),
                                        witness_families_mask: job.witness_families_mask,
                                        non_vacuous_verified: false,
                                        status: "UNPROVEN".to_string(),
                                        patched_control_executed: false,
                                        patched_control: "NON_CALLABLE_STRUCT".to_string(),
                                        evidence_tier: "NONE".to_string(),
                                        net_delta_usd: 0.0,
                                        patched_profit_usd: None,
                                        bayes_confidence: 0.0,
                                        verifier_signoff: false,
                                    },
                                );
                                continue;
                            }
                            // Persisted patched profits are historical telemetry only. Always use
                            // the fresh control below; only its attested verdict may promote the job.
                            let mut sec_tool = job.secondary_tool.clone();
                            let mut sec_fam = job.secondary_family.clone();
                            let mut mask = job.witness_families_mask;
                            let mut non_vac = job.non_vacuous_verified;
                            if (sec_tool.is_none()
                                || sec_fam.as_deref() == Some(&job.primary_family))
                                && job.primary_family != "smt"
                            {
                                if let Some(smt_solver) = storage_router
                                    .find_matching_grounded_smt_witness(
                                        &job.package_digest,
                                        &job.target_module,
                                        &job.target_function,
                                    )
                                {
                                    sec_tool = Some(smt_solver);
                                    sec_fam = Some("smt".to_string());
                                    mask |= witness_family_bit("smt");
                                    non_vac = true;
                                }
                            }
                            let mut disjoint_ok = sec_tool.is_some()
                                && sec_fam
                                    .as_deref()
                                    .is_some_and(|sf| sf != job.primary_family)
                                && mask.count_ones() >= 2
                                && non_vac;
                            // PKG-175 T8 (missing link): the E1->E2 disjoint dispatch
                            // plans a second witness of a DIFFERENT family
                            // (`PARALLAX_Fork_Replay`) for an SMT-primary E1 anchor. The
                            // queue drain previously only synthesised an SMT secondary and
                            // only for non-SMT primaries, so an SMT-primary job never formed
                            // the disjoint pair and the coupled :9006 patched negative control
                            // never executed. Enter the coupled differential block for such
                            // jobs and execute the planned second witness (the UNPATCHED fork
                            // replay of the harvested concrete candidate PTB) before :9006.
                            let smt_primary_planned_secondary =
                                !disjoint_ok && sec_tool.is_none() && job.primary_family == "smt";
                            let mut completed = false;
                            if disjoint_ok || smt_primary_planned_secondary {
                                let proto_key = if !job.target_protocol.trim().is_empty() {
                                    job.target_protocol.as_str()
                                } else {
                                    job.target_module.as_str()
                                };
                                // PKG-148: the queue-drain target resolution + concrete
                                // PTB harvest are blocking filesystem walks; relocate them
                                // to the blocking pool (results unchanged; a failed
                                // harvest task yields no candidate - nothing is
                                // fabricated).
                                let job_ctx = {
                                    let drain_proto_key = proto_key.to_string();
                                    let drain_package = package.clone();
                                    tokio::task::spawn_blocking(move || {
                                        VmExecutionBridge::resolve_target_package_and_snapshot(
                                            &drain_proto_key,
                                            std::path::Path::new(&drain_package),
                                        )
                                    })
                                    .await
                                    .expect("PKG-148 queue target resolution blocking task failed")
                                };
                                let (mut ctrl_raw, _) = {
                                    let drain_ptb_ctx = job_ctx.clone();
                                    // R2 (2026-12-31): bind the harvest to the ORIGINAL
                                    // witness id (the producing mission key, under which
                                    // the seed docs are persisted) - never the validation
                                    // job id, which no persisted doc carries.
                                    let drain_ptb_binding =
                                        HarvestedPtbJobBinding::for_original_witness(
                                            job.package_digest.clone(),
                                            job.target_module.clone(),
                                            job.target_function.clone(),
                                            job.property_id.clone(),
                                            mission_key.clone(),
                                        );
                                    tokio::task::spawn_blocking(move || {
                                        collect_concrete_candidate_ptb_for_target(
                                            &drain_ptb_ctx,
                                            &drain_ptb_binding,
                                        )
                                    })
                                    .await
                                    .unwrap_or((None, 0))
                                };
                                if ctrl_raw.is_none() && proto_key != job.target_module.as_str() {
                                    let mod_ctx = {
                                        let drain_module_key = job.target_module.clone();
                                        let drain_package = package.clone();
                                        tokio::task::spawn_blocking(move || {
                                                VmExecutionBridge::resolve_target_package_and_snapshot(
                                                    &drain_module_key,
                                                    std::path::Path::new(&drain_package),
                                                )
                                            })
                                            .await
                                            .expect("PKG-148 queue module target resolution blocking task failed")
                                    };
                                    ctrl_raw = {
                                        let mod_ptb_ctx = mod_ctx.clone();
                                        // R2 (2026-12-31): original-witness binding (see
                                        // drain_ptb_binding above) - never the validation
                                        // job id.
                                        let mod_ptb_binding =
                                            HarvestedPtbJobBinding::for_original_witness(
                                                job.package_digest.clone(),
                                                job.target_module.clone(),
                                                job.target_function.clone(),
                                                job.property_id.clone(),
                                                mission_key.clone(),
                                            );
                                        tokio::task::spawn_blocking(move || {
                                            collect_concrete_candidate_ptb_for_target(
                                                &mod_ptb_ctx,
                                                &mod_ptb_binding,
                                            )
                                            .0
                                        })
                                        .await
                                        .unwrap_or(None)
                                    };
                                }
                                let ctrl_bcs: Option<Vec<u8>> = ctrl_raw.as_deref().and_then(|raw| {
                                        if ParallaxForkRunner::is_structural_transaction_data_v1(raw) {
                                            Some(raw.to_vec())
                                        } else {
                                            ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(raw)
                                        }
                                    });
                                // PKG-175 T8 (missing link): execute the planned disjoint
                                // second witness (UNPATCHED fork replay of the harvested
                                // concrete candidate PTB) for an SMT-primary E1 anchor, so the
                                // two-witness pair forms and the coupled :9006 patched control
                                // below actually runs.
                                if smt_primary_planned_secondary && !disjoint_ok {
                                    if let Some(raw_bcs) = ctrl_bcs.as_deref() {
                                        let unpatched_verdict =
                                                shadow_rust_controller::framework_adapters::FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs(
                                                    &format!("{}_smt_parallax_secondary", job.job_id),
                                                    &job.property_id,
                                                    &job.target_module,
                                                    2,
                                                    0.0,
                                                    &resolved_ctx.parallax_rpc,
                                                    Some(raw_bcs),
                                                )
                                                .await;
                                        // R2 (2026-12-31): the unpatched secondary
                                        // replay is only a disjoint second witness when it
                                        // is checkpoint-bound to the queue job's pinned
                                        // checkpoint (extracted, wired queue-verification
                                        // predicate; no new crate).
                                        if shadow_rust_controller::framework_adapters::FullForkPtbVerifier::unpatched_secondary_witness_bound_to_job_checkpoint(
                                            &unpatched_verdict,
                                            job.checkpoint,
                                        ) {
                                                sec_tool = Some("PARALLAX_Fork_Replay".to_string());
                                                sec_fam = Some("parallax".to_string());
                                                mask |= witness_family_bit("parallax");
                                                non_vac = true;
                                                disjoint_ok = true;
                                            } else {
                                                eprintln!(
                                                    "[SecondaryWitnessBinding] job={} blocked (grpc_status={} verified_at_checkpoint={} job_checkpoint={})",
                                                    job.job_id,
                                                    unpatched_verdict.grpc_status,
                                                    unpatched_verdict.verified_at_checkpoint,
                                                    job.checkpoint
                                                );
                                            }
                                    }
                                }
                                if let Some(raw_bcs) = ctrl_bcs.as_deref() {
                                    let ctrl_verdict =
                                            shadow_rust_controller::framework_adapters::FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs(
                                                &format!("{}_queue_ctrl_patched", job.job_id),
                                                &job.property_id,
                                                &job.target_module,
                                                2,
                                                0.0,
                                                &shadow_rust_controller::framework_adapters::FullForkPtbVerifier::get_patched_fork_url(),
                                                Some(raw_bcs),
                                            )
                                            .await;
                                    let eff_bayes_ctrl = compute_two_witness_bayesian_posterior(
                                        job.bayes_confidence,
                                        mask,
                                        true,
                                        true,
                                        true,
                                    );
                                    // PKG-175 T8 FALSE-PROMOTION-FIX: a `:9006` control may
                                    // only count as a positive effect when it REALLY
                                    // confirmed with concrete effects AND the patched fork
                                    // is a PROVEN, target-bound, checkpoint-matched,
                                    // compiled-patch-bound E2 control.
                                    let ctrl_concrete = shadow_rust_controller::framework_adapters::FullForkPtbVerifier::fork_status_is_concrete_effect(
                                        &ctrl_verdict.grpc_status,
                                    );
                                    let (ctrl_profit, pc_gate_reason) =
                                            shadow_rust_controller::framework_adapters::FullForkPtbVerifier::evaluate_patched_control_measurement(
                                                patched_control_attestation.as_ref(),
                                                &job.package_digest,
                                                job.checkpoint,
                                                &ctrl_verdict,
                                            );
                                    let pc_gate_ok = ctrl_profit.is_some();
                                    if !(ctrl_concrete && pc_gate_ok) {
                                        eprintln!(
                                                "[PatchedControlGate] job={} blocked (concrete={} gate_ok={} reason={} grpc_status={})",
                                                job.job_id,
                                                ctrl_concrete,
                                                pc_gate_ok,
                                                pc_gate_reason,
                                                ctrl_verdict.grpc_status
                                            );
                                    }
                                    if let Some(ctrl_profit) = ctrl_profit {
                                        if ctrl_profit > 0.0 {
                                            let _ = storage_router.complete_validation_job(
                                                    &shadow_rust_controller::storage_router::IpcValidationJobOutcome {
                                                        job_id: job.job_id.clone(),
                                                        secondary_tool: sec_tool.clone(),
                                                        secondary_family: sec_fam.clone(),
                                                        witness_families_mask: mask,
                                                        non_vacuous_verified: false,
                                                        status: "FALSIFIED".to_string(),
                                                        patched_control_executed: true,
                                                        patched_control: "REPRODUCED_FP".to_string(),
                                                        evidence_tier: "NONE".to_string(),
                                                        net_delta_usd: job.net_delta_usd,
                                                        patched_profit_usd: Some(ctrl_profit),
                                                        bayes_confidence: job.bayes_confidence,
                                                        verifier_signoff: false,
                                                    },
                                                );
                                            completed = true;
                                        } else if ctrl_profit <= 0.0
                                            && eff_bayes_ctrl.is_finite()
                                            && eff_bayes_ctrl >= 0.9346
                                            && mask.count_ones() >= 2
                                        {
                                            let _ = storage_router.complete_validation_job(
                                                    &shadow_rust_controller::storage_router::IpcValidationJobOutcome {
                                                        job_id: job.job_id.clone(),
                                                        secondary_tool: sec_tool.clone(),
                                                        secondary_family: sec_fam.clone(),
                                                        witness_families_mask: mask,
                                                        non_vacuous_verified: true,
                                                        status: "VERIFIED_E2".to_string(),
                                                        patched_control_executed: true,
                                                        patched_control: "ZERO_LOSS_PASS".to_string(),
                                                        evidence_tier: "E2".to_string(),
                                                        net_delta_usd: job.net_delta_usd,
                                                        patched_profit_usd: Some(0.0),
                                                        bayes_confidence: eff_bayes_ctrl,
                                                        verifier_signoff: false,
                                                    },
                                                );
                                            completed = true;
                                        }
                                    }
                                }
                            }
                            if !completed {
                                let pkg_dir = std::path::Path::new(&package);
                                let v1_cand = pkg_dir.join("v1.move");
                                let v2_cand = pkg_dir.join("v2.move");
                                // PKG-148: the version-skew source probes moved from
                                // blocking `is_file` to the async metadata probe
                                // (tokio::fs), keeping exact `is_file` semantics.
                                let v1_present =
                                    VmExecutionBridge::path_is_file_async(&v1_cand).await;
                                let v2_present =
                                    VmExecutionBridge::path_is_file_async(&v2_cand).await;
                                if v1_present && v2_present {
                                    if let Ok(skew_rep) = shadow_rust_controller::ipc_validation_queue::run_w2_version_skew_upgrade_diff_hook(
                                            &job.target_protocol,
                                            &v1_cand,
                                            &v2_cand,
                                        ) {
                                            println!("  [IpcValidationQueue W2_VERSION_SKEW] {}", skew_rep.summary);
                                        }
                                }
                                // PKG-148: the queue-drain manifest probe moved from
                                // blocking `is_file` to the async metadata probe.
                                let drain_pkg_has_manifest = VmExecutionBridge::path_is_file_async(
                                    &pkg_dir.join("Move.toml"),
                                )
                                .await;
                                if !disjoint_ok && drain_pkg_has_manifest {
                                    if let Ok(prover_out) = shadow_rust_controller::ipc_validation_queue::synthesize_and_run_sui_prover_msl_spec(
                                            pkg_dir,
                                            &job.target_module,
                                            &job.target_function,
                                            "",
                                            10,
                                        )
                                        .await
                                        {
                                            if prover_out.executed && prover_out.exit_code == 0 {
                                                sec_tool = Some("SuiProver".to_string());
                                                sec_fam = Some("prover".to_string());
                                                mask |= witness_family_bit("prover");
                                                non_vac = true;
                                            }
                                        }
                                }
                                // Keep untested E1 jobs PENDING for shadow-ptb-verifier / secondary SMT dispatch
                                // instead of prematurely stamping UNPROVEN + NOT_RUN.
                                let _ = storage_router.complete_validation_job(
                                        &shadow_rust_controller::storage_router::IpcValidationJobOutcome {
                                            job_id: job.job_id.clone(),
                                            secondary_tool: sec_tool,
                                            secondary_family: sec_fam,
                                            witness_families_mask: mask,
                                            non_vacuous_verified: non_vac,
                                            status: "PENDING".to_string(),
                                            patched_control_executed: false,
                                            patched_control: "NOT_RUN".to_string(),
                                            evidence_tier: "E1".to_string(),
                                            net_delta_usd: job.net_delta_usd,
                                            patched_profit_usd: None,
                                            bayes_confidence: compute_e1_enqueue_prior(&job.primary_family, non_vac),
                                            verifier_signoff: false,
                                        },
                                    );
                            }
                        }
                    }
                }
                let mut strictly_verified = Vec::new();
                let mut cycle_helix_storage_routing: Option<HelixStorageRoutingDecision> = None;
                let mut cycle_patched_control = "NOT_RUN".to_string();
                let gate_d_tripped = circuit_breaker.status
                    == shadow_rust_controller::scheduler::CircuitBreakerStatus::Tripped;
                // PKG-148: the Gate-D registry read is a blocking file read; relocate
                // it to the blocking pool. A failed task yields the same default gate as
                // a missing registry file (fail-closed).
                let validation_gate = tokio::task::spawn_blocking(|| {
                    ValidationGate::from_registry_file(std::path::Path::new(
                        "data/knowledge/sui_mainnet_live_registry.json",
                    ))
                    .unwrap_or_default()
                })
                .await
                .unwrap_or_default();
                for mut vf in verified_findings {
                    // Gate-D harvest is finding-local: property_id and package_digest come
                    // from the finding itself. R2 (2026-12-31): the witness id is the
                    // ORIGINAL witness id (the producing mission key - verified_findings in
                    // this cycle are exactly the current mission's candidate, and its seed
                    // docs are persisted under that key), never the validation job id; and
                    // the module name is resolved from the finding's qualified
                    // 'protocol::module::function' id to the bare module the persisted
                    // docs carry.
                    let (collected_gate_ptb_raw, _gate_ptb_cnt) = {
                        let gate_ptb_ctx = resolved_ctx.clone();
                        let gate_module = shadow_rust_controller::framework_adapters::FullForkPtbVerifier::bare_module_from_qualified_module_id(&vf.target_module).to_string();
                        let gate_ptb_binding =
                            HarvestedPtbJobBinding::for_original_witness(
                                vf.package_digest.clone(),
                                gate_module,
                                active_seed.target_function.clone(),
                                vf.property_id.clone(),
                                mission_key.clone(),
                            );
                        tokio::task::spawn_blocking(move || {
                            collect_concrete_candidate_ptb_for_target(
                                &gate_ptb_ctx,
                                &gate_ptb_binding,
                            )
                        })
                        .await
                        .unwrap_or((None, 0))
                    };
                    let (gate_candidate_bcs, bcs_reject_reason) =
                        ParallaxForkRunner::classify_candidate_bcs_or_reason(
                            collected_gate_ptb_raw.as_deref(),
                        );
                    // Patched-control evidence is finding-local. Never carry a previous
                    // finding's ZERO_LOSS_PASS/REPRODUCED_FP into a blocked or unrun control.
                    cycle_patched_control = "NOT_RUN".to_string();
                    // F-42 / F-43: Pass genuine unsigned BCS TransactionData::V1 bytes (never hardcoded None)
                    // and enforce FullForkPtbVerifier's live verdict directly on StrictGateVerdict!
                    let full_fork_verdict =
                        shadow_rust_controller::framework_adapters::FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs(
                            &vf.job_id,
                            &vf.property_id,
                            &vf.target_module,
                            active_seed.ptb_commands.len().max(2),
                            vf.delta_accum_usd,
                            &resolved_ctx.parallax_rpc,
                            gate_candidate_bcs.as_deref(),
                        )
                        .await;
                    if full_fork_verdict.technical_verified
                        && full_fork_verdict.net_balance_delta_usd.is_finite()
                    {
                        vf.reproduced_on_fork = true;
                        // Never retain an upstream estimated profit as a measured E3 replay.
                        vf.delta_accum_usd = full_fork_verdict.net_balance_delta_usd;
                    } else {
                        vf.delta_accum_usd = 0.0;
                    }
                    let mut witness_digests: Vec<(String, String)> =
                        vec![(vf.evaluated_tool.clone(), vf.package_digest.clone())];
                    if vf.dual_tool_confirmation
                        && !vf.secondary_tool.trim().is_empty()
                        && vf.secondary_tool != "None"
                    {
                        witness_digests
                            .push((vf.secondary_tool.clone(), vf.package_digest.clone()));
                    }
                    if full_fork_verdict.technical_verified
                        && full_fork_verdict.net_balance_delta_usd.is_finite()
                    {
                        witness_digests
                            .push(("PARALLAX-Replay".to_string(), vf.package_digest.clone()));
                    }
                    // Historical store values are telemetry, never evidence. Only the fresh,
                    // attested :9006 measurement below may populate this Option.
                    let mut measured_patched_profit = None;
                    let patched_ctrl_digest = if !dry_run {
                        shadow_rust_controller::mission_filter::resolve_distinct_patched_control_digest(
                            &resolved_ctx.target_name,
                            &vf.package_digest,
                            &storage_router.config.base_data_dir,
                        )
                    } else {
                        None
                    };
                    if !dry_run && patched_ctrl_digest.is_none() {
                        cycle_patched_control = "UNPATCHED_CONTROL_STATE_SKIPPED".to_string();
                    }
                    if !dry_run
                        && patched_ctrl_digest.is_some()
                        && witness_digests.len() >= 2
                        && gate_candidate_bcs.is_some()
                    {
                        let patched_ctrl_verdict =
                            shadow_rust_controller::framework_adapters::FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs(
                                &format!("{}_patched_ctrl_fork", vf.job_id),
                                &vf.property_id,
                                &vf.target_module,
                                active_seed.ptb_commands.len().max(2),
                                0.0,
                                &shadow_rust_controller::framework_adapters::FullForkPtbVerifier::get_patched_fork_url(),
                                gate_candidate_bcs.as_deref(),
                            )
                            .await;
                        let (patched_profit, pc_gate_reason) =
                            shadow_rust_controller::framework_adapters::FullForkPtbVerifier::evaluate_patched_control_measurement(
                                patched_control_attestation.as_ref(),
                                &vf.package_digest,
                                full_fork_verdict.verified_at_checkpoint,
                                &patched_ctrl_verdict,
                            );
                        if let Some(profit) = patched_profit {
                            measured_patched_profit = Some(profit);
                        } else {
                            eprintln!(
                                "[PatchedControlGate] Gate-D job={} blocked (reason={} grpc_status={} verified_at_checkpoint={})",
                                vf.job_id,
                                pc_gate_reason,
                                patched_ctrl_verdict.grpc_status,
                                patched_ctrl_verdict.verified_at_checkpoint
                            );
                        }
                    }
                    let verifier_signed_off = if !dry_run {
                        storage_router.has_verifier_signoff(&vf.job_id)
                    } else {
                        false
                    };
                    let measured_checkpoint = (full_fork_verdict.verified_at_checkpoint > 0)
                        .then_some(full_fork_verdict.verified_at_checkpoint);
                    let unpatched_profit = if full_fork_verdict.technical_verified
                        && vf.delta_accum_usd.is_finite()
                        && vf.delta_accum_usd > 0.0
                    {
                        Some(vf.delta_accum_usd)
                    } else {
                        None
                    };
                    let patched_reproduced_fp = measured_patched_profit.is_some_and(|p| p > 0.0);
                    if patched_reproduced_fp {
                        cycle_patched_control = "REPRODUCED_FP".to_string();
                    } else if measured_patched_profit.is_some_and(|p| p.is_finite() && p <= 0.0)
                        && cycle_patched_control != "REPRODUCED_FP"
                    {
                        cycle_patched_control = "ZERO_LOSS_PASS".to_string();
                    }
                    let effective_patched_profit = compute_effective_patched_profit_usd(
                        measured_patched_profit,
                        full_fork_verdict.technical_verified,
                        &cycle_patched_control,
                        // Resolver state is not an attestation. Without a real measurement the
                        // technical-witness fallback must not synthesize an effective zero profit.
                        false,
                        patched_reproduced_fp,
                    );
                    let real_gate = aggregate_framework_validation(
                        true,
                        &FrameworkValidationEvidence {
                            target_digest: vf.package_digest.clone(),
                            witness_digests,
                            patched_profit_usd: effective_patched_profit,
                            unpatched_profit_usd: unpatched_profit,
                            parallax_mainnet_fork_reproduced: full_fork_verdict.technical_verified
                                && full_fork_verdict.net_balance_delta_usd.is_finite(),
                            verifier_signed_off,
                            checkpoint: measured_checkpoint,
                            provenance: spec_provenance.clone(),
                            synthetic: false,
                        },
                    );
                    last_real_validation_score =
                        last_real_validation_score.max(real_gate.real_validation_score);
                    println!(
                        "[FullForkPtbVerifier] candidate={} bcs_len={} bcs_reject_reason={} status={} grpc_status={} vm_err={} gas={} events={} tech={} bounty={} delta_usd={:.2} tier={} witnesses={}",
                        vf.job_id,
                        gate_candidate_bcs.as_ref().map(|b| b.len()).unwrap_or(0),
                        bcs_reject_reason,
                        full_fork_verdict.execution_status,
                        full_fork_verdict.grpc_status,
                        full_fork_verdict.vm_error_detail.as_deref().unwrap_or("none"),
                        full_fork_verdict.gas_computation_cost,
                        full_fork_verdict.events_count,
                        full_fork_verdict.technical_verified,
                        full_fork_verdict.economic_bounty_eligible,
                        full_fork_verdict.net_balance_delta_usd,
                        real_gate.tier,
                        real_gate.independent_witnesses
                    );
                    let disjoint_fams: Vec<String> = {
                        let mut set = std::collections::HashSet::new();
                        let (_, f1) = normalize_witness_tool_and_family(&vf.evaluated_tool);
                        if f1 != "unknown" {
                            set.insert(f1.to_string());
                        }
                        let (_, f2) = normalize_witness_tool_and_family(&vf.secondary_tool);
                        if f2 != "unknown" && f2 != f1 {
                            set.insert(f2.to_string());
                        }
                        if full_fork_verdict.technical_verified
                            && full_fork_verdict.net_balance_delta_usd.is_finite()
                        {
                            set.insert("parallax".to_string());
                        }
                        set.into_iter().collect()
                    };
                    // PKG-162 (Coordinator/Astra-Finalreview 2026-12-29): a missing, prefixed
                    // or malformed artifact digest must NEVER be replaced by sha256(empty) —
                    // that would fabricate a digest binding for evidence that has none.
                    let formula_hex =
                        pkg162_pret8::resolve_formula_digest_sha256(&vf.artifact_digest_sha256);
                    let witness_trace = vf
                        .counterexample_witness
                        .as_ref()
                        .map(|w| w.to_string())
                        .unwrap_or_default();
                    // PKG-162 (Coordinator/Astra-Finalreview 2026-12-29): non-vacuity is ONLY
                    // ConfirmedNonVacuous. The previous `!= Vacuous` alternative let the
                    // DEFAULT `Unchecked` status pass as non-vacuous — a silent evidence
                    // fabrication. Fail closed: anything not explicitly confirmed is NOT
                    // non-vacuous.
                    let is_non_vacuous = pkg162_pret8::confirmed_non_vacuous(
                        &vf.non_vacuity_status,
                        vf.vacuous_requires_check,
                        vf.p_bounty_score,
                    );
                    let source_hint = format!(
                        "{}/{}/{}",
                        vf.coverage_scope, vf.target_protocol, vf.target_module
                    );
                    let is_acl_defect = vf.property_id.to_ascii_uppercase().contains("ACL")
                        || vf.property_id.to_ascii_uppercase().contains("CAP")
                        || vf.property_id.to_ascii_uppercase().contains("AUTH");
                    // PKG-148: verified module bytecode resolution scans package/build
                    // roots (blocking read_dir/read, depth-bounded); relocate it to the
                    // blocking pool. A failed probe task yields no bytecode (the same
                    // conservative state as an absent .mv file).
                    let resolved_mv_bytecode = {
                        let mv_pkg_path = pkg_path.to_path_buf();
                        let mv_protocol = vf.target_protocol.clone();
                        let mv_module = vf.target_module.clone();
                        let mv_data_root = storage_router.config.base_data_dir.clone();
                        tokio::task::spawn_blocking(move || {
                            resolve_verified_move_module_bytecode(
                                &mv_pkg_path,
                                &mv_protocol,
                                &mv_module,
                                &mv_data_root,
                            )
                        })
                        .await
                        .unwrap_or(None)
                    };
                    let helix_summary = storage_router.query_helix_graph_vector_readonly(
                        &vf.target_protocol,
                        &vf.target_module,
                        &active_seed.target_function,
                        0.60,
                        5,
                    );
                    println!(
                        "[HelixDB] candidate={} status={} helix_hits={} proto_matches={} max_sim={:.4} dedup={:.4} mv_bytes={}",
                        vf.job_id,
                        helix_summary.status,
                        helix_summary.helix_hits,
                        helix_summary.protocol_match_count,
                        helix_summary.max_similarity,
                        helix_summary.cluster_dedup_score,
                        resolved_mv_bytecode.as_ref().map(|b| b.len()).unwrap_or(0)
                    );
                    let helix_routing = decide_helix_storage_routing(&helix_summary, &vf.job_id);
                    println!(
                        "[HelixStorageRouting] candidate={} route={} S_novel={:.6} \
                         max_similarity={:.6} cluster_dedup_score={:.6}",
                        vf.job_id,
                        helix_routing.route.as_str(),
                        helix_routing.s_novel,
                        helix_routing.max_similarity,
                        helix_routing.cluster_dedup_score
                    );
                    merge_helix_storage_routing(&mut cycle_helix_storage_routing, helix_routing);
                    let phi_input =
                        shadow_rust_controller::validation_gate::FullGateEvaluationInput {
                            source_path: &source_hint,
                            package_digest: &vf.package_digest,
                            property_id: &vf.property_id,
                            target_module: &vf.target_module,
                            target_function: &active_seed.target_function,
                            assumptions: &vf.assumptions,
                            trace_text: &witness_trace,
                            bytecode_bytes: resolved_mv_bytecode.as_deref(),
                            disjoint_witness_families: &disjoint_fams,
                            formula_sha256: formula_hex,
                            bayes_posterior: vf.p_bounty_score,
                            confirmed_non_vacuous: is_non_vacuous,
                            patched_control_executed: effective_patched_profit.is_some()
                                || cycle_patched_control == "ZERO_LOSS_PASS",
                            patched_control_clean: !patched_reproduced_fp,
                            patched_control_profit_usd: effective_patched_profit.unwrap_or(0.0),
                            is_admin_cap_only: false,
                            requires_pyth_oracle: vf
                                .target_module
                                .to_ascii_lowercase()
                                .contains("oracle")
                                || vf.target_protocol.to_ascii_lowercase().contains("pyth"),
                            pyth_price_info_bcs_len: if vf
                                .target_module
                                .to_ascii_lowercase()
                                .contains("oracle")
                                || vf.target_protocol.to_ascii_lowercase().contains("pyth")
                            {
                                Some(149)
                            } else {
                                None
                            },
                            uses_dummy_vaa: false,
                            net_extraction_usd: vf.delta_accum_usd,
                            verifier_signoff: verifier_signed_off,
                            is_technical_defect_witness: full_fork_verdict.technical_verified,
                            is_misbound_admin_cap_acl_defect: is_acl_defect,
                        };
                    let phi_verdict = validation_gate.evaluate_full_8_rule_phi_filter(&phi_input);
                    let (prim_fam_5s, sec_fam_5s) = (
                        normalize_witness_tool_and_family(&vf.evaluated_tool).1,
                        normalize_witness_tool_and_family(&vf.secondary_tool).1,
                    );
                    let anti_fp_5stage =
                        shadow_validators::anti_fp_gate::AntiFp5StageGateReport::evaluate(
                            &shadow_validators::anti_fp_gate::AntiFpEvaluationInput {
                                compiler_supported: true,
                                entry_setup_valid: true,
                                primary_tool_completed: true,
                                primary_property_violation: true,
                                secondary_tool_completed: !vf.secondary_tool.trim().is_empty()
                                    && vf.secondary_tool != "None",
                                primary_tool_name: vf.evaluated_tool.clone(),
                                secondary_tool_name: vf.secondary_tool.clone(),
                                primary_solver_family: prim_fam_5s.to_string(),
                                secondary_solver_family: sec_fam_5s.to_string(),
                                vacuous_requires_detected: !is_non_vacuous,
                                counterexample_witness_present: vf.counterexample_witness.is_some(),
                                patched_ground_truth_fp_count: usize::from(patched_reproduced_fp),
                                evidence_refs_count: vf.evidence_refs.len(),
                                package_digest: vf.package_digest.clone(),
                                expected_package_digest: vf.package_digest.clone(),
                                fork_reproducibility_score: if full_fork_verdict.technical_verified
                                {
                                    0.98
                                } else {
                                    0.0
                                },
                                delta_accum_net: vf.delta_accum_usd,
                                lcov_branch_coverage: 0.0,
                                reproduced_on_fork: full_fork_verdict.technical_verified,
                                gas_cost_usd: 0.05,
                                capability_authorization_valid: true,
                                negative_cache_hit: false,
                                formal_invariant_violated: full_fork_verdict.technical_verified,
                            },
                        );
                    println!(
                        "[AntiFp5StageGate] candidate={} released={} score={:.3} verdict={}",
                        vf.job_id,
                        anti_fp_5stage.is_released_for_bounty,
                        anti_fp_5stage.total_bounty_score,
                        anti_fp_5stage.verdict_summary
                    );
                    println!(
                        "[ValidationGate 8-Rule Phi] candidate={} all_passed={} disposition={} fp={} failed_rules={:?}",
                        vf.job_id,
                        phi_verdict.all_8_rules_passed,
                        phi_verdict.disposition,
                        phi_verdict.is_false_positive,
                        phi_verdict.failed_rules
                    );
                    let gate_bc_mask = witness_family_bit(prim_fam_5s)
                        | if sec_fam_5s != "unknown" {
                            witness_family_bit(sec_fam_5s)
                        } else {
                            0
                        };
                    let gate_bc_summary = evaluate_gate_bc_cross_crate_hooks(
                        &vf,
                        u32::try_from(gate_bc_mask).unwrap_or(u32::MAX),
                        !patched_reproduced_fp,
                        vf.p_bounty_score,
                        resolved_ctx.checkpoint,
                        !is_non_vacuous,
                        usize::from(patched_reproduced_fp),
                    );
                    println!(
                        "[GateBC CrossCrate] candidate={} tgms_e2={} campaign_bounty={} concolic_id={} sim_ptb={}",
                        vf.job_id,
                        gate_bc_summary.tgms_e2_qualified,
                        gate_bc_summary.campaign_bounty_accepted,
                        gate_bc_summary.concolic_candidate_id,
                        gate_bc_summary.sim_ptb_status
                    );
                    match evaluate_finding_with_validation_gate(
                        &vf,
                        gate_d_tripped,
                        &validation_gate,
                    ) {
                        Ok(mut strict_verdict) => {
                            shadow_rust_controller::framework_adapters::FullForkPtbVerifier::enforce_on_strict_gate_verdict(
                                &mut strict_verdict,
                                &full_fork_verdict,
                            );
                            if phi_verdict.is_false_positive {
                                strict_verdict.technical_verified = false;
                                strict_verdict.overall_verified = false;
                                strict_verdict.classification = "REJECTED_FP".to_string();
                                strict_verdict.rejection_reason =
                                    Some(phi_verdict.failed_rules.join("; "));
                            } else if phi_verdict.all_8_rules_passed {
                                strict_verdict.technical_verified = true;
                                strict_verdict.overall_verified = true;
                                if full_fork_verdict.economic_bounty_eligible {
                                    strict_verdict.economic_bounty_eligible = true;
                                    strict_verdict.classification =
                                        "VERIFIED_BOUNTY_E3".to_string();
                                } else {
                                    strict_verdict.classification =
                                        "TECHNICAL_WITNESS_CONFIRMED".to_string();
                                }
                                strict_verdict.rejection_reason = None;
                            }
                            let disposition = classify_gate_disposition(
                                &strict_verdict,
                                Some(&real_gate),
                                patched_reproduced_fp,
                            );
                            println!(
                                "[StrictGateVerdict] Finding {} E2_technical={} E3_bounty={} tier={} disposition={:?} class={}: {:?}",
                                vf.job_id,
                                strict_verdict.technical_verified,
                                strict_verdict.economic_bounty_eligible,
                                real_gate.tier,
                                disposition,
                                strict_verdict.classification,
                                strict_verdict.rejection_reason
                            );
                            if !dry_run {
                                let (_prim_canon, prim_fam_norm) =
                                    normalize_witness_tool_and_family(&vf.evaluated_tool);
                                let (mut sec_canon, mut sec_fam_norm) =
                                    normalize_witness_tool_and_family(&vf.secondary_tool);
                                if (sec_canon == "Unknown" || sec_fam_norm == prim_fam_norm)
                                    && full_fork_verdict.technical_verified
                                    && full_fork_verdict.net_balance_delta_usd.is_finite()
                                    && prim_fam_norm != "parallax"
                                {
                                    sec_canon = "PARALLAX-Replay";
                                    sec_fam_norm = "parallax";
                                }
                                let mut mask = witness_family_bit(prim_fam_norm);
                                if sec_fam_norm != "unknown" {
                                    mask |= witness_family_bit(sec_fam_norm);
                                }
                                if full_fork_verdict.technical_verified
                                    && full_fork_verdict.net_balance_delta_usd.is_finite()
                                {
                                    mask |= witness_family_bit("parallax");
                                }
                                let has_disjoint_second = sec_canon != "Unknown"
                                    && sec_fam_norm != "unknown"
                                    && sec_fam_norm != prim_fam_norm
                                    && mask > 0
                                    && (mask & (mask - 1)) != 0;
                                let readiness_input = SqlE2ReadinessInput {
                                    has_disjoint_second,
                                    is_technical_witness: full_fork_verdict.technical_verified,
                                    unpatched_profit_usd: unpatched_profit,
                                    measured_patched_profit: effective_patched_profit,
                                    patched_control_status: cycle_patched_control.clone(),
                                    p_bounty_score: vf.p_bounty_score,
                                    non_vacuous: is_non_vacuous,
                                    patched_control_executed: effective_patched_profit.is_some()
                                        || cycle_patched_control == "ZERO_LOSS_PASS",
                                    patched_reproduced_fp,
                                    is_mock_or_synthetic: false,
                                    is_timeout_or_error: gate_d_tripped,
                                    gate_d_tripped,
                                };
                                let sql_e2_ready = is_sql_e2_ready(&readiness_input);
                                let (bus_status, bus_tier, bus_pc, bus_pc_exec, non_vac) =
                                    match disposition {
                                        CandidateGateDisposition::VerifiedE3
                                            if sql_e2_ready
                                                && vf.delta_accum_usd > 100.0
                                                && verifier_signed_off =>
                                        {
                                            ("VERIFIED_E3", "E3", "ZERO_LOSS_PASS", true, true)
                                        }
                                        CandidateGateDisposition::VerifiedE2
                                        | CandidateGateDisposition::VerifiedE3
                                            if sql_e2_ready =>
                                        {
                                            ("VERIFIED_E2", "E2", "ZERO_LOSS_PASS", true, true)
                                        }
                                        CandidateGateDisposition::Falsified
                                            if patched_reproduced_fp =>
                                        {
                                            ("FALSIFIED", "NONE", "REPRODUCED_FP", true, false)
                                        }
                                        _ => ("UNPROVEN", "NONE", "NOT_RUN", false, false),
                                    };
                                let _ = storage_router.complete_validation_job(
                                    &shadow_rust_controller::storage_router::IpcValidationJobOutcome {
                                        job_id: vf.job_id.clone(),
                                        secondary_tool: if sec_canon != "Unknown" { Some(sec_canon.to_string()) } else { None },
                                        secondary_family: if sec_fam_norm != "unknown" { Some(sec_fam_norm.to_string()) } else { None },
                                        witness_families_mask: mask,
                                        non_vacuous_verified: non_vac,
                                        status: bus_status.to_string(),
                                        patched_control_executed: bus_pc_exec,
                                        patched_control: bus_pc.to_string(),
                                        evidence_tier: bus_tier.to_string(),
                                        net_delta_usd: vf.delta_accum_usd,
                                        patched_profit_usd: effective_patched_profit,
                                        bayes_confidence: vf.p_bounty_score,
                                        verifier_signoff: verifier_signed_off,
                                    },
                                );
                            }
                            match disposition {
                                CandidateGateDisposition::VerifiedE3 => {
                                    let write_status = storage_router
                                        .write_verified_finding(&vf, &cloud_sync, None)
                                        .await?;
                                    println!(
                                        "[StorageRouter] Writeback {}: {}",
                                        vf.job_id, write_status
                                    );
                                    strictly_verified.push(vf);
                                }
                                CandidateGateDisposition::VerifiedE2 => {
                                    // Strictly separate E2 technical witness (<= $100, e.g. DoS/freeze/auth-bypass)
                                    // from False Positives: NEVER push to rejected_fps or S7NegativeCache or Cognee FP penalties!
                                    // User Override / Bug 3: Any zero-mock finding passing technical verification
                                    // (Gate A + Gate B >= 2 orthogonal solver families + Bayes >= 0.9346 + Non-Vacuous +
                                    // real coupled Patched-Negative-Control :9002 vs :9006 + non-AdminCap) MUST be treated as a
                                    // first-class verified finding (VERIFIED_E2, overall_verified = true, pushed into strictly_verified
                                    // and verified_findings with ZERO > $100 blocker!).
                                    let write_status = storage_router
                                        .write_verified_finding(&vf, &cloud_sync, None)
                                        .await?;
                                    println!(
                                        "[TechnicalWitnessE2] Finding {} technically verified (VERIFIED_E2, net=${:.2}); pushed to strictly_verified & verified_findings (Writeback: {})",
                                        vf.job_id, strict_verdict.gate_c_net_extraction_usd, write_status
                                    );
                                    strictly_verified.push(vf.clone());
                                    technical_verified_sub_threshold.push(vf);
                                }
                                CandidateGateDisposition::Unproven => {
                                    live_unproven_total += 1;
                                    let reason =
                                        strict_verdict.rejection_reason.unwrap_or_else(|| {
                                            format!("UNPROVEN_EVIDENCE_TIER_{}", real_gate.tier)
                                        });
                                    println!(
                                        "[StrictGateVerdict Unproven] Finding {}: {} (never pushed to rejected_fps)",
                                        vf.job_id, reason
                                    );
                                }
                                CandidateGateDisposition::Falsified => {
                                    let reason = strict_verdict
                                        .rejection_reason
                                        .unwrap_or_else(|| "FALSIFIED_REPRODUCED_FP".to_string());
                                    // PKG-91 (B3): A Z3/cvc5 SAT counterexample awaiting an SMT-derived PTB
                                    // (without patched-control FP reproduction) is UNPROVEN, NOT a Falsified FP!
                                    let smt_awaiting_ptb = selected_arm == ToolArm::Z3Cvc5Smt
                                        && !patched_reproduced_fp
                                        && gate_candidate_bcs.is_none()
                                        && strict_verdict.gate_a_quarantine_reason.is_none();
                                    if smt_awaiting_ptb {
                                        live_unproven_total += 1;
                                        println!(
                                            "[StrictGateVerdict Unproven] Finding {}: SMT_SAT_AWAITING_PTB (orig_reason={}, never blacklisted as FP)",
                                            vf.job_id, reason
                                        );
                                    } else if is_corroboration_pending_reason(&reason)
                                        && !patched_reproduced_fp
                                        && strict_verdict.gate_a_quarantine_reason.is_none()
                                    {
                                        // PKG-96 C3: a missing independent witness is not a
                                        // measured false positive. Keep the candidate E1 and
                                        // let the already queued disjoint verifier decide.
                                        live_unproven_total += 1;
                                        println!(
                                            "[StrictGateVerdict E1_PENDING_CORROBORATION] Finding {}: {} (no FP blacklist)",
                                            vf.job_id, reason
                                        );
                                    } else {
                                        eprintln!(
                                            "[StrictGateVerdict Falsified] Finding {}: {}",
                                            vf.job_id, reason
                                        );
                                        if !dry_run {
                                            if let Some(falsified_path) =
                                                record_falsified_recombination_if_applicable(
                                                    &effective_ipc_dir,
                                                    disposition,
                                                    &vf.evidence_refs,
                                                    &active_spec.preconditions,
                                                )
                                            {
                                                eprintln!(
                                                    "[LiveRecombiner Falsified] Persisted falsified recombination slug for {} -> {}",
                                                    vf.job_id,
                                                    falsified_path.display()
                                                );
                                            }
                                        }
                                        rejected_fps.push((vf.job_id, reason));
                                    }
                                }
                            }
                        }
                        Err(reason) => {
                            if reason.starts_with("REJECTED_LINT_FP:") {
                                eprintln!(
                                    "[ValidationGate Blocked] Finding {}: {}",
                                    vf.job_id, reason
                                );
                                rejected_fps.push((vf.job_id, reason));
                            } else {
                                live_unproven_total += 1;
                                println!(
                                    "[ValidationGate Unproven] Finding {}: {}",
                                    vf.job_id, reason
                                );
                            }
                        }
                    }
                }
                verified_findings = strictly_verified.clone();
                if !verified_findings.is_empty() {
                    witness_status = "WITNESS_CONFIRMED".to_string();
                } else if !technical_verified_sub_threshold.is_empty() {
                    witness_status = "WITNESS_CONFIRMED".to_string();
                } else if !rejected_fps.is_empty() {
                    witness_status = "WITNESS_REJECTED_FP".to_string();
                }

                // Post-StrictGateVerdict Markov transitions:
                // - S8AcceptedBounty ONLY when strictly verified E3 bounty
                // - E2 sub-threshold technical witnesses stay at S6IndependentCheck (NEVER pushed into S7NegativeCache!)
                // - Only genuine FP rejections transition into S7NegativeCache
                if markov_machine.current_state
                    == shadow_rust_controller::scheduler_mmode::CampaignState::S4AnomalyFlagged
                {
                    let _ = markov_machine.transition(
                        shadow_rust_controller::scheduler_mmode::CampaignState::S5ForkSimulation,
                    );
                    markov_policy.record_transition(4, 5);
                    let _ = markov_machine.transition(
                        shadow_rust_controller::scheduler_mmode::CampaignState::S6IndependentCheck,
                    );
                    markov_policy.record_transition(5, 6);
                    if !verified_findings.is_empty() {
                        let _ = markov_machine.transition(shadow_rust_controller::scheduler_mmode::CampaignState::S8AcceptedBounty);
                        markov_policy.record_transition(6, 8);
                    } else if technical_verified_sub_threshold.is_empty() {
                        let _ = markov_machine.transition(
                            shadow_rust_controller::scheduler_mmode::CampaignState::S7NegativeCache,
                        );
                        markov_policy.record_transition(6, 7);
                    }
                }
                if let Some(b) = markov_policy.absorption_probabilities_b() {
                    p_accept_from_s3 = b[3][1];
                }
                if let Some(steps) = markov_policy.expected_steps_to_absorption() {
                    expected_steps_s0 = steps[0];
                }

                // PKG-20A: Real ContinuousFalsificationStateMachine (S0..S8) audit trace (strictly fail-closed, 0 mocks)
                let cfe_fork_repro = parallax_slice_report
                    .as_ref()
                    .is_some_and(|p| p.reproduced_on_fork && p.has_concrete_candidate_ptb());
                let cfe_summary = MultiProtocolAggregator::evaluate_continuous_falsification_fsm(
                    &exec_event.job_id,
                    &active_seed.target_protocol,
                    &module_id,
                    witness_present,
                    cfe_fork_repro,
                    !technical_verified_sub_threshold.is_empty(),
                    !verified_findings.is_empty(),
                );
                println!(
                    "[ContinuousFalsificationEngine] job={} final={} transitions={} accepted_bounty={} reason={:?} path={}",
                    cfe_summary.job_id,
                    cfe_summary.final_state,
                    cfe_summary.transitions_count,
                    cfe_summary.is_accepted_bounty,
                    cfe_summary.fail_closed_reason,
                    cfe_summary.state_path.join(" -> ")
                );

                // PKG-20A: Adaptive zero-crash invariant mutation (>= 2 zero-crash cycles rotates PropertySpec/Invariant family)
                let observed_target_crashes: u64 =
                    (verified_findings.len() + technical_verified_sub_threshold.len()) as u64
                        + live_movy_hotspots_summary
                            .iter()
                            .find(|h| {
                                h.get("worker_target")
                                    .and_then(|v| v.as_str())
                                    .is_some_and(|wt| {
                                        wt.eq_ignore_ascii_case(&resolved_ctx.target_name)
                                    })
                            })
                            .and_then(|h| h.get("crashes_count").and_then(|v| v.as_u64()))
                            .unwrap_or(0);
                let mutation_state = invariant_synthesizer.observe_target_crash_cycle_and_mutate(
                    &resolved_ctx.target_name,
                    observed_target_crashes,
                );
                if mutation_state.oracle_mutation_generation > 0 {
                    println!(
                        "[AdaptiveInvariantMutation] target={} zero_crash_cycles={} gen={} family={} predicates={:?}",
                        mutation_state.target_name,
                        mutation_state.zero_crash_cycles,
                        mutation_state.oracle_mutation_generation,
                        mutation_state.active_family.as_str(),
                        mutation_state.mutated_predicates
                    );
                    if !dry_run {
                        let _ = storage_router.record_adaptive_invariant_mutation(
                            &resolved_ctx.target_name,
                            &mutation_state,
                        );
                    }
                }

                // Post-Gate MAP-Elites 4D / 10D Archive Insertion & persistent M1..M10 AccumulationTracker (`F-54`)
                let measured_price_div = parallax_slice_report
                    .as_ref()
                    .and_then(|p| {
                        p.observations
                            .iter()
                            .map(|o| o.price_divergence_pct.abs())
                            .reduce(f64::max)
                    })
                    .unwrap_or(0.0);
                let measured_share_delta = parallax_slice_report
                    .as_ref()
                    .and_then(|p| {
                        p.observations
                            .iter()
                            .map(|o| o.share_ratio_delta.abs())
                            .reduce(f64::max)
                    })
                    .unwrap_or(0.0);
                if let Some(ref p_rep) = parallax_slice_report {
                    let delta_v_mist = if p_rep.total_anomalous_extraction_usd.is_finite()
                        && p_rep.total_anomalous_extraction_usd > 0.0
                    {
                        ((p_rep.total_anomalous_extraction_usd / 2.0) * 1_000_000_000.0).round()
                            as i64
                    } else {
                        0
                    };
                    let dust_usd: f64 = p_rep
                        .observations
                        .iter()
                        .map(|o| o.anomalous_dust_extracted.max(0.0))
                        .sum();
                    let dust_mist = ((dust_usd / 2.0) * 1_000_000_000.0).round() as i64;
                    let gas_mist =
                        (instructions_executed.saturating_mul(10).min(50_000_000)) as i64;
                    let _ =
                        daemon_accum_tracker.try_record_step(delta_v_mist, gas_mist, 0, dust_mist);
                    daemon_accum_tracker.cumulative_share_drift += measured_share_delta;
                    if p_rep.checkpoints_replayed >= 1 && measured_share_delta > 0.0 {
                        daemon_accum_tracker.record_state_priming(
                            p_rep.checkpoints_replayed.min(10),
                            measured_share_delta,
                            if p_rep.reproduced_on_fork { 2.5 } else { 1.0 },
                        );
                    }
                    let max_stale_ms = p_rep
                        .observations
                        .iter()
                        .flat_map(|o| o.oracle_states.iter().map(|os| os.staleness_ms))
                        .max()
                        .unwrap_or(0);
                    if measured_price_div > 0.0 {
                        daemon_accum_tracker.record_cross_protocol_feedback(
                            (measured_price_div * 100.0).round() as u64,
                            max_stale_ms,
                            p_rep.reproduced_on_fork,
                        );
                    }
                    if delta_v_mist > 0
                        || dust_mist > 0
                        || !daemon_accum_tracker.detected_patterns.is_empty()
                    {
                        println!(
                            "[AccumulationTracker M1..M10] net_mist={} dust_sum={} share_drift={:.6} patterns={:?}",
                            daemon_accum_tracker.net_accumulated_extraction_exact_mist(),
                            daemon_accum_tracker.rounding_remainder_sum,
                            daemon_accum_tracker.cumulative_share_drift,
                            daemon_accum_tracker.detected_patterns
                        );
                    }
                }
                let strict_top_bounty = verified_findings
                    .iter()
                    .map(|f| f.p_bounty_score)
                    .fold(0.0f64, f64::max);
                let measured_drift = measured_price_div
                    .max(measured_share_delta)
                    .max(strict_top_bounty)
                    .clamp(0.0, 1.0);
                last_measured_drift = measured_drift;
                let measured_repro = if !verified_findings.is_empty()
                    || parallax_slice_report
                        .as_ref()
                        .is_some_and(|p| p.reproduced_on_fork && p.has_concrete_candidate_ptb())
                {
                    1.0
                } else {
                    0.0
                };
                let measured_novel_states =
                    measured_metrics.paths_explored.max(branches_inverted) as usize;
                let measured_graph_reach = (kuzu_hints.len() as f64 / 10.0).clamp(0.0, 1.0);
                let measured_cross_hops = parallax_slice_report
                    .as_ref()
                    .map(|p| p.protocols_evaluated.len().max(1) as f64)
                    .unwrap_or_else(|| agg_report.protocols_correlated.len().max(1) as f64);

                // §12.6 Differentiated 6-Class Bandit Reward Evaluation & Application (evaluated once
                // post-gate so stdout, MAP-Elites, execution_events.jsonl, ucb1_bi_telemetry.jsonl,
                // and SQLite strategy_bandit_history share the exact same single reward decision):
                let sophia_mk_for_bandit =
                    shadow_rust_controller::storage_router::SophiaMissionKey::from_seed(
                        active_seed,
                        Some(&compiled_artifacts.property_id),
                        DAEMON_TOOL_POLICY_VERSION,
                    );
                let sophia_mk_hash = sophia_mk_for_bandit.compute_hash();
                let is_first_refutation = !refuted_mission_keys.contains(&sophia_mk_hash)
                    && !persisted_fb.refuted_topologies.contains(&sophia_mk_hash);
                let non_vacuous_proof_verified = is_non_vacuous_verified_execution(
                    selected_arm,
                    formal_verdict,
                    &spec_provenance,
                    &raw_output,
                    sui_prover_telemetry.as_ref(),
                );
                let current_unique_edges = measured_metrics.validated_unique_edges;
                // Movy eval.jsonl code_fb_edges_hit is package/worker-wide (`resolved_ctx.target_name`),
                // so key Movy high-water by `(worker_target, package_digest)` to prevent cross-function
                // double-crediting of identical flat worker coverage!
                let coverage_scope_id = match selected_arm {
                    ToolArm::MovyFuzzer | ToolArm::MovyConcolic => {
                        resolved_ctx.target_name.as_str()
                    }
                    _ => module_id.as_str(),
                };
                let target_coverage_key =
                    shadow_rust_controller::bandit_policy::build_target_coverage_key(
                        coverage_scope_id,
                        &active_seed.package_digest,
                    );
                let outcome_input = shadow_rust_controller::bandit_policy::BanditOutcomeInput {
                    arm: selected_arm,
                    execution_status: &execution_status,
                    exit_code,
                    formal_verdict: formal_verdict.as_str(),
                    spec_provenance: &spec_provenance,
                    witness_present: !verified_findings.is_empty()
                        || !technical_verified_sub_threshold.is_empty(),
                    is_e3_bounty: !verified_findings.is_empty(),
                    is_e2_technical_witness: !technical_verified_sub_threshold.is_empty(),
                    non_vacuous_proof_verified,
                    is_first_refutation_for_mission_key: is_first_refutation,
                    current_unique_edges,
                    target_key: &target_coverage_key,
                    retroactive_fp_rejected: !rejected_fps.is_empty(),
                    fp_count: rejected_fps.len(),
                    step: bandit.total_steps,
                    error_reason: &execution_status,
                };
                let mut bandit_decision =
                    shadow_rust_controller::bandit_policy::evaluate_bandit_outcome(
                        &outcome_input,
                        &mut bandit.target_coverage_high_water,
                        &mut bandit.adapter_health,
                    );
                let _kuzu_zero_pull_engaged =
                    shadow_rust_controller::bandit_policy::apply_structural_fallback_zero_pull_guard(
                        &mut bandit,
                        selected_arm,
                        kuzu_outcome,
                        &mut bandit_decision,
                    );
                let guardrail_engaged =
                    shadow_rust_controller::bandit_policy::enforce_ucb1_invariant_guardrails(
                        &mut bandit,
                        selected_arm,
                        has_grounded_smt || has_companion_spec,
                        is_admin_setup_target,
                        !verified_findings.is_empty()
                            || !technical_verified_sub_threshold.is_empty(),
                        &mut bandit_decision,
                    );
                let active_grounded_key =
                    shadow_rust_controller::mission_filter::build_grounded_mission_key(
                        &active_seed.target_protocol,
                        &active_seed.target_module,
                        &active_seed.target_function,
                    );
                if has_grounded_smt && !is_admin_setup_target {
                    grounded_mission_keys.insert(active_grounded_key);
                } else {
                    grounded_mission_keys.remove(&active_grounded_key);
                }
                shadow_rust_controller::bandit_policy::apply_bandit_outcome_decision(
                    &mut bandit,
                    selected_arm,
                    &bandit_decision,
                    rejected_fps.len(),
                );
                bandit.strategy_family_bandit.record_outcome(
                    selected_strategy_id,
                    bandit_decision.reward,
                    bandit_decision.should_record_pull,
                    !verified_findings.is_empty() || !technical_verified_sub_threshold.is_empty(),
                    !rejected_fps.is_empty(),
                );
                if bandit_decision.outcome_class
                    == shadow_rust_controller::bandit_policy::BanditOutcomeClass::RefutedByProofOrTrace
                {
                    refuted_mission_keys.insert(sophia_mk_hash);
                    witness_status = "DEAD_END_REFUTED".to_string();
                }
                let final_reward = bandit_decision.reward;
                exec_event.reward = final_reward;
                println!(
                    "[ExecutionEvent] Recorded: arm={}, status={}, process_exit={}, verdict={}, provenance={}, duration={}ms, witness={}, verified_targets={}, paths={}, instr={}, cov={:.4}, reward={:.4}",
                    exec_event.arm,
                    exec_event.execution_status,
                    exec_event.process_exit_code,
                    exec_event.formal_verdict,
                    exec_event.spec_provenance,
                    exec_event.duration_ms,
                    exec_event.witness_present,
                    exec_event.verified_targets,
                    paths_explored,
                    exec_event.instructions_executed,
                    exec_event.coverage_estimate,
                    exec_event.reward
                );
                let _hedge_fb_weights = shadow_rust_controller::search_planner::SearchPlanner::update_persistent_hedge_weights(
                    &[
                        leontief_stage_effort_x,
                        leontief_adjoint_y,
                        effective_atlas_e1_prior,
                        atlas_eff_prior,
                    ],
                    final_reward.clamp(0.0, 1.0),
                );
                println!(
                    "[BanditPolicy §12.6] arm={} class={} reward={:.4} record_pull={} new_edges_delta={} scope={} neg_cache={} health_degraded={}",
                    selected_arm.name(),
                    bandit_decision.outcome_class.as_str(),
                    final_reward,
                    bandit_decision.should_record_pull,
                    bandit_decision.net_new_unique_edges_delta,
                    target_coverage_key,
                    bandit_decision.trigger_sophia_negative_cache,
                    bandit_decision.health_degraded
                );
                if !dry_run
                    && bandit_decision.net_new_unique_edges_delta == 0
                    && stag_trigger.is_none()
                {
                    let enabled = std::env::var("SHADOW_STAGNATION_SOL_OPT_IN")
                        .ok()
                        .as_deref()
                        == Some("1");
                    let packet = trigger_engine.build_minimal_ai_context_packet(
                        "DEFENSIVE_INVARIANT_AUDIT",
                        format!(
                            "{}::{}::{}",
                            active_seed.target_protocol,
                            active_seed.target_module,
                            active_seed.target_function
                        ),
                        kuzu_hints.clone(),
                        Some(active_spec.clone()),
                        vec![format!(
                            "new_edges_delta=0; verdict={}",
                            formal_verdict.as_str()
                        )],
                        "JSON: invariant_template (string), oracle_parameters (object)",
                    );
                    if let Some(hint) = stagnant_invariant_template_hint(
                        &packet,
                        false,
                        0,
                        enabled,
                        std::time::Duration::from_secs(3),
                        &shadow_model_router::OpenClawSolBridge::default(),
                    ) {
                        if let Some(template) = hint["invariant_template"].as_str() {
                            dynamic_feedback_priorities.push(template.to_string());
                            dynamic_feedback_priorities.truncate(16);
                        }
                        println!(
                            "[StagnationSol] zero-edge defensive audit hint queued (unverified)"
                        );
                    }
                }
                if execution_status == "ToolUnavailable" || exit_code == 127 {
                    eprintln!(
                        "[UCB1 Scheduler] Masking unavailable tool arm={} (exit={}) so it stops consuming exploration reserve pulls",
                        selected_arm.name(),
                        exit_code
                    );
                    bandit.mark_arm_unavailable(selected_arm);
                }

                let mission_dims = shadow_rust_controller::scheduler_mmode::MissionDimensions::new(
                    active_seed.target_protocol.clone(),
                    [
                        format!("DT_{}", active_seed.defect_triple_id),
                        active_seed.target_module.clone(),
                        active_seed.target_function.clone(),
                    ],
                    active_seed.package_digest.clone(),
                    active_seed.checkpoint.to_string(),
                );
                let kuzu_channel_idx: u8 = kuzu_hints
                    .iter()
                    .find_map(|h| {
                        let trimmed = h.trim();
                        if let Some(rest) = trimmed
                            .strip_prefix('W')
                            .or_else(|| trimmed.strip_prefix('w'))
                        {
                            let digits: String =
                                rest.chars().take_while(|c| c.is_ascii_digit()).collect();
                            digits.parse::<u8>().ok().and_then(|n| {
                                if (1..=10).contains(&n) {
                                    Some(n - 1)
                                } else {
                                    None
                                }
                            })
                        } else {
                            None
                        }
                    })
                    .unwrap_or((active_seed.defect_triple_id % 10) as u8);
                let temporal_window_idx: u8 = if kuzu_hints.iter().any(|h| {
                    h.starts_with("W2:")
                        || h.starts_with("W2_")
                        || h.to_ascii_lowercase().contains("upgrade")
                }) || s_mod.contains("upgrade")
                    || s_fn.contains("upgrade")
                    || s_fn.contains("migrate")
                {
                    4
                } else if s_fn.contains("epoch")
                    || s_fn.contains("accrue")
                    || s_fn.contains("interest")
                    || s_fn.contains("ray")
                {
                    3
                } else if parallax_slice_report
                    .as_ref()
                    .is_some_and(|p| p.checkpoints_replayed >= 10)
                {
                    2
                } else if parallax_slice_report
                    .as_ref()
                    .is_some_and(|p| p.checkpoints_replayed >= 2)
                {
                    1
                } else {
                    0
                };
                let behavior_desc = shadow_rust_controller::scheduler_mmode::BehaviorDescriptor {
                    state_channel: kuzu_channel_idx,
                    object_depth: active_seed.ptb_commands.len() as u8,
                    temporal_window: temporal_window_idx,
                };
                let pareto_trace = shadow_rust_controller::scheduler_mmode::ParetoTrace {
                    trace_id: format!("TRACE-{}-{}", iter_count, Utc::now().timestamp_millis()),
                    ptb_commands: active_seed.ptb_commands.clone(),
                    fitness: shadow_rust_controller::scheduler_mmode::MapElitesFitness {
                        edge_coverage: measured_metrics.validated_unique_edges as usize,
                        novel_states: measured_novel_states,
                        invariant_drift: measured_drift,
                        reproducibility_rate: measured_repro,
                        gas_cost_inverted: -((instructions_executed as f64)
                            .max(duration_ms as f64 * 100.0)),
                    },
                    scalar_score: final_reward,
                };
                let helix_map_elites_insert = cycle_helix_storage_routing.as_ref().map_or(
                    true,
                    HelixStorageRoutingDecision::permits_map_elites_archive,
                );
                if helix_map_elites_insert {
                    let _ = map_elites_archive.insert_4d_mission(
                        mission_dims,
                        behavior_desc,
                        pareto_trace.clone(),
                    );
                    let _ = map_elites_archive.insert_candidate(pareto_trace.clone());
                } else if let Some(ref routing) = cycle_helix_storage_routing {
                    println!(
                        "[HelixStorageRouting] trace={} archive_insert=false route={} S_novel={:.6}",
                        pareto_trace.trace_id, routing.route.as_str(), routing.s_novel
                    );
                }

                let candidate_10d = shadow_rust_controller::scheduler_mmode::ParetoTrace10D {
                    trace_id: format!("TRACE10D-{}-{}", iter_count, Utc::now().timestamp_millis()),
                    mission_id: mission_key.clone(),
                    cross_protocol_chain: active_seed.target_protocol.clone(),
                    ptb_commands: active_seed.ptb_commands.clone(),
                    fitness_10d: shadow_rust_controller::scheduler_mmode::MapElitesFitness10D {
                        d1_edge_coverage: coverage_estimate,
                        d2_novel_states: (measured_novel_states as f64 / 1000.0).clamp(0.0, 1.0),
                        d3_invariant_drift: measured_drift,
                        d4_reproducibility_rate: measured_repro,
                        d5_gas_efficiency_inverted: 1.0 / (duration_ms as f64 + 1.0),
                        d6_causal_graph_reach: measured_graph_reach,
                        d7_cross_protocol_hops: measured_cross_hops,
                        d8_oracle_lag_deviation: measured_price_div,
                        d9_rounding_remainder_bias: measured_share_delta,
                        d10_anti_fp_independence_score: strict_top_bounty,
                    },
                    hypervolume_score: final_reward,
                };
                if helix_map_elites_insert {
                    let _ = map_elites_archive.insert_10d_pareto_candidate(candidate_10d);
                }
                if !dry_run {
                    if let Some(ref routing) = cycle_helix_storage_routing {
                        // PKG-163 REVIEW FIX (routing receipts): a failed routing receipt
                        // is reported, never silently dropped. The append runs on the
                        // blocking pool and every failure (serialize/create/open/append)
                        // surfaces through `[HelixStorageRouting][RECEIPT_ERROR]`.
                        let route_receipt_record = serde_json::json!({
                            "recorded_at_ms": Utc::now().timestamp_millis(),
                            "trace_id": pareto_trace.trace_id.clone(),
                            "mission_id": mission_key.clone(),
                            "target": format!(
                                "{}::{}::{}",
                                active_seed.target_protocol,
                                active_seed.target_module,
                                active_seed.target_function
                            ),
                            "package_digest": active_seed.package_digest.clone(),
                            "source_job_id": routing.source_job_id.clone(),
                            "route": routing.route.as_str(),
                            "s_novel": routing.s_novel,
                            "max_similarity": routing.max_similarity,
                            "cluster_dedup_score": routing.cluster_dedup_score,
                            "top_node_ids": routing.top_node_ids.clone(),
                            "archive_inserted": helix_map_elites_insert
                        });
                        let route_telemetry_dir = effective_telemetry_dir.clone();
                        let route_trace_id = pareto_trace.trace_id.clone();
                        let route_name = routing.route.as_str();
                        let route_receipt_result = tokio::task::spawn_blocking(move || {
                            append_helix_storage_routing_receipt(
                                &route_telemetry_dir,
                                &route_receipt_record,
                            )
                        })
                        .await
                        .unwrap_or_else(|join_error| {
                            Err(format!("helix routing receipt worker join: {}", join_error))
                        });
                        if let Err(error) = route_receipt_result {
                            eprintln!(
                                "[HelixStorageRouting][RECEIPT_ERROR] trace={} route={} error={}",
                                route_trace_id, route_name, error
                            );
                        }
                    }
                }
                if !dry_run {
                    let top_k_json = map_elites_archive.to_top_k_json(128).to_string();
                    let _ = tokio::fs::write(&map_elites_archive_path, top_k_json).await;
                }
                let hdc_seed_bytes = format!(
                    "{}|{}|{}|{}",
                    active_seed.target_protocol,
                    active_seed.target_module,
                    active_seed.target_function,
                    compiled_artifacts.property_id
                );
                let mut hdc_raw = [0u8; 512];
                for (i, b) in hdc_seed_bytes
                    .as_bytes()
                    .iter()
                    .cycle()
                    .take(512)
                    .enumerate()
                {
                    hdc_raw[i] = *b ^ ((i as u8).wrapping_mul(31));
                }
                let hdc_sig =
                    shadow_rust_controller::storage_router::HdcSignature4096::from_bytes(&hdc_raw);
                let is_hdc_dup = hdc_deduplicator.is_duplicate_or_insert(hdc_sig, 256);
                if is_hdc_dup {
                    eprintln!(
                        "[HDCDeduplicator] Duplicate seed signature detected for {}::{} (Hamming <= 256); suppressing redundant archive boost",
                        active_seed.target_module, active_seed.target_function
                    );
                }

                let mut ranked_elites: Vec<
                    &shadow_rust_controller::scheduler_mmode::ParetoTrace10D,
                > = map_elites_archive.pareto_front_10d.iter().collect();
                ranked_elites.sort_by(|a, b| {
                    b.hypervolume_score
                        .partial_cmp(&a.hypervolume_score)
                        .unwrap_or(std::cmp::Ordering::Equal)
                });
                elite_priority_candidates.clear();
                for elite in ranked_elites.into_iter().take(5) {
                    if !elite.cross_protocol_chain.is_empty()
                        && !elite_priority_candidates
                            .iter()
                            .any(|x| x == &elite.cross_protocol_chain)
                    {
                        elite_priority_candidates.push(elite.cross_protocol_chain.clone());
                    }
                    for cmd in &elite.ptb_commands {
                        if let Some(last_part) = cmd.split("::").last() {
                            if !last_part.is_empty()
                                && !elite_priority_candidates.iter().any(|x| x == last_part)
                            {
                                elite_priority_candidates.push(last_part.to_string());
                            }
                        }
                    }
                }

                // DualGraph Finding & Coverage-Frontier Feedback -> immediate partner combination steering
                // Strictly gated on clean grounded execution (never fires on ToolError, Timeout,
                // NotApplicable, MODEL_TEMPLATE_UNGROUNDED, RetroactiveFpRejection, or StagnantRepeat).
                let clean_grounded_exec = execution_status == "Completed"
                    && (exit_code == 0
                        || !verified_findings.is_empty()
                        || !technical_verified_sub_threshold.is_empty())
                    && formal_verdict != FormalVerdict::NotApplicable
                    && bandit_decision.outcome_class
                        != shadow_rust_controller::bandit_policy::BanditOutcomeClass::TechnicalErrorOrTimeout
                    && bandit_decision.outcome_class
                        != shadow_rust_controller::bandit_policy::BanditOutcomeClass::RetroactiveFpRejection
                    && !shadow_rust_controller::bandit_policy::is_calibration_or_synthetic(
                        &spec_provenance,
                        &target_coverage_key,
                    );
                let has_positive_graph_signal = clean_grounded_exec
                    && (!verified_findings.is_empty()
                        || !technical_verified_sub_threshold.is_empty()
                        || bandit_decision.net_new_unique_edges_delta > 0
                        || corr_summary.executed_cross_protocol_ptb);
                if !dry_run && has_positive_graph_signal {
                    let mut feedback_partners = markov_plan.matched_coupling_partners.clone();
                    for p in &corr_summary.partner_protocols {
                        if !feedback_partners.iter().any(|x| x.eq_ignore_ascii_case(p)) {
                            feedback_partners.push(p.clone());
                        }
                    }
                    let dg_status = if !verified_findings.is_empty()
                        || !technical_verified_sub_threshold.is_empty()
                    {
                        shadow_rust_controller::dual_graph::AssertionStatus::Confirmed
                    } else {
                        shadow_rust_controller::dual_graph::AssertionStatus::Tested
                    };
                    let dg_priority = if !verified_findings.is_empty() {
                        0.95
                    } else if !technical_verified_sub_threshold.is_empty() {
                        0.85
                    } else if bandit_decision.net_new_unique_edges_delta > 0 {
                        0.70
                    } else {
                        0.55
                    };
                    let derived_combos = dual_graph.record_finding_or_coverage_feedback(
                        &active_seed.target_protocol,
                        &active_seed.target_module,
                        &active_seed.target_function,
                        &active_seed.package_digest,
                        selected_arm.name(),
                        dg_status.clone(),
                        &real_evidence_refs,
                        &feedback_partners,
                        dg_priority,
                        Utc::now().timestamp().max(0) as u64,
                    );
                    let derived_cnt = derived_combos.len();
                    shadow_rust_controller::dual_graph::DualGraphState::merge_auto_combo_candidates(
                        &mut auto_combo_candidates,
                        derived_combos,
                        64,
                    );
                    cross_protocol_window.set_auto_combos(auto_combo_candidates.clone());
                    let csr_influence_scores = dual_graph.compute_csr_influence_scores(0.85, 3);
                    let temporal_hyperedges = dual_graph.build_temporal_hyperedges(
                        &auto_combo_candidates,
                        resolved_ctx.checkpoint,
                        Utc::now().timestamp_millis().max(0) as u64,
                    );
                    let (new_csr_boosts, csr_priority_tokens) =
                        compute_csr_hyperedge_priority_boosts(
                            &csr_influence_scores,
                            &temporal_hyperedges,
                        );
                    for (k, boost) in new_csr_boosts {
                        let entry = csr_hyperedge_boosts.entry(k).or_insert(0.0);
                        *entry = (*entry * 0.5 + boost).clamp(0.0, 0.25);
                    }
                    let next_mission_priority_boost =
                        lookup_csr_hyperedge_mission_boost(&csr_hyperedge_boosts, active_seed);
                    if !dry_run {
                        let wb_edge_type = if dg_status
                            == shadow_rust_controller::dual_graph::AssertionStatus::Confirmed
                            || !strictly_verified.is_empty()
                            || !technical_verified_sub_threshold.is_empty()
                        {
                            "SUPPORTS"
                        } else {
                            "TESTS_PROPERTY"
                        };
                        let wb_disp = if strictly_verified.iter().any(|f| f.delta_accum_usd > 100.0)
                        {
                            "E3_VERIFIED"
                        } else if !verified_findings.is_empty()
                            || !technical_verified_sub_threshold.is_empty()
                        {
                            "E2_VERIFIED"
                        } else {
                            "E1_CANDIDATE"
                        };
                        let _ = storage_router.enqueue_kuzu_writeback_edge(
                            &shadow_rust_controller::storage_router::IpcKuzuWritebackEdge {
                                job_id: format!(
                                    "job_{}_{}",
                                    sanitize_seed_tag(&resolved_ctx.target_name),
                                    iter_count
                                ),
                                edge_type: wb_edge_type.to_string(),
                                src_node_id: format!(
                                    "{}::{}::{}",
                                    active_seed.target_protocol,
                                    active_seed.target_module,
                                    active_seed.target_function
                                ),
                                dst_node_id: compiled_artifacts.property_id.clone(),
                                package_digest: active_seed.package_digest.clone(),
                                disposition: wb_disp.to_string(),
                            },
                        );
                        if let Err(e) = dual_graph.save_atomic(&dual_graph_state_path) {
                            eprintln!(
                                "[DualGraphPersistence] Warning saving {}: {}",
                                dual_graph_state_path.display(),
                                e
                            );
                        }
                    }
                    for partner in feedback_partners.iter().chain(csr_priority_tokens.iter()) {
                        let pt = partner.trim();
                        if !pt.is_empty()
                            && !dynamic_feedback_priorities
                                .iter()
                                .any(|x| x.eq_ignore_ascii_case(pt))
                        {
                            if dynamic_feedback_priorities.len() >= 16 {
                                dynamic_feedback_priorities.remove(0);
                            }
                            dynamic_feedback_priorities.push(pt.to_string());
                        }
                    }
                    println!(
                        "[DualGraphFeedback] status={:?} exec_nodes={} exec_edges={} proto_edges={} derived_combos={} csr_nodes={} thf_hyperedges={} mission_priority_boost={:.4} feedback_priorities={:?}",
                        dg_status,
                        dual_graph.execution_nodes.len(),
                        dual_graph.execution_edges.len(),
                        dual_graph.protocol_edges.len(),
                        derived_cnt,
                        csr_influence_scores.len(),
                        temporal_hyperedges.len(),
                        next_mission_priority_boost,
                        dynamic_feedback_priorities
                    );
                }

                if !rejected_fps.is_empty() {
                    let combined_fp_reason = rejected_fps
                        .iter()
                        .map(|(_, r)| r.as_str())
                        .collect::<Vec<_>>()
                        .join(" | ");
                    let _ = storage_router
                        .apply_cognee_feedback(
                            &exec_event.job_id,
                            selected_arm.name(),
                            selected_arm.name(),
                            "FALSIFIED_FALSE_POSITIVE",
                            &combined_fp_reason,
                        )
                        .await;
                }

                // Emit canonical 10-part OfflinePocBundle.v1 artifacts for verified E3 bounties and E2 technical witnesses
                if !verified_findings.is_empty() || !technical_verified_sub_threshold.is_empty() {
                    let poc_root = if storage_isolated || storage_args.telemetry_dir.is_some() {
                        effective_telemetry_dir.join("poc_bundles")
                    } else {
                        std::path::PathBuf::from("artifacts/poc_bundles")
                    };
                    let (derived_epoch, _) =
                        VmExecutionBridge::derive_epoch_for_checkpoint(resolved_ctx.checkpoint);
                    for (vf, is_e3) in verified_findings
                        .iter()
                        .map(|f| (f, true))
                        .chain(technical_verified_sub_threshold.iter().map(|f| (f, false)))
                    {
                        let mut bundle = shadow_rust_controller::offline_poc_bundle::OfflinePocBundleV1::from_verified_result(
                            vf,
                            resolved_ctx.checkpoint,
                            derived_epoch,
                            active_seed.ptb_commands.clone(),
                            &spec_provenance,
                            &active_spec.observation,
                            &compiled_artifacts.smtlib2_qf_bv256_theorem,
                            exit_code,
                            &raw_output_sha256,
                            DAEMON_TOOL_POLICY_VERSION,
                            is_e3,
                        );
                        bundle.bind_artifact_bytes_sha256(raw_output.as_bytes());
                        let sha_verified =
                            bundle.verify_artifact_bytes_sha256(raw_output.as_bytes());
                        let bundle_dir = poc_root.join(sanitize_seed_tag(&vf.job_id));
                        match bundle.write_bundle_dir(&bundle_dir) {
                            Ok(manifest_path) => {
                                println!(
                                    "[OfflinePocBundle.v1] Emitted tier={} sha256_verified={} manifest={}",
                                    bundle.causal_and_economic_verdict.evidence_tier.as_str(),
                                    sha_verified,
                                    manifest_path.display()
                                );
                            }
                            Err(e) => {
                                eprintln!(
                                    "[OfflinePocBundle.v1] Failed writing bundle '{}': {}",
                                    bundle_dir.display(),
                                    e
                                );
                            }
                        }
                    }
                }
                if !verified_findings.is_empty() {
                    let dump_path =
                        storage_router.dump_latest_verified_bounties(&verified_findings)?;
                    println!(
                        "[StorageRouter] Dumped verified bounties to: {}",
                        dump_path.display()
                    );
                }

                let coverage_delta_bps = if bandit_decision.net_new_unique_edges_delta == 0 {
                    0
                } else if measured_metrics.code_fb_edges_total > 0 {
                    ((bandit_decision.net_new_unique_edges_delta as f64
                        / measured_metrics.code_fb_edges_total as f64)
                        .clamp(0.0, 1.0)
                        * 10_000.0)
                        .round() as u32
                } else {
                    ((bandit_decision.net_new_unique_edges_delta as f64 / 1000.0).min(1.0)
                        * 10_000.0)
                        .round() as u32
                };

                let cycle_run_id = format!(
                    "RUN-{:06}-{}-{}",
                    iter_count,
                    sanitize_seed_tag(&resolved_ctx.target_name),
                    sanitize_seed_tag(&compiled_artifacts.property_id)
                );
                let (cycle_verdict, cycle_next_decision) =
                    derive_closed_loop_verdict_and_next_decision(
                        !verified_findings.is_empty(),
                        !technical_verified_sub_threshold.is_empty(),
                        !rejected_fps.is_empty(),
                        bandit_decision.outcome_class,
                        guardrail_engaged,
                        &execution_status,
                    );
                let closed_loop_receipt =
                    shadow_rust_controller::storage_router::ClosedLoopCycleReceipt::new(
                        cycle_run_id.clone(),
                        format!(
                            "{}::{}::{}",
                            active_seed.target_protocol,
                            active_seed.target_module,
                            active_seed.target_function
                        ),
                        compiled_artifacts.property_id.clone(),
                        effective_atlas_e1_prior,
                        selected_arm.name(),
                        arm_cap_profile.solver_family,
                        cycle_verdict,
                        cycle_patched_control.clone(),
                        cycle_next_decision,
                        Utc::now().timestamp_millis(),
                    )
                    .with_generation_identity(
                        live_generation
                            .as_ref()
                            .map(|generation| generation.generation_id())
                            .unwrap_or_default(),
                        live_generation
                            .as_ref()
                            .map(|generation| generation.snapshot_sha256.clone())
                            .unwrap_or_default(),
                        live_generation
                            .as_ref()
                            .map(|generation| generation.checkpoint_seq)
                            .unwrap_or(0),
                    );
                let closed_loop_receipt_json = closed_loop_receipt_json_with_target_package_digest(
                    &closed_loop_receipt,
                    &active_seed.package_digest,
                )?;
                println!(
                    "[ClosedLoopReceipt] run_id={} target={} invariant_id={} package_digest={} snapshot_sha256={} leontief_prior={:.4} ucb_arm={} verifier_family={} verdict={} patched_control={} next_decision={} payload_sha256={}",
                    closed_loop_receipt.run_id,
                    closed_loop_receipt.target,
                    closed_loop_receipt.invariant_id,
                    active_seed.package_digest,
                    closed_loop_receipt.snapshot_sha256,
                    closed_loop_receipt.leontief_prior,
                    closed_loop_receipt.ucb_arm,
                    closed_loop_receipt.verifier_family,
                    closed_loop_receipt.verdict,
                    closed_loop_receipt.patched_control,
                    closed_loop_receipt.next_decision,
                    closed_loop_receipt.payload_sha256
                );
                // PKG-148: the opt-in live debug trace append (metadata + rename +
                // append) is blocking IO; build the record here and append it on the
                // blocking pool. Trace record contents are unchanged.
                let live_debug_record = serde_json::json!({
                    "ts_utc": Utc::now().to_rfc3339(),
                    "run_id": closed_loop_receipt.run_id,
                    "iter": iter_count,
                    "arm": selected_arm.name(),
                    "arm_score": selected_arm_score,
                    "target": closed_loop_receipt.target,
                    "package_digest": active_seed.package_digest,
                    "snapshot_sha256": closed_loop_receipt.snapshot_sha256,
                    "defect_triple": active_seed.defect_triple_id,
                    "execution_status": execution_status,
                    "exit_code": exit_code,
                    "duration_ms": duration_ms,
                    "stderr_tail": sanitize_debug_stderr_tail(&raw_output),
                    "verdict": closed_loop_receipt.verdict,
                    "patched_control": closed_loop_receipt.patched_control,
                    "next_decision": closed_loop_receipt.next_decision,
                    "bandit_class": bandit_decision.outcome_class.as_str(),
                    "reward": final_reward,
                    "leontief_prior": effective_atlas_e1_prior,
                    "e2_count": technical_verified_sub_threshold.len(),
                    "e3_count": verified_findings.len(),
                });
                let live_debug_ipc_dir = effective_ipc_dir.clone();
                let _ = tokio::task::spawn_blocking(move || {
                    append_live_debug_trace_if_enabled(&live_debug_ipc_dir, &live_debug_record)
                })
                .await;
                if !dry_run {
                    let is_calib_target = active_seed
                        .target_protocol
                        .to_ascii_lowercase()
                        .contains("calibration");
                    // PKG-148: the combination feedback append (CSV header probe +
                    // append) is blocking IO; relocate it to the blocking pool. The
                    // written record and its fail-closed guards are unchanged.
                    let feedback_ipc_dir = effective_ipc_dir.clone();
                    let feedback_outcome_class = bandit_decision.outcome_class;
                    let feedback_run_id = closed_loop_receipt.run_id.clone();
                    let feedback_protocol = active_seed.target_protocol.clone();
                    let feedback_module_fn = format!(
                        "{}::{}",
                        active_seed.target_module, active_seed.target_function
                    );
                    let feedback_triplet =
                        format!("DT_{}_{}", active_seed.defect_triple_id, pred_label);
                    let feedback_arm = selected_arm.name().to_string();
                    let feedback_reward = final_reward;
                    let feedback_is_calib = is_calib_target;
                    let observation_bus_path = storage_router.effective_ipc_bus_db_path();
                    let observation = IpcFrameworkObservationRow {
                        run_id: feedback_run_id.clone(),
                        framework_id: feedback_arm.clone(),
                        target_slug: resolved_ctx.target_name.clone(),
                        module_fn: feedback_module_fn.clone(),
                        defect_class: feedback_triplet.clone(),
                        reward_class: framework_observation_reward_class(
                            feedback_outcome_class,
                            &execution_status,
                            exit_code,
                            feedback_is_calib,
                        )
                        .to_string(),
                        observed_delta: if feedback_reward.is_finite() {
                            feedback_reward.max(0.0)
                        } else {
                            0.0
                        },
                        source_sha256: raw_output_sha256.clone(),
                        observed_at_ms: Utc::now().timestamp_millis(),
                    };
                    let _ = tokio::task::spawn_blocking(move || {
                        match persist_framework_observation(&observation_bus_path, &observation) {
                            Ok(inserted) => println!(
                                "[ControlChannel] writer=ipc_framework_observations run_id={} inserted={} reward_class={} observed_delta={}",
                                observation.run_id,
                                inserted,
                                observation.reward_class,
                                observation.observed_delta
                            ),
                            Err(error) => {
                                eprintln!("[ControlChannel][OBSERVATION_ERROR] {}", error)
                            }
                        }
                        append_ucb_combination_feedback(
                            &feedback_ipc_dir,
                            feedback_outcome_class,
                            &feedback_run_id,
                            &feedback_protocol,
                            &feedback_module_fn,
                            &feedback_triplet,
                            &feedback_arm,
                            feedback_reward,
                            feedback_is_calib,
                        )
                    })
                    .await;
                }

                let telem_row = Ucb1BiTelemetryRow {
                    run_id: cycle_run_id,
                    source_revision: "v0.0.4-sovereign".to_string(),
                    mission_id: mission_key.clone(),
                    d1_protocol: active_seed.target_protocol.clone(),
                    d2_triplet: format!("DT_{}_{}", active_seed.defect_triple_id, pred_label),
                    arm_name: selected_arm.name().to_string(),
                    discounted_pulls: bandit
                        .arms
                        .get(&selected_arm)
                        .map(|s| s.discounted_pulls)
                        .unwrap_or(iter_count as f64),
                    empirical_mean: bandit
                        .arms
                        .get(&selected_arm)
                        .map(|s| s.empirical_mean)
                        .unwrap_or(final_reward),
                    exploration_bonus: bandit.compute_exploration_bonus(selected_arm),
                    cognee_penalty: bandit
                        .cognee_penalty_offset
                        .get(&selected_arm)
                        .copied()
                        .unwrap_or(0.0),
                    ucb_score: selected_arm_score,
                    measured_reward: final_reward,
                    coverage_delta_bps,
                    witness_status,
                    duration_ms,
                    timestamp_utc: Utc::now().to_rfc3339(),
                    // PKG-165 T1 (UCB1 BI writer closure): the row is bound to
                    // the REALLY executed framework run - the daemon
                    // generation (iteration), the executed 4D seed target's
                    // package digest, the real process exit code, and a
                    // real-execution flag that is false for dry-run dispatches
                    // and never-spawned (role-blocked / tool-unavailable)
                    // arms. The checked writer below refuses unbound rows.
                    generation: u32::try_from(iter_count).unwrap_or(0),
                    package_digest: active_seed.package_digest.clone(),
                    real_execution: !dry_run
                        && !matches!(exec_status_enum, ExecutionStatus::Unsupported),
                    exit_code: Some(exit_code),
                };
                {
                    let telem_row_clone = telem_row.clone();
                    let ev_line_opt = serde_json::to_string(&exec_event).ok();
                    let receipt_line_opt = serde_json::to_string(&closed_loop_receipt_json).ok();
                    let eff_telem_dir = effective_telemetry_dir.clone();
                    let resolved_memory_dir =
                        shadow_rust_controller::storage_router::resolve_shadow_memory_dir(
                            &storage_router.config.base_data_dir,
                        );
                    let use_explicit_telem_dir =
                        storage_isolated || storage_args.telemetry_dir.is_some();
                    let _ = tokio::task::spawn_blocking(move || {
                        use std::io::Write;
                        let append_jsonl = |path: &std::path::Path, line: Option<&str>| {
                            if let Some(raw) = line {
                                if let Ok(mut f) = std::fs::OpenOptions::new()
                                    .create(true)
                                    .append(true)
                                    .open(path)
                                {
                                    let _ = writeln!(f, "{}", raw);
                                }
                            }
                        };
                        // PKG-165 T1: the UCB1 BI telemetry row is appended
                        // ONLY for really executed runs (checked writer with
                        // real-execution binding); dry-run or never-spawned
                        // cycles append NO row (no synthetic pulls/rewards),
                        // and every write failure is reported, never dropped.
                        let append_ucb1_checked = |path: &std::path::Path| {
                            if telem_row_clone.real_execution {
                                if let Err(error) =
                                    telem_row_clone.append_bi_telemetry_jsonl_checked(path)
                                {
                                    eprintln!("[UCB1Telemetry][WRITE_ERROR] {}", error);
                                }
                            } else {
                                println!(
                                    "[UCB1Telemetry] no row for {}: no real framework execution this cycle (dry-run or unspawned arm)",
                                    path.display()
                                );
                            }
                        };
                        if use_explicit_telem_dir {
                            if std::fs::create_dir_all(&eff_telem_dir).is_ok() {
                                append_ucb1_checked(
                                    &eff_telem_dir.join("ucb1_bi_telemetry.jsonl"),
                                );
                                append_jsonl(
                                    &eff_telem_dir.join("execution_events.jsonl"),
                                    ev_line_opt.as_deref(),
                                );
                                append_jsonl(
                                    &eff_telem_dir.join("closed_loop_receipts.jsonl"),
                                    receipt_line_opt.as_deref(),
                                );
                            }
                        } else {
                            if std::fs::create_dir_all(&resolved_memory_dir).is_ok() {
                                append_ucb1_checked(
                                    &resolved_memory_dir.join("ucb1_bi_telemetry.jsonl"),
                                );
                                append_jsonl(
                                    &resolved_memory_dir.join("closed_loop_receipts.jsonl"),
                                    receipt_line_opt.as_deref(),
                                );
                            }
                            let ops_telem_dir = std::path::Path::new("artifacts/telemetry");
                            if std::fs::create_dir_all(ops_telem_dir).is_ok() {
                                append_ucb1_checked(
                                    &ops_telem_dir.join("ucb1_bi_telemetry.jsonl"),
                                );
                                append_jsonl(
                                    &ops_telem_dir.join("execution_events.jsonl"),
                                    ev_line_opt.as_deref(),
                                );
                                append_jsonl(
                                    &ops_telem_dir.join("closed_loop_receipts.jsonl"),
                                    receipt_line_opt.as_deref(),
                                );
                            }
                        }
                    })
                    .await;
                }

                let neo_entry = neo4j_map.entry(module_id.clone()).or_insert((0, 0.0));
                neo_entry.0 += 1;
                neo_entry.1 = telem_row.ucb_score;

                live_e3_bounties_total += verified_findings.len() as u64;
                live_e2_witnesses_total += technical_verified_sub_threshold.len() as u64;
                if !verified_findings.is_empty()
                    || !technical_verified_sub_threshold.is_empty()
                    || !rejected_fps.is_empty()
                {
                    live_gate_candidates_total += 1;
                }
                for vf in &verified_findings {
                    live_recent_candidates.push(serde_json::json!({
                        "tier": "E3_BOUNTY",
                        "job_id": vf.job_id,
                        "property_id": vf.property_id,
                        "protocol": vf.target_protocol,
                        "module": vf.target_module,
                        "primary_tool": vf.evaluated_tool,
                        "secondary_tool": vf.secondary_tool,
                        "dual_tool_confirmation": vf.dual_tool_confirmation,
                        "p_bounty_score": vf.p_bounty_score,
                        "timestamp_utc": telem_row.timestamp_utc
                    }));
                }
                for tvf in &technical_verified_sub_threshold {
                    live_recent_candidates.push(serde_json::json!({
                        "tier": "E2_TECHNICAL_WITNESS",
                        "job_id": tvf.job_id,
                        "property_id": tvf.property_id,
                        "protocol": tvf.target_protocol,
                        "module": tvf.target_module,
                        "primary_tool": tvf.evaluated_tool,
                        "secondary_tool": tvf.secondary_tool,
                        "dual_tool_confirmation": tvf.dual_tool_confirmation,
                        "p_bounty_score": tvf.p_bounty_score,
                        "timestamp_utc": telem_row.timestamp_utc
                    }));
                }
                for (rej_id, reason) in &rejected_fps {
                    let rule_key = reason
                        .split(':')
                        .next()
                        .unwrap_or("REJECTED")
                        .trim()
                        .to_string();
                    *live_rejected_by_rule.entry(rule_key.clone()).or_insert(0) += 1;
                    live_recent_candidates.push(serde_json::json!({
                        "tier": "REJECTED_FP",
                        "job_id": rej_id,
                        "rule": rule_key,
                        "reason": reason,
                        "protocol": active_seed.target_protocol,
                        "module": active_seed.target_module,
                        "function": active_seed.target_function,
                        "arm": selected_arm.name(),
                        "timestamp_utc": telem_row.timestamp_utc
                    }));
                }
                if live_recent_candidates.len() > 20 {
                    let drop_n = live_recent_candidates.len() - 20;
                    live_recent_candidates.drain(0..drop_n);
                }
                if bandit_decision.should_record_pull {
                    discounted_arm_states
                        .entry(selected_arm)
                        .or_insert_with(|| {
                            shadow_scheduler::DiscountedUcbArmState::new(selected_arm.name())
                        });
                    for (&arm_key, arm_disc_state) in &mut discounted_arm_states {
                        arm_disc_state.record_step(
                            arm_key == selected_arm,
                            final_reward,
                            shadow_scheduler::DEFAULT_DISCOUNT_GAMMA,
                        );
                    }
                }
                let pareto_fitness_5d = shadow_scheduler::ParetoFitness5D {
                    edge_coverage: coverage_estimate,
                    state_novelty: (measured_novel_states as f64 / 1000.0).clamp(0.0, 1.0),
                    invariant_drift: measured_drift,
                    reproducibility_score: measured_repro,
                    execution_cost: duration_ms as f64 / 1000.0,
                };
                let iter_telemetry_span = live_monitor.build_telemetry_span(
                    &exec_event.job_id,
                    selected_arm.name(),
                    duration_ms as f64,
                    0,
                    execution_status == "Completed",
                );
                let iter_handoff_span = live_monitor.build_handoff_span(
                    &exec_event.job_id,
                    "RustController",
                    selected_arm.name(),
                    iter_count,
                    &active_seed.package_digest,
                    smt_ig_bits.max(coverage_estimate),
                    (duration_ms.max(1) as f64) / 1000.0,
                );
                let handoff_ig_per_sec = iter_handoff_span.compute_ig_per_sec();
                let handoff_early_abort = iter_handoff_span
                    .should_early_abort(1.0, shadow_observability::DEFAULT_MIN_HANDOFF_IG_PER_SEC);
                if handoff_early_abort {
                    eprintln!(
                        "[FrameworkHandoffSpan][EARLY_ABORT] arm={} ig_per_sec={:.6e} < 1e-4 (cpu_s={:.3})",
                        selected_arm.name(),
                        handoff_ig_per_sec,
                        iter_handoff_span.cpu_seconds
                    );
                }
                if !dry_run {
                    let summary_dir = if storage_isolated || storage_args.telemetry_dir.is_some() {
                        effective_telemetry_dir.clone()
                    } else {
                        std::path::PathBuf::from("artifacts/telemetry")
                    };
                    if tokio::fs::create_dir_all(&summary_dir).await.is_ok() {
                        let ki = &invariant_synthesizer.knowledge_index;
                        let rejected_fps_total: u64 = live_rejected_by_rule.values().sum();
                        let summary_payload = serde_json::json!({
                            "updated_at_utc": telem_row.timestamp_utc,
                            "total_iterations": iter_count,
                            "bound_local_crates_count": shadow_rust_controller::bound_local_crates_count(),
                            "monitor_topology_ok": monitor_topology_ok,
                            "exploration_reserve_ratio": shadow_scheduler::MANDATORY_EXPLORATION_RESERVE,
                            "telemetry_span": iter_telemetry_span,
                            "handoff_ig_per_sec": handoff_ig_per_sec,
                            "handoff_early_abort": handoff_early_abort,
                            "closed_loop_receipt": &closed_loop_receipt_json,
                            "observability_baseline": live_monitor.system_reliability_baseline(),
                            "pareto_fitness_5d": pareto_fitness_5d,
                            "e3_verified_bounties_count": live_e3_bounties_total,
                            "e2_technical_witnesses_count": live_e2_witnesses_total,
                            "gate_candidates_seen": live_gate_candidates_total,
                            "rejected_fps_total": rejected_fps_total,
                            "rejected_by_rule": live_rejected_by_rule,
                            "recent_candidates": live_recent_candidates,
                            "real_validation_score": last_real_validation_score,
                            "parallel_validation_queue": live_validation_queue,
                            "level1_strategy_bandit": bandit.strategy_family_bandit.to_json(),
                            "active_movy_hotspots": live_movy_hotspots_summary,
                            "domain_knowledge_loaded": {
                                "valid_patterns": ki.valid_catalog_patterns_count(),
                                "stubs_filtered": ki.placeholder_stub_patterns_count(),
                                "group1_findings": ki.group1_findings.len(),
                                "group2_templates": ki.group2_templates.len(),
                                "group3_calib_pairs": ki.group3_calibration_pairs.len(),
                                "missions_796": ki.triplet_missions_796.len(),
                                "clean_advisories": ki.clean_move_advisories_count,
                                "stores": ki.loaded_knowledge_stores
                            }
                        });
                        if let Ok(summary_text) = serde_json::to_string_pretty(&summary_payload) {
                            let target_path = summary_dir.join("live_findings_summary.json");
                            let tmp_path = summary_dir
                                .join(format!(".live_findings_summary.{}.tmp", std::process::id()));
                            if tokio::fs::write(&tmp_path, summary_text).await.is_ok() {
                                let _ = tokio::fs::rename(&tmp_path, &target_path).await;
                            }
                        }
                    }
                    let rejected_fps_total_hb: u64 = live_rejected_by_rule.values().sum();
                    let _ = storage_router.update_ipc_controller_heartbeat(
                        &shadow_rust_controller::storage_router::IpcControllerHeartbeat {
                            instance_id: format!("shadow-rust-controller-{}", std::process::id()),
                            cloud_target: live_monitor.config.cloud_target.clone(),
                            total_iterations: iter_count,
                            bound_local_crates: shadow_rust_controller::bound_local_crates_count(),
                            monitor_topology_ok,
                            e1_candidates_seen: live_gate_candidates_total,
                            e2_witnesses_total: live_e2_witnesses_total,
                            e3_bounties_total: live_e3_bounties_total,
                            falsified_fp_total: rejected_fps_total_hb,
                            unproven_total: live_unproven_total,
                            last_validation_score: last_real_validation_score,
                        },
                    );
                    let _ = storage_router.record_stream_telemetry(
                        &shadow_rust_controller::storage_router::IpcStreamTelemetryRecord {
                            stream_id: "controller_to_ipc_bus".to_string(),
                            channel_name: "sqlite_wal_zero_json".to_string(),
                            producer_fw: "RustController".to_string(),
                            consumer_fw: selected_arm.name().to_string(),
                            rows_transferred: iter_count,
                            bytes_transferred: iter_count.saturating_mul(256),
                            rows_per_sec: (1000.0 / (duration_ms.max(1) as f64)).max(0.001),
                            bytes_per_sec: (256_000.0 / (duration_ms.max(1) as f64)).max(1.0),
                            p50_us: (duration_ms as f64) * 500.0,
                            p99_us: (duration_ms as f64) * 990.0,
                            recorded_at_ms: Utc::now().timestamp_millis(),
                        },
                    );
                    if let Err(e) = storage_router.record_closed_loop_receipt(&closed_loop_receipt)
                    {
                        eprintln!(
                            "[ClosedLoopReceipt] Warning persisting receipt '{}': {}",
                            closed_loop_receipt.run_id, e
                        );
                    } else {
                        // PKG-163 REVIEW FIX (async worker): the extra target-package-digest
                        // SQLite binding (IMMEDIATE transaction: PRAGMA table_info + ALTER +
                        // UPDATE + readback) is blocking rusqlite work and must not run on
                        // the async worker; relocate it to the blocking pool (same
                        // fail-closed error contract and the same honest
                        // TARGET_BINDING_ERROR report - no snapshot/live-control digest
                        // substitution performed).
                        let bind_config = storage_router.config.clone();
                        let bind_run_id = closed_loop_receipt.run_id.clone();
                        let bind_package_digest = active_seed.package_digest.clone();
                        let bind_result = tokio::task::spawn_blocking(move || {
                            let bind_router =
                                shadow_rust_controller::storage_router::StorageRouter::new(
                                    bind_config,
                                );
                            bind_closed_loop_receipt_target_package_digest(
                                &bind_router,
                                &closed_loop_receipt,
                                &bind_package_digest,
                            )
                        })
                        .await
                        .unwrap_or_else(|join_error| {
                            Err(format!("closed-loop binding worker join: {}", join_error))
                        });
                        if let Err(e) = bind_result {
                            eprintln!(
                                "[ClosedLoopReceipt][TARGET_BINDING_ERROR] run_id={} error={} \
                                 (no snapshot/live-control digest substitution performed)",
                                bind_run_id, e
                            );
                        }
                    }
                }

                // 8b. Closed-Loop Episodic & Anti-Repeat Graph Writeback (Sophia III + Cognee + Bandit SQLite + Neo4j L3)
                if !dry_run {
                    if let Err(e) = storage_router.persist_bandit_state(
                        &bandit,
                        selected_arm.name(),
                        final_reward,
                        final_reward.clamp(0.0, 1.0),
                        &pred_label,
                        &exec_event.job_id,
                        &exec_event.spec_provenance,
                    ) {
                        eprintln!(
                            "[BanditPersistence] Failed to persist strategy_bandit_state: {}",
                            e
                        );
                    }
                    if !storage_isolated && !cloud_sync.is_bq_disabled() {
                        match storage_router
                            .replay_delta_log_to_bigquery(&cloud_sync, None)
                            .await
                        {
                            Ok(replayed) if replayed > 0 => {
                                println!("[StorageRouter] Replayed {} buffered delta record(s) to BigQuery Primary", replayed);
                            }
                            Ok(_) => {}
                            Err(e) => {
                                eprintln!("[StorageRouter] Delta replay deferred (staying on failover/local log): {}", e);
                            }
                        }
                        if mode != "edge"
                            && iter_count % 5 == 0
                            && storage_router.is_failover_active()
                        {
                            if let Some(tok) = cloud_sync.fetch_gcp_access_token().await {
                                if let Ok(rows) = cloud_sync
                                    .fetch_prioritized_4d_missions(0.85, 16, Some(&tok))
                                    .await
                                {
                                    let targets =
                                        prioritized_4d_audit_targets(&rows, &dynamic_missions);
                                    if !targets.is_empty() {
                                        bq_audit_priorities = targets;
                                        println!("[4D TVF] {} grounded audit priorities queued for next iteration", bq_audit_priorities.len());
                                    }
                                    storage_router.restore_bigquery_primary();
                                }
                            }
                        }
                    }
                    let should_apply_cognee_negative_feedback = verified_findings.is_empty()
                        && technical_verified_sub_threshold.is_empty()
                        && rejected_fps.is_empty()
                        && (matches!(
                            exec_status_enum,
                            ExecutionStatus::Failed | ExecutionStatus::Timeout
                        ) || (exec_event.formal_verdict == "ToolError"
                            && execution_status != "ToolUnavailable")
                            || telem_row.witness_status == "WITNESS_REJECTED_FP");
                    if should_apply_cognee_negative_feedback {
                        let _ = storage_router
                            .apply_cognee_feedback(
                                &exec_event.job_id,
                                selected_arm.name(),
                                selected_arm.name(),
                                &telem_row.witness_status,
                                &format!(
                                    "Blocked/error/FP iteration on {} (status={}, verdict={}, provenance={})",
                                    module_id, exec_event.execution_status, exec_event.formal_verdict, exec_event.spec_provenance
                                ),
                            )
                            .await;
                    }
                    let sophia_mk =
                        shadow_rust_controller::storage_router::SophiaMissionKey::from_seed(
                            active_seed,
                            Some(&compiled_artifacts.property_id),
                            DAEMON_TOOL_POLICY_VERSION,
                        );
                    if let Ok((ep_cnt, ev_cnt, neo_ok)) = storage_router
                        .record_daemon_iteration_with_mission_key(
                            &exec_event.job_id,
                            &compiled_artifacts.property_id,
                            &active_seed.target_protocol,
                            &active_seed.target_module,
                            &active_seed.target_function,
                            active_seed.defect_triple_id,
                            selected_arm.name(),
                            &telem_row.arm_name,
                            final_reward,
                            telem_row.ucb_score,
                            &telem_row.witness_status,
                            &sophia_mk,
                            &real_evidence_refs,
                        )
                        .await
                    {
                        println!(
                            "[Sophia III + Cognee + Neo4j L3] Episode recorded (sophia_episodes={}, cognee_events={}, neo4j_updated={})",
                            ep_cnt, ev_cnt, neo_ok
                        );
                    }
                }

                circuit_breaker.record_step(selected_arm, final_reward, None);

                if max_iters > 0 && iter_count >= max_iters {
                    println!("\n[RUST-CONTROLLER-DAEMON] Successfully completed {} requested iterations. Terminating daemon.", iter_count);
                    break;
                }

                let sleep_secs = if max_iters > 0 {
                    poll_interval_secs.min(2)
                } else {
                    poll_interval_secs
                };
                tokio::time::sleep(tokio::time::Duration::from_secs(sleep_secs)).await;
            }
        }

        Commands::Synthesize { mission_id } => {
            println!("[RUST-CONTROLLER] Running Multi-Protocol Synthesis across heavy framework outputs for: {}", mission_id);
            let synth_missions =
                shadow_rust_controller::search_space_4d::load_dynamic_5memory_ring_missions(
                    std::path::Path::new("."),
                    1,
                );
            let active_seed = synth_missions.into_iter().next().unwrap_or_else(|| {
                shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D::new_canonical(
                    "NAVI_Prime",
                    "lending",
                    "liquidate",
                    "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
                    339738000,
                    0,
                    0,
                )
            });
            let default_move_targets =
                shadow_rust_controller::storage_router::resolve_move_targets_dir();
            // PKG-148: the audit-path target resolution is a blocking filesystem
            // walk; relocate it to the blocking pool (resolved context unchanged).
            let ctx = {
                let audit_resolve_protocol = active_seed.target_protocol.clone();
                let audit_resolve_targets = default_move_targets.clone();
                tokio::task::spawn_blocking(move || {
                    VmExecutionBridge::resolve_target_package_and_snapshot(
                        &audit_resolve_protocol,
                        &audit_resolve_targets,
                    )
                })
                .await
                .expect("PKG-148 audit target resolution blocking task failed")
            };
            let (_spec, compiled) =
                shadow_rust_controller::generated_invariants::synthesize_dynamic_property_spec(
                    &active_seed,
                    None,
                );
            let protos = [active_seed.target_protocol.as_str()];
            let parallax = Some(
                ParallaxForkRunner::new(ParallaxForkConfig::default())
                    .replay_checkpoints(&mission_id, Some(&protos))
                    .await?,
            );
            let target_mod = format!(
                "{}::{}::{}",
                active_seed.target_protocol, active_seed.target_module, active_seed.target_function
            );
            let prover = Some(
                ProverSmtRunner::new(ProverSmtConfig::default())
                    .verify_spec(&target_mod, &compiled.smtlib2_qf_bv256_theorem)
                    .await?,
            );

            let mut static_warnings = Vec::new();
            if let Ok(ms_res) =
                VmExecutionBridge::run_movescanner_cli(&ctx.package_path, None).await
            {
                if !ms_res.stdout.trim().is_empty() {
                    static_warnings.extend(
                        ms_res
                            .stdout
                            .lines()
                            .take(5)
                            .map(|s| format!("MoveScanner: {}", s)),
                    );
                }
            }

            let inputs = RawFrameworkInputs {
                parallax_report: parallax,
                prover_report: prover,
                static_taint_warnings: static_warnings,
            };

            let synthesis = MultiProtocolAggregator::synthesize(&inputs);
            println!("{}", serde_json::to_string_pretty(&synthesis)?);
        }

        Commands::Audit {
            mission_id,
            project,
            dry_run,
        } => {
            println!(
                "[RUST-CONTROLLER] Executing End-to-End Multi-Strategy Audit + Anti-FP Gate (mission={}, project={}, dry_run={})",
                mission_id, project, dry_run
            );
            let audit_cfg = apply_storage_isolation(&storage_args, Some(&project));
            let audit_telem_dir = audit_cfg
                .telemetry_dir
                .clone()
                .unwrap_or_else(|| audit_cfg.base_data_dir.join("memory"));
            let mut storage_router =
                shadow_rust_controller::storage_router::StorageRouter::new(audit_cfg);
            let mut bandit = shadow_rust_controller::scheduler::Ucb1Bandit::default();
            let mut selected_seed: Option<
                shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
            > = None;
            let mut audit_accumulation = shadow_rust_controller::accumulation_engine::AccumulationTracker::new(
                shadow_rust_controller::accumulation_engine::TemporalZoomLevel::ShortTermCheckpoints,
                format!("AUDIT-{mission_id}"),
            );
            let accumulation_path = audit_telem_dir.join(format!(
                "audit_accumulation_{}.json",
                mission_id
                    .chars()
                    .map(|c| if c.is_ascii_alphanumeric() || c == '-' {
                        c
                    } else {
                        '_'
                    })
                    .collect::<String>()
            ));
            if !dry_run {
                if let Ok(raw) = tokio::fs::read_to_string(&accumulation_path).await {
                    if let Ok(restored) = serde_json::from_str::<
                        shadow_rust_controller::accumulation_engine::AccumulationTracker,
                    >(&raw)
                    {
                        audit_accumulation = restored;
                    }
                }
            }

            if !dry_run {
                let persisted_fb = storage_router.load_persisted_feedback_state();
                let hydrated = bandit.hydrate_from_persisted_feedback(&persisted_fb);
                let cognee_synced = bandit
                    .sync_penalties_from_cognee_json(&storage_router.config.cognee_feedback_path);
                let dynamic_missions = load_daemon_missions(
                    storage_args.missions_file.as_deref(),
                    std::path::Path::new("."),
                )
                .map_err(|e| format!("Invalid --missions-file: {}", e))?;
                if !dynamic_missions.is_empty() {
                    let (t1, t2, t3) =
                        shadow_rust_controller::search_planner::SearchPlanner::partition_into_3tiers(
                            &dynamic_missions,
                        );
                    let empty_visits = std::collections::HashMap::new();
                    let effective_ipc_dir =
                        shadow_rust_controller::storage_router::resolve_shadow_ipc_root();
                    let data_root =
                        shadow_rust_controller::storage_router::resolve_shadow_data_root();
                    let leontief_priors = load_leontief_priors_with_data_fallback(
                        &effective_ipc_dir,
                        &data_root,
                        Some(shadow_rust_controller::vm_execution_bridge::LIVE_FORK_FALLBACK_CHECKPOINT),
                        None,
                    );
                    let (mut leontief_priors, leontief_generation) = leontief_priors;
                    let expected_generation_id = leontief_generation
                        .as_ref()
                        .map(|generation| generation.generation_id());
                    if !leontief_priors.is_empty() && expected_generation_id.is_none() {
                        eprintln!(
                            "[Audit Adaptive Selection] non-empty priors without generation_id rejected (fail-closed)"
                        );
                        leontief_priors.clear();
                    }
                    let sel = shadow_rust_controller::mission_filter::select_next_adaptive_mission_idx_with_priors(
                        &dynamic_missions,
                        &[("Tier1", &t1), ("Tier2", &t2), ("Tier3", &t3)],
                        1,
                        None,
                        dry_run,
                        &persisted_fb,
                        &empty_visits,
                        &[],
                        "FOCUSED_EXP_WEIGHTED",
                        None,
                        &leontief_priors,
                    );
                    println!(
                        "[Audit Adaptive Selection] mission_idx={} score={:.4} total_visits={} fb_offset={:.4} sophia_skipped={} (hydrated_fb={}, cognee_synced={})",
                        sel.mission_idx,
                        sel.mission_score,
                        sel.total_visits,
                        sel.fb_offset,
                        sel.sophia_skipped,
                        hydrated,
                        cognee_synced,
                    );
                    selected_seed = dynamic_missions.get(sel.mission_idx).cloned();
                }
            }

            let (report, summary) =
                MultiProtocolAggregator::execute_multi_strategy_audit_with_accumulation(
                    &mission_id,
                    &project,
                    dry_run,
                    &mut bandit,
                    selected_seed.as_ref(),
                    None,
                    if dry_run {
                        None
                    } else {
                        Some(&mut audit_accumulation)
                    },
                )
                .await?;
            if !dry_run {
                if let Some(parent) = accumulation_path.parent() {
                    let _ = tokio::fs::create_dir_all(parent).await;
                }
                if let Ok(raw) = serde_json::to_vec_pretty(&audit_accumulation) {
                    let tmp =
                        accumulation_path.with_extension(format!("{}.tmp", std::process::id()));
                    if tokio::fs::write(&tmp, raw).await.is_ok() {
                        let _ = tokio::fs::rename(&tmp, &accumulation_path).await;
                    }
                }
            }

            // Phase-4 Closed-Loop Feedback
            let mut strictly_verified_ids: std::collections::HashSet<String> =
                std::collections::HashSet::new();
            let mut strict_rejected_fps: Vec<(String, String)> = Vec::new();
            // PKG-148: the audit registry read is a blocking file read; relocate it
            // to the blocking pool. A failed task yields the same default gate as a
            // missing registry file (fail-closed).
            let audit_validation_gate = tokio::task::spawn_blocking(|| {
                ValidationGate::from_registry_file(std::path::Path::new(
                    "data/knowledge/sui_mainnet_live_registry.json",
                ))
                .unwrap_or_default()
            })
            .await
            .unwrap_or_default();
            for vf in &report.anti_fp_filter_report.passed_verified_findings {
                match evaluate_finding_with_validation_gate(
                    vf,
                    report.circuit_breaker_tripped_on_stagnant_job,
                    &audit_validation_gate,
                ) {
                    Ok(strict_verdict) => {
                        println!(
                            "[Audit StrictGateVerdict] Finding {} verified={}: {:?}",
                            vf.job_id,
                            strict_verdict.overall_verified,
                            strict_verdict.rejection_reason
                        );
                        // Audit does not execute the independent witnesses and coupled patched
                        // replay required for E2/E3. Its arithmetic gate is advisory only.
                        if strict_verdict.technical_verified || strict_verdict.overall_verified {
                            strictly_verified_ids.insert(vf.job_id.clone());
                            println!(
                                "[Audit StrictlyVerified] Finding {} passed strict gates (net=${:.2})",
                                vf.job_id, strict_verdict.gate_c_net_extraction_usd
                            );
                        } else {
                            let reason = strict_verdict
                                .rejection_reason
                                .unwrap_or_else(|| "REJECTED_STRICT_GATE".to_string());
                            eprintln!(
                                "[Audit StrictGateVerdict Blocked] Finding {}: {}",
                                vf.job_id, reason
                            );
                            strict_rejected_fps.push((vf.job_id.clone(), reason));
                        }
                    }
                    Err(reason) => {
                        eprintln!(
                            "[Audit ValidationGate Blocked] Finding {}: {}",
                            vf.job_id, reason
                        );
                        strict_rejected_fps.push((vf.job_id.clone(), reason));
                    }
                }
            }

            let mut seen_fp_rules = std::collections::HashSet::new();
            for fp in report
                .anti_fp_filter_report
                .rejected_false_positives
                .iter()
                .chain(strict_rejected_fps.iter())
            {
                let rule_key =
                    fp.1.split(':')
                        .next()
                        .unwrap_or(fp.1.as_str())
                        .trim()
                        .to_string();
                if seen_fp_rules.len() >= 8 || !seen_fp_rules.insert(rule_key) {
                    continue;
                }
                let _ = storage_router
                    .apply_cognee_feedback(
                        &format!("AUDIT-FP-{}", mission_id),
                        &fp.0,
                        summary.selected_arm.name(),
                        "FALSIFIED_FALSE_POSITIVE",
                        &fp.1,
                    )
                    .await;
            }

            let discounted_total: f64 = bandit
                .arms
                .values()
                .map(|s| {
                    if s.discounted_pulls > 0.0 {
                        s.discounted_pulls
                    } else {
                        s.pulls as f64
                    }
                })
                .sum();
            let ln_t = discounted_total.max(1.0).ln();
            let sel_stats = bandit.arms.get(&summary.selected_arm);
            let sel_pulls = sel_stats
                .map(|s| {
                    if s.discounted_pulls > 0.0 {
                        s.discounted_pulls
                    } else {
                        s.pulls as f64
                    }
                })
                .unwrap_or(0.0);
            let sel_mean = sel_stats
                .map(|s| s.empirical_mean)
                .unwrap_or(summary.measured_reward);
            let sel_bonus = if sel_pulls > 0.0 {
                bandit.exploration_c * (ln_t / sel_pulls).sqrt()
            } else {
                0.0
            };
            let sel_penalty = bandit
                .cognee_penalty_offset
                .get(&summary.selected_arm)
                .copied()
                .unwrap_or(0.0);
            let sel_ucb = (sel_mean + sel_bonus + sel_penalty).max(0.0);

            if !dry_run {
                let mission_key = format!(
                    "{}::{}::{} [DT_{:04}]",
                    summary.target_protocol,
                    summary.target_module,
                    summary.target_function,
                    summary.defect_triple_id
                );
                let witness_status = if !strictly_verified_ids.is_empty() {
                    "PASSED_STRICT_GATES".to_string()
                } else if !report
                    .anti_fp_filter_report
                    .rejected_false_positives
                    .is_empty()
                    || !strict_rejected_fps.is_empty()
                {
                    "WITNESS_REJECTED_FP".to_string()
                } else {
                    "CLEAN_EXECUTION".to_string()
                };
                let should_penalize_audit = strictly_verified_ids.is_empty()
                    && (matches!(
                        summary.arm_execution_status,
                        ExecutionStatus::Failed
                            | ExecutionStatus::Timeout
                            | ExecutionStatus::Unsupported
                    ) || (witness_status == "WITNESS_REJECTED_FP" && seen_fp_rules.is_empty()));
                if should_penalize_audit {
                    let _ = storage_router
                        .apply_cognee_feedback(
                            &mission_key,
                            summary.selected_arm.name(),
                            summary.selected_arm.name(),
                            &witness_status,
                            &format!(
                                "Audit mission={} blocked/failed/FP (arm={:?}, status={:?})",
                                mission_id, summary.selected_arm, summary.arm_execution_status
                            ),
                        )
                        .await;
                }
                let _ = storage_router
                    .record_daemon_iteration_memory_and_graph_with_digest(
                        &mission_key,
                        &format!("AUDIT-DT-{:04}", summary.defect_triple_id),
                        &summary.target_protocol,
                        &summary.target_module,
                        &summary.target_function,
                        summary.defect_triple_id,
                        summary.selected_arm.name(),
                        summary.selected_arm.name(),
                        summary.measured_reward,
                        summary.measured_reward,
                        &witness_status,
                        &summary.package_digest,
                    )
                    .await;

                let telem_row = Ucb1BiTelemetryRow {
                    run_id: format!("RUN-AUDIT-{}", Utc::now().timestamp_millis()),
                    source_revision: "v0.0.4-sovereign".to_string(),
                    mission_id: mission_id.clone(),
                    d1_protocol: summary.target_protocol.clone(),
                    d2_triplet: format!("DT_{:04}", summary.defect_triple_id),
                    arm_name: summary.selected_arm.name().to_string(),
                    discounted_pulls: sel_pulls,
                    empirical_mean: sel_mean,
                    exploration_bonus: sel_bonus,
                    cognee_penalty: sel_penalty,
                    ucb_score: sel_ucb,
                    measured_reward: summary.measured_reward,
                    coverage_delta_bps: (summary.measured_reward * 10000.0).clamp(0.0, 10000.0)
                        as u32,
                    witness_status,
                    duration_ms: summary.duration_ms,
                    timestamp_utc: Utc::now().to_rfc3339(),
                    // PKG-165 T1 (UCB1 BI writer closure): audit rows carry the
                    // same real-execution binding - the bandit's real pull
                    // sequence (total_steps) as generation, the executed
                    // package digest, and a real-execution flag that is false
                    // for dry-run or never-spawned audit arms.
                    generation: u32::try_from(bandit.total_steps).unwrap_or(0),
                    package_digest: summary.package_digest.clone(),
                    real_execution: !dry_run
                        && !matches!(summary.arm_execution_status, ExecutionStatus::Unsupported),
                    exit_code: None,
                };
                let telem_path = if storage_args.isolated || storage_args.telemetry_dir.is_some() {
                    let _ = tokio::fs::create_dir_all(&audit_telem_dir).await;
                    audit_telem_dir.join("ucb1_bi_telemetry.jsonl")
                } else {
                    std::path::PathBuf::from("data/memory/ucb1_bi_telemetry.jsonl")
                };
                let _ = tokio::task::spawn_blocking(move || {
                    // PKG-165 T1: checked writer - unbound rows are refused,
                    // failures reported, never silently dropped.
                    if telem_row.real_execution {
                        if let Err(error) = telem_row.append_bi_telemetry_jsonl_checked(&telem_path)
                        {
                            eprintln!("[UCB1Telemetry][WRITE_ERROR] {}", error);
                        }
                    } else {
                        println!(
                            "[UCB1Telemetry] no row for {}: no real framework execution (dry-run or unspawned arm)",
                            telem_path.display()
                        );
                    }
                })
                .await;
            } else {
                for vf in &report.anti_fp_filter_report.passed_verified_findings {
                    let vf_arm =
                        shadow_rust_controller::scheduler::Ucb1Bandit::map_cognee_arm_to_tool_arm(
                            &vf.evaluated_tool,
                        )
                        .unwrap_or(summary.selected_arm);
                    let vf_stats = bandit.arms.get(&vf_arm);
                    let vf_pulls = vf_stats
                        .map(|s| {
                            if s.discounted_pulls > 0.0 {
                                s.discounted_pulls
                            } else {
                                s.pulls as f64
                            }
                        })
                        .unwrap_or(sel_pulls);
                    let vf_mean = vf_stats.map(|s| s.empirical_mean).unwrap_or(sel_mean);
                    let vf_bonus = if vf_pulls > 0.0 {
                        bandit.exploration_c * (ln_t / vf_pulls).sqrt()
                    } else {
                        0.0
                    };
                    let vf_penalty = bandit
                        .cognee_penalty_offset
                        .get(&vf_arm)
                        .copied()
                        .unwrap_or(0.0);
                    let vf_ucb = (vf_mean + vf_bonus + vf_penalty).max(0.0);
                    let vf_cov_bps = vf
                        .telemetry
                        .as_ref()
                        .map(|t| ((t.paths_explored as f64).min(1000.0) * 10.0) as u32)
                        .unwrap_or_else(|| {
                            (summary.measured_reward * 10000.0).clamp(0.0, 10000.0) as u32
                        });
                    let vf_status = if strictly_verified_ids.contains(&vf.job_id) {
                        "PASSED_STRICT_GATES".to_string()
                    } else {
                        "UNPROVEN_E1".to_string()
                    };
                    let telem_row = Ucb1BiTelemetryRow {
                        run_id: format!("RUN-AUDIT-{}", Utc::now().timestamp_millis()),
                        source_revision: "v0.0.4-sovereign".to_string(),
                        mission_id: mission_id.clone(),
                        d1_protocol: vf.target_protocol.clone(),
                        d2_triplet: format!("DT_{:04}", summary.defect_triple_id),
                        arm_name: vf.evaluated_tool.clone(),
                        discounted_pulls: vf_pulls,
                        empirical_mean: vf_mean,
                        exploration_bonus: vf_bonus,
                        cognee_penalty: vf_penalty,
                        ucb_score: vf_ucb,
                        measured_reward: summary.measured_reward,
                        coverage_delta_bps: vf_cov_bps,
                        witness_status: vf_status,
                        duration_ms: summary.duration_ms,
                        timestamp_utc: Utc::now().to_rfc3339(),
                        // PKG-165 T1 (UCB1 BI writer closure): per-finding rows
                        // inherit the same real-execution binding (the audit
                        // executed exactly this package).
                        generation: u32::try_from(bandit.total_steps).unwrap_or(0),
                        package_digest: summary.package_digest.clone(),
                        real_execution: !dry_run
                            && !matches!(
                                summary.arm_execution_status,
                                ExecutionStatus::Unsupported
                            ),
                        exit_code: None,
                    };
                    let telem_path =
                        if storage_args.isolated || storage_args.telemetry_dir.is_some() {
                            let _ = tokio::fs::create_dir_all(&audit_telem_dir).await;
                            audit_telem_dir.join("ucb1_bi_telemetry.jsonl")
                        } else {
                            std::path::PathBuf::from("data/memory/ucb1_bi_telemetry.jsonl")
                        };
                    let _ = tokio::task::spawn_blocking(move || {
                        // PKG-165 T1: checked writer - unbound rows are
                        // refused, failures reported, never silently dropped.
                        if telem_row.real_execution {
                            if let Err(error) =
                                telem_row.append_bi_telemetry_jsonl_checked(&telem_path)
                            {
                                eprintln!("[UCB1Telemetry][WRITE_ERROR] {}", error);
                            }
                        } else {
                            println!(
                                "[UCB1Telemetry] no row for {}: no real framework execution (dry-run or unspawned arm)",
                                telem_path.display()
                            );
                        }
                    })
                    .await;
                }
            }

            println!("{}", serde_json::to_string_pretty(&report)?);
        }

        Commands::ClusterStatus => {
            let coordinator =
                shadow_rust_controller::cluster_coordinator::ClusterCoordinator::new();
            let summary = coordinator.get_cluster_status_summary();
            let live_mon = shadow_rust_controller::monitor::LiveMonitor::new(
                shadow_rust_controller::monitor::LiveTelemetryConfig::default(),
            );
            let topology_validation = live_mon.validate_master_topology();
            let reliability = live_mon.system_reliability_baseline();
            println!("[CLUSTER-COORDINATOR] Project SHADOW 5-Node Hardware Topology:");
            println!("{}", serde_json::to_string_pretty(&summary)?);
            println!(
                "[LIVE-MONITOR] topology_valid={} bound_local_crates={} baseline={}",
                topology_validation.is_ok(),
                shadow_rust_controller::bound_local_crates_count(),
                serde_json::to_string(&reliability)?
            );
        }

        Commands::RouteWorkload {
            framework,
            mission_id,
        } => {
            let coordinator =
                shadow_rust_controller::cluster_coordinator::ClusterCoordinator::new();
            match coordinator.route_workload(&framework, &mission_id) {
                Ok(decision) => {
                    println!("[CLUSTER-COORDINATOR] Workload Route Decision:");
                    println!("{}", serde_json::to_string_pretty(&decision)?);
                }
                Err(e) => {
                    eprintln!("[CLUSTER-COORDINATOR] Routing Error: {}", e);
                }
            }
        }

        Commands::ConsultSol {
            agent,
            task,
            profile,
        } => {
            println!(
                "[CONSULT-SOL] Requesting consultation with agent '{}' (profile '{}')...",
                agent, profile
            );
            let bridge = shadow_model_router::OpenClawSolBridge::default();
            let ports = shadow_model_router::OpenClawSolBridge::probe_gateway_ports();
            println!(
                "[CONSULT-SOL] Gateway Status: active={:?}, legacy={:?}, foundry={:?}",
                ports.port_18790_active_clean,
                ports.port_18789_legacy,
                ports.port_18766_foundry_bridge
            );
            let req = shadow_model_router::SolConsultationRequest {
                role: agent,
                prompt: task,
                profile,
                max_tokens_approx: Some(1500),
                thread_id: None,
            };
            match bridge.consult_via_openclaw_mcp(&req) {
                Ok(resp) => {
                    println!("{}", serde_json::to_string_pretty(&resp)?);
                }
                Err(e) => {
                    eprintln!("[CONSULT-SOL] Notice/Error: {}", e);
                }
            }
        }

        Commands::KuzuExport { query } => {
            println!("[KUZU-EXPORT] Exporting query in 4 formats: {}", query);
            let router = shadow_rust_controller::storage_router::StorageRouter::new(
                apply_storage_isolation(&storage_args, None),
            );
            match router.export_kuzu_4_formats(&query) {
                Ok(val) => println!("{}", serde_json::to_string_pretty(&val)?),
                Err(e) => eprintln!("[KUZU-EXPORT] Notice/Error: {}", e),
            }
        }

        Commands::EdgeSync => {
            println!("[EDGE-SYNC] Synchronizing edge memory across PC, Jetson, Kùzu, Sophia...");
            let coordinator =
                shadow_rust_controller::cluster_coordinator::ClusterCoordinator::new();
            match coordinator.sync_pc_and_jetson_edge() {
                Ok(res) => println!("{}", serde_json::to_string_pretty(&res)?),
                Err(e) => eprintln!("[EDGE-SYNC] Notice/Error: {}", e),
            }
        }
    }

    Ok(())
}

fn parse_bounties_json(
    content: &str,
) -> Result<Vec<shadow_rust_controller::result_schema::NormalizedResult>, String> {
    use shadow_rust_controller::result_schema::NormalizedResult;

    let value: serde_json::Value = serde_json::from_str(content).map_err(|error| {
        format!(
            "invalid JSON ({:?}) at line {}, column {}",
            error.classify(),
            error.line(),
            error.column()
        )
    })?;
    let candidates: Vec<NormalizedResult> = match value {
        serde_json::Value::Array(items) => serde_json::from_value(serde_json::Value::Array(items))
            .map_err(|error| {
                format!(
                    "invalid result array ({:?}); explicit confirmation fields are required",
                    error.classify()
                )
            })?,
        serde_json::Value::Object(mut object) if object.contains_key("bounties") => {
            let items = object.remove("bounties").expect("checked above");
            serde_json::from_value(items).map_err(|error| {
                format!(
                    "invalid bounties array ({:?}); explicit confirmation fields are required",
                    error.classify()
                )
            })?
        }
        single => vec![serde_json::from_value(single).map_err(|error| {
            format!(
                "invalid result ({:?}); explicit confirmation fields are required",
                error.classify()
            )
        })?],
    };
    if candidates.is_empty() {
        return Err("result array is empty".to_string());
    }
    Ok(candidates)
}

/// Verifies that a secondary witness corroboration genuinely shows a falsification/trace signal
/// (rejecting `cvlm` `VERIFIED_SPECS`-only passes) AND causally aligns on `(protocol, module, function)`.
pub fn verify_causal_witness_match(
    target_protocol: &str,
    target_mod: &str,
    target_fn: &str,
    sec_stdout: &str,
    sec_tool: &str,
) -> bool {
    let trimmed = sec_stdout.trim();
    if trimmed.is_empty() {
        return false;
    }
    let lower = trimmed.to_lowercase();
    let tool_lc = sec_tool.to_lowercase();

    let has_counterexample_signal = lower.contains("counterexample_trace: some(")
        || (lower.contains("counterexample")
            && !lower.contains("counterexample_trace: none")
            && !lower.contains("counterexample: none"));
    let has_violation_kw = lower.contains("violat")
        || has_counterexample_signal
        || lower.contains("falsified")
        || lower.contains("assert_fail")
        || lower.contains("inversion_success")
        || lower.contains("typedbugoracle")
        || lower.contains("panicked")
        || trimmed.contains('❌');

    let tp = target_protocol.trim().to_lowercase();
    let tm = target_mod.trim().to_lowercase();
    let tf = target_fn.trim().to_lowercase();
    let proto_hit = !tp.is_empty() && lower.contains(&tp);
    let mod_hit = !tm.is_empty() && lower.contains(&tm);
    let fn_hit = !tf.is_empty() && lower.contains(&tf);

    let aligned = if !tm.is_empty() && !tf.is_empty() {
        (mod_hit && fn_hit) || (proto_hit && (mod_hit || fn_hit))
    } else if !tm.is_empty() {
        mod_hit || proto_hit
    } else {
        proto_hit || fn_hit
    };

    if tool_lc.contains("cvlm") || tool_lc.contains("certora") {
        if lower.contains("verified_specs") && !has_violation_kw {
            return false;
        }
        return has_violation_kw && aligned;
    }

    if tool_lc.contains("z3") || tool_lc.contains("cvc5") || tool_lc.contains("smt") {
        if lower.contains("verification_passed: true")
            || lower.contains("\"verification_passed\":true")
            || lower.contains("\"verification_passed\": true")
            || lower.contains("[ungrounded_free_var_template]")
            || lower.contains("model_template_ungrounded")
            || lower.contains("[model_spec_template]")
        {
            return false;
        }
        let smt_refuted = lower.contains("verification_passed: false")
            || lower.contains("\"verification_passed\":false")
            || lower.contains("\"verification_passed\": false")
            || lower.contains("(model")
            || has_violation_kw
            || lower.lines().any(|l| {
                let lt = l.trim();
                lt == "sat" || lt.starts_with("sat ") || lt.contains("\"sat\"")
            });
        if !smt_refuted {
            return false;
        }
        let normalize_hex_digest = |raw: &str| -> Option<String> {
            let t = raw.trim();
            let body = t
                .strip_prefix("0x")
                .or_else(|| t.strip_prefix("0X"))
                .unwrap_or(t);
            if body.len() >= 32 && body.chars().all(|c| c.is_ascii_hexdigit()) {
                Some(body.to_ascii_lowercase())
            } else {
                None
            }
        };
        let extract_kv_token = |text: &str, keys: &[&str]| -> Option<String> {
            let lc = text.to_ascii_lowercase();
            for key in keys {
                if let Some(idx) = lc.find(key) {
                    let rest = text[idx + key.len()..]
                        .trim_start_matches(|c: char| c.is_whitespace() || c == '"' || c == '\'');
                    let tok: String = rest
                        .chars()
                        .take_while(|c| {
                            !c.is_whitespace()
                                && *c != ','
                                && *c != ';'
                                && *c != ')'
                                && *c != '}'
                                && *c != '"'
                                && *c != '\''
                        })
                        .collect();
                    if !tok.is_empty() {
                        return Some(tok);
                    }
                }
            }
            None
        };

        // Require explicit bytecode grounding + valid >=32-hex formula_sha256 + target/source binding.
        if let Ok(val) = serde_json::from_str::<serde_json::Value>(trimmed) {
            let passed = val
                .get("verification_passed")
                .and_then(|v| v.as_bool())
                .unwrap_or(true);
            let grounded = val
                .get("bytecode_grounded")
                .and_then(|v| v.as_bool())
                .unwrap_or(false);
            let prov_grounded = val
                .get("provenance")
                .and_then(|v| v.as_str())
                .is_some_and(|p| p.contains("BYTECODE_GROUNDED_SMT2"));
            if let Some(nv) = val.get("non_vacuous_state").and_then(|v| v.as_str()) {
                if !nv.eq_ignore_ascii_case("CONFIRMED_NON_VACUOUS") {
                    return false;
                }
            }
            let formula_norm = val
                .get("formula_sha256")
                .and_then(|v| v.as_str())
                .and_then(&normalize_hex_digest);
            let Some(formula_hex) = formula_norm else {
                return false;
            };
            if let Some(exp_val) = val.get("expected_formula_sha256").filter(|v| !v.is_null()) {
                let Some(exp_hex) = exp_val.as_str().and_then(&normalize_hex_digest) else {
                    return false;
                };
                if formula_hex != exp_hex {
                    return false;
                }
            }
            let source_norm = val
                .get("source_sha256")
                .and_then(|v| v.as_str())
                .and_then(&normalize_hex_digest);
            if let Some(exp_src_val) = val.get("expected_source_sha256").filter(|v| !v.is_null()) {
                let (Some(src_hex), Some(exp_hex)) = (
                    source_norm.as_deref(),
                    exp_src_val.as_str().and_then(&normalize_hex_digest),
                ) else {
                    return false;
                };
                if src_hex != exp_hex {
                    return false;
                }
            }
            if let Some(exp_pkg_val) = val.get("expected_package_digest").filter(|v| !v.is_null()) {
                let (Some(pkg_hex), Some(exp_hex)) = (
                    val.get("package_digest")
                        .and_then(|v| v.as_str())
                        .and_then(&normalize_hex_digest),
                    exp_pkg_val.as_str().and_then(&normalize_hex_digest),
                ) else {
                    return false;
                };
                if pkg_hex != exp_hex {
                    return false;
                }
            }
            let source_ok = source_norm.is_some();
            let target_bound = aligned
                && (source_ok
                    || (val
                        .get("target_module")
                        .and_then(|v| v.as_str())
                        .is_some_and(|m| m.eq_ignore_ascii_case(target_mod))
                        && val
                            .get("target_function")
                            .and_then(|v| v.as_str())
                            .is_some_and(|f| f.eq_ignore_ascii_case(target_fn))));
            return !passed && grounded && prov_grounded && target_bound;
        }
        let has_grounded_tag = lower.contains("bytecode_grounded_smt2");
        let formula_hex = extract_kv_token(trimmed, &["formula_sha256=", "formula_sha256:"])
            .and_then(|t| normalize_hex_digest(&t));
        let Some(formula_hex) = formula_hex else {
            return false;
        };
        if let Some(exp_tok) = extract_kv_token(
            trimmed,
            &["expected_formula_sha256=", "expected_formula_sha256:"],
        ) {
            let Some(exp_hex) = normalize_hex_digest(&exp_tok) else {
                return false;
            };
            if formula_hex != exp_hex {
                return false;
            }
        }
        let source_token = extract_kv_token(trimmed, &["source_sha256=", "source_sha256:"]);
        let source_hex_valid = match &source_token {
            Some(tok) => {
                let Some(norm) = normalize_hex_digest(tok) else {
                    return false;
                };
                if let Some(exp_tok) = extract_kv_token(
                    trimmed,
                    &["expected_source_sha256=", "expected_source_sha256:"],
                ) {
                    let Some(exp_hex) = normalize_hex_digest(&exp_tok) else {
                        return false;
                    };
                    if norm != exp_hex {
                        return false;
                    }
                }
                true
            }
            None => false,
        };
        let has_source_or_target = source_hex_valid
            || (!tm.is_empty() && !tf.is_empty() && lower.contains(&format!("{}::{}", tm, tf)));
        return has_grounded_tag && has_source_or_target && aligned;
    }

    let has_trace_signal = has_violation_kw
        || lower.contains("inverted")
        || extract_mist_deltas(trimmed).iter().any(|&d| d != 0)
        || (lower.contains("eligiblemainnet")
            && (lower.contains("cap-") || lower.contains("oracle-") || has_violation_kw));

    has_trace_signal && aligned
}

fn extract_mist_deltas(text: &str) -> Vec<i64> {
    const KEYS: &[&str] = &[
        "delta_v=",
        "delta_mist=",
        "profit_mist=",
        "extracted_mist=",
        "net_extraction_mist=",
        "balance_delta=",
        "\"delta_mist\":",
        "\"net_extraction_mist\":",
    ];
    let lower = text.to_lowercase();
    let mut deltas = Vec::new();
    for key in KEYS {
        let mut search_from = 0usize;
        while let Some(rel_idx) = lower[search_from..].find(key) {
            let val_start = search_from + rel_idx + key.len();
            let rest =
                lower[val_start..].trim_start_matches(|c: char| c == ' ' || c == '"' || c == ':');
            let num_len = rest
                .char_indices()
                .take_while(|&(i, c)| c.is_ascii_digit() || (i == 0 && c == '-'))
                .last()
                .map(|(i, c)| i + c.len_utf8())
                .unwrap_or(0);
            if num_len > 0 {
                if let Ok(val) = rest[..num_len].parse::<i64>() {
                    deltas.push(val);
                }
            }
            search_from = val_start;
        }
    }
    deltas
}

/// Computes dynamic net extraction USD via `TemporalAccumulationStoreCluster` (`W1..W5`, `M1..M10`,
/// `SignedU256` / `Q64.64`) + `ParallaxReplayReport` (zero hardcoded `$250.0` fallback).
/// Returns `(delta_accum_usd, reproduced_on_fork)`.
pub fn compute_dynamic_extraction_usd(
    trace_output: &str,
    sec_output: &str,
    parallax_report: Option<&shadow_rust_controller::parallax_fork::ParallaxReplayReport>,
    sui_price_usd: f64,
) -> (f64, bool) {
    use shadow_rust_controller::accumulation_engine::{
        FiveWindowAccumulator, SignedU256, TemporalAccumulationStoreCluster, TemporalZoomLevel,
    };

    let (
        parallax_usd,
        fork_reproduced,
        checkpoints_replayed,
        proto_hops,
        max_staleness_ms,
        share_delta,
        dust_mist,
        div_pct,
    ) = match parallax_report {
        Some(rep) => {
            let max_stale = rep
                .observations
                .iter()
                .flat_map(|o| o.oracle_states.iter().map(|os| os.staleness_ms as f64))
                .reduce(f64::max)
                .unwrap_or(rep.simulated_oracle_lag_ms as f64);
            let total_share: f64 = rep.observations.iter().map(|o| o.share_ratio_delta).sum();
            let total_dust_usd: f64 = rep
                .observations
                .iter()
                .map(|o| o.anomalous_dust_extracted)
                .sum();
            let total_div: f64 = rep
                .observations
                .iter()
                .map(|o| o.price_divergence_pct)
                .sum();
            let dust_in_mist = if sui_price_usd.is_finite() && sui_price_usd > 0.0 {
                ((total_dust_usd / sui_price_usd) * 1_000_000_000.0).round() as i64
            } else {
                0
            };
            (
                if rep.total_anomalous_extraction_usd.is_finite()
                    && rep.total_anomalous_extraction_usd > 0.0
                {
                    rep.total_anomalous_extraction_usd
                } else {
                    0.0
                },
                rep.reproduced_on_fork,
                rep.checkpoints_replayed,
                rep.protocols_evaluated.len() as u32,
                max_stale,
                total_share,
                dust_in_mist,
                total_div,
            )
        }
        None => (0.0, false, 0, 0, 0.0, 0.0, 0, 0.0),
    };

    let trace_deltas: Vec<i64> = extract_mist_deltas(trace_output)
        .into_iter()
        .chain(extract_mist_deltas(sec_output))
        .collect();
    let combined_lower = format!("{}\n{}", trace_output, sec_output).to_ascii_lowercase();
    let version_mix_count = if combined_lower.contains("v1") && combined_lower.contains("v2") {
        2
    } else {
        1
    };
    let reserve_delta_mist =
        if sui_price_usd.is_finite() && sui_price_usd > 0.0 && parallax_usd > 0.0 {
            ((parallax_usd / sui_price_usd) * 1_000_000_000.0).round() as i64
        } else {
            0
        };

    let mut cluster = TemporalAccumulationStoreCluster::new();
    let mut five_win = FiveWindowAccumulator::default();
    cluster.evaluate_five_windows_and_10d(
        &mut five_win,
        &trace_deltas,
        checkpoints_replayed,
        reserve_delta_mist,
        share_delta,
        div_pct / 100.0,
        max_staleness_ms,
        dust_mist,
        version_mix_count,
        proto_hops,
        fork_reproduced,
    );

    let intra_ptb_net_mist = cluster
        .intra_ptb_store
        .net_accumulated_extraction_exact_mist();
    let w1_u256 = five_win.net_u256_for_window(TemporalZoomLevel::IntraPtb);
    let w2_u256 = five_win.net_u256_for_window(TemporalZoomLevel::ShortTermCheckpoints);
    let w3_u256 = five_win.net_u256_for_window(TemporalZoomLevel::DriftWindow10To1000Checkpoints);
    let w4_u256 = five_win.net_u256_for_window(TemporalZoomLevel::MediumTermEpochs);
    let w5_u256 = five_win.net_u256_for_window(TemporalZoomLevel::CrossVersionUpgrade);

    // Exact Q64.64 conversion of measured net intra-PTB extraction in SUI (never artificially
    // multiplied by W2 checkpoint count); all 5 temporal windows W1..W5 are evaluated and logged.
    let net_sui_q64 = if intra_ptb_net_mist > 0 {
        let sui_val = (intra_ptb_net_mist as f64) / 1_000_000_000.0;
        let q64 = SignedU256::from_f64_q64_64(sui_val);
        let (int_u256, rem_q64) = q64.q64_64_integer_and_rem();
        (int_u256.to_i128_saturating() as f64) + (rem_q64 as f64) / ((u64::MAX as f64) + 1.0)
    } else {
        0.0
    };
    let trace_usd = if net_sui_q64 > 0.0 && sui_price_usd.is_finite() && sui_price_usd > 0.0 {
        net_sui_q64 * sui_price_usd
    } else {
        0.0
    };

    if !w1_u256.is_zero()
        || !w2_u256.is_zero()
        || !w3_u256.is_zero()
        || !w4_u256.is_zero()
        || !w5_u256.is_zero()
        || cluster.metrics_10d.unique_state_transitions > 0
    {
        println!(
            "[Accumulation10D] stores={} W1={} W2={} W3={} W4={} W5={} M1={} M2={} M3_q64={:.6} M4_q64={:.6} M5={:.1} M6={} M7={} M8={} M9={} M10={:.2}",
            cluster.active_store_count(),
            w1_u256.to_i128_saturating(),
            w2_u256.to_i128_saturating(),
            w3_u256.to_i128_saturating(),
            w4_u256.to_i128_saturating(),
            w5_u256.to_i128_saturating(),
            cluster.metrics_10d.cumulative_value_delta,
            cluster.metrics_10d.cumulative_reserve_delta,
            cluster.metrics_10d.cumulative_share_drift,
            cluster.metrics_10d.cumulative_debt_drift,
            cluster.metrics_10d.oracle_age_and_deviation,
            cluster.metrics_10d.rounding_remainder_sum,
            cluster.metrics_10d.unique_state_transitions,
            cluster.metrics_10d.version_mix,
            cluster.metrics_10d.cross_protocol_path_count,
            cluster.metrics_10d.reproducibility_score,
        );
    }

    (parallax_usd.max(trace_usd), fork_reproduced)
}

/// Classifies `sui-prover` / Boogie execution output into `(process_exit_code, formal_verdict, production_witness_present, counterexample_note, spec_provenance)` (`F3`).
/// Never overwrites a failing `raw_exit_code` with `0`, distinguishes compiler/build errors (`ToolError`) from
/// genuine Boogie counterexamples (`CounterexampleFound`), and prevents standalone model/calibration specs
/// (`MODEL_SPEC_BOUND_TO_TARGET_DIGEST` / `CALIBRATION_HARNESS`) from claiming production target `witness_present = true`.
pub fn classify_sui_prover_execution(
    raw_exit_code: i32,
    stdout: &str,
    stderr: &str,
) -> (i32, FormalVerdict, bool, Option<String>, String) {
    let combined = format!("{}\n{}", stdout, stderr);
    let lower = combined.to_lowercase();

    let spec_provenance = if combined.contains("[SPEC_PROVENANCE=CALIBRATION_HARNESS]")
        || combined.contains("[CALIBRATION_HARNESS]")
        || lower.contains("mock_specs")
        || lower.contains("defensive_audit")
        || lower.contains("isolated_markets")
    {
        "CALIBRATION_HARNESS".to_string()
    } else if combined.contains("[SPEC_PROVENANCE=MODEL_SPEC_BOUND_TO_TARGET_DIGEST]")
        || combined.contains("[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]")
        || lower.contains("shadow_companion_specs")
    {
        "MODEL_SPEC_BOUND_TO_TARGET_DIGEST".to_string()
    } else {
        "TARGET_BOUND_COMPANION_SPEC".to_string()
    };

    if raw_exit_code == 127 || raw_exit_code == 124 {
        return (
            raw_exit_code,
            FormalVerdict::ToolError,
            false,
            None,
            spec_provenance,
        );
    }

    let is_build_or_cli_error = lower.contains("failed to build move modules")
        || lower.contains("unbound module")
        || lower.contains("unbound type")
        || lower.contains("failed to resolve dependencies")
        || lower.contains("failed to persist temporary file")
        || lower.contains("invalid cross-device link")
        || lower.contains("permission denied")
        || lower.contains("toolunavailable")
        || lower.contains("unexpected argument");

    let has_boogie_counterexample = !is_build_or_cli_error
        && (lower.contains("error: prover::ensures does not hold")
            || lower.contains("error: prover::ensures_does_not_hold")
            || lower.contains("postcondition might not hold")
            || lower.contains("assertion might not hold")
            || lower.contains("exiting with verification errors")
            || combined.contains('❌')
            || (lower.contains("counterexample") && !lower.contains("0 counterexamples")));

    if has_boogie_counterexample {
        let is_prod_bound = spec_provenance == "TARGET_BOUND_COMPANION_SPEC";
        let note = format!(
            "[{}] Sui Prover Boogie counterexample (process_exit_code={})",
            spec_provenance, raw_exit_code
        );
        return (
            raw_exit_code,
            FormalVerdict::CounterexampleFound,
            is_prod_bound,
            Some(note),
            spec_provenance,
        );
    }

    let (prover_telemetry, verification_passed, _, _) =
        shadow_adapter_sui_prover::SuiProverAdapter::parse_prover_output(
            raw_exit_code,
            stdout,
            stderr,
        );
    if verification_passed && prover_telemetry.is_non_vacuous_proof() {
        return (
            raw_exit_code,
            FormalVerdict::Verified,
            false,
            None,
            spec_provenance,
        );
    }

    (
        raw_exit_code,
        FormalVerdict::ToolError,
        false,
        None,
        spec_provenance,
    )
}

/// Checks Knowdit output for genuine findings (`defect_patterns` non-empty array/object,
/// non-zero `SUFFIX_CHAIN_LEN`, or explicit `VIOLATION`/`FINDING`/`SUFFIX_CHAIN` keywords)
/// without false positives on empty `"defect_patterns": []` or `SUFFIX_CHAIN_LEN=0`.
pub fn knowdit_output_has_finding(tool_text: &str) -> bool {
    let trimmed = tool_text.trim();
    if trimmed.is_empty() {
        return false;
    }

    let json_candidate = if trimmed.starts_with('{') {
        Some(trimmed)
    } else if let (Some(start), Some(end)) = (trimmed.find('{'), trimmed.rfind('}')) {
        (start < end).then(|| &trimmed[start..=end])
    } else {
        None
    };

    if let Some(raw_json) = json_candidate {
        if let Ok(val) = serde_json::from_str::<serde_json::Value>(raw_json) {
            let has_defect_patterns = val
                .get("defect_patterns")
                .map(|v| {
                    v.as_array().is_some_and(|a| !a.is_empty())
                        || v.as_object().is_some_and(|o| !o.is_empty())
                })
                .unwrap_or(false);
            let has_suffix_chain_json = val
                .get("SUFFIX_CHAIN_LEN")
                .or_else(|| val.get("suffix_chain_len"))
                .and_then(|v| v.as_u64())
                .is_some_and(|len| len > 0);
            if has_defect_patterns || has_suffix_chain_json {
                return true;
            }
        }
    }

    for token in trimmed.split_whitespace() {
        if let Some(rest) = token.strip_prefix("SUFFIX_CHAIN_LEN=") {
            if rest
                .trim_matches(|c: char| !c.is_ascii_digit())
                .parse::<u64>()
                .is_ok_and(|n| n > 0)
            {
                return true;
            }
        }
    }

    trimmed.contains("VIOLATION")
        || trimmed.contains("FINDING")
        || trimmed.lines().any(|l| {
            l.contains("SUFFIX_CHAIN")
                && !l.contains("SUFFIX_CHAIN_LEN=0")
                && !l.contains("\"SUFFIX_CHAIN_LEN\": 0")
                && !l.contains("\"SUFFIX_CHAIN_LEN\":0")
                && !l.contains("\"suffix_chain_len\": 0")
                && !l.contains("\"suffix_chain_len\":0")
        })
}

/// Extracts genuine execution metrics from tool artifacts (`<worker_out>/eval.json`, `<snapshot_dir>/eval.json`,
/// or structured trace/module markers) without fixed coverage proxies (`0.85`/`0.30`) or `lines().count()` (`F3`).
pub fn extract_measured_execution_metrics(
    arm: ToolArm,
    ctx: &shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext,
    raw_output: &str,
) -> MeasuredArtifactMetrics {
    let mut metrics = MeasuredArtifactMetrics::default();

    match arm {
        ToolArm::MovyFuzzer | ToolArm::MovyConcolic => {
            let isolated_env = std::env::var("SHADOW_ISOLATED")
                .map(|v| matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes"))
                .unwrap_or(false);
            let mut candidate_files = Vec::new();
            let eff_worker_dir =
                VmExecutionBridge::effective_worker_shm_base().join(&ctx.target_name);
            if eff_worker_dir.is_dir() {
                candidate_files.push(eff_worker_dir.join("eval.json"));
                candidate_files.push(eff_worker_dir.join("eval.jsonl"));
            }
            if let Some(ref snap) = ctx.snapshot_dir {
                candidate_files.push(snap.join("eval.json"));
                candidate_files.push(snap.join("eval.jsonl"));
            }
            if !isolated_env {
                let live_runs_dir = shadow_rust_controller::storage_router::resolve_movy_runs_dir()
                    .join(&ctx.target_name)
                    .join("output_latest");
                if live_runs_dir.is_dir() {
                    candidate_files.push(live_runs_dir.join("eval.json"));
                    candidate_files.push(live_runs_dir.join("eval.jsonl"));
                }
            }
            let mut best_parsed: Option<shadow_rust_controller::bandit_policy::ParsedEvalMetrics> =
                None;
            for f in candidate_files {
                if !f.is_file() {
                    continue;
                }
                if let Some(parsed) =
                    shadow_rust_controller::bandit_policy::parse_movy_eval_metrics_file(&f)
                {
                    let is_better = match &best_parsed {
                        None => true,
                        Some(cur) => {
                            (
                                parsed.timestamp,
                                parsed.code_fb_valid,
                                parsed.validated_unique_edges,
                                parsed.executions_total,
                            ) > (
                                cur.timestamp,
                                cur.code_fb_valid,
                                cur.validated_unique_edges,
                                cur.executions_total,
                            )
                        }
                    };
                    if is_better {
                        best_parsed = Some(parsed);
                    }
                }
            }
            if let Some(parsed) = best_parsed {
                metrics.paths_explored = parsed.executions_total;
                metrics.coverage_hits = parsed.coverage_hits;
                metrics.code_fb_edges_hit = parsed.code_fb_edges_hit.unwrap_or(0);
                metrics.code_fb_edges_total = parsed.code_fb_edges_total.unwrap_or(0);
                metrics.code_fb_valid = parsed.code_fb_valid;
                metrics.validated_unique_edges = parsed.validated_unique_edges;
                metrics.instructions_executed = parsed.instructions_sum;
                metrics.abort_seeds = parsed.abort_seeds;
                metrics.coverage_estimate = parsed.coverage_ratio;
            }
            if arm == ToolArm::MovyConcolic && metrics.paths_explored == 0 {
                let trace_nodes = raw_output
                    .lines()
                    .filter(|l| l.contains("├─") || l.contains("└─"))
                    .count() as u64;
                metrics.paths_explored = trace_nodes;
            }
        }
        ToolArm::SuiMoveProver => {
            let (telemetry, _, _, _) =
                shadow_adapter_sui_prover::SuiProverAdapter::parse_prover_output(0, raw_output, "");
            metrics.paths_explored = u64::from(telemetry.annotated_specs_count);
            metrics.coverage_estimate = 0.0;
        }
        ToolArm::Z3Cvc5Smt => {
            let solved = raw_output.contains("verification_passed:")
                || raw_output.contains("sat")
                || raw_output.contains("unsat");
            metrics.paths_explored = u64::from(solved);
            metrics.coverage_estimate = 0.0;
        }
        ToolArm::RevelaDecompile => {
            let decomp_mods = raw_output
                .lines()
                .filter(|l| l.starts_with("[REVELA_MODULE ") && l.contains("exit=0"))
                .count() as u64;
            metrics.paths_explored = decomp_mods;
            metrics.coverage_estimate = 0.0;
        }
        _ => {
            metrics.paths_explored = 0;
            metrics.coverage_estimate = 0.0;
        }
    }

    metrics
}

use shadow_rust_controller::mission_filter::AdaptiveMissionSelection;

#[allow(dead_code)]
#[allow(clippy::too_many_arguments)]
fn select_next_adaptive_mission_idx(
    dynamic_missions: &[shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D],
    ordered_pools: &[(&str, &[usize])],
    iter_count: u64,
    last_mission_idx: Option<usize>,
    dry_run: bool,
    persisted_fb: &shadow_rust_controller::storage_router::PersistedFeedbackState,
    node_visit_counts: &std::collections::HashMap<usize, u64>,
    cypher_priority_candidates: &[String],
) -> AdaptiveMissionSelection {
    shadow_rust_controller::mission_filter::select_next_adaptive_mission_idx(
        dynamic_missions,
        ordered_pools,
        iter_count,
        last_mission_idx,
        dry_run,
        persisted_fb,
        node_visit_counts,
        cypher_priority_candidates,
        DAEMON_TOOL_POLICY_VERSION,
    )
}

#[allow(dead_code)]
#[allow(clippy::too_many_arguments)]
fn select_next_adaptive_mission_idx_with_neo4j(
    dynamic_missions: &[shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D],
    ordered_pools: &[(&str, &[usize])],
    iter_count: u64,
    last_mission_idx: Option<usize>,
    dry_run: bool,
    persisted_fb: &shadow_rust_controller::storage_router::PersistedFeedbackState,
    node_visit_counts: &std::collections::HashMap<usize, u64>,
    cypher_priority_candidates: &[String],
    neo4j_visit_and_ucb1_map: Option<&std::collections::HashMap<String, (u64, f64)>>,
) -> AdaptiveMissionSelection {
    shadow_rust_controller::mission_filter::select_next_adaptive_mission_idx_with_neo4j(
        dynamic_missions,
        ordered_pools,
        iter_count,
        last_mission_idx,
        dry_run,
        persisted_fb,
        node_visit_counts,
        cypher_priority_candidates,
        DAEMON_TOOL_POLICY_VERSION,
        neo4j_visit_and_ucb1_map,
    )
}

/// Real `shadow-scheduler` (`DiscountedUcbArmState`) readback & tie-breaker (`PKG-21A`).
/// Reads `discounted_arm_states` back into Level-2 arm selection (eliminating write-only state):
/// when not in forced exploration and another eligible, available arm is within a tight UCB tie
/// band (`<= 0.12`) of `selected_arm` while showing a strictly stronger recent discounted score
/// (`cand_disc > sel_disc + 0.05`), promotes that fresher arm as the next decision.
/// A bounded contextual near-tie preference. Never mutates reward, pulls or total_steps;
/// cancel the losing *pending selection* before selecting the preferred arm.
pub fn select_arm_with_catalog_prior(
    bandit: &mut shadow_rust_controller::scheduler::Ucb1Bandit,
    predicate: &str,
    shared: bool,
    oracle: bool,
    pool_drain: bool,
    eligible: &std::collections::HashSet<ToolArm>,
    catalog: Option<(ToolArm, f64)>,
) -> (ToolArm, bool, f64) {
    match select_arm_with_catalog_prior_typed(
        bandit, predicate, shared, oracle, pool_drain, eligible, catalog,
    ) {
        ArmSelectionOutcome::Selected {
            arm,
            is_exploration,
            score,
        } => (arm, is_exploration, score),
        ArmSelectionOutcome::SkippedClosedEligibility {
            eligible_arms,
            base_available_arms,
        } => panic!(
            "legacy tuple selection cannot represent closed eligibility; use the typed API \
             (eligible={}, base_available={}; base_available reopen is forbidden)",
            eligible_arms, base_available_arms
        ),
    }
}

/// PKG-162 R4 (2026-12-29): typed production variant of the legacy tuple wrapper.
/// The production controller dispatch uses this one so that a closed eligibility mask
/// stays CLOSED (typed `SkippedClosedEligibility`). The tuple wrapper delegates here too
/// and panics only because its historical return type cannot represent Skip; it never
/// reopens `base_available`.
pub fn select_arm_with_catalog_prior_typed(
    bandit: &mut shadow_rust_controller::scheduler::Ucb1Bandit,
    predicate: &str,
    shared: bool,
    oracle: bool,
    pool_drain: bool,
    eligible: &std::collections::HashSet<ToolArm>,
    catalog: Option<(ToolArm, f64)>,
) -> ArmSelectionOutcome {
    let catalog = catalog.map(|(arm, prior)| {
        (
            arm,
            shadow_rust_controller::bandit_policy::decayed_catalog_prior(bandit, arm, prior),
        )
    });
    bandit.select_arm_contextual_scored_with_mask_typed(
        predicate, shared, oracle, pool_drain, eligible, catalog,
    )
}

fn compute_csr_hyperedge_priority_boosts(
    csr_scores: &[(String, f64)],
    hyperedges: &[shadow_graph_model::TemporalHyperedge],
) -> (std::collections::HashMap<String, f64>, Vec<String>) {
    let mut boosts: std::collections::HashMap<String, f64> = std::collections::HashMap::new();
    for (node_id, score) in csr_scores.iter().take(16) {
        let key = node_id.trim();
        if key.is_empty() || !score.is_finite() || *score <= 0.0 {
            continue;
        }
        let delta = (*score * 0.20).clamp(0.0, 0.20);
        let entry = boosts.entry(key.to_string()).or_insert(0.0);
        *entry = (*entry + delta).clamp(0.0, 0.25);
        if let Some(prefix) = key
            .split("::")
            .next()
            .map(str::trim)
            .filter(|p| !p.is_empty())
        {
            let p_entry = boosts.entry(prefix.to_string()).or_insert(0.0);
            *p_entry = (*p_entry + delta * 0.5).clamp(0.0, 0.25);
        }
    }
    for he in hyperedges {
        if !he.weight.is_finite() || he.weight <= 0.0 {
            continue;
        }
        let hw = (he.weight * 0.10).clamp(0.0, 0.15);
        for node_id in &he.incident_nodes {
            let key = node_id.trim();
            if key.is_empty() {
                continue;
            }
            let entry = boosts.entry(key.to_string()).or_insert(0.0);
            *entry = (*entry + hw).clamp(0.0, 0.25);
        }
    }
    let mut ranked: Vec<(String, f64)> = boosts
        .iter()
        .filter(|(_, v)| v.is_finite() && **v > 0.0)
        .map(|(k, v)| (k.clone(), *v))
        .collect();
    ranked.sort_by(|a, b| {
        b.1.partial_cmp(&a.1)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| a.0.cmp(&b.0))
    });
    let top_tokens = ranked.into_iter().take(8).map(|(k, _)| k).collect();
    (boosts, top_tokens)
}

/// Loads Leontief/Atlas priors from `effective_ipc_dir` first, falling back read-only to
/// `base_data_dir/memory` when SHM is empty/restarted and `SHADOW_DATA_ROOT` was not set.
/// Returns the loaded priors together with the generation identity of the exact
/// buffer they were loaded from (`PKG-148` CR3 generation binding).
fn load_leontief_priors_with_data_fallback(
    effective_ipc_dir: &std::path::Path,
    base_data_dir: &std::path::Path,
    active_cp: Option<u64>,
    expected_generation_id: Option<&str>,
) -> (
    Vec<shadow_rust_controller::bandit_policy::LeontiefAtlasPrior>,
    Option<shadow_rust_controller::scheduler_mmode::QueueGeneration>,
) {
    let (priors, generation) =
        shadow_rust_controller::mission_filter::load_leontief_atlas_priors_with_generation_identity(
            effective_ipc_dir,
            active_cp,
            None,
            expected_generation_id,
        );
    if !priors.is_empty() {
        return (priors, generation);
    }
    let memory_dir = base_data_dir.join("memory");
    if memory_dir != effective_ipc_dir {
        let (fallback, fallback_generation) =
            shadow_rust_controller::mission_filter::load_leontief_atlas_priors_with_generation_identity(
                &memory_dir,
                active_cp,
                None,
                expected_generation_id,
            );
        if !fallback.is_empty() {
            return (fallback, fallback_generation);
        }
    }
    (priors, generation)
}

fn lookup_csr_hyperedge_mission_boost(
    boosts: &std::collections::HashMap<String, f64>,
    seed: &shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
) -> f64 {
    if boosts.is_empty() {
        return 0.0;
    }
    let full_key = format!(
        "{}::{}::{}",
        seed.target_protocol, seed.target_module, seed.target_function
    );
    let mod_fn_key = format!("{}::{}", seed.target_module, seed.target_function);
    let norm_protocol =
        shadow_rust_controller::mission_filter::normalize_leontief_doc_key(&seed.target_protocol);
    let candidates = [
        full_key.as_str(),
        mod_fn_key.as_str(),
        seed.target_protocol.as_str(),
        norm_protocol.as_str(),
        seed.target_module.as_str(),
        seed.target_function.as_str(),
    ];
    let mut best = 0.0f64;
    for (k, &v) in boosts {
        if !v.is_finite() || v <= 0.0 {
            continue;
        }
        let k_low = k.to_ascii_lowercase();
        let k_norm = shadow_rust_controller::mission_filter::normalize_leontief_doc_key(k);
        if candidates.iter().any(|c| {
            if c.is_empty() {
                return false;
            }
            let c_low = c.to_ascii_lowercase();
            let c_norm = shadow_rust_controller::mission_filter::normalize_leontief_doc_key(c);
            k.eq_ignore_ascii_case(c)
                || k_low.contains(&c_low)
                || (!c_norm.is_empty() && (k_norm == c_norm || k_norm.contains(&c_norm)))
        }) {
            best = best.max(v);
        }
    }
    best.clamp(0.0, 0.20)
}

fn apply_discounted_arm_tie_breaker(
    selected_arm: ToolArm,
    selected_score: f64,
    is_exploration: bool,
    eligible_arms: &std::collections::HashSet<ToolArm>,
    discounted_arm_states: &std::collections::HashMap<
        ToolArm,
        shadow_scheduler::DiscountedUcbArmState,
    >,
    bandit: &shadow_rust_controller::scheduler::Ucb1Bandit,
) -> (ToolArm, f64, bool) {
    if discounted_arm_states.is_empty() {
        return (selected_arm, f64::NAN, false);
    }
    let total_disc_pulls: f64 = discounted_arm_states
        .values()
        .map(|s| s.discounted_pulls)
        .sum::<f64>()
        .max(1.0);
    let sel_disc = discounted_arm_states
        .get(&selected_arm)
        .map(|s| s.score(total_disc_pulls, bandit.exploration_c))
        .unwrap_or(f64::NAN);

    if is_exploration || !sel_disc.is_finite() {
        return (selected_arm, sel_disc, false);
    }

    let sel_base_ucb = bandit
        .arms
        .get(&selected_arm)
        .map(|st| {
            let pen = bandit
                .cognee_penalty_offset
                .get(&selected_arm)
                .copied()
                .unwrap_or(0.0);
            if st.pulls == 0 {
                selected_score
            } else {
                st.empirical_mean
                    + bandit.exploration_c
                        * ((bandit.total_steps.max(1) as f64).ln() / st.pulls as f64).sqrt()
                    + pen
            }
        })
        .unwrap_or(selected_score);

    let mut best_arm = selected_arm;
    let mut best_disc = sel_disc;
    for (&cand_arm, cand_state) in discounted_arm_states {
        if cand_arm == selected_arm
            || !eligible_arms.contains(&cand_arm)
            || bandit.unavailable_arms.contains(&cand_arm)
            || cand_state.raw_pulls == 0
        {
            continue;
        }
        let cand_disc = cand_state.score(total_disc_pulls, bandit.exploration_c);
        if !cand_disc.is_finite() || cand_disc <= best_disc + 0.05 {
            continue;
        }
        let cand_base_ucb = bandit
            .arms
            .get(&cand_arm)
            .map(|st| {
                let pen = bandit
                    .cognee_penalty_offset
                    .get(&cand_arm)
                    .copied()
                    .unwrap_or(0.0);
                if st.pulls == 0 {
                    sel_base_ucb
                } else {
                    st.empirical_mean
                        + bandit.exploration_c
                            * ((bandit.total_steps.max(1) as f64).ln() / st.pulls as f64).sqrt()
                        + pen
                }
            })
            .unwrap_or(sel_base_ucb);
        // Only break genuine near-ties in base UCB1 so Cognee penalties & exploration stay authoritative.
        if (sel_base_ucb - cand_base_ucb).abs() <= 0.12 {
            best_arm = cand_arm;
            best_disc = cand_disc;
        }
    }
    (best_arm, best_disc, best_arm != selected_arm)
}

fn push_sat_witness_entry(
    entry: &serde_json::Value,
    target_lower: &str,
    proto_lower: &str,
    out: &mut Vec<String>,
    seen: &mut std::collections::HashSet<String>,
) {
    // Reject ungrounded template SAT models so trivial free-var solutions never pollute Movy magic pools.
    let prov_str = entry
        .get("provenance")
        .or_else(|| entry.get("spec_provenance"))
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_ascii_uppercase();
    if prov_str.contains("UNGROUNDED") || prov_str.contains("MODEL_SPEC_TEMPLATE") {
        return;
    }
    let grounded_flag = entry.get("grounded").and_then(|v| v.as_bool());
    let has_grounded_prov = prov_str.contains("BYTECODE_GROUNDED_SMT2")
        || prov_str.contains("TARGET_BOUND")
        || prov_str.contains("CONCOLIC")
        || prov_str.contains("MOVY_TRACE");
    if !(grounded_flag == Some(true) || (grounded_flag.is_none() && has_grounded_prov)) {
        return;
    }
    // An explicit ungrounded flag cannot be rehabilitated by a historical provenance label.
    if grounded_flag == Some(false) {
        return;
    }

    let entry_target = entry
        .get("target")
        .or_else(|| entry.get("target_hint"))
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    let entry_seed = entry
        .get("seed_path")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    let entry_mod = entry
        .get("target_module")
        .or_else(|| entry.get("module"))
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    let matches_scope = entry_target.is_empty()
        || entry_target == "multi_target"
        || entry_target == "movy_runs"
        || entry_target.contains(target_lower)
        || target_lower.contains(&entry_target)
        || (!entry_seed.is_empty()
            && (entry_seed.contains(target_lower)
                || (!proto_lower.is_empty() && entry_seed.contains(proto_lower))))
        || (!proto_lower.is_empty() && entry_target.contains(proto_lower))
        || (!entry_mod.is_empty() && target_lower.contains(&entry_mod));
    if !matches_scope {
        return;
    }

    for key in ["witness_u64", "values_u64", "magic_numbers"] {
        if let Some(arr) = entry.get(key).and_then(|v| v.as_array()) {
            for val in arr {
                let token = if let Some(n) = val.as_u64() {
                    Some(n.to_string())
                } else {
                    val.as_str().map(|s| s.trim().to_string())
                };
                if let Some(tok) = token {
                    if !tok.is_empty() && seen.insert(tok.clone()) {
                        out.push(tok);
                        if out.len() >= 24 {
                            return;
                        }
                    }
                }
            }
        }
    }
    if let Some(arr) = entry.get("witness_hex").and_then(|v| v.as_array()) {
        for val in arr {
            if let Some(raw) = val.as_str() {
                let clean = raw.trim().trim_start_matches("#x").trim_start_matches("0x");
                if !clean.is_empty() {
                    let formatted = format!("0x{}", clean);
                    if seen.insert(formatted.clone()) {
                        out.push(formatted);
                        if out.len() >= 24 {
                            return;
                        }
                    }
                }
            }
        }
    }
}

fn collect_sat_magic_numbers(
    seed: &shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
    target_name: &str,
    ipc_dir: &std::path::Path,
) -> Vec<String> {
    let mut out = Vec::new();
    let mut seen = std::collections::HashSet::new();
    let target_lower = target_name.to_ascii_lowercase();
    let proto_lower = seed.target_protocol.to_ascii_lowercase();

    let mut json_files: Vec<std::path::PathBuf> = vec![ipc_dir.join("solver_witnesses.json")];
    if ipc_dir.is_dir() {
        if let Ok(entries) = std::fs::read_dir(ipc_dir) {
            let mut sat_seeds: Vec<std::path::PathBuf> = entries
                .flatten()
                .map(|e| e.path())
                .filter(|p| {
                    p.is_file()
                        && p.file_name()
                            .and_then(|n| n.to_str())
                            .is_some_and(|n| n.starts_with("sat_bcs_seed_") && n.ends_with(".json"))
                })
                .collect();
            sat_seeds.sort();
            for p in sat_seeds.into_iter().rev().take(16) {
                json_files.push(p);
            }
        }
    }

    let is_isolated_ipc = cfg!(test)
        || std::env::var("SHADOW_ISOLATED").ok().is_some_and(|v| {
            matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes")
        })
        || ipc_dir != std::path::Path::new("/dev/shm/shadow_ipc");

    if !is_isolated_ipc {
        let movy_runs_dir = shadow_rust_controller::storage_router::resolve_movy_runs_dir();
        json_files.push(movy_runs_dir.join("solver_racing_metrics.json"));
        json_files.push(std::path::PathBuf::from(
            "data/verification/solver_witnesses.json",
        ));
        json_files.push(std::path::PathBuf::from(
            "../data/verification/solver_witnesses.json",
        ));

        let worker_wit_dir = movy_runs_dir
            .join(target_name)
            .join("output_latest")
            .join("solver_witnesses");
        if worker_wit_dir.is_dir() {
            if let Ok(entries) = std::fs::read_dir(&worker_wit_dir) {
                let mut wfiles: Vec<std::path::PathBuf> = entries
                    .flatten()
                    .map(|e| e.path())
                    .filter(|p| p.is_file() && p.extension().is_some_and(|e| e == "json"))
                    .collect();
                wfiles.sort();
                for p in wfiles.into_iter().rev().take(8) {
                    json_files.push(p);
                }
            }
        }
    }

    for jf in json_files {
        if out.len() >= 24 {
            break;
        }
        if !jf.is_file() {
            continue;
        }
        let Ok(raw) = std::fs::read_to_string(&jf) else {
            continue;
        };
        let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
            continue;
        };
        let matching_seed = |item: &serde_json::Value| {
            let digest_ok = item
                .get("package_digest")
                .and_then(|v| v.as_str())
                .is_none_or(|digest| {
                    digest.trim().is_empty() || digest.eq_ignore_ascii_case(&seed.package_digest)
                });
            let module_ok = item
                .get("target_module")
                .and_then(|v| v.as_str())
                .is_none_or(|module| {
                    module.trim().is_empty() || module.eq_ignore_ascii_case(&seed.target_module)
                });
            let function_ok = item
                .get("target_function")
                .and_then(|v| v.as_str())
                .is_none_or(|function| {
                    function.trim().is_empty()
                        || function.eq_ignore_ascii_case(&seed.target_function)
                });
            digest_ok && module_ok && function_ok
        };
        if let Some(arr) = val.as_array() {
            for item in arr.iter().rev() {
                if matching_seed(item) {
                    push_sat_witness_entry(item, &target_lower, &proto_lower, &mut out, &mut seen);
                }
                if out.len() >= 24 {
                    break;
                }
            }
        } else if let Some(witnesses) = val.get("witnesses").and_then(|v| v.as_array()) {
            for item in witnesses.iter().rev() {
                if matching_seed(item) {
                    push_sat_witness_entry(item, &target_lower, &proto_lower, &mut out, &mut seen);
                }
                if out.len() >= 24 {
                    break;
                }
            }
        } else if let Some(recent) = val.get("recent_races").and_then(|v| v.as_array()) {
            for item in recent.iter().rev() {
                if matching_seed(item) {
                    push_sat_witness_entry(item, &target_lower, &proto_lower, &mut out, &mut seen);
                }
                if out.len() >= 24 {
                    break;
                }
            }
        } else if val.is_object() {
            if matching_seed(&val) {
                push_sat_witness_entry(&val, &target_lower, &proto_lower, &mut out, &mut seen);
            }
        }
    }

    out
}

fn select_seed_for_worker_target<'a>(
    worker_target: &str,
    primary_target: &str,
    active_seed: &'a shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
    dynamic_missions: &'a [shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D],
    iter_count: u64,
) -> &'a shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D {
    if worker_target == primary_target || dynamic_missions.is_empty() {
        return active_seed;
    }
    let wt = worker_target.to_ascii_lowercase();
    let matches_token = |m: &&shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
                         tok: &str| {
        let p = m.target_protocol.to_ascii_lowercase();
        let md = m.target_module.to_ascii_lowercase();
        p.contains(tok) || md.contains(tok)
    };
    let keywords: Vec<&str> = if wt.contains("triplet1") {
        vec!["cetus", "navi", "deepbook"]
    } else if wt.contains("triplet2") {
        vec!["scallop", "suilend", "oracle", "pyth"]
    } else if wt.contains("turbos") || wt.contains("bucket") || wt.contains("aftermath") {
        vec!["turbos", "bucket", "aftermath", "cetus"]
    } else if wt.contains("clmm") || wt.contains("cetus") {
        vec!["cetus"]
    } else if wt.contains("orderbook") || wt.contains("deepbook") {
        vec!["deepbook"]
    } else if wt.contains("navi") {
        vec!["navi"]
    } else if wt.contains("scallop") {
        vec!["scallop"]
    } else if wt.contains("suilend") {
        vec!["suilend"]
    } else if wt.contains("oracle") || wt.contains("pyth") {
        vec!["oracle", "pyth", "x_oracle"]
    } else {
        vec![wt.as_str()]
    };
    let mut matching: Vec<&shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D> =
        dynamic_missions
            .iter()
            .filter(|m| keywords.iter().any(|k| matches_token(m, k)))
            .collect();
    if matching.is_empty() {
        active_seed
    } else {
        matching.sort_by_key(|m| (m.defect_triple_id, m.eval_space_id));
        matching[(iter_count as usize) % matching.len()]
    }
}

fn collect_worker_privilege_candidates(
    seed: &shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
) -> Vec<String> {
    let mut out = Vec::new();
    let pkg_clean = seed.package_digest.trim();
    if pkg_clean.starts_with("0x") && pkg_clean[2..].chars().all(|c| c.is_ascii_hexdigit()) {
        out.push(format!(
            "{}::{}::{}/1000",
            pkg_clean, seed.target_module, seed.target_function
        ));
    }
    out.push(format!("{}::{}", seed.target_module, seed.target_function));
    out.push(seed.target_function.clone());
    if let Some(venue) = map_protocol_to_flash_venue(&seed.target_protocol) {
        let hook = movy_adapter_flash::FlashBracketHook::get_venue_hook(venue);
        if pkg_clean.starts_with("0x") && pkg_clean[2..].chars().all(|c| c.is_ascii_hexdigit()) {
            out.push(format!("{}::{}/850", pkg_clean, hook.borrow_fn));
            out.push(format!("{}::{}/850", pkg_clean, hook.repay_fn));
        }
        out.push(hook.borrow_fn);
        out.push(hook.repay_fn);
    }
    for verb in [
        "flash_loan",
        "repay_flash_loan",
        "liquidate",
        "swap",
        "borrow",
        "update_single_price_feed",
    ] {
        if !out.iter().any(|x| x == verb) {
            out.push(verb.to_string());
        }
    }
    out
}

fn collect_active_movy_worker_targets(primary_target: &str) -> Vec<String> {
    let mut targets: Vec<String> = Vec::new();
    let mut seen = std::collections::HashSet::new();

    let movy_runs_dir = shadow_rust_controller::storage_router::resolve_movy_runs_dir();
    let movy_runs_str = movy_runs_dir.to_string_lossy();
    for root in [movy_runs_str.as_ref(), "/dev/shm/shadow_movy_workers"] {
        let p = std::path::Path::new(root);
        if !p.is_dir() {
            continue;
        }
        if let Ok(entries) = std::fs::read_dir(p) {
            for entry in entries.flatten() {
                let path = entry.path();
                if !path.is_dir() {
                    continue;
                }
                let Some(name) = path.file_name().and_then(|s| s.to_str()) else {
                    continue;
                };
                let name_lc = name.to_ascii_lowercase();
                let excluded_worker = name_lc.starts_with("install_")
                    || name_lc.starts_with("concolic_install")
                    || name_lc.starts_with("movy_test_install")
                    || name_lc.starts_with("backups")
                    || name_lc.contains("belobog")
                    || matches!(name_lc.as_str(), "movy_runs" | "smt_queue" | "tmp");
                if !excluded_worker
                    && name != primary_target
                    && (path.join("output_latest").is_dir() || root.contains("shadow_movy_workers"))
                    && seen.insert(name.to_string())
                {
                    targets.push(name.to_string());
                }
            }
        }
    }
    targets.sort();
    // Write primary active target LAST so global movy_control.json reflects the active iteration.
    targets.push(primary_target.to_string());
    targets
}

fn resolve_static_analysis_output_path(
    package_path: &std::path::Path,
) -> Option<std::path::PathBuf> {
    let args = VmExecutionBridge::build_movy_static_analysis_args(
        package_path,
        shadow_rust_controller::framework_adapters::MovyStaticDetector::all(),
    )
    .ok()?;
    args.windows(2)
        .find(|w| w[0] == "-o")
        .map(|w| std::path::PathBuf::from(&w[1]))
}

fn resolve_existing_static_analysis_json(
    package_path: &std::path::Path,
) -> Option<std::path::PathBuf> {
    let out = resolve_static_analysis_output_path(package_path)?;
    if out.is_dir() {
        let nested = out.join("static_analysis.json");
        if nested.is_file() {
            Some(nested)
        } else {
            None
        }
    } else if out.is_file() {
        Some(out)
    } else {
        None
    }
}

fn count_static_analysis_findings(sa_json_path: &std::path::Path) -> usize {
    let Ok(raw) = std::fs::read_to_string(sa_json_path) else {
        return 0;
    };
    let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return 0;
    };
    if let Some(arr) = val.as_array() {
        arr.len()
    } else if let Some(arr) = val.get("findings").and_then(|v| v.as_array()) {
        arr.len()
    } else if let Some(arr) = val.get("reports").and_then(|v| v.as_array()) {
        arr.len()
    } else {
        0
    }
}

fn ingest_movy_graph_and_static_findings_in_dirs(
    ctx: &shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext,
    storage_router: &shadow_rust_controller::storage_router::StorageRouter,
    worker_out: &std::path::Path,
    explicit_sa_json: Option<&std::path::Path>,
) -> (usize, usize) {
    let owned_sa_json = if explicit_sa_json.is_some() {
        None
    } else {
        resolve_existing_static_analysis_json(&ctx.package_path)
    };
    let sa_json_opt = explicit_sa_json.or(owned_sa_json.as_deref());
    let mut graph_candidates = vec![
        worker_out.join("movy_internal_graph.json"),
        storage_router
            .effective_ipc_dir()
            .join("movy_internal_graph.json"),
    ];
    if let Some(ref snap_dir) = ctx.snapshot_dir {
        graph_candidates.push(snap_dir.join("movy_internal_graph.json"));
    }

    if let Some(ig_path) = graph_candidates.into_iter().find(|p| p.is_file()) {
        match storage_router
            .ingest_movy_internal_type_graph_and_static_findings(&ig_path, sa_json_opt)
        {
            Ok((type_edges, sa_findings)) => return (type_edges, sa_findings),
            Err(e) => eprintln!(
                "[MovyInternalGraph] Failed ingesting {}: {}",
                ig_path.display(),
                e
            ),
        }
    }

    let sa_only = sa_json_opt.map(count_static_analysis_findings).unwrap_or(0);
    (0, sa_only)
}

fn ingest_movy_graph_and_static_findings_for_target(
    ctx: &shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext,
    storage_router: &shadow_rust_controller::storage_router::StorageRouter,
) -> (usize, usize) {
    let worker_out = VmExecutionBridge::effective_worker_shm_base().join(&ctx.target_name);
    ingest_movy_graph_and_static_findings_in_dirs(ctx, storage_router, &worker_out, None)
}

fn atomic_write_json_file(dst: &std::path::Path, content: &str) -> std::io::Result<()> {
    if let Some(parent) = dst.parent() {
        std::fs::create_dir_all(parent)?;
    }
    let fname = dst
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("seed.json");
    let tmp = dst.with_file_name(format!(".{}.tmp.{}", fname, std::process::id()));
    std::fs::write(&tmp, content)?;
    std::fs::rename(&tmp, dst)
}

fn sanitize_seed_tag(raw: &str) -> String {
    let cleaned: String = raw
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
                c
            } else {
                '_'
            }
        })
        .collect();
    if cleaned.is_empty() {
        "seed".to_string()
    } else {
        cleaned
    }
}

/// Stages bytecode-grounded `.smt2` theorems (`;; [BYTECODE_GROUNDED_SMT2]`) into
/// `effective_ipc_dir/grounded_smt_queue/` and `/dev/shm/shadow_ipc/grounded_smt_queue/`
/// (`std::fs::create_dir_all` ahead of write) so `real_dual_solver_smt_racer.py` discovers and solves them (`PKG-01 / F-01`).
fn stage_grounded_smt2_to_ipc_queue(
    effective_ipc_dir: &std::path::Path,
    target_name: &str,
    property_id: &str,
    smt2_theorem: &str,
    storage_isolated: bool,
) -> Vec<std::path::PathBuf> {
    if is_ungrounded_free_var_smt(smt2_theorem)
        || !smt2_theorem.contains("[BYTECODE_GROUNDED_SMT2]")
    {
        return Vec::new();
    }
    let mut queue_dirs = vec![effective_ipc_dir.join("grounded_smt_queue")];
    if !storage_isolated && std::path::Path::new("/dev/shm").is_dir() {
        let shm_queue = std::path::PathBuf::from("/dev/shm/shadow_ipc/grounded_smt_queue");
        if !queue_dirs.iter().any(|d| d == &shm_queue) {
            queue_dirs.push(shm_queue);
        }
    }
    if let Ok(env_q) = std::env::var("SHADOW_GROUNDED_SMT_QUEUE") {
        let trimmed = env_q.trim();
        if !trimmed.is_empty() {
            let env_path = std::path::PathBuf::from(trimmed);
            if !queue_dirs.iter().any(|d| d == &env_path) {
                queue_dirs.push(env_path);
            }
        }
    }
    let target_tag = sanitize_seed_tag(target_name);
    let prop_tag = sanitize_seed_tag(property_id);
    let file_name = format!("{}_{}.smt2", target_tag, prop_tag);
    let mut written = Vec::new();
    for q_dir in queue_dirs {
        if std::fs::create_dir_all(&q_dir).is_ok() {
            let dst = q_dir.join(&file_name);
            if atomic_write_json_file(&dst, smt2_theorem).is_ok() {
                written.push(dst);
            }
        }
    }
    written
}

/// Returns `true` when a `StrategyPivotSignal` signals fuzzing stagnation or escalation (`PKG-58`).
pub fn strategy_pivot_should_escalate(
    pivot: &shadow_rust_controller::invariant_synthesizer::StrategyPivotSignal,
) -> bool {
    pivot.stagnant
        || pivot.zero_crash_cycles >= 2
        || (pivot.abort_rate.is_finite() && pivot.abort_rate >= 0.95)
        || (pivot.executions > 0 && pivot.ig_per_sec.is_finite() && pivot.ig_per_sec < 1e-4)
}

fn normalized_target_match_tokens(
    target_name: &str,
    target_protocol: &str,
    target_module: &str,
) -> Vec<String> {
    let mut tokens = Vec::new();
    let mut push_tok = |raw: &str| {
        let t = raw.trim().to_ascii_lowercase();
        if t.len() >= 2 && !tokens.contains(&t) {
            tokens.push(t.clone());
        }
        if let Some((stem, _)) = t.split_once('_') {
            if stem.len() >= 3 && !tokens.iter().any(|x| x == stem) {
                tokens.push(stem.to_string());
            }
        }
    };
    push_tok(target_name);
    push_tok(target_protocol);
    push_tok(target_module);
    tokens
}

/// Fail-closed loader for the most recent `StrategyPivotSignal` matching `target_name` or
/// `target_protocol` from `<ipc_dir>/strategy_pivots.jsonl` (`PKG-58`).
pub fn load_matching_strategy_pivot_signal(
    ipc_dir: &std::path::Path,
    target_name: &str,
    target_protocol: &str,
) -> Option<shadow_rust_controller::invariant_synthesizer::StrategyPivotSignal> {
    let path = ipc_dir.join("strategy_pivots.jsonl");
    let signals =
        shadow_rust_controller::invariant_synthesizer::MarkovInvariantSynthesizer::load_strategy_pivot_signals(
            &path,
        );
    if signals.is_empty() {
        return None;
    }
    let tn_lc = target_name.trim().to_ascii_lowercase();
    let tp_lc = target_protocol.trim().to_ascii_lowercase();
    if let Some(exact) = signals.iter().rev().find(|s| {
        let st = s.target.trim().to_ascii_lowercase();
        !st.is_empty() && (st == tn_lc || st == tp_lc)
    }) {
        return Some(exact.clone());
    }
    let tokens = normalized_target_match_tokens(target_name, target_protocol, "");
    signals.into_iter().rev().find(|s| {
        let st = s.target.trim().to_ascii_lowercase();
        !st.is_empty()
            && tokens.iter().any(|tok| {
                tok.len() >= 3 && (st.contains(tok.as_str()) || tok.contains(st.as_str()))
            })
    })
}

/// Fail-closed loader for `<ipc_dir>/sheaf_tension_hotspots.json` (`PKG-58`).
/// Accepts either a raw JSON array (`Vec<SheafTensionHotspot>`) or an object wrapping
/// `{"hotspots": [...]}` / `{"sheaf_tension_hotspots": [...]}`.
/// Returns target-matched hotspots when present, otherwise unscoped global hotspots.
pub fn load_sheaf_tension_hotspots_for_target(
    ipc_dir: &std::path::Path,
    target_name: &str,
    target_protocol: &str,
    target_module: &str,
) -> Vec<shadow_rust_controller::invariant_synthesizer::SheafTensionHotspot> {
    use shadow_rust_controller::invariant_synthesizer::SheafTensionHotspot;
    let path = ipc_dir.join("sheaf_tension_hotspots.json");
    let Ok(raw) = std::fs::read_to_string(&path) else {
        return Vec::new();
    };
    let all_hotspots: Vec<SheafTensionHotspot> = if let Ok(list) =
        serde_json::from_str::<Vec<SheafTensionHotspot>>(&raw)
    {
        list
    } else if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
        let arr_opt = val
            .as_array()
            .or_else(|| val.get("hotspots").and_then(|v| v.as_array()))
            .or_else(|| val.get("sheaf_tension_hotspots").and_then(|v| v.as_array()));
        match arr_opt {
            Some(arr) => arr
                .iter()
                .filter_map(|item| serde_json::from_value::<SheafTensionHotspot>(item.clone()).ok())
                .collect(),
            None => Vec::new(),
        }
    } else {
        return Vec::new();
    };

    let valid_hotspots: Vec<SheafTensionHotspot> = all_hotspots
        .into_iter()
        .filter(|h| {
            !h.source_module.trim().is_empty()
                && !h.target_module.trim().is_empty()
                && h.tension_score.is_finite()
                && h.adjoint_sensitivity.is_finite()
        })
        .collect();
    if valid_hotspots.is_empty() {
        return Vec::new();
    }

    let tokens = normalized_target_match_tokens(target_name, target_protocol, target_module);
    let matched: Vec<SheafTensionHotspot> = valid_hotspots
        .iter()
        .filter(|h| {
            let src_lc = h.source_module.to_ascii_lowercase();
            let dst_lc = h.target_module.to_ascii_lowercase();
            tokens
                .iter()
                .any(|tok| src_lc.contains(tok.as_str()) || dst_lc.contains(tok.as_str()))
        })
        .cloned()
        .collect();
    if !matched.is_empty() {
        return matched;
    }

    valid_hotspots
        .into_iter()
        .filter(|h| !h.source_module.contains("::") && !h.target_module.contains("::"))
        .collect()
}

/// Fail-closed loader for `<ipc_dir>/falsified_recombinations.json` (`PKG-58`).
/// Accepts either a JSON array of slugs (`["slug1", ...]`) or a JSON object with
/// `"falsified_slugs": [...]`.
pub fn load_falsified_recombination_slugs(
    ipc_dir: &std::path::Path,
) -> std::collections::HashSet<String> {
    let path = ipc_dir.join("falsified_recombinations.json");
    let Ok(raw) = std::fs::read_to_string(&path) else {
        return std::collections::HashSet::new();
    };
    if let Ok(list) = serde_json::from_str::<Vec<String>>(&raw) {
        return list
            .into_iter()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .collect();
    }
    let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return std::collections::HashSet::new();
    };
    val.get("falsified_slugs")
        .or_else(|| val.get("slugs"))
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|item| item.as_str())
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .collect()
        })
        .unwrap_or_default()
}

/// Atomically persists a confirmed `FALSIFIED` recombination slug into
/// `<ipc_dir>/falsified_recombinations.json` (`PKG-58`, `UNPROVEN != FALSIFIED`).
pub fn record_falsified_recombination_slug(
    ipc_dir: &std::path::Path,
    slug: &str,
) -> std::io::Result<std::path::PathBuf> {
    let clean_slug = slug.trim();
    if clean_slug.is_empty() {
        return Err(std::io::Error::new(
            std::io::ErrorKind::InvalidInput,
            "recombination_slug must not be empty",
        ));
    }
    let mut slugs = load_falsified_recombination_slugs(ipc_dir);
    slugs.insert(clean_slug.to_string());
    let mut sorted: Vec<String> = slugs.into_iter().collect();
    sorted.sort();
    let doc = serde_json::json!({
        "schema_version": "pkg58-falsified-recombinations-v1",
        "updated_at": Utc::now().to_rfc3339(),
        "falsified_slugs": sorted,
    });
    let payload = serde_json::to_string_pretty(&doc).map_err(|e| {
        std::io::Error::new(
            std::io::ErrorKind::InvalidData,
            format!("serialize failed: {e}"),
        )
    })?;
    let dst = ipc_dir.join("falsified_recombinations.json");
    atomic_write_json_file(&dst, &payload)?;
    Ok(dst)
}

/// Atomically emits the recombined Move-2024 oracle to both
/// `<ipc_dir>/oracles/shadow_oracle_<target>_<slug>.move` and
/// `<ipc_dir>/oracles/shadow_oracle_<target>.move` (`PKG-58`).
pub fn emit_recombined_move_oracle_atomic(
    ipc_dir: &std::path::Path,
    target_name: &str,
    recombination_slug: &str,
    move_oracle_source: &str,
) -> std::io::Result<(std::path::PathBuf, std::path::PathBuf)> {
    let oracle_dir = ipc_dir.join("oracles");
    std::fs::create_dir_all(&oracle_dir)?;
    let target_tag = sanitize_seed_tag(target_name);
    let slug_tag = sanitize_seed_tag(recombination_slug);
    let slug_oracle_path =
        oracle_dir.join(format!("shadow_oracle_{}_{}.move", target_tag, slug_tag));
    let active_oracle_path = oracle_dir.join(format!("shadow_oracle_{}.move", target_tag));
    atomic_write_json_file(&slug_oracle_path, move_oracle_source)?;
    atomic_write_json_file(&active_oracle_path, move_oracle_source)?;
    Ok((slug_oracle_path, active_oracle_path))
}

/// Extracts `<slug>` from the first `recombination_slug:<slug>` tag in `tags`.
pub fn extract_recombination_slug_from_tags(tags: &[String]) -> Option<String> {
    tags.iter().find_map(|t| {
        t.trim()
            .strip_prefix("recombination_slug:")
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(str::to_string)
    })
}

/// Binds an explicit `QF_BV` `(define-fun ...)` transition alias onto an already
/// bytecode-grounded recombined SMT2 theorem (`;; [BYTECODE_GROUNDED_SMT2]`) when the
/// interface template (`FlashLoan-Receipt`, `Oracle-Timestamp`, `Version-Skew`) omits an
/// explicit `define-fun` / `(= post_val ...)` binding required by `is_ungrounded_free_var_smt`.
/// Never fabricates grounding for missing/ungrounded SMT2.
pub fn bind_recombined_grounded_smt2_transition(smt2: &str) -> String {
    if !is_ungrounded_free_var_smt(smt2) || !smt2.contains("[BYTECODE_GROUNDED_SMT2]") {
        return smt2.to_string();
    }
    let binding = if smt2.contains("receipt_pool_id")
        && smt2.contains("expected_pool_id")
        && smt2.contains("borrowed_amount")
        && smt2.contains("repaid_amount")
        && smt2.contains("fee_amount")
    {
        "(define-fun shadow_recombined_transition () Bool (or (not (= receipt_pool_id expected_pool_id)) (bvult repaid_amount (bvadd borrowed_amount fee_amount))))\n(assert shadow_recombined_transition)\n"
    } else if smt2.contains("clock_ms") && smt2.contains("publish_ms") {
        "(define-fun shadow_recombined_elapsed_ms () (_ BitVec 256) (bvsub clock_ms publish_ms))\n(assert (bvuge clock_ms publish_ms))\n"
    } else if smt2.contains("object_version") && smt2.contains("package_version") {
        "(define-fun shadow_recombined_version_mismatch () Bool (not (= object_version package_version)))\n(assert shadow_recombined_version_mismatch)\n"
    } else {
        return smt2.to_string();
    };
    if let Some(idx) = smt2.find("(check-sat)") {
        let mut out = String::with_capacity(smt2.len() + binding.len());
        out.push_str(&smt2[..idx]);
        out.push_str(binding);
        out.push_str(&smt2[idx..]);
        out
    } else {
        format!("{smt2}\n{binding}")
    }
}

/// Executes one live closed-loop recombination step from `ipc_dir` (`strategy_pivots.jsonl`,
/// `sheaf_tension_hotspots.json`, `falsified_recombinations.json`), updating `active_spec`,
/// `compiled_artifacts`, `grounded_smt_plan`, and atomically emitting the Move-2024 oracle
/// files when `dry_run == false` (`PKG-58`).
#[allow(clippy::too_many_arguments)]
pub fn apply_live_recombination_step(
    ipc_dir: &std::path::Path,
    pkg_path: &std::path::Path,
    target_name: &str,
    active_seed: &shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
    invariant_synthesizer: &mut shadow_rust_controller::invariant_synthesizer::MarkovInvariantSynthesizer,
    kuzu_hints: &[String],
    active_seed_magics: &[String],
    active_spec: &mut shadow_rust_controller::property_spec::PropertySpec,
    compiled_artifacts: &mut shadow_rust_controller::property_spec::CompiledArtifacts,
    grounded_smt_plan: &mut shadow_rust_controller::invariant_synthesizer::GroundedSmtPlan,
    dry_run: bool,
) -> Option<(
    shadow_rust_controller::invariant_synthesizer::RecombinedMultiTierPlan,
    Option<(std::path::PathBuf, std::path::PathBuf)>,
)> {
    let matching_pivot =
        load_matching_strategy_pivot_signal(ipc_dir, target_name, &active_seed.target_protocol);
    let sheaf_hotspots = load_sheaf_tension_hotspots_for_target(
        ipc_dir,
        target_name,
        &active_seed.target_protocol,
        &active_seed.target_module,
    );
    let falsified_slugs = load_falsified_recombination_slugs(ipc_dir);

    let should_recombine = matching_pivot
        .as_ref()
        .is_some_and(strategy_pivot_should_escalate)
        || !sheaf_hotspots.is_empty();
    if !should_recombine {
        return None;
    }

    let mut recomb = invariant_synthesizer.synthesize_recombined_oracle_and_smt2(
        pkg_path,
        active_seed,
        matching_pivot.as_ref(),
        &sheaf_hotspots,
        &falsified_slugs,
        kuzu_hints,
        active_seed_magics,
    );

    active_spec
        .preconditions
        .push(format!("recombination_slug:{}", recomb.recombination_slug));
    active_spec
        .preconditions
        .push(format!("recombination_tier:{}", recomb.tier));
    active_spec
        .preconditions
        .push(format!("multitier:{}", recomb.tier));
    active_spec
        .preconditions
        .push(format!("sheaf_interface:{}", recomb.selected_interface));

    if let shadow_rust_controller::invariant_synthesizer::GroundedSmtPlan::Grounded {
        ref mut smt2,
        ..
    } = recomb.smt_plan
    {
        let bound_smt2 = bind_recombined_grounded_smt2_transition(smt2);
        if !is_ungrounded_free_var_smt(&bound_smt2) {
            *smt2 = bound_smt2.clone();
            compiled_artifacts.smtlib2_qf_bv256_theorem = bound_smt2;
            *grounded_smt_plan = recomb.smt_plan.clone();
        }
    }
    compiled_artifacts.movy_autonomous_oracle_code = recomb.move_oracle_source.clone();

    let emitted_paths = if !dry_run {
        emit_recombined_move_oracle_atomic(
            ipc_dir,
            target_name,
            &recomb.recombination_slug,
            &recomb.move_oracle_source,
        )
        .ok()
    } else {
        None
    };

    Some((recomb, emitted_paths))
}

/// Persists `recombination_slug:<slug>` into `<ipc_dir>/falsified_recombinations.json`
/// ONLY when `disposition == CandidateGateDisposition::Falsified` (`UNPROVEN != FALSIFIED`).
pub fn record_falsified_recombination_if_applicable(
    ipc_dir: &std::path::Path,
    disposition: CandidateGateDisposition,
    evidence_refs: &[String],
    spec_preconditions: &[String],
) -> Option<std::path::PathBuf> {
    if disposition != CandidateGateDisposition::Falsified {
        return None;
    }
    let slug = extract_recombination_slug_from_tags(evidence_refs)
        .or_else(|| extract_recombination_slug_from_tags(spec_preconditions))?;
    record_falsified_recombination_slug(ipc_dir, &slug).ok()
}

/// Builds the ordered, deduplicated list of coupled protocols for `ToolArm::ParallaxForkReplay`
/// from `target_protocol`, `matched_coupling_partners`, and `auto_combo_candidates` (`PKG-07 / F-06`).
/// PKG-165 T1: public so the F-06 wiring semantics are directly regression-tested.
pub fn collect_coupled_replay_protocols(
    target_protocol: &str,
    matched_coupling_partners: &[String],
    auto_combo_candidates: &[shadow_rust_controller::dual_graph::AutoComboCandidate],
) -> Vec<String> {
    let mut protos = Vec::new();
    let push_unique = |list: &mut Vec<String>, candidate: &str| {
        let trimmed = candidate.trim();
        if !trimmed.is_empty() && !list.iter().any(|p| p.eq_ignore_ascii_case(trimmed)) {
            list.push(trimmed.to_string());
        }
    };
    push_unique(&mut protos, target_protocol);
    for partner in matched_coupling_partners {
        let clean = partner.split("::").next().unwrap_or(partner.as_str());
        push_unique(&mut protos, clean);
    }
    let target_lc = target_protocol.trim().to_ascii_lowercase();
    for combo in auto_combo_candidates {
        let nodes = [
            combo.producer_id.as_str(),
            combo.propagator_id.as_str(),
            combo.monetizer_id.as_str(),
        ];
        let combo_protos: Vec<&str> = nodes
            .iter()
            .filter_map(|n| n.split("::").next())
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .collect();
        let matches_target = combo_protos.iter().any(|cp| {
            let cp_lc = cp.to_ascii_lowercase();
            cp_lc == target_lc || cp_lc.contains(&target_lc) || target_lc.contains(&cp_lc)
        });
        if matches_target {
            for cp in combo_protos {
                push_unique(&mut protos, cp);
            }
        }
    }
    protos
}

#[allow(clippy::too_many_arguments)]
fn persist_sat_witness_and_replay_seed_in_dirs(
    ctx: &shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext,
    seed: &shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
    worker_out: &std::path::Path,
    effective_ipc_dir: &std::path::Path,
    property_id: &str,
    witness_id: &str,
    artifact_kind: &str,
    raw_seed_path: Option<&std::path::Path>,
    witness_u64: &[u64],
    witness_hex: &[String],
    storage_isolated: bool,
) -> Vec<std::path::PathBuf> {
    // R2 (2026-12-31): separate the CANONICAL property id (persisted in every doc
    // field and the only id queue/Gate-D bindings match) from the CONCOLIC ARTIFACT
    // name (file naming only). The artifact kind is an explicit parameter; the
    // provenance is never sniffed from a property-id suffix.
    let prop_tag = sanitize_seed_tag(property_id);
    let artifact_tag = if artifact_kind.eq_ignore_ascii_case("concolic") {
        format!("{prop_tag}_concolic")
    } else {
        prop_tag.clone()
    };
    let target_pkg_for_seed = VmExecutionBridge::read_move_toml_package_name(&ctx.package_path)
        .unwrap_or_else(|| seed.package_digest.clone());
    let json_seed_path_opt = raw_seed_path.and_then(|p| {
        VmExecutionBridge::try_build_movy_fuzz_input_json_seed(
            p,
            Some(&target_pkg_for_seed),
            Some(&seed.target_module),
            Some(&seed.target_function),
        )
        .ok()
    });
    let witness_entries: Vec<Vec<u8>> = witness_u64
        .iter()
        .take(16)
        .map(|v| v.to_le_bytes().to_vec())
        .collect();
    let pure_inputs: Vec<serde_json::Value> = witness_entries
        .iter()
        .take(4)
        .map(|bytes| serde_json::json!({ "Pure": bytes }))
        .collect();
    let cmd_args: Vec<serde_json::Value> = (0..pure_inputs.len())
        .map(|i| serde_json::json!({ "Input": i }))
        .collect();

    let valid_movy_input_json = json_seed_path_opt
        .as_ref()
        .and_then(|p| std::fs::read_to_string(p).ok())
        .filter(|raw| {
            serde_json::from_str::<serde_json::Value>(raw)
                .ok()
                .and_then(|v| {
                    v.pointer("/sequence/commands")
                        .and_then(|c| c.as_array())
                        .map(|a| !a.is_empty())
                })
                .unwrap_or(false)
        })
        .unwrap_or_else(|| {
            let mut fn_map = serde_json::Map::new();
            fn_map.insert(
                seed.target_function.clone(),
                serde_json::json!(witness_entries),
            );
            let mut mod_map = serde_json::Map::new();
            mod_map.insert(
                seed.target_module.clone(),
                serde_json::Value::Object(fn_map),
            );
            let pkg_key = if seed.package_digest.trim().is_empty() {
                target_pkg_for_seed.clone()
            } else {
                seed.package_digest.clone()
            };
            serde_json::to_string_pretty(&serde_json::json!({
                "sequence": {
                    "inputs": pure_inputs,
                    "commands": [
                        {
                            "Call": {
                                "package": pkg_key,
                                "module": seed.target_module,
                                "function": seed.target_function,
                                "type_arguments": [],
                                "arguments": cmd_args
                            }
                        }
                    ]
                },
                "outcome": serde_json::Value::Null,
                "magic_number_pool": {
                    pkg_key: serde_json::Value::Object(mod_map)
                },
                "flash": serde_json::Value::Null,
                "display": format!(
                    "sat_seed:{}::{}::{}",
                    seed.target_protocol, seed.target_module, seed.target_function
                )
            }))
            .unwrap_or_default()
        });

    let mut valid_movy_input_doc =
        serde_json::from_str::<serde_json::Value>(&valid_movy_input_json)
            .unwrap_or(serde_json::Value::Null);
    if let Some(doc) = valid_movy_input_doc.as_object_mut() {
        doc.insert(
            "package_digest".to_string(),
            serde_json::json!(seed.package_digest),
        );
        doc.insert(
            "target_module".to_string(),
            serde_json::json!(seed.target_module),
        );
        doc.insert(
            "target_function".to_string(),
            serde_json::json!(seed.target_function),
        );
        doc.insert("property_id".to_string(), serde_json::json!(property_id));
        doc.insert("witness_id".to_string(), serde_json::json!(witness_id));
        doc.insert("artifact_kind".to_string(), serde_json::json!(artifact_kind));
    }
    let valid_movy_input_json =
        serde_json::to_string_pretty(&valid_movy_input_doc).unwrap_or(valid_movy_input_json);

    let file_name = format!("sat_{}.movy_input.json", artifact_tag);
    let mut pool_targets = vec![
        worker_out.join("seeds").join(&file_name),
        worker_out.join("queue").join(&file_name),
    ];
    if !storage_isolated {
        if let Some(ref snap_dir) = ctx.snapshot_dir {
            if snap_dir.is_dir() {
                pool_targets.push(snap_dir.join("seeds").join(&file_name));
            }
        }
    }

    let mut persisted_paths = Vec::new();
    for dst in pool_targets {
        if atomic_write_json_file(&dst, &valid_movy_input_json).is_ok() {
            persisted_paths.push(dst);
        }
    }

    let mut magic_numbers: Vec<String> = witness_u64.iter().map(|v| v.to_string()).collect();
    for hx in witness_hex {
        if !hx.trim().is_empty() && !magic_numbers.iter().any(|x| x == hx) {
            magic_numbers.push(hx.clone());
        }
    }

    let ipc_seed_path = effective_ipc_dir.join(format!("sat_bcs_seed_{}.json", artifact_tag));
    let ipc_payload = serde_json::json!({
        "grounded": true,
        // A TreeTracer inversion is a concrete trace, not a bytecode-grounded SMT
        // proof. R2 (2026-12-31): the provenance comes from the EXPLICIT artifact
        // kind, never from sniffing a property-id suffix.
        "provenance": if artifact_kind.eq_ignore_ascii_case("concolic") { "CONCOLIC" } else { "BYTECODE_GROUNDED_SMT2" },
        "artifact_kind": artifact_kind,
        "target": ctx.target_name,
        "target_protocol": seed.target_protocol,
        "target_module": seed.target_module,
        "target_function": seed.target_function,
        "package_digest": seed.package_digest,
        "property_id": property_id,
        "witness_id": witness_id,
        "seed_path": raw_seed_path
            .map(|p| p.display().to_string())
            .unwrap_or_default(),
        "movy_input_json_path": persisted_paths
            .first()
            .or(json_seed_path_opt.as_ref())
            .map(|p| p.display().to_string())
            .unwrap_or_default(),
        "witness_u64": witness_u64,
        "witness_hex": witness_hex,
        "magic_numbers": magic_numbers,
    });
    if let Ok(ipc_raw) = serde_json::to_string_pretty(&ipc_payload) {
        let _ = atomic_write_json_file(&ipc_seed_path, &ipc_raw);
    }

    persisted_paths
}

#[allow(clippy::too_many_arguments)]
fn persist_sat_witness_and_replay_seed_to_target_pool(
    ctx: &shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext,
    seed: &shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D,
    effective_ipc_dir: &std::path::Path,
    property_id: &str,
    witness_id: &str,
    artifact_kind: &str,
    raw_seed_path: Option<&std::path::Path>,
    witness_u64: &[u64],
    witness_hex: &[String],
    storage_isolated: bool,
) -> Vec<std::path::PathBuf> {
    let worker_out = VmExecutionBridge::effective_worker_shm_base().join(&ctx.target_name);
    persist_sat_witness_and_replay_seed_in_dirs(
        ctx,
        seed,
        &worker_out,
        effective_ipc_dir,
        property_id,
        witness_id,
        artifact_kind,
        raw_seed_path,
        witness_u64,
        witness_hex,
        storage_isolated,
    )
}

/// Filters out synthetic mock/calibration seeds and known benign Sui stdlib infinite-loop FPs (`F-40a`).
fn is_rejected_mock_or_benign_stdlib_seed(raw: &str) -> bool {
    let lower = raw.to_ascii_lowercase();
    const REJECTED_MARKERS: &[&str] = &[
        "complex_reentrancy_mock",
        "isolated_markets",
        "0x89201948",
        "89201948d9ef1d6d4916da05a0f500d6224b0492f0ec441ec53c3048779c84d6",
        "shadow_canary",
        "defensive_audit",
        "0x2::vec_map::get_idx_opt",
        "0x2::vec_set::insert",
        "0x1::fixed_point32::create_from_rational",
        "vec_map::get_idx_opt",
        "vec_set::insert",
        "fixed_point32::create_from_rational",
    ];
    if REJECTED_MARKERS.iter().any(|m| lower.contains(m)) {
        return true;
    }
    (lower.contains("\"vec_map\"") && lower.contains("\"get_idx_opt\""))
        || (lower.contains("\"vec_set\"") && lower.contains("\"insert\""))
        || (lower.contains("\"fixed_point32\"") && lower.contains("\"create_from_rational\""))
        || (lower.contains("infinitelooporacle")
            && (lower.contains("\"vec_map\"")
                || lower.contains("\"vec_set\"")
                || lower.contains("\"fixed_point32\"")
                || lower.contains("\"wit_table\"")))
}

fn collect_concrete_candidate_ptb_from_dirs(
    ctx: &shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext,
    worker_out: &std::path::Path,
    harvested_traces: &[serde_json::Value],
    expected_binding: &HarvestedPtbJobBinding,
) -> (Option<Vec<u8>>, usize) {
    let isolated_env = cfg!(test)
        || std::env::var("SHADOW_ISOLATED").ok().is_some_and(|v| {
            matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes")
        });
    let vm_out_opt = if !isolated_env {
        Some(
            shadow_rust_controller::storage_router::resolve_movy_runs_dir()
                .join(&ctx.target_name)
                .join("output_latest"),
        )
    } else {
        None
    };
    let mut candidate_dirs = Vec::new();
    for sub in ["crashes", "corpus", "seeds"] {
        candidate_dirs.push(worker_out.join(sub));
        if let Some(ref snap_dir) = ctx.snapshot_dir {
            candidate_dirs.push(snap_dir.join(sub));
        }
        if let Some(ref vm_out) = vm_out_opt {
            candidate_dirs.push(vm_out.join(sub));
        }
    }
    if !isolated_env {
        candidate_dirs.push(std::path::PathBuf::from("data/seeds"));
    }

    let mut candidate_files: Vec<std::path::PathBuf> = Vec::new();
    for dir in candidate_dirs {
        let is_data_seeds = dir.ends_with("data/seeds") || dir.ends_with("data\\seeds");
        if let Ok(entries) = std::fs::read_dir(&dir) {
            let mut dir_files: Vec<std::path::PathBuf> = entries
                .flatten()
                .map(|e| e.path())
                .filter(|p| {
                    let fname = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
                    if !p.is_file()
                        || fname.starts_with('.')
                        || fname.ends_with(".tmp")
                        || fname.ends_with(".lock")
                    {
                        return false;
                    }
                    if is_data_seeds {
                        return fname.starts_with("SEED-COMB-") && fname.ends_with(".json");
                    }
                    true
                })
                .collect();
            dir_files.sort();
            // Prioritize sat_bcs_seed_autocombo_*.json inside corpus directories
            let (mut autocombo_files, mut other_files): (Vec<_>, Vec<_>) =
                dir_files.into_iter().partition(|p| {
                    p.file_name()
                        .and_then(|n| n.to_str())
                        .is_some_and(|n| n.starts_with("sat_bcs_seed_autocombo_"))
                });
            autocombo_files.reverse();
            other_files.reverse();
            candidate_files.extend(autocombo_files.into_iter().take(16));
            candidate_files.extend(other_files.into_iter().take(32));
        }
    }
    if let Some(ref seed_p) = ctx.seed_path {
        if seed_p.is_file() {
            candidate_files.push(seed_p.clone());
        }
    }

    let mut fallback_non_bcs: Option<Vec<u8>> = None;
    for path in candidate_files {
        if let Ok(raw) = std::fs::read_to_string(&path) {
            if shadow_rust_controller::framework_adapters::validate_harvested_ptb_job_binding(
                &raw,
                expected_binding,
            )
            .is_err()
            {
                continue;
            }
            if is_rejected_mock_or_benign_stdlib_seed(&raw) {
                continue;
            }
            if let Some(ptb_bytes) = ParallaxForkRunner::extract_movy_crash_ptb_bcs(&raw) {
                if !ParallaxForkRunner::is_noop_or_empty_candidate_ptb(Some(&ptb_bytes)) {
                    let (_, enc) = ParallaxForkRunner::classify_candidate_ptb(Some(&ptb_bytes));
                    if enc
                        == shadow_rust_controller::parallax_fork::CandidatePtbEncoding::ValidBcsTransaction
                        || ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
                            &ptb_bytes,
                        )
                        .is_some()
                    {
                        return (Some(ptb_bytes), harvested_traces.len());
                    }
                    if fallback_non_bcs.is_none() {
                        fallback_non_bcs = Some(ptb_bytes);
                    }
                }
            }
        }
    }
    if let Some(fb) = fallback_non_bcs {
        return (Some(fb), harvested_traces.len());
    }

    for trace in harvested_traces.iter().rev() {
        if let Ok(raw) = serde_json::to_string(trace) {
            if shadow_rust_controller::framework_adapters::validate_harvested_ptb_job_binding(
                &raw,
                expected_binding,
            )
            .is_err()
            {
                continue;
            }
            if is_rejected_mock_or_benign_stdlib_seed(&raw) {
                continue;
            }
            if let Some(ptb_bytes) = ParallaxForkRunner::extract_movy_crash_ptb_bcs(&raw) {
                if !ParallaxForkRunner::is_noop_or_empty_candidate_ptb(Some(&ptb_bytes)) {
                    return (Some(ptb_bytes), harvested_traces.len());
                }
            }
        }
    }

    (None, harvested_traces.len())
}

fn collect_concrete_candidate_ptb_for_target(
    ctx: &shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext,
    expected_binding: &HarvestedPtbJobBinding,
) -> (Option<Vec<u8>>, usize) {
    let harvested_traces =
        VmExecutionBridge::harvest_and_archive_movy_tree_traces(&ctx.target_name);
    let worker_out = VmExecutionBridge::effective_worker_shm_base().join(&ctx.target_name);
    collect_concrete_candidate_ptb_from_dirs(ctx, &worker_out, &harvested_traces, expected_binding)
}

async fn run_adaptive_movy_intake_for_target(
    ctx: &shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext,
    storage_router: &shadow_rust_controller::storage_router::StorageRouter,
) {
    if let Some(denial) = controller_movy_subcommand_blocked_for_role(
        controller_node_role_string().as_deref(),
        MovySubcommand::SuiStaticAnalysis,
    ) {
        println!(
            "[ControllerRoleGuard] adaptive Movy intake skipped for target={}: {}",
            ctx.target_name, denial
        );
        return;
    }
    // PKG-148: the static-analysis output path probe is a blocking filesystem scan;
    // relocate it to the blocking pool (resolved path unchanged).
    let sa_out_resolved = {
        let intake_sa_pkg = ctx.package_path.clone();
        tokio::task::spawn_blocking(move || resolve_static_analysis_output_path(&intake_sa_pkg))
            .await
            .unwrap_or(None)
    };
    if let Some(sa_out) = sa_out_resolved {
        if let Some(parent) = sa_out.parent() {
            let _ = tokio::fs::create_dir_all(parent).await;
        }
    }
    let _ = VmExecutionBridge::run_movy_static_analysis(
        &ctx.package_path,
        shadow_rust_controller::framework_adapters::MovyStaticDetector::all(),
    )
    .await;

    let shm_dir = if storage_router.config.isolated_mode || storage_router.config.ipc_dir.is_some()
    {
        let d = storage_router.effective_ipc_dir();
        let _ = tokio::fs::create_dir_all(&d).await;
        d
    } else if VmExecutionBridge::path_is_dir_async(std::path::Path::new("/dev/shm")).await {
        std::path::PathBuf::from("/dev/shm")
    } else {
        std::env::temp_dir()
    };
    let repo_db = shm_dir.join(format!("movy_repo_info_{}.sqlite3", ctx.target_name));
    let db_url = VmExecutionBridge::format_sqlite_rwc_url(&repo_db);
    if let Ok(rep) =
        VmExecutionBridge::run_movy_analysis_export_repo_info(&ctx.package_path, &db_url).await
    {
        // PKG-148: the repo-db existence probe moved from blocking `Path::exists`
        // to `tokio::fs::try_exists` (same fail-closed semantics).
        if rep.exit_code == 0 && tokio::fs::try_exists(&repo_db).await.unwrap_or(false) {
            let _ = storage_router.ingest_movy_sqlite_to_kuzu(&repo_db);
        }
    }

    // PKG-148: bytecode discovery is a blocking read_dir walk; relocate it to the
    // blocking pool (discovered files unchanged).
    let discovered_mv = {
        let intake_disc_pkg = ctx.package_path.clone();
        tokio::task::spawn_blocking(move || {
            VmExecutionBridge::discover_move_bytecode_files(&intake_disc_pkg)
        })
        .await
        .unwrap_or_default()
    };
    if let Some(first_mv) = discovered_mv.first() {
        let mv_str = first_mv.display().to_string();
        let _ = tokio::fs::create_dir_all(&shm_dir).await;
        let cg_out = shm_dir.join(format!("movy_call_graph_{}.dot", ctx.target_name));
        let tg_out = shm_dir.join(format!("movy_type_graph_{}.dot", ctx.target_name));
        let _ = VmExecutionBridge::run_movy_analysis_call_graph(&mv_str, &cg_out).await;
        let _ = VmExecutionBridge::run_movy_analysis_type_graph(&mv_str, &tg_out).await;
    }

    let (type_edges, sa_findings) =
        ingest_movy_graph_and_static_findings_for_target(ctx, storage_router);
    if type_edges > 0 || sa_findings > 0 {
        println!(
            "[AdaptiveIntake] target={} type_edges={} static_findings={}",
            ctx.target_name, type_edges, sa_findings
        );
    }
}

fn apply_storage_isolation(
    args: &StorageIsolationArgs,
    project: Option<&str>,
) -> shadow_rust_controller::storage_router::StorageRouterConfig {
    let mut cfg = shadow_rust_controller::storage_router::StorageRouterConfig::from_env();
    if let Some(proj) = project {
        cfg.bq_project = proj.to_string();
    }
    if args.isolated {
        cfg.isolated_mode = true;
        cfg.explicit_sophia_override = true;
        cfg.active_mode = shadow_rust_controller::storage_router::DataPlaneMode::LocalKuzuOffline;
        std::env::set_var("SHADOW_ISOLATED", "1");
    }
    if let Some(ref data_dir) = args.data_dir {
        cfg.base_data_dir = data_dir.clone();
        cfg.explicit_sophia_override = true;
        if args.kuzu_db.is_none() {
            cfg.kuzu_db_path = data_dir.join("memory").join("kuzu_db");
        }
        if args.ladybug_db.is_none() {
            std::env::set_var(
                "SHADOW_LADYBUG_DB_PATH",
                data_dir.join("memory").join("ladybug_cpg_v27.lbug"),
            );
        }
        if args.sophia_db.is_none() {
            cfg.sophia_db_path = data_dir.join("memory").join("asi_arch_memory.db");
        }
        if args.cognee_feedback.is_none() {
            cfg.cognee_feedback_path = data_dir.join("memory").join("cognee_feedback.json");
        }
        if args.delta_log.is_none() {
            cfg.sync_delta_log_path = data_dir.join("memory").join("sync_delta_log.jsonl");
        }
        if args.latest_bounties.is_none() {
            cfg.latest_bounties_path = data_dir
                .join("memory")
                .join("latest_verified_bounties.json");
        }
        cfg.graphnosis_gai_path = data_dir.join("memory").join("graphnosis.gai");
    }
    if let Some(ref p) = args.sophia_db {
        cfg.sophia_db_path = p.clone();
        cfg.explicit_sophia_override = true;
    }
    if let Some(ref p) = args.kuzu_db {
        cfg.kuzu_db_path = p.clone();
    }
    if let Some(ref p) = args.ladybug_db {
        std::env::set_var("SHADOW_LADYBUG_DB_PATH", p);
    }
    if let Some(ref p) = args.cognee_feedback {
        cfg.cognee_feedback_path = p.clone();
        cfg.explicit_sophia_override = true;
    }
    if let Some(ref p) = args.delta_log {
        cfg.sync_delta_log_path = p.clone();
    }
    if let Some(ref p) = args.latest_bounties {
        cfg.latest_bounties_path = p.clone();
    }
    if let Some(ref p) = args.ipc_dir {
        cfg.ipc_dir = Some(p.clone());
        std::env::set_var("SHADOW_IPC_DIR", p);
        if cfg.isolated_mode {
            std::env::set_var("SHADOW_WORKER_DIR", p.join("workers"));
        }
    } else if cfg.isolated_mode {
        let isolated_ipc = cfg.base_data_dir.join("memory").join("shadow_ipc");
        std::env::set_var("SHADOW_IPC_DIR", &isolated_ipc);
        std::env::set_var("SHADOW_WORKER_DIR", isolated_ipc.join("workers"));
    }
    if let Some(ref p) = args.telemetry_dir {
        cfg.telemetry_dir = Some(p.clone());
    }
    if args.isolated || args.disable_neo4j {
        cfg.neo4j_http_url = "http://127.0.0.1:1".to_string();
        cfg.neo4j_bolt_url = "bolt://127.0.0.1:1".to_string();
    }
    if args.disable_bq {
        std::env::set_var("SHADOW_DISABLE_BQ_STREAM", "1");
    }
    cfg
}

fn load_missions_from_file(
    path: &std::path::Path,
) -> Result<Vec<shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D>, String> {
    use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;

    let raw = std::fs::read_to_string(path).map_err(|e| e.to_string())?;
    let val: serde_json::Value = serde_json::from_str(&raw).map_err(|e| e.to_string())?;
    let arr = val
        .as_array()
        .or_else(|| val.get("missions").and_then(|v| v.as_array()))
        .ok_or_else(|| {
            "missions file must be a JSON array or {\"missions\": [...] }".to_string()
        })?;

    let mut out = Vec::with_capacity(arr.len());
    for (idx, item) in arr.iter().enumerate() {
        if let Ok(full_seed) = serde_json::from_value::<ConcreteExecutionSeed4D>(item.clone()) {
            out.push(full_seed);
            continue;
        }
        let proto = item
            .get("target_protocol")
            .and_then(|v| v.as_str())
            .ok_or_else(|| format!("mission[{}] missing target_protocol", idx))?;
        let module = item
            .get("target_module")
            .and_then(|v| v.as_str())
            .ok_or_else(|| format!("mission[{}] missing target_module", idx))?;
        let func = item
            .get("target_function")
            .and_then(|v| v.as_str())
            .ok_or_else(|| format!("mission[{}] missing target_function", idx))?;
        let digest = item
            .get("package_digest")
            .and_then(|v| v.as_str())
            .unwrap_or("0x0");
        let checkpoint = item
            .get("checkpoint")
            .and_then(|v| v.as_u64())
            .unwrap_or(339_738_000);
        let triple_id = item
            .get("defect_triple_id")
            .and_then(|v| v.as_u64())
            .unwrap_or(idx as u64) as usize;
        let eval_id = item
            .get("eval_space_id")
            .and_then(|v| v.as_u64())
            .unwrap_or(idx as u64) as usize;
        let mut seed = ConcreteExecutionSeed4D::new_canonical(
            proto, module, func, digest, checkpoint, triple_id, eval_id,
        );
        if let Some(tv) = item.get("target_version").and_then(|v| v.as_str()) {
            if !tv.trim().is_empty() {
                seed.target_version = tv.trim().to_string();
            }
        }
        if let Some(ctx) = item.get("integration_context").and_then(|v| v.as_str()) {
            if !ctx.trim().is_empty() {
                seed.integration_context = ctx.trim().to_string();
            }
        }
        out.push(seed);
    }
    Ok(out)
}

/// Loads daemon/audit missions: fails closed if an explicit `--missions-file` is empty,
/// and applies the canonical Cetus fallback ONLY when loading implicitly from workspace/5-memory ring.
pub fn load_daemon_missions(
    missions_file: Option<&std::path::Path>,
    root_dir: &std::path::Path,
) -> Result<Vec<shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D>, String> {
    use shadow_rust_controller::search_space_4d::{
        load_dynamic_5memory_ring_missions, ConcreteExecutionSeed4D,
    };

    if let Some(mf) = missions_file {
        let loaded = load_missions_from_file(mf)
            .map_err(|e| format!("Invalid --missions-file {}: {}", mf.display(), e))?;
        if loaded.is_empty() {
            return Err(format!(
                "Explicit --missions-file {} yielded 0 missions (refusing silent Cetus fallback)",
                mf.display()
            ));
        }
        Ok(loaded)
    } else {
        let mut missions = load_dynamic_5memory_ring_missions(root_dir, 796);
        if missions.is_empty() {
            missions.push(ConcreteExecutionSeed4D::new_canonical(
                "Cetus",
                "pool",
                "swap",
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                339738000,
                0,
                0,
            ));
        }
        Ok(missions)
    }
}

fn measure_dir_bytes(dir: &std::path::Path) -> u64 {
    if !dir.is_dir() {
        return 0;
    }
    let mut total = 0u64;
    let Ok(entries) = std::fs::read_dir(dir) else {
        return 0;
    };
    for entry in entries.flatten() {
        let p = entry.path();
        if p.is_file() {
            total = total.saturating_add(p.metadata().map(|m| m.len()).unwrap_or(0));
        } else if p.is_dir() {
            total = total.saturating_add(measure_dir_bytes(&p));
        }
    }
    total
}

fn map_protocol_to_flash_venue(protocol: &str) -> Option<movy_adapter_flash::FlashVenue> {
    let p = protocol.trim().to_ascii_lowercase();
    if p.contains("cetus") {
        Some(movy_adapter_flash::FlashVenue::Cetus)
    } else if p.contains("nemo") {
        Some(movy_adapter_flash::FlashVenue::Nemo)
    } else if p.contains("deepbook") {
        Some(movy_adapter_flash::FlashVenue::DeepBook)
    } else if p.contains("scallop") {
        Some(movy_adapter_flash::FlashVenue::Scallop)
    } else if p.contains("navi") {
        Some(movy_adapter_flash::FlashVenue::Navi)
    } else {
        None
    }
}

#[derive(Debug, Default)]
struct GateASharedObjectSummary {
    validated_count: usize,
    rejected_count: usize,
    objects_json_path: Option<std::path::PathBuf>,
    checkpoint_descriptor: Option<shadow_evidence_store::ZeroCopyCheckpointDescriptor>,
}

fn validate_and_stage_gate_a_objects(
    protocol: &str,
    target_name: &str,
    ipc_dir: &std::path::Path,
) -> GateASharedObjectSummary {
    validate_and_stage_gate_a_objects_with_dir(
        protocol,
        target_name,
        ipc_dir,
        &resolve_gate_a_shared_objects_dir(),
        true,
    )
}

/// `/dev/shm` hot copy first, then the central Azure-first checkpoint resolver; the DOF
/// harvester alone only knows the legacy GCP SSD path and left Gate-A at `validated=0` on Azure.
fn resolve_gate_a_shared_objects_dir() -> std::path::PathBuf {
    let shm = std::path::Path::new(movy_adapter_dof::CHECKPOINT_FULL_SHM).join("shared_objects");
    if shm.is_dir() {
        return shm;
    }
    shadow_rust_controller::storage_router::resolve_shadow_checkpoint_root().join("shared_objects")
}

fn validate_and_stage_gate_a_objects_with_dir(
    protocol: &str,
    target_name: &str,
    ipc_dir: &std::path::Path,
    so_dir: &std::path::Path,
    allow_global_snapshots: bool,
) -> GateASharedObjectSummary {
    use shadow_rust_controller::framework_adapters::UnifiedFrameworkController;

    let mut summary = GateASharedObjectSummary::default();
    let proto_lc = protocol.trim().to_ascii_lowercase();
    let target_lc = target_name.trim().to_ascii_lowercase();

    let mut matched_ids: Vec<&str> = UnifiedFrameworkController::verified_mainnet_shared_objects()
        .iter()
        .filter(|(label, _)| {
            let l = label.to_ascii_lowercase();
            (!proto_lc.is_empty()
                && (l.contains(&proto_lc) || proto_lc.contains(l.split('_').next().unwrap_or(""))))
                || (!target_lc.is_empty() && l.contains(target_lc.split('_').next().unwrap_or("")))
                || l == "sui_clock"
        })
        .map(|(_, id)| *id)
        .collect();
    if matched_ids.is_empty() {
        matched_ids.push("0x0000000000000000000000000000000000000000000000000000000000000006");
    }

    let mut local_checkpoint_objs: std::collections::HashMap<String, (u64, u64, String)> =
        std::collections::HashMap::new();

    let mut insert_obj_val = |val: &serde_json::Value, fallback_key: Option<&str>| {
        let addr = fallback_key.map(|k| k.to_string()).or_else(|| {
            val.get("address")
                .or_else(|| val.get("objectId"))
                .or_else(|| val.get("object_id"))
                .and_then(|v| v.as_str())
                .map(|s| s.to_string())
        });
        let Some(raw_addr) = addr else {
            return;
        };
        let norm_addr = format!(
            "0x{}",
            raw_addr
                .trim()
                .trim_start_matches("0x")
                .to_ascii_lowercase()
        );
        let Some(ver) = val.get("version").and_then(|v| v.as_u64()).or_else(|| {
            val.get("version")
                .and_then(|v| v.as_str())
                .and_then(|s| s.parse::<u64>().ok())
        }) else {
            return;
        };
        let init_ver = val
            .get("initialSharedVersion")
            .or_else(|| val.get("initial_shared_version"))
            .or_else(|| {
                val.get("owner")
                    .and_then(|o| o.get("Shared"))
                    .and_then(|s| s.get("initial_shared_version"))
            })
            .and_then(|v| v.as_u64())
            .or_else(|| {
                val.get("initialSharedVersion")
                    .or_else(|| val.get("initial_shared_version"))
                    .and_then(|v| v.as_str())
                    .and_then(|s| s.parse::<u64>().ok())
            })
            .unwrap_or(ver);
        let ty = val
            .get("asMoveObject")
            .and_then(|m| m.get("contents"))
            .and_then(|c| c.get("type"))
            .and_then(|t| t.get("repr"))
            .and_then(|r| r.as_str())
            .or_else(|| val.get("type_tag").and_then(|t| t.as_str()))
            .or_else(|| val.get("type").and_then(|t| t.as_str()))
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(|s| s.to_string())
            .unwrap_or_else(|| "0x2::object::SharedObject".to_string());
        local_checkpoint_objs.insert(norm_addr, (ver, init_ver, ty));
    };

    let mut ingest_json_value = |root: &serde_json::Value| {
        if let Some(arr) = root
            .as_array()
            .or_else(|| root.get("objects").and_then(|o| o.as_array()))
            .or_else(|| root.get("data").and_then(|d| d.as_array()))
        {
            for item in arr {
                insert_obj_val(item, None);
            }
        } else if let Some(map) = root.as_object() {
            if root.get("address").is_some()
                || root.get("objectId").is_some()
                || root.get("object_id").is_some()
            {
                insert_obj_val(root, None);
            } else {
                for (k, v) in map {
                    if v.is_object() {
                        insert_obj_val(v, Some(k));
                    }
                }
            }
        }
    };

    if so_dir.is_dir() {
        if let Ok(entries) = std::fs::read_dir(so_dir) {
            for entry in entries.flatten().take(256) {
                let p = entry.path();
                if p.extension().and_then(|e| e.to_str()) != Some("json") {
                    continue;
                }
                if let Ok(raw) = std::fs::read_to_string(&p) {
                    if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                        ingest_json_value(&val);
                    }
                }
            }
        }
    }

    // Explicit directory validation must not silently read production/shared snapshots.
    // The production entry point opts into the legacy fallback explicitly.
    let global_snapshot_candidates = [
        std::path::PathBuf::from("/dev/shm/shadow/hydrated_master_snapshot/objects_snapshot.json"),
        std::path::PathBuf::from("/dev/shm/shadow_ipc/objects_snapshot.json"),
        std::path::PathBuf::from("/srv/shadow/prod/hydrated_master_snapshot/objects_snapshot.json"),
        std::path::PathBuf::from("data/objects_snapshot.json"),
    ];
    for snap_path in std::iter::once(so_dir.join("objects_snapshot.json")).chain(
        global_snapshot_candidates
            .into_iter()
            .filter(|_| allow_global_snapshots),
    ) {
        if snap_path.is_file() {
            if let Ok(raw) = std::fs::read_to_string(snap_path) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                    ingest_json_value(&val);
                }
            }
        }
    }

    let mut builder = movy_adapter_dof::MovyObjectsMappingBuilder::new();
    for obj_id in &matched_ids {
        let norm_id = format!(
            "0x{}",
            obj_id.trim().trim_start_matches("0x").to_ascii_lowercase()
        );
        // Never fabricate `(1, 1, "0x2::object::SharedObject")` when real checkpoint JSON metadata is absent.
        let Some((ver, init_ver, ty)) = local_checkpoint_objs.get(&norm_id).cloned() else {
            continue;
        };
        if builder
            .add_shared_object(&norm_id, ver, init_ver, &ty, "")
            .is_ok()
        {
            summary.validated_count += 1;
        } else {
            summary.rejected_count += 1;
        }
    }
    for (obj_id, (ver, init_ver, ty)) in &local_checkpoint_objs {
        if !builder.objects.contains_key(obj_id) {
            let ty_lc = ty.to_ascii_lowercase();
            let matches_mission = (!proto_lc.is_empty() && ty_lc.contains(&proto_lc))
                || (!target_lc.is_empty() && ty_lc.contains(&target_lc))
                || obj_id.ends_with("6");
            if matches_mission || builder.objects.is_empty() {
                if builder
                    .add_shared_object(obj_id, *ver, *init_ver, ty, "")
                    .is_ok()
                {
                    summary.validated_count += 1;
                }
            }
        }
    }

    if !builder.objects.is_empty() && std::fs::create_dir_all(ipc_dir).is_ok() {
        let dst = ipc_dir.join(format!("movy_objects_{}.json", target_name));
        if let Ok(json) = builder.to_objects_json() {
            if std::fs::write(&dst, json).is_ok() {
                summary.objects_json_path = Some(dst);
            }
        }
    }
    summary.checkpoint_descriptor = Some(NormalizedResult::build_checkpoint_descriptor(
        UnifiedFrameworkController::DEFAULT_MAINNET_CHECKPOINT,
        UnifiedFrameworkController::DEFAULT_MAINNET_EPOCH,
        summary.validated_count,
        local_checkpoint_objs.len(),
    ));
    summary
}

/// Computes a grounded non-zero E1 prior (`0.55..=0.75`) when enqueueing candidates.
fn compute_e1_enqueue_prior(primary_family: &str, has_parallel_dispatch: bool) -> f64 {
    let base = match primary_family.trim().to_ascii_lowercase().as_str() {
        "smt" | "prover" | "parallax" => 0.72,
        "movy" | "fuzz" | "concolic" => 0.68,
        "revela" | "skry" | "knowdit" | "movescanner" => 0.60,
        _ => 0.55,
    };
    if has_parallel_dispatch {
        (base + 0.03_f64).min(0.75)
    } else {
        base
    }
}

/// Computes the honest 2-witness Bayesian posterior (`>= 0.9346` ONLY when
/// `mask.count_ones() >= 2 && non_vac && fork_ok && patched_control_ok`).
fn compute_two_witness_bayesian_posterior(
    prior_conf: f64,
    witness_mask: u64,
    non_vacuous: bool,
    fork_ok: bool,
    patched_control_ok: bool,
) -> f64 {
    let p0 = if prior_conf.is_finite() && prior_conf > 0.0 {
        prior_conf.clamp(0.55, 0.75)
    } else {
        0.55
    };
    let n_fams = witness_mask.count_ones();
    if n_fams < 2 || !non_vacuous || !fork_ok || !patched_control_ok {
        return p0;
    }
    let mut odds = p0 / (1.0 - p0);
    for _ in 1..n_fams {
        odds *= 12.0;
    }
    (odds / (1.0 + odds)).clamp(0.9346, 0.999)
}

/// Returns `true` iff `bytes` begins with the canonical Sui/Move compiled bytecode magic `0xA11CEB0B`.
fn is_valid_move_bytecode_magic(bytes: &[u8]) -> bool {
    bytes.len() >= 4 && bytes[..4] == [0xa1, 0x1c, 0xeb, 0x0b]
}

/// Resolves a real compiled Move `.mv` module matching `target_module` under `pkg_path` or
/// `<data_root>/targets/<proto>` and strictly verifies header `[0xa1, 0x1c, 0xeb, 0x0b]`.
/// Never passes PTB `TransactionData::V1` BCS bytes as Move bytecode.
fn resolve_verified_move_module_bytecode(
    pkg_path: &std::path::Path,
    target_protocol: &str,
    target_module: &str,
    data_root: &std::path::Path,
) -> Option<Vec<u8>> {
    let mod_leaf = target_module
        .rsplit("::")
        .next()
        .unwrap_or(target_module)
        .trim();
    if mod_leaf.is_empty()
        || !mod_leaf
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '_')
    {
        return None;
    }
    let target_filename = format!("{mod_leaf}.mv");
    let proto_lc = target_protocol.trim().to_ascii_lowercase();
    let proto_slug: String = proto_lc
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c } else { '_' })
        .collect();
    let mut roots: Vec<std::path::PathBuf> = vec![pkg_path.to_path_buf()];
    if !proto_lc.is_empty() {
        roots.push(data_root.join("targets").join(&proto_lc));
    }
    if !proto_slug.is_empty() && proto_slug != proto_lc {
        roots.push(data_root.join("targets").join(&proto_slug));
    }

    fn scan_for_mv(dir: &std::path::Path, target_filename: &str, depth: usize) -> Option<Vec<u8>> {
        if depth > 6 || !dir.is_dir() {
            return None;
        }
        let entries = std::fs::read_dir(dir).ok()?;
        for entry in entries.flatten() {
            let path = entry.path();
            let name = entry.file_name();
            let name_str = name.to_string_lossy();
            if path.is_file() && name_str == target_filename {
                if let Ok(bytes) = std::fs::read(&path) {
                    if is_valid_move_bytecode_magic(&bytes) {
                        return Some(bytes);
                    }
                }
            } else if path.is_dir()
                && !matches!(name_str.as_ref(), ".git" | "target" | "node_modules")
            {
                if let Some(found) = scan_for_mv(&path, target_filename, depth + 1) {
                    return Some(found);
                }
            }
        }
        None
    }

    for root in roots {
        if !root.is_dir() {
            continue;
        }
        let build_dir = root.join("build");
        if build_dir.is_dir() {
            if let Ok(pkgs) = std::fs::read_dir(&build_dir) {
                for pkg_entry in pkgs.flatten() {
                    let direct_mv = pkg_entry
                        .path()
                        .join("bytecode_modules")
                        .join(&target_filename);
                    if direct_mv.is_file() {
                        if let Ok(bytes) = std::fs::read(&direct_mv) {
                            if is_valid_move_bytecode_magic(&bytes) {
                                return Some(bytes);
                            }
                        }
                    }
                }
            }
        }
        if let Some(found) = scan_for_mv(&root, &target_filename, 0) {
            return Some(found);
        }
    }
    None
}

#[cfg(test)]
mod candidate_input_tests {
    use super::{
        classify_sui_prover_execution, collect_sat_magic_numbers, compute_dynamic_extraction_usd,
        extract_measured_execution_metrics, normalize_witness_tool_and_family, parse_bounties_json,
        select_next_adaptive_mission_idx, verify_causal_witness_match, FormalVerdict,
    };
    use shadow_rust_controller::framework_adapters::HarvestedPtbJobBinding;
    use shadow_rust_controller::scheduler::ToolArm;
    use shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext;

    #[test]
    fn test_pkg74_normalize_witness_tool_and_family() {
        assert_eq!(
            normalize_witness_tool_and_family("Knowdit_Semantics"),
            ("Knowdit", "semantics")
        );
        assert_eq!(
            normalize_witness_tool_and_family("knowdit_semantics"),
            ("Knowdit", "semantics")
        );
        assert_eq!(
            normalize_witness_tool_and_family("Knowdit"),
            ("Knowdit", "semantics")
        );
        assert_eq!(
            normalize_witness_tool_and_family("knowdit"),
            ("Knowdit", "semantics")
        );
        assert_eq!(
            normalize_witness_tool_and_family("Knowdit_Suffix"),
            ("Knowdit", "semantics")
        );
        assert_eq!(
            normalize_witness_tool_and_family("belobog"),
            ("Movy", "fuzzer")
        );
        assert_eq!(
            normalize_witness_tool_and_family("belobog_concolic"),
            ("Movy", "fuzzer")
        );
        assert_eq!(
            normalize_witness_tool_and_family("Movy_Fuzzer"),
            ("Movy", "fuzzer")
        );
        assert_eq!(
            normalize_witness_tool_and_family("Z3_cvc5_SMT"),
            ("Z3", "smt")
        );
        assert_eq!(
            normalize_witness_tool_and_family("NonExistentTool"),
            ("Unknown", "unknown")
        );
    }

    #[test]
    fn legacy_bounty_input_cannot_fabricate_confirmation() {
        let input = r#"{"bounties":[{"finding_id":"synthetic","candidate_property_spec":{"property_id":"p","primary_tool":"movy","secondary_tool":"cvc5","p_bounty_score":0.95}}]}"#;
        assert!(parse_bounties_json(input).is_err());
    }

    #[test]
    fn normalized_inputs_keep_their_unconfirmed_status() {
        use shadow_rust_controller::result_schema::{ExecutionStatus, NormalizedResult};

        let result = NormalizedResult::default();
        let serialized = serde_json::to_string(&vec![result]).unwrap();
        let parsed = parse_bounties_json(&serialized).unwrap();
        assert_eq!(parsed.len(), 1);
        assert_eq!(parsed[0].execution_status, ExecutionStatus::Unknown);
        assert!(!parsed[0].reproduced_on_fork);
        assert!(!parsed[0].capability_authorization_valid);
        assert!(!parsed[0].formal_invariant_violated);
    }

    #[test]
    fn causal_witness_match_rejects_cvlm_verified_only_and_cross_module_traces() {
        assert!(!verify_causal_witness_match(
            "cetus",
            "pool",
            "swap",
            r#"{"status": "VERIFIED_SPECS", "target": "cetus::pool::swap"}"#,
            "Certora_cvlm"
        ));
        assert!(verify_causal_witness_match(
            "cetus",
            "pool",
            "swap",
            r#"{"status": "VIOLATED", "counterexample": "cetus::pool::swap balance drained"}"#,
            "Certora_cvlm"
        ));
        assert!(!verify_causal_witness_match(
            "cetus",
            "pool",
            "swap",
            "├─ suilend::lending::borrow INVERSION_SUCCESS",
            "Movy_Concolic"
        ));
        assert!(verify_causal_witness_match(
            "cetus",
            "pool",
            "swap",
            "├─ 0x1eab::pool::swap INVERSION_SUCCESS",
            "Movy_Concolic"
        ));
        assert!(!verify_causal_witness_match(
            "cetus",
            "pool",
            "swap",
            r#"{"module_id":"cetus::pool::swap","verification_passed":false,"counterexample_trace":"sat\n(model (define-fun x () Int 1))","spec_name":"s","prover_backend":"z3","z3_resource_units":0,"duration_ms":1,"timestamp":"test"}"#,
            "Z3_cvc5_SMT"
        ));
        assert!(!verify_causal_witness_match(
            "cetus",
            "pool",
            "swap",
            r#"{"module_id":"cetus::pool::swap","verification_passed":true,"counterexample_trace":null,"z3_resource_units":0,"duration_ms":1,"timestamp":"test"}"#,
            "Z3_cvc5_SMT"
        ));
    }

    #[test]
    fn dynamic_extraction_usd_never_returns_hardcoded_250_fallback() {
        let (zero_usd, zero_fork) = compute_dynamic_extraction_usd("", "", None, 2.0);
        assert_eq!(zero_usd, 0.0);
        assert!(!zero_fork);

        let mut report = shadow_rust_controller::parallax_fork::ParallaxReplayReport {
            mission_id: "MISSION-TEST".to_string(),
            fork_snapshot_sha256: "deadbeef".to_string(),
            checkpoints_replayed: 2,
            protocols_evaluated: vec!["cetus".to_string()],
            oracles_evaluated: vec!["Pyth".to_string()],
            simulated_oracle_lag_ms: 0,
            total_anomalous_extraction_usd: 420.5,
            observations: Vec::new(),
            reproduced_on_fork: true,
            temporal_window: "intra_ptb".to_string(),
            status: "REPRODUCED".to_string(),
            grpc_streaming_active: true,
            grpc_endpoint_used: "http://127.0.0.1:9002".to_string(),
            timestamp: "2026-11-16T00:00:00Z".to_string(),
        };
        let (par_usd, par_fork) = compute_dynamic_extraction_usd("", "", Some(&report), 2.0);
        assert!((par_usd - 420.5).abs() < 1e-6);
        assert!(par_fork);

        report.total_anomalous_extraction_usd = 0.0;
        let (trace_usd, trace_fork) =
            compute_dynamic_extraction_usd("trace delta_mist=75000000000", "", Some(&report), 2.0);
        assert!(trace_fork);
        assert!((trace_usd - 149.99).abs() < 0.05);
    }

    #[test]
    fn test_f3_classify_sui_prover_execution_and_measured_metrics() {
        // 1. Standalone model spec counterexample must preserve raw exit code (1), set CounterexampleFound,
        //    and keep production witness_present == false
        let (rc_model, verd_model, wit_model, _, prov_model) = classify_sui_prover_execution(
            1,
            "[SPEC_PROVENANCE=MODEL_SPEC_BOUND_TO_TARGET_DIGEST]\n❌ falsify_shift_overflow\nerror: prover::ensures_does_not_hold",
            "",
        );
        assert_eq!(
            rc_model, 1,
            "raw process exit code must never be coerced to 0"
        );
        assert_eq!(verd_model, FormalVerdict::CounterexampleFound);
        assert!(
            !wit_model,
            "standalone model spec must not set production witness_present=true"
        );
        assert_eq!(prov_model, "MODEL_SPEC_BOUND_TO_TARGET_DIGEST");

        // 2. Target-bound companion spec counterexample sets witness_present == true while preserving exit_code == 1
        let (rc_target, verd_target, wit_target, _, prov_target) = classify_sui_prover_execution(
            1,
            "[SPEC_PROVENANCE=TARGET_BOUND_COMPANION_SPEC]\n❌ cetus_clmm_specs::pool\nerror: prover::ensures_does_not_hold",
            "",
        );
        assert_eq!(rc_target, 1);
        assert_eq!(verd_target, FormalVerdict::CounterexampleFound);
        assert!(wit_target);
        assert_eq!(prov_target, "TARGET_BOUND_COMPANION_SPEC");

        // 3. Build/compiler/EXDEV lock error must be classified as ToolError, never CounterexampleFound
        let (rc_err, verd_err, wit_err, _, _) = classify_sui_prover_execution(
            1,
            "",
            "Failed to build Move modules: Unbound module '0xdead::missing'",
        );
        assert_eq!(rc_err, 1);
        assert_eq!(verd_err, FormalVerdict::ToolError);
        assert!(!wit_err);

        let (rc_exdev, verd_exdev, wit_exdev, _, _) = classify_sui_prover_execution(
            1,
            "Committing lock file\nCaused by:\n 0: failed to persist temporary file: Invalid cross-device link (os error 18)",
            "",
        );
        assert_eq!(rc_exdev, 1);
        assert_eq!(verd_exdev, FormalVerdict::ToolError);
        assert!(!wit_exdev);

        // 3b. Real sui-prover space-delimited ensures failure triggers CounterexampleFound
        let (rc_real_ce, verd_real_ce, _, _, _) = classify_sui_prover_execution(
            1,
            "[SPEC_PROVENANCE=MODEL_SPEC_BOUND_TO_TARGET_DIGEST]\nerror: prover::ensures does not hold\nexiting with verification errors",
            "",
        );
        assert_eq!(rc_real_ce, 1);
        assert_eq!(verd_real_ce, FormalVerdict::CounterexampleFound);

        // Zero verified targets or vacuous requirements cannot become a Verified proof.
        let (_, empty_verdict, empty_witness, _, _) = classify_sui_prover_execution(
            0,
            "verification successful\nNo specifications found",
            "",
        );
        assert_eq!(empty_verdict, FormalVerdict::ToolError);
        assert!(!empty_witness);
        let (_, vacuous_verdict, _, _, _) = classify_sui_prover_execution(
            0,
            "verification successful\nverified_targets: 1\nvacuous requires",
            "",
        );
        assert_eq!(vacuous_verdict, FormalVerdict::ToolError);

        // 4. Measured metrics must read real eval.json and return 0.0/0 when no coverage artifact exists
        let tmp_snap =
            std::env::temp_dir().join(format!("shadow_f3_eval_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp_snap);
        std::fs::create_dir_all(&tmp_snap).unwrap();
        std::fs::write(
            tmp_snap.join("eval.json"),
            r#"{"executions_total": 420, "coverage_hits": 125, "instructions_sum": 98400, "abort_seeds": 12}"#,
        )
        .unwrap();

        let ctx = ResolvedTargetContext {
            target_name: "cetus_clmm_test_isolated".to_string(),
            package_path: tmp_snap.clone(),
            snapshot_dir: Some(tmp_snap.clone()),
            env_bin_path: None,
            fuzz_meta_path: None,
            seed_path: None,
            parallax_rpc: "http://127.0.0.1:9002".to_string(),
            checkpoint: 339738000,
        };
        let movy_metrics =
            extract_measured_execution_metrics(ToolArm::MovyFuzzer, &ctx, "some multi\nline\nlog");
        assert_eq!(movy_metrics.paths_explored, 420);
        assert_eq!(movy_metrics.coverage_hits, 125);
        assert_eq!(movy_metrics.validated_unique_edges, 125);
        assert_eq!(movy_metrics.instructions_executed, 98400);
        assert!((movy_metrics.coverage_estimate - 0.125).abs() < 1e-6);

        // Verify code_fb_edges_hit/total in eval.jsonl is read, validated, and preferred over legacy eval.json
        std::fs::write(
            tmp_snap.join("eval.jsonl"),
            concat!(
                r#"{"instructions_sum":1000,"coverage_hits":0,"code_fb_edges_hit":0,"code_fb_edges_total":16384,"executions_total":50000,"timestamp":1795123000}"#,
                "\n",
                r#"{"instructions_sum":500000,"coverage_hits":142,"code_fb_edges_hit":142,"code_fb_edges_total":16384,"executions_total":713195,"timestamp":1795123400}"#,
                "\n"
            ),
        )
        .unwrap();
        let movy_fb = extract_measured_execution_metrics(ToolArm::MovyFuzzer, &ctx, "");
        assert!(movy_fb.code_fb_valid);
        assert_eq!(movy_fb.code_fb_edges_hit, 142);
        assert_eq!(movy_fb.code_fb_edges_total, 16384);
        assert_eq!(movy_fb.validated_unique_edges, 142);
        assert_eq!(movy_fb.paths_explored, 713195);
        assert_ne!(movy_fb.validated_unique_edges, movy_fb.paths_explored);

        // Verify live-style eval.json with huge executions_total and coverage_hits=0 produces validated_unique_edges=0
        let _ = std::fs::remove_file(tmp_snap.join("eval.jsonl"));
        std::fs::write(
            tmp_snap.join("eval.json"),
            r#"{"instructions_sum":104013354,"coverage_hits":0,"executions_total":713195,"seeds_counts":315,"abort_seeds":711574,"timestamp":1795123500}"#,
        )
        .unwrap();
        let movy_zero_cov = extract_measured_execution_metrics(ToolArm::MovyFuzzer, &ctx, "");
        assert_eq!(movy_zero_cov.paths_explored, 713195);
        assert_eq!(movy_zero_cov.validated_unique_edges, 0);

        let prover_metrics = extract_measured_execution_metrics(
            ToolArm::SuiMoveProver,
            &ctx,
            "✅ spec_1\n❌ spec_2\ninfo line\ninfo line 2",
        );
        assert_eq!(
            prover_metrics.paths_explored, 2,
            "must count verified specs, not total output lines"
        );
        assert_eq!(
            prover_metrics.coverage_estimate, 0.0,
            "must never return fixed 0.85/0.30 coverage proxy"
        );

        let _ = std::fs::remove_dir_all(&tmp_snap);
    }

    #[test]
    fn adaptive_mission_selector_rotates_beyond_32_skipped_without_tier1_fallback_loop() {
        use sha2::Digest;
        use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
        use shadow_rust_controller::storage_router::PersistedFeedbackState;

        let mut missions = Vec::new();
        for i in 0..48usize {
            missions.push(ConcreteExecutionSeed4D::new_canonical(
                "Cetus",
                "pool",
                &format!("swap_fn_{}", i),
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                341905794,
                i,
                i * 30,
            ));
        }

        let tier1: Vec<usize> = (0..40).collect();
        let tier2: Vec<usize> = (40..48).collect();
        let mut fb = PersistedFeedbackState::default();
        // Negative-cache ALL 40 Tier1 missions (> former scan_limit = 32!).
        for idx in &tier1 {
            let s = &missions[*idx];
            let topo = format!(
                "{}::{}::{}:DT_{:04}",
                s.target_protocol, s.target_module, s.target_function, s.defect_triple_id
            );
            let mut hasher = sha2::Sha256::new();
            hasher.update(topo.as_bytes());
            let hex = format!("{:x}", hasher.finalize());
            fb.refuted_topologies.insert(hex.clone());
            fb.refuted_topology_digests
                .insert(hex, s.package_digest.clone());
        }

        let ordered = vec![
            ("Tier1_SameChannel", tier1.as_slice()),
            ("Tier2_CausalChain", tier2.as_slice()),
        ];
        let visits = std::collections::HashMap::new();
        let sel = select_next_adaptive_mission_idx(
            &missions,
            &ordered,
            14,
            Some(0),
            false,
            &fb,
            &visits,
            &[],
        );
        assert!(
            sel.mission_idx >= 40,
            "selector must advance beyond 32+ skipped Tier1 items into Tier2 instead of looping to index 0 (got {})",
            sel.mission_idx
        );
        assert_eq!(sel.sophia_skipped, 40);
    }

    #[test]
    fn collect_sat_magic_numbers_reads_witness_json_and_sat_bcs_seed_files() {
        use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;

        let dir =
            std::env::temp_dir().join(format!("shadow_sat_magic_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();

        std::fs::write(
            dir.join("solver_witnesses.json"),
            r#"[
                {"grounded":true,"provenance":"BYTECODE_GROUNDED_SMT2","target":"cetus_clmm","witness_u64":[424242, 999999],"witness_hex":["0xdeadbeef"]},
                {"grounded":false,"provenance":"MODEL_TEMPLATE_UNGROUNDED","target":"cetus_clmm","witness_u64":[7777777]},
                {"grounded":false,"provenance":"BYTECODE_GROUNDED_SMT2","target":"cetus_clmm","witness_u64":[2222222]},
                {"grounded":true,"provenance":"BYTECODE_GROUNDED_SMT2","target":"cetus_clmm","package_digest":"0xdeadbeef","witness_u64":[3333333]},
                {"grounded":true,"provenance":"BYTECODE_GROUNDED_SMT2","target":"cetus_clmm","target_function":"liquidate","witness_u64":[4444444]},
                {"grounded":true,"provenance":"BYTECODE_GROUNDED_SMT2","target":"unrelated_target","witness_u64":[5555555]}
            ]"#,
        )
        .unwrap();
        std::fs::write(
            dir.join("sat_bcs_seed_01.json"),
            r#"{"grounded":true,"provenance":"BYTECODE_GROUNDED_SMT2","target":"cetus_clmm","magic_numbers":["13371337"]}"#,
        )
        .unwrap();

        let seed = ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "pool",
            "swap",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            341905794,
            0,
            0,
        );
        let magics = collect_sat_magic_numbers(&seed, "cetus_clmm", &dir);
        assert!(magics.contains(&"424242".to_string()));
        assert!(magics.contains(&"0xdeadbeef".to_string()));
        assert!(magics.contains(&"13371337".to_string()));
        assert!(
            !magics.contains(&"7777777".to_string()),
            "ungrounded template witness must be ignored"
        );
        for unrelated in ["2222222", "3333333", "4444444", "5555555"] {
            assert!(
                !magics.contains(&unrelated.to_string()),
                "unrelated or ungrounded witness {unrelated} must be ignored"
            );
        }

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn movy_cli_privilege_selector_normalizes_and_drops_malformed_entries() {
        use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

        assert_eq!(
            VmExecutionBridge::normalize_movy_cli_privilege_selector(
                "pool::swap",
                Some("0x1eab"),
                850
            ),
            Some("0x1eab::pool::swap/850".to_string())
        );
        assert_eq!(
            VmExecutionBridge::normalize_movy_cli_privilege_selector("swap", Some("0x1eab"), 850),
            None
        );
        assert_eq!(
            VmExecutionBridge::normalize_movy_cli_privilege_selector(
                "cetus_clmm::pool::swap/1000",
                None,
                500
            ),
            Some("cetus_clmm::pool::swap/1000".to_string())
        );
        assert_eq!(
            VmExecutionBridge::normalize_movy_cli_privilege_selector(
                "pool::swap",
                Some("0xaftermath_mainnet"),
                850
            ),
            None
        );
        assert_eq!(
            VmExecutionBridge::normalize_movy_cli_privilege_selector(
                "pool::swap",
                Some("aftermath"),
                850
            ),
            Some("aftermath::pool::swap/850".to_string())
        );
    }

    #[test]
    fn flash_venue_and_gate_a_and_storage_isolation_consume_real_mission_inputs() {
        use super::{
            apply_storage_isolation, load_missions_from_file, map_protocol_to_flash_venue,
            validate_and_stage_gate_a_objects_with_dir, StorageIsolationArgs,
        };
        use movy_adapter_flash::FlashVenue;

        assert_eq!(
            map_protocol_to_flash_venue("Cetus"),
            Some(FlashVenue::Cetus)
        );
        assert_eq!(
            map_protocol_to_flash_venue("DeepBook_v3"),
            Some(FlashVenue::DeepBook)
        );
        assert_eq!(
            map_protocol_to_flash_venue("NAVI_Prime"),
            Some(FlashVenue::Navi)
        );
        assert_eq!(
            map_protocol_to_flash_venue("Scallop"),
            Some(FlashVenue::Scallop)
        );
        assert_eq!(map_protocol_to_flash_venue("Nemo"), Some(FlashVenue::Nemo));
        assert_eq!(map_protocol_to_flash_venue("Suilend"), None);
        assert_eq!(map_protocol_to_flash_venue("shadow_canary_pkg"), None);

        let dir = std::env::temp_dir().join(format!("shadow_main_iso_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();

        let args = StorageIsolationArgs {
            data_dir: Some(dir.join("data")),
            sophia_db: Some(dir.join("custom_sophia.db")),
            cognee_feedback: Some(dir.join("custom_cognee.json")),
            ipc_dir: Some(dir.join("ipc")),
            telemetry_dir: Some(dir.join("telem")),
            isolated: false,
            disable_neo4j: true,
            ..Default::default()
        };
        let cfg = apply_storage_isolation(&args, Some("shadow-test-proj"));
        assert!(cfg.explicit_sophia_override);
        assert_eq!(cfg.sophia_db_path, dir.join("custom_sophia.db"));
        assert_eq!(cfg.cognee_feedback_path, dir.join("custom_cognee.json"));
        assert_eq!(cfg.ipc_dir.as_deref(), Some(dir.join("ipc").as_path()));
        assert_eq!(
            cfg.telemetry_dir.as_deref(),
            Some(dir.join("telem").as_path())
        );

        // Missing checkpoint dir must NOT fabricate (1, 1, "0x2::object::SharedObject")
        let empty_gate_a = validate_and_stage_gate_a_objects_with_dir(
            "Cetus",
            "cetus_clmm",
            &dir.join("ipc"),
            &dir.join("missing_shared_objects"),
            false,
        );
        assert_eq!(empty_gate_a.validated_count, 0);
        assert!(empty_gate_a.objects_json_path.is_none());

        // Real checkpoint JSON object stages cleanly through Gate-A
        let so_dir = dir.join("shared_objects");
        std::fs::create_dir_all(&so_dir).unwrap();
        std::fs::write(
            so_dir.join("cetus_global_config.json"),
            r#"{"address":"0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f","version":341905794,"initialSharedVersion":1574190,"asMoveObject":{"contents":{"type":{"repr":"0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::config::GlobalConfig"}}}}"#,
        )
        .unwrap();
        let gate_a = validate_and_stage_gate_a_objects_with_dir(
            "Cetus",
            "cetus_clmm",
            &dir.join("ipc"),
            &so_dir,
            false,
        );
        assert_eq!(gate_a.validated_count, 1);
        assert_eq!(gate_a.rejected_count, 0);
        assert!(gate_a
            .objects_json_path
            .as_ref()
            .is_some_and(|p| p.is_file()));

        // Hydrated objects_snapshot.json stages cleanly through Gate-A
        let snap_dir = dir.join("snapshot_test");
        std::fs::create_dir_all(&snap_dir).unwrap();
        std::fs::write(
            snap_dir.join("objects_snapshot.json"),
            r#"{"0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f":{"version":341905794,"initial_shared_version":1574190,"type_tag":"0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::config::GlobalConfig"}}"#,
        )
        .unwrap();
        let snap_gate_a = validate_and_stage_gate_a_objects_with_dir(
            "Cetus",
            "cetus_clmm",
            &dir.join("ipc"),
            &snap_dir,
            false,
        );
        assert_eq!(snap_gate_a.validated_count, 1);
        assert_eq!(snap_gate_a.rejected_count, 0);
        assert!(snap_gate_a
            .objects_json_path
            .as_ref()
            .is_some_and(|p| p.is_file()));

        let mpath = dir.join("missions.json");
        std::fs::write(
            &mpath,
            r#"[{"target_protocol":"Suilend","target_module":"isolated_markets","target_function":"vulnerable_update_reserve_limit","package_digest":"0x1111","checkpoint":341905794}]"#,
        )
        .unwrap();
        let missions = load_missions_from_file(&mpath).unwrap();
        assert_eq!(missions.len(), 1);
        assert_eq!(missions[0].target_protocol, "Suilend");
        assert_eq!(
            missions[0].target_function,
            "vulnerable_update_reserve_limit"
        );

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_v03_override_and_ungrounded_smt_and_movescanner_strictness() {
        use super::{
            find_fresh_matching_movy_crash_summary, is_ungrounded_free_var_smt,
            movescanner_has_pattern_finding, should_override_context_with_cli_package,
            should_override_context_with_cli_package_for_seed, verify_causal_witness_match,
            DEFAULT_DAEMON_PACKAGE,
        };

        assert!(!should_override_context_with_cli_package(
            DEFAULT_DAEMON_PACKAGE,
            false,
            false,
            true
        ));
        assert!(should_override_context_with_cli_package(
            DEFAULT_DAEMON_PACKAGE,
            true,
            false,
            true
        ));
        assert!(!should_override_context_with_cli_package(
            DEFAULT_DAEMON_PACKAGE,
            true,
            true,
            true
        ));
        assert!(should_override_context_with_cli_package(
            "/tmp/custom_suilend_pkg",
            true,
            true,
            true
        ));
        // Non-isolated --missions-file: never overwrite Suilend mission with mismatched Cetus package (execution pkg == feedback identity)
        assert!(!should_override_context_with_cli_package_for_seed(
            "/tmp/custom_cetus_pkg",
            false,
            true,
            true,
            "cetus_clmm",
            "Suilend"
        ));
        assert!(should_override_context_with_cli_package_for_seed(
            "/tmp/custom_suilend_pkg",
            false,
            true,
            true,
            "suilend",
            "Suilend"
        ));

        let bare_free_vars = "(set-logic QF_BV)\n(declare-fun pre_balance () (_ BitVec 256))\n(declare-fun post_balance () (_ BitVec 256))\n(assert (bvult post_balance pre_balance))\n(check-sat)\n";
        assert!(is_ungrounded_free_var_smt(bare_free_vars));
        assert!(
            shadow_rust_controller::generated_invariants::is_ungrounded_free_var_smt(
                bare_free_vars
            )
        );
        assert!(!verify_causal_witness_match(
            "Cetus",
            "pool",
            "swap",
            "[UNGROUNDED_FREE_VAR_TEMPLATE] sat (model)",
            "Z3_cvc5_SMT"
        ));

        // Legacy [CONCRETE_TARGET_SMT2] without [BYTECODE_GROUNDED_SMT2] must now be rejected!
        let legacy_concrete = ";; [CONCRETE_TARGET_SMT2]\n(set-logic QF_BV)\n(declare-const pre_val (_ BitVec 256))\n(declare-const post_val (_ BitVec 256))\n(assert (bvult post_val pre_val))\n(check-sat)\n";
        assert!(is_ungrounded_free_var_smt(legacy_concrete));

        // Genuine [BYTECODE_GROUNDED_SMT2] with concrete transition binding passes!
        let grounded = ";; [BYTECODE_GROUNDED_SMT2]\n(set-logic QF_BV)\n(declare-const pre_val (_ BitVec 256))\n(declare-const post_val (_ BitVec 256))\n(assert (= post_val (bvshl pre_val (_ bv64 256))))\n(assert (bvult post_val pre_val))\n(check-sat)\n";
        assert!(!is_ungrounded_free_var_smt(grounded));

        assert!(!movescanner_has_pattern_finding(
            "status=EligibleMainnet scanned=12"
        ));
        assert!(movescanner_has_pattern_finding(
            "status=EligibleMainnet CAP-01 missing AdminCap"
        ));

        // Structured crash matching: reject loose display substring & wrong package digest, accept structured MoveCall match
        let crash_dir =
            std::env::temp_dir().join(format!("shadow_crash_struct_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&crash_dir);
        std::fs::create_dir_all(&crash_dir).unwrap();
        let start = std::time::SystemTime::now() - std::time::Duration::from_secs(5);
        std::fs::write(
            crash_dir.join("0.json"),
            r#"{"display":"pool swap note","sequence":{"commands":[{"MoveCall":{"package":"0xaaaa1111","module":"unrelated","function":"noop"}}]},"outcome":{"findings":["Oracle"]}}"#,
        )
        .unwrap();
        assert!(find_fresh_matching_movy_crash_summary(
            &[crash_dir.clone()],
            start,
            "0x1eabed72",
            "pool",
            "swap"
        )
        .is_none());

        std::fs::write(
            crash_dir.join("1.json"),
            r#"{"display":"real","sequence":{"commands":[{"MoveCall":{"package":"0x1eabed72","module":"pool","function":"swap"}}]},"outcome":{"findings":[{"oracle":"TypedBugOracle"}]}}"#,
        )
        .unwrap();
        let matched = find_fresh_matching_movy_crash_summary(
            &[crash_dir.clone()],
            start,
            "0x1eabed72",
            "pool",
            "swap",
        )
        .unwrap();
        assert!(matched.contains("sha256=") && matched.contains("oracle=TypedBugOracle"));

        // RA1 Contract 1: Explicit empty --missions-file must fail closed (no silent Cetus fallback),
        // while implicit None + empty root_dir cleanly supplies fallback Cetus mission.
        let empty_mf = crash_dir.join("empty_missions.json");
        std::fs::write(&empty_mf, "[]").unwrap();
        let empty_err = super::load_daemon_missions(Some(&empty_mf), &crash_dir)
            .expect_err("empty explicit missions file must fail closed");
        assert!(empty_err.contains("yielded 0 missions"));

        let implicit = super::load_daemon_missions(None, &crash_dir).unwrap();
        assert!(!implicit.is_empty());

        // RA1 Contract 3: Explicit target_version & integration_context from missions JSON propagate to seed & PropertySpec
        let ctx_mf = crash_dir.join("versioned_missions.json");
        std::fs::write(
            &ctx_mf,
            r#"[{"target_protocol":"NAVI_Prime","target_module":"lending","target_function":"liquidate","package_digest":"0xabcd1234","checkpoint":341905794,"defect_triple_id":42,"target_version":"v2.7.1-mainnet","integration_context":"pyth_hermes_flash_borrow_repay"}]"#,
        )
        .unwrap();
        let loaded_ctx = super::load_daemon_missions(Some(&ctx_mf), &crash_dir).unwrap();
        assert_eq!(loaded_ctx[0].target_version, "v2.7.1-mainnet");
        assert_eq!(
            loaded_ctx[0].integration_context,
            "pyth_hermes_flash_borrow_repay"
        );
        let (dyn_spec, _) =
            shadow_rust_controller::generated_invariants::synthesize_dynamic_property_spec(
                &loaded_ctx[0],
                None,
            );
        assert!(dyn_spec
            .target_versions
            .contains(&"v2.7.1-mainnet".to_string()));
        assert!(dyn_spec
            .preconditions
            .iter()
            .any(|p| p == "integration_context:pyth_hermes_flash_borrow_repay"));

        let _ = std::fs::remove_dir_all(&crash_dir);
    }

    #[test]
    fn knowdit_and_concolic_and_companion_spec_strictness() {
        use super::knowdit_output_has_finding;
        use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

        // Knowdit must ignore empty defect_patterns / zero SUFFIX_CHAIN_LEN and trigger on real findings
        assert!(!knowdit_output_has_finding(
            r#"{"status":"OK","defect_patterns":[],"SUFFIX_CHAIN_LEN":0}"#
        ));
        assert!(knowdit_output_has_finding(
            r#"{"status":"OK","defect_patterns":["CAP-01"]}"#
        ));
        assert!(knowdit_output_has_finding(
            r#"{"status":"OK","defect_patterns":[],"SUFFIX_CHAIN_LEN":3}"#
        ));
        assert!(knowdit_output_has_finding(
            "KNOWDIT: VIOLATION detected on pool::swap"
        ));

        // Benign TreeTracer tree formatting alone must not pass causal witness matching
        assert!(!verify_causal_witness_match(
            "cetus",
            "pool",
            "swap",
            "├─ 0x1eab::pool::swap benign_trace",
            "Movy_Concolic"
        ));
        assert!(verify_causal_witness_match(
            "cetus",
            "pool",
            "swap",
            "├─ 0x1eab::pool::swap delta_mist=1200000000",
            "Movy_Concolic"
        ));

        // On-disk <target>_specs companion package must be preferred before dynamic generation
        let tmp_root =
            std::env::temp_dir().join(format!("shadow_disk_spec_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp_root);
        let pkg = tmp_root.join("my_proto");
        let specs = tmp_root.join("my_proto_specs");
        std::fs::create_dir_all(&pkg).unwrap();
        std::fs::create_dir_all(&specs).unwrap();
        std::fs::write(pkg.join("Move.toml"), "[package]\nname = \"my_proto\"\n").unwrap();
        std::fs::write(
            specs.join("Move.toml"),
            "[package]\nname = \"my_proto_specs\"\n",
        )
        .unwrap();

        let resolved =
            VmExecutionBridge::resolve_disk_companion_spec_dir(&pkg, "my_proto", "my_proto");
        assert_eq!(resolved.as_deref(), Some(specs.as_path()));

        let _ = std::fs::remove_dir_all(&tmp_root);
    }

    #[test]
    fn test_k3_k4_static_graph_ingest_sat_seed_pool_and_concrete_ptb_collection() {
        use super::{
            collect_concrete_candidate_ptb_from_dirs,
            ingest_movy_graph_and_static_findings_in_dirs,
            persist_sat_witness_and_replay_seed_in_dirs, resolve_static_analysis_output_path,
        };
        use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
        use shadow_rust_controller::storage_router::{StorageRouter, StorageRouterConfig};
        use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

        let tmp =
            std::env::temp_dir().join(format!("shadow_k3_k4_main_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        let pkg_dir = tmp.join("cetus_clmm");
        let worker_out = tmp.join("workers").join("cetus_clmm");
        let ipc_dir = tmp.join("ipc");
        let trace_dir = tmp.join("tree_traces");
        let archive_dir = tmp.join("archived_tree_traces");
        std::fs::create_dir_all(&pkg_dir).unwrap();
        std::fs::create_dir_all(&worker_out).unwrap();
        std::fs::create_dir_all(&ipc_dir).unwrap();
        std::fs::create_dir_all(&trace_dir).unwrap();

        let sa_out = resolve_static_analysis_output_path(&pkg_dir).unwrap();
        assert!(
            sa_out
                .file_name()
                .and_then(|n| n.to_str())
                .is_some_and(|n| n == "static_analysis_cetus_clmm.json"),
            "unexpected static analysis output path: {:?}",
            sa_out
        );

        std::fs::write(
            worker_out.join("movy_internal_graph.json"),
            serde_json::json!({
                "graph": {
                    "nodes": ["Function(0x1eab::pool::swap)", "Type(Coin<SUI>)"],
                    "edges": [[0, 1, "FunctionReturn"], [1, 0, "MutableReference"]]
                }
            })
            .to_string(),
        )
        .unwrap();
        let sa_file = tmp.join("static_analysis_cetus_clmm.json");
        std::fs::write(
            &sa_file,
            serde_json::json!([
                {"detector": "precision-loss", "module": "pool", "function": "swap"},
                {"detector": "bool-judgement", "module": "pool", "function": "flash_swap"}
            ])
            .to_string(),
        )
        .unwrap();

        let mut router_cfg = StorageRouterConfig::default();
        router_cfg.isolated_mode = true;
        router_cfg.base_data_dir = tmp.clone();
        router_cfg.ipc_dir = Some(ipc_dir.clone());
        let router = StorageRouter::new(router_cfg);

        let ctx = ResolvedTargetContext {
            target_name: "cetus_clmm".to_string(),
            package_path: pkg_dir.clone(),
            snapshot_dir: None,
            env_bin_path: None,
            fuzz_meta_path: None,
            seed_path: None,
            parallax_rpc: "http://127.0.0.1:9002".to_string(),
            checkpoint: 339_738_000,
        };
        let ptb_binding =
            HarvestedPtbJobBinding::new("0x1eab", "pool", "swap", "PROP_CETUS_001", "WITNESS-TEST");
        let (edges_cnt, findings_cnt) = ingest_movy_graph_and_static_findings_in_dirs(
            &ctx,
            &router,
            &worker_out,
            Some(&sa_file),
        );
        assert_eq!(edges_cnt, 2);
        assert_eq!(findings_cnt, 2);

        let seed = ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "pool",
            "swap",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            339_738_000,
            0,
            0,
        );
        let raw_bcs = tmp.join("sat_model.bcs");
        std::fs::write(&raw_bcs, [0x42u8; 32]).unwrap();
        let persisted = persist_sat_witness_and_replay_seed_in_dirs(
            &ctx,
            &seed,
            &worker_out,
            &ipc_dir,
            "PROP_CETUS_001",
            "WITNESS-TEST",
            "smt",
            Some(&raw_bcs),
            &[424242],
            &["0xdeadbeef".to_string()],
            true,
        );
        assert_eq!(persisted.len(), 2);
        for p in &persisted {
            let parsed: serde_json::Value =
                serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap();
            assert!(parsed.get("sequence").is_some());
        }
        let magics = collect_sat_magic_numbers(&seed, "cetus_clmm", &ipc_dir);
        assert!(magics.contains(&"424242".to_string()));
        assert!(magics.contains(&"0xdeadbeef".to_string()));

        // No-op empty crash in a clean worker dir must NOT produce a candidate PTB
        let noop_worker_out = tmp.join("worker_out_noop");
        std::fs::create_dir_all(noop_worker_out.join("crashes")).unwrap();
        std::fs::write(
            noop_worker_out.join("crashes").join("000_noop.json"),
            r#"{"sequence":{"inputs":[],"commands":[]}}"#,
        )
        .unwrap();
        std::fs::write(
            trace_dir.join("cetus_clmm_1.tree.json"),
            r#"{"target":"cetus_clmm","cycle":1,"timestamp":1,"checkpoint":339738000,"trigger":"periodic","status":"Success","error_trace":null,"failure_views_compact":"","sequence":"MoveSequence { commands: [] }"}"#,
        )
        .unwrap();
        let harvested_empty = VmExecutionBridge::harvest_and_archive_movy_tree_traces_in_dirs(
            "cetus_clmm",
            &trace_dir,
            &archive_dir,
        );
        let (noop_cand, _) = collect_concrete_candidate_ptb_from_dirs(
            &ctx,
            &noop_worker_out,
            &harvested_empty,
            &ptb_binding,
        );
        assert!(
            noop_cand.is_none(),
            "no-op PTB must not be returned as candidate"
        );

        // Concrete crash & new_crash TreeTraceSnapshot must be harvested and extracted
        std::fs::create_dir_all(worker_out.join("crashes")).unwrap();
        std::fs::write(
            worker_out.join("crashes").join("001_concrete.json"),
            r#"{"package_digest":"0x1eab","target_module":"pool","target_function":"swap","property_id":"PROP_CETUS_001","witness_id":"WITNESS-TEST","sequence":{"inputs":[],"commands":[{"MoveCall":{"package":"0x1eab","module":"pool","function":"swap"}}]}}"#,
        )
        .unwrap();
        std::fs::write(
            trace_dir.join("cetus_clmm_2.tree.json"),
            r#"{"target":"cetus_clmm","cycle":2,"timestamp":2,"checkpoint":339738000,"trigger":"new_crash","status":"MoveAbort","error_trace":"abort 42","failure_views_compact":"pool::swap","sequence":"MoveCall(0x1eab::pool::swap)"}"#,
        )
        .unwrap();
        let harvested = VmExecutionBridge::harvest_and_archive_movy_tree_traces_in_dirs(
            "cetus_clmm",
            &trace_dir,
            &archive_dir,
        );
        assert_eq!(harvested.len(), 2);
        assert!(archive_dir.join("cetus_clmm_2.tree.json").is_file());
        let (concrete_cand, trace_cnt) =
            collect_concrete_candidate_ptb_from_dirs(&ctx, &worker_out, &harvested, &ptb_binding);
        assert_eq!(trace_cnt, 2);
        assert!(concrete_cand.is_some());

        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_v13_main_validation_gate_enforces_unverified_target_and_e2_e3_separation() {
        use super::evaluate_finding_with_validation_gate;
        use shadow_rust_controller::result_schema::{
            ExecutionStatus, NormalizedResult, PropertyStatus,
        };
        use shadow_rust_controller::validation_gate::ValidationGate;

        let gate = ValidationGate::new();
        let mut base = NormalizedResult::default();
        base.job_id = "JOB-MAIN-V13-1".to_string();
        base.property_id = "PROP_SWAP".to_string();
        base.execution_status = ExecutionStatus::Completed;
        base.property_status = PropertyStatus::ViolationCandidate;
        base.target_protocol = "Aftermath".to_string();
        base.target_module = "pool".to_string();
        base.coverage_scope = "sources".to_string();
        base.p_bounty_score = 0.96;
        base.delta_accum_usd = 500.0;

        // 1. Fake 0x*_mainnet digest MUST fail closed at Gate A
        let mut fake_mainnet = base.clone();
        fake_mainnet.package_digest = "0xaftermath_mainnet".to_string();
        let err = evaluate_finding_with_validation_gate(&fake_mainnet, false, &gate)
            .expect_err("Fake 0x*_mainnet digest must be rejected fail-closed at Gate A");
        assert!(err.contains("REJECTED_GATE_A_UNVERIFIED_TARGET"));

        // 2. 0x1 prefix spoof MUST fail closed at Gate A
        let mut prefix_spoof = base.clone();
        prefix_spoof.package_digest =
            "0x1deadbeef0000000000000000000000000000000000000000000000000000000".to_string();
        let err2 = evaluate_finding_with_validation_gate(&prefix_spoof, false, &gate)
            .expect_err("0x1 prefix spoof must be rejected fail-closed at Gate A");
        assert!(err2.contains("REJECTED_GATE_A_UNVERIFIED_TARGET"));

        // 3. Verified Cetus mainnet target with $0 extraction (DoS/freeze) is E2 technical_verified, NOT FP!
        let mut dos_e2 = base.clone();
        dos_e2.target_protocol = "Cetus".to_string();
        dos_e2.package_digest =
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string();
        dos_e2.delta_accum_usd = 0.0;
        let v = evaluate_finding_with_validation_gate(&dos_e2, false, &gate)
            .expect("Verified Cetus mainnet target should reach StrictGateVerdict");
        assert!(v.technical_verified);
        assert!(!v.economic_bounty_eligible);
        assert!(v.is_technical_witness_sub_threshold());
        assert!(!v.is_false_positive_rejection());
    }

    #[test]
    fn test_framework_disposition_requires_actual_evidence_result() {
        use super::{
            classify_gate_disposition, CandidateGateDisposition, FrameworkValidationResult,
        };
        use shadow_rust_controller::result_schema::StrictGateVerdict;

        let verdict = StrictGateVerdict::evaluate(None, 0.99, false, 250.0, 0.0);
        assert!(verdict.economic_bounty_eligible);
        assert_eq!(
            classify_gate_disposition(&verdict, None, false),
            CandidateGateDisposition::Unproven
        );
        let advisory_only = FrameworkValidationResult {
            tier: "E1",
            real_validation_score: 0.3,
            reward: 0.0,
            independent_witnesses: 1,
            parallel_verifier_dispatch: vec!["Z3"],
        };
        assert_eq!(
            classify_gate_disposition(&verdict, Some(&advisory_only), false),
            CandidateGateDisposition::Unproven
        );
    }

    #[test]
    fn test_pkg01_grounded_smt2_queue_staging_and_pkg07_coupled_protocols() {
        use super::{collect_coupled_replay_protocols, stage_grounded_smt2_to_ipc_queue};
        use shadow_rust_controller::dual_graph::AutoComboCandidate;

        let tmp = std::env::temp_dir().join(format!("shadow_pkg01_07_main_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();

        let ungrounded = ";; [MODEL_SPEC_TEMPLATE]\n(set-logic QF_BV)\n(check-sat)\n";
        assert!(
            stage_grounded_smt2_to_ipc_queue(&tmp, "cetus_clmm", "PROP_014", ungrounded, true)
                .is_empty(),
            "ungrounded template must never be staged into grounded_smt_queue"
        );

        let grounded = ";; [BYTECODE_GROUNDED_SMT2] target=pool::checked_shlw archetype=A1_Q64_64_SHLW_OVERFLOW\n(set-logic QF_BV)\n(declare-const pre_val (_ BitVec 256))\n(declare-const post_val (_ BitVec 256))\n(assert (= post_val (bvshl pre_val (_ bv64 256))))\n(assert (bvult post_val pre_val))\n(check-sat)\n";
        let staged =
            stage_grounded_smt2_to_ipc_queue(&tmp, "cetus_clmm", "PROP_014", grounded, true);
        assert_eq!(staged.len(), 1);
        assert!(staged[0].is_file());
        assert!(staged[0].parent().unwrap().ends_with("grounded_smt_queue"));
        assert!(std::fs::read_to_string(&staged[0])
            .unwrap()
            .contains("[BYTECODE_GROUNDED_SMT2]"));

        let combos = vec![AutoComboCandidate {
            producer_id: "Cetus::pool::flash_swap".to_string(),
            propagator_id: "NAVI::oracle::update_price".to_string(),
            monetizer_id: "DeepBook::clob::place_market_order".to_string(),
            seed_evidence: vec!["W4_LAG".to_string()],
            priority_hint: 0.92,
        }];
        let protos = collect_coupled_replay_protocols("Cetus", &["Scallop".to_string()], &combos);
        assert_eq!(protos, vec!["Cetus", "Scallop", "NAVI", "DeepBook"]);

        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_f40a_collect_concrete_candidate_ptb_scans_corpus_and_filters_mock_and_stdlib_loops() {
        use super::{
            collect_concrete_candidate_ptb_from_dirs, is_rejected_mock_or_benign_stdlib_seed,
        };

        assert!(is_rejected_mock_or_benign_stdlib_seed(
            "complex_reentrancy_mock"
        ));
        assert!(is_rejected_mock_or_benign_stdlib_seed("0x89201948d9ef1d6d"));
        assert!(is_rejected_mock_or_benign_stdlib_seed(
            "0x2::vec_map::get_idx_opt"
        ));
        assert!(is_rejected_mock_or_benign_stdlib_seed(
            "0x2::vec_set::insert"
        ));
        assert!(is_rejected_mock_or_benign_stdlib_seed(
            "0x1::fixed_point32::create_from_rational"
        ));
        assert!(!is_rejected_mock_or_benign_stdlib_seed(
            "cetus::pool::flash_swap"
        ));

        let tmp = std::env::temp_dir().join(format!("shadow_f40a_corpus_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(tmp.join("crashes")).unwrap();
        std::fs::create_dir_all(tmp.join("corpus")).unwrap();

        // Mock crash and stdlib InfiniteLoopOracle crash MUST be skipped
        std::fs::write(
            tmp.join("crashes/crash_mock.json"),
            r#"{"sequence":{"inputs":[],"commands":[{"MoveCall":{"package":"0x89201948","module":"complex_reentrancy_mock","function":"drain"}}]}}"#,
        )
        .unwrap();
        std::fs::write(
            tmp.join("crashes/crash_stdlib_loop.json"),
            r#"{"sequence":{"inputs":[],"commands":[{"MoveCall":{"package":"0x2","module":"vec_map","function":"get_idx_opt"}}]},"outcome":{"findings":["InfiniteLoopOracle"]}}"#,
        )
        .unwrap();
        // Real autocombo seed inside corpus/ MUST be picked up!
        std::fs::write(
            tmp.join("corpus/sat_bcs_seed_autocombo_cetus_navi.json"),
            r#"{"package_digest":"0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb","target_module":"pool","target_function":"flash_swap","property_id":"PROP_CETUS_001","witness_id":"WITNESS-TEST","sequence":{"inputs":[{"SharedObject":{"id":"0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f"}}],"commands":[{"MoveCall":{"package":"0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb","module":"pool","function":"flash_swap"}}]}}"#,
        )
        .unwrap();

        let ctx = ResolvedTargetContext {
            target_name: "cetus_clmm".to_string(),
            package_path: tmp.clone(),
            snapshot_dir: None,
            env_bin_path: None,
            fuzz_meta_path: None,
            seed_path: None,
            parallax_rpc: "http://127.0.0.1:9005".to_string(),
            checkpoint: 341_905_794,
        };
        let ptb_binding = HarvestedPtbJobBinding::new(
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "pool",
            "flash_swap",
            "PROP_CETUS_001",
            "WITNESS-TEST",
        );
        let (ptb_opt, traces_cnt) =
            collect_concrete_candidate_ptb_from_dirs(&ctx, &tmp, &[], &ptb_binding);
        assert_eq!(traces_cnt, 0);
        let ptb_bytes = ptb_opt.expect("valid corpus sat_bcs_seed_autocombo seed must be selected");
        let ptb_str = String::from_utf8_lossy(&ptb_bytes);
        assert!(ptb_str.contains("flash_swap"));
        assert!(!ptb_str.contains("complex_reentrancy_mock"));
        assert!(!ptb_str.contains("vec_map"));

        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_pkg21_discounted_arm_tie_breaker_promotes_fresher_arm_on_near_tie() {
        let mut bandit = shadow_rust_controller::scheduler::Ucb1Bandit::default();
        // Give both MovyFuzzer and Z3Cvc5Smt equal lifetime pulls & mean (a UCB1 tie!)
        for _ in 0..4 {
            bandit.update_reward(ToolArm::MovyFuzzer, 0.5);
            bandit.update_reward(ToolArm::Z3Cvc5Smt, 0.5);
        }
        let mut disc = std::collections::HashMap::new();
        let mut s_movy = shadow_scheduler::DiscountedUcbArmState::new(ToolArm::MovyFuzzer.name());
        let mut s_smt = shadow_scheduler::DiscountedUcbArmState::new(ToolArm::Z3Cvc5Smt.name());
        // MovyFuzzer succeeded early then stalled (0.0); Z3Cvc5Smt succeeded recently (0.8)
        for _ in 0..3 {
            s_movy.record_step(true, 0.8, shadow_scheduler::DEFAULT_DISCOUNT_GAMMA);
            s_smt.record_step(false, 0.0, shadow_scheduler::DEFAULT_DISCOUNT_GAMMA);
        }
        for _ in 0..5 {
            s_movy.record_step(true, 0.0, shadow_scheduler::DEFAULT_DISCOUNT_GAMMA);
            s_smt.record_step(true, 0.8, shadow_scheduler::DEFAULT_DISCOUNT_GAMMA);
        }
        disc.insert(ToolArm::MovyFuzzer, s_movy);
        disc.insert(ToolArm::Z3Cvc5Smt, s_smt);

        let mut eligible = std::collections::HashSet::new();
        eligible.insert(ToolArm::MovyFuzzer);
        eligible.insert(ToolArm::Z3Cvc5Smt);

        let (chosen, disc_score, switched) = super::apply_discounted_arm_tie_breaker(
            ToolArm::MovyFuzzer,
            1.2,
            false,
            &eligible,
            &disc,
            &bandit,
        );
        assert!(
            switched,
            "PKG-21A: discounted_arm_states readback must break UCB1 near-tie"
        );
        assert_eq!(chosen, ToolArm::Z3Cvc5Smt);
        assert!(disc_score.is_finite());
    }

    #[test]
    fn test_csr_influence_and_temporal_hyperedges_drive_mission_priority_boost() {
        let mut dg = shadow_rust_controller::dual_graph::DualGraphState::new();
        dg.add_protocol_edge(
            "e1",
            "cetus::pool::swap",
            "navi::lending::liquidate",
            "FLOWS_TO",
        );
        let csr_scores = dg.compute_csr_influence_scores(0.85, 3);
        let combos = vec![shadow_rust_controller::dual_graph::AutoComboCandidate {
            producer_id: "cetus::pool::swap".to_string(),
            propagator_id: "navi::oracle::update".to_string(),
            monetizer_id: "navi::lending::liquidate".to_string(),
            seed_evidence: vec!["W4_LAG".to_string()],
            priority_hint: 0.90,
        }];
        let hyperedges = dg.build_temporal_hyperedges(&combos, 341_905_794, 1_700_000_000_000);
        let (boosts, tokens) =
            super::compute_csr_hyperedge_priority_boosts(&csr_scores, &hyperedges);
        assert!(
            !boosts.is_empty(),
            "CSR/hyperedge boost map must not be empty"
        );
        assert!(!tokens.is_empty(), "CSR/hyperedge tokens must be surfaced");

        let seed = shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D::new_canonical(
            "cetus",
            "pool",
            "swap",
            "0x1eabed72",
            341_905_794,
            0,
            0,
        );
        let mission_boost = super::lookup_csr_hyperedge_mission_boost(&boosts, &seed);
        assert!(
            mission_boost > 0.0 && mission_boost <= 0.20,
            "mission_priority_boost must be positive and bounded, got {mission_boost}"
        );
    }

    #[test]
    fn test_e1_prior_and_two_witness_bayesian_posterior_honest_gate() {
        let p_e1 = super::compute_e1_enqueue_prior("smt", true);
        assert!(
            (0.55..=0.75).contains(&p_e1),
            "E1 prior must be in [0.55, 0.75], got {p_e1}"
        );

        let p_single = super::compute_two_witness_bayesian_posterior(p_e1, 0b01, true, true, true);
        assert!(
            p_single < 0.9346,
            "single family must stay < 0.9346, got {p_single}"
        );

        let p_no_ctrl =
            super::compute_two_witness_bayesian_posterior(p_e1, 0b11, true, true, false);
        assert!(
            p_no_ctrl < 0.9346,
            "untested patched control must stay < 0.9346, got {p_no_ctrl}"
        );

        let p_e2 = super::compute_two_witness_bayesian_posterior(p_e1, 0b11, true, true, true);
        assert!(
            p_e2 >= 0.9346,
            "full 2-witness E2 posterior must reach >= 0.9346, got {p_e2}"
        );
    }

    #[test]
    fn test_gate_bc_cross_crate_hooks_wires_tgms_campaign_concolic_and_sim() {
        let mut vf = shadow_rust_controller::result_schema::NormalizedResult::default();
        vf.job_id = "TEST-GATE-BC-001".to_string();
        vf.target_protocol = "cetus_clmm".to_string();
        vf.target_module = "pool".to_string();
        vf.target_version = "swap".to_string();
        vf.evaluated_tool = "Movy-Fuzz".to_string();
        vf.secondary_tool = "Z3-Prover".to_string();
        vf.delta_accum_usd = 250.0;
        vf.p_bounty_score = 0.95;

        let summary =
            super::evaluate_gate_bc_cross_crate_hooks(&vf, 0b11, true, 0.95, 341_905_794, false, 0);
        assert!(summary.tgms_e2_qualified);
        assert_eq!(summary.concolic_candidate_id, "ANOM-Concolic-swap-001");
        assert!(!summary.sim_ptb_status.is_empty());
    }

    #[test]
    fn test_pkg132_move_bytecode_resolution_and_magic_check() {
        let root =
            std::env::temp_dir().join(format!("shadow_pkg132_mv_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let bc_dir = root.join("build").join("demo_pkg").join("bytecode_modules");
        std::fs::create_dir_all(&bc_dir).unwrap();

        // Invalid magic (e.g. TransactionData::V1 PTB bytes) must be rejected
        assert!(!super::is_valid_move_bytecode_magic(&[
            0x00, 0x01, 0x02, 0x03
        ]));
        std::fs::write(bc_dir.join("pool.mv"), &[0x00, 0x01, 0x02, 0x03, 0x04]).unwrap();
        assert!(
            super::resolve_verified_move_module_bytecode(&root, "demo", "demo::pool", &root)
                .is_none()
        );

        // Real 0xA11CEB0B Move bytecode magic must resolve cleanly
        let valid_mv = vec![0xa1, 0x1c, 0xeb, 0x0b, 0x06, 0x00, 0x00, 0x00];
        std::fs::write(bc_dir.join("pool.mv"), &valid_mv).unwrap();
        let resolved =
            super::resolve_verified_move_module_bytecode(&root, "demo", "demo::pool", &root);
        assert_eq!(resolved.as_deref(), Some(valid_mv.as_slice()));

        let _ = std::fs::remove_dir_all(&root);
    }
}

mod pkg162_pret8 {
    //! PKG-162 (Coordinator/Astra-Finalreview 2026-12-29): fail-closed evidence
    //! helpers for the FullForkPtbVerifier digest and non-vacuity gates.

    use shadow_rust_controller::result_schema::NonVacuityStatus;

    /// A missing, prefixed or malformed artifact digest NEVER becomes sha256(empty):
    /// fail closed to an explicit non-digest marker instead.
    pub fn resolve_formula_digest_sha256(artifact_digest_sha256: &str) -> &str {
        const MISSING_MARKER: &str = "MISSING_OR_MALFORMED_ARTIFACT_DIGEST";
        if artifact_digest_sha256.len() == 64
            && artifact_digest_sha256
                .chars()
                .all(|c| c.is_ascii_hexdigit())
        {
            artifact_digest_sha256
        } else {
            MISSING_MARKER
        }
    }

    /// Non-vacuity ONLY ConfirmedNonVacuous — the default `Unchecked` status and
    /// anything else must never pass (the old `!= Vacuous` alternative did).
    pub fn confirmed_non_vacuous(
        non_vacuity_status: &NonVacuityStatus,
        vacuous_requires_check: bool,
        p_bounty_score: f64,
    ) -> bool {
        !vacuous_requires_check
            && *non_vacuity_status == NonVacuityStatus::ConfirmedNonVacuous
            && p_bounty_score.is_finite()
            && p_bounty_score >= 0.9346
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        const EMPTY_SHA256: &str =
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";

        #[test]
        fn pkg162_main_valid_digest_passes_through() {
            let digest = "a".repeat(64);
            assert_eq!(resolve_formula_digest_sha256(&digest), digest);
        }

        #[test]
        fn pkg162_main_missing_digest_never_becomes_sha256_empty() {
            assert_eq!(
                resolve_formula_digest_sha256(""),
                "MISSING_OR_MALFORMED_ARTIFACT_DIGEST"
            );
            assert_ne!(resolve_formula_digest_sha256(""), EMPTY_SHA256);
        }

        #[test]
        fn pkg162_main_prefixed_wrong_length_and_nonhex_rejected() {
            for bad in ["sha256:abcdef", "0x1234", "XYZ"] {
                assert_eq!(
                    resolve_formula_digest_sha256(bad),
                    "MISSING_OR_MALFORMED_ARTIFACT_DIGEST"
                );
            }
            let nonhex = "g".repeat(64);
            assert_eq!(
                resolve_formula_digest_sha256(&nonhex),
                "MISSING_OR_MALFORMED_ARTIFACT_DIGEST"
            );
        }

        #[test]
        fn pkg162_main_unchecked_is_never_non_vacuous() {
            assert!(!confirmed_non_vacuous(
                &NonVacuityStatus::Unchecked,
                false,
                0.99
            ));
        }

        #[test]
        fn pkg162_main_confirmed_with_score_is_non_vacuous() {
            assert!(confirmed_non_vacuous(
                &NonVacuityStatus::ConfirmedNonVacuous,
                false,
                0.9346
            ));
        }

        #[test]
        fn pkg162_main_vacuous_requires_check_low_score_and_nan_fail() {
            assert!(!confirmed_non_vacuous(
                &NonVacuityStatus::Vacuous,
                false,
                0.99
            ));
            assert!(!confirmed_non_vacuous(
                &NonVacuityStatus::ConfirmedNonVacuous,
                true,
                0.99
            ));
            assert!(!confirmed_non_vacuous(
                &NonVacuityStatus::ConfirmedNonVacuous,
                false,
                0.93
            ));
            assert!(!confirmed_non_vacuous(
                &NonVacuityStatus::ConfirmedNonVacuous,
                false,
                f64::NAN
            ));
        }
    }
}
