//! Cloud Sync Module for Google Cloud BigQuery & Google Cloud Storage.
//!
//! Streams deterministic JSON results directly back to:
//! - BigQuery Property Graph / Analytical Tables: `shadow-511912.shadow_asi_arch`
//! - Google Cloud Storage Artifact Vault: `gs://shadow-511912-asi-arch-artifacts`
//!
//! Enforces zero data leakage and strict defensive provenance.

use chrono::Utc;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

static GCP_TOKEN_CACHE: OnceLock<Mutex<Option<(String, Instant)>>> = OnceLock::new();
const GCP_TOKEN_CACHE_TTL_SECS: u64 = 300;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CloudSyncConfig {
    pub gcp_project: String,
    pub fallback_gcp_project: String,
    pub bigquery_dataset: String,
    pub bigquery_table: String,
    pub gcs_bucket: String,
    pub dry_run: bool,
    #[serde(default)]
    pub disable_bq: bool,
}

impl CloudSyncConfig {
    pub fn resolve_project_id_from_targets() -> String {
        for path in [
            "config/gcp-targets.json",
            "../config/gcp-targets.json",
            "c:/Users/User/Desktop/Shadow1/config/gcp-targets.json",
        ] {
            if let Ok(content) = std::fs::read_to_string(path) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&content) {
                    if let Some(pid) = val.get("project_id").and_then(|p| p.as_str()) {
                        if !pid.trim().is_empty() {
                            return pid.trim().to_string();
                        }
                    }
                }
            }
        }
        "shadow-511912".to_string()
    }
    pub fn resolve_artifacts_bucket_from_targets(project_id: &str) -> String {
        for path in [
            "config/gcp-targets.json",
            "../config/gcp-targets.json",
            "c:/Users/User/Desktop/Shadow1/config/gcp-targets.json",
        ] {
            if let Ok(content) = std::fs::read_to_string(path) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&content) {
                    if let Some(b) = val
                        .get("buckets")
                        .and_then(|bk| bk.get("artifacts"))
                        .and_then(|v| v.as_str())
                    {
                        let normalized = b.trim().trim_start_matches("gs://").trim_matches('/');
                        if !normalized.is_empty() {
                            return normalized.to_string();
                        }
                    }
                }
            }
        }
        format!("{}-asi-arch-artifacts", project_id)
    }
}

