use shadow_rust_controller::accumulation_engine::{
    AccumulationTracker, FiveWindowAccumulator, SignedU256, TemporalZoomLevel,
};
use shadow_rust_controller::result_schema::{
    compute_two_witness_posterior, GateAQuarantineReason, StrictGateVerdict,
};
use shadow_rust_controller::scheduler::{
    compute_measured_reward, AntiLoopCircuitBreaker, CircuitBreakerStatus, ToolArm, Ucb1Bandit,
    Ucb1BiTelemetryRow,
};
use shadow_rust_controller::scheduler_mmode::{
    BehaviorDescriptor, CampaignState, DirichletMarkovPolicy, MapElitesArchive, MapElitesFitness,
    MarkovCampaignMachine, MissionDimensions, ParetoTrace,
};

#[test]
fn feedback_never_manufactures_executions_and_resets_per_target() {
    let mut bandit = Ucb1Bandit::default();
    bandit.update_reward(ToolArm::MovyFuzzer, 1.0);
    let reserve = bandit.reserve_pulls;
    bandit.apply_cognee_fp_penalty(ToolArm::MovyFuzzer, 3);
    assert_eq!(bandit.total_steps, 1);
    assert_eq!(bandit.reserve_pulls, reserve);
    assert_eq!(bandit.arms[&ToolArm::MovyFuzzer].pulls, 1);
    assert_eq!(bandit.cognee_penalty_offset[&ToolArm::MovyFuzzer], -0.4);
    bandit.reset_feedback_for_new_target();
    assert!(bandit.cognee_penalty_offset.is_empty());
}

#[test]
fn discounted_statistics_decay_on_real_observations_only() {
    let mut bandit = Ucb1Bandit::default();
    bandit.update_reward(ToolArm::MovyFuzzer, 1.0);
    bandit.update_reward(ToolArm::Z3Cvc5Smt, 0.0);
    assert!((bandit.arms[&ToolArm::MovyFuzzer].discounted_pulls - 0.95).abs() < 1e-10);
    assert_eq!(bandit.arms[&ToolArm::MovyFuzzer].pulls, 1);
}

#[test]
fn breaker_requires_prior_comparable_observation_and_resets() {
    let mut breaker = AntiLoopCircuitBreaker::default();
    assert_eq!(
        breaker.record_step(ToolArm::MovyFuzzer, 0.0, Some("error".into())),
        CircuitBreakerStatus::Normal
    );
    assert_eq!(
        breaker.record_step(ToolArm::MovyFuzzer, 0.0, Some("error".into())),
        CircuitBreakerStatus::Warning
    );
    assert_eq!(
        breaker.record_step(ToolArm::MovyFuzzer, 0.0, Some("error".into())),
        CircuitBreakerStatus::Tripped
    );
    breaker.reset_for_new_target();
    assert_eq!(
        breaker.record_step(ToolArm::MovyFuzzer, 0.0, None),
        CircuitBreakerStatus::Normal
    );
}

#[test]
fn campaign_cannot_jump_to_success_or_mutate_on_rejected_transition() {
    let mut machine = MarkovCampaignMachine::new("fixture");
    assert!(machine.transition(CampaignState::S8AcceptedBounty).is_err());
    assert_eq!(machine.step_count, 0);
    assert_eq!(machine.current_state, CampaignState::S0Idle);
    for state in [
        CampaignState::S1Mapped,
        CampaignState::S2PropertySynthesized,
        CampaignState::S3MultiToolRunning,
        CampaignState::S4AnomalyFlagged,
        CampaignState::S5ForkSimulation,
        CampaignState::S6IndependentCheck,
        CampaignState::S8AcceptedBounty,
    ] {
        machine.transition(state).unwrap();
    }
    assert!(machine.transition(CampaignState::S7NegativeCache).is_err());
}

