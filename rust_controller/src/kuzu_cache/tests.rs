use super::*;

#[test]
fn test_kuzu_hint_cache_reads_arrow_ipc_stream_primary_before_json_fallback() {
    let tmp = std::env::temp_dir().join(format!("shadow_kuzu_arrow_unit_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    std::fs::create_dir_all(&tmp).unwrap();

    let arrow_path = tmp.join("kuzu_l2_w1_w10.arrow");
    let json_path = tmp.join("kuzu_l2_w1_w10_index.json");
    let stream_bytes = encode_arrow_ipc_utf8_stream(
        &[
            "target",
            "module",
            "protocol",
            "defect_class",
            "w_predicate",
        ],
        &[
            vec![
                "pool::flash_swap",
                "cetus_clmm::pool",
                "cetus",
                "unchecked_sqrt_price",
                "W1:reentrancy_or_flash_callback",
            ],
            vec![
                "lending::borrow",
                "navi_prime::lending",
                "navi",
                "stale_oracle_borrow",
                "W4:oracle_staleness_guard",
            ],
        ],
    );
    std::fs::write(&arrow_path, &stream_bytes).unwrap();

    let router =
        crate::storage_router::StorageRouter::new(crate::storage_router::StorageRouterConfig {
            isolated_mode: true,
            ipc_dir: Some(tmp.clone()),
            ..Default::default()
        });
    let mut cache = KuzuHintCache::new(json_path.clone()).with_arrow_path(arrow_path.clone());
    let first = cache.lookup_w1_w10_hints(&router, "pool", "flash_swap");
    assert_eq!(first.outcome, KuzuReadOutcome::FreshIndex);
    assert!(first.source_detail.starts_with("shm_arrow:"));
    assert!(first
        .hints
        .iter()
        .any(|h| h.contains("W1:reentrancy_or_flash_callback")));

    let second = cache.lookup_w1_w10_hints(&router, "pool", "flash_swap");
    assert_eq!(second.outcome, KuzuReadOutcome::CachedL2);
    assert!(second.source_detail.starts_with("shm_arrow_cache:"));

    std::fs::remove_file(&arrow_path).unwrap();
    std::fs::write(
        &json_path,
        serde_json::json!({
            "by_target": {
                "pool::flash_swap": ["W1:json_fallback_hint"]
            },
            "stats": {
                "index_complete": true,
                "query_pages_truncated": []
            }
        })
        .to_string(),
    )
    .unwrap();
    cache.clear_cache();
    let fallback = cache.lookup_w1_w10_hints(&router, "pool", "flash_swap");
    assert_eq!(fallback.outcome, KuzuReadOutcome::FreshIndex);
    assert!(fallback.source_detail.starts_with("shm_index:"));
    assert_eq!(fallback.hints, vec!["W1:json_fallback_hint".to_string()]);

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_kuzu_hint_cache_prefers_ladybug_sibling_even_when_legacy_path_set() {
    let tmp = std::env::temp_dir().join(format!("shadow_lbug_arrow_unit_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    std::fs::create_dir_all(&tmp).unwrap();

    let lbug_arrow = tmp.join("lbug_l2_w1_w10.arrow");
    let kuzu_arrow = tmp.join("kuzu_l2_w1_w10.arrow");
    let json_path = tmp.join("kuzu_l2_w1_w10_index.json");
    let stream_lbug = encode_arrow_ipc_utf8_stream(
        &[
            "target",
            "module",
            "protocol",
            "defect_class",
            "w_predicate",
        ],
        &[vec![
            "pool::flash_swap",
            "cetus_clmm::pool",
            "cetus",
            "oracle_shared_write_path",
            "W4:reads_feed_writes_shared",
        ]],
    );
    let stream_kuzu = encode_arrow_ipc_utf8_stream(
        &[
            "target",
            "module",
            "protocol",
            "defect_class",
            "w_predicate",
        ],
        &[vec![
            "pool::flash_swap",
            "cetus_clmm::pool",
            "cetus",
            "legacy_kuzu",
            "W1:legacy_kuzu_hint",
        ]],
    );
    std::fs::write(&lbug_arrow, &stream_lbug).unwrap();
    std::fs::write(&kuzu_arrow, &stream_kuzu).unwrap();

    // Even with explicit legacy kuzu path, sibling lbug_l2_w1_w10.arrow MUST win!
    let mut cache = KuzuHintCache::new(json_path).with_arrow_path(kuzu_arrow);
    let first = cache.lookup_arrow_only("pool", "flash_swap").unwrap();
    assert_eq!(first.outcome, KuzuReadOutcome::FreshIndex);
    assert!(first.source_detail.starts_with("shm_arrow_lbug:"));
    assert!(first
        .hints
        .iter()
        .any(|h| h.contains("W4:reads_feed_writes_shared")));

    let second = cache.lookup_arrow_only("pool", "flash_swap").unwrap();
    assert_eq!(second.outcome, KuzuReadOutcome::CachedL2);
    assert!(second.source_detail.starts_with("shm_arrow_lbug_cache:"));

    let _ = std::fs::remove_dir_all(&tmp);
}
