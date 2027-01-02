use std::{
    collections::{BTreeMap, BTreeSet},
    path::PathBuf,
    sync::Arc,
};

use crate::sui::utils::may_save_json_value;
use clap::Args;
use color_eyre::eyre::eyre;
use movy_fuzz::operations::sui_fuzz;
use movy_replay::{db::ObjectStoreCachedStore, env::SuiTestingEnv};
use movy_sui::{
    database::{
        cache::CachedStore, empty::EmptyStore, file::RocksCachedStore, graphql::GraphQlDatabase,
    },
    lcov::LineCoverageMap,
    rpc::grpc::SuiGrpcArg,
    utils::TrivialBackStore,
};
use movy_types::{
    abi::MovePackageAbi,
    error::MovyError,
    input::{FunctionIdent, MoveAddress},
};
use serde::{Deserialize, Serialize};

#[derive(Debug, Default, Deserialize)]
struct CanonicalAbiOverlay {
    #[serde(default)]
    abis: BTreeMap<MoveAddress, MovePackageAbi>,
    #[serde(default)]
    testing_abis: BTreeMap<MoveAddress, MovePackageAbi>,
    #[serde(default)]
    module_address_to_package: BTreeMap<MoveAddress, MoveAddress>,
}

fn store_has_package_bytecode<T>(store: &CachedStore<T>, pkg_id: &MoveAddress) -> bool {
    let oid = sui_types::base_types::ObjectID::from(*pkg_id);
    store
        .inner
        .borrow()
        .object_id_cached(&oid)
        .is_some_and(|obj| obj.data.try_as_package().is_some())
}

async fn load_canonical_abi_overlay_async() -> Option<CanonicalAbiOverlay> {
    let overlay_env = std::env::var("SHADOW_CANONICAL_ABIS_PATH").ok();
    let overlay_candidates = [
        overlay_env.as_deref(),
        Some("/dev/shm/shadow/canonical_defi_oracle_abis.json"),
        Some("/mnt/disks/shadow-data/shadow_cache/canonical_defi_oracle_abis.json"),
    ];
    let mut chosen: Option<PathBuf> = None;
    for cand in overlay_candidates.into_iter().flatten() {
        let p = PathBuf::from(cand);
        if tokio::fs::metadata(&p)
            .await
            .map(|m| m.is_file())
            .unwrap_or(false)
        {
            chosen = Some(p);
            break;
        }
    }
    let overlay_path = chosen?;
    tokio::task::spawn_blocking(move || {
        let fp = std::fs::File::open(overlay_path).ok()?;
        let reader = std::io::BufReader::with_capacity(2 * 1024 * 1024, fp);
        serde_json::from_reader::<_, CanonicalAbiOverlay>(reader).ok()
    })
    .await
    .ok()
    .flatten()
}

async fn save_bytes_async(
    output: &Option<PathBuf>,
    fname: &str,
    bytes: &[u8],
) -> Result<(), MovyError> {
    if let Some(output) = output.as_ref() {
        let fpath = output.join(fname);
        tokio::fs::write(&fpath, bytes).await?;
    }
    Ok(())
}

async fn save_json_value_async<V: Serialize>(
    output: &Option<PathBuf>,
    fname: &str,
    val: &V,
) -> Result<(), MovyError> {
    if let Some(output) = output.as_ref() {
        let payload = serde_json::to_vec_pretty(val)?;
        if payload == b"null" || payload == b"{}" {
            return Err(MovyError::Other(eyre!(
                "refusing empty JSON artifact: {fname}"
            )));
        }
        let nonce = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_err(|e| MovyError::Other(eyre!("clock error writing {fname}: {e}")))?
            .as_nanos();
        let temporary = output.join(format!(".{fname}.{}.{}.tmp", std::process::id(), nonce));
        let target = output.join(fname);
        let mut file = tokio::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&temporary)
            .await?;
        let result = async {
            use tokio::io::AsyncWriteExt;
            file.write_all(&payload).await?;
            file.sync_all().await?;
            drop(file);
            tokio::fs::rename(&temporary, &target).await
        }
        .await;
        if result.is_err() {
            let _ = tokio::fs::remove_file(&temporary).await;
        }
        result?;
    }
    Ok(())
}

