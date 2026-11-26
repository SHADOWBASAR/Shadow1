# SHADOW1 — Track 6: Vollständige Unit-, Property-, Kombinatorik-, Debug- & End-to-End-Testarchitektur

**Erstellt von:** `@verifier` (strikt READ-ONLY auf Repo, VMs und DBs)
**Datum:** 2026-11-23
**Geprüfte Desktop-Revision:** `c8eaacf` (`feat/movy-01-06-integration`, `39` Commits ahead vor `origin/feat/movy-01-06-integration` @ `a87fc4d`, zzgl. `19` lokal geänderter getrackter Dateien im Integrationsbaum — sauberer Vergleichs-Worktree `Shadow1-PKG28C-Uebergabe` @ `36eed4d`)
**Schutzgesetze & Grenzen:** 100 % Read-Only, rein defensive Sicherheitsverifikation & formale Analyse, strikte Trennung `E1` vs. `E2` vs. `E3` (`E2=0`, `E3=0`, `full_loop_accepted=false`), Zero-Belobog, `28` lokale Crates + `pub mod monitor;` unantastbar, OpenClaw Foundry-Only (`0` Gemini), keine DB-/Korpus-Resets, keine Mainnet-Tx.

---

## 0. Executive Summary & Verifizierte Ist-Fakten

Die gesamte SHADOW1-Codebasis umfasst zum Stichtag **`182` automatisierte Testdateien mit `957` Testfunktionen** (`582` ausführbare Pytest-Fälle inkl. Parametrisierung + `462` Rust `#[test]`-Funktionen):

| Schicht / Baum | Testdateien | Testfunktionen (statisch) | Aktueller CI-Abdeckungsgrad | Befund |
|---|---:|---:|---:|---|
| Python `tests/` | `80` | `464` | **`21/80` (`26.3 %`)** | Alle `PKG-05..25C`, `*20261123*`, `gitops_guard`, `pyth`, `bq_*`, `codewissen`, `defref` fehlen in CI |
| Python `research/quality_atlas/` | `5` | `31` (+ `2` in `five_conditions.py --test`) | **`0/5` (`0.0 %`)** | Kein einziger Atlas-/Leontief-/Release-Learning-Test in CI |
| Rust `rust_controller/src/*.rs` (inline) | `20` | `107` | `20/20` (`--lib --bins`) | Läuft in CI, aber nur auf Branch `main` |
| Rust `rust_controller/tests/*.rs` | `25` | `191` | **`12/25` (`48.0 %`)** | `13` neuere Suiten (`pkg18..pkg25`, `v13*`, `v14*`, `p3*`, `graphnosis*`, `kuzu_full_index*`) fehlen in CI |
| Rust `external_frameworks/movy/` | `25` | `71` | **`0/25` (`0.0 %`)** | Movy-Unit-, Hydration-, Fuzz-, Solver- & Static-Analysis-Tests laufen in keiner CI-Pipeline |
| Rust 28 geschützte lokale Crates (`crates/`, `crates_movy_adapted/`, `adapters/`, `agents/`) | `27` | `93` | `27/27` (Root + Adapted) | Gut in CI (`cargo test --workspace`), aber nur auf `main` |
| **Gesamt** | **`182`** | **`957`** | **~`48 %` der Dateien** | **Kritischer Blindfleck in `.github/workflows/ci.yml` & `azure-pipelines.yml`** |

### Direkt gemessene Read-Only-Prüfergebnisse auf `c8eaacf` (Windows `.venv`, 23.11.2026)
1. **Pytest-Vollkollektion (`tests/` + `research/quality_atlas/`):**
   - Befehl: `.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --collect-only -q tests/ research/quality_atlas/`
   - Ergebnis: **`582 tests collected in 5.65s`**, Exit `0`, **0 Import-/Syntaxfehler**.
2. **Benchmark der 23 neuesten 2026-11-23-, PKG-24/25-, GitOps- & Quality-Atlas-Testdateien:**
   - Ergebnis: **`129 passed, 1 skipped, 48 subtests passed in 35.27s`**, Exit `0`.
   - Einziger Skip: `tests/test_defref_cross_language.py:16-18` (`rustc` fehlt auf Windows PATH; läuft nativ auf Linux/Azure VM).
3. **CI-Konfigurationsbefunde (`.github/workflows/ci.yml:4-7,51-74,122`, `azure-pipelines.yml:3-11,97,151-174`):**
   - Beide Pipelines triggern **nur auf `main`**, nicht auf `feat/movy-01-06-integration`.
   - Beide Pipelines führen eine veraltete, fest verdrahtete Liste aus `21` Python-Dateien und `12` Rust-Controller-Integrationstests aus und ignorieren `64` Python-Dateien, `13` Rust-Controller-Integrationstests und `25` Movy-Testdateien.
4. **Reale Architektur- & Verhaltenslücken, die durch fehlende Kombinations-/Negativtests bisher durchgerutscht sind:**
   - **L1 (`parallel_validation_queue` ohne Consumer):** `rust_controller/src/main.rs:1208,3204,3555-3559,4376` schreibt `parallel_validation_queue`, übergibt bei der Gate-Auswertung aber `FrameworkValidationEvidence::default()` ohne echte Rückführung der Verifier-Ergebnisse.
   - **L2 (`UNPROVEN` → `rejected_fps` / FP-Strafe):** Obwohl `rust_controller/src/result_schema.rs:163-190` bereits `EvidenceDisposition::{Unverified, Falsified}` unterscheidet, landen in `rust_controller/src/main.rs:3602-3623` weiterhin alle nicht-E2/E3-Kandidaten in `rejected_fps` → `WITNESS_REJECTED_FP` → `bandit_policy.rs:465-478` (`should_record_pull: true`, `trigger_sophia_negative_cache: true`, Cognee-Penalty `[-0.40, -0.15]`).
   - **L3 (`Commands::Audit` / `Commands::Sync` Gate-Bypass):** `main.rs:671` (`Sync`) und `main.rs:4552` (`Audit`) sowie `edge_memory/sync_unified_multi_graph.py:1002-1013` nutzen keine gemeinsame `classify_reward_disposition`-Gate-Grenze.
   - **L4 (`StructuralFallbackIncomplete` ohne Bandit-Guard):** `rust_controller/src/kuzu_cache.rs:33-56` klassifiziert `StructuralFallbackIncomplete` / `IndexUnavailableFailClosed` / `LockedDegraded` sauber, aber `bandit_policy.rs:460-545` besitzt keinen Guard, der bei unvollständigem Kùzu-Index Pull/Reward/Penalty blockiert.
   - **L5 (Leontief ohne produktiven Leser):** `src/sui_audit_workflow/nonlinear_graph_engine.py:146-191` (`compute_leontief_contagion`) und `research/quality_atlas/effort_leontief.py` sind lokal getestet, werden aber von `scripts/shadow_movy_l0_l9_engine.py` und `rust_controller` noch nicht konsumiert (`docs/reports/2026-11-23-leontief-runtime-gap.md:13-18`).
   - **L6 (`movy sui static-analysis` `6/13`):** Trotz `0x6`-Clock-Fix (`5f5b092`, `static_analysis.rs:49-58`) scheitern auf Live-Paketen (`deepbook`, `pyth_oracle`, `suilend`) weiterhin `7/13` Pakete an `move-model/src/model.rs:1706` (`rc=101`, `#326`).

---

## 1. Vollständiges Testinventar (Ist-Stand, `182` Dateien / `957` Tests)

### 1.1 Python-Testsuiten (`tests/` — `80` Dateien, `464` Funktionen)

