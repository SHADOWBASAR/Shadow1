//! Storage Router: 5 Knowledge Stores, Multi-Tier Mirroring & BigQuery <-> Neo4j Failover.
//!
//! Implements Section 23 & PDF 4 (pp. 6-7):
//! - Primary Cloud: BigQuery (shadow-9cd16.shadow_asi_arch) & GCS
//! - Local Mirror & Failover: Neo4j Bolt (:7687) + Kùzu Embedded (.gai) on PC & Jetson
//! - Failover mode: DATA_PLANE_MODE = NEO4J_FAILOVER if cloud unreachable
//! - Sophia III SQLite (asi_arch_memory.db) episodic memory
//! - Physical paths for the 5 Knowledge Stores:
//!   1. DokuwissenStore (Whitepapers, MVD, Audits, Solodit)
//!   2. CodewissenStore (Move AST, CFG, DFG Taint)
//!   3. LaufzeitwissenStore (Minimierte PTB Traces, Gas-Profile)
//!   4. VerifikationswissenStore (Unsat-Cores, Z3/cvc5 Theoreme, MSL Specs)
//!   5. GraphwissenStore (Kùzu CPG Kanten ACQUIRES_MUT etc.)

use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use crate::framework_adapters::KnowledgeStoreClass;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum DataPlaneMode {
    BigQueryPrimary,
    Neo4jFailover,
    LocalKuzuOffline,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StorageRouterConfig {
    pub base_data_dir: PathBuf,
    pub bq_project: String,
    pub bq_dataset: String,
    pub neo4j_bolt_url: String,
    pub kuzu_db_path: PathBuf,
    pub sophia_db_path: PathBuf,
    pub sync_delta_log_path: PathBuf,
    pub active_mode: DataPlaneMode,
}

impl Default for StorageRouterConfig {
    fn default() -> Self {
        let base = PathBuf::from("data");
        Self {
            base_data_dir: base.clone(),
            bq_project: "shadow-9cd16".to_string(),
            bq_dataset: "shadow_asi_arch".to_string(),
            neo4j_bolt_url: "bolt://127.0.0.1:7687".to_string(),
            kuzu_db_path: base.join("memory").join("kuzu"),
            sophia_db_path: base.join("memory").join("asi_arch_memory.db"),
            sync_delta_log_path: base.join("memory").join("sync_delta_log.jsonl"),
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

    /// Recovers back to BigQuery primary once cloud connection is restored.
    pub fn restore_bigquery_primary(&mut self) {
        println!("[STORAGE-ROUTER] BigQuery primary restored");
        self.config.active_mode = DataPlaneMode::BigQueryPrimary;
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

    /// Checks if currently running in local Neo4j failover mode.
    pub fn is_failover_active(&self) -> bool {
        self.config.active_mode == DataPlaneMode::Neo4jFailover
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
