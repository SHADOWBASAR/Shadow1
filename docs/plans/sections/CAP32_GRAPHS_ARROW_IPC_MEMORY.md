## Kapitel 32: Vollständige 6-Graph- & Memory-Topologie, Nativer Arrow/SBF/SQLite-WAL-Hochgeschwindigkeitsbus, Zero-Deletion-Schutz & `tree-sitter-move`-Nachrüstplan (`v14.0` — `PKG-45..PKG-70`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md`](docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md)  
> **Zugehörige Verträge & Stages:** [`schemas/arrow_ipc_5streams.schema.json`](schemas/arrow_ipc_5streams.schema.json) &bull; [`schemas/sqlite_ipc_bus_8tables.sql`](schemas/sqlite_ipc_bus_8tables.sql) &bull; [`schemas/kuzu_l2_shm_index.schema.json`](schemas/kuzu_l2_shm_index.schema.json) &bull; [`STAGE-4 (PKG-45)`](docs/plans/stages/STAGE-4-PKG-45-multigraph-and-arrow.md) &bull; [`STAGE-10 (PKG-56)`](docs/plans/stages/STAGE-10-PKG-56-6graph-gating-pc-neo4j-jetson-gpu-offload.md) &bull; [`STAGE-14 (PKG-62..64)`](docs/plans/stages/STAGE-14-PKG-62-64-graph-analytics-movy-prior-onchain-ptb.md)

### § 32.1 Die 6 Gekoppelten Produktiven Graph-Engines + Cloud/Memory-Projektionen (Live-Readback Azure `40.90.237.97`)

Alle Hunderttausende Knoten, Kanten und Embeddings bleiben unter `F-28` (`reset_existing=False`, `0` `DETACH DELETE`, `0` DB-Resets) dauerhaft erhalten und wachsen inkrementell weiter. Jede Graph-Engine besitzt eine klar getrennte fachliche Rolle und definierte Code-Einstiege:

| # | Graph- / Memory-System | Speicherort (Azure Prod / LAN / Cloud) | Verifizierter Live-Bestand (`2026-11-29`) | Primärer Code-Writer (`Datei:Zeile`) | Primärer Code-Reader (`Datei:Zeile`) | Fachliche Aufgabe im Closed-Loop |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Kùzu `0.11.3` AST/CFG/CPG & L2 (`W1..W10`)** (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`) | `/srv/shadow/prod/data/kuzu_db` (`124 MB`), `kuzu_cpg.db` (`14,8 MB`) + `/dev/shm/shadow_ipc/kuzu_*.arrow` | **`248.000+` Knoten** (`AstNode=86.773`, `CfgBlock=90.980`, `CpgNode=26.325`, `TaintFlow=13.424`, `CpgVectorNode=27.829` [`64-d`], `FunctionNode=1.403`, `DualGraphNode=186`, `ProtocolNode=17`) & **`421.000+` Kanten** (`DATA_DEP=110.560`, `AST_CHILD=85.914`, `CFG_NEXT=81.411`, `CALLS_CPG=47.014`, `CPG_CALLS=47.014`, `TAINT_REACHES=13.424`, `CPG_ACQUIRES=7.996`, `DualGraphEdge=130`) | `edge_memory/kuzu_cpg_engine.py:L1376` (`class KuzuCpgEngine`), `scripts/shadow_movy_l0_l9_engine.py:L749` (`class KuzuL2Graph`) | `rust_controller/src/kuzu_cache.rs:L507` (`KuzuHintCache` via `parse_arrow_ipc_string_table` `L188`), `scripts/monitoring/shadow_prometheus_exporter.py` | Primärer Code-Property-Graph, `W1..W10` Multi-Hop-Strukturabfragen, `64-d` Feature-Embeddings (`compute_move_cpg_feature_vector` `L95`) und Zero-JSON Arrow-SHM-Export |
| **2** | **LadybugDB `0.15.3`** (Subprozess-isolierter CSR/Arrow-Graph) | `/srv/shadow/prod/data/ladybug_cpg_db` (`3,9 MB`) | **`178` Nodes / `101` Edges** (Paritäts-synchronisiert) | `edge_memory/sync_unified_multi_graph.py:L1744` (`sync_all_stores`) | `scripts/ops/run_full_system_audit_6graphs_leontief_11frameworks.py:L279` (`_audit_ladybug_subprocess`), `research/quality_atlas/graph_engine_parity_smoke.py` | Schnelle eingebettete CSR-/Arrow-Gegenprojektion (subprozess-isoliert gegen C++-ABI-Konflikte mit Kùzu) |
| **3** | **ArcadeDB `26.11.1`** (`shadow-arcadedb.service`, `:2480` HTTP / `:7687` Bolt / `:5432` PG, JMX `127.0.0.1`) | `/srv/shadow/prod/arcadedb` | **`178` Nodes / `101` Edges / `527` Findings / `683` `StaticDatalogFactNode` & `FLAGS_MODULE`-Kanten** | `edge_memory/sync_unified_multi_graph.py:L1424` (`class ArcadeDbMultiModelBridge`), `edge_memory/live_graph_analytics_and_sheaf_mutator.py:L380` (`_resolve_arcadedb_endpoint`) | `scripts/ops/run_full_system_audit_6graphs_leontief_11frameworks.py:L329` (`_audit_arcadedb`), `rust_controller/src/storage_router.rs` | Multi-Model-Server (Cypher + SQL + Dokument) für Datalog-Fakten (`Skry`/`MoveScanner`/`Knowdit`), Findings-Indizes (`UNIQUE`-Index gehärtet) und Live-Mutationen |
| **4** | **HelixDB (`4096-Bit` HDC Hybrid Graph-Vector)** | `/srv/shadow/prod/data/helix_graph_vector.sqlite3` (`240 KB`, WAL) | **`279` Nodes (`512 B` = `4096-Bit` Hypervektoren) / `101` Edges** | `edge_memory/sync_unified_multi_graph.py:L1744` (`sync_all_stores` + `_configure_sqlite_wal_connection` `L2540`) | `crates/graph-projection/src/lib.rs` (`HdcSignature4096` POPCNT), `rust_controller/src/search_space_4d.rs` | Ähnlichkeits- & Duplikat-Gating im `4096-Bit` Hyperdimensional-Computing-Raum (Recall-Vorfilter, niemals alleinige Refutationsinstanz) |
| **5** | **DuckDB + DuckPGQ CSR** (`duckpgq_graph.sqlite3` & `shadow_pgq_csr.sqlite3`) | `/srv/shadow/prod/data/memory/duckpgq_graph.sqlite3` (`454 KB`) + `shadow_pgq_csr.sqlite3` (`28 KB`) | **`1.038` Vertices / `720` Edges** (`shadow_pgq_csr`: `195` / `101`) | `edge_memory/live_graph_analytics_and_sheaf_mutator.py`, `edge_memory/sync_unified_multi_graph.py` | `src/sui_audit_workflow/nonlinear_graph_engine.py:L1165` (`apply_red_herring_sink_distance_barrier`) | SQL/PGQ `ANY SHORTEST`-Pfadberechnung und exakte Sink-Distanz $d_{\text{PGQ}}$ für die Red-Herring-Barriere |
| **6** | **Neo4j `5.26` L3 Dual-Graph + Sophia III / Cognee-ECL / PUMA / Graphnosis** | LAN-PC `192.168.178.41:7687` + `/srv/shadow/prod/data/asi_arch_memory.db` (`14,35 MB`, 16 Tabellen, WAL) | **`6.214` `sophia_episodes`**, **`265` `GraphNodes`**, **`170` `GraphEdges`**, **`20.292` `cognee_events`** (`25` aktive Arm-Penalties) | `edge_memory/sophia_episodic_memory.py:L83` (`SophiaEpisodicMemory`), `edge_memory/cognee_ecl_feedback.py:L72` (`CogneeEclFeedbackEngine`), `scripts/shadow_pc_node.py` | `rust_controller/src/storage_router.rs:L28` (`SophiaMissionKey`), `rust_controller/src/bandit_policy.rs`, `edge_memory/puma_symbolic_engine.py`, `edge_memory/graphnosis_engine.py` | Episodisches Langzeitgedächtnis (System-3 POMDP), Negative-Cache (`sophia_skipped=605`), UCB1-Penalty-Kalibrierung und L3-Multi-Hop-Gegenprüfung; Cloud-Spiegel in **BigQuery ISO GQL** (`cloud_platform/advanced_graph_functions.sql`), **Cosmos DB** (`shadow-memory-cosmos`) und **Foundry IQ** (`shadow-memory-search`) |