| Domäne | Dateien (Anzahl) | Testfunktionen | Zentrale Dateien |
|---|---:|---:|---|
| **Core Schemas, Contracts, PropertySpec & Parity** | 9 | 89 | `test_audit_schemas.py` (`34`), `test_canonical_docs_and_contracts_parity.py` (`12`), `test_framework_wiring_hardening.py` (`8`), `test_framework_source_index.py` (`7`), `test_property_spec.py` (`7`), `test_protocol_analyzers_and_antifp_gate.py` (`4`), `test_coupling_artifact_integrity_20261123.py` (`2`), `test_campaign_evidence.py` (`1`), `test_rust_controller_pipeline.py` (`1`), `test_p25_security_and_jetson_isolation.py` (`3`) |
| **Kognition, Kùzu CPG/L1/L2, Neo4j, Sophia, Cognee, PUMA, Graphnosis** | 16 | 109 | `test_movy_l0_l9_kuzu_queries.py` (`20`), `test_v11_dataflow_domain_openclaw.py` (`13`), `test_neo4j_cognee_puma_graphnosis.py` (`11`), `test_edge_recovery.py` (`8`), `test_c06_cognitive_end_to_end.py` (`7`), `test_c06c_knowledge_dualgraph_roundtrip.py` (`7`), `test_kuzu_orchestrator_and_adk_wiring.py` (`7`), `test_k1_k2_graph_recall_arrow_and_propertyspec.py` (`6`), `test_p3_knowledge_jsonl_adapter.py` (`6`), `test_phase4_real_graph_ingestion.py` (`5`), `test_k3_k4_movy_cli_replay_parallax_and_experience_loop.py` (`4`), `test_edge_memory_missing_functions.py` (`4`), `test_mcp_cognee_feedback.py` (`3`), `test_memory_preservation.py` (`3`), `test_knowledge_readback_selection_20261123.py` (`1`), `test_offline_penalty_parity_contract.py` (`2`) |
| **Scheduler, UCB1, Leontief, SMT-Racer & Movy-Supervision** | 9 | 56 | `test_movy_process_supervision.py` (`23`), `test_dual_solver_smt_racer.py` (`6`), `test_scheduler.py` (`5`), `test_tb1_tb5_triplet_bandit.py` (`5`), `test_pyth_price_info_reader.py` (`4`), `test_leontief_synthetic_scenario_20261123.py` (`3`), `test_ucb_python_reward_parity_20261123.py` (`3`), `test_solver_witness_injection_contract.py` (`2`), `test_controller_ucb_receipt_20261123.py` (`1`) |
| **PKG-05 bis PKG-25C Regressionssuiten** | 17 | 78 | `test_pkg05_pkg08_memory_and_puma.py` (`7`), `test_pkg13_cpg_treesitter_and_movy_analysis.py` (`4`), `test_pkg14_autonomous_non_triplet_multi_pool_invariants.py` (`3`), `test_pkg16_denksystem_python_bridges.py` (`3`), `test_pkg17_live_dataflow_and_nonzero_smt.py` (`4`), `test_pkg18_live_cognition_and_registry.py` (`5`), `test_pkg20_kuzu_vectors_pyth_failclosed.py` (`4`), `test_pkg21_blindreview_and_bq_vectors.py` (`3`), `test_pkg22_cpg_vector_migration_provenance_and_ucb.py` (`5`), `test_pkg22_orchestrator_and_adk_gaps.py` (`5`), `test_pkg23_bq_graph_tvfs.py` (`2`), `test_pkg23_puma_cognee_multigraph_gaps.py` (`4`), `test_pkg23_wiring_matrix_and_prover_smt.py` (`6`), `test_pkg23_zero_belobog_and_adk_hygiene.py` (`3`), `test_pkg24_semantic_loop_leontief_and_otel.py` (`7`), `test_pkg25_kuzu_ipc_and_knowledge_stores.py` (`4`), `test_pkg25c_defensive_invariant_crosscheck.py` (`8`) |
| **Knowledge-Stores, Codewissen, Offline-BQ & DEFREF Provenance** | 14 | 64 | `test_codewissen_static_map.py` (`12`), `test_bq_row_check.py` (`8`), `test_sync_desktop_ro_and_bq_backup.py` (`6`), `test_bq_export_subset.py` (`5`), `test_defref_receipt_20261122.py` (`5`), `test_offline_timeseries_parity.py` (`5`), `test_verified_knowledge_store_reader_20261123.py` (`5`), `test_bq_consumer_readback_contract.py` (`4`), `test_bq_export_receipt.py` (`4`), `test_codewissen_selection_reader.py` (`4`), `test_snapshot_timestamp_audit.py` (`4`), `test_verifikationswissen_manifest_20261123.py` (`2`), `test_bq_digest_type.py` (`1`), `test_defref_cross_language.py` (`1`) |
| **Telemetrie (`:9090`/`:9101`), Exporter, GitOps, Release & CI** | 15 | 68 | `test_exporter_movy_liveness.py` (`16`), `test_ca2_ca3_telemetry_and_4maps.py` (`12`), `test_release_manifest.py` (`9`), `test_telemetry_engine_9090.py` (`8`), `test_gitops_guard.py` (`7`), `test_telemetry_metric_provenance.py` (`6`), `test_platforms_telemetry_and_gcs_sync.py` (`5`), `test_shadow_runtime_snapshot.py` (`5`), `test_ca1_vm_agent_worker.py` (`4`), `test_ci_stage_summary.py` (`4`), `test_exporter_pyth_writer_contract_20261123.py` (`3`), `test_telemetry_and_storage_resync.py` (`2`), `test_ci_junit_collection.py` (`1`), `test_exporter_summary_fallback_isolation.py` (`1`) |

### 1.2 Quality Atlas & Leontief (`research/quality_atlas/` — `5` Dateien, `31` Tests + CLI-Checks)
- `research/quality_atlas/test_atlas.py` (`9` Tests): Multihop-Graph, Stichtags-Cutoff *vor* Traversierung, Duplikat-/Dangling-/Datums-/Quell-Abweisung.
- `research/quality_atlas/test_effort_leontief.py` (`5` Tests): Prozessisolierter Stichtag, Referenzfall `[4.0, 3.0, 0.75] h`, isolierte Komponente `0` Fremdaufwand, Instabilitäts-/Ungültigkeits-Fail-Closed, Determinismus.
- `research/quality_atlas/test_evidence_cube.py` (`6` Tests): Zielidentität, Cutoff-Sichtbarkeit, Reihenfolge-Determinismus, keine Rank-Felder, CLI-Atomarität.
- `research/quality_atlas/test_release_learning.py` (`7` Tests): Prequential Hedge, No-Lookahead-Garantie (Labels `>= forecast_time` leaken nie), Brier-MSE, Gleichzeitigkeit, Grenzen.
- `research/quality_atlas/test_synthetic_candidate_selection_contract.py` (`4` Tests): Wissen ändert Prior-Wahl ohne Fake-Reward/Arm-Mutation, Tie-Break, Stale/Nonfinite/Unstable Fail-Closed.
- Zusatz-CLI-Checks: `research/quality_atlas/five_conditions.py --test` (`2` Architektur-Prüfungen) und `effort_leontief.py effort_scenarios.json` (`scenario_only=true`, `residual_max=0.0`).

