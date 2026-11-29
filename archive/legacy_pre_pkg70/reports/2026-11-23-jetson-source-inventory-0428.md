# Jetson: read-only Quell- und Speicherbestandsprüfung

**Beobachtung:** 2026-11-23, 04:29:53–04:32:37 CET (Jetson `date -Is`); Ziel `or@192.168.178.36:/home/or/shadow1`. SSH mit `BatchMode=yes`, `ConnectTimeout=8`, `StrictHostKeyChecking=yes`; keine Änderungen am Ziel. Bericht lokal neu angelegt.

## Quellen und Methode

Direkt per SSH ausgeführte reine Leseabfragen: `date`, `hostname`, `ls`, `find`, `du`, `stat`, `wc`, `sha256sum`, `ps`, `/proc/*/comm` und `/proc/*/cwd`-Link, `systemctl [--user] list-units/list-unit-files/show/is-active/is-enabled`, explizite Versionsausgaben installierter Interpreter/Compiler. Keine Datenbank geöffnet, keine Produktionsmodule importiert/gestartet, keine Dienstaktion, kein Update. Systemd-`ExecStart` und Prozess-`argv` absichtlich nicht ausgegeben. `target/`, `.venv/`, `node_modules/`, `corpus/`, `belobog_runs/` und `readable_backup/` nicht als Projektquellen gezählt. `du` ist Belegung einschließlich Verzeichnis-/Dateisystem-Overhead, nicht Summe der Nutzbytes.

## Identität, Werkzeuge und Grenzen

- Remote-Hostname `or`, Benutzer `or`, Projektpfad `/home/or/shadow1`; `git -C /home/or/shadow1 rev-parse` ergibt **kein Git-Repository**. Dateihashes sind deshalb Stichproben-Identitäten, kein Commitbeleg.
- `python3` → Python **3.12.3** (`/usr/bin/python3`); `/home/or/.cargo/bin/rustc` → **1.97.1** (`8bab26f4f`, 2026-07-14); `/home/or/.cargo/bin/cargo` → **1.97.1** (`c980f4866`, 2026-06-30). Die Rust-Binaries liegen nicht im Standard-SSH-`PATH`; unqualifiziertes `rustc`/`cargo` schlug daher mit `command not found` fehl. Keine Build-/Testausführung.
- Root-Einträge: `data/`, `docs/`, `edge_memory/`, `packages/`, `rust_controller/`, `readable_backup/`, `.venv/`, `query_kuzu.py`, `test_kuzu.py`. Die letzten beiden Python-Dateien sind Hilfsskripte, **nicht ausgeführt**. `readable_backup` (belegt ca. 1.6 MiB) ist separat und aus Quellenzahlen ausgeschlossen. Keine Aussage zur Vollständigkeit gegenüber Desktop/VM oder zum Funktionszustand aus Dateipräsenz.

## Projektquellen (nur relevante Roots, keine Abhängigkeiten)

| Root | beobachtete Quelldateien | Rolle anhand Dateinamen/Pfad, keine Ausführung |
|---|---:|---|
| `rust_controller/src/` | 19 `*.rs` | Controller, Frameworkadapter, Scheduler, Graph-/Speicherrouting; ca. 316 KiB `du` |
| `rust_controller/tests/` | 1 `*.rs` | Controller-Testquelle; ca. 28 KiB `du` |
| `rust_controller/` Manifest | 1 `Cargo.toml`, 1 `Cargo.lock` | Paket-/Abhängigkeitsdeklaration; **`rust_controller/target/` nicht gezählt** |
| `edge_memory/` (nur Root-Dateien) | 8 `*.py`, 1 `*.metta` | Edge-Daemon, Kùzu/Graphnosis, Sophia, PUMA, Synchronisierung; `__pycache__/` nicht gezählt |
| `packages/` | 4 `*.move` in drei Navi-Prime-Paketen; davon 3 in `sources/`, 1 in `tests/` | Move-Defensiv-Audit, Mock und Specs; ca. 68 KiB `du` inkl. anderer Paketdateien |
| Projekt-Root | 2 `*.py` (`query_kuzu.py`, `test_kuzu.py`) | Hilfsskripte, von keiner Prüfung gestartet |

Damit **20 Rust-Quelldateien, 10 Python-Quelldateien, 4 Move-Quelldateien** in diesen abgegrenzten Roots; keine rekursive Zählung von venv, Cargo-Target oder Sicherungskopie. Die Root-Dateizahl ist kein Inventar aller potentiellen Quellen außerhalb dieser Pfade.

**Repräsentative SHA-256** (nur Quell-/Manifestdateien, keine DB-Hashes):

| Remote-Pfad | SHA-256 | benigne Modulrolle |
|---|---|---|
| `rust_controller/src/main.rs` | `64b900bd6cc09ef6e1e09e5db43c41ee948bbd86b719f2bc6eb9900365f6219a` | Controller-Einstieg; 364 Zeilen, 17,776 B, mtime 2026-10-31 00:01:57 +01 |
| `rust_controller/src/lib.rs` | `5e308cd92cfa5e9dceaf7ecda8976410016a6fa153db6da0022643cd9c700e53` | Modulbibliothek |
| `rust_controller/Cargo.toml` | `89ba8839d5e4d9056658c3474cde2bf2ae91402bd4d8625288dc53b2cd431e06` | Cargo-Manifest; 2,280 B, mtime 2026-10-29 23:15:05 +01 |
| `edge_memory/jetson_shadow_daemon.py` | `16456767608f44af3d0e478952d72f404e9b34d8652926cbb1a65b64a1f7693d` | benannter Edge-Daemon; 237 Zeilen, 10,960 B |
| `edge_memory/kuzu_cpg_engine.py` | `9d685b4a1582bab0b6accc94d2db18ff6e528257ad60fb9a7999e5b216076cb4` | benannte Kùzu-CPG-Komponente; 533 Zeilen |
| `edge_memory/sync_unified_multi_graph.py` | `4fd73d40f2b8b22baf0152a2afd98af4bfbd3b1047f58c9b8b6b0077828eb603` | benannte Multi-Graph-Synchronisierung; 1061 Zeilen |
| `packages/navi_prime_defensive_audit/sources/navi_prime.move` | `0c7b87a2734d3399b80f6062fe59d1a1a53e61a4ccf9a03649c5ecc8cfba2fbd` | Move-Defensiv-Audit-Paket |

