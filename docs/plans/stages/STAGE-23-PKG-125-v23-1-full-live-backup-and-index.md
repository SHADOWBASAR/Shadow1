# STAGE-23: SHADOW v23.1 Voll-Live-Aktivierung, Persistente SSD-Backups, Voll-Indexierung & Lebenszyklus (`PKG-125`, `v23.1`)

> **Stufen-Verantwortlicher:** `@coordinator` / `@rust-leiter` / `@graph-leiter` / `@azure-deploy-sync` / Abteilungs-Leiter  
> **Kanonisches Master-Kapitel:** [`CAP44`](../sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md)  
> **Zuständige Pakete:** `PKG-125`  
> **Stand:** 2026-12-11, `v23.1` / `PKG-125`  
> **Zustandsspeicher-Pointer:** [`docs/coordination.json#/current_execution/state_pointer`](../../coordination.json) $\to$ [`docs/progress.json#/pkg125_v23_1_full_live_activation_and_backups_2026_12_11`](../../progress.json)  

---

## 1. Neun-Punkte-Planungsmatrix (Standard-Dimensionen)

| Dimension | Verbindliche Spezifikation |
| :--- | :--- |
| **1. Zweck** | Etablierung des stabilen v23.1 Voll-Live-Betriebs über Dual-GCP Frankfurt und Jetson Orin; Schutz vor Spot-VM-Präemption durch 15-minütiges WAL-sicheres SQLite-Backup-Mirroring auf persistenten SSDs; 100 % Source-Paritäts-Audit (6.983 Dateien, 6.322 Symbole); ehrliche Null-Exploit-Bilanz (`E3 = 0`). |
| **2. Geltungsbereich** | Gesamtes SHADOW-System über die 3 Zonen: Entwicklung (`DEVELOPMENT` auf Windows-Desktop), Deployment/CI (`GATE_AND_CI` auf Shadow1-PKG28C-Uebergabe) und Produktion (`PRODUCTION_GCP` Frankfurt Node 1 + Node 2 + Edge Jetson + LAN PC). |
| **3. Eingang** | Commit `9b4ceaec3a35c3306caa7c7905d0acd2806e9ee0` auf Branch `feat/movy-01-06-integration`; `env.bin` Live-RAM-Hydrierung; Pyth Hermes VAA-Feeds (149B BCS); PARALLAX Checkpoint `341905794`. |
| **4. Zuständiges Modul** | `@coordinator` (Gesamtleitung), `@rust-leiter` (`rust_controller`, `mission_filter.rs` Arrow-Fix), `@graph-leiter` (Kùzu CPG AST 78k, L2 Arrow 22MB Aktivierung), `@azure-deploy-sync` (SSD-Backup-Mirror, Node 2 Pipeline). |
| **5. Ausgang & nächster Leser** | **Ausgang:** Gespiegelte SSD-Backups (6.365 Dateien / 78,07 MB) auf Node 1 (`/srv/shadow/prod/backups/live_state_mirror/`) und Node 2 (`/srv/shadow/backups/node1_spot_mirror/`); persistierte Telemetrie und Audit-Befunde in `docs/progress.json`.<br>**Nächster Leser:** `@coordinator`, `@verifier`, Swarm-Spezialisten via `docs/coordination.json` und `docs/00-MASTER-INDEX.json`. |
| **6. Umgebung** | **Node 1 Spot:** `shadow-spot-control` (IP `34.179.242.246`, 12 vCPU / 112 GiB, Frankfurt `europe-west3-a`, 200 GB pd-ssd).<br>**Node 2 Tooling:** `instance-20261210-151437` (IP `35.234.72.132`, 8 vCPU / 64 GiB, Frankfurt `europe-west3-b`, 242 GB pd-ssd).<br>**Jetson Orin:** `192.168.178.36` (CUDA 13.2 FP64, 8-Op Leontief GPU).<br>**LAN PC:** `192.168.178.41` (Offline Heavy Prover).<br>**Archiv:** Azure `40.90.237.97` (deallokiert). |
| **7. Abnahme (DoD)** | 1. `check-protection` PASS (`bound_local_crates_count() == 28`, `pub mod monitor;` erhalten).<br>2. `check-doc-integrity` PASS (`ok: true`, 16 Mermaid-Blöcke intakt).<br>3. Backup-Service aktiv: `shadow-persistent-backup.timer` läuft alle 15 min mit Exit 0 (`6.365` Dateien gespiegelt).<br>4. Node-2-Pipeline gehärtet: 6/6 Verifier-Engines in < 3s SUCCESS.<br>5. 0 Parse-Fehler über alle JSON-Konfigurationen (`json.tool` RC=0). |
| **8. Beleg** | 1. `docs/progress.json#/pkg125_v23_1_full_live_activation_and_backups_2026_12_11`<br>2. `docs/00-PROGRESS.md` (PKG-125 Abschnitt)<br>3. GitHub Actions Run `#48691545437`<br>4. SonarQube Quality Gate Passed (`SHADOWBASAR_Shadow1`)<br>5. Board-Meldungen `#174`, `#175`, `#176`, `#179`, `#180`, `#185`, `#186`, `#190`. |
| **9. Offene Frage / Lücke** | Das Backup-Skript [`scripts/ops/shadow_persistent_backup.py`](../../../scripts/ops/shadow_persistent_backup.py) (produktiv auf Node 1 unter `/srv/shadow/prod/backups/shadow_persistent_backup.py`) wurde vollständig in das lokale Git-Repository gespiegelt und per `py_compile` syntax-verifiziert. |