#[test]
fn accumulation_overflow_is_atomic_and_net_uses_wider_intermediate() {
    let mut tracker = AccumulationTracker::new(TemporalZoomLevel::IntraPtb, "fixture");
    tracker
        .try_record_step(i64::MAX, i64::MIN, i64::MIN, 0)
        .unwrap();
    assert_eq!(
        tracker.net_accumulated_extraction_exact_mist(),
        i64::MAX as i128 - 2 * i64::MIN as i128
    );
    assert!(tracker.try_record_step(1, 0, 0, 1).is_err());
    assert_eq!(tracker.delta_value_mist, i64::MAX);
    assert_eq!(tracker.rounding_remainder_sum, 0);
}

#[test]
fn test_signed_u256_exact_math_and_shift_bounds() {
    let z = SignedU256::zero();
    assert!(z.is_zero());
    assert_eq!(z.to_i128_saturating(), 0);

    let pos = SignedU256::from_i128(1_000_000);
    let neg = SignedU256::from_i128(-500_000);
    assert!(!pos.negative);
    assert!(neg.negative);

    // Addition pos + neg = +500,000
    let sum = pos.checked_add(&neg).expect("checked_add pos + neg");
    assert_eq!(sum.to_i128_saturating(), 500_000);

    // Subtraction neg - pos = -1,500,000
    let sub = neg.checked_sub(&pos).expect("checked_sub neg - pos");
    assert_eq!(sub.to_i128_saturating(), -1_500_000);

    // Test values > i64::MAX
    let large_val = SignedU256::from_u256_limbs([u64::MAX, 1, 0, 0]);
    assert!(!large_val.exceeds_u192_shift_bound());
    let large_add = large_val
        .checked_add(&SignedU256::from_u256_limbs([1, 0, 0, 0]))
        .expect("checked_add large");
    assert_eq!(large_add.limbs[0], 0);
    assert_eq!(large_add.limbs[1], 2);

    // Test Cetus checked_shlw bound: limbs[3] != 0 implies X >= 2^192
    let bound_exceeded = SignedU256::from_u256_limbs([0, 0, 0, 1]);
    assert!(bound_exceeded.exceeds_u192_shift_bound());

    let bound_ok = SignedU256::from_u256_limbs([u64::MAX, u64::MAX, u64::MAX, 0]);
    assert!(!bound_ok.exceeds_u192_shift_bound());

    // Test Q64.64 right shift and low-64 remainder
    let q64_input = SignedU256::from_u256_limbs([12345, 999, 0, 0]);
    let (int_part, rem) = q64_input.q64_64_integer_and_rem();
    assert_eq!(rem, 12345);
    assert_eq!(int_part.limbs[0], 999);
    assert_eq!(int_part.limbs[1], 0);
}

#[test]
fn test_five_window_accumulator_ring_buffer() {
    let mut acc = FiveWindowAccumulator::default();

    // Canonical zoom levels including CrossVersionUpgradeV1ToVn and MacroDrift30Days
    assert!(acc
        .try_record_step_u256(
            TemporalZoomLevel::IntraPtbAtomic,
            SignedU256::from_i128(1_000)
        )
        .is_ok());
    assert!(acc
        .try_record_step_u256(
            TemporalZoomLevel::ShortTermCheckpoints,
            SignedU256::from_i128(500)
        )
        .is_ok());
    assert!(acc
        .try_record_step_u256(
            TemporalZoomLevel::CrossVersionUpgradeV1ToVn,
            SignedU256::from_i128(-200)
        )
        .is_ok());
    assert!(acc
        .try_record_step_u256(
            TemporalZoomLevel::MacroDrift30Days,
            SignedU256::from_i128(50)
        )
        .is_ok());

    assert_eq!(acc.window_steps(TemporalZoomLevel::IntraPtbAtomic), 1);
    assert_eq!(
        acc.window_steps(TemporalZoomLevel::CrossVersionUpgradeV1ToVn),
        1
    );
    assert_eq!(acc.window_steps(TemporalZoomLevel::MacroDrift30Days), 1);

    let net_intra = acc.net_u256_for_window(TemporalZoomLevel::IntraPtbAtomic);
    assert_eq!(net_intra.to_i128_saturating(), 1_000);

    let net_cross = acc.net_u256_for_window(TemporalZoomLevel::CrossVersionUpgradeV1ToVn);
    assert_eq!(net_cross.to_i128_saturating(), -200);
}

