//! VM Execution Bridge: Real Process, Docker & SSH Runner for All Heavy Frameworks.
//!
//! Replaces mock stubs with real async execution via `tokio::process::Command`:
//! - Generates real Move 2024 `#[ext(spec(prove))]` spec packages for the Asymptotic Sui Prover.
//! - Generates real `.smt2` BitVector-256 formulas and invokes `z3 -smt2` and `cvc5 --lang=smt2`.
//! - Invokes `movy` (all 10 canonical v0.0.4 subcommands) with valid flags and local package/RPC isolation.
//! - Executes Sui gRPC dry-runs via `sui.rpc.v2.LedgerService.SimulateTransaction`.
//! - Ingests live checkpoint streams via `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints`.
//! - Pure zero-mock: offline endpoints fail closed with explicit typed IO errors.

use crate::prover_smt::{resolve_cvc5_binary, resolve_z3_binary};
use crate::scheduler::ToolArm;
use serde::{Deserialize, Serialize};
use shadow_adapter_decompiler::{
    DecompiledModuleResult, DecompilerStatus, RevelaDecompilerAdapter,
};
use shadow_adapter_rust_fuzz::{FuzzAdapterStatus, RustFuzzRunner, RustFuzzTargetConfig};
use shadow_adapter_sui_compiler::{CompilerAdapterStatus, SuiCompilerAdapter};
use shadow_adapter_sui_prover::{AdapterExecutionStatus as ProverAdapterStatus, SuiProverAdapter};
use shadow_adapter_sui_simulation::{
    GrpcEndpointKind, Http2ProbeReport, ParallaxForkStatus, SimulationStatus, SuiSimulationClient,
};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SmtSolverResult {
    pub is_sat: bool,
    pub model_output: String,
    pub solver_backend: String,
    pub duration_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProcessRunResult {
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
    pub duration_ms: u64,
}

/// One observed E1 process receipt; neither proof nor a second witness.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrameworkOutputReceipt {
    pub tool: String,
    pub tool_version: Option<String>,
    pub input_sha256: String,
    pub exit_code: i32,
    pub verdict: &'static str,
    pub artifact_sha256: Option<String>,
}

impl ProcessRunResult {
    /// Hash exact input and captured stdout bytes. A version must be independently observed;
    /// do not infer a successful artifact from a failed process or stderr.
    pub fn framework_receipt(
        &self,
        tool: &str,
        tool_version: Option<&str>,
        input: &[u8],
    ) -> FrameworkOutputReceipt {
        use sha2::Digest;
        let digest = |bytes: &[u8]| format!("{:x}", sha2::Sha256::digest(bytes));
        FrameworkOutputReceipt {
            tool: tool.to_string(),
            tool_version: tool_version
                .filter(|v| !v.trim().is_empty())
                .map(str::to_string),
            input_sha256: digest(input),
            exit_code: self.exit_code,
            verdict: match self.exit_code {
                0 if !self.stdout.is_empty() => "OUTPUT_UNPROVEN",
                0 => "NO_OUTPUT_UNPROVEN",
                124 => "TIMEOUT",
                127 => "TOOL_UNAVAILABLE",
                _ => "FAILED_UNPROVEN",
            },
            artifact_sha256: (self.exit_code == 0 && !self.stdout.is_empty())
                .then(|| digest(self.stdout.as_bytes())),
        }
    }
}

/// Structured outcome for Parallel Slice D (`movy analysis export-repo-info` / `revela` fallback).
/// Guarantees structured skip semantics (`exit_code == 0`, `skipped == true`) instead of propagating
/// raw Rust panics (`exit=101`) on manifest-less monorepos or missing bytecode/binaries.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParallelSliceDOutcome {
    pub mode: &'static str,
    pub exit_code: i32,
    pub duration_ms: u64,
    pub skipped: bool,
    pub skip_reason: Option<String>,
    pub stdout: String,
    pub stderr: String,
}

/// Structured summary extracted from `scripts/knowdit_rex_ityfuzz_graph_engine.py` JSON stdout.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct KnowditEngineSummary {
    pub status: String,
    pub modules_count: usize,
    pub functions_count: usize,
    pub call_edges_count: usize,
    pub shared_objects_count: usize,
    pub skry_violations_count: usize,
    pub defect_patterns_count: usize,
    pub skry_status: String,
}

impl KnowditEngineSummary {
    /// Parses the JSON object emitted by `knowdit_rex_ityfuzz_graph_engine.py` fail-closed.
    pub fn parse_from_output(output: &str) -> Self {
        let trimmed = output.trim();
        let json_slice = if trimmed.starts_with('{') {
            Some(trimmed)
        } else if let (Some(start), Some(end)) = (trimmed.find('{'), trimmed.rfind('}')) {
            (start < end).then(|| &trimmed[start..=end])
        } else {
            None
        };

        let Some(raw_json) = json_slice else {
            return Self::default();
        };
        let Ok(val) = serde_json::from_str::<serde_json::Value>(raw_json) else {
            return Self::default();
        };

        let summary_obj = val.get("summary").and_then(|s| s.as_object());
        let array_or_summary_count = |arr_key: &str, sum_key: &str| -> usize {
            val.get(arr_key)
                .and_then(|v| v.as_array())
                .map(|a| a.len())
                .or_else(|| {
                    summary_obj
                        .and_then(|s| s.get(sum_key))
                        .and_then(|v| v.as_u64())
                        .map(|n| n as usize)
                })
                .unwrap_or(0)
        };

        let mut defect_patterns_count = val
            .get("defect_patterns")
            .map(|v| {
                v.as_array()
                    .map(|a| a.len())
                    .or_else(|| v.as_object().map(|o| o.len()))
                    .unwrap_or(0)
            })
            .unwrap_or(0);
        if let Some(funcs) = val.get("functions").and_then(|v| v.as_array()) {
            for f in funcs {
                if let Some(d) = f.get("defects").and_then(|v| v.as_array()) {
                    defect_patterns_count = defect_patterns_count.saturating_add(d.len());
                }
            }
        }

        let skry_obj = val
            .get("live_gate")
            .and_then(|g| g.get("skry"))
            .and_then(|s| s.as_object());
        let skry_violations_count = skry_obj
            .and_then(|s| s.get("violations_count"))
            .and_then(|v| v.as_u64())
            .map(|n| n as usize)
            .unwrap_or(0);
        let skry_status = skry_obj
            .and_then(|s| s.get("status"))
            .and_then(|v| v.as_str())
            .unwrap_or("UNAVAILABLE")
            .to_string();

        Self {
            status: val
                .get("status")
                .and_then(|v| v.as_str())
                .unwrap_or("UNKNOWN")
                .to_string(),
            modules_count: array_or_summary_count("modules", "modules_count"),
            functions_count: array_or_summary_count("functions", "functions_count"),
            call_edges_count: array_or_summary_count("call_edges", "call_edges_count"),
            shared_objects_count: array_or_summary_count(
                "defi_shared_objects",
                "shared_objects_count",
            ),
            skry_violations_count,
            defect_patterns_count,
            skry_status,
        }
    }

    /// Returns true if Knowdit or its live Skry gate surfaced static structural signals
    /// (non-witness hints that require dynamic/formal corroboration).
    pub fn has_static_signal(&self) -> bool {
        self.skry_violations_count > 0 || self.defect_patterns_count > 0
    }
}

/// Wire-exact `sui.rpc.v2` Prost message definitions matching MystenLabs `sui-rpc` (`aef7655`)
/// and live `sui-fork-real` (`sui-fork/1.82.3`) on `:9002` / `:9005`.
pub mod proto {
    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct Bcs {
        #[prost(string, optional, tag = "1")]
        pub name: Option<String>,
        #[prost(bytes = "vec", optional, tag = "2")]
        pub value: Option<Vec<u8>>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct GetServiceInfoRequest {}

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct GetServiceInfoResponse {
        #[prost(string, optional, tag = "1")]
        pub chain_id: Option<String>,
        #[prost(string, optional, tag = "2")]
        pub chain: Option<String>,
        #[prost(uint64, optional, tag = "3")]
        pub epoch: Option<u64>,
        #[prost(uint64, optional, tag = "4")]
        pub checkpoint_height: Option<u64>,
        #[prost(message, optional, tag = "5")]
        pub timestamp: Option<::prost_types::Timestamp>,
        #[prost(uint64, optional, tag = "6")]
        pub lowest_available_checkpoint: Option<u64>,
        #[prost(uint64, optional, tag = "7")]
        pub lowest_available_checkpoint_objects: Option<u64>,
        #[prost(string, optional, tag = "8")]
        pub server: Option<String>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct GetObjectRequest {
        #[prost(string, optional, tag = "1")]
        pub object_id: Option<String>,
        #[prost(uint64, optional, tag = "2")]
        pub version: Option<u64>,
        #[prost(message, optional, tag = "3")]
        pub read_mask: Option<::prost_types::FieldMask>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct Object {
        #[prost(message, optional, tag = "1")]
        pub bcs: Option<Bcs>,
        #[prost(string, optional, tag = "2")]
        pub object_id: Option<String>,
        #[prost(uint64, optional, tag = "3")]
        pub version: Option<u64>,
        #[prost(string, optional, tag = "4")]
        pub digest: Option<String>,
        #[prost(string, optional, tag = "6")]
        pub object_type: Option<String>,
        #[prost(bool, optional, tag = "7")]
        pub has_public_transfer: Option<bool>,
        #[prost(message, optional, tag = "8")]
        pub contents: Option<Bcs>,
        #[prost(string, optional, tag = "10")]
        pub previous_transaction: Option<String>,
        #[prost(uint64, optional, tag = "11")]
        pub storage_rebate: Option<u64>,
        #[prost(message, optional, boxed, tag = "100")]
        pub json: Option<Box<::prost_types::Value>>,
        #[prost(uint64, optional, tag = "101")]
        pub balance: Option<u64>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct GetObjectResponse {
        #[prost(message, optional, tag = "1")]
        pub object: Option<Object>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct Transaction {
        #[prost(message, optional, tag = "1")]
        pub bcs: Option<Bcs>,
        #[prost(string, optional, tag = "2")]
        pub digest: Option<String>,
        #[prost(int32, optional, tag = "3")]
        pub version: Option<i32>,
        #[prost(string, optional, tag = "5")]
        pub sender: Option<String>,
    }

    pub mod simulate_transaction_request {
        #[derive(
            Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord, ::prost::Enumeration,
        )]
        #[repr(i32)]
        pub enum TransactionChecks {
            Enabled = 0,
            Disabled = 1,
        }
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct SimulateTransactionRequest {
        #[prost(message, optional, tag = "1")]
        pub transaction: Option<Transaction>,
        #[prost(message, optional, tag = "2")]
        pub read_mask: Option<::prost_types::FieldMask>,
        #[prost(
            enumeration = "simulate_transaction_request::TransactionChecks",
            optional,
            tag = "3"
        )]
        pub checks: Option<i32>,
        #[prost(bool, optional, tag = "4")]
        pub do_gas_selection: Option<bool>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct GasCostSummary {
        #[prost(uint64, optional, tag = "1")]
        pub computation_cost: Option<u64>,
        #[prost(uint64, optional, tag = "2")]
        pub storage_cost: Option<u64>,
        #[prost(uint64, optional, tag = "3")]
        pub storage_rebate: Option<u64>,
        #[prost(uint64, optional, tag = "4")]
        pub non_refundable_storage_fee: Option<u64>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct ExecutionError {
        #[prost(string, optional, tag = "1")]
        pub description: Option<String>,
        #[prost(uint64, optional, tag = "2")]
        pub command: Option<u64>,
        #[prost(int32, optional, tag = "3")]
        pub kind: Option<i32>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct ExecutionStatus {
        #[prost(bool, optional, tag = "1")]
        pub success: Option<bool>,
        #[prost(message, optional, tag = "2")]
        pub error: Option<ExecutionError>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct TransactionEffects {
        #[prost(message, optional, tag = "1")]
        pub bcs: Option<Bcs>,
        #[prost(string, optional, tag = "2")]
        pub digest: Option<String>,
        #[prost(int32, optional, tag = "3")]
        pub version: Option<i32>,
        #[prost(message, optional, tag = "4")]
        pub status: Option<ExecutionStatus>,
        #[prost(uint64, optional, tag = "5")]
        pub epoch: Option<u64>,
        #[prost(message, optional, tag = "6")]
        pub gas_used: Option<GasCostSummary>,
        #[prost(string, optional, tag = "7")]
        pub transaction_digest: Option<String>,
        #[prost(uint64, optional, tag = "11")]
        pub lamport_version: Option<u64>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct Event {
        #[prost(string, optional, tag = "1")]
        pub package_id: Option<String>,
        #[prost(string, optional, tag = "2")]
        pub module: Option<String>,
        #[prost(string, optional, tag = "3")]
        pub sender: Option<String>,
        #[prost(string, optional, tag = "4")]
        pub event_type: Option<String>,
        #[prost(message, optional, tag = "5")]
        pub contents: Option<Bcs>,
        #[prost(message, optional, boxed, tag = "6")]
        pub json: Option<Box<::prost_types::Value>>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct TransactionEvents {
        #[prost(message, optional, tag = "1")]
        pub bcs: Option<Bcs>,
        #[prost(string, optional, tag = "2")]
        pub digest: Option<String>,
        #[prost(message, repeated, tag = "3")]
        pub events: Vec<Event>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct BalanceChange {
        #[prost(string, optional, tag = "1")]
        pub address: Option<String>,
        #[prost(string, optional, tag = "2")]
        pub coin_type: Option<String>,
        #[prost(string, optional, tag = "3")]
        pub amount: Option<String>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct ExecutedTransaction {
        #[prost(string, optional, tag = "1")]
        pub digest: Option<String>,
        #[prost(message, optional, tag = "2")]
        pub transaction: Option<Transaction>,
        #[prost(message, optional, tag = "4")]
        pub effects: Option<TransactionEffects>,
        #[prost(message, optional, tag = "5")]
        pub events: Option<TransactionEvents>,
        #[prost(uint64, optional, tag = "6")]
        pub checkpoint: Option<u64>,
        #[prost(message, optional, tag = "7")]
        pub timestamp: Option<::prost_types::Timestamp>,
        #[prost(message, repeated, tag = "8")]
        pub balance_changes: Vec<BalanceChange>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct CommandOutput {
        #[prost(message, optional, tag = "2")]
        pub value: Option<Bcs>,
        #[prost(message, optional, boxed, tag = "3")]
        pub json: Option<Box<::prost_types::Value>>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct CommandResult {
        #[prost(message, repeated, tag = "1")]
        pub return_values: Vec<CommandOutput>,
        #[prost(message, repeated, tag = "2")]
        pub mutated_by_ref: Vec<CommandOutput>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct SimulateTransactionResponse {
        #[prost(message, optional, tag = "1")]
        pub transaction: Option<ExecutedTransaction>,
        #[prost(message, repeated, tag = "2")]
        pub command_outputs: Vec<CommandResult>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct SubscribeCheckpointsRequest {
        #[prost(message, optional, tag = "1")]
        pub read_mask: Option<::prost_types::FieldMask>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct CheckpointSummary {
        #[prost(message, optional, tag = "1")]
        pub bcs: Option<Bcs>,
        #[prost(string, optional, tag = "2")]
        pub digest: Option<String>,
        #[prost(uint64, optional, tag = "3")]
        pub epoch: Option<u64>,
        #[prost(uint64, optional, tag = "4")]
        pub sequence_number: Option<u64>,
        #[prost(uint64, optional, tag = "5")]
        pub total_network_transactions: Option<u64>,
        #[prost(message, optional, tag = "9")]
        pub timestamp: Option<::prost_types::Timestamp>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct Checkpoint {
        #[prost(uint64, optional, tag = "1")]
        pub sequence_number: Option<u64>,
        #[prost(string, optional, tag = "2")]
        pub digest: Option<String>,
        #[prost(message, optional, tag = "3")]
        pub summary: Option<CheckpointSummary>,
        #[prost(message, repeated, tag = "6")]
        pub transactions: Vec<ExecutedTransaction>,
    }

    #[derive(Clone, PartialEq, ::prost::Message)]
    pub struct SubscribeCheckpointsResponse {
        #[prost(uint64, optional, tag = "1")]
        pub cursor: Option<u64>,
        #[prost(message, optional, tag = "2")]
        pub checkpoint: Option<Checkpoint>,
    }

    /// Converts a `google.protobuf.Value` returned by `sui.rpc.v2` (`Object.json`, `Event.json`)
    /// into standard `serde_json::Value`.
    pub fn prost_value_to_serde_json(val: &::prost_types::Value) -> serde_json::Value {
        match &val.kind {
            Some(::prost_types::value::Kind::NullValue(_)) | None => serde_json::Value::Null,
            Some(::prost_types::value::Kind::NumberValue(n)) => serde_json::Number::from_f64(*n)
                .map(serde_json::Value::Number)
                .unwrap_or(serde_json::Value::Null),
            Some(::prost_types::value::Kind::StringValue(s)) => {
                serde_json::Value::String(s.clone())
            }
            Some(::prost_types::value::Kind::BoolValue(b)) => serde_json::Value::Bool(*b),
            Some(::prost_types::value::Kind::StructValue(st)) => {
                let mut map = serde_json::Map::new();
                for (k, v) in &st.fields {
                    map.insert(k.clone(), prost_value_to_serde_json(v));
                }
                serde_json::Value::Object(map)
            }
            Some(::prost_types::value::Kind::ListValue(lv)) => {
                serde_json::Value::Array(lv.values.iter().map(prost_value_to_serde_json).collect())
            }
        }
    }
}

/// Response returned from `sui.rpc.v2.LedgerService/GetServiceInfo`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcServiceInfoResponse {
    pub chain_id: String,
    pub chain: String,
    pub epoch: u64,
    pub checkpoint_height: u64,
    pub server: String,
    pub duration_ms: u64,
}

/// Request for Sui gRPC `sui.rpc.v2.TransactionExecutionService/SimulateTransaction`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcSimulateTransactionRequest {
    pub transaction_bytes: Vec<u8>,
    pub sender: String,
    pub gas_price: u64,
    pub gas_budget: u64,
}

/// Response returned from Sui gRPC `sui.rpc.v2.TransactionExecutionService/SimulateTransaction`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcSimulateTransactionResponse {
    pub execution_status: String,
    pub gas_computation_cost: u64,
    pub gas_storage_cost: u64,
    pub gas_storage_rebate: u64,
    pub return_values: Vec<Vec<u8>>,
    pub events: Vec<serde_json::Value>,
    pub error_message: Option<String>,
    pub duration_ms: u64,
}

/// Checkpoint streaming event emitted from `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcCheckpointSubscriptionEvent {
    pub sequence_number: u64,
    pub epoch: u64,
    pub checkpoint_digest: String,
    pub timestamp_ms: u64,
    pub transaction_count: usize,
}

/// Canonical Pure HTTP/2 Tonic gRPC endpoint at Checkpoint 341905794 (live `:9002` fork).
pub const CANONICAL_GRPC_PORT_9002: &str = "http://127.0.0.1:9002";
/// Canonical Pure HTTP/2 Tonic gRPC endpoint at Checkpoint 341905794 (live production default).
pub const CANONICAL_GRPC_PORT_9005: &str = "http://127.0.0.1:9005";
/// Canonical primary Sui gRPC endpoint for local replay & simulation (`F-45`: `:9002` / `cp=341905794`).
pub const CANONICAL_GRPC_DEFAULT: &str = CANONICAL_GRPC_PORT_9002;
/// Live `:9002/:9005` fallback checkpoint (`PKG-80`, `CAP38 §38.5`) used whenever a caller passes `0` or no canonical checkpoint.
pub const LIVE_FORK_FALLBACK_CHECKPOINT: u64 = 341_905_794;

/// All 10 canonical Movy v0.0.4 CLI subcommands (7 `SuiSubcommand` + 3 `AnalysisSubcommand`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum MovySubcommand {
    SuiTraceTx,
    SuiFuzz,
    SuiFuzzOne,
    SuiTest,
    SuiBuildDeploy,
    SuiReplaySeed,
    SuiStaticAnalysis,
    AnalysisExportRepoInfo,
    AnalysisCallGraph,
    AnalysisTypeGraph,
}

impl MovySubcommand {
    #[allow(non_upper_case_globals)]
    pub const SuiFuzzOneTrace: Self = Self::SuiFuzzOne;
    #[allow(non_upper_case_globals)]
    pub const SuiReplaySeedTrace: Self = Self::SuiReplaySeed;

    pub const ALL: [Self; 10] = [
        Self::SuiTraceTx,
        Self::SuiFuzz,
        Self::SuiFuzzOne,
        Self::SuiTest,
        Self::SuiBuildDeploy,
        Self::SuiReplaySeed,
        Self::SuiStaticAnalysis,
        Self::AnalysisExportRepoInfo,
        Self::AnalysisCallGraph,
        Self::AnalysisTypeGraph,
    ];

    pub fn cli_subcommand_tokens(&self) -> [&'static str; 2] {
        match self {
            Self::SuiTraceTx => ["sui", "trace-tx"],
            Self::SuiFuzz => ["sui", "fuzz"],
            Self::SuiFuzzOne => ["sui", "fuzz-one"],
            Self::SuiTest => ["sui", "test"],
            Self::SuiBuildDeploy => ["sui", "build-deploy"],
            Self::SuiReplaySeed => ["sui", "replay-seed"],
            Self::SuiStaticAnalysis => ["sui", "static-analysis"],
            Self::AnalysisExportRepoInfo => ["analysis", "export-repo-info"],
            Self::AnalysisCallGraph => ["analysis", "call-graph"],
            Self::AnalysisTypeGraph => ["analysis", "type-graph"],
        }
    }
}

/// PKG-162 R4 (2026-12-29): typed dual-VM node-role contract from `config/azure-targets.json`
/// (`heavy_verifier_vm.node_role=azure_heavy_verifier`, primary `node_role=azure_primary_multirole`).
/// VM1 `azure_primary_multirole` is the dedicated Movy engine (all 10 CLI subcommands,
/// event-driven); VM2 `azure_heavy_verifier` runs ZERO ALL Movy (fuzz AND non-fuzz,
/// including one-shots) and only the orthogonal frameworks. Resolution is an exact match on
/// the existing `SHADOW_NODE_ROLE` node signal (`environments.json`: both VMs set it):
/// no substring permissions, no invented environment switches, and no silent default for
/// unknown roles.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ShadowNodeRole {
    AzurePrimaryMultirole,
    AzureHeavyVerifier,
}

impl ShadowNodeRole {
    /// Exact (post-trim) resolution of a `SHADOW_NODE_ROLE` value onto a managed dual-VM
    /// role. Any other string (legacy GCP roles, prefixes, typos, empty) stays unresolved.
    pub fn from_role_string(role: &str) -> Option<ShadowNodeRole> {
        match role.trim() {
            "azure_primary_multirole" => Some(ShadowNodeRole::AzurePrimaryMultirole),
            "azure_heavy_verifier" => Some(ShadowNodeRole::AzureHeavyVerifier),
            _ => None,
        }
    }

    /// Reads the existing `SHADOW_NODE_ROLE` process signal - the same source the
    /// controller already uses for its movy fuzz gate. No new environment switch is
    /// introduced.
    pub fn detect_from_env() -> Option<ShadowNodeRole> {
        std::env::var("SHADOW_NODE_ROLE")
            .ok()
            .as_deref()
            .and_then(ShadowNodeRole::from_role_string)
    }

    pub const fn as_str(self) -> &'static str {
        match self {
            ShadowNodeRole::AzurePrimaryMultirole => "azure_primary_multirole",
            ShadowNodeRole::AzureHeavyVerifier => "azure_heavy_verifier",
        }
    }
}

/// PKG-162 R4: typed spawn decision for a Primary/Secondary node. `UnmanagedNode` is an
/// explicit third outcome: an unknown/unset role is NEVER silently defaulted onto either
/// VM contract (the raw signal is preserved for evidence).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RoleSpawnDecision {
    /// Allowed under the node role contract.
    Allowed,
    /// The node role forbids this tool/subcommand (fail-closed with an honest reason).
    RoleBlocked {
        role: ShadowNodeRole,
        reason: &'static str,
    },
    /// No managed node role declared (desktop/CI/staging): the dual-VM role contract does
    /// not apply; the separate fail-closed movy fuzz gate stays in force unchanged.
    UnmanagedNode { raw_role: Option<String> },
}

/// VM2 `azure_heavy_verifier` orthogonal arm allow-list (PKG-162 corrected role contract):
/// Prover / Skry (incl. tree-sitter) / Revela / MoveScanner / Knowdit / Triple-SMT
/// (Z3+cvc5) / PARALLAX fork replay. Movy arms and unlisted auxiliary arms fail closed
/// there.
const HEAVY_VERIFIER_ORTHOGONAL_ARMS: [ToolArm; 8] = [
    ToolArm::SuiMoveProver,
    ToolArm::Z3Cvc5Smt,
    ToolArm::RevelaDecompile,
    ToolArm::MoveScanner,
    ToolArm::SkryDatalog,
    ToolArm::SkryTreeSitter,
    ToolArm::Knowdit,
    ToolArm::ParallaxForkReplay,
];

/// Central Role x Subcommand decision for every `movy` CLI spawn: all 10 Movy subcommands
/// are Movy - VM1 may run each of them (event-driven), VM2 may run none of them (ZERO ALL
/// Movy, including one-shot `sui test` / `fuzz-one` / `replay-seed` supplements).
pub fn movy_subcommand_spawn_decision_for_role(
    raw_role: Option<&str>,
    _subcommand: MovySubcommand,
) -> RoleSpawnDecision {
    match raw_role
        .map(str::trim)
        .and_then(ShadowNodeRole::from_role_string)
    {
        Some(ShadowNodeRole::AzurePrimaryMultirole) => RoleSpawnDecision::Allowed,
        Some(ShadowNodeRole::AzureHeavyVerifier) => RoleSpawnDecision::RoleBlocked {
            role: ShadowNodeRole::AzureHeavyVerifier,
            reason: "VM2 azure_heavy_verifier contract is ZERO ALL Movy (fuzz AND non-fuzz, incl. one-shots); only the orthogonal frameworks run on VM2 (PKG-162 corrected role contract)",
        },
        None => RoleSpawnDecision::UnmanagedNode {
            raw_role: raw_role.map(str::to_string),
        },
    }
}

/// Central Role x ToolArm decision for controller dispatch: VM1 keeps ONLY the Movy arms,
/// VM2 keeps ONLY the orthogonal arms (ZERO ALL Movy), unmanaged nodes stay untouched.
pub fn tool_arm_spawn_decision_for_role(raw_role: Option<&str>, arm: ToolArm) -> RoleSpawnDecision {
    match raw_role
        .map(str::trim)
        .and_then(ShadowNodeRole::from_role_string)
    {
        Some(ShadowNodeRole::AzurePrimaryMultirole) => {
            if matches!(arm, ToolArm::MovyFuzzer | ToolArm::MovyConcolic) {
                RoleSpawnDecision::Allowed
            } else {
                RoleSpawnDecision::RoleBlocked {
                    role: ShadowNodeRole::AzurePrimaryMultirole,
                    reason: "VM1 azure_primary_multirole is the dedicated Movy engine (all 10 CLI subcommands, event-driven); non-Movy verification arms are denied on VM1 (PKG-162 role contract)",
                }
            }
        }
        Some(ShadowNodeRole::AzureHeavyVerifier) => {
            if HEAVY_VERIFIER_ORTHOGONAL_ARMS.contains(&arm) {
                RoleSpawnDecision::Allowed
            } else {
                RoleSpawnDecision::RoleBlocked {
                    role: ShadowNodeRole::AzureHeavyVerifier,
                    reason: "VM2 orthogonal set is Prover/Skry/Revela/MoveScanner/Knowdit/TripleSMT/PARALLAX; ZERO ALL Movy on VM2 (PKG-162 corrected role contract)",
                }
            }
        }
        None => RoleSpawnDecision::UnmanagedNode {
            raw_role: raw_role.map(str::to_string),
        },
    }
}

/// Runtime convenience used by every bridge spawn chokepoint: resolves the node's own
/// `SHADOW_NODE_ROLE` signal and applies the central Movy subcommand decision.
pub fn movy_subcommand_spawn_decision_here(subcommand: MovySubcommand) -> RoleSpawnDecision {
    movy_subcommand_spawn_decision_for_role(
        std::env::var("SHADOW_NODE_ROLE").ok().as_deref(),
        subcommand,
    )
}

/// Real CLI options supported by stock Movy v0.0.4.
#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct MovyExecutionOptions {
    pub checkpoint: Option<u64>,
    pub histories: Option<PathBuf>,
    pub objects: Option<PathBuf>,
    pub objects_file: Option<PathBuf>,
    pub object_addresses: Vec<String>,
    pub extra_sources: Vec<PathBuf>,
    pub privilege_functions: Vec<String>,
    pub install_dir: Option<PathBuf>,
    pub typed_bug_abort: bool,
    pub lcov: Option<PathBuf>,
    pub cycle_limit: Option<u64>,
    pub out_dir: Option<PathBuf>,
    pub time_limit_secs: Option<u64>,
    pub rpc_endpoint: Option<String>,
    pub disable_dependency_checks: bool,
    pub only_init: bool,
    pub deploy_at: Option<String>,
    pub epoch: Option<u64>,
    pub epoch_ms: Option<u64>,
    pub database_url: Option<String>,
    /// `--onchains` (comma-separated package addresses).
    #[serde(default)]
    pub onchain_packages: Vec<String>,
    /// `--histories` as explicit package addresses (preferred over the `histories` file).
    #[serde(default)]
    pub history_addresses: Vec<String>,
    /// `-g/--graphql` fallback for missing dynamic fields (off by default: RAM-snapshot mode).
    #[serde(default)]
    pub graphql: bool,
    /// `--graphql-deployment` fallback during context preparation/deployment for uncached targets.
    #[serde(default)]
    pub graphql_deployment: bool,
    /// `--disable-profit-oracle` (ProceedsOracle). Default false => oracle active.
    #[serde(default)]
    pub disable_profit_oracle: bool,
    /// `--disable-defects-oracle` (BoolJudgement/InfiniteLoop/PrecisionLoss/TypeConversion/Overflow).
    /// Default false => all defect oracles active. TypedBugOracle is always active in Movy.
    #[serde(default)]
    pub disable_defects_oracle: bool,
    /// `--flash-wrapper <cetus|nemo|deepbook|scallop|suilend|navi>`.
    #[serde(default)]
    pub flash_wrapper: Option<String>,
    /// `--pyth-vaa-prefix <hex|utf8>` (4-step Pyth pull PTB prefix).
    #[serde(default)]
    pub pyth_vaa_prefix: Option<String>,
    /// `--machine-output <report.json>` for `movy sui test` (v3 `TestRunReport` JSON).
    #[serde(default)]
    pub machine_output: Option<PathBuf>,
    /// `--machine-output-full-trace` for `movy sui test`.
    #[serde(default)]
    pub machine_output_full_trace: bool,
    /// `--tx <digest>` for `movy sui trace-tx`.
    #[serde(default)]
    pub tx_digest: Option<String>,
    /// `--sequence` for `movy sui trace-tx`.
    #[serde(default)]
    pub trace_sequence: bool,
    /// `--include-modules <mod1,mod2>` scope filter for `movy sui fuzz` (`PKG-33`).
    #[serde(default)]
    pub include_modules: Vec<String>,
    /// `--include-functions <fn1,fn2>` scope filter for `movy sui fuzz` (`PKG-33`).
    #[serde(default)]
    pub include_functions: Vec<String>,
    /// `--include-packages <pkg1,pkg2>` scope filter for `movy sui fuzz` (`PKG-78B`).
    #[serde(default)]
    pub include_packages: Vec<String>,
    /// `--exclude-packages <pkg1,pkg2>` scope filter for `movy sui fuzz` (`PKG-78B`).
    #[serde(default)]
    pub exclude_packages: Vec<String>,
    /// `--exclude-modules <mod1,mod2>` scope filter for `movy sui fuzz` (`PKG-78B`).
    #[serde(default)]
    pub exclude_modules: Vec<String>,
    /// `--include-types <ty1,ty2>` scope filter for `movy sui fuzz`.
    #[serde(default)]
    pub include_types: Vec<String>,
    /// `--exclude-types <ty1,ty2>` scope filter for `movy sui fuzz`.
    #[serde(default)]
    pub exclude_types: Vec<String>,
    /// `--exclude-functions <fn1,fn2>` scope filter for `movy sui fuzz`.
    #[serde(default)]
    pub exclude_functions: Vec<String>,
    /// `--object-mapping <type>/0x<object_id>` entries for `movy sui test` ONLY (PKG-162
    /// Astra-P0 2026-12-29: never `movy sui fuzz`). PKG-162 R4: the real Movy parser
    /// (`movy/src/sui/test.rs` `resolve_object_mapping`) expects `<MoveType>/0x<object_id>`
    /// and validates the object's actual on-store type - a `param=object_id` emission (or a
    /// blind `param/object_id` rewrite) is always a CLI parse error. The real Move type
    /// binding is therefore mandatory; a missing binding fails closed at build time.
    #[serde(default)]
    pub object_mappings: Vec<MovyObjectMapping>,
}

/// PKG-162 R4: one `movy sui test --object-mapping <type>/0x<object_id>` entry. The
/// upstream CLI maps TYPES to object ids (there is no parameter-name concept in
/// `SuiTestArgs`), so `move_type` is a required, real Move type (e.g. `0x2::sui::SUI`) -
/// never guessed and never a blind rewrite of a legacy parameter name.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct MovyObjectMapping {
    pub move_type: String,
    pub object_id: String,
}

/// Precision CLI options for Asymptotic `sui-prover` (`PKG-33`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SuiProverRunOptions {
    #[serde(default)]
    pub functions: Vec<String>,
    #[serde(default)]
    pub modules: Vec<String>,
    /// LLM error explanation (`--explain`) requires `OPENAI_API_KEY` and panics in `llm_explain.rs`
    /// when unset; defaults strictly to `false` for deterministic headless verification.
    #[serde(default)]
    pub explain: bool,
    #[serde(default = "default_split_paths")]
    pub split_paths: Option<usize>,
    #[serde(default = "default_true_flag")]
    pub use_array_theory: bool,
    #[serde(default = "default_true_flag")]
    pub skip_fun_no_abort: bool,
    #[serde(default = "default_prover_timeout_secs")]
    pub timeout_secs: u64,
}

fn default_true_flag() -> bool {
    true
}

fn default_split_paths() -> Option<usize> {
    Some(4)
}

fn default_prover_timeout_secs() -> u64 {
    120
}

impl Default for SuiProverRunOptions {
    fn default() -> Self {
        Self {
            functions: Vec::new(),
            modules: Vec::new(),
            explain: false,
            split_paths: Some(4),
            use_array_theory: true,
            skip_fun_no_abort: true,
            timeout_secs: 120,
        }
    }
}

/// Valid `--flash-wrapper` venues accepted by the in-tree Movy `FlashWrapper::from_venue`.
pub const MOVY_FLASH_WRAPPER_VENUES: [&str; 6] =
    ["cetus", "nemo", "deepbook", "scallop", "suilend", "navi"];

/// Reads Sui addresses from either a comma/whitespace separated literal or a file with such tokens.
/// Only `0x`-prefixed hex tokens are kept, so paths are never passed where Movy expects addresses.
pub fn resolve_movy_address_list(spec: &Path) -> Vec<String> {
    let raw = if spec.is_file() {
        std::fs::read_to_string(spec).unwrap_or_default()
    } else {
        spec.display().to_string()
    };
    raw.split(|c: char| c == ',' || c.is_whitespace())
        .map(|t| t.trim().trim_matches('"'))
        .filter(|t| {
            t.len() > 2
                && (t.starts_with("0x") || t.starts_with("0X"))
                && t[2..].chars().all(|c| c.is_ascii_hexdigit())
        })
        .map(|t| t.to_lowercase())
        .collect()
}

/// Resolved Move target package, persistent Movy snapshot files, seed file, and PARALLAX gRPC endpoint.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ResolvedTargetContext {
    pub target_name: String,
    pub package_path: PathBuf,
    pub snapshot_dir: Option<PathBuf>,
    pub env_bin_path: Option<PathBuf>,
    pub fuzz_meta_path: Option<PathBuf>,
    pub seed_path: Option<PathBuf>,
    pub parallax_rpc: String,
    pub checkpoint: u64,
}

pub struct VmExecutionBridge {
    pub workspace_root: PathBuf,
}

impl Default for VmExecutionBridge {
    fn default() -> Self {
        Self {
            workspace_root: PathBuf::from("."),
        }
    }
}

impl VmExecutionBridge {
    pub fn new(workspace_root: impl Into<PathBuf>) -> Self {
        Self {
            workspace_root: workspace_root.into(),
        }
    }

    fn collect_files_recursive(
        dir: &Path,
        ext: &str,
        skip_dirs: &[&str],
        out: &mut Vec<PathBuf>,
        depth: usize,
    ) {
        if depth > 6 || !dir.is_dir() {
            return;
        }
        if let Ok(entries) = std::fs::read_dir(dir) {
            for entry in entries.flatten() {
                let p = entry.path();
                if p.is_dir() {
                    let name = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
                    if skip_dirs.iter().any(|s| name.eq_ignore_ascii_case(s))
                        || name.starts_with('.')
                    {
                        continue;
                    }
                    Self::collect_files_recursive(&p, ext, skip_dirs, out, depth + 1);
                } else if p
                    .extension()
                    .and_then(|e| e.to_str())
                    .map(|e| e.eq_ignore_ascii_case(ext))
                    .unwrap_or(false)
                {
                    out.push(p);
                }
            }
        }
    }

    /// Discovers real `*.move` source modules under `<pkg>/sources` (or fallback under `<pkg>`).
    pub fn discover_move_source_files(package_path: &Path) -> Vec<PathBuf> {
        let mut files = Vec::new();
        if package_path.is_file() {
            if package_path.extension().and_then(|e| e.to_str()) == Some("move") {
                files.push(package_path.to_path_buf());
            }
            return files;
        }
        let sources_dir = package_path.join("sources");
        if sources_dir.is_dir() {
            Self::collect_files_recursive(
                &sources_dir,
                "move",
                &["build", "tests", "specs"],
                &mut files,
                0,
            );
        }
        if files.is_empty() {
            Self::collect_files_recursive(
                package_path,
                "move",
                &["build", "tests", "specs", "dependencies"],
                &mut files,
                0,
            );
        }
        files.sort();
        files
    }

    /// Returns true if a `.mv` bytecode file starts with genuine Move compiled module magic (`0xa11ceb0b`) rather than `0xdeadc0de`.
    pub fn has_valid_move_magic(path: &Path) -> bool {
        RevelaDecompilerAdapter::has_valid_move_magic(path)
    }

    /// Maps a Move target package path to canonical Sui Mainnet package address prefixes in `defi_mainnet_mv`.
    pub fn protocol_mainnet_mv_prefixes(package_path: &Path) -> &'static [&'static str] {
        let lower = package_path.to_string_lossy().to_lowercase();
        if lower.contains("cetus") {
            &["0x1eabed72", "0x714a63a0", "0x75b2e9ec", "0x260693ec"]
        } else if lower.contains("deepbook") {
            &[
                "0x000000000000000000000000000000000000000000000000000000000000dee9",
                "0x2c8d603b",
                "0x0e735f8c",
                "0xe0917b74",
                "0x0625dc2c",
            ]
        } else if lower.contains("navi") {
            &["0xee004123", "0xc2d49bf5", "0xa99b8952", "0xd899cf7d"]
        } else if lower.contains("scallop") {
            &["0xefe8b36d"]
        } else if lower.contains("suilend") {
            &["0xf95b0614"]
        } else if lower.contains("aftermath") {
            &["0xefe170ec"]
        } else if lower.contains("turbos") {
            &["0x91bfbc38", "0x91bf63da"]
        } else if lower.contains("bucket") {
            &["0xce7ff77a"]
        } else if lower.contains("kriya") {
            &["0xa0eba10b"]
        } else if lower.contains("wormhole") {
            &["0x5306f64e", "0x26efee2b"]
        } else if lower.contains("supra") {
            &["0x506a6f14"]
        } else if lower.contains("switchboard") {
            &["0x08d79f4d", "0x42f2b380", "0xe6717fb7"]
        } else if lower.contains("x_oracle") || lower.contains("oracle") {
            &["0x1478a432", "0xbf926dd6"]
        } else if lower.contains("pyth") {
            &["0x04e20ddf", "0x8d97f1cd", "0xefbfd064", "0x00b53b0f"]
        } else {
            &[]
        }
    }

    /// Joins a root string (POSIX or native) with a forward-slash relative path without introducing
    /// mixed backslashes into POSIX VM paths during cross-platform tests.
    pub fn join_shadow_root(root: &str, rel: &str) -> String {
        let r = root.trim().trim_end_matches(['/', '\\']);
        let sub = rel.trim().trim_start_matches(['/', '\\']);
        if r.starts_with('/') {
            if sub.is_empty() {
                r.to_string()
            } else {
                format!("{}/{}", r, sub)
            }
        } else if sub.is_empty() {
            r.to_string()
        } else {
            PathBuf::from(r).join(sub).display().to_string()
        }
    }

    /// Central `SHADOW_DATA_ROOT` resolver (Env -> canonical `/srv/shadow/prod`).
    pub fn resolve_shadow_data_root() -> String {
        if let Ok(v) = std::env::var("SHADOW_DATA_ROOT") {
            let trimmed = v.trim();
            if !trimmed.is_empty() {
                return trimmed.trim_end_matches(['/', '\\']).to_string();
            }
        }
        if Path::new("/srv/shadow/prod").is_dir() {
            return "/srv/shadow/prod".to_string();
        }
        "/srv/shadow/prod".to_string()
    }

    /// Central `SHADOW_UPSTREAM_ROOT` resolver (Env -> `/srv/shadow/prod/repo/external_frameworks`).
    pub fn resolve_shadow_upstream_root() -> String {
        if let Ok(v) = std::env::var("SHADOW_UPSTREAM_ROOT") {
            let trimmed = v.trim();
            if !trimmed.is_empty() {
                return trimmed.trim_end_matches(['/', '\\']).to_string();
            }
        }
        if Path::new("/srv/shadow/prod/repo/external_frameworks").is_dir() {
            return "/srv/shadow/prod/repo/external_frameworks".to_string();
        }
        if Path::new("/srv/shadow/prod").is_dir() {
            return "/srv/shadow/prod/repo/external_frameworks".to_string();
        }
        Self::join_shadow_root(&Self::resolve_shadow_data_root(), "upstream_frameworks")
    }

    /// Central `SHADOW_BIN_ROOT` resolver (delegating to `storage_router::resolve_bin_dir()` unless `SHADOW_BIN_ROOT` overrides).
    pub fn resolve_shadow_bin_root() -> String {
        if let Ok(v) = std::env::var("SHADOW_BIN_ROOT") {
            let trimmed = v.trim();
            if !trimmed.is_empty() {
                return trimmed.trim_end_matches(['/', '\\']).to_string();
            }
        }
        crate::storage_router::resolve_bin_dir()
            .to_string_lossy()
            .trim_end_matches(['/', '\\'])
            .to_string()
    }

    /// Central durable `SHADOW_IPC_ROOT` resolver (`SHADOW_IPC_ROOT` / `SHADOW_IPC_DIR` -> `/srv/shadow/prod/ipc`).
    pub fn resolve_shadow_ipc_root() -> String {
        for key in ["SHADOW_IPC_ROOT", "SHADOW_IPC_DIR"] {
            if let Ok(v) = std::env::var(key) {
                let trimmed = v.trim();
                if !trimmed.is_empty() {
                    return trimmed.trim_end_matches(['/', '\\']).to_string();
                }
            }
        }
        crate::storage_router::resolve_shadow_ipc_root()
            .to_string_lossy()
            .trim_end_matches(['/', '\\'])
            .to_string()
    }

    /// Dynamically resolves compact Movy snapshot directories under `resolve_movy_runs_dir()` (Azure-first, no hardcoded GCP paths).
    pub fn resolve_compact_snapshot_dirs() -> Vec<String> {
        let movy_runs_root = crate::storage_router::resolve_movy_runs_dir()
            .to_string_lossy()
            .replace('\\', "/");
        const TARGETS: [&str; 6] = [
            "navi_prime",
            "scallop_protocol",
            "suilend",
            "x_oracle",
            "deepbook",
            "cetus_clmm",
        ];
        TARGETS
            .iter()
            .map(|t| Self::join_shadow_root(&movy_runs_root, &format!("{}/output_latest", t)))
            .collect()
    }

    /// Discovers compiled Mainnet `*.mv` modules matching the package's protocol prefix inside
    /// `${SHADOW_MOVE_TARGETS_DIR}/defi_mainnet_mv`, `/srv/shadow/ref/move_targets/defi_mainnet_mv`,
    /// `${SHADOW_DATA_ROOT}/move_targets/defi_mainnet_mv`, and `/mnt/ro/heavy100/defi_mainnet_mv`
    /// (merging directories and deduplicating by filename), filtering strictly to valid `0xa11ceb0b` Move magic.
    pub fn discover_mainnet_protocol_bytecodes(package_path: &Path) -> Vec<PathBuf> {
        let prefixes = Self::protocol_mainnet_mv_prefixes(package_path);
        if prefixes.is_empty() {
            return Vec::new();
        }
        let mut matched = Vec::new();
        let mut seen_names = std::collections::HashSet::new();
        let primary_mv_dir =
            crate::storage_router::resolve_move_targets_dir().join("defi_mainnet_mv");
        let data_mv_dir = Self::join_shadow_root(
            &Self::resolve_shadow_data_root(),
            "move_targets/defi_mainnet_mv",
        );
        for dir in [
            primary_mv_dir.as_path(),
            Path::new("/srv/shadow/ref/move_targets/defi_mainnet_mv"),
            Path::new(data_mv_dir.as_str()),
            Path::new("/mnt/ro/heavy100/defi_mainnet_mv"),
        ] {
            if !dir.is_dir() {
                continue;
            }
            if let Ok(entries) = std::fs::read_dir(dir) {
                for entry in entries.flatten() {
                    let p = entry.path();
                    if !p.is_file() {
                        continue;
                    }
                    let is_mv = p
                        .extension()
                        .and_then(|e| e.to_str())
                        .map(|e| e.eq_ignore_ascii_case("mv"))
                        .unwrap_or(false);
                    if !is_mv || !Self::has_valid_move_magic(&p) {
                        continue;
                    }
                    let fname = p
                        .file_name()
                        .and_then(|n| n.to_str())
                        .unwrap_or("")
                        .to_lowercase();
                    if prefixes.iter().any(|pref| fname.starts_with(pref))
                        && seen_names.insert(fname)
                    {
                        matched.push(p);
                    }
                }
            }
        }
        matched.sort();
        matched
    }

    /// Discovers compiled `*.mv` Move bytecode modules under `<pkg>/build/**/bytecode_modules` or `<pkg>`,
    /// plus Mainnet `defi_mainnet_mv` protocol modules when available, filtering strictly to genuine `0xa11ceb0b`
    /// Move v6 bytecode magic and falling back to `/srv/shadow/prod/tmp/shadow_canary_pkg/build`.
    pub fn discover_move_bytecode_files(package_path: &Path) -> Vec<PathBuf> {
        let mut raw_files = Vec::new();
        if !package_path.exists() {
            return raw_files;
        }
        if package_path.is_file() {
            if package_path.extension().and_then(|e| e.to_str()) == Some("mv")
                && Self::has_valid_move_magic(package_path)
            {
                raw_files.push(package_path.to_path_buf());
            }
            return raw_files;
        }
        let build_dir = package_path.join("build");
        if build_dir.is_dir() {
            Self::collect_files_recursive(
                &build_dir,
                "mv",
                &["dependencies", "source_maps", "locks"],
                &mut raw_files,
                0,
            );
        }
        if raw_files.is_empty() {
            Self::collect_files_recursive(package_path, "mv", &["dependencies"], &mut raw_files, 0);
        }
        raw_files.sort();
        let local_valid: Vec<PathBuf> = raw_files
            .iter()
            .filter(|p| Self::has_valid_move_magic(p))
            .cloned()
            .collect();
        let mainnet_mv = Self::discover_mainnet_protocol_bytecodes(package_path);

        let mut combined = Vec::new();
        if package_path.to_string_lossy().contains("move_targets") && !mainnet_mv.is_empty() {
            combined.extend(mainnet_mv);
            combined.extend(local_valid);
        } else if !local_valid.is_empty() {
            combined.extend(local_valid);
            combined.extend(mainnet_mv);
        } else if !mainnet_mv.is_empty() {
            combined.extend(mainnet_mv);
        }
        // Fail closed when neither local nor mainnet target `.mv` bytecodes pass `0xa11ceb0b` magic:
        // NEVER fall back to unfiltered/corrupt `raw_files` (which would cause `revela` BAD_MAGIC exit=101)
        // and NEVER silently fall back to `/srv/shadow/prod/tmp/shadow_canary_pkg/build`.
        combined
    }

    /// Resolves the concrete Move package directory containing `Move.toml` for `package_path`.
    /// Supports monorepo roots (e.g. `deepbookv3/packages/deepbook` or `cetus-clmm-interface/sui/cetus_clmm`)
    /// up to depth 3 while skipping build/test/fixture/dependency directories.
    pub fn resolve_move_package_root_with_manifest(package_path: &Path) -> Option<PathBuf> {
        if !package_path.exists() {
            return None;
        }
        if package_path.is_file() {
            let parent = package_path.parent()?;
            return if parent.join("Move.toml").is_file() {
                Some(parent.to_path_buf())
            } else {
                None
            };
        }
        if package_path.join("Move.toml").is_file() {
            return Some(package_path.to_path_buf());
        }

        const SKIP_DIRS: &[&str] = &[
            "build",
            "target",
            ".git",
            "node_modules",
            "dependencies",
            "source_maps",
            "locks",
            "tests",
            "test",
            "mocks",
            "fixtures",
            "examples",
            "docs",
        ];

        fn walk_for_manifest(
            dir: &Path,
            depth: usize,
            max_depth: usize,
            out: &mut Vec<(usize, PathBuf)>,
        ) {
            if depth > max_depth {
                return;
            }
            let Ok(entries) = std::fs::read_dir(dir) else {
                return;
            };
            let mut subdirs = Vec::new();
            for entry in entries.flatten() {
                let path = entry.path();
                if !path.is_dir() {
                    continue;
                }
                let Some(name) = path.file_name().and_then(|s| s.to_str()) else {
                    continue;
                };
                let lc = name.to_ascii_lowercase();
                if lc.starts_with('.') || SKIP_DIRS.contains(&lc.as_str()) {
                    continue;
                }
                if path.join("Move.toml").is_file() {
                    out.push((depth, path.clone()));
                } else if depth < max_depth {
                    subdirs.push(path);
                }
            }
            subdirs.sort();
            for sub in subdirs {
                walk_for_manifest(&sub, depth + 1, max_depth, out);
            }
        }

        let mut found = Vec::new();
        walk_for_manifest(package_path, 1, 3, &mut found);
        if found.is_empty() {
            return None;
        }

        let root_hint = package_path
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("")
            .to_ascii_lowercase()
            .chars()
            .filter(|c| c.is_ascii_alphanumeric())
            .collect::<String>();

        found.sort_by(|(da, pa), (db, pb)| {
            let name_match = |p: &Path| -> bool {
                if root_hint.is_empty() {
                    return false;
                }
                let seg = p
                    .file_name()
                    .and_then(|s| s.to_str())
                    .unwrap_or("")
                    .to_ascii_lowercase()
                    .chars()
                    .filter(|c| c.is_ascii_alphanumeric())
                    .collect::<String>();
                !seg.is_empty() && (root_hint.contains(&seg) || seg.contains(&root_hint))
            };
            da.cmp(db)
                .then_with(|| name_match(pb).cmp(&name_match(pa)))
                .then_with(|| pa.cmp(pb))
        });

        found.into_iter().next().map(|(_, p)| p)
    }

    /// Formats a local SQLite path as an absolute `sqlite:///...?mode=rwc` URL suitable for SQLx/Movy.
    pub fn format_sqlite_rwc_url(db_path: &Path) -> String {
        let abs = if db_path.is_absolute() {
            db_path.to_path_buf()
        } else {
            std::env::current_dir()
                .map(|cwd| cwd.join(db_path))
                .unwrap_or_else(|_| db_path.to_path_buf())
        };
        let normalized = abs.to_string_lossy().replace('\\', "/");
        if normalized.starts_with('/') {
            format!("sqlite://{}?mode=rwc", normalized)
        } else {
            format!("sqlite:///{}?mode=rwc", normalized)
        }
    }

    /// Resolves protocol/mission names to real non-mock VM/local Move packages, Movy `output_latest` snapshots,
    /// concrete replay seeds, and PARALLAX HTTP/2 Tonic gRPC endpoints (`:9002` / `:9005`).
    pub fn resolve_target_package_and_snapshot(
        protocol_or_pkg: &str,
        fallback_pkg: &Path,
    ) -> ResolvedTargetContext {
        let targets_root = crate::storage_router::resolve_move_targets_dir();
        Self::resolve_target_package_and_snapshot_with_vm_root(
            protocol_or_pkg,
            fallback_pkg,
            &targets_root,
        )
    }

    /// Testable core resolver that strictly isolates production targets from `*_defensive_audit`
    /// calibration harnesses (only selecting `*_defensive_audit` when explicitly requested) and
    /// never silently remaps unknown protocols to `cetus_clmm`.
    pub fn resolve_target_package_and_snapshot_with_vm_root(
        protocol_or_pkg: &str,
        fallback_pkg: &Path,
        vm_targets_root: &Path,
    ) -> ResolvedTargetContext {
        let norm = protocol_or_pkg.trim().to_lowercase();
        let explicit_audit = norm.contains("defensive_audit") || norm.contains("calibration");
        let ep_9002 = GrpcEndpointKind::Checkpoint339738000Port9002;
        let env_rpc = std::env::var("SHADOW_PARALLAX_GRPC_URL")
            .ok()
            .or_else(|| std::env::var("SHADOW_PARALLAX_GRPC_ENDPOINT").ok())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty());
        let env_cp = std::env::var("SHADOW_PARALLAX_CHECKPOINT")
            .ok()
            .and_then(|s| s.trim().parse::<u64>().ok())
            .filter(|&cp| cp > 0);
        let default_rpc = env_rpc.unwrap_or_else(|| ep_9002.uri());
        let default_cp = env_cp.unwrap_or(LIVE_FORK_FALLBACK_CHECKPOINT);
        // NEVER silently redirect production `navi_prime` / `suilend` to synthetic `*_defensive_audit` harnesses!
        let navi_dir = if explicit_audit {
            "navi_prime_defensive_audit"
        } else {
            "navi_prime"
        };
        let suilend_dir = if explicit_audit {
            "suilend_defensive_audit"
        } else {
            "suilend"
        };
        let unknown_slug: String = {
            let mut slug: String = norm
                .chars()
                .map(|c| if c.is_ascii_alphanumeric() { c } else { '_' })
                .collect();
            while slug.contains("__") {
                slug = slug.replace("__", "_");
            }
            let trimmed = slug.trim_matches('_').to_string();
            if trimmed.is_empty() {
                "unknown_target".to_string()
            } else {
                trimmed
            }
        };
        // F-45: Route all live protocols to canonical `:9005` (`cp=341905794`, with env override).
        let (target_name, move_dir_name, snap_dir_name, rpc, cp): (&str, &str, &str, &str, u64) =
            if norm.contains("cetus") {
                (
                    "cetus_clmm",
                    "cetus_clmm",
                    "cetus_clmm",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("deepbook") {
                (
                    "deepbook",
                    "deepbook",
                    "deepbook",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("navi") {
                (
                    "navi_prime",
                    navi_dir,
                    "navi_prime",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("scallop") {
                (
                    "scallop_protocol",
                    "scallop_protocol",
                    "scallop_protocol",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("suilend") {
                (
                    "suilend",
                    suilend_dir,
                    "suilend",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("wormhole") {
                (
                    "wormhole_bridge",
                    "wormhole_bridge",
                    "wormhole_bridge",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("kriya") || norm.contains("krya") {
                ("kriya", "kriya", "kriya", default_rpc.as_str(), default_cp)
            } else if norm.contains("bluefin") {
                (
                    "bluefin",
                    "bluefin",
                    "bluefin",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("flowx") {
                ("flowx", "flowx", "flowx", default_rpc.as_str(), default_cp)
            } else if norm.contains("sui_x_oracle") || norm.contains("x_oracle_rules") {
                (
                    "sui_x_oracle_rules",
                    "sui_x_oracle",
                    "sui_x_oracle_rules",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("pyth") {
                (
                    "pyth_oracle",
                    "pyth_oracle",
                    "sui_x_oracle_rules",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("supra") {
                (
                    "supra_oracle",
                    "supra_oracle",
                    "sui_x_oracle_rules",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("switchboard") {
                (
                    "switchboard_oracle",
                    "switchboard_oracle",
                    "sui_x_oracle_rules",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("x_oracle") || norm.contains("oracle") {
                (
                    "x_oracle",
                    "x_oracle",
                    "x_oracle",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("turbos") {
                (
                    "turbos",
                    "turbos",
                    "turbos_bucket_aftermath",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("bucket") {
                (
                    "bucket",
                    "bucket",
                    "turbos_bucket_aftermath",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("aftermath") {
                (
                    "aftermath",
                    "aftermath",
                    "turbos_bucket_aftermath",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("typus") {
                ("typus", "typus", "typus", default_rpc.as_str(), default_cp)
            } else if norm.contains("nemo") {
                ("nemo", "nemo", "nemo", default_rpc.as_str(), default_cp)
            } else if norm.contains("haedal") {
                (
                    "haedal",
                    "haedal",
                    "haedal",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("volo") {
                ("volo", "volo", "volo", default_rpc.as_str(), default_cp)
            } else if norm.contains("triplet1") {
                (
                    "triplet1_cetus_navi_deepbook",
                    "cetus_clmm",
                    "triplet1_cetus_navi_deepbook",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else if norm.contains("triplet2") {
                (
                    "triplet2_scallop_suilend_xoracle",
                    "scallop_protocol",
                    "triplet2_scallop_suilend_xoracle",
                    default_rpc.as_str(),
                    default_cp,
                )
            } else {
                // Fail-closed: preserve the unknown protocol's own slug instead of silently remapping to `cetus_clmm`.
                (
                    unknown_slug.as_str(),
                    unknown_slug.as_str(),
                    unknown_slug.as_str(),
                    default_rpc.as_str(),
                    default_cp,
                )
            };

        let vm_move_path = vm_targets_root.join(move_dir_name);
        let local_pkg_path = PathBuf::from("packages").join(move_dir_name);
        let lower_dir = move_dir_name.to_lowercase();
        let ext_fallback = [
            (
                lower_dir.contains("cetus"),
                "external_frameworks/cetus-clmm-interface/sui",
            ),
            (
                lower_dir.contains("deepbook"),
                "external_frameworks/deepbookv3/packages",
            ),
            (
                lower_dir.contains("oracle") || lower_dir.contains("pyth"),
                "external_frameworks/sui-lending-protocol/contracts/sui_x_oracle",
            ),
            (
                lower_dir.contains("navi")
                    || lower_dir.contains("lending")
                    || lower_dir.contains("scallop")
                    || lower_dir.contains("suilend"),
                "external_frameworks/sui-lending-protocol/contracts",
            ),
        ]
        .into_iter()
        .filter(|(matched, _)| *matched)
        .map(|(_, rel)| PathBuf::from(rel))
        .find(|p| p.exists());
        let fallback_ok = fallback_pkg.exists()
            && !fallback_pkg
                .to_string_lossy()
                .to_lowercase()
                .contains("mock")
            && !fallback_pkg
                .to_string_lossy()
                .to_lowercase()
                .contains("canary");

        let package_path = if vm_move_path.join("Move.toml").exists() || vm_move_path.exists() {
            vm_move_path
        } else if fallback_ok {
            fallback_pkg.to_path_buf()
        } else if local_pkg_path.exists() {
            local_pkg_path
        } else if let Some(ext_path) = ext_fallback {
            ext_path
        } else if fallback_pkg
            .to_string_lossy()
            .to_lowercase()
            .contains("mock")
            || fallback_pkg
                .to_string_lossy()
                .to_lowercase()
                .contains("canary")
        {
            vm_move_path
        } else {
            fallback_pkg.to_path_buf()
        };

        let cand_snap = PathBuf::from(Self::join_shadow_root(
            &Self::resolve_shadow_data_root(),
            "movy_runs",
        ))
        .join(snap_dir_name)
        .join("output_latest");
        let snapshot_dir = if cand_snap.is_dir() {
            Some(cand_snap)
        } else {
            None
        };
        let env_bin_path = snapshot_dir
            .as_ref()
            .map(|d| d.join("env.bin"))
            .filter(|p| p.exists());
        let fuzz_meta_path = snapshot_dir
            .as_ref()
            .map(|d| d.join("fuzz_meta.json"))
            .filter(|p| p.exists());

        let select_real_seed_in_dir = |sd: &Path| -> Option<PathBuf> {
            for sub in ["crashes", "corpus", "seeds", "queue"] {
                let sub_dir = sd.join(sub);
                if sub_dir.is_dir() {
                    if let Ok(entries) = std::fs::read_dir(&sub_dir) {
                        let scan_cap = if sub == "queue" { 256usize } else { 1024usize };
                        let mut paths: Vec<PathBuf> = Vec::new();
                        for entry in entries.flatten() {
                            let fname_os = entry.file_name();
                            let name = fname_os.to_string_lossy();
                            if name.starts_with('.')
                                || name.ends_with(".tmp")
                                || name.ends_with(".lock")
                                || name.ends_with(".metadata")
                            {
                                continue;
                            }
                            if !entry.file_type().map(|ft| ft.is_file()).unwrap_or(false) {
                                continue;
                            }
                            if entry.metadata().map(|m| m.len() >= 32).unwrap_or(false) {
                                paths.push(entry.path());
                                if paths.len() >= scan_cap {
                                    break;
                                }
                            }
                        }
                        paths.sort();
                        if let Some(last_seed) = paths.pop() {
                            return Some(last_seed);
                        }
                    }
                }
            }
            None
        };

        let seed_path = snapshot_dir.as_deref().and_then(|sd| {
            Self::find_compact_replay_seed_for_target(sd, "", "")
                .or_else(|| select_real_seed_in_dir(sd))
        });

        ResolvedTargetContext {
            target_name: target_name.to_string(),
            package_path,
            snapshot_dir,
            env_bin_path,
            fuzz_meta_path,
            seed_path,
            parallax_rpc: rpc.to_string(),
            checkpoint: cp,
        }
    }

    /// Resolves a gRPC endpoint URL string into a typed `shadow_adapter_sui_simulation::GrpcEndpointKind`.
    pub fn resolve_grpc_endpoint_kind(endpoint: &str) -> GrpcEndpointKind {
        let trimmed = endpoint.trim();
        if trimmed == CANONICAL_GRPC_PORT_9002 || trimmed.ends_with(":9002") {
            GrpcEndpointKind::Checkpoint339738000Port9002
        } else if trimmed == CANONICAL_GRPC_PORT_9005 || trimmed.ends_with(":9005") {
            GrpcEndpointKind::Checkpoint341905794Port9005
        } else {
            GrpcEndpointKind::Custom(trimmed.to_string())
        }
    }

    /// Probes a PARALLAX Tonic gRPC endpoint using `SuiSimulationClient` HTTP/2 connection preface + SETTINGS check.
    pub fn probe_http2_endpoint_via_adapter(
        endpoint: &str,
        timeout_ms: u64,
    ) -> Result<Http2ProbeReport, SimulationStatus> {
        let client = SuiSimulationClient::new(Self::resolve_grpc_endpoint_kind(endpoint));
        client.probe_http2_endpoint(timeout_ms)
    }

    /// Queries `sui-fork-real status --json --rpc-addr 127.0.0.1:<port>` via `SuiSimulationClient`.
    pub fn check_parallax_fork_status_via_adapter(
        checkpoint_port: u16,
    ) -> Result<ParallaxForkStatus, SimulationStatus> {
        let bin = if Path::new("/usr/local/bin/sui-fork-real").exists() {
            "/usr/local/bin/sui-fork-real"
        } else {
            "sui-fork-real"
        };
        SuiSimulationClient::check_fork_binary_status(bin, checkpoint_port)
    }

    /// Helper to test TCP socket connectivity with a bounded timeout (default 150ms).
    pub fn probe_tcp_endpoint(endpoint: &str, timeout_ms: u64) -> bool {
        let clean = endpoint
            .trim_start_matches("http://")
            .trim_start_matches("https://");
        let host_port = clean.split('/').next().unwrap_or(clean);

        if let Ok(mut addrs) = std::net::ToSocketAddrs::to_socket_addrs(&host_port) {
            if let Some(addr) = addrs.next() {
                return std::net::TcpStream::connect_timeout(
                    &addr,
                    std::time::Duration::from_millis(timeout_ms),
                )
                .is_ok();
            }
        }
        false
    }

    /// Generates a standard SMT-LIB2 QF_BV (BitVector 256 / Q64.64) constraint file,
    /// using caller's actual invariant / violation assertion parameter.
    pub fn generate_smt2_content(
        property_id: &str,
        preconditions: &[String],
        assert_violation: &str,
    ) -> String {
        let mut smt2 = String::new();
        smt2.push_str("; AUTO-GENERATED SMT-LIB2 FORMULA FOR SHADOW SOLVER GATE\n");
        smt2.push_str(&format!("; Property: {}\n", property_id));
        smt2.push_str("(set-logic QF_BV)\n");
        smt2.push_str("(declare-fun pre_val () (_ BitVec 256))\n");
        smt2.push_str("(declare-fun post_val () (_ BitVec 256))\n");
        smt2.push_str("(declare-fun shift () (_ BitVec 256))\n");

        for (idx, pre) in preconditions.iter().enumerate() {
            smt2.push_str(&format!("; Precondition {}: {}\n", idx, pre));
        }

        smt2.push_str("; Invariant violation condition (Check for SAT counterexample):\n");
        smt2.push_str(&format!("; Assert: {}\n", assert_violation));

        let trimmed = assert_violation.trim();
        if trimmed.starts_with("(assert") {
            smt2.push_str(&format!("{}\n", trimmed));
        } else if trimmed.starts_with('(') {
            smt2.push_str(&format!("(assert {})\n", trimmed));
        } else if trimmed == "post_val >= pre_val" {
            smt2.push_str("(assert (bvult post_val pre_val))\n");
        } else if trimmed.contains("post_debt") {
            smt2.push_str("(declare-fun post_debt () (_ BitVec 256))\n");
            smt2.push_str("(declare-fun min_dust () (_ BitVec 256))\n");
            smt2.push_str(
                "(assert (and (bvugt post_debt (_ bv0 256)) (bvult post_debt min_dust)))\n",
            );
        } else {
            smt2.push_str(&format!(
                "(assert (not (bvuge post_val pre_val)))\n; violated: {}\n",
                trimmed
            ));
        }

        smt2.push_str("(check-sat)\n");
        smt2.push_str("(get-model)\n");
        smt2
    }

    /// Execute a solver with a bounded lifetime and fail closed on indeterminate output.
    pub async fn run_solver_command(
        executable: &str,
        args: &[&str],
        smt2_path: &Path,
        timeout: std::time::Duration,
    ) -> Result<SmtSolverResult, std::io::Error> {
        let start = std::time::Instant::now();
        let output = tokio::time::timeout(
            timeout,
            tokio::process::Command::new(executable)
                .args(args)
                .arg(smt2_path)
                .kill_on_drop(true)
                .output(),
        )
        .await
        .map_err(|_| {
            std::io::Error::new(std::io::ErrorKind::TimedOut, "solver timed out; no verdict")
        })??;

        let stdout = String::from_utf8_lossy(&output.stdout).to_string();
        let verified =
            crate::prover_smt::ProverSmtRunner::parse_smt_verdict(output.status.success(), &stdout)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
        Ok(SmtSolverResult {
            is_sat: !verified,
            model_output: stdout,
            solver_backend: executable.to_string(),
            duration_ms: start.elapsed().as_millis() as u64,
        })
    }

    /// PKG-148: non-blocking directory probe (`tokio::fs::metadata`) with exactly the
    /// `Path::is_dir()` semantics (`false` on any error). Shared by the async daemon path
    /// probes in `main.rs` so no blocking `is_dir()` remains on the async runtime.
    pub async fn path_is_dir_async(path: &Path) -> bool {
        tokio::fs::metadata(path)
            .await
            .map(|m| m.is_dir())
            .unwrap_or(false)
    }

    /// PKG-148: non-blocking file probe (`tokio::fs::metadata`) with exactly the
    /// `Path::is_file()` semantics (`false` on any error). Shared by the async daemon path
    /// probes in `main.rs` so no blocking `is_file()` remains on the async runtime.
    pub async fn path_is_file_async(path: &Path) -> bool {
        tokio::fs::metadata(path)
            .await
            .map(|m| m.is_file())
            .unwrap_or(false)
    }

    pub async fn run_z3_solver(smt2_path: &Path) -> Result<SmtSolverResult, std::io::Error> {
        let z3_bin = tokio::task::spawn_blocking(|| resolve_z3_binary("z3"))
            .await
            .unwrap_or_else(|_| "z3".to_string());
        Self::run_solver_command(
            &z3_bin,
            &["-smt2"],
            smt2_path,
            std::time::Duration::from_secs(180),
        )
        .await
    }

    pub async fn run_cvc5_solver(smt2_path: &Path) -> Result<SmtSolverResult, std::io::Error> {
        let cvc5_bin = tokio::task::spawn_blocking(|| resolve_cvc5_binary("cvc5"))
            .await
            .ok()
            .flatten()
            .unwrap_or_else(|| "cvc5".to_string());
        match Self::run_solver_command(
            &cvc5_bin,
            &[
                "--lang=smt2",
                "--bv-sat-solver=cryptominisat",
                "--produce-models",
            ],
            smt2_path,
            std::time::Duration::from_secs(180),
        )
        .await
        {
            Ok(res) => Ok(res),
            Err(_) => {
                Self::run_solver_command(
                    &cvc5_bin,
                    &["--lang=smt2", "--produce-models"],
                    smt2_path,
                    std::time::Duration::from_secs(180),
                )
                .await
            }
        }
    }

    /// Computes the SHA-256 hex digest of a single file on disk, or an explicit `"unreadable_or_missing"` marker.
    pub fn compute_file_sha256(path: &Path) -> String {
        use sha2::Digest;
        match std::fs::read(path) {
            Ok(bytes) => {
                let mut hasher = sha2::Sha256::new();
                hasher.update(&bytes);
                format!("{:x}", hasher.finalize())
            }
            Err(_) => "unreadable_or_missing".to_string(),
        }
    }

    /// Computes deterministic sorted bytecode digest across `.mv` modules via `SuiCompilerAdapter`.
    pub fn compute_package_bytecode_digest(
        package_path: &Path,
    ) -> Result<String, CompilerAdapterStatus> {
        let mv_paths = Self::discover_move_bytecode_files(package_path);
        if mv_paths.is_empty() {
            return SuiCompilerAdapter::compute_package_digest_from_dir(package_path);
        }
        let mut owned: Vec<(String, Vec<u8>)> = Vec::new();
        for mv in mv_paths.into_iter().take(64) {
            if let Ok(bytes) = std::fs::read(&mv) {
                let name = mv
                    .file_stem()
                    .and_then(|s| s.to_str())
                    .unwrap_or("module")
                    .to_string();
                owned.push((name, bytes));
            }
        }
        if owned.is_empty() {
            return Err(CompilerAdapterStatus::BuildFailed(format!(
                "no readable .mv modules under {}",
                package_path.display()
            )));
        }
        let refs: Vec<(&str, &[u8])> = owned
            .iter()
            .map(|(n, b)| (n.as_str(), b.as_slice()))
            .collect();
        Ok(SuiCompilerAdapter::compute_package_digest(&refs))
    }

    /// Compiles a Move package via `SuiCompilerAdapter` (`sui move build --lint --path <pkg>`).
    pub async fn run_sui_compiler_build(
        package_path: &Path,
        extra_args: &[&str],
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let pkg = package_path.to_path_buf();
        let mut extra: Vec<String> = Vec::new();
        for &arg in extra_args {
            if arg != "--offline"
                && arg != "--skip-fetch-latest-git-deps"
                && !extra.iter().any(|a| a == arg)
            {
                extra.push(arg.to_string());
            }
        }
        if !extra.iter().any(|a| a == "--lint") {
            extra.push("--lint".to_string());
        }
        let bin = if tokio::fs::try_exists("/usr/local/bin/sui")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/sui".to_string()
        } else {
            "sui".to_string()
        };

        let res = tokio::task::spawn_blocking(move || {
            let adapter = SuiCompilerAdapter::new(bin);
            let refs: Vec<&str> = extra.iter().map(|s| s.as_str()).collect();
            match adapter.execute_build(&pkg, &refs) {
                Err(CompilerAdapterStatus::BuildFailed(ref msg))
                    if msg.contains("unexpected argument '--offline'") =>
                {
                    let no_offline: Vec<&str> = extra
                        .iter()
                        .filter(|a| a.as_str() != "--offline")
                        .map(|s| s.as_str())
                        .collect();
                    adapter.execute_build(&pkg, &no_offline)
                }
                other => other,
            }
        })
        .await
        .map_err(|e| std::io::Error::other(e.to_string()))?;

        let duration_ms = start.elapsed().as_millis() as u64;
        match res {
            Ok(artifact) => Ok(ProcessRunResult {
                exit_code: 0,
                stdout: serde_json::to_string(&artifact).unwrap_or_default(),
                stderr: String::new(),
                duration_ms,
            }),
            Err(CompilerAdapterStatus::ToolUnavailable(msg)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: {}", msg),
                duration_ms,
            }),
            Err(CompilerAdapterStatus::BuildFailed(msg)) => Ok(ProcessRunResult {
                exit_code: 1,
                stdout: String::new(),
                stderr: msg,
                duration_ms,
            }),
            Err(CompilerAdapterStatus::Success) => Ok(ProcessRunResult {
                exit_code: 0,
                stdout: String::new(),
                stderr: String::new(),
                duration_ms,
            }),
        }
    }

    /// Computes a deterministic SHA-256 digest over a Move package's `Move.toml`, `sources/*.move`,
    /// and compiled `.mv` modules (folding `SuiCompilerAdapter::compute_package_digest`).
    pub fn compute_package_source_sha256(package_path: &Path) -> String {
        use sha2::Digest;
        let mut hasher = sha2::Sha256::new();
        hasher.update(package_path.to_string_lossy().as_bytes());
        let move_toml = if package_path.is_file() {
            package_path
                .parent()
                .unwrap_or(package_path)
                .join("Move.toml")
        } else {
            package_path.join("Move.toml")
        };
        if let Ok(toml_bytes) = std::fs::read(&move_toml) {
            hasher.update(b"Move.toml:");
            hasher.update(&toml_bytes);
        }
        for src in Self::discover_move_source_files(package_path) {
            if let Ok(bytes) = std::fs::read(&src) {
                if let Some(fname) = src.file_name().and_then(|s| s.to_str()) {
                    hasher.update(fname.as_bytes());
                }
                hasher.update(&bytes);
            }
        }
        let mut mv_owned: Vec<(String, Vec<u8>)> = Vec::new();
        for mv in Self::discover_move_bytecode_files(package_path)
            .into_iter()
            .take(16)
        {
            if let Ok(bytes) = std::fs::read(&mv) {
                let name = mv
                    .file_stem()
                    .and_then(|s| s.to_str())
                    .unwrap_or("module")
                    .to_string();
                mv_owned.push((name, bytes));
            }
        }
        if !mv_owned.is_empty() {
            let refs: Vec<(&str, &[u8])> = mv_owned
                .iter()
                .map(|(n, b)| (n.as_str(), b.as_slice()))
                .collect();
            let pkg_digest = SuiCompilerAdapter::compute_package_digest(&refs);
            hasher.update(pkg_digest.as_bytes());
        }
        format!("{:x}", hasher.finalize())
    }

    /// Classifies the provenance of a Move Prover spec package relative to the requested target package (`F1` / `F2`).
    /// Never allows `_mock` or `_defensive_audit` calibration packages or standalone model specs to masquerade as
    /// production target bytecode proofs.
    pub fn classify_prover_spec_provenance(
        target_package_path: &Path,
        resolved_spec_path: &Path,
    ) -> &'static str {
        let target_lc = target_package_path.to_string_lossy().to_lowercase();
        let spec_lc = resolved_spec_path.to_string_lossy().to_lowercase();
        if target_lc.contains("mock")
            || target_lc.contains("defensive_audit")
            || target_lc.contains("isolated_markets")
            || target_lc.contains("cascading_rounding_drift")
            || target_lc.contains("calibration")
            || spec_lc.contains("mock")
            || spec_lc.contains("defensive_audit")
            || spec_lc.contains("isolated_markets")
            || spec_lc.contains("cascading_rounding_drift")
            || spec_lc.contains("calibration")
        {
            return "CALIBRATION_HARNESS";
        }
        if spec_lc.contains("shadow_companion_specs")
            || spec_lc.contains("shadow_formal_specs")
            || spec_lc.contains("feedback_msl_specs")
        {
            return "MODEL_SPEC_BOUND_TO_TARGET_DIGEST";
        }
        if let Ok(toml_txt) = std::fs::read_to_string(resolved_spec_path.join("Move.toml")) {
            if toml_txt.contains("CALIBRATION_HARNESS") {
                return "CALIBRATION_HARNESS";
            }
            if toml_txt.contains("MODEL_SPEC_BOUND_TO_TARGET_DIGEST") {
                return "MODEL_SPEC_BOUND_TO_TARGET_DIGEST";
            }
        }
        "TARGET_BOUND_COMPANION_SPEC"
    }

    /// Resolves the Move-2024 spec companion package path (`F1`: strict target binding; zero silent fallback of
    /// production DeFi targets onto `navi_prime_mock_specs` or unrelated protocol spec packages).
    pub fn resolve_spec_companion_package(package_path: &Path) -> PathBuf {
        let lower = package_path.to_string_lossy().to_lowercase();
        let target_is_mock = lower.contains("mock") || lower.contains("calibration");

        let sister_pkg_str = format!("{}_specs", package_path.display());
        let sister_pkg = PathBuf::from(&sister_pkg_str);
        if sister_pkg.join("Move.toml").exists() {
            let sister_lc = sister_pkg.to_string_lossy().to_lowercase();
            if target_is_mock || !sister_lc.contains("mock") {
                return sister_pkg;
            }
        }

        let specs_subdir = package_path.join("specs");
        if specs_subdir.join("Move.toml").exists() {
            return specs_subdir;
        }

        let data_root = Self::resolve_shadow_data_root();
        if lower.contains("cetus") && !target_is_mock {
            let cetus_specs = PathBuf::from(Self::join_shadow_root(
                &data_root,
                "move_targets/cetus_clmm_specs",
            ));
            if cetus_specs.join("Move.toml").exists() {
                return cetus_specs;
            }
        }

        // Only explicit mock/calibration targets may resolve to `navi_prime_mock_specs`.
        if target_is_mock && lower.contains("navi") {
            let c1 = Self::join_shadow_root(&data_root, "Shadow1/packages/navi_prime_mock_specs");
            let c2 = Self::join_shadow_root(&data_root, "move_targets/navi_prime_mock_specs");
            for cand in [c1.as_str(), c2.as_str()] {
                let p = PathBuf::from(cand);
                if p.join("Move.toml").exists() {
                    return p;
                }
            }
        }

        package_path.to_path_buf()
    }

    /// Prefers on-disk `<target>_specs` / `cetus_clmm_specs` companion packages matching the target
    /// protocol before falling back to generated dynamic companion specs. PKG-147: centrally
    /// deployed `<target|protocol>_specs` packages under the canonical move_targets root are
    /// probed as well (with the same strict mock/calibration guard, so non-mock targets never
    /// resolve onto mock spec packages).
    pub fn resolve_disk_companion_spec_dir(
        pkg_path: &Path,
        target_name: &str,
        target_protocol: &str,
    ) -> Option<PathBuf> {
        let pkg_lc = pkg_path.to_string_lossy().to_ascii_lowercase();
        let target_is_mock = pkg_lc.contains("mock") || pkg_lc.contains("calibration");

        let resolved = Self::resolve_spec_companion_package(pkg_path);
        if resolved != pkg_path && resolved.join("Move.toml").exists() {
            return Some(resolved);
        }

        let proto_slug = target_protocol
            .trim()
            .to_ascii_lowercase()
            .replace(['-', ' '], "_");
        let target_slug = target_name
            .trim()
            .to_ascii_lowercase()
            .replace(['-', ' '], "_");

        if let Some(parent) = pkg_path.parent() {
            for slug in [&target_slug, &proto_slug] {
                if slug.is_empty() {
                    continue;
                }
                let cand = parent.join(format!("{}_specs", slug));
                let cand_lc = cand.to_string_lossy().to_ascii_lowercase();
                if cand.join("Move.toml").exists() && (target_is_mock || !cand_lc.contains("mock"))
                {
                    return Some(cand);
                }
            }
        }

        // PKG-147: also probe the canonical move_targets root for centrally deployed
        // `<target|protocol>_specs` companion packages, not only sister directories directly
        // next to the target package.
        let move_targets_root = crate::storage_router::resolve_move_targets_dir();
        for slug in [&target_slug, &proto_slug] {
            if slug.is_empty() {
                continue;
            }
            let cand = move_targets_root.join(format!("{}_specs", slug));
            let cand_lc = cand.to_string_lossy().to_ascii_lowercase();
            if cand.join("Move.toml").exists() && (target_is_mock || !cand_lc.contains("mock")) {
                return Some(cand);
            }
        }

        if proto_slug.contains("cetus") && !target_is_mock {
            let resolved_specs =
                crate::storage_router::resolve_move_targets_dir().join("cetus_clmm_specs");
            let data_root_parent = crate::storage_router::resolve_data_root();
            let pkg_specs = data_root_parent
                .parent()
                .unwrap_or(&data_root_parent)
                .join("packages")
                .join("cetus_clmm_specs");
            for p in [
                std::path::PathBuf::from("packages/cetus_clmm_specs"),
                std::path::PathBuf::from("../packages/cetus_clmm_specs"),
                resolved_specs,
                pkg_specs,
                std::path::PathBuf::from("/srv/shadow/ref/move_targets/cetus_clmm_specs"),
                std::path::PathBuf::from("/srv/shadow/prod/repo/packages/cetus_clmm_specs"),
            ] {
                if p.join("Move.toml").exists() {
                    return Some(p);
                }
            }
        }

        None
    }

    /// Extracts `[package] name = "..."` from a target package's `Move.toml`.
    fn parse_move_toml_package_name(pkg_dir: &Path) -> Option<String> {
        let content = std::fs::read_to_string(pkg_dir.join("Move.toml")).ok()?;
        let mut in_package_section = false;
        for line in content.lines() {
            let trimmed = line.trim();
            if trimmed.starts_with('[') {
                in_package_section = trimmed == "[package]";
                continue;
            }
            if in_package_section {
                if let Some((k, v)) = trimmed.split_once('=') {
                    if k.trim() == "name" {
                        let unquoted = v.trim().trim_matches('"').trim_matches('\'').trim();
                        if !unquoted.is_empty()
                            && unquoted
                                .chars()
                                .all(|c| c.is_ascii_alphanumeric() || c == '_')
                        {
                            return Some(unquoted.to_string());
                        }
                    }
                }
            }
        }
        None
    }

    /// Verifies that every `local = "..."` dependency declared in `pkg_dir/Move.toml`
    /// resolves to an existing directory on disk (prevents `os error 2` aborts on targets
    /// like `wormhole_bridge` whose Move.toml points to an uncloned `../../sui/...` path).
    pub fn target_package_local_deps_exist(pkg_dir: &Path) -> bool {
        let Ok(content) = std::fs::read_to_string(pkg_dir.join("Move.toml")) else {
            return false;
        };
        let mut in_deps = false;
        for line in content.lines() {
            let trimmed = line.trim();
            if trimmed.is_empty() || trimmed.starts_with('#') {
                continue;
            }
            if trimmed.starts_with('[') {
                in_deps = trimmed == "[dependencies]" || trimmed == "[dev-dependencies]";
                continue;
            }
            if !in_deps {
                continue;
            }
            if let Some(pos) = trimmed.find("local") {
                let after = trimmed[pos + "local".len()..].trim_start();
                if let Some(after_eq) = after.strip_prefix('=') {
                    let rest = after_eq.trim_start();
                    let quote = rest.chars().next();
                    if matches!(quote, Some('"') | Some('\'')) {
                        let q = quote.unwrap();
                        if let Some(end) = rest[1..].find(q) {
                            let rel = &rest[1..1 + end];
                            if !rel.trim().is_empty() {
                                let dep_path = if Path::new(rel).is_absolute() {
                                    PathBuf::from(rel)
                                } else {
                                    pkg_dir.join(rel)
                                };
                                if !dep_path.is_dir() || !dep_path.join("Move.toml").is_file() {
                                    return false;
                                }
                            }
                        }
                    }
                }
            }
        }
        true
    }

    /// Returns `true` ONLY when a companion spec directory generated for `sui-prover` is
    /// genuinely bound to a real target package dependency (`[TARGET_BOUND_COMPANION_SPEC]`)
    /// rather than a standalone `[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]` or `[CALIBRATION_HARNESS]`.
    pub fn companion_spec_is_target_bound(spec_dir: &Path) -> bool {
        std::fs::read_to_string(spec_dir.join("Move.toml"))
            .map(|c| c.contains("[TARGET_BOUND_COMPANION_SPEC]"))
            .unwrap_or(false)
    }

    /// Resolves `<SHADOW_DATA_ROOT>/tmp_prover/model_specs_quarantine` so non-target-bound
    /// fallback `MODEL_SPEC` / `CALIBRATION_HARNESS` packages never pollute `prover_specs/`.
    pub fn resolve_companion_spec_quarantine_root(data_root: &str) -> PathBuf {
        PathBuf::from(Self::join_shadow_root(
            data_root,
            "tmp_prover/model_specs_quarantine",
        ))
    }

    /// Resolves a canonical protocol package directory when `target_pkg_path` is a slug,
    /// missing path, or lacks intact local dependencies. Probes `${SHADOW_DATA_ROOT}/targets/<proto>`,
    /// `targets/<proto>`, and `external_targets/<proto>` and prefers a directory containing
    /// `Move.toml` with intact local dependencies.
    pub fn resolve_canonical_target_pkg_dir(
        target_pkg_path: &Path,
        target_protocol: &str,
        data_root: &str,
    ) -> PathBuf {
        if target_pkg_path.join("Move.toml").is_file()
            && Self::target_package_local_deps_exist(target_pkg_path)
        {
            return target_pkg_path.to_path_buf();
        }
        let sanitize_proto = |s: &str| -> String {
            let mut out: String = s
                .to_lowercase()
                .chars()
                .map(|c| if c.is_ascii_alphanumeric() { c } else { '_' })
                .collect();
            while out.contains("__") {
                out = out.replace("__", "_");
            }
            out.trim_matches('_').to_string()
        };
        let proto_trim = target_protocol.trim();
        let proto_slug = sanitize_proto(proto_trim);
        let proto_lc = proto_trim.to_ascii_lowercase();
        let mut candidates: Vec<PathBuf> = vec![target_pkg_path.to_path_buf()];
        for name in [proto_trim, proto_lc.as_str(), proto_slug.as_str()] {
            if name.is_empty() {
                continue;
            }
            candidates.push(PathBuf::from(Self::join_shadow_root(
                data_root,
                &format!("targets/{name}"),
            )));
            candidates.push(PathBuf::from(format!("targets/{name}")));
            candidates.push(PathBuf::from(format!("external_targets/{name}")));
            candidates.push(PathBuf::from(format!("../targets/{name}")));
            candidates.push(PathBuf::from(format!("../external_targets/{name}")));
        }
        let mut best_with_toml: Option<PathBuf> = None;
        for cand in candidates {
            if !cand.join("Move.toml").is_file() {
                continue;
            }
            if Self::target_package_local_deps_exist(&cand) {
                return cand;
            }
            if best_with_toml.is_none() {
                best_with_toml = Some(cand);
            }
        }
        best_with_toml.unwrap_or_else(|| target_pkg_path.to_path_buf())
    }

    /// Materializes a target-specific Move-2024 `#[mode(spec), ext(spec(prove, target = ...))]`
    /// companion package for Asymptotic `sui-prover` + Boogie + Z3 (`F2`).
    ///
    /// - When the resolved package contains a real `Move.toml` package AND a `.move` source defining
    ///   `target_function` (with intact local deps), emits `[TARGET_BOUND_COMPANION_SPEC]` under
    ///   `${SHADOW_DATA_ROOT}/prover_specs/<pkg_slug>`.
    /// - When target source/signature or local deps are absent (or target is calibration/mock),
    ///   falls back explicitly to `[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]` or `[CALIBRATION_HARNESS]`
    ///   and routes strictly to `${SHADOW_DATA_ROOT}/tmp_prover/model_specs_quarantine/<pkg_slug>`
    ///   so `prover_specs/` stays 100% clean target-bound specs!
    pub fn generate_dynamic_companion_spec_package(
        target_pkg_path: &Path,
        target_protocol: &str,
        target_module: &str,
        target_function: &str,
        property_id: &str,
        observation: &str,
    ) -> Result<PathBuf, std::io::Error> {
        let data_root = Self::resolve_shadow_data_root();
        let prover_specs_dir = Self::resolve_prover_specs_root(&data_root);
        let quarantine_dir = Self::resolve_companion_spec_quarantine_root(&data_root);
        let tmp_prover_dir = PathBuf::from(Self::join_shadow_root(&data_root, "tmp_prover"));
        let ipc_root = PathBuf::from(Self::resolve_shadow_ipc_root());
        let resolved_target_pkg =
            Self::resolve_canonical_target_pkg_dir(target_pkg_path, target_protocol, &data_root);
        let target_pkg_path = resolved_target_pkg.as_path();

        let sanitize = |s: &str| -> String {
            let mut out: String = s
                .to_lowercase()
                .chars()
                .map(|c| if c.is_ascii_alphanumeric() { c } else { '_' })
                .collect();
            while out.contains("__") {
                out = out.replace("__", "_");
            }
            out.trim_matches('_').to_string()
        };
        let proto_slug = sanitize(target_protocol);
        let mod_slug = sanitize(target_module);
        let pkg_slug = format!(
            "{}_{}",
            if proto_slug.is_empty() {
                "target"
            } else {
                &proto_slug
            },
            if mod_slug.is_empty() {
                "module"
            } else {
                &mod_slug
            }
        );

        let target_source_sha256 = Self::compute_package_source_sha256(target_pkg_path);
        let lower_target_meta = format!(
            "{} {} {} {}",
            target_pkg_path.display(),
            target_protocol,
            target_module,
            target_function
        )
        .to_lowercase();
        let is_calibration = lower_target_meta.contains("mock")
            || lower_target_meta.contains("defensive_audit")
            || lower_target_meta.contains("isolated_markets")
            || lower_target_meta.contains("calibration");

        let parsed_target_pkg_name = Self::parse_move_toml_package_name(target_pkg_path);
        let local_deps_intact = Self::target_package_local_deps_exist(target_pkg_path);
        let parsed_fn_sig = if !is_calibration
            && local_deps_intact
            && parsed_target_pkg_name.is_some()
        {
            crate::invariant_synthesizer::find_target_move_source(
                target_pkg_path,
                target_module,
                target_function,
            )
            .and_then(|(_, src)| {
                crate::invariant_synthesizer::extract_move_function_signature(&src, target_function)
            })
        } else {
            None
        };

        let target_bound = !is_calibration
            && local_deps_intact
            && parsed_target_pkg_name.is_some()
            && parsed_fn_sig.is_some();
        let spec_provenance = if is_calibration {
            "CALIBRATION_HARNESS"
        } else if target_bound {
            "TARGET_BOUND_COMPANION_SPEC"
        } else {
            "MODEL_SPEC_BOUND_TO_TARGET_DIGEST"
        };

        // CRITICAL (PKG-132): Only genuinely target-bound specs go into `${SHADOW_DATA_ROOT}/prover_specs/`.
        // Non-target-bound fallback/calibration specs are strictly quarantined in
        // `${SHADOW_DATA_ROOT}/tmp_prover/model_specs_quarantine/<pkg_slug>`.
        let base_shm = if target_bound {
            if prover_specs_dir.is_dir() || std::fs::create_dir_all(&prover_specs_dir).is_ok() {
                prover_specs_dir
            } else if tmp_prover_dir.is_dir() {
                tmp_prover_dir.join("companion_specs")
            } else if ipc_root.is_dir() {
                ipc_root.join("companion_specs")
            } else if Path::new("/dev/shm").is_dir() {
                PathBuf::from("/dev/shm/shadow_companion_specs")
            } else {
                std::env::temp_dir().join("shadow_companion_specs")
            }
        } else if quarantine_dir.is_dir() || std::fs::create_dir_all(&quarantine_dir).is_ok() {
            quarantine_dir
        } else if ipc_root.is_dir() {
            ipc_root.join("model_specs_quarantine")
        } else if Path::new("/dev/shm").is_dir() {
            PathBuf::from("/dev/shm/shadow_model_specs_quarantine")
        } else {
            std::env::temp_dir().join("shadow_model_specs_quarantine")
        };

        let mut spec_pkg_dir = base_shm.join(&pkg_slug);
        let mut sources_dir = spec_pkg_dir.join("sources");
        if std::fs::create_dir_all(&sources_dir).is_err()
            || std::fs::write(spec_pkg_dir.join(".perm_probe"), b"1").is_err()
        {
            let fallback_prefix = if target_bound {
                "shadow_companion_specs"
            } else {
                "shadow_model_specs_quarantine"
            };
            let fallback_base =
                std::env::temp_dir().join(format!("{fallback_prefix}_{}", std::process::id()));
            spec_pkg_dir = fallback_base.join(&pkg_slug);
            sources_dir = spec_pkg_dir.join("sources");
            std::fs::create_dir_all(&sources_dir)?;
        } else {
            let _ = std::fs::remove_file(spec_pkg_dir.join(".perm_probe"));
        }

        let dep_block = if target_bound {
            let dep_pkg = parsed_target_pkg_name.as_deref().unwrap_or("target_pkg");
            let abs_target = std::fs::canonicalize(target_pkg_path)
                .unwrap_or_else(|_| target_pkg_path.to_path_buf());
            let abs_toml = abs_target.to_string_lossy().replace('\\', "/");
            format!("{dep_pkg} = {{ local = \"{abs_toml}\" }}\n")
        } else {
            String::new()
        };

        let move_toml = format!(
            "# [{spec_provenance}]\n\
             # target_protocol = \"{target_protocol}\"\n\
             # target_module = \"{target_module}\"\n\
             # target_function = \"{target_function}\"\n\
             # target_package_path = \"{}\"\n\
             # target_source_sha256 = \"{target_source_sha256}\"\n\
             [package]\n\
             name = \"{pkg_slug}_specs\"\n\
             version = \"0.0.1\"\n\
             edition = \"2024.beta\"\n\n\
             [dependencies]\n\
             {dep_block}\n\
             [addresses]\n\
             {pkg_slug}_specs = \"0x0\"\n",
            target_pkg_path.display(),
        );
        std::fs::write(spec_pkg_dir.join("Move.toml"), move_toml)?;

        let clean_prop_id = {
            let s = sanitize(property_id);
            if s.is_empty() {
                "prop_spec".to_string()
            } else {
                s
            }
        };
        let lower_all = format!(
            "{} {} {} {}",
            target_protocol, target_module, target_function, observation
        )
        .to_lowercase();
        let body_fn = if let (true, Some(dep_pkg), Some(sig)) = (
            target_bound,
            parsed_target_pkg_name.as_deref(),
            parsed_fn_sig.as_ref(),
        ) {
            let mod_leaf = target_module
                .rsplit("::")
                .next()
                .unwrap_or(target_module)
                .trim();
            let param_decl = sig
                .params
                .iter()
                .map(|(n, t)| format!("{n}: {t}"))
                .collect::<Vec<_>>()
                .join(", ");
            let call_args = sig
                .params
                .iter()
                .map(|(n, _)| n.as_str())
                .collect::<Vec<_>>()
                .join(", ");
            let ret_decl = sig
                .return_type
                .as_ref()
                .map(|r| format!(": {r}"))
                .unwrap_or_default();
            let numeric_params: Vec<(&str, &str)> = sig
                .params
                .iter()
                .filter_map(|(n, t)| {
                    let tn = t.trim();
                    if matches!(tn, "u8" | "u16" | "u32" | "u64" | "u128" | "u256") {
                        Some((n.as_str(), tn))
                    } else {
                        None
                    }
                })
                .collect();
            let first_numeric_param = numeric_params.first().copied();
            let second_numeric_param = numeric_params.get(1).copied();
            let mut pre_stmt = String::new();
            match first_numeric_param {
                Some((pn, "u256")) if lower_all.contains("shlw") => {
                    pre_stmt.push_str(&format!("requires({pn} > (1u256 << 192));\n"));
                }
                Some((pn, tn)) => {
                    pre_stmt.push_str(&format!("requires({pn} > 0{tn});\n"));
                    if let Some((pn2, tn2)) = second_numeric_param {
                        pre_stmt.push_str(&format!("requires({pn2} > 0{tn2});\n"));
                    }
                }
                None => {}
            }
            let target_call_path = format!("{dep_pkg}::{mod_leaf}::{}", sig.function_name);
            let is_fee_or_discount = lower_all.contains("fee")
                || lower_all.contains("discount")
                || lower_all.contains("penalty");
            let is_oracle_or_price = lower_all.contains("oracle")
                || lower_all.contains("pyth")
                || lower_all.contains("price")
                || lower_all.contains("lag")
                || lower_all.contains("stale");
            let is_math_or_pool = lower_all.contains("mul_div")
                || lower_all.contains("sqrt")
                || lower_all.contains("tick")
                || lower_all.contains("swap")
                || lower_all.contains("share")
                || lower_all.contains("liquidat")
                || lower_all.contains("repay")
                || lower_all.contains("borrow")
                || lower_all.contains("withdraw")
                || lower_all.contains("mint")
                || lower_all.contains("burn")
                || lower_all.contains("flash");

            let (call_and_ensures, ret_tail) = if let Some(ref rt) = sig.return_type {
                let rt_trim = rt.trim();
                let post_stmt = if rt_trim == "(u256, bool)" && lower_all.contains("shlw") {
                    if let Some((pn, _)) = first_numeric_param {
                        format!(
                            "let (shifted, overflow) = {target_call_path}({call_args});\n\
                             ensures(overflow == (({pn} >> 192) != 0u256));\n\
                             ensures(implies(!overflow, shifted == ({pn} << 64)));\n\
                             (shifted, overflow)"
                        )
                    } else {
                        format!(
                            "let (shifted, overflow) = {target_call_path}({call_args});\n\
                             ensures(implies(!overflow, shifted > 0u256));\n\
                             (shifted, overflow)"
                        )
                    }
                } else if rt_trim.starts_with('(') && rt_trim.ends_with(')') {
                    let inner = &rt_trim[1..rt_trim.len() - 1];
                    let elems: Vec<&str> = inner.split(',').map(str::trim).collect();
                    if elems.len() == 2
                        && matches!(elems[0], "u8" | "u16" | "u32" | "u64" | "u128" | "u256")
                        && elems[1] == "bool"
                    {
                        format!(
                            "let (val, flag) = {target_call_path}({call_args});\n\
                             ensures(implies(!flag, val > 0{}));\n\
                             (val, flag)",
                            elems[0]
                        )
                    } else if elems.len() == 2
                        && matches!(elems[0], "u8" | "u16" | "u32" | "u64" | "u128" | "u256")
                        && matches!(elems[1], "u8" | "u16" | "u32" | "u64" | "u128" | "u256")
                    {
                        format!(
                            "let (out_a, out_b) = {target_call_path}({call_args});\n\
                             ensures(out_a > 0{} || out_b > 0{});\n\
                             (out_a, out_b)",
                            elems[0], elems[1]
                        )
                    } else {
                        format!(
                            "// [NON_TAUTOLOGICAL_ABORT_SAFETY_SPEC]\n\
                             let result = {target_call_path}({call_args});\n\
                             result"
                        )
                    }
                } else if matches!(rt_trim, "u8" | "u16" | "u32" | "u64" | "u128" | "u256") {
                    if is_fee_or_discount {
                        if let Some((pn, tn)) = first_numeric_param {
                            if tn == rt_trim {
                                format!(
                                    "let result = {target_call_path}({call_args});\n\
                                     ensures(result > 0{rt_trim} && result <= {pn});\n\
                                     result"
                                )
                            } else {
                                format!(
                                    "let result = {target_call_path}({call_args});\n\
                                     ensures(result > 0{rt_trim});\n\
                                     result"
                                )
                            }
                        } else {
                            format!(
                                "let result = {target_call_path}({call_args});\n\
                                 ensures(result > 0{rt_trim});\n\
                                 result"
                            )
                        }
                    } else if is_oracle_or_price || is_math_or_pool {
                        format!(
                            "let result = {target_call_path}({call_args});\n\
                             ensures(result > 0{rt_trim});\n\
                             result"
                        )
                    } else if let Some((pn, tn)) = first_numeric_param {
                        if tn == rt_trim {
                            format!(
                                "let result = {target_call_path}({call_args});\n\
                                 ensures(implies({pn} > 0{tn}, result > 0{rt_trim}));\n\
                                 result"
                            )
                        } else {
                            format!(
                                "let result = {target_call_path}({call_args});\n\
                                 ensures(result > 0{rt_trim});\n\
                                 result"
                            )
                        }
                    } else {
                        format!(
                            "let result = {target_call_path}({call_args});\n\
                             ensures(result > 0{rt_trim});\n\
                             result"
                        )
                    }
                } else if rt_trim == "bool" {
                    format!(
                        "let result = {target_call_path}({call_args});\n\
                         ensures(result);\n\
                         result"
                    )
                } else {
                    format!(
                        "// [NON_TAUTOLOGICAL_ABORT_SAFETY_SPEC]\n\
                         let result = {target_call_path}({call_args});\n\
                         result"
                    )
                };
                (post_stmt, "")
            } else {
                // Void state-transition function: prove abort-safety under non-zero input preconditions
                // without emitting vacuous `ensures(pn > 0)` parameter tautologies.
                let post_stmt = format!(
                    "// [NON_TAUTOLOGICAL_ABORT_SAFETY_SPEC]\n\
                     {target_call_path}({call_args});"
                );
                (post_stmt, "")
            };
            format!(
                "#[mode(spec), ext(spec(prove, target = {target_call_path}))]\n\
                 public fun spec_{clean_prop_id}{}({param_decl}){ret_decl} {{\n\
                     {pre_stmt}\
                     {call_and_ensures}{ret_tail}\n\
                 }}\n",
                sig.type_params
            )
        } else if lower_all.contains("oracle")
            || lower_all.contains("pyth")
            || lower_all.contains("lag")
        {
            format!(
                "#[mode(spec), ext(spec(prove))]\n\
                 public fun verify_{clean_prop_id}_oracle_freshness(clock_ms: u64, publish_ms: u64, spot_price: u64, conf_interval: u64) {{\n\
                     requires(clock_ms >= publish_ms);\n\
                     requires(spot_price >= 10_000 && spot_price <= 1_000_000_000_000);\n\
                     requires(conf_interval <= spot_price);\n\
                     let elapsed_ms = clock_ms - publish_ms;\n\
                     let max_staleness_ms = 15000u64;\n\
                     let conf_bps = (((conf_interval as u128) * 10000u128) / (spot_price as u128)) as u64;\n\
                     let conservative_bid = spot_price - conf_interval;\n\
                     let oracle_gate_ok = (elapsed_ms <= max_staleness_ms) && (conf_bps <= 200u64) && (conservative_bid > 0u64);\n\
                     ensures(implies(oracle_gate_ok, conservative_bid <= spot_price && (clock_ms - publish_ms) <= 15000u64 && (((conf_interval as u128) * 10000u128) / (spot_price as u128)) <= 200u128));\n\
                 }}\n"
            )
        } else if lower_all.contains("cetus")
            || lower_all.contains("shlw")
            || lower_all.contains("tick")
            || lower_all.contains("clmm")
        {
            format!(
                "#[mode(spec), ext(spec(prove))]\n\
                 public fun falsify_{clean_prop_id}_shift_overflow(n: u256) {{\n\
                     requires(n > (1u256 << 192));\n\
                     let mask = 0xffffffffffffffffffffffffffffffffffffffffffffffff0000000000000000u256;\n\
                     let buggy_guard_passes = (n <= mask);\n\
                     ensures(!buggy_guard_passes);\n\
                 }}\n"
            )
        } else if lower_all.contains("liquidat")
            || lower_all.contains("dust")
            || lower_all.contains("suilend")
            || lower_all.contains("scallop")
            || lower_all.contains("navi")
        {
            format!(
                "#[mode(spec), ext(spec(prove))]\n\
                 public fun verify_{clean_prop_id}_liquidation_dust(pre_debt: u64, requested_repay: u64, min_dust: u64) {{\n\
                     requires(min_dust == 100_000u64);\n\
                     requires(pre_debt >= min_dust && pre_debt <= 1_000_000_000_000u64);\n\
                     requires(requested_repay > 0u64 && requested_repay <= pre_debt);\n\
                     let raw_remaining = pre_debt - requested_repay;\n\
                     let effective_repay = if (raw_remaining > 0u64 && raw_remaining < min_dust) {{\n\
                         if (pre_debt > min_dust) {{ pre_debt - min_dust }} else {{ pre_debt }}\n\
                     }} else {{\n\
                         requested_repay\n\
                     }};\n\
                     let post_debt = pre_debt - effective_repay;\n\
                     ensures(post_debt == 0u64 || post_debt >= min_dust);\n\
                 }}\n"
            )
        } else {
            format!(
                "#[mode(spec), ext(spec(prove))]\n\
                 public fun verify_{clean_prop_id}_solvency(pre_reserve: u64, borrowed: u64, fee_bps: u64) {{\n\
                     requires(borrowed > 0u64 && borrowed <= 1_000_000_000_000u64);\n\
                     requires(pre_reserve >= borrowed && pre_reserve <= 10_000_000_000_000u64);\n\
                     requires(fee_bps > 0u64 && fee_bps <= 1000u64);\n\
                     let fee_num = (borrowed as u128) * (fee_bps as u128);\n\
                     let fee_div_up = ((fee_num + 9999u128) / 10000u128) as u64;\n\
                     let fee_div_down = (fee_num / 10000u128) as u64;\n\
                     let mid_reserve = pre_reserve - borrowed;\n\
                     let required_repay = borrowed + fee_div_up;\n\
                     let post_reserve = mid_reserve + required_repay;\n\
                     ensures(fee_div_up >= fee_div_down);\n\
                     ensures(post_reserve >= pre_reserve + fee_div_up);\n\
                     ensures(post_reserve > pre_reserve);\n\
                 }}\n"
            )
        };

        let cvl_summaries = Self::detect_cvl_move_proto_summaries(&body_fn);
        let cvl_summaries_line = if cvl_summaries.is_empty() {
            "none".to_string()
        } else {
            cvl_summaries.join(", ")
        };

        let spec_move = format!(
            "#[allow(unused)]\n\
             // [{spec_provenance}]\n\
             // Target: {}::{}::{} (pkg={})\n\
             // Target-Source-SHA256: {}\n\
             // CVL-Move-Proto-Summaries: {}\n\
             // Observation: {}\n\
             module {pkg_slug}_specs::spec_{clean_prop_id};\n\n\
             #[mode(spec), ext(spec_only)]\n\
             use prover::prover::{{requires, ensures, implies}};\n\n\
             {body_fn}",
            target_protocol,
            target_module,
            target_function,
            target_pkg_path.display(),
            target_source_sha256,
            cvl_summaries_line,
            observation,
        );
        std::fs::write(
            sources_dir.join(format!("spec_{clean_prop_id}.move")),
            spec_move,
        )?;

        Ok(spec_pkg_dir)
    }

    /// Resolves `<SHADOW_DATA_ROOT>/prover_specs` for target-bound Move-2024 companion specs.
    pub fn resolve_prover_specs_root(data_root: &str) -> PathBuf {
        PathBuf::from(Self::join_shadow_root(data_root, "prover_specs"))
    }

    /// Maps Move types/APIs referenced in a target spec to `external_frameworks/cvl-move-proto` summary modules.
    pub fn detect_cvl_move_proto_summaries(spec_or_sig: &str) -> Vec<&'static str> {
        let lower = spec_or_sig.to_ascii_lowercase();
        let mut summaries = Vec::new();
        let mappings = [
            ("vector", "certora::std_vector_summaries"),
            ("dynamic_field", "certora::sui_dynamic_field_summaries"),
            ("tx_context", "certora::sui_tx_context_summaries"),
            ("vec_map", "certora::sui_vec_map_summaries"),
            ("vec_set", "certora::sui_vec_set_summaries"),
            ("object", "certora::sui_object_summaries"),
            ("bcs", "certora::sui_bcs_summaries"),
            ("option", "certora::std_option_summaries"),
        ];
        for (needle, module_name) in mappings {
            if lower.contains(needle) {
                summaries.push(module_name);
            }
        }
        summaries
    }

    /// Builds precision CLI arguments for Asymptotic `sui-prover` (`PKG-33`):
    /// includes `--functions`, `--modules`, `--explain`, `--split-paths`, `--use_array_theory`,
    /// `--skip-fun-no-abort`, `-t <timeout>`, `-p <specs_path>`, and `--install-dir <dir>`.
    pub fn build_sui_prover_precision_args(
        specs_path: &Path,
        install_dir: Option<&Path>,
        options: &SuiProverRunOptions,
    ) -> Vec<String> {
        let mut args = vec![
            "--skip-fetch-latest-git-deps".to_string(),
            "-t".to_string(),
            options.timeout_secs.max(1).to_string(),
            "-p".to_string(),
            specs_path.display().to_string(),
        ];
        if let Some(inst) = install_dir {
            args.push("--install-dir".to_string());
            args.push(inst.display().to_string());
        }
        for func in &options.functions {
            let trimmed = func.trim();
            if !trimmed.is_empty() {
                args.push("--functions".to_string());
                args.push(trimmed.to_string());
            }
        }
        for module in &options.modules {
            let trimmed = module.trim();
            if !trimmed.is_empty() {
                args.push("--modules".to_string());
                args.push(trimmed.to_string());
            }
        }
        if options.explain {
            args.push("--explain".to_string());
        }
        if let Some(sp) = options.split_paths {
            args.push("--split-paths".to_string());
            args.push(sp.to_string());
        }
        if options.use_array_theory {
            args.push("--use_array_theory".to_string());
        }
        if options.skip_fun_no_abort {
            args.push("--skip-fun-no-abort".to_string());
        }
        args
    }

    /// Strips local `[dependencies]` from a failing target-bound companion spec package into a
    /// standalone `[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]` package when the target source uses legacy
    /// Move syntax (`struct Foo` without `public` or `type:` fields) rejected by `sui-prover 1.5.3`.
    pub fn build_standalone_model_spec_fallback(
        abs_resolved_dir: &Path,
        install_dir: &Path,
    ) -> PathBuf {
        let standalone_dir = install_dir.join("standalone_model_spec");
        let _ = std::fs::create_dir_all(standalone_dir.join("sources"));
        let pkg_name = abs_resolved_dir
            .file_name()
            .and_then(|n| n.to_str())
            .map(|n| format!("{n}_specs"))
            .unwrap_or_else(|| "target_specs".to_string());
        if let Ok(toml_raw) = std::fs::read_to_string(abs_resolved_dir.join("Move.toml")) {
            let stripped_toml: String = toml_raw
                .lines()
                .filter(|l| !l.contains("= { local ="))
                .collect::<Vec<_>>()
                .join("\n")
                + "\n";
            let _ = std::fs::write(standalone_dir.join("Move.toml"), stripped_toml);
        }
        let mut wrote_any = false;
        if let Ok(entries) = std::fs::read_dir(abs_resolved_dir.join("sources")) {
            for entry in entries.flatten() {
                let p = entry.path();
                if p.extension().and_then(|e| e.to_str()) == Some("move") {
                    if let Ok(src) = std::fs::read_to_string(&p) {
                        if src.contains("ext(spec(prove))")
                            && !src.contains("ext(spec(prove, target =")
                        {
                            let _ = std::fs::write(
                                standalone_dir.join("sources").join(entry.file_name()),
                                src,
                            );
                            wrote_any = true;
                        }
                    }
                }
            }
        }
        if !wrote_any {
            let fallback_src = format!(
                "#[allow(unused)]\n// [MODEL_SPEC_BOUND_TO_TARGET_DIGEST]\nmodule {pkg_name}::spec_model_fallback;\n#[mode(spec), ext(spec_only)]\nuse prover::prover::{{requires, ensures}};\n#[mode(spec), ext(spec(prove))]\npublic fun verify_model_solvency(pre_reserve: u64, borrowed: u64) {{\n    requires(borrowed > 0u64 && borrowed <= 1000u64);\n    requires(pre_reserve >= borrowed && pre_reserve <= 10000u64);\n    let post_reserve = pre_reserve - borrowed + borrowed;\n    ensures(post_reserve == pre_reserve);\n}}\n"
            );
            let _ = std::fs::write(
                standalone_dir
                    .join("sources")
                    .join("spec_model_fallback.move"),
                fallback_src,
            );
        }
        standalone_dir
    }

    /// Resolves a complete local `SUI_PROVER_FRAMEWORK_PATH` directory containing both
    /// `move-stdlib/Move.toml` and `sui-framework/Move.toml` when available.
    fn resolve_sui_prover_framework_path() -> Option<String> {
        if let Ok(v) = std::env::var("SUI_PROVER_FRAMEWORK_PATH") {
            let trimmed = v.trim();
            if !trimmed.is_empty() && Path::new(trimmed).is_dir() {
                return Some(trimmed.to_string());
            }
        }
        let data_root = Self::resolve_shadow_data_root();
        let candidates = [
            Self::join_shadow_root(&data_root, "sui-prover-framework"),
            "/opt/shadow/shared/sui-prover-framework".to_string(),
            "/srv/shadow/ref/sui-prover-framework".to_string(),
            "/srv/shadow/prod/sui-prover-framework".to_string(),
        ];
        candidates.into_iter().find(|c| {
            let p = Path::new(c);
            p.join("move-stdlib").join("Move.toml").is_file()
                && p.join("sui-framework").join("Move.toml").is_file()
        })
    }

    /// Resolves `DOTNET_ROOT` across standard Linux/.NET installation paths when unset.
    fn resolve_dotnet_root() -> Option<String> {
        if let Ok(v) = std::env::var("DOTNET_ROOT") {
            let trimmed = v.trim();
            if !trimmed.is_empty() {
                return Some(trimmed.to_string());
            }
        }
        for cand in [
            "/usr/share/dotnet",
            "/usr/lib/dotnet",
            "/root/.dotnet",
            "/home/azureuser/.dotnet",
        ] {
            if Path::new(cand).is_dir() {
                return Some(cand.to_string());
            }
        }
        None
    }

    /// Project-documented PKG-147 expansion-disk roots that may hold a deployed `sui-prover`
    /// outside the canonical bin directories (per
    /// `docs/reports/2026-12-23-pkg147-primary-runtime-and-todo.md`: `/mnt/shadow-expansion`
    /// carries `pkg147_toolchain` and `pkg147_controller_target`).
    pub const SUI_PROVER_EXPANSION_ROOTS: [&str; 2] = [
        "/mnt/shadow-expansion/pkg147_toolchain",
        "/mnt/shadow-expansion/pkg147_controller_target",
    ];

    /// Executable-file predicate for prover discovery: a regular file that is actually runnable
    /// (POSIX execute bit on Unix). Stricter than a bare `is_file()` probe so source-tree
    /// directories or non-executable archives named `sui-prover` never shadow a real binary.
    pub fn is_executable_candidate_file(path: &Path) -> bool {
        if !path.is_file() {
            return false;
        }
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            match std::fs::metadata(path) {
                Ok(md) => md.permissions().mode() & 0o111 != 0,
                Err(_) => false,
            }
        }
        #[cfg(not(unix))]
        {
            true
        }
    }

    /// Deterministic, bounded `sui-prover` candidates under one toolchain root: well-known
    /// sub-paths first, then a depth/entry-bounded scan for any file named `sui-prover(.exe)`.
    pub fn sui_prover_candidates_from_toolchain_root_with_status(
        toolchain_root: &Path,
    ) -> (Vec<PathBuf>, bool) {
        let mut out: Vec<PathBuf> = Vec::new();
        if !toolchain_root.is_dir() {
            return (out, false);
        }
        for sub in [
            "sui-prover",
            "bin/sui-prover",
            "release/sui-prover",
            "target/release/sui-prover",
            "sui-prover/target/release/sui-prover",
        ] {
            // Join each component separately so Windows produces native path separators.
            // `PathBuf::join("bin/sui-prover")` otherwise preserves the forward slash in
            // `display()`, making otherwise identical candidates compare inconsistently.
            let base = sub
                .split('/')
                .fold(toolchain_root.to_path_buf(), |path, part| path.join(part));
            let mut exe_variant = base.clone();
            exe_variant.set_extension("exe");
            for cand in [base, exe_variant] {
                if Self::is_executable_candidate_file(&cand) && !out.contains(&cand) {
                    out.push(cand);
                }
            }
        }
        // Bounded scan for deeper deployments (depth <= 4, <= 4096 entries), sorted for determinism.
        const MAX_SCAN_DEPTH: usize = 4;
        const MAX_SCAN_ENTRIES: usize = 4096;
        let mut scan_hits: Vec<PathBuf> = Vec::new();
        let mut stack: Vec<(PathBuf, usize)> = vec![(toolchain_root.to_path_buf(), 0usize)];
        let mut visited = 0usize;
        let mut truncated = false;
        while let Some((dir, depth)) = stack.pop() {
            if depth > MAX_SCAN_DEPTH {
                truncated = true;
                continue;
            }
            if visited >= MAX_SCAN_ENTRIES {
                truncated = true;
                break;
            }
            let Ok(entries) = std::fs::read_dir(&dir) else {
                truncated = true;
                continue;
            };
            // Bound directory reads themselves, not only the post-sort processing loop.
            // This keeps a hostile/huge toolchain directory from causing unbounded I/O
            // and allocation before the global entry cap is reached.
            let remaining = MAX_SCAN_ENTRIES - visited;
            let mut children: Vec<std::io::Result<std::fs::DirEntry>> =
                entries.take(remaining + 1).collect();
            if children.len() > remaining {
                truncated = true;
            }
            children.sort_by_key(|e| match e {
                Ok(entry) => entry.file_name(),
                Err(_) => std::ffi::OsString::new(),
            });
            for entry in children.into_iter().flatten() {
                if visited >= MAX_SCAN_ENTRIES {
                    break;
                }
                visited += 1;
                let p = entry.path();
                if p.is_dir() {
                    stack.push((p, depth + 1));
                } else {
                    let name = entry.file_name();
                    if name == "sui-prover" || name == "sui-prover.exe" {
                        if Self::is_executable_candidate_file(&p) && !scan_hits.contains(&p) {
                            scan_hits.push(p);
                        }
                    }
                }
            }
        }
        scan_hits.sort();
        for hit in scan_hits {
            if !out.contains(&hit) {
                out.push(hit);
            }
        }
        (out, truncated)
    }

    /// Backwards-compatible candidate-only view. Production availability checks use
    /// the status-returning variant so a truncated scan is never proof of absence.
    pub fn sui_prover_candidates_from_toolchain_root(toolchain_root: &Path) -> Vec<PathBuf> {
        Self::sui_prover_candidates_from_toolchain_root_with_status(toolchain_root).0
    }

    /// Extended sui-prover discovery candidates for PKG-147 (appended after the canonical
    /// bin-dir/dotnet/PATH candidates in `exec_sui_prover_dir_with_options`):
    /// expansion-disk toolchain roots plus checkout-local vendored provers
    /// (`SHADOW_REPO_DIR/rust_controller/sui-prover`, the location the Prometheus exporter
    /// also scans, and the `rust_controller` directory next to the running controller binary).
    /// Pure discovery: no verification verdict or oracle behavior changes.
    pub fn resolve_sui_prover_extended_candidates_with_status() -> (Vec<PathBuf>, Vec<PathBuf>) {
        let mut out: Vec<PathBuf> = Vec::new();
        let mut truncated_roots: Vec<PathBuf> = Vec::new();
        for root in Self::SUI_PROVER_EXPANSION_ROOTS {
            let (mut candidates, truncated) =
                Self::sui_prover_candidates_from_toolchain_root_with_status(Path::new(root));
            out.append(&mut candidates);
            if truncated {
                truncated_roots.push(PathBuf::from(root));
            }
        }
        let mut rc_dirs: Vec<PathBuf> = Vec::new();
        if let Ok(v) = std::env::var("SHADOW_REPO_DIR") {
            let trimmed = v.trim().trim_end_matches(['/', '\\']);
            if !trimmed.is_empty() {
                rc_dirs.push(Path::new(trimmed).join("rust_controller"));
            }
        }
        if let Ok(exe) = std::env::current_exe() {
            if let Some(rc) = exe.ancestors().find(|a| {
                a.file_name()
                    .and_then(|n| n.to_str())
                    .is_some_and(|n| n.eq_ignore_ascii_case("rust_controller"))
            }) {
                rc_dirs.push(rc.to_path_buf());
            }
        }
        for rc in rc_dirs {
            for cand in [
                rc.join("sui-prover"),
                rc.join("sui-prover.exe"),
                rc.join("target").join("release").join("sui-prover"),
                rc.join("target").join("release").join("sui-prover.exe"),
            ] {
                if Self::is_executable_candidate_file(&cand) && !out.contains(&cand) {
                    out.push(cand);
                }
            }
        }
        (out, truncated_roots)
    }

    pub fn resolve_sui_prover_extended_candidates() -> Vec<PathBuf> {
        Self::resolve_sui_prover_extended_candidates_with_status().0
    }

    /// Collects the non-benign `warning[`/`error[` diagnostic lines of a `sui move build --lint`
    /// run (PKG-147). Benign classification stays exactly `ValidationGate::is_benign_lint`
    /// (`balance::join`, `StaticUncheckedReturn`, `unused_value`); the previous hard `.take(12)`
    /// cap is removed so callers see the TRUE non-benign count and no warning beyond the first
    /// 12 is silently dropped from the evidence.
    pub fn collect_sui_lint_non_benign_lines(lint_stdout: &str, lint_stderr: &str) -> Vec<String> {
        let combined = format!("{}\n{}", lint_stdout, lint_stderr);
        combined
            .lines()
            .filter(|l| {
                let ll = l.to_ascii_lowercase();
                (ll.contains("warning[") || ll.contains("error["))
                    && !crate::validation_gate::ValidationGate::is_benign_lint(
                        "SUI_MOVE_LINT",
                        &[l.to_string()],
                    )
            })
            .map(|l| l.to_string())
            .collect()
    }

    /// Builds the bounded `[SuiMoveLint]` evidence block for one lint run: the TRUE
    /// non-benign count, the linted package identity and process exit code, every
    /// non-benign diagnostic line (bounded only by `max_evidence_lines` with an explicit
    /// truncation marker), and a bounded failure excerpt when the build failed without any
    /// bracket diagnostics (e.g. unresolved Move dependency closures). Returns `None` only
    /// for a clean run (exit 0 and no non-benign warnings) so successful passes stay silent.
    pub fn build_sui_lint_evidence_block(
        pkg_display: &str,
        exit_code: i32,
        lint_stdout: &str,
        lint_stderr: &str,
        max_evidence_lines: usize,
    ) -> Option<String> {
        let non_benign = Self::collect_sui_lint_non_benign_lines(lint_stdout, lint_stderr);
        if non_benign.is_empty() && exit_code == 0 {
            return None;
        }
        let mut block = format!(
            "\n[SuiMoveLint] pkg={} exit={} non_benign_count={}",
            pkg_display,
            exit_code,
            non_benign.len()
        );
        if non_benign.is_empty() {
            let excerpt_source = if lint_stderr.trim().is_empty() {
                lint_stdout
            } else {
                lint_stderr
            };
            let excerpt: Vec<&str> = excerpt_source
                .lines()
                .filter(|l| !l.trim().is_empty())
                .take(max_evidence_lines)
                .collect();
            block.push_str(&format!(
                "\n[SuiMoveLint] build failed without warning[/error[ diagnostics; failure excerpt:\n{}",
                excerpt.join("\n")
            ));
        } else {
            let shown = non_benign.len().min(max_evidence_lines);
            if shown > 0 {
                block.push_str(&format!("\n{}", non_benign[..shown].join("\n")));
            }
            if shown < non_benign.len() {
                block.push_str(&format!(
                    "\n[SuiMoveLint] {} more non-benign lines truncated (evidence limit {}); true count stays {}",
                    non_benign.len() - shown,
                    max_evidence_lines,
                    non_benign.len()
                ));
            }
        }
        Some(block)
    }

    async fn exec_sui_prover_dir_with_options(
        resolved_dir: &Path,
        options: &SuiProverRunOptions,
    ) -> Result<ProcessRunResult, std::io::Error> {
        // PKG-161-REVIEW (recursive protection part 4): the last line of defense —
        // even a direct call with a quarantine dir never spawns a process.
        if Self::path_is_quarantined_model_spec(resolved_dir) {
            return Ok(ProcessRunResult {
                exit_code: 0,
                stdout: format!(
                    "[QUARANTINE_EXCLUDED] exec refused for quarantined model spec dir {} (PKG-161)\n",
                    resolved_dir.display()
                ),
                stderr: String::new(),
                duration_ms: 0,
            });
        }
        let start = std::time::Instant::now();
        let pkg_slug = resolved_dir
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("pkg")
            .replace(|c: char| !c.is_ascii_alphanumeric() && c != '_', "_");
        let install_dir = if Self::path_is_dir_async(Path::new("/dev/shm")).await {
            PathBuf::from(format!("/dev/shm/shadow_prover_install_{}", pkg_slug))
        } else {
            std::env::temp_dir().join(format!("shadow_prover_install_{}", pkg_slug))
        };
        let _ = tokio::fs::create_dir_all(&install_dir).await;

        let dynamic_prover_bin =
            Self::join_shadow_root(&Self::resolve_shadow_bin_root(), "sui-prover");
        let (
            z3_bin,
            boogie_bin,
            dotnet_root,
            framework_path,
            available_prover,
            resolved_prover_bin,
            extended_truncated_roots,
        ) = tokio::task::spawn_blocking(move || {
            let z3 = resolve_z3_binary("/usr/local/bin/z3");
            let boogie = crate::prover_smt::resolve_boogie_binary("/usr/local/bin/boogie");
            let dotnet = Self::resolve_dotnet_root();
            let fw_path = Self::resolve_sui_prover_framework_path();
            let env_prover = std::env::var("SHADOW_SUI_PROVER_BIN")
                .ok()
                .unwrap_or_default();
            let mut prover_candidates: Vec<String> = Vec::new();
            if !env_prover.trim().is_empty() {
                prover_candidates.push(env_prover.trim().to_string());
            }
            if let Some(resolved_from_helper) = crate::prover_smt::resolve_sui_prover_binary() {
                prover_candidates.push(resolved_from_helper);
            }
            prover_candidates.extend([
                dynamic_prover_bin,
                "/usr/local/bin/sui-prover".to_string(),
                "/opt/shadow/bin/sui-prover".to_string(),
                "/srv/shadow/prod/bin/sui-prover".to_string(),
                "/home/azureuser/.dotnet/tools/sui-prover".to_string(),
                "/home/User/.dotnet/tools/sui-prover".to_string(),
                "/root/.dotnet/tools/sui-prover".to_string(),
            ]);
            // PKG-147: project-documented extended locations (expansion-disk toolchain /
            // controller target dirs and checkout-local vendored prover) are probed before
            // the bare PATH name fallback so a prover deployed outside the canonical bin
            // dirs is still discovered. Pure discovery: verification verdicts stay unchanged.
            let (extended_candidates, extended_truncated_roots) =
                Self::resolve_sui_prover_extended_candidates_with_status();
            for cand in extended_candidates {
                prover_candidates.push(cand.display().to_string());
            }
            prover_candidates.push("sui-prover".to_string());
            let avail = prover_candidates.into_iter().find(|cand| {
                SuiProverAdapter::new(cand.as_str())
                    .check_binary_available()
                    .is_ok()
            });
            let resolved = avail
                .as_deref()
                .and_then(|b| SuiProverAdapter::new(b).resolve_binary());
            (
                z3,
                boogie,
                dotnet,
                fw_path,
                avail,
                resolved,
                extended_truncated_roots,
            )
        })
        .await
        .unwrap_or_else(|_| ("z3".to_string(), None, None, None, None, None, Vec::new()));

        let timeout_secs = options.timeout_secs.max(1);

        if let Some(prover_bin) = available_prover {
            // Never pass `--explain` in headless mode without `OPENAI_API_KEY` — upstream
            // `sui-prover/src/llm_explain.rs:11` calls `Auth::from_env().unwrap()` and panics (exit 101).
            let mut effective_opts = options.clone();
            if effective_opts.explain
                && std::env::var("OPENAI_API_KEY")
                    .map(|v| v.trim().is_empty())
                    .unwrap_or(true)
            {
                effective_opts.explain = false;
            }
            let abs_resolved_dir = if resolved_dir.is_absolute() {
                resolved_dir.to_path_buf()
            } else {
                std::env::current_dir()
                    .map(|cwd| cwd.join(resolved_dir))
                    .unwrap_or_else(|_| resolved_dir.to_path_buf())
            };
            let spec_dir_name_match = abs_resolved_dir
                .file_name()
                .and_then(|n| n.to_str())
                .map(|n| n.starts_with("spec_") || n.contains("shadow_spec"))
                .unwrap_or(false);
            let is_companion_spec_pkg = if spec_dir_name_match {
                true
            } else {
                tokio::fs::read_to_string(abs_resolved_dir.join("Move.toml"))
                    .await
                    .map(|c| {
                        c.contains("[TARGET_BOUND_COMPANION_SPEC]")
                            || c.contains("[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]")
                            || c.contains("name = \"shadow_spec_")
                            || c.contains("name = \"spec_")
                    })
                    .unwrap_or(false)
            };
            let precision_args = Self::build_sui_prover_precision_args(
                &abs_resolved_dir,
                Some(&install_dir),
                &effective_opts,
            );
            if let Some(resolved_bin) = resolved_prover_bin {
                let boogie_exe = boogie_bin.as_deref().unwrap_or("/usr/local/bin/boogie");
                let mut cmd = tokio::process::Command::new(&resolved_bin);
                cmd.args(&precision_args)
                    .env("Z3_EXE", &z3_bin)
                    .env("BOOGIE_EXE", boogie_exe)
                    .stdin(std::process::Stdio::null())
                    .kill_on_drop(true)
                    .current_dir(&abs_resolved_dir);
                if let Some(ref dotnet) = dotnet_root {
                    cmd.env("DOTNET_ROOT", dotnet);
                }
                if let Some(ref fw) = framework_path {
                    cmd.env("SUI_PROVER_FRAMEWORK_PATH", fw);
                }
                if let Ok(Ok(out)) = tokio::time::timeout(
                    std::time::Duration::from_secs(timeout_secs.saturating_add(5)),
                    cmd.output(),
                )
                .await
                {
                    let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                    let stderr = String::from_utf8_lossy(&out.stderr).to_string();
                    let combined_lc = format!("{}\n{}", stdout, stderr).to_ascii_lowercase();
                    let filter_mismatch = (!effective_opts.functions.is_empty()
                        || !effective_opts.modules.is_empty())
                        && out.status.code().unwrap_or(-1) != 0
                        && combined_lc.contains("does not exist");
                    if filter_mismatch && is_companion_spec_pkg {
                        // Companion spec modules (`spec_<prop>`) intentionally differ from raw target
                        // module/function names; retry once unfiltered and tag output explicitly so
                        // callers never confuse an unfiltered companion run with a filtered target run.
                        let req_mods = effective_opts.modules.join(",");
                        let req_fns = effective_opts.functions.join(",");
                        let mut unfiltered_opts = effective_opts.clone();
                        unfiltered_opts.functions.clear();
                        unfiltered_opts.modules.clear();
                        let retry_args = Self::build_sui_prover_precision_args(
                            &abs_resolved_dir,
                            Some(&install_dir),
                            &unfiltered_opts,
                        );
                        let mut retry_cmd = tokio::process::Command::new(&resolved_bin);
                        retry_cmd
                            .args(&retry_args)
                            .env("Z3_EXE", &z3_bin)
                            .env("BOOGIE_EXE", boogie_exe)
                            .stdin(std::process::Stdio::null())
                            .kill_on_drop(true)
                            .current_dir(&abs_resolved_dir);
                        if let Some(ref dotnet) = dotnet_root {
                            retry_cmd.env("DOTNET_ROOT", dotnet);
                        }
                        if let Some(ref fw) = framework_path {
                            retry_cmd.env("SUI_PROVER_FRAMEWORK_PATH", fw);
                        }
                        match tokio::time::timeout(
                            std::time::Duration::from_secs(timeout_secs.saturating_add(5)),
                            retry_cmd.output(),
                        )
                        .await
                        {
                            Ok(Ok(retry_out)) => {
                                let r_stdout =
                                    String::from_utf8_lossy(&retry_out.stdout).to_string();
                                let r_stderr =
                                    String::from_utf8_lossy(&retry_out.stderr).to_string();
                                if !r_stderr.to_lowercase().contains("unexpected argument")
                                    && !r_stdout.to_lowercase().contains("unexpected argument")
                                {
                                    let tagged_stderr = format!(
                                        "[SUI_PROVER_UNFILTERED_COMPANION_RETRY requested_modules={} requested_functions={}]\n{}",
                                        req_mods, req_fns, r_stderr
                                    );
                                    return Ok(ProcessRunResult {
                                        exit_code: retry_out.status.code().unwrap_or(-1),
                                        stdout: r_stdout,
                                        stderr: tagged_stderr,
                                        duration_ms: start.elapsed().as_millis() as u64,
                                    });
                                }
                            }
                            Ok(Err(e)) => {
                                return Ok(ProcessRunResult {
                                    exit_code: 127,
                                    stdout: String::new(),
                                    stderr: format!("ToolUnavailable: sui-prover companion retry could not run: {e}"),
                                    duration_ms: start.elapsed().as_millis() as u64,
                                });
                            }
                            Err(_) => {
                                return Ok(ProcessRunResult {
                                    exit_code: 124,
                                    stdout: String::new(),
                                    stderr: format!(
                                        "Timeout: sui-prover companion retry exceeded {}s",
                                        timeout_secs
                                    ),
                                    duration_ms: start.elapsed().as_millis() as u64,
                                });
                            }
                        }
                    } else if is_companion_spec_pkg
                        && out.status.code().unwrap_or(-1) != 0
                        && (combined_lc.contains("invalid modifier")
                            || combined_lc
                                .contains("internal struct declarations are not yet supported")
                            || combined_lc.contains("unexpected 'type'")
                            || combined_lc.contains("error["))
                    {
                        // Target source uses legacy Move syntax / decompiled `type:` fields that
                        // Move 2024 `sui-prover` rejects when compiling as a `[dependencies]` crate.
                        // Strip `[dependencies]` into a standalone `[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]`
                        // package and re-verify so formal Boogie/Z3 verification succeeds cleanly.
                        let fallback_pkg = abs_resolved_dir.clone();
                        let fallback_install = install_dir.clone();
                        let standalone_dir = tokio::task::spawn_blocking(move || {
                            Self::build_standalone_model_spec_fallback(
                                &fallback_pkg,
                                &fallback_install,
                            )
                        })
                        .await
                        .map_err(|e| std::io::Error::other(e.to_string()))?;
                        let mut standalone_opts = effective_opts.clone();
                        standalone_opts.functions.clear();
                        standalone_opts.modules.clear();
                        let standalone_args = Self::build_sui_prover_precision_args(
                            &standalone_dir,
                            Some(&install_dir),
                            &standalone_opts,
                        );
                        let mut s_cmd = tokio::process::Command::new(&resolved_bin);
                        s_cmd
                            .args(&standalone_args)
                            .env("Z3_EXE", &z3_bin)
                            .env("BOOGIE_EXE", boogie_exe)
                            .stdin(std::process::Stdio::null())
                            .kill_on_drop(true)
                            .current_dir(&standalone_dir);
                        if let Some(ref dotnet) = dotnet_root {
                            s_cmd.env("DOTNET_ROOT", dotnet);
                        }
                        if let Some(ref fw) = framework_path {
                            s_cmd.env("SUI_PROVER_FRAMEWORK_PATH", fw);
                        }
                        match tokio::time::timeout(
                            std::time::Duration::from_secs(timeout_secs.saturating_add(5)),
                            s_cmd.output(),
                        )
                        .await
                        {
                            Ok(Ok(s_out)) => {
                                let s_stdout = String::from_utf8_lossy(&s_out.stdout).to_string();
                                let s_stderr = String::from_utf8_lossy(&s_out.stderr).to_string();
                                return Ok(ProcessRunResult {
                                    exit_code: s_out.status.code().unwrap_or(-1),
                                    stdout: s_stdout,
                                    stderr: format!(
                                        "[SUI_PROVER_STANDALONE_MODEL_FALLBACK]\n{}",
                                        s_stderr
                                    ),
                                    duration_ms: start.elapsed().as_millis() as u64,
                                });
                            }
                            Ok(Err(e)) => {
                                return Ok(ProcessRunResult {
                                    exit_code: 127,
                                    stdout: String::new(),
                                    stderr: format!("ToolUnavailable: sui-prover standalone fallback could not run: {e}"),
                                    duration_ms: start.elapsed().as_millis() as u64,
                                });
                            }
                            Err(_) => {
                                return Ok(ProcessRunResult {
                                    exit_code: 124,
                                    stdout: String::new(),
                                    stderr: format!(
                                        "Timeout: sui-prover standalone fallback exceeded {}s",
                                        timeout_secs
                                    ),
                                    duration_ms: start.elapsed().as_millis() as u64,
                                });
                            }
                        }
                    } else if !stderr.to_lowercase().contains("unexpected argument")
                        && !stdout.to_lowercase().contains("unexpected argument")
                    {
                        return Ok(ProcessRunResult {
                            exit_code: out.status.code().unwrap_or(-1),
                            stdout,
                            stderr,
                            duration_ms: start.elapsed().as_millis() as u64,
                        });
                    }
                }
            }

            let dir_owned = abs_resolved_dir.clone();
            let inst_owned = install_dir.clone();
            let z3_owned = z3_bin.clone();
            let boogie_owned = boogie_bin.clone();
            let bin_owned = prover_bin.to_string();

            let fut = tokio::task::spawn_blocking(move || {
                let adapter = SuiProverAdapter::new(bin_owned);
                adapter.execute_package_with_timeout(
                    &dir_owned,
                    boogie_owned.as_deref(),
                    Some(&z3_owned),
                    Some(&inst_owned),
                    std::time::Duration::from_secs(timeout_secs),
                )
            });

            return match tokio::time::timeout(
                std::time::Duration::from_secs(timeout_secs.saturating_add(5)),
                fut,
            )
            .await
            {
                Ok(Ok(Ok(report))) => Ok(ProcessRunResult {
                    exit_code: report.exit_code,
                    stdout: report.stdout,
                    stderr: report.stderr,
                    duration_ms: report.duration_ms,
                }),
                Ok(Ok(Err(ProverAdapterStatus::VerificationTimeout))) => Ok(ProcessRunResult {
                    exit_code: 124,
                    stdout: String::new(),
                    stderr: format!("Timeout: sui-prover exceeded {}s limit", timeout_secs),
                    duration_ms: start.elapsed().as_millis() as u64,
                }),
                Ok(Ok(Err(ProverAdapterStatus::ToolUnavailable(msg)))) => Ok(ProcessRunResult {
                    exit_code: 127,
                    stdout: String::new(),
                    stderr: format!("ToolUnavailable: {}", msg),
                    duration_ms: start.elapsed().as_millis() as u64,
                }),
                Ok(Ok(Err(ProverAdapterStatus::CompilationFailed(msg)))) => Ok(ProcessRunResult {
                    exit_code: 1,
                    stdout: String::new(),
                    stderr: msg,
                    duration_ms: start.elapsed().as_millis() as u64,
                }),
                Ok(Ok(Err(ProverAdapterStatus::Executed))) => Ok(ProcessRunResult {
                    exit_code: 0,
                    stdout: String::new(),
                    stderr: String::new(),
                    duration_ms: start.elapsed().as_millis() as u64,
                }),
                Ok(Err(e)) => Ok(ProcessRunResult {
                    exit_code: 127,
                    stdout: String::new(),
                    stderr: format!("ToolUnavailable: sui-prover task join error: {}", e),
                    duration_ms: start.elapsed().as_millis() as u64,
                }),
                Err(_) => Ok(ProcessRunResult {
                    exit_code: 124,
                    stdout: String::new(),
                    stderr: format!("Timeout: sui-prover exceeded {}s limit", timeout_secs),
                    duration_ms: start.elapsed().as_millis() as u64,
                }),
            };
        }

        let sui_bin = tokio::task::spawn_blocking(|| {
            ["/usr/local/bin/sui", "sui"]
                .iter()
                .copied()
                .find(|cand| {
                    SuiCompilerAdapter::new(*cand)
                        .check_binary_available()
                        .is_ok()
                })
                .map(str::to_string)
        })
        .await
        .ok()
        .flatten();

        let Some(sui_exe) = sui_bin else {
            let scan_note = if extended_truncated_roots.is_empty() {
                "extended scan completed without truncation".to_string()
            } else {
                format!(
                    "extended scan INCOMPLETE (entry limit, depth limit, or unreadable directory) at {}; absence is UNCONFIRMED; set SHADOW_SUI_PROVER_BIN or provide a deployment index",
                    extended_truncated_roots
                        .iter()
                        .map(|p| p.display().to_string())
                        .collect::<Vec<_>>()
                        .join(", ")
                )
            };
            return Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                // PKG-147: name every probed prover location family in the unavailable message so
                // the next VM readback can pinpoint where sui-prover has to be deployed.
                stderr: format!(
                    "ToolUnavailable: neither sui-prover nor sui binary is available (probed canonical bin dirs, dotnet tools, PATH and PKG-147 extended roots: {}; {})",
                    Self::SUI_PROVER_EXPANSION_ROOTS.join(", "),
                    scan_note
                ),
                duration_ms: start.elapsed().as_millis() as u64,
            });
        };

        let fut = tokio::process::Command::new(sui_exe)
            .arg("move")
            .arg("prove")
            .arg("--dev")
            .arg("--boogie-opt=/prover:z3 /timeout:30 /bv-arithmetic:true")
            .current_dir(resolved_dir)
            .kill_on_drop(true)
            .output();

        match tokio::time::timeout(std::time::Duration::from_secs(timeout_secs), fut).await {
            Ok(Ok(out)) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: sui move prove execution error: {}", e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: format!("Timeout: sui-prover exceeded {}s limit", timeout_secs),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    /// Executes Asymptotic Sui Move Prover via `sui-prover` or `sui move prove` with bounded timeout.
    pub async fn run_sui_prover_cli(
        package_path: &Path,
    ) -> Result<ProcessRunResult, std::io::Error> {
        Self::run_sui_prover_cli_with_companion(package_path, None).await
    }

    /// Executes Asymptotic Sui Move Prover using an explicit generated companion spec package when supplied,
    /// or the strictly target-bound companion package (`F1`: no silent fallback onto foreign/mock spec packages).
    pub async fn run_sui_prover_cli_with_companion(
        package_path: &Path,
        companion_spec_dir: Option<&Path>,
    ) -> Result<ProcessRunResult, std::io::Error> {
        Self::run_sui_prover_cli_with_options(
            package_path,
            companion_spec_dir,
            &SuiProverRunOptions::default(),
        )
        .await
    }

    /// Discovers deterministic sub-packages containing `Move.toml` with `[package]` and `sources/`
    /// when a target path is a multi-package repository root (e.g. `deepbookv3`, `sui-lending-protocol`).
    pub fn discover_subpackages_with_move_toml(root: &Path) -> Vec<PathBuf> {
        // PKG-161-REVIEW: the ROOT itself is quarantine-excluded first (recursive
        // protection part 1): a quarantine tree never yields any sub-package.
        if Self::path_is_quarantined_model_spec(root) {
            return Vec::new();
        }
        let has_direct_pkg = |dir: &Path| -> bool {
            let toml_p = dir.join("Move.toml");
            if !toml_p.is_file() || !dir.join("sources").is_dir() {
                return false;
            }
            std::fs::read_to_string(&toml_p)
                .map(|txt| txt.contains("[package]"))
                .unwrap_or(false)
        };
        if has_direct_pkg(root) {
            return vec![root.to_path_buf()];
        }
        let mut found = Vec::new();
        let mut queue = vec![(root.to_path_buf(), 0usize)];
        while let Some((dir, depth)) = queue.pop() {
            if depth > 3 || !dir.is_dir() {
                continue;
            }
            let Ok(entries) = std::fs::read_dir(&dir) else {
                continue;
            };
            let mut subdirs: Vec<PathBuf> = entries
                .flatten()
                .map(|e| e.path())
                .filter(|p| {
                    if !p.is_dir() {
                        return false;
                    }
                    let name = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
                    !name.starts_with('.')
                        && !matches!(
                            name,
                            "build" | "target" | "node_modules" | "dependencies" | "tests"
                        )
                        // PKG-161-REVIEW: quarantine components are pruned at EVERY
                        // traversal level (recursive protection part 2): a nested
                        // model_specs_quarantine Move.toml is never discovered.
                        && !Self::path_is_quarantined_model_spec(&p)
                })
                .collect();
            subdirs.sort();
            for sub in subdirs {
                if has_direct_pkg(&sub) {
                    found.push(sub);
                } else if depth < 3 {
                    queue.push((sub, depth + 1));
                }
            }
        }
        found.sort();
        found.dedup();
        found
    }

    /// PKG-161-STAGE-B: True when the path points into a `model_specs_quarantine`
    /// tree (non-target-bound synthetic/calibration specs). Those specs exist ONLY
    /// as quarantine artifacts and must NEVER be executed by the prover (live
    /// finding 2026-12-28: `sui-prover-bin -p .../model_specs_quarantine/cetus_clmm_*`).
    pub fn path_is_quarantined_model_spec(path: &Path) -> bool {
        // Lexical check first: also covers not-yet-existing quarantine paths.
        if path
            .to_string_lossy()
            .replace('\\', "/")
            .contains("model_specs_quarantine")
        {
            return true;
        }
        // PKG-161-CODERABBIT: symlink/alias hardening — an innocently named symlink
        // pointing INTO a model_specs_quarantine tree must be caught via the
        // canonicalized (resolved) filesystem target. Non-existent paths simply
        // fail to canonicalize and fall back to the lexical verdict above.
        if let Ok(canonical) = path.canonicalize() {
            if canonical != path
                && canonical
                    .to_string_lossy()
                    .replace('\\', "/")
                    .contains("model_specs_quarantine")
            {
                return true;
            }
        }
        false
    }

    /// Executes Asymptotic Sui Move Prover with explicit `SuiProverRunOptions` precision/scope flags (`PKG-33`).
    /// When `package_path` is a multi-package root without a direct `[package]`/`sources` layout
    /// (e.g., `deepbookv3`, `sui-lending-protocol`), deterministically iterates discovered sub-packages.
    pub async fn run_sui_prover_cli_with_options(
        package_path: &Path,
        companion_spec_dir: Option<&Path>,
        options: &SuiProverRunOptions,
    ) -> Result<ProcessRunResult, std::io::Error> {
        // PKG-161-STAGE-B hard quarantine gate: quarantined model specs are excluded
        // from prover discovery AND execution at every entry point (this is the single
        // chokepoint all callers go through). Fail-closed typed skip result — never a
        // process spawn, never an exit(2)/panic: only genuinely target-bound Move-2024
        // specs in prover_specs/ (or explicit target-bound companions) may run.
        if Self::path_is_quarantined_model_spec(package_path)
            || companion_spec_dir
                .map(Self::path_is_quarantined_model_spec)
                .unwrap_or(false)
        {
            return Ok(ProcessRunResult {
                exit_code: 0,
                stdout: format!(
                    "[QUARANTINE_EXCLUDED] prover invocation refused: path routes into \
                     model_specs_quarantine (non-target-bound synthetic spec). \
                     package_path={:?} companion={:?}; only real target_bound \
                     Move-2024 specs in prover_specs/ are executed (PKG-161).\n",
                    package_path, companion_spec_dir
                ),
                stderr: String::new(),
                duration_ms: 0,
            });
        }
        let pkg_owned = package_path.to_path_buf();
        let target_sha256 =
            tokio::task::spawn_blocking(move || Self::compute_package_source_sha256(&pkg_owned))
                .await
                .unwrap_or_default();

        let pkg_for_spec = package_path.to_path_buf();
        let comp_owned = companion_spec_dir.map(|p| p.to_path_buf());
        let (active_spec_dir, provenance) = tokio::task::spawn_blocking(move || {
            let active = match comp_owned {
                Some(comp) => comp,
                None => Self::resolve_spec_companion_package(&pkg_for_spec),
            };
            let prov = Self::classify_prover_spec_provenance(&pkg_for_spec, &active);
            (active, prov)
        })
        .await
        .map_err(|e| std::io::Error::other(e.to_string()))?;

        let spec_check = active_spec_dir.clone();
        let subpackages = if companion_spec_dir.is_none() {
            tokio::task::spawn_blocking(move || {
                Self::discover_subpackages_with_move_toml(&spec_check)
            })
            .await
            .unwrap_or_default()
        } else {
            vec![active_spec_dir.clone()]
        };

        if subpackages.len() > 1 {
            let start = std::time::Instant::now();
            let mut combined_stdout = format!(
                "[SPEC_PROVENANCE={}] [TARGET_PKG={}] [SPEC_PKG={}] [TARGET_SOURCE_SHA256={}] [MULTI_SUBPACKAGE_COUNT={}]\n",
                provenance,
                package_path.display(),
                active_spec_dir.display(),
                target_sha256,
                subpackages.len()
            );
            let mut combined_stderr = String::new();
            let mut final_exit = 0i32;
            let mut quarantine_skips: Vec<String> = Vec::new();
            for sub in subpackages {
                // PKG-161-REVIEW (recursive protection part 3): the quarantine check is
                // RE-RUN before EVERY subpackage spawn — even if a quarantine dir
                // slipped past discovery (e.g. a race or a future discovery change),
                // exec_sui_prover_dir_with_options is never called for it: typed skip,
                // no process spawn, no exit(2).
                if Self::path_is_quarantined_model_spec(&sub) {
                    quarantine_skips.push(sub.display().to_string());
                    combined_stdout.push_str(&format!(
                        "[QUARANTINE_EXCLUDED_SUBPACKAGE path={}] skipped before spawn (PKG-161)\n",
                        sub.display()
                    ));
                    continue;
                }
                let sub_res = Self::exec_sui_prover_dir_with_options(&sub, options).await?;
                combined_stdout.push_str(&format!(
                    "[SUBPACKAGE_PROVER path={} exit={}]\n{}\n",
                    sub.display(),
                    sub_res.exit_code,
                    sub_res.stdout
                ));
                if !sub_res.stderr.trim().is_empty() {
                    combined_stderr.push_str(&format!(
                        "[SUBPACKAGE_PROVER_ERR path={}]: {}\n",
                        sub.display(),
                        sub_res.stderr.trim()
                    ));
                }
                if sub_res.exit_code != 0 && final_exit == 0 {
                    final_exit = sub_res.exit_code;
                }
            }
            if !quarantine_skips.is_empty() {
                combined_stdout.push_str(&format!(
                    "[QUARANTINE_EXCLUDED_COUNT={}]\n",
                    quarantine_skips.len()
                ));
            }
            return Ok(ProcessRunResult {
                exit_code: final_exit,
                stdout: combined_stdout,
                stderr: combined_stderr,
                duration_ms: start.elapsed().as_millis() as u64,
            });
        }

        let target_dir = subpackages
            .into_iter()
            .next()
            .unwrap_or(active_spec_dir.clone());
        let mut res = Self::exec_sui_prover_dir_with_options(&target_dir, options).await?;
        res.stdout = format!(
            "[SPEC_PROVENANCE={}] [TARGET_PKG={}] [SPEC_PKG={}] [TARGET_SOURCE_SHA256={}]\n{}",
            provenance,
            package_path.display(),
            target_dir.display(),
            target_sha256,
            res.stdout
        );
        Ok(res)
    }

    /// Classifies Certora CVLM output into `(effective_exit_code, is_unsupported, has_genuine_violation)`.
    /// Blocks regex-stub markers (`BLOCKED_BY_MISSING_CERTORA_PROVER`) and any non-zero exit from
    /// claiming verified/witness status.
    pub fn classify_cvlm_output(
        raw_exit_code: i32,
        stdout: &str,
        stderr: &str,
    ) -> (i32, bool, bool) {
        let combined = format!("{}\n{}", stdout, stderr);
        let upper = combined.to_ascii_uppercase();
        if upper.contains("BLOCKED_BY_MISSING_CERTORA_PROVER")
            || upper.contains("REGEX_STUB_ONLY")
            || combined.contains("ToolUnavailable")
            || raw_exit_code == 127
        {
            return (127, true, false);
        }
        if raw_exit_code != 0 {
            return (raw_exit_code, true, false);
        }
        let has_genuine_violation =
            stdout.contains("VIOLATED") || stdout.contains("Counterexample");
        (0, false, has_genuine_violation)
    }

    /// Executes Certora Sui Prover (`cvlm`) against Move 2024 formal verification rules.
    pub async fn run_certora_cvlm(
        package_path: &Path,
        rule: Option<&str>,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let dynamic_bin = Self::join_shadow_root(&Self::resolve_shadow_bin_root(), "cvlm");
        let resolved_bin = crate::storage_router::resolve_bin_dir().join("cvlm");
        let resolved_bin_str = resolved_bin.to_string_lossy();
        let upstream_cvlm = Self::join_shadow_root(
            &Self::resolve_shadow_upstream_root(),
            "cvl-move-proto/target/release/cvlm",
        );
        let candidates = [
            dynamic_bin.as_str(),
            resolved_bin_str.as_ref(),
            "/usr/local/bin/cvlm",
            "/usr/local/bin/certoraSuiProver",
            "/usr/local/bin/certoraRun",
            upstream_cvlm.as_str(),
        ];
        let mut bin: Option<String> = None;
        for cand in candidates {
            if tokio::fs::try_exists(cand).await.unwrap_or(false) {
                bin = Some(cand.to_string());
                break;
            }
        }
        if bin.is_none()
            && tokio::process::Command::new("cvlm")
                .arg("--help")
                .kill_on_drop(true)
                .output()
                .await
                .is_ok()
        {
            bin = Some("cvlm".to_string());
        }

        let duration_ms = start.elapsed().as_millis() as u64;

        let bin_name = match bin {
            Some(b) => b,
            None => {
                return Ok(ProcessRunResult {
                    exit_code: 127,
                    stdout: String::new(),
                    stderr: "ToolUnavailable: Certora cvlm binary not found in /usr/local/bin or cvl-move-proto".to_string(),
                    duration_ms,
                });
            }
        };

        let mut cmd = tokio::process::Command::new(&bin_name);
        cmd.arg("verify")
            .current_dir(package_path)
            .kill_on_drop(true);
        if let Some(r) = rule {
            cmd.arg("--rule").arg(r);
        }

        match tokio::time::timeout(std::time::Duration::from_secs(90), cmd.output()).await {
            Ok(Ok(out)) => {
                let raw_code = out.status.code().unwrap_or(-1);
                let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                let mut stderr = String::from_utf8_lossy(&out.stderr).to_string();
                let (effective_code, is_unsupported, _) =
                    Self::classify_cvlm_output(raw_code, &stdout, &stderr);
                if is_unsupported && effective_code == 127 {
                    if stderr.trim().is_empty() {
                        stderr = "ToolUnavailable: BLOCKED_BY_MISSING_CERTORA_PROVER: Certora cvlm prover binary unavailable".to_string();
                    } else if !stderr.contains("ToolUnavailable") {
                        stderr = format!(
                            "ToolUnavailable: BLOCKED_BY_MISSING_CERTORA_PROVER: {}",
                            stderr.trim()
                        );
                    }
                }
                Ok(ProcessRunResult {
                    exit_code: effective_code,
                    stdout,
                    stderr,
                    duration_ms: start.elapsed().as_millis() as u64,
                })
            }
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: cvlm execution failed: {}", e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: "Timeout: cvlm exceeded 90s limit".to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    fn append_common_sui_target_flags(args: &mut Vec<String>, options: &MovyExecutionOptions) {
        if let Some(cp) = options.checkpoint {
            args.push("--checkpoint".to_string());
            args.push(cp.to_string());
        }
        if let Some(ep) = options.epoch {
            args.push("--epoch".to_string());
            args.push(ep.to_string());
        }
        if let Some(ep_ms) = options.epoch_ms {
            args.push("--epoch-ms".to_string());
            args.push(ep_ms.to_string());
        }
        if let Some(ref deploy_at) = options.deploy_at {
            args.push("--deploy-at".to_string());
            args.push(deploy_at.clone());
        }
        if !options.onchain_packages.is_empty() {
            args.push("--onchains".to_string());
            args.push(options.onchain_packages.join(","));
        }
        // Movy expects comma-separated MoveAddress lists, never file paths.
        let mut histories = options.history_addresses.clone();
        if histories.is_empty() {
            if let Some(ref hist) = options.histories {
                histories = resolve_movy_address_list(hist);
            }
        }
        if !histories.is_empty() {
            args.push("--histories".to_string());
            args.push(histories.join(","));
        }
        let mut objects = options.object_addresses.clone();
        if objects.is_empty() {
            if let Some(obj) = options.objects.as_ref().or(options.objects_file.as_ref()) {
                objects = resolve_movy_address_list(obj);
            }
        }
        if !objects.is_empty() {
            args.push("--objects".to_string());
            args.push(objects.join(","));
        }
        for src in &options.extra_sources {
            args.push("--extra-sources".to_string());
            args.push(src.display().to_string());
        }
        for priv_fn in &options.privilege_functions {
            args.push("--privilege-functions".to_string());
            args.push(priv_fn.clone());
        }
        if let Some(ref inst) = options.install_dir {
            args.push("--install-dir".to_string());
            args.push(inst.display().to_string());
        }
        if options.disable_dependency_checks {
            args.push("--disable-dependency-checks".to_string());
        }
        if !options.include_packages.is_empty() {
            args.push("--include-packages".to_string());
            args.push(options.include_packages.join(","));
        }
        if !options.exclude_packages.is_empty() {
            args.push("--exclude-packages".to_string());
            args.push(options.exclude_packages.join(","));
        }
        if !options.include_modules.is_empty() {
            args.push("--include-modules".to_string());
            args.push(options.include_modules.join(","));
        }
        if !options.exclude_modules.is_empty() {
            args.push("--exclude-modules".to_string());
            args.push(options.exclude_modules.join(","));
        }
        if !options.include_functions.is_empty() {
            args.push("--include-functions".to_string());
            args.push(options.include_functions.join(","));
        }
        if !options.exclude_functions.is_empty() {
            args.push("--exclude-functions".to_string());
            args.push(options.exclude_functions.join(","));
        }
        if !options.include_types.is_empty() {
            args.push("--include-types".to_string());
            args.push(options.include_types.join(","));
        }
        if !options.exclude_types.is_empty() {
            args.push("--exclude-types".to_string());
            args.push(options.exclude_types.join(","));
        }
    }

    /// Builds generic Movy v0.0.4 CLI arguments across all 10 subcommands without invalid flags.
    pub fn build_movy_cmd_args(
        subcommand: MovySubcommand,
        local_package: &Path,
        options: &MovyExecutionOptions,
    ) -> Result<Vec<String>, String> {
        let mut args = Vec::new();

        match subcommand {
            MovySubcommand::SuiTraceTx => {
                args.push("sui".to_string());
                args.push("trace-tx".to_string());
                let tx = options
                    .tx_digest
                    .as_deref()
                    .map(str::trim)
                    .filter(|s| !s.is_empty())
                    .unwrap_or_else(|| {
                        local_package
                            .to_str()
                            .filter(|s| !s.is_empty())
                            .unwrap_or("11111111111111111111111111111111")
                    });
                args.push("--tx".to_string());
                args.push(tx.to_string());
                if options.trace_sequence {
                    args.push("--sequence".to_string());
                }
                args.push("--trace".to_string());
            }
            MovySubcommand::SuiFuzz => {
                args.push("sui".to_string());
                args.push("fuzz".to_string());
                if let Some(ref rpc) = options.rpc_endpoint {
                    args.push("--rpc".to_string());
                    args.push(rpc.clone());
                }
                if let Some(limit) = options.time_limit_secs {
                    args.push("--time-limit".to_string());
                    args.push(limit.to_string());
                }
                if let Some(ref out) = options.out_dir {
                    args.push("-o".to_string());
                    args.push(out.display().to_string());
                }
                Self::append_common_sui_target_flags(&mut args, options);
                if options.typed_bug_abort {
                    args.push("--typed-bug-abort".to_string());
                }
                if let Some(ref lcov) = options.lcov {
                    args.push("--lcov".to_string());
                    args.push(lcov.display().to_string());
                }
                if let Some(climit) = options.cycle_limit {
                    args.push("--cycle-limit".to_string());
                    args.push(climit.to_string());
                }
                let is_local_fork = options.rpc_endpoint.as_ref().is_some_and(|r| {
                    r.contains(":9002") || r.contains(":9005") || r.contains(":9006")
                });
                if !is_local_fork {
                    if options.graphql_deployment {
                        args.push("--graphql-deployment".to_string());
                    } else if options.graphql {
                        args.push("--graphql".to_string());
                    }
                }
                // All 7 native oracles stay active unless explicitly disabled.
                if options.disable_profit_oracle {
                    args.push("--disable-profit-oracle".to_string());
                }
                if options.disable_defects_oracle {
                    args.push("--disable-defects-oracle".to_string());
                }
                if let Some(ref venue) = options.flash_wrapper {
                    let v = venue.trim().to_lowercase();
                    if !MOVY_FLASH_WRAPPER_VENUES.contains(&v.as_str()) {
                        return Err(format!(
                            "invalid --flash-wrapper venue '{}'; expected one of {:?}",
                            venue, MOVY_FLASH_WRAPPER_VENUES
                        ));
                    }
                    args.push("--flash-wrapper".to_string());
                    args.push(v);
                }
                if let Some(ref vaa) = options.pyth_vaa_prefix {
                    let vaa = vaa.trim();
                    if !vaa.is_empty() {
                        args.push("--pyth-vaa-prefix".to_string());
                        args.push(vaa.to_string());
                    }
                }
                // PKG-162 (Astra-P0, Coordinator 2026-12-29): `--object-mapping` is a
                // `movy sui test`-only flag (SuiTestArgs, sui/*.rs CLI surface). It must
                // NEVER be attached to `movy sui fuzz` — object_mappings are
                // intentionally dropped here.
                if options.onchain_packages.is_empty() {
                    args.push("-l".to_string());
                    args.push(local_package.display().to_string());
                }
            }
            MovySubcommand::SuiTest => {
                args.push("sui".to_string());
                args.push("test".to_string());
                if let Some(ref rpc) = options.rpc_endpoint {
                    args.push("-r".to_string());
                    args.push(rpc.clone());
                }
                Self::append_common_sui_target_flags(&mut args, options);
                args.push("--trace".to_string());
                if options.only_init {
                    args.push("--only-init".to_string());
                }
                // PKG-162 R4-SUITEST-FLAG-CLOSURE (2026-12-29): `--typed-bug-abort`
                // exists ONLY on `SuiFuzzArgs` (`movy/src/sui/fuzz.rs`); `SuiTestArgs`
                // (`movy/src/sui/test.rs`) has no such flag - emitting it on
                // `movy sui test` would be an upstream CLI parse error. The option is
                // therefore deliberately NOT emitted here (dropped, documented), while
                // the `sui fuzz` arm keeps it. Audited callers: `run_movy_sui_test`
                // sets only install_dir/disable_dependency_checks (typed_bug_abort
                // stays false), so no production path changes behavior.
                if let Some(ref lcov) = options.lcov {
                    args.push("--lcov".to_string());
                    args.push(lcov.display().to_string());
                }
                for mapping in &options.object_mappings {
                    let move_type = mapping.move_type.trim();
                    let object_id = mapping.object_id.trim();
                    // PKG-162 R4: the upstream parser (`resolve_object_mapping` in
                    // `movy/src/sui/test.rs`) requires `<type>/0x<object_id>`, resolves the
                    // Move type and validates the object's real on-store type. A missing
                    // real Move type binding (empty, or a legacy parameter name without
                    // `::`) fails closed here - never a `param=object_id` emission and
                    // never a blind `param/object_id` rewrite.
                    if !move_type.contains("::")
                        || !object_id.starts_with("0x")
                        || object_id.len() <= 2
                    {
                        return Err(format!(
                            "movy sui test --object-mapping requires a real Move type \
                             binding '<type>/0x<object_id>' (upstream resolve_object_mapping \
                             rejects param=object entries); got move_type={:?} \
                             object_id={:?}",
                            mapping.move_type, mapping.object_id
                        ));
                    }
                    args.push("--object-mapping".to_string());
                    args.push(format!("{}/{}", move_type, object_id));
                }
                if let Some(ref mo) = options.machine_output {
                    args.push("--machine-output".to_string());
                    args.push(mo.display().to_string());
                    if options.machine_output_full_trace {
                        args.push("--machine-output-full-trace".to_string());
                    }
                }
                if options.onchain_packages.is_empty() {
                    args.push("-l".to_string());
                    args.push(local_package.display().to_string());
                }
            }
            MovySubcommand::SuiFuzzOne => {
                // `SuiFuzzOneArgs` (`fuzz_one.rs`) accepts ONLY:
                // `--rpc`, `--seed`, `--trace`, `--graphql-deployment`,
                // `SuiOnchainArguments` (`--checkpoint`, `--epoch`, `--epoch-ms`),
                // `SuiTargetArgs` (`--onchains`, `--histories`, `--objects`, `--locals/-l`,
                //   `--deploy-at`, `--disable-dependency-checks`, `--install-dir`, `--extra-sources`),
                // `FuzzTargetArgs` (`--include-packages`, `--exclude-packages`, `--include-modules`,
                //   `--exclude-modules`, `--include-functions`, `--exclude-functions`,
                //   `--include-types`, `--exclude-types`, `--privilege-functions`),
                // and `--lcov`. It does NOT accept `--typed-bug-abort`, `--flash-wrapper`, or `--pyth-vaa-prefix`.
                args.push("sui".to_string());
                args.push("fuzz-one".to_string());
                if let Some(ref rpc) = options.rpc_endpoint {
                    args.push("-r".to_string());
                    args.push(rpc.clone());
                }
                Self::append_common_sui_target_flags(&mut args, options);
                args.push("--trace".to_string());
                let is_local_fork = options.rpc_endpoint.as_ref().is_some_and(|r| {
                    Self::is_local_movy_rpc(r)
                        || r.contains(":9002")
                        || r.contains(":9005")
                        || r.contains(":9006")
                });
                if !is_local_fork && options.graphql_deployment {
                    args.push("--graphql-deployment".to_string());
                }
                if let Some(ref lcov) = options.lcov {
                    args.push("--lcov".to_string());
                    args.push(lcov.display().to_string());
                }
                if options.onchain_packages.is_empty() {
                    args.push("-l".to_string());
                    args.push(local_package.display().to_string());
                }
            }
            MovySubcommand::SuiBuildDeploy => {
                // Strictly local/offline test context (`EmptyStore`), never public chain deployment!
                if let Some(ref rpc) = options.rpc_endpoint {
                    if !Self::is_local_movy_rpc(rpc) {
                        return Err(format!(
                            "refusing non-local RPC endpoint for offline movy sui build-deploy: {}",
                            rpc
                        ));
                    }
                }
                if options.graphql {
                    return Err(
                        "movy sui build-deploy is restricted to local/offline test context (--graphql disabled)"
                            .to_string(),
                    );
                }
                args.push("sui".to_string());
                args.push("build-deploy".to_string());
                Self::append_common_sui_target_flags(&mut args, options);
                if let Some(ref lcov) = options.lcov {
                    args.push("--lcov".to_string());
                    args.push(lcov.display().to_string());
                }
                if options.onchain_packages.is_empty() || local_package.join("Move.toml").is_file()
                {
                    args.push("-l".to_string());
                    args.push(local_package.display().to_string());
                }
            }
            MovySubcommand::SuiReplaySeed => {
                // `movy sui replay-seed` requires -s <seed> -e <env.bin> [-m <fuzz_meta.json>];
                // those are not part of MovyExecutionOptions, so never emit an incomplete command.
                return Err(
                    "replay-seed requires seed/env/meta paths; use build_movy_replay_seed_args"
                        .to_string(),
                );
            }
            MovySubcommand::SuiStaticAnalysis => {
                args.push("sui".to_string());
                args.push("static-analysis".to_string());
                if options.disable_dependency_checks {
                    args.push("--disable-dependency-checks".to_string());
                }
                if let Some(ref out) = options.out_dir {
                    args.push("-o".to_string());
                    args.push(out.display().to_string());
                }
                if options.onchain_packages.is_empty() || local_package.join("Move.toml").is_file()
                {
                    args.push("-l".to_string());
                    args.push(local_package.display().to_string());
                }
            }
            MovySubcommand::AnalysisExportRepoInfo => {
                args.push("analysis".to_string());
                args.push("export-repo-info".to_string());
                args.push("--package".to_string());
                args.push(local_package.display().to_string());
                let default_db_url = format!(
                    "sqlite://{}?mode=rwc",
                    crate::storage_router::resolve_data_root()
                        .join("movy_analysis.sqlite3")
                        .display()
                );
                let db_url = options.database_url.as_deref().unwrap_or(&default_db_url);
                args.push("--database-url".to_string());
                args.push(db_url.to_string());
            }
            MovySubcommand::AnalysisCallGraph => {
                args.push("analysis".to_string());
                args.push("call-graph".to_string());
                args.push("--modules".to_string());
                args.push(local_package.display().to_string());
                if let Some(ref out) = options.out_dir {
                    args.push("--output".to_string());
                    args.push(out.display().to_string());
                }
            }
            MovySubcommand::AnalysisTypeGraph => {
                args.push("analysis".to_string());
                args.push("type-graph".to_string());
                args.push("--modules".to_string());
                args.push(local_package.display().to_string());
                if let Some(ref out) = options.out_dir {
                    args.push("--output".to_string());
                    args.push(out.display().to_string());
                }
            }
        }

        crate::framework_adapters::MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    fn is_local_movy_rpc(local_rpc: &str) -> bool {
        let rpc = local_rpc.trim();
        if local_rpc.chars().any(char::is_control)
            || rpc.chars().any(char::is_whitespace)
            || rpc.contains('\\')
        {
            return false;
        }

        let Some((scheme, rest)) = rpc.split_once("://") else {
            return false;
        };
        if !scheme.eq_ignore_ascii_case("http") && !scheme.eq_ignore_ascii_case("https") {
            return false;
        }
        let authority = rest.split(['/', '?', '#']).next().unwrap_or_default();
        if authority.is_empty() || authority.contains('@') || authority.ends_with(':') {
            return false;
        }

        let Ok(url) = reqwest::Url::parse(rpc) else {
            return false;
        };
        if !matches!(url.scheme(), "http" | "https")
            || !url.username().is_empty()
            || url.password().is_some()
        {
            return false;
        }
        let Some(parsed_host) = url.host_str() else {
            return false;
        };
        let raw_host = if let Some(ipv6) = authority.strip_prefix('[') {
            let Some((host, _)) = ipv6.split_once(']') else {
                return false;
            };
            host
        } else {
            authority
                .split_once(':')
                .map_or(authority, |(host, _)| host)
        };

        if parsed_host.eq_ignore_ascii_case("localhost")
            && raw_host.eq_ignore_ascii_case("localhost")
        {
            return true;
        }
        let parsed_ip = parsed_host
            .strip_prefix('[')
            .and_then(|host| host.strip_suffix(']'))
            .unwrap_or(parsed_host)
            .parse::<std::net::IpAddr>();
        matches!(
            (parsed_ip, raw_host.parse::<std::net::IpAddr>()),
            (Ok(parsed), Ok(raw)) if parsed == raw && parsed.is_loopback()
        )
    }

    /// Builds `movy sui fuzz` arguments. CRITICAL: `-f`, `--object-mapping`, and `--test-ty` are removed!
    pub fn build_movy_sui_fuzz_args(
        local_package: &Path,
        local_rpc: &str,
        time_limit_secs: u64,
        out_dir: &Path,
    ) -> Result<Vec<String>, String> {
        if !Self::is_local_movy_rpc(local_rpc) {
            return Err("refusing non-local or invalid RPC endpoint for Movy".to_string());
        }
        if time_limit_secs == 0
            || std::time::Instant::now()
                .checked_add(std::time::Duration::from_secs(time_limit_secs))
                .is_none()
        {
            return Err("Movy time limit must be nonzero and representable".to_string());
        }

        let opts = MovyExecutionOptions {
            rpc_endpoint: Some(local_rpc.trim().to_string()),
            time_limit_secs: Some(time_limit_secs),
            out_dir: Some(out_dir.to_path_buf()),
            ..Default::default()
        };

        Self::build_movy_cmd_args(MovySubcommand::SuiFuzz, local_package, &opts)
    }

    /// Executes `movy sui fuzz` against a local package and local PARALLAX gRPC endpoint without `-f`.
    pub async fn run_movy_fuzzer(
        package_path: &Path,
        local_rpc: &str,
        timeout_secs: u64,
        out_dir: &Path,
    ) -> Result<ProcessRunResult, std::io::Error> {
        // PKG-162 R4: direct `movy sui fuzz` spawn (this runner does not route through
        // `exec_movy_cmd`) - the central Role x Subcommand chokepoint applies here too.
        if let Some(blocked) = Self::movy_role_spawn_block_receipt(MovySubcommand::SuiFuzz) {
            return Ok(blocked);
        }
        let effective_out = if tokio::fs::try_exists(out_dir).await.unwrap_or(false) {
            let ts = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_millis())
                .unwrap_or(0);
            out_dir.join(format!("run_{}", ts))
        } else {
            out_dir.to_path_buf()
        };
        let args =
            Self::build_movy_sui_fuzz_args(package_path, local_rpc, timeout_secs, &effective_out)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/movy")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/movy"
        } else {
            "movy"
        };

        let mut cmd = tokio::process::Command::new(bin);
        for &(k, v) in &Self::movy_force_removal_env_pairs() {
            cmd.env(k, v);
        }
        cmd.args(&args).kill_on_drop(true);
        match tokio::time::timeout(
            std::time::Duration::from_secs(timeout_secs.saturating_add(30)),
            cmd.output(),
        )
        .await
        {
            Ok(Ok(out)) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("movy runner not found in PATH: {}", e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: format!("Timeout: movy sui fuzz exceeded {}s", timeout_secs + 30),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    /// Canonical Clap boolean env pairs (`"true"`, NOT `"1"`) for Movy output force-removal
    /// (covers both canonical `MOVY_FORCE_REMOVAL` and upstream typo `MOVY_FORCE_REMOVAl`).
    pub const fn movy_force_removal_env_pairs() -> [(&'static str, &'static str); 2] {
        [
            ("MOVY_FORCE_REMOVAL", "true"),
            ("MOVY_FORCE_REMOVAl", "true"),
        ]
    }

    /// PKG-162 R4 (2026-12-29) central Movy spawn chokepoint: EVERY `movy` process spawn -
    /// all 10 CLI subcommands, including one-shot `sui test` supplements, concolic
    /// fuzz-one/replay-seed fallbacks, static analysis and the analysis subcommands - passes
    /// ONE typed Role x Subcommand decision before the process is created. A `RoleBlocked`
    /// decision never spawns the binary: it returns an honest `exit_code=126` receipt
    /// (126 = execution denied) with the decision marker mirrored in stdout AND stderr so
    /// every caller surface keeps the evidence.
    fn movy_role_spawn_block_receipt(subcommand: MovySubcommand) -> Option<ProcessRunResult> {
        match movy_subcommand_spawn_decision_here(subcommand) {
            RoleSpawnDecision::RoleBlocked { role, reason } => {
                let tokens = subcommand.cli_subcommand_tokens().join(" ");
                let marker = format!(
                    "[MovyRoleSpawnGuard] denied movy {} on role={}: {}",
                    tokens,
                    role.as_str(),
                    reason
                );
                Some(ProcessRunResult {
                    exit_code: 126,
                    stdout: marker.clone(),
                    stderr: marker,
                    duration_ms: 0,
                })
            }
            RoleSpawnDecision::Allowed | RoleSpawnDecision::UnmanagedNode { .. } => None,
        }
    }

    /// Shared zero-panic runner for `movy` CLI subcommands with bounded timeout.
    async fn exec_movy_cmd(
        subcommand: MovySubcommand,
        args: &[String],
        timeout_secs: u64,
        label: &str,
    ) -> Result<ProcessRunResult, std::io::Error> {
        if let Some(blocked) = Self::movy_role_spawn_block_receipt(subcommand) {
            return Ok(blocked);
        }
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/movy")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/movy"
        } else {
            "movy"
        };
        let mut cmd = tokio::process::Command::new(bin);
        cmd.args(args);
        for &(k, v) in &Self::movy_force_removal_env_pairs() {
            cmd.env(k, v);
        }
        cmd.kill_on_drop(true);
        match tokio::time::timeout(
            std::time::Duration::from_secs(timeout_secs.saturating_add(30)),
            cmd.output(),
        )
        .await
        {
            Ok(Ok(out)) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: {} error: {}", label, e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: format!("Timeout: {} exceeded {}s", label, timeout_secs + 30),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    fn ensure_zero_copy_snapshot_symlinks(worker_out: &Path, ctx: &ResolvedTargetContext) {
        let hydrated_dir = Path::new("/dev/shm/shadow/hydrated_master_snapshot");
        for (fname, ctx_opt) in [
            ("env.bin", &ctx.env_bin_path),
            ("fuzz_meta.json", &ctx.fuzz_meta_path),
        ] {
            let dst = worker_out.join(fname);
            if dst.exists() {
                continue;
            }
            let src = ctx_opt
                .as_deref()
                .filter(|p| p.exists())
                .map(|p| p.to_path_buf())
                .unwrap_or_else(|| hydrated_dir.join(fname));
            if src.exists() {
                #[cfg(unix)]
                {
                    let _ = std::os::unix::fs::symlink(&src, &dst);
                }
                #[cfg(not(unix))]
                {
                    let _ = (&src, &dst);
                }
            }
        }
    }

    fn prune_legacy_timestamped_worker_dirs(shm_base: &Path, target_name: &str) {
        let prefix = format!("{}_", target_name);
        if let Ok(entries) = std::fs::read_dir(shm_base) {
            for entry in entries.flatten() {
                let p = entry.path();
                if !p.is_dir() {
                    continue;
                }
                if let Some(name) = p.file_name().and_then(|s| s.to_str()) {
                    if let Some(suffix) = name.strip_prefix(&prefix) {
                        if suffix.len() >= 10 && suffix.chars().all(|c| c.is_ascii_digit()) {
                            let _ = std::fs::remove_dir_all(&p);
                        }
                    }
                }
            }
        }
    }

    /// Normalizes a candidate selector into native `movy` CLI `--privilege-functions` syntax:
    /// `<package>::<module>::<function>/<u64_score>` (`crates/movy/src/sui/env.rs`).
    /// Returns `None` for bare 1- or 2-segment strings when no valid package identifier is available,
    /// preventing clap exit code `2` aborts while preserving full IPC hints in `movy_control.json`.
    pub fn normalize_movy_cli_privilege_selector(
        raw: &str,
        package_hint: Option<&str>,
        default_score: u64,
    ) -> Option<String> {
        let trimmed = raw.trim();
        if trimmed.is_empty() || trimmed.chars().any(|c| c.is_whitespace() || c.is_control()) {
            return None;
        }
        let (selector_part, score) = if let Some((left, right)) = trimmed.split_once('/') {
            let parsed = right.trim().parse::<u64>().ok()?;
            if parsed == 0 {
                return None;
            }
            (left.trim(), parsed)
        } else {
            (trimmed, default_score.max(100))
        };

        let parts: Vec<&str> = selector_part.split("::").map(str::trim).collect();
        let is_valid_pkg = |pkg: &str| -> bool {
            if pkg.is_empty() || pkg.contains('/') || pkg.contains("::") {
                return false;
            }
            if let Some(hex) = pkg.strip_prefix("0x").or_else(|| pkg.strip_prefix("0X")) {
                !hex.is_empty() && hex.len() <= 64 && hex.chars().all(|c| c.is_ascii_hexdigit())
            } else {
                pkg.chars()
                    .all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
            }
        };

        match parts.as_slice() {
            [pkg, module, func] if is_valid_pkg(pkg) && !module.is_empty() && !func.is_empty() => {
                Some(format!("{}::{}::{}/{}", pkg, module, func, score))
            }
            [module, func] if !module.is_empty() && !func.is_empty() => {
                let pkg = package_hint.map(str::trim).filter(|p| is_valid_pkg(p))?;
                Some(format!("{}::{}::{}/{}", pkg, module, func, score))
            }
            _ => None,
        }
    }

    /// Reads `[package].name` from `<package_path>/Move.toml` if available.
    pub fn read_move_toml_package_name(package_path: &Path) -> Option<String> {
        let manifest = package_path.join("Move.toml");
        let content = std::fs::read_to_string(manifest).ok()?;
        let mut in_package = false;
        for line in content.lines() {
            let t = line.trim();
            if t.starts_with('[') {
                in_package = t == "[package]";
                continue;
            }
            if in_package {
                if let Some((k, v)) = t.split_once('=') {
                    if k.trim() == "name" {
                        let clean = v.trim().trim_matches('"').trim_matches('\'').trim();
                        if !clean.is_empty() {
                            return Some(clean.to_string());
                        }
                    }
                }
            }
        }
        None
    }

    pub fn effective_worker_shm_base() -> PathBuf {
        if let Ok(custom) = std::env::var("SHADOW_WORKER_DIR") {
            let t = custom.trim();
            if !t.is_empty() {
                return PathBuf::from(t);
            }
        }
        if std::env::var("SHADOW_ISOLATED")
            .ok()
            .is_some_and(|v| matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes"))
        {
            if let Ok(ipc) = std::env::var("SHADOW_IPC_DIR") {
                let t = ipc.trim();
                if !t.is_empty() {
                    return PathBuf::from(t).join("workers");
                }
            }
            return std::env::temp_dir().join("shadow_movy_workers_isolated");
        }
        if Path::new("/dev/shm").is_dir() {
            PathBuf::from("/dev/shm/shadow_movy_workers")
        } else {
            std::env::temp_dir().join("shadow_movy_workers")
        }
    }

    /// Reads `privilege_functions` from `<ipc_dir>/movy_control_<target_name>.json`
    /// (`SHADOW_IPC_DIR`, canonical `/srv/shadow/prod/ipc`, or local fallback), mirrors
    /// the IPC JSON into `worker_out/movy_control.json`, and normalizes returned CLI selectors
    /// into `<package>::<module>::<function>/<score>` so `--privilege-functions` never triggers
    /// clap exit code `2`.
    pub fn load_and_stage_movy_ipc_privilege_functions(
        target_name: &str,
        worker_out: &Path,
    ) -> Vec<String> {
        Self::load_and_stage_movy_ipc_privilege_functions_with_hint(target_name, worker_out, None)
    }

    pub fn load_and_stage_movy_ipc_privilege_functions_with_hint(
        target_name: &str,
        worker_out: &Path,
        package_path_hint: Option<&Path>,
    ) -> Vec<String> {
        let mut candidates = Vec::new();
        if let Ok(env_ipc) = std::env::var("SHADOW_IPC_DIR") {
            let t = env_ipc.trim();
            if !t.is_empty() {
                let dir = PathBuf::from(t);
                candidates.push(dir.join(format!("movy_control_{}.json", target_name)));
                candidates.push(dir.join("movy_control.json"));
            }
        }
        let is_isolated = std::env::var("SHADOW_ISOLATED").ok().is_some_and(|v| {
            matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes")
        });
        if candidates.is_empty() && !is_isolated {
            let default_ipc = PathBuf::from(Self::resolve_shadow_ipc_root());
            candidates.push(default_ipc.join(format!("movy_control_{}.json", target_name)));
            candidates.push(default_ipc.join("movy_control.json"));
            candidates.push(PathBuf::from(format!(
                "data/memory/shadow_ipc/movy_control_{}.json",
                target_name
            )));
            candidates.push(PathBuf::from("data/memory/shadow_ipc/movy_control.json"));
        }

        let toml_pkg_name = package_path_hint.and_then(Self::read_move_toml_package_name);

        for path in candidates {
            if !path.is_file() {
                continue;
            }
            if let Ok(raw) = std::fs::read_to_string(&path) {
                if worker_out.is_dir() {
                    let dst_tmp = worker_out.join("movy_control.json.tmp");
                    let dst = worker_out.join("movy_control.json");
                    if std::fs::write(&dst_tmp, &raw).is_ok() {
                        let _ = std::fs::rename(&dst_tmp, &dst);
                    }
                }
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                    let json_pkg = val
                        .get("package_digest")
                        .and_then(|v| v.as_str())
                        .map(str::trim)
                        .filter(|s| !s.is_empty());
                    let pkg_hint = json_pkg.or(toml_pkg_name.as_deref());
                    let elite_bonus = val
                        .get("elite_bonus")
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.0)
                        .clamp(0.0, 5.0);
                    let default_score = val
                        .get("ucb1_score")
                        .and_then(|v| v.as_f64())
                        .map(|s| ((s.clamp(0.1, 2.0)) * 500.0 * (1.0 + elite_bonus)).round() as u64)
                        .unwrap_or(((1000.0 * (1.0 + elite_bonus)).round()) as u64)
                        .clamp(100, 50000);
                    let mut normalized = Vec::new();
                    if let (Some(m), Some(f)) = (
                        val.get("target_module").and_then(|v| v.as_str()),
                        val.get("target_function").and_then(|v| v.as_str()),
                    ) {
                        if let Some(sel) = Self::normalize_movy_cli_privilege_selector(
                            &format!("{}::{}", m, f),
                            pkg_hint,
                            default_score,
                        ) {
                            normalized.push(sel);
                        }
                    }
                    for fn_list_key in ["privilege_functions", "priority_functions"] {
                        if let Some(arr) = val.get(fn_list_key).and_then(|v| v.as_array()) {
                            for item in arr {
                                if let Some(s) = item.as_str() {
                                    if let Some(sel) = Self::normalize_movy_cli_privilege_selector(
                                        s,
                                        pkg_hint.or(toml_pkg_name.as_deref()),
                                        default_score,
                                    ) {
                                        if !normalized.contains(&sel) {
                                            normalized.push(sel);
                                        }
                                    } else if let Some(pkg) = toml_pkg_name.as_deref() {
                                        if let Some(sel) =
                                            Self::normalize_movy_cli_privilege_selector(
                                                s,
                                                Some(pkg),
                                                default_score,
                                            )
                                        {
                                            if !normalized.contains(&sel) {
                                                normalized.push(sel);
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    return normalized;
                }
            }
        }
        Vec::new()
    }

    fn load_gate_a_validated_object_ids(target_name: &str) -> Vec<String> {
        let mut candidates = Vec::new();
        if let Ok(ipc_env) = std::env::var("SHADOW_IPC_DIR") {
            let trimmed = ipc_env.trim();
            if !trimmed.is_empty() {
                candidates.push(
                    PathBuf::from(trimmed).join(format!("movy_objects_{}.json", target_name)),
                );
            }
        }
        candidates.push(
            PathBuf::from(Self::resolve_shadow_ipc_root())
                .join(format!("movy_objects_{}.json", target_name)),
        );
        candidates.push(PathBuf::from(format!(
            "data/memory/shadow_ipc/movy_objects_{}.json",
            target_name
        )));
        for p in candidates {
            if let Ok(raw) = std::fs::read_to_string(&p) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                    if let Some(arr) = val.as_array() {
                        let ids: Vec<String> = arr
                            .iter()
                            .filter_map(|item| item.get("object_id").and_then(|v| v.as_str()))
                            .map(|s| s.trim().to_string())
                            .filter(|s| s.starts_with("0x") && s.len() >= 3)
                            .take(32)
                            .collect();
                        if !ids.is_empty() {
                            return ids;
                        }
                    }
                }
            }
        }
        Vec::new()
    }

    /// Derives the canonical `--flash-wrapper` venue string (`cetus|nemo|deepbook|scallop|suilend|navi`) for a target name.
    pub fn derive_flash_wrapper_for_target(target_name: &str) -> Option<String> {
        let lower = target_name.trim().to_ascii_lowercase();
        if lower.contains("canary") || lower.contains("mock") {
            return None;
        }
        if lower.contains("deepbook") || lower.contains("orderbook") {
            Some("deepbook".to_string())
        } else if lower.contains("suilend") {
            Some("suilend".to_string())
        } else if lower.contains("scallop") {
            Some("scallop".to_string())
        } else if lower.contains("navi") {
            Some("navi".to_string())
        } else if lower.contains("nemo") {
            Some("nemo".to_string())
        } else if lower.contains("cetus")
            || lower.contains("turbos")
            || lower.contains("bucket")
            || lower.contains("aftermath")
            || lower.contains("clmm")
        {
            Some("cetus".to_string())
        } else {
            Some("cetus".to_string())
        }
    }

    /// Derives the 4-step Pyth Hermes Pull-Oracle VAA prefix hex for oracle/cross-protocol targets.
    /// Never injects a hardcoded dummy VAA prefix (`"504e415501000000"`): returns `Some(hex)` ONLY
    /// when a real signed VAA hex is explicitly provided via `SHADOW_PYTH_VAA_HEX`.
    pub fn derive_pyth_vaa_prefix_for_target(target_name: &str) -> Option<String> {
        let lower = target_name.trim().to_ascii_lowercase();
        let is_oracle_target = lower.contains("oracle")
            || lower.contains("pyth")
            || lower.contains("supra")
            || lower.contains("switchboard");
        if !is_oracle_target {
            return None;
        }
        std::env::var("SHADOW_PYTH_VAA_HEX")
            .ok()
            .map(|s| s.trim().trim_start_matches("0x").to_string())
            .filter(|s| {
                s.len() >= 128 && s.len() % 2 == 0 && s.chars().all(|c| c.is_ascii_hexdigit())
            })
    }

    pub fn derive_epoch_for_checkpoint(checkpoint: u64) -> (u64, u64) {
        if checkpoint >= 341_900_000 {
            (1302, 1_793_884_000_000)
        } else {
            (1296, 1_730_300_000_000)
        }
    }

    /// Resolves any existing dynamic Move oracle source file (`shadow_oracle_<target>.move`) for `--extra-sources`,
    /// checking `explicit_oracle`, `SHADOW_IPC_DIR/oracles/`, canonical `prod/ipc/oracles/`, and local fallback.
    pub fn resolve_extra_oracle_sources_for_target(
        target_name: &str,
        explicit_oracle: Option<&Path>,
    ) -> Vec<PathBuf> {
        let mut sources = Vec::new();
        if let Some(p) = explicit_oracle {
            if p.is_file() {
                sources.push(p.to_path_buf());
                return sources;
            }
        }
        let cleaned_tag: String = target_name
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
                    c
                } else {
                    '_'
                }
            })
            .collect();
        let file_name = format!(
            "shadow_oracle_{}.move",
            if cleaned_tag.is_empty() {
                "seed"
            } else {
                &cleaned_tag
            }
        );
        let mut candidates = Vec::new();
        if let Ok(ipc_env) = std::env::var("SHADOW_IPC_DIR") {
            let trimmed = ipc_env.trim();
            if !trimmed.is_empty() {
                candidates.push(PathBuf::from(trimmed).join("oracles").join(&file_name));
            }
        }
        let is_isolated = std::env::var("SHADOW_ISOLATED").ok().is_some_and(|v| {
            matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes")
        });
        if !is_isolated {
            candidates.push(
                PathBuf::from(Self::resolve_shadow_ipc_root())
                    .join("oracles")
                    .join(&file_name),
            );
            candidates.push(PathBuf::from("data/memory/shadow_ipc/oracles").join(&file_name));
        }
        for cand in candidates {
            if cand.is_file() {
                sources.push(cand);
                break;
            }
        }
        sources
    }

    /// Atomically hands off `solver_witnesses.json` into `<ipc_dir>/movy_control_<target_name>.json`
    /// via temp-file + `std::fs::rename` so live Movy workers receive SMT witness feedback without partial reads.
    pub fn handoff_solver_witnesses_to_movy_control(
        ipc_dir: &Path,
        target_name: &str,
        witnesses_path: &Path,
    ) -> Result<PathBuf, String> {
        let raw = std::fs::read_to_string(witnesses_path)
            .map_err(|e| format!("failed reading {}: {}", witnesses_path.display(), e))?;
        let parsed: serde_json::Value = serde_json::from_str(&raw)
            .map_err(|e| format!("invalid JSON in {}: {}", witnesses_path.display(), e))?;

        let entries: Vec<serde_json::Value> = if let Some(arr) = parsed.as_array() {
            arr.clone()
        } else if let Some(arr) = parsed.get("witnesses").and_then(|v| v.as_array()) {
            arr.clone()
        } else {
            Vec::new()
        };

        let target_lc = target_name.trim().to_ascii_lowercase();
        let mut seed_functions: Vec<String> = Vec::new();
        let mut bcs_seeds: Vec<String> = Vec::new();
        for item in &entries {
            let matches_target = target_lc.is_empty()
                || item
                    .get("target")
                    .or_else(|| item.get("protocol"))
                    .and_then(|v| v.as_str())
                    .map(|s| s.to_ascii_lowercase().contains(&target_lc))
                    .unwrap_or(true);
            if !matches_target {
                continue;
            }
            if let Some(f) = item
                .get("function")
                .or_else(|| item.get("module_fn"))
                .and_then(|v| v.as_str())
            {
                let f = f.trim();
                if !f.is_empty() && !seed_functions.iter().any(|x| x == f) {
                    seed_functions.push(f.to_string());
                }
            }
            if let Some(hex) = item
                .get("bcs_hex")
                .or_else(|| item.get("seed_hex"))
                .and_then(|v| v.as_str())
            {
                let hex = hex.trim();
                if !hex.is_empty() && !bcs_seeds.iter().any(|x| x == hex) {
                    bcs_seeds.push(hex.to_string());
                }
            }
        }

        let _ = std::fs::create_dir_all(ipc_dir);
        let target_path = ipc_dir.join(format!("movy_control_{}.json", target_name));
        let mut control = std::fs::read_to_string(&target_path)
            .ok()
            .and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok())
            .filter(|v| v.is_object())
            .unwrap_or_else(|| serde_json::json!({}));

        if let Some(obj) = control.as_object_mut() {
            obj.insert(
                "target".to_string(),
                serde_json::Value::String(target_name.to_string()),
            );
            obj.insert(
                "solver_witness_count".to_string(),
                serde_json::json!(bcs_seeds.len().max(seed_functions.len())),
            );
            obj.insert(
                "solver_witness_functions".to_string(),
                serde_json::json!(seed_functions),
            );
            obj.insert(
                "solver_witness_bcs_seeds".to_string(),
                serde_json::json!(bcs_seeds),
            );
        }

        let tmp_path = ipc_dir.join(format!(
            "movy_control_{}.json.tmp.{}",
            target_name,
            std::process::id()
        ));
        let serialized = serde_json::to_string_pretty(&control)
            .map_err(|e| format!("failed serializing movy_control JSON: {}", e))?;
        std::fs::write(&tmp_path, serialized)
            .map_err(|e| format!("failed writing {}: {}", tmp_path.display(), e))?;
        std::fs::rename(&tmp_path, &target_path)
            .map_err(|e| format!("failed atomic rename to {}: {}", target_path.display(), e))?;
        Ok(target_path)
    }

    /// Reads optional Leontief/Atlas `--include-functions` and `--histories` hints from
    /// `<ipc_dir>/movy_control_<target_name>.json` (or `movy_control.json`).
    pub fn load_movy_ipc_leontief_scope(target_name: &str) -> (Vec<String>, Vec<String>) {
        let mut candidates = Vec::new();
        if let Ok(env_ipc) = std::env::var("SHADOW_IPC_DIR") {
            let t = env_ipc.trim();
            if !t.is_empty() {
                let dir = PathBuf::from(t);
                candidates.push(dir.join(format!("movy_control_{}.json", target_name)));
                candidates.push(dir.join("movy_control.json"));
            }
        }
        let is_isolated = std::env::var("SHADOW_ISOLATED").ok().is_some_and(|v| {
            matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes")
        });
        if candidates.is_empty() && !is_isolated {
            let default_ipc = PathBuf::from(Self::resolve_shadow_ipc_root());
            candidates.push(default_ipc.join(format!("movy_control_{}.json", target_name)));
            candidates.push(default_ipc.join("movy_control.json"));
            candidates.push(PathBuf::from(format!(
                "data/memory/shadow_ipc/movy_control_{}.json",
                target_name
            )));
            candidates.push(PathBuf::from("data/memory/shadow_ipc/movy_control.json"));
        }

        let mut include_functions = Vec::new();
        let mut history_addresses = Vec::new();
        for path in candidates {
            let Ok(raw) = std::fs::read_to_string(&path) else {
                continue;
            };
            let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
                continue;
            };
            for key in [
                "include_functions",
                "leontief_include_functions",
                "top_functions",
            ] {
                if let Some(arr) = val.get(key).and_then(|v| v.as_array()) {
                    for item in arr {
                        if let Some(s) = item.as_str() {
                            let clean = s.trim();
                            if !clean.is_empty()
                                && !clean.chars().any(|c| c.is_whitespace() || c.is_control())
                                && !include_functions.iter().any(|x| x == clean)
                            {
                                include_functions.push(clean.to_string());
                            }
                        }
                    }
                }
            }
            for key in ["history_addresses", "histories"] {
                if let Some(arr) = val.get(key).and_then(|v| v.as_array()) {
                    for item in arr {
                        if let Some(s) = item.as_str() {
                            let clean = s.trim().to_lowercase();
                            if clean.len() > 2
                                && clean.starts_with("0x")
                                && clean[2..].chars().all(|c| c.is_ascii_hexdigit())
                                && !history_addresses.iter().any(|x| x == &clean)
                            {
                                history_addresses.push(clean);
                            }
                        }
                    }
                }
            }
            if !include_functions.is_empty() || !history_addresses.is_empty() {
                break;
            }
        }
        (include_functions, history_addresses)
    }

    /// Returns `LIVE_FORK_FALLBACK_CHECKPOINT` (`341_905_794`) whenever `checkpoint == 0`.
    pub fn effective_live_checkpoint(checkpoint: u64) -> u64 {
        if checkpoint == 0 {
            LIVE_FORK_FALLBACK_CHECKPOINT
        } else {
            checkpoint
        }
    }

    /// Resolves canonical mainnet onchain package IDs for `target_name` + valid hex `history_addresses`,
    /// strictly excluding Move/Sui framework stdlib addresses (`0x1`, `0x2`, `0x3`).
    pub fn resolve_target_onchain_packages(
        target_name: &str,
        history_addresses: &[String],
    ) -> Vec<String> {
        fn is_stdlib_addr(addr: &str) -> bool {
            let trimmed = addr.trim().to_ascii_lowercase();
            let stripped = trimmed.strip_prefix("0x").unwrap_or(&trimmed);
            let compact = stripped.trim_start_matches('0');
            matches!(compact, "1" | "2" | "3")
        }

        let lower = target_name.trim().to_ascii_lowercase();
        let mut pkgs: Vec<String> = Vec::new();
        let mut push_unique = |pkg: &str| {
            let clean = pkg.trim().to_ascii_lowercase();
            if clean.starts_with("0x")
                && clean.len() > 2
                && clean[2..].chars().all(|c| c.is_ascii_hexdigit())
                && !is_stdlib_addr(&clean)
                && !pkgs.iter().any(|p| p == &clean)
            {
                pkgs.push(clean);
            }
        };

        if lower.contains("isolated_unit_test") {
            for h in history_addresses {
                push_unique(h);
            }
            return pkgs;
        }

        if lower.contains("cetus") || lower.contains("clmm") {
            push_unique("0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb");
        }
        if lower.contains("navi") {
            push_unique("0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca");
            push_unique("0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f");
        }
        if lower.contains("deepbook") || lower.contains("orderbook") {
            push_unique("0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809");
        }
        if lower.contains("scallop") {
            push_unique("0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf");
            push_unique("0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748");
        }
        if lower.contains("suilend") {
            push_unique("0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf");
        }
        if lower.contains("x_oracle") || lower.contains("oracle") || lower.contains("pyth") {
            push_unique("0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302");
            push_unique("0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e");
        }
        if lower.contains("turbos") {
            push_unique("0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1");
        }
        if lower.contains("bucket") {
            push_unique("0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2");
        }
        if lower.contains("aftermath") {
            push_unique("0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c");
        }
        if lower.contains("kriya") {
            push_unique("0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66");
        }
        if lower.contains("flowx") {
            push_unique("0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0");
        }
        if lower.contains("bluefin") {
            push_unique("0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267");
        }
        if lower.contains("haedal") {
            push_unique("0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d");
        }
        if lower.contains("volo") {
            push_unique("0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55");
        }
        if lower.contains("typus") {
            push_unique("0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a");
        }
        if lower.contains("nemo") {
            push_unique("0x45fe3ef1ed2d9b444b8041a84e426242ad129483bf56000cdd514b8065967f4d");
        }
        if lower.contains("wormhole") {
            push_unique("0x26efee2b51c911237888e5dc6702868abca3c7ac12c53f76ef8eba0697695e3d");
        }
        for addr in history_addresses {
            push_unique(addr);
        }
        pkgs
    }

    /// Filters out `PackageRef::Named` selectors (`<pkg_name>::<mod>::<fn>[/<score>]`) when running
    /// onchain-scoped targets where `local_name_map` does not contain the package name (prevents Movy exit `101`).
    pub fn filter_named_package_selectors_for_onchain(selectors: Vec<String>) -> Vec<String> {
        selectors
            .into_iter()
            .filter(|sel| {
                let head = sel.split("::").next().unwrap_or("").trim();
                head.starts_with("0x")
                    && head.len() > 2
                    && head[2..].chars().all(|c| c.is_ascii_hexdigit())
            })
            .collect()
    }

    /// Builds the `movy sui fuzz` CLI argument list for `ctx`, automatically attaching `--extra-sources <path>`,
    /// `--include-functions`, `--privilege-functions`, `--histories`, `--onchains`, and `--flash-wrapper` (`PKG-03 / F-02 / PKG-33 / PKG-78B`).
    pub fn build_movy_fuzzer_args_for_context(
        ctx: &ResolvedTargetContext,
        timeout_secs: u64,
        explicit_oracle: Option<&Path>,
    ) -> Result<Vec<String>, String> {
        static WORKER_OUT_SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
        let shm_base = Self::effective_worker_shm_base();
        let _ = std::fs::create_dir_all(&shm_base);
        Self::prune_legacy_timestamped_worker_dirs(&shm_base, &ctx.target_name);
        let run_seq = WORKER_OUT_SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let worker_out = shm_base.join(format!(
            "{}_run_{}_{}",
            ctx.target_name,
            std::process::id(),
            run_seq
        ));
        let _ = std::fs::create_dir_all(&worker_out);
        Self::ensure_zero_copy_snapshot_symlinks(&worker_out, ctx);
        let effective_pkg = Self::resolve_move_package_root_with_manifest(&ctx.package_path)
            .unwrap_or_else(|| ctx.package_path.clone());
        let raw_priv_funcs = Self::load_and_stage_movy_ipc_privilege_functions_with_hint(
            &ctx.target_name,
            &worker_out,
            Some(&effective_pkg),
        );
        let (raw_include_functions, history_addresses) =
            Self::load_movy_ipc_leontief_scope(&ctx.target_name);
        let onchain_packages =
            Self::resolve_target_onchain_packages(&ctx.target_name, &history_addresses);
        let onchain_scoped = !onchain_packages.is_empty();
        let priv_funcs = if onchain_scoped {
            Self::filter_named_package_selectors_for_onchain(raw_priv_funcs)
        } else {
            raw_priv_funcs
        };
        let include_functions = if onchain_scoped {
            Self::filter_named_package_selectors_for_onchain(raw_include_functions)
        } else {
            raw_include_functions
        };
        let effective_histories = if history_addresses.is_empty() && onchain_scoped {
            onchain_packages.clone()
        } else {
            history_addresses
        };
        let include_packages = if onchain_scoped {
            onchain_packages.clone()
        } else {
            Vec::new()
        };
        let exclude_packages = if onchain_scoped {
            vec!["0x1".to_string(), "0x2".to_string(), "0x3".to_string()]
        } else {
            Vec::new()
        };
        let exclude_modules = if onchain_scoped {
            vec!["0x2::object_bag".to_string(), "0x2::kiosk".to_string()]
        } else {
            Vec::new()
        };
        let gate_a_objects = Self::load_gate_a_validated_object_ids(&ctx.target_name);
        let extra_sources =
            Self::resolve_extra_oracle_sources_for_target(&ctx.target_name, explicit_oracle);
        let _pkg_bytecode_digest = Self::compute_package_bytecode_digest(&effective_pkg).ok();
        let install_dir = shm_base.join(format!("install_{}", ctx.target_name));
        let effective_cp = Self::effective_live_checkpoint(ctx.checkpoint);
        let (epoch, epoch_ms) = Self::derive_epoch_for_checkpoint(effective_cp);

        let opts = MovyExecutionOptions {
            rpc_endpoint: Some(ctx.parallax_rpc.clone()),
            checkpoint: Some(effective_cp),
            epoch: Some(epoch),
            epoch_ms: Some(epoch_ms),
            time_limit_secs: Some(timeout_secs),
            out_dir: Some(worker_out),
            install_dir: Some(install_dir),
            extra_sources,
            privilege_functions: priv_funcs,
            include_functions,
            onchain_packages,
            include_packages,
            exclude_packages,
            exclude_modules,
            history_addresses: effective_histories,
            object_addresses: gate_a_objects,
            typed_bug_abort: false,
            disable_dependency_checks: true,
            graphql: true,
            graphql_deployment: true,
            flash_wrapper: Self::derive_flash_wrapper_for_target(&ctx.target_name),
            pyth_vaa_prefix: Self::derive_pyth_vaa_prefix_for_target(&ctx.target_name),
            ..Default::default()
        };
        Self::build_movy_cmd_args(MovySubcommand::SuiFuzz, &effective_pkg, &opts)
    }

    /// Executes `movy sui fuzz` using resolved PARALLAX checkpoint/RPC and a stable per-target worker out_dir (NEVER `-f`).
    pub async fn run_movy_fuzzer_with_context(
        ctx: &ResolvedTargetContext,
        timeout_secs: u64,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let ctx_owned = ctx.clone();
        let args = tokio::task::spawn_blocking(move || {
            Self::build_movy_fuzzer_args_for_context(&ctx_owned, timeout_secs, None)
        })
        .await
        .map_err(|e| std::io::Error::other(e.to_string()))?
        .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;

        Self::exec_movy_cmd(
            MovySubcommand::SuiFuzz,
            &args,
            timeout_secs.saturating_add(15),
            "movy sui fuzz",
        )
        .await
    }

    /// Executes `movy sui fuzz-one --trace` with resolved PARALLAX checkpoint/RPC and zero-leak install dir.
    pub async fn run_movy_fuzz_one_trace(
        ctx: &ResolvedTargetContext,
        timeout_secs: u64,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let target_name = ctx.target_name.clone();
        let pkg_raw = ctx.package_path.clone();
        let (shm_base, extra_sources, effective_pkg) = tokio::task::spawn_blocking(move || {
            let base = Self::effective_worker_shm_base();
            let extra = Self::resolve_extra_oracle_sources_for_target(&target_name, None);
            let pkg = Self::resolve_move_package_root_with_manifest(&pkg_raw).unwrap_or(pkg_raw);
            (base, extra, pkg)
        })
        .await
        .map_err(|e| std::io::Error::other(e.to_string()))?;
        let _ = tokio::fs::create_dir_all(&shm_base).await;
        let (epoch, epoch_ms) = Self::derive_epoch_for_checkpoint(ctx.checkpoint);
        let opts = MovyExecutionOptions {
            rpc_endpoint: Some(ctx.parallax_rpc.clone()),
            checkpoint: Some(ctx.checkpoint),
            epoch: Some(epoch),
            epoch_ms: Some(epoch_ms),
            install_dir: Some(shm_base.join(format!("install_{}", ctx.target_name))),
            extra_sources,
            disable_dependency_checks: true,
            ..Default::default()
        };
        let args =
            Self::build_movy_cmd_args(MovySubcommand::SuiFuzzOneTrace, &effective_pkg, &opts)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;
        Self::exec_movy_cmd(
            MovySubcommand::SuiFuzzOneTrace,
            &args,
            timeout_secs,
            "movy sui fuzz-one --trace",
        )
        .await
    }

    /// Executes `movy sui test --trace --disable-dependency-checks` on a Move package.
    pub async fn run_movy_sui_test(
        package_path: &Path,
        timeout_secs: u64,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let shm_base = tokio::task::spawn_blocking(Self::effective_worker_shm_base)
            .await
            .map_err(|e| std::io::Error::other(e.to_string()))?;
        let install_dir = Some(shm_base.join("movy_test_install"));
        let opts = MovyExecutionOptions {
            install_dir,
            disable_dependency_checks: true,
            ..Default::default()
        };
        let args = Self::build_movy_cmd_args(MovySubcommand::SuiTest, package_path, &opts)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;
        Self::exec_movy_cmd(
            MovySubcommand::SuiTest,
            &args,
            timeout_secs,
            "movy sui test",
        )
        .await
    }

    /// Executes `movy analysis export-repo-info --package <PKG> --database-url <URL>`.
    /// Resolves nested `Move.toml` package roots before spawning `movy` so manifest-less monorepo
    /// directories never trigger a `movy` Rust panic (`exit=101`).
    pub async fn run_movy_analysis_export_repo_info(
        package_path: &Path,
        db_url: &str,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let Some(manifest_root) = Self::resolve_move_package_root_with_manifest(package_path)
        else {
            return Ok(ProcessRunResult {
                exit_code: 2,
                stdout: String::new(),
                stderr: format!(
                    "NoMoveManifestFound: no Move.toml found under {}",
                    package_path.display()
                ),
                duration_ms: 0,
            });
        };
        let args = Self::build_movy_analysis_export_repo_info_args(&manifest_root, db_url);
        Self::exec_movy_cmd(
            MovySubcommand::AnalysisExportRepoInfo,
            &args,
            90,
            "movy analysis export-repo-info",
        )
        .await
    }

    /// Runs Parallel Slice D (`movy analysis export-repo-info` on `iter_count % 5 == 0`, with
    /// Revela `.mv` decompiler fallback) while guaranteeing structured skips instead of raw
    /// Rust panics (`exit=101`).
    pub async fn run_parallel_slice_d_repo_export_or_revela(
        pkg_path: &Path,
        db_path: &Path,
        iter_count: u64,
    ) -> ParallelSliceDOutcome {
        let start = std::time::Instant::now();
        let has_mv = !Self::discover_move_bytecode_files(pkg_path).is_empty();
        let manifest_root = Self::resolve_move_package_root_with_manifest(pkg_path);

        let run_revela = |mode_ok: &'static str, fallback_reason: Option<String>| async move {
            match Self::decompile_bytecode_revela(pkg_path).await {
                Ok(res) if res.exit_code == 0 => ParallelSliceDOutcome {
                    mode: mode_ok,
                    exit_code: 0,
                    duration_ms: res.duration_ms,
                    skipped: false,
                    skip_reason: None,
                    stdout: res.stdout,
                    stderr: res.stderr,
                },
                Ok(res) => {
                    let detail = if res.stderr.trim().is_empty() {
                        format!("revela_exit_{}", res.exit_code)
                    } else {
                        res.stderr
                            .trim()
                            .lines()
                            .next()
                            .unwrap_or("revela_unavailable")
                            .to_string()
                    };
                    let reason = match fallback_reason {
                        Some(prev) => format!("{prev}; {detail}"),
                        None => detail,
                    };
                    ParallelSliceDOutcome {
                        mode: "skipped_revela_unavailable",
                        exit_code: 0,
                        duration_ms: res.duration_ms,
                        skipped: true,
                        skip_reason: Some(reason),
                        stdout: res.stdout,
                        stderr: res.stderr,
                    }
                }
                Err(e) => ParallelSliceDOutcome {
                    mode: "skipped_revela_io_error",
                    exit_code: 0,
                    duration_ms: start.elapsed().as_millis() as u64,
                    skipped: true,
                    skip_reason: Some(e.to_string()),
                    stdout: String::new(),
                    stderr: e.to_string(),
                },
            }
        };

        if iter_count % 5 == 0 {
            if let Some(root) = manifest_root {
                if let Some(parent) = db_path.parent() {
                    let _ = tokio::fs::create_dir_all(parent).await;
                }
                let db_url = Self::format_sqlite_rwc_url(db_path);
                match Self::run_movy_analysis_export_repo_info(&root, &db_url).await {
                    Ok(res) if res.exit_code == 0 => {
                        return ParallelSliceDOutcome {
                            mode: "movy_export_repo_info",
                            exit_code: 0,
                            duration_ms: res.duration_ms,
                            skipped: false,
                            skip_reason: None,
                            stdout: res.stdout,
                            stderr: res.stderr,
                        };
                    }
                    Ok(res) => {
                        let reason = format!(
                            "export_repo_info_exit_{}: {}",
                            res.exit_code,
                            res.stderr
                                .trim()
                                .lines()
                                .next()
                                .unwrap_or("export_repo_info_failed")
                        );
                        if has_mv {
                            return run_revela("revela_fallback", Some(reason)).await;
                        }
                        return ParallelSliceDOutcome {
                            mode: "skipped_export_failed_no_mv",
                            exit_code: 0,
                            duration_ms: res.duration_ms,
                            skipped: true,
                            skip_reason: Some(reason),
                            stdout: res.stdout,
                            stderr: res.stderr,
                        };
                    }
                    Err(e) => {
                        let reason = format!("export_repo_info_io_err: {}", e);
                        if has_mv {
                            return run_revela("revela_fallback", Some(reason)).await;
                        }
                        return ParallelSliceDOutcome {
                            mode: "skipped_export_io_error",
                            exit_code: 0,
                            duration_ms: start.elapsed().as_millis() as u64,
                            skipped: true,
                            skip_reason: Some(reason),
                            stdout: String::new(),
                            stderr: e.to_string(),
                        };
                    }
                }
            } else if has_mv {
                return run_revela("revela_bytecode", Some("no_move_toml_manifest".to_string()))
                    .await;
            } else {
                return ParallelSliceDOutcome {
                    mode: "skipped_no_manifest_or_mv",
                    exit_code: 0,
                    duration_ms: start.elapsed().as_millis() as u64,
                    skipped: true,
                    skip_reason: Some(format!(
                        "No Move.toml manifest and no valid 0xa11ceb0b .mv bytecode under {}",
                        pkg_path.display()
                    )),
                    stdout: String::new(),
                    stderr: String::new(),
                };
            }
        } else if has_mv {
            run_revela("revela_bytecode", None).await
        } else {
            ParallelSliceDOutcome {
                mode: "skipped_no_mv",
                exit_code: 0,
                duration_ms: start.elapsed().as_millis() as u64,
                skipped: true,
                skip_reason: Some(format!(
                    "No valid 0xa11ceb0b .mv bytecode under {}",
                    pkg_path.display()
                )),
                stdout: String::new(),
                stderr: String::new(),
            }
        }
    }

    /// Executes `movy analysis call-graph --modules <MODULES> --output <OUTPUT>`.
    pub async fn run_movy_analysis_call_graph(
        modules: &str,
        output: &Path,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let args = Self::build_movy_analysis_call_graph_args(modules, output);
        Self::exec_movy_cmd(
            MovySubcommand::AnalysisCallGraph,
            &args,
            60,
            "movy analysis call-graph",
        )
        .await
    }

    /// Executes `movy analysis type-graph --modules <MODULES> --output <OUTPUT>`.
    pub async fn run_movy_analysis_type_graph(
        modules: &str,
        output: &Path,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let args = Self::build_movy_analysis_type_graph_args(modules, output);
        Self::exec_movy_cmd(
            MovySubcommand::AnalysisTypeGraph,
            &args,
            60,
            "movy analysis type-graph",
        )
        .await
    }

    /// Executes either `movy analysis call-graph` or `movy analysis type-graph` via `build_movy_graph_analysis_args`.
    pub async fn run_movy_graph_analysis(
        subcommand: MovySubcommand,
        modules: &str,
        output: &Path,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let args = Self::build_movy_graph_analysis_args(subcommand, modules, output)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;
        let label = match subcommand {
            MovySubcommand::AnalysisCallGraph => "movy analysis call-graph",
            MovySubcommand::AnalysisTypeGraph => "movy analysis type-graph",
            _ => "movy analysis",
        };
        Self::exec_movy_cmd(subcommand, &args, 60, label).await
    }

    /// Executes `movy sui trace-tx --tx <DIGEST> [--sequence] --trace`.
    pub async fn run_movy_trace_tx(
        tx_digest: &str,
        trace_sequence: bool,
        timeout_secs: u64,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let args = Self::build_movy_trace_tx_args(tx_digest, trace_sequence)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;
        Self::exec_movy_cmd(
            MovySubcommand::SuiTraceTx,
            &args,
            timeout_secs.max(1),
            "movy sui trace-tx",
        )
        .await
    }

    /// Executes offline/local `movy sui build-deploy` (`EmptyStore`, `--graphql` disabled).
    pub async fn run_movy_build_deploy(
        local_package: &Path,
        options: &MovyExecutionOptions,
        timeout_secs: u64,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let args = Self::build_movy_build_deploy_args(local_package, options)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;
        Self::exec_movy_cmd(
            MovySubcommand::SuiBuildDeploy,
            &args,
            timeout_secs.max(1),
            "movy sui build-deploy",
        )
        .await
    }

    /// Builds CLI arguments for `movy sui replay-seed` matching live `shadow-control` binary signature:
    /// `movy sui replay-seed -s <SEED_PATH> -e <ENV_PATH> -m <META_PATH> --trace` (optional `-l <LOCALS_DIR>`).
    pub fn build_movy_replay_seed_args(
        seed_path: &Path,
        env_path: Option<&Path>,
        meta_path: Option<&Path>,
        package_dir: Option<&Path>,
    ) -> Vec<String> {
        let mut args = vec![
            "sui".to_string(),
            "replay-seed".to_string(),
            "-s".to_string(),
            seed_path.display().to_string(),
        ];

        // Movy writes `env.bin` + `fuzz_meta.json` (sui/fuzz.rs); legacy names are last resort.
        let find_in_pkg = |names: &[&str]| -> Option<PathBuf> {
            let pkg = package_dir?;
            names
                .iter()
                .flat_map(|n| [pkg.join(n), pkg.join("output_latest").join(n)])
                .find(|p| p.is_file())
        };
        let resolved_env = env_path
            .map(|p| p.to_path_buf())
            .or_else(|| find_in_pkg(&["env.bin", "env.json"]));
        if let Some(env) = resolved_env {
            args.push("-e".to_string());
            args.push(env.display().to_string());
        }

        let resolved_meta = meta_path
            .map(|p| p.to_path_buf())
            .or_else(|| find_in_pkg(&["fuzz_meta.json", "meta.json"]));
        if let Some(meta) = resolved_meta {
            args.push("-m".to_string());
            args.push(meta.display().to_string());
        }

        if let Some(pkg) = package_dir {
            args.push("-l".to_string());
            args.push(pkg.display().to_string());
        }

        args.push("--trace".to_string());
        args
    }

    /// Validates or constructs a concrete `MoveFuzzInput` JSON seed for `movy sui replay-seed -s`.
    ///
    /// - If `bcs_seed_path` is already a JSON `MoveFuzzInput` with non-empty `sequence.commands`,
    ///   returns `Ok(bcs_seed_path.to_path_buf())`.
    /// - If `target_pkg`, `target_module`, and `target_function` are all provided, emits a concrete
    ///   `MoveCall` command seed companion (`<bcs_seed_path>.movy_input.json`) populated with pure
    ///   argument bytes from `bcs_seed_path`.
    /// - Otherwise returns `Err("no_concrete_ptb_commands: ...")` — NEVER synthesizes an empty
    ///   `"sequence": {"inputs": [], "commands": []}` seed as an executable replay input!
    pub fn try_build_movy_fuzz_input_json_seed(
        bcs_seed_path: &Path,
        target_pkg: Option<&str>,
        target_module: Option<&str>,
        target_function: Option<&str>,
    ) -> Result<PathBuf, String> {
        let is_bcs_ext = bcs_seed_path
            .extension()
            .and_then(|e| e.to_str())
            .is_some_and(|e| e.eq_ignore_ascii_case("bcs"));

        if !is_bcs_ext && bcs_seed_path.is_file() {
            if let Ok(raw) = std::fs::read_to_string(bcs_seed_path) {
                if let Ok(mut val) = serde_json::from_str::<serde_json::Value>(&raw) {
                    let mut modified = false;
                    if let Some(cmds) = val
                        .pointer_mut("/sequence/commands")
                        .and_then(|v| v.as_array_mut())
                    {
                        if !cmds.is_empty() {
                            for cmd in cmds.iter_mut() {
                                if let Some(cmd_obj) = cmd.as_object_mut() {
                                    if let Some(mc) = cmd_obj.remove("MoveCall") {
                                        cmd_obj.insert("Call".to_string(), mc);
                                        modified = true;
                                    }
                                }
                            }
                            if modified {
                                if let Ok(serialized) = serde_json::to_string_pretty(&val) {
                                    let _ = std::fs::write(bcs_seed_path, serialized);
                                }
                            }
                            return Ok(bcs_seed_path.to_path_buf());
                        }
                    }
                }
            }
        }

        let (Some(pkg), Some(module), Some(func)) = (
            target_pkg.map(str::trim).filter(|s| !s.is_empty()),
            target_module.map(str::trim).filter(|s| !s.is_empty()),
            target_function.map(str::trim).filter(|s| !s.is_empty()),
        ) else {
            return Err(format!(
                "no_concrete_ptb_commands: seed '{}' lacks executable sequence.commands and no concrete target (pkg::mod::fn) was supplied",
                bcs_seed_path.display()
            ));
        };

        let raw_bytes = std::fs::read(bcs_seed_path).unwrap_or_default();
        let mut magic_entries: Vec<Vec<u8>> = Vec::new();
        let mut pure_inputs: Vec<serde_json::Value> = Vec::new();
        let mut cmd_args: Vec<serde_json::Value> = Vec::new();
        if !raw_bytes.is_empty() {
            for (idx, chunk) in raw_bytes.chunks(8).take(4).enumerate() {
                magic_entries.push(chunk.to_vec());
                pure_inputs.push(serde_json::json!({ "Pure": chunk }));
                cmd_args.push(serde_json::json!({ "Input": idx }));
            }
            if raw_bytes.len() >= 32 {
                magic_entries.push(raw_bytes[..32].to_vec());
            }
        }

        let wrapper_json = serde_json::json!({
            "sequence": {
                "inputs": pure_inputs,
                "commands": [
                    {
                        "Call": {
                            "package": pkg,
                            "module": module,
                            "function": func,
                            "type_arguments": [],
                            "arguments": cmd_args
                        }
                    }
                ]
            },
            "outcome": serde_json::Value::Null,
            "magic_number_pool": {
                pkg: {
                    module: {
                        func: magic_entries
                    }
                }
            },
            "flash": serde_json::Value::Null,
            "display": format!("smt_targeted_movecall_seed:{pkg}::{module}::{func}")
        });

        let companion_path = PathBuf::from(format!("{}.movy_input.json", bcs_seed_path.display()));
        if let Some(parent) = companion_path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        let serialized = serde_json::to_string_pretty(&wrapper_json)
            .map_err(|e| format!("failed to serialize Movy seed JSON: {e}"))?;
        std::fs::write(&companion_path, serialized).map_err(|e| {
            format!(
                "failed to write Movy seed JSON '{}': {e}",
                companion_path.display()
            )
        })?;
        Ok(companion_path)
    }

    /// Returns `bcs_seed_path` when it already holds a non-empty `MoveFuzzInput` JSON seed;
    /// NEVER fabricates an empty `"sequence": {"inputs": [], "commands": []}` companion file.
    pub fn ensure_movy_fuzz_input_json_seed(bcs_seed_path: &Path) -> PathBuf {
        Self::try_build_movy_fuzz_input_json_seed(bcs_seed_path, None, None, None)
            .unwrap_or_else(|_| bcs_seed_path.to_path_buf())
    }

    /// Reads the explicitly volatile `/dev/shm/shadow_ipc/tree_traces/<target>_*.tree.json` ring
    /// (`TreeTraceSnapshot` ring written by `sui_fuzz.rs`; never a durable IPC/DB root)
    /// and archives any crash/error trace snapshots to persistent disk (`/srv/shadow/prod/movy_runs/archived_tree_traces/`
    /// when present) before the 12-snapshot SHM ring rotates them out (`G05`, `F13`).
    pub fn harvest_and_archive_movy_tree_traces(target: &str) -> Vec<serde_json::Value> {
        let shm_trace_dir = std::env::var("SHADOW_TREE_TRACE_DIR")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .map(PathBuf::from)
            .or_else(|| {
                std::env::var("SHADOW_IPC_DIR")
                    .ok()
                    .map(|s| s.trim().to_string())
                    .filter(|s| !s.is_empty())
                    .map(|s| PathBuf::from(s).join("tree_traces"))
            })
            .unwrap_or_else(|| PathBuf::from("/dev/shm/shadow_ipc/tree_traces"));

        let archive_dir = std::env::var("SHADOW_TREE_TRACE_ARCHIVE_DIR")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                let movy_runs = crate::storage_router::resolve_movy_runs_dir();
                if movy_runs.is_dir() {
                    movy_runs.join("archived_tree_traces")
                } else if let Ok(ipc) = std::env::var("SHADOW_IPC_DIR") {
                    let t = ipc.trim();
                    if !t.is_empty() {
                        return PathBuf::from(t).join("archived_tree_traces");
                    }
                    std::env::temp_dir().join("shadow_archived_tree_traces")
                } else {
                    std::env::temp_dir().join("shadow_archived_tree_traces")
                }
            });

        Self::harvest_and_archive_movy_tree_traces_in_dirs(target, &shm_trace_dir, &archive_dir)
    }

    pub fn harvest_and_archive_movy_tree_traces_in_dirs(
        target: &str,
        shm_trace_dir: &Path,
        archive_dir: &Path,
    ) -> Vec<serde_json::Value> {
        static ARCHIVE_TMP_SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        static ARCHIVE_PUBLISH_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

        let Ok(entries) = std::fs::read_dir(shm_trace_dir) else {
            return Vec::new();
        };
        let clean_target = target.trim();
        let prefix = format!("{}_", clean_target);
        let mut traces: Vec<(u64, serde_json::Value)> = Vec::new();

        for entry in entries.flatten() {
            let path = entry.path();
            let Some(fname) = path.file_name().and_then(|s| s.to_str()) else {
                continue;
            };
            if fname.starts_with('.') || !fname.ends_with(".tree.json") {
                continue;
            }
            if !clean_target.is_empty() && !fname.starts_with(&prefix) {
                continue;
            }
            let Ok(raw) = std::fs::read_to_string(&path) else {
                continue;
            };
            let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
                continue;
            };
            let cycle = val.get("cycle").and_then(|v| v.as_u64()).unwrap_or(0);
            let trigger = val.get("trigger").and_then(|v| v.as_str()).unwrap_or("");
            let status = val.get("status").and_then(|v| v.as_str()).unwrap_or("");
            let has_error_trace = val
                .get("error_trace")
                .and_then(|v| v.as_str())
                .is_some_and(|s| !s.trim().is_empty());
            let has_failure_views = val
                .get("failure_views_compact")
                .and_then(|v| v.as_str())
                .is_some_and(|s| !s.trim().is_empty());

            let should_archive = trigger == "new_crash"
                || status.contains("Failure")
                || status.contains("MoveAbort")
                || has_error_trace
                || has_failure_views;

            if should_archive && std::fs::create_dir_all(archive_dir).is_ok() {
                let dst = archive_dir.join(fname);
                // Parallax and the primary Movy arm harvest concurrently. Publish only a
                // fully written snapshot; unique temp names avoid cross-thread/process
                // collisions and rename keeps concurrent readers from seeing truncation.
                // Do not replace an unchanged archive: repeated replacement is redundant
                // and can transiently deny concurrent readers access on Windows.
                let already_archived = std::fs::read(&dst)
                    .map(|existing| existing == raw.as_bytes())
                    .unwrap_or(false);
                if !already_archived {
                    let tmp = archive_dir.join(format!(
                        ".{fname}.tmp.{}.{}",
                        std::process::id(),
                        ARCHIVE_TMP_SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed)
                    ));
                    if std::fs::write(&tmp, &raw).is_ok() {
                        // Another in-process collector may have published the same snapshot
                        // while this unique temp file was being written. Serialize the final
                        // comparison + rename so that only the first publication replaces the
                        // destination; later collectors remove only their own temp files.
                        let _publish_guard = ARCHIVE_PUBLISH_LOCK
                            .lock()
                            .unwrap_or_else(|poisoned| poisoned.into_inner());
                        let concurrently_archived = std::fs::read(&dst)
                            .map(|existing| existing == raw.as_bytes())
                            .unwrap_or(false);
                        if !concurrently_archived {
                            let _ = std::fs::rename(&tmp, &dst);
                        }
                    }
                    let _ = std::fs::remove_file(&tmp);
                }
            }
            traces.push((cycle, val));
        }

        traces.sort_by_key(|(c, _)| *c);
        traces.into_iter().map(|(_, v)| v).collect()
    }

    /// Builds bounded `movy sui replay-seed` arguments:
    /// - Ensures `seed_path` is a valid JSON `MoveFuzzInput` (creating `<seed_path>.movy_input.json` for `.bcs` seeds).
    /// - When `fuzz_meta.json <= 50 MB` and `env.bin < 500 MB` exist, passes both `-e` and `-m`.
    /// - When `fuzz_meta.json > 50 MB` (or absent) and `< 500 MB` `env.bin` exists, keeps `-e <env.bin>`
    ///   without passing the oversized metadata file.
    /// - When no usable `< 500 MB` `env.bin` snapshot exists either, falls back to `sui fuzz-one` with
    ///   `--checkpoint` / `--epoch` / `--epoch-ms`.
    pub fn build_bounded_movy_replay_seed_args(
        package_path: &Path,
        seed_path: &Path,
        env_path: Option<&Path>,
        meta_path: Option<&Path>,
    ) -> Vec<String> {
        const MAX_COMPACT_META_BYTES: u64 = 50 * 1024 * 1024;
        const MAX_SNAPSHOT_ENV_BYTES: u64 = 500 * 1024 * 1024;

        let effective_seed = Self::ensure_movy_fuzz_input_json_seed(seed_path);

        let find_in_pkg = |names: &[&str]| -> Option<PathBuf> {
            names
                .iter()
                .flat_map(|n| {
                    [
                        package_path.join(n),
                        package_path.join("output_latest").join(n),
                    ]
                })
                .find(|p| p.is_file())
        };

        let resolved_env = env_path
            .map(|p| p.to_path_buf())
            .or_else(|| find_in_pkg(&["env.bin", "env.json"]))
            .filter(|p| {
                p.is_file()
                    && std::fs::metadata(p)
                        .map(|m| m.len() < MAX_SNAPSHOT_ENV_BYTES)
                        .unwrap_or(false)
            });

        let resolved_meta = meta_path
            .map(|p| p.to_path_buf())
            .or_else(|| find_in_pkg(&["fuzz_meta.json", "meta.json"]))
            .filter(|p| p.is_file());

        let meta_compact = resolved_meta
            .as_deref()
            .and_then(|p| {
                std::fs::metadata(p)
                    .ok()
                    .map(|m| m.len() <= MAX_COMPACT_META_BYTES)
            })
            .unwrap_or(false);

        if meta_compact {
            return Self::build_movy_replay_seed_args(
                &effective_seed,
                resolved_env.as_deref(),
                resolved_meta.as_deref(),
                Some(package_path),
            );
        }

        let ctx = Self::resolve_target_package_and_snapshot(
            &package_path.to_string_lossy(),
            package_path,
        );
        let (epoch, epoch_ms) = Self::derive_epoch_for_checkpoint(ctx.checkpoint);

        if let Some(env) = resolved_env {
            return vec![
                "sui".to_string(),
                "replay-seed".to_string(),
                "-s".to_string(),
                effective_seed.display().to_string(),
                "-e".to_string(),
                env.display().to_string(),
                "--checkpoint".to_string(),
                ctx.checkpoint.to_string(),
                "--epoch".to_string(),
                epoch.to_string(),
                "--epoch-ms".to_string(),
                epoch_ms.to_string(),
                "-l".to_string(),
                package_path.display().to_string(),
                "--trace".to_string(),
            ];
        }

        let mut fallback_args = vec![
            "sui".to_string(),
            "fuzz-one".to_string(),
            "-r".to_string(),
            ctx.parallax_rpc,
            "--checkpoint".to_string(),
            ctx.checkpoint.to_string(),
            "--epoch".to_string(),
            epoch.to_string(),
            "--epoch-ms".to_string(),
            epoch_ms.to_string(),
            "-l".to_string(),
            package_path.display().to_string(),
            "--trace".to_string(),
            "--disable-dependency-checks".to_string(),
        ];
        for src in Self::resolve_extra_oracle_sources_for_target(&ctx.target_name, None) {
            fallback_args.push("--extra-sources".to_string());
            fallback_args.push(src.display().to_string());
        }
        fallback_args
    }

    /// Replays an SMT-generated Move BCS seed using stock Movy v0.0.4 with compact metadata & timeout bounds.
    /// Automatically wraps raw `.bcs` seeds into a companion `<bcs_seed_path>.movy_input.json` (`MoveFuzzInput`)
    /// so `movy sui replay-seed -s` never fails with a JSON deserialization error on raw `.bcs` bytes (`G06`).
    pub async fn replay_smt_seed_with_movy_full(
        &self,
        package_path: &Path,
        seed_path: &Path,
        env_path: Option<&Path>,
        meta_path: Option<&Path>,
    ) -> Result<ProcessRunResult, String> {
        // PKG-162 R4: direct `movy sui replay-seed` spawn - central role chokepoint.
        if let Some(blocked) = Self::movy_role_spawn_block_receipt(MovySubcommand::SuiReplaySeed) {
            return Ok(blocked);
        }
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/movy")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/movy"
        } else {
            "movy"
        };

        let pkg_owned = package_path.to_path_buf();
        let seed_owned = seed_path.to_path_buf();
        let env_owned = env_path.map(|p| p.to_path_buf());
        let meta_owned = meta_path.map(|p| p.to_path_buf());
        let prep_res = tokio::task::spawn_blocking(move || {
            let json_seed_path =
                Self::try_build_movy_fuzz_input_json_seed(&seed_owned, None, None, None)?;
            Ok::<Vec<String>, String>(Self::build_bounded_movy_replay_seed_args(
                &pkg_owned,
                &json_seed_path,
                env_owned.as_deref(),
                meta_owned.as_deref(),
            ))
        })
        .await
        .map_err(|e| format!("replay-seed preparation join error: {e}"))?;

        let args = match prep_res {
            Ok(args) => args,
            Err(reason) => {
                return Ok(ProcessRunResult {
                    exit_code: 2,
                    stdout: String::new(),
                    stderr: format!("NotApplicable: {reason}"),
                    duration_ms: start.elapsed().as_millis() as u64,
                });
            }
        };

        let mut cmd = tokio::process::Command::new(bin);
        for &(k, v) in &Self::movy_force_removal_env_pairs() {
            cmd.env(k, v);
        }
        cmd.args(&args).kill_on_drop(true);
        let output = tokio::time::timeout(std::time::Duration::from_secs(90), cmd.output()).await;

        let duration_ms = start.elapsed().as_millis() as u64;
        match output {
            Ok(Ok(out)) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms,
            }),
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: movy binary could not execute: {e}"),
                duration_ms,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: "Timeout: movy replay-seed exceeded 90s".to_string(),
                duration_ms,
            }),
        }
    }

    /// Replays an SMT-generated Move BCS seed using stock Movy v0.0.4 (`movy sui replay-seed --trace`).
    pub async fn replay_smt_seed_with_movy(
        &self,
        package_path: &Path,
        seed_path: &Path,
    ) -> Result<ProcessRunResult, String> {
        self.replay_smt_seed_with_movy_full(package_path, seed_path, None, None)
            .await
    }

    /// Builds CLI arguments for `movy analysis export-repo-info --package <PKG> --database-url sqlite:///<ABS_PATH>?mode=rwc`.
    pub fn build_movy_analysis_export_repo_info_args(
        package_path: &Path,
        database_url: &str,
    ) -> Vec<String> {
        let normalized_db =
            if database_url.starts_with("sqlite://") && !database_url.contains("?mode=") {
                let sep = if database_url.contains('?') { '&' } else { '?' };
                format!("{database_url}{sep}mode=rwc")
            } else {
                database_url.to_string()
            };
        vec![
            "analysis".to_string(),
            "export-repo-info".to_string(),
            "--package".to_string(),
            package_path.display().to_string(),
            "--database-url".to_string(),
            normalized_db,
        ]
    }

    /// Builds CLI arguments for `movy analysis call-graph --modules <MODULES> --output <OUTPUT>`.
    pub fn build_movy_analysis_call_graph_args(modules: &str, output: &Path) -> Vec<String> {
        vec![
            "analysis".to_string(),
            "call-graph".to_string(),
            "--modules".to_string(),
            modules.to_string(),
            "--output".to_string(),
            output.display().to_string(),
        ]
    }

    /// Builds CLI arguments for `movy analysis type-graph --modules <MODULES> --output <OUTPUT>`.
    pub fn build_movy_analysis_type_graph_args(modules: &str, output: &Path) -> Vec<String> {
        vec![
            "analysis".to_string(),
            "type-graph".to_string(),
            "--modules".to_string(),
            modules.to_string(),
            "--output".to_string(),
            output.display().to_string(),
        ]
    }

    /// Unified validated builder for `movy analysis call-graph` and `movy analysis type-graph`.
    pub fn build_movy_graph_analysis_args(
        subcommand: MovySubcommand,
        modules: &str,
        output: &Path,
    ) -> Result<Vec<String>, String> {
        if !matches!(
            subcommand,
            MovySubcommand::AnalysisCallGraph | MovySubcommand::AnalysisTypeGraph
        ) {
            return Err(format!(
                "build_movy_graph_analysis_args requires AnalysisCallGraph or AnalysisTypeGraph, got {:?}",
                subcommand
            ));
        }
        let mods = modules.trim();
        if mods.is_empty() || mods.chars().any(char::is_control) {
            return Err("modules glob/target must be non-empty for movy analysis".to_string());
        }
        if output.as_os_str().is_empty() {
            return Err("output path must be non-empty for movy analysis".to_string());
        }
        let opts = MovyExecutionOptions {
            out_dir: Some(output.to_path_buf()),
            ..Default::default()
        };
        Self::build_movy_cmd_args(subcommand, Path::new(mods), &opts)
    }

    /// Builds validated CLI arguments for `movy sui trace-tx --tx <DIGEST> [--sequence] --trace`.
    pub fn build_movy_trace_tx_args(
        tx_digest: &str,
        trace_sequence: bool,
    ) -> Result<Vec<String>, String> {
        let digest = tx_digest.trim();
        if digest.is_empty() || digest.chars().any(|c| c.is_whitespace() || c.is_control()) {
            return Err(
                "tx_digest must be a non-empty Sui transaction digest without whitespace"
                    .to_string(),
            );
        }
        let opts = MovyExecutionOptions {
            tx_digest: Some(digest.to_string()),
            trace_sequence,
            ..Default::default()
        };
        Self::build_movy_cmd_args(MovySubcommand::SuiTraceTx, Path::new(digest), &opts)
    }

    /// Builds validated CLI arguments for local/offline `movy sui build-deploy` (refuses `--graphql` and non-local RPCs).
    pub fn build_movy_build_deploy_args(
        local_package: &Path,
        options: &MovyExecutionOptions,
    ) -> Result<Vec<String>, String> {
        if local_package.as_os_str().is_empty() {
            return Err("local_package must be non-empty for movy sui build-deploy".to_string());
        }
        Self::build_movy_cmd_args(MovySubcommand::SuiBuildDeploy, local_package, options)
    }

    /// Builds CLI arguments for PARALLAX / `sui-fork-real` (`sui-fork 1.82.3-bf4073918ed3`):
    /// `sui-fork-real start --network mainnet --checkpoint <CP> --data-dir <DIR> --rpc-addr <ADDR>`
    pub fn build_sui_fork_real_start_args(
        checkpoint: u64,
        data_dir: &Path,
        rpc_addr: &str,
    ) -> Vec<String> {
        vec![
            "start".to_string(),
            "--network".to_string(),
            "mainnet".to_string(),
            "--checkpoint".to_string(),
            checkpoint.to_string(),
            "--data-dir".to_string(),
            data_dir.display().to_string(),
            "--rpc-addr".to_string(),
            rpc_addr.to_string(),
        ]
    }

    /// Runs PARALLAX `sui-fork-real` process with canonical checkpoints.
    pub async fn run_sui_fork_real(
        checkpoint: u64,
        data_dir: &Path,
        rpc_addr: &str,
    ) -> Result<ProcessRunResult, String> {
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/sui-fork-real")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/sui-fork-real"
        } else {
            "sui-fork-real"
        };

        let args = Self::build_sui_fork_real_start_args(checkpoint, data_dir, rpc_addr);
        let output = tokio::process::Command::new(bin).args(&args).output().await;

        let duration_ms = start.elapsed().as_millis() as u64;
        match output {
            Ok(out) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms,
            }),
            Err(e) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: sui-fork-real binary not found: {e}"),
                duration_ms,
            }),
        }
    }

    /// Executes Certora CVLM `cvl-move-proto` rule verification against a Move 2024 package.
    pub async fn run_cvl_move_proto(
        package_path: &Path,
        rule_name: &str,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/cvl-move-proto")
            .await
            .unwrap_or(false)
        {
            Some("/usr/local/bin/cvl-move-proto")
        } else if tokio::process::Command::new("cvl-move-proto")
            .arg("--help")
            .kill_on_drop(true)
            .output()
            .await
            .is_ok()
        {
            Some("cvl-move-proto")
        } else {
            None
        };

        let duration_ms = start.elapsed().as_millis() as u64;
        let bin_name = match bin {
            Some(b) => b,
            None => {
                return Ok(ProcessRunResult {
                    exit_code: 127,
                    stdout: String::new(),
                    stderr: "ToolUnavailable: cvl-move-proto runner not found in PATH".to_string(),
                    duration_ms,
                });
            }
        };

        let output = tokio::process::Command::new(bin_name)
            .args([
                "prove",
                "--rule",
                rule_name,
                "--smt-solver",
                "z3",
                "--bitvector-width",
                "256",
            ])
            .current_dir(package_path)
            .output()
            .await;

        let duration_ms = start.elapsed().as_millis() as u64;
        match output {
            Ok(out) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms,
            }),
            Err(e) => Ok(ProcessRunResult {
                exit_code: 1,
                stdout: String::new(),
                stderr: format!("cvl-move-proto execution failed: {}", e),
                duration_ms,
            }),
        }
    }

    /// Executes `ityfuzz` / `sui-fuzzer` (LibAFL/MoveBit) stateful concolic & flash-loan fuzzer.
    pub async fn run_ityfuzz_sui_fuzzer(
        package_path: &Path,
        _touch_channel: &str,
        timeout_secs: u64,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/ityfuzz")
            .await
            .unwrap_or(false)
        {
            Some("/usr/local/bin/ityfuzz")
        } else if tokio::fs::try_exists("/usr/local/bin/sui-fuzzer")
            .await
            .unwrap_or(false)
        {
            Some("/usr/local/bin/sui-fuzzer")
        } else if tokio::process::Command::new("ityfuzz")
            .arg("--help")
            .kill_on_drop(true)
            .output()
            .await
            .is_ok()
        {
            Some("ityfuzz")
        } else {
            None
        };

        let duration_ms = start.elapsed().as_millis() as u64;
        let bin_name = match bin {
            Some(b) => b,
            None => {
                return Ok(ProcessRunResult {
                    exit_code: 127,
                    stdout: String::new(),
                    stderr: "ToolUnavailable: ityfuzz/sui-fuzzer runner not found in PATH"
                        .to_string(),
                    duration_ms,
                });
            }
        };

        let build_dir = if Self::path_is_dir_async(&package_path.join("build")).await {
            package_path.join("build")
        } else {
            package_path.to_path_buf()
        };
        let build_dir_str = build_dir.display().to_string();
        let output = tokio::process::Command::new(bin_name)
            .args([
                "move",
                "-t",
                &build_dir_str,
                "--fuzzer-timeout",
                &timeout_secs.max(1).to_string(),
            ])
            .current_dir(package_path)
            .output()
            .await;

        let duration_ms = start.elapsed().as_millis() as u64;
        match output {
            Ok(out) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms,
            }),
            Err(e) => Ok(ProcessRunResult {
                exit_code: 1,
                stdout: String::new(),
                stderr: format!("ityfuzz/sui-fuzzer execution failed: {}", e),
                duration_ms,
            }),
        }
    }

    /// Executes `ityfuzz` CLI directly when `/usr/local/bin/ityfuzz` (or `ityfuzz` in PATH) is installed;
    /// returns `exit_code = 127` with `ToolUnavailable` honestly when absent.
    pub async fn run_ityfuzz_cli(
        package_path: &Path,
        target_module: Option<&str>,
        timeout_secs: u64,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/ityfuzz")
            .await
            .unwrap_or(false)
        {
            Some("/usr/local/bin/ityfuzz")
        } else if tokio::process::Command::new("ityfuzz")
            .arg("--help")
            .kill_on_drop(true)
            .output()
            .await
            .map(|o| o.status.success())
            .unwrap_or(false)
        {
            Some("ityfuzz")
        } else {
            None
        };

        let Some(bin_name) = bin else {
            return Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: "ToolUnavailable: /usr/local/bin/ityfuzz binary not found".to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            });
        };

        let build_dir = if Self::path_is_dir_async(&package_path.join("build")).await {
            package_path.join("build")
        } else {
            package_path.to_path_buf()
        };
        let mut args = vec![
            "move".to_string(),
            "-t".to_string(),
            build_dir.display().to_string(),
            "--fuzzer-timeout".to_string(),
            timeout_secs.max(1).to_string(),
        ];
        if let Some(m) = target_module.filter(|s| !s.trim().is_empty()) {
            args.push("--target-module".to_string());
            args.push(m.to_string());
        }

        let mut cmd = tokio::process::Command::new(bin_name);
        cmd.args(&args).kill_on_drop(true);
        if Self::path_is_dir_async(package_path).await {
            cmd.current_dir(package_path);
        }

        match tokio::time::timeout(
            std::time::Duration::from_secs(timeout_secs.max(1).saturating_add(15)),
            cmd.output(),
        )
        .await
        {
            Ok(Ok(out)) => {
                let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                let mut stderr = String::from_utf8_lossy(&out.stderr).to_string();
                let exit_code = out.status.code().unwrap_or(-1);
                if (stdout.contains("UNKNOWN_VERSION") || stderr.contains("UNKNOWN_VERSION"))
                    && !stderr.contains("UnsupportedBytecodeVersion")
                {
                    if !stderr.is_empty() {
                        stderr.push('\n');
                    }
                    stderr.push_str(
                        "UnsupportedBytecodeVersion: upstream ityfuzz move fork rejects v6/v7 Sui bytecode (UNKNOWN_VERSION)",
                    );
                }
                Ok(ProcessRunResult {
                    exit_code,
                    stdout,
                    stderr,
                    duration_ms: start.elapsed().as_millis() as u64,
                })
            }
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: ityfuzz failed to spawn: {}", e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: format!("Timeout: ityfuzz exceeded {}s", timeout_secs.max(1)),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    /// Legacy test compatibility shim (`tests/framework_evidence.rs`); 0 production callers in `main.rs` (`PKG-09 / F-16`).
    #[doc(hidden)]
    pub async fn run_rust_fuzz_cli(
        target_name: &str,
        max_len: usize,
        timeout_secs: u32,
        sanitizers: &[String],
        working_dir: Option<&Path>,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let config = RustFuzzTargetConfig {
            target_name: target_name.to_string(),
            max_len,
            timeout_secs,
            sanitizers: sanitizers.to_vec(),
        };
        let work_dir_owned = working_dir.map(|p| p.to_path_buf());
        let cargo_bin = if Self::path_is_file_async(Path::new("/usr/local/bin/cargo")).await {
            "/usr/local/bin/cargo".to_string()
        } else {
            "cargo".to_string()
        };

        let res = tokio::task::spawn_blocking(move || {
            let runner = RustFuzzRunner::new(cargo_bin);
            runner.execute_target_in_dir(&config, work_dir_owned.as_deref())
        })
        .await
        .map_err(|e| std::io::Error::other(e.to_string()))?;

        let duration_ms = start.elapsed().as_millis() as u64;
        match res {
            Ok(fuzz_res) => Ok(ProcessRunResult {
                exit_code: 0,
                stdout: serde_json::to_string(&fuzz_res).unwrap_or_default(),
                stderr: String::new(),
                duration_ms,
            }),
            Err(FuzzAdapterStatus::ToolUnavailable(msg)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: {}", msg),
                duration_ms,
            }),
            Err(FuzzAdapterStatus::CrashFound(msg)) => Ok(ProcessRunResult {
                exit_code: 1,
                stdout: format!("CRASH_FOUND: {}", msg),
                stderr: msg,
                duration_ms,
            }),
            Err(FuzzAdapterStatus::Executed) => Ok(ProcessRunResult {
                exit_code: 0,
                stdout: String::new(),
                stderr: String::new(),
                duration_ms,
            }),
        }
    }

    /// Returns `true` when `bytes` are raw UTF-8 JSON (e.g. a Movy crash/queue seed JSON)
    /// rather than binary BCS-encoded Sui `TransactionData`.
    pub fn is_raw_json_payload(bytes: &[u8]) -> bool {
        let Ok(text) = std::str::from_utf8(bytes) else {
            return false;
        };
        let trimmed = text.trim();
        if !(trimmed.starts_with('{') || trimmed.starts_with('[')) {
            return false;
        }
        serde_json::from_str::<serde_json::Value>(trimmed).is_ok()
    }

    fn format_tonic_status_io_error(method: &str, status: tonic::Status) -> std::io::Error {
        let code = status.code();
        let kind = match code {
            tonic::Code::InvalidArgument => std::io::ErrorKind::InvalidInput,
            tonic::Code::NotFound => std::io::ErrorKind::NotFound,
            tonic::Code::PermissionDenied | tonic::Code::Unauthenticated => {
                std::io::ErrorKind::PermissionDenied
            }
            tonic::Code::DeadlineExceeded => std::io::ErrorKind::TimedOut,
            tonic::Code::Unavailable => std::io::ErrorKind::ConnectionRefused,
            tonic::Code::Unimplemented => std::io::ErrorKind::Unsupported,
            _ => std::io::ErrorKind::Other,
        };
        let msg = status.message().replace(['\r', '\n'], " ");
        std::io::Error::new(
            kind,
            format!(
                "gRPC {} failed: grpc_status={:?} ({}); grpc_message={}",
                method,
                code,
                code as i32,
                msg.trim()
            ),
        )
    }

    /// Queries `/sui.rpc.v2.LedgerService/GetServiceInfo` over pure HTTP/2 Tonic gRPC.
    pub async fn get_service_info_grpc(
        endpoint: &str,
    ) -> Result<GrpcServiceInfoResponse, std::io::Error> {
        let start = std::time::Instant::now();
        let endpoint_obj = tonic::transport::Endpoint::from_shared(endpoint.to_string())
            .map_err(|e| {
                std::io::Error::new(
                    std::io::ErrorKind::InvalidInput,
                    format!("Invalid endpoint {}: {}", endpoint, e),
                )
            })?
            .timeout(std::time::Duration::from_millis(5000))
            .connect_timeout(std::time::Duration::from_millis(1500));

        let channel = tokio::time::timeout(
            std::time::Duration::from_millis(2000),
            endpoint_obj.connect(),
        )
        .await
        .map_err(|_| {
            std::io::Error::new(
                std::io::ErrorKind::TimedOut,
                format!(
                    "Offline: Sui gRPC LedgerService endpoint {} connect timed out",
                    endpoint
                ),
            )
        })?
        .map_err(|e| {
            std::io::Error::new(
                std::io::ErrorKind::ConnectionRefused,
                format!(
                    "Offline: Sui gRPC LedgerService endpoint {} is unreachable: {}",
                    endpoint, e
                ),
            )
        })?;

        let mut grpc_client = tonic::client::Grpc::new(channel);
        tokio::time::timeout(std::time::Duration::from_millis(2000), grpc_client.ready())
            .await
            .map_err(|_| {
                std::io::Error::new(
                    std::io::ErrorKind::TimedOut,
                    format!(
                        "Offline: Sui gRPC LedgerService endpoint {} ready timed out",
                        endpoint
                    ),
                )
            })?
            .map_err(|e| {
                std::io::Error::new(
                    std::io::ErrorKind::ConnectionRefused,
                    format!(
                        "Offline: Sui gRPC LedgerService endpoint {} not ready: {}",
                        endpoint, e
                    ),
                )
            })?;

        let path = tonic::codegen::http::uri::PathAndQuery::from_static(
            "/sui.rpc.v2.LedgerService/GetServiceInfo",
        );
        let codec = tonic::codec::ProstCodec::<
            proto::GetServiceInfoRequest,
            proto::GetServiceInfoResponse,
        >::default();
        let response = tokio::time::timeout(
            std::time::Duration::from_millis(5000),
            grpc_client.unary(tonic::Request::new(proto::GetServiceInfoRequest {}), path, codec),
        )
        .await
        .map_err(|_| {
            std::io::Error::new(
                std::io::ErrorKind::TimedOut,
                format!("gRPC GetServiceInfo failed: grpc_status=DeadlineExceeded (4); grpc_message=timeout on {}", endpoint),
            )
        })?
        .map_err(|status| Self::format_tonic_status_io_error("GetServiceInfo", status))?;
        let inner = response.into_inner();
        Ok(GrpcServiceInfoResponse {
            chain_id: inner.chain_id.unwrap_or_default(),
            chain: inner.chain.unwrap_or_default(),
            epoch: inner.epoch.unwrap_or(0),
            checkpoint_height: inner.checkpoint_height.unwrap_or(0),
            server: inner.server.unwrap_or_default(),
            duration_ms: start.elapsed().as_millis() as u64,
        })
    }

    /// Queries `/sui.rpc.v2.LedgerService/GetObject` over pure HTTP/2 Tonic gRPC and returns
    /// normalized JSON compatible with PARALLAX Clock / Oracle / Shared-Object telemetry parsers.
    pub async fn get_object_grpc(
        endpoint: &str,
        object_id: &str,
        version: Option<u64>,
    ) -> Result<serde_json::Value, std::io::Error> {
        let endpoint_obj = tonic::transport::Endpoint::from_shared(endpoint.to_string())
            .map_err(|e| {
                std::io::Error::new(
                    std::io::ErrorKind::InvalidInput,
                    format!("Invalid endpoint {}: {}", endpoint, e),
                )
            })?
            .timeout(std::time::Duration::from_millis(5000))
            .connect_timeout(std::time::Duration::from_millis(1500));

        let channel = tokio::time::timeout(
            std::time::Duration::from_millis(2000),
            endpoint_obj.connect(),
        )
        .await
        .map_err(|_| {
            std::io::Error::new(
                std::io::ErrorKind::TimedOut,
                format!(
                    "Offline: Sui gRPC LedgerService endpoint {} connect timed out",
                    endpoint
                ),
            )
        })?
        .map_err(|e| {
            std::io::Error::new(
                std::io::ErrorKind::ConnectionRefused,
                format!(
                    "Offline: Sui gRPC LedgerService endpoint {} is unreachable: {}",
                    endpoint, e
                ),
            )
        })?;

        let mut grpc_client = tonic::client::Grpc::new(channel);
        tokio::time::timeout(std::time::Duration::from_millis(2000), grpc_client.ready())
            .await
            .map_err(|_| {
                std::io::Error::new(
                    std::io::ErrorKind::TimedOut,
                    format!(
                        "Offline: Sui gRPC LedgerService endpoint {} ready timed out",
                        endpoint
                    ),
                )
            })?
            .map_err(|e| {
                std::io::Error::new(
                    std::io::ErrorKind::ConnectionRefused,
                    format!(
                        "Offline: Sui gRPC LedgerService endpoint {} not ready: {}",
                        endpoint, e
                    ),
                )
            })?;

        let path = tonic::codegen::http::uri::PathAndQuery::from_static(
            "/sui.rpc.v2.LedgerService/GetObject",
        );
        let proto_req = proto::GetObjectRequest {
            object_id: Some(object_id.trim().to_string()),
            version,
            read_mask: Some(::prost_types::FieldMask {
                paths: vec![
                    "object_id".to_string(),
                    "version".to_string(),
                    "digest".to_string(),
                    "object_type".to_string(),
                    "json".to_string(),
                    "bcs".to_string(),
                    "balance".to_string(),
                    "storage_rebate".to_string(),
                ],
            }),
        };
        let codec =
            tonic::codec::ProstCodec::<proto::GetObjectRequest, proto::GetObjectResponse>::default(
            );
        let response = tokio::time::timeout(
            std::time::Duration::from_millis(5000),
            grpc_client.unary(tonic::Request::new(proto_req), path, codec),
        )
        .await
        .map_err(|_| {
            std::io::Error::new(
                std::io::ErrorKind::TimedOut,
                format!("gRPC GetObject failed: grpc_status=DeadlineExceeded (4); grpc_message=timeout on {}", endpoint),
            )
        })?
        .map_err(|status| Self::format_tonic_status_io_error("GetObject", status))?;
        let obj = response.into_inner().object.ok_or_else(|| {
            std::io::Error::new(
                std::io::ErrorKind::NotFound,
                format!("gRPC GetObject returned empty object for {}", object_id),
            )
        })?;

        let json_fields = obj
            .json
            .as_deref()
            .map(proto::prost_value_to_serde_json)
            .unwrap_or(serde_json::Value::Null);
        let obj_id = obj.object_id.unwrap_or_else(|| object_id.to_string());
        let obj_ver = obj.version.unwrap_or(0);
        let obj_digest = obj.digest.unwrap_or_default();
        let obj_type = obj.object_type.unwrap_or_default();
        let bcs_len = obj
            .bcs
            .as_ref()
            .and_then(|b| b.value.as_ref())
            .map(|v| v.len())
            .unwrap_or(0);

        Ok(serde_json::json!({
            "source": "sui.rpc.v2.LedgerService/GetObject",
            "grpc_status": "OK",
            "address": obj_id,
            "objectId": obj_id,
            "version": obj_ver,
            "digest": obj_digest,
            "objectType": obj_type,
            "bcs_bytes_len": bcs_len,
            "balance": obj.balance,
            "storage_rebate": obj.storage_rebate,
            "json": json_fields,
            "content": {
                "fields": json_fields
            },
            "result": {
                "data": {
                    "objectId": obj_id,
                    "version": obj_ver.to_string(),
                    "digest": obj_digest,
                    "type": obj_type,
                    "content": {
                        "fields": json_fields
                    }
                }
            }
        }))
    }

    /// Executes zero-gas dry-run transaction simulation via wire-exact
    /// `/sui.rpc.v2.TransactionExecutionService/SimulateTransaction`.
    /// Zero-Mock: Refuses empty or raw JSON non-BCS payloads with `InvalidInput`;
    /// connects via native Tonic HTTP/2 gRPC and propagates exact `grpc_status` & `grpc_message`.
    pub async fn simulate_transaction_grpc(
        endpoint: &str,
        req: &GrpcSimulateTransactionRequest,
    ) -> Result<GrpcSimulateTransactionResponse, std::io::Error> {
        let start = std::time::Instant::now();
        let sim_client = SuiSimulationClient::new(Self::resolve_grpc_endpoint_kind(endpoint));
        let _envelope =
            sim_client.build_replay_payload(&req.transaction_bytes, &req.sender, req.gas_budget);

        let endpoint_obj = tonic::transport::Endpoint::from_shared(endpoint.to_string())
            .map_err(|e| {
                std::io::Error::new(
                    std::io::ErrorKind::InvalidInput,
                    format!("Invalid endpoint {}: {}", endpoint, e),
                )
            })?
            .timeout(std::time::Duration::from_millis(5000))
            .connect_timeout(std::time::Duration::from_millis(1500));

        if req.transaction_bytes.is_empty() || Self::is_raw_json_payload(&req.transaction_bytes) {
            return Err(std::io::Error::new(
                std::io::ErrorKind::InvalidInput,
                "Refused non-BCS payload (empty or raw JSON seed) for sui.rpc.v2.TransactionExecutionService/SimulateTransaction; BCS TransactionData required",
            ));
        }

        let channel = match tokio::time::timeout(
            std::time::Duration::from_millis(2000),
            endpoint_obj.connect(),
        )
        .await
        {
            Ok(Ok(ch)) => ch,
            Ok(Err(e)) => {
                let ep_kind = Self::resolve_grpc_endpoint_kind(endpoint);
                let _ = tokio::task::spawn_blocking(move || {
                    SuiSimulationClient::new(ep_kind).probe_http2_endpoint(100)
                })
                .await;
                return Err(std::io::Error::new(
                    std::io::ErrorKind::ConnectionRefused,
                    format!(
                        "Offline: Sui gRPC endpoint {} is unreachable: {}",
                        endpoint, e
                    ),
                ));
            }
            Err(_) => {
                return Err(std::io::Error::new(
                    std::io::ErrorKind::TimedOut,
                    format!("Offline: Sui gRPC endpoint {} connect timed out", endpoint),
                ));
            }
        };

        let mut grpc_client = tonic::client::Grpc::new(channel);
        tokio::time::timeout(std::time::Duration::from_millis(2000), grpc_client.ready())
            .await
            .map_err(|_| {
                std::io::Error::new(
                    std::io::ErrorKind::TimedOut,
                    format!("Offline: Sui gRPC endpoint {} ready timed out", endpoint),
                )
            })?
            .map_err(|e| {
                std::io::Error::new(
                    std::io::ErrorKind::ConnectionRefused,
                    format!("Offline: Sui gRPC endpoint {} not ready: {}", endpoint, e),
                )
            })?;

        let path = tonic::codegen::http::uri::PathAndQuery::from_static(
            "/sui.rpc.v2.TransactionExecutionService/SimulateTransaction",
        );
        let proto_req = proto::SimulateTransactionRequest {
            transaction: Some(proto::Transaction {
                bcs: Some(proto::Bcs {
                    name: Some("TransactionData".to_string()),
                    value: Some(req.transaction_bytes.clone()),
                }),
                digest: None,
                version: None,
                sender: if req.sender.trim().is_empty() {
                    None
                } else {
                    Some(req.sender.clone())
                },
            }),
            read_mask: Some(::prost_types::FieldMask {
                paths: vec![
                    "transaction.effects".to_string(),
                    "transaction.events".to_string(),
                    "transaction.balance_changes".to_string(),
                    "command_outputs".to_string(),
                ],
            }),
            checks: Some(proto::simulate_transaction_request::TransactionChecks::Enabled as i32),
            do_gas_selection: Some(false),
        };

        let codec = tonic::codec::ProstCodec::<
            proto::SimulateTransactionRequest,
            proto::SimulateTransactionResponse,
        >::default();
        let response = tokio::time::timeout(
            std::time::Duration::from_millis(5000),
            grpc_client.unary(tonic::Request::new(proto_req), path, codec),
        )
        .await
        .map_err(|_| {
            std::io::Error::new(
                std::io::ErrorKind::TimedOut,
                format!("gRPC SimulateTransaction failed: grpc_status=DeadlineExceeded (4); grpc_message=timeout on {}", endpoint),
            )
        })?
        .map_err(|status| Self::format_tonic_status_io_error("SimulateTransaction", status))?;

        let inner: proto::SimulateTransactionResponse = response.into_inner();
        let duration_ms = start.elapsed().as_millis() as u64;

        let exec_tx = inner.transaction.as_ref();
        let effects = exec_tx.and_then(|tx| tx.effects.as_ref());
        let gas = effects.and_then(|eff| eff.gas_used.as_ref());
        let status_obj = effects.and_then(|eff| eff.status.as_ref());

        let (execution_status, error_message) = match status_obj {
            Some(st) if st.success == Some(true) => ("SUCCESS".to_string(), None),
            Some(st) => {
                let err_msg = st
                    .error
                    .as_ref()
                    .and_then(|e| e.description.clone())
                    .or_else(|| Some("Transaction execution failed".to_string()));
                ("FAILURE".to_string(), err_msg)
            }
            None => ("UNKNOWN".to_string(), None),
        };

        let mut events: Vec<serde_json::Value> = Vec::new();
        if let Some(ev_wrap) = exec_tx.and_then(|tx| tx.events.as_ref()) {
            for ev in &ev_wrap.events {
                let parsed_json = ev
                    .json
                    .as_deref()
                    .map(proto::prost_value_to_serde_json)
                    .unwrap_or(serde_json::Value::Null);
                let mut obj = match parsed_json {
                    serde_json::Value::Object(m) => m,
                    other => {
                        let mut m = serde_json::Map::new();
                        if !other.is_null() {
                            m.insert("parsed".to_string(), other);
                        }
                        m
                    }
                };
                if let Some(ref pkg) = ev.package_id {
                    obj.entry("package_id".to_string())
                        .or_insert_with(|| serde_json::Value::String(pkg.clone()));
                }
                if let Some(ref m) = ev.module {
                    obj.entry("module".to_string())
                        .or_insert_with(|| serde_json::Value::String(m.clone()));
                }
                if let Some(ref et) = ev.event_type {
                    obj.entry("event_type".to_string())
                        .or_insert_with(|| serde_json::Value::String(et.clone()));
                }
                events.push(serde_json::Value::Object(obj));
            }
        }
        if let Some(tx) = exec_tx {
            for bc in &tx.balance_changes {
                events.push(serde_json::json!({
                    "kind": "balance_change",
                    "address": bc.address,
                    "coin_type": bc.coin_type,
                    "amount": bc.amount,
                }));
            }
        }

        let mut return_values: Vec<Vec<u8>> = Vec::new();
        for cmd_res in &inner.command_outputs {
            for out in &cmd_res.return_values {
                if let Some(bytes) = out.value.as_ref().and_then(|b| b.value.clone()) {
                    return_values.push(bytes);
                }
            }
        }

        Ok(GrpcSimulateTransactionResponse {
            execution_status,
            gas_computation_cost: gas.and_then(|g| g.computation_cost).unwrap_or(0),
            gas_storage_cost: gas.and_then(|g| g.storage_cost).unwrap_or(0),
            gas_storage_rebate: gas.and_then(|g| g.storage_rebate).unwrap_or(0),
            return_values,
            events,
            error_message,
            duration_ms,
        })
    }

    /// Establishes an async streaming connection to wire-exact
    /// `/sui.rpc.v2.SubscriptionService/SubscribeCheckpoints`.
    /// Zero-Mock: Connects via native Tonic HTTP/2 gRPC. If offline or failing, returns an explicit typed io::Error.
    pub async fn subscribe_checkpoints_grpc_stream(
        endpoint: &str,
        start_seq: u64,
        count: usize,
    ) -> Result<Vec<GrpcCheckpointSubscriptionEvent>, std::io::Error> {
        let endpoint_obj = tonic::transport::Endpoint::from_shared(endpoint.to_string())
            .map_err(|e| {
                std::io::Error::new(
                    std::io::ErrorKind::InvalidInput,
                    format!("Invalid endpoint {}: {}", endpoint, e),
                )
            })?
            .timeout(std::time::Duration::from_millis(10000))
            .connect_timeout(std::time::Duration::from_millis(1500));

        let channel = tokio::time::timeout(
            std::time::Duration::from_millis(2000),
            endpoint_obj.connect(),
        )
        .await
        .map_err(|_| {
            std::io::Error::new(
                std::io::ErrorKind::TimedOut,
                format!(
                    "Offline: Sui gRPC SubscriptionService endpoint {} connect timed out",
                    endpoint
                ),
            )
        })?
        .map_err(|e| {
            std::io::Error::new(
                std::io::ErrorKind::ConnectionRefused,
                format!(
                    "Offline: Sui gRPC SubscriptionService endpoint {} is unreachable: {}",
                    endpoint, e
                ),
            )
        })?;

        let mut grpc_client = tonic::client::Grpc::new(channel);
        tokio::time::timeout(std::time::Duration::from_millis(2000), grpc_client.ready())
            .await
            .map_err(|_| {
                std::io::Error::new(
                    std::io::ErrorKind::TimedOut,
                    format!(
                        "Offline: Sui gRPC SubscriptionService endpoint {} ready timed out",
                        endpoint
                    ),
                )
            })?
            .map_err(|e| {
                std::io::Error::new(
                    std::io::ErrorKind::ConnectionRefused,
                    format!(
                        "Offline: Sui gRPC SubscriptionService endpoint {} not ready: {}",
                        endpoint, e
                    ),
                )
            })?;

        let path = tonic::codegen::http::uri::PathAndQuery::from_static(
            "/sui.rpc.v2.SubscriptionService/SubscribeCheckpoints",
        );
        let proto_req = proto::SubscribeCheckpointsRequest {
            read_mask: Some(::prost_types::FieldMask {
                paths: vec![
                    "sequence_number".to_string(),
                    "digest".to_string(),
                    "summary".to_string(),
                    "transactions.digest".to_string(),
                ],
            }),
        };

        let codec = tonic::codec::ProstCodec::<
            proto::SubscribeCheckpointsRequest,
            proto::SubscribeCheckpointsResponse,
        >::default();
        let response = tokio::time::timeout(
            std::time::Duration::from_millis(2500),
            grpc_client.server_streaming(tonic::Request::new(proto_req), path, codec),
        )
        .await
        .map_err(|_| {
            std::io::Error::new(
                std::io::ErrorKind::TimedOut,
                format!(
                    "Offline: Sui gRPC SubscribeCheckpoints handshake timed out on {}",
                    endpoint
                ),
            )
        })?
        .map_err(|status| Self::format_tonic_status_io_error("SubscribeCheckpoints", status))?;

        let mut stream: tonic::Streaming<proto::SubscribeCheckpointsResponse> =
            response.into_inner();
        let mut events = Vec::with_capacity(count);
        let stream_deadline = tokio::time::Instant::now() + std::time::Duration::from_millis(2000);

        while events.len() < count {
            let now = tokio::time::Instant::now();
            if now >= stream_deadline {
                break;
            }
            let per_msg_wait = std::time::Duration::from_millis(500)
                .min(stream_deadline.saturating_duration_since(now));
            let msg = match tokio::time::timeout(per_msg_wait, stream.message()).await {
                Ok(Ok(Some(m))) => m,
                Ok(Ok(None)) => break,
                Ok(Err(s)) => {
                    return Err(Self::format_tonic_status_io_error(
                        "SubscribeCheckpoints/stream",
                        s,
                    ));
                }
                Err(_) => {
                    // Historical pinned sui-fork daemons keep SubscribeCheckpoints open after
                    // emitting any buffered checkpoint; return collected events cleanly instead of blocking.
                    break;
                }
            };
            let ckpt = msg.checkpoint.as_ref();
            let summary = ckpt.and_then(|c| c.summary.as_ref());
            let seq = ckpt
                .and_then(|c| c.sequence_number)
                .or_else(|| summary.and_then(|s| s.sequence_number))
                .or(msg.cursor)
                .unwrap_or(start_seq);
            let epoch = summary.and_then(|s| s.epoch).unwrap_or(0);
            let digest = ckpt
                .and_then(|c| c.digest.clone())
                .or_else(|| summary.and_then(|s| s.digest.clone()))
                .unwrap_or_default();
            let timestamp_ms = summary
                .and_then(|s| s.timestamp.as_ref())
                .map(|ts| {
                    let secs = ts.seconds.max(0) as u64;
                    let nanos = ts.nanos.max(0) as u64;
                    secs.saturating_mul(1000).saturating_add(nanos / 1_000_000)
                })
                .unwrap_or(0);
            let tx_count = ckpt.map(|c| c.transactions.len()).unwrap_or(0);

            events.push(GrpcCheckpointSubscriptionEvent {
                sequence_number: seq,
                epoch,
                checkpoint_digest: digest,
                timestamp_ms,
                transaction_count: tx_count,
            });
        }

        Ok(events)
    }

    /// Builds `movy sui static-analysis` command args matching live Movy v0.0.4 CLI (`-l`, `--disable-dependency-checks`, `-o`).
    /// Requested `detectors` are applied as post-scan semantic filters because upstream `movy sui static-analysis` does not accept `--detector`.
    pub fn build_movy_static_analysis_args(
        local_package: &Path,
        _detectors: &[crate::framework_adapters::MovyStaticDetector],
    ) -> Result<Vec<String>, String> {
        let pkg_tag: String = local_package
            .file_name()
            .and_then(|n| n.to_str())
            .filter(|s| !s.is_empty())
            .unwrap_or("package")
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
                    c
                } else {
                    '_'
                }
            })
            .collect();
        let output_json_path = if let Ok(ipc_dir) = std::env::var("SHADOW_IPC_DIR") {
            let trimmed = ipc_dir.trim();
            if !trimmed.is_empty() {
                PathBuf::from(trimmed).join(format!("static_analysis_{}.json", pkg_tag))
            } else {
                PathBuf::from(Self::resolve_shadow_ipc_root())
                    .join(format!("static_analysis_{}.json", pkg_tag))
            }
        } else {
            PathBuf::from(Self::resolve_shadow_ipc_root())
                .join(format!("static_analysis_{}.json", pkg_tag))
        };
        let args = vec![
            "sui".to_string(),
            "static-analysis".to_string(),
            "-l".to_string(),
            local_package.display().to_string(),
            "--disable-dependency-checks".to_string(),
            "-o".to_string(),
            output_json_path.display().to_string(),
        ];
        crate::framework_adapters::MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    /// Maps a requested oracle set onto Movy's real toggles `(disable_profit, disable_defects)`.
    /// Empty set => every oracle active. Movy's defect group (BoolJudgement, InfiniteLoop,
    /// PrecisionLoss, TypeConversion, Overflow) can only be toggled as a whole, so it stays active
    /// if any member is requested. TypedBugOracle is always active in Movy.
    pub fn movy_oracle_disable_flags(
        oracles: &[crate::framework_adapters::MovyNativeOracleKind],
    ) -> (bool, bool) {
        use crate::framework_adapters::MovyNativeOracleKind as K;
        if oracles.is_empty() {
            return (false, false);
        }
        let profit = oracles.contains(&K::ProceedsOracle);
        let defects = oracles.iter().any(|o| {
            matches!(
                o,
                K::BoolJudgementOracle
                    | K::InfiniteLoopOracle
                    | K::PrecisionLossOracle
                    | K::TypeConversionOracle
                    | K::OverflowOracle
            )
        });
        (!profit, !defects)
    }

    /// Builds `movy sui fuzz` command args strictly matching stock Movy v0.0.4 CLI (OHNE `-f`, OHNE `--trace`, OHNE `--oracles`, OHNE `-e`/`-m`!).
    pub fn build_movy_fuzz_snapshot_args(
        local_package: &Path,
        local_rpc: &str,
        snapshot: &crate::framework_adapters::MovySnapshotStoreConfig,
        tracer: &crate::framework_adapters::MovyTracerConfig,
        oracles: &[crate::framework_adapters::MovyNativeOracleKind],
        time_limit_secs: u64,
        out_dir: &Path,
    ) -> Result<Vec<String>, String> {
        let install_dir = if Path::new("/dev/shm").is_dir() {
            Some(PathBuf::from("/dev/shm/shadow_movy_install"))
        } else {
            None
        };
        let rpc_clean = local_rpc.trim().to_string();
        let rpc_lower = rpc_clean.to_lowercase();
        let is_local = [
            "http://127.0.0.1",
            "http://localhost",
            "http://[::1]",
            "https://127.0.0.1",
            "https://localhost",
        ]
        .iter()
        .any(|p| rpc_lower.starts_with(p));
        if !is_local || rpc_lower.contains("sui.io") {
            return Err(format!(
                "refusing non-local RPC endpoint for Movy: {}",
                local_rpc
            ));
        }

        let cp =
            if snapshot.sui_grpc_client_endpoint.contains(":9005") || rpc_clean.contains(":9005") {
                Some(341905794)
            } else {
                Some(LIVE_FORK_FALLBACK_CHECKPOINT)
            };

        let target_hint = local_package
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("");
        let extra_sources = if !target_hint.is_empty() {
            Self::resolve_extra_oracle_sources_for_target(target_hint, None)
        } else {
            Vec::new()
        };
        let opts = MovyExecutionOptions {
            rpc_endpoint: Some(rpc_clean),
            checkpoint: cp,
            time_limit_secs: Some(time_limit_secs),
            out_dir: Some(out_dir.to_path_buf()),
            install_dir,
            extra_sources,
            // Event mode (false) is required: `movy::oracle::crash_because` emits a `Crash` event and
            // does not abort, so abort mode would silently drop all custom-invariant findings.
            typed_bug_abort: false,
            disable_profit_oracle: Self::movy_oracle_disable_flags(oracles).0,
            disable_defects_oracle: Self::movy_oracle_disable_flags(oracles).1,
            lcov: tracer.lcov_output_path.as_ref().map(PathBuf::from),
            disable_dependency_checks: true,
            ..Default::default()
        };

        let args = Self::build_movy_cmd_args(MovySubcommand::SuiFuzz, local_package, &opts)?;
        // Strictly verify that `-f` / `--force-removal` is NOT present
        crate::framework_adapters::MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    /// Executes `movy sui static-analysis` against a local Move package cleanly with bounded timeout.
    pub async fn run_movy_static_analysis(
        package_path: &Path,
        detectors: &[crate::framework_adapters::MovyStaticDetector],
    ) -> Result<ProcessRunResult, std::io::Error> {
        // PKG-162 R4: direct `movy sui static-analysis` spawn - central role chokepoint.
        if let Some(blocked) =
            Self::movy_role_spawn_block_receipt(MovySubcommand::SuiStaticAnalysis)
        {
            return Ok(blocked);
        }
        let pkg_owned = package_path.to_path_buf();
        let det_owned = detectors.to_vec();
        let mut args = tokio::task::spawn_blocking(move || {
            Self::build_movy_static_analysis_args(&pkg_owned, &det_owned)
        })
        .await
        .map_err(|e| std::io::Error::other(e.to_string()))?
        .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;
        let target_tag: String = package_path
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("pkg")
            .chars()
            .map(|c| if c.is_ascii_alphanumeric() { c } else { '_' })
            .collect();
        let install_dir = if Self::path_is_dir_async(Path::new("/dev/shm")).await {
            PathBuf::from(format!("/dev/shm/movy_ctrl_tmp/static_{}", target_tag))
        } else {
            std::env::temp_dir().join(format!("movy_ctrl_tmp_static_{}", target_tag))
        };
        let _ = tokio::fs::create_dir_all(&install_dir).await;
        args.push("--install-dir".to_string());
        args.push(install_dir.display().to_string());

        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/movy")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/movy"
        } else {
            "movy"
        };

        let mut cmd = tokio::process::Command::new(bin);
        for &(k, v) in &Self::movy_force_removal_env_pairs() {
            cmd.env(k, v);
        }
        cmd.args(&args).kill_on_drop(true);
        match tokio::time::timeout(std::time::Duration::from_secs(90), cmd.output()).await {
            Ok(Ok(out)) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: movy static-analysis could not run: {}", e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: "Timeout: movy static-analysis exceeded 90s".to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    /// Resolves the concrete Skry source root containing `src/main.py` across the canonical
    /// `/srv/shadow/prod/repo/external_frameworks` layout, env override (`SHADOW_SKRY_SRC`), and local layouts.
    pub fn resolve_skry_src_root() -> Option<PathBuf> {
        let mut candidates: Vec<PathBuf> = Vec::new();
        if let Ok(explicit) = std::env::var("SHADOW_SKRY_SRC") {
            let trimmed = explicit.trim();
            if !trimmed.is_empty() {
                candidates.push(PathBuf::from(trimmed));
            }
        }
        let upstream = Self::resolve_shadow_upstream_root();
        let data_root = Self::resolve_shadow_data_root();
        candidates.extend([
            PathBuf::from(Self::join_shadow_root(&upstream, "skry")),
            PathBuf::from("/srv/shadow/ref/upstream_frameworks/skry"),
            PathBuf::from(Self::join_shadow_root(
                &data_root,
                "upstream_frameworks/skry",
            )),
            PathBuf::from("/srv/shadow/prod/upstream_frameworks/skry"),
            PathBuf::from("/srv/shadow/prod/repo/external_frameworks/skry"),
            PathBuf::from("/srv/shadow/prod/external_frameworks/skry"),
            PathBuf::from("/opt/skry"),
        ]);
        candidates
            .into_iter()
            .find(|root| root.join("src").join("main.py").is_file())
    }

    /// Resolves a native/wrapper `skry` CLI binary (`SHADOW_SKRY_BIN` -> bin dirs -> `/usr/local/bin/skry` -> `PATH`).
    pub fn resolve_skry_binary() -> Option<String> {
        if let Ok(explicit) = std::env::var("SHADOW_SKRY_BIN") {
            let trimmed = explicit.trim();
            if !trimmed.is_empty() && Path::new(trimmed).is_file() {
                return Some(trimmed.to_string());
            }
        }
        let bin_root = Self::resolve_shadow_bin_root();
        let mut candidates: Vec<PathBuf> = vec![
            PathBuf::from(Self::join_shadow_root(&bin_root, "skry")),
            PathBuf::from("/usr/local/bin/skry"),
            PathBuf::from("/srv/shadow/prod/repo/bin/skry"),
            PathBuf::from("/srv/shadow/prod/bin/skry"),
        ];
        if let Some(path_var) = std::env::var_os("PATH") {
            for dir in std::env::split_paths(&path_var) {
                candidates.push(dir.join("skry"));
                #[cfg(windows)]
                candidates.push(dir.join("skry.exe"));
            }
        }
        candidates
            .into_iter()
            .find(|p| p.is_file())
            .map(|p| p.display().to_string())
    }

    /// A readable executable path alone does not establish that its runtime dependencies exist.
    /// In particular, GCP's bash Skry wrapper points to a missing fixed Python venv.
    pub fn skry_wrapper_interpreter_available(path: &Path) -> bool {
        let Ok(source) = std::fs::read_to_string(path) else {
            return false;
        };
        let first = source.lines().next().unwrap_or_default();
        if let Some(shebang) = first.strip_prefix("#!") {
            if let Some(interpreter) = shebang.split_whitespace().next() {
                if interpreter.starts_with('/') && !Path::new(interpreter).is_file() {
                    return false;
                }
            }
        }
        // Do not guess a different interpreter for an environment-bound wrapper. The fallback
        // caller uses Skry's real source, or returns ToolUnavailable if source is absent.
        for quoted in source.split('"').skip(1).step_by(2) {
            if quoted.starts_with('/')
                && quoted.contains("/bin/python")
                && !Path::new(quoted).is_file()
            {
                return false;
            }
        }
        if source.contains("SKRY_ROOT=") {
            for line in source.lines() {
                if let Some(root) = line
                    .strip_prefix("SKRY_ROOT=\"")
                    .and_then(|s| s.strip_suffix('"'))
                {
                    if root.starts_with('/') && !Path::new(root).join("src/main.py").is_file() {
                        return false;
                    }
                }
            }
        }
        true
    }

    /// Resolves the Python executable to run Skry's `src/main.py` (preferring Skry's isolated venv).
    fn resolve_skry_python_bin(skry_root: &Path) -> String {
        for rel in [
            ".venv/bin/python3",
            "venv/bin/python3",
            ".venv/Scripts/python.exe",
            "venv/Scripts/python.exe",
        ] {
            let cand = skry_root.join(rel);
            if cand.is_file() {
                return cand.display().to_string();
            }
        }
        Self::resolve_knowdit_python_bin()
    }

    /// Inspects `skry_root/src/main.py` to detect an explicit non-LLM CLI flag if supported.
    fn detect_skry_no_llm_flag(skry_root: &Path) -> Option<&'static str> {
        let Ok(src) = std::fs::read_to_string(skry_root.join("src").join("main.py")) else {
            return None;
        };
        for flag in ["--no-llm", "--skip-llm", "--static-only"] {
            if src.contains(flag) {
                return Some(flag);
            }
        }
        None
    }

    /// Builds CLI arguments for Skry Datalog CPG fact extraction (`--dump-ast`).
    pub fn build_skry_datalog_cpg_args(
        source_file: &Path,
        edge_filter: Option<&str>,
    ) -> Vec<String> {
        let main_py = Self::resolve_skry_src_root()
            .map(|r| Self::join_shadow_root(&r.display().to_string(), "src/main.py"))
            .unwrap_or_else(|| {
                let upstream = Self::resolve_shadow_upstream_root();
                Self::join_shadow_root(&upstream, "skry/src/main.py")
            });
        let mut args = vec![
            main_py,
            "--dump-ast".to_string(),
            source_file.display().to_string(),
        ];
        if let Some(edge) = edge_filter {
            args.push("--relation-filter".to_string());
            args.push(edge.to_string());
        }
        args
    }

    /// Builds deterministic Skry Datalog full fact + capability graph extraction arguments (`--skip-tests --dump-facts --dump-cap-graph`).
    pub fn build_skry_full_facts_args(
        target_path: &Path,
        facts_dir: &Path,
        cap_graph_dir: &Path,
        rule_filter: Option<&str>,
    ) -> Vec<String> {
        let (main_py, rules_dir, no_llm_flag) = match Self::resolve_skry_src_root() {
            Some(skry_root) => {
                let root_str = skry_root.display().to_string();
                let flag = Self::detect_skry_no_llm_flag(&skry_root);
                (
                    Self::join_shadow_root(&root_str, "src/main.py"),
                    Self::join_shadow_root(&root_str, "rules"),
                    flag,
                )
            }
            None => {
                let upstream = Self::resolve_shadow_upstream_root();
                (
                    Self::join_shadow_root(&upstream, "skry/src/main.py"),
                    Self::join_shadow_root(&upstream, "skry/rules"),
                    None,
                )
            }
        };
        let mut args = vec![
            main_py,
            "-r".to_string(),
            rules_dir.clone(),
            "--skip-tests".to_string(),
            "--dump-facts".to_string(),
            facts_dir.display().to_string(),
            "--dump-cap-graph".to_string(),
            cap_graph_dir.display().to_string(),
        ];
        for llm_rule in Self::discover_skry_llm_rule_names(Path::new(&rules_dir)) {
            args.push("--suppress-rule".to_string());
            args.push(llm_rule);
        }
        if let Some(flag) = no_llm_flag {
            args.push(flag.to_string());
        }
        if let Some(rule) = rule_filter {
            args.push("--rule".to_string());
            args.push(rule.to_string());
        }
        args.push(target_path.display().to_string());
        args
    }

    /// Resolves compiled bytecode directory (`<pkg>/build/**/bytecode_modules`, fallback `<resolved_pkg>`)
    /// and builds CLI arguments for `knowdit-parser --path <compiled_bytecode_dir> detector`.
    pub fn build_knowdit_parser_args(package_path: &Path) -> Vec<String> {
        let pkg = if package_path.is_file() {
            package_path.parent().unwrap_or(package_path)
        } else {
            package_path
        };
        let resolved_pkg =
            Self::resolve_move_package_root_with_manifest(pkg).unwrap_or_else(|| pkg.to_path_buf());
        let mut bytecode_dir = resolved_pkg.clone();
        let first_mv = Self::discover_move_bytecode_files(pkg)
            .into_iter()
            .next()
            .or_else(|| {
                Self::discover_move_bytecode_files(&resolved_pkg)
                    .into_iter()
                    .next()
            });
        if let Some(mv_file) = first_mv {
            if let Some(parent) = mv_file.parent() {
                bytecode_dir = parent.to_path_buf();
            }
        }
        vec![
            "--path".to_string(),
            bytecode_dir.display().to_string(),
            "detector".to_string(),
        ]
    }

    /// Resolves the canonical Python Knowdit engine script (`scripts/knowdit_rex_ityfuzz_graph_engine.py`)
    /// across environment overrides, GCP/Azure production layouts, and local workspace checkouts.
    pub fn resolve_knowdit_engine_script() -> Option<PathBuf> {
        if let Ok(explicit) = std::env::var("SHADOW_KNOWDIT_SCRIPT") {
            let trimmed = explicit.trim();
            if !trimmed.is_empty() {
                let p = PathBuf::from(trimmed);
                if p.is_file() {
                    return Some(p);
                }
            }
        }

        let data_root = Self::resolve_shadow_data_root();
        let mut candidates = vec![
            PathBuf::from(Self::join_shadow_root(
                &data_root,
                "Shadow1/scripts/knowdit_rex_ityfuzz_graph_engine.py",
            )),
            PathBuf::from(Self::join_shadow_root(
                &data_root,
                "scripts/knowdit_rex_ityfuzz_graph_engine.py",
            )),
            PathBuf::from("/srv/shadow/prod/repo/scripts/knowdit_rex_ityfuzz_graph_engine.py"),
            PathBuf::from("/srv/shadow/prod/scripts/knowdit_rex_ityfuzz_graph_engine.py"),
            PathBuf::from("/srv/shadow/prod/scripts/knowdit_rex_ityfuzz_graph_engine.py"),
        ];

        if let Ok(cwd) = std::env::current_dir() {
            candidates.push(
                cwd.join("scripts")
                    .join("knowdit_rex_ityfuzz_graph_engine.py"),
            );
            if let Some(parent) = cwd.parent() {
                candidates.push(
                    parent
                        .join("scripts")
                        .join("knowdit_rex_ityfuzz_graph_engine.py"),
                );
            }
        }

        let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
        if let Some(repo_root) = manifest_dir.parent() {
            candidates.push(
                repo_root
                    .join("scripts")
                    .join("knowdit_rex_ityfuzz_graph_engine.py"),
            );
        }

        candidates.into_iter().find(|p| p.is_file())
    }

    /// Resolves an already published Knowdit facts artifact without opening any project store.
    pub fn resolve_knowdit_facts_file() -> Option<PathBuf> {
        if let Ok(explicit) = std::env::var("SHADOW_KNOWDIT_FACTS_JSON") {
            let candidate = PathBuf::from(explicit.trim());
            if candidate.is_file() {
                return Some(candidate);
            }
        }
        let data_root = PathBuf::from(Self::resolve_shadow_data_root());
        let mut candidates = vec![
            data_root.join("ipc").join("knowdit_facts.json"),
            data_root
                .join("data")
                .join("ipc")
                .join("knowdit_facts.json"),
            data_root
                .join("data")
                .join("memory")
                .join("knowdit_facts.json"),
            PathBuf::from("/srv/shadow/prod/ipc/knowdit_facts.json"),
        ];
        for key in ["SHADOW_IPC_DIR", "SHADOW_IPC_ROOT"] {
            if let Ok(root) = std::env::var(key) {
                if !root.trim().is_empty() {
                    candidates.insert(0, PathBuf::from(root).join("knowdit_facts.json"));
                }
            }
        }
        if let Some(repo_root) = Path::new(env!("CARGO_MANIFEST_DIR")).parent() {
            candidates.push(
                repo_root
                    .join("data")
                    .join("ipc")
                    .join("knowdit_facts.json"),
            );
        }
        candidates.into_iter().find(|p| p.is_file())
    }

    fn knowdit_normalize_facts_token(raw: &str) -> String {
        raw.chars()
            .filter(|ch| ch.is_ascii_alphanumeric())
            .flat_map(|ch| ch.to_lowercase())
            .collect()
    }

    fn knowdit_facts_target_matches(value: &serde_json::Value, target_path: &Path) -> bool {
        let target = Self::knowdit_normalize_facts_token(
            &target_path
                .file_name()
                .unwrap_or_default()
                .to_string_lossy(),
        );
        if target.is_empty() {
            return false;
        }
        let mut tokens = Vec::new();
        for key in [
            "target",
            "target_name",
            "project_name",
            "protocol",
            "protocol_slug",
            "source_root",
            "package_path",
            "package",
        ] {
            if let Some(raw) = value.get(key).and_then(|v| v.as_str()) {
                tokens.push(raw.to_string());
            }
        }
        if let Some(packages) = value.get("packages").and_then(|v| v.as_array()) {
            for package in packages {
                for key in [
                    "protocol",
                    "protocol_slug",
                    "name",
                    "slug",
                    "path",
                    "package",
                ] {
                    if let Some(raw) = package.get(key).and_then(|v| v.as_str()) {
                        tokens.push(raw.to_string());
                    }
                }
            }
        }
        tokens.into_iter().any(|raw| {
            let candidate = Self::knowdit_normalize_facts_token(&raw);
            candidate == target
                || (candidate.len() >= 4
                    && target.len() >= 4
                    && (candidate.starts_with(&target) || target.starts_with(&candidate)))
        })
    }

    fn knowdit_facts_revision_valid(
        value: &serde_json::Value,
        expected_generation: &str,
        expected_digest: &str,
        now: chrono::DateTime<chrono::Utc>,
    ) -> bool {
        const SCHEMA: &str = "pkg66-knowdit-facts-v1";
        const MAX_ID_LEN: usize = 256;
        const MAX_AGE_SECS: i64 = 900;
        const MAX_FUTURE_SKEW_SECS: i64 = 300;

        let expected_generation = expected_generation.trim();
        let expected_digest = expected_digest.trim();
        if expected_generation.is_empty()
            || expected_digest.is_empty()
            || expected_generation.len() > MAX_ID_LEN
            || expected_digest.len() > MAX_ID_LEN
        {
            return false;
        }

        // Both names occur in published artifacts.  If both are present they
        // must agree; no alternate schema or silently missing schema is valid.
        let schema = value
            .get("schema")
            .or_else(|| value.get("schema_version"))
            .and_then(|v| v.as_str());
        if schema != Some(SCHEMA) {
            return false;
        }
        if let (Some(a), Some(b)) = (value.get("schema"), value.get("schema_version")) {
            if a != b {
                return false;
            }
        }

        // Bind every supplied generation/digest alias to the independently
        // expected values.  A checkpoint or a nonempty arbitrary string is
        // not a substitute for the current target generation.
        let mut generation_seen = false;
        for key in ["source_generation", "generation", "source_revision"] {
            if let Some(raw) = value.get(key) {
                generation_seen = true;
                if raw.as_str() != Some(expected_generation) {
                    return false;
                }
            }
        }
        if !generation_seen {
            return false;
        }
        let mut digest_seen = false;
        for key in [
            "package_digest",
            "move_package_digest",
            "source_sha256",
            "corpus_sha256",
        ] {
            if let Some(raw) = value.get(key) {
                digest_seen = true;
                if raw.as_str() != Some(expected_digest) {
                    return false;
                }
            }
        }
        if !digest_seen {
            return false;
        }

        let generated_raw = ["generated_at", "generated_at_utc", "timestamp"]
            .iter()
            .find_map(|key| value.get(*key).and_then(|v| v.as_str()));
        let Some(generated_raw) = generated_raw else {
            return false;
        };
        let Ok(generated) = chrono::DateTime::parse_from_rfc3339(generated_raw) else {
            return false;
        };
        let age_secs = now
            .signed_duration_since(generated.with_timezone(&chrono::Utc))
            .num_seconds();
        age_secs >= -MAX_FUTURE_SKEW_SECS && age_secs <= MAX_AGE_SECS
    }

    fn knowdit_existing_facts_stdout(
        raw: &str,
        source_path: &Path,
        target_path: &Path,
    ) -> Option<String> {
        let expected_generation = std::env::var("SHADOW_KNOWDIT_EXPECTED_GENERATION").ok()?;
        let expected_digest = std::env::var("SHADOW_KNOWDIT_EXPECTED_DIGEST").ok()?;
        let mut value: serde_json::Value = serde_json::from_str(raw).ok()?;
        if value.get("status")?.as_str()? != "OK" {
            return None;
        }
        if !Self::knowdit_facts_revision_valid(
            &value,
            &expected_generation,
            &expected_digest,
            chrono::Utc::now(),
        ) || !Self::knowdit_facts_target_matches(&value, target_path)
        {
            return None;
        }
        let has_engine_summary = value
            .get("summary")
            .and_then(|summary| summary.as_object())
            .is_some();
        if !has_engine_summary {
            let packages = value.get("packages")?.as_array()?;
            let facts_count = value
                .get("facts_count")
                .and_then(|count| count.as_u64())
                .unwrap_or(0);
            if packages.is_empty() && facts_count == 0 {
                return None;
            }
            let sum_count = |key: &str| -> usize {
                packages
                    .iter()
                    .filter_map(|package| package.get(key).and_then(|count| count.as_u64()))
                    .sum::<u64>() as usize
            };
            let skry_violations = value
                .get("skry_violations_total")
                .and_then(|count| count.as_u64())
                .unwrap_or(0);
            value["summary"] = serde_json::json!({
                "modules_count": sum_count("modules_count"),
                "functions_count": sum_count("functions_count"),
                "call_edges_count": 0,
                "shared_objects_count": 0,
            });
            value["live_gate"] = serde_json::json!({
                "skry": {
                    "status": "EXISTING_FACTS",
                    "violations_count": skry_violations,
                }
            });
        }
        value["mode"] = serde_json::Value::String("EXISTING_FACTS_FALLBACK".to_string());
        value["facts_source"] = serde_json::Value::String(source_path.display().to_string());
        serde_json::to_string(&value).ok()
    }

    async fn knowdit_existing_facts_result(
        facts_path: Option<&Path>,
        target_path: &Path,
        start: std::time::Instant,
    ) -> Option<ProcessRunResult> {
        let path = facts_path?;
        let raw = tokio::fs::read_to_string(path).await.ok()?;
        let stdout = Self::knowdit_existing_facts_stdout(&raw, path, target_path)?;
        Some(ProcessRunResult {
            exit_code: 0,
            stdout,
            stderr: format!(
                "KnowditExistingFactsFallback: using published static facts from {}; no new execution witness is claimed",
                path.display()
            ),
            duration_ms: start.elapsed().as_millis() as u64,
        })
    }

    /// Resolves a working Python 3 executable for invoking the Knowdit Python engine.
    pub fn resolve_knowdit_python_bin() -> String {
        if let Ok(explicit) = std::env::var("SHADOW_PYTHON_BIN") {
            let trimmed = explicit.trim();
            if !trimmed.is_empty() && Path::new(trimmed).is_file() {
                return trimmed.to_string();
            }
        }

        let mut venv_candidates: Vec<PathBuf> = Vec::new();
        if let Ok(cwd) = std::env::current_dir() {
            venv_candidates.push(cwd.join(".venv").join("Scripts").join("python.exe"));
            venv_candidates.push(cwd.join(".venv").join("bin").join("python3"));
            if let Some(parent) = cwd.parent() {
                venv_candidates.push(parent.join(".venv").join("Scripts").join("python.exe"));
                venv_candidates.push(parent.join(".venv").join("bin").join("python3"));
            }
        }
        if let Some(repo_root) = Path::new(env!("CARGO_MANIFEST_DIR")).parent() {
            venv_candidates.push(repo_root.join(".venv").join("Scripts").join("python.exe"));
            venv_candidates.push(repo_root.join(".venv").join("bin").join("python3"));
        }
        venv_candidates.push(PathBuf::from("/srv/shadow/prod/repo/.venv/bin/python3"));
        venv_candidates.push(PathBuf::from("/srv/shadow/prod/.venv/bin/python3"));
        venv_candidates.push(PathBuf::from(
            crate::storage_router::resolve_sqlite_python_bin(),
        ));
        venv_candidates.push(PathBuf::from("/usr/bin/python3"));

        for cand in venv_candidates {
            if cand.is_file() {
                return cand.display().to_string();
            }
        }

        if cfg!(windows) {
            "python".to_string()
        } else {
            "python3".to_string()
        }
    }

    /// Returns `true` when Knowdit should pass `--no-neo4j` (`SHADOW_KNOWDIT_NO_NEO4J=1`
    /// or local Neo4j Bolt `127.0.0.1:7687` is unreachable within 50ms).
    pub fn knowdit_should_disable_neo4j() -> bool {
        if let Ok(val) = std::env::var("SHADOW_KNOWDIT_NO_NEO4J") {
            let trimmed = val.trim().to_ascii_lowercase();
            if matches!(trimmed.as_str(), "1" | "true" | "yes") {
                return true;
            }
        }
        let addr: std::net::SocketAddr = "127.0.0.1:7687".parse().unwrap();
        std::net::TcpStream::connect_timeout(&addr, std::time::Duration::from_millis(50)).is_err()
    }

    /// Resolves nested `Move.toml` package root via `resolve_move_package_root_with_manifest`
    /// and builds CLI arguments for `scripts/knowdit_rex_ityfuzz_graph_engine.py`.
    pub fn build_knowdit_engine_args(
        package_path: &Path,
        include_live_gate: bool,
    ) -> (PathBuf, Vec<String>) {
        let pkg = if package_path.is_file() {
            package_path.parent().unwrap_or(package_path)
        } else {
            package_path
        };
        let resolved_pkg =
            Self::resolve_move_package_root_with_manifest(pkg).unwrap_or_else(|| pkg.to_path_buf());
        let mut args = vec!["--package".to_string(), resolved_pkg.display().to_string()];
        if Self::knowdit_should_disable_neo4j() {
            args.push("--no-neo4j".to_string());
        }
        if include_live_gate {
            args.push("--run-live-gate".to_string());
        }
        (resolved_pkg, args)
    }

    /// Structured summary parsed from `knowdit_rex_ityfuzz_graph_engine.py` JSON output.
    pub fn parse_knowdit_engine_json_summary(output: &str) -> KnowditEngineSummary {
        KnowditEngineSummary::parse_from_output(output)
    }

    /// Executes Knowdit via `resolve_move_package_root_with_manifest` + Python Knowdit engine
    /// (`knowdit_rex_ityfuzz_graph_engine.py --package <resolved_pkg> --no-neo4j --run-live-gate`),
    /// preventing Rust `knowdit-parser` exit=101 panics on nested monorepos and Move v6/v7 bytecode.
    /// Falls back to native `knowdit-parser` (only when compiled `.mv` files exist) or `knowdit`.
    pub async fn run_knowdit_cli(package_path: &Path) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let pkg_input = package_path.to_path_buf();

        let (
            resolved_pkg,
            engine_args,
            engine_fallback_args,
            parser_args,
            has_compiled_mv,
            script_opt,
            py_bin,
            facts_path_opt,
        ) = tokio::task::spawn_blocking(move || {
            let (mut resolved, mut e_args) = Self::build_knowdit_engine_args(&pkg_input, true);
            let (_, mut fallback_e_args) = Self::build_knowdit_engine_args(&pkg_input, false);
            // PKG-161-CODERABBIT: absolutize BEFORE any .current_dir() switch — a
            // relative SHADOW_KNOWDIT_SCRIPT override (or a relative package arg)
            // would otherwise be re-resolved INSIDE the target package after the
            // cwd change and break the primary run AND the retry despite the
            // engine existing. std::env::current_dir() is the pre-switch cwd here.
            if let Ok(cwd) = std::env::current_dir() {
                if !resolved.is_absolute() {
                    if let Ok(abs) = cwd.join(&resolved).canonicalize() {
                        // keep pointing at the SAME package, just absolute
                        let abs_str = abs.display().to_string();
                        for arg in e_args.iter_mut().chain(fallback_e_args.iter_mut()) {
                            if *arg == resolved.display().to_string() {
                                *arg = abs_str.clone();
                            }
                        }
                        resolved = abs;
                    }
                }
            }
            let script = Self::resolve_knowdit_engine_script().map(|p| {
                // same absolutization for the (possibly relative) script override
                if p.is_absolute() {
                    p
                } else {
                    std::env::current_dir().map(|cwd| cwd.join(&p)).unwrap_or(p)
                }
            });
            let p_args = Self::build_knowdit_parser_args(&resolved);
            let has_mv = !Self::discover_move_bytecode_files(&resolved).is_empty();
            let py = Self::resolve_knowdit_python_bin();
            let facts = Self::resolve_knowdit_facts_file();
            (
                resolved,
                e_args,
                fallback_e_args,
                p_args,
                has_mv,
                script,
                py,
                facts,
            )
        })
        .await
        .unwrap_or_else(|_| {
            let fallback = package_path.to_path_buf();
            let e_args = vec![
                "--package".to_string(),
                fallback.display().to_string(),
                "--no-neo4j".to_string(),
                "--run-live-gate".to_string(),
            ];
            let fallback_e_args = vec![
                "--package".to_string(),
                fallback.display().to_string(),
                "--no-neo4j".to_string(),
            ];
            let p_args = vec![
                "--path".to_string(),
                fallback.display().to_string(),
                "detector".to_string(),
            ];
            let facts = Self::resolve_knowdit_facts_file();
            (
                fallback,
                e_args,
                fallback_e_args,
                p_args,
                false,
                None,
                Self::resolve_knowdit_python_bin(),
                facts,
            )
        });

        let bin_root = Self::resolve_shadow_bin_root();
        let dynamic_parser_bin = Self::join_shadow_root(&bin_root, "knowdit-parser");
        let dynamic_bin = Self::join_shadow_root(&bin_root, "knowdit");

        let fut = async {
            // 1. Primary path: Unified Python Knowdit engine (wraps knowdit-parser safely + Move AST + Skry gate).
            if let Some(ref script_path) = script_opt {
                let mut cmd = tokio::process::Command::new(&py_bin);
                cmd.arg(script_path)
                    .args(&engine_args)
                    .env("SKRY_NO_LLM", "1")
                    .stdin(std::process::Stdio::null())
                    .current_dir(&resolved_pkg)
                    .kill_on_drop(true);
                match cmd.output().await {
                    Ok(out) if out.status.success() => return Ok(out),
                    Ok(_) | Err(_) => {
                        // A missing optional live-gate dependency must not discard the
                        // source/bytecode facts path. Retry the same real engine without it.
                        let mut fallback_cmd = tokio::process::Command::new(&py_bin);
                        fallback_cmd
                            .arg(script_path)
                            .args(&engine_fallback_args)
                            .env("SKRY_NO_LLM", "1")
                            .stdin(std::process::Stdio::null())
                            .current_dir(&resolved_pkg)
                            .kill_on_drop(true);
                        match fallback_cmd.output().await {
                            Ok(out) if out.status.success() => return Ok(out),
                            Ok(_) | Err(_) => {
                                // Fall through to native binaries or published facts.
                            }
                        }
                    }
                }
            }

            // 2. Fallback: Native `knowdit-parser` ONLY when compiled `.mv` bytecode exists under resolved_pkg.
            if has_compiled_mv {
                if tokio::fs::try_exists(&dynamic_parser_bin)
                    .await
                    .unwrap_or(false)
                {
                    return tokio::process::Command::new(&dynamic_parser_bin)
                        .args(&parser_args)
                        .kill_on_drop(true)
                        .output()
                        .await;
                }
                if tokio::fs::try_exists("/usr/local/bin/knowdit-parser")
                    .await
                    .unwrap_or(false)
                {
                    return tokio::process::Command::new("/usr/local/bin/knowdit-parser")
                        .args(&parser_args)
                        .kill_on_drop(true)
                        .output()
                        .await;
                }
            }

            // 3. Fallback: Native `knowdit` CLI wrapper with resolved Move.toml root.
            let pkg_str = resolved_pkg.display().to_string();
            let mut cli_args = vec!["--package", &pkg_str];
            if Self::knowdit_should_disable_neo4j() {
                cli_args.push("--no-neo4j");
            }
            if tokio::fs::try_exists(&dynamic_bin).await.unwrap_or(false) {
                tokio::process::Command::new(&dynamic_bin)
                    .args(&cli_args)
                    .kill_on_drop(true)
                    .output()
                    .await
            } else if tokio::fs::try_exists("/usr/local/bin/knowdit")
                .await
                .unwrap_or(false)
            {
                tokio::process::Command::new("/usr/local/bin/knowdit")
                    .args(&cli_args)
                    .kill_on_drop(true)
                    .output()
                    .await
            } else if has_compiled_mv
                && tokio::process::Command::new("knowdit-parser")
                    .arg("--help")
                    .kill_on_drop(true)
                    .output()
                    .await
                    .is_ok()
            {
                tokio::process::Command::new("knowdit-parser")
                    .args(&parser_args)
                    .kill_on_drop(true)
                    .output()
                    .await
            } else {
                tokio::process::Command::new("knowdit")
                    .args(&cli_args)
                    .kill_on_drop(true)
                    .output()
                    .await
            }
        };

        match tokio::time::timeout(std::time::Duration::from_secs(45), fut).await {
            Ok(Ok(out)) => {
                if out.status.code() == Some(127) {
                    if let Some(fallback) = Self::knowdit_existing_facts_result(
                        facts_path_opt.as_deref(),
                        &resolved_pkg,
                        start,
                    )
                    .await
                    {
                        return Ok(fallback);
                    }
                }
                Ok(ProcessRunResult {
                    exit_code: out.status.code().unwrap_or(-1),
                    stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                    stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                    duration_ms: start.elapsed().as_millis() as u64,
                })
            }
            Ok(Err(e)) => {
                if let Some(fallback) = Self::knowdit_existing_facts_result(
                    facts_path_opt.as_deref(),
                    &resolved_pkg,
                    start,
                )
                .await
                {
                    return Ok(fallback);
                }
                Ok(ProcessRunResult {
                    exit_code: 127,
                    stdout: String::new(),
                    stderr: format!("ToolUnavailable: knowdit could not run: {}", e),
                    duration_ms: start.elapsed().as_millis() as u64,
                })
            }
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: "Timeout: knowdit exceeded 45s".to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }
}

/// Structured AST node parsed from tree-sitter-move S-expression output.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TreeSitterAstNode {
    pub id: usize,
    pub parent_id: Option<usize>,
    pub kind: String,
    pub name: Option<String>,
    pub field_name: Option<String>,
    pub start_line: u32,
    pub start_col: u32,
    pub end_line: u32,
    pub end_col: u32,
    pub text: Option<String>,
}

impl VmExecutionBridge {
    /// Builds CLI arguments for tree-sitter-move AST parsing and CST pattern extraction.
    pub fn build_tree_sitter_ast_args(source_file: &Path) -> Vec<String> {
        vec![
            "tree-sitter-move".to_string(),
            "parse".to_string(),
            source_file.display().to_string(),
        ]
    }

    /// Parses tree-sitter-move S-expression output into a structured vector of AST nodes.
    /// Extracts node kind, field tags, byte/line spans, parent hierarchy, and definition names.
    /// Robust to malformed or incomplete inputs: returns Err on unbalanced parens or invalid UTF-8, never panics.
    pub fn parse_tree_sitter_sexp(sexp: &str) -> Result<Vec<TreeSitterAstNode>, String> {
        let trimmed = sexp.trim();
        if trimmed.is_empty() {
            return Ok(Vec::new());
        }

        let bytes = trimmed.as_bytes();
        let len = bytes.len();
        let mut i = 0;

        let mut nodes: Vec<TreeSitterAstNode> = Vec::new();
        let mut stack: Vec<usize> = Vec::new();
        let mut pending_field: Option<String> = None;
        let mut last_closed: Option<usize> = None;

        while i < len {
            // Skip whitespace
            while i < len
                && (bytes[i] == b' ' || bytes[i] == b'\t' || bytes[i] == b'\r' || bytes[i] == b'\n')
            {
                i += 1;
            }
            if i >= len {
                break;
            }

            match bytes[i] {
                b'(' => {
                    i += 1; // consume '('
                    while i < len
                        && (bytes[i] == b' '
                            || bytes[i] == b'\t'
                            || bytes[i] == b'\r'
                            || bytes[i] == b'\n')
                    {
                        i += 1;
                    }
                    if i >= len {
                        return Err(
                            "Malformed S-expression: unclosed '(' at end of input".to_string()
                        );
                    }
                    if bytes[i] == b')' {
                        return Err(
                            "Malformed S-expression: empty node '()' is not allowed".to_string()
                        );
                    }

                    // Read node kind
                    let kind_start = i;
                    while i < len
                        && bytes[i] != b' '
                        && bytes[i] != b'\t'
                        && bytes[i] != b'\r'
                        && bytes[i] != b'\n'
                        && bytes[i] != b'('
                        && bytes[i] != b')'
                        && bytes[i] != b'['
                    {
                        i += 1;
                    }
                    let kind = std::str::from_utf8(&bytes[kind_start..i])
                        .map_err(|e| format!("Invalid UTF-8 in node kind: {}", e))?
                        .trim()
                        .to_string();

                    if kind.is_empty() {
                        return Err(
                            "Malformed S-expression: missing node kind after '('".to_string()
                        );
                    }

                    while i < len
                        && (bytes[i] == b' '
                            || bytes[i] == b'\t'
                            || bytes[i] == b'\r'
                            || bytes[i] == b'\n')
                    {
                        i += 1;
                    }

                    // Optional span: [start_row, start_col] - [end_row, end_col] or [start, end]
                    let mut start_line = 0u32;
                    let mut start_col = 0u32;
                    let mut end_line = 0u32;
                    let mut end_col = 0u32;

                    if i < len && bytes[i] == b'[' {
                        i += 1; // consume '['
                        let mut s1 = 0u32;
                        while i < len && bytes[i].is_ascii_digit() {
                            s1 = s1
                                .saturating_mul(10)
                                .saturating_add((bytes[i] - b'0') as u32);
                            i += 1;
                        }
                        start_line = s1;
                        while i < len && (bytes[i] == b' ' || bytes[i] == b',') {
                            i += 1;
                        }
                        if i < len && bytes[i].is_ascii_digit() {
                            let mut s2 = 0u32;
                            while i < len && bytes[i].is_ascii_digit() {
                                s2 = s2
                                    .saturating_mul(10)
                                    .saturating_add((bytes[i] - b'0') as u32);
                                i += 1;
                            }
                            start_col = s2;
                        }
                        while i < len && bytes[i] != b']' {
                            i += 1;
                        }
                        if i < len && bytes[i] == b']' {
                            i += 1;
                        }
                        while i < len && (bytes[i] == b' ' || bytes[i] == b'-' || bytes[i] == b'\t')
                        {
                            i += 1;
                        }
                        if i < len && bytes[i] == b'[' {
                            i += 1;
                            let mut e1 = 0u32;
                            while i < len && bytes[i].is_ascii_digit() {
                                e1 = e1
                                    .saturating_mul(10)
                                    .saturating_add((bytes[i] - b'0') as u32);
                                i += 1;
                            }
                            end_line = e1;
                            while i < len && (bytes[i] == b' ' || bytes[i] == b',') {
                                i += 1;
                            }
                            if i < len && bytes[i].is_ascii_digit() {
                                let mut e2 = 0u32;
                                while i < len && bytes[i].is_ascii_digit() {
                                    e2 = e2
                                        .saturating_mul(10)
                                        .saturating_add((bytes[i] - b'0') as u32);
                                    i += 1;
                                }
                                end_col = e2;
                            }
                            while i < len && bytes[i] != b']' {
                                i += 1;
                            }
                            if i < len && bytes[i] == b']' {
                                i += 1;
                            }
                        } else {
                            end_line = start_line;
                            end_col = start_col;
                        }
                    }

                    let node_id = nodes.len();
                    let parent_id = stack.last().copied();
                    let field_name = pending_field.take();

                    nodes.push(TreeSitterAstNode {
                        id: node_id,
                        parent_id,
                        kind,
                        name: None,
                        field_name,
                        start_line,
                        start_col,
                        end_line,
                        end_col,
                        text: None,
                    });
                    stack.push(node_id);
                    last_closed = None;
                }
                b')' => {
                    i += 1; // consume ')'
                    if let Some(closed_id) = stack.pop() {
                        // Propagate extracted name to parent definition if applicable
                        if let Some(parent_id) = nodes[closed_id].parent_id {
                            let parent_kind = &nodes[parent_id].kind;
                            let is_def = parent_kind == "module_definition"
                                || parent_kind == "function_definition"
                                || parent_kind == "struct_definition"
                                || parent_kind == "module"
                                || parent_kind == "function"
                                || parent_kind == "struct";
                            let is_name_child = nodes[closed_id].field_name.as_deref()
                                == Some("name")
                                || nodes[closed_id].kind.ends_with("_identifier")
                                || nodes[closed_id].kind == "identifier";
                            if is_def && is_name_child && nodes[parent_id].name.is_none() {
                                if let Some(ref n) = nodes[closed_id].name {
                                    nodes[parent_id].name = Some(n.clone());
                                }
                            }
                        }
                        last_closed = Some(closed_id);
                    } else {
                        return Err(
                            "Malformed S-expression: unexpected ')' with no matching '('"
                                .to_string(),
                        );
                    }
                }
                b'"' => {
                    // String literal
                    i += 1; // skip opening quote
                    let str_start = i;
                    let mut escaped = false;
                    while i < len {
                        if escaped {
                            escaped = false;
                        } else if bytes[i] == b'\\' {
                            escaped = true;
                        } else if bytes[i] == b'"' {
                            break;
                        }
                        i += 1;
                    }
                    if i >= len {
                        return Err("Malformed S-expression: unclosed string literal".to_string());
                    }
                    let val = std::str::from_utf8(&bytes[str_start..i])
                        .map_err(|e| format!("Invalid UTF-8 in string literal: {}", e))?
                        .to_string();
                    i += 1; // skip closing quote

                    if let Some(&curr_id) = stack.last() {
                        nodes[curr_id].text = Some(val.clone());
                        if nodes[curr_id].name.is_none() {
                            nodes[curr_id].name = Some(val.clone());
                        }
                        if let Some(pid) = nodes[curr_id].parent_id {
                            let pkind = &nodes[pid].kind;
                            if (pkind.contains("definition")
                                || pkind == "module"
                                || pkind == "function"
                                || pkind == "struct")
                                && nodes[pid].name.is_none()
                            {
                                nodes[pid].name = Some(val.clone());
                            }
                        }
                    } else if let Some(last_id) = last_closed {
                        nodes[last_id].text = Some(val.clone());
                        if nodes[last_id].name.is_none() {
                            nodes[last_id].name = Some(val.clone());
                        }
                        if let Some(pid) = nodes[last_id].parent_id {
                            if nodes[pid].name.is_none() {
                                nodes[pid].name = Some(val.clone());
                            }
                        }
                    }
                }
                _ => {
                    let word_start = i;
                    while i < len
                        && bytes[i] != b' '
                        && bytes[i] != b'\t'
                        && bytes[i] != b'\r'
                        && bytes[i] != b'\n'
                        && bytes[i] != b'('
                        && bytes[i] != b')'
                    {
                        i += 1;
                    }
                    let word = std::str::from_utf8(&bytes[word_start..i])
                        .map_err(|e| format!("Invalid UTF-8 in token: {}", e))?
                        .trim();

                    if word.ends_with(':') && word.len() > 1 {
                        pending_field = Some(word[..word.len() - 1].to_string());
                    } else if !word.is_empty() {
                        if let Some(&curr_id) = stack.last() {
                            if nodes[curr_id].text.is_none() {
                                nodes[curr_id].text = Some(word.to_string());
                            }
                            if nodes[curr_id].name.is_none()
                                && (nodes[curr_id].kind.contains("identifier")
                                    || nodes[curr_id].kind == "identifier")
                            {
                                nodes[curr_id].name = Some(word.to_string());
                                if let Some(pid) = nodes[curr_id].parent_id {
                                    if nodes[pid].name.is_none() {
                                        nodes[pid].name = Some(word.to_string());
                                    }
                                }
                            }
                        } else if let Some(last_id) = last_closed {
                            if nodes[last_id].name.is_none() {
                                nodes[last_id].name = Some(word.to_string());
                            }
                            if let Some(pid) = nodes[last_id].parent_id {
                                if nodes[pid].name.is_none() {
                                    nodes[pid].name = Some(word.to_string());
                                }
                            }
                        }
                    }
                }
            }
        }

        if !stack.is_empty() {
            return Err(format!(
                "Malformed S-expression: unclosed parenthesis (depth: {})",
                stack.len()
            ));
        }

        Ok(nodes)
    }

    /// Builds CLI arguments for Movy TreeTracer (`movy sui test --trace --disable-dependency-checks`).
    /// Real `movy sui test` does not accept `--branch-inversion-offset`; branch offsets filter traces post-execution.
    pub fn build_treetracer_branch_inversion_args(
        package_path: &Path,
        _branch_offset: u64,
        install_dir: Option<&Path>,
    ) -> Vec<String> {
        let mut args = vec![
            "sui".to_string(),
            "test".to_string(),
            "-l".to_string(),
            package_path.display().to_string(),
            "--trace".to_string(),
            "--disable-dependency-checks".to_string(),
        ];
        if let Some(inst) = install_dir {
            args.push("--install-dir".to_string());
            args.push(inst.display().to_string());
        }
        args
    }

    /// Executes Movy TreeTracer execution (`movy sui test --trace --disable-dependency-checks`).
    pub async fn run_movy_treetracer_concolic(
        package_path: &Path,
        branch_offset: u64,
        install_dir: Option<&Path>,
    ) -> Result<ProcessRunResult, std::io::Error> {
        // PKG-162 R4: direct Movy TreeTracer spawn (`movy sui test --trace
        // --disable-dependency-checks`) - central role chokepoint.
        if let Some(blocked) = Self::movy_role_spawn_block_receipt(MovySubcommand::SuiTest) {
            return Ok(blocked);
        }
        let target_tag: String = package_path
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("pkg")
            .chars()
            .map(|c| if c.is_ascii_alphanumeric() { c } else { '_' })
            .collect();
        let default_install = if Self::path_is_dir_async(Path::new("/dev/shm")).await {
            let dir = PathBuf::from(format!("/dev/shm/movy_ctrl_tmp/test_{}", target_tag));
            let _ = tokio::fs::create_dir_all(&dir).await;
            Some(dir)
        } else {
            None
        };
        let eff_install = install_dir.or(default_install.as_deref());
        let args =
            Self::build_treetracer_branch_inversion_args(package_path, branch_offset, eff_install);
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/movy")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/movy"
        } else {
            "movy"
        };
        let mut cmd = tokio::process::Command::new(bin);
        for &(k, v) in &Self::movy_force_removal_env_pairs() {
            cmd.env(k, v);
        }
        cmd.args(&args).kill_on_drop(true);
        match tokio::time::timeout(std::time::Duration::from_secs(90), cmd.output()).await {
            Ok(Ok(out)) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!(
                    "ToolUnavailable: movy concolic treetracer could not run: {}",
                    e
                ),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: "Timeout: movy treetracer exceeded 90s".to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    fn is_calibration_seed_payload(lower_text: &str) -> bool {
        lower_text.contains("isolated_markets")
            || lower_text.contains("calibration_harness")
            || lower_text.contains("shadow_canary")
    }

    /// Validates that `bytes` parses as a Movy `MoveFuzzInput` JSON payload (`{"sequence":{"inputs":[...],"commands":[...]}}`),
    /// strictly rejecting `fuzz_meta.json`, summary JSONs, `.tree.json`, or arbitrary text files that would cause
    /// `movy sui replay-seed` to panic with exit code `101` (`PKG-78B`).
    pub fn is_valid_movy_fuzz_input_json(bytes: &[u8]) -> bool {
        let Ok(val) = serde_json::from_slice::<serde_json::Value>(bytes) else {
            return false;
        };
        let Some(obj) = val.as_object() else {
            return false;
        };
        let Some(seq) = obj.get("sequence").and_then(|v| v.as_object()) else {
            return false;
        };
        let inputs_ok = seq.get("inputs").is_some_and(|v| v.is_array());
        let Some(commands) = seq.get("commands").and_then(|v| v.as_array()) else {
            return false;
        };
        if !inputs_ok {
            return false;
        }
        for cmd in commands {
            let Some(cmd_obj) = cmd.as_object() else {
                return false;
            };
            let valid_variant = cmd_obj.keys().any(|k| {
                matches!(
                    k.as_str(),
                    "Call"
                        | "TransferObjects"
                        | "SplitCoins"
                        | "MergeCoins"
                        | "Publish"
                        | "MakeMoveVec"
                        | "Upgrade"
                )
            });
            if !valid_variant {
                return false;
            }
        }
        true
    }

    /// Normalizes `movy sui fuzz-one` exit `101` when `fuzz_one.rs:94-121` returned `Err` solely due to a
    /// structured `ExecutionFailure` or `OracleCrash` trace (never masking build/setup/CLI panics, never
    /// promoting to E2/E3, and keeping 0 positive UCB reward on setup/build errors).
    pub fn normalize_movy_fuzz_one_exit_101(mut res: ProcessRunResult) -> ProcessRunResult {
        if res.exit_code != 101 {
            return res;
        }
        let combined_lc = format!("{}\n{}", res.stdout, res.stderr).to_ascii_lowercase();
        let is_setup_or_build_error = combined_lc.contains("unknown package name")
            || combined_lc.contains("failed to build")
            || combined_lc.contains("move.toml")
            || combined_lc.contains("no such file")
            || combined_lc.contains("cannot open")
            || combined_lc.contains("invalididentifier")
            || combined_lc.contains("grpc hydration failed")
            || combined_lc.contains("missing required argument")
            || combined_lc.contains("failed to deserialize");
        if is_setup_or_build_error {
            return res;
        }
        let kind = if combined_lc.contains("oracle crash:") {
            Some("OracleCrash")
        } else if combined_lc.contains("execution failed (status:") {
            Some("ExecutionFailure")
        } else {
            None
        };
        if let Some(diag_kind) = kind {
            res.exit_code = 0;
            res.stdout.push_str(&format!(
                "\n[E1_MOVY_FUZZ_ONE_DIAGNOSTIC] kind={} evidence_tier=E1_TRACE_ONLY promote_e2_e3=false",
                diag_kind
            ));
        }
        res
    }

    pub fn find_compact_replay_seed_for_target(
        snapshot_dir: &Path,
        target_module: &str,
        target_function: &str,
    ) -> Option<PathBuf> {
        let tm = target_module.trim().to_lowercase();
        let tf = target_function.trim().to_lowercase();
        let mut best: Option<(u8, PathBuf)> = None;

        for sub in ["crashes", "seeds", "queue"] {
            let dir = snapshot_dir.join(sub);
            let Ok(entries) = std::fs::read_dir(&dir) else {
                continue;
            };
            let mut candidates: Vec<PathBuf> = entries
                .filter_map(|e| e.ok())
                .map(|e| e.path())
                .filter(|p| {
                    let fname = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
                    let fname_lc = fname.to_ascii_lowercase();
                    !fname.starts_with('.')
                        && !fname_lc.ends_with(".tmp")
                        && !fname_lc.ends_with(".lock")
                        && !fname_lc.ends_with(".json")
                        && !fname_lc.ends_with(".tree.json")
                        && !fname_lc.ends_with(".txt")
                        && !fname_lc.ends_with(".log")
                        && !fname_lc.ends_with(".md")
                        && fname_lc != "fuzz_meta.json"
                        && fname_lc != "args.json"
                        && fname_lc != "movy_internal_graph.json"
                        && !fname_lc.contains("summary")
                        && p.is_file()
                        && std::fs::metadata(p).map(|m| m.len() >= 32).unwrap_or(false)
                })
                .collect();
            candidates.sort();
            for cand in candidates.into_iter().rev().take(128) {
                let Ok(bytes) = std::fs::read(&cand) else {
                    continue;
                };
                // Skip JSON SAT seeds: `movy sui replay-seed` requires binary LibAFL seeds (`movy-replay/src/exec.rs:162`).
                if bytes
                    .iter()
                    .find(|b| !b.is_ascii_whitespace())
                    .is_some_and(|&b| b == b'{' || b == b'[')
                {
                    continue;
                }
                let preview =
                    String::from_utf8_lossy(&bytes[..bytes.len().min(32 * 1024)]).to_lowercase();
                if Self::is_calibration_seed_payload(&preview) {
                    continue;
                }
                let mod_hit = !tm.is_empty() && preview.contains(&tm);
                let fn_hit = !tf.is_empty() && preview.contains(&tf);
                let score = match (mod_hit, fn_hit) {
                    (true, true) => 4u8,
                    (true, false) | (false, true) => 2u8,
                    (false, false) => {
                        if !tm.is_empty() || !tf.is_empty() {
                            0u8
                        } else {
                            1u8
                        }
                    }
                };
                if score == 0 {
                    continue;
                }
                let score = if sub == "crashes" {
                    score.saturating_add(1)
                } else {
                    score
                };
                if score >= 5 {
                    return Some(cand);
                }
                if best.as_ref().map(|(s, _)| score > *s).unwrap_or(true) {
                    best = Some((score, cand));
                }
            }
        }
        best.map(|(_, p)| p)
    }

    pub fn find_compact_replay_seed(snapshot_dir: &Path) -> Option<PathBuf> {
        Self::find_compact_replay_seed_for_target(snapshot_dir, "", "")
    }

    /// Resolves Movy Concolic/TreeTracer CLI arguments and timeout budget (`(args, timeout_secs)`),
    /// matching crash/seed files against `(target_module, target_function)` when provided.
    /// When `fuzz_meta.json` is missing or exceeds `MAX_COMPACT_FUZZ_META_BYTES` (`50 MB`, e.g. 649 MB `cetus_clmm`),
    /// invokes `movy sui replay-seed -s <seed_path> -e <env.bin> --checkpoint <cp> --epoch <ep> --epoch-ms <ms> --trace`
    /// without `-m/--meta` (`G07`), falling back to `fuzz-one` only when `seed_path` or `env.bin` itself is missing.
    pub fn resolve_concolic_invocation_for_target(
        ctx: &ResolvedTargetContext,
        target_module: &str,
        target_function: &str,
    ) -> (Vec<String>, u64) {
        const MAX_COMPACT_FUZZ_META_BYTES: u64 = 50 * 1024 * 1024;

        let effective_cp = Self::effective_live_checkpoint(ctx.checkpoint);
        let (epoch, epoch_ms) = Self::derive_epoch_for_checkpoint(effective_cp);

        if let Some(env_bin) = &ctx.env_bin_path {
            let matched_seed = ctx
                .snapshot_dir
                .as_deref()
                .and_then(|sd| {
                    Self::find_compact_replay_seed_for_target(sd, target_module, target_function)
                })
                .or_else(|| ctx.seed_path.clone());
            if let Some(seed) = matched_seed {
                let seed_ok = seed.is_file()
                    && !seed
                        .extension()
                        .and_then(|e| e.to_str())
                        .is_some_and(|e| e.eq_ignore_ascii_case("json"))
                    && std::fs::read(&seed).ok().is_some_and(|b| {
                        b.len() >= 32
                            && !b
                                .iter()
                                .find(|x| !x.is_ascii_whitespace())
                                .is_some_and(|&x| x == b'{' || x == b'[')
                    });
                if env_bin.is_file() && seed_ok {
                    let meta_ok = ctx
                        .fuzz_meta_path
                        .as_ref()
                        .and_then(|meta| std::fs::metadata(meta).ok())
                        .map(|m| m.len() <= MAX_COMPACT_FUZZ_META_BYTES)
                        .unwrap_or(false);
                    if meta_ok {
                        let meta = ctx.fuzz_meta_path.as_ref().unwrap();
                        return (
                            vec![
                                "sui".to_string(),
                                "replay-seed".to_string(),
                                "-s".to_string(),
                                seed.display().to_string(),
                                "-e".to_string(),
                                env_bin.display().to_string(),
                                "-m".to_string(),
                                meta.display().to_string(),
                                "--trace".to_string(),
                            ],
                            90,
                        );
                    } else {
                        return (
                            vec![
                                "sui".to_string(),
                                "replay-seed".to_string(),
                                "-s".to_string(),
                                seed.display().to_string(),
                                "-e".to_string(),
                                env_bin.display().to_string(),
                                "--checkpoint".to_string(),
                                effective_cp.to_string(),
                                "--epoch".to_string(),
                                epoch.to_string(),
                                "--epoch-ms".to_string(),
                                epoch_ms.to_string(),
                                "--trace".to_string(),
                            ],
                            90,
                        );
                    }
                }
            }
        }

        let is_isolated = std::env::var("SHADOW_ISOLATED").ok().is_some_and(|v| {
            matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes")
        });
        let target_lc = ctx.target_name.to_lowercase();
        let ordered_dirs: Vec<String> = if is_isolated {
            Vec::new()
        } else {
            Self::resolve_compact_snapshot_dirs()
                .into_iter()
                .filter(|d| !target_lc.is_empty() && d.to_lowercase().contains(&target_lc))
                .collect()
        };

        for dir_str in ordered_dirs {
            let dir = Path::new(&dir_str);
            let env_bin = dir.join("env.bin");
            let meta = dir.join("fuzz_meta.json");
            let meta_ok = meta.is_file()
                && std::fs::metadata(&meta)
                    .map(|m| m.len() <= MAX_COMPACT_FUZZ_META_BYTES)
                    .unwrap_or(false);
            if env_bin.is_file() {
                if let Some(seed) =
                    Self::find_compact_replay_seed_for_target(dir, target_module, target_function)
                {
                    if meta_ok {
                        return (
                            vec![
                                "sui".to_string(),
                                "replay-seed".to_string(),
                                "-s".to_string(),
                                seed.display().to_string(),
                                "-e".to_string(),
                                env_bin.display().to_string(),
                                "-m".to_string(),
                                meta.display().to_string(),
                                "--trace".to_string(),
                            ],
                            90,
                        );
                    } else {
                        return (
                            vec![
                                "sui".to_string(),
                                "replay-seed".to_string(),
                                "-s".to_string(),
                                seed.display().to_string(),
                                "-e".to_string(),
                                env_bin.display().to_string(),
                                "--checkpoint".to_string(),
                                effective_cp.to_string(),
                                "--epoch".to_string(),
                                epoch.to_string(),
                                "--epoch-ms".to_string(),
                                epoch_ms.to_string(),
                                "--trace".to_string(),
                            ],
                            90,
                        );
                    }
                }
            }
        }

        let install_dir =
            Self::effective_worker_shm_base().join(format!("concolic_install_{}", ctx.target_name));
        let effective_pkg = Self::resolve_move_package_root_with_manifest(&ctx.package_path)
            .unwrap_or_else(|| ctx.package_path.clone());
        let raw_priv_funcs = Self::load_and_stage_movy_ipc_privilege_functions_with_hint(
            &ctx.target_name,
            &install_dir,
            Some(&effective_pkg),
        );
        let (raw_include_functions, history_addresses) =
            Self::load_movy_ipc_leontief_scope(&ctx.target_name);
        let onchain_packages =
            Self::resolve_target_onchain_packages(&ctx.target_name, &history_addresses);
        let onchain_scoped = !onchain_packages.is_empty();
        let priv_funcs = if onchain_scoped {
            Self::filter_named_package_selectors_for_onchain(raw_priv_funcs)
        } else {
            raw_priv_funcs
        };
        let include_functions = if onchain_scoped {
            Self::filter_named_package_selectors_for_onchain(raw_include_functions)
        } else {
            raw_include_functions
        };
        let effective_histories = if history_addresses.is_empty() && onchain_scoped {
            onchain_packages.clone()
        } else {
            history_addresses
        };
        let gate_a_objects = Self::load_gate_a_validated_object_ids(&ctx.target_name);
        let opts = MovyExecutionOptions {
            rpc_endpoint: Some(ctx.parallax_rpc.clone()),
            checkpoint: Some(effective_cp),
            epoch: Some(epoch),
            epoch_ms: Some(epoch_ms),
            install_dir: Some(install_dir),
            extra_sources: Self::resolve_extra_oracle_sources_for_target(&ctx.target_name, None),
            privilege_functions: priv_funcs,
            include_functions,
            onchain_packages,
            history_addresses: effective_histories,
            object_addresses: gate_a_objects,
            disable_dependency_checks: true,
            graphql_deployment: !Self::is_local_movy_rpc(&ctx.parallax_rpc),
            ..Default::default()
        };
        let fuzz_one_args =
            Self::build_movy_cmd_args(MovySubcommand::SuiFuzzOne, &effective_pkg, &opts)
                .unwrap_or_else(|_| {
                    vec![
                        "sui".to_string(),
                        "fuzz-one".to_string(),
                        "-r".to_string(),
                        ctx.parallax_rpc.clone(),
                        "--checkpoint".to_string(),
                        effective_cp.to_string(),
                        "--epoch".to_string(),
                        epoch.to_string(),
                        "--epoch-ms".to_string(),
                        epoch_ms.to_string(),
                        "-l".to_string(),
                        effective_pkg.display().to_string(),
                        "--trace".to_string(),
                        "--disable-dependency-checks".to_string(),
                    ]
                });
        (fuzz_one_args, 90)
    }

    pub fn resolve_concolic_invocation(ctx: &ResolvedTargetContext) -> (Vec<String>, u64) {
        Self::resolve_concolic_invocation_for_target(ctx, "", "")
    }

    /// Executes Movy Concolic/TreeTracer using target-matched compact `output_latest/{env.bin,fuzz_meta.json}` + seed
    /// (`movy sui replay-seed --trace`), bypassing oversized (`> 50 MB`) snapshots, else runs
    /// `movy sui fuzz-one -r <PARALLAX_RPC> --checkpoint <CP> --trace --disable-dependency-checks`.
    pub async fn run_movy_concolic_with_context(
        ctx: &ResolvedTargetContext,
    ) -> Result<ProcessRunResult, std::io::Error> {
        Self::run_movy_concolic_for_target(ctx, "", "").await
    }

    pub async fn run_movy_concolic_for_target(
        ctx: &ResolvedTargetContext,
        target_module: &str,
        target_function: &str,
    ) -> Result<ProcessRunResult, std::io::Error> {
        Self::run_movy_concolic_for_target_bounded(ctx, target_module, target_function, None).await
    }

    pub async fn run_movy_concolic_for_target_bounded(
        ctx: &ResolvedTargetContext,
        target_module: &str,
        target_function: &str,
        fallback_timeout_cap_secs: Option<u64>,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let bin = if tokio::fs::try_exists("/usr/local/bin/movy")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/movy"
        } else {
            "movy"
        };
        let ctx_owned = ctx.clone();
        let mod_owned = target_module.to_string();
        let fn_owned = target_function.to_string();
        let (args, default_timeout_secs) = tokio::task::spawn_blocking(move || {
            Self::resolve_concolic_invocation_for_target(&ctx_owned, &mod_owned, &fn_owned)
        })
        .await
        .map_err(|e| std::io::Error::other(e.to_string()))?;
        let is_replay_seed = args.get(1).map(|s| s.as_str()) == Some("replay-seed");
        // PKG-162 R4: this runner spawns `movy` directly (replay-seed or the fuzz-one
        // concolic fallback) - the central Role x Subcommand chokepoint applies with the
        // ACTUAL resolved subcommand, never a guessed one.
        let concolic_spawn_subcommand = if is_replay_seed {
            MovySubcommand::SuiReplaySeed
        } else {
            MovySubcommand::SuiFuzzOne
        };
        if let Some(blocked) = Self::movy_role_spawn_block_receipt(concolic_spawn_subcommand) {
            return Ok(blocked);
        }
        let timeout_secs = if !is_replay_seed {
            fallback_timeout_cap_secs
                .map(|cap| default_timeout_secs.min(cap).max(1))
                .unwrap_or(default_timeout_secs)
        } else {
            default_timeout_secs
        };

        let mut cmd = tokio::process::Command::new(bin);
        for &(k, v) in &Self::movy_force_removal_env_pairs() {
            cmd.env(k, v);
        }
        cmd.args(&args).kill_on_drop(true);
        match tokio::time::timeout(std::time::Duration::from_secs(timeout_secs), cmd.output()).await
        {
            Ok(Ok(out)) => {
                let raw_res = ProcessRunResult {
                    exit_code: out.status.code().unwrap_or(-1),
                    stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                    stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                    duration_ms: start.elapsed().as_millis() as u64,
                };
                if is_replay_seed {
                    Ok(raw_res)
                } else {
                    Ok(Self::normalize_movy_fuzz_one_exit_101(raw_res))
                }
            }
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: movy concolic could not run: {}", e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: format!("Timeout: movy concolic exceeded {}s", timeout_secs),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    /// A scanner returning `files=0` did not analyze an existing Move source.
    pub fn fail_closed_zero_file_move_scan(
        result: &mut ProcessRunResult,
        source_files_present: bool,
    ) {
        if result.exit_code == 0
            && source_files_present
            && result.stdout.split_whitespace().any(|token| {
                token.trim_matches(|c: char| !c.is_ascii_alphanumeric() && c != '=') == "files=0"
            })
        {
            result.exit_code = 2;
            result.stderr.push_str(
                "\nNoMoveSourcesScanned: scanner reported files=0 despite existing .move sources",
            );
        }
    }

    /// Executes MoveScanner 12 canonical security templates (`CAP-01..TIME-12`) on a Move package.
    pub async fn run_movescanner_cli(
        package_path: &Path,
        template_id: Option<&str>,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let pkg = if package_path.is_file() {
            package_path.parent().unwrap_or(package_path)
        } else {
            package_path
        };
        let source_files_present = !Self::discover_move_source_files(pkg).is_empty();

        let tmpl = template_id.unwrap_or("CAP-01..TIME-12");
        let dynamic_bin = Self::join_shadow_root(&Self::resolve_shadow_bin_root(), "move-scanner");
        let resolved_bin = crate::storage_router::resolve_bin_dir().join("move-scanner");
        let resolved_bin_str = resolved_bin.to_string_lossy();
        let data_root_dir = crate::storage_router::resolve_data_root();
        let data_parent = data_root_dir.parent().unwrap_or(&data_root_dir);
        let dynamic_script =
            Self::join_shadow_root(&Self::resolve_shadow_data_root(), "run_fast_movescanner.py");
        let parent_script = data_parent.join("run_fast_movescanner.py");
        let parent_script_str = parent_script.to_string_lossy();
        let py_bin = crate::storage_router::resolve_sqlite_python_bin();
        let bin_candidates = [
            dynamic_bin.as_str(),
            resolved_bin_str.as_ref(),
            "/usr/local/bin/move-scanner",
        ];

        let mut chosen_bin: Option<String> = None;
        for cand in bin_candidates {
            if tokio::fs::try_exists(cand).await.unwrap_or(false) {
                chosen_bin = Some(cand.to_string());
                break;
            }
        }
        if chosen_bin.is_none()
            && tokio::process::Command::new("move-scanner")
                .arg("--help")
                .kill_on_drop(true)
                .output()
                .await
                .is_ok()
        {
            chosen_bin = Some("move-scanner".to_string());
        }

        let fut = async {
            if let Some(ref bin) = chosen_bin {
                let out_file = std::env::temp_dir().join(format!(
                    "shadow_move_scanner_{}_{}.json",
                    std::process::id(),
                    start.elapsed().as_nanos()
                ));
                let ms_args = Self::build_move_scanner_native_args(&pkg, Some(&out_file));
                let _ = tmpl;
                let det_out = tokio::process::Command::new(bin)
                    .args(&ms_args)
                    .kill_on_drop(true)
                    .output()
                    .await;
                if det_out.is_ok() {
                    let ir_dir = Self::resolve_move_scanner_ir_dir(&pkg);
                    let _ = tokio::fs::create_dir_all(&ir_dir).await;
                    for ir in Self::MOVE_SCANNER_IR_TYPES {
                        let ir_out = ir_dir.join(format!("{}.json", ir));
                        let ir_args =
                            Self::build_move_scanner_ir_printer_args(&pkg, ir, Some(&ir_out));
                        let _ = tokio::time::timeout(
                            std::time::Duration::from_secs(10),
                            tokio::process::Command::new(bin)
                                .args(&ir_args)
                                .current_dir(&ir_dir)
                                .kill_on_drop(true)
                                .output(),
                        )
                        .await;
                    }
                }
                det_out
            } else if tokio::fs::try_exists(&dynamic_script)
                .await
                .unwrap_or(false)
            {
                tokio::process::Command::new(&py_bin)
                    .args([
                        &dynamic_script,
                        "--package",
                        &pkg.display().to_string(),
                        "--templates",
                        tmpl,
                    ])
                    .kill_on_drop(true)
                    .output()
                    .await
            } else if tokio::fs::try_exists(parent_script_str.as_ref())
                .await
                .unwrap_or(false)
            {
                tokio::process::Command::new(&py_bin)
                    .args([
                        parent_script_str.as_ref(),
                        "--package",
                        &pkg.display().to_string(),
                        "--templates",
                        tmpl,
                    ])
                    .kill_on_drop(true)
                    .output()
                    .await
            } else {
                let out_file = std::env::temp_dir().join(format!(
                    "shadow_move_scanner_{}_{}.json",
                    std::process::id(),
                    start.elapsed().as_nanos()
                ));
                let ms_args = Self::build_move_scanner_native_args(&pkg, Some(&out_file));
                let _ = tmpl;
                tokio::process::Command::new("move-scanner")
                    .args(&ms_args)
                    .kill_on_drop(true)
                    .output()
                    .await
            }
        };

        match tokio::time::timeout(std::time::Duration::from_secs(60), fut).await {
            Ok(Ok(out)) => {
                let mut result = ProcessRunResult {
                    exit_code: out.status.code().unwrap_or(-1),
                    stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                    stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                    duration_ms: start.elapsed().as_millis() as u64,
                };
                Self::fail_closed_zero_file_move_scan(&mut result, source_files_present);
                Ok(result)
            }
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: move-scanner could not run: {}", e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: "Timeout: move-scanner exceeded 60s".to_string(),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        }
    }

    /// Supported `move-scanner printer -i <IR_TYPE>` modes.
    pub const MOVE_SCANNER_IR_TYPES: [&'static str; 6] = ["cfg", "du", "cg", "fs", "sb", "cm"];

    /// Resolves `<SHADOW_DATA_ROOT>/movescanner_ir/<target>/` for MoveScanner 6-IR artifacts.
    pub fn resolve_move_scanner_ir_dir(pkg: &Path) -> PathBuf {
        let target_slug = pkg
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("target")
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
                    c
                } else {
                    '_'
                }
            })
            .collect::<String>();
        let data_root = Self::resolve_shadow_data_root();
        PathBuf::from(Self::join_shadow_root(
            &data_root,
            &format!("movescanner_ir/{}", target_slug),
        ))
    }

    /// Builds valid CLI arguments for native `/usr/local/bin/move-scanner` `printer -i <ir_type>`.
    /// Supports `{cfg,du,cg,fs,sb,cm}` and uses `--skip-build` when `<pkg>/bytecode_modules` exists.
    pub fn build_move_scanner_ir_printer_args(
        pkg: &Path,
        ir_type: &str,
        out_file: Option<&Path>,
    ) -> Vec<String> {
        let bc_dir = pkg.join("bytecode_modules");
        let (scan_path, skip_build) = if bc_dir.is_dir() {
            (bc_dir, true)
        } else {
            (pkg.to_path_buf(), false)
        };
        let normalized_ir = if Self::MOVE_SCANNER_IR_TYPES.contains(&ir_type) {
            ir_type
        } else {
            "cfg"
        };
        let mut args = vec!["--path".to_string(), scan_path.display().to_string()];
        if skip_build {
            args.push("--skip-build".to_string());
        }
        if let Some(out) = out_file {
            args.push("-o".to_string());
            args.push(out.display().to_string());
        }
        args.push("printer".to_string());
        args.push("-i".to_string());
        args.push(normalized_ir.to_string());
        args
    }

    /// Builds valid CLI arguments for native `/usr/local/bin/move-scanner`.
    /// When `<pkg>/bytecode_modules` exists, targets it with `--skip-build` so Move v7 /
    /// on-chain packages never fail trying to recompile.
    pub fn build_move_scanner_native_args(pkg: &Path, out_file: Option<&Path>) -> Vec<String> {
        let bc_dir = pkg.join("bytecode_modules");
        let (scan_path, skip_build) = if bc_dir.is_dir() {
            (bc_dir, true)
        } else {
            (pkg.to_path_buf(), false)
        };
        let mut args = vec!["--path".to_string(), scan_path.display().to_string()];
        if skip_build {
            args.push("--skip-build".to_string());
        }
        if let Some(out) = out_file {
            args.push("-o".to_string());
            args.push(out.display().to_string());
        }
        args.push("detector".to_string());
        args
    }

    /// Resolves `<SHADOW_DATA_ROOT>/skry_facts/<target>/` for Skry Datalog fact & capability graph dumps.
    pub fn resolve_skry_facts_target_dir(target_path: &Path) -> PathBuf {
        let target_slug = target_path
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("target")
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
                    c
                } else {
                    '_'
                }
            })
            .collect::<String>();
        let data_root = Self::resolve_shadow_data_root();
        PathBuf::from(Self::join_shadow_root(
            &data_root,
            &format!("skry_facts/{}", target_slug),
        ))
    }

    /// Scans a Skry `rules/` directory for `[LLM]` rule markers and extracts rule names for `--suppress-rule`.
    pub fn discover_skry_llm_rule_names(rules_dir: &Path) -> Vec<String> {
        let Ok(entries) = std::fs::read_dir(rules_dir) else {
            return Vec::new();
        };
        let mut names = Vec::new();
        for entry in entries.flatten() {
            let path = entry.path();
            if !path.is_file() {
                continue;
            }
            let Ok(content) = std::fs::read_to_string(&path) else {
                continue;
            };
            if !content.contains("[LLM]") {
                continue;
            }
            let mut matched_in_file = false;
            for line in content.lines() {
                let trimmed = line.trim();
                if trimmed.contains("[LLM]") {
                    // Extract quoted or `name: ...` / `defrule ...` rule name if present on same line
                    if let Some(after_quote) = trimmed.split('"').nth(1) {
                        if !after_quote.trim().is_empty() {
                            names.push(after_quote.trim().to_string());
                            matched_in_file = true;
                        }
                    }
                }
            }
            if !matched_in_file {
                if let Some(stem) = path.file_stem().and_then(|s| s.to_str()) {
                    let clean = stem.trim();
                    if !clean.is_empty() {
                        names.push(clean.to_string());
                    }
                }
            }
        }
        names.sort();
        names.dedup();
        names
    }

    /// Builds CLI arguments for `/usr/local/bin/skry` wrapper (`[input_path]`, NEVER `"analyze"`).
    pub fn build_skry_wrapper_args(
        abs_target: &Path,
        run_dir: &Path,
        facts_dir: &Path,
        cap_dir: &Path,
        edge_filter: Option<&str>,
    ) -> Vec<String> {
        let mut w_args = vec![];
        let rules_dir_opt = std::env::var("SHADOW_SKRY_RULES_DIR")
            .ok()
            .filter(|p| Path::new(p).is_dir())
            .or_else(|| {
                Path::new("/opt/shadow/tools/skry/rules")
                    .is_dir()
                    .then(|| "/opt/shadow/tools/skry/rules".to_string())
            });
        if let Some(ref rules_dir) = rules_dir_opt {
            w_args.push("-r".to_string());
            w_args.push(rules_dir.clone());
            for llm_rule in Self::discover_skry_llm_rule_names(Path::new(rules_dir)) {
                w_args.push("--suppress-rule".to_string());
                w_args.push(llm_rule);
            }
        }
        w_args.extend([
            abs_target.display().to_string(),
            "-o".to_string(),
            "json".to_string(),
            "-O".to_string(),
            run_dir.display().to_string(),
            "--skip-tests".to_string(),
            "--dump-facts".to_string(),
            facts_dir.display().to_string(),
            "--dump-cap-graph".to_string(),
            cap_dir.display().to_string(),
        ]);
        if let Some(rule) = edge_filter {
            w_args.push("--rule".to_string());
            w_args.push(rule.to_string());
        }
        w_args
    }

    /// Executes Skry Datalog CPG fact & capability graph extraction in deterministic non-LLM mode (`SKRY_NO_LLM=1`).
    pub async fn run_skry_datalog_cpg(
        source_file: &Path,
        edge_filter: Option<&str>,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let pkg_or_file = source_file.to_path_buf();
        if !tokio::fs::try_exists(&pkg_or_file).await.unwrap_or(false) {
            return Ok(ProcessRunResult {
                exit_code: 2,
                stdout: String::new(),
                stderr: format!(
                    "NoMoveSourcesFound: path does not exist: {}",
                    source_file.display()
                ),
                duration_ms: start.elapsed().as_millis() as u64,
            });
        }

        // Absolutize target path BEFORE switching `current_dir` to isolated `run_dir` under `/dev/shm`.
        let pkg_for_abs = pkg_or_file.clone();
        let abs_target = tokio::task::spawn_blocking(move || {
            std::fs::canonicalize(&pkg_for_abs).unwrap_or_else(|_| {
                if pkg_for_abs.is_absolute() {
                    pkg_for_abs
                } else {
                    std::env::current_dir()
                        .map(|d| d.join(&pkg_for_abs))
                        .unwrap_or(pkg_for_abs)
                }
            })
        })
        .await
        .unwrap_or_else(|_| pkg_or_file.clone());

        // The legacy shared paths may contain facts from another invocation.
        let output_root = if Self::path_is_dir_async(Path::new("/dev/shm")).await {
            PathBuf::from("/dev/shm")
        } else {
            std::env::temp_dir()
        };
        let root_for_dir = output_root.clone();
        let run_dir =
            match tokio::task::spawn_blocking(move || Self::create_skry_run_dir(&root_for_dir))
                .await
                .map_err(|e| std::io::Error::other(e.to_string()))?
            {
                Ok(path) => path,
                Err(e) => {
                    return Ok(ProcessRunResult {
                        exit_code: 127,
                        stdout: String::new(),
                        stderr: format!("ToolUnavailable: skry output isolation failed: {}", e),
                        duration_ms: start.elapsed().as_millis() as u64,
                    })
                }
            };
        let persistent_target_dir = Self::resolve_skry_facts_target_dir(&abs_target);
        let (facts_dir, cap_dir) = if tokio::fs::create_dir_all(&persistent_target_dir)
            .await
            .is_ok()
        {
            (
                persistent_target_dir.join("facts"),
                persistent_target_dir.join("cap_graph"),
            )
        } else {
            (run_dir.join("facts"), run_dir.join("cap_graph"))
        };

        let (skry_src_opt, skry_bin_opt) = tokio::task::spawn_blocking(|| {
            (Self::resolve_skry_src_root(), Self::resolve_skry_binary())
        })
        .await
        .unwrap_or((None, None));

        let wrapper_unavailable = skry_bin_opt.is_some()
            && !skry_bin_opt
                .as_deref()
                .is_some_and(|bin| Self::skry_wrapper_interpreter_available(Path::new(bin)));
        let (program, args, pythonpath_opt, used_wrapper_bin): (
            String,
            Vec<String>,
            Option<String>,
            bool,
        ) = if let Some(ref wrapper_bin) =
            skry_bin_opt.filter(|bin| Self::skry_wrapper_interpreter_available(Path::new(bin)))
        {
            // Prefer the installed `/usr/local/bin/skry` wrapper (`#15`): auto-injects `-r "$SKRY_ROOT/rules" --skip-tests`,
            // suppresses the 8 `[LLM]` rules when `SKRY_NO_LLM=1`, and writes `OUT-<pkg>.json` + `.facts.md`.
            // Note: `skry` takes `[input_path]` directly (NO `analyze` subcommand).
            let w_args = Self::build_skry_wrapper_args(
                &abs_target,
                &run_dir,
                &facts_dir,
                &cap_dir,
                edge_filter,
            );
            (wrapper_bin.clone(), w_args, None, true)
        } else if let Some(ref skry_root) = skry_src_opt {
            let root_clone = skry_root.clone();
            let py_bin =
                tokio::task::spawn_blocking(move || Self::resolve_skry_python_bin(&root_clone))
                    .await
                    .unwrap_or_else(|_| Self::resolve_knowdit_python_bin());
            let mut full_args =
                Self::build_skry_full_facts_args(&abs_target, &facts_dir, &cap_dir, edge_filter);
            // Insert `-o json -O <run_dir>` before the trailing target path for structured output
            let insert_pos = full_args.len().saturating_sub(1);
            full_args.splice(
                insert_pos..insert_pos,
                [
                    "-o".to_string(),
                    "json".to_string(),
                    "-O".to_string(),
                    run_dir.display().to_string(),
                ],
            );
            let pypath = Self::join_shadow_root(&skry_root.display().to_string(), "src");
            (py_bin, full_args, Some(pypath), false)
        } else {
            return Ok(ProcessRunResult {
                    exit_code: 127,
                    stdout: String::new(),
                    stderr: format!(
                        "ToolUnavailable: skry binary/source unavailable (wrapper_dependency_missing={}, checked SHADOW_SKRY_BIN, /usr/local/bin/skry, SHADOW_SKRY_SRC, /srv/shadow/ref/upstream_frameworks/skry)\nSKRY_RUN_DIR={}",
                        wrapper_unavailable,
                        run_dir.display()
                    ),
                    duration_ms: start.elapsed().as_millis() as u64,
                });
        };

        let skry_timeout_secs = std::env::var("SHADOW_SKRY_TIMEOUT_SECS")
            .ok()
            .and_then(|v| v.trim().parse::<u64>().ok())
            .filter(|&s| s >= 10)
            .unwrap_or(120);

        let mut cmd = tokio::process::Command::new(&program);
        cmd.args(&args)
            .env("SKRY_NO_LLM", "1")
            .env("SKRY_SKIP_LLM", "1")
            .env("SKRY_LLM_MODE", "manual")
            .stdin(std::process::Stdio::null())
            .kill_on_drop(true)
            .current_dir(&run_dir);
        if let Some(ref pypath) = pythonpath_opt {
            cmd.env("PYTHONPATH", pypath);
        }

        let result = match tokio::time::timeout(
            std::time::Duration::from_secs(skry_timeout_secs),
            cmd.output(),
        )
        .await
        {
            Ok(Ok(out)) => {
                let mut raw_code = out.status.code().unwrap_or(-1);
                let mut stdout = String::from_utf8_lossy(&out.stdout).to_string();
                let mut stderr = String::from_utf8_lossy(&out.stderr).to_string();

                // Fallback when a native/wrapper `skry` binary rejects `--dump-facts`:
                // retry once with `skry <target> -o json` (still non-interactive with null stdin).
                let combined_lc = format!("{}\n{}", stdout, stderr).to_ascii_lowercase();
                if used_wrapper_bin
                    && raw_code != 0
                    && (combined_lc.contains("unrecognized arguments")
                        || combined_lc.contains("unexpected argument")
                        || combined_lc.contains("no rule files found"))
                {
                    let mut retry_cmd = tokio::process::Command::new(&program);
                    let mut retry_args = Vec::new();
                    if Path::new("/opt/shadow/tools/skry/rules").is_dir() {
                        retry_args.push("-r".to_string());
                        retry_args.push("/opt/shadow/tools/skry/rules".to_string());
                    }
                    retry_args.extend([
                        abs_target.display().to_string(),
                        "-o".to_string(),
                        "json".to_string(),
                    ]);
                    retry_cmd
                        .args(&retry_args)
                        .env("SKRY_NO_LLM", "1")
                        .env("SKRY_SKIP_LLM", "1")
                        .env("SKRY_LLM_MODE", "manual")
                        .stdin(std::process::Stdio::null())
                        .kill_on_drop(true)
                        .current_dir(&run_dir);
                    match tokio::time::timeout(
                        std::time::Duration::from_secs(30),
                        retry_cmd.output(),
                    )
                    .await
                    {
                        Ok(Ok(retry_out)) => {
                            raw_code = retry_out.status.code().unwrap_or(-1);
                            stdout = String::from_utf8_lossy(&retry_out.stdout).to_string();
                            stderr = String::from_utf8_lossy(&retry_out.stderr).to_string();
                        }
                        Ok(Err(e)) => {
                            raw_code = 127;
                            stdout.clear();
                            stderr =
                                format!("ToolUnavailable: skry wrapper retry could not run: {e}");
                        }
                        Err(_) => {
                            raw_code = 124;
                            stdout.clear();
                            stderr = "Timeout: skry wrapper retry exceeded 30s".to_string();
                        }
                    }
                }

                // If the installed wrapper cannot provide facts, use the resolved real
                // Python source tree instead of returning an uncontrolled argparse exit 2.
                let retry_combined_lc = format!("{}\n{}", stdout, stderr).to_ascii_lowercase();
                if used_wrapper_bin
                    && raw_code != 0
                    && raw_code != 124
                    && (raw_code == 2
                        || retry_combined_lc.contains("unrecognized arguments")
                        || retry_combined_lc.contains("unexpected argument")
                        || retry_combined_lc.contains("no rule files found"))
                {
                    if let Some(ref skry_root) = skry_src_opt {
                        let root_clone = skry_root.clone();
                        let py_bin = tokio::task::spawn_blocking(move || {
                            Self::resolve_skry_python_bin(&root_clone)
                        })
                        .await
                        .unwrap_or_else(|_| Self::resolve_knowdit_python_bin());
                        let mut source_args = Self::build_skry_full_facts_args(
                            &abs_target,
                            &facts_dir,
                            &cap_dir,
                            edge_filter,
                        );
                        let insert_pos = source_args.len().saturating_sub(1);
                        source_args.splice(
                            insert_pos..insert_pos,
                            [
                                "-o".to_string(),
                                "json".to_string(),
                                "-O".to_string(),
                                run_dir.display().to_string(),
                            ],
                        );
                        let pypath =
                            Self::join_shadow_root(&skry_root.display().to_string(), "src");
                        let mut source_cmd = tokio::process::Command::new(py_bin);
                        source_cmd
                            .args(&source_args)
                            .env("SKRY_NO_LLM", "1")
                            .env("SKRY_SKIP_LLM", "1")
                            .env("SKRY_LLM_MODE", "manual")
                            .env("PYTHONPATH", pypath)
                            .stdin(std::process::Stdio::null())
                            .kill_on_drop(true)
                            .current_dir(skry_root);
                        match tokio::time::timeout(
                            std::time::Duration::from_secs(skry_timeout_secs),
                            source_cmd.output(),
                        )
                        .await
                        {
                            Ok(Ok(source_out)) => {
                                raw_code = source_out.status.code().unwrap_or(-1);
                                stdout = String::from_utf8_lossy(&source_out.stdout).to_string();
                                stderr = format!(
                                    "[SKRY_PYTHON_SOURCE_FALLBACK]\n{}",
                                    String::from_utf8_lossy(&source_out.stderr)
                                );
                            }
                            Ok(Err(e)) => {
                                raw_code = 127;
                                stdout.clear();
                                stderr = format!(
                                    "ToolUnavailable: skry Python fallback could not run: {e}"
                                );
                            }
                            Err(_) => {
                                raw_code = 124;
                                stdout.clear();
                                stderr = format!(
                                    "Timeout: skry Python fallback exceeded {}s",
                                    skry_timeout_secs
                                );
                            }
                        }
                    }
                }

                let facts_owned = facts_dir.clone();
                let stdout_owned = stdout.clone();
                let stderr_owned = stderr.clone();
                let normalized_code = tokio::task::spawn_blocking(move || {
                    Self::classify_skry_exit_with_stdout(
                        raw_code,
                        &facts_owned,
                        &stdout_owned,
                        &stderr_owned,
                    )
                })
                .await
                .unwrap_or(raw_code);
                Ok(ProcessRunResult {
                    exit_code: normalized_code,
                    stdout,
                    stderr,
                    duration_ms: start.elapsed().as_millis() as u64,
                })
            }
            Ok(Err(e)) => Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: skry datalog could not run: {}", e),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
            Err(_) => Ok(ProcessRunResult {
                exit_code: 124,
                stdout: String::new(),
                stderr: format!("Timeout parsing {} with skry", pkg_or_file.display()),
                duration_ms: start.elapsed().as_millis() as u64,
            }),
        };
        // Keep the run location in stderr metadata; outputs remain isolated for
        // consumers while a separate bounded-retention policy is designed.
        let result = result.map(|mut run| {
            run.stderr
                .push_str(&format!("\nSKRY_RUN_DIR={}", run_dir.display()));
            run
        });
        result
    }

    fn cleanup_old_skry_run_dirs(root: &Path) {
        let Ok(entries) = std::fs::read_dir(root) else {
            return;
        };
        let mut skry_dirs: Vec<PathBuf> = Vec::new();
        for entry in entries.flatten() {
            let path = entry.path();
            if path.is_dir() {
                if let Some(name) = path.file_name().and_then(|n| n.to_str()) {
                    if name.starts_with("shadow_skry_") {
                        skry_dirs.push(path);
                    }
                }
            }
        }
        if skry_dirs.len() > 10 {
            skry_dirs.sort_by_key(|p| {
                std::fs::metadata(p)
                    .and_then(|m| m.modified())
                    .unwrap_or(std::time::SystemTime::UNIX_EPOCH)
            });
            let remove_count = skry_dirs.len().saturating_sub(10);
            for p in skry_dirs.into_iter().take(remove_count) {
                let _ = std::fs::remove_dir_all(p);
            }
        }
    }

    fn create_skry_run_dir(root: &Path) -> std::io::Result<PathBuf> {
        Self::cleanup_old_skry_run_dirs(root);
        use std::sync::atomic::{AtomicU64, Ordering};
        static NEXT_RUN: AtomicU64 = AtomicU64::new(0);
        for _ in 0..16 {
            let candidate = root.join(format!(
                "shadow_skry_{}_{}_{}",
                std::process::id(),
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap_or_default()
                    .as_nanos(),
                NEXT_RUN.fetch_add(1, Ordering::Relaxed),
            ));
            match std::fs::create_dir(&candidate) {
                Ok(()) => {
                    if let Err(e) = std::fs::create_dir(candidate.join("facts"))
                        .and_then(|_| std::fs::create_dir(candidate.join("cap_graph")))
                    {
                        // A just-created root is private; avoid removing any path after
                        // an unexpected replacement with a symlink/junction.
                        if std::fs::symlink_metadata(&candidate)
                            .map(|m| m.file_type().is_dir())
                            .unwrap_or(false)
                        {
                            let _ = std::fs::remove_dir_all(&candidate);
                        }
                        return Err(e);
                    }
                    return Ok(candidate);
                }
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e),
            }
        }
        Err(std::io::Error::new(
            std::io::ErrorKind::AlreadyExists,
            "could not isolate Skry outputs",
        ))
    }

    fn skry_json_has_violations(stdout: &str) -> bool {
        let Some(start) = stdout.find('{') else {
            return false;
        };
        serde_json::from_str::<serde_json::Value>(&stdout[start..])
            .ok()
            .map(|v| {
                let has_arr = v
                    .get("violations")
                    .and_then(|a| a.as_array())
                    .map(|a| !a.is_empty())
                    .unwrap_or(false);
                let has_total = v
                    .get("total")
                    .and_then(|t| t.as_u64())
                    .map(|n| n > 0)
                    .unwrap_or(false);
                has_arr || has_total
            })
            .unwrap_or(false)
    }

    fn skry_out_json_dir_has_violations(facts_dir: &Path) -> bool {
        let Some(run_dir) = facts_dir.parent() else {
            return false;
        };
        std::fs::read_dir(run_dir)
            .ok()
            .into_iter()
            .flatten()
            .filter_map(Result::ok)
            .any(|entry| {
                let fname = entry.file_name().to_string_lossy().to_string();
                if !fname.starts_with("OUT-") || !fname.ends_with(".json") {
                    return false;
                }
                std::fs::read_to_string(entry.path())
                    .map(|txt| Self::skry_json_has_violations(&txt))
                    .unwrap_or(false)
            })
    }

    /// Returns `true` when Skry stdout/stderr reports concrete rule violations
    /// (e.g. `Found 21 violation(s)`, `Found 1 violation`, `rule violation`, `rules violated`,
    /// or JSON `{"violations": [...]}`) without Python/runtime crash markers (`F-53`).
    pub fn skry_output_has_rule_violations(stdout: &str, stderr: &str) -> bool {
        let lower_stderr = stderr.to_ascii_lowercase();
        let lower_stdout = stdout.to_ascii_lowercase();
        let has_runtime_error = [
            "traceback",
            "exception",
            "fatal",
            "runtime error",
            "failed to",
            "error:",
        ]
        .iter()
        .any(|marker| {
            lower_stderr.contains(marker)
                || lower_stdout.contains("traceback (most recent call last)")
        });
        if has_runtime_error {
            return false;
        }
        let has_found_nonzero_violation = |text: &str| -> bool {
            let mut rest = text;
            while let Some(idx) = rest.find("found ") {
                let after = &rest[idx + "found ".len()..];
                let trimmed = after.trim_start();
                let digits_len = trimmed.bytes().take_while(|b| b.is_ascii_digit()).count();
                if digits_len > 0 {
                    if let Ok(n) = trimmed[..digits_len].parse::<u64>() {
                        let tail = trimmed[digits_len..].trim_start();
                        if n > 0 && tail.starts_with("violation") {
                            return true;
                        }
                    }
                }
                rest = after;
            }
            false
        };
        let has_severity_tag = |text: &str| -> bool {
            ["[critical][", "[high][", "[medium][", "[low]["]
                .iter()
                .any(|tag| text.contains(tag))
        };
        has_found_nonzero_violation(&lower_stdout)
            || has_found_nonzero_violation(&lower_stderr)
            || Self::skry_json_has_violations(stdout)
            || has_severity_tag(&lower_stdout)
            || has_severity_tag(&lower_stderr)
            || lower_stdout.contains("rule violation")
            || lower_stdout.contains("rules violated")
            || lower_stderr.contains("rule violation")
            || lower_stderr.contains("rules violated")
    }

    pub fn classify_skry_exit_with_stdout(
        raw_code: i32,
        facts_dir: &Path,
        stdout: &str,
        stderr: &str,
    ) -> i32 {
        if raw_code != 1 {
            return raw_code;
        }
        let lower_stderr = stderr.to_ascii_lowercase();
        let lower_stdout = stdout.to_ascii_lowercase();
        let has_fresh_fact = std::fs::read_dir(facts_dir)
            .ok()
            .into_iter()
            .flatten()
            .filter_map(Result::ok)
            .any(|entry| {
                entry.file_name().to_string_lossy().ends_with(".facts.md")
                    && entry
                        .file_type()
                        .map(|kind| kind.is_file())
                        .unwrap_or(false)
                    && entry.metadata().map(|m| m.len() > 0).unwrap_or(false)
            });

        // If Skry already dumped fresh `.facts.md` and only aborted on closed stdin during an
        // unwanted interactive manual-LLM prompt, treat Datalog fact extraction as completed (0).
        let manual_llm_eof_only = has_fresh_fact
            && (lower_stdout.contains("llm prompt (manual mode")
                || lower_stderr.contains("llm prompt (manual mode"))
            && (lower_stderr.contains("eoferror") || lower_stdout.contains("eoferror"))
            && !lower_stderr.contains("no rule files found")
            && !lower_stderr.contains("modulenotfounderror")
            && !lower_stderr.contains("importerror");
        if manual_llm_eof_only {
            return 0;
        }

        let has_runtime_error = [
            "traceback",
            "exception",
            "fatal",
            "runtime error",
            "failed to",
            "error:",
        ]
        .iter()
        .any(|marker| {
            lower_stderr.contains(marker)
                || lower_stdout.contains("traceback (most recent call last)")
        });
        if has_runtime_error {
            return raw_code;
        }

        // F-53: Explicit `Found [1-9][0-9]* violation`, non-empty JSON `violations` stdout,
        // or `OUT-<pkg>.json` written via `-O <run_dir>` is a clean rule-violation completion (1 -> 0).
        let has_found_nonzero = |text: &str| -> bool {
            let mut rest = text;
            while let Some(idx) = rest.find("found ") {
                let after = &rest[idx + "found ".len()..];
                let trimmed = after.trim_start();
                let digits_len = trimmed.bytes().take_while(|b| b.is_ascii_digit()).count();
                if digits_len > 0 {
                    if let Ok(n) = trimmed[..digits_len].parse::<u64>() {
                        let tail = trimmed[digits_len..].trim_start();
                        if n > 0 && tail.starts_with("violation") {
                            return true;
                        }
                    }
                }
                rest = after;
            }
            false
        };
        if has_found_nonzero(&lower_stdout)
            || has_found_nonzero(&lower_stderr)
            || Self::skry_json_has_violations(stdout)
            || Self::skry_out_json_dir_has_violations(facts_dir)
        {
            return 0;
        }

        let has_severity_tag = ["[critical][", "[high][", "[medium][", "[low]["]
            .iter()
            .any(|tag| lower_stdout.contains(tag) || lower_stderr.contains(tag));
        if has_severity_tag {
            return 0;
        }

        let explicit_rule_violation = lower_stderr.contains("rule violation")
            || lower_stderr.contains("rules violated")
            || lower_stdout.contains("rule violation")
            || lower_stdout.contains("rules violated");
        if !explicit_rule_violation {
            return raw_code;
        }
        if has_fresh_fact {
            0
        } else {
            raw_code
        }
    }

    #[allow(dead_code)]
    fn classify_skry_exit(raw_code: i32, facts_dir: &Path, stderr: &str) -> i32 {
        Self::classify_skry_exit_with_stdout(raw_code, facts_dir, "", stderr)
    }

    /// Executes tree-sitter-move AST parser on discovered `*.move` files if given a directory.
    pub async fn run_tree_sitter_ast(
        source_file: &Path,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let src_owned = source_file.to_path_buf();
        let targets: Vec<PathBuf> = tokio::task::spawn_blocking(move || {
            if src_owned.is_dir() {
                let max_files: usize = std::env::var("SHADOW_MAX_TREE_SITTER_FILES")
                    .ok()
                    .and_then(|v| v.parse().ok())
                    .unwrap_or(64);
                Self::discover_move_source_files(&src_owned)
                    .into_iter()
                    .take(max_files)
                    .collect()
            } else {
                vec![src_owned]
            }
        })
        .await
        .unwrap_or_default();
        if targets.is_empty() {
            return Ok(ProcessRunResult {
                exit_code: 2,
                stdout: String::new(),
                stderr: format!(
                    "NoMoveSourcesFound: no .move source files under {}",
                    source_file.display()
                ),
                duration_ms: start.elapsed().as_millis() as u64,
            });
        }

        let dynamic_ts = Self::join_shadow_root(&Self::resolve_shadow_bin_root(), "tree-sitter");
        let bin = if tokio::fs::try_exists(&dynamic_ts).await.unwrap_or(false) {
            dynamic_ts
        } else if tokio::fs::try_exists("/usr/local/bin/tree-sitter")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/tree-sitter".to_string()
        } else {
            "tree-sitter".to_string()
        };

        let mut combined_out = String::new();
        let mut combined_err = String::new();
        let mut final_code = 0i32;

        for mv in &targets {
            let args = Self::build_tree_sitter_ast_args(mv);
            let mut cmd = tokio::process::Command::new(&bin);
            cmd.args(&args[1..]).kill_on_drop(true);
            match tokio::time::timeout(std::time::Duration::from_secs(20), cmd.output()).await {
                Ok(Ok(out)) => {
                    let code = out.status.code().unwrap_or(-1);
                    if code != 0 && final_code == 0 {
                        final_code = code;
                    }
                    let stdout_str = String::from_utf8_lossy(&out.stdout);
                    combined_out.push_str(&stdout_str);
                    combined_err.push_str(&String::from_utf8_lossy(&out.stderr));

                    // PKG-74: Parse tree-sitter S-expression output into structured AST nodes and persist to CPG
                    if !stdout_str.trim().is_empty() {
                        match Self::parse_tree_sitter_sexp(&stdout_str) {
                            Ok(nodes) => {
                                combined_err.push_str(&format!(
                                    "[TREE-SITTER-AST] parsed {} AST nodes for {}\n",
                                    nodes.len(),
                                    mv.display()
                                ));
                                let package_name = mv
                                    .parent()
                                    .and_then(|p| p.parent())
                                    .and_then(|p| p.file_name())
                                    .and_then(|s| s.to_str())
                                    .unwrap_or("unknown_pkg");
                                let module_name = mv
                                    .file_stem()
                                    .and_then(|s| s.to_str())
                                    .unwrap_or("unknown_mod");
                                let router = crate::storage_router::StorageRouter::default();
                                if let Err(e) =
                                    router.persist_cpg_ast_nodes(package_name, module_name, &nodes)
                                {
                                    combined_err.push_str(&format!(
                                        "[TREE-SITTER-AST] CPG persistence note for {}: {}\n",
                                        mv.display(),
                                        e
                                    ));
                                }
                            }
                            Err(e) => {
                                combined_err.push_str(&format!(
                                    "[TREE-SITTER-AST] parse error for {}: {}\n",
                                    mv.display(),
                                    e
                                ));
                            }
                        }
                    }
                }
                Ok(Err(e)) => {
                    return Ok(ProcessRunResult {
                        exit_code: 127,
                        stdout: combined_out,
                        stderr: format!("ToolUnavailable: tree-sitter-move could not run: {}", e),
                        duration_ms: start.elapsed().as_millis() as u64,
                    });
                }
                Err(_) => {
                    final_code = 124;
                    combined_err.push_str(&format!(
                        "Timeout parsing {} with tree-sitter\n",
                        mv.display()
                    ));
                }
            }
        }

        Ok(ProcessRunResult {
            exit_code: final_code,
            stdout: combined_out,
            stderr: combined_err,
            duration_ms: start.elapsed().as_millis() as u64,
        })
    }

    /// Executes Revela with `--bytecode <FILE>` and reuses the adapter's source parser.
    async fn decompile_revela_module_with_details(
        binary_path: &str,
        bytecode_file: &Path,
    ) -> Result<DecompiledModuleResult, DecompilerStatus> {
        let start = std::time::Instant::now();
        let binary_owned = binary_path.to_string();
        let bin_path = tokio::task::spawn_blocking(move || {
            RevelaDecompilerAdapter::new(binary_owned).resolve_binary()
        })
        .await
        .map_err(|e| DecompilerStatus::ToolUnavailable(format!("revela resolver join error: {e}")))?
        .ok_or_else(|| {
            DecompilerStatus::ToolUnavailable(format!(
                "revela decompiler binary not found at {binary_path}"
            ))
        })?;
        let bytes = tokio::fs::read(bytecode_file).await.map_err(|e| {
            DecompilerStatus::DecompilationFailed(format!(
                "failed reading bytecode file {}: {e}",
                bytecode_file.display()
            ))
        })?;
        if !RevelaDecompilerAdapter::is_valid_move_magic_bytes(&bytes) {
            let prefix = if bytes.len() >= 4 {
                format!(
                    "0x{:02x}{:02x}{:02x}{:02x}",
                    bytes[0], bytes[1], bytes[2], bytes[3]
                )
            } else {
                format!("len={}", bytes.len())
            };
            return Err(DecompilerStatus::DecompilationFailed(format!(
                "BAD_MAGIC: {} has header {} instead of canonical 0xa11ceb0b Move bytecode magic",
                bytecode_file.display(),
                prefix
            )));
        }
        let bytecode_sha256 = RevelaDecompilerAdapter::compute_bytecode_sha256(&bytes);
        let args = crate::framework_adapters::UnifiedFrameworkController::build_revela_adapter_args(
            binary_path,
            bytecode_file,
        );
        let output = match tokio::time::timeout(
            std::time::Duration::from_secs(30),
            tokio::process::Command::new(&bin_path)
                .args(&args)
                .stdin(std::process::Stdio::null())
                .kill_on_drop(true)
                .output(),
        )
        .await
        {
            Ok(Ok(output)) => output,
            Ok(Err(e)) => {
                return Err(DecompilerStatus::ToolUnavailable(format!(
                    "failed spawning revela at {}: {e}",
                    bin_path.display()
                )))
            }
            Err(_) => {
                return Err(DecompilerStatus::DecompilationFailed(format!(
                    "revela timed out after 30s on {}",
                    bytecode_file.display()
                )))
            }
        };
        let stdout = String::from_utf8_lossy(&output.stdout).to_string();
        let stderr = String::from_utf8_lossy(&output.stderr).to_string();
        let exit_code = output.status.code().unwrap_or(-1);
        if exit_code != 0 {
            return Err(DecompilerStatus::DecompilationFailed(format!(
                "revela --bytecode {} exited with {}: {}",
                bytecode_file.display(),
                exit_code,
                if stderr.trim().is_empty() {
                    stdout.trim()
                } else {
                    stderr.trim()
                }
            )));
        }
        if stdout.trim().is_empty() {
            return Err(DecompilerStatus::DecompilationFailed(format!(
                "revela --bytecode {} produced empty stdout",
                bytecode_file.display()
            )));
        }

        let fallback_name = bytecode_file
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("module");
        let artifact = RevelaDecompilerAdapter::parse_decompiled_source(
            fallback_name,
            &bytecode_sha256,
            &stdout,
        );
        Ok(DecompiledModuleResult {
            module_path: bytecode_file.display().to_string(),
            artifact,
            exit_code,
            stderr,
            duration_ms: start.elapsed().as_millis() as u64,
        })
    }

    /// Decompiles Move `.mv` bytecode using Revela's `--bytecode <FILE>` input form
    /// across all discovered `.mv` modules of the target package (up to `max_modules`), checking `0xA11CEB0B` magic,
    /// recording per-module path, bytecode SHA-256, extracted signatures/structs, and exit status (`F4`).
    pub async fn decompile_bytecode_revela_with_limit(
        bytecode_or_pkg_path: &Path,
        max_modules: usize,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let dynamic_revela = Self::join_shadow_root(&Self::resolve_shadow_bin_root(), "revela");
        let bin = if tokio::fs::try_exists(&dynamic_revela)
            .await
            .unwrap_or(false)
        {
            dynamic_revela
        } else if tokio::fs::try_exists("/usr/local/bin/revela")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/revela".to_string()
        } else {
            "revela".to_string()
        };
        let eff_limit = max_modules.max(1);
        let target_owned = bytecode_or_pkg_path.to_path_buf();
        let mv_files: Vec<PathBuf> = tokio::task::spawn_blocking(move || {
            if target_owned.is_dir() {
                let mut discovered = Self::discover_move_bytecode_files(&target_owned);
                // Prioritize compiled build/**/bytecode_modules/*.mv artifacts deterministically
                discovered.sort_by_key(|p| {
                    let s = p.to_string_lossy();
                    let in_bytecode_modules = s.contains("bytecode_modules");
                    (!in_bytecode_modules, s.into_owned())
                });
                discovered.into_iter().take(eff_limit).collect()
            } else if target_owned.exists() && Self::has_valid_move_magic(&target_owned) {
                vec![target_owned]
            } else {
                vec![]
            }
        })
        .await
        .unwrap_or_default();

        if mv_files.is_empty() {
            return Ok(ProcessRunResult {
                exit_code: 2,
                stdout: String::new(),
                stderr: format!(
                    "NoCompiledBytecodeFound: no .mv bytecode files under {}",
                    bytecode_or_pkg_path.display()
                ),
                duration_ms: start.elapsed().as_millis() as u64,
            });
        }

        let bin_for_probe = bin.clone();
        let probe_res = tokio::task::spawn_blocking(move || {
            RevelaDecompilerAdapter::new(bin_for_probe).check_binary_available()
        })
        .await
        .map_err(|e| std::io::Error::other(e.to_string()))?;
        if let Err(DecompilerStatus::ToolUnavailable(msg)) = probe_res {
            return Ok(ProcessRunResult {
                exit_code: 127,
                stdout: String::new(),
                stderr: format!("ToolUnavailable: revela decompiler could not run: {}", msg),
                duration_ms: start.elapsed().as_millis() as u64,
            });
        }

        let total = mv_files.len();
        let mut combined_stdout = String::new();
        let mut combined_stderr = String::new();
        let mut decompiled_ok_count = 0usize;
        let mut failed_count = 0usize;
        let mut last_nonzero_code = 0i32;

        for (idx, mv_path) in mv_files.iter().enumerate() {
            let join_res = Self::decompile_revela_module_with_details(&bin, mv_path).await;

            match join_res {
                Ok(mod_res) => {
                    decompiled_ok_count += 1;
                    combined_stdout.push_str(&format!(
                        "[REVELA_MODULE index={}/{} path={} sha256={} exit={} duration_ms={} fns={} structs={}]\n{}\n",
                        idx + 1,
                        total,
                        mv_path.display(),
                        mod_res.artifact.bytecode_sha256,
                        mod_res.exit_code,
                        mod_res.duration_ms,
                        mod_res.artifact.function_signatures.len(),
                        mod_res.artifact.structs.len(),
                        mod_res.artifact.decompiled_source.trim()
                    ));
                    if !mod_res.stderr.trim().is_empty() {
                        combined_stderr.push_str(&format!(
                            "[REVELA_MODULE_ERR path={} sha256={}]: {}\n",
                            mv_path.display(),
                            mod_res.artifact.bytecode_sha256,
                            mod_res.stderr.trim()
                        ));
                    }
                }
                Err(DecompilerStatus::ToolUnavailable(msg)) => {
                    return Ok(ProcessRunResult {
                        exit_code: 127,
                        stdout: combined_stdout,
                        stderr: format!(
                            "ToolUnavailable: revela decompiler could not run: {}",
                            msg
                        ),
                        duration_ms: start.elapsed().as_millis() as u64,
                    });
                }
                Err(DecompilerStatus::DecompilationFailed(msg)) => {
                    failed_count += 1;
                    let code = if msg.contains("timed out") {
                        124
                    } else if msg.contains("BAD_MAGIC") {
                        2
                    } else {
                        1
                    };
                    last_nonzero_code = code;
                    let sha = std::fs::read(mv_path)
                        .map(|b| RevelaDecompilerAdapter::compute_bytecode_sha256(&b))
                        .unwrap_or_else(|_| "unreadable_or_missing".to_string());
                    combined_stderr.push_str(&format!(
                        "[REVELA_MODULE_ERR path={} sha256={}]: {}\n",
                        mv_path.display(),
                        sha,
                        msg
                    ));
                }
                Err(DecompilerStatus::Success) => {}
            }
        }

        combined_stdout.push_str(&format!(
            "[REVELA_SUMMARY modules_requested={} modules_decompiled_ok={} modules_failed={}]\n",
            total, decompiled_ok_count, failed_count
        ));

        let final_exit = if decompiled_ok_count > 0 {
            0
        } else if last_nonzero_code != 0 {
            last_nonzero_code
        } else {
            1
        };

        Ok(ProcessRunResult {
            exit_code: final_exit,
            stdout: combined_stdout,
            stderr: combined_stderr,
            duration_ms: start.elapsed().as_millis() as u64,
        })
    }

    /// Decompiles Move `.mv` bytecode using Revela (`--bytecode <FILE>`) across all discovered modules (default limit 40).
    pub async fn decompile_bytecode_revela(
        bytecode_or_pkg_path: &Path,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let limit = std::env::var("SHADOW_REVELA_MAX_MODULES")
            .ok()
            .and_then(|v| v.parse::<usize>().ok())
            .unwrap_or(40);
        Self::decompile_bytecode_revela_with_limit(bytecode_or_pkg_path, limit).await
    }

    /// Injects a temporary Move MSL formal specification into `<package_path>/specs/<spec_module_name>.spec.move`.
    pub fn inject_temporary_msl_spec(
        package_path: &Path,
        spec_module_name: &str,
        msl_content: &str,
    ) -> Result<PathBuf, std::io::Error> {
        let specs_dir = package_path.join("specs");
        std::fs::create_dir_all(&specs_dir)?;
        let spec_file = specs_dir.join(format!("{}.spec.move", spec_module_name));
        std::fs::write(&spec_file, msl_content)?;
        Ok(spec_file)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::framework_adapters::{
        MovyNativeOracleKind, MovySnapshotStoreConfig, MovyStaticDetector, MovyTracerConfig,
    };

    #[test]
    fn knowdit_existing_facts_fallback_exposes_real_package_counts() {
        let expected_generation = "fixture-generation-1".to_string();
        let expected_digest = "a".repeat(64);
        let generated_at = chrono::Utc::now().to_rfc3339();
        std::env::set_var("SHADOW_KNOWDIT_EXPECTED_GENERATION", &expected_generation);
        std::env::set_var("SHADOW_KNOWDIT_EXPECTED_DIGEST", &expected_digest);
        let raw = serde_json::json!({
            "status": "OK",
            "schema": "pkg66-knowdit-facts-v1",
            "schema_version": "pkg66-knowdit-facts-v1",
            "generated_at": generated_at,
            "source_generation": expected_generation,
            "package_digest": expected_digest,
            "move_package_digest": expected_digest,
            "facts_count": 3,
            "skry_violations_total": 2,
            "packages": [{
                "protocol": "cetus",
                "modules_count": 2,
                "functions_count": 5
            }]
        })
        .to_string();
        let stdout = VmExecutionBridge::knowdit_existing_facts_stdout(
            &raw,
            Path::new("fixture/knowdit_facts.json"),
            Path::new("cetus"),
        )
        .expect("valid published facts must provide a fallback");
        let summary = KnowditEngineSummary::parse_from_output(&stdout);
        assert_eq!(summary.status, "OK");
        assert_eq!(summary.modules_count, 2);
        assert_eq!(summary.functions_count, 5);
        assert_eq!(summary.skry_violations_count, 2);
        assert!(stdout.contains("EXISTING_FACTS_FALLBACK"));
        let reject = |candidate: &str| {
            assert!(VmExecutionBridge::knowdit_existing_facts_stdout(
                candidate,
                Path::new("fixture/knowdit_facts.json"),
                Path::new("cetus"),
            )
            .is_none());
        };
        reject("{\"status\":\"FAILED\"}");
        reject(&raw.replace("cetus", "other"));
        reject("{\"status\":\"OK\",\"packages\":[]}");
        reject(&raw.replace("pkg66-knowdit-facts-v1", "wrong-schema"));
        reject(&raw.replace(&generated_at, "not-a-timestamp"));
        reject(&raw.replace(&generated_at, "2020-01-01T00:00:00Z"));
        reject(&raw.replace(&expected_generation, "other-generation"));
        reject(&raw.replace(&expected_digest, &"b".repeat(64)));

        let mut missing_schema: serde_json::Value = serde_json::from_str(&raw).unwrap();
        let object = missing_schema.as_object_mut().unwrap();
        object.remove("schema");
        object.remove("schema_version");
        reject(&missing_schema.to_string());
        let mut missing_generation: serde_json::Value = serde_json::from_str(&raw).unwrap();
        missing_generation
            .as_object_mut()
            .unwrap()
            .remove("source_generation");
        reject(&missing_generation.to_string());
        let mut missing_digest: serde_json::Value = serde_json::from_str(&raw).unwrap();
        let object = missing_digest.as_object_mut().unwrap();
        object.remove("package_digest");
        object.remove("move_package_digest");
        reject(&missing_digest.to_string());

        std::env::remove_var("SHADOW_KNOWDIT_EXPECTED_GENERATION");
        reject(&raw);
        std::env::set_var("SHADOW_KNOWDIT_EXPECTED_GENERATION", &expected_generation);
        std::env::remove_var("SHADOW_KNOWDIT_EXPECTED_DIGEST");
        reject(&raw);
        std::env::remove_var("SHADOW_KNOWDIT_EXPECTED_GENERATION");
    }

    #[tokio::test]
    async fn revela_module_runner_passes_mv_path_as_bytecode_file() {
        let dir = std::env::temp_dir().join(format!(
            "shadow_pkg154_revela_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos()
        ));
        std::fs::create_dir_all(&dir).unwrap();
        let mv = dir.join("pool.mv");
        std::fs::write(&mv, [0xa1u8, 0x1c, 0xeb, 0x0b, 0x06, 0x00]).unwrap();
        #[cfg(windows)]
        let script = {
            let path = dir.join("fake_revela.cmd");
            std::fs::write(
                &path,
                "@echo off\r\nif \"%~1\"==\"--bytecode\" if exist \"%~2\" (\r\n  echo module 0x1::pool;\r\n  echo public fun swap\r\n  exit /b 0\r\n)\r\nexit /b 2\r\n",
            )
            .unwrap();
            path
        };
        #[cfg(unix)]
        let script = {
            use std::os::unix::fs::PermissionsExt;
            let path = dir.join("fake_revela.sh");
            std::fs::write(
                &path,
                "#!/bin/sh\nif [ \"$1\" = \"--bytecode\" ] && [ -f \"$2\" ]; then\n  printf 'module 0x1::pool;\\npublic fun swap\\n'\n  exit 0\nfi\nexit 2\n",
            )
            .unwrap();
            let mut permissions = std::fs::metadata(&path).unwrap().permissions();
            permissions.set_mode(0o755);
            std::fs::set_permissions(&path, permissions).unwrap();
            path
        };
        let result =
            VmExecutionBridge::decompile_revela_module_with_details(&script.to_string_lossy(), &mv)
                .await
                .expect("fake Revela must accept --bytecode with an existing .mv path");
        assert_eq!(result.exit_code, 0);
        assert_eq!(result.artifact.module_name, "pool");
        assert_eq!(result.artifact.function_signatures, vec!["public fun swap"]);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[tokio::test]
    async fn revela_module_runner_rejects_empty_stdout() {
        let dir = std::env::temp_dir().join(format!(
            "shadow_pkg154_revela_empty_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos()
        ));
        std::fs::create_dir_all(&dir).unwrap();
        let mv = dir.join("pool.mv");
        std::fs::write(&mv, [0xa1u8, 0x1c, 0xeb, 0x0b, 0x06, 0x00]).unwrap();
        #[cfg(windows)]
        let script = {
            let path = dir.join("empty_revela.cmd");
            std::fs::write(&path, "@echo off\r\nexit /b 0\r\n").unwrap();
            path
        };
        #[cfg(unix)]
        let script = {
            use std::os::unix::fs::PermissionsExt;
            let path = dir.join("empty_revela.sh");
            std::fs::write(&path, "#!/bin/sh\nexit 0\n").unwrap();
            let mut permissions = std::fs::metadata(&path).unwrap().permissions();
            permissions.set_mode(0o755);
            std::fs::set_permissions(&path, permissions).unwrap();
            path
        };
        let error =
            VmExecutionBridge::decompile_revela_module_with_details(&script.to_string_lossy(), &mv)
                .await
                .expect_err("empty Revela stdout must not become a successful module");
        match error {
            DecompilerStatus::DecompilationFailed(message) => {
                assert!(message.contains("empty stdout"))
            }
            other => panic!("unexpected empty-output status: {other:?}"),
        }
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn skry_exit_one_requires_fresh_invocation_facts() {
        let root = std::env::temp_dir();
        let run = VmExecutionBridge::create_skry_run_dir(&root).unwrap();
        let facts = run.join("facts");
        let legacy = root.join(format!(
            "shadow_skry_legacy_{}",
            run.file_name().unwrap().to_string_lossy()
        ));
        std::fs::create_dir(&legacy).unwrap();
        std::fs::write(legacy.join("old.facts.md"), "stale fact").unwrap();

        // An old fact and an unverified stdout claim cannot normalize an exit 1.
        assert_eq!(VmExecutionBridge::classify_skry_exit(1, &facts, ""), 1);
        assert_eq!(
            VmExecutionBridge::classify_skry_exit(1, &legacy.join("missing"), ""),
            1
        );
        std::fs::write(facts.join("empty.facts.md"), "").unwrap();
        std::fs::write(facts.join("unrelated.txt"), "not facts").unwrap();
        assert_eq!(VmExecutionBridge::classify_skry_exit(1, &facts, ""), 1);

        // Native Skry can exit 1 for rule violations while emitting real facts.
        std::fs::write(facts.join("current.facts.md"), "# current run facts\n").unwrap();
        assert_eq!(VmExecutionBridge::classify_skry_exit(1, &facts, ""), 1);
        assert_eq!(
            VmExecutionBridge::classify_skry_exit(1, &facts, "Traceback: failure"),
            1
        );
        assert_eq!(
            VmExecutionBridge::classify_skry_exit(1, &facts, "1 rule violation detected"),
            0
        );
        assert_eq!(
            VmExecutionBridge::classify_skry_exit(
                1,
                &facts,
                "1 rule violation detected\nTraceback: crash"
            ),
            1
        );
        assert_eq!(
            VmExecutionBridge::classify_skry_exit(1, &facts, "Fatal runtime error"),
            1
        );
        assert_eq!(VmExecutionBridge::classify_skry_exit(124, &facts, ""), 124);
        assert!(facts.join("current.facts.md").is_file());
        assert!(legacy.join("old.facts.md").is_file());
        std::fs::remove_dir_all(&run).unwrap();
        std::fs::remove_dir_all(&legacy).unwrap();
    }

    #[test]
    fn test_build_movy_static_analysis_args() {
        let args = VmExecutionBridge::build_movy_static_analysis_args(
            Path::new("dummy/package"),
            &[
                MovyStaticDetector::BoolJudgement,
                MovyStaticDetector::PrecisionLoss,
            ],
        )
        .expect("static analysis args build failed");

        assert_eq!(args[0], "sui");
        assert_eq!(args[1], "static-analysis");
        assert_eq!(args[2], "-l");
        assert!(
            !args.contains(&"--detector".to_string()),
            "stock movy static-analysis rejects --detector"
        );
        assert!(args.contains(&"--disable-dependency-checks".to_string()));
    }

    #[test]
    fn test_build_movy_fuzz_snapshot_args_never_contains_dash_f() {
        let snapshot = MovySnapshotStoreConfig::default();
        let tracer = MovyTracerConfig::tree_tracer();
        let oracles = MovyNativeOracleKind::ALL.to_vec();

        let args = VmExecutionBridge::build_movy_fuzz_snapshot_args(
            Path::new("dummy/pkg"),
            "http://127.0.0.1:9002",
            &snapshot,
            &tracer,
            &oracles,
            60,
            Path::new("/tmp/test_out"),
        )
        .expect("snapshot fuzz args build failed");

        assert!(
            !args.contains(&"-f".to_string()),
            "args must never contain -f"
        );
        assert!(
            !args.contains(&"--force-removal".to_string()),
            "args must never contain --force-removal"
        );
        assert!(
            !args.contains(&"--trace".to_string()),
            "movy sui fuzz does not accept --trace"
        );
        assert!(
            !args.contains(&"--oracles".to_string()),
            "movy sui fuzz does not accept --oracles"
        );
        assert!(args.contains(&"--disable-dependency-checks".to_string()));
    }

    #[test]
    fn test_build_movy_fuzz_snapshot_args_forwards_oracles() {
        let snapshot = MovySnapshotStoreConfig::default();
        let tracer = MovyTracerConfig::tree_tracer();
        let oracles = vec![
            MovyNativeOracleKind::ProceedsOracle,
            MovyNativeOracleKind::PrecisionLossOracle,
        ];

        let args = VmExecutionBridge::build_movy_fuzz_snapshot_args(
            Path::new("dummy/pkg"),
            "http://127.0.0.1:9002",
            &snapshot,
            &tracer,
            &oracles,
            60,
            Path::new("/tmp/test_out"),
        )
        .expect("snapshot fuzz args build failed");

        // Event-mode: typed_bug_abort is now false (using oracle::crash_because events).
        // With both ProceedsOracle and PrecisionLossOracle, neither profit nor defects are disabled.
        assert!(
            !args.contains(&"--disable-profit-oracle".to_string()),
            "ProceedsOracle is requested => --disable-profit-oracle must NOT be emitted"
        );
        assert!(
            !args.contains(&"--disable-defects-oracle".to_string()),
            "PrecisionLossOracle is a defect => --disable-defects-oracle must NOT be emitted"
        );
        assert!(args.contains(&"--rpc".to_string()));
        assert!(args.contains(&"http://127.0.0.1:9002".to_string()));
    }

    #[test]
    fn test_movy_oracle_disable_flags_all_active() {
        let (dp, dd) = VmExecutionBridge::movy_oracle_disable_flags(&[]);
        assert!(!dp, "empty oracle list => all active, no disables");
        assert!(!dd, "empty oracle list => all active, no disables");
    }

    #[test]
    fn test_movy_oracle_disable_flags_profit_only() {
        let (dp, dd) =
            VmExecutionBridge::movy_oracle_disable_flags(&[MovyNativeOracleKind::ProceedsOracle]);
        assert!(!dp, "ProceedsOracle requested => profit stays enabled");
        assert!(dd, "no defect oracle requested => defects disabled");
    }

    #[test]
    fn test_movy_oracle_disable_flags_defects_only() {
        let oracles = vec![
            MovyNativeOracleKind::OverflowOracle,
            MovyNativeOracleKind::BoolJudgementOracle,
        ];
        let (dp, dd) = VmExecutionBridge::movy_oracle_disable_flags(&oracles);
        assert!(dp, "no ProceedsOracle => profit disabled");
        assert!(!dd, "defect oracles requested => defects enabled");
    }

    #[test]
    fn test_build_movy_cmd_args_flash_and_pyth_flags() {
        let opts = MovyExecutionOptions {
            rpc_endpoint: Some("https://fullnode.mainnet.sui.io:443".to_string()),
            time_limit_secs: Some(60),
            out_dir: Some(PathBuf::from("/tmp/flash_test")),
            flash_wrapper: Some("cetus".to_string()),
            pyth_vaa_prefix: Some("abcdef01".to_string()),
            graphql: true,
            disable_profit_oracle: true,
            ..Default::default()
        };
        let args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiFuzz,
            Path::new("dummy/pkg"),
            &opts,
        )
        .unwrap();
        assert!(args.windows(2).any(|w| w == ["--flash-wrapper", "cetus"]));
        assert!(args
            .windows(2)
            .any(|w| w == ["--pyth-vaa-prefix", "abcdef01"]));
        assert!(args.contains(&"--graphql".to_string()));
        assert!(args.contains(&"--disable-profit-oracle".to_string()));
        assert!(!args.contains(&"--disable-defects-oracle".to_string()));
    }

    #[test]
    fn test_derive_flash_wrapper_and_pyth_vaa_prefix_for_target() {
        assert_eq!(
            VmExecutionBridge::derive_flash_wrapper_for_target("cetus_clmm").as_deref(),
            Some("cetus")
        );
        assert_eq!(
            VmExecutionBridge::derive_flash_wrapper_for_target("deepbook").as_deref(),
            Some("deepbook")
        );
        assert_eq!(
            VmExecutionBridge::derive_flash_wrapper_for_target("w10_orderbook_hydrated").as_deref(),
            Some("deepbook")
        );
        assert_eq!(
            VmExecutionBridge::derive_flash_wrapper_for_target("navi_prime").as_deref(),
            Some("navi")
        );
        assert_eq!(
            VmExecutionBridge::derive_flash_wrapper_for_target("scallop_protocol").as_deref(),
            Some("scallop")
        );
        assert_eq!(
            VmExecutionBridge::derive_flash_wrapper_for_target("suilend").as_deref(),
            Some("suilend")
        );
        assert_eq!(
            VmExecutionBridge::derive_pyth_vaa_prefix_for_target("cetus_clmm"),
            None
        );
        // Without SHADOW_PYTH_VAA_HEX env var, oracle targets must NOT inject a hardcoded dummy VAA prefix.
        if std::env::var("SHADOW_PYTH_VAA_HEX").is_err() {
            assert_eq!(
                VmExecutionBridge::derive_pyth_vaa_prefix_for_target("x_oracle"),
                None
            );
            assert_eq!(
                VmExecutionBridge::derive_pyth_vaa_prefix_for_target("pyth_oracle"),
                None
            );
        }
    }

    #[test]
    fn test_build_movy_cmd_args_invalid_flash_venue_rejected() {
        let opts = MovyExecutionOptions {
            rpc_endpoint: Some("http://127.0.0.1:9002".to_string()),
            flash_wrapper: Some("INVALID".to_string()),
            ..Default::default()
        };
        let result = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiFuzz,
            Path::new("dummy/pkg"),
            &opts,
        );
        assert!(result.is_err(), "Invalid flash venue must be rejected");
    }

    #[test]
    fn test_build_movy_cmd_args_replay_seed_requires_dedicated_builder() {
        let opts = MovyExecutionOptions::default();
        let result = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiReplaySeedTrace,
            Path::new("dummy/pkg"),
            &opts,
        );
        assert!(
            result.is_err(),
            "SuiReplaySeedTrace via build_movy_cmd_args must fail"
        );
    }

    #[test]
    fn test_replay_seed_fallback_prefers_env_bin_and_fuzz_meta_json() {
        let base =
            std::env::temp_dir().join(format!("shadow_replay_fallback_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(&base).unwrap();

        let seed = base.join("seed.json");
        let env_bin = base.join("env.bin");
        let fuzz_meta = base.join("fuzz_meta.json");
        std::fs::write(&seed, b"{}").unwrap();
        std::fs::write(&env_bin, b"ENV").unwrap();
        std::fs::write(&fuzz_meta, b"{}").unwrap();

        let args = VmExecutionBridge::build_movy_replay_seed_args(&seed, None, None, Some(&base));
        assert!(
            args.windows(2)
                .any(|w| w[0] == "-e" && w[1].contains("env.bin")),
            "fallback must find env.bin, not env.json"
        );
        assert!(
            args.windows(2)
                .any(|w| w[0] == "-m" && w[1].contains("fuzz_meta.json")),
            "fallback must find fuzz_meta.json, not meta.json"
        );

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_resolve_movy_address_list_from_string_and_file() {
        let addrs = resolve_movy_address_list(Path::new("0x1,0x2,0xdeadbeef"));
        assert_eq!(addrs, vec!["0x1", "0x2", "0xdeadbeef"]);

        // Non-hex or path-like values are filtered out
        let no_addrs = resolve_movy_address_list(Path::new("/mnt/disks/shadow/data"));
        assert!(
            no_addrs.is_empty(),
            "filesystem paths must not pass the hex filter"
        );

        let mixed = resolve_movy_address_list(Path::new("0xABC,notanaddr,0x123"));
        assert_eq!(mixed, vec!["0xabc", "0x123"]);
    }

    #[test]
    fn test_onchain_packages_emitted_in_fuzz_args() {
        let opts = MovyExecutionOptions {
            rpc_endpoint: Some("http://127.0.0.1:9002".to_string()),
            onchain_packages: vec!["0xabc".to_string(), "0xdef".to_string()],
            history_addresses: vec!["0x111".to_string()],
            ..Default::default()
        };
        let args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiFuzz,
            Path::new("dummy/pkg"),
            &opts,
        )
        .unwrap();
        assert!(args.windows(2).any(|w| w == ["--onchains", "0xabc,0xdef"]));
        assert!(args.windows(2).any(|w| w == ["--histories", "0x111"]));
    }

    #[test]
    fn test_resolve_target_package_and_snapshot_never_uses_mock_or_9000() {
        let cetus = VmExecutionBridge::resolve_target_package_and_snapshot(
            "cetus",
            Path::new("packages/navi_prime_mock"),
        );
        assert_eq!(cetus.target_name, "cetus_clmm");
        assert_eq!(cetus.parallax_rpc, "http://127.0.0.1:9002");
        assert_eq!(cetus.checkpoint, 341905794);
        assert!(!cetus.package_path.to_string_lossy().contains("mock"));

        let scallop = VmExecutionBridge::resolve_target_package_and_snapshot(
            "scallop",
            Path::new("packages/shadow_canary_pkg"),
        );
        assert_eq!(scallop.target_name, "scallop_protocol");
        assert_eq!(scallop.parallax_rpc, "http://127.0.0.1:9002");
        assert_eq!(scallop.checkpoint, 341905794);
        assert!(!scallop.package_path.to_string_lossy().contains("canary"));
    }

    #[test]
    fn test_reject_non_local_rpc() {
        let res = VmExecutionBridge::build_movy_sui_fuzz_args(
            Path::new("dummy/pkg"),
            "https://fullnode.mainnet.sui.io:443",
            60,
            Path::new("/tmp/out"),
        );
        assert!(res.is_err(), "must reject non-local sui.io RPC");
    }

    #[tokio::test]
    async fn test_simulate_transaction_grpc_offline_fails_closed() {
        let req = GrpcSimulateTransactionRequest {
            transaction_bytes: vec![1, 2, 3, 4],
            sender: "0xdeadbeef".to_string(),
            gas_price: 1000,
            gas_budget: 50_000_000,
        };
        // Point to an unallocated loopback port
        let res =
            VmExecutionBridge::simulate_transaction_grpc("http://127.0.0.1:59998", &req).await;
        assert!(
            res.is_err(),
            "Offline endpoint must return an Err, never fake success"
        );
        let err = res.unwrap_err();
        assert_eq!(err.kind(), std::io::ErrorKind::ConnectionRefused);
    }

    #[tokio::test]
    async fn test_subscribe_checkpoints_grpc_stream_offline_fails_closed() {
        // Point to an unallocated loopback port
        let res =
            VmExecutionBridge::subscribe_checkpoints_grpc_stream("http://127.0.0.1:59998", 100, 2)
                .await;
        assert!(
            res.is_err(),
            "Offline endpoint must return an Err, never fake success"
        );
        let err = res.unwrap_err();
        assert_eq!(err.kind(), std::io::ErrorKind::ConnectionRefused);
    }

    #[test]
    fn test_prune_legacy_timestamped_worker_dirs_and_all_movy_subcommand_builders() {
        let base = std::env::temp_dir().join("shadow_v119_prune_test");
        let _ = std::fs::remove_dir_all(&base);
        let stale = base.join("cetus_clmm_1794825481212");
        let keep = base.join("cetus_clmm");
        std::fs::create_dir_all(&stale).unwrap();
        std::fs::create_dir_all(&keep).unwrap();
        VmExecutionBridge::prune_legacy_timestamped_worker_dirs(&base, "cetus_clmm");
        assert!(
            !stale.exists(),
            "legacy timestamped leak dir must be pruned"
        );
        assert!(
            keep.exists(),
            "stable per-target worker dir must be preserved"
        );
        let _ = std::fs::remove_dir_all(&base);

        let fuzz_one = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiFuzzOneTrace,
            Path::new("dummy/pkg"),
            &MovyExecutionOptions {
                rpc_endpoint: Some("http://127.0.0.1:9002".to_string()),
                checkpoint: Some(339738000),
                disable_dependency_checks: true,
                ..Default::default()
            },
        )
        .unwrap();
        assert!(fuzz_one.starts_with(&["sui".to_string(), "fuzz-one".to_string()]));
        assert!(fuzz_one.contains(&"--trace".to_string()));
        assert!(!fuzz_one.contains(&"-f".to_string()));

        let cg = VmExecutionBridge::build_movy_analysis_call_graph_args(
            "cetus_clmm",
            Path::new("/tmp/cg.json"),
        );
        assert_eq!(cg[0], "analysis");
        assert_eq!(cg[1], "call-graph");
        let tg = VmExecutionBridge::build_movy_analysis_type_graph_args(
            "cetus_clmm",
            Path::new("/tmp/tg.json"),
        );
        assert_eq!(tg[0], "analysis");
        assert_eq!(tg[1], "type-graph");
        let ri = VmExecutionBridge::build_movy_analysis_export_repo_info_args(
            Path::new("dummy/pkg"),
            "sqlite:///tmp/r.db",
        );
        assert_eq!(ri[0], "analysis");
        assert_eq!(ri[1], "export-repo-info");
        assert_eq!(ri[5], "sqlite:///tmp/r.db?mode=rwc");
    }

    #[test]
    fn test_resolve_concolic_invocation_oversized_bypass_and_compact_replay() {
        let base =
            std::env::temp_dir().join(format!("shadow_test_concolic_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(&base).unwrap();

        let seed = base.join("seed.bin");
        let env_bin = base.join("env.bin");
        let compact_meta = base.join("compact_fuzz_meta.json");
        let oversized_meta = base.join("oversized_fuzz_meta.json");

        std::fs::write(&seed, [0xA1u8; 64]).unwrap();
        std::fs::write(&env_bin, b"ENV_DATA").unwrap();
        std::fs::write(&compact_meta, b"{\"compact\":true}").unwrap();
        {
            let f = std::fs::File::create(&oversized_meta).unwrap();
            f.set_len(51 * 1024 * 1024).unwrap();
        }

        let mut ctx = ResolvedTargetContext {
            target_name: "cetus_clmm".to_string(),
            package_path: base.clone(),
            snapshot_dir: None,
            env_bin_path: Some(env_bin.clone()),
            fuzz_meta_path: Some(compact_meta),
            seed_path: Some(seed.clone()),
            parallax_rpc: "http://127.0.0.1:9002".to_string(),
            checkpoint: 339_738_000,
        };

        let (compact_args, compact_timeout) = VmExecutionBridge::resolve_concolic_invocation(&ctx);
        assert_eq!(compact_args[0], "sui");
        assert_eq!(compact_args[1], "replay-seed");
        assert_eq!(compact_timeout, 90);

        ctx.fuzz_meta_path = Some(oversized_meta.clone());
        let (bypass_args, _bypass_timeout) = VmExecutionBridge::resolve_concolic_invocation(&ctx);
        assert!(
            !bypass_args
                .iter()
                .any(|a| a.contains("oversized_fuzz_meta.json")),
            "Oversized >50MB fuzz_meta.json must be bypassed"
        );
        if bypass_args.get(1).map(|s| s.as_str()) == Some("fuzz-one") {
            assert!(bypass_args.contains(&"--trace".to_string()));
            assert!(bypass_args.contains(&"--disable-dependency-checks".to_string()));
        } else {
            assert_eq!(bypass_args.get(1).map(|s| s.as_str()), Some("replay-seed"));
        }

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_movy_execution_options_v121_flags_and_companion_spec() {
        let base = std::env::temp_dir().join(format!("shadow_test_opts_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let bc_dir = base.join("build/pkg/bytecode_modules");
        std::fs::create_dir_all(&bc_dir).unwrap();
        let mv_file = bc_dir.join("pool.mv");
        std::fs::write(&mv_file, b"MV_STUB").unwrap();

        let opts = MovyExecutionOptions {
            deploy_at: Some("0xdead".to_string()),
            epoch: Some(1302),
            epoch_ms: Some(1700000000000),
            object_addresses: vec!["0x1".to_string(), "0x2".to_string()],
            only_init: true,
            database_url: Some("sqlite:///tmp/shadow_repo.db".to_string()),
            ..Default::default()
        };

        let fuzz_args =
            VmExecutionBridge::build_movy_cmd_args(MovySubcommand::SuiFuzz, &base, &opts)
                .expect("SuiFuzz args should build");
        assert!(fuzz_args.windows(2).any(|w| w == ["--deploy-at", "0xdead"]));
        assert!(fuzz_args.windows(2).any(|w| w == ["--epoch", "1302"]));
        assert!(fuzz_args
            .windows(2)
            .any(|w| w == ["--epoch-ms", "1700000000000"]));
        assert!(fuzz_args.windows(2).any(|w| w == ["--objects", "0x1,0x2"]));

        let test_args =
            VmExecutionBridge::build_movy_cmd_args(MovySubcommand::SuiTest, &base, &opts)
                .expect("SuiTest args should build");
        assert!(test_args.contains(&"--only-init".to_string()));

        let export_args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::AnalysisExportRepoInfo,
            &base,
            &opts,
        )
        .expect("AnalysisExportRepoInfo args should build");
        assert!(export_args
            .windows(2)
            .any(|w| w == ["--package", &base.display().to_string()]));
        assert!(export_args
            .windows(2)
            .any(|w| w == ["--database-url", "sqlite:///tmp/shadow_repo.db"]));

        let cg_args =
            VmExecutionBridge::build_movy_cmd_args(MovySubcommand::AnalysisCallGraph, &base, &opts)
                .expect("AnalysisCallGraph args should build");
        assert!(cg_args.windows(2).any(|w| w[0] == "--modules"));

        let spec_dir = VmExecutionBridge::generate_dynamic_companion_spec_package(
            &base,
            "cetus",
            "pool",
            "swap",
            "CETUS_SHIFT_001",
            "shlw overflow bypass",
        )
        .expect("dynamic companion spec package generation should succeed");
        assert!(spec_dir.join("Move.toml").exists());
        let move_src =
            std::fs::read_to_string(spec_dir.join("sources/spec_cetus_shift_001.move")).unwrap();
        assert!(move_src.contains("ext(spec(prove))"));
        assert!(move_src.contains("Target: cetus::pool::swap"));
        assert!(move_src.contains("[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]"));
        assert!(move_src.contains("Target-Source-SHA256:"));

        // Standalone model-spec fallback strips local target deps when legacy Move syntax fails Move 2024 compilation
        let inst_tmp = base.join("prover_inst");
        std::fs::write(
            spec_dir.join("Move.toml"),
            "[package]\nname = \"cetus_pool_specs\"\nversion = \"0.0.1\"\nedition = \"2024.beta\"\n[dependencies]\nscallop_protocol = { local = \"/srv/shadow/ref/move_targets/scallop_protocol\" }\n[addresses]\ncetus_pool_specs = \"0x0\"\n",
        )
        .unwrap();
        let standalone =
            VmExecutionBridge::build_standalone_model_spec_fallback(&spec_dir, &inst_tmp);
        let standalone_toml = std::fs::read_to_string(standalone.join("Move.toml")).unwrap();
        assert!(
            !standalone_toml.contains("= { local ="),
            "standalone fallback must strip local target dep"
        );
        assert!(
            standalone
                .join("sources/spec_model_fallback.move")
                .is_file()
                || standalone
                    .join("sources/spec_cetus_shift_001.move")
                    .is_file()
        );

        let _ = std::fs::remove_dir_all(&spec_dir);
        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_f1_f2_no_silent_mock_fallback_and_nonvacuous_specs() {
        // F1: Production NAVI or Scallop targets without a dedicated companion spec must NEVER resolve to navi_prime_mock_specs
        let prod_navi = Path::new("/srv/shadow/prod/move_targets/navi_prime");
        let resolved_navi = VmExecutionBridge::resolve_spec_companion_package(prod_navi);
        assert!(
            !resolved_navi
                .to_string_lossy()
                .to_lowercase()
                .contains("mock"),
            "Production target must never silently fall back to navi_prime_mock_specs"
        );
        let prod_scallop = Path::new("/srv/shadow/prod/move_targets/scallop_protocol");
        let resolved_scallop = VmExecutionBridge::resolve_spec_companion_package(prod_scallop);
        assert_eq!(resolved_scallop, prod_scallop);

        // Calibration classification must label _mock and _defensive_audit as CALIBRATION_HARNESS
        assert_eq!(
            VmExecutionBridge::classify_prover_spec_provenance(
                Path::new("packages/navi_prime_defensive_audit"),
                Path::new("packages/navi_prime_defensive_audit")
            ),
            "CALIBRATION_HARNESS"
        );
        assert_eq!(
            VmExecutionBridge::classify_prover_spec_provenance(
                Path::new("packages/navi_prime_mock"),
                Path::new("packages/navi_prime_mock_specs")
            ),
            "CALIBRATION_HARNESS"
        );

        // F2: Generated oracle, liquidation, and solvency specs must not contain vacuous requires(P) -> ensures(P) tautologies
        let base = std::env::temp_dir().join(format!("shadow_f2_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(base.join("sources")).unwrap();
        std::fs::write(
            base.join("Move.toml"),
            "[package]\nname = \"x_oracle\"\nversion = \"0.1.0\"\n",
        )
        .unwrap();
        std::fs::write(
            base.join("sources/oracle.move"),
            "module x_oracle::oracle {}\n",
        )
        .unwrap();

        let oracle_spec_dir = VmExecutionBridge::generate_dynamic_companion_spec_package(
            &base,
            "x_oracle",
            "oracle",
            "update_price",
            "ORACLE_FRESH_001",
            "pyth oracle lag",
        )
        .unwrap();
        let oracle_src =
            std::fs::read_to_string(oracle_spec_dir.join("sources/spec_oracle_fresh_001.move"))
                .unwrap();
        assert!(!oracle_src.contains("requires((clock_ms - publish_ms) <= 15000);"));
        assert!(oracle_src.contains("conservative_bid"));
        assert!(oracle_src.contains("[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]"));

        let liq_spec_dir = VmExecutionBridge::generate_dynamic_companion_spec_package(
            &base,
            "suilend",
            "lending_market",
            "liquidate",
            "LIQ_DUST_001",
            "dust liquidation",
        )
        .unwrap();
        let liq_src =
            std::fs::read_to_string(liq_spec_dir.join("sources/spec_liq_dust_001.move")).unwrap();
        assert!(!liq_src.contains("requires(post_debt == 0 || post_debt >= min_dust);"));
        assert!(liq_src.contains("effective_repay"));
        assert!(liq_src.contains("ensures(post_debt == 0u64 || post_debt >= min_dust);"));

        let _ = std::fs::remove_dir_all(&oracle_spec_dir);
        let _ = std::fs::remove_dir_all(&liq_spec_dir);
        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_mainnet_target_resolution_and_targeted_compact_seed_matching() {
        let base =
            std::env::temp_dir().join(format!("shadow_mainnet_seed_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let vm_targets = base.join("move_targets");
        std::fs::create_dir_all(vm_targets.join("navi_prime")).unwrap();
        std::fs::create_dir_all(vm_targets.join("suilend")).unwrap();
        std::fs::write(
            vm_targets.join("navi_prime").join("Move.toml"),
            "[package]\nname = \"navi_prime\"\n",
        )
        .unwrap();
        std::fs::write(
            vm_targets.join("suilend").join("Move.toml"),
            "[package]\nname = \"suilend\"\n",
        )
        .unwrap();

        let navi = VmExecutionBridge::resolve_target_package_and_snapshot_with_vm_root(
            "NAVI_Prime",
            Path::new("packages/navi_prime_mock"),
            &vm_targets,
        );
        assert_eq!(navi.package_path, vm_targets.join("navi_prime"));

        let navi_audit = VmExecutionBridge::resolve_target_package_and_snapshot_with_vm_root(
            "navi_prime_defensive_audit",
            Path::new("packages/navi_prime_mock"),
            &vm_targets,
        );
        assert!(navi_audit
            .package_path
            .to_string_lossy()
            .contains("navi_prime_defensive_audit"));

        let suilend = VmExecutionBridge::resolve_target_package_and_snapshot_with_vm_root(
            "Suilend",
            Path::new("packages/shadow_canary_pkg"),
            &vm_targets,
        );
        assert_eq!(suilend.package_path, vm_targets.join("suilend"));

        let snap = base.join("snap");
        let crashes = snap.join("crashes");
        std::fs::create_dir_all(&crashes).unwrap();
        std::fs::write(
            crashes.join("0.bin"),
            b"LIBAFL\x00\x01module=unrelated;fn=noop;pad=1234567890",
        )
        .unwrap();
        std::fs::write(
            crashes.join("1.bin"),
            b"LIBAFL\x00\x01module=lending_market;fn=liquidate;tag=prod",
        )
        .unwrap();
        std::fs::write(
            crashes.join("5578.bin"),
            b"LIBAFL\x00\x01module=lending_market;fn=liquidate;suite=isolated_markets",
        )
        .unwrap();
        std::fs::write(crashes.join("9999.json"), r#"{"sequence":{"inputs":[],"commands":[]},"module":"lending_market","fn":"liquidate"}"#).unwrap();

        let matched = VmExecutionBridge::find_compact_replay_seed_for_target(
            &snap,
            "lending_market",
            "liquidate",
        )
        .unwrap();
        assert_eq!(matched.file_name().and_then(|n| n.to_str()), Some("1.bin"));

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_graphql_deployment_and_expanded_protocol_prefixes() {
        let deepbook_prefs =
            VmExecutionBridge::protocol_mainnet_mv_prefixes(Path::new("/tmp/deepbook"));
        assert!(deepbook_prefs.contains(&"0xe0917b74"));
        assert!(deepbook_prefs.contains(&"0x0625dc2c"));
        assert!(deepbook_prefs.contains(&"0x0e735f8c"));

        let cetus_prefs =
            VmExecutionBridge::protocol_mainnet_mv_prefixes(Path::new("/tmp/cetus_clmm"));
        assert!(cetus_prefs.contains(&"0x75b2e9ec"));
        assert!(cetus_prefs.contains(&"0x260693ec"));

        let pyth_prefs = VmExecutionBridge::protocol_mainnet_mv_prefixes(Path::new("/tmp/pyth"));
        assert!(pyth_prefs.contains(&"0x00b53b0f"));

        let args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiFuzz,
            Path::new("/tmp/pkg"),
            &MovyExecutionOptions {
                graphql_deployment: true,
                disable_dependency_checks: true,
                ..Default::default()
            },
        )
        .unwrap();
        assert!(args.contains(&"--graphql-deployment".to_string()));
        assert!(!args.contains(&"-f".to_string()));
    }

    #[test]
    fn test_resolve_target_typus_nemo_haedal_volo_and_bucket_isolation() {
        let base =
            std::env::temp_dir().join(format!("shadow_target_arms_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let vm_targets = base.join("move_targets");
        for dir in ["typus", "nemo", "haedal", "volo"] {
            std::fs::create_dir_all(vm_targets.join(dir)).unwrap();
            std::fs::write(
                vm_targets.join(dir).join("Move.toml"),
                format!("[package]\nname = \"{}\"\n", dir),
            )
            .unwrap();
        }

        for proto in ["typus", "nemo", "haedal", "volo"] {
            let resolved = VmExecutionBridge::resolve_target_package_and_snapshot_with_vm_root(
                proto,
                Path::new("packages/navi_prime_mock"),
                &vm_targets,
            );
            assert_eq!(resolved.target_name, proto);
            assert_ne!(resolved.target_name, "cetus_clmm");
            assert_eq!(resolved.package_path, vm_targets.join(proto));
        }

        // Bucket must resolve to bucket and never fall back to Scallop's external_frameworks/sui-lending-protocol/contracts
        let bucket = VmExecutionBridge::resolve_target_package_and_snapshot_with_vm_root(
            "Bucket",
            Path::new("packages/navi_prime_mock"),
            &vm_targets,
        );
        assert_eq!(bucket.target_name, "bucket");
        assert!(
            !bucket
                .package_path
                .to_string_lossy()
                .contains("sui-lending-protocol"),
            "bucket must never fall back to Scallop sui-lending-protocol: {:?}",
            bucket.package_path
        );

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_bounded_movy_replay_seed_keeps_env_bin_when_meta_oversized() {
        let base =
            std::env::temp_dir().join(format!("shadow_bounded_replay_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(&base).unwrap();

        let seed = base.join("seed.bcs");
        let env_bin = base.join("env.bin");
        let oversized_meta = base.join("fuzz_meta.json");
        std::fs::write(&seed, b"SEED_PAYLOAD_0123456789ABCDEF0123456789").unwrap();
        std::fs::write(&env_bin, b"ENV_SNAPSHOT_COMPACT").unwrap();
        {
            let f = std::fs::File::create(&oversized_meta).unwrap();
            f.set_len(51 * 1024 * 1024).unwrap();
        }

        let args = VmExecutionBridge::build_bounded_movy_replay_seed_args(
            &base,
            &seed,
            Some(&env_bin),
            Some(&oversized_meta),
        );
        assert_eq!(args[0], "sui");
        assert_eq!(args[1], "replay-seed");
        assert!(
            args.windows(2)
                .any(|w| w[0] == "-e" && w[1].contains("env.bin")),
            "oversized fuzz_meta.json must preserve -e <env.bin> when <500MB snapshot exists: {:?}",
            args
        );
        assert!(
            !args.iter().any(|a| a.contains("fuzz_meta.json")),
            "oversized >50MB fuzz_meta.json must not be passed: {:?}",
            args
        );

        // When no usable env.bin exists either, fall back cleanly with --checkpoint and --epoch
        let fallback_args = VmExecutionBridge::build_bounded_movy_replay_seed_args(
            Path::new("/tmp/missing_pkg_dir"),
            &seed,
            None,
            Some(&oversized_meta),
        );
        assert!(fallback_args.contains(&"--checkpoint".to_string()));
        assert!(fallback_args.contains(&"--epoch".to_string()));

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_movy_fuzzer_args_include_extra_sources_when_oracle_exists() {
        let base = std::env::temp_dir().join(format!(
            "shadow_extra_sources_oracle_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&base);
        let oracle_dir = base.join("oracles");
        std::fs::create_dir_all(&oracle_dir).unwrap();
        let pkg_dir = base.join("cetus_pkg");
        std::fs::create_dir_all(&pkg_dir).unwrap();
        std::fs::write(
            pkg_dir.join("Move.toml"),
            "[package]\nname = \"cetus_clmm\"\n",
        )
        .unwrap();

        let ctx = ResolvedTargetContext {
            target_name: "cetus_clmm".to_string(),
            package_path: pkg_dir,
            snapshot_dir: None,
            env_bin_path: None,
            fuzz_meta_path: None,
            seed_path: None,
            parallax_rpc: "http://127.0.0.1:9005".to_string(),
            checkpoint: 341_905_794,
        };

        let oracle_file = oracle_dir.join("shadow_oracle_cetus_clmm.move");
        std::fs::write(&oracle_file, "module shadow::oracle_cetus {}\n").unwrap();

        let args_with_oracle =
            VmExecutionBridge::build_movy_fuzzer_args_for_context(&ctx, 60, Some(&oracle_file))
                .expect("build_movy_fuzzer_args_for_context should succeed with explicit oracle");
        assert!(
            args_with_oracle
                .windows(2)
                .any(|w| w[0] == "--extra-sources" && w[1] == oracle_file.display().to_string()),
            "expected --extra-sources <oracle_path> in movy sui fuzz args: {:?}",
            args_with_oracle
        );

        let missing_oracle = oracle_dir.join("nonexistent_oracle.move");
        let resolved_missing = VmExecutionBridge::resolve_extra_oracle_sources_for_target(
            "nonexistent_pkg_xyz",
            Some(&missing_oracle),
        );
        assert!(resolved_missing.is_empty());

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_all_10_movy_subcommands_builders_and_guardrails() {
        // 1. analysis call-graph & type-graph via unified wrapper
        let cg = VmExecutionBridge::build_movy_graph_analysis_args(
            MovySubcommand::AnalysisCallGraph,
            "data/targets/*.mv",
            Path::new("/tmp/cg.dot"),
        )
        .expect("call-graph args");
        assert_eq!(
            cg,
            vec![
                "analysis",
                "call-graph",
                "--modules",
                "data/targets/*.mv",
                "--output",
                "/tmp/cg.dot"
            ]
        );

        let tg = VmExecutionBridge::build_movy_graph_analysis_args(
            MovySubcommand::AnalysisTypeGraph,
            "data/targets/*.mv",
            Path::new("/tmp/tg.dot"),
        )
        .expect("type-graph args");
        assert_eq!(
            tg,
            vec![
                "analysis",
                "type-graph",
                "--modules",
                "data/targets/*.mv",
                "--output",
                "/tmp/tg.dot"
            ]
        );
        assert!(VmExecutionBridge::build_movy_graph_analysis_args(
            MovySubcommand::SuiFuzz,
            "data/targets/*.mv",
            Path::new("/tmp/bad.dot"),
        )
        .is_err());

        // 2. sui trace-tx
        let trace_args = VmExecutionBridge::build_movy_trace_tx_args("9xDigestSample123", true)
            .expect("trace-tx args");
        assert_eq!(
            trace_args,
            vec![
                "sui",
                "trace-tx",
                "--tx",
                "9xDigestSample123",
                "--sequence",
                "--trace"
            ]
        );
        assert!(VmExecutionBridge::build_movy_trace_tx_args("   ", false).is_err());

        // 3. sui build-deploy (offline EmptyStore only, rejects --graphql and remote RPC)
        let deploy_opts = MovyExecutionOptions {
            checkpoint: Some(339_738_000),
            disable_dependency_checks: true,
            ..Default::default()
        };
        let deploy_args = VmExecutionBridge::build_movy_build_deploy_args(
            Path::new("packages/cetus_clmm"),
            &deploy_opts,
        )
        .expect("build-deploy args");
        assert_eq!(&deploy_args[..2], &["sui", "build-deploy"]);
        assert!(deploy_args
            .windows(2)
            .any(|w| w == ["-l", "packages/cetus_clmm"]));
        assert!(!deploy_args.contains(&"--graphql".to_string()));

        let remote_deploy = MovyExecutionOptions {
            rpc_endpoint: Some("https://fullnode.mainnet.sui.io:443".to_string()),
            ..Default::default()
        };
        assert!(VmExecutionBridge::build_movy_build_deploy_args(
            Path::new("packages/cetus_clmm"),
            &remote_deploy,
        )
        .is_err());

        let gql_deploy = MovyExecutionOptions {
            graphql: true,
            ..Default::default()
        };
        assert!(VmExecutionBridge::build_movy_build_deploy_args(
            Path::new("packages/cetus_clmm"),
            &gql_deploy,
        )
        .is_err());

        // 4. Verify all 10 MovySubcommand::ALL variants have working CLI argument builders
        for sub in MovySubcommand::ALL {
            let built = match sub {
                MovySubcommand::SuiReplaySeed => VmExecutionBridge::build_movy_replay_seed_args(
                    Path::new("/tmp/seed.json"),
                    Some(Path::new("/tmp/env.bin")),
                    Some(Path::new("/tmp/fuzz_meta.json")),
                    Some(Path::new("packages/cetus_clmm")),
                ),
                MovySubcommand::SuiTraceTx => {
                    VmExecutionBridge::build_movy_trace_tx_args("DigestABC", false).unwrap()
                }
                MovySubcommand::SuiBuildDeploy => VmExecutionBridge::build_movy_build_deploy_args(
                    Path::new("packages/cetus_clmm"),
                    &deploy_opts,
                )
                .unwrap(),
                MovySubcommand::AnalysisCallGraph | MovySubcommand::AnalysisTypeGraph => {
                    VmExecutionBridge::build_movy_graph_analysis_args(
                        sub,
                        "packages/cetus_clmm/*.mv",
                        Path::new("/tmp/graph.dot"),
                    )
                    .unwrap()
                }
                _ => VmExecutionBridge::build_movy_cmd_args(
                    sub,
                    Path::new("packages/cetus_clmm"),
                    &MovyExecutionOptions {
                        rpc_endpoint: Some("http://127.0.0.1:9002".to_string()),
                        out_dir: Some(PathBuf::from("/tmp/out")),
                        ..Default::default()
                    },
                )
                .unwrap(),
            };
            assert_eq!(&built[..2], &sub.cli_subcommand_tokens());
        }
    }

    #[test]
    fn test_discover_subpackages_with_move_toml_and_knowdit_parser_args() {
        let root = std::env::temp_dir().join(format!("shadow_subpkg_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let pkg_a = root.join("packages").join("alpha");
        let pkg_b = root.join("packages").join("beta");
        std::fs::create_dir_all(pkg_a.join("sources")).unwrap();
        std::fs::create_dir_all(pkg_b.join("sources")).unwrap();
        std::fs::write(pkg_a.join("Move.toml"), "[package]\nname = \"alpha\"\n").unwrap();
        std::fs::write(pkg_b.join("Move.toml"), "[package]\nname = \"beta\"\n").unwrap();

        let subs = VmExecutionBridge::discover_subpackages_with_move_toml(&root);
        assert_eq!(
            subs.len(),
            2,
            "must discover both sub-packages deterministically"
        );
        assert!(subs[0].ends_with("alpha"));
        assert!(subs[1].ends_with("beta"));

        // Compiled bytecode dir resolution for knowdit-parser --path <dir> detector
        let bc_dir = pkg_a.join("build").join("alpha").join("bytecode_modules");
        std::fs::create_dir_all(&bc_dir).unwrap();
        // Genuine Move magic header 0xa11ceb0b
        std::fs::write(
            bc_dir.join("pool.mv"),
            [0xa1u8, 0x1c, 0xeb, 0x0b, 0x06, 0x00, 0x00, 0x00],
        )
        .unwrap();
        let knowdit_args = VmExecutionBridge::build_knowdit_parser_args(&pkg_a);
        assert_eq!(knowdit_args[0], "--path");
        assert!(
            knowdit_args[1].contains("bytecode_modules"),
            "knowdit-parser must target compiled bytecode_modules dir, got {:?}",
            knowdit_args
        );
        assert_eq!(knowdit_args[2], "detector");

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn test_pkg126_movy_cli_flags_onchains_separation_and_witness_handoff() {
        let opts = MovyExecutionOptions {
            rpc_endpoint: Some("http://127.0.0.1:9002".to_string()),
            onchain_packages: vec!["0xabc".to_string()],
            include_types: vec!["0x2::coin::Coin".to_string()],
            exclude_types: vec!["0x2::clock::Clock".to_string()],
            exclude_functions: vec!["0xabc::admin::init".to_string()],
            object_mappings: vec![MovyObjectMapping {
                move_type: "0x2::sui::SUI".to_string(),
                object_id: "0x999".to_string(),
            }],
            typed_bug_abort: true,
            lcov: Some(PathBuf::from("/tmp/cov.lcov")),
            ..Default::default()
        };
        let fuzz_args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiFuzz,
            Path::new("dummy/pkg"),
            &opts,
        )
        .unwrap();
        assert!(fuzz_args.windows(2).any(|w| w == ["--onchains", "0xabc"]));
        assert!(
            !fuzz_args.contains(&"-l".to_string()),
            "--onchains and -l must be cleanly separated"
        );
        assert!(fuzz_args
            .windows(2)
            .any(|w| w == ["--include-types", "0x2::coin::Coin"]));
        assert!(fuzz_args
            .windows(2)
            .any(|w| w == ["--exclude-types", "0x2::clock::Clock"]));
        assert!(fuzz_args
            .windows(2)
            .any(|w| w == ["--exclude-functions", "0xabc::admin::init"]));
        // PKG-162 (Astra-P0, Coordinator 2026-12-29): --object-mapping is sui-test-only
        // and must NEVER appear on a `movy sui fuzz` command line.
        assert!(!fuzz_args.contains(&"--object-mapping".to_string()));
        assert!(fuzz_args.contains(&"--typed-bug-abort".to_string()));
        assert!(fuzz_args
            .windows(2)
            .any(|w| w == ["--lcov", "/tmp/cov.lcov"]));

        // SuiTest --machine-output + SuiTraceTx --sequence
        let test_opts = MovyExecutionOptions {
            machine_output: Some(PathBuf::from("/tmp/report.json")),
            trace_sequence: true,
            tx_digest: Some("0xtxdigest".to_string()),
            object_mappings: vec![MovyObjectMapping {
                move_type: "0x2::sui::SUI".to_string(),
                object_id: "0x999".to_string(),
            }],
            ..Default::default()
        };
        let test_args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiTest,
            Path::new("dummy/pkg"),
            &test_opts,
        )
        .unwrap();
        assert!(test_args
            .windows(2)
            .any(|w| w == ["--machine-output", "/tmp/report.json"]));
        // PKG-162: --object-mapping belongs on `movy sui test` (positive case).
        assert!(test_args
            .windows(2)
            .any(|w| w == ["--object-mapping", "0x2::sui::SUI/0x999"]));
        // PKG-162 (Astra-P0): every other subcommand must NEVER carry --object-mapping.
        for sub in [
            MovySubcommand::SuiFuzzOne,
            MovySubcommand::SuiReplaySeed,
            MovySubcommand::SuiStaticAnalysis,
            MovySubcommand::SuiTraceTx,
            MovySubcommand::SuiBuildDeploy,
            MovySubcommand::AnalysisExportRepoInfo,
            MovySubcommand::AnalysisCallGraph,
            MovySubcommand::AnalysisTypeGraph,
        ] {
            if let Ok(args) =
                VmExecutionBridge::build_movy_cmd_args(sub, Path::new("dummy/pkg"), &test_opts)
            {
                assert!(
                    !args.contains(&"--object-mapping".to_string()),
                    "{:?} must never carry --object-mapping",
                    sub
                );
            }
        }
        let trace_args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiTraceTx,
            Path::new("dummy/pkg"),
            &test_opts,
        )
        .unwrap();
        assert!(trace_args.contains(&"--sequence".to_string()));
        assert!(trace_args.contains(&"--trace".to_string()));

        // Concolic fuzz-one fallback emits ONLY valid SuiFuzzOneArgs flags + --trace (no --flash-wrapper/--pyth-vaa-prefix/--typed-bug-abort)
        let ctx = ResolvedTargetContext {
            target_name: "cetus_clmm".to_string(),
            package_path: PathBuf::from("dummy/cetus"),
            snapshot_dir: None,
            env_bin_path: None,
            fuzz_meta_path: None,
            seed_path: None,
            parallax_rpc: "http://127.0.0.1:9002".to_string(),
            checkpoint: 341_905_794,
        };
        let (concolic_args, _) = VmExecutionBridge::resolve_concolic_invocation(&ctx);
        assert_eq!(concolic_args[0], "sui");
        assert_eq!(concolic_args[1], "fuzz-one");
        assert!(concolic_args.contains(&"--trace".to_string()));
        assert!(!concolic_args.contains(&"--flash-wrapper".to_string()));
        assert!(!concolic_args.contains(&"--pyth-vaa-prefix".to_string()));
        assert!(!concolic_args.contains(&"--typed-bug-abort".to_string()));

        // MoveScanner native CLI args must use --path <pkg> detector (NEVER --scan), and --skip-build when bytecode_modules exists
        // PKG-162: environment-independent fixture — the production
        // /srv/shadow/ref path may contain a REAL bytecode_modules dir on the
        // verify VMs, which correctly switches the builder to
        // --path <pkg>/bytecode_modules --skip-build and broke the old assert.
        let ms_root = std::env::temp_dir().join(format!("shadow_ms_plain_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&ms_root);
        std::fs::create_dir_all(&ms_root).unwrap();
        let ms_args = VmExecutionBridge::build_move_scanner_native_args(
            &ms_root,
            Some(Path::new("/tmp/ms.json")),
        );
        assert!(!ms_args.contains(&"--scan".to_string()));
        assert!(ms_args
            .windows(2)
            .any(|w| w == ["--path", &ms_root.display().to_string()]));
        assert!(!ms_args.contains(&"--skip-build".to_string()));
        assert_eq!(ms_args.last().map(|s| s.as_str()), Some("detector"));
        let _ = std::fs::remove_dir_all(&ms_root);

        let ms_bc_root = std::env::temp_dir().join(format!("shadow_ms_bc_{}", std::process::id()));
        let ms_bc_dir = ms_bc_root.join("bytecode_modules");
        std::fs::create_dir_all(&ms_bc_dir).unwrap();
        let ms_bc_args = VmExecutionBridge::build_move_scanner_native_args(
            &ms_bc_root,
            Some(Path::new("/tmp/ms_bc.json")),
        );
        assert!(ms_bc_args
            .windows(2)
            .any(|w| w == ["--path", &ms_bc_dir.display().to_string()]));
        assert!(ms_bc_args.contains(&"--skip-build".to_string()));
        assert_eq!(ms_bc_args.last().map(|s| s.as_str()), Some("detector"));
        let _ = std::fs::remove_dir_all(&ms_bc_root);

        // Unique worker_out directories on consecutive build_movy_fuzzer_args_for_context calls
        let args1 = VmExecutionBridge::build_movy_fuzzer_args_for_context(&ctx, 60, None).unwrap();
        let args2 = VmExecutionBridge::build_movy_fuzzer_args_for_context(&ctx, 60, None).unwrap();
        let out1 = args1
            .windows(2)
            .find(|w| w[0] == "-o")
            .map(|w| w[1].clone())
            .unwrap();
        let out2 = args2
            .windows(2)
            .find(|w| w[0] == "-o")
            .map(|w| w[1].clone())
            .unwrap();
        assert_ne!(out1, out2, "worker_out must be unique per invocation");

        // Clap boolean env pairs must strictly emit "true" (never "1")
        let env_pairs = VmExecutionBridge::movy_force_removal_env_pairs();
        assert_eq!(
            env_pairs,
            [
                ("MOVY_FORCE_REMOVAL", "true"),
                ("MOVY_FORCE_REMOVAl", "true")
            ]
        );

        // Skry wrapper args must pass target path directly as args[0], NEVER "analyze"
        let skry_args = VmExecutionBridge::build_skry_wrapper_args(
            Path::new("/srv/shadow/ref/move_targets/aftermath"),
            Path::new("/tmp/skry_run"),
            Path::new("/tmp/skry_run/facts"),
            Path::new("/tmp/skry_run/cap_graph"),
            None,
        );
        assert_ne!(
            skry_args[0], "analyze",
            "skry CLI does not take an analyze subcommand"
        );
        assert!(skry_args.contains(&"/srv/shadow/ref/move_targets/aftermath".to_string()));

        // Concolic seed scanner must skip .json SAT seeds and accept binary LibAFL seeds
        let seed_base =
            std::env::temp_dir().join(format!("shadow_concolic_bin_seed_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&seed_base);
        let seeds_dir = seed_base.join("seeds");
        std::fs::create_dir_all(&seeds_dir).unwrap();
        std::fs::write(
            seeds_dir.join("sat_seed.json"),
            r#"{"sequence":{"inputs":[],"commands":[]},"display":"sat_json"}"#,
        )
        .unwrap();
        assert!(
            VmExecutionBridge::find_compact_replay_seed_for_target(&seed_base, "", "").is_none(),
            "JSON SAT seeds must be skipped for movy sui replay-seed"
        );
        std::fs::write(seeds_dir.join("libafl_seed_0001"), vec![0xA1u8; 64]).unwrap();
        let bin_seed = VmExecutionBridge::find_compact_replay_seed_for_target(&seed_base, "", "");
        assert!(bin_seed.is_some(), "binary LibAFL seed must be accepted");
        let _ = std::fs::remove_dir_all(&seed_base);

        // Atomic tmp+rename solver_witnesses.json -> movy_control_<target>.json handoff
        let base =
            std::env::temp_dir().join(format!("shadow_witness_handoff_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(&base).unwrap();
        let witnesses_path = base.join("solver_witnesses.json");
        std::fs::write(
            &witnesses_path,
            r#"[{"target":"cetus_clmm","function":"cetus_clmm::pool::swap","bcs_hex":"deadbeef"}]"#,
        )
        .unwrap();
        let ctrl_path = VmExecutionBridge::handoff_solver_witnesses_to_movy_control(
            &base,
            "cetus_clmm",
            &witnesses_path,
        )
        .expect("witness handoff must succeed");
        assert!(ctrl_path.is_file());
        let ctrl_txt = std::fs::read_to_string(&ctrl_path).unwrap();
        assert!(ctrl_txt.contains("cetus_clmm::pool::swap"));
        assert!(ctrl_txt.contains("deadbeef"));
        let _ = std::fs::remove_dir_all(&base);

        // (a) MoveScanner 6-IR printer args
        for ir in VmExecutionBridge::MOVE_SCANNER_IR_TYPES {
            let ir_args = VmExecutionBridge::build_move_scanner_ir_printer_args(
                Path::new("/srv/shadow/ref/move_targets/cetus_clmm"),
                ir,
                Some(Path::new("/tmp/ir.json")),
            );
            assert!(ir_args.windows(2).any(|w| w == ["printer", "-i"]));
            assert!(ir_args.contains(&ir.to_string()));
        }

        // (b) Knowdit Neo4j override
        std::env::set_var("SHADOW_KNOWDIT_NO_NEO4J", "1");
        assert!(VmExecutionBridge::knowdit_should_disable_neo4j());
        std::env::remove_var("SHADOW_KNOWDIT_NO_NEO4J");

        // (c) Skry [LLM] rule discovery & --suppress-rule injection
        let skry_rules =
            std::env::temp_dir().join(format!("shadow_skry_rules_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&skry_rules);
        std::fs::create_dir_all(&skry_rules).unwrap();
        std::fs::write(
            skry_rules.join("llm_audit_rule.hy"),
            "; [LLM] \"llm-oracle-check\"\n(defn run [] nil)\n",
        )
        .unwrap();
        let llm_rules = VmExecutionBridge::discover_skry_llm_rule_names(&skry_rules);
        assert_eq!(llm_rules, vec!["llm-oracle-check".to_string()]);
        let _ = std::fs::remove_dir_all(&skry_rules);

        // (d) cvl-move-proto summary detection
        let cvl = VmExecutionBridge::detect_cvl_move_proto_summaries("v: &vector<u64>, df: &UID");
        assert!(cvl.contains(&"certora::std_vector_summaries"));
    }

    #[test]
    fn test_pkg132_non_target_bound_spec_quarantined_out_of_prover_specs() {
        let missing = std::env::temp_dir().join(format!(
            "shadow_pkg132_missing_target_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&missing);
        let spec_dir = VmExecutionBridge::generate_dynamic_companion_spec_package(
            &missing,
            "pkg132_orphan_proto",
            "orphan_mod",
            "missing_fn",
            "PROP_ORPHAN_001",
            "orphan fallback must be quarantined",
        )
        .expect("generate quarantined model spec");
        let spec_str = spec_dir.to_string_lossy().replace('\\', "/");
        assert!(
            spec_str.contains("model_specs_quarantine"),
            "non-target-bound spec must route to quarantine, got: {spec_str}"
        );
        assert!(
            !spec_str.contains("/prover_specs/"),
            "non-target-bound spec must NOT be written into prover_specs/, got: {spec_str}"
        );
        assert!(!VmExecutionBridge::companion_spec_is_target_bound(
            &spec_dir
        ));
        let move_toml = std::fs::read_to_string(spec_dir.join("Move.toml")).unwrap();
        assert!(move_toml.contains("[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]"));
        let _ = std::fs::remove_dir_all(&spec_dir);
    }

    #[test]
    fn test_pkg132_resolve_canonical_target_pkg_dir_prefers_valid_local_deps() {
        let root =
            std::env::temp_dir().join(format!("shadow_pkg132_canon_root_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let proto_dir = root.join("targets").join("my_proto");
        std::fs::create_dir_all(proto_dir.join("sources")).unwrap();
        std::fs::write(
            proto_dir.join("Move.toml"),
            "[package]\nname = \"my_proto\"\nversion = \"0.0.1\"\n\n[dependencies]\n",
        )
        .unwrap();
        let resolved = VmExecutionBridge::resolve_canonical_target_pkg_dir(
            Path::new("nonexistent_slug"),
            "my_proto",
            &root.to_string_lossy(),
        );
        assert_eq!(resolved, proto_dir);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn test_pkg161_quarantine_model_specs_detected_and_refused() {
        // PKG-161-STAGE-B: quarantine detection covers POSIX and Windows path forms
        assert!(VmExecutionBridge::path_is_quarantined_model_spec(
            Path::new("/srv/shadow/prod/tmp_prover/model_specs_quarantine/cetus_clmm_math",)
        ));
        assert!(VmExecutionBridge::path_is_quarantined_model_spec(
            Path::new("C:\\srv\\shadow\\tmp_prover\\model_specs_quarantine\\pkg",)
        ));
        // genuinely target-bound prover_specs paths are NEVER excluded
        assert!(!VmExecutionBridge::path_is_quarantined_model_spec(
            Path::new("/srv/shadow/prod/prover_specs/deepbook",)
        ));
        assert!(!VmExecutionBridge::path_is_quarantined_model_spec(
            Path::new("/srv/shadow/prod/targets/cetus_clmm",)
        ));
    }

    #[tokio::test]
    async fn test_pkg161_prover_never_executes_quarantine_paths() {
        // PKG-161-STAGE-B hard gate at the single chokepoint every prover caller
        // goes through: a quarantine package_path is refused with a TYPED SKIP
        // result (exit_code 0 + QUARANTINE_EXCLUDED marker, duration 0) — the
        // sui-prover binary is never spawned, there is no exit(2)/panic path.
        let res = VmExecutionBridge::run_sui_prover_cli_with_options(
            Path::new("/srv/shadow/prod/tmp_prover/model_specs_quarantine/cetus_clmm_math"),
            None,
            &SuiProverRunOptions::default(),
        )
        .await
        .expect("typed quarantine skip result, not an error");
        assert_eq!(res.exit_code, 0);
        assert!(res.stdout.contains("QUARANTINE_EXCLUDED"), "{}", res.stdout);
        assert_eq!(res.duration_ms, 0);

        // the companion form is refused too (package_path clean, companion quarantined)
        let res2 = VmExecutionBridge::run_sui_prover_cli_with_options(
            Path::new("/srv/shadow/prod/targets/cetus_clmm"),
            Some(Path::new(
                "/srv/shadow/prod/tmp_prover/model_specs_quarantine/x",
            )),
            &SuiProverRunOptions::default(),
        )
        .await
        .expect("typed quarantine skip result, not an error");
        assert!(
            res2.stdout.contains("QUARANTINE_EXCLUDED"),
            "{}",
            res2.stdout
        );
        assert_eq!(res2.duration_ms, 0);
    }

    #[test]
    fn test_pkg161_discovery_never_yields_nested_quarantine_packages() {
        // clean root with a real sub-package AND a nested quarantine package:
        // discovery must return ONLY the clean package (0 quarantine spawns possible).
        let root = std::env::temp_dir().join(format!("shadow_pkg161_disc_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let clean = root.join("targets").join("cetus_clmm");
        std::fs::create_dir_all(clean.join("sources")).unwrap();
        std::fs::write(
            clean.join("Move.toml"),
            "[package]\nname = \"cetus_clmm\"\nversion = \"0.0.1\"\n\n[dependencies]\n",
        )
        .unwrap();
        let quarantined = root
            .join("tmp_prover")
            .join("model_specs_quarantine")
            .join("cetus_clmm_math");
        std::fs::create_dir_all(quarantined.join("sources")).unwrap();
        std::fs::write(
            quarantined.join("Move.toml"),
            "[package]\nname = \"cetus_clmm_math\"\nversion = \"0.0.1\"\n\n[dependencies]\n",
        )
        .unwrap();
        let subs = VmExecutionBridge::discover_subpackages_with_move_toml(&root);
        let sub_strs: Vec<String> = subs.iter().map(|p| p.display().to_string()).collect();
        assert!(
            !sub_strs
                .iter()
                .any(|s| s.contains("model_specs_quarantine")),
            "quarantine package discovered: {sub_strs:?}"
        );
        assert!(
            subs.iter().any(|p| p.ends_with("targets/cetus_clmm")),
            "clean target_bound package must stay discoverable: {sub_strs:?}"
        );
        // a quarantine ROOT yields ZERO packages at all
        let direct = VmExecutionBridge::discover_subpackages_with_move_toml(&quarantined);
        assert!(direct.is_empty(), "quarantine root must yield 0 packages");
        let _ = std::fs::remove_dir_all(&root);
    }
}
