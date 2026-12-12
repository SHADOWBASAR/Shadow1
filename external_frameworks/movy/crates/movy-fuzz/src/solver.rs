use std::{
    collections::BTreeMap,
    str::FromStr,
    sync::{
        Once,
        atomic::{AtomicUsize, Ordering},
        mpsc,
    },
    thread,
    time::Duration,
};

use alloy_primitives::{U128, U256};
use movy_types::{
    abi::{MoveAbiSignatureToken, MoveFunctionAbi},
    input::InputArgument,
};
use tracing::{debug, info, trace, warn};
use z3::{
    Config, Params, Solver,
    ast::{Ast, BV, Bool},
    with_z3_config,
};

const BASE_SOLVER_TIMEOUT_MS: u64 = 1000;
const ADAPTIVE_COMPLEX_TIMEOUT_MS: u64 = 3500;
const Z3_DETERMINISTIC_RLIMIT: u32 = 12_000_000;
const WORKER_ACQUIRE_WAIT_MS: u64 = 750;

fn base_solver_timeout_ms() -> u64 {
    std::env::var("SHADOW_MOVY_SOLVER_TIMEOUT_MS")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(BASE_SOLVER_TIMEOUT_MS)
}

fn adaptive_complex_timeout_ms() -> u64 {
    std::env::var("SHADOW_MOVY_SOLVER_COMPLEX_TIMEOUT_MS")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(ADAPTIVE_COMPLEX_TIMEOUT_MS)
}

fn z3_deterministic_rlimit() -> u32 {
    std::env::var("SHADOW_MOVY_Z3_RLIMIT")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(Z3_DETERMINISTIC_RLIMIT)
}

fn z3_max_memory_mb() -> u32 {
    std::env::var("SHADOW_MOVY_Z3_MAX_MEMORY_MB")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(8192)
}

fn max_concurrent_z3_workers() -> usize {
    std::env::var("SHADOW_MOVY_MAX_Z3_WORKERS")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(12)
}

static INIT_Z3_MEMORY_GLOBALS: Once = Once::new();

fn ensure_z3_global_memory_limits() {
    // Z3 4.11+ treats `memory_max_size` / `memory_high_watermark` as global parameters
    // (`Z3_global_param_set`), whereas passing them to `Config::set_param_value` emits
    // `WARNING: unknown parameter` on every solver call.
    INIT_Z3_MEMORY_GLOBALS.call_once(|| {
        let max_mb = z3_max_memory_mb();
        let hw_mb = (max_mb * 3) / 4;
        let max_str = max_mb.to_string();
        let hw_str = hw_mb.to_string();
        z3::set_global_param("memory_max_size", &max_str);
        z3::set_global_param("memory_high_watermark", &hw_str);
    });
}

static ACTIVE_Z3_WORKERS: AtomicUsize = AtomicUsize::new(0);

struct ActiveWorkerGuard;

impl ActiveWorkerGuard {
    fn try_acquire() -> Option<Self> {
        let max_workers = max_concurrent_z3_workers();
        let deadline = std::time::Instant::now() + Duration::from_millis(WORKER_ACQUIRE_WAIT_MS);
        loop {
            let mut cur = ACTIVE_Z3_WORKERS.load(Ordering::Acquire);
            while cur < max_workers {
                match ACTIVE_Z3_WORKERS.compare_exchange_weak(
                    cur,
                    cur + 1,
                    Ordering::AcqRel,
                    Ordering::Acquire,
                ) {
                    Ok(_) => return Some(Self),
                    Err(actual) => cur = actual,
                }
            }
            if std::time::Instant::now() >= deadline {
                return None;
            }
            thread::sleep(Duration::from_millis(5));
        }
    }
}

impl Drop for ActiveWorkerGuard {
    fn drop(&mut self) {
        ACTIVE_Z3_WORKERS.fetch_sub(1, Ordering::Release);
    }
}

enum SolveOutcome {
    Sat(BTreeMap<usize, String>),
    Unsat,
    Unknown,
    Timeout,
}

fn expected_param_bitwidth(param_type: &MoveAbiSignatureToken) -> Option<u32> {
    match param_type {
        MoveAbiSignatureToken::Bool => Some(1),
        MoveAbiSignatureToken::U8 => Some(8),
        MoveAbiSignatureToken::U16 => Some(16),
        MoveAbiSignatureToken::U32 => Some(32),
        MoveAbiSignatureToken::U64 => Some(64),
        MoveAbiSignatureToken::U128 => Some(128),
        MoveAbiSignatureToken::U256 => Some(256),
        _ => None,
    }
}

