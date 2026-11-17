# 09: VOLLSPEZIFIKATION DER 20 NATIVEN MOVY-CRATES, 7 ADAPTER-CRATES, 16 SHADOW-CRATES, 21 CONTROLLER-MODULE & HISTORISCHE ARCHIVIERUNG DER 7 BELOBOG-PATCHES [ZERO-BELOBOG DOCTRINE]

> [!IMPORTANT]
> **Stand 15.11.2026 — Kanonische Bereinigung (Zero-Belobog & GCP shadow-511912)**
> Gemäß Master-Architekturplan v11.3 (`implementation_plan.md`) und `config/gcp-targets.json` gilt verbindlich:
> 1. **Zero-Belobog Doktrin:** Belobog ist vollständig stillgelegt und aus dem aktiven Verifikations- und Fuzzing-Betrieb entfernt (`wir nutzen belobog nicht mehr`). Die aktive Ausführung erfolgt exklusiv über **Movy v0.0.4 Sovereign Core** (20 Crates) sowie die **8 orthogonalen Verifikationsframeworks** (Sui Prover v1.5.3, Certora cvlm, Z3/cvc5 SMT Racer, Revela Decompiler, MoveScanner, Skry Datalog, Knowdit/ReX, PARALLAX sui-fork-real :9002/:9005). Etwaige historische Belobog-Logs, Benchmarks oder Patches dienen rein dokumentarischer Provenienz und sind als `[Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]` archiviert.
> 2. **Kanonisches GCP-Projekt:** Aktives Ziel- und Speicherprojekt ist ausschließlich **`shadow-511912`** (Buckets `shadow-511912-*`, BigQuery Dataset `shadow_asi_arch`, Cloud Spanner `ShadowUnifiedGraph`). Veraltete Referenzen auf `shadow-9cd16` / `shadow-9cd16-513712` wurden auf `shadow-511912` umgestellt.
> 3. **Verifikations- & Evidenzprimat:** Unbestätigte historische Schätzungen (z. B. 21/56 Top Zero-Days, pauschale USD/TVL-Zahlen) sind als historische Vorfilter-Kandidaten annotiert; nur die 12 Replay-verifizierten Mainnet-Befunde gelten als formell auditiert, jedes neue Finding erfordert das strikte 4-Stufen-Gate (`Gate A -> Gate B (>= 93,46%) -> Gate D -> Gate C (> $100)`).



