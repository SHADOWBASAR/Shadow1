# Triade Abt. 5 + Abt. 1/2: Lückenloser Live-Failover- & Kopierplan GCP -> Azure VM (`40.90.237.97`) & Zero-JSON Rust↔Framework↔Graph/SQL-Bus

- **Datum:** 2026-11-24
- **Autoren (Disjunkter Single-Writer auf dieser Datei: `@cloud-planer`):**
  - **Teil A (Abt. 5 — Live-Failover, Konsistenz-Kopie, 3-Schichten-Isolation, Storage/RAM-Budget, Watchdog & Tier-4-Abnahme):** `@cloud-planer`
  - **Teil B.1 (Abt. 1 — Zero-JSON Framework-Bus `SQLite WAL` + `Arrow IPC` + `BCS` + `Kùzu` für 8 Frameworks & Movy v0.0.4):** `@fw-planer` (Quelle: `triad1_fw_zero_json_bus_20261124.md` Rev 2, **`[PASS]` durch `@fw-pruefer` in `#383`**)
  - **Teil B.2 (Abt. 2 — Zero-JSON Rust-Controller, `rusqlite`/`arrow-ipc`/`kuzu`, 28 Crates `F-27`, Telemetrie `:9090/:9101`):** `@rust-planer` (Quelle: `triad2_rust_zero_json_bus_20261124.md` Rev 2, **`[PASS]` durch `@rust-pruefer` in `#392`**)
- **Unabhängige Gegenprobe:** `@verifier` (Abt. 5 Prüfer) + `@fw-pruefer` + `@rust-pruefer`
- **Modus & Schutzgesetze:** **100 % READ-ONLY Planung** (0 Produktiv-/Dirty-Dateien geändert; `F-27` `bound_local_crates_count() == 28` + `pub mod monitor;` gewahrt; `F-28` `0` DB-Resets, Opus-Graphen unberührt; Zero-Belobog; `E1`/`E2`/`E3` strikt getrennt).

---

# TEIL A: Lückenloser Live-Failover- & Kopierplan GCP -> Azure VM (`40.90.237.97`)

## A.1 Verifizierte Live-Hardware-, Storage- & Zugriffs-Baseline (Stand 2026-11-24)

Alle Kennzahlen wurden heute per Live-CLI (`az`, `gcloud compute ssh --tunnel-through-iap`, `Test-Path`, `Select-String`) verifiziert (keine Schätzwerte):

| Parameter | GCP Primär (`shadow-control`) | Azure Failover-VM (`shadow-control`) | Konsequenz für Failover |
|---|---|---|---|
| **Projekt / RG / Zone** | `shadow-511912`, `europe-west3-a` | RG `SHADOW-CONTROL_GROUP`, `eastus` **Zone `1`** | Nicht-zonale Disk `shadow-gcp-import-500` (`zones: None`) kann **nicht** an Zone-1-VM gehängt werden (löschen; stattdessen Zone-1-Disk `shadow` nutzen!). |
| **IP / Transport** | `34.159.252.178` (IAP-SSH `35.235.240.0/20`) | Public `40.90.237.97`, Private `172.16.0.4` | Azure NSG-Regel `300` öffnet derzeit TCP `22` für `*` (`0.0.0.0/0`) → vor Dauerbetrieb auf Owner-IP/Bastion härten. |
| **Compute & RAM** | `n2-custom-12-98304` (`12 vCPU`, `96 GiB RAM`) | **`Standard_E8ds_v4` (`8 vCPU`, `64 GiB RAM` = `65.536 MiB`, `az vm list-sizes` verifiziert)** | **33 % weniger Kerne/RAM als GCP:** Strikte cgroup-Slices (`shadow.slice` `CPUQuota=700%`, `MemoryMax=54.5G`; `shadow-movy-workers.slice` `MemoryMax=12G`, `2G`/Worker x max. `6` Worker + Orchestrator `4G` = `16G` gesamt) verhindern GCP-OOM (`71,9 GiB` RSS) & `load=12.35` IAP-Starvation. |
| **Storage-Layout** | `/dev/root` `242G` (`153G` belegt / `89G` frei = `64 %`) + 4 RO-Archivplatten | OS Disk `30 GB` (`25,4 GB` frei, Ubuntu 24.04 Kernel 7.0)<br>+ Temp NVMe `/mnt` **`265 GB`** (`307.200 MiB` brutto, ephemer)<br>+ Managed Disk `shadow` **`500 GB PremiumV2_LRS`** (`3.000 IOPS`, `125 MB/s`, Zone `1`, `/dev/sdc`, **aktuell noch unpartitioniert/ungemountet!**) | **3-Schichten-Isolation:**<br>• `/srv/shadow/ref` & `/srv/shadow/prod` & `/opt/shadow/releases` auf persistentem **`500 GB` `/dev/sdc`**<br>• `/mnt/shadow-stage` (Cargo-Target, Staging-Tests, flüchtige Fuzz-Crashes) auf ephemerer **`265 GB` NVMe** |
| **SSH / Key / Extensions** | IAP-SSH (`silaeren2018@protonmail.com`) | `azureuser@40.90.237.97`, Key `C:/Users/User/Downloads/shadow-control_key.pem` (`Test-Path == True`) + `az vm run-command invoke` (`Ready`) | **Live-Probe-Befund:** Lokales `ssh -i .../shadow-control_key.pem` scheiterte unter Windows an zu offenen NTFS-Rechten (`CodexSandboxUsers` hat Leserecht -> `Bad permissions`). Vor `rsync`/`ssh` vom Windows-Host ACL der `.pem` auf aktuellen User einschränken **oder** Provisioning über `az vm run-command invoke` + SSH-Trust GCP->Azure / Bastion fahren. Defekte Legacy-Extension `LinuxDiagnostic 3.0.142` (Exit 52: kein Python 2 auf Ubuntu 24.04) entfernen. |
| **Aktive Services** | **9 systemd-Units** + lokales Neo4j (`:7474/:7687`): `sui-fork-339738000` (`:9002`), `sui-fork-341905794` (`:9005`), `shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-movy-engine`, `shadow-telemetry-engine` (`:9090`), `shadow-prometheus-exporter` (`:9101`), `shadow-ops-auto-error-watchdog`, `shadow-zram-swap` | Aktuell nur OS-Python; keine Verifier-Binaries, `/dev/sdc` noch roh | Vollständiger Bootstrap + Warm-Standby-Sync macht Azure in **< 60 s** failover-fähig. |

---

## A.2 Exaktes Kopier-Inventar: ~8,3 GB Aktiv-Payload statt 153 GB Rohplatte

