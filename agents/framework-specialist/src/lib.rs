//! Framework Specialist Agent Module: Tool-Logic Telemetry Inspector & Counterexample Translator.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct FrameworkDiagnostic {
    pub tool_name: String,
    pub logic_valid: bool,
    pub diagnostic_summary: String,
    pub recommended_harness_repair: Option<String>,
}

pub struct FrameworkSpecialist;

impl FrameworkSpecialist {
    pub fn inspect_movy_trace(trace_log: &str) -> FrameworkDiagnostic {
        if trace_log.contains("crash_because") || trace_log.contains("19260817") {
            FrameworkDiagnostic {
                tool_name: "movy_fuzz".into(),
                logic_valid: true,
                diagnostic_summary: "Confirmed invariant violation triggered via oracle crash".into(),
                recommended_harness_repair: None,
            }
        } else if trace_log.contains("MISSING_HARNESS_HELPER") || trace_log.contains("unresolved import") {
            FrameworkDiagnostic {
                tool_name: "movy_fuzz".into(),
                logic_valid: false,
                diagnostic_summary: "Compilation failure: missing harness helper or module dependency".into(),
                recommended_harness_repair: Some("Inject missing helper via --extra-sources".into()),
            }
        } else if trace_log.contains("infinite loop") || trace_log.contains("cycle limit exceeded") {
            FrameworkDiagnostic {
                tool_name: "movy_fuzz".into(),
                logic_valid: true,
                diagnostic_summary: "Infinite loop / cycle limit trigger detected in execution trace".into(),
                recommended_harness_repair: None,
            }
        } else {
            FrameworkDiagnostic {
                tool_name: "movy_fuzz".into(),
                logic_valid: true,
                diagnostic_summary: "Normal execution completed without triggered violations".into(),
                recommended_harness_repair: None,
            }
        }
    }

    pub fn inspect_smt_log(solver_output: &str) -> FrameworkDiagnostic {
        let trimmed = solver_output.trim();
        if trimmed.starts_with("sat") {
            FrameworkDiagnostic {
                tool_name: "smt_solver".into(),
                logic_valid: true,
                diagnostic_summary: "Satisfiable counterexample found by SMT solver".into(),
                recommended_harness_repair: None,
            }
        } else if trimmed.starts_with("unsat") {
            FrameworkDiagnostic {
                tool_name: "smt_solver".into(),
                logic_valid: true,
                diagnostic_summary: "Unsatisfiable: property holds within bounded search space".into(),
                recommended_harness_repair: None,
            }
        } else {
            FrameworkDiagnostic {
                tool_name: "smt_solver".into(),
                logic_valid: false,
                diagnostic_summary: format!("SMT solver error or timeout: {trimmed}"),
                recommended_harness_repair: Some("Refine bitvector width or add solver timeout flags".into()),
            }
        }
    }

    pub fn inspect_prover_output(prover_log: &str) -> FrameworkDiagnostic {
        if prover_log.contains("vacuous") || prover_log.contains("precondition is false") {
            FrameworkDiagnostic {
                tool_name: "sui_prover".into(),
                logic_valid: false,
                diagnostic_summary: "Vacuous proof detected: preconditions are contradictory".into(),
                recommended_harness_repair: Some("Remove contradictory 'requires' clauses".into()),
            }
        } else if prover_log.contains("Postcondition violated") || prover_log.contains("assertion failed") {
            FrameworkDiagnostic {
                tool_name: "sui_prover".into(),
                logic_valid: true,
                diagnostic_summary: "Formal verification counterexample: postcondition violated".into(),
                recommended_harness_repair: None,
            }
        } else {
            FrameworkDiagnostic {
                tool_name: "sui_prover".into(),
                logic_valid: true,
                diagnostic_summary: "Prover run completed successfully".into(),
                recommended_harness_repair: None,
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_inspect_movy_trace_oracle_crash() {
        let trace = "Execution trace: call 0xdeadbeef::oracle::crash_because(19260817) at pc 42";
        let diag = FrameworkSpecialist::inspect_movy_trace(trace);
        assert!(diag.logic_valid);
        assert!(diag.diagnostic_summary.contains("Confirmed invariant violation"));
    }

    #[test]
    fn test_inspect_smt_log_sat_and_unsat() {
        let sat_log = "sat\n(model\n  (define-fun x () (_ BitVec 256) #x00000001)\n)";
        let diag_sat = FrameworkSpecialist::inspect_smt_log(sat_log);
        assert!(diag_sat.logic_valid);
        assert!(diag_sat.diagnostic_summary.contains("Satisfiable counterexample"));

        let unsat_log = "unsat";
        let diag_unsat = FrameworkSpecialist::inspect_smt_log(unsat_log);
        assert!(diag_unsat.logic_valid);
        assert!(diag_unsat.diagnostic_summary.contains("Unsatisfiable"));
    }

    #[test]
    fn test_inspect_prover_vacuous_proof() {
        let vacuous_log = "Error: vacuous verification detected, precondition is false in spec";
        let diag = FrameworkSpecialist::inspect_prover_output(vacuous_log);
        assert!(!diag.logic_valid);
        assert!(diag.diagnostic_summary.contains("Vacuous proof detected"));
        assert!(diag.recommended_harness_repair.is_some());
    }
}
