# Project SHADOW – Gold-Daten-Recovery, Migration und Ein-VM-Abnahmeplan

**Stand:** 2026-11-03  
**Modus:** Planung und Read-only-Inventur; keine VM-, Disk-, Datenbank- oder Bucket-Mutation  
**Recovery-Grundsatz:** Die Baseline vom 30./31.10. wird zuerst isoliert rekonstruiert. Änderungen vom 31.10./01.11. werden erst danach einzeln übernommen und nach jeder Stufe neu abgenommen.

## 1. Nicht verhandelbarer Schutzvertrag

Für alle historischen und aktuellen Daten gilt eine **beidseitige Überschreibsperre**:

1. **Alt darf Neu nicht überschreiben.** Historische Snapshots, Dumps und Datenbanken werden niemals direkt auf aktuelle Stores kopiert.
2. **Neu darf Alt nicht überschreiben.** Aktuelle Controller, Sync-Jobs, Frameworks und Datenbanken erhalten niemals Schreibzugriff auf historische Goldquellen.
3. **Goldquellen werden nicht als Arbeitsvolumen gemountet.** Eine Rekonstruktion liest nur aus einem Snapshot-Klon oder einer exportierten, gehashten Kopie.
4. **Keine bidirektionale Synchronisation.** Recovery arbeitet ausschließlich `Goldquelle -> read-only staging -> neuer Arbeitsstore`.
5. **Jeder Import bekommt einen neuen Namespace.** Keine Wiederverwendung kanonischer Dataset-, Neo4j-Datenbank-, Kùzu-, SQLite-, Bucket- oder Disknamen.
6. **Kein Whole-tree-Restore.** Code, Daten, Runtime-Telemetrie und generierte Reports werden getrennt bewertet.
7. **Rollback bedeutet Wegwerfen des Staging-Ziels, nicht Zurückschreiben in die Quelle.**

### 1.1 Pflichtattribute jedes Goldobjekts

Vor Nutzung muss für jedes Objekt erfasst sein:

- Quellkonto und Projekt,
- Host/Region/Zone,
- unveränderliche Objekt-ID oder Snapshot-Generation,
- logische Rolle,
- Größe und Zeitstempel,
- SHA-256 bei dateibasierten Objekten,
- Schema plus Zeilen-/Knoten-/Kantenzahl bei Datenbanken,
- Checkpoint-/Package-/Objektprovenienz bei Fork-Caches,
- Schreibschutzstatus,
- Staging-Ziel und Importlauf-ID.

Fehlt eines dieser Merkmale, bleibt das Objekt `QUARANTINED_READ_ONLY`.

## 2. Evidenzrang und aktuelles Goldinventar

Bewertung:

- **CONFIRMED-LIVE:** aktuelle read-only Metadatenabfrage erfolgreich.
- **CONFIRMED-BACKUP:** Hash, Dump oder Snapshot vorhanden, aber Quelle nicht aktuell zugreifbar.
- **DOCUMENTED:** Primärdokument/Skript vorhanden; Livezustand noch nicht unabhängig geprüft.
- **BLOCKED:** Zugriff oder Provenienz fehlt.