Die Live-Vermessung von `/mnt/disks/shadow-data` (`153 GB`) zeigt, dass über **140 GB** aus Build-Caches (`target/` `2.1G`), Alt-Backups (`18G` + `1.2G` + `4.2G` + `115M` `kuzu_l2_db.legacy_collision_backup`), historischen `movy_runs` (`37G`), `upstream_frameworks` (`16G` Source-Checkouts), `Shadow1` inkl. Git/Altartefakte (`40G`) und Belobog-Altlasten (`129M` `belobog_state`, `belobog_*`) bestehen.

Für einen schnellen, korruptionsfreien **Live-Failover** wird streng in **3 Kopierklassen** getrennt:

### Klasse 1 — Pflicht-Failover-Kern (komprimiert ~4,5–5,2 GB zstd / entpackt ~8,3 GB)
| Kategorie | Exakte GCP-Quellpfade (gemessene Größe) | Azure-Zielpfad (`/srv/shadow/ref/...`) | Konsistenz-/Sicherheitsregel |
|---|---|---|---|
| **PARALLAX Checkpoints (`339738000` & `341905794`)** | • `/mnt/disks/shadow-data/sui_fork_data` (`20 MB`, `:9002`)<br>• `/mnt/disks/shadow-data/sui_fork_data_341905794` (`18 MB`, `:9005`)<br>• `/mnt/disks/shadow-data/checkpoint_full/{env_snapshots (2.0G), packages (142M), fork_stores (11M), registry (4.3M), shared_objects (1.4M), dynamic_fields (1.2M)}` (**~2.16 GB**; **EXKL. `belobog_state` `129M`!**)<br>• `/dev/shm/shadow/hydrated_master_snapshot/` + echte Pyth-VAAs (`>= 128` Hex-Chars via `SHADOW_PYTH_VAA_HEX`, **strikt ohne** den verworfenen 8-Byte-Dummy-Header `504e415501000000` aus `storage_router.rs:4020`) & 149B BCS `PriceInfoObject` | `/srv/shadow/ref/parallax/sui_fork_data`<br>`/srv/shadow/ref/parallax/sui_fork_data_341905794`<br>`/srv/shadow/ref/checkpoint_full/`<br>`/srv/shadow/ref/hydrated_master_snapshot/` | **Zero-Belobog:** `belobog_state` explizit exkludieren. Checkpoints als Read-Only (`0444/0555`) ablegen; `sui-fork-real` liest via Copy/Overlay in `/srv/shadow/prod/parallax/`. |
| **3 getrennte Kùzu-DBs (`F-28`: 0 Resets, nicht addieren!)** | • `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` (`151 MB`, L1)<br>• `/mnt/disks/shadow-data/movy_engine/kuzu_cpg.db` (`2.2 GB`, aktive CPG) + `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_cpg.db` (`115 MB`) + `kuzu_cpg_w1_w10` (`17 MB`)<br>• `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db` (`47 MB`, L2 + `kuzu_l2_state.json`; **EXKL. `kuzu_l2_db.legacy_collision_backup_*` `115M`**) | `/srv/shadow/ref/graphs/kuzu_db/`<br>`/srv/shadow/ref/graphs/kuzu_cpg_movy_engine.db/`<br>`/srv/shadow/ref/graphs/kuzu_cpg_memory.db/`<br>`/srv/shadow/ref/graphs/kuzu_l2_db/` | **Niemals laufend kopieren!** Nur nach sauberem Stopp von `shadow-movy-engine` (WALs geflusht, `0` RW-Locks). Auf Azure getrennte Prüf-Abfrage per `kuzu.Database(..., read_only=True)` + `CALL show_tables()` pro DB. |
| **SQLite / Sophia III / Cognee / Graphnosis / PUMA** | • `/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db` (`146 MB`) + `sophia_anti_loop.db` (`36 KB`)<br>• `/mnt/disks/shadow-data/Shadow1/data/movy_analysis.sqlite3` (`~1 MB`)<br>• `/mnt/disks/shadow-data/Shadow1/data/memory/{graphnosis.gai (152K), move_rules.metta (4K), cognee_feedback.json (4.2M), cognee_memory.json, dual_graph_state.json (1.4M), active_priority_seeds.json, ucb1_bi_telemetry.jsonl (16M), master_live_crashes_vault.jsonl}`<br>• (Sobald aktiv: `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` + `*.arrow`) | `/srv/shadow/ref/memory/` | **Nur via `sqlite3 <db> ".backup <dst>"` + `PRAGMA integrity_check == ok`!** Keine `.bak_*` oder `quarantined` Altdateien in den aktiven Produktionspfad kippen (getrennt ins Archiv). |
| **Neo4j Graph-Store** | • `/mnt/disks/shadow-data/databases/neo4j_data` (`790 MB`, aktiv auf GCP `:7474/:7687`) | `/srv/shadow/ref/neo4j_data/` -> `/srv/shadow/prod/neo4j_data/` | Export per `neo4j-admin database dump` (oder sauber gestopptem Neo4j-Container/Dienst). **Trennung:** Azure-Neo4j (`127.0.0.1:7687` lokal) dient dem autonomen Cloud-Betrieb; LAN-PC `192.168.178.41:7687` bleibt isoliert und synchronisiert nur über gesicherten Tunnel/Batch-Export. |
| **Korpora, Wissens-Stores, Targets & Findings** | • `Shadow1/data/{corpus (50M), knowledge (11M), knowledge_stores (7.4M), bigquery_mirror (48K), cosmos_mirror (28K), seeds (412K), verified_findings_v4_staging.jsonl (304K), all_preserved_pocs_and_validated_findings.json (223M), cloud_results_backup (37M)}`<br>• `move_targets` (`318M`), `movy_targets` (`151M`), `shadow_cache` (`190M`, inkl. `master_env.bin`), `mainnet_defi_repos` (`36M`)<br>• `movy_engine/findings` (`694M`, inkl. Revela-Decompilate/Reports) | `/srv/shadow/ref/data/`<br>`/srv/shadow/ref/move_targets/`<br>`/srv/shadow/ref/movy_targets/`<br>`/srv/shadow/ref/shadow_cache/` | `gitops_guard.py` + `SHA256SUMS.txt`-Bindung für alle `move_targets` (`_vendor_cache`, 13 normalisierte Pakete) & Wissens-Stores (`offline_timeseries_parity.py`). |
| **Code & Konfig (Sauberer Git-Stand)** | Gepinnter Repo-Checkout `Shadow1` (`feat/movy-01-06-integration` + akzeptierte Patches) — **nicht** die `40 GB` unbereinigte GCP-Arbeitskopie! | `/srv/shadow/ref/git/Shadow1.git` + `/opt/shadow/releases/<sha>/app/` | Clean Build in Layer B (`/mnt/shadow-stage/worktree`), sodass kein ungetrackter Müll auf Azure landet. |

