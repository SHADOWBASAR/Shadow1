// Strangler-Fig submodule: public API is re-exported by storage_router/mod.rs.
use super::*;

pub(crate) fn resolve_canonical_neo4j_http() -> String {
    for env_key in ["SHADOW_NEO4J_HTTP_URL", "NEO4J_HTTP_URL"] {
        if let Ok(val) = std::env::var(env_key) {
            let trimmed = val.trim();
            if !trimmed.is_empty() {
                return trimmed.to_string();
            }
        }
    }
    if matches!(
        resolve_graph_backend_mode(),
        GraphBackendMode::ArcadeDb | GraphBackendMode::Disabled
    ) {
        return "http://127.0.0.1:1".to_string();
    }
    if let Ok(bolt) = std::env::var("NEO4J_URI") {
        let host = bolt
            .trim()
            .trim_start_matches("bolt://")
            .trim_start_matches("neo4j://")
            .trim_start_matches("neo4j+s://")
            .split(':')
            .next()
            .unwrap_or("")
            .trim();
        if !host.is_empty() && host != "127.0.0.1" && host != "localhost" {
            let candidate = format!("http://{}:7474", host);
            if crate::vm_execution_bridge::VmExecutionBridge::probe_tcp_endpoint(&candidate, 150) {
                return candidate;
            }
        }
    }
    if crate::vm_execution_bridge::VmExecutionBridge::probe_tcp_endpoint(
        "http://127.0.0.1:7474",
        150,
    ) {
        return "http://127.0.0.1:7474".to_string();
    }
    // Fail closed to local loopback when SHADOW_NEO4J_HTTP_URL / NEO4J_HTTP_URL / NEO4J_URI is unset;
    // legacy home-LAN endpoints (e.g. 192.168.178.41) are never probed by default.
    "http://127.0.0.1:7474".to_string()
}

