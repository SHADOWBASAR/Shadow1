# 21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md

<a id="current-ops-20261231"></a>
## Aktueller Betriebsstand (2026-12-31)

Dieser Abschnitt ist die aktuelle Betriebsergänzung; die historischen Wiederherstellungsquellen und Topologien weiter unten bleiben unverändert als Historie erhalten. Er ersetzt kein Deployment-GO.

| Bereich | Status | Nachweis / nächste Entscheidung |
|---|---|---|
| Quelle und CI | **LIVE für Commit-Verifikation** | `68e64eefe400a2cf6fe2daa13800cd485baf6e44`; GitLab `3267208218` success. Native VM2: Trace 2/2+8/8, Package-Gate 15/15, v7 21/21, Cross-Node 10/10 plus 59/59 angrenzende Tests; Secretscan sauber. |
| VM1 Movy | **PARTIAL** | 9/10 reale Subcommands mit Reader-Effekten; historischer `trace-tx`-Replay auf Protocol 111 mit `Success` und vollständigem Trace. Protocol 139 bleibt fail-closed; Sui-Rebase und Produktiv-Cutover bleiben offen. |
| VM2 Frameworks | **PARTIAL, v7-IR isoliert LIVE** | Strukturierte v7-IR mit 141 bytecode-gebundenen Modulen, 1.659 Funktionen und 2.737 Call-Kanten bis `resolve`/`DISPATCH_V7_IR_CONSUMER`; 21/21 Tests. Kein rekonstruierter Move-Quelltext und kein produktiver Consumer. Target-bound Move-2024-Specs und isolierte PARALLAX-Attestation bleiben offen. |
| Speicher und IPC | **LIVE als kanonische Pfade, Wirkung separat** | `/srv/shadow/prod/data/memory/`; `/srv/shadow/prod/ipc/`; Ladybug `/srv/shadow/prod/data/memory/ladybug_cpg_v27.lbug`. Dateianwesenheit ist kein Writer→Reader→Effect-Beweis. |
| Jetson und LAN | **PARTIAL, E1-CANARY** | Jetson `or@192.168.178.36`; LAN-Mirror `ff@192.168.178.61`. Generation-/Checkpoint-/Package-/Content-gebundener Canary mit 158 Observations, 158 Receipts, 12 Assignments und 2 Reader-Receipts; Produktions-VM2 unverändert. Mirror ist kein unabhängiger E2-/E3-Zeuge. |
| Cross-Node und Graphen | **PARTIAL, Produktivhandoff OFFEN** | Isolierter Writer→Reader→Effect-Canary bestanden; produktive Aktivierung nicht erfolgt. Kuzu→Ladybug-Parität inkl. W1–W11/kognitiver Brücken, Neo4j-L3-Füllstand/Reader und Objekt-ABI-Multi-Hop bleiben offen. Kein Neo4j-`--apply` ohne separates GO. |
| Pyth Hermes | **MISSING** | Auf VM1 ist kein Hermes-Key konfiguriert; signierter VAA-Pfad antwortet `401 unauthorized`. Key nicht in Chat, Logs oder Commits ausgeben. |
| Evidenz und Sicherheit | **NICHT FREIGEGEBEN** | `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-TX. Keine Fund-/Bounty-Behauptung aus Prozess-, CI-, Graph- oder Solveraktivität. |

**Betriebsgrenzen:** Öffentliche Movy-Lesevorgänge und lokale Fork-Ausführung bleiben getrennt (`https://fullnode.mainnet.sui.io` versus loopback `127.0.0.1:9002`); PARALLAX-Ports bleiben loopback-only. Kein produktiver Controller-/Daemon-Restart ohne separates Deploy-GO. F-27/F-28, keine DB-/Graph-Resets und keine Mainnet-Transaktionen bleiben verbindlich.

<!-- SHADOW-DR-SOURCE-SCOPE BEGIN -->
<a id="recovery-source-scope"></a>
## Aktuelle Einordnung der historischen Wiederherstellungsquellen
Dieses Betriebshandbuch trägt den Stand30.10.2026. Es beschreibt getrennte Worker-Bootdisks, eine Daten-SSD und weitere Spiegel; die spätere große VM ersetzt diese Quellen nicht. Historische IPs, Projekte und Befehle unten sind keine aktuelle Betriebsanweisung. Aktive Ziele aus config/gcp-targets.json, Kopien/Migration mit W1 abstimmen.

