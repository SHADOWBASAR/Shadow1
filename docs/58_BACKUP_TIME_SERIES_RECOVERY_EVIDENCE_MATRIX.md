# Project SHADOW – Backup-Zeitreihe und selektive Recovery-Evidenzmatrix

**Audit-Datum:** 2026-11-03  
**Modus:** Read-only Forensik; keine Wiederherstellung, kein Reset, keine VM-Änderung  
**Untersuchte Zeitpunkte:** 30.10.2026, 01.11.2026 (zwei Backups), aktueller Arbeitsbaum

## 1. Ergebnis in einem Satz

Es gibt **keinen einzelnen Snapshot, der beweist, dass alle sieben Frameworks gleichzeitig und fehlerfrei liefen**. Die belastbarste Recovery-Basis ist daher eine **selektive Kombination**:

1. **Git-/Code-Grundlinie:** `Shadow1_FULL_BACKUP_20261030_PRE_REVERT`, Commit `cd0094a3dddc50f8eae4feaede7c92f39c69ffbc`, sauberer Worktree.
2. **Produktiver Daten- und Clusterzustand:** `backup_20261101_v2_full_cluster_vms_seeds_and_findings` vom `2026-11-01T20:57:42.961477+00:00`.
3. **Nachweislich nötige Reparaturen:** aktuelle Korrekturen in `continuous_worker2_prover_movy_daemon.py`, `launch_high_capacity_cluster.sh` und dem Closed-Loop-Bridge-Skript; diese dürfen nicht durch die defekten 01.11.-Fassungen überschrieben werden.

Ein pauschaler Reset auf irgendeinen dieser Stände ist nicht gerechtfertigt.

## 2. Snapshot-Matrix

| Snapshot | Zeit / Git | Stärken | Grenzen | Recovery-Rolle |
|---|---|---|---|---|
| `Shadow1_FULL_BACKUP_20261030_PRE_REVERT` | Commit `cd0094a3...`, `2026-10-30 23:38:56 +0100`; Worktree `0` Änderungen | Saubere, reproduzierbare Git-Basis; direkte BigQuery- und Graph-Skripte bereits vorhanden | Ältere Topologie; mehrere spätere Cluster-Launcher fehlen; `docs/20` nur 53.505 Bytes | **Code-/Git-Referenz**, nicht Komplettrestore |
| `backup_20261101_pre_erweiterte_spezi` | Manifest `2026-11-01T17:39:32.672616+00:00`; kein `.git` | Erweitertes `docs/20`, VM-Dateien und `WORKTREE_INDEX` | Kein vollständiger Cluster-Vault; wichtige Launcher fehlen im lokalen Teil | Zwischenstand / Dokumentvergleich |
| `backup_20261101_v2_full_cluster_vms_seeds_and_findings` | Manifest `2026-11-01T20:57:42.961477+00:00`; kein `.git` | Voller Worker-1/2/VM3-Vault, Telemetrie, Logs, Graph-Dumps, SQLite/Kùzu, Startskripte | Worker-2-Movy-Daemon war instabil; On-chain-Belobog bei `cycle: 0`; Manifest-Selbsteinträge nicht selbstkonsistent | **Primäre Daten-/Cluster-Recovery-Basis** |
| Aktuell | Commit `36af1197...`, ca. `918` Status-Einträge | Enthält nachweisliche Reparaturen und zusätzliche Schutzlogik | Stark proliferierter, unsauberer Worktree; nicht als Gesamtzustand freigeben | Nur geprüfte Fixes selektiv übernehmen |

### Git-Divergenz

- Oktober-Backup: `cd0094a3dddc50f8eae4feaede7c92f39c69ffbc`, Parent `c7ea30a4a93828b2fc8609fcb473aec48cefdc5b`.
- Aktuell: `36af1197071975b421945034626f4d44efff29f9`, Parent `e2b445ea646decef554f69a5409a442f84e5b778`.
- Gemeinsame Basis: `a1a0df417b7eedc99553ff2125047e83d785d071`.
- Der Oktober-Commit ist kein direkter Vorfahr des aktuellen `main`. Ein Hard-Reset würde eine divergente Entwicklungslinie vernichten.
- Beide November-Backups enthalten keine Git-Metadaten und können deshalb nicht als Commit-basierter Restore benutzt werden.

