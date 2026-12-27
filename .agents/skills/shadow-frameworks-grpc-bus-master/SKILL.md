---
name: shadow-frameworks-grpc-bus-master
description: Comprehensive operational manual for ALL SHADOW Sui Move verification frameworks, Rust controller (28 crates + monitor), Movy v0.0.4 (10 crates & 7 oracles), PARALLAX gRPC (:9002/:9005/:9006), sui-prover/Boogie, Triple-SMT (Z3+cvc5+Bitwuzla), Revela, Skry, MoveScanner, Knowdit, tree-sitter-move, Sui CLI, IPC buses, dependencies, and end-to-end dataflows (IN -> Caller -> Bus -> Out -> Next Decision).
---

# SHADOW Frameworks, gRPC, IPC Bus & Rust Controller Master Skill

Use this skill whenever operating, debugging, wiring, or testing **any Sui Move verification framework, Rust crate/module, gRPC simulation call, or IPC data bus** in Project SHADOW. For deep wire-level schemas and gRPC/SQLite/Arrow contracts, also load `references/bus-and-grpc-contracts.md` via `skills_read(name="shadow-frameworks-grpc-bus-master", relativePath="references/bus-and-grpc-contracts.md")`.

## 1. Hard Protection Laws & Non-Negotiables
- **`F-27` (28 Local Crates + `monitor`):** `bound_local_crates_count() == 28` (`16 crates/* + 7 crates_movy_adapted/* + 5 adapters/*`) + `pub mod monitor;` in `rust_controller/src/lib.rs` MUST NEVER be reduced or unlinked. No new Rust crates or `rust_controller/src/*.rs` modules without a real caller, unit test, and coordinator approval.
- **`F-28` (Zero-DB-Reset & Zero-Kill):** Never reset or delete `ladybug_cpg_v27.lbug`, archived `kuzu_*`, `asi_arch_memory.db`, `helix_graph_vector.sqlite3`, `cognee_feedback.json`, or Neo4j.
- **Zero Mainnet Transactions:** Strictly local forks (`127.0.0.1:9002`, `:9005`, `:9006`). Never sign or broadcast mainnet transactions.
- **Honest Evidence Discipline (`E1` / `E2` / `E3`):**
  - `E1`: Single-tool finding/candidate (e.g., MoveScanner, Skry, unconfirmed Movy seed).
  - `E2`: `>= 2` orthogonal witness families + Patched-Negative-Control (`patched_fp == 0`) + Copula Gate B (`>= 93.4615%`).
  - `E3`: Mainnet-checkpoint PARALLAX replay (`> $100` impact) + Patched-Control + independent read-only `@verifier` (HackenProof bounty additionally requires Testnet PoC).
  - Tri-state Non-Vacuity: `CONFIRMED_NON_VACUOUS | VACUOUS | UNCHECKED` — `UNCHECKED` NEVER promotes to `E2`/`E3`. Zero positive UCB rewards for Timeout, Error, Unavailable, NotApplicable, or Mock runs.

## 2. Canonical Live Topology & Framework Placement (2026-12-27)
| Node | Host / SSH | Role & Active Frameworks | Prohibited / Stale |
| :--- | :--- | :--- | :--- |
| **VM1 Primary** | `azureuser@172.191.172.47` (`vm1` / `shadow-azure-primary`) | `azure_primary_multirole`: `shadow-rust-controller`, `6× movy sui fuzz`, `shadow-movy-orchestrator`, `shadow-leontief-ucb-loop`, `shadow-formal-worker`, `shadow-static-decompile-loop`, LadybugDB CPG, RocksCache, PARALLAX `:9002/:9006`, exporter `:9101` | Never use old `20.91.202.61`, `40.90.237.97`, `20.55.83.42` |
| **VM2 Secondary** | `azureuser@20.121.136.17` (`vm2` / `shadowvm2`, `shadowvm2_key.pem`, always `ssh -n`) | `azure_heavy_verifier` (`MOVY_FUZZ_PROCS=0`): Triple-SMT (`Z3+cvc5+Bitwuzla`), `sui-prover` + `Boogie`, `Revela`, `Skry`, `MoveScanner`, `Knowdit`, LadybugDB CPG (`927k+` nodes), PARALLAX `:9002` (CP 341905794) + `:9006` (CP 341905796 differential), PTB verifier timer | Never use old `48.217.232.252`, `20.83.33.78`, GCP `shadow-511912` |
| **Jetson Orin** | `or@192.168.178.36` (`jetson`) | CUDA 13.2 FP64 `libcusparse` Sparse-Leontief worker (`shadow-jetson-leontief.timer`), unified RAM `7.31 GiB` hard cap `<= 5120 MiB` | Never exceed memory admission cap |
| **LAN-PC** | `ff@192.168.178.61` (updated from `.41`) | Docker Neo4j L3 (`127.0.0.1:17687`) + Cognee (`127.0.0.1:18011`) + OpenClaw/Antigravity host | Never use old `192.168.178.41` |

