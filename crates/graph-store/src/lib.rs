//! Multi-Tier Storage Router: 5 Knowledge Stores & Cloud/Edge Graph Synchronization
//! (`BigQuery shadow-9cd16-513712.shadow_asi_arch` <-> `Cloud Spanner shadow1` <-> `Neo4j :7687` <-> `Kùzu L2`).
use serde::{Deserialize, Serialize};

pub const ACTIVE_GCP_PROJECT_ID: &str = "shadow-9cd16-513712";
pub const ACTIVE_BIGQUERY_DATASET: &str = "shadow_asi_arch";
pub const ACTIVE_SPANNER_INSTANCE: &str = "shadow1";
pub const ACTIVE_SPANNER_DATABASE: &str = "shadow_unified_graph";
pub const MASTER_VM_NEO4J_BOLT: &str = "bolt://127.0.0.1:7687";
pub const MASTER_VM_KUZU_SHM_PATH: &str = "/dev/shm/shadow/kuzu_db";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum KnowledgeStoreKind {
    DokuwissenStore,
    CodewissenStore,
    LaufzeitwissenStore,
    VerifikationswissenStore,
    GraphwissenStore,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum DataPlaneMode {
    BigQueryPrimary,
    CloudSpannerPrimary,
    Neo4jFailover,
    LocalKuzuHotPath,
}