## 3. Kanonische Dokumente und Worktree-Index

### `WORKTREE_INDEX.json`

| Snapshot | Bytes | SHA-256 |
|---|---:|---|
| 30.10. | 40.439 | `8CBB1DA232B2798D0A560BC1F9DE3F8C201AD46BCDDE83282351263D37476E08` |
| 01.11. pre-erweiterte-spez. | 44.458 | `6DB8B8DD346CBD613DCA0D1642547B129FB382E0EEEDB3D8EB4B2D703810CC45` |
| 01.11. v2 canonical_docs | 44.458 | `6DB8B8DD346CBD613DCA0D1642547B129FB382E0EEEDB3D8EB4B2D703810CC45` |
| Aktuell | 44.458 | `6DB8B8DD346CBD613DCA0D1642547B129FB382E0EEEDB3D8EB4B2D703810CC45` |

Damit ist der Worktree-Index vom 01.11. bereits identisch mit dem aktuellen Index. Eine Rückkopie bringt keinen Vorteil.

### `docs/20`

| Snapshot | Bytes | SHA-256 |
|---|---:|---|
| 30.10. | 53.505 | `2C9256ED84E256DF1A569BEC1D9D359865DB99B1CA34B190D830ABF66FB27BA2` |
| 01.11. pre-erweiterte-spez. | 176.706 | `1CE5F9C33A74642B531AF6C0A7086913DED1FAF8BFAE067E3D4EA22094C4DD79` |
| 01.11. v2 | 201.582 | `80BF51B6618FF39CCAC1EE63DA9DD6A59E115F19D94E4C3A0AAFB7F1BAA6C6B6` |
| Aktuell | 347.150 | `B72B00EBDF74356181D80DA5DBAD9470BFDB6F569190F04C2FF62EB8312F0B02` |

`docs/20` ist eine wertvolle Chronologie, aber kein alleiniger Betriebsbeweis. Aussagen daraus wurden nur dann als aktiv gewertet, wenn zusätzliche Telemetrie, Logs, Solver-Ausgaben oder Datenbankzustände existieren.

### `docs/31`

`docs/31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md` ist im Oktober-Backup, im v2-Backup und aktuell bitidentisch:

- 69.870 Bytes
- SHA-256 `8B566D6B18649CDFC4FBB3DE5861196E46029D22DE532B5A87EDCE42E08B6D9A`

Es muss nicht wiederhergestellt werden.

## 4. Welche Frameworks waren wirklich aktiv?

Bewertungsskala:

- **Stark belegt:** Rohtelemetrie/Logs mit fortschreitenden Zählern und realen Tool-Ausgaben.
- **Teilweise belegt:** reale Ausführung vorhanden, aber instabil, kurz oder nicht end-to-end.
- **Nur Artefakt/Claim:** Skript, Spec oder Dokument vorhanden, aber keine eigenständige erfolgreiche Runtime-Evidenz.