#[test]
fn test_map_elites_4d_mission_pareto_frontier() {
    let mut archive = MapElitesArchive::default();

    let dims = MissionDimensions::new(
        "cetus_clmm",
        ["d1".into(), "d2".into(), "d3".into()],
        "pool_shared",
        "42",
    );
    let desc = BehaviorDescriptor {
        state_channel: 1,
        object_depth: 3,
        temporal_window: 2,
    };

    // Candidate 1: baseline non-dominated
    let trace1 = ParetoTrace {
        trace_id: "trace_1".into(),
        ptb_commands: vec!["cetus::swap".into()],
        fitness: MapElitesFitness {
            edge_coverage: 100,
            novel_states: 50,
            invariant_drift: 10.0,
            reproducibility_rate: 1.0,
            gas_cost_inverted: -5.0,
        },
        scalar_score: 1.0,
    };
    let inserted1 = archive.insert_4d_mission(dims.clone(), desc, trace1);
    assert!(inserted1);
    assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 1);

    // Candidate 2: strictly dominated by trace1 on all 5 dimensions
    let trace2 = ParetoTrace {
        trace_id: "trace_2".into(),
        ptb_commands: vec!["cetus::swap".into()],
        fitness: MapElitesFitness {
            edge_coverage: 90,
            novel_states: 40,
            invariant_drift: 8.0,
            reproducibility_rate: 0.8,
            gas_cost_inverted: -10.0,
        },
        scalar_score: 0.5,
    };
    let inserted2 = archive.insert_4d_mission(dims.clone(), desc, trace2);
    assert!(
        !inserted2,
        "Dominated trace should not be inserted into Pareto frontier"
    );
    assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 1);

    // Candidate 3: trade-off (higher novel_states, lower edge_coverage) -> non-dominated!
    let trace3 = ParetoTrace {
        trace_id: "trace_3".into(),
        ptb_commands: vec!["cetus::swap".into(), "cetus::flash_swap".into()],
        fitness: MapElitesFitness {
            edge_coverage: 80,
            novel_states: 70,
            invariant_drift: 10.0,
            reproducibility_rate: 1.0,
            gas_cost_inverted: -5.0,
        },
        scalar_score: 1.0,
    };
    let inserted3 = archive.insert_4d_mission(dims.clone(), desc, trace3);
    assert!(
        inserted3,
        "Trade-off trace must be inserted into Pareto frontier"
    );
    assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 2);
}

#[test]
fn test_dirichlet_markov_fundamental_matrix_and_absorption() {
    let policy = DirichletMarkovPolicy::new(1.0);

    // Verify transition matrix row normalization
    let p = policy.transition_matrix();
    for (i, row) in p.iter().enumerate() {
        let sum: f64 = row.iter().sum();
        assert!((sum - 1.0).abs() < 1e-6, "Row {} sum was {}", i, sum);
    }

    // Solve fundamental matrix N = (I - Q)^-1
    let n = policy
        .fundamental_matrix_n()
        .expect("Fundamental matrix N solvable");
    for i in 0..7 {
        assert!(
            n[i][i] >= 1.0,
            "Expected self-recurrence in N[{}][{}] >= 1.0",
            i,
            i
        );
    }

    // Expected steps to absorption
    let steps = policy
        .expected_steps_to_absorption()
        .expect("Expected steps solvable");
    for s in steps.iter() {
        assert!(
            *s > 0.0,
            "Steps to absorption must be strictly positive: {}",
            s
        );
    }

    // Absorption probabilities B = N * R
    // Row sums of B must equal 1.0 for all transient states S0..S6
    let b = policy
        .absorption_probabilities_b()
        .expect("Absorption probabilities B solvable");
    for (i, row) in b.iter().enumerate() {
        let prob_sum = row[0] + row[1];
        assert!(
            (prob_sum - 1.0).abs() < 1e-6,
            "State S{} absorption probabilities must sum to 1.0, got {}",
            i,
            prob_sum
        );
        assert!(row[0] >= 0.0 && row[0] <= 1.0);
        assert!(row[1] >= 0.0 && row[1] <= 1.0);
    }
}

