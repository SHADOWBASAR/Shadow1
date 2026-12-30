use shadow_rust_controller::storage_router::{ParameterizedCypherStatement, StorageRouter};
use shadow_rust_controller::vm_execution_bridge::{TreeSitterAstNode, VmExecutionBridge};

#[test]
fn test_pkg74_parse_tree_sitter_sexp_synthetic_move_success() {
    let sexp = r#"
(source_file [0, 0] - [24, 1]
  (module_definition [1, 0] - [23, 1]
    name: (module_identifier [1, 7] - [1, 19] "lending_pool")
    (struct_definition [3, 4] - [7, 5]
      name: (struct_identifier [3, 11] - [3, 15] "Pool")
      (field_declaration_list [3, 16] - [7, 5]
        (field_declaration [4, 8] - [4, 18]
          name: (field_identifier [4, 8] - [4, 10] "id")
          type: (primitive_type [4, 12] - [4, 18]))))
    (function_definition [9, 4] - [15, 5]
      name: (function_identifier [9, 12] - [9, 18] "flash_loan")
      body: (block [12, 8] - [15, 5]))))
"#;

    let res = VmExecutionBridge::parse_tree_sitter_sexp(sexp);
    assert!(res.is_ok(), "Expected parse to succeed: {:?}", res.err());
    let nodes = res.unwrap();
    assert!(!nodes.is_empty(), "Parsed nodes vector must not be empty");

    // Explicit type verification of public TreeSitterAstNode export
    let root: &TreeSitterAstNode = &nodes[0];
    assert_eq!(root.kind, "source_file");
    assert_eq!(root.parent_id, None);
    assert_eq!(root.start_line, 0);
    assert_eq!(root.end_line, 24);

    // Module definition node
    let mod_node = nodes
        .iter()
        .find(|n| n.kind == "module_definition")
        .expect("module_definition node");
    assert_eq!(mod_node.name.as_deref(), Some("lending_pool"));
    assert_eq!(mod_node.parent_id, Some(0));

    // Struct definition node
    let struct_node = nodes
        .iter()
        .find(|n| n.kind == "struct_definition")
        .expect("struct_definition node");
    assert_eq!(struct_node.name.as_deref(), Some("Pool"));
    assert_eq!(struct_node.parent_id, Some(mod_node.id));

    // Function definition node
    let fn_node = nodes
        .iter()
        .find(|n| n.kind == "function_definition")
        .expect("function_definition node");
    assert_eq!(fn_node.name.as_deref(), Some("flash_loan"));
    assert_eq!(fn_node.parent_id, Some(mod_node.id));
    assert_eq!(fn_node.start_line, 9);
    assert_eq!(fn_node.end_line, 15);
}

#[test]
fn test_pkg74_parse_tree_sitter_sexp_robust_to_malformed_input() {
    // Unclosed parenthesis
    let unclosed = "(source_file (module_definition (module_identifier";
    let res = VmExecutionBridge::parse_tree_sitter_sexp(unclosed);
    assert!(res.is_err(), "Expected Err for unclosed parenthesis");

    // Unexpected closing parenthesis
    let extra_close = "(source_file))";
    let res = VmExecutionBridge::parse_tree_sitter_sexp(extra_close);
    assert!(res.is_err(), "Expected Err for extra closing parenthesis");

    // Unclosed string literal
    let unclosed_str = "(source_file (module_identifier \"unclosed))";
    let res = VmExecutionBridge::parse_tree_sitter_sexp(unclosed_str);
    assert!(res.is_err(), "Expected Err for unclosed string literal");

    // Empty input returns Ok(empty)
    let empty_res = VmExecutionBridge::parse_tree_sitter_sexp("");
    assert!(empty_res.is_ok());
    assert!(empty_res.unwrap().is_empty());

    let ws_res = VmExecutionBridge::parse_tree_sitter_sexp("   \n\t  ");
    assert!(ws_res.is_ok());
    assert!(ws_res.unwrap().is_empty());
}

