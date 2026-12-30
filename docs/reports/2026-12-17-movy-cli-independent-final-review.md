# Unabhängige Movy-CLI- und Nichtlösch-Prüfung

**Task:** `MOVY-CLI-FIX-INDEPENDENT-20261217`
**Datum:** 2026-12-17
**Modus:** strikt read-only gegenüber Produktcode, Tests, VM, Services, Datenbanken und Partnerboard; einzige Schreibausnahme ist dieser Bericht.
**Entscheidung:** **PASS für CLI-Vertrag und Hunk-Scope; BLOCKED für produktiven Start / Nichtlösch-Gate / Linux- und VM-Abnahme.**

## 1. Revisions- und Hashbindung

- Desktop-HEAD: `d54732a48cf3f1f82454485a5ac63bb8245ac591` (angeforderte Kurzrevision `d54732a4` bestätigt).
- Branch/Worktree ist dirty; fremde Änderungen wurden nicht angefasst.
- `scripts/movy_dual_solver_sync_orchestrator.py`
  - aktueller Git-Blob: `6842b664bbc5c2f3a324678532f728e5ae7ca160`
  - SHA-256: `95f2108fce581a156966809a4967423a6a03fc4cd2eb4dbd63691b54738a1545` — **bestätigt**.
  - gemeldetes Vorpatch-Worktree-Blob: `0350e6b50b3e55fbae7951f71d065d75cfd870c5`.
- `tests/test_movy_process_supervision.py`
  - Git-Blob: `406d96805b8c97c2777505150118cc66c2768a02` — **unverändert bestätigt**.
  - SHA-256: `2c32d6f872ca18bb087c1b3246d73dffe9c122d565bcad0ddf410c3ad1135c82`.
- `tests/test_movy_live_cli_contract.py`
  - Git-Blob: `cfd9bbdf080146003f655d0ccfab59491cbdb62e`
  - SHA-256: `d65eca06f37153ecde0a289a27776a5988e3a09ce7ee0821f51ee9ac45e1ccae` — **bestätigt**.
- Gemeldeter SHA-256 von `tests/test_movy_multi_role_subcommands.py`: `def06b56c074a54104a8afe9e3b1dedb02c6e47f7d84bf720cc3f991d3fd91f6`; die Datei ist gegen HEAD geändert und enthält jetzt die zu den übernommenen Nichtlösch-/LCOV-Hunks passenden Erwartungen (`MOVY_FORCE_REMOVAL=false`, kein LCOV ohne lokales Paket).
- `git diff --check` lieferte Exit 0; nur bestehende LF/CRLF-Warnungen wurden ausgegeben.

**Nachweisgrenze zum Preimage:** Das genannte Worktree-Blob `0350e6b5...` ist im aktuellen Git-Objektspeicher nicht mehr mit `git cat-file` auflösbar (`Not a valid object name`). Ein bytegenauer erneuter Objektvergleich war deshalb nicht möglich. Die vorliegenden Writer-Berichte binden dieses Blob jedoch vor dem Edit; der aktuelle HEAD-Diff zeigt die drei neuen CLI-Werte und den Modulglob getrennt von den bereits vorher dokumentierten Reaping-/Force-Removal-/LCOV-Hunks. Der unveränderte Supervision-Blob bestätigt zusätzlich, dass dieser Testbestand beim CLI-Fix nicht umgeschrieben wurde. Die Hunk-Isolation ist damit inhaltlich **PASS**, die erneute kryptographische Preimage-Objektauflösung bleibt **BLOCKED**.

## 2. Claims und Übergabe

Gelesen wurden:

- `docs/reports/2026-12-17-movy-orchestrator-writer-handoff.md`
- `docs/reports/2026-12-17-movy-analysis-cli-fix-result.md`
- `docs/reports/2026-12-17-movy-export-reader-boundary.md`
- relevante Claims in `docs/00-AGENT-COMMUNICATION.md`
- Partner-Swarm `members.json` und `board.jsonl` absolut und ausschließlich read-only.

Die dokumentierte Übergabe begrenzt den CLI-Writer auf den Modulglob und die drei Dictionary-Einträge in `build_extended_movy_role_commands`; Reaping, Force-Removal und LCOV bleiben beim bestehenden Dirty-Diff-Custodian. Die Partnerboard-Aufträge `#354`–`#357` sind Betriebs-/SSOT-Claims und keine Quellcode-Handoff-Ersetzung. Aus dem Partnerboard wurde nichts geschrieben.

## 3. CLI-Vertrag — PASS

### Call-/Type-Graph

Der Patch baut:

```text
<Move-Paket>/build/*/bytecode_modules/*.mv
```

und übergibt ihn mit `--modules`; DOT-Ausgaben werden mit `--output` gesetzt. Das entspricht:

- `external_frameworks/movy/crates/movy/src/analysis/call_graph.rs:10-14,19-30`
- `external_frameworks/movy/crates/movy/src/analysis/type_graph.rs:10-14,19-30`
- `external_frameworks/movy/crates/movy/src/analysis/mod.rs:57-70`

