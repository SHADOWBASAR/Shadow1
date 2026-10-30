//! Project SHADOW: Distributed Rust Controller for Sui Move Multi-Protocol Audit Swarm.
//!
//! Orchestrates heavy-compute verification on dedicated cloud instances:
//! - VM 1 (32 GB RAM / 8 vCPU/vGPU): Belobog concolic type-and-ability fuzzer.
//! - VM 2 (Compute Engine / Cloud Run): PARALLAX sui-fork checkpoint replay & Oracle lag simulation
//!   across NAVI Prime, Cetus, Suilend, and DeepBook v3.
//! - Prover/SMT worker: Boogie / Z3 / cvc5 Move Prover specs & Revela decompiler.
//! - Cloud sync: BigQuery (`shadow-511912.shadow_asi_arch`) & GCS (`gs://shadow-511912-asi-arch-artifacts`).

pub mod accumulation_engine;
pub mod belobog_runner;
pub mod cloud_sync;
pub mod cluster_coordinator;
pub mod dual_graph;
pub mod multi_protocol_aggregator;
pub mod parallax_fork;
pub mod property_spec;
pub mod prover_smt;
pub mod result_schema;
pub mod scheduler;
pub mod framework_adapters;
pub mod trigger_engine;
pub mod scheduler_mmode;
pub mod search_planner;
pub mod storage_router;
pub mod vm_execution_bridge;

// Auto-generated invariants module produced by ADKRustCodingSwarm
#[path = "generated_invariants.rs"]
pub mod generated_invariants;
