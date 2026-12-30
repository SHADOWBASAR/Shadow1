use std::{collections::BTreeSet, path::PathBuf, str::FromStr};

use clap::Args;
use color_eyre::eyre::eyre;
use movy_fuzz::utils::{SuperRand, random_seed};
use movy_replay::{db::ObjectStoreMintObject, env::SuiTestingEnv, exec::very_big_gas};
use movy_static_analysis::sui as static_sui;
use movy_sui::{
    compile::resolve_local_dependency_paths,
    database::{cache::CachedStore, graphql::GraphQlDatabase},
    rpc::{graphql::GraphQlClient, grpc::SuiGrpcArg},
};
use movy_types::{
    error::MovyError,
    input::{MoveAddress, MoveTypeTag},
    object::MoveOwner,
};
use sui_types::base_types::ObjectID;

use crate::sui::env::{
    DeployResult, SuiTargetArgs, ensure_static_analysis_transitive_closure,
    hydrate_packages_and_linkage_from_grpc_refresh, package_manifest_and_lock_published_ids,
};

#[derive(Args)]
pub struct SuiStaticAnalysisArgs {
    #[arg(
        short,
        long,
        help = "deployer to use",
        default_value = "0xb64151ee0dd0f7bab72df320c5f8e0c4b784958e7411a6c37d352fe9e176092f"
    )]
    pub deployer: MoveAddress,
    #[arg(
        short,
        long,
        help = "rpc to use (priority: --rpc > MOVY_PUBLIC_SUI_RPC_URL > public mainnet gRPC default). Public hydration / read / static / export path; never a local fork.",
        env = "MOVY_PUBLIC_SUI_RPC_URL",
        default_value = "https://fullnode.mainnet.sui.io"
    )]
    pub rpc: SuiGrpcArg,
    #[arg(short, long, help = "checkpoint to fork")]
    pub checkpoint: Option<u64>,
    #[arg(short, long, help = "write findings to this folder")]
    pub output: Option<PathBuf>,
    #[clap(flatten)]
    pub target: SuiTargetArgs,
}

fn static_analysis_system_package_ids() -> Vec<ObjectID> {
    ["0x1", "0x2", "0x3"]
        .into_iter()
        .filter_map(|sys| MoveAddress::from_str(sys).ok().map(ObjectID::from))
        .collect()
}

pub(crate) fn collect_static_analysis_grpc_ids(target: &SuiTargetArgs) -> Vec<ObjectID> {
    let mut ids = BTreeSet::new();
    for sys_id in static_analysis_system_package_ids() {
        ids.insert(sys_id);
    }
    for addr in target
        .onchains
        .iter()
        .flatten()
        .chain(target.objects.iter().flatten())
        .chain(target.histories.iter().flatten())
    {
        ids.insert(ObjectID::from(*addr));
    }
    for entry in target.deploy_at.iter().flatten() {
        ids.insert(ObjectID::from(entry.address));
    }
    if let Some(locals) = target.locals.as_deref() {
        let local_paths =
            resolve_local_dependency_paths(locals, true).unwrap_or_else(|_| locals.to_vec());
        for path in local_paths {
            for pub_id in package_manifest_and_lock_published_ids(&path) {
                ids.insert(pub_id);
            }
        }
    }
    ids.into_iter().filter(|id| *id != ObjectID::ZERO).collect()
}

