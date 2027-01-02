//! Unified Framework Adapters & 5-Knowledge-Store Router.
//!
//! Exposes unified execution harnesses for all 10 analysis frameworks:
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
use std::path::{Path, PathBuf};

use shadow_adapter_decompiler::{AstUpgradeDiffReport, RevelaDecompilerAdapter};
use shadow_adapter_rust_fuzz::{FuzzAdapterStatus, RustFuzzRunner, RustFuzzTargetConfig};
use shadow_adapter_sui_compiler::SuiCompilerAdapter;
use shadow_adapter_sui_prover::{
    AdapterExecutionStatus as ProverAdapterStatus, SuiProverAdapter, SuiProverTelemetry,
};
use shadow_adapter_sui_simulation::{
    GrpcEndpointKind, Http2ProbeReport, SimulationStatus, SuiSimulationClient,
};

use crate::result_schema::{ExecutionStatus, NormalizedResult, PropertyStatus};
use crate::scheduler::ToolArm;
use crate::vm_execution_bridge::{
    movy_subcommand_spawn_decision_for_role, MovyExecutionOptions, MovyObjectMapping,
    MovySubcommand, RoleSpawnDecision, VmExecutionBridge,
};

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

    /// Maps `KnowledgeStoreClass` to the canonical `shadow_graph_store::KnowledgeStoreKind` enum.
    pub fn to_store_kind(&self) -> shadow_graph_store::KnowledgeStoreKind {
        match self {
            KnowledgeStoreClass::Dokuwissen => {
                shadow_graph_store::KnowledgeStoreKind::DokuwissenStore
            }
            KnowledgeStoreClass::Codewissen => {
                shadow_graph_store::KnowledgeStoreKind::CodewissenStore
            }
            KnowledgeStoreClass::Laufzeitwissen => {
                shadow_graph_store::KnowledgeStoreKind::LaufzeitwissenStore
            }
            KnowledgeStoreClass::Verifikationswissen => {
                shadow_graph_store::KnowledgeStoreKind::VerifikationswissenStore
            }
            KnowledgeStoreClass::Graphwissen => {
                shadow_graph_store::KnowledgeStoreKind::GraphwissenStore
            }
        }
    }
}

impl ToolArm {
    /// Maps each canonical ToolArm to its `shadow_capability_registry::VerificationFramework`.
    pub fn verification_framework(&self) -> shadow_capability_registry::VerificationFramework {
        use shadow_capability_registry::VerificationFramework;
        match self {
            ToolArm::MovyFuzzer => VerificationFramework::MovyFuzzer,
            ToolArm::MovyConcolic => VerificationFramework::ConcolicConcolic,
            ToolArm::SuiMoveProver => VerificationFramework::AsymptoticSuiProver,
            ToolArm::Z3Cvc5Smt => VerificationFramework::BoogieZ3Cvc5Smt,
            ToolArm::CertoraCvlm => VerificationFramework::CertoraCvlm,
            ToolArm::RevelaDecompile => VerificationFramework::RevelaSuiDecompiler,
            ToolArm::ParallaxForkReplay => VerificationFramework::ParallaxSuiFork,
            ToolArm::SkryTreeSitter | ToolArm::SkryDatalog | ToolArm::Knowdit => {
                VerificationFramework::SkryTreeSitterMove
            }
            ToolArm::SuiEdssSensor | ToolArm::MoveScanner => VerificationFramework::SuiGrpcEdss,
        }
    }

    /// Returns the canonical `shadow_capability_registry::CapabilityProfile` (`solver_family`,
    /// `reliability_score`, `timeout_secs`, `oracle_hole`, `swarm_mitigation`) for this arm.
    pub fn capability_profile(&self) -> shadow_capability_registry::CapabilityProfile {
        UnifiedFrameworkController::capability_profile(*self)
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

/// Successful execution of `sui-prover --version` on a resolved binary.
/// This is a readiness probe only: it neither proves a specification nor
/// contributes `verified_targets` or any E2/E3 evidence.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SuiProverReadiness {
    pub binary_path: String,
    pub version: String,
}

/// Dispatches requests to the appropriate framework and parses results into NormalizedResult.
pub struct UnifiedFrameworkController {
    pub active_runners: HashMap<ToolArm, String>,
}

impl Default for UnifiedFrameworkController {
    fn default() -> Self {
        let mut active_runners = HashMap::new();
        active_runners.insert(ToolArm::MovyFuzzer, "local://movy-fuzz".to_string());
        active_runners.insert(ToolArm::MovyConcolic, "local://movy-concolic".to_string());
        active_runners.insert(ToolArm::SuiMoveProver, "local://sui-move-prove".to_string());
        active_runners.insert(ToolArm::CertoraCvlm, "local://certora-sui".to_string());
        active_runners.insert(ToolArm::Z3Cvc5Smt, "local://z3".to_string());
        active_runners.insert(ToolArm::RevelaDecompile, "local://revela".to_string());
        active_runners.insert(ToolArm::MoveScanner, "local://move-scanner".to_string());
        active_runners.insert(ToolArm::SkryDatalog, "local://skry-datalog".to_string());
        active_runners.insert(ToolArm::Knowdit, "local://knowdit-semantics".to_string());
        active_runners.insert(
            ToolArm::ParallaxForkReplay,
            "local://parallax-fork".to_string(),
        );
        active_runners.insert(
            ToolArm::SkryTreeSitter,
            "local://tree-sitter-move".to_string(),
        );
        active_runners.insert(
            ToolArm::SuiEdssSensor,
            "local://sui-edss-sensor".to_string(),
        );

        Self { active_runners }
    }
}

impl UnifiedFrameworkController {
    /// Maps a tool arm to its canonical `shadow_capability_registry::CapabilityProfile`.
    pub fn capability_profile(tool: ToolArm) -> shadow_capability_registry::CapabilityProfile {
        use shadow_capability_registry::{CapabilityProfile, VerificationFramework};
        match tool {
            ToolArm::MovyFuzzer => CapabilityProfile {
                framework: VerificationFramework::MovyFuzzer,
                solver_family: "DYNAMIC_FUZZ_MOVY_V004".to_string(),
                reliability_score: 0.96,
                timeout_secs: 120,
                oracle_hole: "Requires live shared objects & non-stale env.bin checkpoint state"
                    .to_string(),
                swarm_mitigation:
                    "Escalates to MovyConcolic or PARALLAX fork replay with Z3/cvc5 BCS seeds"
                        .to_string(),
            },
            ToolArm::MovyConcolic => CapabilityProfile {
                framework: VerificationFramework::ConcolicConcolic,
                solver_family: "CONCOLIC_TREETRACER_BV256".to_string(),
                reliability_score: 0.95,
                timeout_secs: 120,
                oracle_hole:
                    "Nonlinear U256 shift/division branches require QF_BV256 solver window"
                        .to_string(),
                swarm_mitigation:
                    "Feeds TreeTracer branch constraints to Z3/cvc5 dual-solver racer".to_string(),
            },
            ToolArm::SuiMoveProver => CapabilityProfile {
                framework: VerificationFramework::AsymptoticSuiProver,
                solver_family: "FORMAL_BOOGIE_SUI_PROVER".to_string(),
                reliability_score: 0.94,
                timeout_secs: 120,
                oracle_hole: "Cross-package dynamic fields require companion spec contracts"
                    .to_string(),
                swarm_mitigation:
                    "Pairs target-bound #[ext(spec)] companion package with PARALLAX replay"
                        .to_string(),
            },
            ToolArm::Z3Cvc5Smt => CapabilityProfile {
                framework: VerificationFramework::BoogieZ3Cvc5Smt,
                solver_family: "SMT_QF_BV256_Z3_CVC5".to_string(),
                reliability_score: 0.97,
                timeout_secs: 120,
                oracle_hole: "Ungrounded free-variable templates produce vacuous SAT witnesses"
                    .to_string(),
                swarm_mitigation:
                    "Enforces [BYTECODE_GROUNDED_SMT2] guard & Z3SeedFeedbackTransmuter replay"
                        .to_string(),
            },
            ToolArm::CertoraCvlm => CapabilityProfile {
                framework: VerificationFramework::CertoraCvlm,
                solver_family: "FORMAL_CERTORA_CVLM".to_string(),
                reliability_score: 0.91,
                timeout_secs: 120,
                oracle_hole: "Parametric CVLM rules require ghost reserve bindings".to_string(),
                swarm_mitigation:
                    "Falls back to Asymptotic Sui Prover & Z3/cvc5 QF_BV256 when offline"
                        .to_string(),
            },
            ToolArm::RevelaDecompile => CapabilityProfile {
                framework: VerificationFramework::RevelaSuiDecompiler,
                solver_family: "STATIC_BYTECODE_DECOMPILER_REVELA".to_string(),
                reliability_score: 0.93,
                timeout_secs: 90,
                oracle_hole:
                    "Decompiled AST alone is an E1 structural hint without execution witness"
                        .to_string(),
                swarm_mitigation: "Feeds Revela AST into tree-sitter-move Kuzu CPG & Movy fuzzing"
                    .to_string(),
            },
            ToolArm::ParallaxForkReplay => CapabilityProfile {
                framework: VerificationFramework::ParallaxSuiFork,
                solver_family: "FORK_REPLAY_PARALLAX_CHECKPOINT".to_string(),
                reliability_score: 0.98,
                timeout_secs: 90,
                oracle_hole:
                    "Requires concrete candidate PTB and verified mainnet checkpoint state"
                        .to_string(),
                swarm_mitigation:
                    "Combines harvested Movy crash/TreeTracer PTBs with 5-window accumulation"
                        .to_string(),
            },
            ToolArm::SkryTreeSitter | ToolArm::SkryDatalog => CapabilityProfile {
                framework: VerificationFramework::SkryTreeSitterMove,
                solver_family: "STATIC_CPG_SKRY_TREESITTER".to_string(),
                reliability_score: 0.90,
                timeout_secs: 120,
                oracle_hole:
                    "Static taint/CPG reachability cannot confirm dynamic exploitability alone"
                        .to_string(),
                swarm_mitigation:
                    "Routes W1..W11 CPG taint flows into Movy IPC function_scores & Z3 specs"
                        .to_string(),
            },
            ToolArm::Knowdit => CapabilityProfile {
                framework: VerificationFramework::SkryTreeSitterMove,
                solver_family: "STATIC_CPG_SKRY_TREESITTER".to_string(),
                reliability_score: 0.90,
                timeout_secs: 90,
                oracle_hole:
                    "Static taint/CPG reachability cannot confirm dynamic exploitability alone"
                        .to_string(),
                swarm_mitigation:
                    "Routes W1..W11 CPG taint flows into Movy IPC function_scores & Z3 specs"
                        .to_string(),
            },
            ToolArm::SuiEdssSensor | ToolArm::MoveScanner => CapabilityProfile {
                framework: VerificationFramework::SuiGrpcEdss,
                solver_family: "STATIC_EDSS_MOVESCANNER".to_string(),
                reliability_score: 0.89,
                timeout_secs: 90,
                oracle_hole: "Template pattern match requires dynamic or formal second witness"
                    .to_string(),
                swarm_mitigation:
                    "Escalates E1 pattern match to SuiMoveProver, Z3Cvc5Smt, or MovyFuzzer"
                        .to_string(),
            },
        }
    }

    /// Checks whether two ToolArms belong to strictly disjoint solver families.
    ///
    /// PKG-162-P0-2 (Coordinator-Triage 2026-12-29): semantic hardening — family-name
    /// inequality alone is NOT an independence proof (Skry vs MoveScanner carry
    /// different family names but are both static structural hints; Movy fuzz and
    /// Movy concolic share the Movy execution substrate). Two arms now count as
    /// disjoint witness families only when BOTH their canonical family name differs
    /// AND their evidence modality differs. A patched/unpatched pair shares one arm
    /// and is a control pair, never two independent families.
    pub fn are_disjoint_solver_families(primary: ToolArm, secondary: ToolArm) -> bool {
        if primary == secondary {
            return false;
        }
        let p_prof = Self::capability_profile(primary);
        let s_prof = Self::capability_profile(secondary);
        p_prof.solver_family != s_prof.solver_family
            && evidence_modality(primary) != evidence_modality(secondary)
    }

    /// Resolves the effective timeout in seconds, falling back to `shadow_capability_registry::CapabilityProfile.timeout_secs`.
    pub fn effective_timeout_secs(req: &FrameworkExecutionRequest) -> u64 {
        if req.timeout_seconds == 0 {
            Self::capability_profile(req.tool).timeout_secs
        } else {
            req.timeout_seconds
        }
    }

    /// Maps a tool arm to its designated primary knowledge store destination.
    pub fn resolve_knowledge_store(tool: ToolArm) -> KnowledgeStoreClass {
        match tool {
            ToolArm::RevelaDecompile | ToolArm::SkryTreeSitter | ToolArm::SkryDatalog => {
                KnowledgeStoreClass::Codewissen
            }
            ToolArm::MovyFuzzer | ToolArm::MovyConcolic | ToolArm::ParallaxForkReplay => {
                KnowledgeStoreClass::Laufzeitwissen
            }
            ToolArm::SuiMoveProver | ToolArm::Z3Cvc5Smt | ToolArm::CertoraCvlm => {
                KnowledgeStoreClass::Verifikationswissen
            }
            ToolArm::SuiEdssSensor | ToolArm::MoveScanner | ToolArm::Knowdit => {
                KnowledgeStoreClass::Graphwissen
            }
        }
    }

    /// Normalizes raw tool execution output into a canonical NormalizedResult.
    pub fn normalize_output(
        &self,
        req: &FrameworkExecutionRequest,
        out: &FrameworkExecutionOutput,
        secondary_tool: Option<ToolArm>,
    ) -> NormalizedResult {
        let output_matches_request = out.job_id == req.job_id && out.tool == req.tool;
        let execution_status = if !output_matches_request {
            ExecutionStatus::Failed
        } else if out.exit_code == 0 {
            ExecutionStatus::Completed
        } else {
            ExecutionStatus::Failed
        };

        let property_status = if execution_status == ExecutionStatus::Completed
            && (!out.violated_invariants.is_empty() || out.counterexample_trace.is_some())
        {
            PropertyStatus::ViolationCandidate
        } else {
            PropertyStatus::Inconclusive
        };

        let mut limitations = vec![
            "The output does not include verified package, tool version or immutable evidence provenance."
                .to_string(),
            "Replay, authorization, formal verification and confidence have not been independently established."
                .to_string(),
            "A zero confidence score is an unassessed sentinel, not a measured probability."
                .to_string(),
            "The output does not contain an explicit timeout status.".to_string(),
            "Vacuity and patched-ground-truth regression have not been independently evaluated."
                .to_string(),
        ];
        if !output_matches_request {
            limitations
                .push("Output job or tool does not match the execution request.".to_string());
        }
        if secondary_tool.is_some() {
            limitations
                .push("A secondary tool name is not an independent execution result.".to_string());
        }
        let counterexample_witness =
            if output_matches_request && execution_status == ExecutionStatus::Completed {
                out.counterexample_trace.clone()
            } else {
                None
            };

        NormalizedResult {
            job_id: req.job_id.clone(),
            property_id: req.property_spec_id.clone(),
            execution_status,
            property_status,
            evaluated_tool: req.tool.name().to_string(),
            target_protocol: req.target_protocol.clone(),
            target_module: req.target_module.clone(),
            counterexample_witness,
            limitations,
            reproduced_on_fork: false,
            capability_authorization_valid: false,
            formal_invariant_violated: false,
            ..Default::default()
        }
    }

