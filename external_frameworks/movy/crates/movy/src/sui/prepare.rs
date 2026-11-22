use std::{
    collections::{BTreeMap, BTreeSet},
    str::FromStr,
    sync::Arc,
};

use movy_fuzz::meta::{FuzzFunctionScore, FuzzMetadata, TargetFilters};
use movy_replay::{
    db::{ObjectStoreInfo, ObjectStoreMintObject},
    env::SuiTestingEnv,
    exec::very_big_gas,
};
use movy_sui::{
    database::{
        cache::{CachedStore, ObjectSuiStoreCommit},
        empty::EmptyStore,
        graphql::GraphQlDatabase,
    },
    rpc::{
        graphql::GraphQlClient,
        grpc::{SuiGrpcArg, SuiGrpcClient},
    },
    utils::TrivialBackStore,
};
use movy_types::{
    abi::MoveModuleId,
    error::MovyError,
    input::{MoveAddress, MoveTypeTag},
    object::MoveOwner,
};
use sui_types::base_types::ObjectID;

use crate::sui::{
    env::{
        DeployResult, FunctionSelector, FuzzTargetArgs, ModuleSelector, PackageSelector,
        PrivilegeFunctionScoreSelector, SuiTargetArgs,
    },
    utils::{MovyInitRoles, RngSeed, SuiOnchainArguments},
};

pub(crate) type PreparedStore = Arc<CachedStore<TrivialBackStore<GraphQlDatabase, EmptyStore>>>;

pub(crate) struct PreparedFuzzContext {
    pub env: SuiTestingEnv<PreparedStore>,
    pub meta: FuzzMetadata,
    /// Local package name -> deployed address, for resolving name-qualified CLI arguments.
    pub name_mapping: BTreeMap<String, MoveAddress>,
}

fn resolve_modules(
    mods: &Option<Vec<ModuleSelector>>,
    local_name_map: &BTreeMap<String, MoveAddress>,
) -> Result<Option<Vec<MoveModuleId>>, MovyError> {
    mods.as_ref()
        .map(|list| {
            list.iter()
                .map(|m| m.to_module_id(local_name_map))
                .collect::<Result<Vec<_>, _>>()
        })
        .transpose()
}

fn resolve_packages(
    pkgs: &Option<Vec<PackageSelector>>,
    local_name_map: &BTreeMap<String, MoveAddress>,
) -> Result<Option<Vec<MoveAddress>>, MovyError> {
    pkgs.as_ref()
        .map(|list| {
            list.iter()
                .map(|p| p.resolve_address(local_name_map))
                .collect::<Result<Vec<_>, _>>()
        })
        .transpose()
}

fn resolve_functions(
    funcs: &Option<Vec<FunctionSelector>>,
    local_name_map: &BTreeMap<String, MoveAddress>,
) -> Result<Option<Vec<movy_types::input::FunctionIdent>>, MovyError> {
    funcs
        .as_ref()
        .map(|list| {
            list.iter()
                .map(|f| f.to_ident(local_name_map))
                .collect::<Result<Vec<_>, MovyError>>()
        })
        .transpose()
}

fn resolve_function_scores(
    funcs: &Option<Vec<PrivilegeFunctionScoreSelector>>,
    local_name_map: &BTreeMap<String, MoveAddress>,
) -> Result<Vec<FuzzFunctionScore>, MovyError> {
    funcs
        .as_ref()
        .map(|list| {
            list.iter()
                .map(|f| f.resolve(local_name_map))
                .collect::<Result<Vec<_>, _>>()
        })
        .transpose()
        .map(|scores| scores.unwrap_or_default())
}

