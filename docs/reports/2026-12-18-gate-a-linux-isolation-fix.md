# Gate-A Linux Isolation Fix — 2026-12-18

Task: `GATE-A-LINUX-MISSING-SOURCE-20261218`

## Cause and correction

`validate_and_stage_gate_a_objects_with_dir` accepted an explicit `so_dir`, but then
unconditionally ingested four process/global snapshot fallbacks (`/dev/shm/...`,
`/srv/shadow/prod/...`, and `data/objects_snapshot.json`).  Thus a missing explicit
fixture could validate objects from a production/shared path.  On the Linux canary this
produced `validated_count=4` for `missing_shared_objects`, violating the fail-closed
fixture assertion.

The function now has an explicit `allow_global_snapshots` argument.  The production
wrapper supplies `true`; every explicit test/fixture call supplies `false`.  Explicit
validation always considers only `so_dir/objects_snapshot.json`, so a missing fixture
never falls back to a prod/shared object snapshot.  The existing imported regression
continues to require `validated_count == 0` for `missing_shared_objects` and == 1 for
both valid JSON fixtures.  This is the negative regression: it failed on the Linux
canary only because global fallback data was present, and it is now isolation-safe.

## Evidence

* Baseline checkout: `2e0ed894 fix(controller): block Azure-owned Movy fuzz spawn paths`;
  clean before this edit.
* Changed file: `rust_controller/src/main.rs`, Gate-A helper and the imported
  `flash_venue_and_gate_a_and_storage_isolation_consume_real_mission_inputs` test.
* CAP36 source consulted: `docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md`;
  the fix maintains its fail-closed/anti-false-positive direction.
* State evidence read: `state/dev-matrix.json`, `state/deploy-matrix.json`,
  `state/prod-health-digest.json`; all retain `e3: 0` and
  `full_loop_accepted: false` where represented.

## Commands and results

1. Initial workspace-level command (invalid target):
   `cargo test --offline --locked --test azure_heavy_no_movy_fuzz` — exit **101**.
   It was run at the repository workspace, where the test target is not defined; it
   did not compile or test the crate.
2. `cargo fmt --manifest-path rust_controller/Cargo.toml --check` — exit **1**.
   Blocked by pre-existing repository-wide formatting deviations in files outside the
   assigned scope (for example `storage_router.rs`, `trigger_engine.rs`, and many
   existing tests).  No formatting edits were made.
3. Retried correctly, formatter-free and crate-scoped:
   `cargo test --manifest-path rust_controller/Cargo.toml --offline --locked --test azure_heavy_no_movy_fuzz`
   — exit **0**, **27 passed / 0 failed** on Windows.  This includes the Gate-A
   missing-fixture regression and all four role-guard tests.

## Open gate

No Linux executor was available in this isolated Windows checkout, and no parallel
Azure Cargo run was started (per task restriction).  Therefore the required Linux
rerun remains pending: run the same crate-scoped command on the Azure/Linux operator
and require 27/27.  Do not claim Linux 27/27 from the Windows result.

No commit or push was made.