impl SuiStaticAnalysisArgs {
    pub async fn run(self) -> Result<(), MovyError> {
        let mut rand = SuperRand::new(random_seed());
        let graphql = GraphQlClient::new_mystens();
        let grpc_client = match self.rpc.grpc().await {
            Ok(client) => Some(client),
            Err(err) => {
                tracing::warn!(
                    "gRPC unavailable for static analysis ({}); falling back to GraphQL/local sources",
                    err
                );
                None
            }
        };

        let (checkpoint, epoch, epoch_ms) = match graphql.query_checkpoint(self.checkpoint).await {
            Ok(Some((_ckpt_contents, ckpt_summary))) => (
                ckpt_summary.sequence_number,
                ckpt_summary.epoch,
                ckpt_summary.timestamp_ms,
            ),
            Ok(None) | Err(_) if self.checkpoint.is_some() => {
                let ckpt = self.checkpoint.unwrap();
                tracing::warn!(
                    "GraphQL checkpoint metadata unavailable for {}; continuing static analysis with gRPC/local fallback",
                    ckpt
                );
                (ckpt, 0, 0)
            }
            Ok(None) => {
                return Err(eyre!("no ckpt {:?} from grahql", self.checkpoint).into());
            }
            Err(err) => return Err(err),
        };

        let graphql_db = GraphQlDatabase::new_client(graphql.clone(), checkpoint);
        let env = CachedStore::new(graphql_db.clone());
        let gas_id = ObjectID::random_from_rng(&mut rand);
        env.mint_coin_id(
            MoveTypeTag::from_str("0x2::sui::SUI").unwrap(),
            MoveOwner::AddressOwner(self.deployer),
            gas_id.into(),
            very_big_gas(),
        )?;
        let testing_env = SuiTestingEnv::new(env.wrapped());
        // Install bundled std/movy first as offline baseline, then refresh 0x1/0x2/0x3/0x6
        // plus target/dependency closures from live gRPC so newer mainnet std modules are preserved.
        testing_env.mock_testing_std()?;
        testing_env.install_movy()?;
        if let Some(client) = &grpc_client {
            let grpc_ids = collect_static_analysis_grpc_ids(&self.target);
            let sys_refresh_ids = static_analysis_system_package_ids();
            let hydration = hydrate_packages_and_linkage_from_grpc_refresh(
                client,
                &grpc_ids,
                &sys_refresh_ids,
                testing_env.inner(),
            )
            .await;
            tracing::info!(
                "Static analysis pre-hydrated {} objects/packages from gRPC (with runtime/linkage aliases)",
                hydration.committed
            );
            if !hydration.is_complete() {
                tracing::warn!(
                    "Static analysis preliminary gRPC closure incomplete: {hydration:?}; checking deployed target closure before analysis"
                );
            }
        }

        let DeployResult {
            target_packages_deployed: target_packages,
            ..
        } = self
            .target
            .build_env_for_static_analysis(
                &testing_env,
                checkpoint,
                epoch,
                epoch_ms,
                self.deployer,
                self.deployer,
                gas_id.into(),
                &graphql_db,
                grpc_client.as_ref(),
                None,
            )
            .await?;

        let closure = ensure_static_analysis_transitive_closure(
            &testing_env,
            &target_packages,
            &graphql_db,
            grpc_client.as_ref(),
        )
        .await;
        if !closure.is_complete() {
            return Err(eyre!(
                "Static analysis transitive package closure incomplete before run_all: {closure:?}"
            )
            .into());
        }

        let reports = static_sui::run_all(&testing_env, &target_packages).await?;

        if let Some(output) = self.output {
            tokio::fs::create_dir_all(&output).await?;
            let analysis_path = output.join("static_analysis.json");
            let payload = serde_json::to_vec_pretty(&reports)?;
            tokio::fs::write(&analysis_path, payload).await?;
            println!(
                "Static analysis finished with {} findings -> {}",
                reports.len(),
                analysis_path.display()
            );
        } else if reports.is_empty() {
            println!("No findings from static analysis.");
        } else {
            for finding in &reports {
                println!("{finding}");
            }
        }

        Ok(())
    }
}

#[cfg(test)]
mod static_analysis_fallback_tests {
    use std::time::{SystemTime, UNIX_EPOCH};

    use movy_replay::db::ObjectStoreInfo;
    use movy_sui::{compile::mock_module_address, database::empty::EmptyStore};
    use sui_types::storage::ObjectStore;