    /// Prepares exact CLI arguments for Movy v0.0.4 execution.
    /// Strictly avoids `-f` (--force-removal), `--object-mapping`, and `--test-ty`.
    /// PKG-163 REVIEW FIX: adapter validation errors are returned as `Result`
    /// instead of panicking the controller process.
    pub fn build_movy_cli_args(req: &FrameworkExecutionRequest) -> Result<Vec<String>, String> {
        let timeout_secs = Self::effective_timeout_secs(req);
        let mut args = vec![
            "sui".to_string(),
            "fuzz".to_string(),
            "--time-limit".to_string(),
            timeout_secs.to_string(),
            "-o".to_string(),
            format!("/tmp/movy_run_{}", req.job_id),
            "-l".to_string(),
            req.target_package_id.clone(),
        ];
        args.extend(req.custom_cli_flags.clone());
        MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    /// Prepares exact CLI arguments for Asymptotic Sui Move Prover execution.
    /// PKG-163 REVIEW FIX: adapter validation errors are returned as `Result`
    /// instead of panicking the controller process.
    pub fn build_sui_prover_cli_args(
        req: &FrameworkExecutionRequest,
    ) -> Result<Vec<String>, String> {
        let mut args = vec![
            "move".to_string(),
            "prove".to_string(),
            "--dev".to_string(),
            "--boogie-opt=/prover:z3 /timeout:30 /bv-arithmetic:true".to_string(),
        ];
        args.extend(req.custom_cli_flags.clone());
        MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    /// Prepares exact CLI arguments for Certora CVLM (`cvl-move-proto`) rule verification.
    /// PKG-163 REVIEW FIX: adapter validation errors are returned as `Result`
    /// instead of panicking the controller process.
    pub fn build_cvl_move_proto_cli_args(
        req: &FrameworkExecutionRequest,
        rule_name: &str,
    ) -> Result<Vec<String>, String> {
        let mut args = vec![
            "prove".to_string(),
            "--package-path".to_string(),
            req.target_package_id.clone(),
            "--module".to_string(),
            req.target_module.clone(),
            "--rule".to_string(),
            rule_name.to_string(),
            "--smt-solver".to_string(),
            "z3".to_string(),
            "--bitvector-width".to_string(),
            "256".to_string(),
        ];
        args.extend(req.custom_cli_flags.clone());
        MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    /// Prepares exact CLI arguments for `ityfuzz` / `sui-fuzzer` (LibAFL/MoveBit) stateful concolic fuzzing.
    /// PKG-163 REVIEW FIX: adapter validation errors are returned as `Result`
    /// instead of panicking the controller process.
    pub fn build_ityfuzz_sui_cli_args(
        req: &FrameworkExecutionRequest,
        touch_channel: &str,
    ) -> Result<Vec<String>, String> {
        let mut args = vec![
            "sui".to_string(),
            "--target-package".to_string(),
            req.target_package_id.clone(),
            "--target-module".to_string(),
            req.target_module.clone(),
            "--channel".to_string(),
            touch_channel.to_string(),
            "--concolic".to_string(),
            "--flashloan".to_string(),
            "--timeout".to_string(),
            req.timeout_seconds.to_string(),
        ];
        args.extend(req.custom_cli_flags.clone());
        MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    pub const DEFAULT_PURE_GRPC_ENDPOINT: &'static str =
        "quicknode,none,https://fullnode.mainnet.sui.io:443";
    pub const DEFAULT_MAINNET_CHECKPOINT: u64 = 341905794;
    pub const DEFAULT_MAINNET_EPOCH: u64 = 1304;
    pub const DEFAULT_MAINNET_EPOCH_MS: u64 = 1730500000000;

    /// Verified Mainnet GraphQL Shared Object Catalog (Live Stand 06.11.2026)
    pub fn verified_mainnet_shared_objects() -> &'static [(&'static str, &'static str)] {
        &[
            (
                "cetus_global_config",
                "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
            ),
            (
                "cetus_clmm_pool_usdc_sui",
                "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab",
            ),
            (
                "cetus_clmm_pool_usdc_sui_alt",
                "0x03d7739b33fe221a830ff101042fa81fd19188feca04a335f7dea4e37c0fca81",
            ),
            (
                "deepbook_v3_registry",
                "0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d",
            ),
            (
                "deepbook_v3_pool_sui_usdc",
                "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407",
            ),
            (
                "scallop_market_core",
                "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9",
            ),
            (
                "scallop_version",
                "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",
            ),
            (
                "suilend_lending_market_main",
                "0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1",
            ),
            (
                "navi_storage_reserve",
                "0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe",
            ),
            (
                "pyth_state",
                "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8",
            ),
            (
                "wormhole_state",
                "0xaeab97f96cf9877fee2883315d459552b2b921edc16d7ceac6eab944dd88919c",
            ),
            (
                "x_oracle_state",
                "0x93d5bf0936b71eb27255941e532fac33b5a5c7759e377b4923af0a1359ad494f",
            ),
            (
                "sui_clock",
                "0x0000000000000000000000000000000000000000000000000000000000000006",
            ),
        ]
    }

    /// Verified Mainnet DeFi Protocol & Oracle Package Catalog (Live Stand 06.11.2026)
    pub fn verified_mainnet_protocol_packages() -> &'static [(&'static str, &'static str)] {
        &[
            (
                "cetus_clmm",
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            ),
            (
                "cetus_clmm_v12",
                "0x75b2e9ecad34944b8d0c874e568c90db0cf9437f0d7392abfd4cb902972f3e40",
            ),
            (
                "cetus_clmm_v15",
                "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084",
            ),
            (
                "deepbook_v3",
                "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
            ),
            (
                "deepbook_v8",
                "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748",
            ),
            (
                "amm_interface",
                "0x0625dc2cd40aee3998a1d6620de8892964c15066e0a285d8b573910ed4c75d50",
            ),
            (
                "scallop_protocol",
                "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
            ),
            (
                "suilend",
                "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
            ),
            (
                "navi_mainnet_upgraded",
                "0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5",
            ),
            (
                "navi_mainnet_original",
                "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
            ),
            (
                "turbos_clmm",
                "0x91bf63da7702f346914d79d9687b576577b3be838f217a660271066926637302",
            ),
            (
                "kriya_clmm",
                "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
            ),
            (
                "bucket_protocol",
                "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",
            ),
            (
                "aftermath_amm",
                "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
            ),
            (
                "pyth_mainnet",
                "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
            ),
            (
                "pyth_original",
                "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e",
            ),
            (
                "pyth_v1",
                "0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302",
            ),
            (
                "pyth_lazer_oracle",
                "0xefbfd064480777699fd9c557a5804d72ace7bc82661fdc8d1f1a44ea6d92ee10",
            ),
            (
                "deepbook_predict_oracle",
                "0xe0917b74a5912e4ad186ac634e29c922ab83903f71af7500969f9411706f9b9a",
            ),
            (
                "wormhole_core",
                "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
            ),
            (
                "wormhole_token_bridge",
                "0x26efee2b51c911237888e5dc6702868abca3c7ac12c53f76ef8eba0697695e3d",
            ),
            (
                "kiosk_rules",
                "0xdfb4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3",
            ),
            (
                "kiosk_card_rules",
                "0x0a1a2add0df5da92dacc11df83559562e64480132bd596162acc4592061231e7",
            ),
            (
                "switchboard_std",
                "0x08d79f4d920b03d88faca1e421af023a87fbb1e4a6fd200248e6e9998d09e470",
            ),
            (
                "switchboard_v2",
                "0xe6717fb7c9d44706bf8ce8a651e25c0a7902d32cb0ff40c0976251ce8ac25655",
            ),
            (
                "switchboard_oracle",
                "0x42f2b380fb359a1cb1f391b48b1115bbef1593c20c027bb309df5ff17b960b73",
            ),
            (
                "supra_oracle",
                "0x506a6f14a5659a4a3f15b79f8b5f58c0a91a9c911678f5c79e0c1b4717a5f321",
            ),
            (
                "x_oracle",
                "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
            ),
            (
                "x_oracle_published_at",
                "0xbf926dd6ecdd3bb5231659b739e20cf864dc12f13c5b4c8b939d00fa70350b3a",
            ),
            (
                "typus_dov",
                "0x322ef74c9091a8b67b1a14c2a3a6880886b6476d1564a85a269c0d8d59b99044",
            ),
            (
                "nemo_yield",
                "0x46b3b0343a91651e5b27147c8a9198229d3a3a0808b90d35f0b8a8b1a9e77153",
            ),
            (
                "haedal_lst",
                "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",
            ),
            (
                "volo_lst",
                "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",
            ),
            (
                "bluefin_perps",
                "0x3aa59e9192647d17e01f3738c4c39812e9e9745a4f8b9261654909a7272d06b9",
            ),
            (
                "flowx_clmm",
                "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",
            ),
        ]
    }

    /// Prepares exact CLI arguments for Movy v0.0.4 (`BitsLabSec/movy`) Autonomous L0-L9 Engine:
    /// Uses Pure Tonic gRPC (`quicknode,none,https://fullnode.mainnet.sui.io:443`) + Root Shared Objects (`--objects`),
    /// while strictly forbidding `-f` (`--force-removal`) to protect persistent `env.bin` & `fuzz_meta.json`.
    ///
    /// PKG-162 FRAMEWORK-ADAPTER-CLOSURE (2026-12-29, R4 follow-up): `--object-mapping`
    /// is a `movy sui test`-only capability (`SuiTestArgs.object_mapping`, format
    /// `<MoveType>/0x<object_id>`, validated by upstream `resolve_object_mapping`). The
    /// old `sui fuzz` + `param=object` emission was always a CLI parse error. Non-empty
    /// mappings therefore switch this builder onto the R4-validated `movy sui test`
    /// construction (delegates to `build_movy_autonomous_cli_args_r4`); the mapping list
    /// is typed (`MovyObjectMapping`) and a missing real Move type binding fails closed.
    pub fn build_movy_autonomous_cli_args(
        req: &FrameworkExecutionRequest,
        checkpoint: u64,
        rpc_url: &str,
        object_mappings: &[MovyObjectMapping],
        test_types: &[String],
    ) -> Vec<String> {
        if !object_mappings.is_empty() {
            let built = Self::build_movy_autonomous_cli_args_r4(
                req,
                checkpoint,
                rpc_url,
                object_mappings,
                test_types,
                None,
            );
            if !test_types.is_empty() {
                // PKG163 CROSSCUT: the legacy Vec-returning API must not panic
                // for the incompatible object_mappings + test_types combination.
                // An empty vector is its fail-closed "no spawnable command"
                // sentinel; callers needing the diagnostic use the typed R4 API.
                return built.unwrap_or_else(|error| {
                    eprintln!(
                        "[FrameworkAdapterCliGuard] no Movy command built for object_mappings + test_types: {}",
                        error
                    );
                    Vec::new()
                });
            }
            // PKG-163 REVIEW FIX: report the R4 validation error and fail closed to
            // the legacy empty "no spawnable command" sentinel instead of panicking.
            return match built {
                Ok(args) => args,
                Err(error) => {
                    eprintln!(
                        "[FrameworkAdapterCliGuard] movy sui test object-mapping args failed closed (R4 <type>/0x<object_id>): {}",
                        error
                    );
                    Vec::new()
                }
            };
        }
        // PKG-163 REVIEW FIX: the legacy Vec-returning API reports the validation
        // error and fails closed to its empty "no spawnable command" sentinel
        // instead of panicking; the typed R4 API keeps the real diagnostic.
        match Self::build_autonomous_movy_fuzz_args_checked(req, checkpoint, rpc_url, test_types) {
            Ok(args) => args,
            Err(error) => {
                eprintln!(
                    "[FrameworkAdapterCliGuard] autonomous movy sui fuzz args failed closed: {}",
                    error
                );
                Vec::new()
            }
        }
    }

    /// PKG-163 REVIEW FIX: checked construction of the historical autonomous
    /// `movy sui fuzz` argument set (empty object mappings). Shared verbatim by
    /// the legacy Vec API (fail-closed empty sentinel + report) and the typed R4
    /// API (real `Result` diagnostic), so adapter validation errors are returned
    /// instead of panicking and the R4 path can never mask a fail-closed legacy
    /// sentinel as `Ok`.
    fn build_autonomous_movy_fuzz_args_checked(
        req: &FrameworkExecutionRequest,
        checkpoint: u64,
        rpc_url: &str,
        test_types: &[String],
    ) -> Result<Vec<String>, String> {
        let effective_rpc =
            if rpc_url.is_empty() || rpc_url == "default" || rpc_url.contains("127.0.0.1:9000") {
                Self::DEFAULT_PURE_GRPC_ENDPOINT
            } else {
                rpc_url
            };
        let effective_checkpoint = if checkpoint == 0 {
            Self::DEFAULT_MAINNET_CHECKPOINT
        } else {
            checkpoint
        };
        let (epoch, epoch_ms) = if effective_checkpoint == Self::DEFAULT_MAINNET_CHECKPOINT {
            (Self::DEFAULT_MAINNET_EPOCH, Self::DEFAULT_MAINNET_EPOCH_MS)
        } else {
            (1296, 1730300000000)
        };
        let is_local_fork = effective_rpc.contains(":9002")
            || effective_rpc.contains(":9005")
            || effective_rpc.contains(":9006");
        let mut args = vec!["sui".to_string(), "fuzz".to_string()];
        if !is_local_fork {
            args.push("--graphql-deployment".to_string());
        }
        args.extend_from_slice(&[
            "--typed-bug-abort".to_string(),
            "--checkpoint".to_string(),
            effective_checkpoint.to_string(),
            "--epoch".to_string(),
            epoch.to_string(),
            "--epoch-ms".to_string(),
            epoch_ms.to_string(),
            "-r".to_string(),
            effective_rpc.to_string(),
            "--histories".to_string(),
            req.target_package_id.clone(),
            "-l".to_string(),
            req.target_package_id.clone(),
        ]);
        // PKG-162 FRAMEWORK-ADAPTER-CLOSURE: with empty mappings this stays the exact
        // historical autonomous `movy sui fuzz` argument set; non-empty mappings never
        // reach this point (they return the `movy sui test` construction above), so
        // `--object-mapping` can never be attached to `movy sui fuzz` here.
        for (_, obj_id) in Self::verified_mainnet_shared_objects() {
            args.push("--objects".to_string());
            args.push(obj_id.to_string());
        }
        for ty in test_types {
            args.push("--test-ty".to_string());
            args.push(ty.clone());
        }
        args.extend(req.custom_cli_flags.clone());
        MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    /// PKG-162 FRAMEWORK-ADAPTER-CLOSURE (2026-12-29): role-gated, R4-validated
    /// construction of autonomous Movy CLI arguments. Reuses the R4 API 1:1:
    /// `movy_subcommand_spawn_decision_for_role` is the central Role x Subcommand
    /// chokepoint (VM1 `azure_primary_multirole` = dedicated Movy engine, VM2
    /// `azure_heavy_verifier` = ZERO ALL Movy, unknown/unset = typed `UnmanagedNode`),
    /// and `VmExecutionBridge::build_movy_cmd_args` is the only argument builder that
    /// emits `--object-mapping <MoveType>/0x<object_id>` under the upstream parser
    /// contract (`movy/src/sui/test.rs` `resolve_object_mapping` - a missing real Move
    /// type binding fails closed there). `--object-mapping` therefore stays exclusive
    /// to `movy sui test`; an empty mapping list keeps the exact historical autonomous
    /// `movy sui fuzz` arguments (incl. `-l` and the `--objects` fan-out).
    pub fn build_movy_autonomous_cli_args_r4(
        req: &FrameworkExecutionRequest,
        checkpoint: u64,
        rpc_url: &str,
        object_mappings: &[MovyObjectMapping],
        test_types: &[String],
        node_role: Option<&str>,
    ) -> Result<Vec<String>, String> {
        let subcommand = if object_mappings.is_empty() {
            MovySubcommand::SuiFuzz
        } else {
            MovySubcommand::SuiTest
        };
        match movy_subcommand_spawn_decision_for_role(node_role, subcommand) {
            RoleSpawnDecision::Allowed | RoleSpawnDecision::UnmanagedNode { .. } => {}
            RoleSpawnDecision::RoleBlocked { role, reason } => {
                return Err(format!(
                    "[FrameworkAdapterRoleGuard] movy {:?} denied on role={}: {}",
                    subcommand,
                    role.as_str(),
                    reason
                ));
            }
        }
        if object_mappings.is_empty() {
            // PKG-163 REVIEW FIX: build the fuzz argument set through the shared
            // checked constructor so a validation failure returns the real typed
            // error instead of being masked as `Ok(empty-legacy-sentinel)`.
            return Self::build_autonomous_movy_fuzz_args_checked(
                req, checkpoint, rpc_url, test_types,
            );
        }
        if !test_types.is_empty() {
            // Upstream `SuiTestArgs.test_ty` pins a test function type parameter as
            // `<pkg::module::func>:<index>/<type>`; the legacy bare-type entries were
            // built for a different CLI surface. Fail closed instead of emitting a
            // flag the real parser would reject.
            return Err(format!(
                "--test-ty entries cannot be emitted on the `movy sui test` \
                 object-mapping path (upstream expects `<pkg::module::func>:<index>/<type>`); \
                 got {test_types:?}"
            ));
        }
        let effective_rpc =
            if rpc_url.is_empty() || rpc_url == "default" || rpc_url.contains("127.0.0.1:9000") {
                Self::DEFAULT_PURE_GRPC_ENDPOINT
            } else {
                rpc_url
            };
        let effective_checkpoint = if checkpoint == 0 {
            Self::DEFAULT_MAINNET_CHECKPOINT
        } else {
            checkpoint
        };
        let (epoch, epoch_ms) = if effective_checkpoint == Self::DEFAULT_MAINNET_CHECKPOINT {
            (Self::DEFAULT_MAINNET_EPOCH, Self::DEFAULT_MAINNET_EPOCH_MS)
        } else {
            (1296, 1730300000000)
        };
        let mut options = MovyExecutionOptions::default();
        options.rpc_endpoint = Some(effective_rpc.to_string());
        options.checkpoint = Some(effective_checkpoint);
        options.epoch = Some(epoch);
        options.epoch_ms = Some(epoch_ms);
        // `--typed-bug-abort` is a `movy sui fuzz` flag (`SuiFuzzArgs`); it is NOT part
        // of `SuiTestArgs`, so the option deliberately stays false here - the delegated
        // bridge builder must never emit an invalid flag on `movy sui test`. Graphql
        // flags are likewise not part of the bridge `SuiTest` contract and stay unset.
        options.object_mappings = object_mappings.to_vec();
        let mut args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiTest,
            Path::new(req.target_package_id.trim()),
            &options,
        )?;
        args.extend(req.custom_cli_flags.clone());
        // PKG-163 REVIEW FIX: adapter validation errors are returned as `Result`
        // instead of panicking the controller process.
        MovySnapshotStoreConfig::assert_safe_cli_arguments(&args)?;
        Ok(args)
    }

    /// Delegates CLI command construction for `sui-prover` to `shadow_adapter_sui_prover::SuiProverAdapter`.
    pub fn build_sui_prover_adapter_cmd(
        binary_path: &str,
        specs_path: &str,
        extra_args: &[&str],
    ) -> Vec<String> {
        SuiProverAdapter::new(binary_path).build_command(specs_path, extra_args)
    }

    /// Checks `sui-prover` binary readiness via `shadow_adapter_sui_prover::SuiProverAdapter`.
    pub fn check_sui_prover_available(binary_path: &str) -> Result<(), ProverAdapterStatus> {
        SuiProverAdapter::new(binary_path).check_binary_available()
    }

    /// Resolves the same canonical, environment, PATH and extended toolchain
    /// candidates used by the execution bridge. Filesystem discovery is kept
    /// synchronous so async callers can run it on the blocking pool.
    fn sui_prover_readiness_candidates() -> Vec<PathBuf> {
        let mut raw_candidates = Vec::new();
        if let Ok(configured) = std::env::var("SHADOW_SUI_PROVER_BIN") {
            if !configured.trim().is_empty() {
                raw_candidates.push(configured.trim().to_string());
            }
        }
        if let Some(resolved) = crate::prover_smt::resolve_sui_prover_binary() {
            raw_candidates.push(resolved);
        }
        for candidate in
            crate::vm_execution_bridge::VmExecutionBridge::resolve_sui_prover_extended_candidates()
        {
            raw_candidates.push(candidate.display().to_string());
        }
        raw_candidates.push("sui-prover".to_string());

        let mut resolved_candidates = Vec::new();
        for candidate in raw_candidates {
            if let Some(path) = SuiProverAdapter::new(candidate).resolve_binary() {
                if !resolved_candidates.contains(&path) {
                    resolved_candidates.push(path);
                }
            }
        }
        resolved_candidates
    }

    /// Executes a bounded version probe on one already resolved binary.
    /// Environment (including wrapper-provided `PROVER_PATH`/`Z3_EXE`) is
    /// inherited unchanged; no global process environment is mutated.
    pub async fn probe_sui_prover_version(
        binary_path: &Path,
    ) -> Result<SuiProverReadiness, ProverAdapterStatus> {
        let mut command = tokio::process::Command::new(binary_path);
        command
            .arg("--version")
            .stdin(std::process::Stdio::null())
            .kill_on_drop(true);
        let output = match tokio::time::timeout(
            std::time::Duration::from_secs(10),
            command.output(),
        )
        .await
        {
            Ok(Ok(output)) => output,
            Ok(Err(error)) => {
                return Err(ProverAdapterStatus::ToolUnavailable(format!(
                    "sui-prover version probe could not execute {}: {error}",
                    binary_path.display()
                )))
            }
            Err(_) => return Err(ProverAdapterStatus::VerificationTimeout),
        };
        let stdout = String::from_utf8_lossy(&output.stdout).trim().to_string();
        let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
        if !output.status.success() {
            let detail = if stderr.is_empty() { stdout } else { stderr };
            return Err(ProverAdapterStatus::CompilationFailed(format!(
                "sui-prover version probe exited with {}: {}",
                output.status,
                detail.chars().take(500).collect::<String>()
            )));
        }
        let version = if stdout.is_empty() { stderr } else { stdout };
        if version.is_empty() {
            return Err(ProverAdapterStatus::ToolUnavailable(format!(
                "sui-prover version probe returned no version for {}",
                binary_path.display()
            )));
        }
        Ok(SuiProverReadiness {
            binary_path: binary_path.display().to_string(),
            version,
        })
    }

    /// Finds and executes the first operational installed prover. A failed
    /// probe never resets scheduler health and never fabricates a formal run.
    pub async fn probe_sui_prover_readiness() -> Result<SuiProverReadiness, ProverAdapterStatus> {
        let candidates = tokio::task::spawn_blocking(Self::sui_prover_readiness_candidates)
            .await
            .map_err(|error| {
                ProverAdapterStatus::ToolUnavailable(format!(
                    "sui-prover discovery task failed: {error}"
                ))
            })?;
        if candidates.is_empty() {
            return Err(ProverAdapterStatus::ToolUnavailable(
                "sui-prover binary not found in canonical, PATH or extended candidates".to_string(),
            ));
        }
        let mut last_error = None;
        for candidate in candidates {
            match Self::probe_sui_prover_version(&candidate).await {
                Ok(readiness) => return Ok(readiness),
                Err(error) => last_error = Some(error),
            }
        }
        Err(last_error.unwrap_or_else(|| {
            ProverAdapterStatus::ToolUnavailable(
                "sui-prover readiness probe did not find an operational binary".to_string(),
            )
        }))
    }

    /// Evaluates whether a `SuiProverTelemetry` report represents a non-vacuous formal proof.
    pub fn is_non_vacuous_prover_telemetry(telemetry: &SuiProverTelemetry) -> bool {
        telemetry.is_non_vacuous_proof()
    }

    /// Builds Revela's file-input form. `-b/--bytecode` expects bytecode content,
    /// while `.mv` paths must be passed via `-b/--bytecode`.
    pub fn build_revela_adapter_args(_binary_path: &str, bytecode_file: &Path) -> Vec<String> {
        vec![
            "--bytecode".to_string(),
            bytecode_file.display().to_string(),
        ]
    }

    /// Delegates versioned AST upgrade diff extraction to `shadow_adapter_decompiler::RevelaDecompilerAdapter`.
    pub fn extract_revela_upgrade_diff(
        pkg_v1_name: &str,
        v1_functions: &[&str],
        pkg_v2_name: &str,
        v2_functions: &[&str],
    ) -> AstUpgradeDiffReport {
        RevelaDecompilerAdapter::extract_ast_upgrade_diff(
            pkg_v1_name,
            v1_functions,
            pkg_v2_name,
            v2_functions,
        )
    }

    /// Generates an `--extra-sources` Move 2024 oracle module via `movy_adapter_oracles`.
    pub fn build_extra_sources_oracle_module(custom_check_body: Option<&str>) -> String {
        movy_adapter_oracles::generate_extra_sources_oracle_module(custom_check_body)
    }

    /// Validates canonical mainnet flash-loan brackets and Rule 8 self-equity conservation
    /// via `movy_adapter_flash`.
    pub fn verify_flash_bracket_and_rule8(
        venue: &str,
        pre_equity_mist: u64,
        post_equity_mist: u64,
        borrowed_mist: u64,
        repaid_mist: u64,
        net_gain_mist: u64,
    ) -> Result<bool, &'static str> {
        let brackets = movy_adapter_flash::FlashBracketHook::canonical_mainnet_brackets();
        if !venue.trim().is_empty()
            && !brackets
                .iter()
                .any(|b| format!("{:?}", b.venue).eq_ignore_ascii_case(venue.trim()))
        {
            return Err("Unknown flash-loan bracket venue");
        }
        movy_adapter_flash::FlashWrapper::verify_rule8_self_equity_conservation(
            pre_equity_mist,
            post_equity_mist,
            borrowed_mist,
            repaid_mist,
            net_gain_mist,
        )
    }

    /// Resolves canonical checkpoint directories (`dynamic_fields`, `env_snapshots`) and validates
    /// Gate-A shared objects + dynamic object fields via `movy_adapter_dof`.
    pub fn harvest_dof_objects_for_movy(
        shared_objects: &[(&str, u64)],
        dofs: &[movy_adapter_dof::HydratedDynamicField],
    ) -> Result<
        (
            movy_adapter_dof::MovyObjectsMappingBuilder,
            std::path::PathBuf,
            std::path::PathBuf,
        ),
        &'static str,
    > {
        let harvester = movy_adapter_dof::DofCheckpointHarvester::from_canonical_checkpoint();
        let df_dir = harvester.dynamic_fields_dir();
        let env_dir = harvester.env_snapshots_dir();
        let mut manifest = movy_adapter_dof::MovyObjectsMappingBuilder::new();
        for &(obj_id, initial_shared_version) in shared_objects {
            movy_adapter_dof::validate_gate_a_shared_object(obj_id, initial_shared_version)?;
        }
        for field in dofs {
            manifest.add_dof(field);
        }
        Ok((manifest, df_dir, env_dir))
    }

    /// Delegates deterministic package bytecode digest computation to `shadow_adapter_sui_compiler::SuiCompilerAdapter`.
    pub fn compute_compiled_package_digest(module_bytecodes: &[(&str, &[u8])]) -> String {
        SuiCompilerAdapter::compute_package_digest(module_bytecodes)
    }

    /// Legacy test compatibility shim (`tests/framework_evidence.rs`); 0 production callers in `main.rs` (`PKG-09 / F-16`).
    #[doc(hidden)]
    pub fn build_rust_fuzz_adapter_cmd(
        cargo_path: &str,
        config: &RustFuzzTargetConfig,
    ) -> Vec<String> {
        RustFuzzRunner::new(cargo_path).build_command(config)
    }

    /// Legacy test compatibility shim (`tests/framework_evidence.rs`); 0 production callers in `main.rs` (`PKG-09 / F-16`).
    #[doc(hidden)]
    pub fn check_rust_fuzz_toolchain(cargo_path: &str) -> Result<(), FuzzAdapterStatus> {
        RustFuzzRunner::new(cargo_path).check_toolchain_available()
    }

    /// Probes a PARALLAX Tonic HTTP/2 endpoint via `shadow_adapter_sui_simulation::SuiSimulationClient`.
    pub fn probe_simulation_http2_endpoint(
        endpoint: GrpcEndpointKind,
        timeout_ms: u64,
    ) -> Result<Http2ProbeReport, SimulationStatus> {
        SuiSimulationClient::new(endpoint).probe_http2_endpoint(timeout_ms)
    }
}

/// Certora CVLM (`cvl-move-proto`) formal verification adapter hook (`doc_01` & `doc_06`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CertoraCvlmAdapterHook {
    pub rule_name: String,
    pub target_module: String,
    pub ghost_declarations: Vec<String>,
    pub parametric_rule_manifest: String,
    pub cli_invocation: String,
}

impl CertoraCvlmAdapterHook {
    pub fn new(property_id: &str, target_module: &str, cvlm_assert_expr: &str) -> Self {
        let rule_name = format!("cvlm_rule_{}", property_id.to_lowercase().replace('-', "_"));
        Self {
            rule_name: rule_name.clone(),
            target_module: target_module.to_string(),
            ghost_declarations: vec![
                "cvlm::ghost::declare!(ghost_pre_reserve_u256: u256);".to_string(),
                "cvlm::ghost::declare!(ghost_post_reserve_u256: u256);".to_string(),
            ],
            parametric_rule_manifest: format!(
                "#[cvlm::manifest::rule(\"{}\")]\npub fn {}() {{ {} }}",
                property_id, rule_name, cvlm_assert_expr
            ),
            cli_invocation: format!(
                "cvl-move-proto prove --module {} --rule {} --smt-solver z3 --bitvector-width 256",
                target_module, rule_name
            ),
        }
    }
}

/// `ityfuzz` / `sui-fuzzer` (LibAFL/MoveBit) stateful concolic & flash-loan adapter hook (`doc_01`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ItyFuzzSuiAdapterHook {
    pub harness_id: String,
    pub target_protocols: Vec<String>,
    pub touch_channel: String,
    pub flashloan_oracle_hook: String,
    pub cli_invocation: String,
}

