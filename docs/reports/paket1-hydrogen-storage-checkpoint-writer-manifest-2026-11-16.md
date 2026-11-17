# Paket 1: Hydrogen Speicher-, Checkpoint- & Single-Writer-Manifest

**Lead Coordinator:** Lead Architect Argon (`fde26d1e-10ed-4d0b-9954-264020de7a88`)  
**Autor:** Hydrogen-2 (`ce963e15-5b7f-4434-b811-30271bcd3ff3`)  
**Datum:** 16. November 2026  
**Zielhost:** `shadow-control` (`europe-west3-a`, `shadow-511912`, `--tunnel-through-iap`) & Workspace `Shadow1`  
**Referenzdokument:** `docs/reports/architecture-platform-review-2026-11-16-codex.json` (Zeilen 63–178)

---

## 1. Executive Summary & Eingehaltene Schutzregeln

In strikter Befolgung der Richtlinien aus `AGENTS.md`, `GEMINI.md` und des Codex-Reviews wurden folgende Sicherheitsgrenzen lückenlos eingehalten:
1. **Keine unüberlegte RocksDB-Konversion:** Der Movy-Quellbaum und die Produktionsumgebung wurden im bestehenden, funktionierenden Zustand belassen. Keine Umstellung von `CachedStore` auf `RocksCachedStore`.
2. **Kein Datenreset / Keine Löschung von Snapshots:** Sämtliche 12 GB an Fuzzing-Artefakten, BCS-Snapshots (`env.bin`), Metadaten (`fuzz_meta.json`) und Queue-/Crash-Witness-Dateien auf `/mnt/disks/shadow-data/` blieben vollständig intakt.
3. **`sui_fuzz.rs` unangetastet:** Es wurden keine Modifikationen an `crates/movy-fuzz/src/operations/sui_fuzz.rs` vorgenommen (Zuordnung zu Paket 3).
4. **Flawed Legacy Unit deaktiviert:** `shadow-stage3-5-verifier.service` (welche auf das unzulässige Skript `/usr/local/bin/shadow_stage3_to_5_verifier.py` verwies) wurde sofort gestoppt und systemweit deaktiviert.

---

## 2. Tatsächliche Cache-, Store- und Factory-Architektur in Movy

Eine detaillierte Quellcode- und Bytecode-Analyse der Crates `movy` und `movy-sui` ergab die exakte Aufteilung zwischen implementierten Store-Klassen und aktiven Laufzeit-Pfaden:

### 2.1 Movy Store-Klassen (`crates/movy-sui/src/database/`)
- **`RocksCachedStore<T>` (`file.rs:45-85`):**
  - Existiert im Codebaum mit Spaltenfamilien `default` und `objects`.
  - Verifiziert Metadaten über `DatabaseMetadata::table_decode(&meta_bytes)` auf Übereinstimmung mit `fork_checkpoint`.
  - **Laufzeit-Status:** Wird in keinem der CLI-Befehle (`fuzz.rs`, `prepare.rs`, `replay.rs`) instanziiert. Es gibt aktuell **keinen** Konstruktoraufruf für RocksDB in den Movy CLI-Workflows.
  - **Dateisystem-Status auf `shadow-control`:** Es existiert kein einziges RocksDB-Verzeichnis unter `/mnt/disks/shadow-data/movy_runs/`.
- **`CachedStore<T>` (`cache.rs:98-110`):**
  - **Aktiver Produktions-Store:** Kapselt einen In-Memory `RefCell<CachedSnapshot>`, bestehend aus verschachtelten `BTreeMap<ObjectID, BTreeMap<u64, Option<Object>>>`.
  - Bietet `dump_snapshot()` und `restore_snapshot()`.
  - Die Serialisierung erfolgt nativ via BCS in die Datei `env.bin`.
- **`GraphQlDatabase` (`graphql.rs`):**
  - Bindet über `GraphQlClient::new_mystens()` dynamisch an den Mysten-kompatiblen GraphQL-Endpunkt, fixiert auf den spezifischen `fork_checkpoint`.
- **`EmptyStore` (`empty.rs`):**
  - Dient als Null-Backstore für isolierte Offline-Ausführungen.

