use std::{path::PathBuf, sync::Arc};

use clap::Args;
use color_eyre::eyre::eyre;
use movy_fuzz::operations::sui_fuzz;
use movy_replay::{db::ObjectStoreCachedStore, env::SuiTestingEnv};
use movy_sui::{
    database::{cache::CachedStore, empty::EmptyStore, graphql::GraphQlDatabase},
    lcov::LineCoverageMap,
    rpc::grpc::SuiGrpcArg,
    utils::TrivialBackStore,
};
use movy_types::error::MovyError;
use serde::{Deserialize, Serialize};

use crate::sui::{
    env::{FuzzTargetArgs, SuiTargetArgs},
    prepare::prepare_fuzz_context,
    utils::{
        MovyInitRoles, RngSeed, SuiOnchainArguments, may_save_bytes, may_save_json_value,
        read_bcs_value,
    },
};

#[derive(Args, Clone, Debug, Serialize, Deserialize)]
pub struct SuiFuzzArgs {
    #[clap(flatten)]
    pub roles: MovyInitRoles,
    #[arg(
        short,
        long,
        help = "rpc to use",
        default_value = "https://fullnode.mainnet.sui.io"
    )]
    pub rpc: SuiGrpcArg,
    #[arg(long, help = "Time limit of the fuzzing campaign")]
    pub time_limit: Option<u64>,
    #[arg(long, help = "Cycle limit fo the fuzzing campaign")]
    pub cycle_limit: Option<u64>,
    #[clap(flatten)]
    pub seed: RngSeed,
    #[arg(short, long, help = "Ouput directory to save all contents")]
    pub output: Option<PathBuf>,
    #[arg(
        short,
        long,
        help = "Force removal of the output directory",
        env = "MOVY_FORCE_REMOVAL"
    )]
    pub force_removal: bool,

    #[arg(short, long, help = "Enable GraphQL fallback")]
    pub graphql: bool,
    #[arg(long, help = "Enable GraphQL during deployment")]
    pub graphql_deployment: bool,

    #[clap(flatten)]
    pub onchain: SuiOnchainArguments,
    #[clap(flatten)]
    pub target: SuiTargetArgs,
    #[clap(flatten)]
    pub filters: FuzzTargetArgs,
    #[arg(
        long,
        help = "Detect typed bug via abort code 19260817 instead of oracle event",
        default_value_t = false
    )]
    pub typed_bug_abort: bool,
    #[arg(
        long,
        help = "Disable profit oracle (ProceedsOracle)",
        default_value_t = false
    )]
    pub disable_profit_oracle: bool,
    #[arg(
        long,
        help = "Disable defect oracles (others including typed bug event-based checks)",
        default_value_t = false
    )]
    pub disable_defects_oracle: bool,
    #[arg(long, help = "Write line coverage in lcov format to this file")]
    pub lcov: Option<PathBuf>,
    #[arg(
        long,
        help = "Optional flash-loan venue wrapper (cetus, nemo, deepbook, scallop, navi)"
    )]
    #[serde(default)]
    pub flash_wrapper: Option<String>,
    #[arg(
        long,
        help = "Optional Pyth Pull-Oracle VAA prefix payload (hex or UTF-8) prepended as 4-step PTB prefix"
    )]
    #[serde(default)]
    pub pyth_vaa_prefix: Option<String>,
}