    use super::*;
    use crate::sui::env::{BuildIsolationArgs, commit_compiled_package_object_for_static_analysis};

    #[test]
    fn collect_static_analysis_grpc_ids_extracts_published_at_from_move_toml() {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let pkg_dir = std::env::temp_dir().join(format!(
            "movy_static_analysis_ids_{}_{}",
            std::process::id(),
            nanos
        ));
        std::fs::create_dir_all(pkg_dir.join("sources")).expect("create temp pkg");
        let deepbook_v3 = "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809";
        let manifest = format!(
            "[package]\nname = \"deepbook\"\nedition = \"2024.beta\"\npublished-at = \"{deepbook_v3}\"\n"
        );
        std::fs::write(pkg_dir.join("Move.toml"), manifest).expect("write Move.toml");

        let target = SuiTargetArgs {
            onchains: None,
            histories: None,
            objects: None,
            locals: Some(vec![pkg_dir.clone()]),
            onchain_fallback: false,
            trace_movy_init: false,
            deploy_at: None,
            unpublished_dependencies: false,
            disable_dependency_checks: false,
            isolation: BuildIsolationArgs::default(),
        };
        let ids = collect_static_analysis_grpc_ids(&target);
        let expected_deepbook = ObjectID::from(MoveAddress::from_str(deepbook_v3).unwrap());
        let expected_sui_framework = ObjectID::from(MoveAddress::from_str("0x2").unwrap());
        assert!(ids.contains(&expected_deepbook));
        assert!(ids.contains(&expected_sui_framework));

        let _ = std::fs::remove_dir_all(&pkg_dir);
    }

    #[tokio::test]
    async fn direct_bytecode_commit_enables_static_analysis_without_vm_deploy() {
        let env = CachedStore::new(EmptyStore);
        let testing_env = SuiTestingEnv::new(env.wrapped());
        testing_env.mock_testing_std().expect("install std");

        let mut compiled = movy_sui_stds::movy();
        for m in compiled.modules_mut().iter_mut() {
            mock_module_address(ObjectID::ZERO, m);
        }
        let target_addr = MoveAddress::from_str(
            "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
        )
        .unwrap();

        let (committed_addr, _abi, _names) = commit_compiled_package_object_for_static_analysis(
            testing_env.inner(),
            compiled,
            Some(target_addr),
        )
        .expect("commit compiled bytecode for static analysis");

        assert_eq!(committed_addr, target_addr);
        assert!(
            testing_env
                .inner()
                .get_object(&ObjectID::from(target_addr))
                .is_some()
        );
        assert!(
            testing_env
                .inner()
                .get_package_info(target_addr)
                .unwrap()
                .is_some()
        );

        let reports = static_sui::run_all(&testing_env, &vec![target_addr])
            .await
            .expect("static analysis should run cleanly without deploy_contract");
        let _ = reports.len();
    }