#[test]
fn test_pkg74_build_cpg_ast_merge_statements_parameterized_and_safe() {
    let sexp = r#"
(source_file [0, 0] - [20, 1]
  (module_definition [1, 0] - [19, 1]
    name: (module_identifier [1, 7] - [1, 14] "vault")
    (function_definition [3, 4] - [10, 5]
      name: (function_identifier [3, 12] - [3, 19] "deposit")
      body: (block [4, 8] - [10, 5]))))
"#;

    let nodes = VmExecutionBridge::parse_tree_sitter_sexp(sexp).expect("parse must succeed");
    let stmts = StorageRouter::build_cpg_ast_merge_statements("cetus_clmm", "vault", &nodes);

    assert!(!stmts.is_empty(), "Must produce merge statements");

    // Verify all queries use parameter placeholders and contain no raw string interpolation
    for stmt in &stmts {
        assert!(
            !stmt.query.contains("cetus_clmm"),
            "Cypher query text must NOT interpolate package name directly: {}",
            stmt.query
        );
        assert!(
            !stmt.query.contains("vault"),
            "Cypher query text must NOT interpolate module name directly: {}",
            stmt.query
        );
        assert!(
            !stmt.query.contains("deposit"),
            "Cypher query text must NOT interpolate function name directly: {}",
            stmt.query
        );
    }

    // Check CpgNode statements
    let cpg_stmts: Vec<&ParameterizedCypherStatement> = stmts
        .iter()
        .filter(|s| s.query.starts_with("MERGE (c:CpgNode"))
        .collect();
    assert!(
        cpg_stmts.len() >= 2,
        "Expected at least module and function CpgNode statements"
    );

    let fn_cpg = cpg_stmts
        .iter()
        .find(|s| s.parameters.get("fn").and_then(|v| v.as_str()) == Some("deposit"))
        .expect("function CpgNode statement");
    assert_eq!(
        fn_cpg.parameters.get("nid").and_then(|v| v.as_str()),
        Some("cetus_clmm::vault::deposit")
    );
    assert_eq!(
        fn_cpg.parameters.get("proto").and_then(|v| v.as_str()),
        Some("cetus_clmm")
    );

    // Check AstNode statements
    let ast_stmts: Vec<&ParameterizedCypherStatement> = stmts
        .iter()
        .filter(|s| s.query.starts_with("MERGE (a:AstNode"))
        .collect();
    assert_eq!(
        ast_stmts.len(),
        nodes.len(),
        "Each parsed node must have an AstNode statement"
    );

    // Check AST_CHILD relationship statements
    let rel_stmts: Vec<&ParameterizedCypherStatement> = stmts
        .iter()
        .filter(|s| s.query.contains("MERGE (p)-[r:AST_CHILD"))
        .collect();
    let expected_children = nodes.iter().filter(|n| n.parent_id.is_some()).count();
    assert_eq!(
        rel_stmts.len(),
        expected_children,
        "Each non-root node must have an AST_CHILD statement"
    );
}

#[test]
fn test_pkg74_build_cpg_fact_count_query() {
    let stmt = StorageRouter::build_cpg_fact_count_query("cetus_clmm", "vault");
    assert!(
        stmt.query.contains("MATCH (a:AstNode)"),
        "Must query AstNode table"
    );
    assert!(stmt.query.contains("RETURN count(a)"), "Must return count");
    assert!(
        !stmt.query.contains("cetus_clmm"),
        "Package name must not be interpolated directly"
    );
    assert!(
        !stmt.query.contains("vault"),
        "Module name must not be interpolated directly"
    );
    assert_eq!(
        stmt.parameters.get("mod").and_then(|v| v.as_str()),
        Some("vault")
    );
    assert_eq!(
        stmt.parameters.get("prefix").and_then(|v| v.as_str()),
        Some("cetus_clmm::vault")
    );
}

#[test]
fn test_pkg74_storage_router_cpg_fact_count_fails_closed_or_zero() {
    let router = StorageRouter::default();
    let count = router.cpg_fact_count_for_module("nonexistent_pkg", "nonexistent_mod");
    match count {
        Ok(c) => assert_eq!(c, 0, "Nonexistent module must report 0 facts"),
        Err(_) => {} // Graceful error without panic is acceptable
    }
}

