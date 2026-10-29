//! Unified Framework Adapters & 5-Knowledge-Store Router.
//!
//! Exposes unified execution harnesses for all 10 analysis frameworks:
//! - Belobog (Concolic PTB Fuzzer)
//! - Movy (MoveBit Mutation Fuzzer)
//! - Sui Move Prover (Asymptotic Deductive Prover)
//! - Boogie (Verification Intermediate Representation)
//! - Z3 & cvc5 (SMT-LIB2 Dual-Solver)
//! - Certora cvlm (Rule-based Prover)
//! - Revela / Revela_Sui (Bytecode Decompiler)
//! - PARALLAX / sui-fork (5,000 dry-runs/s Replay Superposition Engine)
//! - Skry / tree-sitter-move (Source CPG Parser)
//! - Sui gRPC / GraphQL EDSS (Event-Driven Streaming Sensor)
//!
//! Automatically dispatches and maps raw outputs into the 5 separated Knowledge Stores:
//! - DokuwissenStore
//! - CodewissenStore
//! - LaufzeitwissenStore
//! - VerifikationswissenStore
//! - GraphwissenStore

use serde::{Deserialize, Serialize};
use std::collections::HashMap;

use crate::result_schema::{ExecutionStatus, NormalizedResult, PropertyStatus};
use crate::scheduler::ToolArm;

/// The 5 Separated Knowledge Stores defined in Project SHADOW Architecture.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum KnowledgeStoreClass {
    Dokuwissen,
    Codewissen,
    Laufzeitwissen,
    Verifikationswissen,
    Graphwissen,
}

impl KnowledgeStoreClass {
    pub fn directory_name(&self) -> &'static str {
        match self {
            KnowledgeStoreClass::Dokuwissen => "dokuwissen",
            KnowledgeStoreClass::Codewissen => "codewissen",
            KnowledgeStoreClass::Laufzeitwissen => "laufzeitwissen",
            KnowledgeStoreClass::Verifikationswissen => "verifikationswissen",
            KnowledgeStoreClass::Graphwissen => "graphwissen",
        }
    }
}

/// Generic execution payload dispatched to a remote or local framework runner.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrameworkExecutionRequest {
    pub job_id: String,
    pub target_protocol: String,
    pub target_package_id: String,
    pub target_module: String,
    pub tool: ToolArm,
    pub property_spec_id: String,
    pub oracle_harness_path: Option<String>,
    pub msl_spec_path: Option<String>,
    pub timeout_seconds: u64,
    pub ptb_max_commands: usize,
    pub simulated_oracle_lag_ms: u64,
    pub custom_cli_flags: Vec<String>,
}

/// Generic output received from a framework execution.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrameworkExecutionOutput {
    pub job_id: String,
    pub tool: ToolArm,
    pub raw_stdout: String,
    pub raw_stderr: String,
    pub exit_code: i32,
    pub duration_ms: u64,
    pub gas_consumed: Option<u64>,
    pub counterexample_trace: Option<serde_json::Value>,
    pub violated_invariants: Vec<String>,
    pub target_knowledge_store: KnowledgeStoreClass,
    pub state_divergence_detected: bool,
    pub execution_timestamp: String,
}

/// Dispatches requests to the appropriate framework and parses results into NormalizedResult.
pub struct UnifiedFrameworkController {
    pub active_runners: HashMap<ToolArm, String>,
}

impl Default for UnifiedFrameworkController {
    fn default() -> Self {
        let mut active_runners = HashMap::new();
        active_runners.insert(ToolArm::BelobogConcolic, "docker://shadow-belobog:latest".to_string());
        active_runners.insert(ToolArm::MovyFuzzer, "local://movy".to_string());
        active_runners.insert(ToolArm::SuiMoveProver, "local://sui-move-prove".to_string());
        active_runners.insert(ToolArm::Z3Cvc5Smt, "local://z3".to_string());
        active_runners.insert(ToolArm::ParallaxForkReplay, "http://10.0.1.6:8080".to_string());
        active_runners.insert(ToolArm::CertoraCvlm, "local://certora-sui".to_string());
        active_runners.insert(ToolArm::RevelaDecompile, "local://revela".to_string());
        active_runners.insert(ToolArm::SkryTreeSitter, "local://tree-sitter-move".to_string());
        active_runners.insert(ToolArm::SuiEdssSensor, "https://fullnode.mainnet.sui.io:443".to_string());

        Self { active_runners }
    }
}