---

## 2. Abnahme-Kriterien nach Arbeitssträngen

1. **Track T1: Persistente SSD-Sicherung gegen Spot-VM-Präemption:**
   - 15-Minuten-Timer `shadow-persistent-backup.timer` triggert WAL-sichere `sqlite3.Connection.backup()` auf `shadow_ipc_bus.sqlite3` und `asi_arch_memory.db`.
   - Spiegel 1 auf Node-1-SSD (`/srv/shadow/prod/backups/live_state_mirror/`): 6.365 Dateien, 78,07 MB.
   - Spiegel 2 auf Node-2-SSD (`/srv/shadow/backups/node1_spot_mirror/`): 6.365 Dateien, 78,07 MB.

2. **Track T2: Codebasis-Voll-Indexierung & Parität:**
   - 6.983 Dateien und 6.322 Symbole erfasst; 100 % Source-Parität gegen HEAD `9b4ceaec`.
   - Alle 28 lokalen Crates und 28 Controller-Module intakt (`F-27`/`F-28`).

3. **Track T3: Tuning & Hardening (3 verifizierte Punkte):**
   - Bugfix in `rust_controller/src/mission_filter.rs`: 38-Spalten Arrow String-Buffer Stride-3-Korrektur verifiziert.
   - Kùzu L2 22 MiB Arrow-Aktivierung auf Node 1 (`/dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow`, FreshIndex mit bis zu 231 Hints).
   - Node-2 Verifier-Pipeline-Entkopplung (Option B): `shadow-movy-l0-l9-engine` als 15-min Hintergrund-Timer; Verifier schließt in 2,51s fehlerfrei ab.

4. **Track T4: Wissenschaftliche Evidenz & Bug-Bounty-Triage:**
   - `E1`: 168 Skry Datalog Violations, 831 MoveScanner Patterns, 15.169 SAT-Zeugen ($0.00).
   - `E2`: 3 Read-Only Constant Getter / Struct Constructors simuliert ($0.00, 0 Objektmutationen).
   - `E3 = 0`: Exakt 0 mutierte Mainnet-Objekte, 0 ungrounded Exploits.

---

## 3. Disjunkte Datei-Claims (Single-Writer)

- **Dokumentations- und Planungs-Claim (`@flash-b-plans`):** `docs/plans/stages/STAGE-23-PKG-125-v23-1-full-live-backup-and-index.md`, `docs/plans/sections/CAP44*.md`, `docs/plans/stages/README.md`, `docs/plans/sections/README.md`, `docs/coordination.json`, `docs/progress.json`, `docs/00-MASTER-INDEX.json`, `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`, `docs/00-PROGRESS.md`.
- **Fremde Pfade (strikt unberührt):** `README.md`, `AGENTS.md`, `GEMINI.md`, `docs/00-NAVIGATION-HUB.md`, `implementation_plan.md`, `docs/00-MASTER-ARCHITECTURE-PLAN.md`, `scripts/*`, `rust_controller/*`.

---

## 4. Multi-Node & Backup-Systemarchitektur (Mermaid)

```mermaid
flowchart TD
    subgraph NODE1["GCP Node 1: shadow-spot-control (34.179.242.246 / 200 GB SSD)"]
        N1_SHM["/dev/shm/shadow_ipc (RAM: env.bin, SQLite WAL, Arrow Streams)"]
        N1_CTRL["rust_controller (28 Crates + 28 Module + monitor)"]
        N1_BKUP["shadow-persistent-backup.timer (15 min)"]
        N1_SSD["Node 1 pd-ssd: /srv/shadow/prod/backups/live_state_mirror/ (6.365 Dateien / 78 MB)"]
        N1_CTRL -->|WAL Writes| N1_SHM
        N1_BKUP -->|SQLite .backup()| N1_SHM
        N1_BKUP -->|Mirror Local| N1_SSD
    end

    subgraph NODE2["GCP Node 2: instance-20261210-151437 (35.234.72.132 / 242 GB SSD)"]
        N2_SSD["Node 2 pd-ssd: /srv/shadow/backups/node1_spot_mirror/ (6.365 Dateien / 78 MB)"]
        N2_PIPE["node2_verifier_pipeline (6/6 Engines SUCCESS in 2.51s)"]
        N2_FORMAL["Formal & Graph: Kuzu CPG 189k, Neo4j 5.26, Z3/cvc5, Skry"]
    end

    subgraph EDGE["Edge & LAN Subsysteme"]
        JETSON["Jetson Orin (192.168.178.36, 8-Op GPU Leontief Priors, CUDA 13.2)"]
        PC["LAN Prover PC (192.168.178.41, Offline Heavy Prover)"]
    end

    N1_BKUP -->|Inter-VM SCP Sync lt 1ms| N2_SSD
    JETSON -.->|Async SBF Priors| N1_CTRL
    PC -.->|Offline SAT Witness| N2_FORMAL
    NODE1 <-->|Frankfurt Inter-VM VPC Tunnel lt 1ms| NODE2
```
