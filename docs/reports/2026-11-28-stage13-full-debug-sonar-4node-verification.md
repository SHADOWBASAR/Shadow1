# Stage 13 Verification Report — Live `:9005 --debug` Replay, SonarQube PR #3, CI & 4-Node Rollout (`fe5078c6`)

- **Date (UTC):** `2026-11-28`
- **Commit Verified:** `fe5078c6abc8550afc8f62732a1e2c10623a8aa0` (`feat/movy-01-06-integration`)
- **Lead Agent:** `@neon-ober-live-final-28` (`gemini-4-neon-medium`)
- **Subagent:** `@hydro-jetson-azure-28` (`gemini-4-hydrogen-medium`, capsule: [`hydro-sub-jetson-azure-28.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/members/hydro-sub-jetson-azure-28.json))
- **OpenClaw Health (`127.0.0.1:18790/health`):** `{"ok":true,"status":"live"}`

---

## 1. Executive Summary (4-Node & Quality Gates)

| Target / Gate | Status | Key Verified Evidence |
|---|---|---|
| **GCP `shadow-control`** (`shadow-511912`, `europe-west3-a`) | **PASS** | `Shadow1_release` & `Shadow1` at `fe5078c6`; release build 2m08s; atomic install to `/usr/local/bin/shadow-rust-controller` (backup `.bak-6f45d4a2`); `shadow-rust-controller.service` + `shadow-movy-orchestrator.service` `active`; `asi_arch_memory.db` `User:User` (`6,995,968 B`); `0` `readonly database` errors in last 200 log lines; live `[LiveRecombiner]` & `sheaf_tension_hotspots.json` (`5,724 B`). |
| **Live `:9005 --debug` Replay** | **DIAGNOSED (Honest E3=0)** | `mainnet` fork (`sui-fork/1.82.3-bf4073918ed3`, `epoch=1302`, `cp=341905794`, `SUI=$0.80864996` via `live_149b_pyth_9005`). ABI scan: `1,026` files / `14,136` functions. `8` targets simulated (`5` unique E2 + `3` extra SAT witnesses): `0` execution success, `0` E3 eligible, `net_delta_usd=0.0`. Exact per-command failure causes captured below. |
| **Azure VM (`40.90.237.97`)** | **PASS** | `/opt/shadow/current -> /opt/shadow/releases/fe5078c6` (rollback: `6f45d4a2`); release build via `/srv/shadow/build_cache/rm28-movy-target`; all 4 services `active` (`shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-prometheus-exporter`, `shadow-arcadedb`); `/` 59% (`12G` avail), RAM avail `60,490 MB`, load `2.2`; `:9101/dataflow` SBF/Arrow 17 rows, `ig_per_sec=0.2017`; `shadow_oracle_mutation_generation_max 23`. |
| **Jetson Orin (`192.168.178.36`)** | **PASS** | `88` files synced via `sync_to_jetson.py --sync-only`; CUDA 13.2 `cuda_13_2_cusparse_fp64` run `SUCCESS` (`17` rows, `all_guards_passed=true`, `total_time_ms=14.43`, `sbf=2542B`, `arrow=16266B`); systemd user timer `shadow-jetson-leontief.timer` (`active`, `enabled`, `Linger=yes`, every 5 min) verified with `status=0/SUCCESS`. |
| **Local PC (`OpenClaw`)** | **PASS** | `http://127.0.0.1:18790/health` -> `{"ok":true,"status":"live"}`. |
| **GitLab 5-Stage CI (`#3126826044`, iid 81)** | **PASS** | All 5 jobs `success` in `221s` on `fe5078c6`. |
| **GitHub Actions CI (`#46157648781`)** | **PARTIAL FAIL (1/173 Pytest)** | `rust-movy-adapters` PASS (27s), `rust-controller` PASS (1m46s), `rust-workspace` PASS (23s); `python` `172/173` PASS, `1` FAIL: `tests/test_v11_dataflow_domain_openclaw.py::test_hardware_mesh_probe_logic` (`fallback_usb.ip` is `None` vs expected `'10.42.0.61'`). |
| **SonarQube PR `#3` (`fe5078c6`)** | **QG OK (1 Issue, 1 Blocker SCA)** | Quality Gate `OK` (`bugs: 0`, `vulnerabilities: 0`, `codeSmells: 1`). Original `16` issues -> **0 remaining**; `1` new `MAJOR` issue (`python:S8495`) in `verify_e2_ptb_on_parallax_9005.py:565`. Security Hotspots: `0`. SCA: `201` total, `MAL-2025-21003` (`pkg:npm/fs@0.0.1-security`, `BLOCKER`) still present in `external_frameworks/sui-lending-protocol/pnpm-lock.yaml`. |

---

## 2. GCP `shadow-control` Deploy, Live Readback & `:9005 --debug` Replay

### 2.1 Rollout & Service Health
- Repos updated to `fe5078c6`: `/mnt/disks/shadow-data/Shadow1_release` and `/mnt/disks/shadow-data/Shadow1`.
- Release build: `cargo build --release -j 4 --manifest-path rust_controller/Cargo.toml` -> `Finished release profile [optimized] target(s) in 2m 08s`.
- Atomic install: `/usr/local/bin/shadow-rust-controller` updated from `rust_controller/target/release/shadow-rust-controller` (rollback backup at `/usr/local/bin/shadow-rust-controller.bak-6f45d4a2`).
- Services after targeted restart:
  - `shadow-rust-controller.service`: `active`
  - `shadow-movy-orchestrator.service`: `active`
- DB ownership preserved:
  - `/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db`: `-rw-r--r-- 1 User User 6995968`
  - `/mnt/disks/shadow-data/Shadow1_release/data/memory/asi_arch_memory.db`: `-rw-r--r-- 1 User User 6995968`
- Log check (`/mnt/disks/shadow-data/shadow-rust-controller.log`):
  - `readonly database` occurrences in last 200 lines: **`0`**
  - Live `[LiveRecombiner]` active (`target=deepbook`, `slug=suilend_lending_market_deepbook_pool_version_skew_t3_g0`, `tier=T3_CROSS_PROTOCOL_FLASH_PTB`, `tension=3.895`, `adjoint=2.583`, writing `/dev/shm/shadow_ipc/oracles/shadow_oracle_deepbook_*.move`).
  - `/dev/shm/shadow_ipc/sheaf_tension_hotspots.json`: present (`5,724 B`, `User:User`).
- `:9101/dataflow`: `schema_version=shadow.dataflow.v1`, `sbf.present=true`, `magic_valid=true`, `checkpoint_seq=341905794`, `row_count=17`, `total_bytes=2542` (top priors: `cetus-clmm`, `deepbook-v3`, `navi-prime`, `turbos-finance`, `kriya-dex`), `arrow.present=true`.
- `:9101/metrics` excerpt: `shadow_movy_status{target="deepbook"} 1`, `shadow_movy_executions_total{target="deepbook"} 64229`, `shadow_movy_coverage_hits{target="navi_prime"} 1483`, `shadow_movy_abort_seeds_total{target="navi_prime"} 20456`, `shadow_movy_crashes_total{target="navi_prime"} 1`, `shadow_movy_queue_seeds{target="navi_prime"} 3411`.

### 2.2 Live `:9005 --debug` Replay (`verify_e2_ptb_on_parallax_9005.py`)
- **Fork:** `localhost:9005` (`chain=mainnet`, `epoch=1302`, `checkpoint_height=341905794`, `server=sui-fork/1.82.3-bf4073918ed3`)
- **Pyth SUI/USD:** `$0.80864996` (`live_149b_pyth_9005`)
- **ABI Scan:** `1,026` files, `14,136` indexed functions; `6` raw E2 rows (`5` unique) + `3` extra grounded SAT witnesses (`279` total).
- **Summary:** `total_simulated=8`, `execution_success_count=0`, `e3_eligible_count=0`, `net_delta_usd=0.0`.

| # | Target | `published_package_id` | Resolved Move Signature | Commands (`cmd[0]` / `cmd[1]`) | Status / Abort | Gas (MIST) | Exact Error Description |
|---|---|---|---|---|---|---|---|
| 1 | `Supra::rule::set_price` | `0xca441b44...210f` (`registry_mainnet_verified`) | `public fun rule::set_price<CoinType>(request: &mut XOraclePriceUpdateRequest<CoinType>, supra_oracle: &OracleHolder, supra_registry: &SupraRegistry, clock: &Clock)` | `cmd[0]`: `0x1478a4...::x_oracle::price_update_request<SUI>(Input(0))`<br>`cmd[1]`: `0xca441b...::rule::set_price<SUI>(Result(0), Input(1), Input(2), Input(3))` | `FAILURE` / `None` | `1,988,000` | `FunctionNotFound in command 1` |
| 2 | `Switchboard::rule::assert_price_not_stale` | `0x08d79f4d...e470` (`candidate_digest_verified`) | Remapped -> `public fun rule::set_price<CoinType>(request, aggregator, switchboard_registry, clock)` | `cmd[0]`: `0x1478a4...::x_oracle::price_update_request<SUI>(Input(0))`<br>`cmd[1]`: `0x08d79f...::rule::set_price<SUI>(Result(0), Input(1), Input(2), Input(3))` | `FAILURE` / `None` | `1,988,000` | `FunctionNotFound in command 1` |
| 3 | `Pyth::price_info::new_price_info_object` | `0x04e20ddf...ad91` (`candidate_digest_verified`) | Remapped -> `public fun price_info::new(attestation_time: u64, arrival_time: u64, price_feed: PriceFeed): PriceInfo` | `cmd[0]`: `0x04e20d...::price_info::get_price_feed(Input(0))`<br>`cmd[1]`: `0x04e20d...::price_info::new(Input(1), Input(2), Result(0))` | `FAILURE` / `None` | `1,988,000` | `FunctionNotFound in command 1` |
| 4 | `DeepBook_v3::clob::swap_exact_quote_for_base` | `0x...dee9` (`candidate_digest_verified`) | `public fun clob::swap_exact_quote_for_base<BaseAsset, QuoteAsset>(_pool, _quantity, _clock, _quote_coin, _ctx)` (`tx_context_stripped=2`) | `cmd[0]`: `0x...dee9::clob_v2::create_pool_with_return<SUI, USDC>(Input(0), Input(1), GasCoin)`<br>`cmd[1]`: `0x...dee9::clob::swap_exact_quote_for_base<SUI, USDC>(Result(0), Input(2), Input(3), Input(4))` | `FAILURE` / `None` | `1,988,000` | `CommandArgumentError { arg_idx: 0, kind: TypeMismatch } in command 1` (`clob_v2::Pool` != `clob::Pool`) |
| 5 | `Pyth::contract_upgrade::authorize_upgrade` | `0x04e20ddf...ad91` (`candidate_digest_verified`) | `public fun contract_upgrade::authorize_upgrade(pyth_state: &mut State, receipt: WormholeVAAVerificationReceipt): UpgradeTicket` | `cmd[0]`: `0x04e20d...::governance::verify_vaa(SharedObject(pyth_state), Pure(len=9))`<br>`cmd[1]`: `0x04e20d...::contract_upgrade::authorize_upgrade(Input(0), Result(0))` | `FAILURE` / `None` | `1,988,287` | `CommandArgumentError { arg_idx: 1, kind: InvalidUsageOfPureArg } in command 0` |
| 6 | `borrow_referral::borrow_referral::create_borrow_referral` | `0xefe8b36d...fddf` (`candidate_digest_verified`) | `public fun borrow_referral::create_borrow_referral<CoinType, Witness>(witness, authorized_witness_list, borrow_fee_discount, referral_share, ctx)` (`tx_context_stripped=1`) | `cmd[0]`: `0xefe8b3...::witness::from_publisher<SUI>(Input(0))`<br>`cmd[1]`: `0xefe8b3...::borrow_referral::create_borrow_referral<SUI, USDC>(Result(0), Input(1), Input(2), Input(3))` | `FAILURE` / `None` | `1,988,000` | `FunctionNotFound in command 0` |
| 7 | `ewma_config::ewma_config::alpha` | `0x...dee9` (`candidate_digest_verified`) | `fun ewma_config::alpha(...)` | `cmd[0]`: `0x...dee9::ewma_config::alpha(Input(0), Input(1))` | `FAILURE` / `None` | `1,988,000` | `FunctionNotFound in command 0` (DeepBook v2 `0xdee9` != DeepBook v3 package) |
| 8 | `deepbook_core_account::deepbook_core_account::place_limit_order` | `0x...dee9` (`candidate_digest_verified`) | `fun deepbook_core_account::place_limit_order(...)` | `cmd[0]`: `0x...dee9::deepbook_core_account::place_limit_order(Input(0), Input(1))` | `FAILURE` / `None` | `1,988,000` | `FunctionNotFound in command 0` (DeepBook v2 `0xdee9` != DeepBook v3 package) |

**Key Diagnostic Takeaway for Next Iteration:**
1. On-chain package ID resolution must query live Move normalized module ABI (`sui_getNormalizedMoveModulesByPackage`) on `:9005` instead of falling back to DeepBook v2 (`0xdee9`) or outdated pre-upgrade package IDs (`Supra`, `Switchboard`, `Pyth`).
2. Multi-step constructor wiring must match exact module struct types (`clob_v2::Pool` vs `clob::Pool`) and construct real on-chain struct/object inputs (e.g., Wormhole `VAA` object instead of `Pure(len=9)`).

---

## 3. Azure VM & Jetson Orin Rollout (via `@hydro-jetson-azure-28`)

- **Azure VM (`azureuser@40.90.237.97`):**
  - Release `/opt/shadow/releases/fe5078c6`, atomic symlink `/opt/shadow/current -> /opt/shadow/releases/fe5078c6` (rollback: `/opt/shadow/releases/6f45d4a2`).
  - `rust_controller` built with `CARGO_TARGET_DIR=/srv/shadow/build_cache/rm28-movy-target`, installed to `/usr/local/bin/shadow-rust-controller` (backup `.bak.6f45d4a2`).
  - Services: `shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-prometheus-exporter`, `shadow-arcadedb` all `active`.
  - Resources: `/` `29G` total / `17G` used / `12G` avail (`59%`); RAM avail `60,490 MB`; load `2.2`.
  - `:9101/dataflow`: SBF `17` rows (`2,542 B`), Arrow `17` rows (`34,306 B`), `e1_hints=17`, `cognee_24h=4328`, `sophia_24h=720`, `kuzu_l2=105/113`, `ig_per_sec=0.20165799`.
  - `:9101/metrics`: `shadow_oracle_mutation_generation_max 23`, `shadow_movy_process_probe_up 1`.
- **Jetson Orin (`or@192.168.178.36`):**
  - `88` files synced additively via `sync_to_jetson.py --sync-only`.
  - CUDA 13.2 run (`cuda_13_2_cusparse_fp64`): `SUCCESS`, `17` rows, `all_guards_passed=true`, `primal=13.85ms`, `adjoint=0.30ms`, `sheaf=0.27ms`, `total=14.43ms`, `kappa_1=2.8044`, `sbf=2542B`, `arrow=16266B`.
  - Continuous timer configured & verified: `shadow-jetson-leontief.timer` (`active`, `enabled`, `Linger=yes`, `OnBootSec=1min, OnUnitActiveSec=5min`), first run `status=0/SUCCESS`.

---

## 4. CI & SonarQube PR `#3` Verification on `fe5078c6`

### 4.1 GitLab 5-Stage CI (`3126826044`, iid `81`) — **PASSED (`221s`)**
- `verify | index-and-guards`: `success` (`43.3s`)
- `verify | multi-graph-and-leontief-parity`: `success` (`51.0s`)
- `verify | rust-controller-and-crates-verify`: `success` (`191.4s`)
- `verify | telemetry-ipc-and-atlas-contracts`: `success` (`47.2s`)
- `quality_and_security | security-and-release-gate`: `success` (`30.1s`)

### 4.2 GitHub Actions CI (`46157648781`) — **3/4 Jobs PASS, 1 Pytest Failure**
- `rust-movy-adapters`: PASS (`27s`)
- `rust-controller`: PASS (`1m46s`)
- `rust-workspace`: PASS (`23s`)
- `python`: **FAIL** (`172 passed, 1 failed, 5 deselected`):
  - Failing test: [`tests/test_v11_dataflow_domain_openclaw.py#L404-L414`](file:///C:/Users/User/Desktop/Shadow1/tests/test_v11_dataflow_domain_openclaw.py#L404-L414) (`test_hardware_mesh_probe_logic`)
  - Exact cause: [`scripts/sync_pc_jetson_memory.py#L57`](file:///C:/Users/User/Desktop/Shadow1/scripts/sync_pc_jetson_memory.py#L57) now reads `SHADOW_JETSON_USB_HOST` (empty in CI -> `None`) to satisfy Sonar `S1313`, while the test still asserts `hw_info["fallback_usb"]["ip"] == "10.42.0.61"`.

### 4.3 SonarQube PR `#3` (`analysisDate: 2026-11-28T15:01:37+0000`, `sha: fe5078c6...`)
- **Quality Gate:** `OK` (`bugs: 0`, `vulnerabilities: 0`, `codeSmells: 1`)
- **Issues (`16 -> 1`):** All 16 previous issues are resolved. `1` new `MAJOR` issue introduced in `fe5078c6`:
  - `AaIistcJA8dDtxJn3ez4` (`python:S8495`): [`scripts/ops/verify_e2_ptb_on_parallax_9005.py#L565`](file:///C:/Users/User/Desktop/Shadow1/scripts/ops/verify_e2_ptb_on_parallax_9005.py#L565) — *"Refactor this function to always return tuples of the same length"* (returns 0-tuple at lines 569/573 vs 1-tuple at line 575).
- **Security Hotspots on PR `#3`:** `0` (`total: 0`).
- **SCA (`issues-releases`):** `countWithoutFilters: 201`.
  - **`MAL-2025-21003` (`BLOCKER`, `pkg:npm/fs@0.0.1-security`) is STILL PRESENT** in `external_frameworks/sui-lending-protocol/pnpm-lock.yaml` (not yet eliminated on PR `#3`).
