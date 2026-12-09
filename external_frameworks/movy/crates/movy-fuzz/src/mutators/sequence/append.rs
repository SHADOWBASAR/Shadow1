use std::collections::{BTreeMap, BTreeSet};

use libafl::state::HasRand;
use libafl_bolts::rands::Rand;
use movy_types::{
    abi::MoveAbiSignatureToken,
    input::{
        FunctionIdent, InputArgument, MoveAddress, MoveCall, MoveSequence, MoveSequenceCall,
        MoveTypeTag, SequenceArgument,
    },
};
use tracing::debug;

use crate::{
    meta::HasFuzzMetadata,
    mutators::{
        mutation_utils::MutableValue,
        object_data::{ConstructResult, ObjectData, gen_type_tag_by_abilities, try_construct_args},
    },
    state::HasFuzzEnv,
};

pub fn weighted_sample<'a, T>(items: &'a [T], weights: &[u64], state: &mut impl HasRand) -> &'a T {
    assert_eq!(
        items.len(),
        weights.len(),
        "Items and weights must have the same length"
    );
    assert!(!weights.is_empty(), "Weights cannot be empty");

    let total_weight: u64 = weights.iter().fold(0u64, |acc, w| acc.saturating_add(*w));

    if total_weight == 0 {
        panic!("Total weight cannot be zero");
    }

    let random_number = state.rand_mut().below_or_zero(total_weight as usize) as u64;

    let mut cumulative_weight = 0u64;
    for (i, &weight) in weights.iter().enumerate() {
        cumulative_weight = cumulative_weight.saturating_add(weight);

        if random_number < cumulative_weight {
            return &items[i];
        }
    }

    unreachable!();
}

// ABI signatures in this path contain types, not parameter names. Only mutate when a
// one-scalar-argument entry point names its guard; never guess from an amount's position.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum GuardInversionLaw {
    ClockSkew,
    MinOut,
    Branch,
}

fn guard_inversion_law(function: &str, input: &InputArgument) -> Option<GuardInversionLaw> {
    let name = function.to_ascii_lowercase();
    if matches!(input, InputArgument::U64(_))
        && matches!(
            name.as_str(),
            "set_timestamp" | "set_deadline" | "set_epoch_ms"
        )
    {
        Some(GuardInversionLaw::ClockSkew)
    } else if matches!(input, InputArgument::U64(_))
        && matches!(
            name.as_str(),
            "set_min_out" | "set_minimum_out" | "set_min_amount_out" | "set_min_receive"
        )
    {
        Some(GuardInversionLaw::MinOut)
    } else if matches!(input, InputArgument::Bool(_))
        && matches!(
            name.as_str(),
            "set_guard_enabled" | "set_guard" | "set_condition" | "set_branch"
        )
    {
        Some(GuardInversionLaw::Branch)
    } else {
        None
    }
}

fn invert_guard_input(function: &str, input: &mut InputArgument) -> Option<GuardInversionLaw> {
    let law = guard_inversion_law(function, input)?;
    match (law, input) {
        // Law 2: pin the clock-relative input to the preceding millisecond.
        (GuardInversionLaw::ClockSkew, InputArgument::U64(value)) => {
            *value = value.saturating_sub(1);
        }
        // Law 3: relax a min-out/slippage bound to its lower boundary.
        (GuardInversionLaw::MinOut, InputArgument::U64(value)) => *value = 0,
        // Law 4: take the opposite Boolean branch.
        (GuardInversionLaw::Branch, InputArgument::Bool(value)) => *value = !*value,
        _ => unreachable!("guard law matched an incompatible input type"),
    }
    Some(law)
}

