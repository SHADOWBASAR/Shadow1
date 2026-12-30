//! PKG-22A Consumer Fail-Closed (`F-A..F-D`) & UCB/Bayes Single-Source Harmony Regression Suite.
//!
//! Covers all 4 negative counterexamples from `docs/reports/2026-11-22-consumer-gap-execution-plan.md`
//! (verified RED on HEAD `7ffc45a` before the fix) plus their positive fixtures and UCB/Bayes constants.

use shadow_rust_controller::kuzu_cache::{KuzuHintCache, KuzuReadOutcome};
use shadow_rust_controller::scheduler::{
    canonical_two_witness_posterior, Ucb1Bandit, CANONICAL_BAYES_FPR, CANONICAL_BAYES_PRIOR,
    CANONICAL_BAYES_TPR, CANONICAL_GATE_B_POSTERIOR_THRESHOLD,
    CANONICAL_REWARD_WEIGHT_COST_PENALTY, CANONICAL_REWARD_WEIGHT_COVERAGE,
    CANONICAL_REWARD_WEIGHT_NOVELTY, CANONICAL_REWARD_WEIGHT_WITNESS, CANONICAL_UCB_GAMMA,
};
use shadow_rust_controller::storage_router::{
    compute_grpc_hydration_digest_sha256, verify_grpc_hydration_receipt, GrpcHydrationReceipt,
    HydratedObjectDigestEntry, PythFeedTelemetry, StorageRouter, StorageRouterConfig,
};

fn unique_tmp_dir(label: &str) -> std::path::PathBuf {
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg22_{}_{}_{}",
        label,
        std::process::id(),
        ts
    ));
    std::fs::create_dir_all(&dir).expect("create temp dir");
    dir
}