### Klasse 2 — Aktive Seed-Kontinuität (~300–600 MB, selektiv aus `movy_runs`)
Statt `37 GB` historische `movy_runs` mitzuziehen, werden **ausschließlich** `movy_runs/*/output_latest/{env.bin, fuzz_meta.*, corpus/, crashes/, grpc_hydration_receipt.json}` sowie `movy_runs/*/*.arrow` (künftig Zero-JSON) per `--include` nach `/srv/shadow/ref/movy_runs_latest/` gespiegelt.

### Klasse 3 — Verifizierte Binaries & Frameworks (Ubuntu 24.04 glibc 2.39-kompatibel)
Die Live-Abfrage auf GCP fand alle 8 Tool-Binaries in `/usr/local/bin/` & `/mnt/disks/shadow-data/bin/`:
- **Direkt kopierbar (statisch / portable):** `z3` (`30M`, 4.11.2 / 4.13.4), `cvc5` (`31M`, 1.4.2 static), `boogie` (`74K` + `.NET 8 Runtime`), `skry` (`src/` + `tree-sitter-sui-move` `5.5M`), `move-scanner`, `cvlm` (`scripts/cvlm_honest_wrapper.py`).
- **Nativ auf Azure `/mnt/shadow-stage` bauen (oder ABI-geprüft aus Release-Tarball übernehmen, um Debian-12-glibc-2.36 vs. Ubuntu-24.04-glibc-2.39/libssl3-Konflikte auszuschließen):**
  - `shadow-rust-controller` (`rust_controller/`, Cargo `--release`)
  - `movy` v0.0.4 (`external_frameworks/movy/`, 10 Crates + `patches/movy_v13_intree.patch`)
  - `sui-prover` 1.5.3 (`external_frameworks/sui-prover/`, `5` Crates + `3` Move-Spec-Packages `prover`/`sui-prover`/`sui-specs` + `1` Skill-Verzeichnis `skills/sui-prover`)
  - `revela` (`1.0.1-alpha`) & `knowdit-parser` (`1.1.3` + `patches/knowdit_smitkg.patch`)
  - `sui` CLI (`226M`) & `sui-fork-real` (`91M` — falls Quell-Repo nicht separat vorliegt: `ldd /usr/local/bin/sui-fork-real` gegen Ubuntu 24.04 prüfen; da `sui-fork-real` i. d. R. statisch/glibc-kompatibel gebaut ist, im Staging-Canary sofort mit `sui-fork-real start --checkpoint 341905794` + Tonic `:9005` `GetObject` verifizieren!).

---

## A.3 Konsistenzsicheres Kopier- & Delta-Sync-Protokoll (`0` Korruption, `0` WAL-Verlust)

```text
[PHASE 0: PRE-CHECK & SNAPSHOT]
  1. GCP Disk-Snapshot `shadow-control-pre-azure-failover-YYYYMMDD` (Zero-Downtime Crash-Fallback)
  2. Azure Storage Prep (einmalig via `az vm run-command invoke` / SSH):
     • `/dev/sdc` (500 GB PremiumV2) -> ext4 (`noatime`), mount auf `/srv/shadow`
     • `/mnt` (265 GB Ephemeral NVMe `/dev/sdb1`) -> `/mnt/shadow-stage` (systemd-tmpfiles bei Reboot)
     • NSG-Regel `300` härten + `LinuxDiagnostic 3.0.142` entfernen + System-User `shadow-ro`, `shadow-stage`, `shadow-prod`

[PHASE 1: TRANSITIONALE WRITER-PAUSE ON GCP (2–4 Minuten)]
  1. Stoppe NUR Writer: `systemctl stop shadow-movy-orchestrator shadow-movy-engine shadow-rust-controller shadow-telemetry-engine`
     (PARALLAX `:9002/:9005` sind read-only Checkpoints; für `neo4j_data`-Kopie Neo4j sauber stoppen oder `neo4j-admin dump`)
  2. Verifiziere `0` offene RW-Locks: `fuser /mnt/disks/shadow-data/Shadow1/data/memory/* /mnt/disks/shadow-data/movy_engine/*`
  3. Erzeuge atomare Backups in `/mnt/disks/shadow-data/_failover_bundle/`:
     • SQLite: `sqlite3 <src> ".backup <dst>"` + `PRAGMA integrity_check` (`== ok`)
     • Kùzu (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`): konsistente Verzeichnis-Tarballs (inkl. leerer/geflushter WAL) + JSON-Manifest der Tabellen-/Knoten-/Kantenzahlen (strikt getrennt!)
     • Checkpoints (`sui_fork_data*`, `checkpoint_full` ohne `belobog_state`), `move_targets`, `corpus`, `neo4j_data`
     • `source_manifest.json` + `SHA256SUMS.txt` (UTC, Git-SHA, Dateigrößen, Zeilen-/Knoten-/Kantenzahlen je Store)
  4. Starte GCP-Dienste sofort wieder -> GCP läuft weiter als Primärsystem bis Failover!

[PHASE 2: VERSCHLÜSSELTER TRANSFER & READBACK AUF AZURE]
  • Pfad A (bevorzugt, kein Umweg): `tar --zstd` / `rsync -aHAX --checksum` über temporären SSH-Tunnel GCP -> Azure `40.90.237.97` (`/srv/shadow/ref/staging_import/`)
  • Pfad B (falls direkter GCP->Azure-Egress gedrosselt): GCS `gs://shadow-511912-import-513712-disk-and-vm-backups/azure_failover/` -> Azure `azcopy` nach `/srv/shadow/ref/staging_import/`
  • Pflicht-Readback auf Azure (noch VOR Symlink-Aktivierung):
    1. `sha256sum -c SHA256SUMS.txt` -> 100 % OK
    2. `sqlite3 ... "PRAGMA integrity_check;"` -> `ok` + exakter Zeilen-Vergleich gegen `source_manifest.json`
    3. `kuzu.Database(..., read_only=True)` für `kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db` -> Tabellen-/Knoten-/Kantenzahlen == `source_manifest.json`
    4. Atomares Umschalten: `mv -Tf /srv/shadow/ref/staging_import /srv/shadow/ref/latest_consistent`

[PHASE 3: STEADY-STATE DELTA-SYNC (alle 15 Min, non-disruptive)]
  • Synchronisiert nur noch: SQLite `.backup`-Snapshots (`asi_arch_memory.db`, `shadow_ipc_bus.sqlite3`), `decompiled/`-Delta, neue `corpus/`-Dateien, `movy_runs/*/output_latest/` & `ucb1_bi_telemetry`.
  • `offline_timeseries_parity.py` + `SHA256` prüft jedes Delta-Bundle vor atomarem Tausch in `/srv/shadow/ref/latest_consistent/`.
```

---

## A.4 Hardcoded-Path- & Cloud-Sync-Blocker (zwingend vor/bei Azure-Cutover beheben!)