pub fn append_function<S>(
    state: &mut S,
    ptb: &mut MoveSequence,
    function_ident: &FunctionIdent,
    fixed_args: BTreeMap<u16, (SequenceArgument, MoveTypeTag)>,
    fixed_ty_args: BTreeMap<u16, MoveTypeTag>,
    used_arguments: &Vec<SequenceArgument>,
    disable_split: bool,
    recursion_depth: usize,
) -> Option<(Vec<SequenceArgument>, Vec<SequenceArgument>)>
// Returns the arguments and returns
where
    S: HasRand + HasFuzzMetadata + HasFuzzEnv,
{
    if recursion_depth > 10 {
        debug!(
            "Recursion depth exceeded for function: {:?}, skipping",
            function_ident
        );
        return None;
    }
    let object_data = { ObjectData::from_ptb_and_remove_used(ptb, state, used_arguments) };
    let (addr, mname, fname) = (
        function_ident.0.module_address,
        &function_ident.0.module_name,
        &function_ident.1,
    );
    let mut cmd = MoveSequenceCall::Call(MoveCall {
        module_id: addr,
        module_name: mname.clone(),
        function: fname.clone(),
        type_arguments: vec![],
        arguments: vec![],
    });
    let MoveSequenceCall::Call(movecall) = &mut cmd else {
        panic!("Expected MoveCall command");
    };
    debug!("Adding function: {:?}", function_ident);
    let Some(function) = state
        .fuzz_state()
        .get_function(&addr, mname, fname)
        .cloned()
    else {
        tracing::warn!(
            "Skipping missing function in append_function: {}::{}::{}",
            addr,
            mname,
            fname
        );
        return None;
    };
    let mut struct_params = function
        .parameters
        .clone()
        .into_iter()
        .enumerate()
        .filter_map(|(i, p)| {
            if fixed_args.contains_key(&(i as u16)) {
                return None; // Skip fixed arguments
            }
            if p.needs_sample() {
                Some(p)
            } else {
                None // Skip parameters that don't need sampling
            }
        })
        .collect::<Vec<_>>();
    // A fixed argument's concrete type can hint an otherwise-unpinned type argument at the same
    // index, but an explicitly provided type argument (e.g. from --test-ty, or a hook mirroring
    // its target) always wins. fixed_args is parameter-indexed while fixed_ty_args is
    // type-parameter-indexed, so this is only a best-effort fallback for the overlapping case.
    let mut fixed_ty_args = fixed_ty_args;
    for (i, (_, ty_tag)) in fixed_args.iter() {
        fixed_ty_args.entry(*i).or_insert_with(|| ty_tag.clone());
    }
    let initial_ptb_input_len = ptb.inputs.len();
    let mut inputs = match try_construct_args(
        initial_ptb_input_len,
        &struct_params,
        &function.type_parameters,
        &fixed_ty_args,
        &object_data,
        state,
    ) {
        ConstructResult::Ok(mut args, ty_args, inputs) => {
            movecall.type_arguments = ty_args;

            let mut inputs = inputs;
            for (i, param) in function.parameters.iter().enumerate() {
                if let Some((arg, _)) = fixed_args.get(&(i as u16)) {
                    movecall.arguments.push(*arg);
                    continue; // Use fixed argument if available
                }
                if param.is_tx_context() {
                    // TxContext is injected by the VM and must never be sampled or passed
                    // explicitly in the generated MoveCall arguments.
                    continue;
                }
                if param.needs_sample() {
                    movecall.arguments.push(args.remove(0));
                } else {
                    debug!("Generating initial value for parameter {}: {:?}", i, param);
                    let init_value = param.gen_input_arg().unwrap_or_else(|| {
                        panic!(
                            "Failed to generate initial value for parameter {}: {:?}",
                            i, param
                        )
                    });
                    let mut init_value = MutableValue::new(init_value);
                    init_value.mutate(state, &BTreeSet::new(), false);
                    let init_value = init_value.value;
                    inputs.push(init_value);
                    movecall.arguments.push(SequenceArgument::Input(
                        (ptb.inputs.len() + inputs.len() - 1) as u16,
                    ));
                }
            }
            inputs
        }
        ConstructResult::PartialFound(mut partial_args, ty_args, inputs) => {
            debug!(
                "Partial arguments found for function: {}::{}::{}, got {:?}",
                addr,
                mname,
                fname,
                partial_args
                    .iter()
                    .enumerate()
                    .filter_map(|(i, arg)| arg.and_then(|_| Some(i)))
                    .collect::<Vec<_>>()
            );
            assert_eq!(
                partial_args.len(),
                struct_params.len(),
                "Partial arguments length mismatch"
            );
            let mut inputs = inputs;
            let mut type_arguments: BTreeMap<u16, MoveTypeTag> = BTreeMap::new();
            let mut new_used_arguments = partial_args
                .iter()
                .zip(struct_params.iter())
                .filter_map(|(arg, param)| {
                    if let Some(arg) = arg {
                        if matches!(
                            param,
                            MoveAbiSignatureToken::Reference(_)
                                | MoveAbiSignatureToken::MutableReference(_)
                        ) {
                            return None;
                        }
                        Some(*arg)
                    } else {
                        None
                    }
                })
                .collect::<Vec<_>>();
            new_used_arguments.extend(used_arguments.iter().cloned());
            debug!("Used arguments for producing graph: {:?}", used_arguments);
            for (i, param) in function.parameters.iter().enumerate() {
                if let Some((arg, _)) = fixed_args.get(&(i as u16)) {
                    movecall.arguments.push(*arg);
                    continue; // Use fixed argument if available
                }
                if param.is_tx_context() {
                    // TxContext is injected by the VM and must never be sampled or passed
                    // explicitly in the generated MoveCall arguments.
                    continue;
                }
                if param.needs_sample() {
                    if let Some(arg) = partial_args.remove(0) {
                        struct_params.remove(0);
                        movecall.arguments.push(arg);
                        continue; // Use sampled argument
                    }
                    let arg_type = struct_params.remove(0).partial_subst(&ty_args);

                    let funcs = state.fuzz_state().type_graph.find_producers(
                        &arg_type,
                        true,
                        Some((&addr, mname, fname)),
                    );
                    let funcs = funcs.iter().collect::<Vec<_>>();
                    if funcs.is_empty() {
                        debug!(
                            "No producing functions found for type {:?} in {:?}::{:?}",
                            arg_type, addr, mname
                        );
                        return None;
                    }

                    let pre_func = funcs[state.rand_mut().below_or_zero(funcs.len())].clone();
                    debug!(
                        "Using producing function {:?} for argument type {:?}",
                        pre_func, arg_type
                    );
                    let Some((arg_ty_arg, mut producing_ty_arg, mapping, ret_idx)) = pre_func
                        .1
                        .return_paramters
                        .iter()
                        .enumerate()
                        .filter_map(|(i, ret_ty)| {
                            arg_type.partial_extract_ty_args(ret_ty).map(
                                |(arg_ty_arg, producing_ty_arg, mapping)| {
                                    (arg_ty_arg, producing_ty_arg, mapping, i as u16)
                                },
                            )
                        })
                        .next()
                    else {
                        debug!(
                            "No suitable return type found for producing function {:?} for argument type {:?}",
                            pre_func, arg_type
                        );
                        return None;
                    };
                    for (self_, other) in mapping.iter() {
                        if let Some(ty_arg) = type_arguments.get(self_) {
                            if let Some(other_ty_arg) = producing_ty_arg.get(other) {
                                if *ty_arg != other_ty_arg.clone() {
                                    debug!(
                                        "Type argument conflict for producing function {:?}: {:?} vs {:?}",
                                        pre_func, ty_arg, other_ty_arg
                                    );
                                    return None;
                                }
                            } else {
                                producing_ty_arg.insert(*other, ty_arg.clone());
                            }
                        }
                    }
                    let pre_func_ident = FunctionIdent::new(
                        &pre_func.0.module_address,
                        &pre_func.0.module_name,
                        &pre_func.1.name,
                    );
                    if let Some((_, new_rets)) = append_function(
                        state,
                        ptb,
                        &pre_func_ident,
                        BTreeMap::new(),
                        producing_ty_arg,
                        &new_used_arguments,
                        false,
                        recursion_depth + 1,
                    ) {
                        let MoveSequenceCall::Call(new_movecall) = ptb.commands.last_mut().unwrap()
                        else {
                            panic!("Expected MoveCall command");
                        };
                        let mut ty_args: BTreeMap<u16, MoveTypeTag> =
                            ty_args.clone().into_iter().collect::<BTreeMap<_, _>>();
                        ty_args.extend(arg_ty_arg.iter().map(|(j, ty_arg)| (*j, ty_arg.clone())));
                        for m in mapping {
                            ty_args.insert(m.0, new_movecall.type_arguments[m.1 as usize].clone());
                        }

                        type_arguments.extend(ty_args);
                        movecall.arguments.push(new_rets[ret_idx as usize]);

                        if !(matches!(
                            param,
                            MoveAbiSignatureToken::Reference(_)
                                | MoveAbiSignatureToken::MutableReference(_)
                        )) {
                            new_used_arguments.push(new_rets[ret_idx as usize]);
                        }
                    } else {
                        debug!(
                            "Failed to append function for partial argument: {}",
                            pre_func_ident
                        );
                        return None;
                    }
                } else {
                    if param.is_tx_context() {
                        // Skip tx context parameters
                        continue;
                    }
                    debug!("Generating initial value for parameter {}: {:?}", i, param);
                    let init_value = param.gen_input_arg().unwrap();
                    let mut init_value = MutableValue::new(init_value);
                    init_value.mutate(state, &BTreeSet::new(), false);
                    let init_value = init_value.value;
                    inputs.push(init_value);
                    movecall.arguments.push(SequenceArgument::Input(
                        (initial_ptb_input_len + inputs.len() - 1) as u16,
                    ));
                }
            }
            movecall.type_arguments = function
                .type_parameters
                .iter()
                .enumerate()
                .map(|(j, ability)| {
                    type_arguments
                        .get(&(j as u16))
                        .cloned()
                        .unwrap_or(gen_type_tag_by_abilities(ability, state))
                })
                .collect();

            inputs
        }
        ConstructResult::Unsolvable => {
            debug!(
                "Failed to construct arguments for function: {}::{}::{}",
                addr, mname, fname
            );
            return None;
        }
    };

    // Laws 2-4: only an unambiguous single sampled scalar, freshly added by this call.
    // Fixed/existing arguments and recursive producer inputs are never rewritten.
    if function.parameters.len() == 1 && fixed_args.is_empty() && inputs.len() == 1 {
        if let Some(SequenceArgument::Input(index)) = movecall.arguments.first() {
            if *index as usize == ptb.inputs.len() {
                if let Some(law) = invert_guard_input(fname, &mut inputs[0]) {
                    debug!("Guard inversion {:?} applied to {}", law, fname);
                }
            }
        }
    }

    // after appending sub functions, we need to adjust Input arguments offsets
    let mut remove_idxs = vec![];
    let mut fixed_idxs = vec![];
    for (i, (arg, param)) in movecall
        .arguments
        .iter_mut()
        .zip(function.parameters.iter())
        .enumerate()
    {
        if let SequenceArgument::Input(input_idx) = arg {
            if (*input_idx as usize) < initial_ptb_input_len {
                continue; // Skip inputs that are not newly added
            }
            let offset = *input_idx as usize - initial_ptb_input_len;
            let input = &inputs[offset];
            if matches!(input, InputArgument::Object(_, _)) && ptb.inputs.contains(input) {
                if matches!(
                    param,
                    MoveAbiSignatureToken::Reference(_)
                        | MoveAbiSignatureToken::MutableReference(_)
                ) {
                    *input_idx = ptb.inputs.iter().position(|x| x == input).unwrap() as u16;
                    fixed_idxs.push(i);
                    remove_idxs.push(offset);
                    continue;
                } else {
                    return None;
                }
            }
        }
    }
    remove_idxs.sort_unstable();
    remove_idxs.dedup();
    for remove_idx in remove_idxs.iter().rev() {
        inputs.remove(*remove_idx);
    }
    for (i, arg) in movecall.arguments.iter_mut().enumerate() {
        if fixed_idxs.contains(&i) {
            continue;
        }
        if let SequenceArgument::Input(input_idx) = arg
            && *input_idx as usize >= initial_ptb_input_len
        {
            let offset = *input_idx as usize - initial_ptb_input_len;
            let adjust = remove_idxs.iter().filter(|&&x| x < offset).count();
            *input_idx -= adjust as u16;
            *input_idx += (ptb.inputs.len() - initial_ptb_input_len) as u16
        }
    }

    if !disable_split {
        // Handle balance parameters
        for (arg, param) in movecall
            .arguments
            .iter_mut()
            .zip(function.parameters.iter())
        {
            if param.is_balance() || param.is_coin() {
                let special_string = if param.is_balance() {
                    "balance"
                } else {
                    "coin"
                };
                debug!(
                    "Handling {} parameter: {:?} for function: {}::{}::{}",
                    special_string, param, addr, mname, fname
                );
                let ty_args_map = movecall
                    .type_arguments
                    .iter()
                    .enumerate()
                    .map(|(j, ty_arg)| (j as u16, ty_arg.clone()))
                    .collect::<BTreeMap<_, _>>();
                let MoveTypeTag::Struct(s) = param.subst(&ty_args_map).unwrap() else {
                    panic!("Expected {special_string} parameter to be a struct");
                };
                let old_arg =
                    std::mem::replace(arg, SequenceArgument::Result(ptb.commands.len() as u16));
                // Guard-Inversion Law 1: Modulo-Bounded Coin-Split against E_INSUFFICIENT_BALANCE
                let split_amount = if let Some(InputArgument::U64(val)) = ptb
                    .inputs
                    .iter()
                    .find(|i| matches!(i, InputArgument::U64(_)))
                {
                    let max_val = (*val).max(1);
                    (state.rand_mut().below_or_zero(max_val as usize) as u64 % max_val) + 1
                } else {
                    (state.rand_mut().below_or_zero(10_000_000) as u64) + 1
                };
                inputs.push(InputArgument::U64(split_amount));
                let split_cmd = MoveSequenceCall::Call(MoveCall {
                    module_id: MoveAddress::two(),
                    module_name: special_string.to_string(),
                    function: "split".to_string(),
                    type_arguments: s.tys,
                    arguments: vec![
                        old_arg,
                        SequenceArgument::Input((ptb.inputs.len() + inputs.len()) as u16 - 1),
                    ],
                });
                ptb.commands.push(split_cmd);
            }
        }
    }

    assert_eq!(
        movecall.type_arguments.len(),
        function.type_parameters.len(),
        "Type arguments length mismatch for function: {}::{}::{}",
        addr,
        mname,
        fname
    );

    debug!(
        "Appended function: {:?}, args: {:?}, ty_args: {:?}",
        function_ident, movecall.arguments, movecall.type_arguments
    );

    let arguments = movecall.arguments.clone();
    let returns = if function.return_paramters.len() == 1 {
        vec![SequenceArgument::Result(ptb.commands.len() as u16)]
    } else {
        function
            .return_paramters
            .iter()
            .enumerate()
            .map(|(j, _)| SequenceArgument::NestedResult(ptb.commands.len() as u16, j as u16))
            .collect::<Vec<_>>()
    };
    ptb.commands.push(cmd);
    ptb.inputs.extend(inputs);
    Some((arguments, returns))
}

