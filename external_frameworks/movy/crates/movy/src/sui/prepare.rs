use std::{
    collections::{BTreeMap, BTreeSet},
    fmt::Write as _,
    fs,
    io::Write as _,
    path::Path,
    str::FromStr,
    sync::Arc,
    time::{SystemTime, UNIX_EPOCH},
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
use openssl::sha::Sha256;
use serde::{Deserialize, Serialize};
use sui_types::base_types::ObjectID;

use crate::sui::{
    env::{
        DeployResult, FunctionSelector, FuzzTargetArgs, ModuleSelector, PackageSelector,
        PrivilegeFunctionScoreSelector, SuiTargetArgs,
    },
    utils::{MovyInitRoles, RngSeed, SuiOnchainArguments},
};

pub(crate) type PreparedStore = Arc<CachedStore<TrivialBackStore<GraphQlDatabase, EmptyStore>>>;

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub(crate) struct HydratedObjectDigestEntry {
    pub object_id: String,
    pub version: u64,
    pub digest: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub(crate) struct GrpcHydrationReceipt {
    pub checkpoint: u64,
    pub rpc_url: String,
    pub source_mode: String,
    pub hydrated_count: usize,
    pub requested_count: usize,
    #[serde(default)]
    pub hydrated_objects: Vec<HydratedObjectDigestEntry>,
    pub hydration_digest_sha256: String,
    pub timestamp_utc: String,
}

pub(crate) struct PreparedFuzzContext {
    pub env: SuiTestingEnv<PreparedStore>,
    pub meta: FuzzMetadata,
    /// Local package name -> deployed address, for resolving name-qualified CLI arguments.
    pub name_mapping: BTreeMap<String, MoveAddress>,
    pub hydration_receipt: GrpcHydrationReceipt,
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

pub(crate) fn compute_hydration_digest_sha256(
    checkpoint: u64,
    rpc_url: &str,
    entries: &[HydratedObjectDigestEntry],
) -> String {
    let mut sorted = entries.to_vec();
    sorted.sort();

    let mut hasher = Sha256::new();
    let header = format!("checkpoint={checkpoint}\nrpc_url={rpc_url}\n");
    hasher.update(header.as_bytes());
    for entry in &sorted {
        let line = format!("{}|{}|{}\n", entry.object_id, entry.version, entry.digest);
        hasher.update(line.as_bytes());
    }
    let digest = hasher.finish();
    let mut hex = String::with_capacity(digest.len() * 2);
    for byte in digest {
        let _ = write!(&mut hex, "{byte:02x}");
    }
    hex
}

fn format_unix_secs_utc_iso8601(unix_secs: u64) -> String {
    let secs_of_day = (unix_secs % 86_400) as i64;
    let days = (unix_secs / 86_400) as i64;
    // Howard Hinnant civil-from-days algorithm (UTC proleptic Gregorian calendar).
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = mp + if mp < 10 { 3 } else { -9 };
    let year = y + if month <= 2 { 1 } else { 0 };
    let hour = secs_of_day / 3600;
    let minute = (secs_of_day % 3600) / 60;
    let second = secs_of_day % 60;
    format!("{year:04}-{month:02}-{day:02}T{hour:02}:{minute:02}:{second:02}Z")
}

pub(crate) fn build_grpc_hydration_receipt(
    checkpoint: u64,
    rpc_url: &str,
    requested_count: usize,
    hydrated_count: usize,
    entries: &[HydratedObjectDigestEntry],
) -> GrpcHydrationReceipt {
    let mut sorted_objects = entries.to_vec();
    sorted_objects.sort();
    let source_mode = if hydrated_count > 0 {
        "LOCAL_GRPC_HYDRATED"
    } else {
        "FALLBACK_GRAPHQL"
    };
    let unix_secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let hydration_digest_sha256 =
        compute_hydration_digest_sha256(checkpoint, rpc_url, &sorted_objects);
    GrpcHydrationReceipt {
        checkpoint,
        rpc_url: rpc_url.to_string(),
        source_mode: source_mode.to_string(),
        hydrated_count,
        requested_count,
        hydrated_objects: sorted_objects,
        hydration_digest_sha256,
        timestamp_utc: format_unix_secs_utc_iso8601(unix_secs),
    }
}

pub(crate) fn write_grpc_hydration_receipt_atomic(
    out_dir: &Path,
    receipt: &GrpcHydrationReceipt,
) -> Result<(), MovyError> {
    fs::create_dir_all(out_dir)?;
    let payload = serde_json::to_vec_pretty(receipt)?;
    let target_path = out_dir.join("grpc_hydration_receipt.json");
    let pid = std::process::id();
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let tmp_path = out_dir.join(format!(".grpc_hydration_receipt.{pid}.{nanos}.tmp"));

    let write_res = (|| -> std::io::Result<()> {
        let mut file = fs::File::create(&tmp_path)?;
        file.write_all(&payload)?;
        file.write_all(b"\n")?;
        file.sync_all()?;
        Ok(())
    })();
    if let Err(err) = write_res {
        let _ = fs::remove_file(&tmp_path);
        return Err(err.into());
    }
    if let Err(err) = fs::rename(&tmp_path, &target_path) {
        let _ = fs::remove_file(&tmp_path);
        return Err(err.into());
    }
    Ok(())
}

pub(crate) async fn hydrate_target_objects_from_grpc_client<T>(
    rpc_client: &SuiGrpcClient,
    rpc_label: &str,
    checkpoint: u64,
    target: &SuiTargetArgs,
    store: &CachedStore<T>,
) -> GrpcHydrationReceipt {
    let primary_ids = collect_target_grpc_object_ids(target);
    let total = primary_ids.len();
    if total == 0 {
        return build_grpc_hydration_receipt(checkpoint, rpc_label, 0, 0, &[]);
    }

    let fetched = match rpc_client
        .get_objects_parallel(primary_ids.clone(), 16)
        .await
    {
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
    let mut records = Vec::new();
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
        let record = HydratedObjectDigestEntry {
            object_id: obj.id().to_canonical_string(true),
            version: u64::from(obj.version()),
            digest: obj.digest().to_string(),
        };
        if store.commit_single_object(obj).is_ok() {
            hydrated += 1;
            records.push(record);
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
            let record = HydratedObjectDigestEntry {
                object_id: obj.id().to_canonical_string(true),
                version: u64::from(obj.version()),
                digest: obj.digest().to_string(),
            };
            if store.commit_single_object(obj).is_ok() {
                records.push(record);
            }
        }
    }

    tracing::info!(
        "Hydrated {}/{} live objects from gRPC {} into Movy CachedStore",
        hydrated,
        total,
        rpc_label
    );
    build_grpc_hydration_receipt(checkpoint, rpc_label, total, hydrated, &records)
}

pub(crate) async fn hydrate_target_objects_from_grpc<T>(
    rpc: &SuiGrpcArg,
    target: &SuiTargetArgs,
    store: &CachedStore<T>,
    checkpoint: u64,
) -> GrpcHydrationReceipt {
    let label = grpc_endpoint_label(rpc);
    match rpc.grpc().await {
        Ok(client) => {
            hydrate_target_objects_from_grpc_client(&client, label, checkpoint, target, store).await
        }
        Err(err) => {
            tracing::warn!("Skipping gRPC hydration from {}: {}", label, err);
            let requested_count = collect_target_grpc_object_ids(target).len();
            build_grpc_hydration_receipt(checkpoint, label, requested_count, 0, &[])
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

    let primitives = onchain.resolve_onchain_primitives(Some(&graphql)).await?;
    let graphql_db = GraphQlDatabase::new_client(graphql.clone(), primitives.checkpoint);
    let inner = if graphql_deployment {
        TrivialBackStore::T1(graphql_db.clone())
    } else {
        TrivialBackStore::T2(EmptyStore)
    };
    let env = CachedStore::new(inner);
    let master_candidates = [
        "/dev/shm/shadow/master_env.bin",
        "/dev/shm/shadow/hydrated_master_snapshot/env.bin",
        "/srv/shadow/prod/shadow_cache/master_env.bin",
        "/srv/shadow/prod/movy_runs/cetus_clmm/output_latest/env.bin",
        "/srv/shadow/ref/shadow_cache/master_env.bin",
        "/srv/shadow/ref/movy_runs/cetus_clmm/output_latest/env.bin",
        "/mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest/env.bin",
    ];
    let mut chosen_master: Option<&std::path::Path> = None;
    for cand in master_candidates {
        let p = std::path::Path::new(cand);
        if tokio::fs::try_exists(p).await.unwrap_or(false) {
            chosen_master = Some(p);
            break;
        }
    }
    if let Some(mp) = chosen_master {
        tracing::info!(
            "Pre-seeding base environment from master snapshot {}",
            mp.display()
        );
        let mp_owned = mp.to_path_buf();
        if let Ok(Ok(base_snap)) = tokio::task::spawn_blocking(move || {
            crate::sui::utils::read_bcs_value::<movy_sui::database::cache::CachedSnapshot>(
                &mp_owned,
            )
        })
        .await
        {
            env.restore_snapshot(base_snap);
            tracing::info!("Successfully restored master snapshot into base CachedStore");
        }
    }
    let chosen_master_canon = match chosen_master {
        Some(mp) => tokio::fs::canonicalize(mp).await.ok(),
        None => None,
    };
    for extra_snap_str in [
        "/dev/shm/shadow/hydrated_master_snapshot/env.bin",
        "/srv/shadow/prod/movy_runs/sui_x_oracle_rules/output_latest/env.bin",
        "/srv/shadow/prod/movy_runs/turbos_bucket_aftermath/output_latest/env.bin",
        "/srv/shadow/prod/movy_runs/deepbook/output_latest/env.bin",
        "/srv/shadow/prod/movy_runs/scallop_protocol/output_latest/env.bin",
        "/srv/shadow/prod/movy_runs/suilend/output_latest/env.bin",
        "/srv/shadow/prod/movy_runs/navi_prime/output_latest/env.bin",
        "/srv/shadow/prod/movy_runs/x_oracle/output_latest/env.bin",
        "/srv/shadow/prod/movy_runs/triplet1_cetus_navi_deepbook/output_latest/env.bin",
        "/srv/shadow/prod/movy_runs/triplet2_scallop_suilend_xoracle/output_latest/env.bin",
        "/srv/shadow/ref/movy_runs/sui_x_oracle_rules/output_latest/env.bin",
        "/srv/shadow/ref/movy_runs/deepbook/output_latest/env.bin",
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
        if tokio::fs::try_exists(ep).await.unwrap_or(false) {
            let ep_canon = tokio::fs::canonicalize(ep).await.ok();
            if chosen_master_canon.is_none() || chosen_master_canon != ep_canon {
                let ep_owned = ep.to_path_buf();
                if let Ok(Ok(extra_snap)) = tokio::task::spawn_blocking(move || {
                    crate::sui::utils::read_bcs_value::<movy_sui::database::cache::CachedSnapshot>(
                        &ep_owned,
                    )
                })
                .await
                {
                    env.restore_snapshot(extra_snap);
                    tracing::info!(
                        "Merged additional protocol snapshot {} into base CachedStore",
                        ep.display()
                    );
                }
            }
        }
    }
    let hydration_receipt =
        hydrate_target_objects_from_grpc(rpc, target, &env, primitives.checkpoint).await;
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
        hydration_receipt,
    })
}

#[cfg(test)]
mod grpc_hydration_tests {
    use super::*;

    #[test]
    fn collect_target_grpc_object_ids_dedups_and_includes_clock() {
        let target = SuiTargetArgs {
            onchains: Some(vec![
                MoveAddress::from_str(
                    "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                )
                .unwrap(),
                MoveAddress::from_str("0x2").unwrap(),
            ]),
            histories: None,
            objects: Some(vec![
                MoveAddress::from_str(
                    "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
                )
                .unwrap(),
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
            MoveAddress::from_str(
                "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
            )
            .unwrap(),
        );
        let cetus_pkg = ObjectID::from(
            MoveAddress::from_str(
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            )
            .unwrap(),
        );
        assert!(ids.contains(&clock));
        assert!(ids.contains(&pyth_usdc));
        assert!(ids.contains(&cetus_pkg));
        assert_eq!(ids.len(), 4);
    }

    #[test]
    fn hydration_digest_sha256_is_deterministic_and_order_independent() {
        let rec_a = HydratedObjectDigestEntry {
            object_id: "0x0000000000000000000000000000000000000000000000000000000000000006"
                .to_string(),
            version: 42u64,
            digest: "DigestA".to_string(),
        };
        let rec_b = HydratedObjectDigestEntry {
            object_id: "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab"
                .to_string(),
            version: 99u64,
            digest: "DigestB".to_string(),
        };

        let d1 = compute_hydration_digest_sha256(
            123_456,
            "http://127.0.0.1:9000",
            &[rec_a.clone(), rec_b.clone()],
        );
        let d2 = compute_hydration_digest_sha256(
            123_456,
            "http://127.0.0.1:9000",
            &[rec_b.clone(), rec_a.clone()],
        );
        assert_eq!(d1, d2);
        assert_eq!(d1.len(), 64);

        let d_diff_ckpt = compute_hydration_digest_sha256(
            123_457,
            "http://127.0.0.1:9000",
            &[rec_a.clone(), rec_b.clone()],
        );
        assert_ne!(d1, d_diff_ckpt);

        let d_diff_rpc = compute_hydration_digest_sha256(
            123_456,
            "https://fullnode.mainnet.sui.io:443",
            &[rec_a.clone(), rec_b],
        );
        assert_ne!(d1, d_diff_rpc);

        let rec_a_mut = HydratedObjectDigestEntry {
            version: 43u64,
            ..rec_a
        };
        let d_diff_ver =
            compute_hydration_digest_sha256(123_456, "http://127.0.0.1:9000", &[rec_a_mut]);
        assert_ne!(d1, d_diff_ver);
    }

    #[test]
    fn build_grpc_hydration_receipt_sets_expected_source_modes_and_sorted_objects() {
        let rec_hi = HydratedObjectDigestEntry {
            object_id: "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab"
                .to_string(),
            version: 9u64,
            digest: "DigestHi".to_string(),
        };
        let rec_lo = HydratedObjectDigestEntry {
            object_id: "0x0000000000000000000000000000000000000000000000000000000000000006"
                .to_string(),
            version: 7u64,
            digest: "DigestClock".to_string(),
        };
        let grpc_receipt = build_grpc_hydration_receipt(
            555,
            "http://127.0.0.1:9000",
            2,
            2,
            &[rec_hi.clone(), rec_lo.clone()],
        );
        assert_eq!(grpc_receipt.checkpoint, 555);
        assert_eq!(grpc_receipt.rpc_url, "http://127.0.0.1:9000");
        assert_eq!(grpc_receipt.source_mode, "LOCAL_GRPC_HYDRATED");
        assert_eq!(grpc_receipt.hydrated_count, 2);
        assert_eq!(grpc_receipt.requested_count, 2);
        assert_eq!(grpc_receipt.hydrated_objects, vec![rec_lo, rec_hi]);
        assert_eq!(
            grpc_receipt.hydration_digest_sha256,
            compute_hydration_digest_sha256(
                grpc_receipt.checkpoint,
                &grpc_receipt.rpc_url,
                &grpc_receipt.hydrated_objects
            )
        );
        assert_ne!(
            grpc_receipt.hydration_digest_sha256,
            compute_hydration_digest_sha256(
                556,
                &grpc_receipt.rpc_url,
                &grpc_receipt.hydrated_objects
            )
        );
        assert_eq!(grpc_receipt.hydration_digest_sha256.len(), 64);
        assert_eq!(grpc_receipt.timestamp_utc.len(), 20);
        assert!(grpc_receipt.timestamp_utc.ends_with('Z'));

        let fallback_receipt =
            build_grpc_hydration_receipt(555, "http://127.0.0.1:9000", 2, 0, &[]);
        assert_eq!(fallback_receipt.source_mode, "FALLBACK_GRAPHQL");
        assert_eq!(fallback_receipt.hydrated_count, 0);
        assert_eq!(fallback_receipt.requested_count, 2);
        assert!(fallback_receipt.hydrated_objects.is_empty());
    }

    #[test]
    fn write_grpc_hydration_receipt_atomic_writes_valid_json_without_tmp_leftover() {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let test_dir = std::env::temp_dir().join(format!(
            "movy_grpc_receipt_test_{}_{}",
            std::process::id(),
            nanos
        ));
        let records = vec![HydratedObjectDigestEntry {
            object_id: "0x0000000000000000000000000000000000000000000000000000000000000006"
                .to_string(),
            version: 100u64,
            digest: "Digest100".to_string(),
        }];
        let receipt = build_grpc_hydration_receipt(9001, "http://127.0.0.1:9000", 1, 1, &records);

        write_grpc_hydration_receipt_atomic(&test_dir, &receipt).expect("atomic receipt write");
        let receipt_path = test_dir.join("grpc_hydration_receipt.json");
        assert!(receipt_path.exists());

        let raw = fs::read_to_string(&receipt_path).expect("read receipt json");
        let parsed: serde_json::Value = serde_json::from_str(&raw).expect("parse receipt json");
        assert_eq!(parsed["checkpoint"], 9001);
        assert_eq!(parsed["rpc_url"], "http://127.0.0.1:9000");
        assert_eq!(parsed["source_mode"], "LOCAL_GRPC_HYDRATED");
        assert_eq!(parsed["hydrated_count"], 1);
        assert_eq!(parsed["requested_count"], 1);
        assert_eq!(parsed["hydrated_objects"].as_array().unwrap().len(), 1);
        assert_eq!(
            parsed["hydrated_objects"][0]["object_id"],
            "0x0000000000000000000000000000000000000000000000000000000000000006"
        );
        assert_eq!(parsed["hydrated_objects"][0]["version"], 100);
        assert_eq!(parsed["hydrated_objects"][0]["digest"], "Digest100");
        assert_eq!(
            parsed["hydration_digest_sha256"],
            receipt.hydration_digest_sha256
        );
        assert_eq!(parsed["timestamp_utc"], receipt.timestamp_utc);

        let roundtrip: GrpcHydrationReceipt =
            serde_json::from_str(&raw).expect("deserialize roundtrip");
        assert_eq!(
            compute_hydration_digest_sha256(
                roundtrip.checkpoint,
                &roundtrip.rpc_url,
                &roundtrip.hydrated_objects
            ),
            roundtrip.hydration_digest_sha256
        );

        let entries: Vec<_> = fs::read_dir(&test_dir)
            .expect("read test dir")
            .filter_map(Result::ok)
            .map(|e| e.file_name().to_string_lossy().into_owned())
            .collect();
        assert_eq!(entries, vec!["grpc_hydration_receipt.json".to_string()]);

        let _ = fs::remove_dir_all(&test_dir);
    }
}
