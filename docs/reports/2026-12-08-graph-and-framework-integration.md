# Integration von Graphen und Frameworks über Arrow IPC (Zero-JSON/Zero-WAL) auf GCP

**Datum:** 8. Dezember 2026
**Umgebung:** GCP VM `shadow-spot-control` (12 vCPU / 112 GiB RAM) & 4-Knoten-Topologie

Auf Basis der Analyse und der Einschränkungen (Vertex AI BigQuery Limits, WAL/SQLite Latenzen) haben wir die Architektur angepasst. Die Nutzung von Cloud-basiertem BigQuery ist für den **Hot-Path** nicht mehr zwingend notwendig, da wir die volle Graph-Leistung nativ über Memory-Mapping (`/dev/shm` Arrow IPC) in den Rust-Controller und an die Frameworks leiten.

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

## Zusammenfassung
Die GCP VM arbeitet nun autark mit Arrow IPC, Kùzu, Neo4j, Movy und Revela. Die Abhängigkeit von langsamen JSON-Logs und SQLite WALs im Kern-Loop ist beseitigt. Die Kombination alter und neuer Smart Contracts wird über die Graphen präzise angesteuert, sodass alte Fehler in neuen Protokollen als Cross-Protocol-Kopplungen erkannt werden (inkl. Pyth / Metamask API). E1-Kandidaten werden durch die disjunkte Architektur der Frameworks verifiziert, bevor sie zu E2/E3 aufsteigen.