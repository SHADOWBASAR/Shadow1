# Project SHADOW — Komplette Notfall-Wiederherstellungs-Anleitung & Speicherarchitektur (Disaster Recovery Runbook)

**Erstellt am:** 2026-11-18 22:59 CET (`21:59 UTC`)  
**Google Drive Backup-Ordner:** `Project_SHADOW_Disaster_Recovery_20261118` (`Folder-ID: 1XvuqXJRDaCgoCPJOrIGs8qNNB2ngXv7_`)  
**GCP Cloud Storage Bucket:** `gs://shadow-511912-import-513712-disk-and-vm-backups/hot_backup_20261118_213926/`  
**Lokaler VM-Backup-Pfad (Persistent SSD):** `/mnt/disks/shadow-data/backups/hot_backup_20261118_213926/` (`8,4 GiB`)  
**Portable Core Bundle SHA-256:** `471d1b2e2fd45f9d5f1d2981c69ec2ea5840b016f0239a3962b12dd2e4214fe6` (`114,89 MB`)

---

## 1. Wie Project SHADOW seine Ergebnisse, Algorithmen, Invarianten und Funde speichert (RAM vs. Disk)

Project SHADOW hält **niemals** Funde, Invarianten oder gelernte Bandit-Gewichte ausschließlich im flüchtigen Prozess-Heap. Selbst wenn ein einzelner Fuzzer-Worker (`movy`) später wegen eines Z3-Speicherlimits (`OOM`) oder einer Git-Lock-Kollision abbricht, sind alle bis dahin gefundenen Crashes, Seeds, Oracles und Wissens-Kanten bereits **fünffach redundant auf Disk** persistiert:

1. **Schicht A — Sofortige Fuzzer-Persistenz pro Zyklus (`/mnt/disks/shadow-data/movy_runs/<target>/output_latest/`):**
   - `crashes/`: Jeder gefundene Crash/Oracle-Hit wird im selben Zyklus als Einzeldatei auf die SSD geschrieben (aktuell **55.245 persistierte Crash-Dateien** über alle Targets, darunter **29.718** bei `suilend`, **15.086** bei `triplet2_scallop_suilend_xoracle`, **6.147** bei `cetus_clmm`, **3.768** bei `deepbook`, **304** bei `turbos_bucket_aftermath`, **216** bei `sui_x_oracle_rules`).
   - `queue/`: Jeder Coverage-erhöhende PTB-Seed wird sofort als Datei gespeichert (aktuell **436.227 persistierte Queue-Seeds**, darunter **139.428** bei `triplet2_scallop_suilend_xoracle`, **128.414** bei `suilend`, **51.002** bei `x_oracle`, **44.889** bei `deepbook`, **36.427** bei `scallop_protocol`, **18.994** bei `triplet1_cetus_navi_deepbook`, **4.989** bei `cetus_clmm`, **4.941** bei `turbos_bucket_aftermath`, **3.194** bei `sui_x_oracle_rules`, **2.799** bei `navi_prime`).
   - `eval.json` & `eval.jsonl`: Zyklus-Metriken (`instructions_sum`, `coverage_hits`, `executions_total`, `seeds_counts`, `abort_seeds`, `crashes_count`).
   - `fuzz_meta.json`: Detaillierte Typ-, Call-Graph-, Mutations- und Oracle-Metadaten (z. B. **852,6 MB** allein in `sui_x_oracle_rules/output_latest/fuzz_meta.json`).

2. **Schicht B — Zentrales Kognitives SQLite-Gedächtnis (`data/memory/asi_arch_memory.db`, `122,8 MB`):**
   - `verified_findings_v4`: **3.841 verifizierte Findings** (davon **892 Oracle-bezogene Funde**, **1.076 Suilend**, **910 DeepBook**, **877 `triplet2_scallop_suilend_xoracle`**, **192 Scallop**, **145 NAVI**, **122 `triplet1_cetus_navi_deepbook`**).
   - `multi_defect_combinations`: **489 Cross-Protocol- & Multi-Defekt-Kausalitätsketten** (`Tier_1_SameChannel` & `Tier_2_CausalChain`).
   - `sophia_episodes`: **8.930 historische und aktuelle Episoden**.
   - `cognee_telemetry_events`: **17.265 Tool-/Solver-Ausführungsereignisse** + `cognee_fp_penalties` (**26 False-Positive-Strafen**).
   - `domain_patterns` (**82 DeFi-Muster**), `propertyspec_templates` (**20 formale PropertySpec-Templates**), `calibration_pairs` (**16 Ground-Truth-Kalibrierungspaare**).
   - `graph_nodes` (**109.454 Knoten**) & `graph_edges` (**109.373 Kanten**).

