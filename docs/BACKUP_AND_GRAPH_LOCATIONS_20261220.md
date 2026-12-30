# Shadow Backup, Graph, Leontief & Multi-Host Location Registry (2026-12-20)

> **Scope:** Verifizierte Bestandsaufnahme der Backups, Snapshots, Graph-Datenbanken, Leontief-Dokumente sowie Jetson-/PC-/Laptop-Referenzen im Checkout `c:\Users\User\Desktop\Shadow1`.

---

## 1. Aktive GCP-VMs & Snapshots (Stand 2026-12-20)

### `cs-poc-ztew0bop6s0tpsplajemt7d` (Projekt 7d — Billing aktiv, NICHT trennen!)
- **VM:** `shadow-spot-recovery` (`europe-west3-a`, `custom n2 12 vCPU / 112 GiB`, `10.156.0.2`, `RUNNING`)
- **Disks:**
  - `shadow-spot-recovery` (50 GB `pd-balanced`, `READY`, gemountet auf `/`) — 18 GB belegt / 31 GB frei
  - `shadow-spot-recovery-data` (200 GB `pd-ssd`, `READY`, gemountet auf `/srv/shadow`) — **186 GB belegt / 0 frei (100 %)**
  - `shadow-runtime-expansion-20261218` (250 GB `pd-standard`, `READY`, gemountet auf `/mnt/shadow-expansion`) — 134 GB belegt / 99 GB frei (58 %)
- **Snapshots (`READY`):**
  - `snap-spot-recovery-boot-20261220-011008` (50 GB, 20.12.2026 01:10)
  - `snap-spot-recovery-data-20261220-011223` (200 GB, 20.12.2026 01:12)
  - `snap-spot-recovery-exp-20261220-011615` (250 GB, 20.12.2026 01:16)
  - `shadow-primary-data-preexpand-20261218-0000` (200 GB, Stand 18.12.2026 vor Erweiterung)
- **Live-Layout auf `shadow-spot-recovery` (`/srv/shadow/prod/` = 174 GB):**
  - `/srv/shadow/prod/movy_engine/` — 103 GB
  - `/srv/shadow/prod/data/` — 66 GB
    - `data/memory/` — 66 GB
    - `data/neo4j/` — 523 MB
    - `data/knowledge/` — 820 KB
    - `data/knowledge_stores/` — 24 KB
  - `/srv/shadow/prod/movy_runs/` — 5,8 GB
  - `/srv/shadow/prod/backups/` — 140 MB (`live_state_mirror/`)
  - `/srv/shadow/prod/hydrated_master_snapshot/` — 40 MB
  - `/srv/shadow/prod/fork_stores/` — 25 MB
  - `/srv/shadow/prod/duckpgq_graph.sqlite3` — 2,4 MB
  - `/srv/shadow/prod/real_dual_solver_racer.out` — 4,5 MB
  - `/srv/shadow/build/` — 5,5 GB, `/srv/shadow/staging/` — 4,8 GB, `/srv/shadow/venvs/` — 1,8 GB
- **Kompakter Graph-/State-Exportkandidat (~730 MB gesamt):**
  `data/neo4j/`, `backups/`, `hydrated_master_snapshot/`, `fork_stores/`, `duckpgq_graph.sqlite3`, `data/knowledge/`.

### `groovy-camera-517513-i1`
- **VM:** `shadow-gcp-worker` (`europe-west3-b`, `n2-highmem-8`, `10.156.0.2`, `RUNNING`)
- **Disks:** `shadow-gcp-worker` (250 GB `pd-balanced`), `shadow-runtime-expansion-20261218` (250 GB `pd-standard`)
- **Snapshots (`READY`):**
  - `shadow-secondary-boot-preexpand-20261218-0000` (120 GB)
  - `snap-shadow-gcp-worker-boot-20261220-010529` (250 GB)
  - `snap-shadow-gcp-worker-exp-20261220-010931` (250 GB)
- **Buckets / BigQuery / SQL / Spanner:** alle `0` Einträge.

### `shadow-9cd16`
- **VMs (`TERMINATED`):** `shadow-heavy-worker-spot` (`e2-standard-8`), `shadow-prover-worker-spot` (`e2-standard-4`).
- **Bereits nach Azure/PC gesichert:** 3 VM-Archive (4,45 GB), BigQuery `shadow_asi_arch` (98 GZIP NDJSONs), Spanner `shadow1`/`cymbal` DDL + JSON-Dumps, `videosd232`.

---

## 2. Lokale Backups & Datenbanken auf dem PC (`c:\Users\User\Desktop\Shadow1\artifacts\`)

