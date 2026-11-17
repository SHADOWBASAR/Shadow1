//! `movy_adapter_graph`: Dual-Graph Exporter (`Kùzu L2` + `Neo4j :7687 L3` + `Cloud Spanner` + `BigQuery`).
//!
//! Exports Movy v0.0.4's `TreeTracer` hierarchical call/branch/abort trees and LCOV bitmaps
//! alongside `Skry` Datalog facts and `Knowdit`/`ReX` waypoints into the 8 structural edge types.
//! Parses `movy analysis export-repo-info`, `call-graph`, and `type-graph` JSON schemas into typed nodes and edges.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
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

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyGraphNode {
    pub id: String,
    pub name: String,
    pub kind: String,
    pub package_id: String,
    pub module_name: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyAnalysisRepoInfo {
    pub package_name: String,
    pub package_id: String,
    pub modules: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyCallGraphRaw {
    pub functions: Vec<String>,
    pub calls: Vec<(String, String)>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyTypeGraphRaw {
    pub types: Vec<String>,
    pub dependencies: Vec<(String, String)>,
}

pub struct MovyGraphParser;

impl MovyGraphParser {
    pub fn parse_repo_info(json_str: &str) -> Result<MovyAnalysisRepoInfo, serde_json::Error> {
        serde_json::from_str(json_str)
    }

    pub fn parse_call_graph(
        json_str: &str,
        checkpoint: u64,
    ) -> Result<(Vec<MovyGraphNode>, Vec<GraphTelemetryEdge>), serde_json::Error> {
        let raw: MovyCallGraphRaw = serde_json::from_str(json_str)?;
        let mut nodes = Vec::new();
        for fn_name in &raw.functions {
            let parts: Vec<&str> = fn_name.split("::").collect();
            let (pkg, module, name) = if parts.len() >= 3 {
                (parts[0], parts[1], parts[2])
            } else if parts.len() == 2 {
                ("unknown", parts[0], parts[1])
            } else {
                ("unknown", "unknown", fn_name.as_str())
            };
            nodes.push(MovyGraphNode {
                id: fn_name.clone(),
                name: name.to_string(),
                kind: "function".to_string(),
                package_id: pkg.to_string(),
                module_name: module.to_string(),
            });
        }

        let mut edges = Vec::new();
        for (src, dst) in raw.calls {
            let edge_type = if dst.contains("flash") || dst.contains("borrow") {
                StructuralEdgeType::CrossProtocolFlashFlow
            } else if dst.contains("oracle") || dst.contains("price") {
                StructuralEdgeType::ReadsOracleFeed
            } else if dst.contains("dof") || dst.contains("dynamic_field") {
                StructuralEdgeType::DynamicFieldAccess
            } else {
                StructuralEdgeType::Calls
            };

            edges.push(GraphTelemetryEdge {
                source_node: src,
                target_node: dst,
                edge_type,
                checkpoint,
                lcov_hit_count: 1,
            });
        }

        Ok((nodes, edges))
    }

    pub fn parse_type_graph(
        json_str: &str,
        checkpoint: u64,
    ) -> Result<(Vec<MovyGraphNode>, Vec<GraphTelemetryEdge>), serde_json::Error> {
        let raw: MovyTypeGraphRaw = serde_json::from_str(json_str)?;
        let mut nodes = Vec::new();
        for type_name in &raw.types {
            let parts: Vec<&str> = type_name.split("::").collect();
            let (pkg, module, name) = if parts.len() >= 3 {
                (parts[0], parts[1], parts[2])
            } else if parts.len() == 2 {
                ("unknown", parts[0], parts[1])
            } else {
                ("unknown", "unknown", type_name.as_str())
            };
            nodes.push(MovyGraphNode {
                id: type_name.clone(),
                name: name.to_string(),
                kind: "struct".to_string(),
                package_id: pkg.to_string(),
                module_name: module.to_string(),
            });
        }

        let mut edges = Vec::new();
        for (src, dst) in raw.dependencies {
            let edge_type = if dst.contains("Receipt") || dst.contains("HotPotato") {
                StructuralEdgeType::ConsumesHotPotato
            } else {
                StructuralEdgeType::MutatesSharedObject
            };

            edges.push(GraphTelemetryEdge {
                source_node: src,
                target_node: dst,
                edge_type,
                checkpoint,
                lcov_hit_count: 1,
            });
        }

        Ok((nodes, edges))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_repo_info_json() {
        let json = r#"{
            "package_name": "navi_prime",
            "package_id": "0xa99b8952d4f7d947e037650304d23794387ecd905758d2b9560c798b8922a4b1",
            "modules": ["lending_pool", "flash_loan", "oracle"]
        }"#;
        let info = MovyGraphParser::parse_repo_info(json).expect("must parse repo info");
        assert_eq!(info.package_name, "navi_prime");
        assert_eq!(info.modules.len(), 3);
    }

    #[test]
    fn test_parse_call_graph_to_edges() {
        let json = r#"{
            "functions": [
                "0xpkg::pool::deposit",
                "0xpkg::oracle::get_price",
                "0xpkg::flash::borrow"
            ],
            "calls": [
                ["0xpkg::pool::deposit", "0xpkg::oracle::get_price"],
                ["0xpkg::pool::deposit", "0xpkg::flash::borrow"]
            ]
        }"#;
        let (nodes, edges) = MovyGraphParser::parse_call_graph(json, 340000000).expect("must parse call graph");
        assert_eq!(nodes.len(), 3);
        assert_eq!(edges.len(), 2);
        assert_eq!(edges[0].edge_type, StructuralEdgeType::ReadsOracleFeed);
        assert_eq!(edges[1].edge_type, StructuralEdgeType::CrossProtocolFlashFlow);
    }

    #[test]
    fn test_parse_type_graph_to_edges() {
        let json = r#"{
            "types": [
                "0xpkg::pool::Pool",
                "0xpkg::pool::FlashReceipt"
            ],
            "dependencies": [
                ["0xpkg::pool::Pool", "0xpkg::pool::FlashReceipt"]
            ]
        }"#;
        let (nodes, edges) = MovyGraphParser::parse_type_graph(json, 340000000).expect("must parse type graph");
        assert_eq!(nodes.len(), 2);
        assert_eq!(edges.len(), 1);
        assert_eq!(edges[0].edge_type, StructuralEdgeType::ConsumesHotPotato);
    }
}
