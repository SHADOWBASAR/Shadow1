//! `movy_adapter_oracles`: Extended Move Bytecode & TreeTracer Oracles (`M1..M8` / `P1..P8`).
//!
//! Extends Movy v0.0.4's native oracles with:
//! - Move 2024 `--extra-sources` module generator (`0xdeadbeef::oracle::crash_because`, `MovyContext`)
//! - `InfiniteLoopOracle` true back-edge filter (`dst_pc < src_pc && !(module == "wit_table" && func == "new" && dst_pc == 1)`)
//! - Extended Move Bytecode defect kinds `M1..M8`.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum ExtendedMovyOracleKind {
    M1SignedTickTruncation,
    M2ZeroBorrowRationalDiv0,
    M3FixedPoint32MulOverflow,
    M4UncheckedU128ToU64Downcast,
    M5SubCentOraclePriceTruncation,
    M6OrphanedDynamicObjectField,
    M7OrderbookGhostLockDesync,
    M8HotPotatoReceiptPoolMismatch,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OracleViolationEvent {
    pub kind: ExtendedMovyOracleKind,
    pub package_id: String,
    pub module_name: String,
    pub function_name: String,
    pub bytecode_offset: u16,
    pub abort_code: Option<u64>,
    pub description: String,
}

/// Generates a Move 2024 autonomous oracle module for Movy's `--extra-sources` argument.
pub fn generate_extra_sources_oracle_module(custom_check_body: Option<&str>) -> String {
    let extra_body = custom_check_body.unwrap_or(
        "    public fun verify_state(_ctx: &MovyContext) {\n        // Default autonomous oracle hook\n    }"
    );

    format!(
r#"// Generated Move 2024 Autonomous Oracle for Movy v0.0.4
module 0xdeadbeef::oracle {{
    public struct MovyContext has drop {{
        epoch: u64,
        sender: address,
    }}

    public fun crash_because(code: u64): ! {{
        abort code
    }}

    public fun assert_or_crash(condition: bool, code: u64) {{
        if (!condition) {{
            crash_because(code);
        }}
    }}

{}
}}
"#,
        extra_body
    )
}

/// Filter for `InfiniteLoopOracle` detecting true back-edges in CFG execution.
/// Specifically filters out the known compiler idiom in `wit_table::new` at `dst_pc == 1`.
pub fn is_true_back_edge(src_pc: usize, dst_pc: usize, module: &str, func: &str) -> bool {
    dst_pc < src_pc && !(module == "wit_table" && func == "new" && dst_pc == 1)
}

#[derive(Debug, Clone, Default)]
pub struct InfiniteLoopOracle {
    pub back_edge_threshold: usize,
    pub seen_back_edges: usize,
}

impl InfiniteLoopOracle {
    pub fn new(threshold: usize) -> Self {
        Self {
            back_edge_threshold: threshold,
            seen_back_edges: 0,
        }
    }

    pub fn record_branch(&mut self, src_pc: usize, dst_pc: usize, module: &str, func: &str) -> bool {
        if is_true_back_edge(src_pc, dst_pc, module, func) {
            self.seen_back_edges += 1;
            self.seen_back_edges >= self.back_edge_threshold
        } else {
            false
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_generate_extra_sources_oracle_module() {
        let code = generate_extra_sources_oracle_module(None);
        assert!(code.contains("module 0xdeadbeef::oracle"));
        assert!(code.contains("public struct MovyContext has drop"));
        assert!(code.contains("crash_because(code: u64): !"));
        assert!(code.contains("assert_or_crash(condition: bool, code: u64)"));
    }

    #[test]
    fn test_infinite_loop_oracle_back_edge_filter() {
        // Normal loop back-edge: dst_pc < src_pc -> true
        assert!(is_true_back_edge(10, 2, "my_module", "loop_func"));

        // Forward branch: dst_pc >= src_pc -> false
        assert!(!is_true_back_edge(2, 10, "my_module", "loop_func"));

        // Known false positive idiom: wit_table::new at dst_pc == 1 -> filtered out (false)
        assert!(!is_true_back_edge(5, 1, "wit_table", "new"));

        // Other function in wit_table -> not filtered
        assert!(is_true_back_edge(5, 1, "wit_table", "other_fn"));
    }

    #[test]
    fn test_oracle_violation_event_and_state() {
        let mut oracle = InfiniteLoopOracle::new(3);
        assert!(!oracle.record_branch(10, 2, "m", "f"));
        assert!(!oracle.record_branch(10, 2, "m", "f"));
        // 3rd back-edge hits threshold
        assert!(oracle.record_branch(10, 2, "m", "f"));

        let event = OracleViolationEvent {
            kind: ExtendedMovyOracleKind::M6OrphanedDynamicObjectField,
            package_id: "0x123".to_string(),
            module_name: "market".to_string(),
            function_name: "delete_pool".to_string(),
            bytecode_offset: 42,
            abort_code: Some(999),
            description: "Orphaned child DOF detected on delete(UID)".to_string(),
        };
        let serialized = serde_json::to_string(&event).expect("must serialize");
        assert!(serialized.contains("M6OrphanedDynamicObjectField"));
    }
}
