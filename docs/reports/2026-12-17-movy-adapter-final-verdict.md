# Finale unabhängige Abnahme: Movy Repo-Info Graph Adapter

- Task: `MOVY-ADAPTER-FINAL-VERIFY-20261217`
- Datum: 2026-12-17 (Europe/Berlin)
- Prüferrolle: `shadow-evidence-reviewer`
- Modus: read-only Prüfung von Adapter, Tests und ausschließlich temporären `tmp_path`-Fixtures
- Branch: `feat/movy-01-06-integration`
- geprüfter HEAD: `b0f9801e` (`test(gcp): separate active runtime from historical storage project`)
- Vorprüfung: `docs/reports/2026-12-17-movy-repo-adapter-independent-review.md`
- Schreibscope: ausschließlich dieser neue Bericht; kein Adapter-, Test-, Orchestrator-, VM-, DB-, Board- oder Commit-Write

## Finalurteil

**PASS** für den eng begrenzten lokalen Adaptervertrag: Der Adapter liest eine ausdrücklich benannte `knowdit-repo-model 0.6.0`-SQLite-Quelle fail-closed in Reader-Tupel ein, validiert den relevanten Entity-/Constraint-Vertrag, schließt SQLite-Ressourcen deterministisch und stuft syntaktische Graphdaten nicht zu Findings hoch.

Dieser PASS ist **keine** Abnahme einer Writer→Reader→Wirkungs-Kette. Der Adapter ist weiterhin nicht an die produktive Kandidatenauswahl bzw. den bestehenden Orchestrator-Reader angebunden. Es wurde keine produktive Datenbank geöffnet, keine VM-/Cloud-Ausführung vorgenommen und kein Graphstore beschrieben. Daher bleiben `E2=false (0)`, `E3=false (0)` und `full_loop_accepted=false`.

## Revisions- und Hashbindung

Die vom Auftrag genannten Artefakte wurden am live gelesenen HEAD bestätigt:

| Artefakt | SHA-256 |
|---|---|
| `scripts/ops/movy_repo_info_graph_adapter.py` | `0e36415e304d53e6816e737321b822eb078a33d77cbb1179b0ebac76785e8b6a` |
| `tests/test_movy_repo_info_graph_adapter.py` | `ef2279f61bb54d6c20c0b5396e4b353114d5de1ce32f22823b21c25535608743` |
| `docs/reports/2026-12-17-movy-repo-info-adapter-result.md` | `e5ac0888283bd2cbec3e6f016f8d7a4771d1afcf2011069b7f4cb8ac9562d515` |

Der fremde Dirty-State im Arbeitsbaum wurde geschützt. Insbesondere wurden Adapter, Tests, Orchestrator, Produktivdaten und bestehende Berichte nicht verändert.

## Abgleich mit `knowdit-repo-model 0.6.0`

`external_frameworks/movy/Cargo.lock` bindet `knowdit-repo-model 0.6.0`. Die lokal vorhandenen 0.6.0-SeaORM-Entities wurden direkt gelesen:

- `contract`: `id: i32` als Primary Key; nicht-optionale Namen-, Pfad-, Positions- und Content-Felder,
- `function`: `id: i32` als Primary Key; nicht-optionale Namen-, Argument-, Pfad- und Positionsfelder,
- `function_call`: `id: i32` als Primary Key; `lhs_id` und `rhs_id` indiziert und als Beziehungen zu `function.id`,
- `contract_functions`: `id: i32` als Primary Key; `contract_id` und `function_id` indiziert und als Beziehungen zu `contract.id` bzw. `function.id`,
- `move_struct`: `id: i32` als Primary Key; indiziertes `contract_id` mit Beziehung zu `contract.id`; nicht-optionale Textfelder für Name, Generics und Fields.

`src/repo.rs::write_repo_info` ruft `write_call_graph` und `write_package_structure` sequenziell auf; die Writer besitzen getrennte Transaktionen. Der Adapter behandelt deshalb unvollständige/inkonsistente Snapshots fail-closed.

Die Prüfung erfindet keine im Entity-Modell nicht annotierte Unique-Regel. Insbesondere wird der Kommentar zu `(contract_id, name)` bei `move_struct` nicht als tatsächlich vorhandener SeaORM-Constraint ausgegeben.

## Auflösung der früheren Blocker

### 1. PK, NOT NULL, FK und INDEX: PASS

Der Adapter validiert nun pro Tabelle:

- die vollständigen relevanten nicht-optionalen Spalten und exakten deklarierten SQLite-Typen,
- genau einen einspaltigen Primary Key auf `id`,
- `NOT NULL`, mit korrekter SQLite-Sonderbehandlung für `INTEGER PRIMARY KEY`,
- die exakten Foreign-Key-Tripel über `PRAGMA foreign_key_list`,
- die fünf erwarteten indizierten Einzelspalten über `PRAGMA index_list` und `PRAGMA index_info`.

Die neue Suite weist fail-closed Verhalten für constraint-lose Lookalikes, falsche FK-Ziele und fehlende Indizes nach. Der frühere Blocker ist behoben.

### 2. Rust-`i32`-Grenze: PASS

`_positive_id` akzeptiert ausschließlich echte Python-Integer im Bereich `1..=2_147_483_647`. Die parametrisierten Negativfälle decken Primär-IDs und Referenzen ab, darunter `contract.id`, `function.id`, beide `function_call`-Endpunkte, `move_struct.contract_id` und `contract_functions.function_id`. Der frühere Wert `2_147_483_648` wird geschlossen abgewiesen.

### 3. Aktives WAL und SHM-Garantie: PASS für den präzisierten Vertrag

Der aktive-WAL-Test:

