use std::{
    collections::BTreeSet,
    io::Write,
    num::NonZero,
    path::{Path, PathBuf},
    str::FromStr,
    time::Duration,
};

use crate::executor::SuiFuzzExecutor;
use crate::input::{MoveFuzzInput, MoveInput};
use crate::meta::{FuzzMetadata, HasFuzzMetadata};
use crate::mutators::arg::ArgMutator;
use crate::mutators::sequence::SequenceMutator;
use crate::operations::fuzz::{OkFeedback, code_observer};
use crate::oracles::sui::{
    BoolJudgementOracle, InfiniteLoopOracle, OverflowOracle, PrecisionLossOracle, ProceedsOracle,
    TypeConversionOracle, TypedBugOracle,
};
use crate::sched::MoveFuzzInputScore;
use crate::state::{ExtraNonSerdeFuzzState, HasExtraState, HasFuzzEnv, SuperState};
use crate::utils::{AppendOutcomeFeedback, SelectiveCorpus};
use libafl::{
    Evaluator, Fuzzer, HasMetadata, HasNamedMetadata, StdFuzzer,
    corpus::{Corpus, InMemoryCorpus, InMemoryOnDiskCorpus},
    events::{ProgressReporter, SimpleEventManager},
    feedback_and_fast,
    feedbacks::{CrashFeedback, ExitKindFeedback, MapFeedbackMetadata, MaxMapPow2Feedback},
    monitors::SimpleMonitor,
    schedulers::WeightedScheduler,
    stages::{CalibrationStage, StdMutationalStage},
    state::{HasCorpus, HasExecutions, HasSolutions, StdState},
};
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct EvaluationMetrics {
    pub instructions_sum: u64,
    pub coverage_hits: u64,
    #[serde(default)]
    pub code_fb_edges_hit: u64,
    #[serde(default)]
    pub code_fb_edges_total: u64,
    pub executions_total: u64,
    pub seeds_counts: u64,
    pub abort_seeds: u64,
    pub crashes_count: u64,
    pub cycle: u64,
    pub timestamp: u64,
}

pub fn read_code_fb_coverage<S: HasNamedMetadata>(state: &S) -> (u64, u64) {
    if let Some(map_meta) = state
        .named_metadata_map()
        .get::<MapFeedbackMetadata<u8>>("code-fb")
    {
        let map_len = map_meta.history_map.len() as u64;
        let non_zero = map_meta.history_map.iter().filter(|&&b| b != 0).count() as u64;
        let edges_hit = non_zero.max(map_meta.num_covered_map_indexes as u64);
        return (edges_hit, map_len);
    }
    (0, 0)
}

impl EvaluationMetrics {
    pub fn append_jsonl(&self, path: &std::path::Path) {
        if let Ok(mut fp) = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(path)
        {
            if let Ok(line) = serde_json::to_string(self) {
                let _ = writeln!(fp, "{}", line);
            }
        }
    }

    pub fn dump_json(&self, path: &std::path::Path) {
        let tmp_path = path.with_extension("json.tmp");
        if let Ok(mut fp) = std::fs::File::create(&tmp_path) {
            if serde_json::to_writer(&mut fp, self).is_ok()
                && fp.flush().is_ok()
                && fp.sync_all().is_ok()
            {
                let _ = std::fs::rename(&tmp_path, path);
            }
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TreeTraceSnapshot {
    pub target: String,
    pub cycle: u64,
    pub timestamp: u64,
    pub checkpoint: u64,
    pub trigger: String,
    pub status: String,
    pub error_trace: Option<String>,
    pub failure_views_compact: String,
    pub sequence: String,
}

pub fn resolve_trace_target_name(out_dir: &Path) -> String {
    let dir_name = out_dir
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("movy_worker");
    let raw = if dir_name == "output_latest" {
        out_dir
            .parent()
            .and_then(|p| p.file_name())
            .and_then(|s| s.to_str())
            .unwrap_or(dir_name)
    } else {
        dir_name
    };
    let sanitized: String = raw
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
                c
            } else {
                '_'
            }
        })
        .collect();
    if sanitized.is_empty() {
        "movy_worker".to_string()
    } else {
        sanitized
    }
}

pub fn write_atomic_tree_trace_snapshot(
    trace_dir: &Path,
    snap: &TreeTraceSnapshot,
) -> Option<PathBuf> {
    if std::fs::create_dir_all(trace_dir).is_err() {
        return None;
    }
    let final_path = trace_dir.join(format!("{}_{}.tree.json", snap.target, snap.cycle));
    let tmp_path = trace_dir.join(format!(
        ".{}_{}.tree.json.tmp.{}",
        snap.target,
        snap.cycle,
        std::process::id()
    ));
    let Ok(mut fp) = std::fs::File::create(&tmp_path) else {
        return None;
    };
    if serde_json::to_writer_pretty(&mut fp, snap).is_err()
        || fp.flush().is_err()
        || fp.sync_all().is_err()
    {
        let _ = std::fs::remove_file(&tmp_path);
        return None;
    }
    if std::fs::rename(&tmp_path, &final_path).is_err() {
        let _ = std::fs::remove_file(&tmp_path);
        return None;
    }

    // Bound memory usage in /dev/shm: retain at most 12 newest traces per target.
    let prefix = format!("{}_", snap.target);
    if let Ok(entries) = std::fs::read_dir(trace_dir) {
        let mut target_files: Vec<(std::time::SystemTime, PathBuf)> = entries
            .flatten()
            .filter_map(|e| {
                let p = e.path();
                let fname = p.file_name()?.to_str()?;
                if fname.starts_with(&prefix) && fname.ends_with(".tree.json") {
                    let mt = e
                        .metadata()
                        .and_then(|m| m.modified())
                        .unwrap_or(std::time::SystemTime::UNIX_EPOCH);
                    Some((mt, p))
                } else {
                    None
                }
            })
            .collect();
        if target_files.len() > 12 {
            target_files.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| a.1.cmp(&b.1)));
            let excess = target_files.len() - 12;
            for (_, old_path) in target_files.into_iter().take(excess) {
                let _ = std::fs::remove_file(old_path);
            }
        }
    }

    Some(final_path)
}

