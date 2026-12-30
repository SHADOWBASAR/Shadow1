# PKG167 — Full Framework Wiring Audit (Writer -> Reader -> Effect)

- task_id: PKG167-FULL-AUDIT
- generated_utc: 2026-12-30T12:30:00Z
- mode: READ-ONLY (no code/DB/service/git mutation; only this report written)
- worktree: C:/Users/User/Desktop/Shadow1-openclaw-wt @ feat/openclaw-sync, HEAD 0625aec32b465c66bcbb9df7723f041051e42a2e (dirty; foreign writer changes untouched)
- evidence: E1 only; E2=0, E3=0, full_loop_accepted=false (docs/progress.json; docs/reports/2026-12-30-main-vs-openclaw-function-gap.json)

## 1. Method

- git read-only (rev-parse/status/log) on the stated HEAD.
- Source reads: rust_controller/src/{lib,main,vm_execution_bridge,framework_adapters}.rs; scripts/ops/{movy_full_subcommand_pipeline,cross_framework_orchestration_bridge,monotonic_bus_and_lbug_sync}.py; scripts/real_dual_solver_smt_racer.py; schemas/{framework_capabilities_catalog.json,sqlite_ipc_bus_8tables.sql}.
- Read-only SSH E1 readbacks on shadow-vm1 20.7.147.218 and shadow-vm2 20.84.49.17: systemctl units/status/env, pgrep, ss -ltnp, sqlite3 table/row reads, journalctl, :9101 metrics scrape, run-logs and artifact reads. Keys referenced by path only; 0 secrets emitted; 0 repo writes besides this report.

## 2. Runtime topology (E1 readback 2026-12-30 ~12:11Z)

### VM1 shadow-vm1 20.7.147.218 (azure_primary_multirole desired)

- 15 shadow units running: shadow-pkg164-movy-fuzz@1..4 + shadow-pkg164-op-{fuzzone,replayseed,test,tracetx,staticanalysis,builddeploy,exportrepoinfo,callgraph,typegraph} (all 10 Movy subcommands) + shadow-pkg164-rust-controller + shadow-prometheus-exporter.
- 11 movy processes; listeners: 127.0.0.1:9002 (sui-fork pid=85550, NON-systemd, staging) and 0.0.0.0:9101.
- binaries: movy 0.0.4, sui, z3. MISSING: sui-fork-real, sui-prover, boogie, cvc5, bitwuzla, skry, revela, move-scanner, knowdit.
- controller unit runs 'shadow-rust-controller ... daemon' from staging; its Environment= sets only SHADOW_DATA_DIR/IPC_DIR/TELEMETRY_DIR.
- prod: repo present, shadow-env present; OTLP acceptance timer active, service inactive.

### VM2 shadow-vm2 20.84.49.17 (azure_heavy_verifier)

- 9 shadow units running: shadow-parallax-9002/9005/9006 (sui-fork-real), shadow-dual-solver-smt-racer (Z3+cvc5+Bitwuzla), shadow-leontief-ucb-loop, shadow-multi-graph-feedback-daemon, shadow-vm2-static-decompile-loop, shadow-prometheus-exporter, vsts ADO agent shadow-vm2-ersin5-ci.
- 0 Movy units (correct for the role).
- binaries present: sui, sui-fork-real, sui-prover, boogie, z3, cvc5, bitwuzla, skry, revela, move-scanner. MISSING: movy (correct), knowdit, tree-sitter (python lib). prover_specs dir empty.

## 3. Movy 10 subcommands (present / wired / executed / reader-evidenced)

| subcommand | VM1 unit | Rust builder | VM1 exec evidence | state |
|---|---|---|---|---|
| sui fuzz | shadow-pkg164-movy-fuzz@1..4 | vm_execution_bridge.rs:4353 | 4 workers running; exporter metrics 0 | executed / reader=NO |
| sui fuzz-one | op-fuzzone | :4484 | RC=101 panic (crates/movy/src/main.rs:26) | BLOCKED |
| sui replay-seed | op-replayseed | :6014 | MISSING_VALID_JSON_SEED | BLOCKED (input) |
| sui static-analysis | op-staticanalysis | :4557 | RC=0, stdout 7203; publish path NOT called | executed / reader=NO |
| sui trace-tx | op-tracetx | :4332 (--tx) | RC=101 (sui-adapter execution_engine.rs:698) | BLOCKED |
| sui test | op-test | :4424 | RC=0, --machine-output report | executed OK |
| sui build-deploy | op-builddeploy | :4520 | RC=0, stdout 4005 (offline) | executed OK |
| analysis export-repo-info | op-exportrepoinfo | :4573 | per-pkg sqlite; RC=101 for some pkgs | PARTIAL |
| analysis call-graph | op-callgraph | :4588 | RC=0, call-graph.dot | executed OK |
| analysis type-graph | op-typegraph | :4598 | RC=0 dur~28s, type-graph.dot | executed OK |