- `snap-ssd-live-final-1`: Quelle `shadow-heavy-data-ssd`, **100GB pd-ssd**.
- `snap-vm1-live-final-1`: Quelle `shadow-heavy-worker-spot`, **30GB Bootdisk**.
- `snap-vm2-live-final-1`: Quelle `shadow-prover-worker-spot`, **35GB Bootdisk**.
- Daneben: Bucket-Fullbackup/Docs, BigQuery, Jetson-readable_backup und Jetson-bigquery_mirror; Neo4j/Sophia/Cognee/Windows-Steuerung bleiben eigene Rollen/Quellen.

Die Größen bezeichnen dokumentierte Quelldisk-Kapazitäten, nicht gemessene Snapshot-Speicherbelegung. READY-/Konsistenz-/RTO-/RPO-Aussagen unten sind historische Angaben, keine heutige Wiederherstellungsabnahme. Anwendungs-/Datenbankkonsistenz, Checkpoint und vollständige Rückverbindungen separat prüfen; laufende RAM-/Prozesszustände nicht aus einer Diskkopie ableiten. Kleine Codearchive repräsentieren nicht automatisch SSD-Caches, Protokollzustände oder Datenbanken.

Verbindliche [Quellen- und Testplanung](../implementation_plan.md#disaster-recovery-tests), [Hub](00-NAVIGATION-HUB.md#task-routing), Befundindex `disaster_recovery_20261030`. Keine Originale überschreiben oder historische Restore-Befehle ungeprüft ausführen.
<!-- SHADOW-DR-SOURCE-SCOPE END -->

**Project SHADOW: Autonomes Sui Move Sicherheits- & Verifikationssystem**  
**Dokument-Version:** 1.0.0 (Master Release)  
**Datum:** 2026-10-30  
**Autoren:** Argon (Lead Architect & Chief Scientist) & Project SHADOW Swarm  
**Status:** **Aktiv & Kanonisch Validiert**  

---

## 1. Executive Summary & Topologie-Übersicht

Dieses Dokument bildet das verbindliche Betriebshandbuch für Desaster-Recovery, Multi-Tier-Datensicherung, BigQuery-Spiegelung und Live-Festplatten-Snapshots für das gesamte Project SHADOW Cluster. 

Das Cluster arbeitet in einer 5-Knoten-Hybridtopologie (Edge, On-Premises, Multi-Cloud):
```mermaid
graph TD
    subgraph Local_Edge ["Edge Supervisor (24/7)"]
        J[Jetson Orin Nano: 192.168.178.36] -->|NVMe Mirror| JB["/home/or/shadow1/readable_backup/"]
        J -->|BigQuery JSON Mirror| JQ["/home/or/shadow1/data/bigquery_mirror/"]
    end

    subgraph On_Prem ["Central Knowledge Plane"]
        U[Ubuntu PC: 192.168.178.41] -->|Neo4j 5.26 Master| N[("Graph DB: 1.629 Nodes / 16 Findings")]
        U -->|Reverse SSH Tunnel :7687| T1[Tunnel zu VM 1]
        U -->|Reverse SSH Tunnel :7687| T2[Tunnel zu VM 2]
    end

    subgraph GCP_Cloud ["GCP Europe-West3 (Cloud Compute)"]
        VM1[Spot VM 1: 35.242.243.240] -->|Heavy Fuzzing Port 9000| B[Belobog Native + 100GB SSD]
        VM2[Spot VM 2: 35.246.204.23] -->|Formal Verification| P[Move Prover / Z3 / cvc5 / Revela]
        GCS[Google Cloud Storage] -->|Master Bucket| BKT["gs://shadow-9cd16-asi-arch-artifacts/"]
        BQ[BigQuery Cyber Lake] -->|Tabelle| BQT["shadow_asi_arch.autonomous_bqai_discovery_findings"]
    end

    subgraph Control_Plane ["Local Orchestrator"]
        W[Windows Host: C:\Users\User\Desktop\Shadow1] -->|AST / Controller| U
        W -->|Sync & Mirror| J
        W -->|GCloud Storage / BQ API| GCP_Cloud
    end

    W -->|Live Disk Snapshot| SNAP["GCP Persistent Disk Snapshots (No Downtime)"]
```

---

## 2. Multi-Tier Backup & Redundanz-Architektur

Um 100%ige Datenverlust-Freiheit und unterbrechungsfreie Verfügbarkeit zu garantieren, sind die Systemkomponenten auf 4 physisch getrennten Ebenen gespiegelt:

| Tier | Speicherort / Ziel | Format & Inhalt | Update-Zyklus | RTO / RPO |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Cloud Bucket)** | `gs://shadow-9cd16-asi-arch-artifacts/backups/latest_full/` | Gzip-komprimiertes Komplett-Archiv (`.tar.gz`), Codebase, Rust Crates, Konfigurationen | Automatisch / Nach Befund | RTO: 3 Min, RPO: < 1 Std |
| **Tier 1b (Cloud Docs)** | `gs://shadow-9cd16-asi-arch-artifacts/docs/` | Sämtliche 21 Markdown-Masterdokumente als plain text / web-lesbare Objekte | Parallel zum Full-Backup | RTO: 0 Min (Sofort) |
| **Tier 2 (Cloud DB)** | BigQuery `shadow_asi_arch.autonomous_bqai_discovery_findings` | Vollständige Metadaten-Historie aller 16 verifizierten Befunde inkl. Amplification & Mandiant-Schweregrad | Live via API | RTO: 0 Min |
| **Tier 3 (Edge NVMe)** | Jetson Orin Nano `/home/or/shadow1/readable_backup/` | Vollständige Kopie aller Dokumente, `ALL_16_VERIFIED_FINDINGS.json`, Markdown-Katalog | Sofort via SFTP/SSH | RTO: 10 Sek (Lokales LAN) |
| **Tier 3b (Edge BQ Mirror)**| Jetson Orin Nano `/home/or/shadow1/data/bigquery_mirror/` | JSON-Spiegel der BigQuery-Befundtabelle (`verified_findings_bq_mirror.json`) | Parallel zu Tier 3 | RTO: 10 Sek |
| **Tier 4 (GCP Snapshots)**| GCP Compute Engine Persistent Disks | Block-Level Live-Snapshots von VM 1, VM 2 und 100 GB Data-SSD | On-Demand ohne VM-Neustart | RTO: 2 Min |

