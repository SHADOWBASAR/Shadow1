use std::{path::PathBuf, str::FromStr, sync::Arc};

use clap::Args;
use color_eyre::eyre::eyre;
use movy_fuzz::{
    input::MoveFuzzInput,
    meta::FuzzMetadata,
    operations::sui_replay::{sui_fuzz_replay_seed, sui_plain_replay_seed},
    oracles::sui::proceeds::get_balance_changes_from_effect,
};
use movy_replay::{
    db::ObjectStoreMintObject,
    env::SuiTestingEnv,
    exec::SuiExecutor,
    tracer::{SelectiveTracer, TeeTracer, lcov::LineCoverageCollector, tree::TreeTracer},
};
use movy_sui::{
    database::{
        cache::{CachedSnapshot, CachedStore},
        file::RocksCachedStore,
        graphql::GraphQlDatabase,
    },
    lcov::LineCoverageMap,
    utils::TrivialBackStore,
};
use movy_types::{
    error::MovyError,
    input::{MoveAddress, MoveTypeTag},
    object::MoveOwner,
};
use sui_types::{base_types::SuiAddress, effects::TransactionEffectsAPI};

use crate::sui::utils::{read_bcs_value, read_value};

#[derive(Args)]
pub struct SuiReplaySeedArgs {
    #[arg(short, long, help = "Path to a seed file")]
    pub seed: PathBuf,
    #[arg(short, long, help = "Path to an env file, usually env.bin")]
    pub env: PathBuf,
    #[arg(
        short,
        long,
        help = "Path to a fuzz meta, usually fuzz_meta.json (optional for plain --trace replay)"
    )]
    pub meta: Option<PathBuf>,
    #[arg(
        long,
        default_value_t = 342_286_025,
        help = "Fallback Sui checkpoint when --meta is omitted"
    )]
    pub checkpoint: u64,
    #[arg(
        long,
        default_value_t = 1303,
        help = "Fallback epoch when --meta is omitted"
    )]
    pub epoch: u64,
    #[arg(
        long,
        default_value_t = 1_793_971_010_672,
        help = "Fallback epoch timestamp in ms when --meta is omitted"
    )]
    pub epoch_ms: u64,
    #[arg(long, help = "Optional attacker address when --meta is omitted")]
    pub attacker: Option<String>,
    #[arg(
        long,
        help = "Redo all fuzzing components including concolic state etc"
    )]
    pub fuzz: bool,
    #[arg(
        long,
        help = "Replay the seed on the top of testing environment, without any fuzzing information"
    )]
    pub trace: bool,
    #[arg(long, help = "Write line coverage in lcov format to this file")]
    pub lcov: Option<PathBuf>,
    #[arg(short, long, help = "Local packages to use for lcov source maps")]
    pub locals: Option<Vec<PathBuf>>,
}