| Framework | Evidenz am 01.11. | Urteil |
|---|---|---|
| **1. Belobog** | Worker-1-Telemetrie `2026-11-01T18:04:10Z`: 3.163.864 Seeds, 95.049 Pfade, 4.821 invertierte Branches. Source-Läufe bei `cycle 1810/594/668`, je 7 Crashes; `is_calibration_mock=false`. | **Stark belegt** für Source-Invariant-Fuzzing. On-chain-Lauf dagegen `cycle: 0`, nur 6 Seeds; nicht als produktiv zählen. |
| **2. Movy** | Worker-2-Telemetrie meldet 2 Zyklen und 2 Repo-Exports, aber `nodes_extracted: 0`. Der eingefrorene Daemon-Log enthält **61 Tracebacks** und **61 `UnboundLocalError`** wegen nicht initialisiertem `output`; Log endet mit diesem Fehler. | **Teilweise/instabil**, nicht voll funktionsfähig. |
| **3. Asymptotic Sui Move Prover** | Realer `sui-prover`-Log bis `2026-11-01T20:49:29Z`; Boogie startet Z3 für konkrete `.bpl`-VCs. Telemetrie: 2 Prover-Runs, 10 UNSAT-Sicherheitsbeweise, 2 SAT-Gegenbeispiele. | **Stark belegt**. |
| **4. Certora/CVLM** | CVLM-Move-Specs wurden erzeugt und archiviert; Phase-2-Report enthält CVLM-Pfade/Snippets. Die eingefrorenen Runtime-Logs zeigen jedoch keinen separaten CVLM/Certora-Prozess oder dessen Exitstatus. | **Implementiert/gespeichert, aber Runtime nur teilweise belegt**. |
| **5. Z3/cvc5** | Worker-2-Telemetrie: 6 Races, 100 % Konsens, 4 SAT und 2 UNSAT; konkrete Laufzeiten und Modelle. Phase-2-Report: 4 reale Traces, je SAT/UNSAT/Mutantenprüfung, 4 SAT-Seeds zurück zu Worker 1 injiziert, `mutants_survived=0`. | **Stark belegt**, inklusive Closed Loop. |
| **6. Revela/MoveScanner** | VM3-Heartbeat `2026-11-01T20:49:40Z`: Iteration 1.871, 1.529 Module gescannt, 1.319 dekompiliert, 272 AST-Diffs, 145 Anomalien. Phase-3-Bericht: 1.275 Module, 3.408 produktive Template-Treffer nach Anti-FP-Filter; 281.031 Diff-Dateien auf Disk. | **Stark belegt** als VM3-Pipeline. Einzelne Treffer bleiben Kandidaten, nicht automatisch bestätigte Zero-Days. |
| **7. PARALLAX/sui-fork** | `sui-fork`-Service, Checkpoint `339738000`, Fork-Daten und Cache sind gesichert. `docs/20` und Phase-3-Artefakte behaupten Replays. Es fehlt im Vault jedoch ein eigenständiger PARALLAX-Rohlog mit gemessenem `E_anom` für alle Claims. | **sui-fork stark belegt; PARALLAX-Replay nur teilweise belegt**. |

## 5. Letztes belegtes Funktionsfenster

### Breites Mesh-Fenster: 01.11.2026, 03:35–03:38 UTC

`feedback_daemon_milestones.json` zeigt bei Zyklen 10, 25 und 50 erfolgreiche Antworten von:

- Worker 1 Fuzzing/RPC,
- Worker 2 Prover/Z3,
- VM3 Diffing,
- Ubuntu-PC Neo4j,
- Jetson Supervisor,
- BigQuery Streaming.

Bei Zyklus 50 waren 14 Ziele aktiv; Worker 1 meldete `BATCH_OK`, Worker 2 `PROVER_OK:SPECS:14`, VM3 steigende Diff-Zahlen und BigQuery `Streamed: 14 rows | Errors: None`.

**Grenze:** Das sind Integrations-/Heartbeat-Proben, kein Beweis für alle sieben Frameworks in voller Tiefe.

### Tiefstes produktives Datenfenster: 01.11.2026, 17:59–20:49 UTC

- VM3 Phase-3-Bericht: `17:59:48Z`.
- Worker-1-Telemetrie: `18:04:10Z`.
- Worker-2 Closed Loop: `18:51:51Z`.
- All-Stores-Sync: `18:56:57Z`.
- Worker-2 Prover/Solver-Telemetrie: `20:48:17Z`.
- Neo4j-Dump: `20:49:02Z`.
- VM3-Heartbeat: `20:49:40Z`.

Dieses Zeitfenster belegt die größte Menge echter Arbeit und Datenpersistenz. Es war aber **nicht vollständig fehlerfrei**, weil der Movy-Daemon wiederholt abstürzte und der On-chain-Belobog-Lauf nicht fortschritt.

## 6. Datenbanken und Verbindungen

