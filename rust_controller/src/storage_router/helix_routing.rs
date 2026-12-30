//! PKG-165 T1 closure of R2 finding #11: Helix storage routing delegated to
//! the `storage_router` module boundary.
//!
//! Historically the append/decide/merge Helix storage-routing helpers lived
//! inline in the orchestrator binary (`rust_controller/src/main.rs`), which
//! the PKG-163 final R2 review flagged as a module-boundary guideline blocker
//! (`docs/reports/2026-12-30-pkg163-final-r2-review.json`, finding #11:
//! "Storage-routing logic is still not delegated to storage_router").
//! The routing semantics are unchanged; only the module home moved, so the
//! orchestrator now consumes storage routing exactly like every other
//! storage decision: through `storage_router`.

use serde::{Deserialize, Serialize};

/// PKG-163 REVIEW FIX (routing receipts): appends one Helix storage-routing
/// receipt line to `<telemetry_dir>/helix_storage_routing.jsonl`. Every failure
/// (serialization, directory creation, open, append) is returned as a `String`
/// error so the daemon reports a failed routing receipt instead of silently
/// dropping it.
pub fn append_helix_storage_routing_receipt(
    telemetry_dir: &std::path::Path,
    record: &serde_json::Value,
) -> Result<(), String> {
    use std::io::Write;
    let raw = serde_json::to_string(record)
        .map_err(|error| format!("serialize helix routing receipt: {}", error))?;
    let route_path = telemetry_dir.join("helix_storage_routing.jsonl");
    let parent = route_path
        .parent()
        .unwrap_or_else(|| std::path::Path::new("."));
    std::fs::create_dir_all(parent).map_err(|error| {
        format!(
            "create helix routing receipt dir {}: {}",
            parent.display(),
            error
        )
    })?;
    let mut file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&route_path)
        .map_err(|error| {
            format!(
                "open helix routing receipt {}: {}",
                route_path.display(),
                error
            )
        })?;
    writeln!(file, "{}", raw).map_err(|error| {
        format!(
            "append helix routing receipt {}: {}",
            route_path.display(),
            error
        )
    })?;
    Ok(())
}

pub const HELIX_NOVELTY_ARCHIVE_THRESHOLD: f64 = 0.25;

/// Additional storage routing after the mandatory verified-finding writeback.
/// Novel candidates enter the MAP-Elites archive; duplicates stay available as
/// primary evidence and receive a dedup-review receipt instead of an archive boost.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum HelixStorageRoute {
    MapElitesNoveltyArchive,
    HelixDedupReview,
    PrimaryEvidenceOnly,
}

impl HelixStorageRoute {
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::MapElitesNoveltyArchive => "MAP_ELITES_NOVELTY_ARCHIVE",
            Self::HelixDedupReview => "HELIX_DEDUP_REVIEW",
            Self::PrimaryEvidenceOnly => "PRIMARY_EVIDENCE_ONLY",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct HelixStorageRoutingDecision {
    pub source_job_id: String,
    pub route: HelixStorageRoute,
    pub s_novel: f64,
    pub max_similarity: f64,
    pub cluster_dedup_score: f64,
    pub top_node_ids: Vec<String>,
}

impl HelixStorageRoutingDecision {
    pub const fn permits_map_elites_archive(&self) -> bool {
        matches!(self.route, HelixStorageRoute::MapElitesNoveltyArchive)
    }
}

/// Consumes the actual read-only Helix query summary. S_novel is the remaining
/// distance from the stronger of structural similarity and cluster dedup; it is
/// used only for archive routing, never as a reward, bandit pull or Leontief prior.
/// Missing, malformed or non-finite measurements receive zero novelty credit.
pub fn decide_helix_storage_routing(
    summary: &super::HelixQuerySummary,
    source_job_id: &str,
) -> HelixStorageRoutingDecision {
    let measurements_valid = summary.status.eq_ignore_ascii_case("OK")
        && summary.max_similarity.is_finite()
        && summary.cluster_dedup_score.is_finite()
        && (0.0..=1.0).contains(&summary.max_similarity)
        && (0.0..=1.0).contains(&summary.cluster_dedup_score);
    if !measurements_valid {
        return HelixStorageRoutingDecision {
            source_job_id: source_job_id.to_string(),
            route: HelixStorageRoute::PrimaryEvidenceOnly,
            s_novel: 0.0,
            max_similarity: 0.0,
            cluster_dedup_score: 0.0,
            top_node_ids: Vec::new(),
        };
    }
    let max_similarity = summary.max_similarity.clamp(0.0, 1.0);
    let cluster_dedup_score = summary.cluster_dedup_score.clamp(0.0, 1.0);
    let s_novel = (1.0 - max_similarity.max(cluster_dedup_score)).clamp(0.0, 1.0);
    let route = if s_novel >= HELIX_NOVELTY_ARCHIVE_THRESHOLD {
        HelixStorageRoute::MapElitesNoveltyArchive
    } else {
        HelixStorageRoute::HelixDedupReview
    };
    HelixStorageRoutingDecision {
        source_job_id: source_job_id.to_string(),
        route,
        s_novel,
        max_similarity,
        cluster_dedup_score,
        top_node_ids: summary.top_node_ids.clone(),
    }
}

/// Multiple verified candidates share one execution trace. A real Helix reading
/// supersedes an unavailable reading; otherwise the most novel real candidate
/// determines whether this trace earns an archive insertion.
pub fn merge_helix_storage_routing(
    current: &mut Option<HelixStorageRoutingDecision>,
    candidate: HelixStorageRoutingDecision,
) {
    let replace = match current.as_ref() {
        None => true,
        Some(existing)
            if existing.route == HelixStorageRoute::PrimaryEvidenceOnly
                && candidate.route != HelixStorageRoute::PrimaryEvidenceOnly =>
        {
            true
        }
        Some(existing)
            if existing.route != HelixStorageRoute::PrimaryEvidenceOnly
                && candidate.route == HelixStorageRoute::PrimaryEvidenceOnly =>
        {
            false
        }
        Some(existing) => candidate.s_novel > existing.s_novel,
    };
    if replace {
        *current = Some(candidate);
    }
}
