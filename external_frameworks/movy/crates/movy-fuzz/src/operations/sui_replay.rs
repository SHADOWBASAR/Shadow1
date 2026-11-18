use libafl::{
    Evaluator, HasMetadata, StdFuzzer,
    corpus::{Corpus, InMemoryCorpus},
    events::SimpleEventManager,
    feedback_and_fast,
    feedbacks::{CrashFeedback, ExitKindFeedback, MaxMapPow2Feedback},
    monitors::SimpleMonitor,
    schedulers::QueueScheduler,
    state::{HasCorpus, HasSolutions, StdState},
};
use libafl_bolts::tuples::tuple_list;
use movy_replay::{
    db::{ObjectStoreCachedStore, ObjectStoreInfo, ObjectStoreMintObject},
    env::SuiTestingEnv,
    exec::SuiExecutor,
    tracer::{fuzz::PackageResolvedCache, tree::TreeTracer},
};
use movy_sui::database::cache::ObjectSuiStoreCommit;
use movy_types::error::MovyError;
use sui_types::{
    effects::TransactionEffectsAPI,
    storage::{BackingPackageStore, BackingStore, ObjectStore},
};

use crate::{
    executor::SuiFuzzExecutor,
    input::MoveFuzzInput,
    meta::{FuzzMetadata, HasFuzzMetadata},
    operations::fuzz::{OkFeedback, code_observer},
    state::{HasFuzzEnv, SuperState},
    utils::AppendOutcomeFeedback,
};

pub fn sui_plain_replay_seed<T>(
    env: SuiTestingEnv<T>,
    meta: FuzzMetadata,
    seed: MoveFuzzInput,
    trace: bool,
) -> Result<(), MovyError>
where
    T: ObjectStore
        + BackingStore
        + ObjectSuiStoreCommit
        + ObjectStoreMintObject
        + ObjectStoreInfo
        + BackingPackageStore
        + Clone
        + 'static,
{
    let inner = env.into_inner();
    let balance_db = inner.clone();
    let executor = SuiExecutor::new(inner)?;
    let tracer = if trace { Some(TreeTracer::new()) } else { None };
    let out = executor.run_ptb_with_movy_tracer_gas(
        seed.sequence.to_ptb()?,
        meta.epoch,
        meta.epoch_ms,
        meta.attacker.into(),
        meta.gas_id.into(),
        tracer,
    )?;
    tracing::info!("Replay status is {:?}", &out.results.effects.status());
    if let Some(tracer) = out.tracer {
        let tree = tracer.take_inner();
        let views = tree.pprint_failure_views();
        if views.trim().is_empty() {
            println!("Trace:\n{}", tree.pprint());
        } else {
            println!("Trace:\n{}", views);
        }
    }
    if let Some(bc) = crate::oracles::sui::proceeds::get_balance_changes_from_effect(
        &balance_db,
        &out.results.effects,
        Vec::new(),
        meta.gas_id.into(),
    ) {
        let net_positive_mist: i128 = bc.iter().filter(|c| c.amount > 0).map(|c| c.amount).sum();
        if net_positive_mist > 0 {
            println!("delta_mist={}", net_positive_mist);
        }
    }

    Ok(())
}

pub fn sui_fuzz_replay_seed<T>(
    env: SuiTestingEnv<T>,
    meta: FuzzMetadata,
    seed: MoveFuzzInput,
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

    let mut corpus_feedback = feedback_and_fast!(
        ExitKindFeedback::<OkFeedback>::new(),
        AppendOutcomeFeedback {},
        coverage_feedback
    );
    let mut crash_feedback = feedback_and_fast!(CrashFeedback::new(), AppendOutcomeFeedback {});

    let corpus = InMemoryCorpus::new();
    let crashes = InMemoryCorpus::new();

    let state = StdState::new(
        meta.rand.clone(),
        corpus,
        crashes,
        &mut corpus_feedback,
        &mut crash_feedback,
    )?;
    let attacker = meta.attacker;

    let mut state = SuperState::new(state, env);

    state.add_metadata::<FuzzMetadata>(meta);

    let executor_inner = SuiExecutor::new(state.fuzz_env().inner().clone())?;
    let mut executor = SuiFuzzExecutor {
        executor: executor_inner,
        ob: tuple_list!(code_observer),
        attacker,
        oracles: super::sui_fuzz::oracles(false, false, false),
        packages_cache: PackageResolvedCache::default(),
        line_coverage: None,
        epoch: state.fuzz_state().epoch,
        epoch_ms: state.fuzz_state().epoch_ms,
        instructions_executed: 0,
        abort_executions: 0,
        ph: std::marker::PhantomData,
    };

    let sched = QueueScheduler::new();
    let mut fuzzer = StdFuzzer::new(sched, corpus_feedback, crash_feedback);
    let mut mgr = SimpleEventManager::new(SimpleMonitor::new(|s| tracing::info!("{}", s)));
    let id = fuzzer.add_input(&mut state, &mut executor, &mut mgr, seed.clone())?;

    tracing::info!("The input corpus id is {}", id);
    let case = if let Ok(case) = state.corpus().get(id) {
        tracing::info!("The seed was found in corpus");
        case
    } else {
        tracing::info!("The seed was found in solutions");
        state.solutions().get(id).expect("also not in corpus?!")
    };

    let input_borrow = case.borrow();
    let input = input_borrow.input().as_ref().unwrap();
    let outcome = input.outcome.as_ref().unwrap();
    if outcome != seed.outcome.as_ref().unwrap() {
        tracing::info!("We have different outcome");
        tracing::info!(
            "Previous outcome:\n{:?}\nCurrent outcome:\n{:?}",
            seed.outcome,
            input.outcome
        );
    } else {
        tracing::info!("The replayed outcome is:\n{:?}", input.outcome);
    }
    Ok(())
}