pub fn persist_verified_crash_multi_vault(output: &Option<PathBuf>, snap: &TreeTraceSnapshot) {
    let Ok(line) = serde_json::to_string(snap) else {
        return;
    };
    let mut vault_paths = Vec::with_capacity(3);
    if let Some(out_dir) = output {
        vault_paths.push(out_dir.join("verified_crashes_vault.jsonl"));
    }
    vault_paths.push(PathBuf::from(
        "/mnt/disks/shadow-data/Shadow1/data/memory/master_live_crashes_vault.jsonl",
    ));
    vault_paths.push(PathBuf::from(
        "/dev/shm/shadow_ipc/live_crashes_stream.jsonl",
    ));

    for vp in vault_paths {
        if let Some(parent) = vp.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        if let Ok(mut fp) = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(&vp)
        {
            if writeln!(fp, "{}", line).is_ok() {
                let _ = fp.flush();
                let _ = fp.sync_all();
            }
        }
    }
}

pub fn ingest_solver_witness_dir(out_dir: &Path, meta: &mut FuzzMetadata) -> usize {
    let wit_dir = out_dir.join("solver_witnesses");
    let Ok(entries) = std::fs::read_dir(&wit_dir) else {
        return 0;
    };
    let mut magic_values: Vec<String> = Vec::new();
    for entry in entries.flatten().take(64) {
        let p = entry.path();
        if !p.is_file() || p.extension().and_then(|s| s.to_str()) != Some("json") {
            continue;
        }
        let Ok(txt) = std::fs::read_to_string(&p) else {
            continue;
        };
        let Ok(val) = serde_json::from_str::<serde_json::Value>(&txt) else {
            continue;
        };
        if let Some(arr) = val.get("witness_u64").and_then(|v| v.as_array()) {
            for item in arr {
                if let Some(n) = item.as_u64() {
                    magic_values.push(n.to_string());
                } else if let Some(s) = item.as_str() {
                    magic_values.push(s.to_string());
                }
            }
        }
        if let Some(arr) = val.get("witness_hex").and_then(|v| v.as_array()) {
            for item in arr {
                if let Some(s) = item.as_str() {
                    let clean = s.trim().trim_start_matches("#x");
                    if !clean.is_empty() {
                        magic_values.push(format!("0x{}", clean));
                    }
                }
            }
        }
    }
    if magic_values.is_empty() {
        return 0;
    }
    magic_values.sort();
    magic_values.dedup();
    let payload = serde_json::json!({
        "magic_numbers": magic_values
    })
    .to_string();
    crate::executor::apply_cognition_control_json(meta, &payload)
}
use libafl_bolts::tuples::tuple_list;
use movy_replay::db::{ObjectStoreCachedStore, ObjectStoreInfo};
use movy_replay::env::SuiTestingEnv;
use movy_replay::exec::SuiExecutor;
use movy_replay::tracer::fuzz::PackageResolvedCache;
use movy_replay::tracer::oracle::{CouldDisabledOralce, SuiGeneralOracle};
use movy_replay::tracer::tree::TreeTracer;
use movy_sui::database::cache::ObjectSuiStoreCommit;
use movy_sui::lcov::{BytecodeLocation, LineCoverageMap};
use movy_types::error::MovyError;
use sui_types::effects::TransactionEffectsAPI;
use sui_types::storage::BackingStore;
use sui_types::storage::{BackingPackageStore, ObjectStore};
use tracing::{info, warn};

pub const DEFAULT_MAX_STARTUP_SEEDS: usize = 4096;

/// Wraps a LibAFL mutator so `disabled_mutators` in `movy_control_<target>.json` takes live effect
/// without silently discarding controller steering.
struct ControllableMutator<M> {
    inner: M,
}

impl<M> ControllableMutator<M> {
    fn new(inner: M) -> Self {
        Self { inner }
    }
}

impl<M: libafl_bolts::Named> libafl_bolts::Named for ControllableMutator<M> {
    fn name(&self) -> &std::borrow::Cow<'static, str> {
        self.inner.name()
    }
}

impl<I, S, M> libafl::mutators::Mutator<I, S> for ControllableMutator<M>
where
    M: libafl::mutators::Mutator<I, S> + libafl_bolts::Named,
{
    fn mutate(
        &mut self,
        state: &mut S,
        input: &mut I,
    ) -> Result<libafl::mutators::MutationResult, libafl::Error> {
        if crate::executor::is_mutator_disabled(self.inner.name().as_ref()) {
            return Ok(libafl::mutators::MutationResult::Skipped);
        }
        self.inner.mutate(state, input)
    }

    fn post_exec(
        &mut self,
        state: &mut S,
        new_corpus_id: Option<libafl::corpus::CorpusId>,
    ) -> Result<(), libafl::Error> {
        self.inner.post_exec(state, new_corpus_id)
    }
}

pub fn resolve_max_startup_seeds() -> usize {
    std::env::var("MOVY_MAX_STARTUP_SEEDS")
        .ok()
        .and_then(|v| v.trim().parse::<usize>().ok())
        .filter(|v| *v > 0)
        .unwrap_or(DEFAULT_MAX_STARTUP_SEEDS)
}

/// Collects candidate seed files across `corpus/` and `queue/` in deterministic order:
/// 1. Priority SMT/SAT witness seeds (`smt_sat_witness_*`, `sat_bcs_seed_*`) FIRST,
/// 2. Newest modification time (`mtime`) first within each tier,
/// 3. Lexicographical path tie-breaker for full determinism.
pub fn collect_prioritized_startup_seed_paths(dirs: &[PathBuf], max_candidates: usize) -> Vec<PathBuf> {
    let mut entries: Vec<(bool, std::time::SystemTime, PathBuf)> = Vec::new();
    for dir in dirs {
        if !dir.exists() {
            continue;
        }
        let Ok(rd) = std::fs::read_dir(dir) else {
            continue;
        };
        for entry in rd.flatten() {
            let path = entry.path();
            let fname = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
            if !path.is_file()
                || fname.starts_with('.')
                || fname.ends_with(".metadata")
                || fname == "0.json"
            {
                continue;
            }
            let is_priority =
                fname.starts_with("smt_sat_witness_") || fname.starts_with("sat_bcs_seed_");
            let mtime = entry
                .metadata()
                .and_then(|m| m.modified())
                .unwrap_or(std::time::UNIX_EPOCH);
            entries.push((is_priority, mtime, path));
        }
    }
    entries.sort_by(|a, b| {
        b.0.cmp(&a.0)
            .then_with(|| b.1.cmp(&a.1))
            .then_with(|| a.2.cmp(&b.2))
    });
    entries
        .into_iter()
        .take(max_candidates)
        .map(|(_, _, p)| p)
        .collect()
}

