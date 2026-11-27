# Zentrales Schema-Register (`schemas/`) — Project SHADOW (`PKG-53`)

Dieses Verzeichnis ist die **einzige verbindliche Schema-Wahrheit** für alle binären Zero-JSON-IPC-Ströme, SQLite-STRICT-Tabellen, Kùzu-SHM-Indizes, die `17` Sui-Protokolle + `4` Oracles sowie die Umgebungs-Trennung (`DEVELOPMENT` / `GATE_AND_CI` / `STAGING` / `PRODUCTION` / `PROTECTED_REFERENCE`).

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
