use shadow_rust_controller::bandit_policy::LeontiefAtlasPrior;
use shadow_rust_controller::invariant_synthesizer::DomainKnowledgeIndex;
use shadow_rust_controller::mission_filter::{
    encode_leontief_atlas_priors_sbf, load_leontief_atlas_priors_with_generation,
    match_leontief_prior_for_seed, normalize_leontief_doc_key, to_leontief_prior_snapshot,
};
use shadow_rust_controller::search_planner::SearchPlanner;
use shadow_rust_controller::storage_router::{
    resolve_graph_backend_mode, GraphBackendMode, StorageRouter, StorageRouterConfig,
};
use std::path::Path;
use std::sync::Mutex;

static ENV_LOCK: Mutex<()> = Mutex::new(());

fn with_env_vars<F: FnOnce()>(pairs: &[(&str, Option<&str>)], f: F) {
    let _guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let prev: Vec<(&str, Option<std::ffi::OsString>)> = pairs
        .iter()
        .map(|(k, _)| (*k, std::env::var_os(k)))
        .collect();
    for (k, v) in pairs {
        match v {
            Some(val) => std::env::set_var(k, val),
            None => std::env::remove_var(k),
        }
    }
    let res = std::panic::catch_unwind(std::panic::AssertUnwindSafe(f));
    for (k, old) in prev {
        match old {
            Some(val) => std::env::set_var(k, val),
            None => std::env::remove_var(k),
        }
    }
    if let Err(payload) = res {
        std::panic::resume_unwind(payload);
    }
}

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
        imported_at_unix: 0,
        describes_code_at_cp: 0,
        modeled_effect_lag_ticks: 0,
        ..Default::default()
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
    with_env_vars(
        &[
            ("SHADOW_ARCADEDB_URL", None),
            ("SHADOW_GRAPH_BACKEND", None),
        ],
        || {
            let cfg = StorageRouterConfig::default();
            let router = StorageRouter::new(cfg);
            assert!(router.resolve_arcadedb_http_url().is_none());
        },
    );
}

#[test]
fn storage_router_honors_shadow_graph_backend_arcadedb_and_neo4j_url() {
    with_env_vars(
        &[
            ("SHADOW_GRAPH_BACKEND", Some("arcadedb")),
            ("SHADOW_ARCADEDB_URL", Some("http://127.0.0.1:2480")),
            ("SHADOW_NEO4J_HTTP_URL", None),
            ("NEO4J_HTTP_URL", None),
        ],
        || {
            assert_eq!(resolve_graph_backend_mode(), GraphBackendMode::ArcadeDb);
            let cfg = StorageRouterConfig::default();
            assert_eq!(cfg.neo4j_http_url, "http://127.0.0.1:1");
            let router = StorageRouter::new(cfg);
            assert!(!router.is_l3_graph_disabled());
            assert_eq!(router.active_l3_endpoint_label(), "http://127.0.0.1:2480");
        },
    );

    with_env_vars(
        &[
            ("SHADOW_GRAPH_BACKEND", Some("neo4j")),
            ("SHADOW_NEO4J_HTTP_URL", Some("http://10.0.0.42:7474")),
            ("NEO4J_HTTP_URL", None),
            ("SHADOW_ARCADEDB_URL", None),
        ],
        || {
            assert_eq!(resolve_graph_backend_mode(), GraphBackendMode::Neo4j);
            let cfg = StorageRouterConfig::default();
            assert_eq!(cfg.neo4j_http_url, "http://10.0.0.42:7474");
            let router = StorageRouter::new(cfg);
            assert_eq!(router.active_l3_endpoint_label(), "http://10.0.0.42:7474");
        },
    );

    with_env_vars(&[("SHADOW_GRAPH_BACKEND", Some("kuzu"))], || {
        assert_eq!(resolve_graph_backend_mode(), GraphBackendMode::Disabled);
        let cfg = StorageRouterConfig::default();
        let router = StorageRouter::new(cfg);
        assert!(router.is_l3_graph_disabled());
        assert_eq!(router.active_l3_endpoint_label(), "disabled");
    });
}

#[test]
fn leontief_sbf_data_root_fallback_and_effective_prior_nonzero_for_deepbook() {
    let base =
        std::env::temp_dir().join(format!("shadow_azure_wiring_test_{}", std::process::id()));
    let shm_dir = base.join("empty_shm");
    let data_root = base.join("data_root");
    let mem_dir = data_root.join("memory");
    std::fs::create_dir_all(&shm_dir).unwrap();
    std::fs::create_dir_all(&mem_dir).unwrap();

    let prior = LeontiefAtlasPrior {
        doc_package_key: "deepbook-v3".to_string(),
        move_package_digest: "0xabc123".to_string(),
        module_fn: "pool::swap_exact_base_for_quote".to_string(),
        stage_effort_x: 0.278446,
        adjoint_y: 0.55,
        bounded_e1_prior: 0.196692,
        spectral_radius_hat: 0.42,
        kappa_cond: 6.5,
        truncated: false,
        imported_at_unix: 0,
        describes_code_at_cp: 0,
        modeled_effect_lag_ticks: 0,
        ..Default::default()
    };
    let sha = [0x22u8; 32];
    let bytes = encode_leontief_atlas_priors_sbf(&[prior], &sha, 341_905_794, 1);
    std::fs::write(mem_dir.join("leontief_atlas_priors.sbf"), bytes).unwrap();

    with_env_vars(
        &[("SHADOW_DATA_ROOT", Some(data_root.to_str().unwrap()))],
        || {
            let loaded =
                load_leontief_atlas_priors_with_generation(&shm_dir, Some(341_905_794), None);
            assert_eq!(loaded.len(), 1);
            let matched = match_leontief_prior_for_seed(&loaded, "0xother", "DeepBook_v3")
                .expect("DeepBook_v3 must match deepbook-v3 from SHADOW_DATA_ROOT fallback");
            let snap = to_leontief_prior_snapshot(matched);
            assert!(snap.passes_five_guards());
            let (cfg, eff, _pareto) = SearchPlanner::evaluate_atlas_leontief_mission_prior(
                "m1",
                &snap.doc_package_key,
                "0xother",
                snap.stage_effort_x,
                snap.adjoint_y,
                snap.bounded_e1_prior,
                0,
                0,
            );
            assert_eq!(cfg.doc_package_key, "deepbook-v3");
            assert!(
                eff > 0.1000,
                "expected atlas_eff_prior > 0.1000 for matched deepbook-v3 prior, got {}",
                eff
            );
        },
    );

    let _ = std::fs::remove_dir_all(&base);
}
