# Unabhängige Abnahme: Movy Repo-Info Graph Adapter

- Task: `MOVY-REPO-ADAPTER-INDEPENDENT-20261217`
- Datum: 2026-12-17 (Europe/Berlin)
- Prüferrolle: `shadow-evidence-reviewer`, read-only Produktcodeprüfung
- Basis: Branch `feat/movy-01-06-integration`, HEAD `c94cde73cac4130a6ba67588679ae4bf50f3b6ad`
- Geprüfter Scope:
  - `scripts/ops/movy_repo_info_graph_adapter.py`
  - `tests/test_movy_repo_info_graph_adapter.py`
  - `docs/reports/2026-12-17-movy-repo-info-adapter-result.md`
- Schreibscope dieser Prüfung: ausschließlich dieser neue Bericht; kein Code-, DB-, VM-, Service- oder Commit-Write.

## Urteil

**BLOCKED** für die geforderte unabhängige Abnahme als strikt read-only, schema-/FK-/ID-fail-closed Adapter.

Die fünf Projektionen stimmen mit `knowdit-repo-model 0.6.0` und dem bestehenden Python-Reader überein; kanonische Read-set-Hashes sind deterministisch; die Ausgabe erfindet keine Findings. Zwei verpflichtende Grenzen bestehen jedoch nicht:

1. Der Adapter akzeptiert Tabellen ohne die vom Quellschema vorgegebenen Primary-/Foreign-Key-Constraints und IDs außerhalb des Rust-`i32`-Bereichs.
2. Ein realer Read auf eine aktive WAL-Datenbank veränderte die vorhandene `-shm`-Sidecar-Datei. Damit ist die im Adapter und Ergebnisbericht behauptete Sidecar-Unverändertheit nicht belegt. Zusätzlich bleibt das `sqlite3.Connection`-Objekt nach Rückgabe offen, weil der Connection-Kontextmanager Transaktionen beendet, die Verbindung aber nicht schließt; auf Windows zeigte sich dies als Dateisperre beim anschließenden Temp-Verzeichnis-Cleanup.

Daher kein PASS trotz grüner vorhandener Tests.

## Baseline, Claims und Schutz fremder Änderungen

`git status --short` zeigte bereits vor der Prüfung umfangreichen fremden Dirty-State, darunter insbesondere:

- `M scripts/movy_dual_solver_sync_orchestrator.py`
- weitere fremde geänderte Produktiv- und Testdateien
- die drei neuen Dateien dieses Prüfumfangs

Diese Dateien wurden nicht editiert. Der aktuelle kanonische Dispatch verweist weiterhin auf `docs/progress.json#/pkg125_v23_1_full_live_activation_and_backups_2026_12_11`; er ersetzt den expliziten Subtask nicht. Ein aktueller repo-lokaler Claimtext mit der exakten Task-ID wurde in den durchsuchten Claims nicht gefunden; der vom Requester ausdrücklich gesetzte Schreibscope wurde eingehalten.

Eingangs- und Abschluss-Hashes blieben identisch:

| Datei | SHA-256 |
|---|---|
| `scripts/ops/movy_repo_info_graph_adapter.py` | `23adb7cc77781792fa82db2ce7670f55b9974fd3bca100da23378b79a9215385` |
| `tests/test_movy_repo_info_graph_adapter.py` | `a45aebf0db7fbd239ef0610c517f3dde6d8c69c3eff12e6782ef95ed135ed799` |
| `docs/reports/2026-12-17-movy-repo-info-adapter-result.md` | `99cbf79f01f1df1f09aec9ff30b33a1893ddf3edff3ed8ea7e76c6fed14c111f` |

## Quell- und Reader-Abgleich: PASS

### Version und Exporter

`external_frameworks/movy/Cargo.lock` bindet:

- `knowdit-repo-model` Version `0.6.0`
- Checksum `09ec7635447205a04b4d0be514b0f1affa74f3b454f628f940fb87bf3773c2b0`

`external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs`:

- baut `PackageWalk` auf,
- öffnet `RepoDatabase`,
- initialisiert das Schema,
- ruft `write_repo_info(call_graph, structure)` auf.

Die Crate-Quelle bestätigt, dass `write_repo_info` `write_call_graph` und `write_package_structure` sequentiell in zwei getrennten Transaktionen ausführt.

### Echte Tabellen- und Spaltennamen

Die Crate-Entitäten bestätigen die fünf verwendeten Tabellen und Projektionen:

- `contract(id, name, relative_file_path)`
- `function(id, name, args, relative_file_path)`
- `function_call(id, lhs_id, rhs_id)`
- `move_struct(id, contract_id, name, generic_params, fields)`
- `contract_functions(id, contract_id, function_id)`

