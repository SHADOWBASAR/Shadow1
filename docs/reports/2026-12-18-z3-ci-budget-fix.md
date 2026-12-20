# CI-Z3-DISK-20261218 - exporter sentinel disk budget

## Final review disposition: REJECTED proposal, no CI repair accepted

Independent review `8bd4212f-540b-4dd3-8b60-0651a7280169` rejected the proposed runner switch: the exact `ubuntu-24.04-16core` label and repository/billing eligibility are unverified. Parent API readback: owner type `User`, visibility `private`; self-hosted runner inventory count 0 is NOT hosted-runner evidence. Reviewer reported hosted inventory endpoints 404. A 40-GiB initial preflight is not a measured peak-disk bound. The parent removed both proposed workflow hunks; the workflow is restored to its original state, NOT repaired. No commit/push of the proposed workflow and no new CI dispatch. The text below preserves the historical proposal, not current workflow configuration.

Validation limits: developer reported YAML/bash syntax Exit 0, while reviewer found no bash on its host and performed YAML/diff/threshold checks only. Shell-validation provenance is not independently reconciled; no native Linux sentinel PASS exists. Runner capacity and actual test execution remain unresolved. This Movy exporter gate does not substitute for the independently scoped Azure controller UTF8 tests.

## Historical proposal (withdrawn)

Base revision: `bc2056bc11a9d0be0b2c0dd105cef51807cb679f`. Scope: `.github/workflows/movy-export-guard.yml`; no source, database, VM, credential or dependency changes.

## Failure and repair

GitHub Actions job `50141540066` emitted a 60 MB free-space warning followed by `No space left on device (os error 28)` while archiving `target/debug/build/z3-sys/.../out/libz3_sys-...rlib`; cargo exited 101 after a cold Sui/Move graph build. The 10 GiB *initial* preflight did not bound peak build usage. An unchanged rerun cannot establish correctness. Workspace Cargo.toml specifies `z3` and `z3-sys` with `vendored`, so substituting the system solver or removing graph components is out of scope.

The workflow now requests GitHub-hosted `ubuntu-24.04-16core` (larger runner) and fails early if the build/TMP filesystem has less than 40 GiB available. The same locked focused sentinel command, vendored solver, 120-minute limit, `TMPDIR`, low-debug profiles, and cache remain. The larger disk is capacity for the actual failed write, not a proof that this build stays under 40 GiB or finishes in 120 minutes. No build cache or repo artifacts are deleted to mask usage.

GitHub documentation: [larger-runner specifications](https://docs.github.com/en/actions/reference/runners/larger-runners#machine-sizes-for-larger-runners), [larger-runner availability and permissions](https://docs.github.com/en/actions/reference/runners/larger-runners#about-larger-runners). This label requires the repository/organization to have access to GitHub-hosted larger runners and applicable billing/runner policy. If the label is not provisioned or the job cannot be scheduled, an owner must enable or select an equivalent authorized larger runner; do not silently fall back to the previously exhausted standard runner. The preflight enforces free space on the workspace/TMP filesystem, not a claim about total disk size.

## Acceptance pending

After independent review, the parent may dispatch a single CI run of the modified workflow and inspect the runner label, preflight `df`, peak disk, cargo exit, and actual sentinel test result. An ENOSPC, timeout, unschedulable label, or preflight failure remains a failed gate; no E2/E3 or `full_loop_accepted` upgrade follows. Local Windows validation checks syntax only; native Linux Sui/Z3 test was not executed here.