### 1.3 Rust `rust_controller/` (`45` Dateien, `298` `#[test]`-Funktionen)
- **Inline-Unit-Tests (`rust_controller/src/*.rs`, `20` Dateien, `107` Tests):**
  - `vm_execution_bridge.rs` (`28`), `main.rs` (`16`), `generated_invariants.rs` (`13`), `framework_adapters.rs` (`9`), `property_spec.rs` (`8`), `parallax_fork.rs` (`7`), `scheduler.rs` (`6`), `search_space_4d.rs` (`6`), `validation_gate.rs` (`6`), `storage_router.rs` (`4`), `prover_smt.rs` (`3`), `scheduler_mmode.rs` (`3`), `multi_protocol_aggregator.rs` (`2`), `search_planner.rs` (`2`), `cloud_sync.rs` (`1`), `dual_graph.rs` (`1`), `lib.rs` (`1`: `bound_local_crates_count() == 28`), `mission_filter.rs` (`1`), `monitor.rs` (`1`), `result_schema.rs` (`1`).
- **Integrationstests (`rust_controller/tests/*.rs`, `25` Dateien, `191` Tests):**
  - **In CI (`12`):** `ucb1_exploration.rs` (`21`), `v11_dataflow_domain_openclaw.rs` (`19`), `test_canonical_structures.rs` (`17`), `math_recovery.rs` (`13`), `ci_offline.rs` (`7`), `framework_evidence.rs` (`7`), `test_4d_search_space_and_ucb1.rs` (`6`), `c06_cognitive_loop.rs` (`4`), `grpc_replay_guardrails.rs` (`4`), `property_restoration.rs` (`4`), `movy_guardrails.rs` (`3`), `sync_input.rs` (`2`).
  - **NICHT in CI (`13` — `84` ungetestete Regressionen in CI!):** `v14_zero_mock_and_ucb_regressions.rs` (`14`), `p3_target_binding_regressions.rs` (`12`), `v13_package_b_regressions.rs` (`7`), `pkg18_live_loop_regressions.rs` (`6`), `pkg22_consumer_failclosed_and_ucb_harmony.rs` (`6`), `pkg25_ucb_knowledge_and_parallel_validation.rs` (`6`), `pkg20_workboard_and_adaptive_loop_regressions.rs` (`5`), `pkg21_blindreview_and_crate_wiring_regressions.rs` (`4`), `v13_package_cd_regressions.rs` (`4`), `pkg24_feedback_loops_and_invariants.rs` (`3`), `pkg25_evidence_disposition.rs` (`3`), `graphnosis_status_invalidation_regressions.rs` (`1`), `kuzu_full_index_ipc_receipt_regression.rs` (`1`).

### 1.4 Rust `external_frameworks/movy/` (`25` Dateien, `71` `#[test]`-Funktionen — `0` in CI!)
- **`movy` Binary (`19` Tests):** `prepare.rs` (`7`), `fuzz.rs` (`4`), `static_analysis.rs` (`4`, inkl. `5f5b092` `0x6`-Fix), `env.rs` (`2`), `trace.rs` (`2`, inkl. `ef552fb` prior-checkpoint Fail-Closed).
- **`movy-fuzz` (`24` Tests):** `operations/sui_fuzz.rs` (`6`), `mutators/sequence/append.rs` (`5`, Laws 2–4), `executor.rs` (`4`, Cognition-Control), `flash.rs` (`3`, Pyth-VAA-Guard & Nemo), `solver.rs` (`3`, Z3 unsupported-type Fail-Closed), `input.rs` (`2`), `oracles/sui/proceeds.rs` (`1`), `sched.rs` (`1`).
- **`movy-fork-tests` (`10` Tests):** `test_mode.rs` (`3`), `tracer_hooks.rs` (`3`), `build_isolation.rs` (`2`), `misc.rs` (`1`), `smoke.rs` (`1`).
- **`movy-replay` (`5`), `movy-sui` (`7`), `movy-types` (`5`):** `env.rs` (`3`), `tracer/fuzz.rs` (`1`), `tracer/tree.rs` (`1`), `compile.rs` (`4`), `database/graphql.rs` (`2`), `rpc/graphql.rs` (`1`), `test_report.rs` (`5`).

### 1.5 Rust 28 geschützte lokale Crates (`27` Dateien, `93` `#[test]`-Funktionen)
- `crates/` (`9` Dateien, `32` Tests): `validators` (`11`), `property-backends` (`8`), `campaign-controller` (`7`), `replay` (`4`), `graph-projection` (`1`), `model-router` (`1`).
- `crates_movy_adapted/` (`7` Dateien, `24` Tests): `smt` (`5`), `orchestrator` (`4`), `dof`/`flash`/`graph`/`oracles`/`sequence` (je `3`).
- `adapters/` (`5` Dateien, `24` Tests): `sui-simulation` (`6`), `decompiler` (`5`), `sui-prover` (`5`), `rust-fuzz` (`4`), `sui-compiler` (`4`).
- `agents/` (`6` Dateien, `13` Tests): `framework-specialist` (`3`), `domain-curator`/`maintenance`/`planner`/`skeptic`/`specification-author` (je `2`).

### 1.6 Umwelt-Skips & Fixture-Abhängigkeiten (Transparenzliste)
- **Explizite `pytest.skip`-Stellen (`8` Stellen):** `kuzu` nicht installiert (`test_kuzu_orchestrator_and_adk_wiring.py:94`, `test_v11_dataflow_domain_openclaw.py:57,68,111,450`), `z3-solver` nicht installiert (`test_v11_dataflow_domain_openclaw.py:236`), Live-LAN Neo4j `:7687` offline (`test_neo4j_cognee_puma_graphnosis.py:224`), `data/memory/asi_arch_memory.db` nicht vorhanden (`test_pkg05_pkg08_memory_and_puma.py:96`), `rustc` fehlt (`test_defref_cross_language.py:16-18`).
- **Rust `#[ignore]`:** `0` ignorierte Tests in `rust_controller` und `movy` (sehr gesund — darf nicht durch stilles `#[ignore]` verwässert werden).
- **Getrackte vs. host-lokale Test-Fixtures:** `artifacts/ref-run-2026-11-17` ist mit `41` Dateien in Git getrackt (CI-sicher); `data/knowledge/codex_model_router_8_couplings_specs.json` und `data/knowledge_stores/*/STORE_MANIFEST.json` sind getrackt. Nicht getrackte lokale Großartefakte (`373740 .jsonl.gz`, lokale `asi_arch_memory.db`, LAN-Neo4j `:7687`) müssen sauber per Pytest-Marker (`@pytest.mark.live_lan`, `@pytest.mark.large_corpus`) getrennt werden statt über fragile `-k "not ..."`-Strings.

---

## 2. Modul-Unit- & Property-Testplan (Soll-Matrix je Architekturschicht)

