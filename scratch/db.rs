use std::collections::{BTreeSet, HashMap};
use std::path::Path;

use belobog_types::error::BelobogError;
use color_eyre::eyre::eyre;
use mdbx_derive::mdbx::{
    Environment, EnvironmentFlags, Geometry, Mode, PageSize, SyncMode, TransactionAny,
    TransactionKind, WriteFlags,
};
use mdbx_derive::{HasMDBXEnvironment, MDBXDatabase, MDBXTable};
use sui_sdk::types::{
    base_types::{MoveObjectType, ObjectID, SequenceNumber, SuiAddress},
    effects::TransactionEffects,
    error::SuiError,
    inner_temporary_store::InnerTemporaryStore,
    object::Object,
    storage::{BackingPackageStore, ChildObjectResolver, ObjectStore, PackageObject, ParentSync},
};
use sui_types::full_checkpoint_content::CheckpointData;

use crate::{
    ObjectStoreCommit, ObjectStoreExt, ObjectTypesStore,
    schema::{
        ObjectIDKey, ObjectTable, ObjectTableValue, ObjectTypeDatabaseMetadata,
        ObjectTypeIndexedDatabase, ObjectTypeKey, ObjectTypeTable,
    },
};

#[derive(Default, Debug, Clone)]
pub struct MemoryDatabase {
    pub objects: HashMap<ObjectID, Object>,
}

impl MemoryDatabase {
    pub fn commit_object(&mut self, object: Object) {
        self.objects.insert(object.id(), object);
    }

    pub fn commit_checkpoint(&mut self, ckpt: CheckpointData) -> Result<(), BelobogError> {
        for tx in ckpt.transactions {
            for obj in tx.output_objects {
                self.commit_object(obj);
            }
        }
        Ok(())
    }
}

#[derive(Clone, Debug)]
pub struct ObjectForkDatabase {
    pub db: ObjectTypeIndexedDatabase,
}

impl ObjectForkDatabase {
    pub async fn new<P: AsRef<Path>>(path: P, ro: bool) -> Result<Self, BelobogError> {
        let mut defaults = Environment::builder();
        defaults
            .set_flags(EnvironmentFlags {
                mode: if ro {
                    Mode::ReadOnly
                } else {
                    Mode::ReadWrite {
                        sync_mode: SyncMode::default(),
                    }
                },
                ..Default::default()
            })
            .set_geometry(Geometry {
                size: Some(0usize..1024 * 1024 * 1024 * 128),
                growth_step: Some(64 * 1024 * 1024),
                shrink_threshold: None,
                page_size: Some(PageSize::Set(16384)),
            })
            .set_max_dbs(256)
            .set_max_readers(256);

        let path_str = path.as_ref().to_str().ok_or_else(|| eyre!("invalid path"))?;
        let db = if ro {
            ObjectTypeIndexedDatabase::open_tables_with_defaults(path_str, defaults)
                .await
                .map_err(|e| eyre!("failed to open mdbx: {e:?}"))?
        } else {
            ObjectTypeIndexedDatabase::open_create_tables_with_defaults(path_str, defaults)
                .await
                .map_err(|e| eyre!("failed to open/create mdbx: {e:?}"))?
        };

        Ok(Self { db })
    }

    pub async fn unsafe_import_memory_db(
        &self,
        tx: &TransactionAny<mdbx_derive::mdbx::RW>,
        memdb: MemoryDatabase,
    ) -> Result<(), BelobogError> {
        for (id, object) in memdb.objects {
            let key = ObjectIDKey::from(id);
            let val = ObjectTableValue::from(object.clone());
            ObjectTable::put_item_tx(
                tx,
                Some(self.db.dbis.object_table),
                &key,
                &val,
                WriteFlags::default(),
            )
            .await?;

            if let Some(ty) = object.type_() {
                let ty_bytes = bcs::to_bytes(ty).map_err(|e| eyre!("bcs: {e:?}"))?;
                let ty_key = ObjectTypeKey::from(ty_bytes.as_slice());
                let _ = ObjectTypeTable::put_item_tx(
                    tx,
                    Some(self.db.dbis.object_type_table),
                    &ty_key,
                    &key,
                    WriteFlags::default(),
                )
                .await;
            }
        }
        Ok(())
    }

    pub async fn commit_memory_db(&self, memdb: MemoryDatabase) -> Result<(), BelobogError> {
        let tx = self
            .db
            .env
            .begin_rw_txn()
            .await
            .map_err(|e| eyre!("txn error: {e:?}"))?;
        self.unsafe_import_memory_db(&tx, memdb).await?;
        tx.commit().await.map_err(|e| eyre!("commit error: {e:?}"))?;
        Ok(())
    }

