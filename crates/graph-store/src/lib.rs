//! Multi-Tier Storage Router: 5 Knowledge Stores & BIGQUERY_PRIMARY <-> NEO4J_FAILOVER Switch.
use serde::{Deserialize, Serialize};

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
    Neo4jFailover,
    LocalKuzuHotPath,
}