#[test]
fn test_zero_mock_measured_reward_and_bi_telemetry_row() {
    // Exact reward calculation:
    // 0.35 * (5000 / 10000) = 0.175
    // + 0.25 * (32.0 / 64.0) = 0.125
    // + 0.30 (orthogonal witness)
    // - 0.10 * (500 / 1000) = -0.05
    // - 0.0 (penalty)
    // = 0.55
    let reward = compute_measured_reward(5000, 32.0, true, 500, 1000, 0.0);
    assert!(
        (reward - 0.55).abs() < 1e-6,
        "Expected 0.55, got {}",
        reward
    );

    // Test BI telemetry serialization & append
    let temp_dir = std::env::temp_dir();
    let jsonl_path = temp_dir.join(format!(
        "test_bi_telemetry_{}.jsonl",
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));

    let row = Ucb1BiTelemetryRow {
        run_id: "run_test_001".into(),
        source_revision: "v11.0.0".into(),
        mission_id: "mission_4d_alpha".into(),
        d1_protocol: "navi".into(),
        d2_triplet: "oracle_lag_borrow".into(),
        arm_name: "movy_fuzzer".into(),
        discounted_pulls: 4.85,
        empirical_mean: 0.72,
        exploration_bonus: 0.18,
        cognee_penalty: -0.15,
        ucb_score: 0.75,
        measured_reward: reward,
        coverage_delta_bps: 5000,
        witness_status: "VerifiedTwoWitness".into(),
        duration_ms: 500,
        timestamp_utc: "2026-11-14T12:00:00Z".into(),
        // PKG-165 T1: real-execution binding fields (row appended through the
        // raw legacy writer here; the checked writer is covered by the
        // pkg165_t1_rust_track suite).
        generation: 1,
        package_digest: "0xmath-recovery-test-package".into(),
        real_execution: true,
        exit_code: Some(0),
    };

    row.append_bi_telemetry_jsonl(&jsonl_path)
        .expect("Failed to append telemetry JSONL");

    let content = std::fs::read_to_string(&jsonl_path).expect("Read back JSONL");
    let parsed: serde_json::Value = serde_json::from_str(content.trim()).expect("Parse JSONL");
    assert_eq!(parsed["run_id"], "run_test_001");
    assert_eq!(parsed["arm_name"], "movy_fuzzer");
    let r = parsed["measured_reward"].as_f64().unwrap();
    assert!((r - 0.55).abs() < 1e-6);

    // Clean up temp file
    let _ = std::fs::remove_file(jsonl_path);
}