## 3. Complete Framework Matrix (Commands, Dependencies, Callers, Outputs & Traps)

Run the machine-checked dependency matrix first (read-only, zero mutations):
```bash
python scripts/ops/framework_dependency_matrix.py --check
```

| Framework | Binary & Source Path | Dependencies | Key CLI Commands / Entrypoints | Inputs (WHERE IN) | Outputs & Bus (WHERE OUT) | Known Pitfalls & Guards |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Movy v0.0.4** (`10` workspace crates: `movy`, `movy-fuzz`, `movy-replay`, `movy-sui`, `movy-analysis`, `movy-static-analysis`, `movy-types`, `movy-sui-stds`, `movy-aptos`, `movy-fork-tests`) | `/usr/local/bin/movy` · `external_frameworks/movy` (upstream BitsLabSec/movy v0.0.4, Sui v1.65.2-fuzz) | `sui`, PARALLAX `:9002/:9005`, RocksDB/env snapshot, `libz3` | `movy sui fuzz --flash-wrapper --pyth-vaa-prefix 504e415501000000 -r http://127.0.0.1:9005 --checkpoint 341905794 --include-functions <f> --extra-sources <oracle.move>`<br>`movy sui fuzz-one --trace`<br>`movy sui replay-seed -s <seed.json> -e <env.bin> -m <meta.json> --trace`<br>`movy sui test --trace`<br>`movy sui static-analysis`<br>`movy sui trace-tx`<br>`movy analysis export-repo-info / call-graph / type-graph` | `/dev/shm/shadow_ipc/movy_control_<target>.json`, `ipc_movy_control` SQLite rows, `shadow_oracle_<t>.move`, local `env.bin` + `fuzz_meta.json`, on-chain objects from `:9002/:9005` | `crashes/`, `queue/*.json`, `/dev/shm/shadow_ipc/tree_traces/*.tree.json`, `eval.jsonl`, SQLite repo-info (`movy_repo_info_graph_adapter.py`), `.dot` graphs | 1. **7 Native Oracles:** `ProceedsOracle`, `OverflowOracle`, `PrecisionLossOracle`, `TypedBugOracle`, `TypeConversionOracle`, `BoolJudgementOracle`, `InfiniteLoopOracle` — parse ALL 7, not only `crashes/`.<br>2. **ABI-Exact Hooks (`hooks.rs:118-176`):** `movy_pre_<fn>`/`movy_post_<fn>` MUST mirror exact `<T0,T1>` & arg types; strip `0xdeadbeef::*` hooks before `:9005` replay.<br>3. **Queue vs Objectives:** Movy v0.0.4 does NOT create `objectives/*.json`; when harvesting `queue/*.json`, MUST skip empty findings.<br>4. **Memory Guard:** Never leave `MemoryMax=infinity` on worker units. |
| **2. PARALLAX (`sui-fork-real`)** | `sui-fork-real` · `rust_controller/src/parallax_fork.rs` · `scripts/ops/verify_e2_ptb_on_parallax_9005.py` · `adapters/sui-simulation` | `sui`, local checkpoint snapshot (`/srv/shadow/ref/checkpoint_full`) | Tonic HTTP/2 gRPC `sui.rpc.v2.TransactionExecutionService/SimulateTransaction` & `LedgerService/GetObject` on `127.0.0.1:9002` (CP 341905794), `:9005`, `:9006` (CP 341905796 patched differential) | Unsigned BCS `TransactionData::V1` PTBs, 149B Pyth `PriceInfoObject`, `matched_coupling_partners` (cross-protocol), TreeTracer seeds | Deterministic state diff, gas/effects, balance delta (`Gate C > $100`), patched-negative control receipt (`patched_fp == 0`) -> `ipc_framework_observations` | 1. Fail-closed BCS TypeTag encoder: ANY invalid TypeTag MUST return `Err(...)`, never drop an arg silently.<br>2. Never invent fork provenance: `sui-fork-real` build hash & checkpoint seq must be pinned in receipts.<br>3. Always pass coupled partners for cross-protocol PTB replay (`exec_cross_ptb`). |
| **3. Asymptotic `sui-prover` + `Boogie`** | `sui-prover`, `boogie` · `external_frameworks/sui-prover` · `scripts/ops/run_sui_prover_verified_specs.py` · `adapters/sui-prover` | `z3`, `boogie` (check version 3.5.6 vs 3.5.8!), `.NET` runtime, Move 2024 sibling spec package | `sui-prover --path <spec_pkg> --verbose --timeout 60` (remove direct `Sui`/`MoveStdlib` git overrides from `Move.toml` — prover uses implicit deps!) | Move 2024 `#[mode(spec), ext(spec(prove, target = pkg::mod::fn))]` specs (`requires`/`ensures`/`clone!`) + `PropertySpec` compiled from `crates/property-backends` | Verified spec / Boogie counterexample -> `shadow_graph_feedback_loop.py` & `ipc_framework_observations` | Load companion native 21 KB skill via `skills_read(name="sui-prover")` for full Move 2024 spec syntax (`spec-reference.md`). Quarantine broken model specs cleanly (`model_specs_quarantine`); check `Move.lock` permissions (`0644`, never `0600`). |
| **4. Triple-SMT Racer (`Z3` + `cvc5` + `Bitwuzla`)** | `z3`, `cvc5`, `bitwuzla` · `scripts/real_dual_solver_smt_racer.py` · `rust_controller/src/{prover_smt.rs, invariant_synthesizer.rs}` · `crates_movy_adapted/movy-adapter-smt` | `z3`, `cvc5`, `bitwuzla` binaries | `python scripts/real_dual_solver_smt_racer.py --grounded-only` | `;; [BYTECODE_GROUNDED_SMT2]` `(set-logic QF_BV)` `(_ BitVec 256)` formulas from `/dev/shm/shadow_ipc/grounded_smt_queue/` & PUMA `move_rules.metta` | `sat_witness_<id>.json`, BCS-encoded 256-bit boundary seeds injected into Movy + independent second witness family for Gate B | 1. Only **bytecode-grounded** SMT2 theorems count (`--grounded-only`).<br>2. Same solver family twice = still 1 witness (Rule 5).<br>3. Check non-vacuity explicitly (`sat` on `precondition` AND `sat` on `precondition && !postcondition`) — never tautological! |
| **5. Revela Decompiler** | `revela` · `scripts/ops/revela_onchain_decompiler_bridge.py` · `adapters/decompiler` | `sui`, on-chain `.mv` bytecode | `revela -b <module.mv>` via `revela_onchain_decompiler_bridge.py` | On-chain Mainnet bytecode modules (V1 vs V2 upgrade history, closed-source packages) | Decompiled `.move` sources -> `MoveAstParser` / `tree-sitter-move` -> LadybugDB `UPGRADED_FROM` / `UPGRADES_TO` edges (`W2_VERSION_SKEW`) | Fails with `RC=101 BAD_MAGIC` on local `deadc0de` synthetic builds — filter synthetic fixtures before running Revela. |
| **6. Skry Datalog Analyzer** | `/usr/local/bin/skry` (`SKRY_NO_LLM=1`) · `scripts/ops/run_full_system_audit_6graphs_leontief_11frameworks.py` | `sui`, `tree-sitter-move` (`move.so`) | `SKRY_NO_LLM=1 skry <pkg_dir>` | Move packages + decompiled Revela `.move` sources | `.facts.md`, `capgraph.mmd`, `TAKES_CAP` / `WRITES_SHARED` / `GUARDS` facts -> LadybugDB CPG | Verify `move.so` (`tree-sitter-move`) is compiled on the target VM; ensure parsed facts actually write `TAKES_CAP`/`WRITES_SHARED` edges into LadybugDB (not just log files!). |
| **7. MoveScanner** | `/mnt/disks/shadow-data/bin/move-scanner` or `/usr/local/bin/move-scanner` · `rust_controller/src/main.rs` | `sui` | `move-scanner --path <pkg_dir>` (**CRITICAL: `--path`, NEVER `-p`!**) | Move source trees | 12 templates (`CAP-01..TIME-12`), CFG/dataflow hints -> `orthogonal_scan_summary.json` -> LadybugDB | Strictly **E1 prefilter only** (Rule-8 lint filtered); NEVER eligible as standalone E2/E3 witness. |
| **8. Knowdit** | `/usr/local/bin/knowdit` / `knowdit-parser` · `scripts/knowdit_rex_ityfuzz_graph_engine.py` | `sui`, Python fallback for Move v7 | `python scripts/knowdit_rex_ityfuzz_graph_engine.py` | Move v6 bytecode (native `knowdit-parser`) + Move v7 fallback (Move AST parser) | Function/repo graph & defect classes -> `/dev/shm/shadow_ipc`, Neo4j, Sophia III, LadybugDB | Move v7 bytecode is not natively supported by Rust `knowdit-parser` 1.1.3 — verify fallback path runs cleanly without silent empty output. |
| **9. Masked / Unavailable Tools** | `cvlm` (`scripts/cvlm_honest_wrapper.py`), `ityfuzz` (`UNKNOWN_VERSION`), `rex` (`binary: null`) | Missing Certora key/binary or upstream Move support | Keep masked (`unavailable=True`, `reward=0.0`) | None | Honest `UNCHECKED` / `NOT_APPLICABLE` | NEVER fabricate wrapper passes or award positive UCB reward. |

