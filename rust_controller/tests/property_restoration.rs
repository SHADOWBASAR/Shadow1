use shadow_rust_controller::dual_graph::DualGraphState;
use shadow_rust_controller::property_spec::{
    ArtifactContext, CompilerStatus, PropertySpec, TypedPredicateAst,
};

fn context() -> ArtifactContext {
    ArtifactContext {
        target_function: "target_pkg::pool::withdraw".into(),
        local_package: "fixture with spaces".into(),
        rpc_endpoint: "http://127.0.0.1:9000".into(),
        checkpoint: 339738000,
        output_directory: "unique-run".into(),
        patched_source_build: false,
    }
}

#[test]
fn typed_artifacts_preserve_direction_and_do_not_claim_execution() {
    let spec = PropertySpec::new(
        "PROP_1",
        "reserve bound",
        "free text ignored by typed compiler",
    );
    let ge = spec
        .compile_typed(TypedPredicateAst::PostAtLeastPre, &context())
        .unwrap();
    let le = spec
        .compile_typed(TypedPredicateAst::PostAtMostPre, &context())
        .unwrap();
    assert!(ge
        .smtlib2_qf_bv256_theorem
        .contains("(bvult post_val pre_val)"));
    assert!(le
        .smtlib2_qf_bv256_theorem
        .contains("(bvugt post_val pre_val)"));
    assert!(le
        .movy_autonomous_oracle_code
        .contains("post_val <= pre_val"));
    assert_eq!(ge.compiler_status, CompilerStatus::RequiresAssumptions);
    assert!(!ge.move_regression_test.contains("assert!(true"));
    assert!(ge
        .parallax_replay_payload
        .contains("REQUIRES_EXECUTABLE_PTB"));
    assert!(ge.movy_cartesian_cli_matrix[0].contains(&"fixture with spaces".to_string()));
    assert!(!ge
        .movy_cartesian_cli_matrix
        .iter()
        .flatten()
        .any(|a| a == "-f"));
}

#[test]
fn free_text_constraints_cannot_be_silently_ignored() {
    let mut spec = PropertySpec::new("PROP_1", "bound", "post_val >= pre_val");
    spec.preconditions.push("amount > 0".into());
    assert!(spec
        .compile_typed(TypedPredicateAst::PostAtLeastPre, &context())
        .is_err());
    spec.preconditions.clear();
    let mut bad = context();
    bad.target_function = "pool::withdraw".into();
    assert!(spec
        .compile_typed(TypedPredicateAst::PostAtLeastPre, &bad)
        .is_err());
    assert_eq!(
        spec.compile_all().compiler_status,
        CompilerStatus::PartiallySupported
    );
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

#[test]
fn test_all_m1_through_m8_typed_compilation() {
    let ctx = context();
    let spec = PropertySpec::new("DEFECT_SPEC", "Defect model property", "free text");

    let models = vec![
        TypedPredicateAst::M1OracleLagWindow {
            max_staleness_secs: 60,
            max_conf_bps: 100,
        },
        TypedPredicateAst::M2RoundingAsymmetryDrain { scale_bits: 64 },
        TypedPredicateAst::M3ShareInflationFirstDepositor {
            min_virtual_shares: 1000,
        },
        TypedPredicateAst::M4PackageUpgradeVersionDesync {
            expected_version: 2,
        },
        TypedPredicateAst::M5CrossModuleInvariantConjunction {
            lhs_expr: "pool_balance > 0".into(),
            rhs_expr: "total_shares > 0".into(),
        },
        TypedPredicateAst::M6HotPotatoPoolBijection { fee_bps: 30 },
        TypedPredicateAst::M7LiquidationWaterfallDust {
            min_repay_mist: 1_000_000,
        },
        TypedPredicateAst::M8BitShift256Overflow { shift_bits: 192 },
    ];

    for model in models {
        let compiled = spec
            .compile_typed(model, &ctx)
            .expect("compilation of M1..M8 model must succeed");
        assert_eq!(
            compiled.compiler_status,
            CompilerStatus::RequiresAssumptions
        );
        assert!(!compiled.movy_autonomous_oracle_code.is_empty());
        assert!(!compiled.smtlib2_qf_bv256_theorem.is_empty());
        assert!(!compiled.sui_prover_msl_spec.is_empty());
        assert!(!compiled.certora_cvlm_rule.is_empty());
        assert!(!compiled.move_regression_test.is_empty());
        assert!(!compiled.parallax_replay_payload.is_empty());

        // Verify Cartesian CLI matrix has no bare "-f" flag, only "--flash" or other flags
        for args in &compiled.movy_cartesian_cli_matrix {
            assert!(
                !args.iter().any(|arg| arg == "-f"),
                "cli arguments must not contain bare -f flag"
            );
        }
    }
}
