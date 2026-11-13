//! 4-Artifact PropertySpec Compiler & VM Execution Cascade.
//!
//! Exposes:
//! - 4-Artifact Compiler (`PropertySpecCompiler`, `CompiledArtifactBundle`, `CompiledVerificationArtifact`, `VerificationArtifactKind`)
//! - VM Execution Cascade (`VmExecutionCascadePipeline`, `VmCascadeResult`, `ConcolicOutputQueueItem`, `MovySeedReplayRecord`, `SuiProverZ3ExecutionRecord`, `NetAccumulationAssessment`)

pub mod compiler;
pub mod vm_cascade;

pub use compiler::*;
pub use vm_cascade::*;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_property_spec_compiler_generates_all_5_artifacts() {
        let spec = PropertySpecCompiler::build_spec_model(
            "PROP_ORACLE_DUST_FLASH",
            "Oracle lag combined with liquidation dust permits flash loan drain",
            "post_reserve >= pre_reserve",
            "v2",
        );

        let bundle = PropertySpecCompiler::compile(&spec);
        assert_eq!(bundle.property_id, "PROP_ORACLE_DUST_FLASH");
        assert_eq!(bundle.overall_status, shadow_property_model::CompilerStatus::PartiallySupported);

        // 1. Concolic Move Oracle
        assert!(bundle.concolic_oracle.code_or_payload.contains("shadow_oracles"));
        assert!(bundle.concolic_oracle.code_or_payload.contains("verify_invariant"));

        // 2. Asymptotic Sui Move Prover Spec (Move 2024)
        assert!(bundle.sui_prover_spec.code_or_payload.contains("#[ext(spec(prove))]"));
        assert!(bundle.sui_prover_spec.code_or_payload.contains("module specs::prop_oracle_dust_flash_spec;"));

        // 3. Certora CVLM Rule
        assert!(bundle.certora_cvlm_rule.code_or_payload.contains("cvlm_assert!"));
        assert!(bundle.certora_cvlm_rule.code_or_payload.contains("cvlm::manifest::rule;"));

        // 4. Move Regression Test
        assert!(bundle.move_regression_test.code_or_payload.contains("#[test]"));
        assert!(bundle.move_regression_test.code_or_payload.contains("test_regression_prop_oracle_dust_flash"));

        // 5. PARALLAX Replay Payload
        assert!(bundle.parallax_replay_payload.code_or_payload.contains("PROP_ORACLE_DUST_FLASH"));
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