impl SuiFuzzArgs {
    pub async fn run(self) -> Result<(), MovyError> {
        if let Some(output) = &self.output {
            if output.exists() {
                if self.force_removal {
                    tracing::info!("Force removal requested, removing {}", output.display());
                    std::fs::remove_dir_all(output)?;
                } else {
                    tracing::info!("Zero-Belobog snapshot protection: Preserving existing directory {}", output.display());
                }
            }
            std::fs::create_dir_all(output)?;
        }
        may_save_json_value(&self.output, "args.json", &self)?;
        let cached_ready = !self.force_removal && self.output.as_ref().map(|p| {
            let env_p = p.join("env.bin");
            let meta_p = p.join("fuzz_meta.json");
            env_p.exists() && meta_p.exists() && env_p.metadata().map(|m| m.len() > 65_536).unwrap_or(false) && meta_p.metadata().map(|m2| m2.len() > 65_536).unwrap_or(false)
        }).unwrap_or(false);

        let (meta, dump) = if cached_ready {
            let out_dir = self.output.as_ref().unwrap();
            let env_p = out_dir.join("env.bin");
            let meta_p = out_dir.join("fuzz_meta.json");
            tracing::info!("Fast-restoring cached snapshot from {} and {}", env_p.display(), meta_p.display());
            let meta_reader = std::io::BufReader::with_capacity(8 * 1024 * 1024, std::fs::File::open(&meta_p)?);
            let env_reader = std::io::BufReader::with_capacity(8 * 1024 * 1024, std::fs::File::open(&env_p)?);
            let loaded_meta: movy_fuzz::meta::FuzzMetadata = serde_json::from_reader(meta_reader)?;
            let loaded_dump: movy_sui::database::cache::CachedSnapshot = bcs::from_reader(env_reader)?;
            (loaded_meta, loaded_dump)
        } else {
            let prepared = prepare_fuzz_context(
                &self.roles,
                &self.rpc,
                &self.seed,
                self.graphql_deployment,
                &self.onchain,
                &self.target,
                &self.filters,
            )
            .await?;
            let testing_env = prepared.env;
            let meta = prepared.meta;
            may_save_json_value(&self.output, "fuzz_meta.json", &meta)?;
            may_save_json_value(&self.output, "movy_internal_graph.json", &meta)?;
            may_save_bytes(&self.output, "env.bin", &testing_env.inner().dump().await?)?;
            let inner = testing_env.into_inner();
            let inner = Arc::try_unwrap(inner).unwrap();
            let dump = inner.inner.take();
            (meta, dump)
        };
        let lcov = self
            .lcov
            .as_ref()
            .map(|path| {
                LineCoverageMap::for_locals_with_package_ids(
                    self.target.locals.as_deref().unwrap_or_default(),
                    true,
                    &meta.target_packages,
                    &self.target.isolation.without_extra_sources(),
                )?
                .map(|map| (path.clone(), map))
                .ok_or_else(|| {
                    MovyError::from(eyre!("--lcov requires at least one --locals package"))
                })
            })
            .transpose()?;
        // Zero-Belobog High-Throughput RAM Mode: dump (192+ MB CachedSnapshot) is already
        // restored in memory; never block the LibAFL hot loop on remote GraphQL HTTP calls.
        let inner = if self.graphql {
            TrivialBackStore::T1(GraphQlDatabase::new_mystens(meta.checkpoint))
        } else {
            TrivialBackStore::T2(EmptyStore)
        };
        let store = CachedStore::new(inner);
        let self_env_canon = self
            .output
            .as_ref()
            .and_then(|p| std::fs::canonicalize(p.join("env.bin")).ok());
        let mut seen_snaps: Vec<(std::path::PathBuf, u64)> = Vec::new();
        for snap in [
            "/dev/shm/shadow/hydrated_master_snapshot/env.bin",
            "/dev/shm/shadow/master_env.bin",
            "/mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest/env.bin",
            "/mnt/disks/shadow-data/movy_runs/sui_x_oracle_rules/output_latest/env.bin",
            "/mnt/disks/shadow-data/movy_runs/turbos_bucket_aftermath/output_latest/env.bin",
            "/mnt/disks/shadow-data/movy_runs/deepbook/output_latest/env.bin",
        ] {
            let p = std::path::Path::new(snap);
            if !p.exists() {
                continue;
            }
            let Ok(meta_fs) = std::fs::metadata(p) else {
                continue;
            };
            let len = meta_fs.len();
            if len <= 1_048_576 {
                continue;
            }
            let canon = std::fs::canonicalize(p).unwrap_or_else(|_| p.to_path_buf());
            if self_env_canon.as_ref() == Some(&canon) {
                continue;
            }
            // Skip byte-identical master copies (e.g. master_env.bin copied from cetus_clmm).
            if seen_snaps
                .iter()
                .any(|(sc, sl)| *sc == canon || (*sl == len && len > 50_000_000))
            {
                continue;
            }
            if let Ok(base_snap) = read_bcs_value::<movy_sui::database::cache::CachedSnapshot>(p) {
                tracing::info!(
                    "Pre-seeding CachedStore from hydrated snapshot {} ({} bytes)",
                    p.display(),
                    len
                );
                store.restore_snapshot(base_snap);
                seen_snaps.push((canon, len));
            }
        }
        let initial_env_len = self
            .output
            .as_ref()
            .and_then(|p| std::fs::metadata(p.join("env.bin")).ok())
            .map(|m| m.len())
            .unwrap_or(0);
        store.restore_snapshot(dump);
        if initial_env_len > 0 && initial_env_len < 10_485_760 {
            if let Some(out_dir) = &self.output {
                if let Ok(merged_bytes) = bcs::to_bytes(&store.dump_snapshot()) {
                    let tmp_p = out_dir.join("env.bin.tmp");
                    let dst_p = out_dir.join("env.bin");
                    if std::fs::write(&tmp_p, &merged_bytes).is_ok() {
                        let _ = std::fs::rename(&tmp_p, &dst_p);
                        tracing::info!(
                            "Persisted merged hydrated snapshot to {} ({} bytes)",
                            dst_p.display(),
                            merged_bytes.len()
                        );
                    }
                }
            }
        }
        let flash_wrapper = self.flash_wrapper.clone();
        let pyth_vaa_prefix = self.pyth_vaa_prefix.clone();
        tokio::task::spawn_blocking(move || {
            let env = SuiTestingEnv::new(store.wrapped());
            if flash_wrapper.is_some() || pyth_vaa_prefix.is_some() {
                sui_fuzz::fuzz_with_flash_and_pyth(
                    meta,
                    env,
                    &self.output,
                    self.time_limit,
                    self.cycle_limit,
                    self.typed_bug_abort,
                    self.disable_profit_oracle,
                    self.disable_defects_oracle,
                    lcov,
                    flash_wrapper,
                    pyth_vaa_prefix,
                )
            } else {
                sui_fuzz::fuzz(
                    meta,
                    env,
                    &self.output,
                    self.time_limit,
                    self.cycle_limit,
                    self.typed_bug_abort,
                    self.disable_profit_oracle,
                    self.disable_defects_oracle,
                    lcov,
                )
            }
        })
        .await??;
        Ok(())
    }
}