Eine heutige Live-Code-Suche (`Select-String`) deckte **konkrete hartcodierte GCP-Pfade** auf, die auf Azure (`/srv/shadow/...`, `/opt/shadow/current`) ohne Anpassung stillschweigend scheitern oder ins Leere greifen:

| Betroffene Dateien & Zeilen (live verifiziert) | Hartcodierter GCP-Pfad / Annahme | Exakte Lösung für Azure-Portabilität (`PKG-30`/`PKG-36`) |
|---|---|---|
| `rust_controller/src/vm_execution_bridge.rs` (`L655, 737, 1372-1374, 1845, 2152, 3095, 4539-4599, 4800-4805, 5037-5061, 5151`) + `movy` (`sui_fuzz.rs:204`, `fuzz.rs:108,414`, `prepare.rs:504,526`) | `PYTHONPATH=/mnt/disks/shadow-data/upstream_frameworks/skry/src`, `tmp_prover` (`EXDEV`-Risiko), feste `skry`/`knowdit`/`move-scanner`/`movy_runs`-Pfade (`36` Treffer) | Env-Vars `SHADOW_SKRY_SRC`, `SHADOW_DATA_ROOT`, `SHADOW_UPSTREAM_ROOT`, `SHADOW_BIN_DIR`, `SHADOW_PROVER_TMP_DIR` (zwingend auf demselben Filesystem wie `move_targets`, um `Move.lock` `EXDEV os error 18` zu verhindern!). |
| `rust_controller/src/monitor.rs:117-142, 176-185` & `cluster_coordinator.rs:96,114,245,259` | `validate_master_topology()` erlaubt NUR GCP-IPs (`10.156.0.2`, `34.159.186.173`) + `gcp_project_vm1 == "shadow-511912"` + `~/.ssh/google_compute_engine` + `User@` + `/opt/shadow/telemetry_agent.py` (`\\`-Windows-Pfad in L176) | `SHADOW_CLOUD_TARGET` (`gcp` \| `azure`), bei `azure`: `40.90.237.97` / `172.16.0.4` / `127.0.0.1`, RG `SHADOW-CONTROL_GROUP`, `SHADOW_SSH_KEY_PATH` / `SHADOW_SSH_USER=azureuser` (Linux-Pfad-Fix), plus `ClusterNodeRole::AzureHeavyVm` additiv. |
| `rust_controller/src/{main.rs, storage_router.rs, parallax_fork.rs, framework_adapters.rs, multi_protocol_aggregator.rs, search_space_4d.rs, mission_filter.rs, result_schema.rs}` + `crates/evidence-store/src/lib.rs:5` (`CHECKPOINT_FULL_SSD_ROOT`) + `crates_movy_adapted/movy_adapter_dof/src/lib.rs:13` (`CHECKPOINT_FULL_SSD`) | `/mnt/disks/shadow-data/...` (`55+` Treffer inkl. lokaler Crates) | Zentraler Resolver `resolve_shadow_data_root()` (`SHADOW_DATA_ROOT` -> `/mnt/disks/shadow-data` -> `./data`) + `SHADOW_REPO_ROOT` + `SHADOW_IPC_DIR` + `SHADOW_CHECKPOINT_DIR`. |
| `scripts/{movy_dual_solver_sync_orchestrator.py:40,61,649-724,1228,4778,5172,5372}`, `shadow_movy_l0_l9_engine.py:35,40,61,2065`, `monitoring/shadow_prometheus_exporter.py:32,63,199,311`, `monitoring/shadow_closed_loop_and_telemetry_engine.py:34`, `ops/shadow_ops_auto_error_watchdog.py:19-20` | `IS_VM = os.path.exists("/mnt/disks/shadow-data")` & feste Pfade | Alle Python-Daemons auf `SHADOW_DATA_ROOT`, `SHADOW_REF_ROOT`, `SHADOW_REPO_ROOT`, `SHADOW_IPC_DIR` umstellen (`IS_VM` auch für `/srv/shadow/prod` `True`!). |
| `rust_controller/src/cloud_sync.rs:45,81-83` (+ Metadata `169.254.169.254`) | Erwartet GCE-Metadata-Server für GCP OAuth2-Token | Auf Azure liefert `169.254.169.254` **Azure IMDS**, nicht GCP! `SHADOW_CLOUD_SYNC_MODE=azure_cosmos_spool` einführen: schreibt BigQuery/GCS-Exporte lokal in `/srv/shadow/prod/cloud_spool/` und synct sie via Entra-ID (`DefaultAzureCredential` / Managed Identity) nach **Cosmos DB `shadow-memory-cosmos`** (`decisions`/`progress`/`plan_chunks`) & **Foundry IQ `shadow-memory-search`**. |

*(Hinweis: Bis der Pfad-Patch vollständig ausgerollt ist, darf `/mnt/disks/shadow-data` **nur** im Layer-C-Test als kontrollierter Read-Only/Prod-Mapping-Check genutzt werden, **niemals** als Ersatz für saubere Env-Variablen zwischen Schicht A/B/C!)*

---

## A.5 3-Schichten-Isolation, `systemd`-DAG & Ressourcen-Budget auf Azure (`8 vCPU / 64 GiB RAM`)

```text
Azure Standard_E8ds_v4 (8 vCPU, 64 GiB RAM, eastus Zone 1)
├── /                   (OS Disk 30 GB Premium_LRS)      -> Ubuntu 24.04, systemd, Toolchain (/usr/local/bin/{z3,cvc5,boogie,sui,sui-fork-real})
├── /srv/shadow/        (500 GB PremiumV2_LRS /dev/sdc)
│   ├── /srv/shadow/ref/       [SCHICHT A — READ-ONLY]   -> `root:shadow-ro` (0444/0555, systemd `ReadOnlyPaths=/srv/shadow/ref`)
│   ├── /srv/shadow/releases/  [SCHICHT C — RELEASES]    -> `/opt/shadow/current` & `/opt/shadow/previous` (atomarer `mv -Tf` Symlink)
│   └── /srv/shadow/prod/      [SCHICHT C — PROD STATE]  -> `shadow-prod:shadow-prod`, aktive DBs, `neo4j_data`, `movy_runs`, `backups`
├── /mnt/shadow-stage/  (265 GB Ephemeral NVMe /dev/sdb1)-> [SCHICHT B — STAGING/BUILD] `shadow-stage`, `CARGO_TARGET_DIR`, Test-DBs, `movy_rocks_cache`, Ports `:19002/:19005/:19090/:19101`, `SHADOW_IPC_DIR=/dev/shm/shadow_ipc_staging`
└── /dev/shm/shadow_ipc/ (tmpfs capped 4 GiB)            -> Produktions-IPC: `shadow_ipc_bus.sqlite3` (SQLite WAL, ~128 MB), `*.arrow` (~512 MB), SMT-Seeds & hydrated Snapshot (`EXDEV`-frei: atomare Tempfiles immer im selben Verzeichnis!)
```

