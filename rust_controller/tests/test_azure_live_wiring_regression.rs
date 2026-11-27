use shadow_rust_controller::bandit_policy::LeontiefAtlasPrior;
use shadow_rust_controller::invariant_synthesizer::DomainKnowledgeIndex;
use shadow_rust_controller::mission_filter::{
    match_leontief_prior_for_seed, normalize_leontief_doc_key,
};
use shadow_rust_controller::storage_router::{StorageRouter, StorageRouterConfig};
use std::path::Path;

#[test]
fn azure_doc_key_normalization_matches_deepbook_v3_variants() {
    assert_eq!(normalize_leontief_doc_key("DeepBook_v3"), "deepbook-v3");
    assert_eq!(normalize_leontief_doc_key("deepbook-v3"), "deepbook-v3");
    assert_eq!(normalize_leontief_doc_key("DEEPBOOK V3"), "deepbook-v3");

    let prior = LeontiefAtlasPrior {
        doc_package_key: "deepbook-v3".to_string(),
        move_package_digest: "0xdeadbeef".to_string(),
        module_fn: "pool::place_limit_order".to_string(),
        stage_effort_x: 0.72,
        adjoint_y: 0.64,
        bounded_e1_prior: 0.18,
        spectral_radius_hat: 0.45,
        kappa_cond: 8.0,
        truncated: false,
    };
    let priors = vec![prior];

    let matched = match_leontief_prior_for_seed(&priors, "0x0000_different", "DeepBook_v3");
    assert!(
        matched.is_some(),
        "DeepBook_v3 target_protocol must match deepbook-v3 Leontief SBF prior"
    );
    assert!((matched.unwrap().bounded_e1_prior - 0.18).abs() < 1e-6);
}

#[test]
fn domain_knowledge_root_resolution_finds_repo_knowledge() {
    let resolved = DomainKnowledgeIndex::resolve_workspace_root(Path::new("."));
    assert!(
        resolved.join("data").join("knowledge").is_dir(),
        "resolve_workspace_root must locate data/knowledge (got {})",
        resolved.display()
    );
}

#[test]
fn storage_router_arcadedb_resolution_respects_env() {
    let cfg = StorageRouterConfig::default();
    let router = StorageRouter::new(cfg);
    if std::env::var("SHADOW_ARCADEDB_URL").is_err()
        && !std::env::var("SHADOW_GRAPH_BACKEND")
            .ok()
            .is_some_and(|v| v.eq_ignore_ascii_case("arcadedb"))
    {
        assert!(router.resolve_arcadedb_http_url().is_none());
    }
}
