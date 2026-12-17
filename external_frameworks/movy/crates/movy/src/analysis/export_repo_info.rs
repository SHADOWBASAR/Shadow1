//! `movy analysis export-repo-info` — single-shot repo static
//! analysis dumper for the knowdit audit pipeline.
//!
//! One walk over the Move package produces the [`CallGraph`]
//! (modules / functions / call edges) **and** the
//! [`MovePackageStructure`] (struct definitions + per-function
//! Move metadata). Both land in the project DB via
//! [`RepoDatabase::write_repo_info`], which composes
//! `write_call_graph` + `write_package_structure`. Existing DBs
//! (including SQLite sidecars) are never overwritten by default.
//!
//! Future repo-level static analyses (type graphs, storage flow,
//! …) should grow under this same command rather than spawning
//! more standalone `export-*` subcommands. The audit pipeline
//! caller (knowdit-move) gets one preflight CLI invocation
//! instead of an ordered chain.

use std::path::PathBuf;

use clap::Args;
use knowdit_repo_model::RepoDatabase;
use movy_analysis::export_package_structure::PackageWalk;
use movy_types::error::MovyError;

#[derive(Args, Debug, Clone)]
pub struct ExportRepoInfoArgs {
    /// Move package root containing `Move.toml`.
    #[arg(long, default_value = ".")]
    pub package: PathBuf,

    /// Build the package in test mode before walking. Audit
    /// pipelines typically leave this off; on for self-tests that
    /// want to include `#[test]` functions.
    #[arg(long)]
    pub test_mode: bool,

    /// Project DB URL — typically `sqlite:///abs/path/db.sqlite3?mode=rwc`.
    #[arg(long)]
    pub database_url: String,
}

impl ExportRepoInfoArgs {
    pub async fn run(self) -> Result<(), MovyError> {
        // Preflight before walking/building the package or touching the DB directory.
        reject_existing_sqlite_files(&self.database_url).await?;

        let walk = PackageWalk::from_package_root(&self.package, self.test_mode)?;

        let counts = walk.call_graph.counts();
        let struct_count = walk.structure.structs.len();
        let fn_metadata_count = walk.structure.function_metadata.len();

        if let Some(raw_db_path) = self.database_url.strip_prefix("sqlite://") {
            let clean_path = raw_db_path.split('?').next().unwrap_or(raw_db_path);
            if !clean_path.is_empty() && clean_path != ":memory:" {
                let db_path = std::path::Path::new(clean_path);
                if let Some(parent) = db_path.parent() {
                    let _ = tokio::fs::create_dir_all(parent).await;
                }
            }
        }

        let repo = RepoDatabase::open_url(self.database_url).await?;
        let _ = repo.init_schema().await;
        repo.write_repo_info(&walk.call_graph, &walk.structure)
            .await?;

        println!(
            "Repo info exported: {} module(s), {} function(s), {} call edge(s), \
             {} struct(s), {} function metadata row(s).",
            counts.container_count,
            counts.function_count,
            counts.call_count,
            struct_count,
            fn_metadata_count
        );
        Ok(())
    }
}

async fn reject_existing_sqlite_files(database_url: &str) -> Result<(), MovyError> {
    let Some(raw_db_path) = database_url.strip_prefix("sqlite://") else {
        return Ok(());
    };
    let clean_path = raw_db_path.split('?').next().unwrap_or(raw_db_path);
    if clean_path.is_empty() || clean_path == ":memory:" {
        return Ok(());
    }
    for suffix in ["", "-wal", "-shm"] {
        let path = format!("{clean_path}{suffix}");
        // symlink_metadata also detects dangling symlinks: never treat them as free slots.
        match tokio::fs::symlink_metadata(&path).await {
            Ok(_) => {
                return Err(MovyError::Other(color_eyre::eyre::eyre!(
                    "refusing to overwrite existing SQLite DB or sidecar: {path}"
                )));
            }
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
            Err(error) => return Err(error.into()),
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{collections::BTreeMap, fs, time::SystemTime};

    #[derive(Debug, PartialEq, Eq)]
    struct Snapshot {
        bytes: Vec<u8>,
        sha256: String,
        len: u64,
        modified: SystemTime,
        readonly: bool,
    }

    fn snapshot(path: &std::path::Path) -> Snapshot {
        let bytes = fs::read(path).unwrap();
        let metadata = fs::metadata(path).unwrap();
        let sha256 = hex_sha256(&bytes);
        Snapshot {
            bytes,
            sha256,
            len: metadata.len(),
            modified: metadata.modified().unwrap(),
            readonly: metadata.permissions().readonly(),
        }
    }

    fn hex_sha256(bytes: &[u8]) -> String {
        openssl::sha::sha256(bytes)
            .iter()
            .map(|byte| format!("{byte:02x}"))
            .collect()
    }

    #[tokio::test]
    async fn existing_db_or_each_sidecar_fails_before_package_walk_and_preserves_neighbors() {
        for blocker in ["", "-wal", "-shm"] {
            let temp = std::env::temp_dir().join(format!(
                "movy-export-guard-{}-{}-{}",
                std::process::id(),
                blocker.trim_start_matches('-'),
                SystemTime::now()
                    .duration_since(SystemTime::UNIX_EPOCH)
                    .unwrap()
                    .as_nanos()
            ));
            fs::create_dir(&temp).unwrap();
            let db = temp.join("repo_info.sqlite3");
            let neighbor = temp.join("neighbor.txt");
            let blocked = temp.join(format!("repo_info.sqlite3{blocker}"));
            fs::write(&neighbor, b"neighbor sentinel: keep intact").unwrap();
            fs::write(&blocked, b"sqlite sentinel: keep intact").unwrap();
            let before: BTreeMap<_, _> = fs::read_dir(&temp)
                .unwrap()
                .map(|entry| {
                    let path = entry.unwrap().path();
                    (path.file_name().unwrap().to_owned(), snapshot(&path))
                })
                .collect();

            let args = ExportRepoInfoArgs {
                package: temp.join("missing-package"),
                test_mode: false,
                database_url: format!("sqlite://{}?mode=rwc", db.display()),
            };
            let error = args
                .run()
                .await
                .expect_err("existing SQLite file must reject");
            assert!(
                error.to_string().contains("refusing to overwrite"),
                "{error}"
            );
            assert!(error
                .to_string()
                .contains(&format!("repo_info.sqlite3{blocker}")));

            let after: BTreeMap<_, _> = fs::read_dir(&temp)
                .unwrap()
                .map(|entry| {
                    let path = entry.unwrap().path();
                    (path.file_name().unwrap().to_owned(), snapshot(&path))
                })
                .collect();
            assert_eq!(before, after, "blocker {blocker:?} changed a file");
            assert_eq!(before.len(), 2, "blocker {blocker:?} created a file");
            fs::remove_dir_all(&temp).unwrap();
        }
    }
}