1. aktiviert WAL,
2. deaktiviert Auto-Checkpoint,
3. schreibt und committed eine Änderung, die aus dem WAL gelesen werden muss,
4. liest über den Adapter,
5. bestätigt die committed WAL-Zeile und unveränderte Bytes der Hauptdatenbank.

Der Adapter behauptet jetzt ausdrücklich **keine** Sidecar-Unverändertheit: SQLite darf beim Lesen committed WAL-Seiten eine vorhandene `-shm`-Datei verändern. `mode=ro` plus `query_only=ON` wird korrekt nur als Schutz vor Adapter-DDL/DML und Hauptdatenbank-Schreibvorgängen beschrieben. `immutable=1` wird nicht verwendet, weil dies aktive committed WAL-Inhalte übergehen könnte. Damit ist der frühere Widerspruch zwischen Behauptung und realem SQLite-Verhalten beseitigt.

### 4. Explizites Connection-Close und Windows-Cleanup: PASS

Die Verbindung wird mit `contextlib.closing(sqlite3.connect(...))` deterministisch geschlossen; auch erzeugte Cursor werden geschlossen. Der Windows-Cleanup-Test liest die Fixture und kann die SQLite-Datei anschließend unmittelbar umbenennen und zurückbenennen. Er bestand auf diesem Host.

### 5. Symlink vor `resolve`: PASS statisch; dynamischer Hostfall SKIP

Der übergebene absolute Pfad wird nun mit `is_symlink()` geprüft, **bevor** `resolve(strict=True)` aufgerufen wird. Damit geht der Symlinkstatus des Eingabepfads nicht mehr vor der Ablehnung verloren. Der dynamische Test ist vorhanden und weist die Ablehnung auf Plattformen mit Symlinkrecht nach; auf diesem Windows-Host wurde er wegen fehlenden Symlinkprivilegs sauber übersprungen. Der statische Kontrollfluss behebt den früheren Befund; der Skip wird nicht als dynamischer Plattformnachweis ausgegeben.

### 6. Keine Finding-Hochstufung: PASS

Ein syntaktischer `function_call` bleibt ausschließlich Graphstruktur. `GraphFacts` enthält kein `verified_finding`; `unsupported` hält fest, dass keine unabhängige Anti-FP-Einstufung oder Finding-Evidenz vorliegt. Die Tests prüfen diese Grenze ausdrücklich. Es erfolgt keine E2-/E3-Promotion.

## Reproduzierte Tests und echte Exitcodes

### Vollständige neue Adaptertests

```text
C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\test_movy_repo_info_graph_adapter.py
......................s.                                                 [100%]
23 passed, 1 skipped in 6.46s
Exitcode 0
```

Der Skip ist ausschließlich die dynamische Symlink-Fixture ohne Windows-Symlinkprivileg. PK/FK/INDEX/NOT NULL, `i32`-Overflow, aktives WAL, Connection-Close/Datei-Rename und keine Finding-Hochstufung liefen und bestanden.

### Kompatible Graph-Fixtures

```text
C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider \
  tests\test_movy06_graph_leontief_reader_contract.py \
  tests\test_kg_dualgraph_local_flow.py \
  tests\test_kg_dualgraph_manifest_and_dedup.py
..........                                                               [100%]
10 passed in 9.05s
Exitcode 0
```

### Diff-Prüfung

```text
git -C C:\Users\User\Desktop\Shadow1 diff --check -- \
  scripts/ops/movy_repo_info_graph_adapter.py \
  tests/test_movy_repo_info_graph_adapter.py \
  docs/reports/2026-12-17-movy-repo-info-adapter-result.md
Exitcode 0
```

Sämtliche Adapter- und Graphtests verwendeten temporäre pytest-Fixtures. Keine produktive SQLite-, Kùzu-, Neo4j- oder sonstige Graphdatenbank wurde geöffnet.

## Reader-Anbindungsgrenze

Der bestehende Reader `sync_movy_graphs_to_neo4j_and_kuzu` im fremd-dirty `scripts/movy_dual_solver_sync_orchestrator.py` wählt weiterhin seine kanonischen Datenbankpfade und konsumiert den neuen Adapter nicht. Der Adapter liefert nur In-Memory-Tupel aus einer ausdrücklich benannten Quelle. Nicht belegt sind daher:

1. ein exklusiver Writer-Handoff einer frischen `repo_info.sqlite3`-Generation,
2. sichere Auswahl/Übergabe an den bestehenden Reader ohne Überschreiben kanonischer DBs,
3. Reader-Persistenz in Kùzu/Neo4j,
4. Wirkung auf die nächste UCB-/Scheduler-Entscheidung,
5. unabhängige Anti-FP- oder Finding-Bestätigung.

Diese Grenzen dürfen aus dem lokalen PASS nicht hochgestuft werden.

## Evidenzstatus

- Lokaler Adaptervertrag / Fixture-Evidenz: **PASS**.
- Produktiver Writer→Reader→Wirkungsnachweis: **nicht vorhanden**.
- E2: **false / 0**.
- E3: **false / 0**.
- `full_loop_accepted`: **false**.
- VM-/Cloud-/Mainnet-Ausführung: **keine**.
- Produktiv-DB-/Graphstore-Zugriff: **keiner**.
- Commit: **keiner**.

## Abschluss

**PASS** für die finale lokale Abnahme des gehärteten, read-only Repo-Info-Adapters am geprüften Hash. Die Blocker der Vorprüfung sind im zulässigen Scope geschlossen. Jede spätere Orchestrator- oder Graphstore-Anbindung ist ein separater, noch nicht abgenommener Writer→Reader→Wirkungsumfang und muss E2/E3 weiterhin strikt getrennt halten.
