//! Seven-record PropertySpec compiler & VM Execution Cascade.
//!
//! Exposes:
//! - PropertySpec artifact records (`PropertySpecCompiler`, `CompiledArtifactBundle`, `CompiledVerificationArtifact`, `VerificationArtifactKind`)
//! - VM Execution Cascade (`VmExecutionCascadePipeline`, `VmCascadeResult`, `ConcolicOutputQueueItem`, `MovySeedReplayRecord`, `SuiProverZ3ExecutionRecord`, `NetAccumulationAssessment`)

pub mod compiler;
pub mod vm_cascade;

pub use compiler::*;
pub use vm_cascade::*;

#[cfg(test)]
mod tests {
    use super::*;
    use shadow_property_model::CompilerStatus;
    use std::collections::BTreeSet;

    #[test]
    fn test_property_spec_compiler_seven_defensive_records() {
        let mut spec = PropertySpecCompiler::build_spec_model(
            "synthetic-property",
            "Synthetic invariant",
            "UNTRUSTED_OBSERVATION_MARKER",
            "synthetic-v1",
        );
        assert!(spec.state_bindings.is_empty());
        assert!(spec.preconditions.is_empty());
        assert!(spec.source_refs.is_empty());
        assert!(spec.backend_support.is_empty());
        spec.source_refs.push("synthetic/source.move".to_string());
        spec.state_bindings
            .insert("unverified".to_string(), "UNTRUSTED_BINDING_MARKER".to_string());
        spec.preconditions.push("UNTRUSTED_PRECONDITION_MARKER".to_string());
        spec.backend_support
            .insert("Movy".to_string(), CompilerStatus::Supported);

        let mut bundle = PropertySpecCompiler::compile(&spec);
        assert_eq!(bundle.property_id, "synthetic-property");
        assert_eq!(bundle.overall_status, CompilerStatus::Unexpressible);
        for (artifact, kind) in [
            (&bundle.concolic_oracle, VerificationArtifactKind::ConcolicMoveOracle),
            (&bundle.smt_theorem, VerificationArtifactKind::SmtTheorem),
            (&bundle.sui_prover_spec, VerificationArtifactKind::AsymptoticSuiProverSpec),
            (&bundle.certora_cvlm_rule, VerificationArtifactKind::CertoraCvlmRule),
            (&bundle.move_regression_test, VerificationArtifactKind::MoveRegressionTest),
        ] {
            assert_eq!(artifact.kind, kind);
            assert_eq!(artifact.compiler_status, CompilerStatus::Unexpressible);
            assert!(artifact.code_or_payload.is_empty());
            assert!(!artifact.reason.is_empty());
        }

        for (artifact, kind, expected_label) in [
            (&bundle.movy_config, VerificationArtifactKind::MovyConfig, "movy_config"),
            (
                &bundle.parallax_replay_payload,
                VerificationArtifactKind::ParallaxPtbReplay,
                "offline_replay_metadata",
            ),
        ] {
            assert_eq!(artifact.kind, kind);
            assert_eq!(artifact.compiler_status, CompilerStatus::PartiallySupported);
            let metadata: serde_json::Value = serde_json::from_str(&artifact.code_or_payload).unwrap();
            let keys: BTreeSet<_> = metadata.as_object().unwrap().keys().map(String::as_str).collect();
            assert_eq!(
                keys,
                [
                    "schema", "artifact_kind", "mode", "property_id",
                    "declared_target_versions", "declared_source_refs", "executable",
                    "framework_format_verified", "source_provenance_verified",
                    "predicate_semantics_established", "replay_data_present",
                ]
                .into_iter()
                .collect()
            );
            assert_eq!(metadata["artifact_kind"], expected_label);
            assert_eq!(metadata["mode"], "metadata_only");
            assert_eq!(metadata["executable"], false);
            assert_eq!(metadata["replay_data_present"], false);
            assert_eq!(metadata["framework_format_verified"], false);
            assert_eq!(metadata["predicate_semantics_established"], false);
            assert_eq!(metadata["source_provenance_verified"], false);
            assert_eq!(metadata["declared_target_versions"], serde_json::json!(["synthetic-v1"]));
            assert_eq!(metadata["declared_source_refs"], serde_json::json!(["synthetic/source.move"]));
        }

        let metadata: serde_json::Value = serde_json::from_str(&bundle.movy_config.code_or_payload).unwrap();
        bundle.movy_config.code_or_payload = serde_json::to_string_pretty(&metadata).unwrap();
        bundle.movy_config.reason = "Reviewer note: metadata only.".to_string();
        let serialized = serde_json::to_string(&bundle).unwrap();
        for marker in [
            "UNTRUSTED_OBSERVATION_MARKER",
            "UNTRUSTED_BINDING_MARKER",
            "UNTRUSTED_PRECONDITION_MARKER",
        ] {
            assert!(!serialized.contains(marker));
        }
        let round_trip: CompiledArtifactBundle = serde_json::from_str(&serialized).unwrap();
        assert_eq!(
            serde_json::to_value(&round_trip).unwrap(),
            serde_json::to_value(&bundle).unwrap()
        );
        assert_eq!(round_trip.overall_status, CompilerStatus::Unexpressible);
        assert_eq!(round_trip.movy_config.code_or_payload, bundle.movy_config.code_or_payload);
        assert_eq!(
            round_trip.parallax_replay_payload.code_or_payload,
            bundle.parallax_replay_payload.code_or_payload
        );
    }

