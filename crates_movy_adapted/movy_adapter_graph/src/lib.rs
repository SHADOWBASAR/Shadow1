//! `movy_adapter_graph`: Dual-Graph Exporter (`Kùzu L2` + `Neo4j :7687 L3` + `Cloud Spanner` + `BigQuery`).
//!
//! Exports Movy v0.0.4's `TreeTracer` hierarchical call/branch/abort trees and LCOV bitmaps
//! alongside `Skry` Datalog facts and `Knowdit`/`ReX` waypoints into the 8 structural edge types.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum StructuralEdgeType {
    Calls,
    MutatesSharedObject,
    ConsumesHotPotato,
    ReadsOracleFeed,
    BitShiftOrCast,
    DynamicFieldAccess,
    CrossProtocolFlashFlow,
    PaperVsCodeDivergence,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GraphTelemetryEdge {
    pub source_node: String,
    pub target_node: String,
    pub edge_type: StructuralEdgeType,
    pub checkpoint: u64,
    pub lcov_hit_count: u64,
}