| Kategorie | Pfad | Umfang |
| :--- | :--- | :--- |
| **Spanner (`shadow-9cd16` / `cymbal`)** | `artifacts/spanner_export_9cd16/` | `Products.json` (1,15 MB), `OrderItems.json`, `Orders.json`, `Payments.json`, `Addresses.json`, `ShoppingCarts.json`, `Users.json`, `schema_ddl.sql` |
| **BigQuery (`shadow_asi_arch`)** | `artifacts/staging/bq_exports/` | 98 GZIP-NDJSON-Dateien (25,88 MB komprimiert) |
| **BigQuery View-DDLs** | `artifacts/bigquery_ddl_9cd16/` | 4 View-DDL-JSONs (`anti_fp_5stage_7rule_gate_view`, `cross_protocol_bug_discovery_4stage_view`, `detect_cyclic_exploit_chains_view`, `vuln_lake_sui_move_clean_view`) |
| **Kuzu CPG-Graph** | `artifacts/kuzu_cpg_bundle.tar.gz` | 20,85 MB |
| **Kuzu L2 (W1–W10)** | `artifacts/kuzu_l2_w1_w10.arrow` | 0,15 MB |
| **Skry/MoveScanner Gate** | `artifacts/skry_movescanner_gate_status_node1.json` | 0,07 MB |
| **Medien (`videosd232`)** | `artifacts/staging/videosd232/` | 4 Dateien (36,28 MB) |
| **Recovery 7d** | `artifacts/staging/recovery_7d/` | 4 Dateien (0,23 MB) |
| **Historische Cutover/Archive** | `artifacts/cutover-2026-11-14/`, `artifacts/archive/20261127/`, `artifacts/swarm_backups/` | Manifeste, OpenClaw-Backups, Rules-Backup, `bq-cutover.json`, `spanner/` |

---

## 3. Graph-, Leontief-, Jetson- & Netzwerk-PC-Dokumentation

### Graph-Strukturen
- `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md`
- `docs/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md`
- `docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md`
- `docs/18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md`
- `docs/62_MASTER_128GB_EMERALD_VM_ALL_FRAMEWORKS_GRAPHQL_AND_MATH_BIBLE.md`
- `docs/69_CONSOLIDATED_FRAMEWORK_GRAPH_AND_STORAGE_REGISTRY.md`
- `docs/CANONICAL_BQ_GRAPH_ADK_V1.md`
- `docs/gcloud_inventory_20261114/gmx_raw/bq_shadow-9cd16_sui_security_graph.csv`

### Leontief- & Atlas-Mathematik
- `docs/plans/antigravity-20261124/FORSCHUNG SHADOW MIT LEONTIEF ATLAS.md`
- `docs/plans/antigravity-20261124/plan_track_2_leontief_atlas_math_20261123.md`
- `docs/plans/antigravity-20261124/audit_leontief_atlas_pilots_vs_masterplan_20261124.md`
- `docs/plans/antigravity-20261124/triad4_live_leontief_atlas_thf_jax_cudax_jetson_20261123.md`
- `docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md`
- `docs/plans/sections/CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md`
- `docs/plans/stages/STAGE-15-PKG-65-67-gcp-knowdit-leontief-action-movy17-splitcoins.md`

### Jetson & Historische PC-/Netzwerk-Topologie
- `artifacts/aurora-source-discovery/jetson-source-catalog.json`
- `artifacts/aurora-source-discovery/jetson-topology.json`
- `artifacts/aurora-source-discovery/pc-archive-source-catalog.json`
- `artifacts/aurora-source-discovery/pc-historical-topology.json`
- `artifacts/aurora-source-discovery/pc-holo-vsa-catalog.json`

---

## 4. Azure-Ziel (`stshadow22220783ba` in `shadow2222`, `swedencentral`)

### Vorhandene Azure Managed Disks (512 GB gesamt)
- `disk-shadow-recovery-data` — **256 GB** (`StandardSSD_LRS`, `Unattached`, erstellt 20.12.2026 00:52 UTC)
- `disk-shadow-recovery-worker` — **256 GB** (`StandardSSD_LRS`, `Unattached`, erstellt 20.12.2026 00:52 UTC)

### Azure Blob Container `gcp-migration-blobs` — Verifizierte `shadow-spot-recovery`-Backups (2026-12-20)