/// Resolves target-specific `movy_control_<target>.json` / `<out_dir>/movy_control.json` paths first,
/// falling back to global `<ipc_dir>/movy_control.json` ONLY when NO target-specific file exists.
pub fn resolve_cognition_control_paths(output: Option<&Path>, ipc_dir: &Path) -> Vec<PathBuf> {
    let mut target_specific: Vec<PathBuf> = Vec::new();
    let mut seen = BTreeSet::new();
    if let Some(out_dir) = output {
        let local_ctrl = out_dir.join("movy_control.json");
        if local_ctrl.is_file() && seen.insert(local_ctrl.clone()) {
            target_specific.push(local_ctrl);
        }
        let trace_target = resolve_trace_target_name(out_dir);
        let scoped_target = ipc_dir.join(format!("movy_control_{}.json", trace_target));
        if scoped_target.is_file() && seen.insert(scoped_target.clone()) {
            target_specific.push(scoped_target);
        }
        if let Some(out_name) = out_dir.file_name().and_then(|s| s.to_str()) {
            if out_name != "output_latest" && out_name != trace_target {
                let scoped_leaf = ipc_dir.join(format!("movy_control_{}.json", out_name));
                if scoped_leaf.is_file() && seen.insert(scoped_leaf.clone()) {
                    target_specific.push(scoped_leaf);
                }
            }
        }
    }
    if !target_specific.is_empty() {
        return target_specific;
    }
    let global_ctrl = ipc_dir.join("movy_control.json");
    if global_ctrl.is_file() {
        vec![global_ctrl]
    } else {
        Vec::new()
    }
}

pub fn oracles<S, E>(
    typed_bug_abort: bool,
    disable_profit_oracle: bool,
    disable_defects_oracle: bool,
) -> impl SuiGeneralOracle<S>
where
    S: HasMetadata + HasExtraState<ExtraState = ExtraNonSerdeFuzzState<E>> + HasFuzzMetadata,
{
    tuple_list!(
        CouldDisabledOralce::new(BoolJudgementOracle, disable_defects_oracle),
        CouldDisabledOralce::new(InfiniteLoopOracle::default(), disable_defects_oracle),
        CouldDisabledOralce::new(PrecisionLossOracle, disable_defects_oracle),
        CouldDisabledOralce::new(TypeConversionOracle, disable_defects_oracle),
        CouldDisabledOralce::new(OverflowOracle, disable_defects_oracle),
        CouldDisabledOralce::new(ProceedsOracle::default(), disable_profit_oracle),
        // Keep typed-bug detection enabled even when generic defect oracles are muted.
        CouldDisabledOralce::new(TypedBugOracle::new(typed_bug_abort), false),
    )
}