| Store / Verbindung | Eingefrorene Evidenz | Urteil |
|---|---|---|
| **BigQuery** | `all_stores_findings_sync_report.json`: `shadow-511912.shadow_asi_arch.verified_findings_v4`, 90 Zeilen, davon 87 Produktion; Status `SYNCHRONIZED`. `multi_graph_sync_ledger.json`: 21 Bounties, 12 CPG-Knoten, 9 Kanten, 4 Taint-Flows, 485 View-Zeilen. Feedback-Daemon streamte ohne Fehler. | Real genutzt. Projekt-IDs sind zwischen Artefakten inkonsistent (`shadow-511912` vs. `shadow-9cd16`); vor Restore per Live-Query klären. |
| **Neo4j** | Dump von `bolt://192.168.178.41:7687`: 1.876 Knoten, 456 Kanten; 19 Labels und 23 Relationship-Typen. | Real genutzt und exportiert. |
| **Kùzu** | `kuzu_db` 38.219.776 Bytes; `kuzu_cpg.db` 15.167.488 Bytes; Sync-Ledger enthält CPG-/Taint-/Bounty-Zähler. | Real persistiert. |
| **SQLite ASI Memory** | `asi_arch_memory.db`: 183 Graph-Knoten, 98 Kanten, 68 Domain Patterns, 485 Kombinationen, 16 Kalibrierungspaare. | Real persistiert. |
| **Sophia / Cognee** | `sophia_anti_loop.db`: 3 Episoden; `cognee_feedback.json` und `cognee_memory.json`; Sync-Ledger meldet Cognee synchronisiert. | Aktiv als lokales Gedächtnis, aber deutlich kleiner als Hauptgraphen. |
| **Trajectories SQLite** | 8 Finding Records, 4 Trajectories. | Real persistiert. |
| **Movy SQLite** | Pfad und Export-Logik vorhanden; Telemetrie meldet 2 Exporte, aber 0 extrahierte Knoten und der Daemon crashte. | Nicht als intakter produktiver Store bewerten. |
| **LMDB / RPC Cache** | Worker-1-Vault enthält `belobog_cache.lmdb.tar.gz` und `sui_rpc_cache.json` (ca. 6,5 MB). | Gesichert; aktuelle Launcher-Restore-Logik beibehalten. |

### 6.1 Rekonstruierte BigQuery-Struktur aus der Antigravity-Rohspur

Die Rohspur `.gemini/antigravity/brain/e102d404-72f9-4510-9596-615cab2dfa6d/.system_generated/steps/10778/output.txt` listet den damaligen Lakehouse-Zustand tabellenweise. Besonders belastbare Anker sind:

- `function_defect_eval_space`: **373.740** Zeilen
- `combinatorics_4060_full_space`: **4.060** Zeilen
- `combinatorics_485_multi_defect_catalog`: **485** Zeilen
- `dual_graph_nodes`: **4.749** Zeilen
- `dual_graph_edges`: **5.009** Zeilen
- `full_sui_move_security_corpus`: **5.004** Zeilen
- `gcp_platform_and_asset_inventory`: **276** Zeilen
- `live_sui_mainnet_normalized_modules`: **108** Zeilen
- `verified_bounties`: **63** Zeilen
- `verified_invariants`: **32** Zeilen
- `autonomous_bqai_discovery_findings`: **34.494** Zeilen

Die Rohspur `steps/14091/output.txt` rekonstruiert außerdem die beiden wichtigen Schemas:

- `verified_invariants`: 20 Felder von `job_id`/`property_id` über Tool-, Solver- und Versionsprovenienz bis `counterexample_witness`, `dual_tool_confirmation`, `verified_at` und `raw_payload`.
- `autonomous_bqai_discovery_findings`: 12 Felder für Protokollpaar, ökonomische Quelle/Ziel, Verstärkung, Propagationsgewicht, Akteur/Kampagne, Angriffstyp, Mandiant-Schweregrad, Hypothese und Zeitstempel.

Dies war keine reine Dokumentstruktur: `scripts/sync_bigquery_to_neo4j_and_local_stores.py` baut einen echten `bigquery.Client`, führt `client.query(...).result()` aus und liest die kanonischen Node-/Edge-/Execution-Tabellen. `scripts/materialize_full_combinatorics_and_dual_graph_bq.py` liest Tabellen, schreibt mit `insert_rows_json` und verifiziert die materialisierten Modelle. `rust_controller/src/cloud_sync.rs` implementiert zusätzlich den authentifizierten BigQuery-REST-Pfad `tabledata.insertAll` mit Fallback.

