# Movy live CLI failures: direct readback and reproducible regression

Task: MOVY-CLI-LIVE-20261217. Coordinator recovered bounded test work after the assigned child failed with RateLimitReached after 15 automatic recovery retries and no output. No child-created test/report existed before recovery. No production file or VM was changed by this task.

## Revision and ownership

- Desktop HEAD: `95fb36428a517a4719eb1255582b81a797c24d55`, `feat/movy-01-06-integration`.
- GCP Primary checkout directly read: `e191c2a9126b812057188f28a5bce83bae28c795`.
- Azure checkout directly read: `290d4f057411f11803c1e88b485d8aef36b93019`.
- `scripts/movy_dual_solver_sync_orchestrator.py` and `external_frameworks/movy/crates/movy/src/sui/fuzz.rs` contain pre-existing foreign dirty changes. Framework agent expressly disclaimed authorship. These were neither staged nor adopted.
- Partnerboard ends #357; VM writers #354/#355/#356 and SSOT writer #357 have no observed release ACK. Partner messaging route unavailable to deploy lead. Owner was asked for explicit handoff/claim takeover.
- Coordinator newly wrote only `tests/test_movy_live_cli_contract.py` and this report in the delegated CLI-regression scope. Test is intentionally RED until production correction is authorized; not release-ready and not committed.

## Direct installed CLI and runtime failures

Coordinator IAP reads on GCP Primary, each read exit 0:

1. `tail -n 12 /srv/shadow/prod/movy_runs/cetus_clmm.log`: worker panic `--lcov requires at least one --locals package`, `fuzz.rs:588`.
2. `analysis_call_graph.log` / `analysis_type_graph.log`: `unexpected argument '-l'`; installed usage requires `--modules <MODULES> --output <OUTPUT>`.
3. `/usr/local/bin/movy analysis call-graph --help`: `-m/--modules`, `-o/--output`; command is DOT visualization and does not update project DB. Audit pipeline uses `export-repo-info`.
4. Replay slot logs: `/dev/shm/shadow_ipc/seeds/seed_1.bin` and `seed_2.bin` missing; `IO NotFound` panic.
5. `movy_trace_tx_worker.log`: HTTP429 retries, then configured transaction not found by GraphQL (`trace.rs:34`).
6. Static analysis finishes with 134 reported findings after rate-limit/module-closure warnings. These are not confirmed findings or an E2 receipt.

One process snapshot showed only `movy sui test`; a snapshot is not a continuous fleet count. Orchestrator active/restarting is not proof that all roles execute successfully.

## Source contract and regression result

`build_extended_movy_role_commands` emits `-l <local package directory>` for both graph commands. Source contracts are `external_frameworks/movy/crates/movy/src/analysis/call_graph.rs:10-15` and `type_graph.rs:10-15`: clap fields `modules` and `output`. Both readers call `glob_modules`: correction must supply actual compiled module input, not merely rename a directory flag. A DOT result must not be represented as graph DB ingestion.

`build_multi_role_movy_commands` in the foreign dirty snapshot currently removes LCOV for six hydrated on-chain fuzz roles with no local package. That explains the local six passing tests, but does not verify authorship, native build, LCOV coverage preservation, guest deployment, or successful fuzzing.

Executed once:

```text
.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_movy_live_cli_contract.py --junitxml=artifacts\context_refresh_20261217\movy_live_cli_contract.xml
```

Observed result: **2 failed, 6 passed in 2.25 s**. Both failures are `test_analysis_graph_uses_modules_not_sui_locals` for call/type graph, with the invalid emitted argv printed by pytest. JUnit is in the artifact path above. This is a RED regression run, not a green fix or VM-native execution test. The tests only construct command arguments; no live binary, network, database or target was executed. No separate subprocess exit-code receipt was captured by this command wrapper; report the observed test result rather than invent a receipt.

## Required authorized repair and acceptance

1. Obtain production-file ownership and VM-writer handoff; preserve foreign edits.
2. Correct graph argv to module-glob inputs accepted by the native CLI, check inputs exist, and verify output with real compiled bytecode. Do not replace `-l` with `-m` while leaving an invalid directory input.
3. Resolve LCOV by an explicit coverage contract: local-package coverage where valid, or no unsupported LCOV flag for on-chain-only runs. Verify downstream coverage readers honestly.
4. Replay roles consume existing verified corpus seeds/environment; absent input must yield a non-success state/backoff, not placeholder seeds or restart loops.
5. Trace role requires a real authorized checkpoint-bound input and bounded rate-limit handling; do not fabricate a transaction or bypass provider throttling.
6. After local/native tests, deploy only exact tested revision/artifact with backup/rollback and capacity check; verify role results and graph Writer→Reader→decision separately.

No new code build, VM start, deployment, or E2/E3 acceptance was completed. Full loop remains unaccepted. Direct GCP/Azure/Secondary/Jetson observations are preserved in `artifacts/context_refresh_20261217/direct_runtime_evidence.md`.
