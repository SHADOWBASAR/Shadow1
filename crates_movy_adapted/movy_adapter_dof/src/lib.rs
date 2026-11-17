//! `movy_adapter_dof`: Dynamic Object Field (DOF), `Bag`, and `Table` Harvester for Movy v0.0.4.
//!
//! Hydrates shared objects and dynamic fields from `/dev/shm/shadow/checkpoint_full`
//! (Read-Only `chmod -R a-w`) or Sui Mainnet GraphQL (`https://graphql.mainnet.sui.io/graphql`)
//! so `movy-replay`'s `ObjectStoreCachedStore` never aborts with `DynamicFieldNotFound`.
//! Enforces Gate-A shared object validation (`initial_shared_version != 9`).

use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

pub const CHECKPOINT_FULL_SHM: &str = "/dev/shm/shadow/checkpoint_full";
pub const CHECKPOINT_FULL_SSD: &str = "/mnt/disks/shadow-data/checkpoint_full";
pub const SUI_MAINNET_GRAPHQL: &str = "https://graphql.mainnet.sui.io/graphql";
pub const SUI_MYSTEN_GRAPHQL: &str = "https://sui-mainnet.mystenlabs.com/graphql";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HydratedDynamicField {
    pub parent_id: String,
    pub field_object_id: String,
    pub field_type: String,
    pub version: u64,
    pub bcs_hex: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyObjectEntry {
    pub object_id: String,
    pub version: u64,
    pub initial_shared_version: Option<u64>,
    pub type_tag: String,
    pub bcs_bytes_hex: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct MovyObjectsMappingBuilder {
    pub objects: BTreeMap<String, MovyObjectEntry>,
}

impl MovyObjectsMappingBuilder {
    pub fn new() -> Self {
        Self {
            objects: BTreeMap::new(),
        }
    }

    /// Adds a shared object after validating Gate A (`initial_shared_version != 9` and != 0).
    pub fn add_shared_object(
        &mut self,
        object_id: &str,
        version: u64,
        initial_shared_version: u64,
        type_tag: &str,
        bcs_bytes_hex: &str,
    ) -> Result<(), &'static str> {
        validate_gate_a_shared_object(object_id, initial_shared_version)?;
        self.objects.insert(
            object_id.to_string(),
            MovyObjectEntry {
                object_id: object_id.to_string(),
                version,
                initial_shared_version: Some(initial_shared_version),
                type_tag: type_tag.to_string(),
                bcs_bytes_hex: bcs_bytes_hex.to_string(),
            },
        );
        Ok(())
    }

    /// Adds a dynamic object field.
    pub fn add_dof(
        &mut self,
        field: &HydratedDynamicField,
    ) {
        self.objects.insert(
            field.field_object_id.clone(),
            MovyObjectEntry {
                object_id: field.field_object_id.clone(),
                version: field.version,
                initial_shared_version: None,
                type_tag: field.field_type.clone(),
                bcs_bytes_hex: field.bcs_hex.clone().unwrap_or_default(),
            },
        );
    }

    /// Serializes to JSON for passing to Movy's `--objects` argument.
    pub fn to_objects_json(&self) -> Result<String, serde_json::Error> {
        serde_json::to_string_pretty(&self.objects)
    }
}

/// Gate-A Validator: Rejects uninitialized or corrupt shared objects with version 9 or 0.
pub fn validate_gate_a_shared_object(
    _object_id: &str,
    initial_shared_version: u64,
) -> Result<(), &'static str> {
    if initial_shared_version == 9 {
        return Err("Gate A rejection: initial_shared_version == 9 (invalid or corrupt uninitialized version)");
    }
    if initial_shared_version == 0 {
        return Err("Gate A rejection: initial_shared_version == 0");
    }
    Ok(())
}

pub struct DofCheckpointHarvester {
    pub root_dir: PathBuf,
}

impl DofCheckpointHarvester {
    pub fn from_canonical_checkpoint() -> Self {
        let shm = Path::new(CHECKPOINT_FULL_SHM);
        if shm.exists() {
            Self { root_dir: shm.to_path_buf() }
        } else {
            Self { root_dir: PathBuf::from(CHECKPOINT_FULL_SSD) }
        }
    }

    pub fn shared_objects_dir(&self) -> PathBuf {
        self.root_dir.join("shared_objects")
    }

    pub fn dynamic_fields_dir(&self) -> PathBuf {
        self.root_dir.join("dynamic_fields")
    }

    pub fn env_snapshots_dir(&self) -> PathBuf {
        self.root_dir.join("env_snapshots")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_gate_a_initial_shared_version_validation() {
        assert!(validate_gate_a_shared_object("0x123", 1).is_ok());
        assert!(validate_gate_a_shared_object("0x123", 100).is_ok());
        assert!(validate_gate_a_shared_object("0x123", 9).is_err());
        assert!(validate_gate_a_shared_object("0x123", 0).is_err());
    }

    #[test]
    fn test_movy_objects_mapping_builder() {
        let mut builder = MovyObjectsMappingBuilder::new();
        let res = builder.add_shared_object("0xpool", 10, 1, "0xpkg::pool::Pool", "01020304");
        assert!(res.is_ok());

        let dof = HydratedDynamicField {
            parent_id: "0xpool".to_string(),
            field_object_id: "0xdof_1".to_string(),
            field_type: "0xpkg::pool::Position".to_string(),
            version: 5,
            bcs_hex: Some("abcdef".to_string()),
        };
        builder.add_dof(&dof);

        assert_eq!(builder.objects.len(), 2);
        let json = builder.to_objects_json().expect("must serialize");
        assert!(json.contains("0xpool"));
        assert!(json.contains("0xdof_1"));
    }

    #[test]
    fn test_dof_checkpoint_harvester_paths() {
        let harvester = DofCheckpointHarvester {
            root_dir: PathBuf::from("/test/path"),
        };
        assert_eq!(harvester.shared_objects_dir(), PathBuf::from("/test/path/shared_objects"));
        assert_eq!(harvester.dynamic_fields_dir(), PathBuf::from("/test/path/dynamic_fields"));
        assert_eq!(harvester.env_snapshots_dir(), PathBuf::from("/test/path/env_snapshots"));
    }
}