---

## 3. Live-Festplatten-Snapshots (Zero-Downtime)

Die Erstellung von Cloud-Festplattenkopien erfolgt über den GCP Hypervisor via Copy-on-Write (CoW). Die laufenden Fuzzing- und Verifikationsprozesse auf Spot VM 1 und Spot VM 2 werden **nicht unterbrochen, pausiert oder neu gestartet**.

### Verifizierte Live-Snapshots:
1. `snap-ssd-live-final-1`:
   - **Quell-Festplatte:** `europe-west3-a/disks/shadow-heavy-data-ssd` (100 GB pd-ssd)
   - **Inhalt:** Belobog Run-Daten, Swap-Partitionen, MoveVM Bytecode-Cache, Protokoll-Zustände.
   - **Status:** `READY` (Geprüft & Konsistent).
2. `snap-vm1-live-final-1`:
   - **Quell-Festplatte:** `europe-west3-a/disks/shadow-heavy-worker-spot` (30 GB Boot-Disk)
   - **Inhalt:** Belobog Native CLI (`/usr/local/bin/belobog-cli`), RPC Shim (Port 9000), Sui Fork Daemon, Swappiness 10 Tuning.
   - **Status:** `READY` (Geprüft & Konsistent).
3. `snap-vm2-live-final-1`:
   - **Quell-Festplatte:** `europe-west3-a/disks/shadow-prover-worker-spot` (35 GB Boot-Disk)
   - **Inhalt:** Move Prover (Sui 1.40.1), Boogieman, Z3 v4.12.2, CVC5 v1.1.2, Revela Decompiler, Rust Toolchain.
   - **Status:** `READY` (Geprüft & Konsistent).

### Wiederherstellungsbefehl (Disaster Recovery):
Falls eine Spot-Instanz preempted oder beschädigt wird:
```bash
# Wiederherstellung von VM 1 aus Snapshot
gcloud compute instances create shadow-heavy-worker-recovered \
    --project=shadow-9cd16 \
    --zone=europe-west3-a \
    --machine-type=c2-standard-8 \
    --source-snapshot=snap-vm1-live-final-1 \
    --disk=name=shadow-heavy-data-ssd,mode=rw

# Anbindung der Persistent Data SSD
gcloud compute instances attach-disk shadow-heavy-worker-recovered \
    --project=shadow-9cd16 \
    --zone=europe-west3-a \
    --disk=shadow-heavy-data-ssd
```

