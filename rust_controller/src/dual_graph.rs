//! Dual Graph Architecture: Separation of Protocol Graph and Execution Graph.
//!
//! Enforces:
//! - 7 Assertion Statuses: Extracted, Inferred, Hypothesized, Tested, Confirmed, Contradicted, Stale
//! - Provenance on all elements
//! - Incremental package upgrade deltas (setting dependent edges to Stale)

use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum AssertionStatus {
    Extracted,
    Inferred,
    Hypothesized,
    Tested,
    Confirmed,
    Contradicted,
    Stale,
}

impl From<AssertionStatus> for shadow_graph_model::AssertionStatus {
    fn from(status: AssertionStatus) -> Self {
        match status {
            AssertionStatus::Extracted => shadow_graph_model::AssertionStatus::Extracted,
            AssertionStatus::Inferred => shadow_graph_model::AssertionStatus::Inferred,
            AssertionStatus::Hypothesized => shadow_graph_model::AssertionStatus::Hypothesized,
            AssertionStatus::Tested => shadow_graph_model::AssertionStatus::Tested,
            AssertionStatus::Confirmed => shadow_graph_model::AssertionStatus::Confirmed,
            AssertionStatus::Contradicted => shadow_graph_model::AssertionStatus::Contradicted,
            AssertionStatus::Stale => shadow_graph_model::AssertionStatus::Stale,
        }
    }
}

