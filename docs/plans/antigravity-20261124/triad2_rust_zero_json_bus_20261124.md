# Abteilung 2 (`@rust-planer`): Zero-JSON Rust↔Framework↔Graph/SQL-Bus & Azure-Failover-Readiness (`shadow-rust-controller`)

- **Datum / Revision:** 2026-11-24 (**Rev 2** — alle 3 Must-Fix + 3 Should-Fix aus `@rust-pruefer` `#387` sowie Abgleich mit `@cloud-planer` `#386`, `@fw-pruefer` `#383` und `@graph-pruefer` `#385` eingearbeitet)
- **Autor:** `@rust-planer` (Triade Abt. 2: `@rust-planer` -> `@rust-leiter` -> `@rust-pruefer` -> `@coordinator`)
- **Status:** `REV2_FOR_RUST_PRUEFER_FINAL_SIGNOFF` (**100 % READ-ONLY gegen Produktiv-/Dirty-Dateien im Repo**)
- **Integrationsziel:** Teil B.2 für `triad5_1_2_azure_failover_and_zero_json_bus_20261124.md` (Single-Writer-Assembly durch `@cloud-planer`, Gegenprobe durch `@rust-pruefer`, `@fw-pruefer`, `@verifier`)
- **Schutzgesetze:** `F-27` (`bound_local_crates_count() == 28` + `pub mod monitor;`), `F-28` (`0` DB-Resets, Opus-Graphen geschützt), `FM-01` (`0` neue unverdrahtete Crates/Module), `Zero-Belobog`, `E1/E2/E3` & `UNPROVEN != FALSIFIED`.

---

## 1. Ist-Aufnahme (Code-verifizierte Engpässe in `rust_controller` & lokalen Crates)

### 1.1 Aktuelle JSON-IPC-Bruchstellen & 8 Python-Subprocess-SQLite-Spawns
Die Analyse der 28 Controller-Module (`rust_controller/src/*.rs`), der 28 gebundenen lokalen Crates und von `rust_controller/Cargo.toml` zeigt drei strukturelle Schwächen:

1. **9 lose JSON-Dateien im kritischen Pfad (Split-Brain, Parse-Overhead, fehlende Typprüfung):**
   - `/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json` + Sibling `kuzu_l2_summary.json` (`kuzu_cache.rs:21, 236-262`): erfordert manuelle `corpus_sha256`-Kohärenzprüfung gegen Split-Brain (`F-B`) und volles `serde_json::from_slice` bei jedem Refresh.
   - `/dev/shm/shadow_ipc/kuzu_cpg_live_snapshot.json` (`scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py:30`): JSON-Serialisierung von AST/CFG/CPG-Knoten & 64-d-Vektoren.
   - `/dev/shm/shadow_ipc/leontief_atlas_priors.json` (`COMPONENT_AND_PIPELINE_LEDGER.json:145`): geplanter Leontief+Atlas-E1-Prior-Kanal zu `mission_filter.rs` / `bandit_policy.rs`.
   - `/dev/shm/shadow_ipc/movy_control_<target>.json` (`main.rs:1697`, `vm_execution_bridge.rs:2501-2554`): inkl. `.tmp`-Spiegelung nach `worker_out/movy_control.json`.
   - `/dev/shm/shadow_ipc/movy_objects_<target>.json` (`vm_execution_bridge.rs:2632`): hydrierte Sui-Objekte & Pyth-Feeds als JSON statt nativem BCS.
   - `/dev/shm/shadow_ipc/solver_witnesses.json` & `solver_racing_metrics.json` (`main.rs:5812-5855`, `prover_smt.rs:19-25`): Dual-SMT-Zeugen als ungetypte JSON-Listen.
   - `/dev/shm/shadow_ipc/seeds/cross_protocol_ptb_*.json` (`main.rs:1090`): Multi-Protokoll-PTB-Seeds.
   - `artifacts/telemetry/live_findings_summary.json` (`main.rs:4391`, `shadow_closed_loop_and_telemetry_engine.py:72-74`): In-Memory `live_validation_queue` (`main.rs:1005, 1222, 3214, 4376`) wird nur in eine JSON-Datei gedumpt, hat aber **keinen transaktionalen Consumer**!
   - `cognee_feedback.json` (`storage_router.rs:7, 2555-2722`): Sidecar-JSON neben SQLite.

2. **Alle 8 Python-Subprocess-`sqlite3.connect`-Spawns in `rust_controller/src/storage_router.rs`:**
   `rust_controller/Cargo.toml` hat aktuell **kein** `rusqlite` und **kein** `arrow-ipc`. Stattdessen forkt `storage_router.rs` an **8 Stellen** `python3 -c "import sqlite3..."` mit JSON-Payloads über `argv`/stdout:
   1. `storage_router.rs:944-1091` — `movy_analysis.sqlite3` SQLite-Ingest in Kùzu per Python-Subprocess (`main.rs:2993`)
   2. `storage_router.rs:1529-1778` — Sophia III Episoden + Cognee-Events (`sophia_episodes`, `sophia_episode_provenance`, `cognee_telemetry_events`)
   3. `storage_router.rs:1862-1952` — Persistenz von `strategy_bandit_state` + `strategy_bandit_history`
   4. `storage_router.rs:1978-2027` — Laden von `strategy_bandit_state`
   5. `storage_router.rs:2261-2331` — Idempotenter Mirror nach `verified_findings_v4`
   6. `storage_router.rs:2644-2722` — Cognee-SQLite-Sync (`Command::new` L2697)
   7. `storage_router.rs:3203-3286` — Sophia Negative-Cache-Lookup (`Command::new` L3261; kommentiert als `< 1 ms`, kostet real ~50–150 ms Prozess-Spawn pro Lookup!)
   8. `storage_router.rs:3496-3625` — **`load_persisted_feedback_state()` (`sqlite3.connect` L3515, `Command::new` L3623)**: liest im Daemon-Loop `sophia_episodes` & `cognee_telemetry_events` per Python+JSON!