#[test]
fn test_bayesian_two_witness_posterior_and_gate_a_quarantine() {
    // Prior = 0.15, TPR1 = 0.90, FPR1 = 0.10, TPR2 = 0.90, FPR2 = 0.10
    // L1 = 9.0, L2 = 9.0, Bayes factor = 81.0
    // Posterior = (0.15 * 81) / (0.15 * 81 + 0.85 * 1) = 12.15 / 13.00 = 0.9346153846153846...
    let posterior = compute_two_witness_posterior(0.15, 0.90, 0.10, 0.90, 0.10);
    assert!((posterior - 0.9346153846153846).abs() < 1e-9);
    assert!(
        posterior >= 0.9346,
        "Posterior must meet Gate B threshold >= 93.46%"
    );

    // StrictGateVerdict evaluation:
    // Case 1: Quarantined by Gate A -> Rejected regardless of other gates
    let verdict_quarantined = StrictGateVerdict::evaluate(
        Some(GateAQuarantineReason::LocalInitSharedVersion9),
        posterior,
        false,
        100_000.0,
        0.0,
    );
    assert!(!verdict_quarantined.overall_verified);
    assert!(!verdict_quarantined.gate_a_passed);
    assert!(verdict_quarantined
        .rejection_reason
        .as_ref()
        .unwrap()
        .contains("LocalInitSharedVersion9"));

    // Case 2: Gate B threshold not met
    let verdict_gate_b = StrictGateVerdict::evaluate(
        None, 0.90, // < 0.9346
        false, 5000.0, 0.0,
    );
    assert!(!verdict_gate_b.overall_verified);
    assert!(!verdict_gate_b.gate_b_passed);
    assert!(verdict_gate_b
        .rejection_reason
        .as_ref()
        .unwrap()
        .contains("GATE_B"));

    // Case 3: Gate D tripped
    let verdict_gate_d = StrictGateVerdict::evaluate(
        None, 0.95, true, // tripped
        5000.0, 0.0,
    );
    assert!(!verdict_gate_d.overall_verified);
    assert!(verdict_gate_d.gate_d_circuit_breaker_tripped);
    assert!(verdict_gate_d
        .rejection_reason
        .as_ref()
        .unwrap()
        .contains("GATE_D"));

    // Case 4: Gate C net extraction <= $100
    let verdict_gate_c = StrictGateVerdict::evaluate(
        None, 0.95, false, 150.0, 100.0, // net extraction = 150 - 100 = 50 <= 100.0
    );
    assert!(verdict_gate_c.overall_verified);
    assert!(!verdict_gate_c.gate_c_passed);
    assert!(!verdict_gate_c.economic_bounty_eligible);
    assert!(verdict_gate_c.technical_verified);
    assert_eq!(verdict_gate_c.classification, "TECHNICAL_WITNESS_CONFIRMED");
    assert!(verdict_gate_c.rejection_reason.is_none());

    // Case 5: All gates pass -> Accepted
    let verdict_accepted = StrictGateVerdict::evaluate(
        None, posterior, false, 250.0, 50.0, // net extraction = 200 > 100.0
    );
    assert!(verdict_accepted.overall_verified);
    assert!(verdict_accepted.gate_a_passed);
    assert!(verdict_accepted.gate_b_passed);
    assert!(!verdict_accepted.gate_d_circuit_breaker_tripped);
    assert!(verdict_accepted.gate_c_passed);
    assert_eq!(verdict_accepted.gate_c_net_extraction_usd, 200.0);
    assert!(verdict_accepted.rejection_reason.is_none());
}

#[test]
fn test_load_dynamic_5memory_ring_missions_excludes_test_and_toy_modules() {
    use shadow_rust_controller::search_space_4d::{
        is_production_defi_target, load_dynamic_5memory_ring_missions,
    };

    assert!(!is_production_defi_target(
        "external_frameworks::fat_loop",
        "fat_loop",
        "u128_to_hex_string_fixed_length"
    ));
    assert!(!is_production_defi_target(
        "external_frameworks::mole_oracle",
        "mole_oracle_tests",
        "test_mole_oracle"
    ));
    assert!(!is_production_defi_target(
        "cetus_clmm",
        "tick_math",
        "test_get_tick_at_invalid_upper_sqrt_price"
    ));
    assert!(is_production_defi_target("cetus_clmm", "pool", "swap"));

    let missions = load_dynamic_5memory_ring_missions(std::path::Path::new("."), 796);
    assert!(!missions.is_empty());
    for m in &missions {
        assert!(
            is_production_defi_target(&m.target_protocol, &m.target_module, &m.target_function),
            "non-production or test target leaked into 5-memory-ring missions: {}::{}::{}",
            m.target_protocol,
            m.target_module,
            m.target_function
        );
    }
}