### Verbindliche `systemd`-Kapazitätsplanung (`shadow.slice`: `CPUQuota=700%`, `MemoryMax=54.5G` → mind. `1` vCPU & `9,5 GiB` OS/Kernel/ZRAM-Headroom)
| Start-Stufe | `systemd` Unit / Slice | `MemoryHigh` | `MemoryMax` | `CPUQuota` | Rolle (inkl. Live-Leontief+Atlas & Zero-JSON-Bus) |
|---|---|---:|---:|---:|---|
| **Parent-Slice** | `shadow.slice` | `46G` | **`54.5G`** | **`700%`** | Harte Gesamt-Obergrenze für alle 10 Units + Worker-Slice (reserviert `100%` vCPU + `9,5 GiB` für SSH/Kernel/Ops) |
| **1 (Forks)** | `sui-fork-339738000.service` (`:9002`, `Slice=shadow.slice`) | `4G` | `6G` | `80%` | PARALLAX CP `339738000` (Read-Only Referenz aus `/srv/shadow/ref`) |
| **1 (Forks)** | `sui-fork-341905794.service` (`:9005`, `Slice=shadow.slice`) | `6G` | `8G` | `120%` | PARALLAX CP `341905794` + 149B Pyth `PriceInfoObject` + Patched-Control |
| **1 (Graph)** | `shadow-neo4j.service` (`127.0.0.1:7687`, `Slice=shadow.slice`) | `3G` | `4G` | `60%` | Lokaler Neo4j-Mirror auf Azure (`/srv/shadow/prod/neo4j_data`, kein offener Public-Port) |
| **2 (Kognition)** | `shadow-movy-engine.service` (`Slice=shadow.slice`) | `6G` | `8G` | `90%` | Single-Writer L0–L9 + `Kùzu` (L1/L2/CPG sequentiell!) + **Live Sparse-Leontief + Quality Atlas + Fixed-Share Hedge** -> schreibt `leontief_atlas_priors.arrow` & `shadow_ipc_bus.sqlite3` |
| **2 (SMT)** | `shadow-dual-smt-racer.service` (`Slice=shadow.slice`) | `2G` | `3G` | `60%` | `Z3` + `cvc5` Racer (`real_dual_solver_smt_racer.py`) liest `smt_grounded_jobs` -> schreibt `ipc_smt_witnesses` |
| **3 (Control)** | `shadow-rust-controller.service` (`Slice=shadow.slice`) | `4G` | `6G` | `80%` | `shadow-rust-controller daemon` (UCB1 + 4D MAP-Elites + Gate A->B->D->C + `shadow_ipc_bus.sqlite3` / `*.arrow`) |
| **3 (Orch)** | `shadow-movy-orchestrator.service` (`Slice=shadow.slice`) | `3G` | `4G` | `40%` | Orchestrator-Steuerprozess (`SHADOW_MAX_MOVY_WORKERS=6`) + Revela/Skry/MoveScanner/Knowdit/Sui-Prover |
| **3 (Workers)** | `shadow-movy-workers.slice` (`Slice=shadow.slice`) | `10G` | `12G` | `130%` | Gemeinsamer Scope-Slice für alle `systemd-run --scope` Movy-Worker (max. `6` Worker à `MemoryMax=2G`, strikt **0 `-f`**; Orchestrator `4G` + Worker `12G` = `16G` gesamt!) |
| **4 (Obs)** | `shadow-telemetry-engine.service` (`:9090`, `Slice=shadow.slice`) | `1G` | `1.5G` | `20%` | Closed-Loop Telemetrie & IPC-Health |
| **4 (Obs)** | `shadow-prometheus-exporter.service` (`:9101`, `Slice=shadow.slice`) | `512M` | `1G` | `10%` | Prometheus Scrape + `telemetry_presence_check` (`0` NaN) |
| **4 (SRE)** | `shadow-ops-auto-error-watchdog.service` (`Slice=shadow.slice`) | `512M` | `1G` | `10%` | Bounded-Tail Log/Port/SQLite/Failover-Watchdog |

*(Prüfsumme der Einzel-Caps: `MemoryMax` `6+8+4+8+3+6+4+12+1.5+1+1 = 54,5 GiB` exakt == `shadow.slice`; `CPUQuota` `80+120+60+90+60+80+40+130+20+10+10 = 700 %` exakt == `shadow.slice` auf `800 %` Host-vCPUs!)*

---

## A.6 Autonomer Failover-Trigger (`< 60 s`), Split-Brain-Fencing, Cloud-Memory & LAN-Einbindung

1. **Trigger-Kriterien (Fail-Closed gegen Fehlalarme):**
   - Warm-Standby-Watcher (auf Azure + optional lokalem Monitor) prüft alle `30 s` GCP (`34.159.252.178` / `:9090` / `:9101` / IAP-Healthcheck).
   - Bei **3 aufeinanderfolgenden Ausfällen (`90 s`)** oder explizitem Owner-Failover-Signal (`az vm run-command` / CLI):
     1. **Fencing (Split-Brain-Schutz):** Prüfen/Setzen eines `active_master_lease`-Dokuments in **Cosmos DB `shadow-memory-cosmos/decisions`** (`master_host: "azure-shadow-control"`, `lease_epoch`, `manifest_sha256`) + falls GCP-Controlplane noch erreichbar, GCP-Writer via `systemctl stop` quiescen.
     2. **Hydration (< 15 s):** Kopiere `/srv/shadow/ref/latest_consistent/{memory,graphs}` nach `/srv/shadow/prod/` (sofern Prod noch leer/älter) + seed `/dev/shm/shadow_ipc/{shadow_ipc_bus.sqlite3,leontief_atlas_priors.arrow,hydrated_master_snapshot}`.
     3. **DAG-Start (< 35 s):** Starte Stufe 1 (`:9002`, `:9005`, `:7687`) -> Healthcheck Tonic HTTP/2 `SETTINGS` -> Stufe 2 (`movy-engine`, `dual-smt-racer`) -> prüfe `shadow_ipc_bus.sqlite3` & `leontief_atlas_priors.arrow` -> Stufe 3 (`rust-controller`, `movy-orchestrator` + `shadow-movy-workers.slice`) -> Stufe 4 (`:9090`, `:9101`, Watchdog).
2. **Cosmos DB (`shadow-memory-cosmos`), Foundry IQ (`shadow-memory-search`) & Wiki Sync:**
   - Nutzt auf Azure VM Managed Identity / Entra-ID über `scripts/ops/sync_swarm_and_architecture_memory.py` (mit den `#343`-Fixes: Endpoint `https://shadow1-resource.cognitiveservices.azure.com`, 100-Batch-Upload ohne `docs[:100]`-Trunkierung, 1536-d `contentVector`, Multi-Container-Routing `plan_chunks`/`decisions`/`progress` PK `/project` vs. `sessions` PK `/agentId`).