impl SuiReplaySeedArgs {
    pub async fn run(self) -> Result<(), MovyError> {
        tracing::info!("Loading the seed {}", self.seed.display());
        let seed: MoveFuzzInput = read_value(&self.seed)?;
        tracing::info!("Loading the snapshot {}", self.env.display());
        let env: CachedSnapshot = read_bcs_value(&self.env)?;

        let Some(meta_path) = self.meta.as_ref() else {
            if self.fuzz || self.lcov.is_some() {
                return Err(eyre!("--meta is required when --fuzz or --lcov is enabled").into());
            }
            let gql = GraphQlDatabase::new_mystens(self.checkpoint);
            let rocks_dir = std::env::var("SHADOW_MOVY_ROCKS_CACHE_DIR")
                .ok()
                .map(|v| v.trim().to_string())
                .filter(|v| !v.is_empty());
            let store = if let Some(dir) = rocks_dir {
                let path = PathBuf::from(dir).join(format!("replay_{}", self.checkpoint));
                let _ = std::fs::create_dir_all(&path);
                let path_str = path.to_string_lossy().into_owned();
                let rdb = RocksCachedStore::new(&path_str, gql, self.checkpoint, false)?;
                rdb.restore_snapshot(env)?;
                tracing::info!("Restored replay snapshot into RocksCachedStore ({})", path.display());
                Arc::new(TrivialBackStore::T1(rdb))
            } else {
                let db = CachedStore::new(gql);
                tracing::info!("Restoring the snapshot without oversized fuzz_meta.json...");
                db.restore_snapshot(env);
                Arc::new(TrivialBackStore::T2(db))
            };
            let attacker: MoveAddress = match self.attacker.as_deref() {
                Some(raw) => MoveAddress::from_str(raw)?,
                None => SuiAddress::ZERO.into(),
            };
            let gas_id = store.mint_coin(
                MoveTypeTag::from_str("0x2::sui::SUI")?,
                MoveOwner::AddressOwner(attacker),
                10_000_000_000,
            )?;
            let env = SuiTestingEnv::new(store);
            let inner = env.into_inner();
            let balance_db = inner.clone();
            let executor = SuiExecutor::new(inner)?;
            let tracer = if self.trace { Some(TreeTracer::new()) } else { None };
            let out = executor.run_ptb_with_movy_tracer_gas(
                seed.sequence.to_ptb()?,
                self.epoch,
                self.epoch_ms,
                attacker.into(),
                gas_id.into(),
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
            if let Some(bc) = get_balance_changes_from_effect(
                &balance_db,
                &out.results.effects,
                Vec::new(),
                gas_id.into(),
            ) {
                let net_positive_mist: i128 =
                    bc.iter().filter(|c| c.amount > 0).map(|c| c.amount).sum();
                if net_positive_mist > 0 {
                    println!("delta_mist={}", net_positive_mist);
                }
            }
            return Ok(());
        };

        tracing::info!("Loading the fuzz metadata {}", meta_path.display());
        let meta: FuzzMetadata = read_value(meta_path)?;
        let gql = GraphQlDatabase::new_mystens(meta.checkpoint);
        let rocks_dir = std::env::var("SHADOW_MOVY_ROCKS_CACHE_DIR")
            .ok()
            .map(|v| v.trim().to_string())
            .filter(|v| !v.is_empty());
        let db = CachedStore::new(gql.clone());
        tracing::info!("Restoring the snapshot...");
        db.restore_snapshot(env);
        if let Some(dir) = rocks_dir {
            let path = PathBuf::from(dir).join(format!("replay_{}", meta.checkpoint));
            let _ = std::fs::create_dir_all(&path);
            let path_str = path.to_string_lossy().into_owned();
            let rdb = RocksCachedStore::new(&path_str, gql, meta.checkpoint, false)?;
            let snap = db.dump_snapshot();
            rdb.restore_snapshot(snap)?;
            tracing::info!("Seeded RocksCachedStore ({}) for replay", path.display());
        }
        let env = SuiTestingEnv::new(Arc::new(db));
        if self.fuzz && self.trace {
            return Err(eyre!("Fuzz and trace are not supported together").into());
        }
        if let Some(lcov) = &self.lcov {
            if self.fuzz {
                return Err(eyre!("--lcov is only supported for plain replay").into());
            }
            let map = LineCoverageMap::for_locals_with_package_ids(
                self.locals.as_deref().unwrap_or_default(),
                true,
                &meta.target_packages,
                &movy_sui::compile::BuildIsolation::default(),
            )?
            .ok_or_else(|| {
                MovyError::from(eyre!("--lcov requires at least one --locals package"))
            })?;
            let coverage = LineCoverageCollector::new();
            let executor = SuiExecutor::new(env.into_inner())?;
            let tracer = if self.trace {
                SelectiveTracer::T1(TeeTracer(TreeTracer::new(), coverage.tracer()))
            } else {
                SelectiveTracer::T2(coverage.tracer())
            };
            let out = executor.run_ptb_with_movy_tracer_gas(
                seed.sequence.to_ptb()?,
                meta.epoch,
                meta.epoch_ms,
                meta.attacker.into(),
                meta.gas_id.into(),
                Some(tracer),
            )?;
            tracing::info!("Replay status is {:?}", &out.results.effects.status());
            if let Some(SelectiveTracer::T1(TeeTracer(tracer, _))) = out.tracer {
                println!("Trace:\n{}", &tracer.take_inner().pprint_failure_views());
            }
            map.write_lcov(coverage.hits(), lcov)?;
        } else if self.fuzz {
            sui_fuzz_replay_seed(env, meta, seed)?;
        } else {
            sui_plain_replay_seed(env, meta, seed, self.trace)?;
        }

        Ok(())
    }
}