fn hydrate_canonical_abis<T>(
    meta: &mut movy_fuzz::meta::FuzzMetadata,
    store: &CachedStore<T>,
    overlay: Option<CanonicalAbiOverlay>,
) -> (usize, usize) {
    // First prune any previously persisted ABIs/targets whose package bytecode is absent in `store`
    // so cached fuzz_meta.json snapshots cannot emit runtime `package missing` log floods.
    let mut pruned = 0usize;
    let mut missing_existing_pkgs: Vec<MoveAddress> = Vec::new();
    for pkg_id in meta.base.testing_abis.keys() {
        if !pkg_id.is_sui_std() && !store_has_package_bytecode(store, pkg_id) {
            missing_existing_pkgs.push(*pkg_id);
        }
    }
    for pkg_id in &missing_existing_pkgs {
        if meta.base.testing_abis.remove(pkg_id).is_some() {
            pruned += 1;
        }
        meta.base.abis.remove(pkg_id);
    }
    if !missing_existing_pkgs.is_empty() {
        meta.base
            .module_address_to_package
            .retain(|_, pkg_id| pkg_id.is_sui_std() || store_has_package_bytecode(store, pkg_id));
        let before_tf = meta.target_functions.len();
        let mod_to_pkg = meta.base.module_address_to_package.clone();
        meta.target_functions.retain(|f| {
            let resolved = mod_to_pkg
                .get(&f.0.module_address)
                .copied()
                .unwrap_or(f.0.module_address);
            resolved.is_sui_std()
                || store_has_package_bytecode(store, &resolved)
                || store_has_package_bytecode(store, &f.0.module_address)
        });
        let removed_tf = before_tf.saturating_sub(meta.target_functions.len());
        meta.function_scores.retain(|f, _| {
            let resolved = mod_to_pkg
                .get(&f.0.module_address)
                .copied()
                .unwrap_or(f.0.module_address);
            resolved.is_sui_std()
                || store_has_package_bytecode(store, &resolved)
                || store_has_package_bytecode(store, &f.0.module_address)
        });
        meta.specific_function_scores.retain(|f, _| {
            let resolved = mod_to_pkg
                .get(&f.0.module_address)
                .copied()
                .unwrap_or(f.0.module_address);
            resolved.is_sui_std()
                || store_has_package_bytecode(store, &resolved)
                || store_has_package_bytecode(store, &f.0.module_address)
        });
        tracing::info!(
            "Pruned {} stale ABI packages and {} target functions missing bytecode in CachedStore (sample={:?})",
            missing_existing_pkgs.len(),
            removed_tf,
            missing_existing_pkgs
                .iter()
                .take(8)
                .map(|p| p.to_canonical_string(true))
                .collect::<Vec<_>>()
        );
    }

    let Some(overlay) = overlay else {
        return (0, pruned);
    };
    let mut added = 0usize;
    let mut skipped_missing: Vec<String> = Vec::new();
    for (pkg_id, pkg_abi) in overlay.testing_abis {
        if !pkg_id.is_sui_std() && !store_has_package_bytecode(store, &pkg_id) {
            skipped_missing.push(pkg_id.to_canonical_string(true));
            continue;
        }
        if !meta.base.testing_abis.contains_key(&pkg_id) {
            meta.base.testing_abis.insert(pkg_id, pkg_abi.clone());
            added += 1;
        }
        if !meta.base.abis.contains_key(&pkg_id) {
            meta.base.abis.insert(pkg_id, pkg_abi.clone());
        }
        meta.base.type_graph.add_package(&pkg_abi);
        for md in &pkg_abi.modules {
            meta.base
                .module_address_to_package
                .entry(md.module_id.module_address)
                .or_insert(pkg_id);
            for st in &md.structs {
                meta.base
                    .structs_mapping
                    .entry((md.module_id.clone(), st.struct_name.clone()))
                    .or_insert_with(|| st.clone());
            }
            for f in &md.functions {
                let ident = FunctionIdent::new(
                    &md.module_id.module_address,
                    &md.module_id.module_name,
                    &f.name,
                );
                let vec = meta
                    .base
                    .function_name_to_idents
                    .entry(f.name.clone())
                    .or_default();
                if !vec.contains(&ident) {
                    vec.push(ident);
                }
            }
        }
    }
    for (pkg_id, pkg_abi) in overlay.abis {
        if !pkg_id.is_sui_std() && !store_has_package_bytecode(store, &pkg_id) {
            continue;
        }
        meta.base.abis.entry(pkg_id).or_insert(pkg_abi);
    }
    for (mod_addr, pkg_id) in overlay.module_address_to_package {
        if !pkg_id.is_sui_std() && !store_has_package_bytecode(store, &pkg_id) {
            continue;
        }
        meta.base
            .module_address_to_package
            .entry(mod_addr)
            .or_insert(pkg_id);
    }
    if !skipped_missing.is_empty() {
        tracing::info!(
            "Skipped {} canonical overlay ABIs missing bytecode PackageObject in CachedStore (sample={:?})",
            skipped_missing.len(),
            skipped_missing.iter().take(8).collect::<Vec<_>>()
        );
    }
    (added, pruned)
}