fn max_bv_for_target_bits(cur_bits: u32, target_bits: u32) -> BV {
    let w = cur_bits.max(1);
    let target = target_bits.clamp(1, w);
    let max_t = if target < 64 {
        BV::from_u64((1u64 << target) - 1, target)
    } else if target == 64 {
        BV::from_u64(u64::MAX, 64)
    } else if target == 128 {
        BV::from_u64(u64::MAX, 64).concat(&BV::from_u64(u64::MAX, 64))
    } else if target == 256 {
        let hi = BV::from_u64(u64::MAX, 64).concat(&BV::from_u64(u64::MAX, 64));
        let lo = BV::from_u64(u64::MAX, 64).concat(&BV::from_u64(u64::MAX, 64));
        hi.concat(&lo)
    } else {
        BV::from_u64(0, target).bvnot()
    };
    if target < w {
        max_t.zero_ext(w - target)
    } else {
        max_t
    }
}

fn run_solver_worker(
    solver_script: String,
    arg_names: BTreeMap<usize, (String, u32)>,
    timeout_ms: u64,
    _guard: ActiveWorkerGuard,
) -> SolveOutcome {
    ensure_z3_global_memory_limits();
    let mut cfg = Config::new();
    cfg.set_timeout_msec(timeout_ms);
    with_z3_config(&cfg, move || {
        let solver = Solver::new();
        let mut params = Params::new();
        params.set_u32("timeout", timeout_ms as u32);
        params.set_u32("rlimit", z3_deterministic_rlimit());
        params.set_u32("max_memory", z3_max_memory_mb());
        solver.set_params(&params);
        solver.from_string(solver_script.as_str());

        let translated_args = arg_names
            .iter()
            .map(|(idx, (name, bits))| (*idx, BV::new_const(name.as_str(), *bits)))
            .collect::<BTreeMap<_, _>>();

        match solver.check() {
            z3::SatResult::Sat => {
                if let Some(model) = solver.get_model() {
                    debug!("Satisfiable with model:");
                    let mut assignments = BTreeMap::new();
                    for (i, bv) in translated_args.iter() {
                        if let Some(val) = model.eval(bv, true) {
                            debug!("  arg[{}] = {}", i, val);
                            assignments.insert(*i, val.to_string());
                        } else {
                            info!("  arg[{}] = <could not evaluate>", i);
                        }
                    }
                    SolveOutcome::Sat(assignments)
                } else {
                    info!("Satisfiable but no model found");
                    SolveOutcome::Unknown
                }
            }
            z3::SatResult::Unsat => {
                info!("Unsatisfiable");
                SolveOutcome::Unsat
            }
            z3::SatResult::Unknown => {
                info!("Solver returned unknown (timeout/rlimit/memory cap reached cleanly)");
                SolveOutcome::Unknown
            }
        }
    })
}