## 4. Rust Controller & 28 Local Crates Interface Map
Before touching `rust_controller/src/*.rs`, ALWAYS query the AST & wiring index first (3.5 ms, O(1), never load `main.rs` whole):
```bash
python scripts/indexing/build_worktree_ast_and_wiring_index.py --query <symbol> --table call_edges --limit 10 --json
```
- **Core Controller Modules (`rust_controller/src/`):**
  - `main.rs`: Thin orchestrator/dispatcher (NO monolith patches! Delegate to submodules).
  - `vm_execution_bridge.rs`: Spawns `movy`, `sui-prover`, `revela`, `skry`, `move-scanner`, `knowdit` with scoped flags.
  - `parallax_fork.rs`: Tonic gRPC `sui.rpc.v2` client + recursive BCS `TransactionData::V1` builder + Pyth 149B reader.
  - `prover_smt.rs` & `invariant_synthesizer.rs`: `QF_BV256` grounded theorem generator + PUMA rule consumer.
  - `kuzu_cache.rs`: Lock-free Zero-JSON Apache Arrow IPC v2 reader (`lbug_l2_w1_w10.arrow` / `kuzu_l2_w1_w10.arrow`).
  - `bandit_policy.rs`, `scheduler.rs`, `scheduler_mmode.rs`, `search_space_4d.rs`, `search_planner.rs`: Discounted-UCB1 (`gamma=0.95/0.98`, 15% exploration reserve) + 4D/10D MAP-Elites + Beam planner + Cognee ECL penalties.
  - `storage_router.rs` & `dual_graph.rs`: Reads SQLite/Arrow IPC bus (`ipc/shadow_ipc_bus.sqlite3`), HelixDB 4096-bit HDC, Sophia III, Dual-Graph auto-combos.
  - `validation_gate.rs`, `result_schema.rs`, `mission_filter.rs`, `offline_poc_bundle.rs`: Anti-FP Gate A/B/C/D, RFC-8785 + SHA-256 `canonical_finding_key`, BLAKE3 artifact digest, Sophia negative-episode filtering.
  - `monitor.rs` (`F-27` protected!): Prometheus `:9101` telemetry & health metrics.