| Goldbestand | Rang | Aktuell belegter Zustand | Schutzentscheidung |
|---|---|---|---|
| BigQuery `shadow-9cd16.shadow_asi_arch` | **CONFIRMED-LIVE** | Dataset und umfangreiche Tabellenstruktur live sichtbar. `function_defect_eval_space=373740`, `combinatorics_4060_full_space=4060`, `combinatorics_485_multi_defect_catalog=485`, `dual_graph_nodes=4749`, `dual_graph_edges=5009`, `verified_bounties=63`, `verified_invariants=38`, `canonical_prover_results=600`, `ray_prover_results=4344`, `autonomous_bqai_discovery_findings=405312`. | Nur Metadaten-/SELECT-Zugriff. Später Snapshot/Export in neues Recovery-Dataset; niemals Tabellen ersetzen oder truncate/merge gegen Gold. |
| BigQuery `shadow-9cd16.sui_security_graph` | **CONFIRMED-LIVE** | Separater Namespace: `graph_nodes=4712`, `graph_edges=4992`. | Nicht mit `shadow_asi_arch` verschmelzen. Eigene Export-/Importlinie. |
| Historischer Namespace `shadow-511912.shadow_asi_arch` | **BLOCKED/UNRESOLVED** | In Rohspuren und Sync-Berichten referenziert; unter aktuell sichtbarem Projektzugriff nicht aufgelistet. | Als getrennte Provenienz behandeln. Keine String-Ersetzung auf `shadow-9cd16`; Eigentum/Zugriff separat klären. |
| Lokales Graphnosis | **CONFIRMED-LIVE-FILE** | `data/memory/graphnosis.gai`, 146938 B, SHA-256 `D69DF67D312F794175021799D492159A19F43905768B446496622601F57B9D15`; bitidentisch zur 30.10.-Referenz. | `keep-current`; nur gehashte Kopie öffnen. Kein Format-Upgrade am Original. |
| Lokales Kùzu CPG | **CONFIRMED-LIVE-FILE** | `data/memory/kuzu_cpg.db`, 15167488 B, SHA-256 `533F0824D1EA1800A147C0D2730B577243FAE7322CB308BFFCA77A7DB64A4260`. | Aktuellen Store behalten; historische Stores separat öffnen und IDs/Counts vergleichen. |
| Lokale Trajectories | **CONFIRMED-LIVE-FILE** | `data/memory/trajectories.sqlite`, 20480 B, SHA-256 `2854FBEA7883098E0CD3BC39A7F3706262856326FBC754F0E650C887E798C289`. | Wegen historisch gleicher Größe, aber Inhaltsdrift nur schlüsselbasiert mergen. |
| Lokales ASI-Memory | **CONFIRMED-LIVE/LOCKED** | `data/memory/asi_arch_memory.db`, 1105920 B, aktiv von einem Prozess geöffnet; Direkt-Hash deshalb bewusst nicht erzwungen. | Database-native read-only Snapshot/SQLite backup API verwenden; niemals Datei im laufenden Zustand kopieren oder ersetzen. |
| Ubuntu-PC Neo4j | **CONFIRMED-BACKUP; LIVE BLOCKED** | Historischer Master `bolt://192.168.178.41:7687`; aktueller TCP-Test fehlgeschlagen. Dump vom 01.11.: 1876 Knoten, 456 Kanten, 19 Labels, 23 Relationship-Typen; JSON-Dumps im v2-Backup vorhanden. | Keine Start-/Repair-Aktion. Zuerst PC-Laufwerk und Neo4j-Datenverzeichnis offline/read-only inventarisieren. Dump nur in neue Neo4j-Staging-Datenbank importieren. |
| Jetson Orin Nano | **NETWORK CONFIRMED; AUTH BLOCKED** | `192.168.178.36:22` erreichbar; SSH-Schlüssel/Anmeldung für `or` nicht verfügbar. Primärdokumente nennen `/home/or/shadow1`, `readable_backup`, `data/bigquery_mirror`, Kùzu, `latest_verified_bounties.json` und `sync_delta_log.jsonl`. | Keine Passwortversuche, kein Sync. Nach autorisiertem Zugang ausschließlich read-only Inventur mit `stat`, `du`, Hashes und DB-Counts. |
| v2 Ubuntu-PC-/Jetson-Sicherung | **CONFIRMED-BACKUP** | Neo4j `neo4j_nodes_dump.json` 1313988 B, `neo4j_edges_dump.json` 83460 B, Summary 1224 B; Jetson-Abfrageskripte; lokale Kùzu-/Graphnosis-/ASI-Dateien und Sync-Ledger vorhanden. | Unveränderliches Recovery-Artefakt. Nur in separatem Staging entpacken. |
| Belobog Hyperdisk `shadow-data` | **CONFIRMED-LIVE-METADATA** | Projekt `project-c3b3d2b0-8271-4b4d-839`, Zone `us-central1-c`, 100 GB `hyperdisk-balanced`, `READ_WRITE_SINGLE`, an `instance-20261031-113732` gebunden, Status `READY`; 3600 IOPS, 290 MB/s. | Nicht detach/resize/mounten. Snapshot-Klon als Quelle für Recovery-VM verwenden. |
| Snapshot `if6292o28zgf` | **CONFIRMED-LIVE** | 100-GB-Snapshot von `shadow-data`, erstellt 03.11., Status `READY`, gespeicherte Bytes 10281337280. | Primärer Clone-Anker für den späteren isolierten Fork-/Belobog-Staging-Datenträger; Originaldisk bleibt unberührt. |
| Historische Worker-Disks/Snapshots `shadow-9cd16` | **CONFIRMED-LIVE** | 30.10.-Snapshots `snap-shadow-heavy-ssd-20261030`, `snap-vm1-spot-20261030`, `snap-vm2-spot-20261030`, außerdem Live-Final- und 03.11.-Snapshots vorhanden. | Je Snapshot neue Clone-Disk mit Provenienzlabel; niemals bestehende Worker-Disk als Recovery-Ziel verwenden. |

