# 05: RUST MODULES, CRATES & MOVY-ADAPTED ISOLATION ARCHITECTURE

**Project SHADOW — Rust-Architektur, Crates-Inventar & Movy-Adaptions-Plan**  
**Stand:** 05.11.2026

---

## 🧭 EINLEITUNG (ZWECK, KONTEXT & ZUSAMMENFASSUNG)

Dieses Dokument katalogisiert die gesamte Rust-Modul- und Crate-Landschaft: die 21 Module im `shadow-rust-controller`, die 16 Spezial-Crates in `Shadow1/crates/`, die 7 Spezial-Erweiterungen in `belobog/crates/` und die 7 isolierten Adapter-Crates in `crates_movy_adapted/`.
Verknüpft mit der Master-Synthese in [`00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/`](./00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) und [`Shadow1/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md).

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `view_file` (StartLine/EndLine) in das gesuchte Kapitel:
>
> - **1. Übersicht der Rust-Komponenten** (Zeilen 28–42)
> - **2. Der zentrale Rust-Controller (`Shadow1/rust_controller/`)** (Zeilen 43–71)
> - **3. Die 16 Spezial-Crates in `Shadow1/crates/`** (Zeilen 72–94)
> - **4. Die 7 Spezial-Crates in Belobog (`upstream_frameworks/belobog/crates/`)** (Zeilen 95–108)
> - **5. Das isolierte Depot: `crates_movy_adapted/` (Sovereign Core Transition)** (Zeilen 109–115)
>   - **Zuordnungs-Tabelle der portierten Module (`docs/69`):** (Zeilen 116–126)

---

## 1. Übersicht der Rust-Komponenten

```
+-------------------------------------------------------------------------------------------------+
|                                    PROJECT SHADOW RUST-ÖKOSYSTEM                                |
+-------------------------------------------------------------------------------------------------+
| 1. Shadow1/rust_controller/ (21 Module)   ──► Zentraler nativer Controller (/usr/local/bin)     |
| 2. Shadow1/crates/ (16 Crates)            ──► Mathematische & topologische Spezial-Bibliotheken |
| 3. belobog/crates/ (7 Spezial-Crates)     ──► Belobog Fuzzer-Erweiterungen (ISSTA'26 Patch)     |
| 4. crates_movy_adapted/ (Isoliertes Depot)──► Portierung für Movy Sovereign Core (Zero-Risk)    |
+-------------------------------------------------------------------------------------------------+
```

---

## 2. Der zentrale Rust-Controller (`Shadow1/rust_controller/`)

- **Binärdatei:** `/usr/local/bin/shadow-rust-controller` (PID 4004101).
- **Quellcode:** `/mnt/disks/shadow-data/Shadow1/rust_controller/`
- **Die 21 Kern-Module in `src/`:**
  1. `main.rs`: Entry-Point und CLI-Dispatcher (`daemon`, `run-triplet`, `status`, `verify-gate`).
  2. `lib.rs`: Öffentliche API und Trait-Exposition.
  3. `telemetry.rs`: Hardware- und Prozessüberwachung (`ps aux`, `free -h`, RSS-Tracking).
  4. `adaptive_controller.rs`: Dynamische CPU-/Memory-Regulierung bei Ressourcen-Spitzen.
  5. `ipc.rs`: Zero-Copy Shared-Memory Kommunikation via `/dev/shm/shadow_ipc/`.
  6. `mdbx_store.rs`: Ultra-schnelle Key-Value Persistenz mit `libmdbx` (< 5 µs).
  7. `scheduler.rs`: Multi-Protokoll Prioritäts-Scheduler.
  8. `markov_engine.rs`: Implementierung der 9-Zustands-Markov-Kette ($S_0 \dots S_8$).
  9. `triplet_router.rs`: Zuweisung der 796 validen Triplets an Belobog und Movy.
  10. `witness_injector.rs`: Rückinjektion von SMT `SAT`-Witnesses in die Fuzzer-Queues.
  11. `gate_evaluator.rs`: Sequentielle Prüfung von Gate A, Gate B, Gate D und Gate C.
  12. `circuit_breaker.rs`: Verifikation gegen on-chain Notfallpausen und Admin-Locks.
  13. `replay_parallax.rs`: Automatisierte PTB-Ausführung auf `sui-fork-real :9002/:9005`.
  14. `storage_router.rs`: Synchronisation zu BigQuery, Spanner, Kùzu und Neo4j.
  15. `metrics_collector.rs`: Prometheus Metrik-Aggregation für Port 9100.
  16. `spanner_client.rs`: Transaktionaler ISO-GQL Client für Cloud Spanner.
  17. `bigquery_client.rs`: Streaming-Insert Client für `shadow_asi_arch`.
  18. `neo4j_client.rs`: Bolt-Protokoll-Client für Neo4j L3.
  19. `kuzu_client.rs`: C-API Bindings für Kùzu Embedded L2.
  20. `types.rs`: BCS- und Move-Typdefinitionen (`ruint::aliases::U256`, $Q64.64$).
  21. `errors.rs`: Präzises Fehler-Handling ohne Panic im Hot Path.

---

## 3. Die 16 Spezial-Crates in `Shadow1/crates/`

Liegen auf Disk unter `/mnt/disks/shadow-data/Shadow1/crates/`:

1. **`graph-store`:** Kùzu L2 CPG-Wrapper und Indizierung der 8 Kantentypen.
2. **`capability-registry`:** Verwaltung von `AdminCap`, `TradeCap` und Signer-Rechten.
3. **`observability`:** OpenTelemetry Tracing und LCOV Shared-Memory Anbindung.
4. **`search-planner`:** A*-Pfadsuche über den Dual-Graph zur Exploit-Synthese.
5. **`domain`:** Move-Domänenwissen, Coin-Typen (`SUI`, `USDC`, `CETUS`, `NAVX`) und Decimal-Skalierung.
6. **`context-builder`:** Synthese von PTB-Befehlsketten mit Result-Forwarding (`Argument::Result`).
7. **`replay`:** PARALLAX Replay-Harness für RocksDB Checkpoints.
8. **`campaign-controller`:** Kampagnen-Steuerung über die 3-Tier Triplet-Matrix.
9. **`ptb-mutator`:** Multi-Step PTB Mutator für komplexe DeFi-Kaskaden.
10. **`concolic-tracer`:** Branch-Distance und Path-Constraint Extraktor.
11. **`smt-encoder`:** Übersetzung von Move-Bytecode Opcodes in 256-Bit `QF_BV` SMT-LIB2.
12. **`state-sampler`:** Dynamischer DOF/Table State-Sampler aus dem Mainnet.
13. **`oracle-verifier`:** Orakel-Invarianz-Prüfung und Timestamp-Desync Detektor.
14. **`decompiler-bridge`:** Revela und MoveScanner AST-Parser.
15. **`telemetry-exporter`:** Zero-Allocation Prometheus Exporter.
16. **`macro-orchestrator`:** Makro-Filterung $4.096 \to 373.740 \to 796$.

---

## 4. Die 7 Spezial-Crates in Belobog (`upstream_frameworks/belobog/crates/`)

Unsere 7 Rettungs-Patches, die Belobog von 3 % CPU und 82.336 Aborts befreit haben:

1. **`object_sampler.rs` (DOF/Table Harvester):** Extrahiert Dynamic Fields und Tables live aus dem RPC/Fork.
2. **`flash.rs` (DeepBook v3 & Cetus Flash-Loan Wrapper):** Bietet 10 DeFi-Oracles ohne `-n` Flag.
3. **`sequence.rs` (Multi-Step PTB Sequence Mutator):** Erlaubt Result-Forwarding zwischen Befehlen.
4. **`solver.rs` (16 GB Z3 Arena Bounds):** Verhindert OOM-Kills durch strikte 16 GB Speichergrenzen.
5. **`concolic.rs` (256-Bit `QF_BV` Bitmasken):** Eliminiert Z3-Crashes bei U256-Shifts.
6. **`meta.rs` (Systempaket-Sync & Hot-Potato-Matrix):** Synchronisiert Bytecode v6 Pakete `0x1`, `0x2`, `0x3`.
7. **`metrics.rs` (Dual-Flush):** Schreibt atomar alle 10 Zyklen sowohl `eval.jsonl` als auch `eval.json`.

---

## 5. Das isolierte Depot: `crates_movy_adapted/` (Sovereign Core Transition)

Um die Überlegenheit von Movy v0.0.4 mit unseren 20+ Crates zu kombinieren, **ohne den laufenden Belobog-Code anzutasten oder zu gefährden**, wurde folgendes isoliertes Verzeichnis auf dem Laptop eingerichtet:

- **Lokaler Pfad:** `c:\Users\User\Desktop\Shadow1\crates_movy_adapted\`
- **Sicherheits-Garantie:** Alle Dateien in `crates/` und `upstream_frameworks/belobog/` bleiben **100 % unverändert**. Bei Problemen ist der sofortige Rollback garantiert!

### Zuordnungs-Tabelle der portierten Module (`docs/69`):
| Quell-Modul | Ziel in `crates_movy_adapted/` | Adaption für Movy v0.0.4 |
| :--- | :--- | :--- |
| `belobog/crates/belobog/src/flash.rs` | `movy_flash_wrapper/` | Bindung an Movys `--deploy-at` und In-Memory `vm.deal`. |
| `belobog/crates/belobog/src/sequence.rs` | `movy_sequence_mutator/` | Kopplung an Movys `--object-mapping` Multi-Protokoll Matrix. |
| `belobog/crates/belobog/src/object_sampler.rs` | `movy_dynamic_field_sampler/` | Direkte GraphQL-Extraktion statt langsamer LMDB-Abfragen. |
| `belobog/crates/belobog/src/solver.rs` | `movy_dual_solver_bounds/` | Dual-Solver Racing mit `cvc5 1.4.2` + `Z3 4.11.2`. |
| `belobog/crates/belobog/src/concolic.rs` | `movy_qfbv_shift_masks/` | Native 256-Bit Bitvektoren für Movys `TreeTracer`. |
| `belobog/crates/belobog/src/meta.rs` | `movy_meta_graph_preserver/` | Synchronisation mit `shadow_unified_graph.sqlite3`. |
| `belobog/crates/belobog/src/metrics.rs` | `movy_metrics_dual_flush/` | Atomarer Flush für Movys LCOV Coverage-Bitmaps. |

