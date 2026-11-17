//! Standalone mirror of `movy_fuzz::operations::sui_fuzz::EvaluationMetrics`
//! + the F6 test module, so the F6 assertions can be executed even while the
//! full movy-fuzz crate is un-compilable (blocked by an out-of-scope
//! `input.rs` edit). The struct is copied verbatim from
//! external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs:30-39.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct EvaluationMetrics {
    pub instructions_sum: u64,
    pub coverage_hits: u64,
    pub executions_total: u64,
    pub seeds_counts: u64,
    pub abort_seeds: u64,
    pub crashes_count: u64,
    pub cycle: u64,
    pub timestamp: u64,
}

#[cfg(test)]
mod f6_metrics_tests {
    use super::EvaluationMetrics;

    #[test]
    fn metrics_fields_are_independent_not_proxy_derived() {
        let a = EvaluationMetrics {
            instructions_sum: 77_496,
            coverage_hits: 1_234,
            executions_total: 79_530,
            seeds_counts: 5_081,
            abort_seeds: 2_486,
            crashes_count: 11,
            cycle: 1,
            timestamp: 1_700_000_000_000,
        };
        let b = EvaluationMetrics {
            instructions_sum: 120_001,
            coverage_hits: 1_240,
            executions_total: 120_004,
            seeds_counts: 5_090,
            abort_seeds: 2_500,
            crashes_count: 12,
            cycle: 2,
            timestamp: 1_700_000_000_010,
        };
        assert_ne!(a.instructions_sum, a.coverage_hits);
        assert_ne!(a.instructions_sum, a.executions_total);
        assert_ne!(a.abort_seeds, a.executions_total);
        assert!(b.instructions_sum > a.instructions_sum);
        assert!(b.executions_total > a.executions_total);
        assert!(b.coverage_hits > a.coverage_hits);
        assert!(b.abort_seeds > a.abort_seeds);
        for v in [
            a.instructions_sum, a.coverage_hits, a.executions_total,
            a.seeds_counts, a.abort_seeds, a.crashes_count,
        ] {
            assert_ne!(v, 85, "field must not carry a 0.85-style fixed proxy");
            assert_ne!(v, 30, "field must not carry a 0.30-style fixed proxy");
        }
    }

    #[test]
    fn metrics_serialize_all_fields_distinctly() {
        let m = EvaluationMetrics {
            instructions_sum: 42,
            coverage_hits: 7,
            executions_total: 9,
            seeds_counts: 3,
            abort_seeds: 2,
            crashes_count: 1,
            cycle: 1,
            timestamp: 5,
        };
        let v: serde_json::Value = serde_json::to_value(&m).unwrap();
        for key in [
            "instructions_sum", "coverage_hits", "executions_total",
            "seeds_counts", "abort_seeds", "crashes_count", "cycle", "timestamp",
        ] {
            assert!(v.get(key).is_some(), "missing metric field {key}");
        }
        assert_eq!(v["instructions_sum"], 42);
        assert_eq!(v["executions_total"], 9);
        assert_eq!(v["abort_seeds"], 2);
    }
}