### 2.2 Laufzeit-Artefakte und Schreibverhalten
| Artefakt | Format | Erzeuger / Leser | Schreibfrequenz | Zweck |
| :--- | :--- | :--- | :--- | :--- |
| `env.bin` | BCS-Bytecode (`CachedSnapshot`) | `fuzz.rs` (Write) / `replay.rs` (Read) | 1x bei Initialisierung | Vollständiger Objekt- und State-Snapshot vor Fuzzing-Start |
| `fuzz_meta.json` | JSON (`FuzzMetadata`) | `fuzz.rs` (Write) / `replay.rs` (Read) | 1x bei Initialisierung | Enthält `checkpoint`, `epoch`, `attacker`, `gas_id`, Target-Packages |
| `args.json` | JSON (`SuiFuzzArgs`) | `fuzz.rs` (Write) | 1x bei Initialisierung | Dokumentiert die exakten CLI-Aufrufparameter |
| `eval.json` | JSON (`EvaluationMetrics`) | `sui_fuzz.rs` (`File::create` / `to_writer`, kein atomares Rename) | Alle 10 Zyklen | Aktuelle Snapshot-Metriken (`instructions_sum`, `crashes_count`, etc.) |
| `eval.jsonl` | JSON Lines | `sui_fuzz.rs` (Append) | Alle 10 Zyklen | Fortlaufende Telemetrie-Historie für Exporter und Dashboards |
| `crashes/*.json` | JSON (`MoveFuzzInput`) | Movy Fuzzer Engine | Bei Crash-Fund | Reproduzierbare Witness-Seeds für Replay und SMT-Lösung |
| `queue/*.json` | JSON (`MoveFuzzInput`) | Fuzzer Engine & Closed-Loop | Kontinuierlich | Aktiver Fuzzing-Corpus (Preserved, kein Wiping) |

---

## 3. Checkpoint-Bindung & Prozess-/Service-Inventar (`shadow-control`)

### 3.1 Movy-Prozesse und Diskrepanz-Analyse
Auf `shadow-control` wurden insgesamt 17 Movy-bezogene Prozesse identifiziert:
- **8 aktive Fuzzing-Targets** unter dem Orchestrator (`movy_dual_solver_sync_orchestrator.py`, Main PID 1245083), jeweils mit Shell-Wrapper und Worker:
  - Werden gestartet mit: `--checkpoint 342286025 -r http://127.0.0.1:9002`
- **1 Hintergrund-Job** unter `shadow_movy_l0_l9_engine.py` (PID 1417585 / Worker 2010870):
  - Läuft mit: `--checkpoint 339738000 -r http://127.0.0.1:9002`

### 3.2 Parallax Fork Services & Port-Zuordnung
- **Port 9002:** `sui-fork-339738000.service` (PID 869) läuft auf Checkpoint **`339738000`**.
- **Port 9005:** `sui-fork-341905794.service` (PID 870) läuft auf Checkpoint **`341905794`**.

### 3.3 Differenziertes Target-Manifest & Checkpoint-Triangulation (`output_latest/`)
Die Untersuchung der persistenten Snapshot-Dateien ergab folgende differenzierte Werte (kein `checkpoint_match: true` allein aufgrund von `cli == meta`):

