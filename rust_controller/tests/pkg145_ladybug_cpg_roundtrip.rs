use shadow_rust_controller::storage_router::{
    ParameterizedCypherStatement, StorageRouter, StorageRouterConfig,
};
use shadow_rust_controller::vm_execution_bridge::{TreeSitterAstNode, VmExecutionBridge};
use std::path::{Path, PathBuf};
use std::process::Command;

static ENV_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

fn synthetic_nodes() -> Vec<TreeSitterAstNode> {
    let sexp = r#"(source_file [0, 0] - [3, 1]
  (module_definition [0, 0] - [3, 1]
    name: (module_identifier [0, 7] - [0, 11] "pool")
    (function_definition [1, 4] - [2, 5]
      name: (function_identifier [1, 15] - [1, 19] "swap"))))"#;
    VmExecutionBridge::parse_tree_sitter_sexp(sexp).expect("parse synthetic Move AST")
}

fn cpg_statement(statements: &[ParameterizedCypherStatement]) -> &ParameterizedCypherStatement {
    statements
        .iter()
        .find(|statement| statement.query.starts_with("MERGE (c:CpgNode"))
        .expect("CpgNode statement")
}

#[test]
fn test_pkg145_ladybug_statements_preserve_legacy_contract() {
    assert!(StorageRouter::is_ladybug_cpg_db_path(Path::new(
        "ladybug_cpg_v27.lbug"
    )));
    assert!(StorageRouter::is_ladybug_cpg_db_path(Path::new(
        "custom-ops-store.lbug"
    )));
    assert!(!StorageRouter::is_ladybug_cpg_db_path(Path::new(
        "kuzu_cpg.db"
    )));
    let nodes = synthetic_nodes();
    let legacy = StorageRouter::build_cpg_ast_merge_statements("demo_pkg", "pool", &nodes);
    let ladybug = StorageRouter::build_ladybug_cpg_ast_merge_statements("demo_pkg", "pool", &nodes);

    let legacy_cpg = cpg_statement(&legacy);
    assert!(legacy_cpg
        .query
        .contains("MERGE (c:CpgNode {node_id: $nid})"));
    assert!(legacy_cpg.query.contains("c.protocol_name = $proto"));
    assert!(!legacy_cpg.query.contains("cpg_id"));
    assert!(!legacy_cpg.query.contains("c.protocol = $proto"));

    let ladybug_cpg = cpg_statement(&ladybug);
    assert!(ladybug_cpg
        .query
        .contains("MERGE (c:CpgNode {cpg_id: $nid})"));
    for required in [
        "c.node_id = $nid",
        "c.protocol = $proto",
        "c.protocol_name = $proto",
        "c.node_type = $ntype",
        "c.is_entry = $entry",
    ] {
        assert!(
            ladybug_cpg.query.contains(required),
            "missing Ladybug compatibility assignment {required}: {}",
            ladybug_cpg.query
        );
    }
    assert_eq!(
        ladybug_cpg.parameters.get("nid"),
        legacy_cpg.parameters.get("nid")
    );

    let legacy_non_cpg: Vec<&str> = legacy
        .iter()
        .filter(|statement| !statement.query.starts_with("MERGE (c:CpgNode"))
        .map(|statement| statement.query.as_str())
        .collect();
    let ladybug_non_cpg: Vec<&str> = ladybug
        .iter()
        .filter(|statement| !statement.query.starts_with("MERGE (c:CpgNode"))
        .map(|statement| statement.query.as_str())
        .collect();
    assert_eq!(ladybug_non_cpg, legacy_non_cpg);

    let count_query = StorageRouter::build_cpg_fact_count_query("demo_pkg", "pool");
    assert!(count_query.query.contains("a.cpg_node_id = c.node_id"));
    assert!(count_query.query.contains("c.protocol_name = $pkg"));
    assert!(!count_query.query.contains("c.cpg_id"));
}

struct TempLadybugStore {
    root: PathBuf,
}

