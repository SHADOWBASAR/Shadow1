//! 4D Search Space & Concrete Execution Seed / Snapshot Topology.
//!
//! Enforces:
//! 1. 3D Defect Triples: \binom{30}{3} = 4,060 unconstrained combinations reduced via Pareto CPG
//!    reachability to 796 Pareto Triples (Producer x Propagator x Monetizer).
//! 2. Function-Defect Evaluation Space: 12,458 Move functions x 30 defect predicates = 373,740 points
//!    (materialized in BigQuery table `function_defect_eval_space` and local corpus
//!    `data/corpus/function_defect_eval_space_373740.jsonl.gz`).
//! 3. 4th Execution Dimension: Concrete runtime execution seed and snapshot topology
//!    (target_function, package_digest, checkpoint, env.bin, fuzz_meta.json, seed_path, ptb_commands)
//!    required by Movy Sovereign Core for deterministic `movy sui fuzz-one --trace` and `movy sui replay-seed --trace`.
//! 4. Armed Seed Dispatcher: Dispatches the selected UCB1 bandit arm using the concrete 4D seed context,
//!    ensuring no arm is bypassed or silently skipped.

use crate::parallax_fork::{ParallaxForkConfig, ParallaxForkRunner};
use crate::prover_smt::{ProverSmtConfig, ProverSmtRunner};
use crate::result_schema::{ExecutionStatus, FrameworkLogicTelemetry};
use crate::scheduler::ToolArm;
use crate::vm_execution_bridge::{ResolvedTargetContext, VmExecutionBridge};
use flate2::read::GzDecoder;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

/// Observable rejection reasons for candidates dropped during 4D search space generation.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum SearchSpaceDropReason {
    UnmappedNonDefiModuleHint,
    NonProductionDefiTarget,
    UnmatchedProtocolTuple,
}

impl SearchSpaceDropReason {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::UnmappedNonDefiModuleHint => "unmapped_non_defi_module_hint",
            Self::NonProductionDefiTarget => "non_production_defi_target",
            Self::UnmatchedProtocolTuple => "unmatched_protocol_tuple",
        }
    }
}

/// Drop statistics snapshot for 4D search space candidate filtering.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct SearchSpaceDropStats {
    pub unmapped_non_defi_module_hint: u64,
    pub non_production_defi_target: u64,
    pub unmatched_protocol_tuple: u64,
    pub total_drops: u64,
}

static SEARCH_SPACE_DROPS_UNMAPPED_HINT: AtomicU64 = AtomicU64::new(0);
static SEARCH_SPACE_DROPS_NON_PRODUCTION: AtomicU64 = AtomicU64::new(0);
static SEARCH_SPACE_DROPS_UNMATCHED_TUPLE: AtomicU64 = AtomicU64::new(0);

pub fn record_search_space_drop(reason: SearchSpaceDropReason) {
    let counter = match reason {
        SearchSpaceDropReason::UnmappedNonDefiModuleHint => &SEARCH_SPACE_DROPS_UNMAPPED_HINT,
        SearchSpaceDropReason::NonProductionDefiTarget => &SEARCH_SPACE_DROPS_NON_PRODUCTION,
        SearchSpaceDropReason::UnmatchedProtocolTuple => &SEARCH_SPACE_DROPS_UNMATCHED_TUPLE,
    };
    let n = counter.fetch_add(1, Ordering::Relaxed) + 1;
    // Log only on powers of two to keep journald bounded over the 373k-row corpus.
    if n.is_power_of_two() {
        eprintln!(
            "[SearchSpace4D Drop] reason={} count={}",
            reason.as_str(),
            n
        );
    }
}

impl SearchSpaceDropStats {
    pub fn snapshot() -> Self {
        let unmapped = SEARCH_SPACE_DROPS_UNMAPPED_HINT.load(Ordering::Relaxed);
        let non_prod = SEARCH_SPACE_DROPS_NON_PRODUCTION.load(Ordering::Relaxed);
        let unmatched = SEARCH_SPACE_DROPS_UNMATCHED_TUPLE.load(Ordering::Relaxed);
        Self {
            unmapped_non_defi_module_hint: unmapped,
            non_production_defi_target: non_prod,
            unmatched_protocol_tuple: unmatched,
            total_drops: unmapped + non_prod + unmatched,
        }
    }

    pub fn reset() {
        SEARCH_SPACE_DROPS_UNMAPPED_HINT.store(0, Ordering::Relaxed);
        SEARCH_SPACE_DROPS_NON_PRODUCTION.store(0, Ordering::Relaxed);
        SEARCH_SPACE_DROPS_UNMATCHED_TUPLE.store(0, Ordering::Relaxed);
    }
}

pub fn get_search_space_drop_stats() -> SearchSpaceDropStats {
    SearchSpaceDropStats::snapshot()
}

pub fn rejected_missions_total() -> u64 {
    SearchSpaceDropStats::snapshot().total_drops
}

/// Total unconstrained 3-defect combinations from 30 security predicates: \binom{30}{3} = 4,060.
pub const TOTAL_UNCONSTRAINED_DEFECT_TRIPLES: usize = 4060;

/// Total Pareto-filtered 3D Defect Triples (Producer x Propagator x Monetizer) passing CPG reachability.
pub const TOTAL_PARETO_DEFECT_TRIPLES: usize = 796;

/// Total Move functions in the multi-protocol target corpus across 19 protocols.
pub const TOTAL_EVAL_FUNCTIONS: usize = 12458;

/// Total canonical Move defect predicates (CAP-01..TIME-12, Math, Oracle, State).
pub const TOTAL_DEFECT_PREDICATES: usize = 30;

/// Total Function-Defect Evaluation Space points: 12,458 functions x 30 predicates = 373,740.
pub const TOTAL_FUNCTION_DEFECT_EVAL_SPACE: usize = 373740;

/// 30 Canonical Move defect predicates evaluated across functions.
pub const CANONICAL_30_DEFECT_PREDICATES: [&str; 30] = [
    "CAP_01_ADMIN_BYPASS",
    "CAP_02_WITNESS_LEAK",
    "CAP_03_UPGRADE_CAP_MISUSE",
    "MATH_01_OVERFLOW_SHLW",
    "MATH_02_PRECISION_LOSS_DIV",
    "MATH_03_ROUNDING_DIRECTION",
    "MATH_04_DUST_TRUNCATION",
    "ORACLE_01_CONFIDENCE_LAG",
    "ORACLE_02_EXPONENT_DESYNC",
    "ORACLE_03_SECONDARY_FALLBACK",
    "ORACLE_04_STALE_TIMESTAMP",
    "ORACLE_05_CROSS_ORACLE_PHASE",
    "STATE_01_REENTRANCY_INTERLEAVE",
    "STATE_02_SHARED_OBJ_MUTATION",
    "STATE_03_DYNAMIC_FIELD_COLLISION",
    "LIQ_01_COLLATERAL_TRUNCATION",
    "LIQ_02_REVERSE_WATERFALL",
    "LIQ_03_UNCOLLATERALIZED_BORROW",
    "FLASH_01_HOT_POTATO_EVASION",
    "FLASH_02_FEE_DEFICIT",
    "FLASH_03_RECEIPT_SUBSTITUTION",
    "TIME_01_EPOCH_DESYNC",
    "TIME_02_CLOCK_DRIFT_MANIPULATION",
    "TIME_03_LOCK_EXPIRATION_BYPASS",
    "ACC_01_TEMPORAL_INTEREST_OVERRUN",
    "ACC_02_REVENUE_DEADLOCK",
    "ACC_03_RESERVE_DEPLETION",
    "AUTH_01_UNVERIFIED_SENDER",
    "AUTH_02_FORGED_RECEIPT",
    "AUTH_03_CROSS_PACKAGE_CAP_CONFUSION",
];

/// Resolves a Pareto/unconstrained `defect_triple_id` deterministically into 3 distinct predicates
/// `[producer, propagator, monetizer]` over `CANONICAL_30_DEFECT_PREDICATES` (`C(30, 3) = 4,060`),
/// preventing lossy `id % 30` single-predicate aliasing.
pub fn resolve_defect_triple_predicates(defect_triple_id: usize) -> [&'static str; 3] {
    let target_idx = defect_triple_id % TOTAL_UNCONSTRAINED_DEFECT_TRIPLES;
    let n = CANONICAL_30_DEFECT_PREDICATES.len();
    let mut cur = 0usize;
    for i in 0..n {
        for j in (i + 1)..n {
            for k in (j + 1)..n {
                if cur == target_idx {
                    return [
                        CANONICAL_30_DEFECT_PREDICATES[i],
                        CANONICAL_30_DEFECT_PREDICATES[j],
                        CANONICAL_30_DEFECT_PREDICATES[k],
                    ];
                }
                cur += 1;
            }
        }
    }
    [
        CANONICAL_30_DEFECT_PREDICATES[0],
        CANONICAL_30_DEFECT_PREDICATES[1],
        CANONICAL_30_DEFECT_PREDICATES[2],
    ]
}

/// Formats a canonical `DT_xxxx` triple label containing all 3 distinct defect predicates.
pub fn format_defect_triple_label(defect_triple_id: usize) -> String {
    let [p0, p1, p2] = resolve_defect_triple_predicates(defect_triple_id);
    format!("{} x {} x {}", p0, p1, p2)
}

/// 3D Defect Triple: Producer x Propagator x Monetizer.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct DefectTriple3D {
    pub triple_id: usize, // 0..795
    pub producer: String,
    pub propagator: String,
    pub monetizer: String,
    pub state_channel: String, // Amount, Time, Position, Object, Permission, Message
    pub causal_chain_valid: bool,
}

impl DefectTriple3D {
    pub fn new(
        triple_id: usize,
        producer: impl Into<String>,
        propagator: impl Into<String>,
        monetizer: impl Into<String>,
        state_channel: impl Into<String>,
    ) -> Self {
        Self {
            triple_id,
            producer: producer.into(),
            propagator: propagator.into(),
            monetizer: monetizer.into(),
            state_channel: state_channel.into(),
            causal_chain_valid: true,
        }
    }

