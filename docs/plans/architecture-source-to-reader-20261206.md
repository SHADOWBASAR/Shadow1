# Architekturentscheidung: Quelle, Rechenansicht und Leser trennen

Vorschlag für den defensiven Regressions- und Wissenspfad, keine Produktionsfreigabe. Basis: Entwicklungsstand `aa332260`; Produktionsmessungen vom 6.12.2026. Keine Bestände löschen oder laufende Writer unterbrechen.

## Entscheidung und Alternativen

Die [Gemini-Forschung](../gemini%20forschung%20alle%20architkturne%20wichtig.md) sieht Spanner als operativen Primärspeicher für versionierte Objekte vor. [Triad 3](antigravity-20261124/triad3_graph_sql_arrow_vs_arcadedb_20261124.md) favorisiert für lokale Analyse Kùzu/SQLite/Arrow. Das sind verschiedene Anforderungen. Für die bestehende Azure-Installation Kùzu für lokalen Codegraph und reproduzierbare Projektionen beibehalten. Objektzustand und Quellrevision bleiben getrennte Wahrheiten; Spanner nur für eine belegte verteilte Transaktionsanforderung zum Pflichtdienst machen. Keine Engine allein wegen ihrer Dateigröße ersetzen oder befördern.

| Frage | Zuständigkeit | Abnahme statt Produktname |
|---|---|---|
| Welcher Code ist gemeint? | Git-Tree, Quellblob, Parser-Version; separater Worktree-Overlay | Move: Compiler-Symbolmenge je Paket gegen AST vergleichen; unveränderter Nachbar-Commit darf ohne Neuerfassung passen, geänderte Quelldatei nicht. |
| Welche Abhängigkeiten gelten? | Kùzu für typisierte Codekanten; Schema, Filter und Herkunft versionieren | Quelle und Projektion für die gleiche Abfrage vergleichen, parallele Kanten nach definierter Semantik behandeln. |
| Was soll gerechnet werden? | Arrow/CSR als Rechenansicht, CPU als Referenz, GPU für gleichartige Szenariobatches | Zahlen, Residuen, Übertragungszeit, Ladezeit und gesamte p50/p95 pro Batch; nicht nur Kernelzeit vergleichen. |
| Welche Generation wurde verwendet? | Rust als Leser; JSON für Manifest, nicht als zweite Wahrheit; SBF als bestehendes lokales Format | Bei unvollständiger Lieferung, falschem Hash oder altem Snapshot keine aktuelle Generation behaupten. Verbraucher protokolliert die tatsächlich gelesenen Bytes. |
| Was hat sich später bestätigt? | Laufbeleg mit eigener Identität; BigQuery als historische Auswertung, nicht als Laufzeitpflicht | Prognosezeit < Ergebniszeit, auch negative und unbekannte Outcomes speichern; Vergleich auf zurückgehaltenen Revisionen. |
| Welchen Mehrwert haben weitere Stores? | Neo4j für gemeinsame Versions-/Abhängigkeitsabfragen; Helix/HDC für Ähnlichkeit; Ladybug/ArcadeDB für unabhängigen Vergleich | Keine synchrone Pflichtkopie ohne eindeutigen Leser, fachliche Frage und gemessenen Vorteil. Ausfall einer optionalen Kopie darf die lokale Regression nicht blockieren. |

## Reihenfolge der Optimierung

1. **Quellidentität vor Vollständigkeit.** Der ausgelieferte Symbolindex nennt `b2c8b153` und `worktree_dirty=true`. `scripts/indexing/check_index_source_parity.py` meldet Unterschiede statt eine stille Freigabe zu erteilen. Er prüft nur bereits gelistete Dateien; als Nächstes Nenner aus versionierten, zugelassenen Quellen und Blob-Hashes pro Datei ergänzen. Move-AST, Compiler und ausgeschlossene Quellen getrennt zählen.
2. **Generationen vor Synchronisation.** Für L2 (15.073 vs. 611 Zeilen beim Readback) erst unterschiedliche Filter, dann Generation und Quellpfad prüfen. Gleicher Dateiname und gleiche JSON-Zusammenfassung reichen nicht. Keine manuelle Kopie als vermeintliche Reparatur.
3. **Engines erst nach Vergleich optimieren.** Fixierten, anonymisierten Regressionsgraphen mit identischen Ergebnismengen verwenden: lokale Nachbarschaft, revisionsübergreifende Abfrage, inkrementelle Aktualisierung, Wiederanlauf. Kalt/warm getrennt; Wandzeit, RAM, Schreibaufwand, Ergebnisgleichheit und Verhalten ohne Netzwerk aufzeichnen. Bestehende Dienste bis dahin erhalten; Benchmarks aus früheren Dokumenten nicht auf aktuelle Hardware übertragen.
4. **Systemabnahme am Leser.** Eine dokumentierte Änderung samt erwarteter Regression durch Quelle → Index → Graph → Rechenansicht → tatsächlichen Rust-Leser → Testbericht verfolgen. Unabhängiger Vergleich gegen direkte und Ein-Schritt-Abhängigkeiten. Erst nach diesem Nachweis wird eine optionale Projektion oder Rechenstufe zur Pflichtabhängigkeit.
