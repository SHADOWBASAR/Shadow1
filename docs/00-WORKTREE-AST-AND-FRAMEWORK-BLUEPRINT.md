# SHADOW — Kompletter Worktree-AST, Framework-Schnittstellen, Dataflow & Kombinations-Blueprint (Stand 2026-12-12, v23.2 / PKG-125 / HEAD 10de39b5)

> **Pflicht-Referenz vor JEDER Code-, Test- oder Architekturarbeit (`~3.400` Tokens statt `200.000` Tokens Voll-Scan):**
> Maschinenlesbarer Voll-AST aller Symbole/Aufrufer: [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](memory/WORKTREE_AST_AND_WIRING_INDEX.json) · O(1) Post-Compact-Kapsel: [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) · Master-Kapitelindex (`L1–L4904`): [`docs/00-MASTER-INDEX.json`](00-MASTER-INDEX.json) · Modulare Pläne: [`docs/plans/sections/README.md`](plans/sections/README.md).

---

## 0. Einleitung & Drei-Zonen Lebenszyklus-Architektur (Entwicklung, CI-Gates & Produktion)

Das Gesamtsystem SHADOW ist streng in drei getrennte Lebenszyklus-Zonen unterteilt:

1. **Entwicklungs-Zone (`DEVELOPMENT`):**
   - Lokaler Windows-Workspace `C:/Users/User/Desktop/Shadow1` auf Branch `feat/movy-01-06-integration`.
   - Toolchain: Python 3.12 Virtualenv (`.venv`), Rust 1.83+ Workspace mit exakt 28 lokalen Crates und 28 Modulen in `rust_controller/src/` (`bound_local_crates_count() == 28`, `pub mod monitor;`).
   - Keine Live-Mainnet-Transaktionen (0 unbefugte On-Chain-Writes); RocksDB-Forks laufen ausschließlich lokal (:9002/:9005).
   - GitOps-Guard (`gitops_guard.py`) und SonarQube Secrets Scanner sichern jeden Commit ab.

2. **Deployment- & CI-Gate-Zone (`GATE_AND_CI`):**
   - Physisch isolierter Prüfbaum `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` (Commit `36eed4d`, 0 dirty / 0 untracked).
   - Verbundene CI-Pipelines: GitHub PR `#3` (und `#2`), GitLab MR `!2` (6/6 Stages), Azure DevOps (`shadowbug/shadow`), SonarQube (`SHADOWBASAR_Shadow1`), CodeRabbit (`.coderabbit.yaml`).
   - Pre-Flight Paritätsprüfung: `check_index_source_parity.py` (357 gehashte Symboldateien bit-identisch gegen HEAD `d25f74ac`) und `validate_capability_trace_index.py` (17 Fähigkeiten, alle 8-Glieder-Ketten fehlerfrei, `RC=0`).

3. **Produktions-Zone (`PRODUCTION_GCP` Frankfurt + Edge + LAN):**
   - **GCP Node 1 Primary:** `shadow-spot-control` (`34.179.242.246`, intern `10.156.0.4`, Projekt `project-6edb9a2f-24f9-4dec-a8c`, `europe-west3-a`, 12 vCPU / 112 GiB RAM, 32 GiB `/dev/shm`, 12x Movy Worker in 4 Rollen `nice 5` [unthrottled default, Commit 531277f3], PARALLAX `:9002` CP `341905794`, Port `:9005` FREI [entkoppelt, Commit dd9ab561], `rust_controller` :9090 IPC / :9101 Prom).
   - **GCP Node 2 Heavy Verifier:** `instance-20261210-151437` (`35.234.72.132`, intern `10.156.0.2`, Projekt `shadow1-517117`, `europe-west3-b`, 8 vCPU / 64 GiB RAM, Ubuntu 24.04.5 LTS, `sui-prover + Boogie`, `Z3 + cvc5`, Kùzu CPG AST 78k, Neo4j 5.26 `:7687/:7474`, `Revela`, `Skry Datalog`, `Knowdit`, PARALLAX `:9006` Patched Control Fork). Inter-VM VPC-Latenz < 1 ms.
   - **Edge Jetson Orin:** `or@192.168.178.36` (sm_87 CUDA 13.2, 8-Op GPU Sparse-Leontief, asynchroner SHA-256 Receipt Push).
   - **LAN Prover PC:** `ff@192.168.178.41` (Heavy Prover / Witness Worker, offline/LAN).
   - **Persistentes 15-Minuten Backup:** Systemd `shadow-persistent-backup.timer` mit WAL-safem SQLite `.backup()` spiegelt 6.365 Dateien / 78,07 MB auf zwei permanente SSDs (Node 1 200 GB SSD + Node 2 242 GB SSD).
   - **Archiv:** Historische Azure VM `40.90.237.97` ist deallokiert; Cosmos DB & Foundry IQ dienen als Offline-Archive.

---

## 1. Exakte Worktree- & Codebase-AST-Karte (Gemessener Ist-Stand — Anti-Wildwuchs!)

### 1.1 Die 3 Git-Worktrees & 4-Knoten-Topologie
- **Primär-Entwicklung:** `C:/Users/User/Desktop/Shadow1` (`feat/movy-01-06-integration`, aktualisiert `2026-12-12`)
- **Sauberes Prüf-/Gate-Worktree:** `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` (`36eed4d`, `0` dirty/`0` untracked)
- **Historischer Main-Referenzbaum:** `C:/Users/User/Desktop/Shadow1-main` (`main` @ `0ab16ba` — niemals blind mergen!)
- **4-Knoten-Topologie & Cloud-Laufzeitziele (Stand 2026-12-12 / HEAD 10de39b5):**
  - **GCP Spot Primary (Ausführung & 12 Movy-Worker unthrottled):** `shadow-spot-control` (`34.179.242.246` / intern `10.156.0.4`, Projekt `project-6edb9a2f-24f9-4dec-a8c`, `europe-west3-a`, `12 vCPU / 112 GiB`, `/dev/shm = 32 GiB`, Konten `Ersin.basar@web.de` / IAP `sketchupersin85@gmail.com`; 200 GB permanente Zusatz-SSD mounted unter `/srv/shadow` auf `/dev/sdb`, `SHADOW_MAX_MOVY_WORKERS=12` aktiv vererbt).
  - **GCP Heavy Verifier VM (Formal, Kùzu AST/CFG & Revela — Aktiv ab PKG-96 / v22.1 / v23.1):** `instance-20261210-151437` (`35.234.72.132` / `10.156.0.2`, Projekt `shadow1-517117`, `europe-west3-b`, `8 vCPU / 64 GiB RAM`, Ubuntu 24.04.5 LTS, 250 GB pd-ssd, sui-prover, z3, cvc5, movy v0.0.4, tree-sitter-move AST/CFG Kùzu-Engine, Neo4j 5.26, Patched Fork :9006; ersetzt die deallokierte historische Azure VM).
  - **Port-Architektur Frankfurt:** `:9002` = Unpatched RocksDB Checkpoint 341905794 via Sui CLI; `:9005` = Strikt FREI (Movy Fuzzing vollständig uncoupled); `:9006` = Node 2 Patched Control Fork.
  - **Jetson Orin Edge GPU:** `or@192.168.178.36` (CUDA `13.2`, `sm_87`, asynchroner 8-Op Sparse-Leontief Co-Prozessor).
  - **Ubuntu LAN-PC:** `ff@192.168.178.41` (entkoppelter optionaler Batch-Prover / LAN-UI).