#[cfg(test)]
mod guard_inversion_tests {
    use super::{GuardInversionLaw, invert_guard_input};
    use movy_types::input::InputArgument;

    #[test]
    fn saturated_weights_do_not_overflow() {
        let total = [u64::MAX, 1]
            .iter()
            .fold(0u64, |acc, w| acc.saturating_add(*w));
        assert_eq!(total, u64::MAX);
    }

    #[test]
    fn law_2_clock_lag_pinning_and_saturation() {
        let mut timestamp = InputArgument::U64(1_000);
        assert_eq!(
            invert_guard_input("set_timestamp", &mut timestamp),
            Some(GuardInversionLaw::ClockSkew)
        );
        assert_eq!(timestamp, InputArgument::U64(999));
        let mut zero = InputArgument::U64(0);
        assert_eq!(
            invert_guard_input("set_deadline", &mut zero),
            Some(GuardInversionLaw::ClockSkew)
        );
        assert_eq!(zero, InputArgument::U64(0));
    }

    #[test]
    fn law_3_min_out_relaxation() {
        let mut min_out = InputArgument::U64(100);
        assert_eq!(
            invert_guard_input("set_min_out", &mut min_out),
            Some(GuardInversionLaw::MinOut)
        );
        assert_eq!(min_out, InputArgument::U64(0));
    }

