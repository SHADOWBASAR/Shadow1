# Audit-Bericht: Sui-Move-Frameworks (2025/2026), `src/sui_audit_workflow` vs. Rust-Controller (`373.740` / `23.880` / 9×9 Markov / Bandit) & PARALLAX-Movy-Pyth-Checkpoint-Hydration (`env.bin`)

**Rolle:** `fw-bq-check` (READ-ONLY) | **Stand:** 2026-11-22 | **Repo-Basis:** `549c99e` (`feat/movy-01-06-integration`)

---

## 1. Online-Recherche (2025/2026): Sui-Move-Security- & Verifikations-Frameworks

| Framework / Projekt | Quelle / Maintainer | Technischer Kern (2025/2026) | Status in SHADOW | Realer Mehrwert auf `shadow-control` |
|---|---|---|---|---|
| **Movy (`v0.0.4`)** | `BitsLabSec/movy` (`movy.abort.rs`) | Kommerziell gepflegter Nachfolger von Belobog: Type-Graph + LibAFL + Sui/PARALLAX Replay + TreeTracer + Flash/Pyth-Wrappers | **Aktiv** (`external_frameworks/movy`, `/usr/local/bin/movy`) | **Hoch (Kern-Fuzzer).** Behalten & mit sauberem `env.bin`/Pyth/Control-IPC betreiben. |
| **Belobog** | `abortfuzz/belobog` (arXiv:2512.02918, ISSTA 2026) | Akademisches Forschungs-Artefakt (Type-Graph + Concolic Executor; Cetus/Nemo Repros) | **Gesperrt (Zero-Belobog)** (`external_frameworks/belobog` nur Archiv) | **Keiner** — durch `Movy v0.0.4` vollständig abgelöst. |
| **Sui Prover** | `asymptotic-code/sui-prover` (Asymptotic + Sui Foundation) | Boogie + Z3 formaler Verifier (`#[mode(spec)]`, `ext(spec(...))`, `move-package-alt`, System-Pkg-Auto-Skip, `/sui-prover` AI-Skill) | Teilweise verdrahtet (`external_frameworks/sui-prover`, `vm_execution_bridge.rs:1775`), in `movy_dual_solver_sync_orchestrator.py:2932` nur `NOT_EXECUTED`/`ToolUnavailable` | **Sehr hoch (Gate-B/E2-Zeuge).** Mit Companion-Spec-Paketen aktiv auf Top-DeFi-Ziele aufrufen statt nur Präsenz zu prüfen. |
| **Certora Sui Prover & CVLM** | Certora (`cvl-move-proto`, `certora_sui_summaries`) | Industrielle Spezifikationssprache (CVL für Move), bewährt bei Suilend/AMMs | `external_frameworks/cvl-move-proto`; in `main.rs:700-711` deaktiviert wenn `cvlm`/`certoraSuiProver` fehlt | **Bedingt hoch** (nur falls VM-Binary/Lizenz aktiv installiert); sonst honest `Unavailable` belassen. |
| **Knowdit** | `abortfuzz/knowdit` (2026) | Agentischer Audit-Knowledge-Graph aus historischen Reports zur Spec- & Harness-Synthese | `external_frameworks/knowdit` + `ToolArm::Knowdit` | **Mittel–Hoch (Batch/Offline):** Spec- & Companion-Harness-Kandidaten für `sui-prover`/`Movy --extra-sources` generieren; **nicht** in den Hot-Loop hängen. |
| **Revela** | `verichains/revela`, `verichains/sui-revela` | Move-Bytecode-Decompiler (Aptos/Sui Bytecode → lesbares Move) | `vm_execution_bridge.rs` verdrahtet, Orchestrator `:2915` aktuell `NOT_EXECUTED`/`ToolUnavailable` | **Hoch für Closed-Source-Onchain-Packages** (dekompiliertes Move → `tree-sitter-move` → Kùzu CPG / `.smt2`). |
| **MoveScanner & Skry** | MoveBit/ISSTA (`MoveScanner`), `nowarp/skry` | Statische Pattern-Scanner / Datalog + LLM-Triaging | `move-scanner` CLI aktiv in `run_parallel_orthogonal_scans`; `skry_datalog` (`:2834`) nur Python-Regex (`HEURISTIC_SOURCE_PARSE_ONLY`) | **MoveScanner: Mittel** (schneller Vorfilter). **Skry-Regex: Niedrig** — durch echtes `tree-sitter-move` + Kùzu CPG (`W1..W11`) ersetzen. |
| **`tree-sitter-move`** | `tree-sitter-grammars/tree-sitter-move` | Inkrementelle CST/AST-Grammatik für Move | `vm_execution_bridge.rs:4526, 5144` (`tree-sitter`) + `PKG-13` | **Sehr hoch:** deterministische AST/CFG/CPG-Fakten für Kùzu & bytecode-geerdete `.smt2` ohne Halluzination. |
| **`sui-fuzzer` / `move-fuzzer` / `MoveSmith`** | `FuzzingLabs/sui-fuzzer`, FuzzLand, `aptos-labs/move-smith` | Sequence-Fuzzer (FuzzingLabs), WIP-Hybrid (FuzzLand), Compiler-Fuzzer (Aptos) | Nicht integriert | **Gering:** Funktional durch `Movy v0.0.4` (und für Compiler/VM durch MoveSmith außerhalb des DeFi-Audit-Scopes) abgedeckt. |

