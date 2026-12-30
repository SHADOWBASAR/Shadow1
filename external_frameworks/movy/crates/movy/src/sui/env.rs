use std::{
    collections::{BTreeMap, BTreeSet},
    fmt::Display,
    fs,
    path::PathBuf,
};

use clap::Args;
use color_eyre::eyre::eyre;
use itertools::Itertools;
use movy_fuzz::meta::FuzzFunctionScore;
use movy_replay::{
    db::{ObjectStoreCachedStore, ObjectStoreInfo},
    env::SuiTestingEnv,
    tracer::lcov::LineCoverageCollector,
};
use movy_sui::{
    compile::{SuiCompiledPackage, mock_module_address, resolve_local_dependency_paths},
    database::{cache::ObjectSuiStoreCommit, graphql::GraphQlDatabase},
    rpc::grpc::SuiGrpcClient,
};
use movy_types::{
    abi::{MoveModuleId, MovePackageAbi},
    error::MovyError,
    input::{FunctionIdent, MoveAddress},
};
use serde::{Deserialize, Serialize};
use sui_types::{
    base_types::{ObjectID, SequenceNumber},
    digests::TransactionDigest,
    move_package::MovePackage,
    object::{Data, Object},
    storage::{BackingPackageStore, BackingStore, ObjectStore},
};

#[derive(Args, Clone, Debug, Serialize, Deserialize)]
pub struct SuiTargetArgs {
    #[arg(long, value_delimiter = ',', help = "The onchain packages to add.")]
    pub onchains: Option<Vec<MoveAddress>>,
    #[arg(
        long,
        value_delimiter = ',',
        help = "Load history objects for given packages."
    )]
    pub histories: Option<Vec<MoveAddress>>,
    #[arg(long, value_delimiter = ',', help = "The additional objects to add.")]
    pub objects: Option<Vec<MoveAddress>>,
    #[arg(short, long, help = "Local packages to build.")]
    pub locals: Option<Vec<PathBuf>>,
    #[arg(
        long,
        help = "Enable onchain fallback, i.e. fetching addresses if they are missing. NOTE: This is dangerous and likely to cause failure."
    )]
    pub onchain_fallback: bool,
    #[arg(long, help = "Trace movy_init")]
    pub trace_movy_init: bool,
    #[arg(
        long,
        value_delimiter = ',',
        help = "Publish local packages at fixed addresses instead of freshly derived ids (format: <pkg_name>:0x<address>). Keeps package ids and type strings stable across source edits. Repeatable / comma-separated; matches packages by name."
    )]
    pub deploy_at: Option<Vec<DeployAt>>,
    #[arg(short, long, help = "Build package with unpublished dependencies")]
    pub unpublished_dependencies: bool,
    #[arg(long, help = "Disable building dependency checks")]
    pub disable_dependency_checks: bool,
    #[clap(flatten)]
    pub isolation: BuildIsolationArgs,
}

/// CLI knobs for per-build isolation, shared by every subcommand that takes
/// [`SuiTargetArgs`]. Both knobs (`install_dir` artifact redirection) apply
/// either way; the two converters differ only in whether the injected
/// `extra_sources` are included: [`Self::with_extra_sources`] (the targeted
/// package) vs [`Self::without_extra_sources`] (dependencies / ABI /
/// coverage). Call sites use these instead of assembling a
/// [`movy_sui::compile::BuildIsolation`] by hand or passing a `default()`.
#[derive(Args, Clone, Debug, Serialize, Deserialize, Default)]
pub struct BuildIsolationArgs {
    #[arg(
        long,
        help = "Redirect compiled artifacts + lockfile for ALL local packages to this directory instead of writing them next to the sources. Keeps the source tree read-only, and (because the package build lock is keyed on the output dir) lets concurrent builds of the same source with distinct install dirs run without serializing."
    )]
    pub install_dir: Option<PathBuf>,
    #[arg(
        long,
        value_delimiter = ',',
        help = "Extra .move source files to compile into the explicitly-listed (--locals) target package's named-address scope, on top of its own sources/. Only applied to the --locals targets, never their dependencies. Lets a driver inject a generated test without copying it into the package. Test-mode only."
    )]
    pub extra_sources: Option<Vec<PathBuf>>,
}

impl BuildIsolationArgs {
    /// Build isolation **with** the injected `extra_sources`. Use for the
    /// explicitly-targeted package — its compile gets both the artifact
    /// redirection (`install_dir`) and the extra files.
    pub fn with_extra_sources(&self) -> movy_sui::compile::BuildIsolation {
        movy_sui::compile::BuildIsolation {
            install_dir: self.install_dir.clone(),
            extra_sources: self.extra_sources.clone().unwrap_or_default(),
        }
    }

    /// Build isolation with the same `install_dir` artifact redirection but
    /// **dropping** the injected `extra_sources`. Despite the name, this is
    /// not "ignore what the user passed" — it's "this particular compile is
    /// not the extra sources' target, so they must not go in".
    ///
    /// Used for every compile that is NOT the explicitly-targeted package's
    /// test build:
    ///
    /// * **Transitive local dependencies.** `build_env` compiles each entry
    ///   of `resolved_locals` (the `--locals` targets *plus* their
    ///   `local = "../dep"` dependencies) in its own pass, and in each pass
    ///   that package is the compile's root. The injected file is a test for
    ///   the *target* (`module <target>::knowdit_spec_N { use <target>::...; }`)
    ///   and won't resolve against a dependency's namespace — injecting it
    ///   into a dependency's compile is a hard compile error. The sui-side
    ///   `pkg.is_root() && test_mode` guard can't prevent this, because a
    ///   dependency *is* the root of its own pass; only the caller knows it
    ///   isn't the user-requested target (`is_explicit_target`), so the
    ///   filtering has to happen here by handing the dependency an empty
    ///   `extra_sources`.
    /// * **Auxiliary compiles** — ABI extraction (`local_abis`) and coverage
    ///   (`lcov`): the test file is neither part of the published ABI surface
    ///   nor the coverage surface of the audited code, so it's left out.
    ///
    /// See [`Self::with_extra_sources`] for the one compile that does get them.
    pub fn without_extra_sources(&self) -> movy_sui::compile::BuildIsolation {
        movy_sui::compile::BuildIsolation {
            install_dir: self.install_dir.clone(),
            extra_sources: vec![],
        }
    }
}

#[derive(Debug, Clone)]
pub struct DeployResult {
    pub target_packages_deployed: Vec<MoveAddress>,
    pub abis: Vec<(MovePackageAbi, MovePackageAbi, Vec<String>)>,
    pub name_mapping: BTreeMap<String, MoveAddress>,
}

impl Display for DeployResult {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_fmt(format_args!(
            "Deployment(targets=[{}], mappings=[{}])",
            self.target_packages_deployed
                .iter()
                .map(|v| v.to_string())
                .join(", "),
            self.name_mapping
                .iter()
                .map(|v| format!("{} => {}", v.0, v.1))
                .join(", ")
        ))
    }
}