    #[test]
    fn test_property_spec_arbitrary_observations_never_become_code() {
        for observation in [
            "post_val >= pre_val",
            "post_val < pre_val",
            "assert!(true, 0);",
            "UNTRUSTED_OBSERVATION_MARKER\n} /* arbitrary text */",
            "",
        ] {
            let spec = PropertySpecCompiler::build_spec_model("synthetic", "", observation, " ");
            assert!(spec.target_versions.is_empty());
            assert!(spec.source_refs.is_empty());
            let bundle = PropertySpecCompiler::compile(&spec);
            assert_eq!(bundle.overall_status, CompilerStatus::Unexpressible);
            for artifact in [
                &bundle.concolic_oracle,
                &bundle.smt_theorem,
                &bundle.sui_prover_spec,
                &bundle.certora_cvlm_rule,
                &bundle.move_regression_test,
            ] {
                assert_eq!(artifact.compiler_status, CompilerStatus::Unexpressible);
                assert!(artifact.code_or_payload.is_empty());
            }
            let metadata: serde_json::Value =
                serde_json::from_str(&bundle.parallax_replay_payload.code_or_payload).unwrap();
            assert_eq!(metadata["declared_target_versions"], serde_json::json!([]));
            assert_eq!(metadata["declared_source_refs"], serde_json::json!([]));
            assert_eq!(metadata["source_provenance_verified"], false);
        }
    }

    #[test]
    fn test_property_spec_legacy_bundle_is_rejected_without_migration() {
        let old_artifact = |kind: &str| serde_json::json!({
            "property_id": "legacy",
            "kind": kind,
            "compiler_status": "Supported",
            "code_or_payload": "assert!(true, 0);"
        });
        let legacy = serde_json::json!({
            "property_id": "legacy",
            "concolic_oracle": old_artifact("ConcolicMoveOracle"),
            "sui_prover_spec": old_artifact("AsymptoticSuiProverSpec"),
            "certora_cvlm_rule": old_artifact("CertoraCvlmRule"),
            "move_regression_test": old_artifact("MoveRegressionTest"),
            "parallax_replay_payload": old_artifact("ParallaxPtbReplay"),
            "overall_status": "Supported"
        });
        let original = legacy.to_string();
        let error = serde_json::from_str::<CompiledArtifactBundle>(&original).unwrap_err();
        assert!(error.to_string().contains("legacy"));
        assert_eq!(serde_json::from_str::<serde_json::Value>(&original).unwrap(), legacy);
    }