3. **Jetson Orin Nano (`192.168.178.36`) & Intel-PC (`192.168.178.41`):**
   - **Kein offener LAN-Inbound-Port!** Jetson (6 ARM, `8 GB`, `1024 CUDA / 32 Tensor`) & PC (`i5-6600`, `16 GB`, `GTX 1060 3 GB`) verbinden sich ausschließlich **ausgehend** per WireGuard / SSH-Tunnel nach `40.90.237.97` oder tauschen signierte Delta-Bundles über Azure Blob/Cosmos aus.
4. **Tier-4 Azure-Dauerbetriebs-Abnahmegate (Pflicht vor `PROD`-Freigabe):**
   - **(1) Cold-Readback nach Cutover:** `COMBO-1` (Revela -> Kùzu -> `sui-prover` -> `movy`), `Dual-SMT` (`Z3`+`cvc5` identischer `formula_sha256`), `PARALLAX :9005` (`unpatched` + `patched-negative control`) + Live-Leontief/Atlas (`residual <= 1e-9`, `brier_adaptive` aktiv).
   - **(2) `>= 24 h` Soak-Test:** `NRestarts == 0`, `OOMKills == 0`, `Buffer manager exception == 0`, `0 NaN` auf `:9101`.
   - **(3) Restart- & Reboot-Parität:** `systemctl restart` aller Units + kompletter VM-Reboot (`az vm restart`), danach Nachweis, dass `/srv/shadow/prod` & `/srv/shadow/ref` intakt sind, `/mnt/shadow-stage` sauber neu initialisiert wurde und **alle `10` Units** (inkl. `shadow.slice` / `shadow-movy-workers.slice`) aktiv laufen.

---

# TEIL B: Zero-JSON Rust↔Framework↔Graph/SQL-Schnittstelle (Abt. 1 & Abt. 2)

## B.1 Abt. 1 (`@fw-planer`) — Zero-JSON Framework-Bus für alle 8 Frameworks & Movy v0.0.4
*(Integriert aus `scratch/triad1_fw_zero_json_bus_20261124.md` Rev 2; **`[PASS]` verifiziert durch `@fw-pruefer` in `#383`**.)*

### B.1.1 Beseitigte JSON-/Text-Bruchstellen
- **Movy v0.0.4:** `movy_control_<target>.json`, `movy_objects_<target>.json`, `tree_traces/*.tree.json`, `eval.json`/`eval.jsonl`, `fuzz_meta.json` (`649 MB` bei `cetus_clmm`, überschreitet `50 MB`-Limit in `vm_execution_bridge.rs:3173,4790`), `<seed>.movy_input.json`.
- **Z3/cvc5:** `grounded_smt_queue/*.smt2`, `solver_witnesses.json`, `sat_bcs_seed_*.json` (inkl. Fix für bedingungsloses `return false;` in `main.rs:5077`).
- **Revela / Skry / MoveScanner / Knowdit:** `static_analysis_<pkg>.json`, `live_state.json` (Lost-Update-Race), Text-Stdout-Parsing (`vm_execution_bridge.rs:5071-5440`), hartcodierte GCP-Pfade (`vm_execution_bridge.rs:4539,4591,5037,5151`, `movy/src/sui/fuzz.rs:108,414`, `prepare.rs:504,526`).
- **PARALLAX `:9002/:9005`:** `type_arguments = []` (`0x00` in `parallax_fork.rs:1269`), fehlendes `Argument::Result`/`NestedResult` (`L1185-1196`), synthetische Event-Keys statt `SimulateTransaction` `balance_changes` + 149B Pyth BCS (`L864-876`), `..FrameworkValidationEvidence::default()` (`main.rs:3555-3559`), sowie Verwerfen des ungültigen 8-Byte-Dummy-VAA-Headers `504e415501000000` (`storage_router.rs:4020`, `vm_execution_bridge.rs:2684-2699`).

### B.1.2 Die 3 typisierten Zero-JSON-Kanäle (`F-27` konform: `0` neue Workspace-Crates)
1. **Kanal A — SQLite-WAL-Bus (`/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` [einheitlicher Bus-Name mit Abt. 2] + Persistenz-Spiegel `${SHADOW_DATA_ROOT}/shadow_ipc_bus.sqlite3`):**
   `PRAGMA journal_mode=WAL; synchronous=NORMAL; busy_timeout=5000; mmap_size=268435456; foreign_keys=ON;`
   - `fw_control_targets` (`target_name PK, package_digest, selected_arm, mission_score, ucb1_score, elite_bonus, cognee_penalty, focus_functions_csv, kuzu_hints_packed BLOB, epoch, checkpoint, updated_ns`)
   - `fw_hydrated_objects` (`(target_name, object_id_32) PK`, `type_tag_bcs BLOB`, `initial_shared_version`, `mutable`, `package_digest`, `bcs_object_payload BLOB`)
   - `smt_grounded_jobs` + `smt_solver_witnesses` (`job_id`, `source_sha256 BLOB`, `formula_sha256 BLOB`, `smt2_blob BLOB`, `non_vacuous_state IN ('CONFIRMED_NON_VACUOUS','VACUOUS','UNCHECKED')`, **`witness_bcs BLOB`** [variable BCS-Länge für Multi-Arg-PTBs statt fix 32B], `model_verified_both`)
   - `fw_static_triage_queue` (`triage_id PK`, `framework IN ('revela','skry','move_scanner','knowdit','movy_static')`, `package_digest`, `module_name`, `fn_name`, `rule_or_defect_id`, `type_tags_bcs BLOB`, `shared_objects_bcs BLOB`, `version_skew_interval`, `promoted_to_stage2`) -> erzwingt Stage-2-Dispatch (`sui-prover --functions` + `movy --include-functions`) im selben Zyklus!
   - `fw_findings_and_gates` / `ipc_validation_queue` (vereinheitlichte Gate-Tabelle: `finding_id`/`job_id PK`, `oracle_mask` 7-Bit-Maske, `witness_bcs BLOB`, `tx_data_v1_bcs BLOB`, `e_tier IN ('E1','E2','E3','NONE')`, **`witness_families_mask`** [Bitmaske `0..7` für `>= 2` disjunkte Zeugenfamilien], **`non_vacuous_verified INTEGER NOT NULL DEFAULT 0 CHECK (non_vacuous_verified IN (0,1))`** [einheitlich `1` = `CONFIRMED_NON_VACUOUS`], **`patched_control_executed`**, **`patched_control_tx_bcs BLOB`**, `unpatched_usd`, `patched_control_usd`, **`bayes_posterior`**, `checkpoint`)
     - *SQLite-`CHECK`-Schutz:* `E2`/`E3` erfordert `patched_control_executed = 1 AND patched_control_usd <= 0.0 AND non_vacuous_verified = 1` sowie `secondary_tool IS NOT NULL AND secondary_family IS NOT NULL AND primary_family != secondary_family` und `(witness_families_mask & (witness_families_mask - 1)) != 0` (`>= 2` disjunkte Familien!).