    pub async fn get_object_by_id<K: TransactionKind>(
        &self,
        tx: &TransactionAny<K>,
        object_id: ObjectID,
    ) -> Result<Option<Object>, BelobogError> {
        let key = ObjectIDKey::from(object_id);
        let out = ObjectTable::get_item_tx(tx, Some(self.db.dbis.object_table), &key).await?;
        Ok(out.and_then(|t| t.into_object()))
    }

    fn get_object_by_id_sync(&self, object_id: ObjectID) -> Result<Option<Object>, BelobogError> {
        tokio::task::block_in_place(|| {
            tokio::runtime::Handle::current().block_on(async {
                let tx = self.db.env.begin_ro_txn().await?;
                self.get_object_by_id(&tx, object_id).await
            })
        })
    }
}

impl ObjectStore for ObjectForkDatabase {
    fn get_object(&self, object_id: &ObjectID) -> Option<Object> {
        match self.get_object_by_id_sync(*object_id) {
            Ok(v) => v,
            Err(_) => None,
        }
    }

    fn get_object_by_key(
        &self,
        object_id: &ObjectID,
        _version: sui_sdk::types::base_types::VersionNumber,
    ) -> Option<Object> {
        self.get_object(object_id)
    }
}

impl BackingPackageStore for ObjectForkDatabase {
    fn get_package_object(
        &self,
        package_id: &ObjectID,
    ) -> sui_sdk::types::error::SuiResult<Option<PackageObject>> {
        let obj = self
            .get_object_by_id_sync(*package_id)
            .map_err(|e| SuiError::Storage(e.to_string()))?;
        Ok(obj.map(PackageObject::new))
    }
}

impl ParentSync for ObjectForkDatabase {
    fn get_latest_parent_entry_ref_deprecated(
        &self,
        object_id: ObjectID,
    ) -> Option<sui_sdk::types::base_types::ObjectRef> {
        let obj = self.get_object(&object_id)?;
        Some(obj.compute_object_reference())
    }
}

impl ChildObjectResolver for ObjectForkDatabase {
    fn get_object_received_at_version(
        &self,
        _owner: &ObjectID,
        receiving_object_id: &ObjectID,
        _receive_object_at_version: SequenceNumber,
        _epoch_id: sui_sdk::types::committee::EpochId,
    ) -> sui_sdk::types::error::SuiResult<Option<Object>> {
        Ok(self.get_object(receiving_object_id))
    }

    fn read_child_object(
        &self,
        _parent: &ObjectID,
        child: &ObjectID,
        _child_version_upper_bound: SequenceNumber,
    ) -> sui_sdk::types::error::SuiResult<Option<Object>> {
        Ok(self.get_object(child))
    }
}

impl ObjectStoreExt for ObjectForkDatabase {
    fn get_object_at_checkpoint(
        &self,
        object_id: ObjectID,
        _checkpoint: u64,
    ) -> Result<Option<Object>, BelobogError> {
        Ok(self.get_object(&object_id))
    }
}

impl ObjectTypesStore for ObjectForkDatabase {
    fn get_objects_by_ty_anyone(&self, _ty: &MoveObjectType) -> Vec<(ObjectID, u64)> {
        vec![]
    }

    fn get_objects_by_ty(&self, _ty: &MoveObjectType, _owner: SuiAddress) -> Vec<(ObjectID, u64)> {
        vec![]
    }

    fn get_mutable_objects_by_ty(
        &self,
        _ty: &MoveObjectType,
        _owner: SuiAddress,
    ) -> Vec<(ObjectID, u64)> {
        vec![]
    }

    fn get_owned_objects_by_ty(
        &self,
        _ty: &MoveObjectType,
        _owner: SuiAddress,
    ) -> Vec<(ObjectID, u64)> {
        vec![]
    }

    fn tys(&self) -> Vec<MoveObjectType> {
        vec![]
    }

    fn ty_cache(&self) -> HashMap<MoveObjectType, BTreeSet<(ObjectID, u64)>> {
        HashMap::new()
    }
}

impl ObjectStoreCommit for ObjectForkDatabase {
    fn commit_single_object(&self, object: Object) {
        let id = object.id();
        tokio::task::block_in_place(|| {
            tokio::runtime::Handle::current().block_on(async {
                if let Ok(tx) = self.db.env.begin_rw_txn().await {
                    let key = ObjectIDKey::from(id);
                    let val = ObjectTableValue::from(object);
                    let _ = ObjectTable::put_item_tx(
                        &tx,
                        Some(self.db.dbis.object_table),
                        &key,
                        &val,
                        WriteFlags::default(),
                    )
                    .await;
                    let _ = tx.commit().await;
                }
            })
        });
    }

    fn commit_store(&self, store: InnerTemporaryStore, _effects: &TransactionEffects) {
        for (_, object) in store.written {
            self.commit_single_object(object);
        }
    }
}