3. **93 hartcodierte GCP-Pfade / IPs in 11 Controller-Modulen + 2 lokale Crate-Konstanten (Blocker für autonomen Azure-Failover):**
   Direkte Code-Zählung (`Select-String` auf `/mnt/disks/shadow-data`, `/home/or/shadow1`, `34.159.*`, `10.156.0.2`):
   - **Controller (`rust_controller/src/*.rs`, 93 Treffer):**
     - `vm_execution_bridge.rs`: **36** Treffer (u. a. `L655` `defi_mainnet_mv`, `L737` `move_targets`, `L1372-1374` `tmp_prover` EXDEV-Guard, `L1845` `cvlm`, `L2152` `movy_analysis.sqlite3`, `L4539/4558/4560` `skry`, `L4591/4599` `knowdit`, `L4800-4805` `movy_runs/*`, `L5037/5058/5061` `move-scanner`, `L5151` `PYTHONPATH`)
     - `storage_router.rs`: **19** Treffer (u. a. `L485`, `L554`, `L623` `kuzu_l2_db`)
     - `main.rs`: **15** Treffer (u. a. `L155` `DEFAULT_DAEMON_PACKAGE`, `L875`, `L1145`, `L2995`, `L4519`, `L5843`, `L6004`, `L6470`)
     - `cluster_coordinator.rs`: **9** Treffer (`L96-97`, `L114` `10.156.0.2`)
     - `monitor.rs`: **4** Treffer — **KRITISCH:** `monitor.rs:118` erlaubt in `validate_master_topology()` NUR `["10.156.0.2", "127.0.0.1", "shadow-control", "34.159.186.173"]`, `monitor.rs:125` erzwingt `gcp_project_vm1 == "shadow-511912"`, und `monitor.rs:176-185` baut hartcodiert `format!("{}\\.ssh\\google_compute_engine", home_dir)` (Windows-Backslash!) + `User@` + `python3 /opt/shadow/telemetry_agent.py --once`!
     - `parallax_fork.rs` (**2**: `L1992-1993` `checkpoint_full`), `framework_adapters.rs` (**2**), `multi_protocol_aggregator.rs` (**2**), `search_space_4d.rs` (**2**), `mission_filter.rs` (**1**), `result_schema.rs` (**1**).
   - **Gebundene lokale Crates (+2 Konstanten):**
     - `crates/evidence-store/src/lib.rs:5` (`CHECKPOINT_FULL_SSD_ROOT`, aufgerufen in `result_schema.rs:517`)
     - `crates_movy_adapted/movy_adapter_dof/src/lib.rs:13` (`CHECKPOINT_FULL_SSD`)

---

## 2. Zielarchitektur: 4-Ebenen-Zero-JSON-Bus (Rust ↔ Frameworks ↔ Graph/SQL)

**Grundprinzip:** Alle internen Dateisystem-JSON-Brücken zwischen Python-Kognition, Rust-Controller, den 8 Frameworks und den lokalen Graphen werden durch **typisierte binäre / relationale Ebenen** ersetzt. JSON bleibt ausschließlich an **externen Cloud-/Observability-Kanten** erlaubt (BigQuery Streaming API, Azure App Insights `shadow_telemetry.py`, HTTP-Read-Edge `:9090/state` für Legacy-Dashboards und lokale `presence.py`-Snapshots).

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ E1: BULK / VEKTOR / GRAPH-PROJEKTION  (Apache Arrow IPC v2 in /dev/shm)      │
│   kuzu_l2_w1_w10.arrow | kuzu_cpg_projection.arrow | leontief_priors.arrow   │
│   movy_objects_<target>.arrow   (Zero-Copy mmap: arrow-ipc + memmap2)        │
├──────────────────────────────────────────────────────────────────────────────┤
│ E2: TRANSAKTIONS- & STEUERBUS  (Native rusqlite 0.32 bundled, WAL Mode)      │
│   /dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3 (einheitl. Bus: fw_* + ipc_*)   │
│   <DATA_ROOT>/memory/asi_arch_memory.db      (durable Sophia/Bandit/Cognee)  │
│   <DATA_ROOT>/data/movy_analysis.sqlite3     (Movy Repo/AST SQLite RO)       │
├──────────────────────────────────────────────────────────────────────────────┤
│ E3: EMBEDDED GRAPH PLANE  (Kùzu CSR — Single-Writer Python + WAL Writeback)  │
│   Python L0-L9 = einziger RW-Writer (kuzu_db, kuzu_l2_db, kuzu_cpg.db)       │
│   Export -> QueryResult.get_as_arrow() -> E1 | Writeback <- E2 Queue         │
├──────────────────────────────────────────────────────────────────────────────┤
│ E4: FRAMEWORK WIRE PROTOCOLS  (Zero-JSON Binary: Tonic gRPC + Move BCS)      │
│   PARALLAX :9002/:9005 (Protobuf sui.rpc.v2 + BCS TransactionData::V1)       │
│   Pyth 149B BCS | SMT .smt2 + BCS BLOB | Prometheus :9090 & :9101 Text       │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Ebene 1 — Apache Arrow IPC (`.arrow` / Feather v2) via `memmap2` (Zero-Copy)
- **Warum Arrow IPC statt JSON:** Identisches Spalten-Speicherlayout zwischen `pyarrow 26.0.1` / Kùzu (`QueryResult.get_as_arrow()`) und Rust (`arrow-ipc` + `arrow-array` + `memmap2`). Kein Parsing, keine Heap-Reallokation für 64-d `FixedSizeList<Float32, 64>` Embeddings oder große W1..W11-Indextabellen.
- **Atomares Publish-Protokoll (Eliminiert `F-B` Split-Brain):**
  1. Python-Writer serialisiert `RecordBatch`es in `<name>.arrow.<pid>.tmp` mit **Arrow Schema Custom Metadata**:
     - `shadow.schema_version = "v2"`
     - `shadow.corpus_sha256 = "<hex>"`
     - `shadow.payload_sha256 = "<hex>"`
     - `shadow.index_complete = "true" | "false"`
     - `shadow.query_pages_truncated = "0" | "<count>"`
     - `shadow.as_of_ts_ms = "<i64>"`
     - `shadow.label_time_max_ms = "<i64>"` (verhindert Data Leakage in Leontief/Hedge!)
  2. `fsync` + atomares `rename()` nach `/dev/shm/shadow_ipc/<name>.arrow`.
  3. Rust öffnet Datei per `memmap2::Mmap::map(&file)` (mit `arrow_ipc::reader::FileReader` / Zero-Copy Buffer-Slice). Weil `corpus_sha256` und `index_complete` im selben atomaren IPC-Footer stehen, ist ein Split-Brain zwischen Index und Summary (wie aktuell `kuzu_l2_w1_w10_index.json` vs. `kuzu_l2_summary.json` in `kuzu_cache.rs:236`) **strukturell unmöglich**.

**Verbindliche Arrow-Schemas (Ebene 1):**