| Schicht | Module | Bestehende Abdeckung | Identifizierte Lücke | Neue Pflicht-Unit- & Property-Tests |
|---|---|---|---|---|
| **A. Daten, IPC & Single-Writer** | `edge_memory/kuzu_cpg_engine.py`, `rust_controller/src/kuzu_cache.rs`, `storage_router.rs` | `test_pkg25_kuzu_ipc_and_knowledge_stores.py`, `kuzu_full_index_ipc_receipt_regression.rs` | `bq_corpus_vectors_persisted` zählt Eingabelänge statt Upsert-Rückgabe (`shadow_movy_l0_l9_engine.py:2484`); kein Concurrent-Lock-Stresstest | `test_cpg_upsert_return_matches_db_count_and_exporter_payload`; `test_kuzu_single_writer_concurrent_reader_never_corrupts_or_lies` |
| **B. Bytecode-Kartografie & Dekompilierung** | `external_frameworks/movy/crates/movy/src/sui/static_analysis.rs`, `prover_smt.rs`, `adapters/decompiler` | `static_analysis_fallback_tests` (`4/4`), `prover_smt` (`3/3`), `decompiler` (`5/5`) | `move-model/src/model.rs:1706` Panic (`rc=101`) auf `7/13` Real-Paketen (`deepbook`, `pyth_oracle`, `suilend`); kein Upgrade-V1→V2-Bytecode-Diff-Test | `test_static_analysis_module_address_alias_no_model_1706_panic`; `test_revela_mv_to_treesitter_cpg_roundtrip_preserves_upgrade_lineage` |
| **C. Domänenwissen & 5 Stores** | `scripts/indexing/verified_knowledge_store_reader.py`, `codewissen`, `data/knowledge/*` | `test_verified_knowledge_store_reader_20261123.py`, `test_codewissen_static_map.py`, `test_pkg25_kuzu_ipc...` | Fehlender Signatur-/Review-Trust-Root-Test; keine Prüfung, dass `E1_PRIOR` nie in `E2`/`E3`-Zähler einfließt | `test_five_stores_e1_prior_isolation_across_all_readers`; `test_store_manifest_and_record_dual_tamper_rejected_by_external_pin` |
| **D. Adaptives Leontief & Quality Atlas** | `research/quality_atlas/*`, `src/sui_audit_workflow/nonlinear_graph_engine.py`, `combinatorics_engine.py` | `research/quality_atlas/test_*.py` (`31`), `test_leontief_synthetic_scenario_20261123.py`, `test_pkg24...` | Kein Sparse-Solver-/Neumann-Fehlerschranken-Property-Test; kein produktiver Consumer-Readback-Test in `shadow_movy_l0_l9_engine.py` | `test_adaptive_leontief_sparse_vs_dense_residual_lt_1e9` (Property-Test über 100 zufällige DAGs & gedämpfte Zyklen); `test_leontief_to_scheduler_prior_readback_changes_rank_not_reward` |
| **E. UCB1 & 4D MAP-Elites** | `src/sui_audit_workflow/scheduler.py`, `rust_controller/src/scheduler.rs`, `scheduler_mmode.rs`, `bandit_policy.rs` | `ucb1_exploration.rs` (`21`), `test_ucb_python_reward_parity_20261123.py` (`3`), `pkg22...` (`6`) | Python/Rust testen nur Konstanten-Regex, keine identische Trajectory-Parität über 50 Züge; `StructuralFallbackIncomplete` nicht im Bandit gesperrt | `test_python_rust_ucb1_50step_trajectory_bit_tolerance_1e9`; `test_bandit_structural_fallback_incomplete_zero_pull_zero_reward` |
| **F. Movy v0.0.4, Dual-Solver & Prover** | `external_frameworks/movy/crates/movy-fuzz/*`, `scripts/movy_dual_solver_sync_orchestrator.py` | `movy-fuzz` (`24`), `test_pkg25c_defensive_invariant_crosscheck.py` (`8`), `test_solver_witness_injection_contract.py` (`2`) | `ef552fb` (`trace.rs` `2` Tests) noch 0/2 auf Linux-VM gelaufen; uncommitteter `fuzz.rs`-Diff ohne Regressionstest; `parallel_validation_queue` ohne Consumer-Test | `test_parallel_validation_queue_writer_to_verifier_to_aggregate_roundtrip`; `test_movy_laws_1_to_4_clock_lag_and_upgrade_skew_property` |
| **G. Gate A–D, PARALLAX & Anti-FP** | `rust_controller/src/result_schema.rs`, `validation_gate.rs`, `parallax_fork.rs`, `main.rs` | `pkg25_evidence_disposition.rs` (`3`), `pkg25_ucb_knowledge_and_parallel_validation.rs` (`6`), `parallax_fork.rs` (`7`) | `main.rs:3602-3623` klassifiziert `Unverified` weiter als `rejected_fps`; `Commands::Audit`/`Sync` umgehen gemeinsames Gate | `test_daemon_audit_sync_single_reward_disposition_gate`; `test_unverified_e1_never_enters_rejected_fps_s7_or_cognee_penalty` |
| **H. Gedächtnis-Rückführung (Sophia/Cognee/Graphnosis/PUMA/Neo4j)** | `edge_memory/{sophia,cognee,graphnosis,puma,sync_unified_multi_graph}*` | `test_c06c...`, `test_neo4j_cognee_puma_graphnosis.py`, `graphnosis_status_invalidation_regressions.rs` | Keine gemeinsame Cold-Restart-Parität über alle 5 Stores nach Upgrade-Event (`upgraded_from`) | `test_upgrade_invalidation_propagates_cpg_dualgraph_sophia_next_cycle`; `test_cognee_ecl_penalty_strictly_falsified_only_never_unproven` |
| **I. Telemetrie, Ops, GitOps & Regeln** | `scripts/monitoring/*`, `scripts/release/gitops_guard.py`, `rust_controller/src/monitor.rs`, `lib.rs` | `test_gitops_guard.py` (`7`), `test_exporter_movy_liveness.py` (`16`), `test_canonical_docs_and_contracts_parity.py` (`12`) | Exporter liest Felder, die Status-JSON nicht schreibt (`L4`); kein automatischer OpenClaw-Foundry-Only-Test in Pytest | `test_exporter_cpg_vector_metrics_match_snapshot_or_emit_nan_unavailable`; `test_openclaw_foundry_only_zero_gemini_and_28_crates_guard` |

---

## 3. Paarweise & Mehrdimensionale Kombinations-Integrationstests

### 3.1 Paarweise Schnittstellen-Matrix (10 Pflicht-Kopplungen)

Jeder Integrationstest prüft zwingend eine **geschlossene 8-Glieder-Kette** (`Quelle → Caller → Eingabe → Verarbeitung → Ausgabe → Writer → Leser → nächste Entscheidung`) über isolierte `tmp_path`-Artefakte (0 Produktions-DB-Zugriffe):