use crate::sui::{
    env::{FuzzTargetArgs, PackageRef, SuiTargetArgs},
    prepare::{
        GrpcHydrationReceipt, hydrate_target_objects_from_grpc, prepare_fuzz_context,
        write_grpc_hydration_receipt_atomic,
    },
    utils::{MovyInitRoles, RngSeed, SuiOnchainArguments, read_bcs_value},
};

/// Re-applies CLI `FuzzTargetArgs` (`--include-packages`, `--exclude-packages`, `--include-modules`,
/// `--exclude-modules`, `--include-functions`, `--exclude-functions`) onto a fast-restored cached
/// `FuzzMetadata` so stale snapshots cannot resurrect `0x1`/`0x2`/`0x3` or excluded utility modules.
fn apply_cli_filters_to_cached_metadata(
    meta: &mut movy_fuzz::meta::FuzzMetadata,
    filters: &FuzzTargetArgs,
) -> usize {
    let include_pkgs: Option<BTreeSet<MoveAddress>> =
        filters.include_packages.as_ref().map(|list| {
            list.iter()
                .filter_map(|sel| match sel.0 {
                    PackageRef::Address(addr) => Some(addr),
                    PackageRef::Named(_) => None,
                })
                .collect()
        });
    let exclude_pkgs: Option<BTreeSet<MoveAddress>> =
        filters.exclude_packages.as_ref().map(|list| {
            list.iter()
                .filter_map(|sel| match sel.0 {
                    PackageRef::Address(addr) => Some(addr),
                    PackageRef::Named(_) => None,
                })
                .collect()
        });
    let include_mods: Option<BTreeSet<(MoveAddress, String)>> =
        filters.include_modules.as_ref().map(|list| {
            list.iter()
                .filter_map(|sel| match sel.package {
                    PackageRef::Address(addr) => Some((addr, sel.module.clone())),
                    PackageRef::Named(_) => None,
                })
                .collect()
        });
    let exclude_mods: Option<BTreeSet<(MoveAddress, String)>> =
        filters.exclude_modules.as_ref().map(|list| {
            list.iter()
                .filter_map(|sel| match sel.package {
                    PackageRef::Address(addr) => Some((addr, sel.module.clone())),
                    PackageRef::Named(_) => None,
                })
                .collect()
        });
    let include_funcs: Option<BTreeSet<(MoveAddress, String, String)>> =
        filters.include_functions.as_ref().map(|list| {
            list.iter()
                .filter_map(|sel| match sel.package {
                    PackageRef::Address(addr) => {
                        Some((addr, sel.module.clone(), sel.function.clone()))
                    }
                    PackageRef::Named(_) => None,
                })
                .collect()
        });
    let exclude_funcs: Option<BTreeSet<(MoveAddress, String, String)>> =
        filters.exclude_functions.as_ref().map(|list| {
            list.iter()
                .filter_map(|sel| match sel.package {
                    PackageRef::Address(addr) => {
                        Some((addr, sel.module.clone(), sel.function.clone()))
                    }
                    PackageRef::Named(_) => None,
                })
                .collect()
        });

    let has_any_filter = include_pkgs.as_ref().is_some_and(|s| !s.is_empty())
        || exclude_pkgs.as_ref().is_some_and(|s| !s.is_empty())
        || include_mods.as_ref().is_some_and(|s| !s.is_empty())
        || exclude_mods.as_ref().is_some_and(|s| !s.is_empty())
        || include_funcs.as_ref().is_some_and(|s| !s.is_empty())
        || exclude_funcs.as_ref().is_some_and(|s| !s.is_empty());
    if !has_any_filter {
        return 0;
    }

    let mod_to_pkg = meta.base.module_address_to_package.clone();
    let keep_fn = |f: &FunctionIdent| -> bool {
        let mod_addr = f.0.module_address;
        let resolved_pkg = mod_to_pkg.get(&mod_addr).copied().unwrap_or(mod_addr);
        if let Some(set) = &include_pkgs
            && !set.is_empty()
            && !set.contains(&mod_addr)
            && !set.contains(&resolved_pkg)
        {
            return false;
        }
        if let Some(set) = &exclude_pkgs
            && (set.contains(&mod_addr) || set.contains(&resolved_pkg))
        {
            return false;
        }
        if let Some(set) = &include_mods
            && !set.is_empty()
            && !set.contains(&(mod_addr, f.0.module_name.clone()))
            && !set.contains(&(resolved_pkg, f.0.module_name.clone()))
        {
            return false;
        }
        if let Some(set) = &exclude_mods
            && (set.contains(&(mod_addr, f.0.module_name.clone()))
                || set.contains(&(resolved_pkg, f.0.module_name.clone())))
        {
            return false;
        }
        if let Some(set) = &include_funcs
            && !set.is_empty()
            && !set.contains(&(mod_addr, f.0.module_name.clone(), f.1.clone()))
            && !set.contains(&(resolved_pkg, f.0.module_name.clone(), f.1.clone()))
        {
            return false;
        }
        if let Some(set) = &exclude_funcs
            && (set.contains(&(mod_addr, f.0.module_name.clone(), f.1.clone()))
                || set.contains(&(resolved_pkg, f.0.module_name.clone(), f.1.clone())))
        {
            return false;
        }
        true
    };

    let before_targets = meta.target_functions.len();
    meta.target_functions.retain(|f| keep_fn(f));
    meta.function_scores.retain(|f, _| keep_fn(f));
    meta.specific_function_scores.retain(|f, _| keep_fn(f));
    if let Some(set) = &include_pkgs
        && !set.is_empty()
    {
        meta.target_packages.retain(|p| set.contains(p));
    }
    if let Some(set) = &exclude_pkgs {
        meta.target_packages.retain(|p| !set.contains(p));
    }
    before_targets.saturating_sub(meta.target_functions.len())
}

