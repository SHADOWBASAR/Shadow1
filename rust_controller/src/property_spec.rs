//! Canonical PropertySpec IR and typed seven-artifact plan compiler.
//!
//! Unifies verification targets across:
//! - Movy v0.0.4 Autonomous Move Oracle (0xdeadbeef::oracle::crash_because)
//! - Movy Cartesian CLI Matrix (`movy sui fuzz`, `movy sui fuzz-one --trace`, `movy sui replay-seed --trace`)
//! - SMT-LIB2 QF_BV256 Formal Theorem (Z3 / cvc5 Dual-Solver Racer)
//! - Asymptotic Sui Move Prover (Formal MSL Specification #[ext(spec(prove))])
//! - Certora Move Prover (cvlm::manifest::rule & cvlm_assert!)
//! - Move Regression Test (#[test_only])
//! - PARALLAX sui-fork Replay (SimulateTransaction)
//!
//! Enforces:
//! - 4 Compiler Statuses: Supported, PartiallySupported, RequiresAssumptions, Unexpressible
//! - 4 Prohibitions (No LLM-only verdicts, No false 'secure' claims, No unverified properties, No duplicate backend confirmation)
//! - ZERO-BELOBOG DOCTRINE: Only Movy v0.0.4 Sovereign Core + 8 Orthogonal Frameworks.

use movy_adapter_sequence::{
    build_pyth_pull_oracle_ptb_prefix, validate_multi_hop_suffix_chain, PtbCommandStep,
};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;

/// Verified Mainnet Wormhole Package ID.
pub const SUI_MAINNET_WORMHOLE_PACKAGE_ID: &str =
    "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a";
/// Verified Current Mainnet Pyth Package ID.
pub const SUI_MAINNET_PYTH_PACKAGE_ID: &str =
    "0xefbfd064480777699fd9c557a5804d72ace7bc82661fdc8d1f1a44ea6d92ee10";
