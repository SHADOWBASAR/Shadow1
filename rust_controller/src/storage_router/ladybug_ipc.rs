// Strangler-Fig submodule: public API is re-exported by storage_router/mod.rs.
use super::*;

pub const LADYBUG_FIRST_GRAPH_HINT_POLICY: &str = "ladybug_first_legacy_kuzu_alias";

/// Resolves Arrow IPC sources in strict LadybugDB-first order.
///
/// The legacy Kùzu stream is selected only when no Ladybug stream exists in either the IPC or
/// persistent memory directory. `missing` is returned honestly when neither backend is present.
pub fn resolve_ladybug_first_arrow_path(
    ipc_dir: &Path,
    data_dir: &Path,
    ladybug_filename: &str,
    legacy_filename: &str,
) -> (Option<PathBuf>, &'static str) {
    let memory_dir = data_dir.join("memory");
    for candidate in [
        ipc_dir.join(ladybug_filename),
        memory_dir.join(ladybug_filename),
    ] {
        if candidate.is_file() {
            return (Some(candidate), "ladybug");
        }
    }
    for candidate in [
        ipc_dir.join(legacy_filename),
        memory_dir.join(legacy_filename),
    ] {
        if candidate.is_file() {
            eprintln!(
                "[GraphSource][FALLBACK] source_backend=kuzu_legacy_fallback path={} ladybug_primary_missing={}",
                candidate.display(),
                ladybug_filename
            );
            return (Some(candidate), "kuzu_legacy_fallback");
        }
    }
    (None, "missing")
}

/// Classifies the actual cache source without inferring a non-empty result from a backend name.
pub fn graph_source_backend_from_detail(source_detail: &str) -> &'static str {
    let detail = source_detail.trim().to_ascii_lowercase();
    if detail.contains("shm_arrow_lbug") || detail.contains("ladybug") || detail.contains("lbug_") {
        "ladybug"
    } else if detail.contains("kuzu")
        || detail.contains("shm_arrow")
        || detail.contains("shm_index")
        || detail.contains("structural_subprocess")
    {
        "kuzu_legacy_fallback"
    } else {
        "missing"
    }
}

/// A fully parameterized Cypher statement with strict parameter binding to prevent injection.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ParameterizedCypherStatement {
    pub query: String,
    pub parameters: std::collections::HashMap<String, serde_json::Value>,
}

impl StorageRouter {
    pub fn resolve_kuzu_l2_db_path(&self) -> PathBuf {
        if let Some(env_l2) = env_nonempty_path("SHADOW_KUZU_L2_DB_PATH") {
            if env_l2.exists() || self.config.isolated_mode {
                return env_l2;
            }
        }
        if !self.config.isolated_mode {
            for cand in [
                resolve_shadow_data_root().join("movy_engine/kuzu_l2_db"),
                PathBuf::from("/srv/shadow/prod/data/movy_engine/kuzu_l2_db"),
                PathBuf::from("/srv/shadow/prod/repo/data/movy_engine/kuzu_l2_db"),
            ] {
                if cand.exists() {
                    return cand;
                }
            }
        }
        let base_l2 = self.config.base_data_dir.join("memory").join("kuzu_l2_db");
        if base_l2.exists() {
            return base_l2;
        }
        if !self.config.isolated_mode {
            let rel_l2 = PathBuf::from("data/memory/kuzu_l2_db");
            if rel_l2.exists() {
                return rel_l2;
            }
        }
        self.config.kuzu_db_path.clone()
    }

    pub(crate) fn kuzu_query_timeout() -> Duration {
        let secs = std::env::var("SHADOW_KUZU_QUERY_TIMEOUT_SECS")
            .ok()
            .and_then(|v| v.trim().parse::<u64>().ok())
            .unwrap_or(15)
            .clamp(1, 60);
        Duration::from_secs(secs)
    }

    /// Ladybug has a separate reader/writer budget from legacy Kùzu. A cold
    /// read-only connection to the production CPG store can exceed the
    /// legacy 15-second Kùzu default without being wedged; keep the bound
    /// explicit and configurable instead of silently changing backends.
    pub(crate) fn ladybug_query_timeout() -> Duration {
        let secs = std::env::var("SHADOW_LADYBUG_QUERY_TIMEOUT_SECS")
            .ok()
            .and_then(|v| v.trim().parse::<u64>().ok())
            .unwrap_or(120)
            .clamp(15, 3600);
        Duration::from_secs(secs)
    }

    /// Executes a real Cypher query against the embedded KùzuDB (`data/memory/kuzu_db`) with bounded timeout.
    pub fn query_kuzu_cypher(&self, cypher: &str) -> Result<serde_json::Value, String> {
        let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg(&script_path)
            .arg("--db-path")
            .arg(&self.config.kuzu_db_path)
            .arg("--query")
            .arg(cypher);
        let out = run_command_with_timeout(cmd, Self::kuzu_query_timeout())
            .map_err(|e| format!("Failed to invoke KùzuDB bridge ({}): {}", py_bin, e))?;

        if !out.status.success() {
            let stderr = String::from_utf8_lossy(&out.stderr);
            return Err(format!("KùzuDB query failed: {}", stderr.trim()));
        }

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());

        serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse KùzuDB JSON ({}): {}", e, last_line))
    }

    /// Exports a Kùzu CPG subgraph into 4 formats (Arrow, Pandas DataFrame, NetworkX, PyG) via KuzuCpgEngine.
    pub fn export_kuzu_4_formats(&self, cypher: &str) -> Result<serde_json::Value, String> {
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let py_code = format!(
            r#"
import sys, json
sys.path.insert(0, ".")
try:
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
    engine = KuzuCpgEngine(db_path=r"{}", reset_existing=False, read_only=True)
    try:
        if hasattr(engine, "export_query_in_4_formats"):
            res = engine.export_query_in_4_formats(r"""{}""")
        elif hasattr(engine, "export_subgraph"):
            res = engine.export_subgraph(r"""{}""")
        else:
            raise AttributeError("KuzuCpgEngine missing export_query_in_4_formats")
    finally:
        engine.close()
    clean = {{}}
    for k, v in res.items():
        if isinstance(v, (dict, list, str, int, float, bool)) or v is None:
            clean[k] = v
        else:
            clean[k] = str(v)
    print(json.dumps(clean))
except Exception as e:
    print(json.dumps({{"status": "error", "message": str(e)}}))
"#,
            self.config.kuzu_db_path.display(),
            cypher,
            cypher
        );

        let out = std::process::Command::new(&py_bin)
            .arg("-c")
            .arg(&py_code)
            .output()
            .map_err(|e| format!("Failed to invoke python for Kùzu 4-format export: {}", e))?;

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());
        serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse Kùzu 4-format export JSON: {}", e))
    }

    fn resolve_default_cpg_db_path(&self) -> PathBuf {
        let configured_ladybug = self.config.ladybug_db_path();
        let sibling_ladybug = self
            .config
            .kuzu_db_path
            .parent()
            .map(|parent| parent.join("ladybug_cpg_v27.lbug"));
        for candidate in [
            sibling_ladybug,
            Some(configured_ladybug.clone()),
            Some(PathBuf::from("data/memory/ladybug_cpg_v27.lbug")),
        ]
        .into_iter()
        .flatten()
        {
            if candidate.exists() {
                return candidate;
            }
        }

        let sibling_legacy = self
            .config
            .kuzu_db_path
            .parent()
            .map(|parent| parent.join("kuzu_cpg.db"));
        for candidate in [
            sibling_legacy,
            Some(self.config.base_data_dir.join("memory").join("kuzu_cpg.db")),
            Some(PathBuf::from("data/memory/kuzu_cpg.db")),
        ]
        .into_iter()
        .flatten()
        {
            if candidate.exists() {
                eprintln!(
                    "[CPG][FALLBACK] source_backend=kuzu_legacy_fallback path={} ladybug_primary_missing={}",
                    candidate.display(),
                    configured_ladybug.display()
                );
                return candidate;
            }
        }
        // Never fall back to the L2 `kuzu_db`: CPG tables must not be created in a foreign store.
        // Preserve the legacy public missing-path contract for existing callers. The new primary
        // default remains available via `StorageRouterConfig::ladybug_db_path()` and is selected
        // whenever Ladybug exists or is explicitly configured; no store is created implicitly.
        self.config.base_data_dir.join("memory").join("kuzu_cpg.db")
    }

    fn resolve_cpg_db_path_impl(&self, require_existing_ladybug: bool) -> PathBuf {
        for key in [
            "SHADOW_LADYBUG_CPG_DB_PATH",
            "SHADOW_LADYBUG_DB_PATH",
            "SHADOW_LBUG_CPG_DB_PATH",
        ] {
            if let Ok(p) = std::env::var(key) {
                let trimmed = p.trim();
                if trimmed.is_empty() {
                    continue;
                }
                let pb = PathBuf::from(trimmed);
                if !require_existing_ladybug || pb.exists() {
                    return pb;
                }
            }
        }
        if let Ok(p) = std::env::var("SHADOW_KUZU_CPG_DB_PATH") {
            let trimmed = p.trim();
            if !trimmed.is_empty() {
                let pb = PathBuf::from(trimmed);
                if pb.exists() {
                    eprintln!(
                        "[CPG][FALLBACK] source_backend=kuzu_legacy_fallback path={}",
                        pb.display()
                    );
                    return pb;
                }
            }
        }
        self.resolve_default_cpg_db_path()
    }

    /// Writer resolution: an explicit Ladybug path may be created on first write.
    pub fn resolve_kuzu_cpg_db_path(&self) -> PathBuf {
        self.resolve_cpg_db_path_impl(false)
    }

    /// Primary LadybugDB path used by CPG readers/writers before the legacy Kùzu fallback.
    pub fn resolve_ladybug_db_path(&self) -> PathBuf {
        self.config.ladybug_db_path()
    }

    pub fn cpg_source_backend(&self) -> &'static str {
        let path = self.resolve_kuzu_cpg_db_path_for_read();
        if !path.exists() {
            "missing"
        } else if Self::is_ladybug_cpg_db_path(&path) {
            "ladybug"
        } else {
            "kuzu_legacy_fallback"
        }
    }

    /// Reader resolution: only existing Ladybug candidates are selected.
    pub fn resolve_kuzu_cpg_db_path_for_read(&self) -> PathBuf {
        self.resolve_cpg_db_path_impl(true)
    }

    /// Writes a bridge payload to a temp file; Windows caps argv at ~32 KiB, which large ASTs exceed.
    fn write_cpg_bridge_payload(payload: &serde_json::Value) -> Result<PathBuf, String> {
        static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        let seq = SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let path = std::env::temp_dir().join(format!(
            "shadow_cpg_payload_{}_{}.json",
            std::process::id(),
            seq
        ));
        std::fs::write(&path, payload.to_string()).map_err(|e| {
            format!(
                "Failed to write CPG bridge payload {}: {}",
                path.display(),
                e
            )
        })?;
        Ok(path)
    }

    /// Zero-JSON Ladybug bridge payload: scalar parameters are length-prefixed and typed.
    fn write_ladybug_cpg_bridge_payload(
        repo_root: &str,
        cpg_db: &Path,
        statements: &[ParameterizedCypherStatement],
    ) -> Result<PathBuf, String> {
        fn push_u32(out: &mut Vec<u8>, value: usize) -> Result<(), String> {
            let value = u32::try_from(value)
                .map_err(|_| "Ladybug bridge payload exceeds u32".to_string())?;
            out.extend_from_slice(&value.to_le_bytes());
            Ok(())
        }
        fn push_string(out: &mut Vec<u8>, value: &str) -> Result<(), String> {
            push_u32(out, value.len())?;
            out.extend_from_slice(value.as_bytes());
            Ok(())
        }
        fn push_value(out: &mut Vec<u8>, value: &serde_json::Value) -> Result<(), String> {
            if value.is_null() {
                out.push(0);
            } else if let Some(value) = value.as_bool() {
                out.extend_from_slice(&[1, u8::from(value)]);
            } else if let Some(value) = value.as_i64() {
                out.push(2);
                out.extend_from_slice(&value.to_le_bytes());
            } else if let Some(value) = value.as_u64() {
                out.push(3);
                out.extend_from_slice(&value.to_le_bytes());
            } else if let Some(value) = value.as_f64() {
                out.push(4);
                out.extend_from_slice(&value.to_le_bytes());
            } else if let Some(value) = value.as_str() {
                out.push(5);
                push_string(out, value)?;
            } else {
                return Err("Ladybug binary bridge accepts scalar parameters only".to_string());
            }
            Ok(())
        }

        let mut bytes = b"LBUGCPG1".to_vec();
        push_string(&mut bytes, repo_root)?;
        push_string(&mut bytes, &cpg_db.display().to_string())?;
        let ddl: Vec<&str> = Self::LBUG_CPG_NODE_COMPATIBILITY_DDL
            .iter()
            .chain(Self::CPG_AST_SCHEMA_DDL.iter())
            .copied()
            .collect();
        push_u32(&mut bytes, ddl.len())?;
        for statement in ddl {
            push_string(&mut bytes, statement)?;
        }
        push_u32(&mut bytes, statements.len())?;
        for statement in statements {
            push_string(&mut bytes, &statement.query)?;
            push_u32(&mut bytes, statement.parameters.len())?;
            for (key, value) in &statement.parameters {
                push_string(&mut bytes, key)?;
                push_value(&mut bytes, value)?;
            }
        }
        static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        let seq = SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let path = std::env::temp_dir().join(format!(
            "shadow_ladybug_cpg_payload_{}_{}.lbugbin",
            std::process::id(),
            seq
        ));
        std::fs::write(&path, bytes).map_err(|e| {
            format!(
                "Failed to write Ladybug binary bridge payload {}: {}",
                path.display(),
                e
            )
        })?;
        Ok(path)
    }

    /// Pure function producing parameterized Cypher MERGE statements to persist
    /// parsed tree-sitter AST nodes into Kùzu `CpgNode`, `AstNode`, and `AST_CHILD` tables.
    /// Strictly uses MERGE/append semantics with zero string interpolation into Cypher.
    pub fn build_cpg_ast_merge_statements(
        package_name: &str,
        module_name: &str,
        nodes: &[crate::vm_execution_bridge::TreeSitterAstNode],
    ) -> Vec<ParameterizedCypherStatement> {
        let mut statements = Vec::new();
        if nodes.is_empty() {
            return statements;
        }

        // Map node ID to enclosing function name by walking parent chain
        let mut enclosing_fn_map: std::collections::HashMap<usize, String> =
            std::collections::HashMap::new();
        for node in nodes {
            let mut curr_parent = node.parent_id;
            let mut found_fn = String::new();
            while let Some(pid) = curr_parent {
                if let Some(pnode) = nodes.iter().find(|n| n.id == pid) {
                    if pnode.kind == "function_definition" || pnode.kind == "function" {
                        if let Some(ref fname) = pnode.name {
                            found_fn = fname.clone();
                            break;
                        }
                    }
                    curr_parent = pnode.parent_id;
                } else {
                    break;
                }
            }
            if !found_fn.is_empty() {
                enclosing_fn_map.insert(node.id, found_fn);
            }
        }

        // 1. Generate CpgNode MERGE statements for significant definitions (module, function, struct)
        for node in nodes {
            let is_significant = node.kind == "module_definition"
                || node.kind == "module"
                || node.kind == "function_definition"
                || node.kind == "function"
                || node.kind == "struct_definition"
                || node.kind == "struct";

            if is_significant {
                let (cpg_node_id, fn_name, is_entry) = match node.kind.as_str() {
                    "function_definition" | "function" => {
                        let fname = node.name.as_deref().unwrap_or("anonymous_fn");
                        let entry = node
                            .text
                            .as_deref()
                            .map(|t| t.contains("entry"))
                            .unwrap_or(false);
                        (
                            format!("{}::{}::{}", package_name, module_name, fname),
                            fname.to_string(),
                            entry,
                        )
                    }
                    "struct_definition" | "struct" => {
                        let sname = node.name.as_deref().unwrap_or("anonymous_struct");
                        (
                            format!("{}::{}::{}", package_name, module_name, sname),
                            String::new(),
                            false,
                        )
                    }
                    _ => (
                        format!("{}::{}", package_name, module_name),
                        String::new(),
                        false,
                    ),
                };

                let mut params = std::collections::HashMap::new();
                params.insert("nid".to_string(), serde_json::json!(cpg_node_id));
                params.insert("proto".to_string(), serde_json::json!(package_name));
                params.insert("mod".to_string(), serde_json::json!(module_name));
                params.insert("fn".to_string(), serde_json::json!(fn_name));
                params.insert("ntype".to_string(), serde_json::json!(node.kind));
                params.insert("entry".to_string(), serde_json::json!(is_entry));

                statements.push(ParameterizedCypherStatement {
                    query: "MERGE (c:CpgNode {node_id: $nid}) SET c.protocol_name = $proto, c.module_id = $mod, c.function_name = $fn, c.node_type = $ntype, c.is_entry = $entry".to_string(),
                    parameters: params,
                });
            }
        }

        // 2. Generate AstNode MERGE statement for every parsed node
        for node in nodes {
            let ast_node_id = format!("{}::{}::ast_{}", package_name, module_name, node.id);
            let fn_name = enclosing_fn_map.get(&node.id).cloned().unwrap_or_default();
            let cpg_node_id = if !fn_name.is_empty() {
                format!("{}::{}::{}", package_name, module_name, fn_name)
            } else {
                format!("{}::{}", package_name, module_name)
            };

            let code_snippet = node.name.as_deref().or(node.text.as_deref()).unwrap_or("");

            let mut params = std::collections::HashMap::new();
            params.insert("nid".to_string(), serde_json::json!(ast_node_id));
            params.insert("cpg".to_string(), serde_json::json!(cpg_node_id));
            params.insert("mod".to_string(), serde_json::json!(module_name));
            params.insert("fn".to_string(), serde_json::json!(fn_name));
            params.insert("kind".to_string(), serde_json::json!(node.kind));
            params.insert("code".to_string(), serde_json::json!(code_snippet));
            params.insert(
                "line".to_string(),
                serde_json::json!(node.start_line as i64),
            );

            statements.push(ParameterizedCypherStatement {
                query: "MERGE (a:AstNode {node_id: $nid}) SET a.cpg_node_id = $cpg, a.module_id = $mod, a.function_name = $fn, a.ast_kind = $kind, a.code_text = $code, a.line_number = $line".to_string(),
                parameters: params,
            });
        }

        // 3. Generate AST_CHILD relationship statements for edges from parent to child
        for node in nodes {
            if let Some(pid) = node.parent_id {
                let parent_ast_id = format!("{}::{}::ast_{}", package_name, module_name, pid);
                let child_ast_id = format!("{}::{}::ast_{}", package_name, module_name, node.id);
                let role = node.field_name.as_deref().unwrap_or("child");

                let mut params = std::collections::HashMap::new();
                params.insert("src".to_string(), serde_json::json!(parent_ast_id));
                params.insert("dst".to_string(), serde_json::json!(child_ast_id));
                params.insert("role".to_string(), serde_json::json!(role));
                params.insert("idx".to_string(), serde_json::json!(node.id as i64));

                statements.push(ParameterizedCypherStatement {
                    query: "MATCH (p:AstNode {node_id: $src}), (c:AstNode {node_id: $dst}) MERGE (p)-[r:AST_CHILD {child_role: $role, child_index: $idx}]->(c)".to_string(),
                    parameters: params,
                });
            }
        }

        statements
    }

    /// Additive DDL mirroring `KuzuCpgEngine.init_schema` (`edge_memory/kuzu_cpg_engine.py`), because
    /// older `kuzu_cpg.db` stores predate the `AstNode`/`AST_CHILD` tables. Never drops or resets.
    pub const CPG_AST_SCHEMA_DDL: [&'static str; 2] = [
        "CREATE NODE TABLE IF NOT EXISTS AstNode (node_id STRING, cpg_node_id STRING, module_id STRING, function_name STRING, ast_kind STRING, code_text STRING, line_number INT64, PRIMARY KEY (node_id))",
        "CREATE REL TABLE IF NOT EXISTS AST_CHILD (FROM AstNode TO AstNode, child_role STRING, child_index INT64)",
    ];

    /// Ladybug keeps `cpg_id` as primary key and exposes the legacy CPG reader fields additively.
    /// `IF NOT EXISTS` makes this a no-op once `LadybugGraphEngine.ensure_v27_schema` owns them.
    const LBUG_CPG_NODE_COMPATIBILITY_DDL: [&'static str; 4] = [
        "ALTER TABLE CpgNode ADD IF NOT EXISTS node_id STRING",
        "ALTER TABLE CpgNode ADD IF NOT EXISTS protocol_name STRING",
        "ALTER TABLE CpgNode ADD IF NOT EXISTS node_type STRING",
        "ALTER TABLE CpgNode ADD IF NOT EXISTS is_entry BOOL",
    ];

    fn normalize_cpg_path(path: &Path) -> PathBuf {
        if let Ok(canonical) = std::fs::canonicalize(path) {
            return canonical;
        }
        let absolute = if path.is_absolute() {
            path.to_path_buf()
        } else {
            std::env::current_dir()
                .unwrap_or_else(|_| PathBuf::from("."))
                .join(path)
        };
        let mut normalized = PathBuf::new();
        for component in absolute.components() {
            match component {
                std::path::Component::CurDir => {}
                std::path::Component::ParentDir => {
                    normalized.pop();
                }
                other => normalized.push(other.as_os_str()),
            }
        }
        normalized
    }

    pub fn is_ladybug_cpg_db_path(path: &Path) -> bool {
        let normalized_path = Self::normalize_cpg_path(path);
        if [
            "SHADOW_LADYBUG_CPG_DB_PATH",
            "SHADOW_LADYBUG_DB_PATH",
            "SHADOW_LBUG_CPG_DB_PATH",
        ]
        .iter()
        .any(|key| {
            std::env::var(key).ok().is_some_and(|value| {
                Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == normalized_path
            })
        }) {
            return true;
        }
        if std::env::var("SHADOW_KUZU_CPG_DB_PATH")
            .ok()
            .is_some_and(|value| {
                Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == normalized_path
            })
        {
            return false;
        }
        path.file_name()
            .and_then(|name| name.to_str())
            .is_some_and(|name| name.eq_ignore_ascii_case("ladybug_cpg_v27.lbug"))
            || path
                .extension()
                .and_then(|extension| extension.to_str())
                .is_some_and(|extension| extension.eq_ignore_ascii_case("lbug"))
    }

    pub fn validate_cpg_backend_configuration(path: &Path) -> Result<(), String> {
        let normalized_path = Self::normalize_cpg_path(path);
        let ladybug_override = [
            "SHADOW_LADYBUG_CPG_DB_PATH",
            "SHADOW_LADYBUG_DB_PATH",
            "SHADOW_LBUG_CPG_DB_PATH",
        ]
        .iter()
        .any(|key| {
            std::env::var(key).ok().is_some_and(|value| {
                Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == normalized_path
            })
        });
        let kuzu_override = std::env::var("SHADOW_KUZU_CPG_DB_PATH")
            .ok()
            .is_some_and(|value| {
                Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path()) == normalized_path
            });
        if ladybug_override && kuzu_override {
            return Err(format!(
                "ambiguous CPG backend configuration: Ladybug and Kùzu overrides resolve to the same store {}",
                path.display()
            ));
        }
        Ok(())
    }

    /// Ladybug variant of the AST writer statements. AstNode/AST_CHILD stay identical; only
    /// CpgNode uses its native `cpg_id` key while writing both identity/property contracts.
    pub fn build_ladybug_cpg_ast_merge_statements(
        package_name: &str,
        module_name: &str,
        nodes: &[crate::vm_execution_bridge::TreeSitterAstNode],
    ) -> Vec<ParameterizedCypherStatement> {
        let mut statements = Self::build_cpg_ast_merge_statements(package_name, module_name, nodes);
        for stmt in &mut statements {
            if stmt.query.starts_with("MERGE (c:CpgNode {node_id: $nid})") {
                stmt.query = "MERGE (c:CpgNode {cpg_id: $nid}) SET c.node_id = $nid, c.protocol = $proto, c.protocol_name = $proto, c.module_id = $mod, c.function_name = $fn, c.node_type = $ntype, c.is_entry = $entry".to_string();
            }
        }
        statements
    }

    /// Persists parsed AST nodes through the backend-specific embedded graph bridge.
    pub fn persist_cpg_ast_nodes(
        &self,
        package_name: &str,
        module_name: &str,
        nodes: &[crate::vm_execution_bridge::TreeSitterAstNode],
    ) -> Result<usize, String> {
        let statements = Self::build_cpg_ast_merge_statements(package_name, module_name, nodes);
        if statements.is_empty() {
            return Ok(0);
        }

        let cpg_db = self.resolve_kuzu_cpg_db_path();
        let explicit_ladybug_override = [
            "SHADOW_LADYBUG_CPG_DB_PATH",
            "SHADOW_LADYBUG_DB_PATH",
            "SHADOW_LBUG_CPG_DB_PATH",
        ]
        .iter()
        .any(|key| {
            std::env::var(key).ok().is_some_and(|value| {
                Self::normalize_cpg_path(PathBuf::from(value.trim()).as_path())
                    == Self::normalize_cpg_path(&cpg_db)
            })
        });
        if !cpg_db.exists() && !explicit_ladybug_override {
            return Err(format!(
                "Kùzu CPG database not found at {}",
                cpg_db.display()
            ));
        }
        Self::validate_cpg_backend_configuration(&cpg_db)?;

        let ladybug_backend = Self::is_ladybug_cpg_db_path(&cpg_db);
        let statements = if ladybug_backend {
            Self::build_ladybug_cpg_ast_merge_statements(package_name, module_name, nodes)
        } else {
            statements
        };

        let (py_bin, kuzu_script) = self.resolve_python_and_kuzu_script();
        let script_path = std::fs::canonicalize(&kuzu_script).unwrap_or(kuzu_script);
        let repo_root = script_path
            .parent()
            .and_then(Path::parent)
            .map(|path| path.display().to_string())
            .unwrap_or_else(|| ".".to_string());
        let ladybug_py_code = r#"
import sys, struct

def read_u32(data, pos):
    return struct.unpack_from("<I", data, pos)[0], pos + 4

def read_string(data, pos):
    size, pos = read_u32(data, pos)
    return data[pos:pos + size].decode("utf-8"), pos + size

def read_value(data, pos):
    tag = data[pos]
    pos += 1
    if tag == 0:
        return None, pos
    if tag == 1:
        return bool(data[pos]), pos + 1
    if tag == 2:
        return struct.unpack_from("<q", data, pos)[0], pos + 8
    if tag == 3:
        return struct.unpack_from("<Q", data, pos)[0], pos + 8
    if tag == 4:
        return struct.unpack_from("<d", data, pos)[0], pos + 8
    if tag == 5:
        return read_string(data, pos)
    raise ValueError("unsupported Ladybug binary parameter tag")

written = 0
expected = 0
try:
    data = open(sys.argv[1], "rb").read()
    if not data.startswith(b"LBUGCPG1"):
        raise ValueError("invalid Ladybug binary payload magic")
    pos = 8
    repo_root, pos = read_string(data, pos)
    db_path, pos = read_string(data, pos)
    ddl_count, pos = read_u32(data, pos)
    ddl = []
    for _ in range(ddl_count):
        item, pos = read_string(data, pos)
        ddl.append(item)
    statement_count, pos = read_u32(data, pos)
    statements = []
    for _ in range(statement_count):
        query, pos = read_string(data, pos)
        parameter_count, pos = read_u32(data, pos)
        parameters = {}
        for _ in range(parameter_count):
            key, pos = read_string(data, pos)
            value, pos = read_value(data, pos)
            parameters[key] = value
        statements.append((query, parameters))
    if pos != len(data):
        raise ValueError("trailing bytes in Ladybug binary payload")
    expected = len(statements)
    if repo_root and repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from pathlib import Path
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    from edge_memory.ladybug_graph_engine import LadybugGraphEngine
    with LadybugGraphEngine(db_path, read_only=False, ensure_schema=False) as eng:
        eng.ensure_v27_schema()
        for item in ddl:
            eng._exec(item)
        eng._exec("BEGIN TRANSACTION")
        try:
            for query, parameters in statements:
                eng._exec(query, parameters)
                written += 1
            eng._exec("COMMIT")
        except Exception:
            eng._exec("ROLLBACK")
            raise
    sys.stdout.buffer.write(struct.pack("<III", 1, written, expected))
except Exception as e:
    message = str(e).encode("utf-8", errors="replace")[:512]
    sys.stdout.buffer.write(struct.pack("<III", 0, written, expected) + message)
"#;
        let legacy_py_code = r#"
import sys, json
try:
    import kuzu
    payload = json.load(open(sys.argv[1], encoding="utf-8"))
    db = kuzu.Database(payload["db_path"])
    conn = kuzu.Connection(db)
    for ddl in payload["schema"]:
        conn.execute(ddl)
    written = 0
    conn.execute("BEGIN TRANSACTION")
    try:
        for stmt in payload["statements"]:
            conn.execute(stmt["query"], stmt.get("parameters") or {})
            written += 1
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    print(json.dumps({"written": written, "status": "ok"}))
except Exception as e:
    print(json.dumps({"written": 0, "status": "error", "error": str(e)}))
"#;
        let py_code = if ladybug_backend {
            ladybug_py_code
        } else {
            legacy_py_code
        };
        let expected_written = statements.len();
        let payload_path = if ladybug_backend {
            Self::write_ladybug_cpg_bridge_payload(&repo_root, &cpg_db, &statements)?
        } else {
            let payload = serde_json::json!({
                "db_path": cpg_db.display().to_string(),
                "repo_root": repo_root,
                "schema": Self::CPG_AST_SCHEMA_DDL,
                "compatibility_schema": Self::LBUG_CPG_NODE_COMPATIBILITY_DDL,
                "statements": statements,
            });
            Self::write_cpg_bridge_payload(&payload)?
        };
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg("-c").arg(py_code).arg(&payload_path);
        let run = run_command_with_timeout(
            cmd,
            if ladybug_backend {
                Self::ladybug_query_timeout()
            } else {
                Self::kuzu_query_timeout()
            },
        );
        let _ = std::fs::remove_file(&payload_path);
        let out = run.map_err(|e| {
            format!(
                "Failed to invoke Kùzu CPG persistence bridge ({}): {}",
                py_bin, e
            )
        })?;

        if !out.status.success() {
            let stderr = String::from_utf8_lossy(&out.stderr);
            return Err(format!("Kùzu CPG persistence failed: {}", stderr.trim()));
        }

        if ladybug_backend {
            if out.stdout.len() < 12 {
                return Err("Ladybug binary bridge returned a truncated status".to_string());
            }
            let ok = u32::from_le_bytes(out.stdout[0..4].try_into().expect("four status bytes"));
            let written =
                u32::from_le_bytes(out.stdout[4..8].try_into().expect("four written bytes"))
                    as usize;
            let reported_expected =
                u32::from_le_bytes(out.stdout[8..12].try_into().expect("four expected bytes"))
                    as usize;
            if ok == 0 {
                let message = String::from_utf8_lossy(&out.stdout[12..]);
                return Err(format!("Ladybug CPG execution error: {}", message.trim()));
            }
            if written != expected_written || reported_expected != expected_written {
                return Err(format!(
                    "Ladybug CPG persistence did not commit all statements: {}/{} (reported expected {})",
                    written, expected_written, reported_expected
                ));
            }
            return Ok(written);
        }

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());
        let val: serde_json::Value = serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse Kùzu CPG bridge JSON: {}", e))?;

        if val.get("status").and_then(|s| s.as_str()) == Some("error") {
            let err_msg = val
                .get("error")
                .and_then(|e| e.as_str())
                .unwrap_or("unknown error");
            return Err(format!("Kùzu CPG execution error: {}", err_msg));
        }

        let written = val
            .get("written")
            .and_then(|w| w.as_u64())
            .and_then(|w| usize::try_from(w).ok())
            .ok_or_else(|| {
                "Kùzu CPG persistence response is missing a valid written count".to_string()
            })?;
        if val.get("status").and_then(|s| s.as_str()) != Some("ok") || written != expected_written {
            return Err(format!(
                "Kùzu CPG persistence did not commit all statements: {}/{}",
                written, expected_written
            ));
        }
        Ok(written)
    }

    /// Pure function building the parameterized Cypher query to count AST/CPG facts for a module.
    /// Ladybug and legacy Kùzu both read through the additive `node_id`/`protocol_name` contract.
    pub fn build_cpg_fact_count_query(
        package_name: &str,
        module_name: &str,
    ) -> ParameterizedCypherStatement {
        let mut params = std::collections::HashMap::new();
        params.insert("pkg".to_string(), serde_json::json!(package_name));
        params.insert("mod".to_string(), serde_json::json!(module_name));
        let prefix = format!("{}::{}", package_name, module_name);
        params.insert("prefix".to_string(), serde_json::json!(prefix));
        ParameterizedCypherStatement {
            query: "MATCH (a:AstNode), (c:CpgNode) WHERE a.cpg_node_id = c.node_id AND c.protocol_name = $pkg AND (a.module_id = $mod OR a.module_id = $prefix) RETURN count(a) AS fact_count".to_string(),
            parameters: params,
        }
    }

    /// Reader function that queries Kùzu CPG database for recorded AST facts for a given module.
    /// Designed for mission selection to query CPG grounding for target modules.
    pub fn cpg_fact_count_for_module(
        &self,
        package_name: &str,
        module_name: &str,
    ) -> Result<usize, String> {
        let stmt = Self::build_cpg_fact_count_query(package_name, module_name);
        let cpg_db = self.resolve_kuzu_cpg_db_path_for_read();
        if !cpg_db.exists() {
            return Err(format!(
                "Kùzu CPG database not found at {}",
                cpg_db.display()
            ));
        }
        Self::validate_cpg_backend_configuration(&cpg_db)?;
        let ladybug_backend = Self::is_ladybug_cpg_db_path(&cpg_db);
        eprintln!(
            "[CPG-AST] source_backend={} db={} module={}::{}",
            if ladybug_backend {
                "ladybug"
            } else {
                "kuzu_legacy_fallback"
            },
            cpg_db.display(),
            package_name,
            module_name
        );
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let py_code = r#"
import sys, json
try:
    _dbmod = None
    payload = json.load(open(sys.argv[1], encoding="utf-8"))
    _candidates = ("ladybug", "real_ladybug") if payload.get("backend") == "ladybug" else ("kuzu",)
    for _cand in _candidates:
        try:
            _dbmod = __import__(_cand)
            break
        except ImportError:
            continue
    if _dbmod is None:
        raise ImportError("No graph module available for the selected CPG backend")
    db = _dbmod.Database(payload["db_path"], read_only=True)
    conn = _dbmod.Connection(db)
    res = conn.execute(payload["query"], payload.get("parameters") or {})
    cnt = 0
    if res.has_next():
        row = res.get_next()
        cnt = int(row[0])
    print(json.dumps({"fact_count": cnt}))
except Exception as e:
    print(json.dumps({"fact_count": 0, "error": str(e)}))
"#;
        let payload = serde_json::json!({
            "db_path": cpg_db.display().to_string(),
            "backend": if ladybug_backend { "ladybug" } else { "kuzu" },
            "query": stmt.query,
            "parameters": stmt.parameters,
        });

        let payload_path = Self::write_cpg_bridge_payload(&payload)?;
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg("-c").arg(py_code).arg(&payload_path);
        let run = run_command_with_timeout(
            cmd,
            if ladybug_backend {
                Self::ladybug_query_timeout()
            } else {
                Self::kuzu_query_timeout()
            },
        );
        let _ = std::fs::remove_file(&payload_path);
        let out = run.map_err(|e| format!("Failed to query CPG fact count ({}): {}", py_bin, e))?;

        if !out.status.success() {
            return Err(format!(
                "Kùzu CPG fact count failed ({}): {}",
                out.status,
                String::from_utf8_lossy(&out.stderr).trim()
            ));
        }

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());
        let val: serde_json::Value = serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse CPG fact count JSON: {}", e))?;
        if let Some(err) = val.get("error").and_then(|e| e.as_str()) {
            return Err(format!("Kùzu CPG fact count error: {}", err));
        }
        val.get("fact_count")
            .and_then(|v| v.as_u64())
            .and_then(|n| usize::try_from(n).ok())
            .ok_or_else(|| "Kùzu CPG fact count response is missing a valid count".to_string())
    }

    /// Bulk reader: AST fact counts qualified by CPG source protocol and module.
    pub fn cpg_ast_fact_counts_by_module(
        &self,
    ) -> Result<std::collections::HashMap<String, usize>, String> {
        let cpg_db = self.resolve_kuzu_cpg_db_path_for_read();
        if !cpg_db.exists() {
            return Err(format!(
                "Kùzu CPG database not found at {}",
                cpg_db.display()
            ));
        }
        Self::validate_cpg_backend_configuration(&cpg_db)?;
        let ladybug_backend = Self::is_ladybug_cpg_db_path(&cpg_db);
        eprintln!(
            "[CPG-AST] bulk source_backend={} db={}",
            if ladybug_backend {
                "ladybug"
            } else {
                "kuzu_legacy_fallback"
            },
            cpg_db.display()
        );
        let (py_bin, _) = self.resolve_python_and_kuzu_script();
        let py_code = r#"
import sys, json
try:
    _dbmod = None
    payload = json.load(open(sys.argv[1], encoding="utf-8"))
    _candidates = ("ladybug", "real_ladybug") if payload.get("backend") == "ladybug" else ("kuzu",)
    for _cand in _candidates:
        try:
            _dbmod = __import__(_cand)
            break
        except ImportError:
            continue
    if _dbmod is None:
        raise ImportError("No graph module available for the selected CPG backend")
    db = _dbmod.Database(payload["db_path"], read_only=True)
    conn = _dbmod.Connection(db)
    res = conn.execute("MATCH (a:AstNode), (c:CpgNode) WHERE a.cpg_node_id = c.node_id RETURN c.protocol_name, a.module_id, count(a)")
    out = {}
    while res.has_next():
        row = res.get_next()
        protocol = str(row[0] or "").strip()
        module = str(row[1] or "").rsplit("::", 1)[-1].strip()
        if not protocol or not module:
            raise ValueError("CPG AST source identity is missing")
        key = f"{protocol}::{module}"
        out[key] = out.get(key, 0) + int(row[2])
    print(json.dumps({"counts": out}))
except Exception as e:
    print(json.dumps({"counts": {}, "error": str(e)}))
"#;
        let payload = serde_json::json!({
            "db_path": cpg_db.display().to_string(),
            "backend": if ladybug_backend { "ladybug" } else { "kuzu" },
        });
        let payload_path = Self::write_cpg_bridge_payload(&payload)?;
        let mut cmd = std::process::Command::new(&py_bin);
        cmd.arg("-c").arg(py_code).arg(&payload_path);
        let run = run_command_with_timeout(
            cmd,
            if ladybug_backend {
                Self::ladybug_query_timeout()
            } else {
                Self::kuzu_query_timeout()
            },
        );
        let _ = std::fs::remove_file(&payload_path);
        let out =
            run.map_err(|e| format!("Failed to query CPG module counts ({}): {}", py_bin, e))?;
        if !out.status.success() {
            return Err(format!(
                "Kùzu CPG module count failed ({}): {}",
                out.status,
                String::from_utf8_lossy(&out.stderr).trim()
            ));
        }
        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());
        let val: serde_json::Value = serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse CPG module counts JSON: {}", e))?;
        if let Some(err) = val.get("error").and_then(|e| e.as_str()) {
            return Err(format!("Kùzu CPG module count error: {}", err));
        }
        Ok(Self::parse_cpg_module_counts(&val))
    }

    /// Normalizes qualified source keys for constant-time mission lookup; unqualified facts are rejected.
    pub fn parse_cpg_module_counts(
        val: &serde_json::Value,
    ) -> std::collections::HashMap<String, usize> {
        let mut map = std::collections::HashMap::new();
        if let Some(obj) = val.get("counts").and_then(|c| c.as_object()) {
            for (k, v) in obj {
                let Some((protocol, module)) = k.split_once("::") else {
                    eprintln!("[CPG-AST] rejected unqualified module count");
                    continue;
                };
                let protocol = crate::mission_filter::canonical_protocol_token(protocol);
                let module = module.trim().to_ascii_lowercase().replace(['-', ' '], "_");
                let n = v.as_u64().unwrap_or(0) as usize;
                if !protocol.is_empty() && !module.is_empty() && n > 0 {
                    let count = map.entry(format!("{protocol}::{module}")).or_insert(0usize);
                    *count = count.saturating_add(n);
                }
            }
        }
        map
    }

    /// TTL-cached bulk reader for the per-iteration mission selector (avoids a Kùzu subprocess per iteration).
    pub fn cpg_ast_fact_counts_cached(&self) -> std::collections::HashMap<String, usize> {
        static CACHE: std::sync::Mutex<
            Option<(std::time::Instant, std::collections::HashMap<String, usize>)>,
        > = std::sync::Mutex::new(None);
        let ttl = Duration::from_secs(300);
        if let Ok(guard) = CACHE.lock() {
            if let Some((at, map)) = guard.as_ref() {
                if at.elapsed() < ttl {
                    return map.clone();
                }
            }
        }
        let fresh = match self.cpg_ast_fact_counts_by_module() {
            Ok(m) => m,
            Err(e) => {
                eprintln!("[CPG-AST] reader unavailable: {}", e);
                std::collections::HashMap::new()
            }
        };
        if let Ok(mut guard) = CACHE.lock() {
            *guard = Some((std::time::Instant::now(), fresh.clone()));
        }
        fresh
    }
}