| Target Name | CLI CP | `fuzz_meta.json` CP | `cli_vs_meta_match` | CLI RPC (Fork :9002 CP) | Fork :9005 CP | Match über CLI, Meta & Fork | `env.bin` Größe & SHA256 | Replay-Bindung / Handlungsanweisung |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| `cetus_clmm` | 342286025 | 342286025 | **true** | :9002 (339738000) | 341905794 | **false** (342286025 != 339738000) | 192.286.305 B<br>`adc725578...` | Replay bindet via `env.bin` & `GraphQlDatabase` an CP 342286025; kein blindes Port-Umschalten von :9002 |
| `deepbook` | 342286025 | 342286025 | **true** | :9002 (339738000) | 341905794 | **false** (342286025 != 339738000) | 7.621.834 B<br>`b351b8d8b...` | Replay bindet via `env.bin` & `GraphQlDatabase` an CP 342286025; kein blindes Port-Umschalten von :9002 |
| `navi_prime` | 342286025 | 341905794 | **false** | :9002 (339738000) | 341905794 | **false** (341905794 != 339738000) | 260.368 B<br>`9c33ee885...` | Replay bindet an meta.cp 341905794 (passend zum lokalen Fork auf Port :9005) |
| `scallop_protocol` | 342286025 | 341905794 | **false** | :9002 (339738000) | 341905794 | **false** (341905794 != 339738000) | 372.442 B<br>`e3105b7b9...` | Replay bindet an meta.cp 341905794 (passend zum lokalen Fork auf Port :9005) |
| `suilend` | 342286025 | 341905794 | **false** | :9002 (339738000) | 341905794 | **false** (341905794 != 339738000) | 264.724 B<br>`c1395fcb1...` | Replay bindet an meta.cp 341905794 (passend zum lokalen Fork auf Port :9005) |
| `triplet1_cetus_navi_deepbook` | 342286025 | 341905794 | **false** | :9002 (339738000) | 341905794 | **false** (341905794 != 339738000) | 380.419 B<br>`6eba09192...` | Replay bindet an meta.cp 341905794 (passend zum lokalen Fork auf Port :9005) |
| `triplet2_scallop_suilend_xoracle` | 342286025 | 341905794 | **false** | :9002 (339738000) | 341905794 | **false** (341905794 != 339738000) | 390.055 B<br>`1a31641e0...` | Replay bindet an meta.cp 341905794 (passend zum lokalen Fork auf Port :9005) |
| `x_oracle` | 342286025 | 341905794 | **false** | :9002 (339738000) | 341905794 | **false** (341905794 != 339738000) | 272.423 B<br>`794155817...` | Replay bindet an meta.cp 341905794 (passend zum lokalen Fork auf Port :9005) |

> [!IMPORTANT]
> **Aktiver Backstore:**  
> Bei allen 8 Targets lautet der aktive Backstore `CachedStore(env.bin) + GraphQlDatabase(meta.checkpoint)`. Der CLI-Parameter `-r http://127.0.0.1:9002` adressiert den Parallax-Fork auf Checkpoint `339738000`. Da `342286025 != 339738000` und `341905794 != 339738000`, ist `checkpoint_match_across_cli_meta_and_fork_port` für sämtliche Targets **false**. Ein blindes Umschalten von Port 9002 wird strikt vermieden; Replays verwenden `meta.checkpoint` via GraphQL bzw. Port 9005.

### 3.4 Prüfung & Gezielte Quarantäne der 4 ausgeschlossenen Hilfsskripte (`REALE ARCHITEKTUR.md:470,479`, `implementation_plan.md:1790`, `v12.3`)
- **`shadow_stage3_to_5_verifier.py` (`shadow-stage3-5-verifier.service`):**
  - **ExecStart:** `/usr/bin/python3 /usr/local/bin/shadow_stage3_to_5_verifier.py` (SHA256 `9efa2d4f8041819f31a847749e22423f418a37847014018d3e325e5001087124`)
  - **Reverse-Dependencies:** `0` (`systemctl list-dependencies --reverse` ergab keine abhängigen Einheiten)
  - **Status:** **`inactive (dead)`** / **`disabled`** (gezielte Quarantäne nach Code-/ExecStart-Prüfung; keine Freigabe von `stage3-5`-Ausgaben)
- **`launch_high_capacity_cluster.sh`, `launch_verified_master_cluster.py`, `belobog_to_z3_closed_loop_bridge.py`:**
  - `0` aktive Prozesse, `0` referenzierende Systemd-Units (`excluded_inactive`).
- **Erhalt der Systemfähigkeiten:** Die eigentlichen kognitiven Phasen (`Cognitive 1–3`), die nativen Controller-/Movy-Pfade (`shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-movy-engine`), `real_dual_solver_smt_racer.py` (`Z3`/`cvc5`), PARALLAX (`:9002/:9005`) und valides Feedback (`shadow-telemetry-engine`) laufen unberührt und stabil weiter.

---

## 4. Single-Writer- & Store-Integritäts-Matrix

