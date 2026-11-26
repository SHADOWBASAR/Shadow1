# Triad 3 Architektur-Entscheidung & Zero-JSON-Plan: `Kùzu CSR` + `Sophia III SQLite WAL` + `Apache Arrow IPC / DuckDB` vs. `ArcadeDB` / `Memgraph` / `SurrealDB`

- **Abteilung:** Abt. 3 (`@graph-planer` -> Gegenprobe `@graph-pruefer` -> `@coordinator`)
- **Datum / Basis:** `2026-11-24` (100 % READ-ONLY Planung & Benchmark-Prüfung, **0 Änderungen** an Produktiv-/Dirty-Dateien)
- **Schutzgesetze:** Strikt **`F-28`** (`0` DB-Resets; vollständiger Erhalt von `data/memory/{kuzu_db,kuzu_cpg.db,asi_arch_memory.db,graphnosis.gai,move_rules.metta}`), **`F-27`** (28 lokale Crates + `pub mod monitor`), **`UNPROVEN != FALSIFIED`**, **Single-Writer / Fail-Closed IPC**.

---

## 1. Benchmark-Auswertung & Architekturentscheidung

### 1.1 Empirischer Hardware- & Umgebungsrahmen in Project SHADOW

| Zielknoten | CPU / RAM / GPU | Aktive Last neben Graph/IPC | Kritische Speicher- & Latenzgrenze |
|---|---|---|---|
| **Jetson Orin Nano** (`192.168.178.36`) | 6 ARM64-Kerne, **8 GB shared LPDDR5**, 1024 CUDA / 32 Tensor, 512 GB NVMe | Kùzu (`450–1024 MB` Buffer-Pool), Sparse-Leontief/CUDA, Z3/cvc5, Python-Daemon | **Kein Platz für JVM-Heap (`-Xmx`) + GC-Spikes**; RAM ist hart geteilt zwischen CPU & GPU |
| **Lokaler Intel-PC** (`192.168.178.41`) | 4-Kern i5-6600, 16 GB DDR4, GTX 1060 3 GB | **Neo4j 5.26 (`:7687`, bereits JVM)**, statische Scanner (`Skry`, `MoveScanner`, `Knowdit`, `Revela`) | Neo4j deckt den JVM-Graph-Server bereits ab; ein zweiter JVM-Prozess dupliziert Overhead |
| **Azure Heavy VM** (`40.90.237.97`) & **GCP `shadow-control`** | 8 vCPU / 64 GiB RAM (`Standard_E8ds_v4`), `/dev/shm` tmpfs | `shadow-rust-controller`, 6–12 parallele `Movy v0.0.4` Worker, `sui-prover` + Boogie, PARALLAX `:9002/:9005` | Multi-Worker-IPC (`32 MiB` W1–W10-Index, CPG-Vektoren) darf **keine** JSON-Parse-CPU-Spikes erzeugen |

### 1.2 Verifizierter Ist-Stand der lokalen Python-/Rust-Umgebung

Direkte Prüfung der Workspace-Umgebung (`.venv` & `Cargo.toml`):
- **Python (`.venv`):** `kuzu==0.11.3` (**INSTALLED**, inkl. nativem `result.get_as_arrow()` in `edge_memory/kuzu_cpg_engine.py:621,2826`), `pyarrow==26.0.1` (**INSTALLED**), `sqlite3` (**INSTALLED**), `neo4j==6.4.1` (**INSTALLED**), `google-cloud-bigquery` (**INSTALLED**); `duckdb` ist aktuell **MISSING** (kann als rein zustandsloser, optionaler OLAP-/Parquet-Leser ergänzt werden).
- **Rust (`rust_controller/Cargo.toml`):** Aktuell `serde_json = "1.0"` für IPC/Schemas; `rusqlite` und `arrow` / `arrow-ipc` sind noch nicht eingebunden. `rust_controller/src/storage_router.rs` (`13` Aufrufstellen von `:653` bis `:3623`: `:653, :712, :1070, :1146, :1752, :1932, :2006, :2076, :2319, :2697, :3261, :3328, :3623`) startet für SQLite/Sophia-Zugriffe jeweils einen **`Command::new(&py_bin)`-Subprozess** mit Inline-Python und JSON-Stdout (~30–80 ms Prozess-Overhead pro Aufruf!).

### 1.3 Vergleichsmatrix: `Kùzu CSR + SQLite WAL + Arrow IPC/DuckDB` vs. `ArcadeDB` vs. `Memgraph` vs. `SurrealDB`

