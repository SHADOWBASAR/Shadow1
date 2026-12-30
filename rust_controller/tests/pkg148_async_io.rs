//! PKG-148 regression tests: async IO hygiene of the `rust_controller` daemon path probes.
//!
//! Contract: the blocking companion-spec/prover path probes previously executed directly
//! inside `async fn main` (Move.toml manifest probes, on-disk companion spec discovery,
//! dynamic companion spec package generation + target-bound classification, target
//! package resolution, gate registry reads, worker/PTB/crash discovery scans) now run on
//! the blocking pool (`tokio::task::spawn_blocking`) or through `tokio::fs`
//! (`try_exists` / `metadata`). This suite pins the relocation contract:
//!
//! 1. probe results on the blocking pool are identical to the previous synchronous
//!    probes (identical paths, labels, markers and discovery lists), and
//! 2. the `tokio::fs` probes keep exactly `Path::exists()` / `Path::is_file()` /
//!    `Path::is_dir()` semantics (`false` on any error, no fabricated presence).
//!
//! No oracle, verdict, lint-evidence, prover-discovery or truncation logic changes
//! (PKG-147 behavior stays pinned by `pkg147_lint_prover.rs` /
//! `pkg147_parallax_timeout.rs`); no VM/DB/service is mutated; temp fixtures only.

use std::path::{Path, PathBuf};
use std::sync::{Mutex, MutexGuard};

use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

static ENV_LOCK: Mutex<()> = Mutex::new(());

