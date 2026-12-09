use std::{
    collections::{BTreeMap, BTreeSet},
    sync::{Arc, Mutex, MutexGuard},
};

use sui_types::base_types::{MoveObjectType, ObjectID};

use crate::database::cache::CachedSnapshot;

// CheatBackend is a global backend that a Move VM globally holds
pub struct CheatBackendInner {
    pub storage: CachedSnapshot,
    pub tys: BTreeMap<MoveObjectType, BTreeSet<ObjectID>>,
    pub latest_objects_by_types: BTreeMap<MoveObjectType, ObjectID>,
    pub taken: BTreeSet<ObjectID>,
}

impl CheatBackendInner {
    pub fn new(storage: CachedSnapshot) -> Self {
        let mut tys: BTreeMap<MoveObjectType, BTreeSet<ObjectID>> = BTreeMap::new();

        for (id, mp) in storage.objects.iter() {
            for (_, obj) in mp.iter() {
                if let Some(obj) = obj
                    && let Some(ty) = obj.type_()
                {
                    tys.entry(ty.clone()).or_default().insert(*id);
                }
            }
        }
        Self {
            storage,
            tys,
            latest_objects_by_types: BTreeMap::new(),
            taken: BTreeSet::new(),
        }
    }

    // Must be called before every ptb execution
    pub fn reset(&mut self) {}
}

// Thread-safe wrapper of CheatBackendInner to satisfy the contract of Sui natives
#[derive(Clone)]
pub struct CheatBackend {
    inner: Arc<Mutex<CheatBackendInner>>,
}

impl CheatBackend {
    pub fn new(storage: CachedSnapshot) -> Self {
        Self {
            inner: Arc::new(Mutex::new(CheatBackendInner::new(storage))),
        }
    }

    pub fn inner(&self) -> MutexGuard<'_, CheatBackendInner> {
        self.inner
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    pub fn inner_mut(&self) -> MutexGuard<'_, CheatBackendInner> {
        self.inner()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cheat_backend_is_send_sync_and_mutates_safely() {
        let backend = CheatBackend::new(CachedSnapshot::default());
        let cloned = backend.clone();
        let handle = std::thread::spawn(move || {
            let mut guard = cloned.inner_mut();
            guard.taken.insert(ObjectID::ZERO);
        });
        handle.join().expect("thread join");
        assert!(backend.inner().taken.contains(&ObjectID::ZERO));
    }
}