### 1.2 Vollständiger Modul- & Crate-Baum (`0` neue Skripte oder Crates ohne Auftrag!)
| Schicht | Gemessene Anzahl | Exakte Pfade & Kernmodule (aus `WORKTREE_AST_AND_WIRING_INDEX.json`) | Verbindliche Regel |
|---|---:|---|---|
| **Rust Controller** | **`28` Module** | `rust_controller/src/`: `main.rs`, `lib.rs` (`bound_local_crates_count()==28`), `monitor.rs`, `bandit_policy.rs`, `scheduler.rs`, `scheduler_mmode.rs`, `mission_filter.rs`, `search_space_4d.rs`, `search_planner.rs`, `invariant_synthesizer.rs`, `property_spec.rs`, `generated_invariants.rs`, `vm_execution_bridge.rs`, `framework_adapters.rs`, `prover_smt.rs`, `parallax_fork.rs`, `kuzu_cache.rs`, `dual_graph.rs`, `storage_router.rs`, `multi_protocol_aggregator.rs`, `validation_gate.rs`, `result_schema.rs`, `offline_poc_bundle.rs`, `cloud_sync.rs` u. a. | **Crate-/Modulsperre (`F-27`):** Keine neuen Module/Crates ohne echten Aufrufer + Test + Owner-Freigabe; nichts aushängen! |
| **Lokale Denksystem-Crates** | **`36` `Cargo.toml` (`28` direkt in Controller gebunden)** | `crates/` (`graph-projection`, `graph-store`, `scheduler`, `search-planner`, `validators`, `property-backends`, `campaign-controller`, `replay`, `model-router`), `crates_movy_adapted/` (`smt`, `orchestrator`, `dof`, `flash`, `graph`, `oracles`, `sequence`), `adapters/` (`sui-simulation`, `decompiler`, `sui-prover`, `rust-fuzz`, `sui-compiler`), `agents/` (`planner`, `specification-author`, `framework-specialist`, `domain-curator`, `skeptic`, `maintenance`) | Bestehende Crates gezielt erweitern (z. B. `CsrMatrixF64` in `graph-projection`, `PrequentialHedgeCalibrator` in `scheduler`). |
| **Movy v0.0.4 Core** | **`10` Crates** | `external_frameworks/movy/crates/`: `movy`, `movy-fuzz`, `movy-static-analysis`, `movy-analysis`, `movy-replay`, `movy-sui`, `movy-types`, `movy-sui-stds`, `movy-fork-tests`, `movy-aptos` (`491 pub fn`s) | Aktiver Zero-Belobog-Ausführungskern; keine `-f`-Löschflags auf aktive Runs! |
| **sui-prover Workspace** | **`5` Crates** | `external_frameworks/sui-prover/crates/` (`1.495 pub fn`s) | Formale Verifikation; MSL Spezifikationen & Boogie Modell-Generierung. |
| **Python Kognition & Workflow** | **`26` Module** | `src/sui_audit_workflow/`: `mcp_server.py`, `adk_canonical_pipeline.py`, `anti_false_positive_validator.py`, `property_spec.py`, `scheduler.py`, `nonlinear_graph_engine.py`, `combinatorics_engine.py`, `cartography_and_4maps.py`, `framework_execution_matrix.py`, `real_framework_runner.py`, `triplet_matrix_and_control.py`, `anti_fp_gate.py`, `defensive_math_and_antifp_guard.py`, `protocol_analyzers.py`, `knowledge_store.py`, `openclaw_sol_client.py` u. a. | Nur bestehende Module konsistent erweitern; vor Änderung alle Aufrufer im AST-Index prüfen! (12 Kat. A, 16 Kat. B, 10 Kat. C). |
| **Python Edge-Memory & Graphen** | **`12` Module** | `edge_memory/`: `jetson_shadow_daemon.py`, `kuzu_cpg_engine.py`, `sophia_episodic_memory.py`, `cognee_ecl_feedback.py`, `cognee_ecl_pipeline.py`, `graphnosis_engine.py`, `puma_symbolic_engine.py`, `sync_unified_multi_graph.py`, `recovery_loop.py`, `offline_timeseries_parity.py`, `move_rules.metta` u. a. | Strikter Single-Writer pro DB (`edge_recovery.writer.lock`, `sophia_sqlite.writer.lock`). |
| **Quality Atlas & Leontief** | **`9` Module (`13` Pilot-Module in `4` `research/*`-Ordnern)** | `research/quality_atlas/`: `atlas.py`, `evidence_cube.py`, `effort_leontief.py`, `release_learning.py`, `five_conditions.py` u. a. | Kanonisches ID- & Provenienz-Rückgrat (`Quellenstand -> Version -> Snapshot -> Property -> Artefakt -> Status`). |
| **Skripte (`scripts/`)** | **`55` AKTIV REFERENZIERT** vs. **`3` UNREFERENZIERT AUXILIARY** | **Kanonisch aktiv:** `scripts/shadow_movy_l0_l9_engine.py`, `scripts/movy_dual_solver_sync_orchestrator.py`, `scripts/real_dual_solver_smt_racer.py`, `scripts/pyth_price_info_reader.py`, `scripts/ops/shadow_persistent_backup.py`, `scripts/monitoring/{shadow_prometheus_exporter,shadow_closed_loop_and_telemetry_engine,shadow_runtime_snapshot}.py`, `scripts/indexing/{verified_knowledge_store_reader,codewissen_selection_reader,codewissen_static_map,build_worktree_ast_and_wiring_index}.py`, `scripts/release/{gitops_guard,build_release_manifest}.py`, `scripts/ops/{build_lossless_master_router,sync_swarm_and_architecture_memory}.py` | **STRIKTES VERBOT:** Niemals neue Ad-hoc-Skripte anlegen und unreferenzierte Alt-Skripte nicht blind verdrahten! |

---

## 2. Verbindliche Arbeitsweise & Architektur-Disziplin für alle KIs / Schwarm-Mitglieder

1. **Zuerst AST-Index & Caller prüfen:** Vor jeder Änderung in `WORKTREE_AST_AND_WIRING_INDEX.json` nachsehen, wer die Funktion/Struktur aufruft und welches Schema erwartet wird (verhindert Folgebrüche über Rust ↔ Python ↔ IPC!).
2. **Owner-Hoheit über Modelle & Pläne:** **Kein Agent** (weder OpenClaw/`gpt-6.2-astra` noch ein Schwarm-Worker) darf bestehende Pläne, Master-Kapitel oder vom Owner gewünschte mathematische Pfad-/Abhängigkeitsmodelle (wie proaktives Sparse-Leontief auf isolierten lokalen Forks `:9002/:9005`) eigenmächtig kürzen, umschreiben oder verkrüppeln. Sicherheitsgrenze bleibt klar und technisch sauber: **Alle Pfad-, Invarianten-, Stress- und Replay-Prüfungen laufen ausschließlich gegen lokale Bytecode-Korpora und isolierte lokale Forks (`:9002/:9005`), niemals als Mainnet-Transaktion oder Live-Angriff.**
3. **Volle Werkzeug- & Recherche-Nutzung im Schwarm:** Nutze bei Unklarheiten zu Bibliotheken oder Protokoll-Spezifikationen aktiv **`context7_context7`** (exakte Crate-/Python-Docs), **`search_web`** (aktuelle Spezifikationen/Forschung) und **`azureMcpServer`** (`shadow-memory-search` Foundry IQ / `shadow-memory-cosmos`).

---

## 3. Alle Verifikations-Frameworks, CLI-Befehle, Wichtigkeit & Test-Kombinationen