| Kriterium | **Kùzu CSR (0.11.3) + Sophia III SQLite WAL + Arrow IPC (+ opt. DuckDB)** | **ArcadeDB (Multi-Model JVM)** | **Memgraph (C++)** | **SurrealDB (Rust)** |
|---|---|---|---|---|
| **Runtime & Memory Footprint** | **Native C++ / C / Rust, 0 JVM-Heap, 0 GC.** Embedded In-Process (`kuzu_db` 106.5 MB, `kuzu_cpg.db` 15.2 MB, `asi_arch_memory.db` 6.95 MB). | **JVM-basiert.** Selbst mit CSR-artiger *Graph Analytical View (GAV, ~8 B/Edge)* bleibt fixer JVM-Heap + Object-Header-/Metaspace-Sockel + G1/ZGC-Pausenrisiko auf 8 GB Jetson. | **Native C++, 0 GC**, aber primär **Standalone Client-Server Daemon**; hält aktiven Graphen komplett im RAM (lineares RAM-Wachstum). | **Native Rust, 0 GC**, schlankes Binary; aber Multi-Model-Enum-/Record-Link-Dispatch erzeugt Overhead pro Datensatz ggü. CSR. |
| **Graph-Traversal vs. Analytik** | **Columnar CSR + Faktorisierte Joins (WCOJ):** Optimal für tiefe CPG-/Taint-Pfade (`W1–W10`), Bulk-Vektorscans (`FLOAT[64]`) & SIMD-Filter. | Sehr stark auf LDBC Graphalytics (PageRank/BFS bis zu 6.6×–9× ggü. Kùzu laut ArcadeDB-Benchmarks), weil GAV auf In-Memory-Pointer/CSR optimiert. | Sub-ms Transaktions-Hops über Pointer-Adjazenz im RAM; MAGE-Algorithmen. | Record-Links statt CSR-Adjazenzlisten; in Multi-Model-/Traversal-Benchmarks spürbar langsamer bei dichten Multi-Hop-Aggregaten. |
| **Zero-Copy IPC (`Rust <-> Python`)** | **Nativ & ungeschlagen:** Kùzu gibt direkt **Apache Arrow** aus (`get_as_arrow()`). `/dev/shm/shadow_ipc/*.arrow` wird via **`mmap`** in Rust (`arrow-ipc`) und Python (`pyarrow`) **ohne Deserialisierung** gelesen (< 200 ns In-Process / µs per `mmap`). | **Kein `/dev/shm` Arrow Zero-Copy zwischen Rust & Python:** Kommunikation über JVM-Netzwerk-/Driver-Protokolle (JSON/Binary/Gremlin/Bolt). | **Kein natives Arrow-Zero-Copy-SHM:** Kommunikation über **Bolt-Protokoll** / Custom Serialization (dupliziert bestehendes Neo4j `:7687` L3). | Primär WebSocket / HTTP / CBOR / JSON oder RocksDB/SurrealKV embedded; kein natives Arrow-IPC-Shm-Layout. |
| **Episodic KV & Control Bus (`< 0.2 ms`)** | **SQLite WAL (`rusqlite` + `sqlite3`)**: Sub-0.2 ms Point-Lookups (Sophia 6-Tupel-Hash), ACID, Multi-Reader + Single-Writer ohne separaten Server. | ACID Multi-Model, aber erfordert eingebettete JVM (unmöglich in `rust_controller` ohne JNI) oder Server-Roundtrip. | Kein embedded Rust/Python-Point-Lookup ohne Daemon-Socket. | Embedded in Rust möglich, aber Python-Kognition müsste über Server-Socket oder eigene FFI-Bindung zugreifen. |
| **Opus-Bestand & Risiko (`F-28`)** | **100 % Erhalt** der bestehenden `kuzu_db` (106.5 MB), `kuzu_cpg.db` (15.2 MB) & `asi_arch_memory.db` (6.95 MB). **Hinweis Kùzu-Upstream:** Upstream-Repo wurde Ende 2025 nach Übernahme archiviert; **LadybugDB** (Community-Fork) & **DuckDB + DuckPGQ** sichern langfristige Portierbarkeit über das neutrale Arrow-IPC-Format. | **Harte Migration & Split-Brain-Risiko:** Export/Re-Import aller Kùzu-/Sophia-Daten in JVM-Store; hoher Umbauaufwand bei `F-28`-Risiko. | Ersetzt Kùzu nicht als embedded Edge-Store und dupliziert Neo4j L3 (`:7687`). | Ersetzt weder CSR-CPG noch SQLite WAL sauber; Multi-Engine-Sync wird komplexer. |

### 1.4 Verbindliches Urteil für Abteilung 3

1. **ENTSCHEIDUNG: `Kùzu CSR` + `Sophia III SQLite WAL` + `Apache Arrow IPC` (`/dev/shm/shadow_ipc/*.arrow`) + optional zustandsloses `DuckDB` BEHALTEN UND AUSBAUEN.**
2. **ABLEHNUNG von `ArcadeDB`, `Memgraph` und `SurrealDB`:**
   - **ArcadeDB** bringt in SHADOW **keinen realen Nettogewinn**, sondern führt einen **JVM-Heap-Zwang** auf dem 8-GB-Jetson ein, verhindert natives **`mmap`/Arrow-Zero-Copy** zwischen Rust und Python und dupliziert mit Neo4j `:7687` bereits vorhandene JVM-Graph-Infrastruktur.
   - **Memgraph** dupliziert Neo4j L3 als RAM-Daemon ohne eingebettete Rust↔Python Arrow-SHM-Zero-Copy-Schnittstelle.
   - **SurrealDB** fehlt sowohl CSR-Spalten-Adjazenz als auch ein nativer Arrow-IPC-Buffer-Pfad für `64-d`-CPG-Vektoren.
3. **Zukunftssicherheit gegen Kùzu-Upstream-Archivierung:** Durch strikte Entkopplung über **Apache Arrow IPC** als kanonisches Austauschformat und **`SQLite WAL`** als Kontroll-/Episodik-Bus bleibt Kùzu `0.11.3` heute null-invasiv aktiv; ein späterer Austausch der embedded Graph-Engine gegen **LadybugDB** oder **DuckDB+DuckPGQ** bleibt ein isolierter Backend-Tausch ohne Bus- oder Controller-Umbau.
4. **Rolle von `DuckDB` (optional, rein zustandslos):** Da `duckdb` aktuell in `.venv` fehlt, darf der **Hot Path** (`Rust <-> Python`) **nicht** von einer persistenten DuckDB-Datei abhängen (sonst entsteht ein weiterer File-Lock-Engpass). Stattdessen nutzt der Hot Path **`pyarrow` + `arrow-ipc` (`mmap`) + `rusqlite`/`sqlite3` WAL + `kuzu` 0.11.3**, während **`duckdb :memory:`** optional als reiner Read-Only-OLAP-Scanner über `/dev/shm/shadow_ipc/*.arrow`, `asi_arch_memory.db` (`sqlite_scanner`) und Parquet-Cold-Storage (BigQuery 74.652-Row-Vektor-Filter) zugeschaltet wird.

---