pub fn solve(
    function: MoveFunctionAbi,
    args: &BTreeMap<usize, BV>,
    constraints: &Vec<Bool>,
) -> Option<BTreeMap<usize, InputArgument>> {
    if constraints.is_empty() {
        trace!("No constraints to solve. target function: {:?}", function);
        return None;
    }
    let solver = Solver::new();
    for c in constraints {
        solver.assert(c);
    }
    let function_params = function.parameters.clone();
    let mut arg_names: BTreeMap<usize, (String, u32)> = BTreeMap::new();
    for (i, bv) in args.iter() {
        let param_type = match function_params.get(*i) {
            Some(t) => t,
            None => {
                debug!(
                    "Skipping branch due to out-of-bounds symbolic parameter index: function={:?}, param_idx={}",
                    function, i
                );
                return None;
            }
        };
        let Some(expected_bits) = expected_param_bitwidth(param_type) else {
            debug!(
                "Skipping branch due to unsupported symbolic parameter type: function={:?}, param_idx={}, param_type={:?}",
                function, i, param_type
            );
            return None;
        };
        let bv_bits = bv.get_size();
        if bv_bits < expected_bits {
            debug!(
                "Skipping branch due to undersized BV width ({}) for param {} ({:?}, expected {} bits)",
                bv_bits, i, param_type, expected_bits
            );
            return None;
        }
        if bv_bits > expected_bits {
            let max_bv = max_bv_for_target_bits(bv_bits, expected_bits);
            solver.assert(bv.bvule(&max_bv));
        }
        arg_names.insert(*i, (bv.decl().name(), bv_bits));
    }
    let expected_arg_count = arg_names.len();
    let solver_script = solver.to_string();
    debug!("Solver script:\n{}", solver_script);

    let has_complex_arithmetic = function_params
        .iter()
        .any(|p| matches!(p, MoveAbiSignatureToken::U256 | MoveAbiSignatureToken::U128))
        || constraints.len() > 10;
    let adaptive_timeout_ms = if has_complex_arithmetic {
        adaptive_complex_timeout_ms()
    } else {
        base_solver_timeout_ms()
    };

    let Some(worker_guard) = ActiveWorkerGuard::try_acquire() else {
        debug!(
            "Skipping in-process Z3 spawn because another Z3 worker is still active (preventing OOM thread pile-up)"
        );
        return None;
    };

    let (tx, rx) = mpsc::channel();
    let solver_script_worker = solver_script;
    let arg_names_worker = arg_names;
    let worker_handle = thread::spawn(move || {
        let outcome = run_solver_worker(
            solver_script_worker,
            arg_names_worker,
            adaptive_timeout_ms,
            worker_guard,
        );
        let _ = tx.send(outcome);
    });

    // Wait slightly longer than Z3's internal timeout/rlimit so Z3 exits solver.check()
    // and drops its C++ Z3_context cleanly before we join the thread.
    let solver_outcome = match rx.recv_timeout(Duration::from_millis(adaptive_timeout_ms + 750)) {
        Ok(outcome) => outcome,
        Err(mpsc::RecvTimeoutError::Timeout) => {
            debug!("Solver worker timed out after {} ms", adaptive_timeout_ms);
            SolveOutcome::Timeout
        }
        Err(mpsc::RecvTimeoutError::Disconnected) => {
            warn!("Solver worker disconnected before sending a result");
            SolveOutcome::Unknown
        }
    };

    if !matches!(solver_outcome, SolveOutcome::Timeout)
        && let Err(err) = worker_handle.join()
    {
        warn!("Solver worker panicked: {:?}", err);
        return None;
    }

    match solver_outcome {
        SolveOutcome::Sat(assignments) => {
            if assignments.len() != expected_arg_count {
                debug!(
                    "Skipping branch due to incomplete model assignments: got {}, expected {}",
                    assignments.len(),
                    expected_arg_count
                );
                return None;
            }
            let mut result = BTreeMap::new();
            for (idx, raw_value) in assignments {
                let ty = match function_params.get(idx) {
                    Some(t) => t,
                    None => {
                        debug!(
                            "Skipping branch due to out-of-bounds parameter index {} in model for function {:?}",
                            idx, function
                        );
                        return None;
                    }
                };
                match value_from_assignment(ty, &raw_value) {
                    Some(value) => {
                        debug!("arg[{}] = {}", idx, raw_value);
                        result.insert(idx, value);
                    }
                    None => {
                        warn!(
                            "Failed to parse model value '{}' for arg {} ({:?}); aborting branch solve",
                            raw_value, idx, ty
                        );
                        return None;
                    }
                }
            }
            Some(result)
        }
        SolveOutcome::Unsat => None,
        SolveOutcome::Unknown => None,
        SolveOutcome::Timeout => {
            debug!("Solver timed out");
            None
        }
    }
}

