# 69: Movy v0.0.4 Sovereign Core Transition, 20+ Crates Adaption & Vollständige Backup- & Erhaltungs-Strategie

**Kanonischer Stand:** 05.11.2026  
**Ziel-Infrastruktur:** Master-VM `instance-20261104-130247` (`34.107.93.237`, GCP Projekt `shadow-9cd16-513712`, Zone `europe-west3-a`)  
**Architektur-Verankerung:** Ergänzung & strategische Weiterentwicklung von:
- [`docs/67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md`](file:///c:/Users/User/Desktop/Shadow1/docs/67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md) (§17–§27)
- [`docs/68_FORENSIC_AUDIT_38B_INSTRUCTIONS_10_FRAMEWORKS_AND_CUSTOM_BUILD_PREPARATION.md`](file:///c:/Users/User/Desktop/Shadow1/docs/68_FORENSIC_AUDIT_38B_INSTRUCTIONS_10_FRAMEWORKS_AND_CUSTOM_BUILD_PREPARATION.md)
- [`docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md`](file:///c:/Users/User/Desktop/Shadow1/docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md)
- [`docs/65_DEEP_MATHEMATICAL_MODELS_4096_373740_796_SPACE_AND_MOVE_ARITHMETIC_BIBLE.md`](file:///c:/Users/User/Desktop/Shadow1/docs/65_DEEP_MATHEMATICAL_MODELS_4096_373740_796_SPACE_AND_MOVE_ARITHMETIC_BIBLE.md)
- [`00-MASTER-ARCHITECTURE-PLAN.md`](file:///c:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md) & [`docs/20`](file:///c:/Users/User/Desktop/Shadow1/docs/20)

---

## 1. Strategische Weichenstellung: Warum Movy v0.0.4 zum Sovereign Core wird

Vor zwei Wochen startete Projekt SHADOW mit **Belobog** als alleinigem Fuzzing-Kern. In intensiver Entwicklungsarbeit bauten wir über **20 hochspezialisierte Rust-Crates und Module** (`crates/`, `rust_controller/`, `external_frameworks/belobog/crates/`), um Belobog an Z3, cvc5, Revela, Skry, Sui-Prover, Kùzu und Neo4j anzubinden.

Die forensische Bestandsaufnahme (`docs/68`) und die Live-Messungen auf der Master-VM haben jedoch eine fundamentale architektonische Realität bewiesen:
1. **Belobog ist ein Legacy-Container:**
   - Arbeitet dateibasiert über langsame MDBX-Caches auf Disk, die bei Versions-Skews (`v6` vs. `v7`) leicht korrumpieren und `UNEXPECTED_VERIFIER_ERROR: MISSING_DEPENDENCY` auslösen.
   - Kennt keine Opcode-Traces, keine `TreeTracer`-Bäume und keine direkte GraphQL-Verbindung.
2. **Movy v0.0.4 (`BitsLabSec/movy`) ist eine modernere Software-Generation:**
   - **Zero-Copy In-Memory State-DB (`revm`-Stil):** Führt Transaktionen mit `vm.store`, `vm.deal`, `vm.prank` komplett im RAM bei `< 1 µs` Latenz aus.
   - **Natives Sui GraphQL & RPC (`-g`, `-r`):** Zieht fehlende Mainnet-Objekte, Dynamic Fields und Checkpoint-Zustände on-demand direkt über GraphQL.
   - **`TreeTracer` (`M-5`):** Liefert für jeden Move-Call den vollständigen hierarchischen Opcode-Tree (`Call`, `Shl`, `MutBorrowField`), exakte Abort-Zeilennummern und eine 64-KiB LCOV Shared-Memory Edge-Coverage Bitmap.
   - **Autonome `--only-init`-Parameter-Discovery (`M-2`):** Erzeugt Shared Objects und findet Typ-Parameter `<T>` ohne manuelle Mock-Dateien.
   - **Empirischer Praxis-Beweis:** Läuft stabil mit **700+ exec/s** über 8 Targets und hat bereits autonom **38 echte Crash-JSONs** gefunden!

**Strategischer Beschluss:**  
Wir ersetzen die Fuzzing-Last von Belobog durch **Movy v0.0.4 als Sovereign Primary Engine**. Unsere über 20 Crates werden **nicht verworfen**, sondern gezielt als native Adapter und Mutatoren für Movy adaptiert!

---

## 2. Striktes Datenerhaltungs- & Backup-Gesetz: Schutz aller historischen Funde & Speicher

> [!CAUTION]
> **ABSOLUTES VERBOT DES ÜBERSCHREIBENS ODER LÖSCHENS HISTORISCHER DATEN!**  
> Alle historischen und aktuellen Ergebnisse, `eval.json`-, `eval.jsonl`-Dateien, Crash-JSONs, Typ-Graphen (`meta.json`) und Datenbanken sind unveränderliches Firmeneigentum und müssen vor jeder Konfigurationsänderung additiv gesichert werden.

### 2.1 Unveränderliche Gold-Bestände (Bereits gesichert)
1. **Belobog 38,11 Milliarden MoveVM-Instruktionen:**
   - `archive_gold_20261103/onchain_defi_ptb_222438/eval.jsonl` (**36,38 Mrd. Instruktionen, 26,58 Mio. Seeds, 33.110 Zyklen, `meta.json` 6,76 MB**).
   - `source_navi` (**1,33 Mrd. Instruktionen, 11,15 Mio. Seeds**).
   - `source_suilend` (**57,38 Mio. Instruktionen**).
   - `source_cetus_clmm` (**141,5 Mio. Instruktionen, 15.633+ Seeds**).
   - **115.502 persistierte Queue-Seeds** in `heavy_multitarget/queue` (`89.802`), `source_invariants_1/queue` (`18.539`), `source_invariants_3/queue` (`4.590`), `source_invariants_2/queue` (`2.321`).
2. **Movy v0.0.4 3,28 Millionen Executions & 38 Crash-JSONs:**
   - 26 Crash-JSONs in `/mnt/disks/shadow-data/movy_runs/deepbook/output_latest/crashes/` (inkl. `InfiniteLoopOracle` in `0x2::vec_set:insert:5` und `validate_trader:5`).
   - 12 Crash-JSONs in `/mnt/disks/shadow-data/movy_runs/triplet1_cetus_navi_deepbook/output_latest/crashes/` (inkl. echter 3-Protokoll-Hit `DeepBook x NAVI x Cetus CLMM`).
   - `shadow_unified_graph.sqlite3` (**173 Module, 1.801 Funktionen, 3.204 Call Edges**).
3. **BigQuery & Spanner:**
   - BigQuery `shadow_asi_arch`: `function_defect_eval_space` (**373.740 Zeilen**), `autonomous_bqai_discovery_findings` (**405.312 Zeilen**), `verified_bounties` (**63 Einträge**).
   - Cloud Spanner `shadow1.shadow_unified_graph`: `VerifiedFindings` (**542 Einträge**), `GraphNodes` (**1.670 Einträge**), `GraphEdges` (**1.999 Einträge**).

### 2.2 Automatisches Tar-Archiv vor Movy-Sovereign-Aktivierung
Auf der Master-VM wird vor jeder Adaption ein vollständiges, komprimiertes Backup in `/mnt/disks/shadow-data/backups/gold_backup_pre_movy_pivot_*.tar.gz` abgelegt.

---

## 3. Isolierte Adapter-Struktur: Das Verzeichnis `crates_movy_adapted/`

Um 100%ige Sicherheit und sofortige Fallback-Fähigkeit auf das bisherige System zu garantieren, werden die adaptierten Crates **nicht in bestehende Ordner überschrieben**, sondern in einem dedizierten, isolierten Workspace-Ordner gepflegt:

**Pfad im Repository:** `c:\Users\User\Desktop\Shadow1\crates_movy_adapted\`

```text
crates_movy_adapted/
├── README.md                                 # Architektur, Mapping-Tabelle und Integrations-Guide
├── movy_adapter_flash/                       # Portierung von belobog/src/flash.rs (DeepBook v3 & Cetus Flashloan Wrapper)
├── movy_adapter_sequence/                    # Portierung von belobog/src/sequence.rs (Deep PTB Result-Forwarding Mutator)
├── movy_adapter_dof/                         # Portierung von belobog/src/object_sampler.rs (Dynamic Field & Table Harvester)
├── movy_adapter_smt/                         # Portierung von belobog/src/solver.rs & concolic.rs (cvc5 1.4.2 + Z3 4.11.2 Bridge)
├── movy_adapter_oracles/                     # Native Move Test-Oracles für M1–M8 (Oracle-Lag, Rounding, Share-Inflation)
├── movy_adapter_graph/                       # Synchronisation shadow_unified_graph.sqlite3 -> Kùzu L2, Neo4j L3, Spanner L8
├── movy_adapter_orchestrator/                # Portierung aus rust_controller/ (Kampagnen-Steuerung ohne Docker)
└── tests_ab_comparison/                      # Systematische Benchmark-Suites (Movy + Crates vs. Legacy Belobog)
```

---

## 4. Vollständige Mapping-Tabelle aller 20+ Crates auf Movy v0.0.4

| Original-Crate / Quellpfad | Bisherige Belobog-Funktion | Neue Movy v0.0.4 Sovereign-Funktion (`crates_movy_adapted/`) | Technischer Integrationspunkt in Movy |
| :--- | :--- | :--- | :--- |
| **1. `crates/belobog/src/flash.rs`** | Flashloan-Umschließung für DeepBook v3 & Cetus | **`movy_adapter_flash`**: Schließt Movy-synthetisierte PTBs autonom in `flash_loan` -> [PTB] -> `repay_flash_loan` ein | Speist Movy `M-3` (Cartesian Engine) als pre-/post-Transaction-Hook ein |
| **2. `crates/belobog/src/sequence.rs`** | Multi-Step PTB Mutator mit Result-Forwarding | **`movy_adapter_sequence`**: Erzeugt tiefe 10–15 Command-PTBs mit dynamischem `Result(i) -> Argument(j)` | Erweitert Movys PTB-Generator in `movy-fuzz` |
| **3. `crates/belobog/src/object_sampler.rs`** | DOF/Table Harvester über JSON-RPC | **`movy_adapter_dof`**: Extrahiert Dynamic Fields und Bag-Inhalte live über GraphQL | Füllt Movys `--object-mapping` und `revm` State-DB |
| **4. `crates/belobog/src/solver.rs`** | 16 GB Z3 Concolic Solver Arena | **`movy_adapter_smt`**: Übergibt `TreeTracer`-Branch-Conditions an `cvc5 1.4.2` und `Z3 4.11.2` | Erweitert Movys eingebautes Z3 (`M-7`) um 256-Bit `QF_BV` CryptoMiniSat |
| **5. `crates/belobog/src/concolic.rs`** | 256-Bit U256 Shift-Masken & Pfad-Negation | **`movy_adapter_smt::concolic`**: Berechnet exakte Guard-Inversionen ($B_{\text{guard}} \text{ dom } B_{\text{abort}}$) | Liest Movys Opcode-Trace (`Shl`, `Shr`, `Cast`) direkt aus `TreeTracer` |
| **6. `crates/belobog/src/meta.rs`** | Systempaket-Sync & Type-Graph | **`movy_adapter_graph::type_meta`**: Hält den Multi-Protokoll Producer-Consumer Typgraphen | Speist `movy analysis export-type-graph` |
| **7. `crates/belobog/src/metrics.rs`** | Dual-Flush `eval.json` + `eval.jsonl` | **`movy_adapter_orchestrator::metrics`**: Atomare Telemetrie für Movys LCOV-Bitmap & Execution-Counts | Schreibt Movys Durchsatz (`exec/s`, `hit_count`) nach Prometheus & Spanner |
| **8. `crates/property-backends`** | Formale Spezifikation von Solvenz-Eigenschaften | **`movy_adapter_oracles::solvency`**: Native Spezifikation von $\sum \text{Assets} \ge \sum \text{Shares}$ | Kompiliert in `crates/movy-fuzz/src/oracles/` |
| **9. `crates/property-model`** | Abstrakte Repräsentation von Move-Invarianten | **`movy_adapter_oracles::models`**: Definition der 8 Mathe-Modelle `M1–M8` | Verbindet `movy_pre_*` und `movy_post_*` Hooks |
| **10. `crates/validators`** | Gate A, B & C Validierungslogik | **`movy_adapter_oracles::gate_pipeline`**: Filtert Linter-FPs (Regel 8) und Mocks (Regel 21) | Prüft Movy-Crashes vor der Weiterleitung an `sui-fork-real` |
| **11. `crates/graph-store`** | Abstraktion über Kùzu L2 und Neo4j L3 | **`movy_adapter_graph::store`**: Überträgt Movys SQLite-Graphen verlustfrei in Graph-DBs | Liest `shadow_unified_graph.sqlite3` alle 30s ein |
| **12. `crates/graph-model`** | 8 strukturelle Kantentypen für Move CPG | **`movy_adapter_graph::cpg`**: Mappt `CallsEdge`, `WritesShared`, `TakesCap` | Erweitert Movy-Analysis um W1–W10 Kùzu-Pfade |
| **13. `crates/graph-projection`** | Subgraph-Projektion für Multi-Protokoll-Triplets | **`movy_adapter_graph::projection`**: Filtert die 796 Triplets aus BigQuery | Steuert Movys `--onchains` und `--deploy-at` Listen |
| **14. `crates/evidence-store`** | Persistierung formaler Zeugen ($E_1, E_2$) | **`movy_adapter_oracles::evidence`**: Speichert SMT-Beweise und `TreeTracer`-Traces | Schreibt nach BigQuery `verified_bounties` |
| **15. `crates/replay`** | Synthetisierung ausführbarer PTBs | **`movy_adapter_orchestrator::replay`**: Generiert lesbare PTB-Transaktionen aus Movy-Traces | Führt Gate C Replay auf `sui-fork-real :9002/:9005` aus |
| **16. `crates/campaign-controller`** | Fuzzing-Kampagnen-Steuerung | **`movy_adapter_orchestrator::campaign`**: Steuert parallele Movy-Instanzen über native Prozesse | Ersetzt alte Shell-Skripte durch sauberen Rust-Supervisor |
| **17. `crates/scheduler`** | Multi-Target Zeit-Slicing | **`movy_adapter_orchestrator::scheduler`**: Verteilt die 12 vCPUs dynamisch nach UCB-Score | Priorisiert Movy-Targets mit hoher LCOV-Expansion |
| **18. `crates/model-router`** | Routing zwischen cvc5, Z3 und Sui-Prover | **`movy_adapter_smt::router`**: Weist 256-Bit Shifts cvc5 zu und Invarianten Boogie | Direkte Kopplung an Movys Abort-Handler |
| **19. `crates/context-builder`** | Zusammenstellung von Objekt- und Typ-Zuständen | **`movy_adapter_dof::context`**: Bereitet In-Memory-State für Movys `vm.store` vor | Hydriert Movy vor dem Fuzzing mit realen Wallets |
| **20. `crates/capability-registry`** | Katalog privilegierter Capabilities | **`movy_adapter_oracles::capabilities`**: Erkennt `AdminCap`, `TreasuryCap`, `TradeCap` | Erkennt Exfiltrationspfade via Movys Call-Graph |
| **21. `crates/observability`** | Prometheus & OpenTelemetry Exporter | **`movy_adapter_orchestrator::metrics_exporter`**: Exportiert Movys Executions und Gas-Profile | Speist Cloud Monitoring (`otelopscol` PID 364512) |
| **22. `rust_controller/src/storage_router.rs`** | Zero-Copy `/dev/shm` & LMDB Bridge | **`movy_adapter_orchestrator::ipc_bridge`**: Latenzfreier Datenaustausch via `/dev/shm/shadow_ipc` | Verbindet Movy mit `sui-fork-real` und Spanner |

---

## 5. A/B-Vergleichs- & Validierungsplan (Empirischer Beweis)

Um zweifelsfrei zu beweisen, dass das System mit **Movy Sovereign Core + 20 adaptierten Crates** überlegen ist, wird ein strenger A/B-Benchmark gefahren:

1. **Baseline A (Historischer Belobog-Stand):**
   - Reproduktion aller 6 kritischen Fundklassen aus `docs/20` (`checked_shlw` Q64.64 Overflow, Oracle-Lag, Cross-Pool Flashloan Receipt Spoofing, CLMM Sqrt-Price Underflow, cToken Rounding Micro-Drain, View-State Mutation Drain).
2. **Kandidat B (Movy v0.0.4 Sovereign Core + `crates_movy_adapted`):**
   - Muss alle 6 `docs/20`-Fundklassen in **< 50% der Zeit** reproduzieren.
   - Muss **mindestens 3 zusätzliche Multi-Protokoll-Zero-Days** über Invarianten-Konjunktionen ($I_1 \land I_2$) finden, die Belobog wegen fehlender Opcode-Traces und MDBX-Restriktionen nicht aufdecken konnte.
   - Muss auf `sui-fork-real :9002` (Checkpoint 339738000) und `:9005` (Checkpoint 341905794) einen verifizierten Netto-Profit $E_{\text{anom}} > \$100\text{ USD}$ nachweisen.

---

## 6. Notfall- & Fallback-Garantie

Sollte Movy in einer unerwarteten Edge-Case-Situation ein unerklärliches Verhalten zeigen:
- Alle bisherigen Belobog-Binaries (`/usr/local/bin/belobog`), Skripte und die 115.502 Queue-Seeds bleiben auf `/mnt/disks/shadow-data/belobog_runs/` und im Gold-Archiv **100% unberührt und intakt**.
- Durch einfaches Starten von `/usr/local/bin/belobog` kann das bisherige System in weniger als 10 Sekunden wieder hochgefahren werden.
- Es gibt **keinen Vendor-Lock-in** und **keine Einbahnstraße**: Die Architektur ist modular, reversibel und fehlertolerant aufgebaut.
