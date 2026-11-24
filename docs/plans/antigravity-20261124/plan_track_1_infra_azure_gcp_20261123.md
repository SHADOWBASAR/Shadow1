# Plan Track 1: Azure VM (`40.90.237.97`) & GCP `shadow-control` — Read-Only Infrastruktur-, Migrations- & 3-Schichten-Isolationsplan

- **Datum / UTC:** `2026-11-23T22:19:42Z`
- **Autor:** `@pkg-vm` (Track 1 von `#327` — **100 % READ-ONLY**, 0 Repo-/VM-/DB-/Disk-Mutationen)
- **Quellen & Belege:** Live `az` CLI (`Azure subscription 1`, `c9d1e8db-5ab9-40b8-bd67-151aa2d7dc4a`), Live `gcloud` CLI (`shadow-511912`, `silaeren2018@protonmail.com`), [config/gcp-targets.json](../../../config/gcp-targets.json#L1-L76), [docs/reports/PKG-28C-SCHWARM-UEBERGABE.md](../../reports/PKG-28C-SCHWARM-UEBERGABE.md#L15-L76).

---

## 1. Azure VM `shadow-control` (`40.90.237.97`) — Verifizierter Ist-Zustand (Read-Only)

### 1.1 Compute, OS, Sicherheit & Extensions
| Attribut | Gemessener Ist-Wert (`az vm show` / `get-instance-view` / `list-sizes`) | Bewertung / Handlungsbedarf |
|---|---|---|
| **Subscription / Account** | `Azure subscription 1` (`c9d1e8db-5ab9-40b8-bd67-151aa2d7dc4a`), Tenant `6cabe8a6-7f86-4312-8ba6-f54e37ddc8a3`, `ersin@antifalsebounty.de` (`Enabled`) | Aktiv, getrennt von GCP `shadow-511912` (`config/gcp-targets.json:4-13`) |
| **VM / RG / Location / Zone** | `shadow-control`, RG `SHADOW-CONTROL_GROUP`, Region `eastus`, **Availability Zone `1`** | Zonal gepinnt (kritisch für Disk-Attach, s. §1.2) |
| **SKU / Kapazität** | **`Standard_E8ds_v4`**: **8 vCPUs**, **64 GiB RAM** (`65,536 MiB`), **300 GiB lokaler Temp-NVMe/SSD** (`307,200 MiB`), max. `16` Data-Disks | **33 % weniger vCPUs & RAM als GCP (`12 vCPU / 96 GiB`)** → Worker-Concurrency auf Azure begrenzen (6 Movy-Worker) oder vor Vollbetrieb auf `Standard_E16ds_v4` skalieren |
| **OS-Image & Boot** | `Canonical:ubuntu-24_04-lts:server:24.04.202611170` (`Ubuntu 24.04 LTS`), Hyper-V `Gen V2`, **TrustedLaunch** (`SecureBoot=true`, `vTPM=true`) | Modernes Ubuntu 24.04; `PowerState/running` (`ProvisioningState/succeeded` `2026-11-23T18:41:23Z`) |
| **Netzwerk & NSG (`shadow-control-nsg`)** | Public IP `40.90.237.97`, Private IP `172.16.0.4`; **einzige Inbound-Regel:** Priority `300`, `Allow Tcp 22`, **`src = *` (0.0.0.0/0)** | **Sicherheits-Blocker vor Produktivnahme:** SSH (`22`) auf feste Owner-IP / Azure Bastion / WireGuard einschränken; `:9090`, `:9101`, `:9005`, `:18790` bleiben korrekt intern |
| **Admin & SSH-Probe (`BatchMode=yes`, `ConnectTimeout=5`)** | `adminUsername = azureuser`, `disablePasswordAuthentication = true`; TCP `:22` erreichbar (`ED25519`-Hostkey erhalten), aber lokale Keys (`~/.ssh/id_rsa`, `~/.ssh/google_compute_engine`) erhielten `Permission denied (publickey)` | VM wurde mit Azure-Key `generated-by-azure` provisioniert (Azure SSH-Key-Ressourcen `shadow` & `shadow-control_key` in `SHADOW-CONTROL_GROUP`). Kein Gast-Readback ohne `.pem` oder explizite Freigabe für Key-Injektion via `VMAccessForLinux` (`Ready`) |
| **VM-Extensions** | Guest Agent `2.16.0.2` (`Ready` `22:15:53Z`), `GuestConfiguration` `1.26.122` (`Ready`), `VMAccessForLinux` `1.5.24` (`Ready`), `RunCommandLinux` `1.0.12` (`Ready`), **`LinuxDiagnostic 3.0.142` (`Not Ready`, Exit 52)** | **Defekte Legacy-Extension:** LAD 3.0 verlangt Python 2 (`No Python 2 interpreter found`) auf Ubuntu 24.04 → im Setup-Schritt entfernen (stattdessen lokaler Prometheus + optional Azure Monitor Agent `AMA`) |

### 1.2 Storage-Inventar & Kritischer Zonen-Befund
| Ressource | Größe / SKU | IOPS / MB/s | Status / Zone | Befund |
|---|---|---|---|---|
| `shadow-control_OsDisk_1_4a00...` | OS Disk, `Premium_LRS` (`ReadOnly` Cache) | Standard Premium | `Attached` (Zone `1`), `17:35:45Z` | Ubuntu 24.04 Systemplatte |
| **`shadow` (LUN 0)** | **500 GB**, `PremiumV2_LRS`, `caching: None` | **3,000 IOPS / 125 MB/s** | `Attached` (`shadow-control`, **Zone `1`**), `17:58:53Z`, `createOption: Empty` | **Leere Rohplatte** — ideal für Layer (a) + Layer (c) (IOPS/MB/s bei Bedarf ohne Downtime skalierbar) |
| **`shadow-gcp-import-500`** | **500 GB**, `StandardSSD_LRS` | **500 IOPS / 100 MB/s** | **`Unattached`**, **`zones: None` (nicht-zonal!)**, `18:01:26Z`, `createOption: Empty` | **KRITISCH:** (1) `createOption: Empty` → enthält **keinen** GCP-Datenstand (vgl. `PKG-28C-SCHWARM-UEBERGABE.md:22,66`); (2) **nicht-zonale Disk (`zones: None`) kann nicht an eine zonale VM (`zones: ['1']`) gehängt werden!** Vor W1-Import entweder löschen (spart Kosten) oder durch Zone-1-Disk / `shadow111` ersetzen |
| Storage Account `shadow111` (RG `shadow`, `eastus`) | `StandardV2_LRS`, `FileStorage` | Azure Files | Aktiv in `eastus` | Brauchbar als entkoppelte Staging-/Backup-Ablage für W1-Archive (NICHT für Live-Kùzu/SQLite-Locks!) |
| Lokale Temp-Disk (`Standard_E8ds_v4`) | **300 GB** Ephemeral Local NVMe/SSD (`/mnt`) | Hohe lokale NVMe-IOPS | Ephemer (geht bei Deallocate verloren) | Ideal für **Layer (b)**: Cargo `target/`-Build-Cache, Staging-/Canary-Testläufe & flüchtige Test-DB-Kopien |

### 1.3 Nachzuholender Read-Only Gast-Check auf Azure (sobald `.pem` vorliegt / Key freigegeben ist)
```bash
ssh -i <shadow-control_key.pem> -o BatchMode=yes -o ConnectTimeout=5 azureuser@40.90.237.97 \
  "uname -a; lscpu | grep -E 'Model name|^CPU\(s\):'; free -h; lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT; df -h; \
   for b in rustc cargo python3 movy z3 cvc5 sui skry move-scanner knowdit revela sui-prover; do printf '%s=' \"\$b\"; which \"\$b\" 2>/dev/null || echo MISSING; done"
```

---

## 2. GCP `shadow-control` (`shadow-511912`, `34.159.252.178`) — IAP-Diagnose & W1-Exportplan

### 2.1 Verifizierte Root-Cause der IAP-SSH-Abwürfe (`plink Exit 1` / `4033`)
- **Live-Gegenprobe (`2026-11-23T22:15:14Z`):** `gcloud compute ssh shadow-control --account=silaeren2018@protonmail.com --project=shadow-511912 --zone=europe-west3-a --tunnel-through-iap --command "echo GCP_SSH_OK; uptime; df -h / /mnt/disks/shadow-data"` → **`rc = 0` (`GCP_SSH_OK`)**!
- **Kein Firewall-/IAM-/Billing-Defekt:**
  - Billing: `billingEnabled = true` (`billingAccounts/01DFDE-35B7F2-8045E3`, konsistent zu `config/gcp-targets.json:26,33`).
  - IAM: `silaeren2018@protonmail.com` besitzt `roles/owner`, `roles/iap.admin`, `roles/compute.admin`.
  - Firewall `default-allow-ssh`: `INGRESS`, `disabled = false`, `src = ['35.235.240.0/20']` (IAP), `tcp:22`.
  - Instanz: `n2-custom-12-98304` (`12 vCPU`, `96 GiB RAM`), `RUNNING`, `up 4 days, 12:11` (`lastStartTimestamp: 2026-11-19T02:03:47-08:00`), `/dev/root` `242G` (`152G` genutzt / `90G` frei = `63 %`).
- **Tatsächliche Ursachen der intermittierenden `4033`-Abbrüche (`PKG-28C-SCHWARM-UEBERGABE.md:57`):**
  1. **100 % CPU-Vollauslastung auf allen 12 Kernen:** `load average: 12.05, 12.35, 12.35` (12 Movy-Fuzz-Worker + Rust-Controller + Movy-Engine + `otelopscol`), sodass `sshd`/IAP-Tunnel-Handshakes unter Lastspitzen sporadisch das IAP-Backend-Timeout (`4033`) reißen.
  2. **Serial-Port-Log (`port=1`) eingefroren bei Byte `61678494` (`2026-11-22T00:00:02Z`):** Direkt nach `rsyslog.service: Sent signal SIGHUP` (`logrotate.service`) stellte `rsyslog` die Ausgabe auf `ttyS0` ein; davor füllten `otelopscol`-Stacktraces (`PermissionDenied` auf `#303598591671`, `queue_sender.go:57`) den Ringpuffer.

### 2.2 GCP-Platten-, Snapshot- & Bucket-Inventar (Stand `2026-11-23`)
- **5 angehängte Platten (`445 GB` gesamt):**
  - `shadow-control-boot` (`250 GB`, `pd-balanced`, `READ_WRITE`) — enthält `/` **und** `/mnt/disks/shadow-data` (`152 GB` belegt, `90 GB` frei).
  - 4 historische **Read-Only**-Archivplatten: `shadow-heavy-data-recovered` (`100 GB`), `shadow-backup-prover-worker` (`35 GB`), `shadow-backup-heavy-worker` (`30 GB`), `shadow-backup-revela-vm3` (`30 GB`).
- **11 Snapshots:** `10` vom `2026-11-13/14` + `1` Boot-Snapshot `shadow-control-pre-v13-e0-20261119` (`53,2 GB` storageBytes) vom `2026-11-19` → **kein Post-`PKG-22/23`-Snapshot vorhanden!**
- **15 GCS-Buckets (`EUROPE-WEST3`):** inkl. der 4 kanonischen Buckets aus `config/gcp-targets.json:38-43` (`artifacts`, `knowledge`, `backups`, `knowledge_base`).

### 2.3 Konsistenter Read-Only-Datenexport GCP → Azure (W1-Vertrag, streng getrennt von 28C)
Gemäß [PKG-28C-SCHWARM-UEBERGABE.md](../../reports/PKG-28C-SCHWARM-UEBERGABE.md#L65-L75) gilt: **Niemals laufende SQLite-/Kùzu-Dateien roh kopieren und niemals ohne Konsistenzpunkt, Quellmanifest und Rückleseprüfung migrieren.**

1. **Freigabe-Gate (W1 separat):** Explizite Owner-Freigabe für GCP-Egress (`EUROPE-WEST3` → Azure `eastus`, ca. `40–70 GB` komprimiert) und Writer-Pause einholen.
2. **Transaktionskonsistenter Export auf GCP (`shadow-control`):**
   - **Stufe A (vorab, zero-downtime):** GCP-Disk-Snapshot von `shadow-control-boot` erstellen (`shadow-control-w1-pre-export-YYYYMMDD`) als Crash-Fallback.
   - **Stufe B (Writer-Pause 2–5 min):** `shadow-movy-engine`, `shadow-movy-orchestrator`, `shadow-rust-controller`, `shadow-telemetry-engine` geordnet stoppen (`systemctl stop`), damit alle WALs geflusht und geschlossen sind (`0` offene RW-Locks).
   - **Stufe C (saubere Snapshots + `source_manifest.json`):**
     - SQLite: `sqlite3 asi_arch_memory.db ".backup '/tmp/w1_export/asi_arch_memory.db'"` + `PRAGMA integrity_check;` + exakte Zeilenzahlen (`episodes`, `sophia_episode_provenance`, `cognee_fp_penalties`).
     - Kùzu: separate Verzeichnis-Tarballs für `kuzu_db` (L1), `kuzu_cpg.db` (CPG) und `kuzu_l2_db` (L2) mit getrennten `CALL show_tables()` + Knoten-/Kantenzahlen (nicht addieren!).
     - Statische Artefakte: `move_targets/` (inkl. `_vendor_cache/`), `checkpoint_full/` (`cp=341905794`), `data/corpus/`, `data/bigquery_mirror/`, `movy_runs/*/output_latest/{eval.json,grpc_hydration_receipt.json,crashes/}`.
     - `SHA256SUMS.txt` + `source_manifest.json` (Host-ID, UTC-Zeitstempel, Git-SHA, Dateigrößen, Zeilen-/Knoten-/Kantenzahlen je Store) erzeugen; GCP-Services danach wieder starten (GCP bleibt Read-Only-Fallback bis W1-Abnahme!).
3. **Verschlüsselter Transport & Zielverifikation auf Azure (`shadow-control`):**
   - Transfer via `azcopy` / `rclone` (über `gs://shadow-511912-import-513712-disk-and-vm-backups/w1_export/` → Azure Storage `shadow111` oder direktes `rsync --checksum` über SSH/WireGuard auf die formatierte Zone-1-Disk `shadow`).
   - **W1-Abnahmetest auf Azure:** `sha256sum -c SHA256SUMS.txt` **100 % OK**, SQLite `PRAGMA integrity_check == ok` + exakter Zeilen-Vergleich, Kùzu `Database(..., read_only=True)` + exakter Tabellen-/Knoten-/Kanten-Vergleich pro DB (`L1`, `CPG`, `L2` getrennt). Erst nach grünem Wiederherstellungstest darf GCP-Shutdown (`cost_cutover`) separat freigegeben werden.

---

## 3. Exakte 3-Schichten-Umgebungstrennung auf Azure (`shadow-control`)

Ziel: Strikt getrennte Mountpoints, Linux-User, SHM-Namespaces, Ports und Release-Symlinks, sodass weder ein Staging-Build noch ein fehlgeschlagener Canary jemals Produktiv-DBs, Referenz-Korpora oder laufende `shadow-*`-Services korrumpiert.

```text
Azure Standard_E8ds_v4 (8 vCPU, 64 GiB RAM)
├── OS Disk (Premium_LRS)                -> /                  (Ubuntu 24.04, systemd, Toolchain /usr/local/toolchain)
├── Persistent Data Disk `shadow`        -> /srv/shadow        (500 GB PremiumV2_LRS, Zone 1, ext4 noatime)
│   ├── /srv/shadow/ref/        [LAYER A — READ-ONLY]          (bind-mount ro oder root:shadow-ro 0555/0444)
│   ├── /srv/shadow/releases/   [LAYER C — IMMUTABLE RELEASES] (/opt/shadow -> /srv/shadow/releases + current Symlink)
│   └── /srv/shadow/prod/       [LAYER C — PROD STATE/DBs]     (Owner shadow-prod:shadow-prod 0750)
└── Ephemeral Local NVMe (300 GB)        -> /mnt/shadow-stage  (ext4/xfs, bei Reboot neu angelegt via systemd tmpfiles)
    ├── /mnt/shadow-stage/worktree/  [LAYER B — STAGING/BUILD] (sauberer Git-Checkout + CARGO_TARGET_DIR auf NVMe)
    ├── /mnt/shadow-stage/dbs/       [LAYER B — TEST DBs]      (isolierte Kopien von kuzu_cpg, kuzu_l2, sqlite)
    └── /mnt/shadow-stage/runs/      [LAYER B — CANARY RUNS]   (isolierte Movy-/Controller-Canary-Logs & Reports)
```

### Schicht (a): Read-Only Referenz- & Quellspiegel (`/srv/shadow/ref`)
- **Inhalt:**
  - `/srv/shadow/ref/git/Shadow1.git` (Bare-Spiegel gepinnter Commits),
  - `/srv/shadow/ref/move_targets/` (die 13 normalisierten Protokoll-Packages + `_vendor_cache/` + `movy-sui-stds/`),
  - `/srv/shadow/ref/checkpoint_341905794/` (unveränderlicher PARALLAX-Fork-Checkpoint),
  - `/srv/shadow/ref/corpus/` (`full_sui_move_security_corpus.jsonl`, `verified_findings_bq_mirror.json`, 94er Domain-Katalog, 16 Kalibrierungspaare),
  - `/srv/shadow/ref/w1_golden_manifests/` (`source_manifest.json` + `SHA256SUMS.txt`).
- **Härtung:** Eigentümer `root:shadow-ro`, Dateirechte `0444`/`0555`, zusätzlich per `systemd` `ReadOnlyPaths=/srv/shadow/ref` (bzw. `mount -o bind,ro`) geschützt. **Kein laufender Daemon hat Schreibrecht.**

### Schicht (b): Isoliertes Staging- / Canary-Verzeichnis & Test-DBs (`/mnt/shadow-stage`, lokale 300-GB-NVMe)
- **Zweck:** Schnelle Rust-/Movy-Release-Builds (`CARGO_TARGET_DIR=/mnt/shadow-stage/cargo-target`, `-j 4`), komplette Linux-Test-Gates (`cargo test --release`, `pytest`, `movy sui static-analysis`) und isolierte Canary-Probeläufe **ohne** Berührung von `/srv/shadow/prod/` oder `/dev/shm/shadow_ipc/`.
- **Strikte Isolation:**
  - Eigener System-User `shadow-stage` (kein Schreibrecht in `/srv/shadow/prod` oder `/opt/shadow`).
  - Eigener SHM-Namespace: `SHADOW_IPC_DIR=/dev/shm/shadow_ipc_staging`.
  - Eigene Test-DB-Kopien unter `/mnt/shadow-stage/dbs/` (aus `/srv/shadow/prod` nur per Read-Only-Snapshot/SQLite-`.backup` erzeugt, niemals geteilte Kùzu-Locks!).
  - Eigene Staging-Ports: PARALLAX `:19005`, Telemetry `:19090`, Prometheus `:19101`.
- **Gate-Pflicht vor Promotion in Schicht (c):**
  1. `gitops_guard.py verify-sync` `100 % SHA-256 OK`,
  2. `cargo test --release -j 4` (Rust-Controller + Movy `movy-fuzz` + `--bin movy`) **100 % PASS**,
  3. `.venv/bin/pytest -p no:cacheprovider` **100 % PASS**,
  4. Isolierter Canary-Start auf `/mnt/shadow-stage` + Readback (`grpc_hydration_receipt.json` Preimage-Match, `CpgVectorNode > 0`, `0` Buffer-Pool-Fehler, `HTTP 200` / `0 NaN`).

### Schicht (c): Produktive `systemd`-Services mit atomarem Binary-Release-Symlink & 1-Befehl-Rollback
- **Atomares Release-Layout (`/opt/shadow` → `/srv/shadow/releases`):**
  ```text
  /opt/shadow/releases/<YYYYMMDD-HHMMSS>-<git_sha7>/
  ├── bin/
  │   ├── shadow-rust-controller
  │   └── movy
  ├── app/                       (sauberer Python-/Config-Export: scripts/, edge_memory/, src/, config/, research/)
  ├── venv/                      (oder geteiltes gepinntes .venv mit requirements.lock SHA-256)
  └── RELEASE_MANIFEST.json      (git_sha, build_utc, rustc_version, SHA-256 aller Binaries & Skripte)

  /opt/shadow/current  -> /opt/shadow/releases/<active_release>   (atomar umgestellt via `ln -sfn ... current.new && mv -Tf current.new current`)
  /opt/shadow/previous -> /opt/shadow/releases/<prev_release>     (für 1-Befehl-Rollback)
  ```
- **Produktive Daten (`/srv/shadow/prod`, User `shadow-prod`):**
  - `/srv/shadow/prod/memory/` (`asi_arch_memory.db`, `kuzu_db/`, `cognee_memory.json`),
  - `/srv/shadow/prod/movy_engine/` (`kuzu_cpg.db`, `kuzu_l2_db/`, `static_analysis_reports/`),
  - `/srv/shadow/prod/movy_runs/` (6 Movy-Worker auf 8 vCPUs; skalierbar auf 12 bei `Standard_E16ds_v4`),
  - `/srv/shadow/prod/backups/` (automatische Pre-Canary-Backups + `SHA256SUMS.txt`),
  - `/dev/shm/shadow_ipc/` (Produktions-IPC, `tmpfs` Größe explizit auf `2G` begrenzt).
- **`systemd`-Härtung & Ressourcen-Budgets für `Standard_E8ds_v4` (8 vCPU / 64 GiB RAM):**
  - Gemeinsame Security-Direktiven in allen `shadow-*.service`:
    `User=shadow-prod`, `Group=shadow-prod`, `ProtectSystem=strict`, `ProtectHome=true`, `NoNewPrivileges=true`, `ReadOnlyPaths=/srv/shadow/ref /opt/shadow`, `ReadWritePaths=/srv/shadow/prod /dev/shm/shadow_ipc`.
  - Ressourcen-Caps (verhindern die GCP-`load=12.35`-IAP-Starvation!):

| Service | `ExecStart` (via `/opt/shadow/current`) | `MemoryHigh` | `MemoryMax` | `CPUQuota` |
|---|---|---:|---:|---:|
| `sui-fork-341905794.service` | `/usr/local/bin/sui-fork ... :9005` (RO Checkpoint aus `/srv/shadow/ref`) | `8G` | `12G` | `150%` |
| `shadow-movy-orchestrator.service` | `/opt/shadow/current/venv/bin/python /opt/shadow/current/app/scripts/movy_dual_solver_sync_orchestrator.py --daemon --max-workers 6` | `16G` | `22G` | `350%` |
| `shadow-rust-controller.service` | `/opt/shadow/current/bin/shadow-rust-controller` | `4G` | `6G` | `100%` |
| `shadow-movy-engine.service` | `/opt/shadow/current/venv/bin/python /opt/shadow/current/app/scripts/shadow_movy_l0_l9_engine.py --daemon --interval 120` | `8G` | `12G` | `100%` |
| `shadow-telemetry-engine.service` | `... shadow_closed_loop_and_telemetry_engine.py` (`:9090`) | `1G` | `2G` | `30%` |
| `shadow-prometheus-exporter.service` | `... shadow_prometheus_exporter.py` (`:9101`) | `512M` | `1G` | `20%` |
| **System-Reserve (SSH, Kernel, ZRAM, Ops)** | — | — | **~9 GiB frei** | **~50% Headroom** |

- **Atomarer Rollout & 1-Befehl-Rollback:**
  1. **Promote:** `ln -sfn "$(readlink -f /opt/shadow/current)" /opt/shadow/previous && ln -sfn "/opt/shadow/releases/${REL}" /opt/shadow/current.tmp && mv -Tf /opt/shadow/current.tmp /opt/shadow/current`
  2. **Gezielter Neustart:** `systemctl restart <nur betroffene shadow-*-Units>`
  3. **Pflicht-Readback (T1 `+15s`, T2 `+75s`):** `/proc/<pid>/exe` SHA-256 == `RELEASE_MANIFEST.json`, `systemctl is-active`, `:9101`/`:9090` `HTTP 200` + `0 NaN`, `grpc_hydration_receipt.json` Preimage-Match, `0` `Buffer manager exception`, `journalctl -p err == 0`.
  4. **Rollback (< 5 s):** `ln -sfn "$(readlink -f /opt/shadow/previous)" /opt/shadow/current.tmp && mv -Tf /opt/shadow/current.tmp /opt/shadow/current && systemctl restart <betroffene Units>`.

---

## 4. Priorisierte Umsetzungsreihenfolge (Voraussetzungen vor Ausführung)
1. **Owner-Entscheidung / Freigabe 1 (Azure Zugriff & Sicherheit):** SSH-Key (`shadow-control_key.pem`) lokal bereitstellen (oder eigenen Public Key via `VMAccessForLinux` autorisieren), NSG-Regel `300` (`src=*` → Owner-IP/Bastion) härten und defekte Legacy-Extension `LinuxDiagnostic 3.0.142` entfernen.
2. **Owner-Entscheidung / Freigabe 2 (Azure Disks & Sizing):** Unattached/leere nicht-zonale Disk `shadow-gcp-import-500` (`zones: None`) entfernen (kann nicht an Zone-1-VM gehängt werden), Zone-1-Disk `shadow` (`500 GB PremiumV2`) formatieren & unter `/srv/shadow` mounten; entscheiden ob `6` Movy-Worker auf `Standard_E8ds_v4` (`8 vCPU / 64 GiB`) genügen oder für `12` Worker auf `Standard_E16ds_v4` skaliert wird.
3. **Owner-Entscheidung / Freigabe 3 (W1-Datenexport getrennt von 28C):** Konsistenter GCP-Export (§2.3) inkl. Boot-Snapshot, Writer-Pause, `source_manifest.json`, SHA-256- & DB-Integritäts-Readback auf Azure — erst nach vollständiger Verifikation GCP-`cost_cutover` auslösen.
4. **3-Schichten-Bootstrap & Release-Cutover:** Erstes vollständiges Release aus sauberem Gate-Worktree (Track 5) über Schicht (b) Staging-Gate in Schicht (c) `/opt/shadow/releases/<sha>` promoten.
