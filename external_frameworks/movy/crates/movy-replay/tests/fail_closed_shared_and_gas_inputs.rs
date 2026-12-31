//! Focused negative tests for fail-closed input handling in `SuiExecutor`
//! (`movy-replay/src/exec.rs`).
//!
//! Guards three latent panic sites found by the replay-panic audit:
//!   * the shared-object input arm: an input declared `SharedMoveObject` whose stored object
//!     is *not* shared used to hit `Owner::start_version().unwrap()` and panic; it must now
//!     return a typed `MovyError`. A genuinely shared object with a mismatched initial
//!     version, and a missing shared object, keep their existing typed errors.
//!   * `run_ptb_mint_gas`: the gas coin type tag parse and the read-back of the freshly
//!     minted gas coin used to unwrap; both must fail closed with typed errors.
//!
//! Every test is offline and in-process: an in-memory `CachedStore<EmptyStore>` (no network,
//! no std installation) suffices because each case aborts during input resolution or gas
//! minting, before any Move execution.

use std::{
    collections::HashSet,
    str::FromStr,
    sync::{Arc, Mutex},
};

use movy_replay::{
    db::{ObjectStoreInfo, ObjectStoreMintObject},
    env::SuiTestingEnv,
    exec::{SuiExecutor, very_big_gas},
    tracer::NopTracer,
};
use movy_sui::database::{
    cache::{CachedStore, ObjectSuiStoreCommit},
    empty::EmptyStore,
};
use movy_types::{
    error::MovyError,
    input::{MoveAddress, MoveTypeTag},
    object::MoveOwner,
};
use sui_types::{
    base_types::{ObjectID, ObjectRef, SequenceNumber, SuiAddress, VersionNumber},
    committee::EpochId,
    effects::{TransactionEffects, TransactionEffectsAPI},
    error::SuiResult,
    inner_temporary_store::InnerTemporaryStore,
    object::Object,
    programmable_transaction_builder::ProgrammableTransactionBuilder,
    storage::{BackingPackageStore, ChildObjectResolver, ObjectStore, PackageObject, ParentSync},
    transaction::{
        ObjectArg, ProgrammableTransaction, SharedObjectMutability, TransactionData,
        TransactionKind,
    },
    TypeTag,
};

type MemDb = Arc<CachedStore<EmptyStore>>;

/// Offline in-memory executor with one large gas coin owned by `sender`.
struct Env {
    executor: SuiExecutor<MemDb>,
    sender: SuiAddress,
    sender_move: MoveAddress,
    gas_ref: ObjectRef,
}

fn env() -> Env {
    let store = CachedStore::new(EmptyStore);
    let sender_move: MoveAddress = "0xA11CE".parse().expect("valid sender address");
    let sui_tag: MoveTypeTag = "0x2::sui::SUI".parse().expect("valid SUI type tag");
    let gas = store
        .mint_coin(sui_tag, MoveOwner::AddressOwner(sender_move), very_big_gas())
        .expect("mint gas coin");
    let db: MemDb = store.wrapped();
    // A healthy PTB execution needs the Sui framework linkage.  The negative
    // input-resolution tests abort before execution, but the positive gas
    // control executes an empty PTB and therefore must use the same offline
    // framework fixture as the existing Movy fork-test harness.
    SuiTestingEnv::new(db.clone())
        .mock_testing_std()
        .expect("install testing Sui framework for PTB execution");
    let executor = SuiExecutor::new(db.clone()).expect("build executor");
    let gas_ref = db
        .get_move_object_info(gas)
        .expect("read gas coin back")
        .sui_reference();
    Env {
        executor,
        sender: sender_move.into(),
        sender_move,
        gas_ref,
    }
}

impl Env {
    /// Mint a SUI coin with the chosen owner and return its object id.
    fn mint_coin(&self, owner: MoveOwner, value: u64) -> ObjectID {
        let sui_tag: MoveTypeTag = "0x2::sui::SUI".parse().expect("valid SUI type tag");
        self.executor
            .db
            .mint_coin(sui_tag, owner, value)
            .expect("mint coin")
            .into()
    }

    /// A transaction whose only ptb input is the given shared-object argument, paying with
    /// the environment's valid gas coin.
    fn shared_input_tx(&self, id: ObjectID, initial_shared_version: u64) -> TransactionData {
        let mut builder = ProgrammableTransactionBuilder::new();
        builder
            .obj(ObjectArg::SharedObject {
                id,
                initial_shared_version: SequenceNumber::from(initial_shared_version),
                mutability: SharedObjectMutability::Mutable,
            })
            .expect("insert shared object input");
        TransactionData::new(
            TransactionKind::ProgrammableTransaction(builder.finish()),
            self.sender,
            self.gas_ref,
            very_big_gas() / 1_000,
            1,
        )
    }
}

// ---------------------------------------------------------------------------
// Shared-object input mismatches (exec.rs input resolution)
// ---------------------------------------------------------------------------