impl ItyFuzzSuiAdapterHook {
    pub fn new(
        property_id: &str,
        target_protocols: Vec<String>,
        touch_channel: &str,
        defect_signature: &str,
    ) -> Self {
        let harness_id = format!(
            "ityfuzz_sui_{}",
            property_id.to_lowercase().replace('-', "_")
        );
        Self {
            harness_id: harness_id.clone(),
            target_protocols: target_protocols.clone(),
            touch_channel: touch_channel.to_string(),
            flashloan_oracle_hook: format!(
                "ityfuzz_sui::concolic_hook!(id=\"{}\", sig=\"{}\", channel=\"{}\", flash_loan_amplify=true)",
                property_id, defect_signature, touch_channel
            ),
            cli_invocation: format!(
                "ityfuzz sui --target-protocols \"{}\" --channel \"{}\" --concolic --flashloan --work-dir /tmp/{}",
                target_protocols.join(","),
                touch_channel,
                harness_id
            ),
        }
    }
}

// ============================================================================
// Movy v0.0.4 Sovereign Core: 601 Public Symbols, Tracers, Oracles, Detectors
// ============================================================================

/// Canonical Movy v0.0.4 Tracer Backends.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum MovyTracerBackend {
    TreeTracer,
    TeeTracer,
    SelectiveTracer,
    LineCoverageCollector,
}