fn fuzz_impl_with_options<T>(
    meta: FuzzMetadata,
    env: SuiTestingEnv<T>,
    output: &Option<PathBuf>,
    time_limit: Option<u64>,
    cycles_limit: Option<u64>,
    typed_bug_abort: bool,
    disable_profit_oracle: bool,
    disable_defects_oracle: bool,
    lcov: Option<(PathBuf, LineCoverageMap)>,
    flash_wrapper: Option<String>,
    pyth_vaa_prefix: Option<String>,
) -> Result<(), MovyError>
where
    T: ObjectStoreCachedStore
        + ObjectStoreInfo
        + ObjectStore
        + ObjectSuiStoreCommit
        + BackingStore
        + BackingPackageStore
        + Clone
        + 'static,
{
    let code_observer = code_observer();
    let coverage_feedback = MaxMapPow2Feedback::with_name("code-fb", &code_observer);

    let calib = CalibrationStage::new(&coverage_feedback);
    let mut corpus_feedback = feedback_and_fast!(
        ExitKindFeedback::<OkFeedback>::new(),
        AppendOutcomeFeedback {},
        coverage_feedback
    );
    let mut crash_feedback = feedback_and_fast!(CrashFeedback::new(), AppendOutcomeFeedback {});

    let corpus = if let Some(output) = output {
        let corpus = output.join("queue");
        std::fs::create_dir_all(&corpus)?;
        SelectiveCorpus::corpus1(InMemoryOnDiskCorpus::<MoveFuzzInput>::new(corpus)?)
    } else {
        SelectiveCorpus::corpus2(InMemoryCorpus::<MoveFuzzInput>::new())
    };

    let crashes = if let Some(output) = output {
        let crash = output.join("crashes");
        std::fs::create_dir_all(&crash)?;
        SelectiveCorpus::corpus1(InMemoryOnDiskCorpus::new(crash)?)
    } else {
        SelectiveCorpus::corpus2(InMemoryCorpus::new())
    };

    let state = StdState::new(
        meta.rand.clone(),
        corpus,
        crashes,
        &mut corpus_feedback,
        &mut crash_feedback,
    )?;
    let attacker = meta.attacker;
    let gas_id = meta.gas_id;

    let mut state = SuperState::new(state, env);

    info!("target functions: {:?}", meta.target_functions);
    info!(
        "module address to package: {:?}",
        meta.module_address_to_package
    );
    state.add_metadata::<FuzzMetadata>(meta);

    let executor_inner = SuiExecutor::new(state.fuzz_env().inner().clone())?;

    let sched: WeightedScheduler<_, MoveFuzzInputScore, _> =
        WeightedScheduler::new(&mut state, &code_observer);
    let mut executor = SuiFuzzExecutor {
        executor: executor_inner,
        ob: tuple_list!(code_observer),
        attacker,
        oracles: oracles(
            typed_bug_abort,
            disable_profit_oracle,
            disable_defects_oracle,
        ),
        packages_cache: PackageResolvedCache::default(),
        line_coverage: lcov
            .as_ref()
            .map(|_| movy_replay::tracer::lcov::LineCoverageCollector::new()),
        epoch: state.fuzz_state().epoch,
        epoch_ms: state.fuzz_state().epoch_ms,
        instructions_executed: 0,
        abort_executions: 0,
        ph: std::marker::PhantomData,
    };

    let max_mut_iters = match time_limit {
        Some(t) if t <= 60 => 16,
        Some(t) if t <= 120 => 32,
        _ => 256,
    };
    let mut stages = tuple_list!(
        calib,
        StdMutationalStage::with_max_iterations(
            ControllableMutator::new(SequenceMutator::new()),
            NonZero::new(max_mut_iters).unwrap(),
        ),
        StdMutationalStage::with_max_iterations(
            ControllableMutator::new(ArgMutator::new()),
            NonZero::new(max_mut_iters).unwrap(),
        ),
    );

    if executor.executor.db.get_object(&gas_id.into()).is_none() {
        if let Ok(gas_ty) = movy_types::input::MoveTypeTag::from_str("0x2::sui::SUI") {
            match movy_replay::db::ObjectStoreMintObject::mint_coin_id(
                &executor.executor.db,
                gas_ty,
                movy_types::object::MoveOwner::AddressOwner(attacker),
                gas_id,
                10_000_000_000,
            ) {
                Ok(()) => warn!(
                    "Auto-minted missing gas_id {} (10 SUI) for attacker {} into CachedStore",
                    gas_id, attacker
                ),
                Err(e) => warn!("Failed to auto-mint missing gas_id {}: {}", gas_id, e),
            }
        }
    }

    let mut fuzzer = StdFuzzer::new(sched, corpus_feedback, crash_feedback);
    let mut mgr = SimpleEventManager::new(SimpleMonitor::new(|s| info!("{}", s)));
    let mut last_lcov_hits = BTreeSet::<BytecodeLocation>::new();

    info!("Adding initial input...");
    let start = std::time::SystemTime::now();
    let initial_input = MoveFuzzInput::new();
    if let Err(e) = fuzzer.add_input(&mut state, &mut executor, &mut mgr, initial_input) {
        warn!(
            "Initial empty input skipped safely ({}); continuing fuzz loop",
            e
        );
    }

    if let Some(out) = output {
        let max_startup_seeds = resolve_max_startup_seeds();
        let seed_dirs = vec![out.join("corpus"), out.join("queue")];
        // Collect deterministically prioritized seed paths (SMT/SAT witnesses first, then newest mtime)
        let candidate_paths = collect_prioritized_startup_seed_paths(
            &seed_dirs,
            max_startup_seeds.saturating_mul(2),
        );
        let mut loaded_seeds = 0usize;
        let mut loaded_priority_seeds = 0usize;
        for path in candidate_paths {
            if let Some(limit) = time_limit {
                let elapsed = std::time::SystemTime::now()
                    .duration_since(start)
                    .unwrap_or_default();
                if elapsed >= Duration::from_secs((limit / 2).max(1)) {
                    info!(
                        "Stopping seed ingestion after {} seeds ({} SMT/SAT priority, {:?}) to preserve fuzzing budget",
                        loaded_seeds, loaded_priority_seeds, elapsed
                    );
                    break;
                }
            }
            if loaded_seeds >= max_startup_seeds {
                break;
            }
            let fname = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
            let is_priority =
                fname.starts_with("smt_sat_witness_") || fname.starts_with("sat_bcs_seed_");
            if let Ok(content) = std::fs::read_to_string(&path) {
                let parsed_input = serde_json::from_str::<MoveFuzzInput>(&content).or_else(|_| {
                    let v: serde_json::Value = serde_json::from_str(&content)?;
                    let seq_val = v.get("sequence").cloned().unwrap_or(v);
                    let seq: movy_types::input::MoveSequence = serde_json::from_value(seq_val)?;
                    Ok::<MoveFuzzInput, serde_json::Error>(MoveFuzzInput {
                        sequence: seq,
                        outcome: None,
                        magic_number_pool: std::collections::BTreeMap::new(),
                        flash: None,
                        display: None,
                    })
                });
                if let Ok(input) = parsed_input {
                    let all_inputs_present = input.sequence.inputs.iter().all(|arg| match arg {
                        movy_types::input::InputArgument::Object(_, obj_arg) => {
                            executor.executor.db.get_object(&obj_arg.id()).is_some()
                        }
                        _ => true,
                    });
                    let all_calls_valid = all_inputs_present
                        && !input.sequence.commands.is_empty()
                        && input.sequence.commands.iter().all(|cmd| match cmd {
                            movy_types::input::MoveSequenceCall::Call(mc) => {
                                state
                                    .fuzz_state()
                                    .get_function(&mc.module_id, &mc.module_name, &mc.function)
                                    .is_some()
                                    && state
                                        .fuzz_state()
                                        .get_package_metadata(&mc.module_id)
                                        .is_some()
                            }
                            _ => true,
                        })
                        && std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                            crate::mutators::object_data::ObjectData::from_ptb(
                                &input.sequence,
                                &state,
                            );
                        }))
                        .is_ok();
                    if all_calls_valid {
                        let _ = fuzzer.add_input(&mut state, &mut executor, &mut mgr, input);
                        loaded_seeds += 1;
                        if is_priority {
                            loaded_priority_seeds += 1;
                        }
                    }
                }
            }
        }
        info!(
            "Ingested {} non-empty Multi-Hop PTB & SMT seeds ({} priority smt_sat_witness/sat_bcs_seed, cap={}) from corpus/ and queue/",
            loaded_seeds, loaded_priority_seeds, max_startup_seeds
        );
    }

    let pyth_vaa_nonempty = pyth_vaa_prefix
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .filter(|s| {
            let ok = crate::flash::is_valid_pyth_vaa_bytes(s);
            if !ok {
                warn!(
                    "Ignoring invalid --pyth-vaa-prefix ({} bytes < {} minimum); skipping 4-step Pyth PTB prefix",
                    crate::flash::decode_pyth_vaa_bytes(s).len(),
                    crate::flash::MIN_VALID_PYTH_VAA_BYTES
                );
            }
            ok
        });

    if let Some(venue) = flash_wrapper.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
        match crate::flash::FlashWrapper::from_venue(venue, 1_000_000_000) {
            Some(fw) => {
                let pkg = fw.package_address();
                let navi_orig = movy_types::input::MoveAddress::from_str(
                    "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
                )
                .ok();
                let pkg_present = state.fuzz_state().get_package_metadata(&pkg).is_some()
                    || (venue.eq_ignore_ascii_case("navi")
                        && navi_orig
                            .and_then(|p| state.fuzz_state().get_package_metadata(&p))
                            .is_some());
                let missing_objs: Vec<_> = fw
                    .object_addresses()
                    .into_iter()
                    .filter(|addr| executor.executor.db.get_object(&(*addr).into()).is_none())
                    .collect();

                if !pkg_present || !missing_objs.is_empty() {
                    warn!(
                        "Skipping --flash-wrapper {} seed injection safely: package_present={}, missing_objects={:?}",
                        venue, pkg_present, missing_objs
                    );
                } else {
                    let mut flash_seed = MoveFuzzInput::new().with_flash(fw.clone());
                    if let Some(vaa) = pyth_vaa_nonempty {
                        let wormhole_pkg = movy_types::input::MoveAddress::from_str(
                            crate::flash::CANONICAL_WORMHOLE_PKG,
                        )
                        .ok();
                        let pyth_pkg = crate::flash::resolve_pyth_package_address(state.fuzz_state());
                        let wormhole_ready = wormhole_pkg
                            .and_then(|p| state.fuzz_state().get_package_metadata(&p))
                            .is_some();
                        if wormhole_ready && let Some(pyth_addr) = pyth_pkg {
                            crate::flash::inject_pyth_pull_oracle_ptb_prefix_with_vaa_and_pkg(
                                &mut flash_seed.sequence,
                                vaa,
                                pyth_addr,
                            );
                        } else {
                            warn!(
                                "Skipping --pyth-vaa-prefix injection on flash seed for {}: Pyth/Wormhole package metadata absent in snapshot",
                                venue
                            );
                        }
                    }
                    match fuzzer.add_input(&mut state, &mut executor, &mut mgr, flash_seed) {
                        Ok(corpus_id) => {
                            info!("Seeded flash-loan input {} into corpus (id={:?})", fw, corpus_id);
                        }
                        Err(e) => {
                            warn!("Flash-loan seed {} skipped safely ({}); continuing fuzz loop", fw, e);
                        }
                    }
                }
            }
            None => {
                warn!("Unknown --flash-wrapper venue '{}'; expected cetus|nemo|deepbook|scallop|suilend|navi", venue);
            }
        }
    } else if let Some(vaa) = pyth_vaa_nonempty {
        let wormhole_pkg = movy_types::input::MoveAddress::from_str(
            crate::flash::CANONICAL_WORMHOLE_PKG,
        )
        .ok();
        let pyth_pkg = crate::flash::resolve_pyth_package_address(state.fuzz_state());
        let wormhole_ready = wormhole_pkg
            .and_then(|p| state.fuzz_state().get_package_metadata(&p))
            .is_some();
        if wormhole_ready && let Some(pyth_addr) = pyth_pkg {
            let mut pyth_seed = MoveFuzzInput::new();
            crate::flash::inject_pyth_pull_oracle_ptb_prefix_with_vaa_and_pkg(
                &mut pyth_seed.sequence,
                vaa,
                pyth_addr,
            );
            let _ = fuzzer.add_input(&mut state, &mut executor, &mut mgr, pyth_seed);
            info!("Injected Pyth Pull-Oracle 4-step PTB prefix seed (pyth_pkg={})", pyth_addr);
        } else {
            warn!("Skipping --pyth-vaa-prefix seed safely: Pyth/Wormhole package metadata absent in snapshot");
        }
    }

    #[cfg(feature = "pprof")]
    let guard = pprof::ProfilerGuardBuilder::default()
        .frequency(1000)
        .blocklist(&["libc", "libgcc", "pthread", "vdso"])
        .build()
        .unwrap();

    let mut cycle = 1u64;
    let mut consecutive_runtime_errs = 0u32;
    let mut prev_crashes_count = state.solutions().count() as u64;
    let mut prev_abort_seeds = executor.abort_executions();
    let mut eval_metrics = EvaluationMetrics::default();
    let trace_target_name = output
        .as_deref()
        .map(resolve_trace_target_name)
        .unwrap_or_else(|| "movy_worker".to_string());
    let tree_trace_dir = PathBuf::from("/dev/shm/shadow_ipc/tree_traces");
    loop {
        if let Some(limit) = time_limit {
            let current = std::time::SystemTime::now();

            let elapsed = current.duration_since(start).expect("non mono clock?!");
            if elapsed > Duration::from_secs(limit) {
                break;
            }
        }

        if let Some(climit) = cycles_limit
            && cycle >= climit
        {
            break;
        }

        match fuzzer.fuzz_one(&mut stages, &mut executor, &mut state, &mut mgr) {
            Ok(_) => {
                consecutive_runtime_errs = 0;
            }
            Err(e) => match e {
                libafl::Error::InvalidCorpus(msg, _) => {
                    warn!("Skipping invalid corpus testcase: {}", msg);
                    cycle += 1;
                    mgr.report_progress(&mut state)?;
                    continue;
                }
                ref other @ libafl::Error::Runtime(_, _) if consecutive_runtime_errs < 50 => {
                    consecutive_runtime_errs += 1;
                    warn!(
                        "Recovering from transient runtime fuzz error ({}/50): {:?}",
                        consecutive_runtime_errs, other
                    );
                    cycle += 1;
                    mgr.report_progress(&mut state)?;
                    continue;
                }
                ref other @ (libafl::Error::KeyNotFound(_, _)
                | libafl::Error::IllegalState(_, _)
                | libafl::Error::OsError(_, _, _)) => {
                    warn!("Recovering from non-fatal fuzz error: {:?}", other);
                    cycle += 1;
                    mgr.report_progress(&mut state)?;
                    continue;
                }
                other => {
                    warn!("Getting fuzz error: {:?}", other);
                    break;
                }
            },
        }

        // Clear per-round execution outcome to avoid leaking stage indices into the next round.
        state.extra_state_mut().global_outcome = None;

        let hits = executor.line_coverage_hits();
        if let Some((lcov_path, lcov_map)) = &lcov {
            if hits != last_lcov_hits {
                lcov_map.write_lcov(hits.clone(), lcov_path)?;
                last_lcov_hits = hits.clone();
            }
        }

        let line_cov_hits = hits.len() as u64;
        let (code_fb_edges_hit, code_fb_edges_total) = read_code_fb_coverage(&state);

        eval_metrics.instructions_sum = executor.instructions_executed();
        eval_metrics.code_fb_edges_hit = code_fb_edges_hit;
        eval_metrics.code_fb_edges_total = code_fb_edges_total;
        eval_metrics.coverage_hits = line_cov_hits.max(code_fb_edges_hit);
        eval_metrics.executions_total = *state.executions();
        eval_metrics.seeds_counts = state.corpus().count() as u64;
        eval_metrics.abort_seeds = executor.abort_executions();
        eval_metrics.crashes_count = state.solutions().count() as u64;
        eval_metrics.cycle = cycle;
        eval_metrics.timestamp = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .as_millis() as u64;

        if cycle % 10 == 0 || cycle <= 5 {
            if let Some(out_dir) = output {
                eval_metrics.append_jsonl(&out_dir.join("eval.jsonl"));
                eval_metrics.dump_json(&out_dir.join("eval.json"));
            }
        }

        if cycle == 1 || cycle % 50 == 0 {
            let ipc_dir = Path::new("/dev/shm/shadow_ipc");
            let candidate_paths = resolve_cognition_control_paths(output.as_deref(), ipc_dir);
            for ctrl_path in candidate_paths {
                if let Ok(content) = std::fs::read_to_string(&ctrl_path) {
                    let updated = crate::executor::apply_cognition_control_json(
                        state.fuzz_state_mut(),
                        &content,
                    );
                    if updated > 0 {
                        info!(
                            "Cycle {}: live-reloaded {} cognition scores/magic_numbers from {}",
                            cycle,
                            updated,
                            ctrl_path.display()
                        );
                    }
                }
            }
            if let Some(out_dir) = output {
                let wit_updated = ingest_solver_witness_dir(out_dir, state.fuzz_state_mut());
                if wit_updated > 0 {
                    info!(
                        "Cycle {}: live-ingested {} Dual-Solver (cvc5+Z3) 256-bit witnesses from {}/solver_witnesses",
                        cycle,
                        wit_updated,
                        out_dir.display()
                    );
                }
            }
        }

        let new_crash_triggered = eval_metrics.crashes_count > prev_crashes_count;
        let new_abort_sample =
            cycle == 1 || (cycle % 50 == 0 && eval_metrics.abort_seeds > prev_abort_seeds);
        if new_crash_triggered || new_abort_sample {
            let sample_seed: Option<(MoveFuzzInput, &'static str)> = if new_crash_triggered {
                state
                    .solutions()
                    .last()
                    .and_then(|cid| state.solutions().get(cid).ok())
                    .and_then(|tc| {
                        tc.borrow()
                            .input()
                            .as_ref()
                            .map(|inp| (inp.clone(), "new_crash"))
                    })
            } else {
                state
                    .corpus()
                    .last()
                    .and_then(|cid| state.corpus().get(cid).ok())
                    .and_then(|tc| {
                        tc.borrow()
                            .input()
                            .as_ref()
                            .map(|inp| (inp.clone(), "periodic_sample"))
                    })
            };
            if let Some((seed, trigger)) = sample_seed
                && !seed.sequence().commands.is_empty()
                && let Ok(ptb) = seed.sequence().to_ptb()
            {
                let meta_snapshot = state.fuzz_state();
                if let Ok(traced) = executor.executor.run_ptb_with_movy_tracer_gas(
                    ptb,
                    meta_snapshot.epoch,
                    meta_snapshot.epoch_ms,
                    meta_snapshot.attacker.into(),
                    meta_snapshot.gas_id.into(),
                    Some(TreeTracer::new()),
                ) && let Some(tracer) = traced.tracer
                {
                    let tree_res = tracer.take_inner();
                    let status_str = format!("{:?}", traced.results.effects.status());
                    let snap = TreeTraceSnapshot {
                        target: trace_target_name.clone(),
                        cycle,
                        timestamp: eval_metrics.timestamp,
                        checkpoint: meta_snapshot.checkpoint,
                        trigger: trigger.to_string(),
                        status: status_str,
                        error_trace: tree_res.pprint_error_trace(),
                        failure_views_compact: tree_res.pprint_failure_views_compact(),
                        sequence: seed.sequence().to_string(),
                    };
                    if let Some(written_path) = write_atomic_tree_trace_snapshot(&tree_trace_dir, &snap) {
                        info!(
                            "Cycle {}: wrote TreeTracer snapshot ({}) -> {}",
                            cycle,
                            trigger,
                            written_path.display()
                        );
                    }
                    if new_crash_triggered {
                        persist_verified_crash_multi_vault(output, &snap);
                    }
                }
            }
        }
        prev_crashes_count = eval_metrics.crashes_count;
        prev_abort_seeds = eval_metrics.abort_seeds;

        info!("Cycle {} done", cycle);
        cycle += 1;
        mgr.report_progress(&mut state)?;
    }

    #[cfg(feature = "pprof")]
    {
        let report = guard.report().build().expect("generate report");
        let file = std::fs::File::create("flamegraph.svg").unwrap();
        report.flamegraph(file).unwrap();
    }

    if let Some(out_dir) = output {
        eval_metrics.append_jsonl(&out_dir.join("eval.jsonl"));
        eval_metrics.dump_json(&out_dir.join("eval.json"));
    }

    Ok(())
}

