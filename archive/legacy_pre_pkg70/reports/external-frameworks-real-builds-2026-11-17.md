# External Frameworks Real Builds & Honest Verification Report (2026-11-17)

**Target Host:** `shadow-control` (`shadow-511912`, `europe-west3-a`, IAP tunnel)  
**Disk State After Cleanup:** `/dev/root` `242G` total, `215G` used, `27G` free (`89%`). All 6 systemd units (`shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-movy-engine`, `shadow-prometheus-exporter`, `shadow-telemetry-engine`, `shadow-ops-auto-error-watchdog`) remained `active`.

---

## 1. `Sui_Move_to_Knowledge_Graph` (Knowdit Parser & Graph Engine)

- **Upstream:** `https://github.com/Idealist17/Sui_Move_to_Knowledge_Graph` @ `e106a3a67eef4213b8089b0a3fc628acd474f1e1` (`MoveScanner v1.1.3`)
- **Patch (`patches/knowdit_smitkg.patch`, SHA-256 `7d2ba305...`):**
  1. `Cargo.toml` + `Cargo.lock`: bumped `ethnum` from `1.3.2` to `1.5.3` to fix `error[E0512]` under `rustc 1.99.1`.
  2. `src/scanner/detectors.rs`: updated module regex from `module .*::{}([{{\s]|$)` to `module .*::{}([{{\s;]|$)` so Move 2024 `module addr::name;` declarations resolve source snippets.
- **Installed Binaries:**
  - `/usr/local/bin/knowdit-parser` & `/mnt/disks/shadow-data/bin/knowdit-parser` (`5.3M`, SHA-256 `dbe68e0c6faeaba341c2f2adeaf957393fb8b38abaf6db78b8c6ca431679ed0c`)
  - `/usr/local/bin/knowdit` -> `scripts/knowdit_rex_ityfuzz_graph_engine.py` (supports `--package`, `--protocol`, `--output-json`, `--no-neo4j`; combines `knowdit-parser` Move bytecode graphs with Move AST source extraction and removes the old hardcoded 6-object stub).
- **Live Verification (`sudo -u User /usr/local/bin/knowdit --package ...`):**
  - `deepbook`: `RC=0`, `backend=knowdit-parser+move-ast`, `21` modules, `70` structs, `549` functions, `38` capabilities, `1725` call edges, `6` shared objects, `606` bytecode nodes, `2116` bytecode edges, `0` warnings.
  - `navi_prime`: `RC=0`, `backend=knowdit-parser+move-ast`, `2` modules, `8` structs, `15` functions, `47` call edges, `3` shared objects, `26` bytecode nodes, `56` bytecode edges.
  - `cetus_clmm`: `RC=0`, `backend=move-ast`, `14` modules, `75` structs, `293` functions, `18` capabilities, `135` call edges, `11` shared objects (`.mv` files use `deadc0de` magic header so `knowdit-parser` skips them with warnings and `move-ast` completes extraction).

---

## 2. `ityfuzz` (`fuzzland/ityfuzz`, `80e3b441`)

- **Upstream:** `https://github.com/fuzzland/ityfuzz` @ `80e3b44170573b592cd53b2c5ee9f36b21032b16`
- **Build Result:**
  - `--no-default-features --features "sui_support,cmp,dataflow,full_trace"` failed upstream (`RC=101`) with 6 `error[E0599]: no method named get_data_abi` errors in `src/evm/{concolic,input,scheduler}`.
  - `--features "sui_support"` (default features + `sui_support`, `nightly-2024-01-01`, 0 source patches) **succeeded** (`RC=0`), producing a `66M` ELF binary installed at `/usr/local/bin/ityfuzz` & `/mnt/disks/shadow-data/bin/ityfuzz` (SHA-256 `4b63879e7ed2ac09076a00d54c53def70aa00f672a0413dd44e7633b4cd7c2ae`). Temporary `/tmp/target_ityfuzz` (`7.4G`) and `nightly-2024-01-01` were cleaned up afterwards.
