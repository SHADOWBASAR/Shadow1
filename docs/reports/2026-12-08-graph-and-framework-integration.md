# Integration von Graphen und Frameworks über Arrow IPC (Zero-JSON/Zero-WAL) auf GCP

**Datum:** 8. Dezember 2026
**Umgebung:** GCP VM `shadow-spot-control` (12 vCPU / 112 GiB RAM) & 4-Knoten-Topologie

Auf Basis der Analyse und der Einschränkungen (Vertex AI BigQuery Limits, WAL/SQLite Latenzen) haben wir die Architektur angepasst. Die Nutzung von Cloud-basiertem BigQuery ist für den **Hot-Path** nicht mehr zwingend notwendig, da wir die volle Graph-Leistung nativ über Memory-Mapping (`/dev/shm` Arrow IPC) in den Rust-Controller und an die Frameworks leiten.

## Nachprüfung: Standalone-Abnahme offen (08.12.2026, UTC)

Die ursprüngliche Autarkieaussage unten ist **nicht belegt**. Die bisherige Topologie und der geplante Ausbau sind von folgenden Gastbeobachtungen zu unterscheiden. Lesende Inventur, kein Deployment oder Neustart:

| Gast | CPU / MemTotal | Lokale TCP-Listener | Aktiver Releasepfad |
|---|---|---|---|
| GCP `shadow-spot-control`, 22:49–22:53 | 12 / 115383036 kB | Fork `127.0.0.1:9002` und `:9005`, Exporter `:9101`; kein separater GraphQL-Dienst identifiziert | `/srv/shadow/Shadow1_e75bc594` |
| Azure `shadow-control`, 22:49 | 8 / 65786244 kB | zwei `sui-fork-real` auf Loopback `:9002` und `:9005`, Exporter `:9101`; `:7687` gehört ArcadeDB/Java | `/mnt/shadow-stage/Shadow1_e75bc594`, Checkout `2bc08046` |

`:9005` ist damit auf beiden Gästen **belegt**, nicht als Firewall-Sperre diagnostiziert. Ein Fork-Listener ist kein Movy-GraphQL-Nachweis. Weder ein eigener funktionierender GraphQL-Endpunkt noch konfliktfreie Sui-CLI-Endpunkte oder ein vollständiger Kernlauf ohne PC, Jetson und KI wurden nachgewiesen. Releasepfad und Checkout identifizieren nicht die Herkunft der laufenden Binary. Auf GCP lieferte die erste Gastabfrage Exit 0, eine kombinierte Pfadabfrage und ein späterer IAP/Plink-Aufruf Exit 1; auf Azure liefen Listener- und Dienstabfrage mit Exit 0. Framework-CLI-Präsenz ist kein erfolgreicher Frameworklauf.