---

## 2. Altsystem `src/sui_audit_workflow/*.py` vs. `kuzu_cpg_engine.py` & `rust_controller`

### 2.1 Inventar & reale Nutzung aller 25 Module unter `src/sui_audit_workflow/`

Eine `git grep`-Prüfung über `scripts/` und `edge_memory/` zeigt, dass nur **4 Module** direkt von Produktions-/Sync-Skripten importiert werden; der Rest ist ADK/MCP-Oberfläche, Schema-Bibliothek oder Test-Harness:

1. **Aktiv in Pipeline-/Sync-Skripten (4 Module):**
   - `combinatorics_engine.py` (2.311 Z.): von `scripts/shadow_movy_l0_l9_engine.py` (`synthesize_move_extra_oracle_module`, `synthesize_bytecode_grounded_smt2`, `synthesize_adaptive_non_triplet_missions`).
   - `gcp_cloud_bridge.py` (1.070 Z.): von `analyze_bigquery_funnel.py`, `sync_bigquery_to_neo4j_and_local_stores.py`, `write_cascade_findings_to_neo4j_and_bq.py`.
   - `knowledge_store.py` (72 Z.): von `scripts/inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py`.
   - `mcp_server.py` (1.726 Z.): von `scripts/cluster_return_channel.py` (plus lokaler MCP-Server).
2. **Kanonische Verträge / Mathe- & Bandit-Spiegel (0 direkte Daemon-Skript-Imports, in Tests & Rust gespiegelt):**
   - `scheduler.py` (186 Z.): Python-Referenz für `ToolArm`, `Ucb1Bandit` (`gamma=0.95`, `penalty_offset ∈ [-0.40, 0.0]`), `AntiLoopCircuitBreaker`.
   - `property_spec.py` (425 Z.): `PropertySpec`, `DualGraph`, `TemporalAccumulationTracker`, `NormalizedAuditResult`.
   - `anti_fp_gate.py` (220 Z.), `anti_false_positive_validator.py` (368 Z.), `defensive_math_and_antifp_guard.py` (612 Z.), `math_models.py` (537 Z., inkl. M1–M25, `MarkovChainModel`, `OrnsteinUhlenbeckDrift`, `KellyCriterionAllocation`, `HawkesSelfExcitingProcess`, `BellmanDynamicSolver`).
3. **Offline-ADK / Swarm / Legacy-Orchestrierung (0 Aufrufer im VM-Daemon):**
   - `adk_canonical_pipeline.py` (1.231 Z., 6-Agenten-ADK + 5 `KnowledgeStore`-Klassen; `VerifierAgent` trägt explizit `provenance: "CALIBRATION_TOY_MODEL_ONLY"`), `asi_arch_swarm.py` (868 Z.), `triplet_matrix_and_control.py` (1.807 Z.), `cartography_and_4maps.py` (577 Z.), `memory_graph.py` (2.070 Z. — `sync_unified_multi_graph.py` hat eigene SQLite-DDL-Migration), `real_framework_runner.py` (809 Z. — delegiert für 373k an `kuzu_cpg_engine.build_production_defi_priority_index`), `framework_execution_matrix.py` (787 Z.), `nonlinear_graph_engine.py` (178 Z.), `protocol_analyzers.py` (145 Z.), `z3_formal_prover.py` (992 Z.), `openclaw_sol_client.py` (393 Z.), `search_pipeline.py` (205 Z.), `cli.py` (307 Z.).

