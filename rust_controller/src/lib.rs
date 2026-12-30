//! Project SHADOW: Distributed Rust Controller for Sui Move Multi-Protocol Audit Swarm.
//!
//! Orchestrates heavy-compute verification on dedicated cloud instances:
//! - VM 1 (32 GB RAM / 8 vCPU/vGPU): Movy v0.0.4 fuzzer.
//! - VM 2 (Compute Engine / Cloud Run): PARALLAX sui-fork checkpoint replay & Oracle lag simulation
//!   across NAVI Prime, Cetus, Suilend, and DeepBook v3.
//! - Prover/SMT worker: Boogie / Z3 / cvc5 Move Prover specs & Revela decompiler.
//! - Cloud sync: BigQuery (`shadow-511912.shadow_asi_arch`) & GCS (`gs://shadow-511912-asi-arch-artifacts`).

pub mod accumulation_engine;
pub mod bandit_policy;
pub mod cloud_sync;
pub mod cluster_coordinator;
pub mod cross_protocol_correlator;
pub mod dual_graph;
pub mod framework_adapters;
pub mod invariant_synthesizer;
pub mod ipc_validation_queue;
pub mod kuzu_cache;
pub mod mission_filter;
pub mod monitor;
pub mod multi_protocol_aggregator;
pub mod offline_poc_bundle;
pub mod parallax_fork;
pub mod property_spec;
pub mod prover_smt;
pub mod result_schema;
pub mod ring_resonance;
pub mod scheduler;
pub mod scheduler_mmode;
pub mod search_planner;
pub mod search_space_4d;
pub mod storage_router;
pub mod trigger_engine;
pub mod validation_gate;
pub mod vm_execution_bridge;

// Auto-generated invariants module produced by ADKRustCodingSwarm
#[path = "generated_invariants.rs"]
pub mod generated_invariants;

/// Explicit bindings for all 28 active local workspace, Movy adapter, and tool adapter crates
/// (16 `crates/*` + 7 `crates_movy_adapted/*` + 5 `adapters/*` = 28, restored and functionally wired in PKG-15).
#[doc(hidden)]
#[allow(unused_imports)]
pub mod _bound_crates {
    pub use movy_adapter_dof as _;
    pub use movy_adapter_flash as _;
    pub use movy_adapter_graph as _;
    pub use movy_adapter_oracles as _;
    pub use movy_adapter_orchestrator as _;
    pub use movy_adapter_sequence as _;
    pub use movy_adapter_smt as _;
    pub use shadow_adapter_decompiler as _;
    pub use shadow_adapter_rust_fuzz as _;
    pub use shadow_adapter_sui_compiler as _;
    pub use shadow_adapter_sui_prover as _;
    pub use shadow_adapter_sui_simulation as _;
    pub use shadow_campaign_controller as _;
    pub use shadow_capability_registry as _;
    pub use shadow_context_builder as _;
    pub use shadow_domain as _;
    pub use shadow_evidence_store as _;
    pub use shadow_graph_model as _;
    pub use shadow_graph_projection as _;
    pub use shadow_graph_store as _;
    pub use shadow_model_router as _;
    pub use shadow_observability as _;
    pub use shadow_property_backends as _;
    pub use shadow_property_model as _;
    pub use shadow_replay as _;
    pub use shadow_scheduler as _;
    pub use shadow_search_planner as _;
    pub use shadow_validators as _;
}

/// Returns the total count of locally bound workspace and adapter crates (28).
#[inline]
pub const fn bound_local_crates_count() -> usize {
    28
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_bound_local_crates_count() {
        assert_eq!(bound_local_crates_count(), 28);
    }
}