impl SuiTargetArgs {
    pub fn local_abis(&self, test_mode: bool) -> Result<Vec<MovePackageAbi>, MovyError> {
        let mut out = vec![];

        // ABI computation: redirect artifacts via install_dir, but never
        // inject extra_sources here — extras are test code, not part of a
        // package's published ABI surface.
        let isolation = self.isolation.without_extra_sources();
        let resolved_locals =
            resolve_local_dependency_paths(self.locals.as_deref().unwrap_or_default(), test_mode)?;
        for local in resolved_locals {
            let package = SuiCompiledPackage::build_all_unpublished_from_folder(
                &local, test_mode, &isolation,
            )?;
            out.push(package.abi()?);
        }
        Ok(out)
    }
    pub async fn build_env<T>(
        &self,
        env: &SuiTestingEnv<T>,
        checkpoint: u64,
        epoch: u64,
        epoch_ms: u64,
        deployer: MoveAddress,
        attacker: MoveAddress,
        gas: MoveAddress,
        rpc: &GraphQlDatabase,
        lcov: Option<&LineCoverageCollector>,
    ) -> Result<DeployResult, MovyError>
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
        self.build_env_inner(
            env, checkpoint, epoch, epoch_ms, deployer, attacker, gas, rpc, lcov, false, None,
        )
        .await
    }

    pub async fn build_env_for_static_analysis<T>(
        &self,
        env: &SuiTestingEnv<T>,
        checkpoint: u64,
        epoch: u64,
        epoch_ms: u64,
        deployer: MoveAddress,
        attacker: MoveAddress,
        gas: MoveAddress,
        rpc: &GraphQlDatabase,
        grpc_client: Option<&SuiGrpcClient>,
        lcov: Option<&LineCoverageCollector>,
    ) -> Result<DeployResult, MovyError>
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
        self.build_env_inner(
            env,
            checkpoint,
            epoch,
            epoch_ms,
            deployer,
            attacker,
            gas,
            rpc,
            lcov,
            true,
            grpc_client,
        )
        .await
    }

    #[allow(clippy::too_many_arguments)]
    async fn build_env_inner<T>(
        &self,
        env: &SuiTestingEnv<T>,
        checkpoint: u64,
        epoch: u64,
        epoch_ms: u64,
        deployer: MoveAddress,
        attacker: MoveAddress,
        gas: MoveAddress,
        rpc: &GraphQlDatabase,
        lcov: Option<&LineCoverageCollector>,
        allow_static_deploy_fallback: bool,
        grpc_client: Option<&SuiGrpcClient>,
    ) -> Result<DeployResult, MovyError>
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
        let mut target_packages = Vec::new();
        let mut local_name_map = BTreeMap::new();
        let explicit_locals = self
            .locals
            .iter()
            .flatten()
            .map(std::fs::canonicalize)
            .collect::<Result<BTreeSet<_>, _>>()?;
        let resolved_locals = match resolve_local_dependency_paths(
            self.locals.as_deref().unwrap_or_default(),
            true,
        ) {
            Ok(paths) => paths,
            Err(err) if allow_static_deploy_fallback => {
                tracing::warn!(
                    "Static analysis: dependency resolution failed ({}); falling back to explicit local paths",
                    err
                );
                self.locals.clone().unwrap_or_default()
            }
            Err(err) => return Err(err),
        };

        for onchain in self.onchains.iter().flatten() {
            if allow_static_deploy_fallback
                && env.inner().get_object(&ObjectID::from(*onchain)).is_some()
            {
                target_packages.push(*onchain);
                continue;
            }
            if let Err(err) = env.fetch_package_at_address(*onchain, rpc).await {
                if allow_static_deploy_fallback
                    && let Some(client) = grpc_client
                    && hydrate_packages_and_linkage_from_grpc(
                        client,
                        &[ObjectID::from(*onchain)],
                        env.inner(),
                    )
                    .await
                        > 0
                    && env.inner().get_object(&ObjectID::from(*onchain)).is_some()
                {
                    target_packages.push(*onchain);
                    continue;
                }
                return Err(err);
            }
            target_packages.push(*onchain);
        }

        let has_master_snap = std::path::Path::new("/dev/shm/shadow/master_env.bin").exists();
        for obj in self.objects.iter().flatten() {
            if env.inner().get_object(&(*obj).into()).is_some() {
                continue;
            }
            if has_master_snap {
                let _ = env.deploy_object_id(*obj, rpc).await;
                continue;
            }
            tracing::info!("Deploying explicit onchain object {}", obj);
            if let Err(err) = env.deploy_object_id(*obj, rpc).await {
                if allow_static_deploy_fallback {
                    tracing::warn!(
                        "Static analysis: skipping unavailable explicit object {} ({})",
                        obj,
                        err
                    );
                    continue;
                }
                return Err(err);
            }
            match env.deploy_dynamic_fields(*obj, checkpoint, rpc).await {
                Ok(count) => {
                    if count > 0 {
                        tracing::info!(
                            "Pre-loaded {} dynamic fields (orderbooks/ticks/reserves) for root object {}",
                            count,
                            obj
                        );
                    }
                }
                Err(e) => {
                    tracing::warn!("Could not load dynamic fields for {}: {}", obj, e);
                }
            }
        }

        for hist in self.histories.iter().flatten() {
            if hist.is_sui_std() || std::path::Path::new("/dev/shm/shadow/master_env.bin").exists()
            {
                tracing::info!(
                    "Skipping slow GraphQL history loading for {} (already hydrated in master_env.bin)",
                    hist
                );
                continue;
            }
            tracing::info!("Loading history objects for {} at {}", hist, checkpoint);
            if let Err(err) = env.load_history(*hist, checkpoint, &rpc.graphql).await {
                if allow_static_deploy_fallback {
                    tracing::warn!(
                        "Static analysis: skipping unavailable history for {} ({})",
                        hist,
                        err
                    );
                    continue;
                }
                return Err(err);
            }
        }

        tracing::info!("Loading inner types...");
        if let Err(err) = env.load_inner_types().await {
            if allow_static_deploy_fallback {
                tracing::warn!(
                    "Static analysis: continuing despite incomplete inner object types ({})",
                    err
                );
            } else {
                return Err(err);
            }
        }

        if !resolved_locals.is_empty() {
            tracing::info!(
                "Resolved local deployment order: {}",
                resolved_locals
                    .iter()
                    .map(|path| path.display().to_string())
                    .join(" -> ")
            );
        }

        // --deploy-at pins listed packages (matched by name) to fixed deployment addresses.
        let mut pin_map: BTreeMap<String, MoveAddress> = BTreeMap::new();
        for entry in self.deploy_at.iter().flatten() {
            if let Some(prev) = pin_map.insert(entry.name.clone(), entry.address)
                && prev != entry.address
            {
                return Err(eyre!(
                    "conflicting --deploy-at addresses for package {}",
                    entry.name
                )
                .into());
            }
        }
        let mut pinned_seen: BTreeSet<String> = BTreeSet::new();

        let mut local_abis = vec![];
        if resolved_locals.is_empty()
            && let Some(extra_paths) = self.isolation.extra_sources.as_deref()
            && !extra_paths.is_empty()
        {
            if let Some(staged) = stage_standalone_extra_sources_package(extra_paths)? {
                let standalone_iso = self.isolation.without_extra_sources();
                match env
                    .load_local(
                        staged.root_dir.as_path(),
                        deployer,
                        attacker,
                        epoch,
                        epoch_ms,
                        gas.into(),
                        true,
                        false,
                        true,
                        self.trace_movy_init,
                        false,
                        &pin_map,
                        rpc,
                        lcov,
                        &standalone_iso,
                    )
                    .await
                {
                    Ok((target_package, testing_abi, abi, package_names)) => {
                        tracing::info!(
                            "Compiled and deployed standalone --extra-sources oracle package at {} (names={:?})",
                            target_package,
                            package_names
                        );
                        for name in &package_names {
                            local_name_map.insert(name.clone(), target_package);
                        }
                        local_abis.push((testing_abi, abi, package_names));
                        target_packages.push(target_package);
                    }
                    Err(err) => {
                        tracing::warn!(
                            "--extra-sources provided without --locals; standalone oracle compile skipped (pass --locals <pkg> for target-scoped injection): {}",
                            err
                        );
                    }
                }
            }
        }
        for local in resolved_locals.iter() {
            let is_explicit_target = explicit_locals.contains(local);
            if let Some((package_name, package_addr)) = bundled_local_package_mapping(local)? {
                tracing::info!(
                    "Skipping bundled local package {} at {} because it is already installed",
                    package_name,
                    local.display()
                );
                local_name_map.entry(package_name).or_insert(package_addr);
                continue;
            }
            if !is_explicit_target
                && let Some((package_name, package_addr)) = published_dependency_mapping(local)?
            {
                tracing::info!(
                    "Loading published dependency {} at {} instead of redeploying {}",
                    package_name,
                    package_addr,
                    local.display()
                );
                match env.fetch_package_at_address(package_addr, rpc).await {
                    Ok(_) => {
                        local_name_map.entry(package_name).or_insert(package_addr);
                        continue;
                    }
                    Err(error) => tracing::warn!(
                        "Failed to fetch published dependency {} at {}; falling back to local deployment: {}",
                        package_name,
                        package_addr,
                        error
                    ),
                }
            }
            tracing::info!("Deploying the local package at {}", local.display());
            // install_dir applies to every local package (keep all build
            // artifacts off the source tree); extra_sources only attach to
            // the explicitly-targeted package(s), never their dependencies.
            let isolation = if is_explicit_target {
                self.isolation.with_extra_sources()
            } else {
                self.isolation.without_extra_sources()
            };
            let load_outcome = env
                .load_local(
                    local.as_path(),
                    deployer,
                    attacker,
                    epoch,
                    epoch_ms,
                    gas.into(),
                    self.unpublished_dependencies,
                    !self.disable_dependency_checks,
                    is_explicit_target,
                    self.trace_movy_init,
                    self.onchain_fallback || !is_explicit_target,
                    &pin_map,
                    rpc,
                    lcov,
                    &isolation,
                )
                .await;
            let (target_package, testing_abi, abi, package_names) = match load_outcome {
                Ok(ok) => ok,
                Err(deploy_err) if allow_static_deploy_fallback => {
                    tracing::warn!(
                        "Static analysis: deploy/load_local failed for {} ({}); falling back to gRPC/GraphQL on-chain package or compiled .mv bytecode",
                        local.display(),
                        deploy_err
                    );
                    self.fallback_load_local_for_static_analysis(
                        local.as_path(),
                        env,
                        rpc,
                        grpc_client,
                        &pin_map,
                        &isolation,
                    )
                    .await?
                }
                Err(deploy_err) => return Err(deploy_err),
            };
            for name in package_names.iter() {
                local_name_map.insert(name.clone(), target_package);
                if pin_map.contains_key(name) {
                    pinned_seen.insert(name.clone());
                }
            }
            if is_explicit_target {
                local_abis.push((testing_abi, abi, package_names));
                target_packages.push(target_package);
            }
        }

        let unmatched: Vec<&String> = pin_map
            .keys()
            .filter(|k| !pinned_seen.contains(*k))
            .collect();
        if !unmatched.is_empty() {
            return Err(eyre!(
                "--deploy-at names did not match any deployed local package: {:?}",
                unmatched
            )
            .into());
        }

        tracing::info!("Reload inner types...");
        if let Err(err) = env.load_inner_types().await {
            if allow_static_deploy_fallback {
                tracing::warn!(
                    "Static analysis: continuing after reload inner types notice ({})",
                    err
                );
            } else {
                return Err(err);
            }
        }

        Ok(DeployResult {
            target_packages_deployed: target_packages,
            abis: local_abis,
            name_mapping: local_name_map,
        })
    }

    async fn fallback_load_local_for_static_analysis<T>(
        &self,
        local: &std::path::Path,
        env: &SuiTestingEnv<T>,
        rpc: &GraphQlDatabase,
        grpc_client: Option<&SuiGrpcClient>,
        pin_map: &BTreeMap<String, MoveAddress>,
        isolation: &movy_sui::compile::BuildIsolation,
    ) -> Result<(MoveAddress, MovePackageAbi, MovePackageAbi, Vec<String>), MovyError>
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
        let manifest_identity = package_manifest_published_at(local)?;
        let manifest_name = manifest_identity.as_ref().map(|(n, _)| n.clone());
        let published_addr = manifest_identity.as_ref().and_then(|(_, addr)| *addr);
        let pinned_addr = manifest_name
            .as_ref()
            .and_then(|name| pin_map.get(name).copied());
        let lock_addr = package_manifest_and_lock_published_ids(local)
            .into_iter()
            .next()
            .map(MoveAddress::from);
        let candidate_addr = pinned_addr.or(published_addr).or(lock_addr);

        if let Some(onchain_addr) = candidate_addr {
            if env
                .inner()
                .get_object(&ObjectID::from(onchain_addr))
                .is_none()
            {
                if let Some(client) = grpc_client {
                    hydrate_packages_and_linkage_from_grpc(
                        client,
                        &[ObjectID::from(onchain_addr)],
                        env.inner(),
                    )
                    .await;
                }
                if env
                    .inner()
                    .get_object(&ObjectID::from(onchain_addr))
                    .is_none()
                {
                    if let Err(err) = env.fetch_package_at_address(onchain_addr, rpc).await {
                        tracing::warn!(
                            "Static analysis: GraphQL package fetch failed for {} at {}: {}",
                            local.display(),
                            onchain_addr,
                            err
                        );
                    }
                }
            }

            if env
                .inner()
                .get_object(&ObjectID::from(onchain_addr))
                .is_some()
                && let Ok(Some(abi)) = env.inner().get_package_info(onchain_addr)
            {
                let package_names = manifest_name.into_iter().collect();
                tracing::info!(
                    "Static analysis: using hydrated/on-chain bytecode at {} for {}",
                    onchain_addr,
                    local.display()
                );
                return Ok((onchain_addr, abi.clone(), abi, package_names));
            }
        }

        let mut compiled = SuiCompiledPackage::build_checked_allow_empty(
            local,
            false,
            self.unpublished_dependencies,
            !self.disable_dependency_checks,
            isolation,
        )?;
        if compiled.all_modules_iter().next().is_none() {
            compiled = SuiCompiledPackage::build_checked(
                local,
                true,
                self.unpublished_dependencies,
                !self.disable_dependency_checks,
                isolation,
            )?;
        }

        let dep_ids: Vec<ObjectID> = compiled
            .dependencies()
            .iter()
            .copied()
            .filter(|id| *id != ObjectID::ZERO && env.inner().get_object(id).is_none())
            .collect();
        if !dep_ids.is_empty() {
            if let Some(client) = grpc_client {
                hydrate_packages_and_linkage_from_grpc(client, &dep_ids, env.inner()).await;
            }
            for dep_id in dep_ids {
                if env.inner().get_object(&dep_id).is_none() {
                    let _ = env.fetch_package_at_address(dep_id.into(), rpc).await;
                }
            }
        }

        let (pkg_addr, abi, package_names) = commit_compiled_package_object_for_static_analysis(
            env.inner(),
            compiled,
            candidate_addr,
        )?;
        tracing::info!(
            "Static analysis: committed locally compiled .mv bytecode at {} for {} (without VM publish)",
            pkg_addr,
            local.display()
        );
        Ok((pkg_addr, abi.clone(), abi, package_names))
    }
}