    #[test]
    fn test_property_spec_deserialization_rejects_forged_records() {
        let spec = PropertySpecCompiler::build_spec_model("synthetic", "", "arbitrary", "");
        let valid = serde_json::to_value(PropertySpecCompiler::compile(&spec)).unwrap();
        for field in [
            "concolic_oracle",
            "smt_theorem",
            "sui_prover_spec",
            "certora_cvlm_rule",
            "move_regression_test",
        ] {
            let mut forged = valid.clone();
            forged[field]["compiler_status"] = serde_json::json!("Supported");
            let error = serde_json::from_value::<CompiledArtifactBundle>(forged).unwrap_err();
            assert!(error.to_string().contains("status"));
        }
        let mut forged = valid.clone();
        forged["concolic_oracle"]["code_or_payload"] = serde_json::json!("assert!(true, 0);");
        assert!(serde_json::from_value::<CompiledVerificationArtifact>(
            forged["concolic_oracle"].clone()
        )
        .unwrap_err()
        .to_string()
        .contains("nonempty"));

        let mut forged = valid.clone();
        forged["concolic_oracle"]["kind"] = serde_json::json!("MoveRegressionTest");
        assert!(serde_json::from_value::<CompiledArtifactBundle>(forged)
            .unwrap_err()
            .to_string()
            .contains("kind"));

        let mut forged = valid.clone();
        forged["overall_status"] = serde_json::json!("Supported");
        assert!(serde_json::from_value::<CompiledArtifactBundle>(forged)
            .unwrap_err()
            .to_string()
            .contains("overall status"));

        let mut forged = valid.clone();
        let mut replay: serde_json::Value = serde_json::from_str(
            forged["parallax_replay_payload"]["code_or_payload"].as_str().unwrap(),
        )
        .unwrap();
        replay["synthetic-sensitive-key"] = serde_json::json!("opaque input");
        forged["parallax_replay_payload"]["code_or_payload"] = serde_json::json!(replay.to_string());
        let error = serde_json::from_value::<CompiledArtifactBundle>(forged).unwrap_err().to_string();
        assert!(error.contains("metadata"));
        assert!(!error.contains("synthetic-sensitive-key"));

        let mut forged = valid;
        let replay = forged["parallax_replay_payload"]["code_or_payload"]
            .as_str()
            .unwrap()
            .replace("\"executable\":false", "\"executable\":true,\"executable\":false");
        forged["parallax_replay_payload"]["code_or_payload"] = serde_json::json!(replay);
        assert!(serde_json::from_value::<CompiledArtifactBundle>(forged)
            .unwrap_err()
            .to_string()
            .contains("metadata"));
    }

    #[test]
    fn test_vm_execution_cascade_pipeline_success() {
        let concolic_item = ConcolicOutputQueueItem {
            crash_id: "CRASH-Concolic-001".to_string(),
            target_module: "navi_prime::market".to_string(),
            target_function: "deposit_collateral".to_string(),
            instruction_index: 42,
            opcode: "Abort(104)".to_string(),
            inverting_branch_condition: "(bvugt x #x0000000000000000)".to_string(),
            witness_ptb_bytes: vec![0xca, 0xfe, 0xba, 0xbe],
            paths_explored: 1540,
            constraints_solved: 920,
        };

        let cascade_result = VmExecutionCascadePipeline::execute_cascade(
            "JOB-TRUE-001",
            concolic_item,
            None,
            None,
            Some((845_000_000, 25_000, 5_000)),
        );

        assert!(cascade_result.cascade_passed);
        assert!(cascade_result.concolic_output.paths_explored > 0);
        assert!(cascade_result.movy_replay.reproduced);
        assert!(cascade_result.movy_replay.lcov_branch_coverage_bps >= 8000);
        assert!(cascade_result.prover_z3.is_sat);
        assert!(!cascade_result.prover_z3.vacuous_requires);
        assert!(cascade_result.accumulation.delta_accum_net_mist > 0);
        assert!(cascade_result.accumulation.has_positive_accumulation);
    }
}
