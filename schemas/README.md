# Zentrales Schema-Register (`schemas/`) — Project SHADOW (`PKG-53`)

Dieses Verzeichnis ist die **einzige verbindliche Schema-Wahrheit** für alle binären Zero-JSON-IPC-Ströme, SQLite-STRICT-Tabellen, Kùzu-SHM-Indizes, die `17` Sui-Protokolle + `4` Oracles sowie die Umgebungs-Trennung (`DEVELOPMENT` / `GATE_AND_CI` / `STAGING` / `PRODUCTION` / `PROTECTED_REFERENCE`).

> **PKG162-Inventur (2026-12-29):** Im Verzeichnis existieren aktuell **11 Dateien: 9 JSON-Schemas/Kataloge plus 1 SQLite-DDL plus dieses README**. Alle 9 JSON-Dateien wurden auf fehlende aktuelle Felder/Status geprüft. `adx_project_index`, `kuzu_l2_shm_index` und `sbf_v1_priors` blieben unverändert, weil ihre aktuellen Verträge bereits ausreichen; keine neuen Schemaplatzhalter oder produktiven Counts wurden erfunden.

> [!IMPORTANT]
> **Kanonische Referenz:** [shadow1_full_architecture_master_plan.md (`§27–§31`)](../shadow1_full_architecture_master_plan.md#L1189-L1468) · **Umgebungs-Matrix:** [config/environments.json](../config/environments.json) · **Stufen-Pläne (`Stufe 1–7`):** [docs/plans/stages/README.md](../docs/plans/stages/README.md).

## Verbindliche Schemata

| Datei | Zweck & Verhinderte Fehlerklasse | Produzent (`Writer`) | Konsument (`Reader`) |
| :--- | :--- | :--- | :--- |
| [sbf_v1_priors.schema.json](sbf_v1_priors.schema.json) | Binärvertrag `SHADOW_SBF_V1` (`68B` Header + UTF-8 + `41B` Record + `40B` SHA-256 Trailer) inkl. `Guard 1..5` (`ERR-BUS-02`) | `write_canonical_leontief_sbf_and_arrow()` | `rust_controller/src/mission_filter.rs` (`parse_leontief_atlas_priors_sbf`) |
| [arrow_ipc_5streams.schema.json](arrow_ipc_5streams.schema.json) | Strikte Trennung der 5 `.arrow`-Artefakte nach **Arrow File v2 (`ARROW1`)** vs. **Arrow IPC Stream (`0xFFFFFFFF`)** (`ERR-BUS-01`, `ERR-BUS-02`) | `kuzu_cpg_engine.py`, `sync_unified_multi_graph.py` | `mission_filter.rs`, `storage_router.rs`, `LadybugDB`, `DuckPGQ` |
| [sqlite_ipc_bus_8tables.sql](sqlite_ipc_bus_8tables.sql) | DDL aller `8 STRICT` WAL-Tabellen in `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` + View `ipc_streaming_telemetry` (`?mode=ro` Exporter) | `rust_controller/src/storage_router.rs` | `main.rs`, `movy_dual_solver_sync_orchestrator.py`, `shadow_prometheus_exporter.py` |
| [kuzu_l2_shm_index.schema.json](kuzu_l2_shm_index.schema.json) | Kohärenzvertrag für `kuzu_l2_w1_w10_index.json` + `kuzu_l2_summary.json` (`query_pages_truncated == []`, `corpus_sha256`-Gleichheit, `VM-GAP-B`) | `shadow_movy_l0_l9_engine.py` | `rust_controller/src/kuzu_cache.rs`, `shadow_prometheus_exporter.py` |
| [protocols_17_targets.schema.json](protocols_17_targets.schema.json) | Kanonisches Schema für alle `17` Sui-Protokolle (`V1` + `V2` 64-Hex Digests, `.mv`/Revela-Herkunft) & `4` Zero-Mock Oracles (`0` Fake-Hex) | `config/frameworks.json`, Hydrierungs-Pipeline | `vm_execution_bridge.rs`, `kuzu_cpg_engine.py`, `sync_unified_multi_graph.py` |
| [environments_and_worktrees.schema.json](environments_and_worktrees.schema.json) | Strikte Rollentrennung zwischen `DEVELOPMENT`, `GATE_AND_CI`, `STAGING`, `PRODUCTION_AZURE`, `PRODUCTION_GCP` und `PROTECTED_REFERENCE` | Coordinator (`Carbon`) | Alle Swarm-Agenten, OpenClaw, `gitops_guard.py`, Dual-VM-Deploy |
| [adx_project_index.schema.json](adx_project_index.schema.json) | Typisierte ADX-Tabellen für Dokumente, Symbole, Call-Edges, Dataflows, Blast-Radius und Index-Runs | revisionsgebundene Indexer | ADX/Kusto-Read-only-Abfragen und Exportparität |
| [framework_capabilities_catalog.json](framework_capabilities_catalog.json) | Framework-/CLI-/Flag-Katalog; PKG162 Rollenplacement und 15-/21-Komponenteninventar | Coordinator/Framework-Maintainer | Orchestrator, Readiness-Matrix, Reviewer |
| [scheduler_event_reset_ucb.schema.json](scheduler_event_reset_ucb.schema.json) | EventReset-Armzustand, atomare Reward-Persistenz und Real-Outcome-Thompson-Metadaten | Rust/Python-Bandit-Writer | Scheduler, Replay, Policy-/Assignment-Leser |
| [ssot_5_main_jsons.schema.json](ssot_5_main_jsons.schema.json) | Gemeinsames additives SSOT-Envelope inkl. optionalem PKG162-Statusobjekt | jeweiliger SSOT-Single-Writer | JSON-/Draft-2020-12-Validatoren und Coordinator |

## PKG162-Ergänzungen und offene produktive Verträge

| Vertrag | Additive aktuelle Ergänzung | Beweisgrenze |
| --- | --- | --- |
| `ssot_5_main_jsons.schema.json` | Optionales `pkg162_docs_ssot_2026_12_29`-Statusobjekt für Backups, laufenden Merge, Petri-Design und Evidenzgrenzen | Kein E2/E3-/Runtime-Claim |
| `scheduler_event_reset_ucb.schema.json` | Optionale persistente Lock-/Replay- und Real-Outcome-Thompson-Metadaten | Kein synthetischer Posterior, kein produktiver Score-Loop |
| `environments_and_worktrees.schema.json` | Optionale aktuelle VM1-/VM2-Rollenbindung inkl. interner IPs und Merge-Status | VM2=0 Movy; Merge nicht als abgeschlossen validiert |
| `framework_capabilities_catalog.json` | PKG162-Placement aller 10 Movy-Subcommands auf VM1, orthogonale VM2-Frameworks, Petri-v3-Designstatus | Finale Review-/Gate-B-/Produktivketten OFFEN |
| `arrow_ipc_5streams.schema.json` | PKG162-Projektionsstatus für Ladybug/W11/Tiefe und Evidence-Lanes | Keine produktiven Row-/Graph-Counts oder Wirkung ohne Receipt |
| `protocols_17_targets.schema.json` | Optionales vollständiges 42-Paket-/22-Object-/17-Slug-/28-Target-Inventar | Kataloggrößen sind keine produktiven Findings oder Coverage-Nachweise |

Der Petri-v3-Vertrag bleibt im revisionsgebundenen Designreport und dessen isolierten 20/20-Vertragstests. Ein produktives Petri-Schema wird erst mit realem Caller, Writer→Reader→Effect, Gate-B-Review und aktivierter QF_LIA-/PTB-Kette kanonisch. `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-TX.