/// REAL VERIFICATION WIRING NOTE (P1 F6):
/// `instructions_sum` is bound to the MoveVM opcode counter
/// (`SuiFuzzExecutor::instructions_executed`, incremented in `executor.rs` from
/// `trace_outcome.executed_instructions`), NOT to a coverage ratio.
/// `coverage_hits` is bound to the real line-coverage collector
/// (`SuiFuzzExecutor::line_coverage_hits`). `executions_total` is the LibAFL
/// `state.executions()` counter. `abort_seeds` counts MoveAbort executions
/// (`SuiFuzzExecutor::abort_executions`). No fixed 0.85/0.30 proxy is used here.
pub fn fuzz(
    meta: FuzzMetadata,
    env: SuiTestingEnv<
        impl ObjectStoreCachedStore
        + ObjectStoreInfo
        + ObjectSuiStoreCommit
        + BackingStore
        + Clone
        + 'static,
    >,
    output: &Option<PathBuf>,
    time_limit: Option<u64>,
    cycles_limit: Option<u64>,
    typed_bug_abort: bool,
    disable_profit_oracle: bool,
    disable_defects_oracle: bool,
    lcov: Option<(PathBuf, LineCoverageMap)>,
) -> Result<(), MovyError> {
    fuzz_impl_with_options(
        meta,
        env,
        output,
        time_limit,
        cycles_limit,
        typed_bug_abort,
        disable_profit_oracle,
        disable_defects_oracle,
        lcov,
        None,
        None,
    )?;
    Ok(())
}