#[test]
fn test_pkg74_cpg_ast_facts_reach_graph_action_boost() {
    use shadow_rust_controller::mission_filter::{compute_graph_action_boost, GraphActionContext};
    use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
    let seed =
        ConcreteExecutionSeed4D::new_canonical("cetus", "pool", "swap", "0xabc", 341_905_794, 0, 0);
    let mut ctx = GraphActionContext::default();
    let base = compute_graph_action_boost(&ctx, &seed, 0, Some(0));
    assert_eq!(base.cpg_ast_facts, 0);
    ctx.cpg_ast_fact_counts = StorageRouter::parse_cpg_module_counts(
        &serde_json::json!({"counts": {"Cetus_CLMM::Pool": 42, "NAVI_Prime::Pool": 7, "Pool": 100, "cetus::empty": 0}}),
    );
    let grounded = compute_graph_action_boost(&ctx, &seed, 0, Some(0));
    assert_eq!(grounded.cpg_ast_facts, 42);
    assert!(grounded.graph_action_boost > base.graph_action_boost);
    assert!(!ctx.cpg_ast_fact_counts.contains_key("cetus::empty"));
    assert!(!ctx.cpg_ast_fact_counts.contains_key("pool"));
}

#[test]
fn test_cpg_ast_facts_do_not_cross_protocol_boundaries() {
    use shadow_rust_controller::mission_filter::{compute_graph_action_boost, GraphActionContext};
    use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;

    let cetus =
        ConcreteExecutionSeed4D::new_canonical("cetus", "pool", "inspect", "0xabc", 1, 0, 0);
    let navi = ConcreteExecutionSeed4D::new_canonical("navi", "pool", "inspect", "0xdef", 1, 0, 0);
    let ctx = GraphActionContext {
        cpg_ast_fact_counts: StorageRouter::parse_cpg_module_counts(
            &serde_json::json!({"counts": {"NAVI_Prime::Pool": 37, "pool": 100}}),
        ),
        ..Default::default()
    };

    let cetus_boost = compute_graph_action_boost(&ctx, &cetus, 0, Some(0));
    let navi_boost = compute_graph_action_boost(&ctx, &navi, 0, Some(0));
    assert_eq!(cetus_boost.cpg_ast_facts, 0);
    assert_eq!(cetus_boost.graph_action_boost, 0.0);
    assert_eq!(navi_boost.cpg_ast_facts, 37);
    assert_eq!(navi_boost.graph_action_boost, 0.005);
}

#[test]
fn test_pkg74_cpg_db_path_never_falls_back_to_l2_kuzu_db() {
    let router = StorageRouter::default();
    let resolved = router.resolve_kuzu_cpg_db_path();
    if std::env::var("SHADOW_KUZU_CPG_DB_PATH").is_err() {
        assert_ne!(resolved, router.config.kuzu_db_path);
    }
    assert!(resolved.to_string_lossy().contains("kuzu_cpg"));
}

