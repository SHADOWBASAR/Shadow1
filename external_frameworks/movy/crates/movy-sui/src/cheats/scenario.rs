//! Native cheat functions backing the (still dormant) Move-side
//! `movy::cheats` module declared in
//! `crates/movy-sui-stds/movy/sources/cheats.move`.
//!
//! ## Native contract (cheats.move <-> this file)
//!
//! | `cheats.move` native declaration | Rust native here | Implementation |
//! | --- | --- | --- |
//! | `native fun share_object_impl<T: key>(obj: T);` | [`share_object_impl`] | real: shares the object through the VM `ObjectRuntime` (same semantics as the private `0x2::transfer::share_object` sui native, which is not `pub` from this crate) |
//! | `native fun end_transaction(): TransactionEffects;` | [`end_transaction`] | real: forwards to the public `sui_move_natives_latest::test_scenario::end_transaction` (always registered under `0x2::test_scenario` by `all_natives`); produces the actual `TransactionEffects` value |
//! | `native fun most_recent_id_shared<T: key>(): Option<ID>;` | [`most_recent_id_shared`] | real: newest, not-yet-taken, **shared** object of type `T` in the on-chain snapshot held by [`CheatBackend`] |
//! | `native fun was_taken_shared(id: ID): bool;` | [`was_taken_shared`] | real: [`CheatBackendInner::taken`] bookkeeping |
//! | `native fun take_by_id<T: key>(id: ID): T;` | [`take_by_id`] | real: loads the shared object straight from the on-chain snapshot and materializes it as a Move value via `Value::simple_deserialize` |
//!
//! The signatures match the (still commented) `make_backend_cheat!` registration contract in
//! `cheats/mod.rs`: every native takes `&CheatBackend` first.
//!
//! ## What is real vs. what stays dormant (honest split)
//!
//! * **Real and tested here:** the five natives above plus their pure cores
//!   ([`most_recent_shared_id_from_snapshot`], [`shared_object_contents_from_snapshot`],
//!   [`latest_object_from_snapshot`]). Contract tests live in
//!   `crates/movy-sui/tests/cheats_scenario_contract.rs`.
//! * **Move-level wrappers stay dormant (out of this change's scope):**
//!   `next_tx`, `next_epoch`, `later_epoch`, `skip_to_epoch`, `take_shared`,
//!   `return_shared`, `begin`, `end` are declared in `cheats.move` (fully commented).
//!   `next_tx`/`later_epoch` are pure Move logic over `new_tx_context`
//!   (`cheats/ctx.rs`, dormant) + `end_transaction` (this file); `take_shared` is
//!   `most_recent_id_shared` + `take_by_id` (both real here).
//! * **`later_ms` does not exist** in any upstream API (neither `cheats.move` nor the
//!   sui-framework `test_scenario` stdlib). The documented Delta-t-in-milliseconds
//!   semantic is the `delta_ms` parameter of
//!   `later_epoch(scenario, delta_ms, sender)` (`cheats.move`, commented) /
//!   `0x2::test_scenario::later_epoch` (live sui stdlib). It is not invented here.
//! * **Registration stays dormant:** `cheats/mod.rs::all_cheates` and the
//!   `.chain(cheats.into_iter())` hook in `movy-replay/src/exec.rs` are still commented
//!   out, so these natives compile and are tested, but are not yet reachable from Move
//!   code. Activating them requires touching `cheats/mod.rs`, `cheats/ctx.rs` and
//!   `cheats.move` — deliberately outside this package's write scope.
//! * **Known limitation of [`take_by_id`]:** it marks the object as taken in the
//!   `CheatBackend` and returns the materialized value, but (unlike the sui
//!   `test_scenario` inventory natives) it cannot register the object as a runtime
//!   input object, because `ObjectRuntime::state.input_objects` is private in the
//!   upstream crate. Effects bookkeeping for taken on-chain objects therefore still
//!   needs upstream support or a scope extension.

use std::collections::VecDeque;