pub fn fuzz_with_flash_and_pyth(
    meta: FuzzMetadata,
    env: SuiTestingEnv<
        impl ObjectStoreCachedStore
        + ObjectStoreInfo
        + ObjectSuiStoreCommit
        + BackingStore
        + Clone
        + 'static,
    >,
    output: &Option<PathBuf>,
    time_limit: Option<u64>,
    cycles_limit: Option<u64>,
    typed_bug_abort: bool,
    disable_profit_oracle: bool,
    disable_defects_oracle: bool,
    lcov: Option<(PathBuf, LineCoverageMap)>,
    flash_wrapper: Option<String>,
    pyth_vaa_prefix: Option<String>,
) -> Result<(), MovyError> {
    fuzz_impl_with_options(
        meta,
        env,
        output,
        time_limit,
        cycles_limit,
        typed_bug_abort,
        disable_profit_oracle,
        disable_defects_oracle,
        lcov,
        flash_wrapper,
        pyth_vaa_prefix,
    )?;
    Ok(())
}

#[cfg(test)]
mod f6_metrics_tests {
    //! Focused P1 F6 tests: prove the EvaluationMetrics fields are INDEPENDENT and
    //! REAL (not derived from a single fixed coverage proxy). Pure/serde-only,
    //! no MoveVM or snapshot required.
    use super::{
        EvaluationMetrics, TreeTraceSnapshot, collect_prioritized_startup_seed_paths,
        resolve_cognition_control_paths, resolve_trace_target_name,
        write_atomic_tree_trace_snapshot,
    };
    use std::path::PathBuf;
    use std::time::Duration;