fn value_from_assignment(ty: &MoveAbiSignatureToken, raw_value: &str) -> Option<InputArgument> {
    match ty {
        MoveAbiSignatureToken::Bool => {
            let v = raw_value.trim();
            match v {
                "true" | "1" | "#b1" | "#x1" => Some(InputArgument::Bool(true)),
                "false" | "0" | "#b0" | "#x0" => Some(InputArgument::Bool(false)),
                _ => {
                    let normalized = normalize_model_value(v);
                    match normalized.as_str() {
                        "true" | "1" | "#b1" | "#x1" => Some(InputArgument::Bool(true)),
                        "false" | "0" | "#b0" | "#x0" => Some(InputArgument::Bool(false)),
                        _ => match parse_numeric_value(v)?.as_str() {
                            "1" => Some(InputArgument::Bool(true)),
                            "0" => Some(InputArgument::Bool(false)),
                            _ => None,
                        },
                    }
                }
            }
        }
        MoveAbiSignatureToken::U8 => {
            let num = parse_numeric_value(raw_value)?.parse::<u128>().ok()?;
            if num > u8::MAX as u128 {
                None
            } else {
                Some(InputArgument::U8(num as u8))
            }
        }
        MoveAbiSignatureToken::U16 => {
            let num = parse_numeric_value(raw_value)?.parse::<u128>().ok()?;
            if num > u16::MAX as u128 {
                None
            } else {
                Some(InputArgument::U16(num as u16))
            }
        }
        MoveAbiSignatureToken::U32 => {
            let num = parse_numeric_value(raw_value)?.parse::<u128>().ok()?;
            if num > u32::MAX as u128 {
                None
            } else {
                Some(InputArgument::U32(num as u32))
            }
        }
        MoveAbiSignatureToken::U64 => {
            let num = parse_numeric_value(raw_value)?.parse::<u64>().ok()?;
            Some(InputArgument::U64(num))
        }
        MoveAbiSignatureToken::U128 => {
            let num = parse_numeric_value(raw_value)?.parse::<U128>().ok()?;
            Some(InputArgument::U128(num))
        }
        MoveAbiSignatureToken::U256 => {
            let num = parse_numeric_value(raw_value)?;
            let value = U256::from_str(&num).ok()?;
            Some(InputArgument::U256(value))
        }
        _ => {
            debug!(
                "Skipping branch due to unsupported symbolic parameter type: {:?}",
                ty
            );
            None
        }
    }
}

fn normalize_model_value(raw: &str) -> String {
    let trimmed = raw.trim();
    if trimmed.starts_with('(') && trimmed.ends_with(')') && trimmed.len() >= 2 {
        trimmed[1..trimmed.len() - 1].replace(' ', "")
    } else {
        trimmed.to_string()
    }
}

fn parse_numeric_value(raw: &str) -> Option<String> {
    let trimmed = raw.trim();
    if trimmed.starts_with("(_ bv") && trimmed.ends_with(')') {
        let inner = trimmed.trim_matches(|c| c == '(' || c == ')');
        let mut parts = inner.split_whitespace();
        let Some(first) = parts.next() else {
            return None;
        };
        let Some(second) = parts.next() else {
            return None;
        };
        if first == "_" && second.starts_with("bv") {
            return Some(second[2..].to_string());
        }
    } else if trimmed.starts_with("#x") {
        let value = U256::from_str_radix(&trimmed[2..], 16).ok()?;
        return Some(value.to_string());
    } else if trimmed.starts_with("#b") {
        let value = U256::from_str_radix(&trimmed[2..], 2).ok()?;
        return Some(value.to_string());
    }
    Some(normalize_model_value(trimmed))
}

#[cfg(test)]
mod tests {
    use super::*;
    use movy_types::abi::MoveFunctionVisibility;

    fn dummy_function(params: Vec<MoveAbiSignatureToken>) -> MoveFunctionAbi {
        MoveFunctionAbi {
            name: "test_fn".to_string(),
            visibility: MoveFunctionVisibility::Public,
            is_entry: true,
            type_parameters: vec![],
            parameters: params,
            return_paramters: vec![],
        }
    }

    #[test]
    fn unsupported_type_in_value_from_assignment_returns_none_without_panic() {
        let res = value_from_assignment(&MoveAbiSignatureToken::Address, "42");
        assert!(res.is_none());
    }

    #[test]
    fn solve_aborts_branch_when_symbolic_param_has_unsupported_type() {
        let func = dummy_function(vec![
            MoveAbiSignatureToken::U64,
            MoveAbiSignatureToken::Address,
        ]);
        let arg0 = BV::new_const("arg0", 64);
        let arg1 = BV::new_const("arg1", 256);
        let mut args = BTreeMap::new();
        args.insert(0, arg0.clone());
        args.insert(1, arg1.clone());
        let constraints = vec![
            arg0._eq(&BV::from_u64(1337, 64)),
            arg1._eq(&BV::from_u64(1, 256)),
        ];

        // Must return None instead of silently dropping arg1 or panicking
        let solved = solve(func, &args, &constraints);
        assert!(solved.is_none());
    }

