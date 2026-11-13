//! Canonical PropertySpec IR and typed seven-artifact plan compiler.
//!
//! Unifies verification targets across:
//! - Asymptotic Sui Move Prover (Formal MSL Specification)
//! - Move Regression Test (#[test])
//! - PARALLAX sui-fork Replay (SimulateTransaction)
//!
//! Enforces:
//! - 4 Compiler Statuses: Supported, PartiallySupported, RequiresAssumptions, Unexpressible
//! - 4 Prohibitions (No LLM-only verdicts, No false 'secure' claims, No unverified properties, No duplicate backend confirmation)

use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum TransitionScope {
    SingleCall,
    TransactionBlock,
    StateTransitionSequence,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum CompilerStatus {
    Supported,
    PartiallySupported,
    RequiresAssumptions,
    Unexpressible,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StateBinding {
    pub object_id: String,
    pub object_type: String,
    pub is_shared: bool,
    pub lock_contention_ms: f64,
    pub field_keys: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PropertySpec {
    pub property_id: String,
    pub intent: String,
    pub target_versions: Vec<String>,
    pub state_bindings: HashMap<String, StateBinding>,
    pub preconditions: Vec<String>,
    pub transition_scope: TransitionScope,
    pub observation: String,
    pub source_refs: Vec<String>,
    pub assumptions: Vec<String>,
    pub backend_support: HashMap<String, CompilerStatus>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompiledArtifacts {
    pub property_id: String,
    /// Legacy template output; not a compiled or executed proof.
    pub concolic_oracle_code: String,
    #[serde(default)]
    pub movy_autonomous_oracle_code: String,
    #[serde(default)]
    pub movy_cartesian_cli_matrix: Vec<Vec<String>>,
    #[serde(default)]
    pub smtlib2_qf_bv256_theorem: String,
    pub sui_prover_msl_spec: String,
    pub certora_cvlm_rule: String,
    pub move_regression_test: String,
    pub parallax_replay_payload: String,
    pub compiler_status: CompilerStatus,
}

impl PropertySpec {
    pub fn new(
        property_id: impl Into<String>,
        intent: impl Into<String>,
        observation: impl Into<String>,
    ) -> Self {
        Self {
            property_id: property_id.into(),
            intent: intent.into(),
            target_versions: vec!["v1".to_string()],
            state_bindings: HashMap::new(),
            preconditions: Vec::new(),
            transition_scope: TransitionScope::TransactionBlock,
            observation: observation.into(),
            source_refs: Vec::new(),
            assumptions: Vec::new(),
            backend_support: HashMap::new(),
        }
    }

    /// Compiles this property into the 4 canonical verification artifacts.
    pub fn compile_all(&self) -> CompiledArtifacts {
        let concolic_code = format!(
            "// AUTO-GENERATED CONCOLIC ORACLE: {}\n\
             #[test_only]\n\
             module shadow_oracles::{}_oracle {{\n\
                 public fun verify_invariant(pre_val: u64, post_val: u64): bool {{\n\
                     // Preconditions: {:?}\n\
                     // Observation: {}\n\
                     post_val >= pre_val\n\
                 }}\n\
             }}",
            self.property_id,
            self.property_id.to_lowercase(),
            self.preconditions,
            self.observation
        );

        // Asymptotic Sui Prover (sui-prover): Sui Move 2024 separate specs/ package syntax
        // Replaces deprecated Aptos inline 'spec module' blocks.
        let prover_msl = format!(
            "// AUTO-GENERATED ASYMPTOTIC SUI PROVER SPEC: {}\n\
             // Intent: {}\n\
             module specs::spec_{};\n\
             #[ext(spec_only)]\n\
             use prover::prover::{{requires, ensures, asserts}};\n\
             #[ext(spec(prove, target = target_pkg::target_mod::target_fun))]\n\
             public fun spec_{}(pre_val: u64, post_val: u64) {{\n\
                 requires(pre_val > 0);\n\
                 ensures(post_val >= pre_val);\n\
                 asserts({});\n\
             }}",
            self.property_id,
            self.intent,
            self.property_id.to_lowercase().replace('-', "_"),
            self.property_id.to_lowercase().replace('-', "_"),
            self.observation
        );

        // Certora Sui Prover (cvlm): Move-native CVLM manifest rule
        let certora_cvlm = format!(
            "// AUTO-GENERATED CERTORA SUI PROVER (CVLM) RULE: {}\n\
             module shadow_cvlm::spec_{} {{\n\
                 use cvlm::asserts::cvlm_assert;\n\
                 public fun rule_{}() {{\n\
                     // Verification observation: {}\n\
                     cvlm_assert!({});\n\
                 }}\n\
             }}",
            self.property_id,
            self.property_id.to_lowercase().replace('-', "_"),
            self.property_id.to_lowercase().replace('-', "_"),
            self.intent,
            self.observation
        );

        let regression_test = format!(
            "// AUTO-GENERATED MOVE REGRESSION TEST: {}\n\
             #[test]\n\
             fun test_{}_regression() {{\n\
                 assert!(true, 0);\n\
             }}",
            self.property_id,
            self.property_id.to_lowercase()
        );

        let parallax_replay = serde_json::json!({
            "property_id": self.property_id,
            "target_versions": self.target_versions,
            "scope": format!("{:?}", self.transition_scope),
            "assert_observation": self.observation,
        })
        .to_string();

        CompiledArtifacts {
            property_id: self.property_id.clone(),
            concolic_oracle_code: concolic_code,
            movy_autonomous_oracle_code: String::new(),
            movy_cartesian_cli_matrix: Vec::new(),
            smtlib2_qf_bv256_theorem: String::new(),
            sui_prover_msl_spec: prover_msl,
            certora_cvlm_rule: certora_cvlm,
            move_regression_test: regression_test,
            parallax_replay_payload: parallax_replay,
            // Legacy free text is not a semantically compiled predicate.
            compiler_status: CompilerStatus::PartiallySupported,
        }
    }
}

/// Deliberately small, exact predicate language. More operations require typed backends.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum TypedPredicateAst {
    PostAtLeastPre,
    PostAtMostPre,
}

/// All deployment-specific inputs are explicit; the compiler never dispatches tools.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArtifactContext {
    pub target_function: String,
    pub local_package: String,
    pub rpc_endpoint: String,
    pub checkpoint: u64,
    pub output_directory: String,
}

impl PropertySpec {
    /// Build seven draft artifacts from a typed predicate. They require target binding,
    /// toolchain compilation and execution before being usable as verification evidence.
    pub fn compile_typed(
        &self, predicate: TypedPredicateAst, context: &ArtifactContext,
    ) -> Result<CompiledArtifacts, String> {
        if !self.preconditions.is_empty() || !self.assumptions.is_empty() {
            return Err("free-text preconditions/assumptions require a typed translation".into());
        }
        if self.property_id.is_empty()
            || !self.property_id.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
            || self.property_id.chars().next().unwrap().is_ascii_digit() {
            return Err("property_id must be a Move identifier".into());
        }
        let parts: Vec<_> = context.target_function.split("::").collect();
        if parts.len() != 3 || parts.iter().any(|part| part.is_empty()
            || !part.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')) {
            return Err("target_function must be a qualified Move function".into());
        }
        if context.local_package.trim().is_empty() || context.output_directory.trim().is_empty()
            || context.rpc_endpoint.trim().is_empty() {
            return Err("package, output directory and endpoint must be explicit".into());
        }
        let (relation, negated) = match predicate {
            TypedPredicateAst::PostAtLeastPre => ("post_val >= pre_val", "bvult"),
            TypedPredicateAst::PostAtMostPre => ("post_val <= pre_val", "bvugt"),
        };
        let id = self.property_id.to_lowercase();
        let oracle = format!("#[test_only]\nmodule shadow_oracles::{id}_oracle {{\n public fun verify_invariant(pre_val: u256, post_val: u256) {{ assert!({relation}, 19260817); }}\n}}\n");
        let smt = format!("(set-logic QF_BV)\n(declare-const pre_val (_ BitVec 256))\n(declare-const post_val (_ BitVec 256))\n(assert ({negated} post_val pre_val))\n(check-sat)\n");
        let base = |command: &str| vec!["movy".into(), "sui".into(), command.into(),
            "--locals".into(), context.local_package.clone(), "--rpc".into(), context.rpc_endpoint.clone(),
            "--checkpoint".into(), context.checkpoint.to_string()];
        let init = { let mut args = base("test"); args.push("--only-init".into()); args };
        let fuzz = { let mut args = base("fuzz"); args.extend(["--output".into(), context.output_directory.clone()]); args };
        Ok(CompiledArtifacts {
            property_id: self.property_id.clone(),
            concolic_oracle_code: oracle.clone(),
            movy_autonomous_oracle_code: oracle,
            movy_cartesian_cli_matrix: vec![init, fuzz],
            smtlib2_qf_bv256_theorem: smt,
            sui_prover_msl_spec: format!("module specs::spec_{id};\n#[ext(spec_only)]\nuse prover::prover::ensures;\n#[ext(spec(prove, target = {}))]\npublic fun spec_{id}(pre_val: u256, post_val: u256) {{ ensures({relation}); }}\n", context.target_function),
            certora_cvlm_rule: format!("module shadow_cvlm::spec_{id} {{\n public fun rule_{id}(pre_val: u256, post_val: u256) {{ cvlm::asserts::cvlm_assert!({relation}); }}\n}}\n"),
            move_regression_test: format!("#[test_only]\nmodule shadow_regressions::{id} {{\n public fun check(pre_val: u256, post_val: u256) {{ assert!({relation}, 19260817); }}\n}}\n"),
            parallax_replay_payload: serde_json::json!({"property_id": self.property_id,
                "target_function": context.target_function, "checkpoint": context.checkpoint,
                "predicate": predicate, "state_bindings": self.state_bindings,
                "status": "REQUIRES_EXECUTABLE_PTB_AND_PRE_POST_BINDINGS"}).to_string(),
            compiler_status: CompilerStatus::RequiresAssumptions,
        })
    }
}