#[test]
fn test_pkg22_fa_index_projection_removed_or_missing_while_status_complete_fails_closed() {
    let tmp = unique_tmp_dir("fa");
    let idx_path = tmp.join("kuzu_l2_w1_w10_index.json");
    let status_path = tmp.join("movy_l0_l9_status.json");
    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("sophia.db"),
        cognee_feedback_path: tmp.join("cognee.json"),
        ipc_dir: Some(tmp.clone()),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..StorageRouterConfig::default()
    });

    // Positive fixture: complete index with real projection returns FreshIndex
    std::fs::write(
        &status_path,
        r#"{"index_status": "COMPLETE", "kuzu_index_complete": true}"#,
    )
    .unwrap();
    std::fs::write(
        &idx_path,
        r#"{
            "stats": {"index_complete": true, "query_pages_truncated": []},
            "by_target": {"pool::swap": ["W1:checked_shlw"]}
        }"#,
    )
    .unwrap();
    let mut cache = KuzuHintCache::new(idx_path.clone());
    let ok = cache.lookup_index_strict_fail_closed("pool", "swap");
    assert_eq!(ok.outcome, KuzuReadOutcome::FreshIndex);
    assert_eq!(ok.hints, vec!["W1:checked_shlw".to_string()]);

    // Negative fixture 1 (F-A): projection stripped after successful lookup while stats.index_complete=true
    std::fs::write(
        &idx_path,
        r#"{"stats": {"index_complete": true, "query_pages_truncated": []}}"#,
    )
    .unwrap();
    let stripped = cache.lookup_index_strict_fail_closed("pool", "swap");
    assert_eq!(
        stripped.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );
    assert!(stripped.hints.is_empty());
    let stripped_w = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert_eq!(
        stripped_w.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );

    // Negative fixture 2 (F-A): status says kuzu_index_complete=true, but full index is removed
    std::fs::remove_file(&idx_path).unwrap();
    let split_brain = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert_eq!(
        split_brain.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );
    assert!(split_brain
        .source_detail
        .contains("kuzu_index_status_split_brain_missing"));

    // Negative fixture 3 (F-A): full index truncated to 0 bytes
    std::fs::write(&idx_path, "").unwrap();
    let empty_file = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert_eq!(
        empty_file.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg22_fb_summary_index_corpus_sha256_coherence_enforced_before_cache_hit() {
    let tmp = unique_tmp_dir("fb");
    let idx_path = tmp.join("kuzu_l2_w1_w10_index.json");
    let summary_path = tmp.join("kuzu_l2_summary.json");
    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("sophia.db"),
        cognee_feedback_path: tmp.join("cognee.json"),
        ipc_dir: Some(tmp.clone()),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..StorageRouterConfig::default()
    });

    // Positive fixture: summary & index share corpus_sha256 -> FreshIndex then CachedL2
    std::fs::write(&summary_path, r#"{"corpus_sha256": "deadbeef01"}"#).unwrap();
    std::fs::write(
        &idx_path,
        r#"{
            "corpus_sha256": "deadbeef01",
            "stats": {"index_complete": true, "query_pages_truncated": []},
            "by_target": {"pool::swap": ["W1:checked_shlw"]}
        }"#,
    )
    .unwrap();
    let mut cache = KuzuHintCache::new(idx_path.clone());
    assert_eq!(
        cache
            .lookup_index_strict_fail_closed("pool", "swap")
            .outcome,
        KuzuReadOutcome::FreshIndex
    );
    assert_eq!(
        cache
            .lookup_index_strict_fail_closed("pool", "swap")
            .outcome,
        KuzuReadOutcome::CachedL2
    );

    // Negative fixture (F-B): swap ONLY summary corpus_sha256 -> must invalidate CachedL2 & fail closed!
    std::fs::write(&summary_path, r#"{"corpus_sha256": "cafebabe99"}"#).unwrap();
    let mismatch_strict = cache.lookup_index_strict_fail_closed("pool", "swap");
    assert_eq!(
        mismatch_strict.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );
    assert!(mismatch_strict
        .source_detail
        .contains("kuzu_summary_index_corpus_sha256_mismatch"));
    assert!(cache.lookup_index_only("pool", "swap").is_none());
    let mismatch_full = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert_eq!(
        mismatch_full.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg22_fc_hydration_receipt_digest_bound_to_checkpoint_rpc_and_sorted_objects() {
    let tmp = unique_tmp_dir("fc");
    let objs = vec![
        HydratedObjectDigestEntry {
            object_id: "0x0000000000000000000000000000000000000000000000000000000000000006"
                .to_string(),
            version: 100,
            digest: "DigClock111".to_string(),
        },
        HydratedObjectDigestEntry {
            object_id: "0x0000000000000000000000000000000000000000000000000000000000000002"
                .to_string(),
            version: 1,
            digest: "DigSui222".to_string(),
        },
    ];
    let digest_71231 = compute_grpc_hydration_digest_sha256(71_231, "http://127.0.0.1:9005", &objs);

    // Determinism & order-independence check matching prepare.rs:248-269
    let mut reversed = objs.clone();
    reversed.reverse();
    assert_eq!(
        digest_71231,
        compute_grpc_hydration_digest_sha256(71_231, "http://127.0.0.1:9005", &reversed)
    );

    // Positive fixture: authentic receipt at cp=71231 passes with zero drift warnings
    let valid_receipt = GrpcHydrationReceipt {
        checkpoint: 71_231,
        rpc_url: "http://127.0.0.1:9005".to_string(),
        source_mode: "LOCAL_GRPC_HYDRATED".to_string(),
        hydrated_count: objs.len(),
        requested_count: objs.len(),
        hydration_digest_sha256: digest_71231.clone(),
        timestamp_utc: "2026-11-22T14:00:00Z".to_string(),
        hydrated_objects: objs.clone(),
    };
    std::fs::write(
        tmp.join("grpc_hydration_receipt.json"),
        serde_json::to_string_pretty(&valid_receipt).unwrap(),
    )
    .unwrap();
    let ok = verify_grpc_hydration_receipt(&tmp, 71_231);
    assert!(ok.present && ok.matched_checkpoint && ok.digest_valid);
    assert!(ok.drift_warning.is_none());

    // Negative fixture 1 (F-C): relabeled checkpoint 71231 -> 71232 with unchanged digest MUST FAIL!
    let mut relabeled = valid_receipt.clone();
    relabeled.checkpoint = 71_232;
    std::fs::write(
        tmp.join("grpc_hydration_receipt.json"),
        serde_json::to_string_pretty(&relabeled).unwrap(),
    )
    .unwrap();
    let bad_relabel = verify_grpc_hydration_receipt(&tmp, 71_232);
    assert!(
        !bad_relabel.digest_valid,
        "Relabeled checkpoint must fail digest verification"
    );
    assert!(!bad_relabel.matched_checkpoint);
    assert!(bad_relabel
        .drift_warning
        .as_deref()
        .unwrap_or("")
        .contains("HYDRATION_DIGEST_PREIMAGE_MISMATCH"));

    // Negative fixture 2 (F-C): hydrated_count > 0 with missing hydrated_objects preimage MUST FAIL!
    let mut missing_preimage = valid_receipt;
    missing_preimage.hydrated_objects.clear();
    std::fs::write(
        tmp.join("grpc_hydration_receipt.json"),
        serde_json::to_string_pretty(&missing_preimage).unwrap(),
    )
    .unwrap();
    let bad_missing = verify_grpc_hydration_receipt(&tmp, 71_231);
    assert!(!bad_missing.digest_valid);
    assert!(!bad_missing.matched_checkpoint);
    assert!(bad_missing
        .drift_warning
        .as_deref()
        .unwrap_or("")
        .contains("MISSING_HYDRATED_OBJECTS_PREIMAGE"));

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg22_fd_pyth_hermes_without_signed_vaa_or_feeds_is_unusable() {
    if std::env::var("SHADOW_PYTH_VAA_HEX")
        .ok()
        .is_some_and(|v| PythFeedTelemetry::is_valid_signed_vaa_hex(&v))
    {
        return;
    }

    let tmp = unique_tmp_dir("fd");

    // Negative fixture 1 (F-D): bare status HERMES_VERIFIED_VAA + vaa_verified=true without VAA/feeds/freshness
    std::fs::write(
        tmp.join("pyth_feed_telemetry.json"),
        r#"{"status": "HERMES_VERIFIED_VAA", "vaa_verified": true}"#,
    )
    .unwrap();
    let bare = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert!(
        bare.feed_ids.is_empty(),
        "F-D: must NEVER inject 4 default feed IDs when missing"
    );
    assert_eq!(bare.freshness_epoch_ms, 0);
    assert!(!bare.vaa_verified);
    assert!(!bare.is_price_usable());

    // Negative fixture 2 (F-D): dummy 8-byte VAA 504e415501000000 with feed_ids must stay unusable
    std::fs::write(
        tmp.join("pyth_feed_telemetry.json"),
        r#"{
            "status": "HERMES_VERIFIED_VAA",
            "vaa_verified": true,
            "vaa_hex": "504e415501000000",
            "feed_ids": ["0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"],
            "freshness_epoch_ms": 1793923544000
        }"#,
    )
    .unwrap();
    let dummy_vaa = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert!(!dummy_vaa.is_price_usable());

    std::fs::write(
        tmp.join("pyth_feed_telemetry.json"),
        serde_json::json!({
            "status": "HERMES_VERIFIED_VAA", "vaa_verified": true,
            "observed_price_usd": 2.5,
            "feed_ids": {"SUI/USD": "0xsui"}, "freshness_epoch_ms": 123u64
        })
        .to_string(),
    )
    .unwrap();
    assert!(!PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794).is_price_usable());

    // Negative fixture 3 (F-D): AUTH_REQUIRED_401 stays unusable
    std::fs::write(
        tmp.join("pyth_feed_telemetry.json"),
        r#"{"status": "AUTH_REQUIRED_401", "vaa_verified": false}"#,
    )
    .unwrap();
    let auth401 = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert!(!auth401.is_price_usable());

    // Positive fixture (F-D): genuine >=128-hex signed VAA + feed_ids + freshness_epoch_ms > 0 is usable
    let mut wormhole = vec![0u8; 6 + 66 + 51];
    wormhole[0] = 1;
    wormhole[5] = 1;
    wormhole[6] = 7;
    let real_vaa_hex: String = wormhole.iter().map(|b| format!("{b:02x}")).collect();
    std::fs::write(
        tmp.join("pyth_feed_telemetry.json"),
        serde_json::json!({
            "status": "HERMES_VERIFIED_VAA",
            "vaa_verified": true,
            "vaa_hex": real_vaa_hex,
            "feed_ids": ["0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"],
            "freshness_epoch_ms": 1_793_923_544_000u64,
            "checkpoint": 341_905_794u64
        })
        .to_string(),
    )
    .unwrap();
    let full_vaa = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert!(full_vaa.vaa_verified);
    assert!(full_vaa.is_price_usable());
    assert!(!PythFeedTelemetry::is_valid_signed_vaa_hex(
        &"ab".repeat(64)
    ));
    let mut pnau = b"PNAU".to_vec();
    pnau.extend_from_slice(&[1, 0, 0]);
    pnau.extend_from_slice(&wormhole);
    let pnau_hex: String = pnau.iter().map(|b| format!("{b:02x}")).collect();
    assert!(PythFeedTelemetry::is_valid_signed_vaa_hex(&pnau_hex));
    std::fs::write(
        tmp.join("pyth_feed_telemetry.json"),
        serde_json::json!({
            "status": "HERMES_VERIFIED_VAA", "vaa_verified": true,
            "vaa_hex": pnau_hex, "feed_ids": {"SUI/USD": "0xsui"},
            "freshness_epoch_ms": 123u64
        })
        .to_string(),
    )
    .unwrap();
    assert!(PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794).is_price_usable());

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg22_fd_pyth_dict_feed_ids_epoch_ms_fallback_and_fail_closed() {
    if std::env::var("SHADOW_PYTH_VAA_HEX")
        .ok()
        .is_some_and(|v| PythFeedTelemetry::is_valid_signed_vaa_hex(&v))
    {
        return;
    }
    let tmp = unique_tmp_dir("fd_dict");
    let path = tmp.join("pyth_feed_telemetry.json");
    std::fs::write(
        &path,
        serde_json::json!({
            "status": "ONCHAIN_CHECKPOINT_341905794",
            "checkpoint": 341_905_794u64,
            "feed_ids": {
                "SUI/USD": "  0xsui ", "USDC/USD": "0xusdc",
                "alias": "0xsui", "empty": "  ", "invalid": 123
            },
            "epoch_ms": 1_793_923_544_000u64
        })
        .to_string(),
    )
    .unwrap();
    let positive = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert_eq!(positive.feed_ids, ["0xsui", "0xusdc"]);
    assert_eq!(positive.freshness_epoch_ms, 1_793_923_544_000);
    assert!(
        !positive.is_price_usable(),
        "missing object ID and observed price"
    );

    // A dict containing no non-empty string values must not fabricate feed IDs.
    std::fs::write(
        &path,
        serde_json::json!({
            "status": "ONCHAIN_CHECKPOINT_341905794",
            "checkpoint": 341_905_794u64,
            "feed_ids": {"empty": "  ", "number": 123, "null": null},
            "epoch_ms": 1_793_923_544_000u64
        })
        .to_string(),
    )
    .unwrap();
    let no_feeds = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert!(no_feeds.feed_ids.is_empty());
    assert!(!no_feeds.is_price_usable());

    // Valid dict values without either timestamp field still fail closed.
    std::fs::write(
        &path,
        serde_json::json!({
            "status": "ONCHAIN_CHECKPOINT_341905794",
            "checkpoint": 341_905_794u64,
            "feed_ids": {"SUI/USD": "0xsui"}
        })
        .to_string(),
    )
    .unwrap();
    let no_epoch = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert_eq!(no_epoch.feed_ids, ["0xsui"]);
    assert_eq!(no_epoch.freshness_epoch_ms, 0);
    assert!(!no_epoch.is_price_usable());

    // Array producers remain supported under the same deterministic normalization.
    std::fs::write(
        &path,
        serde_json::json!({
            "status": "ONCHAIN_CHECKPOINT_341905794",
            "checkpoint": 341_905_794u64,
            "feed_ids": ["0xusdc", "0xsui", "0xsui", " ", false],
            "epoch_ms": 1_793_923_544_000u64
        })
        .to_string(),
    )
    .unwrap();
    let array = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert_eq!(array.feed_ids, positive.feed_ids);
    assert!(!array.is_price_usable());
    std::fs::write(
        &path,
        serde_json::json!({
            "status": "ONCHAIN_PYTH_PRICE_INFO", "checkpoint": 341_905_794u64,
            "feed_ids": {"SUI/USD": "0xsui"}, "freshness_epoch_ms": 123u64,
            "price_info_object_id": "0x123", "observed_price_usd": 2.5
        })
        .to_string(),
    )
    .unwrap();
    assert!(PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794).is_price_usable());
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg22_ucb_and_bayes_single_source_constants_harmony() {
    assert!((CANONICAL_UCB_GAMMA - 0.95).abs() < 1e-12);
    assert!((Ucb1Bandit::default().discount_factor - CANONICAL_UCB_GAMMA).abs() < 1e-12);
    assert!((CANONICAL_REWARD_WEIGHT_COVERAGE - 0.35).abs() < 1e-12);
    assert!((CANONICAL_REWARD_WEIGHT_NOVELTY - 0.25).abs() < 1e-12);
    assert!((CANONICAL_REWARD_WEIGHT_WITNESS - 0.30).abs() < 1e-12);
    assert!((CANONICAL_REWARD_WEIGHT_COST_PENALTY - (-0.10)).abs() < 1e-12);
    assert!((CANONICAL_BAYES_PRIOR - 0.15).abs() < 1e-12);
    assert!((CANONICAL_BAYES_TPR - 0.90).abs() < 1e-12);
    assert!((CANONICAL_BAYES_FPR - 0.10).abs() < 1e-12);
    let post = canonical_two_witness_posterior();
    assert!(
        post >= CANONICAL_GATE_B_POSTERIOR_THRESHOLD && (post - 0.9346153846153846).abs() < 1e-9,
        "Canonical 2-witness Bayes posterior mismatch: {}",
        post
    );
}

#[test]
fn test_pkg54_pyth_telemetry_onchain_object_id_roundtrip_preservation() {
    let tmp = unique_tmp_dir("pkg54_pyth_roundtrip");
    let path = tmp.join("pyth_feed_telemetry.json");

    // Producer writes onchain telemetry with price_info_object_id
    std::fs::write(
        &path,
        serde_json::json!({
            "status": "ONCHAIN_PYTH_PRICE_INFO",
            "checkpoint": 341_905_794u64,
            "feed_ids": ["0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"],
            "freshness_epoch_ms": 1_793_923_544_000u64,
            "price_info_object_id": "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
            "observed_price_usd": 0.80864996
        })
        .to_string(),
    )
    .unwrap();

    // 1. Initial resolution from IPC
    let resolved = PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, None, 341_905_794);
    assert!(resolved.is_price_usable());
    assert_eq!(
        resolved.onchain_object_id.as_deref(),
        Some("0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab")
    );

    // 2. Serialize into movy_control payload (like storage_router::write_movy_control_json)
    let serialized_json = serde_json::to_value(&resolved).expect("must serialize");
    assert_eq!(
        serialized_json
            .get("onchain_object_id")
            .and_then(|v| v.as_str()),
        Some("0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab")
    );

    // 3. Second iteration: read existing_control with the serialized pyth_feed_telemetry
    let control_doc = serde_json::json!({
        "pyth_feed_telemetry": serialized_json
    });
    // Remove the original pyth_feed_telemetry.json to force resolution exclusively from existing_control!
    let _ = std::fs::remove_file(&path);

    let roundtripped =
        PythFeedTelemetry::resolve_from_ipc_or_env(&tmp, Some(&control_doc), 341_905_794);
    assert!(
        roundtripped.is_price_usable(),
        "Must remain usable across daemon iterations without falling back to PYTH_TELEMETRY_MISSING"
    );
    assert_eq!(roundtripped.status, "ONCHAIN_PYTH_PRICE_INFO");
    assert_eq!(
        roundtripped.onchain_object_id.as_deref(),
        Some("0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab")
    );
    assert_eq!(roundtripped.observed_price_usd, Some(0.80864996));

    let _ = std::fs::remove_dir_all(&tmp);
}