| ID | Kopplung (Paar) | Geprüfte Schnittstelle & Beweiskriterium |
|---|---|---|
| **PAIR-01** | `5 Knowledge-Stores × Quality Atlas / Leontief` | Hash- & review-geprüfte Store-Records speisen den Atlas-Stichtagsgraphen und Leontief-Prior-Vektor; `pending`-Records bleiben ausgeschlossen (`0` Einfluss), `approved` verschiebt Prior ohne Reward-Änderung (`reward == 0.0`). |
| **PAIR-02** | `Leontief/Atlas × Kùzu-CPG (64-d Vectors)` | `CpgVectorNode`-Upsert liefert exakte geschriebene Zeilenzahl, exportiert `kuzu_cpg_live_snapshot.json` mit `vector_boost_by_target`, und der Leser (`shadow_movy_l0_l9_engine.py`) wendet den kombinierten Vektor-+Leontief-Prior deterministisch an. |
| **PAIR-03** | `Kùzu-L2-SHM-Index × UCB1 + 4D MAP-Elites` | `FreshIndex`/`CachedL2` liefern W1..W10-Hints in die 4D-Zelle und verschieben Arm-Priorität innerhalb der 1/(1+pulls)-Schranke; Digest-Drift (`kuzu_l2_summary.json` ≠ `index.json`) oder `WITHDRAWN_FAIL_CLOSED` erzwingt sofort `IndexUnavailableFailClosed` + 0 Fake-Pulls. |
| **PAIR-04** | `UCB-Scheduler × Movy v0.0.4 (IPC + Hydration)` | `movy_control_<target>.json` (atomarer Rename) steuert `movy-fuzz` (`apply_cognition_control`), `grpc_hydration_receipt.json` bindet Checkpoint + RPC + sortierte Objekt-IDs via SHA-256-Preimage; manipulierte Receipt-Objekte werden erkannt. |
| **PAIR-05** | `Bytecode (.mv) / Revela × AST/CFG/CPG & Static Analyzers` | Bytecode → `Revela` → Move-Quelltext → Tree-Sitter/Move-Model (`CfgBlock`/`AstNode`/`CpgNode`) → `MoveScanner`/`Skry`/`Knowdit` + `movy sui static-analysis` (inkl. `upgraded_from`-Alias & `0x6`-Ausschluss ohne `model.rs:1706`-Panic). |
| **PAIR-06** | `Movy E1-Crash × Dual-Solver Z3/CVC5 + Sui-Prover + parallel_validation_queue` | Ein E1-Crash landet in `parallel_validation_queue` (`pending`), wird an 2 orthogonale Familien (z. B. `Z3/CVC5` + `Sui-Prover`) auf **identischer** SHA-256-gebundener Formel/Ziel-ID gesendet, und der Consumer aggregiert beide Quittungen zurück in `FrameworkValidationEvidence`. |
| **PAIR-07** | `Orthogonal Verifier × PARALLAX Replay + Gate A–D` | Echte unsigned BCS-`TransactionData::V1`-Bytes laufen gegen isolierten lokalen PARALLAX-Mock/Fork + Patched-Control; strenge Einstufung `E1` vs. `E2` (`patched <= 0`, 2 Familien, gleicher Digest) vs. `E3` (`unpatched > $100`, `checkpoint`, `verifier_signed_off`). |
| **PAIR-08** | `Gate A–D × Sophia III / Cognee ECL / Graphnosis / Neo4j / PUMA` | `E2`/`E3` → `CONFIRMED` in Graphnosis & Neo4j; `FALSIFIED` → S7 + Sophia-Negative-Cache + Cognee-Penalty `[-0.40, -0.15]`; `UNPROVEN` → `HYPOTHESIZED` (0 Penalty, 0 S7, 0 Negative-Cache). |
| **PAIR-09** | `Persisted State × Cold-Restart → Zyklus N+1` | Nach Prozessende und Neustart lesen Rust-Controller + Python-Engine alle 5 Dateien neu ein; ein `FALSIFIED`-Arm wird im Zyklus N+1 messbar herunterpriorisiert, ein `E2`-Erfolg erhöht den Arm-Mean (`gamma=0.95`), ein `upgraded_from`-Event invalidiert gezielt nur das betroffene Modul. |
| **PAIR-10** | `Runtime Artifacts × Prometheus (:9090/:9101) × GitOps Guard` | Exporter-Metriken stimmen 1:1 mit Snapshot-/Receipt-Daten überein (bei fehlender Quelle `NaN`/Explizit-Status, nie Scheinzahl), und `gitops_guard.py` blockiert zuverlässig temporäre DB-/Snapshot-Artefakte vor Staging. |

### 3.2 End-to-End 7-Achsen-Kombinationsszenarien (`KOMB-01..KOMB-06`)

Diese sechs Szenarien testen die gesamte Kette `Domänenwissen × Leontief/Atlas × Kùzu-CPG × UCB-Scheduler × Movy/Revela/SMT/Prover × Gate A–D × Sophia/Cognee-Readback` deterministisch in isolierten Temp-Verzeichnissen (ohne Live-Cloud/Mainnet):

1. **`KOMB-01` — Prior-Steuerung ohne Reward-Kontamination (`E1_PRIOR` End-to-End):**
   - *Setup:* 2 gleich bewertete Zielmodule `mod_a`, `mod_b` + 1 review-freigegebener Domänen-Record + Leontief-Kopplung auf `mod_b` + `CpgVectorNode`-Boost.
   - *Soll-Wirkung:* Zyklus 1 wählt `mod_b` vor `mod_a`; **alle** UCB-Pulls/Rewards vor echter Ausführung bleiben `0`, `E1`-Prior-Flag erhalten, `E2=0`, `E3=0`.
2. **`KOMB-02` — Zweizeugen-Techniknachweis mit Patched-Control (`E2` End-to-End):**
   - *Setup:* E1-Crash in `parallel_validation_queue` → Consumer führt `Movy` + `Sui-Prover` (2 disjunkte Familien, identischer `target_digest`) + gemessene Patched-Control (`patched_profit_usd = 0.0`, `unpatched_profit_usd = 25.0 <= $100`) aus.
   - *Soll-Wirkung:* `StrictGateVerdict` = `TECHNICAL_WITNESS_SUB_THRESHOLD` (`E2`), Markov bleibt bei `S6IndependentCheck` (nie `S7`, nie `S8`), UCB-Reward = `0.75`, Graphnosis `CONFIRMED`, Cognee-Penalty = `0.0`.
3. **`KOMB-03` — Mainnet-Checkpoint-Fork-Nachweis (`E3` End-to-End, lokal isoliert):**
   - *Setup:* Wie `KOMB-02`, aber mit lokalem BCS-Fork-Receipt `unpatched_profit_usd = 150.0 > $100`, `patched_profit_usd = 0.0`, `checkpoint = Some(341905794)`, `verifier_signed_off = true`.
   - *Soll-Wirkung:* `E3` (`S8AcceptedBounty`), UCB-Reward = `1.00`, StorageRouter-Writeback mit vollständigem 6-Tupel-Provenienz-Receipt; ohne `verifier_signed_off` oder ohne `checkpoint` sofortiger Rückfall auf `E2`, ohne `patched_profit_usd` sofortiger Rückfall auf `E1`.
4. **`KOMB-04` — Echte Widerlegung (`FALSIFIED`) + Erfahrungs-Rückinjektion über Cold-Restart:**
   - *Setup:* Kandidat reproduziert auf gepatchtem Ground-Truth (`patched_gt_false_positives = 1`).
   - *Soll-Wirkung:* `EvidenceDisposition::Falsified` → `S7NegativeCache`, Cognee-Penalty `[-0.40, -0.15]` (idempotent per Job-ID), Sophia-Negative-Cache-Eintrag; nach Cold-Restart überspringt Zyklus N+1 das widerlegte Ziel/Arm-Paar deterministisch.
5. **`KOMB-05` — Paket-Upgrade (`V1 → V2`, `upgraded_from`) & Oracle/State-Lag-Invalidierung:**
   - *Setup:* Modul `pool_v1` im Sophia-Negative-Cache & Dual-Graph; Upgrade-Event `pool_v2 (upgraded_from=pool_v1)` + `W2_VERSION_SKEW`-Kante.
   - *Soll-Wirkung:* Dual-Graph markiert nur Kanten von `pool_v1` als `STALE`; Sophia-Cache für `pool_v1` gilt nicht für `pool_v2`; Leontief-/CPG-Prior hebt `pool_v2` an; Movy-Law-2 (`clock_lag`) + Upgrade-Skew-Property werden im nächsten Zyklus selektiert.
6. **`KOMB-06` — Mehrfach-Degradation (Fail-Closed-Kaskade):**
   - *Setup:* Gleichzeitig `KuzuReadOutcome::StructuralFallbackIncomplete`, veralteter Pyth-Timestamp (`stale`), `Z3`-Timeout (`rc=124`), und `UNPROVEN` (`MISSING_PROVENANCE`).
   - *Soll-Wirkung:* **0** UCB-Pulls, **0.0** Reward, **0.0** Cognee-Penalty, **0** S7-Übergänge, **0** generierte PTB-Seeds, Exporter meldet ehrliche Degradations-/NaN-Metrik statt Scheinwert.

