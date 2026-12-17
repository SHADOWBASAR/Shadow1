# Movy Linux-CI diagnosis — 2026-12-17

Task `MOVY-LINUX-CI-DIAGNOSE-20261217`; read-only inspection of [GitHub run 50088971718](https://github.com/SHADOWBASAR/Shadow1/actions/runs/50088971718), push revision `ee2255cd19559b7c42d336fac7e791e5cdda2f77`, job [154429716252](https://github.com/SHADOWBASAR/Shadow1/actions/runs/50088971718/job/154429716252). This is CI evidence for that exact revision, not a VM/runtime test.

## Observed result

- Run `completed`, conclusion **`cancelled`**; `exporter-sentinel` job started `2026-12-17T15:29:43Z`, completed `16:29:58Z`. Checkout, Rust toolchain and rust-cache setup succeeded. Test step started `15:29:54Z`, concluded `cancelled` at `16:29:56Z` (60m02s); log reports `##[error]The operation was canceled.` GitHub subsequently terminated Cargo and C++ compiler processes. There is **no Cargo exit code or test result**: the test binary never reached execution. Do not count queued/running or this cancelled run as a pass.
- The workflow at `ee2255cd` set `timeout-minutes: 60`. The job log shows a cold dependency build: 940 `Downloaded` and 947 `Compiling` log lines, beginning compilation at `15:30:36Z`. The last `Compiling` line at `16:20:02Z` is `sea-bae v0.2.1`; Sui/Move git dependencies, `movy-sui`, `sqlx`, and native C++ dependency work appear in the preceding log. No `Finished` or `test result:` line appeared before cancellation. The 60-minute cutoff, not a compiler/test diagnostic, is the observed failure mechanism. These counts are log-line counts, not distinct packages.
- `Swatinem/rust-cache@v2` setup succeeded, but the available log does not establish a cache hit. Its post-run step was **skipped** when cancellation occurred, so the cold build cannot be assumed cached for a follow-up run. Cache key/restore efficacy and full build duration remain unverified. Increasing the timeout makes completion possible, not guaranteed.

## Narrow correction

Only `.github/workflows/movy-export-guard.yml` changed: retain the same `cargo test --locked`, package, test filter, permissions and cache configuration; raise the job timeout from **60 to 120 minutes**, documenting the exact timeout evidence inline. No edit to `export_repo_info.rs`, no second CI trigger, no local duplicate Cargo build, no VM/DB/service write, no commit. A further dependency failure or runtime result can only be determined from a future authorized CI execution of the changed revision; the cancelled run provides neither a successful test nor a Rust source error.

## Verification and boundaries

Workflow syntax and bounded diff inspected locally after the edit. The GitHub run at `ee2255cd` cannot validate this uncommitted workflow correction. Next owner action: review and commit/push the scoped workflow change under normal CI governance, then inspect the resulting exact-revision run, Cargo exit status, and sentinel test output. If that run again times out, inspect cache restore/save and native dependency bottlenecks before another timeout increase; do not infer a passing exporter sentinel without executed assertions.