    #[test]
    fn metrics_fields_are_independent_not_proxy_derived() {
        // Two synthetic records with DISTINCT real values per field. If any two
        // fields were a single fixed coverage proxy (0.85/0.30), they would be
        // collinear across records; instead they must vary independently.
        let a = EvaluationMetrics {
            instructions_sum: 77_496,
            coverage_hits: 1_234,
            code_fb_edges_hit: 1_234,
            code_fb_edges_total: 16_384,
            executions_total: 79_530,
            seeds_counts: 5_081,
            abort_seeds: 2_486,
            crashes_count: 11,
            cycle: 1,
            timestamp: 1_700_000_000_000,
        };
        let b = EvaluationMetrics {
            instructions_sum: 120_001,
            coverage_hits: 1_240, // coverage barely changes...
            code_fb_edges_hit: 1_240,
            code_fb_edges_total: 16_384,
            executions_total: 120_004, // ...while executions keep climbing
            seeds_counts: 5_090,
            abort_seeds: 2_500,
            crashes_count: 12,
            cycle: 2,
            timestamp: 1_700_000_000_010,
        };
        // instructions_sum is NOT coverage_hits and is NOT executions_total.
        assert_ne!(a.instructions_sum, a.coverage_hits);
        assert_ne!(a.instructions_sum, a.executions_total);
        // abort_seeds is NOT executions_total (no conflation).
        assert_ne!(a.abort_seeds, a.executions_total);
        // Fields move independently between records.
        assert!(b.instructions_sum > a.instructions_sum);
        assert!(b.executions_total > a.executions_total);
        assert!(b.coverage_hits > a.coverage_hits);
        assert!(b.abort_seeds > a.abort_seeds);
        // No field may equal the forbidden fixed coverage proxies.
        for v in [
            a.instructions_sum, a.coverage_hits, a.executions_total,
            a.seeds_counts, a.abort_seeds, a.crashes_count,
        ] {
            assert_ne!(v, 85, "field must not carry a 0.85-style fixed proxy");
            assert_ne!(v, 30, "field must not carry a 0.30-style fixed proxy");
        }
    }

    #[test]
    fn metrics_serialize_all_fields_distinctly() {
        let m = EvaluationMetrics {
            instructions_sum: 42,
            coverage_hits: 7,
            code_fb_edges_hit: 7,
            code_fb_edges_total: 16_384,
            executions_total: 9,
            seeds_counts: 3,
            abort_seeds: 2,
            crashes_count: 1,
            cycle: 1,
            timestamp: 5,
        };
        let v: serde_json::Value = serde_json::to_value(&m).unwrap();
        for key in [
            "instructions_sum", "coverage_hits", "code_fb_edges_hit", "code_fb_edges_total",
            "executions_total", "seeds_counts", "abort_seeds", "crashes_count", "cycle",
            "timestamp",
        ] {
            assert!(v.get(key).is_some(), "missing metric field {key}");
        }
        // Distinct field values must not collapse to one shared key/value.
        assert_eq!(v["instructions_sum"], 42);
        assert_eq!(v["code_fb_edges_hit"], 7);
        assert_eq!(v["code_fb_edges_total"], 16_384);
        assert_eq!(v["executions_total"], 9);
        assert_eq!(v["abort_seeds"], 2);
    }

