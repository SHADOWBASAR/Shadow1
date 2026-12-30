//! PKG-159-P0 contract tests for the real `movy::cheats` scenario natives
//! (external_frameworks/movy/crates/movy-sui/src/cheats/scenario.rs).
//!
//! Bounded, read-only scope: these tests construct synthetic on-chain snapshots
//! and exercise the pure cores plus the native ABI. They do NOT spin up a Move
//! VM session (no NativeContext), do not register the natives in the VM and do
//! not execute any Move code — the natives are still dormant at the Move level
//! until cheats/mod.rs / cheats/ctx.rs / cheats.move are activated (explicitly
//! out of PKG-159-P0's write scope).

use std::collections::BTreeMap;
use std::str::FromStr;

use move_binary_format::errors::PartialVMResult;
use move_core_types::{
    account_address::AccountAddress,
    identifier::Identifier,
    language_storage::StructTag,
    runtime_value::{MoveStructLayout, MoveTypeLayout},
};
use move_vm_runtime::native_functions::NativeContext;
use move_vm_types::{
    loaded_data::runtime_types::Type, natives::function::NativeResult, values::Value,
};
use sui_types::{
    TypeTag,
    base_types::{MoveObjectType, ObjectID, SequenceNumber},
    digests::TransactionDigest,
    object::{MoveObject, Object, Owner},
};

use movy_sui::cheats::backend::{CheatBackend, CheatBackendInner};
use movy_sui::cheats::scenario::{
    self, TakeError, latest_object_from_snapshot, most_recent_shared_id_from_snapshot,
    shared_object_contents_from_snapshot,
};
use movy_sui::database::cache::CachedSnapshot;

/// The exact native ABI demanded by the (still commented) `make_backend_cheat!`
/// registration contract in cheats/mod.rs.
type NativeFn = fn(
    &CheatBackend,
    &mut NativeContext,
    Vec<Type>,
    std::collections::VecDeque<Value>,
) -> PartialVMResult<NativeResult>;

fn oid(n: u8) -> ObjectID {
    ObjectID::from(AccountAddress::from_str(&format!("0x{:064x}", n)).unwrap())
}

fn inner_struct_tag(n: u8) -> StructTag {
    StructTag {
        address: AccountAddress::from_str(&format!("0x{:064x}", n)).unwrap(),
        module: Identifier::new("m").unwrap(),
        name: Identifier::new("T").unwrap(),
        type_params: vec![],
    }
}

/// A shared (or immutable, via `shared = false`) Coin-like on-chain object.
fn snapshot_object(id: ObjectID, tag: StructTag, shared: bool, value: u64) -> Object {
    let move_obj =
        MoveObject::new_coin(TypeTag::Struct(Box::new(tag)), SequenceNumber::from_u64(1), id, value);
    Object::new_move(
        move_obj,
        if shared {
            Owner::Shared {
                initial_shared_version: SequenceNumber::from_u64(1),
            }
        } else {
            Owner::Immutable
        },
        TransactionDigest::genesis_marker(),
    )
}

fn snapshot_of(objects: Vec<Object>) -> CachedSnapshot {
    let mut objects_map: BTreeMap<ObjectID, BTreeMap<u64, Option<Object>>> = BTreeMap::new();
    for obj in objects {
        objects_map
            .entry(ObjectID::from(*obj.id()))
            .or_default()
            .insert(1, Some(obj));
    }
    CachedSnapshot {
        objects: objects_map,
    }
}

/// `0x2::coin::Coin<tag>`, the MoveObjectType produced by `MoveObject::new_coin`.
fn coin_object_type(tag: StructTag) -> MoveObjectType {
    let coin_tag = StructTag {
        address: AccountAddress::TWO,
        module: Identifier::new("coin").unwrap(),
        name: Identifier::new("Coin").unwrap(),
        type_params: vec![tag.into()],
    };
    MoveObjectType::from(coin_tag)
}

/// Trailing u64 of a Coin BCS payload (`UID` + `Balance`): the coin value.
fn coin_value_of(obj: &Object) -> u64 {
    let contents = obj.data.try_as_move().unwrap().contents();
    let len = contents.len();
    let mut word = [0u8; 8];
    word.copy_from_slice(&contents[len - 8..]);
    u64::from_le_bytes(word)
}

#[test]
fn native_abi_matches_the_dormant_registration_contract() {
    // If one of these assignments stops compiling, the native signature drifted
    // from the make_backend_cheat! contract in cheats/mod.rs.
    let _: NativeFn = scenario::share_object_impl;
    let _: NativeFn = scenario::end_transaction;
    let _: NativeFn = scenario::most_recent_id_shared;
    let _: NativeFn = scenario::was_taken_shared;
    let _: NativeFn = scenario::take_by_id;
}