impl TempLadybugStore {
    fn new() -> Self {
        let nonce = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .expect("system time")
            .as_nanos();
        let root = std::env::temp_dir().join(format!(
            "pkg145_ladybug_cpg_{}_{}",
            std::process::id(),
            nonce
        ));
        std::fs::create_dir_all(root.join("kuzu_db")).expect("create isolated temp store");
        Self { root }
    }

    fn path(&self) -> &Path {
        &self.root
    }
}

impl Drop for TempLadybugStore {
    fn drop(&mut self) {
        if let Err(error) = std::fs::remove_dir_all(&self.root) {
            eprintln!(
                "failed to clean synthetic Ladybug store {}: {error}",
                self.root.display()
            );
        }
    }
}

struct EnvRestore {
    key: &'static str,
    original: Option<String>,
}

impl EnvRestore {
    fn set(key: &'static str, value: &str) -> Self {
        let original = std::env::var(key).ok();
        std::env::set_var(key, value);
        Self { key, original }
    }
}

impl Drop for EnvRestore {
    fn drop(&mut self) {
        if let Some(value) = &self.original {
            std::env::set_var(self.key, value);
        } else {
            std::env::remove_var(self.key);
        }
    }
}

fn python_with_ladybug() -> Option<String> {
    let mut candidates: Vec<String> = std::env::var("SHADOW_PYTHON_BIN")
        .ok()
        .into_iter()
        .collect();
    candidates.extend(
        [
            "../.venv/Scripts/python.exe",
            "../.venv/bin/python3",
            ".venv/Scripts/python.exe",
            ".venv/bin/python3",
            "python3",
            "python",
        ]
        .into_iter()
        .map(str::to_string),
    );
    candidates.into_iter().find(|candidate| {
        Command::new(candidate)
            .args([
                "-c",
                "import importlib.util,sys; sys.exit(0 if (importlib.util.find_spec('ladybug') or importlib.util.find_spec('real_ladybug')) and importlib.util.find_spec('pyarrow') else 1)",
            ])
            .output()
            .map(|output| output.status.success())
            .unwrap_or(false)
    })
}

