//! Seven PropertySpec artifact records.
//!
//! The current model stores observations and bindings as free-form strings, not
//! as a validated predicate. Code generation is therefore unavailable. The
//! Movy configuration and offline replay fields contain metadata only; they
//! are neither framework configurations nor executable replay inputs. Legacy
//! or invalid serialized records are rejected rather than rewritten.

use serde::{Deserialize, Serialize};
use shadow_property_model::{CompilerStatus, PropertySpecModel, TransitionScope};
use std::collections::BTreeMap;

const CODE_UNAVAILABLE: &str =
    "No validated predicate or source bindings; no executable code was generated.";
const METADATA_ONLY: &str =
    "Metadata only; framework format, predicate semantics, and source provenance are unverified.";
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum VerificationArtifactKind {
    /// Historical name for the Movy oracle artifact.
    ConcolicMoveOracle,
    MovyConfig,
    SmtTheorem,
    AsymptoticSuiProverSpec,
    CertoraCvlmRule,
    MoveRegressionTest,
    /// Historical wire name; the current output is offline metadata only.
    ParallaxPtbReplay,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(try_from = "CompiledVerificationArtifactWire")]
pub struct CompiledVerificationArtifact {
    pub property_id: String,
    pub kind: VerificationArtifactKind,
    pub compiler_status: CompilerStatus,
    pub code_or_payload: String,
    pub reason: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CompiledVerificationArtifactWire {
    property_id: String,
    kind: VerificationArtifactKind,
    compiler_status: CompilerStatus,
    code_or_payload: String,
    #[serde(default)]
    reason: Option<String>,
}

impl TryFrom<CompiledVerificationArtifactWire> for CompiledVerificationArtifact {
    type Error = String;

    fn try_from(wire: CompiledVerificationArtifactWire) -> Result<Self, Self::Error> {
        let reason = wire.reason.ok_or_else(|| {
            "legacy PropertySpec artifact is missing its reason; original data was not migrated"
                .to_string()
        })?;
        let metadata_kind = match wire.kind {
            VerificationArtifactKind::MovyConfig => Some("movy_config"),
            VerificationArtifactKind::ParallaxPtbReplay => Some("offline_replay_metadata"),
            _ => None,
        };
        match metadata_kind {
            Some(label) if wire.compiler_status == CompilerStatus::PartiallySupported => {
                validate_metadata(&wire.code_or_payload, &wire.property_id, label)?;
            }
            _ if wire.compiler_status == CompilerStatus::Unexpressible
                && wire.code_or_payload.is_empty() => {}
            _ => {
                return Err(format!(
                    "invalid {:?} artifact: unsupported status or nonempty code/payload",
                    wire.kind
                ));
            }
        }
        Ok(Self {
            property_id: wire.property_id,
            kind: wire.kind,
            compiler_status: wire.compiler_status,
            code_or_payload: wire.code_or_payload,
            reason,
        })
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(try_from = "CompiledArtifactBundleWire")]
pub struct CompiledArtifactBundle {
    pub property_id: String,
    pub concolic_oracle: CompiledVerificationArtifact,
    pub movy_config: CompiledVerificationArtifact,
    pub smt_theorem: CompiledVerificationArtifact,
    pub sui_prover_spec: CompiledVerificationArtifact,
    pub certora_cvlm_rule: CompiledVerificationArtifact,
    pub move_regression_test: CompiledVerificationArtifact,
    pub parallax_replay_payload: CompiledVerificationArtifact,
    pub overall_status: CompilerStatus,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CompiledArtifactBundleWire {
    property_id: String,
    concolic_oracle: CompiledVerificationArtifact,
    #[serde(default)]
    movy_config: Option<CompiledVerificationArtifact>,
    #[serde(default)]
    smt_theorem: Option<CompiledVerificationArtifact>,
    sui_prover_spec: CompiledVerificationArtifact,
    certora_cvlm_rule: CompiledVerificationArtifact,
    move_regression_test: CompiledVerificationArtifact,
    parallax_replay_payload: CompiledVerificationArtifact,
    overall_status: CompilerStatus,
}

impl TryFrom<CompiledArtifactBundleWire> for CompiledArtifactBundle {
    type Error = String;