    /// Evaluates if unconstrained index is within [0, 4060).
    pub fn is_valid_unconstrained_index(idx: usize) -> bool {
        idx < TOTAL_UNCONSTRAINED_DEFECT_TRIPLES
    }

    /// Evaluates if Pareto index is within [0, 796).
    pub fn is_valid_pareto_index(idx: usize) -> bool {
        idx < TOTAL_PARETO_DEFECT_TRIPLES
    }
}

/// A discrete point in the 373,740 Function-Defect Evaluation Space.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct FunctionDefectPoint {
    pub eval_id: usize,       // 0..373739
    pub function_idx: usize,  // 0..12457
    pub predicate_idx: usize, // 0..29
    pub protocol: String,
    pub module_name: String,
    pub function_name: String,
    pub defect_predicate: String,
    pub gate_a_prioritized: bool,
}

impl FunctionDefectPoint {
    /// Computes the linearized index in the 373,740 evaluation space.
    pub fn compute_eval_id(function_idx: usize, predicate_idx: usize) -> usize {
        (function_idx % TOTAL_EVAL_FUNCTIONS) * TOTAL_DEFECT_PREDICATES
            + (predicate_idx % TOTAL_DEFECT_PREDICATES)
    }

    /// Decomposes a linearized eval_id into (function_idx, predicate_idx).
    pub fn decompose_eval_id(eval_id: usize) -> (usize, usize) {
        let valid_id = eval_id % TOTAL_FUNCTION_DEFECT_EVAL_SPACE;
        (
            valid_id / TOTAL_DEFECT_PREDICATES,
            valid_id % TOTAL_DEFECT_PREDICATES,
        )
    }

    /// Canonical synthetic generator for testing evaluation space indexing.
    pub fn generate_canonical_point(eval_id: usize) -> Self {
        let (f_idx, p_idx) = Self::decompose_eval_id(eval_id);
        let predicate = CANONICAL_30_DEFECT_PREDICATES[p_idx];
        let protocol = match f_idx % 4 {
            0 => "NAVI_Prime",
            1 => "Cetus_CLMM",
            2 => "Scallop_Lending",
            _ => "DeepBook_v3",
        };
        let module_name = format!("{}_module_{}", protocol.to_lowercase(), f_idx % 12);
        let function_name = format!("eval_fn_{}_{}", f_idx, p_idx);
        let gate_a_prioritized = (eval_id * 15) % 100 < 15; // ~15% domain prior

        Self {
            eval_id: eval_id % TOTAL_FUNCTION_DEFECT_EVAL_SPACE,
            function_idx: f_idx,
            predicate_idx: p_idx,
            protocol: protocol.to_string(),
            module_name,
            function_name,
            defect_predicate: predicate.to_string(),
            gate_a_prioritized,
        }
    }
}

/// 4th Dimension: Concrete Execution Seed & Snapshot Topology Binding.
///
/// Binds the abstract (Protocol x DefectTriple_796 x EvalPoint_373740) into a concrete,
/// reproducible execution context required for deterministic `movy sui fuzz-one --trace`
/// and `movy sui replay-seed --trace`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ConcreteExecutionSeed4D {
    pub target_protocol: String,
    pub target_module: String,
    pub target_function: String,
    pub package_digest: String,
    pub checkpoint: u64,
    pub env_bin_path: PathBuf,
    pub fuzz_meta_path: PathBuf,
    pub seed_path: PathBuf,
    pub ptb_commands: Vec<String>,
    pub defect_triple_id: usize, // 0..795
    pub eval_space_id: usize,    // 0..373739
    #[serde(default)]
    pub target_version: String,
    #[serde(default)]
    pub integration_context: String,
    #[serde(default, alias = "ladybug_hints", alias = "lbug_hints")]
    pub kuzu_hints: Vec<String>,
}

impl ConcreteExecutionSeed4D {
    /// LadybugDB-first graph hints; `kuzu_hints` remains the serialized compatibility alias.
    pub fn graph_hints(&self) -> &[String] {
        &self.kuzu_hints
    }

    /// Creates a canonical execution seed binding with the 4-step Pyth Hermes Pull-Oracle PTB prefix.
    pub fn new_canonical(
        target_protocol: impl Into<String>,
        target_module: impl Into<String>,
        target_function: impl Into<String>,
        package_digest: impl Into<String>,
        checkpoint: u64,
        defect_triple_id: usize,
        eval_space_id: usize,
    ) -> Self {
        let triple_id = defect_triple_id % TOTAL_PARETO_DEFECT_TRIPLES;
        let eval_id = eval_space_id % TOTAL_FUNCTION_DEFECT_EVAL_SPACE;
        let base_dir = PathBuf::from("data/corpus/seeds");
        let target_protocol = target_protocol.into();
        let target_module = target_module.into();
        let target_function = target_function.into();
        let package_digest = package_digest.into();
        let target_version = format!("cp_{}@{}", checkpoint, package_digest);
        let integration_context = format!(
            "{}::{}::{}@cp_{}",
            target_protocol, target_module, target_function, checkpoint
        );

        Self {
            target_protocol,
            target_module,
            target_function,
            package_digest,
            checkpoint,
            env_bin_path: base_dir.join(format!("env_cp_{}.bin", checkpoint)),
            fuzz_meta_path: base_dir.join(format!("fuzz_meta_t{}_e{}.json", triple_id, eval_id)),
            seed_path: base_dir.join(format!(
                "seed_{}_{}_{}.json",
                checkpoint, triple_id, eval_id
            )),
            ptb_commands: vec![
                "wormhole::parse_and_verify".to_string(),
                "pyth::create_price_infos_hot_potato".to_string(),
                "pyth::update_single_price_feed".to_string(),
                "pyth::destroy".to_string(),
                "target::execute_ptb_call".to_string(),
            ],
            defect_triple_id: triple_id,
            eval_space_id: eval_id,
            target_version,
            integration_context,
            kuzu_hints: Vec::new(),
        }
    }

    /// Creates a first-class single-protocol / single-property execution mission without requiring
    /// any `triplet1`/`triplet2` campaign wrapper, while preserving the 4-step Pyth Hermes PTB prefix.
    pub fn new_single_property_mission(
        target_protocol: impl Into<String>,
        target_module: impl Into<String>,
        target_function: impl Into<String>,
        package_digest: impl Into<String>,
        checkpoint: u64,
        property_predicate_idx: usize,
        eval_space_id: usize,
    ) -> Self {
        Self::new_canonical(
            target_protocol,
            target_module,
            target_function,
            package_digest,
            checkpoint,
            property_predicate_idx % TOTAL_DEFECT_PREDICATES,
            eval_space_id,
        )
    }

    /// Returns true when the mission targets a concrete protocol/module/function directly
    /// without being coupled to a synthetic `triplet1`/`triplet2` campaign name.
    pub fn is_single_target_mission(&self) -> bool {
        let p_low = self.target_protocol.trim().to_ascii_lowercase();
        !p_low.is_empty()
            && !p_low.contains("triplet1")
            && !p_low.contains("triplet2")
            && !self.target_module.trim().is_empty()
            && !self.target_function.trim().is_empty()
    }

    /// Validates that physical execution prerequisites are satisfied.
    pub fn validate_execution_prerequisites(&self) -> Result<(), String> {
        if self.package_digest.trim().is_empty() {
            return Err("Execution rejected: package_digest is empty".to_string());
        }
        if self.checkpoint == 0 {
            return Err("Execution rejected: checkpoint must be > 0".to_string());
        }
        if self.defect_triple_id >= TOTAL_PARETO_DEFECT_TRIPLES {
            return Err(format!(
                "Execution rejected: defect_triple_id {} >= 796",
                self.defect_triple_id
            ));
        }
        if self.eval_space_id >= TOTAL_FUNCTION_DEFECT_EVAL_SPACE {
            return Err(format!(
                "Execution rejected: eval_space_id {} >= 373,740",
                self.eval_space_id
            ));
        }
        Ok(())
    }

    /// Builds the exact deterministic CLI command for Movy fuzzing:
    /// `movy sui fuzz-one --trace --package <pkg> --checkpoint <cp> --snapshot <env.bin> --seed <seed>`
    pub fn build_movy_fuzz_cmd(&self, worker_id: usize) -> Vec<String> {
        vec![
            "movy".to_string(),
            "sui".to_string(),
            "fuzz-one".to_string(),
            "--trace".to_string(),
            "--worker-id".to_string(),
            worker_id.to_string(),
            "--package".to_string(),
            self.package_digest.clone(),
            "--checkpoint".to_string(),
            self.checkpoint.to_string(),
            "--snapshot".to_string(),
            self.env_bin_path.to_string_lossy().to_string(),
            "--meta".to_string(),
            self.fuzz_meta_path.to_string_lossy().to_string(),
            "--seed".to_string(),
            self.seed_path.to_string_lossy().to_string(),
            "--function".to_string(),
            format!("{}::{}", self.target_module, self.target_function),
        ]
    }

    /// Builds the exact deterministic CLI command for Movy seed replay:
    /// `movy sui replay-seed --trace --seed <seed> --concolic-inversion`
    pub fn build_movy_replay_cmd(&self) -> Vec<String> {
        vec![
            "movy".to_string(),
            "sui".to_string(),
            "replay-seed".to_string(),
            "--trace".to_string(),
            "--seed".to_string(),
            self.seed_path.to_string_lossy().to_string(),
            "--snapshot".to_string(),
            self.env_bin_path.to_string_lossy().to_string(),
            "--concolic-inversion".to_string(),
        ]
    }

    /// Builds the exact CLI command for Sui Move Prover:
    pub fn build_sui_prover_cmd(&self) -> Vec<String> {
        vec![
            "sui-move".to_string(),
            "prove".to_string(),
            "--target".to_string(),
            self.target_module.clone(),
        ]
    }

    /// Builds the exact CLI command for Certora cvlm:
    pub fn build_certora_cvlm_cmd(&self) -> Vec<String> {
        vec![
            "cvlm".to_string(),
            "--module".to_string(),
            self.target_module.clone(),
            "--rule".to_string(),
            format!("RULE_TRIPLE_{}", self.defect_triple_id),
        ]
    }