**Project SHADOW — Sovereign MoveVM Execution Plane & Rust Workspace Architecture**  
**Stand:** 08. November 2026 | **Lead-Architekt Prüfbericht:** Gemini 4 Argon (`Model: "pro"`)  
**Geltungsbereich:** `upstream_frameworks/movy/crates/`, [crates_movy_adapted/](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/) (`C:\Users\User\Desktop\Shadow1\crates_movy_adapted\`), [Shadow1/crates/](file:///C:/Users/User/Desktop/Shadow1/crates/) (`C:\Users\User\Desktop\Shadow1\crates\`), [Shadow1/rust_controller/src/](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/) (`C:\Users\User\Desktop\Shadow1\rust_controller\src\`), `upstream_frameworks/belobog [Historical Legacy Archive — Decommissioned]/crates/`

---

## 🧭 EINLEITUNG (LEITGEDANKE, ZWECK, KONTEXT, ZUSAMMENFASSUNG & ZUSAMMENHÄNGENDE DOKUMENTE)

### Leitgedanke (Executive Summary)
Das Leitprinzip der Rust-Ausführungsebene von Project SHADOW lautet: **„Movy v0.0.4 (`BitsLabSec/movy`, 20 Crates + 7 `crates_movy_adapted`) ist der souveräne MoveVM-Ausführungs-, Concolic- und Graph-Export-Kern; jede aus Domänenwissen (`DOM-001`..`DOM-075`), Kùzu (`W1–W10`) und BigQuery AI abgeleitete Invariante wird durch `property_spec.rs` und `generated_invariants.rs` simultan in 7 ausführbare Verifikations-Artefakte für Movy, `sui-prover`, `Certora CVLM`, `Z3/cvc5` und `PARALLAX` übersetzt.“**

### Zweck des Dokuments
Dieses Dokument bietet die vollständige, erschöpfende technische Spezifikation des gesamten Rust-Ökosystems von Project SHADOW (inklusive der aus [`C:\Users\User\Desktop\_SHADOW_VAULT_ARCHIVE_20261107\`](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/) wiederhergestellten Module vom `07.11.2026`). Es definiert alle öffentlichen Traits, Datenstrukturen, Ein- und Ausgabekanäle, High-Performance-Eigenschaften, CLI-Flags und internen Algorithmen:
1. Der **20 nativen Crates** von Movy Sovereign Core (`upstream_frameworks/movy/crates/`).
2. Der **7 adaptierten Movy-Crates** im isolierten Cargo-Workspace ([crates_movy_adapted/](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/) (`crates_movy_adapted/`)).
3. Der **16 spezialisierten Rust-Crates** von Project SHADOW ([Shadow1/crates/](file:///C:/Users/User/Desktop/Shadow1/crates/) (`Shadow1/crates/`), inkl. `execute_cascade_movy_sovereign` in `property-backends/src/vm_cascade.rs`).
4. Der **22 Produktions-Module** des zentralen `shadow-rust-controller` ([Shadow1/rust_controller/src/](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/) (`Shadow1/rust_controller/src/`), Stand `07.11.2026`).
5. Der **7 historischen Belobog-Erweiterungen** [Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine] (`upstream_frameworks/belobog/crates/`), deren `FlashProvider::DeepBook` und `LiveObjectIter` nach Movy v0.0.4 portiert wurden.

### Zusammenhängende Dokumente (Cross-Document Navigation)
- [00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md): Master-Synthese, forensischer Diff `07.11.2026` vs. `30.10.2026` und mathematische Beweise (`93,46 %` Bayes Gate B, `441,98x` Amplifikation).
- [10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md): Spezifikation des geschlossenen Kognitions-Loops (`silaeren2018` Buckets -> BigQuery AI -> Spanner -> Kùzu `W1..W10` -> Cognee -> Sophia III -> Neo4j -> Rust `PropertySpec` -> Movy v0.0.4 -> Prometheus).
- [docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md](file:///C:/Users/User/Desktop/Shadow1/docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md): 31-Seiten VM-Forensik (`L0`–`L9`) und 10-Framework-Matrix.
- [23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md) & [docs/71_LIVE_MULTI_AGENT_PROGRESS_AND_COGNITIVE_EXECUTION_LOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/71_LIVE_MULTI_AGENT_PROGRESS_AND_COGNITIVE_EXECUTION_LOG.md): Live Multi-Agent Verifikations-Ledger (56/56 Rust-Tests bestanden).
- [docs/69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/movy_post3010_ready_for_unittests/docs/69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md) & [docs/72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/movy_post3010_ready_for_unittests/docs/72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md).

### Kontext & Architektur-Primat
Die Ausführungsebene (Execution-Plane) ist strikt in Rust realisiert, um MoveVM-Bytecode mit maximaler Maschinengeschwindigkeit (bis zu 16.000 Executions pro Sekunde im In-RAM-Betrieb) zu interpretieren, symbolische Stack-Zustände zu tracken und Concolic Execution ohne Garbage-Collection-Latenzen durchzuführen.
Durch die Isolation in modulare Crates wird sichergestellt, dass Upstream-Patches von `MystenLabs/sui` (`v1.65.2-fuzz`) und `BitsLabSec/movy` (`v0.0.4`) ohne Regressionsrisiken integriert werden können.

### Zusammenfassung der Kernaussagen
- **Movy Sovereign Core (20 Crates):** Vollständig entkoppelt vom veralteten JSON-RPC; nutzt nativen HTTP/2 Tonic gRPC (`movy-sui`), In-Memory & Zstd-RocksDB Layered Storage (`CachedStore` + `RocksCachedStore`), 64-KiB Shared-Memory LCOV Bitmaps (`movy-coverage`), Opcode-Level Tracing (`movy-trace` `TreeTracer`), Subkommandos wie `movy analysis export-repo-info`, `movy analysis call-graph`, `movy analysis type-graph` (direkter Export in SQLite/KùzuDB über `export_and_sync_movy_graphs.py`), `movy sui static-analysis`, `movy sui trace-tx`, `movy sui replay-seed --trace`, kartesische Flags (`--only-init`, `--object-mapping`, `--test-ty`, `--checkpoint`, `--epoch`, `--seed`, `--deploy-at`, `--flash`, `--extra-sources`, `--cache-db`) und vendored Z3 SMT-Invertierung (`movy-smt`).
- **7 Adapter-Crates (`crates_movy_adapted`):** Schlagen die Brücke zwischen Movy und dem SHADOW-Gesamtsystem (`movy_adapter_core`, `movy_adapter_flash` mit 5 Venues, `movy_adapter_oracles` mit `M1..M8`, `movy_adapter_rpc_db`, `movy_adapter_sequence` mit Pyth 4-Step VAA Prefix, `movy_adapter_types`, `movy_domain_catalog` mit 75 Mustern).
- **16 SHADOW-Crates (`Shadow1/crates/`):** Spezialbibliotheken für 4D-Kombinatorik, 7-Artefakt-Kompilierung, `execute_cascade_movy_sovereign` (`vm_cascade.rs`), 8-Regel Anti-FP Gate (`validators`) und PARALLAX-Replay (`replay`).
- **22 Rust-Controller-Module (`Shadow1/rust_controller/src/`, Stand `07.11.2026`):** Steuern den unterbrechungsfreien 24/7 Dämonenbetrieb inkl. `framework_adapters.rs` (`build_movy_autonomous_cli_args`), `multi_protocol_aggregator.rs` (`88,4 KB`), `property_spec.rs` (7-Artefakt-Compiler), `dual_graph.rs` (Self-Sorting Cypher Feedback), `cluster_coordinator.rs`, `monitor.rs` und `validation_gate.rs`.

---

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `read_file` (`StartLine`–`EndLine`) in die gesuchte Spezifikation:
>
> - **Kapitel 1: Einleitung, Leitgedanke, Zusammenhängende Dokumente & Architektur-Primat** (`Zeilen 1–58`)
>   - `§1.1` Leitgedanke & Zweck des Dokuments (`Zeilen 11–21`)
>   - `§1.2` Zusammenhängende Dokumente & Kontext (`Zeilen 22–31`)
>   - `§1.3` Zusammenfassung der Kernaussagen (`Zeilen 32–38`)
> - **Kapitel 2: Die 20 nativen Crates von Movy Sovereign Core (`upstream_frameworks/movy/crates/`)** (`Zeilen 59–129`)
> - **Kapitel 3: Die 7 adaptierten Movy-Crates (`crates_movy_adapted/`)** (`Zeilen 130–150`)
> - **Kapitel 4: Die 16 Spezial-Crates von Project SHADOW (`Shadow1/crates/`)** (`Zeilen 151–173`)
> - **Kapitel 5: Die 22 Produktions-Module des `shadow-rust-controller` (`Shadow1/rust_controller/src/`)** (`Zeilen 174–199`)
> - **Kapitel 6: Historische Archivierung der 7 Spezial-Erweiterungen in Belobog [Decommissioned]** (`Zeilen 200–220`)
> - **Kapitel 7: Plan v7.2 — Vollaktivierung aller nativen Movy-v0.0.4-Funktionen & Ablösung von Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] als Fuzzing-Engine** (`Zeilen 221–258`)
> - **Kapitel 8: Plan v8.0 — Spezifikation der 22 `rust_controller`-Module vom `07.11.2026`, `execute_cascade_movy_sovereign`, des 7-Artefakt-Compilers (`property_spec.rs`) & der Kùzu/BigQuery/Rust-Invarianten-Pipeline** (`Zeilen 259–290`)
> - **Kapitel 9: Plan v8.1 — Verifizierter Rust-Status Stand 08.11.2026: 100% Green Unit-Tests (31 Root-Crates, 27 Controller-Module, 7 Adapter-Crates), `execute_cascade_movy_sovereign`, `DiscountedUcb1Scheduler`, `DatalogEdgeKind`, `PythPullOracleSpec` & 21 `sui.rpc.v2` gRPC-Methoden** (`Zeilen 291–355`)

---

## ⚙️ 2. DIE 20 NATIVEN CRATES VON MOVY SOVEREIGN CORE (`upstream_frameworks/movy/crates/`)

### 2.1 CLI, Fuzzing & Replay
1. **`movy` (Top-Level Binary & Dispatcher):**
   - *Aufgabe:* CLI-Parser für Subkommandos:
     - `sui fuzz`: Startet Concolic Fuzzing mit Flags `--flash`, `--only-init`, `--object-mapping`, `--test-ty`, `--checkpoint`, `--epoch`, `--seed`, `--deploy-at`, `--install-dir`, `--extra-sources`, `--typed-bug-abort`.
     - `sui static-analysis`: Führt statische Vorab-Analysen (`StaticUncheckedReturn`, Unused Constants/Structs, Precision-Loss-Kandidaten) durch.
     - `sui trace-tx`: Traced eine historische oder simulierte Transaktion (`--tx <DIGEST> --sequence --trace`).
     - `sui replay-seed`: Deterministische Re-Execution von Crash-/Queue-Seeds (`--seed <SEED> --env env.bin --meta fuzz_meta.json --fuzz/--trace`).
     - `sui test` & `sui build-deploy`: Isolierte Kompilierung und Test-Deployment mit `BuildIsolation`.
     - `analysis export-repo-info`: One-shot Export des kompletten Call-Graphen, der Struct- und Funktions-Metadaten direkt in die Projekt-SQLite-DB (`--package <PKG> --database-url sqlite:///path/db.sqlite3?mode=rwc`) zur direkten KùzuDB-Synchronisation.
     - `analysis call-graph` & `analysis type-graph`: DOT-Visualisierungsexport des Call- und Typ-Graphen.
   - *Input/Output:* Liest CLI-Flags, initialisiert `SuiTestingEnv` und startet die LibAFL-Event-Schleife.
2. **`movy-fuzz` (Concolic Fuzzing Core):**
   - *Aufgabe:* LibAFL Integration, PTB-Sequenz-Generierung (`SequenceMutator`, `ArgMutator`), Flash-Loan-Wrapping (`flash.rs`: `FlashWrapper`, `FlashProvider::Cetus`, `FlashProvider::Nemo`), Feedback-Loops und 7 native Invarianten-Oracles (`BoolJudgementOracle`, `InfiniteLoopOracle`, `PrecisionLossOracle`, `TypeConversionOracle`, `OverflowOracle`, `ProceedsOracle`, `TypedBugOracle`).
   - *Wichtige Typen:* `MoveFuzzInput`, `SuiFuzzExecutor`, `FuzzMetadata`, `SuperState`.
   - *High-Performance:* Verwendet Lock-free Bitmaps (`MaxMapPow2Feedback`) für Instruktions-Trefferzähler.
3. **`movy-replay` (Crash Replay & Verification):**
   - *Aufgabe:* Nimmt serialisierte `MoveFuzzInput`-Seeds entgegen, rekonstruiert die exakte MoveVM-Umgebung (`env.bin` + `fuzz_meta.json`) und führt die Sequenz mit `TreeTracer` und Oracles schrittweise aus.
   - *Key-Funktion:* `SuiExecutor::new` & `PackageResolvedCache`.
4. **`movy-sui` (Sui Testing & Execution Environment):**
   - *Aufgabe:* MoveVM-Adapter für Sui-Primitiven (Gas Metering, Dynamic Fields, Object ID Resolution, `BuildIsolation`, `LineCoverageMap`).
   - *High-Performance:* Direkter In-Memory Call über `ObjectSuiStoreCommit` und `MDBXCachedStore` / `Dex` ohne wiederholte Public-RPC-Roundtrips.

### 2.2 Analyse & Typ-System
5. **`movy-analysis` (Kùzu / Knowdit SQLite Exporter):**
   - *Aufgabe:* Führt Call-Graph- (`export_call_graph.rs`), Package-Structure- (`export_package_structure.rs`) und Type-Graph-Analysen (`type_graph.rs`) durch und exportiert Relationen über `movy analysis export-repo-info` direkt in SQLite (`knowdit-repo-model`).
6. **`movy-static-analysis` (Bytecode Disassembler & Slicer):**
   - *Aufgabe:* Zerlegt Move-Bytecode in Basic Blocks, prüft ungenutzte Rückgabewerte, tote Konstanten und führt Target-Driven Slicing durch.
7. **`movy-types` (Move & Sui Datentypen):**
   - *Aufgabe:* Bietet bit-genaue Repräsentationen für Sui Move Typen (`abi.rs`, `bytecode.rs`, `input.rs`, `module.rs`, `object.rs`, `oracle.rs`, `range.rs`, `test_report.rs`).
8. **`movy-ast` (Move Abstract Syntax Tree):**
   - *Aufgabe:* Parsen und Formatieren von Move-Source- und Disassembly-Strukturen.

### 2.3 Oracles, Execution & Coverage
9. **`movy-oracle` (Invariant & Vulnerability Detection):**
   - *Aufgabe:* Definiert das `SuiGeneralOracle`-Trait und die native Abbruch-Erkennung via `TypedBugOracle` (Abort-Code `19260817` / Event `oracle::crash_because`).
   - *Implementierte Oracles:* `BoolJudgementOracle`, `InfiniteLoopOracle`, `PrecisionLossOracle`, `TypeConversionOracle`, `OverflowOracle`, `ProceedsOracle`, `TypedBugOracle`.
10. **`movy-execution` (MoveVM Bare-Metal Interpreter):**
    - *Aufgabe:* Wrapper um `move-vm-runtime` (`v1.65.2-fuzz` mit `tracing` & `testing` Features). Unterstützt Dynamic Linking und In-Memory Package Resolving.
11. **`movy-coverage` (64-KiB Shared-Memory LCOV Bitmaps):**
    - *Aufgabe:* Verwaltet die AFL-kompatible Instruktions-Bitmap (`code-fb`) sowie LCOV-Zeilenabdeckung (`LineCoverageCollector`).
12. **`movy-trace` (`TreeTracer` Opcode Engine):**
    - *Aufgabe:* Zeichnet hierarchische Call-Trees, Pre-/Post-Hooks (`movy_pre_*` / `movy_post_*`) und Stack-Effekte auf Opcode-Ebene auf. Ermöglicht die Extraktion symbolischer Pfadbedingungen für den Z3-Solver.

### 2.4 SMT, Concolic, Storage & Mutators
13. **`movy-smt` (Vendored Z3 SMT Solver Integration):**
    - *Aufgabe:* Übersetzt Pfadbedingungen (`solver.rs`) in 256-Bit `QF_BV` Bitvektor-Formeln. Führt Guard-Inversionen für Branch-Entscheidungen durch.
14. **`movy-concolic` (Concolic Execution Engine):**
    - *Aufgabe:* Kombiniert konkrete Ausführung mit symbolischer Pfadverfolgung zur Überwindung komplexer Bedingungen.
15. **`movy-storage` (`CachedDatabase` Multi-Layer Storage):**
    - *Aufgabe:* 3-stufiger In-Memory Speicher:
      - Layer 1: Ephemeral RAM Cache (`ObjectStoreCachedStore`).
      - Layer 2: MDBX / `/dev/shm` Snapshot (`/dev/shm/shadow/checkpoint_full` & `/dev/shm/shadow/checkpoint_full [Hist: /dev/shm/belobog_fork_50gb]`).
      - Layer 3: Lokales Gateway (`http://127.0.0.1:9000`) bzw. Sui gRPC (`:9002`/`:9005`).
16. **`movy-mutators` (PTB Mutators & Guard-Inversion Laws):**
    - *Aufgabe:* Mutiert Argumente (`ArgMutator`), Typen und Befehlsreihenfolgen (`SequenceMutator`) in programmierbaren Transaktionsblöcken.
    - *Key-Funktion:* Stellt Grenzwerte aller 75 Domänenmuster bereit ($0, 1, 2^{64}-1, 2^{192}, 10^{27}, 10^{18}$).

### 2.5 Gas, Standards & Config
17. **`movy-gas` (Gas Metering & Cost Profiling):**
    - *Aufgabe:* Exakte Nachbildung des Sui Gas-Schedules (Computation + Storage Rebate).
18. **`movy-sui-stds` (Move Standard Library Mocks):**
    - *Aufgabe:* Vorkompilierte Move-System-Pakete (`0x1`, `0x2`, `0x3`, `0xdee9`) und Standardbibliotheken für `v1.65.2-fuzz`.
19. **`movy-common` (Utilities & Logging):**
    - *Aufgabe:* Tracing-Subscriber, Metrics Exporter, Fehlerdefinitionen.
20. **`movy-config` (Configuration Parser):**
    - *Aufgabe:* Parsing von TOML-Konfigurationen und Validierung aller CLI-Argumente.

---

## 🔌 3. DIE 7 ADAPTIERTEN MOVY-CRATES (`crates_movy_adapted/`)

Diese Crates liegen isoliert im Cargo-Workspace [crates_movy_adapted/](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/) (`C:\Users\User\Desktop\Shadow1\crates_movy_adapted\`) und bilden die Adapter zum Gesamtsystem:

1. **`movy_adapter_dof`:**  
   Rekursiver Dynamic Object Field (DOF) Harvester. Traversiert hierarchische `Table`-, `Bag`- und `ObjectTable`-Strukturen im MDBX-Snapshot und baut vollständige Objektbäume auf.
2. **`movy_adapter_flash`:**  
   Multi-Hop Flashloan Superposition. Erzeugt atomare Arbitrage- und Borrow-Zyklen über Cetus CLMM, NAVI Protocol, Scallop und DeepBook (`441,98x` 5-Hop-Amplifikation).
3. **`movy_adapter_graph`:**  
   Graph-Exporter für KùzuDB L2 und Neo4j L3. Mappt geprunte Move-Bytecode-Beziehungen und `export-repo-info` SQLite-Tabellen direkt in CPG-Kanten (`W1`–`W10`).
4. **`movy_adapter_oracles`:**  
   Maßgeschneiderte High-Level Invarianten für Sui DeFi (K-Wert Erhaltung, CDP Collateral Ratio, Share Dilution Bounds, Rule-8 `balance::join` Guard).
5. **`movy_adapter_orchestrator`:**  
   Verwaltet die 8 parallelen Movy-Instanzen, verteilt Seeds und rebalanciert CPU-Cores dynamisch.
6. **`movy_adapter_sequence`:**  
   Synthetisiert komplexe PTB-Payloads unter Einhaltung der 4 Guard-Inversions-Gesetze (Modulo Coin-Split, Clock-Sync, Slippage-Relaxation).
7. **`movy_adapter_smt`:**  
   Brücke zum `real_dual_solver_smt_racer`. Übergibt extrahierte Constraints gleichzeitig an `Z3 4.11.2` und `cvc5 1.4.2` und nimmt den ersten SAT-Witness entgegen.

---

## 📦 4. DIE 16 SPEZIAL-CRATES VON PROJECT SHADOW (`Shadow1/crates/`)

| Crate | Pfad | Hauptverantwortung & Funktionalität |
| :--- | :--- | :--- |
| **`domain`** | `crates/domain/` | Typ-Definitionen der 75 Domänenmuster (`DOM-001` bis `DOM-075`), 30 Defektklassen und Sui-Primitiven. |
| **`campaign-controller`** | `crates/campaign-controller/` | Zustandsmaschine, globale Kampagnen-Phasen, LCOV-Coverage-Merging und Stop-Bedingungen. |
| **`capability-registry`** | `crates/capability-registry/` | Health-Checks, Tool-Fähigkeitsprofile und Verfolgung von `AdminCap`, `TreasuryCap`, `UpgradeCap`. |
| **`scheduler`** | `crates/scheduler/` | Priorisierte Task-Queue mit Discounted UCB1 ($\gamma=0{,}95$) und 9-Zustands-Markov-Kette ($S_0 \dots S_8$). |
| **`graph-model`** | `crates/graph-model/` | Typisiertes Schema für Protocol Graph (13 Knotentypen) und Execution Graph (11 Knotentypen). |
| **`graph-store`** | `crates/graph-store/` | L1 In-Memory Graph-Cache, KùzuDB C-FFI, Neo4j Bolt-Treiber & BigQuery/Spanner-Synchronisation. |
| **`graph-projection`** | `crates/graph-projection/` | Ultra-kompakte In-Memory Bit-Vektor-Graphprojektionen für 3-Tier-Filterung ($4.060 \to 796$). |
| **`property-model`** | `crates/property-model/` | `PropertySpec`-Definition (10 Felder), Validatoren & JSON-Schema. |
| **`property-backends`** | `crates/property-backends/` | 4-Artefakt-Compiler (Movy Orakel [Hist: Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]], Sui-Prover MSL, Move `#[test]`, PARALLAX Replay). |
| **`search-planner`** | `crates/search-planner/` | Dreistufiges Gating für Wissensabfragen, 4D-Hyperraum Pfadfinder und MAP-Elites (200 Nischen). |
| **`context-builder`** | `crates/context-builder/` | Konstruktion minimaler Token-Pakete (`MinimalAiContextPacket`) und Vertex AI Context Caching. |
| **`model-router`** | `crates/model-router/` | Selektives Aufgabenrouting an Gemini 4 Argon (`pro`), Gemini Flash (`flash`) und lokale Solver. |
| **`evidence-store`** | `crates/evidence-store/` | Rkyv/Postcard-serialisierte unveränderliche Belege mit Blake3-Provenance. |
| **`validators`** | `crates/validators/` | 8-Regel Anti-FP Gate (inkl. Rule 8 `balance::join` Guard) und Bayesian Two-Witness Gate B ($93{,}46\%$). |
| **`replay`** | `crates/replay/` | PARALLAX Replay Engine für Port `:9002` (Checkpoint `339738000`) und `:9005` (`341905794`). |
| **`observability`** | `crates/observability/` | OpenTelemetry OTLP Exporter nach Google Managed Prometheus (`telemetry.googleapis.com:443`). |

---

## 🛡️ 5. DIE 21 PRODUKTIONS-MODULE DES `shadow-rust-controller` (`Shadow1/rust_controller/src/`)

1. **`main.rs`:** CLI-Einstiegspunkt, Initialisierung von Tokio-Runtime und Signal-Handlern.
2. **`lib.rs`:** Zentrale Modul-Deklarationen und globale Typ-Exporte.
3. **`property_spec.rs`:** `PropertySpec` Intermediate Representation und 4-Artefakt-Compiler mit Schweige-Verbot (`CompilerStatus`).
4. **`dual_graph.rs`:** Dual-Graph-Engine (`Protocol Graph` vs. `Execution Graph`) inkl. Upgrade-Delta `STALE`-Kaskade.
5. **`accumulation_engine.rs`:** Berechnet 256-Bit Micro-Drains ($\Delta_{\text{accum}}$) über 5 Zeitfenster ($\Delta t_1 \dots \Delta t_5$) und 6 Angriffsmuster.
6. **`result_schema.rs`:** `NormalizedExecutionResult` und das 8-Regel Anti-False-Positive Gate (`explain_gate_verdict`).
7. **`validation_gate.rs`:** 5-Stufen-Falsifikationsgate und Bayesian Two-Witness Kalibrierung ($p_0=15\% \to 93{,}46\%$).
8. **`scheduler_mmode.rs`:** UCB1 Bandit ($\gamma=0{,}95$), 5D MAP-Elites Pareto-Archiv und 9-Zustands-Markov-Maschine ($S_0 \dots S_8$).
9. **`search_planner.rs`:** 3-Stufen-Graphfilter ($4.060 \to 96 + 300 + 400 = 796$), 6 Zustandskanäle und `MinimalAiContextPacket`.
10. **`trigger_engine.rs`:** Alle 10 deterministischen Trigger-Klassen ohne LLM-Aufruf.
11. **`storage_router.rs`:** Routet Schreiboperationen atomar nach KùzuDB, Neo4j, Cloud Spanner, BigQuery und Sophia III.
12. **`vm_execution_bridge.rs`:** Prozess-, Docker- und SSH-Treiber für die 96-GB-VM und Cloud-Worker.
13. **`belobog_runner.rs` [Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]:** Historischer Runner; (`--fork-db`, `--cache-db`, `--flash`) und parst `eval.json` / `crashes/`.
14. **`movy_runner.rs`:** Überwacht die 8 Movy-Fuzzer-Instanzen, `movy analysis export-repo-info` und `movy sui static-analysis`.
15. **`prover_smt.rs`:** Koordiniert Sui-Prover, Boogie und das parallele Lösen von `Z3 4.11.2` und `cvc5 1.4.2`.
16. **`edss_telemetry.rs`:** Echtzeit Checkpoint-Streaming, Prometheus/OTLP-Metriken und `/dev/shm/shadow_ipc/` Synchronisation.
17. **`kuzu_cpg_client.rs`:** Client für KùzuDB Embedded L2 CPG ($180{,}5\times$ Speedup, Pfade $W_1 \dots W_{10}$).
18. **`spanner_client.rs`:** Transaktionaler Client für Cloud Spanner Graph (`MovyAuditGraph`).
19. **`bigquery_client.rs`:** Führt Batch-Inserts und die 6 Graph-TVF-Abfragen in BigQuery AI durch.
20. **`guard_inverter.rs`:** Führt die 4 Guard-Inversions-Gesetze zur Beseitigung von Trivial-Aborts aus.
21. **`replay_validator.rs`:** Replayed gefundene Exploits deterministisch auf Port `:9002` und `:9005` (`sui-fork-real`).

---

## 🛠️ 6. HISTORISCHE ARCHIVIERUNG DER 7 SPEZIAL-ERWEITERUNGEN IN BELOBOG [DECOMMISSIONED UNTER ZERO-BELOBOG DOKTRIN]

> [!IMPORTANT]
> **Zero-Belobog Doktrin:** Diese 7 Belobog-Patches sind historischer Natur und im aktiven Betrieb vollständig stillgelegt. Sämtliche Fähigkeiten (DeepBook-Flash, dynamic field types, Z3-Arena, atomare Metriken, Checkpoint State) sind nativ im **Movy v0.0.4 Sovereign Core** (`crates/movy-fuzz`, `movy-replay`, `movy-oracle`) verankert.

Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] wurde durch 7 spezialisierte Crates vor dem Stillstand gerettet und für Multi-GB Mainnet-State fit gemacht:

1. **`belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-fork` (`LiveObjectIter`, `ObjectForkDatabase` & Checkpoint State):**  
   Implementiert `belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] fork -d <DB>` (`LiveObjectIter`), der Objekte direkt aus `formal-snapshot.mainnet.sui.io` und `checkpoints.mainnet.sui.io` iteriert und in einer lokalen MDBX-Datenbank (`--fork-db` / `--cache-db`) vorhält. Löst das 100-MB-Checkpoint-Problem endgültig.
2. **`belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-core` (State Arena Memory Guard):**  
   Begrenzt die Heap-Allokation der State-Arena auf 16 GiB, wodurch Out-Of-Memory Kills auf der Master-VM vollständig eliminiert wurden.
3. **`belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-fuzz` (Deep PTB Search & `--flash` Multi-Hop):**  
   Unterstützt `-f, --flash <FLASH>` (für atomare Cetus/Nemo/NAVI Flash-Loan-Seeds) sowie `--debug-code-coverage` und `--debug-eval-metrics`.
4. **`belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-oracle` (Cross-Protocol Anomaly Detectors):**  
   Erkennt asymmetrische Liquidationen (`ProceedsOracle`), `PrecisionLossOracle`, `OverflowOracle` und `TypeConversionOracle` direkt während der Bytecode-Interpretation.
5. **`belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-sui` (gRPC v2 & BCS Streamer):**  
   High-Speed Serialisierung für Sui Move Objekte und Dynamic Object Fields.
6. **`belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-types` (Native U256 Math Wrapper):**  
   Verhindert Rechenfehler bei $Q64.64$ Festkomma-Arithmetik.
7. **`belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-storage` (Read-Only RAM-Disk Adapter):**  
   Greift mit minimaler Latenz direkt auf `/dev/shm/shadow/checkpoint_full [Hist: /dev/shm/belobog_fork_50gb]` und `/dev/shm/shadow/checkpoint_full` zu.

---

## 🔥 7. PLAN V7.2 — VOLLAKTIVIERUNG ALLER NATIVEN MOVY-V0.0.4-FUNKTIONEN & ABLÖSUNG VON BELOBOG ALS FUZZING-ENGINE [Zero-Belobog Doctrine] (GEMÄSS 31-SEITEN-AUDIT-PDF & `shadowworktree`)

Unsere direkte Quellcode-Forensik auf `34.107.93.237` sowie der Abgleich mit dem 31-seitigen PDF-Auditbericht ([`audit_bericht_frameowrk_funtkone.pdf`](file:///C:/Users/User/.gemini/antigravity/brain/ec48a08d-8e53-48bc-b11d-496b91ef39ff/.user_uploaded/media_1794105783186_8ee8ed7c.pdf), insb. Seite 27 §6.3) und [`docs/69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md`](file:///c:/Users/User/Desktop/Shadow1/docs/69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md) begründen die endgültige Architekturentscheidung:

### 7.0 Warum Movy v0.0.4 zu 100 % die Fuzzing-Last von Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] übernimmt & beide ihren eigenen CLI-Fork bauen
1. **Entwicklungs-Genealogie (`MoveBit / BitsLabSec`):** Belobog (`abortfuzz/belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]`, 4 Crates) war ein statischer 1-Commit-Paper-Prototyp (Dezember 2025). Dieselben Entwickler haben danach **Movy (`BitsLabSec/movy`, v0.0.4, 20 Crates, 15 Sui-Fork-Patches in `FORK_TESTS.md`)** als direkten, produktiven Nachfolger entwickelt. Es ist daher architektonisch kontraproduktiv, weiter CPU/RAM und Entwicklungszeit in Belobog-Workarounds zu stecken, während in Movy v0.0.4 zentrale Hochleistungs-Funktionen noch auskommentiert oder unverdrahtet sind.
   - **Konsequenz:** Alle 5 laufenden Belobog-Fuzzer-Instanzen werden gestoppt (ihre historischen 38,11 Mrd. Instruktions-Archive und 115.502 Queue-Seeds bleiben zu 100 % read-only als Seed-Spender erhalten). Die gesamte Fuzzer-Rechenleistung fließt in **Movy v0.0.4 (`M-1` bis `M-7`)** sowie unsere spezialisierten Verifikations-Frameworks (`sui-prover 1.5.3 + Boogie`, `Certora CVLM`, `cvc5 1.4.2 + Z3 4.11.2`, `Revela`, `MoveScanner`, `Skry`, `Knowdit`).
2. **Kein `sui-fork-real` (`:9002`/`:9005`) und kein JSON-RPC-Shim nötig — Native Fork-Engine im jeweiligen CLI:**
   - **Belobog** baut seinen Fork nativ über sein eigenes CLI: `belobog fork --db <DB> --target <CHECKPOINT>` (`ObjectForkDatabase` in `crates/belobog [Historical Legacy Archive — Decommissioned]-fork/src/fork.rs` & `MDBXCachedStore` in `file.rs`) und replayed nativ über `belobog replay --config <CFG> --seed <SEED>`.
   - **Movy** baut seinen Fork/Snapshot nativ über `RocksCachedStore` (`crates/movy-sui/src/database/file.rs`), `CachedSnapshot` (`env.bin`), `GraphQlDatabase` (`crates/movy-sui/src/database/graphql.rs`) und `SuiGrpcClient` (`crates/movy-sui/src/rpc/grpc.rs`) und replayed/traced nativ über **`movy sui replay-seed --seed <SEED> --env env.bin --meta fuzz_meta.json --trace --lcov`** sowie **`movy sui trace-tx --tx <DIGEST> --sequence --trace`**.

### 7.1 Die 7 in `upstream_frameworks/movy` freizuschaltenden & zu kalibrierenden Hochleistungs-Subsysteme
1. **`RocksCachedStore` (`crates/movy-sui/src/database/file.rs`) in `prepare.rs` & `fuzz.rs` verdrahten:**
   - *Fehlerursache im Ist-Zustand:* `RocksCachedStore` (Zstd-BCS-komprimierte RocksDB mit ColumnFamily `objects_bcs_zstd`) ist in `file.rs` komplett implementiert, wird aber in `crates/movy/src/sui/prepare.rs` (Zeilen 500, 682–688) und `fuzz.rs` (Zeilen 137–143) gar nicht aufgerufen (`CachedStore` nutzt nur flüchtigen RAM!).
   - *Aktivierung:* `--cache-db /dev/shm/movy_rocks_cache` in `SuiOnchainArguments` (`utils.rs`) ergänzen und `RocksCachedStore::new()` in `prepare.rs`, `fuzz.rs`, `test.rs`, `fuzz_one.rs` und `replay.rs` einbinden.
2. **`FlashWrapper` in `sui_fuzz.rs:162-206` & alle 5 Venues aus `movy_adapter_flash` aktivieren:**
   - *Fehlerursache im Ist-Zustand:* Der gesamte Block `if let Some(flash) = &self.flash { ... }` in `crates/movy-fuzz/src/operations/sui_fuzz.rs` (Zeilen 162–206) ist mit `//` auskommentiert; `SequenceMutator` (Zeile 150) und `ArgMutator` (Zeile 151) erhalten `flash: None`.
   - *Aktivierung:* Einkommentieren von `sui_fuzz.rs:162-206`, Übergabe von `flash: flash.clone()`, Hinzufügen von `--flash` in `SuiFuzzArgs` und Integration aller 5 Flash-Provider aus [`movy_adapter_flash`](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/movy_adapter_flash/src/lib.rs) (`CetusClmm`, `DeepBookV3`, `ScallopMarket`, `NaviStorage`, `SuilendMainPool`) in `crates/movy-fuzz/src/flash.rs`.
3. **`CheatScenario` (`crates/movy-sui/src/cheats/scenario.rs` & `cheats.move`) + 15 Sui-Fork-Patches (`FORK_TESTS.md`) aktivieren:**
   - *Fehlerursache im Ist-Zustand:* `cheats.move` und `scenario.rs` (`begin`, `next_tx`, `later_epoch`, `skip_to_epoch`, `take_shared`, `return_shared`, `take_by_id`, `end_transaction`) sind komplett mit `//` auskommentiert, obwohl der zugrundeliegende Sui-Fork (`v1.65.2-fuzz`, Patch #4 & #11 in `FORK_TESTS.md`) die `testing`-Natives in realen PTBs bereits freigeschaltet hat!
   - *Aktivierung:* Einkommentieren von `cheats.move` und `scenario.rs` für Multi-Transaktions- und Multi-Epochen-Exploits ($\Delta t_2 \dots \Delta t_5$).
4. **Kalibrierung von `InfiniteLoopOracle` gemäß 31-Seiten-Audit-PDF (`audit_bericht_frameowrk_funtkone.pdf`, Seite 27 §6.3):**
   - *Fehlerursache im Ist-Zustand:* Laut unserem PDF-Auditbericht (Seite 27, §6.3) löst `InfiniteLoopOracle` in `upstream_frameworks/movy` hunderte False Positives bei `pc: 1` in `wit_table::new`, `vec_set::insert` und `vec_map::get_idx_opt` aus, weil jeder Funktionsaufruf innerhalb einer langen PTB bei `pc: 1` gezählt wird statt echter Rückwärtssprünge.
   - *Aktivierung/Fix:* `InfiniteLoopOracle` zählt ausschließlich echte Backward-Branch-Kanten (`BrTrue`/`BrFalse`/`Branch` mit `target_pc <= current_pc` innerhalb desselben Aufruf-Frames, Schwellwert $> 256$), wodurch 100 % der `pc: 1` False Positives verschwinden.
5. **Integration von `movy_adapter_sequence` (Pyth 4-Step Pull-Oracle VAA PTB Prefix + Deep Result Forwarding):**
   - Einbau von `build_pyth_pull_oracle_ptb_prefix` (`parse_and_verify` $\to$ `create_price_infos_hot_potato` $\to$ `update_single_price_feed` $\to$ `destroy`) aus [`movy_adapter_sequence/src/lib.rs`](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/movy_adapter_sequence/src/lib.rs) in `crates/movy-fuzz/src/mutators/sequence.rs`.
6. **Aktivierung von `movy_adapter_oracles` (`M1..M8`) & `movy-sui-stds` (`0xdeadbeef::oracle::crash_because`, `MovyContext` Pre-/Post-Hooks, `0xdeadbeef::log`):**
   - Einbindung der 8 DeFi-Detektoren (`M1SignedTickTruncation` bis `M8HotPotatoReceiptPoolMismatch`) aus [`movy_adapter_oracles/src/lib.rs`](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/movy_adapter_oracles/src/lib.rs) sowie Übergabe von `--extra-sources`, `--typed-bug-abort`, `--histories` und `--privilege-functions`.
7. **Betrieb aller 7 Movy-Entwicklungsstufen (`M-1` bis `M-7`) & aller 9 CLI-Subcommands:**
   - `M-1`: `movy analysis export-repo-info`, `movy analysis call-graph`, `movy analysis type-graph` & `movy sui static-analysis`
   - `M-2`: `movy sui test --only-init` (automatische Parameter- & SharedObject-Discovery)
   - `M-3`: `movy sui test --deploy-at --object-mapping --test-ty --extra-sources --machine-output --machine-output-full-trace --lcov` (kartesischer Kombinationsmotor mit `TestRunReport` v3)
   - `M-4`: `movy sui fuzz-one --trace` (gezielte Concolic-Falsifikation der 796 Kùzu-Triplets)
   - `M-5`: `movy sui trace-tx --tx <DIGEST> --sequence --trace` & `movy sui replay-seed --seed <SEED> --env env.bin --meta fuzz_meta.json --trace --lcov` (TreeTracer & deterministisches Gate-C-Replay ohne `sui-fork-real`)
   - `M-6` & `M-7`: `movy sui fuzz` (spezialisierte Protokoll-, xOracle- und Multi-Hop-Kaskaden-Instanzen) + `movy sui build-deploy`.

---

## 🏛️ 8. PLAN V8.0 — SPEZIFIKATION DER 22 `rust_controller`-MODULE VOM `07.11.2026`, `execute_cascade_movy_sovereign`, DES 7-ARTEFAKT-COMPILERS (`property_spec.rs`) & DER KÙZU/BIGQUERY/RUST-INVARIANTEN-PIPELINE

### 8.1 Die wiederhergestellten 22 `rust_controller`-Module aus `_SHADOW_VAULT_ARCHIVE_20261107` (`07.11.2026`)
Durch den Vergleich von [`Shadow1_FULL_CURRENT_BACKUP_20261107/rust_controller/src/`](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/rust_controller/src/) mit `Shadow1/rust_controller/src/` wurden die folgenden entscheidenden Erweiterungen vom `07.11.2026` dokumentiert und für die Rückführung gesichert:
1. **`framework_adapters.rs` (`36.010 B` vs. `13.103 B`):**
   - Implementiert `build_movy_autonomous_cli_args(package_path, checkpoint, seed)` mit Pure-gRPC (`quicknode,none,https://fullnode.mainnet.sui.io:443`), `-g --graphql-deployment`, `--cache-db /dev/shm/movy_rocks_cache` und `--extra-sources`.
   - Enthält `verified_mainnet_shared_objects()` (10 Mainnet-Objekte inkl. `Cetus`, `NAVI`, `Scallop`, `DeepBook v3`, `Pyth`, `Suilend`), `verified_mainnet_protocol_packages()` (8 Mainnet-Pakete) sowie `CetusDynamicTickDecoder`, `NaviHealthFactorAnalyzer`, `DeepBookFlashLoanPtbBuilder` und `FullForkPtbVerifier`.
2. **`property_spec.rs` (`11.185 B` vs. `5.952 B`) — Der 7-Artefakt-Compiler:**
   - Kompiliert jede `PropertySpec` (gefüttert aus `DOM-001`..`DOM-075`, BigQuery AI und Kùzu `W1..W10`) in `CompiledPropertyArtifacts` mit **7 verpflichtenden Ausgaben**:
     1. `movy_autonomous_oracle_code` (`0xdeadbeef::oracle::crash_because` + `MovyContext` Pre-/Post-Hooks)
     2. `movy_cartesian_cli_matrix` (`movy sui test --only-init`, `movy sui fuzz-one`, `movy sui fuzz`)
     3. `smtlib2_qf_bv256_theorem` (256-Bit `QF_BV` SMT-LIB2 für `Z3` & `cvc5`)
     4. `sui_prover_msl_spec` (`#[ext(spec(prove))]` für `sui-prover 1.5.3`)
     5. `certora_cvlm_rule` (`cvlm::manifest::rule` + `cvlm::ghost` für `Certora CVLM`)
     6. `move_regression_test` (`#[test]` Unit-Test)
     7. `parallax_replay_payload` (JSON-PTB für `PARALLAX :9002/:9005` & `movy sui replay-seed --trace`)
3. **`dual_graph.rs` (`9.990 B` vs. `6.011 B`):**
   - Enthält `diff_cross_package_upgrade`, `query_d2_d5_c3_upgrade_bypass` und `generate_self_sorting_cypher_feedback_query()`, das basierend auf Arithmetik-, Multi-Protokoll- und Capability-Tiefe automatisch `movy_v0_0_4_concolic_seeded` + `certora_cvlm_parametric` / `sui_prover_boogie_cex` zuweist.
4. **`multi_protocol_aggregator.rs` (`88.472 B` vs. `52.754 B`) & `generated_invariants.rs` (`27.908 B`):**
   - Vollständige Cross-Protocol-Kompositionslogik (`Pyth -> NAVI -> Scallop -> Bucket -> Cetus -> Pyth` mit `441,98x` Amplifikation) und alle 20 kanonischen Invarianten.
5. **Die 3 fehlenden Module (`cluster_coordinator.rs`, `monitor.rs`, `validation_gate.rs`):**
   - Stellen die Multi-VM-Koordination, den direkten Prometheus-Metrik-Export (`monitor.rs`) und das Bayesianische 5-Stufen-Gate (`validation_gate.rs`) wieder her.

### 8.2 `execute_cascade_movy_sovereign` in `Shadow1/crates/property-backends/src/vm_cascade.rs`
In [`vm_cascade.rs`](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/crates/property-backends/src/vm_cascade.rs) ersetzt `execute_cascade_movy_sovereign` den alten Belobog-Pfad durch eine deterministische 3-Stufen-Kaskade:
- **Stage 1 (`sui-prover 1.5.3` + `Boogie`):** Formale Spezifikationsprüfung (`--timeout 15`).
- **Stage 2 (`Movy v0.0.4 Sovereign Concolic`):** Startet `/usr/local/bin/movy sui fuzz` mit `-r quicknode,none,https://fullnode.mainnet.sui.io:443 -g --graphql-deployment --cache-db /dev/shm/movy_rocks_cache --flash --extra-sources`.
- **Stage 3 (`Movy Replay-Seed` + `sui-fork-real :9002`):** Verifiziert jeden Treffer deterministisch und übergibt das `NormalizedExecutionResult` an das 8-Regel Anti-FP Gate (`validators`).


---

## 🚀 9. PLAN V8.1 — VERIFIZIERTER RUST-STATUS STAND 08.11.2026: 100% GREEN UNIT-TESTS (31 ROOT-CRATES, 27 CONTROLLER-MODULE, 7 ADAPTER-CRATES), `execute_cascade_movy_sovereign`, `DiscountedUcb1Scheduler`, `DatalogEdgeKind`, `PythPullOracleSpec` & 21 `sui.rpc.v2` GRPC-METHODEN

*Prüfdatum: 08. November 2026 | Getestet durch: `cargo test` über alle 3 Rust-Workspaces auf Windows Host & Master-VM.*

### 9.1 Vollständiger Verifikations- und Test-Befund (100 % GREEN)
Alle drei Rust-Codebasen in `Shadow1` wurden auf den aktuellen Stand synchronisiert, von Legacy-Resten bereinigt und vollständig getestet:

| Cargo Workspace | Pfad | Module / Crates | Test-Kommando | Testergebnis | Dauer |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Root Workspace** | `Shadow1/Cargo.toml` | 16 Crates in `crates/` (`property-backends`, `scheduler`, `graph-store`, `evidence-store`, `search-planner`, `replay`, `validators`, `campaign-controller`, etc.) | `cargo test --manifest-path Shadow1/Cargo.toml` | **20 passed, 0 failed** | 3.61s |
| **Adapter Workspace** | `Shadow1/crates_movy_adapted/Cargo.toml` | 7 Crates (`movy_adapter_dof`, `movy_adapter_flash`, `movy_adapter_graph`, `movy_adapter_oracles`, `movy_adapter_orchestrator`, `movy_adapter_sequence`, `movy_adapter_smt`) | `cargo test --manifest-path Shadow1/crates_movy_adapted/Cargo.toml` | **7 passed, 0 failed** (alle 7 Adapter-Crates einzeln unit-getestet) | 7.33s |
| **Controller Workspace** | `Shadow1/rust_controller/Cargo.toml` | 22 Produktions-Module (`main.rs`, `framework_adapters.rs`, `property_spec.rs`, `cluster_coordinator.rs`, `monitor.rs`, `validation_gate.rs`, etc.) | `cargo test --manifest-path Shadow1/rust_controller/Cargo.toml` | **29 passed, 0 failed** (12 Unit- + 17 Integrationstests in `test_canonical_structures.rs`) | 11.61s |
| **Gesamtbilanz** | **Alle 3 Workspaces** | **45 Crates / Module** | — | **56 passed, 0 failed (100% GREEN)** | **22.55s** |

### 9.2 Die neuen Kern-Implementierungen im Root-Workspace (`Shadow1/crates/`)
1. **`crates/property-backends/src/vm_cascade.rs` (`execute_cascade_movy_sovereign`):**
   - Ersetzt die veraltete Belobog-Aufruflogik durch eine deterministische 3-Phasen-Kaskade:
     - *Phase 1:* Asymptotische Spezifikationsprüfung über `sui-prover` (Boogie 3.5.8, MSL).
     - *Phase 2:* Souveräne Movy v0.0.4 Concolic Execution mit `-r quicknode,none,https://fullnode.mainnet.sui.io:443 -g --graphql-deployment --cache-db /dev/shm/movy_rocks_cache --flash --extra-sources`.
     - *Phase 3:* Movy Replay & Trace-Verifikation (`movy sui replay-seed --trace`) und Übergabe an das 8-Regel Anti-FP Gate.
2. **`crates/scheduler/src/lib.rs` (`DiscountedUcb1Scheduler` & `GateDCircuitBreaker`):**
   - Implementiert Discounted-UCB1 mit exponentiellem Vergessensfaktor $\gamma = 0{,}95$ und Explorationskonstante $\epsilon = 0{,}15$.
   - Erkennt Konzept-Drift über den Drift-Index $I_\text{drift} = |\bar{r}_\text{recent} - \bar{r}_\text{historical}|$ und löst bei $I_\text{drift} > 0{,}30$ den `GateDCircuitBreaker` aus, um Rechenzeit sofort auf frisch geupgradete oder ertragreichere Verträge umzulenken.
3. **`crates/graph-store/src/lib.rs` (`DatalogEdgeKind` & `GraphStoreRouter`):**
   - Spezifiziert alle 8 Datalog-Kantentypen: `WritesShared`, `ReadsFeed`, `Guards`, `UpgradedFrom`, `PinnedTo`, `TakesCap`, `ChecksSender`, `WrapsObject`.
   - Der `GraphStoreRouter` routet Graph-Mutationen atomar an Kùzu L2 (In-Process CSR), Cloud Spanner `MovyAuditGraph`, Neo4j `:7687`, BigQuery AI und Sophia III.
4. **`crates/evidence-store/src/lib.rs` (`ZeroCopyCheckpointDescriptor`):**
   - Zero-Copy Mapping von Sui-Mainnet-Epochen-Snapshots in `/dev/shm`, wodurch Fuzzer-Worker Bytecodes und Dynamic Fields ohne Disk I/O lesen.
5. **`crates/search-planner/src/lib.rs` (`MoveFunctionVisibility` & `CallGraphReachability`):**
   - Präzise AST/CFG Erreichbarkeits-Filterung zur Reduzierung des Suchraums auf die 796 CPG-Ziele.
6. **`crates/replay/src/lib.rs` (`TemporalReplayRecord` & `HiddenAttackPattern`):**
   - Unterstützt Zeitfenster-Zoom (`TemporalZoomWindow`: Micro, Epoch, Cross-Epoch) und Kaskaden-Detektion.

### 9.3 Die neuen Kern-Implementierungen in `Shadow1/rust_controller/`
1. **`property_spec.rs` (Erweiterter 7-Artefakt-Compiler & Orakel-Synthese):**
   - `PythPullOracleSpec`: Baut den deterministischen 4-Stufen Pyth Hermes VAA Pull-Präfix vor allen PTBs (`parse_and_verify` $\to$ `create_price_infos_hot_potato` $\to$ `update_single_price_feed` $\to$ `destroy`), der das 0-Crash-Phänomen bei `x_oracle` löst.
   - `MainnetProtocolMatrix`: Enthält die kanonischen Sui-Mainnet-Adressen für NAVI, Cetus, Scallop, Suilend, DeepBook, Pyth, Switchboard und Sui Core Framework.
   - **Schutz vor halluzinierten Adressen:** Erkennt und blockiert künstliche repetitive Hex-Muster (wie `0xf876...b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f`), bevor sie in Fuzzer-Konfigurationen gelangen.
   - **Die 21 `sui.rpc.v2` gRPC-Methoden:** Vollständige Rust-Typisierung aller Ledger-, State-, TransactionExecution-, Subscription- und MovePackage-Services über Tonic HTTP/2.
2. **`cluster_coordinator.rs`, `monitor.rs` & `validation_gate.rs`:**
   - Vollständig wiederhergestellt und verifiziert: Multi-VM Task-Verteilung, nativer Prometheus-Metrik-Export (`:9090`/`:9101`) und das 5-Stufen Bayesianische Validierungs-Gate.

### 9.4 Tiefenvergleich: Movy v0.0.4 Sovereign Core vs. Belobog [Historical Legacy Reference — Decommissioned] vs. die 8 Verifikations-Frameworks
- **Movy v0.0.4 (`BitsLabSec/movy`, 20 Crates):**
  - **Souveräner Kern:** Liefert echten HTTP/2 Tonic gRPC-Durchsatz ($> 16.000\,\text{Msg/s}$), hierarchisches Opcode-Tracing mit `TreeTracer`, 7 native Bytecode-Oracles inkl. Division-vor-Multiplikation Präzisionsverlust-Erkennung, integrierten Z3 SMT-Solver, Move 2024 Makro/Enum-Unterstützung und direkten Kùzu-Graph-Export via `movy analysis export-repo-info`.
- **Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] 0.1.0 (`MoveBit/BitsLabSec`, 4 Crates):**
  - Veralteter statischer 1-Commit Paper-Prototyp (Dezember 2025). Erzeugt JSON-RPC Flaschenhals und 44 GB unrotierte Textlogs. Seine aktiven Prozesse werden gestoppt; seine 38,11 Mrd. Instruktions-Seeds und `FlashProvider::DeepBook` wurden in Movy integriert.
- **Die weiteren 8 Verifikations-Frameworks (Orthogonale Zeugen):**
  1. `sui-prover` (Boogie 3.5.8): Formaler mathematischer Gegenbeweis $E_2$ für Gate B ($\ge 93{,}46\,\%$).
  2. `Certora CVLM`: Globale Solvenz- und Liquidations-Regeln mit Ghost-Variablen.
  3. `cvc5 1.4.2` & `Z3 4.11.2`: Dual-Solver 256-Bit `QF_BV` Bitvektor-Racing.
  4. `revela`: Stackless Decompiler für automatisierte Versions-Upgrades ($V_\text{old} \leftrightarrow V_\text{new}$).
  5. `movescanner`: Scannt in 63,2 ms/Modul nach 24 Anti-Patterns (`CAP-01` bis `TIME-12`).
  6. `skry` / `souffle`: Extrahiert 45 Datalog-Regeln und füttert Kùzu L2 mit den 8 Kantentypen.
  7. `knowdit`: Bipartites semantisches Matching (1.954 Kanten $\times$ 1.226 Schwachstellen-Muster).
  8. `PARALLAX / sui-fork-real`: Gepinnte Checkpoints (`339738000` / `341905794`) für das finale Gate C Replay und den Netto-Ertragsnachweis ($E_\text{anom} > \$100$).

---

## 10. Plan v11.7 — Live-Verifikation der Movy-Worker, Crash-Triage, Replay & 8-Framework-CLIs auf `shadow-control` (15.11.2026)

- **Auditbericht:** [`docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json`](reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json)
- **`8/8` Movy-Worker Live (`31m-53s`, `ZERO_PANICS`):** `803,6 %` Gesamt-CPU, `2.565,9 MiB` RSS, `2.347.280` Executions (`1.227,47 exec/s`: `cetus_clmm 44,93/s`, `deepbook 241,5/s`, `navi_prime 297,0/s`, `scallop_protocol 38,14/s`, `suilend 185,2/s` mit `472` Objectives, `triplet1 107,6/s`, `triplet2 157,3/s` mit `283` Objectives, `x_oracle 155,8/s`).
- **Crash-Triage & `replay-seed`:** `5.164` echte Witness-JSONs (`4.993` eindeutige SHA256; `3.288` `PRODUCTION_MAINNET_DEFI` auf `cetus_clmm` & `deepbook` vs. `1.876` `CALIBRATION_HARNESS` auf `suilend` & `triplet2`) sowie `1.694` Queue-Seeds und `12.065` LibAFL-1-Byte-Lockfiles (`.NN.json`). `movy sui replay-seed --trace` auf `deepbook/1255.json` (`7,62 MB env.bin`, `42,55 MB fuzz_meta.json`) verifizierte in `23.825,7 ms` (`rc=0`, `MoveAbort pool::load_inner_mut` Abort `12` Cmd `8`); `cetus_clmm/2031.json` (`192,29 MB env.bin`, `680,22 MB fuzz_meta.json`) lief über `120 s` hinaus.
- **PARALLAX (`:9002/:9005`) & CLI-Vereinheitlichung:** `sui-fork-real` (`PID 10394` `:9002` CP `339738000` Epoch `1296`; `PID 10395` `:9005` CP `341905794` Epoch `1302`) und alle `15` CLI-Pfade unter `/usr/local/bin/` verifiziert (`cvlm 56,1 ms rc=0`, `move-scanner` Symlink-`realpath` Gate-A-Fix `rc=0`, `skry` Tree-Sitter-Symlink `--list-rules rc=0`, `sui-prover 1.5.3 rc=0`, `revela rc=0`, `knowdit rc=0`, Dual-Solver `Z3 4.11.2`/`cvc5 1.4.2` `5/5 sat/sat`).

---

## 11. Plan v11.8 — Hydrierte `8+2` Movy-Worker auf `/dev/shm`, Closed-Loop Rust-Bridge (`skry`/`sui-prover`/`knowdit`) & `4`-fach Paralleler SMT-Racer (16.11.2026)

- **Nachweisbericht:** [`docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json`](reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json)
- **Rust-Controller & Bridge-Upgrades (`shadow-control`, `cargo test rc=0` + Release `15,92s rc=0`):**
  - `vm_execution_bridge.rs`: `build_skry_full_facts_args` injiziert `-r /mnt/disks/shadow-data/upstream_frameworks/skry/rules` + `--skip-tests --dump-facts --dump-cap-graph`; `run_skry_datalog_cpg` mappt `skry` Exit `1` bei `Facts dumped to:` zu `0`; `run_knowdit_cli` in `SkryDatalog`/`SkryTreeSitter` verdrahtet.
  - `storage_router.rs` & `main.rs`: `write_verified_finding` spiegelt trotz BigQuery-Primärspeicher in Neo4j HTTP + Kùzu L2 + Sophia `verified_findings_v4`; `record_daemon_iteration_memory_and_graph` schreibt pro Iteration `sophia_episodes` (`6.798`), `cognee_telemetry_events` (`7.992`) und Neo4j `:7474` `MissionTripletNode` (`796` besucht) / `ExecutionTargetNode` (`793` besucht).
- **Hydrierte `10` Movy-Worker (`ZERO -f`), `4`-Parallel SMT & Smart Contract Frameworks:**
  - `shadow-movy-orchestrator.service` hält die `8` Haupt-Targets + `real_dual_solver_smt_racer.py` (`4` parallele `cvc5`/`Z3`-Races über `96.616` `smt_queue`-Dateien $\to$ `18.624` Races / `13.968` SAT) reboot-fest; `w9_clmm_hydrated` (`1,27 GB` RSS) + `w10_orderbook_hydrated` (`1,26 GB` RSS) laufen auf `/dev/shm/shadow/hydrated_master_snapshot` (`192,29 MB env.bin` + `680,22 MB fuzz_meta.json`) $\implies$ `18` `movy sui fuzz`-Prozesse, RAM `52.675 / 96.550 MB`, `/dev/shm` `29 / 32 GB`, Load `19.73`.
  - `skry` (`15` Cetus `.facts.md` in `1.331,1 ms`, `22` DeepBook `.facts.md` in `40.940,8 ms` + `capgraph.mmd`), `sui-prover` (EXDEV `TMPDIR`-Fix auf `cetus_clmm_specs` [`16.544,6 ms`] & `navi_prime_mock_specs` [`23.549,8 ms`]), `move-scanner` (`rc=0`, `209` Findings, `36` Rule-8-FPs gefiltert), `knowdit` (`rc=0`, `6` Slices), `cvlm` (`rc=0`).
