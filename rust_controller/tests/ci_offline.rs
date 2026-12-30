use shadow_rust_controller::dual_graph::{AssertionStatus, DualGraphState};
use shadow_rust_controller::scheduler_mmode::{
    MapElitesArchive, MapElitesFitness10D, ParetoTrace10D,
};

fn fitness(value: f64) -> MapElitesFitness10D {
    MapElitesFitness10D {
        d1_edge_coverage: value,
        d2_novel_states: value,
        d3_invariant_drift: value,
        d4_reproducibility_rate: value,
        d5_gas_efficiency_inverted: value,
        d6_causal_graph_reach: value,
        d7_cross_protocol_hops: value,
        d8_oracle_lag_deviation: value,
        d9_rounding_remainder_bias: value,
        d10_anti_fp_independence_score: value,
    }
}

fn trace(id: &str, value: f64) -> ParetoTrace10D {
    ParetoTrace10D {
        trace_id: id.to_string(),
        mission_id: "synthetic".to_string(),
        cross_protocol_chain: String::new(),
        ptb_commands: Vec::new(),
        fitness_10d: fitness(value),
        hypervolume_score: value,
    }
}

#[test]
fn graph_upgrade_marks_only_matching_protocol_edges_stale() {
    let mut graph = DualGraphState::new();
    graph.add_protocol_edge("outgoing", "package-old", "module", "CONTAINS");
    graph.add_protocol_edge("incoming", "module", "package-old", "USES");
    graph.add_protocol_edge("unrelated", "other", "module", "USES");

    assert_eq!(graph.apply_package_upgrade("package-old", "package-new"), 2);
    assert_eq!(
        graph.protocol_edges[0].assertion_status,
        AssertionStatus::Stale
    );
    assert_eq!(
        graph.protocol_edges[1].assertion_status,
        AssertionStatus::Stale
    );
    assert_eq!(
        graph.protocol_edges[2].assertion_status,
        AssertionStatus::Extracted
    );
}

#[test]
fn pareto_front_rejects_dominated_and_replaces_weaker_points() {
    let mut archive = MapElitesArchive::default();
    assert!(archive.insert_10d_pareto_candidate(trace("middle", 2.0)));
    assert!(!archive.insert_10d_pareto_candidate(trace("weaker", 1.0)));
    assert!(archive.insert_10d_pareto_candidate(trace("stronger", 3.0)));

    assert_eq!(archive.total_evaluations, 3);
    assert_eq!(archive.pareto_front_10d.len(), 1);
    assert_eq!(archive.pareto_front_10d[0].trace_id, "stronger");
}

#[test]
fn pareto_dominance_requires_an_improvement_without_regression() {
    let baseline = fitness(1.0);
    let better = fitness(2.0);
    let mut tradeoff = fitness(2.0);
    tradeoff.d10_anti_fp_independence_score = 0.0;

    assert!(!baseline.dominates_10d(&baseline));
    assert!(better.dominates_10d(&baseline));
    assert!(!baseline.dominates_10d(&better));
    assert!(!tradeoff.dominates_10d(&baseline));
    assert!(!baseline.dominates_10d(&tradeoff));
}

#[test]
fn movy_fuzz_args_reject_public_sui_endpoints() {
    use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
    use std::path::Path;

    let ok = VmExecutionBridge::build_movy_sui_fuzz_args(
        Path::new("pkg"),
        "http://127.0.0.1:9000",
        30,
        Path::new("out"),
    )
    .unwrap();
    assert_eq!(&ok[..2], ["sui", "fuzz"]);
    assert!(ok.contains(&"--time-limit".to_string()));

    for rpc in [
        "https://fullnode.mainnet.sui.io",
        "https://fullnode.testnet.sui.io:443",
        "http://10.0.0.5:9000",
    ] {
        assert!(VmExecutionBridge::build_movy_sui_fuzz_args(
            Path::new("pkg"),
            rpc,
            30,
            Path::new("out")
        )
        .is_err());
    }
}
#[test]
fn solver_verdict_requires_success_and_one_explicit_answer() {
    use shadow_rust_controller::prover_smt::ProverSmtRunner;
    assert_eq!(
        ProverSmtRunner::parse_smt_verdict(true, "unsat\n"),
        Ok(true)
    );
    assert_eq!(
        ProverSmtRunner::parse_smt_verdict(true, "sat\n(model)"),
        Ok(false)
    );
    for text in [
        "unknown",
        "",
        "satisfiable",
        "unsat\nsat",
        "unsat\n(error \"bad input\")",
    ] {
        assert!(
            ProverSmtRunner::parse_smt_verdict(true, text).is_err(),
            "{text}"
        );
    }
    assert!(ProverSmtRunner::parse_smt_verdict(false, "unsat").is_err());
}

#[tokio::test]
async fn absent_solver_and_unsupported_spec_do_not_invent_evidence() {
    use shadow_rust_controller::prover_smt::{ProverSmtConfig, ProverSmtRunner};
    let runner = ProverSmtRunner::new(ProverSmtConfig {
        z3_path: "/__shadow_missing_solver__/z3".into(),
        ..Default::default()
    });
    assert!(runner
        .verify_spec("fixture", "(set-logic QF_BV)\n(check-sat)")
        .await
        .is_err());
    assert!(runner
        .verify_spec("fixture", "ensures true;")
        .await
        .is_err());
}

#[cfg(unix)]
#[tokio::test]
async fn bridge_checks_real_process_status_output_and_timeout() {
    use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
    use std::{io::ErrorKind, path::Path, time::Duration};
    // Controlled subprocess fixtures; no installed solver or network needed.
    for (script, expected) in [("printf 'sat\\n'", true), ("printf 'unsat\\n'", false)] {
        let result = VmExecutionBridge::run_solver_command(
            "/bin/sh",
            &["-c", script],
            Path::new("fixture.smt2"),
            Duration::from_secs(2),
        )
        .await
        .unwrap();
        assert_eq!(result.is_sat, expected);
    }
    for script in [
        "printf 'unknown\\n'",
        "printf 'unsat\\n'; exit 7",
        "printf 'sat\\nunsat\\n'",
        "printf '(error bad)\\n'",
    ] {
        let result = VmExecutionBridge::run_solver_command(
            "/bin/sh",
            &["-c", script],
            Path::new("fixture.smt2"),
            Duration::from_secs(2),
        )
        .await;
        assert_eq!(result.unwrap_err().kind(), ErrorKind::InvalidData);
    }
    let result = VmExecutionBridge::run_solver_command(
        "/bin/sh",
        &["-c", "exec sleep 10"],
        Path::new("fixture.smt2"),
        Duration::from_millis(30),
    )
    .await;
    assert_eq!(result.unwrap_err().kind(), ErrorKind::TimedOut);
}