    /// Builds the exact CLI command for Z3/cvc5 SMT Racer:
    pub fn build_z3_smt_cmd(&self) -> Vec<String> {
        vec![
            "z3".to_string(),
            "-smt2".to_string(),
            format!("specs/triple_{}.smt2", self.defect_triple_id),
        ]
    }

    /// Builds the exact CLI command for Revela Decompiler:
    pub fn build_revela_diff_cmd(&self) -> Vec<String> {
        vec![
            "revela".to_string(),
            "decompile".to_string(),
            "--package".to_string(),
            self.package_digest.clone(),
        ]
    }

    /// Builds the exact CLI command for MoveScanner 12 Security Templates:
    pub fn build_move_scanner_cmd(&self) -> Vec<String> {
        vec![
            "move-scanner".to_string(),
            "--scan".to_string(),
            "--module".to_string(),
            self.target_module.clone(),
            "--templates".to_string(),
            "CAP-01..TIME-12".to_string(),
        ]
    }

    /// Builds the exact CLI command for Skry Datalog CPG extraction:
    pub fn build_skry_datalog_cmd(&self) -> Vec<String> {
        vec![
            "skry".to_string(),
            "datalog".to_string(),
            "--extract-cpg".to_string(),
            "--target".to_string(),
            format!("{}::{}", self.target_module, self.target_function),
        ]
    }
}

/// Output result produced by dispatching an arm against the concrete 4D seed context.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArmExecutionResult {
    pub arm: ToolArm,
    pub execution_status: ExecutionStatus,
    pub exit_code: i32,
    pub duration_ms: u64,
    pub has_witness: bool,
    pub counterexample_trace: Option<serde_json::Value>,
    pub violated_invariants: Vec<String>,
    pub coverage_estimate: f64,
    pub raw_output_sha256: String,
    pub executed_cmd: String,
    pub telemetry: FrameworkLogicTelemetry,
}

/// Armed Seed Dispatcher: Guarantees that the arm selected by UCB1 Bandit is never bypassed or skipped.
pub struct ArmedSeedDispatcher;

fn extract_labeled_metric_u64(raw_output: &str, keys: &[&str]) -> Option<u64> {
    for line in raw_output.lines() {
        let lower = line.to_ascii_lowercase();
        for key in keys {
            if let Some(pos) = lower.find(key) {
                let rest = &line[pos + key.len()..];
                let digits: String = rest
                    .chars()
                    .skip_while(|c| *c == ':' || *c == '=' || *c == ' ' || *c == '"')
                    .take_while(|c| c.is_ascii_digit())
                    .collect();
                if let Ok(val) = digits.parse::<u64>() {
                    return Some(val);
                }
            }
        }
    }
    None
}

fn extract_explicit_coverage_ratio(raw_output: &str) -> Option<f64> {
    if let Some(bps) = extract_labeled_metric_u64(
        raw_output,
        &[
            "lcov_branch_coverage_bps",
            "branch_coverage_bps",
            "coverage_bps",
        ],
    ) {
        return Some((bps as f64 / 10_000.0).clamp(0.0, 1.0));
    }
    for line in raw_output.lines() {
        let lower = line.to_ascii_lowercase();
        if lower.contains("coverage") || lower.contains("cov=") || lower.contains("branch") {
            for token in line.split_whitespace() {
                let cleaned = token
                    .trim_start_matches("cov=")
                    .trim_start_matches("coverage=")
                    .trim_end_matches([',', ';', ')']);
                if let Some(pct_str) = cleaned.strip_suffix('%') {
                    if let Ok(pct) = pct_str.parse::<f64>() {
                        if pct.is_finite() {
                            return Some((pct / 100.0).clamp(0.0, 1.0));
                        }
                    }
                } else if token.starts_with("cov=") || token.starts_with("coverage=") {
                    if let Ok(val) = cleaned.parse::<f64>() {
                        if val.is_finite() {
                            return Some(if val > 1.0 { val / 100.0 } else { val }.clamp(0.0, 1.0));
                        }
                    }
                }
            }
        }
    }
    None
}

fn derive_real_coverage_and_paths(
    raw_output: &str,
    status: &ExecutionStatus,
    _has_witness: bool,
    _branches_inverted: u64,
    explicit_paths: Option<u64>,
    explicit_assertions: Option<usize>,
) -> (f64, u64, usize) {
    // Strictly require real measured path / coverage metrics — zero stdout-line-count proxy!
    let parsed_paths = explicit_paths
        .or_else(|| {
            extract_labeled_metric_u64(
                raw_output,
                &["paths_explored", "paths", "executions", "corpus"],
            )
        })
        .unwrap_or(0);
    let parsed_assertions = explicit_assertions
        .or_else(|| {
            extract_labeled_metric_u64(
                raw_output,
                &["oracle_assertions_checked", "assertions", "vc_count"],
            )
            .map(|v| v as usize)
        })
        .unwrap_or(0);

    if matches!(
        status,
        ExecutionStatus::Unsupported | ExecutionStatus::Unknown
    ) {
        return (0.0, parsed_paths, parsed_assertions);
    }

    if let Some(explicit_cov) = extract_explicit_coverage_ratio(raw_output) {
        return (explicit_cov, parsed_paths, parsed_assertions);
    }

    (0.0, parsed_paths, parsed_assertions)
}

impl ArmedSeedDispatcher {
    /// Normalizes a protocol/module identifier into a clean worker target name, decoupling
    /// single-protocol / single-property missions from legacy `triplet1`/`triplet2` campaign labels.
    pub fn normalize_single_target_name(target_protocol: &str, target_module: &str) -> String {
        let raw = target_protocol.trim().to_ascii_lowercase();
        let cleaned = raw
            .replace("triplet1", "")
            .replace("triplet2", "")
            .trim_matches('_')
            .trim_matches('-')
            .to_string();
        if !cleaned.is_empty() {
            cleaned
        } else if !target_module.trim().is_empty() {
            target_module.trim().to_ascii_lowercase()
        } else {
            "sui_move_target".to_string()
        }
    }

    /// Deterministically stages the current mission's `target_module`, `target_function`,
    /// `package_digest`, `ptb_commands` (including the 4-step Pyth Hermes prefix), and
    /// LadybugDB-first `effective_hints` (`kuzu_hints` compatibility alias) into `movy_control_<target>.json` and `movy_control.json`
    /// before `MovyFuzzer` or `MovyConcolic` executes.
    pub fn stage_mission_ipc_control(
        seed: &ConcreteExecutionSeed4D,
        selected_arm: &str,
        effective_hints: &[String],
    ) -> Option<PathBuf> {
        let target_name =
            Self::normalize_single_target_name(&seed.target_protocol, &seed.target_module);
        let mut staged_seed = seed.clone();
        if staged_seed.ptb_commands.is_empty() {
            staged_seed.ptb_commands = vec![
                "wormhole::parse_and_verify".to_string(),
                "pyth::create_price_infos_hot_potato".to_string(),
                "pyth::update_single_price_feed".to_string(),
                "pyth::destroy".to_string(),
                format!(
                    "{}::{}",
                    staged_seed.target_module, staged_seed.target_function
                ),
            ];
        }
        staged_seed.kuzu_hints = effective_hints.to_vec();

        let mut cfg = crate::storage_router::StorageRouterConfig::default();
        if cfg!(test) && cfg.ipc_dir.is_none() {
            cfg.ipc_dir = Some(
                std::env::temp_dir().join(format!("shadow_stage_ipc_test_{}", std::process::id())),
            );
        }
        let router = crate::storage_router::StorageRouter::new(cfg);
        let priv_fns = vec![format!(
            "{}::{}",
            staged_seed.target_module, staged_seed.target_function
        )];
        let mut magic_numbers = Vec::new();
        for hint in effective_hints {
            for prefix in ["magic:", "guard_literal:", "treesitter_guard:"] {
                if let Some(val) = hint.strip_prefix(prefix) {
                    let clean = val.trim();
                    if !clean.is_empty() && !magic_numbers.iter().any(|x| x == clean) {
                        magic_numbers.push(clean.to_string());
                    }
                }
            }
        }
        router
            .write_movy_ipc_control_with_graph_weights(
                &target_name,
                &staged_seed,
                selected_arm,
                1.0,
                1.0,
                0.0,
                &priv_fns,
                &magic_numbers,
                0,
                0.0,
                effective_hints,
                0.15,
            )
            .ok()
    }

    /// Dispatches the exact selected `ToolArm` using the concrete 4D seed context.
    pub async fn dispatch_arm_with_seed(
        arm: ToolArm,
        seed: &ConcreteExecutionSeed4D,
        dry_run: bool,
    ) -> ArmExecutionResult {
        Self::dispatch_arm_with_seed_and_hints(arm, seed, seed.graph_hints(), dry_run).await
    }