    #[tokio::test]
    async fn transitive_closure_aliases_upgraded_package_to_runtime_original_id() {
        use movy_sui::database::cache::ObjectSuiStoreCommit;
        use sui_types::{
            base_types::SequenceNumber,
            digests::TransactionDigest,
            move_package::MovePackage,
            object::{Data, Object},
        };

        let env = CachedStore::new(EmptyStore);
        let testing_env = SuiTestingEnv::new(env.wrapped());
        testing_env.mock_testing_std().expect("install std");

        let runtime_orig_addr = MoveAddress::from_str(
            "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
        )
        .unwrap();
        let upgraded_storage_addr = MoveAddress::from_str(
            "0xf47329f4344f3bf0f8e436e2f7b485466cff300f12a166563995d3888c296a94",
        )
        .unwrap();

        let mut compiled = movy_sui_stds::movy();
        let target_orig_oid = ObjectID::from(runtime_orig_addr);
        for m in compiled.modules_mut().iter_mut() {
            mock_module_address(target_orig_oid, m);
        }
        let (modules, raw_deps) = compiled.into_deployment();
        let system_pkg = MovePackage::new_system(SequenceNumber::from_u64(3), &modules, raw_deps);
        let upgraded_pkg = MovePackage::new(
            ObjectID::from(upgraded_storage_addr),
            SequenceNumber::from_u64(3),
            system_pkg.serialized_module_map().clone(),
            u64::MAX,
            system_pkg.type_origin_table().clone(),
            system_pkg.linkage_table().clone(),
        )
        .expect("build upgraded package object");
        testing_env
            .inner()
            .commit_single_object(Object::new_package_from_data(
                Data::Package(upgraded_pkg),
                TransactionDigest::genesis_marker(),
            ))
            .expect("commit upgraded package");

        assert!(
            testing_env.inner().get_object(&target_orig_oid).is_none(),
            "runtime original ID must initially be absent before closure aliasing"
        );

        let graphql_db = GraphQlDatabase::new_client(GraphQlClient::new_mystens(), 1);
        let closure = ensure_static_analysis_transitive_closure(
            &testing_env,
            &[upgraded_storage_addr],
            &graphql_db,
            None,
        )
        .await;
        assert!(closure.is_complete(), "{closure:?}");

        assert!(
            testing_env.inner().get_object(&target_orig_oid).is_some(),
            "runtime original ID must be aliased from upgraded package"
        );
        let reports = static_sui::run_all(&testing_env, &vec![upgraded_storage_addr])
            .await
            .expect(
                "static analysis should resolve upgraded package and runtime original ID cleanly",
            );
        let _ = reports.len();
    }

    #[tokio::test]
    async fn missing_transitive_dependency_is_reported_before_run_all() {
        use movy_sui::database::cache::ObjectSuiStoreCommit;
        use sui_types::{
            base_types::SequenceNumber,
            digests::TransactionDigest,
            move_package::{MovePackage, UpgradeInfo},
            object::{Data, Object},
        };

        let env = CachedStore::new(EmptyStore);
        let testing_env = SuiTestingEnv::new(env.wrapped());
        testing_env.mock_testing_std().expect("install std");
        let missing = ObjectID::from(
            MoveAddress::from_str(
                "0xe47329f4344f3bf0f8e436e2f7b485466cff300f12a166563995d3888c296a94",
            )
            .unwrap(),
        );
        let root = MoveAddress::from_str(
            "0xd47329f4344f3bf0f8e436e2f7b485466cff300f12a166563995d3888c296a94",
        )
        .unwrap();
        let mut compiled = movy_sui_stds::movy();
        for module in compiled.modules_mut().iter_mut() {
            mock_module_address(ObjectID::from(root), module);
        }
        let (modules, raw_deps) = compiled.into_deployment();
        let pkg = MovePackage::new_system(SequenceNumber::from_u64(3), &modules, raw_deps);
        let mut linkage = pkg.linkage_table().clone();
        linkage.insert(
            missing,
            UpgradeInfo {
                upgraded_id: missing,
                upgraded_version: SequenceNumber::from_u64(1),
            },
        );
        let root_pkg = MovePackage::new(
            ObjectID::from(root),
            SequenceNumber::from_u64(3),
            pkg.serialized_module_map().clone(),
            u64::MAX,
            pkg.type_origin_table().clone(),
            linkage,
        )
        .expect("package with missing dependency");
        testing_env
            .inner()
            .commit_single_object(Object::new_package_from_data(
                Data::Package(root_pkg),
                TransactionDigest::genesis_marker(),
            ))
            .expect("commit root");
        let graphql_db = GraphQlDatabase::new_client(GraphQlClient::new_mystens(), 1);
        let report =
            ensure_static_analysis_transitive_closure(&testing_env, &[root], &graphql_db, None)
                .await;
        assert!(!report.is_complete(), "missing dependency must fail closed");
        assert!(report.unresolved_packages.contains(&missing), "{report:?}");
    }
}