/// Rewrite local package names that appear in an *address position* of a Move type string
/// into their resolved addresses. An address position is the start of the string or right
/// after `<`, `,`, `(`, or whitespace. Unlike a naive global replace, this never clobbers a
/// module segment that happens to share the package name (e.g. `counter::counter::Counter`).
fn rewrite_named_type_addresses(
    raw: &str,
    local_name_map: &BTreeMap<String, MoveAddress>,
) -> String {
    let chars: Vec<char> = raw.chars().collect();
    let mut out = String::with_capacity(raw.len());
    let mut i = 0;
    while i < chars.len() {
        let at_head = out
            .chars()
            .last()
            .map(|c| matches!(c, '<' | ',' | '(' | ' '))
            .unwrap_or(true);
        if at_head && (chars[i].is_ascii_alphabetic() || chars[i] == '_') {
            let mut j = i + 1;
            while j < chars.len() && (chars[j].is_ascii_alphanumeric() || chars[j] == '_') {
                j += 1;
            }
            // The identifier must be in an address position, i.e. followed by `::`.
            if j + 1 < chars.len() && chars[j] == ':' && chars[j + 1] == ':' {
                let ident: String = chars[i..j].iter().collect();
                if let Some(addr) = local_name_map.get(&ident) {
                    out.push_str(&addr.to_canonical_string(true));
                    i = j; // leave the `::` to be copied on the next iteration
                    continue;
                }
            }
        }
        out.push(chars[i]);
        i += 1;
    }
    out
}

pub(crate) fn resolve_type_tag(
    raw: &str,
    local_name_map: &BTreeMap<String, MoveAddress>,
) -> Result<MoveTypeTag, MovyError> {
    if let Ok(resolved) = MoveTypeTag::from_str(raw) {
        return Ok(resolved);
    }
    let rewritten = rewrite_named_type_addresses(raw, local_name_map);
    MoveTypeTag::from_str(&rewritten)
}

fn resolve_type_tags(
    tags: &Option<Vec<String>>,
    local_name_map: &BTreeMap<String, MoveAddress>,
) -> Result<Option<Vec<MoveTypeTag>>, MovyError> {
    tags.as_ref()
        .map(|list| {
            list.iter()
                .map(|t| resolve_type_tag(t, local_name_map))
                .collect::<Result<Vec<_>, _>>()
        })
        .transpose()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn name_map() -> BTreeMap<String, MoveAddress> {
        let mut m = BTreeMap::new();
        m.insert(
            "counter".to_string(),
            MoveAddress::from_str("0xcafe").unwrap(),
        );
        m
    }

    #[test]
    fn name_position_does_not_clobber_matching_module() {
        // Package name == module name: only the leading (address) segment must be rewritten.
        let out = rewrite_named_type_addresses("counter::counter::Counter", &name_map());
        assert!(out.ends_with("::counter::Counter"), "got {out}");
        assert!(
            !out.contains("::counter::counter::"),
            "module segment was clobbered: {out}"
        );
        assert!(resolve_type_tag("counter::counter::Counter", &name_map()).is_ok());
    }

    #[test]
    fn resolves_names_inside_generics_and_leaves_addresses() {
        let out =
            rewrite_named_type_addresses("0x2::coin::Coin<counter::counter::Counter>", &name_map());
        assert!(out.starts_with("0x2::coin::Coin<"), "got {out}");
        assert!(out.ends_with("::counter::Counter>"), "got {out}");
    }

    #[test]
    fn plain_addresses_pass_through_unchanged() {
        assert_eq!(
            resolve_type_tag("0x2::sui::SUI", &name_map()).unwrap(),
            MoveTypeTag::from_str("0x2::sui::SUI").unwrap()
        );
    }
}

fn grpc_endpoint_label(rpc: &SuiGrpcArg) -> &str {
    match rpc {
        SuiGrpcArg::Plain(u) | SuiGrpcArg::QuickNode(u, _, _) => u.as_str(),
    }
}

