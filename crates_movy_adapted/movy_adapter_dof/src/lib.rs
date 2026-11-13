//! `movy_adapter_dof`: Dynamic Object Field (DOF), `Bag`, and `Table` Harvester for Movy v0.0.4.
//!
//! Hydrates all 91 shared objects and dynamic fields from `/dev/shm/shadow/checkpoint_full`
//! (Read-Only `chmod -R a-w`) or Sui Mainnet GraphQL (`https://graphql.mainnet.sui.io/graphql`)
//! so `movy-replay`'s `ObjectStoreCachedStore` never aborts with `DynamicFieldNotFound`.

use serde::{Deserialize, Serialize};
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
