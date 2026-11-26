# Jetson Kùzu: direkte, begrenzte Read-only-Prüfung (2026-11-23, Auftrag 04:28 CET)

## Scope und Methode

Direkt per vorhandenem `ssh -o BatchMode=yes -o ConnectTimeout=5 or@192.168.178.36` auf Jetson `or`, Projekt `/home/or/shadow1`. Keine VM, kein Gateway, keine Delegation; keine Installation, kein Neustart, keine DB-Kopie und kein RW-Fallback. Dateinamen per begrenztem `find` (Projekt, `.venv` und Rust-Target ausgeschlossen), Dateimetadaten per `stat`/`ls`. Für **einzige produktive Kùzu-DB** die bereits vorhandene Jetson-Installation `/home/or/shadow1/.venv/bin/python` / `kuzu 0.11.3`: `kuzu.Database('/home/or/shadow1/data/memory/kuzu_db', read_only=True, buffer_pool_size=16777216, max_num_threads=1)`, `kuzu.Connection(..., num_threads=1)`, `set_query_timeout(1500)` (Schema-Abfrage: 2000 ms), Prozess via `timeout 33s` (Schema-Abfrage: 14 s). `CALL show_tables() RETURN *` und ausschließlich `count`-Aggregationen pro Tabelle, keine Eigenschaften, Zeilen oder Graphinhalte abgefragt. Ein bestehendes Beispielskript `query_kuzu.py` nutzt RW-default; **nicht ausgeführt**.

## Inventar (nur Metadaten)

| Pfad | Befund |
|---|---|
| `/home/or/shadow1/data/memory/kuzu_db` | Vorhandene reguläre Datei, 269852672 Bytes, mtime 2026-11-15 16:45:10 +0100. `edge_memory/jetson_shadow_daemon.py`, `init_jetson_edge.py` und `sync_unified_multi_graph.py` referenzieren diesen Pfad. |
| `/home/or/shadow1/data/memory/test_kuzu_db` | Vorhandene reguläre Testdatei, 16384 Bytes, mtime 2026-11-07 21:58:53 +0100; **nicht geöffnet/gezählt**. `test_kuzu.py` enthält destruktive Test-Initialisierung; **nicht ausgeführt**. |
| `kuzu_cpg.db`, `kuzu_l2_db`, zusätzliche `*cfg*.db`/`*cpg*.db` | Kein entsprechender Projektdateipfad beim begrenzten Scan unter `/home/or/shadow1` (virtuelle Umgebung und Rust-Build-Target ausgeschlossen). Dies ist keine Aussage über außerhalb des Projekts befindliche Stores. |

`ls /home/or/shadow1/data/memory/kuzu_db*` zeigt nur die reguläre `kuzu_db`-Datei, keine gleichnamige Sidecar-/Lockdatei. `pgrep` zeigte zum Prüfzeitpunkt keinen offensichtlichen Jetson-Shadow/Kùzu-Prozess außer der eigenen Such-Shell. **Das ist kein Beweis für fehlende Locks oder exklusive Verfügbarkeit.** Vor und nach dem RO-Zugriff dieselbe Dateigröße und mtime für `kuzu_db`; keine RW-Öffnung vorgenommen.

## Direkt aus Kùzu gezählt, nicht aus Dateigröße geschätzt

`show_tables()` lieferte **18 Tabellen: 12 NODE, 6 REL**. Alle unten genannten Aggregatzählungen wurden mit `MATCH ... RETURN count(...)` unmittelbar aus dem RO-geöffneten Store bezogen (jeweils ca. 0–17 ms Abfragezeit, ohne Verbindungsaufbau). **Knoten gesamt 6; Kanten gesamt 0.**

| Typ | Tabellennamen und direkt gezählte Kardinalitäten |
|---|---|
| NODE | `DualGraphNode` **6**; `CalibrationPairNode`, `CogneeFeedbackNode`, `DefectClassNode`, `DomainPatternNode`, `ExecutionNode`, `FunctionNode`, `MissionTripletNode`, `MultiDefectComboNode`, `PropertySpecTemplateNode`, `ProtocolNode`, `SharedObjectNode` je **0**. |
| REL | `CallsEdge`, `CausalChainEdge`, `DualGraphEdge`, `MutatesSharedEdge`, `RequiresCapEdge`, `VerifiedByEdge` je **0**. |

**AST/CFG/CPG:** Keine Tabellennamen mit den Zeichenfolgen `AST`, `CFG` oder `CPG` (case-insensitive) in diesem geöffneten Store. Mangels vorhandener separater CPG-/L2-Dateien wurde für solche Stores keine Zählung behauptet. Aus 269 MB Dateigröße lassen sich weder aktuelle Knotenzahlen noch Inhalte ableiten; die direkt gezählten sechs Knoten / null Kanten gelten nur für genau diesen Pfad und Zeitpunkt.

## Grenzen / Fehlerspur

Erste reine Discovery mit falsch maskiertem Python-`-c` erzeugte `SyntaxError`; ein weiterer Discovery-Befehl hatte Shell-Quotingfehler (`find`/`grep`), und eine erste RO-Abfrage vor Python-Start Shell-Syntaxfehler. Diese fehlerhaften Aufrufe öffneten die DB nicht. Anschließend gelangen die explizite RO-Schemaabfrage und sämtliche RO-Zählungen. Eine spätere `git -C /home/or/shadow1 rev-parse`-Prüfung meldete `fatal: not a git repository`; für die DB-Messung unerheblich. Keine Inhalte oder Target-/Findingdaten gelesen oder ausgegeben. Der Store ist ein historischer Jetson-Snapshot (mtime 15.11.), keine Live-Aussage über andere Systeme oder aktuellere Graph-Projektionen.
