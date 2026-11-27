//! Multi-Tier Storage Router: 5 Knowledge Stores & Cloud/Edge Graph Synchronization
//! (`BigQuery shadow-511912.shadow_asi_arch` <-> `Cloud Spanner shadow1` <-> `Neo4j :7687` <-> `Kùzu L2`).
use serde::{Deserialize, Serialize};

pub const ACTIVE_GCP_PROJECT_ID: &str = "shadow-511912";
pub const ACTIVE_BIGQUERY_DATASET: &str = "shadow_asi_arch";
pub const ACTIVE_SPANNER_INSTANCE: &str = "shadow1";
pub const ACTIVE_SPANNER_DATABASE: &str = "shadow_unified_graph";
pub const MASTER_VM_NEO4J_BOLT: &str = "bolt://127.0.0.1:7687";
pub const MASTER_VM_KUZU_SHM_PATH: &str = "/dev/shm/shadow/kuzu_db";
pub const AZURE_CHECKPOINT_REF_ROOT: &str = "/srv/shadow/ref/checkpoint_full";

/// 6-Engine Multi-Graph Backend Identifier (`PKG-45B / PKG-46`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum GraphBackend {
    KuzuEmbedded,
    LadybugEmbedded,
    ArcadeDbMultiModel,
    Neo4jDualGraph,
    DuckDbPgq,
    HelixDbHdc,
}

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