---

## 4. Pflicht-Katalog Negativer & Adversarialer Kontrolltests (`NEG-01..NEG-14`)

Jede Abnahme (PR-Merge oder VM-Canary) **MUSS scheitern**, wenn auch nur einer dieser 14 Kontrolltests rot ist:

| ID | Angriff / Fehlerklasse | Exakte Soll-Assertion (Fail-Closed) | Ist-Status & Anker |
|---|---|---|---|
| **NEG-01** | `StructuralFallbackIncomplete` / `LockedDegraded` / `IndexUnavailableFailClosed` | `should_record_pull == false`, `reward == 0.0`, `cognee_penalty_delta == 0.0`, IPC-Stamp `kuzu_index_complete == false` | Teilweise (`kuzu_full_index_ipc_receipt_regression.rs`), **Bandit-Guard FEHLT** (`bandit_policy.rs:460-545`) |
| **NEG-02** | `UNPROVEN` (`MISSING_EVIDENCE` / `MISSING_PROVENANCE` / Timeout) vs. `FALSIFIED` | `UNPROVEN` erzeugt **kein** `rejected_fps`, **kein** `S7NegativeCache`, **keine** Cognee-Penalty (`0.0`); Reason-String allein kann `FALSIFIED` nicht fälschen | Schema-Test vorhanden (`pkg25_evidence_disposition.rs:25-77`), **Daemon-Wiring in `main.rs:3602-3623` noch DEFEKT** |
| **NEG-03** | Vakuose Move-Assertion (`assert!(true, 0)`, `requires(P) -> ensures(P)`) & historische 8-Couplings | `PropertySpec.compile_move_regression_test()` wirft `ValueError("non-vacuous")`; historische Couplings bleiben `E1`-Referenz (`0` bestandene Ausführung) | Vorhanden (`test_coupling_artifact_integrity_20261123.py`, `vm_execution_bridge.rs:6088`) |
| **NEG-04** | Synthetische / Calibration / Mock / Ungrounded SMT-Witnesses | `reward == 0.0`, `should_record_pull == false`, `parallel_verifier_dispatch == []`, `0` injizierte PTB-Seeds in IPC/Corpus | Vorhanden (`pkg25_ucb_knowledge_and_parallel_validation.rs:113-129`, `test_solver_witness_injection_contract.py`) |
| **NEG-05** | Stale-Timestamp / Future-Clock / Pyth-Dummy-VAA / fehlender Prior-Checkpoint | `probe_kuzu_cpg_live_snapshot` lehnt `stale_or_future` ab; `flash.rs` lehnt kurze Dummy-VAA ab; `pyth_price_info_reader` lehnt stale PARALLAX-Preis ab; `trace.rs` lehnt Genesis/fehlenden Prior-Checkpoint ab | Vorhanden (`test_pkg25_kuzu_ipc...`, `test_pyth_price_info_reader.py`, `flash.rs`, `trace.rs` — `trace.rs` noch auf Linux ausführen!) |
| **NEG-06** | Duplicate-Job-ID / Duplicate-Record-ID / Doppel-Replay | Duplicate `record_id` in Store-Manifest → `KnowledgeStoreUnavailable`; doppelte `job_id` in Cognee/Sophia/UCB → idempotente Ablehnung (kein Doppel-Pull, kein Doppel-Penalty) | Store-Duplikat vorhanden (`test_verified_knowledge_store_reader_20261123.py:70-79`); **Daemon-Job-ID-Dedup-Test FEHLT** |
| **NEG-07** | Cold-Restart-Parität über frische OS-Prozesse | Reopen von SQLite (`mode=ro`), Kùzu, Cognee-JSON, UCB-State und Atlas-Stichtag liefert byte-/wertgleichen Zustand ohne stilles Nullsetzen | Verstreut vorhanden (`test_defref_cross_language.py`, `test_effort_leontief.py`, `test_codewissen_selection_reader.py`); **kombinierter 5-Store-Cold-Restart-Test FEHLT** |
| **NEG-08** | Kùzu Single-Writer Lock, `PRODUCTION_DB_RESET_FORBIDDEN`, Torn-WAL-SIGSEGV | `reset_existing=True` auf Prod-Pfad → `RuntimeError("PRODUCTION_DB_RESET_FORBIDDEN")`; Torn-WAL wird verschoben (`.wal.quarantined_*`), nie gelöscht; Lock → frischer Snapshot oder `NaN` | Vorhanden (`test_pkg25_kuzu_ipc...`, `test_k1_k2...`) |
| **NEG-09** | `0x6` Clock Shared Object & fehlende transitive Pakete (`move-model:1706`) | `static_analysis_system_package_ids()` enthält nur `0x1, 0x2, 0x3` (nie `0x6`); fehlende transitive Dep bricht sauber *vor* `run_all()` ab; Address-Aliasing verhindert `model.rs:1706` Panic | `0x6`-Fix vorhanden (`5f5b092`, `static_analysis.rs:49-58`); **`model.rs:1706`-Regressionstest FEHLT noch** |
| **NEG-10** | Leontief & Atlas Numerik- & Lookahead-Guards | $\rho(\alpha_t A_t) \ge 1$, `NaN`/`Inf`, negative Einträge, Dimensionsfehler, fehlende Einheiten, Future-Labels (`t_label >= t_forecast`) → harter Fail-Closed (`ValueError`) | Vorhanden (`test_leontief_synthetic_scenario_20261123.py`, `test_pkg25c...`, `test_release_learning.py`) |
| **NEG-11** | `Commands::Audit` & `Commands::Sync` Gate-Bypass | Weder `Audit` noch `Sync` dürfen `measured_reward` oder Cognee-Penalties ohne `classify_reward_disposition`-Gate in Sophia/Neo4j/Telemetrie schreiben | **FEHLT** (offene Lücke L3 / PKG-25C) |
| **NEG-12** | `28` lokale Crates + `pub mod monitor;` + Zero-Belobog + OpenClaw Foundry-Only | `bound_local_crates_count() == 28`; `pub mod monitor;` aktiv; `0` Belobog-Referenzen in aktivem Code; `0` Gemini-Modelle in OpenClaw-Konfig | Crates & Belobog vorhanden (`lib.rs:86`, `test_pkg23_zero_belobog_and_adk_hygiene.py`); **OpenClaw-Foundry-Only-Test in Pytest FEHLT** |
| **NEG-13** | GitOps-Schutz (kein `git add -A`, keine DBs/Secrets/Legacy-Backups) | `gitops_guard.py check-staged` weist `.db`, `.sqlite`, `.legacy_*`, `artifacts/ref-run-*` (unautorisiert) und Secrets hart ab | Vorhanden (`test_gitops_guard.py` `7/7`) |
| **NEG-14** | Offline-BQ & Store Tamper / Path-Traversal / Symlink / Row-Count-Spoof | `../`-Pfade, Symlinks, Digest-Mismatch, Non-String-Digests, falsche `rows_exported` → Exit ≠ 0 ohne Partial-Output | Vorhanden (`test_bq_*`, `test_codewissen_static_map.py`) |

---

## 5. 4-Stufen-Ausführungsarchitektur, Exakte Befehlszeilen & Laufzeitbudgets