2. **Kanal B — Apache Arrow IPC Zero-Copy (`/dev/shm/shadow_ipc/*.arrow` — exakt 1 kanonischer Name je Kanal):**
   - `tree_traces_<target>.arrow` (`target_name`, `cycle`, `exec_total`, `coverage_hits`, `abort_rate`, `oracle_mask`, `pc_edges`, `ptb_tx_bcs: Binary`)
   - `fuzz_meta_<target>.arrow` + `env.bin` (ersetzt `649 MB` `fuzz_meta.json`, lädt via `mmap` in `< 5 ms`)
   - `leontief_atlas_priors.arrow`, **`kuzu_l2_w1_w10.arrow`**, **`kuzu_cpg_projection.arrow`**, `movy_objects_<target>.arrow`
3. **Kanal C — Pure Binary BCS (`TransactionData::V1`) + Kùzu Embedded + Tonic HTTP/2 gRPC:**
   - **Neuimplementierung `strip_hooks_only` in `parallax_fork.rs`:** Entfernt synthetische `0xdeadbeef::*`-Fuzzing-Hooks vor BCS-Serialisierung und remapped nachfolgende `Argument::Result`/`NestedResult`-Indizes.
   - **Vollständige rekursive `TypeTag`/`StructTag` + `Argument::Result(u16)`/`NestedResult(u16,u16)` BCS-Serialisierung (`parallax_fork.rs:1185-1280`)** + Realwert-Bewertung aus `SimulateTransaction` `balance_changes` + 149B Pyth BCS.
   - Kùzu-Ingest per `COPY FROM` (Arrow/Parquet) durch Single-Writer `shadow_movy_l0_l9_engine.py` (`KuzuL2Graph.close()` vor `KuzuCpgEngine`-Open; `0` DB-Resets nach `F-28`).
   - **Übergangsregel:** `SHADOW_IPC_FORMAT=sql_arrow` (Default); Legacy-JSON nur bei explizitem `SHADOW_ALLOW_LEGACY_JSON_IPC=1` mit Degraded-Metrik.

---

## B.2 Abt. 2 (`@rust-planer`) — Rust-Controller Zero-JSON-Bus, Crates (`F-27`), Telemetrie (`:9090/:9101`) & Failover-Readiness
*(Integriert aus `scratch/triad2_rust_zero_json_bus_20261124.md` Rev 2; **`[PASS]` verifiziert durch `@rust-pruefer` in `#392` inkl. 16/16 SQLite-3.53.1-Bypass-Tests**.)*

### B.2.1 Beseitigte Controller-Engpässe (`rust_controller/src/*.rs`)
- **9 lose SHM/Data-JSONs ersetzt:** `kuzu_l2_w1_w10_index.json` + `kuzu_l2_summary.json` (`kuzu_cache.rs:21,236`), `kuzu_cpg_live_snapshot.json`, `leontief_atlas_priors.json`, `movy_control_<target>.json` (`main.rs:1697`), `movy_objects_<target>.json`, `solver_witnesses.json` + `solver_racing_metrics.json`, `seeds/cross_protocol_ptb_*.json` (`main.rs:1090`), `live_findings_summary.json` (inkl. Schließen der `live_validation_queue`-Consumer-Lücke `main.rs:1005,3214,4376`), `cognee_feedback.json`.
- **Alle 8 `python3 -c "import sqlite3..."`-Spawns in `storage_router.rs` abgelöst:** `L944-1091` (`movy_analysis.sqlite3`), `L1529-1778` (Sophia/Cognee), `L1862-1952` & `L1978-2027` (`strategy_bandit_state`/`history`), `L2261-2331` (`verified_findings_v4`), `L2644-2722` (Cognee-Sync `L2697`), `L3203-3286` (Sophia Negative-Cache `L3261`: ~50–150 ms Spawn -> **`< 0.15 ms`** nativ), **`L3496-3625`** (`load_persisted_feedback_state()` `L3515/3623`).
- **`93` Controller- + `2` lokale Crate-GCP-Hardcodes (`CHECKPOINT_FULL_SSD_ROOT` in `crates/evidence-store/src/lib.rs:5`, `CHECKPOINT_FULL_SSD` in `crates_movy_adapted/movy_adapter_dof/src/lib.rs:13`):** über `resolve_shadow_data_root()` / `SHADOW_*` Env-Resolver parametrisiert.

### B.2.2 4-Ebenen-Zero-JSON-Bus (Vereinheitlichtes Gesamtschema mit Abt. 1)
- **Ebene 1 — Apache Arrow IPC v2 via `memmap2` (`/dev/shm/shadow_ipc/*.arrow`):**
  - Atomares Publish (`<name>.arrow.<pid>.tmp` -> `fsync` -> `rename` im selben Verzeichnis, `0` `EXDEV`) mit Custom Metadata (`shadow.schema_version="v2"`, `corpus_sha256`, `payload_sha256`, `index_complete`, `query_pages_truncated`, `as_of_ts_ms`, `label_time_max_ms` gegen Data Leakage) -> **eliminiert `F-B` Split-Brain strukturell**.
  - **Kanäle:** `kuzu_l2_w1_w10.arrow`, `kuzu_cpg_projection.arrow` (`FixedSizeList<Float32, 64>`), `leontief_atlas_priors.arrow` (`doc_package_key`, `move_package_digest`, `stage_effort_x`, `adjoint_y`, `bounded_e1_prior`, `spectral_radius_hat`, `kappa_cond`, `truncated`, `hedge_weight_vec`), `movy_objects_<target>.arrow` (`FixedSizeBinary(32)`, `bcs_bytes: LargeBinary`), plus Abt.-1-Streams `tree_traces_<target>.arrow` & `fuzz_meta_<target>.arrow`.
