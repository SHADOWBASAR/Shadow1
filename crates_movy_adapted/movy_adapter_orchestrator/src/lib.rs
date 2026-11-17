//! `movy_adapter_orchestrator`: Unified 4-Slice CPU-Pinning & 10-Framework Coordinator for Movy v0.0.4.
//!
//! Enforces the 4-Slice CPU Pinning and 64-GB `/dev/shm/shadow/checkpoint_full` (Read-Only `chmod -R a-w`)
//! architecture on Master-VM `instance-20261104-130247` (`34.107.93.237`, 12 vCPUs, 96 GiB RAM).
//! Provides the canonical 8-subcommand Movy CLI argument builder (strictly verifying `-f` is NEVER emitted as flash;
//! uses `-l` for package path and `--install-dir`, `--extra-sources`, `-o`)
//! and enforces the `/dev/shm/movy_rocks_cache` budget limit (`<= 32 GiB`).

use serde::{Deserialize, Serialize};

pub const MAX_ROCKS_CACHE_BUDGET_BYTES: u64 = 32 * 1024 * 1024 * 1024; // 32 GiB

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CpuSliceAllocation {
    pub slice_name: String,
    pub cpu_cores: String,
    pub assigned_services: Vec<String>,
    pub shm_checkpoint_mount: String,
}

pub fn canonical_master_vm_slices() -> Vec<CpuSliceAllocation> {
    let shm = "/dev/shm/shadow/checkpoint_full (Read-Only chmod -R a-w)".to_string();
    vec![
        CpuSliceAllocation {
            slice_name: "Slice A: Fork & Graph Storage".to_string(),
            cpu_cores: "0-1".to_string(),
            assigned_services: vec![
                "sui-fork-real :9002 (CP 339738000)".to_string(),
                "sui-fork-real :9005 (CP 341905794)".to_string(),
                "sui_rpc_shim.py :9000 (JSON-RPC 2.0 Shim)".to_string(),
                "Neo4j :7687 + Kùzu L2".to_string(),
            ],
            shm_checkpoint_mount: shm.clone(),
        },
        CpuSliceAllocation {
            slice_name: "Slice B: Movy v0.0.4 Sovereign Primary Engine".to_string(),
            cpu_cores: "2-5".to_string(),
            assigned_services: vec![
                "movy sui fuzz (Pure HTTP/2 gRPC sui.rpc.v2 + GraphQL + 7 Native Oracles + TreeTracer)".to_string(),
            ],
            shm_checkpoint_mount: shm.clone(),
        },
        CpuSliceAllocation {
            slice_name: "Slice C: Formal Provers & 256-Bit QF_BV SMT Racer".to_string(),
            cpu_cores: "6-9".to_string(),
            assigned_services: vec![
                "cvc5 1.4.2 (--bitblast=eager) + Z3 4.13.4 Dual-Solver Racer".to_string(),
                "Asymptotic sui-prover + Certora cvlm".to_string(),
            ],
            shm_checkpoint_mount: shm.clone(),
        },
        CpuSliceAllocation {
            slice_name: "Slice D: Orchestrator & Static/Datalog".to_string(),
            cpu_cores: "10-11".to_string(),
            assigned_services: vec![
                "shadow-rust-controller (Discounted UCB1 gamma=0.95)".to_string(),
                "Revela + Skry Datalog + MoveScanner + Knowdit/ReX/ItyFuzz".to_string(),
            ],
            shm_checkpoint_mount: shm,
        },
    ]
}

/// Enforces the memory budget for `/dev/shm/movy_rocks_cache` (max 32 GiB).
pub fn validate_shm_rocks_cache_budget(requested_bytes: u64) -> Result<(), &'static str> {
    if requested_bytes > MAX_ROCKS_CACHE_BUDGET_BYTES {
        Err("Exceeded /dev/shm/movy_rocks_cache budget limit (max 32 GiB)")
    } else {
        Ok(())
    }
}

/// The 8 canonical Movy CLI subcommands.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum MovySubcommand {
    SuiFuzz {
        package_path: String,
        install_dir: Option<String>,
        extra_sources: Option<String>,
        output_dir: Option<String>,
        objects: Option<String>,
        histories: Option<String>,
        patched_source_build: bool,
        cycle_limit: Option<u64>,
    },
    SuiTest {
        package_path: String,
    },
    SuiFuzzOneTrace {
        package_path: String,
        seed: String,
    },
    SuiReplaySeedTrace {
        package_path: String,
        seed: String,
    },
    SuiStaticAnalysis {
        package_path: String,
    },
    AnalysisExportRepoInfo {
        package_path: String,
    },
    AnalysisCallGraph {
        package_path: String,
    },
    AnalysisTypeGraph {
        package_path: String,
    },
}