### Tier 0 — Schneller Pre-Commit / Entwickler-Gate (**Budget: ≤ 45 s**, lokal Windows `.venv` oder Linux)
Pflicht vor jedem einzelnen Commit auf dem aktiven Feature-Branch:
```powershell
# Windows (.venv Pflicht wegen kuzu/yaml/numpy/fastapi)
.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q `
  tests/test_gitops_guard.py `
  tests/test_coupling_artifact_integrity_20261123.py `
  tests/test_ucb_python_reward_parity_20261123.py `
  tests/test_leontief_synthetic_scenario_20261123.py `
  tests/test_verified_knowledge_store_reader_20261123.py `
  tests/test_pkg25_kuzu_ipc_and_knowledge_stores.py `
  tests/test_pkg25c_defensive_invariant_crosscheck.py `
  tests/test_solver_witness_injection_contract.py `
  tests/test_pyth_price_info_reader.py `
  research/quality_atlas/

.venv\Scripts\python.exe -B research/quality_atlas/five_conditions.py --test
.venv\Scripts\python.exe -B scripts/release/gitops_guard.py check-staged
```
*Abnahme Tier 0:* `0 failed`, `gitops_guard` `ok: true`, JSON-Validierung `python -m json.tool` auf allen geänderten `.json`-Dateien Exit `0`.

### Tier 1 — Vollständiger Offline-PR-Gate (**Budget: ≤ 4 min**, GitHub Actions / Azure Pipelines / Clean Worktree)
Ersetzt die kaputte 21-Datei-Hardcodeliste in `.github/workflows/ci.yml` und `azure-pipelines.yml` durch **Voll-Discovery** mit sauberen Markern:
```bash
# 1. Python: ALLE 85 Testdateien (tests/ + research/quality_atlas/), nur Live-LAN/Large-Corpus ausgeklammert
python -B -m pytest -p no:cacheprovider -q tests/ research/quality_atlas/ \
  -m "not live_lan and not large_corpus" \
  --junitxml=artifacts/test-results/python-full.xml

# 2. Atlas-CLI-Determinismus
python -B research/quality_atlas/five_conditions.py --test
python -B research/quality_atlas/effort_leontief.py research/quality_atlas/effort_scenarios.json

# 3. Source-Index & GitOps-Hygiene
python -B scripts/indexing/build_system_index.py --strict-python
```
*Abnahme Tier 1:* `>= 570 passed`, `0 failed`, `0 unexpected skips`, JUnit-XML erzeugt und nicht leer.

### Tier 2 — Nativer Linux-/Azure-VM-Vollgate (**Budget: ≤ 12 min**, Ziel-VM `shadow-control` Staging-Worktree, `-j 4`)
Prüft alle `462` Rust-Tests (`rust_controller` + `movy` + `28` lokale Crates) sowie Cross-Language-Prozesse mit nativem `rustc`, `z3`, `cvc5`:
```bash
# 1. Format & Clippy
cargo fmt --manifest-path rust_controller/Cargo.toml -- --check
cargo clippy --locked --workspace --all-targets -- -D warnings

# 2. Alle 28 geschützten lokalen Crates (93 Tests)
cargo test --locked --workspace --all-targets
cargo test --locked --workspace --manifest-path crates_movy_adapted/Cargo.toml

# 3. ALLE rust_controller Unit- & Integrationstests (25/25 Dateien, 298 Tests — NICHT nur 12!)
cargo test --locked --manifest-path rust_controller/Cargo.toml --lib --bins --tests

# 4. ALLE Movy v0.0.4 Offline-Tests (inkl. trace.rs ef552fb, static_analysis 5f5b092, Laws 2-4, solver, flash)
cargo test --manifest-path external_frameworks/movy/Cargo.toml -p movy --bin movy
cargo test --manifest-path external_frameworks/movy/Cargo.toml -p movy-fuzz --lib
cargo test --manifest-path external_frameworks/movy/Cargo.toml -p movy-replay --lib
cargo test --manifest-path external_frameworks/movy/Cargo.toml -p movy-types --lib

# 5. Cross-Language Python <-> Rust <-> SQLite Test (benötigt rustc)
.venv/bin/python -B -m pytest -p no:cacheprovider -q tests/test_defref_cross_language.py tests/test_pkg23_zero_belobog_and_adk_hygiene.py
```
*Abnahme Tier 2:* `100 % PASS` (`0 failed`, `0 ignored`), `test_bound_local_crates_count` == `28`, `static_analysis_fallback_tests` `4/4`, `trace.rs` `2/2`, `test_defref_cross_language.py` `1/1` (`0 skipped`).

### Tier 3 — Isolierter Canary-/Staging-Live-Readback (**Budget: ≤ 5 min** nach Dienst-Neustart auf Ziel-VM)
Rein lesende Betriebsabnahme (nur 1 Build-/Deploy-Owner, Backup + atomarer `cp`+`mv`/Symlink):
1. **Binary-Identität:** `sha256sum /usr/local/bin/{shadow-rust-controller,movy}` == `sha256sum /proc/<pid>/exe` (kein veralteter `(deleted)`-Prozess).
2. **Service-Gesundheit:** `systemctl is-active` für alle betroffenen `shadow-*`-Services = `active`, `NRestarts == 0`, `journalctl --since "3 min ago" -p err` = `0` Fehler, `0` `Buffer manager exception`.
3. **Datenfluss-Readback (Writer → Leser → Wirkung):**
   - `movy_engine/kuzu_cpg.db` (strict `read_only=True` oder frischer Snapshot): `CpgVectorNode` vorhanden, Count == Exporter-Metrik.
   - `output_latest/grpc_hydration_receipt.json`: `12/12` Worker mit nicht-leerem `hydrated_objects` & `preimage_match == True`, `0/12` Dummy-VAA.
   - `movy sui static-analysis`: Ziel `13/13` Pakete (Baseline `#326`: `6/13` — Regression `< 6/13` ist sofortiger Rollback-Trigger!).
   - `:9090/metrics` & `:9101/metrics`: HTTP `200`, `0` unerwartete `NaN`, echte Provenienz-Labels.
   - Ressourcen-Guard: Ops-/Telemetry-Agent CPU `< 10 %` (Regression-Check gegen den `#326`-`otelopscol`-100%-CPU-Defekt), RAM-Reserve `>= 25 %`.

### Konkrete CI-Reparaturen (für Track 5 / `@gitops` & Umsetzungswelle)
1. `.github/workflows/ci.yml:4-7` & `azure-pipelines.yml:3-11`: Branch `feat/movy-01-06-integration` in `push`/`pr` aufnehmen.
2. `pyproject.toml:65-67`: `testpaths = ["tests", "research/quality_atlas"]` sowie explizite `markers = ["live_lan", "large_corpus", "requires_rustc", "slow"]` registrieren.
3. `.github/workflows/ci.yml:51-74,122` & `azure-pipelines.yml:97,151-174`: Fest verdrahtete `21`-Datei-Python-Liste und `12`-Target-Rust-Liste durch vollständige Discovery (`tests/ research/quality_atlas/` + `--lib --bins --tests`) + neuen `rust-movy`-Job ersetzen.

---

## 6. Systematisches Debugging- & Triage-Runbook

Bei jedem Test-, Build- oder Canary-Fehler gilt: **zuerst minimal reproduzieren, dann exakt eine Schicht isolieren — niemals blind DBs löschen oder Tests auskommentieren.**

