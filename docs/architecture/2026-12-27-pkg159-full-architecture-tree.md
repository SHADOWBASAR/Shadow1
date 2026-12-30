# PKG-159 — Detaillierter SHADOW-Architekturbaum: 3 Ebenen, 4 Nodes, Movy 10 Crates + 7 Adapter, 8 orthogonale Frameworks (`2026-12-27`)

> **Zweck:** Punktgenaue, revisionsgebundene Gesamtstruktur von Project SHADOW (`v29.1`) als **detaillierte Ergänzung** zu `00-MASTER-ARCHITECTURE-PLAN.md §62/§62.1` und `implementation_plan.md §56.1–§56.2` (M-24 / Diagramm #24). Dieses Dokument enthält den vollständigen Architekturbaum (3 Ebenen, 4 Nodes, Movy 10 Crates + 7 Adapter, 8 orthogonale Frameworks, Ladybug/Cognitive Ring, Leontief/UCB, Rust 28 Crates/Thin Dispatch, Python-Module, SQLite/Arrow-Steuerkanal, PARALLAX, offene Lücken inkl. der drei Brüche) und ist **keine zweite Kopie** der M-24-Übersicht sowie keine Laufzeit-, E2- oder E3-Abnahme.

- **Task:** `PKG159-ARCHITECTURE-TREE` (shadow-indexer; Single-Writer für genau die fünf Dateien dieses Pakets: dieses Dokument, `§62.2`, `§56.3`, `docs/00-MASTER-INDEX.json`, `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`).
- **Quell-Worktree:** `C:/Users/User/Desktop/Shadow1-openclaw-wt`, Branch `feat/openclaw-sync`, **HEAD `de3307f63c5d376ec8a4f048bd967a17903d1f5a`** (`feat(pkg159): integrate movy06 master skills and devops updates`, `2026-12-27`).
- **Kanonische Quellen:** `docs/00-MASTER-ARCHITECTURE-PLAN.md §61–§62.1`, `implementation_plan.md` Kapitel 56, `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json#/pkg157_live_architecture_sync_2026_12_27` und `#/pkg158_current_2026_12_27`, `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` (**durch PKG-159 live an `de3307f6` neu gebunden**), `config/environments.json`, `config/azure-targets.json`, `config/index_allowlist.json`, `scripts/ops/framework_dependency_matrix.py`, Movy-/Skill-Commits `a9105698..de3307f6`.
- **Evidenzgrenze:** **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`, `0` Mainnet-TX**. `F-27`/`F-28` erhalten (`28` bound local Crates + `pub mod monitor;`, `0` DB-/Graph-Resets, `0` Agenten-Kills, Zero-Belobog, Movy `v0.0.4`). Alles nicht Live-Bewiesene ist ausdrücklich **OFFEN** markiert und darf nicht als Beweis gelesen werden.
- **Azure-Live-Readback (`2026-12-27`, shadow-coordinator):** Release-Drift VM1 `3ddd4b2a` / VM2 `7d2d77b1`; `ipc_movy_control` VM1=`0` / VM2=`46`; `ipc_framework_observations=0`; Memory-Split mit unterschiedlichen Schemas und Kopien; Ladybug-Lesepfad WAL/Checkpoint instabil; `:9101` nur Stubs ohne Samples — als **echte offene Live-Lücken** geführt (s. §5, §9, §10).
- **Anti-FP-Korrektur (`PKG159-TREE-ANTI-FP`, `2026-12-27`):** Kanalformate (`movy_objects`/`tree_traces`/`fuzz_meta` = JSON/CSV, Zero-JSON nur Migrationsziel), UCB-Feedback-Kanal (`ipc_ucb_combination_feedback.csv` → `ucb_combination_feedback.arrow` mit Reader-Receipts/Generation/next-arm), generationenscharfe Trennung Zeilen vs. Wirkung, VM2-Kanten- und Gateway-/Matrix-Pfad-Drifts, `8` Detektoren, `2/5` aktive Knowledge-Stores, DuckPGQ/ArcadeDB/FalkorDB-Klassifikation, `/mod.rs`-Pfade sowie die Kuzu-/Rückkopplungszweige (§13) und Messwert-/SSOT-Pflichten (§14) korrigiert/ergänzt. **Keine Vollständigkeitsbehauptung ohne Messwerte.**

---

## 1. Architekturbaum — Gesamtstruktur mit 3 Ebenen

Die drei Ebenen sind die Steuerhierarchie: **Ebene 1 (Python-Kognition/Steuerung) → Ebene 2 (Rust, deterministischer Thin Dispatch) → Ebene 3 (Movy-/Framework-/Fork-Ausführung)**. Querschnittskanäle (SQLite/Arrow-Steuerkanal), Graph-/Speicher-Ring (LadybugDB + Kognitiver Ring), Leontief/UCB-Feedback und die 4-Node-Topologie verbinden alle drei Ebenen.

```text
Project SHADOW v29.1 — Sovereign Cognitive Adaptive Autonomous Move/Sui Verification & Multi-Protocol Audit
│
├── EBENE 1 — Kognition & Steuerung (Python)
│   ├── src/sui_audit_workflow (31 Module, AST-Index @ de3307f6)
│   │   ├── scheduler.py — Event-Reset Contextual C2UCB + Mission Filter
│   │   ├── unified_math_prob_core.py — Leontief/UCB-Mathematikkern
│   │   ├── real_framework_runner.py / framework_execution_matrix.py — Framework-Ausführungsmatrix
│   │   ├── anti_fp_gate.py / anti_false_positive_validator.py / defensive_math_and_antifp_guard.py
│   │   ├── z3_formal_prover.py / property_spec.py / knowledge_store.py / memory_graph.py
│   │   ├── mcp_server.py — MCP-Guard/Overwatch (PKG-158 Merge-Konflikt in 5de42642 aufgelöst)
│   │   └── (24 weitere: cli, search_pipeline, combinatorics_engine, triplet_matrix_and_control,
│   │        math_models, nonlinear_graph_engine, protocol_analyzers, azure_auth_factory,
│   │        maf_cosmos_telemetry, gcp_cloud_bridge, asi_arch_swarm, cartography_and_4maps, …)
│   ├── edge_memory (14 Module + move_rules.metta)
│   │   ├── ladybug_graph_engine.py — LadybugDB v0.24 L2-Engine
│   │   ├── sync_unified_multi_graph.py — Multi-Graph-Sync (Ladybug/Sophia/Cognee/Helix/PUMA/Graphnosis)
│   │   ├── tree_sitter_move_ingest.py — Move-2024 tree-sitter → Ladybug-Writer-Pool
│   │   ├── sophia_episodic_memory.py / cognee_ecl_feedback.py / cognee_ecl_pipeline.py
│   │   ├── graphnosis_engine.py / puma_symbolic_engine.py / kuzu_cpg_engine.py (Kùzu read-only, F-28)
│   │   ├── live_graph_analytics_and_sheaf_mutator.py / jetson_shadow_daemon.py
│   │   └── offline_timeseries_parity.py / recovery_loop.py / init_jetson_edge.py
│   ├── quality_atlas (9 Module, AST-Index-Zählung) + research-Pilotverzeichnisse (4: atlas_batch_pilot,
│   │   quality_atlas, telemetry_presence_check, version_map_pilot; 13 Pilot-Module)
│   ├── scripts (92 aktive referenzierte + 5 nicht-referenzierte Hilfsskripte)
│   │   ├── scripts/ops/shadow_graph_feedback_loop.py — python_feedback (NormalizedExecutionResult, Reader-Receipts)
│   │   ├── scripts/ops/shadow_control_channel_bridge.py — ipc_movy_control Writer (N7)
│   │   ├── scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py — Arrow L2 W1..W10 (b97d72a7)
│   │   ├── scripts/ops/verify_e2_ptb_on_parallax_9005.py / seed_and_attest_parallax_control_9006.py
│   │   ├── scripts/ops/run_sui_prover_verified_specs.py — 3 verifizierte Specs (N5, 90b6ef0a)
│   │   ├── scripts/ops/framework_dependency_matrix.py — 20 deklarierte Komponenten / 12 Datenfluss-Links (0d86cbf9)
│   │   ├── scripts/movy_dual_solver_sync_orchestrator.py — Movy-Worker-Supervision (a9105698, 56465e7b)
│   │   └── scripts/real_dual_solver_smt_racer.py — Z3/cvc5/Bitwuzla-Racer
│   └── Azure-Memory-Fabric (Umgebung): Cosmos DB (7 Container), AI Search (2 Indizes), Foundry ersin-0014,
│       Log Analytics + App Insights; aktive Koordinationsmemorie = natives OpenClaw Memory/Workboard
│
├── EBENE 2 — Deterministischer Thin Dispatch (Rust, rust_controller)
│   ├── rust_controller (38 src-Module; Binary shadow-rust-controller; pub mod monitor — F-27)
│   │   ├── main.rs — Steuerkanal-Leser (ipc_movy_control, SQLite WAL, rusqlite STRICT read-only)
│   │   ├── framework_adapters.rs — Adapter-Bau/CLI-Args für alle 8 Frameworks, PARALLAX-BCS-Verifikation
│   │   ├── scheduler.rs / bandit_policy.rs — Leontief-UCB1-Guards, Event-Reset, Arm-Eligibility
│   │   ├── parallax_fork.rs — :9005-Leser; storage_router/mod.rs / search_planner.rs / anti_fp_gate.rs;
│   │   │   kuzu_cache/mod.rs (Legacy-L2-Reader, PKG-139 Strangler-Fig-Zerlegung); mission_filter/mod.rs
│   │   └── (weitere Module: accumulation_engine, cross_protocol_correlator, dual_graph, cluster_coordinator, …)
│   ├── 28 gebundene lokale Crates (F-27-geschützt; 35 lokale Cargo-Pakete im Scan, 28 in rust_controller)
│   │   ├── 16 Architektur-Crates (crates/*): scheduler, property-backends, property-model, validators,
│   │   │   graph-model, graph-projection, graph-store, search-planner, evidence-store, campaign-controller,
│   │   │   capability-registry, context-builder, domain, model-router, observability, replay
│   │   ├── 5 Tool-Adapter (adapters/*): decompiler, rust-fuzz, sui-compiler, sui-prover, sui-simulation
│   │   └── 7 Movy-Adapter (crates_movy_adapted/*): dof, flash, graph, oracles, orchestrator, sequence, smt
│   └── Thin-Dispatch-Vertrag: deterministischer Framework-Dispatcher, Single-Writer-Bus, 0 Python-Subprozesse
│       aus Rust, Arrow-IPC v2 + SQLite WAL (rusqlite bundled/modern_sqlite), memmap2/rayon/ruint
│
├── EBENE 3 — Framework- & Fork-Ausführung (Movy + 8 orthogonale Frameworks + PARALLAX)
│   ├── Movy v0.0.4 Workspace (10 Crates, external_frameworks/movy/crates/, 491 pub fns)
│   │   ├── movy (CLI ~125 MB; Subcommands fuzz/test/fuzz-one/replay-seed/trace-tx/static-analysis/
│   │   │   build-deploy/export-repo-info/call-graph/type-graph)
│   │   ├── movy-fuzz (SuiFuzzExecutor, FuzzMetadata, Live-Kognitions-Hook, Z3-256-Bit, Booster-Scheduler,
│   │   │   FlashWrapper 5 Venues + Pyth-Prefix, eval.jsonl-Streaming)
│   │   ├── movy-replay (Multi-Tracer: TreeTracer/TeeTracer/SelectiveTracer/Concolic/SuiFuzzTracer/LCov)
│   │   ├── movy-analysis (MoveTypeGraph/MoveCallGraph: Producer→Propagator→Monetizer)
│   │   ├── movy-static-analysis (5 Bytecode-Detektoren), movy-sui (CachedSnapshot <50 ms, RocksCachedStore,
│   │   │   DexForkedReplayStore, SuiGrpcClient/Tonic, CheatScenario, 21-Tabellen-SQLite)
│   │   └── movy-types / movy-sui-stds / movy-aptos (keine belegte Aptos-Integration) / movy-fork-tests
│   ├── 8 orthogonale Frameworks (Super-Arm-Matrix Cluster A1–F5, Rxsb8Y6juf4L)
│   │   ├── 1 PARALLAX (fork_verifier; sui-fork-real) — s. §8
│   │   ├── 2 Revela (Bytecode-Decompiler; upgrades→edges)
│   │   ├── 3 Skry (statisch; takes_cap/writes_shared, Datalog-CPG)
│   │   ├── 4 MoveScanner (statisch; CFG/Dataflow/Call-Graph/Detektoren, 6-IR)
│   │   ├── 5 Knowdit (Python-Graph-Engine scripts/knowdit_rex_ityfuzz_graph_engine.py; Repo-Modell, Defektklassen, Funktionsgraph; Rex-/ItyFuzz-Adapter OFFEN/UNSUPPORTED)
│   │   ├── 6 sui-prover/Boogie (formal; 5 Workspace-Crates, 1.495 pub fns, Boogie 3.5.8,
│   │   │   3 verifizierte Specs N5, grounded Move-2024-Specs 90b6ef0a)
│   │   ├── 7 Z3 + cvc5 (SMT-Dual-Racer QF-BV-256; VM2 Triple-SMT + Bitwuzla)
│   │   └── 8 Certora-CVLM (formal; external_frameworks/cvl-move-proto) — OFFEN
│   └── sui Runtime-CLI (move-build/move-test/local-fork; 42 Pakete / 22 Shared Objects in Registry)
│
├── QUERSCHNITT A — SQLite/Arrow-Steuerkanal (/dev/shm/shadow_ipc; 0 JSON im Hot-Path laut M-24) — s. §5
├── QUERSCHNITT B — Graph- & Speicher-Ring (LadybugDB v0.24 + Kognitiver Ring) — s. §6
├── QUERSCHNITT C — Leontief/UCB-Feedback (Event-Reset C2UCB, Sparse-Leontief/Adjoint, Jetson) — s. §7
├── QUERSCHNITT D — 4-Node-Topologie (VM1/VM2/Jetson/LAN-PC + Laptop als Git-Koordinator) — s. §9
├── QUERSCHNITT E — Geplante Kuzu-Funktionen in Ladybug/Neo4j + Python-Rückkopplungspfad — s. §13
│   ├── Kuzu-Legacy: kuzu_cpg_engine.py (QueryResult-df/arrow/networkx/torch_geometric, Feature-Vektoren,
│   │   Five-Store-Vektoren, Provenanz, Writer-Locks, RPC-Helper) — HISTORICAL/read-only (F-28)
│   ├── Ladybug-Ziele: QueryResult-Oberfläche, >100k-Parität, Neo4j-Projektion/Reader-Wirkung — OFFEN/PARTIAL
│   └── Rückkopplung: ipc_ucb_combination_feedback.csv → ucb_combination_feedback.arrow →
│       leontief_ucb1_assignment → next-arm (Reader-Receipts + Generation gebunden)
└── QUERSCHNITT F — Messwert-/SSOT-Pflichten (JSON/SSOT, Workboard, Memory, Markdown/AGENTS) — s. §14
```

**Steuerkette Writer → Leser → Wirkung (live gebundene Rollen):**

| Kette | Writer → Leser | Live-Stand | Wirkung |
| :--- | :--- | :--- | :--- |
| Scheduler → Rust | Python `ipc_movy_control` → Rust-Reader (main.rs) | **Live `2026-12-27`: VM1=`0` / VM2=`46`** (N7-Readback; Azure-Live bestätigt); VM1 N4-Cutover **OFFEN** | Framework-Dispatch/Arm-Wahl nur VM2 belegt; VM1-Steuerkanal **OFFEN** |
| Rust → Scheduler | Rust `ipc_framework_observations` → Python-Reader | aktuell `0` Zeilen | **OFFEN** |
| Movy → Feedback | `eval.jsonl`/Tree-Traces/NormalizedExecutionResult → python_feedback | deklariert; produktive NormalizedExecutionResult→Ladybug **OFFEN** | **OFFEN** |
| Ladybug → UCB | Ladybug/Kognitive-Reader → Leontief-UCB-Priors | Komponenten live; durchgehende Kette **OFFEN** (s. §10.1) | **OFFEN** |
| UCB → Movy | `leontief_ucb1_assignment` → nächste Fuzz-/Prover-Kombination | `22.572`/`17.280` Zeilen (§62-Livelesung); M-24-Rolle OFFEN/MISSING | **teiloffen** |

---

## 2. Movy v0.0.4 — 10 Workspace-Crates + 7 Adapter

**10 Workspace-Crates** (`external_frameworks/movy/crates/`, Quelle `§61.1` + Framework-Matrix; Movy `v0.0.4`, `491` pub fns laut AST-Index):

| # | Crate | Kernrolle |
| :--- | :--- | :--- |
| 1 | `movy` | CLI (`~125 MB`); alle Subcommands (`fuzz`, `test`, `fuzz-one`, `replay-seed`, `trace-tx`, `static-analysis`, `build-deploy`, `export-repo-info`, `call-graph`, `type-graph`); Non-Fuzz-Rollen (`trace-tx`, `test`, `build-deploy`) mit `:9005` als lokalem Verifikationsendpunkt |
| 2 | `movy-fuzz` | LibAFL-Mutations-Fuzzing + 256-Bit Concolic-Z3, Power-Booster, 5-Venue-FlashWrapper, `eval.jsonl`; Live-Kognitions-Hook (Steuerdaten alle `50` Zyklen) |
| 3 | `movy-replay` | Multi-Tracer-Architektur (`TreeTracer`, `TeeTracer`, `SelectiveTracer`, `ConcolicState`, `SuiFuzzTracer`, `LineCoverageCollector`); zwei-Stufen Auto-Tracer |
| 4 | `movy-analysis` | `petgraph`-basierter Typ-/Aufrufgraph (`find_producers`/`find_consumers`); 3D-Defekt-Tripel (`796` Triplets) |
| 5 | `movy-static-analysis` | **8** statische Move-Bytecode-Detektoren: Bool-Judgement, Infinite-Loop, Precision-Loss, Type-Conversion, Unchecked-Return, Unused-Const, Unused-Private-Fun, Unused-Struct (`§61.1` nennt historisch 5; Quellstand `src/sui/` zählt 8) |
| 6 | `movy-sui` | `<50 ms` Binary-Snapshot, Zstd-RocksDB, DEX-Pool-Forking, Tonic-gRPC, Multi-Epochen-Cheatcodes, 21-Tabellen-SQLite-Export |
| 7 | `movy-types` | Typsicheres Move-ABI-/PTB-Typsystem (`ObjectPerms`, `NestedResult`); kanonisches PTB-Austauschformat über `/dev/shm/shadow_ipc` |
| 8 | `movy-sui-stds` | Eingebettete Sui-/Testing-Standardpakete (Cargo-Abhängigkeit des CLI) |
| 9 | `movy-aptos` | Keine belegte produktive Aptos-Integration (nur minimale Symbole) |
| 10 | `movy-fork-tests` | Offline-/InProcess-Testharness für Forkpatches; kein aktiver Produktionsworker |

**7 Movy-Adapter** (`crates_movy_adapted/*`, alle in `rust_controller/Cargo.toml` gebunden; Fähigkeiten: rust-controller-movy-glue, smt-model-to-bcs, w2-version-skew-wiring):

| Adapter | Rolle |
| :--- | :--- |
| `movy_adapter_dof` | DOF-Objekt-Ernte für Movy (`harvest_dof_objects_for_movy`) |
| `movy_adapter_flash` | Flash-Wrapper (5 Venues + Pyth-Prefix) |
| `movy_adapter_graph` | Movy-Adapter-Graph → `dual_graph` (`ingest_movy_adapter_graph`; PKG-15 wiederhergestellt) |
| `movy_adapter_oracles` | Oracle-Findings/Events (`OracleFinding`) |
| `movy_adapter_orchestrator` | Orchestrierungs-Glue rust_controller↔Movy |
| `movy_adapter_sequence` | `MoveSequence`-/PTB-Sequenztransformation |
| `movy_adapter_smt` | SMT-Modell → BCS; W2-Version-Skew-Wiring |

**2-Brücken-Architektur** (§31.2): Brücke 1 = In-Process-Bindung der 28 lokalen Crates in `rust_controller`; Brücke 2 = Zero-Copy-`/dev/shm`-Steuerbrücke zu den Movy-Prozessen (Steuerkanal + Rückkanäle `eval.jsonl`, Tree-Traces, typisierte Witness-Seeds für PARALLAX-Replay).

## 3. Rust — 28 bound local Crates & Thin Dispatch

- **`28` bound local Crates** (F-27-Schutz: `bound_local_crates_count() == 28`; AST-Index: `35` lokale Cargo-Pakete im Scan, davon `28` in `rust_controller` gebunden): **16** Architektur-Crates (`crates/*`) + **5** Tool-Adapter (`adapters/*`) + **7** Movy-Adapter (`crates_movy_adapted/*`).
- Kern-Verdrahtung (Brücke 1): `shadow-scheduler` (`DiscountedUcbArmState`, `ParetoFitness5D`) ↔ `rust_controller::scheduler`; `shadow-property-backends` (7-Artefakt-Compiler, `vm_cascade`) ↔ `property_spec`/`vm_execution_bridge`; `shadow-validators` (`Z3SeedFeedbackTransmuter`, `anti_fp_gate`) ↔ `anti_fp_gate`; `shadow-graph-store`/`shadow-search-planner` ↔ `storage_router`/`search_planner`.
- **Thin Dispatch:** `rust_controller` ist deterministischer Framework-Dispatcher (Framework-Auswahl aus Ebene-1-Entscheidung, deterministische CLI-Argumente, Fail-Closed-Gates, gekoppelte Patched-Control-Verifikation), kein Schwerrechner; `pub mod monitor;` obligatorisch (F-27).
- Rust-Reader für PARALLAX (`parallax_fork.rs`), Ladybug/Arrow (`shm_arrow_lbug`), SQLite-WAL (STRICT, read-only, `query_only`, `trusted_schema=OFF`).

## 4. Python-Module (Ebene 1, AST-Index @ `de3307f6`)

| Paket | Module | Kernrollen |
| :--- | :--- | :--- |
| `src/sui_audit_workflow` | `31` | Scheduler (Event-Reset C2UCB), `unified_math_prob_core` (Leontief/UCB), Framework-Runner/-Matrix, Anti-FP-Gates, Z3-Prover, MCP-Server, Azure/Cosmos/MAF |
| `edge_memory` | `14` (+ `move_rules.metta`) | Ladybug-Engine, Multi-Graph-Sync, tree-sitter-Ingest, Sophia/Cognee/Graphnosis/PUMA-Engines, Jetson-Daemon |
| `research/quality_atlas` | `9` (AST-Zählung) | Quality-Atlas-Pilot |
| `research/*` (Pilotverzeichnisse) | `4` Verzeichnisse / `13` Module | atlas_batch_pilot, quality_atlas, telemetry_presence_check, version_map_pilot |
| `scripts` | `92` aktive referenzierte (+`5` Hilfsskripte, erweitern Bestand nicht) | Ops/Feedback/Orchestrierung/Verifikation (s. Baum §1) |

## 5. SQLite/Arrow-Steuerkanal (/dev/shm/shadow_ipc)

| Kanal | Writer → Leser | Live-Stand (Quelle) | Status |
| :--- | :--- | :--- | :--- |
| `ipc_movy_control` (SQLite WAL) | Python (control bridge) → Rust-Reader | **Live `2026-12-27`: VM1=`0` / VM2=`46`** (`control_documents_read=46`, `control_rows_written=46`) | **BELEGT nur VM2**; VM1=`0` ist ein echter Live-Bruch (N4 **OFFEN**) |
| `ipc_framework_observations` | Rust-Writer → Python-Reader | **Live `2026-12-27`: `0` Zeilen (beide VMs)** | **OFFEN** (echter Live-Bruch) |
| `leontief_ucb1_assignment` | Leontief-UCB-Loop → Kombinationswahl | Zeilenstand `22.572`/`17.280` (§62-Livelesung) — **Zeilen ≠ Wirkung**: die Wirkung (Reader-Receipt → nächste Kombination) ist **generationenscharf** je Generation nachzuweisen | M-24-Rolle **OFFEN/MISSING**; generationenscharfe Wirkung **OFFEN** |
| `ipc_validation_queue` | Validierungs-Warteschlange | `13.386` Einträge (§62) | Zeilenstand, **keine eigenständige Beweiskraft** |
| `ipc_smt_witnesses` | SMT-Racer → Zeugen-Lager | `810` Zeugen (§62); historisch >15.169 SAT-Zeugen (Z3+cvc5, GCP-Node) | Zeilenstand, **keine eigenständige Beweiskraft**; Zeugenqualität separat zu prüfen |
| Arrow IPC v2 `lbug_l2_w1_w10.arrow` | Ladybug-Writer → L2-Leser | W1..W10: VM1 `58.231` / VM2 `75.498` Zeilen | W11 **OFFEN** (Schema/Writer/Reader) |
| `ipc_ucb_combination_feedback.csv` | Rust-Writer (`rust_controller/src/main.rs::append_ucb_combination_feedback`, PKG-92 B8, fail-closed: nur `CLASS2_COVERAGE`/`CLASS3_REFUTED`/`CLASS4_CONFIRMED`/`CLASS6_FALSIFIED_FP`, nie Crashes/Timeouts/CALIBRATION_ONLY) → Python-Reader | rohe CSV im IPC-Dir; Funktions-Docstring nennt noch Legacy-JSONL | **aktiv (CSV)** |
| `ucb_combination_feedback.arrow` | Python-Projektion (`edge_memory/sync_unified_multi_graph.py`): vollständige CSV-Generation per SHA-256 schneiden, Zeilen validieren, atomar publizieren (temp+fsync+rename); Reader konsumiert **exakt die publizierte Generation** (`source_generation_sha256`) | Reader-Receipts/Generation gebunden; `next-arm`-Kette: `_record_outcome` (`ucb_combo`, 30-Klassen) → Ketten-Korroborationsmultiplikatoren → `_upsert_assignments` | **aktiv**; Legacy-JSONL (`combination_feedback_delta.jsonl`) bleibt kompatibel |
| Movy-Seitenkanäle (`movy_objects`/`tree_traces`/`fuzz_meta`) | Movy → Rückkanal | **JSON/CSV-Pfade, keine nativen Arrow-Kanäle**: `fuzz_meta.json` (649 MB), `tree_traces/<target>_<cycle>.tree.json`, `eval.jsonl`, `crashes/<id>.json` (§31.2); Live-Kognitions-Hook alle `50` Zyklen | aktiv als **JSON/CSV**; **Zero-JSON ist Migrationsziel, nicht Ist-Stand** |

Hot-Path-Vertrag laut M-24: **`0` JSON** ist das **Migrationsziel** für den Steuer-/Datenfluss zwischen Ebene 1 und 2 (SQLite WAL + Arrow IPC v2). **Ist-Stand: JSON/CSV-Kompatibilität aktiv** — Rust schreibt `ipc_ucb_combination_feedback.csv` (Python projiziert `ucb_combination_feedback.arrow`); ältere Controller-Revisionen emittieren noch `combination_feedback_delta.jsonl` (Legacy-Pfad bleibt lesbar); Movy-seitige Kanäle (`movy_objects`, `tree_traces`, `fuzz_meta`) sind JSON/CSV, keine nativen Arrow-Kanäle.

## 6. Ladybug & Kognitiver Ring (Graph-/Speicher-Ring)

| Komponente | Live-Stand (2026-12-27) |
| :--- | :--- |
| **LadybugDB v0.24** (`ladybug_cpg_v27.lbug`) | VM1 CPG `298.624` Knoten / `300.666` Kanten (`107` `PRODUCER_TO_PROPAGATOR`, `99` `PROPAGATOR_TO_MONETIZER`); VM2 `927.777`/`932.071` (§62-Livelesung `2026-12-27T01:40Z`, Guest `197aa340`; M-24 nennt `932.296` Kanten zur PKG-158-Merge-Sicht `2026-12-27T04:38` @ Guest-Release `7d2d77b1` — **Revisionsdrift: zwei Zeitpunkte/Guest-HEADs, keine eine aktuelle Zahl**; `919.155` `AstNode`, `919.183` `AST_CHILD`); NaviX `vector_status=LOADED`; Kùzu 0.11.3 read-only archiviert (F-28) |
| **Sophia III** (`asi_arch_memory.db`) | `5.418` Episoden, `3.185` `verified_findings_v4`, `489` Multi-Defekt-Kombos, `101` Domain-Patterns, `20` Propertyspec-Templates, `16` Kalibrierpaare |
| **Cognee ECL** | `5.887` Events, `25` FP-Penalties, `240 KB` Live-Feedback → `bandit_policy.rs` & `mission_filter/mod.rs` |
| **HelixDB** (`helix_graph_vector.sqlite3`) | `547` Nodes / `3.009` Edges, 4096-Bit-HDC-Dedup → `storage_router.rs` |
| **PUMA** (`move_rules.metta`) | `74` Zeilen Regeln → `invariant_synthesizer.rs` |
| **Graphnosis** (`graphnosis.gai`) | `2,25 MB` → 7-State-Automat |
| **Dual-Graph / Neo4j L3** | `dual_graph_state.json` `1,22 MB` + LAN-PC `192.168.178.61:17687` |
| **BigQuery lokale Mirrors & Knowledge-Stores** | `373.740` Eval-Raum + `796` 3D-Tripel; `5` deklarierte Knowledge-Stores (`codewissen`/`dokuwissen`/`graphwissen`/`laufzeitwissen`/`verifikationswissen`; Dateizählung `4/4/3/5/15`); Rust-Mapping bindet `4` Store-Klassen an Tool-Arme (`resolve_knowledge_store`); **Azure-Live: nur `2/5` aktiv** — restliche OFFEN, Aktivität je Store erst per Messung belegen |
| **DuckPGQ** (`shadow_pgq.duckdb`) | Analytische Read-Only-Senke; PKG-148-Matrix: `LIVE` (Read-only feedback written evidence); Produktivrolle in der aktiven 4-Node-Topologie separat zu messen |
| **ArcadeDB** | `>=26.10.1` CVE-Guard deklariert (PKG-134); **keine produktive Instanz belegt — OFFEN/UNSUPPORTED** |
| **FalkorDB** | Nur Ziel-Routing der Post-Kùzu-Liste; **keine produktive Instanz belegt — OFFEN/UNSUPPORTED** |

**Kognitiver Ring:** alle Komponenten live vorhanden; die **durchgehende Writer→Leser→Wirkung-Kette ist OFFEN** (M-24: Cognitive Writer→Reader→Effect OFFEN; Prior/Feedback OFFEN) — Details §10.1.

## 7. Leontief/UCB-Feedback

- **Zwei UCB-Rollen (nicht austauschbar):** `EventResetUcbBandit` (`scheduler.py`; non-discounted Event-Reset + fail-closed Sparse-Leontief-Adjoint-Priors, harmoniert `1:1` mit `crates/scheduler/src/lib.rs::EventResetUcbArmState`; Schema `schemas/scheduler_event_reset_ucb.schema.json`) ist die **aktive Zielspezifikation** der Ziel-Ranking-Kette (`rank_targets_with_leontief_and_event_reset_ucb`); `Ucb1Bandit` (discounted, `CANONICAL_UCB_GAMMA=0,95`, harmoniert `1:1` mit `rust_controller/src/scheduler.rs`) bleibt als Framework-Budget-/Arm-Allokationsrolle aktiv. `math:discounted_ucb1` ist als Ziel-Spec supersediert, **nicht** als Komponentenrolle; Mission-Filter + Arm-Eligibility + E1-Prior-Cap gelten für beide.
- **Rückkopplungskanal Rust→Python→Assignments→next-arm:** Rust `main.rs` schreibt fail-closed `ipc_ucb_combination_feedback.csv` (PKG-92 B8; nur belegte Outcome-Klassen, nie Crashes/Timeouts/Calibration); `edge_memory/sync_unified_multi_graph.py` schneidet eine vollständige CSV-Generation (SHA-256), validiert Zeilen (4 erlaubte Reward-Klassen mit erwartetem `is_support`, Gewicht `>0`, Delta `>=0`), publiziert atomar `ucb_combination_feedback.arrow` und konsumiert **exakt die publizierte Generation**; `_record_outcome` (`ucb_combo`, 30-Klassen-Codes) → Producer→Propagator→Monetizer-Ketten-Korroborationsmultiplikatoren → `_upsert_assignments` (`leontief_ucb1_assignment`) → nächste Kombination/Arm. Reader-Receipts und Generation (`source_generation_sha256`) sind Kanalbestandteil; **produktive Wirkung pro Generation bleibt OFFEN**.
- **Sparse-Leontief + Adjoint:** Jetson CUDA 13.2 cuSPARSE FP64 8-Op (`196` Priors @ CP `341905794`, Generation `gen-341905794-2539c6a71f15`, `29.196` Knoten, `112.182` NNZ, MRR `0,986957`, `5/5` Guards) via Laptop-Relay; **produktiver Blend in die Live-UCB OFFEN**.
- **`leontief_ucb1_assignment`** (SQLite): `22.572`/`17.280` Zeilen (§62-Livelesung VM1/VM2).
- PKG-148 generationengebundene Live-Evidenz (Primary): Generation `d98998504c…`, `write_seq=11`, `reward_policy=zero`, primal/adjoint rel. Fehler `~1e-16`, Receipts `2/2` verifiziert (Quelle `config/azure-targets.json#/runtime_health/primary_pkg148/sqlite_readback`) — nur für die berichteten Generationen bewiesen.
- UCB-Parameterrollen (§31.1 Quellenabgleich): Controller-Discount `0,98`, Root-Scheduler `0,95`, Cognee-Offsetdecay `0,95` — unterschiedliche Rollen, keine stillen Angleichungen.

## 8. PARALLAX (Fork-Verifikation, CP `341905794`)

| Endpunkt | Rolle | Transport | Status |
| :--- | :--- | :--- | :--- |
| `:9002` | Unpatched Mainnet-Fork (GetObject BCS + SimulateTransaction BCS) | HTTP/2 Tonic gRPC `sui.rpc.v2` | live (VM1/VM2) |
| `:9006` | Patched Control Fork (Patched-Negative Control; `distinct_patched_state_count=1` im Same-Checkpoint-Upgrade-Test) | HTTP/2 Tonic gRPC `sui.rpc.v2` | live (VM2) |
| `:9005` | E2-PTB-Verifikation **und** lokaler Verifikationsendpunkt für Non-Fuzz-Subcommands (`build-deploy`, `trace-tx`, `test`); Leser `rust_controller/src/parallax_fork.rs`, `scripts/ops/verify_e2_ptb_on_parallax_9005.py` | HTTP/2 Tonic gRPC `sui.rpc.v2` | `ACTIVE_LOCAL_FORK_ENDPOINT` (vor PKG-157 FREI/entflochten) |

PARALLAX ist Framework Nr. 1 der 8 orthogonalen Frameworks und Patched-Control-Seite von Copula Gate C; `sui-fork-real`-Build-Provenienz und Move-v7-Pfad (`sui move disassemble`) **OFFEN**; E3 erfordert Mainnet-Replay `>$100` + Zero-Loss-Control (**OFFEN, 0 Mainnet-TX**).

## 9. 4-Node-Topologie (2026-12-27)

| Node | Rolle & Live-Stand |
| :--- | :--- |
| **VM1 Primary** `172.191.172.47` (`vm2`/`shadow-azure-primary`, eastus, RG `shad2333`, Standard_E8bds_v6, 512G PremiumV2 `/srv/shadow` + 440G NVMe temp) | `6× movy sui fuzz`; Ladybug `298.624/300.666`; Static-RAM `9,24 GiB→53 MB`; Listener `:9002/:9006/:9101` (**`:9101` nur Stubs ohne Samples**, Azure-Live); Live-Release `3ddd4b2a` — **Release-Drift zu VM2 `7d2d77b1`** (Azure-Live `2026-12-27`); PKG-148-Cutover `(a70949ac)` `PREPARE_OK/CUTOVER_OK`; **N4-Cutover OFFEN, `ipc_movy_control=0`** |
| **VM2 Secondary** `20.121.136.17` (`shadowvm2`, 8 vCPU/64 GiB Ubuntu 24.04) | `0×` Fuzz (`MOVY_FUZZ_PROCS=0`); Triple-SMT `Z3+cvc5+Bitwuzla`; Ladybug `927.777/932.071`; Static-RAM `18,89 GiB→106 MB`; PARALLAX `:9002/:9006`; `ipc_movy_control=46`; Release `7d2d77b1` (N4/N5/N7-Readbacks verifiziert; frühere Kapsel-Beobachtung 01:40Z: `197aa340`); **9 Non-Fuzz-Subcommands OFFEN** |
| **Jetson Orin** `or@192.168.178.36` (ARM64 sm_87, CUDA 13.2) | Leontief-Co-Prozessor (`shadow-jetson-leontief.timer`, 5 min, linger; Blend/Prior-Skripte unter `scripts/ops/`, u.a. `shadow_multi_graph_feedback_daemon.py` mit Prior-Writer-Lock); Priors-Blend **OFFEN** |
| **LAN-PC** `ff@192.168.178.61` (16 GB; aktualisiert von `.41` am 2026-12-26) | Docker Neo4j L3 `:17687` + Cognee `:18011` (SSH-Tunnel); Tailscale `100.94.163.112`; kein `/opt|/srv`-SHADOW-Deployment; Mirror-Cron → VM1+VM2 |
| Laptop/Editor (Windows) | DEVELOPMENT/GATE_AND_CI: Git-Koordinator, `0` Compute |

## 10. Offene Architektur-Lücken — die drei Brüche + Restliste

### 10.1 Bruch 1 — Ladybug-Tiefe & Kognitionsbrücken = 0
`ladybug_cpg_v27.lbug` trägt nur AST/AST_CHILD-Tiefe: **`CFG_NEXT=0`, `DATA_DEP=0`, `TAINT_*=0`, `UPGRADED_FROM=0`**; sämtliche kognitiven Brückentabellen (`VerifiedBounty`, `SophiaEpisode`, `CogneeFeedbackNode`, `DualGraphNode`, `MovyFunctionNode`) = **`0`**. Folge: dünne Wellen **W2 (`33–44` Zeilen)** und **W9 (`0–10` Zeilen)**; kognitive Writer→Leser→Wirkung-Kette, Prior-/Feedback-Pfad und produktive `NormalizedExecutionResult`-Rückkopplung in Ladybug **OFFEN**. (Quellen: §62, M-24/§62.1, Kapsel `proven_live_gaps_to_close`.)

### 10.2 Bruch 2 — VM-Memory-Pfad-Split
Für `asi_arch_memory.db` (Sophia III), `cognee_feedback.json` und `graphnosis.gai` bestehen zwei parallele Speicherpfade auf den VMs: **`/opt/shadow/current/data/memory/` vs. `/srv/shadow/prod/data/memory/`** — Azure-Live `2026-12-27`: die Pfade tragen **unterschiedliche Schemas und Kopien** (realer Revisions-/Pfad-Drift, kein bloß historischer Wert); Vereinheitlichung OFFEN. Risiko: Reader binden an unterschiedliche Kopien des Kognitiven Rings (Wirkungsverlust/Evidenzsplit).

### 10.3 Bruch 3 — AST-/Kapsel-Revisionsdrift (durch PKG-159 live gebunden)
Vor diesem Task zeigten Index-/Kapsel-Metadaten unterschiedliche Revisionen: AST-Index gebunden an `046d8fd8` (PKG-158-Merge-Zeitpunkt, inkl. `UU src/sui_audit_workflow/mcp_server.py` im damaligen Dirty-State), Kapsel-`worktrees.openclaw_active.observed_head=7d2d77b1` (01:40Z), Kapsel-`ast_index_rebuild`-Zähler aus der PKG-148D-Ära (`7.386` Symbole @ `6f2f38e0`), `pkg154_source_revision=5533a11e` (`NOT_DEPLOYED`) sowie Berichts-Zeiger auf `c36b3293` — während der Worktree-HEAD `de3307f63c5d376ec8a4f048bd967a17903d1f5a` ist. **Auflösung durch PKG-159:** `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` wurde mit dem vorhandenen Generator (`--rebuild --no-codex-export --no-full-catalog-export --requested-anchor de3307f63c5d376ec8a4f048bd967a17903d1f5a`) **live an `de3307f6` gebunden**; Zähler: `8033` Symbole / `133` Call-Edges / `10` Movy-Crates / `28` gebundene Rust-Crates / `31` Python-Kernmodule. Kapsel- und Coordination-PKG-Floor-Zeiger (`active_pkg`, `state_pointer`) bleiben im Eigentum des Koordinators und sind nicht Teil des Schreibumfangs dieses Tasks. **Anti-FP-Präzisierung (`PKG159-TREE-ANTI-FP`):** der Rebuild hat **nur den Anker** korrigiert (Bindung an `de3307f6`); zwei Driftreste bleiben **echte offene Lücken**: (a) **reine HEAD-Inventur OFFEN** — der Index-Scan bildet den Worktree inkl. uncommitteter/fremd-modifizierter Dateien ab (`scan_semantics`), nicht eine saubere HEAD-Only-Inventur; (b) **Kapseldrift OFFEN** — `SWARM_AND_ARCHITECTURE_CAPSULE.json` führt weiter `worktrees.openclaw_active.observed_head=7d2d77b1` (01:40Z), PKG-148D-`ast_index_rebuild`-Zähler und `pkg154_source_revision=5533a11e` (`NOT_DEPLOYED`).

### 10.4 Weitere bewiesene offene Lücken
1. **W11** (Arrow-Schema/Writer/Reader) OFFEN.
2. **`ipc_framework_observations=0`** (Rust→Python-Rückkanal) OFFEN.
3. **Copula Gate C:** empirische `>99 %`-Präzision nur Szenario; zweite unabhängige Zeugenfamilie + gekoppelte Patched Controls OFFEN.
4. **Certora-CVLM** OFFEN (deklariert, nicht live).
5. **VM1-N4-Cutover** (aktive Worker-Schutzplan) OFFEN; einheitliches VM1+VM2-Deploy der PKG-157-Commits `a9105698..7d2d77b1` und Merge `feat/openclaw-sync` → `feat/movy-01-06-integration` ausstehend.
6. **VM2 Non-Fuzz:** alle `9` erlaubten Subcommands einzeln deployen/akzeptieren (OPEN).
7. **`scripts/ops/framework_dependency_matrix.py`** inzwischen durch `0d86cbf9` ergänzt (`20` Komponenten, `12` Links, `PATH_PROBE_ONLY` — deklarierte Verdrahtung, keine Runtime-Akzeptanz).
8. **HackenProof Testnet-PoC-Pfad** OFFEN (keine Bounty-Einreichung, `E3=0`); konkrete Shared-Object-/Coin-PTB-Synthese (`:9002` vs `:9006`), `sui-fork-real`-Build-Provenienz und Move-v7-Pfad OFFEN.
9. **E2/E3/full_loop:** unabhängige Signoffs OFFEN (`E2=0`, `E3=0`, `full_loop_accepted=false`).
10. **Infra:** CI/Sonar self-hosted Runner offline; GitLab `ci_quota_exceeded`; PKG-66 separat; >100k-Ladybug-Produktionsparität OFFEN; Cognee-Backend-Review, Elastic-Publish/Readback und SonarQube-Final-Gate bleiben separate Gates.
11. **Release-Drift VM1↔VM2 (Azure-Live `2026-12-27`):** VM1 `3ddd4b2a` vs. VM2 `7d2d77b1` — einheitliches Deploy OFFEN.
15. **Gateway-Doppel-Listener/Config-Drift `18789`/`18790`:** Live-Socket-Readback `2026-12-27 06:39 CET` (unabhängig bestätigt `06:48 CET`): **beide** `127.0.0.1:18789` **und** `127.0.0.1:18790` stehen auf `LISTEN` mit **derselben OwningProcess-PID `23568`**; `config/agent-runtime.json` trägt Endpoint `http://127.0.0.1:18790/v1/chat/completions`; der aktive Coordinator-Vertrag nennt `18789` als globale Route; Alt-Dokumente (`docs/memory/members/*.json`, `docs/memory/CAPABILITY_TRACE_INDEX.json`, `docs/plans/sections/CAP37/CAP44`, `canonical_brain_plans`) nennen `18789`. **Kanonische Route-Zuordnung OFFEN** — nach Vertrag `18789` als globale Route mit parallel beobachtetem `18790`-Listener/Endpoint; `openclaw status/config`-Aufrufe time-outen und liefern keinen weiteren Beweis. Bereinigung OFFEN.
16. **ADX untracked/KQL OFFEN:** `scripts/indexing/index_shadow_to_adx.py`, `config/kusto/`, `bicep/adx_project_index.bicep` sind untracked (nicht committet); KQL/Live-Status OFFEN.
17. **Framework-Matrix-Revela-Pfad stale:** `scripts/ops/framework_dependency_matrix.py` deklariert `scripts/ops/revela_onchain_decompiler_bridge.py`; die Datei liegt real unter `scripts/revela_onchain_decompiler_bridge.py` → Revela erscheint `DECLARED_WITH_MISSING_INPUTS`; Korrektur nur per Code-Änderung (außerhalb dieses Doku-Tasks).
18. **Rex-/ItyFuzz-Adapter OFFEN/UNSUPPORTED:** Knowdit-Graph-Engine live; die Rex-/ItyFuzz-Integration ist nicht belegt.
12. **`ipc_movy_control` VM1=`0` (Azure-Live `2026-12-27`):** Steuerkanal auf VM1 wirkungslos (VM2=`46`); N4-Cutover ist Voraussetzung.
13. **Ladybug-Lesepfad instabil (Azure-Live `2026-12-27`):** WAL/Checkpoint-Instabilität im Live-Lesepfad.
14. **`:9101` nur Stubs (Azure-Live `2026-12-27`):** Prometheus-Exporter-Endpunkte ohne Samples.

## 11. Evidenzgrenze & Schutzregeln

- **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`, `0` Mainnet-TX** — dieses Dokument ist Dokumentation/Navigation, keine Laufzeit-, E2- oder E3-Abnahme und keine Hochstufung.
- **Keine Vollständigkeitsbehauptung ohne Messwerte:** jede `LIVE`/`BELEGT`-Aussage benötigt Wert + Zeitpunkt (UTC) + Quelle/Guest-HEAD; ohne Messwert gilt `OFFEN`. Zeilenstände (`ipc_validation_queue`, `ipc_smt_witnesses`, `leontief_ucb1_assignment`) sind Inventar, keine Beweise (s. §14).
- `F-27`/`F-28`: `28` bound local Crates + `pub mod monitor;` funktional erhalten; keine DB-/Graph-/Korpus-Resets; Zero-Belobog; Movy `v0.0.4` erhalten.
- Schreibumfang PKG-159: ausschließlich `docs/architecture/2026-12-27-pkg159-full-architecture-tree.md`, `§62.2` in `docs/00-MASTER-ARCHITECTURE-PLAN.md`, `§56.3` in `implementation_plan.md`, kuratierte Erweiterung von `docs/00-MASTER-INDEX.json` und Rebuild von `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` (ohne externen Export). Keine Movy-/Graph-Produktionscodeänderung, kein Commit, keine VM-Annahme.
- Fremde Dirty-Dateien im Worktree (`artifacts/pkg84_89_receipts/pkg85_jetson_cross_node_receipt.json`, `data/memory/domain_gap_hypotheses.json`, `data/memory/leontief_atlas_priors.json`+`.sbf`, `scripts/indexing/build_worktree_ast_and_wiring_index.py`) bleiben unangetastet erhalten.

## 12. Quellen (Herkunft/Revision)

- `git rev-parse HEAD` = `de3307f63c5d376ec8a4f048bd967a17903d1f5a` (`feat/openclaw-sync`, `2026-12-27`); Movy-/Skill-Commits: `de3307f6` (PKG-159 Movy-06-Master-Skills + DevOps/Grafana), `e454759a`/`f8b80e0d`/`94a856f2`/`a3d091f4` (Master-Skills: `shadow-ci-quality-devops-clis-master`, `shadow-frameworks-grpc-bus-master`, `shadow-ladybug-cognitive-graphs-master`, `shadow-azure-ops-devtest-devops-master`, `shadow-devtest-otlp-grafana`, `shadow-role-skill-and-mcp-dispatch`; verifizierte VM1/VM2-CLI-Installation sonar 1.15/coderabbit/az 2.94/bicep/glab), `5de42642` (PKG-158 SSOT), `046d8fd8` (PKG-158 M-24-Merge), `0d86cbf9`/`90b6ef0a`/`b97d72a7`/`a3d62eb2`/`7d2d77b1`/`a9105698` (PKG-157).
- `docs/00-MASTER-ARCHITECTURE-PLAN.md` §61.1–§62.1; `implementation_plan.md` Kapitel 56 (`§56.1–§56.2`); `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json` (`pkg157_live_architecture_sync_2026_12_27`, `pkg158_current_2026_12_27`); `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` (PKG-159-Neubindung `de3307f6`); `config/environments.json`; `config/azure-targets.json`; `config/index_allowlist.json` (Freigabe-Verzeichnisse; generiert `.aiexclude`/`.geminiignore`/`.cursorignore`); `scripts/ops/framework_dependency_matrix.py` (`20` Komponenten/`12` Links); `rust_controller/Cargo.toml` (28 Bindungen); `docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md`.
- **Anti-FP-Quellen (`PKG159-TREE-ANTI-FP`):** `rust_controller/src/main.rs::append_ucb_combination_feedback` (PKG-92 B8, CSV-Writer); `edge_memory/sync_unified_multi_graph.py` (Generation-Schnitt/Validierung/Arrow-Projektion/Reader); `edge_memory/kuzu_cpg_engine.py` + `edge_memory/ladybug_graph_engine.py` (Legacy-/Ziel-Funktionen); `src/sui_audit_workflow/scheduler.py` (`Ucb1Bandit` γ=0,95 vs. `EventResetUcbBandit`); `scripts/ops/shadow_graph_feedback_loop.py` (`_query_l2_w_evidence`/`_record_next_combination_in_ladybug`); `rust_controller/src/framework_adapters.rs` (`resolve_knowledge_store`, `normalize_output`/`NormalizedResult`); `external_frameworks/movy/crates/movy-static-analysis/src/sui/` (8 Detektoren); `docs/reports/2026-12-24-pkg148-architecture-gap-matrix.json` (Graph-Status/Messwerte); `data/knowledge_stores/` (Dateizählung 4/4/3/5/15).

## 13. Geplante Kuzu-Funktionen in Ladybug/Neo4j & Python-Rückkopplungspfad (Owner-Ergänzung `2026-12-27`, messwertpflichtig)

Kùzu ist per `F-28` read-only archiviert (`kuzu_cpg.db`/`kuzu_l2_w1_w10.arrow` = `HISTORICAL`, Read-only-Migrationsquelle, kein aktiver Writer; Legacy-Shim bleibt für `8` Alt-Skripte). LadybugDB v0.24 ist der aktive L2-Nachfolger. Die folgenden Zweige führen Writer→Leser→Wirkung **und** eine Messwert-Spalte; ohne Messwert bleibt der Posten `OFFEN` — **keine Vollständigkeitsbehauptung**.

**13.1 Kuzu-Legacy-Funktion → Ladybug/Neo4j-Zielzustand:**

| Kuzu-Legacy-Funktion (`edge_memory/kuzu_cpg_engine.py`) | Geplantes Ziel in Ladybug/Neo4j | Writer → Leser → Wirkung | Messwert/Performance | Status |
| :--- | :--- | :--- | :--- | :--- |
| `compute_move_cpg_feature_vector` | CPG-Feature-Vektoren aus Ladybug-Tiefe | tree-sitter-Ingest → Ladybug-Writer → UCB-Prior-Wirkung | **kein Messwert**; W2 dünn (`33–44` Zeilen), Tiefe `CFG_NEXT=0` | **OFFEN** |
| QueryResult-Oberfläche (`get_as_df`/`get_as_arrow`/`get_as_networkx`/`get_as_torch_geometric`) | äquivalente Abfrageoberfläche über Ladybug/Neo4j | Graph-Store → Python-Reader → Analyse-/Feedback-Wirkung | **kein Messwert** | **OFFEN (geplant)** |
| `read_verified_five_store_domain_vectors` | Fünf-Store-Domain-Vektoren (2/5 aktiv) | knowledge stores → Reader → Korroboration | `2/5` Stores aktiv (Azure-Live); keine Latenz-/Volumenmesswerte | **TEILOFFEN** |
| `build_store_provenance_record`/`validate_store_provenance_readback` | Provenanz über Ladybug | Store-Writer → Reader → Provenanz-Check | Code vorhanden (`_merge_provenance_objects`/`_provenance_json`); **kein Messwert** | PARTIAL |
| `acquire_edge_writer_lock` | Single-Writer-Locks über Ladybug/Neo4j | Lock → Schreibzugriff → `0` Resets | Lock-Code vorhanden (`_private_lock_dir`/`_atomic_write_bytes`); **kein Messwert** | PARTIAL |
| Kuzu-Connection (`buffer_pool_size`, `read_only`, RPC-Helper) | Ladybug-Äquivalente | — | `resolve_dedicated_cpg_store_path`/`resolve_ladybug_buffer_pool_mb`/Checkpoint-Recovery vorhanden; **kein Messwert** | PARTIAL (Code vorhanden) |

**13.2 Graph-Ziele mit belegten Messwerten (PKG-148-Gap-Matrix `2026-12-24` + §62-Livelesung `2026-12-27`):**

| Ziel | Status | Messwert | Wirkung offen? |
| :--- | :--- | :--- | :--- |
| `ladybug_cpg_v27.lbug` | PARTIAL | additive W1–W10-Migration + isolierte Tests; volle Produktionsparität (>100k) offen | ja |
| `lbug_l2_w1_w10.arrow` | LIVE | VM1 `58.231` / VM2 `75.498` Zeilen (W1..W10) | W11 offen |
| Neo4j | PARTIAL | Loopback `5.26.35` aktiv; Projektions-/Reader-Wirkung partiell | ja |
| `kuzu_cpg.db` / `kuzu_l2_w1_w10.arrow` | HISTORICAL | read-only, kein aktiver Writer | — |
| `graphnosis.gai` | LIVE | `450`-Knoten-Live-Export | Reader-Wirkung prüfen |
| `dual_graph_projection_stream.arrow` | LIVE | `446/3.009` Live-Evidenz | — |
| `leontief_atlas_priors.arrow` | LIVE | `196` Jetson-Priors, Generation+Guards verifiziert, MRR `0,986957` | produktiver Blend offen |
| `helix_graph_vector.sqlite3` | PARTIAL | `551`-Knoten-Evidenz (Matrix `2026-12-24`) vs. `547/3.009` (§62 `2026-12-27`) — **Zähldrift** | volle Reader-Wirkung offen |
| `shadow_pgq.duckdb` (DuckPGQ) | LIVE | Read-only feedback written evidence | Produktivrolle 4-Node offen |

**13.3 Python/`sui_audit_workflow`-Rückkopplungspfad (Rust → Python → Assignments → next-arm):**

1. **Rust-Writer:** `rust_controller/src/main.rs::append_ucb_combination_feedback` → `ipc_ucb_combination_feedback.csv` (fail-closed, PKG-92 B8; nur `CLASS2_COVERAGE`/`CLASS3_REFUTED`/`CLASS4_CONFIRMED`/`CLASS6_FALSIFIED_FP`).
2. **Python-Projektion:** `edge_memory/sync_unified_multi_graph.py` schneidet eine vollständige CSV-Generation (SHA-256), validiert Zeilen und publiziert atomar `ucb_combination_feedback.arrow`; der Reader konsumiert **exakt die publizierte Generation** (`source_generation_sha256`); Legacy-JSONL bleibt kompatibel.
3. **Wirkungs-Rechnung:** `_record_outcome` (`ucb_combo`, 30-Klassen-Codes) → Producer→Propagator→Monetizer-Ketten-Korroborationsmultiplikatoren.
4. **Assignments:** `_upsert_assignments` → `leontief_ucb1_assignment` (Zeilen ≠ Wirkung; generationenscharf).
5. **Arm-Wahl:** `rank_targets_with_leontief_and_event_reset_ucb` (`EventResetUcbBandit`, aktive Ziel-Spec) bzw. `Ucb1Bandit` (γ=0,95, Framework-Budget) → `ipc_movy_control` → Rust Thin Dispatch.
6. **Graph-Feedback-Loop:** `scripts/ops/shadow_graph_feedback_loop.py` — `_query_l2_w_evidence` → `_run_ladybug_stage`/`_spawn_ladybug_stage` → `_record_next_combination_in_ladybug` (Fähigkeiten: `normalized-execution-result`, `reader-receipts`, `next-combination`); `normalize_output` → `NormalizedResult` (mit dokumentierten Limitierungen: keine verifizierte Paket-/Toolversion-/Provenanz im Roh-Output).

Messwerte entlang des Pfads: VM2 `46/46` N7-Readback, Zeilenstände, Generation-SHAs; **produktive Wirkung pro Generation bleibt OFFEN**.

## 14. Messwert- & SSOT-Pflichten (JSON/SSOT, Workboard, Memory, Markdown/AGENTS)

| Ablageort | Pflichtwerte | Regel |
| :--- | :--- | :--- |
| `docs/progress.json` (JSON/SSOT) | je Paket-`state_pointer`: Zeitpunkt (UTC), Verifikations-Exitcodes, Generation-SHAs, Zeilenstände, Guest-HEADs | keine Hochstufung ohne Werte |
| `docs/coordination.json#/current_execution` (JSON/SSOT) | aktive PKG, `source_revision`, VM-Checkout-Stände, `state_pointer` | Dispatch bindet an echte HEADs |
| `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json` (JSON/SSOT) | Topologie-Beobachtungen mit `observed_at_utc` + `live_commit_observed` (Zeitpunkt + Guest-HEAD), AST-Bindung | Kapseldrift aktiv schließen |
| `config/environments.json`, `config/azure-targets.json` (JSON/SSOT) | VM-Rollen, Releases, Controller-/Movy-SHA256, `acceptance` (E2/E3/full_loop/mainnet_tx) | Owner-/Azure-Live-Werte getrenert ausweisen |
| `docs/00-MASTER-INDEX.json` (JSON/SSOT) | Dokument-/Anker-Registry, Paket-Sektionen, `evidence_boundary` | kuratiert, keine Blind-Regeneration |
| `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` (JSON/SSOT) | `revision_binding` (bound_to_observed_head, requested_anchor), `dirty_now`, Zähler | Live-Bindung bei jedem Paket |
| Workboard (OpenClaw nativ) | Task-Karten/Claims mit Verifikations-Exitcodes, Receipt-IDs, offenen Blockern | `1` Writer pro Datei/Service |
| Memory (OpenClaw nativ + private Notizen) | aktive Koordinationsmemorie = natives OpenClaw Memory/Workboard; rollenspezifische Entscheidungen in privaten `MEMORY.md`/Tagesnotizen | private Notizen sind keine Projekt-SSOT |
| Markdown/AGENTS | `00-MASTER-ARCHITECTURE-PLAN.md §62.x` + `implementation_plan.md` Kap. 56 (Ist-Sicht mit OFFEN-Markierungen), `AGENTS.md` (Routing/Ports; **Doppel-Listener `18789`/`18790` beobachtet** — kanonische Zuordnung OFFEN, s. §10.4), dieses Baum-Dokument | OFFEN-Markierungen dürfen erst mit Messwert entfallen |

**Regel (Owner):** Jede `LIVE`/`BELEGT`-Aussage braucht **Wert + Zeitpunkt (UTC) + Quelle/Guest-HEAD**; ohne Messwert gilt `OFFEN`; Zeilenstände (queue/witness/assignments) sind Inventar, keine Beweise; **keine Vollständigkeitsbehauptung ohne Messwerte**.

---

*Erstellt von `shadow-indexer` für `PKG159-ARCHITECTURE-TREE` am `2026-12-27` (Europe/Berlin); anti-FP-korrigiert per `PKG159-TREE-ANTI-FP` (Kanalformate, UCB-Feedback-Kanal, generationenscharfe Trennung, Revisions-/Pfad-Drifts, 8 Detektoren, 2/5 aktive Stores, Kuzu-/Rückkopplungszweige §13, Messwert-/SSOT-Pflichten §14).*