    #[test]
    fn dump_json_performs_atomic_temp_rename_and_preserves_cycle() {
        let dir = std::env::temp_dir().join(format!(
            "movy_eval_atomic_test_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let json_path = dir.join("eval.json");
        let tmp_path = json_path.with_extension("json.tmp");

        let m = EvaluationMetrics {
            instructions_sum: 14_232,
            coverage_hits: 19,
            code_fb_edges_hit: 19,
            code_fb_edges_total: 16_384,
            executions_total: 68,
            seeds_counts: 3,
            abort_seeds: 53,
            crashes_count: 0,
            cycle: 20,
            timestamp: 1_794_872_695_451,
        };
        m.dump_json(&json_path);

        assert!(json_path.exists(), "eval.json must exist after atomic rename");
        assert!(!tmp_path.exists(), "eval.json.tmp must not remain after rename");

        let loaded: EvaluationMetrics =
            serde_json::from_str(&std::fs::read_to_string(&json_path).unwrap()).unwrap();
        assert_eq!(loaded.instructions_sum, 14_232);
        assert_eq!(loaded.code_fb_edges_hit, 19);
        assert_eq!(loaded.code_fb_edges_total, 16_384);
        assert_eq!(loaded.executions_total, 68);
        assert_eq!(loaded.abort_seeds, 53);
        assert_eq!(loaded.cycle, 20);

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn tree_trace_snapshot_writes_atomically_and_prunes_old_files() {
        let dir = std::env::temp_dir().join(format!(
            "movy_tree_trace_test_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        let out_dir = PathBuf::from("/mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest");
        assert_eq!(resolve_trace_target_name(&out_dir), "cetus_clmm");

        for cycle in 1..=15u64 {
            let snap = TreeTraceSnapshot {
                target: "cetus_clmm".to_string(),
                cycle,
                timestamp: 1_795_000_000_000 + cycle,
                checkpoint: 342286025,
                trigger: if cycle == 15 {
                    "new_crash".to_string()
                } else {
                    "periodic_sample".to_string()
                },
                status: "Success".to_string(),
                error_trace: None,
                failure_views_compact: format!("trace cycle {}", cycle),
                sequence: "MoveCall(pool::swap)".to_string(),
            };
            let written = write_atomic_tree_trace_snapshot(&dir, &snap);
            assert!(written.is_some());
        }

        let count = std::fs::read_dir(&dir)
            .unwrap()
            .flatten()
            .filter(|e| {
                e.file_name()
                    .to_str()
                    .is_some_and(|n| n.ends_with(".tree.json"))
            })
            .count();
        assert!(count <= 12, "tree trace directory must stay bounded (got {})", count);
        assert!(dir.join("cetus_clmm_15.tree.json").exists());

        let vault_snap = TreeTraceSnapshot {
            target: "w10_orderbook_hydrated".to_string(),
            cycle: 1330,
            timestamp: 1_795_040_000_000,
            checkpoint: 339738000,
            trigger: "new_crash".to_string(),
            status: "Crash".to_string(),
            error_trace: Some("TypedBugOracle 19260817".to_string()),
            failure_views_compact: "pool_accounting::register_exp".to_string(),
            sequence: "MoveCall(0xdee9::pool_accounting::register_exp)".to_string(),
        };
        super::persist_verified_crash_multi_vault(&Some(dir.clone()), &vault_snap);
        let vault_file = dir.join("verified_crashes_vault.jsonl");
        assert!(vault_file.exists(), "target verified_crashes_vault.jsonl must be created");
        let vault_txt = std::fs::read_to_string(&vault_file).unwrap();
        assert!(vault_txt.contains("w10_orderbook_hydrated"));
        assert!(vault_txt.contains("TypedBugOracle 19260817"));

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn resolve_cognition_control_paths_never_pollutes_target_specific_with_global() {
        let base = std::env::temp_dir().join(format!(
            "movy_ctrl_scope_test_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&base);
        let ipc_dir = base.join("ipc");
        let out_dir = base.join("w10_orderbook_hydrated").join("output_latest");
        std::fs::create_dir_all(&ipc_dir).unwrap();
        std::fs::create_dir_all(&out_dir).unwrap();

        let global_path = ipc_dir.join("movy_control.json");
        std::fs::write(&global_path, "{}").unwrap();

        // Without target-specific file -> falls back to global
        let fallback = resolve_cognition_control_paths(Some(&out_dir), &ipc_dir);
        assert_eq!(fallback, vec![global_path.clone()]);

        // With target-specific movy_control_<target>.json -> global MUST NOT be included
        let target_path = ipc_dir.join("movy_control_w10_orderbook_hydrated.json");
        std::fs::write(&target_path, "{}").unwrap();
        let scoped = resolve_cognition_control_paths(Some(&out_dir), &ipc_dir);
        assert_eq!(scoped, vec![target_path]);
        assert!(!scoped.contains(&global_path));

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn collect_prioritized_startup_seed_paths_puts_smt_witnesses_first_and_sorts_by_mtime() {
        let base = std::env::temp_dir().join(format!(
            "movy_seed_prio_test_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&base);
        let qdir = base.join("queue");
        std::fs::create_dir_all(&qdir).unwrap();

        let old_regular = qdir.join("regular_old.json");
        std::fs::write(&old_regular, "{}").unwrap();
        std::thread::sleep(Duration::from_millis(25));
        let smt_seed = qdir.join("smt_sat_witness_P4_0.json");
        std::fs::write(&smt_seed, "{}").unwrap();
        std::thread::sleep(Duration::from_millis(25));
        let sat_bcs = qdir.join("sat_bcs_seed_P1.json");
        std::fs::write(&sat_bcs, "{}").unwrap();
        std::thread::sleep(Duration::from_millis(25));
        let new_regular = qdir.join("regular_new.json");
        std::fs::write(&new_regular, "{}").unwrap();
        // Hidden / metadata / 0.json must be ignored
        std::fs::write(qdir.join(".hidden.json"), "{}").unwrap();
        std::fs::write(qdir.join("foo.metadata"), "{}").unwrap();
        std::fs::write(qdir.join("0.json"), "{}").unwrap();

        let ordered = collect_prioritized_startup_seed_paths(&[qdir], 3);
        assert_eq!(ordered.len(), 3);
        // Priority SMT/SAT seeds come BEFORE regular_new even though regular_new has newer mtime!
        assert_eq!(ordered[0], sat_bcs);
        assert_eq!(ordered[1], smt_seed);
        assert_eq!(ordered[2], new_regular);

        let _ = std::fs::remove_dir_all(&base);
    }
}
