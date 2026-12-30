//! Offline PKG-24A feedback-loop regression tests. No gateway, VM, DB or cloud calls.
#[path = "../src/main.rs"]
mod controller;

use shadow_rust_controller::accumulation_engine::{
    AccumulationTracker, HiddenAttackPattern, TemporalZoomLevel,
};
use shadow_rust_controller::multi_protocol_aggregator::record_live_accumulation_round;
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;

#[test]
fn tvf_rows_steer_only_known_4d_audit_targets_and_empty_keeps_fallback() {
    let seeds = vec![
        ConcreteExecutionSeed4D::new_canonical("Cetus_CLMM", "pool", "swap", "digest-a", 1, 4, 4),
        ConcreteExecutionSeed4D::new_canonical(
            "NAVI_Prime",
            "market",
            "borrow",
            "digest-b",
            1,
            5,
            5,
        ),
    ];
    let rows = vec![
        serde_json::json!({"cross_protocol_chain":{"v":"Cetus_CLMM > unknown"},"p_bounty_score":{"v":"0.91"}}),
    ];
    let selected = controller::prioritized_4d_audit_targets(&rows, &seeds);
    assert_eq!(selected, vec!["Cetus_CLMM::pool::swap"]);
    assert!(controller::prioritized_4d_audit_targets(&[], &seeds).is_empty());
    assert!(controller::prioritized_4d_audit_targets(
        &[serde_json::json!({"cross_protocol_chain":"NAVI_Prime", "p_bounty_score":0.1})],
        &seeds
    )
    .is_empty());
}

#[test]
fn production_round_tracker_accumulates_only_confirmed_observations_across_rounds() {
    let mut tracker =
        AccumulationTracker::new(TemporalZoomLevel::ShortTermCheckpoints, "audit-rounds");
    assert!(!record_live_accumulation_round(&mut tracker, None));
    let mut replay: shadow_rust_controller::parallax_fork::ParallaxReplayReport =
        serde_json::from_value(serde_json::json!({
            "mission_id":"offline", "fork_snapshot_sha256":"fixture", "checkpoints_replayed":2,
            "protocols_evaluated":[], "oracles_evaluated":[], "simulated_oracle_lag_ms":0,
            "total_anomalous_extraction_usd":0.001, "observations":[], "reproduced_on_fork":true,
            "temporal_window":"fixture", "status":"fixture", "grpc_streaming_active":false,
            "grpc_endpoint_used":"offline", "timestamp":"fixture"
        }))
        .expect("parallax fixture schema");
    assert!(record_live_accumulation_round(&mut tracker, Some(&replay)));
    assert!(record_live_accumulation_round(&mut tracker, Some(&replay)));
    assert_eq!(tracker.net_accumulated_extraction_exact_mist(), 2_000_000);
    replay.reproduced_on_fork = false;
    assert!(!record_live_accumulation_round(&mut tracker, Some(&replay)));
    assert_eq!(tracker.net_accumulated_extraction_exact_mist(), 2_000_000);
    assert!(!tracker
        .detected_patterns
        .contains(&HiddenAttackPattern::MicroDrain));
}

#[test]
fn stagnation_packet_offline_and_opt_out_keep_deterministic_property_spec() {
    let packet = shadow_rust_controller::trigger_engine::TriggerEngine::default()
        .build_minimal_ai_context_packet(
            "DEFENSIVE_INVARIANT_AUDIT",
            "Cetus_CLMM::pool::swap",
            vec![],
            None,
            vec!["new_edges_delta=0".into()],
            "JSON: invariant_template, oracle_parameters",
        );
    let bridge = shadow_model_router::OpenClawSolBridge::with_custom_script(
        std::env::temp_dir().join("pkg24a_nonexistent_openclaw_bridge_script.ps1"),
    );
    let timeout = std::time::Duration::from_millis(200);
    assert!(controller::stagnant_invariant_template_hint(
        &packet, true, 0, false, timeout, &bridge
    )
    .is_none());
    assert!(controller::stagnant_invariant_template_hint(
        &packet, false, 1, true, timeout, &bridge
    )
    .is_none());
    assert!(
        controller::stagnant_invariant_template_hint(&packet, true, 0, true, timeout, &bridge)
            .is_none()
    );
}
