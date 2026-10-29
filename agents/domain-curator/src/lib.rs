//! Domain Curator Agent Module: Groups 1-3 Ingestion & SHA-256(normalized_url::normalized_title) Deduplication.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum DomainKnowledgeGroup {
    Group1TaxonomyAndCaseCards,
    Group2PropertySpecTemplates,
    Group3GroundTruthCalibrationPairs,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CuratedDomainFinding {
    pub dedup_hash: String,
    pub group: DomainKnowledgeGroup,
    pub pattern_code: String,
    pub title: String,
    pub source_refs: Vec<String>,
}