    #[test]
    fn law_4_branch_inversion() {
        let mut branch = InputArgument::Bool(true);
        assert_eq!(
            invert_guard_input("set_guard_enabled", &mut branch),
            Some(GuardInversionLaw::Branch)
        );
        assert_eq!(branch, InputArgument::Bool(false));
        assert_eq!(
            invert_guard_input("set_guard_enabled", &mut branch),
            Some(GuardInversionLaw::Branch)
        );
        assert_eq!(branch, InputArgument::Bool(true));
    }

    #[test]
    fn unrelated_types_and_names_do_not_invert() {
        let mut amount = InputArgument::U64(100);
        assert_eq!(invert_guard_input("swap_amount", &mut amount), None);
        assert_eq!(amount, InputArgument::U64(100));
        let mut flag = InputArgument::Bool(true);
        assert_eq!(invert_guard_input("set_timestamp", &mut flag), None);
        assert_eq!(flag, InputArgument::Bool(true));
        for function in [
            "swap_with_deadline",
            "clockwork_swap",
            "min_out_swap",
            "validate_guard",
            "is_valid_price",
        ] {
            let mut amount = InputArgument::U64(100);
            let mut flag = InputArgument::Bool(true);
            assert_eq!(invert_guard_input(function, &mut amount), None);
            assert_eq!(invert_guard_input(function, &mut flag), None);
            assert_eq!(amount, InputArgument::U64(100));
            assert_eq!(flag, InputArgument::Bool(true));
        }
    }
}
