use std::{
    collections::{BTreeMap, HashMap, HashSet},
    ops::Neg,
};

use tracing::debug;

use move_trace_format::format::Frame;
use movy_replay::tracer::{
    concolic::ConcolicState,
    oracle::SuiGeneralOracle,
    state::TraceState,
};
use movy_types::{
    error::MovyError,
    input::{
        FunctionIdent, InputArgument, MoveAddress, MoveSequence, MoveSequenceCall,
        SuiObjectInputArgument,
    },
    oracle::OracleFinding,
};
use serde_json::json;
use sui_json_rpc_types::BalanceChange;
use sui_types::{
    TypeTag,
    base_types::{ObjectID, SequenceNumber},
    coin::Coin,
    digests::ObjectDigest,
    effects::{TransactionEffects, TransactionEffectsAPI},
    execution_status::ExecutionStatus,
    gas_coin::GAS,
    object::Owner,
    storage::ObjectStore,
    transaction::{InputObjectKind, SharedObjectMutability},
};

use crate::{
    meta::HasFuzzMetadata,
    state::{ExtraNonSerdeFuzzState, HasExtraState},
};

#[derive(Debug, Default, Clone)]
pub struct ProceedsOracle {
    input_objects: Vec<InputObjectKind>,
    has_testing_mint: bool,
}

/// Returns `true` when the target Move call invokes any Sui test-only synthesis helper
/// (`*_for_testing`, e.g. `0x2::coin::mint_for_testing`, `0x2::coin::create_treasury_cap_for_testing`,
/// or `0x2::balance::create_for_testing`), which synthesize unbacked test balances and must not
/// emit `Severity::Critical` proceeds hits on real Mainnet targets.
pub fn is_testing_coin_helper(addr: &MoveAddress, module: &str, function: &str) -> bool {
    if function.ends_with("_for_testing") || function.contains("_for_testing_") {
        return true;
    }
    *addr == MoveAddress::two()
        && matches!(module, "coin" | "balance")
        && matches!(
            function,
            "create_treasury_cap_for_testing" | "mint_for_testing" | "create_for_testing"
        )
}

/// Scans a PTB `MoveSequence` for direct calls to `0x2::coin::*_for_testing` helpers.
pub fn sequence_uses_testing_coin_mint(sequence: &MoveSequence) -> bool {
    sequence.commands.iter().any(|cmd| match cmd {
        MoveSequenceCall::Call(mc) => {
            is_testing_coin_helper(&mc.module_id, &mc.module_name, &mc.function)
        }
        _ => false,
    })
}

impl ProceedsOracle {
    pub fn has_testing_mint(&self) -> bool {
        self.has_testing_mint
    }

    pub fn observe_function_call(&mut self, func: &FunctionIdent) {
        if is_testing_coin_helper(&func.0.module_address, &func.0.module_name, &func.1) {
            self.has_testing_mint = true;
        }
    }
}

pub fn get_balance_changes_from_effect<P: ObjectStore>(
    object_provider: &P,
    effects: &TransactionEffects,
    input_objs: Vec<InputObjectKind>,
    mocked_coin: ObjectID,
) -> Option<Vec<BalanceChange>> {
    let (_, gas_owner) = effects.gas_object();

    // Only charge gas when tx fails, skip all object parsing
    if effects.status() != &ExecutionStatus::Success {
        return Some(vec![BalanceChange {
            owner: gas_owner,
            coin_type: GAS::type_tag(),
            amount: effects.gas_cost_summary().net_gas_usage().neg() as i128,
        }]);
    }

    let all_mutated = effects
        .all_changed_objects()
        .into_iter()
        .filter_map(|((id, version, digest), _, _)| {
            if id == mocked_coin {
                return None;
            }
            Some((id, version, Some(digest)))
        })
        .collect::<Vec<_>>();

    let input_objs_to_digest = input_objs
        .iter()
        .filter_map(|k| match k {
            InputObjectKind::ImmOrOwnedMoveObject(o) => Some((o.0, o.2)),
            InputObjectKind::MovePackage(_) | InputObjectKind::SharedMoveObject { .. } => None,
        })
        .collect::<HashMap<ObjectID, ObjectDigest>>();
    let unwrapped_then_deleted = effects
        .unwrapped_then_deleted()
        .iter()
        .map(|e| e.0)
        .collect::<HashSet<_>>();
    get_balance_changes(
        object_provider,
        &effects
            .modified_at_versions()
            .into_iter()
            .filter_map(|(id, version)| {
                if id == mocked_coin {
                    return None;
                }
                // We won't be able to get dynamic object from object provider today
                if unwrapped_then_deleted.contains(&id) {
                    return None;
                }
                Some((id, version, input_objs_to_digest.get(&id).cloned()))
            })
            .collect::<Vec<_>>(),
        &all_mutated,
    )
}

