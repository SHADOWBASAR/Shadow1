//! Immutable Execution Evidence Lake, Zero-Copy `/dev/shm/shadow/checkpoint_full` Descriptors & NormalizedExecutionResult Schema.
use serde::{Deserialize, Serialize};

pub const CHECKPOINT_FULL_SHM_ROOT: &str = "/dev/shm/shadow/checkpoint_full";
pub const CHECKPOINT_FULL_SSD_ROOT: &str = "/mnt/disks/shadow-data/checkpoint_full";
pub const AZURE_CHECKPOINT_REF_ROOT: &str = "/srv/shadow/ref/checkpoint_full";

/// TGMS Two-Witness & Patched-Negative-Control Trust Boundary Descriptor (`Gate A-D`).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TgmsTrustBoundaryDescriptor {
    pub finding_id: String,
    pub witness_families_mask: u32,
    pub patched_control_passed: bool,
    pub bayes_confidence: f64,
    pub checkpoint_seq: u64,
}

impl TgmsTrustBoundaryDescriptor {
    pub fn is_e2_qualified(&self) -> bool {
        self.witness_families_mask.count_ones() >= 2
            && self.patched_control_passed
            && self.bayes_confidence.is_finite()
            && self.bayes_confidence >= 0.9346
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub enum ExecutionStatus {
    Completed,
    Timeout { elapsed_seconds: f64 },
    Failed { error_message: String },
    Unsupported { feature: String },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub enum PropertyStatus {
    NoViolationObserved { iterations: u64 },
    ViolationCandidate { counterexample_digest: String },
    ProvedUnderAssumptions { proof_hash: String },
    Disproved { concrete_input: Vec<u8> },
    Inconclusive { reason: String },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ZeroCopyCheckpointDescriptor {
    pub checkpoint_seq: u64,
    pub epoch: u64,
    pub shm_root: String,
    pub read_only_protected: bool,
    pub shared_objects_count: usize,
    pub dynamic_fields_count: usize,
}

impl Default for ZeroCopyCheckpointDescriptor {
    fn default() -> Self {
        Self {
            checkpoint_seq: 341_905_794,
            epoch: 1304,
            shm_root: CHECKPOINT_FULL_SHM_ROOT.to_string(),
            read_only_protected: true,
            shared_objects_count: 91,
            dynamic_fields_count: 118,
        }
    }
}