#[tokio::test]
async fn test_storage_router_preserves_negative_cache_across_clean_execution_and_isolates_tests() {
    use shadow_rust_controller::storage_router::{
        DataPlaneMode, StorageRouter, StorageRouterConfig,
    };

    let uniq = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let tmp = std::env::temp_dir().join(format!(
        "shadow_sophia_neg_cache_test_{}_{}",
        std::process::id(),
        uniq
    ));
    let _ = std::fs::remove_dir_all(&tmp);
    std::fs::create_dir_all(tmp.join("memory")).unwrap();

    let cfg = StorageRouterConfig {
        active_mode: DataPlaneMode::KuzuEmbedded,
        base_data_dir: tmp.clone(),
        neo4j_http_url: "http://127.0.0.1:1".to_string(),
        neo4j_bolt_url: "bolt://127.0.0.1:1".to_string(),
        kuzu_db_path: tmp.join("memory/kuzu_db"),
        sophia_db_path: tmp.join("memory/asi_arch_memory.db"),
        cognee_feedback_path: tmp.join("memory/cognee_feedback.json"),
        graphnosis_gai_path: tmp.join("memory/graphnosis.gai"),
        sync_delta_log_path: tmp.join("memory/sync_delta_log.jsonl"),
        latest_bounties_path: tmp.join("memory/latest_bounties.json"),
        ..Default::default()
    };
    let router = StorageRouter::new(cfg.clone());

    // 1. Seed initial FP rejection -> sets negative_cache = 1
    let (ep1, _, _) = router
        .record_daemon_iteration_memory_and_graph_with_digest(
            "TEST-NC-1",
            "PROP-CETUS-SWAP-DT0",
            "Cetus",
            "pool",
            "swap",
            0,
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            0.15,
            0.90,
            "REJECTED_RULE9",
            "0xdigest_v1",
        )
        .await
        .expect("initial negative_cache episode should record");
    assert!(ep1 >= 1);

    let fb1 = router.load_persisted_feedback_state();
    assert_eq!(fb1.refuted_topologies.len(), 1);
    let topo_hash = fb1.refuted_topologies.iter().next().unwrap().clone();
    assert!(router.is_sophia_negative_cached(&topo_hash, "0xdigest_v1"));

    // 2. Subsequent CLEAN_EXECUTION at the SAME package_digest must NOT erase negative_cache=1!
    let _ = router
        .record_daemon_iteration_memory_and_graph_with_digest(
            "TEST-NC-2",
            "PROP-CETUS-SWAP-DT0",
            "Cetus",
            "pool",
            "swap",
            0,
            "Skry_Datalog_CPG",
            "Skry_Datalog_CPG",
            0.40,
            0.85,
            "CLEAN_EXECUTION",
            "0xdigest_v1",
        )
        .await
        .expect("clean execution update should succeed");
    assert!(
        router.is_sophia_negative_cached(&topo_hash, "0xdigest_v1"),
        "negative_cache=1 must survive CLEAN_EXECUTION when package_digest is unchanged"
    );

    // 3. Upgrade / digest change MUST allow resetting negative_cache=0!
    let _ = router
        .record_daemon_iteration_memory_and_graph_with_digest(
            "TEST-NC-3",
            "PROP-CETUS-SWAP-DT0",
            "Cetus",
            "pool",
            "swap",
            0,
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            0.45,
            0.95,
            "CLEAN_EXECUTION",
            "0xdigest_v2_upgraded",
        )
        .await
        .expect("digest-change update should succeed");
    assert!(
        !router.is_sophia_negative_cached(&topo_hash, "0xdigest_v2_upgraded"),
        "negative_cache must reset when package_digest changes"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}