/// Typed configuration for Movy v0.0.4 execution tracing (`--trace`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyTracerConfig {
    pub backend: MovyTracerBackend,
    pub enable_trace_flag: bool,
    pub pretty_print: bool,
    pub pprint_failure_views: bool,
    pub lcov_output_path: Option<String>,
}

impl Default for MovyTracerConfig {
    fn default() -> Self {
        Self {
            backend: MovyTracerBackend::TreeTracer,
            enable_trace_flag: true,
            pretty_print: true,
            pprint_failure_views: true,
            lcov_output_path: None,
        }
    }
}

impl MovyTracerConfig {
    pub fn tree_tracer() -> Self {
        Self::default()
    }

    pub fn selective_tracer() -> Self {
        Self {
            backend: MovyTracerBackend::SelectiveTracer,
            enable_trace_flag: true,
            pretty_print: true,
            pprint_failure_views: false,
            lcov_output_path: None,
        }
    }

    pub fn line_coverage(output_path: &str) -> Self {
        Self {
            backend: MovyTracerBackend::LineCoverageCollector,
            enable_trace_flag: true,
            pretty_print: false,
            pprint_failure_views: false,
            lcov_output_path: Some(output_path.to_string()),
        }
    }

    pub fn append_cli_args(&self, args: &mut Vec<String>) {
        if self.enable_trace_flag {
            args.push("--trace".to_string());
        }
        if let Some(ref lcov) = self.lcov_output_path {
            args.push("--lcov".to_string());
            args.push(lcov.clone());
        }
    }
}

/// A parsed execution branch record from Movy TreeTracer `--trace` execution.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TreeTracerBranchEntry {
    pub instruction_offset: u64,
    pub opcode: String,
    pub branch_taken: bool,
    pub condition_expr: Option<String>,
}

/// Aggregated report from parsing TreeTracer execution logs with branch inversion targets.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TreeTracerTraceReport {
    pub branches: Vec<TreeTracerBranchEntry>,
    pub total_branches: usize,
    pub inverted_candidate_offsets: Vec<u64>,
}

impl TreeTracerTraceReport {
    /// Parses stdout/stderr logs emitted from `movy sui fuzz-one --trace` or `sui test --trace`.
    pub fn parse_from_trace_output(raw_trace: &str) -> Self {
        let mut branches = Vec::new();
        let mut inverted_candidate_offsets = Vec::new();

        for line in raw_trace.lines() {
            let trimmed = line.trim();
            if trimmed.contains("BRANCH")
                || trimmed.contains("branch")
                || trimmed.contains("BrTrue")
                || trimmed.contains("BrFalse")
            {
                let taken = !trimmed.contains("taken=false") && !trimmed.contains("not-taken");
                let mut offset = 0u64;
                for part in trimmed.split_whitespace() {
                    let clean = part
                        .trim_start_matches("offset=")
                        .trim_start_matches("0x")
                        .trim_end_matches([',', ';', ')', ':', ']', '}']);
                    if let Ok(val) = u64::from_str_radix(clean, 16) {
                        offset = val;
                        break;
                    }
                }
                branches.push(TreeTracerBranchEntry {
                    instruction_offset: offset,
                    opcode: if trimmed.contains("BrFalse") {
                        "BrFalse".to_string()
                    } else {
                        "BrTrue".to_string()
                    },
                    branch_taken: taken,
                    condition_expr: Some(trimmed.to_string()),
                });
                inverted_candidate_offsets.push(offset);
            }
        }

        let total_branches = branches.len();
        Self {
            branches,
            total_branches,
            inverted_candidate_offsets,
        }
    }
}

/// Canonical Movy Concolic Operations mapped directly to `movy-replay::ConcolicState` and `movy-fuzz::solver::solve`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum MovyConcolicOp {
    CompareValue,
    ValueToU256,
    IntBvAndConst(u64),
    IntBvOrConst(u64),
    IntBvXorConst(u64),
    IntBvNot,
}

/// Configuration for Movy's native concolic execution and SMT solver bridge.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyConcolicStateConfig {
    pub solver_window_ms: u64,
    pub active_operations: Vec<MovyConcolicOp>,
    pub enable_native_smt_solve: bool,
}

impl Default for MovyConcolicStateConfig {
    fn default() -> Self {
        Self {
            solver_window_ms: 500,
            active_operations: vec![
                MovyConcolicOp::CompareValue,
                MovyConcolicOp::ValueToU256,
                MovyConcolicOp::IntBvAndConst(0),
                MovyConcolicOp::IntBvOrConst(0),
                MovyConcolicOp::IntBvXorConst(0),
                MovyConcolicOp::IntBvNot,
            ],
            enable_native_smt_solve: true,
        }
    }
}

/// The 7 Canonical Native Movy v0.0.4 Oracles.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum MovyNativeOracleKind {
    BoolJudgementOracle,
    InfiniteLoopOracle,
    OverflowOracle,
    PrecisionLossOracle,
    ProceedsOracle,
    TypeConversionOracle,
    TypedBugOracle,
}

impl MovyNativeOracleKind {
    pub const ALL: [MovyNativeOracleKind; 7] = [
        MovyNativeOracleKind::BoolJudgementOracle,
        MovyNativeOracleKind::InfiniteLoopOracle,
        MovyNativeOracleKind::OverflowOracle,
        MovyNativeOracleKind::PrecisionLossOracle,
        MovyNativeOracleKind::ProceedsOracle,
        MovyNativeOracleKind::TypeConversionOracle,
        MovyNativeOracleKind::TypedBugOracle,
    ];

    pub fn identifier(&self) -> &'static str {
        match self {
            MovyNativeOracleKind::BoolJudgementOracle => "bool_judgement",
            MovyNativeOracleKind::InfiniteLoopOracle => "infinite_loop",
            MovyNativeOracleKind::OverflowOracle => "overflow",
            MovyNativeOracleKind::PrecisionLossOracle => "precision_loss",
            MovyNativeOracleKind::ProceedsOracle => "proceeds",
            MovyNativeOracleKind::TypeConversionOracle => "type_conversion",
            MovyNativeOracleKind::TypedBugOracle => "typed_bug",
        }
    }
}

/// Registry managing active native Movy oracles for a fuzzing campaign.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyOracleRegistry {
    pub enabled_oracles: Vec<MovyNativeOracleKind>,
    pub typed_bug_abort: bool,
}

impl Default for MovyOracleRegistry {
    fn default() -> Self {
        Self {
            enabled_oracles: MovyNativeOracleKind::ALL.to_vec(),
            typed_bug_abort: true,
        }
    }
}

impl MovyOracleRegistry {
    pub fn all_enabled() -> Self {
        Self::default()
    }

    pub fn append_cli_args(&self, args: &mut Vec<String>) {
        if self.typed_bug_abort {
            args.push("--typed-bug-abort".to_string());
        }
    }
}

/// The 8 Native Movy v0.0.4 Static Analysis Detectors (`movy sui static-analysis`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum MovyStaticDetector {
    BoolJudgement,    // bool_judgement::analyze
    InfiniteLoop,     // infinite_loop::analyze
    PrecisionLoss,    // precision_loss::analyze
    TypeConversion,   // type_conversion::analyze
    UncheckedReturn,  // unchecked_return::analyze
    UnusedConst,      // unused_const::analyze
    UnusedPrivateFun, // unused_private_fun::analyze
    UnusedStruct,     // unused_struct::analyze
}

impl MovyStaticDetector {
    pub const ALL: [MovyStaticDetector; 8] = [
        MovyStaticDetector::BoolJudgement,
        MovyStaticDetector::InfiniteLoop,
        MovyStaticDetector::PrecisionLoss,
        MovyStaticDetector::TypeConversion,
        MovyStaticDetector::UncheckedReturn,
        MovyStaticDetector::UnusedConst,
        MovyStaticDetector::UnusedPrivateFun,
        MovyStaticDetector::UnusedStruct,
    ];

    pub fn all() -> &'static [MovyStaticDetector] {
        &Self::ALL
    }

    pub fn analyzer_symbol(&self) -> &'static str {
        match self {
            MovyStaticDetector::BoolJudgement => "bool_judgement::analyze",
            MovyStaticDetector::InfiniteLoop => "infinite_loop::analyze",
            MovyStaticDetector::PrecisionLoss => "precision_loss::analyze",
            MovyStaticDetector::TypeConversion => "type_conversion::analyze",
            MovyStaticDetector::UncheckedReturn => "unchecked_return::analyze",
            MovyStaticDetector::UnusedConst => "unused_const::analyze",
            MovyStaticDetector::UnusedPrivateFun => "unused_private_fun::analyze",
            MovyStaticDetector::UnusedStruct => "unused_struct::analyze",
        }
    }

    pub fn cli_detector_name(&self) -> &'static str {
        match self {
            MovyStaticDetector::BoolJudgement => "bool-judgement",
            MovyStaticDetector::InfiniteLoop => "infinite-loop",
            MovyStaticDetector::PrecisionLoss => "precision-loss",
            MovyStaticDetector::TypeConversion => "type-conversion",
            MovyStaticDetector::UncheckedReturn => "unchecked-return",
            MovyStaticDetector::UnusedConst => "unused-const",
            MovyStaticDetector::UnusedPrivateFun => "unused-private-fun",
            MovyStaticDetector::UnusedStruct => "unused-struct",
        }
    }
}

/// Configuration for running Movy's 8 native static analysis detectors.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyStaticAnalysisConfig {
    pub active_detectors: Vec<MovyStaticDetector>,
}

impl Default for MovyStaticAnalysisConfig {
    fn default() -> Self {
        Self {
            active_detectors: MovyStaticDetector::ALL.to_vec(),
        }
    }
}

impl MovyStaticAnalysisConfig {
    pub fn build_cli_args(&self, local_package: &str) -> Vec<String> {
        vec![
            "sui".to_string(),
            "static-analysis".to_string(),
            "-l".to_string(),
            local_package.to_string(),
        ]
    }

    pub fn build_cli_args_with_output(
        &self,
        local_package: &str,
        output_path: &str,
    ) -> Vec<String> {
        vec![
            "sui".to_string(),
            "static-analysis".to_string(),
            "-l".to_string(),
            local_package.to_string(),
            "-o".to_string(),
            output_path.to_string(),
        ]
    }
}

/// Configuration for Movy Snapshot and Persistent Storage Backends.
/// Strictly enforces that `-f` / `--force-removal` is NEVER used.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovySnapshotStoreConfig {
    pub cached_snapshot_path: String,     // env.bin (184 MB)
    pub fuzz_meta_path: String,           // fuzz_meta.json (649 MB)
    pub rocks_store_read_only: bool,      // RocksCachedStore::open_cf_for_read_only
    pub restore_snapshot: bool,           // CachedStore::restore_snapshot
    pub dex_forked_replay: bool,          // DexForkedReplayStore
    pub sui_grpc_client_endpoint: String, // :9002 (CP 339738000) or :9005 (CP 341905794)
}

impl Default for MovySnapshotStoreConfig {
    fn default() -> Self {
        let default_ep = std::env::var("SHADOW_PARALLAX_GRPC_URL")
            .ok()
            .or_else(|| std::env::var("SHADOW_PARALLAX_GRPC_ENDPOINT").ok())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "http://127.0.0.1:9002".to_string());
        let cetus_out = crate::storage_router::resolve_movy_runs_dir()
            .join("cetus")
            .join("output_latest");
        Self {
            cached_snapshot_path: cetus_out.join("env.bin").display().to_string(),
            fuzz_meta_path: cetus_out.join("fuzz_meta.json").display().to_string(),
            rocks_store_read_only: true,
            restore_snapshot: true,
            dex_forked_replay: true,
            sui_grpc_client_endpoint: default_ep,
        }
    }
}