impl From<shadow_graph_model::AssertionStatus> for AssertionStatus {
    fn from(status: shadow_graph_model::AssertionStatus) -> Self {
        match status {
            shadow_graph_model::AssertionStatus::Extracted => AssertionStatus::Extracted,
            shadow_graph_model::AssertionStatus::Inferred => AssertionStatus::Inferred,
            shadow_graph_model::AssertionStatus::Hypothesized => AssertionStatus::Hypothesized,
            shadow_graph_model::AssertionStatus::Tested => AssertionStatus::Tested,
            shadow_graph_model::AssertionStatus::Confirmed => AssertionStatus::Confirmed,
            shadow_graph_model::AssertionStatus::Contradicted => AssertionStatus::Contradicted,
            shadow_graph_model::AssertionStatus::Stale => AssertionStatus::Stale,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DualGraphNode {
    pub id: String,
    pub label: String,
    pub graph_plane: String, // "PROTOCOL_GRAPH" or "EXECUTION_GRAPH"
    pub assertion_status: AssertionStatus,
    pub source_ref: String,
    pub observed_at: u64,
    pub package_digest: String,
    pub evidence_refs: Vec<String>,
    pub properties: HashMap<String, String>,
}

impl DualGraphNode {
    /// Maps this node's plane string to `shadow_graph_model::GraphPlane`.
    pub fn to_graph_plane(&self) -> shadow_graph_model::GraphPlane {
        if self.graph_plane.eq_ignore_ascii_case("EXECUTION_GRAPH") {
            shadow_graph_model::GraphPlane::ExecutionGraph
        } else {
            shadow_graph_model::GraphPlane::ProtocolGraph
        }
    }

    /// Exports canonical `shadow_graph_model::ProvenanceMetadata` for this node.
    pub fn to_provenance_metadata(
        &self,
        tool_version: &str,
    ) -> shadow_graph_model::ProvenanceMetadata {
        shadow_graph_model::ProvenanceMetadata {
            source_ref: self.source_ref.clone(),
            observed_at: self.observed_at.to_string(),
            package_digest: self.package_digest.clone(),
            tool_version: tool_version.to_string(),
            evidence_refs: self.evidence_refs.clone(),
            assertion_status: self.assertion_status.clone().into(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DualGraphEdge {
    pub id: String,
    pub source_id: String,
    pub target_id: String,
    pub relation: String,
    pub assertion_status: AssertionStatus,
    pub created_at: u64,
}

#[derive(Debug, Default, Clone, Serialize, Deserialize)]
pub struct DualGraphState {
    pub protocol_nodes: HashMap<String, DualGraphNode>,
    pub protocol_edges: Vec<DualGraphEdge>,
    pub execution_nodes: HashMap<String, DualGraphNode>,
    pub execution_edges: Vec<DualGraphEdge>,
}

impl DualGraphState {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn add_protocol_node(&mut self, mut node: DualGraphNode) {
        node.graph_plane = "PROTOCOL_GRAPH".to_string();
        self.protocol_nodes.insert(node.id.clone(), node);
    }

    pub fn add_execution_node(&mut self, mut node: DualGraphNode) {
        node.graph_plane = "EXECUTION_GRAPH".to_string();
        self.execution_nodes.insert(node.id.clone(), node);
    }

    pub fn add_protocol_edge(
        &mut self,
        id: impl Into<String>,
        src: impl Into<String>,
        dst: impl Into<String>,
        relation: impl Into<String>,
    ) {
        let id_s = id.into();
        let src_s = src.into();
        let dst_s = dst.into();
        let rel_s = relation.into();
        if self
            .protocol_edges
            .iter()
            .any(|e| e.source_id == src_s && e.target_id == dst_s && e.relation == rel_s)
        {
            return;
        }
        self.protocol_edges.push(DualGraphEdge {
            id: id_s,
            source_id: src_s,
            target_id: dst_s,
            relation: rel_s,
            assertion_status: AssertionStatus::Extracted,
            created_at: 0,
        });
    }

    /// Adds or updates a deduplicated execution edge in `EXECUTION_GRAPH`.
    pub fn add_execution_edge(
        &mut self,
        id: impl Into<String>,
        src: impl Into<String>,
        dst: impl Into<String>,
        relation: impl Into<String>,
        assertion_status: AssertionStatus,
        created_at: u64,
    ) {
        let id_s = id.into();
        let src_s = src.into();
        let dst_s = dst.into();
        let rel_s = relation.into();
        if let Some(existing) = self
            .execution_edges
            .iter_mut()
            .find(|e| e.source_id == src_s && e.target_id == dst_s && e.relation == rel_s)
        {
            existing.assertion_status = assertion_status;
            existing.created_at = created_at;
            return;
        }
        self.execution_edges.push(DualGraphEdge {
            id: id_s,
            source_id: src_s,
            target_id: dst_s,
            relation: rel_s,
            assertion_status,
            created_at,
        });
    }

    /// Ingests LadybugDB-first L2 SHM v2 structural hints (`kuzu_rel:*`, `W1..W10`) as
    /// `PROTOCOL_GRAPH` edges bound to `protocol::module::function`. The legacy API name and
    /// hint/edge aliases stay stable for existing callers.
    pub fn ingest_kuzu_hints_as_protocol_edges(
        &mut self,
        protocol: &str,
        module: &str,
        function: &str,
        kuzu_hints: &[String],
        package_digest: &str,
    ) -> usize {
        self.ingest_kuzu_hints_as_protocol_edges_with_source(
            protocol,
            module,
            function,
            kuzu_hints,
            package_digest,
            None,
        )
    }

    #[allow(clippy::too_many_arguments)]
    pub fn ingest_kuzu_hints_as_protocol_edges_with_source(
        &mut self,
        protocol: &str,
        module: &str,
        function: &str,
        kuzu_hints: &[String],
        package_digest: &str,
        source_detail: Option<&str>,
    ) -> usize {
        if kuzu_hints.is_empty() {
            return 0;
        }
        let source_backend = source_detail
            .map(crate::storage_router::graph_source_backend_from_detail)
            .unwrap_or_else(|| {
                let lbug_arrow =
                    crate::kuzu_cache::resolve_shadow_ipc_root().join("lbug_l2_w1_w10.arrow");
                let lbug_db = std::env::var("SHADOW_LADYBUG_DB_PATH")
                    .ok()
                    .map(std::path::PathBuf::from)
                    .filter(|path| path.is_file());
                if lbug_arrow.is_file() || lbug_db.is_some() {
                    "ladybug"
                } else {
                    "kuzu_legacy_fallback"
                }
            });
        let source_ref = if source_backend == "ladybug" {
            "ladybug_l2_shm_v2"
        } else {
            "kuzu_l2_shm_v2"
        };
        let fn_node_id = format!(
            "{}::{}::{}",
            protocol.trim(),
            module.trim(),
            function.trim()
        );
        if let Some(existing) = self.protocol_nodes.get_mut(&fn_node_id) {
            existing.source_ref = source_ref.to_string();
        } else {
            let mut props = HashMap::new();
            props.insert("protocol".to_string(), protocol.to_string());
            props.insert("module".to_string(), module.to_string());
            props.insert("function".to_string(), function.to_string());
            self.add_protocol_node(DualGraphNode {
                id: fn_node_id.clone(),
                label: "FunctionNode".to_string(),
                graph_plane: "PROTOCOL_GRAPH".to_string(),
                assertion_status: AssertionStatus::Extracted,
                source_ref: source_ref.to_string(),
                observed_at: 0,
                package_digest: package_digest.to_string(),
                evidence_refs: Vec::new(),
                properties: props,
            });
        }

        let before = self.protocol_edges.len();
        for hint in kuzu_hints.iter().take(128) {
            let trimmed = hint.trim();
            if trimmed.is_empty() {
                continue;
            }
            let (rel, dst) = if let Some(rest) = trimmed.strip_prefix("kuzu_rel:") {
                let mut parts = rest.splitn(2, "->");
                let r = parts.next().unwrap_or("KUZU_REL").trim();
                let target = parts.next().unwrap_or(rest).trim();
                (
                    format!("KUZU_{}", r.to_ascii_uppercase().replace(' ', "_")),
                    target.to_string(),
                )
            } else {
                ("KUZU_W_SIGNAL".to_string(), trimmed.to_string())
            };
            self.add_protocol_edge(
                format!("kuzu_{}_{}_{}", fn_node_id, rel, dst),
                fn_node_id.clone(),
                dst,
                rel,
            );
        }
        self.protocol_edges.len().saturating_sub(before)
    }

    /// Records a real finding, E2/E3 witness, or verified coverage-frontier gain into
    /// `EXECUTION_GRAPH` and derives immediate in-memory `AutoComboCandidate` steering chains
    /// connecting the active target to coupled partner protocols.
    #[allow(clippy::too_many_arguments)]
    pub fn record_finding_or_coverage_feedback(
        &mut self,
        protocol: &str,
        module: &str,
        function: &str,
        package_digest: &str,
        arm: &str,
        status: AssertionStatus,
        evidence_refs: &[String],
        partner_protocols: &[String],
        priority_hint: f64,
        observed_at: u64,
    ) -> Vec<AutoComboCandidate> {
        let target_id = format!(
            "{}::{}::{}",
            protocol.trim(),
            module.trim(),
            function.trim()
        );
        let exec_node_id = format!("EXEC::{}::{}", arm.trim(), target_id);
        let mut props = HashMap::new();
        props.insert("arm".to_string(), arm.to_string());
        props.insert("protocol".to_string(), protocol.to_string());
        props.insert("module".to_string(), module.to_string());
        props.insert("function".to_string(), function.to_string());
        self.add_execution_node(DualGraphNode {
            id: exec_node_id.clone(),
            label: "FrameworkExecutionNode".to_string(),
            graph_plane: "EXECUTION_GRAPH".to_string(),
            assertion_status: status.clone(),
            source_ref: arm.to_string(),
            observed_at,
            package_digest: package_digest.to_string(),
            evidence_refs: evidence_refs.to_vec(),
            properties: props,
        });

        let primary_rel = match status {
            AssertionStatus::Confirmed => "CONFIRMED_WITNESS_ON",
            AssertionStatus::Contradicted => "CONTRADICTED_ON",
            _ => "COVERAGE_FRONTIER_EXTENDED_ON",
        };
        self.add_execution_edge(
            format!("exec_{}_{}", exec_node_id, target_id),
            exec_node_id.clone(),
            target_id.clone(),
            primary_rel,
            status.clone(),
            observed_at,
        );

        let mut derived_combos = Vec::new();
        if matches!(status, AssertionStatus::Confirmed | AssertionStatus::Tested) {
            let clean_partners: Vec<String> = partner_protocols
                .iter()
                .map(|p| p.trim().to_string())
                .filter(|p| !p.is_empty() && !p.eq_ignore_ascii_case(protocol.trim()))
                .collect();
            for partner in clean_partners.iter().take(17) {
                self.add_execution_edge(
                    format!("steer_{}_to_{}", target_id, partner),
                    target_id.clone(),
                    partner.clone(),
                    "COUPLED_PARTNER_STEER",
                    status.clone(),
                    observed_at,
                );
                let monetizer = clean_partners
                    .iter()
                    .find(|p| *p != partner)
                    .cloned()
                    .unwrap_or_else(|| partner.clone());
                derived_combos.push(AutoComboCandidate {
                    producer_id: target_id.clone(),
                    propagator_id: partner.clone(),
                    monetizer_id: monetizer,
                    seed_evidence: if evidence_refs.is_empty() {
                        vec![format!("dual_graph:{}:{}", arm, observed_at)]
                    } else {
                        evidence_refs.iter().take(16).cloned().collect()
                    },
                    priority_hint: priority_hint.clamp(0.10, 1.0),
                });
            }
        }
        derived_combos
    }

    /// Loads persisted `DualGraphState` from disk (returns empty state if absent or unreadable).
    pub fn load_from_file(path: &std::path::Path) -> Self {
        if !path.is_file() {
            return Self::new();
        }
        match std::fs::read_to_string(path)
            .ok()
            .and_then(|txt| serde_json::from_str::<Self>(&txt).ok())
        {
            Some(state) => state,
            None => Self::new(),
        }
    }

    /// Atomically persists `DualGraphState` via temp file + rename so concurrent readers
    /// never observe truncated JSON across daemon restarts.
    pub fn save_atomic(&self, path: &std::path::Path) -> Result<(), String> {
        if let Some(parent) = path.parent().filter(|p| !p.as_os_str().is_empty()) {
            std::fs::create_dir_all(parent)
                .map_err(|e| format!("create_dir_all({}): {}", parent.display(), e))?;
        }
        let body = serde_json::to_string_pretty(self)
            .map_err(|e| format!("serialize DualGraphState: {}", e))?;
        let tmp = path.with_extension(format!("json.tmp.{}", std::process::id()));
        std::fs::write(&tmp, body).map_err(|e| format!("write({}): {}", tmp.display(), e))?;
        std::fs::rename(&tmp, path).map_err(|e| {
            let _ = std::fs::remove_file(&tmp);
            format!("rename({} -> {}): {}", tmp.display(), path.display(), e)
        })
    }

    /// Merges incoming `AutoComboCandidate` entries (e.g. from Neo4j self-sorting Cypher) into
    /// `existing` without clobbering in-memory `DualGraphState`-derived combos.
    /// Deduplicates by `(producer_id, propagator_id, monetizer_id)`, keeps the highest
    /// `priority_hint`, merges unique `seed_evidence`, and bounds the list to `max_len`.
    pub fn merge_auto_combo_candidates(
        existing: &mut Vec<AutoComboCandidate>,
        incoming: Vec<AutoComboCandidate>,
        max_len: usize,
    ) {
        for cand in incoming {
            if cand.producer_id.trim().is_empty() || cand.propagator_id.trim().is_empty() {
                continue;
            }
            if let Some(slot) = existing.iter_mut().find(|e| {
                e.producer_id == cand.producer_id
                    && e.propagator_id == cand.propagator_id
                    && e.monetizer_id == cand.monetizer_id
            }) {
                if cand.priority_hint > slot.priority_hint {
                    slot.priority_hint = cand.priority_hint;
                }
                for ev in cand.seed_evidence {
                    if !ev.trim().is_empty() && !slot.seed_evidence.contains(&ev) {
                        slot.seed_evidence.push(ev);
                    }
                }
            } else {
                existing.push(cand);
            }
        }
        existing.sort_by(|a, b| {
            b.priority_hint
                .partial_cmp(&a.priority_hint)
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        if existing.len() > max_len {
            existing.truncate(max_len);
        }
    }

    /// Incremental upgrade delta: Sets all dependent edges from the old package to STALE.
    pub fn apply_package_upgrade(&mut self, old_pkg: &str, _new_pkg: &str) -> usize {
        let mut stale_count = 0;
        for edge in &mut self.protocol_edges {
            if edge.source_id.contains(old_pkg) || edge.target_id.contains(old_pkg) {
                edge.assertion_status = AssertionStatus::Stale;
                stale_count += 1;
            }
        }
        stale_count
    }

    /// Read-only candidate feedback. Caller owns enqueueing and all Gate checks.
    /// Missing confidence is zero; candidates are not promoted to verified findings.
    pub fn generate_self_sorting_cypher_feedback_query() -> &'static str {
        r#"
MATCH (exec:FrameworkExecutionNode)-[:PRODUCES_CANDIDATE]->(find:FindingCandidateNode)-[:VERIFIES_DEFECT_IN]->(producer:FunctionNode)
WHERE exec.execution_status = 'COMPLETED'
  AND find.assertion_status IN ['TESTED', 'VIOLATION_CANDIDATE']
  AND find.is_compiler_lint_or_balance_join = FALSE
  AND size(coalesce(find.evidence_refs, [])) > 0
MATCH (producer)-[:WRITES|ACQUIRES_MUT]->(shared:StateObjectNode)<-[:READS|ACQUIRES_MUT]-(propagator:FunctionNode)
MATCH (propagator)-[:WRITES|ACQUIRES_MUT]->(economic:StateObjectNode)<-[:READS|ACQUIRES_MUT]-(monetizer:FunctionNode)
WHERE producer <> propagator AND propagator <> monetizer AND producer <> monetizer
  AND NOT EXISTS {
    MATCH (dead:ExecutionTargetNode)
    WHERE (dead.target_key = producer.node_id
           OR dead.combo_hash = producer.node_id + ':' + propagator.node_id + ':' + monetizer.node_id)
      AND (dead.last_verdict IN ['dead_end_refuted', 'WITNESS_REJECTED_FP']
           OR coalesce(dead.negative_cache, false) = true)
      AND dead.package_digest = producer.package_digest
  }
RETURN producer.node_id AS producer_id, propagator.node_id AS propagator_id,
       monetizer.node_id AS monetizer_id, find.evidence_refs AS seed_evidence,
       coalesce(find.confidence_score, 0.0) AS priority_hint
ORDER BY priority_hint DESC LIMIT 250
"#
    }

    /// Full Cross-Package Upgrade Diffing (`um Cross-Package erweitern.ini` & `doc_07` Section 3):
    /// Compares `old_pkg` vs `new_pkg`, marks stale edges, identifies missing version guards (`D2`),
    /// shared object schema desync (`D5`), `public(package)` visibility widening (`C3`), and
    /// downstream dependent packages still pinned to `old_pkg`.
    pub fn diff_cross_package_upgrade(
        &mut self,
        old_pkg: &str,
        new_pkg: &str,
        old_digest: &str,
        new_digest: &str,
        old_entrypoints: &[String],
        new_entrypoints: &[String],
        shared_objects_without_version_check: &[String],
        downstream_dependent_packages: &[String],
    ) -> CrossPackageUpgradeDiff {
        let stale_edges_marked = self.apply_package_upgrade(old_pkg, new_pkg);

        let missing_version_guards: Vec<String> = old_entrypoints
            .iter()
            .filter(|ep| !ep.contains("assert_version"))
            .cloned()
            .collect();

        let visibility_widened_functions: Vec<String> = new_entrypoints
            .iter()
            .filter(|ep| !old_entrypoints.contains(ep))
            .cloned()
            .collect();

        for ep in &missing_version_guards {
            let mut props = HashMap::new();
            props.insert("package_id".to_string(), old_pkg.to_string());
            props.insert("missing_version_check".to_string(), "true".to_string());
            self.add_protocol_node(DualGraphNode {
                id: format!("{}::{}", old_pkg, ep),
                label: "LegacyEntrypoint".to_string(),
                graph_plane: "PROTOCOL_GRAPH".to_string(),
                assertion_status: AssertionStatus::Extracted,
                source_ref: old_pkg.to_string(),
                observed_at: 0,
                package_digest: old_digest.to_string(),
                evidence_refs: Vec::new(),
                properties: props,
            });
            self.add_protocol_edge(
                format!("legacy_ep_{}_{}", old_pkg, ep),
                old_pkg,
                format!("{}::{}", old_pkg, ep),
                "LEGACY_UNVERSIONED_ENTRYPOINT",
            );
        }

        for shared_obj in shared_objects_without_version_check {
            let mut props = HashMap::new();
            props.insert("package_id".to_string(), old_pkg.to_string());
            props.insert("schema_desync".to_string(), "true".to_string());
            self.add_protocol_node(DualGraphNode {
                id: shared_obj.clone(),
                label: "StateObjectNode".to_string(),
                graph_plane: "PROTOCOL_GRAPH".to_string(),
                assertion_status: AssertionStatus::Extracted,
                source_ref: old_pkg.to_string(),
                observed_at: 0,
                package_digest: old_digest.to_string(),
                evidence_refs: Vec::new(),
                properties: props,
            });
            self.add_protocol_edge(
                format!("desync_obj_{}_{}", old_pkg, shared_obj),
                old_pkg,
                shared_obj.clone(),
                "ACCESSES_DESYNCED_SHARED_OBJECT",
            );
        }

        self.execution_edges.push(DualGraphEdge {
            id: format!("upgrade_diff_{}_to_{}", old_pkg, new_pkg),
            source_id: old_pkg.to_string(),
            target_id: new_pkg.to_string(),
            relation: "CROSS_PACKAGE_UPGRADE_REGRESSION_CANDIDATE".to_string(),
            assertion_status: AssertionStatus::Hypothesized,
            created_at: 1_793_000_000,
        });

        let risk = (0.40
            + 0.15 * (missing_version_guards.len().min(3) as f64)
            + 0.15 * (shared_objects_without_version_check.len().min(2) as f64)
            + 0.10 * (downstream_dependent_packages.len().min(2) as f64))
            .min(0.99);

        CrossPackageUpgradeDiff {
            old_package_id: old_pkg.to_string(),
            new_package_id: new_pkg.to_string(),
            old_digest: old_digest.to_string(),
            new_digest: new_digest.to_string(),
            stale_edges_marked,
            missing_version_guards,
            schema_desync_shared_objects: shared_objects_without_version_check.to_vec(),
            visibility_widened_functions,
            affected_downstream_packages: downstream_dependent_packages.to_vec(),
            regression_risk_score: (risk * 1000.0).round() / 1000.0,
        }
    }

    /// Queries real candidate upgrade-bypass targets along UPGRADES_TO execution edges (Triplet D2 x D5 x C3)
    /// from `self.protocol_nodes` / `self.protocol_edges`. Returns an empty `Vec` if no real legacy
    /// unversioned entrypoint and desynced shared object exist in the graph (zero placeholder strings).
    pub fn query_d2_d5_c3_upgrade_bypass(&self) -> Vec<D2D5C3UpgradeBypassCandidate> {
        let mut candidates = Vec::new();
        for edge in &self.execution_edges {
            if !(edge.relation.contains("UPGRADE") || edge.relation == "UPGRADES_TO") {
                continue;
            }
            let legacy_eps: Vec<String> = self
                .protocol_edges
                .iter()
                .filter(|pe| {
                    pe.source_id == edge.source_id && pe.relation == "LEGACY_UNVERSIONED_ENTRYPOINT"
                })
                .map(|pe| pe.target_id.clone())
                .chain(self.protocol_nodes.values().filter_map(|n| {
                    let same_pkg = n
                        .properties
                        .get("package_id")
                        .is_some_and(|p| p == &edge.source_id)
                        || n.source_ref == edge.source_id;
                    let unversioned = n
                        .properties
                        .get("missing_version_check")
                        .is_some_and(|v| v == "true");
                    if same_pkg && unversioned && n.label == "LegacyEntrypoint" {
                        Some(n.id.clone())
                    } else {
                        None
                    }
                }))
                .collect();

            let desynced_objs: Vec<String> = self
                .protocol_edges
                .iter()
                .filter(|pe| {
                    pe.source_id == edge.source_id
                        && pe.relation == "ACCESSES_DESYNCED_SHARED_OBJECT"
                })
                .map(|pe| pe.target_id.clone())
                .chain(self.protocol_nodes.values().filter_map(|n| {
                    let same_pkg = n
                        .properties
                        .get("package_id")
                        .is_some_and(|p| p == &edge.source_id)
                        || n.source_ref == edge.source_id;
                    let desynced = n
                        .properties
                        .get("schema_desync")
                        .is_some_and(|v| v == "true");
                    if same_pkg && desynced && n.label == "StateObjectNode" {
                        Some(n.id.clone())
                    } else {
                        None
                    }
                }))
                .collect();

            let mut seen_pairs = std::collections::HashSet::new();
            for ep in &legacy_eps {
                for obj in &desynced_objs {
                    if !seen_pairs.insert((ep.clone(), obj.clone())) {
                        continue;
                    }
                    let boost = 1.0
                        + 0.25 * (legacy_eps.len().min(4) as f64)
                        + 0.25 * (desynced_objs.len().min(4) as f64);
                    candidates.push(D2D5C3UpgradeBypassCandidate {
                        old_package: edge.source_id.clone(),
                        new_package: edge.target_id.clone(),
                        legacy_entrypoint: ep.clone(),
                        desynced_shared_object: obj.clone(),
                        missing_version_check: true,
                        priority_boost: (boost * 1000.0).round() / 1000.0,
                    });
                }
            }
        }
        candidates
    }

    /// Builds canonical `shadow_graph_model::ProvenanceMetadata` for a node in either
    /// `PROTOCOL_GRAPH` or `EXECUTION_GRAPH`.
    pub fn build_provenance_metadata(
        &self,
        node_id: &str,
        tool_version: &str,
    ) -> Option<shadow_graph_model::ProvenanceMetadata> {
        self.protocol_nodes
            .get(node_id)
            .or_else(|| self.execution_nodes.get(node_id))
            .map(|n| n.to_provenance_metadata(tool_version))
    }

    /// Projects active (non-`Contradicted`, non-`Stale`) protocol graph edges into a zero-token
    /// `shadow_graph_projection::BitVectorProjection` adjacency matrix (`Vec<u64>`).
    pub fn project_to_bit_vector(&self) -> shadow_graph_projection::BitVectorProjection {
        let mut node_ids: Vec<String> = self.protocol_nodes.keys().cloned().collect();
        for edge in &self.protocol_edges {
            if matches!(
                edge.assertion_status,
                AssertionStatus::Contradicted | AssertionStatus::Stale
            ) {
                continue;
            }
            if !node_ids.iter().any(|x| x == &edge.source_id) {
                node_ids.push(edge.source_id.clone());
            }
            if !node_ids.iter().any(|x| x == &edge.target_id) {
                node_ids.push(edge.target_id.clone());
            }
        }
        node_ids.sort();
        node_ids.dedup();
        let n = node_ids.len();
        let mut proj = shadow_graph_projection::BitVectorProjection::new(n);
        if n == 0 {
            return proj;
        }
        let idx_map: HashMap<&str, usize> = node_ids
            .iter()
            .enumerate()
            .map(|(i, s)| (s.as_str(), i))
            .collect();
        for edge in &self.protocol_edges {
            if matches!(
                edge.assertion_status,
                AssertionStatus::Contradicted | AssertionStatus::Stale
            ) {
                continue;
            }
            if let (Some(&u), Some(&v)) = (
                idx_map.get(edge.source_id.as_str()),
                idx_map.get(edge.target_id.as_str()),
            ) {
                let bit_idx = u * n + v;
                let word = bit_idx / 64;
                let offset = bit_idx % 64;
                if let Some(slot) = proj.adjacency_bits.get_mut(word) {
                    let mask = 1u64 << offset;
                    if (*slot & mask) == 0 {
                        *slot |= mask;
                        proj.edge_count += 1;
                    }
                }
            }
        }
        proj
    }

    /// Checks 1-hop or 2-hop reachability between `src_hint` and `dst_hint` in $O(1)$ bit operations
    /// via `shadow_graph_projection::BitVectorProjection`.
    pub fn has_bit_vector_reachability(&self, src_hint: &str, dst_hint: &str) -> bool {
        let mut node_ids: Vec<String> = self.protocol_nodes.keys().cloned().collect();
        for edge in &self.protocol_edges {
            if matches!(
                edge.assertion_status,
                AssertionStatus::Contradicted | AssertionStatus::Stale
            ) {
                continue;
            }
            if !node_ids.iter().any(|x| x == &edge.source_id) {
                node_ids.push(edge.source_id.clone());
            }
            if !node_ids.iter().any(|x| x == &edge.target_id) {
                node_ids.push(edge.target_id.clone());
            }
        }
        node_ids.sort();
        node_ids.dedup();
        let n = node_ids.len();
        if n == 0 {
            return false;
        }
        let src_lc = src_hint.to_ascii_lowercase();
        let dst_lc = dst_hint.to_ascii_lowercase();
        let Some(u) = node_ids
            .iter()
            .position(|id| id == src_hint || id.to_ascii_lowercase().contains(&src_lc))
        else {
            return false;
        };
        let Some(v) = node_ids
            .iter()
            .position(|id| id == dst_hint || id.to_ascii_lowercase().contains(&dst_lc))
        else {
            return false;
        };
        if u == v {
            return true;
        }
        let proj = self.project_to_bit_vector();
        let has_bit = |a: usize, b: usize| -> bool {
            let bit_idx = a * n + b;
            proj.adjacency_bits
                .get(bit_idx / 64)
                .is_some_and(|w| (*w & (1u64 << (bit_idx % 64))) != 0)
        };
        if has_bit(u, v) || has_bit(v, u) {
            return true;
        }
        (0..n)
            .any(|mid| (has_bit(u, mid) && has_bit(mid, v)) || (has_bit(v, mid) && has_bit(mid, u)))
    }

    /// Parses Movy `call-graph`, `type-graph`, or `export-repo-info` JSON payloads via
    /// `movy_adapter_graph::MovyGraphParser` and ingests the typed `MovyGraphNode` and
    /// `GraphTelemetryEdge` (`StructuralEdgeType`) records into `DualGraphState`.
    pub fn ingest_movy_adapter_graph(
        &mut self,
        json_str: &str,
        checkpoint: u64,
        package_digest: &str,
    ) -> usize {
        use movy_adapter_graph::{MovyGraphParser, StructuralEdgeType};

        let map_edge_type = |et: &StructuralEdgeType| -> &'static str {
            match et {
                StructuralEdgeType::Calls => "CALLS",
                StructuralEdgeType::MutatesSharedObject => "MUTATES_SHARED_OBJECT",
                StructuralEdgeType::ConsumesHotPotato => "CONSUMES_HOT_POTATO",
                StructuralEdgeType::ReadsOracleFeed => "READS_ORACLE_FEED",
                StructuralEdgeType::BitShiftOrCast => "BIT_SHIFT_OR_CAST",
                StructuralEdgeType::DynamicFieldAccess => "DYNAMIC_FIELD_ACCESS",
                StructuralEdgeType::CrossProtocolFlashFlow => "CROSS_PROTOCOL_FLASH_FLOW",
                StructuralEdgeType::PaperVsCodeDivergence => "PAPER_VS_CODE_DIVERGENCE",
            }
        };

        let mut ingested = 0usize;
        if let Ok((nodes, edges)) = MovyGraphParser::parse_call_graph(json_str, checkpoint) {
            for n in nodes {
                let mut props = HashMap::new();
                props.insert("package_id".to_string(), n.package_id);
                props.insert("module".to_string(), n.module_name);
                props.insert("kind".to_string(), n.kind.clone());
                self.add_protocol_node(DualGraphNode {
                    id: n.id,
                    label: n.kind,
                    graph_plane: "PROTOCOL_GRAPH".to_string(),
                    assertion_status: AssertionStatus::Extracted,
                    source_ref: "movy_adapter_graph::call_graph".to_string(),
                    observed_at: checkpoint,
                    package_digest: package_digest.to_string(),
                    evidence_refs: Vec::new(),
                    properties: props,
                });
                ingested += 1;
            }
            for e in edges {
                let rel = map_edge_type(&e.edge_type);
                self.add_protocol_edge(
                    format!("movy_cg_{}_{}_{}", e.source_node, rel, e.target_node),
                    e.source_node,
                    e.target_node,
                    rel,
                );
                ingested += 1;
            }
        }
        if let Ok((nodes, edges)) = MovyGraphParser::parse_type_graph(json_str, checkpoint) {
            for n in nodes {
                let mut props = HashMap::new();
                props.insert("package_id".to_string(), n.package_id);
                props.insert("module".to_string(), n.module_name);
                props.insert("kind".to_string(), n.kind.clone());
                self.add_protocol_node(DualGraphNode {
                    id: n.id,
                    label: n.kind,
                    graph_plane: "PROTOCOL_GRAPH".to_string(),
                    assertion_status: AssertionStatus::Extracted,
                    source_ref: "movy_adapter_graph::type_graph".to_string(),
                    observed_at: checkpoint,
                    package_digest: package_digest.to_string(),
                    evidence_refs: Vec::new(),
                    properties: props,
                });
                ingested += 1;
            }
            for e in edges {
                let rel = map_edge_type(&e.edge_type);
                self.add_protocol_edge(
                    format!("movy_tg_{}_{}_{}", e.source_node, rel, e.target_node),
                    e.source_node,
                    e.target_node,
                    rel,
                );
                ingested += 1;
            }
        }
        if let Ok(repo_info) = MovyGraphParser::parse_repo_info(json_str) {
            for m in repo_info.modules {
                let node_id = format!("{}::{}", repo_info.package_name, m);
                let mut props = HashMap::new();
                props.insert("package_id".to_string(), repo_info.package_id.clone());
                props.insert("module".to_string(), m);
                self.add_protocol_node(DualGraphNode {
                    id: node_id.clone(),
                    label: "ModuleNode".to_string(),
                    graph_plane: "PROTOCOL_GRAPH".to_string(),
                    assertion_status: AssertionStatus::Extracted,
                    source_ref: "movy_adapter_graph::repo_info".to_string(),
                    observed_at: checkpoint,
                    package_digest: package_digest.to_string(),
                    evidence_refs: Vec::new(),
                    properties: props,
                });
                ingested += 1;
            }
        }
        ingested
    }

    /// Exports active (non-`Contradicted`, non-`Stale`) protocol edges as a `shadow_graph_projection::CsrMatrixF64`.
    pub fn to_csr_adjacency_matrix(&self) -> (Vec<String>, shadow_graph_projection::CsrMatrixF64) {
        let mut node_ids: Vec<String> = self.protocol_nodes.keys().cloned().collect();
        for edge in &self.protocol_edges {
            if matches!(
                edge.assertion_status,
                AssertionStatus::Contradicted | AssertionStatus::Stale
            ) {
                continue;
            }
            if !node_ids.iter().any(|x| x == &edge.source_id) {
                node_ids.push(edge.source_id.clone());
            }
            if !node_ids.iter().any(|x| x == &edge.target_id) {
                node_ids.push(edge.target_id.clone());
            }
        }
        node_ids.sort();
        node_ids.dedup();
        let n = node_ids.len();
        if n == 0 {
            return (
                node_ids,
                shadow_graph_projection::CsrMatrixF64 {
                    nrows: 0,
                    ncols: 0,
                    indptr: vec![0],
                    indices: Vec::new(),
                    data: Vec::new(),
                },
            );
        }
        let idx_map: HashMap<&str, usize> = node_ids
            .iter()
            .enumerate()
            .map(|(i, s)| (s.as_str(), i))
            .collect();
        let mut adj_rows: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
        for edge in &self.protocol_edges {
            if matches!(
                edge.assertion_status,
                AssertionStatus::Contradicted | AssertionStatus::Stale
            ) {
                continue;
            }
            if let (Some(&src), Some(&dst)) = (
                idx_map.get(edge.source_id.as_str()),
                idx_map.get(edge.target_id.as_str()),
            ) {
                adj_rows[dst].push((src, 1.0));
            }
        }
        let mut indptr = Vec::with_capacity(n + 1);
        let mut indices = Vec::new();
        let mut data = Vec::new();
        indptr.push(0);
        for mut row in adj_rows {
            row.sort_by_key(|(c, _)| *c);
            row.dedup_by_key(|(c, _)| *c);
            for (c, w) in row {
                indices.push(c);
                data.push(w);
            }
            indptr.push(indices.len());
        }
        (
            node_ids,
            shadow_graph_projection::CsrMatrixF64 {
                nrows: n,
                ncols: n,
                indptr,
                indices,
                data,
            },
        )
    }

    /// Computes damped Leontief/Supra-DIIM influence propagation scores over `CsrMatrixF64::matvec`.
    pub fn compute_csr_influence_scores(&self, damping: f64, steps: usize) -> Vec<(String, f64)> {
        let (node_ids, csr) = self.to_csr_adjacency_matrix();
        let n = node_ids.len();
        if n == 0 {
            return Vec::new();
        }
        let alpha = damping.clamp(0.0, 0.99);
        let mut x = vec![1.0 / (n as f64); n];
        for _ in 0..steps.max(1) {
            let ax = csr.matvec(&x);
            let mut next = vec![0.0; n];
            let mut norm = 0.0;
            for i in 0..n {
                next[i] = (1.0 - alpha) / (n as f64) + alpha * ax[i];
                norm += next[i].abs();
            }
            if norm > 1e-12 {
                for v in &mut next {
                    *v /= norm;
                }
            }
            x = next;
        }
        let mut out: Vec<(String, f64)> = node_ids.into_iter().zip(x).collect();
        out.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));
        out
    }

    /// Projects active `AutoComboCandidate` causal chains into bitemporal `shadow_graph_model::TemporalHyperedge`s.
    pub fn build_temporal_hyperedges(
        &self,
        combos: &[AutoComboCandidate],
        valid_from_cp: u64,
        tx_recorded_ms: u64,
    ) -> Vec<shadow_graph_model::TemporalHyperedge> {
        let bitemporal = shadow_graph_model::BitemporalInterval {
            valid_from_cp,
            valid_to_cp: None,
            tx_recorded_ms,
        };
        combos
            .iter()
            .enumerate()
            .filter_map(|(idx, combo)| {
                let incident_nodes: Vec<String> = [
                    combo.producer_id.trim(),
                    combo.propagator_id.trim(),
                    combo.monetizer_id.trim(),
                ]
                .into_iter()
                .filter(|s| !s.is_empty())
                .map(str::to_string)
                .collect();
                if incident_nodes.len() < 2 {
                    return None;
                }
                Some(shadow_graph_model::TemporalHyperedge {
                    hyperedge_id: format!("THF-{}-{}", valid_from_cp, idx),
                    incident_nodes,
                    channel: "CAUSAL_3HOP".to_string(),
                    weight: combo.priority_hint.clamp(0.0, 1.0),
                    bitemporal,
                })
            })
            .collect()
    }
}

/// Typed 3-tuple causal chain candidate returned by the read-only Neo4j self-sorting
/// feedback query (`producer_id -> propagator_id -> monetizer_id`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct AutoComboCandidate {
    pub producer_id: String,
    pub propagator_id: String,
    pub monetizer_id: String,
    pub seed_evidence: Vec<String>,
    pub priority_hint: f64,
}

/// Detailed report produced by Cross-Package Upgrade Diffing (`v_old` -> `v_new`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CrossPackageUpgradeDiff {
    pub old_package_id: String,
    pub new_package_id: String,
    pub old_digest: String,
    pub new_digest: String,
    pub stale_edges_marked: usize,
    pub missing_version_guards: Vec<String>, // Defect D2
    pub schema_desync_shared_objects: Vec<String>, // Defect D5
    pub visibility_widened_functions: Vec<String>, // Defect C3
    pub affected_downstream_packages: Vec<String>,
    pub regression_risk_score: f64,
}

/// D2 x D5 x C3 Triplet: Package-Upgrade Legacy Entrypoint Bypass Candidate.
/// Identifies old package entrypoints (C3) without version_check() (D2) accessing desynced shared objects (D5).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct D2D5C3UpgradeBypassCandidate {
    pub old_package: String,
    pub new_package: String,
    pub legacy_entrypoint: String,
    pub desynced_shared_object: String,
    pub missing_version_check: bool,
    pub priority_boost: f64,
}

#[cfg(test)]
mod dual_graph_crates_wiring_tests {
    use super::*;

    #[test]
    fn test_graph_model_projection_and_movy_adapter_graph_integration() {
        let mut dg = DualGraphState::new();
        let call_graph_json = r#"{
            "functions": [
                "0x1eab::pool::swap",
                "0x1eab::flash::borrow",
                "0x1eab::oracle::get_price"
            ],
            "calls": [
                ["0x1eab::pool::swap", "0x1eab::flash::borrow"],
                ["0x1eab::flash::borrow", "0x1eab::oracle::get_price"]
            ]
        }"#;
        let ingested_cg = dg.ingest_movy_adapter_graph(call_graph_json, 341_905_794, "0x1eab");
        assert_eq!(ingested_cg, 5);

        let type_graph_json = r#"{
            "types": ["0x1eab::pool::Pool", "0x1eab::pool::FlashReceipt"],
            "dependencies": [["0x1eab::pool::Pool", "0x1eab::pool::FlashReceipt"]]
        }"#;
        let ingested_tg = dg.ingest_movy_adapter_graph(type_graph_json, 341_905_794, "0x1eab");
        assert_eq!(ingested_tg, 3);
        assert!(dg
            .protocol_edges
            .iter()
            .any(|e| e.relation == "CONSUMES_HOT_POTATO"));
        assert!(dg
            .protocol_edges
            .iter()
            .any(|e| e.relation == "CROSS_PROTOCOL_FLASH_FLOW"));

        let prov = dg
            .build_provenance_metadata("0x1eab::pool::swap", "v0.0.4-sovereign")
            .expect("provenance metadata must exist");
        assert_eq!(prov.package_digest, "0x1eab");
        assert_eq!(
            prov.assertion_status,
            shadow_graph_model::AssertionStatus::Extracted
        );
        assert_eq!(
            dg.protocol_nodes["0x1eab::pool::swap"].to_graph_plane(),
            shadow_graph_model::GraphPlane::ProtocolGraph
        );

        let proj = dg.project_to_bit_vector();
        assert_eq!(proj.node_count, 5);
        assert_eq!(proj.edge_count, 3);
        assert!(dg.has_bit_vector_reachability("0x1eab::pool::swap", "0x1eab::oracle::get_price"));
        assert!(!dg.has_bit_vector_reachability("0x1eab::pool::swap", "0x1eab::pool::FlashReceipt"));

        let (_ids, csr) = dg.to_csr_adjacency_matrix();
        assert_eq!(csr.nrows, 5);
        assert_eq!(csr.indices.len(), 3);
        let scores = dg.compute_csr_influence_scores(0.85, 3);
        assert_eq!(scores.len(), 5);

        let hyperedges = dg.build_temporal_hyperedges(
            &[AutoComboCandidate {
                producer_id: "0x1eab::pool::swap".to_string(),
                propagator_id: "0x1eab::flash::borrow".to_string(),
                monetizer_id: "0x1eab::oracle::get_price".to_string(),
                seed_evidence: vec!["ev1".to_string()],
                priority_hint: 0.9,
            }],
            341_905_794,
            1_795_140_000,
        );
        assert_eq!(hyperedges.len(), 1);
        assert_eq!(hyperedges[0].incident_nodes.len(), 3);
        assert_eq!(hyperedges[0].bitemporal.valid_from_cp, 341_905_794);
    }
}