## 2. Konkreter Zero-JSON-Plan: Typisierte Graph- & SQL/Arrow-Kommunikation

### 2.1 Aktuelle Ad-hoc-JSON-Hotspots (Belegter Ist-Bestand, der abgelöst wird)

| Aktuelle JSON-Datei / Ad-hoc-Kanal | Aktuelle Producer -> Consumer | Problem im Ist-Stand | Ziel-Ersatz (`Zero-JSON`) |
|---|---|---|---|
| `/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json` (bis 32 MiB) | `shadow_movy_l0_l9_engine.py` -> `kuzu_cache.rs` | `json.dumps` / `serde_json` Overflow-Gefahr, hohe Parse-CPU & RAM-Verdopplung | **`/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.arrow`** (Arrow IPC File, `mmap`, Schema-Metadaten: `corpus_sha256`, `index_complete`, `query_pages_truncated`) |
| `/dev/shm/shadow_ipc/kuzu_cpg_live_snapshot.json` | `kuzu_cpg_engine.py:2002` -> (bisher kein Rust-Reader!) | JSON-Snapshot ohne direkten Rust-Consumer (`#344`/Track 3) | **`/dev/shm/shadow_ipc/kuzu_cpg_live_snapshot.arrow`** (`FixedSizeList<Float32, 64>` + Target-Boosts) + `ipc_kuzu_cpg_meta` (SQLite WAL) |
| `/dev/shm/shadow_ipc/kuzu_l2_summary.json` & `movy_l0_l9_status.json` | `shadow_movy_l0_l9_engine.py` -> `kuzu_cache.rs` / Monitor | Split-Brain-Risiko zwischen Summary, Status & Index | **SQLite WAL Tabelle `ipc_l2_publish_state`** (atomare SQLite-Transaktion koppelt `corpus_sha256` + `status` + `arrow_sha256` untrennbar!) |
| `/dev/shm/shadow_ipc/movy_control_<t>.json` & `movy_objects_<t>.json` | `storage_router.rs:3705` / Python <-> `vm_execution_bridge.rs:2533,2632` | Dutzende kleine JSON-Dateien pro Target; Race/Polling-Overhead | **SQLite WAL Tabellen `ipc_movy_control` & `ipc_hydrated_objects`** (`target_name`, `checkpoint`, `bcs_object_bytes BLOB`, `updated_ts_ns`) |
| `/dev/shm/shadow_ipc/solver_witnesses.json` & `static_analysis_<pkg>.json` | `real_dual_solver_smt_racer.py` / Static Tools -> `vm_execution_bridge.rs:4391` | Ungetypte JSON-Schemata, String-Parsing für 256-Bit-Bitvektoren | **SQLite WAL `ipc_solver_witnesses` (`formula_sha256`, `witness_bcs BLOB`, `solver_family`)** + **`static_analysis_facts.arrow`** |
| `/dev/shm/shadow_ipc/tree_traces/*.tree.json` & `eval.json` | `Movy` TreeTracer -> `vm_execution_bridge.rs:3071` / `shadow_movy_l0_l9_engine.py:2304,2780` | Dateiflut in `/dev/shm/shadow_ipc/tree_traces/`, `serde_json`-Parsing | **`/dev/shm/shadow_ipc/tree_traces_<target>.arrow`** (Ring-Batch) + SQLite WAL `ipc_worker_telemetry` |
| `/dev/shm/shadow_ipc/seeds/cross_protocol_ptb_*.json` | `multi_protocol_aggregator.rs:2322` / `main.rs:1090` -> `parallax_fork.rs` | Lose Seed-JSONs ohne FK auf Kùzu/Atlas-Mission | **SQLite WAL `ipc_ptb_seed_queue` (`seed_id`, `tx_data_bcs BLOB`, `type_tags_arrow BLOB`, `origin_stage`)** |
| `/dev/shm/shadow_ipc/leontief_atlas_priors.json` | Abt. 4 `effort_leontief.py` -> `mission_filter.rs` / `bandit_policy.rs` | Float-Präzisionsverlust / Parse-Latenz bei Batch-Priors | **`/dev/shm/shadow_ipc/leontief_atlas_priors.arrow`** (`doc_package_key`, `move_package_digest`, `effort_x`, `adjoint_y`, `e1_prior`, `as_of_ts`) |
| `data/memory/cognee_feedback.json` & `data/memory/graphnosis.gai` | `cognee_ecl_feedback.py` / `graphnosis_engine.py` / `storage_router.rs` | JSON-Dateien unter `.writer.lock`; Split-Brain in `asi_arch_memory.db` (`cognee_fp_penalties` vs. `cognee_arm_penalties`) | **Kanonisches SQLite WAL `cognee_fp_penalties` (`[IST]`) + `[ZIEL-API]`-Tabellen (`cognee_insights`, `graphnosis_assertions`)** + **`cognee_ucb_penalties.arrow`** (`.gai`/JSON nur optionaler Übergangs-Mirror) |
| `storage_router.rs` Inline-`&py_bin` Subprozesse (`13` Stellen `:653..:3623`) | `rust_controller` -> `&py_bin -c "...sqlite3..."` -> JSON stdout | `30–80 ms` Prozess-Start + JSON-Stdout pro SQLite-Zugriff | **Direktes `rusqlite` (bundled SQLite WAL)** in `rust_controller` -> **< 0.2 ms**, 0 Subprozesse, 0 JSON-Stdout |

---

### 2.2 Die 3-Ebenen-Bus-Architektur (SQLite WAL + Arrow IPC + Kùzu CSR)

