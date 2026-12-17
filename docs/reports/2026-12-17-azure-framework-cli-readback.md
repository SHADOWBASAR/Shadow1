# AZ-HEAVY-FW-CONTRACT-20261217 — Azure Heavy-Verifier und Movy Export-CLI

**Scope:** Lesender, begrenzter Azure-Readback und lokaler reiner Argumentkonstruktor-Test; getrennt von der GCP-Movy-10-Rollen-Abnahme. Keine VM-/DB-/Service-Änderung, kein Mainnet-Aufruf, kein Commit. Desktop `feat/movy-01-06-integration` HEAD `95fb36428a517a4719eb1255582b81a797c24d55`; bei Beginn fremd-dirty u. a. `scripts/movy_dual_solver_sync_orchestrator.py`, `tests/test_movy_live_cli_contract.py`; beide weder editiert noch als eigener Claim übernommen. Der kanonische `docs/coordination.json#/current_execution`-Pointer ist PKG125 vom 11.12. und ersetzt keinen heutigen Gastbeleg. Vorhandene Matrix: `docs/reports/2026-12-17-full-runtime-execution-matrix.md`.

## Direkter Gast-Readback, 17.12.2026 14:26–14:27 UTC

Azure `azureuser@20.55.83.42` via bestehendem SSH, BatchMode + StrictHostKeyChecking, nur `date`, `git rev-parse`, `systemctl show`, `journalctl`, `ps`, CLI `--help`; beide SSH-Aufrufe Exit **0**. `/opt/shadow/current` = `290d4f057411f11803c1e88b485d8aef36b93019`. `shadow-rust-controller` PID `2675181`, `NRestarts=8`, `ExecMainStatus=0`, `active`; `shadow-movy-orchestrator` PID `2501676` und `shadow-formal-worker` PID `2501677` jeweils `active`, `ExecMainStatus=0`. Ein Momentbild zeigte `/usr/local/bin/movy sui fuzz-one` PID `2759068`, PPID `2675181`, nicht den 10-Rollen-Dauerbetrieb. Der zuvor direkt geprüfte Azure-Controller-Binärhash `/proc/2675181/exe == /usr/local/bin/shadow-rust-controller` ist `fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590`; dies bindet die laufende Binary an die Installation, **nicht** an den Gast-Git-Commit.

Aus `journalctl -u shadow-rust-controller` (jeder Eintrag Gastlog, kein zusätzlicher Tool-Neustart):

- 14:08 UTC MoveScanner `Completed`, Prozess-Exit 0, `NoWitness`; Receipt `UNPROVEN`, `patched_control=NOT_RUN`.
- 14:11 UTC Skry `Failed`, Prozess-Exit 1, `NotApplicable`, `reward=0`; Receipt `UNPROVEN`, `patched_control=NOT_RUN`.
- 14:15 UTC Knowdit `Completed`, Prozess-Exit 0, `NoWitness`, `reward=0`; `E1->E2 DisjointDispatch` weist auf SMT und nennt `:9006`, **beweist aber keine gepatchte Bytecode-Kontrolle**.
- 14:18 UTC Z3/cvc5-Arm `Completed`, Prozess-Exit 0, `CounterexampleFound`, `BYTECODE_GROUNDED_SMT2`, `reward=0`; zugehöriges Receipt `UNPROVEN`, `patched_control=NOT_RUN`. Der Formal-Worker schrieb um 14:19 weitere SAT-Races; SAT ist kein unabhängiger PTB-/Patch-Beweis.
- 14:21 UTC Revela `Completed`, Prozess-Exit 0, `StructuralHintOnly`, `witness=false`, `reward=0`; Receipt `UNPROVEN`, `patched_control=NOT_RUN`. Der Log nennt `discovered_fns=16`/IPC-Queue, aber keinen revidierten Graph-Reader→nächste Entscheidung.
- 14:24 UTC PARALLAX `Completed`, Prozess-Exit 0, `NotApplicable`, `witness=false`, `reward=0`; Receipt `UNPROVEN`, `patched_control=NOT_RUN`.
- Jüngere im vorherigen direkten Readback bestätigte Prover-Stichprobe um 12:22 UTC: `Sui_Move_Prover` Prozess-Exit 1, `ToolError`, `witness=false`, `reward=0`. Ein konkreter Boogie-Proof oder aktueller erfolgreicher Sui-Prover-Receipt ist in diesem eng begrenzten Gastfenster **nicht** nachgewiesen. Der ältere Controller-Panic `src/main.rs:968:36` durch UTF-8-Byte-Schnitt (Exit101, 8 Restarts) bleibt separater Fixowner-Blocker.