Der bestehende Reader `sync_movy_graphs_to_neo4j_and_kuzu` selektiert dieselben fünf positional projections. Die neuen Tests verwenden insoweit echte Namen und Reihenfolgen, keine erfundenen Tabellen.

Die im Ergebnisbericht beschriebene Anbindungsgrenze ist korrekt: Der bestehende Orchestrator wählt nur `movy_analysis.sqlite3` bzw. `shadow_unified_graph.sqlite3`; der neue Adapter publiziert oder verdrahtet `repo_info.sqlite3` nicht.

## Read-set-Hash und Determinismus: PASS im geprüften Scope

Der Adapter:

- ordnet jede Tabelle per `ORDER BY id`,
- serialisiert Schema-Version und ausgewählte Zeilen kanonisch mit sortierten JSON-Keys und festen Separatoren,
- bildet darüber SHA-256,
- gibt dieselbe Generation bei identischem Read-set zurück,
- ändert den Hash bei einer tatsächlichen ausgewählten Zeilenänderung.

Der vorhandene Test hierfür bestand. Der Hash bindet jedoch ausschließlich die fünf ausgewählten Projektionen, nicht alle übrigen RepoDatabase-Tabellen oder die Paketrevision. Das wird in `unsupported` korrekt offengelegt.

## Keine Finding-Erfindung: PASS

`GraphFacts` enthält nur Quelle, Generation, Schema, Counts, Reader-Zeilen und explizite Unsupported-Grenzen. Ein syntaktischer `function_call` wird nicht als Exploit oder verifiziertes Finding hochgestuft. Es gibt kein `verified_finding`-Feld und keine E2-/E3-Promotion.

## Blocker 1: Schema-/FK-/ID-Fail-closed ist unvollständig

### Fehlende Constraint-Prüfung

Der Adapter prüft über `PRAGMA table_info` nur Spaltennamen und deklarierte Typstrings. Er prüft nicht:

- `PRIMARY KEY` für `id`,
- `NOT NULL`-Eigenschaften,
- tatsächliche `FOREIGN KEY`-Definitionen via `PRAGMA foreign_key_list`,
- relevante Unique-/Index-Constraints des Quellschemas.

Eine adversariale Datenbank mit allen fünf Tabellen und passenden Namen/Typen, aber **ohne jeden PK- oder FK-Constraint**, wurde akzeptiert:

```text
NO_CONSTRAINT_SCHEMA_ACCEPTED {'contract': 1, 'function': 1, 'function_call': 0, 'move_struct': 0, 'contract_functions': 1}
FK_ROWS []
```

Die manuelle referenzielle Zeilenprüfung erkennt bestimmte Orphans, ersetzt aber keine Quellschema-/FK-Prüfung. Sie erkennt insbesondere nicht, dass ein inkompatibles Schema nur zufällig konsistente aktuelle Daten enthält.

### Rust-ID-Bereich nicht erzwungen

Die Quellentitäten verwenden `i32`. `_positive_id` fordert nur Python-`int > 0`. Eine Datenbank mit IDs `2147483648` wurde akzeptiert:

```text
OUT_OF_I32_IDS_ACCEPTED
contract.id = function.id = 2147483648
```

Damit ist die behauptete Kompatibilität mit dem `knowdit-repo-model 0.6.0`-ID-Vertrag nicht fail-closed.

### Erforderliche Korrektur

Vor PASS muss der Autor mindestens:

1. PK-/NOT-NULL-/FK-Struktur gegen den tatsächlichen 0.6.0-Vertrag validieren,
2. sämtliche IDs und Referenzen auf `1..=2_147_483_647` begrenzen,
3. Negativtests für constraint-lose Schemas, falsche FK-Ziele und Out-of-range-IDs ergänzen.

## Blocker 2: strikte Sidecar-Unverändertheit und Connection-Lifecycle

### Aktiver WAL-Test

Die vorhandene Testsuite prüft nur eine neu erzeugte DB ohne vorhandene WAL-/SHM-Sidecars. In einer unabhängigen Probe wurde dagegen:

1. `journal_mode=WAL` aktiviert,
2. Auto-Checkpoint deaktiviert,
3. ein committed Read-set im aktiven WAL belassen,
4. der Adapter gegen diese DB ausgeführt,
5. DB, WAL und SHM vor/nach dem Read gehasht.

Ergebnis:

- Haupt-DB unverändert,
- WAL unverändert,
- **SHM-Hash verändert**.

```text
JOURNAL wal
WAL_READ_COUNTS {'contract': 1, 'function': 1, 'function_call': 0, 'move_struct': 0, 'contract_functions': 1}
SIDECARS_UNCHANGED False
SHM before: 5b72b4da5b58c4e01cdf24ca8840147ca9064df1848aad97f4b9919715fdd2e0
SHM after:  fec494bad4a68d1ccac7abc9e9706a5f0cc0d0e03fb6d6c6fc608316f2ae25cc
```

