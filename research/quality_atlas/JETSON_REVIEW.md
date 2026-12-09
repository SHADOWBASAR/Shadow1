# Jetson: revisionsgebundene Review-Probe

Dieser unabhängige Prüfer beantwortet eine begrenzte Frage: Welche der ausgewählten
Quality-Atlas-Testmodule sind über statische Python-Imports von `atlas` abhängig?
Er importiert die geprüften Module nicht. Er schreibt weder in den Produktions-IPC
noch in Scheduler, Scanner, Timer oder Wissensspeicher.

1. Im Git-Projekt: `python -B research/quality_atlas/jetson_review_snapshot.py snapshot.json --revision <commit>`.
   Der Zielname muss neu sein. Der Export liest die sieben gelisteten Module aus dem
   Commit, nicht aus dem veränderlichen Arbeitsbaum. Commitzeit und Datei-SHA-256
   bleiben im Snapshot erhalten.
2. Nur `snapshot.json` und `jetson_review_warp.py` in ein eigenes Jetson-Verzeichnis kopieren.
3. Dort: `/home/or/venvs/shadow-gpu-current/bin/python3 -B jetson_review_warp.py snapshot.json`.
   Voraussetzungen: NumPy, NVIDIA Warp mit `cuda:0`. Kein CPU-Fallback. Der FP64-Kernel
   iteriert auf dem gerichteten Importgraphen; eine unabhängige kleine NumPy-Direktlösung
   und das Residuum prüfen die Rechnung. SHA-256 im Ergebnis mit der lokalen Datei vergleichen.

Die Dämpfung 0,5 ist eine Szenarioannahme. Nicht erfasst sind dynamische Imports,
Subprocess-Aufrufe oder Laufzeitabdeckung. Ein positives Gewicht bedeutet weder
einen fehlgeschlagenen Test noch eine Vulnerabilität. Die ausgewählten Tests sind
anschließend tatsächlich auszuführen. Der Prüfer qualifiziert nicht den Acht-Operator-Kern.

## Quellenvertrag für spätere defensive Regressionen (kein aktiver Import)

| Quelle | Was als Beleg für einen abgeschlossenen Fix benötigt wird |
|---|---|
| Skry / Knowdit | Tool und Version, Regel-ID, geprüfter Commit, Berichts-Digest, Beobachtungszeit. Zwei Aliasse desselben Berichts sind ein Beleg. |
| Veröffentlichte Advisories | Herausgeber, Advisory-ID, URL, Veröffentlichungsdatum, explizite Fixrevision sowie zugehöriger Regressionstest. Ein Treffer nach Paketname genügt nicht. |
| Defektklassen / Protokollkatalog | Taxonomieversion, stabile Klassen- und Komponenten-ID sowie dokumentierte Zuordnung zur Revision. Eine Klasse allein belegt keinen Defekt. |

Quellen ohne Revision oder mit späterem Beobachtungszeitpunkt nicht als Wissen
zum Prognosestichtag werten. Eine noch fehlende Quelle ist unbekannt, kein negatives
Testergebnis. Dieses Schema beschreibt Voraussetzungen, keine bereits erfolgte Anbindung.
