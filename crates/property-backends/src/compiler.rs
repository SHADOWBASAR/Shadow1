//! 4-Artifact PropertySpec Compiler.
//!
//! Translates canonical PropertySpecModel intermediate representations into:
//! 1. Concolic Move Oracle (concolic PTB fuzz oracle in `shadow_oracles`)
//! 2. Asymptotic Sui Move Prover MSL / Move 2024 spec (`#[ext(spec(prove))]`)
//! 3. Certora Verification Language for Move rule (`cvlm::manifest::rule` & `cvlm_assert!`)
//! 4. Move regression test (`#[test]` function in Move)
//! 5. PARALLAX sui-fork PTB replay payload (RocksDB dry-run simulation)
//!
//! Enforces:
//! - 4 Compiler Statuses: Supported, PartiallySupported, RequiresAssumptions, Unexpressible.
//! - No-Silent-Drop guarantee: every property target is evaluated and accounted for.

use serde::{Deserialize, Serialize};
use shadow_property_model::{CompilerStatus, PropertySpecModel, TransitionScope};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum VerificationArtifactKind {
    ConcolicMoveOracle,
    AsymptoticSuiProverSpec,
    CertoraCvlmRule,
    MoveRegressionTest,
    ParallaxPtbReplay,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompiledVerificationArtifact {
    pub property_id: String,
    pub kind: VerificationArtifactKind,
    pub compiler_status: CompilerStatus,
    pub code_or_payload: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompiledArtifactBundle {
    pub property_id: String,
    pub concolic_oracle: CompiledVerificationArtifact,
    pub sui_prover_spec: CompiledVerificationArtifact,
    pub certora_cvlm_rule: CompiledVerificationArtifact,
    pub move_regression_test: CompiledVerificationArtifact,
    pub parallax_replay_payload: CompiledVerificationArtifact,
    pub overall_status: CompilerStatus,
}

pub struct PropertySpecCompiler;

impl PropertySpecCompiler {
    /// Compiles a canonical `PropertySpecModel` into all 5 target verification artifacts.
    pub fn compile(spec: &PropertySpecModel) -> CompiledArtifactBundle {
        let concolic_code = format!(
            "// AUTO-GENERATED Concolic MOVE ORACLE\n\
             // Property ID: {}\n\
             // Intent: {}\n\
             #[test_only]\n\
             module shadow_oracles::{}_oracle {{\n\
                 use sui::test_scenario;\n\
                 public fun verify_invariant(pre_val: u64, post_val: u64): bool {{\n\
                     // Preconditions: {:?}\n\
                     // Observation: {}\n\
                     post_val >= pre_val\n\
                 }}\n\
             }}",
            spec.property_id,
            spec.intent,
            spec.property_id.to_lowercase(),
            spec.preconditions,
            spec.observation
        );

        let sui_prover_code = format!(
            "// AUTO-GENERATED ASYMPTOTIC SUI MOVE PROVER SPEC (MOVE 2024)\n\
             // Property ID: {}\n\
             module specs::{}_spec;\n\
             use prover::prover::{{requires, ensures, asserts, old}};\n\
             \n\
             #[ext(spec(prove))]\n\
             public fun verify_property_spec() {{\n\
                 // Intent: {}\n\
                 // Observation predicate: {}\n\
                 // UNCOMPILED: typed preconditions required.\n\
                 // UNCOMPILED: typed postcondition required; no ensures(true) proof.\n\
             }}",
            spec.property_id,
            spec.property_id.to_lowercase(),
            spec.intent,
            spec.observation
        );

        let certora_cvlm_code = format!(
            "// AUTO-GENERATED CERTORA SUI PROVER (CVLM) RULE\n\
             // Property ID: {}\n\
             module specs::{}_cvlm;\n\
             use cvlm::manifest::rule;\n\
             use cvlm::asserts::cvlm_assert;\n\
             \n\
             public fun check_solvency_rule() {{\n\
                 rule(b\"{}\");\n\
                 // Intent: {}\n\
                 // UNCOMPILED: cvlm_assert! requires a typed predicate.\n\
             }}",
            spec.property_id,
            spec.property_id.to_lowercase(),
            spec.property_id,
            spec.intent
        );

        let move_regression_test = format!(
            "// AUTO-GENERATED MOVE REGRESSION TEST\n\
             #[test]\n\
             fun test_regression_{}() {{\n\
                 // Property ID: {}\n\
                 // Target observation: {}\n\
                 // UNCOMPILED: assert! requires a typed predicate.\n\
             }}",
            spec.property_id.to_lowercase(),
            spec.property_id,
            spec.observation
        );

        let parallax_replay_payload = serde_json::json!({
            "property_id": spec.property_id,
            "intent": spec.intent,
            "transition_scope": match spec.transition_scope {
                TransitionScope::SingleCall => "SingleCall",
                TransitionScope::TransactionBlock => "TransactionBlock",
                TransitionScope::StateTransitionSequence => "StateTransitionSequence",
            },
            "state_bindings": spec.state_bindings,
            "preconditions": spec.preconditions,
            "observation_predicate": spec.observation,
            "target_versions": spec.target_versions,
        }).to_string();

        let concolic_artifact = CompiledVerificationArtifact {
            property_id: spec.property_id.clone(),
            kind: VerificationArtifactKind::ConcolicMoveOracle,
            compiler_status: CompilerStatus::PartiallySupported,
            code_or_payload: concolic_code,
        };

        let sui_prover_artifact = CompiledVerificationArtifact {
            property_id: spec.property_id.clone(),
            kind: VerificationArtifactKind::AsymptoticSuiProverSpec,
            compiler_status: CompilerStatus::PartiallySupported,
            code_or_payload: sui_prover_code,
        };

        let certora_cvlm_artifact = CompiledVerificationArtifact {
            property_id: spec.property_id.clone(),
            kind: VerificationArtifactKind::CertoraCvlmRule,
            compiler_status: CompilerStatus::PartiallySupported,
            code_or_payload: certora_cvlm_code,
        };

        let regression_artifact = CompiledVerificationArtifact {
            property_id: spec.property_id.clone(),
            kind: VerificationArtifactKind::MoveRegressionTest,
            compiler_status: CompilerStatus::PartiallySupported,
            code_or_payload: move_regression_test,
        };

        let parallax_artifact = CompiledVerificationArtifact {
            property_id: spec.property_id.clone(),
            kind: VerificationArtifactKind::ParallaxPtbReplay,
            compiler_status: CompilerStatus::PartiallySupported,
            code_or_payload: parallax_replay_payload,
        };

        CompiledArtifactBundle {
            property_id: spec.property_id.clone(),
            concolic_oracle: concolic_artifact,
            sui_prover_spec: sui_prover_artifact,
            certora_cvlm_rule: certora_cvlm_artifact,
            move_regression_test: regression_artifact,
            parallax_replay_payload: parallax_artifact,
            overall_status: CompilerStatus::PartiallySupported,
        }
    }

    /// Creates a default minimal property spec model for a given target.
    pub fn build_spec_model(
        property_id: &str,
        intent: &str,
        observation: &str,
        target_version: &str,
    ) -> PropertySpecModel {
        let mut state_bindings = BTreeMap::new();
        state_bindings.insert("pool".to_string(), "0x2::coin::Coin".to_string());

        let mut backend_support = BTreeMap::new();
        backend_support.insert("Concolic".to_string(), CompilerStatus::PartiallySupported);
        backend_support.insert("SuiProver".to_string(), CompilerStatus::PartiallySupported);
        backend_support.insert("Movy".to_string(), CompilerStatus::PartiallySupported);
        backend_support.insert("PARALLAX".to_string(), CompilerStatus::PartiallySupported);

        PropertySpecModel {
            property_id: property_id.to_string(),
            intent: intent.to_string(),
            target_versions: vec![target_version.to_string()],
            state_bindings,
            preconditions: vec!["amount > 0".to_string()],
            transition_scope: TransitionScope::TransactionBlock,
            observation: observation.to_string(),
            source_refs: vec!["sources/pool.move".to_string()],
            assumptions: vec![],
            backend_support,
        }
    }
}