pub fn get_balance_changes<P: ObjectStore>(
    object_provider: &P,
    modified_at_version: &[(ObjectID, SequenceNumber, Option<ObjectDigest>)],
    all_mutated: &[(ObjectID, SequenceNumber, Option<ObjectDigest>)],
) -> Option<Vec<BalanceChange>> {
    // 1. subtract all input coins
    let balances = fetch_coins(object_provider, modified_at_version)?
        .into_iter()
        .fold(
            BTreeMap::<_, i128>::new(),
            |mut acc, (owner, type_, amount)| {
                *acc.entry((owner, type_)).or_default() -= amount as i128;
                acc
            },
        );
    // 2. add all mutated coins
    let balances = fetch_coins(object_provider, all_mutated)?.into_iter().fold(
        balances,
        |mut acc, (owner, type_, amount)| {
            *acc.entry((owner, type_)).or_default() += amount as i128;
            acc
        },
    );

    Some(
        balances
            .into_iter()
            .filter_map(|((owner, coin_type), amount)| {
                if amount == 0 {
                    return None;
                }
                Some(BalanceChange {
                    owner,
                    coin_type,
                    amount,
                })
            })
            .collect(),
    )
}

fn fetch_coins<P: ObjectStore>(
    object_provider: &P,
    objects: &[(ObjectID, SequenceNumber, Option<ObjectDigest>)],
) -> Option<Vec<(Owner, TypeTag, u64)>> {
    let mut all_mutated_coins = vec![];
    for (id, version, digest_opt) in objects {
        // TODO: use multi get object
        let o = object_provider.get_object_by_key(id, *version)?;
        if let Some(type_) = o.type_()
            && type_.is_coin()
        {
            if let Some(digest) = digest_opt {
                // TODO: can we return Err here instead?
                assert_eq!(
                    *digest,
                    o.digest(),
                    "Object digest mismatch--got bad data from object_provider?"
                )
            }
            let [coin_type]: [TypeTag; 1] = type_.clone().into_type_params().try_into().unwrap();
            all_mutated_coins.push((
                o.owner.clone(),
                coin_type,
                // we know this is a coin, safe to unwrap
                Coin::extract_balance_if_coin(&o).unwrap().unwrap().1,
            ))
        }
    }
    Some(all_mutated_coins)
}