#[test]
fn test_pkg145_real_temp_ladybug_ast_roundtrip() {
    let _env_guard = ENV_LOCK
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
    let Some(python) = python_with_ladybug() else {
        eprintln!("skip: no Python with ladybug/real_ladybug and pyarrow");
        return;
    };
    let temp = TempLadybugStore::new();
    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("repository root");
    let cpg = temp.path().join("ladybug_cpg_v27.lbug");

    let initialize = Command::new(&python)
        .arg("-c")
        .arg(
            r#"import sys
sys.path.insert(0, sys.argv[1])
from edge_memory.ladybug_graph_engine import LadybugGraphEngine
with LadybugGraphEngine(sys.argv[2], read_only=False, ensure_schema=True):
    pass
"#,
        )
        .arg(repo_root)
        .arg(&cpg)
        .output()
        .expect("initialize temporary Ladybug store");
    assert!(
        initialize.status.success(),
        "temporary Ladybug initialization failed: {}",
        String::from_utf8_lossy(&initialize.stderr)
    );
    assert!(cpg.exists());

    let _db_env = EnvRestore::set(
        "SHADOW_LBUG_CPG_DB_PATH",
        cpg.to_str().expect("UTF-8 temp DB path"),
    );
    let _python_env = EnvRestore::set("SHADOW_PYTHON_BIN", &python);
    let router = StorageRouter::new(StorageRouterConfig {
        kuzu_db_path: temp.path().join("kuzu_db"),
        ..Default::default()
    });
    assert_eq!(router.resolve_kuzu_cpg_db_path(), cpg);

    let nodes = synthetic_nodes();
    let written = router
        .persist_cpg_ast_nodes("demo_pkg", "pool", &nodes)
        .expect("persist AST into temporary Ladybug store");
    assert!(
        written >= nodes.len(),
        "written={written} nodes={}",
        nodes.len()
    );

    let fact_count = router
        .cpg_fact_count_for_module("demo_pkg", "pool")
        .expect("read AST facts from temporary Ladybug store");
    assert!(fact_count > 0, "Ladybug AST roundtrip must be non-vacuous");
    assert_eq!(fact_count, nodes.len());
    let counts = router
        .cpg_ast_fact_counts_by_module()
        .expect("bulk-read AST facts from temporary Ladybug store");
    assert_eq!(
        counts.get("demopkg::pool"),
        Some(&nodes.len()),
        "{counts:?}"
    );

    let rewritten = router
        .persist_cpg_ast_nodes("demo_pkg", "pool", &nodes)
        .expect("repeat Ladybug MERGE must be idempotent");
    assert_eq!(rewritten, written);
    assert_eq!(
        router
            .cpg_fact_count_for_module("demo_pkg", "pool")
            .expect("read idempotent Ladybug AST facts"),
        fact_count
    );

    let verify = Command::new(&python)
        .arg("-c")
        .arg(
            r#"import json, sys
sys.path.insert(0, sys.argv[1])
from edge_memory.ladybug_graph_engine import LadybugGraphEngine
with LadybugGraphEngine(sys.argv[2], read_only=True, ensure_schema=False) as eng:
    rows = eng._exec("MATCH (c:CpgNode) RETURN c.cpg_id, c.node_id, c.protocol, c.protocol_name, c.node_type, c.is_entry")
print(json.dumps(rows))
"#,
        )
        .arg(repo_root)
        .arg(&cpg)
        .output()
        .expect("verify Ladybug CpgNode compatibility fields");
    assert!(
        verify.status.success(),
        "Ladybug compatibility readback failed: {}",
        String::from_utf8_lossy(&verify.stderr)
    );
    let stdout = String::from_utf8_lossy(&verify.stdout);
    let json_line = stdout
        .lines()
        .rev()
        .find(|line| line.trim().starts_with('['))
        .unwrap_or_else(|| stdout.trim());
    let rows: serde_json::Value = serde_json::from_str(json_line).expect("parse CpgNode rows");
    let rows = rows.as_array().expect("CpgNode row array");
    assert!(!rows.is_empty());
    for row in rows {
        let values = row.as_array().expect("CpgNode column array");
        assert_eq!(values.len(), 6);
        assert_eq!(values[0], values[1], "cpg_id/node_id identity mismatch");
        assert_eq!(values[2].as_str(), Some("demo_pkg"));
        assert_eq!(values[3].as_str(), Some("demo_pkg"));
        assert!(!values[4].as_str().unwrap_or_default().is_empty());
        assert!(values[5].is_boolean());
    }
    println!(
        "PKG145_LADYBUG_ROUNDTRIP facts={} cpg_nodes={}",
        fact_count,
        rows.len()
    );
}

#[test]
fn test_pkg145_ladybug_env_alias_precedence() {
    let _env_guard = ENV_LOCK
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
    let temp = TempLadybugStore::new();
    let primary = temp.path().join("primary.lbug");
    let secondary = temp.path().join("secondary.lbug");
    let legacy = temp.path().join("legacy.lbug");
    for path in [&primary, &secondary, &legacy] {
        std::fs::write(path, b"synthetic-path-only").expect("create env alias path");
    }
    let _primary_env = EnvRestore::set(
        "SHADOW_LADYBUG_CPG_DB_PATH",
        primary.to_str().expect("primary path"),
    );
    let _secondary_env = EnvRestore::set(
        "SHADOW_LADYBUG_DB_PATH",
        secondary.to_str().expect("secondary path"),
    );
    let _legacy_env = EnvRestore::set(
        "SHADOW_LBUG_CPG_DB_PATH",
        legacy.to_str().expect("legacy path"),
    );
    let router = StorageRouter::new(StorageRouterConfig {
        kuzu_db_path: temp.path().join("kuzu_db"),
        ..Default::default()
    });
    assert_eq!(router.resolve_kuzu_cpg_db_path(), primary);
}

