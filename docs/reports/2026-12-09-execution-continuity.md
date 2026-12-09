# SHADOW – überprüfbarer Wiederaufnahmestand (09.12.2026)

Quelle: eigener Git-/Gast-Readback und unabhängige Spezialagenten-Prüfung am 09.12.; Befunde sind zeitgebunden. Die drei Masterpläne (`implementation_plan.md`, `shadow1_full_architecture_master_plan.md`, `docs/00-MASTER-ARCHITECTURE-PLAN.md`) und CAP/STAGE beschreiben Soll und Historie, aber nicht automatisch ein aktives Release.

## Erreichte Wirkung

- `4a9fb02e`: CAP41 und STAGE-20 in den modularen Indizes sichtbar; `tests/test_plan_navigation.py` schlug vor dem Fix wegen zweier fehlender Stage-Links fehl und bestand danach.
- `40abf934`: Die aus einer einzelnen Ausführungsdauer geschätzten IPC-p50/p99-Werte werden nicht mehr als Messwerte exportiert. Andere Streams und Durchsatzwerte bleiben erhalten. Commit `2c4beeb9` ergänzt den Generationen-/Null-Vertrag und den Endpunkt-Regressionsbeleg; die spätere CI-relevante Suite lief mit 31 Tests, 1 Skip und 15 Subtests erfolgreich (Exit 0), der Crate-Schutzcheck meldete `ok: true`.
- GCP `shadow-spot-control`, Projekt `project-6edb9a2f-24f9-4dec-a8c`: nur die zwei Monitoring-Python-Dateien aus `40abf934` wurden nach Sicherung unter `/srv/shadow/backup_monitoring_20261209T004738Z/` im aktiven Release ersetzt. `shadow-prometheus-exporter` wurde neu gestartet; anschließender unabhängiger Lesecheck fand den Dienst aktiv, `NRestarts=0`, HTTP 200 an `/metrics` und `/dataflow`, beide falschen Perzentilreihen entfernt, andere drei Streams erhalten. Die Hashes der aktiven Dateien: Exporter `73337d26ab22bd7772cd278f90e9ecc9383b90b91bfea6e68282245fc57c622a`, Analytics `17ff230765dc22b49250d60dbc7990d4b1ad09c9af7ec7a6b3a89a9b1c0d9d93`. Das ist ein **teilweiser Monitoring-Dateirollout**, keine Freigabe des gesamten laufenden Binaries.

## Nicht als erledigt ausweisen

- Azure: aktiver Exporter aus uncommittiert verändertem Stage-Checkout `/mnt/shadow-stage/Shadow1_e75bc594` (lokaler Git-HEAD `2bc08046`), kein Rollout der Monitoring-Korrektur. GCPs aktiver Release-Pfad ist `/srv/shadow/Shadow1_e75bc594`, kein Git-Checkout; Prozess-Binary-Provenienz für die Gesamtarchitektur fehlt.
- `:9002` ist PARALLAX und `:9005` lokal belegt; ein eigener antwortender Movy-GraphQL-Endpunkt und getrennte Sui-CLI-Endpunkte sind für keinen Gast bestätigt. Keine pauschale Port-Umbiegung.
- Azure-Bus: `ipc_framework_observations` fehlte beim letzten read-only Readback. GCP-CPG-Projektion 27.829×8 und Azure 29.928×8 stammen aus unterschiedlichen Generationen; die Auswirkung auf die nächste Entscheidung ist nicht vollständig belegt. E1-Zahl unbekannt; bestätigt E2=0, E3=0, `full_loop_accepted=false`.
- `docs/progress.json` und `docs/coordination.json` enthalten historisch zurückliegende Root-Pointer. Sie werden ohne einen exklusiven Schreibclaim nicht als heutige Freigabe fortgeschrieben.

## Lesbarkeit und gespeicherter Fortschritt

- `docs/reports/2026-12-09-gcp-azure-framework-arrow-gap.md` ist im lokalen Checkout als **gültiges UTF-8** lesbar (6.411 Bytes; Überschrift beginnt mit „GCP/Azure Framework-, Graph-, Arrow- und Feedback-Readback“). Die aktuelle Ausführungskarte liegt zusätzlich in `docs/reports/2026-12-09-execution-continuity.md`; der OpenClaw-Progress-Card verweist auf GCP-Cutover, CI-Suite, Encoding und Azure als getrennte Schritte.
- Das Problem ist daher nicht die Lesbarkeit dieser Datei im Checkout, sondern die fehlende zentrale, verlässliche Übergabe-/Kartenpflege über Sitzungen hinweg. Dieser Bericht ist der dauerhafte Wiederaufnahmepunkt; fremde Statusdateien bleiben unangetastet.

## Git/CI-Grenze

Beim letzten Live-Check war Entwicklungs-HEAD `2c4beeb9`, 25 Commits vor `origin/feat/movy-01-06-integration`; `origin/main` stand auf `8fc7a445`. 129 modifizierte tracked Dateien wurden unabhängig analysiert: 81 reine Zeilenenden, 48 inhaltlich verschieden; 87 untracked Dateien, darunter ein >100-MiB-Archiv. Diese Änderungen und der dirty `Shadow1-main`-Worktree gehören nicht pauschal in einen Release-Commit. Der Git-Push-Safety-Guard bestand für `origin/feat..HEAD` (Exit 0), aber **nicht** für `origin/main..HEAD` (vier bereits historisch auf dem Feature-Branch publizierte Pfade in `artifacts/ref-run-2026-11-18/`, Exit 1). Kein Merge nach `main` und kein `git add -A` ohne gesonderte Bereinigung/Claim.

## Nächster sichere Prüfpfad

1. GCP-Monitoring-Readback als begrenzte Änderung behandeln und bei neuen Befunden Hash, Status und HTTP-Antwort prüfen; kein Doppel-Restart.
2. Release-/Schema-Gleichstand für GCP und Azure an exakt einen geprüften Source-Commit, die laufenden Binary-Hashes und die tatsächlichen SQLite-/Arrow-Schemata binden. Danach getrennte Regression je Gast ohne PC, Jetson, Vertex und OpenClaw als Kernpflichtdienste.
3. Erst danach Framework-Receipts und Reader→Entscheidungswirkung prüfen; `verified_targets=0`, `UNPROVEN`, `CALIBRATION_ONLY` und bloße Modell-/Graphscores dürfen keinen E2-/E3-Status begründen. CI auf dem exakten zu publizierenden Commit prüfen.