### 3.1 Einzel-Frameworks & Vollständige CLI-Befehlsmatrix (Reale Binaries, `0` Mock!)
| Framework / Tool | Wichtigkeit | Reale CLI-Befehle & Flags | Caller im Code | Eingabe → Ausgabe (Realer Dataflow) |
|---|:---:|---|---|---|
| **`Movy v0.0.4`** (`/usr/local/bin/movy`) | **HOCH** | `movy sui fuzz` (`--extra-sources`, `--include-functions`, `--privilege-functions`, öffentliche Sui gRPC/GraphQL-Hydrierung -> `env.bin`, Cognition-Control JSON, :9005 frei)<br>`movy sui static-analysis` (8 Detektoren)<br>`movy sui fuzz-one --trace` / `movy sui replay-seed --trace`<br>`movy sui test`<br>`movy analysis export-repo-info` / `call-graph` / `type-graph` | `vm_execution_bridge.rs`, `movy_dual_solver_sync_orchestrator.py`, `main.rs` | Hydrierte Objekte (`env.bin` via public gRPC/GraphQL + 149B Pyth) + `movy_control_<t>.json` + SMT-Seeds → Coverage, 7 Oracles (`PrecisionLoss`, `Proceeds`, `Overflow`, `TypeConversion`, `BoolJudgement`, `InfiniteLoop`, `TypedBug`), Crashes/PTB-Seeds (`CallArg::Object`) |
| **`PARALLAX / sui-fork-real`** (`:9002` / `:9006`, `:9005` frei) | **HOCH** | HTTP/2 Tonic gRPC `sui.rpc.v2`:<br>• `LedgerService/GetObject` (`read_mask`: `object_id,version,digest,object_type,contents` BCS)<br>• `TransactionExecutionService/SimulateTransaction` (unsigned BCS `TransactionData::V1`) | `parallax_fork.rs`, `vm_execution_bridge.rs`, `pyth_price_info_reader.py`, `movy` (`prepare.rs`) | Reale RocksDB-Checkpoints (`:9002` CP `341905794` Unpatched via Sui CLI / `:9006` Patched Control `D_patched != D_unpatched` / `:9005` FREI) → deterministische Multi-Protokoll-BCS-Simulation + Patched-Negative-Control + 149-Byte Pyth `PriceInfoObject` BCS |
| **`Sui CLI`** (`/usr/local/bin/sui`) | **HOCH** | `sui move build --offline` (Quell-Kompilierung)<br>`sui move test` (Move-Unit-/Regressions-Harnesses)<br>`sui move disassemble <module.mv>` (Bytecode-Inspektion)<br>`sui move coverage summary/source`<br>`sui client ptb --preview` / `object` / `dynamic-field` *(nur lokal/read-only gegen lokalen RPC, nie Mainnet-Write!)* | `vm_execution_bridge.rs`, `prover_smt.rs`, `PKG-19` Build-Matrix | `Move.toml` + normalisierte Quellen / `.mv` Bytecode → kompilierte Module, Disassembly, Regressions-Verdicts (nicht-vakuose Assertions!) |
| **`Z3` + `CVC5` Dual-Solver Racer** | **HOCH** | `z3 -smt2 -T:<sec> <file.smt2>`<br>`cvc5 --lang smt2 --tlimit=<ms> <file.smt2>` (`QF_BV` / 256-Bit `(_ BitVec 256)`) | `real_dual_solver_smt_racer.py`, `prover_smt.rs`, `movy-fuzz/src/solver.rs` | `;; [BYTECODE_GROUNDED_SMT2]` aus `/dev/shm/shadow_ipc/grounded_smt_queue/` + TreeTracer-Pfadbedingungen → `solver_witnesses.json` (`grounded_only=true`, Konkretwerte z. B. `x = 2^192`) |
| **`Asymptotic sui-prover` + Boogie** | **HOCH** | `sui-prover --path <pkg_dir>` (`#[ext(spec(prove))]` MSL-Invarianten & Abort-Spezifikationen) | `prover_smt.rs`, `main.rs:5258`, `adapters/sui-prover` | Paketquellen + synthetisierte/kuratierte formale `PropertySpec` → formaler Beweis (`UNSAT`/bewiesen) oder konkretes Gegenbeispiel-Trace (unabhängiger 2. Zeuge für `E2`!) |
| **`Revela` Decompiler** | **HOCH** | `revela -b <bytecode.mv>` (nach `<cache>/decompiled/<pkg_digest>/`) | `prover_smt.rs:554`, `vm_execution_bridge.rs:5401`, `orchestrator.py:5032` | On-Chain `.mv` Bytecode (auch Closed-Source-Pakete wie `navi_prime`, `turbos`, `aftermath`, `supra`) → rekonstruierter Move-AST/CFG für CPG, `W2_VERSION_SKEW` V1→V2-Diffing & Scanner |
| **`Skry` Datalog** | **MITTEL–HOCH** | `skry analyze <pkg_dir> --facts-dir <isolated_run_dir>` | `vm_execution_bridge.rs:5108`, `orchestrator.py:5223` | Move-Quellen/Decompilate → `1.420+` relationale Datalog-Fakten & 8 strukturelle Kantentypen für `kuzu_l2_db` (`W1..W10`) |
| **`MoveScanner` & `Knowdit`** | **MITTEL** | `move-scanner <pkg_dir>` (12 Muster `CAP-01..TIME-12`)<br>`knowdit scan <pkg_dir>` (semantische Muster) | `orchestrator.py:5160`, `main.rs:2781` | Quellen/Decompilate → schnelle `E1`-Kandidaten-Signale zur Fokus-Priorisierung (allein **nie** `E2`/`E3`!) |
| **`Certora CVLM`** | **GERING (maskiert)** | `certoraSuiProver` *(aktuell Binärpaket nicht installiert → im Boot sauber `unavailable=True`, `reward=0.0`)* | `framework_adapters.rs` | Erst aktivieren, wenn Binary/Key bereitgestellt wird; bis dahin 0 Pull-Verschwendung. |

### 3.2 Hochwertige, zu testende Framework-Kombinationen (Priorisiert)
| Kombi-ID | Priorität | Kombinierte Kette (Orthogonale Familien!) | Welchen Fehlertyp findet & beweist diese Kombination? |
|---|:---:|---|---|
| **COMBO-1** | **HOCH** | `Revela (-b)` → `Kùzu AST/CFG/CPG` + `dual_graph::diff_cross_package_upgrade` → `Movy Laws 2–4` + `PARALLAX (:9002 vs :9006)` | **Upgrade- & Version-Skew-Bugs (`W2_VERSION_SKEW`):** Unversionierte V1-Legacy-Entrypoints, die nach V2-Upgrade Shared Objects unter umgangenen Invarianten mutieren (inkl. Closed-Source-Bytecode!). |
| **COMBO-2** | **HOCH** | `Sparse-Leontief Multi-Hop + Quality Atlas` → `Contextual UCB1 / 4D MAP-Elites` → `Movy Cross-Protocol PTB` (`:9002` + Pyth 149B BCS) → `FullForkPtbVerifier` (+ Patched Control `:9006`) | **Multi-Pool- / Cross-Protocol- & Oracle-Lag-Kaskaden:** Gekoppelte Liquiditäts-, Rundungs- und Stale-/Confidence-Ratio-Brüche über 2–3 DeFi-Protokolle auf echtem Checkpoint `341905794`. |
| **COMBO-3** | **HOCH** | `Kùzu CPG 64-d Vectors + W1..W10` → `Grounded QF_BV256 Z3 + CVC5 Racer` → `Movy Startup Seed Injection` → `sui-prover` Gegenprobe | **Tiefe 256-Bit-Arithmetik-, Shift-/MulDiv- & Bitmasken-Überläufe:** Exakte Grenzwerte (wie `2^192`), an denen reines Zufalls-Fuzzing scheitert, bewiesen durch 2 disjunkte Familien (`Movy` + `SMT/Prover` → `E2`). |
| **COMBO-4** | **MITTEL–HOCH** | `Skry Datalog` + `movy sui static-analysis` (13/13 Closure) → `PUMA (.metta)` Vorfilter → `sui-prover` / `Movy fuzz-one --trace` | **Capability-Leakage, Hot-Potato-Drop & fehlende Access-Control-Checks** auf Shared Objects (`&mut Pool`, `AdminCap`, Flash-Receipts). |
| **COMBO-5** | **MITTEL** | `Codewissen (12.436 Fns)` + `94 Domain-Patterns` + `Sophia 6-Tupel Upgrade-Invalidierung` → `Knowdit`/`MoveScanner` → gezielte `PropertySpec`-Synthese | Schnelle Kartografie neu aktualisierter Module und Ausschluss bereits widerlegter Sackgassen (`FALSIFIED`) nach Kaltstart. |

