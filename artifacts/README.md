# SHADOW artifacts

`artifacts/` contains bounded, source- and revision-specific evidence (test logs, CI output, audit snapshots, manifests and generated indexes). It is **not** an instruction directory and file presence does not establish current runtime state, correctness, deployment, or acceptance.

## How to use

1. Start from `docs/coordination.json#/current_execution` and its `docs/progress.json` pointer.
2. Read only the exact artifact paths referenced by that task. Confirm timestamp, source revision, producer, scope and whether the result is local/VM/cloud or historical.
3. Distinguish source evidence, test fixtures, installed binaries and currently running processes. For mutable runtime claims, prefer a fresh observation over a dated artifact.
4. Keep backups and raw evidence immutable. Do not remove or rewrite evidence to make a gate pass. Never put credentials, live database files, private keys or unreviewed source payloads in Git.
5. New evidence should have a unique dated/package directory and a small manifest containing relative path, evidence type, source revision/hash, produced-at time, environment, command/test identity, result and limitations. Hashes prove byte identity, not backup consistency or semantic correctness.

## Current limitations

- There is no authoritative `ARTIFACT_INDEX.json` yet. Existing manifests/indexes are scoped to their own jobs and are not a complete repository inventory.
- Desktop backup trees are independent sources and are not copied into this directory by default.
- Use the plan's phase ledger in `implementation_plan.md#v14-plan-review-and-recovery-integration-20261119` for backup/restore, evidence and acceptance gates. For reproducing a UCB/coverage defect and tracing coordinated framework outputs, use [the Antigravity bug/debug plan](../implementation_plan.md#antigravity-bugmeldung-ucb-korrektheit--koordinierte-framework-auswahl).
