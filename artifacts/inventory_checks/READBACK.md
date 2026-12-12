# SHADOW – Inventur 2026-12-06 (lokaler Arbeitsbaum mit Basis aa332260)

`worktree_aa332260.json` ist eine statische, neu erzeugte Arbeitsbaumaufnahme, kein unveränderter Git-Tree. Der Jetson-Worker hatte fremde lokale Änderungen. Dieser Lauf baut keine Frameworks auf der VM und löst keine Framework-Jobs aus.

## Prüfergebnisse

- Breiter System-/Frameworkscan abgeschlossen (Exit 0), `system_aa332260/summary.json`: 6.798 inventarisierte Systemdateien, 5.910 Systemsymbole, 424 lokale Python-Importkanten. Separater Quellscan aller neun Frameworkverzeichnisse: 6.967 Symbol-Einträge, darunter 4.837 Rust-`fn` und 655 Python-`FunctionDef`. Alle sechs JSONL-Hashes unabhängig bestätigt, keine Python-Parsefehler. Move-Dateien werden nicht als Funktions-AST aufgelöst; vier Frameworkverzeichnisse mit gehashten Quellen haben deshalb keine erkannten Symbole. Rust-Erfassung ist lexikalisch, kein expandierter Compiler-AST. Die beiden Indizes sind unterschiedliche Sichten und nicht zu addieren.

- Worktree-Indexer: 4.708 Symbole, 76 Aufrufkanten, 20 Datenkanäle, 28 Controller-Module, 28 im Controller gebundene lokale Crates, `pub mod monitor;` vorhanden. Vier Forschungs-Pilotverzeichnisse, 48 referenzierte Skripte. Kein vollständiger dynamischer Aufrufgraph.
- Die 26 Python-Kernmodule, 12 Edge-Memory- und 9 Quality-Atlas-Module enthalten zusammen 357 Top-Level-Funktionen, aber 875 Funktionen inklusive Methoden und verschachtelter Funktionen (unabhängige AST-Zählung).
- `cargo check --manifest-path rust_controller/Cargo.toml --tests --locked --offline`: Exit 0 (Warnungen); Typ-/Buildprüfung, kein `cargo test`.
- pytest: Framework-Quellindex, Allowlist, Knowledge-Store-Reader, Exporter-Generation, Kùzu-Indexvertrag und synthetischer Leontief: 40 passed, 1 skipped, Exit 0.
- Fünf lokale Wissensspeicher: 31 Dateien; alle 28 JSON-/JSONL-Dateien geparst, 13.751 JSONL-Einträge, keine Parsefehler. Domänenkatalog: 94 Muster. Parsbarkeit ist keine semantische Abnahme.
- Azure `/srv/shadow/prod/data/memory/kuzu_db`: 34.865.274.880 Byte, 32,47 GiB. Read-only-Schemaabfrage wegen Dateilock verweigert; kein Workaround, kein Reset. Separate `kuzu_cpg.db`: alle 78 Tabellen gezählt, 11.206 Knoten in 17/38 Knotentabellen und 13.830 Kanten in 3/40 Beziehungstabellen.

| Azure-Projektion | persistenter Bestand `/srv/shadow/prod/data/memory` | IPC `/dev/shm/shadow_ipc` |
|---|---:|---:|
| Kùzu L2 (Arrow Stream) | 15.073 | 611 |
| CPG (Arrow File) | 27.829 | 29.196 |
| Leontief-Priors (Arrow File) | 2.065 | 2.065, identische SHA-256 |

Ein Projektionsunterschied ist ohne Filter- und Generationsvertrag kein Nachweis für Datenverlust. Die DB-Tabellen und Projektionen zählen unterschiedliche Einheiten. Als nächstes fehlen: Tabellenstatistik des großen Stores aus dem besitzenden Prozess oder konsistenten Backup, revisions-/zeitbezogene Input- und Output-Digests pro Projektion, Lesebestätigung derselben Generation sowie getrennte Operatorergebnisse gegen unabhängige Referenz. Worktree- und Framework-Indizes belegen Quellbestand, nicht Ausführung oder Prognosegüte.