    #[test]
    fn solve_returns_valid_witness_for_supported_u64_branch() {
        let func = dummy_function(vec![MoveAbiSignatureToken::U64]);
        let arg0 = BV::new_const("arg0_u64", 64);
        let mut args = BTreeMap::new();
        args.insert(0, arg0.clone());
        let constraints = vec![arg0._eq(&BV::from_u64(999_999, 64))];

        let solved = solve(func, &args, &constraints).expect("should solve supported U64 branch");
        assert_eq!(solved.get(&0), Some(&InputArgument::U64(999_999)));
    }

    #[test]
    fn solve_u256_cetus_shlw_overflow_boundary_without_panic() {
        let func = dummy_function(vec![MoveAbiSignatureToken::U256]);
        let arg0 = BV::new_const("arg0_u256", 256);
        let mut args = BTreeMap::new();
        args.insert(0, arg0.clone());

        // Cetus shlw overflow boundary: n > ((2^256 - 1) >> 64) <=> n >= 2^192
        let one_u256 = BV::from_u64(1, 256);
        let shift_192 = BV::from_u64(192, 256);
        let threshold = one_u256.bvshl(&shift_192);
        let constraints = vec![arg0.bvuge(&threshold)];

        let solved = solve(func, &args, &constraints).expect("should solve U256 shlw boundary");
        match solved.get(&0) {
            Some(InputArgument::U256(val)) => {
                let min_expected = U256::from(1u64) << 192;
                assert!(
                    *val >= min_expected,
                    "expected U256 witness >= 1<<192, got {val}"
                );
            }
            other => panic!("expected U256 witness, got {other:?}"),
        }
    }

    #[test]
    fn solve_u256_max_exact_witness() {
        let func = dummy_function(vec![MoveAbiSignatureToken::U256]);
        let arg0 = BV::new_const("arg0_u256_max", 256);
        let mut args = BTreeMap::new();
        args.insert(0, arg0.clone());
        let max_bv = max_bv_for_target_bits(256, 256);
        let constraints = vec![arg0._eq(&max_bv)];

        let solved = solve(func, &args, &constraints).expect("should solve U256::MAX");
        assert_eq!(solved.get(&0), Some(&InputArgument::U256(U256::MAX)));
    }

    #[test]
    fn solve_and_parse_one_bit_bv_bool_arguments() {
        assert_eq!(
            value_from_assignment(&MoveAbiSignatureToken::Bool, "#b1"),
            Some(InputArgument::Bool(true))
        );
        assert_eq!(
            value_from_assignment(&MoveAbiSignatureToken::Bool, "#b0"),
            Some(InputArgument::Bool(false))
        );
        assert_eq!(
            value_from_assignment(&MoveAbiSignatureToken::Bool, "(_ bv1 1)"),
            Some(InputArgument::Bool(true))
        );
        assert_eq!(
            value_from_assignment(&MoveAbiSignatureToken::Bool, "(_ bv0 1)"),
            Some(InputArgument::Bool(false))
        );

        let func = dummy_function(vec![
            MoveAbiSignatureToken::Bool,
            MoveAbiSignatureToken::Bool,
        ]);
        let arg0 = BV::new_const("arg0_bool", 1);
        let arg1 = BV::new_const("arg1_bool", 1);
        let mut args = BTreeMap::new();
        args.insert(0, arg0.clone());
        args.insert(1, arg1.clone());
        let constraints = vec![
            arg0._eq(&BV::from_u64(1, 1)),
            arg1._eq(&BV::from_u64(0, 1)),
        ];

        let solved = solve(func, &args, &constraints).expect("should solve 1-bit BV bool branch");
        assert_eq!(solved.get(&0), Some(&InputArgument::Bool(true)));
        assert_eq!(solved.get(&1), Some(&InputArgument::Bool(false)));
    }

    #[test]
    fn test_z3_memory_and_worker_env_defaults() {
        assert_eq!(z3_max_memory_mb(), 8192);
        assert_eq!(max_concurrent_z3_workers(), 12);
        assert_eq!(base_solver_timeout_ms(), 1000);
        assert_eq!(adaptive_complex_timeout_ms(), 3500);
        assert_eq!(z3_deterministic_rlimit(), 12_000_000);
    }
}
