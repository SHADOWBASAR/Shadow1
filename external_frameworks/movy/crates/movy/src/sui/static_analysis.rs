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
    DeployResult, SuiTargetArgs, hydrate_packages_and_linkage_from_grpc,
    package_manifest_published_at,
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
        help = "rpc to use",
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

pub(crate) fn collect_static_analysis_grpc_ids(target: &SuiTargetArgs) -> Vec<ObjectID> {
    let mut ids = BTreeSet::new();
    for sys in ["0x1", "0x2", "0x3", "0x6"] {
        if let Ok(addr) = MoveAddress::from_str(sys) {
            ids.insert(ObjectID::from(addr));
        }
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
            if let Ok(Some((_, Some(published_addr)))) = package_manifest_published_at(&path) {
                ids.insert(ObjectID::from(published_addr));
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
        if let Some(client) = &grpc_client {
            let grpc_ids = collect_static_analysis_grpc_ids(&self.target);
            let hydrated = hydrate_packages_and_linkage_from_grpc(client, &grpc_ids, &env).await;
            tracing::info!(
                "Static analysis pre-hydrated {} objects/packages from gRPC",
                hydrated
            );
        }

        let gas_id = ObjectID::random_from_rng(&mut rand);
        env.mint_coin_id(
            MoveTypeTag::from_str("0x2::sui::SUI").unwrap(),
            MoveOwner::AddressOwner(self.deployer),
            gas_id.into(),
            very_big_gas(),
        )?;
        let testing_env = SuiTestingEnv::new(env.wrapped());
        testing_env.mock_testing_std()?;
        testing_env.install_movy()?;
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

        let reports = static_sui::run_all(&testing_env, &target_packages).await?;

        if let Some(output) = self.output {
            std::fs::create_dir_all(&output)?;
            let analysis_path = output.join("static_analysis.json");
            let fp = std::fs::File::create(&analysis_path)?;
            serde_json::to_writer_pretty(fp, &reports)?;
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
        let expected_clock = ObjectID::from(MoveAddress::from_str("0x6").unwrap());
        assert!(ids.contains(&expected_deepbook));
        assert!(ids.contains(&expected_clock));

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
}
