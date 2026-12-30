# SHADOW Wire-Level IPC Bus, gRPC & Cross-Node Contracts

Companion reference for `shadow-frameworks-grpc-bus-master`. Read via `skills_read(name="shadow-frameworks-grpc-bus-master", relativePath="references/bus-and-grpc-contracts.md")`.

## 1. Bus 1 — Shared SQLite WAL Control & Observation Bus (`ipc/shadow_ipc_bus.sqlite3`)
- **Mode:** `PRAGMA journal_mode=WAL;`, STRICT schema, atomic transactions, immutable per deterministic `run_id`.
- **Key Tables & Contracts:**
  - `ipc_framework_observations`: Written by `scripts/ops/shadow_graph_feedback_loop.py` and verifiers. Carries `run_id`, `content_digest` (strictly distinct from `run_id`), `framework_name`, `target_function`, `reward_class` (`UNPROVEN` -> `observed_delta = 0.0`! Never fabricate positive reward), `witness_family`, `patched_control_passed`.
  - `ipc_movy_control`: Generation-bound Leontief/UCB1 target assignments (`generation_id`, `write_seq`, `checkpoint_seq`, `target_protocol`, `boosted_functions`, `steering_mode`). Written atomically by Python math/feedback loop; consumed by `rust_controller` and `scripts/movy_dual_solver_sync_orchestrator.py`.
  - `reader_receipts`: Written by verified readers (`pkg148-live-planner-*`, `rust_controller`) proving `generation_id` parity, `sequences_differ`, `mean_boosted_rank_delta`, and `verified = 1`.
- **Cross-Node SQLite Bridge (VM1 `.47` <-> VM2 `.17`):**
  - Transfers VM1 E1 candidates (`Movy` queue/crash seeds) to VM2 Heavy Verifier (`sui-prover`, `Skry`, `Triple-SMT`, `PARALLAX :9002/:9006`) so Gate B receives a true **second orthogonal witness family** (resolving the 64/68 Gate-B bottleneck).

## 2. Bus 2 — Zero-Copy Apache Arrow IPC v2 & `/dev/shm/shadow_ipc/`
- **Atomic Publisher Contract (`edge_memory/ladybug_graph_engine.py` & `scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py`):**
  1. Acquire private `0o700` file lock under `.locks/`.
  2. Write temporary file in same directory -> `flush()` + `os.fsync()`.
  3. Atomic `os.replace(tmp, final_path)` so `rust_controller/src/kuzu_cache.rs` NEVER observes partial bytes.
  4. Bind `content_sha256` to the exact immutable bytes read once (CR3 hardening).
- **Canonical Files in `/dev/shm/shadow_ipc/`:**
  - `lbug_l2_w1_w10.arrow` & `kuzu_l2_w1_w10_index.json` (`W1..W11` structural vulnerability hits from LadybugDB L2 -> Rust `kuzu_cache.rs`).
  - `movy_control_<target>.json` (live cognition hook polled by `movy-fuzz/src/operations/sui_fuzz.rs` every 50 cycles: `function_scores`, `magic_numbers`, `sequence_hooks`, `ptb_commands`, `kuzu_hints`).
  - `grounded_smt_queue/*.smt2` (bytecode-grounded `QF_BV256` theorems -> `real_dual_solver_smt_racer.py` -> `sat_witness_*.json`).
  - `tree_traces/*.tree.json` (`Movy TreeTracer` hierarchical call & value trees -> `parallax_fork.rs` & `InfiniteLoopOracle`).
  - `oracles/shadow_oracle_<t>.move` (dynamically generated Move ABI hooks passed via `--extra-sources`).

## 3. Bus 3 — PARALLAX Tonic HTTP/2 gRPC (`sui.rpc.v2`)
- **Endpoints (Localhost Loopback ONLY — Zero Mainnet TX):**
  - `http://127.0.0.1:9002` — Pinned primary checkpoint fork (`CP 341905794` on VM1/VM2).
  - `http://127.0.0.1:9005` — Secondary / fuzz RPC fork endpoint (`movy sui fuzz -r http://127.0.0.1:9005`).
  - `http://127.0.0.1:9006` — Patched-control / upgrade differential checkpoint fork (`CP 341905796`).
- **RPC Calls Used (`rust_controller/src/parallax_fork.rs` & `scripts/ops/verify_e2_ptb_on_parallax_9005.py`):**
  - `sui.rpc.v2.TransactionExecutionService/SimulateTransaction`: Executes unsigned BCS `TransactionData::V1` PTB; returns effects, balance changes, events, abort location, gas.
  - `sui.rpc.v2.LedgerService/GetObject` / `BatchGetObjects`: Hydrates `SharedObject` initial versions, Dynamic Object Fields (DOF) from `/srv/shadow/ref/checkpoint_full`, and 149-byte Pyth `PriceInfoObject` feeds.
- **Admission Manifest Check (Rule 10 — Never Substitute File Size for Completeness):**
  - Every `env.bin` + `fuzz_meta.json` must pin: checkpoint, epoch, epoch_timestamp_ms, Original/Published Package IDs & digests, Shared/Owned object IDs & Lamport versions, DOF children, Clock `0x6`, Pyth/Supra/xOracle feeds, empty `unresolved_dependencies`, BLAKE3/SHA-256 integrity hash. Missing required objects -> `STATE_INCOMPLETE_REJECTED`.

## 4. Bus 4 — Jetson CUDA 13.2 FP64 Leontief Priors (`leontief_atlas_priors.{sbf,json}`)
- **Producer:** `or@192.168.178.36` (`edge_memory/run_jetson_cuda_leontief_worker.py` + `edge_memory/sync_jetson_leontief_cross_node.py`).
- **Contract:** Strict `generation_id` + `checkpoint_seq` binding; `primal_rel_l1`, `adjoint_rel_l1` residuals verified (`< 1e-12` in FP64); fail-closed `_blend_jetson_priors_arrow` rejects stale or mismatched generations.