pub(crate) fn collect_target_grpc_object_ids(target: &SuiTargetArgs) -> Vec<ObjectID> {
    let mut ids = BTreeSet::new();
    for addr in target.onchains.iter().flatten() {
        ids.insert(ObjectID::from(*addr));
    }
    for addr in target.objects.iter().flatten() {
        ids.insert(ObjectID::from(*addr));
    }
    if let Ok(clock_addr) = MoveAddress::from_str("0x6") {
        ids.insert(ObjectID::from(clock_addr));
    }
    ids.into_iter().collect()
}

pub(crate) async fn hydrate_target_objects_from_grpc_client<T>(
    rpc_client: &SuiGrpcClient,
    rpc_label: &str,
    target: &SuiTargetArgs,
    store: &CachedStore<T>,
) -> usize {
    let primary_ids = collect_target_grpc_object_ids(target);
    let total = primary_ids.len();
    if total == 0 {
        return 0;
    }

    let fetched = match rpc_client.get_objects_parallel(primary_ids.clone(), 16).await {
        Ok(objs) => objs,
        Err(batch_err) => {
            tracing::warn!(
                "gRPC parallel batch hydration from {} hit error ({}); falling back to per-object gRPC reads",
                rpc_label,
                batch_err
            );
            let mut single_out = Vec::with_capacity(primary_ids.len());
            for oid in &primary_ids {
                match rpc_client.get_object_may_empty(*oid).await {
                    Ok(opt) => single_out.push(opt),
                    Err(err) => {
                        tracing::debug!("gRPC GetObject skipped for {}: {}", oid, err);
                        single_out.push(None);
                    }
                }
            }
            single_out
        }
    };

    let mut hydrated = 0usize;
    let mut missing_linkage = BTreeSet::new();
    for obj in fetched.into_iter().flatten() {
        if let Some(pkg) = obj.data.try_as_package() {
            for (orig_id, upgrade_info) in pkg.linkage_table() {
                for dep_id in [*orig_id, upgrade_info.upgraded_id] {
                    if !primary_ids.contains(&dep_id)
                        && store.inner.borrow().object_id_cached(&dep_id).is_none()
                    {
                        missing_linkage.insert(dep_id);
                    }
                }
            }
        }
        if store.commit_single_object(obj).is_ok() {
            hydrated += 1;
        }
    }

    if !missing_linkage.is_empty() {
        let dep_ids: Vec<ObjectID> = missing_linkage.into_iter().collect();
        let dep_fetched = match rpc_client.get_objects_parallel(dep_ids.clone(), 16).await {
            Ok(objs) => objs,
            Err(_) => {
                let mut out = Vec::new();
                for oid in &dep_ids {
                    if let Ok(opt) = rpc_client.get_object_may_empty(*oid).await {
                        out.push(opt);
                    }
                }
                out
            }
        };
        for obj in dep_fetched.into_iter().flatten() {
            let _ = store.commit_single_object(obj);
        }
    }

    tracing::info!(
        "Hydrated {}/{} live objects from gRPC {} into Movy CachedStore",
        hydrated,
        total,
        rpc_label
    );
    hydrated
}

pub(crate) async fn hydrate_target_objects_from_grpc<T>(
    rpc: &SuiGrpcArg,
    target: &SuiTargetArgs,
    store: &CachedStore<T>,
) -> usize {
    let label = grpc_endpoint_label(rpc);
    match rpc.grpc().await {
        Ok(client) => hydrate_target_objects_from_grpc_client(&client, label, target, store).await,
        Err(err) => {
            tracing::warn!("Skipping gRPC hydration from {}: {}", label, err);
            0
        }
    }
}