#### Ebene 1: Typisierter SQLite-WAL-Kontroll- & Episodenbus (`asi_arch_memory.db` + `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite`)
- **Warum zwei getrennte SQLite-WAL-Dateien?**
  1. **Persistentes Gedächtnis (`data/memory/asi_arch_memory.db`, `F-28`-geschützt):**
     - **`[IST]`-Bestand (unantastbar):** `sophia_episodes`, `sophia_episode_provenance`, `graph_nodes` (`261`), `graph_edges` (`168`), `cognee_fp_penalties` (kanonisch laut `cognee_ecl_feedback.py:321`) sowie `cognee_arm_penalties` (Legacy-Alias aus `sync_unified_multi_graph.py:926-931`, Split-Brain -> siehe §3.3).
     - **`[ZIEL-API / NOCH ZU IMPLEMENTIEREN]` (rein additiv):** `cognee_insights`, `cognee_repair_directives`, `cognee_knowledge_nodes`, `graphnosis_assertions`, `multi_graph_parity_receipts` und `puma_sanitized_dispatch_packets`. **Niemals resetten!** Migrationen ausschließlich additiv (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ADD COLUMN`).
  2. **Flüchtiger RAM-IPC-Bus (`/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite`, `[ZIEL-API]`):** Liegt in `tmpfs` (`/dev/shm`), ersetzt alle kleinen Steuer-JSONs (`ipc_movy_control`, `ipc_l2_publish_state`, `ipc_solver_witnesses`, `ipc_ptb_seed_queue`, `ipc_worker_telemetry`, `ipc_hydrated_objects`, `ipc_arrow_catalog`).
- **Verbindliche PRAGMAs für beide DBs (Python `sqlite3` & Rust `rusqlite`):**
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  PRAGMA busy_timeout = 5000;
  PRAGMA foreign_keys = ON;
  PRAGMA temp_store = MEMORY;
  PRAGMA mmap_size = 268435456; -- 256 MiB Zero-Copy Page Mapping
  ```
- **Single-Writer-Disziplin:** Pro DB/Tabelle gilt weiterhin ein autoritativer Writer (`acquire_edge_writer_lock` bzw. Rust `BEGIN IMMEDIATE` Transaktion); beliebig viele Concurrent-Reader (`SQLITE_OPEN_READ_ONLY` in Rust / `?mode=ro` in Python) lesen ohne Blockade direkt aus dem gemappten WAL/SHM.

#### Ebene 2: Apache Arrow IPC (`/dev/shm/shadow_ipc/*.arrow`) für Vektoren, Indizes & Massendaten
- **Atomarer Publish-Vertrag (kein halbes Lesen):**
  1. Producer (Python `pyarrow.ipc.new_file` oder Rust `arrow_ipc::writer::FileWriter`) schreibt nach `<name>.arrow.tmp.<pid>`, setzt Schema-Metadaten (`schema_version`, `corpus_sha256`, `published_at_ns`, `writer_pid`, `complete="1"`).
  2. `fsync` (wo nötig) -> `os.replace(tmp, final)` (POSIX atomic rename).
  3. **Transaktionale Kopplung:** Direkt im Anschluss aktualisiert der Producer in `shadow_ipc_bus.sqlite` die Zeile in `ipc_arrow_catalog (artifact_name PRIMARY KEY, file_path, sha256, row_count, corpus_sha256, complete, updated_at_ns)`.
  4. Consumer (`rust_controller` via `arrow-ipc` + `memmap2`, oder Python via `pyarrow.OSFile` / `memory_map`) prüft zuerst `ipc_arrow_catalog`, verifiziert `complete == 1` und `corpus_sha256`, und **mappt die Arrow-Pages direkt in den Adressraum (0 JSON-Deserialisierung, 0 String-Allokation)**.
- **Kanonische Arrow-Dateien in `/dev/shm/shadow_ipc/`:**
  1. `kuzu_l2_w1_w10_index.arrow` — Spalten: `target_key: utf8`, `module_name: utf8`, `fn_name: utf8`, `predicate_id: utf8` (`W1..W11`), `severity: uint8`, `relation_tag: utf8`, `hint_code: utf8`, `evidence_tier: utf8` (`E1_STATIC_HINT`).
  2. `kuzu_cpg_live_snapshot.arrow` — Spalten: `node_id: utf8`, `node_kind: utf8` (`CpgNode`, `FunctionNode`, `BqDefectSignature`, ...), `target_key: utf8`, `embedding: fixed_size_list<float32>[64]`, `vector_boost: float32`, `cpg_semantic_links: uint32`.
  3. `cognee_ucb_penalties.arrow` — Spalten: `strategy_arm: utf8`, `cumulative_penalty: float64`, `consecutive_contradictions: int32`, `updated_at_ns: int64`.
  4. `leontief_atlas_priors.arrow` — Spalten: `doc_package_key: utf8`, `move_package_digest: utf8`, `effort_x: float64`, `adjoint_y: float64`, `e1_prior: float64`, `as_of_ts_ns: int64`.
  5. `static_analysis_facts.arrow` & `tree_traces_<target>.arrow` — Spalten für statische Datalog-/Scanner-Fakten und Movy-TreeTracer-Ausführungen.
  6. `multi_graph_parity.arrow` — Spalten: `store_name: utf8`, `row_count: int64`, `stale_count: int64`, `checksum_sha256: utf8`, `parity_status: utf8`.

#### Ebene 3: Kùzu CSR (C++ Embedded) + Neo4j L3 + Optionales DuckDB
- **Sequentieller Kùzu-Lifecycle (Behebung des 2× Buffer-Pool-OOM):**
  - `KuzuL2Graph` (`kuzu_l2_db`) wird nach dem L2-Ingest & Arrow-Publish **explizit via `.close()`** geschlossen, *bevor* `KuzuCpgEngine` (`kuzu_cpg.db`) öffnet.
  - `rust_controller` öffnet Kùzu **nie** direkt gegen einen aktiven Python-Writer, sondern liest `kuzu_l2_w1_w10_index.arrow` & `kuzu_cpg_live_snapshot.arrow` (mit Fail-Closed `IndexUnavailableFailClosed` bei fehlendem/inkonsistentem Arrow-Katalog).
- **5 Semantikkanten in `kuzu_cpg.db` `[ZIEL-API / NOCH ZU IMPLEMENTIEREN]`:** `KuzuCpgEngine.record_cpg_verification_links()` schreibt unter `acquire_edge_writer_lock` echte `MERGE`-Kanten (`TARGETS`, `TESTS_PROPERTY`, `SUPPORTS` nur bei bestätigter Evidenz, `REFUTES` nur bei belegter Widerlegung – nie bei `UNPROVEN`, `DOCUMENTS`).
- **BigQuery/Corpus-Vektor-Ingest `[ZIEL-API / NOCH ZU IMPLEMENTIEREN]`:** `KuzuCpgEngine.ingest_bigquery_and_corpus_vectors()` validiert Offline-Manifest + Readback (`check_bq_export_subset` / `check_bq_consumer_readback`), filtert mit optionalem `DuckDB :memory:`/PyArrow über Parquet/Arrow und lädt `CpgVectorNode` (`node_kind="BqDefectSignature"`, `E1_OFFLINE_BQ_PRIOR`).

---

### 2.3 Zero-JSON-Schnittstellenvertrag für alle 8 Frameworks, Rust-Controller & Python-Kognition

| Komponente / Framework | Eingabe (Zero-JSON-Quelle) | Ausgabe (Zero-JSON-Ziel) | Übergangsadapter (Canary-Phase) |
|---|---|---|---|
| **1. `Movy v0.0.4`** (Fuzz / Concolic / TreeTracer / 7 Oracles / Static) | Liest `ipc_movy_control` & `ipc_hydrated_objects` (`bcs_bytes BLOB`, SQLite WAL) + SMT-Seeds aus `ipc_ptb_seed_queue` | Schreibt `tree_traces_<target>.arrow` + `ipc_worker_telemetry` + Oracle-Hits in `ipc_framework_results` (SQLite WAL) | Wrapper `vm_execution_bridge.rs` übersetzt temporär `eval.json`/CLI-Flags, solange Movy-Binaries schrittweise auf Arrow/SQLite umgestellt werden |
| **2. `Sui-Prover + Boogie`** | Liest `puma_sanitized_dispatch_packets` + `graphnosis_assertions (status='CONFIRMED')` + `cognee_repair_directives` aus SQLite WAL | Schreibt Proof-Status (`VERIFIED`/`CONTRADICTED`/`UNPROVEN`, `boogie_vc_hash`) in `ipc_framework_results` + Kùzu `SUPPORTS`/`REFUTES`/`DOCUMENTS` | `adapters/sui-prover` parst CLI-Exit/Trace direkt in typed Rust structs -> `rusqlite` |
| **3. `PARALLAX Sui-Fork (:9002/:9005)`** | Liest `ipc_ptb_seed_queue.tx_data_bcs` (rohe BCS `TransactionData::V1`, kein JSON!) + `ipc_pyth_prices` (149B BCS) | Schreibt `StrictGateVerdict` (unpatched vs patched USD-Delta) in `ipc_framework_results` + `sophia_episodes` + `sophia_episode_provenance` | `parallax_fork.rs` schreibt direkt über `rusqlite` statt JSON-Dateien |
| **4. `Z3 + cvc5 Dual-SMT Racer`** | Liest `.smt2`-Formeln + `formula_sha256` aus SQLite WAL `ipc_smt_queue` (oder `/dev/shm/shadow_ipc/grounded_smt_queue/*.smt2`) | Schreibt `witness_bcs BLOB` + `sat_status` + `solver_winner` in `ipc_solver_witnesses` (SQLite WAL) & `ipc_ptb_seed_queue` | `real_dual_solver_smt_racer.py` schreibt `sqlite3` WAL direkt statt `solver_witnesses.json` |
| **5. `Revela` (`revela -b`)** | Liest `.mv`-Bytecode-Bytes + `package_digest` aus `ipc_hydrated_objects` | Schreibt dekompilierte AST-Module & Upgrade-Diff-Kanten (`SharedObjectVersionSkew`) in `static_analysis_facts.arrow` + Kùzu `UPGRADED_FROM` | `adapters/decompiler` schreibt direkt in Rust struct -> `rusqlite`/Arrow |
| **6. `Skry Datalog`** | Liest Move-Quellen / AST-Slices | Schreibt 8 deterministische Kantentypen in `kuzu_l2_db` + `static_analysis_facts.arrow` -> triggert `kuzu_l2_w1_w10_index.arrow` | Kein Umweg über `kuzu_l2_w1_w10_index.json` |
| **7. `MoveScanner`** | Liest Paket-Pfade aus `ipc_movy_control` | Schreibt `E1_STATIC_HINT`-Treffer (12 Templates) in `static_analysis_facts.arrow` & `ipc_framework_results` | `vm_execution_bridge.rs` ersetzt `static_analysis_<pkg>.json` durch SQLite/Arrow-Insert |
| **8. `Knowdit`** | Liest Paket-Pfade / Bytecode-Digest | Schreibt Taint-Quellen/Senken in `static_analysis_facts.arrow` + Kùzu `TAINT_SOURCE_OF`/`TAINT_SINKS_INTO` + Neo4j L3 | Ersetzt JSON-Zwischenreports durch direkten Arrow-Batch-Ingest |
| **`shadow-rust-controller`** | `rusqlite` WAL + `arrow-ipc` (`mmap`) auf `/dev/shm/shadow_ipc/*.arrow` (0 `python3`-Subprozesse!) | Aktualisiert UCB1-Arme, `sophia_episodes`, `cognee_fp_penalties`, `ipc_ptb_seed_queue` | `storage_router.rs` ersetzt `Command::new(py_bin)` schrittweise durch `rusqlite` + `arrow-ipc` |
| **Python-Kognition (`L0–L9` & `edge_memory/*`)** | `kuzu 0.11.3` (`get_as_arrow()`), `pyarrow 26.0.1`, `sqlite3` WAL (`?mode=ro` / Single-Writer-Lock) | Publiziert `.arrow`-Batches atomar + `ipc_arrow_catalog` + Kùzu 5 Semantikkanten + Sophia/Cognee SQLite WAL | Dual-Publish-Flag (`SHADOW_IPC_LEGACY_JSON=0/1`) nur während Canary-Übergang, danach hart `0` |

---

## 3. Verbindliche Einbindung der 3 `#344`-Restpunkte in den Zero-JSON-Bus

### 3.1 Restpunkt 1: `puma_symbolic_engine.py::sanitize_multi_llm_context` (`edge_memory/puma_symbolic_engine.py:644`)
- **Befund aus `#344` & `#385`:** `edge_memory/puma_symbolic_engine.py:644` hat aktuell **0 produktive Aufrufer**. Zudem bestehen zwischen `src/sui_audit_workflow/memory_graph.py:1779` (`(cls, hypothesis_context, proven_facts)` -> Keys `unverified_hypotheses` Dict, `quarantine_active`, `context_hygiene_passed` laut `test_c06c:307-314` & `test_neo4j_cognee_puma_graphnosis:171-175`) und `edge_memory/puma_symbolic_engine.py:644` (`(self, context_packet, target_llm)` -> `quarantined_hypotheses` List, `sanitized_target_slice_ast`) zwei inkompatible Signaturen/Rückgabe-Shapes, UND `puma_symbolic_engine.py:676-686` birgt eine Sicherheitslücke (Hypothesen mit `assertion_status="CONFIRMED"` werden aktuell still in `proven_ground_truth` hochgestuft!).
- **Zero-JSON-Zielintegration:**
  1. **Single Authoritative Implementation + Kompatibilitäts-Adapter + Sicherheits-Fix:**
     - `edge_memory/puma_symbolic_engine.py::sanitize_multi_llm_context` bleibt die kanonische Kernlogik (inkl. MeTTa-Regeln & Redaktion geleakter Hypothesen aus `target_slice_ast`).
     - **Sicherheits-Fix (`:676-686`):** Einträge aus `hypotheses` / `hypothesis_context` dürfen **NIEMALS** allein über ein selbst-deklariertes `assertion_status="CONFIRMED"` in `proven_ground_truth` hochgestuft werden! Ausschließlich explizit übergebene `proven_facts` (mit verifizierter Zeugen-/Axiom-Provenance) gelangen in `proven_ground_truth`; alles aus `hypotheses` / `hypothesis_context` bleibt strikt in Quarantäne (`HYPOTHESIS_UNPROVEN`).
     - **Kompatibler Rückgabe-Adapter:** `src/sui_audit_workflow/memory_graph.py:1779` delegiert an die kanonische PUMA-Logik über einen dünnen Adapter, der bei Aufruf mit `(hypothesis_context, proven_facts)` exakt das erwartete Dict-Format (`unverified_hypotheses` Dict, `proven_ground_truth`, `quarantine_active=True`, `context_hygiene_passed=True`) zurückgibt, sodass `test_c06c` & `test_neo4j_cognee_puma_graphnosis.py` ohne Bruch grün bleiben; in `test_pkg23_puma_cognee_multigraph_gaps.py` werden direkte Regressionstests für `check_capability_safety`, `verify_hot_potato_bijection` und `sanitize_multi_llm_context` ergänzt.
  2. **Typisierte SQLite-WAL-Persistenz `[ZIEL-API / NOCH ZU IMPLEMENTIEREN]`:** Jede Sanitization schreibt einen deterministischen Datensatz in `asi_arch_memory.db::puma_sanitized_dispatch_packets`:
     ```sql
     CREATE TABLE IF NOT EXISTS puma_sanitized_dispatch_packets (
         dispatch_id TEXT PRIMARY KEY,
         package_digest TEXT NOT NULL,
         target_llm TEXT NOT NULL,
         hygiene_verdict TEXT NOT NULL,           -- 'VALID' | 'REJECTED'
         strict_segregation_flag INTEGER NOT NULL, -- 1 enforced
         proven_facts_count INTEGER NOT NULL,
         quarantined_hypotheses_count INTEGER NOT NULL,
         leaked_claims_stripped_count INTEGER NOT NULL,
         sanitized_ast_sha256 TEXT NOT NULL,
         created_at REAL NOT NULL
     );
     ```
     Die getrennten Fakten-/Hypothesen-Payloads werden als Arrow IPC Batch (`puma_dispatch_context.arrow`, Spalte `epistemic_status` ∈ `{VERIFIED_AXIOM, HYPOTHESIS_UNPROVEN}`) an den LLM-Router / `rust_controller` übergeben.
  3. **Pflicht-Aufrufer:** Verdrahtung vor jedem Multi-LLM-/Spec-Synthese-Dispatch in `scripts/shadow_movy_l0_l9_engine.py` und `scripts/movy_dual_solver_sync_orchestrator.py` (Fail-Closed: kein Dispatch ohne `hygiene_verdict == "VALID"`).

### 3.2 Restpunkt 2: `cognee_ecl_pipeline.py::{export_ucb_penalty_snapshot, ingest_knowledge_jsonl, get_harness_repair_directives, exclude_synthetic}`
- **Befund aus `#344`:**
  - `export_ucb_penalty_snapshot()` (`edge_memory/cognee_ecl_pipeline.py:210`) hat **0 produktive Aufrufer**.
  - `ingest_knowledge_jsonl()`, `get_harness_repair_directives()` und der `exclude_synthetic`-Filter in `CogneeEclPipeline.search()` (`:169`) fehlen noch (**`[ZIEL-API]`**).
- **Zero-JSON-Zielintegration:**
  1. **`export_ucb_penalty_snapshot(self, *, arrow_path: Optional[Path] = None, sqlite_db_path: Optional[Path] = None) -> Dict[str, float]`:**
     - Schreibt endliche Produktions-Arm-Penalties (`[-0.40, 0.0]`, strikt ohne `test_*`/`mock_*`/`dummy_*`) atomar in **`/dev/shm/shadow_ipc/cognee_ucb_penalties.arrow`** und synchronisiert mit dem kanonischen **`asi_arch_memory.db::cognee_fp_penalties`** (`[IST]`, `cognee_ecl_feedback.py:321`).
     - **Produktive Aufrufer:** `scripts/shadow_movy_l0_l9_engine.py` (Ende jedes Zyklus) & `scripts/movy_dual_solver_sync_orchestrator.py` (Sync-Tick); **Consumer:** `rust_controller/src/bandit_policy.rs` / `storage_router.rs` über `cognee_ucb_penalties.arrow` (`mmap`) bzw. `rusqlite` statt JSON-Parsing von `cognee_feedback.json`.
  2. **`ingest_knowledge_jsonl(self, jsonl_path: Path, *, source_digest: str, source_revision: str, node_type: str, sqlite_db_path: Optional[Path] = None) -> Dict[str, Any]` `[ZIEL-API]`:**
     - Nutzt das bereits existierende `KnowledgeJsonlAdapter.normalize_jsonl(...)` (`cognee_ecl_pipeline.py:54`), um rohe Store-JSONLs (`codewissen`, `laufzeitwissen`) **einmalig an der Systemgrenze** zu validieren und direkt in die typisierte SQLite-WAL-Tabelle `cognee_knowledge_nodes (node_id PRIMARY KEY, node_type, properties_arrow BLOB, source_path, source_digest, source_revision, ingested_at)` + Arrow-Batch zu überführen. Ab diesem Punkt fließt **kein JSON** mehr weiter.
  3. **`get_harness_repair_directives(self, *, target_package: Optional[str] = None, failure_category: Optional[str] = None, exclude_synthetic: bool = True) -> List[Dict[str, Any]]` `[ZIEL-API]`:**
     - Liest verifizierte `harness_repair_rule`-Einträge aus `cognee_insights` / `cognee_repair_directives` (SQLite WAL), filtert synthetische Arme heraus und schreibt aktive Direktiven in `shadow_ipc_bus.sqlite::ipc_harness_repair_directives`, sodass `invariant_synthesizer.rs` & `Movy`-Harness-Generatoren diese direkt per SQL/Arrow abrufen.
  4. **`search(..., exclude_synthetic: bool = True)` (`cognee_ecl_pipeline.py:169`):**
     - Ergänzt `exclude_synthetic: bool = True` als Default-Parameter und filtert `if exclude_synthetic and self.engine.is_synthetic_or_test_arm(ins.strategy_arm): continue`, sodass Test-Keys weder Suchergebnisse noch Harness-Direktiven kontaminieren.

### 3.3 Restpunkt 3: `sync_unified_multi_graph.py::verify_multi_graph_parity` (`edge_memory/sync_unified_multi_graph.py:911`) & `offline_timeseries_parity.py`
- **Befund aus `#344` & `#385`:**
  - **Tabellen-Split-Brain in `asi_arch_memory.db`:** Die Live-DB nutzt **`cognee_fp_penalties`** (`cognee_ecl_feedback.py:321`), während `sync_unified_multi_graph.py:926-931` nach `cognee_arm_penalties` sucht — deshalb liefert `verify_multi_graph_parity('data/memory')` real `UNAVAILABLE` (`{'graph_nodes': 261, 'graph_edges': 168}`).
  - **Strikte Read-Only-Pflicht:** `test_pkg23_puma_cognee_multigraph_gaps.py:50` (`assert db.read_bytes() == before`) und `jetson_shadow_daemon.py:101-109` erzwingen **`0` DB- und IPC-Writes** innerhalb von `verify_multi_graph_parity(...)`.
  - Außerdem fehlen `sophia_episode_provenance` (`STALE`/Coverage), `graphnosis.gai`-Assertions, `kuzu_db`-RO-Counts und `move_rules.metta`-Regelprüfung.
- **Zero-JSON-Zielintegration (`100 % READ-ONLY` Check getrennt von Writer!):**
  1. **Strikt Read-Only `verify_multi_graph_parity(memory_dir, *, ipc_dir=None)` (0 Writes, 0 Locks auf DB/IPC):**
     - **Store 1 (Sophia III SQLite `mode=ro`):** Zählt `graph_nodes`, `graph_edges`, `sophia_episodes` sowie `sophia_episode_provenance` (Aufschlüsselung `CONFIRMED` vs `STALE`, Coverage `provenance_count / episodes_count`). Liest primär **`cognee_fp_penalties`** (kanonisch!) mit rückwärtskompatiblem Fallback auf `cognee_arm_penalties` (damit bestehende Fixtures/Tests in `test_pkg23` & `test_offline_penalty_parity_contract` grün bleiben).
     - **Store 2 (Cognee ECL):** Vergleicht SQLite `cognee_fp_penalties` (bzw. `cognee_arm_penalties`) gegen `cognee_ucb_penalties.arrow` (und optional gegen `cognee_feedback.json`, falls vorhanden) – strikt ohne synthetische Test-Keys.
     - **Store 3 (Graphnosis):** Prüft SQLite `graphnosis_assertions` (`[ZIEL-API]`, falls vorhanden) und `.gai`-Status-Counts (`CONFIRMED`, `HYPOTHESIZED`, `CONTRADICTED`, `STALE`).
     - **Store 4 (Kùzu `kuzu_db` / `kuzu_cpg.db`):** Liest lock-free aus `kuzu_cpg_live_snapshot.arrow` + `kuzu_l2_w1_w10_index.arrow` (und nur bei freiem Writer-Lock optional `kuzu.Database(..., read_only=True)`), prüft kanonische Knotenzahlen (`796` Missions, `101` Patterns, `174` DualGraphNode, `99` DualGraphEdge, `CpgVectorNode`) sowie die **5 Semantikkanten** (`TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`, `REFUTES`, `DOCUMENTS`).
     - **Store 5 (PUMA `move_rules.metta`):** Prüft Existenz, SHA-256-Digest und geparste MeTTa-Regelanzahl (> 0, ohne Seiteneffekte).
     - **Store 6 (Neo4j / Offline-BQ-Manifest, non-blocking):** Prüft optional verfügbaren Arrow-/SQLite-Readback-Receipt (`ingestion_verified`), degradiert sauber auf `UNAVAILABLE`/`OFFLINE`, ohne lokale Parity zu blockieren.
  2. **Ausgelagerter Writer `publish_multi_graph_parity_receipt(parity_report, memory_dir, ipc_dir)` `[ZIEL-API]`:**
     - Läuft **ausschließlich** im Sync-/Engine-Writer-Pfad unter `acquire_edge_writer_lock` (nie innerhalb von `verify_multi_graph_parity`!), schreibt die typisierte Zeile in `asi_arch_memory.db::multi_graph_parity_receipts` und publiziert atomar `/dev/shm/shadow_ipc/multi_graph_parity.arrow` (löst `multi_graph_sync_ledger.json` & `dual_graph_verification_report.json` als IPC-Quelle ab).
  3. **`edge_memory/offline_timeseries_parity.py` (Read-Only Arrow/Parquet-Adapter `[ZIEL-API]`):**
     - Ergänzt einen strikt schreibfreien Arrow-/Parquet-Reader (`_read_arrow_export(path)` mit `pyarrow.ipc` / `pyarrow.parquet`, derselben `(id, revision, timestamp) -> finite value | None`-Identitätsprüfung und striktem Aggregat-Output ohne Datensatz-Leakage), sodass künftige Arrow-/Parquet-Time-Series-Exporte nahtlos gegen Legacy-JSONL-Exporte verifiziert werden können, ohne den bestehenden JSONL-Offline-Verifier (`test_offline_timeseries_parity.py`) zu brechen.

---

## 4. `F-28`-Schutzvertrag & Gestufter Migrationspfad (Canary-Sicher)

1. **Absolutes DB-Reset-Verbot (`F-28`):**
   - `data/memory/kuzu_db` (106.5 MB), `data/memory/kuzu_cpg.db` (15.2 MB), `data/memory/asi_arch_memory.db` (6.95 MB) und `data/memory/graphnosis.gai` (146.9 KB) werden **niemals** gelöscht, überschrieben oder neu initialisiert. Alle neuen SQLite-Tabellen (`[ZIEL-API]`) entstehen rein additiv via `CREATE TABLE IF NOT EXISTS` / idempotentes `ALTER TABLE`.
2. **Stufe 1 (Dual-Write + Read-Verification, 0 Breaking Changes):**
   - Rust erhält `rusqlite` (bundled) + `arrow-ipc` + `memmap2` in `rust_controller/Cargo.toml` (0 neue Workspace-Crates -> wahrt `F-27`!).
   - Python-Producer (`shadow_movy_l0_l9_engine.py`, `cognee_ecl_pipeline.py`, `puma_symbolic_engine.py`, `sync_unified_multi_graph.py`) schreiben `.arrow` + SQLite WAL **primär** und spiegeln optional per Flag `SHADOW_IPC_LEGACY_JSON=1` übergangsweise JSON.
   - `rust_controller` liest primär `.arrow` + SQLite WAL (`rusqlite`) und nutzt JSON nur noch als explizit geloggten Fallback (`LegacyJsonFallback`), bis 100 % Parity auf Canary bewiesen ist.
3. **Stufe 2 (Subprocess-Ablösung & Hard-Cutover `SHADOW_IPC_LEGACY_JSON=0`):**
   - Entfernen aller `13` `Command::new(&py_bin)`-SQLite-Subprozesse in `rust_controller/src/storage_router.rs` (`:653..:3623`).
   - Abschalten von `SHADOW_IPC_LEGACY_JSON` (nur noch finale Audit-/Human-Reports außerhalb des Hot-Paths bleiben lesbares Markdown/JSON bei Bedarf; kein Framework↔Controller-IPC nutzt mehr JSON).
4. **Abnahme-Checkliste für `@graph-pruefer` (Read-Only Gegenprobe):**
   - [x] Hardware-/RAM-Realitätsprüfung: `ArcadeDB` (JVM-Heap) vs. `Kùzu CSR + SQLite WAL + Arrow IPC` auf Jetson 8 GB & Intel 16 GB belegt.
   - [x] `DuckDB MISSING` in `.venv` und alle 13 `Command::new(&py_bin)`-Stellen (`:653..:3623`) in `storage_router.rs` verifiziert.
   - [x] Wahrung von `F-28` (`0` DB-Resets, Opus-Graphen unberührt) & `F-27` (`0` neue Rust-Crates) explizit garantiert.
   - [x] Alle 3 `#344`-Restpunkte + `#385`-Auflagen (`cognee_fp_penalties` kanonisch, strikt RO `verify_multi_graph_parity` + separater Receipt-Writer, `sanitize_multi_llm_context`-Sicherheitsfix + Adapter, `[ZIEL-API]`-Marker, `offline_timeseries_parity.py` Arrow-Adapter) eingearbeitet.
   - [x] Alle 8 Frameworks (`Movy`, `Sui-Prover+Boogie`, `PARALLAX`, `Z3+cvc5`, `Revela`, `Skry`, `MoveScanner`, `Knowdit`) abgedeckt und `UNPROVEN != FALSIFIED` überall strikt eingehalten.