## Reproduzierbarer CLI-Vertragsfehler, keine DB geöffnet

Installierte Azure-Hilfe (`/usr/local/bin/movy analysis export-repo-info --help`, innerhalb des SSH-Readbacks Exit 0) verlangt `--database-url <DATABASE_URL>` und bietet `--package <PACKAGE>` (Move.toml-Wurzel), `--test-mode`. Gegenüber dem lokal fremd-dirty Builder `scripts/movy_dual_solver_sync_orchestrator.py:1823,1834` (`analysis_export_repo_info -l <local_pkg_dir> --db <runs>/movy_analysis/repo_info.sqlite3`) stimmen **beide Flags nicht**. Native Rust-Quelle `external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs:27–40` bestätigt die Flags; :51–65 entfernt eine existierende Ziel-DB **und** `-wal`/`-shm` vor `RepoDatabase::open_url` (:66). Den Befehl folglich niemals an einer kanonischen Graph-/Evidenz-DB oder auf Azure zum Testen ausführen. Die alte GCP-Grafik-CLI (`analysis call/type-graph -l`) ist ein anderer, bereits separat roter Vertragsfall; DOT-Ausgabe ist keine Graph-DB-Ingestion.

Gezielter bereits vom Coordinator geschriebener reiner Argv-Test:

```text
C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_movy_live_cli_contract.py::test_export_repo_info_has_safe_cli_and_isolated_database
F [100%]; 1 failed in 1.73s; Exit 1
```

Fehler exakt `tests/test_movy_live_cli_contract.py:54`: Argv enthält `-l` und `--db`. Der Test importiert den Builder und zerlegt die erzeugte Befehlszeile, führt Movy **nicht** aus. Testdatei und Orchestrator nicht editiert.

**Red→Green, nur nach disjunktem Writer-ACK:** Der derzeitige Produktions-Writer des fremd-dirty Orchestrators muss den vorhandenen Diff übernehmen/abgleichen. Im eigenen isolierten Testziel tatsächliche Move.toml-Wurzel prüfen und `--package <root> --database-url sqlite:///.../movy_analysis/repo_info.sqlite3?mode=rwc` als Argv erzeugen; Pfad ausschließlich unter einem pro Test/Job isolierten *neuen* Ausgabeverzeichnis, niemals kanonische `movy_analysis.sqlite3`, `shadow_unified_graph.sqlite3`, Kùzu, Evidenz oder bestehende WAL/SHM. Darauf die vorhandene Red-Regression grün machen; erst danach eine gesonderte ungefährliche **wegwerfbare Fixture** mit vorab verifizierter Package-Wurzel und explizit nicht vorhandener Scratch-DB auf Linux nativ ausführen. Für echte produktive Nutzung braucht die Export-DB einen definierten Reader und eine nachweisbare nächste Entscheidung; bloßes DOT/SQLite-Schreiben oder Exit0 reicht nicht. Gastrelease nur über #355-VM-Writer mit getesteter Revision, Backup, Rollback und eng begrenztem Readback.

**Urteil:** Azure-Heavy-Verifier laufen teilweise, aber Prover/Skry und die Export-CLI haben konkrete Fehler; 10-Rollen-Movy wird nicht behauptet. `E2=0`, `E3=0`, `full_loop_accepted=false` bleiben. Orchestrator-Fix und VM-Änderung **BLOCKED** bis Writer-/Handoff-Bestätigung; dieses Dokument ist alleiniger Schreibumfang dieses Auftrags.