- **Verification Guards (MANDATORY after any Rust/framework edit):**
  ```bash
  python scripts/release/gitops_guard.py check-protection
  cargo test --manifest-path rust_controller/Cargo.toml --lib
  ```

## 5. End-to-End 8-Link Dataflow (`IN -> CALLER -> BUS -> OUT -> NEXT DECISION`)
Every framework integration MUST prove all 8 links with real readbacks (no "process started" claims):
1. **Source** (On-chain bytecode/Move source/checkpoint `:9002/:9006`)
2. **Caller** (`rust_controller` arm / `movy_dual_solver_sync_orchestrator.py` / `shadow_graph_feedback_loop.py`)
3. **Input** (Targeted `--include-functions`, `movy_control_<target>.json`, grounded `.smt2`, `TransactionData::V1`)
4. **Execution** (Movy / PARALLAX gRPC / `sui-prover` / Triple-SMT / Revela / Skry / MoveScanner / Knowdit)
5. **Normalized Output** (`NormalizedExecutionResult`, TreeTracer JSON, SAT witness JSON, verified spec / PTB receipt)
6. **Writer** (`ladybug_graph_engine.py`, `shadow_graph_feedback_loop.py`, `ipc_framework_observations` SQLite WAL + Arrow IPC)
7. **Reader** (`rust_controller/src/{kuzu_cache.rs, storage_router.rs, bandit_policy.rs}`, `unified_math_prob_core.py`)
8. **Next Decision** (Measurably changed Leontief/UCB1 priority rank, next `ipc_movy_control` combination, or Gate-B second-witness dispatch on VM2).
