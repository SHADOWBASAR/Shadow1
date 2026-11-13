//! Canonical PropertySpec representation and seven defensive artifact records.
//!
//! Free-form observations are not validated predicates. Code artifacts remain
//! unexpressible; the Movy configuration and replay fields contain only
//! non-executable metadata, not evidence that a framework is available.
//! Deserialization rejects legacy or invalid records without rewriting them.

use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap};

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
#[serde(try_from = "CompiledArtifactsWire")]
pub struct CompiledArtifacts {
    pub property_id: String,
    pub concolic_oracle_code: String,
    pub movy_config: String,
    pub smt_theorem: String,
    pub sui_prover_msl_spec: String,
    pub certora_cvlm_rule: String,
    pub move_regression_test: String,
    /// Historical field name; contains offline metadata, not replay inputs.
    pub parallax_replay_payload: String,
    pub compiler_status: CompilerStatus,
    pub artifact_statuses: BTreeMap<String, CompilerStatus>,
    pub diagnostics: Vec<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CompiledArtifactsWire {
    property_id: String,
    concolic_oracle_code: String,
    #[serde(default)]
    movy_config: Option<String>,
    #[serde(default)]
    smt_theorem: Option<String>,
    sui_prover_msl_spec: String,
    certora_cvlm_rule: String,
    move_regression_test: String,
    parallax_replay_payload: String,
    compiler_status: CompilerStatus,
    #[serde(default)]
    artifact_statuses: Option<BTreeMap<String, CompilerStatus>>,
    #[serde(default)]
    diagnostics: Option<Vec<String>>,
}

impl TryFrom<CompiledArtifactsWire> for CompiledArtifacts {
    type Error = String;

    fn try_from(wire: CompiledArtifactsWire) -> Result<Self, Self::Error> {
        let (Some(movy_config), Some(smt_theorem), Some(artifact_statuses), Some(diagnostics)) = (
            wire.movy_config,
            wire.smt_theorem,
            wire.artifact_statuses,
            wire.diagnostics,
        ) else {
            return Err(
                "legacy PropertySpec artifacts are missing fields; original data was not migrated"
                    .to_string(),
            );
        };
        if wire.compiler_status != CompilerStatus::Unexpressible || artifact_statuses.len() != 7 {
            return Err(
                "invalid PropertySpec artifacts: overall status or artifact count".to_string(),
            );
        }
        for (name, code) in [
            ("concolic_oracle_code", &wire.concolic_oracle_code),
            ("smt_theorem", &smt_theorem),
            ("sui_prover_msl_spec", &wire.sui_prover_msl_spec),
            ("certora_cvlm_rule", &wire.certora_cvlm_rule),
            ("move_regression_test", &wire.move_regression_test),
        ] {
            if artifact_statuses.get(name) != Some(&CompilerStatus::Unexpressible)
                || !code.is_empty()
            {
                return Err(format!(
                    "invalid {name}: unsupported status or nonempty code"
                ));
            }
        }
        for (name, payload, kind) in [
            ("movy_config", &movy_config, "movy_config"),
            (
                "parallax_replay_payload",
                &wire.parallax_replay_payload,
                "offline_replay_metadata",
            ),
        ] {
            match artifact_statuses.get(name) {
                Some(CompilerStatus::PartiallySupported) => {
                    validate_metadata(payload, &wire.property_id, kind)?;
                }
                Some(CompilerStatus::Unexpressible) if payload.is_empty() => {}
                _ => return Err(format!("invalid {name}: unsupported status or payload")),
            }
        }
        Ok(Self {
            property_id: wire.property_id,
            concolic_oracle_code: wire.concolic_oracle_code,
            movy_config,
            smt_theorem,
            sui_prover_msl_spec: wire.sui_prover_msl_spec,
            certora_cvlm_rule: wire.certora_cvlm_rule,
            move_regression_test: wire.move_regression_test,
            parallax_replay_payload: wire.parallax_replay_payload,
            compiler_status: wire.compiler_status,
            artifact_statuses,
            diagnostics,
        })
    }
}

fn artifact_statuses(metadata_available: bool) -> BTreeMap<String, CompilerStatus> {
    let mut statuses = [
        "concolic_oracle_code",
        "movy_config",
        "smt_theorem",
        "sui_prover_msl_spec",
        "certora_cvlm_rule",
        "move_regression_test",
        "parallax_replay_payload",
    ]
    .into_iter()
    .map(|name| (name.to_string(), CompilerStatus::Unexpressible))
    .collect::<BTreeMap<_, _>>();
    if metadata_available {
        statuses.insert(
            "movy_config".to_string(),
            CompilerStatus::PartiallySupported,
        );
        statuses.insert(
            "parallax_replay_payload".to_string(),
            CompilerStatus::PartiallySupported,
        );
    }
    statuses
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

impl PropertySpec {
    pub fn new(
        property_id: impl Into<String>,
        intent: impl Into<String>,
        observation: impl Into<String>,
    ) -> Self {
        Self {
            property_id: property_id.into(),
            intent: intent.into(),
            target_versions: Vec::new(),
            state_bindings: HashMap::new(),
            preconditions: Vec::new(),
            transition_scope: TransitionScope::TransactionBlock,
            observation: observation.into(),
            source_refs: Vec::new(),
            assumptions: Vec::new(),
            backend_support: HashMap::new(),
        }
    }

    fn metadata(&self, artifact_kind: &str) -> String {
        serde_json::json!({
            "schema": "shadow.property-spec-metadata.v1",
            "artifact_kind": artifact_kind,
            "mode": "metadata_only",
            "property_id": &self.property_id,
            "declared_target_versions": &self.target_versions,
            "declared_source_refs": &self.source_refs,
            "executable": false,
            "framework_format_verified": false,
            "source_provenance_verified": false,
            "predicate_semantics_established": false,
            "replay_data_present": false,
        })
        .to_string()
    }

    /// Returns seven explicitly classified records without generating code.
    pub fn compile_all(&self) -> CompiledArtifacts {
        CompiledArtifacts {
            property_id: self.property_id.clone(),
            concolic_oracle_code: String::new(),
            movy_config: self.metadata("movy_config"),
            smt_theorem: String::new(),
            sui_prover_msl_spec: String::new(),
            certora_cvlm_rule: String::new(),
            move_regression_test: String::new(),
            parallax_replay_payload: self.metadata("offline_replay_metadata"),
            compiler_status: CompilerStatus::Unexpressible,
            artifact_statuses: artifact_statuses(true),
            diagnostics: vec![
                "No validated predicate or source bindings; no executable code was generated."
                    .to_string(),
                "Configuration and replay are metadata only; framework format and provenance are unverified."
                    .to_string(),
            ],
        }
    }
}