/// Reported latent panic: the stored object is owned by an address, but the transaction
/// declares it as a shared object. `Owner::start_version()` is `None` for address owners,
/// so the old `.unwrap()` panicked; resolution must fail closed with a typed error.
#[test]
fn shared_input_on_owned_object_fails_closed() {
    let e = env();
    let coin = e.mint_coin(MoveOwner::AddressOwner(e.sender_move), 1);
    let tx = e.shared_input_tx(coin, 7);

    let err = e
        .executor
        .run_tx_trace(tx, 1, 1, None::<NopTracer>)
        .err()
        .expect("owned object referenced as shared must fail closed, not panic");
    let msg = err.to_string();
    assert!(
        msg.contains("referenced as shared") && msg.contains("non-shared owner"),
        "unexpected error: {msg}"
    );
}

/// Same latent panic, immutable flavor: an immutable object (like a package) referenced as a
/// shared input must fail closed with a typed error.
#[test]
fn shared_input_on_immutable_object_fails_closed() {
    let e = env();
    let coin = e.mint_coin(MoveOwner::Immutable, 1);
    let tx = e.shared_input_tx(coin, 1);

    let err = e
        .executor
        .run_tx_trace(tx, 1, 1, None::<NopTracer>)
        .err()
        .expect("immutable object referenced as shared must fail closed, not panic");
    let msg = err.to_string();
    assert!(
        msg.contains("referenced as shared") && msg.contains("non-shared owner"),
        "unexpected error: {msg}"
    );
}

/// A genuinely shared object with the *wrong* initial shared version keeps the existing
/// typed `mismatched input` error (behavior preserved, no panic).
#[test]
fn shared_input_version_mismatch_keeps_typed_error() {
    let e = env();
    let shared = e.mint_coin(
        MoveOwner::Shared {
            initial_shared_version: 2,
        },
        1,
    );
    let tx = e.shared_input_tx(shared, 3);

    let err = e
        .executor
        .run_tx_trace(tx, 1, 1, None::<NopTracer>)
        .err()
        .expect("mismatched shared version must stay a typed error");
    let msg = err.to_string();
    assert!(msg.contains("mismatched input"), "unexpected error: {msg}");
}

/// A missing shared object keeps the existing typed `not found` error.
#[test]
fn shared_input_unknown_object_keeps_not_found_error() {
    let e = env();
    let tx = e.shared_input_tx(ObjectID::random(), 5);

    let err = e
        .executor
        .run_tx_trace(tx, 1, 1, None::<NopTracer>)
        .err()
        .expect("unknown shared object must stay a typed error");
    let msg = err.to_string();
    assert!(
        msg.contains("Shared object") && msg.contains("not found"),
        "unexpected error: {msg}"
    );
}

/// A matching initial shared version must still be accepted: `run_tx_trace` only returns
/// an error before execution for input/gas resolution problems, so `Ok` proves the shared
/// input passed resolution (semantics preserved by the fail-closed refactor).
#[test]
fn shared_input_matching_version_is_accepted() {
    let e = env();
    let shared = e.mint_coin(
        MoveOwner::Shared {
            initial_shared_version: 2,
        },
        1,
    );
    let tx = e.shared_input_tx(shared, 2);

    if let Err(err) = e.executor.run_tx_trace(tx, 1, 1, None::<NopTracer>) {
        panic!("matching shared input must resolve, got typed error: {err}");
    }
}

// ---------------------------------------------------------------------------
// Gas and type inputs (run_ptb_with_gas / run_ptb_mint_gas)
// ---------------------------------------------------------------------------

/// Invalid gas input: paying with an object id that does not exist must produce a typed
/// error (no panic), exercising the gas reference resolution shared by all run_ptb_* paths.
#[test]
fn unknown_gas_object_fails_closed() {
    let e = env();
    let ptb = ProgrammableTransaction {
        inputs: vec![],
        commands: vec![],
    };

    let err = e
        .executor
        .run_ptb_with_gas(ptb, 1, 1, e.sender, ObjectID::random(), None::<NopTracer>)
        .err()
        .expect("unknown gas object must fail closed, not panic");
    let msg = err.to_string();
    assert!(msg.contains("not found"), "unexpected error: {msg}");
}

/// Reported latent panic in `run_ptb_mint_gas`: a store that accepts the mint commit but
/// does not expose the freshly minted gas coin to reads used to panic on `.unwrap()`; the
/// read-back must fail closed with a typed error naming the unreadable coin.
#[test]
fn mint_gas_unreadable_coin_fails_closed() {
    let executor = SuiExecutor::new(GhostMintStore::new()).expect("build executor");
    let sender: SuiAddress = "0xA11CE"
        .parse::<MoveAddress>()
        .expect("valid sender address")
        .into();
    let ptb = ProgrammableTransaction {
        inputs: vec![],
        commands: vec![],
    };

    let err = executor
        .run_ptb_mint_gas(ptb, 1, 1, sender, None::<NopTracer>)
        .err()
        .expect("unreadable minted gas coin must fail closed, not panic");
    let msg = err.to_string();
    assert!(
        msg.contains("minted gas coin") && msg.contains("unreadable"),
        "unexpected error: {msg}"
    );
}