---

## 4. BigQuery-Schema & Synchronisations-Engine

Die BigQuery-Tabelle speichert die mathematischen und forensischen Metadaten jedes Befunds im autoritativen Cyber Lake Schema:

### Tabellen-Schema (`shadow-9cd16:shadow_asi_arch.autonomous_bqai_discovery_findings`):
```json
[
  {"name": "finding_id", "type": "STRING", "description": "Primärer Bezeichner z.B. JOB-TRUE-007-LST-CLAMPING-FREEZE"},
  {"name": "primary_protocol", "type": "STRING", "description": "Betroffenes Primärprotokoll (z.B. Aftermath, NAVI)"},
  {"name": "secondary_protocol", "type": "STRING", "description": "Sekundärprotokoll in Cross-Protocol PTBs (z.B. Cetus, Volo)"},
  {"name": "economic_feed_source", "type": "STRING", "description": "Modul oder Orakelquelle (z.B. custom_afsui_rule, apm_rule)"},
  {"name": "economic_feed_target", "type": "STRING", "description": "Verletzte Invariante oder Zielzustand (z.B. PROP-ECON-LST-01)"},
  {"name": "amplification_factor", "type": "FLOAT", "description": "Bounty / Confidence Score (0.00 bis 1.00)"},
  {"name": "propagation_weight", "type": "FLOAT", "description": "Extrahierbares TVL-Risiko in USD"},
  {"name": "actor_or_campaign", "type": "STRING", "description": "Kampagnen-Signatur (z.B. AUTONOMOUS_ASI_RESEARCH_2026)"},
  {"name": "attack_type", "type": "STRING", "description": "Klassifikation (z.B. ZERO_DAY_ECONOMIC_INVARIANT_VIOLATION)"},
  {"name": "mandiant_severity", "type": "STRING", "description": "Schweregrad: CRITICAL, HIGH, MEDIUM, LOW"},
  {"name": "autonomous_ai_threat_hypothesis", "type": "STRING", "description": "Formale mathematische und semantische Ursache"},
  {"name": "discovered_at", "type": "TIMESTAMP", "description": "UTC Zeitstempel der Entdeckung und Verifikation"}
]
```

---

## 5. Jetson Orin Nano Lokaler Notfall-Zugriff

Sollte die Cloud (GCS oder BigQuery) offline sein, enthält der Jetson Orin Nano (`192.168.178.36`) unter `/home/or/shadow1/readable_backup/` eine sofort lesbare Kopie des Gesamtsystems:

```bash
# Auf dem Jetson anmelden:
ssh or@192.168.178.36

# Verzeichnis prüfen:
cd /home/or/shadow1/readable_backup/
ls -lh

# Ausgabe:
# - README_BACKUP.txt               (Anleitung & Status)
# - ALL_16_VERIFIED_FINDINGS.json   (Vollständige JSON-Rohdaten der 16 Befunde)
# - Verified Findings Mirror (JSON / Neo4j Export)
# - 19_ZERO_DAY_FORMAL_SPECIFICATIONS_AND_FALSIFICATION_PROOFS.md
# - 18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md
# - 17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md
# - ... (alle 21 Masterdokumente)

# BigQuery lokalen Spiegel prüfen:
cat /home/or/shadow1/data/bigquery_mirror/verified_findings_bq_mirror.json | jq .
```

---

## 6. Automatischer Resync-Befehl

Zur manuellen oder skriptgesteuerten Ausführung des vollständigen Resyncs und Backups dient der optimierte Befehl:
```powershell
.\.venv\Scripts\python.exe scripts/full_system_backup_and_resync.py
```
Dieser führt in einer einzigen atomaren Pipeline aus:
1. Extraktion aller 16 Befunde aus Neo4j Master (`192.168.178.41:7687`).
2. Generierung der Markdown-Kataloge und JSON-Datensätze.
3. Direkt-Upload in Google BigQuery `shadow_asi_arch.autonomous_bqai_discovery_findings`.
4. SFTP-Spiegelung aller Dokumente und des BQ-Mirrors auf Jetson Orin Nano (`192.168.178.36`).
5. Komprimierung des 33 MB Gesamtsystems und Übertragung via `gcloud storage` nach `gs://shadow-9cd16-asi-arch-artifacts/backups/latest_full/`.
6. Live-Sync sämtlicher Markdown-Dokumente nach `gs://shadow-9cd16-asi-arch-artifacts/docs/`.