- **Honest Runtime Status & Constraints:**
  - `ityfuzz --help` (`RC=0`) and `ityfuzz move --help` (`RC=0`) pass.
  - Upstream exposes `ityfuzz move -t <build-dir>`, not `ityfuzz sui` (legacy `rust_controller/src/vm_execution_bridge.rs` invokes `ityfuzz sui`).
  - Smoke tests (`ityfuzz move -t <pkg>/build`) against `navi_prime/build`, `deepbook/build`, `suilend_defensive_audit/build`, and freshly compiled `tests/move/helloworld/build` panic at `src/move/corpus_initializer.rs:163` (`PartialVMError { major_status: UNKNOWN_VERSION }`, `RC=101`) because pinned `fuzzland/ityfuzz-sui-fork` expects older Sui Move bytecode versions than current v6/v7 packages.

---

## 3. `skry`, `/usr/local/bin/cvlm`, & `move-scanner`

- **`skry` (`382f9cf2` + `SKRY_NO_LLM=1`):** Replaced the `/home/User/.move/...` symlink at `third-party/sui/external-crates` with a world-readable (`a+rX`) `5.5M` copy of `move/tooling/tree-sitter`. Both `User` and non-`User` SSH accounts now run `/usr/local/bin/skry` without `PermissionError`:
  - `cetus_clmm`: `14` files, `21` LOW violations, `capgraph.mmd` + `15` `.facts.md` (`RC=1` on violations, both `User` and non-`User`).
  - `deepbook`: `21` files, `11` LOW violations, `capgraph.mmd` + `22` `.facts.md` (`RC=1` on violations).
- **`/usr/local/bin/cvlm` (`scripts/cvlm_honest_wrapper.py`):** Replaced the misleading 52-line regex stub that emitted `VERIFIED_SPECS`. Verified `--help` (`RC=0`), `--version` (`RC=0`), and `verify --package /mnt/disks/shadow-data/move_targets/feedback_msl_specs` (`RC=127`, `status: "BLOCKED_BY_MISSING_CERTORA_PROVER"`, `verified: false`, `33` Move files, `8` `cvlm` core modules, `22` summary files / `91` summary decls, `7` `parsed_rules`, `7` `assert_sites`).
- **`move-scanner` (`/mnt/disks/shadow-data/bin/move-scanner`):** Verified `--scan --package /mnt/disks/shadow-data/move_targets/cetus_clmm` (`RC=0`, `14` files scanned, `36` Rule-8 `balance::join` lints filtered, `209` findings).

---

## 4. `scripts/install_frameworks.sh` & Lightweight Repo Sync

- Fixed `Z3_VERSION="4.13.4"` and download asset `z3-${Z3_VERSION}-x64-glibc-2.35.zip` (earlier `5.3.3` and `glibc-2.39.zip` failed with HTTP 404).
- Verified HTTP `302 -> 200 OK` via `curl -fsIL` for all pinned URLs (`movy v0.0.4` amd64/arm64, `cvc5 1.4.2`, `z3 4.13.4`, `revela v1.0.0`). Verified `z3 4.13.4` binary runs (`Z3 version 4.13.4 - 64 bit`) with max ELF symbol `GLIBC_2.34` (compatible with Codespaces Debian 12 Bookworm `glibc 2.36`).
- Synced clean `external_frameworks/cvl-move-proto/` (`0.056 MB`, `34` files, no `.git`) and `external_frameworks/knowdit/` (`1.77 MB`, `290` files, no `.git`/`target`) plus `patches/knowdit_smitkg.patch`.
- Verified `python scripts/indexing/build_system_index.py --strict-python --framework-source external_frameworks/knowdit --framework-source external_frameworks/cvl-move-proto` passes with `python_parse_errors: 0` and `missing_tracked_files: 0`.