3. **Schicht C — Semantische Analyse-Datenbanken (`shadow_unified_graph.sqlite3` & `movy_analysis.sqlite3`):**
   - `unified_verified_findings`: **2.464 kanonisch zusammengeführte Findings**.
   - `contract` (**179 Verträge**), `function` (**1.824 Funktionen**), `function_call` (**3.253 Call-Edges**), `move_function_metadata` (**1.588 Einträge**), `move_struct` (**308 Structs**), `move_struct_ability` (**620 Abilities**).

4. **Schicht D — Eingebettete & Enterprise Code Property Graphen (Kùzu & Neo4j L3):**
   - `data/memory/kuzu_db` (`123 MB`, **35 Tabellen**, 3.134 `FunctionNode`, 796 `MissionTripletNode`, 174 `DualGraphNode`) + `kuzu_cpg_w1_w10` (**49 Tabellen**, W1–W10 Cypher-CPG).
   - Neo4j L3 Docker (`127.0.0.1:7687`, **809 `DualGraphNode`**, **18.653 Gesamtknoten**, **24.748 Kanten**).

5. **Schicht E — Append-Only Bandit- & Telemetrie-Streams:**
   - `data/memory/ucb1_bi_telemetry.jsonl` (`163,5 KB` — jeder UCB1-Pull, Reward, `elite_bonus`, `cognee_penalty`).
   - `data/execution_events.jsonl` (`23,04 MB` — jeder Framework-Lauf).
   - `/dev/shm/shadow_ipc/movy_control_<target>.json` (vom Rust-Controller alle 10 Iterationen geschriebene Steuerdateien für Movy) & `/dev/shm/shadow_ipc/live_state.json`.

---

## 2. Technische Beweisgrenzen des Hot-Backups (Wichtige Unterscheidung)

1. **`/dev/shm` (tmpfs-Dateien) vs. privater Prozess-Heap:**
   - Unser Layer-1-Backup sichert alle **58 Dateien und Ordner in `/dev/shm`** (`shadow_ipc/movy_control*.json`, `live_state.json`, `smt_feedback_seeds.json`, `sui_rpc_cache.json`, `movy_repo_info*.sqlite3`, `skry_facts`).
   - Es sichert **nicht** den privaten anonymen Prozess-Heap (`anon-rss`, z. B. deserialisierte `BTreeMap`-Snapshots oder laufende Z3-Threads) eines aktiven Linux-Prozesses. Ein kompletter Heap-Dump (`gcore`/`criu`) von 40–70 GB RAM würde die laufenden Prozesse einfrieren (`SIGSTOP`) und die VM massiv belasten — deshalb wird im laufenden Betrieb bewusst **kein** Prozess-Heap-Dump ausgeführt.
   - **Wie Prozesse nach einem Restore fortsetzen:** Beim Start liest `shadow-rust-controller` seine Historie aus `ucb1_bi_telemetry.jsonl`, `asi_arch_memory.db` und `kuzu_db`, schreibt `movy_control_<target>.json` nach `/dev/shm/shadow_ipc/`, und `movy` lädt seinen gespeicherten Corpus (`output_latest/queue/` + `seeds/` + `movy_control.json`) und setzt die Kampagne ab dem letzten persistierten Seed fort.

2. **Dateikopien (`rsync`/`cp`) vs. atomarer Snapshot:**
   - Dateikopien über laufend veränderte Verzeichnisse (`output_latest/queue/`) sind **kein** zeitpunktgleicher (atomarer) Gesamtsnapshot über alle Stores hinweg.
   - **SQLite (`.backup()` API):** Erzeugt pro einzelner SQLite-Datenbank eine transaktional konsistente Kopie, kann aber bei gleichzeitigen Schreibzugriffen kurzzeitig auf Page-Locks warten; verschiedene SQLite-Dateien haben leicht versetzte Zeitstempel (Sekundenabstand).
   - **Kùzu (`kuzu_db`):** Ein Advisory-Lock (`edge_recovery.writer.lock`) schützt nur gegen Prozesse, die denselben Lock-Wrapper (`edge_recovery.py` / `kuzu_cpg_engine.py`) nutzen. Sollte ein Prozess die C++-Bibliothek direkt ohne Wrapper öffnen, schützt nur ein Stop der Writer oder die automatische WAL-Quarantäne (`quarantine_torn_kuzu_wal_if_sigsegv`).
   - **Neo4j L3:** Getrennte Cypher-Abfragen für Knoten und Kanten liefern keine transaktional isolierte Gesamtsicht; für einen 100% atomaren Block-Snapshot aller Datenbanken gleichzeitig dient auf GCP ein Hypervisor-Level Persistent Disk Snapshot (`gcloud compute disks snapshot`).