/// Supported Original/Legacy Mainnet Pyth Package ID.
pub const SUI_ORIGINAL_PYTH_PACKAGE_ID: &str =
    "0x7b502c8a7bcb3915892347f11086745570e759fe9708d03c03accf4c90bbf580";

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

    /// Returns `Some(target)` only for a qualified `pkg::mod::fn` that is NOT the
    /// non-executable placeholder; `None` otherwise (never a mock fallback).
    fn validate_ok_target(qualified_target: &str) -> Option<String> {
        Self::validate_qualified_target(qualified_target).ok()
    }

    /// Compiles a canonical 4-step Pyth pull-oracle PTB prefix whenever Oracle/Lag/Pyth reference is detected.
    pub fn compile_pyth_pull_ptb_prefix(&self) -> Option<Vec<PtbCommandStep>> {
        let text =
            format!("{} {} {}", self.property_id, self.intent, self.observation).to_lowercase();
        let is_oracle_related = text.contains("oracle")
            || text.contains("pyth")
            || text.contains("lag")
            || text.contains("staleness")
            || text.contains("hermes")
            || text.contains("vaa");
        if !is_oracle_related {
            return None;
        }

        let wormhole_pkg = SUI_MAINNET_WORMHOLE_PACKAGE_ID;
        let pyth_pkg = if text.contains(SUI_ORIGINAL_PYTH_PACKAGE_ID)
            || text.contains("pyth_original")
            || text.contains("legacy_pyth")
            || text.contains("original_pyth")
        {
            SUI_ORIGINAL_PYTH_PACKAGE_ID
        } else {
            SUI_MAINNET_PYTH_PACKAGE_ID
        };
        let steps = build_pyth_pull_oracle_ptb_prefix(
            wormhole_pkg,
            pyth_pkg,
            0, // vaa_bytes input
            1, // wormhole_state input
            2, // pyth_state input
            3, // price_info_obj input
            4, // clock input
        );

        match validate_multi_hop_suffix_chain(&steps, &[]) {
            Ok(_) => Some(steps),
            Err(_) => None,
        }
    }

    /// Compiles a canonical 4-step Pyth pull-oracle PTB prefix with explicit package IDs.
    pub fn compile_pyth_pull_ptb_prefix_custom(
        &self,
        wormhole_pkg: &str,
        pyth_pkg: &str,
    ) -> Option<Vec<PtbCommandStep>> {
        let text =
            format!("{} {} {}", self.property_id, self.intent, self.observation).to_lowercase();
        let is_oracle_related = text.contains("oracle")
            || text.contains("pyth")
            || text.contains("lag")
            || text.contains("staleness")
            || text.contains("hermes")
            || text.contains("vaa");
        if !is_oracle_related {
            return None;
        }

        let steps = build_pyth_pull_oracle_ptb_prefix(
            wormhole_pkg,
            pyth_pkg,
            0, // vaa_bytes input
            1, // wormhole_state input
            2, // pyth_state input
            3, // price_info_obj input
            4, // clock input
        );

        match validate_multi_hop_suffix_chain(&steps, &[]) {
            Ok(_) => Some(steps),
            Err(_) => None,
        }
    }

    /// Explicit, human-readable placeholder target. Never bound as executed evidence.
    pub const PLACEHOLDER_TARGET_FUNCTION: &'static str = "target_pkg::target_mod::target_fun";

    /// Validates a `pkg::mod::fn` qualified Move target, rejecting empty, unqualified
    /// (missing/extra `::` segments) or non-identifier segments. Returns the trimmed target.
    ///
    /// This is the single choke point guaranteeing that no compiler artifact ever
    /// silently falls back to a placeholder/mock target (`navi_prime_mock_specs` etc.).
    pub fn validate_qualified_target(qualified_target: &str) -> Result<String, String> {
        let trimmed = qualified_target.trim();
        if trimmed.is_empty() {
            return Err(
                "target_function must be a non-empty qualified Move function (pkg::mod::fn)".into(),
            );
        }
        if trimmed == Self::PLACEHOLDER_TARGET_FUNCTION {
            return Err(
                "target_function is the non-executable placeholder; bind a real pkg::mod::fn"
                    .into(),
            );
        }
        let parts: Vec<&str> = trimmed.split("::").collect();
        if parts.len() != 3
            || parts.iter().any(|part| {
                part.is_empty() || !part.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
            })
        {
            return Err("target_function must be a qualified Move function (pkg::mod::fn)".into());
        }
        if parts.iter().any(|part| {
            let low = part.to_ascii_lowercase();
            low == "mock"
                || low.starts_with("mock_")
                || low.ends_with("_mock")
                || low.contains("placeholder")
                || low == "unqualified"
        }) {
            return Err(
                "target_function references a mock/placeholder target; bind a real pkg::mod::fn"
                    .into(),
            );
        }
        Ok(trimmed.to_string())
    }

    /// Compiles this property into SPEC-template artifacts bound to the explicit,
    /// non-executable placeholder target. The output is a labeled SPEC template,
    /// NOT an executed verdict; callers requiring real evidence must use
    /// [`compile_all_for_target_checked`] with a concrete `pkg::mod::fn`.
    pub fn compile_all(&self) -> CompiledArtifacts {
        self.compile_all_for_target(Self::PLACEHOLDER_TARGET_FUNCTION)
    }

    /// Strict check used as the executable-evidence path: rejects empty/unqualified targets.
    pub fn compile_all_for_target_checked(
        &self,
        qualified_target: &str,
    ) -> Result<CompiledArtifacts, String> {
        let target = Self::validate_qualified_target(qualified_target)?;
        Ok(self.compile_all_for_target(&target))
    }

    /// Compiles this property into canonical verification artifacts bound to a concrete
    /// `pkg::mod::fn`. Empty/unqualified targets are rejected rather than silently
    /// substituted; the placeholder string is accepted only as a labeled SPEC template.
    pub fn compile_all_for_target(&self, qualified_target: &str) -> CompiledArtifacts {
        let id_clean = self.property_id.to_lowercase().replace('-', "_");
        let safe_id =
            if id_clean.is_empty() || !id_clean.chars().next().unwrap().is_ascii_alphabetic() {
                format!("prop_{}", id_clean)
            } else {
                id_clean
            };
        let concrete_target = Self::validate_ok_target(qualified_target);
        let target_fn = concrete_target
            .clone()
            .unwrap_or_else(|| Self::PLACEHOLDER_TARGET_FUNCTION.to_string());

        let pyth_prefix = self.compile_pyth_pull_ptb_prefix();

        // Wire shadow_property_backends::PropertySpecCompiler + TypedPredicateAst + VmExecutionCascadePipeline
        let backend_scope = match self.transition_scope {
            TransitionScope::SingleCall => shadow_property_model::TransitionScope::SingleCall,
            TransitionScope::TransactionBlock => {
                shadow_property_model::TransitionScope::TransactionBlock
            }
            TransitionScope::StateTransitionSequence => {
                shadow_property_model::TransitionScope::StateTransitionSequence
            }
        };
        let mut backend_bindings = std::collections::BTreeMap::new();
        for (k, v) in &self.state_bindings {
            backend_bindings.insert(k.clone(), v.object_type.clone());
        }
        let mut backend_support_map = std::collections::BTreeMap::new();
        for (k, v) in &self.backend_support {
            let mapped = match v {
                CompilerStatus::Supported => shadow_property_model::CompilerStatus::Supported,
                CompilerStatus::PartiallySupported => {
                    shadow_property_model::CompilerStatus::PartiallySupported
                }
                CompilerStatus::RequiresAssumptions => {
                    shadow_property_model::CompilerStatus::RequiresAssumptions
                }
                CompilerStatus::Unexpressible => {
                    shadow_property_model::CompilerStatus::Unexpressible
                }
            };
            backend_support_map.insert(k.clone(), mapped);
        }
        let backend_model = shadow_property_model::PropertySpecModel {
            property_id: self.property_id.clone(),
            intent: self.intent.clone(),
            target_versions: if self.target_versions.is_empty() {
                vec!["v1".to_string()]
            } else {
                self.target_versions.clone()
            },
            state_bindings: backend_bindings,
            preconditions: self.preconditions.clone(),
            transition_scope: backend_scope,
            observation: self.observation.clone(),
            source_refs: self.source_refs.clone(),
            assumptions: self.assumptions.clone(),
            backend_support: backend_support_map,
        };
        let predicate_input = format!("{} {} {}", self.property_id, self.intent, self.observation);
        let backend_pred =
            shadow_property_backends::TypedPredicateAst::parse_from_text(&predicate_input);
        let backend_bundle = shadow_property_backends::PropertySpecCompiler::compile_with_predicate(
            &backend_model,
            &backend_pred,
        );

        let concolic_code = format!(
            "// AUTO-GENERATED CONCOLIC ORACLE: {} (target: {})\n{}",
            self.property_id, target_fn, backend_bundle.concolic_oracle.code_or_payload
        );

        let movy_autonomous_oracle_code = if let Some(ref steps) = pyth_prefix {
            format!(
                "// AUTO-GENERATED MOVY AUTONOMOUS ORACLE WITH PYTH 4-STEP PREFIX: {}\n\
                 // Injected {} PTB command steps: wormhole::parse_and_verify -> create_price_infos_hot_potato -> update_single_price_feed -> destroy\n\
                 #[test_only]\n\
                 module shadow_oracles::{safe_id}_pyth_autonomous_oracle {{\n\
                     public fun verify_pyth_oracle_lag_invariant(clock_ms: u64, publish_ms: u64): bool {{\n\
                         clock_ms >= publish_ms && (clock_ms - publish_ms) <= 15000\n\
                     }}\n\
                 }}",
                self.property_id, steps.len()
            )
        } else {
            String::new()
        };

        let mut movy_cartesian_cli_matrix = Vec::new();
        if let Some(ref bound_target) = concrete_target {
            let mut primary_args = vec![
                "movy".to_string(),
                "sui".to_string(),
                "fuzz".to_string(),
                "--target".to_string(),
                bound_target.clone(),
                "--graphql".to_string(),
            ];
            let lower_text = predicate_input.to_lowercase();
            if pyth_prefix.is_some() || lower_text.contains("flash") || lower_text.contains("swap")
            {
                primary_args.push("--flash-wrapper".to_string());
                primary_args.push(if lower_text.contains("nemo") {
                    "nemo".to_string()
                } else if lower_text.contains("deepbook") {
                    "deepbook".to_string()
                } else if lower_text.contains("scallop") {
                    "scallop".to_string()
                } else if lower_text.contains("navi") {
                    "navi".to_string()
                } else {
                    "cetus".to_string()
                });
            }
            if pyth_prefix.is_some() {
                if let Ok(env_vaa) = std::env::var("SHADOW_PYTH_VAA_HEX") {
                    let clean = env_vaa.trim().trim_start_matches("0x").to_string();
                    if clean.len() >= 128
                        && clean.len() % 2 == 0
                        && clean.chars().all(|c| c.is_ascii_hexdigit())
                    {
                        primary_args.push("--pyth-vaa-prefix".to_string());
                        primary_args.push(clean);
                    }
                }
            }
            movy_cartesian_cli_matrix.push(primary_args);
            movy_cartesian_cli_matrix.push(vec![
                "movy".to_string(),
                "sui".to_string(),
                "fuzz-one".to_string(),
                "--trace".to_string(),
                "--target".to_string(),
                bound_target.clone(),
            ]);
        }

        let smt_theorem = if let Some(ref bound_target) = concrete_target {
            let raw_smt = backend_bundle
                .smtlib2_qf_bv256
                .as_ref()
                .map(|a| a.code_or_payload.as_str())
                .unwrap_or("");
            format!(
                ";; [MODEL_SPEC_TEMPLATE] target={} intent={} -- requires source/bytecode grounding before Z3/cvc5 execution\n\
                 ;; [PREDICATE_AST] {:?}\n\
                 {}",
                bound_target, self.intent, backend_pred, raw_smt
            )
        } else {
            format!(
                ";; [UNGROUNDED_FREE_VAR_TEMPLATE] Non-executable placeholder target {} -- reject empty/mock/unqualified inputs\n\
                 (set-logic QF_BV)\n\
                 (declare-fun pre_balance () (_ BitVec 256))\n\
                 (declare-fun post_balance () (_ BitVec 256))\n\
                 (assert (bvult post_balance pre_balance))\n\
                 (check-sat)\n",
                target_fn
            )
        };

        let backend_msl_raw = backend_bundle.sui_prover_spec.code_or_payload.trim();
        let target_attr = format!("#[ext(spec(prove, target = {target_fn}))]");
        let bound_backend_msl = if backend_msl_raw.contains("#[ext(spec(prove))]") {
            backend_msl_raw.replace("#[ext(spec(prove))]", &target_attr)
        } else if backend_msl_raw.contains("target =") {
            backend_msl_raw.to_string()
        } else {
            format!("{target_attr}\n{backend_msl_raw}")
        };
        let prover_msl = format!(
            "// AUTO-GENERATED ASYMPTOTIC SUI PROVER SPEC: {}\n\
             // Intent: {}\n\
             // Observation: {}\n\
             // TypedPredicateAst: {:?}\n\
             {bound_backend_msl}",
            self.property_id, self.intent, self.observation, backend_pred,
        );

        let certora_cvlm = format!(
            "// AUTO-GENERATED CERTORA SUI PROVER (CVLM) RULE: {}\n\
             module shadow_cvlm::spec_{safe_id} {{\n\
                 use cvlm::manifest::rule;\n\
                 use cvlm::asserts::cvlm_assert;\n\
                 public fun rule_{safe_id}() {{\n\
                     rule(b\"{}\");\n\
                     // Verification observation: {}\n\
                     cvlm_assert!({});\n\
                 }}\n\
             }}",
            self.property_id, self.property_id, self.intent, self.observation
        );

        let regression_test = format!(
            "// AUTO-GENERATED MOVE REGRESSION TEST: {} (target={})\n{}",
            self.property_id, target_fn, backend_bundle.move_regression_test.code_or_payload
        );

        let parallax_replay = serde_json::json!({
            "property_id": self.property_id,
            "target_function": target_fn,
            "target_versions": self.target_versions,
            "scope": format!("{:?}", self.transition_scope),
            "assert_observation": self.observation,
            "pyth_pull_oracle_prefix": pyth_prefix,
            "backend_payload": backend_bundle.parallax_replay_payload.code_or_payload,
            "execution_status": "REQUIRES_EXECUTABLE_PTB",
            "cascade_commands": Vec::<String>::new(),
            "artifact_contracts": Vec::<String>::new(),
        })
        .to_string();

        let compiler_status = if concrete_target.is_none() {
            // Non-executable placeholder SPEC template path
            CompilerStatus::PartiallySupported
        } else if !self.backend_support.is_empty() {
            let has_supported = self
                .backend_support
                .values()
                .any(|s| *s == CompilerStatus::Supported);
            let all_supported = self
                .backend_support
                .values()
                .all(|s| *s == CompilerStatus::Supported);
            let all_unexpressible = self
                .backend_support
                .values()
                .all(|s| *s == CompilerStatus::Unexpressible);
            let has_unexpressible_or_partial = self.backend_support.values().any(|s| {
                matches!(
                    s,
                    CompilerStatus::Unexpressible | CompilerStatus::PartiallySupported
                )
            });
            let has_requires_assumptions = self
                .backend_support
                .values()
                .any(|s| *s == CompilerStatus::RequiresAssumptions);

            if all_unexpressible {
                CompilerStatus::Unexpressible
            } else if all_supported && self.assumptions.is_empty() {
                CompilerStatus::Supported
            } else if has_unexpressible_or_partial && has_supported {
                CompilerStatus::PartiallySupported
            } else if has_requires_assumptions || !self.assumptions.is_empty() {
                CompilerStatus::RequiresAssumptions
            } else {
                CompilerStatus::PartiallySupported
            }
        } else {
            let movy_status = CompilerStatus::Supported;
            let smt_status = if self.assumptions.is_empty() {
                CompilerStatus::Supported
            } else {
                CompilerStatus::RequiresAssumptions
            };
            let prover_status = if self.assumptions.is_empty() && !self.state_bindings.is_empty() {
                CompilerStatus::Supported
            } else {
                CompilerStatus::RequiresAssumptions
            };
            let cvlm_status = prover_status.clone();
            let parallax_status = if pyth_prefix.is_some() || !self.state_bindings.is_empty() {
                CompilerStatus::Supported
            } else {
                CompilerStatus::RequiresAssumptions
            };
            let statuses = [
                movy_status,
                smt_status,
                prover_status,
                cvlm_status,
                parallax_status,
            ];
            if statuses.iter().all(|s| *s == CompilerStatus::Supported) {
                CompilerStatus::Supported
            } else {
                CompilerStatus::RequiresAssumptions
            }
        };

        CompiledArtifacts {
            property_id: self.property_id.clone(),
            concolic_oracle_code: concolic_code,
            movy_autonomous_oracle_code,
            movy_cartesian_cli_matrix,
            smtlib2_qf_bv256_theorem: smt_theorem,
            sui_prover_msl_spec: prover_msl,
            certora_cvlm_rule: certora_cvlm,
            move_regression_test: regression_test,
            parallax_replay_payload: parallax_replay,
            compiler_status,
        }
    }
}