## 3. Aufklärung des „373000-Raums“

Die Evidenz trennt zwei verschiedene Größen:

1. **Funktions-/Defektraum:** `12.458 Funktionen × 30 Defektklassen = 373.740` Vektoren.  
   - live bestätigt in `shadow-9cd16.shadow_asi_arch.function_defect_eval_space` mit **373740 Zeilen** und **84306940 Bytes**,
   - lokal zusätzlich als `data/corpus/function_defect_eval_space_373740.jsonl.gz`, historisch und aktuell bitidentisch, SHA-256 `74A5AF2915382A84929918729B914031DA23D045C86E8FE28ADAC5C3730F4759`.
2. **Fork-Checkpoint:** `339738000` für den Belobog/PARALLAX/sui-fork-Zustand auf `/mnt/disks/shadow-data`.

Daher gilt: **373.740-Raum und Checkpoint 339738000 dürfen weder semantisch noch in Caches/Namespaces vermischt werden.** Die Suche ergab keinen belastbaren eigenständigen kanonischen Wert `373000`; die Erinnerung passt am stärksten zum 373.740-Evaluationsraum.

## 4. Recovery-Zielstruktur

Alle Namen sind Vorschläge und dürfen erst nach expliziter Freigabe angelegt werden.

### 4.1 Unveränderliche Quellzone

- `gold-bq-shadow-asi-arch-<timestamp>`: exportierter BigQuery-Stand, nur Retention/Lock, kein Arbeitsdataset.
- `gold-neo4j-ubuntu-<timestamp>`: nativer Dump plus JSON-Export, Hashmanifest.
- `gold-jetson-nvme-<timestamp>`: Datei-/DB-Manifest und autorisierte read-only Kopien.
- `gold-shadow-data-if6292o28zgf`: Disk aus Snapshot, niemals RW an Framework-VM hängen.
- `gold-local-stores-<timestamp>`: DB-native Snapshots von SQLite/Kùzu/Graphnosis.

### 4.2 Staging-Zone

- BigQuery: `shadow_asi_arch_recovery_<run_id>` und `sui_security_graph_recovery_<run_id>`.
- Neo4j: neue Datenbank `shadow_recovery_<run_id>`; kein Import in `neo4j`/historische Master-DB.
- Lokale Graphen: `staging/<run_id>/graphnosis`, `kuzu`, `sqlite`.
- Disks: `shadow-gold-ro-<run_id>` und getrennte beschreibbare Overlay-/Arbeitsdisk `shadow-work-<run_id>`.
- Controller: separater Git-Worktree/Branch; kein Hard-Reset des aktuellen Baums.

### 4.3 Schreibfluss

```text
Goldquelle (unverändert)
    -> verifizierte read-only Kopie / Snapshot-Klon
        -> Schema-/Hash-/Count-Prüfung
            -> neuer Staging-Namespace
                -> deduplizierter Import mit Provenienz-ID
                    -> Abnahme
                        -> neuer Arbeitsnamespace
```