    fn try_from(wire: CompiledArtifactBundleWire) -> Result<Self, Self::Error> {
        let (Some(movy_config), Some(smt_theorem)) = (wire.movy_config, wire.smt_theorem) else {
            return Err(
                "legacy PropertySpec bundle is missing artifact fields; original data was not migrated"
                    .to_string(),
            );
        };
        if wire.overall_status != CompilerStatus::Unexpressible {
            return Err(
                "invalid PropertySpec bundle: overall status must be Unexpressible".to_string(),
            );
        }
        let artifacts = [
            (
                &wire.concolic_oracle,
                VerificationArtifactKind::ConcolicMoveOracle,
            ),
            (&movy_config, VerificationArtifactKind::MovyConfig),
            (&smt_theorem, VerificationArtifactKind::SmtTheorem),
            (
                &wire.sui_prover_spec,
                VerificationArtifactKind::AsymptoticSuiProverSpec,
            ),
            (
                &wire.certora_cvlm_rule,
                VerificationArtifactKind::CertoraCvlmRule,
            ),
            (
                &wire.move_regression_test,
                VerificationArtifactKind::MoveRegressionTest,
            ),
            (
                &wire.parallax_replay_payload,
                VerificationArtifactKind::ParallaxPtbReplay,
            ),
        ];
        if artifacts.iter().any(|(artifact, kind)| {
            artifact.property_id != wire.property_id || artifact.kind != *kind
        }) {
            return Err(
                "invalid PropertySpec bundle: artifact kind or property ID mismatch".to_string(),
            );
        }
        Ok(Self {
            property_id: wire.property_id,
            concolic_oracle: wire.concolic_oracle,
            movy_config,
            smt_theorem,
            sui_prover_spec: wire.sui_prover_spec,
            certora_cvlm_rule: wire.certora_cvlm_rule,
            move_regression_test: wire.move_regression_test,
            parallax_replay_payload: wire.parallax_replay_payload,
            overall_status: wire.overall_status,
        })
    }
}

fn unexpressible_artifact(
    property_id: &str,
    kind: VerificationArtifactKind,
    reason: &str,
) -> CompiledVerificationArtifact {
    CompiledVerificationArtifact {
        property_id: property_id.to_string(),
        kind,
        compiler_status: CompilerStatus::Unexpressible,
        code_or_payload: String::new(),
        reason: reason.to_string(),
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MetadataEnvelope {
    schema: String,
    artifact_kind: String,
    mode: String,
    property_id: String,
    #[serde(rename = "declared_target_versions")]
    _declared_target_versions: Vec<String>,
    #[serde(rename = "declared_source_refs")]
    _declared_source_refs: Vec<String>,
    executable: bool,
    framework_format_verified: bool,
    source_provenance_verified: bool,
    predicate_semantics_established: bool,
    replay_data_present: bool,
}

fn validate_metadata(payload: &str, property_id: &str, artifact_kind: &str) -> Result<(), String> {
    let metadata: MetadataEnvelope = serde_json::from_str(payload).map_err(|error| {
        format!(
            "invalid {artifact_kind} metadata ({:?}) at line {}, column {}",
            error.classify(),
            error.line(),
            error.column()
        )
    })?;
    if metadata.schema != "shadow.property-spec-metadata.v1"
        || metadata.artifact_kind != artifact_kind
        || metadata.mode != "metadata_only"
        || metadata.property_id != property_id
        || metadata.executable
        || metadata.framework_format_verified
        || metadata.source_provenance_verified
        || metadata.predicate_semantics_established
        || metadata.replay_data_present
    {
        return Err(format!(
            "invalid {artifact_kind} metadata: identity or offline flags do not match"
        ));
    }
    Ok(())
}

fn metadata_artifact(
    spec: &PropertySpecModel,
    kind: VerificationArtifactKind,
    artifact_kind: &str,
) -> CompiledVerificationArtifact {
    let metadata = serde_json::json!({
        "schema": "shadow.property-spec-metadata.v1",
        "artifact_kind": artifact_kind,
        "mode": "metadata_only",
        "property_id": &spec.property_id,
        "declared_target_versions": &spec.target_versions,
        "declared_source_refs": &spec.source_refs,
        "executable": false,
        "framework_format_verified": false,
        "source_provenance_verified": false,
        "predicate_semantics_established": false,
        "replay_data_present": false,
    });
    CompiledVerificationArtifact {
        property_id: spec.property_id.clone(),
        kind,
        compiler_status: CompilerStatus::PartiallySupported,
        code_or_payload: metadata.to_string(),
        reason: METADATA_ONLY.to_string(),
    }
}

pub struct PropertySpecCompiler;

impl PropertySpecCompiler {
    /// Returns seven explicitly classified records without generating code.
    ///
    /// Declared versions, source references and backend support are not proof
    /// of provenance, semantic equivalence, or framework availability.
    pub fn compile(spec: &PropertySpecModel) -> CompiledArtifactBundle {
        let unavailable = |kind| unexpressible_artifact(&spec.property_id, kind, CODE_UNAVAILABLE);
        CompiledArtifactBundle {
            property_id: spec.property_id.clone(),
            concolic_oracle: unavailable(VerificationArtifactKind::ConcolicMoveOracle),
            movy_config: metadata_artifact(
                spec,
                VerificationArtifactKind::MovyConfig,
                "movy_config",
            ),
            smt_theorem: unavailable(VerificationArtifactKind::SmtTheorem),
            sui_prover_spec: unavailable(VerificationArtifactKind::AsymptoticSuiProverSpec),
            certora_cvlm_rule: unavailable(VerificationArtifactKind::CertoraCvlmRule),
            move_regression_test: unavailable(VerificationArtifactKind::MoveRegressionTest),
            parallax_replay_payload: metadata_artifact(
                spec,
                VerificationArtifactKind::ParallaxPtbReplay,
                "offline_replay_metadata",
            ),
            overall_status: CompilerStatus::Unexpressible,
        }
    }

    /// Creates a minimal spec without inventing target bindings or provenance.
    pub fn build_spec_model(
        property_id: &str,
        intent: &str,
        observation: &str,
        target_version: &str,
    ) -> PropertySpecModel {
        PropertySpecModel {
            property_id: property_id.to_string(),
            intent: intent.to_string(),
            target_versions: if target_version.trim().is_empty() {
                Vec::new()
            } else {
                vec![target_version.to_string()]
            },
            state_bindings: BTreeMap::new(),
            preconditions: Vec::new(),
            transition_scope: TransitionScope::TransactionBlock,
            observation: observation.to_string(),
            source_refs: Vec::new(),
            assumptions: Vec::new(),
            backend_support: BTreeMap::new(),
        }
    }
}