---

## 3. Schritt-für-Schritt-Wiederherstellung im Notfall

### Szenario A: Schneller Warm-Restore direkt auf der VM `shadow-control` (Dauer: ~15 Sekunden)
Wenn die VM neu gestartet wurde (dabei wird `/dev/shm` geleert) oder eine Konfiguration/Datenbank auf den gesicherten Stand `2026-11-18 21:39:26 UTC` zurückgesetzt werden soll:

```bash
sudo /mnt/disks/shadow-data/backups/hot_backup_20261118_213926/restore_shadow_hot_state.sh
```

**Was dieses Skript tut:**
1. Stoppt geordnet die Systemd-Dienste (`shadow-movy-orchestrator`, `shadow-rust-controller`, `shadow-movy-engine`, `shadow-telemetry-engine`, `shadow-prometheus-exporter`, `shadow-ops-auto-error-watchdog`, `openclaw-gateway`).
2. Stellt `/dev/shm/shadow_ipc`, `/dev/shm/sui_rpc_cache.json` und alle Shared-Memory-Caches aus `layer1_dev_shm/` wieder her.
3. Installiert die verifizierten Binaries (`/usr/local/bin/movy`, `/usr/local/bin/shadow-rust-controller`, `/usr/local/bin/sui-fork-real`) aus `layer5_binaries_and_code/`.
4. Stellt `asi_arch_memory.db`, `movy_analysis.sqlite3`, `sophia_anti_loop.db` und `shadow_unified_graph.sqlite3` aus `layer2_sqlite/` sowie `kuzu_db`, `ucb1_bi_telemetry.jsonl` und `cognee_feedback.json` aus `layer3_memory_and_graphs/` wieder her.
5. Lädt Systemd neu (`systemctl daemon-reload`) und startet alle 9 Dienste in der richtigen Abhängigkeitsreihenfolge.

---

### Szenario B: Kompletter Neuaufbau aus Google Drive oder Google Cloud Storage (Disaster Recovery auf neuer VM)
Falls die gesamte VM oder Disk verloren ginge, liegen das **Portable Core Bundle (`114,89 MB`)**, das **Manifest** und das **Restore-Skript** sowohl in **Google Drive** (`Project_SHADOW_Disaster_Recovery_20261118`, ID `1XvuqXJRDaCgoCPJOrIGs8qNNB2ngXv7_`) als auch im **GCS-Bucket**:

```bash
# 1. Zielverzeichnis auf der VM anlegen
sudo mkdir -p /mnt/disks/shadow-data/backups/hot_backup_20261118_213926
cd /mnt/disks/shadow-data/backups/hot_backup_20261118_213926

# 2a. Download aus GCS (oder alternativ Upload der Datei aus Google Drive)
gsutil cp gs://shadow-511912-import-513712-disk-and-vm-backups/hot_backup_20261118_213926/shadow_portable_core_backup_20261118_213926.tar.gz .
gsutil cp gs://shadow-511912-import-513712-disk-and-vm-backups/hot_backup_20261118_213926/backup_manifest.json .

# 2b. SHA-256 Prüfsumme verifizieren (muss 471d1b2e2fd45f9d5f1d2981c69ec2ea5840b016f0239a3962b12dd2e4214fe6 ergeben)
sha256sum shadow_portable_core_backup_20261118_213926.tar.gz

# 3. Archiv entpacken (enthält layer2_sqlite, layer3_memory_and_graphs, layer5_binaries_and_code, layer6_systemd_and_restore)
sudo tar -xzf shadow_portable_core_backup_20261118_213926.tar.gz

# 4. Quellcode entpacken (falls /mnt/disks/shadow-data/Shadow1 neu aufgebaut wird)
sudo mkdir -p /mnt/disks/shadow-data/Shadow1
sudo tar -xzf layer5_binaries_and_code/shadow1_source_code_and_configs.tar.gz -C /mnt/disks/shadow-data/Shadow1

# 5. Warm-Restore-Skript ausführen
sudo chmod +x restore_shadow_hot_state.sh
sudo ./restore_shadow_hot_state.sh
```