#[test]
fn test_pkg145_env_existing_candidates_and_db_backend() {
    let _env_guard = ENV_LOCK
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
    let temp = TempLadybugStore::new();
    let missing = temp.path().join("missing.lbug");
    let kuzu = temp.path().join("custom-cpg.db");
    std::fs::write(&kuzu, b"synthetic-kuzu-path").expect("create Kuzu path");
    let _primary_env = EnvRestore::set(
        "SHADOW_LADYBUG_CPG_DB_PATH",
        missing.to_str().expect("missing path"),
    );
    let _secondary_env = EnvRestore::set("SHADOW_LADYBUG_DB_PATH", "");
    let _legacy_env = EnvRestore::set("SHADOW_LBUG_CPG_DB_PATH", "");
    let _kuzu_env = EnvRestore::set("SHADOW_KUZU_CPG_DB_PATH", kuzu.to_str().expect("Kuzu path"));
    let router = StorageRouter::new(StorageRouterConfig {
        kuzu_db_path: temp.path().join("kuzu_db"),
        ..Default::default()
    });
    assert_eq!(router.resolve_kuzu_cpg_db_path_for_read(), kuzu);
    assert!(!StorageRouter::is_ladybug_cpg_db_path(
        router.resolve_kuzu_cpg_db_path_for_read().as_path()
    ));
    assert_eq!(router.resolve_kuzu_cpg_db_path(), missing);
    assert!(StorageRouter::is_ladybug_cpg_db_path(
        router.resolve_kuzu_cpg_db_path().as_path()
    ));

    std::fs::write(&missing, b"synthetic-ladybug-db-path").expect("create Ladybug .db path");
    assert_eq!(router.resolve_kuzu_cpg_db_path(), missing);
    assert!(StorageRouter::is_ladybug_cpg_db_path(
        router.resolve_kuzu_cpg_db_path().as_path()
    ));

    let _kuzu_same_path_env = EnvRestore::set(
        "SHADOW_KUZU_CPG_DB_PATH",
        missing.to_str().expect("shared Ladybug .db path"),
    );
    assert_eq!(router.resolve_kuzu_cpg_db_path(), missing);
    assert!(StorageRouter::validate_cpg_backend_configuration(&missing).is_err());

    let dotted = temp.path().join("nested").join("..").join("missing.lbug");
    let _dotted_env = EnvRestore::set(
        "SHADOW_KUZU_CPG_DB_PATH",
        dotted.to_str().expect("dotted shared path"),
    );
    assert!(StorageRouter::validate_cpg_backend_configuration(&missing).is_err());
}

#[test]
fn test_pkg145_writer_creates_explicit_new_ladybug_store() {
    let _env_guard = ENV_LOCK
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
    let Some(python) = python_with_ladybug() else {
        eprintln!("skip: no Python with ladybug/real_ladybug and pyarrow");
        return;
    };
    let temp = TempLadybugStore::new();
    let cpg = temp.path().join("nested").join("new-explicit.lbug");
    assert!(!cpg.exists());
    let _db_env = EnvRestore::set(
        "SHADOW_LADYBUG_CPG_DB_PATH",
        cpg.to_str().expect("new explicit DB path"),
    );
    let _python_env = EnvRestore::set("SHADOW_PYTHON_BIN", &python);
    let router = StorageRouter::new(StorageRouterConfig {
        kuzu_db_path: temp.path().join("kuzu_db"),
        ..Default::default()
    });
    let nodes = synthetic_nodes();
    let written = router
        .persist_cpg_ast_nodes("demo_pkg", "pool", &nodes)
        .expect("create explicit Ladybug store and persist AST");
    assert!(written >= nodes.len());
    assert!(cpg.exists());
    let facts = router
        .cpg_fact_count_for_module("demo_pkg", "pool")
        .expect("read newly created Ladybug store");
    assert!(facts > 0);
}