use move_binary_format::errors::{PartialVMError, PartialVMResult};
use move_core_types::{
    account_address::AccountAddress, gas_algebra::InternalGas, runtime_value::MoveTypeLayout,
    vm_status::StatusCode,
};
use move_vm_runtime::native_functions::NativeContext;
use move_vm_types::{
    loaded_data::runtime_types::Type,
    natives::function::NativeResult,
    values::{Struct, Value, Vector, VectorSpecialization},
};
use sui_move_natives_latest::{
    get_extension_mut, get_nth_struct_field,
    object_runtime::{ObjectRuntime, TransferResult},
    test_scenario,
};
use sui_types::{
    base_types::{MoveObjectType, ObjectID, SequenceNumber},
    object::{Object, Owner},
    TypeTag,
};

use crate::cheats::backend::{CheatBackend, CheatBackendInner};
use crate::database::cache::CachedSnapshot;

/// `cheats.move`: "Attempted to return an object to the inventory that was not
/// previously removed from the inventory during the current transaction."
pub const E_CANT_RETURN_OBJECT: u64 = 2;
/// `cheats.move`: "Attempted to retrieve an object of a particular type from the
/// inventory, but it is empty."
pub const E_EMPTY_INVENTORY: u64 = 3;
/// Object not found / not takeable — aligned with the sui `test_scenario`
/// `E_OBJECT_NOT_FOUND_CODE`.
pub const E_OBJECT_NOT_FOUND: u64 = 4;
/// Re-sharing an object that changed owner — aligned with the sui `transfer`
/// `E_SHARED_NON_NEW_OBJECT`.
pub const E_SHARED_NON_NEW_OBJECT: u64 = 0;

/// Error taxonomy of [`shared_object_contents_from_snapshot`].
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TakeError {
    /// The id was already taken in this scenario ([`CheatBackendInner::taken`]).
    AlreadyTaken,
    /// The id does not exist in the on-chain snapshot.
    NotFound,
    /// The object exists but is not shared (shared-inventory semantics only).
    NotShared,
    /// The object's type does not match the requested type parameter.
    TypeMismatch,
}

// == pure cores (no NativeContext required; directly unit-testable) ==

/// Latest (highest-version) entry of `id` in the on-chain snapshot.
///
/// The NEWEST version entry alone decides existence: a tombstoned (`None`)
/// newest version means the object was deleted/wrapped at that version — an
/// OLDER live version must never be revived (PKG-160 review fix; the previous
/// `find_map` skipped tombstones and resurrected stale state).
pub fn latest_object_from_snapshot<'a>(
    storage: &'a CachedSnapshot,
    id: &ObjectID,
) -> Option<&'a Object> {
    storage
        .objects
        .get(id)?
        .iter()
        .next_back()
        .and_then(|(_version, obj)| obj.as_ref())
}

/// `most_recent_id_shared<T>` core: the most recently modified, not-yet-taken,
/// **shared** object of `obj_ty` in the backend's on-chain snapshot index.
///
/// Recency is derived from the only real runtime data the snapshot carries:
/// each candidate's NEWEST version number (versions increase monotonically with
/// every transaction that touched the object). ObjectID ordering is NOT
/// transaction/shared recency and is never used as such (PKG-160 review fix);
/// it only serves as the deterministic tie-break. Candidates whose newest
/// version is a tombstone (deleted/wrapped) or whose owner is not shared are
/// skipped; a missing type entry yields `None` (empty inventory).
pub fn most_recent_shared_id_from_snapshot(
    backend: &CheatBackendInner,
    obj_ty: &MoveObjectType,
) -> Option<ObjectID> {
    backend
        .tys
        .get(obj_ty)?
        .iter()
        .filter(|id| !backend.taken.contains(*id))
        .filter_map(|id| {
            let versions = backend.storage.objects.get(id)?;
            let (version, obj) = versions.iter().next_back()?;
            let obj = obj.as_ref()?;
            matches!(obj.owner, Owner::Shared { .. }).then_some((*version, *id))
        })
        .max()
        .map(|(_version, id)| id)
}

