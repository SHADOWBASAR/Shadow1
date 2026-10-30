//! Storage Router: 5 Knowledge Stores, Multi-Tier Mirroring & BigQuery <-> Neo4j <-> KùzuDB Failover + Cognee ECL.
//!
//! Implements Section 23 & PDF 4 (pp. 6-7):
//! - Primary Cloud: BigQuery (shadow-9cd16.shadow_asi_arch) & GCS
//! - Local Mirror & Failover: Neo4j Bolt (:7687) / HTTP (:7474) + Kùzu Embedded (kuzu_db) + Graphnosis (.gai) on Spot-VM, PC & Jetson
//! - Failover cascade: BIGQUERY_PRIMARY <-> NEO4J_FAILOVER <-> KUZU_EMBEDDED (LocalKuzuOffline)
//! - Cognee ECL Feedback Engine (`cognee_feedback.json` + Neo4j `CogneeFeedbackNode` + KùzuDB)
//! - Sophia III SQLite (`asi_arch_memory.db`) episodic memory
//! - Physical paths for the 5 Knowledge Stores:
//!   1. DokuwissenStore (Whitepapers, MVD, Audits, Solodit)
//!   2. CodewissenStore (Move AST, CFG, DFG Taint)
//!   3. LaufzeitwissenStore (Minimierte PTB Traces, Gas-Profile)
//!   4. VerifikationswissenStore (Unsat-Cores, Z3/cvc5 Theoreme, MSL Specs)
//!   5. GraphwissenStore (Kùzu CPG Kanten ACQUIRES_MUT etc.)

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use crate::framework_adapters::KnowledgeStoreClass;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum DataPlaneMode {
    BigQueryPrimary,
    Neo4jFailover,
    LocalKuzuOffline,
    KuzuEmbedded,
    CogneeEcl,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CogneeFeedbackSummary {
    pub insight_id: String,
    pub run_id: String,
    pub strategy_arm: String,
    pub failure_category: String,
    pub ucb1_penalty_delta: f64,
    pub cumulative_arm_penalty: f64,
    pub consecutive_contradictions: u32,
    pub harness_repair_rule: String,
    pub synced_to_neo4j: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StorageRouterConfig {
    pub base_data_dir: PathBuf,
    pub bq_project: String,
    pub bq_dataset: String,
    pub neo4j_bolt_url: String,
    pub neo4j_http_url: String,
    pub neo4j_user: String,
    pub neo4j_password: String,
    pub kuzu_db_path: PathBuf,
    pub sophia_db_path: PathBuf,
    pub cognee_feedback_path: PathBuf,
    pub graphnosis_gai_path: PathBuf,
    pub sync_delta_log_path: PathBuf,
    pub latest_bounties_path: PathBuf,
    pub active_mode: DataPlaneMode,
}

impl Default for StorageRouterConfig {
    fn default() -> Self {
        let base = if Path::new("/mnt/disks/shadow-data/Shadow1/data/memory").exists() {
            PathBuf::from("/mnt/disks/shadow-data/Shadow1/data")
        } else if Path::new("/home/or/shadow1/data/memory").exists() {
            PathBuf::from("/home/or/shadow1/data")
        } else if Path::new("../data/memory").exists() && !Path::new("data/memory/kuzu_db").exists() {
            PathBuf::from("../data")
        } else {
            PathBuf::from("data")
        };
        Self {
            base_data_dir: base.clone(),
            bq_project: "shadow-9cd16".to_string(),
            bq_dataset: "shadow_asi_arch".to_string(),
            neo4j_bolt_url: std::env::var("NEO4J_URI").unwrap_or_else(|_| "bolt://127.0.0.1:7687".to_string()),
            neo4j_http_url: std::env::var("NEO4J_HTTP_URL").unwrap_or_else(|_| "http://127.0.0.1:7474".to_string()),
            neo4j_user: std::env::var("NEO4J_USER").unwrap_or_else(|_| "neo4j".to_string()),
            neo4j_password: std::env::var("NEO4J_PASSWORD").unwrap_or_else(|_| "shadow2026!".to_string()),
            kuzu_db_path: base.join("memory").join("kuzu_db"),
            sophia_db_path: base.join("memory").join("asi_arch_memory.db"),
            cognee_feedback_path: base.join("memory").join("cognee_feedback.json"),
            graphnosis_gai_path: base.join("memory").join("graphnosis.gai"),
            sync_delta_log_path: base.join("memory").join("sync_delta_log.jsonl"),
            latest_bounties_path: base.join("memory").join("latest_verified_bounties.json"),
            active_mode: DataPlaneMode::BigQueryPrimary,
        }
    }
}

pub struct StorageRouter {
    pub config: StorageRouterConfig,
}

impl StorageRouter {
    pub fn new(config: StorageRouterConfig) -> Self {
        Self { config }
    }

    /// Resolves the canonical physical filesystem directory for any of the 5 knowledge stores.
    pub fn resolve_store_path(&self, store: KnowledgeStoreClass) -> PathBuf {
        self.config.base_data_dir.join("knowledge_stores").join(store.directory_name())
    }

    /// Switches data plane mode to Neo4j failover if BigQuery returns network timeout / egress block.
    pub fn switch_to_neo4j_failover(&mut self, reason: &str) {
        eprintln!("[STORAGE-ROUTER] Cloud BigQuery unreachable ({}); switching to local Neo4j failover", reason);
        self.config.active_mode = DataPlaneMode::Neo4jFailover;
    }

    /// Switches data plane mode to embedded KùzuDB if Neo4j is also unreachable.
    pub fn switch_to_kuzu_embedded(&mut self, reason: &str) {
        eprintln!("[STORAGE-ROUTER] Neo4j unreachable ({}); switching to local KùzuDB embedded failover", reason);
        self.config.active_mode = DataPlaneMode::KuzuEmbedded;
    }

    /// Recovers back to BigQuery primary once cloud connection is restored.
    pub fn restore_bigquery_primary(&mut self) {
        println!("[STORAGE-ROUTER] BigQuery primary restored");
        self.config.active_mode = DataPlaneMode::BigQueryPrimary;
    }

    /// Resolves the active Python interpreter and `edge_memory/kuzu_cpg_engine.py` script path.
    fn resolve_python_and_kuzu_script(&self) -> (String, PathBuf) {
        let python_candidates = [
            "/mnt/disks/shadow-data/Shadow1/.venv/bin/python3",
            "/home/or/shadow1/.venv/bin/python",
            "../.venv/bin/python3",
            ".venv/bin/python3",
            "../.venv/Scripts/python.exe",
            ".venv/Scripts/python.exe",
            "python3",
        ];
        let py_bin = python_candidates
            .iter()
            .find(|p| Path::new(p).exists())
            .copied()
            .unwrap_or("python3")
            .to_string();

        let script_candidates = [
            PathBuf::from("/mnt/disks/shadow-data/Shadow1/edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("/home/or/shadow1/edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("../edge_memory/kuzu_cpg_engine.py"),
            PathBuf::from("edge_memory/kuzu_cpg_engine.py"),
        ];
        let script_path = script_candidates
            .into_iter()
            .find(|p| p.exists())
            .unwrap_or_else(|| PathBuf::from("edge_memory/kuzu_cpg_engine.py"));

        (py_bin, script_path)
    }

    /// Executes a real Cypher query against the Neo4j HTTP Transactional Endpoint (`:7474/db/neo4j/tx/commit`).
    pub async fn query_neo4j_cypher(
        &self,
        statement: &str,
        parameters: serde_json::Value,
    ) -> Result<serde_json::Value, String> {
        let payload = serde_json::json!({
            "statements": [
                {
                    "statement": statement,
                    "parameters": parameters
                }
            ]
        });

        let http_client = reqwest::Client::new();
        let commit_url = format!("{}/db/neo4j/tx/commit", self.config.neo4j_http_url.trim_end_matches('/'));
        let resp = http_client
            .post(&commit_url)
            .basic_auth(&self.config.neo4j_user, Some(&self.config.neo4j_password))
            .header("Content-Type", "application/json")
            .header("Accept", "application/json")
            .json(&payload)
            .timeout(std::time::Duration::from_secs(5))
            .send()
            .await
            .map_err(|e| format!("Neo4j HTTP request failed: {}", e))?;

        if !resp.status().is_success() {
            return Err(format!("Neo4j HTTP status {}", resp.status()));
        }

        let body: serde_json::Value = resp
            .json()
            .await
            .map_err(|e| format!("Invalid Neo4j JSON response: {}", e))?;

        if let Some(errs) = body.get("errors").and_then(|e| e.as_array()) {
            if !errs.is_empty() {
                return Err(format!("Neo4j Cypher error: {:?}", errs));
            }
        }

        Ok(body)
    }

    /// Executes a real Cypher query against the embedded KùzuDB (`data/memory/kuzu_db`).
    pub fn query_kuzu_cypher(&self, cypher: &str) -> Result<serde_json::Value, String> {
        let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
        let out = std::process::Command::new(&py_bin)
            .arg(&script_path)
            .arg("--db-path")
            .arg(&self.config.kuzu_db_path)
            .arg("--query")
            .arg(cypher)
            .output()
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

    /// Writes a verified finding node & PRODUCED edge into embedded KùzuDB (`data/memory/kuzu_db`).
    pub fn write_kuzu_finding(
        &self,
        finding: &crate::result_schema::NormalizedResult,
    ) -> Result<serde_json::Value, String> {
        let (py_bin, script_path) = self.resolve_python_and_kuzu_script();
        let payload = serde_json::json!({
            "finding_id": finding.job_id,
            "property_id": finding.property_id,
            "protocol_name": finding.target_protocol,
            "channel": "Betrag",
            "delta_accum_net": finding.p_bounty_score * 1000.0,
            "reproducibility_score": finding.p_bounty_score,
            "checkpoint_seq": 100
        });

        let out = std::process::Command::new(&py_bin)
            .arg(&script_path)
            .arg("--db-path")
            .arg(&self.config.kuzu_db_path)
            .arg("--upsert-finding")
            .arg(payload.to_string())
            .output()
            .map_err(|e| format!("Failed to invoke KùzuDB upsert: {}", e))?;

        if !out.status.success() {
            let stderr = String::from_utf8_lossy(&out.stderr);
            return Err(format!("KùzuDB upsert failed: {}", stderr.trim()));
        }

        let stdout = String::from_utf8_lossy(&out.stdout);
        let last_line = stdout
            .lines()
            .rev()
            .find(|l| l.trim().starts_with('{'))
            .unwrap_or(stdout.trim());

        serde_json::from_str(last_line)
            .map_err(|e| format!("Failed to parse KùzuDB upsert JSON: {}", e))
    }

    /// Appends an unsynced transaction/record to the local sync_delta_log during failover.
    pub fn append_delta_log(&self, record: &serde_json::Value) -> std::io::Result<()> {
        use std::io::Write;
        if let Some(parent) = self.config.sync_delta_log_path.parent() {
            if !parent.exists() {
                std::fs::create_dir_all(parent)?;
            }
        }
        let mut file = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(&self.config.sync_delta_log_path)?;
        let line = serde_json::to_string(record)?;
        writeln!(file, "{}", line)?;
        Ok(())
    }

    /// Writes a verified finding with automatic BIGQUERY_PRIMARY <-> NEO4J_FAILOVER <-> KUZU_EMBEDDED routing.
    pub async fn write_verified_finding(
        &mut self,
        finding: &crate::result_schema::NormalizedResult,
        cloud_sync: &crate::cloud_sync::CloudSyncClient,
        auth_token: Option<&str>,
    ) -> Result<String, String> {
        // Enforce 7-Rule Anti-FP Gate verification before writeback
        finding.explain_gate_verdict(false)
            .map_err(|e| format!("GATE_REJECTION: Finding {} rejected by 7-Rule Gate: {}", finding.job_id, e))?;

        let finding_val = serde_json::json!({
            "job_id": finding.job_id,
            "property_id": finding.property_id,
            "target_protocol": finding.target_protocol,
            "target_module": finding.target_module,
            "evaluated_tool": finding.evaluated_tool,
            "secondary_tool": finding.secondary_tool,
            "p_bounty_score": finding.p_bounty_score,
            "package_digest": finding.package_digest,
            "status": "CONFIRMED_GROUND_TRUTH",
            "execution_status": format!("{:?}", finding.execution_status),
            "property_status": format!("{:?}", finding.property_status),
            "counterexample_witness": finding.counterexample_witness.as_ref().map(|w| serde_json::to_string(w).unwrap_or_else(|_| "{}".to_string())),
            "dual_tool_confirmation": finding.dual_tool_confirmation,
            "target_version": finding.target_version,
            "tool_version": finding.tool_version,
            "coverage_scope": finding.coverage_scope,
            "primary_solver_family": finding.primary_solver_family,
            "secondary_solver_family": finding.secondary_solver_family,
            "raw_payload": serde_json::to_string(finding).unwrap_or_else(|_| "{}".to_string())
        });

        if self.config.active_mode == DataPlaneMode::BigQueryPrimary {
            match cloud_sync.stream_to_bigquery(&[finding_val.clone()], auth_token).await {
                Ok(res) => return Ok(format!("BigQuery: {}", res.status)),
                Err(err) => {
                    self.switch_to_neo4j_failover(&err);
                }
            }
        }

        // Neo4j Failover Cypher transactional HTTP execution (:7474) with Basic Auth
        let cypher = "MERGE (f:FindingCandidateNode {finding_id: $finding_id}) \
                      SET f.property_id = $property_id, f.status = $status, f.target_protocol = $protocol, \
                          f.bounty_score = $score, f.package_digest = $digest, f.evaluated_tool = $evaluated_tool, \
                          f.secondary_tool = $secondary_tool, f.updated_at = timestamp() \
                      MERGE (dg:DualGraphNode {node_id: $finding_id}) \
                      SET dg.graph_plane = 'EXECUTION_GRAPH', dg.map_layer = 'Layer_6_Finding', \
                          dg.node_label = 'Finding', dg.protocol_name = $protocol, dg.package_version = $digest, \
                          dg.channel = 'Betrag', dg.title = $finding_id";
        let params = serde_json::json!({
            "finding_id": finding.job_id,
            "property_id": finding.property_id,
            "status": format!("{:?}", finding.property_status),
            "protocol": finding.target_protocol,
            "score": finding.p_bounty_score,
            "digest": finding.package_digest,
            "evaluated_tool": finding.evaluated_tool,
            "secondary_tool": finding.secondary_tool
        });

        let neo4j_ok = if self.config.active_mode != DataPlaneMode::KuzuEmbedded
            && self.config.active_mode != DataPlaneMode::LocalKuzuOffline
        {
            match self.query_neo4j_cypher(cypher, params).await {
                Ok(_) => true,
                Err(e) => {
                    self.switch_to_kuzu_embedded(&e);
                    false
                }
            }
        } else {
            false
        };

        // Always mirror verified findings to local embedded KùzuDB as well
        let _ = self.write_kuzu_finding(finding);

        // Append to sync_delta_log.jsonl for subsequent replay
        let _ = self.append_delta_log(&finding_val);

        if neo4j_ok {
            Ok("Neo4jFailover: saved_to_neo4j_kuzu_and_delta_log".to_string())
        } else {
            Ok("KuzuEmbedded: saved_to_kuzu_and_delta_log".to_string())
        }
    }

    /// Executes the Cognee Extract-Cognify-Load (ECL) feedback loop on a tool execution result,
    /// updating `data/memory/cognee_feedback.json` and syncing `CogneeFeedbackNode` to Neo4j.
    pub async fn apply_cognee_feedback(
        &mut self,
        run_id: &str,
        strategy_arm: &str,
        tool_name: &str,
        property_status: &str,
        error_message: &str,
    ) -> Result<CogneeFeedbackSummary, String> {
        let mut store_json: serde_json::Value = if self.config.cognee_feedback_path.exists() {
            let raw = std::fs::read_to_string(&self.config.cognee_feedback_path)
                .map_err(|e| format!("Failed to read cognee_feedback.json: {}", e))?;
            serde_json::from_str(&raw).unwrap_or_else(|_| serde_json::json!({}))
        } else {
            serde_json::json!({
                "format": "Cognee-ECL-v1",
                "strategy_penalties": {},
                "consecutive_contradictions": {},
                "harness_repair_rules": [],
                "insights": []
            })
        };

        let is_contradicted = property_status.eq_ignore_ascii_case("CONTRADICTED")
            || property_status.eq_ignore_ascii_case("FALSIFIED_FALSE_POSITIVE")
            || error_message.to_lowercase().contains("contradiction");

        let prev_cc = store_json
            .get("consecutive_contradictions")
            .and_then(|m| m.get(strategy_arm))
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as u32;

        let curr_cc = if is_contradicted {
            prev_cc + 1
        } else {
            prev_cc.saturating_sub(1)
        };

        let err_lower = error_message.to_lowercase();
        let (category, explanation, harness_rule, base_penalty) =
            if err_lower.contains("pause") || err_lower.contains("emergency") {
                (
                    "ADMIN_PAUSE_CAP_FP",
                    "Invariant violated under admin emergency pause state; should be guarded by !is_paused.",
                    "add_precondition: requires !package::state::is_emergency_paused(shared_state);",
                    -0.10_f64,
                )
            } else if err_lower.contains("oracle") || err_lower.contains("staleness") || err_lower.contains("timestamp") {
                (
                    "ORACLE_CONFIDENCE_LAG_FP",
                    "Oracle price deviation allowed by legitimate confidence interval / staleness threshold.",
                    "tighten_staleness_guard: requires clock.timestamp_ms - oracle.publish_time <= max_allowed_lag;",
                    -0.12_f64,
                )
            } else if err_lower.contains("missing function") || err_lower.contains("init_market") {
                (
                    "MISSING_HARNESS_HELPER",
                    "Fuzzer harness requires test initialization helper function.",
                    "inject_helper_function: fun init_market_for_testing(ctx: &mut TxContext);",
                    -0.05_f64,
                )
            } else {
                (
                    "OVERCONSTRAINED_SPEC",
                    "Solver refuted property under edge boundary conditions.",
                    "relax_postcondition_or_verify_revert_semantics",
                    -0.08_f64,
                )
            };

        let multiplier = if curr_cc >= 3 { 2.5 } else { 1.0 };
        let delta = ((base_penalty * multiplier) * 10000.0).round() / 10000.0;

        let prev_pen = store_json
            .get("strategy_penalties")
            .and_then(|m| m.get(strategy_arm))
            .and_then(|v| v.as_f64())
            .unwrap_or(0.0);
        let updated_pen = ((prev_pen + delta) * 10000.0).round() / 10000.0;

        let insight_id = format!("COG-{}-{}", chrono::Utc::now().timestamp_millis(), run_id);

        if let Some(obj) = store_json.as_object_mut() {
            let sp = obj
                .entry("strategy_penalties")
                .or_insert_with(|| serde_json::json!({}));
            if let Some(sp_map) = sp.as_object_mut() {
                sp_map.insert(strategy_arm.to_string(), serde_json::json!(updated_pen));
            }

            let cc = obj
                .entry("consecutive_contradictions")
                .or_insert_with(|| serde_json::json!({}));
            if let Some(cc_map) = cc.as_object_mut() {
                cc_map.insert(strategy_arm.to_string(), serde_json::json!(curr_cc));
            }

            let rules = obj
                .entry("harness_repair_rules")
                .or_insert_with(|| serde_json::json!([]));
            if let Some(rules_arr) = rules.as_array_mut() {
                let rule_val = serde_json::json!(harness_rule);
                if !rules_arr.contains(&rule_val) {
                    rules_arr.push(rule_val);
                }
            }

            let insights = obj
                .entry("insights")
                .or_insert_with(|| serde_json::json!([]));
            if let Some(ins_arr) = insights.as_array_mut() {
                ins_arr.push(serde_json::json!({
                    "insight_id": insight_id,
                    "run_id": run_id,
                    "strategy_arm": strategy_arm,
                    "tool_name": tool_name,
                    "failure_category": category,
                    "root_cause_explanation": explanation,
                    "ucb1_penalty_delta": delta,
                    "harness_repair_rule": harness_rule,
                    "consecutive_contradictions": curr_cc,
                    "timestamp": chrono::Utc::now().timestamp()
                }));
            }
        }

        if let Some(parent) = self.config.cognee_feedback_path.parent() {
            if !parent.exists() {
                let _ = std::fs::create_dir_all(parent);
            }
        }
        std::fs::write(
            &self.config.cognee_feedback_path,
            serde_json::to_string_pretty(&store_json).unwrap_or_default(),
        )
        .map_err(|e| format!("Failed to persist cognee_feedback.json: {}", e))?;

        let neo4j_synced = self
            .query_neo4j_cypher(
                "MERGE (c:CogneeFeedbackNode {insight_id: $id}) \
                 SET c.strategy_arm = $arm, c.failure_category = $cat, \
                     c.ucb1_penalty_delta = $delta, c.consecutive_contradictions = $cc, \
                     c.harness_repair_rule = $rule",
                serde_json::json!({
                    "id": insight_id,
                    "arm": strategy_arm,
                    "cat": category,
                    "delta": delta,
                    "cc": curr_cc,
                    "rule": harness_rule
                }),
            )
            .await
            .is_ok();

        Ok(CogneeFeedbackSummary {
            insight_id,
            run_id: run_id.to_string(),
            strategy_arm: strategy_arm.to_string(),
            failure_category: category.to_string(),
            ucb1_penalty_delta: delta,
            cumulative_arm_penalty: updated_pen,
            consecutive_contradictions: curr_cc,
            harness_repair_rule: harness_rule.to_string(),
            synced_to_neo4j: neo4j_synced,
        })
    }

    /// Replays records from local sync_delta_log.jsonl back to BigQuery and restores Primary mode.
    pub async fn replay_delta_log_to_bigquery(
        &mut self,
        cloud_sync: &crate::cloud_sync::CloudSyncClient,
        auth_token: Option<&str>,
    ) -> Result<usize, String> {
        if !self.config.sync_delta_log_path.exists() {
            return Ok(0);
        }

        let content = std::fs::read_to_string(&self.config.sync_delta_log_path)
            .map_err(|e| format!("Failed to read sync_delta_log: {}", e))?;

        let mut records = Vec::new();
        for line in content.lines() {
            let trimmed = line.trim();
            if !trimmed.is_empty() {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(trimmed) {
                    records.push(val);
                }
            }
        }

        if records.is_empty() {
            return Ok(0);
        }

        let count = records.len();
        match cloud_sync.stream_to_bigquery(&records, auth_token).await {
            Ok(_) => {
                let _ = std::fs::write(&self.config.sync_delta_log_path, "");
                self.restore_bigquery_primary();
                Ok(count)
            }
            Err(e) => Err(format!("Replay to BigQuery failed: {}", e)),
        }
    }

    /// Dumps the 6-Field Evidence Packet directly into `data/memory/latest_verified_bounties.json` for Argon & Flash.
    pub fn dump_latest_verified_bounties(
        &self,
        findings: &[crate::result_schema::NormalizedResult],
    ) -> std::io::Result<PathBuf> {
        if let Some(parent) = self.config.latest_bounties_path.parent() {
            if !parent.exists() {
                std::fs::create_dir_all(parent)?;
            }
        }

        let bounties = findings.iter().map(|f| {
            serde_json::json!({
                "task_type": "VERIFIED_BUG_BOUNTY_FINDING",
                "target_slice_ast": format!("{}::{}", f.target_protocol, f.target_module),
                "relevant_graph_neighborhood": vec![
                    format!("Protocol: {}", f.target_protocol),
                    format!("Digest: {}", f.package_digest),
                    format!("Version: {}", f.target_version)
                ],
                "candidate_property_spec": {
                    "property_id": f.property_id,
                    "p_bounty_score": f.p_bounty_score,
                    "verdict": format!("{:?}", f.property_status),
                    "primary_tool": f.evaluated_tool,
                    "secondary_tool": f.secondary_tool,
                    "evidence_refs": f.evidence_refs
                },
                "sophia_trajectory_and_negative_cache": vec![
                    format!("reproduction_ref: {:?}", f.reproduction_ref),
                    format!("patched_gt_false_positives: {}", f.patched_gt_false_positives),
                    format!("vacuous_requires_check: {}", f.vacuous_requires_check)
                ],
                "strict_output_schema": "candidate-finding.schema.json",
                "finding_id": f.job_id,
                "witness": f.counterexample_witness,
                "telemetry": f.telemetry
            })
        }).collect::<Vec<_>>();

        let payload = serde_json::json!({
            "timestamp_utc": chrono::Utc::now().to_rfc3339(),
            "verified_count": findings.len(),
            "bounties": bounties
        });

        let s = serde_json::to_string_pretty(&payload)?;
        std::fs::write(&self.config.latest_bounties_path, s)?;
        Ok(self.config.latest_bounties_path.clone())
    }

    /// Checks if currently running in local Neo4j or Kùzu failover mode.
    pub fn is_failover_active(&self) -> bool {
        matches!(
            self.config.active_mode,
            DataPlaneMode::Neo4jFailover | DataPlaneMode::KuzuEmbedded | DataPlaneMode::LocalKuzuOffline
        )
    }

    /// Validates that all 5 store subdirectories exist or can be created.
    pub fn ensure_store_directories(&self) -> std::io::Result<()> {
        for store in &[
            KnowledgeStoreClass::Dokuwissen,
            KnowledgeStoreClass::Codewissen,
            KnowledgeStoreClass::Laufzeitwissen,
            KnowledgeStoreClass::Verifikationswissen,
            KnowledgeStoreClass::Graphwissen,
        ] {
            let path = self.resolve_store_path(*store);
            if !path.exists() {
                std::fs::create_dir_all(&path)?;
            }
        }
        Ok(())
    }
}