`glob_modules` akzeptiert kommagetrennte Muster, globbt ein übergebenes Muster direkt und verwendet für ein Verzeichnis selbst genau `build/*/bytecode_modules/*.mv`. Der explizite Patch-Glob ist daher kompatibel. Die Argumente werden mit `shlex.quote` geschützt.

### Exporter

Der Patch verwendet:

```text
movy analysis export-repo-info \
  --package <move_targets_dir>/suilend \
  --database-url sqlite://<movy_runs_dir>/movy_analysis/repo_info.sqlite3?mode=rwc
```

Das entspricht `export_repo_info.rs:26-40`. Die alten ungültigen Optionen `-l` und `--db` entfallen. Die URL und der Paketpfad sind argv-sicher gequotet. Damit ist der lokale CLI-Argumentvertrag **PASS**.

## 4. Exporter-Delete-before-write und Testehrlichkeit

`external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs:51-64`:

1. extrahiert jeden `sqlite://`-Pfad aus der URL;
2. erzeugt das Elternverzeichnis;
3. löscht bei existierender Zieldatei die DB;
4. versucht danach auch `<DB>-wal` und `<DB>-shm` zu löschen;
5. öffnet erst anschließend die Datenbank und schreibt das Schema.

Die neuen Python-Tests führen Movy ausdrücklich **nicht** aus. Sie prüfen nur konstruiertes argv und bei einem frischen `tmp_path`, dass DB/WAL/SHM vor dem Test nicht existieren. Das ist ehrlich dokumentiert und prüft keinen destruktiven Pfad schön. Insbesondere erzeugt der Test keine vorhandene Datei und beweist daher weder fail-closed Verhalten noch sicheren Wiederanlauf. Bewertung: **PASS für Testehrlichkeit; kein Nichtlösch-Nachweis.**

## 5. Produktionsrisiko: feste URL kann auf eine bereits existierende DB zeigen

**Ja.** Der Builder verwendet einen festen Pfad:

```text
<movy_runs_dir>/movy_analysis/repo_info.sqlite3
```

Nach einem erfolgreichen ersten Export existiert genau diese Datei. Bei jedem späteren Export mit derselben `movy_runs_dir` löscht der Rust-Exporter sie vor dem Neuschreiben. Außerdem kann eine bereits vorhandene Datei aus einem früheren Lauf, einem manuellen Lauf oder einer falsch gebundenen gemeinsamen Run-Wurzel getroffen werden.

Das ist nicht nur theoretisch: `check_and_monitor_processes()` baut für die Rolle `gcp_primary_multirole` den Pool mit `include_extended_roles=True`. Die erweiterten Analyse-Rollen werden damit grundsätzlich in den überwachten Pool aufgenommen; ob `analysis_export_repo_info` in einem konkreten Zyklus innerhalb des anschließend auf `MAX_ACTIVE_MOVY_WORKERS` begrenzten Präfixes liegt, hängt vom Worker-Limit und der Reihenfolge ab. Ein erhöhtes Limit oder eine direkte Verwendung des Builders kann den Exporter starten. Der Builder selbst validiert weder:

- dass `movy_runs_dir` eine frische auftragslokale Scratch-Wurzel ist,
- dass DB/WAL/SHM nicht existieren,
- noch dass der kanonische Pfad außerhalb aller verbotenen Stores liegt.

Die Negativliste existiert nur im Python-Test und ist kein Produktionsguard. Der CLI-Fix ist deshalb für einen produktiven Start **nicht fail-closed genug**.

## 6. Kleinster erforderlicher Fix unter Writer-Handoff

**Bevor der Exporter produktiv oder auf Linux ausgeführt wird, ist ein separater Writer-Claim erforderlich.** Kleinster robuster Fix:

1. In `external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs` destruktives Überschreiben standardmäßig verbieten.
2. Vor jedem `remove_file` fail-closed mit einem klaren Fehler abbrechen, wenn DB, `-wal` oder `-shm` existiert.
3. Falls Überschreiben fachlich wirklich benötigt wird, nur über einen neuen expliziten CLI-Schalter wie `--overwrite-existing` erlauben; der Orchestrator darf diesen Schalter nicht setzen.
4. Regressionen müssen belegen:
   - frische Scratch-DB: Erfolg;
   - vorhandene DB mit Sentinel-Inhalt: Non-zero und Bytehash unverändert;
   - vorhandenes WAL oder SHM: Non-zero und alle Dateien unverändert;
   - kanonische/verbotsgelistete Pfade: bereits vor dem Rust-Aufruf abgewiesen;
   - kein Test löscht sein Sentinel und erklärt danach den Lauf als grün.

Warum dieser Fix kleiner und sicherer ist als nur ein zufälliger Dateiname im Python-Builder: Ein Zeitstempel/UUID reduziert Kollisionen, schützt aber nicht jeden direkten Rust-CLI-Aufruf und verhindert keine Fehlkonfiguration auf einen bestehenden Store. Der Default muss an der tatsächlich löschenden Grenze fail-closed sein.