### 2.2 Suchraum-Mathematik (`373.740`, `23.880 = 796 × 30`, `796`, 9×9 Markov) & Graph-Bandit

- **`4.060 → 796` (3D-Defekt-Tripel):** $\binom{30}{3} = 4.060$ Tripel aus `DEFECT_CLASSES_30` / `CANONICAL_30_DEFECT_PREDICATES` werden über 3 Tiers reduziert (`96` Same-Channel + `300` Causal `Producer→Propagator→Monetizer` + `400` Cross-Protocol = **`796`**, 80,39 % Rauschreduktion). Implementiert in `triplet_matrix_and_control.py`, `search_space_4d.rs` und `search_planner.rs`.
- **`373.740` (BigQuery / `function_defect_eval_space_373740.jsonl.gz`):** Materialisiertes Kreuzprodukt aus **`12.458` Move-Funktionen × `30` Defektklassen** (`FunctionDefectPoint` in `search_space_4d.rs:34-40, 150-200`; `build_production_defi_priority_index` in `edge_memory/kuzu_cpg_engine.py:718-920`).
- **Woher stammt `23.880 = 796 × 30`?** Im Repo existiert **kein** materialisiertes `23.880`-Artefakt oder Rust/Python-Konstante (`git grep 23880` = 0 Fach-Treffer). Es ist die theoretische Matrix aus `796` Pareto-Missionen × `30` Defektklassen; praktisch bindet `search_space_4d.rs::load_dynamic_5memory_ring_missions` (`:1632-1668`) die gefilterten Top-DeFi-Funktionen aus `373740.jsonl.gz` via Round-Robin über Module mit `pareto_triples[missions.len() % 796]` zu `ConcreteExecutionSeed4D` (4. Dimension: `(package_digest, checkpoint, env.bin, fuzz_meta.json, seed_path, ptb_commands)`).
- **9×9-Markov-Kette:** Identische Transition-Matrix (7 transiente Zustände `S0..S6`, 2 absorbierende `S7NegativeCache`, `S8AcceptedBounty`; kanonische Priors `1.00, 0.65/0.35, 0.88/0.12, 0.20/0.80, 0.91/0.09, 0.85/0.15, 0.84/0.16`) in `math_models.py::MarkovChainModel` und `scheduler_mmode.rs::{DirichletMarkovPolicy, MarkovCampaignMachine}`.

### 2.3 Konkrete Rückkopplungslücken (aktiv vs. entkoppelt)

1. **Bandit-Split-Brain (`python_strategy_bandit` vs. `rust_ucb1_bandit`):** `triplet_matrix_and_control.py:593` (`ContextualBanditScheduler`) persistiert `state_id="python_strategy_bandit"` (5 Strategie-Familien), während der Rust-Daemon (`main.rs:594, 683`) `rust_ucb1_bandit` (`scheduler.rs` / `bandit_policy.rs`) nutzt. `scheduler.py` (`Ucb1Bandit`) wird im Live-Daemon nirgends importiert.
2. **`RollingCrossProtocolWindow` & `MultiProtocolAggregator::synthesize` ohne Entscheidungsrückkopplung:** In `main.rs:2589-2618` korreliert `cross_protocol_correlator.rs` (Kapazität 16 Slices) Partnerprotokolle via Shared Objects / `SearchPlanner::is_cross_protocol_link` und ruft `MultiProtocolAggregator::synthesize` auf. Das Ergebnis (`agg_report`) wird **nur per `println!` geloggt** — es fließt **nicht** zurück in UCB1-Rewards, Kùzu `CausalChainEdge`, oder die nächste Missionsauswahl (`select_next_adaptive_mission_idx`).
3. **`DirichletMarkovPolicy` nur teil-aktualisiert & ohne Persistenz/Missions-Steuerung:** `main.rs:2570-2574` ruft im Live-Pfad nur `record_transition(3, 4)` / `(3, 7)` auf. Es gibt weder SQLite/JSON-Persistenz noch eine Rückkopplung der Fundamentalmatrix $N=(I-Q)^{-1}$ / Absorptionswahrscheinlichkeit $B$ in die Missions-Priorisierung.
4. **`AccumulationTracker` (`accumulation_engine.rs`) im Live-Pfad inaktiv:** `TemporalAccumulationStoreCluster` / `AccumulationTracker` wird in `multi_protocol_aggregator.rs:692` nur im `if dry_run`-Zweig genutzt; im `!dry_run`-Zweig (`:1264-1492`) und in `main.rs` werden keine Live-Checkpoint-Deltas akkumuliert.
5. **373k-Utility-Demotion im Korpus wirkungslos:** `kuzu_cpg_engine.py:866-876` unterstützt `precision_loss_oracle_hint`-Demotions (`-0.25`), aber `function_defect_eval_space_373740.jsonl.gz` enthält 0 solcher Spalten; zudem startet `ExecutorAgent.run_movy_concolic()` (`adk_canonical_pipeline.py:660`) paketweites `movy sui static-analysis -l <pkg_dir>`, ignoriert also das gewählte Funktions-Ranking auf CLI-Ebene.