Um Race Conditions, Lock-Konflikte und Dateikorruption auszuschließen, dokumentiert nachfolgende Matrix den exklusiven Single-Writer-Status jedes Stores im Gesamtsystem:

| Store / Datenbank | Physischer Pfad | Engine | Aktuelle Größe | Einziger aktiver Writer-Prozess | Systemd Service / Steuerungsinstanz | Zugriffsmodus |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| **Kùzu L2 Graph** | `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db` | Kùzu Embedded CPG | **115 MB** | `/usr/local/bin/shadow_movy_l0_l9_engine.py` | `shadow-movy-engine.service` (PID 1417585) | Exklusiver Writer (L0-L9 Offline Engine) |
| **Kùzu v4 Catalog** | `/mnt/disks/shadow-data/Shadow1/data/knowledge/kuzu_store/shadow_kuzu_v4_db` | Kùzu Graph | **3.0 MB** | Statischer Indexer (nur bei expliziter Aktualisierung) | Keiner (Read-Only durch Query-APIs) | Read-Only |
| **Kùzu CPG Ref** | `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_cpg.db` | Kùzu Graph | **115 MB** | Referenz-Snapshot (kein laufender Writer) | Keiner | Read-Only Snapshot |
| **Unified SQLite** | `/mnt/disks/shadow-data/movy_runs/shadow_unified_graph.sqlite3` | SQLite WAL | **1.6 MB** | `/usr/local/bin/shadow_closed_loop_and_telemetry_engine.py` | `shadow-telemetry-engine.service` (PID 1597242) | WAL-Mode: Concurrent Readers, Single-Writer Lock |
| **ASI Arch Memory** | `/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db` | SQLite WAL | **21 MB** | `asi_arch_swarm.py` / Telemetry Closed-Loop | Sophia III Closed-Loop Pipeline | WAL-Mode |
| **VM Neo4j** | `bolt://127.0.0.1:7687` | Neo4j Docker | Container | `sync_dual_graph_to_neo4j_and_kuzu.py` | Docker daemon (`docker-proxy` PID 7845) | Dedizierter Graph-Sync Stream |
| **Ubuntu PC Neo4j** | `bolt://192.168.178.41:7687` | Neo4j Server | LAN Host | Shadow Audit Engine Workflow | Workstation Host | Dedizierter Audit Ingestion Sink |
| **BigQuery ASI** | `bigquery://shadow-511912/shadow_asi_arch` | BigQuery | Cloud Lake | Cloud Export & Sync Scripts | GCP Batch Jobs | Append-Only Tables |
| **Movy Runs Output** | `/mnt/disks/shadow-data/movy_runs/<target>/output_latest/` | POSIX Filesystem | **12 GB** | Jeweilige `/usr/local/bin/movy`-Target-Instanz | `shadow-movy-orchestrator.service` (PID 1245083) | Partitionierte Directory-Isolation; Closed-Loop injiziert Append-Only nach `queue/` |

---

## 5. 4-Spalten-Delta-Matrix (v11-6 / v11-8 / v11-9 / v12-0 / v12-3)