pub(crate) fn package_manifest_published_at(
    local: &std::path::Path,
) -> Result<Option<(String, Option<MoveAddress>)>, MovyError> {
    let Some((name, published_raw)) = package_manifest_identity(local)? else {
        return Ok(None);
    };
    let parsed = published_raw
        .as_deref()
        .map(MoveAddress::from_str)
        .transpose()?;
    Ok(Some((name, parsed)))
}

pub(crate) fn package_manifest_and_lock_published_ids(local: &std::path::Path) -> Vec<ObjectID> {
    let mut ids = BTreeSet::new();
    if let Ok(Some((_, Some(published_addr)))) = package_manifest_published_at(local) {
        let oid = ObjectID::from(published_addr);
        if oid != ObjectID::ZERO {
            ids.insert(oid);
        }
    }
    if let Ok(lock_content) = fs::read_to_string(local.join("Move.lock")) {
        for raw_line in lock_content.lines() {
            let line = raw_line.trim();
            if let Some((key, value)) = line.split_once('=') {
                let key = key.trim();
                if key == "original-published-id" || key == "latest-published-id" {
                    let val = value.trim().trim_matches('"');
                    if let Ok(addr) = MoveAddress::from_str(val) {
                        let oid = ObjectID::from(addr);
                        if oid != ObjectID::ZERO {
                            ids.insert(oid);
                        }
                    }
                }
            }
        }
    }
    ids.into_iter().collect()
}

