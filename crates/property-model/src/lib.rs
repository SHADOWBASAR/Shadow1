//! Canonical PropertySpec Intermediate Representation & CompilerStatus (No-Silent-Drop Guarantee).
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum CompilerStatus {
    Supported,
    PartiallySupported,
    RequiresAssumptions,
    Unexpressible,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum TransitionScope {
    SingleCall,
    TransactionBlock,
    StateTransitionSequence,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PropertySpecModel {
    pub property_id: String,
    pub intent: String,
    pub target_versions: Vec<String>,
    pub state_bindings: BTreeMap<String, String>,
    pub preconditions: Vec<String>,
    pub transition_scope: TransitionScope,
    pub observation: String,
    pub source_refs: Vec<String>,
    pub assumptions: Vec<String>,
    pub backend_support: BTreeMap<String, CompilerStatus>,
}