| Symptom | Sofortiger isolierter Repro-Befehl | Root-Cause-Checkliste | Beweisgrenze / Rollback |
|---|---|---|---|
| **Python `ModuleNotFoundError` (`kuzu`, `yaml`, `numpy`, `fastapi`)** | `.venv\Scripts\python.exe -c "import kuzu, yaml, numpy, fastapi"` | System-Python statt Projekt-`.venv` genutzt; auf VM fehlt ggf. `fastapi` (`pyproject.toml:45`) | Nicht global `pip install`; ausschließlich in Projekt-`.venv` prüfen |
| **`KuzuReadOutcome::IndexUnavailableFailClosed` oder `StructuralFallbackIncomplete`** | `cargo test --manifest-path rust_controller/Cargo.toml --test kuzu_full_index_ipc_receipt_regression` | `corpus_sha256`-Drift zwischen `kuzu_l2_w1_w10_index.json` und `kuzu_l2_summary.json`, `WITHDRAWN_FAIL_CLOSED` oder truncated Pages | **Kein** Fallback auf Schein-Hints; Writer-Zyklus in `shadow-movy-engine` prüfen |
| **Kùzu `Could not set lock` / `Buffer manager exception` / Torn-WAL-SIGSEGV** | `.venv\Scripts\python.exe -B -m pytest -q tests/test_pkg25_kuzu_ipc_and_knowledge_stores.py tests/test_k1_k2_graph_recall_arrow_and_propertyspec.py` | Zweiter Prozess öffnet `kuzu_cpg.db` im Write-Mode; fehlendes `read_only=True`; abgebrochener Writer | **NIEMALS DB löschen** (`PRODUCTION_DB_RESET_FORBIDDEN`); nur Torn-WAL via `quarantine_torn_kuzu_wal_if_sigsegv` sichern |
| **UCB1-Arm-Monokultur oder negative Drift bei `UNPROVEN`** | `cargo test --manifest-path rust_controller/Cargo.toml --test pkg25_evidence_disposition --test ucb1_exploration` | `main.rs:3602-3623` schiebt `Unverified` in `rejected_fps`; Cognee-Penalty außerhalb `[-0.40, -0.15]`; fehlende `gamma=0.95`-Parität | `UNPROVEN` strikt von `FALSIFIED` trennen; Baseline-Formel-Version vergleichen |
| **`movy sui static-analysis` Panic (`rc=101`, `move-model/src/model.rs:1706`)** | `cargo test --manifest-path external_frameworks/movy/Cargo.toml -p movy --bin movy static_analysis_fallback_tests` | Transitive Closure fehlt, `0x6` Clock als Package angefragt, oder `published-at`/`original-id`-Aliasing bei upgraded Packages | Vor `run_all()` vollständige Closure & Modul-Adress-Auflösung verifizieren |
| **SMT-Witnesses `0` oder ungrounded PTB-Seeds** | `.venv\Scripts\python.exe -B -m pytest -q tests/test_solver_witness_injection_contract.py tests/test_pkg25c_defensive_invariant_crosscheck.py` | `z3`/`cvc5` nicht auf PATH, `MODEL_TEMPLATE_UNGROUNDED`, oder falsche Checkpoint-Bindung | Ungrounded Witnesses strikt `0` Reward / `0` Injection |
| **Pyth-Telemetry `UNUSABLE` / Dummy-VAA** | `.venv\Scripts\python.exe -B -m pytest -q tests/test_pyth_price_info_reader.py tests/test_exporter_pyth_writer_contract_20261123.py` | Hermes 401/403 ohne lokalen `:9005`-gRPC-Fallback, stale Timestamp, oder Dict-Keys statt Values gelesen (`e18c36a`) | Fail-Closed beibehalten; niemals Dummy-VAA injizieren |
| **Leontief-Fehler / NaN / Instabilität** | `.venv\Scripts\python.exe -B -m pytest -q tests/test_leontief_synthetic_scenario_20261123.py research/quality_atlas/test_effort_leontief.py` | $\rho(\alpha_t A_t) \ge 1$, negative Koeffizienten, `NaN`/`Inf`, doppelte Labels | Szenario abweisen (`ValueError`); kein stiller Fallback auf `1.0` |
| **Prometheus `:9101` zeigt `0` statt DB-Count oder `NaN`** | `.venv\Scripts\python.exe -B -m pytest -q tests/test_exporter_movy_liveness.py tests/test_telemetry_metric_provenance.py` | Status-JSON enthält Feld nicht (`L4`); veralteter Snapshot (`stale_or_future`) | Schema zwischen Writer (`shadow_movy_l0_l9_engine.py`) und Exporter synchronisieren |
| **GitOps-Guard blockiert Staging** | `.venv\Scripts\python.exe -B scripts/release/gitops_guard.py check-staged` | Unbeabsichtigte DB/Legacy/Temp-Datei gestagt oder `git add -A` genutzt | Immer explizite Dateiliste stagen; fremde Dirty-Hunks schützen |

---

## 7. Verbindliche Go/No-Go-Abnahmekriterien

Ein Release bzw. eine Migrationswelle (inkl. Azure `shadow-control`) ist **nur dann** abgenommen, wenn alle vier Säulen mit datierten, reproduzierbaren Befehls- & Hash-Belegen erfüllt sind:

1. **Code- & Test-Parität (Tier 0 + Tier 1 + Tier 2):**
   - `100 %` der Offline-Python-Tests (`85/85` Dateien, `0 failed`), `100 %` der `rust_controller`-Tests (`25/25` Integrationstests + `20` Inline-Dateien), `100 %` der `movy`-Offline-Tests (`25/25`) und `100 %` der `28` lokalen Crates (`bound_local_crates_count() == 28` + `pub mod monitor;`) sind auf dem **sauberen Ziel-Commit** grün (nicht nur auf einem dirty Arbeitsbaum!).
   - Alle **14 Negativtests (`NEG-01..NEG-14`)** und alle **6 Kombinationsszenarien (`KOMB-01..KOMB-06`)** sind implementiert und grün.
2. **Schließung der offenen P0-Lücken (L1–L4):**
   - `parallel_validation_queue` hat einen verifizierten Consumer-Rücklauf (oder ehrliche Umbenennung ohne Scheingrün).
   - `UNPROVEN` landet nirgends in `rejected_fps`, `S7NegativeCache` oder Cognee-Penalty (`NEG-02`).
   - `Daemon`, `Audit` und `Sync` teilen eine einzige Gate-/Reward-Klassifikation (`NEG-11`).
   - `StructuralFallbackIncomplete` blockiert Pull/Reward/Penalty im Bandit (`NEG-01`).
3. **Betriebs- & Readback-Beweis auf Ziel-Host (Tier 3):**
   - Running `/proc/<pid>/exe`-SHA-256 == gebaute Release-Binaries aus der exakt dokumentierten Git-Revision.
   - `NRestarts == 0`, `0` Journal-Errors, `0` Kùzu-Buffer-Manager-Exceptions, Exporter-Metrik == echter DB-/Snapshot-Readback, Cold-Restart-Parität bewiesen.
4. **Ehrliche Evidenzgrenzen (unverhandelbar):**
   - `E1` (Prior/Kandidat), `E2` (2-Zeugen-Techniknachweis + gemessene Patched-Control) und `E3` (ungepatchter Mainnet-Fork-Replay `> $100` + Patched-Control + `@verifier`-Sign-off) bleiben strikt getrennt.
   - `full_loop_accepted` darf erst auf `true` gesetzt werden, wenn `L1..L4`, Tier 1–3 und der geschlossene 8-Glieder-Zyklus auf der produktiven Ziel-VM unabhängig durch `@verifier` read-only gegengeprüft wurden.