pub(crate) fn commit_package_alias_if_needed<T>(
    store: &T,
    alias_id: ObjectID,
    source_pkg: &MovePackage,
) -> bool
where
    T: ObjectSuiStoreCommit + ObjectStore,
{
    if alias_id == ObjectID::ZERO || alias_id == source_pkg.id() {
        return false;
    }
    let existing_opt = store.get_object(&alias_id);
    if let Some(existing_obj) = &existing_opt
        && let Some(existing_pkg) = existing_obj.data.try_as_package()
    {
        if existing_pkg.serialized_module_map() == source_pkg.serialized_module_map() {
            return false;
        }
        // Older type_origin / ancestor packages must never overwrite or reset a newer analysis alias.
        if source_pkg.version() < existing_pkg.version()
            || existing_pkg
                .type_origin_table()
                .iter()
                .any(|origin| origin.package == source_pkg.id())
        {
            return false;
        }
    }
    let target_version = match existing_opt {
        Some(existing_obj) => existing_obj.version().max(source_pkg.version()).next(),
        None => source_pkg.version().max(SequenceNumber::from_u64(1)),
    };
    let Ok(alias_pkg) = MovePackage::new(
        alias_id,
        target_version,
        source_pkg.serialized_module_map().clone(),
        u64::MAX,
        source_pkg.type_origin_table().clone(),
        source_pkg.linkage_table().clone(),
    ) else {
        return false;
    };
    let alias_obj = Object::new_package_from_data(
        Data::Package(alias_pkg),
        TransactionDigest::genesis_marker(),
    );
    store.commit_single_object(alias_obj).is_ok()
}

fn read_move_uleb128(bytes: &[u8], cursor: &mut usize) -> Option<u32> {
    let mut value: u64 = 0;
    let mut shift = 0u32;
    for _ in 0..5 {
        let byte = *bytes.get(*cursor)?;
        *cursor += 1;
        value |= ((byte & 0x7f) as u64) << shift;
        if (byte & 0x80) == 0 {
            return u32::try_from(value).ok();
        }
        shift += 7;
    }
    None
}

/// Extracts exact `MODULE_HANDLES` (`0x01`) package addresses from a serialized Move binary
/// module (`magic = 0xa11ceb0b`, `ADDRESS_IDENTIFIERS = 0x08`), matching `CompiledModule::immediate_dependencies()`.
fn extract_move_bytecode_module_dep_addresses(bytes: &[u8]) -> BTreeSet<ObjectID> {
    let mut out = BTreeSet::new();
    if bytes.len() < 9 || bytes[0..4] != [0xa1, 0x1c, 0xeb, 0x0b] {
        return out;
    }
    let mut cursor = 8usize; // 4B magic + 4B version
    let Some(table_count) = read_move_uleb128(bytes, &mut cursor) else {
        return out;
    };
    let mut module_handles_span: Option<(usize, usize)> = None;
    let mut addr_ids_span: Option<(usize, usize)> = None;
    for _ in 0..table_count {
        let Some(&kind) = bytes.get(cursor) else {
            return out;
        };
        cursor += 1;
        let Some(offset) = read_move_uleb128(bytes, &mut cursor) else {
            return out;
        };
        let Some(count) = read_move_uleb128(bytes, &mut cursor) else {
            return out;
        };
        match kind {
            0x01 => module_handles_span = Some((offset as usize, count as usize)),
            0x08 => addr_ids_span = Some((offset as usize, count as usize)),
            _ => {}
        }
    }
    let body_start = cursor;
    let (Some((mh_off, mh_len)), Some((ai_off, ai_len))) = (module_handles_span, addr_ids_span)
    else {
        return out;
    };
    let Some(mh_slice) = bytes
        .get(body_start.saturating_add(mh_off)..body_start.saturating_add(mh_off).saturating_add(mh_len))
    else {
        return out;
    };
    let Some(ai_slice) = bytes
        .get(body_start.saturating_add(ai_off)..body_start.saturating_add(ai_off).saturating_add(ai_len))
    else {
        return out;
    };
    let addr_count = ai_slice.len() / 32;
    let mut mh_cursor = 0usize;
    while mh_cursor < mh_slice.len() {
        let Some(addr_idx) = read_move_uleb128(mh_slice, &mut mh_cursor) else {
            break;
        };
        let Some(_name_idx) = read_move_uleb128(mh_slice, &mut mh_cursor) else {
            break;
        };
        let idx = addr_idx as usize;
        if idx < addr_count {
            if let Ok(oid) = ObjectID::from_bytes(&ai_slice[idx * 32..(idx + 1) * 32]) {
                if oid != ObjectID::ZERO {
                    out.insert(oid);
                }
            }
        }
    }
    out
}

fn collect_package_immediate_dep_packages(pkg: &MovePackage) -> BTreeSet<ObjectID> {
    let mut deps = BTreeSet::new();
    let runtime_orig = pkg.original_package_id();
    if runtime_orig != ObjectID::ZERO {
        deps.insert(runtime_orig);
    }
    for (orig_id, upgrade_info) in pkg.linkage_table() {
        if *orig_id != ObjectID::ZERO {
            deps.insert(*orig_id);
        }
        if upgrade_info.upgraded_id != ObjectID::ZERO {
            deps.insert(upgrade_info.upgraded_id);
        }
    }
    for origin in pkg.type_origin_table() {
        if origin.package != ObjectID::ZERO {
            deps.insert(origin.package);
        }
    }
    for module_bytes in pkg.serialized_module_map().values() {
        deps.extend(extract_move_bytecode_module_dep_addresses(module_bytes));
    }
    deps.remove(&pkg.id());
    deps
}