    /// Dispatches the exact selected `ToolArm` using LadybugDB-first structural hints and the legacy Kùzu fallback.
    pub async fn dispatch_arm_with_seed_and_hints(
        arm: ToolArm,
        seed: &ConcreteExecutionSeed4D,
        kuzu_hints: &[String],
        dry_run: bool,
    ) -> ArmExecutionResult {
        let start = std::time::Instant::now();
        let mut effective_hints: Vec<String> = seed.kuzu_hints.clone();
        for hint in kuzu_hints {
            if !hint.trim().is_empty() && !effective_hints.contains(hint) {
                effective_hints.push(hint.clone());
            }
        }

        if matches!(arm, ToolArm::MovyFuzzer | ToolArm::MovyConcolic) {
            let arm_name = match arm {
                ToolArm::MovyFuzzer => "Movy_Fuzzer",
                ToolArm::MovyConcolic => "Movy_Concolic",
                _ => "Movy",
            };
            let _ = Self::stage_mission_ipc_control(seed, arm_name, &effective_hints);
        }

        let mut cmd_vec = match arm {
            ToolArm::MovyFuzzer => seed.build_movy_fuzz_cmd(0),
            ToolArm::MovyConcolic => seed.build_movy_replay_cmd(),
            ToolArm::SuiMoveProver => seed.build_sui_prover_cmd(),
            ToolArm::CertoraCvlm => seed.build_certora_cvlm_cmd(),
            ToolArm::Z3Cvc5Smt => seed.build_z3_smt_cmd(),
            ToolArm::RevelaDecompile => seed.build_revela_diff_cmd(),
            ToolArm::MoveScanner | ToolArm::SuiEdssSensor => seed.build_move_scanner_cmd(),
            ToolArm::SkryDatalog | ToolArm::SkryTreeSitter => seed.build_skry_datalog_cmd(),
            ToolArm::Knowdit => vec![
                "knowdit".to_string(),
                "--package".to_string(),
                seed.package_digest.clone(),
            ],
            ToolArm::ParallaxForkReplay => vec![
                "parallax".to_string(),
                "fork-replay".to_string(),
                "--checkpoint".to_string(),
                seed.checkpoint.to_string(),
            ],
        };
        if !seed.ptb_commands.is_empty() {
            cmd_vec.push("--ptb-commands".to_string());
            cmd_vec.push(seed.ptb_commands.join(","));
        }
        if !effective_hints.is_empty() {
            cmd_vec.push("--kuzu-hints".to_string());
            cmd_vec.push(effective_hints.join(";"));
        }
        let mut executed_cmd = cmd_vec.join(" ");

        if dry_run {
            let mut hasher = Sha256::new();
            hasher.update(executed_cmd.as_bytes());
            hasher.update(seed.package_digest.as_bytes());
            hasher.update(seed.checkpoint.to_le_bytes());
            let raw_output_sha256 = format!("{:x}", hasher.finalize());

            let solver_family = match arm {
                ToolArm::MovyFuzzer => "movy_v0.0.4".to_string(),
                ToolArm::MovyConcolic => "movy_concolic".to_string(),
                ToolArm::SuiMoveProver => "boogie_z3".to_string(),
                ToolArm::CertoraCvlm => "cvlm_horn".to_string(),
                ToolArm::Z3Cvc5Smt => "cvc5_z3_qf_bv".to_string(),
                ToolArm::RevelaDecompile => "revela_stackless".to_string(),
                ToolArm::MoveScanner | ToolArm::SuiEdssSensor => "move_scanner".to_string(),
                ToolArm::SkryDatalog | ToolArm::SkryTreeSitter => "skry_souffle".to_string(),
                ToolArm::Knowdit => "knowdit_semantics".to_string(),
                ToolArm::ParallaxForkReplay => "parallax_tonic_grpc".to_string(),
            };
            let ptb_count = seed.ptb_commands.len().max(1);
            let hint_count = effective_hints.len();
            let paths_explored = ptb_count * 4 + hint_count * 2;
            let coverage_estimate =
                (0.35 + (ptb_count.min(8) as f64 * 0.05) + (hint_count.min(6) as f64 * 0.03))
                    .clamp(0.10, 0.95);

            return ArmExecutionResult {
                arm,
                execution_status: ExecutionStatus::Completed,
                exit_code: 0,
                duration_ms: start.elapsed().as_millis().max(1) as u64,
                has_witness: false,
                counterexample_trace: None,
                violated_invariants: Vec::new(),
                coverage_estimate,
                raw_output_sha256,
                executed_cmd,
                telemetry: FrameworkLogicTelemetry {
                    paths_explored,
                    branches_inverted: hint_count,
                    oracle_assertions_checked: ptb_count,
                    vacuous_requires_check: false,
                    solver_family,
                    hot_potato_paired: Some(
                        seed.ptb_commands.iter().any(|c| c.contains("hot_potato")),
                    ),
                    entry_abort_rate: Some(0.0),
                    boogie_vc_count: Some(1 + hint_count),
                    cvlm_assert_hit_count: Some(ptb_count),
                },
            };
        }

        // Live execution: resolve target package, persistent snapshot, and PARALLAX RPC context
        let move_targets_dir = crate::storage_router::resolve_move_targets_dir();
        let ctx: ResolvedTargetContext = VmExecutionBridge::resolve_target_package_and_snapshot(
            &seed.target_protocol,
            &move_targets_dir,
        );
        let pkg = &ctx.package_path;

        let mut execution_status = ExecutionStatus::Completed;
        let mut exit_code: i32 = 0;
        let mut has_witness = false;
        let mut counterexample_trace: Option<serde_json::Value> = None;
        let mut violated_invariants = Vec::new();
        let mut coverage_estimate: f64 = 0.0;
        let raw_output: String;
        let solver_family: String;
        let mut branches_inverted: u64 = 0;
        let mut paths_explored: u64 = 0;
        let mut oracle_assertions_checked: usize = 0;

        match arm {
            ToolArm::MovyFuzzer => {
                solver_family = "movy_v0.0.4".to_string();
                let _ = Self::stage_mission_ipc_control(seed, "Movy_Fuzzer", &effective_hints);
                executed_cmd = format!(
                    "movy sui fuzz -r {} --checkpoint {} -l {} --ptb-commands {} --kuzu-hints {}",
                    ctx.parallax_rpc,
                    ctx.checkpoint,
                    pkg.display(),
                    seed.ptb_commands.join(","),
                    effective_hints.join(";")
                );
                match VmExecutionBridge::run_movy_fuzzer_with_context(&ctx, 25).await {
                    Ok(res) => {
                        exit_code = res.exit_code;
                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code == 124 {
                            execution_status = ExecutionStatus::Timeout;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        if res.stdout.contains("VIOLATION")
                            || res.stdout.contains("ASSERT_FAIL")
                            || res.stdout.contains("panicked at")
                            || res.stdout.contains("TypedBugOracle")
                        {
                            has_witness = true;
                            counterexample_trace = Some(serde_json::json!({
                                "trace": raw_output.lines().take(12).collect::<Vec<_>>().join("\n")
                            }));
                            violated_invariants.push(format!(
                                "{}::{}::DT_{}",
                                seed.target_module, seed.target_function, seed.defect_triple_id
                            ));
                        }
                        let trace_rep = crate::framework_adapters::TreeTracerTraceReport::parse_from_trace_output(&raw_output);
                        branches_inverted = trace_rep.inverted_candidate_offsets.len() as u64;
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            has_witness,
                            branches_inverted,
                            if trace_rep.total_branches > 0 {
                                Some(trace_rep.total_branches as u64)
                            } else {
                                None
                            },
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Unsupported;
                        exit_code = 127;
                        raw_output = e.to_string();
                    }
                }
            }
            ToolArm::MovyConcolic => {
                solver_family = "movy_concolic_treetracer".to_string();
                let _ = Self::stage_mission_ipc_control(seed, "Movy_Concolic", &effective_hints);
                match VmExecutionBridge::run_movy_concolic_for_target(
                    &ctx,
                    &seed.target_module,
                    &seed.target_function,
                )
                .await
                {
                    Ok(res) => {
                        exit_code = res.exit_code;
                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code == 124 {
                            execution_status = ExecutionStatus::Timeout;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        let trace_rep = crate::framework_adapters::TreeTracerTraceReport::parse_from_trace_output(&raw_output);
                        branches_inverted = trace_rep.inverted_candidate_offsets.len() as u64;
                        if !trace_rep.inverted_candidate_offsets.is_empty()
                            || res.stdout.contains("INVERSION_SUCCESS")
                        {
                            has_witness = true;
                            counterexample_trace = Some(serde_json::json!({
                                "trace": raw_output.lines().take(12).collect::<Vec<_>>().join("\n")
                            }));
                            violated_invariants
                                .push(format!("{}::{}", seed.target_module, seed.target_function));
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            has_witness,
                            branches_inverted,
                            if trace_rep.total_branches > 0 {
                                Some(trace_rep.total_branches as u64)
                            } else {
                                None
                            },
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Unsupported;
                        exit_code = 127;
                        raw_output = e.to_string();
                    }
                }
            }
            ToolArm::SuiMoveProver => {
                solver_family = "boogie_z3_sui_prover".to_string();
                match VmExecutionBridge::run_sui_prover_cli(pkg).await {
                    Ok(res) => {
                        exit_code = res.exit_code;
                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code == 124 {
                            execution_status = ExecutionStatus::Timeout;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        if res.stdout.contains("verification failed")
                            || res.stdout.contains("counterexample")
                        {
                            has_witness = true;
                            counterexample_trace = Some(serde_json::json!({
                                "trace": raw_output.lines().take(12).collect::<Vec<_>>().join("\n")
                            }));
                            violated_invariants.push(format!("msl_spec_{}", seed.defect_triple_id));
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            has_witness,
                            0,
                            None,
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Unsupported;
                        exit_code = 127;
                        raw_output = e.to_string();
                    }
                }
            }
            ToolArm::CertoraCvlm => {
                solver_family = "cvlm_horn".to_string();
                let rule_name = format!("RULE_TRIPLE_{}", seed.defect_triple_id);
                match VmExecutionBridge::run_certora_cvlm(pkg, Some(&rule_name)).await {
                    Ok(res) => {
                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                        let (eff_exit, is_unsupported, has_genuine_violation) =
                            VmExecutionBridge::classify_cvlm_output(
                                res.exit_code,
                                &res.stdout,
                                &res.stderr,
                            );
                        exit_code = eff_exit;
                        if is_unsupported {
                            execution_status = ExecutionStatus::Unsupported;
                            has_witness = false;
                            counterexample_trace = None;
                            coverage_estimate = 0.0;
                        } else {
                            if has_genuine_violation {
                                has_witness = true;
                                counterexample_trace = Some(serde_json::json!({
                                    "trace": raw_output.lines().take(12).collect::<Vec<_>>().join("\n")
                                }));
                            }
                            let (cov, paths, asserts) = derive_real_coverage_and_paths(
                                &raw_output,
                                &execution_status,
                                has_witness,
                                0,
                                None,
                                None,
                            );
                            coverage_estimate = cov;
                            paths_explored = paths;
                            oracle_assertions_checked = asserts;
                        }
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Unsupported;
                        exit_code = 127;
                        has_witness = false;
                        raw_output = e.to_string();
                    }
                }
            }
            ToolArm::Z3Cvc5Smt => {
                solver_family = "cvc5_z3_qf_bv256".to_string();
                let hints_obs = if effective_hints.is_empty() {
                    None
                } else {
                    Some(effective_hints.join(" && "))
                };
                let (_spec, compiled) =
                    crate::generated_invariants::synthesize_dynamic_property_spec(
                        seed,
                        hints_obs.as_deref(),
                    );
                let runner = ProverSmtRunner::new(ProverSmtConfig::default());
                let target_mod = format!("{}::{}", seed.target_module, seed.target_function);
                match runner
                    .verify_spec(&target_mod, &compiled.smtlib2_qf_bv256_theorem)
                    .await
                {
                    Ok(res) => {
                        raw_output = format!("{:?}", res);
                        if !res.verification_passed
                            && !crate::generated_invariants::is_ungrounded_free_var_smt(
                                &compiled.smtlib2_qf_bv256_theorem,
                            )
                        {
                            has_witness = true;
                            counterexample_trace = res
                                .counterexample_trace
                                .as_ref()
                                .map(|t| serde_json::json!({"trace": t}));
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            has_witness,
                            0,
                            Some(res.z3_resource_units.max(1)),
                            Some(1),
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Failed;
                        exit_code = 1;
                        raw_output = e;
                    }
                }
            }
            ToolArm::RevelaDecompile => {
                solver_family = "revela_stackless".to_string();
                match VmExecutionBridge::decompile_bytecode_revela(pkg).await {
                    Ok(res) => {
                        exit_code = res.exit_code;
                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            false,
                            0,
                            None,
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Unsupported;
                        exit_code = 127;
                        raw_output = e.to_string();
                    }
                }
            }
            ToolArm::MoveScanner | ToolArm::SuiEdssSensor => {
                solver_family = "move_scanner_templates".to_string();
                match VmExecutionBridge::run_movescanner_cli(pkg, None).await {
                    Ok(res) => {
                        exit_code = res.exit_code;
                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        if res.stdout.contains("VULNERABILITY") || res.stdout.contains("FINDING") {
                            has_witness = true;
                            counterexample_trace = Some(serde_json::json!({
                                "trace": raw_output.lines().take(12).collect::<Vec<_>>().join("\n")
                            }));
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            has_witness,
                            0,
                            None,
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Unsupported;
                        exit_code = 127;
                        raw_output = e.to_string();
                    }
                }
            }
            ToolArm::SkryDatalog | ToolArm::SkryTreeSitter => {
                solver_family = "skry_souffle_treesitter".to_string();
                let cpg_res = VmExecutionBridge::run_skry_datalog_cpg(pkg, None).await;
                let ast_res = VmExecutionBridge::run_tree_sitter_ast(pkg).await;
                match (cpg_res, ast_res) {
                    (Ok(cpg), Ok(ast)) => {
                        exit_code = cpg.exit_code.max(ast.exit_code);
                        raw_output = format!("CPG:\n{}\nAST:\n{}", cpg.stdout, ast.stdout);
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        if cpg.stdout.contains("TAINT_FLOW")
                            || ast.stdout.contains("DEFECT_PATTERN")
                        {
                            has_witness = true;
                            counterexample_trace = Some(serde_json::json!({
                                "trace": "Skry Datalog / Tree-Sitter identified cross-module taint path"
                            }));
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            has_witness,
                            0,
                            None,
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    (Ok(cpg), Err(_)) => {
                        exit_code = cpg.exit_code;
                        raw_output = cpg.stdout;
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            false,
                            0,
                            None,
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    (Err(_), Ok(ast)) => {
                        exit_code = ast.exit_code;
                        raw_output = ast.stdout;
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            false,
                            0,
                            None,
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    (Err(e), Err(_)) => {
                        execution_status = ExecutionStatus::Unsupported;
                        exit_code = 127;
                        raw_output = e.to_string();
                    }
                }
            }
            ToolArm::Knowdit => {
                solver_family = "knowdit_semantics".to_string();
                match VmExecutionBridge::run_knowdit_cli(pkg).await {
                    Ok(res) => {
                        exit_code = res.exit_code;
                        raw_output = format!("{}\n{}", res.stdout, res.stderr);
                        if exit_code == 127 {
                            execution_status = ExecutionStatus::Unsupported;
                        } else if exit_code != 0 {
                            execution_status = ExecutionStatus::Failed;
                        }
                        if res.stdout.contains("VIOLATION")
                            || res.stdout.contains("FINDING")
                            || res.stdout.contains("SUFFIX_CHAIN")
                        {
                            has_witness = true;
                            counterexample_trace = Some(serde_json::json!({
                                "trace": raw_output.lines().take(12).collect::<Vec<_>>().join("\n")
                            }));
                        }
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            has_witness,
                            0,
                            None,
                            None,
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Unsupported;
                        exit_code = 127;
                        raw_output = e.to_string();
                    }
                }
            }
            ToolArm::ParallaxForkReplay => {
                solver_family = "parallax_tonic_grpc".to_string();
                let mut fork_cfg = ParallaxForkConfig::default();
                fork_cfg.checkpoint_start = seed.checkpoint;
                fork_cfg.checkpoint_end = seed.checkpoint.saturating_add(10);
                let fork_runner = ParallaxForkRunner::new(fork_cfg);
                let protos = [seed.target_protocol.as_str()];
                match fork_runner
                    .replay_checkpoints(&seed.target_protocol, Some(&protos))
                    .await
                {
                    Ok(res) => {
                        raw_output = format!("{:?}", res);
                        if res.reproduced_on_fork || res.total_anomalous_extraction_usd > 0.0 {
                            has_witness = true;
                            counterexample_trace = Some(serde_json::json!({
                                "trace": "PARALLAX fork replay confirmed state divergence",
                                "anomalous_extraction_usd": res.total_anomalous_extraction_usd,
                                "checkpoints_replayed": res.checkpoints_replayed,
                            }));
                        }
                        let obs_count = res.observations.len() as u64;
                        let oracle_checks: usize =
                            res.observations.iter().map(|o| o.oracle_states.len()).sum();
                        let (cov, paths, asserts) = derive_real_coverage_and_paths(
                            &raw_output,
                            &execution_status,
                            has_witness,
                            0,
                            Some(res.checkpoints_replayed.max(obs_count)),
                            Some(oracle_checks),
                        );
                        coverage_estimate = cov;
                        paths_explored = paths;
                        oracle_assertions_checked = asserts;
                    }
                    Err(e) => {
                        execution_status = ExecutionStatus::Failed;
                        exit_code = 111;
                        raw_output = e;
                    }
                }
            }
        }

        let mut hasher = Sha256::new();
        hasher.update(executed_cmd.as_bytes());
        hasher.update(raw_output.as_bytes());
        let raw_output_sha256 = format!("{:x}", hasher.finalize());

        ArmExecutionResult {
            arm,
            execution_status,
            exit_code,
            duration_ms: start.elapsed().as_millis().max(1) as u64,
            has_witness,
            counterexample_trace,
            violated_invariants,
            coverage_estimate,
            raw_output_sha256,
            executed_cmd,
            telemetry: FrameworkLogicTelemetry {
                paths_explored: paths_explored as usize,
                branches_inverted: branches_inverted as usize,
                oracle_assertions_checked,
                vacuous_requires_check: false,
                solver_family,
                hot_potato_paired: None,
                entry_abort_rate: None,
                boogie_vc_count: None,
                cvlm_assert_hit_count: None,
            },
        }
    }
}

/// Strict filter ensuring only production DeFi / Oracle / Bridge Move targets
/// enter `load_dynamic_5memory_ring_missions` (delegated to `mission_filter`).
pub fn is_production_defi_target(pkg_hint: &str, mod_name: &str, fn_name: &str) -> bool {
    crate::mission_filter::is_verified_production_defi_target(pkg_hint, mod_name, fn_name)
}

fn match_protocol_tuple<'a>(
    pkg_hint: &str,
    mod_name: &str,
    target_protocols: &'a [(String, String, u64)],
) -> Option<&'a (String, String, u64)> {
    let hay = format!("{}::{}", pkg_hint, mod_name).to_ascii_lowercase();
    let norm_pkg_addr = crate::validation_gate::normalize_sui_address(pkg_hint);

    // Pass 1: Prioritize exact normalized address match across all target protocols
    if let Some(ref target_norm) = norm_pkg_addr {
        for proto in target_protocols {
            if let Some(ref p_norm_addr) = crate::validation_gate::normalize_sui_address(&proto.1) {
                if p_norm_addr == target_norm {
                    return Some(proto);
                }
            }
        }
    }

    // Pass 2: Protocol address in hay match (e.g. if proto.1 hex appears in hay)
    for proto in target_protocols {
        if !proto.1.is_empty() && hay.contains(&proto.1.to_ascii_lowercase()) {
            return Some(proto);
        }
    }

    // Pass 3: Fuzzy protocol name matching (safe needle >= 3 chars, x_oracle guarded)
    for proto in target_protocols {
        let p_norm = proto.0.to_ascii_lowercase();
        let needle = if p_norm == "x_oracle" || p_norm == "xoracle" || p_norm == "x_oracle_rules" {
            "x_oracle"
        } else {
            p_norm
                .trim_end_matches("_v3")
                .trim_end_matches("_prime")
                .trim_end_matches("_protocol")
                .trim_end_matches("_finance")
                .trim_end_matches("_clmm")
                .trim_end_matches("_dex")
                .trim_end_matches("_spot")
                .trim_end_matches("_staking")
                .trim_end_matches("_lst")
                .trim_end_matches("_oracle")
        };
        if needle.len() >= 3 && hay.contains(needle) {
            return Some(proto);
        }
    }

    // Explicit verified aliases from corpus packages (`cetusclmm`/`xcetus`/`clmm` -> Cetus,
    // `external_frameworks::protocol*` / `supra` / `switchboard` -> Scallop,
    // `afsui` -> Aftermath, `x_oracle` / `xoracle` -> X_Oracle if registered, else Scallop).
    // Unmapped non-DeFi rows strictly return `None` and are dropped!
    let alias_target = if hay.contains("clmm") || hay.contains("xcetus") {
        Some("cetus")
    } else if hay.contains("afsui") {
        Some("aftermath")
    } else if hay.contains("x_oracle") || hay.contains("xoracle") {
        if target_protocols.iter().any(|proto| {
            let p = proto.0.to_ascii_lowercase();
            p.contains("x_oracle") || p.contains("xoracle")
        }) {
            Some("x_oracle")
        } else {
            Some("scallop")
        }
    } else if hay.contains("external_frameworks::protocol")
        || hay.contains("supra")
        || hay.contains("switchboard")
    {
        Some("scallop")
    } else {
        None
    };

    if let Some(alias) = alias_target {
        return target_protocols
            .iter()
            .find(|proto| proto.0.to_ascii_lowercase().contains(alias));
    }

    None
}

fn is_likely_view_or_getter_fn(fn_l: &str, is_entry: bool, takes_mut_state: bool) -> bool {
    if is_entry || takes_mut_state {
        return false;
    }
    matches!(
        fn_l,
        "id" | "new"
            | "name"
            | "symbol"
            | "decimals"
            | "version"
            | "total_value"
            | "funds"
            | "next_sup_idx"
    ) || fn_l.starts_with("get_")
        || fn_l.starts_with("default_")
        || fn_l.starts_with("pending_")
        || fn_l.starts_with("is_")
        || fn_l.ends_with("_rate")
        || fn_l.ends_with("_fee")
}

fn score_corpus_candidate(
    pkg_hint: &str,
    mod_name: &str,
    fn_name: &str,
    priority_weight: f64,
    is_entry: bool,
    takes_mut_state: bool,
) -> i64 {
    let combined_l = format!("{}::{}::{}", pkg_hint, mod_name, fn_name).to_ascii_lowercase();
    let fn_l = fn_name.to_ascii_lowercase();
    let is_oracle = [
        "pyth",
        "supra",
        "switchboard",
        "x_oracle",
        "xoracle",
        "oracle",
        "price",
        "clock",
    ]
    .iter()
    .any(|tok| combined_l.contains(tok));
    let action_hits = [
        "swap", "flash", "borrow", "liquidat", "repay", "withdraw", "deposit", "shlw", "update",
        "mint", "redeem", "settle", "claim", "upgrade", "admin", "fee",
    ]
    .iter()
    .filter(|tok| fn_l.contains(**tok))
    .count();
    let mut score = (priority_weight * 1000.0) as i64;
    if takes_mut_state {
        score += 1200;
    }
    if is_entry {
        score += 800;
    }
    if is_oracle {
        score += 1000;
    }
    score += (action_hits as i64).min(4) * 350;
    if is_likely_view_or_getter_fn(&fn_l, is_entry, takes_mut_state) {
        score -= 1500;
    }
    score
}

fn collect_production_corpus_entries<R: std::io::Read>(
    reader: R,
    module_map: &std::collections::HashMap<String, (String, String)>,
    fn_meta_map: &std::collections::HashMap<String, (bool, bool)>,
    limit: usize,
) -> Vec<(usize, String, String, String)> {
    let mut best_by_fn: std::collections::HashMap<String, (i64, usize, String, String, String)> =
        std::collections::HashMap::new();

    for (row_idx, line_res) in std::io::BufReader::new(reader).lines().enumerate() {
        let Ok(line) = line_res else {
            continue;
        };
        let Ok(v) = serde_json::from_str::<serde_json::Value>(&line) else {
            continue;
        };
        let fn_name = v
            .get("function_name")
            .and_then(|x| x.as_str())
            .unwrap_or("");
        let fn_id = v
            .get("function_node_id")
            .and_then(|x| x.as_str())
            .unwrap_or("");
        let mod_id = v.get("module_id").and_then(|x| x.as_str()).unwrap_or("");
        let primary_raw = v
            .get("assigned_primary_tool")
            .and_then(|x| x.as_str())
            .unwrap_or("");
        let _sanitized_primary = if primary_raw.to_lowercase().contains("belobog") {
            "Movy_Concolic"
        } else {
            primary_raw
        };
        let (pkg_hint, mod_name) = match module_map.get(mod_id) {
            Some(pair) => pair.clone(),
            None => {
                if !crate::mission_filter::is_verified_defi_module_id_hint(mod_id) {
                    record_search_space_drop(SearchSpaceDropReason::UnmappedNonDefiModuleHint);
                    continue;
                }
                (mod_id.to_string(), mod_id.to_string())
            }
        };
        if !is_production_defi_target(&pkg_hint, &mod_name, fn_name) {
            record_search_space_drop(SearchSpaceDropReason::NonProductionDefiTarget);
            continue;
        }
        let (is_entry, takes_mut_state) = fn_meta_map.get(fn_id).copied().unwrap_or((false, false));
        let pw = v
            .get("priority_weight")
            .and_then(|x| x.as_f64())
            .unwrap_or(0.35);
        let score =
            score_corpus_candidate(&pkg_hint, &mod_name, fn_name, pw, is_entry, takes_mut_state);
        let dedup_key = format!(
            "{}::{}",
            mod_name.to_ascii_lowercase(),
            fn_name.to_ascii_lowercase()
        );
        let replace = best_by_fn.get(&dedup_key).is_none_or(|prev| score > prev.0);
        if replace {
            best_by_fn.insert(
                dedup_key,
                (
                    score,
                    row_idx % TOTAL_FUNCTION_DEFECT_EVAL_SPACE,
                    pkg_hint,
                    mod_name,
                    fn_name.to_string(),
                ),
            );
        }
    }

    // Group by module_name descending by score and round-robin across modules for protocol/oracle diversity
    let mut by_module: std::collections::BTreeMap<
        String,
        Vec<(i64, usize, String, String, String)>,
    > = std::collections::BTreeMap::new();
    for entry in best_by_fn.into_values() {
        by_module.entry(entry.3.clone()).or_default().push(entry);
    }
    let mut queues: Vec<std::collections::VecDeque<(i64, usize, String, String, String)>> =
        by_module
            .into_values()
            .map(|mut v| {
                v.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
                std::collections::VecDeque::from(v)
            })
            .collect();
    queues.sort_by(|a, b| {
        b.front()
            .map(|x| x.0)
            .unwrap_or(i64::MIN)
            .cmp(&a.front().map(|x| x.0).unwrap_or(i64::MIN))
    });

    let target_len = if limit == 0 {
        TOTAL_PARETO_DEFECT_TRIPLES
    } else {
        limit
    };
    let mut selected = Vec::with_capacity(target_len);
    loop {
        let mut progressed = false;
        for q in &mut queues {
            if let Some(item) = q.pop_front() {
                selected.push((item.1, item.2, item.3, item.4));
                progressed = true;
                if selected.len() >= target_len {
                    return selected;
                }
            }
        }
        if !progressed {
            break;
        }
    }
    selected
}

/// Loads dynamic missions across the 5-memory ring:
/// - BigQuery 4,060 combinations -> 796 Pareto triples (`data/cloud_results_backup/bigquery/shadow_asi_arch__combinatorics_4060_full_space.json`)
/// - 373,740 Function-Defect evaluation space points (`data/corpus/function_defect_eval_space_373740.jsonl.gz` / `canonical_function_nodes_bulk.jsonl`)
/// - Advanced Domain Catalog (`data/knowledge/advanced_domain_catalog.json` with DOM-001..082+)
/// - 12 Verification Knowledge stores (`data/knowledge_stores/verifikationswissen/*.json`)
pub fn load_dynamic_5memory_ring_missions(
    base_dir: &std::path::Path,
    max_missions: usize,
) -> Vec<ConcreteExecutionSeed4D> {
    let mut missions = Vec::new();

    // Resolve data root cleanly whether invoked from workspace root or `rust_controller/` tests
    // (checking `data/corpus` avoids being fooled by a partial `rust_controller/data` dir).
    let resolved_root = if base_dir.join("data/corpus").exists() {
        base_dir.to_path_buf()
    } else if base_dir == Path::new(".") && Path::new("../data/corpus").exists() {
        PathBuf::from("..")
    } else {
        base_dir.to_path_buf()
    };

    // 1. Read combinatorics from bigquery backup if present
    let combo_file = resolved_root.join(
        "data/cloud_results_backup/bigquery/shadow_asi_arch__combinatorics_4060_full_space.json",
    );
    let mut pareto_triples = Vec::new();
    if combo_file.exists() {
        if let Ok(content) = std::fs::read_to_string(&combo_file) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&content) {
                if let Some(arr) = val.as_array() {
                    for (idx, item) in arr.iter().enumerate() {
                        let c1 = item.get("class_1").and_then(|s| s.as_str()).unwrap_or("A1");
                        let c2 = item.get("class_2").and_then(|s| s.as_str()).unwrap_or("D1");
                        let c3 = item.get("class_3").and_then(|s| s.as_str()).unwrap_or("E1");
                        let ch = item
                            .get("shared_channels")
                            .and_then(|s| s.as_str())
                            .unwrap_or("Amount");
                        let is_focused = item
                            .get("is_focused_search_space")
                            .and_then(|b| b.as_bool())
                            .unwrap_or(false);
                        if is_focused || pareto_triples.len() < TOTAL_PARETO_DEFECT_TRIPLES {
                            pareto_triples.push(DefectTriple3D::new(
                                idx % TOTAL_PARETO_DEFECT_TRIPLES,
                                c1,
                                c2,
                                c3,
                                ch,
                            ));
                            if pareto_triples.len() >= TOTAL_PARETO_DEFECT_TRIPLES {
                                break;
                            }
                        }
                    }
                }
            }
        }
    }
    if pareto_triples.is_empty() {
        for idx in 0..TOTAL_PARETO_DEFECT_TRIPLES {
            let p_idx = idx % 30;
            let pr_idx = (idx * 7 + 3) % 30;
            let m_idx = (idx * 13 + 7) % 30;
            pareto_triples.push(DefectTriple3D::new(
                idx,
                CANONICAL_30_DEFECT_PREDICATES[p_idx],
                CANONICAL_30_DEFECT_PREDICATES[pr_idx],
                CANONICAL_30_DEFECT_PREDICATES[m_idx],
                "Amount",
            ));
        }
    }

    // 2. Load real on-chain package registry (`data/knowledge/sui_mainnet_live_registry.json`)
    //    NEVER fabricate synthetic `0x{proto}_mainnet` placeholder digests!
    let registry_path = resolved_root.join("data/knowledge/sui_mainnet_live_registry.json");
    let mut target_protocols: Vec<(String, String, u64)> = Vec::new();

    if registry_path.exists() {
        if let Ok(content) = std::fs::read_to_string(&registry_path) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&content) {
                if let Some(pkgs) = val.get("packages").and_then(|p| p.as_array()) {
                    for pkg in pkgs {
                        let proto = pkg.get("protocol").and_then(|v| v.as_str()).unwrap_or("");
                        let pkg_id = pkg.get("package_id").and_then(|v| v.as_str()).unwrap_or("");
                        if proto.is_empty()
                            || pkg_id.is_empty()
                            || crate::mission_filter::is_rejected_system_or_test_address(pkg_id)
                            || crate::validation_gate::normalize_sui_address(pkg_id).is_none()
                        {
                            continue;
                        }
                        if !target_protocols.iter().any(|(name, _, _)| name == proto) {
                            let cp = if target_protocols.len().is_multiple_of(2) {
                                339738000
                            } else {
                                341905794
                            };
                            target_protocols.push((proto.to_string(), pkg_id.to_string(), cp));
                        }
                    }
                }
            }
        }
    }

    // Supplement with canonical verified Mainnet hex package digests (zero synthetic 0x*_mainnet strings).
    let canonical_mainnet_protocols = [
        (
            "Cetus",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            341905794u64,
        ),
        (
            "NAVI_Prime",
            "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
            339738000u64,
        ),
        ("DeepBook_v3", "0xdee9", 341905794u64),
        (
            "Suilend",
            "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
            339738000u64,
        ),
        (
            "Scallop",
            "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
            339738000u64,
        ),
        (
            "Aftermath",
            "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
            341905794u64,
        ),
        (
            "Turbos",
            "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
            339738000u64,
        ),
        (
            "Bucket_Protocol",
            "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",
            341905794u64,
        ),
        (
            "Kriya_Dex",
            "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
            341905794u64,
        ),
        (
            "Bluefin_Spot",
            "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267",
            341905794u64,
        ),
        (
            "FlowX_Clmm",
            "0x25929e7f29e0a30eb4e692952ba1b5b65a3a4d65ab5f2a32e1ba3edcb587f26d",
            341905794u64,
        ),
        (
            "FlowX",
            "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",
            341905794u64,
        ),
        (
            "Haedal_Staking",
            "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",
            341905794u64,
        ),
        (
            "Volo_Lst",
            "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",
            341905794u64,
        ),
        (
            "Nemo_Protocol",
            "0x0f286ad0042c7e13457249a3a5724831b1a02c78c8b63a35208a0b222019c70e",
            341905794u64,
        ),
        (
            "Nemo",
            "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748",
            341905794u64,
        ),
        (
            "Typus_Finance",
            "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a",
            341905794u64,
        ),
        (
            "Pyth",
            "0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302",
            341905794u64,
        ),
        (
            "X_Oracle",
            "0xca9b2f66c5ab734939e048d0732e2a09f486402bb009d88f95c27abe8a4872ee",
            341905794u64,
        ),
        (
            "X_Oracle_Rules",
            "0xdfb4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3",
            341905794u64,
        ),
        (
            "Wormhole",
            "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
            341905794u64,
        ),
    ];
    for (proto, pkg_id, cp) in canonical_mainnet_protocols {
        if !target_protocols
            .iter()
            .any(|(name, _, _)| name.eq_ignore_ascii_case(proto))
        {
            target_protocols.push((proto.to_string(), pkg_id.to_string(), cp));
        }
    }

    // 3. Load real Move module & 373,740-point Function-Defect corpus (sanitizing any legacy Belobog tool labels)
    let modules_path = resolved_root.join("data/corpus/canonical_module_nodes_bulk.jsonl");
    let mut module_map: HashMap<String, (String, String)> = HashMap::new();
    if modules_path.exists() {
        if let Ok(file) = std::fs::File::open(&modules_path) {
            for line in BufReader::new(file).lines().map_while(Result::ok) {
                if let Ok(v) = serde_json::from_str::<serde_json::Value>(&line) {
                    if let (Some(nid), Some(pid), Some(mname)) = (
                        v.get("node_id").and_then(|x| x.as_str()),
                        v.get("package_id").and_then(|x| x.as_str()),
                        v.get("module_name").and_then(|x| x.as_str()),
                    ) {
                        module_map.insert(nid.to_string(), (pid.to_string(), mname.to_string()));
                    }
                }
            }
        }
    }

    let limit = if max_missions == 0 {
        TOTAL_PARETO_DEFECT_TRIPLES
    } else {
        max_missions
    };
    let scan_limit = limit.saturating_mul(4).max(TOTAL_PARETO_DEFECT_TRIPLES);
    let eval_gz_path = resolved_root.join("data/corpus/function_defect_eval_space_373740.jsonl.gz");
    let funcs_bulk_path = resolved_root.join("data/corpus/canonical_function_nodes_bulk.jsonl");

    let mut fn_meta_map: HashMap<String, (bool, bool)> = HashMap::new();
    if funcs_bulk_path.exists() {
        if let Ok(file) = std::fs::File::open(&funcs_bulk_path) {
            for line in BufReader::new(file).lines().map_while(Result::ok) {
                if let Ok(v) = serde_json::from_str::<serde_json::Value>(&line) {
                    if let Some(nid) = v.get("node_id").and_then(|x| x.as_str()) {
                        let is_entry = v.get("is_entry").and_then(|x| x.as_bool()).unwrap_or(false);
                        let takes_mut = v
                            .get("takes_mut_state")
                            .and_then(|x| x.as_bool())
                            .unwrap_or(false);
                        fn_meta_map.insert(nid.to_string(), (is_entry, takes_mut));
                    }
                }
            }
        }
    }

    // Record: (eval_space_id, protocol_hint, module_name, function_name)
    let mut real_corpus_entries: Vec<(usize, String, String, String)> = Vec::new();

    if eval_gz_path.exists() {
        if let Ok(f) = std::fs::File::open(&eval_gz_path) {
            real_corpus_entries = collect_production_corpus_entries(
                GzDecoder::new(f),
                &module_map,
                &fn_meta_map,
                scan_limit,
            );
        }
    } else if funcs_bulk_path.exists() {
        if let Ok(f) = std::fs::File::open(&funcs_bulk_path) {
            real_corpus_entries =
                collect_production_corpus_entries(f, &module_map, &fn_meta_map, scan_limit);
        }
    }

    // 4. Bind ConcreteExecutionSeed4D missions strictly to real verified DeFi Move targets
    //    (ZERO synthetic `eval_fn_{f}_{p}` fallback points and ZERO blind protocol modulo assignment!).
    let move_targets_dir = crate::storage_router::resolve_move_targets_dir();
    let mut vm_ctx_cache: std::collections::HashMap<
        String,
        crate::vm_execution_bridge::ResolvedTargetContext,
    > = std::collections::HashMap::new();
    for (eval_space_id, pkg_hint, mod_name, fn_name) in real_corpus_entries {
        if missions.len() >= limit {
            break;
        }
        let Some(proto_tuple) = match_protocol_tuple(&pkg_hint, &mod_name, &target_protocols)
        else {
            record_search_space_drop(SearchSpaceDropReason::UnmatchedProtocolTuple);
            continue;
        };
        if !is_production_defi_target(&proto_tuple.0, &mod_name, &fn_name) {
            record_search_space_drop(SearchSpaceDropReason::NonProductionDefiTarget);
            continue;
        }
        let triple_idx = missions.len() % pareto_triples.len();

        let mut mission = ConcreteExecutionSeed4D::new_canonical(
            &proto_tuple.0,
            &mod_name,
            &fn_name,
            &proto_tuple.1,
            proto_tuple.2,
            triple_idx,
            eval_space_id,
        );

        let vm_ctx = vm_ctx_cache
            .entry(mission.target_protocol.clone())
            .or_insert_with(|| {
                VmExecutionBridge::resolve_target_package_and_snapshot(
                    &mission.target_protocol,
                    &move_targets_dir,
                )
            });
        if let Some(ref p) = vm_ctx.env_bin_path {
            mission.env_bin_path = p.clone();
        }
        if let Some(ref p) = vm_ctx.fuzz_meta_path {
            mission.fuzz_meta_path = p.clone();
        }
        if let Some(ref p) = vm_ctx.seed_path {
            mission.seed_path = p.clone();
        }
        missions.push(mission);
    }

    missions
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_load_dynamic_5memory_ring_missions() {
        let missions = load_dynamic_5memory_ring_missions(std::path::Path::new("."), 25);
        assert_eq!(missions.len(), 25);
        for m in &missions {
            assert!(m.validate_execution_prerequisites().is_ok());
            assert!(m.checkpoint == 339738000 || m.checkpoint == 341905794);
            assert_eq!(m.ptb_commands[0], "wormhole::parse_and_verify");
            assert_eq!(m.ptb_commands[3], "pyth::destroy");
        }
    }

    #[test]
    fn test_collect_production_corpus_prefers_mutating_defi_over_getters() {
        let mut mod_map = std::collections::HashMap::new();
        mod_map.insert(
            "MOD_POOL".to_string(),
            (
                "external_frameworks::cetusclmm".to_string(),
                "pool".to_string(),
            ),
        );
        let mut fn_meta = std::collections::HashMap::new();
        fn_meta.insert("FN_GET".to_string(), (false, false));
        fn_meta.insert("FN_SWAP".to_string(), (true, true));
        let jsonl = concat!(
            r#"{"function_node_id":"FN_GET","module_id":"MOD_POOL","function_name":"id","priority_weight":0.35}"#,
            "\n",
            r#"{"function_node_id":"FN_SWAP","module_id":"MOD_POOL","function_name":"flash_swap","priority_weight":0.70}"#,
            "\n"
        );
        let picked = collect_production_corpus_entries(jsonl.as_bytes(), &mod_map, &fn_meta, 1);
        assert_eq!(picked.len(), 1);
        assert_eq!(picked[0].3, "flash_swap");
    }

    #[test]
    fn test_armed_seed_dispatcher_rejects_ungrounded_smt_free_var_templates() {
        let bare_free_vars = "(set-logic QF_BV)\n(declare-fun pre_balance () (_ BitVec 256))\n(declare-fun post_balance () (_ BitVec 256))\n(assert (bvult post_balance pre_balance))\n(check-sat)\n";
        assert!(crate::generated_invariants::is_ungrounded_free_var_smt(
            bare_free_vars
        ));

        // Fail-closed rejection on empty/unqualified/mock seeds
        for bad_proto in ["", "mock_pkg", "target_pkg"] {
            let ungrounded_seed =
                ConcreteExecutionSeed4D::new_canonical(bad_proto, "pool", "swap", "", 0, 0, 0);
            let (_spec, ungrounded_compiled) =
                crate::generated_invariants::synthesize_dynamic_property_spec(
                    &ungrounded_seed,
                    None,
                );
            assert!(
                crate::generated_invariants::is_ungrounded_free_var_smt(
                    &ungrounded_compiled.smtlib2_qf_bv256_theorem
                ),
                "Empty/mock target '{}' must fail closed to ungrounded SMT template",
                bad_proto
            );
        }

        // Without concrete target .move source, synthesize_dynamic_property_spec MUST stay [MODEL_SPEC_TEMPLATE]
        // (ungrounded free-var templates must NEVER be stamped [CONCRETE_TARGET_SMT2]!).
        let seed = ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "pool",
            "swap",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            339738000,
            0,
            0,
        );
        let (_spec, compiled) =
            crate::generated_invariants::synthesize_dynamic_property_spec(&seed, None);
        assert!(compiled
            .smtlib2_qf_bv256_theorem
            .contains("[MODEL_SPEC_TEMPLATE]"));
        assert!(crate::generated_invariants::is_ungrounded_free_var_smt(
            &compiled.smtlib2_qf_bv256_theorem
        ));
    }

    #[test]
    fn test_defect_triple_resolution_and_version_context_binding() {
        let [p0, p1, p2] = resolve_defect_triple_predicates(42);
        assert_ne!(p0, p1);
        assert_ne!(p1, p2);
        assert_ne!(p0, p2);
        let label = format_defect_triple_label(42);
        assert!(label.contains(p0) && label.contains(p1) && label.contains(p2));

        let mut seed = ConcreteExecutionSeed4D::new_canonical(
            "Scallop",
            "borrow",
            "liquidate",
            "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
            341905794,
            42,
            7,
        );
        seed.target_version = "scallop_v3.2_cp341905794".to_string();
        seed.integration_context = "wormhole_pyth_isolated_reserve".to_string();

        let (spec, _compiled) =
            crate::generated_invariants::synthesize_dynamic_property_spec(&seed, None);
        assert!(spec
            .target_versions
            .contains(&"scallop_v3.2_cp341905794".to_string()));
        assert!(spec
            .preconditions
            .iter()
            .any(|c| c == "integration_context:wormhole_pyth_isolated_reserve"));
        assert!(spec.intent.contains(p0) && spec.intent.contains(p1) && spec.intent.contains(p2));
        assert!(spec
            .preconditions
            .iter()
            .any(|p| p == &format!("triple_predicates:{}+{}+{}", p0, p1, p2)));
    }

    #[tokio::test]
    async fn test_dispatch_arm_passes_kuzu_hints_and_derives_real_metrics() {
        let mut seed = ConcreteExecutionSeed4D::new_canonical(
            "Cetus_CLMM",
            "pool",
            "flash_swap",
            "0x1eabed72c53feb38",
            341905794,
            12,
            55,
        );
        seed.kuzu_hints = vec!["shared_pool_borrow_repay_mismatch".to_string()];

        let no_extra =
            ArmedSeedDispatcher::dispatch_arm_with_seed(ToolArm::MovyFuzzer, &seed, true).await;
        let with_extra = ArmedSeedDispatcher::dispatch_arm_with_seed_and_hints(
            ToolArm::MovyFuzzer,
            &seed,
            &["oracle_lag_gt_15s".to_string()],
            true,
        )
        .await;
        assert!(no_extra
            .executed_cmd
            .contains("--kuzu-hints shared_pool_borrow_repay_mismatch"));
        assert!(no_extra
            .executed_cmd
            .contains("--ptb-commands wormhole::parse_and_verify"));
        assert!(with_extra.executed_cmd.contains("oracle_lag_gt_15s"));
        assert_ne!(no_extra.raw_output_sha256, with_extra.raw_output_sha256);
        assert!(with_extra.coverage_estimate > no_extra.coverage_estimate);

        let (cov_explicit, paths_explicit, asserts_explicit) = derive_real_coverage_and_paths(
            "paths_explored: 128\noracle_assertions_checked: 9\ncoverage: 64.5%\n",
            &ExecutionStatus::Completed,
            true,
            4,
            None,
            None,
        );
        assert!((cov_explicit - 0.645).abs() < 1e-6);
        assert_eq!(paths_explicit, 128);
        assert_eq!(asserts_explicit, 9);

        let (cov_unsup, paths_unsup, _) = derive_real_coverage_and_paths(
            "ToolUnavailable",
            &ExecutionStatus::Unsupported,
            false,
            0,
            None,
            None,
        );
        assert_eq!(cov_unsup, 0.0);
        assert_eq!(paths_unsup, 0);
    }

    #[test]
    fn test_single_property_mission_and_direct_ipc_writer_without_triplet() {
        // Keep IPC under a unique scratch path. No process-wide env override:
        // Rust tests run concurrently and share that state.
        let timestamp = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos();
        // Thread names can contain Windows-invalid separators such as `::`.
        let isolated_root = std::env::temp_dir().join(format!(
            "shadow_single_property_ipc_{}_{}_{}",
            std::process::id(),
            timestamp,
            timestamp.rotate_left(17)
        ));
        std::fs::create_dir(&isolated_root)
            .expect("unique IPC scratch directory should not already exist");
        let isolated_ipc = isolated_root.join("ipc");
        std::fs::create_dir(&isolated_ipc).expect("isolated IPC subdirectory should be created");
        let mission = ConcreteExecutionSeed4D::new_single_property_mission(
            "Cetus_CLMM",
            "pool",
            "flash_swap",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            341905794,
            3,
            99,
        );
        let hints = vec![
            "W1:writes_shared(func, shared_obj)".to_string(),
            "fn_hint:pool::repay_flash_swap".to_string(),
            "magic:18446744073709551616".to_string(),
        ];
        assert!(mission.is_single_target_mission());
        assert_eq!(
            ArmedSeedDispatcher::normalize_single_target_name("triplet1_cetus_clmm", "pool"),
            "cetus_clmm"
        );
        let target_name = ArmedSeedDispatcher::normalize_single_target_name(
            &mission.target_protocol,
            &mission.target_module,
        );
        let router =
            crate::storage_router::StorageRouter::new(crate::storage_router::StorageRouterConfig {
                base_data_dir: isolated_root.join("fallback_base"),
                ipc_dir: Some(isolated_ipc.clone()),
                ..Default::default()
            });
        let priv_fns = vec![format!(
            "{}::{}",
            mission.target_module, mission.target_function
        )];
        let magic_numbers = vec!["18446744073709551616".to_string()];
        let ipc_path = router
            .write_movy_ipc_control_with_graph_weights(
                &target_name,
                &mission,
                "Movy_Fuzzer",
                1.0,
                1.0,
                0.0,
                &priv_fns,
                &magic_numbers,
                0,
                0.0,
                &hints,
                0.15,
            )
            .expect("should stage IPC control file");
        assert!(ipc_path.exists());
        let val: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(&ipc_path).unwrap()).unwrap();
        assert_eq!(val["target_module"], "pool");
        assert_eq!(val["target_function"], "flash_swap");
        assert_eq!(val["single_target_priority"], true);
        assert_eq!(val["ptb_commands"][0], "wormhole::parse_and_verify");
        assert_eq!(val["ptb_commands"][3], "pyth::destroy");
        assert_eq!(val["kuzu_hints"], serde_json::to_value(&hints).unwrap());
        assert!(val["magic_numbers"]
            .as_array()
            .unwrap()
            .iter()
            .any(|m| m.as_str() == Some("18446744073709551616")));
        drop(router);
        std::fs::remove_dir_all(&isolated_root)
            .expect("isolated IPC scratch tree should be removable");
    }

    #[test]
    fn test_match_protocol_tuple_no_x_collision_and_exact_address() {
        let targets = vec![
            (
                "Cetus".to_string(),
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string(),
                341905794u64,
            ),
            (
                "X_Oracle".to_string(),
                "0xca9b2f66c5ab734939e048d0732e2a09f486402bb009d88f95c27abe8a4872ee".to_string(),
                341905794u64,
            ),
            (
                "FlowX_Clmm".to_string(),
                "0x25929e7f29e0a30eb4e692952ba1b5b65a3a4d65ab5f2a32e1ba3edcb587f26d".to_string(),
                341905794u64,
            ),
            (
                "FlowX".to_string(),
                "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0".to_string(),
                341905794u64,
            ),
        ];

        // 1. A random hex address starting with 0x MUST NOT match X_Oracle (the "x" needle bug)
        let unmapped = match_protocol_tuple(
            "0x9999999999999999999999999999999999999999999999999999999999999999",
            "dummy_module",
            &targets,
        );
        assert!(
            unmapped.is_none(),
            "Arbitrary hex address must not spuriously match X_Oracle"
        );

        // 2. Exact address matching works even if module name doesn't contain protocol name
        let matched_cetus = match_protocol_tuple(
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "custom_pool",
            &targets,
        );
        assert_eq!(matched_cetus.unwrap().0, "Cetus");

        // 3. FlowX router vs FlowX CLMM match respectively
        let matched_router = match_protocol_tuple(
            "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",
            "router",
            &targets,
        );
        assert_eq!(matched_router.unwrap().0, "FlowX");

        let matched_clmm = match_protocol_tuple(
            "0x25929e7f29e0a30eb4e692952ba1b5b65a3a4d65ab5f2a32e1ba3edcb587f26d",
            "pool",
            &targets,
        );
        assert_eq!(matched_clmm.unwrap().0, "FlowX_Clmm");

        // 4. X_Oracle by module name matches X_Oracle
        let matched_x = match_protocol_tuple("0x123", "x_oracle", &targets);
        assert_eq!(matched_x.unwrap().0, "X_Oracle");
    }
}