impl StorageRouter {
    pub async fn query_neo4j_cypher(
        &self,
        statement: &str,
        parameters: serde_json::Value,
    ) -> Result<serde_json::Value, String> {
        match resolve_graph_backend_mode() {
            GraphBackendMode::Disabled => {
                return Err("L3 graph backend disabled via SHADOW_GRAPH_BACKEND".to_string());
            }
            GraphBackendMode::ArcadeDb => {
                let arcade_url = self
                    .resolve_arcadedb_http_url()
                    .unwrap_or_else(|| "http://127.0.0.1:2480".to_string());
                return self
                    .query_arcadedb_opencypher(&arcade_url, statement, parameters)
                    .await;
            }
            GraphBackendMode::Neo4j => {
                if !Self::probe_tcp_endpoint_async(&self.config.neo4j_http_url, 100).await {
                    return Err(format!(
                        "Neo4j TCP endpoint unreachable: {}",
                        self.config.neo4j_http_url
                    ));
                }
            }
            GraphBackendMode::Auto => {
                let explicit_arcade = self.resolve_arcadedb_http_url();
                let neo4j_reachable =
                    Self::probe_tcp_endpoint_async(&self.config.neo4j_http_url, 100).await;
                if let Some(arcade_url) = explicit_arcade {
                    if !neo4j_reachable {
                        return self
                            .query_arcadedb_opencypher(&arcade_url, statement, parameters)
                            .await;
                    }
                } else if !neo4j_reachable
                    && Self::probe_tcp_endpoint_async("http://127.0.0.1:2480", 100).await
                {
                    return self
                        .query_arcadedb_opencypher("http://127.0.0.1:2480", statement, parameters)
                        .await;
                }
                if !neo4j_reachable {
                    return Err(format!(
                        "Neo4j TCP endpoint unreachable: {}",
                        self.config.neo4j_http_url
                    ));
                }
            }
        }

        let payload = serde_json::json!({
            "statements": [
                {
                    "statement": statement,
                    "parameters": parameters
                }
            ]
        });

        let http_client = reqwest::Client::new();
        let commit_url = format!(
            "{}/db/neo4j/tx/commit",
            self.config.neo4j_http_url.trim_end_matches('/')
        );
        let resp = http_client
            .post(&commit_url)
            .basic_auth(&self.config.neo4j_user, Some(&self.config.neo4j_password))
            .header("Content-Type", "application/json")
            .header("Accept", "application/json")
            .json(&payload)
            .timeout(std::time::Duration::from_secs(15))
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

    /// Resolves the active Kùzu L2 database path in strict priority order:
    /// `SHADOW_KUZU_L2_DB_PATH` -> `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db`
    /// -> `data/memory/kuzu_l2_db` (`base_data_dir/memory/kuzu_l2_db`) -> fallback `kuzu_db_path` (`data/memory/kuzu_db`).

    pub async fn fetch_live_neo4j_visit_and_ucb1_map(
        &self,
    ) -> std::collections::HashMap<String, (u64, f64)> {
        let mut out = std::collections::HashMap::new();
        if self.is_l3_graph_disabled() {
            return out;
        }
        let (l3_reachable, l3_endpoint) = self.resolve_reachable_l3_target().await;
        if !l3_reachable {
            return out;
        }
        let cypher = "MATCH (m:MissionTripletNode) \
                      WHERE m.triplet_id IS NOT NULL \
                      RETURN m.triplet_id AS k, coalesce(m.visit_count, 0) AS v, coalesce(m.ucb1_score, 0.0) AS u \
                      UNION ALL \
                      MATCH (fn:ExecutionTargetNode) \
                      WHERE coalesce(fn.target_key, fn.id) IS NOT NULL \
                      RETURN coalesce(fn.target_key, fn.id) AS k, coalesce(fn.visit_count, 0) AS v, coalesce(fn.ucb1, fn.ucb1_score, 0.0) AS u";
        match self.query_neo4j_cypher(cypher, serde_json::json!({})).await {
            Ok(body) => {
                if let Some(rows) = body
                    .get("results")
                    .and_then(|r| r.as_array())
                    .and_then(|a| a.first())
                    .and_then(|res| res.get("data"))
                    .and_then(|d| d.as_array())
                {
                    for item in rows {
                        if let Some(row) = item.get("row").and_then(|r| r.as_array()) {
                            if row.len() >= 3 {
                                if let Some(key) = row[0].as_str() {
                                    let visits = row[1].as_u64().unwrap_or(0);
                                    let ucb1 = row[2].as_f64().unwrap_or(0.0);
                                    out.insert(key.to_string(), (visits, ucb1));
                                }
                            }
                        }
                    }
                }
            }
            Err(err) => {
                if !NEO4J_L3_UNAVAILABLE_LOGGED.swap(true, Ordering::Relaxed) {
                    eprintln!(
                        "[NEO4J-L3] Failed to hydrate Neo4j visit counts from {} (suppressing repeats): {}",
                        l3_endpoint, err
                    );
                }
            }
        }
        out
    }

    /// Executes `DualGraphState::generate_self_sorting_cypher_feedback_query()` against Neo4j L3
    /// and returns structured 3-tuple `AutoComboCandidate`s (`producer_id`, `propagator_id`,
    /// `monetizer_id`, `seed_evidence`, `priority_hint`) without flattening the causal chain!
    pub async fn fetch_self_sorting_auto_combo_candidates(
        &self,
    ) -> Vec<crate::dual_graph::AutoComboCandidate> {
        let mut out = Vec::new();
        if self.is_l3_graph_disabled() {
            return out;
        }
        let (l3_reachable, _) = self.resolve_reachable_l3_target().await;
        if !l3_reachable {
            return out;
        }
        let cypher =
            crate::dual_graph::DualGraphState::generate_self_sorting_cypher_feedback_query();
        if let Ok(body) = self.query_neo4j_cypher(cypher, serde_json::json!({})).await {
            if let Some(rows) = body
                .get("results")
                .and_then(|r| r.as_array())
                .and_then(|a| a.first())
                .and_then(|res| res.get("data"))
                .and_then(|d| d.as_array())
            {
                for (idx, item) in rows.iter().enumerate() {
                    if let Some(row) = item.get("row").and_then(|r| r.as_array()) {
                        let producer_id = row
                            .first()
                            .and_then(|v| v.as_str())
                            .map(str::trim)
                            .unwrap_or("")
                            .to_string();
                        let propagator_id = row
                            .get(1)
                            .and_then(|v| v.as_str())
                            .map(str::trim)
                            .unwrap_or("")
                            .to_string();
                        let monetizer_id = row
                            .get(2)
                            .and_then(|v| v.as_str())
                            .map(str::trim)
                            .unwrap_or("")
                            .to_string();
                        if producer_id.is_empty()
                            && propagator_id.is_empty()
                            && monetizer_id.is_empty()
                        {
                            continue;
                        }
                        let seed_evidence: Vec<String> = match row.get(3) {
                            Some(serde_json::Value::Array(arr)) => arr
                                .iter()
                                .filter_map(|v| v.as_str().map(str::trim))
                                .filter(|s| !s.is_empty())
                                .map(str::to_string)
                                .collect(),
                            Some(serde_json::Value::String(s)) if !s.trim().is_empty() => {
                                vec![s.trim().to_string()]
                            }
                            _ => Vec::new(),
                        };
                        let priority_hint = row
                            .get(4)
                            .and_then(|v| v.as_f64())
                            .filter(|v| v.is_finite() && *v > 0.0)
                            .unwrap_or_else(|| (1.0 - (idx as f64 * 0.05)).clamp(0.1, 1.0));
                        out.push(crate::dual_graph::AutoComboCandidate {
                            producer_id,
                            propagator_id,
                            monetizer_id,
                            seed_evidence,
                            priority_hint,
                        });
                    }
                }
            }
        }
        out
    }

    /// Executes `DualGraphState::generate_self_sorting_cypher_feedback_query()` against Neo4j L3
    /// and returns prioritized candidate identifiers (`producer_id`, `propagator_id`, `monetizer_id`).
    pub async fn fetch_self_sorting_cypher_candidates(&self) -> Vec<String> {
        let combos = self.fetch_self_sorting_auto_combo_candidates().await;
        let mut candidates = Vec::new();
        for c in combos {
            for node_id in [c.producer_id, c.propagator_id, c.monetizer_id] {
                let trimmed = node_id.trim();
                if !trimmed.is_empty() && !candidates.iter().any(|x| x == trimmed) {
                    candidates.push(trimmed.to_string());
                }
            }
        }
        candidates
    }
}
