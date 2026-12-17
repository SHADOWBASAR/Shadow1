# Movy-Orchestrator: Writer-Handoff und ausführbarer Fixvertrag

**Task-ID:** `MOVY-ORCH-WRITER-HANDOFF-20261217`
**Stand:** 2026-12-17, Desktop-Checkout `C:/Users/User/Desktop/Shadow1`
**Evidenzklasse:** E1/Entwicklungsdiagnose. Kein E2, kein E3, `full_loop_accepted=false`.

## 1. Revisions- und Dirty-Bindung

- Branch: `feat/movy-01-06-integration`
- geprüfter HEAD: `64839210efcf87647e9522cb5be96aff80d5e282`
- Remote-Tracking-Ref war beim Readback auf demselben Commit.
- `scripts/movy_dual_solver_sync_orchestrator.py`
  - HEAD-Blob: `ec09e9641d8c995f977cb4a4c4457f64b62b26ed`
  - Worktree-Blob: `0350e6b50b3e55fbae7951f71d065d75cfd870c5`
  - Worktree-SHA-256: `bc89c731ceac28c8a1d9d445267ea12001140138cb76545968d9c5ecdc40ec02`
  - Diffumfang: `+35/-10`.
- `tests/test_movy_process_supervision.py`
  - HEAD-Blob: `b81c61db2932919050670b291b1bd84fd84bccc5`
  - Worktree-Blob: `406d96805b8c97c2777505150118cc66c2768a02`
  - Worktree-SHA-256: `2c32d6f872ca18bb087c1b3246d73dffe9c122d565bcad0ddf410c3ad1135c82`
  - Diffumfang: `+49/-0`.

Die unstaged Änderungen sind technisch sichtbar, aber Git speichert für unstaged Worktree-Diffs weder Autor noch Auftrag. Deshalb ist aus Hash, Dateizeit oder `git blame HEAD` **kein Autor der Dirty-Diffs beweisbar**. Beweisbar ist nur ihre Basis am genannten HEAD und ihr aktueller Inhalt.

Die vorhandenen Diffs betreffen insbesondere:

1. eigenes, nicht globales Reaping gestarteter Kindprozesse;
2. erzwungenes `MOVY_FORCE_REMOVAL=false`;
3. LCOV nur für lokale Pakete beziehungsweise kein LCOV für reine On-Chain-Rollen;
4. zugehörige Prozess-/LCOV-/Environment-Tests.

Diese Diffs korrigieren den hier fokussierten `export-repo-info`-Aufruf noch nicht. Der aktuelle Builder emittiert weiterhin:

```text
movy analysis export-repo-info -l <package> --db <path>
```

Der eingecheckte Rust-Vertrag verlangt dagegen `--package <Move-Paketwurzel>` und `--database-url <URL>`.

## 2. Claim- und Handoff-Befund

### Statische Quellen

- `docs/reports/2026-12-17-movy-live-cli-rootcause.md` bindet seinen damaligen Stand an Desktop-HEAD `95fb3642...`, bezeichnet den Orchestrator als vorbestehend fremd-dirty und hält fest, dass der Framework-Agent die Autorschaft ausdrücklich verneinte.
- `docs/reports/2026-12-17-movy-cli-fixplan-framework-review.md` bezeichnet sowohl Orchestrator als auch `tests/test_movy_process_supervision.py` als dirty/unclaimed und verlangt vor einer Änderung einen disjunkten Writer-Claim.
- In den gezielt geprüften jüngsten einschlägigen Claims in `docs/00-AGENT-COMMUNICATION.md` wurde kein aktueller exklusiver Writer für diese beiden Dateien gefunden.
- Das read-only gelesene Antigravity-Board `.../swarm/board.jsonl`, Einträge `#354` bis `#357`, weist exklusive Writer für **VM-/Betriebsressourcen** zu:
  - `#354`: GCP Primary;
  - `#355`: Azure Heavy Verifier;
  - `#356`: GCP Secondary plus Jetson-Read-only;
  - `#357`: lokale SSOT-Dokumente.
  Keiner dieser Einträge beansprucht die beiden Desktop-Dateien als Quellcode-Writer; kein Eintrag enthält einen Release-ACK oder eine Übergabe dieser Datei-Diffs.