/// `take_by_id<T>` core: load the shared object `id` from the on-chain snapshot
/// and enforce the shared/type contract.
///
/// Returns the object's raw BCS contents. The caller marks the id taken only
/// after the value deserialized successfully (fail-closed).
pub fn shared_object_contents_from_snapshot(
    backend: &CheatBackendInner,
    id: &ObjectID,
    expected_ty: &MoveObjectType,
) -> Result<Vec<u8>, TakeError> {
    if backend.taken.contains(id) {
        return Err(TakeError::AlreadyTaken);
    }
    let obj = latest_object_from_snapshot(&backend.storage, id).ok_or(TakeError::NotFound)?;
    if !matches!(obj.owner, Owner::Shared { .. }) {
        return Err(TakeError::NotShared);
    }
    let actual_ty = obj.type_().ok_or(TakeError::NotFound)?;
    if actual_ty != expected_ty {
        return Err(TakeError::TypeMismatch);
    }
    obj.data
        .try_as_move()
        .map(|move_obj| move_obj.contents().to_vec())
        .ok_or(TakeError::NotFound)
}

// == natives (registration-compatible with cheats/mod.rs make_backend_cheat!) ==

/// `native fun share_object_impl<T: key>(obj: T);`
///
/// Real sharing through the VM object runtime: the object becomes
/// `Owner::Shared` in the transaction effects. Mirrors the private sui
/// `transfer::share_object` native (gas metering of the upstream native is
/// intentionally replaced by zero cheat-cost, like the original movy design).
pub fn share_object_impl(
    _backend: &CheatBackend,
    context: &mut NativeContext,
    mut ty_args: Vec<Type>,
    mut args: VecDeque<Value>,
) -> PartialVMResult<NativeResult> {
    assert!(ty_args.len() == 1);
    assert!(args.len() == 1);
    let ty = ty_args.pop().unwrap();
    let obj = args.pop_back().unwrap();
    let object_type = object_type_of_type(context, &ty)?;
    let obj_runtime: &mut ObjectRuntime = get_extension_mut!(context)?;
    // Dummy initial shared version, filled in with the correct value when the
    // transaction effects are written (same as the sui transfer native).
    let transfer_result = obj_runtime.transfer(
        Owner::Shared {
            initial_shared_version: SequenceNumber::new(),
        },
        object_type,
        obj,
        /* end_of_transaction */ false,
    )?;
    Ok(match transfer_result {
        TransferResult::New | TransferResult::SameOwner => {
            NativeResult::ok(InternalGas::zero(), vec![].into())
        }
        TransferResult::OwnerChanged => {
            NativeResult::err(InternalGas::zero(), E_SHARED_NON_NEW_OBJECT)
        }
    })
}

/// `native fun end_transaction(): TransactionEffects;`
///
/// Forwards to the public sui native (`0x2::test_scenario::end_transaction`,
/// unconditionally part of `all_natives`), which folds the object runtime's
/// inventories into a real `TransactionEffects` value.
pub fn end_transaction(
    _backend: &CheatBackend,
    context: &mut NativeContext,
    ty_args: Vec<Type>,
    args: VecDeque<Value>,
) -> PartialVMResult<NativeResult> {
    test_scenario::end_transaction(context, ty_args, args)
}

/// `native fun most_recent_id_shared<T: key>(): Option<ID>;`
pub fn most_recent_id_shared(
    backend: &CheatBackend,
    context: &mut NativeContext,
    ty_args: Vec<Type>,
    args: VecDeque<Value>,
) -> PartialVMResult<NativeResult> {
    let ty = get_specified_ty(ty_args);
    assert!(args.is_empty());
    let obj_ty = object_type_of_type(context, &ty)?;
    let guard = backend.inner();
    let id_opt = most_recent_shared_id_from_snapshot(&guard, &obj_ty);
    Ok(NativeResult::ok(
        InternalGas::zero(),
        vec![pack_option(id_opt.map(pack_id))].into(),
    ))
}

/// `native fun was_taken_shared(id: ID): bool;`
pub fn was_taken_shared(
    backend: &CheatBackend,
    _context: &mut NativeContext,
    ty_args: Vec<Type>,
    mut args: VecDeque<Value>,
) -> PartialVMResult<NativeResult> {
    assert!(ty_args.is_empty());
    let id = pop_id(&mut args)?;
    assert!(args.is_empty());
    let was_taken = backend.inner().taken.contains(&id);
    Ok(NativeResult::ok(
        InternalGas::zero(),
        vec![Value::bool(was_taken)].into(),
    ))
}