Rollen sind **Dateinamen-/Verzeichnisinterpretation**, keine bestätigte Live-Verdrahtung.

## Knowledge- und Memory-Dateien: nur Metadaten

Beobachtung via `find` (Dateiname, stat-Größe, mtime bis Minute) und `du`; keine Inhalte, DB-Queries oder Secret-Funde ausgelesen. Zeitangaben entsprechen dem Jetson-Dateisystem in CET; mtime ist **kein Beleg für laufende Benutzung**.

| Root | Aggregat nach Dateityp (Anzahl; Summe Nutzbytes) | mtime-Bereich | `du` |
|---|---|---|---:|
| `data/knowledge/` | `.json` 1; **427,431 B** | 2026-10-30 00:02 | 424 KiB |
| `data/knowledge_stores/` | `.jsonl` 3; **4,673,081 B**; `.json` 19; **465,263 B**; `.md` 2; **3,680 B**; `.sql` 1; **1,158 B**; insgesamt **25 Dateien, 5,143,182 B** | alle beobachteten mtime 2026-10-29 23:10 | 5.0 MiB |
| `data/memory/` | `.db` 1; **385,024 B**; `.db-shm` 1; **32,768 B**; `.db-wal` 1; **0 B**; endungslose DB-Namen 2; **269,869,056 B**; `.jsonl` 1; **130,463,584 B**; `.json` 2; **15,279 B**; `.gai` 1; **145,413 B**; `.metta` 1; **3,472 B**; insgesamt **10 Dateien, 400,914,596 B** | 2026-10-30 00:02 bis 2026-11-15 16:45 | 383 MiB |

Die fünf getrennten `knowledge_stores`-Unterverzeichnisse heißen `codewissen`, `dokuwissen`, `graphwissen`, `laufzeitwissen`, `verifikationswissen`. Memory-Volumen wird insbesondere von `kuzu_db` (269,852,672 B, mtime 2026-11-15 16:45), `sync_delta_log.jsonl` (130,463,584 B, gleiche mtime) getragen; SQLite-Dateien `asi_arch_memory.db` (385,024 B), `-shm` (32,768 B), `-wal` (0 B) wurden **nur via Metadaten** festgestellt. `test_kuzu_db` (16,384 B) ist der zweite endungslose DB-Name. Kein DB-Inhalt oder Befund wurde daraus abgeleitet.

## Prozesse und Units (ohne sensitive argv)

- `ps -eo pid,comm` mit Namensfilter `shadow|movy|kuzu|neo4j|python` fand bei der abschließenden Probe **nur PID 870, `python3`**, Status `Ss`, Laufzeit zum Zwischenzeitpunkt 44,402 s. Kein passender `shadow`-/`movy`-/`kuzu`-/`neo4j`-Prozessname. `/proc/870/cwd` und `/proc/870/exe` lieferten als `or` **keinen auflösbaren Pfad**; damit keine Zuordnung dieses Python-Prozesses zu `/home/or/shadow1`. Name allein ist kein Beleg einer SHADOW-Runtime.
- Explizite System-Probe: `systemctl list-units --all --type=service` und `list-unit-files --type=service` mit Projekt-Namensfilter fanden **keine passende System-Unit**; `systemctl show shadow-rust-controller.service` im **System-Manager** ergab `LoadState=not-found`, `ActiveState=inactive`, `MainPID=0`. Zusätzlich kein passendes Unitfile unter geprüften `/etc/systemd/system/` und `/lib/systemd/system/` Namensglob-Pfaden. Dies ist kein Nachweis der Abwesenheit anders benannter Units.
- Explizite User-Probe: `/home/or/.config/systemd/user/shadow-rust-controller.service` existiert (382 B, mtime 2026-10-30 01:31). `systemctl --user show` ergab `LoadState=loaded`, `ActiveState=inactive`, `SubState=dead`, `UnitFileState=disabled`, `MainPID=0`, `WorkingDirectory=/home/or/shadow1/rust_controller`, Fragmentpfad auf diese User-Unit. Benigne Unit-Felder: `Description=Project SHADOW Rust Multi-Tier Edge Controller`, `Type=simple`, `Restart=always`, `WantedBy=default.target`. `ExecStart` bewusst nicht gelesen/ausgegeben. `systemctl --user list-units --all` enthielt keine entsprechende **geladene Laufzeitzeile**, während `list-unit-files` die disabled Unit zeigte. Keine anderen passenden User-Unitfiles in den geprüften `shadow`-/`jetson`-Namensglobs.

**Fazit:** Eine ältere, nicht Git-gebundene Jetson-Projektkopie mit lokalen Quell-, Wissens- und Memory-Dateien ist vorhanden; die deklarierte User-Controller-Unit war um 04:32 CET inaktiv/deaktiviert. Kein Schluss auf Datenbankgesundheit, Produktionsbefunde, Live-Graphzustand, vollständige Service-Topologie oder Synchronität mit dem aktuellen Desktop-Stand. Remote wurde nichts verändert.