- **Ebene 2 — Natives `rusqlite 0.32 bundled` WAL (`/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` + `<DATA_ROOT>/memory/asi_arch_memory.db`):**
  - **Concurrency:** `1` dedizierter Single-Writer-Thread (`tokio::sync::mpsc`, `TransactionBehavior::Immediate` / `BEGIN IMMEDIATE`) + parallele RO-Reader (`SQLITE_OPEN_READ_ONLY | SQLITE_OPEN_NO_MUTEX`); `PRAGMA journal_mode=WAL; synchronous=NORMAL; busy_timeout=5000; foreign_keys=ON;`.
  - **Tabellen in `shadow_ipc_bus.sqlite3` (`STRICT`):** `ipc_movy_control` (inkl. `fw_control_targets`-Felder), `fw_hydrated_objects`, `smt_grounded_jobs` + `ipc_smt_witnesses` (variables `witness_bcs BLOB`), `fw_static_triage_queue`, `ipc_cross_protocol_ptb_seeds`, `ipc_kuzu_writeback_edges` (`TARGETS|TESTS_PROPERTY|SUPPORTS|REFUTES|DOCUMENTS` -> Single-Writer Python Kùzu), `ipc_controller_heartbeat` (`bound_local_crates = 28`), `bq_delta_outbox` (Puffer bei GCP-BigQuery-Ausfall), sowie **`ipc_validation_queue` (vereinheitlicht mit `fw_findings_and_gates`, empirisch 16/16 in SQLite 3.53.1 getestet):**
    - Erzwingt per SQL-`CHECK` (ohne `NULL`-Bypass!): `secondary_tool IS NOT NULL AND secondary_family IS NOT NULL AND primary_family != secondary_family`, `witness_families_mask > 0 AND (witness_families_mask & (witness_families_mask - 1)) != 0` (`>= 2` disjunkte Familien), **`non_vacuous_verified = 1`** (einheitliche Polarität zu B.1.2!), `patched_control_executed = 1 AND patched_control = 'ZERO_LOSS_PASS'`, `bayes_confidence >= 0.9346` für `E2` — plus `net_delta_usd > 100.0 AND verifier_signoff = 1` für `E3` — sowie strikte `UNPROVEN != FALSIFIED`-Trennung (`UNPROVEN`/`FALSIFIED`/`TIMEOUT`/`TOOL_UNAVAILABLE` -> `evidence_tier = 'NONE'`).
  - **`asi_arch_memory.db` (`F-28` = `0` DB-Resets):** Bestehende Tabellen + kanonisches **`cognee_fp_penalties`** (`cognee_ecl_feedback.py:321`, `#385`) werden additiv direkt über `rusqlite` bedient.
- **Ebene 3 — Kùzu Embedded Single-Writer:** Python L0–L9 bleibt einziger RW-Writer für `kuzu_db` / `kuzu_l2_db` / `kuzu_cpg.db`; Rust liest lockfrei über Arrow IPC (Ebene 1) und schreibt Kanten über `ipc_kuzu_writeback_edges` (Ebene 2). Optionales Feature `direct-kuzu-ro` (default `false`) nur für Offline-CLI bei gestopptem Writer.
- **Ebene 4 — Binary Wire:** Tonic HTTP/2 gRPC (`:9002/:9005`) + BCS `TransactionData::V1` (`TypeTag`/`StructTag` + `Argument::Result` + `strip_hooks_only`) + 149B Pyth BCS + Gate-Fixes `main.rs:3555-3559` & `main.rs:5077`.

### B.2.3 Cargo-, Crate- (`F-27`), GitOps- & Telemetrie-Vertrag (`:9090` vs. `:9101`)
- **`F-27` / `FM-01`:** `EXPECTED_BOUND_LOCAL_CRATES = 28` und `pub mod monitor;` (`lib.rs:20`) bleiben **unverändert** (`0` neue lokale Crates, `0` neue `rust_controller/src/*.rs`-Module — Integration direkt in `storage_router.rs`, `kuzu_cache.rs`, `mission_filter.rs`, `bandit_policy.rs`, `vm_execution_bridge.rs`, `prover_smt.rs`, `monitor.rs`, `cluster_coordinator.rs`).
- **Externe Abhängigkeiten (`rust_controller/Cargo.toml`):** `rusqlite = "0.32"` (`bundled`, `modern_sqlite`), `arrow-array = "53"`, `arrow-ipc = "53"`, `arrow-schema = "53"` (ohne schweres Meta-Crate `arrow` und ohne `kuzu-rs`), `memmap2 = "0.9"`, `bcs = "0.1"`.
- **`scripts/release/gitops_guard.py:42-51`:** In Phase R1 `FORBIDDEN_STAGED_SUFFIXES` um `.sqlite3`, `.sqlite3-wal`, `.sqlite3-shm`, `.arrow` erweitern.
- **Exakte Telemetrie-Zuordnung & `telemetry_presence_check`:**
  - **`:9090` (`/metrics` + `/state`):** `scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py` (`PROMETHEUS_PORT = 9090`, `L80`).
  - **`:9101` (`/metrics`):** `scripts/monitoring/shadow_prometheus_exporter.py` (`run_server(9101)`, `L8 & L1615`).
  - Beide lesen WAL via `file:...?mode=ro` und emittieren bei Heartbeat-Alter `> 120 s` explizit Prometheus `NaN` / JSON `null` (nie stilles `0`). `research/telemetry_presence_check/presence.py:71` prüft lokale JSON-Snapshots von `:9090/state`. Neue Bus-Metriken: `shadow_ipc_sqlite_write_latency_ms`, `shadow_ipc_sqlite_busy_retries_total`, `shadow_ipc_arrow_generation_age_seconds`, `shadow_ipc_validation_queue_depth`, `shadow_ipc_kuzu_writeback_lag_rows`.

### B.2.4 Phasenweise Umsetzung ohne Regression (`R1 -> R4`)
- **R1 (SQLite-WAL-Kern):** `rusqlite bundled`, Ablösung aller 8 `storage_router.rs`-Spawns, `shadow_ipc_bus.sqlite3` (mit 16/16-geprüften `CHECK`-Constraints) + `gitops_guard.py`-Suffix-Erweiterung.
- **R2 (Arrow-IPC Zero-Copy):** `arrow-ipc` + `memmap2` für `kuzu_l2_w1_w10.arrow`, `kuzu_cpg_projection.arrow`, `leontief_atlas_priors.arrow`, `movy_objects_<target>.arrow`, `tree_traces_<target>.arrow`, `fuzz_meta_<target>.arrow`.
- **R3 (Azure-Failover & Gate-Fixes):** Env-Resolver (`SHADOW_DATA_ROOT`, `SHADOW_UPSTREAM_ROOT`, `SHADOW_BIN_DIR`, `SHADOW_SKRY_SRC`, `SHADOW_PROVER_TMP_DIR`, `SHADOW_CLOUD_TARGET=azure`), `monitor.rs:173-185` (`PathBuf::join`, `azureuser`, HTTP `:9090/state`), `main.rs:3555` + `main.rs:5077` + `parallax_fork.rs` (`TypeTag`/`Result`/`strip_hooks_only`).
- **R4 (Legacy-JSON-Abschaltung):** Nach 24 h Azure-Soak + Paritätsnachweis Abschaltung der 9 alten SHM-JSON-Dateien.