Net: 5/10 subcommands succeed, 4/10 fail (panic/blocked), fuzz runs but yields no measured effect. All 10 exist and are wired in the enum/CLI (vm_execution_bridge.rs MovySubcommand::ALL, main.rs callers).

## 4. Role contract

- Defined exactly (ShadowNodeRole + RoleSpawnDecision, vm_execution_bridge.rs:623-760): VM1 allows all 10 Movy subcommands; VM2 blocks ALL 10 (ZERO ALL Movy) and allows only 8 orthogonal ToolArms.
- Unit tests exist (pkg162_role_spawn_guard.rs, pkg162_framework_adapter_role_cli.rs, azure_heavy_no_movy_fuzz.rs) -> wired+unit-validated.
- BUT runtime enforcement is INERT: SHADOW_NODE_ROLE is not set on any deployed unit (/etc and unit Environment= lack it; systemctl show-environment has no SHADOW var). detect_from_env() -> None -> UnmanagedNode. config/azure-targets.json itself records ROLE_MISMATCH_NONFUZZ_MOVY_OBSERVED on VM2.

## 5. IPC bus

- Schema: schemas/sqlite_ipc_bus_8tables.sql (10 tables).
- VM1 /srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3: all 10 tables present, ALL ROW COUNTS = 0 (ipc_validation_queue, ipc_smt_witnesses, ipc_framework_observations, ipc_movy_control, ipc_controller_heartbeat, ipc_closed_loop_receipts).
- VM2 /srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3: only leontief/streaming tables; MISSING ipc_validation_queue, ipc_smt_witnesses, ipc_cross_protocol_ptb_seeds. Bridge status reports the tables absent.
- Writers (source): movy_full_subcommand_pipeline.py:363/386, cross_framework_orchestration_bridge.py:592, shadow_control_channel_bridge.py:276, vm2_static_decompile_loop.py:1341, petri_closure_engine.py:719/730, real_dual_solver_smt_racer.py:337, rust main.rs:798/848.
- Readers (source): shadow_multi_graph_feedback_daemon.py, verify_e2_ptb_on_parallax_9005.py, cross_framework_orchestration_bridge.py, shadow_prometheus_exporter.py, shadow_dataflow_analytics.py, shadow_graph_feedback_loop.py, shadow_control_channel_bridge.py, scheduler.py, nonlinear_graph_engine.py, sync_jetson_leontief_cross_node.py.
- Verdict: wired in source; NOT reader-evidenced in production (VM1 empty, VM2 tables absent).

## 6. VM2 orthogonal frameworks

- PARALLAX: executed (3 ports + 1 VM1 port); no E2/E3 replay.
- sui-prover/boogie: binaries present; last run rc=2; 0 specs.
- Triple-SMT: smt-racer active (restarted after a fatal WorkingDirectory=$RUNS config error); 0 witnesses; VM2 bus lacks the witness/PTB tables so inserts no-op.
- Skry: executed, 45 rules, NO_FINDINGS, DEGRADED.
- Revela: invoked but revela_ok=0 (all 141 .mv fell back to sui_disassemble_v7).
- MoveScanner: executed in UNSUPPORTED_BYTECODE_V7 fallback (25558 IR entries).
- Knowdit: binary missing; engine timer ran; knowdit_facts_count=0.
- tree-sitter -> Ladybug CPG: ERROR (MoveTreeSitterParseError, files_ingested 0).
- certora-cvlm: unavailable (exit 127); ityfuzz: unsupported v6/v7 bytecode; belobog: zero-policy.

## 7. Writer -> Reader -> Effect matrix

