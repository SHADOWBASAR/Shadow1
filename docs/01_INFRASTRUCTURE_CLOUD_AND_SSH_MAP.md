# 01: INFRASTRUCTURE, CLOUD SERVICES & SSH TOPOLOGY MAP

**Project SHADOW — Master-Infrastruktur & Netzwerk-Architektur**  
**Stand:** 05.11.2026  
**Ziel-Server:** Master-VM `instance-20261104-130247`

---

## 🧭 EINLEITUNG (ZWECK, KONTEXT & ZUSAMMENFASSUNG)

Dieses Dokument spezifiziert die vollständige Cloud-Infrastruktur, Hardware-Ausstattung, Festplatten-Partitionierung (`/dev/shm` vs. `/mnt/disks/shadow-data`), Port-Topologie (`:9000`, `:9002`, `:9005`, `:7687`, `:9090`) und SSH-Zugriffsarchitektur der 96-GB-Master-VM (`instance-20261104-130247`, `34.107.93.237`).
Verknüpft mit der Master-Synthese in [`00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/`](./00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) und [`Shadow1/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md).

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `view_file` (StartLine/EndLine) in das gesuchte Kapitel:
>
> - **1. Google Cloud Platform (GCP) Spezifikation** (Zeilen 37–53)
> - **2. Speicher- & Festplatten-Partitionen** (Zeilen 54–63)
>   - **Verzeichnisstruktur auf `/mnt/disks/shadow-data/`:** (Zeilen 64–105)
> - **3. Exakte SSH- & SCP-Befehle (Windows PowerShell)** (Zeilen 106–107)
>   - **Direkter interaktiver SSH-Zugang:** (Zeilen 108–112)
>   - **Direkter SSH per Standard OpenSSH:** (Zeilen 113–117)
>   - **Datei-Upload (SCP Local -> Remote):** (Zeilen 118–122)
>   - **Datei-Download (SCP Remote -> Local):** (Zeilen 123–127)
>   - **Befehl remote ausführen (ohne interaktive Shell):** (Zeilen 128–134)
> - **4. Port-Mapping & Netzwerk-Dienste auf der Master-VM** (Zeilen 135–149)
> - **5. Systemd-Dienste auf der Master-VM** (Zeilen 150–151)
>   - **`sui-rpc-shim.service` (`/etc/systemd/system/sui-rpc-shim.service`):** (Zeilen 152–170)
>   - **`google-cloud-ops-agent.service`:** (Zeilen 171–175)
> - **6. Externe Cloud-Dienste & Datenbanken** (Zeilen 176–188)

---

## 1. Google Cloud Platform (GCP) Spezifikation

| Eigenschaft | Wert |
| :--- | :--- |
| **GCP Projekt-ID** | `shadow-9cd16-513712` |
| **GCP Account** | `fatmabasar001@gmail.com` |
| **Region** | `europe-west3` (Frankfurt am Main) |
| **Zone** | `europe-west3-a` |
| **Instanzname** | `instance-20261104-130247` |
| **Maschinentyp** | `custom (e2, 12 vCPU, 96.00 GiB)` |
| **Externe IP** | `34.107.93.237` |
| **Interne IP** | `10.156.0.2` |
| **Benutzer** | `User` (Sudo-Berechtigung ohne Passwort) |
| **Betriebssystem** | Linux Ubuntu 22.04 LTS (Kernel 6.8.0 x86_64) |

---

## 2. Speicher- & Festplatten-Partitionen

```
$ df -h
Filesystem      Size  Used Avail Use% Mounted on
/dev/root       242G  103G  140G  43% /
tmpfs            32G   28M   32G   1% /dev/shm               # Zero-Copy RAM-Disk!
/dev/sdb1       300G   90G  210G  30% /mnt/disks/shadow-data # Primäre Arbeits- und Daten-Disk
```

### Verzeichnisstruktur auf `/mnt/disks/shadow-data/`:
```
/mnt/disks/shadow-data/
├── Shadow1/                  # 8,1 GB: Haupt-Workspace, Crates, Python-Engines, Edge-Memory
│   ├── crates/               # 16 spezialisierte Rust-Crates
│   ├── rust_controller/      # 21 Module des zentralen Rust-Controllers
│   ├── edge_memory/          # Kùzu, Sophia III, Graphnosis
│   ├── scripts/              # Synchronisations- & Bridge-Skripte
│   └── data/                 # JSON-Kataloge, Bounties, RPC-Cache
├── belobog_runs/             # 48 GB: Alle Belobog-Fuzzer-Queues, Crashes, eval.jsonl
│   ├── source_cetus_clmm/    # PID 1838832 (97 % CPU)
│   ├── onchain_defi_ptb/     # PID 3639731 (93 % CPU, 77.310 Seeds)
│   ├── heavy_multitarget/    # 50.612 Queue-Seeds
│   ├── source_navi/          # Navi-Fuzzer
│   └── real_suilend/         # Suilend-Fuzzer
├── movy_runs/                # 4,1 GB: Alle Movy-Fuzzer-Queues, Crashes, SQLite-Graph
│   ├── cetus_clmm/           # PID 3201569
│   ├── x_oracle/             # PID 4052985
│   ├── navi_prime/           # PID 3201570
│   ├── scallop_protocol/     # PID 1130684 (528 Objectives)
│   ├── suilend/              # PID 1130708 (651 Objectives)
│   ├── deepbook/             # PID 4089663 (464 Objectives)
│   ├── triplet1_cetus_navi/  # PID 216557 (386 Objectives)
│   ├── triplet2_scallop_sui/ # PID 1130685 (458 Objectives)
│   ├── smt_queue/            # 256-Bit QF_BV SMT2-Formeln für den Dual-Solver Racer
│   └── shadow_unified_graph.sqlite3 # 964 KB Knowdit-Graph (179 Verträge)
├── upstream_frameworks/      # 18 GB: Source-Code & Builds aller Frameworks
│   ├── movy/                 # BitsLabSec/movy v0.0.4 L0–L9
│   ├── belobog/              # ISSTA'26 Belobog Source + Crates
│   ├── sui-revela/           # Verichains Bytecode Decompiler
│   └── skry/                 # Datalog & Capability Graph Engine
├── backups/                  # 1,6 GB: Gesicherte Gold-Archive
│   └── gold_backup_pre_movy_pivot_20261105_171717.tar.gz (1,10 GB)
└── bin/                      # 139 MB: Kompilierte Binaries & Helper
    ├── cvc5                  # v1.4.2 Unrestricted Build
    ├── z3                    # v4.11.2 64-Bit
    ├── sui_rpc_shim.py       # RPC Interceptor & v6 Injector
    └── shadow_prometheus_exporter.py
```

---

## 3. Exakte SSH- & SCP-Befehle (Windows PowerShell)

### Direkter interaktiver SSH-Zugang:
```powershell
gcloud compute ssh instance-20261104-130247 --project shadow-9cd16-513712 --zone europe-west3-a
```

### Direkter SSH per Standard OpenSSH:
```powershell
ssh -i "C:\Users\User\.ssh\google_compute_engine" User@34.107.93.237
```

### Datei-Upload (SCP Local -> Remote):
```powershell
gcloud compute scp "C:\Pfad\Zur\Datei.ext" instance-20261104-130247:/tmp/Datei.ext --zone=europe-west3-a --project=shadow-9cd16-513712
```

### Datei-Download (SCP Remote -> Local):
```powershell
gcloud compute scp instance-20261104-130247:/mnt/disks/shadow-data/Shadow1/data/all_preserved_pocs_and_validated_findings.json "C:\Users\User\Desktop\shadowworktree\" --zone=europe-west3-a --project=shadow-9cd16-513712
```

### Befehl remote ausführen (ohne interaktive Shell):
```powershell
gcloud compute ssh instance-20261104-130247 --project shadow-9cd16-513712 --zone europe-west3-a --command "uptime; free -h"
```

---

## 4. Port-Mapping & Netzwerk-Dienste auf der Master-VM

| Port | Protokoll / Binding | Verantwortlicher Prozess & PID | Funktion |
| :---: | :---: | :--- | :--- |
| **`9000`** | `TCP 127.0.0.1:9000` | `sui_rpc_shim.py` (PID 581414) | Primärer Sui JSON-RPC Shim mit Bytecode v6 Paket-Injektor für Fuzzer. |
| **`9001`** | `TCP 127.0.0.1:9001` | `sui_rpc_shim.py` (PID 581414) | Sekundärer RPC Fallback-Port. |
| **`9002`** | `TCP 127.0.0.1:9002` | `sui-fork-real` (PID 9581) | **Gold Checkpoint 339738000**: Eingefrorener ungefixter Mainnet-Stand für Gate-C Replay ($E_{\text{anom}} > \$100$). |
| **`9005`** | `TCP 127.0.0.1:9005` | `sui-fork-real` (PID 2828916) | **Dynamic Checkpoint 341905794**: Jüngster Mainnet Snapshot für semantisches Upgrade-Diffing ($V_1 \to V_2$). |
| **`7687`** | `TCP 127.0.0.1:7687` | `Neo4j Master L3` (PID 2280356) | Bolt-Protokoll für den globalen Topologie-Graphen (13,4 GB RSS). |
| **`7474`** | `TCP 127.0.0.1:7474` | `Neo4j Master L3` | HTTP Web-UI für Graph-Visualisierung. |
| **`9100`** | `TCP 0.0.0.0:9100` | `shadow_prometheus_exporter.py` (PID 454563) | Prometheus Metrik-Endpunkt für Ops-Agent Telemetrie. |
| **`18789`** | `TCP 127.0.0.1:18789` | `OpenClaw Gateway` | WebSocket-Gateway für Cross-Agent-Kommunikation. |

---

## 5. Systemd-Dienste auf der Master-VM

### `sui-rpc-shim.service` (`/etc/systemd/system/sui-rpc-shim.service`):
```ini
[Unit]
Description=Sui RPC Shim
After=network.target

[Service]
Type=simple
User=root
ExecStart=/usr/bin/python3 -u /mnt/disks/shadow-data/bin/sui_rpc_shim.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```
- **Status prüfen:** `sudo systemctl status sui-rpc-shim.service`
- **Neustarten:** `sudo systemctl restart sui-rpc-shim.service`

### `google-cloud-ops-agent.service`:
- Überwacht CPU, Memory, Disk-I/O und Fuzzer-Telemetrie (`otelopscol` PID 364512 & `fluent-bit` PID 364530).

---

## 6. Externe Cloud-Dienste & Datenbanken

1. **Google Cloud BigQuery:**
   - Projekt: `shadow-9cd16-513712`
   - Dataset: `shadow_asi_arch` (89 Tabellen)
   - Kern-Tabellen: `autonomous_bqai_discovery_findings` (405.312 Zeilen), `function_defect_eval_space` (373.740 Zeilen), `verified_bounties` (63 Zeilen).
2. **Google Cloud Spanner:**
   - Instanz: `shadow1`
   - Datenbank: `shadow_unified_graph`
   - Schema: ISO-GQL Property Graph (`GraphNodes`, `GraphEdges`, `FrameworkExecutions`, `VerifiedFindings`).
3. **Google Cloud Storage (GCS):**
   - Buckets für Cold-Storage, Artefakt-Transfer und historische Snapshot-Archive.