Es existieren jedoch **zwei BigQuery-Namensräume**, die nicht vermischt werden dürfen:

1. `shadow_asi_arch`: analytisches Lakehouse, 4-Map-/Dual-Graph, Solver- und Finding-Tabellen; Artefakte referenzieren sowohl `shadow-9cd16` als auch `shadow-511912`.
2. `shadow-9cd16.sui_security_graph`: kleine Property-Graph-Projektion mit `graph_nodes`, `graph_edges` und `sui_asi_arch_graph`; DDL liegt in `data/memory/bigquery_property_graph.sql`.

Vor jeder Wiederinbetriebnahme muss per Live-Metadatenabfrage entschieden werden, welche Projekt-ID kanonisch ist. Eine String-Ersetzung über das Repository wäre gefährlich.

### 6.2 Historische lokale Speicherentwicklung

Der 30.10.-Snapshot enthält bereits echte lokale Speicher, nicht nur Pläne:

| Artefakt | 30.10. | Aktuell | Entscheidung |
|---|---:|---:|---|
| `asi_arch_memory.db` | 430.080 B | 1.105.920 B | Nicht überschreiben; aktueller Store ist gewachsen und aktiv geöffnet. Snapshot nur read-only als Vergleich. |
| `kuzu_cpg.db` | 15.097.856 B | 15.167.488 B | Aktuelle Fassung behalten; historische DB als Provenienzarchiv. |
| `kuzu_db` | 30.355.456 B | 38.219.776 B | Aktuelle Fassung behalten; Wachstum statt Regression. |
| `trajectories.sqlite` | 20.480 B | 20.480 B | Gleiche Größe, aber anderer Hash; inhaltlich mergen/dedupen, nicht ersetzen. |
| `sophia_anti_loop.db` | 36.864 B | 36.864 B | Bitidentisch; bereits erhalten. |
| `graphnosis.gai` | 146.938 B | 146.938 B | Bitidentisch; bereits erhalten. |
| `function_defect_eval_space_373740.jsonl.gz` | 3.658.332 B | 3.658.332 B | Bitidentisch; bereits erhalten. |
| `sui_mainnet_live_registry.json` | 76.726 B | 76.726 B | Bitidentisch; bereits erhalten. |

Damit ist die richtige Recovery-Operation überwiegend **kein Kopieren**, sondern Hash-/Schema-Provenienz sichern und nur fehlende Zeilen oder Artefakte kontrolliert importieren.

## 7. Integrität des v2-Backups

Die SHA-256-Listen wurden gegen die tatsächlich gesicherten Bytes geprüft:

- Worker 1: 68/68 Nutzdateien korrekt.
- Worker 2: 71/71 Nutzdateien korrekt.
- VM3: 15/15 Nutzdateien korrekt.

Jede Liste enthält zusätzlich einen Hash ihrer eigenen Manifestdatei, der nach dem Schreiben des Manifests naturgemäß nicht mehr passt. Das ist ein **Self-hash-Konstruktionsfehler**, kein Payload-Verlust. Für eine neue Sicherung sollte das Manifest sich selbst nicht hashen oder einen externen signierten Root-Hash verwenden.

## 8. Wichtige Skripte: behalten, ersetzen oder vergleichen

### Bitidentisch seit dem Oktober-Stand – behalten

- `scripts/sync_bigquery_to_neo4j_and_local_stores.py`  
  SHA-256 `9B541A93379213AB5D9D1C58F71E5896F8EB20036885B828482F2DCC193F903E`
- `scripts/materialize_full_combinatorics_and_dual_graph_bq.py`  
  SHA-256 `BF1F398ABB296750CAD993698C154BCE82E8563C58527B374C7860025C1882EB`
- `src/sui_audit_workflow/real_framework_runner.py`  
  SHA-256 `371B2F4D0714772E159D9D0E100B2CB5D530A4C0C5ED71F8AC20555D25981733`
- `rust_controller/src/cloud_sync.rs`  
  SHA-256 `CBCF2F59A376A68E0788245E4D08EAB0172B6EEDF39CE00FE787917B75AE6667`

### Nicht aus dem v2-Backup zurückkopieren