#[derive(Args, Clone, Debug, Serialize, Deserialize)]
pub struct SuiFuzzArgs {
    #[clap(flatten)]
    pub roles: MovyInitRoles,
    #[arg(
        short,
        long,
        help = "rpc to use (priority: --rpc > MOVY_SUI_RPC_URL > public mainnet gRPC default). Local fork execution / replay / patched-control path.",
        env = "MOVY_SUI_RPC_URL",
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
        help = "Optional flash-loan venue wrapper (cetus, nemo, deepbook, scallop, suilend, navi)"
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
            if tokio::fs::try_exists(output).await.unwrap_or(false) {
                if self.force_removal {
                    tracing::info!("Force removal requested, removing {}", output.display());
                    tokio::fs::remove_dir_all(output).await?;
                } else {
                    tracing::info!(
                        "Zero-Belobog snapshot protection: Preserving existing directory {}",
                        output.display()
                    );
                }
            }
            tokio::fs::create_dir_all(output).await?;
        }
        may_save_json_value(&self.output, "args.json", &self)?;
        let cached_ready = if !self.force_removal {
            if let Some(p) = self.output.as_ref() {
                let env_p = p.join("env.bin");
                let meta_p = p.join("fuzz_meta.json");
                let env_ok = tokio::fs::metadata(&env_p)
                    .await
                    .map(|m| m.len() > 65_536)
                    .unwrap_or(false);
                let meta_ok = tokio::fs::metadata(&meta_p)
                    .await
                    .map(|m| m.len() > 65_536)
                    .unwrap_or(false);
                env_ok && meta_ok
            } else {
                false
            }
        } else {
            false
        };

        let cached_loaded = if cached_ready {
            let out_dir = self.output.as_ref().unwrap().clone();
            let requested_cp = self.onchain.checkpoint;
            let cached_filters = self.filters.clone();
            tokio::task::spawn_blocking(move || -> Result<_, MovyError> {
                let env_p = out_dir.join("env.bin");
                let meta_p = out_dir.join("fuzz_meta.json");
                let meta_reader = std::io::BufReader::with_capacity(
                    8 * 1024 * 1024,
                    std::fs::File::open(&meta_p)?,
                );
                let mut loaded_meta: movy_fuzz::meta::FuzzMetadata =
                    serde_json::from_reader(meta_reader)?;
                if cached_snapshot_matches_checkpoint(loaded_meta.checkpoint, requested_cp) {
                    let pruned_by_filters =
                        apply_cli_filters_to_cached_metadata(&mut loaded_meta, &cached_filters);
                    if pruned_by_filters > 0 {
                        tracing::info!(
                            "Re-applied CLI TargetFilters to cached fuzz_meta.json: pruned {} functions (remaining={})",
                            pruned_by_filters,
                            loaded_meta.target_functions.len()
                        );
                    }
                    tracing::info!(
                        "Fast-restoring cached snapshot from {} and {}",
                        env_p.display(),
                        meta_p.display()
                    );
                    let env_reader = std::io::BufReader::with_capacity(
                        8 * 1024 * 1024,
                        std::fs::File::open(&env_p)?,
                    );
                    let loaded_dump: movy_sui::database::cache::CachedSnapshot =
                        bcs::from_reader(env_reader)?;
                    Ok(Some((loaded_meta, loaded_dump, pruned_by_filters)))
                } else {
                    tracing::warn!(
                        "Cached snapshot checkpoint {} != requested {:?}; rebuilding FuzzMetadata/CachedSnapshot via prepare_fuzz_context (preserving corpus/crashes)",
                        loaded_meta.checkpoint,
                        requested_cp
                    );
                    Ok(None)
                }
            })
            .await
            .map_err(|e| MovyError::Other(eyre!("cached snapshot load join error: {e}")))??
        } else {
            None
        };

        let cached_used = cached_loaded.is_some();
        let (mut meta, dump, cached_filter_pruned) =
            if let Some((loaded_meta, loaded_dump, pruned_cnt)) = cached_loaded {
                (loaded_meta, loaded_dump, pruned_cnt)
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
                let hydration_receipt = prepared.hydration_receipt;
                require_grpc_hydration_or_explicit_graphql(self.graphql, &hydration_receipt)?;
                save_json_value_async(&self.output, "fuzz_meta.json", &meta).await?;
                save_bytes_async(&self.output, "env.bin", &testing_env.inner().dump().await?)
                    .await?;
                if let Some(out_dir) = &self.output {
                    let out_owned = out_dir.clone();
                    let receipt_owned = hydration_receipt.clone();
                    tokio::task::spawn_blocking(move || {
                        write_grpc_hydration_receipt_atomic(&out_owned, &receipt_owned)
                    })
                    .await
                    .map_err(|e| MovyError::Other(eyre!("receipt write join error: {e}")))??;
                }
                let inner = testing_env.into_inner();
                let inner = Arc::try_unwrap(inner).unwrap();
                let dump = inner.inner.take();
                (meta, dump, 0usize)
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
        let rocks_cache_dir = std::env::var("SHADOW_MOVY_ROCKS_CACHE_DIR")
            .ok()
            .map(|v| v.trim().to_string())
            .filter(|v| !v.is_empty());
        let rocks_store = if let Some(dir) = rocks_cache_dir.as_deref() {
            let path = PathBuf::from(dir).join(format!("fuzz_{}", meta.checkpoint));
            tokio::fs::create_dir_all(&path).await?;
            let path_str = path.to_string_lossy().into_owned();
            match RocksCachedStore::new(&path_str, inner.clone(), meta.checkpoint, false) {
                Ok(rdb) => {
                    tracing::info!(
                        "Initialized optional RocksCachedStore at {}",
                        path.display()
                    );
                    Some(rdb)
                }
                Err(e) => {
                    tracing::warn!(
                        "RocksCachedStore init failed at {}: {}; continuing with CachedStore",
                        path.display(),
                        e
                    );
                    None
                }
            }
        } else {
            None
        };
        let store = CachedStore::new(inner);
        let initial_env_len = if let Some(p) = self.output.as_ref() {
            tokio::fs::metadata(p.join("env.bin"))
                .await
                .map(|m| m.len())
                .unwrap_or(0)
        } else {
            0
        };
        let has_shm_master = tokio::fs::try_exists("/dev/shm/shadow/master_env.bin")
            .await
            .unwrap_or(false)
            || tokio::fs::try_exists("/dev/shm/shadow/hydrated_master_snapshot/env.bin")
                .await
                .unwrap_or(false);
        let should_merge_master = initial_env_len < 100_000_000
            && (has_shm_master
                || initial_env_len > 1_048_576
                || self.time_limit.map(|t| t > 120).unwrap_or(true));
        let mut merged_snapshots_count = 0usize;
        if should_merge_master {
            let self_env_canon = if let Some(p) = self.output.as_ref() {
                tokio::fs::canonicalize(p.join("env.bin")).await.ok()
            } else {
                None
            };
            let mut seen_snaps: Vec<(std::path::PathBuf, u64)> = Vec::new();
            for snap in [
                "/dev/shm/shadow/hydrated_master_snapshot/env.bin",
                "/dev/shm/shadow/master_env.bin",
                "/srv/shadow/prod/shadow_cache/master_env.bin",
                "/srv/shadow/prod/movy_runs/cetus_clmm/output_latest/env.bin",
                "/srv/shadow/prod/movy_runs/sui_x_oracle_rules/output_latest/env.bin",
                "/srv/shadow/prod/movy_runs/turbos_bucket_aftermath/output_latest/env.bin",
                "/srv/shadow/prod/movy_runs/deepbook/output_latest/env.bin",
                "/srv/shadow/prod/movy_runs/navi_prime/output_latest/env.bin",
                "/srv/shadow/prod/movy_runs/scallop_protocol/output_latest/env.bin",
                "/srv/shadow/prod/movy_runs/suilend/output_latest/env.bin",
                "/srv/shadow/ref/shadow_cache/master_env.bin",
                "/srv/shadow/ref/movy_runs/cetus_clmm/output_latest/env.bin",
                "/mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest/env.bin",
                "/mnt/disks/shadow-data/movy_runs/sui_x_oracle_rules/output_latest/env.bin",
                "/mnt/disks/shadow-data/movy_runs/turbos_bucket_aftermath/output_latest/env.bin",
                "/mnt/disks/shadow-data/movy_runs/deepbook/output_latest/env.bin",
            ] {
                let p = std::path::Path::new(snap);
                if !tokio::fs::try_exists(p).await.unwrap_or(false) {
                    continue;
                }
                let Ok(meta_fs) = tokio::fs::metadata(p).await else {
                    continue;
                };
                let len = meta_fs.len();
                if len <= 1_048_576 {
                    continue;
                }
                let canon = tokio::fs::canonicalize(p)
                    .await
                    .unwrap_or_else(|_| p.to_path_buf());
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
                let p_owned = p.to_path_buf();
                if let Ok(Ok(base_snap)) = tokio::task::spawn_blocking(move || {
                    read_bcs_value::<movy_sui::database::cache::CachedSnapshot>(&p_owned)
                })
                .await
                {
                    tracing::info!(
                        "Pre-seeding CachedStore from hydrated snapshot {} ({} bytes)",
                        p.display(),
                        len
                    );
                    store.restore_snapshot(base_snap);
                    merged_snapshots_count += 1;
                    seen_snaps.push((canon, len));
                }
            }
        } else {
            tracing::info!(
                "Skipping extra master snapshot merges (initial_env_len={}, time_limit={:?})",
                initial_env_len,
                self.time_limit
            );
        }
        store.restore_snapshot(dump);
        if let Some(rdb) = rocks_store.as_ref() {
            let snap = store.dump_snapshot();
            if let Err(e) = rdb.restore_snapshot(snap) {
                tracing::warn!("RocksCachedStore seed failed: {}", e);
            } else {
                tracing::info!("Seeded RocksCachedStore with CachedSnapshot");
            }
        }
        if cached_used {
            let receipt =
                hydrate_target_objects_from_grpc(&self.rpc, &self.target, &store, meta.checkpoint)
                    .await;
            require_grpc_hydration_or_explicit_graphql(self.graphql, &receipt)?;
            if let Some(out_dir) = &self.output {
                let out_owned = out_dir.clone();
                let receipt_owned = receipt.clone();
                tokio::task::spawn_blocking(move || {
                    write_grpc_hydration_receipt_atomic(&out_owned, &receipt_owned)
                })
                .await
                .map_err(|e| MovyError::Other(eyre!("receipt write join error: {e}")))??;
            }
        }
        let canonical_overlay = load_canonical_abi_overlay_async().await;
        let (abis_added, abis_pruned) =
            hydrate_canonical_abis(&mut meta, &store, canonical_overlay);
        // Publish the actual Movy type graph, not FuzzMetadata under a graph
        // filename. This runs for both fresh hydration and cached snapshots;
        // an atomic write protects readers from a 0-byte/partial artifact.
        save_json_value_async(&self.output, "movy_internal_graph.json", &meta.base.type_graph)
            .await?;
        let is_test_only_helper =
            |name: &str| name.ends_with("_for_testing") || name.contains("_for_testing_");
        let before_targets = meta.target_functions.len();
        meta.target_functions.retain(|f| !is_test_only_helper(&f.1));
        meta.function_scores
            .retain(|f, _| !is_test_only_helper(&f.1));
        meta.specific_function_scores
            .retain(|f, _| !is_test_only_helper(&f.1));
        let scrubbed_test_helpers = before_targets.saturating_sub(meta.target_functions.len());
        if scrubbed_test_helpers > 0 {
            tracing::info!(
                "Scrubbed {} test-only (*_for_testing) functions from FuzzMetadata target list (remaining={})",
                scrubbed_test_helpers,
                meta.target_functions.len()
            );
        }
        if abis_added > 0
            || abis_pruned > 0
            || scrubbed_test_helpers > 0
            || cached_filter_pruned > 0
        {
            tracing::info!(
                "Canonical ABI sync complete: hydrated={}, pruned_missing_bytecode={}, testing_abis={}, abis={}",
                abis_added,
                abis_pruned,
                meta.base.testing_abis.len(),
                meta.base.abis.len()
            );
            if let Some(out_dir) = &self.output
                && let Ok(meta_bytes) = serde_json::to_vec(&meta)
            {
                let tmp_p = out_dir.join("fuzz_meta.json.tmp");
                let dst_p = out_dir.join("fuzz_meta.json");
                if tokio::fs::write(&tmp_p, &meta_bytes).await.is_ok() {
                    let _ = tokio::fs::rename(&tmp_p, &dst_p).await;
                }
            }
        }
        if should_persist_merged_snapshot(
            self.output.is_some(),
            merged_snapshots_count,
            initial_env_len,
        ) {
            if let Some(out_dir) = &self.output {
                if let Ok(merged_bytes) = bcs::to_bytes(&store.dump_snapshot()) {
                    let tmp_p = out_dir.join("env.bin.tmp");
                    let dst_p = out_dir.join("env.bin");
                    if tokio::fs::write(&tmp_p, &merged_bytes).await.is_ok() {
                        let _ = tokio::fs::rename(&tmp_p, &dst_p).await;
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

/// Ensures a cached `output_latest/fuzz_meta.json` + `env.bin` snapshot is only fast-restored
/// when its checkpoint matches the explicitly requested `--checkpoint` (preventing stale `342286025`
/// snapshots from being silently reused when `--checkpoint 341905794` is requested).
fn cached_snapshot_matches_checkpoint(
    loaded_checkpoint: u64,
    requested_checkpoint: Option<u64>,
) -> bool {
    match requested_checkpoint {
        Some(req_cp) if req_cp > 0 => loaded_checkpoint == req_cp,
        _ => true,
    }
}

/// Persists merged hydrated snapshots whenever at least one extra snapshot was merged into `store`
/// and the initial `env.bin` was below the 100 MB merge ceiling (removing the old 10 MB write deadzone).
fn should_persist_merged_snapshot(
    output_present: bool,
    merged_snapshots_count: usize,
    initial_env_len: u64,
) -> bool {
    output_present && merged_snapshots_count > 0 && initial_env_len < 100_000_000
}

/// The CLI's --graphql flag is the explicit opt-in to continue with GraphQL
/// when gRPC supplied none of the requested target objects.
fn require_grpc_hydration_or_explicit_graphql(
    graphql: bool,
    receipt: &GrpcHydrationReceipt,
) -> Result<(), MovyError> {
    if !graphql && receipt.requested_count > 0 && receipt.hydrated_count == 0 {
        return Err(color_eyre::eyre::eyre!(
            "gRPC hydrated 0/{} requested target objects from {}; retry with a working RPC or explicitly enable --graphql fallback",
            receipt.requested_count,
            receipt.rpc_url
        )
        .into());
    }
    Ok(())
}

#[cfg(test)]
mod fuzz_checkpoint_and_persist_tests {
    use super::*;

    #[tokio::test]
    async fn graph_json_writer_preserves_existing_file_on_invalid_output() {
        let dir = std::env::temp_dir().join(format!(
            "movy-graph-atomic-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        tokio::fs::create_dir(&dir).await.unwrap();
        let name = "movy_internal_graph.json";
        let target = dir.join(name);
        tokio::fs::write(&target, b"{\"previous\":true}")
            .await
            .unwrap();
        assert!(
            save_json_value_async(&Some(dir.clone()), name, &serde_json::Value::Null)
                .await
                .is_err()
        );
        assert_eq!(
            tokio::fs::read(&target).await.unwrap(),
            b"{\"previous\":true}"
        );
        // Unix rename replaces the prior file atomically; Windows rename fails
        // closed when the destination exists, so test initial publication there.
        #[cfg(windows)]
        tokio::fs::remove_file(&target).await.unwrap();
        save_json_value_async(&Some(dir.clone()), name, &serde_json::json!({"nodes": [1]}))
            .await
            .unwrap();
        let current = tokio::fs::read(&target).await.unwrap();
        assert!(current.len() > 2);
        assert_eq!(
            serde_json::from_slice::<serde_json::Value>(&current).unwrap()["nodes"],
            serde_json::json!([1])
        );
        tokio::fs::remove_dir_all(&dir).await.unwrap();
    }

    #[test]
    fn grpc_hydration_failure_requires_explicit_graphql_fallback() {
        use crate::sui::prepare::build_grpc_hydration_receipt;

        let empty = build_grpc_hydration_receipt(341_905_794, "http://127.0.0.1:9005", 2, 0, &[]);
        assert!(require_grpc_hydration_or_explicit_graphql(false, &empty).is_err());
        assert!(require_grpc_hydration_or_explicit_graphql(true, &empty).is_ok());

        let no_targets =
            build_grpc_hydration_receipt(341_905_794, "http://127.0.0.1:9005", 0, 0, &[]);
        assert!(require_grpc_hydration_or_explicit_graphql(false, &no_targets).is_ok());

        let partially_hydrated =
            build_grpc_hydration_receipt(341_905_794, "http://127.0.0.1:9005", 2, 1, &[]);
        assert!(require_grpc_hydration_or_explicit_graphql(false, &partially_hydrated).is_ok());
    }

    #[test]
    fn cached_snapshot_rejects_mismatched_checkpoint() {
        assert!(!cached_snapshot_matches_checkpoint(
            342_286_025,
            Some(341_905_794)
        ));
        assert!(cached_snapshot_matches_checkpoint(
            341_905_794,
            Some(341_905_794)
        ));
        assert!(cached_snapshot_matches_checkpoint(342_286_025, None));
        assert!(cached_snapshot_matches_checkpoint(342_286_025, Some(0)));
    }

    #[test]
    fn merged_snapshot_persists_without_10mb_deadzone() {
        assert!(should_persist_merged_snapshot(true, 1, 25_000_000));
        assert!(should_persist_merged_snapshot(true, 1, 0));
        assert!(!should_persist_merged_snapshot(true, 0, 25_000_000));
        assert!(!should_persist_merged_snapshot(true, 1, 120_000_000));
        assert!(!should_persist_merged_snapshot(false, 1, 25_000_000));
    }

    #[test]
    fn fuzz_output_hydration_receipt_preserves_hydrated_objects_and_detects_relabel() {
        use crate::sui::prepare::{
            GrpcHydrationReceipt, HydratedObjectDigestEntry, build_grpc_hydration_receipt,
            compute_hydration_digest_sha256,
        };

        let entries = vec![
            HydratedObjectDigestEntry {
                object_id: "0x0000000000000000000000000000000000000000000000000000000000000006"
                    .to_string(),
                version: 71_231,
                digest: "DigestSix".to_string(),
            },
            HydratedObjectDigestEntry {
                object_id: "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809"
                    .to_string(),
                version: 1,
                digest: "DigestDeepbook".to_string(),
            },
        ];
        let receipt = build_grpc_hydration_receipt(71_231, "http://127.0.0.1:9005", 2, 2, &entries);
        let dir = std::env::temp_dir().join(format!(
            "movy_fuzz_receipt_roundtrip_{}",
            std::process::id()
        ));
        write_grpc_hydration_receipt_atomic(&dir, &receipt).expect("write fuzz receipt");

        let raw = std::fs::read_to_string(dir.join("grpc_hydration_receipt.json"))
            .expect("read fuzz receipt");
        let loaded: GrpcHydrationReceipt = serde_json::from_str(&raw).expect("parse fuzz receipt");
        assert_eq!(loaded.hydrated_objects.len(), 2);
        let recomputed_ok = compute_hydration_digest_sha256(
            loaded.checkpoint,
            &loaded.rpc_url,
            &loaded.hydrated_objects,
        );
        assert_eq!(recomputed_ok, loaded.hydration_digest_sha256);

        let recomputed_relabeled =
            compute_hydration_digest_sha256(71_232, &loaded.rpc_url, &loaded.hydrated_objects);
        assert_ne!(recomputed_relabeled, loaded.hydration_digest_sha256);

        let _ = std::fs::remove_dir_all(&dir);
    }
}