pub(crate) async fn prepare_fuzz_context(
    roles: &MovyInitRoles,
    rpc: &SuiGrpcArg,
    seed: &RngSeed,
    graphql_deployment: bool,
    onchain: &SuiOnchainArguments,
    target: &SuiTargetArgs,
    filter_args: &FuzzTargetArgs,
) -> Result<PreparedFuzzContext, MovyError> {
    let mut rand = seed.rng();
    let graphql = GraphQlClient::new_mystens();

    let rpc_client = rpc.grpc().await?;
    let rpc_label = grpc_endpoint_label(rpc);
    let primitives = onchain.resolve_onchain_primitives(Some(&graphql)).await?;
    let graphql_db = GraphQlDatabase::new_client(graphql.clone(), primitives.checkpoint);
    let inner = if graphql_deployment {
        TrivialBackStore::T1(graphql_db.clone())
    } else {
        TrivialBackStore::T2(EmptyStore)
    };
    let env = CachedStore::new(inner);
    let master_env_path = std::path::Path::new("/dev/shm/shadow/master_env.bin");
    let fallback_master = std::path::Path::new("/mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest/env.bin");
    let chosen_master = if master_env_path.exists() {
        Some(master_env_path)
    } else if fallback_master.exists() {
        Some(fallback_master)
    } else {
        None
    };
    if let Some(mp) = chosen_master {
        tracing::info!("Pre-seeding base environment from master snapshot {}", mp.display());
        if let Ok(base_snap) = crate::sui::utils::read_bcs_value::<movy_sui::database::cache::CachedSnapshot>(mp) {
            env.restore_snapshot(base_snap);
            tracing::info!("Successfully restored master snapshot into base CachedStore");
        }
    }
    for extra_snap_str in [
        "/dev/shm/shadow/hydrated_master_snapshot/env.bin",
        "/mnt/disks/shadow-data/movy_runs/sui_x_oracle_rules/output_latest/env.bin",
        "/mnt/disks/shadow-data/movy_runs/turbos_bucket_aftermath/output_latest/env.bin",
        "/mnt/disks/shadow-data/movy_runs/deepbook/output_latest/env.bin",
        "/dev/shm/shadow/checkpoint_full/env_snapshots/movy_scallop_protocol_live/env.bin",
        "/dev/shm/shadow/checkpoint_full/env_snapshots/movy_suilend_live/env.bin",
        "/dev/shm/shadow/checkpoint_full/env_snapshots/movy_navi_prime_live/env.bin",
        "/dev/shm/shadow/checkpoint_full/env_snapshots/movy_x_oracle_live/env.bin",
        "/dev/shm/shadow/checkpoint_full/env_snapshots/movy_triplet1_cetus_navi_deepbook_live/env.bin",
        "/dev/shm/shadow/checkpoint_full/env_snapshots/movy_triplet2_scallop_suilend_xoracle_live/env.bin",
    ] {
        let ep = std::path::Path::new(extra_snap_str);
        if ep.exists() && chosen_master.is_none_or(|mp| std::fs::canonicalize(mp).ok() != std::fs::canonicalize(ep).ok()) {
            if let Ok(extra_snap) = crate::sui::utils::read_bcs_value::<movy_sui::database::cache::CachedSnapshot>(ep) {
                env.restore_snapshot(extra_snap);
                tracing::info!("Merged additional protocol snapshot {} into base CachedStore", ep.display());
            }
        }
    }
    let _ = hydrate_target_objects_from_grpc_client(&rpc_client, rpc_label, target, &env).await;
    let gas_id = ObjectID::random_from_rng(&mut rand);
    env.mint_coin_id(
        MoveTypeTag::from_str("0x2::sui::SUI").unwrap(),
        MoveOwner::AddressOwner(roles.deployer),
        gas_id.into(),
        very_big_gas(),
    )?;
    env.mint_coin_id(
        MoveTypeTag::from_str("0x2::sui::SUI").unwrap(),
        MoveOwner::AddressOwner(roles.attacker),
        gas_id.into(),
        very_big_gas(),
    )?;
    let testing_env = SuiTestingEnv::new(env.wrapped());
    testing_env.mock_testing_std()?;
    testing_env.install_movy()?;

    let DeployResult {
        target_packages_deployed: target_packages,
        abis: local_abis,
        name_mapping: mut local_name_map,
    } = target
        .build_env(
            &testing_env,
            primitives.checkpoint,
            primitives.epoch,
            primitives.epoch_ms,
            roles.deployer,
            roles.attacker,
            gas_id.into(),
            &graphql_db,
            None,
        )
        .await?;

    let mut abis = movy_sui_stds::std_abi(true);
    let mut testing_abis = movy_sui_stds::std_abi(false);

    for (testing_abi, abi, names) in local_abis {
        let testing_pkg = testing_abi.package_id;
        abis.insert(abi.package_id, abi);
        testing_abis.insert(testing_pkg, testing_abi);
        for name in names {
            local_name_map.entry(name).or_insert(testing_pkg);
        }
    }

    for target in target_packages.iter() {
        if !abis.contains_key(target) {
            let abi = testing_env.inner().get_package_info(*target)?.unwrap();
            abis.insert(*target, abi);
        }
    }

    let mut exclude_modules = filter_args.exclude_modules.clone().unwrap_or_default();
    if local_name_map.contains_key("movy") {
        exclude_modules.extend(
            ["movy::context", "movy::oracle", "movy::log"]
                .into_iter()
                .filter_map(|m| ModuleSelector::from_str(m).ok()),
        );
        exclude_modules.sort();
        exclude_modules.dedup();
    }

    let filters = TargetFilters {
        include_packages: resolve_packages(&filter_args.include_packages, &local_name_map)?,
        exclude_packages: resolve_packages(&filter_args.exclude_packages, &local_name_map)?,
        include_modules: resolve_modules(&filter_args.include_modules, &local_name_map)?,
        exclude_modules: resolve_modules(&Some(exclude_modules), &local_name_map)?,
        include_functions: resolve_functions(&filter_args.include_functions, &local_name_map)?,
        exclude_functions: resolve_functions(&filter_args.exclude_functions, &local_name_map)?,
        include_types: resolve_type_tags(&filter_args.include_types, &local_name_map)?,
        exclude_types: resolve_type_tags(&filter_args.exclude_types, &local_name_map)?,
    };

    let meta = FuzzMetadata::from_env(
        &testing_env,
        rand,
        resolve_function_scores(&filter_args.privilege_functions, &local_name_map)?,
        target_packages,
        roles.attacker,
        roles.deployer,
        gas_id.into(),
        abis,
        testing_abis,
        primitives.checkpoint,
        primitives.epoch,
        primitives.epoch_ms,
        filters,
    )
    .await?;

    Ok(PreparedFuzzContext {
        env: testing_env,
        meta,
        name_mapping: local_name_map,
    })
}