---

### § 32.2 Verifizierte Arrow-IPC-, SBF- & SQLite-WAL-Erreichbarkeitsmatrix (`/dev/shm/shadow_ipc/`)

Durch die Ablösung des früheren `6,65 MB` JSON-Hot-Paths (`ERR-BUS-01..06`) kommunizieren Python-Kognition/Solver und Safe-Rust-Ausführungskern latenzarm über strikt typisierte Binärströme (gespiegelt zwischen `/dev/shm/shadow_ipc/` und `/srv/shadow/prod/data/memory/`):

| Artefakt / Store (`/dev/shm/shadow_ipc/` + Disk-Mirror) | Binärformat & Schema-Vertrag | Verifizierte Größe / Zeilen (Azure Live) | Gemessene Live-Latenz (Azure) | Writer (`Datei:Funktion`) | Direkte Consumer (`Datei:Funktion`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `leontief_atlas_priors.sbf` | `SHADOW_SBF_V1` (`68B` Header + UTF-8 + `41B` Record + `40B` SHA-256 Trailer, [`sbf_v1_priors.schema.json`](schemas/sbf_v1_priors.schema.json)) | `79,9 KB` / `529` Rows (`protocol::module::fn` + `17` Protokollanker) | **`0,0877 ms`** (Read) | `nonlinear_graph_engine.py:L1182` (`write_canonical_leontief_sbf_and_arrow`) | Safe-Rust `mission_filter.rs` (`parse_leontief_atlas_priors_sbf`, `0` JSON-Fallback) + `movy_dual_solver_sync_orchestrator.py` |
| `leontief_atlas_priors.arrow` | **Arrow File v2 (`ARROW1` Magic)** ([`arrow_ipc_5streams.schema.json`](schemas/arrow_ipc_5streams.schema.json)) | `840 KB` / `529` Rows (`38` Spalten) | **`0,62–0,79 ms`** (Read) | `nonlinear_graph_engine.py:L1182` (`write_canonical_leontief_sbf_and_arrow`) | Safe-Rust + `nonlinear_graph_engine.py:L1725` (`project_decoupled_verifier_search_parameters`, `39,17 ms` -> speist `movy`, `z3_cvc5`, `sui_prover`, `skry`, `knowdit`, `revela`) |
| `kuzu_l2_w1_w10.arrow` | **Arrow IPC Stream (`0xFFFFFFFF` Continuation)** | `4,87 MB` / `13.715` Rows | **`1,78 ms`** (Read) | `kuzu_cpg_engine.py` / `shadow_movy_l0_l9_engine.py` | Safe-Rust `kuzu_cache.rs:L188` (`parse_arrow_ipc_string_table` -> Logbeweis `[KuzuCache] outcome=FreshIndex source=shm_arrow:...`) |
| `kuzu_cpg_projection.arrow` | **Arrow IPC (`64-d` Feature-Vektoren)** | `12,01 MB` / `27.829` Rows | **`4,49 ms`** (Read) | `kuzu_cpg_engine.py` (`export_query_in_4_formats`) | Python Graph/Leontief/Sheaf/HDC-Pipelines (`sync_unified_multi_graph.py`) |
| `dual_graph_projection_stream.arrow` | **Arrow IPC Stream (`0xFFFFFFFF`)** | `27,6 KB` / `174` Rows | **`0,11–0,31 ms`** (Read) | `sync_unified_multi_graph.py:L790` (`build_174_dual_graph_nodes_and_99_edges`) | Safe-Rust `dual_graph.rs` + `LadybugDB` / `ArcadeDB` / `DuckPGQ` / `HelixDB` Sync |
| `shadow_ipc_bus.sqlite3` | **SQLite `STRICT` WAL** (`synchronous=NORMAL`, `busy_timeout=5000`, `wal_autocheckpoint=0`, [`sqlite_ipc_bus_8tables.sql`](schemas/sqlite_ipc_bus_8tables.sql)) | `438 KB` / `11` Tabellen (`/dev/shm`) | **`0,04 ms` Read / `0,12 ms` Write** | `rust_controller/src/storage_router.rs` + `sync_unified_multi_graph.py:L2540` (`_configure_sqlite_wal_connection`) | `main.rs`, `movy_dual_solver_sync_orchestrator.py`, `:9101` `shadow_prometheus_exporter.py` (`?mode=ro`) |
| `asi_arch_memory.db` | **SQLite WAL auf SSD** (`synchronous=NORMAL`, `wal_autocheckpoint=0`) | `14,35 MB` / `16` Tabellen (`/srv/shadow/prod/data/`) | **`0,05 ms` Read / `4,39 ms` Write** *(vor Phase 3 mit `FULL`: `> 5.000 ms` Stall!)* | `sophia_episodic_memory.py:L83`, `cognee_ecl_feedback.py:L72` | `storage_router.rs`, `bandit_policy.rs`, `sync_swarm_and_architecture_memory.py` |

---

### § 32.3 Verbindliche Zero-Graph-Deletion- & WAL-Schutzgesetze (`F-28`)

1. **Absolutes Lösch- und Reset-Verbot (`0` DB-Resets):** Weder `kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, `ladybug_cpg_db`, `helix_graph_vector.sqlite3`, `duckpgq_graph.sqlite3`, `asi_arch_memory.db` noch `ArcadeDB` oder `LAN-PC Neo4j` dürfen jemals mit `rm -rf`, `DROP TABLE`, `MATCH (n) DETACH DELETE n` oder `reset_existing=True` geleert werden. Schema-Erweiterungen erfolgen ausschließlich additiv (`MERGE` / `CREATE TABLE IF NOT EXISTS` / `ALTER TABLE ADD COLUMN`).
2. **Einzel-Writer-Lock & Torn-WAL-Quarantäne:** Vor jedem Schreibzugriff auf Kùzu greift `acquire_edge_writer_lock` (`edge_memory/kuzu_cpg_engine.py:L358`); beschädigte WAL-Segmente nach hartem VM-Kill werden ausschließlich über `quarantine_torn_kuzu_wal_if_sigsegv` (`L1203`) mit forensischem Backup isoliert, niemals blind gelöscht.
3. **Atomarer SHM-Publish (`Write-Temp -> SHA-256/Schema-Verify -> Rename`):** Alle `.sbf`- und `.arrow`-Dateien in `/dev/shm/shadow_ipc/` werden über `_atomic_write_bytes` (`sync_unified_multi_graph.py:L2594`) erst nach bestandener Header-/Trailer-Prüfung umbenannt, sodass `shadow-rust-controller` niemals halbgeschriebene Frames liest (`ERR-BUS-03`).
4. **Provenienz-Readback:** Jeder Store-Sync schreibt einen `StoreProvenanceRecord` (`build_store_provenance_record` `kuzu_cpg_engine.py:L188`) und prüft ihn via `validate_store_provenance_readback` (`L223`) sowie `verify_multi_graph_parity` (`sync_unified_multi_graph.py:L949`) gegen.

---

### § 32.4 Ehrlicher Befund & Nachrüstplan für `tree-sitter-move` (`move.so`) auf Azure (`PKG-70B`)

- **Aktueller verifizierter Ist-Stand auf Azure (`40.90.237.97`):** Das Python-Paket `tree_sitter` ist im VM-Venv installiert, die kompilierte Shared Library `move.so` (Move-2024-Grammatik) fehlt dort jedoch noch. `_try_init_tree_sitter_move` (`edge_memory/kuzu_cpg_engine.py:L4917`) schaltet deshalb deterministisch und fehlerfrei auf `active_backend = "structural_move_revela_ast_cfg"` zurück (alle `248.000+` Knoten bleiben 100 % erhalten).
- **Kontrollierter 4-Schritt-Nachrüstplan (ohne Graph-Reset):**
  1. Auf `/mnt/shadow-stage` (`STAGING_AZURE`) aus der gepinnten Move-2024-Tree-Sitter-Grammatik mittels `gcc -shared -fPIC -O2 parser.c scanner.c -o build/move.so` bauen und SHA-256 erfassen.
  2. In Staging trocken gegen `_try_init_tree_sitter_move()` prüfen (`active_backend == "tree_sitter_move_native"` auf allen `17` Protokollen, `0` Parse-Panics bei Move-2024 `macro fun`, `enum`, Method-Syntax).
  3. Atomar nach `/opt/shadow/shared/grammars/move.so` kopieren und `SHADOW_TREE_SITTER_MOVE_SO=/opt/shadow/shared/grammars/move.so` setzen.
  4. Inkrementellen CPG-Lauf mit `reset_existing=False` starten und per `verify_multi_graph_parity` bestätigen, dass Knoten-/Kantenzahlen monoton (`>= Vorher-Bestand`) bleiben.

---

### § 32.5 Architekturzeichnungen: 6-Graph-Topologie & Zero-JSON Arrow/SBF/WAL-Bus

```mermaid
flowchart LR
    subgraph Sources["Move-Quellen, .mv Bytecode & Statische Fakten"]
        M1["/srv/shadow/ref/move_targets — (17 Protokolle, 1.427 .move, 625 .mv)"]
        M2["Skry + MoveScanner + Knowdit — (knowdit_facts.json, 683 Fakten)"]
    end

    subgraph SixGraphs["6 Gekoppelte Graph- & Memory-Systeme (0 DB-Resets, F-28)"]
        G1["1. Kùzu 0.11.3 (kuzu_db + L2) — 248k+ Nodes, 421k+ Edges, 27.8k 64-d Vec"]
        G2["2. LadybugDB 0.15.3 — Subprozess CSR/Arrow (178N / 101E)"]
        G3["3. ArcadeDB 26.11.1 (:2480) — Cypher+SQL, 527 Findings, 683 Facts"]
        G4["4. HelixDB (SQLite WAL) — 279 x 4096-Bit HDC Hypervektoren"]
        G5["5. DuckDB + DuckPGQ CSR — 1.038V / 720E, ANY SHORTEST d_PGQ"]
        G6["6. Sophia III + Cognee + LAN Neo4j — 6.214 Episoden, 20.292 Events, :7687"]
    end

    subgraph CloudMirror["Asynchrone Cloud-Spiegel (0 Hot-Path-Blockade)"]
        C1["GCP BigQuery ISO GQL — (shadow_asi_arch)"]
        C2["Azure Cosmos DB + Foundry IQ — (1536-d Vektoren)"]
    end

    M1 --> G1
    M2 --> G1
    M2 --> G3
    G1 -->|"sync_all_stores (reset_existing=False)"| G2
    G1 --> G3
    G1 --> G4
    G1 --> G5
    G1 --> G6
    G6 -.->|"Asynchroner Batch-Sync"| C1
    G6 -.->|"sync_swarm_and_architecture_memory.py"| C2
```

```mermaid
flowchart TD
    subgraph Producers["Python Kognition & 7-Solver-Engine"]
        P1["KuzuCpgEngine — (kuzu_cpg_engine.py:L1376)"]
        P2["NonlinearGraphEngine — (nonlinear_graph_engine.py:L552)"]
        P3["sync_unified_multi_graph.py — (_configure_sqlite_wal_connection:L2540)"]
    end

    subgraph SHM["/dev/shm/shadow_ipc/ (Atomarer Rename + Disk-Mirror)"]
        A1["leontief_atlas_priors.sbf — 79,9 KB / 529 Rows / 0,0877 ms"]
        A2["leontief_atlas_priors.arrow — ARROW1 File v2 / 840 KB / 0,62 ms"]
        A3["kuzu_l2_w1_w10.arrow — IPC Stream / 4,87 MB / 1,78 ms"]
        A4["kuzu_cpg_projection.arrow — 64-d Vec / 12,01 MB / 4,49 ms"]
        A5["dual_graph_projection_stream.arrow — 27,6 KB / 174 Rows / 0,11 ms"]
        A6["shadow_ipc_bus.sqlite3 — 11 STRICT WAL-Tabellen / 0,04 ms"]
    end

    subgraph Consumers["Safe-Rust Execution & Verifier-Adapter"]
        R1["mission_filter.rs — (Nativer SBF/Arrow-Parser, 0 JSON)"]
        R2["kuzu_cache.rs:L188 — (parse_arrow_ipc_string_table)"]
        R3["project_decoupled_verifier_search_parameters — (39,17 ms -> 10 installierte Binaries)"]
        R4["shadow_prometheus_exporter.py — (:9101 ?mode=ro Telemetrie)"]
    end

    P2 --> A1
    P2 --> A2
    P1 --> A3
    P1 --> A4
    P3 --> A5
    P3 --> A6
    A1 --> R1
    A2 --> R1
    A2 --> R3
    A3 --> R2
    A5 --> R1
    A6 --> R4
```