| component | writer | reader | observed effect | state |
|---|---|---|---|---|
| movy sui fuzz (VM1) | 4 fuzz workers | prometheus exporter | workers run; metrics all 0 | executed / reader=NO |
| movy non-fuzz (VM1) | op runner -> raw movy | none (no publish call) | 5 RC=0, 4 fail; bus 0 rows | executed(partial) / reader=NO |
| Rust controller daemon | main.rs insert ipc_framework_observations | feedback daemon/control bridge | running; observations=0 | executed / reader=NO |
| IPC bus (VM1) | pipeline/bridge/petri (source) | feedback daemon, exporter, analytics | 0 rows everywhere | wired / NOT reader-evidenced |
| IPC bus (VM2) | bridge/smt-racer/decompile (source) | bridge self-read | queue+witness tables absent | wired / BROKEN |
| PARALLAX | sui-fork(-real) | bridge port/attestation | ports live; no E2/E3 | executed / validated=NO |
| Prover/Boogie | sui-prover | specs consumers | rc=2, 0 specs | executed(fail) |
| Triple-SMT | smt racer | bus witnesses | 0; VM2 table absent | executed / BROKEN bus |
| Skry/Revela/MoveScanner | decompile loop | bridge / disassembled_v7 / irs | skry none; revela 0; scanner fallback | executed / low yield |
| tree-sitter -> CPG | tree_sitter_move_ingest | ladybug_cpg_v27.lbug | ingest ERROR, 0 files | executed(fail) |
| Knowdit | none (binary missing) | bridge facts | 0 facts | not executed |

## 8. Concrete blockers (find paths)

1. B1 SHADOW_NODE_ROLE unset on deployed units -> role contract inert. Paths: scripts/monitoring/systemd/*.service (no Environment=SHADOW_NODE_ROLE); /etc/systemd/system/shadow-pkg164-rust-controller.service; rust_controller/src/vm_execution_bridge.rs:692.
2. B2 VM2 prod bus lacks ipc_validation_queue/ipc_smt_witnesses/ipc_cross_protocol_ptb_seeds. Paths: /srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3 (VM2); schemas/sqlite_ipc_bus_8tables.sql; scripts/real_dual_solver_smt_racer.py:329-337.
3. B3 VM1 prod bus empty. Paths: scripts/ops/movy_full_subcommand_pipeline.py:363/386 vs pkg164_op_runner.py (runs raw movy only).
4. B4 Prometheus movy metrics reader without writer. Path: scripts/monitoring/shadow_prometheus_exporter.py; VM1 :9101.
5. B5 Movy CLI failures on VM1. Paths: crates/movy/src/main.rs:26/27; sui-adapter execution_engine.rs:698; replay-seed missing seed.
6. B6 tree-sitter->Ladybug CPG ingest ERROR. Paths: edge_memory/tree_sitter_move_ingest.py; /srv/shadow/prod/ipc/static_decompile_status.json.
7. B7 Prover/SMT/Knowdit yield zero. Paths: /srv/shadow/prod/ipc/sui_prover_last_run.json (rc=2); /srv/shadow/prod/prover_specs (empty); masked_frameworks_status.json.
8. B8 VM1 fork provenance/non-systemd. Path: 127.0.0.1:9002 = sui-fork pid 85550 (staging) vs VM2 sui-fork-real.

## 9. CLI-contract notes

- schemas/framework_capabilities_catalog.json valid_flags omits --tx, yet 'movy sui trace-tx --help' (verified on VM1) shows '-t, --tx <TX>'. The Rust builder's --tx is correct; the catalog is the gap.
- Rust builders otherwise match upstream flag surfaces (sui test --object-mapping <type>/0x<id>; --typed-bug-abort only on fuzz; dropped on test).

## 10. F-27/F-28

- rust_controller/src/lib.rs:21 'pub mod monitor;' present; bound_local_crates_count()==28 (lib.rs:79, test asserts 28). PRESERVED.

## 11. Evidence-class summary

- present: yes (all scoped components exist).
- wired: yes (builders, role gate, bus writers/readers, bridge, adapters).
- executed: yes (VM1 15 units incl. all 10 Movy subcommands; VM2 9 units).
- reader_evidenced: NO (bus 0 rows VM1 / tables absent VM2; movy metrics 0; bridge counts ~0).
- validated: NO (E2=0, E3=0, full_loop_accepted=false).

## 12. Open questions

- Does the sustained VM1 run eventually emit eval.json (would flip B4)? Not observable in this read-only window.
- Canonical bus-of-record: VM1 (full schema) vs VM2 (leontief-only); verifier-output sync direction undefined.
- Should the op runner publish to ipc_validation_queue, or is a separate consumer intended?