---

## 3. PARALLAX + Movy gRPC + Pyth + Checkpoint-Hydration (`env.bin`)

### 3.1 Zusammenspiel zur internen Checkpoint- & Seed-Erzeugung

- **Movy Snapshot-Build (`external_frameworks/movy/crates/movy/src/sui/{prepare.rs,env.rs,fuzz.rs}`):**
  `prepare_fuzz_context` lädt Basis-Snapshots (`/dev/shm/shadow/master_env.bin`, Fallback `cetus_clmm/output_latest/env.bin` + 10 weitere Snapshots), holt On-Chain-Bytecode (`--onchains`), Root-Shared-Objects (`--objects` + `deploy_dynamic_fields` für Pools/Ticks/Orderbooks/Reserves) sowie `--histories` via GraphQL/gRPC und schreibt `env.bin` (`bcs::to_bytes(CachedSnapshot)`) + `fuzz_meta.json`. Vorab kopiert `stage_persistent_shm_cache()` (`movy_dual_solver_sync_orchestrator.py:3144`) `master_env.bin` nach `/dev/shm/shadow/master_env.bin`.
- **PARALLAX (`rust_controller/src/parallax_fork.rs`, Tonic HTTP/2 gRPC `:9002` / `:9005`):**
  Subscribed über `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints` (`:642-677`) und schickt **ausschließlich** binäre `TransactionData::V1`-PTBs (`>= 50B`, Header `[0x00, 0x00]`) an `SimulateTransaction` (`:530-572, 1054-1116`), während Movy-JSON/Trace-Seeds an `GetServiceInfo`/`GetObject`-Probes delegiert werden (`:1117-1150`).
- **Dual-Solver (`Z3`/`cvc5` `QF_BV256`), `sui-prover` & `tree-sitter`:**
  `real_dual_solver_smt_racer.py` löst ausschließlich `;; [BYTECODE_GROUNDED_SMT2]`-Dateien aus `/dev/shm/shadow_ipc/grounded_smt_queue/` und schreibt `solver_witnesses.json`, woraus `generate_target_movy_controls()` (`movy_dual_solver_sync_orchestrator.py:1677`) `movy_control_<target>.json` (`magic_numbers`, `function_scores`, `ptb_commands`, `kuzu_hints`) für Movys `executor.rs` speist. `sui-prover` (Boogie+Z3) und `tree-sitter-move` laufen über `VmExecutionBridge` (`run_sui_prover_cli_with_companion`, `run_tree_sitter_ast`).

### 3.2 Root-Causes für `pyth_vaa_prefix: null` und veraltete `env.bin`-Snapshots auf VM-SSD