Bis dahin darf der bestehende Writer-Handoff-Scratch-Plan nur mit einer **vorher nicht existierenden** DB/WAL/SHM unter einer per `mktemp -d` erzeugten Wurzel ausgeführt werden. Das ist ein Ausführungsgate, kein Ersatz für den Produktguard.

## 7. Reader-/Wirkungsgrenze

Der separate Python-Reader `select_freshest_graph_sqlite_path()` berücksichtigt `repo_info.sqlite3` nicht. Er liest nur die bisherigen Kandidaten `data/movy_analysis.sqlite3` und `movy_runs/shadow_unified_graph.sqlite3` und erwartet andere Tabellenbezeichnungen. Ein erfolgreicher Export repariert daher weder den bekannten `no such table`-Befund noch belegt er Writer → Reader → nächste UCB-Entscheidung. DOT-Dateien sind Visualisierungen, keine Ingest-Quittung.

Erforderlich bleibt ein separater Reader-/Schema-Adapter-Claim mit Generationsbindung, Tabellen-/Zeilenzahlen, Readback und nachgewiesener Wirkung auf die nächste Auswahl. Diese Grenze ändert nicht den PASS des argv-Fixes, blockiert aber eine End-to-End-Abnahme.

## 8. Test-, Linux-, VM- und Evidenzgrenzen

Auf ausdrücklichen Auftrag wurden **keine** Tests, Builds, VM-SSHs oder Services erneut gestartet; der Coordinator führte parallel den kombinierten 56er Satz aus. Daher werden nur die bereits berichteten Läufe eingeordnet, nicht als eigene Wiederholung ausgegeben:

- CLI-Vertrag: gemeldet `13 passed` — lokale E1-Entwicklungsprüfung.
- Supervision: gemeldet `36 passed`; Datei unverändert.
- Multi-Role: der frühere Writer-Bericht meldete zunächst 3 Legacy-Fehler; die Datei ist inzwischen passend aktualisiert. Das Ergebnis des laufenden kombinierten Coordinator-Satzes wird hier nicht vorweggenommen.
- Kein Native-Linux-Scratch-Export, keine Binary-Identität, kein echtes `Move.toml`-/kompiliertes-Modul-Readback und keine SQLite-Schema-/Tabellenprüfung durch diesen Reviewer.
- Kein VM-Deploy, keine Service-/PID-/Restart-Zähler-Abnahme, keine Azure/GCP/Jetson-Wirkung.
- Keine DB wurde geöffnet, geschrieben, zurückgesetzt oder gelöscht; kein Corpus/Graph/Evidenzbestand verändert; keine Mainnet-Transaktion.

Evidenzklassifikation:

- **E1:** CLI-Quellvertrag, Hashes, Hunk-/Testprüfung lokal.
- **E2:** `0` neu nachgewiesen; keine Linux-/VM-Ausführung dieses Patches.
- **E3:** `0`.
- `full_loop_accepted=false` bleibt unverändert.

## 9. Differenzierte Schlussentscheidung

| Teilgate | Ergebnis | Begründung |
|---|---|---|
| HEAD/Hashes/Claims | PASS | HEAD und aktuelle Hashes bestätigt; Claims/Reports/Partnerboard read-only gelesen. |
| Hunk-Isolation | PASS mit Nachweisgrenze | Nur Modulglob + drei CLI-Werte als neuer CLI-Scope; Supervision-Blob unverändert. Preimage-Blob heute nicht mehr per `cat-file` auflösbar. |
| Rust-Glob und Flags | PASS | `--modules`, `--output`, `--package`, `--database-url` entsprechen eingechecktem Rust-Vertrag. |
| Tests gegen Schönprüfung | PASS | Tests behaupten nur argv; sie führen keinen destruktiven Pfad aus und sagen dies ausdrücklich. |
| Nichtlösch-Sicherheit | **BLOCKED** | Feste URL trifft nach erstem Erfolg eine existierende DB; Rust löscht DB/WAL/SHM. Kein Produktionsguard. |
| Produktiver Start | **BLOCKED** | Orchestrator/CLI ist nicht fail-closed gegen existierende oder falsch gebundene Ziel-DBs. |
| Reader → Wirkung | **BLOCKED** | `repo_info.sqlite3` wird vom bestehenden Python-Graphreader nicht konsumiert. |
| Linux/VM/E2/E3 | **BLOCKED / nicht ausgeführt** | Kein erneuter Test, Build, SSH, Deploy oder Runtime-Readback im Auftrag; E2=0, E3=0. |

**Gesamt:** Der CLI-Syntaxfix ist lokal und hunkbezogen abnahmefähig. Ein Merge/Deploy als produktionssicherer Exportpfad ist erst nach dem fail-closed Nichtüberschreib-Fix an der Rust-Löschgrenze, dazugehörigen Sentinel-Regressionsprüfungen und dem separaten Linux-Scratch-/Reader-/VM-Nachweis zulässig.