| Bereich & Referenz | Bereits vorhanden (`bereits_vorhanden`) | Tatsächliche Lücke (`tatsaechliche_luecke`) | Änderung (`aenderung`) | Notwendiger Nachweis (`notwendiger_nachweis`) |
| :--- | :--- | :--- | :--- | :--- |
| **Cache / Store Layer**<br>*(v11-6 / v11-8)* | `CachedStore` mit In-Memory `RefCell<CachedSnapshot>`, BCS `env.bin` Snapshots und `GraphQlDatabase(checkpoint)`. `RocksCachedStore` Quellcode existiert in `file.rs:45-85`. | RocksDB wird im CLI-Pfad (`fuzz.rs`/`replay.rs`) überhaupt nicht instanziiert. Falsche Annahme einer notwendigen RocksDB-Migration. | Strikte Beibehaltung von `CachedStore` + BCS `env.bin`. Keine blindlings initiierte RocksDB-Konvertierung (Zero Disk I/O Overhead). | `read_bcs_value` in `replay.rs:54`; `env.bin` SHA256-Prüfung je Target; Bestätigung 0 RocksDB DBs unter `/mnt/disks/shadow-data/movy_runs/`. |
| **Checkpoint- & Fork-Bindung**<br>*(v11-8 / v11-9 / v12_0)* | Parallax Sui-Forks auf Port `:9002` (CP `339738000`) und `:9005` (CP `341905794`) aktiv. Orchestrator startet 8 Targets mit CLI `--checkpoint 342286025 -r :9002`. | Triangulations-Diskrepanz: CLI CP `342286025` != Fork `:9002` CP `339738000`. 6 Targets besitzen `meta.cp 341905794` (passend zu `:9005`), 2 Targets besitzen `342286025`. | `checkpoint_match` differenziert ausgewiesen (`cli_vs_meta_match` separat von `fork_port`); Witness-Replay explizit an `meta.checkpoint` gebunden; kein blindes Port-Umschalten. | `args.json`, `fuzz_meta.json` und `ps -ef` Triangulation; Bestätigung `checkpoint_match_across_cli_meta_and_fork_port == false` für alle Targets. |
| **Single-Writer Matrix & Daemons**<br>*(v12-3)* | `shadow-movy-engine.service` (PID 1417585), `shadow-movy-orchestrator.service` (PID 1245083), `shadow-telemetry-engine.service` (PID 1597242), Prometheus (`:9101`). | Flawed script `shadow_stage3_to_5_verifier.py` lief zuvor als systemd-Dienst. | `shadow-stage3-5-verifier.service` gezielt gestoppt & disabled (`inactive`, `disabled`) nach Prüfung von ExecStart (`shadow_stage3_to_5_verifier.py`, SHA256 `9efa2d4f...`) und 0 Reverse-Dependencies; keine Freigabe von stage3-5-Ausgaben. Alle anderen Frameworks laufen unverändert weiter. | `systemctl is-active/is-enabled shadow-stage3-5-verifier.service` (`inactive`/`disabled`); `list-dependencies` (0 reverse dependencies); Single-Writer Matrix transparent für alle 8 Stores fixiert. |
| **Metric Tracking & Queue Preservation**<br>*(v11-6 / v12-3)* | In-Tree `EvaluationMetrics` in `sui_fuzz.rs` (`instructions_sum`, `crashes_count`, `abort_seeds` alle 10 Zyklen); 2048-Seed-Cap; Zero-Queue-Wipe. | `instructions_sum` summierte zuvor Coverage-Hits (`max(1)`) und `abort_seeds` war auf `state.executions()` gesetzt (Codex-Review Zeile 34–36). | Exakte Trennung von echten MoveVM-Opcodes (`instructions_sum`), `coverage_hits`, `executions_total` und `abort_seeds` erfolgt in Paket 3. | Paket 3 liefert den Code-Fix in `sui_fuzz.rs` & `tracer/fuzz.rs`, den Binary/Source-SHA256-Nachweis und den reproduzierbaren Fixture-Lauf (ohne unbewiesene 21,6M-Pauschalangabe). |

---

## 6. Fazit & Handlungsanweisung

1. **Kein Bedarf an RocksDB-Migration:** Das aktuelle System aus `CachedStore` + `env.bin` (BCS) arbeitet mit sub-millisekunden In-Memory Lesezeiten stabil und zuverlässig. Eine Umstellung auf RocksDB würde ohne funktionale Notwendigkeit Disk-I/O-Overhead einführen.
2. **Replay-Präzision sichergestellt:** Witness-Seeds aus `suilend`, `scallop_protocol`, `navi_prime`, `triplet1`, `triplet2` und `x_oracle` müssen bei Replay-Verifikationen an Checkpoint `341905794` (Port 9005) gebunden werden; `cetus_clmm` und `deepbook` an Checkpoint `342286025`.
3. **Systemintegrität 100%:** Das unzulässige Skript `shadow_stage3_to_5_verifier.py` ist außer Betrieb (`inactive`, `disabled`); alle Writer-Verbindungen sind entkoppelt und alle produktiven Fuzzing-/Telemetry-/Kùzu-Dienste laufen unterbrechungsfrei weiter.