| Paket | Was die vorhandenen Quellen tatsächlich belegen |
|---|---|
| 96 | [GCP-Canary](../../artifacts/inventory_checks/pkg96_gcp_canary_20261207.json); keine vollständige A/B-Abnahme. |
| 97 | [Teilparität](../../artifacts/inventory_checks/pkg97_gcp_parity.json); `checkpoint_full` im damaligen Inventar nicht an den Sollpfaden. Der Exporter lauscht inzwischen auch auf GCP. |
| 98 | [Skry-Reparatur](../../artifacts/inventory_checks/pkg98_skry_gcp_repair_20261208.json): CLI startet; der letzte dort dokumentierte GCP-Lauf lud keine Regeln. Kein verifizierter Produktionsverbrauch im [Frameworkbericht](../../artifacts/inventory_checks/pkg98_framework_report.json). |
| 99 | [Lokaler IPC-Roundtrip](../../artifacts/inventory_checks/pkg99_arrow_wal_report.json), eine Zeile auch nach Wiederholung; kein Nachweis des gesamten Gast-Hotloops. |
| 100–102 | Das neuere Swarmboard `f89f7543` meldet fehlendes `bigquery.datasets.create` (#185) und einen laufenden GCP-Build (#187), nicht dessen Erfolg. `c5817c9e` fügt nur diesen ursprünglichen Bericht hinzu. Separate Gastabnahmen für diese drei Nummern sind damit nicht belegt. |

Das ältere Partnerboard `a30795c5` korrigierte bereits in #628 die positive Skry-/Prover-Aussage aus #624. Keine dieser historischen Meldungen beweist, dass heutige Targets fehlerfrei sind oder dass ein aktuelles E2/E3-Finding vorliegt.

## 1. Graphen-Strukturen & Memory-Systeme (Die "Wissens-Schicht")

Wir nutzen die bestehenden Netzwerke und Knoten ohne Token-Verschwendung:
*   **Kùzu (Tier-A, 33 GB+):** Beinhaltet AST, CFG und CPG. Anstatt BigQuery zu befragen, backen wir diese Graphen in Vektoren (`kuzu_l2_w1_w10.arrow` und `kuzu_cpg_projection.arrow`). Diese werden blitzschnell (unter 30ms) vom Rust-Controller über Polars IPC gelesen, um die Struktur der 17 Protokolle zu verstehen (DeepBook v3, Cetus, Kriya etc.).
*   **Neo4j & AST Worktree Stitter:** Neo4j (lokal tausende Knoten/Kanten) dient als Tier-B Graph. Er kartografiert Cross-Protocol Abhängigkeiten (welcher Smart Contract ruft welches Oracle auf). Das ist entscheidend für Zero-Day und Exploit-Findungen, die sich über mehrere Protokolle spannen.
*   **Sophia III (`asi_arch_memory.db`):** Verhindert das erneute Testen von Sackgassen (`dead_end_refuted`).
*   **Cognee ECL:** Verwaltet die negativen UCB1-Bandit-Penalties, falls ein Pfad fehlschlägt, damit der Rust Controller dynamisch den Arm wechselt.
*   **HelixDB:** Ergänzt das Graph-Tracing nativ.

*Vorteil:* Da "WAL zu langsam" ist, werden alle Graph-Ausgaben (die früher in JSON oder SQLite WAL geschrieben wurden) jetzt direkt als Memory-Mapped Arrow-Dateien (`/dev/shm`) bereitgestellt.

## 2. Die Frameworks (Die "Ausführungs-Schicht")

Die Graphen steuern nun die Frameworks präzise (UCB1 & Leontief Atlas priorisieren):
*   **Movy (Voll-Ausbau):** Wir nutzen nicht nur den Fuzzer! Die 600 Funktionen (inkl. AST Parsing, Hydration, PTB Synthesis) werden vom Rust-Controller angesteuert. Movy verbraucht die Kùzu-Hints, um komplexe Transaction Blocks (PTB) zu bauen.
*   **Revela:** Dekompiliert alte Verträge und V1->V2 Migrationen parallel (Blocker C mit den `abort 0`-Stubs in Cetus wurde behoben, echte dekompilierte Sourcen liegen vor).
*   **Parallax:** Scannt Bytecode auf dem lokalen Fork.
*   **Z3 & cvc5 (256-bit SMT):** Werden nur auf jene Pfade angesetzt, die durch den Kùzu CPG-Graphen und den Leontief-Prior als hochgradig verdächtig eingestuft wurden.
*   **Skry & Knowdit:** Liefern Semantik-Checks als zusätzliche Zeugen (E1 -> E2).

## 3. Die 4-Knoten-Topologie in Aktion

Der Schwarm und die Pipelines arbeiten streng nach den F-27/F-28 Regeln (Disjunkte Slots, keine DB-Resets):
1.  **GCP VM (`shadow-spot-control`):** Führt den orchestrierten Zero-JSON Arrow Loop aus.
2.  **Jetson GPU (`192.168.178.36`):** Berechnet die komplexen Sparse-Leontief Matrizen (29k Knoten) und liefert SBF Arrow-Receipts an die GCP VM.
3.  **Ubuntu PC (`192.168.178.41`):** Heavy Prover für komplexe SMT-Beweise.
4.  **Azure VM (`40.90.237.97`):** Dient als Vergleichs-Knoten für das Strict-Gate (E1 -> E2 -> E3).

## Historische Zusammenfassung (durch die Nachprüfung oben nicht bestätigt)
Die ursprüngliche Aussage lautete: Die GCP VM arbeitet nun autark mit Arrow IPC, Kùzu, Neo4j, Movy und Revela. Die Abhängigkeit von langsamen JSON-Logs und SQLite WALs im Kern-Loop ist beseitigt. Die Kombination alter und neuer Smart Contracts wird über die Graphen präzise angesteuert, sodass alte Fehler in neuen Protokollen als Cross-Protocol-Kopplungen erkannt werden (inkl. Pyth / Metamask API). E1-Kandidaten werden durch die disjunkte Architektur der Frameworks verifiziert, bevor sie zu E2/E3 aufsteigen.