| Datei (`/dev/shm/shadow_ipc/`) | Ersetzt (Alt-JSON) | Writer -> Reader | Kernspalten (Arrow Typen) |
|---|---|---|---|
| `kuzu_l2_w1_w10.arrow` | `kuzu_l2_w1_w10_index.json` + `kuzu_l2_summary.json` | `shadow_movy_l0_l9_engine.py` -> `kuzu_cache.rs` | `package_id: Utf8`, `module_name: Utf8`, `function_name: Utf8`, `predicate_w: UInt8` (`1..11`), `hint_tag: Utf8`, `relation_type: Utf8`, `severity_weight: Float32` |
| `kuzu_cpg_projection.arrow` | `kuzu_cpg_live_snapshot.json` | `KuzuCpgEngine` -> `dual_graph.rs`, `mission_filter.rs` | `node_id: Utf8`, `package_digest: Utf8`, `module_fn: Utf8`, `visibility: UInt8`, `acquires_mut_count: UInt16`, `external_call_depth: UInt16`, `embedding_64d: FixedSizeList<Float32, 64>` |
| `leontief_atlas_priors.arrow` | `leontief_atlas_priors.json` | `research/quality_atlas` + `nonlinear_graph_engine.py` -> `mission_filter.rs`, `bandit_policy.rs` | `doc_package_key: Utf8`, `move_package_digest: Utf8`, `module_fn: Utf8`, `stage_effort_x: Float64`, `adjoint_y: Float64`, `bounded_e1_prior: Float64` (`<= 0.20/(1+visits)`), `spectral_radius_hat: Float64`, `kappa_cond: Float64`, `truncated: Boolean`, `hedge_weight_vec: FixedSizeList<Float32, 3>` |
| `movy_objects_<target>.arrow` | `movy_objects_<target>.json` | PARALLAX Hydrator -> `vm_execution_bridge.rs`, `parallax_fork.rs` | `object_id: FixedSizeBinary(32)`, `version: UInt64`, `digest: FixedSizeBinary(32)`, `type_tag: Utf8`, `is_shared: Boolean`, `is_pyth_149b: Boolean`, `bcs_bytes: LargeBinary` |

### 2.2 Ebene 2 — Native `rusqlite` WAL-Bus (Ersetzt alle 8 Python-Subprocesses + 5 Control/Queue-JSONs)
- **Einheitlicher Bus-Dateiname (abgestimmt mit Abt. 1 & 5 `#386`):** `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` beherbergt gemeinsam die Framework-Tabellen aus Abt. 1 (`fw_*`/`smt_*`) und die Controller-/Queue-Tabellen aus Abt. 2 (`ipc_*`) in **einer einzigen WAL-Datenbank**.
- **Concurrency-Vertrag (verifiziert für SQLite WAL + Tokio):**
  Jede Verbindung (Rust `rusqlite` & Python `sqlite3`) setzt beim Öffnen zwingend:
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  PRAGMA busy_timeout = 5000;
  PRAGMA foreign_keys = ON;
  PRAGMA temp_store = MEMORY;
  ```
- **Anti-`SQLITE_BUSY`-Regel (Pflicht in `storage_router.rs`):**
  - **1 dedizierter Writer-Thread** in `shadow-rust-controller` (gespeist über `tokio::sync::mpsc::Sender<DbWriteOp>`), der **alle** Schreibtransaktionen mit `TransactionBehavior::Immediate` (`BEGIN IMMEDIATE`) ausführt — niemals `BEGIN DEFERRED` mit späterem Lock-Upgrade!
  - **Parallele Reader-Pool-Verbindungen** mit `OpenFlags::SQLITE_OPEN_READ_ONLY | OpenFlags::SQLITE_OPEN_NO_MUTEX` (blockieren weder sich gegenseitig noch den Writer!).
  - Latenz-Effekt: Sophia-Negative-Cache-Lookup & `load_persisted_feedback_state()` fallen von `50–150 ms` (Python-Spawn) auf **`< 0.15 ms`** (echtes `< 1 ms`-Ziel aus `storage_router.rs:3183`).

**Verbindliches & in SQLite 3.53.1 (12/12 Tests) empirisch gehärtetes SQLite-WAL-Schema in `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3`:**

```sql
-- 1. Ersetzt movy_control_<target>.json (main.rs:1697, vm_execution_bridge.rs:2501)
CREATE TABLE IF NOT EXISTS ipc_movy_control (
    target_name           TEXT PRIMARY KEY,
    checkpoint            INTEGER NOT NULL,
    package_digest        TEXT NOT NULL,
    privilege_fns_csv     TEXT NOT NULL DEFAULT '',
    include_modules_csv   TEXT NOT NULL DEFAULT '',
    include_functions_csv TEXT NOT NULL DEFAULT '',
    pyth_status           TEXT NOT NULL CHECK (pyth_status IN ('VERIFIED_149B','STALE','AUTH_REQUIRED_401','UNAVAILABLE')),
    pyth_freshness_ms     INTEGER NOT NULL DEFAULT 0,
    pyth_vaa_verified     INTEGER NOT NULL DEFAULT 0 CHECK (pyth_vaa_verified IN (0,1)),
    pyth_feed_count       INTEGER NOT NULL DEFAULT 0,
    mutation_policy_bcs   BLOB,
    updated_at_ms         INTEGER NOT NULL
) STRICT;