### Entscheidung

**Aktueller Writer der beiden Dirty-Diffs: nicht statisch belegbar.**
**Genauer fehlender Handoff:** Es fehlt eine vom bisherigen Autor/Custodian oder Coordinator bestätigte Nachricht, die beide oben genannten Worktree-Blob-IDs nennt, die vorhandenen Hunk-Inhalte übernimmt oder freigibt und einen neuen exklusiven Writer samt Datei-/Hunk-Scope bestimmt. `accepted` wäre nur Auftragsannahme; erst Patch, Tests und Rückmeldung wären `completed`.

Es war kein autorisierter aktiver Writer mit bestätigtem exaktem Aufgaben-Chat-Key erreichbar. Die erlaubten OpenClaw-Routen zu Rust/Python-, Move/Chain- und Evidenzrollen ersetzen den unbekannten Antigravity-/Datei-Writer nicht. Daher wurde **keine Übergabe erfunden und kein Ersatzwriter gestartet**.

## 3. Disjunkte Datei- und Hunk-Zuweisung

Die folgende Zuweisung ist der ausführbare nächste Vertrag, aber erst nach expliziter Coordinator-Freigabe/Handoff wirksam:

| Rolle | Exklusiver Scope | Nicht erlaubt |
|---|---|---|
| Bestehender Dirty-Diff-Custodian | Alle bereits vorhandenen Hunks in `scripts/movy_dual_solver_sync_orchestrator.py` (Child-Reaping, Force-Removal, LCOV) und der gesamte aktuelle Diff in `tests/test_movy_process_supervision.py`; Bestätigung gegen die Worktree-Blobs oben | keine weitere semantische Änderung während der Übergabe |
| Neuer CLI-Fixwriter | In `build_extended_movy_role_commands` ausschließlich die drei Dictionary-Einträge `analysis_call_graph`, `analysis_type_graph`, `analysis_export_repo_info` und unmittelbar benötigte lokale Pfadvariablen; vorhandene fremde Hunks bytegenau bewahren | keine Prozessüberwachung, kein Child-Reaping, kein Force-Removal, kein Multi-Role-/Rotations-LCOV, kein VM-/Service-/DB-Write |
| Regressionstest-Custodian | Bereits coordinator-eigene RED-Datei `tests/test_movy_live_cli_contract.py`: bestehende Assertions bewahren; nur dann ergänzen, wenn ein realer Native-Linux-Vertrag eine zusätzliche Negativkontrolle erfordert | `tests/test_movy_process_supervision.py` nicht ändern, bis dessen Dirty-Diff explizit übernommen ist |
| Unabhängige Abnahme | Read-only Diffprüfung und Wiederholung der freigegebenen Tests nach Patch | keine Patchkorrektur im Review-Slot |

Wenn organisatorisch zwingend `tests/test_movy_process_supervision.py` für den Fix verwendet werden soll, muss vorab dessen aktueller Worktree-Blob `406d9680...` explizit übernommen werden. Ohne diese Bestätigung bleibt die Datei gesperrt; der bestehende RED-Test reicht für den `export-repo-info`-Argumentvertrag aus.

## 4. Exakter Fixvertrag für `export-repo-info`

Im Rückgabewert von `build_extended_movy_role_commands(...)` muss `analysis_export_repo_info` nach dem Patch argv-äquivalent sein zu:

```text
/usr/local/bin/movy analysis export-repo-info \
  --package <move_targets_dir>/suilend \
  --database-url sqlite://<movy_runs_dir>/movy_analysis/repo_info.sqlite3?mode=rwc
```

Abnahmekriterien:

1. kein `-l`, `--locals` oder `--db` im Exporter-argv;
2. `--package` zeigt auf eine existierende isolierte Move-Paketwurzel mit `Move.toml`;
3. `--database-url` zeigt ausschließlich auf `repo_info.sqlite3` unter dem auftragslokalen `movy_runs_dir/movy_analysis`;
4. URL und Pfad sind korrekt gequotet; Prüfung erfolgt über `shlex.split`, nicht über Teilstring-Suche;
5. verboten sind kanonische oder gemeinsam genutzte DB-Ziele, insbesondere `shadow_unified_graph.sqlite3`, `movy_analysis.sqlite3`, `asi_arch_memory.db`, `shadow_pgq.duckdb`, Kùzu-, Neo4j-, Sophia- oder Cognee-Stores;
6. der Rust-Exporter entfernt vor dem Schreiben eine bereits vorhandene Zieldatei sowie `-wal`/`-shm`. Deshalb darf er niemals eine kanonische Bestands-DB erhalten. Diese Eigenschaft ist der Grund für das Scratch-Gate, nicht eine Freigabe zum Löschen;
7. Call-/Type-Graph bleiben getrennte DOT-Visualisierungen mit echtem kompiliertem Modulglob (`--modules/-m`) und dürfen nicht als DB-Ingest ausgegeben werden.

## 5. RED → GREEN

Reproduzierter RED-Stand am oben genannten HEAD/Worktree:

```text
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_movy_live_cli_contract.py
```

Ergebnis: **3 failed, 6 passed**, Exitcode `1`. Neben den zwei bekannten Call-/Type-Graph-Fehlern schlägt jetzt auch `test_export_repo_info_has_safe_cli_and_isolated_database` fehl. Das ist die präzise RED-Baseline für `--package/--database-url`.

Nach autorisiertem Patch ist auf Windows auszuführen:

```text
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_movy_live_cli_contract.py
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_movy_multi_role_subcommands.py tests/test_movy_process_supervision.py
.\.venv\Scripts\python.exe scripts\release\gitops_guard.py check-protection
```

GREEN bedeutet: alle drei Kommandos Exit `0`, der erste Satz `9 passed`, keine unerklärte Regression, weiterhin `28` gebundene lokale Crates und `pub mod monitor;`. Ein lokales GREEN ist noch keine Native-Linux- oder VM-Abnahme.

## 6. Native-Linux Scratch-DB-Nichtlösch-Gate

Erst nach lokalem GREEN und nur auf einem isolierten Linux-Testziel, nicht auf einer Produktions-VM:

1. Revision und Binary-Hash aufzeichnen.
2. Frische Scratch-Wurzel mit `mktemp -d` anlegen; kanonische DB-Verzeichnisse weder mounten noch als URL übergeben.
3. Paketpfad mit `realpath` prüfen und `Move.toml` verlangen.
4. Zieldatei als neue, vorher nicht existente Datei unter `$SCRATCH/repo_info.sqlite3` festlegen.
5. Vor Ausführung hart abbrechen, wenn `realpath -m "$DB"` nicht mit `realpath "$SCRATCH"/` beginnt oder der Basename nicht exakt `repo_info.sqlite3` ist.
6. Hart abbrechen, wenn `$DB`, `$DB-wal` oder `$DB-shm` bereits existieren. Damit wird der destruktive Overwrite-Zweig im Abnahmelauf nicht betreten.
7. Verbotene Pfadfragmente (`shadow_unified_graph`, `movy_analysis.sqlite3`, `asi_arch_memory`, `shadow_pgq`, `kuzu`, `neo4j`, `sophia`, `cognee`) fail-closed ablehnen.
8. Genau einmal ausführen:

```bash
/usr/local/bin/movy analysis export-repo-info \
  --package "$PACKAGE" \
  --database-url "sqlite://$DB?mode=rwc"
```