| Blob-Pfad | Quelle / Originalgröße | Komprimierte Größe | SHA-256 |
| :--- | :--- | ---: | :--- |
| `spot_recovery_full_disks_20261220/shadow-spot-recovery-boot-50G-20261220.img.zst` | Snapshot `snap-spot-recovery-boot-20261220-011008` (50 GB Disk) | `6.502.071.079` Bytes (6,06 GiB) | `2bf5f653dfd95e5ae141bbf11485c94b589207d930ff1c0a8b301889adc94d5a` |
| `spot_recovery_full_disks_20261220/shadow-spot-recovery-data-200G-20261220.img.zst` | Snapshot `snap-spot-recovery-data-20261220-011223` (200 GB `pd-ssd`) | `19.741.530.769` Bytes (18,39 GiB) | `033d4688e37664319ade614d88ba376481054eb1a5856ff7df700bbe0708f2bb` |
| `spot_recovery_20261220/movy_engine_kuzu_cpg_20261216.db.zst` | `/srv/shadow/prod/movy_engine/kuzu_cpg.db` (102 GiB) | `8.323.210.133` Bytes (7,75 GiB) | `c7827041559d059dde5bfac59cd90177c05213565fc2e2991dd3ea0666f82d7e` |
| `spot_recovery_20261220/kuzu_db_memory_20261217.zst` | `/srv/shadow/prod/data/memory/kuzu_db` (65,3 GiB) | `326.008.003` Bytes (311 MiB) | `79cf27089cc8a9b035a72362493691bd2f23360231a75672cbe6249da3eb68ec` |
| `spot_recovery_20261220/kuzu_cpg_memory_20261217.db.zst` | `/srv/shadow/prod/data/memory/kuzu_cpg.db` (2,29 GiB) | `72.573.714` Bytes (69,21 MiB) | `09352c9575f484a1374f924ebfca1f1d0b53997847417b4cb7983c6ee04cf7a4` |
| `spot_recovery_20261220/movy_runs_20261220.tar.zst` | `/srv/shadow/prod/movy_runs/` (5,75 GiB) | `322.941.874` Bytes (308 MiB) | `ca59bcd074f4944db91afd1b343af8100df4101c0a848e9ea7ab3f65be476dcb` |
| `spot_recovery_20261220/spot_recovery_compact_20261220.tar.zst` | Neo4j, Leontief, Jetson, Arrow/SQLite/DuckDB/JSONL, Backups, `kuzu_l2_db`, Findings (805 MiB) | `21.462.525` Bytes (20,47 MiB) | `47fd422b22b989e87339ddc45f1e08759b51ef1c413740a8368ab810fdc36646` |
| `spot_recovery_20261220/dev_shm_graphs_smt_20261220.tar.zst` | `/dev/shm/*.dot`, `shadow_smt_seeds` (280 KiB) | `8.900` Bytes (8,7 KiB) | `9fb19009307f530b8c864ed1bce9a6cfad2217b476808a6b2c307c51e287935b` |

- **Begleitdateien:** `.receipt.json` für beide Full-Disk-Images sowie `.sha256` & `spot_recovery_compact_manifest.txt` im selben Container.
- **Lokal auf dem PC gespiegelt:** `artifacts/spot_recovery_backup/` (`spot_recovery_compact_20261220.tar.zst` + `kuzu_cpg_memory_20261217.db.zst`, SHA-256 identisch mit VM).
- **Azure File Share (5 TB):** `stshadow22220783ba/gcp-migration-files/spot_recovery_20261220/` (Kompakt-Archive + `.sha256`).
- **Frühere Migrationen (live gezählt 2026-12-20, 3.206 Blobs / 4,375 GB vor heutigem Upload):** `shadow-9cd16-disk-and-vm-backups/` (4,24 GB), `cloud-ai-platform-a1f6f7c6-b718-446d-b37f-4b17d0a60705/` (93,31 MB), `shadow11122/` (82,13 MB), `videosd232/` (36,28 MB), `bigquery_9cd16/` (25,89 MB), `spanner_shadow1_cymbal/` (1,26 MB), `recovery_7d/` (0,23 MB).

### Restore-Befehl auf Azure-VM (200-GB-SSD-Data-Disk auf `disk-shadow-recovery-data` 256 GB)
```bash
# Auf Azure-VM (mit Container-SAS in $SAS, Ziel-Device z. B. /dev/sdc prüfen!):
curl -fsSL "https://stshadow22220783ba.blob.core.windows.net/gcp-migration-blobs/spot_recovery_full_disks_20261220/shadow-spot-recovery-data-200G-20261220.img.zst?$SAS" \
  | zstd -d -T0 | sudo dd of=/dev/sdc bs=4M conv=fsync status=progress
```

---

## 5. Übergabe an Hauptchat (`75874a49-d105-4ef7-a962-42322acb806b`)
- Übergeben am `2026-12-20` via `send_message`:
  - Direkte Nutzung der GCP-Spot-SSD (`shadow-spot-recovery-data` / `shadow-spot-recovery-data-200G-20261220.img.zst`) auf `disk-shadow-recovery-data` (256 GB, `StandardSSD_LRS`, `shadow2222`, `swedencentral`).
  - Aktivierung & Verbindung beider VMs, **Jetson** und **Netzwerk-PC** (nicht dieser Laptop).
  - Integration der **Spanner-** (`cymbal`, `ECommerceGraph`, 768-d-Vektorindex) und **BigQuery-Daten** (`shadow_asi_arch`, 98 NDJSONs + 4 View-DDLs) in **Foundry IQ**, **Cosmos DB** und **Work IQ**.
  - Erweiterung & Ausführung des **v25-/Bestandsplans** (ohne `docs/00-MASTER-ARCHITECTURE-PLAN.md` L1–EOF zu umschreiben/kürzen) mit **Swarm**, **Thinking Framework**, **SonarQube (`SHADOWBASAR_Shadow1`)** und **GitHub CI**.