#[test]
fn most_recent_prefers_newest_untaken_shared_object() {
    let tag = inner_struct_tag(0xab);
    let obj_ty = coin_object_type(inner_struct_tag(0xab));
    let id_a = oid(0x11);
    let id_b = oid(0x22);
    let snapshot = snapshot_of(vec![
        snapshot_object(id_a, tag.clone(), true, 7),
        snapshot_object(id_b, tag, true, 9),
    ]);
    let backend = CheatBackendInner::new(snapshot);

    // Newest (largest) id wins while nothing is taken.
    assert_eq!(
        most_recent_shared_id_from_snapshot(&backend, &obj_ty),
        Some(id_b)
    );

    // Taking the newest exposes the next-newest shared object.
    let mut backend = backend;
    backend.taken.insert(id_b);
    assert_eq!(
        most_recent_shared_id_from_snapshot(&backend, &obj_ty),
        Some(id_a)
    );

    // All taken: empty inventory.
    backend.taken.insert(id_a);
    assert_eq!(most_recent_shared_id_from_snapshot(&backend, &obj_ty), None);
}

#[test]
fn most_recent_skips_non_shared_and_unknown_types() {
    let tag = inner_struct_tag(0xcd);
    let obj_ty = coin_object_type(inner_struct_tag(0xcd));
    let other_ty = coin_object_type(inner_struct_tag(0xef));
    let id_a = oid(0x31);
    let id_b = oid(0x32);
    let snapshot = snapshot_of(vec![
        // Shared object of the requested type.
        snapshot_object(id_a, tag.clone(), true, 1),
        // Immutable object of the same type must never be returned.
        snapshot_object(id_b, tag, false, 2),
    ]);
    let backend = CheatBackendInner::new(snapshot);

    assert_eq!(
        most_recent_shared_id_from_snapshot(&backend, &obj_ty),
        Some(id_a)
    );
    // A type absent from the snapshot index yields None (E_EMPTY_INVENTORY path).
    assert_eq!(
        most_recent_shared_id_from_snapshot(&backend, &other_ty),
        None
    );
}

#[test]
fn take_enforces_shared_type_and_taken_contract() {
    let tag = inner_struct_tag(0x9a);
    let obj_ty = coin_object_type(inner_struct_tag(0x9a));
    let shared_id = oid(0x41);
    let immutable_id = oid(0x42);
    let snapshot = snapshot_of(vec![
        snapshot_object(shared_id, tag.clone(), true, 123),
        snapshot_object(immutable_id, tag, false, 456),
    ]);
    let backend = CheatBackendInner::new(snapshot);

    // Happy path: shared object of the matching type is loadable.
    let contents = shared_object_contents_from_snapshot(&backend, &shared_id, &obj_ty);
    assert!(contents.is_ok());
    let bytes = contents.unwrap();
    let expected = latest_object_from_snapshot(&backend.storage, &shared_id)
        .unwrap()
        .data
        .try_as_move()
        .unwrap()
        .contents()
        .to_vec();
    assert_eq!(bytes, expected);

    // Wrong requested type: TypeMismatch.
    let other_ty = coin_object_type(inner_struct_tag(0xbc));
    assert_eq!(
        shared_object_contents_from_snapshot(&backend, &shared_id, &other_ty),
        Err(TakeError::TypeMismatch)
    );

    // Immutable object: NotShared (shared-inventory semantics only).
    assert_eq!(
        shared_object_contents_from_snapshot(&backend, &immutable_id, &obj_ty),
        Err(TakeError::NotShared)
    );

    // Unknown id: NotFound.
    assert_eq!(
        shared_object_contents_from_snapshot(&backend, &oid(0x77), &obj_ty),
        Err(TakeError::NotFound)
    );

    // Once marked taken, the same id fails closed with AlreadyTaken.
    let mut backend = backend;
    backend.taken.insert(shared_id);
    assert_eq!(
        shared_object_contents_from_snapshot(&backend, &shared_id, &obj_ty),
        Err(TakeError::AlreadyTaken)
    );
}

#[test]
fn latest_version_wins_over_tombstones_and_older_versions() {
    let tag = inner_struct_tag(0x55);
    let id = oid(0x51);
    let v1 = snapshot_object(id, tag.clone(), true, 1);
    let v3 = snapshot_object(id, tag, true, 3);
    let mut versions: BTreeMap<u64, Option<Object>> = BTreeMap::new();
    versions.insert(1, Some(v1));
    versions.insert(2, None); // tombstone must be skipped
    versions.insert(3, Some(v3));
    let snapshot = CachedSnapshot {
        objects: BTreeMap::from([(id, versions)]),
    };

    // The newest live version (value 3) is selected, not the tombstone at 2
    // and not the older live version at 1.
    let latest = latest_object_from_snapshot(&snapshot, &id).unwrap();
    assert_eq!(coin_value_of(latest), 3);
    let obj_ty = latest.type_().unwrap().clone();

    // The backend index resolves the same id through the type map.
    let backend = CheatBackendInner::new(snapshot);
    assert_eq!(
        most_recent_shared_id_from_snapshot(&backend, &obj_ty),
        Some(id)
    );
    assert!(shared_object_contents_from_snapshot(&backend, &id, &obj_ty).is_ok());
}

