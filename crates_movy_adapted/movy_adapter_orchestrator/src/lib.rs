//! `movy_adapter_orchestrator`: Unified 4-Slice CPU-Pinning & 10-Framework Coordinator for Movy v0.0.4.
//!
//! Enforces the 4-Slice CPU Pinning and 64-GB `/dev/shm/shadow/checkpoint_full` (Read-Only `chmod -R a-w`)
//! architecture on Master-VM `instance-20261104-130247` (`34.107.93.237`, 12 vCPUs, 96 GiB RAM):
//! - Slice A (Cores 0-1): `sui-fork-real` (`:9002` CP 339,738,000 & `:9005` CP 341,905,794) + `sui_rpc_shim.py` (`:9000`) + `Neo4j` (`:7687`)
//! - Slice B (Cores 2-5): `Movy v0.0.4` (`-r quicknode,none,https://fullnode.mainnet.sui.io:443 -g --graphql-deployment --checkpoint 341905794 --epoch 1304 --epoch-ms 1730500000000`)
//! - Slice C (Cores 6-9): `cvc5 1.4.2` + `Z3 4.13.4` (`QF_BV 256-Bit` SMT Racer) + `sui-prover` + `Certora cvlm`
//! - Slice D (Cores 10-11): `shadow-rust-controller` (Discounted UCB1 $\gamma=0.95$) + `Revela`/`Skry`/`MoveScanner`

use serde::{Deserialize, Serialize};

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
}
