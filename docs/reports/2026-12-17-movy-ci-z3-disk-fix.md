# Movy CI vendored-Z3 disk fix — 2026-12-17

Task `MOVY-CI-Z3-DISK-20261217`; bounded workflow correction at local base `b0f9801e`. No CI run, commit, Cargo manifest/lock edit, VM/DB write, or project/corpus cleanup was performed.

## Failure evidence

- GitHub Actions run [50105189405](https://github.com/SHADOWBASAR/Shadow1/actions/runs/50105189405) tested revision `df088f47`. Its vendored `z3-sys` CMake build used Cargo's unrestricted jobserver (`MAKEFLAGS="-j ..."`) and launched many C++ compilation units concurrently. Compiler temporary assembly writes to `/tmp/cc*.s` then failed with `No space left on device`; CMake exited 2 and Cargo exited **101**. The exporter sentinel binary never executed, so the run is not sentinel evidence.
- Earlier run [50088971718](https://github.com/SHADOWBASAR/Shadow1/actions/runs/50088971718) tested `ee2255cd` and was cancelled at the former 60-minute job timeout. It had no Cargo or test exit result; `df088f47` raised the timeout to 120 minutes but exposed the independent disk-pressure failure.
- `external_frameworks/movy/Cargo.toml` intentionally enables `vendored` for both `z3` and `z3-sys`. The correction therefore preserves the solver build and does not substitute an unverified system library.

## Narrow correction

Only `.github/workflows/movy-export-guard.yml` changes behavior:

1. `TMPDIR` is moved from shared runner `/tmp` to a job-local directory under `github.workspace`.
2. `CMAKE_BUILD_PARALLEL_LEVEL=2` bounds vendored Z3's native C++ fan-out and peak temporary/output pressure.
3. `CARGO_INCREMENTAL=0` and debug-info overrides for Cargo's dev/test profiles avoid storing unnecessary incremental state and debug symbols for this assertion-only CI run; they do not change solver features or test logic.
4. A preflight creates the temp directory, reports both workspace and temp filesystem capacity with `df`, and exits 1 before the long build when less than 10 GiB is free.

The existing `cargo test --locked --manifest-path external_frameworks/movy/Cargo.toml -p movy existing_db_or_each_sidecar_fails_before_package_walk_and_preserves_neighbors -- --nocapture` command, Rust/Movy sources, cache action, permissions, timeout, solver features, and sentinel assertions remain unchanged. No broad `rm`, image/toolchain purge, project deletion, or gate weakening was introduced.

## Verification and residual boundary

Local verification covers YAML parsing, exact command preservation, bounded diff, and whitespace checks; it cannot prove runner capacity or execute the Linux vendored-Z3 build. The preflight threshold is an explicit fail-closed operational floor, not a guarantee that every future runner image will fit the full cold build. Reduced native parallelism and disabled debug info can lengthen or alter diagnostic richness of a cold build, while the existing 120-minute timeout remains the upper bound; assertion and panic behavior remain enabled. The coordinator must integrate and trigger exactly one exact-revision CI run, then verify preflight exit 0, Cargo exit 0, and the named sentinel's test result before treating this as CI acceptance.