#[test]
fn simple_deserialize_materializes_bytes_exactly_like_take_by_id_will() {
    // take_by_id materializes snapshot BCS contents with the runtime layout of
    // the requested type; prove the deserialization step with a hand layout.
    let layout = MoveTypeLayout::Struct(Box::new(MoveStructLayout(Box::new(vec![
        MoveTypeLayout::U64,
    ]))));
    let ok_bytes: Vec<u8> = 7u64.to_le_bytes().to_vec();
    assert!(Value::simple_deserialize(&ok_bytes, &layout).is_some());
    // Truncated / garbage bytes must fail closed instead of producing a bogus value.
    assert!(Value::simple_deserialize(&[1, 2, 3], &layout).is_none());
}

#[test]
fn cheat_backend_thread_safe_wrapper_still_works_with_real_natives() {
    // The CheatBackend handed to every native by make_backend_cheat! stays
    // Send+Sync and mutates safely (companion of the backend.rs unit test).
    let snapshot = snapshot_of(vec![snapshot_object(
        oid(0x61),
        inner_struct_tag(0x62),
        true,
        5,
    )]);
    let backend = CheatBackend::new(snapshot);
    let cloned = backend.clone();
    let handle = std::thread::spawn(move || {
        cloned.inner_mut().taken.insert(oid(0x61));
    });
    handle.join().expect("thread join");
    assert!(backend.inner().taken.contains(&oid(0x61)));
}

#[test]
fn newest_tombstone_means_deleted_never_revive_older_version() {
    // PKG-160 review fix: when the NEWEST version of an object is a tombstone
    // (deleted/wrapped), the object does NOT exist — an older live version must
    // never be resurrected by latest_object_from_snapshot.
    let tag = inner_struct_tag(0x71);
    let id = oid(0x72);
    let v1 = snapshot_object(id, tag.clone(), true, 42);
    let mut versions: BTreeMap<u64, Option<Object>> = BTreeMap::new();
    versions.insert(1, Some(v1));
    versions.insert(2, None); // NEWEST version is the tombstone => deleted
    let snapshot = CachedSnapshot {
        objects: BTreeMap::from([(id, versions)]),
    };

    assert_eq!(latest_object_from_snapshot(&snapshot, &id), None);

    // most_recent must never select the deleted object, and take_by_id fails
    // closed with NotFound instead of resurrecting stale state.
    let backend = CheatBackendInner::new(snapshot);
    let obj_ty = coin_object_type(tag);
    assert_eq!(most_recent_shared_id_from_snapshot(&backend, &obj_ty), None);
    assert_eq!(
        shared_object_contents_from_snapshot(&backend, &id, &obj_ty),
        Err(TakeError::NotFound)
    );
}

#[test]
fn object_id_order_is_not_recency_version_number_decides() {
    // PKG-160 review fix: ObjectID ordering is NOT transaction/shared recency.
    // The only real recency signal the snapshot carries is each object's newest
    // version number: the SMALLER id with the HIGHER version (more recently
    // modified) must win over the larger id with the lower version.
    let tag = inner_struct_tag(0x81);
    let id_small = oid(0x11); // smaller id ...
    let id_large = oid(0x99); // ... larger id, SAME Coin type
    let old = snapshot_object(id_large, tag.clone(), true, 7);
    let recent = snapshot_object(id_small, tag, true, 9);
    let snapshot = CachedSnapshot {
        objects: BTreeMap::from([
            // larger id stuck at version 2 (older transaction)
            (id_large, BTreeMap::from([(2u64, Some(old))])),
            // smaller id at version 5 (more recent transaction) => must win
            (id_small, BTreeMap::from([(5u64, Some(recent))])),
        ]),
    };
    let backend = CheatBackendInner::new(snapshot);

    // Both objects share the SAME Coin type so the query really competes
    // id_large (version 2) vs id_small (version 5); the higher version must
    // win regardless of id ordering.
    let recent_ty = coin_object_type(inner_struct_tag(0x81));
    assert_eq!(
        most_recent_shared_id_from_snapshot(&backend, &recent_ty),
        Some(id_small)
    );
}
