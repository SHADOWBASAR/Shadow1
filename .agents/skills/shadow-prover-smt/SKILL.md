---
name: shadow-prover-smt
description: Activate when authoring Move 2024 formal specifications for Asymptotic sui-prover + Boogie orQF_BV256 formulas for the Z3 + cvc5 dual-solver racer.
---

# SHADOW Asymptotic `sui-prover` + Boogie & `Z3/cvc5` `QF_BV256` Skill

## Scope & Core Assets (`external_frameworks/sui-prover`, 5 Crates, 1,495 `pub fn`s)
1. **Mandatory Reference Docs Inside Repo (Read On-Demand!):**
   - `external_frameworks/sui-prover/skills/sui-prover/SKILL.md`
   - `external_frameworks/sui-prover/skills/sui-prover/spec-reference.md`
   - Official Move spec packages: `external_frameworks/sui-prover/packages/{prover,sui-prover,sui-specs}` & `prover-core-libs/specs/move-stdlib`.
2. **High-Precision CLI Flags (Never Run Blind Package-Wide Timeouts!):**
   - `sui-prover --path <pkg_dir> --functions <fn_name> --explain --split-paths --use_array_theory --skip-fun-no-abort --skip-spec-no-abort --timeout 45`
   - Use `--dump-bytecode`, `--generate-only`, `--keep-temp` when exporting stackless bytecode / `.bpl` into Kùzu CPG or SMT analysis.
3. **Zero-Tautology Invariant Law (`vm_execution_bridge.rs:1508-1631`):**
   - NEVER generate vacuous `ensures(result >= 0)` on unsigned `u64/u256` or `requires(x > 0) -> ensures(x > 0)`.
   - Bind `#[ext(spec(prove, target = pkg::mod::fn))]` directly to protocol conservation laws: LP share/reserve monotonicity, flash-loan fee non-decrease, Pyth `PriceInfoObject` timestamp freshness & confidence bounds, and `checked_shlw` bitshift bounds.
4. **Dual-Solver `QF_BV256` Contract (`real_dual_solver_smt_racer.py` & `main.rs:5055-5078`):**
   - Every formula in `/dev/shm/shadow_ipc/grounded_smt_queue/*.smt2` MUST carry `;; [BYTECODE_GROUNDED_SMT2]`, `source_sha256`, `target_module::target_function`, and identical `formula_sha256` verified by both `z3 -smt2` and `cvc5 --lang smt2`.
   - Enforce tri-state non-vacuity (`CONFIRMED_NON_VACUOUS` | `VACUOUS` | `UNCHECKED` — missing solver/spec is NEVER `True`!).