impl Default for CloudSyncConfig {
    fn default() -> Self {
        let project_id = Self::resolve_project_id_from_targets();
        let gcs_bucket = Self::resolve_artifacts_bucket_from_targets(&project_id);
        let disable_bq = std::env::var("SHADOW_DISABLE_BQ_STREAM")
            .map(|v| v == "1" || v.eq_ignore_ascii_case("true"))
            .unwrap_or(false);
        Self {
            gcp_project: project_id.clone(),
            fallback_gcp_project: "shadow-511912".to_string(),
            bigquery_dataset: "shadow_asi_arch".to_string(),
            bigquery_table: "verified_invariants".to_string(),
            gcs_bucket,
            dry_run: false,
            disable_bq,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BigQueryStreamResult {
    pub destination_table: String,
    pub rows_inserted: usize,
    pub row_ids: Vec<String>,
    pub dry_run: bool,
    pub status: String,
    pub timestamp: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GcsUploadResult {
    pub gcs_uri: String,
    pub content_sha256: String,
    pub bytes_uploaded: usize,
    pub dry_run: bool,
    pub timestamp: String,
}

pub struct CloudSyncClient {
    config: CloudSyncConfig,
    client: reqwest::Client,
}

impl CloudSyncClient {
    pub fn new(config: CloudSyncConfig) -> Self {
        Self {
            config,
            client: reqwest::Client::new(),
        }
    }

    pub fn is_bq_disabled(&self) -> bool {
        self.config.disable_bq
            || std::env::var("SHADOW_DISABLE_BQ_STREAM")
                .map(|v| v == "1" || v.eq_ignore_ascii_case("true"))
                .unwrap_or(false)
    }

    /// Automatically fetches GCP access token via env var, token file, in-memory TTL cache, scoped GCE metadata server, or gcloud CLI.
    pub async fn fetch_gcp_access_token(&self) -> Option<String> {
        // 1. Check explicit environment variables first
        for env_key in ["SHADOW_BQ_ACCESS_TOKEN", "GOOGLE_OAUTH_ACCESS_TOKEN"] {
            if let Ok(val) = std::env::var(env_key) {
                let trimmed = val.trim().to_string();
                if !trimmed.is_empty() {
                    return Some(trimmed);
                }
            }
        }

        // 2. Check cached token file (/tmp/.shadow_bq_token) if synced from workstation
        if let Ok(token_file) = tokio::fs::read_to_string("/tmp/.shadow_bq_token").await {
            let trimmed = token_file.trim().to_string();
            if !trimmed.is_empty() {
                return Some(trimmed);
            }
        }

        // 3. Reuse process-wide cached token within TTL to avoid per-writeback gcloud forks
        let cache = GCP_TOKEN_CACHE.get_or_init(|| Mutex::new(None));
        if let Ok(guard) = cache.lock() {
            if let Some((tok, fetched_at)) = guard.as_ref() {
                if fetched_at.elapsed() < Duration::from_secs(GCP_TOKEN_CACHE_TTL_SECS) {
                    return Some(tok.clone());
                }
            }
        }

        // 4. Try scoped GCE metadata server first on Cloud VM (short timeout fails immediately off-GCE)
        if let Ok(client) = reqwest::Client::builder()
            .timeout(Duration::from_millis(500))
            .build()
        {
            let scopes_ok = match client
                .get("http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/scopes")
                .header("Metadata-Flavor", "Google")
                .send()
                .await
            {
                Ok(resp) if resp.status().is_success() => {
                    let scopes_txt = resp.text().await.unwrap_or_default();
                    scopes_txt.contains("bigquery") || scopes_txt.contains("cloud-platform")
                }
                _ => false,
            };

            if scopes_ok {
                if let Ok(resp) = client
                    .get("http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token")
                    .header("Metadata-Flavor", "Google")
                    .send()
                    .await
                {
                    if resp.status().is_success() {
                        if let Ok(json) = resp.json::<serde_json::Value>().await {
                            if let Some(token) = json.get("access_token").and_then(|t| t.as_str()) {
                                let trimmed = token.trim().to_string();
                                if !trimmed.is_empty() {
                                    if let Ok(mut guard) = cache.lock() {
                                        *guard = Some((trimmed.clone(), Instant::now()));
                                    }
                                    return Some(trimmed);
                                }
                            }
                        }
                    }
                }
            }
        }

        // 5. Fallback to gcloud CLI (workstation or off-GCE credentials with BigQuery scope)
        for args in [
            vec!["auth", "print-access-token"],
            vec!["auth", "application-default", "print-access-token"],
        ] {
            if let Ok(out) = tokio::process::Command::new("gcloud")
                .args(&args)
                .output()
                .await
            {
                if out.status.success() {
                    let token = String::from_utf8_lossy(&out.stdout).trim().to_string();
                    if !token.is_empty() {
                        if let Ok(mut guard) = cache.lock() {
                            *guard = Some((token.clone(), Instant::now()));
                        }
                        return Some(token);
                    }
                }
            }
        }

        None
    }

    /// Queries the multi-stage BigQuery Graph TVF `tvf_derive_cross_protocol_4d_missions` in `europe-west3`
    /// to fetch prioritized cross-protocol 4D missions derived from Group 1 (1,188 findings),
    /// Group 2 (20 PropertySpec templates), Group 3 (16 calibration pairs), and 485 multi-defect combos.
    pub async fn fetch_prioritized_4d_missions(
        &self,
        min_bounty_score: f64,
        max_missions: u32,
        auth_token: Option<&str>,
    ) -> Result<Vec<serde_json::Value>, String> {
        if self.is_bq_disabled() {
            return Ok(Vec::new());
        }
        let resolved_token = match auth_token {
            Some(t) => Some(t.to_string()),
            None => self.fetch_gcp_access_token().await,
        };
        let token = resolved_token
            .ok_or_else(|| "No GCP access token available for BigQuery TVF query".to_string())?;
        let url = format!(
            "https://bigquery.googleapis.com/bigquery/v2/projects/{}/queries",
            self.config.gcp_project
        );
        let sql = format!(
            "SELECT mission_id, defect_signature, cross_protocol_chain, oracle_feeds, total_supporting_group1_findings, primary_template_id, calibration_anchor_id, p_bounty_score, ucb1_priority_score FROM `{}.{}.tvf_derive_cross_protocol_4d_missions`({}, {})",
            self.config.gcp_project, self.config.bigquery_dataset, min_bounty_score, max_missions
        );
        let body = serde_json::json!({
            "query": sql,
            "useLegacySql": false,
            "location": "europe-west3"
        });
        let resp = self
            .client
            .post(&url)
            .bearer_auth(token)
            .json(&body)
            .send()
            .await
            .map_err(|e| format!("BigQuery query request failed: {}", e))?;
        if !resp.status().is_success() {
            let status = resp.status();
            let err_body = resp.text().await.unwrap_or_default();
            return Err(format!(
                "BigQuery TVF query error ({}): {}",
                status, err_body
            ));
        }
        let json: serde_json::Value = resp.json().await.unwrap_or_default();
        let rows = json
            .get("rows")
            .and_then(|r| r.as_array())
            .cloned()
            .unwrap_or_default();
        Ok(rows)
    }

    /// Strictly validates a single row against the BigQuery Anti-FP security filter barrier.
    /// Raw fuzzing traces, legacy bridge sync rows (e.g. `UNIFIED_TREETRACER_BELOBOG_BRIDGE_SYNC`),
    /// unconfirmed models, or findings with `p_bounty_score < 0.85` are ALWAYS rejected.
    pub fn validate_bigquery_row_barrier(row: &serde_json::Value) -> Result<(), String> {
        let is_confirmed = row
            .get("status")
            .and_then(|s| s.as_str())
            .map(|s| {
                s == "CONFIRMED_GROUND_TRUTH"
                    || s == "verified_on_fork"
                    || s == "ViolationCandidate"
                    || s == "ProvedUnderAssumptions"
            })
            .unwrap_or(false);
        let score = row
            .get("p_bounty_score")
            .or_else(|| row.get("bounty_score"))
            .and_then(|s| s.as_f64())
            .unwrap_or(0.0);
        let is_raw_trace = row
            .get("raw_unconfirmed")
            .and_then(|r| r.as_bool())
            .unwrap_or(false)
            || row
                .get("status")
                .and_then(|s| s.as_str())
                .map(|s| {
                    let sl = s.to_lowercase();
                    sl.contains("raw")
                        || sl.contains("unconfirmed")
                        || sl.contains("inconclusive")
                        || sl.contains("bridge_sync")
                        || sl.contains("belobog")
                })
                .unwrap_or(false)
            || row
                .get("defect_class")
                .and_then(|d| d.as_str())
                .map(|d| d.to_lowercase().contains("raw_fuzz"))
                .unwrap_or(false)
            || row
                .get("event_type")
                .or_else(|| row.get("sync_type"))
                .or_else(|| row.get("job_id"))
                .or_else(|| row.get("finding_id"))
                .and_then(|v| v.as_str())
                .map(|s| {
                    s.to_ascii_uppercase()
                        .contains("UNIFIED_TREETRACER_BELOBOG_BRIDGE_SYNC")
                })
                .unwrap_or(false);

        if is_raw_trace || !is_confirmed || score < 0.85 {
            return Err(format!(
                "SECURITY_FILTER_BARRIER_VIOLATION: Rejected unconfirmed raw trace or sub-threshold finding from streaming to BigQuery ({})! Only candidates verified by the 5-Stage / 7-Rule Anti-FP Gate with Bounty Score >= 0.85 are permitted.",
                row.get("job_id")
                    .or_else(|| row.get("finding_id"))
                    .unwrap_or(&serde_json::Value::Null)
            ));
        }
        Ok(())
    }

    /// Stream audit finding or invariant report directly into BigQuery.
    pub async fn stream_to_bigquery(
        &self,
        rows: &[serde_json::Value],
        auth_token: Option<&str>,
    ) -> Result<BigQueryStreamResult, String> {
        let table_fqn = format!(
            "{}.{}.{}",
            self.config.gcp_project, self.config.bigquery_dataset, self.config.bigquery_table
        );

        if self.is_bq_disabled() {
            return Ok(BigQueryStreamResult {
                destination_table: table_fqn,
                rows_inserted: 0,
                row_ids: Vec::new(),
                dry_run: false,
                status: "disabled_by_config".to_string(),
                timestamp: Utc::now().to_rfc3339(),
            });
        }

        // Strict Anti-FP Filter Barrier: Raw fuzzing traces or unconfirmed Z3 models must NEVER be streamed to BigQuery!
        for row in rows {
            Self::validate_bigquery_row_barrier(row)?;
        }

        let resolved_token = match auth_token {
            Some(t) => Some(t.to_string()),
            None => {
                if !self.config.dry_run {
                    self.fetch_gcp_access_token().await
                } else {
                    None
                }
            }
        };

        if self.config.dry_run {
            let row_ids: Vec<String> = (0..rows.len())
                .map(|i| format!("dryrun-row-{}-{}", i, Utc::now().timestamp_millis()))
                .collect();
            return Ok(BigQueryStreamResult {
                destination_table: table_fqn,
                rows_inserted: rows.len(),
                row_ids,
                dry_run: true,
                status: "simulated_dry_run_success".to_string(),
                timestamp: Utc::now().to_rfc3339(),
            });
        }

        if resolved_token.is_none() {
            return Ok(BigQueryStreamResult {
                destination_table: table_fqn,
                rows_inserted: 0,
                row_ids: Vec::new(),
                dry_run: false,
                status: "skipped_no_credentials".to_string(),
                timestamp: Utc::now().to_rfc3339(),
            });
        }

        let token = resolved_token.unwrap();
        let url = format!(
            "https://bigquery.googleapis.com/bigquery/v2/projects/{}/datasets/{}/tables/{}/insertAll",
            self.config.gcp_project, self.config.bigquery_dataset, self.config.bigquery_table
        );

        let now_rfc3339 = Utc::now().to_rfc3339();
        let now_ms = Utc::now().timestamp_millis();
        let body = serde_json::json!({
            "kind": "bigquery#tableDataInsertAllRequest",
            "rows": rows.iter().enumerate().map(|(idx, row)| {
                let mut enriched = row.clone();
                if let Some(obj) = enriched.as_object_mut() {
                    if self.config.bigquery_table == "verified_invariants"
                        && obj.get("verified_at").map(|v| v.is_null()).unwrap_or(true)
                    {
                        obj.insert("verified_at".to_string(), serde_json::json!(&now_rfc3339));
                    }
                }
                let insert_id = row
                    .get("job_id")
                    .or_else(|| row.get("finding_id"))
                    .and_then(|v| v.as_str())
                    .filter(|s| !s.trim().is_empty())
                    .map(|s| s.to_string())
                    .unwrap_or_else(|| format!("row-{}-{}", idx, now_ms));
                serde_json::json!({
                    "insertId": insert_id,
                    "json": enriched
                })
            }).collect::<Vec<_>>()
        });

        let resp = self
            .client
            .post(&url)
            .bearer_auth(token)
            .json(&body)
            .send()
            .await
            .map_err(|e| format!("BigQuery HTTP request failed: {}", e))?;

        if !resp.status().is_success() {
            let status = resp.status();
            let err_body = resp.text().await.unwrap_or_default();
            return Err(format!("BigQuery stream error ({}): {}", status, err_body));
        }

        let resp_json: serde_json::Value = resp.json().await.unwrap_or_default();
        if let Some(errors) = resp_json.get("insertErrors").and_then(|e| e.as_array()) {
            if !errors.is_empty() {
                return Err(format!("BigQuery insertErrors: {:?}", errors));
            }
        }

        Ok(BigQueryStreamResult {
            destination_table: table_fqn,
            rows_inserted: rows.len(),
            row_ids: vec![format!("bq-batch-{}", Utc::now().timestamp_millis())],
            dry_run: false,
            status: "streamed_to_bigquery".to_string(),
            timestamp: Utc::now().to_rfc3339(),
        })
    }

    /// Primary-to-Fallback stream with local failover delta logging (BigQuery Primary <-> Fallback <-> Neo4j/Local).
    pub async fn stream_to_bigquery_with_failover(
        &self,
        rows: &[serde_json::Value],
        auth_token: Option<&str>,
    ) -> Result<BigQueryStreamResult, String> {
        if self.is_bq_disabled() {
            return self.stream_to_bigquery(rows, auth_token).await;
        }
        // Attempt Primary (shadow-9cd16)
        match self.stream_to_bigquery(rows, auth_token).await {
            Ok(res) => Ok(res),
            Err(primary_err) => {
                eprintln!(
                    "[CLOUD-SYNC] Primary BigQuery ({}) failed: {}; attempting fallback ({})",
                    self.config.gcp_project, primary_err, self.config.fallback_gcp_project
                );

                // Attempt Secondary/Fallback (shadow-511912)
                let mut fallback_cfg = self.config.clone();
                fallback_cfg.gcp_project = self.config.fallback_gcp_project.clone();
                let fallback_client = CloudSyncClient::new(fallback_cfg);

                match fallback_client.stream_to_bigquery(rows, auth_token).await {
                    Ok(mut res) => {
                        res.status = format!(
                            "streamed_to_fallback_bigquery ({})",
                            self.config.fallback_gcp_project
                        );
                        Ok(res)
                    }
                    Err(fallback_err) => {
                        eprintln!(
                            "[CLOUD-SYNC] Fallback BigQuery failed: {}; persisting rows to local failover delta JSONL",
                            fallback_err
                        );
                        let failover_path = std::env::var("SHADOW_BQ_FAILOVER_LOG_PATH")
                            .ok()
                            .map(|s| s.trim().to_string())
                            .filter(|s| !s.is_empty())
                            .map(std::path::PathBuf::from)
                            .unwrap_or_else(|| {
                                if std::path::Path::new("data/memory").is_dir() {
                                    std::path::PathBuf::from("data/memory/sync_delta_log.jsonl")
                                } else {
                                    std::env::temp_dir().join("shadow_bq_failover_delta.jsonl")
                                }
                            });
                        let rows_clone = rows.to_vec();
                        let failover_path_clone = failover_path.clone();
                        let p_err = primary_err.clone();
                        let f_err = fallback_err.clone();
                        tokio::task::spawn_blocking(move || -> Result<(), String> {
                            if let Some(parent) = failover_path_clone.parent() {
                                std::fs::create_dir_all(parent).map_err(|e| {
                                    format!(
                                        "BigQuery primary ({}) & fallback ({}) failed, and failover dir creation failed: {}",
                                        p_err, f_err, e
                                    )
                                })?;
                            }
                            use std::io::Write;
                            let mut file = std::fs::OpenOptions::new()
                                .create(true)
                                .append(true)
                                .open(&failover_path_clone)
                                .map_err(|e| {
                                    format!(
                                        "BigQuery primary ({}) & fallback ({}) failed, and failover log open ({}) failed: {}",
                                        p_err,
                                        f_err,
                                        failover_path_clone.display(),
                                        e
                                    )
                                })?;
                            for row in &rows_clone {
                                let line = serde_json::to_string(row)
                                    .map_err(|e| format!("Failed to serialize failover row: {}", e))?;
                                writeln!(file, "{}", line).map_err(|e| {
                                    format!(
                                        "Failed writing failover delta log ({}): {}",
                                        failover_path_clone.display(),
                                        e
                                    )
                                })?;
                            }
                            file.flush().map_err(|e| {
                                format!(
                                    "Failed flushing failover delta log ({}): {}",
                                    failover_path_clone.display(),
                                    e
                                )
                            })?;
                            Ok(())
                        })
                        .await
                        .map_err(|e| format!("spawn_blocking join error: {}", e))??;

                        let table_fqn = format!(
                            "{}.{}.{}",
                            self.config.gcp_project,
                            self.config.bigquery_dataset,
                            self.config.bigquery_table
                        );
                        Ok(BigQueryStreamResult {
                            destination_table: table_fqn,
                            rows_inserted: 0,
                            row_ids: vec![format!(
                                "failover-delta-{}",
                                Utc::now().timestamp_millis()
                            )],
                            dry_run: false,
                            status: format!(
                                "persisted_to_local_failover_delta:{} (buffered={})",
                                failover_path.display(),
                                rows.len()
                            ),
                            timestamp: Utc::now().to_rfc3339(),
                        })
                    }
                }
            }
        }
    }

    /// Upload artifact payload (e.g. proof counterexample, AST graph, or invariant spec) to GCS.
    pub async fn upload_to_gcs(
        &self,
        object_name: &str,
        payload_bytes: &[u8],
        auth_token: Option<&str>,
    ) -> Result<GcsUploadResult, String> {
        let mut hasher = Sha256::new();
        hasher.update(payload_bytes);
        let content_sha256 = format!("{:x}", hasher.finalize());
        let bucket_name = self
            .config
            .gcs_bucket
            .trim()
            .trim_start_matches("gs://")
            .trim_matches('/');
        let obj_clean = object_name.trim_start_matches('/');
        let gcs_uri = format!("gs://{}/{}", bucket_name, obj_clean);

        let resolved_token = match auth_token {
            Some(t) => Some(t.to_string()),
            None => {
                if !self.config.dry_run {
                    self.fetch_gcp_access_token().await
                } else {
                    None
                }
            }
        };

        if self.config.dry_run {
            return Ok(GcsUploadResult {
                gcs_uri,
                content_sha256,
                bytes_uploaded: payload_bytes.len(),
                dry_run: true,
                timestamp: Utc::now().to_rfc3339(),
            });
        }

        if resolved_token.is_none() {
            return Ok(GcsUploadResult {
                gcs_uri,
                content_sha256,
                bytes_uploaded: 0,
                dry_run: false,
                timestamp: Utc::now().to_rfc3339(),
            });
        }

        let token = resolved_token.unwrap();
        let url = format!(
            "https://storage.googleapis.com/upload/storage/v1/b/{}/o?uploadType=media&name={}",
            bucket_name, obj_clean
        );

        let resp = self
            .client
            .post(&url)
            .bearer_auth(token)
            .header("Content-Type", "application/json")
            .body(payload_bytes.to_vec())
            .send()
            .await
            .map_err(|e| format!("GCS upload request failed: {}", e))?;

        if !resp.status().is_success() {
            let status = resp.status();
            let err_body = resp.text().await.unwrap_or_default();
            return Err(format!("GCS upload error ({}): {}", status, err_body));
        }

        Ok(GcsUploadResult {
            gcs_uri,
            content_sha256,
            bytes_uploaded: payload_bytes.len(),
            dry_run: false,
            timestamp: Utc::now().to_rfc3339(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_upload_to_gcs_normalizes_double_gs_prefix() {
        let mut cfg = CloudSyncConfig::default();
        cfg.dry_run = true;
        cfg.gcs_bucket = "gs://shadow-511912-asi-arch-artifacts/".to_string();
        let syncer = CloudSyncClient::new(cfg);
        let res = syncer
            .upload_to_gcs("/sub/test.json", b"{}", None)
            .await
            .unwrap();
        assert_eq!(
            res.gcs_uri,
            "gs://shadow-511912-asi-arch-artifacts/sub/test.json"
        );
        assert!(!res.gcs_uri.starts_with("gs://gs://"));
    }
}