#[cfg(test)]
mod grpc_hydration_tests {
    use super::*;

    #[test]
    fn collect_target_grpc_object_ids_dedups_and_includes_clock() {
        let target = SuiTargetArgs {
            onchains: Some(vec![
                MoveAddress::from_str("0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb").unwrap(),
                MoveAddress::from_str("0x2").unwrap(),
            ]),
            histories: None,
            objects: Some(vec![
                MoveAddress::from_str("0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab").unwrap(),
                MoveAddress::from_str("0x6").unwrap(),
            ]),
            locals: None,
            onchain_fallback: false,
            trace_movy_init: false,
            deploy_at: None,
            unpublished_dependencies: false,
            disable_dependency_checks: false,
            isolation: Default::default(),
        };
        let ids = collect_target_grpc_object_ids(&target);
        let clock = ObjectID::from(MoveAddress::from_str("0x6").unwrap());
        let pyth_usdc = ObjectID::from(
            MoveAddress::from_str("0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab").unwrap(),
        );
        let cetus_pkg = ObjectID::from(
            MoveAddress::from_str("0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb").unwrap(),
        );
        assert!(ids.contains(&clock));
        assert!(ids.contains(&pyth_usdc));
        assert!(ids.contains(&cetus_pkg));
        assert_eq!(ids.len(), 4);
    }
}