fn commit_fetched_package_and_collect_linkage<T>(
    store: &T,
    obj: Object,
    visited: &BTreeSet<ObjectID>,
    linkage_aliases: &mut BTreeMap<ObjectID, BTreeSet<ObjectID>>,
    next_frontier: &mut BTreeSet<ObjectID>,
    report: &mut TransitiveClosureReport,
) -> bool
where
    T: ObjectSuiStoreCommit + ObjectStore,
{
    let obj_id = obj.id();
    if let Some(existing_obj) = store.get_object(&obj_id)
        && let Some(existing_pkg) = existing_obj.data.try_as_package()
        && let Some(incoming_pkg) = obj.data.try_as_package()
        && (incoming_pkg.version() < existing_pkg.version()
            || existing_pkg
                .type_origin_table()
                .iter()
                .any(|origin| origin.package == incoming_pkg.id()))
    {
        return true;
    }
    let alias_data = obj.data.try_as_package().map(|pkg| {
        let runtime_orig_id = pkg.original_package_id();
        let mut linkage_pairs = Vec::with_capacity(pkg.linkage_table().len());
        for (orig_id, upgrade_info) in pkg.linkage_table() {
            linkage_pairs.push((*orig_id, upgrade_info.upgraded_id));
            for dep_id in [*orig_id, upgrade_info.upgraded_id] {
                if dep_id != ObjectID::ZERO
                    && !visited.contains(&dep_id)
                    && store.get_object(&dep_id).is_none()
                {
                    next_frontier.insert(dep_id);
                }
            }
            if *orig_id != ObjectID::ZERO && *orig_id != upgrade_info.upgraded_id {
                linkage_aliases
                    .entry(upgrade_info.upgraded_id)
                    .or_default()
                    .insert(*orig_id);
            }
        }
        for dep_id in collect_package_immediate_dep_packages(pkg) {
            if dep_id != ObjectID::ZERO
                && !visited.contains(&dep_id)
                && store.get_object(&dep_id).is_none()
            {
                next_frontier.insert(dep_id);
            }
        }
        (pkg.clone(), runtime_orig_id, linkage_pairs)
    });

    if store.commit_single_object(obj).is_err() {
        report.failed_fetches.insert(obj_id);
        return false;
    }

    if let Some((pkg, runtime_orig_id, linkage_pairs)) = alias_data {
        if runtime_orig_id != ObjectID::ZERO && runtime_orig_id != obj_id {
            if !commit_package_alias_if_needed(store, runtime_orig_id, &pkg)
                && store.get_object(&runtime_orig_id).is_none()
            {
                report.alias_failures.insert(runtime_orig_id);
            }
        }
        if let Some(pending_aliases) = linkage_aliases.get(&obj_id) {
            for orig_id in pending_aliases {
                if !commit_package_alias_if_needed(store, *orig_id, &pkg)
                    && store.get_object(orig_id).is_none()
                {
                    report.alias_failures.insert(*orig_id);
                }
            }
        }
        for (dep_orig_id, upgraded_id) in linkage_pairs {
            if dep_orig_id != ObjectID::ZERO
                && dep_orig_id != upgraded_id
                && let Some(up_obj) = store.get_object(&upgraded_id)
                && let Some(up_pkg) = up_obj.data.try_as_package()
            {
                if !commit_package_alias_if_needed(store, dep_orig_id, up_pkg)
                    && store.get_object(&dep_orig_id).is_none()
                {
                    report.alias_failures.insert(dep_orig_id);
                }
            }
        }
    }

    true
}

#[derive(Debug, Default, Clone)]
pub(crate) struct TransitiveClosureReport {
    pub committed: usize,
    pub unresolved_packages: BTreeSet<ObjectID>,
    pub failed_fetches: BTreeSet<ObjectID>,
    pub alias_failures: BTreeSet<ObjectID>,
    pub hop_limit_reached: bool,
}

impl TransitiveClosureReport {
    pub fn is_complete(&self) -> bool {
        self.unresolved_packages.is_empty()
            && self.failed_fetches.is_empty()
            && self.alias_failures.is_empty()
            && !self.hop_limit_reached
    }

    fn finalize<T: ObjectStore>(&mut self, store: &T) {
        self.failed_fetches
            .retain(|id| store.get_object(id).is_none());
        self.alias_failures
            .retain(|id| store.get_object(id).is_none());
        self.unresolved_packages.retain(|id| {
            !store
                .get_object(id)
                .is_some_and(|obj| obj.data.try_as_package().is_some())
        });
    }
}

pub(crate) async fn hydrate_packages_and_linkage_from_grpc<T>(
    client: &SuiGrpcClient,
    root_ids: &[ObjectID],
    store: &T,
) -> usize
where
    T: ObjectSuiStoreCommit + ObjectStore,
{
    hydrate_packages_and_linkage_from_grpc_refresh(client, root_ids, &[], store)
        .await
        .committed
}

pub(crate) async fn hydrate_packages_and_linkage_from_grpc_refresh<T>(
    client: &SuiGrpcClient,
    root_ids: &[ObjectID],
    refresh_ids: &[ObjectID],
    store: &T,
) -> TransitiveClosureReport
where
    T: ObjectSuiStoreCommit + ObjectStore,
{
    const MAX_CLOSURE_HOPS: usize = 16;
    let refresh_set: BTreeSet<ObjectID> = refresh_ids
        .iter()
        .copied()
        .filter(|id| *id != ObjectID::ZERO)
        .collect();
    let mut visited = BTreeSet::new();
    let mut frontier: Vec<ObjectID> = root_ids
        .iter()
        .copied()
        .chain(refresh_set.iter().copied())
        .filter(|id| *id != ObjectID::ZERO)
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect();
    let mut linkage_aliases: BTreeMap<ObjectID, BTreeSet<ObjectID>> = BTreeMap::new();
    let mut report = TransitiveClosureReport::default();

    for depth in 0..MAX_CLOSURE_HOPS {
        let to_fetch: Vec<ObjectID> = frontier
            .into_iter()
            .filter(|id| {
                visited.insert(*id) && (refresh_set.contains(id) || store.get_object(id).is_none())
            })
            .collect();
        if to_fetch.is_empty() {
            break;
        }

        let fetched = match client.get_objects_parallel(to_fetch.clone(), 16).await {
            Ok(objs) => objs,
            Err(batch_err) => {
                tracing::warn!(
                    "Static analysis gRPC batch hydration hit error ({}); falling back to per-object reads",
                    batch_err
                );
                let mut out = Vec::with_capacity(to_fetch.len());
                for oid in &to_fetch {
                    out.push(client.get_object_may_empty(*oid).await.ok().flatten());
                }
                out
            }
        };

        let mut next_frontier = BTreeSet::new();
        for (index, id) in to_fetch.into_iter().enumerate() {
            let maybe_obj = fetched.get(index).cloned().flatten();
            let Some(obj) = maybe_obj else {
                report.failed_fetches.insert(id);
                report.unresolved_packages.insert(id);
                continue;
            };
            if obj.id() != id || obj.data.try_as_package().is_none() {
                report.unresolved_packages.insert(id);
                continue;
            }
            if commit_fetched_package_and_collect_linkage(
                store,
                obj,
                &visited,
                &mut linkage_aliases,
                &mut next_frontier,
                &mut report,
            ) {
                report.committed += 1;
            } else {
                report.unresolved_packages.insert(id);
            }
        }
        frontier = next_frontier.into_iter().collect();
        if depth + 1 == MAX_CLOSURE_HOPS && !frontier.is_empty() {
            report.hop_limit_reached = true;
            report.unresolved_packages.extend(frontier.iter().copied());
        }
    }

    report.finalize(store);
    report
}