impl<S, E> SuiGeneralOracle<S> for ProceedsOracle
where
    S: HasExtraState<ExtraState = ExtraNonSerdeFuzzState<E>> + HasFuzzMetadata,
{
    fn pre_execution<T: ObjectStore>(
        &mut self,
        _db: T,
        _state: &mut S,
        sequence: &MoveSequence,
    ) -> Result<(), MovyError> {
        self.has_testing_mint = sequence_uses_testing_coin_mint(sequence);
        self.input_objects = sequence
            .inputs
            .iter()
            .filter_map(|input| {
                if let InputArgument::Object(_ty, obj) = input {
                    match obj {
                        SuiObjectInputArgument::ImmOrOwnedObject(obj_ref) => {
                            Some(InputObjectKind::ImmOrOwnedMoveObject(*obj_ref))
                        }
                        SuiObjectInputArgument::SharedObject {
                            id,
                            initial_shared_version,
                            mutable,
                        } => Some(InputObjectKind::SharedMoveObject {
                            id: *id,
                            initial_shared_version: *initial_shared_version,
                            mutability: if *mutable {
                                SharedObjectMutability::Mutable
                            } else {
                                SharedObjectMutability::Immutable
                            },
                        }),
                        _ => None,
                    }
                } else {
                    None
                }
            })
            .collect();
        Ok(())
    }

    fn open_frame(
        &mut self,
        _frame: &Box<Frame>,
        _trace_state: &TraceState,
        _symbol_stack: &ConcolicState,
        current_function: &FunctionIdent,
        _state: &mut S,
    ) -> Result<Vec<OracleFinding>, MovyError> {
        self.observe_function_call(current_function);
        Ok(Vec::new())
    }

    fn done_execution<T: ObjectStore>(
        &mut self,
        db: T,
        state: &mut S,
        effects: &TransactionEffects,
    ) -> Result<Vec<OracleFinding>, MovyError> {
        if self.has_testing_mint {
            debug!(
                "Skipping ProceedsOracle Critical hit: sequence executed 0x2::coin::*_for_testing helper"
            );
            return Ok(Vec::new());
        }
        if !state
            .extra_state()
            .global_outcome
            .as_ref()
            .is_some_and(|o| o.exec.allowed_success)
        {
            return Ok(Vec::new());
        }
        let balance_change = get_balance_changes_from_effect(
            &db,
            effects,
            self.input_objects.clone(),
            state.fuzz_state().gas_id.into(),
        );
        debug!("gas id: {:?}", state.fuzz_state().gas_id);
        match balance_change {
            Some(bc) => {
                debug!("Balance change: {:?}", bc);
                let has_positive = bc.iter().any(|c| c.amount > 0);
                let has_negative = bc.iter().any(|c| c.amount < 0);
                if has_positive && has_negative {
                    debug!(
                        "Skipping proceeds finding because balance changes contain both profits and costs: {:?}",
                        bc
                    );
                }
                if bc.iter().all(|c| c.amount >= 0) && has_positive {
                    debug!("Found proceeds: {:?}", bc);
                    let finding = OracleFinding {
                        oracle: "ProceedsOracle".to_string(),
                        severity: movy_types::oracle::Severity::Critical,
                        extra: json!({
                            "message": "Positive proceeds detected",
                            "balance_changes": bc,
                        }),
                    };
                    return Ok(vec![finding]);
                }
            }
            None => {
                debug!("Failed to get balance change");
            }
        }
        Ok(vec![])
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use movy_types::input::MoveCall;
    use std::str::FromStr;

    #[test]
    fn test_proceeds_oracle_filters_testing_coin_mints() {
        let two = MoveAddress::two();
        assert!(is_testing_coin_helper(
            &two,
            "coin",
            "create_treasury_cap_for_testing"
        ));
        assert!(is_testing_coin_helper(&two, "coin", "mint_for_testing"));
        assert!(is_testing_coin_helper(&two, "balance", "create_for_testing"));
        assert!(!is_testing_coin_helper(&two, "coin", "split"));

        let mint_seq = MoveSequence {
            inputs: vec![],
            commands: vec![MoveSequenceCall::Call(MoveCall {
                module_id: two,
                module_name: "coin".to_string(),
                function: "mint_for_testing".to_string(),
                type_arguments: vec![],
                arguments: vec![],
            })],
        };
        assert!(sequence_uses_testing_coin_mint(&mint_seq));

        let create_cap_seq = MoveSequence {
            inputs: vec![],
            commands: vec![MoveSequenceCall::Call(MoveCall {
                module_id: two,
                module_name: "coin".to_string(),
                function: "create_treasury_cap_for_testing".to_string(),
                type_arguments: vec![],
                arguments: vec![],
            })],
        };
        assert!(sequence_uses_testing_coin_mint(&create_cap_seq));

        let cetus_pkg = MoveAddress::from_str(
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        )
        .unwrap();
        let legit_seq = MoveSequence {
            inputs: vec![],
            commands: vec![MoveSequenceCall::Call(MoveCall {
                module_id: cetus_pkg,
                module_name: "pool".to_string(),
                function: "swap".to_string(),
                type_arguments: vec![],
                arguments: vec![],
            })],
        };
        assert!(!sequence_uses_testing_coin_mint(&legit_seq));

        let mut oracle = ProceedsOracle::default();
        assert!(!oracle.has_testing_mint());
        oracle.observe_function_call(&FunctionIdent::new(
            &two,
            "coin",
            "mint_for_testing",
        ));
        assert!(oracle.has_testing_mint());
    }
}
