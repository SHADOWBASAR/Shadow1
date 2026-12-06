use shadow_graph_projection::BitVectorProjection;
use shadow_rust_controller::accumulation_engine::{
    FiveWindowAccumulator, SignedU256, TemporalAccumulationStoreCluster, TemporalZoomLevel,
};
use shadow_rust_controller::scheduler::{AntiLoopCircuitBreaker, CircuitBreakerStatus, ToolArm};
use shadow_rust_controller::scheduler_mmode::{
    BehaviorDescriptor, MapElitesArchive, MapElitesFitness, MissionDimensions, ParetoTrace,
};

#[test]
fn test_circuit_breaker_does_not_trip_on_first_abort_or_tool_switch() {
    let mut cb = AntiLoopCircuitBreaker::new(3, 1e-5);
    let st1 = cb.record_step(ToolArm::MovyFuzzer, 0.0, Some("ABORT_CODE_1".to_string()));
    assert_eq!(st1, CircuitBreakerStatus::Normal);
    assert_eq!(cb.consecutive_stagnant_steps, 1);

    // Switching tool must reset stagnation instead of counting cross-tool aborts
    let st2 = cb.record_step(ToolArm::Z3Cvc5Smt, 0.0, Some("ABORT_CODE_1".to_string()));
    assert_eq!(st2, CircuitBreakerStatus::Normal);
    assert_eq!(cb.consecutive_stagnant_steps, 1);

    // Same tool + identical abort consecutively must escalate Warning -> Tripped
    let st3 = cb.record_step(ToolArm::Z3Cvc5Smt, 0.0, Some("ABORT_CODE_1".to_string()));
    assert_eq!(st3, CircuitBreakerStatus::Warning);
    assert_eq!(cb.consecutive_stagnant_steps, 2);

    let st4 = cb.record_step(ToolArm::Z3Cvc5Smt, 0.0, Some("ABORT_CODE_1".to_string()));
    assert_eq!(st4, CircuitBreakerStatus::Tripped);
    assert!(!cb.can_proceed());
}

#[test]
fn test_five_window_accumulator_subtracts_evicted_pop_front() {
    let mut acc = FiveWindowAccumulator::new(5);
    acc.try_record_step_u256(TemporalZoomLevel::IntraPtb, SignedU256::from_i128(100))
        .unwrap();
    for _ in 0..4 {
        acc.try_record_step_u256(TemporalZoomLevel::IntraPtb, SignedU256::from_i128(10))
            .unwrap();
    }
    assert_eq!(
        acc.get_window_total(TemporalZoomLevel::IntraPtb),
        SignedU256::from_i128(140)
    );
    // Sixth entry evicts 100 -> sliding window total must be 40 + 50 = 90
    acc.try_record_step_u256(TemporalZoomLevel::IntraPtb, SignedU256::from_i128(50))
        .unwrap();
    assert_eq!(
        acc.get_window_total(TemporalZoomLevel::IntraPtb),
        SignedU256::from_i128(90)
    );
}

#[test]
fn test_multi_window_records_reserve_delta_once_per_round() {
    let mut eng = TemporalAccumulationStoreCluster::new();
    let mut fw = FiveWindowAccumulator::new(16);
    eng.evaluate_five_windows_and_10d(
        &mut fw,
        &[10, 20, 30, 40],
        1,
        1_000,
        0.01,
        0.02,
        0.05,
        0,
        1,
        1,
        true,
    );
    assert_eq!(
        fw.get_window_total(TemporalZoomLevel::MediumTermEpochs),
        SignedU256::from_i128(1_000)
    );
}

#[test]
fn test_map_elites_persists_missions_4d_roundtrip() {
    let mut arch = MapElitesArchive::default();
    let dims = MissionDimensions {
        protocol_version: "v2".to_string(),
        defect_triplet: ["A1".to_string(), "E1".to_string(), "F1".to_string()],
        object_mapping_digest: "obj_digest_1".to_string(),
        type_seed_digest: "type_seed_1".to_string(),
    };
    let desc = BehaviorDescriptor {
        state_channel: 2,
        object_depth: 1,
        temporal_window: 0,
    };
    let trace = ParetoTrace {
        trace_id: "TRACE-PKG75".to_string(),
        ptb_commands: vec!["pool::swap".to_string()],
        fitness: MapElitesFitness {
            edge_coverage: 42,
            novel_states: 5,
            invariant_drift: 0.1,
            reproducibility_rate: 1.0,
            gas_cost_inverted: -100.0,
        },
        scalar_score: 0.75,
    };
    arch.insert_4d_mission(dims.clone(), desc, trace);
    let snap = arch.to_top_k_json(8);
    let restored = MapElitesArchive::from_json(&snap).expect("restore archive");
    assert_eq!(restored.pareto_frontier_for_mission(&dims).len(), 1);
    assert_eq!(
        restored.pareto_frontier_for_mission(&dims)[0].trace_id,
        "TRACE-PKG75"
    );
}

#[test]
fn test_bit_vector_projection_edges_and_reachability() {
    let mut bv = BitVectorProjection::new(5);
    assert!(bv.set_edge(0, 1));
    assert!(bv.set_edge(1, 3));
    assert!(bv.set_edge(3, 4));
    assert_eq!(bv.edge_count, 3);
    assert!(bv.has_edge(0, 1));
    assert!(bv.is_reachable(0, 4));
    assert!(!bv.is_reachable(4, 0));
    assert!(!bv.is_reachable(0, 2));
}

#[test]
fn test_skry_severity_tag_exit1_classified_as_completed_rule_hit() {
    use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
    let sample_out = "\n[LOW][orphan-event][/srv/shadow/ref/move_targets/cetus_clmm/sources/partner.move:53:5] in function 'cetusclmm::partner::CreatePartnerEvent'\n";
    assert!(VmExecutionBridge::skry_output_has_rule_violations(sample_out, ""));
    let tmp = std::env::temp_dir();
    assert_eq!(
        VmExecutionBridge::classify_skry_exit_with_stdout(1, &tmp, sample_out, ""),
        0
    );
}