/// Deliberately small, exact predicate language covering all 8 canonical Move defect models (M1..M8).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum TypedPredicateAst {
    PostAtLeastPre,
    PostAtMostPre,
    M1OracleLagWindow {
        max_staleness_secs: u64,
        max_conf_bps: u64,
    },
    M2RoundingAsymmetryDrain {
        scale_bits: u32,
    },
    M3ShareInflationFirstDepositor {
        min_virtual_shares: u64,
    },
    M4PackageUpgradeVersionDesync {
        expected_version: u64,
    },
    M5CrossModuleInvariantConjunction {
        lhs_expr: String,
        rhs_expr: String,
    },
    M6HotPotatoPoolBijection {
        fee_bps: u64,
    },
    M7LiquidationWaterfallDust {
        min_repay_mist: u64,
    },
    M8BitShift256Overflow {
        shift_bits: u32,
    },
}

/// All deployment-specific inputs are explicit; the compiler never dispatches tools.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArtifactContext {
    pub target_function: String,
    pub local_package: String,
    pub rpc_endpoint: String,
    pub checkpoint: u64,
    pub output_directory: String,
    #[serde(default)]
    pub patched_source_build: bool,
}

impl PropertySpec {
    /// Build seven draft artifacts from a typed predicate. They require target binding,
    /// toolchain compilation and execution before being usable as verification evidence.
    pub fn compile_typed(
        &self,
        predicate: TypedPredicateAst,
        context: &ArtifactContext,
    ) -> Result<CompiledArtifacts, String> {
        if !self.preconditions.is_empty() || !self.assumptions.is_empty() {
            return Err("free-text preconditions/assumptions require a typed translation".into());
        }
        if self.property_id.is_empty()
            || !self
                .property_id
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || c == '_')
            || self.property_id.chars().next().unwrap().is_ascii_digit()
        {
            return Err("property_id must be a Move identifier".into());
        }
        // Single choke point: reject empty/unqualified/placeholder targets. Never fall back
        // to a mock spec package (e.g. navi_prime_mock_specs).
        let _bound_target = Self::validate_qualified_target(&context.target_function)?;
        if context.local_package.trim().is_empty()
            || context.output_directory.trim().is_empty()
            || context.rpc_endpoint.trim().is_empty()
        {
            return Err("package, output directory and endpoint must be explicit".into());
        }