impl MovySnapshotStoreConfig {
    /// Validates that CLI arguments NEVER contain `-f` or `--force-removal`.
    pub fn assert_safe_cli_arguments(args: &[String]) -> Result<(), String> {
        for arg in args {
            if arg == "-f" || arg == "--force-removal" {
                return Err("CRITICAL_INVARIANT_VIOLATION: `-f` / `--force-removal` is forbidden to preserve persistent env.bin and fuzz_meta.json snapshots!".to_string());
            }
        }
        Ok(())
    }
}

/// MoveTypeGraph & MoveCallGraph query helper.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MoveGraphQueryHarness {
    pub call_graph_enabled: bool,
    pub type_graph_enabled: bool,
}

impl MoveGraphQueryHarness {
    pub fn build_type_graph_producers_query(type_name: &str) -> String {
        format!("type_graph.find_producers(\"{}\")", type_name)
    }

    pub fn build_type_graph_consumers_query(type_name: &str) -> String {
        format!("type_graph.find_consumers(\"{}\")", type_name)
    }
}

// ============================================================================
// HAKI-SUI-SHADOW DERIVED PROTOCOL ADAPTERS & FULL-FORK PTB VERIFIER
// ============================================================================

/// Cetus Dynamic Tick Decoder: decodes dynamic field BCS data for CLMM tick maps.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DecodedCetusDynamicTick {
    pub field_name: u64,
    pub score: u64,
    pub next_count: usize,
    pub previous: Option<u64>,
    pub liquidity_gross: u128,
    pub liquidity_net: i128,
    pub fee_growth_outside_a: u128,
    pub fee_growth_outside_b: u128,
}

pub struct CetusDynamicTickDecoder;

impl CetusDynamicTickDecoder {
    /// Decodes a ULEB128 prefix from byte slice.
    pub fn decode_uleb128(bytes: &[u8]) -> Option<(usize, usize)> {
        let mut value = 0usize;
        let mut shift = 0;
        for (i, &byte) in bytes.iter().enumerate() {
            if shift >= 64 {
                return None;
            }
            let byte_val = (byte & 0x7F) as usize;
            value |= byte_val << shift;
            if byte & 0x80 == 0 {
                return Some((value, i + 1));
            }
            shift += 7;
        }
        None
    }

    /// Decodes dynamic field BCS bytes into a structured `DecodedCetusDynamicTick`.
    pub fn decode(bytes: &[u8]) -> Result<DecodedCetusDynamicTick, String> {
        if bytes.len() < 48 {
            return Err("BCS payload too short for dynamic field header".to_string());
        }
        let mut offset = 32usize;
        let field_name = u64::from_le_bytes(
            bytes[offset..offset + 8]
                .try_into()
                .map_err(|_| "Failed reading field_name")?,
        );
        offset += 8;
        let score = u64::from_le_bytes(
            bytes[offset..offset + 8]
                .try_into()
                .map_err(|_| "Failed reading score")?,
        );
        offset += 8;

        let (next_count, uleb_len) = Self::decode_uleb128(&bytes[offset..])
            .ok_or_else(|| "Failed decoding uleb128 next_count".to_string())?;
        offset += uleb_len;

        let skip_bytes = next_count * 9;
        if offset + skip_bytes > bytes.len() {
            return Err("Truncated next array in skip list node".to_string());
        }
        offset += skip_bytes;

        if offset >= bytes.len() {
            return Err("Truncated previous option tag".to_string());
        }
        let is_none = bytes[offset];
        offset += 1;
        let previous = if is_none == 0 {
            if offset + 8 > bytes.len() {
                return Err("Truncated previous u64 value".to_string());
            }
            let prev_val = u64::from_le_bytes(bytes[offset..offset + 8].try_into().unwrap());
            offset += 8;
            Some(prev_val)
        } else {
            None
        };

        let liquidity_gross = if offset + 16 <= bytes.len() {
            let val = u128::from_le_bytes(bytes[offset..offset + 16].try_into().unwrap());
            offset += 16;
            val
        } else {
            0u128
        };

        let liquidity_net = if offset + 16 <= bytes.len() {
            let val = i128::from_le_bytes(bytes[offset..offset + 16].try_into().unwrap());
            offset += 16;
            val
        } else {
            0i128
        };

        let fee_growth_outside_a = if offset + 16 <= bytes.len() {
            let val = u128::from_le_bytes(bytes[offset..offset + 16].try_into().unwrap());
            offset += 16;
            val
        } else {
            0u128
        };

        let fee_growth_outside_b = if offset + 16 <= bytes.len() {
            u128::from_le_bytes(bytes[offset..offset + 16].try_into().unwrap())
        } else {
            0u128
        };

        Ok(DecodedCetusDynamicTick {
            field_name,
            score,
            next_count,
            previous,
            liquidity_gross,
            liquidity_net,
            fee_growth_outside_a,
            fee_growth_outside_b,
        })
    }
}

/// NAVI Health Factor Analyzer: computes collateral health factor and liquidation threshold.
pub struct NaviHealthFactorAnalyzer;

impl NaviHealthFactorAnalyzer {
    pub fn calculate_health_factor(collaterals: &[(u64, u64, u64)], debts: &[(u64, u64)]) -> f64 {
        let mut total_collateral_weighted: u128 = 0;
        for &(amt, price, threshold) in collaterals {
            let val = (amt as u128) * (price as u128);
            total_collateral_weighted += (val * (threshold as u128)) / 10000;
        }

        let mut total_debt_value: u128 = 0;
        for &(amt, price) in debts {
            total_debt_value += (amt as u128) * (price as u128);
        }

        if total_debt_value == 0 {
            return 999.0;
        }

        (total_collateral_weighted as f64) / (total_debt_value as f64)
    }

    pub fn is_liquidatable(health_factor: f64) -> bool {
        health_factor < 1.0
    }
}

/// DeepBook v3 Flash Loan PTB Builder: structurally enforces borrow-repay invariant.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DeepBookFlashLoanPtb {
    pub pool_object_id: String,
    pub borrow_amount: u64,
    pub fee_bps: u64,
    pub repayment_amount: u64,
    pub commands: Vec<String>,
    pub hot_potato_consumed: bool,
}

pub struct DeepBookFlashLoanPtbBuilder;

impl DeepBookFlashLoanPtbBuilder {
    pub fn build(pool_id: &str, amount: u64, fee_bps: u64) -> DeepBookFlashLoanPtb {
        let fee = (amount * fee_bps) / 10000;
        let repayment = amount + fee;
        let commands = vec![
            format!(
                "0: deepbook::pool::borrow_flashloan_base({}, {}) -> (coin, receipt)",
                pool_id, amount
            ),
            "1: cetus::clmm::swap_exact_in(coin) -> swapped_coin".to_string(),
            format!(
                "2: deepbook::pool::return_flashloan_base({}, swapped_coin, receipt)",
                pool_id
            ),
        ];

        DeepBookFlashLoanPtb {
            pool_object_id: pool_id.to_string(),
            borrow_amount: amount,
            fee_bps,
            repayment_amount: repayment,
            commands,
            hot_potato_consumed: true,
        }
    }
}

/// Exact job metadata required before a harvested PTB may cross the filesystem/queue boundary.
/// Metadata alone is insufficient: the encoded MoveCall target must match as well.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HarvestedPtbJobBinding {
    pub package_digest: String,
    pub target_module: String,
    pub target_function: String,
    pub property_id: String,
    pub witness_id: String,
}

impl HarvestedPtbJobBinding {
    pub fn new(
        package_digest: impl Into<String>,
        target_module: impl Into<String>,
        target_function: impl Into<String>,
        property_id: impl Into<String>,
        witness_id: impl Into<String>,
    ) -> Self {
        Self {
            package_digest: package_digest.into(),
            target_module: target_module.into(),
            target_function: target_function.into(),
            property_id: property_id.into(),
            witness_id: witness_id.into(),
        }
    }

    /// R2 (2026-12-31): verification-side harvest binding (queue drain + Gate-D).
    /// The witness id MUST be the ORIGINAL witness id under which the seed/witness
    /// docs were persisted (the producing mission key) - NEVER the validation job
    /// id: no persisted doc carries a validation job id as its witness id, so a
    /// job-id binding can never match and the coupled verification would silently
    /// never run.
    pub fn for_original_witness(
        package_digest: impl Into<String>,
        target_module: impl Into<String>,
        target_function: impl Into<String>,
        property_id: impl Into<String>,
        original_witness_id: impl Into<String>,
    ) -> Self {
        Self::new(
            package_digest,
            target_module,
            target_function,
            property_id,
            original_witness_id,
        )
    }

    fn is_complete(&self) -> bool {
        [
            &self.package_digest,
            &self.target_module,
            &self.target_function,
            &self.property_id,
            &self.witness_id,
        ]
        .iter()
        .all(|value| !value.trim().is_empty())
    }
}

fn normalized_package_binding(value: &str) -> String {
    value.trim().trim_start_matches("0x").to_ascii_lowercase()
}

fn canonical_package_id(value: &str) -> Option<String> {
    let normalized = normalized_package_binding(value);
    if normalized.is_empty()
        || normalized.len() > 64
        || !normalized
            .chars()
            .all(|character| character.is_ascii_hexdigit())
    {
        return None;
    }
    Some(format!("{normalized:0>64}"))
}

fn required_ptb_metadata<'a>(doc: &'a serde_json::Value, key: &str) -> Result<&'a str, String> {
    doc.get(key)
        .and_then(|value| value.as_str())
        .map(str::trim)
        .filter(|value| !value.is_empty())
        .ok_or_else(|| format!("harvested_ptb_metadata_missing:{key}"))
}

/// Fail closed unless both the declared job metadata and a real encoded MoveCall belong to the
/// same package/module/function/property/witness. In particular, a `foo` job cannot harvest `bar`.
pub fn validate_harvested_ptb_job_binding(
    raw_seed_or_trace: &str,
    expected: &HarvestedPtbJobBinding,
) -> Result<(), String> {
    if !expected.is_complete() {
        return Err("harvested_ptb_job_binding_incomplete".to_string());
    }
    let doc: serde_json::Value = serde_json::from_str(raw_seed_or_trace)
        .map_err(|_| "harvested_ptb_metadata_missing".to_string())?;
    if normalized_package_binding(required_ptb_metadata(&doc, "package_digest")?)
        != normalized_package_binding(&expected.package_digest)
    {
        return Err("harvested_ptb_package_mismatch".to_string());
    }
    for (key, wanted) in [
        ("target_module", expected.target_module.as_str()),
        ("target_function", expected.target_function.as_str()),
        ("property_id", expected.property_id.as_str()),
        ("witness_id", expected.witness_id.as_str()),
    ] {
        if required_ptb_metadata(&doc, key)? != wanted.trim() {
            return Err(format!("harvested_ptb_metadata_mismatch:{key}"));
        }
    }

    let evaluation = crate::parallax_fork::ParallaxForkRunner::evaluate_movy_json_seed_payload(
        raw_seed_or_trace.as_bytes(),
    );
    if let Some(reason) = evaluation.rejected_reason {
        return Err(format!("harvested_ptb_rejected:{reason}"));
    }
    let expected_package = normalized_package_binding(&expected.package_digest);
    let call_matches = evaluation.move_call_targets.iter().any(|target| {
        let parts: Vec<&str> = target.split("::").collect();
        parts.len() == 3
            && normalized_package_binding(parts[0]) == expected_package
            && parts[1].trim() == expected.target_module.trim()
            && parts[2].trim() == expected.target_function.trim()
    });
    if !call_matches {
        // R2 (2026-12-31): harvest native crash/trace PTB candidates WITHOUT weakening
        // the required binding. Native crash/trace docs carry an explicit embedded BCS
        // TransactionData::V1 payload instead of encoded sequence/commands. They remain
        // bound through the SAME strict five-field metadata contract above
        // (package/module/function/property/witness, exact match, none optional) plus a
        // structurally valid unsigned transaction payload. Docs WITH encoded commands
        // keep the exact MoveCall-target check unchanged.
        let has_encoded_commands = doc
            .pointer("/sequence/commands")
            .or_else(|| doc.get("commands"))
            .and_then(|value| value.as_array())
            .is_some_and(|commands| !commands.is_empty());
        if has_encoded_commands {
            return Err("harvested_ptb_call_target_mismatch".to_string());
        }
        let native_bcs_bound = crate::parallax_fork::ParallaxForkRunner::
            build_unsigned_bcs_transaction_data_v1_from_seed_json(raw_seed_or_trace.as_bytes())
                .is_some_and(|bcs| {
                    crate::parallax_fork::ParallaxForkRunner::is_structural_transaction_data_v1(
                        &bcs,
                    )
                });
        if !native_bcs_bound {
            return Err("harvested_ptb_call_target_mismatch".to_string());
        }
    }
    Ok(())
}

/// Gate C Full-Fork PTB Verification Gate (separates E2 technical fork verification from E3 >$100 bounty eligibility).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FullForkPtbVerificationRecord {
    pub candidate_id: String,
    pub fork_endpoint: String,
    pub defect_class_id: String,
    pub execution_status: String,
    pub net_balance_delta_usd: f64,
    pub ptb_commands_executed: usize,
    pub kuzu_cfg_edge_updated: bool,
    pub cognee_feedback_delta: f64,
    pub verified_at_checkpoint: u64,
    #[serde(default)]
    pub technical_verified: bool,
    #[serde(default)]
    pub economic_bounty_eligible: bool,
    #[serde(default)]
    pub grpc_status: String,
    #[serde(default)]
    pub vm_error_detail: Option<String>,
    #[serde(default)]
    pub gas_computation_cost: u64,
    #[serde(default)]
    pub events_count: usize,
}

fn sanitize_fork_error_detail(raw: &str) -> String {
    let cleaned: String = raw
        .chars()
        .map(|c| if c.is_control() { ' ' } else { c })
        .collect();
    let collapsed = cleaned.split_whitespace().collect::<Vec<_>>().join(" ");
    if collapsed.len() > 240 {
        format!("{}...", &collapsed[..240])
    } else {
        collapsed
    }
}

pub struct FullForkPtbVerifier;