/// `native fun take_by_id<T: key>(id: ID): T;`
///
/// Loads the shared on-chain object straight from the snapshot and materializes
/// it as a Move value. Marking the id taken happens only after a successful
/// deserialization (fail-closed): a failed take leaves the inventory unchanged.
pub fn take_by_id(
    backend: &CheatBackend,
    context: &mut NativeContext,
    ty_args: Vec<Type>,
    mut args: VecDeque<Value>,
) -> PartialVMResult<NativeResult> {
    let ty = get_specified_ty(ty_args);
    let id = pop_id(&mut args)?;
    assert!(args.is_empty());
    let obj_ty = object_type_of_type(context, &ty)?;
    let Some(layout) = context.type_to_type_layout(&ty)? else {
        return Err(
            PartialVMError::new(StatusCode::UNKNOWN_INVARIANT_VIOLATION_ERROR)
                .with_message(format!("cheats take_by_id: no layout for type {}", obj_ty)),
        );
    };
    let contents = {
        let guard = backend.inner();
        match shared_object_contents_from_snapshot(&guard, &id, &obj_ty) {
            Ok(bytes) => bytes,
            Err(TakeError::AlreadyTaken | TakeError::NotFound | TakeError::TypeMismatch) => {
                return Ok(NativeResult::err(InternalGas::zero(), E_OBJECT_NOT_FOUND));
            }
            Err(TakeError::NotShared) => {
                return Ok(NativeResult::err(InternalGas::zero(), E_EMPTY_INVENTORY));
            }
        }
    };
    let Some(value) = Value::simple_deserialize(&contents, &layout) else {
        return Err(
            PartialVMError::new(StatusCode::FAILED_TO_DESERIALIZE_RESOURCE).with_message(format!(
                "cheats take_by_id: failed to deserialize shared object {} as {}",
                id, obj_ty
            )),
        );
    };
    backend.inner_mut().taken.insert(id);
    Ok(NativeResult::ok(InternalGas::zero(), vec![value].into()))
}

// == helpers (mirroring the upstream sui test_scenario natives) ==

fn get_specified_ty(mut ty_args: Vec<Type>) -> Type {
    assert!(ty_args.len() == 1);
    ty_args.pop().unwrap()
}

fn pop_id(args: &mut VecDeque<Value>) -> PartialVMResult<ObjectID> {
    let v = match args.pop_back() {
        None => {
            return Err(PartialVMError::new(
                StatusCode::UNKNOWN_INVARIANT_VIOLATION_ERROR,
            ));
        }
        Some(v) => v,
    };
    // ID { bytes: address }: extract the first field to get the address bytes.
    Ok(get_nth_struct_field(v, 0)?
        .value_as::<AccountAddress>()?
        .into())
}

fn object_type_of_type(context: &NativeContext, ty: &Type) -> PartialVMResult<MoveObjectType> {
    let TypeTag::Struct(s_tag) = context.type_to_type_tag(ty)? else {
        return Err(PartialVMError::new(
            StatusCode::UNKNOWN_INVARIANT_VIOLATION_ERROR,
        ));
    };
    Ok(MoveObjectType::from(*s_tag))
}

fn pack_id(a: impl Into<AccountAddress>) -> Value {
    Value::struct_(Struct::pack(vec![Value::address(a.into())]))
}

fn pack_option(opt: Option<Value>) -> Value {
    let items = match opt {
        Some(v) => vec![v],
        None => vec![],
    };
    // Option<T> is a struct wrapping vector<T>; ID is a struct, so the plain
    // Container specialization is correct here (same reasoning as the sui
    // pack_ids helper).
    let vec_value = Vector::pack(VectorSpecialization::Container, items)
        .expect("packing a vector of ID structs cannot fail");
    Value::struct_(Struct::pack(vec![vec_value]))
}
