use std::collections::BTreeMap;

use move_binary_format::file_format::Bytecode;
use serde_json::json;
use sui_types::{effects::TransactionEffects, storage::ObjectStore};

use movy_replay::tracer::{
    concolic::{ConcolicState, SymbolValue},
    oracle::SuiGeneralOracle,
};
use movy_types::{
    error::MovyError,
    oracle::{OracleFinding, Severity},
};

use crate::utils::hash_to_u64;

#[derive(Debug, Default, Clone)]
pub struct InfiniteLoopOracle {
    pub branch_counts: BTreeMap<u64, BTreeMap<u16, (u64, usize)>>,
}

impl<S> SuiGeneralOracle<S> for InfiniteLoopOracle {
    fn open_frame(
        &mut self,
        frame: &Box<move_trace_format::format::Frame>,
        _trace_state: &movy_replay::tracer::state::TraceState,
        _symbol_stack: &ConcolicState,
        current_function: &movy_types::input::FunctionIdent,
        _state: &mut S,
    ) -> Result<Vec<OracleFinding>, MovyError> {
        let key = format!("{}::{}", current_function.0, current_function.1);
        let key = hash_to_u64(&key);
        self.branch_counts.remove(&key);
        let legacy_key = hash_to_u64(&format!("{}::{}", frame.module, frame.function_name));
        self.branch_counts.remove(&legacy_key);
        Ok(vec![])
    }

    fn before_instruction(
        &mut self,
        pc: u16,
        instruction: &Bytecode,
        _trace_state: &movy_replay::tracer::state::TraceState,
        symbol_stack: &ConcolicState,
        current_function: &movy_types::input::FunctionIdent,
        _state: &mut S,
    ) -> Result<Vec<OracleFinding>, MovyError> {
        match instruction {
            Bytecode::BrFalse(target) | Bytecode::BrTrue(target) | Bytecode::Branch(target)
                if *target <= pc =>
            {
                let func = current_function;
                let fn_str = func.to_string();
                if fn_str.contains("::vec_map::")
                    || fn_str.contains("::vec_set::")
                    || fn_str.contains("::wit_table::")
                    || fn_str.contains("::linked_table::")
                    || fn_str.starts_with("0x0000000000000000000000000000000000000000000000000000000000000001::")
                    || fn_str.starts_with("0x0000000000000000000000000000000000000000000000000000000000000002::")
                {
                    return Ok(vec![]);
                }
                if symbol_stack.stack.is_empty() {
                    return Ok(vec![]);
                }
                let cond_symbol = &symbol_stack.stack[symbol_stack.stack.len() - 1];
                match cond_symbol {
                    SymbolValue::Unknown => return Ok(vec![]),
                    SymbolValue::Value(v) => {
                        let key = format!("{}::{}", func.0, func.1);
                        if key.starts_with("0000000000000000000000000000000000000000000000000000000000000001") || key.starts_with("0000000000000000000000000000000000000000000000000000000000000002") || key.starts_with("0000000000000000000000000000000000000000000000000000000000000003") || key.starts_with("0x1::") || key.starts_with("0x2::") || key.starts_with("0x3::") { return Ok(vec![]); }
                        let key = hash_to_u64(&key);
                        let v = hash_to_u64(&v.to_string());
                        let count = self
                            .branch_counts
                            .entry(key)
                            .or_default()
                            .entry(pc)
                            .or_default();
                        if count.0 != v {
                            count.0 = v;
                            count.1 = 1;
                        } else {
                            if count.1 >= 1000 {
                                count.1 = 0;
                                let info = json!({
                                    "oracle": "InfiniteLoopOracle",
                                    "function": current_function.to_string(),
                                    "pc": pc,
                                    "target": *target,
                                });
                                return Ok(vec![OracleFinding {
                                    oracle: "InfiniteLoopOracle".to_string(),
                                    severity: Severity::Major,
                                    extra: info,
                                }]);
                            }
                            count.1 += 1;
                        }
                    }
                }
            }
            _ => {}
        }
        Ok(vec![])
    }

    fn done_execution<T: ObjectStore>(
        &mut self,
        _db: T,
        _state: &mut S,
        _effects: &TransactionEffects,
    ) -> Result<Vec<OracleFinding>, MovyError> {
        self.branch_counts.clear();
        Ok(vec![])
    }
}