pub(crate) async fn ensure_static_analysis_transitive_closure<T>(
    env: &SuiTestingEnv<T>,
    target_packages: &[MoveAddress],
    rpc: &GraphQlDatabase,
    grpc_client: Option<&SuiGrpcClient>,
) -> TransitiveClosureReport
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
    const MAX_CLOSURE_HOPS: usize = 16;
    let store = env.inner();
    let mut report = TransitiveClosureReport::default();
    let mut visited = BTreeSet::new();
    let mut queue: BTreeSet<ObjectID> = target_packages
        .iter()
        .map(|addr| ObjectID::from(*addr))
        .filter(|id| *id != ObjectID::ZERO)
        .collect();
    for sys in ["0x1", "0x2", "0x3"] {
        if let Ok(addr) = MoveAddress::from_str(sys) {
            queue.insert(ObjectID::from(addr));
        }
    }

    for hop in 0..MAX_CLOSURE_HOPS {
        let batch: Vec<ObjectID> = queue.into_iter().filter(|id| visited.insert(*id)).collect();
        if batch.is_empty() {
            break;
        }

        let missing: Vec<ObjectID> = batch
            .iter()
            .copied()
            .filter(|id| store.get_object(id).is_none())
            .collect();
        if !missing.is_empty() {
            if let Some(client) = grpc_client {
                let hydration =
                    hydrate_packages_and_linkage_from_grpc_refresh(client, &missing, &[], store)
                        .await;
                report.committed += hydration.committed;
                report.failed_fetches.extend(hydration.failed_fetches);
                report.alias_failures.extend(hydration.alias_failures);
                report
                    .unresolved_packages
                    .extend(hydration.unresolved_packages);
                report.hop_limit_reached |= hydration.hop_limit_reached;
            }
            for miss_id in missing {
                if store.get_object(&miss_id).is_none() {
                    if env
                        .fetch_package_at_address(miss_id.into(), rpc)
                        .await
                        .is_err()
                    {
                        report.failed_fetches.insert(miss_id);
                    }
                }
            }
        }

        let mut next_queue = BTreeSet::new();
        for pkg_id in batch {
            let Some(obj) = store.get_object(&pkg_id) else {
                report.unresolved_packages.insert(pkg_id);
                continue;
            };
            let Some(pkg) = obj.data.try_as_package() else {
                report.unresolved_packages.insert(pkg_id);
                continue;
            };
            let runtime_orig_id = pkg.original_package_id();
            if runtime_orig_id != ObjectID::ZERO && runtime_orig_id != pkg.id() {
                if !commit_package_alias_if_needed(store, runtime_orig_id, pkg)
                    && store.get_object(&runtime_orig_id).is_none()
                {
                    report.alias_failures.insert(runtime_orig_id);
                }
                if !visited.contains(&runtime_orig_id) {
                    next_queue.insert(runtime_orig_id);
                }
            }
            for (dep_orig_id, upgrade_info) in pkg.linkage_table() {
                for dep_id in [*dep_orig_id, upgrade_info.upgraded_id] {
                    if dep_id != ObjectID::ZERO && !visited.contains(&dep_id) {
                        next_queue.insert(dep_id);
                    }
                }
                if *dep_orig_id != ObjectID::ZERO
                    && *dep_orig_id != upgrade_info.upgraded_id
                    && let Some(up_obj) = store.get_object(&upgrade_info.upgraded_id)
                    && let Some(up_pkg) = up_obj.data.try_as_package()
                {
                    if !commit_package_alias_if_needed(store, *dep_orig_id, up_pkg)
                        && store.get_object(dep_orig_id).is_none()
                    {
                        report.alias_failures.insert(*dep_orig_id);
                    }
                }
            }
            for dep_id in collect_package_immediate_dep_packages(pkg) {
                if dep_id != ObjectID::ZERO && !visited.contains(&dep_id) {
                    next_queue.insert(dep_id);
                }
                if dep_id != ObjectID::ZERO && store.get_object(&dep_id).is_none() {
                    if let Some(upgrade_info) = pkg.linkage_table().get(&dep_id)
                        && let Some(up_obj) = store.get_object(&upgrade_info.upgraded_id)
                        && let Some(up_pkg) = up_obj.data.try_as_package()
                    {
                        if !commit_package_alias_if_needed(store, dep_id, up_pkg)
                            && store.get_object(&dep_id).is_none()
                        {
                            report.alias_failures.insert(dep_id);
                        }
                    }
                }
            }
        }
        queue = next_queue;
        if hop + 1 == MAX_CLOSURE_HOPS && !queue.is_empty() {
            report.hop_limit_reached = true;
            report.unresolved_packages.extend(queue.iter().copied());
        }
    }

    // Fail-closed post-check: verify every visited package's bytecode immediate_dependencies()
    // package address is actually resolvable in `store` as a MovePackage before move-model runs.
    for pkg_id in &visited {
        let Some(obj) = store.get_object(pkg_id) else {
            continue;
        };
        let Some(pkg) = obj.data.try_as_package() else {
            continue;
        };
        for dep_id in collect_package_immediate_dep_packages(pkg) {
            let resolved = store
                .get_object(&dep_id)
                .is_some_and(|dep_obj| dep_obj.data.try_as_package().is_some());
            if !resolved {
                report.unresolved_packages.insert(dep_id);
            }
        }
    }

    report.finalize(store);
    report
}

pub(crate) fn commit_compiled_package_object_for_static_analysis<T>(
    store: &T,
    mut compiled: SuiCompiledPackage,
    override_address: Option<MoveAddress>,
) -> Result<(MoveAddress, MovePackageAbi, Vec<String>), MovyError>
where
    T: ObjectSuiStoreCommit,
{
    if compiled.all_modules_iter().next().is_none() {
        return Err(eyre!(
            "no compiled Move modules produced for static analysis package {}",
            compiled.package_name
        )
        .into());
    }

    let first_module_addr = compiled
        .all_modules_iter()
        .next()
        .map(|m| ObjectID::from(*m.self_id().address()))
        .unwrap_or(ObjectID::ZERO);
    let target_id = override_address
        .map(ObjectID::from)
        .filter(|id| *id != ObjectID::ZERO)
        .or_else(|| (compiled.package_id != ObjectID::ZERO).then_some(compiled.package_id))
        .or_else(|| (first_module_addr != ObjectID::ZERO).then_some(first_module_addr))
        .unwrap_or_else(ObjectID::random);

    compiled.package_id = target_id;
    let needs_address_rewrite = compiled
        .all_modules_iter()
        .any(|m| ObjectID::from(*m.self_id().address()) != target_id);
    if needs_address_rewrite {
        for module in compiled.modules_mut().iter_mut() {
            mock_module_address(target_id, module);
        }
    }

    let package_names = compiled.package_names.clone();
    let abi = compiled.abi()?;
    let (modules, raw_deps) = compiled.into_deployment();
    let deps: Vec<ObjectID> = raw_deps
        .into_iter()
        .filter(|id| *id != ObjectID::ZERO && *id != target_id)
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect();

    let pkg_object = Object::new_package_from_data(
        Data::Package(MovePackage::new_system(
            SequenceNumber::new(),
            &modules,
            deps,
        )),
        TransactionDigest::genesis_marker(),
    );
    store.commit_single_object(pkg_object)?;
    Ok((target_id.into(), abi, package_names))
}