Es gibt keinen Rückpfeil.

## 5. Phasenplan für die isolierte Ein-VM-Testumgebung

### Phase 0 – Inventur und Freeze

Abnahmekriterien:

- alle Goldquellen im Manifest,
- Hash/ID/Counts erfasst,
- Jetson und Ubuntu-PC entweder inventarisiert oder explizit als Blocker markiert,
- Snapshot-/BigQuery-/Neo4j-/lokale Provenienz getrennt,
- keine Quelle besitzt einen Schreibpfad aus der geplanten VM.

### Phase 1 – 30./31.10.-Baseline

Nur folgende Basis aktivieren:

- saubere Oktober-Gitlinie als Vergleichs-/Buildbasis,
- historischer Rust-Controller und Speicherrouter,
- Kùzu/Graphnosis/SQLite aus gehashten Kopien,
- BigQuery und Neo4j zunächst ausschließlich read-only,
- Belobog/PARALLAX gegen einen Snapshot-Klon des Checkpoint-Zustands,
- kein Movy-, Prover-, VM3- oder Auto-Sync-Daemon.

Abnahmekriterien:

- Builds und lokale Tests grün,
- Controller kann Stores lesen, schreibt aber nur in neue Staging-Namespaces,
- keine Cloud- oder Graph-Goldquelle verändert,
- Checkpoint-/Cache-Provenienz stimmt; `onchain` und `source` haben getrennte Caches,
- Prozess-, CPU-/RAM-, Disk- und Zyklustelemetrie wird frisch erfasst.

### Phase 2 – Defensiver Runtime-Audit

- Belobog Source und On-chain getrennt starten.
- Zwei aufeinanderfolgende Messpunkte müssen steigende `cycle`, Queue- und Output-Zähler zeigen.
- Sui-fork bleibt loopbackgebunden; Ausführungsaufrufe dürfen nie an öffentliche RPCs weitergeleitet werden.
- Kein Resultat wird als Produktion markiert, solange Provenienz- und Anti-Mock-Gates fehlen.

### Phase 3 – Neuerungen einzeln übernehmen

Reihenfolge:

1. aktueller Cache-/Launcher-Fix mit getrennten MDBX-Verzeichnissen,
2. Asymptotic Move Prover,
3. Z3/cvc5 Closed Loop mit `QF_BV` 256 und Mutationsprüfung,
4. Movy nach Behebung und Mehrzyklus-Nachweis,
5. CVLM mit eigenem Exit-/Regeloutput,
6. Revela/MoveScanner mit realer Modulstichprobe,
7. vollständiger PARALLAX-`E_anom`-Rohbeweis,
8. erst zuletzt BigQuery-/Neo4j-/Kùzu-Staging-Synchronisation.

Nach jedem Schritt: Snapshot des Arbeitsziels, Count-/Hash-Diff, Regressionstest, Freigabe oder vollständiges Verwerfen des Staging-Ziels.

### Phase 4 – Produktionsfreigabe

Erst zulässig, wenn alle neun Live-Proof-Gates aus `docs/58_BACKUP_TIME_SERIES_RECOVERY_EVIDENCE_MATRIX.md` erfüllt sind und zusätzlich:

- keine Goldquelle seit Phase 0 verändert wurde,
- alle importierten Zeilen/Knoten eine `source_snapshot_id` und `recovery_run_id` besitzen,
- Counts, Finding-IDs und Mock-/Produktionsklassifikation zwischen BigQuery, Neo4j, Kùzu und SQLite konsistent sind,
- kein unbegrenzter Restart-/Retry-Loop aktiv ist,
- Budget-/Quota-Grenzen und Circuit Breaker getestet sind.

## 6. VM- und Diskentscheidung

### 6.1 Sicherheitsentscheidung jetzt

**Jetzt keine VM anlegen.** Gründe:

- Zielkonto/-projekt für die neue Umgebung ist noch nicht explizit bestätigt.
- In den geprüften Projekten ist `PREEMPTIBLE_CPUS=0`; eine Spot-Planung ist daher aktuell nicht ausführbar.
- Der Jetson-Inhalt ist mangels Anmeldung nicht vollständig inventarisiert.
- Der Ubuntu-PC-Neo4j-Master ist live nicht erreichbar.
- Eine VM vor Abschluss des Goldmanifests würde einen neuen Schreibakteur schaffen, bevor alle Quellen geschützt sind.

### 6.2 Empfohlenes Zielprofil nach Freigabe

- **Primärprofil:** 16 vCPU, 128 GB RAM, Standard-VM, weil das 7-Framework-Mesh plus 16-GB-Solverarena, 16-GB-Forkcache und OS-/DB-Reserve mit 12 vCPU/64 GB zu eng ist.
- **Kostenreduziertes Integrationsprofil:** 12 vCPU, 64 GB RAM, Standard-VM, nur für Phase 1/2 mit begrenzter Parallelität; nicht als Vollmesh-Kapazität ausgeben.
- **12 vCPU/128 GB:** nur nach exakter Prüfung des verfügbaren Machine-Type-/Extended-Memory-Formats und der Quote; nicht blind annehmen.
- **Spot:** erst nach bewilligter Preemptible-/Spot-CPU-Quote. Bootdisk und Arbeitsdisk müssen persistent sein; Gold bleibt auf separatem Snapshot-Klon.
- **Disklayout:** kleine persistente Bootdisk; persistente Hyperdisk für Arbeitsdaten; separater Gold-Snapshot-Klon read-only; regelmäßige Snapshots der Arbeitsdisk. Keine Framework-Logs/Queues ausschließlich auf ephemerem Local SSD.

## 7. Restore-/Importverbote

Bis zur expliziten Freigabe verboten:

- `bq cp`, `CREATE OR REPLACE`, `TRUNCATE`, `MERGE` oder Streaming in Gold-Datasets,
- Neo4j-Import in die historische Master-DB,
- direkte Dateikopie über aktive SQLite-/Kùzu-Datenbanken,
- RW-Mount der Golddisk an Controller oder Frameworks,
- Detach/Resize/Format von `shadow-data`, `shadow-heavy-data-ssd` oder bestehenden Bootdisks,
- Wiederverwendung historischer Cacheverzeichnisse für einen anderen Checkpoint oder Modus,
- Jetson-/PC-Resync vor Inventur und Hashmanifest,
- Aktivierung historischer `Restart=always`-Units ohne StartLimit, Backoff, Jitter und Circuit Breaker.

## 8. Noch offene Blocker

1. Autorisierter read-only SSH-Zugang zum Jetson oder vom Eigentümer erzeugtes Dateimanifest.
2. Ubuntu-PC online bringen oder dessen Neo4j-Datenverzeichnis/Dump read-only bereitstellen.
3. Historischen Namespace `shadow-511912` als Projekt, Alias oder veraltete Referenz auflösen.
4. Database-native Sicherung der aktuell geöffneten `asi_arch_memory.db` erzeugen.
5. Zielprojekt/Konto, Region, Kostenlimit und Standard-vs.-Spot explizit festlegen.
6. Vor VM-Anlage genaue Machine-Type-Verfügbarkeit, RAM-Regeln, CPU-/Diskquoten und Monatskosten live prüfen.

## 9. Freigabepunkte

Es sind drei getrennte Freigaben erforderlich:

- **Freigabe A:** nur weitere read-only Inventur auf Jetson/Ubuntu-PC/Cloud.
- **Freigabe B:** Anlage neuer Gold-Exports, Snapshot-Klone und Staging-Namespaces; keine Framework-Ausführung.
- **Freigabe C:** Anlage und Start der Ein-VM-Testumgebung mit konkretem Projekt, Typ, Region, Diskgröße und Kostenobergrenze.

Ohne Freigabe B/C bleibt dieser Plan read-only. Das ist beabsichtigt.