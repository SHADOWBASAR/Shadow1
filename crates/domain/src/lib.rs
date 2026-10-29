//! Core Sui Domain Model: Addresses, ObjectRefs, Move Abilities, 6 Touch Channels & 30 Defect Classes.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum MoveAbility {
    Key,
    Store,
    Copy,
    Drop,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum TouchChannel {
    Betrag,
    Zeit,
    Position,
    Objekt,
    Berechtigung,
    Nachricht,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum CausalRole {
    Producer,
    Propagator,
    Monetizer,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ObjectRef {
    pub object_id: String,
    pub version: u64,
    pub digest: String,
    pub is_shared: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DefectClassDescriptor {
    pub code: String,
    pub title: String,
    pub primary_channel: TouchChannel,
    pub role: CausalRole,
}