/// Positive control for `run_ptb_mint_gas` on a healthy store: minting the gas coin and
/// reading it back must keep working after the fail-closed refactor.
#[test]
fn mint_gas_on_healthy_store_still_resolves_gas() {
    let e = env();
    let ptb = ProgrammableTransaction {
        inputs: vec![],
        commands: vec![],
    };

    let out = e
        .executor
        .run_ptb_mint_gas(ptb, 1, 1, e.sender, None::<NopTracer>)
        .expect("mint_gas must resolve gas on a healthy store");
    assert!(
        out.results.effects.status().is_ok(),
        "empty ptb with freshly minted gas should execute: {:?}",
        out.results.effects.status()
    );
}

/// Type inputs for the gas mint path: the SUI gas coin literal used by `run_ptb_mint_gas`
/// must parse (the happy path the fail-closed conversion relies on), and a malformed type
/// tag must fail closed with a typed `MovyError` instead of any panic.
#[test]
fn gas_coin_type_tag_parses_and_invalid_input_fails_closed() {
    let sui_tag: TypeTag = "0x2::sui::SUI".parse().expect("SUI gas coin literal must parse");
    assert!(matches!(sui_tag, TypeTag::Struct(_)));
    let movy_tag: MoveTypeTag = sui_tag.into();
    assert_eq!(
        movy_tag,
        "0x2::sui::SUI"
            .parse::<MoveTypeTag>()
            .expect("SUI literal as MoveTypeTag")
    );

    let err = MoveTypeTag::from_str("not a type tag at all")
        .err()
        .expect("invalid type tag must fail closed, not panic");
    assert!(matches!(err, MovyError::Any(_)), "unexpected error: {err:?}");
}

// ---------------------------------------------------------------------------
// Failure-injecting store for the mint read-back path
// ---------------------------------------------------------------------------

/// A store that accepts every commit (delegating to an in-memory `CachedStore`) but hides
/// the ids committed through `commit_single_object` from subsequent reads. It simulates the
/// only way `run_ptb_mint_gas`'s read-back can fail: a backend whose freshly minted gas
/// coin is committed but not visible, which used to hit `.unwrap()`.
#[derive(Debug)]
struct GhostMintStore {
    inner: MemDb,
    ghost: Arc<Mutex<HashSet<ObjectID>>>,
}

impl GhostMintStore {
    fn new() -> Self {
        Self {
            inner: CachedStore::new(EmptyStore).wrapped(),
            ghost: Arc::new(Mutex::new(HashSet::new())),
        }
    }

    fn is_ghosted(&self, id: &ObjectID) -> bool {
        self.ghost
            .lock()
            .expect("ghost lock poisoned")
            .contains(id)
    }
}

impl ObjectStore for GhostMintStore {
    fn get_object(&self, object_id: &ObjectID) -> Option<Object> {
        if self.is_ghosted(object_id) {
            return None;
        }
        self.inner.get_object(object_id)
    }

    fn get_object_by_key(&self, object_id: &ObjectID, version: VersionNumber) -> Option<Object> {
        if self.is_ghosted(object_id) {
            return None;
        }
        self.inner.get_object_by_key(object_id, version)
    }
}

impl ParentSync for GhostMintStore {
    fn get_latest_parent_entry_ref_deprecated(&self, object_id: ObjectID) -> Option<ObjectRef> {
        self.inner.get_latest_parent_entry_ref_deprecated(object_id)
    }
}

impl BackingPackageStore for GhostMintStore {
    fn get_package_object(&self, package_id: &ObjectID) -> SuiResult<Option<PackageObject>> {
        self.inner.get_package_object(package_id)
    }
}

impl ChildObjectResolver for GhostMintStore {
    fn get_object_received_at_version(
        &self,
        owner: &ObjectID,
        receiving_object_id: &ObjectID,
        receive_object_at_version: SequenceNumber,
        epoch_id: EpochId,
    ) -> SuiResult<Option<Object>> {
        self.inner.get_object_received_at_version(
            owner,
            receiving_object_id,
            receive_object_at_version,
            epoch_id,
        )
    }

    fn read_child_object(
        &self,
        parent: &ObjectID,
        child: &ObjectID,
        child_version_upper_bound: SequenceNumber,
    ) -> SuiResult<Option<Object>> {
        self.inner
            .read_child_object(parent, child, child_version_upper_bound)
    }
}

impl ObjectSuiStoreCommit for GhostMintStore {
    fn commit_single_object(&self, object: Object) -> Result<(), MovyError> {
        self.inner.commit_single_object(object.clone())?;
        self.ghost
            .lock()
            .expect("ghost lock poisoned")
            .insert(object.id());
        Ok(())
    }

    fn commit_store(
        &self,
        store: InnerTemporaryStore,
        effects: &TransactionEffects,
    ) -> Result<(), MovyError> {
        self.inner.commit_store(store, effects)
    }
}
