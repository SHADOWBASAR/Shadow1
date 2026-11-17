//! Domain Curator Agent Module: Groups 1-3 Ingestion & SHA-256(normalized_url::normalized_title) Deduplication.
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{HashMap, HashSet};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum DomainKnowledgeGroup {
    Group1TaxonomyAndCaseCards,
    Group2PropertySpecTemplates,
    Group3GroundTruthCalibrationPairs,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct CuratedDomainFinding {
    pub dedup_hash: String,
    pub group: DomainKnowledgeGroup,
    pub pattern_code: String,
    pub title: String,
    pub source_refs: Vec<String>,
}

impl CuratedDomainFinding {
    pub fn compute_dedup_hash(
        group: DomainKnowledgeGroup,
        pattern_code: &str,
        title: &str,
        primary_source: &str,
    ) -> String {
        let group_tag = match group {
            DomainKnowledgeGroup::Group1TaxonomyAndCaseCards => "G1",
            DomainKnowledgeGroup::Group2PropertySpecTemplates => "G2",
            DomainKnowledgeGroup::Group3GroundTruthCalibrationPairs => "G3",
        };
        let normalized_title = title.trim().to_lowercase();
        let normalized_url = primary_source.trim().to_lowercase();
        let payload = format!("{}:{}:{}:{}", group_tag, pattern_code.trim(), normalized_url, normalized_title);
        
        let mut hasher = Sha256::new();
        hasher.update(payload.as_bytes());
        format!("{:x}", hasher.finalize())
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum IngestionError {
    DuplicateFinding(String),
    EmptyTitleOrPattern,
}

impl std::fmt::Display for IngestionError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::DuplicateFinding(hash) => write!(f, "Duplicate finding already indexed with hash: {hash}"),
            Self::EmptyTitleOrPattern => write!(f, "Finding title and pattern code must not be empty"),
        }
    }
}

impl std::error::Error for IngestionError {}

#[derive(Debug, Default, Clone)]
pub struct DomainCuratorRegistry {
    findings: Vec<CuratedDomainFinding>,
    seen_hashes: HashSet<String>,
    package_digests: HashMap<String, String>,
}

impl DomainCuratorRegistry {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn ingest_finding(
        &mut self,
        group: DomainKnowledgeGroup,
        pattern_code: impl Into<String>,
        title: impl Into<String>,
        source_refs: Vec<String>,
    ) -> Result<CuratedDomainFinding, IngestionError> {
        let pattern_code = pattern_code.into();
        let title = title.into();

        if pattern_code.trim().is_empty() || title.trim().is_empty() {
            return Err(IngestionError::EmptyTitleOrPattern);
        }

        let primary_source = source_refs.first().map(|s| s.as_str()).unwrap_or("unknown_source");
        let dedup_hash = CuratedDomainFinding::compute_dedup_hash(group, &pattern_code, &title, primary_source);

        if self.seen_hashes.contains(&dedup_hash) {
            return Err(IngestionError::DuplicateFinding(dedup_hash));
        }

        self.seen_hashes.insert(dedup_hash.clone());
        let finding = CuratedDomainFinding {
            dedup_hash,
            group,
            pattern_code,
            title,
            source_refs,
        };
        self.findings.push(finding.clone());

        Ok(finding)
    }

    pub fn register_package_digest(&mut self, package_id: &str, bytecode_sha256: &str) {
        self.package_digests.insert(package_id.to_string(), bytecode_sha256.to_string());
    }

    pub fn get_package_digest(&self, package_id: &str) -> Option<&str> {
        self.package_digests.get(package_id).map(|s| s.as_str())
    }

    pub fn query_by_group(&self, group: DomainKnowledgeGroup) -> Vec<&CuratedDomainFinding> {
        self.findings.iter().filter(|f| f.group == group).collect()
    }

    pub fn query_by_pattern(&self, pattern_code: &str) -> Option<&CuratedDomainFinding> {
        self.findings.iter().find(|f| f.pattern_code == pattern_code)
    }

    pub fn len(&self) -> usize {
        self.findings.len()
    }

    pub fn is_empty(&self) -> bool {
        self.findings.is_empty()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_ingestion_and_sha256_deduplication() {
        let mut registry = DomainCuratorRegistry::new();

        let finding = registry.ingest_finding(
            DomainKnowledgeGroup::Group1TaxonomyAndCaseCards,
            "DOM-001",
            "Flash Loan Hot Potato Missing Destruction Check",
            vec!["https://github.com/solodit/reports/123".into()],
        ).expect("ingestion should succeed");

        assert_eq!(finding.pattern_code, "DOM-001");
        assert_eq!(finding.dedup_hash.len(), 64);

        // Attempting duplicate ingestion must fail with DuplicateFinding
        let err = registry.ingest_finding(
            DomainKnowledgeGroup::Group1TaxonomyAndCaseCards,
            "DOM-001",
            "Flash Loan Hot Potato Missing Destruction Check",
            vec!["https://github.com/solodit/reports/123".into()],
        );

        match err {
            Err(IngestionError::DuplicateFinding(hash)) => assert_eq!(hash, finding.dedup_hash),
            _ => panic!("Expected DuplicateFinding error"),
        }

        assert_eq!(registry.len(), 1);
    }

    #[test]
    fn test_package_digest_tracking_and_group_filtering() {
        let mut registry = DomainCuratorRegistry::new();

        registry.register_package_digest("0x2", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(registry.get_package_digest("0x2"), Some("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"));
        assert_eq!(registry.get_package_digest("0x999"), None);

        registry.ingest_finding(
            DomainKnowledgeGroup::Group2PropertySpecTemplates,
            "CAP-01",
            "Missing Capability Authorization Gate",
            vec!["spec://movescanner/templates/cap01".into()],
        ).unwrap();

        registry.ingest_finding(
            DomainKnowledgeGroup::Group3GroundTruthCalibrationPairs,
            "CALIB-01",
            "Cetus Liquidity Pool Rounding Fuzz Pair",
            vec!["https://cetus.zone/audit/ground_truth".into()],
        ).unwrap();

        let g2_findings = registry.query_by_group(DomainKnowledgeGroup::Group2PropertySpecTemplates);
        assert_eq!(g2_findings.len(), 1);
        assert_eq!(g2_findings[0].pattern_code, "CAP-01");

        let g3_findings = registry.query_by_group(DomainKnowledgeGroup::Group3GroundTruthCalibrationPairs);
        assert_eq!(g3_findings.len(), 1);
        assert_eq!(g3_findings[0].pattern_code, "CALIB-01");

        assert!(registry.query_by_pattern("CAP-01").is_some());
        assert!(registry.query_by_pattern("NONEXISTENT").is_none());
    }
}