1. **Fast-Restore-Lock-In (`movy/src/sui/fuzz.rs:288-303`):** Bei `force_removal == false` (produktiv Standard) überspringt Movy `prepare_fuzz_context` vollständig, sobald `env.bin > 64 KB` und `fuzz_meta.json > 64 KB` auf SSD existieren — **unabhängig vom gewünschten `--checkpoint`!** Alte Snapshots werden ohne Re-Hydration 1:1 wiederhergestellt.
2. **10 MB–100 MB Persistierungs-Deadzone (`movy/src/sui/fuzz.rs:355, 447-462`):** Extra-Snapshots werden nur gemergt, wenn `initial_env_len < 100 MB`, aber ein Zurückschreiben nach `env.bin` erfolgt **nur bei `0 < initial_env_len < 10 MB`** (`10_485_760`). Jede bestehende `env.bin` zwischen `10 MB` und `100 MB` wird auf SSD **niemals** aktualisiert.
3. **`master_env.bin` unterdrückt `deploy_dynamic_fields` & `--histories` (`movy/src/sui/env.rs:209-239`):** Sobald `/dev/shm/shadow/master_env.bin` existiert, überspringt `build_env` alle `--histories` und lädt für bereits im Cache vorhandene Objekt-IDs keine neuen `deploy_dynamic_fields` nach — Pools/Orderbooks frieren auf dem Alter von `master_env.bin` ein.
4. **`pyth_vaa_prefix: null` + stille Pyth/Flash-Seed-Abwürfe:**
   - `TARGET_COMMANDS` (`movy_dual_solver_sync_orchestrator.py:267-351`) lässt `--pyth-vaa-prefix` bei `cetus_clmm`, `deepbook`, `w9_clmm_hydrated`, `w10_orderbook_hydrated` weg (`args.json` speichert `null`).
   - `VmExecutionBridge::derive_pyth_vaa_prefix_for_target` (`vm_execution_bridge.rs:2671-2684`) liefert für alle Nicht-Oracle-Ziele `None` und verlangt selbst für Oracle-Ziele `SHADOW_PYTH_VAA_HEX`.
   - Wo `--pyth-vaa-prefix` im Orchestrator gesetzt ist (`navi_prime`, `x_oracle`, etc.), wird nur ein **statischer 8-Byte-Header `504e415501000000`** (`"PNAU\x01\x00\x00\x00"`) übergeben — kein vollständiger signierter Hermes-VAA.
   - **Objekt-ID-Drift in `movy-fuzz/src/flash.rs:75-92, 441`:** `FlashWrapper` nutzt für Suilend (`0x84030d26f9daaa26...`), Navi (`0xbb4e2f4b6205c2e2...7cef38e`) und `inject_pyth_pull_oracle_ptb_prefix_with_vaa_and_pkg` (Wormhole State `0xaeab97f96cf9877f...`, `version: 1`) andere Objekt-IDs als `CANONICAL_ROOT_OBJECTS` (`movy_dual_solver_sync_orchestrator.py:119-132`). Fehlen diese Objekte oder Pyth/Wormhole-Packages im Snapshot, verwirft `sui_fuzz.rs:694-720, 743-757` die Flash-/Pyth-Seed-Injektion per Warning.

---

## 4. Konkrete Optimierungshebel (priorisiert)

1. **`env.bin` Checkpoint-Validity-Check in `movy/src/sui/fuzz.rs`:** `cached_ready` um `loaded_meta.checkpoint == requested_checkpoint` prüfen; `master_env.bin`-Skip in `env.rs:209` an Checkpoint-Gleichheit binden und die `< 10 MB`-Schreibgrenze (`fuzz.rs:447`) auf `< 500 MB` bzw. Checkpoint-Mismatch anheben.
2. **Flash-/Pyth-Objekt-IDs harmonisieren & echte Hermes-VAA-Hydration:** `WormholeState` (`0xaeab97f9...`) + korrekte `Suilend`/`Navi`-Pool-IDs zwischen `flash.rs` und `CANONICAL_ROOT_OBJECTS` abgleichen; in `shadow-control` einen frischen Pyth-Hermes-VAA via `SHADOW_PYTH_VAA_HEX` statt statischem 8-Byte-Stub `504e415501000000` speisen.
3. **Cross-Protocol- & Akkumulations-Rückkopplung schließen:** Ergebnisse von `RollingCrossProtocolWindow::correlate_for_anchor` (`main.rs:2602`) und live `AccumulationTracker`-Deltas (`accumulation_engine.rs`) aktiv in `bandit.update_reward`, `Kùzu CausalChainEdge` und `select_next_adaptive_mission_idx` zurückführen; `DirichletMarkovPolicy` persistieren.
4. **Bandit-Konsolidierung & echte Oracle-Ausführung:** `sui-prover` (mit Companion-Specs) und `revela` (für Onchain-Only-Packages) im Orchestrator statt `NOT_EXECUTED` aktiv ausführen; `python_strategy_bandit` und `rust_ucb1_bandit` über gemeinsame Read-Only-Metriken oder einheitliche `ToolArm`-IDs koppeln.