fn bundled_local_package_mapping(
    local: &std::path::Path,
) -> Result<Option<(String, MoveAddress)>, MovyError> {
    let Some((name, published_at)) = package_manifest_identity(local)? else {
        return Ok(None);
    };

    if name == "movy" && published_at.as_deref() == Some("0xdeadbeef") {
        return Ok(Some((
            "movy".to_string(),
            MoveAddress::from_str("0xdeadbeef")?,
        )));
    }

    Ok(None)
}

fn package_manifest_identity(
    local: &std::path::Path,
) -> Result<Option<(String, Option<String>)>, MovyError> {
    let manifest = local.join("Move.toml");
    let Ok(content) = fs::read_to_string(&manifest) else {
        return Ok(None);
    };

    let mut in_package = false;
    let mut name = None::<String>;
    let mut published_at = None::<String>;
    for raw_line in content.lines() {
        let line = raw_line.trim();
        if line.starts_with('[') && line.ends_with(']') {
            in_package = line == "[package]";
            continue;
        }
        if !in_package {
            continue;
        }
        if let Some((key, value)) = line.split_once('=') {
            let key = key.trim();
            let value = value.trim().trim_matches('"');
            match key {
                "name" => name = Some(value.to_string()),
                "published-at" => published_at = Some(value.to_string()),
                _ => {}
            }
        }
    }

    Ok(name.map(|name| (name, published_at)))
}

fn published_dependency_mapping(
    local: &std::path::Path,
) -> Result<Option<(String, MoveAddress)>, MovyError> {
    let Some((name, Some(published_at))) = package_manifest_identity(local)? else {
        return Ok(None);
    };
    Ok(Some((name, MoveAddress::from_str(&published_at)?)))
}

#[derive(Args, Clone, Debug, Serialize, Deserialize)]
pub struct FuzzTargetArgs {
    #[arg(long, value_delimiter = ',', help = "Include specific packages")]
    pub include_packages: Option<Vec<PackageSelector>>,
    #[arg(long, value_delimiter = ',', help = "Include specific modules")]
    pub include_modules: Option<Vec<ModuleSelector>>,
    #[arg(long, value_delimiter = ',', help = "Include specific functions")]
    pub include_functions: Option<Vec<FunctionSelector>>,
    #[arg(long, value_delimiter = ',', help = "Include specific types")]
    pub include_types: Option<Vec<String>>,
    #[arg(long, value_delimiter = ',', help = "Exclude specific packages")]
    pub exclude_packages: Option<Vec<PackageSelector>>,
    #[arg(long, value_delimiter = ',', help = "Exclude specific modules")]
    pub exclude_modules: Option<Vec<ModuleSelector>>,
    #[arg(long, value_delimiter = ',', help = "Exclude specific functions")]
    pub exclude_functions: Option<Vec<FunctionSelector>>,
    #[arg(long, value_delimiter = ',', help = "Exclude specific types")]
    pub exclude_types: Option<Vec<String>>,
    #[arg(long, value_delimiter = ',')]
    pub privilege_functions: Option<Vec<PrivilegeFunctionScoreSelector>>,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub enum PackageRef {
    Address(MoveAddress),
    Named(String),
}

impl PackageRef {
    pub fn resolve(
        &self,
        local_name_map: &BTreeMap<String, MoveAddress>,
    ) -> Result<MoveAddress, MovyError> {
        Ok(match self {
            PackageRef::Address(addr) => *addr,
            PackageRef::Named(name) => local_name_map
                .get(name)
                .copied()
                .ok_or_else(|| eyre!("Unknown package name {}", name))?,
        })
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct ModuleSelector {
    pub package: PackageRef,
    pub module: String,
}

impl std::str::FromStr for ModuleSelector {
    type Err = MovyError;
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let parts = s.split("::").collect_vec();
        if parts.len() != 2 {
            return Err(MovyError::InvalidIdentifier(format!(
                "Invalid module selector string: {}",
                s
            )));
        }
        let package = match MoveAddress::from_str(parts[0]) {
            Ok(addr) => PackageRef::Address(addr),
            Err(_) => PackageRef::Named(parts[0].to_string()),
        };
        Ok(Self {
            package,
            module: parts[1].to_string(),
        })
    }
}

impl ModuleSelector {
    pub fn to_module_id(
        &self,
        local_name_map: &BTreeMap<String, MoveAddress>,
    ) -> Result<MoveModuleId, MovyError> {
        let module_address = self.package.resolve(local_name_map)?;
        Ok(MoveModuleId {
            module_address,
            module_name: self.module.clone(),
        })
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct PackageSelector(pub PackageRef);

impl std::str::FromStr for PackageSelector {
    type Err = MovyError;
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let package = match MoveAddress::from_str(s) {
            Ok(addr) => PackageRef::Address(addr),
            Err(_) => PackageRef::Named(s.to_string()),
        };
        Ok(Self(package))
    }
}

impl PackageSelector {
    pub fn resolve_address(
        &self,
        local_name_map: &BTreeMap<String, MoveAddress>,
    ) -> Result<MoveAddress, MovyError> {
        self.0.resolve(local_name_map)
    }
}

/// A `<pkg_name>:0x<address>` entry for `--deploy-at`, pinning a local package's deployment id.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct DeployAt {
    pub name: String,
    pub address: MoveAddress,
}

impl std::str::FromStr for DeployAt {
    type Err = MovyError;
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let (name, addr) = s.split_once(':').ok_or_else(|| {
            MovyError::InvalidIdentifier(format!(
                "Invalid --deploy-at entry '{s}', expected <pkg_name>:0x<address>"
            ))
        })?;
        let name = name.trim().to_string();
        if name.is_empty() {
            return Err(MovyError::InvalidIdentifier(format!(
                "Empty package name in --deploy-at entry '{s}'"
            )));
        }
        Ok(Self {
            name,
            address: MoveAddress::from_str(addr.trim())?,
        })
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct FunctionSelector {
    pub package: PackageRef,
    pub module: String,
    pub function: String,
}

impl std::str::FromStr for FunctionSelector {
    type Err = MovyError;
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let parts = s.split("::").collect_vec();
        if parts.len() != 3 {
            return Err(MovyError::InvalidIdentifier(format!(
                "Invalid function selector string: {}",
                s
            )));
        }
        let package = match MoveAddress::from_str(parts[0]) {
            Ok(addr) => PackageRef::Address(addr),
            Err(_) => PackageRef::Named(parts[0].to_string()),
        };
        Ok(Self {
            package,
            module: parts[1].to_string(),
            function: parts[2].to_string(),
        })
    }
}

impl FunctionSelector {
    pub fn to_ident(
        &self,
        local_name_map: &BTreeMap<String, MoveAddress>,
    ) -> Result<FunctionIdent, MovyError> {
        let addr = self.package.resolve(local_name_map)?;
        Ok(movy_types::input::FunctionIdent::new(
            &addr,
            &self.module,
            &self.function,
        ))
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct PrivilegeFunctionScoreSelector {
    pub function: FunctionSelector,
    pub score: u64,
}

impl std::str::FromStr for PrivilegeFunctionScoreSelector {
    type Err = MovyError;

    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let st = s.split('/').collect_vec();
        if st.len() != 2 {
            return Err(eyre!("expected usage: hopv4::liquidity::open_position/1000").into());
        }
        let score = u64::from_str(st[1]).map_err(|_| eyre!("can not parse score {}", st[1]))?;
        let function = FunctionSelector::from_str(st[0])?;
        Ok(Self { function, score })
    }
}

impl PrivilegeFunctionScoreSelector {
    pub fn resolve(
        &self,
        local_name_map: &BTreeMap<String, MoveAddress>,
    ) -> Result<FuzzFunctionScore, MovyError> {
        Ok(FuzzFunctionScore {
            function: self.function.to_ident(local_name_map)?,
            score: self.score,
        })
    }
}

pub(crate) struct StandaloneExtraPackage {
    pub root_dir: PathBuf,
}

impl Drop for StandaloneExtraPackage {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.root_dir);
    }
}

fn parse_named_module_addresses(move_src: &str) -> Vec<String> {
    let mut aliases = Vec::new();
    for line in move_src.lines() {
        let trimmed = line.trim();
        if let Some(rest) = trimmed.strip_prefix("module ") {
            if let Some((addr_part, _)) = rest.split_once("::") {
                let alias = addr_part.trim();
                if !alias.is_empty()
                    && !alias.starts_with("0x")
                    && !alias.starts_with("0X")
                    && alias.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
                    && !aliases.iter().any(|a| a == alias)
                {
                    aliases.push(alias.to_string());
                }
            }
        }
    }
    aliases
}

/// Stages `--extra-sources` `.move` files into a temporary standalone Move package so oracle modules
/// (e.g. `shadow_oracle::shadow_oracle_*`) can compile cleanly even when `--locals` is not supplied.
pub(crate) fn stage_standalone_extra_sources_package(
    extra_sources: &[PathBuf],
) -> Result<Option<StandaloneExtraPackage>, MovyError> {
    let mut valid_files = Vec::new();
    for path in extra_sources {
        if path.is_file() {
            valid_files.push(path.clone());
        } else {
            tracing::warn!("Skipping missing --extra-sources file '{}'", path.display());
        }
    }
    if valid_files.is_empty() {
        return Ok(None);
    }

    let nonce = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let root_dir = std::env::temp_dir().join(format!(
        "movy_extra_oracle_{}_{}",
        std::process::id(),
        nonce
    ));
    let sources_dir = root_dir.join("sources");
    fs::create_dir_all(&sources_dir)?;

    let mut addr_aliases = vec!["shadow_extra_oracle".to_string()];
    for (idx, src_path) in valid_files.iter().enumerate() {
        let content = fs::read_to_string(src_path)?;
        for alias in parse_named_module_addresses(&content) {
            if !addr_aliases.contains(&alias) {
                addr_aliases.push(alias);
            }
        }
        let raw_name = src_path
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("oracle.move");
        let sanitized = raw_name.replace("::", "__");
        let file_name = if sanitized.ends_with(".move") {
            format!("{}_{}", idx, sanitized)
        } else {
            format!("{}_{}.move", idx, sanitized)
        };
        fs::write(sources_dir.join(file_name), content)?;
    }

    let mut addr_lines = String::new();
    for alias in &addr_aliases {
        addr_lines.push_str(&format!("{alias} = \"0x0\"\n"));
    }
    let manifest = format!(
        "[package]\nname = \"shadow_extra_oracle\"\nedition = \"2024.beta\"\n\n[dependencies]\n\n[addresses]\n{addr_lines}\n[dev-dependencies]\n\n[dev-addresses]\n"
    );
    fs::write(root_dir.join("Move.toml"), manifest)?;

    Ok(Some(StandaloneExtraPackage { root_dir }))
}

#[cfg(test)]
mod extra_sources_standalone_tests {
    use super::*;

