# Stage 12 (`PKG-59-VM-E3`): BCS `TransactionData::V1` PARALLAX `:9005` E2 Verification & Jetson CUDA-13.2 Sync (2026-11-28)

- **Agent:** `@neon-ober-vm-e3-28` (`gemini-4-neon-medium`, Slot 12C `PKG-59-VM-E3`)
- **Targets:**
  - GCP `shadow-control` (`shadow-511912`, `europe-west3-a`, IAP) — Local PARALLAX fork `127.0.0.1:9005` (`sui-fork/1.82.3-bf4073918ed3`, Mainnet Checkpoint `341905794`, Epoch `1302`)
  - Jetson Orin Nano (`or@192.168.178.36`, ARM64, CUDA 13.2 FP64 cuSPARSE)
- **Safety & Isolation:** Strictly Read-Only SQLite (`?mode=ro` + `PRAGMA query_only = ON`), `0` DB resets, `0` Mainnet transactions, `0` hardcoded `/tmp` or `/dev/shm` defaults, `0` fabricated `E3` findings.

---

## 1. Local Verifier Implementation & Unit Tests

- **Verifier:** [verify_e2_ptb_on_parallax_9005.py](file:///C:/Users/User/Desktop/Shadow1/scripts/ops/verify_e2_ptb_on_parallax_9005.py)
  - Pure HTTP/2 `grpc` wire codec for `sui.rpc.v2.LedgerService/{GetServiceInfo,GetObject}` (including `Owner.version` -> `initial_shared_version` extraction) and `sui.rpc.v2.TransactionExecutionService/SimulateTransaction`.
  - Deterministic unsigned BCS `TransactionData::V1` (`[0x00, 0x00]`) encoder with ULEB128, 32-byte Sui addresses, recursive `TypeTag`/`StructTag`, `CallArg::{Pure, SharedObject, ImmOrOwnedObject}`, `Command::MoveCall`, `PtbArgument`, funded local-fork sender (`0x0000...cafe`), `GasData`, and `TransactionExpiration::None`.
  - Real 149-byte BCS Pyth `PriceInfoObject` SUI/USD pricing and fail-closed sender `balance_changes` USD valuation (`e3_eligible = execution_status == "SUCCESS" and net_delta_usd > 100.0 and patched_zero_loss`).
- **Unit Tests:** [test_pkg59_e2_parallax_ptb_verifier.py](file:///C:/Users/User/Desktop/Shadow1/tests/test_pkg59_e2_parallax_ptb_verifier.py)
  - Executed `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m pytest -v tests/test_pkg59_e2_parallax_ptb_verifier.py`: **`7 passed in 0.82s`**.
  - Static check for SonarQube `S5443`/secrets/mainnet strings: **`0` matches**.

---

## 2. Live PARALLAX `:9005` On-Chain Object Resolution (`GetObject`)

- **Live Pyth 149B BCS SUI/USD Price (`0x801dbc2f...`):** **`$0.80864996`** (`source: live_149b_pyth_9005`)
- **SQLite Read-Only Counts (`/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3?mode=ro`):**
  - `raw_e2_rows`: `4` (`queue_id` `842`, `846`, `884`, `888`) -> `unique_e2_candidates`: **`3`** (`842`/`846` deduplicated)
  - `grounded_sat_witnesses_total`: `250` -> `extra_sat_witnesses_selected`: **`3`**

| Object Label | Object ID | Status | Lamport Version | `initial_shared_version` | Digest | Contents |
|---|---|---|---|---|---|---|
| `clock_0x6` | `0x0000...0006` | `found` | `1019403352` | `1` | `FuMyXVJPgUH2hr6URxfaV8dGwfuQmJp3FNRcaBsgqMtp` | `40 B` |
| `sui_system_0x5` | `0x0000...0005` | `found` | `1073020382` | `1` | `8zSnKbT5vM9JjmHBafirqcakwjjhHBaBtzuuP49GaN4x` | `40 B` |
| `pyth_package` | `0x8d97f1cd...565a9e` | `found` | `1` | `0` (pkg) | `4HVpLdfw8XQ6JMWy7e1ZvppZxtMqdXAgsBWRz4Ucu1Bg` | `0 B` |
| `pyth_state` | `0x1f931023...79e5b8` | `found` | `1064338720` | `17589382` | `13v6Yjhit9GyucF1DzwykdcWKY6mhhyTHKWYMGK8rPFN` | `242 B` |
| `pyth_sui_usd` | `0x801dbc2f...396c37` | `found` | `1064338720` | `20119534` | `CxxEPC8fJkexo5VJKgjKGDJiPB3zTcGgQYnWB41dDVCg` | `149 B` |
| `scallop_protocol_pkg` | `0xefe8b36d...92fddf` | `found` | `1` | `0` (pkg) | `3yu4aZ3dH1EHyXMT1Zthtiogz2bTUnGEdM9D3gh45HLa` | `0 B` |

---

## 3. Live `:9005` `SimulateTransaction` Receipts (`6` Candidates + `6` Coupled Patched Controls)

| # | Source / `queue_id` | Target (`protocol::module::fn`) | `package_digest` | `execution_status` | Move VM / gRPC Diagnostic | `gas_used_mist` | `net_delta_usd` | `patched_zero_loss` | `e3_eligible` |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `E2` (`842, 846`) | `Supra::rule::set_price` | `0x506a6f14...a5f321` | `GRPC_ERROR` | `INVALID_ARGUMENT: Dependent package not found on-chain` | `0` | `0.0` | `false` | **`false`** |
| 2 | `E2` (`884`) | `Switchboard::rule::assert_price_not_stale` | `0x08d79f4d...09e470` | `FAILURE` | `FunctionNotFound in command 0` | `1,988,000` | `-0.001608` | `true` | **`false`** |
| 3 | `E2` (`888`) | `Pyth::price_info::new_price_info_object` | `0x04e20ddf...d0ad91` | `FAILURE` | `ArityMismatch in command 0` | `1,988,000` | `-0.001608` | `true` | **`false`** |
| 4 | `SAT` (`SMT-...617`) | `pool::pool::repay_flash_loan` | `0x1eabed72...89b2fb` | `FAILURE` | `FunctionNotFound in command 0` | `1,988,000` | `-0.001608` | `true` | **`false`** |
| 5 | `SAT` (`SMT-...214`) | `pyth::pyth::update_single_price_feed` | `0x04e20ddf...d0ad91` | `FAILURE` | `ArityMismatch in command 0` | `1,988,000` | `-0.001608` | `true` | **`false`** |
| 6 | `SAT` (`SMT-...595`) | `pyth::pyth::create_price_feeds` | `0x04e20ddf...d0ad91` | `FAILURE` | `ArityMismatch in command 0` | `1,988,000` | `-0.001608` | `true` | **`false`** |

### Honest `E3` Assessment & Engineering Root Causes
- **Result:** **`0 / 6` candidates are `E3`-eligible** (`execution_success_count = 0`, `e3_eligible_count = 0`).
- **Verified Root Causes on Checkpoint `341905794`:**
  1. **Unindexed / Digest-as-Package (`Supra`):** `0x506a6f14...` is not an on-chain package object in the `:9005` RocksDB checkpoint.
  2. **Visibility / Upgrade Mismatch (`Switchboard`, `Cetus`):** `FunctionNotFound in command 0` indicates non-`public`/`entry` visibility or an upgraded package address where the symbol differs from the base package ID.
  3. **Full Typed PTB Argument Synthesis Needed (`Pyth`):** `ArityMismatch in command 0` proves the BCS `TransactionData::V1` framing and `initial_shared_version` (`Owner.version`) passed Sui transaction input validation and reached the Move VM, but the Move functions require exact ABI-typed multi-step PTB arguments (e.g., `HotPotato` / `PriceInfo` / VAA `vector<u8>`), not raw SMT model text.

---

## 4. Jetson Orin (`or@192.168.178.36`) `66e06e9a` Additive Sync & CUDA 13.2 Verification

- **Synced File:** `scripts/ops/run_jetson_cuda_leontief_worker.py` (`66e06e9a`) -> `or@192.168.178.36:/home/or/shadow1/scripts/ops/run_jetson_cuda_leontief_worker.py`
- **SHA-256 Readback (Local == Jetson):** `dace96ec50af9eb4602e3981f9619b49bc7a5152748768a28ad9759e4893fe38`
- **Command:** `cd /home/or/shadow1 && .venv/bin/python3 scripts/ops/run_jetson_cuda_leontief_worker.py --output-dir /home/or/shadow1/data/memory/shadow_ipc --json` *(note: CLI flag is `--output-dir`, not `--ipc-dir`)*
- **Verified CUDA 13.2 Telemetry:**
  - `status`: **`SUCCESS`**
  - `backend`: **`cuda_13_2_cusparse_fp64`** (`NVIDIA Jetson Orin Nano (ARM64, CUDA 13.2)`)
  - `row_count`: **`17`**
  - `all_guards_passed`: **`true`** (`rho_hat = 0.0`, `kappa_1 = 2.8043725776268014`, `min_x = 0.5`, `min_y = 1.0`, `primal_res_l1 = 0.0`, `adjoint_res_l1 = 0.0`)
  - `total_time_ms`: **`9.8036 ms`** (`primal: 9.2046 ms`, `adjoint: 0.3135 ms`, `sheaf: 0.2855 ms`)
  - Artifacts written: `leontief_atlas_priors.sbf` (`2,542 B`), `leontief_atlas_priors.arrow` (`16,266 B`), `jetson_gpu_telemetry.json`.