impl FullForkPtbVerifier {
    pub fn resolve_bigquery_defect_class(property_id: &str, signature: &str) -> &'static str {
        if signature.contains("A1") || property_id.contains("ARITH") || property_id.contains("M1") {
            "A1_BitShift_Precision_Loss"
        } else if signature.contains("D1")
            || property_id.contains("DOF")
            || property_id.contains("M4")
        {
            "D1_Dynamic_Field_Orphan"
        } else if signature.contains("E1")
            || property_id.contains("STALE")
            || property_id.contains("ORACLE")
        {
            "E1_Oracle_Staleness_Depeg"
        } else if signature.contains("F1") || property_id.contains("FLASH") {
            "F1_Flash_Loan_Insolvency"
        } else if signature.contains("F2") || property_id.contains("DUST") {
            "F2_Dust_Bypass_Reentrancy"
        } else {
            "B1_State_Reversion_Bypass"
        }
    }

    pub fn grpc_simulation_path() -> &'static str {
        "/sui.rpc.v2.TransactionExecutionService/SimulateTransaction"
    }

    pub fn get_patched_fork_url() -> String {
        std::env::var("SHADOW_PATCHED_FORK_URL")
            .unwrap_or_else(|_| "http://127.0.0.1:9006".to_string())
    }

    /// PKG-175 T8 FALSE-PROMOTION-FIX: a fork verify may only count as a positive
    /// execution effect when the gRPC status reflects a real execution with concrete
    /// effects. `grpc_error`, `grpc_unreachable`, `grpc_timeout`, `vm_success_no_effects`,
    /// `missing_bcs`, `invalid_bcs_v1` and any `vm_status:*` (missing objects, abort) are
    /// NEVER a positive effect and MUST NEVER become `ZERO_LOSS_PASS`.
    pub fn fork_status_is_concrete_effect(grpc_status: &str) -> bool {
        matches!(
            grpc_status,
            "vm_success" | "property_violation_confirmed" | "defect_abort_confirmed"
        )
    }

    /// Ordinary SUCCESS with events/return values is an execution observation, not a vulnerability
    /// witness. Only an explicit property-bound violation or a targeted defect abort is independent.
    pub fn fork_status_is_independent_violation_witness(grpc_status: &str) -> bool {
        matches!(
            grpc_status,
            "property_violation_confirmed" | "defect_abort_confirmed"
        )
    }

    pub fn has_explicit_property_bound_violation(
        events: &[serde_json::Value],
        property_id: &str,
    ) -> bool {
        let expected_property = property_id.trim();
        if expected_property.is_empty() {
            return false;
        }
        events.iter().any(|event| {
            let bound = event
                .get("property_id")
                .and_then(|value| value.as_str())
                .map(str::trim)
                == Some(expected_property);
            let violated = event
                .get("property_bound_violation")
                .or_else(|| event.get("violation"))
                .and_then(|value| value.as_bool())
                .unwrap_or(false)
                || event
                    .get("status")
                    .and_then(|value| value.as_str())
                    .is_some_and(|status| {
                        matches!(
                            status.trim().to_ascii_uppercase().as_str(),
                            "VIOLATED" | "PROPERTY_VIOLATED" | "PROPERTY_BOUND_VIOLATION"
                        )
                    });
            bound && violated
        })
    }

    pub fn service_info_identity_complete(
        info: &crate::vm_execution_bridge::GrpcServiceInfoResponse,
    ) -> bool {
        !info.chain_id.trim().is_empty()
            && !info.chain.trim().is_empty()
            && info.epoch > 0
            && info.checkpoint_height > 0
    }

    /// SimulateTransaction carries no checkpoint. Bind the SAME chain/epoch/checkpoint immediately
    /// before and after simulation so a fork snapshot swap cannot be promoted as one execution.
    pub fn validate_simulation_snapshot_identity(
        pre: &crate::vm_execution_bridge::GrpcServiceInfoResponse,
        post: &crate::vm_execution_bridge::GrpcServiceInfoResponse,
    ) -> Result<u64, String> {
        if !Self::service_info_identity_complete(pre) || !Self::service_info_identity_complete(post)
        {
            return Err("simulation_snapshot_identity_missing".to_string());
        }
        if pre.chain_id.trim() != post.chain_id.trim()
            || pre.chain.trim() != post.chain.trim()
            || pre.epoch != post.epoch
            || pre.checkpoint_height != post.checkpoint_height
        {
            return Err("simulation_snapshot_identity_changed".to_string());
        }
        Ok(post.checkpoint_height)
    }

    /// PKG-175 T8 FALSE-PROMOTION-FIX: fail-closed gate deciding whether a `:9006`
    /// patched-control verification may be treated as a real `ZERO_LOSS_PASS`. Requires a
    /// PROVEN, e2-gate-eligible, checkpoint-matched, compiled-patch-bound attestation whose
    /// target package is bound to the job package digest.
    pub fn evaluate_patched_control_gate(
        attestation: Option<&serde_json::Value>,
        job_package_digest: &str,
        expected_checkpoint: u64,
    ) -> (bool, String) {
        let Some(att) = attestation else {
            return (false, "patched_control_attestation_missing".to_string());
        };
        if !att
            .get("e2_gate_eligible")
            .and_then(|v| v.as_bool())
            .unwrap_or(false)
        {
            return (false, "e2_gate_eligible_false".to_string());
        }
        let checkpoint_match = att
            .get("version_guard")
            .and_then(|v| v.get("checkpoint_match"))
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        if !checkpoint_match {
            return (false, "checkpoint_match_false".to_string());
        }
        let compiled_patch = att
            .get("compiled_patch")
            .and_then(|v| v.as_object())
            .and_then(|patch| patch.get("expected_patch_digest"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_ascii_lowercase();
        if compiled_patch.is_empty() {
            return (false, "compiled_patch_digest_empty".to_string());
        }
        let target = att
            .get("target_pkg_id")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_ascii_lowercase();
        let job = job_package_digest.trim().to_ascii_lowercase();
        let bound = match (canonical_package_id(&target), canonical_package_id(&job)) {
            (Some(target), Some(job)) => target == job,
            _ => false,
        };
        if !bound {
            return (
                false,
                "patched_control_target_not_bound_to_job_digest".to_string(),
            );
        }
        let cp9006 = att
            .get("checkpoint_9006")
            .and_then(|v| v.as_u64())
            .unwrap_or(0);
        if cp9006 == 0 || expected_checkpoint == 0 {
            return (false, "patched_control_checkpoint_missing".to_string());
        }
        if cp9006 != expected_checkpoint {
            return (false, "patched_control_checkpoint_mismatch".to_string());
        }
        (true, "ok".to_string())
    }

    /// Couples a patched-control attestation to the actual fork verdict. Both the queue-drain
    /// and the Gate-D `:9006` path MUST use this helper before creating a measured patched profit.
    /// The attestation checkpoint and the checkpoint read back from the answering fork must be
    /// non-zero and identical; a resolver result alone is insufficient. Callers may additionally
    /// pin an independent expected checkpoint, which must match both values.
    pub fn evaluate_patched_control_measurement(
        attestation: Option<&serde_json::Value>,
        job_package_digest: &str,
        expected_checkpoint: u64,
        verdict: &FullForkPtbVerificationRecord,
    ) -> (Option<f64>, String) {
        let (gate_ok, gate_reason) = Self::evaluate_patched_control_gate(
            attestation,
            job_package_digest,
            expected_checkpoint,
        );
        if !gate_ok {
            return (None, gate_reason);
        }
        // R2 (2026-12-31): the patched control is the NEGATIVE control. A :9006 run that
        // still confirms the property violation or a targeted defect abort proves the
        // patch is NOT clean, so it must never be accepted as a measured patched control
        // (no ZERO_LOSS_PASS / REPRODUCED_FP promotion from an ineffective patch).
        if Self::fork_status_is_independent_violation_witness(&verdict.grpc_status) {
            return (
                None,
                "patched_control_violation_status_not_clean".to_string(),
            );
        }
        // A normal patched SUCCESS is the negative control, not an independent
        // vulnerability witness.
        if !verdict.technical_verified && verdict.grpc_status != "vm_success" {
            return (None, "patched_control_not_technical_verified".to_string());
        }
        if !Self::fork_status_is_concrete_effect(&verdict.grpc_status) {
            return (None, "patched_control_concrete_effect_missing".to_string());
        }
        if !verdict.net_balance_delta_usd.is_finite() {
            return (None, "patched_control_delta_not_finite".to_string());
        }
        if verdict.verified_at_checkpoint == 0 {
            return (
                None,
                "patched_control_verified_checkpoint_missing".to_string(),
            );
        }
        if verdict.verified_at_checkpoint != expected_checkpoint {
            return (
                None,
                "patched_control_verified_checkpoint_mismatch".to_string(),
            );
        }
        (Some(verdict.net_balance_delta_usd), "ok".to_string())
    }

    /// R2 (2026-12-31): the queue-drain UNPATCHED secondary fork replay
    /// (the planned '<job>_smt_parallax_secondary' PARALLAX replay) only forms the
    /// disjoint second witness for a queue job when it is technically verified, shows
    /// a concrete execution effect, reports a finite delta AND is checkpoint-bound to
    /// the queue job's pinned checkpoint (non-zero and exactly equal). A secondary
    /// replay answered at any other checkpoint never forms the job's two-witness pair.
    pub fn unpatched_secondary_witness_bound_to_job_checkpoint(
        verdict: &FullForkPtbVerificationRecord,
        job_checkpoint: u64,
    ) -> bool {
        verdict.technical_verified
            && Self::fork_status_is_concrete_effect(&verdict.grpc_status)
            && verdict.net_balance_delta_usd.is_finite()
            && job_checkpoint != 0
            && verdict.verified_at_checkpoint == job_checkpoint
    }

    /// R2 (2026-12-31): NormalizedResult::target_module carries the controller's
    /// qualified 'protocol::module::function' module id (or a bare module name). The
    /// harvested seed docs persist the BARE module name, so the Gate-D harvest binding
    /// must resolve the finding-local bare module segment (the second-to-last '::'
    /// segment; the whole trimmed string when unqualified) instead of passing the
    /// qualified triple, which can never match a persisted doc.
    pub fn bare_module_from_qualified_module_id(qualified_module_or_triple: &str) -> &str {
        let trimmed = qualified_module_or_triple.trim();
        trimmed.rsplit("::").nth(1).unwrap_or(trimmed)
    }

    /// Checks whether an execution status or error indicates a targeted defect abort (MoveAbort,
    /// assertion failure, arithmetic overflow, freeze, access control breach, invariant failure)
    /// rather than an infrastructure or setup failure.
    pub fn is_targeted_defect_abort(
        status: &str,
        error_message: Option<&str>,
        _property_id: &str,
        _signature: &str,
    ) -> bool {
        let text = format!("{} {}", status, error_message.unwrap_or("")).to_ascii_lowercase();
        let infra_errors = [
            "gasbudgettoolow",
            "insufficientgas",
            "invalidgasobject",
            "invalidsignature",
            "cannotfindobject",
            "objectnotfound",
            "nonexistent",
            "modulenotfound",
            "packagenotfound",
            "systempackageerror",
            "grpc_error",
        ];
        for err in &infra_errors {
            if text.contains(err) {
                return false;
            }
        }
        // Protected admin/guard calls aborting cleanly with authorization errors are expected protections, not defects
        let normal_guard_aborts = [
            "caller_not_authorized",
            "invalid_signer",
            "only_admin",
            "admin_only",
            "only_owner",
            "not_owner",
        ];
        for guard in &normal_guard_aborts {
            if text.contains(guard) {
                return false;
            }
        }
        // Generic user/input validation failures must not be over-classified as targeted security defects
        let user_validation_aborts = [
            "insufficient_balance",
            "insufficient_coin",
            "coin_balance_too_low",
            "zero_amount",
            "invalid_amount",
            "slippage",
            "deadline",
            "expired",
            "already_claimed",
            "paused",
        ];
        for user_err in &user_validation_aborts {
            if text.contains(user_err) {
                return false;
            }
        }
        let defect_indicators = [
            "assertion",
            "assert",
            "arithmetic",
            "overflow",
            "underflow",
            "division_by_zero",
            "vector_error",
            "out_of_bounds",
            "type_mismatch",
            "frozen",
            "freeze",
            "hot_potato",
            "invariant",
            "access_denied",
            "failed_verification",
            "reentrancy",
            "insolvency",
        ];
        defect_indicators.iter().any(|ind| text.contains(ind))
    }

    /// Pure E2 vs E3 classification for full-fork PTB replay outcomes.
    /// Returns `(technical_verified, economic_bounty_eligible, status, cognee_delta)`.
    /// Sub-$100 technically confirmed bugs (e.g. DoS/freeze/auth-bypass) are NEVER penalized as False Positives!
    /// Unreplayed (`fork_executed == false`) candidates return `PENDING_FORK_REPLAY` with `0.0` Cognee penalty.
    pub fn classify_fork_replay_outcome_with_exec(
        live_fork_confirmed: bool,
        is_synthetic: bool,
        ptb_commands_count: usize,
        observed_delta_usd: f64,
        fork_executed: bool,
    ) -> (bool, bool, &'static str, f64) {
        let technical_verified = !is_synthetic && live_fork_confirmed && ptb_commands_count >= 1;
        let economic_bounty_eligible =
            technical_verified && observed_delta_usd.is_finite() && observed_delta_usd > 100.0;
        let (status, cognee_delta) = if economic_bounty_eligible {
            ("CONFIRMED_FULL_FORK_PTB_REPLAY_LIVE_GRPC", 0.985)
        } else if technical_verified {
            // Technically valid E2 witness (unhandled abort, access control break, invariant breach, reentrancy)
            // Earns positive learning reward (0.850, matching Class 4 ConfirmedWitness in bandit policy)
            ("TECHNICAL_WITNESS_CONFIRMED", 0.850)
        } else if !fork_executed {
            ("PENDING_FORK_REPLAY", 0.0)
        } else if !is_synthetic && ptb_commands_count >= 1 {
            ("REJECTED_UNVERIFIED_FORK_REPLAY", -0.150)
        } else {
            ("REJECTED_INSUFFICIENT_DELTA", -0.150)
        };
        (
            technical_verified,
            economic_bounty_eligible,
            status,
            cognee_delta,
        )
    }

    pub fn classify_fork_replay_outcome(
        live_fork_confirmed: bool,
        is_synthetic: bool,
        ptb_commands_count: usize,
        observed_delta_usd: f64,
    ) -> (bool, bool, &'static str, f64) {
        Self::classify_fork_replay_outcome_with_exec(
            live_fork_confirmed,
            is_synthetic,
            ptb_commands_count,
            observed_delta_usd,
            true,
        )
    }

    /// Verifies a candidate PTB against the live PARALLAX gRPC fork ONLY when concrete, structurally
    /// valid BCS `TransactionData` bytes (`is_structural_transaction_data_v1`) are provided.
    /// Never synthesizes fake ASCII `candidate_ptb_<id>` bytes for gRPC `SimulateTransaction`.
    pub async fn verify_candidate_in_full_fork_with_bcs(
        candidate_id: &str,
        property_id: &str,
        signature: &str,
        ptb_commands_count: usize,
        observed_delta_usd: f64,
        fork_url: &str,
        candidate_ptb_bcs: Option<&[u8]>,
    ) -> FullForkPtbVerificationRecord {
        let defect_class = Self::resolve_bigquery_defect_class(property_id, signature);
        let default_unpatched = std::env::var("SHADOW_PARALLAX_RPC")
            .or_else(|_| std::env::var("SHADOW_UNPATCHED_FORK_URL"))
            .unwrap_or_else(|_| "http://127.0.0.1:9002".to_string());
        let default_patched = std::env::var("SHADOW_PATCHED_FORK_URL")
            .unwrap_or_else(|_| "http://127.0.0.1:9006".to_string());
        let endpoint_owned = if fork_url.is_empty() {
            default_unpatched
        } else if fork_url.contains(":9006") {
            default_patched
        } else {
            fork_url.to_string()
        };
        let endpoint = endpoint_owned.as_str();
        let endpoint_kind = if endpoint.contains(":9002") {
            GrpcEndpointKind::Checkpoint339738000Port9002
        } else if endpoint.contains(":9005") {
            GrpcEndpointKind::Checkpoint341905794Port9005
        } else {
            GrpcEndpointKind::Custom(endpoint.to_string())
        };
        // A port number is not checkpoint evidence. The checkpoint is accepted only after identical
        // chain_id/chain/epoch/checkpoint readbacks on BOTH sides of the concrete simulation.
        let mut endpoint_checkpoint: u64 = 0;
        let mut pre_simulation_snapshot: Option<
            crate::vm_execution_bridge::GrpcServiceInfoResponse,
        > = None;
        let mut simulation_attempted = false;
        let mut simulation_snapshot_verified = false;
        let mut execution_observed = false;

        // Allow $0.0 non-monetary technical bugs (DoS/freeze/auth-bypass) to run fork replay; only negative/NaN is invalid
        let is_synthetic = candidate_id.trim().is_empty()
            || candidate_id.to_ascii_lowercase().contains("synthetic")
            || ptb_commands_count < 1
            || !observed_delta_usd.is_finite()
            || observed_delta_usd < 0.0;

        let mut live_fork_confirmed = false;
        let mut fork_verified_delta_usd = 0.0f64;
        let mut grpc_status = if is_synthetic {
            "skipped_synthetic_or_short_ptb".to_string()
        } else {
            "missing_bcs".to_string()
        };
        let mut vm_error_detail: Option<String> = None;
        let mut gas_computation_cost: u64 = 0;
        let mut events_count: usize = 0;
        if !is_synthetic {
            // Fail closed unless concrete structurally-valid BCS TransactionData bytes are supplied.
            if let Some(raw_bytes) = candidate_ptb_bcs {
                if crate::parallax_fork::ParallaxForkRunner::is_structural_transaction_data_v1(
                    raw_bytes,
                ) {
                    let funded_sender =
                        crate::parallax_fork::ParallaxForkRunner::resolve_funded_fork_sender(None);
                    let sim_client = SuiSimulationClient::new(endpoint_kind);
                    let _envelope =
                        sim_client.build_replay_payload(raw_bytes, &funded_sender, 50_000_000);
                    let grpc_req = crate::vm_execution_bridge::GrpcSimulateTransactionRequest {
                        transaction_bytes: raw_bytes.to_vec(),
                        sender: funded_sender.clone(),
                        gas_price: 1_000,
                        gas_budget: 50_000_000,
                    };
                    match crate::vm_execution_bridge::VmExecutionBridge::get_service_info_grpc(
                        endpoint,
                    )
                    .await
                    {
                        Ok(info) if Self::service_info_identity_complete(&info) => {
                            pre_simulation_snapshot = Some(info);
                        }
                        Ok(_) => {
                            grpc_status = "snapshot_pre_readback_incomplete".to_string();
                            vm_error_detail =
                                Some("simulation_snapshot_identity_missing".to_string());
                        }
                        Err(readback_err) => {
                            grpc_status = "snapshot_pre_readback_error".to_string();
                            vm_error_detail =
                                Some(sanitize_fork_error_detail(&readback_err.to_string()));
                        }
                    }
                    // Pure HTTP/2 Tonic gRPC `/sui.rpc.v2.TransactionExecutionService/SimulateTransaction`
                    if pre_simulation_snapshot.is_some() {
                        simulation_attempted = true;
                        match crate::vm_execution_bridge::VmExecutionBridge::simulate_transaction_grpc(
                            endpoint, &grpc_req,
                        )
                        .await
                        {
                        Ok(resp) => {
                            gas_computation_cost = resp.gas_computation_cost;
                            events_count = resp.events.len();
                            let status_ok = resp.execution_status.eq_ignore_ascii_case("SUCCESS");
                            let sim_ev_usd =
                                crate::parallax_fork::ParallaxForkRunner::extract_net_balance_change_usd_from_events(
                                    &resp.events,
                                    Some(&funded_sender),
                                    2.15,
                                );
                            let is_defect_abort = !status_ok
                                && Self::is_targeted_defect_abort(
                                    &resp.execution_status,
                                    resp.error_message.as_deref(),
                                    property_id,
                                    signature,
                                );
                            let has_concrete_effects = !resp.events.is_empty()
                                || !resp.return_values.is_empty()
                                || sim_ev_usd > 0.0
                                || is_defect_abort;
                            if status_ok && resp.error_message.is_none() && has_concrete_effects {
                                execution_observed = true;
                                live_fork_confirmed =
                                    Self::has_explicit_property_bound_violation(
                                        &resp.events,
                                        property_id,
                                    );
                                grpc_status = if live_fork_confirmed {
                                    "property_violation_confirmed".to_string()
                                } else {
                                    // Events/return values alone are not a vulnerability witness.
                                    // This status remains usable as the :9006 negative control.
                                    "vm_success".to_string()
                                };
                                // Fail closed: never fall back to caller-supplied unverified `observed_delta_usd`.
                                fork_verified_delta_usd =
                                    if sim_ev_usd > 0.0 { sim_ev_usd } else { 0.0 };
                            } else if is_defect_abort {
                                grpc_status = "defect_abort_confirmed".to_string();
                                execution_observed = true;
                                live_fork_confirmed = true;
                                fork_verified_delta_usd = 0.0;
                                vm_error_detail = resp
                                    .error_message
                                    .as_deref()
                                    .map(sanitize_fork_error_detail)
                                    .filter(|s| !s.is_empty())
                                    .or_else(|| {
                                        Some(sanitize_fork_error_detail(&resp.execution_status))
                                    });
                            } else if !status_ok || resp.error_message.is_some() {
                                grpc_status = format!(
                                    "vm_status:{}",
                                    sanitize_fork_error_detail(&resp.execution_status)
                                );
                                vm_error_detail = resp
                                    .error_message
                                    .as_deref()
                                    .map(sanitize_fork_error_detail)
                                    .filter(|s| !s.is_empty())
                                    .or_else(|| {
                                        Some(sanitize_fork_error_detail(&resp.execution_status))
                                    });
                            } else {
                                grpc_status = "vm_success_no_effects".to_string();
                                vm_error_detail =
                                    Some("no_events_return_values_or_state_effects".to_string());
                            }
                        }
                        Err(grpc_err) => {
                            grpc_status = "grpc_error".to_string();
                            vm_error_detail =
                                Some(sanitize_fork_error_detail(&grpc_err.to_string()));
                        }
                        }
                    }
                } else {
                    grpc_status = "invalid_bcs_v1".to_string();
                    vm_error_detail = Some("failed_is_structural_transaction_data_v1".to_string());
                }
            }
        }

        if simulation_attempted {
            match crate::vm_execution_bridge::VmExecutionBridge::get_service_info_grpc(endpoint)
                .await
            {
                Ok(post_info) => {
                    let identity = pre_simulation_snapshot
                        .as_ref()
                        .ok_or_else(|| "simulation_snapshot_pre_identity_missing".to_string())
                        .and_then(|pre_info| {
                            Self::validate_simulation_snapshot_identity(pre_info, &post_info)
                        });
                    match identity {
                        Ok(checkpoint) => {
                            endpoint_checkpoint = checkpoint;
                            simulation_snapshot_verified = true;
                        }
                        Err(reason) => {
                            live_fork_confirmed = false;
                            execution_observed = false;
                            grpc_status = "snapshot_identity_mismatch".to_string();
                            vm_error_detail = Some(reason);
                        }
                    }
                }
                Err(readback_err) => {
                    live_fork_confirmed = false;
                    execution_observed = false;
                    grpc_status = "snapshot_post_readback_error".to_string();
                    vm_error_detail = Some(sanitize_fork_error_detail(&readback_err.to_string()));
                }
            }
        }

        let effective_delta_usd = if execution_observed && simulation_snapshot_verified {
            fork_verified_delta_usd
        } else {
            0.0
        };
        // Supplied but structurally invalid BCS is a completed rejection, not a pending replay.
        let fork_executed = (simulation_attempted || grpc_status == "invalid_bcs_v1")
            && !matches!(
                grpc_status.as_str(),
                "missing_bcs"
                    | "skipped_synthetic_or_short_ptb"
                    | "grpc_unreachable"
                    | "grpc_timeout"
            );
        let (technical_verified, economic_bounty_eligible, status, cognee_delta) =
            Self::classify_fork_replay_outcome_with_exec(
                live_fork_confirmed,
                is_synthetic,
                ptb_commands_count,
                effective_delta_usd,
                fork_executed,
            );

        FullForkPtbVerificationRecord {
            candidate_id: candidate_id.to_string(),
            fork_endpoint: endpoint.to_string(),
            defect_class_id: defect_class.to_string(),
            execution_status: status.to_string(),
            net_balance_delta_usd: effective_delta_usd,
            ptb_commands_executed: ptb_commands_count,
            kuzu_cfg_edge_updated: technical_verified,
            cognee_feedback_delta: cognee_delta,
            verified_at_checkpoint: if simulation_snapshot_verified
                && execution_observed
                && Self::fork_status_is_concrete_effect(&grpc_status)
            {
                endpoint_checkpoint
            } else {
                0
            },
            technical_verified,
            economic_bounty_eligible,
            grpc_status,
            vm_error_detail,
            gas_computation_cost,
            events_count,
        }
    }

    /// Enforces `FullForkPtbVerifier` confirmation on `StrictGateVerdict` (`F-43`):
    /// E3 (`economic_bounty_eligible`) stays fail-closed unless `FullForkPtbVerifier` also
    /// confirmed live fork replay (`economic_bounty_eligible == true`). Technically verified E2
    /// findings are cleanly downgraded to `TECHNICAL_WITNESS_SUB_THRESHOLD` (never penalized as FP).
    pub fn enforce_on_strict_gate_verdict(
        strict_verdict: &mut crate::result_schema::StrictGateVerdict,
        full_fork_verdict: &FullForkPtbVerificationRecord,
    ) {
        if full_fork_verdict.technical_verified {
            strict_verdict.technical_verified = true;
            strict_verdict.overall_verified = true;
            if full_fork_verdict.economic_bounty_eligible {
                strict_verdict.economic_bounty_eligible = true;
                strict_verdict.gate_c_passed = true;
                strict_verdict.gate_c_net_extraction_usd = full_fork_verdict.net_balance_delta_usd;
                strict_verdict.classification = "VERIFIED_BOUNTY_E3".to_string();
                strict_verdict.rejection_reason = None;
            } else {
                strict_verdict.economic_bounty_eligible = false;
                strict_verdict.gate_c_passed = false;
                strict_verdict.gate_c_net_extraction_usd = full_fork_verdict.net_balance_delta_usd;
                strict_verdict.classification = "TECHNICAL_WITNESS_CONFIRMED".to_string();
                strict_verdict.rejection_reason = None;
            }
        } else if strict_verdict.economic_bounty_eligible
            && !full_fork_verdict.economic_bounty_eligible
        {
            strict_verdict.economic_bounty_eligible = false;
            strict_verdict.gate_c_passed = false;
            strict_verdict.gate_c_net_extraction_usd = full_fork_verdict.net_balance_delta_usd;
            if strict_verdict.technical_verified {
                // Technical zero-day (E2 witness) remains overall verified even if economic bounty (> $100) is unconfirmed
                strict_verdict.overall_verified = true;
                strict_verdict.classification = "TECHNICAL_WITNESS_CONFIRMED".to_string();
                strict_verdict.rejection_reason = None;
            } else if full_fork_verdict.execution_status == "PENDING_FORK_REPLAY" {
                strict_verdict.overall_verified = false;
                strict_verdict.classification = "UNPROVEN".to_string();
                strict_verdict.rejection_reason = Some("PENDING_FORK_REPLAY".to_string());
            } else {
                strict_verdict.overall_verified = false;
                strict_verdict.classification = "REJECTED_FP".to_string();
                strict_verdict.rejection_reason = Some(format!(
                    "REJECTED_FULL_FORK_UNCONFIRMED: {}",
                    full_fork_verdict.execution_status
                ));
            }
        }
    }

    pub async fn verify_candidate_in_full_fork(
        candidate_id: &str,
        property_id: &str,
        signature: &str,
        ptb_commands_count: usize,
        observed_delta_usd: f64,
        fork_url: &str,
    ) -> FullForkPtbVerificationRecord {
        // Without concrete BCS bytes, fail closed rather than fabricating ASCII `candidate_ptb_*` bytes.
        Self::verify_candidate_in_full_fork_with_bcs(
            candidate_id,
            property_id,
            signature,
            ptb_commands_count,
            observed_delta_usd,
            fork_url,
            None,
        )
        .await
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_revela_adapter_args_use_bytecode_file_for_mv_paths() {
        let args = UnifiedFrameworkController::build_revela_adapter_args(
            "revela",
            Path::new("build/cetus/pool.mv"),
        );
        assert_eq!(args, vec!["--bytecode", "build/cetus/pool.mv"]);
        assert!(!args.contains(&"-b".to_string()));
    }

    #[test]
    fn test_movy_snapshot_store_assert_safe_cli_arguments() {
        let safe_args = vec![
            "sui".to_string(),
            "fuzz".to_string(),
            "-o".to_string(),
            "/tmp/out".to_string(),
        ];
        assert!(MovySnapshotStoreConfig::assert_safe_cli_arguments(&safe_args).is_ok());

        let unsafe_args_short = vec!["sui".to_string(), "fuzz".to_string(), "-f".to_string()];
        assert!(MovySnapshotStoreConfig::assert_safe_cli_arguments(&unsafe_args_short).is_err());

        let unsafe_args_long = vec![
            "sui".to_string(),
            "fuzz".to_string(),
            "--force-removal".to_string(),
        ];
        assert!(MovySnapshotStoreConfig::assert_safe_cli_arguments(&unsafe_args_long).is_err());
    }

    #[test]
    fn test_movy_7_oracles_and_5_detectors() {
        assert_eq!(MovyNativeOracleKind::ALL.len(), 7);
        assert_eq!(MovyStaticDetector::ALL.len(), 8);
        assert_eq!(MovyStaticDetector::all().len(), 8);

        let registry = MovyOracleRegistry::all_enabled();
        let mut args = Vec::new();
        registry.append_cli_args(&mut args);
        assert_eq!(args, vec!["--typed-bug-abort"]);

        let static_config = MovyStaticAnalysisConfig::default();
        let static_args = static_config.build_cli_args("./my_pkg");
        assert_eq!(
            static_args,
            vec!["sui", "static-analysis", "-l", "./my_pkg"]
        );
    }

    #[test]
    fn test_movy_tracer_config_and_concolic() {
        let tracer = MovyTracerConfig::tree_tracer();
        assert_eq!(tracer.backend, MovyTracerBackend::TreeTracer);
        let mut args = Vec::new();
        tracer.append_cli_args(&mut args);
        assert_eq!(args, vec!["--trace"]);

        let concolic = MovyConcolicStateConfig::default();
        assert_eq!(concolic.active_operations.len(), 6);
        assert!(concolic.enable_native_smt_solve);
    }

    #[test]
    fn test_build_movy_autonomous_cli_args_pure_grpc_and_objects() {
        let req = FrameworkExecutionRequest {
            job_id: "job-movy-001".to_string(),
            target_protocol: "cetus".to_string(),
            target_package_id: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
                .to_string(),
            target_module: "clmm".to_string(),
            tool: ToolArm::MovyFuzzer,
            property_spec_id: "M1".to_string(),
            oracle_harness_path: None,
            msl_spec_path: None,
            timeout_seconds: 60,
            ptb_max_commands: 15,
            simulated_oracle_lag_ms: 0,
            custom_cli_flags: vec!["--lcov".to_string()],
        };

        let args = UnifiedFrameworkController::build_movy_autonomous_cli_args(
            &req,
            341905794,
            "",
            &[],
            &["0x2::sui::SUI".to_string()],
        );

        assert!(args.contains(&"-r".to_string()));
        let r_idx = args.iter().position(|a| a == "-r").unwrap();
        assert_eq!(
            args[r_idx + 1],
            "quicknode,none,https://fullnode.mainnet.sui.io:443"
        );

        assert!(!args.contains(&"-g".to_string()));
        assert!(args.contains(&"--graphql-deployment".to_string()));
        assert!(args.contains(&"--checkpoint".to_string()));
        assert!(args.contains(&"341905794".to_string()));
        assert!(args.contains(&"--epoch".to_string()));
        assert!(args.contains(&"1304".to_string()));
        assert!(args.contains(&"--epoch-ms".to_string()));
        assert!(args.contains(&"1730500000000".to_string()));

        let args_9005 = UnifiedFrameworkController::build_movy_autonomous_cli_args(
            &req,
            341905794,
            "http://127.0.0.1:9005",
            &[],
            &["0x2::sui::SUI".to_string()],
        );
        assert!(!args_9005.contains(&"-g".to_string()));
        assert!(!args_9005.contains(&"--graphql".to_string()));
        assert!(!args_9005.contains(&"--graphql-deployment".to_string()));

        assert!(args.contains(&"--objects".to_string()));
        assert!(args.contains(
            &"0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab".to_string()
        ));
        assert!(args.contains(
            &"0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1".to_string()
        ));
        assert!(args.contains(
            &"0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe".to_string()
        ));
        assert!(args.contains(&"--lcov".to_string()));
    }

    /// PKG-162 FRAMEWORK-ADAPTER-CLOSURE: object mappings are a `movy sui test`-only
    /// capability - the builder must switch to `sui test`, emit the upstream
    /// `<type>/0x<object_id>` format (never `param=object`), and keep the fuzz-only
    /// `--objects` fan-out off that path.
    #[test]
    fn test_build_movy_autonomous_cli_args_object_mappings_are_sui_test_only() {
        let req = FrameworkExecutionRequest {
            job_id: "job-movy-002".to_string(),
            target_protocol: "cetus".to_string(),
            target_package_id: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
                .to_string(),
            target_module: "clmm".to_string(),
            tool: ToolArm::MovyFuzzer,
            property_spec_id: "M1".to_string(),
            oracle_harness_path: None,
            msl_spec_path: None,
            timeout_seconds: 60,
            ptb_max_commands: 15,
            simulated_oracle_lag_ms: 0,
            custom_cli_flags: vec![],
        };
        let mapping = crate::vm_execution_bridge::MovyObjectMapping {
            move_type: "0x2::sui::SUI".to_string(),
            object_id: "0x9990000000000000000000000000000000000000000000000000000000000009"
                .to_string(),
        };
        let args = UnifiedFrameworkController::build_movy_autonomous_cli_args(
            &req,
            341905794,
            "",
            &[mapping],
            &[],
        );
        assert_eq!(&args[0..2], &["sui".to_string(), "test".to_string()]);
        let idx = args.iter().position(|a| a == "--object-mapping").unwrap();
        assert_eq!(
            args[idx + 1],
            "0x2::sui::SUI/0x9990000000000000000000000000000000000000000000000000000000000009"
        );
        assert!(!args[idx + 1].contains('='));
        assert!(!args.contains(&"--objects".to_string()));
        assert!(!args.contains(&"--typed-bug-abort".to_string()));
        assert!(args.contains(&"-l".to_string()));
        assert!(args.contains(&"--checkpoint".to_string()));
        assert!(args.contains(&"341905794".to_string()));
    }

    #[test]
    fn test_cetus_dynamic_tick_decoder_and_uleb128() {
        let uleb_bytes = [0x03];
        let (val, len) = CetusDynamicTickDecoder::decode_uleb128(&uleb_bytes).unwrap();
        assert_eq!(val, 3);
        assert_eq!(len, 1);

        let mut bcs = vec![0u8; 32];
        bcs.extend_from_slice(&1000u64.to_le_bytes());
        bcs.extend_from_slice(&50000u64.to_le_bytes());
        bcs.push(0x00);
        bcs.push(0x01);
        bcs.extend_from_slice(&100_000_000u128.to_le_bytes());
        bcs.extend_from_slice(&50_000_000i128.to_le_bytes());

        let tick = CetusDynamicTickDecoder::decode(&bcs).unwrap();
        assert_eq!(tick.field_name, 1000);
        assert_eq!(tick.score, 50000);
        assert_eq!(tick.next_count, 0);
        assert_eq!(tick.previous, None);
        assert_eq!(tick.liquidity_gross, 100_000_000);
        assert_eq!(tick.liquidity_net, 50_000_000);
    }

    #[test]
    fn test_navi_health_factor_and_liquidation() {
        let collaterals = vec![(10u64, 2_000_000u64, 8000u64)];
        let debts = vec![(15u64, 1_000_000u64)];
        let hf = NaviHealthFactorAnalyzer::calculate_health_factor(&collaterals, &debts);
        assert!(hf > 1.05 && hf < 1.07);
        assert!(!NaviHealthFactorAnalyzer::is_liquidatable(hf));

        let debts_high = vec![(20u64, 1_000_000u64)];
        let hf_liq = NaviHealthFactorAnalyzer::calculate_health_factor(&collaterals, &debts_high);
        assert_eq!(hf_liq, 0.8);
        assert!(NaviHealthFactorAnalyzer::is_liquidatable(hf_liq));
    }

    #[test]
    fn test_deepbook_flash_loan_ptb_builder() {
        let pool = "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407";
        let ptb = DeepBookFlashLoanPtbBuilder::build(pool, 1_000_000, 30);
        assert_eq!(ptb.borrow_amount, 1_000_000);
        assert_eq!(ptb.fee_bps, 30);
        assert_eq!(ptb.repayment_amount, 1_003_000);
        assert_eq!(ptb.commands.len(), 3);
        assert!(ptb.hot_potato_consumed);
    }

    #[tokio::test]
    async fn test_full_fork_ptb_verifier_and_defect_classes() {
        assert_eq!(
            FullForkPtbVerifier::resolve_bigquery_defect_class("PROP_ARITH_001", "A1xD1"),
            "A1_BitShift_Precision_Loss"
        );
        assert_eq!(
            FullForkPtbVerifier::resolve_bigquery_defect_class("PROP_FLASH_002", "F1"),
            "F1_Flash_Loan_Insolvency"
        );

        let record = FullForkPtbVerifier::verify_candidate_in_full_fork(
            "CANDIDATE-001",
            "PROP_ARITH_001",
            "A1xD1",
            3,
            1450.0,
            "http://127.0.0.1:9005",
        )
        .await;

        assert_eq!(record.execution_status, "PENDING_FORK_REPLAY");
        assert!(!record.kuzu_cfg_edge_updated);
        assert_eq!(record.cognee_feedback_delta, 0.0);

        // Executed-and-failed fork replay must still reject strictly
        let executed_fail = FullForkPtbVerifier::classify_fork_replay_outcome_with_exec(
            false, false, 3, 1450.0, true,
        );
        assert_eq!(executed_fail.2, "REJECTED_UNVERIFIED_FORK_REPLAY");
        assert!(executed_fail.3 < 0.0);
    }

    #[test]
    fn test_capability_registry_profiles_and_graph_store_kind_mapping() {
        let movy_prof = ToolArm::MovyFuzzer.capability_profile();
        assert_eq!(
            movy_prof.framework,
            shadow_capability_registry::VerificationFramework::MovyFuzzer
        );
        assert_eq!(movy_prof.solver_family, "DYNAMIC_FUZZ_MOVY_V004");
        assert!(movy_prof.reliability_score >= 0.90);
        assert!(movy_prof.timeout_secs >= 30);

        let smt_prof = ToolArm::Z3Cvc5Smt.capability_profile();
        assert_eq!(
            smt_prof.framework,
            shadow_capability_registry::VerificationFramework::BoogieZ3Cvc5Smt
        );
        assert!(UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::MovyFuzzer,
            ToolArm::Z3Cvc5Smt
        ));
        assert!(!UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::SkryDatalog,
            ToolArm::SkryTreeSitter
        ));

        assert_eq!(
            KnowledgeStoreClass::Graphwissen.to_store_kind(),
            shadow_graph_store::KnowledgeStoreKind::GraphwissenStore
        );
        assert_eq!(
            KnowledgeStoreClass::Verifikationswissen.to_store_kind(),
            shadow_graph_store::KnowledgeStoreKind::VerifikationswissenStore
        );
    }

    #[test]
    fn test_crates_movy_adapted_oracles_flash_and_dof_wiring() {
        let oracle_src = UnifiedFrameworkController::build_extra_sources_oracle_module(None);
        assert!(oracle_src.contains("module 0xdeadbeef::oracle"));

        assert!(UnifiedFrameworkController::verify_flash_bracket_and_rule8(
            "cetus", 1_000, 1_500, 10_000, 10_030, 500,
        )
        .unwrap());
        assert!(UnifiedFrameworkController::verify_flash_bracket_and_rule8(
            "unknown_venue",
            1_000,
            1_500,
            10_000,
            10_030,
            500,
        )
        .is_err());

        let dof = movy_adapter_dof::HydratedDynamicField {
            parent_id: "0x1".to_string(),
            field_object_id: "0x2".to_string(),
            field_type: "0x2::coin::Coin<0x2::sui::SUI>".to_string(),
            version: 42,
            bcs_hex: Some("0102".to_string()),
        };
        let (manifest, df_dir, env_dir) =
            UnifiedFrameworkController::harvest_dof_objects_for_movy(&[("0x1", 1)], &[dof])
                .expect("Gate A valid shared object + DOF must succeed");
        assert!(manifest.objects.contains_key("0x2"));
        assert!(df_dir.ends_with("dynamic_fields"));
        assert!(env_dir.ends_with("env_snapshots"));

        assert!(
            UnifiedFrameworkController::harvest_dof_objects_for_movy(&[("0xbad", 9)], &[]).is_err()
        );
    }
}

