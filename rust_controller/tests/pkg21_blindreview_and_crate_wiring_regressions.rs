//! PKG-21A OpenClaw Blindreview (#1 & #3) & `shadow-scheduler` / Cycle-1 Cross-Protocol PTB Regressions.

use shadow_rust_controller::cross_protocol_correlator::RollingCrossProtocolWindow;
use shadow_rust_controller::kuzu_cache::{KuzuHintCache, KuzuReadOutcome};
use shadow_rust_controller::multi_protocol_aggregator::MultiProtocolAggregator;
use shadow_rust_controller::parallax_fork::ParallaxForkRunner;
use shadow_rust_controller::storage_router::{
    PythFeedTelemetry, StorageRouter, StorageRouterConfig,
};

fn unique_tmp_dir(label: &str) -> std::path::PathBuf {
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg21_{}_{}_{}",
        label,
        std::process::id(),
        ts
    ));
    std::fs::create_dir_all(&dir).expect("create temp dir");
    dir
}

#[test]
fn test_pkg21_blindreview1_kuzu_worker_read_outcome_never_conflates_empty_ok_with_fail_closed() {
    let tmp = unique_tmp_dir("kuzu_worker_fc");
    let idx_path = tmp.join("kuzu_l2_w1_w10_index.json");
    let status_path = tmp.join("movy_l0_l9_status.json");
    std::fs::write(
        &status_path,
        r#"{"index_status": "WITHDRAWN_FAIL_CLOSED", "kuzu_index_complete": false}"#,
    )
    .unwrap();

    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("sophia.db"),
        cognee_feedback_path: tmp.join("cognee.json"),
        ipc_dir: Some(tmp.clone()),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..StorageRouterConfig::default()
    });
    let mut cache = KuzuHintCache::new(idx_path.clone());
    let res = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert_eq!(res.outcome, KuzuReadOutcome::IndexUnavailableFailClosed);
    assert!(!res.outcome.is_complete_index());

    // Stamping into movy_control_navi_prime.json must record fail-closed outcome & kuzu_index_complete=false
    let stamped_fc = router
        .stamp_kuzu_read_outcome_in_control("navi_prime", res.outcome, &res.source_detail)
        .expect("stamp fail-closed outcome");
    let doc_fc: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&stamped_fc).unwrap()).unwrap();
    assert_eq!(
        doc_fc["kuzu_read_outcome"].as_str(),
        Some("IndexUnavailableFailClosed")
    );
    assert_eq!(doc_fc["kuzu_index_complete"].as_bool(), Some(false));

    // Contrast with FreshIndex(empty): kuzu_index_complete == true
    let stamped_ok = router
        .stamp_kuzu_read_outcome_in_control(
            "navi_prime",
            KuzuReadOutcome::FreshIndex,
            "shm_index:complete",
        )
        .expect("stamp fresh outcome");
    let doc_ok: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&stamped_ok).unwrap()).unwrap();
    assert_eq!(doc_ok["kuzu_read_outcome"].as_str(), Some("FreshIndex"));
    assert_eq!(doc_ok["kuzu_index_complete"].as_bool(), Some(true));

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg21_blindreview3_pyth_telemetry_missing_fails_closed() {
    // Only run env-sensitive assertion when SHADOW_PYTH_VAA_HEX is unset in test runner
    if std::env::var("SHADOW_PYTH_VAA_HEX")
        .ok()
        .is_some_and(|v| PythFeedTelemetry::is_valid_signed_vaa_hex(&v))
    {
        return;
    }

    let tmp = unique_tmp_dir("pyth_missing_fc");

    // 1. No pyth_feed_telemetry.json, no movy_control block, no cache -> MUST FAIL CLOSED
    let missing = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert_eq!(
        missing.status,
        PythFeedTelemetry::STATUS_TELEMETRY_MISSING,
        "Blindreview #3: Missing Pyth telemetry must return PYTH_TELEMETRY_MISSING, never ONCHAIN_CHECKPOINT_341905794"
    );
    assert!(missing.hermes_ready_only);
    assert!(!missing.vaa_verified);
    assert!(!missing.is_price_usable());
    assert!(missing.feed_ids.is_empty());

    // 2. Observed pyth_feed_telemetry.json with AUTH_REQUIRED_401 stays unusable
    std::fs::write(
        tmp.join("pyth_feed_telemetry.json"),
        r#"{
            "status": "AUTH_REQUIRED_401",
            "feed_ids": ["0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"],
            "epoch_ms": 1793923544000,
            "checkpoint": 341905794,
            "vaa_verified": false,
            "hermes_ready_only": true
        }"#,
    )
    .unwrap();
    let auth401 = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert_eq!(auth401.status, PythFeedTelemetry::STATUS_AUTH_REQUIRED_401);
    assert!(!auth401.is_price_usable());

    // 3. Observed pyth_feed_telemetry.json with verified ONCHAIN_CHECKPOINT_341905794 becomes usable
    std::fs::write(
        tmp.join("pyth_feed_telemetry.json"),
        r#"{
            "status": "ONCHAIN_CHECKPOINT_341905794",
            "feed_ids": ["0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"],
            "onchain_object_id": "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37",
            "observed_price_usd": 2.15,
            "epoch_ms": 1793923544000,
            "checkpoint": 341905794,
            "vaa_verified": false,
            "hermes_ready_only": false
        }"#,
    )
    .unwrap();
    let onchain = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert_eq!(
        onchain.status,
        PythFeedTelemetry::STATUS_ONCHAIN_CP_341905794
    );
    assert!(onchain.is_price_usable());

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg21_cycle1_ipc_auto_combos_emit_real_cross_protocol_ptb_seeds() {
    let tmp = unique_tmp_dir("cycle1_cross_ptb");
    std::fs::write(
        tmp.join("movy_control_cetus_clmm.json"),
        r#"{
            "target_name": "cetus_clmm",
            "auto_combos": [
                {
                    "producer_id": "navi_prime_mock::vault::drain",
                    "propagator_id": "shadow_canary::pool::swap",
                    "monetizer_id": "cetus::pool::flash_swap",
                    "priority_hint": 0.99
                },
                {
                    "producer_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::pool::flash_swap",
                    "propagator_id": "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f::lending::borrow",
                    "monetizer_id": "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809::pool::swap_exact_base_for_quote",
                    "priority_hint": 0.91
                }
            ]
        }"#,
    )
    .unwrap();

    let loaded = StorageRouter::load_ipc_auto_combo_candidates(&tmp);
    assert_eq!(
        loaded.len(),
        1,
        "Must filter mock/canary combos and retain real Mainnet AutoCombo"
    );

    // Even with a fresh Cycle-1 empty RollingCrossProtocolWindow, real AutoCombos must emit PTB seeds!
    let empty_window = RollingCrossProtocolWindow::default();
    let seeds_dir = tmp.join("seeds");
    let emitted = MultiProtocolAggregator::synthesize_and_emit_cross_protocol_ptb_seeds(
        &empty_window,
        &loaded,
        &seeds_dir,
        341_905_794,
    );
    assert_eq!(emitted.len(), 1);
    assert!(emitted[0].bcs_ready);
    let seed_doc: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&emitted[0].file_path).unwrap()).unwrap();
    let bcs_bytes =
        ParallaxForkRunner::decode_hex_bytes(seed_doc["tx_bcs_hex"].as_str().unwrap()).unwrap();
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(
        &bcs_bytes
    ));

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg21_shadow_scheduler_discounted_arm_state_readback_scores_fresher_arm_higher() {
    let mut stale_arm = shadow_scheduler::DiscountedUcbArmState::new("Movy_Fuzzer");
    let mut fresh_arm = shadow_scheduler::DiscountedUcbArmState::new("Z3_cvc5_SMT");

    // Stale arm won early, then recorded 0.0; fresh arm won recently
    for _ in 0..3 {
        stale_arm.record_step(true, 0.9, shadow_scheduler::DEFAULT_DISCOUNT_GAMMA);
        fresh_arm.record_step(false, 0.0, shadow_scheduler::DEFAULT_DISCOUNT_GAMMA);
    }
    for _ in 0..5 {
        stale_arm.record_step(true, 0.0, shadow_scheduler::DEFAULT_DISCOUNT_GAMMA);
        fresh_arm.record_step(true, 0.9, shadow_scheduler::DEFAULT_DISCOUNT_GAMMA);
    }
    let total_disc = (stale_arm.discounted_pulls + fresh_arm.discounted_pulls).max(1.0);
    let stale_sc = stale_arm.score(total_disc, std::f64::consts::SQRT_2);
    let fresh_sc = fresh_arm.score(total_disc, std::f64::consts::SQRT_2);
    assert!(
        fresh_sc > stale_sc + 0.05,
        "Fresher discounted arm must outscore stale arm ({:.4} > {:.4})",
        fresh_sc,
        stale_sc
    );
}