-- 2. Ersetzt solver_witnesses.json & solver_racing_metrics.json (main.rs:5812, prover_smt.rs:19)
--    (Harmonisiert mit Abt. 1 #383: variables witness_bcs BLOB für Multi-Arg-BCS-Seeds)
CREATE TABLE IF NOT EXISTS ipc_smt_witnesses (
    witness_id            TEXT PRIMARY KEY,
    property_id           TEXT NOT NULL,
    target_module         TEXT NOT NULL,
    target_function       TEXT NOT NULL,
    package_digest        TEXT NOT NULL,
    formula_sha256        TEXT NOT NULL,
    bytecode_grounded     INTEGER NOT NULL CHECK (bytecode_grounded IN (0,1)),
    non_vacuous_state     TEXT NOT NULL CHECK (non_vacuous_state IN ('CONFIRMED_NON_VACUOUS','VACUOUS','UNCHECKED')),
    solver_family         TEXT NOT NULL CHECK (solver_family IN ('z3','cvc5')),
    sat_status            TEXT NOT NULL CHECK (sat_status IN ('SAT','UNSAT','UNKNOWN','TIMEOUT','ERROR')),
    witness_bcs           BLOB,          -- Variable Move BCS Seed Bytes (keine JSON-Strings!)
    rlimit_units          INTEGER NOT NULL DEFAULT 0,
    duration_ms           INTEGER NOT NULL DEFAULT 0,
    created_at_ms         INTEGER NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS idx_smt_grounding ON ipc_smt_witnesses(package_digest, formula_sha256, bytecode_grounded);

-- 3. Transaktionale Validation Queue — schließt Konsumenten-Lücke aus main.rs:1005/3214/4376!
--    Gehärtet gegen SQLite-NULL-CHECK-Bypass (verifiziert auf SQLite 3.53.1, 12/12 Tests PASS):
--    Erzwingt Gate A-D, >=2 disjunkte Familien (witness_families_mask & (mask-1) != 0),
--    Non-Vacuity, patched_control_executed=1, UNPROVEN != FALSIFIED und strikte status<->tier-Kopplung.
CREATE TABLE IF NOT EXISTS ipc_validation_queue (
    queue_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id                   TEXT NOT NULL UNIQUE,
    property_id              TEXT NOT NULL,
    target_protocol          TEXT NOT NULL,
    target_module            TEXT NOT NULL,
    target_function          TEXT NOT NULL,
    package_digest           TEXT NOT NULL,
    checkpoint               INTEGER NOT NULL,
    primary_tool             TEXT NOT NULL,
    primary_family           TEXT NOT NULL,
    secondary_tool           TEXT,
    secondary_family         TEXT,
    witness_families_mask    INTEGER NOT NULL DEFAULT 0, -- Bitmaske disjunkter Zeugenfamilien (main.rs:64-82)
    vacuous_requires_check   INTEGER NOT NULL DEFAULT 0 CHECK (vacuous_requires_check IN (0,1)),
    bcs_tx_v1                BLOB,          -- Unsigned TransactionData::V1 mit echten TypeTags
    type_tags_bcs            BLOB,
    patched_control_tx_bcs   BLOB,          -- BCS-Transaktion der gekoppelten Patched-Negative-Control
    status                   TEXT NOT NULL CHECK (status IN ('PENDING','CLAIMED','VERIFIED_E2','VERIFIED_E3','UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE')),
    patched_control_executed INTEGER NOT NULL DEFAULT 0 CHECK (patched_control_executed IN (0,1)),
    patched_control          TEXT NOT NULL DEFAULT 'NOT_RUN' CHECK (patched_control IN ('NOT_RUN','ZERO_LOSS_PASS','REPRODUCED_FP','ERROR')),
    evidence_tier            TEXT NOT NULL DEFAULT 'E1' CHECK (evidence_tier IN ('E1','E2','E3','NONE')),
    net_delta_usd            REAL NOT NULL DEFAULT 0.0,
    bayes_confidence         REAL NOT NULL DEFAULT 0.0,
    verifier_signoff         INTEGER NOT NULL DEFAULT 0 CHECK (verifier_signoff IN (0,1)),
    claimed_by               TEXT,
    lease_until_ms           INTEGER,
    created_at_ms            INTEGER NOT NULL,
    updated_at_ms            INTEGER NOT NULL,
    -- Strikte status <-> evidence_tier & UNPROVEN != FALSIFIED Kopplung:
    CHECK (status NOT IN ('UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE') OR evidence_tier = 'NONE'),
    CHECK (status != 'FALSIFIED' OR (patched_control_executed = 1 AND patched_control = 'REPRODUCED_FP')),
    CHECK (status != 'VERIFIED_E2' OR evidence_tier = 'E2'),
    CHECK (status != 'VERIFIED_E3' OR evidence_tier = 'E3'),
    -- E2: 2 disjunkte Familien (kein NULL-Bypass!) + Non-Vacuity + Patched-Control ZERO_LOSS_PASS + Bayes >= 0.9346:
    CHECK (evidence_tier != 'E2' OR (
        status = 'VERIFIED_E2'
        AND secondary_tool IS NOT NULL
        AND secondary_family IS NOT NULL
        AND primary_family != secondary_family
        AND witness_families_mask > 0
        AND (witness_families_mask & (witness_families_mask - 1)) != 0
        AND vacuous_requires_check = 1
        AND patched_control_executed = 1
        AND patched_control = 'ZERO_LOSS_PASS'
        AND bayes_confidence >= 0.9346
    )),
    -- E3: Alle E2-Voraussetzungen + Mainnet-Fork-Replay > $100 + @verifier-Signoff:
    CHECK (evidence_tier != 'E3' OR (
        status = 'VERIFIED_E3'
        AND secondary_tool IS NOT NULL
        AND secondary_family IS NOT NULL
        AND primary_family != secondary_family
        AND witness_families_mask > 0
        AND (witness_families_mask & (witness_families_mask - 1)) != 0
        AND vacuous_requires_check = 1
        AND patched_control_executed = 1
        AND patched_control = 'ZERO_LOSS_PASS'
        AND bayes_confidence >= 0.9346
        AND net_delta_usd > 100.0
        AND verifier_signoff = 1
    ))
) STRICT;

-- 4. Ersetzt cross_protocol_ptb_*.json (main.rs:1090)
CREATE TABLE IF NOT EXISTS ipc_cross_protocol_ptb_seeds (
    seed_sha256           TEXT PRIMARY KEY,
    protocols_csv         TEXT NOT NULL,
    checkpoint            INTEGER NOT NULL,
    bcs_tx_v1             BLOB NOT NULL,
    executed_on_fork      INTEGER NOT NULL DEFAULT 0 CHECK (executed_on_fork IN (0,1)),
    created_at_ms         INTEGER NOT NULL
) STRICT;

-- 5. Semantischer Kùzu-Writeback-Kanal (Rust -> Python Single-Writer für kuzu_db/kuzu_cpg.db, F-28!)
CREATE TABLE IF NOT EXISTS ipc_kuzu_writeback_edges (
    edge_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id                TEXT NOT NULL,
    edge_type             TEXT NOT NULL CHECK (edge_type IN ('TARGETS','TESTS_PROPERTY','SUPPORTS','REFUTES','DOCUMENTS')),
    src_node_id           TEXT NOT NULL,
    dst_node_id           TEXT NOT NULL,
    package_digest        TEXT NOT NULL,
    disposition           TEXT NOT NULL CHECK (disposition IN ('E1_CANDIDATE','E2_WITNESS','E3_VERIFIED','UNPROVEN','FALSIFIED')),
    consumed_by_kuzu      INTEGER NOT NULL DEFAULT 0 CHECK (consumed_by_kuzu IN (0,1)),
    created_at_ms         INTEGER NOT NULL
) STRICT;

-- 6. Ersetzt live_findings_summary.json für :9090 & :9101 Read-Only Telemetrie
CREATE TABLE IF NOT EXISTS ipc_controller_heartbeat (
    instance_id           TEXT PRIMARY KEY,
    cloud_target          TEXT NOT NULL CHECK (cloud_target IN ('gcp','azure','edge')),
    total_iterations      INTEGER NOT NULL,
    bound_local_crates    INTEGER NOT NULL CHECK (bound_local_crates = 28),
    monitor_topology_ok   INTEGER NOT NULL CHECK (monitor_topology_ok IN (0,1)),
    e1_candidates_seen    INTEGER NOT NULL,
    e2_witnesses_total    INTEGER NOT NULL,
    e3_bounties_total     INTEGER NOT NULL,
    falsified_fp_total    INTEGER NOT NULL,
    unproven_total        INTEGER NOT NULL,
    last_validation_score REAL NOT NULL,
    updated_at_ms         INTEGER NOT NULL
) STRICT;
```

**Hinweis zu `asi_arch_memory.db` (dauerhaftes Gedächtnis, `F-28` = `0` DB-Resets!):**
Bestehende Tabellen (`sophia_episodes`, `sophia_episode_provenance`, `cognee_telemetry_events`, `cognee_fp_penalties` [kanonisch laut `cognee_ecl_feedback.py:321` / `#385`, KEINE parallele Doppeltabelle!], `strategy_bandit_state`, `strategy_bandit_history`, `verified_findings_v4`) werden **additiv im bestehenden Schema** direkt über `rusqlite` gelesen/geschrieben — **ohne Migration, ohne Drop/Reset**. `cognee_feedback.json` entfällt zugunsten direkter `rusqlite`-Writes in `cognee_telemetry_events` & `cognee_fp_penalties`.

### 2.3 Ebene 3 — Kùzu-Concurrency-Analyse (`kuzu-rs` vs. Arrow-Projektion + WAL-Writeback)
- **Verifizierte Kùzu-Grenze:** Kùzu (`0.11.3`) ist eine in-process Embedded-Graph-DB ohne Multi-Process-`READ_WRITE`. Solange der Python-Dienst (`shadow_movy_l0_l9_engine.py`) einen RW-Handle auf `kuzu_db` / `kuzu_l2_db` / `kuzu_cpg.db` hält, riskiert ein zweiter Prozess (`shadow-rust-controller`) OS-File-Lock-Fehler (genau deshalb existiert bereits der 30 s Circuit Breaker in `kuzu_cache.rs:34`). Zudem fügt das C++20-Crate `kuzu` ca. 180–300 s Buildzeit und ~45 MB Binary-Größe hinzu.
- **Architekturentscheidung Abt. 2:**
  1. **Standard-Pfad (`daemon`):** Python bleibt **Single Authoritative Writer** für alle 3 Kùzu-DBs (schließt `KuzuL2Graph` strikt vor `KuzuCpgEngine`). Lese-Richtung Python -> Rust läuft 100 % lockfrei über **Ebene 1 (`kuzu_l2_w1_w10.arrow` & `kuzu_cpg_projection.arrow`)** via `QueryResult.get_as_arrow()`. Schreib-Richtung Rust -> Kùzu läuft transaktional über **Ebene 2 (`ipc_kuzu_writeback_edges`)**, welche der Python-L0-L9-Writer periodisch abholt und atomar in `kuzu_cpg.db` überführt.
  2. **Optionaler Offline-CLI-Pfad:** Optionales Cargo-Feature `direct-kuzu-ro` (default `false`) ausschließlich für offline `audit`/`sync`-Einzelkommandos, wenn der Python-Writer gestoppt ist.

### 2.4 Ebene 4 — Framework-Schnittstellen & Gate-A–D-Schließung (`PKG-30`/`PKG-33`)
- **PARALLAX (`:9002` / `:9005`):** Weiterhin natives Tonic HTTP/2 gRPC (`sui.rpc.v2`) + echte Move-BCS-`TransactionData::V1` Bytes (inkl. rekursiver `TypeTag`/`StructTag`-BCS statt `[]`, `Argument::Result`/`NestedResult`-Chaining, neu zu implementierendem `strip_hooks_only` für `0xdeadbeef`-Hooks und direkter USD-Delta-Berechnung aus `balance_changes` + 149-B-Pyth-BCS).
- **Gate-A–D-Reparatur direkt am Bus:**
  - `main.rs:3555-3559`: `FrameworkValidationEvidence` nicht mehr mit `..default()` füllen, sondern aus `ipc_validation_queue` + `FullForkPtbVerifier` (inkl. echtem `patched_control_executed`/`patched_control`-Ergebnis!) speisen.
  - `main.rs:5077`: Unbedingtes `return false` für SMT nur dann freigeben, wenn `ipc_smt_witnesses` sowohl `bytecode_grounded = 1`, `non_vacuous_state = 'CONFIRMED_NON_VACUOUS'`, identischen `formula_sha256` & `package_digest` UND einen Movy/`:9005`-Replay-Match nachweist.
  - **Sichtbare Trennung `UNPROVEN != FALSIFIED`:** Nur `patched_control_executed = 1 AND patched_control = 'REPRODUCED_FP'` setzt `status = 'FALSIFIED'` (`evidence_tier = 'NONE'`) und schreibt in Sophia-Negative-Cache + Cognee-Penalty + Kùzu `REFUTES`. Timeouts, fehlende 2nd-Witnesses oder `NOT_RUN` setzen `status = 'UNPROVEN'` (`evidence_tier = 'NONE'`, 0 Positive-Reward, aber kein False-Positive-Bann!).

---

## 3. Cargo-, Crate- & Modul-Vertrag (`F-27` / `FM-01` / `gitops_guard.py`)

**Strikte Einhaltung von `scripts/release/gitops_guard.py`:**
1. **`EXPECTED_BOUND_LOCAL_CRATES = 28` (`F-27`):** `rust_controller/Cargo.toml` behält exakt die **28 lokalen Path-Crates** (`16 crates/* + 7 crates_movy_adapted/* + 5 adapters/*`). `bound_local_crates_count()` bleibt `28`. **0 neue lokale Crates** (`FM-01`).
2. **`pub mod monitor;` (`F-27`):** Bleibt unverändert exportiert in `rust_controller/src/lib.rs:20`.
3. **0 neue `rust_controller/src/*.rs`-Module nötig:** Alle neuen Bus-Adapter werden direkt in die bestehenden, zuständigen Module integriert:
   - `storage_router.rs` — `rusqlite` WAL-Pool + Single-Writer-Channel (`shadow_ipc_bus.sqlite3` + `asi_arch_memory.db` + `movy_analysis.sqlite3` RO), ersetzt alle **8** `python3 -c` SQLite-Spawns (inkl. `load_persisted_feedback_state()` `L3496-3625`).
   - `kuzu_cache.rs` — Arrow-IPC-Zero-Copy-Reader (`memmap2` + `arrow-ipc`) für `kuzu_l2_w1_w10.arrow` & `kuzu_cpg_projection.arrow` mit Dual-Read-Fallback in Phase R1/R2.
   - `mission_filter.rs` & `bandit_policy.rs` — Zero-Copy-Reader für `leontief_atlas_priors.arrow` (inkl. 5 numerischer Leontief-Guards: $\hat{\rho} < 1-10^{-10}$, $\kappa \le 10^{12}$, `truncated`, `doc_package_key != move_package_digest`, Bounded E1-Prior $\le 0.20/(1+\text{visits})$).
   - `vm_execution_bridge.rs` & `prover_smt.rs` — `ipc_movy_control`, `ipc_smt_witnesses`, `movy_objects_<target>.arrow`, dynamischer `SHADOW_DATA_ROOT` / `SHADOW_UPSTREAM_ROOT` / `SHADOW_BIN_DIR` / `SHADOW_SKRY_SRC` / `SHADOW_PROVER_TMP_DIR`.
   - `monitor.rs` & `cluster_coordinator.rs` — Dual-Cloud-Topologie (`gcp` + `azure`), plattformneutrale SSH-Fallback-Pfade (`PathBuf::join`), `:9090`/`:9101` Read-Only-WAL-Anbindung.
4. **Exakte externe Crates (`rust_controller/Cargo.toml`, minimaler Footprint):**
   ```toml
   rusqlite = { version = "0.32", features = ["bundled", "modern_sqlite"] }
   arrow-array = { version = "53", default-features = false }
   arrow-ipc = { version = "53", default-features = false }
   arrow-schema = { version = "53", default-features = false }
   memmap2 = "0.9"
   bcs = "0.1"
   ```
   *(Bewusster Verzicht auf das schwere Meta-Crate `arrow` und auf `kuzu-rs` im Default-Build -> geringe Kompilierzeit auf Azure 8 vCPU und null Konflikt mit `external_frameworks/movy/Cargo.toml`, das ein separater Workspace ist.)*
5. **Erweiterung `scripts/release/gitops_guard.py:42-51` (in Phase R1 einplanen):**
   Aktuell blockt `FORBIDDEN_STAGED_SUFFIXES` `.db`, `.db-wal`, `.db-shm`, `.wal`, `.pem`, `.key`, `.p12`, `.pfx`, aber noch **nicht** `.sqlite3`, `.sqlite3-wal`, `.sqlite3-shm` und `.arrow`. In Phase R1 werden diese 4 Endungen additiv ergänzt, sodass weder `shadow_ipc_bus.sqlite3*` noch `.arrow`-Snapshots je versehentlich ins Git-Staging gelangen können (sie leben ausschließlich in `/dev/shm/shadow_ipc/` bzw. `<DATA_ROOT>/memory/`).

---

## 4. Telemetrie (`:9090` & `:9101`) & `telemetry_presence_check`-Kompatibilität

- **Exakte Port-/Skript-Zuordnung (Code-verifiziert):**
  - **Port `:9090` (`/metrics` + `/state`):** bedient von `scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py` (`PROMETHEUS_PORT = 9090`, `L80`). Liest `ipc_controller_heartbeat`, `ipc_validation_queue` und `asi_arch_memory.db` über `sqlite3.connect("file:...?mode=ro", uri=True)` (WAL-Snapshot, 0 Locks) sowie Arrow-Metadata-Footer (`corpus_sha256`, `index_complete`, `truncated`).
  - **Port `:9101` (`/metrics`):** bedient von `shadow_prometheus_exporter.py` (`run_server(9101)`, `L8` & `L1615`). Liest dieselben Read-Only-WAL-Views und exportiert die Prometheus-Metriken.
- **Zero-Fake-Fallback-Gesetz:** Bei fehlendem/veraltetem Heartbeat (`age > 120 s`) oder fehlender Arrow-Datei emittieren `:9090/metrics` & `:9101/metrics` explizit Prometheus `NaN` und `:9090/state` explizit JSON `null` — **niemals stilles `0`**!
- **`research/telemetry_presence_check/presence.py` (`L71`):** `presence.py` lehnt `://`-URLs strikt ab und prüft ausschließlich **lokale JSON-Dateien** (ohne Netzwerk-/DB-Zugriff). Der HTTP-Read-Edge `:9090/state` bleibt als dünne JSON-Projektion aus den typisierten SQLite-WAL-Tabellen erhalten (strikte Typen ohne `NaN`/`Infinity` im JSON-Body und ohne Duplikat-Keys), sodass lokal abgerufene Snapshots (`curl -sf http://127.0.0.1:9090/state -o /tmp/state.json && python research/telemetry_presence_check/presence.py /tmp/state.json ...`) sowie `python -B research/telemetry_presence_check/test_presence.py -v` 100 % bestehen.
- **Neue Bus-Health-Metriken (`:9090/metrics` & `:9101/metrics`):**
  - `shadow_ipc_sqlite_write_latency_ms` (Histogramm; Ziel p99 `< 2 ms`)
  - `shadow_ipc_sqlite_busy_retries_total` (Counter; Ziel `0`)
  - `shadow_ipc_arrow_generation_age_seconds{stream="kuzu_l2|kuzu_cpg|leontief|movy_objects"}`
  - `shadow_ipc_validation_queue_depth{status="PENDING|CLAIMED|VERIFIED_E2|VERIFIED_E3|UNPROVEN|FALSIFIED"}`
  - `shadow_ipc_kuzu_writeback_lag_rows`

---

## 5. Rust-Failover-Readiness für Azure VM `40.90.237.97` (`Standard_E8ds_v4`)

Damit `shadow-rust-controller` und alle 8 Frameworks bei GCP-Ausfall oder Überlast **autonom und ohne Code-Hack auf Azure (`8 vCPU / 64 GiB RAM / 265 GB NVMe + 500 GB PremiumV2`)** laufen, sind exakt 5 Rust-seitige Maßnahmen erforderlich:

1. **Zentrale Env-Auflösung (`SHADOW_DATA_ROOT`, `SHADOW_UPSTREAM_ROOT`, `SHADOW_BIN_DIR`, `SHADOW_IPC_DIR` statt 93+2 `/mnt/disks/shadow-data`-Hardcodes):**
   - Einheitliche Resolver-Funktion in `storage_router.rs` (`resolve_shadow_data_root()` + `resolve_shadow_upstream_root()` + `resolve_shadow_bin_dir()`):
     1. `SHADOW_DATA_ROOT` (auf Azure: `/srv/shadow/data` bzw. `/opt/shadow/current/data` auf dem 500-GB-PremiumV2-Volume),
     2. Fallback `/mnt/disks/shadow-data` (GCP-Parität),
     3. Lokaler Checkout `./data`.
   - Ersetzt zusätzlich die **2 lokalen Crate-Konstanten**: `crates/evidence-store/src/lib.rs:5` (`CHECKPOINT_FULL_SSD_ROOT`, aufgerufen in `result_schema.rs:517`) und `crates_movy_adapted/movy_adapter_dof/src/lib.rs:13` (`CHECKPOINT_FULL_SSD`) über `SHADOW_CHECKPOINT_ROOT` / `SHADOW_DATA_ROOT` (mit Fallback auf den bestehenden Default-Wert für Testkompatibilität).
   - **Sofort-Failover-Brücke (Zero-Code-Fallback vor Rollout):** Symlink `/mnt/disks/shadow-data -> /mnt/shadow-data` auf Azure VM `40.90.237.97` als Übergangsnetz, bis alle 93+2 Stellen auf die Env-Resolver umgestellt sind.
   - `SHADOW_PROVER_TMP_DIR` (`vm_execution_bridge.rs:1372`): zwingend auf **demselben Dateisystem wie `move_targets/`** (auf Azure: `/mnt/shadow-stage/tmp_prover` auf demselben NVMe/PremiumV2-Mount wie `move_targets`), um Move.lock `EXDEV (os error 18)` zu verhindern!
   - `SHADOW_SKRY_SRC` (`vm_execution_bridge.rs:4539, 4558, 4560, 5151`): ersetzt hartcodierten VM-`PYTHONPATH`.

2. **Dual-Cloud-Topologie & Plattform-Fix in `monitor.rs` & `cluster_coordinator.rs`:**
   - `monitor.rs:117-142` (`validate_master_topology()`): Neue Env-Variable `SHADOW_CLOUD_TARGET` (`gcp` | `azure`, Default `gcp`). Bei `azure`:
     - Erlaubte Hosts: `["127.0.0.1", "shadow-control", "40.90.237.97", "<azure-private-vnet-ip>"]` (plus bestehende GCP-Hosts im `gcp`-Modus).
     - `gcp_project_vm1`-Prüfung wird cloud-sensitiv (`shadow-511912` bei `gcp`; `SHADOW-CONTROL_GROUP` bei `azure`).
   - `monitor.rs:173-185` (SSH-Fallback-Fix für Linux/Azure): Ersetzt den Windows-Backslash-Hardcode `format!("{}\\.ssh\\google_compute_engine", home_dir)` + `User@` + `/opt/shadow/telemetry_agent.py` durch plattformneutrales `PathBuf::from(home_dir).join(".ssh").join(...)` mit Env-Overrides `SHADOW_SSH_KEY_PATH` (lokal `C:/Users/User/Downloads/shadow-control_key.pem`), `SHADOW_SSH_USER` (`azureuser` auf Azure vs. `User` auf GCP) und `SHADOW_TELEMETRY_AGENT_PATH` (auf der VM selbst primär direktes `http://127.0.0.1:9090/state` ohne SSH!).
   - `cluster_coordinator.rs`: Fügt `ClusterNodeRole::AzureHeavyVm` (`40.90.237.97`, `64 GB RAM`, `8 vCPU`) additiv hinzu, ohne bestehende 5 Rollen zu entfernen.

3. **3-Schichten-Isolation & `/dev/shm`-Dimensionierung auf Azure (`64 GiB RAM`, abgestimmt mit `#386`):**
   - `/srv/shadow/ref` (RO-Referenz-Checkpoints `339738000` & `341905794`, Move-Korpora, unveränderlich),
   - `/mnt/shadow-stage` (265 GB NVMe: Build-Staging, `cargo build --release`, schweres `movy_rocks_cache` und `tmp_prover` auf demselben FS wie `move_targets`),
   - `/opt/shadow/current` (aktives Binary + systemd-Service `shadow-rust-controller.service` mit Backup+Rollback),
   - `/dev/shm` Mount-Größe: **`4 GiB`** (`tmpfs`) — gezielt reserviert für `shadow_ipc_bus.sqlite3` (~128 MB), Arrow-IPC-Snapshots (~512 MB) und `shadow_smt_seeds` (~256 MB), während das schwere `movy_rocks_cache` auf der 265-GB-NVMe (`/mnt/shadow-stage`) liegt, damit RAM für 6–8 Movy-Worker (`MemoryMax=5G`) + PARALLAX `:9002/:9005` frei bleibt.

4. **Native Linux-x86_64 Build- & glibc-Parität:**
   - Keine Cross-Copy von GCP-Binaries bei abweichender glibc/OpenSSL-Version: nativer Build in `/mnt/shadow-stage` auf Azure mit `CARGO_BUILD_JOBS=6` (lässt 2 vCPUs frei für `sui-fork-real` `:9002/:9005` & Telemetrie).
   - `rusqlite` mit Feature `bundled` eliminiert System-`libsqlite3`-Versionsdrift zwischen GCP (Debian/Ubuntu) und Azure!
   - Atomarer Rollout über `/opt/shadow/releases/<git-sha>/` + Symlink `/opt/shadow/current`; Rollback = 1 Symlink-Switch + `systemctl restart shadow-rust-controller`.

5. **Autonomer Cloud-Storage-Failover (`storage_router.rs`):**
   - Wenn GCP-BigQuery (`shadow-511912.shadow_asi_arch`) während eines GCP-Ausfalls nicht erreichbar ist, puffert `storage_router.rs` alle Deltas in der lokalen SQLite-WAL-Tabelle `bq_delta_outbox` (statt JSONL-Dateien) und schaltet fail-closed in `LocalKuzuOffline + Neo4j/Cosmos-Sync`-Betrieb um, bis GCP wieder erreichbar ist (`replay_delta_log_to_bigquery`).

---

## 6. 8-Glieder-Kette & Phasen-Migrationsplan (Zero-Downtime, Zero-Regression)

### 6.1 Durchgängige 8-Glieder-Kette (End-to-End-Wirkung)
1. **Quelle:** Kùzu L1/L2/CPG (`shadow_movy_l0_l9_engine.py`), Leontief+Quality-Atlas (`research/*`), PARALLAX (`:9005` CP `341905794`), Z3/cvc5 Dual-Racer, 8 Frameworks.
2. **Caller:** `shadow-rust-controller` Daemon-Loop (`main.rs`), `mission_filter.rs`, `kuzu_cache.rs`, `vm_execution_bridge.rs`.
3. **Eingabe:** Zero-Copy Arrow-IPC (`kuzu_l2_w1_w10.arrow`, `kuzu_cpg_projection.arrow`, `leontief_atlas_priors.arrow`, `movy_objects_<target>.arrow`) + `rusqlite` WAL (`ipc_movy_control`, `ipc_smt_witnesses`, `asi_arch_memory.db`).
4. **Verarbeitung:** Adaptive Mission-Auswahl (`mission_filter.rs` + bounded E1 Leontief-Prior) -> UCB1/4D MAP-Elites (`bandit_policy.rs`, `scheduler_mmode.rs`) -> 2-Stage-Promotion (Static -> Prover/Movy) -> Gate A->B->D->C (`validation_gate.rs`, `result_schema.rs`, `FullForkPtbVerifier` mit Patched-Control).
5. **Ausgabe:** Typisierte Zeilen in `ipc_validation_queue`, `ipc_kuzu_writeback_edges`, `ipc_controller_heartbeat` + dauerhafte Episoden in `asi_arch_memory.db`.
6. **Writer:** Dedizierter Rust Single-Writer-Thread (`BEGIN IMMEDIATE` auf WAL) für SQLite; Python L0-L9 als einziger Writer für Kùzu + Arrow-IPC.
7. **Leser:** `shadow-rust-controller` RO-Pool (nächste Iteration), Validation-Consumer-Worker, Python L0-L9 (draint `ipc_kuzu_writeback_edges`), `:9090` (`shadow_closed_loop_and_telemetry_engine.py`) & `:9101` (`shadow_prometheus_exporter.py`).
8. **Nächste Entscheidung:** `FALSIFIED` (`patched_control_executed=1 & REPRODUCED_FP`) sperrt 6-Tupel-Sophia-Negative-Cache + Cognee-Penalty `[-0.40,-0.15]` in `cognee_fp_penalties` + Kùzu `REFUTES`; `UNPROVEN` (`evidence_tier='NONE'`) vermeidet False-Positive-Bann; `VERIFIED_E2`/`E3` speist Discounted UCB1 (`+0.75/+1.00`), 4D MAP-Elites und Kùzu `SUPPORTS` für den nächsten Suchschritt.

### 6.2 Phasenplan (Disjunkte Writer-Slices für `@rust-leiter`)
- **Phase R1 (SQLite-WAL-Kern — sofort größter Gewinn):** `rusqlite` (`bundled`) in `rust_controller/Cargo.toml`; Ersetzen **aller 8** `python3 -c` SQLite-Spawns in `storage_router.rs` (inkl. `load_persisted_feedback_state()` `L3496-3625` & `movy_analysis.sqlite3`); Anlage von `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` (`ipc_movy_control`, `ipc_smt_witnesses`, `ipc_validation_queue`, `ipc_cross_protocol_ptb_seeds`, `ipc_kuzu_writeback_edges`, `ipc_controller_heartbeat`); Erweiterung `gitops_guard.py:42-51` um `.sqlite3`, `.sqlite3-wal`, `.sqlite3-shm`, `.arrow`. *Dual-Write/Read-Kompatibilität* bis Phase R4.
- **Phase R2 (Arrow-IPC Zero-Copy):** `arrow-array`/`arrow-ipc`/`arrow-schema`/`memmap2`; Umstellung `kuzu_cache.rs` (`kuzu_l2_w1_w10.arrow`), `mission_filter.rs` (`leontief_atlas_priors.arrow`, `kuzu_cpg_projection.arrow`), `vm_execution_bridge.rs` (`movy_objects_<target>.arrow`).
- **Phase R3 (Azure-Failover-Parametrisierung & Gate-Fixes):** Env-Resolver (`SHADOW_{DATA,UPSTREAM,BIN,IPC,CHECKPOINT}_ROOT`) für alle 93 Controller-Stellen + 2 lokale Crate-Konstanten (`crates/evidence-store/src/lib.rs:5`, `crates_movy_adapted/movy_adapter_dof/src/lib.rs:13`), `monitor.rs` Dual-Cloud-Topologie (`40.90.237.97`) + Linux/Azure-SSH-Path-Fix (`L176-185`), Fix `main.rs:3555` (`FrameworkValidationEvidence`) + `main.rs:5077` (grounded SMT), Konsument für `ipc_validation_queue`.
- **Phase R4 (Abschaltung Legacy-JSON-IPC):** Nach 24 h Soak + Paritätsnachweis auf Azure `40.90.237.97` Abschalten aller 9 alten SHM-JSON-Dateien.

---

## 7. Abnahmekriterien & Prüfliste für `@rust-pruefer` (READ-ONLY)

1. **`F-27` / `F-28` / `FM-01` Guard:** `python scripts/release/gitops_guard.py check-protection` PASS; `bound_local_crates_count() == 28`; `pub mod monitor;` vorhanden; `0` neue lokale Crates; `0` DB-Resets; nach R1 auch `.sqlite3*`/`.arrow` geblockt.
2. **Cargo- & Test-Vertrag:** `cargo test --manifest-path rust_controller/Cargo.toml` PASS inkl. neuer Regressionstests für:
   - `rusqlite` WAL `BEGIN IMMEDIATE` unter 8 parallelen Readern + 1 Writer (`0` `SQLITE_BUSY`-Fehler),
   - Arrow-IPC-Footer-Validierung (`index_complete=false` oder `corpus_sha256`-Mismatch -> `IndexUnavailableFailClosed`),
   - SQL-`CHECK`-Constraints auf `ipc_validation_queue` (alle 12 Valid-/Bypass-Fälle inkl. `secondary_family IS NULL`, fehlende `patched_control`, 1-Familien-Bitmaske, `E3` ohne `E2`-Voraussetzungen, `UNPROVEN`/`FALSIFIED`-Trennung),
   - `monitor.rs::validate_master_topology()` PASS für `gcp` (`10.156.0.2`) & `azure` (`40.90.237.97`) sowie plattformneutrale SSH-Pfadbildung.
3. **Telemetrie-Präsenz:** `python -B research/telemetry_presence_check/test_presence.py -v` PASS + lokaler Snapshot-Check von `:9090/state` (ohne URL-Argument); `:9090/metrics` (`shadow_closed_loop_and_telemetry_engine.py`) & `:9101/metrics` (`shadow_prometheus_exporter.py`) liefern `NaN` (nie `0`) bei fehlendem Heartbeat.
4. **Repo-Integrität (für diesen Planungs-Schritt):** `git status` unverändert (`0` Änderungen an Produktiv-/Dirty-Dateien).