/// PKG-162-P0-2 (Coordinator-Triage 2026-12-29): Evidence modality of a tool arm.
///
/// Family-name inequality alone is NOT an independence proof: Skry and MoveScanner
/// carry different family names but are both static structural hints; Z3/cvc5/
/// Bitwuzla on the same formula are one symbolic family; a patched/unpatched pair
/// shares one arm and is a control pair, never two independent families. Gate-B
/// witness families must differ in their evidence MODALITY as well as in their
/// canonical family name.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EvidenceModality {
    /// Movy execution substrate (fuzz + concolic share the Movy engine).
    MovyExecution,
    /// Bytecode-grounded symbolic solving (Z3/cvc5/Bitwuzla QF_BV256 racer).
    SymbolicSmt,
    /// Formal proof systems (sui-prover/Boogie, Certora CVLM).
    FormalProof,
    /// Checkpoint-bound fork replay (PARALLAX :9002/:9006).
    ReplayControl,
    /// Static structural hints (Skry, MoveScanner, Knowdit, Revela, EDSS).
    StaticStructure,
}

/// Maps a tool arm to its evidence modality (PKG-162-P0-2).
pub fn evidence_modality(tool: ToolArm) -> EvidenceModality {
    match tool {
        ToolArm::MovyFuzzer | ToolArm::MovyConcolic => EvidenceModality::MovyExecution,
        ToolArm::Z3Cvc5Smt => EvidenceModality::SymbolicSmt,
        ToolArm::SuiMoveProver | ToolArm::CertoraCvlm => EvidenceModality::FormalProof,
        ToolArm::ParallaxForkReplay => EvidenceModality::ReplayControl,
        ToolArm::RevelaDecompile
        | ToolArm::SkryTreeSitter
        | ToolArm::SkryDatalog
        | ToolArm::Knowdit
        | ToolArm::SuiEdssSensor
        | ToolArm::MoveScanner => EvidenceModality::StaticStructure,
    }
}

