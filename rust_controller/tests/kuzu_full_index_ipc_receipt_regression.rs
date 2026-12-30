//! Isolated full-index lookup -> per-target IPC receipt regression (no production Kuzu DB).

use shadow_rust_controller::kuzu_cache::{KuzuHintCache, KuzuReadOutcome};
use shadow_rust_controller::storage_router::{StorageRouter, StorageRouterConfig};
use std::path::PathBuf;

struct TmpFixture(PathBuf);

impl TmpFixture {
    fn new() -> Self {
        let unique = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .expect("clock")
            .as_nanos();
        let path = std::env::temp_dir().join(format!(
            "shadow_kuzu_ipc_receipt_{}_{}",
            std::process::id(),
            unique
        ));
        std::fs::create_dir(&path).expect("create isolated fixture directory");
        Self(path)
    }
}

impl Drop for TmpFixture {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

#[test]
fn complete_index_lookup_and_ipc_stamp_track_digest_drift_and_withdrawal() {
    let tmp = TmpFixture::new();
    let index = tmp.0.join("kuzu_l2_w1_w10_index.json");
    let summary = tmp.0.join("kuzu_l2_summary.json");
    let status = tmp.0.join("movy_l0_l9_status.json");
    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.0.clone(),
        sophia_db_path: tmp.0.join("sophia.db"),
        cognee_feedback_path: tmp.0.join("cognee.json"),
        ipc_dir: Some(tmp.0.clone()),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..StorageRouterConfig::default()
    });
    let mut cache = KuzuHintCache::new(index.clone());
    std::fs::write(
        &index,
        r#"{"corpus_sha256":"fixture-a","stats":{"index_complete":true,"query_pages_truncated":[]},"by_target":{"pool::swap":["W1:checked_shlw"]}}"#,
    )
    .unwrap();
    std::fs::write(&summary, r#"{"corpus_sha256":"fixture-a"}"#).unwrap();
    std::fs::write(
        &status,
        r#"{"index_status":"COMPLETE","kuzu_index_complete":true}"#,
    )
    .unwrap();

    for expected in [KuzuReadOutcome::FreshIndex, KuzuReadOutcome::CachedL2] {
        let lookup = cache.lookup_w1_w10_hints(&router, "pool", "swap");
        assert_eq!(lookup.outcome, expected);
        assert_eq!(lookup.hints, ["W1:checked_shlw"]);
        let receipt = router
            .stamp_kuzu_read_outcome_in_control(
                "fixture_target",
                lookup.outcome,
                &lookup.source_detail,
            )
            .unwrap();
        let readback: serde_json::Value =
            serde_json::from_slice(&std::fs::read(receipt).unwrap()).unwrap();
        assert_eq!(readback["kuzu_read_outcome"], expected.as_str());
        assert_eq!(readback["kuzu_index_complete"], true);
        assert!(readback["kuzu_source_detail"]
            .as_str()
            .unwrap()
            .contains("shm_index"));
    }

    // Keep the complete index in place but rotate the summary revision: the cached
    // result must not be reused and its per-target receipt must become incomplete.
    std::fs::write(&summary, r#"{"corpus_sha256":"fixture-b"}"#).unwrap();
    let drift = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert_eq!(drift.outcome, KuzuReadOutcome::IndexUnavailableFailClosed);
    assert!(drift.hints.is_empty());
    assert!(drift
        .source_detail
        .contains("kuzu_summary_index_corpus_sha256_mismatch"));
    let receipt = router
        .stamp_kuzu_read_outcome_in_control("fixture_target", drift.outcome, &drift.source_detail)
        .unwrap();
    let readback: serde_json::Value =
        serde_json::from_slice(&std::fs::read(receipt).unwrap()).unwrap();
    assert_eq!(readback["kuzu_read_outcome"], "IndexUnavailableFailClosed");
    assert_eq!(readback["kuzu_index_complete"], false);

    // Withdrawal also rejects the still-present index, without opening a Kuzu DB.
    std::fs::write(&summary, r#"{"corpus_sha256":"fixture-a"}"#).unwrap();
    std::fs::write(
        &status,
        r#"{"index_status":"WITHDRAWN_FAIL_CLOSED","kuzu_index_complete":false}"#,
    )
    .unwrap();
    let withdrawn = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert_eq!(
        withdrawn.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );
    assert!(withdrawn.hints.is_empty());
    assert!(withdrawn
        .source_detail
        .contains("kuzu_index_withdrawn_fail_closed"));
    let receipt = router
        .stamp_kuzu_read_outcome_in_control(
            "fixture_target",
            withdrawn.outcome,
            &withdrawn.source_detail,
        )
        .unwrap();
    let readback: serde_json::Value =
        serde_json::from_slice(&std::fs::read(receipt).unwrap()).unwrap();
    assert_eq!(readback["kuzu_read_outcome"], "IndexUnavailableFailClosed");
    assert_eq!(readback["kuzu_index_complete"], false);
}
