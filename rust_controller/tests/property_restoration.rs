use shadow_rust_controller::property_spec::{ArtifactContext, CompilerStatus, PropertySpec, TypedPredicateAst};
use shadow_rust_controller::dual_graph::DualGraphState;

fn context() -> ArtifactContext {
    ArtifactContext {
        target_function: "target_pkg::pool::withdraw".into(),
        local_package: "fixture with spaces".into(),
        rpc_endpoint: "http://127.0.0.1:9000".into(),
        checkpoint: 339738000,
        output_directory: "unique-run".into(),
    }
}

#[test]
fn typed_artifacts_preserve_direction_and_do_not_claim_execution() {
    let spec = PropertySpec::new("PROP_1", "reserve bound", "free text ignored by typed compiler");
    let ge = spec.compile_typed(TypedPredicateAst::PostAtLeastPre, &context()).unwrap();
    let le = spec.compile_typed(TypedPredicateAst::PostAtMostPre, &context()).unwrap();
    assert!(ge.smtlib2_qf_bv256_theorem.contains("(bvult post_val pre_val)"));
    assert!(le.smtlib2_qf_bv256_theorem.contains("(bvugt post_val pre_val)"));
    assert!(le.movy_autonomous_oracle_code.contains("post_val <= pre_val"));
    assert_eq!(ge.compiler_status, CompilerStatus::RequiresAssumptions);
    assert!(!ge.move_regression_test.contains("assert!(true"));
    assert!(ge.parallax_replay_payload.contains("REQUIRES_EXECUTABLE_PTB"));
    assert!(ge.movy_cartesian_cli_matrix[0].contains(&"fixture with spaces".to_string()));
    assert!(!ge.movy_cartesian_cli_matrix.iter().flatten().any(|a| a == "-f"));
}

#[test]
fn free_text_constraints_cannot_be_silently_ignored() {
    let mut spec = PropertySpec::new("PROP_1", "bound", "post_val >= pre_val");
    spec.preconditions.push("amount > 0".into());
    assert!(spec.compile_typed(TypedPredicateAst::PostAtLeastPre, &context()).is_err());
    spec.preconditions.clear();
    let mut bad = context();
    bad.target_function = "pool::withdraw".into();
    assert!(spec.compile_typed(TypedPredicateAst::PostAtLeastPre, &bad).is_err());
    assert_eq!(spec.compile_all().compiler_status, CompilerStatus::PartiallySupported);
}

#[test]
fn graph_feedback_is_read_only_and_requires_seed_evidence() {
    let query = DualGraphState::generate_self_sorting_cypher_feedback_query();
    assert!(query.contains("size(coalesce(find.evidence_refs, [])) > 0"));
    assert!(query.contains("dead.package_digest = producer.package_digest"));
    for mutation in ["MERGE ", "CREATE ", " SET ", "DELETE "] {
        assert!(!query.contains(mutation));
    }
}