#[cfg(test)]
mod pkg162_pret8_tests {
    use super::*;

    #[test]
    fn pkg162_p02_static_vs_static_is_never_disjoint_even_with_different_names() {
        assert!(!UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::SkryDatalog,
            ToolArm::MoveScanner,
        ));
        assert!(!UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::RevelaDecompile,
            ToolArm::Knowdit,
        ));
    }

    #[test]
    fn pkg162_p02_movy_fuzz_and_concolic_share_substrate() {
        assert!(!UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::MovyFuzzer,
            ToolArm::MovyConcolic,
        ));
    }

    #[test]
    fn pkg162_p02_same_arm_and_same_family_are_never_disjoint() {
        assert!(!UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::ParallaxForkReplay,
            ToolArm::ParallaxForkReplay,
        ));
        assert!(!UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::SkryTreeSitter,
            ToolArm::SkryDatalog,
        ));
        assert!(!UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::SkryDatalog,
            ToolArm::Knowdit,
        ));
    }

    #[test]
    fn pkg162_p02_cross_modality_pairs_stay_disjoint() {
        assert!(UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::MovyFuzzer,
            ToolArm::SuiMoveProver,
        ));
        assert!(UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::MovyFuzzer,
            ToolArm::SkryDatalog,
        ));
        assert!(UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::Z3Cvc5Smt,
            ToolArm::SuiMoveProver,
        ));
        assert!(UnifiedFrameworkController::are_disjoint_solver_families(
            ToolArm::ParallaxForkReplay,
            ToolArm::MovyFuzzer,
        ));
    }
}