- `continuous_worker2_prover_movy_daemon.py`: Backup-Version initialisiert `output` nicht vor dem `try`; dadurch 61 eingefrorene Abstürze. Die aktuelle Fassung setzt `output = ""`, erhöht den Timeout und enthält SQLite-Cascade-/Target-Korrekturen.
- `launch_high_capacity_cluster.sh`: Aktuelle Fassung besitzt Cache-Restore von NVMe nach `/dev/shm`; Backup-Fassung nicht. Die aktuelle Fassung fügt außerdem Systempaket-Adressen hinzu. Vor Einsatz müssen die zusätzlichen Adressen gegen den Ziel-Checkpoint validiert werden.
- `belobog_to_z3_closed_loop_bridge.py`: Seit dem Backup stark erweitert. Nicht blind ersetzen; aktuelle Fassung gegen die vier nachgewiesenen Phase-2-Traces testen.

### Spätere Vorteile: Implementierung vs. Zielarchitektur

| Spätere Änderung | Code-/Artefaktstatus | Urteil |
|---|---|---|
| 50.000er Queue-Grenze | `autonomous_framework_feedback_loop.py:474` nutzt `len(existing) > 50000`. | **Implementiert**, aber die Löschstrategie ab 50.000 muss vor Produktivbetrieb als kontrolliertes Retention-Verhalten geprüft werden. |
| 256-Bit `QF_BV`, Z3 16-GB-Limit, cvc5/CryptoMiniSat, Mutationsprüfung | Im Closed-Loop-Bridge-Code vorhanden; `-memory:16384`, `--bv-sat-solver=cryptominisat`, `mutants_survived`. | **Implementiert und durch historische Phase-2-Artefakte teilweise laufzeitbelegt.** |
| Verbot freihändiger LLM-SMT-Beweise | `prover_smt.rs` führt `ProofOrigin` und Ablehnung von `FreehandLlmSmt` ein. | **Implementiert**, erneuter Test erforderlich. |
| 4.060 → 796 deterministischer Filter | `search_planner.rs` kodiert 96 + 300 + 400 = 796. | **Implementiert**; korrekte Semantik muss mit realem CFG/DFG geprüft werden. |
| Scharfes `E_anom` | `accumulation_engine.rs` implementiert die Vier-Term-Formel. | **Implementiert**. Das Replay-Skript verwendet dagegen derzeit nur `max(0, extracted_usd - gas_usd)` und ist damit **nicht semantisch äquivalent**; kein vollständiger PARALLAX-Proof. |
| VM3 `assert_version()`-/Template-Prüfung | `vm3_decompiler_diffing_daemon.py` enthält CAP-01 und weitere Templates sowie QF_BV-Ausgabe. | **Implementiert**; Treffer sind Kandidaten, nicht automatisch Zero-Days. |
| Single Massive VM / Ray / Memorystore | In den Masterplänen beschrieben, aber nicht durch den untersuchten Worktree und die eingefrorene Telemetrie als vollzogene Migration belegt. | **Plan-only / nicht übernehmen.** |
| Rust-TUI/REST/WebSocket-Gesamtcontroller | Architekturtext und Controller-Bausteine vorhanden; kein zusammenhängender Runtime-Proof der gesamten Zielarchitektur. | **Teilimplementiert / live revalidieren.** |

### Kosten- und Endlosschleifen-Risiko

Die eingefrorenen Systemd-Units für Worker 1, Worker 2 und VM3 verwenden jeweils `Restart=always` mit `RestartSec=5`, aber keine sichtbaren `StartLimitIntervalSec`-/`StartLimitBurst`-Grenzen. Gleichzeitig laufen die Python-Daemons mit unbeschränkten `while True`-Schleifen:

- Der Feedback-Daemon fängt jede Zyklusausnahme ab und versucht nach standardmäßig 2 Sekunden erneut; es gibt keinen Failure-Counter, kein exponentielles Backoff und keinen Circuit Breaker.
- Der Worker-2-Daemon schläft nur 1,5 Sekunden zwischen Zyklen. Die aktuelle Fassung repariert zwar den konkreten `output`-Fehler, besitzt aber weiterhin keinen globalen Fehler-Circuit-Breaker.
- Die Systemd-Restarts mit 5 Sekunden können Prozessfehler zusätzlich perpetuieren.