9. Exit `0`, reguläre neue Datei, SQLite-Header/Schema und erwartete nichtleere Tabellen read-only prüfen. Keine Produktions-DB vergleichen oder öffnen.
10. Scratch-Artefakt und Log hashen. Scratch-Aufräumen ist erst nach Belegsicherung erlaubt und darf ausschließlich die mit `mktemp -d` erzeugte Wurzel treffen; kein `rm` gegen Projekt-, Corpus-, Crash-, IPC- oder DB-Pfade.

Dieses Gate erlaubt weder DB-Reset noch Migration eines Bestandsstores.

## 7. VM-Claim `#355`: Rollback und Readback

`#355` ist der exklusive Azure-Heavy-Verifier-Betriebsclaim, aber kein bestätigter Quellcode-Handoff. Für diesen Auftrag wurde keine SSH-Verbindung wiederholt und keine VM verändert.

Erst nach explizitem `#355`-Writer-ACK, getesteter exakter Revision und separater Deployfreigabe:

### Vorher/Backup

- `git -C /opt/shadow/current rev-parse HEAD`, Status und Remote/Bundle-Herkunft sichern;
- SHA-256 und Ziel von `/usr/local/bin/movy` sowie Orchestrator-Datei sichern;
- `systemctl cat/show` für `shadow-movy-orchestrator` einschließlich MainPID, FragmentPath, EnvironmentFiles, ActiveState/SubState und Restart-Zähler sichern;
- Konfigurationsdateien nur mit datiertem, hashgebundenem Backup anfassen;
- freien Platz prüfen;
- **keine** kanonische DB, keinen Corpus und keinen Crashbestand als Teil dieses Fixes ersetzen, löschen oder kompaktieren. Der in `#355` beschriebene Storage-Reclaim ist ein anderer Betriebsauftrag und darf nicht mit diesem CLI-Fix gekoppelt werden.

### Rollback

- vorherige Checkout-Revision, Orchestrator-Datei, Binary und Konfiguration aus den verifizierten Backups wiederherstellen;
- nur den betroffenen Orchestrator-Service kontrolliert neu starten;
- DB-/Graph-/Corpus-Rollback ist ausdrücklich verboten; der Fix darf diese Bestände nicht verändert haben;
- bei fehlendem Backup, Hashabweichung oder unklarem Service-CWD fail-closed stoppen.

### Readback nach Deploy oder Rollback

- exakter Git-HEAD und sauber zuordenbarer Patch/Artefakt-Hash;
- installierter Binary- und Orchestrator-SHA-256;
- `systemctl show`, MainPID, `/proc/<pid>/cwd`, `/proc/<pid>/cmdline`;
- über ein begrenztes Zeitfenster Rollenstatus und Restart-Zähler, nicht nur ein Prozess-Snapshot;
- neue Logs für `analysis_export_repo_info`, Call-/Type-Graph und Fehlerstatus;
- Exporter-Ausgabe nur unter der dedizierten Scratch-/Run-DB, niemals in kanonischen Stores;
- Reader/Next-Decision separat prüfen; bloße Dateierzeugung ist keine End-to-End-Abnahme.

`accepted` des VM-Writers bedeutet nur, dass er diesen Scope angenommen hat. `completed` erfordert Backupbeleg, exakte Revision/Hashes, Deploy- oder Rollback-Ausgang, Readback und Testausgänge.

## 8. Nächster erlaubter Schritt

Der Coordinator lässt den bisherigen Dirty-Diff-Custodian oder den Owner die beiden Worktree-Blobs explizit übernehmen/freigeben und benennt genau einen Quellwriter für den in Abschnitt 3 beschriebenen CLI-Hunk. Danach: Patch ausschließlich im erlaubten Hunk, RED→GREEN lokal, unabhängige Diffprüfung, Native-Linux-Scratch-Gate. VM-Arbeit bleibt bis zum separaten `#355`-ACK und zur Deployfreigabe gesperrt.

Keine Quelle, kein Test, kein Board, keine VM, kein Service, keine DB und keine Credentials wurden durch diesen Bericht geändert.
