---
name: shadow-movy-fuzzer
description: Activate when working on Movy v0.0.4 fuzzing, static-analysis, trace-tx, replay-seed, ABI hooks, or the 7 Sui oracles in external_frameworks/movy and rust_controller.
---

# SHADOW Movy v0.0.4 Sovereign Fuzzer & Static-Analysis Skill

## Scope & Defensive Boundary
- **Defensive isolated verification ONLY:** Run `movy` strictly against local corpora (`data/corpus/`) and isolated local forks (`127.0.0.1:9002` / `127.0.0.1:9005`). Never execute transactions on public mainnet.
- **Query AST/Callers first (<300 tokens):** `python scripts/ops/sync_swarm_and_architecture_memory.py --query "movy"` and check `docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json` (`FW-MOVY-CORE`).

## Architecture (`external_frameworks/movy`, 10 Crates, 488 `pub fn`s / 1,115 Fns)
1. **Targeted Scope Flags (CRITICAL — Always Scope High-Value Targets!):**
   - Pass `--include-functions <pkg::mod::fn>`, `--include-modules <pkg::mod>`, `--include-packages <pkg>`, `--include-types <type>`, `--onchain-fallback`, and `--unpublished-dependencies` from Kùzu/Leontief/Atlas target selection instead of blind full-package fuzzing.
2. **All 7 Native Sui Oracles (`crates/movy-fuzz/src/oracles/sui/*`):**
   - `ProceedsOracle` (`!has_testing_mint`), `OverflowOracle`, `PrecisionLossOracle`, `TypedBugOracle`, `TypeConversionOracle`, `BoolJudgementOracle`, `InfiniteLoopOracle`.
   - Ensure `rust_controller/src/main.rs:2194` parses all 7 oracle signals (not only `TypedBugOracle` / crash files).
3. **ABI-Exact Hook Contract (`crates/movy-fuzz/src/mutators/sequence/hooks.rs:118-176`):**
   - `movy_pre_<fn>` and `movy_post_<fn>` in `--extra-sources` MUST mirror the exact type parameters `<T0, T1>` and parameter list (`&mut Pool<T0, T1>`, `&Clock`, etc.) of the target function, otherwise `hooks.rs:131` skips the hook!
   - Always strip synthetic `0xdeadbeef::*` hook calls (`strip_hooks_only`) before replaying candidate seeds on `:9005`.
4. **Transitive Dependency Closure (`movy-static-analysis/src/sui/common.rs:114-125` & `movy-sui/src/database/env.rs:1001-1117`):**
   - Resolve full module-granular `immediate_dependencies()` from local snapshot/`:9005` before building `move-model` to prevent `model.rs:1706` panics.