Das erklärt die Kostenexplosion **plausibel**, beweist aber noch nicht, welcher einzelne Cloud-API-Aufruf die Rechnung dominierte. Dafür fehlen in dieser lokalen Audit-Stufe Billing-Export und Cloud-Audit-Logs. Vor Reaktivierung sind mindestens nötig: `StartLimit*`, exponentielles Backoff mit Jitter, Maximalzahl aufeinanderfolgender Fehler, Dead-letter/Quarantäne für fehlerhafte Jobs, Tagesbudget-/Quota-Alarm und ein dry-run-fähiger Cloud-API-Wrapper.

## 9. Empfohlene selektive Recovery

### Stufe A – unveränderliche Sicherung

1. Aktuellen Worktree einschließlich untracked Dateien separat sichern.
2. Oktober- und beide November-Backups schreibgeschützt behandeln.
3. Neue Recovery-Arbeit in separatem Git-Worktree/Branch durchführen.

### Stufe B – Code-Grundlage

1. Von der sauberen Oktober-Gitlinie ausgehen.
2. Nur bitidentische, bereits bewährte Daten-/Graphpfade direkt übernehmen.
3. Cluster-Launcher und Framework-Bridges aus dem aktuellen Baum einzeln cherry-picken oder manuell diffen; keine Ordnerkopie.

### Stufe C – Datenebene aus v2

Selektiv wiederherstellen:

- Worker-1-Runs, Fork-Daten, LMDB/RPC-Caches und Binär-Hashes.
- Worker-2-SMT/MSL-Artefakte und Prover-/Solver-Logs; **nicht** den defekten Daemon als Endfassung.
- VM3-Resultate, Graph und Heartbeat.
- Neo4j-JSON-Dumps, Kùzu-/SQLite-Datenbanken und Sync-Ledger.
- `docs/20` nur als Evidenzquelle; aktuelle Datei nicht überschreiben.

### Stufe D – Live-Proof vor Freigabe

Ein Zustand gilt erst wieder als „voll funktionsfähig“, wenn in mindestens zwei aufeinanderfolgenden Messpunkten nachgewiesen ist:

1. Belobog Source **und** On-chain: `cycle` und `seeds_counts` steigen; On-chain darf nicht bei `cycle: 0` bleiben.
2. Movy: mehrere Zyklen, keine Tracebacks, `nodes_extracted > 0`, SQLite-Tabellen wachsen.
3. Sui Prover/Boogie: reale VC-Kommandos mit Exitcode und Ergebnissen.
4. CVLM: eigener Prozess-/Exitcode-/Regel-Output, nicht nur generierte `.move`-Dateien.
5. Z3/cvc5: SAT/UNSAT-Konsens plus Rückinjektion eines Seeds, anschließend sichtbare Verarbeitung auf Worker 1.
6. Revela/MoveScanner: Iteration und Modul-/Diff-Zähler steigen; Stichprobe gegen echte Module.
7. PARALLAX: Rohlog mit Checkpoint, Transaktion/Fork-Eingabe und gemessenem `E_anom`; nicht nur Dokument-Claim.
8. BigQuery, Neo4j, Kùzu und SQLite: dieselben Finding-IDs und konsistente Produktions-/Mock-Klassifikation.
9. Keine synthetischen oder Kalibrierungsbefunde im Produktionsledger.

## 10. Schlussurteil

Der letzte **breit gekoppelte** Zustand ist am 01.11.2026 belegt; der beste eingefrorene Recovery-Datensatz ist das v2-Vollcluster-Backup. Der letzte **vollständig fehlerfreie 7-Framework-Zustand ist jedoch nicht bewiesen**. Der korrekte Wiederherstellungsweg ist:

> **Saubere Oktober-Gitbasis + produktive Datenebene aus dem 01.11.-v2-Backup + aktuell nachweislich notwendige Daemon-/Launcher-Fixes + erneuter Live-Proof.**

Damit bleiben die echten historischen Ergebnisse und Datenbanken erhalten, ohne bekannte Fehler des Backups oder die Proliferation des aktuellen Worktrees blind zu übernehmen.
