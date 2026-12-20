# Azure controller role-guard canary — 2026-12-18

**Task:** `AZURE-RUST-ROLE-GUARD-CANARY-20261218`. **Status: BLOCKED before release build/install/restart.** The exact Azure role-guard source was staged and tested on Linux, but the mandatory full 27-test integration suite failed consistently at 26/27. No release binary was built, installed or restarted. Existing UTF8 controller binary SHA `8e2959763b75542ee95bab115aab6a409310c5254d69dcd5155303d0256f49f0` remains running. No DB/graph/corpus reset/write, no GCP action, no Mainnet, no Git commit. Only this report and isolated Azure source/target/backup paths were written.

## Ownership, sequencing and source binding

Coordinator assigned this agent as sole Azure `shadow-rust-controller.service` writer. Previous native exporter scratch Cargo was verified stopped before staging: Azure `2026-12-18 03:19:30 UTC`, no cargo/rustc/cmake/git processes in `pgrep` output, no systemd jobs, `/mnt` 157 GiB free (`SEQUENTIAL_GATE_RC=0`). Thus no parallel release compile.

Role-guard source commit `39c2c0fe61294f28f6f8e10bccf1cadc4782498a` (parent `fe386536...`) changed only:

- `rust_controller/src/main.rs` (contains previous UTF8 `sanitize_debug_stderr_tail` plus `controller_movy_fuzz_allowed` guard),
- `rust_controller/tests/azure_heavy_no_movy_fuzz.rs`,
- source report.

No later controller/dependency diff through pushed `a785864d`. Exact `git archive 39c2c0fe` for `Cargo.toml`, `Cargo.lock`, `rust_controller`, `crates`, `crates_movy_adapted`, `adapters`, `agents`: 4,689,920 B, SHA-256 `6ea58ee7f95f57f2a183dddeddb6c12596a432536b42c18f2d25f48b635d2dc2`, 273 entries, 0 target entries. Isolated Azure path `/mnt/shadow_nvme/canary_role_guard_39c2c0fe_20261218`; SCP/extract/hash all RC0; guest `main.rs` SHA `d2522035b4f82d387ef2190ed4dc1f8bb0fd5b708da9a1a66b81037e247738e8`. Production checkout `/opt/shadow/current` remained `290d4f05`.

## Preimages and runtime gate

On-guest backups in `/mnt/shadow_nvme/backups_role_guard_20261218/`:

- binary SHA `8e2959763b75542ee95bab115aab6a409310c5254d69dcd5155303d0256f49f0`;
- unit SHA `55a16d8572d2723d92b6d596556c7906e52db5f2eaaf43d0978500d0aea5a098`;
- confidential env SHA `3b0d7bd6d3f61b7a85fb74bbe3430022d12b97f44c07aaf8feff6c74687d7d1d` (contents retained on guest).

Each install/cmp returned RC0 (`BIN/UNIT/ENV_BACKUP_RC=0`, `BIN/UNIT/ENV_CMP_RC=0`). Hostname readback: `shadow-azure-worker`. First shell role filter was malformed by quoting (`grep` split), so no role claim from that output. A later Python readback returned `SHADOW_NODE_ROLE=azure_heavy_verifier`, `SHADOW_MAX_MOVY_WORKERS=8`. Controller was PID3615907, active, NRestarts0. PTB job `4592237` appeared during backup readback; an initial bounded shell wait failed before execution from quoting (`PTB_WAIT_ROLE_RC=2`, no mutation). Python bounded retry returned immediately after job completion: no jobs, PTB inactive/result success/status0, role values above (`PTB_WAIT_ROLE_RC=0`). No PTB process killed.

**Rollback plan if a later install is authorized:** during quiet PTB service window, pause only its timer, verify backup SHA, then `sudo install -m 755 /mnt/shadow_nvme/backups_role_guard_20261218/shadow-rust-controller.pre /usr/local/bin/shadow-rust-controller.rollback-tmp && sudo mv -f ...rollback-tmp /usr/local/bin/shadow-rust-controller && sudo systemctl restart shadow-rust-controller.service`; verify installed and `/proc/<MainPID>/exe` SHA equals `8e295976...`; restore PTB timer. Not executed because no install occurred.

## Linux tests and blocking failure

Command used isolated target and offline/locked source. First full role integration suite with four threads:

```text
cargo test --offline --locked --manifest-path rust_controller/Cargo.toml \
  --test azure_heavy_no_movy_fuzz -- --test-threads=4
```

Result: **26 passed, 1 failed, ROLE_TEST_RC=101**. UTF8 scoped test then ran separately and passed **2/2, UTF8_TEST_RC=0**. Wrapper itself ended 0 because it printed both explicit inner codes; only the inner codes are semantic.

The failure was imported existing test `controller::candidate_input_tests::flash_venue_and_gate_a_and_storage_isolation_consume_real_mission_inputs`, `main.rs:10973`: expected missing shared-object checkpoint directory to produce `validated_count=0`, observed `4`. To rule out parallel/temp collision, the complete 27 tests were repeated serially with new exclusive `TMPDIR=/mnt/shadow_nvme/canary_role_guard_39c2c0fe_20261218/test_tmp_serial` and existing isolated target: **same 26/27 failure, ROLE_TEST_SERIAL_RC=101**. Therefore not accepted as a thread-count/TMPDIR flake.

The four new role-guard cases were then run individually, without masking the full-suite failure; each returned RC0:

1. Azure hostname blocks fuzz even with spoofed role;
2. missing/unknown/Azure role fail-closed;
3. explicit GCP primary/secondary roles retain authorized fuzz;
4. non-fuzz verifier arms remain eligible.

These unit cases do not override the failed integration suite and are not deployment authorization.

F-27/F-28 correction: an initial `--exact` library command ran 0 tests and the shell `grep` was malformed (`MONITOR_GREP_RC=126`), so it was discarded. Correct cached Python-driven command ran `cargo test --lib test_bound_local_crates_count`: **1 passed, RC0**, and verified literal `pub mod monitor;` true (`PROTECTION_CORRECT_RC=0`).

## Decision

**No release build, no atomic install, no controller restart, no 5–10 minute process canary.** Existing binary/process remains the UTF8 canary. The live role defect is real and remains unresolved in production: prior readback showed controller selected and launched `Movy_Fuzzer` under `SHADOW_NODE_ROLE=azure_heavy_verifier`; child later exited with timeout/exit124/reward0. The patch's four direct guards are green, but required full integration 27/27 is red because Gate-A missing-input isolation unexpectedly validates four objects. Minimum next step is a disjoint controller-test/code owner to determine why `validate_and_stage_gate_a_objects_with_dir(...missing_shared_objects...)` sees four objects on Linux under this imported-main test and either fix the implementation's fail-closed source isolation or correct a demonstrably stale fixture with Red→Green evidence. Only after **27/27** plus UTF8 2/2 and F-27/F-28 can the existing staged source be rebuilt/re-canaryed. No attempt to force 0× fuzz through process kill or service restart.

E1/E2/E3 unchanged: no E2 promotion, `E3=0`, `full_loop_accepted=false`.