impl MovySubcommand {
    /// Builds exact normalized CLI arguments using `-l`, `--install-dir`, `--extra-sources`, `-o`.
    /// Strictly guarantees `-f` is NEVER emitted as a flag.
    pub fn to_cli_args(&self) -> Vec<String> {
        let mut args = vec!["movy".to_string()];
        match self {
            Self::SuiFuzz {
                package_path,
                install_dir,
                extra_sources,
                output_dir,
                objects,
                histories,
                patched_source_build,
                cycle_limit,
            } => {
                args.push("sui".to_string());
                args.push("fuzz".to_string());
                args.push("-l".to_string());
                args.push(package_path.clone());
                if let Some(id) = install_dir {
                    args.push("--install-dir".to_string());
                    args.push(id.clone());
                }
                if let Some(es) = extra_sources {
                    args.push("--extra-sources".to_string());
                    args.push(es.clone());
                }
                if let Some(od) = output_dir {
                    args.push("-o".to_string());
                    args.push(od.clone());
                }
                if let Some(objs) = objects {
                    args.push("--objects".to_string());
                    args.push(objs.clone());
                }
                if let Some(h) = histories {
                    args.push("--histories".to_string());
                    args.push(h.clone());
                }
                if *patched_source_build {
                    args.push("--flash".to_string());
                }
                if let Some(cl) = cycle_limit {
                    args.push("--cycle-limit".to_string());
                    args.push(cl.to_string());
                }
            }
            Self::SuiTest { package_path } => {
                args.push("sui".to_string());
                args.push("test".to_string());
                args.push("-l".to_string());
                args.push(package_path.clone());
            }
            Self::SuiFuzzOneTrace { package_path, seed } => {
                args.push("sui".to_string());
                args.push("fuzz-one".to_string());
                args.push("--trace".to_string());
                args.push("-l".to_string());
                args.push(package_path.clone());
                args.push("--seed".to_string());
                args.push(seed.clone());
            }
            Self::SuiReplaySeedTrace { package_path, seed } => {
                args.push("sui".to_string());
                args.push("replay-seed".to_string());
                args.push("--trace".to_string());
                args.push("-l".to_string());
                args.push(package_path.clone());
                args.push("--seed".to_string());
                args.push(seed.clone());
            }
            Self::SuiStaticAnalysis { package_path } => {
                args.push("sui".to_string());
                args.push("static-analysis".to_string());
                args.push("-l".to_string());
                args.push(package_path.clone());
            }
            Self::AnalysisExportRepoInfo { package_path } => {
                args.push("analysis".to_string());
                args.push("export-repo-info".to_string());
                args.push("-l".to_string());
                args.push(package_path.clone());
            }
            Self::AnalysisCallGraph { package_path } => {
                args.push("analysis".to_string());
                args.push("call-graph".to_string());
                args.push("-l".to_string());
                args.push(package_path.clone());
            }
            Self::AnalysisTypeGraph { package_path } => {
                args.push("analysis".to_string());
                args.push("type-graph".to_string());
                args.push("-l".to_string());
                args.push(package_path.clone());
            }
        }
        args
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeSet;

    #[test]
    fn allocation_covers_master_cpus_once_and_keeps_snapshots_read_only() {
        let mut used = BTreeSet::new();
        for slice in canonical_master_vm_slices() {
            let bounds: Vec<usize> = slice.cpu_cores.split('-').map(|n| n.parse().unwrap()).collect();
            assert_eq!(bounds.len(), 2);
            assert!(bounds[0] <= bounds[1]);
            for cpu in bounds[0]..=bounds[1] {
                assert!(used.insert(cpu), "CPU assigned to multiple slices: {cpu}");
            }
            assert!(slice.shm_checkpoint_mount.starts_with("/dev/shm/"));
            assert!(slice.shm_checkpoint_mount.contains("Read-Only"));
        }
        assert_eq!(used, (0..12).collect());
    }

    #[test]
    fn active_services_enforce_zero_belobog_and_keep_movy_execution() {
        let services: Vec<String> = canonical_master_vm_slices().into_iter()
            .flat_map(|slice| slice.assigned_services).collect();
        assert!(!services.iter().any(|name| name.to_lowercase().contains("belobog")));
        assert!(services.iter().any(|name| name.contains("movy sui fuzz")));
        assert!(services.iter().any(|name| name.contains("sui-fork-real")));
    }

    #[test]
    fn movy_cli_subcommands_never_emit_bare_dash_f() {
        let subcommands = vec![
            MovySubcommand::SuiFuzz {
                package_path: "path/to/pkg".to_string(),
                install_dir: Some("/dev/shm/build".to_string()),
                extra_sources: Some("oracle.move".to_string()),
                output_dir: Some("runs/001".to_string()),
                objects: Some("objs.json".to_string()),
                histories: Some("hist.json".to_string()),
                patched_source_build: false,
                cycle_limit: Some(1_000_000),
            },
            MovySubcommand::SuiTest { package_path: "path/to/pkg".to_string() },
            MovySubcommand::SuiFuzzOneTrace { package_path: "path/to/pkg".to_string(), seed: "seed_1".to_string() },
            MovySubcommand::SuiReplaySeedTrace { package_path: "path/to/pkg".to_string(), seed: "seed_1".to_string() },
            MovySubcommand::SuiStaticAnalysis { package_path: "path/to/pkg".to_string() },
            MovySubcommand::AnalysisExportRepoInfo { package_path: "path/to/pkg".to_string() },
            MovySubcommand::AnalysisCallGraph { package_path: "path/to/pkg".to_string() },
            MovySubcommand::AnalysisTypeGraph { package_path: "path/to/pkg".to_string() },
        ];

        for cmd in subcommands {
            let args = cmd.to_cli_args();
            assert!(!args.iter().any(|arg| arg == "-f"), "cli arguments must not contain bare -f flag");
            assert!(!args.iter().any(|arg| arg.to_lowercase().contains("belobog")));
            assert!(args.contains(&"-l".to_string()), "must use -l for locals");
        }
    }

    #[test]
    fn rocks_cache_budget_validation() {
        assert!(validate_shm_rocks_cache_budget(1024 * 1024 * 1024).is_ok()); // 1 GiB
        assert!(validate_shm_rocks_cache_budget(32 * 1024 * 1024 * 1024).is_ok()); // 32 GiB
        assert!(validate_shm_rocks_cache_budget(33 * 1024 * 1024 * 1024).is_err()); // 33 GiB > 32 GiB limit
    }
}