impl UnifiedFrameworkController {
    /// Maps a tool arm to its designated primary knowledge store destination.
    pub fn resolve_knowledge_store(tool: ToolArm) -> KnowledgeStoreClass {
        match tool {
            ToolArm::RevelaDecompile | ToolArm::SkryTreeSitter => KnowledgeStoreClass::Codewissen,
            ToolArm::BelobogConcolic | ToolArm::MovyFuzzer | ToolArm::ParallaxForkReplay => {
                KnowledgeStoreClass::Laufzeitwissen
            }
            ToolArm::SuiMoveProver | ToolArm::Z3Cvc5Smt | ToolArm::CertoraCvlm => {
                KnowledgeStoreClass::Verifikationswissen
            }
            ToolArm::SuiEdssSensor => KnowledgeStoreClass::Graphwissen,
        }
    }

    /// Normalizes raw tool execution output into a canonical NormalizedResult.
    pub fn normalize_output(
        &self,
        req: &FrameworkExecutionRequest,
        out: &FrameworkExecutionOutput,
        secondary_tool: Option<ToolArm>,
    ) -> NormalizedResult {
        let execution_status = if out.exit_code == 0 {
            ExecutionStatus::Completed
        } else if out.duration_ms >= req.timeout_seconds * 1000 {
            ExecutionStatus::Timeout
        } else {
            ExecutionStatus::Failed
        };

        let property_status = if !out.violated_invariants.is_empty() || out.counterexample_trace.is_some() {
            PropertyStatus::ViolationCandidate
        } else if execution_status == ExecutionStatus::Completed {
            PropertyStatus::NoViolationObserved
        } else {
            PropertyStatus::Inconclusive
        };

        let dual_tool_confirmation = secondary_tool.is_some();
        let secondary_tool_str = secondary_tool.map(|t| t.name().to_string()).unwrap_or_default();

        let mut p_bounty_score = 0.0;
        if property_status == PropertyStatus::ViolationCandidate {
            p_bounty_score = 0.75;
            if dual_tool_confirmation && secondary_tool_str != req.tool.name() {
                p_bounty_score = 0.92;
            }
        }

        NormalizedResult {
            job_id: req.job_id.clone(),
            property_id: req.property_spec_id.clone(),
            execution_status,
            property_status,
            evaluated_tool: req.tool.name().to_string(),
            target_protocol: req.target_protocol.clone(),
            target_module: req.target_module.clone(),
            counterexample_witness: out.counterexample_trace.clone(),
            dual_tool_confirmation,
            secondary_tool: secondary_tool_str,
            p_bounty_score,
            target_version: "v1".to_string(),
            package_digest: req.target_package_id.clone(),
            tool_version: "1.0.0".to_string(),
            assumptions: Vec::new(),
            coverage_scope: "module_functions".to_string(),
            evidence_refs: vec![req.job_id.clone()],
            reproduction_ref: None,
            limitations: Vec::new(),
        }
    }

    /// Prepares exact CLI arguments for Belobog concolic execution.
    pub fn build_belobog_cli_args(req: &FrameworkExecutionRequest) -> Vec<String> {
        let mut args = vec![
            "--target-package-id".to_string(),
            req.target_package_id.clone(),
            "--ptb-max-commands".to_string(),
            req.ptb_max_commands.to_string(),
            "--timeout".to_string(),
            req.timeout_seconds.to_string(),
            "--type-args-depth".to_string(),
            "3".to_string(),
        ];
        if let Some(ref oracle) = req.oracle_harness_path {
            args.push("--oracle-harness".to_string());
            args.push(oracle.clone());
        }
        args.extend(req.custom_cli_flags.clone());
        args
    }

    /// Prepares exact CLI arguments for Asymptotic Sui Move Prover execution.
    pub fn build_sui_prover_cli_args(req: &FrameworkExecutionRequest) -> Vec<String> {
        let mut args = vec![
            "move".to_string(),
            "prove".to_string(),
            "--dev".to_string(),
            "--boogie-opt=/prover:z3 /timeout:30 /bv-arithmetic:true".to_string(),
        ];
        args.extend(req.custom_cli_flags.clone());
        args
    }
}