/// Live round trip against a legacy-shaped `kuzu_cpg.db` (only `CpgNode`, no `AstNode`), as found
/// in the real store: writer must add the AST schema additively, reader must then see the facts.
/// Skips when no Python with `kuzu` is available (e.g. CI without the graph stack).
#[test]
fn test_pkg74_cpg_writer_migrates_legacy_store_and_reader_sees_facts() {
    use shadow_rust_controller::storage_router::StorageRouterConfig;

    let py = [
        "../.venv/Scripts/python.exe",
        "../.venv/bin/python3",
        "python3",
        "python",
    ]
    .into_iter()
    .find(|p| {
        std::process::Command::new(p)
            .args(["-c", "import kuzu"])
            .output()
            .map(|o| o.status.success())
            .unwrap_or(false)
    });
    let Some(py) = py else {
        eprintln!("skip: no python with kuzu");
        return;
    };
    let nonce = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let tmp = std::env::temp_dir().join(format!("pkg74_cpg_rt_{}_{}", std::process::id(), nonce));
    std::fs::create_dir_all(tmp.join("kuzu_db")).unwrap();
    let cpg = tmp.join("kuzu_cpg.db");
    let made = std::process::Command::new(py)
        .args([
            "-c",
            "import kuzu,sys; c=kuzu.Connection(kuzu.Database(sys.argv[1])); c.execute('CREATE NODE TABLE CpgNode(node_id STRING, protocol_name STRING, module_id STRING, function_name STRING, node_type STRING, is_entry BOOLEAN, PRIMARY KEY(node_id))')",
            cpg.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(
        made.status.success(),
        "{}",
        String::from_utf8_lossy(&made.stderr)
    );

    std::env::set_var(
        "SHADOW_PYTHON_BIN",
        std::fs::canonicalize(py)
            .map(|p| p.display().to_string())
            .unwrap_or(py.to_string()),
    );
    let cfg = StorageRouterConfig {
        kuzu_db_path: tmp.join("kuzu_db"),
        ..Default::default()
    };
    let router = StorageRouter::new(cfg);
    if std::env::var("SHADOW_KUZU_CPG_DB_PATH").is_err() {
        assert_eq!(router.resolve_kuzu_cpg_db_path(), cpg);
    }
    let sexp = r#"(source_file [0, 0] - [3, 1]
  (module_definition [0, 0] - [3, 1]
    name: (module_identifier [0, 7] - [0, 11] "pool")
    (function_definition [1, 4] - [2, 5]
      name: (function_identifier [1, 15] - [1, 19] "swap"))))"#;
    let nodes = VmExecutionBridge::parse_tree_sitter_sexp(sexp).expect("parse");
    let written = router
        .persist_cpg_ast_nodes("demo_pkg", "pool", &nodes)
        .expect("persist into legacy store");
    assert!(
        written >= nodes.len(),
        "written={} nodes={}",
        written,
        nodes.len()
    );

    router
        .persist_cpg_ast_nodes("other_pkg", "pool", &nodes)
        .expect("persist same module in another package");
    let demo_count = router
        .cpg_fact_count_for_module("demo_pkg", "pool")
        .expect("count demo package");
    let other_count = router
        .cpg_fact_count_for_module("other_pkg", "pool")
        .expect("count other package");
    let absent_count = router
        .cpg_fact_count_for_module("absent_pkg", "pool")
        .expect("count absent package");
    let counts = router.cpg_ast_fact_counts_by_module().expect("read back");

    let broken_root = tmp.join("incompatible_schema");
    std::fs::create_dir_all(broken_root.join("kuzu_db")).unwrap();
    let broken_cpg = broken_root.join("kuzu_cpg.db");
    let made = std::process::Command::new(py)
        .args([
            "-c",
            "import kuzu,sys; c=kuzu.Connection(kuzu.Database(sys.argv[1])); c.execute('CREATE NODE TABLE CpgNode(node_id STRING, PRIMARY KEY(node_id))')",
            broken_cpg.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(
        made.status.success(),
        "{}",
        String::from_utf8_lossy(&made.stderr)
    );
    let broken_router = StorageRouter::new(StorageRouterConfig {
        kuzu_db_path: broken_root.join("kuzu_db"),
        ..Default::default()
    });
    let rejected_write = broken_router.persist_cpg_ast_nodes("demo_pkg", "pool", &nodes);
    let rejected_reader = broken_router.cpg_ast_fact_counts_by_module();
    let remaining = std::process::Command::new(py)
        .args([
            "-c",
            "import kuzu,sys; c=kuzu.Connection(kuzu.Database(sys.argv[1], read_only=True)); print(c.execute('MATCH (a:AstNode) RETURN count(a)').get_next()[0])",
            broken_cpg.to_str().unwrap(),
        ])
        .output()
        .unwrap();

    std::env::remove_var("SHADOW_PYTHON_BIN");
    std::fs::remove_dir_all(&tmp).expect("clean synthetic CPG stores");
    assert_eq!(demo_count, nodes.len());
    assert_eq!(other_count, nodes.len());
    assert_eq!(absent_count, 0);
    assert_eq!(
        counts.get("demopkg::pool").copied(),
        Some(nodes.len()),
        "{:?}",
        counts
    );
    assert_eq!(
        counts.get("otherpkg::pool").copied(),
        Some(nodes.len()),
        "{:?}",
        counts
    );
    assert!(!counts.contains_key("pool"));
    assert!(
        rejected_write.is_err(),
        "incompatible CPG schema must reject the whole write"
    );
    assert!(
        rejected_reader.is_err(),
        "an incompatible source schema must not report empty success"
    );
    assert!(
        remaining.status.success(),
        "{}",
        String::from_utf8_lossy(&remaining.stderr)
    );
    assert_eq!(
        String::from_utf8_lossy(&remaining.stdout).trim(),
        "0",
        "a rejected write must leave no partial AST facts"
    );
}
