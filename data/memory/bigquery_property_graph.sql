-- BigQuery Property Graph DDL for ASI-Arch Sui Move Security Swarm
CREATE SCHEMA IF NOT EXISTS `shadow-511912.sui_security_graph`
  OPTIONS (location = 'europe-west3');

CREATE TABLE IF NOT EXISTS `shadow-511912.sui_security_graph.graph_nodes` (
  node_id STRING NOT NULL,
  node_label STRING NOT NULL,
  title STRING NOT NULL,
  properties_json JSON,
  content_sha256 STRING NOT NULL
);

CREATE TABLE IF NOT EXISTS `shadow-511912.sui_security_graph.graph_edges` (
  edge_id STRING NOT NULL,
  source_id STRING NOT NULL,
  target_id STRING NOT NULL,
  edge_type STRING NOT NULL,
  properties_json JSON
);

CREATE OR REPLACE PROPERTY GRAPH `shadow-511912.sui_security_graph.sui_asi_arch_graph`
  NODE TABLES (
    `shadow-511912.sui_security_graph.graph_nodes` AS graph_nodes
      KEY (node_id)
      LABEL GraphNode PROPERTIES (node_id, node_label, title, properties_json, content_sha256)
  )
  EDGE TABLES (
    `shadow-511912.sui_security_graph.graph_edges` AS graph_edges
      KEY (edge_id)
      SOURCE KEY (source_id) REFERENCES graph_nodes (node_id)
      DESTINATION KEY (target_id) REFERENCES graph_nodes (node_id)
      LABEL RelatesTo PROPERTIES (edge_id, edge_type, properties_json)
  );