/// Scoped env-var override holding the process-wide ENV_LOCK so parallel tests inside
/// this test binary never observe another test's isolation roots.
struct ScopedEnv {
    prev: Vec<(&'static str, Option<std::ffi::OsString>)>,
    _guard: MutexGuard<'static, ()>,
}

fn set_env_vars_scoped(pairs: &[(&'static str, Option<&str>)]) -> ScopedEnv {
    let guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let prev: Vec<(&'static str, Option<std::ffi::OsString>)> = pairs
        .iter()
        .map(|(k, _)| (*k, std::env::var_os(k)))
        .collect();
    for (k, v) in pairs {
        match v {
            Some(val) => std::env::set_var(k, val),
            None => std::env::remove_var(k),
        }
    }
    ScopedEnv {
        prev,
        _guard: guard,
    }
}

impl Drop for ScopedEnv {
    fn drop(&mut self) {
        for (k, old) in &self.prev {
            match old {
                Some(val) => std::env::set_var(k, val),
                None => std::env::remove_var(k),
            }
        }
    }
}

fn unique_temp_dir(tag: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "pkg148_{}_{}_{}",
        tag,
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_millis())
            .unwrap_or(0)
    ));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create pkg148 temp dir");
    dir
}

fn write_move_pkg(dir: &Path, name: &str) {
    std::fs::create_dir_all(dir.join("sources")).expect("create package sources dir");
    std::fs::write(
        dir.join("Move.toml"),
        format!("[package]\nname = \"{name}\"\nversion = \"0.1.0\"\nedition = \"2024.beta\"\n"),
    )
    .expect("write Move.toml");
}

#[tokio::test]
async fn pkg148_blocking_pool_companion_spec_discovery_matches_sync_probe() {
    let tmp = unique_temp_dir("discovery");
    // Non-cetus/non-navi/non-mock names: no default deployment path can match, so the
    // probe result depends only on the sister `<target>_specs` package next to the target.
    let pkg = tmp.join("deployed").join("my_proto");
    let sister = tmp.join("deployed").join("my_proto_specs");
    write_move_pkg(&pkg, "my_proto");
    write_move_pkg(&sister, "my_proto_specs");

    let probe_pkg = pkg.clone();
    let blocking = tokio::task::spawn_blocking(move || {
        VmExecutionBridge::resolve_disk_companion_spec_dir(&probe_pkg, "my_proto", "my_proto")
    })
    .await
    .expect("blocking-pool companion discovery must not panic");
    let direct = VmExecutionBridge::resolve_disk_companion_spec_dir(&pkg, "my_proto", "my_proto");
    assert_eq!(
        blocking, direct,
        "the relocated blocking-pool probe must equal the previous synchronous probe"
    );
    assert_eq!(
        blocking.as_deref(),
        Some(sister.as_path()),
        "the on-disk sister companion package must be discovered exactly as before"
    );

    let orphan = tmp.join("deployed").join("orphan_proto");
    write_move_pkg(&orphan, "orphan_proto");
    let orphan_probe = orphan.clone();
    let orphan_blocking = tokio::task::spawn_blocking(move || {
        VmExecutionBridge::resolve_disk_companion_spec_dir(
            &orphan_probe,
            "orphan_proto",
            "orphan_proto",
        )
    })
    .await
    .expect("blocking-pool companion discovery must not panic");
    assert_eq!(
        orphan_blocking,
        VmExecutionBridge::resolve_disk_companion_spec_dir(&orphan, "orphan_proto", "orphan_proto")
    );
    assert_eq!(
        orphan_blocking, None,
        "a target without any companion package must stay unresolved (no silent fallback)"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[tokio::test]
async fn pkg148_blocking_pool_target_bound_generation_matches_sync_classification() {
    let tmp = unique_temp_dir("target_bound");
    let data_root = tmp.join("data_root");
    let move_targets = tmp.join("move_targets");
    std::fs::create_dir_all(&data_root).expect("create isolated data root");
    std::fs::create_dir_all(&move_targets).expect("create isolated move_targets root");
    let _env = set_env_vars_scoped(&[
        ("SHADOW_DATA_ROOT", Some(data_root.to_str().unwrap())),
        (
            "SHADOW_MOVE_TARGETS_DIR",
            Some(move_targets.to_str().unwrap()),
        ),
        ("SHADOW_IPC_ROOT", Some(tmp.join("ipc").to_str().unwrap())),
    ]);

    let pkg = tmp.join("deployed").join("x_oracle");
    write_move_pkg(&pkg, "x_oracle");
    std::fs::write(
        pkg.join("sources/oracle.move"),
        "module x_oracle::oracle {\n    public fun update_price(clock_ms: u64, publish_ms: u64): u64 {\n        clock_ms\n    }\n}\n",
    )
    .expect("write target Move source");

    // Exactly the relocated main.rs flow: dynamic companion generation on the blocking pool.
    let gen_pkg = pkg.clone();
    let spec_dir = tokio::task::spawn_blocking(move || {
        VmExecutionBridge::generate_dynamic_companion_spec_package(
            &gen_pkg,
            "x_oracle",
            "oracle",
            "update_price",
            "ORACLE_FRESH_001",
            "pyth oracle lag",
        )
    })
    .await
    .expect("blocking-pool companion generation must not panic")
    .expect("dynamic companion spec package generation should succeed");
    assert!(
        spec_dir.join("Move.toml").is_file(),
        "the generated companion package must contain a Move.toml"
    );

    // And the relocated post-run classification: target-bound check on the blocking pool.
    let bound_dir = spec_dir.clone();
    let blocking_bound = tokio::task::spawn_blocking(move || {
        VmExecutionBridge::companion_spec_is_target_bound(&bound_dir)
    })
    .await
    .expect("blocking-pool target-bound classification must not panic");
    let direct_bound = VmExecutionBridge::companion_spec_is_target_bound(&spec_dir);
    assert_eq!(
        blocking_bound, direct_bound,
        "the relocated target-bound check must equal the previous synchronous check"
    );
    assert!(
        direct_bound,
        "a real target source + function signature must keep yielding [TARGET_BOUND_COMPANION_SPEC]"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[tokio::test]
async fn pkg148_tokio_fs_probes_keep_exact_std_path_semantics() {
    let tmp = unique_temp_dir("semantics");
    let file = tmp.join("probe.bin");
    std::fs::write(&file, b"pkg148").expect("write probe file");
    let dir = tmp.join("subdir");
    std::fs::create_dir_all(&dir).expect("create probe dir");
    let missing = tmp.join("does_not_exist.move");

    // `path_is_file_async` must mirror `Path::is_file()` exactly.
    assert_eq!(
        VmExecutionBridge::path_is_file_async(&file).await,
        file.is_file()
    );
    assert!(VmExecutionBridge::path_is_file_async(&file).await);
    assert_eq!(
        VmExecutionBridge::path_is_file_async(&dir).await,
        dir.is_file()
    );
    assert!(!VmExecutionBridge::path_is_file_async(&dir).await);
    assert_eq!(
        VmExecutionBridge::path_is_file_async(&missing).await,
        missing.is_file()
    );
    assert!(!VmExecutionBridge::path_is_file_async(&missing).await);

    // `path_is_dir_async` must mirror `Path::is_dir()` exactly.
    assert_eq!(
        VmExecutionBridge::path_is_dir_async(&dir).await,
        dir.is_dir()
    );
    assert!(VmExecutionBridge::path_is_dir_async(&dir).await);
    assert_eq!(
        VmExecutionBridge::path_is_dir_async(&file).await,
        file.is_dir()
    );
    assert!(!VmExecutionBridge::path_is_dir_async(&file).await);
    assert_eq!(
        VmExecutionBridge::path_is_dir_async(&missing).await,
        missing.is_dir()
    );
    assert!(!VmExecutionBridge::path_is_dir_async(&missing).await);

    // `tokio::fs::try_exists(..).unwrap_or(false)` must mirror `Path::exists()`.
    for p in [&file, &dir, &missing] {
        let tokio_exists = tokio::fs::try_exists(p).await.unwrap_or(false);
        assert_eq!(
            tokio_exists,
            p.exists(),
            "try_exists must mirror Path::exists for {}",
            p.display()
        );
    }

    let _ = std::fs::remove_dir_all(&tmp);
}

#[tokio::test]
async fn pkg148_blocking_pool_move_toml_label_read_matches_sync_read() {
    let tmp = unique_temp_dir("label");
    let pkg = tmp.join("label_proto");
    write_move_pkg(&pkg, "label_proto");

    let label_pkg = pkg.clone();
    let blocking = tokio::task::spawn_blocking(move || {
        VmExecutionBridge::read_move_toml_package_name(&label_pkg)
    })
    .await
    .expect("blocking-pool Move.toml label read must not panic");
    assert_eq!(
        blocking,
        VmExecutionBridge::read_move_toml_package_name(&pkg),
        "the relocated label read must equal the previous synchronous read"
    );
    assert_eq!(blocking.as_deref(), Some("label_proto"));

    let unlabeled = tmp.join("no_manifest");
    std::fs::create_dir_all(&unlabeled).expect("create dir without Move.toml");
    let unlabeled_probe = unlabeled.clone();
    let blocking_none = tokio::task::spawn_blocking(move || {
        VmExecutionBridge::read_move_toml_package_name(&unlabeled_probe)
    })
    .await
    .expect("blocking-pool Move.toml label read must not panic");
    assert_eq!(
        blocking_none,
        VmExecutionBridge::read_move_toml_package_name(&unlabeled)
    );
    assert_eq!(blocking_none, None);

    let _ = std::fs::remove_dir_all(&tmp);
}

#[tokio::test]
async fn pkg148_blocking_pool_subpackage_discovery_matches_sync_scan() {
    let tmp = unique_temp_dir("subpackages");
    // Multi-package root: two real sub-packages plus a decoy with a Move.toml but no sources.
    for name in ["alpha_pkg", "beta_pkg"] {
        write_move_pkg(&tmp.join(name), name);
    }
    std::fs::create_dir_all(tmp.join("decoy")).expect("create decoy dir");
    std::fs::write(
        tmp.join("decoy").join("Move.toml"),
        "[package]\nname = \"decoy\"\n",
    )
    .expect("write decoy Move.toml");

    let scan_root = tmp.clone();
    let blocking = tokio::task::spawn_blocking(move || {
        VmExecutionBridge::discover_subpackages_with_move_toml(&scan_root)
    })
    .await
    .expect("blocking-pool subpackage discovery must not panic");
    let direct = VmExecutionBridge::discover_subpackages_with_move_toml(&tmp);
    assert_eq!(
        blocking, direct,
        "the relocated prover subpackage scan must equal the synchronous scan"
    );
    assert_eq!(
        blocking.len(),
        2,
        "both real sub-packages must be found: {blocking:?}"
    );
    assert!(blocking.contains(&tmp.join("alpha_pkg")));
    assert!(blocking.contains(&tmp.join("beta_pkg")));
    assert!(
        !blocking.contains(&tmp.join("decoy")),
        "a Move.toml without sources/ is not a package and must stay excluded"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn pkg148_parallel_tree_trace_harvest_publishes_only_complete_archives() {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::{Arc, Barrier};

    let tmp = unique_temp_dir("parallel_tree_trace_harvest");
    let trace_dir = tmp.join("tree_traces");
    let archive_dir = tmp.join("archived_tree_traces");
    std::fs::create_dir_all(&trace_dir).expect("create tree trace fixture dir");

    // A large, valid crash snapshot makes destructive truncate+write windows observable
    // to a concurrent archive reader without relying on a scheduler-specific sleep.
    let raw = serde_json::json!({
        "target": "race_target",
        "cycle": 7,
        "timestamp": 1,
        "checkpoint": 339738000,
        "trigger": "new_crash",
        "status": "MoveAbort",
        "error_trace": "x".repeat(2 * 1024 * 1024),
        "failure_views_compact": "pool::swap",
        "sequence": "MoveCall(0x1eab::pool::swap)"
    })
    .to_string();
    std::fs::write(trace_dir.join("race_target_7.tree.json"), &raw)
        .expect("write crash tree trace fixture");
    let expected_ptb =
        shadow_rust_controller::parallax_fork::ParallaxForkRunner::extract_movy_crash_ptb_bcs(&raw)
            .expect("crash fixture must contain a concrete replay candidate");
    assert!(!expected_ptb.is_empty());

    let expected = Arc::new(raw);
    let archive_path = archive_dir.join("race_target_7.tree.json");
    let start = Arc::new(Barrier::new(5));
    let stop = Arc::new(AtomicBool::new(false));

    let reader = {
        let start = Arc::clone(&start);
        let stop = Arc::clone(&stop);
        let expected = Arc::clone(&expected);
        let archive_path = archive_path.clone();
        std::thread::spawn(move || {
            let mut seen_archive = false;
            start.wait();
            while !stop.load(Ordering::SeqCst) {
                match std::fs::read(&archive_path) {
                    Ok(observed) => {
                        seen_archive = true;
                        assert!(
                            observed == expected.as_bytes(),
                            "concurrent reader observed a partial/stale archive: got {} bytes, expected {}",
                            observed.len(),
                            expected.len()
                        );
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound && !seen_archive => {}
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                        panic!("published archive disappeared during concurrent harvest")
                    }
                    Err(e) => panic!("concurrent archive read failed: {e}"),
                }
            }
        })
    };

    let mut writers = Vec::new();
    for _ in 0..4 {
        let start = Arc::clone(&start);
        let trace_dir = trace_dir.clone();
        let archive_dir = archive_dir.clone();
        let expected_ptb = expected_ptb.clone();
        writers.push(std::thread::spawn(move || {
            start.wait();
            for _ in 0..24 {
                let harvested = VmExecutionBridge::harvest_and_archive_movy_tree_traces_in_dirs(
                    "race_target",
                    &trace_dir,
                    &archive_dir,
                );
                assert_eq!(harvested.len(), 1, "parallel harvest lost the crash trace");
                assert_eq!(
                    harvested[0].get("cycle").and_then(|v| v.as_u64()),
                    Some(7),
                    "parallel harvest returned an incomplete trace"
                );
                let harvested_raw =
                    serde_json::to_string(&harvested[0]).expect("serialize harvested trace");
                let candidate = shadow_rust_controller::parallax_fork::ParallaxForkRunner::extract_movy_crash_ptb_bcs(
                    &harvested_raw,
                )
                .expect("parallel harvest lost the concrete replay candidate");
                assert_eq!(candidate, expected_ptb);
            }
        }));
    }

    let writer_results: Vec<_> = writers.into_iter().map(|writer| writer.join()).collect();
    stop.store(true, Ordering::SeqCst);
    let reader_result = reader.join();
    for result in writer_results {
        result.expect("parallel harvest writer must not panic");
    }
    reader_result.expect("archive reader observed a non-atomic publication");

    let archived = std::fs::read(&archive_path).expect("final archived crash trace must exist");
    assert!(
        archived == expected.as_bytes(),
        "final archive is incomplete: got {} bytes, expected {}",
        archived.len(),
        expected.len()
    );
    let archive_entries = std::fs::read_dir(&archive_dir)
        .expect("read final archive dir")
        .count();
    assert_eq!(
        archive_entries, 1,
        "temporary archive files must be cleaned up"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn pkg148_concurrent_tree_trace_harvest_matches_sequential_on_same_trace_set() {
    use std::collections::{BTreeMap, BTreeSet};
    use std::sync::{Arc, Barrier};

    fn snapshot(dir: &Path) -> BTreeMap<String, Vec<u8>> {
        std::fs::read_dir(dir)
            .expect("read harvest snapshot directory")
            .map(|entry| {
                let path = entry.expect("read harvest snapshot entry").path();
                let name = path
                    .file_name()
                    .and_then(|name| name.to_str())
                    .expect("UTF-8 harvest snapshot filename")
                    .to_string();
                let bytes = std::fs::read(&path).expect("read harvest snapshot file");
                (name, bytes)
            })
            .collect()
    }

    let tmp = unique_temp_dir("concurrent_vs_sequential_tree_trace_harvest");
    let trace_dir = tmp.join("tree_traces");
    let concurrent_archive = tmp.join("concurrent_archive");
    let sequential_archive = tmp.join("sequential_archive");
    std::fs::create_dir_all(&trace_dir).expect("create shared tree trace fixture dir");

    let fixtures = [
        (
            "equivalence_target_1.tree.json",
            1_u64,
            "MoveCall(0x1eab::pool::swap)",
        ),
        (
            "equivalence_target_2.tree.json",
            2_u64,
            "MoveCall(0x2fbd::pool::flash_swap)",
        ),
        (
            "equivalence_target_3.tree.json",
            3_u64,
            "MoveCall(0x3ace::pool::claim_rewards)",
        ),
    ];
    let mut expected_files = BTreeMap::new();
    let mut expected_ptbs = BTreeSet::new();
    for (fname, cycle, sequence) in fixtures {
        let raw = serde_json::json!({
            "target": "equivalence_target",
            "cycle": cycle,
            "timestamp": cycle,
            "checkpoint": 339738000 + cycle,
            "trigger": "new_crash",
            "status": "MoveAbort",
            "error_trace": "x".repeat(256 * 1024),
            "failure_views_compact": sequence,
            "sequence": sequence,
        })
        .to_string();
        std::fs::write(trace_dir.join(fname), raw.as_bytes())
            .expect("write shared crash tree trace fixture");
        expected_files.insert(fname.to_string(), raw.into_bytes());
        expected_ptbs.insert(sequence.as_bytes().to_vec());
    }

    // Both concurrent calls consume exactly the same immutable source inventory as the
    // two sequential calls; only their independent destination directories differ.
    let start = Arc::new(Barrier::new(2));
    let mut concurrent_results = Vec::new();
    std::thread::scope(|scope| {
        let mut harvesters = Vec::new();
        for _ in 0..2 {
            let start = Arc::clone(&start);
            let trace_dir = &trace_dir;
            let archive_dir = &concurrent_archive;
            harvesters.push(scope.spawn(move || {
                start.wait();
                VmExecutionBridge::harvest_and_archive_movy_tree_traces_in_dirs(
                    "equivalence_target",
                    trace_dir,
                    archive_dir,
                )
            }));
        }
        for harvester in harvesters {
            concurrent_results.push(
                harvester
                    .join()
                    .expect("concurrent equivalence harvester must not panic"),
            );
        }
    });
    let sequential_results = vec![
        VmExecutionBridge::harvest_and_archive_movy_tree_traces_in_dirs(
            "equivalence_target",
            &trace_dir,
            &sequential_archive,
        ),
        VmExecutionBridge::harvest_and_archive_movy_tree_traces_in_dirs(
            "equivalence_target",
            &trace_dir,
            &sequential_archive,
        ),
    ];

    assert_eq!(
        concurrent_results, sequential_results,
        "two concurrent harvests must return exactly the two sequential harvest results"
    );
    for (call_index, harvested) in concurrent_results
        .iter()
        .chain(sequential_results.iter())
        .enumerate()
    {
        assert_eq!(
            harvested.len(),
            fixtures.len(),
            "harvest call {call_index} lost a source trace"
        );
        let actual_ptbs: BTreeSet<Vec<u8>> = harvested
            .iter()
            .map(|trace| {
                let raw = serde_json::to_string(trace).expect("serialize harvested trace");
                shadow_rust_controller::parallax_fork::ParallaxForkRunner::extract_movy_crash_ptb_bcs(
                    &raw,
                )
                .expect("every harvested crash trace must retain its PTB candidate")
            })
            .collect();
        assert_eq!(
            actual_ptbs, expected_ptbs,
            "harvest call {call_index} overlooked or changed a PTB candidate"
        );
    }

    // Exact file-map equality covers missing files, unexpected temp leftovers and any
    // content difference. The source inventory itself must remain byte-for-byte intact.
    assert_eq!(
        snapshot(&trace_dir),
        expected_files,
        "harvesting must never delete or modify source traces"
    );
    assert_eq!(
        snapshot(&concurrent_archive),
        expected_files,
        "concurrent archive must be complete and contain no shared temporary files"
    );
    assert_eq!(
        snapshot(&sequential_archive),
        expected_files,
        "sequential archive must equal the concurrent archive without temp leftovers"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}