`mode=ro` und `PRAGMA query_only=ON` verhindern SQL-DML/DDL in der Hauptdatenbank, garantieren bei einem aktiven WAL aber nicht, dass SQLite die Shared-Memory-Sidecar unberührt lässt. Deshalb ist die Aussage in Adapterzeile 71, Quelle und Sidecars würden nicht modifiziert, zu stark.

### Connection wird nicht geschlossen

Der Code verwendet:

```python
with sqlite3.connect(...) as conn:
```

Beim Python-`sqlite3.Connection` steuert der Kontextmanager Commit/Rollback, schließt die Verbindung aber nicht. Nach Rückgabe blieb die DB unter Windows gesperrt; der Cleanup des temporären Verzeichnisses scheiterte mit `WinError 32`. Das ist kein DB-Inhaltswrite, aber ein realer Ressourcen-/Lifecycle-Defekt und schwächt die Snapshot-/Sidecar-Garantie.

### Erforderliche Korrektur

Vor PASS muss der Autor:

1. die Verbindung explizit und deterministisch schließen, etwa über `contextlib.closing`,
2. die Read-only-Garantie präzisieren und einen aktiven-WAL-Test ergänzen,
3. entweder Sidecar-Metadaten/Bytes nachweislich unberührt lassen oder offen dokumentieren, dass ein SQLite-WAL-Read die bestehende SHM verändern darf,
4. keine ungeprüfte `immutable=1`-Umstellung verwenden, weil diese bei einer aktiven WAL-Datei committed WAL-Inhalte ignorieren kann.

## Weitere Grenze: Symlink-Test auf diesem Host nicht ausführbar

Der Code löst den Pfad zuerst mit `Path.resolve(strict=True)` auf und prüft erst danach `path.is_symlink()`. Dadurch ist der Symlinkstatus des übergebenen Pfads nach der Auflösung verloren; ein vorhandener Symlink würde voraussichtlich als reguläre Zieldatei akzeptiert. Die unabhängige Windows-Probe konnte wegen fehlendem Symlink-Privileg (`WinError 1314`) nicht ausgeführt werden. Dies bleibt ein statischer Befund, kein reproduzierter Blocker dieser Abnahme.

## Ausgeführte Tests und Exitcodes

### Neue gezielte Tests

```text
C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\test_movy_repo_info_graph_adapter.py
13 passed in 4.53s
Exitcode 0
```

### Benachbarte Graph-Fixtures

```text
C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider \
  tests\test_movy06_graph_leontief_reader_contract.py \
  tests\test_kg_dualgraph_local_flow.py \
  tests\test_kg_dualgraph_manifest_and_dedup.py
10 passed in 14.00s
Exitcode 0
```

### Diff-Prüfung

`git diff --check` für Adapter, Tests und Ergebnisbericht: Exitcode `0`.

### Unabhängige adversariale Proben

| Probe | Ergebnis |
|---|---|
| passendes Spaltenschema ohne PK/FK | unerwartet akzeptiert — Blocker |
| IDs größer als Rust `i32::MAX` | unerwartet akzeptiert — Blocker |
| aktive WAL-DB, Hashvergleich DB/WAL/SHM | Read-set korrekt, aber SHM verändert — Blocker für behauptete Sidecar-Unverändertheit |
| Symlinkquelle | Hostprivileg fehlt; nicht dynamisch entschieden |

Die adversarialen Inline-Proben erzeugten ausschließlich temporäre Testdaten außerhalb des Produktiv-Repos; keine Projekt- oder Produktions-DB wurde geöffnet oder verändert.

## Gate- und Evidenzstatus

- Lokale Fixture-/Code-Evidenz: vorhanden, aber wegen der Blocker nicht abgenommen.
- E2: **false / 0** für diesen Adapter.
- E3: **false / 0**.
- `full_loop_accepted`: **false**.
- Keine VM-, Cloud-, Graphstore-, Service- oder Mainnet-Ausführung.
- Keine Aussage über Writer → Reader → UCB-/Entscheidungswirkung; der Adapter bleibt unverdrahtet.

## Abschlussentscheidung

**BLOCKED.** Nach Korrektur der Constraint-/i32-ID-Prüfung, explizitem Connection-Close und einem ehrlichen, bestandenen aktiven-WAL-/Sidecar-Vertrag ist eine erneute fokussierte unabhängige Prüfung erforderlich. Die bestehenden 23 grünen Tests können wiederverwendet werden; zusätzlich sind nur die oben genannten adversarialen Regressionen erforderlich.