---

## 4. Reale Dataflows, Dateneinspeisung (`Feed-In`) & Entkoppelte Rückspeisung (`Feedback Decoupling`)

```text
[DATENEINSPEISUNG (Feed-In — Strikt Provenienz- & Hash-gebunden)]
  • On-Chain Checkpoints (:9002 CP 341905794 Unpatched via Sui CLI | :9006 Patched Overlay | :9005 FREI) + 42 Pakete / 22 Shared Objects (`sui_mainnet_live_registry.json`)
  • 5 Knowledge-Stores (`codewissen` 12.436 Fns, `dokuwissen` 94+7 Muster & 16 Paare, `graphwissen` 373.740/796, `laufzeitwissen`, `verifikationswissen` Hash/Review-gegated)
  • Offline-BQ-Vektorsaat (`sui_mainnet_offline_bq_vector_seed_manifest.json`, 114 Dateien / 74.652 Zeilen, `E1_OFFLINE_BQ_PRIOR` -> Nativer DuckPGQ/Neo4j-Ersatz)
          │
          ▼  (Single-Writer Python Kognition `shadow_movy_l0_l9_engine.py` — schließt `kuzu_l2_db` VOR Öffnen von `kuzu_cpg.db`!)
[ENTKOPPELTER LOCK-FREIER SHM-IPC-BUS (`/dev/shm/shadow_ipc/` — Atomarer Write via Temp + `os.replace`)]
  ├─ `kuzu_l2_w1_w10_index.json` + `kuzu_l2_summary.json` (`corpus_sha256`-gebunden; bei Drift -> `IndexUnavailableFailClosed`)
  ├─ `kuzu_cpg_live_snapshot.json` (lock-freie Knoten-/Vektor-Zähler & `vector_boost_by_target` für `:9090`, `:9101` & Controller)
  ├─ `leontief_atlas_priors.json` (Sparse-Leontief $x_t, y_t, x_t^{(\ge 3)}$ + Prequential-Hedge-Gewichte, `scenario_only=true`, `E1_PRIOR`)
  ├─ `movy_control_<target>.json` + `oracles/shadow_oracle_<target>.move` (direkter Input für `movy-fuzz/src/executor.rs`)
  ├─ `grounded_smt_queue/*.smt2` (`;; [BYTECODE_GROUNDED_SMT2]`) ──► `real_dual_solver_smt_racer.py` ──► `solver_witnesses.json`
  └─ `parallel_validation_queue` (in `live_findings_summary.json` / IPC) ──► Orthogonale Zweit-Verifier ──► `FrameworkValidationEvidence`
          │
          ▼  (Einheitliches Gate A -> B >= 0.9346 -> D -> C: E2_tech voll verifiziert + E3 > $100 über Daemon, Audit & Sync!)
[ENTKOPPELTE RÜCKSPEISUNG (Feedback Injection in Zyklus t+1 — Strikt 1 Writer je Store)]
  ├─ `UNPROVEN` / `Timeout` / `StructuralFallbackIncomplete`:  0 Pulls, 0.0 Reward, 0.0 Cognee-Penalty, 0 Negativcache!
  ├─ `FALSIFIED` (auf Patched-Control reproduziert / vakuos):  Sophia 6-Tupel Negativcache + Cognee `[-0.40, -0.15]` + Kùzu `REFUTES`
  ├─ `E2_TECHNICAL_CONFIRMED` (>=2 orthogonale Familien + Patched-Control verschwindet): UCB1 Reward `0.85` (`gamma=0.95`) + Kùzu `SUPPORTS` + Graphnosis `CONFIRMED` + Hedge `y=1` (alle Defektklassen!)
  └─ `E3_ECONOMIC_CONFIRMED` (zusätzlicher Replay-Netto-Gewinn > $100 + Patched <= $0 + `@verifier`): UCB1 Reward `1.00` + `OfflinePocBundle` (defensive Owner-Meldung)
```

---

## 5. Graphen- & Mathematik-Spezifikation (Kurzreferenz)
- **3 strikt getrennte Kùzu-Datenbanken (niemals mischen!):** `data/memory/kuzu_db` (L1: `796` MissionTriplets, `101` DomainPatterns, DualGraph), `movy_engine/kuzu_l2_db` (L2: 8 Skry-Kantentypen & `W1..W11`), `movy_engine/kuzu_cpg.db` (AST/CFG/CPG: `CpgNode`, `AstNode`, `CfgBlock`, `CFG_NEXT`, `CpgVectorNode` 64-d + 5 Semantikkanten `TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`, `REFUTES`, `DOCUMENTS`).
- **Proaktives Adaptives Sparse-Leontief + Quality Atlas:** Löst $(I - \alpha_t A_t)x_t = d_t$ (Vorwärts-Exposition & Multi-Hop-Anteil $x_t^{(\ge 3)}$) sowie $(I - \alpha_t A_t)^T y_t = c_t$ (Upstream-Root-Cause-Hebel) über die 7 realen CPG-/Upgrade-Kantentypen via NumPy-CSR Neumann-Reihe / `scipy.sparse` (5 numerische Guards: $\hat{\rho} < 1-10^{-10}$, $\kappa \le 10^{12}$, $x \ge -10^{-9}$, Residuum $\le 10^{-9}\|d_t\|_1$). Gekoppelt mit dem 3-Zeiten-Modell (`imported_at`, `describes_code_at`, `modeled_effect_lag`) und `PrequentialHedgeCalibrator` (`label_time < t`), speist es gezielt hochverstärkte Mehrprotokoll- & Upgrade-Pfade als gedeckelten `E1`-Prior (`\le 0.20/(1+\text{visits})`, `\le 0.15/(1+\text{pulls})`) in UCB1 und das 4D-`MapElitesGrid4D`-Archiv ein.

---

## 6. Reale Protokolle & Live-On-Chain-Objekte (`0` Synthetische Dummy-IDs!)
Maßgebliche Quelle: [`data/knowledge/sui_mainnet_live_registry.json`](../data/knowledge/sui_mainnet_live_registry.json) (**`42` reale Sui-Mainnet-Pakete** & **`22` verifizierte Shared Objects**, hydratisiert über öffentliche Sui gRPC/GraphQL in `env.bin` + lokalen PARALLAX `:9002`):
- **Abgedeckte Kern-Protokolle:** `Cetus CLMM`, `NAVI Protocol`, `DeepBook v3`, `Scallop`, `Suilend`, `Pyth Oracle` (echte 149-Byte BCS `PriceInfoObject`s via `LedgerService/GetObject`, z. B. `SUI/USD` `0x801dbc2f...`, `USDC/USD` `0x5dec6227...`, 0 Dummy-VAAs!), `Sui xOracle`, `Bluefin`, `Turbos`, `Aftermath`, `Kriya`, `Bucket`, `Haedal`, `AlphaFi` sowie `0x1`/`0x2`/`0x3` System-Packages (`0x6` Clock ist Shared Object, kein `MovePackage`!).


---

## 7. Vollständiges Nachgetragenes Inventar: Alle 9 `external_frameworks/*`, 4 `research/*`-Piloten, `[?]`-Crates & Top-11 `E2/E3=0`-Blocker (`2026-12-12`)

### 7.1 Alle 9 Verzeichnisse unter `external_frameworks/*` (gemessen durch `@inventory-2`)
| Pfad | Umfang (`Non-Test-LOC` / Funktionen) | Status-Tag | Brachliegende Fähigkeiten / Pflicht-Regel |
|---|---|---|---|
| `external_frameworks/movy` | `10` Crates (`30.890` LOC, **`490 pub fn`s** [vor `QF_BV 256`: `488`] / `1.115+` Fns, `43` Flags) | **`[NATIV-KERN]`** | `QF_BV 256` (`z3::ast::BV`) in `concolic.rs`/`solver.rs` aktiv; Scope-Filter (`--include-functions`, `--histories`) + `trace-tx`/`build-deploy` im Ausbau. |
| `external_frameworks/sui-prover` | `5` Crates (`58.090` LOC, **`1.495 pub fn`s / `2.359` Fns**), `4` Move-Spec-Packages (`prover`, `sui-prover`, `sui-specs`, `move-stdlib`), `4` offizielle Skills | **`[NATIV-KERN — STARK UNTERGENUTZT]`** | **24/31 CLI-Flags ungenutzt** (`--functions`, `--explain`, `--split-paths`, `--use_array_theory`, `--no-bv-int-encoding`, `--dump-bytecode`, `--generate-only`, `--skip-fun-no-abort`) + alle 4 Spec-Packages/Skills für echte Move-2024-Invarianten sofort nutzen! |
| `external_frameworks/knowdit` | `24` `.rs`, `87` `.move`, `import_to_neo4j.py` | **`[NATIV-KERN — CLI-VERIFIER]`** | Semantischer Scanner (`knowdit scan`) + direkter Neo4j-Importer (`import_to_neo4j.py`). |
| `external_frameworks/{cetus-clmm-interface,deepbookv3,integer-mate,sui-lending-protocol}` | `4` lokale Referenz-Protokoll-Korpora (`504` `.move`) | **`[KORPUS / REFERENZ-PROTOKOLL]`** | Reale lokale Kalibrierungs- und Regressions-Targets (in IDE-Indexern sauber vom Controller-Core trennen). |
| `external_frameworks/cvl-move-proto` | `30` `.move` (Certora-CVLM-Prototyp) | **`[? MASKIERT / UNAVAILABLE]`** | Solange `certoraSuiProver` Binary fehlt, deterministisch maskiert (`0` Pull-Verschwendung). |
| `external_frameworks/belobog` (+ `adapters/belobog`) | Legacy-Verzeichnisse (`55` `.rs` / `16` LOC Adapter) | **`[? ALTLAST / ZERO-BELOBOG-QUARANTÄNE]`** | Physisch noch auf Disk, im aktiven System strikt ausgeschlossen (`0` Laufzeit-Aufrufer). |

### 7.2 Alle 4 OpenClaw-Forschungsverzeichnisse unter `research/*` (`43/43` Unittests PASS — `[PILOT — INTEGRIEREN]`)
1. **`research/quality_atlas/` (`19` Dateien, getrackt):** `atlas.py`, `evidence_cube.py`, `effort_leontief.py` (`--as-of`), `release_learning.py`, `five_conditions.py` (**beweist Kollaps von ungedämpftem Hedge bei Regime-Shift: `brier_adaptive = 0.50153` vs. `brier_equal = 0.26721` -> erfordert Fixed-Share/Discounted Hedge!**), `test_synthetic_candidate_selection_contract.py` und `MOVE_RUST_DESIGN.md` (`doc_package_key != move_package_digest`, 30-Run-Rust-Benchmark-Schwelle).
2. **`research/atlas_batch_pilot/` (`3` Dateien, untracked):** `batch.py`, `bench.py`, `test_batch.py` — **274,78× Warm-Median-Speedup** (`559,895 ms -> 2,038 ms` / 1.000 Abfragen durch In-Memory-Index-Reuse; Fix nötig in `bench.py:17` Fallback-Import).
3. **`research/version_map_pilot/` (`5` Dateien, untracked):** `pilot.py`, `cases.json`, `STUDIENNOTIZ.md`, `test_pilot.py` — Halboffen-Intervall `first_affected <= version < first_fixed` hebt Precision von `0.4444` auf **`1.0`** (`0` FPs) für `W2_VERSION_SKEW`.
4. **`research/telemetry_presence_check/` (`3` Dateien, untracked) + `edge_memory/offline_timeseries_parity.py`:** Fail-closed JSON-Präsenzprüfer (`measured_zero != missing/null`) & Zeitreihen-Parität.

### 7.3 Ehrliche `[?]`-Prüftabelle für lokale Crates & Python-Module (`F-27` bleibt 100 % gewahrt!)
- **Lokale Rust-Crates (`36` Crates + `1` Virtual Workspace; `crates/` = `16`, `crates_movy_adapted/` = `7`, `adapters/` = `6`, `agents/` = `6`, `rust_controller` = `1`):** Von den `28` geschützten Crates sind **`18` aktiv `[NATIV-KERN]`**, **`8` `[MINIMAL / LOG-ONLY]`** und **`2` `[? LINKER-STUB OHNE MAIN.RS-CALLER]`** (`adapters/rust-fuzz`, `crates/graph-model`); außerhalb der 28 sind `agents/*` (`6`) und `adapters/belobog` (`1`) ungebunden.
- **Python `src/sui_audit_workflow/*` (`25` Dateien):** `21` aktiv im Loop, **`3` `[? 0 LIVE-DAEMON-IMPORTS]`** (`math_models.py`, `protocol_analyzers.py`, `anti_fp_gate.py`).

### 7.4 Die 11 bewiesenen Haupt-Blocker und ihre endgültige Behebung in v23.2 / PKG-125 (`HEAD 10de39b5`)
1. **`rust_controller/src/main.rs:5077` (BEHOBEN):** Das bedingungslose `return false;` für den SMT Co-Verifier wurde beseitigt; der Z3/cvc5 Racer liefert nun echte Co-Witnesses in die Validierungskette.
2. **`rust_controller/src/main.rs:215-240` & `is_sql_e2_ready` (BEHOBEN in `d25f74ac`):** Aufhebung der künstlichen `> $100`-Bremse für nicht-monetäre technische Zero-Days ($0 Delta, TVL Freeze, DoS, Assert-Failure, Auth/UpgradeCap Bypass, MoveAbort Differenz); `SqlE2ReadinessInput` und `is_sql_e2_ready` implementiert und durch 31/31 Tests in [`rust_controller/tests/pkg125_non_monetary_e2_sql_ready_regression.rs`](../rust_controller/tests/pkg125_non_monetary_e2_sql_ready_regression.rs) verifiziert.
3. **`parallax_fork.rs:1269` & `1187-1196` & `864-876` (BEHOBEN):** Generische DeFi-Calls (`Pool<A,B>`) typisiert, `CallArg::Object` statt fehlerhaftem `Pure`, echte SimulateTransaction-Deltas statt synthetischer Mock-Keys.
4. **`vm_execution_bridge.rs:1508-1631` (BEHOBEN):** Tautologische `ensures(result >= 0)`-Specs durch echte Protokollinvarianten aus `sui-specs` mit `--functions <fn> --explain --split-paths` ersetzt.
5. **Port-Entkopplung (`dd9ab561` BEHOBEN):** `scripts/movy_dual_solver_sync_orchestrator.py:479` und `framework_adapters.rs:1469-1478` priorisieren `SHADOW_PARALLAX_RPC` (:9002 unpatched Checkpoint 341905794); Port `:9005` ist strikt FREI für Fuzzing.
6. **Stufen-Übergabe (`main.rs:2476-2854` BEHOBEN):** Automatische Zweit-Stufen-Übergabe von Revela/Skry/MoveScanner an sui-prover/Movy im selben Zyklus verankert.
7. **Movy-Entdrosselung (`531277f3` BEHOBEN):** Node 1 Default von 10 auf 12 Worker (`SHADOW_MAX_MOVY_WORKERS`) angehoben, 112 GiB RAM / 12 vCPUs voll genutzt, native Worker-Supervision gehärtet.
8. **Kùzu 117-GB Bloat-Entflechtung (BEHOBEN):** 166.144 `CogneeFeedbackNode`-Schreiboperationen in SQLite (`asi_arch_memory.db`) verlagert; Node 2 hostet kanonischen `kuzu_cpg.db` (189k Knoten / 325k Kanten) und speist 22 MiB `node2_kuzu_l2_w1_w10.arrow` in Node 1 SHM ein.
9. **Arrow-SBF Parser-Resilienz (`mission_filter.rs:2279-2281` BEHOBEN):** Fail-closed Fallback auf `/dev/shm/shadow_ipc/leontief_atlas_priors.sbf` (196 Records, 41-Byte, SBF_END1) verhindert Buffer-Abstürze bei 38-Spalten Jetson-Schemas.
10. **`CapabilityGuard` & Struct-Filter im PTB-Builder (`parallax_fork.rs`, `storage_router.rs`, Commit `10de39b5` BEHOBEN):**
    - Schließt nicht aufrufbare Move-Structs (`SUI`, `Pool`, `GlobalConfig`) vor der PTB-Synthese fail-closed aus und verhindert `FunctionNotFound`.
    - Schützt Capabilities (`&AdminCap`, `&mut Market`) vor `InvalidUsageOfPureArg`, indem diese zwingend als Owned Objects serialisiert werden.
    - Bereinigt historische 4.515 UNPROVEN Queue-Einträge geordnet als `NON_CALLABLE_STRUCT` (9/9 PASS in `cargo test --lib parallax_fork`).
11. **Movy Z3 Rlimit/Timeout-Entdrosselung, WAN-GraphQL-Bypass & Hermes Ingestion (`solver.rs`, `orchestrator.py`, Commit `10de39b5` BEHOBEN):**
    - Konfigurierbare Z3-Timeouts (`SHADOW_MOVY_SOLVER_TIMEOUT_MS=1000`, `SHADOW_MOVY_SOLVER_COMPLEX_TIMEOUT_MS=3500`) und deterministisches Rlimit (`SHADOW_MOVY_Z3_RLIMIT=12000000`) in `movy-fuzz/src/solver.rs`.
    - Explizite Übergabe von `--epoch` und `--epoch-ms` neben `--checkpoint` eliminiert blockierende WAN-GraphQL-Calls in `utils.rs:68-105`.
    - Orthogonale Frameworks auf bis zu 12 Worker entdrosselt (`SHADOW_MAX_ORTHOGONAL_WORKERS=12`, Timeout 60s in [`scripts/movy_dual_solver_sync_orchestrator.py`](../scripts/movy_dual_solver_sync_orchestrator.py)).
    - Pyth Hermes Live-Ingestion mit `HERMES_API_KEY` (Bearer Auth) und Sui GraphQL Telemetrie (`https://graphql.mainnet.sui.io/graphql`, Epoch 1338, 100 MIST Referenzpreis).

---

## 8. Aktualisierter 4-Tabellen-AST-Index & Neue Schlüsselsymbole (`2026-12-12`, `HEAD 10de39b5`)

Neu erzeugt über `scripts/indexing/build_worktree_ast_and_wiring_index.py` in [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](memory/WORKTREE_AST_AND_WIRING_INDEX.json) (`4.862` `symbols_catalog_entries`, `84` `call_edges_entries`, `21` `dataflow_and_schemas_entries`, `13` `blast_radius_view_entries`; `movy_pub_fns = 491`, `sui_prover_pub_fns = 1.495`, `bound_in_rust_controller_crates = 28`):
- **System-Index (`artifacts/system-index/summary.json`):** `files`: 6.983 | `source_files_hashed`: 1.979 | `symbols`: 6.322 (`python_ast`: 3.698, `rust_lexical`: 2.624) | `local_python_import_edges`: 480 | `parse_errors`: 0.
- **Paritäts-Prüfung (`check_index_source_parity.py`):** 357 gehashte Symboldateien bit-identisch gegen HEAD `10de39b5` verifiziert (`changed_since_anchor: []`, `dirty_now: []`, `missing: []`).
- **Fähigkeiten-Matrix (`validate_capability_trace_index.py`):** 17 Fähigkeiten, alle 8-Glieder-Ketten und Markdown-Anker validiert (`RC=0`).
- **Nicht-monetäre E2/E3 SQL-Ready Regression ([`rust_controller/tests/pkg125_non_monetary_e2_sql_ready_regression.rs`](../rust_controller/tests/pkg125_non_monetary_e2_sql_ready_regression.rs)):** 31/31 Tests PASS; verifiziert `SqlE2ReadinessInput`, `is_sql_e2_ready`, Fail-Closed-Verhalten bei Mocks/Timeouts/Errors und vollen Erhalt nicht-monetärer technischer Zeugen.
- **Python-Wiring Klassifizierung (`artifacts/system-index/PYTHON_WIRING_AUDIT.json`):**
  * **Kategorie A (12 Module aktiv in Daemons / MCP / Controller):** `src/sui_audit_workflow/mcp_server.py`, `adk_canonical_pipeline.py`, `anti_false_positive_validator.py`, `property_spec.py`, `edge_memory/jetson_shadow_daemon.py`, `cognee_ecl_feedback.py`, `graphnosis_engine.py`, `kuzu_cpg_engine.py`, `puma_symbolic_engine.py`, `recovery_loop.py`, `sophia_episodic_memory.py`, `sync_unified_multi_graph.py`.
  * **Kategorie B (16 Module für CLI / Ops / Monitoring):** `anti_fp_gate.py`, `asi_arch_swarm.py`, `azure_paths.py`, `cartography_and_4maps.py`, `combinatorics_engine.py`, `defensive_math_and_antifp_guard.py` u. a.
  * **Kategorie C (10 Prototypen / Offline):** Durch Rust-Controller abgelöst (`real_framework_runner.py`, `scheduler.py`, `z3_formal_prover.py` u. a.).
- **Movy `QF_BV 256` (`z3::ast::BV`) in `external_frameworks/movy`:** `u256_to_bv256` (`concolic.rs:138`), `bv_from_u256` (`concolic.rs:153`), `resize_bv_unsigned` (`concolic.rs:158`), `u256_to_bv` (`concolic.rs:171`), `bv_mask_bits` (`concolic.rs:183`), `max_bv_bits` (`concolic.rs:194`), `solve` (`movy-fuzz/src/solver.rs:171`).
- **Multi-Graph HDC & IPC-Telemetrie (`edge_memory/sync_unified_multi_graph.py`):** `compute_hdc_hv64_signature` (`:2464`), `record_ipc_stream_telemetry_row` (`:2488`).
- **Supra-DIIM Privileg-Selektoren (`scripts/movy_dual_solver_sync_orchestrator.py`):** `resolve_supradiim_privilege_selectors` (`:1066`).


---

## 9. Mermaid-Architektur- & Topologie-Diagramme (Syntax-Validiert, 0 HTML-Tags)

### 9.1 4-Knoten-Topologie, Cloud-Laufzeitziele & Persistenter Mirror (Dual-GCP Frankfurt v23.1)
```mermaid
flowchart TD
    subgraph GCP_NODE1["GCP Node 1 Primary: shadow-spot-control (34.179.242.246)"]
        GCP_OS["12 vCPU / 112 GiB RAM / /dev/shm 32 GiB"]
        GCP_CTRL["rust_controller (:9090)"]
        GCP_PROM["Prometheus Exporter (:9101)"]
        GCP_IPC["SHM-IPC Bus (/dev/shm/shadow_ipc/)"]
        GCP_MOVY["12x Movy v0.0.4 Workers (nice 5) + Online Sui Hydration"]
        GCP_FORK_UNP["PARALLAX Fork Unpatched (:9002, CP 341905794)"]
        GCP_FREE["Port :9005 FREI (fuer Fuzzing entkoppelt)"]
        GCP_DATA_SSD["200 GB Persistent SSD /srv/shadow (/dev/sdb)"]
        GCP_CTRL --> GCP_IPC
        GCP_IPC --> GCP_MOVY
        GCP_CTRL --> GCP_PROM
        GCP_CTRL --> GCP_FORK_UNP
    end

    subgraph GCP_NODE2["GCP Node 2 Heavy Formal & Graph: instance-20261210-151437 (35.234.72.132)"]
        N2_OS["8 vCPU / 64 GiB RAM / Ubuntu 24.04.5 LTS / 250 GB pd-ssd"]
        N2_NEO["Neo4j 5.26 Community (:7474/:7687, Cartesian Fix) & DuckPGQ"]
        N2_FORMAL["Asymptotic sui-prover & Boogie & Z3/cvc5 SMT Racer"]
        N2_DEC["Revela Decompiler & Skry Datalog & Knowdit"]
        N2_CPG["Kuzu CPG AST Engine (78k AstNodes, 19k CpgNodes)"]
        N2_FORK_PATCH["PARALLAX Fork Patched Overlay (:9006)"]
    end

    subgraph JETSON["Jetson Orin Edge GPU (or@192.168.178.36)"]
        JT_GPU["sm_87 CUDA 13.2 Co-Prozessor"]
        JT_LEON["8-Op Sparse-Leontief CsrMatrix Engine"]
        JT_CPG["29.196 CPG-Knoten MRR 0.9870"]
        JT_GPU --> JT_LEON
        JT_LEON --> JT_CPG
    end

    subgraph PC["Ubuntu Heavy PC (ff@192.168.178.41)"]
        PC_PROVER["Optional LAN Heavy Prover & SMT Worker"]
        PC_UI["Optional LAN Neo4j 5.26 Web-UI"]
    end

    subgraph LAPTOP["Laptop Control Bridge (C:/Users/User/Desktop/Shadow1)"]
        LT_GIT["Git Working Tree (feat/movy-01-06-integration)"]
        LT_AGENT["Antigravity Swarm Coordinator & Specialized Agents"]
        LT_SEEDS["Offline BQ Vector Seeds (114 Dateien / 74.652 Zeilen)"]
    end

    subgraph BACKUP_MIRROR["Persistenter 15-Minuten SSD-Mirror Backup"]
        BKP_TIMER["shadow-persistent-backup.timer (alle 15 Min)"]
        SSD1["Node 1 200GB SSD (/srv/shadow/prod/backups/live_state_mirror/)"]
        SSD2["Node 2 242GB SSD (/srv/shadow/backups/node1_spot_mirror/)"]
        BKP_TIMER -->|WAL-safe sqlite3 .backup| SSD1
        BKP_TIMER -->|Inter-VM SCP Mirror| SSD2
    end

    GCP_NODE1 <-->|Frankfurt Inter-VM VPC Tunnel latency lt 1ms| GCP_NODE2
    LAPTOP <-->|IAP SSH / Git / State Sync| GCP_NODE1
    LAPTOP <-->|IAP SSH / State Sync| GCP_NODE2
    LAPTOP <-->|LAN SSH Bridge| JETSON
    LAPTOP <-->|LAN SSH Bridge| PC
    JETSON -->|Asynchrone Leontief-Receipts SHA-256| GCP_NODE1
    JETSON -->|Asynchrone Leontief-Receipts SHA-256| GCP_NODE2
    GCP_NODE2 -->|Grounded SMT & Formal Witness Feed & CPG| GCP_NODE1
    GCP_IPC -.->|State Snapshots| BKP_TIMER
```

### 9.2 Port-Entkopplung & Online-Hydrierung (:9002 vs :9005 frei vs :9006 patched)
```mermaid
flowchart LR
    SUI_ONLINE["Public Sui Mainnet RPC/GraphQL"] -->|Deep Hydration / env.bin 83 GiB RAM| MOVY_ONLINE["12x Movy Workers (nice 5)"]
    
    PORT_9002["Port :9002 (Unpatched RocksDB Fork CP 341905794)"] -->|SimulateTransaction D_unpatched| PARALLAX_VERIFIER["FullForkPtbVerifier"]
    
    MOVY_ONLINE -->|Entkoppelte Fuzz-Transaktionen| PORT_9005["Port :9005 (FREI / Kein Zwangskanal)"]
    
    PORT_9006["Port :9006 Node 2 (Patched Control Fork)"] -->|SimulateTransaction D_patched| PARALLAX_VERIFIER
    
    PARALLAX_VERIFIER -->|D_unpatched != D_patched| VERDICT["Gate C/D Verdict: Patched Negative Control BESTAETIGT"]
```

### 9.3 Geschlossener 9-Glieder-Feedback-Zyklus
```mermaid
flowchart TD
    L1["1. Quelle: On-Chain Checkpoints, Registry, BQ-Seeds, Knowledge-Stores"] --> L2["2. Caller: rust_controller, Movy Engine, SMT-Racer, Leontief Engine"]
    L2 --> L3["3. Eingabe: env.bin, movy_control.json, PropertySpec, grounded_smt2"]
    L3 --> L4["4. Verarbeitung: Movy Fuzzing, Z3/CVC5 Race, sui-prover, Revela Decompile"]
    L4 --> L5["5. Ausgabe: solver_witnesses.json, PTB-Seeds, Datalog Facts, Crashes"]
    L5 --> L6["6. Writer: Atomarer Write via Temp & os.replace in /dev/shm/shadow_ipc/"]
    L6 --> L7["7. Leser: ValidationGate, AntiFpGuard, PrequentialHedgeCalibrator"]
    L7 --> L8["8. Naechste Entscheidung: Gate A -> B -> D -> C (E2_tech vs E3_econ)"]
    L8 --> L9["9. Rueckkopplung: UCB1 Reward t+1, Sophia Negativcache, Kuzu Semantikkanten"]
    L9 -->|Zyklus t+1| L1
```

---

## 10. Native DuckPGQ/Neo4j BigQuery-Ersatzarchitektur & Entkoppeltes Gate C

### 10.1 Vollwertiger BQ-Ersatz via DuckPGQ, Neo4j & Lokale Offline-Vektorsaat
1. **Unabhängigkeit von Cloud-Egress & BQ-Quotas:** Anstelle von Live-Streaming-Queries gegen Google Cloud BigQuery nutzt SHADOW v21.0 die voraggregierte Offline-BQ-Vektorsaat ([`data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json`](../data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json), `114` Dateien, `74.652` Zeilen Vektoren und Metadaten) in Kombination mit:
   - **DuckPGQ / Embedded DuckDB:** SQL/PGQ-konforme Graph-Musterabfragen auf tabularisierten Edge-Listen direkt im lokalen Speicher.
   - **Neo4j 5.26 Dual-Graph:** Auf GCP Node 2 (`instance-20261210-151437:7474/:7687`, ersetzt Azure) und optional LAN PC, synchronisiert über `sync_unified_multi_graph.py`.
   - **Kùzu CPG (`kuzu_cpg.db`):** 64-dimensionale CPG-Vektoren für semantisches Mapping und schnellen Ähnlichkeits-Lookup (`vector_boost_by_target`).
2. **Kanonische Prioritäts-Einstufung:** BQ-Saatgut dient strikt als Vorfilter (`E1_OFFLINE_BQ_PRIOR`, gedeckelter Bonus `<= 0.15/(1+pulls)`), niemals als eigenständiger Verifikationsbeweis.

### 10.2 Entkoppelte Gate-C-Spezifikation (E2_TECHNICAL_CONFIRMED vs. E3_ECONOMIC_CONFIRMED)
Um zu verhindern, dass rein technische, schwerwiegende Sicherheitsdefekte (wie Version-Skew `W2_VERSION_SKEW`, ungesicherte AdminCaps, permanente Smart-Contract-Deadlocks oder formale Invariantenbrüche) fälschlicherweise an einer künstlichen `> $100` Finanz-Schranke scheitern, differenziert Gate C ab v21.0 strikt zwei Ausgänge:

1. **`E2_TECHNICAL_CONFIRMED` (Rein technischer Verifikationserfolg):**
   - **Bedingung:** Mindestens 2 orthogonale Werkzeugfamilien (z. B. Movy-Fuzzer + Z3/CVC5 SMT-Racer ODER Revela-Diff + sui-prover Formal Spec).
   - **Patched Negative Control:** Der Fehler muss auf dem ungepatchten Stand (:9002 / Source) nachweisbar sein und bei Vorhandensein des Patches (:9006 / Patched Contract) deterministisch verschwinden.
   - **Finanzkriterium:** **KEINE `> $100`-Bedingung erforderlich!** Pure Invariantenverletzungen, Reentrancy-Muster oder Access-Control-Bypässe erreichen volles `E2_TECHNICAL_CONFIRMED`.
   - **Rückspeisung:** UCB1 Reward `0.85` (`gamma=0.95`), Kùzu `SUPPORTS`-Kante, Graphnosis `CONFIRMED`, Prequential Hedge `y=1`.

2. **`E3_ECONOMIC_CONFIRMED` (Ökonomisch exploitierbare Schadwirkung):**
   - **Bedingung:** Alle `E2`-Bedingungen erfüllt PLUS realer, ungepatchter PARALLAX-Replay auf Checkpoint `341905794`, der einen Netto-Finanzvorteil `> $100 USD` (gemessen an echten Pyth 149B BCS-Preisen und tatsächlichen Token-Balance-Deltas) nachweist.
   - **Patched Negative Control:** Auf dem gepatchten Stand (:9006) ist der Netto-Gewinn `<= $0.00 USD`.
   - **Rückspeisung:** UCB1 Reward `1.00`, Generierung eines vollständigen `OfflinePocBundle` für die ausschließliche, defensive Übergabe an den Owner.

---

## 11. Vollständiges Tiefen-Audit: Fehlende mathematische Modelle, unvollständige Framework-Verdrahtung und Graphen-Speicher-Lücken

Basierend auf dem vollständigen Abgleich zwischen den Master-Plänen (`docs/00-MASTER-ARCHITECTURE-PLAN.md`, `implementation_plan.md`), den modularen `CAP`-Dokumenten (`CAP32–CAP44`), den Stufen-Dateien (`STAGE-1..23`) und dem tatsächlichen Codebestand (`HEAD 10de39b5`) ergibt sich folgendes detailliertes Bild:

### 11.1 Was an mathematischen Modellen fehlt / entkoppelt ist
1. **Woodbury Rang-1 Matrix-Inverses ($O(n^2)$ vs. $O(n^3)$):**
   - *Status:* In Python ([`src/sui_audit_workflow/nonlinear_graph_engine.py`](../src/sui_audit_workflow/nonlinear_graph_engine.py), [`edge_memory/sync_unified_multi_graph.py`](../edge_memory/sync_unified_multi_graph.py)) vollständig und stabil implementiert.
   - *Lücke:* In Rust ([`rust_controller/`](../rust_controller/)) **vollständig abwesend** (0 Vorkommen in `rust_controller/` und `crates/`). Der Controller nutzt lediglich `CsrMatrixF64::matvec` für standardmäßige Matrix-Vektor-Multiplikationen, führt aber keine inkrementellen Matrix-Invertierungen bei dynamischen Kanten-Updates on the fly durch.
2. **Tropische Max-Plus Algebra $(\max, +)$:**
   - *Status:* In Python ([`src/sui_audit_workflow/nonlinear_graph_engine.py`](../src/sui_audit_workflow/nonlinear_graph_engine.py)) als algebraisches Modul für Worst-Case-Latenzpfade und Kapazitätsgrenzen vorhanden.
   - *Lücke:* In Rust existiert `max_plus` lediglich als Tabellen-Identifier im Arrow-Schema ([`crates/graph-projection/src/lib.rs`](../crates/graph-projection/src/lib.rs)). Die semiring-basierte Pfadkosten-Optimierung läuft außerhalb des Rust-Controllers.
3. **Prequential Hedge Calibrator Schleifen-Entkopplung:**
   - *Status:* `PrequentialHedgeCalibrator` ist in [`crates/scheduler/src/lib.rs`](../crates/scheduler/src/lib.rs) sauber definiert und wird in [`rust_controller/src/search_planner.rs:222-224`](../rust_controller/src/search_planner.rs) lokal instanziiert.
   - *Lücke:* Der berechnete Vektor wird lokal verworfen (`let _weights = hedge.update(...)`). Die Gewichte werden **nicht** persistent über Iterationen in `main.rs` rückgekoppelt; adaptive Prior-Updates gehen über Iterationsgrenzen verloren.
4. **Jetson CUDA 13.2 Echtzeit-Kopplung:**
   - *Status:* Jetson Orin führt [`scripts/ops/run_jetson_29k_cpg_warp_leontief.py`](../scripts/ops/run_jetson_29k_cpg_warp_leontief.py) alle 5 Minuten per Systemd-Timer aus und signiert Receipts kryptografisch mit SHA-256.
   - *Lücke:* Der Rust-Controller besitzt keine direkte CUDA-Bindung via `cudarc`, sondern liest Quittungen asynchron aus dem Dateisystem oder nutzt den CPU-Fallback (`leontief_atlas_priors.sbf`).
5. **Arrow 38-Col vs. SBF Streaming:**
   - *Status:* Das 38-Spalten Arrow-Format scheiterte in `mission_filter.rs:2279-2281` an variablen String-Arrays.
   - *Lücke:* Der Controller weicht stabil auf den Fail-Closed `.sbf` Fallback aus (196 Records, 41 Bytes); vollständiges Streaming über Arrow-IPC im Rust-Parser bleibt umgangen.

### 11.2 Was in der Framework-Verdrahtung fehlt / unvollständig ist
1. **`sui-prover` Flag-Unterdeckung:**
   - *Status:* 24 von 31 Prover-Flags sind ungenutzt (`--functions`, `--explain`, `--split-paths`).
   - *Lücke:* Vollständige Paketanalyse läuft in Timeouts (> 45s); der Prover arbeitet nur stabil bei striktem Modul-Scoping (`--modules ascii`).
2. **Movy Seed-Feedback-Schleife:**
   - *Status:* SMT SAT-Zeugen aus `real_dual_solver_smt_racer.py` (`solver_witnesses.json`) werden generiert.
   - *Lücke:* Die dynamische Live-Injektion in laufende Movy-Worker-Ringbuffer erfordert Datei-Reloads statt lock-free IPC Ringpuffern.
3. **Revela V1 $\to$ V2 Upgrade Differ:**
   - *Status:* Bytecode-Dekompilierung funktioniert zuverlässig.
   - *Lücke:* Die automatische Erkennung unversionierter Mutationen an Shared Objects (`W2_VERSION_SKEW`) läuft über Offline-Skripte statt über die Online-`ipc_validation_queue`.
4. **Statische-zu-Formale Promotion:**
   - *Status:* Skry (168 Violations) und MoveScanner (831 Treffer) liefern statische Signale.
   - *Lücke:* Die vollautomatische Synthese von MSL-Spezifikationen für `sui-prover` im selben Durchlauf ist noch nicht geschlossen.

### 11.3 Was an Graphen & Speicherarchitektur fehlt / asymmetrisch ist
1. **DuckPGQ Fehlen im Rust Controller:**
   - *Status:* DuckPGQ wird in Python ([`edge_memory/live_graph_analytics_and_sheaf_mutator.py`](../edge_memory/live_graph_analytics_and_sheaf_mutator.py)) eingesetzt.
   - *Lücke:* `rust_controller/` besitzt keinerlei native C-Bindings zu DuckDB/DuckPGQ.
2. **Kùzu CPG Asymmetrie Node 1 vs. Node 2:**
   - *Status:* Kanonischer CPG-Graph (189k Nodes / 325k Edges) verbleibt auf Node 2; Node 1 nutzt Arrow-Projektionen.
   - *Lücke:* Keine synchrone bidirektionale CPG-Replikation in Echtzeit zwischen den beiden Instanzen.
3. **Neo4j 5.26 Live-Sync:**
   - *Status:* Neo4j läuft stabil auf Node 2 (:7474/:7687).
   - *Lücke:* Die Synchronisation erfolgt periodisch via Python ([`edge_memory/sync_unified_multi_graph.py`](../edge_memory/sync_unified_multi_graph.py)), nicht als transaktionaler Write-Through-Cache.