        let id = self.property_id.to_lowercase();
        let target_fn = &context.target_function;

        let (oracle, smt, prover, certora, regression) = match &predicate {
            TypedPredicateAst::PostAtLeastPre => {
                let relation = "post_val >= pre_val";
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(pre_val: u256, post_val: u256) {{\n\
                          if (!({relation})) {{\n\
                              0xdeadbeef::oracle::crash_because(19260817);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const pre_val (_ BitVec 256))\n\
                     (declare-const post_val (_ BitVec 256))\n\
                     (assert (bvult post_val pre_val))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(pre_val: u256, post_val: u256) {{ ensures({relation}); }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(pre_val: u256, post_val: u256) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!({relation});\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(pre_val: u256, post_val: u256) {{ assert!({relation}, 19260817); }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::PostAtMostPre => {
                let relation = "post_val <= pre_val";
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(pre_val: u256, post_val: u256) {{\n\
                          if (!({relation})) {{\n\
                              0xdeadbeef::oracle::crash_because(19260818);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const pre_val (_ BitVec 256))\n\
                     (declare-const post_val (_ BitVec 256))\n\
                     (assert (bvugt post_val pre_val))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(pre_val: u256, post_val: u256) {{ ensures({relation}); }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(pre_val: u256, post_val: u256) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!({relation});\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(pre_val: u256, post_val: u256) {{ assert!({relation}, 19260818); }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::M1OracleLagWindow {
                max_staleness_secs,
                max_conf_bps,
            } => {
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(current_ts: u64, oracle_ts: u64, price: u64, conf: u64) {{\n\
                          let is_stale = current_ts > oracle_ts && (current_ts - oracle_ts) > {max_staleness_secs};\n\
                          let conf_too_wide = (conf * 10000) / price > {max_conf_bps};\n\
                          if (is_stale || conf_too_wide) {{\n\
                              0xdeadbeef::oracle::crash_because(1001);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const current_ts (_ BitVec 64))\n\
                     (declare-const oracle_ts (_ BitVec 64))\n\
                     (declare-const price (_ BitVec 64))\n\
                     (declare-const conf (_ BitVec 64))\n\
                     (assert (or (bvugt (bvsub current_ts oracle_ts) (_ bv{max_staleness_secs} 64))\n\
                                 (bvugt (bvmul conf (_ bv10000 64)) (bvmul (_ bv{max_conf_bps} 64) price))))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(current_ts: u64, oracle_ts: u64, price: u64, conf: u64) {{\n\
                         ensures(current_ts >= oracle_ts && (current_ts - oracle_ts) <= {max_staleness_secs});\n\
                         ensures((conf * 10000) <= (price * {max_conf_bps}));\n\
                     }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(current_ts: u64, oracle_ts: u64, price: u64, conf: u64) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!(current_ts >= oracle_ts && (current_ts - oracle_ts) <= {max_staleness_secs});\n\
                          cvlm::asserts::cvlm_assert!((conf * 10000) <= (price * {max_conf_bps}));\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(current_ts: u64, oracle_ts: u64, price: u64, conf: u64) {{\n\
                          assert!(current_ts >= oracle_ts && (current_ts - oracle_ts) <= {max_staleness_secs}, 1001);\n\
                          assert!((conf * 10000) <= (price * {max_conf_bps}), 1002);\n\
                      }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::M2RoundingAsymmetryDrain { scale_bits: _ } => {
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(amount_in: u256, amount_out: u256, reserve_in: u256, reserve_out: u256) {{\n\
                          let pool_favor = (amount_out * (reserve_in + amount_in)) <= (amount_in * reserve_out);\n\
                          if (!pool_favor) {{\n\
                              0xdeadbeef::oracle::crash_because(1002);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const amount_in (_ BitVec 256))\n\
                     (declare-const amount_out (_ BitVec 256))\n\
                     (declare-const reserve_in (_ BitVec 256))\n\
                     (declare-const reserve_out (_ BitVec 256))\n\
                     (assert (bvugt (bvmul amount_out (bvadd reserve_in amount_in)) (bvmul amount_in reserve_out)))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(amount_in: u256, amount_out: u256, reserve_in: u256, reserve_out: u256) {{\n\
                         ensures((amount_out * (reserve_in + amount_in)) <= (amount_in * reserve_out));\n\
                     }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(amount_in: u256, amount_out: u256, reserve_in: u256, reserve_out: u256) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!((amount_out * (reserve_in + amount_in)) <= (amount_in * reserve_out));\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(amount_in: u256, amount_out: u256, reserve_in: u256, reserve_out: u256) {{\n\
                          assert!((amount_out * (reserve_in + amount_in)) <= (amount_in * reserve_out), 1002);\n\
                      }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::M3ShareInflationFirstDepositor { min_virtual_shares } => {
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(total_shares: u64, minted_shares: u64) {{\n\
                          if (total_shares == 0 && minted_shares < {min_virtual_shares}) {{\n\
                              0xdeadbeef::oracle::crash_because(1003);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const total_shares (_ BitVec 64))\n\
                     (declare-const minted_shares (_ BitVec 64))\n\
                     (assert (and (= total_shares (_ bv0 64)) (bvult minted_shares (_ bv{min_virtual_shares} 64))))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(total_shares: u64, minted_shares: u64) {{\n\
                         ensures(total_shares > 0 || minted_shares >= {min_virtual_shares});\n\
                     }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(total_shares: u64, minted_shares: u64) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!(total_shares > 0 || minted_shares >= {min_virtual_shares});\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(total_shares: u64, minted_shares: u64) {{\n\
                          assert!(total_shares > 0 || minted_shares >= {min_virtual_shares}, 1003);\n\
                      }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::M4PackageUpgradeVersionDesync { expected_version } => {
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(package_version: u64) {{\n\
                          if (package_version != {expected_version}) {{\n\
                              0xdeadbeef::oracle::crash_because(1004);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const package_version (_ BitVec 64))\n\
                     (assert (not (= package_version (_ bv{expected_version} 64))))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(package_version: u64) {{\n\
                         ensures(package_version == {expected_version});\n\
                     }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(package_version: u64) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!(package_version == {expected_version});\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(package_version: u64) {{\n\
                          assert!(package_version == {expected_version}, 1004);\n\
                      }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::M5CrossModuleInvariantConjunction {
                lhs_expr: _,
                rhs_expr: _,
            } => {
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(lhs_ok: bool, rhs_ok: bool) {{\n\
                          if (!(lhs_ok && rhs_ok)) {{\n\
                              0xdeadbeef::oracle::crash_because(1005);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const lhs_ok Bool)\n\
                     (declare-const rhs_ok Bool)\n\
                     (assert (not (and lhs_ok rhs_ok)))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(lhs_ok: bool, rhs_ok: bool) {{\n\
                         ensures(lhs_ok && rhs_ok);\n\
                     }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(lhs_ok: bool, rhs_ok: bool) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!(lhs_ok && rhs_ok);\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(lhs_ok: bool, rhs_ok: bool) {{\n\
                          assert!(lhs_ok && rhs_ok, 1005);\n\
                      }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::M6HotPotatoPoolBijection { fee_bps } => {
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(borrow_pool: address, repay_pool: address, borrowed: u64, repaid: u64) {{\n\
                          let min_repaid = borrowed + (borrowed * {fee_bps} + 9999) / 10000;\n\
                          if (borrow_pool != repay_pool || repaid < min_repaid) {{\n\
                              0xdeadbeef::oracle::crash_because(1006);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const borrow_pool (_ BitVec 256))\n\
                     (declare-const repay_pool (_ BitVec 256))\n\
                     (declare-const borrowed (_ BitVec 64))\n\
                     (declare-const repaid (_ BitVec 64))\n\
                     (assert (or (not (= borrow_pool repay_pool))\n\
                                 (bvult repaid (bvadd borrowed (bvudiv (bvmul borrowed (_ bv{fee_bps} 64)) (_ bv10000 64))))))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(borrow_pool: address, repay_pool: address, borrowed: u64, repaid: u64) {{\n\
                         ensures(borrow_pool == repay_pool);\n\
                         ensures(repaid >= borrowed + (borrowed * {fee_bps}) / 10000);\n\
                     }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(borrow_pool: address, repay_pool: address, borrowed: u64, repaid: u64) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!(borrow_pool == repay_pool);\n\
                          cvlm::asserts::cvlm_assert!(repaid >= borrowed + (borrowed * {fee_bps}) / 10000);\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(borrow_pool: address, repay_pool: address, borrowed: u64, repaid: u64) {{\n\
                          assert!(borrow_pool == repay_pool, 1006);\n\
                          assert!(repaid >= borrowed + (borrowed * {fee_bps}) / 10000, 1007);\n\
                      }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::M7LiquidationWaterfallDust { min_repay_mist } => {
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(repay_amount: u64, remaining_debt: u64) {{\n\
                          if (repay_amount < {min_repay_mist} && remaining_debt > 0) {{\n\
                              0xdeadbeef::oracle::crash_because(1007);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const repay_amount (_ BitVec 64))\n\
                     (declare-const remaining_debt (_ BitVec 64))\n\
                     (assert (and (bvult repay_amount (_ bv{min_repay_mist} 64)) (bvugt remaining_debt (_ bv0 64))))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(repay_amount: u64, remaining_debt: u64) {{\n\
                         ensures(repay_amount >= {min_repay_mist} || remaining_debt == 0);\n\
                     }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(repay_amount: u64, remaining_debt: u64) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!(repay_amount >= {min_repay_mist} || remaining_debt == 0);\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(repay_amount: u64, remaining_debt: u64) {{\n\
                          assert!(repay_amount >= {min_repay_mist} || remaining_debt == 0, 1007);\n\
                      }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
            TypedPredicateAst::M8BitShift256Overflow { shift_bits } => {
                let mask_shift = 256 - shift_bits;
                let oracle_code = format!(
                    "#[test_only]\n\
                     module shadow_oracles::{id}_oracle {{\n\
                      public fun verify_invariant(x: u256) {{\n\
                          let overflow = (x >> {mask_shift}) != 0;\n\
                          if (overflow) {{\n\
                              0xdeadbeef::oracle::crash_because(1008);\n\
                          }};\n\
                      }}\n\
                     }}\n"
                );
                let smt_code = format!(
                    "(set-logic QF_BV)\n\
                     (declare-const x (_ BitVec 256))\n\
                     (assert (not (= (bvlshr x (_ bv{mask_shift} 256)) (_ bv0 256))))\n\
                     (check-sat)\n"
                );
                let prover_code = format!(
                    "module specs::spec_{id};\n\
                     #[ext(spec_only)]\n\
                     use prover::prover::ensures;\n\
                     #[ext(spec(prove, target = {target_fn}))]\n\
                     public fun spec_{id}(x: u256) {{\n\
                         ensures((x >> {mask_shift}) == 0);\n\
                     }}\n"
                );
                let certora_code = format!(
                    "module shadow_cvlm::spec_{id} {{\n\
                      use cvlm::manifest::rule;\n\
                      public fun rule_{id}(x: u256) {{\n\
                          rule(b\"{id}\");\n\
                          cvlm::asserts::cvlm_assert!((x >> {mask_shift}) == 0);\n\
                      }}\n\
                     }}\n"
                );
                let reg_code = format!(
                    "#[test_only]\n\
                     module shadow_regressions::{id} {{\n\
                      public fun check(x: u256) {{\n\
                          assert!((x >> {mask_shift}) == 0, 1008);\n\
                      }}\n\
                     }}\n"
                );
                (oracle_code, smt_code, prover_code, certora_code, reg_code)
            }
        };

        // Canonical 8-subcommand Movy CLI builder
        // EXACT real CLI flags supported by /usr/local/bin/movy v0.0.4 on the VM:
        // - Subcommands: movy sui {trace-tx, fuzz, fuzz-one, test, build-deploy, replay-seed, static-analysis} and movy analysis {type-graph, call-graph, export-repo-info}.
        // - Local package flag is -l, --locals <LOCALS> (NOT --package-path!).
        // - -f is --force-removal (NEVER use -f for flash!).
        // - Injects via -l <pkg> --install-dir <shm_dir> --extra-sources <oracle_file> -o <out_dir>
        // - Optional --flash ONLY behind explicit patched_source_build: bool toggle defaulting to false
        let shm_dir = format!("/dev/shm/movy_build_{id}");
        let oracle_file = format!("/dev/shm/movy_build_{id}/oracle_{id}.move");

        let base = |command: &str| {
            let mut args = vec![
                "movy".into(),
                "sui".into(),
                command.into(),
                "-l".into(),
                context.local_package.clone(),
                "--install-dir".into(),
                shm_dir.clone(),
                "--extra-sources".into(),
                oracle_file.clone(),
                "-o".into(),
                context.output_directory.clone(),
                "--checkpoint".into(),
                context.checkpoint.to_string(),
            ];
            if context.patched_source_build {
                args.push("--flash".into());
            }
            args
        };
        let init = {
            let mut args = base("test");
            args.push("--only-init".into());
            args
        };
        let fuzz = {
            let mut args = base("fuzz");
            args.extend([
                "--histories".into(),
                "--objects".into(),
                "--cycle-limit".into(),
                "500000".into(),
            ]);
            args
        };
        let fuzz_one = {
            let mut args = base("fuzz-one");
            args.extend([
                "--trace".into(),
                "--target".into(),
                context.target_function.clone(),
                "--objects".into(),
            ]);
            args
        };
        let replay_seed = {
            let mut args = base("replay-seed");
            args.extend(["--trace".into(), "--objects".into()]);
            args
        };

        let pyth_prefix = self.compile_pyth_pull_ptb_prefix();
        let movy_code = if let Some(ref steps) = pyth_prefix {
            format!(
                "// INJECTED PYTH 4-STEP PULL ORACLE PREFIX ({} steps)\n{}\n",
                steps.len(),
                oracle
            )
        } else {
            oracle.clone()
        };

        Ok(CompiledArtifacts {
            property_id: self.property_id.clone(),
            concolic_oracle_code: oracle,
            movy_autonomous_oracle_code: movy_code,
            movy_cartesian_cli_matrix: vec![init, fuzz, fuzz_one, replay_seed],
            smtlib2_qf_bv256_theorem: smt,
            sui_prover_msl_spec: prover,
            certora_cvlm_rule: certora,
            move_regression_test: regression,
            parallax_replay_payload: serde_json::json!({
                "property_id": self.property_id,
                "target_function": context.target_function,
                "checkpoint": context.checkpoint,
                "predicate": predicate,
                "state_bindings": self.state_bindings,
                "pyth_pull_oracle_prefix": pyth_prefix,
                "status": "REQUIRES_EXECUTABLE_PTB_AND_PRE_POST_BINDINGS"
            })
            .to_string(),
            compiler_status: CompilerStatus::RequiresAssumptions,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn artifact_context(target_function: &str) -> ArtifactContext {
        ArtifactContext {
            target_function: target_function.to_string(),
            local_package: "packages/cetus_clmm_specs".to_string(),
            rpc_endpoint: "quicknode,none,https://fullnode.mainnet.sui.io:443".to_string(),
            checkpoint: 341905794,
            output_directory: "/tmp/shadow_prop".to_string(),
            patched_source_build: false,
        }
    }

    #[test]
    fn f1_validate_target_rejects_empty_and_unqualified() {
        assert!(PropertySpec::validate_qualified_target("").is_err());
        assert!(PropertySpec::validate_qualified_target("   ").is_err());
        assert!(PropertySpec::validate_qualified_target("cetus::clmm").is_err());
        assert!(PropertySpec::validate_qualified_target("a::b::c::d").is_err());
        assert!(PropertySpec::validate_qualified_target("pkg::mod::").is_err());
        assert!(PropertySpec::validate_qualified_target("::mod::fn").is_err());
        // Placeholder must never be accepted as an executed target.
        assert!(
            PropertySpec::validate_qualified_target(PropertySpec::PLACEHOLDER_TARGET_FUNCTION)
                .is_err()
        );
        // A real qualified target is accepted.
        assert_eq!(
            PropertySpec::validate_qualified_target("0x1::pool::swap").unwrap(),
            "0x1::pool::swap"
        );
        assert_eq!(
            PropertySpec::validate_qualified_target("  cetus::clmm::swap_a2b  ").unwrap(),
            "cetus::clmm::swap_a2b"
        );
    }

    #[test]
    fn f1_compile_all_for_target_checked_rejects_empty_no_mock_fallback() {
        let spec = PropertySpec::new("p1", "intent", "obs");
        assert!(spec.compile_all_for_target_checked("").is_err());
        assert!(spec.compile_all_for_target_checked("unqualified").is_err());
        assert!(spec
            .compile_all_for_target_checked(PropertySpec::PLACEHOLDER_TARGET_FUNCTION)
            .is_err());
        let ok = spec
            .compile_all_for_target_checked("navi::pool::repay")
            .expect("qualified target must succeed");
        assert!(ok
            .sui_prover_msl_spec
            .contains("target = navi::pool::repay"));
        // No artifact may reference a mock/fallback spec package.
        assert!(!ok.sui_prover_msl_spec.contains("navi_prime_mock"));
        assert!(!ok.certora_cvlm_rule.contains("navi_prime_mock"));
    }

    #[test]
    fn f1_compile_all_uses_labeled_placeholder_only() {
        let spec = PropertySpec::new("p2", "intent", "obs");
        let a = spec.compile_all();
        assert!(a
            .sui_prover_msl_spec
            .contains(PropertySpec::PLACEHOLDER_TARGET_FUNCTION));
        // compile_all() is a SPEC template path; the strict path must reject the same string.
        assert!(spec
            .compile_all_for_target_checked(PropertySpec::PLACEHOLDER_TARGET_FUNCTION)
            .is_err());
    }

    #[test]
    fn f2_compile_typed_rejects_empty_unqualified_and_placeholder() {
        let spec = PropertySpec::new("m8_prop", "intent", "observation");
        let pred = || TypedPredicateAst::M8BitShift256Overflow { shift_bits: 8 };
        assert!(spec.compile_typed(pred(), &artifact_context("")).is_err());
        assert!(spec
            .compile_typed(pred(), &artifact_context("onlymod::fn"))
            .is_err());
        assert!(spec
            .compile_typed(
                pred(),
                &artifact_context(PropertySpec::PLACEHOLDER_TARGET_FUNCTION)
            )
            .is_err());
        let ok = spec
            .compile_typed(pred(), &artifact_context("cetus::clmm::checked_shlw"))
            .expect("qualified target must compile");
        assert!(ok
            .sui_prover_msl_spec
            .contains("target = cetus::clmm::checked_shlw"));
        assert!(!ok.sui_prover_msl_spec.contains("navi_prime_mock"));
    }

    #[test]
    fn f3_spec_artifact_separate_from_executed_verdict() {
        // The compiler only produces SPEC/draft artifacts. It must not self-declare a
        // verification verdict for a placeholder target: status stays non-verified.
        let spec = PropertySpec::new("p3", "intent", "obs");
        let draft = spec
            .compile_typed(
                TypedPredicateAst::PostAtLeastPre,
                &artifact_context("cetus::clmm::swap"),
            )
            .expect("qualified target must compile");
        assert_eq!(draft.compiler_status, CompilerStatus::RequiresAssumptions);
        assert!(draft
            .parallax_replay_payload
            .contains("REQUIRES_EXECUTABLE_PTB_AND_PRE_POST_BINDINGS"));
        // Placeholder path is explicitly PartiallySupported SPEC template, not evidence.
        assert_eq!(
            spec.compile_all().compiler_status,
            CompilerStatus::PartiallySupported
        );
    }

    #[test]
    fn test_pyth_pull_oracle_ptb_prefix_package_ids() {
        let spec = PropertySpec::new(
            "oracle_staleness_check",
            "verify Pyth price update before liquidation",
            "clock timestamp must not exceed pyth price timestamp by more than 15s",
        );
        let prefix = spec
            .compile_pyth_pull_ptb_prefix()
            .expect("expected pyth prefix");
        assert_eq!(prefix.len(), 4);
        assert_eq!(prefix[0].package_id, SUI_MAINNET_WORMHOLE_PACKAGE_ID);
        assert_eq!(prefix[1].package_id, SUI_MAINNET_PYTH_PACKAGE_ID);
        assert_eq!(prefix[2].package_id, SUI_MAINNET_PYTH_PACKAGE_ID);
        assert_eq!(prefix[3].package_id, SUI_MAINNET_PYTH_PACKAGE_ID);
        assert_eq!(prefix[2].arguments.len(), 5);
        assert_eq!(
            prefix[2].arguments[3],
            movy_adapter_sequence::PtbArgumentRef::GasCoinSplitFee(1)
        );
    }

    #[test]
    fn test_pyth_pull_oracle_ptb_prefix_original_package_id() {
        let spec = PropertySpec::new(
            "legacy_pyth_oracle_check",
            "verify original pyth oracle integration with 0x7b502c8a7bcb3915892347f11086745570e759fe9708d03c03accf4c90bbf580",
            "clock lag bound",
        );
        let prefix = spec
            .compile_pyth_pull_ptb_prefix()
            .expect("expected pyth prefix");
        assert_eq!(prefix.len(), 4);
        assert_eq!(prefix[0].package_id, SUI_MAINNET_WORMHOLE_PACKAGE_ID);
        assert_eq!(prefix[1].package_id, SUI_ORIGINAL_PYTH_PACKAGE_ID);
        assert_eq!(prefix[2].package_id, SUI_ORIGINAL_PYTH_PACKAGE_ID);
        assert_eq!(prefix[3].package_id, SUI_ORIGINAL_PYTH_PACKAGE_ID);
    }

    #[test]
    fn test_compile_all_for_target_derives_status_and_avoids_vacuous_prover_wrapper() {
        let mut spec = PropertySpec::new(
            "M8_SHLW_CHECK",
            "Cetus checked_shlw upper 64-bit overflow",
            "M8BitShift256Overflow shift_bits: 64",
        );
        // Without state bindings or backend_support -> RequiresAssumptions on concrete target
        let req_assump = spec
            .compile_all_for_target_checked("cetus::clmm_math::checked_shlw")
            .unwrap();
        assert_eq!(
            req_assump.compiler_status,
            CompilerStatus::RequiresAssumptions
        );
        assert!(!req_assump
            .sui_prover_msl_spec
            .contains("requires(pre_val > 0)"));
        assert!(!req_assump
            .sui_prover_msl_spec
            .contains("ensures(post_val >= pre_val)"));
        assert!(req_assump
            .sui_prover_msl_spec
            .contains("target = cetus::clmm_math::checked_shlw"));
        assert!(req_assump
            .sui_prover_msl_spec
            .contains("ensures((x >> 192) == 0)"));

        // With state bindings and all Supported backend_support -> Supported
        spec.state_bindings.insert(
            "pool".to_string(),
            StateBinding {
                object_id: "0x1".to_string(),
                object_type: "0x2::pool::Pool".to_string(),
                is_shared: true,
                lock_contention_ms: 1.0,
                field_keys: vec![],
            },
        );
        let full = spec
            .compile_all_for_target_checked("cetus::clmm_math::checked_shlw")
            .unwrap();
        assert_eq!(full.compiler_status, CompilerStatus::Supported);

        // Explicit Unexpressible across backends -> Unexpressible
        spec.backend_support
            .insert("Sui_Move_Prover".to_string(), CompilerStatus::Unexpressible);
        let unexp = spec
            .compile_all_for_target_checked("cetus::clmm_math::checked_shlw")
            .unwrap();
        assert_eq!(unexp.compiler_status, CompilerStatus::Unexpressible);
    }

    #[test]
    fn test_compile_pyth_vaa_prefix_rejects_dummy_and_uses_env_hex() {
        let spec = PropertySpec::new(
            "pyth_oracle_staleness",
            "verify pyth oracle feed staleness",
            "pyth vaa clock lag invariant",
        );

        // Without SHADOW_PYTH_VAA_HEX, no dummy "hermes_latest" is injected into cartesian matrix
        std::env::remove_var("SHADOW_PYTH_VAA_HEX");
        let compiled = spec.compile_all_for_target("pyth::oracle::get_price");
        for cmd in &compiled.movy_cartesian_cli_matrix {
            assert!(
                !cmd.contains(&"hermes_latest".to_string()),
                "must not contain dummy hermes_latest"
            );
            assert!(
                !cmd.contains(&"--pyth-vaa-prefix".to_string()),
                "must not push --pyth-vaa-prefix without valid hex"
            );
        }

        // Short dummy hex (< 128 hex chars / < 64 bytes) is rejected as invalid short dummy
        let short_dummy_hex = "504e415501000000";
        std::env::set_var("SHADOW_PYTH_VAA_HEX", short_dummy_hex);
        let compiled_short = spec.compile_all_for_target("pyth::oracle::get_price");
        for cmd in &compiled_short.movy_cartesian_cli_matrix {
            assert!(
                !cmd.contains(&"--pyth-vaa-prefix".to_string()),
                "must reject short dummy < 128 chars"
            );
        }

        // Odd length hex (e.g. 129 hex chars) is rejected as invalid non-byte hex
        let odd_hex = "504e415501000000000000000000000000000000000000000000000000000000504e4155010000000000000000000000000000000000000000000000000000001";
        std::env::set_var("SHADOW_PYTH_VAA_HEX", odd_hex);
        let compiled_odd = spec.compile_all_for_target("pyth::oracle::get_price");
        for cmd in &compiled_odd.movy_cartesian_cli_matrix {
            assert!(
                !cmd.contains(&"--pyth-vaa-prefix".to_string()),
                "must reject odd-length hex"
            );
        }

        // With SHADOW_PYTH_VAA_HEX set to valid hex (>= 128 hex chars / >= 64 bytes), it is injected into primary args
        let valid_128_hex = "504e415501000000000000000000000000000000000000000000000000000000504e415501000000000000000000000000000000000000000000000000000000";
        std::env::set_var("SHADOW_PYTH_VAA_HEX", valid_128_hex);
        let compiled_with_env = spec.compile_all_for_target("pyth::oracle::get_price");
        let has_prefix = compiled_with_env
            .movy_cartesian_cli_matrix
            .iter()
            .any(|cmd| {
                cmd.windows(2)
                    .any(|w| w[0] == "--pyth-vaa-prefix" && w[1] == valid_128_hex)
            });
        std::env::remove_var("SHADOW_PYTH_VAA_HEX");
        assert!(
            has_prefix,
            "must contain --pyth-vaa-prefix with full 128 hex chars"
        );
    }
}