    #[test]
    fn stage_standalone_extra_sources_compiles_shadow_oracle_without_locals() {
        let nonce = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let oracle_file = std::env::temp_dir().join(format!(
            "shadow_oracle_test_{}_{}.move",
            std::process::id(),
            nonce
        ));
        let move_src = "module shadow_oracle::shadow_oracle_unit_test {\n\
            public fun check_positive(v: u64) {\n\
                assert!(v > 0, 914001);\n\
            }\n\
        }\n";
        fs::write(&oracle_file, move_src).expect("write temp oracle file");

        let staged = stage_standalone_extra_sources_package(&[oracle_file.clone()])
            .expect("stage standalone package")
            .expect("staged package present");
        let manifest = fs::read_to_string(staged.root_dir.join("Move.toml")).unwrap();
        assert!(manifest.contains("shadow_oracle = \"0x0\""));

        let compiled = SuiCompiledPackage::build_all_unpublished_from_folder(
            &staged.root_dir,
            true,
            &movy_sui::compile::BuildIsolation::default(),
        );
        let _ = fs::remove_file(&oracle_file);
        assert!(
            compiled.is_ok(),
            "standalone shadow_oracle package must compile offline without --locals: {:?}",
            compiled.err()
        );
    }

    #[test]
    fn stage_standalone_extra_sources_skips_missing_files_safely() {
        let missing = PathBuf::from("/non/existent/shadow_oracle_missing.move");
        let staged = stage_standalone_extra_sources_package(&[missing])
            .expect("missing extra source must not error");
        assert!(staged.is_none());
    }

    /// PKG-161-TRIAGE (comma-form contract): `--extra-sources a,b,c` must parse
    /// into EXACTLY the same three PathBufs as three separate `--extra-sources`
    /// flags. A regression that keeps the comma form as ONE joined "a,b,c" path
    /// would reach the staging/BCS path as a single unreadable file and panic
    /// before the compile — this test pins the documented value_delimiter
    /// contract at the Clap/Resolver boundary.
    #[test]
    fn extra_sources_comma_form_parses_identically_to_separate_flags() {
        use clap::Parser;

        #[derive(Parser)]
        #[command(name = "iso")]
        struct IsoCli {
            #[command(flatten)]
            iso: BuildIsolationArgs,
        }

        let comma = IsoCli::try_parse_from(["iso", "--extra-sources", "a.move,b.move,c.move"])
            .expect("comma-delimited form must parse (documented value_delimiter)");
        let separate = IsoCli::try_parse_from([
            "iso",
            "--extra-sources",
            "a.move",
            "--extra-sources",
            "b.move",
            "--extra-sources",
            "c.move",
        ])
        .expect("separate-flag form must parse");

        assert_eq!(comma.iso.extra_sources, separate.iso.extra_sources);
        assert_eq!(comma.iso.extra_sources.as_ref().map(Vec::len), Some(3));
        // the comma form must NEVER stay a single joined path
        assert!(
            !comma
                .iso
                .extra_sources
                .iter()
                .flatten()
                .any(|p| p.to_string_lossy().contains(',')),
            "comma form leaked a joined path into the resolver: {:?}",
            comma.iso.extra_sources
        );
    }
}
